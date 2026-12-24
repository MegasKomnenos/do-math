"""claude-rotate: keep several Claude accounts' 5-hour windows running, and move the live Claude Code
login to another account before the one in use reaches a usage limit.

The program is in this folder, and everything it keeps is in the folder data/ beside it: the tokens, the
state, the log, a saved login and the settings. data/ holds the secrets of the accounts and is ignored
by Git (the repository's .gitignore). README.md describes the setup and the settings.

How it works
  * data/tokens.txt holds one token per line, each made with `claude setup-token` while signed in to one
    account. Such a token is a single string that is valid for a year and is never renewed. Any number
    of lines; the file is read again on every pass.
  * The live login is <live_dir>/.credentials.json (default ~/.claude), the file every Claude Code
    session on this computer reads, running sessions included. The account whose token is there is the
    active account.
  * A usage check is one tiny Haiku request made with the `claude` CLI under one token. Its output carries
    the account-wide usage of every limit window and when each resets. The same request is what starts
    an account's next 5-hour window, so a check is scheduled just after each window's reset. The windows
    of an account are the ones it reports: an account of a plan without a 5-hour limit reports the week
    alone, and only the week decides when it is left and entered.
  * When the active account reaches a threshold, the token of an account with room is written into the
    live login. Only the `claudeAiOauth` part of that file is replaced; everything else in it is kept.
  * Which account that is follows one order (`rank`): accounts with a 5-hour limit first, then the sooner
    reset, then the more usage remaining.
  * When the week of the active account resets, the same order is applied once, with the active account
    in it: the live login moves only where another account with room comes first. Otherwise, while the
    active account is below its thresholds, no other account displaces it.
  * A live login that is not one of the tokens (an ordinary /login) is watched like an account and is
    left in place until one of these two moments. It is then saved to saved-login.json and replaced by a
    token; `restore-login` puts it back.
  * When every account is at its limit, the live login stays where it is. Each account is checked again
    just after its limit resets, and the first that has room becomes the live login.
  * Whenever the live login has usage again (after a switch, or when the account in use has reset), every
    running do-math runner is told so with its own `unblock` command, so that it does not wait out the
    block that a refused session left. This is the one thing here that knows of do-math.

Everything known about each token is kept in state.json, under a short id made from the token. Tokens
are never written to the state or the log. data/status.txt shows the same in words, for the operator to
open: each account's usage as last checked and the last switches. It is rewritten on every pass.

Commands: run, status, switch <name>, check <name>, restore-login, install, uninstall.
"""

import argparse
from collections import namedtuple
import contextlib
import hashlib
import json
import logging
import logging.handlers
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'                      # everything the program keeps; ignored by Git
DEFAULT_LIVE = Path.home() / '.claude'
TASK = 'ClaudeRotate'
PROMPT = 'Reply with the single word ok.'
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.@-]{0,47}$')
TOKEN = re.compile(r'sk-ant-oat\d{2}-[A-Za-z0-9_-]{20,}')
LOGIN = 'login'                           # the key and name of a live login that is not a listed token
LOGIN_ERROR = re.compile(r'/login|not logged in|authenticat|unauthori[sz]ed|\b401\b|oauth|invalid api key|revoked',
                         re.IGNORECASE)
TEMPLATE = """\
# One Claude token per line. To get one, run this while signed in to that account:
#     claude setup-token
# A name before the token is optional:
#     work = sk-ant-oat01-...
# Lines that start with # are ignored. Add or remove lines at any time; the watcher reads this file again
# on every pass.
"""
DEFAULTS = {
    'live_dir': str(DEFAULT_LIVE),
    'claude': None,                       # path of the CLI, or a list (command and leading arguments)
    'model': 'haiku',
    # Leave the active account when a window's used share reaches this.
    'switch_at': {'five_hour': 0.98, 'seven_day': 0.99},
    # Move only to an account whose every window is below this.
    'enter_below': {'five_hour': 0.85, 'seven_day': 0.96},
    # When no account is below enter_below, stay until the active one is this full (or refused), then
    # move to whichever account still has the most room.
    'hard_limit': 0.99,
    'active_poll_seconds': [5, 30],       # shortest and longest wait between checks of the active account
    'idle_poll_seconds': 300,             # wait between checks of an account that is not in use
    'reset_margin_seconds': 20,           # how long after a window's reset the next check is sent
    'min_dwell_seconds': 120,             # shortest stay on an account that is not refused
    'probe_timeout_seconds': 90,
    # How often to try to tell the running do-math runners that the live login has usage again: -1 tries until
    # it succeeds, 0 never tries, and any other number is the most tries made after one switch or reset.
    'unblock_tries': -1,
    'process_list_timeout_seconds': 300,  # how long the search for those runners may take
}
Account = namedtuple('Account', 'key name token')
log = logging.getLogger('claude-rotate')


# ---------------------------------------------------------------- files

