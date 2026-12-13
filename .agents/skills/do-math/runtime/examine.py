"""Examinations in a fresh conversation of a CLI, launched by a session's own command.

Two kinds share one way of running. A peer and an organizer commission an adversarial examination of their
output before they end (`examine`): an independent examiner reads the output with the mathematical context it
needs and reports whatever issues it finds, and the session decides what to do about them. The examiner of an
organizer first forms its own understanding of the research and sees the organizer's output only after that,
in the same conversation. A review gives an official sub-review to a model that its own CLI cannot select in a
fresh conversation (`subreview`): the review names the model, the folder and the briefing, and nothing else is
tried in its place.

Each examination has a folder with a record, `examination.json`, which says what was asked, which models were
tried and how each attempt ended. An attempt is one conversation on one model, in a folder of its own, and a
turn of it is one call of the CLI. The examiner's final message is the report, kept as `report.md` beside the
record. A command that was ended before its examination finished leaves the record as it stood, and the same
examination is continued later: the conversation of its last attempt is resumed where the CLI announced it,
and started anew where it did not. What every call of a CLI used is appended to `external-usage.jsonl` in the
session folder (log_usage).

The adversarial examination is mandatory: the transport check of a peer and of an organizer finds a fault
until one of them has ended with a report for the task (mandate_fault). Its models are `adversarial_models`
of the settings, tried in order, and then the session's own model; a model is passed over when the runner
holds it blocked, when its CLI cannot be started, when its provider or the model refuses the conversation,
and when the conversation ends without a final message. reference/examinations.md is the guide of the
sessions that give these commands."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import uuid

from canon import tree_hash
from cli_adapter import provider_for_model
from command_sessions import SELF_SCHEDULING, interrupt_on_termination
from context import root_in_lean
from launch import worker_command, worker_environment
from retention import USAGE_REPORTS, conversation_identity, events, model_blocked, refusal, report_totals
from runtime_support import (COMPACT_ENCODER, InstanceLock, alive, append_lines, popen_options, process_identity,
                             read_json, terminate_process, write_json, write_text)

# Where a session's adversarial examinations stand, each in a numbered folder: under work/, with the rest of the
# session's own files, and kept with them when the session's work is archived.
EXAMINATIONS = Path('work') / 'examinations'
RECORD = 'examination.json'
REPORT = 'report.md'
# The organizer's examiner gives its own understanding of the research before it sees the output.
UNDERSTANDING = 'understanding.md'
BRIEF = 'brief.md'
USAGE = 'external-usage.jsonl'
PURPOSES = {'examine': 'adversarial', 'subreview': 'subreview'}
ROLES = {'adversarial': ('peer', 'organizer'), 'subreview': ('review',)}
# The material each role's output must hold before it is examined: a peer's change and an organizer's organization.
MATERIAL = {'peer': 'change.json', 'organizer': 'organization.json'}
# The files of the output that the examiner's first message lists by name; a larger output is described by its
# number of files, and the examiner lists the folder itself.
LISTED_FILES = 200
MANDATE_FAULT = ('no adversarial examination of your output has ended with a report for this task. Run '
                 'commands.examine on your substantially complete output, read its report, and decide what to '
                 'change, as context/reference/examinations.md describes')


class Refusal(Exception):
    """The command cannot carry out what it was given; the message says why."""


# ----------------------------------------------------------------------------- the texts the examiner reads

FRAME = '''You have been asked for an independent examination by a session of do-math, a mathematical research \
project. The project works toward one proposition, the root, and keeps what it has established in the canon: a \
Lean library in which every element, a definition or a statement with its proof, has a written record. Its \
sessions have distinct roles. {role}

You start in a fresh conversation and have nothing of the commissioning session's own reasoning. That is the \
purpose of the examination: you meet the work as a new reader with the expertise to judge it. Your findings are \
advisory. They go to the session that commissioned you, which weighs each of them, investigates further where it \
judges that necessary, and decides what to change. You decide nothing about acceptance: an official review does \
that later, independently of you.

# The research

The root in words:

{root_words}

{root_lean}
{conditions}
# How you read the research

You read the canon with the commands of the session that commissioned you. Each command is an argument array, \
and each takes that session's folder, {session}. They read and they change nothing.

- The canon: {canon}. Replace `<command>` with one of `frontier`, `view <element>` (with `--full` for the whole \
record and the approach entries), `index` (then `index <folder>` and `index <module>`), `list --uses <element>`, \
`list --used-by <element>`, `list --about <element>`, `list --remaining`, `question <question>` and `log` (then \
`log <change>`). The arguments of the command go after the session folder: \
`{canon_example}`.
- The search of the canon by meaning: {search}, followed by `--file <request file>`, one request file for each \
question, holding the question in your own words with a Lean statement where you have one. Write the request \
files in your working folder and give their paths with forward slashes. The command waits for the answer, which \
can take several minutes; give your shell the longest time limit it allows.
- Lean: {lean}, where `<command>` is a command of the Lean broker of this research. Copy the Lean sources of the \
canon into your working folder with the canon command `checkout <folder>` before you compile against them.

The guides that the session itself follows explain these commands and the conventions of the canon in full: \
{guides}. Read in them what you need.

# Your working folder

Your working folder is {folder}. Put every file of your own there, such as a request file, a Lean file or a \
script. Change nothing outside it: not the work you examine, not the canon, not any file of the session that \
commissioned you. To run a script or compile a file of the work, copy it into your working folder first and run \
the copy. Write everything in English.
'''

REPORT_FORM = '''# Your report

Your report is your final message. Do not write it to a file: the command that launched you hands your final \
message to the session as your report. Make it complete in itself. For each finding, say where it is (the file \
and the line, or the name of the element), what is wrong or doubtful, your grounds (an argument, a \
counterexample, a computation, a source), and how sure you are. Report every finding; do not leave one out \
because you expect it to be minor or hard to act on, since the session decides that. Then say what you examined \
and how, and what you could not examine and why.'''

PEER_TASK = '''# What you examine

The session that commissioned you is a peer. A peer takes over the work of an earlier research session, works \
its mathematics through itself, and turns it into a candidate change to the canon: new Lean modules and \
replaced proofs, a written record for each element, approach entries that say what was tried on a statement and \
where it stopped, the understanding so far of questions, and descriptions of modules. An official review \
examines the candidate after you and before anything of it is published.

The candidate is the folder {output}. Its manifest, change.json, says what the change holds, and its title and \
description are the peer's account of the contribution. {listing}

The peer's briefing follows. It gives the mathematical context that the peer judged you need: the problem, the \
definitions and results the work builds on, what the candidate is meant to contribute, and the conditions under \
which it was made. It is the peer's account and can itself be mistaken.

<briefing>
{brief}
</briefing>

# Your task

Examine the candidate and report every issue you find in it. The scope is open: anything that you, reading this \
work carefully for the first time, consider wrong, doubtful, or worse than it should be. For example:

- an error, a gap or a missing argument in a proof, written or in Lean;
- a record, description, approach entry or understanding text that claims more than the mathematics \
establishes, such as a dropped hypothesis or range, or a conjecture presented as proved;
- a Lean statement that does not say what its record says;
- an unnecessary hypothesis, a duplicated argument, or complexity that a simpler argument or an element the \
canon already holds would avoid;
- a definition or a result that the canon already holds, entered again;
- useful mathematics that the work points to and the candidate leaves out;
- writing that a later reader could misunderstand;
- where the candidate corrects earlier work, an error that the correction introduced.

These are examples, not a checklist. Check what you can: follow each proof step by step, test claims on small \
cases, compile Lean where that settles a question, and search the canon where the candidate may repeat or \
overlook what it holds.

''' + REPORT_FORM

ORGANIZER_INVESTIGATION = '''# What you are asked to do first

The session that commissioned you is an organizer. An organizer looks after the canon as a whole, so that \
researchers can find, understand and reuse what it holds. It improves descriptions, classifications and the \
arrangement of modules, makes generally useful results accessible, promotes reusable lemmas into public \
elements, consolidates unnecessary duplication, and writes the account of the problem as a whole: the \
understanding so far of question q0, which every later session receives at its start and takes at its word. \
{batch}

You will examine the organizer's proposed output, but not yet. First form your own understanding of the \
research, independently of the organizer, so that you can later judge not only whether what it wrote is accurate \
but also what it left out and whether its emphasis is right. You will see the output only after you have given \
that understanding.

Investigate the research as you judge best, aiming at an understanding that is comprehensive and balanced. \
Useful places to begin are the frontier (`frontier`), the work that remains for the root (`list --remaining`), \
the index of the canon (`index`, then its folders and modules), the log of published changes (`log`, then \
`log <change>`), the questions (`question <question>`), and the elements themselves with their proofs \
(`view <element> --full`): what connects two results often shows only in how they are proved. The board of the \
work under way is {board}. The account of q0 that the canon holds now (`question q0`) was written by an earlier \
organizer. Read it as one text among the others, and not as your starting point: this step is meant to give you \
a view that does not inherit its selection.

Questions worth answering for yourself include where the root stands and what it rests on; which lines of work \
exist, what each has established and where each stops; which results matter beyond their own context; what is \
open and how hard it appears; which connections run between lines of work; and whether the index and its \
descriptions let a reader find what the canon holds.

End this step with your understanding as your final message: an account of the research as you now see it, \
complete in itself, naming the elements you rely on, followed by what an account of the whole problem would \
need to convey to a session that starts work. Do not ask for the organizer's output; it comes in the next \
message.'''

ORGANIZER_TASK = '''# What you examine

Here is the organizer's proposed output, the folder {output}. organization.json says what the organizer did and \
why. Where the output makes a change, change.json is its manifest, and questions/q0.md, where it is present, is \
the new account of the problem as a whole. {listing}
{brief}
# Your task

Examine the whole output against the research and against the understanding you formed, and report every issue \
you find. The scope is open. It includes:

- The account of q0, where the output holds one. Read it first by itself, without the canon, and say what a \
session that had this text and nothing else of the research would learn from it: where the root is held up and \
why there, and what it could not follow, such as a name that is never introduced, a row of element names with \
nothing said of what each gives, or a step that is asserted and not explained. Then take every claim of the text \
to the elements it names, and list each claim that says more than its element: a range or a hypothesis that was \
dropped, a conjecture given as proved, a result credited to another element than the one that states it, a \
"so" or a "because" between two results that no element and no argument supports. Then set its selection and \
emphasis beside your own understanding: what it omits that a session needs, what it gives more weight than the \
mathematics warrants, where its interpretation goes beyond the elements, and where it would steer sessions \
toward one line of work without giving them grounds to judge for themselves. Finally read it against the \
account it replaces (`question q0`): a subject may leave the account because the canon holds it elsewhere, but \
not something a later session needs, nor a qualification that a claim still needs.
- The descriptions of folders and the lines of modules: whether a session that wants what lies beneath would \
know from them that it is there.
- Modules that were rearranged or added, lemmas made public, duplicates consolidated and questions merged: \
whether each keeps the mathematics intact and whether each statement says what its record claims.
- Anything else you consider wrong, doubtful, or worse than it should be.

''' + REPORT_FORM

SUBREVIEW_FRAME = '''You are an official sub-reviewer in the review of a do-math research project. The lead \
reviewer's briefing below says what you examine, by what standard, with which commands, and what your report has \
to hold. You work independently of every other reviewer: you are told nothing of their findings, and you leave \
the folders of the other sub-reviewers unopened.

Your working folder is {folder}. Put every file of your own there, and change nothing outside it unless the \
briefing tells you to. Write everything in English.

Your report is your final message, complete in itself. Do not write it to a file: the command that launched you \
hands your final message to the reviewer as your report.

The lead reviewer's briefing follows.

{brief}'''

CONTINUATION = ('Your previous turn ended before you gave your final message{why}. Your files and the earlier '
                'part of this conversation remain. Continue {task} from where you stopped, and end with {ending} as '
                'your final message.')
PHASES = {'investigate': ('your own investigation of the research', 'your understanding of the research, as asked'),
          'examine': ('your examination', 'your complete report')}


# ----------------------------------------------------------------------------- the session and its settings

def session_input(session, purpose):
    """The input.json of a session that may give the command for `purpose`."""
    session = Path(session).resolve()
    inp = read_json(session / 'input.json')
    if inp['role'] not in ROLES[purpose]:
        raise Refusal(f"a {inp['role']} session does not give this command; "
                      + ('a peer and an organizer commission an adversarial examination' if purpose == 'adversarial'
                         else 'a review gives sub-reviews to a model of another CLI'))
    return session, inp


def own_choice(session):
    """The session's own model and effort, as the runner launched it (launch.json), or None where it is unknown."""
    try:
        policy = read_json(Path(session) / 'launch.json')['end_check']
        return {'model': policy['model'], 'effort': policy['effort']}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def adversarial_choices(settings, own):
    """The models of an adversarial examination in the order in which they are tried: the configured ones, then
    the session's own model, each once."""
    choices = []
    for entry in settings['adversarial_models']:
        choice = {'model': entry['model'], 'effort': entry['effort'], 'source': 'configured'}
        if (choice['model'], choice['effort']) not in [(c['model'], c['effort']) for c in choices]:
            choices.append(choice)
    if own is not None and (own['model'], own['effort']) not in [(c['model'], c['effort']) for c in choices]:
        choices.append({**own, 'source': 'own'})
    return choices


