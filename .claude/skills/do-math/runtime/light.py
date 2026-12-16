"""One light session: a call of the Claude CLI in print mode that reads a text and answers requests about it.

The search over the index of the canon and the blind descent test (search.py) read on a session's behalf
through such calls. A light session is no session of the research. The runner does not know it, it has no
folder under sessions/, it does not count against `max_sessions`, and nothing resumes it. It has no tools
and no MCP servers, so it can read nothing but what it is given and can change nothing. What it is given is
a system prompt, which holds the instructions and the text to read, and its requests on its standard input,
each as a message of its own, which it answers in a turn of its own (run_turns). The second reader of a
search is a call of the Codex CLI that is bound in the same way and answers one request (codex_turn).

The text to read stands in the system prompt because the provider keeps a system prompt it has read in a
cache. Measured on this CLI (2.1.332): a second call with the same system prompt read it from that cache,
with the same request and with another one, and the CLI asked for a cache that lasts an hour. A part of
the index that has not changed since an earlier search is therefore read at the price of a cached read.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import threading
import time

from cli_adapter import Command, provider_for_model, stream_event
from launch import WINDOW_SUFFIX, worker_command, worker_environment
from retention import events, refusal, report_totals, reported_totals
from runtime_support import InstanceLock, popen_options, write_text

# The most tokens a light session may write, its reasoning included. A worker of the research may write
# 128,000 (launch.MAX_OUTPUT_TOKENS). A light session is launched without the `[1m]` suffix, and a provider
# that holds such a model to a window of 200,000 tokens refuses a request whose text and whose permitted
# answer together exceed the window. The text of a part is cut so that it and this number fit (search.PART_CHARS).
OUTPUT_TOKENS = 32_000
# Seconds after a request was given to a light session at which the session is ended when it has not answered
# the request (run_turns), well beyond the time that an answer takes. A session that hangs would otherwise hold
# its slot, and with it the searches of the whole instance, for as long as it hangs.
LIMIT_SECONDS = 554
SLOT_POLL_SECONDS = 0.5


def command(executable, model, effort, folder, system):
    """The command of one light session, whose working folder is `folder` and whose system prompt is the file `system`.

    It is the command of a worker (launch.worker_command), which keeps out the operator's project and user
    settings, hooks, memories, plugins, slash commands and MCP servers, and writes worker-settings.json and
    worker-mcp.json into `folder` to do so. To that it adds: no built-in tool at all; the system prompt taken
    from a file, in place of the CLI's own, since a part of the index is far longer than a command line may
    be; and no conversation kept on the disk, since a light session is never resumed and its transcript, in
    the operator's profile, would hold a copy of every part it read. The `[1m]` that a worker's model
    carries is taken off: a part and what the session may write fit in 200,000 tokens (OUTPUT_TOKENS)."""
    if provider_for_model(model) != 'claude':
        raise ValueError(f'The primary reader requires a Claude model. Use claude/<model> instead of {model!r}.')
    base = worker_command(executable, model, effort, folder)
    argv = list(base.argv)
    place = argv.index('--model') + 1
    argv[place] = WINDOW_SUFFIX.sub('', argv[place])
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

    Under the name `slot` these are the slots of the light sessions: the process that has a part read holds
    one while the light sessions of that part run (search.read_joint, search.read_parts). Under the name
    `turn` the processes that do the work of the searches take their turns from the same folder by the same
    means (search.search_work), so that no more than `parallel` of them hold the research of the instance in
    memory at one time.

    A slot is held by the process that started the CLI and not by the CLI. So a CLI whose process was ended from
    outside runs on to the end of its call without a slot and without LIMIT_SECONDS, unless it runs in the job
    of a research session on Windows and that session ends (runtime_support.contain_session_processes)."""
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


def usage_of(event, seconds):
    """What a `result` event (results) says the call used, tokens by kind and `cost_usd`, with `seconds`, the time
    that the caller gives (run_turns).

    The kinds of tokens and the cost are those that the totals of a research session count, and one
    function reads them from a report for both (retention.report_totals), so that the two can be added up
    side by side. The cost is the CLI's own estimate."""
    tokens, cost = report_totals(event or {}, 'claude')
    return {'tokens': tokens, 'cost_usd': cost, 'seconds': round(seconds, 1)}


def error_said(event):
    """What the CLI said of the error with which it ended a turn, whole and on one line: the `result` of its
    `result` event, the `subtype` where that event has no `result`, and "(no message)" where it has neither."""
    return ' '.join(str(event.get('result') or event.get('subtype') or '').split()) or '(no message)'


