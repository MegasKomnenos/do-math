"""Assemble and retain the exact context delivered to one worker."""
from pathlib import Path
import json
import os
import re
import shutil
import sys
from urllib.parse import quote, unquote

from canon import Canon, declaration_text
from runtime_support import file_stamp, read_json, write_json, write_text
from settings import PRODUCERS


SHARED_REFERENCES = ['common.md', 'writing.md', 'canon.md', 'lean.md', 'tools.md']
ROLE_REFERENCES = {
    'attempt': ['literature.md', 'work.md', 'retained-work.md'],
    'explore': ['literature.md', 'retained-work.md'],
    'formalizer': ['retained-work.md'],
    'peer': ['literature.md', 'work.md', 'records.md', 'change-format.md', 'examinations.md'],
    'review': ['literature.md', 'records.md', 'change-format.md', 'review-output.md',
               'examinations.md'],
    'organizer': ['records.md', 'change-format.md', 'organizer-output.md', 'q0-account.md',
                  'examinations.md'],
}
# The command by which a role launches an examination in a fresh conversation of a CLI (examine.py): a peer and an
# organizer commission an adversarial examination of their output, and a review gives an official sub-review to a
# model that its own CLI cannot select.
EXAMINATION_COMMANDS = {'peer': 'examine', 'organizer': 'examine', 'review': 'subreview'}
# Snapshot every research guide even for roles that open it only on demand.
# For instance, peers can consult retained-work.md without getting it inline.
RESEARCH_REFERENCES = {'taking-over.md', *SHARED_REFERENCES}.union(*ROLE_REFERENCES.values())


# For each index file from which this process has made a pack: the stamp the file then had, with the name of
# the root, and the root's entry as it was read from that file (root_in_lean).
_ROOT_ENTRY = {}


def root_in_lean(instance):
    """The root as it is fixed in Lean: its declaration and the file it stands in.

    The runner makes a pack at every launch, and of the index it uses the root's entry alone here. The index
    is read whole and grows with the library, so the entry is kept with the stamp of the file it was read
    from (file_stamp), and the file is read again only once a publication has put another in its place."""
    canon = Canon(instance)
    meta = read_json(Path(instance) / 'instance.json')
    read_at = (file_stamp(canon.index), meta['root']) if canon.index.exists() else None
    if read_at is None or _ROOT_ENTRY.get(canon.index, (None,))[0] != read_at:
        _ROOT_ENTRY[canon.index] = (read_at, canon.load_index()['entries'][meta['root']])
    entry = _ROOT_ENTRY[canon.index][1]
    source = (canon.lean / entry['file']).read_text(encoding='utf-8').replace('\r\n', '\n')
    return (f"The root is the declaration `{meta['root']}` of the library `{meta['library']}`, in "
            f"`canon/lean/{entry['file']}`. Its statement is fixed for the life of the instance.\n\n"
            '```lean\n' + declaration_text(source, entry['span']) + '\n```\n\n'
            f"As Lean prints it: `{entry['statement']}`\n")


def rebase_links(body, source, session, scope):
    """Keep local links usable when a source is embedded in the launch pack."""
    def link(match):
        target = match[1]
        if target.startswith(('#', 'http:', 'https:', 'mailto:')):
            return match[0]
        path, separator, fragment = target.partition('#')
        resolved = (source.parent / unquote(path)).resolve()
        if not resolved.is_relative_to(scope.resolve()):
            raise ValueError('context reference escapes its source area: ' + target)
        relative = Path(os.path.relpath(resolved, session)).as_posix()
        return '](' + quote(relative, safe='/') + (separator + fragment if separator else '') + ')'
    return re.sub(r'\]\(([^)]+)\)', link, body)


