"""Bounded continuation of mathematical sessions, supervised by their session hosts.

The host stays alive across turns, preserving the logical session's capacity and
coordination identity. The runner collects only after this host has finished.
"""
import json
from pathlib import Path
import subprocess
import time
import uuid

from availability import no_research_outcome
from check import CANDIDATE_CHANGED, check_session
from examine import mandate_fault
from launch import (CODEX_CONTEXT_MESSAGE_TOKENS, CONTEXT_MESSAGE_TOKENS, CONTEXT_WINDOW, MAX_OUTPUT_TOKENS,
                    codex_window, receives_messages, send_message, worker_command, worker_environment)
from retention import (codex_transcripts, context_limit, conversation_identity, events, model_blocked, output_limit,
                       refusal)
from runtime_support import (alive, file_stamp, popen_options, process_identity, read_json, replace_file,
                             terminate_process, write_json, write_text)
from settings import PRODUCERS

# A review and an organizer end with their output, an assessment or an organization, and write an end
# decision only to hand their task over (CONTEXT_MESSAGE). When a turn of theirs ends without such a
# decision and that output does not pass the transport check, the host
# resumes the same conversation with what the check found, instead of leaving the whole assignment to a
# new session: the turn of a reviewer can end while the sub-reviewers it delegated to are still at work.
OUTPUT_ROLES = ('review', 'organizer')
OUTPUT_LIMIT_NOTICE = (
    'Your previous turn ended because one response exceeded the output-token limit '
    '(CLI message: "{message}"). The CLI discarded that response. Your files, earlier messages '
    'and earlier tool results are still available.')
# The bases on which a decision of the session itself ends it (end_decision). The first two are the session's
# judgment of its work under its role guide. HANDED_OVER says that the work is to go on: the conversation is
# nearly full, and the runner continues the task in a new session of the role (Runner.hand_over). It answers
# only the request of CONTEXT_MESSAGE.
ENDING_BASES = ('task_completed', 'no_way_forward')
HANDED_OVER = 'handed_over'
# The basis of the host's own authorization when a turn ended at the limit of the context window and the session
# had written no valid decision in it (retention.context_limit). The runner continues the task all the same.
CONTEXT_LIMIT = 'context_limit'
# The hook can deliver this mid-turn. Include the ID and all instructions for answering it
# even on the first turn. Repeat the same warning with an unanswered request on resumption.
# The sender line and the entire message together must fit in message_hook.WHOLE.
CONTEXT_MESSAGE = (
    'Your conversation is nearly full. Decide in this turn whether to finish your assignment here or '
    'hand it over to a new session in the same role. Judge the work by your role guide, the conditions in '
    'your pack and any later user instructions you received here.\n\n'
    'This warning applies even on your first turn. Its request ID is {request}. '
    '{id_use}\n\n'
    '## What can you finish in the space left?\n\n'
    'Save any results and unfinished arguments that exist only in this conversation. Leave enough room '
    'to hand over if you need to. The runner sets no time limit on this turn. Respect any user limits.\n\n'
    'When the runner first sent this warning, the conversation had reached about {size:,} tokens. {window_note} '
    'Allow for everything added since then, including this warning, your responses and reasoning, the text '
    'you write to files and the results of tool calls. {response}Waiting uses tokens only for the messages '
    'and tool calls involved.\n\n'
    '{limit} The conversation won’t be shortened to make room. If you run out of space before answering, '
    'your successor will have to recover the work from your files and whatever record survives.\n\n'
    '## Before you end the turn\n\n'
    'Run `commands.updates` to check whether the evidence you’re relying on has changed. If a change '
    'affects another researcher, let them know while they can still act. Use `commands.message` as described '
    'in `context/reference/tools.md`.\n\n'
    'Decide which checks you can finish now. Verifying a proof or collecting a result here may save your '
    'successor from having to reconstruct the work. If you leave a check unfinished, explain how '
    'to complete it.\n\n'
    '{waiting} The broker can cancel outstanding compiles once it sees your session has ended. '
    'For an unfinished job, record the command, inputs, progress and any results you recovered.\n\n'
    'A detached computation can outlive your session. On Windows, check `process-job.json` in your session '
    'folder. If it says `"contained": true`, Windows ends processes in the session’s job when the host exits. '
    'Stop only your own unneeded work. Use the process ID for a shell computation and the broker’s cancel '
    'command with the job ID for a Lean job.\n\n'
    '## If you can finish the task here\n\n'
    '{finish}\n\n'
    '## If the task needs another conversation\n\n'
    'You can hand over before your output passes `commands.check`. Your successor gets a fresh pack '
    'and the path to your folder. Your files need to tell the next researcher where to pick up the work. '
    'The transcript may be incomplete.\n\n'
    '{report}\n\n'
    '{continuity}\n\n'
    '### Complete the handover\n\n'
    'Point your successor to useful search answers. If a search is unfinished, keep the original question '
    'files, list their paths in order and give the options you used so your successor can repeat the request.\n\n'
    'Give any unfinished argument in full, including the hypotheses and the step still open. Explain what '
    'you established, how far you checked it and where to find the evidence. Distinguish a step you ruled out '
    'from one you haven’t tried or couldn’t complete.\n\n'
    'Describe any exchanges with other researchers that affect the work. Say what actually reached the '
    'canon and what still needs checking. Explain what you’d try next and why. Your successor will '
    'decide how to proceed.\n\n'
    'Read the handover as your successor would. Then write `output/end-decision.json` with exactly '
    'these four fields and your own explanation.\n\n'
    '{{"request_id": "{request}", "decision": "end", "basis": "handed_over", "explanation": "<what is done '
    'and what remains>"}}\n\n'
    'Make the decision your last edit and end the turn. A valid handover ends this conversation even '
    'if the output is incomplete.'
)


