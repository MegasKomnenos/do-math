"""The shared Lean broker, which serves several instances, with a fake lean; no Lean is run."""

import contextlib
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import lean_broker
import runner
import runtime_support
from settings import load_settings
from broker_fixture import BrokerFixture, source


class InterruptedRun(Exception):
    """Raised where a test has seen enough of a run."""


class SharedFixture(BrokerFixture):
    """Two instances that name one shared broker, whose folder is made as `shared start` makes it."""

    pool = {"memory_budget_mb": 2000, "min_free_memory_mb": 0, "cpu_threads_budget": 8}

    def setUp(self):
        super().setUp()
        self.folder = self.root / "shared é"
        self.shared = lean_broker.SharedPaths(self.folder)
        self.shared.instances.mkdir(parents=True)
        self.write_pool()
        self.other = self.root / "other instance"
        for name in ("runner", "sessions"):
            (self.other / name).mkdir(parents=True)
        runtime_support.write_json(self.other / "runner/state.json", {"schema": 4, "sessions": {}, "finished": False})
        self.settings["lean"]["shared_broker"] = str(self.folder)
        self.places = {self.instance: self.paths, self.other: lean_broker.Paths(self.other)}
        for instance in self.places:
            runtime_support.write_json(instance / "settings.json", self.settings)
            runtime_support.write_json(instance / "instance.json", {"schema": 4})
            self.keep_at_work(instance)
        self.served = None

    def tearDown(self):
        if lean_broker.broker_alive(self.shared):
            lean_broker.stop_shared(self.folder)
        for paths in self.places.values():
            self.end_compiles(paths)
        if self.served is not None:
            for instance, one in list(self.served.served.items()):
                one["starting"].join()
                for host in one["broker"].hosts.values():
                    host.wait(timeout=10)
                self.served.let_go(instance, "the test ends")
        super().tearDown()

    def write_pool(self, **values):
        self.pool = {**self.pool, **values}
        runtime_support.write_json(self.shared.settings, self.pool)

    def keep_at_work(self, instance):
        """The instance as it stands while its runner lives: this process is named as its runner."""
        runtime_support.write_json(instance / "runner/process.json",
                                   {"process": runtime_support.process_identity(lean_broker.os.getpid())})

    def shared_broker(self):
        broker = lean_broker.SharedBroker(self.folder)
        broker.log = lambda **fields: None  # printed into the log of a detached process otherwise
        return broker

    def join(self):
        """The shared broker in this process, serving both instances, and their brokers."""
        self.served = self.shared_broker()
        with patch.object(lean_broker, "launch_shared", return_value=None):
            for paths in self.places.values():
                self.assertIsNone(lean_broker.launch_broker(paths))
        self.turn(lambda: len(self.served.started()) == 2)
        self.served.tick()
        return [self.served.served[instance]["broker"] for instance in self.places]

    def turn(self, condition, limit=60):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            self.served.tick()
            if condition():
                return
            time.sleep(0.05)
        self.fail("the shared broker did not reach the expected state")

    def ask(self, instance, name, expect_mb=200, **fake):
        path = source(instance / "sessions" / "s1" / "work" / name, **fake)
        with patch.object(lean_broker, "ensure_broker", return_value={}):
            return lean_broker.submit(self.places[instance], path, expect_mb, "s1")["job"]

    def result(self, instance, job_id):
        path = lean_broker.result_file(self.places[instance], job_id)
        return runtime_support.read_json(path) if path.exists() else None

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(lean_broker.SCRIPT), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", timeout=90)


