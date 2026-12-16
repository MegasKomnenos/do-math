"""Run paper and package sessions, handle provider waits and check the files each session returns."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
import json
import os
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

SESSION_ATTEMPTS = 2   # Default number of attempts to obtain usable output for one task.
PARALLEL = 4           # Default limit on concurrent sessions.
LIMIT_WAITS = 12       # Provider retries within one attempt (Sessions.launch).
NO_OUTPUT = ('Leave the session files intact. The reported problems come from the last output check, '
             'in {folder}. Compare prompt.txt with output/ there. '
             'Check the CLI logs for an interruption or other failure before continuing the run.')
DIED = ('Use the session entries in log.json under {run} to find the folders for this task. In each folder, '
        'check cli.stderr.log and cli.stdout.jsonl. Resolve any reported login, network or memory problem '
        'before continuing the run.')
STOPPED = ('Inspect prompt.txt and the CLI logs in the session folders listed above. Leave the files intact. '
           'When you continue the run, the command retries this required task.')
REFUSED = ('Wait until the provider can run this model again before continuing. Check the session entries '
           'in log.json for the reason (refused) and the time when the command could retry (refused_until). '
           'If the model requires usage credits, check whether the account has enough to continue. '
           'After each provider wait, the command starts over in the same folder with the original inputs. '
           'Only the last attempt’s files remain there. The command ignores output from refused attempts.')
REFUSAL_REASONS = {
    'usage_limit': 'the account or model reached a usage limit',
    'model_capacity': 'the provider lacked capacity for the model',
    'model_requires_usage_credits': 'the model requires usage credits',
}
# A pending reminder can keep Claude running after the task is complete. The
# command cannot collect the output until the CLI exits, so withhold tools that
# schedule callbacks. Subagents and background commands can still report back.
SELF_SCHEDULING = ('ScheduleWakeup', 'CronCreate', 'CronDelete', 'CronList', 'Monitor')
AGAIN = '''

## Retrying this task

The program reported the following problems with an earlier attempt.

{problems}

{left}Complete the original assignment and put all the requested files in `output/`. \
Check their contents, names and formats against the instructions above.
'''
# Assessor tasks include source and draft checks that cannot be skipped. Keep independence
# separate from the check argument, which determines whether the run can proceed without a result.
INDEPENDENT_READINGS = {
    'read', 'likeness', 'changes', 'compare', 'cover', 'place',
    'selection-read', 'records-compare', 'sources', 'draft-compare', 'history-read', 'package-read',
}
READ_AGAIN = '''

## Retrying this task

The program could not use the previous submission. Make your own assessment of the full assignment using the \
materials specified above. Check that `output/` contains every required file in the requested format.
'''
LEFT = {True: 'The `previous-output/` folder contains text copies of the earlier submission. '
              'Use them to investigate the reported problems. Check anything you reuse against the supplied inputs. '
              'The text copies can have different line endings. When you need an exact copy, use the source '
              'specified in the assignment.\n\n',
        False: 'That attempt left no files in `output/`. '}


class Stop(Exception):
    """Stop the command and explain why. Use `todo` for any special recovery instructions."""

    def __init__(self, message='', todo=None):
        super().__init__(message)
        self.todo = todo


class Unusable(Exception):
    """The submission failed validation. Only production retries receive the diagnostics."""

    def __init__(self, problems):
        super().__init__('; '.join(problems))
        self.problems = list(problems)


class Held(Stop):
    """Another command holds the lock for this run."""


class Refused(Stop):
    """The provider refused every launch of this attempt, including the last retry."""


class Unmade(Stop):
    """At least one attempt reached the output check, but none produced usable output.

    Set `died` when every checked attempt exited with an error and an empty output/
    folder. Callers can then distinguish a CLI failure from a rejected submission.
    """

    def __init__(self, message='', todo=None, died=False):
        super().__init__(message, todo)
        self.died = died


@contextmanager
def alone(folder):
    """Keep two commands from updating the same run simultaneously.

    Each process keeps its own state and log in memory, allocates session
    numbers and can clear files it plans to regenerate. A log can stay quiet
    for hours during a provider wait. Use a lock beside the run folder so even
    a command rebuilding that folder cannot start until the first one exits.
    The operating system releases the lock if its holder dies."""
    folder = Path(folder).resolve()
    lock = InstanceLock(folder.with_name(folder.name + '.lock'))
    lock.path.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.__enter__()
    except RuntimeError:
        raise Held(f'This run cannot start because another command is at work in {folder} and holds {lock.path}. '
                   'It may be waiting for the provider, which can leave the log unchanged for hours. '
                   'Check log.json in the run folder. Wait for the command to exit and check its result '
                   'before deciding whether to continue the run.') from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)
        # On POSIX another command may already hold this file's lock.
        # Unlinking it would let a third command lock a new file at the same path.
        if os.name == 'nt':
            try:
                lock.path.unlink()
            except OSError:
                pass  # Another command may already have the file open.


def interrupt_on_termination():
    """Handle SIGTERM like Ctrl-C so an interrupted command stops its sessions.

    The CLIs run in separate process groups. Without this handler, terminating
    the parent on Linux could leave them consuming account resources with no
    process to collect their results. A background shell may ignore SIGINT.
    On Windows, job containment also stops children when the command exits."""
    signal.signal(signal.SIGTERM, signal.default_int_handler)


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def collapsed(text):
    """The text with every run of whitespace replaced by one space."""
    return re.sub(r'\s+', ' ', text).strip()


def read_file(path):
    return Path(path).read_text(encoding='utf-8-sig').replace('\r\n', '\n')


def stopped_by_safeguard(folder, provider):
    """Return whether a Claude model refusal ended this session.

    A background task can wake the session after a refusal. If the model
    answers again, check the output normally. Otherwise ignore even files
    written before the refusal. The exit code alone cannot distinguish a
    refusal from another failure. We check for this signal only on Claude."""
    if provider != 'claude':
        return False
    stopped = False
    for event in events(Path(folder) / 'cli.stdout.jsonl'):
        if model_refused(event):
            stopped = True
        elif claude_answer(event):
            stopped = False
    return stopped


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
        """Run one session and return its folder under <out>/sessions.

        Write the supplied text or bytes at each relative path in files. Give
        the CLI only the MCP servers the caller supplied.

        A usage limit, capacity shortage or credit requirement can interrupt a
        session after it has edited its inputs. Recreate the folder from the
        original inputs on every provider retry. Keep the same model and use
        the deadline from retention.refusal. Release the shared gate while
        waiting. Raise Refused after LIMIT_WAITS retries.

        A model refusal follows a different path. Return the folder so session
        can decide whether the conversation stopped and count the attempt."""
        with self.lock:
            if self.stopping.is_set():
                raise Stop('the command was interrupted')
            self.count += 1
            folder = self.out / 'sessions' / f"{self.count:02d}-{kind}{'-' + section if section else ''}"
            (folder / 'output').mkdir(parents=True)
        provider = provider_for_model(choice['model'])
        for waits in range(LIMIT_WAITS + 1):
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
                            # On Windows an interrupt may reach this thread only after wait returns.
                            # Poll so cancellation need not wait for the whole session.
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
            # Leave model refusals to session(). Only provider limits trigger a wait here.
            refused = refusal(folder, provider, choice['model'], started, self.settings['retry_max_seconds'])
            if refused is not None and refused['reason'] == 'model_refusal':
                refused = None
            until = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(refused['until'])) if refused else None
            self.event('session', folder=folder.relative_to(self.out).as_posix(), kind=kind, section=section, **choice,
                       exit_code=code, seconds=round(time.time() - started, 1),
                       refused=refused['reason'] if refused else None, refused_until=until)
            if refused is None:
                return folder
            # Keep the wait interruptible. Skip it after the final refusal.
            while waits < LIMIT_WAITS:
                left = refused['until'] - time.time()
                if self.stopping.wait(max(0.0, min(left, 0.5))):
                    raise Stop('the command was interrupted')
                if left <= 0:
                    break
        task = kind + (f' ({section})' if section else '')
        count = ('the only attempt' if not LIMIT_WAITS else 'both attempts' if LIMIT_WAITS == 1
                 else f'all {LIMIT_WAITS + 1} attempts')
        raise Refused(f"The provider refused {count} at {task} on {choice['model']}. "
                      f"The last refusal was {refused['reason']} ({REFUSAL_REASONS[refused['reason']]}). "
                      f"See the CLI logs in {folder.as_posix()}. The run log is {self.out.as_posix()}/log.json.", todo=REFUSED)

    def session(self, kind, prompt, files, read, choice, section=None, attempts=SESSION_ATTEMPTS, servers=None,
                check=None, check_versions=None):
        """Return the first submission accepted by `read`, up to the configured attempt limit.

        Pass each session's output folder to `read`. Production retries get the reported
        problems and text copies of the rejected files. Independent readers get neither,
        since a diagnostic can reveal an earlier verdict.

        If a safeguard stops a session, ignore its output and count the attempt. The next
        session receives the same inputs as the one that stopped.

        If a safeguard stops every attempt, the run stops unless the caller supplied `check`.
        That mapping describes each check the caller can skip. A key of None means the check
        covers the whole assignment. Record each skipped item in <out>/not-done.json and
        return None. A later successful check of the same item removes it from that list."""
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
            last_checked = folder.as_posix()
            self.event('check', check='output of the ' + kind + ' session', folder=name, problems=problems)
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
                         + '; '.join(problems), todo=DIED.format(run=self.out.as_posix()) if died else
                         NO_OUTPUT.format(folder=last_checked), died=died)
        if check is None:
            task = kind + (f' ({section})' if section else '')
            count = 'both attempts' if attempts == 2 else f'all {attempts} attempts'
            raise Stop(f'A model safeguard stopped {count} at {task}. The CLI reported a refusal. '
                       'The run needs this result to continue. See ' + ', '.join(stopped)
                       + f' under {self.out.as_posix()}.', todo=STOPPED)
        self.record_undone(kind, section, check, attempts, check_versions)
        self.event('not done', kind=kind, section=section, checks=list(check.values()), attempts=attempts, sessions=stopped)
        return None

    def record_undone(self, kind, section, check, attempts, versions=None):
        """Record skipped checks, or clear their entries when a later attempt succeeds."""
        with self.lock:
            left = [entry for entry in self.undone
                    if (entry['kind'], entry['section']) != (kind, section) or entry['about'] not in check]
            if attempts is not None:
                left += [{'kind': kind, 'section': section, 'about': about, 'what': what, 'attempts': attempts,
                          **({'version': versions[about]} if versions is not None else {})}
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
        """Run independent tasks up to the parallel limit and return results in input order.

        On failure, skip tasks that have yet to start and let running tasks
        finish saving their results for a later resumption before raising the error."""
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
