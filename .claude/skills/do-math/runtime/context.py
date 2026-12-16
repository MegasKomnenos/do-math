"""Assemble and retain the exact context delivered to one worker."""
from pathlib import Path
import json
import os
import re
import shutil
import sys
from urllib.parse import quote, unquote

from canon import Canon
from canon_tool import lean_text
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
    source = lean_text(canon, entry)
    return (f"The root is `{meta['root']}` in the `{meta['library']}` library. You’ll find its declaration in "
            f"`canon/lean/{entry['file']}` under the instance folder. The statement stays fixed throughout the research run.\n\n"
            '```lean\n' + source + '\n```\n\n'
            f"As Lean prints it: `{entry['statement']}`\n")


def rebase_links(body, source, session, scope):
    """Keep local links usable when a source is embedded in the launch pack."""
    base = scope.resolve()
    paths = {}

    def link(match):
        target = match[1]
        if target.startswith(('#', 'http:', 'https:', 'mailto:')):
            return match[0]
        path, separator, fragment = target.partition('#')
        if path not in paths:
            resolved = (source.parent / unquote(path)).resolve()
            if not resolved.is_relative_to(base):
                raise ValueError('context reference escapes its source area: ' + target)
            relative = Path(os.path.relpath(resolved, session)).as_posix()
            paths[path] = quote(relative, safe='/')
        return '](' + paths[path] + separator + fragment + ')'
    return re.sub(r'\]\(([^)]+)\)', link, body)


def examination_commands(runtime, session, role):
    """The command of `role` that launches an examination (EXAMINATION_COMMANDS), by its name in input.json."""
    name = EXAMINATION_COMMANDS[role]
    script = [sys.executable, str(Path(runtime) / 'examine.py'), name, str(session)]
    if name == 'examine':
        return {'examine': script + ['--brief', '<file>']}
    return {'subreview': script + ['--model', '<model>', '--folder', '<folder>', '--brief', '<file>']}


