"""Actual launch snapshots, instruction isolation and current research updates."""
from pathlib import Path
import sys
import tomllib
import os
import json
import shutil
import subprocess
import time
import unittest
from unittest.mock import patch
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from canon import read_index
from canon_tool import view
from context import assemble, rebase_links
from coordination import updates
from ending import authorize
from knowledge import render, replay
from launch import (CODEX_CONTEXT_MESSAGE_TOKENS, CODEX_MODELS, CODEX_WINDOW, CODEX_WINDOW_FACTOR, HOOK, codex_window,
                    open_messages, send_message, worker_command, worker_environment)
from message_hook import HANDED, HELD, WHOLE
from retention import context_limit
from runner import Runner, main
from runtime_support import process_identity, read_json, write_json
from support import (CODEX_LISTED, CODEX_REFRESH, InstanceCase, codex_models, comprehensive, finding, module_text,
                     describe, record_text, session_record)

INSTALLED = Path(__file__).resolve().parents[2]
ROLES = ('attempt', 'explore', 'formalizer', 'peer', 'review', 'organizer')
# A pack opens with the root and the assignment, so that the guides are read with both in mind. The other
# research views, the user conditions, the settings and the commands follow the guides, in this order.
OPENING = ['# Root statement', '# The root in Lean', '# Your assignment']
VIEWS = ['# Frontier at launch',
         '# What we know about the whole problem (question q0)',
         '# Index of the canon at launch: the folder level', '# Board at launch',
         '# User conditions supplied at launch', '# Settings at launch', '# Executable commands']
ROOT_RECORD = record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                          short='odd numbers sum to a square',
                          statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.',
                          proof='By induction on $n$: adding the next odd number $2k + 1$ to $k^2$ gives $(k + 1)^2$.')
INFORMAL = '''/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  -- induction on n; the step adds 2 * n + 1
  sorry'''
FORMAL = '''/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  induction n with
  | zero => rfl
  | succ k ih => simp only [oddSum, ih]; omega'''
LEAD = module_text('''/-- A lead that no proof of the root uses. -/
theorem lead (n : Nat) : oddSum (n + n) = 4 * oddSum n := by
  sorry''')
UNDERSTANDING = ('The sum grows by one odd number at a time, and each step completes a square. '
                 'The elements `Small.oddSum` and `Small.root` carry the exact statements.\n')


