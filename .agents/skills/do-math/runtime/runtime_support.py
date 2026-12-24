"""Durable files and process supervision shared by the fresh-instance runtime."""

import copy, ctypes, errno, gc, hashlib, io, json, lzma, os, shutil, signal, stat, subprocess, tarfile, time, uuid
from contextlib import AbstractContextManager
from pathlib import Path

WRITE_BUFFER_BYTES = 64 * 1024  # the size of the buffer through which one write of a file goes
JSON_ENCODER = json.JSONEncoder(ensure_ascii=False, indent=2)
COMPACT_ENCODER = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"))
ARCHIVE_PRESET = 6
SHARED_FILE_BYTES = 16 * 1024  # a repeated file of work/ is kept once for all sessions from this size on (Repeats)
SHARED_LIST = "shared-files.json"
LEAN_DEFAULTS = {"memory_budget_mb": 10240, "confidence": 1.3, "min_free_memory_mb": 2048, "cpu_threads_budget": 4, "threads": 2, "priority": "below_normal", "max_passes": 3, "calibration_expect_mb": 2048, "default_spread": 0.5}

def memory_status():
    """(total physical, headroom) in bytes: commit headroom on Windows, MemAvailable on Linux.

    The Windows figure is what the system can still commit. A Lean process is charged there for
    the whole size of the .olean files it maps, although it touches a part of them, so imports
    reduce it (reference/lean-broker.md). MemAvailable on Linux does not count such mappings."""
    if os.name != "nt":
        fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        return (int(fields["MemTotal"].split()[0]) * 1024,
                int(fields["MemAvailable"].split()[0]) * 1024)
    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
            (name, ctypes.c_ulonglong) for name in
            ("total_phys", "avail_phys", "total_page", "avail_page", "total_virtual", "avail_virtual", "extended")]
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not WIN.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError(ctypes.get_last_error())
    return status.total_phys, status.avail_page



def available_memory():
    """Commit headroom on Windows; available physical memory on Linux."""
    return memory_status()[1]


def out_of_memory(error):
    """Whether an error says that the system has no memory to give.

    An allocation of Python's own says so with MemoryError. Where a call of the system is refused memory, as
    the start of a process is, the error is an OSError: ENOMEM or, where Windows has reached its commit limit,
    the code 1455, which Python gives no errno of its own."""
    return isinstance(error, MemoryError) or isinstance(error, OSError) and (
        error.errno == errno.ENOMEM or getattr(error, "winerror", None) == 1455)



class EmergencyMemory:
    """Reserve memory for a second attempt to save the runner state.

    Runner.save encodes the whole state in memory. Its size grows with the
    session history and depends on the characters in the text. If releasing
    the reserve still leaves too little memory, Runner.run abandons the pass,
    waits for memory to recover and reloads the last saved state."""
    def __init__(self, size=64 * 1024 * 1024):
        self.size = size
        self.buffer = bytearray(size)

    def release(self):
        if self.buffer is None:
            return False
        self.buffer = None
        gc.collect()
        os.write(2, b"Runner memory reserve released; dispatch will wait for recovery.\n")
        return True

    def restore(self):
        if self.buffer is None:
            self.buffer = bytearray(self.size)



def _read(read, path, seconds):
    """What `read` returns for the file; on Windows a refused read is made again for up to `seconds`.

    A read is refused while another process holds the file without read sharing or is replacing it.
    Python's open reports that as errno 13 with no Windows error code, so winerror is None here. The
    operations of _retried call Windows directly and receive the code itself, which is why the two
    lists of codes differ."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return read(Path(path))
        except PermissionError as exc:
            if os.name != 'nt' or getattr(exc, 'winerror', None) not in (None, 5, 32, 33) or time.monotonic() >= deadline:
                raise
            time.sleep(.02)


def read_json(path):
    """The parsed content of a JSON file; on Windows a refused read is made again for up to two seconds (_read)."""
    return json.loads(_read(lambda file: file.read_text(encoding='utf-8-sig'), path, 2.0))


INSTANCE_SCHEMA = 4


def require_current_instance(instance):
    """Check the format before a command uses an existing research directory.

    Earlier reviews did not identify the argument behind each concern. Even an idle
    instance can have work waiting for its original runner.
    """
    metadata = read_json(Path(instance) / "instance.json")
    if not isinstance(metadata, dict) or metadata.get("schema") != INSTANCE_SCHEMA:
        raise ValueError(f"This runtime requires instance schema {INSTANCE_SCHEMA}. Keep the instance files intact. "
                         "Before running any more commands, identify the installation that created this instance. "
                         "Several versions used schema 2. See docs/do-math/archive/README.md in the repository "
                         "for help checking whether the archived version matches.")
    return metadata


def _stamp(info):
    # Atomic replacement can share an NTFS timestamp with the preceding version.
    return info.st_mtime_ns, info.st_size, info.st_ino


def file_stamp(path):
    return _stamp(Path(path).stat())


_JSON_SEEN = {}


def read_json_cached(path):
    """The content of a JSON file that one process reads again and again, or None when it is no file.

    One file-system lookup says whether the file has changed since it was last read, by the same stamp
    as file_stamp; only then is it opened and parsed again. The runner asks for every session's
    declaration, end check and process receipt on each pass, and most of them have not changed since
    the pass before. Each call returns a copy of its own, so a caller may keep or change what it gets."""
    path = Path(path)
    key = str(path)
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        info = None
    if info is None or not stat.S_ISREG(info.st_mode):
        _JSON_SEEN.pop(key, None)
        return None
    stamp = _stamp(info)
    seen = _JSON_SEEN.get(key)
    if seen is None or seen[0] != stamp:
        seen = _JSON_SEEN[key] = (stamp, read_json(path))
    return copy.deepcopy(seen[1])



def write_json(path, value):
    """Replace one state file atomically; readers see either complete version."""
    def chunks():
        yield from JSON_ENCODER.iterencode(value)
        yield "\n"
    _write_chunks(path, chunks())


def write_json_compact(path, value):
    """Replace one state file atomically, as write_json does, without indentation.

    For a file that is large and rewritten often, such as the Lean broker's state. The indented form
    is produced token by token by the encoder written in Python, and for a state of a few megabytes
    that took about 200 ms a write, ten times what this takes. Here the whole document is encoded in
    one call, by the C encoder where Python has it. Readers parse the file, so its layout is free; the
    replacement is the same as write_json's, and a reader still sees one complete version or the other."""
    _write_chunks(path, (COMPACT_ENCODER.encode(value), "\n"))


