"""The session runner that the paper command and the finalize pipeline share: it launches one session in a folder, waits for a provider that refuses it, reads what the session wrote, and runs sessions side by side."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
import json
from pathlib import Path
import re
import signal
import subprocess
import threading
import time

from cli_adapter import claude_answer, provider_for_model
from launch import worker_command, worker_environment
from retention import events, model_refused, refusal
from runtime_support import InstanceLock, popen_options, read_json, remove_tree, write_json, write_text
from settings import load_settings

SESSION_ATTEMPTS = 2   # sessions for one task before the command gives up on output it can read, unless the caller says otherwise
PARALLEL = 4           # sessions side by side, unless the caller says otherwise; a session mostly waits on the network
LIMIT_WAITS = 12       # times one session is started again after its provider refused it (Sessions.launch)
NO_OUTPUT = ('Leave the session files intact and continue the run to retry the task. If it fails again, use '
             'the session entries in log.json to locate the last session folder for this task. Compare the '
             'reported problems with the requirements in that session’s prompt.txt. Check output/ in that '
             'session folder for missing or incomplete files.')
DIED = ('Use the session entries in log.json to locate the folders for this task. Check cli.stderr.log and '
        'cli.stdout.jsonl there. Resolve any reported login, network or memory problem before continuing the run.')
STOPPED = ('Inspect prompt.txt and the CLI logs in the session folders listed above. Leave the files intact. '
           'Continuing the run retries this required task.')
REFUSED = ('Wait until the provider can run this model again before continuing. The command did not '
           'evaluate output from the refused attempts.')
REFUSAL_REASONS = {
    'usage_limit': 'the account or model reached a usage limit',
    'model_capacity': 'the provider lacked capacity for the model',
    'model_requires_usage_credits': 'the model requires usage credits',
}
# The tools by which a session of the Claude CLI can arrange to be called again later. Sessions.launch
# withholds them from every session. The command reads a session's output when its process has ended, and
# the CLI does not exit while such a call is pending: a session that has written its output and ended its
# turn holds the run idle until a reminder that it set itself fires. A session needs none of them, because
# its own sub-agents and background commands call it back when they end.
SELF_SCHEDULING = ('ScheduleWakeup', 'CronCreate', 'CronDelete', 'CronList', 'Monitor')
AGAIN = '''

## Retrying this task

The program could not use the previous output. Check these points when you try again.

{problems}

{left} Complete the original assignment in this folder. Check the entire result against the instructions above, \
including the required file names and formats.
'''
# Assessor tasks include source and draft checks that cannot be skipped. Keep independence
# separate from the check argument, which determines whether the run can proceed without a result.
INDEPENDENT_READINGS = {
    'read', 'likeness', 'changes', 'compare', 'cover', 'place',
    'selection-read', 'records-compare', 'sources', 'draft-compare', 'history-read', 'package-read',
}
READ_AGAIN = '''

## Retrying this task

The program could not use the previous response. Make your own assessment from the materials specified above. \
Before you finish, check that every required file is in `output/`, follows the specified format and covers \
the full assignment.
'''
LEFT = {True: 'The `previous-output/` folder contains text copies of the files in `output/` from that attempt. '
              'You can consult these copies to diagnose the errors. Check any claims against the original inputs.',
        False: 'That attempt left no files in `output/`.'}


class Stop(Exception):
    """The command cannot go on; the message says why.

    `todo` says what the person who reads the message does next, where that is something else than
    putting right what the message names and starting the command again."""

    def __init__(self, message='', todo=None):
        super().__init__(message)
        self.todo = todo


class Unusable(Exception):
    """A session left output the script cannot use; the problems go to the session that is started in its place."""

    def __init__(self, problems):
        super().__init__('; '.join(problems))
        self.problems = list(problems)


class Held(Stop):
    """Another command is at work in the folder of the run, so this one does not begin."""


class Refused(Stop):
    """A provider refused a session each time it was started, through every wait; no output of the task was read."""


class Unmade(Stop):
    """No session of a task left output that the script can use, and the script read what at least one of them left.

    `died` is true when nothing that a session wrote was read: the CLI of every such session had ended with
    an error and an empty output folder. A caller that discards a piece of work for what its
    sessions wrote does not discard it then."""

    def __init__(self, message='', todo=None, died=False):
        super().__init__(message, todo)
        self.died = died


@contextmanager
def alone(folder):
    """Hold the folder of a run for the command that calls this; Held when another command is at work in it.

    A command keeps the state and the log of its run in memory and writes them whole, numbers the folders
    of its sessions from what it found at its start, and clears what it is about to make again. Two commands
    at work in one folder do each of these against the other. A run can stand still for hours while it waits for
    a provider that refused a session, and its folder then looks like that of a command that has ended. So the command
    holds a lock beside the folder, as the runner holds one in its instance (runtime_support.InstanceLock):
    the operating system frees it when the command ends or dies, and the command takes the file away with it."""
    folder = Path(folder).resolve()
    lock = InstanceLock(folder.with_name(folder.name + '.lock'))
    lock.path.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.__enter__()
    except RuntimeError:
        raise Held(f'another command is at work in {folder} and holds {lock.path}. It goes on by itself, also '
                   'while it waits for a provider that refused a session; give the command again when it has '
                   'ended') from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)
        try:
            lock.path.unlink()
        except OSError:
            pass  # a command that is starting has the file open at this moment; a later command removes it


def interrupt_on_termination():
    """Have a request to end the command, SIGTERM, interrupt it as Ctrl-C does. The command's process calls this once.

    A session's CLI is started apart from the command's process group (popen_options), and what ends it with the
    command is the command itself: an interrupt ends the sessions that run (launch, interrupt), and the caller then
    ends its compile service. The system does the same by itself on Windows alone, through the job of
    runtime_support.contain_session_processes. Elsewhere a command that SIGTERM ends without this handler leaves
    every session it had started at work to its end, on the account's usage and with nothing left to read what it
    writes. SIGTERM is what `kill` sends, and it is what remains for a command that a shell started in the
    background, where the shell can have set SIGINT to be ignored."""
    signal.signal(signal.SIGTERM, signal.default_int_handler)


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def collapsed(text):
    """The text with every run of whitespace replaced by one space."""
    return re.sub(r'\s+', ' ', text).strip()


def read_file(path):
    return Path(path).read_text(encoding='utf-8-sig').replace('\r\n', '\n')


def stopped_by_safeguard(folder, provider):
    """Whether a safeguard of the AI system ended the session in `folder` before it had finished.

    The sign is in what the CLI wrote to its standard output, cli.stdout.jsonl: the result of a turn
    that a refusal of the model ended (retention.model_refused, by which the research's runner knows
    such a refusal as well), with no response of a model to the session after it (cli_adapter.claude_answer).
    A call goes on after such a result when a command or an agent that the session left at work in the
    background ends: the CLI starts the session again, and a session that was answered again was not
    ended by the stop, so its output is read as any other. The sign is known for the Claude CLI only; a
    session of another provider is never taken to be stopped in this way. The exit code does not tell
    such a session from another that failed, and its folder `output` can hold files that the session
    wrote before it was stopped, so nothing of it is read."""
    stopped = False
    for event in events(Path(folder) / 'cli.stdout.jsonl'):
        if model_refused(event):
            stopped = True
        elif claude_answer(event):
            stopped = False
    return provider == 'claude' and stopped


class Sessions:
    """The sessions that a command launches, each in a folder of its own under <out>/sessions, and the log <out>/log.json.

    `instance` is a folder with settings.json, from which the CLIs and the models are taken: `writer` is
    the first entry of `models`, `assessor` the first entry of the role `review`, or of `models` when the
    settings name none. `parallel` bounds the sessions that side_by_side runs at a time. `gate`, when it
    is given, is a semaphore that bounds the CLI processes of every object that shares it: launch holds it
    while the process of a session runs, and not while it waits for a provider that refused the session. With `dry`
    the log is kept in memory and not written."""

    def __init__(self, instance, out, parallel=PARALLEL, dry=False, gate=None):
        self.instance, self.out = Path(instance).resolve(), Path(out).resolve()
        self.settings = load_settings(self.instance)
        first = self.settings['models'][0]
        self.writer = {'model': first['model'], 'effort': first['effort']}
        self.assessor = self.settings['roles'].get('review', self.settings['models'])[0]
        self.parallel, self.dry, self.gate = max(1, int(parallel)), dry, gate
        # Sessions that run side by side share the log and the numbering of their folders.
        self.lock = threading.RLock()
        self.stopping, self.running = threading.Event(), set()
        self.log = read_json(self.out / 'log.json') if (self.out / 'log.json').is_file() else []
        # The checks that were not made, because a safeguard of the AI system stopped every session that had the
        # task (session): each with the kind of the session, its section, what the check speaks for ("about"),
        # the words that name it in a report ("what"), and the number of attempts. Kept in <out>/not-done.json.
        self.undone = read_json(self.out / 'not-done.json') if (self.out / 'not-done.json').is_file() else []
        numbers = [int(match[0]) for path in (self.out / 'sessions').iterdir() if (match := re.match(r'\d+', path.name))] \
            if (self.out / 'sessions').is_dir() else []
        self.count = max(numbers, default=0)

    def event(self, name, **fields):
        with self.lock:
            self.log.append({'event': name, 'at': time.strftime('%Y-%m-%d %H:%M:%S'), **fields})
            if not self.dry:
                write_json(self.out / 'log.json', self.log)

    def launch(self, kind, prompt, files, choice, section=None, servers=None):
        """One session in its own folder: its prompt and its files are written, the CLI runs to its end.

        `files` maps a path under the folder to its content, a text or bytes. `servers` are the MCP
        servers of the session; without them it has none. Returns the folder.

        A session that its provider refuses is waited for and started again, in the same folder and
        with the same model, LIMIT_WAITS times at the most. A refusal can cut off a session that has
        written into `output` or changed the files it was given, so each new start finds the folder as
        the first start found it. The refusals are those that retention.refusal tells, by which the research's
        runner knows them as well: the usage limit of the account, a model for which the provider has
        no capacity, and a model that asks for usage credits. The wait lasts until the reset that the
        provider named for a usage limit, and for retry_max_seconds of the settings where none is
        named. A refusal of the model itself is none of these: a safeguard stopped that session, and
        `session` starts it again (stopped_by_safeguard). When the provider still refuses the last
        start, Refused is raised."""
        with self.lock:
            if self.stopping.is_set():
                raise Stop('the command was interrupted')
            self.count += 1
            folder = self.out / 'sessions' / f"{self.count:02d}-{kind}{'-' + section if section else ''}"
            (folder / 'output').mkdir(parents=True)
        provider = provider_for_model(choice['model'])
        for waits in range(LIMIT_WAITS + 1):
            # Every start finds the folder as the first start found it. A start that the provider refused may have
            # written into `output` before it was cut off, and changed the files it was given, as a session that
            # edits the library in place does; the session that starts now knows nothing of that work.
            if waits:
                remove_tree(folder)
                (folder / 'output').mkdir(parents=True)
            for name, content in files.items():
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    (folder / name).write_bytes(content)
                else:
                    write_text(folder / name, content)
            write_text(folder / 'prompt.txt', prompt)
            write_json(folder / 'session.json', {'kind': kind, 'section': section, **choice})
            # The gate is held from here to the end of the process, so that the sessions of everything that shares
            # it are bounded together. It is given back before a wait for the provider, which can last hours.
            while self.gate is not None and not self.gate.acquire(timeout=0.5):
                if self.stopping.is_set():
                    raise Stop('the command was interrupted')
            try:
                command = worker_command(self.settings['cli'][provider], choice['model'], choice['effort'], folder,
                                         servers or {}, withheld=SELF_SCHEDULING)
                started = time.time()
                try:
                    with (folder / 'prompt.txt').open('rb') as inp, (folder / 'cli.stdout.jsonl').open('wb') as out, \
                            (folder / 'cli.stderr.log').open('wb') as err:
                        process = subprocess.Popen(command.argv, cwd=command.cwd, env=worker_environment(), stdin=inp,
                                                   stdout=out, stderr=err, shell=False, **popen_options())
                        with self.lock:
                            self.running.add(process)
                            if self.stopping.is_set():  # the interrupt came before this process existed
                                process.kill()
                        try:
                            # A wait with an end, made again until the process has ended. On Windows an interrupt
                            # does not end a wait of this thread; it is raised when the wait has ended, which for a
                            # wait without an end is when the session has come to its end by itself.
                            while True:
                                try:
                                    code = process.wait(timeout=0.5)
                                    break
                                except subprocess.TimeoutExpired:
                                    pass
                        except BaseException:  # the command is interrupted while this thread waits: the session ends with it
                            process.kill()
                            process.wait()
                            raise
                        finally:
                            with self.lock:
                                self.running.discard(process)
                except OSError as exc:
                    raise Stop(f'the {kind} session could not be started: {exc}')
            finally:
                if self.gate is not None:
                    self.gate.release()
            if self.stopping.is_set():
                raise Stop('the command was interrupted')
            # The refusals of the provider that are waited for. A refusal of the model itself is none of them: a
            # safeguard stopped that session, and `session` starts it again and counts it.
            refused = refusal(folder, provider, choice['model'], started, self.settings['retry_max_seconds'])
            if refused is not None and refused['reason'] == 'model_refusal':
                refused = None
            until = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(refused['until'])) if refused else None
            self.event('session', folder=folder.relative_to(self.out).as_posix(), kind=kind, section=section, **choice,
                       exit_code=code, seconds=round(time.time() - started, 1),
                       refused=refused['reason'] if refused else None, refused_until=until)
            if refused is None:
                return folder
            # The same session is started again when the wait ends. After the last start nothing is waited for. The
            # wait is made in pieces, each with an end, so that an interrupt reaches this thread, as above.
            while waits < LIMIT_WAITS:
                left = refused['until'] - time.time()
                if self.stopping.wait(max(0.0, min(left, 0.5))):
                    raise Stop('the command was interrupted')
                if left <= 0:
                    break
        task = kind + (f' ({section})' if section else '')
        count = ('the only attempt' if not LIMIT_WAITS else 'both attempts' if LIMIT_WAITS == 1
                 else f'all {LIMIT_WAITS + 1} attempts')
        raise Refused(f"The provider refused {count} to start {task} on {choice['model']}. "
                      f"The last refusal was {refused['reason']} ({REFUSAL_REASONS[refused['reason']]}). "
                      f"See the CLI logs in {folder.relative_to(self.out).as_posix()}.", todo=REFUSED)

    def session(self, kind, prompt, files, read, choice, section=None, attempts=SESSION_ATTEMPTS, servers=None,
                check=None):
        """Launch sessions for one task until one leaves output that `read` accepts; returns what `read` returns.

        `read` is given the folder `output` of the session and returns what the caller wants, or raises
        Unusable with the reasons. Production retries get those reasons and copies of rejected files.
        An independent reader gets neither, since a diagnostic can reveal an earlier verdict.

        A session that a safeguard of the AI system stopped (stopped_by_safeguard) is another case. Its
        output is not read, and the session is started again as it was: with the same prompt and the
        same files, and without a word about the stop. It counts among the `attempts`. When every
        attempt was stopped, what follows depends on the task. A task that makes something the run
        needs stops the run. A task that is a check of what the run has made is given `check`: a
        mapping from each thing the check speaks for (None when that is the whole of what the session
        is given, otherwise for example the label of a statement) to the words that name the check
        in a report. Each of them is then recorded as not done (`undone`, <out>/not-done.json), and
        None is returned in the place of what `read` returns. A check that is made later for the same
        thing takes the record away, since it speaks for the text as it then stands."""
        problems, previous, stopped, died = None, {}, [], 0
        provider = provider_for_model(choice['model'])
        for _ in range(attempts):
            text = prompt
            if problems is not None:
                text += READ_AGAIN if kind in INDEPENDENT_READINGS else AGAIN.format(
                    problems='\n'.join('- ' + p for p in problems), left=LEFT[bool(previous)])
            folder = self.launch(kind, text, {**files, **previous}, choice, section, servers)
            if stopped_by_safeguard(folder, provider):
                stopped.append(folder.relative_to(self.out).as_posix())
                self.event('safeguard', folder=stopped[-1], kind=kind, section=section)
                continue
            # A CLI that failed with empty output/ gives us no submitted files to judge, even if it edited inputs.
            # Its exit code is in the `session` event that `launch` wrote for this folder.
            name = folder.relative_to(self.out).as_posix()
            with self.lock:
                code = next(event['exit_code'] for event in reversed(self.log)
                            if event['event'] == 'session' and event['folder'] == name)
            died += bool(code) and not any((folder / 'output').iterdir())
            try:
                result = read(folder / 'output')
            except Unusable as exc:
                problems = exc.problems
            except (TypeError, KeyError, AttributeError, UnicodeDecodeError) as exc:
                problems = [f'Could not read the output ({type(exc).__name__}: {exc})']
            else:
                if check is not None:
                    self.record_undone(kind, section, check, None)
                return result
            self.event('check', check='output of the ' + kind + ' session', problems=problems)
            if kind in INDEPENDENT_READINGS:
                # The operator can inspect the detailed diagnostics in the run log.
                continue
            previous = {'previous-output/' + path.relative_to(folder / 'output').as_posix():
                        path.read_text(encoding='utf-8', errors='replace')
                        for path in sorted((folder / 'output').rglob('*')) if path.is_file()}
        if len(stopped) < attempts:
            died = died == attempts - len(stopped)
            task = kind + (f' ({section})' if section else '')
            detail = f' A safeguard stopped {len(stopped)} of these attempts.' if stopped else ''
            if died:
                detail += ' For every attempt checked, the CLI exited with an error and output/ was empty.'
            raise Unmade(f'No usable output for {task} after {attempts} attempts.{detail}\n'
                         + '; '.join(problems), todo=DIED if died else NO_OUTPUT, died=died)
        if check is None:
            task = kind + (f' ({section})' if section else '')
            count = 'both attempts' if attempts == 2 else f'all {attempts} attempts'
            raise Stop(f'A model safeguard stopped {count} at {task}. The CLI reported a refusal. '
                       'The run needs this result to continue. See ' + ', '.join(stopped) + '.', todo=STOPPED)
        self.record_undone(kind, section, check, attempts)
        self.event('not done', kind=kind, section=section, checks=list(check.values()), attempts=attempts, sessions=stopped)
        return None

    def record_undone(self, kind, section, check, attempts):
        """Record the checks of `check` as not done after `attempts` stopped sessions, or with None as made after all."""
        with self.lock:
            left = [entry for entry in self.undone
                    if (entry['kind'], entry['section']) != (kind, section) or entry['about'] not in check]
            if attempts is not None:
                left += [{'kind': kind, 'section': section, 'about': about, 'what': what, 'attempts': attempts}
                         for about, what in check.items()]
            if left != self.undone:
                self.undone = left
                if not self.dry:
                    write_json(self.out / 'not-done.json', self.undone)

    def interrupt(self):
        """The command is being stopped from outside: the sessions that run end with it, and no other is started."""
        self.stopping.set()
        with self.lock:
            for process in list(self.running):
                process.kill()

    def side_by_side(self, tasks):
        """Run tasks that do not depend on each other, up to `parallel` at a time; their results, in the order of the tasks.

        Each task keeps on disk what it makes, as soon as it has made it. When one fails for good, the
        tasks that have not begun are not begun, those that are running come to their end and keep
        what they make, and only then is the failure raised, so that a later --resume finds all of it."""
        if len(tasks) < 2 or self.parallel < 2:
            return [task() for task in tasks]
        failed = threading.Event()

        def run(task):
            if failed.is_set() or self.stopping.is_set():
                return None
            try:
                return task()
            except BaseException:
                failed.set()
                raise

        pool = ThreadPoolExecutor(max_workers=min(self.parallel, len(tasks)))
        futures = [pool.submit(run, task) for task in tasks]
        try:
            while wait(futures, timeout=0.5).not_done:  # a wait with an end, so that an interrupt reaches this thread
                pass
        except BaseException:
            self.interrupt()
            pool.shutdown(wait=True)
            raise
        pool.shutdown()
        for future in futures:
            if future.exception() is not None:
                raise future.exception()
        return [future.result() for future in futures]

    @staticmethod
    def load(path, kind=dict):
        """The JSON that a session left at `path`, an object or with `kind=list` an array; Unusable when it is not there."""
        if not path.is_file():
            raise Unusable([f'output/{path.name} was not written'])
        try:
            data = json.loads(read_file(path))
        except ValueError as exc:
            raise Unusable([f'output/{path.name} is not JSON: {exc}'])
        if not isinstance(data, kind):
            raise Unusable([f"output/{path.name} must contain a JSON {'object' if kind is dict else 'array'}"])
        return data
