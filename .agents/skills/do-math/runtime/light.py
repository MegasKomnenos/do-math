"""One light session: a call of the Claude CLI in print mode that reads a text and answers one request.

The search over the index of the canon and the blind descent test (search.py) read on a session's behalf
through such calls. A light session is no session of the research. The runner does not know it, it has no
folder under sessions/, it does not count against `max_sessions`, and nothing resumes it. It has no tools
and no MCP servers, so it can read nothing but what it is given and can change nothing. What it is given is
a system prompt, which holds the instructions and the text to read, and a request on its standard input.

The text to read stands in the system prompt because the provider keeps a system prompt it has read in a
cache. Measured on this CLI (2.1.332): a second call with the same system prompt read it from that cache,
with the same request and with another one, and the CLI asked for a cache that lasts an hour. A part of
the index that has not changed since an earlier search is therefore read at the price of a cached read.
"""
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import re
import subprocess
import threading
import time

from cli_adapter import Command, provider_for_model
from launch import worker_command, worker_environment
from retention import events, refusal, report_totals
from runtime_support import InstanceLock, popen_options, write_text

# The most tokens a light session may write, its reasoning included. A worker of the research may write
# 128,000 (launch.MAX_OUTPUT_TOKENS). A light session is launched without the `[1m]` suffix, and a provider
# that holds such a model to a window of 200,000 tokens refuses a request whose text and whose permitted
# answer together exceed the window. The text of a part is cut so that it and this number fit (search.PART_CHARS).
# An answer is a short JSON object, and the reasoning before it has stayed below 2,000 tokens at low effort.
OUTPUT_TOKENS = 32_000
# Seconds after which a light session that has not ended is ended: the longest that a session which writes
# all it may write (OUTPUT_TOKENS) takes at the slowest rate measured, after the longest start measured. A
# session that hangs would otherwise hold its slot, and with it the searches of the whole instance, for as
# long as it hangs. Measured on the 7,149 light sessions of one research (CLI 2.1.332, sonnet at medium
# effort): a session took 2 seconds and one more for each 144 tokens it wrote; the slowest wrote 59 tokens a
# second (one in a thousand was slower than 60), and the longest took 27 seconds; the slowest start, a part
# of 156,000 tokens read without the cache, took 12 seconds. A session that has run longer than this is
# stuck, whatever it was given to write.
START_SECONDS = 12
SLOWEST_TOKENS_PER_SECOND = 59
LIMIT_SECONDS = START_SECONDS + OUTPUT_TOKENS // SLOWEST_TOKENS_PER_SECOND
SLOT_POLL_SECONDS = 0.5


def command(executable, model, effort, folder, system):
    """The command of one light session, whose working folder is `folder` and whose system prompt is the file `system`.

    It is the command of a worker (launch.worker_command), which keeps out the operator's project and user
    settings, hooks, memories, plugins, slash commands and MCP servers, and writes worker-settings.json and
    worker-mcp.json into `folder` to do so. To that it adds: no built-in tool at all; the system prompt taken
    from a file, in place of the CLI's own, since a part of the index is far longer than a command line may
    be; and no conversation kept on the disk, since a light session is never resumed and its transcript, in
    the operator's profile, would hold a copy of every part it read. The `[1m]` that a worker's model
    carries is taken off: a part is far below 200,000 tokens."""
    if provider_for_model(model) != 'claude':
        raise ValueError(f'a light session runs on the Claude CLI and takes a model claude/<model>; got {model!r}')
    base = worker_command(executable, model, effort, folder)
    argv = list(base.argv)
    place = argv.index('--model') + 1
    argv[place] = re.sub(r'\[(?:1m|200k)\]$', '', argv[place], flags=re.IGNORECASE)
    argv += ['--tools', '', '--system-prompt-file', str(system), '--no-session-persistence']
    return Command('claude', argv, base.cwd)


def environment():
    """The environment of a light session's CLI: a worker's, with the smaller cap on what it writes (OUTPUT_TOKENS)."""
    values = worker_environment()
    values['CLAUDE_CODE_MAX_OUTPUT_TOKENS'] = str(OUTPUT_TOKENS)
    return values