def holds_json(path, value):
    """Whether a file holds exactly the bytes that write_json writes for `value`; False where it is not there.

    For a document that is written again only where it has changed and that grows to tens of megabytes, as the
    saved model of a long research does (knowledge.render). Read back and parsed, such a file is built whole
    a second time in order to be compared. Here the bytes of the file are compared with the pieces of the
    encoding as the encoder gives them, so a document that differs is known at the first piece that differs,
    and nothing but the bytes of the file is held. The file is read as a view is read before it is replaced
    (read_bytes): a reader that holds it for a moment is waited for."""
    try:
        held = read_bytes(path)
    except FileNotFoundError:
        return False
    position = 0
    for piece in JSON_ENCODER.iterencode(value):
        piece = piece.encode("utf-8")
        if not held.startswith(piece, position):
            return False
        position += len(piece)
    return held[position:] == b"\n"



def write_text(path, content):
    """Publish a complete UTF-8 file in one step, as write_json publishes a state file (_write_chunks): readers see
    either complete version, and the replacement is retried while Windows refuses it (replace_file)."""
    _write_chunks(path, (content,))


def append_lines(path, data):
    """Append newline-terminated bytes under an exclusive lock and flush them to disk.

    Several threads and processes can update the search ledger at once. On
    Windows, seeking to the end and writing are separate operations, so two
    writers could otherwise overwrite each other. Wait for the lock without
    a timeout. The operating system releases it if a writer dies.

    A short write can leave a partial line. Keep writing until all bytes are
    accepted or an error occurs. If an earlier writer left an unterminated
    line, separate it from the new data so appended_objects can skip a broken
    record without losing the next one.

    Runner.keep_reports writes here before saving the state that closes a
    review. Flush the reports first so a restart can recover them."""
    path = Path(path)
    with InstanceLock(path.with_name(path.name + '.lock'), wait=float('inf')):
        cut = False
        try:
            with path.open('rb') as stream:
                if stream.seek(0, os.SEEK_END):
                    stream.seek(-1, os.SEEK_END)
                    cut = stream.read(1) != b'\n'
        except FileNotFoundError:
            pass
        with path.open('ab', buffering=0) as stream:
            rest = (b'\n' if cut else b'') + data
            while rest:
                # The system returns how many bytes it took, which can be fewer than it was given.
                rest = rest[os.write(stream.fileno(), rest):]
            os.fsync(stream.fileno())



def appended_objects(path):
    """Yield complete JSON objects in file order, skipping malformed lines.

    Parse each line separately as bytes. An interrupted write can leave an
    incomplete UTF-8 character, which would prevent decoding the file as
    a whole. Let the caller handle errors opening or reading the file."""
    with Path(path).open('rb') as stream:
        for line in stream:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                yield entry