def goal_section(goal, role):
    """Introduce the goal separately from the question the runner associates with it."""
    question = goal['question']
    reason, grounds = goal.get('reason'), goal.get('grounds')
    parts = ['# The goal of your subinstance', '',
             f"You work in a **subinstance** devoted to `{goal['name']}`. The organizer chose this statement "
             'for sustained attention until it is settled or refuted.', '',
             'In Lean: ' + goal['statement'], '']
    if goal['words']:
        parts += ['In words: ' + goal['words'].strip(), '']
    if reason:
        parts += ['Why the organizer chose this goal', '', reason, '']
    parts += ['Treat this goal as your local root when deciding what to investigate. The frontier below, '
              '`frontier` and `list --remaining` in `commands.canon`, and `root_state` in `commands.updates` '
              'all refer to this goal. You share the canon, board, questions and user conditions with the rest '
              'of the research. Question `q0` still concerns the whole problem.', '',
              f'The runner links this subinstance to question `{question}`. That ID may already have been '
              'in use when the subinstance opened, or questions may have merged. '
              f'Use `question {question}` in `commands.canon` to check the current wording and grounds. '
              'If the question asks about something else, keep `task.goal` as your local root.', '']
    if grounds and grounds != reason:
        parts += [f'Grounds for question `{question}`', '', grounds, '']
    if role == 'explore':
        parts += ['The runner has already assigned you this question. No lease or take command is needed. '
                  'Keep the question and flag any mismatch for your peer. Explore what interests you about '
                  'the goal. Your exploration can finish while the goal remains open.', '']
    return parts + ['After the section on `q0`, look for the account of this question, if one is available.', '',
                    'Here is the root of the whole investigation.', '']


def examination_commands(runtime, session, role):
    """The command of `role` that launches an examination (EXAMINATION_COMMANDS), by its name in input.json."""
    name = EXAMINATION_COMMANDS[role]
    script = [sys.executable, str(Path(runtime) / 'examine.py'), name, str(session)]
    if name == 'examine':
        return {'examine': script + ['--brief', '<file>']}
    return {'subreview': script + ['--model', '<model>', '--folder', '<folder>', '--brief', '<file>']}