def blocked_until(instance, model):
    """When the runner's block on the model or on its provider ends, or None where none holds now."""
    try:
        blocks = read_json(Path(instance) / 'runner/state.json').get('blocks', {})
    except (OSError, ValueError):
        return None
    provider, now = provider_for_model(model), time.time()
    if not model_blocked(blocks, provider, model, now):
        return None
    return max(blocks.get(key, {}).get('until', 0) for key in ('provider:' + provider, 'model:' + model))


# ----------------------------------------------------------------------------- what the examiner is told

def command_text(argv):
    return '`' + json.dumps(argv, ensure_ascii=False) + '`'


def frame(session, inp, folder, role_line):
    instance = Path(inp['instance'])
    commands = inp['commands']
    canon = commands['canon']
    example = ' '.join([Path(canon[0]).as_posix(), Path(canon[1]).as_posix(), 'view', Path(canon[-1]).as_posix(),
                        '<element>', '--full'])
    conditions = ''
    if inp.get('user_inputs'):
        conditions = ('\n# The user\'s conditions\n\nThe person who runs this research set these conditions. They '
                      'apply in the order listed; a later one overrides an earlier one on the same matter. A '
                      'mathematical suggestion among them is a suggestion and certifies nothing.\n\n'
                      + '\n\n'.join(f"## {item['id']}\n\n{item['text'].strip()}" for item in inp['user_inputs'])
                      + '\n')
    guides = session / 'context' / 'reference'
    listed = ', '.join(f'`{(guides / name).as_posix()}`' for name in ('canon.md', 'lean.md', 'records.md',
                                                                       'change-format.md')
                       if (guides / name).is_file()) or 'none are available'
    return FRAME.format(role=role_line, root_words=(instance / 'root.md').read_text(encoding='utf-8-sig').strip(),
                        root_lean=root_in_lean(instance), conditions=conditions, session=session.as_posix(),
                        canon=command_text(canon), canon_example=example, search=command_text(commands['search']),
                        lean=command_text(commands['lean']), guides=listed, folder=Path(folder).as_posix())


