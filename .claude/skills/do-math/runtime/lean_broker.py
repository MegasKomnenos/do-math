"""Schedule Lean compiles for research sessions and return their results.

Sessions use the client to submit work and retrieve results. A client can stop
waiting without cancelling the request.

A dedicated broker (`serve`) schedules compiles for one instance. A shared broker
(`shared serve`) schedules several instances' jobs against the same memory and
thread budgets. In both modes the broker holds runner/lean/lock for each instance
it serves and keeps that instance's measurements and results in its own folder.

Each compile has a separate job host (`_job`). It launches Lean and saves its exit
code so a replacement broker can collect the result.
"""

import argparse
from collections import defaultdict
import ctypes
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import traceback
import uuid

from canon import IMPORT_LINE, header_code
from coordination import ACTIVE_STATUSES, session_live
from runtime_support import (LEAN_DEFAULTS, InstanceLock, alive, available_memory, file_stamp,
                    lean_config, popen_options, process_identity, read_json, remove_file, require_current_instance,
                    runner_alive, terminate_process, wait_for_go, write_json, write_json_compact)
from settings import check_resources, load_settings

SCRIPT = Path(__file__).resolve()
MIB = 1024 * 1024
POLL = 0.25
# Poll for result.json between full record reads. Reading the state file on
# every poll would also load every other active and recently finished request.
WAIT_FIRST = 0.25  # first pause in seconds, increasing by 50% each time
WAIT_CAP = 1.0  # maximum delay between polls
STATE_SECONDS = 10.0  # the broker writes state.json at most this often, and at once in the cases Broker.save names
STATE_REQUEST = ".state"  # an empty file with this suffix in the queue asks the broker to write its state now
TREE_SECONDS = 1.0  # a running compile's processes are listed again at most this often
UNREAD_SECONDS = 5.0  # a calibration compile whose memory went unread for this long gives no baseline (Broker.sample)
ESTIMATE_BASIS = 5  # the fewest measured import sets from which the baseline of a new set is estimated
ACTIVE = ("queued", "running")
FINISHED = ("finished", "failed", "cancelled")
BROKER_SESSION = "broker"
# Publication builds use "runner". Initialization and operator builds use
# "operator". Their modules inherit the build's queue position (Broker.new_job).
# Completed builds under either name are eligible for cleanup (cleanup.survey_compiles).
OWNERS = ("runner", "operator")
NICE = {"normal": 0, "below_normal": 10, "idle": 19}
WINDOWS_PRIORITY = {"normal": 0x20, "below_normal": 0x4000, "idle": 0x40}
P90 = 1.2816  # the standard-normal 90th percentile: an estimate is read as a probable peak
HISTORY = 20  # samples kept per import closure
KEEP_FINISHED = 200  # finished job records kept in the broker state; result.json files stay
KEEP_BUILD_SECONDS = 600.0  # a finished build stays in the broker state, where `status` lists it, this long; its result.json stays
READY_SECONDS = 20.0
# These settings apply to the whole pool. Each instance controls the rest.
POOL_KEYS = ("memory_budget_mb", "confidence", "min_free_memory_mb", "cpu_threads_budget", "max_passes")
IDLE_SECONDS = 60.0  # release an instance after this much idle time (Broker.idle)
REJOIN_SECONDS = 10.0  # delay before retrying a failed connection to an instance
# The emitted files a `module` file reads of a module it imports. Of the others, `.olean.private` holds proofs
# and `.olean.server` editor data; the `.ir.sig` that Lean 4.36 adds is written by `lean` without content of its own.
PUBLIC_SUFFIXES = (".olean", ".ir")
JOB_ID = re.compile(r"^[jc][0-9a-f]{32}$")  # a job folder name; anything else never touches the file system
BUILD_ID = re.compile(r"^b[0-9a-f]{32}$")
MODULE_PART = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")  # one component of a module name, as a file name
# Modules of the toolchain itself; a local module under these names would shadow them for every compile.
TOOLCHAIN_ROOTS = ("Init", "Lean", "Std", "Lake")


# ----------------------------------------------------------------------------- files

class Paths:
    def __init__(self, instance):
        self.instance = Path(instance).resolve()
        self.root = self.instance / "runner/lean"
        self.lock = self.root / "lock"
        self.process = self.root / "process.json"
        self.state = self.root / "state.json"
        self.calibration = self.root / "calibration.json"
        self.queue = self.root / "queue"
        self.jobs = self.root / "jobs"
        self.sources = self.root / "calibration"
        self.builds = self.root / "builds"
        self.cache = self.root / "cache"  # emitted module files and logs; a manifest marks complete entries
        self.log = self.root / "broker.log"

    def ensure(self):
        for directory in (self.root, self.queue, self.jobs, self.sources, self.builds, self.cache):
            directory.mkdir(parents=True, exist_ok=True)

    def job(self, job_id):
        if not JOB_ID.fullmatch(job_id):
            raise ValueError('invalid job ID')
        return self.jobs / job_id

    def build(self, build_id):
        if not BUILD_ID.fullmatch(build_id):
            raise ValueError('invalid build ID')
        return self.builds / build_id


def read_header(data):
    """What the header of a Lean source says, read from the source's bytes around ordinary and nested comments
    (canon.header_code).

    `imports` are the imported module names, sorted. `module` says whether the file is written in
    Lean's module system: its first token that is not a comment or blank is `module`. `all` says
    whether some import is an `import all`, which reads the private data of what it imports."""
    imports = set()
    module = private = False
    first = True
    # A byte order mark hides neither the first import nor the first token.
    lines = (raw.decode("utf-8", errors="replace") for raw in data.removeprefix(b"\xef\xbb\xbf").splitlines())
    for _, _, stripped in header_code(lines):
        if first:
            module, first = stripped.split()[0] == "module", False
        match = IMPORT_LINE.match(stripped)
        if match:
            imports.add(match[2])
            private = private or bool(match[1])
        elif stripped not in ("prelude", "module"):
            break
    return {"imports": sorted(imports), "module": module, "all": private}


def reads_of(header):
    """How much a file with this header (read_header) reads of the modules it imports: `public` or `full`.

    A `module` file reads the public output of what it imports. A plain file reads the private
    data too, and so does a module with an `import all`. A module's cache key is made from the
    matching identity of each local module it reads (module_key), and the baselines of the two
    are kept apart (closure_key)."""
    return "public" if header["module"] and not header["all"] else "full"


def closure_key(environment, imports, direct=False, reads="full"):
    """One key per (environment identity, import set, launch mode, way of reading the imports); a new
    Lean or a changed environment_key makes old baselines invisible. `environment` is
    Broker.environment_identity().

    A compile launched directly, without `lake env` in front of it, costs less than one launched through
    lake, so the baselines of the two are kept apart.

    `reads` is what reads_of gives for the compiled file. A compile that reads only the public
    output of its imports loads less of them, so the baselines of the two ways are kept apart as
    well, each measured with a file of its own kind (Broker.calibration_job). A `module` file with an `import all`
    is keyed `full`, although it reads in full only the modules it names so and loads its other
    imports as any `module` file does, so its peak can stay below its baseline."""
    text = (environment + "\n" + "\n".join(imports) + ("\ndirect" if direct else "")
            + ("\npublic" if reads == "public" else ""))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def environment_of(state):
    """The Lean version and environment_key of a broker's state in one string: the environment that the
    calibration closures and the module cache keys made under that state belong to.

    The broker makes its keys from this (Broker.environment_identity), and the command that sweeps the
    cache makes the keys of the canon's modules from the state file with it (cleanup.canon_keys)."""
    return (state['version'] or '') + '\n' + state['environment_key']


# ------------------------------------------------------------------- module trees

def module_name(root, path):
    """`<root>/Foo/Bar.lean` is the module `Foo.Bar`, exactly as `lean -R <root>` names it.

    `root` is the module root as `Path.resolve` gives it. Resolving a path asks the file system, and a build of
    the canon names one root and a target for every module, so the caller resolves the root once and only the
    target is resolved here."""
    relative = Path(path).resolve().relative_to(root)
    parts = relative.with_suffix("").parts
    if relative.suffix != ".lean" or not all(MODULE_PART.match(p) for p in parts):
        raise ValueError(f"not a module path under the root: {path}. For a module such as Foo.Bar, use Foo/Bar.lean.")
    return ".".join(parts)


def module_path(root, name):
    return Path(root).joinpath(*name.split(".")).with_suffix(".lean")


def reached(local, needs):
    """Every local module that a file reads which imports the modules of `local`, directly or through another:
    each once, in dependency order. `needs(name)` gives the same of one of those modules.

    The order is part of a module's cache key (module_key), so whatever makes one takes it from here."""
    found = {}  # its keys, each module once and in the order in which the imports reach it
    for dep in local:
        found.update(dict.fromkeys([*needs(dep), dep]))
    return list(found)


def discover_modules(root, targets):
    """The targets and every local module they import, directly or not, in dependency order.

    An import is local when `<root>/<its path>.lean` exists; anything else is external
    (Mathlib, the toolchain). Returns [(name, module)] with every module after the ones it
    imports. A module carries its `source` and the hash of its bytes, its `imports`, split into
    `local` and `external`, and what its cache key needs (module_key): `needs`, every local
    module it imports directly or through another, in dependency order, and `reads`, which of
    their two output identities its compile depends on. Rejects an import cycle, an unreadable
    file, and a local module that would shadow the toolchain or an external import."""
    root = Path(root).resolve()
    modules = _direct_modules(root, (module_name(root, target) for target in targets))
    for module in modules.values():
        module["needs"] = reached(module["local"], lambda dep: modules[dep]["needs"])
    return list(modules.items())


def _direct_modules(root, names):
    """Read the target modules and their imports under a resolved root, in dependency order.

    Registration already has the target names. It needs only direct edges here.
    advance_build computes transitive dependencies when it can form a cache key.
    """
    modules, visiting = {}, []

    @functools.cache  # the modules of a canon share most of their imports
    def is_local(name):
        return module_path(root, name).is_file()

    def visit(name):
        if name in modules:
            return
        if name in visiting:
            cycle = visiting[visiting.index(name):] + [name]
            raise ValueError("import cycle: " + " -> ".join(cycle))
        visiting.append(name)
        source = module_path(root, name)
        data = source.read_bytes()  # OSError if the file cannot be read
        header = read_header(data)
        imports = header["imports"]
        local = [i for i in imports if is_local(i)]
        for dep in local:
            visit(dep)
        visiting.pop()
        modules[name] = {"source": str(source), "source_sha256": hashlib.sha256(data).hexdigest(),
                         "imports": imports, "local": local, "external": [i for i in imports if not is_local(i)],
                         "reads": reads_of(header)}

    for name in names:
        visit(name)
    external = {}
    for imported in sorted({i for m in modules.values() for i in m["external"]}):
        external.setdefault(imported.partition(".")[0], imported)
    for name in modules:
        first = name.split(".")[0]
        if first in TOOLCHAIN_ROOTS:
            raise ValueError(f"local module {name} would shadow the toolchain's {first} modules")
        # An import with no file under the root is read as the library's, so a mistyped or missing
        # module of the session's own lands here as well; the reason names both readings.
        clash = external.get(first)
        if clash:
            raise ValueError(f"local module {name} would shadow the library's {first} modules. "
                             f"The source file is missing for {clash}, so the broker treated that import "
                             f"as external. If it should be local, check the name and path under the module root.")
    return modules


def module_key(environment, name, source_sha256, read):
    """The cache key of a module: what decides the files its compile emits.

    `environment` is Broker.environment_identity(), `source_sha256` the hash of the module's source
    bytes, and `read` a list of (module, identity) for every local module the compile reads, the
    ones it imports directly and the ones it reaches through them (`needs` in discover_modules).
    The identity is a hash of that module's compiled output (output_identities), not of its source:
    the public one for a `module` file without `import all`, the full one otherwise (reads_of).

    The full identity is conservative for mixed imports. A change in any of the emitted files
    can force a rebuild, even if only one import needs private data. Replacing a proof changes
    its module's own key. For ordinary public imports that edit matters to an importer only if
    it changes public output.

    Include transitive imports because the compiler reads them too. With Lean 4.32.0, a changed
    statement in E left the files of D, which imports E without using the statement, byte-identical.
    M imports D and uses the statement from E. It no longer compiled. The root path is absent
    from the key so sessions can reuse the same compiled modules across checkouts."""
    digest = hashlib.sha256()
    for part in [environment, name, source_sha256] + [f"{module}={identity}" for module, identity in read]:
        digest.update(part.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()[:32]


def emitted_files(olean):
    """[(suffix, path)] for every file a module compile wrote beside its .olean, the .olean included."""
    olean = Path(olean)
    return [(p.name[len(olean.stem):], p) for p in sorted(olean.parent.glob(olean.stem + ".*")) if p.is_file()]


def output_identities(files):
    """The two identities of a compiled module, from its emitted files as emitted_files gives them.

    `public` is a hash of the .olean and .ir files, which are all that a `module` file reads
    on an ordinary import; `full` is a hash of every emitted file."""
    public, full = hashlib.sha256(), hashlib.sha256()
    for suffix, path in files:
        data = Path(path).read_bytes()
        header = f"{suffix}\n{len(data)}\n".encode("utf-8")
        full.update(header)
        full.update(data)
        if suffix in PUBLIC_SUFFIXES:
            public.update(header)
            public.update(data)
    return {"public": public.hexdigest()[:32], "full": full.hexdigest()[:32]}


def cached_entry(cache, key):
    """A complete entry's emitted suffixes and output identities in the cache folder `cache`, or None.

    A complete entry has both output identities, the emitted files including the .olean,
    and both logs. The logs supply the compiler output for cached targets."""
    cache = Path(cache)
    try:
        manifest = read_json(cache / (key + ".artifacts.json"))
        suffixes, identities = manifest["artifacts"], {"public": manifest["public"], "full": manifest["full"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(suffixes, list) or ".olean" not in suffixes:
        return None
    if not all((cache / (key + suffix)).is_file() for suffix in (*suffixes, ".stdout.log", ".stderr.log")):
        return None
    return suffixes, identities


def link_or_copy(source, target):
    """Put the file `source` at `target` as a hard link to it, or as a copy where no link can be made.

    A link takes no room of its own. None can be made to another volume, on a file system without
    hard links, or to a file that already has as many links as the file system allows (1023 on
    NTFS), and the file is copied then. Whatever stood at `target` is removed first and never
    written into, because it may itself be a link to a file that others read."""
    target = Path(target)
    target.unlink(missing_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


# ---------------------------------------------------------------------- processes

def process_tree(pid):
    """pid and every descendant, parents before children. `lake env lean` is two processes."""
    children = defaultdict(list)
    if os.name == "nt":
        for child, parent in _windows_processes():
            children[parent].append(child)
        # Windows keeps a dead parent's PID in its children; a process created before its
        # recorded parent cannot be that parent's child, so only younger children are followed.
        births = {}
        def born(candidate):
            if candidate not in births:
                births[candidate] = _windows_birth(candidate)
            return births[candidate]
        order, stack = [], [pid]
        while stack:
            current = stack.pop()
            order.append(current)
            parent_birth = born(current)
            if parent_birth is None:
                continue
            stack.extend(child for child in children.get(current, [])
                         if (child_birth := born(child)) is not None and child_birth >= parent_birth)
        return order
    else:
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            try:
                stat = Path(entry.path, "stat").read_bytes()  # as bytes: the name a process gave itself need not be text
            except OSError:
                continue
            children[int(stat.rsplit(b")", 1)[1].split()[1])].append(int(entry.name))
    order, stack = [], [pid]
    while stack:
        current = stack.pop()
        order.append(current)
        stack.extend(children.get(current, []))
    return order


def private_memory_mb(pids):
    """Private (anonymous / committed) memory of the processes, in MiB; shared mappings excluded."""
    total = 0
    for pid in pids:
        try:
            total += _private_bytes(pid)
        except (OSError, ValueError, KeyError):  # gone, or a zombie without memory fields
            continue
    return total / MIB


if os.name == "nt":
    from ctypes import wintypes
    from runtime_support import WIN as KERNEL, windows_birth
    PSAPI = ctypes.WinDLL("psapi", use_last_error=True)

    class PROCESSENTRY32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]

    class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in
            ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
             "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage",
             "PeakPagefileUsage", "PrivateUsage")]

    KERNEL.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    KERNEL.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    KERNEL.Process32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
    KERNEL.Process32First.restype = wintypes.BOOL
    KERNEL.Process32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
    KERNEL.Process32Next.restype = wintypes.BOOL
    PSAPI.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wintypes.DWORD]
    PSAPI.GetProcessMemoryInfo.restype = wintypes.BOOL

    def _windows_birth(pid):
        """Creation time as an integer, or None if the process cannot be opened (gone, or not ours)."""
        handle = KERNEL.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            return int(windows_birth(handle))
        except OSError:
            return None
        finally:
            KERNEL.CloseHandle(handle)

    def _windows_processes():
        snapshot = KERNEL.CreateToolhelp32Snapshot(0x2, 0)
        if snapshot == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            entry = PROCESSENTRY32()
            entry.dwSize = ctypes.sizeof(entry)
            ok = KERNEL.Process32First(snapshot, ctypes.byref(entry))
            while ok:
                yield entry.th32ProcessID, entry.th32ParentProcessID
                ok = KERNEL.Process32Next(snapshot, ctypes.byref(entry))
        finally:
            KERNEL.CloseHandle(snapshot)

    def _private_bytes(pid):
        handle = KERNEL.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            raise OSError(ctypes.get_last_error(), "cannot open process")
        try:
            counters = PROCESS_MEMORY_COUNTERS_EX()
            counters.cb = ctypes.sizeof(counters)
            if not PSAPI.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                raise ctypes.WinError(ctypes.get_last_error())
            return counters.PrivateUsage
        finally:
            KERNEL.CloseHandle(handle)
