"""process-janitor: end a small, fixed set of leftover processes that pile up on a Windows computer where
many Claude Code and do-math sessions run, and keep a log of what it ended and what it saw.

The program is in this folder, and everything it keeps is in the folder data/ beside it: the log, the
readings of the last pass and the settings. data/ is ignored by Git (the repository's .gitignore).
README.md describes the rules, the setup and the settings.

How it works
  * A pass reads the system's table of processes once: for every process its id, its parent's id, its
    name, when it started, the processor time it has used and its private memory. For the few program
    names that a rule reads further, it also reads the command line and the path of the program.
  * "The parent has exited" means that no process has the parent's id, or that the process with that id
    started after the child, so the id has been given to another process since.
  * A rule names one kind of leftover and states every condition under which it is ended. A process is
    ended only by a rule; whatever no rule names is left alone. The rules are in decide().
  * Before a process is ended it is opened again and must still have the start time and the name that
    the table gave. The process is ended through that same handle, so an id that was given to another
    process in between is never ended.
  * Some things are only written to the log: background programs that were switched off and run again,
    the five largest processes when memory is nearly used up, and how many shells of the Claude Code
    Bash tool look orphaned and idle.
  * Whether a process has been idle is judged from one pass to the next: its processor time must not
    have moved since the pass before. data/state.json carries those readings.

A pass takes about a tenth of a second of processor time and nothing stays running between passes. The
scheduled task that `install` registers makes a pass every 30 minutes.

Commands: run, status, install, uninstall.
"""

import argparse
import contextlib
import ctypes
from ctypes import wintypes
import json
import msvcrt
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'                      # everything the program keeps; ignored by Git
TASK = 'ProcessJanitor'
INTERVAL_MINUTES = 30                     # how often the scheduled task makes a pass
LOG_BYTES = 512 * 1024                    # the log is moved to janitor.log.1 once it is this large
DEFAULTS = {
    'helper_min_age_minutes': 15,         # a console helper of Git Bash whose shell has ended
    'statusline_min_age_minutes': 30,     # a status-line script of Claude Code whose session has ended
    'timeout_grace_seconds': 120,         # how far past its own limit a `timeout` wrapper must be
    'telemetry_min_age_minutes': 10,      # the telemetry uploader that a Visual C++ build leaves
    'crawler_min_age_minutes': 60,        # a find, du or recursive grep whose shell has ended
    'test_helper_min_age_minutes': 30,    # a stub or broker that a do-math test left under the temp folder
    'shell_min_age_minutes': 60,          # an orphaned, idle shell of the Bash tool (counted, never ended)
    'idle_proof_minutes': 20,             # the pass before must be at least this old to show idleness
    'low_available_mb': 800,              # below this much available memory the largest processes are logged
    'high_commit_percent': 85,            # at this share of the commit limit as well
    # Background programs that were switched off on this computer. Seeing one is logged, nothing more.
    'watch_apps': ['OneDrive.exe', 'OneDrive.Sync.Service.exe', 'Widgets.exe', 'WidgetService.exe',
                   'PhoneExperienceHost.exe', 'AdobeNotificationClient.exe'],
}
# The program names whose command line and path a rule reads.
DETAILED = frozenset({'timeout.exe', 'bash.exe', 'sh.exe', 'python.exe', 'pythonw.exe', 'find.exe', 'du.exe',
                      'grep.exe'})
CONSOLE_HOST = 'conhost.exe'
STATUS_LINE = re.compile(r'statusline-command\.py', re.IGNORECASE)
BASH_TOOL_SHELL = re.compile(r'shell-snapshots\\+snapshot-bash-', re.IGNORECASE)
GIT_TOOLS = re.compile(r'\\(Git|msys64)\\usr\\bin\\', re.IGNORECASE)
RECURSIVE_GREP = re.compile(r'\s(-[A-Za-z]*[rR][A-Za-z]*|--recursive|--dereference-recursive)(\s|$)')
TEST_RUN = re.compile(r'-m\s+unittest|pytest', re.IGNORECASE)
# Git Bash's timeout: `timeout [options] DURATION command ...`. The timeout of Windows (`timeout /t 5`)
# does not match.
TIMEOUT = re.compile(r'timeout(?:\.exe)?"?\s+(?:(?:-k|-s)\s+\S+\s+|--[a-z-]+(?:=\S+)?\s+)*'
                     r'(\d+(?:\.\d+)?)([smhd]?)\s+\S', re.IGNORECASE)