def _write_chunks(path, chunks):
    """Write the chunks into a file beside `path` and replace `path` with it.

    A chunk is encoded 16384 characters at a time, so no document is held a second time as bytes. Each
    call writes through a buffer of its own, so several threads of one process may write at once."""
    path = Path(path)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("wb", buffering=WRITE_BUFFER_BYTES) as stream:
            for chunk in chunks:
                for start in range(0, len(chunk), 16384):
                    stream.write(chunk[start:start + 16384].encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def copy_to_disk(source, target):
    """Copy a file, with the content of the copy on the disk when this returns; returns the copy.

    For a copy that is made once and that a record saved through to the disk then stands for. The folder of a
    publication's event is made once: a runner that finds it under its name does not make it again, and every
    command replays its files (knowledge.replay). What the runner retains of a session is captured once
    (retention.capture). After a loss of power such a copy must not stand there without its content. The copy
    takes no read-only flag from its source.

    On Windows a file that another process holds for a moment refuses to be opened or read. Most callers are the
    runner, which ends at an error (Runner.run). The commands that submit work copy the folder they are given
    with this as well (coordination.copy_submission), and a session's folder is one whose files the session goes
    on writing. One of the runner's sources lies outside the instance, where other programs open files as well:
    the transcript of a session, in the CLI's own folder (retention.capture). So a refused copy is made again
    from its beginning for up to a minute (_read), as long as the replacement of a file waits (replace_file)."""
    def copy(source):
        with open(source, 'rb') as inp, open(target, 'wb') as out:
            shutil.copyfileobj(inp, out)
            out.flush()
            os.fsync(out.fileno())
    _read(copy, source, 60.0)
    return target


def remove_unfinished_writes(folder, *, exclude=()):
    """Remove temporary files left by _write_chunks after an interruption.

    The caller is the sole writer and has no write under way. Exclude top-level
    directories installed by other means. Their files can have arbitrary names."""
    folder = Path(folder)
    for top, dirs, files in folder.walk():
        if top == folder:
            dirs[:] = [name for name in dirs if name not in exclude]
        for filename in files:
            if not os.path.normcase(filename).endswith('.tmp'):
                continue
            name, _, mark = filename[:-len('.tmp')].rpartition('.')
            if name and len(mark) == 32 and not mark.strip('0123456789abcdef'):
                path = top / filename
                if path.is_file():
                    remove_file(path)



def _retried(operation, *paths):
    """Carry out a file operation, repeating it for up to a minute while Windows refuses it for access or sharing."""
    deadline = time.monotonic() + 60.0
    while True:
        try:
            return operation(*paths)
        except OSError as exc:
            if (os.name != "nt" or getattr(exc, "winerror", None) not in (5, 32, 33)
                    or time.monotonic() >= deadline):
                raise
            time.sleep(0.05)


def replace_file(source, destination):
    """Move a complete file to its destination in one step, replacing a file that is there.

    Windows readers, such as sessions reading the canon, may briefly hold the source or the destination
    without delete sharing. Retry the move for up to a minute; until it succeeds both files stay as they were."""
    _retried(os.replace, source, destination)


def remove_file(path):
    """Remove a file that a Windows reader may briefly hold without delete sharing, with the retry of _retried;
    until the removal succeeds the file stays."""
    _retried(os.unlink, path)


def read_bytes(path):
    """The bytes of a file that a Windows process may briefly hold without read sharing; a refused read is made
    again for up to a minute (_read), as long as a replacement waits (_retried)."""
    return _read(lambda file: file.read_bytes(), path, 60.0)


def rename_directory(source, destination):
    """Retry only Windows access/sharing failures; never replace a destination.

    Keep the same staged tree throughout the retry. The caller may advance its
    workflow only after this returns; persistent or unexpected errors propagate.
    """
    def rename(source, destination):
        if os.path.lexists(destination):
            raise FileExistsError(f'directory destination already exists: {destination}')
        os.rename(source, destination)
    _retried(rename, source, destination)



class InstanceLock(AbstractContextManager):
    """Hold an OS lock until the caller releases it or the process exits.

    Leave the lock file in place. Its presence alone says nothing about ownership.
    The wait parameter sets the timeout in seconds. By default, fail immediately
    if another process holds the lock. Raise RuntimeError with the configured
    refusal message on timeout. Propagate other errors to the caller."""
    def __init__(self, path, holder="runner", wait=0.0, refusal=None):
        self.path = Path(path)
        # Cleanup can hold the broker lock while service is suspended. The lock
        # alone cannot tell us which process holds it.
        self.refusal = refusal or f"The {holder} lock is already held."
        self.wait = wait
        self.stream = None

    def __enter__(self):
        deadline = time.monotonic() + self.wait
        self.stream = self.path.open("a+b")
        if self.path.stat().st_size == 0:
            self.stream.write(b"0")
            self.stream.flush()
        while True:
            self.stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError as exc:
                # Only EACCES or EAGAIN indicates contention here. Propagate other errors,
                # such as a filesystem that lacks locking support. Treating them as contention
                # could make append_lines wait forever or falsely report that the lock is held.
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    self.stream.close()
                    raise
                if time.monotonic() >= deadline:
                    self.stream.close()
                    raise RuntimeError(self.refusal) from exc
                time.sleep(0.05)

    def __exit__(self, *args):
        if self.stream:
            if os.name == "nt":
                # Unlocked here and not left to the close: Windows gives no time by which it frees the lock
                # of a file that is closed while it is locked.
                import msvcrt
                self.stream.seek(0)
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
            self.stream.close()



if os.name == "nt":
    from ctypes import wintypes
    WIN = ctypes.WinDLL("kernel32", use_last_error=True)
    WIN.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    WIN.OpenProcess.restype = wintypes.HANDLE
    WIN.CloseHandle.argtypes = [wintypes.HANDLE]
    WIN.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    WIN.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    WIN.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    WIN.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    WIN.CreateJobObjectW.restype = wintypes.HANDLE
    WIN.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    WIN.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    WIN.GetCurrentProcess.restype = wintypes.HANDLE

    class _BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class _IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in
                    ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                     "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", _IoCounters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]