else:
    def _private_bytes(pid):
        fields = {}
        for line in Path(f"/proc/{pid}/status").read_bytes().splitlines():
            key, _, value = line.partition(b":")
            fields[key] = value
        if b"RssAnon" in fields:
            return int(fields[b"RssAnon"].split()[0]) * 1024
        return (int(fields[b"VmRSS"].split()[0]) - int(fields.get(b"RssFile", b"0 kB").split()[0])) * 1024


def terminate_tree(pid):
    """Terminate a process and its descendants, children first; a reused PID is left alone."""
    errors = []
    for victim in reversed(process_tree(pid)):
        try:
            identity = process_identity(victim)
            if identity:
                terminate_process(identity)
        except (OSError, RuntimeError) as exc:
            errors.append(f"{victim}: {exc}")
    return errors


# ---------------------------------------------------------------------- job host

def job_host(job_dir, attempt=None):
    """Parent of one Lean process; records its identity and exit like the session host."""
    job_dir = Path(job_dir)
    launch = read_json(job_dir / "launch.json")
    # A GO that the broker wrote as it died belongs to a job that the next broker adopts as started, so Lean runs.
    if not wait_for_go(job_dir, launch["broker"], abort=job_dir / "ABORT_HOST"):
        return 1
    # A broker that died before saving this host can leave it waiting for a later launch of the same job.
    if read_json(job_dir / "launch.json").get("attempt") != attempt:
        return 1
    result = {"exit_code": None}
    with (job_dir / "stdout.log").open("wb") as out, (job_dir / "stderr.log").open("wb") as err:
        child = None
        try:
            options = popen_options()
            if os.name == "nt":
                options["creationflags"] |= WINDOWS_PRIORITY[launch["priority"]]
            elif NICE[launch["priority"]]:
                # Set before exec so that every process Lean's command starts (lake, then lean) inherits it.
                # The host is single-threaded, so preexec_fn is safe here.
                options["preexec_fn"] = lambda: os.nice(NICE[launch["priority"]])
            started = time.time()
            child = subprocess.Popen(launch["argv"], cwd=launch["cwd"], env={**os.environ, **launch["env"]},
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=err, shell=False, **options)
            write_json(job_dir / "process.json", {"process": process_identity(child.pid),
                       "pid": child.pid, "started_at": started})
        except OSError as exc:
            result["launch_error"] = str(exc)
        finally:
            if child is not None:
                result["exit_code"] = child.wait()
    result["finished_at"] = time.time()
    write_json(job_dir / "exit.json", result)
    return 0


# ------------------------------------------------------------------ calibration

class Calibration:
    """What compiles of each import closure have cost in this instance. Only the broker writes it."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = read_json(self.path) if self.path.exists() else {"entries": {}}
        self._spreads = {}  # One value per measured history, shared by jobs of this closure.
        self.dirty = False

    def entry(self, key):
        return self.data["entries"].get(key)

    def baseline(self, key):
        entry = self.entry(key)
        return entry["baseline_mb"] if entry and entry.get("baseline_mb") is not None else None

    def known(self, key):
        """Calibrated, or calibration tried and failed: either way no new calibration job is due."""
        return self.entry(key) is not None

    def record_baseline(self, key, identity, baseline_mb, import_seconds, closure_mb=None):
        """`identity` is what the key hashes, in readable form: imports, version, environment_key, direct and reads.

        `closure_mb` is the size on disk of everything the imports load (Library.closure_mb), kept so
        that the baselines of later sets can be estimated from this measured one."""
        entry = self.data["entries"].setdefault(key, {**identity, "excess_mb": [], "seconds": []})
        entry.update(baseline_mb=round(baseline_mb, 1), import_seconds=round(import_seconds, 1),
                     calibrated_at=time.time(), failed=None, estimated=False, closure_mb=closure_mb)
        self.dirty = True

    def record_estimate(self, key, identity, baseline_mb, closure_mb, measured_sets):
        """A baseline that was not measured but estimated from `measured_sets` measured ones (Broker.estimate_baseline)."""
        entry = self.data["entries"].setdefault(key, {**identity, "excess_mb": [], "seconds": []})
        entry.update(baseline_mb=round(baseline_mb, 1), import_seconds=None, calibrated_at=time.time(), failed=None,
                     estimated=True, closure_mb=closure_mb, measured_sets=measured_sets)
        self.dirty = True

    def record_failure(self, key, identity, exit_code, reason):
        """A calibration that did not succeed; compiles of this closure run on their own estimates."""
        entry = self.data["entries"].setdefault(key, {**identity, "excess_mb": [], "seconds": []})
        entry.update(baseline_mb=None, import_seconds=None, calibrated_at=time.time(),
                     failed={"exit_code": exit_code, "reason": reason})
        self.dirty = True

    def record_job(self, key, excess_mb, seconds):
        entry = self.entry(key)
        if entry is None:
            return
        entry["excess_mb"] = (entry["excess_mb"] + [round(excess_mb, 1)])[-HISTORY:]
        self._spreads.pop(key, None)
        entry["seconds"] = (entry["seconds"] + [round(seconds, 1)])[-HISTORY:]
        self.dirty = True

    def spread(self, key):
        """The measured spread of the closure's excess relative to its mean; None until two samples."""
        if key not in self._spreads:
            entry = self.entry(key)
            excess = entry["excess_mb"] if entry else []
            if len(excess) < 2:
                return None
            mean = statistics.fmean(excess)
            self._spreads[key] = statistics.pstdev(excess) / mean if mean else None
        return self._spreads[key]

    def save(self):
        if self.dirty:
            write_json(self.path, self.data)
            self.dirty = False


class Library:
    """What each compiled module of the imported library imports, and how large it is on disk.

    A compile loads the modules it imports and, through them, everything those import, each module
    once. Which modules those are is read from the `.ilean` file that stands beside each compiled
    module and lists its direct imports, so neither the sources nor the compiler is needed. What was
    read is kept in one file per Lean environment, since a library does not change within one."""

    def __init__(self, path, roots):
        self.path, self.roots = Path(path), [Path(root) for root in roots]
        try:
            self.modules = read_json(self.path) if self.path.exists() else {}
        except (OSError, ValueError):
            self.modules = {}
        self.dirty = False

    def read(self, name):
        """[MiB of the module's public and private compiled files, its direct imports], or None if not found."""
        relative = name.replace("«", "").replace("»", "").replace(".", "/")
        marker = b'"directImports":'
        for root in self.roots:
            try:
                raw = (root / (relative + ".ilean")).read_bytes()
            except OSError:
                continue
            at = raw.find(marker)
            if at < 0:
                return None  # a form of the file this reader does not know; the set is then measured
            try:
                listed, _ = json.JSONDecoder().raw_decode(raw[at + len(marker):].decode("utf-8", "replace").lstrip())
            except ValueError:
                return None
            if not isinstance(listed, list):
                return None
            imports = [entry[0] if isinstance(entry, list) and entry else
                       entry.get("module") if isinstance(entry, dict) else entry for entry in listed]
            if not all(isinstance(entry, str) and entry for entry in imports):
                return None
            size = 0
            for suffix in (".olean", ".olean.private"):
                try:
                    size += (root / (relative + suffix)).stat().st_size
                except OSError:
                    pass
            return [round(size / MIB, 3), imports] if size else None
        return None

    def closure_mb(self, imports):
        """MiB of compiled files in everything the imports load, each module once; None if a module is not found.

        `Init` is always among them: Lean adds it to every file that is not itself part of it."""
        seen, stack, total = set(), [*imports, "Init"], 0.0
        while stack:
            name = stack.pop()
            if name in seen:
                continue
            seen.add(name)
            found = self.modules.get(name)
            if found is None:
                found = self.read(name)
                if found is None:
                    return None
                self.modules[name] = found
                self.dirty = True
            total += found[0]
            stack.extend(found[1])
        return round(total, 1)

    def save(self):
        if self.dirty:
            write_json_compact(self.path, self.modules)
            self.dirty = False


# ------------------------------------------------------------------- admission

def reservation(expect_mb, baseline_mb, cv, current_mb=None):
    """Reserve a floor, expected excess and standard deviation in MiB for one compile.

    Charge the import baseline in full. This is a scheduling assumption. Even a measured
    baseline can exceed a later peak (closure_key). With no baseline, charge the entire
    estimate and allow a spread of a quarter of it.

    Otherwise read the estimate as a 90th percentile. For the excess above the baseline
    solve mean + P90 * sd = max(0, estimate - baseline), with sd = cv * mean. Broker.reserve
    uses the measured coefficient of variation or default_spread if absent or zero.
    As current use rises above the floor, count that memory in full and subtract it from
    the remaining expected excess, leaving the spread unchanged."""
    if baseline_mb is None:
        certain, mean, sd = float(expect_mb), 0.0, 0.25 * expect_mb
    else:
        excess = max(0.0, expect_mb - baseline_mb)
        mean = excess / (1 + P90 * cv)
        sd = cv * mean
        certain = float(baseline_mb)
    if current_mb is not None:
        grown = max(certain, current_mb)
        mean = max(0.0, certain + mean - grown)
        certain = grown
    return certain, mean, sd


def admission(running, candidate, budget_mb, z):
    """Whether the candidate fits beside the running reservations, and the total it would make.

    Floors are reserved in full, expected excesses are summed, and the spreads are
    pooled: z * sqrt(sum of variances), so N uncertain compiles need about sqrt(N)
    times one safety margin for equal spreads. This assumes independent excesses.
    Correlated peaks can defeat the margin. Broker.fits also checks actual headroom."""
    rows = list(running) + [candidate]
    total = (sum(r[0] for r in rows) + sum(r[1] for r in rows)
             + z * math.sqrt(sum(r[2] ** 2 for r in rows)))
    return total <= budget_mb, total


# ----------------------------------------------------------------------- broker