UNIT_SECONDS = {'': 1, 's': 1, 'm': 60, 'h': 3600, 'd': 86400}
FILETIME_UNIX = 11_644_473_600            # seconds from 1601, where Windows counts from, to 1970
TICKS = 10_000_000                        # Windows counts time in tenths of a microsecond


class Process:
    """One row of the system's table. `created` and `cpu` are in Windows ticks (`created` counted from
    1601, 0 where the system gave none); `private` is in bytes. `command` has `/` written as `\\`."""
    __slots__ = ('pid', 'parent', 'name', 'created', 'cpu', 'private', 'command', 'path')

    def __init__(self, pid, parent, name, created, cpu=0, private=0, command='', path=''):
        self.pid, self.parent, self.name, self.created = pid, parent, name, created
        self.cpu, self.private, self.command, self.path = cpu, private, command.replace('/', '\\'), path

    def key(self):
        return f'{self.pid}|{self.created}'


class Decision:
    """What one pass decides: the processes to end, each with the rule that names it and a detail for the
    log; the number of orphaned idle shells; the watched programs that run; and the processor times to
    compare on the next pass."""

    def __init__(self):
        self.candidates, self.idle_shells, self.returned, self.readings = [], 0, [], {}


# ---------------------------------------------------------------- the rules

def decide(processes, now, previous, settings, temp):
    """The rules. `now` is in seconds since 1970; `previous` is the state the pass before left, or None;
    `temp` is the temp folder, under which a test's stubs and brokers work.

    Every rule asks that the parent has exited and that the process is old enough; what each asks
    beyond that is written at the rule. A process that no rule names is not in the result."""
    by_pid = {process.pid: process for process in processes}
    children = {}
    for process in processes:
        children.setdefault(process.parent, []).append(process)
    now_ticks = int((now + FILETIME_UNIX) * TICKS)
    result = Decision()

    def orphaned(process):
        parent = by_pid.get(process.parent)
        return parent is None or bool(parent.created and process.created and parent.created > process.created)

    def childless(process):
        """No child but a console host. A process that started before this one cannot be its child: it
        carries the id of an earlier process as its parent."""
        return all(child.name.lower() == CONSOLE_HOST for child in children.get(process.pid, ())
                   if not (process.created and child.created and child.created < process.created))

    def old(process, seconds):
        return bool(process.created) and now_ticks - process.created >= seconds * TICKS

    idle_provable = previous is not None and now - previous['time'] >= settings['idle_proof_minutes'] * 60
    earlier = previous['cpu'] if previous is not None else {}

    def idle(process):
        """The processor time has not moved since the pass before."""
        result.readings[process.key()] = process.cpu
        return idle_provable and earlier.get(process.key()) == process.cpu

    test_running = any(TEST_RUN.search(process.command) for process in processes)
    folder = re.escape(str(temp).replace('/', '\\').rstrip('\\'))
    broker = re.compile(r'lean_broker\.py"?\s+serve\s+"?' + folder + r'\\', re.IGNORECASE)
    stub = re.compile(r'\\tests\\test_\w+\.py"?\s+session\s+"?' + folder + r'\\', re.IGNORECASE)

    for process in processes:
        program = process.name.lower()
        if program == 'cygwin-console-helper.exe':
            # A helper of Git Bash with a console host of its own. Another process of the same exited
            # parent is a program of that shell that still runs, and may be using the helper's console.
            alone = all(other.pid == process.pid for other in children.get(process.parent, ()))
            if orphaned(process) and alone and childless(process) and old(process, settings['helper_min_age_minutes'] * 60):
                result.candidates.append(('helper', process, ''))
        elif program == 'vctip.exe':
            if orphaned(process) and old(process, settings['telemetry_min_age_minutes'] * 60):
                result.candidates.append(('telemetry', process, ''))
        elif program == 'timeout.exe':
            # The command it was to stop has ended (no child is left) and its own limit has passed.
            found = TIMEOUT.search(process.command)
            if found and orphaned(process) and childless(process):
                limit = float(found.group(1)) * UNIT_SECONDS[found.group(2).lower()]
                if old(process, limit + settings['timeout_grace_seconds']):
                    result.candidates.append(('timeout', process, f'limit {limit:,.0f}s'))
        elif program in ('find.exe', 'du.exe', 'grep.exe'):
            # Only the tools of Git Bash, and grep only where it walks a tree of folders: a grep that
            # filters a pipe is left alone.
            walks = program != 'grep.exe' or RECURSIVE_GREP.search(process.command)
            if (walks and GIT_TOOLS.search(process.path or process.command) and orphaned(process)
                    and childless(process) and old(process, settings['crawler_min_age_minutes'] * 60)):
                result.candidates.append(('crawler', process, ''))
        elif program in ('bash.exe', 'sh.exe'):
            # Counted, never ended. Windows does not list the children of a Git Bash shell reliably: a
            # shell that drives a loop of long jobs looks parentless, childless and idle while a job runs.
            if BASH_TOOL_SHELL.search(process.command) and orphaned(process) and childless(process):
                if idle(process) and old(process, settings['shell_min_age_minutes'] * 60):
                    result.idle_shells += 1
        elif program in ('python.exe', 'pythonw.exe') and process.command:
            if STATUS_LINE.search(process.command):
                # It waits for input that the session which started it will never send.
                if orphaned(process) and old(process, settings['statusline_min_age_minutes'] * 60):
                    result.candidates.append(('statusline', process, ''))
            elif (broker.search(process.command) or stub.search(process.command)) and orphaned(process) and childless(process):
                # It must have been idle since the pass before, and no test may be running now.
                if idle(process) and not test_running and old(process, settings['test_helper_min_age_minutes'] * 60):
                    result.candidates.append(('testhelper', process, ''))

    watched = {app.lower(): app for app in settings['watch_apps']}
    result.returned = sorted({watched[process.name.lower()].removesuffix('.exe') for process in processes
                              if process.name.lower() in watched})
    return result