@contextmanager
def slot(folder, parallel, name='slot'):
    """Hold one of `parallel` slots, waiting until one is free. `folder` holds the lock files <name>-<n>.lock.

    Every search and every blind test whose files are kept in the instance takes its slots from the same
    folder, <instance>/runner/search, so the light sessions of all of them together are bounded, whichever
    processes run them. A command that the operator gives with `--out` keeps its files in the folder it
    names, and its slots and its turn with them (search.home_of): it is bounded by `parallel` within that
    folder and stands outside the bound of the instance. A slot is a lock of the operating system on its
    file (runtime_support.InstanceLock), which the system frees when the process that holds it ends or
    dies. The system states no time by which it has done so, and a process that waits for a slot finds it
    free at one of its next looks. So no slot stays taken by a process that is gone, and none has to be
    judged stale. Two threads of one process hold two slots as two processes do, since each opens the file
    for itself.

    Under the name `slot` these are the slots of the light sessions (run). Under the name `turn` the
    processes that do the work of the searches take their turns from the same folder by the same
    means (search.work), so that no more than `parallel` of them hold the research of the instance in
    memory at one time.

    What the number bounds is the light sessions whose slots are held, and the slot is held by the process
    that started the CLI, not by the CLI. When that process is ended from outside while a CLI runs, the
    system frees its slot, and the CLI runs on to the end of its call unless something else ends it. One
    thing does: a research session has a job on Windows, in which every process it starts runs
    (runtime_support.contain_session_processes), and when the session ends the system ends every process
    of the job together, the CLI among them. That holds when the session ends. It does not hold when the
    process that started the CLI is ended alone while its session lives, and it does not hold for a
    process in no such job, as one started by a command of the operator. In both cases the CLI is left
    running, and for that time one light session more than `parallel` allows can run for each CLI so left.
    Nothing here ends such a CLI, and nothing ends it at LIMIT_SECONDS, which the process that is gone
    would have enforced."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        for number in range(max(1, int(parallel))):
            lock = InstanceLock(folder / f'{name}-{number}.lock', holder='light session')
            try:
                lock.__enter__()
            except RuntimeError:
                continue
            try:
                yield number
            finally:
                lock.__exit__(None, None, None)
            return
        time.sleep(SLOT_POLL_SECONDS)


def result_event(folder):
    """The report with which the CLI ended the call whose streams are in `folder`, or None when it wrote none.

    The CLI in print mode ends a call with one event of the type `result`. It carries the final answer as
    text (`result`), whether the call ended in an error (`is_error`), and the use of the call
    (`total_cost_usd`, `modelUsage`, `duration_ms`). A CLI that was ended or that died wrote none."""
    found = None
    for event in events(Path(folder) / 'cli.stdout.jsonl'):
        if event.get('type') == 'result':
            found = event
    return found


def usage_of(event, seconds):
    """What a `result` event says the call used: tokens by kind, `cost_usd` and `seconds`.

    The kinds of tokens and the cost are those that the totals of a research session count, and one
    function reads them from a report for both (retention.report_totals), so that the two can be added up
    side by side. The cost is the CLI's own estimate. `seconds` is the CLI's `duration_ms`, and the time
    measured around the process where the event has none or there is no event."""
    event = event or {}
    tokens, cost = report_totals(event, 'claude')
    duration = event.get('duration_ms')
    return {'tokens': tokens, 'cost_usd': cost,
            'seconds': round(duration / 1000, 1) if type(duration) in (int, float) else round(seconds, 1)}


def error_said(event):
    """What the CLI said of the error with which it ended a call or a turn, whole and on one line: the `result` of
    its `result` event, the `subtype` where that event has no `result`, and "(no message)" where it has neither."""
    return ' '.join(str(event.get('result') or event.get('subtype') or '').split()) or '(no message)'


def run(folder, system, request, *, executable, model, effort, slots, parallel, retry_seconds):
    """Run one light session to its end and say what came of it.

    `folder` becomes the session's working folder and keeps request.txt and the CLI's streams,
    cli.stdout.jsonl and cli.stderr.log. `system` is the file with the system prompt, `request` the text
    for the standard input. `slots` is the folder of the slot files and `parallel` their number; a slot
    is held while the CLI runs and at no other time.

    Returns a mapping with exactly one of `text`, `refused` and `error` not None:
        text      the final answer, when the CLI ended the call with one;
        refused   {'reason', 'until'} when the provider or the model refused the session, as
                  retention.refusal tells it and as the runner knows a refusal: `usage_limit`,
                  `model_requires_usage_credits` or `model_refusal`. `until` is the time, in Unix
                  seconds, from which another session may be tried. Nothing is waited for here;
        error     a sentence, when the CLI could not be started, ended without an answer or ended in
                  an error of another kind, or was ended at LIMIT_SECONDS;
    and with `exit_code` (None for a CLI that was not started or was ended here) and `usage` (usage_of)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    write_text(folder / 'request.txt', request)
    line = command(executable, model, effort, folder, system)
    outcome = {'text': None, 'refused': None, 'error': None, 'exit_code': None, 'usage': usage_of(None, 0.0)}
    with slot(slots, parallel):
        started = time.time()
        try:
            with (folder / 'request.txt').open('rb') as inp, (folder / 'cli.stdout.jsonl').open('wb') as out, \
                    (folder / 'cli.stderr.log').open('wb') as err:
                process = subprocess.Popen(line.argv, cwd=line.cwd, env=environment(), stdin=inp, stdout=out,
                                           stderr=err, shell=False, **popen_options())
                try:
                    outcome['exit_code'] = process.wait(timeout=LIMIT_SECONDS)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                except BaseException:  # the process that waits here is being ended: the CLI ends with it
                    process.kill()
                    process.wait()
                    raise
        except OSError as exc:
            outcome['error'] = f'the Claude CLI could not be started: {exc}'
            return outcome
        seconds = time.time() - started
    event = result_event(folder)
    outcome['usage'] = usage_of(event, seconds)
    refused = refusal(folder, 'claude', model, started, retry_seconds)
    text = event.get('result') if event and event.get('is_error') is not True else None
    if refused is not None:
        outcome['refused'] = {'reason': refused['reason'], 'until': refused['until']}
    elif isinstance(text, str) and text.strip():
        outcome['text'] = text
    elif outcome['exit_code'] is None:
        outcome['error'] = f'the light session had not ended after {LIMIT_SECONDS} seconds and was ended'
    elif event is None:
        outcome['error'] = (f"the Claude CLI ended with exit code {outcome['exit_code']} and reported no result; "
                            f'what it wrote is in {folder}')
    elif event.get('is_error') is True:
        outcome['error'] = f'the Claude CLI ended the session with an error: {error_said(event)}'
    else:
        outcome['error'] = 'the light session ended without an answer'
    return outcome