# The window of the model a light session reads with, in tokens, and how many characters a token is taken to
# be where a text is measured before it is sent. A session that answers several requests in turns of its own
# holds the part, every request asked so far and every answer given so far; run_turns asks no further request
# where that, the next request and the most it may write (OUTPUT_TOKENS) would no longer fit.
WINDOW_TOKENS = 200_000
CHARS_PER_TOKEN = 2.5
TURN_POLL_SECONDS = 0.2
# Seconds for which the CLI of a light session is waited for once its input has been closed, after its last
# request was answered or a turn failed. A CLI ends by itself at the end of its input. One that has not ended
# by then is ended here: what it answered stands, and the slot that its caller holds comes free (run_turns).
END_SECONDS = 60


def results(folder):
    """The `result` events the CLI has written into the streams of `folder` so far, in order.

    The CLI in print mode ends each turn of a call with one event of the type `result`. It carries the final
    answer of the turn as text (`result`), whether the turn ended in an error (`is_error`), the use of the
    call so far (`total_cost_usd`, `modelUsage`) and the time of the turn (`duration_ms`). A CLI that was
    ended or that died during a turn wrote none for it."""
    return [event for event in events(Path(folder) / 'cli.stdout.jsonl') if event.get('type') == 'result']


def next_result(stream, process, deadline):
    """Read from where the last turn stopped. Check once more after exit or timeout."""
    while True:
        final = process.poll() is not None or time.monotonic() >= deadline
        while line := stream.readline():
            event = stream_event(line.decode('utf-8', errors='replace'))
            if event is not None and event.get('type') == 'result':
                return event
            if not line.endswith(b'\n'):
                # The CLI may still be writing this line, even in the middle of a UTF-8 character.
                stream.seek(-len(line), 1)
                break
        if final:
            return None
        time.sleep(TURN_POLL_SECONDS)


def codex_turn(folder, system, text, executable, model, effort, retry_seconds):
    """One call of the Codex CLI that answers the one request `text` about a part: the second reader of a search
    (search.read_joint), for a question that the reader of the settings did not read.

    `folder` and `system` are those of run_turns. The part stands where the CLI takes its instructions from
    (`model_instructions_file`), in the place of the CLI's own, and the request is the prompt. The call keeps
    no conversation (`--ephemeral`), has no shell tool and no web search, and runs read-only, so that, like a
    light session of the Claude CLI, it can read nothing but what it is given and can change nothing. It ends
    with the answer or at LIMIT_SECONDS.

    Returns what run_turns returns, with one entry: the last message of the call as `text`; `refused` where
    retention.refusal finds a refusal of the provider in its streams; `error` where the CLI could not be started,
    was ended at the limit, or ended without a completed turn and a message. The CLI reports tokens and no
    cost, so `cost_usd` of the usage is None."""
    command = worker_command(executable, model, effort, folder)
    argv = list(command.argv)
    argv[argv.index('--sandbox') + 1] = 'read-only'
    argv[argv.index('web_search="live"')] = 'web_search="disabled"'
    argv[-1:-1] = ['--ephemeral', '--disable', 'shell_tool', '--disable', 'unified_exec',
                   '-c', 'model_instructions_file=' + json.dumps(system.resolve().as_posix(), ensure_ascii=False)]
    # The request goes to the CLI as a file. Into a pipe subprocess.run would write it on Windows before it looks
    # at its time limit, and that write waits for as long as a CLI that hangs does not read.
    request, stdout = folder / 'request.txt', folder / 'cli.stdout.jsonl'
    write_text(request, text)
    started = time.time()
    error, code = None, None
    try:
        with request.open('rb') as given, stdout.open('wb') as out, (folder / 'cli.stderr.log').open('wb') as err:
            result = subprocess.run(argv, cwd=command.cwd, env=environment(), stdin=given,
                                    stdout=out, stderr=err, timeout=LIMIT_SECONDS, **popen_options())
            code = result.returncode
    except OSError as exc:
        error = f'the Codex CLI could not be started: {exc}'
    except subprocess.TimeoutExpired:
        error = f'the reader timed out after {LIMIT_SECONDS} seconds without answering'
    denied = refusal(folder, 'codex', model, started, retry_seconds)
    answer, report = None, {}
    for event in events(stdout):
        item = event.get('item') or {}
        if event.get('type') == 'item.completed' and item.get('type') == 'agent_message':
            answer = item.get('text')
        if event.get('type') == 'turn.completed':
            report = event
    if not denied and not error and (code != 0 or not report or not (isinstance(answer, str) and answer.strip())):
        error = f'the Codex CLI returned no complete answer (exit code {code}). See {folder}'
    tokens, cost = report_totals(report, 'codex')
    usage = {'tokens': tokens, 'cost_usd': cost, 'seconds': round(time.time() - started, 1)}
    return [{'text': None if denied or error else answer, 'refused': denied, 'error': error}], usage, code