def assemble(skill, instance, session, role, task, pipeline, revision, settings, goal=None):
    """Make the pack of a session. `goal`, for a session of a subinstance, holds the `name` of its goal, the `statement`
    in Lean and in `words`, the organizer's `reason`, the current `question` ID and its `grounds`, and the
    `frontier` that begins at the goal."""
    skill, instance, session = map(Path, (skill, instance, session))
    context = session / 'context'
    (context / 'reference').mkdir(parents=True)
    (context / 'roles').mkdir()
    for name in sorted(RESEARCH_REFERENCES):
        shutil.copyfile(skill / 'reference' / name, context / 'reference' / name)
    shutil.copyfile(skill / 'roles' / (role + '.md'), context / 'roles' / (role + '.md'))
    inputs = []
    for path in sorted((instance / 'control/inputs').glob('*.txt')):
        inputs.append({'id': path.name, 'text': path.read_text(encoding='utf-8-sig')})
    runtime = skill / 'runtime'
    commands = {
        'updates': [sys.executable, str(runtime / 'coordination.py'), 'updates', str(session)],
        'canon': [sys.executable, str(runtime / 'canon_tool.py'), '<command>', str(session)],
        'prepare': [sys.executable, str(runtime / 'canon_tool.py'), 'prepare', str(session)],
        'verify': [sys.executable, str(runtime / 'canon_tool.py'), 'verify', str(session)],
        'work': [sys.executable, str(runtime / 'coordination.py'), 'work', str(session), '--file', '<file>'],
        'question_lease': [sys.executable, str(runtime / 'coordination.py'), 'question-lease', str(session), '<question>'],
        'question_wait': [sys.executable, str(runtime / 'coordination.py'), 'question-wait', str(session), '<question>'],
        'question_take': [sys.executable, str(runtime / 'coordination.py'), 'question-take', str(session), '<question>'],
        'question_release': [sys.executable, str(runtime / 'coordination.py'), 'question-release', str(session), '<question>'],
        'message': [sys.executable, str(runtime / 'coordination.py'), 'message', str(session), '<recipient>', '--file', '<file>'],
        'submit': [sys.executable, str(runtime / 'coordination.py'), 'submit', str(session), '--folder', '<folder>'],
        'check': [sys.executable, str(runtime / 'check.py'), str(session)],
        'lean': [sys.executable, str(runtime / 'lean_broker.py'), '<command>', str(instance)],
        'search': [sys.executable, str(runtime / 'search.py'), str(session)],
    }
    if role in EXAMINATION_COMMANDS:
        commands.update(examination_commands(runtime, session, role))
    documents = ['reference/' + name for name in SHARED_REFERENCES + ROLE_REFERENCES[role]]
    documents.insert(1, 'roles/' + role + '.md')
    if task.get('continues'):
        # Last, after the guides of the role, as the paragraph on `continues` below says.
        documents.append('reference/taking-over.md')
    inp = {'schema': 1, 'instance': str(instance), 'session': session.name, 'role': role,
           'pipeline': pipeline, 'task': task, 'revision': revision,
           'user_inputs': inputs, 'settings': settings, 'commands': commands}
    write_json(session / 'input.json', inp)

    def view(name, path, text=None):
        # Preserve mathematical text verbatim. Its relative references retain the
        # original source base, rather than rewriting arbitrary mathematical prose.
        return ['# ' + name, '', 'Source: ' + str(path),
                'Relative references in this research view use ' + str(path.parent) + ' as their base.',
                '', text if text is not None else path.read_text(encoding='utf-8-sig'), '']

    # The proposition and the assignment come before the guides, so that the guides are read with both in mind.
    parts = ['# Your do-math session', '',
             f'Role: {role}. Session: {session.name}. Instance: {instance}.', '',
             'Read the whole pack before starting work. First locate the problem and your assignment. '
             'The guides explain your responsibilities and how to use the tools. After them come the research '
             'views, user conditions, settings and command arrays for this launch.', '',
             'You can reopen your role guide in `context/roles/` and the research guides in `context/reference/`. '
             'Guide links in this pack start from your session folder. Links in a guide you open separately '
             'start from that guide’s folder.', '']
    parts += goal_section(goal, role) if goal else []
    parts += view('Root statement', instance / 'root.md')
    # instance.json names the root and its library, and its folder, the instance, is the base of the path
    # that root_in_lean gives for the root's file.
    parts += view('The root in Lean', instance / 'instance.json', root_in_lean(instance))
    # The task of a candidate's review holds a hash for every file of the candidate, which the transport check
    # compares (check.check_session reads them from input.json). A session has no use for them, and a candidate
    # can hold hundreds of files, so they are left out of what the session reads here.
    shown = {key: value for key, value in task.items() if key != 'candidate_hashes'}
    omitted = ' without `candidate_hashes`' if len(shown) != len(task) else ''
    parts += ['# Your assignment', '',
              f'This is `task` from `input.json`{omitted}. Read it with your role guide. '
              'An empty assignment leaves the choice of work to you within that role.', '',
              '```json', json.dumps({'task': shown}, ensure_ascii=False, indent=2), '```', '']
    if role == 'review' and task.get('repair_round'):
        # A reconciliation preserves the repair count (coordination.repair_round, check.repairs_check).
        rounds = task['repair_round']
        parts += [f'The candidate you review is a repair (round {rounds}). The ordinary repair has already '
                  'taken place. Review the entire candidate and record all findings, including opportunities '
                  'for improvement.', '',
                  'Request another peer only for a serious outstanding defect that in your judgment warrants '
                  'an exception, such as a false assertion or a missing essential argument. If you request one, '
                  'explain the defect and why it warrants another peer in `repair_exception` in `assessment.json`. '
                  'Put the request in `output/repairs/report.md`. If you request no further repair, omit '
                  'both `repair_exception` and the `output/repairs/` folder.', '']
    if task.get('previous_partial_sessions'):
        parts += ['`previous_partial_sessions` lists earlier work to check against your assignment. '
                  'Read `previous_error` for the reason this stage needed another session. Your role guide '
                  'explains how to use this material.', '']
    if task.get('continues'):
        chain = [Path(folder) for folder in task['continues']]
        place = 'output/report.md' if role in PRODUCERS else 'work/report.md'
        parts += ['You are continuing the same task in a fresh conversation. `continues` lists the session '
                  'folders for the handovers and interruptions on this task, oldest first. '
                  'Use the conditions in your own pack. Earlier instructions explain the work you inherit.', '']

        def cut_off(folder):
            ended = read_json(folder / 'end-check.json') if (folder / 'end-check.json').is_file() else {}
            return (ended.get('authorization') or {}).get('basis') in ('context_limit', 'interrupted',
                                                                       'resume_unavailable')

        # Consecutive interruptions can leave the work of several sessions unchecked.
        cut = 0
        while cut < len(chain) and cut_off(chain[-1 - cut]):
            cut += 1
        if cut:
            notice = ('The last session was cut off.' if cut == 1 else
                      f'The last {cut} sessions in `continues` were cut off in succession.')
            parts += [notice + ' The working files and retained conversations of interrupted sessions '
                      'can hold results that never reached a report.', '']
        else:
            parts += ['The last session handed the task over to you.', '']

        # A valid end decision alone doesn't guarantee that a report was written.
        report = chain[-1] / place
        held = next((folder / place for folder in reversed(chain) if (folder / place).is_file()), None)
        if held != report:
            parts += [f'The last folder has no report at `{report}`.', '']
        if held:
            parts += [f'Start with the latest available report, `{held}`.'
                      + (' It may be incomplete or unchanged from an earlier session.' if cut else ''), '']
        else:
            parts += ['No folder of the task holds a report. Use your current assignment and the files that survived '
                      'to recover where the work stopped.', '']
        parts += ['Follow the last guide in this pack, `context/reference/taking-over.md`, before starting '
                  'your own investigation. It explains what to carry forward and how to check for omissions.', '']
    for name in documents:
        source = context / name
        body = source.read_text(encoding='utf-8-sig')
        body = rebase_links(body, source, session, context)
        parts += [f'<!-- begin {name} -->', body, f'<!-- end {name} -->', '']
    understanding = instance / 'canon/questions/q0.md'
    parts += (['# Frontier at launch', '', 'Source: the command `frontier` of `commands.canon`', '', goal['frontier'], ''] if goal
              else view('Frontier at launch', instance / 'knowledge/frontier.md'))
    parts += view('Understanding so far of the root problem as a whole (question q0)', understanding,
                  None if understanding.is_file() else 'No organizer has written it yet.\n')
    if goal:
        understanding = understanding.with_name(goal['question'] + '.md')
        parts += view(f"Understanding so far of question {goal['question']}", understanding,
                      None if understanding.is_file() else 'No account of this question is available yet.\n')
    # The top of the index of the canon, and nothing below it: the whole index is several times a session's
    # context, and from this level every module and every element is reached by descent.
    folders = instance / 'knowledge/folders.md'
    parts += view('Index of the canon at launch: the folder level', folders,
                  'This listing shows the top of the index. Use `commands.canon` with `index` and a folder or '
                  'module name to see the next level. Use `commands.search` to find relevant work even when '
                  'you don’t know its name or location.\n\n'
                  + folders.read_text(encoding='utf-8-sig'))
    parts += view('Board at launch', instance / 'knowledge/board.md')
    parts += ['# User conditions supplied at launch', '',
              'Apply the user’s conditions in the order shown. A later condition takes precedence on the '
              'same matter. Distinguish the user’s words from the operator’s explanation. A mathematical '
              'suggestion still needs evidence.' if inputs else 'No user inputs were supplied at launch.']
    for item in inputs:
        parts += ['', '## ' + item['id'], '', item['text']]
    # The settings stand in the pack with the assignment, the user conditions and the commands, so that the pack
    # shows every value the guides name in input.json and a session has no cause to read that file as well.
    parts += ['', '# Settings at launch', '',
              'These are `settings` from input.json, the settings of the instance in force at your launch.', '',
              '```json', json.dumps({'settings': settings}, ensure_ascii=False, indent=2), '```',
              '', '# Executable commands', '',
              'Use the argument arrays below as described in `context/reference/tools.md` and the guide '
              'for each operation.', '',
              '```json', json.dumps({'commands': commands}, ensure_ascii=False, indent=2), '```', '']
    # The pack is the session's first prompt: the session host gives pack.md to the CLI of the first turn on its
    # standard input (ending.run_turn). A pack holds hundreds of thousands of bytes: read from the file, it takes
    # a dozen calls of a reading tool, and each of them is a request that reads again from the cache what the
    # calls before it returned. The one file serves the first turn and those who read the pack later: a peer and
    # a review that examine this session, and the session itself in a later turn. A second file with the same
    # text would add the size of a pack to every session folder. So the opening lines are the first lines of the
    # pack, and they say what holds whenever they are read. The Codex CLI takes a prompt of at most 1,048,576
    # characters and refuses a longer one before it makes any request (seen on CLI 0.173.0).
    opening = (f'You are a do-math {role} session. Your working directory is {session}.\n'
               f'This first message is your pack. A copy is saved in {session / "pack.md"}.\n'
               'The programs you call read your assignment, user inputs, settings and commands from '
               f'{session / "input.json"}.\n')
    write_text(session / 'pack.md', opening + '\n' + '\n'.join(parts))
    return inp
