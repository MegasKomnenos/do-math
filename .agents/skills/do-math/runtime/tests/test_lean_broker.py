"""The Lean broker with a fake lean: scheduling, calibration, recovery and the client; no Lean is run."""

import contextlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import lean_broker
import runtime_support
from settings import load_settings
from broker_fixture import FAKE, BrokerFixture, source


class BuildResultTests(unittest.TestCase):
    def test_wait_preserves_nonzero_module_codes_in_the_build_aggregate(self):
        # Controlled terminal records test the real consumer, not POSIX execution. Each row is
        # a state the broker can reach. Basis is Target's import when it is cached or failed;
        # an import with a nonzero code would have failed Target, so a nonzero Basis code
        # comes from a second target compiled beside Target.
        cases = (
            ("finished", (0, 0), 0, 0),
            ("finished", (0, 1), 1, 1),
            ("finished", (0, -9), -9, -9),
            ("finished", (-9, 0), -9, -9),
            ("finished", (-15, -9), -9, -9),
            ("finished", (-9, 1), 1, 1),
            ("failed", (-9, None), 3, -9),
            ("cancelled", (0, -9), 4, -9),
            ("failed", (None, None), 3, 0),
        )
        with tempfile.TemporaryDirectory() as temporary:
            paths = lean_broker.Paths(Path(temporary))
            build_id = "b" + "1" * 32
            folder = paths.build(build_id)
            folder.mkdir(parents=True)
            for status, codes, expected_return, expected_summary in cases:
                with self.subTest(status=status, codes=codes):
                    modules = {
                        name: {"status": "finished" if code is not None else "failed",
                               "exit_code": code, "job": None}
                        for name, code in zip(("Basis", "Target"), codes)
                    }
                    if codes[0] == 0:
                        modules["Basis"]["status"] = "cached"
                    targets = ["Target"] if codes[0] in (0, None) else ["Basis", "Target"]
                    result = {"id": build_id, "status": status, "targets": targets,
                              "modules": modules, "reason": None}
                    runtime_support.write_json(folder / "result.json", result)
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        returned = lean_broker.wait(paths, build_id, timeout=0)
                    self.assertEqual(returned, expected_return)
                    summary = json.loads(err.getvalue().split("lean-broker: ", 1)[1])
                    self.assertEqual(summary["status"], status)
                    self.assertEqual(summary["exit_code"], expected_summary)
                    # A module taken from the cache is named under `cached` and has no row.
                    cached = ["Basis"] if codes[0] == 0 else []
                    self.assertEqual(summary.get("cached"), cached)
                    self.assertEqual([(m["module"], m["exit_code"]) for m in summary["modules"]],
                                     [row for row in zip(("Basis", "Target"), codes) if row[0] not in cached])


class StatusTests(unittest.TestCase):
    def test_recently_finished_jobs_are_the_last_to_finish(self):
        # A long compile submitted before many short ones finishes after them; status must list it.
        with tempfile.TemporaryDirectory() as temporary:
            paths = lean_broker.Paths(Path(temporary))
            paths.ensure()
            late = "j" + "f" * 32
            jobs = {late: {"id": late, "status": "finished", "finished_at": 2000.0}}
            short = [f"j{n:032x}" for n in range(1, 31)]
            jobs.update({job_id: {"id": job_id, "status": "finished", "finished_at": 1000.0 + n}
                         for n, job_id in enumerate(short, 1)})
            runtime_support.write_json(paths.state, {"jobs": jobs})
            listed = [j["id"] for j in lean_broker.broker_status(paths)["finished"]]
            self.assertEqual(listed, short[-19:] + [late])


class ProcessTreeTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "only Windows keeps the PID of a parent that has ended in its children")
    def test_a_process_created_before_its_recorded_parent_is_not_followed(self):
        # Windows keeps the PID of a parent that has ended in its children and gives that PID to a later process.
        # A cancellation terminates a compile's whole tree, so a process that only carries the compile's PID as
        # its parent, and was created before the compile, must stay out of the tree, with everything below it.
        parents = {20: 10, 30: 10, 40: 20, 50: 30, 60: 10}  # process -> the parent it records
        births = {10: 100, 20: 150, 30: 50, 40: 160, 50: 170}  # 30 is older than 10; 60 cannot be opened
        with patch.object(lean_broker, "_windows_processes", return_value=list(parents.items())), \
                patch.object(lean_broker, "_windows_birth", side_effect=births.get):
            self.assertEqual(lean_broker.process_tree(10), [10, 20, 40])

    @unittest.skipIf(os.name == "nt", "the process files of Linux")
    def test_a_process_whose_name_is_not_text_does_not_stop_the_listing(self):
        # /proc/<pid>/stat holds the name a process gave itself: up to 15 bytes that need not be UTF-8 and may hold a
        # closing parenthesis. The broker reads that file for every process of the machine.
        stats = {"10": b"10 (lean) S 1 10 10", "20": b"20 (\xff\xfe) S 10 10 10", "30": b"30 (a) b) S 20 10 10"}

        class Entry:
            def __init__(self, name):
                self.name, self.path = name, "/proc/" + name

        with patch.object(lean_broker.os, "scandir", return_value=[Entry(name) for name in stats]), \
                patch.object(Path, "read_bytes", lambda path: stats[path.parent.name]):
            self.assertEqual(lean_broker.process_tree(10), [10, 20, 30])

    @unittest.skipIf(os.name == "nt", "the process files of Linux")
    def test_a_non_utf8_name_does_not_hide_private_memory(self):
        status = {"10": b"Name:\tlean\nRssAnon:\t1024 kB\n",
                  "20": b"Name:\t\xff\nRssAnon:\t204800 kB\n",
                  "30": b"Name:\t\xfe\nVmRSS:\t8192 kB\nRssFile:\t2048 kB\n"}
        with patch.object(Path, "read_bytes", lambda path: status[path.parent.name]):
            self.assertEqual(lean_broker.private_memory_mb([10, 20, 30]), 207)

    def test_a_process_that_ended_before_its_memory_was_read_counts_as_nothing(self):
        # A process of a compile's tree can end between the look that found it alive and the reading of its memory,
        # at the end of any compile. It then counts as nothing and the processes after it are still read; an error
        # raised here would leave the broker's poll and end the broker.
        ended = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
        self.assertGreater(lean_broker.private_memory_mb([int(ended.stdout), os.getpid()]), 0)


class AdmissionRuleTests(unittest.TestCase):
    def test_estimate_is_read_as_a_probable_peak_above_the_baseline(self):
        certain, mean, sd = lean_broker.reservation(1000, 400, 0.5)
        self.assertEqual(certain, 400)
        self.assertAlmostEqual(mean + lean_broker.P90 * sd, 600, places=6)
        self.assertAlmostEqual(sd / mean, 0.5)
        # The spread given is the closure's measured one or the configured default; a job below
        # its baseline reserves the baseline.
        self.assertEqual(lean_broker.reservation(100, 400, 0.5), (400.0, 0.0, 0.0))
        _, mean2, sd2 = lean_broker.reservation(1000, 400, 0.1)
        self.assertAlmostEqual(sd2 / mean2, 0.1)
        # Without a baseline (a calibration job) the whole estimate is certain and carries a spread.
        self.assertEqual(lean_broker.reservation(500, None, 0.5), (500.0, 0.0, 125.0))

    def test_running_growth_is_subtracted_from_what_is_still_owed(self):
        certain, mean, sd = lean_broker.reservation(1000, 400, 0.5)
        grown = lean_broker.reservation(1000, 400, 0.5, current_mb=500)
        self.assertEqual(grown[0], 500)
        self.assertAlmostEqual(grown[1], max(0, certain + mean - 500))
        self.assertEqual(grown[2], sd)
        beyond = lean_broker.reservation(1000, 400, 0.5, current_mb=900)
        self.assertEqual((beyond[0], beyond[1], beyond[2]), (900, 0.0, sd))

    def test_pooled_spreads_admit_what_summed_peaks_would_refuse(self):
        rows = [lean_broker.reservation(1000, 400, 0.5) for _ in range(3)]
        peak_sum = 4 * 1000
        ok, total = lean_broker.admission(rows, lean_broker.reservation(1000, 400, 0.5), 3600, 1.3)
        self.assertTrue(ok)
        self.assertLess(total, peak_sum)
        # Four spreads pooled grow like sqrt(4) = 2, not 4, so the total stays well under the peak sum.
        certain, mean, sd = rows[0]
        self.assertAlmostEqual(total, 4 * certain + 4 * mean + 1.3 * 2 * sd, places=6)
        # A larger confidence widens the pooled margin until the same four no longer fit; with no
        # spread to pool, the rule is a plain sum.
        self.assertFalse(lean_broker.admission(rows, rows[0], 3600, 20)[0])
        self.assertEqual(lean_broker.admission([(100, 0, 0)], (200, 0, 0), 300, 1.3), (True, 300))