def remove_request(path):
    """Remove a file from the queue and say whether it is gone.

    A client looks at the files it put there while it waits, and on Windows a file that is being
    looked at can refuse removal for a moment. The file is then found again at the next poll."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def build_result(build):
    """Return the compact record for a completed build, saved in result.json and state.json.

    Omit the source hashes and scheduling details needed only during the build.
    Keep a row for every module so report_build, canon.build_outcome and
    check.audit_formal can distinguish cached modules, compiler exits and jobs
    that never ran. broker_status uses the rows to count outcomes.
    """
    rows = {name: {key: row[key] for key in ("key", "job", "status", "exit_code", "reason", "measured") if key in row}
            for name, row in build["modules"].items()}
    return {**{key: value for key, value in build.items() if key != "sources"}, "modules": rows}


class Broker:
    def __init__(self, instance, log_path=None):
        self.paths = Paths(instance)
        self.paths.ensure()
        self.log_path = log_path  # None: stderr, which `serve` has redirected to broker.log
        self.identity = process_identity(os.getpid())
        self.settings = None
        self.config = None
        self.config_error = None
        self.direct = None  # {"argv", "env"} to run lean without lake in front of it, once lake's environment is known
        self.settings_stamp = None
        # start() reads the saved state under the lock; this is the state of an instance that has none yet.
        self.state = {"jobs": {}, "builds": {}, "version": None}
        self.calibration = Calibration(self.paths.calibration)
        self.hosts = {}
        self.trees = {}  # job ID -> (pid, when its processes were listed, their identities)
        self.library = self.library_key = None  # the Library of the current environment; False if it has none
        self.dirty = False  # the state has changed since it was written
        self.urgent = False  # a change that does not wait for STATE_SECONDS: a compile has ended
        self.written_at = float("-inf")  # when the state was last written, on the monotonic clock
        self.unwritten = {}  # ID -> the queue file of a request registered since the state was last written
        self.runner_stamp = None
        self.runner_state = None
        self.last_sessions_check = 0.0
        self.may_have_running_jobs = True  # unknown until start reads the previous broker's state

    # --- plumbing

    def log(self, **fields):
        line = json.dumps({"at": time.time(), **fields}, ensure_ascii=True)
        if self.log_path is None:
            print(line, file=sys.stderr, flush=True)
        else:
            with open(self.log_path, "a", encoding="utf-8") as stream:
                stream.write(line + "\n")

    def save(self, now=False):
        """Write the calibration table and the library's sizes if they changed, and the state when it is due.

        The state holds every job and build that has not ended and those that ended lately (prune),
        a build with a row for every module it reached. The whole of it is written each time, a build
        that has ended in the form of its result.json (build_result), and the broker measures and
        starts nothing meanwhile. So a change waits until STATE_SECONDS have
        passed since the last write, with these exceptions, which are written at once (`now`) or at
        the end of the poll (`urgent`):

        - the broker starts or exits (start, serve), so that what `version` and `status` read is its own;
        - a compile is about to start (launch): a Lean that ran with no record of its host could not
          be followed by the next broker, which would start the same job beside it;
        - a compile has ended (finish): the next broker would end it a second time, from the memory
          last written, and record that as the compile's peak, and a calibration would have to run again (adopt);
        - a client has asked for the state (tick, saved_state).

        Whatever else a death of the broker leaves unwritten, the next broker finds on disk: a
        registered request in the queue (ingest), a Lean's identity and exit in its job folder, a
        cancellation as a CANCEL file, the settings in settings.json."""
        self.calibration.save()
        if self.library:
            self.library.save()
        if self.dirty and (now or self.urgent or time.monotonic() - self.written_at >= STATE_SECONDS):
            # Cached builds and jobs cancelled in the queue can end without a call to finish.
            self.prune()
            # A build that has ended is written as its result.json holds it. Nothing reads the rest of its rows
            # once it is over, and in one running instance the builds that had ended, written whole, were
            # most of the file.
            builds = {build_id: build if build["status"] in ACTIVE else build_result(build)
                      for build_id, build in self.state["builds"].items()}
            write_json_compact(self.paths.state, {**self.state, "builds": builds})  # without indentation, for its size
            self.dirty = self.urgent = False
            self.written_at = time.monotonic()
        if not self.dirty:
            # The file holds every registration now, so their requests can leave the queue (ingest).
            for job_id, path in list(self.unwritten.items()):
                if remove_request(path):
                    del self.unwritten[job_id]

    def reload_settings(self):
        """Apply changes to settings.json, keeping the last valid settings and budget on error."""
        path = self.paths.instance / "settings.json"
        try:
            stamp = file_stamp(path)
        except OSError as exc:
            stamp = None
            error = str(exc)

        # Before the first read the recorded stamp is None, as is the stamp of a missing file.
        if stamp is not None and stamp == self.settings_stamp and self.config_error is None:
            return
        self.settings_stamp = stamp
        try:
            if stamp is None:
                raise ValueError(error)
            settings = load_settings(self.paths.instance)
            config = lean_config(settings["lean"], settings["max_sessions"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # Re-read on every poll while rejected: a file caught mid-write may not change its stamp
            # again. Logged once per distinct error; the last valid configuration stays in force.
            if str(exc) != self.config_error:
                self.config_error = str(exc)
                self.state["config_error"] = self.config_error
                self.dirty = True
                self.log(event="settings_rejected", error=self.config_error)
            return
        self.settings, self.config, self.config_error = settings, config, None
        environment = {key: settings['lean'][key] for key in ('command', 'cwd', 'env', 'cache_epoch')}
        environment_key = hashlib.sha256(json.dumps(environment, sort_keys=True).encode('utf-8')).hexdigest()[:16]
        # Lake is asked where one of these settings has changed or where it has given no answer yet, and not at every
        # edit: while it is asked, which can take minutes, the broker makes no poll, and a shared broker none for
        # any of its instances.
        ask = self.direct is None or environment_key != self.state['environment_key']
        self.state.update(environment_key=environment_key, config=config, config_error=None)
        self.dirty = True
        self.log(event="settings_applied", config=config)
        if ask:
            self.capture_environment()

    def capture_environment(self):
        """With `lake env lean …` configured, ask lake once for the environment it gives lean.

        Every later compile then runs lean directly in that environment, sparing the
        workspace load that lake repeats per compile (reference/lean-broker.md). If this fails, the
        configured command stays in force, so no compile depends on it working."""
        command = list(self.settings["lean"]["command"])
        self.direct = None
        split = command.index("env") if "env" in command[1:] else 0  # lake and its options before, lean after
        if not split or split == len(command) - 1:
            self.state["launcher"] = {"direct": False, "reason": "the command is not of the form lake [options] env lean"}
            return
        # Resolve inside Lake's environment and cwd. On Windows Popen's env PATH
        # does not control the executable search for a bare command name.
        probe = command[:split + 1] + [sys.executable, "-c",
            "import json, os, shutil, sys; p = shutil.which(sys.argv[1]); "
            "print(json.dumps({'env': dict(os.environ), 'executable': os.path.abspath(p) if p else None}))",
            command[split + 1]]
        given = self.lean_env()
        try:
            result = subprocess.run(probe, cwd=self.lean_cwd(None), env=given, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=300,
                                    **popen_options())
            if result.returncode:
                # All that lake wrote on its error stream: this reason, which `status` shows under `launcher`, is
                # the one place that keeps it.
                raise RuntimeError(f"exit code {result.returncode}: {result.stderr.strip()}")
            payload = json.loads(result.stdout)
            captured = payload['env']
            executable = payload['executable']
            if not executable:
                raise RuntimeError(f"cannot resolve executable in Lake environment: {command[split + 1]}")
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            self.state["launcher"] = {"direct": False, "reason": str(exc)}
            self.log(event="environment_failed", error=str(exc))
            return
        delta = {k: v for k, v in captured.items() if given.get(k) != v}
        argv = [executable, *command[split + 2:]]
        self.direct = {"argv": argv, "env": delta}
        self.state["launcher"] = {"direct": True, "argv": argv, "variables": sorted(delta),
                                  "captured_at": time.time()}
        self.log(event="environment_captured", variables=sorted(delta))

    def read_version(self):
        """The version string every calibration entry is tagged with; None if not obtained."""
        lean = self.settings["lean"]
        try:
            result = subprocess.run(lean["version_command"], cwd=self.lean_cwd(None), env=self.lean_env(),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                    errors="replace", timeout=300, **popen_options())
            if result.returncode:
                raise RuntimeError(f"exit code {result.returncode}: {result.stdout.strip()}")
            version = result.stdout.strip()
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            self.state.update(version=None, version_error=str(exc))
            self.log(event="version_failed", error=str(exc))
        else:
            self.state.update(version=version, version_error=None)
        self.dirty = True

    def lean_cwd(self, session):
        configured = self.settings["lean"]["cwd"]
        if configured:
            return configured
        if session and session != BROKER_SESSION and (self.paths.instance / "sessions" / session).is_dir():
            return str(self.paths.instance / "sessions" / session)
        return str(self.paths.sources)

    def lean_env(self):
        return {**os.environ, **self.settings["lean"]["env"]}

    def environment_identity(self):
        """The Lean version and environment_key in one string: the environment that calibration closures and module cache keys belong to."""
        return environment_of(self.state)

    def runner_sessions(self):
        path = self.paths.instance / "runner/state.json"
        try:
            stamp = file_stamp(path)
            if stamp != self.runner_stamp:
                self.runner_state = read_json(path)
                self.runner_stamp = stamp
        except (OSError, ValueError):
            return None
        return self.runner_state

    # --- queue

    def ingest(self):
        """Register the requests in the queue; each leaves the queue once a client can find it elsewhere.

        A client finds a job in the queue, in the state file or in its result (job_record). A request
        answered with a result leaves the queue at once. One that is registered leaves it when a
        state that holds it has been written (save), which can be STATE_SECONDS later. Until then the
        request is the durable record of the registration: if this broker dies first, the next one
        finds the request and registers it again."""
        for path in sorted(self.paths.queue.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name)):
            job_id = path.stem
            if job_id in self.unwritten:
                continue
            try:
                folder = self.paths.build(job_id) if BUILD_ID.fullmatch(job_id) else self.paths.job(job_id)
                # Registration or a final outcome can be durable while its queue
                # file remains after a crash. Acknowledge it without registering
                # again, replacing its outcome or redirecting the ID to itself.
                if job_id in self.state["jobs"] or job_id in self.state["builds"] \
                        or (folder / "result.json").exists():
                    remove_request(path)
                    continue
                request = read_json(path)
                # What every request carries (submit, build) is read under this guard, so that a request without
                # it is refused below by the name of the key: new_job reads the same keys outside the guard.
                expect, session, _ = (request[key] for key in ("expect_mb", "session", "submitted_at"))
                if (folder / "CANCEL").exists():
                    write_json(folder / "result.json", {"id": job_id, "status": "cancelled",
                               "session": session, "reason": "cancelled on request",
                               "finished_at": time.time()})
                    remove_request(path)
                    self.log(event="cancelled", job=job_id, reason="cancelled before registration")
                    continue
                if BUILD_ID.match(job_id):
                    self.ingest_build(job_id, request)
                    self.registered(job_id, path, folder)
                    continue
                source, source_hash = request["source"], request["source_sha256"]  # hashed by the client at submission
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                # Expansion can fail after some modules have joined the queue. None has launched yet.
                partial = self.state["builds"].pop(job_id, None)
                if partial is not None:
                    for module in partial["modules"].values():
                        self.state["jobs"].pop(module.get("job"), None)
                    self.dirty = True
                self.log(event="request_rejected", file=path.name, error=str(exc))
                folder = self.paths.build(job_id) if BUILD_ID.fullmatch(job_id) else \
                    self.paths.job(job_id) if JOB_ID.fullmatch(job_id) else None
                if folder is not None:
                    folder.mkdir(exist_ok=True)
                    write_json(folder / "result.json",
                               {"id": job_id, "status": "failed", "reason": f"request rejected: {exc}"})
                remove_request(path)
                continue
            job_dir = self.paths.job(job_id)
            job_dir.mkdir(exist_ok=True)
            # A module compile of a build runs with -R, -o and the build's lib on the search path;
            # a single-file submission of the same bytes is a different compile, not its duplicate.
            # Nor is a job whose cancellation has been requested: it ends cancelled, and a submission
            # made after that request asks for the compile anew.
            duplicate = next((jid for jid, j in self.state["jobs"].items()
                              if j["status"] in ACTIVE and j["session"] == session
                              and j["source"] == source and j["kind"] == "compile" and not j.get("build")
                              and j["source_sha256"] == source_hash
                              and j["environment_key"] == self.state["environment_key"]
                              and (j["status"] == "queued" or j.get("version") == self.state["version"])
                              and not (self.paths.job(jid) / "CANCEL").exists()), None)
            if duplicate:
                write_json(job_dir / "result.json", {"id": job_id, "status": "duplicate", "duplicate_of": duplicate})
                if (job_dir / "CANCEL").exists():
                    cancel(self.paths, duplicate)
                remove_request(path)
                continue
            try:
                header = read_header(Path(source).read_bytes())
            except (OSError, ValueError) as exc:
                header = {"imports": [], "module": False, "all": False}
                self.log(event="imports_unreadable", job=job_id, error=str(exc))
            imports = header["imports"]
            job = self.new_job(job_id, request, source, imports, imports, source_sha256=source_hash,
                               reads=reads_of(header))
            self.state["jobs"][job_id] = job
            if (job_dir / "CANCEL").exists():
                self.cancel(job, "cancelled on request")
            self.dirty = True
            self.registered(job_id, path, job_dir)
            self.log(event=job["status"], job=job_id, session=job["session"], expect_mb=expect, imports=len(imports))

    def registered(self, job_id, path, folder):
        """Let a registered request leave the queue: now if its result is written, else with the next write of the state."""
        if (folder / "result.json").exists():
            remove_request(path)
        else:
            self.unwritten[job_id] = path

    def ingest_build(self, build_id, request):
        """Register a build: its modules, discovered from the targets' import headers, in dependency order.

        No module is compiled or taken from the cache here by name alone. A module's cache key needs
        the compiled output of the local modules it reads, so advance_build gives each module its key
        once those are there, and then finds it in the cache or gives it a compile job; a build whose
        modules are all cached is complete at once. Any error here fails the whole build with its reason
        (an import cycle, a shadowing name, an unreadable file), since no module compile could
        make it right."""
        root, targets, session = request["root"], request["targets"], request["session"]
        folder = self.paths.build(build_id)
        folder.mkdir(exist_ok=True)
        lib = folder / "lib"
        build = {"id": build_id, "session": session, "root": root, "targets": [], "lib": str(lib),
                 "expect_mb": request["expect_mb"], "submitted_at": request["submitted_at"],
                 "status": "queued", "modules": {}, "finished_at": None, "reason": None,
                 "fresh_targets": request["fresh_targets"], "sources": {},
                 "environment_key": self.state["environment_key"], "version": self.state["version"]}
        try:
            resolved = Path(root).resolve()  # once for the build: module_name takes the root resolved
            build["targets"] = [module_name(resolved, t) for t in targets]
            modules = _direct_modules(resolved, build["targets"]).items()
            build["sources"] = {name: module["source_sha256"] for name, module in modules}
            # The same work is the same sources asked for in the same way: the keys that would say so
            # exist only as the build proceeds. A build whose cancellation has been requested ends
            # cancelled; a request after it is new work.
            duplicate = next((b for b in self.state["builds"].values() if b["status"] in ACTIVE
                              and b["session"] == session and b["root"] == root
                              and b["targets"] == build["targets"] and b["sources"] == build["sources"]
                              and b["fresh_targets"] == build["fresh_targets"]
                              and b["environment_key"] == build["environment_key"]
                              and b.get("version") == build["version"]
                              and not (self.paths.build(b["id"]) / "CANCEL").exists()), None)
            if duplicate:
                write_json(folder / "result.json", {"id": build_id, "status": "duplicate", "duplicate_of": duplicate["id"]})
                if (folder / "CANCEL").exists():
                    cancel(self.paths, duplicate["id"])
                return
            for name, module in modules:
                olean = lib.joinpath(*name.split(".")).with_suffix(".olean")
                # `queued` with no job: the module waits for its imports. `key`, and the identities
                # `public` and `full` of its output, are filled in as the build proceeds. `needs` is left out:
                # advance_build has it from `local`, and kept in every row of a large canon's build it would be
                # most of the state, which is written whole each time (save).
                build["modules"][name] = {"key": None, "source": module["source"], "source_sha256": module["source_sha256"],
                                          "job": None, "status": "queued", "exit_code": None, "olean": str(olean),
                                          **{k: module[k] for k in ("imports", "local", "reads")}}
        except (OSError, ValueError) as exc:
            build.update(status="failed", reason=str(exc), finished_at=time.time())
            self.log(event="build_failed", build=build_id, session=session, reason=str(exc))
        self.state["builds"][build_id] = build
        self.dirty = True
        if build["status"] == "queued":
            self.advance_build(build)
            if (folder / "CANCEL").exists():  # requested while the modules were being settled
                self.cancel_build(build)
            self.log(event="build_queued", build=build_id, session=session, modules=len(build["modules"]),
                     cached=sum(m["status"] == "cached" for m in build["modules"].values()))
            self.settle_build(build)
        else:
            write_json(folder / "result.json", build_result(build))

    def advance_build(self, build):
        """Give every module whose imports are settled its key, and then take it from the cache or give it a compile job.

        A module's key is made from the output of the local modules its compile reads
        (module_key), so it can be computed only when those have been compiled or taken from the
        cache. Then the cache is asked for that key: when it holds a complete entry the module is
        `cached`, with the identities of that entry and no job; otherwise, or when the module is a
        target of --fresh-targets, a job compiles it. A fresh target bypasses the cache lookup
        even if the cache already holds that key. Its dependencies can still be cache hits.

        The files of a cached module stay in the cache until a compile of this build reads them.
        A build's lib is read by the compiles of that build and by nothing else, and a compile
        reads the local modules in its `needs` and no others (discover_modules). So when a module
        is given its job, the cached modules among its `needs` are put into the lib
        (restore_module), and a build that compiles nothing puts nothing there. Putting every
        cached module there when a build was registered took about ten seconds for a build of a
        canon of 1,100 modules, on the machine where it was measured, and the broker measured no
        compile and started none meanwhile. `in_lib` in the row of a cached module says whether
        its files have been put there, so each is put there once in a build. It is kept in the
        row and not read off the lib: a file found there can be one that an earlier registration
        of the same request left, from another source (ingest). When the files cannot be put
        there, the module that was to read them is closed as failed with the reason; nothing is
        compiled in the place of the cached module.

        Modules are kept in dependency order: one pass settles everything that the modules settled
        before it allow, and a fully cached build reaches its end in one call. A module whose
        import ended without usable output is closed with the reason, as is every module still
        waiting when the build is cancelled."""
        if build["status"] not in ACTIVE:
            return
        modules = build["modules"]
        def usable(module):
            return module["status"] == "cached" or (module["status"] == "finished" and module["exit_code"] == 0)
        @functools.cache  # the modules of a canon share most of their imports
        def needs(name):
            return reached(modules[name]["local"], needs)
        stopped = build.get("cancel_requested") or (self.paths.build(build["id"]) / "CANCEL").exists()
        for name, entry in modules.items():
            if entry["status"] != "queued" or entry["job"]:
                continue
            self.dirty = True
            if stopped:
                entry.update(status="cancelled", reason="build cancelled on request")
                continue
            broken = next((d for d in entry["local"] if modules[d]["status"] not in ACTIVE and not usable(modules[d])), None)
            if broken:
                # A cancelled import cancels what waits for it; any other ending without output fails it.
                status = modules[broken]["status"]
                why = status if status != "finished" else f"ended with exit code {modules[broken]['exit_code']}"
                entry.update(status="cancelled" if status == "cancelled" else "failed", reason=f"dependency {broken} {why}")
                continue
            if not all(usable(modules[d]) for d in entry["local"]):
                continue  # an import is still queued or running
            if (build["environment_key"] != self.state["environment_key"]
                    or build.get("version") != self.state["version"]):
                # The imports were compiled in the environment the build was submitted in.
                entry.update(status="failed", reason="The Lean environment changed while this work was queued. Resubmit in the current environment.")
                continue
            key = module_key(self.environment_identity(), name, entry["source_sha256"],
                             [(d, modules[d][entry["reads"]]) for d in needs(name)])
            found = None if build["fresh_targets"] and name in build["targets"] else self.cached_module(key)
            if found:
                entry.update(key=key, status="cached", exit_code=0, in_lib=False, **found[1])
                continue
            # This module is compiled, and its compile reads the modules in its `needs`. The ones the build
            # compiled are in the lib already. The cached ones are put there now, unless an earlier job of this
            # build had them put there: a module is put there once, because that removes what stands at the place
            # first (link_or_copy), and a compile of the build that is running may have that file open.
            unplaced = None
            for needed in needs(name):
                row = modules[needed]
                if row["status"] == "cached" and not row["in_lib"]:
                    try:
                        self.restore_module(row["key"], Path(row["olean"]), row)
                    except OSError as exc:
                        self.log(event="restore_failed", build=build["id"], module=needed, error=str(exc))
                        unplaced = f"could not restore the cached files for {needed} to the build's lib folder: {exc}"
                        break
                    row["in_lib"] = True
            if unplaced:
                # Closed without a key, like every module that is closed without a job: where a row has a key
                # and no job, the key is read as the name of the cache entry that holds the module's output
                # (canon.build_outcome).
                entry.update(status="failed", reason=unplaced)
                continue
            job_id = "j" + uuid.uuid4().hex
            job = self.new_job(job_id, build, entry["source"], entry["imports"],
                               [i for i in entry["imports"] if i not in entry["local"]], reads=entry["reads"],
                               build=build["id"], module=name, root=build["root"], lib=build["lib"],
                               olean=entry["olean"], key=key, source_sha256=entry["source_sha256"])
            self.paths.job(job_id).mkdir(exist_ok=True)
            self.state["jobs"][job_id] = job
            entry.update(key=key, job=job_id)

    def cancel_build(self, build):
        """Take up a build's cancellation request: its compiles are cancelled and its waiting modules closed."""
        build["cancel_requested"] = True
        build["reason"] = "cancelled on request"
        for module in build["modules"].values():
            job = self.state["jobs"].get(module.get("job"))
            if job and job["status"] in ACTIVE and not job.get("cancel_requested"):
                self.cancel(job, "build cancelled on request", defer_build=True)
        self.advance_build(build)
        self.settle_build(build)

    def settle_build(self, build):
        """Close a build after its modules end, retaining an explicit build cancellation, and write its record
        into its result.json (build_result)."""
        if build["status"] not in ACTIVE:
            return
        modules = build["modules"]
        if (self.paths.build(build["id"]) / "CANCEL").exists():
            build["cancel_requested"] = True
            build["reason"] = "cancelled on request"
        if any(m["status"] in ACTIVE for m in modules.values()):
            return
        broken = next((n for n, m in modules.items() if m["status"] == "failed"), None) \
            or next((n for n, m in modules.items() if m["status"] == "cancelled"), None)
        if build.get("cancel_requested"):
            build["status"] = "cancelled"
        elif broken is None:
            build["status"] = "finished"
        else:
            build["status"] = modules[broken]["status"]
            build["reason"] = f"module {broken} {modules[broken]['status']}: {modules[broken].get('reason')}"
        build["finished_at"] = time.time()
        write_json(self.paths.build(build["id"]) / "result.json", build_result(build))
        self.dirty = True
        self.log(event="build_" + build["status"], build=build["id"], session=build["session"], reason=build["reason"])

    def new_job(self, job_id, request, source, imports, external, source_sha256, reads, **extra):
        """Queue one compile from a single-file request or a build.

        Only direct external imports enter the calibration key. The key also
        accounts for the environment, launch mode and how the file reads its
        imports (reads_of). The client hashes a single file at submission.
        For builds, the broker hashes each module at registration. launch()
        checks the source against that hash before starting Lean.

        A single file takes its place in the queue at submission. For a session
        build, each module joins once its imports are ready. Otherwise a large
        build could keep every later request waiting and tie up session slots.

        Publication and operator builds (OWNERS) keep their original submission
        time for every module. A publication waiting for one module can occupy
        a session slot and delay every publication behind it.
        """
        session = request["session"]
        joined = request["submitted_at"]
        if extra.get("build") and session not in OWNERS:
            joined = time.time()
        return {"id": job_id, "kind": "compile", "session": session, "source": source,
                "source_sha256": source_sha256,
                'environment_key': self.state['environment_key'],
                "cwd": self.lean_cwd(session), "expect_mb": request["expect_mb"], "imports": imports,
                "external": external, "reads": reads,
                "closure": closure_key(self.environment_identity(), external, self.direct is not None, reads),
                "threads": self.config["threads"], "submitted_at": joined,
                "status": "queued", "waiting_for": None, "passed": 0, "started_at": None, "finished_at": None,
                "host": None, "lean": None, "pid": None, "measured": None, "reserve": None,
                "exit_code": None, "launch_error": None, "reason": None, **extra}

    def library_roots(self):
        """The folders in which the configured Lean finds compiled modules: LEAN_PATH, then its own library."""
        command = self.settings["lean"]["command"]
        if self.direct is not None:
            executable, env = self.direct["argv"][0], {**self.lean_env(), **self.direct["env"]}
        elif "env" in command[1:]:
            return []  # lake's environment was not obtained, so the search path is not known
        else:
            executable, env = command[0], self.lean_env()
        found = shutil.which(executable, path=env.get("PATH")) or executable
        roots = [Path(part) for part in (env.get("LEAN_PATH") or "").split(os.pathsep) if part]
        roots.append(Path(found).resolve().parent.parent / "lib" / "lean")
        return [root for root in roots if root.is_dir()]

    def closure_mb(self, imports):
        """MiB of compiled library that a set of external imports loads, or None when that cannot be told."""
        key = (self.state.get("environment_key"), self.direct is not None)
        if self.library is None or self.library_key != key:
            roots = self.library_roots()
            self.library = Library(self.paths.root / f"library-{key[0]}.json", roots) if roots else False
            self.library_key = key
        if not self.library:
            return None
        try:
            return self.library.closure_mb(imports)
        except (OSError, ValueError) as exc:
            self.log(event="library_unreadable", error=str(exc))
            return None

    def estimate_baseline(self, job):
        """Give the job's set of external imports an estimated baseline when the measured sets support one.

        A baseline is the memory a compile takes to load its imports, and it follows the size on disk
        of what they load closely: over 112 sets measured in one instance, a line through the sets
        measured so far gave the baseline of the next one within about 2%. Measuring a set costs a
        compile of its own that loads the whole of it, and most sets are used once or twice. So once
        ESTIMATE_BASIS sets have been measured in this environment and launch mode and for the job's
        way of reading its imports (closure_key), a new set whose size lies between two of their
        sizes gets its baseline from the line through them and no compile of its own. A set smaller
        or larger than every measured one is measured, which widens the range, and so is a set whose
        modules cannot all be found. Estimated baselines are never fitted to.

        The 112 sets were measured with plain files. A `public` compile loads the public files alone,
        while the size counts the private ones with them (Library.read); how closely the baselines of
        that way follow the size has not been measured."""
        size = self.closure_mb(job["external"])
        if size is None:
            return False
        direct, reads = self.direct is not None, job["reads"]
        basis = []
        for entry in self.calibration.data["entries"].values():
            if (entry.get("baseline_mb") is None or entry.get("estimated") or entry.get("direct") != direct
                    or entry.get("reads") != reads
                    or entry.get("environment_key") != self.state["environment_key"]
                    or entry.get("version") != self.state["version"]):
                continue
            if entry["closure_mb"] is None:  # the size of the set could not be read when it was measured
                continue
            basis.append((entry["closure_mb"], entry["baseline_mb"]))
        sizes, baselines = [x for x, _ in basis], [y for _, y in basis]
        if len(basis) < ESTIMATE_BASIS or not min(sizes) <= size <= max(sizes):
            return False
        mean_size, mean_baseline = statistics.fmean(sizes), statistics.fmean(baselines)
        spread = sum((x - mean_size) ** 2 for x in sizes)
        slope = sum((x - mean_size) * (y - mean_baseline) for x, y in basis) / spread if spread else 0.0
        estimate = min(max(mean_baseline + slope * (size - mean_size), min(baselines)), max(baselines))
        identity = {"imports": job["external"], "version": self.state["version"],
                    "environment_key": self.state["environment_key"], "direct": direct, "reads": reads}
        self.calibration.record_estimate(job["closure"], identity, estimate, size, len(basis))
        self.log(event="baseline_estimated", closure=job["closure"], imports=job["external"], closure_mb=size,
                 baseline_mb=round(estimate, 1), measured_sets=len(basis))
        return True

    def calibration_job(self, closure, imports, reads="full"):
        """An imports-only compile whose peak is the closure's baseline; real jobs wait for it.

        Its file is of the kind whose compiles the closure stands for (closure_key): a `module` file
        for `public`, so that Lean loads of the imports what it loads for those compiles, and a plain
        file for `full`."""
        job_id = "c" + uuid.uuid4().hex
        source = self.paths.sources / (closure + ".lean")
        lines = "".join(f"import {name}\n" for name in imports) or "-- no imports\n"
        source.write_text(("module\n" if reads == "public" else "") + lines, encoding="utf-8")
        job = {"id": job_id, "kind": "calibration", "session": BROKER_SESSION, "source": str(source),
               "environment_key": self.state['environment_key'], "direct": self.direct is not None, "reads": reads,
               "cwd": self.lean_cwd(None), "expect_mb": self.config["calibration_expect_mb"], "imports": imports,
               "closure": closure, "threads": 1, "submitted_at": time.time(), "status": "queued",
               "waiting_for": None, "passed": 0, "started_at": None, "finished_at": None, "host": None,
               "lean": None, "pid": None, "measured": None, "reserve": None, "exit_code": None,
               "launch_error": None, "reason": None}
        self.paths.job(job_id).mkdir(exist_ok=True)
        self.state["jobs"][job_id] = job
        self.dirty = True
        self.log(event="calibration_queued", job=job_id, closure=closure, imports=imports)
        return job

    # --- sampling and collection

    def sample(self, job):
        """Sample the job's process tree each poll. Short peaks can fall between samples.

        Which processes belong to the tree is found by listing every process of the machine, and that
        costs far more than reading the memory of a few known ones. So the tree is listed again only
        every TREE_SECONDS, and at each poll in between the memory of the processes last listed is
        read. Each is kept with its identity (process_identity) and read only while that identity
        holds: one that has ended since counts as nothing, and so does a process to which the system
        has given its PID since. One started since is counted from the next listing."""
        measured = job["measured"]
        tree = self.trees.get(job["id"])
        if job["kind"] == "calibration":
            # The peak can pass before the first poll too. Once the host reports a PID,
            # started_at comes from its process receipt and uses the wall clock.
            if tree is not None:
                unread = time.monotonic() - tree[1]
            elif job.get("pid") and job.get("started_at") is not None:
                unread = time.time() - job["started_at"]
            else:
                unread = 0
            if unread >= UNREAD_SECONDS:
                job["unmeasured"] = True
        if not job.get("pid") or not alive(job.get("lean")):
            return
        if tree is None or tree[0] != job["pid"] or time.monotonic() - tree[1] >= TREE_SECONDS:
            listed = []
            for pid in process_tree(job["pid"]):
                try:
                    identity = process_identity(pid)
                except OSError:  # refused: a process of another account has the PID by now (runtime_support.alive)
                    continue
                if identity:
                    listed.append(identity)
            tree = self.trees[job["id"]] = (job["pid"], time.monotonic(), listed)
        current = round(private_memory_mb([member["pid"] for member in tree[2] if alive(member)]), 1)
        if current != measured["current_mb"]:
            measured["current_mb"] = current
            measured["peak_mb"] = max(measured["peak_mb"], current)
            self.dirty = True

    def collect(self):
        # A host can end just after the poll that finished its job. Every ended host is reaped here,
        # whatever became of its job, so that no Popen keeps a finished job's host process (a zombie
        # on POSIX, an open handle on Windows) for the rest of the broker's life.
        for job_id, host in list(self.hosts.items()):
            if host.poll() is not None:
                del self.hosts[job_id]
        for build in list(self.state["builds"].values()):
            if build["status"] in ACTIVE and (self.paths.build(build["id"]) / "CANCEL").exists():
                self.cancel_build(build)
        for job_id, job in list(self.state["jobs"].items()):
            if job["status"] in ACTIVE and not job.get("cancel_requested") \
                    and (self.paths.job(job_id) / "CANCEL").exists():
                self.cancel(job, "cancelled on request")
            if job["status"] != "running":
                continue
            job_dir = self.paths.job(job_id)
            receipt = job_dir / "process.json"
            if job.get("lean") is None and receipt.exists():
                try:
                    data = read_json(receipt)
                except (OSError, ValueError):
                    continue  # the host is still writing it (Windows refuses a read mid-replace); next poll
                job.update(lean=data["process"], pid=data["pid"], started_at=data["started_at"])
                self.dirty = True
            if job.get("cancel_requested") and not job.get("terminated") and job.get("pid") and alive(job.get("lean")):
                job["terminated"] = True
                self.dirty = True
                errors = terminate_tree(job["pid"])
                if errors:
                    self.log(event="terminate_errors", job=job_id, errors=errors)
            self.sample(job)
            if (job_dir / "exit.json").exists():
                self.finish(job, read_json(job_dir / "exit.json"))
            elif not alive(job.get("host")) and not alive(job.get("lean")):
                # The host writes exit.json just before it ends, so the exit may have appeared since the
                # check above; only a host that ended without one fails the job.
                if (job_dir / "exit.json").exists():
                    self.finish(job, read_json(job_dir / "exit.json"))
                else:
                    self.finish(job, {"exit_code": None, "launch_error": "the job host ended without recording an exit"})

    def finish(self, job, exit_info):
        self.trees.pop(job["id"], None)
        now = exit_info.get("finished_at") or time.time()
        job["finished_at"] = now
        job["exit_code"] = exit_info.get("exit_code")
        job["launch_error"] = exit_info.get("launch_error")
        measured = job["measured"] = job["measured"] or {"peak_mb": 0.0, "current_mb": 0.0, "seconds": None}
        measured["seconds"] = round(now - (job["started_at"] or now), 1)
        baseline = self.calibration.baseline(job["closure"])
        if job["kind"] == "calibration":
            # What the closure key hashes, in readable form: a session matching its imports against the
            # table compares `environment_key` and `direct` with what `status` reports as environment_key
            # and launcher.direct, and `reads` with the kind of its own file, since the key itself is a
            # hash it cannot recompute.
            identity = {"imports": job["imports"], "version": self.state["version"],
                        "environment_key": job["environment_key"], "direct": job["direct"],
                        "reads": job["reads"]}
            if (job["exit_code"] == 0 and not job.get("cancel_requested")
                    and not job.get("unmeasured") and measured["peak_mb"] > 0):
                self.calibration.record_baseline(job["closure"], identity, measured["peak_mb"], measured["seconds"],
                                                 self.closure_mb(job["imports"]))
            elif job["exit_code"] is not None and 0 < job["exit_code"] < 2 ** 31 and not job.get("cancel_requested"):
                # Lean ran and rejected the imports: a verdict on the closure, kept until the Lean changes.
                self.calibration.record_failure(job["closure"], identity, job["exit_code"],
                                                "Calibration failed. Check stdout.log and stderr.log in "
                                                f"runner/lean/jobs/{job['id']}/")
            else:
                # A launch error, a cancellation or a crash records nothing, so the next compile calibrates
                # again. A crash is a negative code (a POSIX signal) or a Windows code of 2**31 and above
                # (0xC0000005 and the like): an execution failure, not Lean's verdict on the imports.
                # A success that went unmeasured for a time (adopt, sample) records nothing either: its peak is a stale one.
                # Nor does a success whose memory this broker never read, as one that began and ended
                # between two polls: its peak of 0.0 is no measurement, and as a baseline it would leave
                # every later compile of the imports without a certain part and be fitted to (estimate_baseline).
                self.release_waiting(job)
            measured["baseline_mb"] = measured["peak_mb"]
        elif baseline is not None:
            measured["baseline_mb"] = baseline
            if measured["peak_mb"] > 0:  # a peak of 0.0 means that the memory was never read: there is no excess
                measured["excess_mb"] = round(max(0.0, measured["peak_mb"] - baseline), 1)
                if job["exit_code"] is not None and not job.get("cancel_requested"):
                    self.calibration.record_job(job["closure"], measured["excess_mb"], measured["seconds"])
        if job["kind"] == "compile" and job["exit_code"] is not None and measured["peak_mb"] > 0:
            # Reported so that the session sees how the estimate its request carried did; the broker does not act on it.
            measured["estimate_ratio"] = round(measured["peak_mb"] / job["expect_mb"], 2)
        if job.get("cancel_requested"):
            job["status"] = "cancelled"
        elif job["exit_code"] is None:
            job["status"] = "failed"
            job["reason"] = job["launch_error"] or "no exit code was recorded"
        else:
            job["status"] = "finished"
        if job.get("build"):
            self.finish_module(job)
        write_json(self.paths.job(job["id"]) / "result.json", job)
        self.dirty = self.urgent = True  # written at the end of this poll; see save
        self.log(event=job["status"], job=job["id"], session=job["session"], exit_code=job["exit_code"],
                 measured=measured)

    def release_waiting(self, calibration):
        """Let the compiles that waited for a calibration that recorded nothing go ahead on their own estimates,
        rather than wait for another calibration that might end the same way."""
        for waiting in self.state["jobs"].values():
            if waiting["status"] == "queued" and waiting.get("waiting_for") == calibration["id"]:
                waiting["uncalibrated"] = calibration["id"]

    def finish_module(self, job, *, defer_build=False):
        """Record the module's outcome and cache successful output.

        Normally advance the build immediately. When cancelling several jobs,
        cancel_build and cancel_orphans advance each affected build once.
        """
        identities = {}
        if job["status"] == "finished" and job["exit_code"] == 0:
            files = emitted_files(job["olean"])
            try:
                if ".olean" not in [suffix for suffix, _ in files]:
                    raise OSError("Lean exited with code 0 but wrote no .olean")
                identities = output_identities(files)
            except OSError as exc:
                job.update(status="failed", reason=str(exc))
            else:
                # launch() compared the source with the hash its key was made from, and Lean opened the file after
                # that. The output is kept under the key only if the file still holds those bytes: kept after an
                # edit made in between, it would be given to every later build of the earlier bytes.
                try:
                    unchanged = hashlib.sha256(Path(job["source"]).read_bytes()).hexdigest() == job.get("source_sha256")
                except OSError:
                    unchanged = False
                if unchanged:
                    self.cache_module(job["key"], files, identities, self.paths.job(job["id"]))
                else:
                    self.log(event="cache_skipped", key=job["key"], error="the source changed while the module compiled")
        build = self.state["builds"].get(job["build"])
        if build is None:
            return
        build["modules"][job["module"]].update(status=job["status"], exit_code=job["exit_code"],
                                               reason=job.get("reason"), measured=job.get("measured"), **identities)
        if not defer_build:
            self.advance_build(build)
            self.settle_build(build)

    def cached_module(self, key):
        """A complete cache entry's emitted suffixes and output identities, or None (cached_entry)."""
        return cached_entry(self.paths.cache, key)

    def restore_module(self, key, olean, expected):
        """Put a cached module's emitted files into a build's lib, where a compile of that build reads them.

        Each file is placed as a hard link to the cache's file where one can be made (link_or_copy),
        so a restored module takes no room in the lib beyond what the cache already holds. Sharing
        the file is safe because neither name is written through afterwards: cache_module puts a
        cache file in place by a rename and leaves a complete entry as it is, and launch() clears the
        place of a compile's output before Lean writes there.

        Raises OSError when a file can be neither linked nor copied, and when the cache no longer
        holds the complete entry that the build found there. The files placed before the failure are
        left where they are. No compile reads the module from there until a later call has placed
        every file (advance_build), and that call removes what stands at each place first."""
        entry = self.cached_module(key)
        if entry is None:
            raise FileNotFoundError(f"the cache holds no complete entry under the key {key}")
        if any(expected[kind] != identity for kind, identity in entry[1].items()):
            raise OSError(f"cached output changed after the build selected the entry {key}")
        olean.parent.mkdir(parents=True, exist_ok=True)
        for suffix in entry[0]:
            link_or_copy(self.paths.cache / (key + suffix), olean.with_name(olean.stem + suffix))

    def cache_module(self, key, files, identities, job_dir):
        """Preserve a module's emitted files and logs under its key; publish the manifest, with the identities, last.

        A complete entry is left as it is: a target compiled again under --fresh-targets has the
        key of the entry that exists, and the identities in a manifest must describe the files
        stored with it."""
        if self.cached_module(key) is not None:
            return
        # Restoring one missing file could make the old manifest appear complete during this write.
        manifest = self.paths.cache / (key + ".artifacts.json")
        try:
            manifest.unlink(missing_ok=True)
        except OSError as exc:
            self.log(event="cache_skipped", key=key, file=manifest.name, error=str(exc))
            return
        for suffix, source in files + [(".stdout.log", job_dir / "stdout.log"),
                                       (".stderr.log", job_dir / "stderr.log")]:
            target = self.paths.cache / (key + suffix)
            if not source.is_file():
                self.log(event="cache_skipped", key=key, file=target.name, error="missing compiler output")
                return
            temporary = self.paths.cache / f".{key}{suffix}.{uuid.uuid4().hex}"
            try:
                shutil.copyfile(source, temporary)
                # On the disk before the manifest names it: the manifest is written through to the disk, and after a
                # loss of power it must not stand beside a file whose content never arrived there.
                with temporary.open("rb+") as stream:
                    os.fsync(stream.fileno())
                os.replace(temporary, target)
            except OSError as exc:
                temporary.unlink(missing_ok=True)
                self.log(event="cache_skipped", key=key, file=target.name, error=str(exc))
                return
        try:
            write_json(self.paths.cache / (key + ".artifacts.json"),
                       {"artifacts": [suffix for suffix, _ in files], **identities})
        except OSError as exc:
            self.log(event="cache_skipped", key=key, error=str(exc))

    def prune(self):
        """Keep the KEEP_FINISHED most recently finished jobs in the state and a finished build for KEEP_BUILD_SECONDS;
        result.json files stay.

        A build keeps what its waiting modules need of the finished ones in its own record, so a
        job can go once it has finished. A finished build is read from its result.json; in the
        state it serves `status` alone, which lists it for KEEP_BUILD_SECONDS. Its record holds a
        row for every module it reached, so it goes when that time has passed and does not weigh
        on every later write of the state. A pruned build loses its lib folder, which no compile
        reads once the build is over."""
        jobs = self.state["jobs"]
        if len(jobs) > KEEP_FINISHED:
            finished = sorted((j for j in jobs.values() if j["status"] in FINISHED),
                              key=lambda j: j["finished_at"] or 0)
            for job in finished[:-KEEP_FINISHED]:
                del jobs[job["id"]]
        listed_since = time.time() - KEEP_BUILD_SECONDS
        for build in [b for b in self.state["builds"].values()
                      if b["status"] in FINISHED and (b["finished_at"] or 0) <= listed_since]:
            del self.state["builds"][build["id"]]
            shutil.rmtree(self.paths.build(build["id"]) / "lib", ignore_errors=True)

    def requeue(self, job):
        """Put a job whose host has ended back in the queue as it was before it started."""
        job_dir = self.paths.job(job["id"])
        for name in ("GO", "exit.json", "process.json", "launch.json"):
            (job_dir / name).unlink(missing_ok=True)
        job.update(status="queued", host=None, lean=None, pid=None, started_at=None, measured=None)
        if job.get("build") in self.state["builds"]:
            # launch() marked the module running in its build; the build reports it queued again.
            self.state["builds"][job["build"]]["modules"][job["module"]]["status"] = "queued"
        self.dirty = True

    def cancel(self, job, reason, *, defer_build=False):
        job["cancel_requested"] = True
        job["reason"] = reason
        self.dirty = True
        if job["status"] == "queued":
            job["finished_at"] = time.time()
            job["status"] = "cancelled"
            job["measured"] = job["measured"] or {"peak_mb": 0.0, "current_mb": 0.0, "seconds": 0.0}
            if job.get("build"):
                self.finish_module(job, defer_build=defer_build)
            if job["kind"] == "calibration":
                self.release_waiting(job)
            write_json(self.paths.job(job["id"]) / "result.json", job)
            self.log(event="cancelled", job=job["id"], reason=reason)
            return
        # collect() terminates the process tree once the Lean identity is known.
        (self.paths.job(job["id"]) / "CANCEL").touch()
        self.log(event="cancelling", job=job["id"], reason=reason)

    def cancel_orphans(self):
        """A job whose session has ended has no reader; its compile only costs memory.

        A session has ended by the rule that coordination.session_live also applies to leases.
        A job naming a session the runner has not recorded is kept."""
        now = time.monotonic()
        if now - self.last_sessions_check < 1.0:
            return
        self.last_sessions_check = now
        state = self.runner_sessions()
        if not state:
            return
        sessions = state.get("sessions", {})
        builds = set()
        for job in self.state["jobs"].values():
            if job["status"] not in ACTIVE or job["session"] == BROKER_SESSION or job.get("cancel_requested"):
                continue
            session = sessions.get(job["session"])
            if session is None or session_live(state, job["session"]):
                continue
            if job["status"] == "queued" and job.get("build"):
                builds.add(job["build"])
            if session["status"] in ("starting", "running"):
                reason = f"session {job['session']} is no longer alive"
            else:
                reason = f"session {job['session']} ended ({session['status']})"
            self.cancel(job, reason, defer_build=True)
        for build_id in builds:
            build = self.state["builds"][build_id]
            self.advance_build(build)
            self.settle_build(build)

    # --- scheduling

    def reserve(self, job):
        baseline = self.calibration.baseline(job["closure"]) if job["kind"] == "compile" else None
        expect = max(job["expect_mb"], baseline or 0)
        cv = (self.calibration.spread(job["closure"]) if baseline is not None else None) \
            or self.config["default_spread"]
        current = (job["measured"] or {}).get("current_mb", 0.0) if job["status"] == "running" else None
        certain, mean, sd = reservation(expect, baseline, cv, current)
        job["reserve"] = {"expected_mb": round(expect, 1), "certain_mb": round(certain, 1),
                          "mean_mb": round(mean, 1), "sd_mb": round(sd, 1)}
        return certain, mean, sd

    def fits(self, job, running, free_mb):
        """The memory rule, the thread budget and the machine gate, all at once.

        `running` are the running jobs, each as (the job, what its own broker reserves for it); in a
        shared broker those of the other instances are among them.

        With no running compiles, neither budget blocks a start. The headroom check
        still applies, so even a job alone in the queue can wait indefinitely.

        `free_mb` shows what each running compile has taken so far. One started a tick ago is
        still loading its imports, so the gate counts the rest of every running compile's certain
        part as taken already; otherwise compiles started a tick apart would each be admitted
        against the same free memory. Growth beyond the floor, including the cost of imports
        reached through local modules, affects this check only as free memory falls."""
        config = self.config
        certain, mean, sd = self.reserve(job)
        ok, total = admission([row for _, row in running], (certain, mean, sd), config["memory_budget_mb"],
                              config["confidence"])
        job["reserve"]["total_mb"] = round(total, 1)
        if running and not ok:
            return False
        if running and sum(r["threads"] for r, _ in running) + job["threads"] > config["cpu_threads_budget"]:
            return False
        owed = sum(row[0] - (r["measured"] or {}).get("current_mb", 0.0) for r, row in running)
        return free_mb - owed - certain >= config["min_free_memory_mb"]

    def waiting(self):
        """Bring the queued jobs up to date with the settings and the calibration table, and return those that can
        start once there is room for them (next_start)."""
        jobs = self.state["jobs"]
        queued = sorted((j for j in jobs.values() if j["status"] == "queued"), key=queue_place)
        stale = [j for j in queued if j['environment_key'] != self.state['environment_key']
                 or (j.get("build") and self.state["builds"][j["build"]].get("version") != self.state["version"])]
        for job in stale:
            self.finish(job, {'exit_code': None, 'launch_error': 'The Lean environment changed while this work was queued. Resubmit in the current environment.'})
        queued = [j for j in queued if j['status'] == 'queued']
        direct = self.direct is not None
        for job in queued:
            # A queued compile starts with the lean.threads in force, as it does with the priority;
            # a running one keeps the threads it started with (reference/lean-broker.md, Settings).
            if job["kind"] == "compile" and job["threads"] != self.config["threads"]:
                job["threads"] = self.config["threads"]
                self.dirty = True
            # A queued job is keyed by the launch mode in force as well. A restart asks lake again
            # (reload_settings), and so does a settings change after lake gave no answer; either can switch between
            # lake and direct launch without changing environment_key; a baseline or an excess measured in one mode
            # must not be recorded under the other mode's key. A queued calibration follows the compiles waiting
            # for it.
            imports = job["external"] if job["kind"] == "compile" else job["imports"]
            closure = closure_key(self.environment_identity(), imports, direct, job["reads"])
            if job["closure"] != closure:
                job["closure"] = closure
                if job["kind"] == "calibration":
                    job["direct"] = direct
                self.dirty = True
        pending_calibration = {j["closure"]: j["id"] for j in jobs.values()
                               if j["kind"] == "calibration" and j["status"] in ACTIVE}
        created = []
        for job in queued:
            if job["kind"] != "compile" or self.calibration.known(job["closure"]) or job.get("uncalibrated"):
                job["waiting_for"] = None
                continue
            if job["closure"] not in pending_calibration:
                if self.estimate_baseline(job):
                    job["waiting_for"] = None
                    continue
                # Only the external imports written in the file are calibrated: a local module's .olean exists in no
                # calibration. What loading the local modules costs is measured as excess, and that takes in the
                # library that they import in turn.
                calibration = self.calibration_job(job["closure"], job["external"], job["reads"])
                pending_calibration[job["closure"]] = calibration["id"]
                created.append(calibration)
            job["waiting_for"] = pending_calibration[job["closure"]]
        # Calibrations created here join the queue in creation order, behind those already waiting,
        # as they will on the next tick.
        ready = [j for j in queued + created if not j.get("waiting_for")]
        if ready:
            # The look at these jobs that follows (next_start) sets what `status` shows of each: what it reserves and
            # how often it was passed. In a shared broker the compiles of the other instances change both.
            self.dirty = True
        return ready

    def running(self):
        return [j for j in self.state["jobs"].values() if j["status"] == "running"]

    def launch(self, job):
        job_dir = self.paths.job(job["id"])
        if (job_dir / "CANCEL").exists() or (job.get("build") and
                (self.paths.build(job["build"]) / "CANCEL").exists()):
            self.cancel(job, "cancelled on request")
            return
        lean = self.settings["lean"]
        if self.direct:  # lean itself, in the environment lake gave once; see capture_environment
            command, env = self.direct["argv"], {**lean["env"], **self.direct["env"]}
        else:
            command, env = lean["command"], dict(lean["env"])
        argv = list(command) + [f"--threads={job['threads']}"]
        if job.get("olean"):
            # A module of a build: named from its root, written as .olean into the build's lib, which
            # goes on the search path. The modules it reads are found there: the ones the build compiled
            # before it, and the cached ones, which advance_build had put there when it created this job.
            argv += ["-R", job["root"], "-o", job["olean"]]
            env["LEAN_PATH"] = os.pathsep.join(
                p for p in (job["lib"], env.get("LEAN_PATH") or os.environ.get("LEAN_PATH")) if p)
        job["measured"] = {"peak_mb": 0.0, "current_mb": 0.0, "seconds": None}
        job["version"] = self.state["version"]
        job["status"] = "running"
        job["started_at"] = time.time()
        if job.get("build") in self.state["builds"]:
            build = self.state["builds"][job["build"]]
            build["modules"][job["module"]]["status"] = build["status"] = "running"
        self.dirty = True
        try:
            if not Path(job["source"]).is_file():
                raise OSError(f"source does not exist: {job['source']}")
            data = Path(job["source"]).read_bytes()
            if job.get('source_sha256') and hashlib.sha256(data).hexdigest() != job['source_sha256']:
                raise OSError('The source changed after submission. Submit the current file again.')
            if job.get("olean"):
                Path(job["olean"]).parent.mkdir(parents=True, exist_ok=True)
                # Lean writes its output into the file that stands at the path. A file left there can be a
                # link to the cache's file (restore_module): a request registered a second time after a
                # broker's death (ingest) keeps the lib of its first registration, in which this module can
                # have been a cached one. Output written into such a file would change the cache's entry for
                # every later build. So the place is cleared before Lean starts.
                for _, leftover in emitted_files(job["olean"]):
                    leftover.unlink()
            argv.append(job["source"])
            attempt = uuid.uuid4().hex
            write_json(job_dir / "launch.json", {"argv": argv, "cwd": job["cwd"], "env": env,
                                                 "priority": self.config["priority"], "broker": self.identity,
                                                 "attempt": attempt})
            with (job_dir / "host.log").open("ab") as log:
                host = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "_job", str(job_dir), attempt],
                                        cwd=job_dir, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                        **popen_options(detached=True))
            self.hosts[job["id"]] = host
            job["host"] = process_identity(host.pid)
            self.save(now=True)
            # No Lean may start until its host's identity is durable, as for the session host.
            (job_dir / "GO").write_bytes(b"go\n")
        except OSError as exc:
            (job_dir / "CANCEL").touch()  # a host started before the failure must not wait for GO
            self.finish(job, {"exit_code": None, "launch_error": str(exc)})
            return
        self.log(event="started", job=job["id"], session=job["session"], reserve=job["reserve"],
                 threads=job["threads"], passed=job["passed"])

    # --- lifecycle

    def should_exit(self):
        return bool((self.runner_sessions() or {}).get("finished")) and self.at_rest()

    def at_rest(self):
        """Whether no compile of the instance is queued or running and none of its sessions is active."""
        sessions = (self.runner_sessions() or {}).get("sessions", {}).values()
        return not (any(j["status"] in ACTIVE for j in self.state["jobs"].values())
                    or any(s["status"] in ACTIVE_STATUSES for s in sessions))

    def adopt(self):
        """Jobs left by a previous broker.

        A running job is followed by identity and its exit read from the job host,
        never relaunched. A job whose host never received GO has not started Lean:
        ABORT_HOST stops that host. Only a client's CANCEL cancels the queued work."""
        # A module's outcome can queue new jobs while we adopt the previous broker's jobs.
        for job_id, job in list(self.state["jobs"].items()):
            if job["status"] != "running":
                continue
            job_dir = self.paths.job(job_id)
            if not (job_dir / "GO").exists():
                (job_dir / "ABORT_HOST").touch()
                deadline = time.monotonic() + 2.0
                while alive(job.get("host")) and time.monotonic() < deadline:
                    time.sleep(0.05)
                if alive(job.get("host")):
                    self.finish(job, {"exit_code": None, "launch_error": "the job host did not exit after startup was cancelled"})
                    continue
                self.requeue(job)
                (job_dir / "ABORT_HOST").unlink(missing_ok=True)
                if (job_dir / "CANCEL").exists():
                    self.cancel(job, "cancelled on request")
                    continue
                self.log(event="requeued", job=job_id, reason="Lean had not started")
                continue
            if job["kind"] == "calibration":
                # No broker measured it from the last write of the state to this moment, and it can end
                # before this broker reads its memory. The peak last written is then not the baseline of
                # its imports, so finish() records nothing for it and the imports are measured again.
                job["unmeasured"] = True
            self.log(event="adopted", job=job_id, host=job.get("host"), lean=job.get("lean"))

    def tick(self):
        asked = self.take_up()
        if self.settings["lean"]["shared_broker"] is None or not (self.paths.instance / "instance.json").is_file():
            for _, job in next_start({self: self.waiting()}, self.log):
                self.launch(job)
        self.settle(asked)

    def take_up(self):
        """The first part of a poll: what has happened since the last one. Returns the requests for the state."""
        # Looked for before the work of this poll: the state written at its end then holds whatever
        # had reached the broker's folders before the client asked.
        asked = list(self.paths.queue.glob("*" + STATE_REQUEST))
        self.reload_settings()
        self.collect()
        self.ingest()
        self.cancel_orphans()
        return asked

    def settle(self, asked):
        """The last part of a poll: the state is written where that is due, and the requests for it are answered."""
        self.save(now=bool(asked))
        for path in asked:  # the answer: the client reads the state once its request is gone
            remove_request(path)

    def start(self):
        """Everything a broker does before serving: settings, version, the jobs a predecessor left."""
        self.state = read_json(self.paths.state) if self.paths.state.exists() else self.state
        self.may_have_running_jobs = bool(self.running())
        # The version a predecessor recorded belongs to the installation it ran. `version` and `status`
        # read this file while this broker is still starting (restart-broker returns once it is alive),
        # so clear the old version before asking Lake. A client can still read the previous
        # broker's result between announce() and this first save.
        self.state.update(version=None, version_error=None)
        self.dirty = True
        self.save(now=True)
        self.reload_settings()
        if self.config is None:
            # This broker exits now; state.json keeps the rejection, which is where `status` reports it.
            self.save(now=True)
            raise ValueError("settings.json rejected: " + str(self.config_error))
        self.read_version()
        self.adopt()
        self.dirty = True
        self.save(now=True)

    def announce(self, **more):
        """Write the receipt by which clients know the instance's broker. It is alive from this moment: they may
        queue requests while it finishes starting. `status` shows the receipt under `broker`."""
        write_json(self.paths.process, {"process": self.identity, "started_at": time.time(), **more})

    def idle(self):
        """Whether nothing of the instance can ask for a compile: it is at rest, and no runner of it is alive."""
        if not self.at_rest():
            return False
        try:
            return not runner_alive(self.paths.instance)
        except (OSError, ValueError, KeyError):
            return True

    def serve(self):
        with InstanceLock(self.paths.lock, "Lean broker"):
            self.announce()
            self.start()
            print(json.dumps({"started": self.identity, "instance": str(self.paths.instance)}), flush=True)
            while True:
                self.tick()
                if self.should_exit():
                    reason = "instance complete and no session active"
                elif self.settings["lean"]["shared_broker"] is not None and (self.paths.instance / "instance.json").is_file():
                    reason = "settings.json names a shared broker"
                else:
                    time.sleep(POLL)
                    continue
                self.save(now=True)
                self.log(event="exit", reason=reason)
                return 0