def listing(output):
    files = sorted(path.relative_to(output).as_posix() for path in output.rglob('*') if path.is_file())
    if len(files) > LISTED_FILES:
        return f'It holds {len(files)} files; list the folder to see them.'
    return 'It holds these files:\n\n' + '\n'.join('- ' + name for name in files) + '\n'


def opening(session, inp, record, folder):
    """The first message of an attempt: the frame and the task of its first phase."""
    output = Path(record['material']['folder']) if record['material'] else None
    if record['purpose'] == 'subreview':
        return SUBREVIEW_FRAME.format(folder=Path(folder).as_posix(), brief=brief_text(record))
    if inp['role'] == 'peer':
        head = frame(session, inp, folder, 'The session that commissioned you is a peer, described below.')
        return head + '\n' + PEER_TASK.format(output=output.as_posix(), listing=listing(output),
                                              brief=brief_text(record))
    head = frame(session, inp, folder, 'The session that commissioned you is an organizer, described below.')
    batch = inp['task'].get('batch') or []
    said = (f"Its work was set off by the publication of the changes {', '.join(batch)}. They deserve the same "
            'consideration as the rest of the research, and no more.' if batch else '')
    board = (Path(inp['instance']) / 'knowledge' / 'board.md').as_posix()
    return head + '\n' + ORGANIZER_INVESTIGATION.format(batch=said, board=board)