# ---------------------------------------------------------------- Windows

class _Text(ctypes.Structure):            # UNICODE_STRING
    _fields_ = [('Length', wintypes.USHORT), ('MaximumLength', wintypes.USHORT), ('Buffer', ctypes.c_void_p)]


class _Row(ctypes.Structure):             # SYSTEM_PROCESS_INFORMATION, as far as this program reads it
    _fields_ = [('NextEntryOffset', wintypes.ULONG), ('NumberOfThreads', wintypes.ULONG),
                ('WorkingSetPrivateSize', ctypes.c_longlong), ('HardFaultCount', wintypes.ULONG),
                ('NumberOfThreadsHighWatermark', wintypes.ULONG), ('CycleTime', ctypes.c_ulonglong),
                ('CreateTime', ctypes.c_longlong), ('UserTime', ctypes.c_longlong), ('KernelTime', ctypes.c_longlong),
                ('ImageName', _Text), ('BasePriority', wintypes.LONG),
                ('UniqueProcessId', ctypes.c_void_p), ('InheritedFromUniqueProcessId', ctypes.c_void_p),
                ('HandleCount', wintypes.ULONG), ('SessionId', wintypes.ULONG), ('UniqueProcessKey', ctypes.c_void_p),
                ('PeakVirtualSize', ctypes.c_size_t), ('VirtualSize', ctypes.c_size_t),
                ('PageFaultCount', wintypes.ULONG), ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t), ('PrivatePageCount', ctypes.c_size_t)]


class _Memory(ctypes.Structure):          # MEMORYSTATUSEX
    _fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD)] + [
        (field, ctypes.c_ulonglong) for field in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile',
                                                  'ullTotalVirtual', 'ullAvailVirtual', 'ullAvailExtendedVirtual')]