# What CONTEXT_MESSAGE says of the CLI the session runs on, where the two differ: whose figure the window is,
# how much one response can hold where the runner sets that, what happens at the limit, and what becomes of
# work that is still running when the session answers.
# A Claude worker's window and the cap on one response are what the runner launches it with (launch.py), and
# its CLI stays, after the turn, for a command left in the background and for a sub-agent.
# A Codex worker's window is the one its provider's list gave the model when the command of the turn was
# made (launch.codex_model_list). The provider has taken larger requests than that (launch.py,
# CODEX_CONTEXT_MESSAGE_TOKENS), and the turn ends where it refuses one (retention.context_limit). The runner
# sets no cap on a response of that CLI. A command that its shell tool is still running when the turn ends is
# ended by the CLI, which exits at once (seen on CLI 0.173.0).
CONTEXT_PARTS = {
    'claude': {
        'window_note': 'Your context window holds {window:,} tokens.',
        'response': 'On this CLI one response can hold up to {response:,} tokens. ',
        'limit': 'When the conversation fills the context window, the CLI refuses the next request and the turn ends.',
        'waiting': ('Your session runs on Claude. Its CLI can stay open for background commands and sub-agents after '
                    'you return, delaying the handover until they finish or time out. Wait here for results '
                    'worth collecting and stop work you no longer need before you answer.'),
    },
    'codex': {
        'window_note': 'Your provider lists a window of {window:,} tokens. Larger requests have sometimes '
                       'succeeded, but you can’t count on that.',
        'response': '',
        'limit': 'If the provider refuses the next request for lack of space, the turn ends.',
        'waiting': ('Codex exits when you end the turn, stopping commands still running in its shell. '
                    'Wait here for results worth collecting before you answer.'),
    },
}


# A warning can be the first and only request. Give the recipient the complete
# procedure here, even if no ordinary resumption message preceded it.
FINISH_WITH_DECISION = (
    'Run `commands.check` on your finished output, correct any errors and check again. '
    'To finish, write `output/end-decision.json` with exactly these four fields and '
    'your own explanation.\n\n'
    '{{"request_id": "{request}", "decision": "end", "basis": "task_completed", "explanation": "<what '
    'completes the task>"}}\n\n'
    'Use `task_completed` when you’ve finished the work your role calls for. To end with the work unresolved, '
    'use `no_way_forward` only if your role guide allows it. In that case, explain why '
    'sustained work and a serious search for alternatives leave no meaningful way forward within your '
    'assignment. In either case, make the decision your last edit and end the turn.'
)

HANDOVER_BY_ROLE = {
    'attempt': ('Any board description carries over. Explain how your work could help solve the root '
                'and what remains.'),
    'explore': ('Your successor keeps any question you’ve taken or been assigned. Explain what became clearer, '
                'what led you there and what still interests you.'),
    'formalizer': ('The assigned statement stays the same. Identify the proof you worked on and explain any change '
                   'of argument. List the remaining obligations and the sources and build results you checked.'),
    'peer': ('Leave the candidate in `output/`. Any board description carries over. Identify the scope of the '
             'assignment, what the source established, what you developed and what remains. Say which version '
             'you prepared and which the examiner saw. For an unfinished examination, identify the briefing '
             'and the checks still due.'),
    'review': ('Identify the arguments you examined, including the proof versions for any proposed withdrawals '
               'or confirmations. Explain the scope of your own checks, identify the briefing and give the '
               'status of each independent sub-review. Keep the unfinished assessment under `work/`.'),
    'organizer': ('Give your understanding of the research as a whole and the grounds for your proposals. '
                  'Identify the current drafts, the versions tested and any unfinished examination or corrections. '
                  'When available, give paths to the examiner’s independent account and report.'),
}