def phase_message(inp, record, phase):
    """The message that opens a later phase of the conversation: for an organizer's examiner, its output."""
    output = Path(record['material']['folder'])
    brief = brief_text(record)
    said = ('\nThe organizer adds the following for this examination. It is the organizer\'s own account and can '
            'itself be mistaken.\n\n<briefing>\n' + brief + '\n</briefing>\n') if brief else ''
    return ORGANIZER_TASK.format(output=output.as_posix(), listing=listing(output), brief=said)


def brief_text(record):
    return record['brief_text'] if record.get('brief_text') is not None else ''


# ----------------------------------------------------------------------------- one call of the CLI

def final_message(stream, provider):
    """The final message of the conversation in one turn's stream, or None where the turn gave none.

    The Claude CLI ends a call with a `result` event that carries the final message when the call succeeded. A
    call goes on after a result where the session left a command or an agent at work in the background, and the
    last result is then the one that counts (retention.model_refused). The Codex CLI writes each message of the
    model as an `agent_message` item, and a turn that ends well with `turn.completed`; its final message is the
    last such item of a completed turn."""
    answer = pending = None
    for event in events(stream):
        kind = event.get('type')
        if provider == 'claude':
            if kind == 'result':
                text = event.get('result')
                answer = (text if event.get('subtype') == 'success' and event.get('is_error') is not True
                          and isinstance(text, str) else None)
        elif kind == 'turn.started':
            pending = None
        elif kind == 'item.completed' and isinstance(event.get('item'), dict) \
                and event['item'].get('type') == 'agent_message' and isinstance(event['item'].get('text'), str):
            pending = event['item']['text']
        elif kind == 'turn.completed':
            answer = pending
        elif kind in ('turn.failed', 'error'):
            answer = pending = None
    return answer.strip() if isinstance(answer, str) and answer.strip() else None