# The window of the model a light session reads with, in tokens, and how many characters a token is taken to
# be where a text is measured before it is sent: 2.5, the densest measured on the index of one research
# (search.PART_CHARS). A session that answers several requests in turns of its own holds the part, every
# request asked so far and every answer given so far; run_turns asks no further request where that, the next
# request and the most it may write (OUTPUT_TOKENS) would no longer fit.
WINDOW_TOKENS = 200_000
CHARS_PER_TOKEN = 2.5
TURN_POLL_SECONDS = 0.2


def results(folder):
    """The `result` events the CLI has written into the streams of `folder` so far, in order."""
    return [event for event in events(Path(folder) / 'cli.stdout.jsonl') if event.get('type') == 'result']


def run_turns(folder, system, requests, *, executable, model, effort, slots, parallel, retry_seconds):
    """One light session that answers `requests`, each in a turn of its own, one after another.

    Several searches that wait for the same part at the same time are answered from one reading of it
    (search.read_joint). Asked in one message, the requests drew fewer hits each than each drew alone (replays
    of four recorded requests: about a third fewer in the canon); asked in turns of their own, each is answered
    by itself, and the part, which stands in the system prompt, is read from the provider's cache at each turn.
    One session also starts one CLI, which on a busy machine took about thirteen seconds of a slot beside the
    seconds the provider took. A turn is asked once the answer to the one before has come.

    Returns (answered, usage, exit_code): for each request that was asked, in order, a mapping with exactly
    one of `text`, `refused` and `error` not None, as run gives them; what the whole session used (usage_of:
    the CLI reports with each turn the use of the conversation so far, so the last report holds it); and the
    exit code of the CLI, None where it was ended here. A request that the window has no more room for, or that
    comes after a turn that failed, is not asked and has no entry: the caller asks it in another session. A
    turn that has not been answered LIMIT_SECONDS after it was asked ends the session."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    write_text(folder / 'request.txt', '\n'.join(json.dumps(text) for text in requests) + '\n')
    line = command(executable, model, effort, folder, system)
    argv = list(line.argv)
    argv[argv.index('--input-format') + 1] = 'stream-json'
    part = Path(system).stat().st_size / CHARS_PER_TOKEN
    answered, exit_code, ended, unwritten = [], None, False, False
    with (slot(slots, parallel) if slots is not None else nullcontext()):
        started = time.time()
        try:
            with (folder / 'cli.stdout.jsonl').open('wb') as out, (folder / 'cli.stderr.log').open('wb') as err:
                process = subprocess.Popen(argv, cwd=line.cwd, env=environment(), stdin=subprocess.PIPE, stdout=out,
                                           stderr=err, shell=False, **popen_options())
                try:
                    held = part  # what the conversation holds before the next request, in tokens
                    for text in requests:
                        if answered and held + len(text) / CHARS_PER_TOKEN + OUTPUT_TOKENS > WINDOW_TOKENS:
                            break
                        message = {'type': 'user', 'message': {'role': 'user', 'content': text}}
                        deadline = time.monotonic() + LIMIT_SECONDS
                        # Written by a thread: a pipe holds a few kilobytes, and the write of a longer message waits
                        # until the CLI reads, which a CLI that hangs never does; the deadline covers that wait too.
                        sent = []

                        def write(data=(json.dumps(message) + '\n').encode('utf-8')):
                            try:
                                process.stdin.write(data)
                                process.stdin.flush()
                                sent.append(True)
                            except (OSError, ValueError):
                                sent.append(False)

                        writer = threading.Thread(target=write, daemon=True)
                        writer.start()
                        writer.join(max(0.0, deadline - time.monotonic()))
                        if writer.is_alive():
                            # Ended with the CLI; the write fails then, unless a process the CLI started holds the
                            # pipe as well. The thread is not waited for, and the stream it writes to is not closed
                            # below, since closing waits for a write that is under way: so nothing here waits on that.
                            process.kill()
                            ended = unwritten = True
                        if sent != [True]:
                            answered.append({'text': None, 'refused': None, 'error': (
                                f'the light session had not taken the request after {LIMIT_SECONDS} seconds and was '
                                'ended' if time.monotonic() >= deadline else
                                'the light session ended before it took the request')})
                            break
                        while (len(results(folder)) <= len(answered) and process.poll() is None
                               and time.monotonic() < deadline):
                            time.sleep(TURN_POLL_SECONDS)
                        found = results(folder)
                        if len(found) <= len(answered):
                            ended = process.poll() is None
                            answered.append({'text': None, 'refused': None, 'error': (
                                f'the light session had not answered after {LIMIT_SECONDS} seconds and was ended'
                                if ended else f'the Claude CLI ended with exit code {process.poll()} and gave this '
                                f'request no answer; what it wrote is in {folder}')})
                            break
                        event = found[len(answered)]
                        reply = event.get('result') if event.get('is_error') is not True else None
                        if not (isinstance(reply, str) and reply.strip()):
                            answered.append({'text': None, 'refused': None, 'error': (
                                f'the Claude CLI ended the turn with an error: {error_said(event)}'
                                if event.get('is_error') is True else
                                'the light session ended the turn without an answer')})
                            break
                        answered.append({'text': reply, 'refused': None, 'error': None})
                        held += (len(text) + len(reply)) / CHARS_PER_TOKEN
                    if not unwritten:
                        try:
                            process.stdin.close()
                        except OSError:
                            pass
                    if ended:
                        process.kill()
                        process.wait()
                    else:
                        try:
                            exit_code = process.wait(timeout=60)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                except BaseException:  # the process that waits here is being ended: the CLI ends with it
                    process.kill()
                    process.wait()
                    raise
        except OSError as exc:
            return ([{'text': None, 'refused': None, 'error': f'the Claude CLI could not be started: {exc}'}],
                    usage_of(None, 0.0), None)
        seconds = time.time() - started
    found = results(folder)
    usage = usage_of(found[-1] if found else None, seconds)
    # Each turn reports its own time, where its use is the conversation's so far: the session's time is the sum.
    spent = [event.get('duration_ms') for event in found if type(event.get('duration_ms')) in (int, float)]
    if spent:
        usage['seconds'] = round(sum(spent) / 1000, 1)
    refused = refusal(folder, 'claude', model, started, retry_seconds)
    if refused is not None:
        # A refusal stands for the turn it stopped; the turns answered before it stand.
        answered = [turn for turn in answered if turn['text'] is not None] + [
            {'text': None, 'refused': {'reason': refused['reason'], 'until': refused['until']}, 'error': None}]
    if not answered:
        answered = [{'text': None, 'refused': None, 'error': f'the Claude CLI ended with exit code {exit_code} and '
                                                              f'answered no request; what it wrote is in {folder}'}]
    return answered, usage, exit_code