class ImportClosureTests(unittest.TestCase):
    def test_comments_preserve_local_dependencies(self):
        headers = (
            "module\npublic import Basis\n",
            "module\n/- header -/ public import Basis\n",
            "module\n/- outer\n/- inner -/\nstill outer\n-/\npublic import Basis\n",
            "module\npublic /- interface -/ import Basis/- end -/\n",
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            basis, target = root / "Basis.lean", root / "Target.lean"
            for header in headers:
                with self.subTest(header=header):
                    basis.write_text("module\npublic theorem basis : True := by trivial\n", encoding="utf-8")
                    target.write_text(header + "public theorem target : True := basis\n", encoding="utf-8")
                    modules = lean_broker.discover_modules(root, [target])
                    self.assertEqual([name for name, _ in modules], ["Basis", "Target"])
                    # Whatever is in `needs` reaches the key of Target (test_a_key_follows...): a
                    # dependency hidden by a comment would leave Target cached over a changed Basis.
                    self.assertEqual((modules[-1][1]["local"], modules[-1][1]["needs"]), (["Basis"], ["Basis"]))
                    self.assertEqual([module["reads"] for _, module in modules], ["public", "public"])

    def test_a_key_follows_the_source_and_the_output_of_every_module_the_compile_reads(self):
        key = lean_broker.module_key
        base = key("environment", "Target", "source", [("Basis", "one"), ("Middle", "two")])
        self.assertEqual(base, key("environment", "Target", "source", [("Basis", "one"), ("Middle", "two")]))
        for changed in (key("other", "Target", "source", [("Basis", "one"), ("Middle", "two")]),
                        key("environment", "Other", "source", [("Basis", "one"), ("Middle", "two")]),
                        key("environment", "Target", "edited", [("Basis", "one"), ("Middle", "two")]),
                        key("environment", "Target", "source", [("Basis", "changed"), ("Middle", "two")]),
                        key("environment", "Target", "source", [("Middle", "two")])):
            self.assertNotEqual(base, changed)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Basis.lean").write_text("module\n", encoding="utf-8")
            (root / "Middle.lean").write_text("module\npublic import Basis\n", encoding="utf-8")
            texts = {"Module": "module\npublic import Middle\n", "Plain": "import Middle\n",
                     "Prying": "module\nimport all Middle\n", "Commented": "-- first\n/- then -/ module\nimport Middle\n"}
            for name, text in texts.items():
                (root / (name + ".lean")).write_text(text, encoding="utf-8")
            modules = dict(lean_broker.discover_modules(root, [root / (name + ".lean") for name in texts]))
            # A module is keyed by the modules it reaches through others as well, in dependency order.
            self.assertTrue(all(modules[name]["needs"] == ["Basis", "Middle"] for name in texts))
            self.assertEqual(modules["Middle"]["needs"], ["Basis"])
            # A `module` file reads public output; a plain file and an `import all` read the private data too.
            self.assertEqual({name: modules[name]["reads"] for name in texts},
                             {"Module": "public", "Plain": "full", "Prying": "full", "Commented": "public"})
            self.assertEqual(modules["Plain"]["source_sha256"],
                             lean_broker.hashlib.sha256((root / "Plain.lean").read_bytes()).hexdigest())

    def test_output_identities_tell_public_files_from_the_rest(self):
        with tempfile.TemporaryDirectory() as directory:
            lib = Path(directory)
            def emit(olean, private, sibling="other"):
                for suffix, text in ((".olean", olean), (".ir", "ir"), (".olean.private", private), (".olean.server", "s")):
                    (lib / ("Foo" + suffix)).write_text(text, encoding="utf-8")
                (lib / "Foobar.olean").write_text(sibling, encoding="utf-8")  # another module's file
                files = lean_broker.emitted_files(lib / "Foo.olean")
                self.assertEqual([suffix for suffix, _ in files], [".ir", ".olean", ".olean.private", ".olean.server"])
                with patch.object(Path, "read_bytes", autospec=True, side_effect=Path.read_bytes) as read:
                    identities = lean_broker.output_identities(files)
                self.assertCountEqual([call.args[0] for call in read.call_args_list], [path for _, path in files])
                return identities
            first = emit("statement", "proof")
            self.assertEqual(first, emit("statement", "proof", sibling="changed"))
            proof = emit("statement", "another proof")
            self.assertEqual((proof["public"] == first["public"], proof["full"] == first["full"]), (True, False))
            statement = emit("another statement", "proof")
            self.assertNotEqual(statement["public"], first["public"])
            self.assertNotEqual(statement["full"], first["full"])

    def test_the_header_gives_its_imports_whether_it_is_a_module_and_whether_it_imports_all(self):
        header = lean_broker.read_header
        text = b"-- leading\nmodule\n\npublic import A.One -- why\nimport all B.Two\r\n\r\ntheorem t : True := trivial\n"
        self.assertEqual(header(text), {"imports": ["A.One", "B.Two"], "module": True, "all": True})
        # A byte order mark hides neither the first import nor the first token.
        self.assertEqual(header(b"\xef\xbb\xbfimport A\n\n\ntheorem t : True := trivial\n"),
                         {"imports": ["A"], "module": False, "all": False})
        self.assertTrue(header(b"\xef\xbb\xbfmodule\nimport A\n")["module"])
        # `module` inside a comment, or after the header, does not make a file a module.
        self.assertEqual(header(b"/- module -/\nimport A\ndef module := 1\n"),
                         {"imports": ["A"], "module": False, "all": False})
        self.assertEqual(header(b"-- note\n\ntheorem t : True := trivial\n"),
                         {"imports": [], "module": False, "all": False})
        # Lean reads a header word by word: the items that share a line are all read, and with them the local
        # modules that a compile reads, from whose output its cache key is made.
        self.assertEqual(header(b"module import A import all B\nimport C open D\nimport E\n"),
                         {"imports": ["A", "B", "C"], "module": True, "all": True})

    def test_imports_are_read_from_the_header_only_and_key_the_version(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "A.lean"
            path.write_text("/- a block\ncomment -/\n-- a line comment\nprelude\nimport B.Two\n"
                            "import A.One\nimport B.Two\n\ntheorem t : 1 = 1 := rfl\nimport C.Late\n",
                            encoding="utf-8")
            self.assertEqual(lean_broker.read_header(path.read_bytes())["imports"], ["A.One", "B.Two"])
            path.write_text("theorem t : 1 = 1 := rfl\n", encoding="utf-8")
            self.assertEqual(lean_broker.read_header(path.read_bytes())["imports"], [])
        same = lean_broker.closure_key("Lean 4.1", ["A.One", "B.Two"])
        self.assertEqual(same, lean_broker.closure_key("Lean 4.1", ["A.One", "B.Two"]))
        self.assertNotEqual(same, lean_broker.closure_key("Lean 4.2", ["A.One", "B.Two"]))
        self.assertNotEqual(same, lean_broker.closure_key("Lean 4.1", ["A.One"]))

    def test_a_closure_is_keyed_by_the_launch_mode_and_by_how_its_compiles_read_their_imports(self):
        # A `module` file loads less of its imports than a plain file, and a compile launched without lake costs less.
        keys = {lean_broker.closure_key("Lean 4.1", ["A.One", "B.Two"], direct, reads)
                for direct in (False, True) for reads in ("full", "public")}
        self.assertEqual(len(keys), 4)

    def test_module_header_import_modifiers_preserve_local_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("PublicDep", "MetaDep", "AllDep", "BothDep"):
                (root / (name + ".lean")).write_text("module\n", encoding="utf-8")
            target = root / "Target.lean"
            target.write_text("module\npublic import PublicDep\nmeta import MetaDep\n"
                              "import all AllDep\npublic meta import BothDep\n"
                              "theorem t : True := by trivial\nimport Late\n", encoding="utf-8")
            expected = ["AllDep", "BothDep", "MetaDep", "PublicDep"]
            self.assertEqual(lean_broker.read_header(target.read_bytes())["imports"], expected)
            modules = lean_broker.discover_modules(root, [target])
            self.assertEqual([name for name, _ in modules], expected + ["Target"])
            self.assertEqual(modules[-1][1]["local"], expected)
            self.assertEqual(modules[-1][1]["external"], [])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.instance = Path(self.temp.name)
        self.base = {"max_sessions": 3, "cli": {"codex": "codex"},
                     "lean": {"command": ["lean"], "version_command": ["lean", "--version"], "cwd": None, "env": {}}}

    def load(self, **lean):
        runtime_support.write_json(self.instance / "settings.json", {**self.base, "lean": {**self.base["lean"], **lean}})
        return load_settings(self.instance)

    def test_defaults_fill_in_and_derive_from_the_host(self):
        settings = self.load()
        self.assertEqual({k: settings["lean"][k] for k in runtime_support.LEAN_DEFAULTS}, runtime_support.LEAN_DEFAULTS)

        def derive(settings):
            return runtime_support.lean_config(settings["lean"], settings["max_sessions"])

        with patch.object(runtime_support, "memory_status", return_value=(32 * 1024 ** 3, 8 * 1024 ** 3)), \
                patch.object(runtime_support.os, "cpu_count", return_value=8):
            fixed = derive(settings)
            self.assertEqual((fixed["memory_budget_mb"], fixed["cpu_threads_budget"]), (10240, 4))
            config = derive(self.load(memory_budget_mb=None, cpu_threads_budget=None))
        self.assertEqual(config["memory_budget_mb"], 32 * 1024 - 2048 - 512 * 3)
        self.assertEqual(config["cpu_threads_budget"], 16)
        self.assertEqual(config["derived"]["logical_cores"], 8)
        explicit = derive(self.load(memory_budget_mb=4096, cpu_threads_budget=3))
        self.assertEqual((explicit["memory_budget_mb"], explicit["cpu_threads_budget"]), (4096, 3))
        with patch.object(runtime_support, "memory_status", return_value=(1024 ** 3, 0)):
            self.assertEqual(derive(self.load(memory_budget_mb=None))["memory_budget_mb"], 1024)

    def test_invalid_values_are_rejected(self):
        for bad in ({"memory_budget_mb": 0}, {"memory_budget_mb": "8192"}, {"confidence": -1},
                    {"confidence": float("nan")}, {"confidence": True}, {"min_free_memory_mb": -1},
                    {"cpu_threads_budget": 0}, {"threads": 0}, {"threads": None}, {"priority": "realtime"},
                    {"max_passes": -1}, {"max_passes": 1.5}, {"calibration_expect_mb": 0},
                    {"default_spread": -0.1}, {"default_spread": "half"}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, next(iter(bad))):
                self.load(**bad)


class JobHostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.job = Path(self.temp.name) / "job"
        self.job.mkdir()
        self.lean = source(Path(self.temp.name) / "A.lean", marker="MARK", stderr="WARN", exit=3)

    def write_launch(self, broker, priority="normal"):  # `normal`: equal footing with the test machine's load
        runtime_support.write_json(self.job / "launch.json", {
            "argv": [sys.executable, "-B", str(FAKE), "--threads=1", str(self.lean)], "cwd": str(self.job),
            "env": {"FAKE_ENV": "1"}, "priority": priority, "broker": broker})

    def test_an_unrecorded_host_cannot_use_a_later_launch_of_its_job(self):
        self.write_launch(runtime_support.process_identity(os.getpid()))
        path = self.job / "launch.json"
        first = {**runtime_support.read_json(path), "attempt": "first"}
        runtime_support.write_json(path, first)

        def relaunch(*args, **kwargs):
            runtime_support.write_json(path, {**first, "attempt": "second"})
            (self.job / "GO").touch()
            return True

        with patch.object(lean_broker, "wait_for_go", side_effect=relaunch):
            self.assertEqual(lean_broker.job_host(self.job, "first"), 1)
        self.assertEqual(lean_broker.job_host(self.job, "first"), 1)
        self.assertFalse((self.job / "stdout.log").exists())
        self.assertEqual(lean_broker.job_host(self.job, "second"), 0)
        self.assertEqual(runtime_support.read_json(self.job / "exit.json")["exit_code"], 3)

    def launch(self, broker):
        self.write_launch(broker)
        host = subprocess.Popen([sys.executable, "-B", str(lean_broker.SCRIPT), "_job", str(self.job)])
        self.addCleanup(self.stop_host, host)
        return host

    @staticmethod
    def stop_host(host):
        if host.poll() is None:
            lean_broker.terminate_tree(host.pid)
        host.wait(timeout=10)

    def test_host_waits_for_go_and_records_identity_and_exit(self):
        host = self.launch(runtime_support.process_identity(os.getpid()))
        time.sleep(0.5)
        self.assertIsNone(host.poll())
        self.assertFalse((self.job / "process.json").exists())
        (self.job / "GO").touch()
        self.assertEqual(host.wait(timeout=30), 0)
        receipt = runtime_support.read_json(self.job / "process.json")
        # The identity recorded is the Lean process's own, not the host's; that process has ended by now.
        self.assertEqual(receipt["process"]["pid"], receipt["pid"])
        self.assertNotEqual(receipt["pid"], host.pid)
        self.assertFalse(runtime_support.alive(receipt["process"]))
        self.assertEqual(runtime_support.read_json(self.job / "exit.json")["exit_code"], 3)
        output = (self.job / "stdout.log").read_text(encoding="utf-8")
        self.assertIn("MARK", output)
        self.assertIn("threads=1", output)
        self.assertIn("FAKE_ENV=1", output)  # lean.env overrides reach the Lean process
        if hasattr(os, "nice"):
            # `normal` leaves the niceness as inherited, so this shows only that the host did not change it.
            # No stand-in is run at a lowered priority: a below-normal one starves behind normal-priority research
            # load on the test machine, which is why every fixture here runs at `normal`. What the host asks of the
            # system for a lowered priority is read in test_the_host_starts_lean_at_the_priority_its_launch_file_names.
            self.assertIn(f"nice={os.nice(0)}", output)
        self.assertIn("WARN", (self.job / "stderr.log").read_text(encoding="utf-8"))

    def test_host_without_go_exits_on_cancel_or_dead_broker(self):
        host = self.launch(runtime_support.process_identity(os.getpid()))
        (self.job / "CANCEL").touch()
        self.assertEqual(host.wait(timeout=10), 1)
        self.assertFalse((self.job / "exit.json").exists())
        (self.job / "CANCEL").unlink()
        host = self.launch({"pid": os.getpid(), "birth": "not this process"})
        self.assertEqual(host.wait(timeout=10), 1)

    def test_go_written_as_the_broker_dies_still_starts_lean(self):
        # The broker writes GO once this host's identity is durable and can die right after it, between the
        # host's look for GO and its look at the broker. The next broker adopts that job as started, so a host
        # that ended here without an exit.json would leave the job failed; it must run Lean instead.
        self.write_launch({"pid": os.getpid(), "birth": "a broker that has died"})
        def died_after_go(identity):
            (self.job / "GO").touch()
            return False
        with patch.object(runtime_support, "alive", side_effect=died_after_go):
            self.assertEqual(lean_broker.job_host(self.job), 0)
        self.assertEqual(runtime_support.read_json(self.job / "exit.json")["exit_code"], 3)
        self.assertIn("MARK", (self.job / "stdout.log").read_text(encoding="utf-8"))

    def test_a_host_that_ends_on_a_defect_of_the_program_leaves_a_traceback(self):
        # A job host is detached, and its output, kept in host.log, is all that says why it ended. A launch file
        # without the broker's identity ends the host; the name of the missing key alone would not say where.
        self.write_launch(runtime_support.process_identity(os.getpid()))
        launch = runtime_support.read_json(self.job / "launch.json")
        del launch["broker"]
        runtime_support.write_json(self.job / "launch.json", launch)
        host = subprocess.run([sys.executable, "-B", str(lean_broker.SCRIPT), "_job", str(self.job)],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(host.returncode, 1)
        self.assertIn("Traceback", host.stderr)
        self.assertIn("KeyError: 'broker'", host.stderr)
        self.assertFalse((self.job / "exit.json").exists())

    def test_the_host_starts_lean_at_the_priority_its_launch_file_names(self):
        # lean.priority is below_normal unless an instance sets another, and every fixture here runs at `normal`. A
        # stand-in started at a lowered priority starves behind the test machine's load, so none is started here: this
        # process answers the call that would start Lean, and what the host asked of the system is read from it.
        lowered = {"below_normal": ("BELOW_NORMAL_PRIORITY_CLASS", 10), "idle": ("IDLE_PRIORITY_CLASS", 19)}
        (self.job / "GO").touch()

        class Started:
            pid = os.getpid()

            def wait(self):
                return 0

        for priority, (priority_class, niceness) in lowered.items():
            with self.subTest(priority=priority):
                self.write_launch(runtime_support.process_identity(os.getpid()), priority)
                asked = {}

                def start(argv, **options):
                    asked.update(options)
                    return Started()

                with patch.object(lean_broker.subprocess, "Popen", side_effect=start):
                    self.assertEqual(lean_broker.job_host(self.job), 0)
                if os.name == "nt":
                    every = (subprocess.NORMAL_PRIORITY_CLASS | subprocess.BELOW_NORMAL_PRIORITY_CLASS
                             | subprocess.IDLE_PRIORITY_CLASS)
                    self.assertEqual(asked["creationflags"] & every, getattr(subprocess, priority_class))
                else:
                    with patch.object(lean_broker.os, "nice") as nice:
                        asked["preexec_fn"]()  # what the host has the new process run before it becomes Lean
                    nice.assert_called_once_with(niceness)
                self.assertEqual(runtime_support.read_json(self.job / "exit.json")["exit_code"], 0)


class BrokerTests(BrokerFixture):
    def test_edit_before_ingestion_keeps_submissions_distinct(self):
        self.start_broker()
        path = self.session_file("s1", marker="BEFORE-INGESTION")
        original_hash = lean_broker.hashlib.sha256(path.read_bytes()).hexdigest()
        first = self.submit(path)
        source(path, marker="AFTER-INGESTION")
        second = self.submit(path)
        self.broker.ingest()
        first_job = self.broker.state["jobs"][first]
        second_job = self.broker.state["jobs"][second]
        self.assertEqual(first_job["source_sha256"], original_hash)
        self.assertNotEqual(first_job["source_sha256"], second_job["source_sha256"])
        self.assertFalse((self.paths.job(second) / "result.json").exists())
        self.broker.launch(first_job)
        first_result = lean_broker.job_record(self.paths, first)
        self.assertEqual(first_result["status"], "failed")
        self.assertIn("source changed after submission", first_result["reason"])
        self.until(lambda: self.finished(second))
        self.assertEqual(lean_broker.job_record(self.paths, second)["exit_code"], 0)
        self.assertIn("AFTER-INGESTION", (self.paths.job(second) / "stdout.log").read_text(encoding="utf-8"))

    def test_ingestion_restart_preserves_registration_and_duplicate_outcomes(self):
        # A request leaves the queue once a client can find it elsewhere: at once when it is answered
        # with a result, and otherwise when a state that holds it has been written. The broker is
        # stopped at each point at which a request is still in the queue; the next broker must lose
        # nothing, register nothing twice, and keep an answer that was given.
        #   unwritten: the request is registered, and no state that holds it has been written
        #   written:   that state has been written, and the request has not left the queue
        #   duplicate: the request has been answered as a duplicate, and has not left the queue
        for kind in ("job", "build"):
            for boundary in ("unwritten", "written", "duplicate"):
                with self.subTest(kind=kind, boundary=boundary), patch.object(lean_broker, "STATE_SECONDS", 3600):
                    self.start_broker()
                    root = self.instance / "sessions/s1/work" / f"{kind}-{boundary}"
                    target = source(root / "Target.lean", imports=(), marker=f"{kind}-{boundary}")
                    def enqueue():
                        return self.submit(target) if kind == "job" else self.build(root, [target])
                    original = enqueue()
                    identity = original
                    if boundary == "duplicate":
                        self.broker.ingest()
                        self.broker.save(now=True)  # the request it will be redirected to is registered and written
                        identity = enqueue()
                    request = self.paths.queue / (identity + ".json")
                    unlink = Path.unlink
                    def stop_before_ack(path, *args, **kwargs):
                        if path == request:
                            raise SystemExit("broker stopped before queue acknowledgement")
                        return unlink(path, *args, **kwargs)
                    if boundary == "unwritten":
                        self.broker.ingest()
                        self.broker.save()  # within the interval: nothing is written, and the request stays
                    else:
                        with patch.object(Path, "unlink", stop_before_ack), self.assertRaises(SystemExit):
                            self.broker.ingest()
                            self.broker.save(now=True)
                    self.assertTrue(request.exists())
                    saved = self.on_disk()
                    kept = "jobs" if kind == "job" else "builds"
                    folder = self.paths.job(identity) if kind == "job" else self.paths.build(identity)
                    self.assertEqual(identity in saved[kept], boundary == "written")
                    self.assertEqual(original in saved[kept], boundary != "unwritten")
                    if boundary == "duplicate":
                        outcome = runtime_support.read_json(folder / "result.json")
                        self.assertEqual(outcome["duplicate_of"], original)
                        # Replay must keep this receipt even when the content no
                        # longer matches the request to which it was redirected.
                        source(target, imports=(), marker=f"{kind}-{boundary}-edited")
                    if boundary == "unwritten":
                        # What a client sees of a job that only the stopped broker knew: it is not unknown.
                        self.assertEqual(lean_broker.job_record(self.paths, identity),
                                         {"id": identity, "status": "submitted"})
                    self.start_broker()
                    self.broker.ingest()
                    if boundary == "unwritten":
                        # Registered again from the request, which stays until this broker has written it.
                        self.assertTrue(request.exists())
                        self.assertEqual(self.broker.state[kept][identity]["status"], "queued")
                        self.assertFalse((folder / "result.json").exists())
                        self.assertEqual(lean_broker.job_record(self.paths, identity)["status"], "submitted")
                        self.broker.save(now=True)
                    else:
                        self.assertEqual(self.broker.state["jobs"], saved["jobs"])
                        self.assertEqual(self.broker.state["builds"], saved["builds"])
                    self.assertFalse(request.exists())
                    if boundary == "duplicate":
                        self.assertEqual(lean_broker.job_record(self.paths, identity), outcome)
                    else:
                        self.assertFalse((folder / "result.json").exists())
                        self.assertEqual(lean_broker.job_record(self.paths, identity)["status"], "queued")
                        with patch.object(lean_broker, "ensure_broker", return_value={}), \
                                contextlib.redirect_stderr(io.StringIO()):
                            self.assertEqual(lean_broker.wait(self.paths, identity, timeout=0), 124)
                    self.until(lambda: lean_broker.job_record(self.paths, original)["status"] in lean_broker.FINISHED)
                    final = lean_broker.job_record(self.paths, original)
                    if boundary == "duplicate":
                        self.assertEqual(final["status"], "failed")
                        self.assertIn("source changed", final["reason"])
                    else:
                        self.assertEqual(final["status"], "finished")
                    out = io.StringIO()
                    with patch.object(lean_broker, "ensure_broker", return_value={}), \
                            contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(lean_broker.wait(self.paths, identity, timeout=1),
                                         3 if boundary == "duplicate" else 0)
                    if boundary != "duplicate":
                        self.assertIn(f"{kind}-{boundary}", out.getvalue())

    def test_a_request_registered_while_its_record_is_read_is_not_unknown(self):
        # The broker writes a state that holds a request and then removes the request from the queue. A
        # client that read the state just before that write and looks at the queue just after the removal
        # must still find the job; `wait` would otherwise end with "unknown job" for a job that is queued.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        original_read = lean_broker.read_json
        registered = []
        def register_after_the_read(path, *args, **kwargs):
            value = original_read(path, *args, **kwargs)
            if Path(path) == self.paths.state and not registered:
                registered.append(job_id)
                self.broker.ingest()
                self.broker.save(now=True)
            return value
        with patch.object(lean_broker, "read_json", side_effect=register_after_the_read):
            record = lean_broker.job_record(self.paths, job_id)
        self.assertEqual(registered, [job_id])
        self.assertFalse((self.paths.queue / (job_id + ".json")).exists())
        self.assertEqual(record, {"id": job_id, "status": "submitted"})
        self.assertEqual(lean_broker.job_record(self.paths, job_id)["status"], "queued")

    def test_a_request_whose_removal_is_refused_keeps_its_answer_and_leaves_at_the_next_poll(self):
        # On Windows a file that another process has open can refuse removal for a moment. A request that
        # was answered with a result then stays in the queue until the next poll. The refusal is no fault
        # of the request, so the answer stands and the broker goes on.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        lean_broker.cancel(self.paths, job_id)  # before registration: the request is answered with a result
        request = self.paths.queue / (job_id + ".json")
        unlink = Path.unlink
        def refused(path, *args, **kwargs):
            if path == request:
                raise PermissionError("the file is in use by another process")
            return unlink(path, *args, **kwargs)
        with patch.object(Path, "unlink", refused):
            self.broker.ingest()
        self.assertTrue(request.exists())
        self.assertEqual(lean_broker.job_record(self.paths, job_id)["status"], "cancelled")
        self.broker.ingest()
        self.assertFalse(request.exists())
        self.assertEqual(lean_broker.job_record(self.paths, job_id)["status"], "cancelled")
        self.assertNotIn(job_id, self.broker.state["jobs"])

    def test_a_request_the_broker_cannot_take_is_answered_as_failed_and_leaves_the_queue(self):
        # A request is a file that a client wrote into the queue. One that lacks what a request holds, or
        # whose name is no job ID, must not end the broker: where it names a job it is answered with a
        # failed result that says why, and it leaves the queue either way.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        request = self.paths.queue / (job_id + ".json")
        content = runtime_support.read_json(request)
        del content["expect_mb"]
        runtime_support.write_json(request, content)
        runtime_support.write_json(self.paths.queue / "not-a-job.json", content)
        self.broker.ingest()
        self.assertEqual(list(self.paths.queue.glob("*.json")), [])
        self.assertNotIn(job_id, self.broker.state["jobs"])
        record = lean_broker.job_record(self.paths, job_id)
        self.assertEqual(record["status"], "failed")
        self.assertIn("request rejected", record["reason"])
        self.assertIn("expect_mb", record["reason"])
        self.assertEqual([p.name for p in self.paths.jobs.iterdir()], [job_id])  # no folder for a name that is no job ID
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(lean_broker.wait(self.paths, job_id, timeout=0), 3)
        self.assertIn("request rejected", err.getvalue())

    def test_a_request_without_a_key_that_every_request_carries_is_refused_by_the_name_of_the_key(self):
        # The clients write `session` and `submitted_at` into every request and `fresh_targets` into the request
        # of a build (submit, build), and the broker reads them without a default. A request that lacks one is
        # answered as failed with the name of the key, as one without `expect_mb` is, and nothing is registered.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        target = source(root / "Target.lean", imports=())
        refused = {}
        for key in ("session", "submitted_at", "fresh_targets"):
            if key == "fresh_targets":
                refused[key] = self.build(root, [target])
            else:
                refused[key] = self.submit(self.session_file("s1"), expect_mb=40)
            request = self.paths.queue / (refused[key] + ".json")
            content = runtime_support.read_json(request)
            del content[key]
            runtime_support.write_json(request, content)
        self.broker.ingest()
        self.assertEqual(list(self.paths.queue.glob("*.json")), [])
        self.assertEqual((self.broker.state["jobs"], self.broker.state["builds"]), ({}, {}))
        for key, identity in refused.items():
            with self.subTest(key=key):
                record = lean_broker.job_record(self.paths, identity)
                self.assertEqual(record["status"], "failed")
                self.assertIn(f"request rejected: '{key}'", record["reason"])

    def test_first_closure_is_calibrated_then_the_job_runs_and_is_measured(self):
        self.write_settings(calibration_expect_mb=300, threads=2)
        self.start_broker()
        path = self.session_file("s1", alloc_mb=200, marker="OUT-A", sleep=1)
        job_id = self.submit(path, expect_mb=260)
        self.until(lambda: self.jobs("running"))
        running = self.jobs("running")
        self.assertEqual([j["kind"] for j in running], ["calibration"])
        # The calibration compile is reserved at calibration_expect_mb and with one thread, whatever lean.threads is.
        self.assertEqual((running[0]["expect_mb"], running[0]["reserve"]["certain_mb"], running[0]["threads"]), (300, 300, 1))
        self.assertEqual(self.broker.state["jobs"][job_id]["waiting_for"], running[0]["id"])
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        entry = runtime_support.read_json(self.paths.calibration)["entries"][job["closure"]]
        self.assertEqual(entry["imports"], ["Mathlib.Data.Nat.Basic"])
        self.assertIn("4.0.0-fake", entry["version"])
        # The entry names its environment as `status` does, so a session can tell it from one measured before a change.
        self.assertEqual((entry["environment_key"], entry["direct"]), (self.broker.state["environment_key"], False))
        self.assertGreater(entry["baseline_mb"], 10)
        self.assertLess(entry["baseline_mb"], 60)
        self.assertEqual(job["status"], "finished")
        self.assertEqual(job["exit_code"], 0)
        self.assertGreater(job["measured"]["peak_mb"], 200)
        self.assertAlmostEqual(job["measured"]["excess_mb"], job["measured"]["peak_mb"] - entry["baseline_mb"], places=0)
        self.assertEqual(entry["excess_mb"], [job["measured"]["excess_mb"]])
        self.assertIn("OUT-A", (self.paths.job(job_id) / "stdout.log").read_text(encoding="utf-8"))
        self.assertEqual(runtime_support.read_json(self.paths.job(job_id) / "result.json")["status"], "finished")
        self.assertAlmostEqual(job["measured"]["estimate_ratio"], job["measured"]["peak_mb"] / 260, places=1)
        # The same closure is not calibrated twice.
        second = self.submit(self.session_file("s1", "B.lean"), expect_mb=40)
        self.until(lambda: self.finished(second))
        self.assertEqual(len(self.calibrations()), 1)
        # The broker is the parent of every job host and takes the exit of each one that has ended. A host left
        # untaken stays a zombie on POSIX, and an open handle on Windows, for as long as the broker lives. Three
        # hosts have run here; the last ends just after it has written its exit, so a later poll takes it.
        self.until(lambda: not self.broker.hosts)

    def test_a_module_file_and_a_plain_file_with_the_same_imports_have_baselines_of_their_own(self):
        # A `module` file reads only the public part of what it imports and loads less of it than a plain file
        # (reference/lean-broker.md). Reserved with a baseline that was measured with a plain file, it would hold
        # memory that it never takes. So each way of reading has a key of its own, a calibration compile of its
        # own, whose file is of that kind, and an entry of its own. A `module` file with an `import all` reads
        # private data and goes with the plain files.
        self.start_broker()
        plain = self.compiled(self.session_file("s1", "Plain.lean"))
        module = self.compiled(self.session_file("s1", "Module.lean", module=True))
        prying = self.compiled(self.session_file("s1", "Prying.lean", imports=("all Mathlib.Data.Nat.Basic",), module=True))
        self.assertEqual([job["reads"] for job in (plain, module, prying)], ["full", "public", "full"])
        environment, imports = self.broker.environment_identity(), ["Mathlib.Data.Nat.Basic"]
        keys = {"full": lean_broker.closure_key(environment, imports),
                "public": lean_broker.closure_key(environment, imports, False, "public")}
        self.assertEqual([job["closure"] for job in (plain, module, prying)], [keys["full"], keys["public"], keys["full"]])
        self.assertEqual(sorted((job["closure"], job["reads"], Path(job["source"]).read_text(encoding="utf-8"))
                                for job in self.calibrations()),
                         sorted([(keys["full"], "full", "import Mathlib.Data.Nat.Basic\n"),
                                 (keys["public"], "public", "module\nimport Mathlib.Data.Nat.Basic\n")]))
        # The table names the way in each entry, for a session that looks for the baseline of its own file.
        table = runtime_support.read_json(self.paths.calibration)["entries"]
        self.assertEqual({key: (entry["reads"], entry["imports"], entry["estimated"]) for key, entry in table.items()},
                         {keys["full"]: ("full", imports, False), keys["public"]: ("public", imports, False)})
        # A later compile is measured against the baseline of its own way and reserved with it. The stand-in takes
        # the same memory for both kinds of file, so the two baselines are set apart by hand.
        self.broker.calibration.entry(keys["full"])["baseline_mb"] = 23.0
        self.broker.calibration.entry(keys["public"])["baseline_mb"] = 11.0
        later = [self.compiled(self.session_file("s1", name, module=written_as_module))
                 for name, written_as_module in (("LaterPlain.lean", False), ("LaterModule.lean", True))]
        self.assertEqual([job["measured"]["baseline_mb"] for job in later], [23.0, 11.0])
        self.assertEqual([self.broker.reserve({**job, "status": "queued"})[0] for job in later], [23.0, 11.0])
        self.assertEqual(len(self.calibrations()), 2)

    def test_memory_budget_pools_spreads_and_queues_the_rest(self):
        self.start_broker()
        estimate = 360  # two summed estimates exceed the budget; two pooled reservations do not
        self.assertGreater(2 * estimate, self.budget)
        path = self.session_file("s1", alloc_mb=20, sleep=2)
        first = self.submit(path, expect_mb=estimate)
        self.until(lambda: self.broker.calibration.baseline(self.broker.state["jobs"][first]["closure"]) is not None)
        others = [self.submit(self.session_file("s1", f"{n}.lean", alloc_mb=20, sleep=2), expect_mb=estimate) for n in "BC"]
        self.until(lambda: len(self.jobs("running")) == 2)
        self.broker.tick()
        self.assertEqual(len(self.jobs("running")), 2)
        self.assertEqual(len(self.jobs("queued")), 1)
        waiting = self.jobs("queued")[0]
        self.assertGreater(waiting["reserve"]["total_mb"], self.budget)
        self.assertLess(waiting["reserve"]["total_mb"], 3 * estimate)  # still well under three summed estimates
        self.until(lambda: all(self.finished(j) for j in [first, *others]))
        self.assertTrue(all(self.broker.state["jobs"][j]["exit_code"] == 0 for j in [first, *others]))

    def test_a_closure_reserves_with_its_measured_spread_once_two_excesses_differ(self):
        # The memory rule takes the spread the broker has observed for a closure's excess (reference/lean-broker.md);
        # default_spread stands in until two excesses are recorded and while they do not differ.
        self.start_broker()
        calibration, default = self.broker.calibration, self.broker.config["default_spread"]
        calibration.record_baseline("closure", {"imports": []}, 400, 1)
        job = {"kind": "compile", "closure": "closure", "expect_mb": 1000, "status": "queued", "measured": None}
        def reserves_with(spread):
            for reserved, expected in zip(self.broker.reserve(job), lean_broker.reservation(1000, 400, spread)):
                self.assertAlmostEqual(reserved, expected)
        reserves_with(default)
        calibration.record_job("closure", 100, 1)
        reserves_with(default)
        calibration.record_job("closure", 100, 1)
        reserves_with(default)
        calibration.record_job("closure", 200, 1)
        with patch.object(lean_broker.statistics, "pstdev", wraps=lean_broker.statistics.pstdev) as deviation:
            for _ in range(2):
                reserves_with(2 ** 0.5 / 4)  # excesses 100, 100 and 200: a deviation of 47.1 over a mean of 133.3
            deviation.assert_called_once()
        # The table keeps the last HISTORY samples of a closure, and the spread is theirs: the table is written
        # whole after each compile and does not grow with every one. Once that many equal excesses have pushed
        # the differing ones out, nothing differs, and default_spread stands in again.
        for _ in range(lean_broker.HISTORY):
            calibration.record_job("closure", 300, 1)
        kept = calibration.entry("closure")
        self.assertEqual((len(kept["excess_mb"]), len(kept["seconds"])), (lean_broker.HISTORY, lean_broker.HISTORY))
        reserves_with(default)

    def serial(self, jobs):
        """Tick through the jobs and confirm that no two of them ever run at once."""
        self.until(lambda: self.jobs("running"))
        def all_finished_serially():
            self.assertLessEqual(len(self.jobs("running")), 1)
            return all(self.finished(j) for j in jobs)
        self.until(all_finished_serially)

    def test_thread_budget_limits_parallelism(self):
        # Memory is ample (two of these fit the 700 MiB budget easily); only the threads can serialize them.
        self.write_settings(cpu_threads_budget=2, threads=2)
        self.start_broker()
        warm = self.submit(self.session_file("s1", "warm.lean", sleep=0.2), expect_mb=30)
        self.until(lambda: self.finished(warm))
        jobs = [self.submit(self.session_file("s1", f"{n}.lean", sleep=1.5), expect_mb=30) for n in "AB"]
        self.serial(jobs)
        argv = runtime_support.read_json(self.paths.job(jobs[0]) / "launch.json")["argv"]
        self.assertIn("--threads=2", argv)
        self.assertEqual(argv[-1], str(self.instance / "sessions/s1/work/A.lean"))
        self.write_settings(cpu_threads_budget=4)
        time.sleep(0.02)
        pair = [self.submit(self.session_file("s1", f"{n}.lean", sleep=1.5), expect_mb=30) for n in "CD"]
        self.until(lambda: len(self.jobs("running")) == 2)
        self.until(lambda: all(self.finished(j) for j in pair))

    def test_a_job_exceeding_both_budgets_alone_still_runs_alone(self):
        self.write_settings(cpu_threads_budget=1, threads=3, memory_budget_mb=50)
        self.start_broker()
        jobs = [self.submit(self.session_file("s1", f"{n}.lean", sleep=1), expect_mb=400) for n in "AB"]
        self.serial(jobs)
        self.assertTrue(all(self.broker.state["jobs"][j]["exit_code"] == 0 for j in jobs))

    def test_first_fit_lets_small_jobs_pass_and_aging_stops_starvation(self):
        self.start_broker()
        warm = self.submit(self.session_file("s1", "warm.lean", sleep=0.2), expect_mb=25)
        self.until(lambda: self.finished(warm))
        # The big job outlasts every step below on any machine; the test ends it by a cancellation.
        big = self.submit(self.session_file("s1", "big.lean", sleep=60), expect_mb=500)
        self.until(lambda: self.broker.state["jobs"][big]["status"] == "running")
        head = self.submit(self.session_file("s1", "head.lean", sleep=0.3), expect_mb=500)
        # Establish the head's queue position before later submissions. Windows
        # can give several files the same timestamp; random request IDs then
        # legitimately decide their ingestion order within that tied batch.
        self.until(lambda: head in self.broker.state['jobs'])
        passes = self.broker.config["max_passes"]
        small = [self.submit(self.session_file("s1", f"small{n}.lean", sleep=0.4), expect_mb=40)
                 for n in range(passes + 2)]
        # The head cannot fit beside the big job; small jobs pass it, but only max_passes of them.
        self.until(lambda: self.broker.state["jobs"][head]["passed"] == passes)
        self.assertEqual(self.broker.state["jobs"][head]["status"], "queued")
        self.assertGreater(self.broker.state["jobs"][head]["reserve"]["total_mb"], self.budget)
        # The small jobs that passed the head end, and the big job alone is running: the budgets have room for
        # another small job, and none starts, because the head has closed the queue behind it.
        self.until(lambda: sum(self.finished(j) for j in small) >= passes)
        self.assertEqual(self.broker.state["jobs"][head]["status"], "queued")
        self.assertEqual(sum(self.broker.state["jobs"][j]["started_at"] is not None for j in small), passes)
        # The head starts once the big job has ended, here by a cancellation, and not before.
        lean_broker.cancel(self.paths, big)
        self.until(lambda: self.finished(head))
        self.assertGreaterEqual(self.broker.state["jobs"][head]["started_at"],
                                self.broker.state["jobs"][big]["finished_at"] - 0.5)
        self.until(lambda: all(self.finished(j) for j in small))
        self.assertTrue(all(self.broker.state["jobs"][j]["exit_code"] == 0 for j in small))

    def test_duplicate_submission_returns_the_running_job(self):
        self.start_broker()
        path = self.session_file("s1", sleep=2)
        first = self.submit(path, expect_mb=40)
        self.until(lambda: self.broker.state["jobs"].get(first))
        second = self.submit(path, expect_mb=40)
        with patch.object(lean_broker, "request_state", side_effect=lambda paths: self.broker.tick()):
            record = lean_broker.job_record(self.paths, second, current=True)
        self.assertEqual(record["duplicate_of"], first)
        self.assertEqual(runtime_support.read_json(self.paths.job(second) / "result.json"), record)
        self.assertNotIn(second, self.broker.state["jobs"])
        self.assertEqual(lean_broker.job_record(self.paths, second)["status"], "duplicate")
        # Another session compiling the same file is not a duplicate.
        third = self.submit(path, expect_mb=40, session="s2")
        self.until(lambda: self.broker.state["jobs"].get(third))
        self.until(lambda: self.finished(first) and self.finished(third))
        self.assertEqual(self.broker.state["jobs"][first]["exit_code"], 0)

    def test_single_file_resubmitted_under_a_new_lean_does_not_follow_an_old_host(self):
        self.start_broker()
        path = self.session_file("s1", sleep=30)
        original = self.submit(path)
        self.until(lambda: self.broker.state["jobs"][original]["status"] == "running")
        old = self.broker.state["environment_key"]
        self.write_settings(version_command=[sys.executable, "-c", "print('another Lean')"])
        self.start_broker()
        self.assertEqual(self.broker.state["environment_key"], old)
        self.assertEqual(self.broker.state["version"], "another Lean")
        self.assertEqual(self.broker.state["jobs"][original]["status"], "running")
        again = self.submit(path)
        self.broker.ingest()
        self.assertIn(again, self.broker.state["jobs"])
        self.assertFalse(lean_broker.result_file(self.paths, again).exists())
        lean_broker.cancel(self.paths, original)
        lean_broker.cancel(self.paths, again)
        self.until(lambda: self.finished(original) and self.finished(again))

    def test_orphaned_job_is_cancelled_and_its_process_tree_terminated(self):
        self.start_broker()
        state = runtime_support.read_json(self.instance / "runner/state.json")
        state["sessions"]["s1"] = {"role": "attempt", "status": "running", "host": None, "cli": None}
        runtime_support.write_json(self.instance / "runner/state.json", state)
        job_id = self.submit(self.session_file("s1", sleep=30), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"][job_id]["status"] == "running" and self.broker.state["jobs"][job_id].get("pid"))
        pid = self.broker.state["jobs"][job_id]["pid"]
        lean = self.broker.state["jobs"][job_id]["lean"]
        self.assertTrue(runtime_support.alive(lean))
        state["sessions"]["s1"]["status"] = "integrated"
        runtime_support.write_json(self.instance / "runner/state.json", state)
        self.until(lambda: self.finished(job_id), limit=20)
        job = self.broker.state["jobs"][job_id]
        self.assertEqual(job["status"], "cancelled")
        self.assertIn("ended", job["reason"])
        self.assertFalse(runtime_support.alive(lean))
        self.assertNotIn(pid, [p for p in lean_broker.process_tree(os.getpid())])
        # A cancelled job leaves no sample in the closure history.
        entry = self.broker.calibration.entry(job["closure"])
        self.assertEqual(entry["excess_mb"], [])

    def test_every_status_of_an_ended_session_cancels_its_compiles(self):
        # The runner records a session whose CLI has ended as ended, publishing or integrated, or as failed;
        # under each status a compile has no reader. A running session with no CLI yet keeps its compile.
        self.start_broker()
        statuses = ("ended", "publishing", "integrated", "failed")
        state = runtime_support.read_json(self.instance / "runner/state.json")
        for n, status in enumerate(statuses):
            state["sessions"][f"s{n}"] = {"role": "attempt", "status": status, "host": None, "cli": None}
        state["sessions"]["live"] = {"role": "attempt", "status": "running", "host": None, "cli": None}
        runtime_support.write_json(self.instance / "runner/state.json", state)
        jobs = {status: self.submit(self.session_file(f"s{n}"), expect_mb=40, session=f"s{n}")
                for n, status in enumerate(statuses)}
        kept = self.submit(self.session_file("live"), expect_mb=40, session="live")
        with patch.object(lean_broker, "available_memory", return_value=0):  # the machine gate holds every start
            self.broker.tick()
        for status, job_id in jobs.items():
            with self.subTest(status=status):
                job = self.broker.state["jobs"][job_id]
                self.assertEqual(job["status"], "cancelled")
                self.assertIn(f"ended ({status})", job["reason"])
        self.assertEqual(self.broker.state["jobs"][kept]["status"], "queued")

    def test_job_of_a_dead_session_is_cancelled_but_a_live_one_is_kept(self):
        self.start_broker()
        gone = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
        dead = {"pid": int(gone.stdout), "birth": "a process that has exited"}
        live = runtime_support.process_identity(os.getpid())
        state = runtime_support.read_json(self.instance / "runner/state.json")
        state["sessions"]["s1"] = {"role": "attempt", "status": "running", "host": dead, "cli": live}
        state["sessions"]["s2"] = {"role": "attempt", "status": "running", "host": dead, "cli": dead}
        runtime_support.write_json(self.instance / "runner/state.json", state)
        kept = self.submit(self.session_file("s1", sleep=2), expect_mb=40, session="s1")
        dropped = self.submit(self.session_file("s2", sleep=30), expect_mb=40, session="s2")
        self.until(lambda: self.finished(dropped))
        self.assertEqual(self.broker.state["jobs"][dropped]["status"], "cancelled")
        self.assertIn("no longer alive", self.broker.state["jobs"][dropped]["reason"])
        self.until(lambda: self.finished(kept))
        self.assertEqual(self.broker.state["jobs"][kept]["status"], "finished")

    def test_failed_calibration_lets_the_waiting_job_run_on_its_own_estimate(self):
        self.start_broker()
        job_id = self.submit(self.session_file("s1", imports=("Missing.Module",)), expect_mb=40)
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        calibration = self.calibrations()[0]
        self.assertEqual((calibration["status"], calibration["exit_code"]), ("finished", 1))
        self.assertIsNone(self.broker.calibration.baseline(job["closure"]))
        self.assertEqual(self.broker.calibration.entry(job["closure"])["failed"]["exit_code"], 1)
        self.assertEqual((job["status"], job["exit_code"], job["waiting_for"]), ("finished", 1, None))
        self.assertEqual(len(self.calibrations()), 1)
        self.assertEqual(job["reserve"]["certain_mb"], 40)  # no baseline: the whole estimate is reserved
        self.assertIn("unknown module", (self.paths.job(job_id) / "stdout.log").read_text(encoding="utf-8"))

    def test_unrunnable_calibration_releases_its_waiting_job(self):
        # A Lean that cannot start gives no calibration verdict; the waiting compile must still reach its own outcome.
        self.write_settings(command=[str(self.root / "no-such-lean")], priority="idle")
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        calibrations = self.calibrations()
        self.assertEqual([(j["status"], j["exit_code"]) for j in calibrations], [("failed", None)])
        self.assertIsNone(self.broker.calibration.entry(job["closure"]))  # nothing recorded: a later compile calibrates again
        self.assertEqual((job["status"], job["exit_code"]), ("failed", None))
        self.assertTrue(job["launch_error"])
        # lean.priority reaches a compile through the launch file that the broker writes for its host; what the host
        # then asks of the system is read in JobHostTests. No Lean starts here, so nothing runs at the lowered priority.
        launches = [runtime_support.read_json(self.paths.job(j["id"]) / "launch.json") for j in calibrations + [job]]
        self.assertEqual([launch["priority"] for launch in launches], ["idle", "idle"])

    def test_a_calibration_cancelled_before_it_starts_releases_its_waiting_job(self):
        # The compile that waited for it goes ahead on its own estimate, and no other calibration takes its place.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        with patch.object(lean_broker, "available_memory", return_value=0):  # the machine gate holds every start
            self.broker.tick()
            [calibration] = self.calibrations()
            lean_broker.cancel(self.paths, calibration["id"])
            self.broker.tick()
        self.assertEqual((calibration["status"], calibration["started_at"]), ("cancelled", None))
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        self.assertEqual((job["status"], job["exit_code"]), ("finished", 0))
        self.assertEqual(self.calibrations(), [calibration])
        self.assertIsNone(self.broker.calibration.entry(job["closure"]))

    def test_cancellation_before_collection_discards_a_successful_calibration(self):
        self.start_broker()
        job_id = self.submit(self.session_file("s1"))
        self.broker.ingest()
        [calibration] = self.broker.waiting()
        calibration.update(status="running", measured={"peak_mb": 30, "current_mb": 30})
        folder = self.paths.job(calibration["id"])
        runtime_support.write_json(folder / "exit.json", {"exit_code": 0})
        (folder / "CANCEL").touch()
        self.broker.collect()
        self.assertEqual((calibration["status"], calibration["exit_code"]), ("cancelled", 0))
        self.assertFalse(self.broker.calibration.known(calibration["closure"]))
        self.assertEqual([j["id"] for j in self.broker.waiting()], [job_id])

    def test_crashed_calibration_is_not_a_verdict_on_its_imports(self):
        # Lean rejecting the imports is recorded for the closure. A calibration ended by a signal or by a
        # Windows crash code failed to execute, so the next compile with those imports calibrates again.
        self.start_broker()
        for code, verdict in ((1, True), (-9, False), (0xC0000005, False)):
            with self.subTest(code=code):
                job = self.broker.calibration_job(f"closure{code}", ["Mathlib.Data.Nat.Basic"])
                job.update(status="running", started_at=time.time())
                self.broker.finish(job, {"exit_code": code})
                self.assertEqual(job["status"], "finished")
                self.assertEqual(self.broker.calibration.known(job["closure"]), verdict)

    def test_a_calibration_that_no_broker_measured_to_its_end_gives_no_baseline(self):
        # The state is written when a compile starts and then at most every STATE_SECONDS. Of a calibration
        # that was running when its broker died, the next broker has the peak last written, here that of
        # the start. Taken as the baseline, it would be reserved for every later compile with those imports.
        # The compile can end while no broker is alive, or after the next broker has started and before that
        # broker has read its memory once. The second is made here: the exit is kept from the starting broker.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        self.until(lambda: self.jobs("running"))
        calibration = self.jobs("running")[0]
        self.assertEqual(calibration["kind"], "calibration")
        self.wait_gone(calibration["host"], limit=30)  # no poll meanwhile: the broker that started it has died
        exit_file = self.paths.job(calibration["id"]) / "exit.json"
        aside = exit_file.with_name("exit.aside")
        exit_file.replace(aside)  # the folder as a broker finds it that starts while the compile is still running
        self.start_broker()
        aside.replace(exit_file)  # the compile ends before the first poll of that broker
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        self.assertEqual(self.broker.state["jobs"][calibration["id"]]["exit_code"], 0)
        self.assertIsNone(self.broker.calibration.entry(job["closure"]))
        self.assertEqual((job["status"], job["exit_code"]), ("finished", 0))
        self.assertEqual(job["reserve"]["certain_mb"], 40)  # no baseline: the whole estimate is reserved
        # The next compile with those imports has them measured.
        second = self.submit(self.session_file("s1", "B.lean"), expect_mb=40)
        self.until(lambda: self.finished(second))
        self.assertGreater(self.broker.calibration.baseline(job["closure"]), 10)

    def test_a_compile_whose_memory_was_never_read_gives_neither_a_baseline_nor_an_excess(self):
        # The broker reads a compile's memory at its polls, and a compile can begin and end between two of them: a
        # short one, or any one while the broker asks lake for Lean's environment after a change of the settings.
        # Its peak of 0.0 is then no measurement. Kept as the baseline of its imports, it would leave every later
        # compile of them without a certain part and be fitted to for the baselines of other sets; kept as an
        # excess, it would stand among the measured ones that the spread is made from and that sessions read.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        self.until(lambda: self.jobs("running"))
        calibration = self.jobs("running")[0]
        self.assertEqual(calibration["kind"], "calibration")
        self.wait_gone(calibration["host"], limit=30)  # no poll meanwhile: the compile ends with its memory unread
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        self.assertEqual((calibration["exit_code"], calibration["measured"]["peak_mb"]), (0, 0.0))
        self.assertIsNone(self.broker.calibration.entry(job["closure"]))
        self.assertEqual((job["status"], job["exit_code"]), ("finished", 0))
        self.assertEqual(job["reserve"]["certain_mb"], 40)  # no baseline: the whole estimate is reserved
        # The next compile with those imports has them measured, and its own excess is recorded.
        second = self.compiled(self.session_file("s1", "B.lean"))
        entry = self.broker.calibration.entry(job["closure"])
        self.assertGreater(entry["baseline_mb"], 10)
        self.assertEqual(entry["excess_mb"], [second["measured"]["excess_mb"]])
        # A compile of those imports whose memory is never read has no excess, and none is added to the table.
        third = self.submit(self.session_file("s1", "C.lean"), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"].get(third, {}).get("status") == "running")
        unread = self.broker.state["jobs"][third]
        self.wait_gone(unread["host"], limit=30)
        self.until(lambda: self.finished(third))
        self.assertEqual((unread["exit_code"], unread["measured"]["peak_mb"]), (0, 0.0))
        self.assertEqual(unread["measured"]["baseline_mb"], entry["baseline_mb"])
        self.assertNotIn("excess_mb", unread["measured"])
        self.assertEqual(entry["excess_mb"], [second["measured"]["excess_mb"]])

    def test_failed_and_cancelled_jobs_report_their_own_exit_codes(self):
        self.start_broker()
        self.broker.config["cpu_threads_budget"] = 1
        blocker = self.submit(self.session_file("s1", "block.lean", sleep=30), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"][blocker]["status"] == "running")
        vanishing = self.session_file("s1", "gone.lean")
        job_id = self.submit(vanishing, expect_mb=40)
        self.until(lambda: self.broker.state["jobs"].get(job_id, {}).get("status") == "queued")
        vanishing.unlink()
        self.broker.config["cpu_threads_budget"] = 4
        self.until(lambda: self.finished(job_id))
        self.assertEqual(self.broker.state["jobs"][job_id]["status"], "failed")
        self.assertIn("does not exist", self.broker.state["jobs"][job_id]["reason"])
        with patch.object(lean_broker, "ensure_broker", return_value={}), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(lean_broker.wait(self.paths, job_id), 3)
        self.assertIn('"status": "failed"', err.getvalue())
        lean_broker.cancel(self.paths, blocker)
        self.until(lambda: self.finished(blocker))
        with patch.object(lean_broker, "ensure_broker", return_value={}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lean_broker.wait(self.paths, blocker), 4)

    def test_lost_job_host_fails_the_job_with_the_reason(self):
        self.start_broker()
        job_id = self.submit(self.session_file("s1", sleep=30), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"][job_id]["status"] == "running" and self.broker.state["jobs"][job_id].get("pid"))
        job = self.broker.state["jobs"][job_id]
        lean_broker.terminate_tree(job["host"]["pid"])  # the host and its Lean, with no exit.json written
        # Lean sleeps for 30 seconds: the job ends within 20 only if terminating the host reached its child.
        self.until(lambda: self.finished(job_id), limit=20)
        self.assertEqual(job["status"], "failed")
        self.assertIn("without recording an exit", job["reason"])
        self.assertFalse((self.paths.job(job_id) / "exit.json").exists())

    def test_exit_written_as_the_host_ends_is_not_lost(self):
        # The host writes exit.json and then ends. A broker that finds no exit.json and then no live host
        # may have looked between the two, so it must look for the exit once more before failing the job.
        self.start_broker()
        job_id = self.submit(self.session_file("s1", exit=5), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"][job_id]["status"] == "running")
        job = self.broker.state["jobs"][job_id]
        exit_file = self.paths.job(job_id) / "exit.json"
        aside = exit_file.with_name("exit.aside")
        self.wait_gone(job["host"], limit=30)
        exit_file.replace(aside)  # the folder as the broker saw it just before the host wrote its exit
        def host_ended_meanwhile(identity):
            if identity == job["host"] and aside.exists():
                aside.replace(exit_file)
            return runtime_support.alive(identity)
        with patch.object(lean_broker, "alive", side_effect=host_ended_meanwhile):
            self.broker.tick()
        self.assertEqual((job["status"], job["exit_code"]), ("finished", 5))

    def test_finished_jobs_are_pruned_from_the_state_but_keep_their_results(self):
        self.start_broker()
        with patch.object(lean_broker, "KEEP_FINISHED", 1):
            first = self.submit(self.session_file("s1", "A.lean"), expect_mb=40)
            self.until(lambda: self.finished(first))
            second = self.submit(self.session_file("s1", "B.lean"), expect_mb=40)
            self.until(lambda: self.finished(second))
        self.assertNotIn(first, self.broker.state["jobs"])
        self.assertIn(second, self.broker.state["jobs"])
        self.assertEqual(lean_broker.job_record(self.paths, first)["status"], "finished")

    def test_queued_job_is_cancelled_on_request_before_it_starts(self):
        self.start_broker()
        blocker = self.submit(self.session_file("s1", "block.lean", sleep=3), expect_mb=40)
        self.until(lambda: self.jobs("running") and self.broker.calibration.baseline(self.broker.state["jobs"][blocker]["closure"]))
        self.until(lambda: self.broker.state["jobs"][blocker]["status"] == "running")
        self.write_settings(cpu_threads_budget=1)
        waiting = self.submit(self.session_file("s1", "wait.lean"), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"].get(waiting, {}).get("status") == "queued")
        lean_broker.cancel(self.paths, waiting)
        self.until(lambda: self.finished(waiting))
        self.assertEqual(self.broker.state["jobs"][waiting]["status"], "cancelled")
        self.assertEqual(lean_broker.job_record(self.paths, waiting)["status"], "cancelled")
        # Cancelled while queued: Lean was never started for it.
        self.assertIsNone(self.broker.state["jobs"][waiting]["started_at"])
        self.assertFalse((self.paths.job(waiting) / "launch.json").exists())
        self.assertEqual(self.broker.state["jobs"][blocker]["status"], "running")
        unread = self.submit(self.session_file("s1", "unread.lean"), expect_mb=40)
        self.assertEqual(lean_broker.cancel(self.paths, unread)["cancelled"], "requested")
        self.broker.tick()
        self.assertNotIn(unread, self.broker.state["jobs"])
        self.assertEqual(lean_broker.job_record(self.paths, unread)["status"], "cancelled")
        self.assertFalse((self.paths.job(unread) / "launch.json").exists())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lean_broker.wait(self.paths, unread, timeout=0), 4)

    def test_settings_reload_live_and_keep_the_last_good_configuration(self):
        self.start_broker()
        self.assertEqual(self.broker.config["memory_budget_mb"], self.budget)
        time.sleep(0.02)
        self.write_settings(memory_budget_mb=1234)
        self.broker.tick()
        self.assertEqual(self.broker.config["memory_budget_mb"], 1234)
        self.assertEqual(self.status()["config"]["memory_budget_mb"], 1234)
        time.sleep(0.02)
        (self.instance / "settings.json").write_text("{not json", encoding="utf-8")
        with patch.object(self.broker, "log") as log:
            self.broker.tick()
        self.assertEqual(self.broker.config["memory_budget_mb"], 1234)
        self.assertTrue(self.status()["config_error"])
        self.assertEqual(log.call_args.kwargs["event"], "settings_rejected")
        time.sleep(0.02)
        self.write_settings(memory_budget_mb=99)
        self.broker.tick()
        self.assertEqual(self.broker.config["memory_budget_mb"], 99)
        self.assertIsNone(self.status()["config_error"])
        # A broker that starts on a rejected file exits at once; `status` must still say why.
        time.sleep(0.02)
        (self.instance / "settings.json").write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "settings.json rejected"):
            lean_broker.Broker(self.instance, log_path=self.paths.log).start()
        self.assertTrue(lean_broker.broker_status(self.paths)["config_error"])
        # A file that is missing when the broker starts is a rejection with its own reason, too.
        (self.instance / "settings.json").unlink()
        with self.assertRaisesRegex(ValueError, r"settings.json rejected: .*settings\.json"):
            lean_broker.Broker(self.instance, log_path=self.paths.log).start()
        self.assertIn("settings.json", lean_broker.broker_status(self.paths)["config_error"])

    def test_a_derived_budget_tracks_the_session_limit_on_reload(self):
        self.write_settings(memory_budget_mb=None)
        with patch.object(runtime_support, "memory_status", return_value=(32 * 1024 ** 3, 8 * 1024 ** 3)):
            self.start_broker()
            self.assertEqual(self.broker.config["memory_budget_mb"], 32 * 1024 - 512 * 2)
            time.sleep(0.02)
            self.settings["max_sessions"] = 5
            self.write_settings()
            self.broker.tick()
        self.assertEqual(self.broker.config["memory_budget_mb"], 32 * 1024 - 512 * 5)
        self.assertEqual(self.broker.state["config"]["derived"]["max_sessions"], 5)

    def test_environment_change_fails_queued_jobs_and_calibrates_the_new_environment_anew(self):
        # An environment change reaches the broker through settings.json. A job queued under the earlier
        # identity must not start under the new one, a running compile is left alone, and the same file
        # submitted again is a job of the new environment with a calibration key of its own.
        self.write_settings(cpu_threads_budget=1)
        self.start_broker()
        before = self.broker.state["environment_key"]
        blocker = self.submit(self.session_file("s1", "block.lean", sleep=3), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"][blocker]["status"] == "running")
        path = self.session_file("s1", "wait.lean", marker="NEW-EPOCH")
        waiting = self.submit(path, expect_mb=40)
        self.until(lambda: self.broker.state["jobs"].get(waiting, {}).get("status") == "queued")
        time.sleep(0.02)
        self.write_settings(cache_epoch="second")
        self.until(lambda: self.finished(waiting))
        stale = self.broker.state["jobs"][waiting]
        self.assertEqual((stale["status"], stale["exit_code"], stale["environment_key"]), ("failed", None, before))
        self.assertIn("environment changed", stale["reason"])
        self.assertFalse((self.paths.job(waiting) / "launch.json").exists())
        self.assertNotEqual(self.broker.state["environment_key"], before)
        self.assertEqual(self.status()["environment_key"], self.broker.state["environment_key"])
        again = self.submit(path, expect_mb=40)
        self.until(lambda: self.finished(again) and self.finished(blocker))
        fresh = self.broker.state["jobs"][again]
        self.assertEqual((fresh["status"], fresh["exit_code"], fresh["environment_key"]),
                         ("finished", 0, self.broker.state["environment_key"]))
        self.assertNotEqual(fresh["closure"], stale["closure"])
        self.assertEqual(self.broker.state["jobs"][blocker]["exit_code"], 0)
        calibrations = self.calibrations()
        self.assertEqual(sorted(j["closure"] for j in calibrations), sorted([stale["closure"], fresh["closure"]]))
        self.assertIn("NEW-EPOCH", (self.paths.job(again) / "stdout.log").read_text(encoding="utf-8"))

    def test_machine_gate_holds_every_start(self):
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        with patch.object(lean_broker, "available_memory", return_value=10 * lean_broker.MIB):
            self.broker.config["min_free_memory_mb"] = 5000
            for _ in range(4):
                self.broker.tick()
            self.assertEqual(self.jobs("running"), [])
        self.broker.config["min_free_memory_mb"] = 0
        self.until(lambda: self.finished(job_id))

    def test_machine_gate_counts_what_running_compiles_have_still_to_take(self):
        # Free memory shows what a running compile has taken so far. One started a tick ago is still
        # loading its imports, so the gate counts the rest of its certain part as taken already.
        self.start_broker()
        self.broker.config.update(memory_budget_mb=100000, min_free_memory_mb=100)
        self.broker.calibration.record_baseline("closure", {"imports": []}, 400, 1)
        def job(status, current_mb=None):
            return {"kind": "compile", "closure": "closure", "expect_mb": 400, "threads": 1, "status": status,
                    "measured": None if current_mb is None else {"current_mb": current_mb}}
        def running(current_mb):
            compile_ = job("running", current_mb)
            return [(compile_, self.broker.reserve(compile_))]
        candidate = job("queued")
        # 550 MiB free leaves 150 after the candidate's 400, above the gate's 100.
        self.assertTrue(self.broker.fits(candidate, running(400), 550))
        # A running compile that has taken 50 of its 400 still owes 350 of them.
        self.assertFalse(self.broker.fits(candidate, running(50), 550))
        self.assertTrue(self.broker.fits(candidate, running(50), 900))

    def test_the_margin_for_the_pooled_spread_is_the_configured_confidence(self):
        # reference/lean-broker.md: `confidence` multiplies the pooled spread in the memory rule. Two compiles of
        # one closure, each with 100 MiB certain, 121.9 expected above it and a spread of 60.9, come to 555.8 MiB
        # at a confidence of 1.3 and to 616.2 MiB at 2.
        self.start_broker()
        self.broker.config.update(memory_budget_mb=580, default_spread=0.5)
        self.broker.calibration.record_baseline("closure", {"imports": []}, 100, 1)
        def job(status):
            return {"kind": "compile", "closure": "closure", "expect_mb": 300, "threads": 1, "status": status,
                    "measured": {"current_mb": 100} if status == "running" else None}
        compile_ = job("running")
        running = [(compile_, self.broker.reserve(compile_))]
        self.broker.config["confidence"] = 1.3
        self.assertTrue(self.broker.fits(job("queued"), running, 100000))
        self.broker.config["confidence"] = 2
        self.assertFalse(self.broker.fits(job("queued"), running, 100000))

    def test_queued_compile_starts_with_the_threads_in_force(self):
        # A change of lean.threads reaches a compile that is still queued, as a change of priority does.
        self.start_broker()
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        with patch.object(lean_broker, "available_memory", return_value=0):  # the machine gate holds every start
            self.broker.tick()
            self.assertEqual(self.broker.state["jobs"][job_id]["status"], "queued")
            time.sleep(0.02)
            self.write_settings(threads=3)
            self.broker.tick()
            self.assertEqual(self.jobs("running"), [])
        self.until(lambda: self.finished(job_id))
        self.assertIn("--threads=3", runtime_support.read_json(self.paths.job(job_id) / "launch.json")["argv"])

    def test_a_compile_runs_in_lean_cwd_or_else_in_the_folder_of_its_session(self):
        # What reference/lean.md tells a session of the working directory: lean.cwd from the settings, or the
        # session's folder when that is null. With a library configured, lean.cwd is the project in which
        # `lake env lean` has to run, and the broker's own calibration compile, which has no session, runs there too.
        self.start_broker()
        first = self.compiled(self.session_file("s1"))
        launch = runtime_support.read_json(self.paths.job(first["id"]) / "launch.json")
        self.assertEqual(launch["cwd"], str(self.paths.instance / "sessions" / "s1"))
        project = self.root / "project"
        project.mkdir()
        time.sleep(0.02)
        self.write_settings(cwd=str(project))
        second = self.compiled(self.session_file("s1", "B.lean"))
        configured = [j for j in self.broker.state["jobs"].values() if j["environment_key"] == second["environment_key"]]
        self.assertEqual(sorted(j["kind"] for j in configured), ["calibration", "compile"])
        for job in configured:
            self.assertEqual(runtime_support.read_json(self.paths.job(job["id"]) / "launch.json")["cwd"], str(project))

    def test_submission_requires_a_session_an_existing_file_and_a_positive_estimate(self):
        with patch.object(lean_broker, "ensure_broker", return_value={}):
            path = self.session_file("s1")
            with self.assertRaisesRegex(ValueError, "expect-mb"):
                lean_broker.submit(self.paths, path, 0, "s1")
            with self.assertRaisesRegex(ValueError, "expect-mb"):
                lean_broker.submit(self.paths, path, 3.5, "s1")
            with self.assertRaisesRegex(ValueError, "does not exist"):
                lean_broker.submit(self.paths, self.root / "missing.lean", 10, "s1")
            with self.assertRaisesRegex(ValueError, "session"):
                lean_broker.submit(self.paths, path, 10, " ")
            receipt = lean_broker.submit(self.paths, source(self.root / "outside.lean"), 10, "s9")
            self.assertEqual(receipt["session"], "s9")
            self.assertEqual(len(list(self.paths.queue.glob("*.json"))), 1)
            # An estimate that was given and is no positive integer is refused through the command line as well.
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(lean_broker.main(["run", str(self.instance), str(path), "--session", "s1",
                                                   "--expect-mb", "0"]), 1)
            self.assertIn("positive integer", err.getvalue())
            self.assertEqual(len(list(self.paths.queue.glob("*.json"))), 1)
        with self.assertRaisesRegex(SystemExit, "2"), contextlib.redirect_stderr(io.StringIO()):
            lean_broker.main(["run", str(self.instance), str(path), "--expect-mb", "10"])

    def submitted(self, *command):
        """The receipt of a `submit`, or of a `build --no-wait`, made through the command line without an estimate."""
        out = io.StringIO()
        with patch.object(lean_broker, "ensure_broker", return_value={}), contextlib.redirect_stdout(out):
            self.assertEqual(lean_broker.main([command[0], str(self.instance), *map(str, command[1:]),
                                               "--session", "s1"]), 0)
        return json.loads(out.getvalue())

    def test_a_request_without_an_estimate_carries_what_the_broker_measured_of_such_compiles(self):
        # A session used to look in `status` and in the calibration table for what compiles with its file's imports
        # had taken, and to give that as `--expect-mb`. The lookup has one answer, so the client makes it where the
        # option is absent, and the receipt shows the figure. The option stays for a caller that knows more.
        first = self.session_file("s1", alloc_mb=40, sleep=1)
        # No broker has served the instance, so nothing is measured: the figure is lean.calibration_expect_mb of
        # the instance's settings, and a key that settings.json leaves out has its default, as it has for the broker.
        del self.settings["lean"]["calibration_expect_mb"]
        self.write_settings()
        receipt = self.submitted("submit", first)
        self.assertEqual(receipt["expect_mb"], runtime_support.LEAN_DEFAULTS["calibration_expect_mb"])
        (self.paths.queue / (receipt["job"] + ".json")).unlink()
        self.write_settings(calibration_expect_mb=48)
        self.assertEqual(self.submitted("submit", first)["expect_mb"], 48)
        for request in self.paths.queue.glob("*.json"):
            request.unlink()
        # One compile with these imports has been measured: the figure is their baseline and that compile's excess.
        self.start_broker()
        closure = self.compiled(first)["closure"]
        table = lean_broker.Calibration(self.paths.calibration)
        baseline, excess = table.baseline(closure), table.entry(closure)["excess_mb"]
        self.assertEqual(len(excess), 1)
        self.assertGreater(excess[0], 30)
        figure = math.ceil(baseline + excess[0])
        receipt = self.submitted("submit", self.session_file("s1", "B.lean"))
        self.assertEqual(receipt["expect_mb"], figure)
        # The broker takes the request as it takes one whose estimate the session gave.
        self.until(lambda: self.finished(receipt["job"]))
        job = self.broker.state["jobs"][receipt["job"]]
        self.assertEqual((job["status"], job["exit_code"], job["expect_mb"], job["reserve"]["expected_mb"]),
                         ("finished", 0, figure, figure))
        # Nothing has been measured of a compile with other imports: its figure is the setting's.
        other = self.session_file("s1", "C.lean", imports=("Mathlib.Order.Basic",))
        self.assertEqual(self.submitted("submit", other)["expect_mb"], 48)
        for request in self.paths.queue.glob("*.json"):
            request.unlink()

    def test_the_figure_from_the_table_is_the_90th_percentile_of_the_excesses_under_the_key_of_the_compile(self):
        # The table and the state as a broker leaves them, written here so that the excesses are known.
        plain = self.session_file("s1")
        state = {"version": "Lean 4.0.0-test", "environment_key": "0123456789abcdef", "launcher": {"direct": False}}
        runtime_support.write_json(self.paths.state, state)
        library = lean_broker.closure_key(lean_broker.environment_of(state), ["Mathlib.Data.Nat.Basic"])
        table = lean_broker.Calibration(self.paths.calibration)
        table.record_baseline(library, {"imports": ["Mathlib.Data.Nat.Basic"]}, 100.0, 1.0)
        table.save()
        figure = lambda path, root=None: lean_broker.default_estimate(self.paths, [path], root)
        self.assertEqual(figure(plain), 64)  # a baseline with no compile measured above it: the setting
        for excess in [10.0] * 9 + [20.0]:
            table.record_job(library, excess, 1.0)
        table.save()
        self.assertEqual(figure(plain), 110)  # ninth of ten
        table.record_job(library, 900.0, 1.0)
        table.save()
        self.assertEqual(figure(plain), 120)  # tenth of eleven
        for excess in [30.0] + [10.0] * 8:
            table.record_job(library, excess, 1.0)
        table.save()
        self.assertEqual(figure(plain), 120)  # eighteenth of twenty
        # The entry is that of the launch mode in force and of the way the file reads its imports. A compile
        # launched directly, and a `module` file, have keys of their own, under which nothing is measured.
        self.assertEqual(figure(self.session_file("s1", "Public.lean", module=True)), 64)
        runtime_support.write_json(self.paths.state, {**state, "launcher": {"direct": True}})
        self.assertEqual(figure(plain), 64)
        runtime_support.write_json(self.paths.state, state)
        # In a build an import whose file stands under the module root is no part of the key, and the request
        # carries the largest of the targets' figures.
        root = self.instance / "sessions" / "s1" / "work" / "lean"
        basis = source(root / "Basis.lean")
        uses = source(root / "Uses.lean", imports=("Basis", "Mathlib.Data.Nat.Basic"))
        alone = source(root / "Alone.lean", imports=("Basis",))
        self.assertEqual([figure(path, root) for path in (basis, uses, alone)], [120, 120, 64])
        self.assertEqual(figure(uses), 64)  # as a single file, whose imports are all external
        local = lean_broker.closure_key(lean_broker.environment_of(state), [])
        table.record_baseline(local, {"imports": []}, 50.0, 1.0)
        table.record_job(local, 200.0, 1.0)
        table.save()
        self.assertEqual(figure(alone, root), 250)
        self.assertEqual(self.submitted("build", root, "Basis.lean", "Alone.lean", "--no-wait")["expect_mb"], 250)
        self.assertEqual(self.submitted("build", root, "Basis.lean", "--no-wait")["expect_mb"], 120)

    def test_a_table_or_a_state_that_is_not_what_the_broker_writes_gives_the_figure_from_the_settings(self):
        # The client reads the table and the state as the broker last wrote them. A file that is no JSON, or JSON
        # that does not hold what the broker writes there, gives no entry: the request carries the setting's
        # figure, and the command does not end on the file.
        plain = self.session_file("s1")
        state = {"version": "Lean 4.0.0-test", "environment_key": "0123456789abcdef", "launcher": {"direct": False}}
        library = lean_broker.closure_key(lean_broker.environment_of(state), ["Mathlib.Data.Nat.Basic"])
        entry = {"imports": ["Mathlib.Data.Nat.Basic"], "baseline_mb": 100.0, "excess_mb": [10.0, 20.0],
                 "seconds": [1.0, 1.0]}
        measured = {"entries": {library: entry}}
        figure = lambda: lean_broker.default_estimate(self.paths, [plain])
        runtime_support.write_json(self.paths.state, state)
        runtime_support.write_json(self.paths.calibration, measured)
        self.assertEqual(figure(), 120)
        for table in ({}, [], {"entries": []}, {"entries": {library: []}},
                      {"entries": {library: {"baseline_mb": 100.0}}},
                      {"entries": {library: {**entry, "excess_mb": ["much"]}}},
                      {"entries": {library: {**entry, "baseline_mb": "high"}}}):
            with self.subTest(table=table):
                runtime_support.write_json(self.paths.calibration, table)
                self.assertEqual(figure(), 64)
        self.paths.calibration.write_text("{", encoding="utf-8")
        self.assertEqual(figure(), 64)
        runtime_support.write_json(self.paths.calibration, measured)
        for saved in ([], {"version": "Lean 4.0.0-test"}, {**state, "launcher": "direct"}):
            with self.subTest(state=saved):
                runtime_support.write_json(self.paths.state, saved)
                self.assertEqual(figure(), 64)
        # The command that carries no estimate gives its receipt all the same.
        runtime_support.write_json(self.paths.state, state)
        runtime_support.write_json(self.paths.calibration, {})
        self.assertEqual(self.submitted("submit", plain)["expect_mb"], 64)

    def test_a_build_without_an_estimate_gives_its_figure_to_every_module_it_compiles(self):
        # D imports B and C, which are local, so its figure is that of a file without external imports; A imports
        # the library. One estimate goes with every module a build compiles: the largest of the targets' figures.
        self.start_broker()
        root = self.tree(A={"alloc_mb": 80, "sleep": 1}, D={"alloc_mb": 10, "sleep": 1})
        self.assertEqual(self.built(root, [root / "D.lean"])["status"], "finished")

        def figure(imports):
            table = lean_broker.Calibration(self.paths.calibration)
            key = lean_broker.closure_key(self.broker.environment_identity(), imports)
            excess = sorted(table.entry(key)["excess_mb"])
            return math.ceil(table.baseline(key) + excess[math.ceil(0.9 * len(excess)) - 1])
        local, library = figure([]), figure(["Mathlib.Data.Nat.Basic"])
        self.assertGreater(library, local)
        receipt = self.submitted("build", root, "D.lean", "--fresh-targets", "--no-wait")
        self.assertEqual(receipt["expect_mb"], local)
        self.until(lambda: self.build_record(receipt["build"])["status"] in lean_broker.FINISHED)
        self.assertEqual(self.module_job(receipt["build"], "D")["expect_mb"], local)
        local, library = figure([]), figure(["Mathlib.Data.Nat.Basic"])
        self.assertGreater(library, local)
        receipt = self.submitted("build", root, "D.lean", "A.lean", "--fresh-targets", "--no-wait")
        self.assertEqual(receipt["expect_mb"], library)
        self.until(lambda: self.build_record(receipt["build"])["status"] in lean_broker.FINISHED)
        self.assertEqual([self.module_job(receipt["build"], name)["expect_mb"] for name in "AD"], [library] * 2)

    def test_exit_rule_waits_for_sessions_and_jobs(self):
        self.start_broker()
        self.assertFalse(self.broker.should_exit())
        state = runtime_support.read_json(self.instance / "runner/state.json")
        state["complete"] = True
        state["sessions"]["s1"] = {"role": "attempt", "status": "integrated", "host": None, "cli": None}
        runtime_support.write_json(self.instance / "runner/state.json", state)
        self.assertFalse(self.broker.should_exit())  # formal root alone does not finish pending follow-ups
        state['finished'] = True
        # The runner saves the sessions it starts in the middle of its tick and recomputes `finished`
        # at the end of it, so the broker can read `finished` beside a session that is still active.
        for status in ("starting", "running", "publishing"):
            with self.subTest(status=status):
                state["sessions"]["s1"]["status"] = status
                runtime_support.write_json(self.instance / 'runner/state.json', state)
                self.assertFalse(self.broker.should_exit())
        state["sessions"]["s1"]["status"] = "integrated"
        runtime_support.write_json(self.instance / 'runner/state.json', state)
        job_id = self.submit(self.session_file("s2", sleep=0.5), expect_mb=40, session="s2")
        self.broker.tick()
        self.assertFalse(self.broker.should_exit())
        self.until(lambda: self.finished(job_id))
        self.until(lambda: self.broker.should_exit())

    def test_a_replaced_broker_reports_no_version_until_it_has_read_its_own(self):
        # restart-broker returns once the new broker is alive, before that broker has run version_command.
        # A session asking for the version meanwhile is not given the predecessor's. It waits for as long as
        # that broker is alive, however long the broker takes to ask lake and to run version_command, and is
        # then given the version that broker read.
        self.start_broker()
        state = runtime_support.read_json(self.paths.state)
        state.update(version="Lean (version 3.9.9-replaced)", version_error=None)
        runtime_support.write_json(self.paths.state, state)
        live = {"process": runtime_support.process_identity(os.getpid())}  # this process stands in for the broker
        answers, clients = [], []
        read_version = lean_broker.Broker.read_version
        def ask_before_reading(broker):
            # A daemon thread: a wait that never ended would not hold the test process at its exit.
            client = threading.Thread(target=lambda: answers.append(lean_broker.version(self.paths)), daemon=True)
            client.start()
            client.join(timeout=0.5)
            self.assertTrue(client.is_alive())  # no version yet, and the broker is alive: the client waits
            clients.append(client)
            read_version(broker)
        with patch.object(lean_broker, "ensure_broker", return_value=live), \
                patch.object(lean_broker, "broker_alive", return_value=live), \
                patch.object(lean_broker.Broker, "read_version", ask_before_reading):
            self.start_broker()
            clients[0].join(timeout=30)
        self.assertFalse(clients[0].is_alive())
        self.assertIn("4.0.0-fake", answers[0]["version"])
        # A broker that ended before it had read the version, as one that starts on a rejected settings.json:
        # nothing is left to wait for, and the client is told so.
        state = self.on_disk()
        state.update(version=None, version_error=None)
        runtime_support.write_json(self.paths.state, state)
        with patch.object(lean_broker, "ensure_broker", return_value=live), \
                self.assertRaisesRegex(RuntimeError, "ended before it had read the Lean version"):
            lean_broker.version(self.paths)

    def test_a_version_command_that_fails_is_reported_rather_than_waited_for(self):
        # A Lean whose version cannot be read leaves nothing to wait for: `version` answers with the error,
        # and `status` reports it beside the missing version.
        self.write_settings(version_command=[str(self.root / "no-such-lean"), "--version"])
        self.start_broker()
        with patch.object(lean_broker, "ensure_broker", return_value={}):
            reported = lean_broker.version(self.paths)
        self.assertIsNone(reported["version"])
        self.assertTrue(reported["error"])
        status = lean_broker.broker_status(self.paths)
        self.assertEqual((status["version"], status["version_error"]), (None, reported["error"]))


class BuildTests(BrokerFixture):
    def test_cancellation_survives_ingestion_and_cached_completion(self):
        self.start_broker()
        cases = (("build", "before_ingest"), ("job", "after_read"),
                 ("build", "after_read"), ("job", "after_expansion"),
                 ("build", "after_expansion"), ("build", "after_cache_lookup"))
        cancelled = []
        for number, (kind, timing) in enumerate(cases):
            with self.subTest(kind=kind, timing=timing):
                root = self.instance / "sessions/s1/work" / str(number)
                target = source(root / "Target.lean", imports=())
                if timing == "after_cache_lookup":
                    warm = self.build(root, [target])
                    self.until(lambda: self.build_record(warm)["status"] in lean_broker.FINISHED)
                    self.assertEqual(self.build_record(warm)["status"], "finished")
                    self.assertEqual(self.build_record(warm)["modules"]["Target"]["exit_code"], 0)
                previous = set(self.broker.state["jobs"])
                identity = self.submit(target) if kind == "job" else self.build(root, [target])
                request = self.paths.queue / (identity + ".json")
                responses = []
                original_read = lean_broker.read_json
                original_new = self.broker.new_job
                original_lookup = self.broker.cached_module

                def read_then_cancel(path, *args, **kwargs):
                    value = original_read(path, *args, **kwargs)
                    if Path(path) == request and not responses:
                        responses.append(lean_broker.cancel(self.paths, identity))
                    return value

                def expand_then_cancel(*args, **kwargs):
                    value = original_new(*args, **kwargs)
                    if not responses:
                        responses.append(lean_broker.cancel(self.paths, identity))
                    return value

                def lookup_then_cancel(*args, **kwargs):
                    # The request arrives while the build's modules are being settled: the cache has just
                    # answered for the one module, which is cached, and the build would be complete at once.
                    value = original_lookup(*args, **kwargs)
                    if not responses:
                        self.assertTrue(value)
                        responses.append(lean_broker.cancel(self.paths, identity))
                    return value

                if timing == "before_ingest":
                    responses.append(lean_broker.cancel(self.paths, identity))
                    self.broker.ingest()
                elif timing == "after_read":
                    with patch.object(lean_broker, "read_json", side_effect=read_then_cancel):
                        self.broker.ingest()
                elif timing == "after_expansion":
                    with patch.object(self.broker, "new_job", side_effect=expand_then_cancel):
                        self.broker.ingest()
                else:
                    with patch.object(self.broker, "cached_module", side_effect=lookup_then_cancel):
                        self.broker.ingest()
                    self.assertEqual(self.build_record(identity)["modules"]["Target"]["status"], "cached")
                    self.assertEqual(set(self.broker.state["jobs"]), previous)
                self.assertEqual(len(responses), 1)
                self.assertEqual(responses[0]["cancelled"], "requested")
                self.broker.tick()
                self.assertEqual(lean_broker.job_record(self.paths, identity)["status"], "cancelled")
                for jid in set(self.broker.state["jobs"]) - previous:
                    job = self.broker.state["jobs"][jid]
                    if job["kind"] == "compile":
                        self.assertEqual(job["status"], "cancelled")
                        self.assertFalse((self.paths.job(jid) / "launch.json").exists())
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(lean_broker.wait(self.paths, identity, timeout=0), 4)
                cancelled.append(identity)
        self.start_broker()
        for identity in cancelled:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(lean_broker.wait(self.paths, identity, timeout=0), 4)
        completed = lean_broker.job_record(self.paths, warm)
        self.assertEqual(lean_broker.cancel(self.paths, warm)["status"], "finished")
        self.broker.tick()
        self.assertEqual(lean_broker.job_record(self.paths, warm), completed)

    def test_cancelling_duplicate_ids_reaches_original_work(self):
        self.start_broker()
        for kind in ("job", "build"):
            with self.subTest(kind=kind):
                root = self.instance / "sessions/s1/work" / kind
                target = source(root / "Target.lean", imports=())
                original = self.submit(target) if kind == "job" else self.build(root, [target])
                self.broker.ingest()
                duplicate = self.submit(target) if kind == "job" else self.build(root, [target])
                self.broker.ingest()
                self.assertEqual(lean_broker.job_record(self.paths, duplicate)["duplicate_of"], original)
                self.assertEqual(lean_broker.cancel(self.paths, duplicate)["cancelled"], "requested")
                self.broker.tick()
                self.assertEqual(lean_broker.job_record(self.paths, original)["status"], "cancelled")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(lean_broker.wait(self.paths, duplicate, timeout=0), 4)

    def test_resubmission_after_a_cancellation_is_new_work(self):
        # A session that cancels running work and submits the same bytes again asks for that work anew.
        # Redirected to the work whose cancellation it requested, the new ID would end cancelled as well.
        self.start_broker()
        for kind in ("job", "build"):
            with self.subTest(kind=kind):
                root = self.instance / "sessions/s1/work" / f"resubmitted-{kind}"
                target = source(root / "Target.lean", imports=(), sleep=30)
                def enqueue():
                    return self.submit(target) if kind == "job" else self.build(root, [target])
                original = enqueue()
                self.until(lambda: lean_broker.job_record(self.paths, original)["status"] == "running")
                lean_broker.cancel(self.paths, original)
                again = enqueue()
                self.broker.tick()  # takes up the cancellation, then reads the new request
                self.assertIn(lean_broker.job_record(self.paths, again)["status"], lean_broker.ACTIVE)
                lean_broker.cancel(self.paths, again)
                # Each Lean sleeps for 30 seconds: both end within 20 only if each cancellation reached its own work.
                self.until(lambda: all(lean_broker.job_record(self.paths, i)["status"] in lean_broker.FINISHED
                                       for i in (original, again)), limit=20)
                self.assertEqual([lean_broker.job_record(self.paths, i)["status"] for i in (original, again)],
                                 ["cancelled", "cancelled"])

    def test_build_follows_imports_caches_and_rebuilds_only_what_changed(self):
        self.start_broker()
        # B and C are asserted below to have run side by side. The broker starts one compile in a pass, so C starts
        # a pass after B and has to find B still running: both run long enough for a slow pass on a loaded machine.
        root = self.tree(B={"sleep": 2}, C={"sleep": 2})
        first = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(first)["status"] in lean_broker.FINISHED)
        record = self.build_record(first)
        self.assertEqual(record["status"], "finished", record)
        self.assertEqual(list(record["modules"]), ["A", "B", "C", "D"])  # dependency order
        self.assertTrue(all(m["status"] == "finished" and m["exit_code"] == 0 for m in record["modules"].values()))
        a, b, c, d = (self.module_job(first, n) for n in "ABCD")
        self.assertLessEqual(a["finished_at"], min(b["started_at"], c["started_at"]))
        self.assertLess(max(b["started_at"], c["started_at"]), min(b["finished_at"], c["finished_at"]))  # side by side
        self.assertLessEqual(max(b["finished_at"], c["finished_at"]), d["started_at"])
        self.assertIn("-R", runtime_support.read_json(self.paths.job(d["id"]) / "launch.json")["argv"])
        self.assertTrue((Path(record["lib"]) / "D.olean").is_file())
        self.assertEqual(len(list(self.paths.cache.glob("*.olean"))), 4)
        # External imports alone key the calibration: B's closure is the empty one, not "A".
        self.assertEqual(b["closure"], lean_broker.closure_key(self.broker.environment_identity(), []))
        # The same bytes again: every module comes from the cache, no compile runs, the output is replayed.
        jobs_before = len(self.broker.state["jobs"])
        second = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(second)["status"] in lean_broker.FINISHED)
        self.assertTrue(all(m["status"] == "cached" for m in self.build_record(second)["modules"].values()))
        self.assertEqual(len(self.broker.state["jobs"]), jobs_before)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lean_broker.report_build(self.paths, self.build_record(second))
        self.assertEqual(code, 0)
        self.assertIn("TARGET-D", out.getvalue())
        summary = json.loads(err.getvalue().split("lean-broker: ", 1)[1])
        self.assertEqual(summary["status"], "finished")
        self.assertEqual((summary["modules"], summary.get("cached")), ([], ["A", "B", "C", "D"]))
        # A change in B reaches D, a plain file that reads all of B's output; A and C stay cached.
        with (root / "B.lean").open("a", encoding="utf-8") as stream:
            stream.write("-- changed\n")
        third = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(third)["status"] in lean_broker.FINISHED)
        statuses = {n: m["status"] for n, m in self.build_record(third)["modules"].items()}
        self.assertEqual(statuses, {"A": "cached", "B": "finished", "C": "cached", "D": "finished"})
        self.assertEqual(len(list(self.paths.cache.glob("*.olean"))), 6)
        # The environment identity is part of every module key. After a change of cache_epoch, which the
        # operator makes when the libraries change in place, no module compiled before it is reused.
        time.sleep(0.02)
        self.write_settings(cache_epoch="second")
        fourth = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(fourth)["status"] in lean_broker.FINISHED)
        modules = self.build_record(fourth)["modules"]
        self.assertEqual({n: (m["status"], m["exit_code"]) for n, m in modules.items()},
                         {n: ("finished", 0) for n in "ABCD"})

    def test_a_rejected_build_leaves_no_partial_registration(self):
        self.start_broker()
        root = self.instance / "sessions/s1/work"
        targets = [source(root / name, imports=()) for name in ("A.lean", "B.lean")]
        build = self.build(root, targets)
        mkdir = Path.mkdir
        created = []

        def fail_second(path, *args, **kwargs):
            if path.parent == self.paths.jobs:
                if created:
                    raise OSError("cannot create the second job folder")
                created.append(path)
            return mkdir(path, *args, **kwargs)

        with patch.object(Path, "mkdir", fail_second):
            self.broker.ingest()
        result = lean_broker.job_record(self.paths, build)
        self.assertEqual(result["status"], "failed")
        self.assertIn("cannot create the second job folder", result["reason"])
        self.assertNotIn(build, self.broker.state["builds"])
        self.assertFalse(self.broker.state["jobs"])
        self.broker.save(now=True)
        self.start_broker()
        self.broker.tick()
        self.assertEqual(lean_broker.job_record(self.paths, build), result)

    def test_a_module_of_a_build_is_calibrated_by_how_it_reads_its_imports(self):
        # The modules of a canon are `module` files, and nearly every compile of an instance is the compile of
        # one. A build finds in each module's header how it reads what it imports (discover_modules), and the
        # module's compile is keyed for its baseline by that and by its external imports. Here a `module` file
        # and a plain file import the same library module: it is measured once for each, with a file of that kind.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Basis.lean", module=True)
        record = self.built(root, [source(root / "Plain.lean", imports=("Basis", "Mathlib.Data.Nat.Basic"))])
        self.assertEqual(record["status"], "finished", record)
        basis, plain = (self.module_job(record["id"], name) for name in ("Basis", "Plain"))
        environment, imports = self.broker.environment_identity(), ["Mathlib.Data.Nat.Basic"]
        self.assertEqual((basis["reads"], basis["closure"]),
                         ("public", lean_broker.closure_key(environment, imports, False, "public")))
        self.assertEqual((plain["reads"], plain["closure"]), ("full", lean_broker.closure_key(environment, imports)))
        calibrations = {job["closure"]: Path(job["source"]).read_text(encoding="utf-8") for job in self.calibrations()}
        self.assertEqual(calibrations, {basis["closure"]: "module\nimport Mathlib.Data.Nat.Basic\n",
                                        plain["closure"]: "import Mathlib.Data.Nat.Basic\n"})
        self.assertEqual({key: self.broker.calibration.entry(key)["reads"] for key in calibrations},
                         {basis["closure"]: "public", plain["closure"]: "full"})

    def test_a_broker_started_under_another_lean_reuses_neither_modules_nor_baselines(self):
        # The Lean version is read when a broker starts, and every module key and calibration key is made from it
        # together with the environment key (reference/lean-broker.md). version_command is no part of the
        # environment key, so the version alone changes here, as when the Lean behind an unchanged command is replaced.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        target = source(root / "Target.lean")
        first = self.built(root, [target])
        self.assertEqual(first["status"], "finished", first)
        environment = self.broker.state["environment_key"]
        self.write_settings(version_command=[sys.executable, "-c", "print('Lean (version 9.9.9-other)')"])
        self.start_broker()
        self.assertIn("9.9.9-other", self.broker.state["version"])
        self.assertEqual(self.broker.state["environment_key"], environment)
        module = self.built(root, [target])["modules"]["Target"]
        self.assertEqual((module["status"], module["exit_code"]), ("finished", 0))  # compiled, not taken from the cache
        self.assertNotEqual(module["key"], first["modules"]["Target"]["key"])
        saved = lean_broker.job_record(self.paths, first["id"])
        self.assertIn("4.0.0-fake", saved["version"])
        self.assertEqual(saved["environment_key"], environment)
        calibrations = self.calibrations()
        self.assertEqual(len({j["closure"] for j in calibrations}), 2)  # the imports were measured again

    def test_a_queued_module_cannot_populate_an_earlier_versions_cache(self):
        self.start_broker()
        root = self.instance / "sessions/s1/work"
        target = source(root / "Target.lean", imports=())
        first = self.build(root, [target])
        self.broker.ingest()
        self.broker.save(now=True)
        old = self.module_job(first, "Target")
        self.write_settings(version_command=[sys.executable, "-c", "print('another Lean')"])
        self.start_broker()
        second = self.build(root, [target])
        self.broker.ingest()
        self.assertIn(second, self.broker.state["builds"])
        self.broker.waiting()
        refused = lean_broker.job_record(self.paths, first)
        self.assertEqual(refused["status"], "failed")
        self.assertIn("environment changed", refused["reason"])
        self.assertFalse((self.paths.job(old["id"]) / "launch.json").exists())
        self.until(lambda: self.build_record(second)["status"] in lean_broker.FINISHED)
        self.assertEqual(self.module_statuses(self.build_record(second)), {"Target": ("finished", 0)})
        self.assertIsNone(self.broker.cached_module(old["key"]))

    def test_fresh_review_target_recompiles_while_unchanged_dependency_is_cached(self):
        self.start_broker()
        root = self.instance / 'sessions/sreview/work/lean'
        source(root / 'Basis.lean', imports=())
        source(root / 'Target.lean', imports=('Basis',), marker='REVIEW-TARGET')
        targets = [root / 'Target.lean']
        warm = self.built(root, targets, session='sauthor')
        self.assertEqual(warm['status'], 'finished')
        self.assertTrue(all(m['exit_code'] == 0 for m in warm['modules'].values()))
        original_files = {}
        for name, module in warm['modules'].items():
            olean = Path(module['olean'])
            original_files[name] = {p.name: p.read_bytes()
                                    for p in olean.parent.glob(olean.stem + '.*')}
            self.assertEqual(set(original_files[name]), {name + suffix for suffix in self.EMITTED})

        cached = self.built(root, targets, session='sauthor')
        self.assertTrue(all(m['status'] == 'cached' and m['job'] is None
                            for m in cached['modules'].values()))
        fresh = self.built(root, targets, session='sreview', fresh_targets=True)
        result = lean_broker.job_record(self.paths, fresh['id'])
        self.assertEqual((result['status'], result['session']), ('finished', 'sreview'))
        basis, target = result['modules']['Basis'], result['modules']['Target']
        self.assertEqual((basis['status'], basis['job']), ('cached', None))
        # The record written when a build ends holds what is read after the build. Where a module's output
        # lies is read while the build runs, from the record in the broker's state.
        self.assertEqual(set(basis), {'key', 'job', 'status', 'exit_code'})
        self.assertEqual(set(target), {'key', 'job', 'status', 'exit_code', 'reason', 'measured'})
        self.assertNotIn('sources', result)
        # The fresh compile of Target read Basis from the build's lib, where the cache's files were put for it.
        restored = Path(fresh['modules']['Basis']['olean'])
        self.assertEqual({p.name: p.read_bytes()
                          for p in restored.parent.glob(restored.stem + '.*')},
                         original_files['Basis'])
        self.assertEqual((target['status'], target['exit_code']), ('finished', 0))
        self.assertIsNotNone(target['job'])
        compiled = lean_broker.job_record(self.paths, target['job'])
        self.assertEqual(compiled['session'], 'sreview')
        self.assertEqual(compiled['source_sha256'], warm['modules']['Target']['source_sha256'])
        self.assertIn('REVIEW-TARGET',
                      (self.paths.job(target['job']) / 'stdout.log').read_text(encoding='utf-8'))

        # An entry whose manifest was never published (its caching was cut short) and an entry missing an artifact are cache misses.
        for missing in ('.artifacts.json', '.olean.server', '.stdout.log', '.stderr.log'):
            with self.subTest(missing=missing):
                (self.paths.cache / (basis['key'] + missing)).unlink()
                rebuilt_record = self.built(root, targets, session='sreview', fresh_targets=True)
                self.assertEqual(rebuilt_record['status'], 'finished', rebuilt_record)
                self.assertTrue(all(m['status'] == 'finished' and m['exit_code'] == 0
                                    and m['job'] for m in rebuilt_record['modules'].values()))
                for name, module in rebuilt_record['modules'].items():
                    olean = Path(module['olean'])
                    self.assertEqual({p.name: p.read_bytes()
                                      for p in olean.parent.glob(olean.stem + '.*')},
                                     original_files[name])

    def need_hard_links(self):
        probe = self.root / "probe"
        probe.write_bytes(b"")
        try:
            os.link(probe, self.root / "probe-link")
        except OSError:
            self.skipTest("the file system of the temporary folder makes no hard links")

    EMITTED = (".olean", ".olean.private", ".olean.server", ".ir")  # the files the stand-in writes for a module

    def emitted(self, record, name):
        """(the lib's file, the cache's file) for each emitted file of one module of a build."""
        module = record["modules"][name]
        olean = Path(module["olean"])
        return [(olean.with_name(olean.stem + suffix), self.paths.cache / (module["key"] + suffix))
                for suffix in self.EMITTED]

    @staticmethod
    def lib_files(record):
        """The names of the files in a build's lib; the modules of these tests have one-part names."""
        lib = Path(record["lib"])
        return {p.name for p in lib.iterdir()} if lib.is_dir() else set()

    @staticmethod
    def module_statuses(record):
        return {name: (module["status"], module["exit_code"]) for name, module in record["modules"].items()}

    def test_a_build_puts_into_its_lib_the_cached_modules_its_compiles_read_and_no_others(self):
        # A build's lib is read by the compiles of that build alone, and a compile reads the modules it imports
        # and the ones it reaches through them. So a cached module's files are put into the lib when a compile
        # that reads them is created, and a build of a whole canon that compiles one module does not place the
        # rest of the canon first.
        self.start_broker()
        root = self.tree()
        source(root / "Side.lean", imports=("A",))  # beside D: it imports A, and D does not reach it
        targets = [root / "D.lean", root / "Side.lean"]
        warm = self.built(root, targets)
        self.assertEqual(self.module_statuses(warm), dict.fromkeys(("A", "B", "C", "D", "Side"), ("finished", 0)))
        self.assertEqual(self.lib_files(warm), {name + suffix for name in ("A", "B", "C", "D", "Side")
                                             for suffix in self.EMITTED})
        # The same bytes again: every module is cached, no compile reads the lib, and nothing is put there.
        again = self.built(root, targets)
        self.assertEqual(self.module_statuses(again), dict.fromkeys(("A", "B", "C", "D", "Side"), ("cached", 0)))
        self.assertEqual(self.lib_files(again), set())
        # D alone is compiled. It imports B and C and reaches A through them, and the stand-in refuses a
        # compile that does not find what it imports: all three are there, and Side is not.
        source(root / "D.lean", imports=("B", "C"), marker="D-AGAIN")
        one = self.built(root, targets)
        self.assertEqual(self.module_statuses(one), {**dict.fromkeys(("A", "B", "C", "Side"), ("cached", 0)),
                                                     "D": ("finished", 0)})
        self.assertEqual(self.lib_files(one), {name + suffix for name in ("A", "B", "C", "D")
                                               for suffix in self.EMITTED})

    def test_a_cached_module_is_linked_into_the_lib_and_copied_where_no_link_can_be_made(self):
        # A build's lib names the cache's own file for each cached module that is put there, so the lib
        # holds no second copy of that module. Where the file system makes no link, the file is copied.
        self.need_hard_links()
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Basis.lean", imports=())
        target = source(root / "Target.lean", imports=("Basis",))
        warm = self.built(root, [target])
        self.assertEqual(warm["status"], "finished", warm)
        # Target is compiled again each time and reads Basis, which comes from the cache.
        source(target, imports=("Basis",), marker="LINKED")
        linked = self.built(root, [target])
        self.assertEqual(self.module_statuses(linked), {"Basis": ("cached", 0), "Target": ("finished", 0)})
        for in_lib, in_cache in self.emitted(linked, "Basis"):
            self.assertTrue(os.path.samefile(in_lib, in_cache), in_lib)
        source(target, imports=("Basis",), marker="COPIED")
        with patch.object(lean_broker.os, "link", side_effect=OSError("no link can be made")):
            copied = self.built(root, [target])
        self.assertEqual(self.module_statuses(copied), {"Basis": ("cached", 0), "Target": ("finished", 0)})
        for in_lib, in_cache in self.emitted(copied, "Basis"):
            self.assertFalse(os.path.samefile(in_lib, in_cache), in_lib)
            self.assertEqual(in_lib.read_bytes(), in_cache.read_bytes())

    def restore_failures(self):
        """(build, module) of each `restore_failed` line in the broker's log."""
        events = [json.loads(line) for line in self.paths.log.read_text(encoding="utf-8").splitlines()]
        return [(event["build"], event["module"]) for event in events if event.get("event") == "restore_failed"]

    def test_a_module_whose_cached_import_cannot_be_put_into_the_lib_fails_with_the_reason(self):
        # When the files of a cached module cannot be put into the lib, the module whose compile was to read them
        # is closed as failed with the reason. No compile is created for it, since Lean would report a missing
        # module and nothing of the cause, and nothing is compiled in the place of the cached module.
        # Target imports Middle and Side, and Middle imports Basis.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Basis.lean", imports=())
        source(root / "Side.lean", imports=())
        middle = source(root / "Middle.lean", imports=("Basis",))
        target = source(root / "Target.lean", imports=("Middle", "Side"))
        warm = self.built(root, [target])
        self.assertEqual(warm["status"], "finished", warm)

        # No file can be placed: a file stands where the build's lib folder would be made.
        source(target, imports=("Middle", "Side"), marker="TARGET-AGAIN")
        jobs_before = set(self.broker.state["jobs"])
        refused = self.build(root, [target])
        self.paths.build(refused).mkdir()
        (self.paths.build(refused) / "lib").write_bytes(b"")
        self.until(lambda: self.build_record(refused)["status"] in lean_broker.FINISHED)
        record = self.build_record(refused)
        self.assertEqual(self.module_statuses(record), {**dict.fromkeys(("Basis", "Middle", "Side"), ("cached", 0)),
                                                        "Target": ("failed", None)})
        module = record["modules"]["Target"]
        self.assertEqual((module["job"], module["key"]), (None, None))
        self.assertIn("could not restore the cached files for Basis to the build's lib folder: ", module["reason"])
        self.assertEqual(record["status"], "failed")
        self.assertIn("module Target failed: could not restore the cached files for Basis to the build's lib folder",
                      record["reason"])
        self.assertEqual(set(self.broker.state["jobs"]), jobs_before)  # nothing was compiled, Basis least of all
        self.assertEqual(self.restore_failures(), [(refused, "Basis")])

        # The entry of Side loses a file after the build found it in the cache and before the compile of
        # Target, which waits for Middle to compile, is created.
        source(middle, imports=("Basis",), marker="MIDDLE-AGAIN")
        lost = self.build(root, [target])
        self.until(lambda: self.build_record(lost)["modules"]["Middle"]["status"] == "running")
        side = self.build_record(lost)["modules"]["Side"]
        self.assertEqual((side["status"], self.build_record(lost)["modules"]["Target"]["status"]), ("cached", "queued"))
        (self.paths.cache / (side["key"] + ".olean")).unlink()
        self.until(lambda: self.build_record(lost)["status"] in lean_broker.FINISHED)
        record = self.build_record(lost)
        self.assertEqual(self.module_statuses(record), {"Basis": ("cached", 0), "Middle": ("finished", 0),
                                                        "Side": ("cached", 0), "Target": ("failed", None)})
        module = record["modules"]["Target"]
        self.assertEqual((module["job"], module["key"]), (None, None))
        self.assertIn("could not restore the cached files for Side to the build's lib folder: "
                      "the cache holds no complete entry under the key " + side["key"], module["reason"])
        self.assertEqual(record["status"], "failed")
        self.assertEqual(self.restore_failures(), [(refused, "Basis"), (lost, "Side")])

    def test_replaced_cache_output_cannot_be_restored_under_an_earlier_identity(self):
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Side.lean", imports=())
        middle = source(root / "Middle.lean", imports=())
        target = source(root / "Target.lean", imports=("Middle", "Side"))
        warm = self.built(root, [target])
        side = warm["modules"]["Side"]
        source(middle, imports=(), marker="NEW-MIDDLE")
        build = self.build(root, [target])
        self.broker.ingest()
        selected = self.build_record(build)["modules"]["Side"]
        self.assertEqual((selected["status"], selected["in_lib"]), ("cached", False))

        # A second producer repairs the incomplete entry with different compiled bytes.
        key = side["key"]
        (self.paths.cache / (key + ".olean")).unlink()
        replacement = self.root / "Side.olean"
        replacement.write_bytes(b"replacement output")
        files = [(suffix, replacement if suffix == ".olean" else path)
                 for suffix, path in lean_broker.emitted_files(side["olean"])]
        identities = lean_broker.output_identities(files)
        self.assertNotEqual(identities["public"], selected["public"])
        self.broker.cache_module(key, files, identities, self.paths.job(side["job"]))
        self.assertEqual(self.broker.cached_module(key)[1], identities)

        self.until(lambda: self.build_record(build)["status"] in lean_broker.FINISHED)
        row = self.build_record(build)["modules"]["Target"]
        self.assertEqual((row["status"], row["key"], row["job"]), ("failed", None, None))
        self.assertIn("cached output changed", row["reason"])

    def test_a_cached_module_in_the_lib_is_not_put_there_again_while_the_build_runs(self):
        # Putting a file into the lib removes what stands at its place first, and Windows refuses to remove a
        # file that a process has open. A compile that is running reads its modules from those files. So a
        # cached module whose files are in the lib is left as it is when a later compile of the same build
        # reads it too; put there again, it would fail the module of that compile with the refusal. The test
        # has the file open, as a reader was measured to have it. On a system that removes an open file, as
        # Linux does, putting the files there again does no harm; there only the row of the cached module
        # shows that it was done.
        # Target imports Basis and Middle, and Middle imports Basis.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Basis.lean", imports=())
        middle = source(root / "Middle.lean", imports=("Basis",))
        target = source(root / "Target.lean", imports=("Basis", "Middle"))
        warm = self.built(root, [target])
        self.assertEqual(warm["status"], "finished", warm)
        # Middle is compiled again, which changes its output, so Target is compiled after it. Basis is cached.
        source(middle, imports=("Basis",), marker="MIDDLE-AGAIN")
        build_id = self.build(root, [target])
        self.broker.ingest()  # registered: Middle has its job, and Basis was put into the lib for it
        basis = self.build_record(build_id)["modules"]["Basis"]
        self.assertEqual((basis["status"], basis.get("in_lib")), ("cached", True))
        self.until(lambda: self.build_record(build_id)["modules"]["Middle"]["status"] == "running")
        with open(basis["olean"], "rb"), \
                patch.object(self.broker, "restore_module", wraps=self.broker.restore_module) as restore:
            self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
            restore.assert_not_called()
        record = self.build_record(build_id)
        self.assertEqual(record["status"], "finished", record)
        self.assertEqual(self.module_statuses(record), {"Basis": ("cached", 0), "Middle": ("finished", 0),
                                                        "Target": ("finished", 0)})
        self.assertEqual(self.restore_failures(), [])

    def test_a_compile_does_not_write_into_a_file_left_at_its_output(self):
        # Lean writes into the file that stands at its output path. A file left there can be a link to
        # the cache's file, and a compile must leave the cache's entry as it was.
        self.need_hard_links()
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        target = source(root / "Target.lean", imports=(), marker="FIRST")
        warm = self.built(root, [target])
        self.assertEqual(warm["status"], "finished", warm)
        key = warm["modules"]["Target"]["key"]
        cached = {p.name: p.read_bytes() for p in self.paths.cache.glob(key + ".*")}
        source(root / "Target.lean", imports=(), marker="SECOND")
        build_id = self.build(root, [target])
        self.broker.ingest()  # the build is registered and its compile queued; no Lean has started
        module = self.build_record(build_id)["modules"]["Target"]
        self.assertNotEqual(module["key"], key)
        olean = Path(module["olean"])
        olean.parent.mkdir(parents=True, exist_ok=True)
        for suffix in self.EMITTED:
            os.link(self.paths.cache / (key + suffix), olean.with_name(olean.stem + suffix))
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        module = self.build_record(build_id)["modules"]["Target"]
        self.assertEqual((module["status"], module["exit_code"]), ("finished", 0))
        self.assertEqual({p.name: p.read_bytes() for p in self.paths.cache.glob(key + ".*")}, cached)
        self.assertFalse(os.path.samefile(olean, self.paths.cache / (key + ".olean")))
        self.assertIn("SECOND", olean.with_name("Target.olean.private").read_text(encoding="utf-8"))

    def test_a_module_whose_source_changed_while_it_compiled_is_not_kept_under_its_key(self):
        # The broker compares a module's source with the hash in its key and then starts Lean, which opens the
        # file after that. An edit made in between is compiled, and its output must not be kept under the key
        # of the earlier bytes, where every later build of those bytes would take it from the cache.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        target = source(root / "Target.lean", imports=(), marker="FIRST")
        build_id = self.build(root, [target])
        self.until(lambda: self.build_record(build_id)["modules"]["Target"]["status"] == "running")
        source(target, imports=(), marker="SECOND")  # the comparison has been made; Lean has yet to end
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        module = self.build_record(build_id)["modules"]["Target"]
        self.assertEqual((module["status"], module["exit_code"]), ("finished", 0))
        self.assertIsNone(self.broker.cached_module(module["key"]))
        # The bytes that stand there now are compiled under their own key, and that entry is kept.
        again = self.built(root, [target])["modules"]["Target"]
        self.assertEqual((again["status"], again["exit_code"]), ("finished", 0))
        self.assertNotEqual(again["key"], module["key"])
        self.assertIsNotNone(self.broker.cached_module(again["key"]))

    def test_failed_module_fails_its_dependents_with_the_reason(self):
        self.start_broker()
        root = self.tree(A={"exit": 1})
        build_id = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        record = self.build_record(build_id)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["modules"]["A"]["status"], "finished")
        self.assertEqual(record["modules"]["A"]["exit_code"], 1)
        for name in "BC":
            self.assertEqual(record["modules"][name]["status"], "failed")
            self.assertIn("dependency A ended with exit code 1", record["modules"][name]["reason"])
        self.assertIn("dependency", record["modules"]["D"]["reason"])
        self.assertIn("module B failed", record["reason"])
        self.assertFalse(list(self.paths.cache.glob("*.olean")))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lean_broker.report_build(self.paths, record), 3)

    def test_build_wait_relays_the_output_of_a_failed_import_before_the_targets_and_of_no_other_import(self):
        # D is a target and is never compiled, because C, which it imports, fails. What Lean said of C is in C's
        # output alone, so `wait` relays it although C is no target. B is no target and compiled: its output
        # stays in its job folder. A is the second target, and its output follows that of the failed import.
        self.start_broker()
        root = self.tree(A={"marker": "A-COMPILED"}, B={"marker": "B-COMPILED"},
                         C={"exit": 1, "marker": "C-REJECTED", "stderr": "C-DIAGNOSTIC"})
        build_id = self.build(root, [root / "D.lean", root / "A.lean"])
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lean_broker.wait(self.paths, build_id)
        self.assertEqual(code, 3)
        relayed = out.getvalue()
        self.assertIn("C-DIAGNOSTIC", err.getvalue())
        self.assertLess(relayed.index("C-REJECTED"), relayed.index("A-COMPILED"))
        self.assertNotIn("B-COMPILED", relayed)
        self.assertNotIn("TARGET-D", relayed)
        summary = json.loads(err.getvalue().strip().splitlines()[-1].split("lean-broker: ", 1)[1])
        self.assertEqual(summary["reason"], "module D failed: dependency C ended with exit code 1")
        self.assertEqual({m["module"]: (m["status"], m["exit_code"]) for m in summary["modules"]},
                         {"A": ("finished", 0), "B": ("finished", 0), "C": ("finished", 1), "D": ("failed", None)})

    def test_target_compile_failure_reaches_build_wait_with_its_output_and_exit(self):
        self.start_broker()
        root = self.instance / 'sessions/s1/work/lean'
        target = source(root / 'Target.lean', imports=(), exit=1,
                        marker='TARGET-FAILED', stderr='TARGET-DIAGNOSTIC')
        build_id = self.build(root, [target])
        self.until(lambda: self.build_record(build_id)['status'] in lean_broker.FINISHED)
        result = lean_broker.job_record(self.paths, build_id)
        self.assertEqual(result['modules']['Target']['exit_code'], 1)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lean_broker.wait(self.paths, build_id)
        self.assertEqual(code, 1)
        self.assertIn('TARGET-FAILED', out.getvalue())
        self.assertIn('TARGET-DIAGNOSTIC', err.getvalue())
        summary = json.loads(err.getvalue().strip().splitlines()[-1].split('lean-broker: ', 1)[1])
        self.assertEqual(summary['exit_code'], 1)
        self.assertEqual([(m['module'], m['exit_code']) for m in summary['modules']],
                         [('Target', 1)])
        self.assertFalse(list(self.paths.cache.glob('*.olean')))

    def test_a_module_that_exits_with_code_0_and_wrote_no_olean_fails_and_is_not_cached(self):
        # An exit code of 0 counts as a compiled module only together with the .olean that the modules
        # above it read. Kept in the cache without it, the module would be an entry with no files, and
        # every later build with the same key would take nothing from it and report the module as cached.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        record = self.built(root, [source(root / "Target.lean", imports=(), emit=0)])
        module = record["modules"]["Target"]
        self.assertEqual((record["status"], module["status"], module["exit_code"]), ("failed", "failed", 0))
        self.assertIn("wrote no .olean", module["reason"])
        self.assertIn("module Target failed", record["reason"])
        self.assertEqual(list(self.paths.cache.iterdir()), [])

    def test_a_partial_cache_repair_cannot_reactivate_the_old_manifest(self):
        self.start_broker()
        root = self.instance / "sessions/s1/work"
        record = self.built(root, [source(root / "Target.lean", imports=())])
        row = record["modules"]["Target"]
        key = row["key"]
        self.assertIsNotNone(self.broker.cached_module(key))
        files = lean_broker.emitted_files(row["olean"])
        (self.paths.cache / (key + files[0][0])).unlink()
        copy = lean_broker.shutil.copyfile

        def interrupted(source, target):
            if source == files[1][1]:
                raise OSError("second copy failed")
            return copy(source, target)

        with patch.object(lean_broker.shutil, "copyfile", side_effect=interrupted):
            self.broker.cache_module(key, files, lean_broker.output_identities(files), self.paths.job(row["job"]))
        self.assertTrue((self.paths.cache / (key + files[0][0])).is_file())
        self.assertIsNone(self.broker.cached_module(key))

    def test_the_files_of_a_cache_entry_are_on_the_disk_before_its_manifest_is_written(self):
        # The manifest makes an entry complete and is written through to the disk. A file it names that the
        # system still held in memory when the machine lost power would stand in the cache without its content,
        # complete by its manifest, for every later build; not even a fresh compile replaces a complete entry.
        # What reaches the disk is seen here at the system call that sends it there.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"
        flushed, at_manifest = [], []
        fsync, write, cache = os.fsync, lean_broker.write_json, self.broker.cache_module

        def flush(descriptor):
            flushed.append(descriptor)
            return fsync(descriptor)

        def cache_counting_from_nothing(*arguments):
            del flushed[:]
            return cache(*arguments)

        def write_noting_the_manifest(path, value):
            if Path(path).name.endswith(".artifacts.json"):
                at_manifest.append(len(flushed))
            return write(path, value)

        with patch.object(lean_broker.os, "fsync", side_effect=flush), \
                patch.object(self.broker, "cache_module", side_effect=cache_counting_from_nothing), \
                patch.object(lean_broker, "write_json", side_effect=write_noting_the_manifest):
            record = self.built(root, [source(root / "Target.lean", imports=())])
        self.assertEqual(record["status"], "finished", record)
        key = record["modules"]["Target"]["key"]
        stored = [p for p in self.paths.cache.glob(key + ".*") if p.name != key + ".artifacts.json"]
        self.assertTrue(stored)
        self.assertEqual(at_manifest, [len(stored)])

    def test_build_rejects_bad_targets_cycles_and_shadowing(self):
        self.start_broker()
        root = self.tree()
        with self.assertRaisesRegex(ValueError, "not in the subpath|not a module path"):
            self.build(root, [self.instance / "settings.json"])  # a file that exists, outside the root
        # A file under the root whose path is no module name. Read as the name `Draft.v2`, it would send the broker
        # to Draft/v2.lean, another file than the one that was named.
        with self.assertRaisesRegex(ValueError, "not a module path"):
            self.build(root, [source(root / "Draft.v2.lean", imports=())])
        with self.assertRaisesRegex(ValueError, "does not exist"):
            self.build(root, [root / "Nope.lean"])
        source(root / "X.lean", imports=("Y",))
        source(root / "Y.lean", imports=("X",))
        cyclic = self.build(root, [root / "X.lean"])
        self.until(lambda: self.build_record(cyclic)["status"] in lean_broker.FINISHED)
        self.assertIn("import cycle", self.build_record(cyclic)["reason"])
        # A build refused at registration is written as every ended build is (build_result).
        self.assertNotIn("sources", lean_broker.job_record(self.paths, cyclic))
        source(root / "Mathlib" / "Foo.lean", imports=())
        source(root / "Shadow.lean", imports=("Mathlib.Foo", "Mathlib.Data.Nat.Basic"))
        shadowing = self.build(root, [root / "Shadow.lean"])
        self.until(lambda: self.build_record(shadowing)["status"] in lean_broker.FINISHED)
        self.assertIn("shadow", self.build_record(shadowing)["reason"])
        # A module of yours under a toolchain root is refused even when no library import shares that root.
        source(root / "Std" / "Extra.lean", imports=())
        source(root / "UsesStd.lean", imports=("Std.Extra",))
        toolchain = self.build(root, [root / "UsesStd.lean"])
        self.until(lambda: self.build_record(toolchain)["status"] in lean_broker.FINISHED)
        self.assertIn("shadow the toolchain", self.build_record(toolchain)["reason"])
        # An import with no file under the root is read as the library's; the reason also names a missing file.
        source(root / "Notes" / "Main.lean", imports=("Notes.Lemma",))
        missing = self.build(root, [root / "Notes" / "Main.lean"])
        self.until(lambda: self.build_record(missing)["status"] in lean_broker.FINISHED)
        self.assertIn("Notes.Lemma", self.build_record(missing)["reason"])
        self.assertIn("file is missing", self.build_record(missing)["reason"])
        self.assertFalse(self.jobs("queued", "running"))

    def test_cancelling_a_build_stops_its_queue(self):
        self.start_broker()
        root = self.tree(A={"sleep": 30})
        build_id = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(build_id)["modules"]["A"]["status"] == "running")
        lean_broker.cancel(self.paths, build_id)
        # A sleeps for 30 seconds: the build ends within 20 only if the cancellation terminated A's Lean.
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED, limit=20)
        record = self.build_record(build_id)
        self.assertEqual(record["status"], "cancelled")
        self.assertEqual(record["modules"]["A"]["status"], "cancelled")
        self.assertTrue(all(m["status"] in ("cancelled", "failed") for m in record["modules"].values()))
        self.assertFalse(runtime_support.alive(self.module_job(build_id, "A").get("lean")))

    def test_build_cancellation_closes_queued_modules_in_one_pass(self):
        self.start_broker()
        for cause in ("request", "session ended"):
            with self.subTest(cause=cause):
                self.check_build_cancellation(cause)

    def check_build_cancellation(self, cause):
        root = self.instance / "sessions/s1/work" / cause
        for name in ("A", "B"):
            source(root / f"{name}.lean", imports=())
        target = source(root / "Top.lean", imports=("A", "B"))
        build_id = self.build(root, [target])
        self.broker.ingest()
        rows = self.build_record(build_id)["modules"]
        jobs = [rows[name]["job"] for name in ("A", "B")]
        self.assertIsNone(rows["Top"]["job"])
        with patch.object(self.broker, "advance_build", wraps=self.broker.advance_build) as advance:
            if cause == "request":
                lean_broker.cancel(self.paths, build_id)
                self.broker.collect()
            else:
                path = self.instance / "runner/state.json"
                state = runtime_support.read_json(path)
                state["sessions"]["s1"] = {"status": "ended"}
                runtime_support.write_json(path, state)
                self.broker.cancel_orphans()
        advance.assert_called_once()
        result = lean_broker.job_record(self.paths, build_id)
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(self.module_statuses(result), dict.fromkeys(("A", "B", "Top"), ("cancelled", None)))
        for job in jobs:
            self.assertEqual(lean_broker.job_record(self.paths, job)["status"], "cancelled")
            self.assertFalse((self.paths.job(job) / "launch.json").exists())

    def test_single_file_submission_is_not_a_duplicate_of_a_module_compile(self):
        self.start_broker()
        root = self.tree(A={"sleep": 3})
        build_id = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(build_id)["modules"]["A"]["status"] == "running")
        job_id = self.submit(root / "A.lean")
        self.broker.ingest()
        # Registered as a job of its own, not redirected to A's module compile.
        self.assertIn(job_id, self.broker.state["jobs"])
        self.assertFalse((self.paths.job(job_id) / "result.json").exists())
        self.until(lambda: self.finished(job_id))
        self.assertEqual(self.broker.state["jobs"][job_id]["exit_code"], 0)
        self.assertNotIn("-R", runtime_support.read_json(self.paths.job(job_id) / "launch.json")["argv"])
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)

    def test_a_module_of_a_sessions_build_joins_the_queue_when_its_compile_is_made_and_one_of_the_runners_with_its_build(self):
        # A module's compile is made when the modules it imports have ended. In a session's build it stands in the
        # queue from that moment, so a compile that another session submitted meanwhile starts before it: standing
        # at the time of its build, every module of a large build would go ahead of all that was submitted after
        # the build. In a build of the runner's it does stand at the time of the build, because publications are
        # made one at a time. One compile runs at a time here, so the order of the starts is the order of the queue.
        self.write_settings(cpu_threads_budget=1)
        self.start_broker()
        self.compiled(self.session_file("s1", "Warm.lean", imports=()))  # the files below share its imports: none
        started = {}
        for owner in ("s1", "runner"):
            root = self.instance / "sessions/s1/work" / ("lean-" + owner)
            source(root / "First.lean", imports=(), sleep=1, marker=owner)
            target = source(root / "Second.lean", imports=("First",), marker=owner)
            build_id = self.build(root, [target], session=owner)
            self.until(lambda: self.build_record(build_id)["modules"]["First"]["status"] == "running")
            # Second waits for First and has no compile yet. The file of another session is submitted now.
            self.assertIsNone(self.build_record(build_id)["modules"]["Second"]["job"])
            between = self.submit(self.session_file("s2", owner + ".lean", imports=(), marker=owner),
                                  expect_mb=40, session="s2")
            self.until(lambda: self.finished(between) and self.build_record(build_id)["status"] in lean_broker.FINISHED)
            self.assertEqual(self.build_record(build_id)["status"], "finished", self.build_record(build_id))
            started[owner] = {"second": self.module_job(build_id, "Second")["started_at"],
                              "between": self.broker.state["jobs"][between]["started_at"]}
        self.assertLess(started["s1"]["between"], started["s1"]["second"])
        self.assertLess(started["runner"]["second"], started["runner"]["between"])

    def test_a_pruned_build_loses_its_lib_folder_and_keeps_its_result(self):
        self.start_broker()
        root = self.instance / "sessions/s1/work"
        target = source(root / "Target.lean", imports=())
        first = self.built(root, [target])
        self.assertTrue((Path(first["lib"]) / "Target.olean").is_file())
        first["finished_at"] -= lean_broker.KEEP_BUILD_SECONDS

        source(target, imports=(), marker="second")
        second = self.built(root, [target])
        self.assertNotIn(first["id"], self.broker.state["builds"])
        self.assertFalse(Path(first["lib"]).exists())
        self.assertEqual(lean_broker.job_record(self.paths, first["id"])["status"], "finished")
        self.assertEqual(self.module_statuses(second), {"Target": ("finished", 0)})
        self.assertTrue((Path(second["lib"]) / "Target.olean").is_file())

        # An all-cached build finishes without calling Broker.finish.
        saved = lean_broker.job_record(self.paths, second["id"])
        second["finished_at"] -= lean_broker.KEEP_BUILD_SECONDS + 1
        cached = self.built(root, [target])
        self.assertEqual(self.module_statuses(cached), {"Target": ("cached", 0)})
        self.broker.save(now=True)
        self.assertEqual(list(self.on_disk()["builds"]), [cached["id"]])
        self.assertNotIn(second["id"], self.broker.state["builds"])
        self.assertFalse(Path(second["lib"]).exists())
        self.assertEqual(lean_broker.job_record(self.paths, second["id"]), saved)

    def test_pruning_finished_jobs_leaves_a_waiting_module_what_it_needs(self):
        # A waiting module learns that its imports compiled, and what they emitted, from the build's own
        # record. With room for one finished job, the jobs of A, B and C are pruned before D is keyed.
        self.start_broker()
        root = self.tree()
        with patch.object(lean_broker, "KEEP_FINISHED", 1):
            build_id = self.build(root, [root / "D.lean"])
            self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        record = self.build_record(build_id)
        self.assertEqual(record["status"], "finished", record)
        self.assertTrue(all(m["status"] == "finished" and m["exit_code"] == 0 for m in record["modules"].values()))
        self.assertEqual([j.get("module") for j in self.jobs(*lean_broker.FINISHED)], ["D"])  # pruning did run

    def test_a_build_whose_broker_died_while_a_module_compiled_is_carried_to_its_end_by_the_next_broker(self):
        # A publication and a session's candidate are compiled as builds. When the broker dies during one, the next
        # broker starts from the state its predecessor wrote when it let A's compile start: A is running, and B, C
        # and D wait for it with neither key nor job. It follows A's compile to its end and then gives the modules
        # that waited their keys and their compiles.
        self.start_broker()
        root = self.tree(A={"sleep": 2})
        build_id = self.build(root, [root / "D.lean"])
        self.until(lambda: self.build_record(build_id)["modules"]["A"]["status"] == "running")
        compiling = self.build_record(build_id)["modules"]["A"]["job"]
        self.start_broker()  # no poll of the first broker from here on: it has died
        self.assertEqual(self.build_record(build_id)["modules"]["A"]["status"], "running")
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        record = self.build_record(build_id)
        self.assertEqual(record["status"], "finished", record)
        self.assertEqual({name: (m["status"], m["exit_code"]) for name, m in record["modules"].items()},
                         {name: ("finished", 0) for name in "ABCD"})
        # A's compile was followed, not made a second time.
        self.assertEqual([j["id"] for j in self.broker.state["jobs"].values() if j.get("module") == "A"], [compiling])
        self.assertEqual(lean_broker.job_record(self.paths, build_id)["status"], "finished")