def announced(stream, provider):
    """The identity of the conversation that a turn's stream announces, or None; ValueError where it announces
    more than one or one that is no identity."""
    found = set()
    for event in events(stream):
        value = conversation_identity(event, provider)
        if value is not None:
            try:
                found.add(str(uuid.UUID(value)))
            except (ValueError, TypeError, AttributeError):
                raise ValueError('the CLI announced an invalid conversation identity') from None
    if len(found) > 1:
        raise ValueError('the CLI announced several conversation identities')
    return next(iter(found), None)


def reported_use(stream, provider):
    """What the CLI reported at the end of one turn, as (tokens, cost), or None where it reported nothing."""
    kind = USAGE_REPORTS[provider][0]
    report = None
    for event in events(stream):
        if event.get('type') == kind:
            report = event
    return None if report is None else report_totals(report, provider)


def log_usage(session, attempt, purpose):
    """Append what the attempt's conversation has used so far to the session's external-usage.jsonl.

    One line describes one conversation, an invocation, under an identity that stays the same through every turn
    of it: the session's ID and the path of the attempt's folder in the session. A CLI reports at the end of each
    turn what the conversation has used up to then, its earlier turns included, as retention.usage reads the
    reports of a session, so the latest line of an invocation holds all of its use and the lines before it are
    superseded. A line is appended when a turn starts, with what the conversation had used before it and
    `reported` false, and another when the turn ends; a turn that ends without a report, as when the command or
    its CLI is ended from outside, leaves `reported` false, which says that the figures lack what that turn used.
    `cost_usd` is the cost the CLI reported, and None where it reports none, as the Codex CLI does."""
    used = attempt['usage']
    line = {'invocation': attempt['invocation'], 'provider': attempt['provider'], 'model': attempt['model'],
            'purpose': purpose, 'tokens': used['tokens'], 'cost_usd': used['cost_usd'],
            'reported': used['reported'], 'at': time.time()}
    append_lines(Path(session) / USAGE, (COMPACT_ENCODER.encode(line) + '\n').encode('utf-8'))