class SharedBrokerTests(SharedFixture):
    def running(self, brokers):
        return [job["id"] for broker in brokers for job in broker.running()]

    def test_the_instances_draw_on_one_budget_in_one_queue(self):
        self.write_pool(memory_budget_mb=250)
        brokers = self.join()
        # Each instance's own budget would hold its compile beside the other's; the pool holds one of them.
        self.assertEqual([load_settings(i)["lean"]["memory_budget_mb"] for i in self.places], [700, 700])
        self.assertEqual([broker.config["memory_budget_mb"] for broker in brokers], [250, 250])
        second = self.ask(self.other, "A.lean", imports=(), sleep=1)
        time.sleep(0.05)
        first = self.ask(self.instance, "A.lean", imports=(), sleep=1)
        seen = []

        def both_ended():
            compiles = [job for job in self.running(brokers) if job in (first, second)]
            seen.append(compiles)
            return self.result(self.instance, first) and self.result(self.other, second)
        self.turn(both_ended)
        self.assertLessEqual(max(map(len, seen)), 1)
        self.assertEqual([one for one in seen if one][0], [second])  # the one that was submitted first
        # The operator raises the budget while the broker runs, and two compiles then run side by side.
        time.sleep(0.02)
        self.write_pool(memory_budget_mb=2000)
        jobs = [self.ask(instance, "B.lean", imports=(), sleep=2) for instance in self.places]
        self.turn(lambda: sorted(self.running(brokers)) == sorted(jobs))
        self.turn(lambda: all(self.result(i, j) for i, j in zip(self.places, jobs)))

    def test_a_member_recovering_a_running_compile_still_uses_the_pool_budget(self):
        self.write_pool(cpu_threads_budget=1)
        first, second = self.join()
        job = self.ask(self.instance, "A.lean", imports=(), sleep=30)
        self.turn(lambda: job in self.running([first]))
        self.ask(self.other, "B.lean", imports=())
        with patch.object(first, "take_up", side_effect=OSError("cannot read state")), \
                patch.object(lean_broker.traceback, "print_exc"), \
                patch.object(lean_broker, "available_memory", return_value=4096 * lean_broker.MIB), \
                patch.object(second, "launch") as launch:
            self.served.tick()
            self.assertNotIn(self.instance, self.served.served)
            self.assertTrue(second.waiting())
            launch.assert_not_called()
        self.served.retry.clear()
        entered, resume = threading.Event(), threading.Event()
        read_version = lean_broker.Broker.read_version

        def delayed(broker):
            entered.set()
            resume.wait(30)
            read_version(broker)

        try:
            with patch.object(lean_broker.Broker, "read_version", delayed):
                self.served.take_up()
                self.assertTrue(entered.wait(10))
                with patch.object(second, "launch") as launch:
                    self.served.tick()
                    self.assertTrue(second.waiting())
                    launch.assert_not_called()
        finally:
            resume.set()
            lean_broker.cancel(self.paths, job)
        self.turn(lambda: self.result(self.instance, job))
        for host in first.hosts.values():
            host.wait(timeout=10)

    def test_the_state_of_an_instance_shows_that_its_compile_was_passed_by_one_of_another_instance(self):
        # Nothing else of the instance changes then, and `status` reads its state from the file.
        self.write_pool(memory_budget_mb=400)
        brokers = self.join()
        big = self.ask(self.other, "Big.lean", imports=(), expect_mb=150, sleep=60)
        self.turn(lambda: big in self.running(brokers))
        head = self.ask(self.instance, "Head.lean", imports=(), expect_mb=380)
        self.turn(lambda: brokers[0].state["jobs"].get(head, {}).get("reserve"))
        brokers[0].save(now=True)
        small = self.ask(self.other, "Small.lean", imports=(), expect_mb=40)
        self.turn(lambda: small in self.running(brokers))
        brokers[0].save(now=True)  # as a broker does when a client asks for its state
        written = runtime_support.read_json(self.paths.state)["jobs"][head]
        self.assertEqual((written["status"], written["passed"]), ("queued", 1))

    def test_each_instance_keeps_its_files_and_its_lean_to_itself(self):
        runtime_support.write_json(self.other / "settings.json",
                                   {**self.settings, "lean": {**self.settings["lean"], "cache_epoch": "another"}})
        brokers = self.join()
        self.assertEqual(len({broker.state["environment_key"] for broker in brokers}), 2)
        jobs = [self.ask(instance, "A.lean", expect_mb=40) for instance in self.places]
        self.turn(lambda: all(self.result(i, j) for i, j in zip(self.places, jobs)))
        for (instance, paths), job in zip(self.places.items(), jobs):
            self.assertEqual([p.name for p in paths.jobs.glob("j*")], [job])
            self.assertEqual(self.result(instance, job)["status"], "finished")

    def test_a_request_without_an_estimate_carries_the_figure_of_its_own_instance(self):
        # The client of an instance fills a missing estimate from that instance's files: its calibration table,
        # which the shared broker keeps in the instance's folder, and its settings. lean.calibration_expect_mb is
        # no setting of the pool. So a compile measured in one instance gives the other no figure.
        runtime_support.write_json(self.other / "settings.json",
                                   {**self.settings, "lean": {**self.settings["lean"], "calibration_expect_mb": 96}})
        self.join()
        measured = self.ask(self.instance, "A.lean", expect_mb=40, alloc_mb=40, sleep=1)
        self.turn(lambda: self.result(self.instance, measured))
        closure = self.result(self.instance, measured)["closure"]
        table = lean_broker.Calibration(self.paths.calibration)
        figure = math.ceil(table.baseline(closure) + table.entry(closure)["excess_mb"][0])
        jobs = {}
        for instance in self.places:
            path = source(instance / "sessions" / "s1" / "work" / "B.lean")
            out = io.StringIO()
            with patch.object(lean_broker, "ensure_broker", return_value={}), contextlib.redirect_stdout(out):
                self.assertEqual(lean_broker.main(["submit", str(instance), str(path), "--session", "s1"]), 0)
            jobs[instance] = json.loads(out.getvalue())
        self.assertNotIn(figure, (64, 96))
        self.assertEqual([receipt["expect_mb"] for receipt in jobs.values()], [figure, 96])
        self.turn(lambda: all(self.result(instance, receipt["job"]) for instance, receipt in jobs.items()))
        self.assertEqual([(self.result(instance, receipt["job"])["status"], self.result(instance, receipt["job"])["expect_mb"])
                          for instance, receipt in jobs.items()], [("finished", figure), ("finished", 96)])

    def test_an_error_in_one_instance_leaves_the_other_served(self):
        brokers = self.join()
        with patch.object(brokers[0], "take_up", side_effect=KeyError("a defect")), \
                patch.object(lean_broker, "REJOIN_SECONDS", 0.0), patch.object(lean_broker.traceback, "print_exc"):
            self.served.tick()
        self.assertEqual(list(self.served.served), [self.other])
        self.assertIsNone(lean_broker.broker_alive(self.paths))
        job = self.ask(self.other, "A.lean", expect_mb=40)
        self.turn(lambda: self.result(self.other, job))
        self.turn(lambda: len(self.served.started()) == 2)  # and the first is taken up again

    def test_a_launch_that_fails_lets_go_of_its_instance_alone(self):
        brokers = self.join()
        job = self.ask(self.instance, "A.lean", imports=(), expect_mb=40)
        with patch.object(brokers[0], "launch", side_effect=OSError("the folder of the job is gone")), \
                patch.object(lean_broker.traceback, "print_exc"):
            self.turn(lambda: self.instance not in self.served.served)
        self.assertIn(self.other, self.served.served)
        self.served.retry.clear()
        self.turn(lambda: self.result(self.instance, job))  # taken up again, it carries the request on

    def test_rejoining_replays_a_module_exit_after_its_dependent_could_not_be_queued(self):
        first, _ = self.join()
        root = self.instance / "sessions/s1/work"
        source(root / "A.lean", imports=())
        target = source(root / "B.lean", imports=("A",))
        build = self.build(root, [target])
        self.turn(lambda: any(j.get("module") == "A" for j in first.running()))
        with patch.object(first, "new_job", side_effect=OSError("cannot queue B")), \
                patch.object(lean_broker.traceback, "print_exc"):
            self.turn(lambda: self.instance not in self.served.served)
        saved = runtime_support.read_json(self.paths.state)["builds"][build]
        self.assertEqual(saved["modules"]["A"]["status"], "running")
        self.served.retry.clear()
        self.turn(lambda: self.result(self.instance, build))
        result = self.result(self.instance, build)
        self.assertEqual(result["status"], "finished")
        self.assertEqual(result["modules"]["B"]["exit_code"], 0)

    def test_a_broker_that_did_not_start_is_let_go_and_ends_no_others_service(self):
        with patch.object(lean_broker.Broker, "read_version", side_effect=[KeyError("a defect"), None, None]), \
                patch.object(lean_broker, "REJOIN_SECONDS", 0.0), \
                patch.object(lean_broker.traceback, "print_exc") as shown:
            self.join()
        shown.assert_called_once_with()  # the message of a defect does not say where it is; the log does

    def test_an_instance_is_let_go_when_its_settings_name_another_broker_and_its_own_takes_over(self):
        self.join()
        self.assertEqual(lean_broker.broker_alive(self.paths)["shared"], str(self.folder.resolve()))
        time.sleep(0.02)
        self.write_settings(shared_broker=None)
        self.turn(lambda: self.instance not in self.served.served)
        self.assertIsNone(lean_broker.broker_alive(self.paths))
        self.assertFalse(self.shared.entry(self.instance).exists())
        with runtime_support.InstanceLock(self.paths.lock, "Lean broker"):
            pass  # the lock is free for a broker of the instance's own
        self.assertIn(self.other, self.served.served)

    def test_an_instance_of_which_nothing_is_at_work_is_let_go(self):
        brokers = self.join()
        (self.other / "runner/process.json").unlink()
        with patch.object(lean_broker, "IDLE_SECONDS", 0.2):
            self.assertFalse(brokers[0].idle())  # its runner is alive
            self.turn(lambda: self.other not in self.served.served)
        self.assertIn(self.instance, self.served.served)

    def test_ending_an_instances_broker_lets_go_of_that_instance_alone(self):
        self.join()
        ended, remove = [], lean_broker.remove_request
        refused = [False]  # the first removal of the entry meets the shared broker as it reads that file
        client = threading.Thread(target=lambda: ended.append(lean_broker.stop_broker(self.paths)))
        with patch.object(lean_broker, "remove_request",
                          side_effect=lambda path: refused.pop() if refused else remove(path)):
            client.start()
            self.turn(lambda: not client.is_alive())
        self.assertEqual(ended, [True])
        self.assertEqual(list(self.served.served), [self.other])

    def test_a_read_error_does_not_withdraw_a_members_request(self):
        first, other = self.join()
        entry = self.shared.entry(self.instance)
        read = lean_broker.read_json
        refused = []

        def refuse_one(path):
            if path == entry:
                refused.append(path)
                raise PermissionError("request temporarily unreadable")
            return read(path)

        with patch.object(lean_broker, "read_json", side_effect=refuse_one):
            self.served.tick()
        self.assertEqual(refused, [entry])
        self.assertTrue(entry.exists())
        self.assertCountEqual(self.served.started(), [first, other])
        self.served.tick()
        self.assertCountEqual(self.served.started(), [first, other])

    def test_a_broker_that_still_serves_the_instance_alone_is_waited_for(self):
        self.served = self.shared_broker()
        with runtime_support.InstanceLock(self.paths.lock, "Lean broker"), \
                patch.object(lean_broker, "launch_shared", return_value=None), \
                patch.object(lean_broker, "REJOIN_SECONDS", 0.0):
            lean_broker.launch_broker(self.paths)
            self.served.tick()
            self.assertEqual(self.served.served, {})
        self.served.retry.clear()
        self.turn(lambda: len(self.served.started()) == 1)

    def test_a_rejected_settings_file_leaves_the_last_settings_in_force(self):
        brokers = self.join()
        time.sleep(0.02)
        self.shared.settings.write_text('{"memory_budget": 5}', encoding="utf-8")
        self.served.tick()
        self.assertEqual(brokers[0].config["memory_budget_mb"], 2000)
        shown = runtime_support.read_json(self.shared.state)
        self.assertIn("memory_budget", shown["config_error"])
        time.sleep(0.02)
        self.write_pool(memory_budget_mb=1500)
        self.served.tick()
        self.assertEqual(brokers[0].config["memory_budget_mb"], 1500)
        self.assertIsNone(runtime_support.read_json(self.shared.state)["config_error"])

    def test_a_derived_budget_allows_for_the_sessions_of_all_instances(self):
        self.write_pool(memory_budget_mb=None)
        with patch.object(runtime_support, "memory_status", return_value=(32 * 1024 ** 3, 8 * 1024 ** 3)):
            brokers = self.join()
        # Each of the two instances allows two sessions.
        self.assertEqual(brokers[0].config["derived"]["max_sessions"], 4)
        self.assertEqual(brokers[0].config["memory_budget_mb"], 32 * 1024 - 512 * 4)