def context_message(request, provider='claude', *, role):
    """Render the same request at the hook and on resumption using its original measurements."""
    parts = {key: text.format(response=MAX_OUTPUT_TOKENS, window=request.get('window', CONTEXT_WINDOW))
             for key, text in CONTEXT_PARTS[provider].items()}
    if role in OUTPUT_ROLES:
        id_use = ('Use this ID only to hand over unfinished work. The ID stays the same if this warning '
                  'repeats. To finish the task, submit your checked output without `output/end-decision.json`.')
        required = ('Wait for both independent sub-reviews and check their findings against the evidence. '
                    'Complete your own examination. If you request no repair, leave out `output/repairs/`. Put feedback '
                    'and any repair request in `output/` before writing `assessment.json` there.'
                    if role == 'review' else
                    'Leave the proposal unchanged while an examiner is reading it. '
                    'If you propose a change, put `change.json` and its files in `output/` before writing '
                    '`organization.json` there. Test any module or folder descriptions and prepare the change. '
                    'For a decision alone, put only `organization.json` in `output/` and skip preparation. In either case, '
                    'wait for the advisory examination and address its findings. Repeat the applicable tests and '
                    'preparation after edits.')
        finish = (f'{required} Run `commands.check`, correct any errors and check again. '
                  'End the turn without `output/end-decision.json`. The host ends this session when the output passes.')
    else:
        id_use = 'If you write a decision file, use this ID. It stays the same if the warning repeats.'
        finish = FINISH_WITH_DECISION.format(request=request['id'])
        if role in PRODUCERS:
            finish = ('Update `output/report.md` and write this session’s `output/outcome.json` as described '
                      'in `context/reference/retained-work.md`. ' + finish)
        if role == 'peer':
            finish = ('To end the task here, you need a completed advisory examination. Leave the candidate '
                      'unchanged while the examiner reads it. Check the findings '
                      'and repeat the applicable description tests and preparation after edits. ' + finish)
        elif role in ('attempt', 'explore'):
            finish = ('If you qualify for `no_research` under `context/reference/retained-work.md` and choose to end that way, '
                      'follow the procedure there and end without a decision file.\n\n'
                      '**If you’re finishing the investigation**\n\n' + finish)

    continuity = HANDOVER_BY_ROLE[role]
    if role in PRODUCERS:
        continuity += (' For any parts you submitted, say what happened to them. Their reviews can proceed while '
                       'the task continues.')
        report = ('Use `output/report.md` to describe where the whole investigation stands. Your successor starts '
                  'with that report, your own notebook entry if present and the remaining output files. '
                  'If `task.continues` lists earlier sessions, put the full mathematics in your own file '
                  'under `output/notebook/` and point to it from the report. Include the passages needed '
                  'to continue in your entry. Leave older entries intact for the comparison described in '
                  '`context/reference/taking-over.md`.')
        if role in ('attempt', 'explore'):
            report = ('Remove any `no_research` outcome before handing over. When a turn ends normally, '
                      'the host can close the task on that outcome before reading your decision.\n\n'
                      + ('Release any unused question lease or place in the queue.\n\n' if role == 'explore' else '')
                      + 'If you’re still choosing work and the whole task remains eligible for `no_research`, '
                      'explain what you’ve considered so far in notes under `work/`. Give the path in your '
                      'handover explanation. Starting `output/report.md` would close that option for your successor.\n\n'
                      '**If you’ve taken on work**\n\n' + report)
    else:
        report = ('Write the handover in `work/report.md`. Give the paths of the source files you read and say '
                  'what remains unread. Include the earlier passages needed to continue. For each completed '
                  'report, give its location and author or model. Explain the findings and your response.')
    return CONTEXT_MESSAGE.format(size=request['context'], request=request['id'], id_use=id_use, finish=finish,
                                  continuity=continuity, report=report, **parts)


def turn_directory(session, number):
    return Path(session) if number == 0 else Path(session) / 'turns' / f'{number:04d}'