def run_call(session, record, attempt, phase, prompt, resume):
    """One call of the CLI, a turn of the attempt's conversation; returns the turn as the record keeps it.

    The CLI runs in the attempt's folder, which is the examiner's working folder. What it was given and what it
    wrote are kept in the turn's own folder under turns/, under the names a session's turn has
    (ending.run_turn), so that retention.refusal reads them as it reads a session's."""
    folder = Path(session) / attempt['folder']
    number = len(attempt['turns']) + 1
    place = folder / 'turns' / str(number)
    place.mkdir(parents=True)
    turn = {'number': number, 'phase': phase, 'resumed': resume is not None, 'folder': place.relative_to(session).as_posix(),
            'started_at': time.time(), 'process': None, 'exit_code': None, 'launch_error': None, 'refusal': None,
            'answered': False}
    attempt['turns'].append(turn)
    write_text(place / 'prompt.txt', prompt)
    settings = record['settings']
    provider = attempt['provider']
    try:
        command = worker_command(settings['cli'][provider], attempt['model'], attempt['effort'], folder,
                                 settings['mcp_servers'], resume_id=resume, withheld=SELF_SCHEDULING)
    except ValueError as exc:
        turn.update(launch_error=str(exc), ended_at=time.time())
        return turn
    stream = place / 'cli.stdout.jsonl'
    with (place / 'prompt.txt').open('rb') as inp, stream.open('wb') as out, \
            (place / 'cli.stderr.log').open('wb') as err:
        try:
            child = subprocess.Popen(command.argv, cwd=command.cwd, env=worker_environment(), stdin=inp,
                                     stdout=out, stderr=err, shell=False, **popen_options())
        except OSError as exc:
            turn.update(launch_error=str(exc), ended_at=time.time())
            return turn
        turn['process'] = process_identity(child.pid)
        attempt['usage']['reported'] = False
        save(record)
        log_usage(session, attempt, record['purpose'])
        try:
            while True:
                try:
                    turn['exit_code'] = child.wait(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    pass
        except BaseException:
            # The command is ended while the CLI runs: the CLI ends with it, and the record keeps the turn as
            # unended, so that the examination is continued from this conversation.
            child.kill()
            child.wait()
            raise
    conclude(session, record, attempt, turn)
    return turn


def conclude(session, record, attempt, turn):
    """Read what the CLI of a turn wrote once it has ended: what it used, a refusal, the conversation it
    announced, and the final message, which is kept as the examination's report, or as the understanding that the
    organizer's examiner gives first."""
    place, provider = Path(session) / turn['folder'], attempt['provider']
    stream = place / 'cli.stdout.jsonl'
    used = reported_use(stream, provider)
    if used is not None:
        attempt['usage'].update(tokens=used[0], cost_usd=used[1], reported=True)
    log_usage(session, attempt, record['purpose'])
    turn['refusal'] = refusal(place, provider, attempt['model'], turn['started_at'], record['settings']['retry_seconds'])
    try:
        attempt['conversation'] = attempt['conversation'] or announced(stream, provider)
    except ValueError as exc:
        turn['launch_error'] = str(exc)
    answer = None if turn['refusal'] or turn['exit_code'] else final_message(stream, provider)
    if answer is not None:
        turn['answered'] = True
        write_text(Path(record['folder']) / (UNDERSTANDING if turn['phase'] == 'investigate' else REPORT),
                   answer + '\n')
    turn['ended_at'] = time.time()
    save(record)


# ----------------------------------------------------------------------------- an examination

def save(record):
    write_json(Path(record['folder']) / RECORD, {key: value for key, value in record.items() if key != 'folder'})


def load(folder):
    record = read_json(Path(folder) / RECORD)
    record['folder'] = str(Path(folder))
    return record


def phases(record, role):
    return ['investigate', 'examine'] if record['purpose'] == 'adversarial' and role == 'organizer' else ['examine']


def new_attempt(session, record, index):
    choice = record['choices'][index]
    number = len(record['attempts']) + 1
    folder = Path(record['folder']) / str(number)
    folder.mkdir()
    relative = folder.relative_to(session).as_posix()
    attempt = {'folder': relative, 'choice': index, 'model': choice['model'], 'effort': choice['effort'],
               'provider': provider_for_model(choice['model']), 'invocation': f'{session.name}/{relative}',
               'conversation': None, 'turns': [], 'status': 'running', 'reason': None,
               'usage': {'tokens': {}, 'cost_usd': None, 'reported': True}}
    record['attempts'].append(attempt)
    save(record)
    return attempt


def carry_attempt(session, inp, record, attempt):
    """Carry one attempt through its phases, from where it stands; returns (status, reason), the status being
    'completed', 'unavailable' or 'failed'.

    The first call of an attempt opens its conversation. Every later call resumes that conversation: with the
    message that opens the next phase, or, where the call of a phase ended without the final message because the
    command was ended, with a request to continue that phase."""
    until = blocked_until(inp['instance'], attempt['model'])
    if until is not None:
        return 'unavailable', ('the runner holds the model or its provider blocked until '
                               + time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(until)))
    for phase in phases(record, inp['role']):
        if any(turn['phase'] == phase and turn['answered'] for turn in attempt['turns']):
            continue
        earlier = [turn for turn in attempt['turns'] if turn['phase'] == phase]
        if not attempt['turns']:
            prompt, resume = opening(session, inp, record, Path(session) / attempt['folder']), None
        elif earlier:
            task, ending = PHASES[phase]
            prompt = CONTINUATION.format(why=' (the command that ran it was ended)', task=task, ending=ending)
            resume = attempt['conversation']
        else:
            prompt, resume = phase_message(inp, record, phase), attempt['conversation']
        turn = run_call(session, record, attempt, phase, prompt, resume)
        save(record)
        if turn['launch_error']:
            return 'unavailable', 'the CLI could not be started or gave no usable conversation: ' + turn['launch_error']
        if turn['refusal']:
            signal = turn['refusal']
            return 'unavailable', (f"refused ({signal['reason']}); the provider or the model may take it again from "
                                   + time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(signal['until'])))
        if not turn['answered']:
            return 'failed', (f"the call ended without a final message (exit code {turn['exit_code']}); "
                              f"{turn['folder']}/cli.stdout.jsonl holds what the CLI wrote")
        if not attempt['conversation'] and phase != phases(record, inp['role'])[-1]:
            return 'failed', 'the CLI announced no conversation, so the next phase cannot follow in it'
    return 'completed', None


def interrupted(session, record, attempt):
    """Make ready to continue an attempt that a command that was ended left unfinished.

    The CLI of its last call may still run where the command was ended without it, as where only the command's
    own process was stopped; it is ended here, since no command follows it any more and its conversation is about
    to be resumed. Returns whether the attempt can be continued: a conversation that the CLI never announced
    cannot be resumed."""
    last = attempt['turns'][-1] if attempt['turns'] else None
    if last is not None and 'ended_at' not in last:
        if last['process'] and alive(last['process']):
            try:
                terminate_process(last['process'])
            except RuntimeError:
                if alive(last['process']):
                    raise
        # The CLI may have given its final message before the command was ended; it is read as at the end of
        # any call, and the conversation goes on from it.
        conclude(session, record, attempt, last)
    return not attempt['turns'] or attempt['conversation'] is not None