def queue_place(job):
    """Where a job stands in the queue: calibrations first, then by `submitted_at` (Broker.new_job)."""
    return job["kind"] != "calibration", job["submitted_at"]


def next_start(waiting, log, recovering=()):
    """The first job that fits, of those in `waiting`, which holds for each broker what Broker.waiting gave: a list of
    one pair (its broker, the job), or of none.

    First fit in the order of the queue (queue_place), with aging: a job passed `max_passes` times closes the
    queue behind it. The broker of one instance gives its own jobs. A shared broker gives those of all its
    instances, whose brokers then hold the budgets and `max_passes` of the pool (SharedBroker.apply)."""
    queue = sorted(((broker, job) for broker, jobs in waiting.items() for job in jobs),
                   key=lambda pair: queue_place(pair[1]))
    if not queue:
        return []
    try:
        free_mb = available_memory() / MIB
    except OSError as exc:
        log(event="memory_unreadable", error=str(exc))
        return []
    # Reckoned once for all the jobs of the queue, which can hold every module of a large build.
    running = [(job, broker.reserve(job)) for broker in waiting for job in broker.running()]
    running.extend(recovering)
    for index, (broker, job) in enumerate(queue):
        if broker.fits(job, running, free_mb):
            for _, passed in queue[:index]:
                passed["passed"] += 1
            return [(broker, job)]
        if job["passed"] >= broker.config["max_passes"]:
            break  # nothing behind this job starts until it has
    return []