class OutputKeyTests(BrokerFixture):
    """A module's cache key follows the compiled output of the modules its compile reads, not their sources."""

    def library(self, **basis):
        """Basis is a `module`; Uses is a module that imports it; Top is a module that imports Uses alone;
        Plain is a plain file that imports Basis; Prying is a module that imports all of Basis."""
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Basis.lean", imports=(), module=True, **{"proof": "first", **basis})
        source(root / "Uses.lean", imports=("Basis",), module=True, marker="USES-OUTPUT")
        source(root / "Top.lean", imports=("Uses",), module=True)
        source(root / "Plain.lean", imports=("Basis",))
        source(root / "Prying.lean", imports=("all Basis",), module=True)
        return root, [root / f"{name}.lean" for name in ("Top", "Plain", "Prying")]

    @staticmethod
    def statuses(record):
        return {name: module["status"] for name, module in record["modules"].items()}

    def test_a_replaced_proof_recompiles_only_what_reads_proofs(self):
        self.start_broker()
        root, targets = self.library()
        first = self.built(root, targets)
        self.assertEqual(first["status"], "finished", first)
        self.assertEqual(self.statuses(first), dict.fromkeys(("Basis", "Uses", "Top", "Plain", "Prying"), "finished"))
        # The proof in Basis is replaced. Its public files are the same bytes, so the modules that read
        # only those keep their keys and come from the cache; the plain file and the `import all` do not.
        root, targets = self.library(proof="second")
        second = self.built(root, targets)
        self.assertEqual(second["status"], "finished", second)
        self.assertEqual(self.statuses(second), {"Basis": "finished", "Uses": "cached", "Top": "cached",
                                                 "Plain": "finished", "Prying": "finished"})
        before, after = first["modules"], second["modules"]
        self.assertEqual(after["Basis"]["public"], before["Basis"]["public"])
        self.assertNotEqual(after["Basis"]["full"], before["Basis"]["full"])
        self.assertNotEqual(after["Basis"]["key"], before["Basis"]["key"])
        for name in ("Uses", "Top"):
            self.assertEqual(after[name]["key"], before[name]["key"])
            self.assertEqual((after[name]["job"], after[name]["exit_code"]), (None, 0))
            self.assertEqual((after[name]["public"], after[name]["full"]), (before[name]["public"], before[name]["full"]))
        for name in ("Plain", "Prying"):
            self.assertNotEqual(after[name]["key"], before[name]["key"])
        jobs_before = len(self.broker.state["jobs"])
        # A cached target reports its key and replays what its compile printed, from the cache entry
        # under that key.
        third = self.built(root, [root / "Uses.lean"])
        self.assertEqual(self.statuses(third), {"Basis": "cached", "Uses": "cached"})
        self.assertEqual(len(self.broker.state["jobs"]), jobs_before)
        self.assertEqual(third["modules"]["Uses"]["key"], before["Uses"]["key"])
        self.assertIn("USES-OUTPUT", (self.paths.cache / (third["modules"]["Uses"]["key"] + ".stdout.log"))
                      .read_text(encoding="utf-8"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lean_broker.report_build(self.paths, lean_broker.job_record(self.paths, third["id"])), 0)
        self.assertIn("USES-OUTPUT", out.getvalue())
        # --fresh-targets compiles the target although an entry with its key exists, and leaves that entry as it is.
        manifest = self.paths.cache / (before["Uses"]["key"] + ".artifacts.json")
        stored = manifest.read_bytes()
        fresh = self.built(root, [root / "Uses.lean"], fresh_targets=True)
        self.assertEqual(self.statuses(fresh), {"Basis": "cached", "Uses": "finished"})
        self.assertIsNotNone(fresh["modules"]["Uses"]["job"])
        self.assertEqual(fresh["modules"]["Uses"]["key"], before["Uses"]["key"])
        self.assertEqual(manifest.read_bytes(), stored)

    def test_a_changed_statement_recompiles_everything_that_reaches_it(self):
        self.start_broker()
        root, targets = self.library()
        first = self.built(root, targets)
        self.assertEqual(first["status"], "finished", first)
        root, targets = self.library(marker="ANOTHER-STATEMENT")  # a line of Basis that is in its public files
        second = self.built(root, targets)
        self.assertEqual(second["status"], "finished", second)
        self.assertEqual(self.statuses(second), dict.fromkeys(("Basis", "Uses", "Top", "Plain", "Prying"), "finished"))
        before, after = first["modules"], second["modules"]
        self.assertNotEqual(after["Basis"]["public"], before["Basis"]["public"])
        # Uses was compiled again from the same source and emitted the same files. Top imports Uses
        # alone and still has another key, because its compile reads Basis through Uses.
        self.assertEqual((after["Uses"]["public"], after["Uses"]["full"]), (before["Uses"]["public"], before["Uses"]["full"]))
        self.assertNotEqual(after["Top"]["key"], before["Top"]["key"])

    def test_an_output_that_changed_under_the_same_source_recompiles_what_reads_it(self):
        # Middle imports all of Basis and takes what it read of Basis's proof into its own files (the stand-in's
        # `absorb`). A proof replaced in Basis leaves the public files of Basis and the source of Middle as they
        # were, so the change reaches Top, a module that reads public files only, through the output of Middle alone.
        self.start_broker()
        root = self.instance / "sessions/s1/work/lean"

        def library(proof):
            source(root / "Basis.lean", imports=(), module=True, proof=proof)
            source(root / "Middle.lean", imports=("all Basis",), module=True, absorb="Basis")
            return [source(root / "Top.lean", imports=("Middle",), module=True)]

        first = self.built(root, library("first"))
        self.assertEqual(first["status"], "finished", first)
        second = self.built(root, library("second"))
        self.assertEqual(second["status"], "finished", second)
        self.assertEqual(self.statuses(second), dict.fromkeys(("Basis", "Middle", "Top"), "finished"))
        before, after = first["modules"], second["modules"]
        self.assertEqual(after["Basis"]["public"], before["Basis"]["public"])
        self.assertEqual(after["Middle"]["source_sha256"], before["Middle"]["source_sha256"])
        self.assertNotEqual(after["Middle"]["public"], before["Middle"]["public"])
        self.assertNotEqual(after["Top"]["key"], before["Top"]["key"])

    def test_an_environment_change_fails_the_modules_still_waiting(self):
        # A waiting module's key would name the new environment while its imports were compiled in the old one.
        self.start_broker()
        root, _ = self.library(sleep=1)
        build_id = self.build(root, [root / "Uses.lean"])
        self.until(lambda: self.build_record(build_id)["modules"]["Basis"]["status"] == "running")
        time.sleep(0.02)
        self.write_settings(cache_epoch="second")
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        record = self.build_record(build_id)
        self.assertEqual((record["modules"]["Basis"]["status"], record["modules"]["Basis"]["exit_code"]), ("finished", 0))
        uses = record["modules"]["Uses"]
        self.assertEqual((uses["status"], uses["job"], uses["key"]), ("failed", None, None))
        self.assertIn("environment changed", uses["reason"])
        self.assertEqual(record["status"], "failed")


class LauncherTests(BrokerFixture):
    LAKE = [sys.executable, "-B", str(FAKE.with_name("fake_lake.py")), "env"]

    def test_bare_executable_is_resolved_before_direct_launch(self):
        executable = Path(sys.executable)
        self.write_settings(command=self.LAKE + [executable.name, "-B", str(FAKE)],
                            env={"PATH": str(executable.parent)})
        self.start_broker()
        self.assertTrue(self.broker.state["launcher"]["direct"])
        resolved = self.broker.direct["argv"][0]
        self.assertTrue(Path(resolved).is_absolute())
        self.assertTrue(Path(resolved).samefile(executable))
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        self.until(lambda: self.finished(job_id))
        self.assertEqual(self.broker.state["jobs"][job_id]["exit_code"], 0)

    def test_unresolved_executable_keeps_lake_fallback(self):
        self.write_settings(command=self.LAKE + ["do-math-missing-executable"])
        self.start_broker()
        self.assertFalse(self.broker.state["launcher"]["direct"])
        self.assertIn("cannot resolve executable", self.broker.state["launcher"]["reason"])
        self.assertIsNone(self.broker.direct)

    def test_lake_env_is_asked_once_and_lean_then_runs_directly(self):
        self.write_settings(command=self.LAKE + [sys.executable, "-B", str(FAKE)],
                            version_command=self.LAKE + [sys.executable, "-B", str(FAKE), "--version"])
        self.start_broker()
        self.assertTrue(self.broker.state["launcher"]["direct"])
        self.assertEqual(self.broker.direct["argv"], [sys.executable, "-B", str(FAKE)])
        self.assertEqual(self.broker.direct["env"]["FAKE_LAKE"], "1")
        self.assertTrue(self.broker.direct["env"]["LEAN_PATH"].startswith("fake-lake-lib"))
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        self.assertEqual(job["exit_code"], 0)
        launch = runtime_support.read_json(self.paths.job(job_id) / "launch.json")
        self.assertEqual(launch["argv"][:3], [sys.executable, "-B", str(FAKE)])  # lean itself, no lake in front
        self.assertEqual(launch["env"]["FAKE_LAKE"], "1")
        # Baselines measured directly are keyed apart from those measured through lake.
        self.assertEqual(job["closure"], lean_broker.closure_key(self.broker.environment_identity(), job["imports"], True))
        self.assertNotEqual(job["closure"], lean_broker.closure_key(self.broker.environment_identity(), job["imports"]))
        self.assertTrue(self.broker.calibration.entry(job["closure"])["direct"])  # and the table says so in words
        self.assertTrue(lean_broker.broker_status(self.paths)["launcher"]["direct"])  # status names the mode in use
        # A settings edit that changes nothing lake is asked with does not ask it again.
        asked_at = self.broker.state["launcher"]["captured_at"]
        time.sleep(0.02)
        self.write_settings(memory_budget_mb=self.budget + 1)
        self.broker.tick()
        self.assertEqual(self.broker.config["memory_budget_mb"], self.budget + 1)
        self.assertEqual(self.broker.state["launcher"]["captured_at"], asked_at)

    def test_a_lake_that_fails_leaves_the_configured_command_in_force(self):
        # A lake that fails can write warnings first and the line that names the cause last. The reason that
        # `status` shows is the one place that keeps what lake wrote, so it holds all of it.
        said = "warning: something that lake writes before its error. " * 12 + "error: the cause, which lake writes last"
        self.write_settings(command=self.LAKE + [sys.executable, "-B", str(FAKE)], env={"FAKE_LAKE_FAIL": said})
        self.start_broker()
        self.assertFalse(self.broker.state["launcher"]["direct"])
        reason = self.broker.state["launcher"]["reason"]
        self.assertTrue(reason.startswith("exit code 7: fake lake: the workspace failed to load: "), reason)
        self.assertTrue(reason.endswith(said), reason)
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        self.until(lambda: self.finished(job_id))
        launch = runtime_support.read_json(self.paths.job(job_id) / "launch.json")
        self.assertEqual(launch["argv"][:len(self.LAKE)], self.LAKE)
        self.assertEqual(self.broker.state["jobs"][job_id]["exit_code"], 7)  # what the configured lake does

    def test_a_queued_job_is_keyed_by_the_launch_mode_it_starts_in(self):
        # A lake that failed is asked again at the next settings edit, and its answer can switch the launch mode
        # without changing the environment key. A compile and its calibration queued in one mode and started in
        # the other must be measured and recorded under the key of the mode they ran in.
        self.write_settings(command=self.LAKE + [sys.executable, "-B", str(FAKE)])
        with patch.dict(os.environ, {"FAKE_LAKE_FAIL": "1"}):  # lake fails to load its workspace
            self.start_broker()
        self.assertFalse(self.broker.state["launcher"]["direct"])
        environment = self.broker.state["environment_key"]
        job_id = self.submit(self.session_file("s1"), expect_mb=40)
        with patch.object(lean_broker, "available_memory", return_value=0):  # the machine gate holds every start
            self.broker.tick()
            queued = self.broker.state["jobs"][job_id]["closure"]
            time.sleep(0.02)
            self.write_settings(memory_budget_mb=self.budget + 1)
            self.broker.tick()
        self.assertTrue(self.broker.state["launcher"]["direct"])
        self.assertEqual(self.broker.state["environment_key"], environment)
        self.until(lambda: self.finished(job_id))
        job = self.broker.state["jobs"][job_id]
        directly = lean_broker.closure_key(self.broker.environment_identity(), job["imports"], True)
        self.assertNotEqual(queued, directly)
        self.assertEqual(job["closure"], directly)
        launch = runtime_support.read_json(self.paths.job(job_id) / "launch.json")
        self.assertEqual(launch["argv"][:3], [sys.executable, "-B", str(FAKE)])  # lean itself, no lake in front
        calibrations = self.calibrations()
        self.assertEqual([(j["closure"], j["direct"]) for j in calibrations], [(directly, True)])
        self.assertEqual(self.broker.calibration.entry(directly)["excess_mb"], [job["measured"]["excess_mb"]])
        self.assertIsNone(self.broker.calibration.entry(queued))

    def test_a_module_build_in_direct_mode_finds_its_own_modules_and_lakes_library(self):
        # Review builds with `lake env lean` configured, so its module compiles run lean directly. Each one
        # must search the build's lib folder for the modules built before it, which the fake lean checks,
        # and then lake's LEAN_PATH for the library, which only the launch file shows here.
        self.write_settings(command=self.LAKE + [sys.executable, "-B", str(FAKE)])
        self.start_broker()
        self.assertTrue(self.broker.state["launcher"]["direct"])
        root = self.instance / "sessions/s1/work/lean"
        source(root / "Basis.lean", imports=())
        target = source(root / "Target.lean", imports=("Basis", "Mathlib.Data.Nat.Basic"))
        build_id = self.build(root, [target])
        self.until(lambda: self.build_record(build_id)["status"] in lean_broker.FINISHED)
        record = self.build_record(build_id)
        self.assertEqual(record["status"], "finished", record)
        self.assertTrue(all(m["exit_code"] == 0 for m in record["modules"].values()), record)
        launch = runtime_support.read_json(self.paths.job(record["modules"]["Target"]["job"]) / "launch.json")
        self.assertEqual(launch["argv"][:3], [sys.executable, "-B", str(FAKE)])  # lean itself, no lake in front
        self.assertEqual(launch["env"]["LEAN_PATH"].split(os.pathsep)[:2], [record["lib"], "fake-lake-lib"])


class ClientAndLifecycleTests(BrokerFixture):
    def cli(self, *args, timeout=60):
        return subprocess.run([sys.executable, "-B", str(lean_broker.SCRIPT), *args],
                              capture_output=True, text=True, encoding="utf-8", timeout=timeout)

    def test_run_relays_output_exit_code_and_measurements(self):
        path = self.session_file("s1", alloc_mb=50, sleep=1, marker="RELAYED", stderr="TO-STDERR", exit=1)
        result = self.cli("run", str(self.instance), str(path), "--session", "s1", "--expect-mb", "120")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("RELAYED", result.stdout)
        self.assertIn("TO-STDERR", result.stderr)
        summary = json.loads(result.stderr.strip().splitlines()[-1].split("lean-broker: ", 1)[1])
        # The job ID comes first, before any waiting, so a session whose shell tool gave up can still wait on it.
        receipt = json.loads(result.stderr.splitlines()[0].split("lean-broker: ", 1)[1])
        self.assertEqual((receipt["job"], receipt["session"]), (summary["job"], "s1"))
        self.assertEqual((summary["status"], summary["exit_code"], summary["expect_mb"]), ("finished", 1, 120))
        self.assertGreater(summary["measured"]["peak_mb"], 50)
        record = json.loads(self.cli("result", str(self.instance), summary["job"]).stdout)
        self.assertEqual(record["session"], "s1")
        # The summary gives the baseline of the imports as the broker's table has it. The table has none where the
        # broker read the memory of the calibration compile at no poll (Broker.finish), and the summary then has none.
        table = lean_broker.Calibration(self.paths.calibration)
        self.assertEqual(summary["measured"].get("baseline_mb"), table.baseline(record["closure"]))
        status = json.loads(self.cli("status", str(self.instance)).stdout)
        self.assertTrue(status["broker_alive"])
        self.assertIs(status["state_request_answered"], True)
        self.assertEqual(status["config"]["memory_budget_mb"], self.budget)
        self.assertIn("4.0.0-fake", json.loads(self.cli("version", str(self.instance)).stdout)["version"])
        self.assertIn("4.0.0-fake", status["version"])
        # `cancel` answers through the command line too. The job has ended, so it is reported as it ended;
        # an ID that names no job is refused.
        cancelled = self.cli("cancel", str(self.instance), summary["job"])
        self.assertEqual(cancelled.returncode, 0, cancelled.stderr)
        self.assertEqual(json.loads(cancelled.stdout),
                         {"job": summary["job"], "status": "finished", "cancelled": "already completed"})
        unknown = self.cli("cancel", str(self.instance), "j" + "0" * 32)
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("unknown job", unknown.stderr)

    @unittest.skipUnless(os.name == "nt", "only Windows reports exit codes as unsigned 32-bit values")
    def test_run_relays_a_windows_crash_code_unchanged(self):
        # The stand-in exits with -1073741819, which Windows reports as 0xC0000005, the code of a
        # crashed process; the client must exit with that code and end on its summary line.
        path = self.session_file("s1", exit=-1073741819)
        result = self.cli("run", str(self.instance), str(path), "--session", "s1", "--expect-mb", "40")
        self.assertEqual(result.returncode, 0xC0000005, result.stderr)
        summary = json.loads(result.stderr.strip().splitlines()[-1].split("lean-broker: ", 1)[1])
        self.assertEqual((summary["status"], summary["exit_code"]), ("finished", 0xC0000005))

    def test_wait_timeout_returns_124_and_the_job_continues(self):
        path = self.session_file("s1", sleep=3)
        submitted = json.loads(self.cli("submit", str(self.instance), str(path), "--session", "s1", "--expect-mb", "40").stdout)
        early = self.cli("wait", str(self.instance), submitted["job"], "--timeout", "0.5")
        self.assertEqual(early.returncode, 124)
        self.assertIn(submitted["job"], early.stderr)
        late = self.cli("wait", str(self.instance), submitted["job"])
        self.assertEqual(late.returncode, 0, late.stderr)
        self.assertIn("compiled", late.stdout)
        # A well-formed ID that names no job is answered at once rather than waited on; a malformed one is refused.
        unknown = self.cli("wait", str(self.instance), "j" + "0" * 32)
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("unknown job", unknown.stderr)
        invalid = self.cli("wait", str(self.instance), "jnobody")
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("invalid job ID", invalid.stderr)

    def test_serve_for_a_deleted_instance_creates_nothing(self):
        gone = self.root / "deleted instance"
        result = self.cli("serve", str(gone), timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a do-math instance", result.stderr)
        self.assertFalse(gone.exists())

    def test_second_broker_yields_to_the_lock(self):
        self.assertEqual(self.cli("version", str(self.instance)).returncode, 0)  # launches the first broker
        first = lean_broker.broker_alive(self.paths)
        self.assertTrue(first)
        second = self.cli("serve", str(self.instance), timeout=30)
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("The Lean broker lock is already held.", second.stderr)
        self.assertTrue(runtime_support.alive(first["process"]))
        self.cli("version", str(self.instance))  # finds the live broker; launches nothing
        self.assertEqual(lean_broker.broker_alive(self.paths)["process"], first["process"])

    def test_broker_death_mid_job_loses_neither_output_nor_exit_code(self):
        path = self.session_file("s1", sleep=4, marker="SURVIVED", exit=5)
        submitted = json.loads(self.cli("submit", str(self.instance), str(path), "--session", "s1", "--expect-mb", "40").stdout)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            # As `result` reads it: the Lean's identity is in the state file once the broker has been asked.
            record = lean_broker.job_record(self.paths, submitted["job"], current=True)
            if record and record["status"] == "running" and record.get("pid"):
                break
            time.sleep(0.05)
        else:
            self.fail("job did not start")
        broker = lean_broker.broker_alive(self.paths)
        runtime_support.terminate_process(broker["process"])
        while runtime_support.alive(broker["process"]):
            time.sleep(0.02)
        self.assertTrue(runtime_support.alive(record["lean"]))
        # A client that finds no broker launches one, which adopts the running job.
        late = self.cli("wait", str(self.instance), submitted["job"])
        self.assertEqual(late.returncode, 5, late.stderr)
        self.assertIn("SURVIVED", late.stdout)
        adopted = lean_broker.job_record(self.paths, submitted["job"])
        self.assertEqual(adopted["status"], "finished")
        self.assertEqual(adopted["lean"], record["lean"])
        self.assertIn('"event": "adopted"', self.paths.log.read_text(encoding="utf-8"))

    def test_unstarted_job_is_requeued_unless_its_cancellation_was_requested(self):
        self.start_broker()
        self.broker.config["cpu_threads_budget"] = 1
        blocker = self.submit(self.session_file("s1", "block.lean", sleep=3), expect_mb=40)
        self.until(lambda: self.broker.state["jobs"][blocker]["status"] == "running")
        job_id = self.submit(self.session_file("s1", marker="REQUEUED"), expect_mb=40)
        dropped = self.submit(self.session_file("s1", "dropped.lean"), expect_mb=40)
        self.until(lambda: all(self.broker.state["jobs"].get(j, {}).get("status") == "queued"
                               for j in (job_id, dropped)))
        # Simulate a broker that died after recording each host but before GO.
        with patch.object(lean_broker.Path, "write_bytes", side_effect=RuntimeError("died before GO")):
            for unstarted in (job_id, dropped):
                with self.assertRaises(RuntimeError):
                    self.broker.launch(self.broker.state["jobs"][unstarted])
        job = self.broker.state["jobs"][job_id]
        self.assertEqual(job["status"], "running")
        self.assertFalse((self.paths.job(job_id) / "GO").exists())
        self.broker.save()
        # A session cancels one of them while no broker serves it; the next broker must honour that request.
        self.assertEqual(lean_broker.cancel(self.paths, dropped)["cancelled"], "requested")
        old_hosts = self.broker.hosts
        self.broker = lean_broker.Broker(self.instance, log_path=self.paths.log)
        self.broker.start()
        for host in old_hosts.values():
            host.wait(timeout=10)
        self.assertEqual(self.broker.state["jobs"][job_id]["status"], "queued")
        self.assertEqual(self.broker.state["jobs"][blocker]["status"], "running")
        cancelled = self.broker.state["jobs"][dropped]
        self.assertEqual((cancelled["status"], cancelled["started_at"]), ("cancelled", None))
        self.assertFalse((self.paths.job(dropped) / "launch.json").exists())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lean_broker.wait(self.paths, dropped, timeout=0), 4)
        self.until(lambda: self.finished(job_id) and self.finished(blocker))
        self.assertEqual(self.broker.state["jobs"][job_id]["exit_code"], 0)
        self.assertIn("REQUEUED", (self.paths.job(job_id) / "stdout.log").read_text(encoding="utf-8"))
        self.assertEqual(sum(j["kind"] == "compile" for j in self.broker.state["jobs"].values()), 3)

    def test_build_command_relays_the_target_and_waits_on_a_build_id(self):
        root = self.tree()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lean_broker.main(["build", str(self.instance), str(root), "D.lean",
                                     "--session", "s1", "--expect-mb", "60"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("TARGET-D", out.getvalue())
        summary = json.loads(err.getvalue().strip().splitlines()[-1].split("lean-broker: ", 1)[1])
        self.assertEqual(summary["status"], "finished")
        self.assertEqual([m["module"] for m in summary["modules"]], ["A", "B", "C", "D"])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(lean_broker.main(["build", str(self.instance), str(root), "D.lean",
                                               "--session", "s1", "--expect-mb", "60", "--no-wait"]), 0)
        build_id = json.loads(out.getvalue())["build"]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(lean_broker.main(["wait", str(self.instance), build_id, "--timeout", "60"]), 0)
        self.assertIn("TARGET-D", out.getvalue())  # replayed from the cache: nothing was compiled again
        self.assertIn('"cached": ["A", "B", "C", "D"]', err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(lean_broker.main(["result", str(self.instance), build_id]), 0)
        record = json.loads(out.getvalue())
        self.assertEqual((record["id"], record["status"]), (build_id, "finished"))
        # `--fresh-targets`, which a review adds to this command to compile a module itself (roles/review.md),
        # reaches the build: the target is compiled although the cache holds it, and what it imports is taken
        # from the cache.
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(lean_broker.main(["build", str(self.instance), str(root), "D.lean", "--session", "s1",
                                               "--expect-mb", "60", "--fresh-targets", "--no-wait"]), 0)
        fresh_id = json.loads(out.getvalue())["build"]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = lean_broker.main(["wait", str(self.instance), fresh_id, "--timeout", "60"])
        self.assertEqual(code, 0, err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(lean_broker.main(["result", str(self.instance), fresh_id]), 0)
        self.assertEqual({name: row["status"] for name, row in json.loads(out.getvalue())["modules"].items()},
                         {"A": "cached", "B": "cached", "C": "cached", "D": "finished"})
        # `cancel` through the command line; work that has already completed keeps its outcome.
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(lean_broker.main(["cancel", str(self.instance), build_id]), 0)
        self.assertEqual(json.loads(out.getvalue()),
                         {"build": build_id, "status": "finished", "cancelled": "already completed"})
        # status lists builds finished within the last ten minutes; the first build is long recorded in the state.
        listed = {b["id"]: b["status"] for b in lean_broker.broker_status(self.paths)["builds"]}
        self.assertEqual(listed.get(summary["build"]), "finished")


if __name__ == "__main__":
    unittest.main()