def carry_out(session, inp, record):
    """Try the examination's models in order until one ends with a report; returns the record.

    An attempt that an ended command left unfinished is continued first, on its own model, and the models after
    it follow. Otherwise the models are tried from the first, also when an earlier pass tried them all."""
    folder = Path(record['folder'])
    with InstanceLock(folder / 'lock', refusal=f'another command is carrying out the examination in '
                                               f'{folder.as_posix()}; wait for it to end'):
        record['status'] = 'running'
        save(record)
        last = record['attempts'][-1] if record['attempts'] else None
        resumed = last if last is not None and last['status'] == 'running' else None
        start = resumed['choice'] if resumed is not None else 0
        if resumed is not None and not interrupted(session, record, resumed):
            # A new attempt on the same model takes its place.
            resumed.update(status='failed', reason='the command was ended before the CLI announced its conversation')
            resumed = None
            save(record)
        for index in range(start, len(record['choices'])):
            attempt = resumed if resumed is not None and index == start else new_attempt(session, record, index)
            status, reason = carry_attempt(session, inp, record, attempt)
            attempt.update(status=status, reason=reason)
            save(record)
            if status == 'completed':
                record.update(status='completed', report=REPORT, completed_at=time.time(),
                              examiner={'model': attempt['model'], 'effort': attempt['effort']})
                save(record)
                return record
        record['status'] = 'failed'
        save(record)
        return record


def summary(session, record):
    """What the command prints: where the report is, or why there is none and how to continue."""
    folder = Path(record['folder'])
    tried = [{'model': a['model'], 'effort': a['effort'], 'status': a['status'], 'reason': a['reason']}
             for a in record['attempts']]
    result = {'ok': record['status'] == 'completed', 'examination': folder.as_posix(), 'tried': tried}
    if result['ok']:
        result.update(report=(folder / REPORT).as_posix(), examiner=record['examiner'])
        if (folder / UNDERSTANDING).is_file():
            result['understanding'] = (folder / UNDERSTANDING).as_posix()
    elif record['purpose'] == 'adversarial':
        result['error'] = ('no model gave the examination its final message. `examine --resume '
                           f'{folder.name}` tries the models again from the first')
    else:
        result['error'] = ('the sub-reviewer gave no final message. The same command, given again with the same '
                           'folder, starts the sub-review again on the same model')
    return result


def read_brief(path):
    if path is None:
        return None
    text = Path(path).read_text(encoding='utf-8-sig').replace('\r\n', '\n')
    if not text.strip():
        raise Refusal(f'the briefing {path} is empty')
    return text.strip()


def examine(session, brief=None, resume=None):
    """The command `examine`: a new adversarial examination of the session's output, or with `resume` the
    continuation of the examination of that number."""
    session, inp = session_input(session, 'adversarial')
    root = session / EXAMINATIONS
    if resume is not None:
        folder = root / str(resume)
        if not (folder / RECORD).is_file():
            raise Refusal(f'no examination {resume} stands in {root}')
        if brief is not None:
            raise Refusal('a continued examination keeps the briefing it was given; give --resume alone')
        record = load(folder)
        if record['status'] == 'completed':
            return summary(session, record)
        return summary(session, carry_out(session, inp, record))
    role, output = inp['role'], session / 'output'
    if not (output / MATERIAL[role]).is_file():
        raise Refusal(f'your output holds no {MATERIAL[role]} yet; an examination reads your substantially '
                      'complete output')
    text = read_brief(brief)
    if text is None and role == 'peer':
        raise Refusal('give the mathematical context of your output with --brief <file>; reference/examinations.md '
                      'says what it holds')
    settings = inp['settings']
    choices = adversarial_choices(settings, own_choice(session))
    if not choices:
        raise Refusal('no model is configured for the examination, and your own model is not known')
    root.mkdir(parents=True, exist_ok=True)
    number = 1 + max([int(p.name) for p in root.iterdir() if p.name.isdigit()], default=0)
    while True:
        folder = root / str(number)
        try:
            folder.mkdir()
            break
        except FileExistsError:  # an examination started at the same moment took the number
            number += 1
    record = {'folder': str(folder), 'purpose': 'adversarial', 'role': role, 'session': session.name,
              'created_at': time.time(), 'brief_text': text,
              'material': {'folder': str(output), 'file': MATERIAL[role], 'tree': tree_hash(output)},
              'settings': {key: settings[key] for key in ('cli', 'mcp_servers', 'retry_seconds')},
              'choices': choices, 'attempts': [], 'status': 'running', 'report': None}
    if text is not None:
        write_text(folder / BRIEF, text + '\n')
    save(record)
    return summary(session, carry_out(session, inp, record))