class Windows:
    """The system as a pass uses it: the table of processes, the end of one process, and the memory."""
    QUERY, TERMINATE = 0x1000, 0x0001     # PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_TERMINATE

    def __init__(self):
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.nt = ctypes.WinDLL('ntdll')
        handle, pointer = wintypes.HANDLE, ctypes.POINTER
        self.kernel.OpenProcess.restype, self.kernel.OpenProcess.argtypes = handle, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel.CloseHandle.argtypes = [handle]
        self.kernel.GetProcessTimes.argtypes = [handle] + [pointer(wintypes.FILETIME)] * 4
        self.kernel.QueryFullProcessImageNameW.argtypes = [handle, wintypes.DWORD, wintypes.LPWSTR, pointer(wintypes.DWORD)]
        self.kernel.TerminateProcess.argtypes = [handle, wintypes.UINT]
        self.kernel.GlobalMemoryStatusEx.argtypes = [pointer(_Memory)]
        self.kernel.SetErrorMode.argtypes = [wintypes.UINT]
        self.nt.NtQuerySystemInformation.restype = wintypes.LONG
        self.nt.NtQuerySystemInformation.argtypes = [wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, pointer(wintypes.ULONG)]
        self.nt.NtQueryInformationProcess.restype = wintypes.LONG
        self.nt.NtQueryInformationProcess.argtypes = [handle, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, pointer(wintypes.ULONG)]
        self.kernel.SetErrorMode(0x8003)  # this process never shows an error dialog

    def processes(self):
        """Every process, with the command line and the path filled in for the names in DETAILED."""
        size = wintypes.ULONG(1 << 20)
        while True:
            buffer = ctypes.create_string_buffer(size.value)
            status = self.nt.NtQuerySystemInformation(5, buffer, size, ctypes.byref(size))    # SystemProcessInformation
            if status == 0:
                break
            if status & 0xFFFFFFFF != 0xC0000004:                                             # the buffer was too small
                raise OSError(f'the processes could not be listed (status {status & 0xFFFFFFFF:#x})')
            size = wintypes.ULONG(size.value + (1 << 16))
        table, offset = [], 0
        while True:
            row = _Row.from_buffer(buffer, offset)
            pid = row.UniqueProcessId or 0
            image = ctypes.wstring_at(row.ImageName.Buffer, row.ImageName.Length // 2) if row.ImageName.Buffer else ''
            table.append(Process(pid, row.InheritedFromUniqueProcessId or 0, image or ('System Idle Process' if pid == 0 else ''),
                                 row.CreateTime, row.UserTime + row.KernelTime, row.PrivatePageCount))
            if not row.NextEntryOffset:
                break
            offset += row.NextEntryOffset
        for process in table:
            if process.name.lower() in DETAILED:
                process.command, process.path = self.details(process)
        return table

    def _open(self, process, access):
        """A handle to the process that the row describes, or None where that process is gone: where no
        process has its id, or the one that has it started at another time."""
        handle = self.kernel.OpenProcess(access | self.QUERY, False, process.pid)
        if not handle:
            if ctypes.get_last_error() == 87:                                                 # no process has this id
                return None
            raise ctypes.WinError(ctypes.get_last_error())
        times = [wintypes.FILETIME() for _ in range(4)]
        same = self.kernel.GetProcessTimes(handle, *map(ctypes.byref, times)) and (
            times[0].dwHighDateTime << 32 | times[0].dwLowDateTime) == process.created
        if not same:
            self.kernel.CloseHandle(handle)
            return None
        return handle

    def _path(self, handle):
        size = wintypes.DWORD(32768)
        text = ctypes.create_unicode_buffer(size.value)
        return text.value if self.kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ''

    def details(self, process):
        """The command line (with `/` written as `\\`) and the path of the program; empty where the system
        does not let this user read them."""
        try:
            handle = self._open(process, 0)
        except OSError:
            return '', ''
        if handle is None:
            return '', ''
        try:
            size, command = wintypes.ULONG(0), ''
            self.nt.NtQueryInformationProcess(handle, 60, None, 0, ctypes.byref(size))        # ProcessCommandLineInformation
            if size.value:
                buffer = ctypes.create_string_buffer(size.value)
                if self.nt.NtQueryInformationProcess(handle, 60, buffer, size, ctypes.byref(size)) == 0:
                    text = _Text.from_buffer(buffer)
                    command = ctypes.wstring_at(text.Buffer, text.Length // 2) if text.Buffer else ''
            return command.replace('/', '\\'), self._path(handle)
        finally:
            self.kernel.CloseHandle(handle)

    def end(self, process):
        """End the process that the row describes. True where it was ended, False where it is already gone
        or its id now belongs to another process; an error where the system refuses."""
        handle = self._open(process, self.TERMINATE)
        if handle is None:
            return False
        try:
            # A process that has ended can still be opened while another process holds a handle to it.
            # The system gives no path for it, so it fails this comparison as well.
            if Path(self._path(handle)).name.lower() != process.name.lower():
                return False
            if not self.kernel.TerminateProcess(handle, 1):
                raise ctypes.WinError(ctypes.get_last_error())
            return True
        finally:
            self.kernel.CloseHandle(handle)

    def memory(self):
        """The available physical memory in megabytes, and the committed share of the commit limit in percent."""
        status = _Memory(dwLength=ctypes.sizeof(_Memory))
        if not self.kernel.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise ctypes.WinError(ctypes.get_last_error())
        used = status.ullTotalPageFile - status.ullAvailPageFile
        return status.ullAvailPhys >> 20, round(100 * used / status.ullTotalPageFile) if status.ullTotalPageFile else 0


# ---------------------------------------------------------------- files

def read_json(path):
    """The JSON value of a file, or None where the file does not exist."""
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None


def write_text(path, text):
    """Replace a file with a text in one step, so no reader ever sees half of it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(text, encoding='utf-8')
    os.replace(temp, path)


def load_config(root, overrides=None):
    config = json.loads(json.dumps(DEFAULTS))
    for source in (read_json(Path(root) / 'config.json') or {}, overrides or {}):
        for key, value in source.items():
            if key not in config:
                raise ValueError(f'unknown setting: {key}')
            config[key] = value
    return config


def append_log(root, lines):
    """Add lines to the log. A log that has grown past LOG_BYTES becomes janitor.log.1 first."""
    path = Path(root) / 'janitor.log'
    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        if path.stat().st_size > LOG_BYTES:
            os.replace(path, path.with_name(path.name + '.1'))
    with open(path, 'a', encoding='utf-8', newline='\n') as out:
        out.writelines(line + '\n' for line in lines)


class FileLock:
    """A lock that the operating system releases when the process ends, however it ends."""

    def __init__(self, path):
        self.path, self.handle = Path(path), None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, 'a+b')
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def release(self):
        if self.handle is not None:
            with contextlib.suppress(OSError):
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
            self.handle = None


# ---------------------------------------------------------------- a pass

def stamp(now):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))


def run_pass(root, system=None, dry_run=False, clock=time.time, temp=None):
    """One pass over the folder `root`: read the table, decide, end what the rules name, and write the log
    and the state. Returns the lines it added to the log. A dry run ends nothing and leaves the state as
    it is."""
    settings = load_config(root)
    system = system or Windows()
    now = clock()
    when = stamp(now)
    processes = system.processes()
    previous = read_json(Path(root) / 'state.json')
    decision = decide(processes, now, previous, settings, temp or os.environ.get('TMP') or os.environ.get('TEMP') or '')
    now_ticks = int((now + FILETIME_UNIX) * TICKS)
    lines, counts = [], {}
    for rule, process, detail in decision.candidates:
        minutes = (now_ticks - process.created) / TICKS / 60
        what = f'{rule} pid {process.pid} ({process.name}, {minutes:,.0f} min old{", " + detail if detail else ""})'
        try:
            if dry_run:
                lines.append(f'{when}  would kill  {what}')
            elif system.end(process):
                lines.append(f'{when}  killed  {what}')
            else:
                continue                  # already gone, or the id now belongs to another process
            counts[rule] = counts.get(rule, 0) + 1
        except OSError as error:
            lines.append(f'{when}  FAILED  {what}: {error}')
    available, commit = system.memory()
    summary = ' '.join(f'{rule}={count}' for rule, count in sorted(counts.items())) or 'nothing'
    seen = (f'  returned-apps=[{",".join(decision.returned)}]' if decision.returned else '') + (
        f'  idle-shells={decision.idle_shells}' if decision.idle_shells else '')
    lines.append(f'{when}  run  procs={len(processes)} avail={available}MB commit={commit}%  '
                 f'{"would kill" if dry_run else "killed"}: {summary}{seen}')
    if available < settings['low_available_mb'] or commit >= settings['high_commit_percent']:
        for process in sorted(processes, key=lambda entry: entry.private, reverse=True)[:5]:
            command = process.command or system.details(process)[0]
            lines.append(f'{when}  low-memory  pid {process.pid} {process.name} {process.private >> 20} MB | {command[-140:]}')
    append_log(root, lines)
    if not dry_run:
        write_text(Path(root) / 'state.json', json.dumps({'time': now, 'cpu': decision.readings}))
    return lines


# ---------------------------------------------------------------- commands

def say(text):
    if sys.stdout is not None:            # there is none under pythonw
        print(text)


def command_run(arguments):
    lock = FileLock(DATA / 'run.lock')
    if not lock.acquire():
        say('a pass is already running')
        return 0
    try:
        for line in run_pass(DATA, dry_run=arguments.dry_run):
            say(line)
        return 0
    except Exception as error:            # the log must say why a pass made no run line
        with contextlib.suppress(OSError):
            append_log(DATA, [f'{stamp(time.time())}  ERROR  {type(error).__name__}: {error}'])
        say(f'the pass failed: {error}')
        return 1
    finally:
        lock.release()


def powershell(script):
    import subprocess
    return subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                          capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)


def command_status(arguments):
    """The state of the scheduled task, and what the log says of the last day."""
    done = powershell(f"$task = Get-ScheduledTask -TaskName '{TASK}' -ErrorAction SilentlyContinue; "
                      "if (-not $task) { 'not installed' } else { $info = $task | Get-ScheduledTaskInfo; "
                      "'{0}, last pass {1:yyyy-MM-dd HH:mm} (result {2}), next {3:HH:mm}' -f "
                      "$task.State, $info.LastRunTime, $info.LastTaskResult, $info.NextRunTime }")
    print('scheduled task:', done.stdout.strip() or done.stderr.strip()[-300:])
    lines = []
    for name in ('janitor.log.1', 'janitor.log'):
        with contextlib.suppress(FileNotFoundError):
            lines += (DATA / name).read_text(encoding='utf-8', errors='replace').splitlines()
    since = stamp(time.time() - 86400)
    recent = [line for line in lines if line[:19] >= since]
    ended = {}
    for line in recent:
        parts = line.split('  ')
        if len(parts) > 2 and parts[1] == 'killed':
            ended[parts[2].split()[0]] = ended.get(parts[2].split()[0], 0) + 1
    passes = [line for line in recent if '  run  ' in line]
    print(f'last 24 hours: {len(passes)} passes, ended '
          + (', '.join(f'{rule} {count}' for rule, count in sorted(ended.items())) or 'nothing'))
    for kind in ('FAILED', 'ERROR', 'low-memory'):
        count = sum(1 for line in recent if f'  {kind}  ' in line)
        if count:
            print(f'  {kind} lines: {count}')
    if passes:
        print('last pass:', passes[-1])
    return 0


def command_install(arguments):
    """Register a task of the current user that makes a pass every INTERVAL_MINUTES, and make one now.
    A task of that name that exists is replaced. A pass that starts while one runs ends at once (run.lock)."""
    python = Path(sys.executable).with_name('pythonw.exe')
    if not python.exists():
        python = Path(sys.executable)
    # Priority 4 is the normal priority. A task's default, 7, is below normal, and on a computer whose
    # processors are all busy a pass at that priority waits a long time for its tenth of a second.
    script = f"""
$ErrorActionPreference = 'Stop'
$action = New-ScheduledTaskAction -Execute '{python}' -Argument '"{Path(__file__).resolve()}" run' -WorkingDirectory '{ROOT}'
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -Priority 4
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes {INTERVAL_MINUTES})
Register-ScheduledTask -TaskName '{TASK}' -Action $action -Trigger $repeat -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName '{TASK}'
"""
    done = powershell(script)
    if done.returncode != 0:
        raise SystemExit('could not register the task: ' + done.stderr.strip()[-600:])
    print(f'installed the scheduled task "{TASK}" (a pass every {INTERVAL_MINUTES} minutes) and started a pass')
    return 0


def command_uninstall(arguments):
    done = powershell(f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false")
    if done.returncode != 0:
        raise SystemExit('could not remove the task: ' + done.stderr.strip()[-600:])
    print(f'removed the scheduled task "{TASK}"')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='janitor.py', description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='make one pass')
    run.add_argument('--dry-run', action='store_true', help='log what a pass would end, and end nothing')
    commands.add_parser('status', help='show the scheduled task and what the log says of the last day')
    commands.add_parser('install', help='make a pass every 30 minutes')
    commands.add_parser('uninstall', help='remove the scheduled task')
    arguments = parser.parse_args(argv)
    return globals()['command_' + arguments.command](arguments)


if __name__ == '__main__':
    sys.exit(main())