# -------------------------------------------------------------------- shared broker

class SharedPaths:
    """The folder of a shared broker."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.settings = self.folder / "settings.json"  # the operator's: the resource settings of the pool (POOL_KEYS)
        self.instances = self.folder / "instances"  # a file for each instance that asks to be served (connect)
        self.lock = self.folder / "lock"
        self.process = self.folder / "process.json"
        self.state = self.folder / "state.json"
        self.log = self.folder / "broker.log"
        self.stop = self.folder / "STOP"  # the operator's stop: no broker starts while it is there

    def entry(self, instance):
        return self.instances / (hashlib.sha256(str(instance).encode("utf-8")).hexdigest()[:16] + ".json")


def shared_folder(paths):
    """The folder of the shared broker that the instance's settings name, or None where they name none.

    It is None as well for a folder that `init` has not finished, whose library `init` compiles through a
    broker of the folder's own that it ends before it returns, and for the work folder of the finalize
    pipeline, which does the same: neither holds instance.json."""
    if not (paths.instance / "instance.json").is_file():
        return None
    try:
        named = read_json(paths.instance / "settings.json")["lean"]["shared_broker"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    # A file that cannot be read, or that names a folder of another kind, is rejected (settings.validate), and
    # the broker that the instance would have of its own reports that.
    return Path(named).resolve() if isinstance(named, str) and (Path(named) / "instances").is_dir() else None


def stopped_by_operator(paths):
    """Whether the instance is to be served by a shared broker that the operator has stopped."""
    folder = shared_folder(paths)
    return folder is not None and SharedPaths(folder).stop.exists()


def start_log(paths):
    """The log that says why the instance has no broker: the shared broker's, where its settings name one."""
    folder = shared_folder(paths)
    return paths.log if folder is None else SharedPaths(folder).log