def windows_birth(handle):
    values = [wintypes.FILETIME() for _ in range(4)]
    if not WIN.GetProcessTimes(handle, *[ctypes.byref(v) for v in values]):
        raise ctypes.WinError(ctypes.get_last_error())
    return str((values[0].dwHighDateTime << 32) | values[0].dwLowDateTime)



def process_identity(pid):
    """PID plus OS creation identity. None means gone, never merely inaccessible."""
    if os.name == "nt":
        handle = WIN.OpenProcess(0x1000 | 0x100000, False, pid)
        if not handle:
            error = ctypes.get_last_error()
            if error == 87:  # ERROR_INVALID_PARAMETER: no such PID
                return None
            raise ctypes.WinError(error)
        try:
            if WIN.WaitForSingleObject(handle, 0) == 0:
                return None
            return {"pid": pid, "birth": windows_birth(handle)}
        finally:
            WIN.CloseHandle(handle)
    try:
        # As bytes: the name a process gave itself stands in this file and need not be text.
        fields = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
        if fields[0] == b"Z":
            return None
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        return {"pid": pid, "birth": boot + ":" + fields[19].decode()}
    except (FileNotFoundError, ProcessLookupError):
        # The process ended before its stat file was opened, or it was reaped between the open and the
        # read, which Linux answers with ESRCH. Either way it is gone.
        return None



def alive(identity):
    if not identity:
        return False
    try:
        return process_identity(identity["pid"]) == identity
    except PermissionError:
        # Every recorded process is a descendant that inherited the same privileges, so it can
        # always be opened. A refusal means a process of another account reused the PID. Mixing with
        # elevated runs can break this premise, which is why reference/operations.md asks operators to
        # use shells of one privilege level. If mixing becomes unavoidable, compare creation times from
        # the system process list instead.
        return False



def runner_alive(instance):
    """Check the identity of the latest runner recorded in runner/process.json."""
    receipt = Path(instance) / "runner/process.json"
    return receipt.exists() and alive(read_json(receipt)["process"])



def terminate_process(identity):
    """Verify creation identity on the same handle used to terminate the process."""
    if os.name == "nt":
        handle = WIN.OpenProcess(0x1000 | 0x100000 | 1, False, identity["pid"])
        if not handle:
            raise RuntimeError("Process no longer exists or cannot be opened")
        try:
            if windows_birth(handle) != identity["birth"]:
                raise RuntimeError("The PID now belongs to a different process. That process was not terminated.")
            if WIN.WaitForSingleObject(handle, 0) != 0:
                if not WIN.TerminateProcess(handle, 1):
                    error = ctypes.get_last_error()
                    # The handle was opened with the right to terminate, so access denied (5) is the system's
                    # answer for a process that is already ending: another caller terminated it first.
                    # kill-session and the session host both end a cancelled CLI (runner.main, ending.run_turn).
                    if error != 5:
                        raise ctypes.WinError(error)
        finally:
            WIN.CloseHandle(handle)
    else:
        # A pidfd keeps the identity stable between comparison and signal.
        fd = os.pidfd_open(identity["pid"])
        try:
            if not alive(identity):
                raise RuntimeError("The process identity could not be verified. The process was not terminated.")
            signal.pidfd_send_signal(fd, signal.SIGKILL)
        finally:
            os.close(fd)



def popen_options(detached=False, breakaway=False):
    """breakaway: on Windows, ask to start the process outside the caller's job, for shared
    infrastructure such as the Lean broker that must not end with one session. The request changes
    nothing for a caller outside any job, and a job that forbids leaving, as a session's does
    (contain_session_processes), refuses it with PermissionError."""
    if os.name == "nt":
        flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                 if detached else subprocess.CREATE_NO_WINDOW)
        if breakaway:
            flags |= 0x01000000  # CREATE_BREAKAWAY_FROM_JOB
        return {"creationflags": flags, "close_fds": True}
    return {"start_new_session": True, "close_fds": True}