def subreview(session, model, folder, brief=None, effort=None):
    """The command `subreview`: the official sub-review in `folder` on exactly `model`, started or continued."""
    session, inp = session_input(session, 'subreview')
    provider_for_model(model)
    folder = Path(folder).resolve()
    work = session / 'work'
    if not folder.is_relative_to(work) or folder == work:
        raise Refusal(f'the folder of a sub-review is a folder of its own under {work.as_posix()}')
    if (folder / RECORD).is_file():
        record = load(folder)
        if record['purpose'] != 'subreview' or record['choices'][0]['model'] != model:
            raise Refusal(f'{folder.as_posix()} holds another examination; give each sub-review a folder of its own')
        text = read_brief(brief)
        if text is not None and text != record['brief_text']:
            raise Refusal(f'{folder.as_posix()} holds a sub-review with another briefing; give a new sub-review a '
                          'new folder')
        if record['status'] == 'completed':
            return summary(session, record)
        return summary(session, carry_out(session, inp, record))
    text = read_brief(brief)
    if text is None:
        raise Refusal('give the briefing of the sub-review with --brief <file>')
    if folder.exists() and any(folder.iterdir()):
        raise Refusal(f'{folder.as_posix()} is not empty; give the sub-review a new folder')
    own = own_choice(session)
    if effort is None and own is None:
        raise Refusal('give the effort with --effort: your own is not known')
    folder.mkdir(parents=True, exist_ok=True)
    settings = inp['settings']
    record = {'folder': str(folder), 'purpose': 'subreview', 'role': 'review', 'session': session.name,
              'created_at': time.time(), 'brief_text': text, 'material': None,
              'settings': {key: settings[key] for key in ('cli', 'mcp_servers', 'retry_seconds')},
              'choices': [{'model': model, 'effort': effort or own['effort'], 'source': 'explicit'}],
              'attempts': [], 'status': 'running', 'report': None}
    write_text(folder / BRIEF, text + '\n')
    save(record)
    return summary(session, carry_out(session, inp, record))


# ----------------------------------------------------------------------------- the mandate

def completed_examinations(session):
    """The folders of the adversarial examinations in a session folder that ended with a report."""
    found = []
    for path in sorted((Path(session) / EXAMINATIONS).glob('*/' + RECORD)):
        try:
            record = read_json(path)
        except (OSError, ValueError):
            continue
        if record.get('purpose') == 'adversarial' and record.get('status') == 'completed' \
                and (path.parent / REPORT).is_file():
            found.append(path.parent)
    return found


def mandate_fault(session, inp):
    """What the transport check finds when the task of a peer or an organizer has no adversarial examination that
    ended with a report; None where it has one or the role commissions none.

    The examination belongs to the task: one made by an earlier session of the same job, which `continues` or
    `previous_partial_sessions` of the assignment names, counts as well. A further examination after a change is
    the session's own decision."""
    if inp['role'] not in ROLES['adversarial']:
        return None
    task = inp.get('task') or {}
    folders = [Path(session), *map(Path, task.get('continues', [])), *map(Path, task.get('previous_partial_sessions', []))]
    if any(completed_examinations(folder) for folder in folders):
        return None
    return MANDATE_FAULT


# ----------------------------------------------------------------------------- the command line

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('examine', help='an adversarial examination of your output')
    p.add_argument('session', type=Path)
    p.add_argument('--brief', type=Path, help='a file with the mathematical context of your output')
    p.add_argument('--resume', type=int, metavar='NUMBER', help='continue the examination of this number')
    p = sub.add_parser('subreview', help='an official sub-review on a model of another CLI')
    p.add_argument('session', type=Path)
    p.add_argument('--model', required=True, help='the sub-reviewer, as codex/<model> or claude/<model>')
    p.add_argument('--folder', required=True, type=Path, help="the sub-reviewer's folder under your work/")
    p.add_argument('--brief', type=Path, help='the complete briefing, required for a new sub-review')
    p.add_argument('--effort', help='the effort; your own by default')
    args = parser.parse_args(argv)
    try:
        if args.command == 'examine':
            result = examine(args.session, args.brief, args.resume)
        else:
            result = subreview(args.session, args.model, args.folder, args.brief, args.effort)
    except (Refusal, RuntimeError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    # A request to end the command ends the CLI it runs, as an interrupt does (run_call).
    interrupt_on_termination()
    raise SystemExit(main())