def pool_settings(shared):
    """The resource settings of a shared broker, checked, with the defaults of those its file leaves out."""
    given = read_json(shared.settings)
    if not isinstance(given, dict):
        raise ValueError("Use a JSON object for the shared broker settings.")
    unknown = [key for key in given if key not in POOL_KEYS]
    if unknown:
        raise ValueError("Unknown shared broker settings: " + ", ".join(unknown))
    values = {**{key: LEAN_DEFAULTS[key] for key in POOL_KEYS}, **given}
    check_resources(values)
    return values


class SharedBroker:
    """One process that is the Lean broker of several instances.

    Each instance keeps in its folder runner/lean/ everything that a broker of its own would keep there, and this
    process is its broker there, with a Broker object under the instance's lock and with a receipt that names
    this process. So the clients of an instance do as they do with a broker of its own. What the instances share
    is the decision which compile starts next (next_start), under the resource settings of this broker."""

    def __init__(self, folder):
        self.paths = SharedPaths(folder)
        self.identity = process_identity(os.getpid())
        self.settings = self.config = self.config_error = self.stamp = None
        self.served = {}  # instance folder -> {"broker", "lock", "starting": its thread, "error", "idle_since"}
        self.retry = {}  # instance folder -> when to take it up again, after it could not be served
        self.recovering = {}  # instance -> running jobs and reservations during the retry delay

    def log(self, **fields):
        print(json.dumps({"at": time.time(), **fields}, ensure_ascii=True), flush=True)  # launch_shared: broker.log

    def reload_settings(self):
        """Apply settings.json when it changes; the last valid settings stay in force when it is rejected."""
        error = None
        try:
            stamp = file_stamp(self.paths.settings)
            if stamp == self.stamp and self.config_error is None:
                return
            self.stamp = stamp
            self.settings = pool_settings(self.paths)
        except (OSError, ValueError) as exc:
            error = str(exc)
        if error != self.config_error:
            self.config_error = error
            self.config = None  # so that the state file is written with the change (apply)
            if error:
                self.log(event="settings_rejected", error=error)

    def started(self):
        return [one["broker"] for one in self.served.values()
                if not one["starting"].is_alive() and one["error"] is None]

    def apply(self):
        """Put the settings of the pool into the configuration of every broker.

        A member's config can already include the pool's last total, so take
        the individual limits from the settings each broker accepted."""
        brokers = self.started()
        sessions = sum(broker.settings["max_sessions"] for broker in brokers)
        derived = lean_config({**LEAN_DEFAULTS, **self.settings}, sessions)
        pool = {key: derived[key] for key in (*POOL_KEYS, "derived")}
        for broker in brokers:
            if any(broker.config.get(key) != value for key, value in pool.items()):
                broker.config = broker.state["config"] = {**broker.config, **pool}
                broker.dirty = True
        if pool != self.config:
            self.config = pool
            write_json(self.paths.state, {"config": pool, "config_error": self.config_error})

    def take_up(self):
        """Begin to serve the instances that ask for it, and let go of those that no longer do."""
        asking, unreadable = {}, set()
        for path in self.paths.instances.glob("*.json"):
            try:
                asking[Path(read_json(path)["instance"])] = path
            except FileNotFoundError:
                continue  # The request was withdrawn after the listing.
            except (OSError, ValueError, KeyError, TypeError):
                unreadable.add(path)  # Retry next poll without dropping the member or its reservations.
        for instance, one in list(self.served.items()):
            if instance not in asking and self.paths.entry(instance) not in unreadable and not one["starting"].is_alive():
                self.let_go(instance, "asked to", withdraw=False)
        for instance, path in asking.items():
            if instance not in self.served and time.monotonic() >= self.retry.get(instance, 0.0):
                self.join(instance, path)

    def join(self, instance, path):
        paths = Paths(instance)
        if not (instance / "runner").is_dir():
            remove_request(path)
            return
        try:
            # A request can outlive the installation that wrote it. Leave an
            # incompatible member and its request for the matching broker.
            require_current_instance(instance)
            if shared_folder(paths) != self.paths.folder:
                remove_request(path)  # connected elsewhere
                return
            lock = InstanceLock(paths.lock, "Lean broker")
            paths.ensure()
            lock.__enter__()
        except (OSError, ValueError, RuntimeError) as exc:
            self.retry[instance] = time.monotonic() + REJOIN_SECONDS
            self.log(event="not_joined", instance=str(instance), error=str(exc))
            return
        try:
            broker = Broker(instance, log_path=paths.log)
            broker.announce(shared=str(self.paths.folder))
        except Exception as exc:
            traceback.print_exc()
            lock.__exit__(None, None, None)
            self.retry[instance] = time.monotonic() + REJOIN_SECONDS
            self.log(event="not_joined", instance=str(instance), error=str(exc))
            return
        one = {"broker": broker, "lock": lock, "error": None, "idle_since": None}

        def start():
            try:
                broker.start()
            except Exception as exc:  # the instance is let go at the next poll (tick)
                if not isinstance(exc, (OSError, ValueError, RuntimeError)):
                    traceback.print_exc()  # a defect of the program, whose message does not say where (main)
                one["error"] = exc

        # In a thread, because a start asks lake for Lean's environment, which can take minutes
        # (Broker.capture_environment), and the other instances are served meanwhile.
        one["starting"] = threading.Thread(target=start, daemon=True)
        self.served[instance] = one
        one["starting"].start()
        self.log(event="joined", instance=str(instance))

    def let_go(self, instance, reason, again=False, *, withdraw=True):
        """Stop serving an instance. Running compiles continue. The next broker adopts them.

        With again, retry after a pause. Otherwise withdraw the request unless the
        client already did so. A new request can arrive at the same path meanwhile.
        """
        one = self.served.pop(instance)
        broker = one["broker"]
        if again:
            self.retry[instance] = time.monotonic() + REJOIN_SECONDS
        elif withdraw:
            remove_request(self.paths.entry(instance))
        starting = one["starting"].is_alive()  # only where this process ends, which then frees the lock
        if again and not starting and broker.config is not None:
            running = [(job, broker.reserve(job)) for job in broker.running()]
            if running:
                self.recovering[instance] = running
        try:
            if not starting and one["error"] is None:
                broker.save(now=True)
        except Exception as exc:
            self.log(event="save_failed", instance=str(instance), error=str(exc))
        # This process lives on, and by the receipt it would seem to serve the instance still. Clients read the
        # receipt all the time, and Windows refuses to remove a file that is being read, so the removal is tried again.
        try:
            remove_file(broker.paths.process)
        except OSError as exc:
            self.log(event="receipt_left", instance=str(instance), error=str(exc))
        if not starting:
            one["lock"].__exit__(None, None, None)
        self.log(event="let_go", instance=str(instance), reason=reason)

    def guarded(self, instance, step, *arguments):
        """A step of one instance's broker. An error in it lets go of that instance and ends no other's service."""
        try:
            return step(*arguments)
        except Exception as exc:
            traceback.print_exc()
            # Keep the last durable state. This step may have updated only part of a build.
            self.served[instance]["error"] = exc
            self.let_go(instance, f"error while serving this instance: {exc}", again=True)
            return None

    def pending_reservations(self, waiting):
        """Count surviving compiles until their instance rejoins the scheduling queue."""
        active = {broker.paths.instance for broker in waiting}
        for instance, rows in list(self.recovering.items()):
            pending = []
            if instance not in active:
                paths = Paths(instance)
                for job, reservation in rows:
                    folder = paths.job(job["id"])
                    try:
                        if (folder / "exit.json").exists():
                            continue
                        if not alive(job.get("host")):
                            receipt = folder / "process.json"
                            lean = read_json(receipt)["process"] if receipt.exists() else job.get("lean")
                            if not alive(lean):
                                continue
                    except (OSError, ValueError, KeyError, TypeError):
                        pass  # Keep the reservation while the outcome is unknown.
                    pending.append((job, reservation))
            if pending:
                self.recovering[instance] = pending
                yield from pending
            else:
                del self.recovering[instance]

    def tick(self):
        self.reload_settings()
        self.take_up()
        asked = {}
        for instance, one in list(self.served.items()):
            if one["starting"].is_alive():
                continue
            if one["error"] is not None:
                self.let_go(instance, f"the broker could not start serving this instance: {one['error']}", again=True)
            else:
                asked[instance] = self.guarded(instance, one["broker"].take_up)
        self.apply()
        waiting = {}
        for instance in [one for one in asked if one in self.served]:
            broker = self.served[instance]["broker"]
            named = broker.settings["lean"]["shared_broker"]
            if named is None or Path(named).resolve() != self.paths.folder:
                waiting[broker] = []  # count its running jobs until release, but start no more here
                continue
            jobs = self.guarded(instance, broker.waiting)
            if jobs is not None:
                waiting[broker] = jobs
        # A host can keep compiling while its instance is still asking Lake for the environment.
        if all(one["broker"] in waiting or not one["broker"].may_have_running_jobs
               for one in self.served.values()):
            for broker, job in next_start(waiting, self.log, self.pending_reservations(waiting)):
                self.guarded(broker.paths.instance, broker.launch, job)
        for instance in [one for one in asked if one in self.served]:
            one = self.served[instance]
            broker = one["broker"]
            self.guarded(instance, broker.settle, asked[instance])
            if instance not in self.served:
                continue
            now = time.monotonic()
            one["idle_since"] = (one["idle_since"] or now) if broker.idle() else None
            named = broker.settings["lean"]["shared_broker"]
            if named is None or Path(named).resolve() != self.paths.folder:
                self.let_go(instance, "its settings no longer name this broker")
            elif one["idle_since"] is not None and now - one["idle_since"] >= IDLE_SECONDS:
                self.let_go(instance, "the instance is idle")

    def serve(self):
        with InstanceLock(self.paths.lock, refusal="A shared Lean broker already runs for this folder"):
            self.reload_settings()
            if self.settings is None:
                # This broker exits now; state.json keeps the rejection, which is where `shared status` reports it.
                write_json(self.paths.state, {"config": None, "config_error": self.config_error})
                raise ValueError("settings.json rejected: " + self.config_error)
            write_json(self.paths.process, {"process": self.identity, "started_at": time.time()})
            self.log(event="started", process=self.identity)
            try:
                while not self.paths.stop.exists():
                    self.tick()
                    time.sleep(POLL)
            finally:
                for instance in list(self.served):
                    self.let_go(instance, "the shared broker is shutting down", again=True)
            self.log(event="exit", reason="stopped by the operator")
            return 0


def launch_shared(shared, breakaway=False):
    with shared.log.open("ab") as log:
        return subprocess.Popen([sys.executable, "-B", str(SCRIPT), "shared", "serve", str(shared.folder)],
                                cwd=shared.folder, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                **popen_options(detached=True, breakaway=breakaway))


def connect(paths, folder, breakaway=False):
    """Ask the shared broker of `folder` to serve the instance, and start that broker when none is alive.

    Returns the process started, or None: a broker that is alive needs no start, and one that the operator has
    stopped stays so until the operator starts it."""
    shared = SharedPaths(folder)
    entry = shared.entry(paths.instance)
    if not entry.exists():
        write_json(entry, {"instance": str(paths.instance)})
    if shared.stop.exists() or broker_alive(shared):
        return None
    return launch_shared(shared, breakaway)


def start_shared(folder):
    """The operator's `shared start`: make the folder where there is none, lift the stop, and start the broker."""
    shared = SharedPaths(folder)
    if not shared.settings.exists():
        shared.folder.mkdir(parents=True, exist_ok=True)
        write_json(shared.settings, {key: LEAN_DEFAULTS[key] for key in POOL_KEYS})
    pool_settings(shared)  # refuses settings on which the broker would end, and a folder that is something else
    shared.instances.mkdir(exist_ok=True)
    shared.stop.unlink(missing_ok=True)
    if not broker_alive(shared):
        launch_shared(shared, breakaway=True)
    deadline = time.monotonic() + READY_SECONDS
    while not (info := broker_alive(shared)):
        if time.monotonic() >= deadline:
            raise RuntimeError(f"The shared Lean broker did not become ready in time. Check {shared.log}.")
        time.sleep(0.1)
    return {"folder": str(shared.folder), "settings": str(shared.settings), "broker": info}


def made_shared(folder):
    shared = SharedPaths(folder)
    if not shared.instances.is_dir():
        raise ValueError(f"The shared broker needs an instances directory under {shared.folder}. Check the path.")
    return shared