class ContextTests(InstanceCase):
    def session(self, name):
        """A session folder as the runner's dispatch leaves it before the pack is assembled."""
        folder = self.instance / 'sessions' / name
        folder.mkdir()
        for part in ('output', 'work', 'inbox'):
            (folder / part).mkdir()
        return folder

    def pack(self, folder, role='attempt', task=None):
        engine = Runner(self.instance, self.skill)
        return assemble(self.skill, self.instance, folder, role, task or {}, None,
                        engine.model['sequence'], engine.settings)

    def running(self, engine, sid, role='attempt'):
        """A launched producer as the runner records it, so that its coordination commands are served."""
        key = engine.producer(role)
        job = engine.state['jobs'][key]
        folder = self.session(sid)
        assemble(self.skill, self.instance, folder, role, {}, job['pipeline'], engine.model['sequence'],
                 engine.settings)
        engine.state['pipelines'][job['pipeline']]['producer'] = sid
        engine.state['sessions'][sid] = session_record(sid, role, key)
        job.update(status='running', session=sid)
        engine.save()
        return folder

    def prove_root(self, text, engine=None, modules=None, records=None):
        folder = self.candidate(modules=modules, replace={'Small.root': text},
                                records={'Small/root.md': ROOT_RECORD, **(records or {})})
        return self.publish(folder, engine=engine)

    @staticmethod
    def lead(folder):
        """The part of a pack before its guides: the root in words and in Lean, and the assignment."""
        text = (folder / 'pack.md').read_text(encoding='utf-8')
        return text[:text.index('<!-- begin ')]

    @staticmethod
    def views(folder):
        """The part of a pack after its guides: the research views, the user conditions, the settings and the commands."""
        text = (folder / 'pack.md').read_text(encoding='utf-8')
        return text[text.rindex('<!-- end '):]

    @staticmethod
    def guides(folder):
        """The guides of a pack, by their paths under context/, in the order in which the pack holds them."""
        return [line[len('<!-- begin '):-len(' -->')]
                for line in (folder / 'pack.md').read_text(encoding='utf-8').splitlines()
                if line.startswith('<!-- begin ')]

    def parts(self, text, headings):
        """The text under each heading, after checking that the headings stand in the given order."""
        positions = [text.index('\n' + heading + '\n') for heading in headings]
        self.assertEqual(positions, sorted(positions))
        return dict(zip(headings, (text[a:b] for a, b in zip(positions, positions[1:] + [len(text)]))))

    def test_cli_json_preserves_unicode_under_ascii_output_environment(self):
        instance = self.root / '연구'
        shutil.copytree(self.instance, instance)
        session = instance / 'sessions/s1'; session.mkdir()
        write_json(session / 'input.json', {'instance': str(instance), 'session': 's1', 'role': 'attempt'})
        (session / 'inbox').mkdir()
        write_json(session / 'inbox/m1.json', {'id': 'm1', 'from': 's2', 'at': 1, 'text': 'Use ℕ, including zero.'})
        runtime = Path(__file__).resolve().parents[1]

        def run(script, *args):
            return subprocess.run([sys.executable, '-B', str(runtime / script), *args],
                                  capture_output=True, env={**os.environ, 'PYTHONIOENCODING': 'ascii'})

        for script, args in [('runner.py', ['status', str(instance)]),
                             ('coordination.py', ['updates', str(session)]),
                             ('lean_broker.py', ['status', str(instance)])]:
            with self.subTest(script=script):
                result = run(script, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout.decode('utf-8'))
                if script == 'coordination.py':
                    self.assertEqual(data['messages'][0]['text'], 'Use ℕ, including zero.')
                else:
                    self.assertEqual(data['instance'], str(instance))
        # The reading command prints text, not JSON; its answers, a refusal included, survive the same
        # environment. A Lean name may hold any letter, so a refusal can have to repeat one.
        with self.subTest(script='canon_tool.py', command='frontier'):
            result = run('canon_tool.py', 'frontier', str(session))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('`Small.root`', result.stdout.decode('utf-8'))
        with self.subTest(script='canon_tool.py', command='view'):
            result = run('canon_tool.py', 'view', str(session), 'Small.ℕ')
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads(result.stdout.decode('utf-8')), {'error': 'no such element: Small.ℕ'})

    def test_instruction_links_lead_to_snapshot_and_research_text_stays_verbatim(self):
        session = self.instance / 'sessions/s1'
        context = session / 'context'
        text = rebase_links('[The canon](../reference/canon.md)', context / 'roles/attempt.md', session, context)
        self.assertEqual(text, '[The canon](context/reference/canon.md)')
        # A fragment stays on the rebased target; links that are not local files are left as they are.
        self.assertEqual(rebase_links('[Lean](lean.md#builds) and [site](https://example.org/a)',
                                      context / 'reference/tools.md', session, context),
                         '[Lean](context/reference/lean.md#builds) and [site](https://example.org/a)')
        self.assertEqual(rebase_links('[Below](#commands)', context / 'reference/tools.md', session, context),
                         '[Below](#commands)')
        # A link that leaves the snapshot would not lead to a retained copy, so assembly refuses it.
        with self.assertRaisesRegex(ValueError, 'escapes its source area'):
            rebase_links('[Skill](../../SKILL.md)', context / 'roles/attempt.md', session, context)
        folder = self.session('s1')
        root = 'Consider the expression \\([n](x)\\) with its original notation.'
        (self.instance / 'root.md').write_text(root, encoding='utf-8')
        assemble(self.skill, self.instance, folder, 'attempt', {}, None, 0,
                 read_json(self.instance / 'settings.json'))
        self.assertIn(root, (folder / 'pack.md').read_text(encoding='utf-8'))

    def test_packs_made_from_one_index_file_read_the_index_once(self):
        settings = read_json(self.instance / 'settings.json')
        index = self.instance / 'canon/index.json'

        def root_part(name):
            assemble(self.skill, self.instance, self.session(name), 'attempt', {}, None, 0, settings)
            return self.parts(self.lead(self.instance / 'sessions' / name), OPENING)[OPENING[1]]

        # The runner makes a pack at every launch and uses one entry of the index in it, the root's. The index
        # grows with the library, so its file is read once for the packs made while it stays the same file.
        with patch('canon.read_index', wraps=read_index) as read:
            first, second = root_part('first'), root_part('second')
            self.assertEqual(read.call_count, 1)
            # A publication puts another file in its place (Runner.install_canon), and the entry is read from it.
            write_json(index, read_json(index))
            third = root_part('third')
            self.assertEqual(read.call_count, 2)
        self.assertIn('As Lean prints it: `Small.root (n : Nat) : oddSum n = n * n`', first)
        self.assertEqual((second, third), (first, first))

    def test_new_user_conditions_only_reach_future_launches(self):
        first = self.session('first')
        self.pack(first)
        original = (first / 'pack.md').read_bytes()
        (self.instance / 'control/inputs/001.txt').write_text('Use convention K in new work.', encoding='utf-8')
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        second = self.session('second')
        self.assertEqual(self.pack(second)['user_inputs'][0]['text'], 'Use convention K in new work.')
        self.assertEqual(list((first / 'inbox').iterdir()), [])
        self.assertEqual((first / 'pack.md').read_bytes(), original)
        self.assertEqual(updates(first)['root_state'], 'unresolved')
        # What research publishes afterwards does reach a session that is already running, through updates.
        self.prove_root(INFORMAL)
        self.assertEqual(updates(first)['root_state'], 'informal_proved')
        self.assertEqual((first / 'pack.md').read_bytes(), original)

    def test_input_command_preserves_standing_conditions_for_later_launches(self):
        condition = self.root / 'conditions.md'
        # A condition file can begin with a byte order mark, as Windows PowerShell writes UTF-8; it is no part of the condition.
        condition.write_text('Write every record in English.', encoding='utf-8-sig')
        blank = self.root / 'blank.md'
        blank.write_text(' \n', encoding='utf-8')
        with patch('builtins.print') as shown:
            self.assertEqual(main(['input', str(self.instance), '--file', str(condition)]), 0)
            self.assertEqual(main(['input', str(self.instance), '--file', str(blank)]), 1)
        stored = Path(json.loads(shown.call_args_list[0].args[0])['input'])
        inputs = self.instance / 'control/inputs'
        self.assertEqual(stored.parent.resolve(), inputs.resolve())
        self.assertEqual(stored.read_text(encoding='utf-8'), 'Write every record in English.')
        self.assertEqual([p.name for p in inputs.iterdir()], [stored.name])
        later = self.session('later')
        self.assertEqual([item['text'] for item in self.pack(later)['user_inputs']],
                         ['Write every record in English.'])

    def test_a_session_launches_without_an_instruction_the_operator_takes_out_during_the_launch(self):
        inputs, removed = self.instance / 'control/inputs', self.instance / 'control/inputs-removed'
        lifted = inputs / '001.txt'
        lifted.write_text('Use convention K in new work.', encoding='utf-8')
        (inputs / '002.txt').write_text('Write every record in English.', encoding='utf-8')
        removed.mkdir()
        read_text = Path.read_text

        def read_after_the_move(path, *args, **kwargs):
            # The file is already listed when the operator moves it (operator/contributions.md).
            if path == lifted:
                lifted.rename(removed / lifted.name)
            return read_text(path, *args, **kwargs)

        folder = self.session('during')
        with patch.object(Path, 'read_text', read_after_the_move):
            given = self.pack(folder)['user_inputs']
        self.assertTrue((removed / lifted.name).exists())
        self.assertEqual([item['text'] for item in given], ['Write every record in English.'])

    def test_every_role_receives_the_root_the_frontier_the_understanding_the_folder_level_of_the_index_and_the_board(self):
        (self.instance / 'control/inputs/001.txt').write_text('Use convention K in new work.', encoding='utf-8')
        knowledge = self.instance / 'knowledge'
        frontier = (knowledge / 'frontier.md').read_text(encoding='utf-8')
        board = (knowledge / 'board.md').read_text(encoding='utf-8')
        # At the start the frontier is the root alone, without a proof.
        self.assertIn('- `Small.root` — odd numbers sum to a square — open', frontier)
        saved = {}
        for role in ROLES:
            with self.subTest(role=role, launch='initial'):
                folder = self.session('initial-' + role)
                self.pack(folder, role, {'batch': []} if role == 'organizer' else None)
                saved[role] = (folder / 'pack.md').read_bytes()
                lead, views = self.lead(folder), self.views(folder)
                opening, section = self.parts(lead, OPENING), self.parts(views, VIEWS)
                self.assertIn((self.instance / 'root.md').read_text(encoding='utf-8'), opening[OPENING[0]])
                # The root in Lean: where it stands, its declaration as written and as Lean prints it. The file is
                # named from the instance folder, which is the base the view gives for its relative references.
                self.assertIn('The root is `Small.root` in the `Small` library. You’ll find its declaration in '
                              '`canon/lean/Small/Root.lean`',
                              opening[OPENING[1]])
                self.assertIn(f'Resolve relative paths in this section from {self.instance}.',
                              opening[OPENING[1]])
                self.assertIn('```lean\n/-- The sum of the first `n` odd numbers is the square of `n`. -/\n'
                              'theorem root (n : Nat) : oddSum n = n * n := by\n  sorry\n```', opening[OPENING[1]])
                self.assertIn('As Lean prints it: `Small.root (n : Nat) : oddSum n = n * n`', opening[OPENING[1]])
                self.assertIn(frontier, section[VIEWS[0]])
                self.assertIn('No published account is available yet.', section[VIEWS[1]])
                # The launch view gives the next steps for browsing and searching.
                self.assertIn((knowledge / 'folders.md').read_text(encoding='utf-8'), section[VIEWS[2]])
                self.assertIn('This listing shows the top of the index.', section[VIEWS[2]])
                self.assertIn('Use `commands.canon` with `index` and a folder or module name', section[VIEWS[2]])
                self.assertIn('Use `commands.search` to find relevant work', section[VIEWS[2]])
                canon = (folder / 'context/reference/canon.md').read_text(encoding='utf-8')
                self.assertIn('\n### Browse by subject\n', canon)
                self.assertIn('\n## Searching the canon by meaning\n', canon)
                common = (folder / 'context/reference/common.md').read_text(encoding='utf-8')
                self.assertIn('\n### Building on what already exists\n', common)
                self.assertIn('\n## Reading the canon\n', common)
                self.assertIn(board, section[VIEWS[3]])
                self.assertIn('## 001.txt\n\nUse convention K in new work.', section[VIEWS[4]])
                # The index below the folder level, one line for each element, is a derived view a session asks
                # for; it is not delivered at launch.
                for delivered in (lead, views):
                    self.assertNotIn('index.md', delivered)
                    self.assertNotIn('\n# Index of the canon\n', delivered)
                    self.assertNotIn('- `Small.root` · unit', delivered)

        # An organizer writes the account of q0. Later launches receive it with the frontier as it then is; the
        # packs of sessions already launched stay as they were.
        self.organize(account=UNDERSTANDING)
        current = (knowledge / 'frontier.md').read_text(encoding='utf-8')
        self.assertNotEqual(current, frontier)
        written = (self.instance / 'canon/questions/q0.md').read_text(encoding='utf-8')
        for role in ROLES:
            with self.subTest(role=role, launch='later'):
                old = self.instance / 'sessions' / ('initial-' + role)
                self.assertEqual((old / 'pack.md').read_bytes(), saved[role])
                folder = self.session('later-' + role)
                self.pack(folder, role, {'batch': []} if role == 'organizer' else None)
                views = self.views(folder)
                self.assertIn(current, views)
                self.assertIn(written, self.parts(views, VIEWS)[VIEWS[1]])
                self.assertNotIn('No published account is available yet.', views)

    def test_launch_snapshot_keeps_references_research_views_and_assignment(self):
        # Role selection and reading order are checked for every role in
        # test_every_role_receives_its_ordered_guides_and_output_contract.
        self.changes_guides = True  # this test rewrites a guide, so it works on its own copy of the guides
        first = self.session('first')
        self.pack(first, 'peer', {'source': '/retained/source'})
        source = self.skill / 'reference/change-format.md'
        saved = (first / 'context/reference/change-format.md').read_bytes()
        source.write_text('Revised format for later launches.', encoding='utf-8')
        self.assertEqual((first / 'context/reference/change-format.md').read_bytes(), saved)
        text = (first / 'pack.md').read_text(encoding='utf-8')
        for heading in OPENING + VIEWS:
            self.assertIn('\n' + heading + '\n', text)
        self.assertIn('/retained/source', text)
        self.assertNotIn('Revised format for later launches.', text)
        later = self.session('later')
        self.pack(later, 'peer')
        self.assertIn('Revised format for later launches.', (later / 'pack.md').read_text(encoding='utf-8'))

    def test_input_json_holds_the_assignment_and_every_command_with_its_placeholders(self):
        folder = self.session('s1')
        task = {'source': '/retained/source', 'source_role': 'attempt'}
        inp = self.pack(folder, 'peer', task)
        self.assertEqual(read_json(folder / 'input.json'), inp)
        self.assertEqual((inp['instance'], inp['session'], inp['role'], inp['task'], inp['pipeline'], inp['revision']),
                         (str(self.instance), 's1', 'peer', task, None, 0))
        self.assertEqual(inp['settings'], read_json(self.instance / 'settings.json'))
        runtime = INSTALLED / 'runtime'
        python, session = sys.executable, str(folder)
        coordination, tool = str(runtime / 'coordination.py'), str(runtime / 'canon_tool.py')
        self.assertEqual(inp['commands'], {
            'updates': [python, coordination, 'updates', session],
            'canon': [python, tool, '<command>', session],
            'prepare': [python, tool, 'prepare', session],
            'verify': [python, tool, 'verify', session],
            'work': [python, coordination, 'work', session, '--file', '<file>'],
            'question_lease': [python, coordination, 'question-lease', session, '<question>'],
            'question_wait': [python, coordination, 'question-wait', session, '<question>'],
            'question_take': [python, coordination, 'question-take', session, '<question>'],
            'question_release': [python, coordination, 'question-release', session, '<question>'],
            'message': [python, coordination, 'message', session, '<recipient>', '--file', '<file>'],
            'submit': [python, coordination, 'submit', session, '--folder', '<folder>'],
            'check': [python, str(runtime / 'check.py'), session],
            'lean': [python, str(runtime / 'lean_broker.py'), '<command>', str(self.instance)],
            'search': [python, str(runtime / 'search.py'), session],
            # A peer and an organizer commission an adversarial examination of their output (examine.py).
            'examine': [python, str(runtime / 'examine.py'), 'examine', session, '--brief', '<file>'],
        })
        # A review gives a sub-review to a model that its own CLI cannot select, and no other role has either command.
        for role, name in (('review', 'subreview'), ('organizer', 'examine'), ('attempt', None)):
            with self.subTest(role=role):
                other = self.session('s1-' + role)
                given = self.pack(other, role, {'batch': []} if role == 'organizer' else None)['commands']
                self.assertEqual({'examine', 'subreview'} & set(given), {name} - {None})
        self.assertEqual(self.pack(self.session('s1-subreview'), 'review')['commands']['subreview'],
                         [python, str(runtime / 'examine.py'), 'subreview', str(self.instance / 'sessions/s1-subreview'),
                          '--model', '<model>', '--effort', '<effort>', '--folder', '<folder>', '--brief', '<file>'])
        for name, argv in inp['commands'].items():
            with self.subTest(command=name):
                self.assertTrue(Path(argv[1]).is_file())
        # The pack shows the same task, before the guides, and the same settings and commands, after them, so a
        # session can act from the pack alone.
        pack = (folder / 'pack.md').read_text(encoding='utf-8')

        def shown(heading):
            return json.loads(pack.split('\n' + heading + '\n', 1)[1].split('```json\n', 1)[1].split('\n```', 1)[0])

        self.assertEqual(shown('# Your assignment'), {'task': task})
        self.assertEqual(shown('# Settings at launch'), {'settings': inp['settings']})
        self.assertEqual(shown('# Executable commands'), {'commands': inp['commands']})
        self.assertLess(pack.index('\n# Your assignment\n'), pack.index('<!-- begin '))
        self.assertLess(pack.rindex('<!-- end '), pack.index('\n# Executable commands\n'))
        # The pack is itself the first prompt: the host gives pack.md to the first turn (ending.run_turn), so the
        # session has its pack without reading a file, and no second file in its folder holds the same text. The
        # first lines of the pack say where the session works and name pack.md and input.json.
        self.assertFalse((folder / 'prompt.txt').exists())
        opening = pack.partition('\n\n')[0]
        self.assertTrue(opening.startswith(
            f'Your role in this do-math session is `peer`. Your working directory is {folder}.\n'))
        self.assertIn(str(folder / 'pack.md'), opening)
        self.assertIn(str(folder / 'input.json'), opening)

    def test_a_candidate_review_reads_its_assignment_without_the_hashes_of_the_candidate(self):
        # The transport check compares the hashes and reads them from input.json. A session cannot act on
        # them, and a candidate has one for each of its files.
        folder = self.session('r1')
        task = {'kind': 'candidate', 'candidate': str(folder / 'no-candidate'),
                'candidate_hashes': {'change.json': 'a' * 64, 'records/Small/root.md': 'b' * 64}}
        inp = self.pack(folder, 'review', task)
        self.assertEqual(inp['task'], task)
        self.assertEqual(read_json(folder / 'input.json')['task'], task)
        lead = self.lead(folder)
        self.assertNotIn('a' * 64, lead)
        self.assertNotIn('b' * 64, lead)
        shown = json.loads(lead.split('\n# Your assignment\n', 1)[1].split('```json\n', 1)[1].split('\n```', 1)[0])
        self.assertEqual(shown, {'task': {'kind': 'candidate', 'candidate': task['candidate']}})
        self.assertIn('without `candidate_hashes`', lead)

    def test_a_task_whose_last_sessions_were_cut_off_starts_from_the_last_report_and_names_each_of_them(self):
        # A session that continues a task starts from the report of the session before it. A session that was
        # cut off before it had carried that report over left none: the pack then names the last report that an
        # earlier session of the task left. And where the sessions before the last were cut off as well, one
        # directly after another, the pack says so, because the session after such a one was itself cut off and
        # may not have checked what that one left in its work/ and in its conversation
        # (reference/taking-over.md, "Checking the hand-over against the earlier sessions"). The folders are
        # those of ended sessions as the host leaves them: the end that the host records in end-check.json, by the
        # function with which it writes that record (ending.authorize), and the report where the session wrote or
        # carried one.
        def ended(name, basis, report):
            folder = self.session(name)
            authorize(folder, {'maximum': 3, 'resumptions': 0, 'request': None},
                      'worker' if basis == 'handed_over' else 'runner', basis, 'The end that the host recorded.')
            if report:
                (folder / 'output/report.md').write_text('Where the task stands.', encoding='utf-8')
            return folder

        handed, wrote = ended('handed', 'handed_over', True), ended('wrote', 'interrupted', True)
        early, again = ended('early', 'interrupted', False), ended('again', 'context_limit', False)

        def lead(name, *earlier):
            folder = self.session(name)
            self.pack(folder, 'attempt', {'continues': [str(path) for path in earlier]})
            return self.lead(folder)

        # One session was cut off before it carried the report over: the report of the session before it.
        text = lead('after-one', handed, early)
        self.assertIn('The last session was cut off.', text)
        self.assertIn(f'The last folder has no report at `{early / "output/report.md"}`.', text)
        self.assertIn(f'Start with the latest available report, `{handed / "output/report.md"}`.', text)
        self.assertNotIn('cut off in succession', text)
        text = lead('after-three', handed, wrote, early, again)
        self.assertIn(f'The last folder has no report at `{again / "output/report.md"}`.', text)
        self.assertIn(f'Start with the latest available report, `{wrote / "output/report.md"}`.', text)
        self.assertIn('The last 3 sessions in `continues` were cut off in succession.', text)
        text = lead('after-two', handed, early, wrote)
        self.assertIn(f'Start with the latest available report, `{wrote / "output/report.md"}`.', text)
        self.assertIn('The last 2 sessions in `continues` were cut off in succession.', text)
        self.assertNotIn('The last folder has no report', text)
        text = lead('after-none', early, again)
        self.assertIn('None of the earlier sessions left a report.', text)
        self.assertIn('The last 2 sessions in `continues` were cut off in succession.', text)
        self.assertNotIn('Start with the latest available report', text)
        # A valid handover can lack its report. The successor still needs the latest available one.
        missing = ended('missing', 'handed_over', False)
        text = lead('after-missing', wrote, missing)
        self.assertIn('The last session handed the task over to you.', text)
        self.assertIn(f'The last folder has no report at `{missing / "output/report.md"}`.', text)
        self.assertIn(f'Start with the latest available report, `{wrote / "output/report.md"}`.', text)
        text = lead('after-handed', early, handed)
        self.assertIn(f'Start with the latest available report, `{handed / "output/report.md"}`.', text)
        self.assertIn('The last session handed the task over to you.', text)
        self.assertNotIn('cut off', text)
        self.assertIn('Follow the last guide in this pack, `context/reference/taking-over.md`', text)
        self.assertEqual(self.guides(self.instance / 'sessions/after-handed')[-2:],
                         ['reference/retained-work.md', 'reference/taking-over.md'])
        both = self.session('both')
        self.pack(both, 'peer', {'continues': [str(early)], 'previous_partial_sessions': [str(wrote)],
                                 'previous_error': 'A later peer failed to prepare the change.'})
        lead = self.lead(both)
        self.assertIn('The last session in `continues` was cut off.', lead)
        self.assertIn('None of the sessions in `continues` left a report.', lead)
        self.assertIn('A later peer failed to prepare the change.', lead)

    def test_the_commands_of_input_json_run_once_their_placeholders_are_replaced(self):
        # A session has nothing but these argument arrays, so each kind is run as a session runs it.
        engine = Runner(self.instance, self.skill)
        attempt = self.running(engine, 'sattempt')
        commands = read_json(attempt / 'input.json')['commands']

        def run(argv, **replace):
            argv = [replace.get(part.strip('<>'), part) if part.startswith('<') else part for part in argv]
            self.assertFalse([part for part in argv if part.startswith('<')], 'a placeholder was left in place')
            # Without --timeout, `question_wait` ends only when the lease is the session's or the wait is
            # refused, so each command is given a limit here: one that does not return ends the test with an error.
            result = subprocess.run(argv, capture_output=True, cwd=attempt, timeout=120)
            return result.returncode, result.stdout.decode('utf-8')

        code, text = run(commands['canon'], command='frontier')
        self.assertEqual(code, 0, text)
        self.assertIn('Root: Small.root · state: open · revision 0', text)
        self.assertIn('- `Small.root` — odd numbers sum to a square — open', text)
        code, text = run(commands['updates'])
        self.assertEqual((code, json.loads(text)['root_state']), (0, 'unresolved'))
        request = attempt / 'work.json'
        write_json(request, {'objective': 'Prove the root.', 'investigation': 'An induction on n.',
                             'elements': ['Small.root']})
        code, text = run(commands['work'], file=str(request))
        answer = json.loads(text)
        self.assertEqual((code, answer['described'], answer['work']['elements']), (0, True, ['Small.root']), text)
        write_json(request, {'objective': 'Prove the root.', 'investigation': 'An induction on n.',
                             'elements': ['Small.absent']})
        code, text = run(commands['work'], file=str(request))
        self.assertEqual(code, 1, text)
        self.assertIn('not elements of the canon', json.loads(text)['error'])
        note = attempt / 'note.md'
        note.write_text('Our arguments meet at n = 7.', encoding='utf-8')
        code, text = run(commands['message'], recipient='sattempt', file=str(note))
        self.assertEqual(code, 0, text)
        delivered = read_json(Path(json.loads(text)['delivered']))
        self.assertEqual((delivered['from'], delivered['text']), ('sattempt', 'Our arguments meet at n = 7.'))
        code, text = run(commands['check'])
        self.assertEqual((code, json.loads(text)), (0, {'ok': True, 'errors': []}))
        code, text = run(commands['lean'], command='status')
        self.assertEqual((code, json.loads(text)['instance']), (0, str(self.instance)), text)
        # A producing session submits a folder of its own while its task goes on.
        established = attempt / 'work/established'
        established.mkdir()
        (established / 'report.md').write_text('What the part establishes.', encoding='utf-8')
        code, text = run(commands['submit'], folder=str(established))
        self.assertEqual((code, json.loads(text)['files']), (0, 1), text)
        # A session gives a search its request with --file, which the array leaves to it. Without one the command
        # says so, which shows that it took the session folder. The search itself is tested in test_search.py.
        code, text = run(commands['search'])
        self.assertEqual(code, 1, text)
        self.assertIn('give the request with --file', json.loads(text)['error'])
        # The question commands are the explorer's. A wait takes a lease that is free, a release gives it up, and a
        # question is taken under its lease.
        explore = self.running(engine, 'sexplore', 'explore')
        commands = read_json(explore / 'input.json')['commands']
        code, text = run(commands['question_wait'], question='q0')
        self.assertEqual((code, json.loads(text)['leased']), (0, True), text)
        code, text = run(commands['question_release'], question='q0')
        answer = json.loads(text)
        self.assertEqual((code, answer['released'], answer['holders']), (0, True, []), text)
        code, text = run(commands['question_lease'], question='q0')
        self.assertEqual((code, json.loads(text)['leased']), (0, True), text)
        code, text = run(commands['question_take'], question='q0')
        answer = json.loads(text)
        self.assertEqual((code, answer['taken'], answer['question']), (0, True, 'q0'), text)

        # prepare is the peer's and verify the review's; a change without Lean is prepared without a build.
        peer = self.session('speer')
        candidate = self.candidate(approaches={'Small/root/induction.md': (
            '---\ntitle: Induction on the number of terms\nsessions: sattempt\n---\n## Idea\n\n'
            'Compare the sum for n + 1 with the sum for n.\n\n## Where it stops\n\nThe arithmetic is unchecked.\n')},
            prepare=False)
        (peer / 'output').rmdir()
        candidate.rename(peer / 'output')
        commands = self.pack(peer, 'peer')['commands']
        code, text = run(commands['prepare'])
        self.assertEqual((code, json.loads(text).get('ok')), (0, True), text)
        self.assertTrue(read_json(peer / 'output/prepared.json')['ok'])
        review = self.session('sreview')
        commands = self.pack(review, 'review', {'kind': 'candidate', 'candidate': str(peer / 'output')})['commands']
        with self.subTest(command='verify'):
            code, text = run(commands['verify'])
            self.assertEqual((code, json.loads(text).get('ok')), (0, True), text)
            self.assertTrue(read_json(review / 'work/verify/outcome.json')['ok'])
        # Each is refused to the other role, with the reason.
        code, text = run(commands['prepare'])
        self.assertEqual(code, 1, text)
        self.assertIn('Only a peer or organizer can run prepare.', json.loads(text)['error'])

    def test_worker_commands_keep_auth_separate_from_customizations(self):
        folder = self.root / 'isolated'  # the command writes its two files into a folder; it reads no instance
        folder.mkdir()
        server = {'explicit': {'command': sys.executable, 'args': ['server.py']}}
        codex = worker_command('codex', 'codex/gpt-6.1-sol', 'xhigh', folder, server)
        # Retention copies the CLI's native transcript, so the worker session must persist.
        self.assertNotIn('--ephemeral', codex.argv)
        self.assertIn('--ignore-user-config', codex.argv)
        self.assertIn('--ignore-rules', codex.argv)
        self.assertIn('project_doc_max_bytes=0', codex.argv)
        self.assertIn('skip_host_skill_discovery', codex.argv)
        overrides = [codex.argv[i+1] for i, value in enumerate(codex.argv[:-1]) if value == '-c']
        # Codex splits a dotted override key literally, so a quoted component such as
        # mcp_servers."explicit".command becomes part of the server's name. TOML parsing
        # strips those quotes and would accept that form, so also require one whole-table override.
        self.assertEqual([value.partition('=')[0] for value in overrides if value.startswith('mcp_servers')],
                         ['mcp_servers'])
        self.assertEqual(tomllib.loads('\n'.join(overrides))['mcp_servers'], server)
        self.assertEqual(tomllib.loads('\n'.join(overrides))['developer_instructions'], '')
        for name in ('hooks', 'memories', 'plugins', 'apps', 'multi_agent'):
            self.assertTrue(any(codex.argv[i:i+2] == ['--disable', name] for i in range(len(codex.argv))))
        claude = worker_command('claude', 'claude/opus', 'xhigh', folder, server)
        self.assertNotIn('--no-session-persistence', claude.argv)
        self.assertNotIn('--bare', claude.argv)
        self.assertEqual(claude.argv[claude.argv.index('--setting-sources') + 1], '')
        # The two files asserted below reach the CLI only through these arguments. They name the files by absolute
        # paths, also where the folder is given relative to the current folder, since the CLI runs in the folder.
        self.assertEqual(claude.argv[claude.argv.index('--settings') + 1], str(folder.resolve() / 'worker-settings.json'))
        self.assertEqual(claude.argv[claude.argv.index('--mcp-config') + 1], str(folder.resolve() / 'worker-mcp.json'))
        previous = os.getcwd()
        os.chdir(folder.parent)
        try:
            relative = worker_command('claude', 'claude/opus', 'xhigh', Path(folder.name), server)
        finally:
            os.chdir(previous)
        self.assertEqual(relative.argv[relative.argv.index('--settings') + 1], str(folder.resolve() / 'worker-settings.json'))
        self.assertIn('--disable-slash-commands', claude.argv)
        self.assertIn('--strict-mcp-config', claude.argv)
        config = read_json(folder / 'worker-settings.json')
        self.assertTrue(config['disableAllHooks'])
        self.assertFalse(config['autoMemoryEnabled'])
        self.assertEqual(config['claudeMdExcludes'], ['**'])
        self.assertEqual(read_json(folder / 'worker-mcp.json')['mcpServers'], server)
        # A worker launched from an operator's Codex or Claude session starts a session of its own, not a nested one.
        parent = dict.fromkeys(('CODEX_THREAD_ID', 'CODEX_SESSION_ID', 'CLAUDE_CODE_SESSION_ID', 'CLAUDECODE'), 'parent')
        with patch.dict('os.environ', {**parent, 'TASK_PROBE': 'kept'}):
            env = worker_environment()
            self.assertEqual(set(parent) & set(env), set())
            self.assertEqual(env['TASK_PROBE'], 'kept')

    def test_a_worker_is_launched_without_the_tools_it_is_asked_to_withhold_and_with_all_of_them_otherwise(self):
        folder = self.root / 'withheld'
        folder.mkdir()
        plain = worker_command('claude', 'claude/opus', 'xhigh', folder, {})
        without = worker_command('claude', 'claude/opus', 'xhigh', folder, {}, withheld=('ScheduleWakeup', 'Monitor'))
        codex = worker_command('codex', 'codex/gpt-6.1-sol', 'xhigh', folder, {}, withheld=('ScheduleWakeup',))
        self.assertNotIn('--disallowedTools', plain.argv)
        self.assertEqual(without.argv[without.argv.index('--disallowedTools') + 1], 'ScheduleWakeup,Monitor')
        self.assertEqual(without.argv[:-2], plain.argv)
        self.assertNotIn('--disallowedTools', codex.argv)

    def test_runner_dispatch_launches_the_isolated_worker_command(self):
        # The session host executes launch.json, so the runner must record the isolated
        # worker command with the instance's explicit tools, not the bare base command.
        engine = Runner(self.instance, self.skill)
        engine.settings['mcp_servers'] = {'explicit': {'command': sys.executable, 'args': ['server.py']}}
        key = engine.producer('attempt')
        with self.mock_launch(engine):
            self.assertTrue(engine.dispatch(key))
        sid = engine.state['jobs'][key]['session']
        session = engine.state['sessions'][sid]
        launched = read_json(engine.session_dir(sid) / 'launch.json')['command']['argv']
        expected = worker_command(engine.settings['cli'][session['provider']], session['model'],
                                  session['effort'], engine.session_dir(sid), engine.settings['mcp_servers'])
        self.assertEqual(launched, expected.argv)

    def test_a_worker_that_receives_messages_runs_the_one_hook_that_hands_them_over(self):
        folder = self.root / 'a session'  # a space in the path, as a folder of the operator's can have
        folder.mkdir()
        open_messages(folder)
        # The command of the first turn and the command of a resumed turn each write the worker's settings.
        for resume_id in (None, '01234567-89ab-cdef-0123-456789abcdef'):
            command = worker_command('claude', 'claude/opus', 'xhigh', folder, {}, resume_id=resume_id)
            config = read_json(folder / 'worker-settings.json')
            # The hook stands in place of the key that switches hooks off. --setting-sources '' is then all
            # that keeps the hooks of the operator's project and account out of the worker.
            self.assertNotIn('disableAllHooks', config)
            self.assertEqual(command.argv[command.argv.index('--setting-sources') + 1], '')
            self.assertEqual(list(config['hooks']), ['PostToolBatch'])
            (group,) = config['hooks']['PostToolBatch']
            (entry,) = group['hooks']
            self.assertEqual(entry['type'], 'command')
        hook = [entry['command'], *entry['args']]

        def after_a_batch(event, argv=hook):
            """What the hook's command, started as the CLI starts it, exits with and prints for one event."""
            done = subprocess.run(argv, input=json.dumps(event).encode(), capture_output=True, cwd=folder)
            return done.returncode, done.stdout.decode()

        own = {'hook_event_name': 'PostToolBatch', 'cwd': str(folder), 'tool_calls': []}
        self.assertEqual(after_a_batch(own), (0, ''))  # nothing waits
        first = send_message(folder, 'runner', 'The context is filling.')
        second = send_message(folder, 'operator', 'The user asks whether the bound is sharp.')
        # Inside a sub-agent the event names the agent. The messages are the session's, and go on waiting.
        self.assertEqual(after_a_batch({**own, 'agent_id': 'a1', 'agent_type': 'general-purpose'}), (0, ''))
        self.assertTrue(first.is_file() and second.is_file())
        # With the program file missing, the hook's command ends with 1, which the CLI passes over. An
        # interpreter told to run the missing file itself would end with 2, which ends the session's turn.
        missing = [str(folder / 'no-such-hook.py') if part == entry['args'][-2] else part for part in hook]
        self.assertEqual(after_a_batch(own, missing)[0], 1)
        self.assertTrue(first.is_file() and second.is_file())
        # The session itself is handed both, in the order in which they were sent, each under its sender.
        code, printed = after_a_batch(own)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(printed), {'hookSpecificOutput': {
            'hookEventName': 'PostToolBatch',
            'additionalContext': 'Message from the runner for this session:\nThe context is filling.\n\n'
                                 'Message from the operator for this session:\n'
                                 'The user asks whether the bound is sharp.'}})
        # Each is handed over once, and what was handed over is kept.
        self.assertEqual(after_a_batch(own), (0, ''))
        self.assertEqual(sorted(path.name for path in (folder / 'messages/delivered').iterdir()),
                         [first.name, second.name])
        # The CLI passes a hook's text on whole only up to 10,000 characters. A message that would carry the
        # text past that waits for the next batch, so that neither it nor the one before it is cut.
        long = send_message(folder, 'operator', 'x' * 9_000)
        late = send_message(folder, 'runner', 'y' * 2_000)
        handed = json.loads(after_a_batch(own)[1])['hookSpecificOutput']['additionalContext']
        self.assertEqual(handed, 'Message from the operator for this session:\n' + 'x' * 9_000)
        self.assertTrue(late.is_file() and not long.is_file())
        handed = json.loads(after_a_batch(own)[1])['hookSpecificOutput']['additionalContext']
        self.assertEqual(handed, 'Message from the runner for this session:\n' + 'y' * 2_000)
        self.assertFalse(late.is_file())
        # A message that is longer than that by itself fits after no batch. It is handed over alone and does
        # not stay to hold back the messages sent after it.
        alone = send_message(folder, 'operator', 'z' * 10_500)
        handed = json.loads(after_a_batch(own)[1])['hookSpecificOutput']['additionalContext']
        self.assertEqual(handed, 'Message from the operator for this session:\n' + 'z' * 10_500)
        self.assertFalse(alone.is_file())

    @unittest.skipUnless(os.name == 'nt', 'only Windows refuses to move a file that another process holds open')
    def test_a_waiting_message_whose_file_another_process_holds_is_not_overtaken_by_a_later_one(self):
        # Windows does not move a file that another process has open without sharing its removal, as Python's
        # open has it, and the operator reads what waits in messages/. The held message stays, and the one sent
        # after it waits behind it. The hold is real: the file is open here while the hook's command runs.
        folder = self.root / 'held'
        folder.mkdir()
        open_messages(folder)
        worker_command('claude', 'claude/opus', 'xhigh', folder, {})
        (entry,) = read_json(folder / 'worker-settings.json')['hooks']['PostToolBatch'][0]['hooks']
        event = json.dumps({'hook_event_name': 'PostToolBatch', 'cwd': str(folder), 'tool_calls': []}).encode()

        def after_a_batch():
            done = subprocess.run([entry['command'], *entry['args']], input=event, capture_output=True, cwd=folder)
            return done.returncode, done.stdout.decode()

        first = send_message(folder, 'operator', 'Take the bound to be 7.')
        second = send_message(folder, 'operator', 'Correction: the bound is 9.')
        with first.open('rb'):
            self.assertEqual(after_a_batch(), (0, ''))
        self.assertTrue(first.is_file() and second.is_file())
        self.assertEqual(json.loads(after_a_batch()[1])['hookSpecificOutput']['additionalContext'],
                         'Message from the operator for this session:\nTake the bound to be 7.\n\n'
                         'Message from the operator for this session:\nCorrection: the bound is 9.')

    def test_dispatch_makes_the_messages_folder_for_a_session_of_either_cli(self):
        engine = Runner(self.instance, self.skill)
        # The settings of the fixture give every role the first entry of `models`, a Codex model. The review
        # is given a Claude model here.
        engine.settings['roles'] = {'review': [{'model': 'claude/opus', 'effort': 'xhigh'}]}
        keys = {'codex': engine.producer('attempt'),
                'claude': engine.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': [],
                                                    'purpose': 'Examine the questioned proof.'})}
        for provider, key in keys.items():
            with self.subTest(provider=provider), self.mock_launch(engine):
                self.assertTrue(engine.dispatch(key))
                sid = engine.state['jobs'][key]['session']
                self.assertEqual(engine.state['sessions'][sid]['provider'], provider)
                self.assertNotIn('launch_error', engine.state['sessions'][sid])
                folder = engine.session_dir(sid)
                self.assertTrue((folder / 'messages/delivered').is_dir())
                # The command the host runs was built after the folder was made, so it holds the hook: in the
                # settings file of a Claude worker, and among the options of a Codex worker, which is given
                # the model list written into its folder as well.
                if provider == 'claude':
                    self.assertIn('hooks', read_json(folder / 'worker-settings.json'))
                else:
                    argv = read_json(folder / 'launch.json')['command']['argv']
                    self.assertIn('--dangerously-bypass-hook-trust', argv)
                    self.assertTrue(any(option.startswith('hooks.PostToolUse=') for option in argv))
                    self.assertIn('model_catalog_json=' + json.dumps((folder / CODEX_MODELS).as_posix()), argv)
                    self.assertEqual(codex_window(folder), CODEX_LISTED)

    def codex_hook(self, command, event, cwd):
        """What the hook command of a Codex worker exits with and prints for one event, started as the CLI
        starts it: by a shell, which is PowerShell on Windows."""
        shell = ([shutil.which('pwsh') or shutil.which('powershell'), '-NoProfile', '-Command', command]
                 if os.name == 'nt' else ['sh', '-c', command])
        done = subprocess.run(shell, input=json.dumps(event).encode(), capture_output=True, cwd=cwd)
        return done.returncode, done.stdout.decode()

    def test_a_codex_worker_that_receives_messages_runs_the_hook_and_is_given_a_model_list_of_the_runners_own(self):
        folder = self.root / "the operator's session"  # a space and a quotation mark in the path
        folder.mkdir()
        open_messages(folder)
        home = self.root / 'codex-home'
        listed = codex_models(home, 'gpt-6.2-astra', 'gpt-6.1-sol', shell_type='unified_exec')
        server = {'explicit': {'command': sys.executable, 'args': ['server.py']}}
        with patch.dict(os.environ, {'CODEX_HOME': str(home)}):
            # The command of the first turn and the command of a resumed turn each write the list anew.
            for resume_id in (None, '01234567-89ab-cdef-0123-456789abcdef'):
                (folder / CODEX_MODELS).unlink(missing_ok=True)
                command = worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', folder, server, resume_id=resume_id)
                argv = command.argv
                pairs = [argv[i:i + 2] for i in range(len(argv) - 1)]
                # The hooks are on, and what the runner gives is all there is to run: the operator's own
                # configuration stays out, and the hooks given here run without a recorded trust.
                self.assertIn(['--enable', 'hooks'], pairs)
                self.assertNotIn(['--disable', 'hooks'], pairs)
                self.assertIn('--dangerously-bypass-hook-trust', argv)
                self.assertIn('--ignore-user-config', argv)
                for name in ('memories', 'plugins', 'apps', 'multi_agent'):
                    self.assertIn(['--disable', name], pairs)
                self.assertEqual(argv[-1:] if resume_id is None else argv[-3:],
                                 ['-'] if resume_id is None else ['resume', resume_id, '-'])
                config = tomllib.loads('\n'.join(argv[i + 1] for i, value in enumerate(argv[:-1]) if value == '-c'))
                self.assertEqual(config['mcp_servers'], server)
                # The list is the CLI's own as it stands, the entries of the other models and the provider's
                # instructions among it, with the largest window of the session's model raised and nothing
                # else changed. The CLI is asked for that window, and for no compaction limit, which could only
                # lower the point.
                raised = CODEX_LISTED * CODEX_WINDOW_FACTOR
                self.assertEqual(Path(config['model_catalog_json']), folder / CODEX_MODELS)
                self.assertEqual(config['model_context_window'], raised)
                self.assertNotIn('model_auto_compact_token_limit', config)
                source = read_json(listed)
                self.assertEqual([entry['slug'] for entry in source['models']], ['gpt-6.2-astra', 'gpt-6.1-sol'])
                self.assertEqual(read_json(folder / CODEX_MODELS), {'models': [
                    {**source['models'][0], 'max_context_window': raised}, source['models'][1]]})
                self.assertEqual(source['models'][0]['model_messages'],
                                 {'instructions_template': 'The instructions of the provider.'})
                # What was read and what was given stands beside it.
                self.assertEqual(read_json(folder / CODEX_WINDOW), {
                    'model': 'gpt-6.2-astra', 'source': str(listed), 'fetched_at': source['fetched_at'],
                    'client_version': '0.173.0', 'window': CODEX_LISTED, 'given': raised})
                self.assertEqual(codex_window(folder), CODEX_LISTED)
                # One program at two events: after each tool call, with whatever it returns passed on whole,
                # and before a compaction.
                self.assertEqual(sorted(config['hooks']), ['PostToolUse', 'PreCompact'])
                ((handing,),) = [group['hooks'] for group in config['hooks']['PostToolUse']]
                ((holding,),) = [group['hooks'] for group in config['hooks']['PreCompact']]
                self.assertEqual((handing['type'], handing['additionalContextLimit']), ('command', 0))
                self.assertEqual(holding, {key: value for key, value in handing.items() if key != 'additionalContextLimit'})
        if os.name == 'nt' and not (shutil.which('pwsh') or shutil.which('powershell')):
            self.skipTest('no PowerShell to start the hook command with')
        command = handing['command']
        own = {'hook_event_name': 'PostToolUse', 'cwd': str(folder), 'tool_name': 'Bash', 'tool_response': 'out'}
        self.assertEqual(self.codex_hook(command, own, folder), (0, ''))  # nothing waits
        first = send_message(folder, 'runner', 'The context is filling.')
        second = send_message(folder, 'operator', 'The user asks whether the bound is sharp.')
        # Inside a sub-agent the event names the agent. The messages are the session's, and go on waiting.
        self.assertEqual(self.codex_hook(command, {**own, 'agent_id': 'a1', 'agent_type': 'default'}, folder), (0, ''))
        self.assertTrue(first.is_file() and second.is_file())
        # With the program file missing, the command ends with 1, which the CLI passes over. An interpreter told
        # to run the missing file itself would end with 2, and the CLI would put its complaint in the place of
        # the result of the tool call.
        self.assertIn(str(HOOK), command)
        self.assertEqual(self.codex_hook(command.replace(str(HOOK), str(folder / 'no-such-hook.py')), own, folder)[0], 1)
        self.assertTrue(first.is_file() and second.is_file())
        # The session itself is handed both, under the name of the event that the CLI gave.
        code, printed = self.codex_hook(command, own, folder)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(printed), {'hookSpecificOutput': {
            'hookEventName': 'PostToolUse',
            'additionalContext': 'Message from the runner for this session:\nThe context is filling.\n\n'
                                 'Message from the operator for this session:\n'
                                 'The user asks whether the bound is sharp.'}})
        self.assertEqual(self.codex_hook(command, own, folder), (0, ''))
        # Before a compaction of a sub-agent's conversation the hook does nothing: that conversation is the
        # CLI's to keep within its window. Before one of the session's own it ends the turn and leaves its
        # file in the folder of the turn that is running, which is the session folder for the first turn.
        compacting = {'hook_event_name': 'PreCompact', 'cwd': str(folder), 'trigger': 'auto'}
        self.assertEqual(self.codex_hook(command, {**compacting, 'agent_id': 'a1'}, folder), (0, ''))
        self.assertFalse(context_limit(folder, 'codex'))
        waiting = send_message(folder, 'operator', 'A message that is not handed over at this event.')
        code, printed = self.codex_hook(command, compacting, folder)
        self.assertEqual((code, json.loads(printed)['continue']), (0, False))
        self.assertEqual(read_json(folder / HELD)['trigger'], 'auto')
        self.assertTrue(context_limit(folder, 'codex'))
        self.assertTrue(waiting.is_file())
        for number in (1, 2):
            (folder / 'turns' / f'{number:04d}').mkdir(parents=True)
        self.assertEqual(self.codex_hook(command, compacting, folder)[0], 0)
        self.assertFalse(context_limit(folder / 'turns/0001', 'codex'))
        self.assertTrue(context_limit(folder / 'turns/0002', 'codex'))
        # The CLI gives the hook the identity of the session and the record of the conversation that is about
        # to be compacted. Where the record is another conversation's, as a sub-agent's is, the turn goes on.
        (folder / 'turns/0003').mkdir()
        identity = '01a23a4f-28e1-7ed2-8a58-a0701bbd94c5'
        named = {**compacting, 'session_id': identity}
        other = 'C:/codex/sessions/2026/12/03/rollout-2026-12-03T14-10-08-01a23a4f-5998-71b3-9da4-ba2e0e7f5033.jsonl'
        self.assertEqual(self.codex_hook(command, {**named, 'transcript_path': other}, folder), (0, ''))
        self.assertFalse(context_limit(folder / 'turns/0003', 'codex'))
        own_record = f'C:/codex/sessions/2026/12/03/rollout-2026-12-03T14-09-56-{identity}.jsonl'
        self.assertEqual(self.codex_hook(command, {**named, 'transcript_path': own_record}, folder)[0], 0)
        self.assertTrue(context_limit(folder / 'turns/0003', 'codex'))

    def test_messages_are_handed_over_once_where_the_hook_is_started_several_times_at_once(self):
        # Tool calls of a Codex session that end together start the program once for each of them.
        folder = self.root / 'together'
        folder.mkdir()
        open_messages(folder)
        texts = [f'Message number {number}.' for number in range(12)]
        for text in texts:
            send_message(folder, 'operator', text)
        event = json.dumps({'hook_event_name': 'PostToolUse', 'cwd': str(folder), 'tool_name': 'Bash'}).encode()

        def started():
            return subprocess.Popen([sys.executable, '-I', str(HOOK), str(folder)], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, cwd=folder)

        from concurrent.futures import ThreadPoolExecutor

        handed = []
        with ThreadPoolExecutor(max_workers=4) as workers:
            for _ in range(4):
                together = [started() for _ in range(4)]
                replies = [workers.submit(process.communicate, event) for process in together]
                for process, reply in zip(together, replies):
                    printed = reply.result()[0].decode()
                    self.assertEqual(process.returncode, 0)
                    if printed:
                        handed += json.loads(printed)['hookSpecificOutput']['additionalContext'].split('\n\n')
                if not any((folder / 'messages').glob('*.json')):
                    break
        # Each message was handed over by one of them and by no other, and none is left waiting.
        self.assertEqual(sorted(handed), sorted('Message from the operator for this session:\n' + text for text in texts))
        self.assertEqual(list((folder / 'messages').glob('*.json')), [])

    def test_only_the_hook_that_moves_a_message_returns_it(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from message_hook import deliver

        folder = self.root / 'simultaneous'
        folder.mkdir()
        open_messages(folder)
        queued = send_message(folder, 'operator', 'A correction.')
        ready = Barrier(2, timeout=10)
        # Let both hooks observe the waiting file before either can claim the batch.
        with patch('message_hook.check_instance', side_effect=lambda _: ready.wait()), ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(deliver, [folder, folder]))
        self.assertCountEqual(results, [None, HANDED % ('operator', 'A correction.')])
        self.assertTrue((folder / 'messages/delivered' / queued.name).is_file())
        self.assertFalse(queued.exists())

    def test_a_codex_session_is_not_launched_with_an_entry_that_the_clis_model_list_does_not_give(self):
        home = self.root / 'codex-home'
        told, untold = self.root / 'told', self.root / 'untold'
        for folder in (told, untold):
            folder.mkdir()
        open_messages(told)
        entry = {'slug': 'gpt-6.2-astra', 'max_context_window': CODEX_LISTED}
        home.mkdir()
        fetched = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime()) + '.5Z'

        def listed(content):
            """Put a list into the CLI's folder: text as it stands, and a list of models as one fetched now."""
            if not isinstance(content, str):
                content = json.dumps({'fetched_at': fetched, **content})
            (home / 'models_cache.json').write_text(content, encoding='utf-8')

        with patch.dict(os.environ, {'CODEX_HOME': str(home)}):
            cases = [('no list', None), ('no JSON', '{"models": ['), ('no models', {'etag': 'W/"x"'}),
                     ('models that are no list of entries', {'models': 5}),
                     ('no time at which it was fetched', json.dumps({'models': [entry]})),
                     ('a time that is none', {'models': [entry], 'fetched_at': 'this morning'}),
                     ('a window that the conversation fills before the session is asked',
                      {'models': [{**entry, 'max_context_window': CODEX_CONTEXT_MESSAGE_TOKENS}]}),
                     ('no entry of the model', {'models': [{**entry, 'slug': 'gpt-6.1-sol'}, 'not an entry']}),
                     ('two entries of the model', {'models': [entry, entry]}),
                     *((f'a window that is {window!r}', {'models': [{**entry, 'max_context_window': window}]})
                       for window in (None, '872000', 0, -1, True, 872000.0))]
            for name, content in cases:
                with self.subTest(case=name):
                    if content is not None:
                        listed(content)
                    with self.assertRaises(ValueError) as refused:
                        worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
                    self.assertIn(str(home / 'models_cache.json'),
                                  str(refused.exception))
                    self.assertFalse((told / CODEX_MODELS).exists() or (told / CODEX_WINDOW).exists())
            # The entry of an absent model is named in the refusal, and so is the value that is no window.
            listed({'models': [{**entry, 'max_context_window': '872000'}]})
            with self.assertRaises(ValueError) as refused:
                worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
            self.assertIn("Invalid max_context_window for gpt-6.2-astra", str(refused.exception))
            self.assertIn("positive integer in tokens, got '872000' (type str)", str(refused.exception))
            # A list that is old although the CLI was told to bring it up to date was not brought up to date.
            # The age that is taken is the runtime's own here, where the tests otherwise take any.
            (home / 'models_cache.json').unlink()
            codex_models(home, 'gpt-6.2-astra', age=7200)
            with patch('launch.CODEX_LIST_SECONDS', 3600), self.assertRaises(ValueError) as refused:
                worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
            self.assertRegex(str(refused.exception), r'72\d\d\.\d seconds ago')
            self.assertIn('up to 3600 seconds old', str(refused.exception))
            self.assertFalse((told / CODEX_MODELS).exists())
            # A try that fails is made again, as where the CLI was rewriting its list or its provider did not
            # answer once; the launch is given up only when every try has failed.
            listed({'models': [entry]})
            failing = iter([ValueError('the provider did not answer'), None])

            def once(executable):
                answer = next(failing)
                if answer:
                    raise answer

            with patch('launch.codex_refresh', side_effect=once) as asked:
                worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
            self.assertEqual(asked.call_count, 2)
            self.assertTrue((told / CODEX_MODELS).is_file())
            (told / CODEX_MODELS).unlink()
            (told / CODEX_WINDOW).unlink()
            with patch('launch.codex_refresh', side_effect=ValueError('the provider did not answer')) as asked, \
                    self.assertRaisesRegex(ValueError, 'the provider did not answer'):
                worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
            self.assertEqual(asked.call_count, 3)
            # Before the list is read the CLI is told to bring it up to date, by a command of its own. Where the
            # CLI cannot be started or the command ends with an error, the session is not launched with whatever
            # list is there. The command is run here as the runtime runs it, against a stand-in for the CLI.
            listed({'models': [entry]})
            calls = self.root / 'calls.txt'
            program = self.root / 'cli.py'
            program.write_text('import sys\nopen(sys.argv[1], "a").write(" ".join(sys.argv[3:]) + "\\n")\n'
                               'sys.stderr.write("the provider did not answer")\nsys.exit(int(sys.argv[2]))\n',
                               encoding='utf-8')

            def cli(code):
                """A stand-in for the CLI that ends with `code`: the interpreter with the program and its two
                arguments, as one executable, which the command of the runtime is then given its own after."""
                real = subprocess.run

                def run(argv, **options):
                    return real([sys.executable, str(program), str(calls), str(code), *argv[1:]], **options)
                return patch('launch.subprocess.run', side_effect=run)

            with patch('launch.codex_refresh', CODEX_REFRESH):
                with cli(0):
                    worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
                self.assertEqual(calls.read_text(), 'debug models\n')
                self.assertTrue((told / CODEX_MODELS).is_file())
                (told / CODEX_MODELS).unlink()
                (told / CODEX_WINDOW).unlink()
                calls.unlink()
                with cli(3), self.assertRaises(ValueError) as refused:
                    worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', told)
                self.assertIn('did not bring its model list up to date (`codex debug models` ended with code 3: '
                              'the provider did not answer)', str(refused.exception))
                self.assertEqual(calls.read_text(), 'debug models\n' * 3)
                with self.assertRaises(ValueError) as refused:
                    worker_command(str(self.root / 'no-such-cli'), 'codex/gpt-6.2-astra', 'xhigh', told)
                self.assertIn('did not bring its model list up to date', str(refused.exception))
                self.assertFalse((told / CODEX_MODELS).exists() or (told / CODEX_WINDOW).exists())
            # A session that receives no messages is given no entry, and needs no list.
            command = worker_command('codex', 'codex/gpt-6.2-astra', 'xhigh', untold)
            self.assertFalse(any(option.startswith('model_catalog_json=') for option in command.argv))
            self.assertIn('model_context_window=1000000', command.argv)
            # The runner records the refusal as that of a launch that failed, starts no host, and cancels the
            # session, so that the job is tried again, on the next model of its list where it has one.
            listed({'models': []})
            engine = Runner(self.instance, self.skill)
            key = engine.producer('attempt')
            with patch('runner.subprocess.Popen') as host:
                self.assertTrue(engine.dispatch(key))
            host.assert_not_called()
            sid = engine.state['jobs'][key]['session']
            session = engine.state['sessions'][sid]
            self.assertEqual(session['provider'], 'codex')
            self.assertIn('has 0 entries for gpt-6.1-sol', session['launch_error'])
            self.assertTrue((engine.session_dir(sid) / 'CANCEL').exists())

    def test_the_operators_message_waits_for_a_running_session_that_receives_messages(self):
        engine = Runner(self.instance, self.skill)
        folder = self.running(engine, 'smessage')
        engine.state['sessions']['smessage']['host'] = process_identity(os.getpid())
        engine.save()
        note = self.root / 'note.txt'
        note.write_text('The user asks whether the bound is sharp.', encoding='utf-8')

        def send():
            with patch('builtins.print') as shown:
                code = main(['message', str(self.instance), 'smessage', '--file', str(note)])
            return code, json.loads(shown.call_args.args[0])

        open_messages(folder)  # as the runner makes the folder of messages for a session it launches
        engine.state['sessions']['smessage']['provider'] = 'claude'
        engine.save()
        code, answer = send()
        self.assertEqual(code, 0)
        waiting = Path(answer['message'])
        self.assertEqual(waiting.parent, (folder / 'messages').resolve())
        message = read_json(waiting)
        self.assertEqual((message['from'], message['text']),
                         ('operator', 'The user asks whether the bound is sharp.'))
        self.assertNotIn('shortened', answer)
        # The Claude CLI hands a session a message whole only up to message_hook.WHOLE characters, under the line
        # that names its sender. A longer message is sent as it is, and the command says that the session
        # receives the beginning of it; a message that just fits is not marked. The Codex CLI hands on whatever
        # the hook returns, so a longer message to a session on it is not marked either.
        fits = WHOLE - len(HANDED % ('operator', ''))
        for provider, length, shortened in (('claude', fits, False), ('claude', fits + 1, True),
                                            ('codex', fits + 1, False)):
            engine.state['sessions']['smessage']['provider'] = provider
            engine.save()
            note.write_text('x' * length, encoding='utf-8')
            code, answer = send()
            self.assertEqual(code, 0)
            self.assertEqual(read_json(Path(answer['message']))['text'], 'x' * length)
            self.assertEqual('shortened' in answer, shortened)
            if shortened:
                self.assertIn(f'Queued {WHOLE + 1} characters', answer['shortened'])
                self.assertIn('If delivered', answer['shortened'])
                self.assertIn('a path to the full text', answer['shortened'])
        # A session whose host has ended would never be handed the message.
        engine.state['sessions']['smessage']['host'] = None
        engine.save()
        code, answer = send()
        self.assertEqual(code, 1)
        self.assertEqual(answer['error'], 'session is no longer running')
        self.assertEqual(len(list((folder / 'messages').glob('*.json'))), 4)

    def test_context_request_applies_to_every_worker_model(self):
        folder = self.root / 'long-context'
        folder.mkdir()
        for model in ('codex/gpt-6.1-sol', 'codex/gpt-6-astra', 'codex/custom-model'):
            with self.subTest(model=model):
                command = worker_command('codex', model, 'xhigh', folder)
                overrides = [command.argv[i + 1] for i, arg in enumerate(command.argv[:-1]) if arg == '-c']
                config = tomllib.loads('\n'.join(overrides))
                self.assertEqual(config['model_context_window'], 1_000_000)
                self.assertEqual(config['model_auto_compact_token_limit'], 950_000)
                self.assertEqual(command.argv[command.argv.index('--model') + 1], model.split('/', 1)[1])
                self.assertEqual(command.argv[-1], '-')
        for model, expected in (
            ('claude/opus', 'opus[1m]'), ('claude/sonnet', 'sonnet[1m]'),
            ('claude/haiku', 'haiku[1m]'), ('claude/custom-model', 'custom-model[1m]'),
            ('claude/claude-opus-4-6', 'claude-opus-4-6[1m]'),
            ('claude/opus[1m]', 'opus[1m]'), ('claude/opus[1M]', 'opus[1m]'),
            ('claude/sonnet[200k]', 'sonnet[1m]'),
        ):
            with self.subTest(model=model):
                command = worker_command('claude', model, 'xhigh', folder)
                self.assertEqual(command.argv[command.argv.index('--model') + 1], expected)
                self.assertIn('--strict-mcp-config', command.argv)
        with patch.dict(os.environ, {'CLAUDE_CODE_DISABLE_1M_CONTEXT': '1',
                                     'CLAUDE_AUTOCOMPACT_PCT_OVERRIDE': '20',
                                     'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '200000',
                                     'DISABLE_AUTO_COMPACT': '1', 'DISABLE_COMPACT': '1'}):
            # A session that is sent no message keeps its compaction, whatever the operator's shell holds: a
            # session of the two commands, which gives no folder, and a session without the folder for
            # messages.
            for environment in (worker_environment(), worker_environment(folder)):
                self.assertNotIn('CLAUDE_CODE_DISABLE_1M_CONTEXT', environment)
                self.assertNotIn('CLAUDE_AUTOCOMPACT_PCT_OVERRIDE', environment)
                self.assertNotIn('DISABLE_AUTO_COMPACT', environment)
                self.assertNotIn('DISABLE_COMPACT', environment)
                self.assertEqual(environment['CLAUDE_CODE_AUTO_COMPACT_WINDOW'], '950000')
            self.assertEqual(os.environ['CLAUDE_CODE_AUTO_COMPACT_WINDOW'], '200000')
            # A session that receives messages is told by its host when its context is nearly full and hands
            # its task over, so the CLI does not compact its conversation.
            told = self.root / 'told'
            told.mkdir()
            open_messages(told)
            environment = worker_environment(told)
            self.assertEqual(environment['DISABLE_AUTO_COMPACT'], '1')
            self.assertNotIn('CLAUDE_CODE_AUTO_COMPACT_WINDOW', environment)
            self.assertNotIn('DISABLE_COMPACT', environment)

    def test_the_limits_in_a_workers_environment_are_the_runtimes_own_whatever_the_operators_shell_holds(self):
        folder, told = self.root / 'without-messages', self.root / 'with-messages'
        folder.mkdir()
        told.mkdir()
        open_messages(told)  # as the runner makes the folder of messages for a session it launches
        with patch.dict(os.environ, {'CLAUDE_CODE_MAX_OUTPUT_TOKENS': '32000'}):
            # The worker's output cap is explicit, not the operator's or the CLI default.
            self.assertEqual(worker_environment()['CLAUDE_CODE_MAX_OUTPUT_TOKENS'], '128000')
        # A configured MCP server that starts slowly under load must still be attached (launch.MCP_STARTUP_MS).
        with patch.dict(os.environ, {'MCP_TIMEOUT': '5000'}):
            self.assertEqual(worker_environment()['MCP_TIMEOUT'], '180000')
        # Sub-agents a worker left running when its turn ended get two hours, not the CLI's default ten
        # minutes (operator/recovery.md).
        with patch.dict(os.environ, {'CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS': '600000'}):
            self.assertEqual(worker_environment()['CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS'], '7200000')
        # A command of a worker's shell tool may be given up to two hours, as a search of the canon that waits for
        # its answer needs, whatever the operator's shell holds; the default limit is the CLI's own, so the
        # operator's is not passed on (launch.SHELL_MAX_TIMEOUT_MS).
        with patch.dict(os.environ, {'BASH_MAX_TIMEOUT_MS': '600000', 'BASH_DEFAULT_TIMEOUT_MS': '60000'}):
            for environment in (worker_environment(), worker_environment(folder), worker_environment(told)):
                self.assertEqual(environment['BASH_MAX_TIMEOUT_MS'], '7200000')
                self.assertNotIn('BASH_DEFAULT_TIMEOUT_MS', environment)
            self.assertEqual(os.environ['BASH_DEFAULT_TIMEOUT_MS'], '60000')
        with patch.dict(os.environ):
            os.environ.pop('BASH_MAX_TIMEOUT_MS', None)
            self.assertEqual(worker_environment()['BASH_MAX_TIMEOUT_MS'], '7200000')

    def test_withdrawn_proof_keeps_its_explanation_visible(self):
        self.prove_root(INFORMAL)
        self.assertEqual(replay(self.instance)['root_state'], 'informal_proved')
        self.event('v1', 'review', comprehensive([finding('The quantified domain was narrower than the statement.',
                                                          version=1, invalidates=['Small.root'])]))
        model = replay(self.instance)
        render(self.instance, model, [])
        self.assertEqual(model['root_state'], 'unresolved')
        self.assertEqual(model['elements']['Small.root']['standing'], 'not_confirmed')
        self.assertEqual(model['remaining'], ['Small.root'])
        # The root is work that remains again, and the line that says so carries the reason.
        frontier = (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8')
        self.assertIn('- `Small.root` — odd numbers sum to a square — open; the proof has a gap or an error: '
                      'The quantified domain was narrower than the statement.', frontier)
        # The element's own view names the review that withdrew the confirmation.
        shown = view(self.instance, model, 'Small.root')
        self.assertIn('later review  v1 (confirmed): The quantified domain was narrower than the statement.', shown)
        # Only a proof confirmed as correct is accepted, so the verdict shown for a withdrawn proof is not "accepted".
        verdict = next(line for line in shown.splitlines() if line.startswith('verdict'))
        self.assertIn('review found a gap or an error in the proof', verdict)
        self.assertNotIn(', accepted', verdict)

    def test_root_completion_only_gates_new_producers_and_reopens_on_loss(self):
        engine = Runner(self.instance, self.skill)
        folder = self.running(engine, 'running')
        # The root is proved in Lean; the same change leaves a lead that no proof of the root uses.
        self.prove_root(FORMAL, engine=engine, modules={'Small/Lead.lean': LEAD},
                        records={'Small/lead.md': record_text('Doubling the number of terms multiplies the sum by four.')})
        self.assertEqual(engine.model['root_state'], 'formal_proved')
        self.assertTrue(engine.state['complete'])
        self.assertTrue(describe(folder, 'Small.lead', objective='Generalize the lead.')['described'])
        queued = [engine.producer(role) for role in ('attempt', 'explore')]
        review = engine.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})
        with patch.object(engine, 'populate'), patch.object(engine, 'dispatch') as dispatch, \
             patch.object(engine, 'producer') as producer:
            engine.schedule()
            producer.assert_not_called()
        self.assertEqual([call.args[0] for call in dispatch.call_args_list], [review])
        for key in queued:
            self.assertEqual(engine.state['jobs'][key]['status'], 'cancelled')
            pipeline = engine.state['jobs'][key]['pipeline']
            self.assertEqual(engine.state['pipelines'][pipeline]['stage'], 'done')
        self.assertEqual(engine.state['sessions']['running']['status'], 'running')
        self.assertEqual(engine.state['jobs'][engine.state['sessions']['running']['job']]['status'], 'running')
        self.event('v1', 'review', comprehensive([finding('Support withdrawn.', version=1, invalidates=['Small.root'])]))
        engine.model = replay(self.instance)
        with patch.object(engine, 'collect'), patch.object(engine, 'ensure_broker'), patch.object(engine, 'archive'), \
             patch.object(engine, 'schedule') as schedule:
            engine.tick()
        self.assertFalse(engine.state['complete'])
        schedule.assert_called_once()

    def test_every_role_receives_its_ordered_guides_and_output_contract(self):
        retired = ('what-research-is-for.md', 'user-writing-preferences.md')
        # work.md goes to the roles that describe their work, retained-work.md to the producing roles,
        # records.md to the roles that write or judge the written texts of the canon, and examinations.md to the
        # roles that launch an examination.
        references = {
            'attempt': ['literature.md', 'work.md', 'retained-work.md'],
            'explore': ['literature.md', 'retained-work.md'],
            'formalizer': ['retained-work.md'],
            'peer': ['literature.md', 'work.md', 'records.md', 'change-format.md', 'examinations.md'],
            'review': ['literature.md', 'records.md', 'change-format.md', 'review-output.md',
                       'examinations.md'],
            'organizer': ['records.md', 'change-format.md', 'organizer-output.md', 'q0-account.md',
                          'examinations.md'],
        }
        for role, specialized in references.items():
            with self.subTest(role=role):
                folder = self.session('reading-' + role)
                self.pack(folder, role, {'batch': []} if role == 'organizer' else None)
                # Every role states mathematics in Lean and reads the canon, so the canon and Lean guides
                # are common to all of them, between the writing guide and the tools.
                expected = ['reference/common.md', 'roles/' + role + '.md', 'reference/writing.md',
                            'reference/canon.md', 'reference/lean.md', 'reference/tools.md']
                expected += ['reference/' + name for name in specialized]
                self.assertEqual(self.guides(folder), expected)
                body = (folder / 'pack.md').read_text(encoding='utf-8')
                previous_end = -1
                for name in expected:
                    marker = '<!-- begin ' + name + ' -->'
                    begin = body.index(marker)
                    self.assertGreater(begin, previous_end)
                    previous_end = body.index('<!-- end ' + name + ' -->', begin)
                    snapshot = folder / 'context' / name
                    self.assertEqual(snapshot.read_bytes(), (self.skill / name).read_bytes())
                    expected_body = rebase_links(snapshot.read_text(encoding='utf-8-sig'),
                                                 snapshot, folder, folder / 'context')
                    if name == 'reference/examinations.md':
                        guide = expected_body
                        advisory = guide.index('## Before submitting a peer or organizer proposal')
                        official = guide.index('## Official sub-reviews')
                        waiting = guide.index('## Waiting, interruptions and retries')
                        retry = guide.index('### Recover an advisory examination')
                        resume = guide.index('### Recover an official sub-review')
                        if role == 'review':
                            expected_body = guide[:advisory] + guide[official:retry] + guide[resume:]
                        else:
                            expected_body = guide[:official] + guide[waiting:resume]
                    self.assertEqual(body[begin + len(marker):previous_end].strip(),
                                     expected_body.strip(), name)
                # The root and the assignment come before the first guide, and every other research view
                # comes after the last one.
                first = body.index('<!-- begin ' + expected[0] + ' -->')
                for heading in OPENING:
                    self.assertLess(body.index('\n' + heading + '\n'), first)
                self.assertLess(previous_end, body.index('\n# Frontier at launch\n', previous_end))
                self.assertEqual([p.name for p in (folder / 'context/roles').iterdir()],
                                 [role + '.md'])
                # The snapshot holds every reference that a guide of the pack links, so such a link leads to a
                # copy. The operator's guides, the method of the paper command and the operator's entry point are
                # not copied: no guide of the pack names them (context.assemble).
                self.assertEqual(sorted(p.name for p in (folder / 'context/reference').iterdir()),
                                 sorted(p.name for p in (self.skill / 'reference').glob('*.md')
                                        if p.name not in ('operations.md', 'lean-broker.md', 'paper-method.md')))
                successor = self.session('continuing-' + role)
                self.pack(successor, role, {'continues': [str(folder)]})
                self.assertEqual(self.guides(successor), expected + ['reference/taking-over.md'])
                for session in (folder, successor):
                    context = session / 'context'
                    self.assertFalse((context / 'SKILL.md').exists())
                    self.assertFalse((context / 'operator').exists())
                    pack = (session / 'pack.md').read_text(encoding='utf-8')
                    for guide in (*retired, 'operations.md', 'lean-broker.md', 'paper-method.md'):
                        self.assertFalse((context / 'reference' / guide).exists(), guide)
                        self.assertNotIn(guide, pack)
                    for name in self.guides(session):
                        self.assertEqual((context / name).read_bytes(), (self.skill / name).read_bytes())


if __name__ == '__main__':
    unittest.main()