def read_json(path):
    """The JSON value of a file, or None where the file does not exist. A file that another process is
    rewriting is read again; one that stays unreadable raises."""
    last = None
    for attempt in range(10):
        try:
            return json.loads(Path(path).read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        except (PermissionError, ValueError) as error:
            last = error
            time.sleep(0.05 * (attempt + 1))
    raise OSError(f'cannot read {path}: {last}')


def write_text(path, text, tries=60):
    """Replace a file with a text in one step, so no reader ever sees half of it. While another process
    has the file open the replacement is tried again, `tries` times, a twentieth of a second apart."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name + '.', suffix='.tmp')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        for attempt in range(tries):
            try:
                os.replace(temp, path)
                return
            except PermissionError:      # another process has the file open for a moment
                time.sleep(0.05)
        os.replace(temp, path)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temp)


def write_json(path, value):
    write_text(path, json.dumps(value, indent=2))


class FileLock:
    """A lock that the operating system releases when the process ends, however it ends."""

    def __init__(self, path):
        self.path, self.handle = Path(path), None

    def acquire(self, timeout=0.0):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, 'a+b')
        deadline = time.monotonic() + timeout
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                self.handle = handle
                return True
            except OSError:
                if time.monotonic() >= deadline:
                    handle.close()
                    return False
                time.sleep(0.1)

    def release(self):
        if self.handle is not None:
            with contextlib.suppress(OSError):
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
            self.handle = None


def load_config(root, overrides=None):
    config = json.loads(json.dumps(DEFAULTS))
    for source in (read_json(Path(root) / 'config.json') or {}, overrides or {}):
        for key, value in source.items():
            if key not in config:
                raise ValueError(f'unknown setting: {key}')
            if isinstance(config[key], dict):
                config[key].update(value)
            else:
                config[key] = value
    return config


def read_tokens(path):
    """The accounts of the token file, in its order, and what is wrong with any line. A token is never
    quoted in a problem. An account's key is a short id made from its token, so everything recorded
    about a token stays with it when its line moves or is renamed."""
    accounts, problems, seen, names = [], [], set(), set()
    try:
        text = Path(path).read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        return accounts, problems
    for index, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        match = TOKEN.search(line)
        if match is None:
            problems.append(f'tokens.txt line {index} holds no Claude subscription token'
                            + (' (that is an API key; a token from `claude setup-token` starts with sk-ant-oat)'
                               if 'sk-ant-api' in line else ''))
            continue
        token = match.group(0)
        key = hashlib.sha256(token.encode()).hexdigest()[:12]
        if key in seen:
            problems.append(f'tokens.txt line {index} repeats an earlier token')
            continue
        seen.add(key)
        name = line[:match.start()].rstrip().rstrip('=:').strip().strip('"\'')
        if not NAME.match(name) or name.lower() == LOGIN or name in names:
            if name:
                problems.append(f'tokens.txt line {index}: the name cannot be used (letters, digits, . _ @ -; '
                                f'not "{LOGIN}"; not a name used above), so the token is called acct-{key[:4]}')
            name = f'acct-{key[:4]}'
        names.add(name)
        accounts.append(Account(key, name, token))
    return accounts, problems


# ---------------------------------------------------------------- readings

def number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _window(utilization, resets_at, status, now):
    reset = number(resets_at)
    if reset is not None and reset > 1e11:    # milliseconds
        reset /= 1000
    used = number(utilization)
    if status == 'rejected':
        used = 1.0
        if reset is not None and reset <= now:
            reset = now + 60                  # still refused at its stated reset: look again in a minute
    return {'utilization': used if used is not None else 0.0, 'resets_at': reset,
            'status': status if isinstance(status, str) else None}


def parse_probe(stdout, stderr, code, now):
    """A reading from the output of one check: {'at', 'ok', 'windows', 'error', 'needs_login'}.

    The CLI reports the account's limits in `rate_limit_event` lines, and in the error it writes when a
    limit refuses the request. `unifiedWindows` there holds each window's used share (0 to 1) and reset
    time (Unix seconds); a refusal names the window that refused."""
    infos, result = [], None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict):
            continue
        if event.get('type') == 'rate_limit_event' and isinstance(event.get('rate_limit_info'), dict):
            infos.append(event['rate_limit_info'])
        params = event.get('api_error_params')
        if isinstance(params, dict) and isinstance(params.get('rate_limit_info'), dict):
            infos.append(params['rate_limit_info'])
        if event.get('type') == 'result':
            result = event
    windows = {}
    for info in infos:
        unified = info.get('unifiedWindows')
        if isinstance(unified, dict):
            for key, value in unified.items():
                if isinstance(value, dict):
                    windows[key] = _window(value.get('utilization'), value.get('resetsAt'), value.get('status'), now)
        kind = info.get('rateLimitType')
        if isinstance(kind, str) and (info.get('status') == 'rejected' or kind not in windows):
            windows[kind] = _window(info.get('utilization'), info.get('resetsAt'), info.get('status'), now)
    if windows:
        return {'at': now, 'ok': True, 'windows': windows, 'error': None, 'needs_login': False}
    text = ''
    if isinstance(result, dict) and result.get('is_error') and isinstance(result.get('result'), str):
        text = result['result']
    text = (text or stderr.strip()[-300:] or stdout.strip()[-300:]
            or 'the CLI gave no output').replace('\n', ' ')[:300]
    if isinstance(result, dict) and not result.get('is_error'):
        text = 'the request succeeded, but the CLI reported no usage data (has its output format changed?)'
    text = TOKEN.sub('<token>', text)
    return {'at': now, 'ok': False, 'windows': {}, 'error': f'{text} (exit {code})',
            'needs_login': bool(LOGIN_ERROR.search(text))}


def open_windows(reading, now):
    """The windows of a reading that have not yet reset. A window past its reset counts as empty."""
    if not reading or not reading.get('ok'):
        return {}
    return {key: value for key, value in reading['windows'].items()
            if value.get('resets_at') is None or value['resets_at'] > now}


def has_five_hour_limit(reading):
    return any(key.startswith('five_hour') for key in reading['windows'])


def week_reset(reading):
    """When the week of a reading resets, whether or not that has passed; infinity where it is not known."""
    return min((value['resets_at'] for key, value in reading['windows'].items()
                if key.startswith('seven_day') and value.get('resets_at')), default=float('inf'))


def rank(reading, now):
    """The place of an account in the order of use, least first. Accounts with a 5-hour limit come before
    weekly-only ones. Within each group the sooner reset comes first and, where the resets are at the same
    time, the more usage remaining. Reset and usage are those of the 5-hour window for the first group and
    of the week for the second."""
    five = has_five_hour_limit(reading)
    windows = [value for key, value in open_windows(reading, now).items()
               if key.startswith('five_hour' if five else 'seven_day')]
    reset = min((value['resets_at'] for value in windows if value.get('resets_at')), default=float('inf'))
    return not five, reset, max((value['utilization'] for value in windows), default=0.0)


def limit(table, kind):
    if kind in table:
        return table[kind]
    return table['five_hour'] if kind.startswith('five_hour') else table['seven_day']


def level(reading, now, table):
    """The fullest window of a reading, as used share over its threshold: 1 or more is at the threshold."""
    return max((value['utilization'] / limit(table, key) for key, value in open_windows(reading, now).items()),
               default=0.0)


def fullness(reading, now):
    return max((value['utilization'] for value in open_windows(reading, now).values()), default=0.0)


def refused(reading, now):
    return any(value.get('status') == 'rejected' or value['utilization'] >= 1.0
               for value in open_windows(reading, now).values())


def span(seconds):
    seconds = int(max(0, seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f'{days}d{hours:02d}h'
    if hours:
        return f'{hours}h{minutes:02d}m'
    return f'{minutes}m' if minutes else f'{seconds}s'


def clock_time(stamp, form='%a %H:%M'):
    return time.strftime(form, time.localtime(stamp))


def describe(reading, now, absolute=False):
    """A reading in words. With `absolute`, a reset is given as a clock time and not as a time from now,
    for a text that is read later than it is written."""
    if not reading:
        return 'not checked yet'
    if not reading.get('ok'):
        return 'error: ' + str(reading.get('error'))
    # An account of a plan without a 5-hour limit reports no such window, and the week alone limits it.
    parts = [] if any(key.startswith('five_hour') for key in reading['windows']) else ['no 5-hour limit']
    for key, value in sorted(open_windows(reading, now).items()):
        text = f'{key} {value["utilization"] * 100:.0f}%'
        if value.get('status') == 'rejected':
            text += ' REFUSED'
        if value.get('resets_at'):
            # A reset six days or more ahead is given with its date: the weekday alone could be read as today.
            far = value['resets_at'] - now >= 6 * 86400
            text += (f' (resets {clock_time(value["resets_at"], "%a %d %b %H:%M" if far else "%a %H:%M")})' if absolute
                     else f' (resets in {span(value["resets_at"] - now)})')
        parts.append(text)
    return ', '.join(parts) or 'no window open'


def account_lines(accounts, active, entries, now, absolute=False):
    """One line for each account: its usage as last checked, with `*` before the account in use. `entries`
    maps an account's key to its reading and to the error of its last check."""
    lines = []
    for account in accounts:
        entry = entries.get(account.key) or {}
        reading = entry.get('reading')
        line = f'{"*" if account == active else " "} {account.name:<14} {describe(reading, now, absolute)}'
        if reading:
            line += (f'  [checked {clock_time(reading["at"], "%H:%M:%S")}]' if absolute
                     else f'  [checked {span(now - reading["at"])} ago]')
        if entry.get('error') and reading and reading.get('ok'):
            line += f'  [last check failed: {entry["error"]}]'
        lines.append(line)
    return lines


def token_login(token):
    """The login that the CLI itself builds from a setup-token: the token alone, with nothing to renew."""
    return {'accessToken': token, 'refreshToken': None, 'expiresAt': None, 'scopes': ['user:inference'],
            'subscriptionType': None, 'rateLimitTier': None}


def clean_environment():
    return {key: value for key, value in os.environ.items()
            if key.upper() == 'CLAUDE_CODE_GIT_BASH_PATH' or not key.upper().startswith(('CLAUDE', 'ANTHROPIC'))}


# ---------------------------------------------------------------- do-math

def command_line(text):
    """The arguments of a Windows command line, split as the system splits them."""
    import ctypes
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.restype, split.argtypes = ctypes.POINTER(ctypes.c_wchar_p), [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    free = ctypes.windll.kernel32.LocalFree
    free.argtypes = [ctypes.c_void_p]
    count = ctypes.c_int()
    parts = split(text, ctypes.byref(count))
    if not parts:
        return []
    try:
        return [parts[index] for index in range(count.value)]
    finally:
        free(ctypes.cast(parts, ctypes.c_void_p))


def do_math_runners(timeout):
    """The do-math research runners that are alive: for each, the Python and the runner.py that it runs, its
    instance, and when its process started. They are the processes started as `<python> ... runner.py run
    <instance>`. A virtual environment's python.exe starts the runner as a child with the same command line,
    so an instance can show twice; it is given once, with the earlier start. Listing the processes may take
    `timeout` seconds."""
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
              "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
              "Where-Object { $_.CommandLine -like '*runner.py*' } | ForEach-Object { "
              "'{0} {1}' -f ([DateTimeOffset]$_.CreationDate).ToUnixTimeSeconds(), $_.CommandLine }")
    try:
        done = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise OSError(f'the processes could not be listed within {timeout} seconds') from None
    if done.returncode != 0:
        raise OSError('the processes could not be listed: ' + done.stderr.decode('utf-8', 'replace').strip()[-300:])
    found = {}
    for line in done.stdout.decode('utf-8', 'replace').splitlines():
        stamp, _, rest = line.strip().partition(' ')
        arguments = command_line(rest) if stamp.isdigit() else []
        for index in range(1, len(arguments) - 2):
            if Path(arguments[index]).name.lower() == 'runner.py' and arguments[index + 1] == 'run':
                key = (os.path.normcase(arguments[index]), os.path.normcase(arguments[index + 2]))
                entry = {'python': arguments[0], 'script': arguments[index], 'instance': arguments[index + 2],
                         'started': float(stamp)}
                if key not in found or entry['started'] < found[key]['started']:
                    found[key] = entry
                break
    return list(found.values())


def unblock_do_math(timeout, told):
    """Tell every running do-math runner that the Claude account has usage again, with the `unblock` command
    of the copy of do-math that the runner itself runs. An instance in the set `told` is passed over, and one
    that is told is added to it. Returns the instances that could not be told and may be tried again.

    A runner ends on a request that it does not know. So the command is given only where the runner.py on
    disk has it and the runner's process started after that file was last changed: such a runner has read
    the file as it stands. Any other runner is left alone, and the log says what it needs."""
    failed = []
    for runner in do_math_runners(timeout):
        script, instance = Path(runner['script']), runner['instance']
        if instance in told:
            continue
        try:
            has_command = "'unblock'" in script.read_text(encoding='utf-8', errors='replace')
            changed = script.stat().st_mtime
        except OSError as error:
            log.warning('do-math: cannot read %s (%s); %s was not told', script, error, instance)
            failed.append(instance)
            continue
        if not has_command:
            log.warning('do-math: %s has no "unblock" command, so %s waits out its own block', script, instance)
            continue
        if runner['started'] <= changed:
            log.warning('do-math: the runner of %s started before its runner.py was last changed and may not know '
                        '"unblock"; it was not told. Start that runner again to have it told from now on', instance)
            continue
        try:
            done = subprocess.run([runner['python'], '-B', str(script), 'unblock', instance, '--provider', 'claude'],
                                  capture_output=True, stdin=subprocess.DEVNULL, timeout=180,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as error:
            log.warning('do-math: the unblock command for %s failed: %s', instance, error)
            failed.append(instance)
            continue
        if done.returncode == 0:
            told.add(instance)
            log.info('do-math: told the runner of %s that the Claude account has usage again', instance)
        else:
            log.warning('do-math: the unblock command for %s failed: %s', instance,
                        done.stderr.decode('utf-8', 'replace').strip()[-300:])
            failed.append(instance)
    return failed


# ---------------------------------------------------------------- the rotator

class Rotator:
    def __init__(self, root=DATA, overrides=None, clock=time.time, dry_run=False):
        self.root = Path(root)
        self.config = load_config(self.root, overrides)
        self.clock, self.dry_run = clock, dry_run
        self.live_dir = Path(os.path.expanduser(self.config['live_dir']))
        self.live_file = self.live_dir / '.credentials.json'
        self.token_file = self.root / 'tokens.txt'
        if not self.token_file.exists():
            self.root.mkdir(parents=True, exist_ok=True)
            self.token_file.write_text(TEMPLATE, encoding='utf-8')
        claude = self.config['claude'] or shutil.which('claude') or str(Path.home() / '.local' / 'bin' / 'claude.exe')
        self.claude = [str(part) for part in (claude if isinstance(claude, list) else [claude])]
        self.lock = FileLock(self.root / 'operation.lock')
        saved = read_json(self.root / 'state.json') or {}
        self.readings = {key: entry['reading'] for key, entry in (saved.get('accounts') or {}).items()
                         if isinstance(entry, dict) and entry.get('reading')}
        self.last_switch = number(saved.get('last_switch')) or 0.0
        self.switches = [entry for entry in saved.get('switches') or []
                         if isinstance(entry, dict) and number(entry.get('at')) is not None][-8:]
        self.renewed = saved.get('renewed')   # the active account's key, from its week's reset until the order is applied
        # While do-math runners are still to be told: the tries made, when the next is due, and who was told.
        self.untold = saved.get('untold')
        self.next_probe, self.failures, self.errors = {}, {}, {}
        self.note, self.seen_active, self.hold_until, self.told = '', None, 0.0, set()

    # -- accounts

    def live_login(self):
        document = read_json(self.live_file)
        login = document.get('claudeAiOauth') if isinstance(document, dict) else None
        return login if isinstance(login, dict) and login.get('accessToken') else None

    def accounts(self):
        """The accounts to watch and the one in use: every token of the file, and the live login as the
        account "login" where it is not one of them. The second value is None where nothing is logged in."""
        listed, problems = read_tokens(self.token_file)
        for problem in problems:
            self.once(problem, logging.ERROR)
        login = self.live_login()
        if login is None:
            return listed, None
        active = next((account for account in listed if account.token == login['accessToken']), None)
        if active is None:
            active = Account(LOGIN, LOGIN, None)
            listed = listed + [active]
        return listed, active

    def say(self, text, severity=logging.WARNING, detail=''):
        """Log a standing condition when it begins, not on every pass. `detail` is logged with it and may
        differ from pass to pass (a countdown, say) without making the condition a new one."""
        if text != self.note:
            self.note = text
            if text:
                log.log(severity, text + detail)

    def once(self, text, severity=logging.WARNING):
        if text not in self.told:
            self.told.add(text)
            log.log(severity, text)

    def release(self):
        """The live login has usage again: tell what waits for it."""
        if self.config['unblock_tries'] and not self.dry_run:
            self.untold = {'tries': 0, 'next': 0.0, 'told': []}
            self.tell()

    def tell(self):
        """One try to tell the do-math runners that are still to be told. A failure must not stop the watch: it
        sets the time of the next try, or ends the tries where `unblock_tries` of them were made. The wait
        grows from 30 seconds to 10 minutes, since no account is checked during a try."""
        untold, most = self.untold, self.config['unblock_tries']
        untold['tries'] += 1
        told, unexpected = set(untold['told']), False
        try:
            failed = unblock_do_math(self.config['process_list_timeout_seconds'], told)
            problem = 'the command failed for ' + ', '.join(failed) if failed else None
        except Exception as error:
            problem, unexpected = str(error) or type(error).__name__, not isinstance(error, OSError)
        untold['told'] = sorted(told)
        if problem is None:
            self.untold = None
        elif 0 <= most <= untold['tries']:
            self.untold = None
            log.error('do-math: the running runners could not be told: %s; no further try (unblock_tries is %d)',
                      problem, most, exc_info=unexpected)
        else:
            wait = min(600, 30 * 2 ** min(untold['tries'] - 1, 5))
            untold['next'] = self.clock() + wait
            log.warning('do-math: the running runners could not be told: %s; try %d follows in %s',
                        problem, untold['tries'] + 1, span(wait), exc_info=unexpected)

    # -- checks

    def probe(self, account):
        """One check. A token is used from the environment and a folder of its own, so a check never
        reads or writes the live login; the account "login" is the live login, and is checked through it."""
        environment = clean_environment()
        if account.token is None:
            if self.live_dir != DEFAULT_LIVE:
                environment['CLAUDE_CONFIG_DIR'] = str(self.live_dir)
        else:
            home = self.root / 'probe-home' / account.key
            home.mkdir(parents=True, exist_ok=True)
            environment['CLAUDE_CONFIG_DIR'] = str(home)
            environment['CLAUDE_CODE_OAUTH_TOKEN'] = account.token
        cwd = self.root / 'probe-cwd'
        cwd.mkdir(parents=True, exist_ok=True)
        argv = self.claude + [
            '--print', PROMPT, '--model', self.config['model'], '--output-format', 'stream-json', '--verbose',
            '--no-session-persistence', '--setting-sources', '', '--disable-slash-commands',
            '--strict-mcp-config', '--no-chrome', '--tools', '', '--system-prompt', PROMPT]
        try:
            run = subprocess.run(argv, cwd=cwd, env=environment, capture_output=True, stdin=subprocess.DEVNULL,
                                 timeout=self.config['probe_timeout_seconds'],
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            return {'at': self.clock(), 'ok': False, 'windows': {}, 'needs_login': False,
                    'error': 'the check did not finish in time'}
        except OSError as error:
            return {'at': self.clock(), 'ok': False, 'windows': {}, 'needs_login': False,
                    'error': f'cannot start the CLI: {error}'}
        return parse_probe(run.stdout.decode('utf-8', 'replace'), run.stderr.decode('utf-8', 'replace'),
                           run.returncode, self.clock())

    def measure(self, account, is_active):
        """Check one account now, record the reading and set the time of its next check."""
        previous = self.readings.get(account.key)
        reading = self.probe(account)
        now, mark = reading['at'], ' (active)' if is_active else ''
        if reading['ok']:
            self.failures[account.key] = 0
            self.errors.pop(account.key, None)
            self.readings[account.key] = reading
            log.info('%s%s: %s', account.name, mark, describe(reading, now))
        else:
            self.failures[account.key] = self.failures.get(account.key, 0) + 1
            self.errors[account.key] = reading['error']
            # A failure that is not about the login (the network, say) leaves the last good reading in place.
            if reading['needs_login'] or not previous:
                self.readings[account.key] = reading
            fix = ''
            if reading['needs_login']:
                fix = (' (THE LOGIN NO LONGER WORKS: sign in again)' if account.token is None else
                       ' (THIS TOKEN NO LONGER WORKS: replace its line in tokens.txt)')
            log.warning('%s%s: check failed%s: %s', account.name, mark, fix, reading['error'])
        self.next_probe[account.key] = now + self.delay(account, is_active, previous, reading, now)
        return reading

    def delay(self, account, is_active, previous, reading, now):
        config = self.config
        if not reading['ok']:
            return min(600, 30 * 2 ** min(self.failures.get(account.key, 1) - 1, 5))
        if not is_active:
            # Next check at the first reset, which starts the account's next window, or after the idle wait.
            # An account without a 5-hour limit reports the week alone. It has no window to start, so it is
            # checked at the idle wait, and just after its week resets.
            resets = [value['resets_at'] for value in open_windows(reading, now).values() if value.get('resets_at')]
            wait = config['idle_poll_seconds']
            if resets:
                wait = min(wait, max(1.0, min(resets) - now + config['reset_margin_seconds']))
            return wait
        shortest, longest = config['active_poll_seconds']
        if any(limit(config['switch_at'], key) - value['utilization'] <= 0.05
               for key, value in open_windows(reading, now).items()):
            # Within five points of a threshold the wait is short whatever the rate just seen: usage comes
            # in bursts, and the room between the threshold and a refusal is a few points.
            longest = min(longest, max(shortest, 10))
        if not previous or not previous.get('ok') or reading['at'] <= previous['at']:
            return min(longest, 60)
        # A third of the time that the fullest window needs to reach its threshold at the rate just seen.
        remaining = None
        for key, value in open_windows(reading, now).items():
            before = previous['windows'].get(key)
            if not before or before.get('resets_at') != value.get('resets_at'):
                continue
            rate = (value['utilization'] - before['utilization']) / (reading['at'] - previous['at'])
            if rate > 0:
                left = (limit(config['switch_at'], key) - value['utilization']) / rate
                remaining = left if remaining is None else min(remaining, left)
        if remaining is None:
            return longest
        return max(shortest, min(longest, remaining / 3))

    # -- decisions

    def candidates(self, accounts, active, now, blocked):
        """Accounts to move to, best first, in the order of `rank`. Those below enter_below come first. When
        the active account cannot go on, those that are above it but not full follow. Only a token can be
        moved to."""
        config, found = self.config, []
        for account in accounts:
            reading = self.readings.get(account.key)
            if (account.token is None or account == active or not reading or not reading.get('ok')
                    or refused(reading, now)):
                continue
            room = level(reading, now, config['enter_below']) < 1
            if room or (blocked and fullness(reading, now) < config['hard_limit']):
                found.append((not room, rank(reading, now), account.name, account))
        return [entry[-1] for entry in sorted(found)]

    def decide(self, accounts, active):
        config, now = self.config, self.clock()
        renewed = False
        if active is None:
            over = blocked = True             # nothing is logged in: any working account is better
        else:
            reading = self.readings.get(active.key)
            if not reading:
                return
            if reading.get('ok'):
                over = level(reading, now, config['switch_at']) >= 1 or refused(reading, now)
                blocked = refused(reading, now) or fullness(reading, now) >= config['hard_limit']
                renewed = not over and self.renewed == active.key and now < week_reset(reading) < float('inf')
            else:
                over = blocked = bool(reading.get('needs_login'))
        if not over:
            self.say('')
            if not renewed:
                return
        if now < self.hold_until or (not blocked and now - self.last_switch < config['min_dwell_seconds']):
            return
        found = self.candidates(accounts, active, now, blocked)
        if renewed:
            # The active account can stay, so only a better group or a sooner reset is worth a move. Usage alone
            # is not: two entries that reset at the same time may be one account listed twice.
            place = rank(reading, now)[:2]
            found = [account for account in found if rank(self.readings[account.key], now)[:2] < place]
        for account in found:
            if renewed and account.key in self.errors:
                continue                      # its next check in turn decides, not one on every pass
            fresh = self.readings[account.key]
            if now - fresh['at'] > 20:
                fresh = self.measure(account, False)    # confirm the token works and the room is still there
                now = self.clock()
            if not fresh['ok'] or refused(fresh, now) or (renewed and rank(fresh, now)[:2] >= place):
                continue
            if level(fresh, now, config['enter_below']) < 1 or (blocked and fullness(fresh, now) < config['hard_limit']):
                if self.switch(active, account):
                    self.say('')
                    self.seen_active = account.key
                    self.next_probe[account.key] = self.clock() + min(60, config['active_poll_seconds'][1])
                    # The token itself was checked a moment ago; this checks it the way sessions use it.
                    through = self.probe(Account(LOGIN, LOGIN, None))
                    if not through['ok']:
                        log.error('after the switch, a check through the live login failed: %s', through['error'])
                    self.release()
                else:
                    self.hold_until = self.clock() + 60 # a switch that was not made is not retried at once
                return
        name = f'"{active.name}"' if active else 'nothing'
        if renewed:
            if not any(account.key in self.errors for account in found):
                self.renewed = None
                log.info('the week of %s has reset, and no other account with room comes before it; it stays', name)
        elif blocked:
            resets = [value['resets_at'] for account in accounts
                      for value in open_windows(self.readings.get(account.key), now).values()
                      if value.get('resets_at') and (value.get('status') == 'rejected' or value['utilization'] >= 0.9)]
            when = f'; the next reset is in {span(min(resets) - now)}' if resets else ''
            self.say(f'{name} is live and no token in tokens.txt has room', logging.ERROR, when)
        else:
            self.say(f'{name} is past its threshold and no other account has room below the entry threshold; '
                     f'staying until it is full')

    def switch(self, old, new):
        """Write the token of `new` into the live login. `old` is the account that must be live at that
        moment (None: no login). Returns whether the live login is now that of `new`."""
        for _ in range(3):
            document = read_json(self.live_file)
            document = document if isinstance(document, dict) else {}
            current = document.get('claudeAiOauth')
            current = current if isinstance(current, dict) and current.get('accessToken') else None
            same = (current is None if old is None else
                    current is not None and (current['accessToken'] == old.token if old.token is not None
                                             else self.accounts()[1] == old))
            if not same:
                log.warning('the live login changed while a switch was being prepared; nothing was changed')
                return False
            if self.dry_run:
                log.info('dry run: would switch the live login from "%s" to "%s"', old.name if old else None, new.name)
                return False
            if old is not None and old.token is None and current.get('refreshToken'):
                write_json(self.root / 'saved-login.json', {'saved_at': self.clock(), 'claudeAiOauth': current})
                log.info('saved the ordinary login to saved-login.json ("restore-login" puts it back)')
            if read_json(self.live_file) != (document or None):
                continue                                # the CLI rewrote the live file meanwhile: start over
            document['claudeAiOauth'] = token_login(new.token)
            write_json(self.live_file, document)
            check = self.live_login()
            if not check or check['accessToken'] != new.token:
                log.error('the live file does not hold the token of "%s" after the write', new.name)
                return False
            self.last_switch = self.clock()
            self.switches = (self.switches + [{'at': self.last_switch, 'from': old.name if old else None,
                                               'to': new.name}])[-8:]
            log.warning('SWITCHED the live login from "%s" to "%s"', old.name if old else None, new.name)
            return True
        log.warning('the live login kept changing; the switch was not made')
        return False

    # -- one pass

    def tick(self):
        """One pass: read the token file, run the checks that are due, switch if needed. Returns the time
        at which the next check is due."""
        if not self.lock.acquire(timeout=30):
            return self.clock() + 5
        try:
            accounts, active = self.accounts()
            keys = {account.key for account in accounts}
            for table in (self.next_probe, self.readings, self.failures, self.errors):
                for key in [key for key in table if key not in keys]:
                    del table[key]
            if active is not None and active.key != self.seen_active:
                self.next_probe[active.key] = 0         # at the start, or after a login made by hand
            self.seen_active = active.key if active else None
            if self.renewed != self.seen_active:
                self.renewed = None
            now = self.clock()
            for account in accounts:
                if self.next_probe.get(account.key, 0) <= now:
                    before = self.readings.get(account.key)
                    reading = self.measure(account, account == active)
                    if account == active and before and reading['ok'] and week_reset(before) <= reading['at']:
                        self.renewed = account.key
                    if (account == active and before and before.get('ok') and refused(before, before['at'])
                            and reading['ok'] and not refused(reading, reading['at'])):
                        # The account in use was refused and is not any more: its limit has reset in place.
                        log.warning('"%s" was at its limit and has usage again', account.name)
                        self.release()
            self.same_account(accounts)
            if not any(account.token for account in accounts):
                self.say(f'{self.token_file} holds no token yet, so there is nothing to switch to')
            else:
                self.decide(accounts, active)
            accounts, active = self.accounts()
            if self.untold and not self.dry_run:
                if active is None or refused(self.readings.get(active.key), self.clock()):
                    self.untold = None                  # there is no usage to tell of; the next switch or reset tells
                elif self.config['unblock_tries'] == 0:
                    self.untold = None
                elif self.clock() >= self.untold['next']:
                    self.tell()
            self.save(accounts, active)
            return min((self.next_probe[account.key] for account in accounts if account.key in self.next_probe),
                       default=self.clock() + 30)
        finally:
            self.lock.release()

    def same_account(self, accounts):
        """Two entries whose windows reset at the same instants are one account listed twice."""
        seen = {}
        for account in accounts:
            windows = open_windows(self.readings.get(account.key), self.clock())
            mark = tuple(sorted((key, value['resets_at']) for key, value in windows.items() if value.get('resets_at')))
            if len(mark) >= 2 and mark in seen:
                self.once(f'"{account.name}" and "{seen[mark]}" report the same reset times: they look like the same '
                          f'Claude account, which gives no extra usage')
            seen.setdefault(mark, account.name)

    def save(self, accounts, active):
        entries = {account.key: {'name': account.name, 'reading': self.readings.get(account.key),
                                 'next_check': self.next_probe.get(account.key),
                                 'error': self.errors.get(account.key)} for account in accounts}
        write_json(self.root / 'state.json', {
            'updated': self.clock(), 'active': active.name if active else None, 'last_switch': self.last_switch,
            'renewed': self.renewed, 'untold': self.untold,
            'note': self.note, 'switches': self.switches, 'accounts': entries})
        self.write_status(accounts, active, entries)

    def write_status(self, accounts, active, entries):
        """status.txt: the usage of the accounts in words, for the operator to open. It is written on every
        pass, and it gives clock times, so that a copy that was open for a while still reads true. An editor
        that holds the file open can keep it from being replaced; the watch goes on without it then."""
        now = self.clock()
        lines = ['Claude accounts: usage as the watcher last checked it',
                 f'Written {clock_time(now, "%a %Y-%m-%d %H:%M:%S")}. The watcher rewrites this file on every pass, '
                 'at least every 10 seconds, so an older time means that it is not running.',
                 '* marks the account in use.', '']
        lines += account_lines(accounts, active, entries, now, absolute=True) or ['no token in tokens.txt and no live login']
        if active is None:
            lines.append('nothing is logged in')
        if self.note:
            lines += ['', 'note: ' + self.note]
        if self.switches:
            lines += ['', 'Last switches made by the watcher, newest first']
            lines += [f'  {clock_time(entry["at"], "%a %H:%M:%S")}  {entry.get("from") or "no login"} -> {entry.get("to")}'
                      for entry in reversed(self.switches)]
        try:
            write_text(self.root / 'status.txt', '\n'.join(lines) + '\n', tries=3)
        except OSError as error:
            self.once(f'status.txt could not be written ({type(error).__name__}); the watch goes on without it')


# ---------------------------------------------------------------- commands

def setup_logging(root):
    Path(root).mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    form = logging.Formatter('%(asctime)s %(levelname)-7s %(message)s', '%Y-%m-%d %H:%M:%S')
    handler = logging.handlers.RotatingFileHandler(Path(root) / 'rotate.log', maxBytes=1_000_000, backupCount=3,
                                                   encoding='utf-8')
    handler.setFormatter(form)
    log.addHandler(handler)
    if sys.stderr is not None:            # there is none under pythonw
        console = logging.StreamHandler()
        console.setFormatter(form)
        log.addHandler(console)


def command_run(arguments):
    instance = FileLock(DATA / 'daemon.lock')
    if not instance.acquire():
        if sys.stderr is not None:
            print('claude-rotate is already running', file=sys.stderr)
        return 0
    rotator = Rotator(dry_run=arguments.dry_run)
    log.info('started%s; live login: %s; tokens: %s; CLI: %s', ' (dry run)' if arguments.dry_run else '',
             rotator.live_file, rotator.token_file, ' '.join(rotator.claude))
    while True:
        try:
            wake = rotator.tick()
        except Exception:                 # one bad pass must not end the watch
            log.exception('a pass failed; trying again shortly')
            wake = time.time() + 30
        if arguments.once:
            return 0
        # Wake at least every 10 seconds: a pass with no check due only reads two small files, and that
        # is what notices a new line in tokens.txt or a login made by hand.
        time.sleep(max(1.0, min(10.0, wake - time.time())))


def command_status(arguments):
    rotator = Rotator()
    state = read_json(DATA / 'state.json') or {}
    accounts, active = rotator.accounts()
    now = time.time()
    instance = FileLock(DATA / 'daemon.lock')
    running = not instance.acquire()
    instance.release()
    age = now - state['updated'] if state.get('updated') else None
    print(f'watcher: {"running" if running else "NOT RUNNING"}'
          + (f', last pass {span(age)} ago' if age is not None else ''))
    if not accounts:
        print(f'no token in {rotator.token_file} and no live login')
    for line in account_lines(accounts, active, state.get('accounts') or {}, now):
        print(line)
    if active is None:
        print('nothing is logged in')
    if state.get('note'):
        print('note:', state['note'])
    return 0


def locked(rotator):
    if not rotator.lock.acquire(timeout=120):
        raise SystemExit('the watcher is busy; try again')


def find(accounts, name):
    account = next((entry for entry in accounts if entry.name == name and entry.token), None)
    if account is None:
        raise SystemExit(f'no token named "{name}" in tokens.txt (names: '
                         + (', '.join(entry.name for entry in accounts if entry.token) or 'none') + ')')
    return account


def command_switch(arguments):
    rotator = Rotator()
    locked(rotator)
    try:
        accounts, active = rotator.accounts()
        account = find(accounts, arguments.name)
        if account == active:
            print(f'"{account.name}" is already the live login')
            return 0
        if not rotator.switch(active, account):
            return 1
    finally:
        rotator.lock.release()
    rotator.release()
    while rotator.untold:                 # the switch is made; this only goes on telling the do-math runners
        time.sleep(max(0.0, rotator.untold['next'] - time.time()))
        rotator.tell()
    return 0


def command_check(arguments):
    rotator = Rotator()
    locked(rotator)
    try:
        accounts, active = rotator.accounts()
        account = find(accounts, arguments.name)
        rotator.measure(account, account == active)
    finally:
        rotator.lock.release()
    return 0


def command_restore_login(arguments):
    rotator = Rotator()
    locked(rotator)
    try:
        saved = read_json(DATA / 'saved-login.json')
        login = saved.get('claudeAiOauth') if isinstance(saved, dict) else None
        if not isinstance(login, dict) or not login.get('accessToken'):
            raise SystemExit('there is no saved login')
        document = read_json(rotator.live_file)
        document = document if isinstance(document, dict) else {}
        document['claudeAiOauth'] = login
        write_json(rotator.live_file, document)
        log.warning('restored the ordinary login saved %s ago', span(time.time() - (number(saved.get('saved_at')) or 0)))
        print('The watcher goes on: it leaves this login in place until it reaches a threshold or its week resets.')
    finally:
        rotator.lock.release()
    return 0


def powershell(script):
    return subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                          capture_output=True, text=True)


def command_install(arguments):
    """Register a task of the current user that starts the watcher at logon and looks every five minutes
    whether it still runs. A second start while one runs ends at once (daemon.lock)."""
    python = Path(sys.executable).with_name('pythonw.exe')
    if not python.exists():
        python = Path(sys.executable)
    # Priority 4 is the normal priority. A task's default, 7, is below normal, and the processes that the watcher
    # starts inherit it. On a computer whose processors are all busy, its checks and searches would wait long.
    script = f"""
$ErrorActionPreference = 'Stop'
$action = New-ScheduledTaskAction -Execute '{python}' -Argument '"{Path(__file__).resolve()}" run' -WorkingDirectory '{ROOT}'
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -Priority 4
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
try {{
    $logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\\$env:USERNAME"
    Register-ScheduledTask -TaskName '{TASK}' -Action $action -Trigger @($logon, $repeat) -Settings $settings -Force | Out-Null
}} catch {{
    Register-ScheduledTask -TaskName '{TASK}' -Action $action -Trigger $repeat -Settings $settings -Force | Out-Null
}}
Start-ScheduledTask -TaskName '{TASK}'
"""
    done = powershell(script)
    if done.returncode != 0:
        raise SystemExit('could not register the task: ' + done.stderr.strip()[-600:])
    print(f'installed and started the scheduled task "{TASK}"')
    return 0


def command_uninstall(arguments):
    done = powershell(f"Stop-ScheduledTask -TaskName '{TASK}' -ErrorAction SilentlyContinue; "
                      f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false")
    if done.returncode != 0:
        raise SystemExit('could not remove the task: ' + done.stderr.strip()[-600:])
    print(f'removed the scheduled task "{TASK}" and stopped the watcher it started')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='rotate.py', description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='watch the accounts and switch when needed')
    run.add_argument('--once', action='store_true', help='make one pass and stop')
    run.add_argument('--dry-run', action='store_true', help='check and decide, but never change the live login')
    commands.add_parser('status', help='show each account\'s usage as last checked')
    for name, text in (('switch', 'make a token of tokens.txt the live login now'),
                       ('check', 'check one token\'s usage now')):
        commands.add_parser(name, help=text).add_argument('name')
    commands.add_parser('restore-login', help='put back the ordinary login that a switch replaced')
    commands.add_parser('install', help='start the watcher at logon and keep it running')
    commands.add_parser('uninstall', help='remove the scheduled task')
    arguments = parser.parse_args(argv)
    setup_logging(DATA)
    return globals()['command_' + arguments.command.replace('-', '_')](arguments)


if __name__ == '__main__':
    sys.exit(main())