def stop_shared(folder):
    """The operator's `shared stop`: no broker runs for the folder until `shared start`. Running compiles go on."""
    shared = made_shared(folder)
    shared.stop.touch()
    deadline = time.monotonic() + 60
    while broker_alive(shared):
        if time.monotonic() >= deadline:
            raise RuntimeError("The shared Lean broker is still running a minute after the stop request. "
                               "Before restarting, use 'shared status' to confirm that stopped is true and "
                               "broker_alive is false. Starting the broker lifts the stop for all members.")
        time.sleep(0.1)
    return {"folder": str(shared.folder), "broker_alive": False}


def shared_status(folder):
    """The operator's `shared status`: the shared broker, and for each instance that asks to be served whether it
    is, with its queued and running compiles. The rest of an instance's compiles is in its own `status`."""
    shared = made_shared(folder)
    info = broker_alive(shared)
    state = read_json(shared.state) if shared.state.exists() else {}
    instances = []
    for path in sorted(shared.instances.glob("*.json")):
        paths = None
        try:
            try:
                entry = read_json(path)
            except FileNotFoundError:
                continue  # the pool released this member since the listing
            paths = Paths(entry["instance"])
            # Even a status request can write to the member's queue.
            require_current_instance(paths.instance)
            one = broker_status(paths)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            instances.append({"instance": str(paths.instance) if paths else None, "entry": str(path),
                              "error": str(exc), "served": None, "state_request_answered": False,
                              "queued": None, "running": None})
            continue
        instances.append({"instance": one["instance"],
                          "served": (one["broker"] or {}).get("shared") == str(shared.folder),
                          "state_request_answered": one["state_request_answered"],
                          "queued": one["queued"], "running": one["running"]})
    return {"folder": str(shared.folder), "broker_alive": bool(info), "broker": info,
            "stopped": shared.stop.exists(), "config": state.get("config"),
            "config_error": state.get("config_error"), "instances": instances}


# ----------------------------------------------------------------------- client

def broker_alive(paths):
    try:
        info = read_json(paths.process)
        return info if alive(info["process"]) else None
    except (OSError, ValueError, KeyError):
        return None


STARTED = defaultdict(list)  # by instance folder: the brokers this process started and has not seen end
STARTED_LOCK = threading.Lock()  # a command with several threads starts brokers from more than one of them


def launch_broker(paths, breakaway=False):
    """Start a detached broker for the instance, its output going to broker.log, and return its Popen.

    The runner starts the broker this way, and so does a client outside a session (ensure_broker); the
    lock settles a race between two starts. The process is kept for `started_brokers`. An instance whose
    settings name a shared broker asks that one to serve it instead (connect)."""
    folder = shared_folder(paths)
    if folder is not None:
        return connect(paths, folder, breakaway)
    paths.ensure()
    with paths.log.open("ab") as log:
        process = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "serve", str(paths.instance)],
                                   cwd=paths.instance, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   **popen_options(detached=True, breakaway=breakaway))
    with STARTED_LOCK:
        STARTED[paths.instance] = [one for one in STARTED[paths.instance] if one.poll() is None] + [process]
    return process


def started_brokers(paths):
    """The brokers that this process started for the instance and that have not ended.

    A broker writes its receipt some seconds after it was started, and `broker_alive` does not see it
    until then. A command that ends the broker of its instance ends these as well, whichever of its
    parts started them."""
    with STARTED_LOCK:
        return [one for one in STARTED[paths.instance] if one.poll() is None]


def stop_broker(paths):
    """End the service of the instance's broker, when one is alive, and wait up to ten seconds for that.

    A broker of the instance alone is ended, and the compiles it started go on. A shared broker is asked to let
    go of the instance, and goes on for the others. Returns whether a broker was alive. A runner that is alive
    has the instance served again within seconds (Runner.ensure_broker)."""
    info = broker_alive(paths)
    if not info:
        return False
    if info.get("shared"):
        # The shared broker reads the entry at each poll, so a removal that Windows refused meanwhile is made again.
        entry = SharedPaths(info["shared"]).entry(paths.instance)
        serving = lambda: not remove_request(entry) or broker_alive(paths)
    else:
        try:
            terminate_process(info["process"])
        except (OSError, RuntimeError):
            pass  # it has ended since it was found alive
        serving = lambda: alive(info["process"])
    deadline = time.monotonic() + 10
    while serving():
        if time.monotonic() >= deadline:
            raise RuntimeError("The broker did not stop serving this instance within 10 seconds. Check its status.")
        time.sleep(0.05)
    return True


def end_brokers(paths):
    """End the instance's broker, the one whose receipt is alive, and the brokers that this process started
    for it (started_brokers), and wait up to 30 seconds for them to end.

    For a command that leaves no broker behind in a folder it made: `init`, and the finalize pipeline for its
    work folder (runner.initialize, finalize.Run.stop_broker). Each broker is ended with the processes it
    started, so a compile that still runs there ends as well; for an active instance stop_broker ends only
    its service, leaving running compiles alone (../operator/recovery.md). On Windows a virtual environment's
    python.exe is a redirector, and the broker is its child process: a broker without a receipt is reached
    through the process that started it."""
    info, started = broker_alive(paths), started_brokers(paths)
    if info:
        terminate_tree(info["process"]["pid"])
    for process in started:
        terminate_tree(process.pid)
    deadline = time.monotonic() + 30
    while ((info and alive(info["process"])) or any(process.poll() is None for process in started)) \
            and time.monotonic() < deadline:
        time.sleep(0.1)


class NoBroker(RuntimeError):
    """No broker that serves the instance became ready in time (ensure_broker)."""


def ensure_broker(paths):
    """The live broker's receipt. When none is alive, a caller outside a session starts one, and a
    session's client waits for the runner's.

    The broker serves every session: one started inside a session's job would end with that session and
    take the other sessions' compiles with it. So the start asks to leave the caller's job. Outside any
    job the request changes nothing. A session's job refuses it, and the client then starts nothing:
    the runner keeps a broker alive (Runner.ensure_broker), so the client waits for that one and
    otherwise says why none came. The lock settles a race between two starts."""
    info = broker_alive(paths)
    if info:
        return info
    try:
        launch_broker(paths, breakaway=True)
        missing = f"No Lean broker became ready. Check {start_log(paths)}."
        if stopped_by_operator(paths):
            missing = f"The shared Lean broker in {shared_folder(paths)} was stopped by the operator."
    except PermissionError:
        missing = (f"Permission to start the Lean broker was denied. In a confined session the runner starts "
                   f"it for you. No broker appeared within {READY_SECONDS:g} seconds.")
    deadline = time.monotonic() + READY_SECONDS
    while time.monotonic() < deadline:
        info = broker_alive(paths)
        if info:
            return info
        time.sleep(0.1)
    raise NoBroker(missing + " Check broker_alive in 'status'. Once service resumes, repeat 'prepare' or "
                   "'verify' for a candidate check. If you already submitted a job or build, use its ID "
                   "and the same instance to wait on it again. If 'run', 'submit' or 'build' gave this "
                   "error before issuing a receipt, submit again. If you may have missed the receipt, "
                   "check 'status' for your session's work first.")


def default_estimate(paths, sources, root=None, unmeasured=None):
    """The estimate of a request whose caller gave none, in MiB: what the broker has measured of such compiles.

    A session can look this up by hand, in `status` and in the calibration table, and the lookup has one
    answer, so the client makes it. For each file the table is asked for the entry of the file's direct
    external imports. The entry's key is made as the broker makes the key of the compile (closure_key): from
    the environment and the launch mode that the broker's state reports and from how the file reads its
    imports. With `root`, the module root of a build, an import whose file stands under it is local and no
    part of the key. Without it every import is external, as in a single-file compile.

    The entry keeps the latest HISTORY measured excesses above the baseline. For n excesses in ascending
    order, the client adds the one at rank ceil(0.9 n) to the baseline and rounds the sum up to a whole
    MiB. This selects the largest excess for up to nine samples, the ninth for ten and the eighteenth
    for twenty.

    A file whose imports have no such entry has lean.calibration_expect_mb from the instance's settings,
    and a key that settings.json leaves out has its default. A session's command reads the file as it
    stands. The runner gives the figure as `unmeasured`, from the settings it has accepted, so that an edit
    of settings.json that it rejected does not reach its builds. The request carries the largest of the
    files' figures. For a build the files are its targets; the modules they import are not looked up.

    The table and the state are read as the broker last wrote them. Where one cannot be read or does not hold
    what the broker writes there, or the state names no environment yet, no entry is found and every file
    has the figure from the settings. An entry of the table that does not hold what the broker writes gives
    no figure either, and the files with its imports have the figure from the settings."""
    setting = unmeasured
    if setting is None:
        setting = {**LEAN_DEFAULTS, **read_json(paths.instance / "settings.json").get("lean", {})}["calibration_expect_mb"]
    # What is raised by a file that cannot be read or is no JSON, and by JSON that is not what the broker writes:
    # a key that is missing, a value of another type, a number that is not finite.
    unread = (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError)
    try:
        state = saved_state(paths)
        environment = environment_of(state)
        direct = bool((state.get("launcher") or {}).get("direct"))
        table = Calibration(paths.calibration)
    except unread:
        table = None

    @functools.cache  # the targets of a build share most of their imports
    def external(name):
        return root is None or not module_path(root, name).is_file()

    def measured(key):
        """The figure that the table's entry under `key` gives, or None where it gives none."""
        try:
            baseline, entry = table.baseline(key), table.entry(key)
            if baseline is not None and entry["excess_mb"]:
                excess = sorted(entry["excess_mb"])
                return math.ceil(baseline + excess[math.ceil(0.9 * len(excess)) - 1])
        except unread:
            pass
        return None

    figures = []
    for source in sources:
        figure = None
        if table is not None:
            header = read_header(Path(source).read_bytes())
            figure = measured(closure_key(environment, [name for name in header["imports"] if external(name)],
                                          direct, reads_of(header)))
        figures.append(setting if figure is None else figure)
    return max(figures)


def submit(paths, source, expect_mb, session):
    """Queue a compile of one file. Without an estimate (None) the request carries default_estimate's."""
    source = Path(source).resolve()
    if not source.is_file():
        raise ValueError(f"source file does not exist: {source}")
    if expect_mb is None:
        expect_mb = default_estimate(paths, [source])
    if type(expect_mb) is not int or expect_mb < 1:
        raise ValueError("The memory estimate must be a positive integer in MiB. It comes from --expect-mb. Without "
                         "that option it comes from the broker's measurements of such compiles or, where there are "
                         "none, from lean.calibration_expect_mb in the instance's settings.")
    if not isinstance(session, str) or not session.strip():
        raise ValueError("Supply the session ID with --session.")
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    ensure_broker(paths)
    job_id = "j" + uuid.uuid4().hex
    request = {"id": job_id, "source": str(source), "expect_mb": expect_mb, "session": session,
               "source_sha256": source_hash, "submitted_at": time.time()}
    write_json(paths.queue / (job_id + ".json"), request)  # appears whole: written beside the name, then moved onto it
    return {"job": job_id, "dir": str(paths.job(job_id)), "session": session, "expect_mb": expect_mb}


def build(paths, root, targets, expect_mb, session, fresh_targets=False, unmeasured=None):
    """Queue a build of the targets and the local modules they import; the broker reads the headers.

    One estimate goes with every module the build compiles. Without one (None) the request carries
    default_estimate's for the targets, to which `unmeasured` goes."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f"module root is not a folder: {root}")
    names = []
    for target in targets:
        target = Path(target)
        target = (target if target.is_absolute() else root / target).resolve()
        if not target.is_file():
            raise ValueError(f"target does not exist: {target}")
        names.append(module_name(root, target))  # also rejects a target outside the root
    if not names:
        raise ValueError("at least one target file is required")
    if expect_mb is None:
        expect_mb = default_estimate(paths, [module_path(root, name) for name in names], root, unmeasured)
    if type(expect_mb) is not int or expect_mb < 1:
        raise ValueError("The memory estimate must be a positive integer in MiB. It comes from --expect-mb. Without "
                         "that option it comes from the broker's measurements of such compiles or, where there are "
                         "none, from lean.calibration_expect_mb in the instance's settings.")
    if not isinstance(session, str) or not session.strip():
        raise ValueError("Supply the session ID with --session.")
    ensure_broker(paths)
    build_id = "b" + uuid.uuid4().hex
    request = {"id": build_id, "kind": "build", "root": str(root), "targets": [str(module_path(root, n)) for n in names],
               "fresh_targets": fresh_targets,
               "expect_mb": expect_mb, "session": session, "submitted_at": time.time()}
    write_json(paths.queue / (build_id + ".json"), request)
    return {"build": build_id, "dir": str(paths.build(build_id)), "session": session, "expect_mb": expect_mb,
            "targets": names}


def result_file(paths, job_id):
    """Where the broker writes the record of a job or build that has ended or was answered as a duplicate."""
    return (paths.build(job_id) if BUILD_ID.match(job_id) else paths.job(job_id)) / "result.json"


def request_state(paths):
    """Did the client observe an answer to its request to save pending changes?

    Broker.take_up collects requests before processing the queue. Broker.settle removes
    them after saving changes, even when there was nothing to write. A file timestamp
    alone therefore cannot distinguish an unchanged queue from an unresponsive broker.
    Check for removal before withdrawing our own request. Work can arrive at any time."""
    if not broker_alive(paths):
        return False
    request = paths.queue / (uuid.uuid4().hex + STATE_REQUEST)
    deadline = time.monotonic() + READY_SECONDS
    try:
        request.touch()
        while request.exists():
            if time.monotonic() >= deadline or not broker_alive(paths):
                return False
            time.sleep(0.05)
        return True
    except OSError:
        return False
    finally:
        remove_request(request)


def saved_state(paths, current=False):
    """Read the saved state. With current=True first ask the broker to save changes.

    Job lookup and cleanup use the file even if the broker never answers. Status
    calls request_state separately so the reader can tell when this happened."""
    if current:
        request_state(paths)
    return read_json(paths.state) if paths.state.exists() else {}


def job_record(paths, job_id, current=False):
    """Look up a job or build, returning None for an unknown ID.

    Prefer result.json for completed or duplicate requests. Otherwise read
    the saved state. With current=True we ask the broker to save changes
    first, but saved_state still returns the file if the broker is silent.
    broker_status separately reports whether the broker answered its own request.
    """
    is_build = BUILD_ID.match(job_id) is not None
    result = result_file(paths, job_id)
    if current and not result.exists():
        # A duplicate can get its only answer in result.json during this poll.
        request_state(paths)
    # Check the queue first. The broker saves a result or registration before
    # removing the request, so a request that disappears during this lookup
    # will still have a record. Until the first save it can look submitted.
    submitted = (paths.queue / (job_id + ".json")).exists()
    if result.exists():
        return read_json(result)
    record = saved_state(paths).get("builds" if is_build else "jobs", {}).get(job_id)
    if record:
        return record
    if submitted:
        return {"id": job_id, "status": "submitted"}
    return None


def await_record(paths, job_id, timeout=None, broker_first=False):
    """Wait for a result without cancelling the request on timeout.

    Return (ID, record, ended). Follow a duplicate to the original ID.
    If the timeout expires first, return the saved record with ended=False.

    The broker writes result.json on completion or when it identifies a
    duplicate, independently of the periodic state saves. Between full reads,
    just check for that file. Read the record at the start, when the file
    appears and at timeout so we catch a job that ended during the last pause.
    The pauses grow from WAIT_FIRST to WAIT_CAP, bounded by the remaining time.

    The job host can finish a compile while the broker is down, but the broker must
    collect its exit before a client can read the result. Check for service every
    two seconds. With `broker_first`, check immediately even if the timeout has
    already elapsed. Otherwise honour the timeout before asking for service."""
    deadline = None if timeout is None else time.monotonic() + timeout
    checked = 0.0 if broker_first else time.monotonic()
    pause, record = WAIT_FIRST, None
    while True:
        expired = deadline is not None and time.monotonic() >= deadline
        if record is None or expired or result_file(paths, job_id).exists():
            record = job_record(paths, job_id)
            if record is None:
                raise ValueError(f"unknown job or build: {job_id}. Check the ID and instance folder. "
                                 "Cleanup can remove completed results.")
            if record["status"] == "duplicate":
                job_id, record = record["duplicate_of"], None
                continue
            if record["status"] in FINISHED:
                return job_id, record, True
        if expired and not broker_first:
            return job_id, record, False
        if time.monotonic() - checked > 2.0:
            ensure_broker(paths)
            checked = time.monotonic()
        if expired:
            return job_id, record, False
        time.sleep(pause if deadline is None else max(0.0, min(pause, deadline - time.monotonic())))
        pause = min(pause * 1.5, WAIT_CAP)


def wait(paths, job_id, timeout=None):
    """Relay the finished job's output and exit code; 124 if the timeout passed first."""
    job_id, record, ended = await_record(paths, job_id, timeout, broker_first=True)
    if not ended:
        kind = "build" if BUILD_ID.match(job_id) else "job"
        print(json.dumps({kind: job_id, "status": record["status"], "timeout": True,
                          "hint": f'The wait timed out without cancelling the {kind}. To resume waiting, use the same client with '
                                  f'wait "{paths.instance}" {job_id}'}), file=sys.stderr, flush=True)
        return 124
    if BUILD_ID.match(job_id):
        return report_build(paths, record)
    job_dir = paths.job(job_id)
    relay(job_dir / "stdout.log", job_dir / "stderr.log")
    summary = {"job": job_id, "status": record["status"], "exit_code": record.get("exit_code"),
               "reason": record.get("reason"), "expect_mb": record.get("expect_mb"),
               "measured": record.get("measured"), "dir": str(job_dir)}
    print("lean-broker: " + json.dumps(summary, ensure_ascii=True), file=sys.stderr, flush=True)
    if record["status"] == "finished":
        return record["exit_code"]
    return 3 if record["status"] == "failed" else 4