def git_environment():
    """The environment in which the runtime runs Git on an instance's repository: the caller's without its GIT_
    variables. A caller's Git environment must not redirect the command to another repository."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(instance, *args):
    env = git_environment()
    # core.fsync=all: left to its default, Git does not send to the disk the loose objects, the index and the
    # reference that a commit writes. The runner saves, through to the disk, that a publication is done once
    # its commit is made, so after a loss of power the repository has to hold that commit whole.
    # commit.gpgsign=false: the commits here are the runtime's own, made under the name given below by a runner
    # that nobody attends, and the person who runs the instance has no key for that name. Where that person's
    # Git configuration signs every commit, Git would start the signing program for these commits as well,
    # which finds no key for that name and refuses the commit, or waits for a passphrase that nobody gives.
    # core.hooksPath: Git looks for its hooks in the folder named here, and nothing makes this one, so Git runs
    # no hook. The Git configuration of the person who runs the instance can name a folder of hooks for every
    # repository, or a template from which `git init` copies hooks into each new one. Such a hook checks that
    # person's own commits, their message or their files. One that refused a commit made here would end init,
    # or the runner at that publication and at every start after it.
    # core.safecrlf=false: the same person's Git configuration can convert line endings (core.autocrlf) and, with
    # core.safecrlf set to true, refuse to add a file whose line endings that conversion would not give back.
    # The runtime writes its files with line feeds alone, so Git would then refuse them at `git add`, which
    # would end init, or the runner at a publication and at every start after it. Only that refusal is switched
    # off here: the conversion stays as that person set it, so what a commit stores is the same as before.
    # core.longpaths=true: the files of an instance stand at paths that follow the names of declarations
    # (canon.name_path), and a name that says what a statement states is long. Left to its default, Git for
    # Windows takes no path of more than 260 characters, also where Windows itself allows one and the runtime
    # has written the file, so the `git add` of a publication would fail on such a file, which would end the
    # runner at that publication and at every start after it, or would leave the file out of the commit.
    # Only Git for Windows reads the setting.
    result = subprocess.run(
        ["git", "-C", str(instance), "-c", "user.name=do-math",
         "-c", "user.email=do-math@localhost", "-c", "core.fsync=all", "-c", "commit.gpgsign=false",
         "-c", "core.hooksPath=" + (Path(instance) / ".git" / "hooks-not-used").as_posix(),
         "-c", "core.safecrlf=false", "-c", "core.longpaths=true",
         "--literal-pathspecs", *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
        encoding="utf-8", errors="replace", **popen_options())
    if result.returncode:
        raise RuntimeError("Git: " + result.stderr.strip())
    return result.stdout.strip()


def first_commit(instance, commit="HEAD"):
    """The commit with which an instance began: the commit without a parent that `commit` descends from.

    runner.initialize makes exactly one such commit, so the history of an instance has one."""
    return git(instance, "rev-list", "--max-parents=0", commit).split()[0]



def lean_config(lean, sessions):
    """The broker configuration in force: the `lean` settings plus the values derived on this host.

    For a null memory budget, subtract min_free_memory_mb and 512 MiB per
    configured session slot from physical memory. Use at least 1024 MiB.
    A null thread budget defaults to twice the logical core count, with one
    core assumed if the OS reports no count (reference/lean-broker.md)."""
    config = {key: lean[key] for key in LEAN_DEFAULTS}
    total_mb = memory_status()[0] // (1024 * 1024)
    if config["memory_budget_mb"] is None:
        config["memory_budget_mb"] = max(
            1024, total_mb - lean["min_free_memory_mb"] - 512 * sessions)
    if config["cpu_threads_budget"] is None:
        config["cpu_threads_budget"] = 2 * (os.cpu_count() or 1)
    config["derived"] = {"total_memory_mb": total_mb, "logical_cores": os.cpu_count() or 1,
                         "max_sessions": sessions}
    return config



_SESSION_JOB = None


def contain_session_processes():
    """Put this host, and every process it or its descendants start, in one Windows job that the
    system terminates when the host exits.

    A session's computations often outlive the shell that started them (nohup, background jobs),
    and their parent link is then gone, so following the process tree at the end misses them.
    Job membership is inherited regardless, so the whole session ends with its host: after its
    last turn, through kill-session, or when the host itself dies. Turns do not end the host, so
    work a session waits on across turns keeps running. The job grants no breakaway, so nothing
    the session starts can leave it. A job that permits breakaway does not hold a session's
    computations: Git Bash asks to leave on every program it starts whenever its job permits that,
    so the job that once let the Lean broker leave let every computation run from the session's
    shell leave too. The Lean broker is therefore never started from inside a session
    (lean_broker.ensure_broker); the runner starts it outside every session's job.
    The paper command and the finalize pipeline call this for their own process as well, where paper.py and
    finalize.py are run as programs: the sessions such a command launches then end with the command, and so
    does the compile service of the pipeline, which the pipeline starts inside this job without the request
    to leave it (finalize.Run.ensure_broker).
    Returns a short status. The session host keeps it in the session folder (session_host) and the two
    commands do not read it; failure leaves the caller uncontained."""
    global _SESSION_JOB
    if os.name != "nt":
        return {"contained": False, "reason": "not windows"}
    if _SESSION_JOB is not None:
        return {"contained": True}  # one job per process; repeated in-process calls reuse it
    handle = WIN.CreateJobObjectW(None, None)
    if not handle:
        return {"contained": False, "reason": str(ctypes.WinError(ctypes.get_last_error()))}
    info = _ExtendedLimits()
    # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE alone: without JOB_OBJECT_LIMIT_BREAKAWAY_OK a request to
    # leave the job is refused, and Git Bash, which asks only where it is permitted, does not ask.
    info.BasicLimitInformation.LimitFlags = 0x2000
    if (not WIN.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info))
            or not WIN.AssignProcessToJobObject(handle, WIN.GetCurrentProcess())):
        error = ctypes.get_last_error()
        WIN.CloseHandle(handle)
        return {"contained": False, "reason": str(ctypes.WinError(error))}
    _SESSION_JOB = handle  # held until the host exits; the system's close then ends the job
    return {"contained": True}


def wait_for_go(folder, starter, *, abort=None):
    """Wait at a host's gate: True once the host's folder holds GO, False when the host is not to start.

    The runner starts a session host and the Lean broker a job host (lean_broker.job_host). Each records
    the host's identity durably and only then writes GO into the host's folder, so a host that its starter
    never recorded starts nothing, even if the starter dies while it spawns the host. The host is not to
    start when CANCEL appears first, or when the starter has died without writing GO. The starter can die
    right after it wrote GO, and the host outlives it, so a GO that appeared since the loop's test still
    opens the gate."""
    while not (folder / "GO").exists():
        if (folder / "CANCEL").exists() or (abort is not None and abort.exists()):
            return False
        if not alive(starter):
            return (folder / "GO").exists()
        time.sleep(0.1)
    return True


def session_host(session):
    """Supervise one logical session independently of the runner's lifetime.

    The runner durably records this host's identity BEFORE enabling its gate.
    An unrecorded host cannot start a CLI, even if its parent dies mid-spawn.
    """
    job = read_json(session / "launch.json")
    if not wait_for_go(session, job["runner"]):
        return 1
    write_json(session / "process-job.json", {**contain_session_processes(), "at": time.time()})
    from ending import supervise
    result = supervise(session, job)
    write_json(session / "exit.json", result)
    return 0



def _digest(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()



def _tree_entries(session, folder):
    """The folder `folder` of a session, a path below the session folder, and everything in it: archive name ->
    SHA-256 of each file, None for each directory. Links are refused, and so is a file that is no regular file."""
    def scan_error(error):
        raise error
    entries = {folder: None}
    for top, dirs, files in os.walk(session / folder, onerror=scan_error):
        dirs.sort()
        for is_file, names in ((False, dirs), (True, sorted(files))):
            for name in names:
                path = os.path.join(top, name)
                if os.path.islink(path) or os.path.isjunction(path):
                    raise ValueError(f"{folder}/ was not archived because it contains a link at {path}")
                arcname = Path(path).relative_to(session).as_posix()
                if not is_file:
                    entries[arcname] = None
                    continue
                # Opening a named pipe can block indefinitely if no writer is present.
                if not stat.S_ISREG(os.lstat(path).st_mode):
                    raise ValueError(f"The archiver skipped {folder}/ because {path} is not a regular file.")
                with open(path, "rb") as stream:
                    entries[arcname] = _digest(stream)
    return entries



def archive_store(instance):
    """The folder that holds, once for all sessions of an instance, files that repeat in their archived work/.

    Each file is kept as <first two digits>/<SHA-256>.xz. A work.tar.xz names the files it left here in its
    member SHARED_LIST, and `restore` in canon_tool.py puts them back. Nothing may remove a file from this
    folder while an archive names it. Repeats decides which files come here."""
    return Path(instance) / "runner/archive-store"



class Repeats:
    """Which files of a session's work/ repeat, so that the archives of an instance keep them once.

    Sessions copy the whole library into work/, so the same files stood in archive after archive. A file of
    SHARED_FILE_BYTES or more counts as a repeat if it stands twice in the session, is in the store already or
    was in an earlier archive (the list `seen`). Every other file stays in the archive of its own session."""

    def __init__(self, instance):
        self.store = archive_store(instance)
        self.seen_path = Path(instance) / "runner/archive-seen.txt"
        try:
            lines = self.seen_path.read_text(encoding="ascii", errors="replace").split()
        except FileNotFoundError:
            lines = []
        self.seen = {line for line in lines if len(line) == 64}  # a write cut short leaves a shorter line

    def large(self, session, entries):
        """The entries (name -> SHA-256, None for a directory) that are files of SHARED_FILE_BYTES or more."""
        return {name: digest for name, digest in entries.items()
                if digest and (session / name).stat().st_size >= SHARED_FILE_BYTES}

    def choose(self, session, entries):
        """The names of the files among `entries` that go to the store."""
        large = self.large(session, entries)
        digests = list(large.values())
        repeats = {}
        for name, digest in large.items():
            if digest not in repeats:
                repeats[digest] = (digest in self.seen or shared_file(self.store, digest).exists()
                                   or digests.count(digest) > 1)
        return [name for name, digest in large.items() if repeats[digest]]

    def remember(self, session, entries):
        """Add the larger files of an archive that is in place to the list `seen`."""
        new = set(self.large(session, entries).values()) - self.seen
        if new:
            with self.seen_path.open("a", encoding="ascii", newline="\n") as stream:
                stream.write("\n" + "\n".join(sorted(new)) + "\n")
            self.seen |= new



def shared_file(store, digest):
    return Path(store) / digest[:2] / (digest + ".xz")



def _keep_shared(store, stream, digest):
    """Keep the content of `stream` in the store under its digest. An intact file that is there already stays.
    A damaged one is replaced, since the content is at hand again.

    A content that turns out not to have this digest is not kept. The read-back of the archive then misses it,
    so the originals stay (_packed)."""
    target = shared_file(store, digest)
    if target.exists() and _shared_digest(store, digest) == digest:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f"{digest}.{os.getpid()}.part")
    found = hashlib.sha256()
    try:
        with part.open("wb") as raw:
            with lzma.open(raw, "wb", preset=ARCHIVE_PRESET) as packed:
                while chunk := stream.read(1024 * 1024):
                    found.update(chunk)
                    packed.write(chunk)
            raw.flush()
            os.fsync(raw.fileno())
        if found.hexdigest() == digest:
            replace_file(part, target)
    finally:
        part.unlink(missing_ok=True)



_READ_BACK = {}  # stored file -> its size and time when this process last found its content intact


def _shared_digest(store, digest):
    """The digest of what the store holds under `digest`. One process reads an unchanged file only once."""
    path = shared_file(store, digest)
    try:
        found = path.stat()
        stamp = (found.st_size, found.st_mtime_ns)
        if _READ_BACK.get(path) != stamp:
            with lzma.open(path, "rb") as stream:
                if _digest(stream) != digest:
                    return "damaged in the shared store"
            _READ_BACK[path] = stamp
    except FileNotFoundError:
        return "missing from the shared store"
    except (EOFError, lzma.LZMAError):
        return "damaged in the shared store"
    return digest



def _archive_entries(archive, store=None):
    entries = {}
    with tarfile.open(archive, "r|xz") as tar:
        for member in tar:
            if member.name == SHARED_LIST:
                for name, kept in json.load(tar.extractfile(member))["files"].items():
                    entries[name] = _shared_digest(store, kept["sha256"]) if store else "in the shared store"
                continue
            entries[member.name] = (_digest(tar.extractfile(member)) if member.isfile()
                                    else None if member.isdir() else "not a file or directory")
    return entries



def shared_list(files):
    """The member SHARED_LIST of an archive, as bytes. `files`: path -> SHA-256, size and time of change."""
    note = ("The files listed here are not in this archive. They stand once for all sessions in "
            "runner/archive-store/ of the instance. The restore command of runtime/canon_tool.py in the do-math "
            "skill recovers complete copies.")
    return json.dumps({"note": note, "files": files}, ensure_ascii=False, indent=1).encode("utf-8")



def remove_tree(path):
    """Remove a directory tree that its caller has finished with.

    Windows refuses to remove a read-only file or directory. Git creates its object files read-only,
    and shutil.copytree keeps the flag in its copy. No caller needs the tree it removes: it is, for example, a
    folder of a finished session whose files are in its verified archive, a staging copy of files that remain
    where they were copied from, a folder that the finalize pipeline made and makes again or has finished with,
    or the fixture of a test. The flag protects nothing there, so it is cleared where Windows refuses. Windows refuses
    in the same way a file or directory that another process holds for a moment, and the removal then waits
    for it as the removal of one file does (_retried)."""
    def clear_read_only(function, name, error):
        if os.name != "nt" or function not in (os.unlink, os.rmdir) or not isinstance(error, PermissionError):
            raise error
        os.chmod(name, stat.S_IWRITE)
        _retried(function, name)
    shutil.rmtree(path, onexc=clear_read_only)



def _packed(session, name, scan, repeats=None):
    """Whether the archive `name` of a session holds every entry intact; where there is no archive, it is written first.

    scan() returns the current contents of the session folder: archive name -> SHA-256 of a file, None for a
    directory. An existing archive is never overwritten. A new one is written beside its place, read back,
    and moved into its place only if it holds exactly the entries, so that no archive stands for files it
    does not hold. The caller removes the originals only when this returns True.

    With `repeats`, files that repeat go to the store and the archive lists them (Repeats). The read-back
    covers these files too: it reads each of them from the store."""
    store = repeats.store if repeats else None
    entries = scan()
    archive = session / name
    if archive.exists():
        stored = _archive_entries(archive, store)
        if scan() != entries:
            return False
    else:
        part = session / (name + ".part")
        try:
            # dereference: a file that stands under two names among the entries, a hard link, is written under
            # each name as a file with its content. Left to its default, tarfile writes the second name as a
            # link to the first; the read-back below then finds no file under that name, the archive never
            # holds exactly the entries, and the originals would stay unarchived at every pass.
            shared = {}
            for entry in repeats.choose(session, entries) if repeats else ():
                found = (session / entry).stat()
                with (session / entry).open("rb") as stream:
                    _keep_shared(store, stream, entries[entry])
                shared[entry] = {"sha256": entries[entry], "size": found.st_size, "mtime": found.st_mtime}
            with tarfile.open(part, "w:xz", preset=ARCHIVE_PRESET, dereference=True) as tar:
                if shared:
                    listed = shared_list(shared)
                    member = tarfile.TarInfo(SHARED_LIST)
                    member.size = len(listed)
                    tar.addfile(member, io.BytesIO(listed))
                for entry in entries:
                    if entry not in shared:
                        tar.add(session / entry, arcname=entry, recursive=False)
            stored = _archive_entries(part, store)
            if stored != entries or scan() != entries:
                return False
            # Flush the verified archive before replacing the originals.
            with part.open("rb+") as stream:
                os.fsync(stream.fileno())
            os.replace(part, archive)
            if repeats:
                repeats.remember(session, entries)
        finally:
            part.unlink(missing_ok=True)
    return all(stored.get(entry, "missing") == value for entry, value in entries.items())


def raise_priority():
    """Give this process the highest priority class that needs no administrator rights.

    The archiver frees the disk that running sessions fill, so it must not wait behind their computations."""
    if os.name == "nt":
        ctypes.WinDLL("kernel32").SetPriorityClass(wintypes.HANDLE(-1), 0x80)  # HIGH_PRIORITY_CLASS
        return
    try:
        os.nice(-10)
    except OSError:
        pass  # only a privileged process may go above the normal priority there


def archive_work(session, repeats=None):
    """Replace a finished session's work/ with work.tar.xz, verified file by file.

    With `repeats`, files that repeat go to the store that the sessions share (Repeats).

    work/ is removed only after every file in it is found intact in the archive.
    An existing archive is never overwritten: work/ left by an interrupted removal
    must already be inside it, otherwise both are kept and the mismatch is raised.
    """
    work = session / "work"
    if not work.is_dir():
        return False
    if work.is_symlink() or work.is_junction() or work.resolve().parent != session.resolve():
        raise ValueError('The archiver requires work/ to be a directory inside its session folder. '
                         'It cannot follow a link to that directory.')
    if not _packed(session, "work.tar.xz", lambda: _tree_entries(session, "work"), repeats):
        raise RuntimeError(f"work/ does not match work.tar.xz and its files in the shared store. "
                           f"The archiver kept the originals in {session}")
    remove_tree(work)
    return True


def turn_streams(session):
    """The CLI stream of each turn of a session: that of the first turn, cli.stdout.jsonl in the session folder,
    then those of the resumed turns in order, each in its turn's folder under turns/ (ending.turn_directory)."""
    resumed = (session / "turns").glob("*/cli.stdout.jsonl")
    return [session / "cli.stdout.jsonl", *sorted(resumed, key=lambda p: (len(p.parent.name), p.parent.name))]