def run_turns(folder, system, requests, *, executable, model, effort, retry_seconds):
    """One light session that answers `requests`, each in a turn of its own, one after another.

    `folder` becomes the session's working folder and keeps request.txt, which holds the requests, each as
    JSON on a line of its own, and the CLI's streams, cli.stdout.jsonl and cli.stderr.log. `system` is the
    file with the system prompt. The caller holds a slot while the session runs (slot).

    Several searches that wait for the same part at the same time are answered from one reading of it
    (search.read_joint). Asked in one message, the requests drew fewer hits each than each drew alone; asked in
    turns of their own, each is answered by itself, and the part, which stands in the system prompt, is read
    from the provider's cache at each turn. One session also starts one CLI, whose start holds the slot too. A
    turn is asked once the answer to the one before has come. A level of a blind test has one request, and its
    session one turn (search.read_parts).

    Returns (answered, usage, exit_code). `answered` has, for each request that was asked, in order, a mapping
    with exactly one of `text`, `refused` and `error` not None:
        text      the final answer of the turn, when the CLI ended the turn with one;
        refused   {'reason', 'until'} when the provider or the model refused the session, as
                  retention.refusal tells it and as the runner knows a refusal: `usage_limit`,
                  `model_requires_usage_credits` or `model_refusal`. `until` is the time, in Unix
                  seconds, from which another session may be tried. Nothing is waited for here;
        error     a sentence, when the CLI could not be started, ended the turn without an answer or in
                  an error of another kind, ended before it had answered, or was ended at LIMIT_SECONDS.
    `usage` is what the whole session used (usage_of: the CLI reports with each turn the use of the
    conversation so far, so the last report holds it), and `exit_code` the exit code of the CLI, None where
    it was not started or was ended here. A request that the window has no more room for, or that comes after
    a turn that failed, is not asked and has no entry: the caller asks it in another session. A turn that has
    not been answered LIMIT_SECONDS after it was asked ends the session.

    For a model of the Codex CLI, the second reader of a search, the session is one call that answers the first
    request alone, which request.txt then holds as it is (codex_turn); the caller asks the others in calls of
    their own, as it asks a request that a session did not come to (search.read_turns)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if provider_for_model(model) == 'codex':
        return codex_turn(folder, system, requests[0], executable, model, effort, retry_seconds)
    write_text(folder / 'request.txt', '\n'.join(json.dumps(text) for text in requests) + '\n')
    line = command(executable, model, effort, folder, system)
    argv = list(line.argv)
    argv[argv.index('--input-format') + 1] = 'stream-json'
    # The size of the file, its bytes: no fewer than its characters (up to three in a hundred more on the parts
    # kept in one research), so the part is taken for no shorter than it is.
    part = Path(system).stat().st_size / CHARS_PER_TOKEN
    answered, exit_code, ended, unwritten = [], None, False, False
    started = time.time()
    try:
        stdout = folder / 'cli.stdout.jsonl'
        with (stdout.open('wb') as out, (folder / 'cli.stderr.log').open('wb') as err,
              stdout.open('rb') as reader):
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
                            f'the request could not be written to the reader within {LIMIT_SECONDS} s' if time.monotonic() >= deadline else
                            'the input stream failed before the request could be delivered to the reader')})
                        break
                    event = next_result(reader, process, deadline)
                    if event is None:
                        ended = process.poll() is None
                        answered.append({'text': None, 'refused': None, 'error': (
                            f'the reader timed out after {LIMIT_SECONDS} seconds without answering'
                            if ended else f'the Claude CLI exited with code {process.poll()} before answering '
                            f'this request. See {folder}')})
                        break
                    reply = event.get('result') if event.get('is_error') is not True else None
                    if not (isinstance(reply, str) and reply.strip()):
                        answered.append({'text': None, 'refused': None, 'error': (
                            f'the Claude CLI ended the turn with an error: {error_said(event)}'
                            if event.get('is_error') is True else
                            'the reader finished the turn without answering')})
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
                        exit_code = process.wait(timeout=END_SECONDS)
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
    found = results(folder)
    # Each turn reports its own time, where its use is the conversation's so far: the session's time is the sum of
    # the times its turns report, or the time measured around the process where no turn reports one.
    spent = [event['duration_ms'] for event in found if type(event.get('duration_ms')) in (int, float)]
    last = next((event for event in reversed(found) if reported_totals(event, 'claude') is not None), None)
    usage = usage_of(last, sum(spent) / 1000 if spent else time.time() - started)
    if last is not None and (last is not found[-1] or (len(found) < len(answered) and sent == [True])):
        usage['partial'] = True
    refused = refusal(folder, 'claude', model, started, retry_seconds)
    if refused is not None:
        # A refusal stands for the turn it stopped; the turns answered before it stand.
        answered = [turn for turn in answered if turn['text'] is not None] + [
            {'text': None, 'refused': {'reason': refused['reason'], 'until': refused['until']}, 'error': None}]
    return answered, usage, exit_code