def relay(stdout_log, stderr_log):
    """Lean's bytes, unchanged, on our own streams."""
    for path, stream in ((stdout_log, sys.stdout), (stderr_log, sys.stderr)):
        if path.exists():
            stream.flush()
            data = path.read_bytes()
            if getattr(stream, "buffer", None) is not None:
                stream.buffer.write(data)
            else:
                stream.write(data.decode("utf-8", errors="replace"))
            stream.flush()


def report_build(paths, build):
    """Relay the Lean output of each failed import and of each target, then one summary line for the whole build.

    A module that reads one whose compile failed is closed without a compile of its own
    (Broker.advance_build). It has no output then, and its reason names the failed module
    and how that one ended. What Lean said is in the failed module's own output. So the
    output of every failed module outside the targets is relayed first, in the order of
    the build's rows, where a module stands after the ones it imports. The targets follow
    in the order they were given, cached or fresh. Each output is relayed whole, as Lean
    wrote it.

    Give each uncached module a row in modules. Cached modules have no new
    measurements or exit codes to report, so list their names under cached.
    """
    modules = build.get("modules", {})
    targets = build.get("targets", [])
    failed = [name for name, m in modules.items() if name not in targets
              and (m.get("status") == "failed" or (m.get("status") == "finished" and m.get("exit_code") != 0))]
    for name in failed + targets:
        entry = modules.get(name) or {}
        if entry.get("job"):
            relay(paths.job(entry["job"]) / "stdout.log", paths.job(entry["job"]) / "stderr.log")
        elif entry.get("status") == "cached":
            relay(paths.cache / (entry["key"] + ".stdout.log"), paths.cache / (entry["key"] + ".stderr.log"))
    rows = [{"module": name, "status": m.get("status"), "exit_code": m.get("exit_code"), "reason": m.get("reason"),
             "measured": {k: (m.get("measured") or {}).get(k) for k in ("peak_mb", "seconds")}}
            for name, m in modules.items() if m.get("status") != "cached"]
    # Successful modules must not mask negative subprocess return codes.
    exit_codes = [m["exit_code"] for m in modules.values() if m.get("exit_code") not in (None, 0)]
    summary = {"build": build["id"], "status": build["status"], "exit_code": max(exit_codes, default=0),
               "reason": build.get("reason"), "targets": targets, "modules": rows,
               "cached": [name for name, m in modules.items() if m.get("status") == "cached"],
               "dir": str(paths.build(build["id"]))}
    print("lean-broker: " + json.dumps(summary, ensure_ascii=True), file=sys.stderr, flush=True)
    if build["status"] == "finished":
        return summary["exit_code"]
    return 3 if build["status"] == "failed" else 4


def cancel(paths, job_id):
    is_build = BUILD_ID.fullmatch(job_id) is not None
    folder = paths.build(job_id) if is_build else paths.job(job_id)
    key = "build" if is_build else "job"
    record = job_record(paths, job_id)
    if record and record["status"] == "duplicate":
        return cancel(paths, record["duplicate_of"])
    if record and record["status"] in FINISHED:
        return {key: job_id, "status": record["status"], "cancelled": "already completed"}
    if record is None and not folder.is_dir():
        raise ValueError(f"unknown {key}: {job_id}")
    folder.mkdir(exist_ok=True)
    # Ingestion may already hold the request; keep both the request and its cancellation.
    (folder / "CANCEL").touch()
    latest = job_record(paths, job_id)
    if latest and latest["status"] == "duplicate":
        return cancel(paths, latest["duplicate_of"])
    if latest and latest["status"] in FINISHED:
        return {key: job_id, "status": latest["status"], "cancelled": "already completed"}
    return {key: job_id, "cancelled": "requested"}


def broker_status(paths):
    """Read the process receipt, request a state update and report the saved queues.

    The receipt can precede startup checks. The timestamp comes from a separate
    file lookup and can change between reads. Neither tells us whether the
    broker answered this request (request_state)."""
    info = broker_alive(paths)
    answered = request_state(paths)
    state = saved_state(paths)
    jobs = state.get("jobs", {})
    return {"instance": str(paths.instance), "broker": info, "broker_alive": bool(info),
            "state_request_answered": answered,
            "state_written_at": paths.state.stat().st_mtime if paths.state.exists() else None,
            'environment_key': state.get('environment_key'),
            "config": state.get("config"), "config_error": state.get("config_error"),
            "version": state.get("version"), "version_error": state.get("version_error"),
            "launcher": state.get("launcher"),
            "queued": [{k: j.get(k) for k in ("id", "kind", "session", "expect_mb", "waiting_for", "passed", "reserve")}
                       for j in jobs.values() if j["status"] == "queued"],
            "running": [{k: j.get(k) for k in ("id", "kind", "session", "expect_mb", "started_at", "reserve", "measured")}
                        for j in jobs.values() if j["status"] == "running"],
            "finished": [{k: j.get(k) for k in ("id", "kind", "session", "status", "exit_code", "expect_mb", "measured")}
                         for j in sorted((j for j in jobs.values() if j["status"] in FINISHED),
                                         key=lambda j: j["finished_at"] or 0)][-20:],
            "builds": [{"id": b["id"], "session": b["session"], "status": b["status"], "targets": b["targets"],
                        "modules": {s: sum(m["status"] == s for m in b["modules"].values())
                                    for s in ("cached", "queued", "running", "finished", "failed", "cancelled")}}
                       for b in state.get("builds", {}).values() if b["status"] in ACTIVE
                       or b["finished_at"] and b["finished_at"] > time.time() - KEEP_BUILD_SECONDS],
            "calibration": str(paths.calibration), "cache": str(paths.cache)}


def version(paths):
    """The Lean version that the instance's broker read as it started, or the error of its version command.

    Broker.start clears version and version_error before checking Lean. The receipt can
    precede this first write, so callers may briefly see the previous result. In one
    instance, 31 calls to Lake took between 3.5 and 38 seconds each. The client waits for
    a result while the broker is alive. The broker allows 300 seconds for each step
    (capture_environment, read_version). If the broker exits without a result, for example
    because it rejected settings.json, the client reports the failure."""
    ensure_broker(paths)
    while True:
        # Looked at before the state is read: what a broker that has ended wrote last is then what is read.
        live = broker_alive(paths)
        state = read_json(paths.state) if paths.state.exists() else {}
        if "version" in state and (state["version"] is not None or state.get("version_error")):
            return {"version": state["version"], "error": state.get("version_error")}
        if not live:
            raise RuntimeError(f"The Lean broker ended before it had read the Lean version. Check {start_log(paths)}.")
        time.sleep(POLL)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compile Lean files through the broker and retrieve the results. "
                    "Use 'build' for files that import local modules and 'run' for a single file "
                    "that needs only installed libraries. Save the instance path and the job or build ID.",
        epilog="Research sessions can find build instructions in context/reference/lean.md in the session "
               "folder. Operators can find service and resource settings in reference/lean-broker.md in the installed skill.")
    commands = parser.add_subparsers(dest="command", required=True)
    actions = {
        "submit": "Queue one file with only external imports. Save the job ID from stdout for 'wait'.",
        "run": "Compile one file with only external imports. The client prints the job ID on stderr and waits.",
        "build": "Check the targets and their local imports. By default, the client prints the build ID on stderr and waits.",
        "wait": "Wait for a job or build and collect the compiler output and final summary.",
        "result": "Look up a job or build at any stage. Exit 0 means the lookup succeeded.",
        "status": "Show this instance's broker, jobs and builds. Check state_request_answered before relying on the queues.",
        "cancel": "Request cancellation of your job or build. Cancelling a duplicate affects the original.",
        "version": "Show the saved Lean version from broker startup. Check the 'error' field even on exit 0.",
        "serve": "Start a dedicated broker (internal command).",
        "shared": "Manage a broker shared by several instances. Stopping it affects every member of the pool.",
        "_job": "Start the host for a single compile (internal command).",
    }
    for name, description in actions.items():
        detail = description
        if name in ("submit", "run", "build"):
            detail += " Keep the source files unchanged until compilation ends."
        if name in ("run", "build", "wait"):
            detail += (" Check the final lean-broker summary on stderr. Success requires both 'status' set to "
                       "'finished' and 'exit_code' set to 0. If the wait times out, use 'wait' with the same instance and ID.")
        if name in ("build", "wait"):
            detail += (" For a build, the client prints the compiler output of the targets and of any module they "
                       "import whose compile failed. A module that waited for a failed import was not compiled "
                       "and has no output. Its row in the summary names the import.")
        if name == "result":
            detail += (" The record can describe a failure or work still in progress. A pending record can be "
                       "out of date if the broker did not answer. Check state_request_answered in 'status'. "
                       "For a duplicate, look up the original job or build using the ID in 'duplicate_of'. "
                       "A successful job has 'status' set to 'finished' and 'exit_code' set to 0. "
                       "A build has no overall compiler exit code in this record. Check that its status "
                       "is 'finished' and that every module is either 'cached' or 'finished' with exit code 0. "
                       "Use 'wait' for compiler output and the final summary.")
        if name == "status":
            detail += (" If state_request_answered is false, the queues may be out of date even if broker_alive "
                       "is true. Operators can use 'shared status' to check activity across a pool.")
        if name == "version":
            detail += (" This command can start a broker. Use 'status' to inspect the saved version without "
                       "starting one. During a restart you may see the previous broker's result. Confirm the version with "
                       "'status' once the new broker answers (state_request_answered is true).")
        if name == "cancel":
            detail += (" Use the build ID to cancel a whole build. A reply of 'requested' confirms only "
                       "the request. Use 'wait' with the same ID to check how the work ended.")
        if name == "shared":
            detail += (" Keep incompatible installations in separate pools. To pause dispatch in just one instance, "
                       "use 'runner.py stop'. When you stop a shared broker, running compiles continue but queued "
                       "jobs and publications that need builds can stall. In 'shared status', an error for a member "
                       "means its service and queue status are unknown. If 'served' is true, the client found a live "
                       "broker for that instance in this pool. Check state_request_answered for each member "
                       "before relying on its queues.")
        sub = commands.add_parser(name, help=description, description=detail)
        if name == "shared":
            sub.add_argument("action", choices=("start", "stop", "status", "serve"),
                             help="Use 'status' to see members and queues. Use 'stop' to stop the broker and prevent "
                                  "automatic restart. Before restarting, check that stopped is true and broker_alive "
                                  "is false. Use 'start' to bring the broker online and lift any stop for all members. "
                                  "The broker uses 'serve' internally.")
            sub.add_argument("folder", type=Path, help="a folder for the shared broker outside all instances")
            continue
        if name == "_job":
            sub.add_argument("job_dir", type=Path)
            sub.add_argument("attempt", nargs="?")
            continue
        sub.add_argument("instance", type=Path, help="the instance folder or the work root supplied for a package run")
        if name in ("submit", "run"):
            sub.add_argument("source", type=Path, help="a Lean file with only external imports. Use 'build' for local imports.")
        if name == "build":
            sub.add_argument("root", type=Path, help="the root of your local modules. "
                             "For example, <root>/Foo/Bar.lean defines Foo.Bar.")
            sub.add_argument("targets", type=Path, nargs="+", help="paths under the root. To check files that import "
                             "a changed module, include them too.")
            sub.add_argument("--fresh-targets", action="store_true", help="compile the named targets again even if "
                             "cached. Dependencies can still come from the cache.")
            sub.add_argument("--no-wait", action="store_true", help="print the build ID on stdout and return immediately. "
                             "Collect the result with 'wait <instance> <build ID>'.")
        if name in ("submit", "run", "build"):
            estimate = ("the peak private memory you expect one compile to reach, as a positive integer in MiB. "
                        "Without it the request carries a figure from the broker's measurements of compiles with "
                        "the file's direct external imports: the memory Lean took to load those imports and how "
                        "far the compiles rose above it. Where the broker has measured no such compile, the figure "
                        "is lean.calibration_expect_mb from the instance's settings. The receipt shows the figure "
                        "as 'expect_mb'. 'reserve' in 'status' and in a job's 'result' shows what the broker "
                        "reserved.")
            if name == "build":
                estimate += (" One figure applies to every module the build compiles. Without the option it is "
                             "the largest among the targets' figures.")
            sub.add_argument("--expect-mb", type=int, help=estimate)
            sub.add_argument("--session", required=True, help="Use the research session ID from input.json. "
                             "Delegates use the commissioning session's ID. For a package, use the last "
                             "component of the session folder's path. Operators use 'operator'.")
        if name in ("wait", "result", "cancel"):
            sub.add_argument("job", help="the job or build ID from the submission receipt")
        if name in ("run", "build", "wait"):
            sub.add_argument("--timeout", type=float, help="seconds to wait. Exit 124 with 'timeout' set to true "
                             "means the client stopped waiting without cancelling the work.")
    args = parser.parse_args(argv)
    try:
        if args.command == "shared":
            if (args.folder / "instance.json").exists():
                raise ValueError("Choose a shared broker folder outside all research instances.")
            if args.action == "serve":
                return SharedBroker(args.folder).serve()
            act = {"start": start_shared, "stop": stop_shared, "status": shared_status}[args.action]
            print(json.dumps(act(args.folder), ensure_ascii=True, indent=2))
            return 0
        # Job hosts run in <instance>/runner/lean/jobs/<id>. Initialization
        # and package builds use private brokers before or without instance.json.
        root = args.job_dir.resolve().parent.parent.parent.parent if args.command == "_job" else args.instance
        try:
            require_current_instance(root)
        except FileNotFoundError:
            pass
        if args.command == "_job":
            return job_host(args.job_dir, args.attempt)
        paths = Paths(root)
        # Checked before serve as well: a broker started for an instance that has since been
        # deleted must not recreate its folders.
        if not (paths.instance / "runner").is_dir():
            raise ValueError(f"not a do-math instance: {paths.instance}")
        if args.command == "serve":
            return Broker(paths.instance).serve()
        if args.command in ("submit", "run"):
            receipt = submit(paths, args.source, args.expect_mb, args.session)
            if args.command == "submit":
                print(json.dumps(receipt, ensure_ascii=True))
                return 0
            print("lean-broker: " + json.dumps(receipt, ensure_ascii=True), file=sys.stderr, flush=True)
            return wait(paths, receipt["job"], args.timeout)
        if args.command == "build":
            receipt = build(paths, args.root, args.targets, args.expect_mb, args.session, args.fresh_targets)
            if args.no_wait:
                print(json.dumps(receipt, ensure_ascii=True))
                return 0
            print("lean-broker: " + json.dumps(receipt, ensure_ascii=True), file=sys.stderr, flush=True)
            return wait(paths, receipt["build"], args.timeout)
        if args.command == "wait":
            return wait(paths, args.job, args.timeout)
        if args.command == "result":
            record = job_record(paths, args.job, current=True)
            if record is None:
                raise ValueError(f"unknown job or build: {args.job}. Check the ID and instance folder. "
                                 "Cleanup can remove completed results.")
            print(json.dumps(record, ensure_ascii=True, indent=2))
            return 0
        if args.command == "status":
            print(json.dumps(broker_status(paths), ensure_ascii=True, indent=2))
            return 0
        if args.command == "cancel":
            print(json.dumps(cancel(paths, args.job), ensure_ascii=True))
            return 0
        if args.command == "version":
            print(json.dumps(version(paths), ensure_ascii=True))
            return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        detached = args.command in ("serve", "_job") or getattr(args, "action", None) == "serve"
        if detached and isinstance(exc, (KeyError, TypeError)):
            # The broker and a job host are detached, and their logs are all that says why one ended. A missing
            # key or a wrong type inside them is a defect of the program, and its message does not say where.
            raise
        print(json.dumps({"error": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    code = main()
    # Windows gives a process's exit code as an unsigned 32-bit value, so a crashed Lean's
    # NTSTATUS code (0xC0000005 and the like) exceeds the C long that SystemExit accepts and
    # would end this client with an OverflowError instead. The same 32 bits in signed form
    # reach the caller as Lean's own code.
    raise SystemExit(code - 2 ** 32 if os.name == "nt" and code >= 2 ** 31 else code)