def conversation_id(folder, provider):
    identities = set()
    for event in events(Path(folder) / 'cli.stdout.jsonl'):
        value = conversation_identity(event, provider)
        if value is not None:
            try:
                identities.add(str(uuid.UUID(value)))
            except (ValueError, TypeError, AttributeError):
                raise ValueError('CLI returned an invalid conversation identity') from None
    if len(identities) > 1:
        raise ValueError('CLI returned multiple conversation identities')
    return next(iter(identities), None)


def end_decision(path, request):
    """A decision is valid only for the request that asked for it. The basis HANDED_OVER answers only the
    request of CONTEXT_MESSAGE, which carries `context`."""
    path = Path(path)
    if not path.exists():
        return None, None
    try:
        data = read_json(path)
    except (ValueError, TypeError):
        return None, 'end-decision.json is not valid JSON.'
    if not isinstance(data, dict) or set(data) != {'request_id', 'decision', 'basis', 'explanation'}:
        return None, 'Use exactly these four fields in end-decision.json — request_id, decision, basis and explanation.'
    if data['request_id'] != request['id']:
        return None, 'End decision belongs to another request.'
    bases = ENDING_BASES + ((HANDED_OVER,) if 'context' in request else ())
    if data['decision'] != 'end' or data['basis'] not in bases:
        if 'context' in request:
            return None, ('To hand over unfinished work, set decision to "end" and basis to "handed_over". '
                          'To finish here, follow the instructions in the warning for your role.')
        return None, 'Set decision to "end" and set basis to ' + ' or '.join(bases) + '.'
    if not isinstance(data['explanation'], str) or not data['explanation'].strip():
        return None, 'Give a nonempty explanation of why you’re ending the session.'
    try:
        data['explanation'].encode('utf-8')
    except UnicodeEncodeError:
        return None, 'Rewrite the explanation as valid Unicode text that can be saved in UTF-8.'
    return data, None


def request_prompt(request, role, guidance_dir, *, snapshot=None, provider='claude'):
    """Read current guidance for each turn; retain the actual source bytes delivered.

    A role that ends with its output is told what the transport check found, in output.md; it is asked
    for no end decision, so that text carries no request ID."""
    directory = Path(guidance_dir)
    frame = 'output.md' if role in OUTPUT_ROLES else 'common.md'
    markers = ('{{role_guidance}}', '{{previous_error}}') + (() if role in OUTPUT_ROLES else ('{{request_id}}',))
    sources = {name: (directory / name).read_bytes() for name in (frame, role + '.md')}
    common, specific = (sources[name].decode('utf-8-sig').strip()
                        for name in (frame, role + '.md'))
    if not common or not specific:
        raise ValueError('continuation guidance must not be empty')
    for marker in markers:
        if common.count(marker) != 1:
            raise ValueError(f'continuation {frame} needs exactly one ' + marker)
    prompt = common.replace('{{role_guidance}}', specific)
    prompt = prompt.replace('{{request_id}}', request['id'])
    prompt = prompt.replace('{{previous_error}}', request['previous_error'] or 'None') + '\n'
    if 'context' in request:
        # The session has been sent CONTEXT_MESSAGE and has not answered it. The message is handed over with
        # the results of tool calls and may still wait, so the prompt of this turn ends with the same text.
        prompt += '\n' + context_message(request, provider, role=role) + '\n'
    if snapshot is not None:
        snapshot = Path(snapshot)
        snapshot.mkdir(parents=True, exist_ok=True)
        for name, content in sources.items():
            (snapshot / name).write_bytes(content)
    return prompt


def authorize(session, state, source, basis, explanation):
    authorization = {'authorized': True, 'source': source, 'basis': basis,
                     'explanation': explanation, 'at': time.time(),
                     'resumptions': state['resumptions'], 'maximum': state['maximum'],
                     'request_id': state['request']['id'] if state['request'] else None}
    state.update(status='authorized', authorization=authorization)
    write_json(Path(session) / 'end-check.json', state)
    return authorization