def assemble(skill, instance, session, role, task, pipeline, revision, settings):
    """Assemble the first message and keep the guides and command arrays in the session folder."""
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
                'Resolve relative paths in this section from ' + str(path.parent) + '.',
                '', text if text is not None else path.read_text(encoding='utf-8-sig'), '']

    # The proposition and the assignment come before the guides, so that the guides are read with both in mind.
    parts = ['# Your do-math session', '',
             'The aim of this research is to prove or refute the proposition below, called the **root**. '
             'Read the full pack before you begin.', '',
             'You’ll find the problem in words and in Lean, followed by your assignment. The guides explain '
             'how the researchers work together, what your role involves and how to use the tools. '
             'The rest of the pack gives the state of the research at launch, the user’s conditions, '
             'the settings and the commands. Names such as `commands.updates` refer to entries in that final list.', '',
             f'Session: `{session.name}`. Research revision at launch: {revision}.'
             + (f' Your pipeline: `{pipeline}`.' if pipeline else ''), '',
             f'Instance folder for this research run: `{instance}`.', '',
             'You can reopen your role guide in `context/roles/` and the references in `context/reference/`. '
             'Follow guide links in this pack from your session folder. When you open a guide separately, '
             'follow its links from the guide’s own folder.', '']
    parts += view('Root statement', instance / 'root.md')
    # instance.json names the root and its library, and its folder, the instance, is the base of the path
    # that root_in_lean gives for the root's file.
    parts += view('The root in Lean', instance / 'instance.json', root_in_lean(instance))
    # A candidate can contain hundreds of files. Keep the hashes in input.json for check_session
    # and for reviewers checking a replacement copy of a damaged file. Omit the table from the pack.
    shown = {key: value for key, value in task.items() if key != 'candidate_hashes'}
    omitted = ' without `candidate_hashes`' if len(shown) != len(task) else ''
    assignment = {
        'attempt': 'Study what’s already known and choose the work that could contribute most to proving or refuting the root.',
        'explore': 'Whether you receive a question at launch, inherit one or choose one yourself, use it as a starting point. Follow what interests you and develop a deeper understanding of the mathematics.',
        'formalizer': 'Use `task.element` to find the assigned declaration. Give a complete Lean proof of its exact statement.',
        'peer': 'Take a fresh look at the work in `task.source` and develop it for publication.',
        'review': ('Independently assess the proposed change against the original work and decide whether to publish it.'
                   if task.get('kind') == 'candidate' else
                   'Examine the published work identified below and trace how other arguments use it. Judge the evidence independently.'),
        'organizer': 'Study the research as a whole. Organize the shared work so researchers can build on what others have learned and work together more effectively.',
    }
    parts += ['# Your assignment', '', assignment[role], '',
              f'The `task` entry below comes from `input.json`{omitted}. Your role guide explains how to use it.', '',
              '```json', json.dumps({'task': shown}, ensure_ascii=False, indent=2), '```', '']
    if role == 'review' and task.get('repair_round'):
        # A reconciliation preserves the repair count (coordination.repair_round, check.repairs_check).
        rounds = task['repair_round']
        parts += [f'The candidate you’re reviewing is a repair (round {rounds}). Examine the whole candidate and '
                  'record all findings, including opportunities for improvement. Request another repair '
                  'only for a serious outstanding defect. If you do, explain in `repair_exception` why the '
                  'defect warrants another peer and a full review. See “Requesting repairs” in the review '
                  'output guide.', '']
    if task.get('continues'):
        chain = [Path(folder) for folder in task['continues']]
        place = 'output/report.md' if role in PRODUCERS else 'work/report.md'
        parts += ['You’re continuing an earlier task in a fresh conversation. The folders in `continues` belong to '
                  'earlier sessions in your role, listed oldest first. Use the user’s conditions in this pack and '
                  'any later instructions addressed to you. An instruction addressed only to a predecessor can '
                  'help explain the work you inherit.', '']

        def cut_off(folder):
            ended = read_json(folder / 'end-check.json') if (folder / 'end-check.json').is_file() else {}
            return (ended.get('authorization') or {}).get('basis') in ('context_limit', 'interrupted',
                                                                       'resume_unavailable')

        # Consecutive interruptions can leave the work of several sessions unchecked.
        cut = 0
        while cut < len(chain) and cut_off(chain[-1 - cut]):
            cut += 1
        if cut:
            single = ('The last session in `continues` was cut off.' if task.get('previous_partial_sessions')
                      else 'The last session was cut off.')
            notice = (single if cut == 1 else
                      f'The last {cut} sessions in `continues` were cut off in succession.')
            parts += [notice + ' Look for results that never made it into a report. The working files and '
                      'retained conversations may be the only places you can find them.', '']
        else:
            parts += ['The last session in `continues` handed the task over to you.'
                      if task.get('previous_partial_sessions') else 'The last session handed the task over to you.', '']

        # A valid end decision alone doesn't guarantee that a report was written.
        report = chain[-1] / place
        held = next((folder / place for folder in reversed(chain) if (folder / place).is_file()), None)
        if held != report:
            parts += [f'The last folder has no report at `{report}`.', '']
        if held:
            parts += [f'Start with the latest available report, `{held}`.'
                      + (' It may be incomplete or unchanged from an earlier session.' if cut else ''), '']
            if held != report:
                parts += ['Recover the output files from the last folder in `continues` first. They may include '
                          'work done since the report was written.', '']
        else:
            missing = ('None of the sessions in `continues` left a report.' if task.get('previous_partial_sessions')
                       else 'None of the earlier sessions left a report.')
            parts += [missing + ' Use your assignment and the surviving files to find out where the work stopped.', '']
        if held != report and not cut:
            parts += ['Check `authorization.explanation` in the last folder’s `end-check.json` for any '
                      'handover notes or file locations.', '']
        parts += ['Follow the last guide in this pack, `context/reference/taking-over.md`, before you '
                  'begin work. It explains what to carry forward and how to check for omissions.', '']
    if task.get('previous_partial_sessions'):
        parts += ['The runner is retrying this stage. `previous_partial_sessions` lists the folders from earlier '
                  'sessions it had to replace. `previous_error` describes the last problem. Follow your role guide '
                  'to assess any work you recover. Keep these folders separate from the handovers listed in '
                  '`continues`, if any. Either list can include an interrupted session.', '',
                  'Run `commands.updates` in your own folder. Check current sources and publications before '
                  'relying on an earlier draft or resuming an exchange with another session.', '']
    for name in documents:
        source = context / name
        body = source.read_text(encoding='utf-8-sig')
        if name == 'reference/examinations.md':
            # Keep the full guide on disk. Include the common introduction and waiting
            # instructions with the procedure and recovery for the command this role has.
            sections = re.split(r'(?m)(?=^## |^### Recover )', body)
            headings = [section.partition('\n')[0] for section in sections[1:]]
            if headings == ['## Before submitting a peer or organizer proposal', '## Official sub-reviews',
                            '## Waiting, interruptions and retries', '### Recover an advisory examination',
                            '### Recover an official sub-review']:
                intro, advisory, official, waiting, retry_advisory, retry_official = sections
                if EXAMINATION_COMMANDS[role] == 'subreview':
                    body = intro + official + waiting + retry_official
                else:
                    body = intro + advisory + waiting + retry_advisory
        body = rebase_links(body, source, session, context)
        parts += [f'<!-- begin {name} -->', body, f'<!-- end {name} -->', '']
    understanding = instance / 'canon/questions/q0.md'
    parts += view('Frontier at launch', instance / 'knowledge/frontier.md')
    parts += view('What we know about the whole problem (question q0)', understanding,
                  None if understanding.is_file() else 'No published account is available yet.\n')
    # The top of the index of the canon, and nothing below it: the whole index is several times a session's
    # context, and from this level every module and every element is reached by descent.
    folders = instance / 'knowledge/folders.md'
    parts += view('Index of the canon at launch: the folder level', folders,
                  'This listing shows the top of the index. Use `commands.canon` with `index` and a folder or '
                  'module name to see the next level.\n\n'
                  'Use `commands.search` to find relevant work across folders.\n\n'
                  + folders.read_text(encoding='utf-8-sig'))
    parts += view('Board at launch', instance / 'knowledge/board.md')
    parts += ['# User conditions supplied at launch', '',
              'Apply the user’s conditions in the order shown. A later condition takes precedence on the '
              'same matter. Distinguish the user’s words from the operator’s explanation. A mathematical '
              'suggestion still needs evidence.' if inputs else 'No user inputs were supplied at launch.']
    for item in inputs:
        parts += ['', '## ' + item['id'], '', item['text']]
    # Show the launch settings and command arrays here so researchers can consult them in the pack.
    parts += ['', '# Settings at launch', '',
              'You can also find these settings in `input.json`.', '',
              '```json', json.dumps({'settings': settings}, ensure_ascii=False, indent=2), '```',
              '', '# Executable commands', '',
              'Choose the commands your assignment calls for. `context/reference/tools.md` explains how to run '
              'them and where to find instructions for each operation.', '',
              '```json', json.dumps({'commands': commands}, ensure_ascii=False, indent=2), '```', '']
    # The pack is the session's first prompt: the session host gives pack.md to the CLI of the first turn on its
    # standard input (ending.run_turn). A pack holds hundreds of thousands of bytes: read from the file, it takes
    # a dozen calls of a reading tool, and each of them is a request that reads again from the cache what the
    # calls before it returned. The one file serves the first turn and those who read the pack later: a peer and
    # a review that examine this session, and the session itself in a later turn. A second file with the same
    # text would add the size of a pack to every session folder. So the opening lines are the first lines of the
    # pack, and they say what holds whenever they are read. The Codex CLI takes a prompt of at most 1,048,576
    # characters and refuses a longer one before it makes any request (seen on CLI 0.173.0).
    opening = (f'Your role in this do-math session is `{role}`. Your working directory is {session}.\n'
               f'This message is your launch pack. You can reopen it at {session / "pack.md"}.\n'
               f'Your assignment, user inputs, settings and commands are in {session / "input.json"}.\n')
    write_text(session / 'pack.md', opening + '\n' + '\n'.join(parts))
    return inp
