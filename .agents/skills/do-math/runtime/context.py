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


RESEARCH_CONTEXT = ['what-research-is-for.md', 'user-writing-preferences.md']
# Every role states mathematics in Lean and reads the canon, so each receives the canon and Lean guides.
# A guide that only some roles act on goes to those roles: sections.md to the roles that register sections,
# records.md to the roles that write or judge the written texts of the canon.
ROLE_REFERENCES = {
    'attempt': RESEARCH_CONTEXT + ['literature.md', 'sections.md', 'retained-work.md'],
    'explore': RESEARCH_CONTEXT + ['literature.md', 'retained-work.md'],
    'formalizer': ['retained-work.md'],
    'peer': RESEARCH_CONTEXT + ['literature.md', 'sections.md', 'retained-work.md', 'records.md', 'change-format.md'],
    'review': RESEARCH_CONTEXT + ['literature.md', 'records.md', 'change-format.md', 'review-output.md'],
    'organizer': RESEARCH_CONTEXT + ['records.md', 'change-format.md', 'organizer-output.md', 'q0-account.md'],
}
# The operator's guide and the method of the paper command are read by the operator and by the sessions of the paper
# command. A research session's folder gets no copy of them (assemble).
OPERATOR_REFERENCES = ('operations.md', 'paper-method.md')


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
    """What the pack of a session of a subinstance says of its goal, with the goal's statement."""
    return ['# The goal of your subinstance', '',
            f"You work in a **subinstance**: a part of this research that is kept at one statement of the canon, its goal, "
            f"until that statement is settled or refuted. The goal of yours is `{goal['name']}`.", '',
            'The goal is your root. Where the guides speak of settling the root, of what the root rests on or of where it '
            'is held up, they speak to you of the goal. The frontier below begins at it, and `commands.canon` and '
            '`commands.updates` show the frontier and the work that remains from there. Everything else is the '
            "research's: the canon, the board with the sections and questions that other sessions hold, the user's "
            'conditions, and the account of `q0`. What the sessions have come to understand of the goal is in the text '
            f"of question `{goal['question']}`, which follows that account below."
            + (' Your exploration holds that question.' if role == 'explore' else ''), '',
            'In Lean: ' + goal['statement'], '',
            *(['In words: ' + goal['words'].strip(), ''] if goal['words'] else []),
            'The root of the whole research follows.', '']