def archive_raw(session):
    """Replace a finished session's raw conversation with raw.tar.xz, verified as archive_work verifies work/.

    The raw conversation is the CLI stream of each turn (turn_streams) and each copy of the CLI's own
    transcript, transcript-<id>.jsonl (retention.capture). The archive holds them under the paths they had
    in the session folder, which are the paths retention.json gives. This function leaves everything else
    where it is: conversation.md, the readable text drawn from them, retention.json, and the folder
    transcript-<id>/ that conversation.md points into, whose subagents/ archive_subagents packs.
    A file is removed only after it is found intact in the archive. An existing archive is never
    overwritten: a raw file left by an interrupted removal must already be inside it, otherwise both are
    kept and the mismatch is raised."""
    files = [path for path in (*turn_streams(session), *sorted(session.glob("transcript-*.jsonl")))
             if path.is_file()]
    if not files:
        return False
    def scan():
        entries = {}
        for path in files:
            with path.open("rb") as stream:
                entries[path.relative_to(session).as_posix()] = _digest(stream)
        return entries

    if not _packed(session, "raw.tar.xz", scan):
        raise RuntimeError(f"The raw conversation does not match raw.tar.xz. "
                           f"The archiver kept the originals in {session}")
    for path in files:
        remove_file(path)
    return True


def archive_subagents(session):
    """Archive Claude subagent conversations separately from the parent transcript.

    retention.capture copies the transcript's companion directory into the
    session. Archive each transcript-<id>/subagents/ tree under its original
    path. Leave the other files in place because conversation.md links to
    the tool outputs there.

    Verify subagents.tar.xz independently of raw.tar.xz so a failure in one
    need not prevent archiving the other. Reject links and junctions. After
    an interrupted removal, verify the remaining files against the existing
    archive and keep both copies if they differ."""
    folders = [path / "subagents" for path in sorted(session.glob("transcript-*")) if (path / "subagents").is_dir()]
    if not folders:
        return False
    def scan():
        entries = {}
        for folder in folders:
            if any(path.is_symlink() or path.is_junction() for path in (folder, folder.parent)):
                raise ValueError(f"The archiver cannot follow a path through a link. It skipped {folder}")
            entries.update(_tree_entries(session, folder.relative_to(session).as_posix()))
        return entries

    if not _packed(session, "subagents.tar.xz", scan):
        raise RuntimeError(f"The set of subagent transcripts does not match subagents.tar.xz. "
                           f"The archiver kept the originals in {session}")
    for folder in folders:
        remove_tree(folder)
    return True