def wait_to_resume(session, policy, state):
    """Keep the host waiting during STOP or a block. Return False on cancellation,
    otherwise the state file stamp and blocks to recheck after preparing the command."""
    session = Path(session)
    instance = Path(policy['instance'])
    runner_state = instance / 'runner/state.json'
    stamp = blocks = None
    while True:
        if (session / 'CANCEL').exists():
            return False
        stopped = (instance / 'control/STOP').exists()
        # The runner's state grows to megabytes in a long run and changes far less often than this wait
        # looks at it, so it is parsed again only when its file has changed, as the broker reads it
        # (runner_sessions in lean_broker.py). A block ends by the clock, which needs no new read.
        current = file_stamp(runner_state)
        if current != stamp:
            stamp, blocks = current, read_json(runner_state)['blocks']
        unavailable = model_blocked(blocks, policy['provider'], policy['model'], time.time())
        status = 'waiting_dispatch' if stopped else 'waiting_provider' if unavailable else 'resuming'
        if state['status'] != status:
            state['status'] = status
            write_json(session / 'end-check.json', state)
        if not stopped and not unavailable:
            return stamp, blocks
        time.sleep(.25)


def request_context(line):
    """The tokens of context that one request of the session itself held, read from one line of the stream
    of a Claude turn; None for any other line.

    An `assistant` event carries the usage of the request that produced it. What that request sent
    uncached, wrote to the cache and read from the cache is together the conversation it held. An event of
    a sub-agent names the tool call that started the agent, and its context is not the session's."""
    if b'"usage"' not in line:
        return None
    try:
        event = json.loads(line)
        if event['type'] != 'assistant' or event.get('parent_tool_use_id'):
            return None
        usage = event['message']['usage']
        return sum(usage.get(key) or 0
                   for key in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
    except (ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return None  # the stream is the CLI's: a line of another form is not one of these


def codex_request_context(line):
    """The tokens of context that one request of the session itself held, read from one line of the record
    that the Codex CLI keeps of the conversation (retention.codex_transcripts); None for any other line.

    The CLI's stream gives the tokens of a turn only when the turn has ended. Its record of the conversation
    gains a `token_count` event after every request, with what that request sent, cached or not. A sub-agent
    has a record of its own, so this one holds the session's requests alone. A count that reports no request,
    as the CLI writes one where it has only a reading of the account's limits, is none."""
    if b'"token_count"' not in line:
        return None
    try:
        event = json.loads(line)
        payload = event['payload']
        if event['type'] != 'event_msg' or payload['type'] != 'token_count':
            return None
        size = payload['info']['last_token_usage']['input_tokens']
        return size if type(size) is int and size > 0 else None
    except (ValueError, RecursionError, KeyError, TypeError, AttributeError):
        return None  # the record is the CLI's: a line of another form is not one of these


# How the host reads the size of a session's own requests while a turn runs, for each CLI: the function that
# reads it from one line of the file the host follows (followed), and the size at which the session is sent
# CONTEXT_MESSAGE.
MEASURES = {'claude': (request_context, CONTEXT_MESSAGE_TOKENS),
            'codex': (codex_request_context, CODEX_CONTEXT_MESSAGE_TOKENS)}


def followed(folder, provider, state):
    """The file in which the size of the session's own requests can be read while the turn whose folder is
    `folder` runs; None while there is none yet.

    A Claude turn's stream carries the size, and the host makes that file before it starts the CLI. A Codex
    turn's does not (codex_request_context): the size is in the CLI's own record of the conversation, which
    is found by the identity of the conversation. The host has that identity from the turn before, and a
    first turn announces it at the head of its stream; the record is there once the CLI has begun it. The
    record of a resumed conversation holds its earlier turns as well, and it is read from its beginning. Their
    requests were below the size, or the message would have been sent then, but for a request that came after
    the host's last look of its turn, which is found in this way."""
    if provider != 'codex':
        return folder / 'cli.stdout.jsonl'
    try:
        identity = state.get('conversation_id') or conversation_id(folder, provider)
    except ValueError:
        return None  # the stream names no one conversation; supervise ends the session on that when the turn ends
    return next(iter(codex_transcripts(identity)), None) if identity else None


def gained(path, position):
    """What a file has gained since `position`, and the position after it. The file is opened for each look
    and closed again: the record of a Codex conversation is the CLI's own file, and nothing of the host's is
    to stand in the way of what the CLI does with it."""
    with path.open('rb') as stream:
        stream.seek(position)
        data = stream.read()
    return data, position + len(data)


def send_context_message(session, data, rest, state, provider='claude', result=None):
    """Read `data`, what the followed file of a running turn has gained since the last look, and send the
    session CONTEXT_MESSAGE if a request of its own held the size at which a session of its CLI is told
    (MEASURES).

    The message is a request to decide the ending, and a session has one such request at a time. A resumed
    turn was started with one, so the message carries the ID of that one; a first turn has none, and one is
    opened here. From then on the request carries the size as `context`. That is what lets a decision on it
    hand the task over (end_decision), and what says that the session has been sent the message. The request
    of a Codex session carries the window of its model as well, which differs with the provider's list
    (launch.codex_window), so that the same text can be given again in a resumed turn.

    `rest` is the beginning of a line that was not complete at the last look. Returns whether the message
    was sent, and the new `rest`. Where `result` is given, the size of the latest request that was read is
    left in it as `context_read`."""
    if not data:
        return False, rest
    measure, told = MEASURES[provider]
    *lines, rest = (rest + data).split(b'\n')
    for line in lines:
        size = measure(line)
        if size is not None and result is not None:
            result['context_read'] = size
        if size is not None and size >= told:
            request = state['request'] or {'id': uuid.uuid4().hex, 'round': state['resumptions'],
                                           'previous_error': None}
            request = {**request, 'context': size, **({'window': codex_window(session)} if provider == 'codex' else {})}
            state['request'] = request
            write_json(session / 'end-check.json', state)
            write_json(session / 'end-request.json', request)
            send_message(session, 'runner', context_message(request, provider, role=state['role']))
            return True, b''
    return False, rest


def run_turn(session, folder, command, state, provider='claude'):
    """Retain one invocation's receipts; publish the current CLI identity for the runner.

    While the turn runs, a session that receives messages and has not yet been sent CONTEXT_MESSAGE has
    the size of its context followed, in the file that holds it for the CLI of `provider` (followed,
    send_context_message). `state` is the host's record of the session, in which the request of that message
    is kept. The result of such a turn carries, as `context_read`, the size of the latest request the host
    read, and None where it read none: the file was not found, or no line of it gave a size in the form the
    host reads, as after a change of the CLI. Such a session is never sent the message.

    A CLI that could not be started is recorded as a failed launch, which the runner counts against the
    model (Runner.finish). An error of the host's own once the CLI runs, as in reading the identity of the
    process or in writing its receipt, says nothing about the model: the CLI is ended, the error leaves
    this function, and the host ends with it, which the runner collects as a lost host."""
    started = time.time()
    result = {'exit_code': None, 'invocation_started_at': started}
    follow, rest = receives_messages(session) and 'context' not in (state['request'] or {}), b''
    # The file that is followed, once it is there, how far it has been read, and when it was last looked for:
    # the record of a Codex conversation is found by a search of the CLI's folder, which is made once a second
    # until it succeeds.
    seen, position, looked = None, 0, None
    if follow:
        result['context_read'] = None
    # The first turn is given the pack, which is the session's first prompt (context.assemble); a resumed turn
    # is given the prompt that the host wrote into the turn's folder (supervise).
    with (session / 'pack.md' if folder == session else folder / 'prompt.txt').open('rb') as inp, \
            (folder / 'cli.stdout.jsonl').open('wb') as out, \
            (folder / 'cli.stderr.log').open('wb') as err:
        try:
            child = subprocess.Popen(command['argv'], cwd=command['cwd'], env=worker_environment(session),
                                     stdin=inp, stdout=out, stderr=err, shell=False, **popen_options())
        except OSError as exc:
            result['launch_error'] = str(exc)
            return result
        try:
            identity = process_identity(child.pid)
            receipt = {'process': identity, 'pid': child.pid, 'started_at': started}
            # The runner and kill-session read the session receipt even if the host
            # exits before it can write the per-turn copy.
            write_json(session / 'process.json', receipt)
            if folder != session:
                write_json(folder / 'process.json', receipt)
            while child.poll() is None:
                if (session / 'CANCEL').exists() and alive(identity):
                    try:
                        terminate_process(identity)
                    except RuntimeError:
                        if alive(identity):
                            raise
                if follow:
                    try:
                        if seen is None and (looked is None or time.monotonic() - looked >= 1):
                            looked = time.monotonic()
                            seen = followed(folder, provider, state)
                        told = False
                        if seen is not None:
                            data, position = gained(seen, position)
                            told, rest = send_context_message(session, data, rest, state, provider, result)
                    except (OSError, ValueError, KeyError):
                        # The file could not be found or read, or the request or the message not written, at
                        # this look; or the window of a Codex session could not be read from its folder. The
                        # turn goes on, and a later request of the session is looked at again.
                        told, rest = False, b''
                    follow = not told
                time.sleep(.1)
            result['exit_code'] = child.wait()
        finally:
            if child.poll() is None:
                # A supervision error must not leave an untracked resumed CLI.
                child.terminate()
                child.wait()
    return result


def own_ending(session, submitted, state, role):
    """The decision by which the session itself ends, read from the decision that the turn left in
    `submitted`, and what its check found wrong with it: (decision, problem), each None where there is none.

    A producer or peer can finish by decision or leave the request unanswered to keep working. A review and an organizer end
    with their output; a decision of theirs is read only where it answers the request of
    CONTEXT_MESSAGE, and counts only where it hands the task over. A turn that no request started and
    that was sent no such message was asked for no decision, and none is read. A peer's decision to end,
    other than a hand-over, counts only once its task has an adversarial examination that ended with a report
    (examine.mandate_fault); until then the problem says so. What the check found is
    kept beside `submitted` as the turn's decision-check.json."""
    request = state['request']
    output_role = role in OUTPUT_ROLES
    if request is None or (output_role and 'context' not in request):
        return None, None
    decision, problem = end_decision(submitted, request)
    if decision is not None and role == 'peer' and decision['basis'] != HANDED_OVER:
        # A peer ends with its candidate, and its candidate goes to review only after an adversarial examination
        # (examine.py); the transport check of the runner would refuse it, and a new peer would take the task up.
        fault = mandate_fault(session, read_json(Path(session) / 'input.json'))
        if fault is not None:
            decision, problem = None, 'The session cannot end yet: ' + fault + '.'
    write_json(submitted.with_name('decision-check.json'), {'decision': decision, 'error': problem})
    if decision is not None and output_role and decision['basis'] != HANDED_OVER:
        decision = None
    return decision, problem


def supervise(session, launch):
    """Run the initial turn and at most the configured number of resumption turns."""
    session = Path(session)
    policy = launch['end_check']
    state = {'status': 'running', 'role': policy['role'], 'maximum': policy['maximum'], 'resumptions': 0,
             'conversation_id': None, 'request': None, 'authorization': None}
    write_json(session / 'end-check.json', state)
    command = launch['command']
    while True:
        number = state['resumptions']
        folder = turn_directory(session, number)
        result = run_turn(session, folder, command, state, policy['provider'])
        signal = refusal(folder, policy['provider'], policy['model'],
                         result['invocation_started_at'], policy['retry_seconds'])
        write_json(folder / 'turn-termination.json', {'result': result, 'refusal': signal})
        # A submitted decision is a receipt of this turn, not role output. Left in output/,
        # it would be frozen into a peer's candidate and checked again after a later request.
        submitted = folder / 'submitted-end-decision.json'
        if (session / 'output/end-decision.json').exists():
            replace_file(session / 'output/end-decision.json', submitted)
        cancelled = (session / 'CANCEL').exists()
        if number and not cancelled:
            try:
                returned = conversation_id(folder, policy['provider'])
                if returned is not None and returned != state['conversation_id']:
                    raise ValueError('Resumption returned a different conversation identity')
            except ValueError as exc:
                state['resumption_identity_error'] = str(exc)
                authorize(session, state, 'runner', 'resume_unavailable', str(exc))
                return result
        # Only the output-token cap is resumable: the conversation and files survive it.
        failed = not cancelled and not signal and result['exit_code'] not in (0, None)
        limit = output_limit(folder, policy['provider']) if failed else None
        if cancelled or signal or (result['exit_code'] != 0 and limit is None):
            # The turn was cut off: by the operator, by a failure, by a refusal of its provider or model, or at
            # the limit of the window, past which no turn of this conversation can do anything, because the CLI
            # shortens nothing for a session that receives messages. The session may have answered the request of
            # the turn before that. What was refused or failed then took nothing from its files, so the decision
            # is its answer all the same, read as at the end of a turn below, unless the operator cancelled the
            # session. A review and an organizer end on a decision only where it hands the task over. Without a
            # decision the end is an interruption (Runner.finish) or, at the limit of the window, CONTEXT_LIMIT,
            # on which the runner starts a new session of the role from the files. The pack of a session that
            # continues the task tells a hand-over from a cut-off by the basis written here (context.assemble),
            # and has the work/ and the conversation of a session that was cut off checked.
            decision = None if cancelled else own_ending(session, submitted, state, policy['role'])[0]
            if decision is not None:
                authorize(session, state, 'worker', decision['basis'], decision['explanation'])
            elif failed and context_limit(folder, policy['provider']):
                authorize(session, state, 'runner', CONTEXT_LIMIT,
                          'The conversation reached the limit of its context window.')
            else:
                authorize(session, state, 'runner', 'interrupted',
                          'The turn was interrupted by a cancellation, a failure or a refusal from the provider or model.')
            return result
        output_role = policy['role'] in OUTPUT_ROLES
        rejected = None
        try:
            empty = no_research_outcome(session, policy['role']) if limit is None and not output_role else None
        except (OSError, ValueError) as exc:
            # The session goes on, so the next turn is told why, as the transport check would tell it.
            empty, rejected = None, 'output/outcome.json: ' + str(exc)
        if empty is not None:
            authorize(session, state, 'runner', 'no_research', 'The session reported that it ended before starting research.')
            return result
        error = rejected
        decision, problem = own_ending(session, submitted, state, policy['role'])
        if decision is not None:
            authorize(session, state, 'worker', decision['basis'], decision['explanation'])
            return result
        if output_role:
            # The session is done when its output passes the check the runner makes of it. What the check
            # finds is what the next turn is told; a candidate that changed is the runner's to restore.
            problems = check_session(session)
            if not problems or problems == [CANDIDATE_CHANGED]:
                authorize(session, state, 'runner', 'output_checked',
                          'The output passed the host’s checks.' if not problems else problems[0])
                return result
            error = '**Output check failed**\n\n' + '; '.join(problems)
        if problem is not None:
            # A rejected outcome or output error can precede the decision error.
            error = problem if error is None else error.rstrip('.') + '. End decision check: ' + problem
        if limit is not None:
            notice = OUTPUT_LIMIT_NOTICE.format(message=limit)
            error = notice if error is None else notice + ('\n\n' if output_role else ' End decision check: ') + error
        if number >= state['maximum']:
            explanation = ('The session reached its resumption limit with errors still in the output.'
                           if output_role else
                           'The session reached its resumption limit without a valid end decision.')
            if limit is not None:
                explanation += ' The last turn ended at the output-token limit: ' + limit
            authorize(session, state, 'runner', 'resumption_limit', explanation)
            return result
        try:
            # Read in the first turn only: a resumed turn was compared with the conversation above.
            state['conversation_id'] = state['conversation_id'] or conversation_id(folder, policy['provider'])
            if state['conversation_id'] is None:
                raise ValueError('The host cannot resume this session because the CLI output contains no conversation ID.')
        except ValueError as exc:
            authorize(session, state, 'runner', 'resume_unavailable', str(exc))
            return result
        # A session that has been sent CONTEXT_MESSAGE and has not answered it is asked the same request again,
        # under its ID: the message names that ID and may still wait to be handed over. Every other
        # resumption asks anew.
        told = state['request'] if 'context' in (state['request'] or {}) else None
        request = {'id': told['id'] if told else uuid.uuid4().hex, 'round': number + 1, 'previous_error': error}
        if told:
            request.update({key: told[key] for key in ('context', 'window') if key in told})
        state['request'] = request
        state['status'] = 'waiting_dispatch'
        write_json(session / 'end-check.json', state)
        write_json(session / 'end-request.json', request)
        while ready := wait_to_resume(session, policy, state):
            try:
                selected = worker_command(policy['executable'], policy['model'], policy['effort'], session,
                                          policy['mcp_servers'], resume_id=state['conversation_id'])
            except ValueError as exc:
                if (session / 'CANCEL').exists():
                    authorize(session, state, 'runner', 'interrupted', 'Operator cancelled the pending resumption.')
                else:
                    authorize(session, state, 'runner', 'resume_unavailable', str(exc))
                return result
            # Refreshing the Codex catalog can take several attempts. If a stop
            # or block arrived meanwhile, rebuild the command after the wait.
            instance = Path(policy['instance'])
            if (session / 'CANCEL').exists() or (instance / 'control/STOP').exists():
                continue
            stamp, blocks = ready
            runner_state = instance / 'runner/state.json'
            if file_stamp(runner_state) != stamp:
                blocks = read_json(runner_state)['blocks']
            if not model_blocked(blocks, policy['provider'], policy['model'], time.time()):
                break
        else:
            authorize(session, state, 'runner', 'interrupted', 'Operator cancelled the pending resumption.')
            return result
        next_folder = turn_directory(session, number + 1)
        next_folder.mkdir(parents=True)
        write_text(next_folder / 'prompt.txt', request_prompt(
            request, policy['role'], policy['resume_guidance'], snapshot=next_folder / 'guidance',
            provider=policy['provider']))
        write_json(next_folder / 'request.json', request)
        command = {'argv': selected.argv, 'cwd': str(selected.cwd)}
        write_json(next_folder / 'launch.json', {'command': command, 'request': request})
        state.update(resumptions=number + 1, status='running')
        write_json(session / 'end-check.json', state)