def assemble(skill, instance, session, role, task, pipeline, revision, settings, goal=None):
    """Make the pack of a session. `goal`, for a session of a subinstance, holds the `name` of its goal, the `statement`
    in Lean and in `words`, the ID of the `question` about it, and the `frontier` that begins at it."""
    skill, instance, session = map(Path, (skill, instance, session))
    context = session / 'context'
    (context / 'reference').mkdir(parents=True)
    (context / 'roles').mkdir()
    # References are snapshots too: editing installed guidance does not change a
    # running session's instructions when it follows a reference later. The documents of OPERATOR_REFERENCES are
    # not copied: no guide of the pack names or links to them and no program reads a copy of them, so a copy
    # would only add their size to every session folder. The copy of lean-broker.md, which lean.md offers as
    # written for the operator and not needed to compile, links operations.md, and that link leads to no copy.
    for source in (skill / 'reference').glob('*.md'):
        if source.name not in OPERATOR_REFERENCES:
            shutil.copyfile(source, context / 'reference' / source.name)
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
        'lease': [sys.executable, str(runtime / 'coordination.py'), 'lease', str(session), '<element>'],
        'wait': [sys.executable, str(runtime / 'coordination.py'), 'wait', str(session), '<element>'],
        'section': [sys.executable, str(runtime / 'coordination.py'), 'section', str(session), '<element>', '--file', '<file>'],
        'release': [sys.executable, str(runtime / 'coordination.py'), 'release', str(session), '<element>'],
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
    documents = ['reference/common.md', 'roles/' + role + '.md', 'reference/writing.md', 'reference/canon.md',
                 'reference/lean.md', 'reference/tools.md']
    documents += ['reference/' + name for name in ROLE_REFERENCES[role]]
    inp = {'schema': 1, 'instance': str(instance), 'session': session.name, 'role': role,
           'pipeline': pipeline, 'task': task, 'revision': revision,
           'references': str(context / 'reference'), 'documents': documents,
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
             'Read this complete context before working. It begins with the proposition this instance exists to settle '
             'and with your assignment. The guides that explain your role follow; copies of their references are under '
             'context/reference/ in your session folder. After the guides come the research as it stood at your launch, '
             'the user conditions, the settings and the commands.', '']
    parts += goal_section(goal, role) if goal else []
    parts += view('Root statement', instance / 'root.md')
    # instance.json names the root and its library, and its folder, the instance, is the base of the path
    # that root_in_lean gives for the root's file.
    parts += view('The root in Lean', instance / 'instance.json', root_in_lean(instance))
    # The task of a candidate's review holds a hash for every file of the candidate, which the transport check
    # compares (check.check_session reads them from input.json). A session has no use for them, and a candidate
    # can hold hundreds of files, so they are left out of what the session reads here.
    shown = {key: value for key, value in task.items() if key != 'candidate_hashes'}
    omitted = ('' if len(shown) == len(task) else
               ', without `candidate_hashes`, the hash of each file of the candidate, which the check of your '
               'output compares')
    parts += ['# Your assignment', '',
              f'This is `task` from input.json{omitted}. Your role guide explains its fields. Where it names no work, '
              'your role chooses its own.', '',
              '```json', json.dumps({'task': shown}, ensure_ascii=False, indent=2), '```', '']
    if task.get('continues'):
        # The job's last session handed the task over, its conversation reached the limit of its window, or it
        # was a producing session that was cut off after it left work (Runner.hand_over, Runner.finish). The
        # session reads here what `continues` is and where the work stands. Of a session that was cut off it
        # reads that it was, and not what cut it off, which changes nothing in its work. The authorization
        # in end-check.json says which it was. A task is continued on four bases, and only `handed_over` is a
        # decision of the session. On the other three it was cut off: on `context_limit` its conversation
        # reached the limit of its window before it had written a valid decision (ending.CONTEXT_LIMIT), and
        # `interrupted` and `resume_unavailable` are the bases on which the runner continues the task of a
        # producing session (Runner.finish). Such a session wrote no hand-over, so its report is as it last
        # wrote it, or its folder holds none, and what it did after that is only in the files it wrote.
        chain = [Path(folder) for folder in task['continues']]
        place = 'output/report.md' if role in PRODUCERS else 'work/report.md'

        def cut_off(folder):
            ended = read_json(folder / 'end-check.json') if (folder / 'end-check.json').is_file() else {}
            return (ended.get('authorization') or {}).get('basis') in ('context_limit', 'interrupted',
                                                                       'resume_unavailable')

        report = chain[-1] / place
        # The sessions at the end of the list that were cut off, one directly after another. A session that
        # continues a task has its sub-agents check what a session that was cut off before it left in its work/
        # and in its conversation, and carries what they find into its own file. Where that session was cut off
        # in its turn, nothing says that the check was made or carried over, so the paragraph names every
        # session of that run and the session launched here has the check made of each of them.
        cut = 0
        while cut < len(chain) and cut_off(chain[-1 - cut]):
            cut += 1
        also = ('' if cut < 2 else
                (' The session before it was cut off as well, so your sub-agents check in the same way what '
                 'that session left' if cut == 2 else
                 f' The {cut - 1} sessions before it were cut off as well, one directly after another, so your '
                 'sub-agents check in the same way what each of them left')
                + ' in its work/ and in the record of its conversation.')
        # The last report of the task. A session that continues a task carries the report of the session before
        # it over in its first minutes, and one that was cut off before that left none in its folder. The report
        # to start from is then that of the last earlier folder that holds one, which a search of the canon
        # reads for the same task (search.unpublished_work). Where no folder holds one, the paragraph says that
        # no file stands at the path, where it would otherwise name a missing file as the place to start.
        held = next((folder / place for folder in reversed(chain) if (folder / place).is_file()), None)
        # What the paragraph says of a last session that was cut off before its folder held a report, in the last
        # two cases below: whether or not an earlier folder holds one, the rest of the paragraph follows this.
        unreported = ('The last of them was cut off before its folder held a report, so no file stands at '
                      f'{report}, and what that session did is in the files it wrote, as far as they hold it, '
                      'and beyond them only in the record of its conversation, conversation.md in its folder. ')
        if not cut:
            stands = ('The state in which the last of them left the work is in its report, '
                      f'{report}, as far as that session came to write it; start there, and search the canon for the '
                      'mathematics it says comes next before you take that up. Of what the sessions of the task left, you '
                      'read only the hand-over of the last of them; where `continues` lists more than one folder, '
                      'your sub-agents check against that hand-over what the first and the last two of the earlier '
                      'sessions left, before you take up work of your own.')
        elif held == report:
            stands = (f'The last of them was cut off. Its report, {report}, holds the work as it stood when that '
                      'session last wrote it, which can be the report it took over from the session before it, '
                      'unchanged. What the session did after that is in the files it wrote, as far as they hold '
                      'it, and beyond them only in the record of its conversation, conversation.md in its folder. '
                      'Start from that report, and search the canon for the mathematics it says comes next '
                      'before you take that up. Of what the sessions of the task left, you read only the '
                      'hand-over of the last of them, which here is that report with its output/; your sub-agents '
                      'check against it what the first and the last two of the earlier sessions left and what the '
                      'last one left in its work/ and in that record, before you take up work of your own.' + also)
        elif held is not None:
            stands = (unreported
                      + f'The last report of the task is {held}, which an earlier session left. Start from that '
                      'report, and search the canon for the mathematics it says comes next before you take that up. Of what '
                      'the sessions of the task left, you read only that report with the output/ of its folder, '
                      'which is the hand-over here; your sub-agents check against it what the first and the last '
                      'two of the earlier sessions left, other than that report, and what the last one left in its '
                      'work/ and in that record, before you take up work of your own.' + also)
        else:
            stands = (unreported
                      + 'Of what the sessions of the task left, you read only the hand-over of the last of '
                      'them, which here is no more than what its output/ holds; your sub-agents check against it '
                      'what the first and the last two of the earlier sessions left and what the last one left in its '
                      'work/ and in that record, '
                      'before you take up work of your own, and what they bring you shows where the task stands. '
                      'Search the canon for the mathematics it shows comes next before you take that up.' + also)
        # retained-work.md is one of the guides of a producing role and of a peer (ROLE_REFERENCES). A review and an
        # organizer have it only as the copy under context/reference/, so the paragraph sends them to that file.
        unread = ('' if 'retained-work.md' in ROLE_REFERENCES[role] else
                  ' That guide is not among the guides of this pack: read that section in the file before you '
                  'take up the work.')
        parts += ['You continue a task on which sessions of your role worked before you. Each of them ended while '
                  'its work was not done: its conversation was nearly full, or it was cut off before it could hand '
                  'the task over. `continues` in the assignment above lists their session folders, oldest first; '
                  'the earlier sessions are those before the last of them. '
                  + stands
                  + ' "Handing a task over to a new session" in context/reference/retained-work.md describes what '
                  'you are given and read, which folders that check covers and how it is made, why the canon '
                  'comes first here as well, and '
                  'what your own report is to hold.'
                  + unread, '']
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
        parts += view(f"Understanding so far of the goal (question {goal['question']})", understanding,
                      None if understanding.is_file() else 'No exploration has written it yet.\n')
    # The top of the index of the canon, and nothing below it: the whole index is several times a session's
    # context, and from this level every module and every element is reached by descent.
    folders = instance / 'knowledge/folders.md'
    parts += view('Index of the canon at launch: the folder level', folders,
                  'This is the folder level of the index of the canon as it stood at your launch. Nothing below this '
                  'level is in your context. The common introduction above says under "Building on what already '
                  'exists" that a search of the canon comes before every piece of work, and under "Reading the '
                  'canon" what this level holds and how the search and the descent reach what lies beneath it.\n\n'
                  + folders.read_text(encoding='utf-8-sig'))
    parts += view('Board at launch', instance / 'knowledge/board.md')
    parts += ['# User conditions supplied at launch', '',
              'The following inputs apply in listed order. Later conditions override earlier conditions on the same matter. '
              'Mathematical suggestions remain suggestions; they do not certify claims.']
    for item in inputs:
        parts += ['', '## ' + item['id'], '', item['text']]
    # The settings stand in the pack with the assignment, the user conditions and the commands, so that the pack
    # shows every value the guides name in input.json and a session has no cause to read that file as well.
    parts += ['', '# Settings at launch', '',
              'These are `settings` from input.json, the settings of the instance in force at your launch.', '',
              '```json', json.dumps({'settings': settings}, ensure_ascii=False, indent=2), '```',
              '', '# Executable commands', '',
              'These are `commands` from input.json. Its `role`, `session` and `instance` stand in the first lines '
              'of this pack, and its `task`, `user_inputs` and `settings` are the assignment, the user-condition '
              'snapshot and the settings that this pack shows.', '',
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
               'This text is your pack, and it reaches you as your first message: it is your whole starting '
               f'context, and it describes the role you are to carry out. {session / "pack.md"} holds the same '
               'text, so you have no need to read that file at your launch.\n'
               'The pack shows your assignment, the user conditions, the settings and the commands. '
               f'{session / "input.json"} holds these four as data for the programs you call.\n')
    write_text(session / 'pack.md', opening + '\n' + '\n'.join(parts))
    return inp