class ConnectionTests(SharedFixture):
    def test_the_setting_is_an_absolute_path_and_counts_once_init_has_made_the_instance(self):
        self.write_settings(shared_broker="relative/folder")
        with self.assertRaisesRegex(ValueError, "shared_broker"):
            load_settings(self.instance)
        self.write_settings(shared_broker=str(self.folder))
        self.assertEqual(lean_broker.shared_folder(self.paths), self.folder.resolve())
        (self.instance / "instance.json").unlink()
        self.assertIsNone(lean_broker.shared_folder(self.paths))

    def test_status_keeps_other_members_when_one_leaves_during_the_lookup(self):
        for instance in self.places:
            runtime_support.write_json(self.shared.entry(instance), {"instance": str(instance)})
        first, second = sorted(self.shared.instances.glob("*.json"))
        kept = runtime_support.read_json(first)["instance"]
        read = lean_broker.read_json

        def release_during_lookup(path):
            if path == first:
                second.unlink()
            return read(path)

        with patch.object(lean_broker, "read_json", side_effect=release_during_lookup):
            shown = lean_broker.shared_status(self.folder)
        self.assertEqual([one["instance"] for one in shown["instances"]], [str(Path(kept).resolve())])

    def test_a_folder_that_is_no_shared_broker_is_refused(self):
        self.write_settings(shared_broker=str(self.root / "nowhere"))
        with self.assertRaisesRegex(ValueError, "shared start"):
            load_settings(self.instance)
        self.assertIsNone(lean_broker.shared_folder(self.paths))
        for action in ("stop", "status"):
            self.assertEqual(self.cli("shared", action, self.root / "nowhere").returncode, 1)
        # A folder with another settings file, such as an instance's, is refused before anything is made in it.
        self.assertEqual(self.cli("shared", "start", self.instance).returncode, 1)
        self.assertFalse((self.instance / "instances").exists())

    def test_why_a_shared_broker_does_not_start_stands_where_its_readers_are_sent(self):
        self.shared.settings.write_text('{"memory_budget": 5}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "memory_budget"):
            self.shared_broker().serve()
        self.assertIn("memory_budget", lean_broker.shared_status(self.folder)["config_error"])
        # A client of a connected instance is sent to the log of the shared broker, where its output goes.
        with patch.object(lean_broker, "launch_shared", return_value=None), \
                patch.object(lean_broker, "READY_SECONDS", 0.3), self.assertRaises(lean_broker.NoBroker) as raised:
            lean_broker.ensure_broker(self.paths)
        self.assertIn(str(self.shared.log), str(raised.exception))

    def test_a_dedicated_broker_hands_queued_work_to_a_stopped_pool_without_launching(self):
        self.write_settings(shared_broker=None)
        broker = self.start_broker()
        job = self.submit(self.session_file("s1", imports=()))
        self.shared.stop.touch()
        self.write_settings(shared_broker=str(self.folder))
        with patch.object(broker, "launch") as launch:
            broker.tick()
            launch.assert_not_called()
        broker.save(now=True)
        self.assertEqual(lean_broker.job_record(self.paths, job)["status"], "queued")

    def test_a_broker_of_the_instance_alone_ends_when_its_settings_come_to_name_a_shared_one(self):
        with patch("builtins.print"):
            self.assertEqual(lean_broker.Broker(self.instance, log_path=self.paths.log).serve(), 0)
        self.paths.process.unlink()  # the in-process broker has stopped, but the test process still lives
        self.assertIn("names a shared broker", self.paths.log.read_text(encoding="utf-8"))

    def test_a_publication_that_needs_a_build_waits_without_reading_the_canon_while_there_is_no_broker(self):
        self.shared.stop.touch()
        engine = runner.Runner.__new__(runner.Runner)
        engine.instance, engine.build_seen, engine.no_broker = self.instance, None, None
        engine.state = {"jobs": {"j1": {"task": {"candidate_hashes": {}}}}}
        publication = {"event": {"kind": "change", "id": "c1"}, "stage": "apply", "job": "j1"}
        candidate = self.root / "candidate"
        candidate.mkdir()
        with patch.object(engine, "publication_candidate", return_value=candidate), \
                patch.object(runner.Canon, "load_index", return_value={}) as read, \
                patch.object(runner, "remove_derived", side_effect=InterruptedRun):
            with self.assertRaises(InterruptedRun):  # a change of written texts alone goes on to the candidate
                engine.advance_build(publication)
            read.reset_mock()
            (candidate / "lean").mkdir()
            self.assertFalse(engine.advance_build(publication))  # the operator has stopped the shared broker
            self.shared.stop.unlink()
            engine.no_broker = "c1"  # an earlier pass found no broker, and none is alive
            self.assertFalse(engine.advance_build(publication))
            read.assert_not_called()
            with patch.object(lean_broker, "broker_alive", return_value={"process": {}}), \
                    self.assertRaises(InterruptedRun):
                engine.advance_build(publication)

    def test_start_serves_the_clients_and_stop_holds_until_the_next_start(self):
        runtime_support.remove_tree(self.folder)  # the command makes the folder here, and not the fixture
        started = self.cli("shared", "start", self.folder)
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual(set(runtime_support.read_json(self.shared.settings)), set(lean_broker.POOL_KEYS))
        self.write_pool()  # an edit while the broker runs: the defaults would have it wait for free memory of the machine
        path = source(self.instance / "sessions/s1/work/A.lean", marker="SHARED")
        command = ("run", self.instance, path, "--session", "s1", "--expect-mb", "60")
        ran = self.cli(*command)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("SHARED", ran.stdout)
        version = self.cli("version", self.other)  # another client, of the other instance
        self.assertIn("fake", version.stdout, version.stderr)
        shown = json.loads(self.cli("shared", "status", self.folder).stdout)
        self.assertTrue(shown["broker_alive"])
        self.assertEqual([one["served"] for one in shown["instances"]], [True, True])
        self.assertEqual([one["state_request_answered"] for one in shown["instances"]], [True, True])
        self.assertEqual(shown["config"]["memory_budget_mb"], 2000)
        process = shown["broker"]["process"]
        self.assertEqual({lean_broker.broker_alive(paths)["process"]["pid"] for paths in self.places.values()},
                         {process["pid"]})
        stopped = self.cli("shared", "stop", self.folder)
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertFalse(runtime_support.alive(process))
        # No client and no runner starts it while the stop stands.
        self.assertTrue(lean_broker.stopped_by_operator(self.paths))
        self.assertIsNone(lean_broker.launch_broker(self.paths))
        with patch.object(lean_broker, "READY_SECONDS", 0.5), \
                self.assertRaisesRegex(RuntimeError, "stopped by the operator"):
            lean_broker.ensure_broker(self.paths)
        self.assertEqual(self.cli("shared", "start", self.folder).returncode, 0)
        again = self.cli(*command)
        self.assertEqual(again.returncode, 0, again.stderr)

    def test_a_connected_client_starts_a_shared_broker_that_has_died(self):
        self.assertEqual(self.cli("shared", "start", self.folder).returncode, 0)
        dead = lean_broker.broker_alive(self.shared)["process"]
        runtime_support.terminate_process(dead)
        self.wait_gone(dead)
        info = lean_broker.ensure_broker(self.paths)
        self.assertEqual(info["shared"], str(self.folder.resolve()))
        self.assertNotEqual(info["process"], dead)


if __name__ == "__main__":
    unittest.main()
