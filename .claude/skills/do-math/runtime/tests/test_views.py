"""The derived views of the research, the text views a session reads the canon through, and the dependency map of a
published instance."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_tool
import depmap
import knowledge
from canon import Canon
from coordination import board
from runner import Runner, main
from runtime_support import InstanceLock, file_stamp, git, read_json, write_json
from support import (ENTRY_REVIEW, GAP_REASON, HELD_REASON, SUM_ZERO, ScenarioCase, comprehensive, describe, finding, module_text,
                     record_text, theorem)

FRONTIER = '''\
- `Small.root` — odd numbers sum to a square — open; follows from `Small.colA` and `Small.monoB`
  - `Small.colA` — Col — open; follows from `Small.leafH`; a simpler or more explanatory proof is sought: The two cases can be merged into one.
    - `Small.leafH` — The first odd number is one. — open
  - `Small.monoB` — Mono — open · 1 approach tried
    - other proof: `Small.monoBAlt` — Mono from the first odd number. — the proof has a gap or an error: The addition is not carried out.
      - `Small.leafH` — The first odd number is one. — shown above
  - other proof: `Small.rootAlt` — The root by way 2, from Col and Diag. — follows from `Small.colA` and `Small.diagD`; a simpler or more explanatory proof is sought: Way 2 repeats the case split of way 1.
    - `Small.colA` — Col — shown above
    - `Small.diagD` — Diag — open; the proof has a gap or an error: The induction step is not justified.
      - `Small.stepF` (step) — The first five odd numbers sum to twenty-five. — open
'''


class ViewTests(ScenarioCase):
    """knowledge.render: frontier.md, folders.md, index.md, board.md and state.json."""

    def view(self, name):
        return (self.instance / 'knowledge' / name).read_text(encoding='utf-8')

    def stamps(self):
        """The identity of each rendered file; one that was written again, even with the same content, has another."""
        return {name: file_stamp(self.instance / 'knowledge' / name)
                for name in ('frontier.md', 'folders.md', 'index.md', 'board.md', 'state.json')}

    def rewritten(self, before):
        """The rendered files written since the stamps `before` were taken, in the order render writes them."""
        return [name for name, stamp in self.stamps().items() if stamp != before[name]]

    def test_identical_render_does_not_replace_files(self):
        self.ways()
        model = knowledge.replay(self.instance)
        knowledge.render(self.instance, model, [])
        before = self.stamps()
        knowledge.render(self.instance, model, [])
        self.assertEqual(self.rewritten(before), [])

    def test_a_board_change_writes_the_board_and_the_frontier_only_where_it_shows_the_work(self):
        self.ways()
        model = knowledge.replay(self.instance)
        knowledge.render(self.instance, model, [])
        row = {'pipeline': 'p1', 'session': 's1', 'role': 'attempt', 'stage': 'producing', 'work': None,
               'element': None, 'elements': [], 'question': None}
        before = self.stamps()
        knowledge.render(self.instance, model, [row])
        self.assertEqual(self.rewritten(before), ['board.md'])
        self.assertIn('Each entry shows an unfinished pipeline as last recorded. Its session may no longer be running.',
                      self.view('board.md'))
        self.assertIn('- p1 · producer: s1 · attempt · producing · elements: (not described yet)', self.view('board.md'))
        # The frontier counts the pipelines whose work names each element, so it follows a change of the work. A
        # row of the board is one pipeline and counts once.
        work = {'objective': 'Merge the two cases.', 'investigation': 'A common form of both.',
                'elements': ['Small.colA'], 'at': 1, 'session': 's2'}
        described = {**row, 'stage': 'peer', 'work': work, 'elements': ['Small.colA']}
        before = self.stamps()
        knowledge.render(self.instance, model, [described])
        self.assertEqual(self.rewritten(before), ['frontier.md', 'board.md'])
        self.assertIn('  - `Small.colA` — Col — open; follows from `Small.leafH`; a simpler or more explanatory proof is sought: The two cases can be merged into one. · listed on the board in 1 pipeline\n',
                      self.view('frontier.md'))

    def test_unreadable_existing_view_is_not_treated_as_missing(self):
        model = knowledge.replay(self.instance)
        knowledge.render(self.instance, model, [])
        original = Path.read_bytes
        # A refusal that carries a Windows error code other than those of a held file is raised at once.
        locked = PermissionError('view locked')
        locked.winerror = 1314

        def unreadable(path):
            if path.name == 'frontier.md':
                raise locked
            return original(path)

        with patch.object(Path, 'read_bytes', unreadable), patch('knowledge.write_text') as text:
            with self.assertRaisesRegex(PermissionError, 'view locked'):
                knowledge.render(self.instance, model, [])
        text.assert_not_called()

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_a_view_that_another_process_holds_for_a_moment_is_read_once_it_is_free(self):
        # A session that reads a view can hold its file without read sharing for a moment. The comparison with
        # what is rendered waits for the file, as the replacement of a view does, and the unchanged view stays.
        model = knowledge.replay(self.instance)
        knowledge.render(self.instance, model, [])
        before = self.stamps()
        original = Path.read_bytes
        # As Python's open reports a file that is held without read sharing: errno 13 and no Windows error code.
        refusals = [PermissionError(13, 'Permission denied')]

        def held_once(path):
            if path.name == 'frontier.md' and refusals:
                raise refusals.pop()
            return original(path)

        with patch.object(Path, 'read_bytes', held_once), patch('runtime_support.time.sleep') as sleep:
            knowledge.render(self.instance, model, [])
        self.assertEqual(sleep.call_count, 1)
        self.assertEqual(self.rewritten(before), [])

    def test_changed_research_updates_every_view_and_the_saved_state(self):
        self.split()
        before = knowledge.replay(self.instance)
        knowledge.render(self.instance, before, [])
        self.assertEqual(read_json(self.instance / 'knowledge/state.json'), before)
        self.replace_proof('Small.sumZero', theorem('sumZero', SUM_ZERO), 'A sum without terms is zero.',
                           description='The empty sum is zero.')
        model = knowledge.replay(self.instance)
        knowledge.render(self.instance, model, [])
        self.assertEqual(model['sequence'], before['sequence'] + 1)
        # state.json is the derived model itself, for whoever reads the research by machine.
        saved = read_json(self.instance / 'knowledge/state.json')
        self.assertEqual(saved, model)
        self.assertEqual((saved['root_state'], saved['remaining'], saved['elements']['Small.sumZero']['standing']),
                         ('unresolved', ['Small.sumSucc'], 'accepted'))
        self.assertIn(f"Revision: {model['sequence']} · Root: `Small.root` · State: open; follows from `Small.sumSucc`\n",
                      self.view('frontier.md'))
        self.assertIn(f"Revision: {model['sequence']}\n", self.view('index.md'))
        self.assertIn(f"Research revision: {model['sequence']}\n", self.view('board.md'))
        self.assertNotIn('Small.sumZero', self.view('frontier.md'))
        entry = saved['elements']['Small.sumZero']
        self.assertEqual((entry['lean_proof'], entry['formal'], entry['settled']), ('sorry', False, True))
        self.assertIn('- `Small.sumZero` · unit · proved; not yet formally verified in Lean — The empty sum is zero.',
                      self.view('index.md'))
        # Formalization changes what Lean establishes, while the statement remains settled.
        self.replace_proof('Small.sumZero', theorem('sumZero', SUM_ZERO, proof='rfl'),
                           'A sum without terms is zero.', description='The empty sum is zero.')
        formal = knowledge.replay(self.instance)
        knowledge.render(self.instance, formal, [])
        self.assertTrue(formal['elements']['Small.sumZero']['formal'])
        self.assertEqual(read_json(self.instance / 'knowledge/state.json'), formal)
        self.assertIn('- `Small.sumZero` · unit · proved; formally verified in Lean — The empty sum is zero.', self.view('index.md'))

    def test_the_frontier_view_shows_every_way_with_standings_reasons_approaches_and_holders(self):
        self.ways()
        view = self.view('frontier.md')
        # The root's state is said in the words of its line: what it follows from are the open statements beneath it,
        # Small.monoB reached through the step Small.stepE, which the view passes through.
        self.assertTrue(view.startswith('# Frontier\n\nRevision: 2 · Root: `Small.root` · State: open; follows from '
                                        '`Small.colA` and `Small.monoB`\n'))
        # The statement's own proof and separate proofs are displayed at different depths.
        self.assertIn('The frontier stops at settled statements and settled refutations.', view)
        self.assertIn('“other proof” or “blocked proof”', view)
        self.assertIn('`list --remaining` for work on the frontier', view)
        self.assertEqual(view.split('\n\n')[3] + '\n', FRONTIER)
        # Nothing the frontier passes over is listed: the settled unit, the accepted step, the unused statement.
        for name in ('unitG', 'stepE', 'strayS'):
            self.assertNotIn(name, view)
        # How many pipelines' work names an element stands beside it, wherever it is shown.
        runner = Runner(self.instance, self.skill)
        a, b, c = (self.session(runner, sid) for sid in ('sa', 'sb', 'sc'))
        describe(a, 'Small.colA', objective='Merge the two cases.')
        describe(b, 'Small.colA', objective='Merge the two cases.', investigation='Another way to merge them.')
        describe(c, 'Small.monoB', objective='Prove Mono.')
        knowledge.render(self.instance, runner.model, board(self.instance))
        lines = self.view('frontier.md').splitlines()
        self.assertIn('  - `Small.colA` — Col — open; follows from `Small.leafH`; a simpler or more explanatory proof is sought: The two cases can be merged into one. · listed on the board in 2 pipelines', lines)
        self.assertIn('    - `Small.colA` — Col — shown above · listed on the board in 2 pipelines', lines)
        self.assertIn('  - `Small.monoB` — Mono — open · 1 approach tried · listed on the board in 1 pipeline', lines)
        self.assertIn('    - `Small.leafH` — The first odd number is one. — open', lines)

    def test_the_frontier_view_names_concerns_with_the_review_that_examines_them(self):
        self.ways()
        self.event('v1', 'review', comprehensive(concerns=[
            {'id': 'gap', 'proof_versions': {'Small.colA': 1, 'Small.unitG': 1}, 'reason': 'A boundary case needs checking.',
             'evidence': 'The case n = 0.'}]))
        runner = Runner(self.instance, self.skill)
        knowledge.render(self.instance, runner.model, [])
        self.assertIn('\n## Concerns\n\n- v1/gap on `Small.colA`, `Small.unitG`: A boundary case needs checking. (pending); '
                      'comprehensive review pending assignment\n', self.view('frontier.md'))
        runner.populate()
        runner.save()
        [job] = [j for j in runner.state['jobs'].values() if j['role'] == 'review' and j['task']['kind'] == 'comprehensive']
        knowledge.render(self.instance, runner.model, [])
        self.assertIn(f"(pending); comprehensive review {job['id']} (pending)\n", self.view('frontier.md'))

    def test_the_frontier_view_lists_open_questions_by_statement_and_names_the_commands_that_print_the_rest(self):
        # What review does with question proposals, and how the list counts those it did not admit, is tested with
        # the questions (test_questions.QuestionKnowledgeTests).
        grounds = 'The proof uses the identity without saying what it shows.'
        self.questions('qops', [{'id': 'op-layers', 'statement': 'Why does each odd number complete a square?',
                                 'grounds': grounds}])
        view = self.view('frontier.md')
        # The list is read by every session at launch. It says what it shows and which commands print the rest.
        self.assertIn('\n# Questions\n\nAn open question is listed with its statement. Use `question <id>` to see '
                      'why researchers asked it and what they’ve learned so far. Resolved questions get one line each. '
                      'Use `questions --resolved` to read their statements.\n\n## q0\n\n'
                      'The root problem itself, taken as a whole.\n\n'
                      'State: open\nSource: the root statement\n', view)
        # An open question has its statement, its state and its source, and not the grounds on which it was asked.
        self.assertIn('## op-layers\n\nWhy does each odd number complete a square?\n\n'
                      'State: open\nSource: operator publication qops\n', view)
        self.assertNotIn('Grounds', view)
        self.assertNotIn(grounds, view)
        # The grounds are kept: the model holds them, and the view of the question prints them.
        self.assertEqual(knowledge.replay(self.instance)['questions']['op-layers']['grounds'], grounds)

    def test_the_index_lists_what_each_record_says_in_the_order_of_the_lean_structure(self):
        self.ways()
        view = self.view('index.md')
        self.assertTrue(view.startswith('# Index of the canon\n\nRevision: 2\n'))
        self.assertIn('Each module lists its declarations with their descriptions and current standing.', view)
        self.assertIn('An alternative proof has its own standing.', view)
        self.assertEqual([line for line in view.splitlines() if line.startswith(('## ', '- '))], [
            '## Small.Defs',
            '- `Small.oddSum` · unit · def — The sum of the first n odd numbers, defined by recursion on n.',
            '## Small.Root',
            # A proof that review found correct and whose statement is not proved says what it follows from, as on
            # its line in `list`: the root's own proof names Small.colA, which rests on Small.leafH, and Small.stepE,
            # whose proof names Small.monoB, neither of which has a proof. Small.unitG is proved, in Lean as well.
            '- `Small.root` · unit · open; follows from open statements — The sum of the first n odd numbers equals n times n.',
            '## Small.Way2',
            # Another proof of a statement: what that proof does, apart from the statement's other proofs.
            '- `Small.monoBAlt` · unit · the proof has a gap or an error · another proof of `Small.monoB` — Mono from the first odd number.',
            '- `Small.rootAlt` · unit · follows from open statements; a simpler or more explanatory proof is sought · another proof of `Small.root` — The root by way 2, from Col and Diag.',
            '## Small.Ways',
            '- `Small.colA` · unit · open; follows from open statements; a simpler or more explanatory proof is sought — The first two odd numbers sum to four.',
            '- `Small.diagD` · unit · open; the proof has a gap or an error — The first six odd numbers sum to thirty-six.',
            '- `Small.leafH` · unit · open — The first odd number is one.',
            '- `Small.monoB` · unit · open — The first three odd numbers sum to nine.',
            '- `Small.stepE` · step · open; follows from open statements — The first four odd numbers sum to sixteen.',
            '- `Small.stepF` · step · open — The first five odd numbers sum to twenty-five.',
            # Text of a record is shown as text: a sign that Markdown would read as markup is escaped.
            '- `Small.strayS` · unit · open — Seven odd numbers sum to forty-nine, which is &lt; 50.',
            '- `Small.unitG` · unit · proved; formally verified in Lean — The empty sum is zero.'])

    def test_the_board_shows_the_work_under_way_as_its_sessions_last_described_it(self):
        self.split()
        runner = Runner(self.instance, self.skill)
        a, b, c = (self.session(runner, sid) for sid in ('sa', 'sb', 'sc'))
        # Two tasks describe work on the same statement; a description as long as sessions write it, with
        # paragraphs, is shown whole in the board and its objective whole in the view of the element.
        objective = ('Prove the passage from n to n + 1: for every natural number n, the sum of the first n + 1 odd '
                     'numbers is the sum of the first n odd numbers with the odd number 2n + 1 added to it.')
        investigation = 'Unfold the definition of oddSum.\n\nThen compare both sides by rewriting.'
        describe(a, 'Small.sumSucc', 'Small.oddSum', objective=objective, investigation=investigation)
        describe(b, 'Small.sumSucc', objective='Prove the passage by a picture of nested squares.')
        # A formalizer's pipeline shows the statement it was given, without a declaration.
        formalizer = runner.state['jobs'][runner.producer('formalizer', {'element': 'Small.sumZero'})]['pipeline']
        knowledge.render(self.instance, runner.model, board(self.instance))
        view = self.view('board.md')
        self.assertTrue(view.startswith(f"# Research work under way\n\nResearch revision: {runner.model['sequence']}\n"))
        self.assertIn('Use the descriptions to check for overlap. They don’t reserve any statements.', view)
        self.assertIn('An exploration keeps its question until the runner publishes its contribution to that question '
                      'or review excludes the candidate carrying it. If a conflict delays that publication, look for the '
                      'question on the submission sent for reconciliation.', view)
        pipelines = {sid: runner.state['jobs'][runner.state['sessions'][sid]['job']]['pipeline'] for sid in ('sa', 'sb', 'sc')}
        self.assertIn(f"- {pipelines['sa']} · producer: sa · attempt · producing · elements: Small.oddSum, Small.sumSucc\n"
                      f"  Description source: session folder sa\n  Objective: {objective}\n"
                      '  Investigation: Unfold the definition of oddSum.\n\n  Then compare both sides by rewriting.\n', view)
        self.assertIn(f"- {pipelines['sb']} · producer: sb · attempt · producing · elements: Small.sumSucc\n"
                      '  Description source: session folder sb\n  Objective: Prove the passage by a picture of nested squares.\n', view)
        self.assertIn(f"- {pipelines['sc']} · producer: sc · attempt · producing · elements: (not described yet)\n", view)
        self.assertIn(f"- {formalizer} · producer: (not launched) · formalizer · queued · elements: Small.sumZero\n", view)
        self.assertNotIn('lease', view)
        # The view of an element names each pipeline whose work names it, with that work's objective.
        succ = canon_tool.view(self.instance, runner.model, 'Small.sumSucc').splitlines()
        self.assertIn('under way     sa (attempt, producing): ' + objective, succ)
        self.assertIn('under way     sb (attempt, producing): Prove the passage by a picture of nested squares.', succ)
        zero = canon_tool.view(self.instance, runner.model, 'Small.sumZero').splitlines()
        self.assertIn(f'under way     {formalizer} (formalizer, queued): '
                      'Assigned to formalize the statement Small.sumZero.', zero)

    def test_board_can_show_a_producer_waiting_for_its_first_model(self):
        runner = Runner(self.instance, self.skill)
        runner.producer('attempt')
        rows = board(self.instance, runner.state)
        self.assertEqual(rows[0]['stage'], 'queued')
        self.assertIsNone(rows[0]['session'])
        runner.producer('explore')
        knowledge.render(self.instance, knowledge.replay(self.instance), board(self.instance, runner.state))
        visible = self.view('board.md')
        self.assertIn('producer: (not launched)', visible)
        # The attempt has not described its work yet; the exploration is still choosing a question.
        self.assertIn('· attempt · queued · elements: (not described yet)', visible)
        self.assertIn('· explore · queued · question: (choosing)', visible)

    def test_board_view_shows_the_work_an_exploration_peer_describes(self):
        # A peer of any pipeline may describe the work it develops; board.md shows it under the exploration.
        runner = Runner(self.instance, self.skill)
        self.session(runner, 'sexplore', role='explore')
        peer = self.peer_session(runner, 'sexplore', 'speer')
        describe(peer, 'Small.root', objective='State the obstruction the exploration found as a lemma.')
        knowledge.render(self.instance, knowledge.replay(self.instance), board(self.instance, runner.state))
        visible = self.view('board.md')
        self.assertIn('· explore · peer · question: (none)', visible)
        self.assertIn('  Description source: session folder speer\n  Objective: State the obstruction the exploration found as a lemma.',
                      visible)

    def test_render_command_rebuilds_the_views_only_while_the_runner_is_off(self):
        self.direct()
        views = [self.instance / 'knowledge' / name
                 for name in ('frontier.md', 'index.md', 'board.md', 'state.json', 'folders.md')]
        for path in views:
            path.unlink()
        with InstanceLock(self.instance / 'runner/lock'), patch('builtins.print'):
            self.assertEqual(main(['render', str(self.instance)]), 1)
        self.assertFalse(any(path.exists() for path in views))
        with patch('builtins.print'):
            self.assertEqual(main(['render', str(self.instance)]), 0)
        self.assertIn('State: proved; not yet formally verified in Lean', self.view('frontier.md'))
        # A proved root is the whole frontier, and its line says that its proof is not formally verified yet.
        self.assertIn('- `Small.root` — odd numbers sum to a square — proved; not yet formally verified in Lean',
                      self.view('frontier.md').splitlines())
        self.assertIn('- `Small.root` · unit · proved; not yet formally verified in Lean — The sum of the first n odd '
                      'numbers equals n times n.', self.view('index.md'))
        self.assertIn('Research work under way', self.view('board.md'))
        self.assertEqual(read_json(views[3]), knowledge.replay(self.instance))
        self.assertEqual(self.command_line('index', self.instance), (0, self.view('folders.md')))


class CanonToolTests(ScenarioCase):
    """The text views of canon_tool, as a session runs them: `canon_tool.py <command> <session> ...`."""

    def tool(self, command, *arguments, code=0):
        returned, text = self.command_line(command, self.reader(), *arguments)
        self.assertEqual(returned, code, text)
        return text

    def changes(self):
        """The IDs of the published changes, in order."""
        model = knowledge.replay(self.instance)
        return [change['id'] for change in sorted(model['changes'].values(), key=lambda c: c['sequence'])]

    def test_frontier_prints_the_view_with_the_holders_and_counts_the_work_that_remains(self):
        self.ways()
        runner = Runner(self.instance, self.skill)
        describe(self.session(runner, 'sa'), 'Small.diagD', objective='Prove Diag.')
        text = self.tool('frontier')
        lines = text.splitlines()
        self.assertEqual(lines[0], 'Root: Small.root · state: open; follows from Small.colA and Small.monoB · revision 2')
        expected = FRONTIER.splitlines()
        expected[8] += ' · listed on the board in 1 pipeline'
        self.assertEqual(lines[2:12], expected)
        count = 'Declarations in list --remaining: 7. ' + knowledge.REMAINS
        self.assertIn(count, lines)
        # The questions follow, as in frontier.md: what the list shows, then each open question with its
        # statement, its state and its source.
        self.assertEqual(lines[lines.index(count) + 2:lines.index(count) + 4], ['# Questions', ''])
        self.assertTrue(lines[lines.index(count) + 4].startswith('An open question is listed with its statement.'))
        self.assertEqual(lines[lines.index(count) + 5:lines.index(count) + 8],
                         ['', '## q0', ''])
        self.assertIn('State: open', lines)
        self.assertIn('Source: the root statement', lines)
        # What stands beside the lines is printed as in frontier.md: the concerns not yet cleared.
        self.assertNotIn('## Concerns', text)
        self.event('v1', 'review', comprehensive(concerns=[
            {'id': 'gap', 'proof_versions': {'Small.colA': 1}, 'reason': 'A boundary case needs checking.', 'evidence': 'The case n = 0.'}]))
        self.assertIn('\n## Concerns\n\n- v1/gap on `Small.colA`: A boundary case needs checking. (pending)\n', self.tool('frontier'))

    def test_view_joins_the_structure_lean_gave_with_what_the_record_says(self):
        self.ways()
        first = self.changes()[0]
        model = knowledge.replay(self.instance)
        text = self.tool('view', 'Small.colA')
        lines = text.splitlines()
        self.assertIn(f"revision      {model['sequence']} (research)", lines)
        self.assertEqual(lines[0], 'Small.colA · theorem · unit · open; follows from open statements; a simpler or more explanatory proof is sought — The '
                                   'first two odd numbers sum to four.')
        for line in ('Lean          Small.colA : oddSum 2 = 4',
                     'short name    Col',
                     'proof version 1',
                     # Where the statement stands, and what this declaration's proof does, with the statements named.
                     'statement     open; follows from Small.leafH; a simpler or more explanatory proof is sought',
                     'this proof    follows from Small.leafH; a simpler or more explanatory proof is sought',
                     'proof form    written in the record; the Lean proof is incomplete',
                     'rests on      Small.leafH (open)',
                     'objects       Small.oddSum',
                     'used by       Small.root (open; follows from open statements); Small.rootAlt (follows from open '
                     'statements; a simpler or more explanatory proof is sought)',
                     'axioms        sorryAx',
                     # Review's verdict is bound to the statement it saw, and carries its reason.
                     f"verdict       for statement {model['elements']['Small.colA']['statement_hash']}: review found the "
                     f"proof correct and did not accept it: a simpler or more explanatory proof is sought ({first})",
                     '              ' + HELD_REASON,
                     'record parts  statement, proof (read one with --part, all with --full; --part source prints the Lean text)'):
            self.assertIn(line, lines)
        source = next(line for line in lines if line.startswith('source'))
        self.assertRegex(source, r'^source        canon/lean/Small/Ways\.lean, lines \d+-\d+$')
        # The parts of the record are read separately; the head view does not carry them.
        self.assertNotIn('Split into the two terms', text)
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'proof'), 'Split into the two terms and add them.\n')
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'statement'), 'The sum $1 + 3$ equals $4$.\n')
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'explanation'),
                         'The record has no text under "Explanation".\n')
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'source'),
                         theorem('colA', ': oddSum 2 = 4', uses=['leafH']) + '\n')
        full = self.tool('view', 'Small.colA', '--full')
        self.assertIn('\n## Statement\n\nThe sum $1 + 3$ equals $4$.\n', full)
        self.assertIn('\n## Proof\n\nSplit into the two terms and add them.\n', full)
        self.assertNotIn('record parts', full)

    def test_view_shows_a_formal_proof_other_proofs_and_what_is_not_confirmed(self):
        self.ways()
        formal = self.tool('view', 'Small.unitG').splitlines()
        self.assertIn('statement     proved; formally verified in Lean', formal)
        self.assertIn('proof form    complete in Lean; formally verified using only the allowed axioms throughout', formal)
        self.assertIn('rests on      (none)', formal)
        self.assertFalse([line for line in formal if line.startswith('axioms')])
        open_statement = self.tool('view', 'Small.monoB').splitlines()
        self.assertEqual(open_statement[0], 'Small.monoB · theorem · unit · open — The first three odd numbers sum to nine.')
        self.assertIn('statement     open', open_statement)
        self.assertIn('this proof    no proof', open_statement)
        self.assertIn('proof form    none', open_statement)
        # Each proof of the statement with what that proof does.
        self.assertIn('proofs        Small.monoB (no proof); Small.monoBAlt (the proof has a gap or an error)', open_statement)
        self.assertIn('used by       Small.stepE (open; follows from open statements)', open_statement)
        other = self.tool('view', 'Small.monoBAlt').splitlines()
        self.assertEqual(other[0], 'Small.monoBAlt · theorem · unit · the proof has a gap or an error · another proof of '
                                   'Small.monoB — Mono from the first odd number.')
        # The view of another proof says where the statement it proves stands, under that statement's name.
        self.assertIn('statement     Small.monoB: open', other)
        self.assertIn('proofs        Small.monoB (no proof); Small.monoBAlt (the proof has a gap or an error)', other)
        self.assertIn('this proof    the proof has a gap or an error', other)
        self.assertIn('rests on      Small.leafH (open)', other)
        self.assertIn('              The addition is not carried out.', other)
        gap = self.tool('view', 'Small.diagD').splitlines()
        self.assertIn('rests on      Small.stepF (open)', gap)
        self.assertTrue([line for line in gap if line.startswith('verdict') and
                         line.endswith(f': review found a gap or an error in the proof ({self.changes()[0]})')])
        self.assertIn('              ' + GAP_REASON, gap)

    def test_the_verdict_of_a_proof_whose_confirmation_a_later_review_withdrew_names_that_review(self):
        self.ways()
        first = self.changes()[0]
        model = knowledge.replay(self.instance)
        names = ('Small.stepE', 'Small.colA')
        statement = {name: model['elements'][name]['statement_hash'] for name in names}

        def verdict(name):
            return next(line for line in self.tool('view', name).splitlines() if line.startswith('verdict'))

        # Before: one proof accepted, one held back, both under the change that published them.
        self.assertEqual(verdict('Small.stepE'), f"verdict       for statement {statement['Small.stepE']}: review found "
                                                 f"the proof correct and accepted it ({first})")
        self.assertEqual(verdict('Small.colA'), f"verdict       for statement {statement['Small.colA']}: review found the "
                                                f"proof correct and did not accept it: a simpler or more explanatory proof is sought ({first})")
        # A reason of the length a review writes: what is missing, and then where work on the proof begins.
        reason = ('The additions are asserted and not carried out: the record gives the value of each sum and adds no '
                  'two of its terms. Work on either proof begins with the first addition, which the record of the '
                  'first odd number already carries out.')
        self.event('v1', 'review', comprehensive([finding(reason, version=1, invalidates=list(names))]))
        for name in names:
            with self.subTest(name=name):
                # The acceptance given with the confirmation is not in force, so the line says nothing of it,
                # and it names the review that withdrew the confirmation and, after it, the change that
                # brought the proof.
                self.assertEqual(verdict(name), f'verdict       for statement {statement[name]}: review found a gap or '
                                                f'an error in the proof (v1; the proof came with {first})')
                self.assertIn('              ' + reason, self.tool('view', name).splitlines())
        # The frontier carries the reason whole on the line of the proof, however long it is: an attempt chooses
        # its work from that view, and what it needs can stand anywhere in the reason.
        self.assertIn('  - `Small.colA` — Col — open; the proof has a gap or an error: ' + reason,
                      self.tool('frontier').splitlines())
        # A later review that restores the confirmations brings back the reasons they were given with, so the
        # held proof shows again where it can be improved, in its view and on the frontier.
        self.event('v2', 'review', comprehensive([finding('The additions are carried out after all.', status='cleared',
                                                          version=1, validates=list(names))]))
        self.assertEqual(verdict('Small.stepE'), f"verdict       for statement {statement['Small.stepE']}: "
                                                 f"review found the proof correct and accepted it (v2; the proof came "
                                                 f"with {first})")
        self.assertEqual(verdict('Small.colA'), f"verdict       for statement {statement['Small.colA']}: "
                                                f"review found the proof correct and did not accept it: a simpler or more explanatory proof is sought (v2; "
                                                f"the proof came with {first})")
        self.assertIn('              Argument checked.', self.tool('view', 'Small.stepE').splitlines())
        self.assertIn('              ' + HELD_REASON, self.tool('view', 'Small.colA').splitlines())
        self.assertIn('  - `Small.colA` — Col — open; follows from `Small.leafH`; a simpler or more explanatory proof is sought: ' + HELD_REASON,
                      self.tool('frontier').splitlines())

    def test_the_reading_commands_take_the_instance_folder_and_the_others_refuse_it(self):
        # The operator reads the canon with the same commands, giving the instance folder for the session.
        self.ways()
        self.note('Each odd number completes the next square.')

        for argv in (('frontier',), ('view', 'Small.colA'), ('view', 'Small.monoB', '--full'),
                     ('view', 'Small.colA', '--part', 'source'), ('list',), ('list', '--remaining'),
                     ('list', '--used-by', 'Small.leafH', '--deep'), ('question', 'q0'), ('question', 'q0', '--history'),
                     ('log',), ('log', '--last', '1')):
            with self.subTest(argv=argv):
                code, text = self.command_line(argv[0], self.instance, *argv[1:])
                self.assertEqual(code, 0, text)
                self.assertEqual(text, self.tool(*argv))
        # The commands that build or copy work in a session folder only.
        before = sorted(p.relative_to(self.instance).as_posix() for p in self.instance.rglob('*'))
        target = self.root / 'checked-out'
        for argv in (('prepare',), ('verify',), ('checkout', str(target))):
            with self.subTest(argv=argv):
                code, text = self.command_line(argv[0], self.instance, *argv[1:])
                self.assertEqual((code, json.loads(text)), (1, {
                    'error': argv[0] + ' works in a session folder; the instance folder serves the reading '
                                       'commands and bibliography'}))
        self.assertFalse(target.exists())
        self.assertEqual(sorted(p.relative_to(self.instance).as_posix() for p in self.instance.rglob('*')), before)

    def test_bibliography_prints_an_entry_with_its_hash_and_replaces_it_under_that_hash(self):
        canon = Canon(self.instance)
        erdos = '@article{Erdos1935,\n  author = {Erd\u0151s, P. and Szekeres, G.},\n  year = {1935}\n}'
        other = '@misc{oeis, note = {A000290}}'
        canon.bibliography.write_text(erdos + '\n\n' + other + '\n', encoding='utf-8', newline='\n')
        sha = hashlib.sha256(erdos.encode('utf-8')).hexdigest()
        # Read by a session of any role and by the operator, who gives the instance folder: the key and the hash
        # on one line, an empty line, and the entry as the bibliography holds it.
        review = self.reader('sreview', role='review')
        for folder in (review, self.reader('sorganizer', role='organizer'), self.instance):
            with self.subTest(folder=folder.name):
                self.assertEqual(self.command_line('bibliography', folder, 'Erdos1935'),
                                 (0, f'Erdos1935 · sha256 {sha}\n\n{erdos}\n'))
        code, text = self.command_line('bibliography', review, 'Szekeres1935')
        self.assertEqual((code, json.loads(text)),
                         (1, {'error': 'The bibliography has no entry under the key Szekeres1935.'}))
        # A replacement needs the hash and the file together.
        corrected = self.root / 'corrected.bib'
        corrected.write_text(erdos.replace('year = {1935}', 'year = {1935},\n  doi = {10.1000/example}') + '\n',
                             encoding='utf-8', newline='\n')
        for arguments in (('--sha256', sha), ('--replacement', corrected)):
            code, text = self.command_line('bibliography', review, 'Erdos1935', *arguments)
            self.assertEqual(code, 1, text)
            self.assertIn('To replace an entry, give --sha256', json.loads(text)['error'])
        self.assertEqual(canon.bibliography.read_text(encoding='utf-8'), erdos + '\n\n' + other + '\n')
        # With a hash that is not the entry's, the command reports the failure with the entry's hash and exit
        # code 1, and the file is as it was.
        code, text = self.command_line('bibliography', review, 'Erdos1935', '--sha256', '0' * 64,
                                       '--replacement', corrected)
        self.assertEqual((code, json.loads(text)), (1, {
            'replaced': False, 'key': 'Erdos1935', 'failed': 'sha256', 'sha256': sha,
            'reason': f'The entry that the bibliography holds under Erdos1935 has the hash {sha}, and the hash '
                      f'given is {"0" * 64}.'}))
        self.assertEqual(canon.bibliography.read_text(encoding='utf-8'), erdos + '\n\n' + other + '\n')
        # With the hash it printed, the entry is replaced and the rest of the file stays. The hash is taken as
        # it is typed, whatever its case and the white space around it.
        code, text = self.command_line('bibliography', review, 'Erdos1935', '--sha256', f' {sha.upper()} ',
                                       '--replacement', corrected)
        replaced = corrected.read_text(encoding='utf-8').strip()
        new_sha = hashlib.sha256(replaced.encode('utf-8')).hexdigest()
        self.assertEqual((code, json.loads(text)), (0, {'replaced': True, 'key': 'Erdos1935', 'sha256': new_sha}))
        self.assertEqual(canon.bibliography.read_text(encoding='utf-8'), replaced + '\n\n' + other + '\n')
        self.assertEqual(self.command_line('bibliography', self.instance, 'Erdos1935'),
                         (0, f'Erdos1935 · sha256 {new_sha}\n\n{replaced}\n'))
        # The operator replaces an entry in the same way. The hash read before the first replacement no longer fits.
        code, text = self.command_line('bibliography', self.instance, 'Erdos1935', '--sha256', sha,
                                       '--replacement', corrected)
        self.assertEqual((code, json.loads(text)['failed'], json.loads(text)['sha256']), (1, 'sha256', new_sha))
        # Git is left to the runner: the file is in no commit yet, and the command staged nothing.
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'canon/bibliography.bib').split(),
                         ['??', 'canon/bibliography.bib'])

    def test_view_of_a_definition_carries_its_lean_text(self):
        self.ways()
        text = self.tool('view', 'Small.oddSum')
        lines = text.splitlines()
        self.assertEqual(lines[0], 'Small.oddSum · def · unit — The sum of the first n odd numbers, defined by recursion on n.')
        self.assertIn('```lean\n/-- The sum of the first `n` odd numbers. -/\ndef oddSum : Nat → Nat\n  | 0 => 0\n'
                      '  | n + 1 => oddSum n + (2 * n + 1)\n```\n', text)
        # A definition has no proof and none of the four states.
        self.assertFalse([line for line in lines if line.startswith(('proof ', 'rests on', 'settled', 'verdict'))])
        self.assertIn('stated with   11 declarations mention it in their types '
                      '(list --about Small.oddSum also includes uses in bodies)', lines)

    def test_view_counts_the_one_statement_that_mentions_an_element_in_the_singular(self):
        # In the instance as `init` created it one statement mentions the definition: the root.
        self.assertIn('stated with   1 declaration mentions it in its type '
                      '(list --about Small.oddSum also includes uses in bodies)',
                      self.tool('view', 'Small.oddSum').splitlines())

    def test_type_mentions_count_definitions_too(self):
        canon = Canon(self.instance)
        index = canon.load_index()
        index['entries']['Small.sample'] = {**index['entries']['Small.oddSum'], 'name': 'Small.sample',
                                            'statement_uses': ['Small.oddSum'], 'uses': []}
        write_json(canon.index, index)
        self.assertIn('stated with   2 declarations mention it in their types '
                      '(list --about Small.oddSum also includes uses in bodies)',
                      self.tool('view', 'Small.oddSum').splitlines())
        self.assertEqual(self.listed('--about', 'Small.oddSum'), ['root', 'sample'])

    def test_view_distinguishes_theorems_in_types_from_those_in_bodies(self):
        self.ways()
        canon = Canon(self.instance)
        index = canon.load_index()
        entries = index['entries']
        entries['Small.sample'] = {**entries['Small.oddSum'], 'name': 'Small.sample',
                                   'statement_uses': ['Small.unitG'], 'uses': ['Small.leafH']}
        entries['Small.root']['statement_uses'].append('Small.unitG')
        write_json(canon.index, index)
        definition = self.tool('view', 'Small.sample').splitlines()
        self.assertIn('type mentions Small.unitG', definition)
        self.assertIn('body uses     Small.leafH', definition)
        self.assertFalse(any(line.startswith('rests on') for line in definition))
        root = self.tool('view', 'Small.root').splitlines()
        self.assertIn('type mentions Small.unitG', root)
        self.assertIn('Small.unitG', next(line for line in root if line.startswith('rests on')))

    def test_lean_text_is_not_cut_from_a_file_that_is_ahead_of_the_index(self):
        # The runner puts the modules of a publication into the canon before its index (Runner.install_canon). A
        # command that comes between the two has the index from before the publication, and the place that index
        # gives for a declaration is a place in the earlier file. Here the file of the definition has gained a
        # line, as the file of a module does when a publication adds an import to it.
        self.ways()
        source = Canon(self.instance).lean / 'Small/Defs.lean'
        source.write_bytes(b'-- A line that the index was not taken from.\n' + source.read_bytes())
        for arguments in (('Small.oddSum', '--part', 'source'), ('Small.oddSum',)):
            with self.subTest(arguments=arguments):
                error = json.loads(self.tool('view', *arguments, code=1))['error']
                self.assertIn('Small.oddSum', error)
                self.assertIn('run the command again', error)
        # A publication that removes a module, as a rearrangement or a retirement does, takes its file out of the
        # canon before its index, and the index from before it still places the declaration in that file.
        source.unlink()
        error = json.loads(self.tool('view', 'Small.oddSum', code=1))['error']
        self.assertIn('Small.oddSum', error)
        self.assertIn('run the command again', error)

    def test_view_lists_the_library_theorems_a_declaration_uses(self):
        # The stand-in compiler reports no theorem of an imported library, so the index is given what Lean reports.
        self.ways()
        canon = Canon(self.instance)
        index = canon.load_index()
        names = [f'Nat.lemma_{number:02d}' for number in range(14)]
        index['entries']['Small.unitG']['library'] = names[:2]
        index['entries']['Small.colA']['library'] = names
        write_json(canon.index, index)
        self.assertIn('library       Nat.lemma_00, Nat.lemma_01', self.tool('view', 'Small.unitG').splitlines())
        # Every one of them: no other command lists them, so the line leaves none out.
        self.assertIn('library       ' + ', '.join(names), self.tool('view', 'Small.colA').splitlines())

    def test_view_names_the_first_forty_users_of_an_element_and_counts_the_rest(self):
        # The scenario has no element that many proofs name, so the index is given further declarations that name one.
        self.ways()
        canon = Canon(self.instance)
        index = canon.load_index()
        for number in range(45):
            index['entries'][f'Small.user{number:02d}'] = {**index['entries']['Small.unitG'], 'uses': ['Small.leafH']}
        write_json(canon.index, index)
        model = knowledge.replay(self.instance)
        users = model['elements']['Small.leafH']['used_by']
        self.assertGreater(len(users), 45)
        line = next(line for line in self.tool('view', 'Small.leafH').splitlines() if line.startswith('used by'))
        self.assertEqual(line, 'used by       ' + canon_tool.with_standing(model, users[:40])
                         + f' and {len(users) - 40} more (list --used-by Small.leafH)')
        # The command the line names returns every one of them.
        self.assertIn(f'{len(users)} elements.', self.tool('list', '--used-by', 'Small.leafH').splitlines())

    def test_view_shows_concerns_later_reviews_approaches_and_history(self):
        self.ways()
        first = self.changes()[0]
        self.event('v1', 'review', comprehensive(concerns=[
            {'id': 'gap', 'proof_versions': {'Small.colA': 1}, 'reason': 'A boundary case needs checking.', 'evidence': 'The case n = 0.'}]))
        self.event('v2', 'review', comprehensive([finding('The merged case fails at the boundary.', concerns=['v1/gap'],
                                                          version=1, invalidates=['Small.colA'])]))
        lines = self.tool('view', 'Small.colA').splitlines()
        self.assertEqual(lines[0], 'Small.colA · theorem · unit · open; the proof has a gap or an error — The first two '
                                   'odd numbers sum to four.')
        self.assertIn('concern       v1/gap (confirmed): A boundary case needs checking.', lines)
        self.assertIn('later review  v2 (confirmed): The merged case fails at the boundary.', lines)
        self.assertIn('              The merged case fails at the boundary.', lines)
        # The approaches tried stand with the statement they were aimed at, with review's assessment of the work.
        lines = self.tool('view', 'Small.monoB').splitlines()
        self.assertIn('approach      induction: Induction on the number of terms — stops: '
                      'The comparison needs the sum of two terms in a form not yet stated.', lines)
        self.assertIn('record parts  approaches (read one with --part, all with --full; --part source prints the Lean '
                      'text; --approach <key> prints one approach entry)', lines)
        approaches = self.tool('view', 'Small.monoB', '--part', 'approaches')
        self.assertTrue(approaches.startswith('### Approach induction\n\n---\ntitle: Induction on the number of terms\nsessions: s-early\n'))
        self.assertIn('## Idea\n\nCompare the sum of three terms with the sum of two.\n', approaches)
        self.assertIn(f'## Review\n\nChange {first} (revision 1): {ENTRY_REVIEW}\n', approaches)
        self.assertIn('### Approach induction', self.tool('view', 'Small.monoB', '--full'))
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'approaches'), 'No approaches recorded.\n')
        # The entries stand under the statement's own declaration, so the view of another proof of the statement
        # lists none of them: it says how many the statement carries and which view lists them.
        other = self.tool('view', 'Small.monoBAlt').splitlines()
        self.assertFalse([line for line in other if line.startswith('approach ')])
        self.assertIn('approaches    1 approach recorded under the statement’s own name. '
                      'Use view Small.monoB --part approaches to read it.', other)
        self.assertEqual(self.tool('view', 'Small.monoBAlt', '--part', 'approaches'),
                         'No approaches recorded under Small.monoBAlt; 1 approach recorded under the statement’s '
                         'own name. Use view Small.monoB --part approaches to read it.\n')
        # Another proof of a statement on which nothing was tried says nothing of approaches.
        self.assertFalse([line for line in self.tool('view', 'Small.rootAlt').splitlines() if line.startswith('approach')])
        self.assertEqual(self.tool('view', 'Small.rootAlt', '--part', 'approaches'), 'No approaches recorded.\n')
        alternatives = next(line for line in self.tool('view', 'Small.rootAlt').splitlines() if line.startswith('proofs '))
        self.assertIn('Small.root (', alternatives)
        self.assertIn('Small.rootAlt (', alternatives)
        # One entry is printed by its key: the file whole, as the part prints it, and nothing of another entry. A
        # search names an approach by its statement and its key, and this is the command that shows the entry.
        folder = Canon(self.instance).approaches / 'Small/monoB'
        (folder / 'pairing.md').write_text('---\ntitle: Pairing the terms\nsessions: s-late\n---\n## Idea\n\nPair the first '
                                           'term with the last.\n\n## Where it stops\n\nThe middle term has no partner.\n',
                                           encoding='utf-8', newline='\n')
        opened = []
        original = Path.read_text

        def counted(path, *args, **kwargs):
            if path.parent == folder:
                opened.append(path.name)
            return original(path, *args, **kwargs)

        with patch.object(Path, 'read_text', counted):
            one = self.tool('view', 'Small.monoB', '--approach', 'pairing')
        self.assertEqual(opened, ['pairing.md'])
        self.assertEqual(one, '### Approach pairing\n\n' + (folder / 'pairing.md').read_text(encoding='utf-8') + '\n')
        self.assertNotIn('induction', one)
        both = self.tool('view', 'Small.monoB', '--part', 'approaches')
        self.assertEqual(both, approaches[:-1] + '\n\n' + one)  # each output ends with the line end the command adds
        # Several keys print their entries in the order given, each once.
        self.assertEqual(self.tool('view', 'Small.monoB', '--approach', 'pairing', '--approach', 'induction',
                                   '--approach', 'pairing'), one[:-1] + '\n\n' + approaches)
        # Publication writes beneath each entry review's commentary on that entry. Where one review wrote the same
        # commentary on several entries that one command prints, it is printed under the first of them, and the
        # later ones say where it stands; an entry printed by itself has it.
        body = ('---\ntitle: Folding the sum\nsessions: s-late\n---\n## Idea\n\nFold the sum in the middle.\n\n'
                '## Where it stops\n\nThe fold leaves one term over.\n')
        review = (folder / 'induction.md').read_text(encoding='utf-8').split('## Review\n\n')[1]
        (folder / 'folding.md').write_text(body + '\n## Review\n\n' + review, encoding='utf-8', newline='\n')
        alone = self.tool('view', 'Small.monoB', '--approach', 'folding')
        self.assertEqual(alone, '### Approach folding\n\n' + body + '\n## Review\n\n' + review + '\n')
        said = "See the same review comments above under approach induction."
        self.assertEqual(self.tool('view', 'Small.monoB', '--approach', 'induction', '--approach', 'folding'),
                         approaches[:-1] + '\n\n### Approach folding\n\n' + body + '\n## Review\n\n' + said + '\n\n')
        whole = self.tool('view', 'Small.monoB', '--part', 'approaches')  # folding, induction, pairing
        self.assertEqual((whole.count(review), whole.count(said.replace('induction', 'folding'))), (1, 1))
        (folder / 'folding.md').unlink()
        # A key the statement does not have is refused with the keys it has, and the option stands alone.
        refused = json.loads(self.tool('view', 'Small.monoB', '--approach', 'pairing', '--approach', 'folding', code=1))
        self.assertEqual(refused['error'], 'no approach folding is recorded on Small.monoB: its approaches are '
                                           'induction, pairing')
        refused = json.loads(self.tool('view', 'Small.colA', '--approach', 'induction', code=1))
        self.assertEqual(refused['error'], 'no approach induction is recorded on Small.colA')
        for other in (('--part', 'approaches'), ('--full',)):
            refused = json.loads(self.tool('view', 'Small.monoB', '--approach', 'pairing', *other, code=1))
            self.assertIn('view takes --approach <key>, which prints approach entries alone', refused['error'])
        (folder / 'pairing.md').unlink()
        # A text that goes on beyond its line ends there in ` ...`, and the part prints the text whole.
        once = 'The comparison needs the sum of two terms in a form not yet stated.'
        stops = ' '.join([once] * 4)
        entry = Canon(self.instance).approaches / 'Small/monoB/induction.md'
        entry.write_text(entry.read_text(encoding='utf-8').replace(once, stops), encoding='utf-8', newline='\n')
        self.assertIn('approach      induction: Induction on the number of terms — stops: ' + stops[:200] + ' ...',
                      self.tool('view', 'Small.monoB').splitlines())
        self.assertIn('## Where it stops\n\n' + stops + '\n', self.tool('view', 'Small.monoB', '--part', 'approaches'))
        # Work that names the element, or another declaration of its statement, stands in its view with its
        # objective, which is printed whole however long it is.
        runner = Runner(self.instance, self.skill)
        part = ' '.join(['The addition of three and five, carried out term by term.'] * 4)
        describe(self.session(runner, 'sa'), 'Small.monoBAlt', objective=part)
        for name in ('Small.monoB', 'Small.monoBAlt'):
            self.assertIn('under way     sa (attempt, producing): ' + part, self.tool('view', name).splitlines())
        self.assertFalse([line for line in self.tool('view', 'Small.colA').splitlines() if line.startswith('under way')])
        # What a replacement left is shown only when asked for: the record and the proof that were replaced.
        history = self.tool('view', 'Small.root', '--part', 'history')
        self.assertIn(f'# Small.root: record replaced at revision 1 by {first}', history)
        self.assertIn(f'# Small.root: proof replaced at revision 1 by {first}', history)
        self.assertIn('This revision installed the replacement at `lean/Small/Root.lean`.', history)
        self.assertIn('This revision installed the replacement at `records/Small/root.md`.', history)
        self.assertNotIn('record replaced', self.tool('view', 'Small.root', '--full'))
        self.assertEqual(self.tool('view', 'Small.leafH', '--part', 'history'), 'No history.\n')

    def test_a_concern_stays_with_the_proof_it_was_raised_about_when_that_proof_is_replaced(self):
        # The new proof needs a fresh reading. Neither the doubt nor the earlier finding judges it.
        self.ways()
        gap, order = 'A boundary case needs checking.', 'The two terms are added in the wrong order.'
        self.event('v1', 'review', comprehensive(concerns=[
            {'id': 'gap', 'proof_versions': {'Small.colA': 1, 'Small.diagD': 1}, 'reason': gap, 'evidence': 'The case n = 0.'},
            {'id': 'order', 'proof_versions': {'Small.colA': 1}, 'reason': order, 'evidence': 'The second line of the proof.'}]))
        self.event('v2', 'review', comprehensive([finding('The merged case fails at the boundary.', concerns=['v1/gap'],
                                                          proof_versions={'Small.colA': 1, 'Small.diagD': 1},
                                                          invalidates=['Small.colA'])]))
        self.assertIn(f'\n## Concerns\n\nA confirmed concern means review found a defect. '
                      f'Check the current verdict on each proof.\n\n- v1/gap on `Small.colA`, `Small.diagD`: {gap} (confirmed)\n'
                      f'- v1/order on `Small.colA`: {order} (pending)\n', self.tool('frontier'))
        self.assertIn('concern       v1/gap (confirmed): ' + gap, self.tool('view', 'Small.colA').splitlines())
        self.replace_proof('Small.colA', theorem('colA', ': oddSum 2 = 4', uses=['leafH']), 'Add three to one.',
                           description='The first two odd numbers sum to four.')
        lines = self.tool('view', 'Small.colA').splitlines()
        # The new proof names Small.leafH, which has no proof: review accepted it, and the statement follows from an
        # open one.
        self.assertEqual(lines[0], 'Small.colA · theorem · unit · open; follows from open statements — The first two odd '
                                   'numbers sum to four.')
        self.assertIn('proof version 5', lines)
        self.assertIn('concern       v1/gap (pending, raised about an earlier proof): ' + gap, lines)
        self.assertTrue(any('confirmed refers to a defect' in line for line in lines))
        self.assertIn('concern       v1/order (pending, raised about an earlier proof): ' + order, lines)
        self.assertIn('concern       v1/gap (confirmed): ' + gap, self.tool('view', 'Small.diagD').splitlines())
        # The finding of v2 was about the proofs the two elements had when it was published. Its line stays in both
        # views, and in the view of `colA` it says that the proof it judged is an earlier one.
        fails = 'The merged case fails at the boundary.'
        self.assertIn(f'later review  v2 (confirmed, about an earlier proof): {fails}', lines)
        self.assertIn(f'later review  v2 (confirmed): {fails}', self.tool('view', 'Small.diagD').splitlines())
        text = self.tool('frontier')
        self.assertIn(f'- v1/gap on `Small.diagD`: {gap} (confirmed)', text)
        for cid in ('gap', 'order'):
            self.assertIn(f'- v1/{cid} on `Small.colA`', text)
        self.assertIn('raised about an earlier proof, check the current proof', text)
        # `commands.updates` gives a session the concerns of the same model: the elements each was raised about, and
        # under `earlier` those of them whose present proof came in after it.
        self.assertEqual({cid: (concern['targets'], concern['earlier'])
                          for cid, concern in knowledge.replay(self.instance)['concerns'].items()},
                         {'v1/gap': (['Small.colA', 'Small.diagD'], ['Small.colA']),
                          'v1/order': (['Small.colA'], ['Small.colA'])})
        runner = Runner(self.instance, self.skill)
        runner.populate()
        [job] = [j for j in runner.state['jobs'].values() if j['role'] == 'review' and j['task']['kind'] == 'comprehensive']
        self.assertEqual(job['task']['concerns'], ['v1/gap', 'v1/order'])
        # A late answer about both original arguments clears only the unchanged one.
        holds, twice = 'The boundary case holds.', 'The three is added twice.'
        self.event('v3', 'review', comprehensive([finding(holds, status='cleared', concerns=['v1/gap'],
                                                          proof_versions={'Small.colA': 1, 'Small.diagD': 1})]))
        self.assertEqual(knowledge.replay(self.instance)['concerns']['v1/gap']['by_target'],
                         {'Small.colA': 'pending', 'Small.diagD': 'cleared'})
        self.event('v4', 'review', comprehensive([finding(twice, version=5, invalidates=['Small.colA'])]))
        lines = self.tool('view', 'Small.colA').splitlines()
        self.assertIn(f'later review  v3 (cleared, about an earlier proof): {holds}', lines)
        self.assertIn(f'later review  v4 (confirmed): {twice}', lines)
        self.assertIn(f'later review  v3 (cleared): {holds}', self.tool('view', 'Small.diagD').splitlines())
        self.assertEqual([(found['source'], found['elements'], found['earlier'])
                          for found in knowledge.replay(self.instance)['findings']],
                         [('v2', ['Small.colA', 'Small.diagD'], ['Small.colA']),
                          ('v3', ['Small.colA', 'Small.diagD'], ['Small.colA']),
                          ('v4', ['Small.colA'], [])])
        text = self.tool('frontier')
        self.assertIn(f'- Later review (confirmed): {twice} — v4\n', text)
        self.assertNotIn(fails, text)

    def test_the_history_of_an_element_leaves_out_the_elements_whose_names_extend_the_name(self):
        # `Small.root.even` is an element of its own, and its history folder lies inside that of `Small.root`.
        # Its history gives what its replaced proof left, and the history of `Small.root` does not. The approach
        # entry tried on it stays with it after it is settled, and the approaches of `Small.root` do not hold it.
        self.ways()
        even = ': oddSum 2 = 4'
        tried = ('---\ntitle: Split by parity\n---\n## Idea\n\nAdd the two terms one after the other.\n\n'
                 '## Where it stops\n\nThe second addition is not carried out.\n')
        self.publish(self.candidate(modules={'Small/Even.lean': module_text(theorem('root.even', even))},
                                    records={'Small/root/even.md': record_text('The first two odd numbers sum to four.')},
                                    approaches={'Small/root/even/parity.md': tried}))
        self.publish(self.candidate(replace={'Small.root.even': theorem('root.even', even, proof='rfl')}))
        own = self.tool('view', 'Small.root.even', '--part', 'history')
        self.assertIn('# Small.root.even: proof replaced', own)
        self.assertNotIn('Split by parity', own)
        self.assertIn(tried, self.tool('view', 'Small.root.even', '--part', 'approaches'))
        self.assertNotIn('Split by parity', self.tool('view', 'Small.root', '--part', 'approaches'))
        history = self.tool('view', 'Small.root', '--part', 'history')
        self.assertIn('# Small.root: proof replaced', history)
        self.assertNotIn('Small.root.even', history)
        self.assertNotIn('Split by parity', history)

    def test_view_marks_a_contested_statement_a_refuted_one_and_a_proof_that_names_it(self):
        self.proved()
        folder = self.candidate(
            modules={'Small/Against.lean': module_text(theorem('notZero', ': ¬ (oddSum 0 = 0)'))},
            records={'Small/notZero.md': record_text('The empty sum is not zero.', weight='unit',
                                                     proof='A miscount of the empty sum.', refutes='Small.sumZero')})
        self.publish(folder)
        contested = 'contested     neither side can settle another statement until review resolves the conflict'
        for name in ('Small.sumZero', 'Small.notZero'):
            self.assertIn(contested, self.tool('view', name).splitlines())
        self.assertNotIn(contested, self.tool('view', 'Small.root').splitlines())
        text = self.tool('frontier')
        self.assertIn('  - `Small.sumZero` — The empty sum is zero. — contested: both it and its negation have been '
                      'proved; both sides excluded from settlement\n', text)
        self.assertIn('\nContested: accepted arguments support both sides. Until review resolves the conflict, '
                      'neither side can serve as a premise for settlement. Affected statements: `Small.sumZero`.\n', text)
        # Once the proof is withdrawn, the statement is refuted, and the proof above it names a refuted statement.
        self.event('v1', 'review', comprehensive([finding('The empty sum was miscounted.',
                                                          version=2, invalidates=['Small.sumZero'])]))
        refuted = self.tool('view', 'Small.sumZero').splitlines()
        self.assertEqual(refuted[0], 'Small.sumZero · theorem · unit · disproved — The empty sum is zero.')
        self.assertIn('statement     disproved by Small.notZero', refuted)
        self.assertIn('disproved by  Small.notZero (proved; not yet formally verified in Lean)', refuted)
        self.assertNotIn(contested, refuted)
        self.assertIn('this proof    the proof uses Small.sumZero, which has been disproved',
                      self.tool('view', 'Small.root').splitlines())
        text = self.tool('frontier')
        self.assertIn('- `Small.root` — odd numbers sum to a square — open; the proof uses `Small.sumZero`, which has been '
                      'disproved\n', text)
        self.assertIn('  - `Small.sumZero` — The empty sum is zero. — disproved by `Small.notZero`\n', text)
        self.assertIn('\nDeclarations in list --remaining: 1. ' + knowledge.REMAINS + '\n\n# Questions\n', text)

    def test_a_refuted_step_closes_its_argument_including_the_other_step(self):
        # midT blocks the whole root proof. Even the failure of midS belongs
        # only to that argument and remains available in the canon.
        chain = [theorem('leafR', ': oddSum 1 = 1'), theorem('midS', ': oddSum 2 = 4', uses=['leafR']),
                 theorem('leafQ', ': oddSum 3 = 9'), theorem('midT', ': oddSum 4 = 16', uses=['leafQ'])]
        against = [theorem('notR', ': ¬ (oddSum 1 = 1)'), theorem('notT', ': ¬ (oddSum 4 = 16)')]
        folder = self.candidate(
            modules={'Small/Chain.lean': module_text('\n\n'.join(chain)),
                     'Small/Against.lean': module_text('\n\n'.join(against))},
            replace={'Small.root': self.root_text(uses=['midS', 'midT'])}, imports={'Small.root': ['Small.Chain']},
            records={'Small/leafR.md': record_text('The first odd number is one.', weight='unit'),
                     'Small/midS.md': record_text('The first two odd numbers sum to four.', proof='Add three to one.'),
                     'Small/leafQ.md': record_text('The first three odd numbers sum to nine.', weight='unit'),
                     'Small/midT.md': record_text('The first four odd numbers sum to sixteen.', proof='Add seven to nine.'),
                     'Small/notR.md': record_text('The first odd number is not one.', weight='unit',
                                                  proof='A miscount of the first odd number.', refutes='Small.leafR'),
                     'Small/notT.md': record_text('The first four odd numbers do not sum to sixteen.', weight='unit',
                                                  proof='A miscount of the four terms.', refutes='Small.midT'),
                     'Small/root.md': self.root_record()})
        self.publish(folder)
        self.assertEqual(self.tool('frontier').splitlines()[2:5], [
            '- `Small.root` — odd numbers sum to a square — open; the proof uses `Small.midT`, which has been disproved',
            '  - `Small.midT` (step) — The first four odd numbers sum to sixteen. — disproved by `Small.notT`',
            ''])
        self.assertEqual(self.listed('--remaining'), ['root'])
        self.assertIn('Small.leafR', self.tool('view', 'Small.midS'))
        self.assertIn('Small.midS', self.tool('list', '--uses', 'Small.root'))

    def test_a_statement_that_several_passed_steps_name_takes_one_line(self):
        # The root names the accepted steps `midS` and `midT`, `midT` names `midS` and `leafR`, and `midS` names
        # `leafR`, which has no proof. The view passes through each step once, by whichever chain of steps it is
        # reached, and `leafR` takes one line beneath the root.
        chain = [theorem('leafR', ': oddSum 1 = 1'), theorem('midS', ': oddSum 2 = 4', uses=['leafR']),
                 theorem('midT', ': oddSum 4 = 16', uses=['midS', 'leafR'])]
        folder = self.candidate(
            modules={'Small/Chain.lean': module_text('\n\n'.join(chain))},
            replace={'Small.root': self.root_text(uses=['midS', 'midT'])}, imports={'Small.root': ['Small.Chain']},
            records={'Small/leafR.md': record_text('The first odd number is one.', weight='unit'),
                     'Small/midS.md': record_text('The first two odd numbers sum to four.', proof='Add three to one.'),
                     'Small/midT.md': record_text('The first four odd numbers sum to sixteen.',
                                                  proof='Add five and seven to four.'),
                     'Small/root.md': self.root_record()})
        self.publish(folder)
        # The root follows from the one statement shown beneath it, through the two steps passed through.
        self.assertEqual(self.tool('frontier').splitlines()[2:5], [
            '- `Small.root` — odd numbers sum to a square — open; follows from `Small.leafR`',
            '  - `Small.leafR` — The first odd number is one. — open',
            ''])

    def test_view_names_the_questions_whose_text_names_the_element(self):
        self.split()
        self.assertFalse([line for line in self.tool('view', 'Small.sumZero').splitlines() if line.startswith('questions')])
        self.questions('qops', [{'id': 'empty', 'statement': 'Why is `Small.sumZero` stated apart from the step?',
                                 'grounds': 'The induction starts there.'},
                                {'id': 'step', 'statement': 'What carries the induction?', 'grounds': 'It is not said.'}])
        self.publish(self.candidate(understanding={
            'step.md': 'The step `Small.sumSucc` carries the whole induction; `Small.sumZero` only starts it.\n'}),
                     role='explore', question='step')
        self.assertIn('questions     empty, step (their text names this element)', self.tool('view', 'Small.sumZero').splitlines())
        self.assertIn('questions     step (their text names this element)', self.tool('view', 'Small.sumSucc').splitlines())
        self.assertFalse([line for line in self.tool('view', 'Small.sumTwo').splitlines() if line.startswith('questions')])

    def test_an_unknown_name_is_an_error_with_exit_code_one(self):
        self.assertEqual(json.loads(self.tool('view', 'Small.absent', code=1)), {'error': 'no such element: Small.absent'})
        self.assertEqual(json.loads(self.tool('list', '--uses', 'Small.absent', code=1)), {'error': 'no such element: Small.absent'})
        self.assertEqual(json.loads(self.tool('question', 'absent', code=1)), {'error': 'no such question: absent'})

    def test_an_argument_in_the_place_of_the_session_folder_is_named_in_the_error(self):
        # The element given first and the session folder after it, as sessions have called the command.
        returned, text = self.command_line('view', 'Small.root', self.reader())
        error = json.loads(text)['error']
        self.assertEqual(returned, 1, error)
        self.assertEqual(error, 'Small.root is not a session folder. It has no input.json. Put the session folder '
                                'immediately after the command name, before any other arguments.')

    def listed(self, *arguments):
        """The names a list command returned, after checking the count it printed."""
        lines = self.tool('list', *arguments).splitlines()
        names = [line.split(' · ')[0] for line in lines[:-1]]
        self.assertEqual(lines[-1], f"{len(names)} element{'' if len(names) == 1 else 's'}.")
        return [name.removeprefix('Small.') for name in names]

    def test_list_returns_everything_its_rule_selects_with_the_count(self):
        self.ways()
        everything = ['colA', 'diagD', 'leafH', 'monoB', 'monoBAlt', 'oddSum', 'root', 'rootAlt', 'stepE', 'stepF', 'strayS', 'unitG']
        self.assertEqual(self.listed(), everything)
        # One head line per element: what the record says of it, with where it stands.
        lines = self.tool('list', '--module', 'Small.Way2').splitlines()
        self.assertEqual(lines, ['Small.monoBAlt · theorem · unit · the proof has a gap or an error · another proof of '
                                 'Small.monoB — Mono from the first odd number.',
                                 'Small.rootAlt · theorem · unit · follows from open statements; a simpler or more explanatory proof is sought · another '
                                 'proof of Small.root — The root by way 2, from Col and Diag.',
                                 '2 elements.'])
        # A proof that review accepted, of a statement that is not proved, says what it follows from: the root's own
        # proof names Small.colA, which rests on a statement without a proof. Small.unitG is proved.
        self.assertEqual(self.tool('list', '--module', 'Small.Root').splitlines(),
                         ['Small.root · theorem · unit · open; follows from open statements — The sum of the first n odd '
                          'numbers equals n times n.', '1 element.'])
        self.assertIn('Small.unitG · theorem · unit · proved; formally verified in Lean — The empty sum is zero.',
                      self.tool('list', '--module', 'Small.Ways').splitlines())
        # Containment: a module, or every module under a prefix.
        self.assertEqual(self.listed('--module', 'Small.Ways'),
                         ['colA', 'diagD', 'leafH', 'monoB', 'stepE', 'stepF', 'strayS', 'unitG'])
        self.assertEqual(self.listed('--module', 'Small'), everything)
        self.assertEqual(self.listed('--module', 'Small.Way'), [])
        # Use, one step or all the way, in both directions.
        self.assertEqual(self.listed('--uses', 'Small.root'), ['colA', 'stepE', 'unitG'])
        self.assertEqual(self.listed('--uses', 'Small.colA'), ['leafH'])  # one element: the count is in the singular
        self.assertEqual(self.listed('--uses', 'Small.root', '--deep'), ['colA', 'stepE', 'unitG', 'leafH', 'monoB'])
        self.assertEqual(self.listed('--used-by', 'Small.leafH'), ['colA', 'monoBAlt'])
        self.assertEqual(self.listed('--used-by', 'Small.leafH', '--deep'), ['colA', 'monoBAlt', 'root', 'rootAlt'])
        self.assertEqual(self.listed('--used-by', 'Small.strayS'), [])
        self.assertEqual(self.listed('--used-by', 'Small.monoBAlt'), [])
        self.assertEqual(self.listed('--used-by-statement', 'Small.monoBAlt', '--deep'),
                         self.listed('--used-by', 'Small.monoB', '--deep'))
        self.assertTrue(self.listed('--used-by-statement', 'Small.monoBAlt'))
        self.assertIn('12 elements = 1 definition + 9 statements + 2 alternative declarations',
                      self.tool('index', '--proofs'))
        # Object: every element whose statement mentions a definition, or whose proof uses a statement.
        self.assertEqual(self.listed('--about', 'Small.oddSum'), [name for name in everything if name != 'oddSum'])
        self.assertEqual(self.listed('--about', 'Small.colA'), ['root', 'rootAlt'])
        # Standing: the work that remains for the root.
        self.assertEqual(self.listed('--remaining'), ['colA', 'diagD', 'leafH', 'monoB', 'monoBAlt', 'rootAlt', 'stepF'])
        # The units of the proof, without the steps inside one.
        self.assertEqual(self.listed('--remaining', '--units'), ['colA', 'diagD', 'leafH', 'monoB', 'monoBAlt', 'rootAlt'])
        self.assertEqual(self.listed('--module', 'Small.Ways', '--units'), ['colA', 'diagD', 'leafH', 'monoB', 'strayS', 'unitG'])

    def test_question_prints_its_state_and_the_understanding_so_far_with_reviews_assessment(self):
        text = self.tool('question', 'q0')
        self.assertTrue(text.startswith('q0 · open\n\nThe root problem itself, taken as a whole.\n\n'
                                        'Grounds: An explorer can use this question'))
        self.assertIn('No current account is available for this question.', text)
        self.questions('qops', [{'id': 'scale', 'statement': 'Why do the methods stall at the same scale?',
                                 'grounds': 'Several approaches stop there.'},
                                {'id': 'block', 'statement': 'What does the common block say about the object?',
                                 'grounds': 'The same obstruction recurs.'},
                                {'id': 'wide', 'statement': 'What does each step show?', 'grounds': 'It is not said.'}])
        head = '\n\nWhat does the common block say about the object?\n\nGrounds: The same obstruction recurs.\n'
        text = self.tool('question', 'block')
        self.assertTrue(text.startswith('block · open' + head))
        self.assertIn('No current account is available for this question.', text)
        self.assertNotIn('## Understanding so far', text)
        folder = self.candidate(understanding={'wide.md': 'The sum grows by one odd number at a time.\n',
                                               'block.md': 'The block is the overlap of two squares.\n'},
                                resolutions=[{'id': 'answer', 'question': 'block'}])
        change, _ = self.publish(folder, role='explore', question='block')
        text = self.tool('question', 'wide')
        self.assertIn('## Understanding so far\n\nThe sum grows by one odd number at a time.\n', text)
        self.assertIn(f'## Review of this account\n\nChange {change} (revision 2): {ENTRY_REVIEW}\n', text)
        text = self.tool('question', 'block')
        self.assertTrue(text.startswith('block · resolved' + head))
        self.assertNotIn('No current account is available', text)
        # The statement, the understanding and review's assessment of the work that wrote it stand in that order.
        places = [text.index(part) for part in (head, '## Understanding so far', 'The block is the overlap of two squares.',
                                                '## Review of this account',
                                                f'Change {change} (revision 2): {ENTRY_REVIEW}')]
        self.assertEqual(places, sorted(places))
        # The command prints the view as the function that makes it returns it.
        self.assertEqual(text, canon_tool.question_view(self.instance, knowledge.replay(self.instance), 'block') + '\n')
        self.assertIn('No current account is available', self.tool('question', 'scale'))
        # A merged question answers under either name with the text of the one that remains.
        self.organize(batch=[change], merge_questions=[{'from': 'scale', 'into': 'block', 'reason': 'Both ask about the block.'}])
        merged = self.tool('question', 'scale')
        self.assertTrue(merged.startswith('block · resolved\n\nWhat does the common block say about the object?\n'))
        self.assertIn('The block is the overlap of two squares.', merged)
        # A replaced understanding is kept in the history and printed only when asked for.
        self.assertNotIn('--history', self.tool('question', 'wide'))
        self.assertIn('## Earlier texts\n\nNone.\n', self.tool('question', 'wide', '--history'))
        later, _ = self.publish(self.candidate(understanding={'wide.md': 'Each step completes a square.\n'}),
                                role='explore', question='wide')
        current = self.tool('question', 'wide')
        self.assertIn('## Understanding so far\n\nEach step completes a square.\n', current)
        self.assertNotIn('The sum grows by one odd number at a time.', current)
        self.assertIn('Use --history to read 1 earlier text for this question.', current)
        earlier = self.tool('question', 'wide', '--history')
        self.assertIn(f'# Question wide: understanding replaced at revision 4 by {later}', earlier)
        self.assertIn('+The sum grows by one odd number at a time.', earlier)

    def test_log_prints_the_recent_changes_with_reviews_assessment_of_each(self):
        self.assertEqual(self.tool('log'), 'No change has been published yet.\n')
        self.ways()
        first, second = self.changes()
        text = self.tool('log')
        self.assertEqual(text.splitlines(), ['Changes not yet grouped under an organizer’s published decision', '',
                                             f'{first} · revision 1 · attempt · A contribution',
                                             f'{second} · revision 2 · attempt · A contribution'])
        self.assertEqual(self.tool('log', '--full').splitlines()[2:], [
            f'{first} · revision 1 · attempt · A contribution',
            '  A precise contribution with its limitations.',
            '  Review: Closed what it took on.',
            '  Added: Small.colA, Small.diagD, Small.leafH, Small.monoB, Small.stepE, Small.stepF, Small.strayS, Small.unitG; '
            'proofs replaced: Small.root',
            '',
            f'{second} · revision 2 · attempt · A contribution',
            '  A precise contribution with its limitations.',
            '  Review: Closed what it took on.',
            '  Added: Small.monoBAlt, Small.rootAlt; proofs replaced: (none)'])
        last = self.tool('log', '--last', '1')
        self.assertIn(second, last)
        self.assertNotIn(first, last)
        # The list says first that it does not begin with the first change, and which number prints every change.
        self.assertEqual(last.splitlines()[:2], ['1 earlier change not printed; --last 2 prints every change.', ''])
        # A number below 1 names no recent changes; read as a slice it would print every change.
        self.assertEqual(json.loads(self.tool('log', '--last', '0', code=1)),
                         {'error': '--last takes the number of recent changes to print, 1 or more'})


class MathematicalWordsTests(unittest.TestCase):
    """Where a statement stands and what a proof does, in the words of mathematics that the views share
    (knowledge.status_parts), made from the standings and the settlement, which stay as they are. The canons are
    made by hand, as the map's tests make them, with the verdict each row names."""

    SOUGHT = 'a simpler or more explanatory proof is sought'

    def model(self, rows):
        from test_depmap import write_canon
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return knowledge.replay(write_canon(temp.name, rows))

    def test_blocked_alternatives_leave_one_conclusion_and_preserve_independent_uses(self):
        from test_depmap import statement
        model = self.model([
            statement('Lib.root', 'unit', uses=['Lib.shared']),
            statement('Lib.bad1', proves='Lib.root', uses=['Lib.a', 'Lib.b', 'Lib.only']),
            statement('Lib.bad2', proves='Lib.root', uses=['Lib.a', 'Lib.shared']),
            statement('Lib.ok', proves='Lib.root', uses=['Lib.live']),
            statement('Lib.a', proof=None), statement('Lib.b', proof=None),
            statement('Lib.noA', refutes='Lib.a'), statement('Lib.noB', refutes='Lib.b'),
            statement('Lib.only', 'unit', proof=None), statement('Lib.shared', 'unit', proof=None),
            statement('Lib.live', 'unit', proof=None)])
        self.assertEqual(model['remaining'], ['Lib.live', 'Lib.root', 'Lib.shared'])
        self.assertEqual(model['blocked_proofs'], {'Lib.root': ['Lib.bad1', 'Lib.bad2']})
        self.assertEqual([r['name'] for r in model['frontier']],
                         ['Lib.root', 'Lib.shared', 'Lib.ok', 'Lib.live',
                          'Lib.bad1', 'Lib.a', 'Lib.b', 'Lib.bad2', 'Lib.a'])
        text = '\n'.join(knowledge.frontier_lines(model))
        self.assertIn('blocked proof: `Lib.bad1`', text)
        self.assertIn('disproved by `Lib.noA`', text)
        self.assertIn('disproved by `Lib.noB`', text)
        self.assertIn('Lib.only', knowledge.rests_on(model, 'Lib.root'))
        listing = canon_tool.listing(model, model['remaining'], remaining=True)
        self.assertEqual(listing.count('Lib.root · theorem'), 1)
        self.assertIn('2 of 4 proposed proofs blocked', listing)
        self.assertIn('Lib.bad1 relies on Lib.a, Lib.b (refuted)', listing)
        self.assertIn('Lib.bad2 relies on Lib.a (refuted)', listing)
        self.assertNotIn('needs another proof', listing)

    def test_blocked_own_proof_does_not_hide_a_later_use_or_a_review_reason(self):
        from test_depmap import statement
        model = self.model([
            statement('Lib.root', 'unit', uses=['Lib.a', 'Lib.shared']),
            statement('Lib.a', proof=None), statement('Lib.noA', refutes='Lib.a'),
            statement('Lib.shared', 'unit', proof=None),
            statement('Lib.other', proves='Lib.root', uses=['Lib.shared']),
            statement('Lib.held', proves='Lib.root', uses=['Lib.a'], standing='held'),
            statement('Lib.gap', proves='Lib.root', uses=['Lib.a'], standing='not_confirmed')])
        self.assertEqual(model['remaining'], ['Lib.gap', 'Lib.held', 'Lib.root', 'Lib.shared'])
        self.assertEqual([(r['name'], r['depth']) for r in model['frontier'][:4]],
                         [('Lib.root', 0), ('Lib.a', 1), ('Lib.other', 1), ('Lib.shared', 2)])
        text = '\n'.join(knowledge.frontier_lines(model))
        self.assertIn(self.SOUGHT + ': Read by review.', text)
        self.assertIn(knowledge.GAP + ': Read by review.', text)
        listing = canon_tool.listing(model, model['remaining'], remaining=True)
        gap, held, root, *_ = listing.splitlines()
        self.assertIn('the proof has a gap or an error', gap)
        self.assertIn(self.SOUGHT, held)
        self.assertIn('3 of 4 proposed proofs blocked', root)

    def test_a_closed_statement_does_not_inherit_a_warning_from_its_own_proof(self):
        from test_depmap import statement
        for standing in ('held', 'not_confirmed'):
            with self.subTest(standing=standing):
                rows = [statement('Lib.a', proof=None), statement('Lib.noA', refutes='Lib.a')]
                refuted = self.model(rows + [
                    statement('Lib.root', 'unit', uses=['Lib.p']),
                    statement('Lib.p', 'unit', uses=['Lib.a'], standing=standing),
                    statement('Lib.noP', refutes='Lib.p')])
                self.assertEqual(knowledge.frontier_lines(refuted)[1],
                                 '  - `Lib.p` — What Lib.p is. — disproved by `Lib.noP`')
                proved = self.model(rows + [
                    statement('Lib.root', 'unit', uses=['Lib.a'], standing=standing),
                    statement('Lib.alt', proves='Lib.root')])
                self.assertEqual(knowledge.frontier_lines(proved), [
                    '- `Lib.root` — What Lib.root is. — proved; not yet formally verified in Lean'
                    ' · settled by a different proof (view Lib.root)'])

    def test_blocked_own_proof_keeps_its_verdict_when_another_proof_is_held(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', uses=['Lib.a'], standing='not_confirmed'),
                            statement('Lib.a', proof=None), statement('Lib.noA', refutes='Lib.a'),
                            statement('Lib.alt', proves='Lib.root', standing='held')])
        root = canon_tool.listing(model, model['remaining'], remaining=True).splitlines()[1]
        self.assertIn('proved by another proof', root)
        self.assertIn('the proof has a gap or an error', root)
        self.assertIn('1 of 2 proposed proofs blocked', root)
        self.assertIn('the proof has a gap or an error: Read by review.', knowledge.frontier_lines(model)[0])

    def test_an_incomplete_check_on_a_blocked_proof_is_distinct_from_a_hold_on_the_negation(self):
        from test_depmap import statement, write_canon
        with tempfile.TemporaryDirectory() as tmp:
            instance = write_canon(tmp, [
                statement('Lib.root', 'unit', uses=['Lib.a']),
                statement('Lib.a', proof=None), statement('Lib.noA', refutes='Lib.a'),
                statement('Lib.noRoot', refutes='Lib.root', standing='held')])
            path = instance / 'knowledge/changes/c1/assessment.json'
            review = read_json(path)
            review['elements'][0].update(correct='undetermined', accepted=False, reason='Check unfinished.')
            write_json(path, review)
            model = knowledge.replay(instance)
        row = knowledge.frontier_lines(model)[0]
        self.assertIn('proof of its negation is sought', row)
        self.assertIn('its own proof: the proof uses `Lib.a`', row)
        self.assertIn('the proof is not yet confirmed: Check unfinished.', row)
        listing = canon_tool.listing(model, model['remaining'], remaining=True)
        self.assertIn('its own proof: the proof is not yet confirmed', listing)
        self.assertNotIn('gap or an error', listing)

    def test_last_blocked_route_reopens_attempts_even_if_the_name_was_listed(self):
        from availability import availability_view, opening_since
        from test_depmap import statement
        rows = [statement('Lib.root', 'unit', proof=None),
                statement('Lib.alt', proves='Lib.root', uses=['Lib.a', 'Lib.b']),
                statement('Lib.a', proof=None), statement('Lib.b', proof=None)]
        before = self.model(rows + [statement('Lib.noA', refutes='Lib.a', standing='held')])
        after = self.model(rows + [statement('Lib.noA', refutes='Lib.a')])
        self.assertEqual(before['remaining'], ['Lib.a', 'Lib.b', 'Lib.root'])
        self.assertEqual(after['remaining'], ['Lib.root'])
        self.assertEqual(after['root_state'], 'unresolved')
        listing = canon_tool.listing(after, after['remaining'], remaining=True)
        self.assertIn('all proposed proofs blocked', listing)
        self.assertIn('Lib.alt relies on Lib.a (refuted)', listing)
        old, new = (availability_view(model, [], 0) for model in (before, after))
        self.assertEqual(opening_since(old, new), 'all_proofs_blocked')
        self.assertIsNone(opening_since(new, new))
        self.assertEqual(opening_since(new, old), 'new_or_reopened_element')

    def test_blocked_refutation_does_not_add_positive_work(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', proof=None),
                            statement('Lib.noRoot', refutes='Lib.root', uses=['Lib.a', 'Lib.b']),
                            statement('Lib.a', proof=None), statement('Lib.b', proof=None),
                            statement('Lib.noA', refutes='Lib.a')])
        self.assertEqual([r['name'] for r in model['refutation_frontier']], ['Lib.noRoot', 'Lib.a'])
        self.assertEqual(model['remaining'], ['Lib.root'])
        self.assertFalse(model['blocked_proofs'])

    def test_stored_evidence_counts_for_settlement_but_type_mentions_do_not(self):
        from test_depmap import statement, definition
        for standing in ('held', 'accepted'):
            model = self.model([
                statement('Lib.root', 'unit', uses=['Lib.wrapper'], proof='formal'),
                definition('Lib.wrapper', uses=['Lib.bundle'], mentions=['Lib.other']),
                definition('Lib.bundle', uses=['Lib.premise']),
                statement('Lib.premise', 'unit', proof='formal', standing=standing),
                statement('Lib.other', proof=None)])
            self.assertEqual(model['elements']['Lib.root']['premises'], ['Lib.premise'])
            # The type-only mention does not block settlement, but Lean still sees its sorryAx.
            self.assertEqual(model['root_state'], 'informal_proved' if standing == 'accepted' else 'unresolved')
            self.assertFalse(model['elements']['Lib.root']['formal'])
            self.assertEqual(model['remaining'], [] if standing == 'accepted' else ['Lib.premise'])

    def test_formalize_the_premise_before_its_indirect_user(self):
        from test_depmap import statement, definition
        model = self.model([statement('Lib.root', 'unit', uses=['Lib.bundle'], proof='formal'),
                            definition('Lib.bundle', uses=['Lib.premise']),
                            statement('Lib.premise', proof='informal')])
        self.assertEqual(model['formalizable'], ['Lib.premise'])

    def test_disputed_negation_cannot_refute_a_third_statement(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', proof=None),
                            statement('Lib.no', refutes='Lib.root'),
                            statement('Lib.deny', refutes='Lib.no')])
        self.assertIn('Lib.no', model['conflict_proofs'])
        self.assertEqual(model['root_state'], 'unresolved')
        self.assertEqual(knowledge.refuting_proofs(model, 'Lib.root'), [])
        self.assertEqual(model['remaining'], ['Lib.root'])

    def test_unsolved_negative_route_is_visible_but_does_not_schedule_attempts(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', proof=None),
                            statement('Lib.no', uses=['Lib.bound'], refutes='Lib.root'),
                            statement('Lib.bound', proof=None)])
        text = '\n'.join(knowledge.frontier_lines(model))
        self.assertIn('Proposed refutations', text)
        self.assertIn('Lib.bound', text)
        self.assertEqual(model['remaining'], ['Lib.root'])

    def test_a_correct_proof_that_review_holds_back_proves_its_statement_and_stays_work_that_remains(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', uses=['Lib.a']),
                            statement('Lib.a', 'unit', uses=['Lib.b'], standing='held'), statement('Lib.b', 'unit')])
        elements = model['elements']
        # The internal judgments are those they were: the root is not settled, and the held proof is the work.
        self.assertEqual((model['root_state'], model['remaining'], elements['Lib.root']['settled']),
                         ('unresolved', ['Lib.a'], False))
        # The statement whose proof review found correct is proved; review seeks a better proof of it, and of the
        # root only for part of its argument, which is no work on the root's own proof.
        self.assertEqual(knowledge.line_standing(elements['Lib.a']), 'proved; ' + self.SOUGHT)
        part = 'proved; ' + self.SOUGHT + ' for part of the argument'
        self.assertEqual(knowledge.line_standing(elements['Lib.root']), part)
        self.assertEqual(knowledge.root_words(model), part)
        self.assertEqual(knowledge.frontier_lines(model), [
            f'- `Lib.root` — What Lib.root is. — {part}',
            f'  - `Lib.a` — What Lib.a is. — proved; {self.SOUGHT}: Read by review.'])

    def test_a_proof_names_what_it_follows_from_and_another_proof_is_described_apart_from_its_statement(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', proof=None),
                            statement('Lib.rootAgain', 'unit', uses=['Lib.c'], proves='Lib.root', module='Lib.Later'),
                            statement('Lib.rootThird', 'unit', uses=['Lib.d'], proves='Lib.root', module='Lib.Later',
                                      standing='held'),
                            statement('Lib.c', 'unit', proof=None), statement('Lib.d', 'unit', standing='not_confirmed')])
        elements = model['elements']
        # The statement has no proof of its own and no proof that review found correct and complete: it is open.
        self.assertEqual(knowledge.line_standing(elements['Lib.root']), 'open')
        # Each other proof says what that proof does: what it follows from, and review's request beside it.
        self.assertEqual(knowledge.line_standing(elements['Lib.rootAgain']), 'follows from open statements')
        self.assertEqual(knowledge.line_standing(elements['Lib.rootThird']), 'follows from open statements; ' + self.SOUGHT)
        self.assertEqual(knowledge.line_standing(elements['Lib.d']), 'open; the proof has a gap or an error')
        lines = knowledge.frontier_lines(model)
        self.assertIn('  - other proof: `Lib.rootAgain` — What Lib.rootAgain is. — follows from `Lib.c`', lines)
        self.assertIn(f'  - other proof: `Lib.rootThird` — What Lib.rootThird is. — follows from `Lib.d`; {self.SOUGHT}: '
                      'Read by review.', lines)
        self.assertIn('    - `Lib.d` — What Lib.d is. — open; the proof has a gap or an error: Read by review.', lines)
        # Once one other proof is correct all the way down, the statement is proved by it.
        model = self.model([statement('Lib.root', 'unit', proof=None),
                            statement('Lib.rootAgain', 'unit', uses=['Lib.c'], proves='Lib.root', module='Lib.Later',
                                      standing='held'),
                            statement('Lib.c', 'unit')])
        elements = model['elements']
        self.assertEqual(knowledge.line_standing(elements['Lib.root']),
                         'proved by another proof; ' + self.SOUGHT + ' for part of the argument')
        self.assertEqual(knowledge.line_standing(elements['Lib.rootAgain']), 'proved; ' + self.SOUGHT)

    def test_formally_verified_is_said_of_a_proved_statement_only_and_only_where_lean_checked_everything(self):
        from test_depmap import statement
        model = self.model([statement('Lib.root', 'unit', uses=['Lib.x', 'Lib.y'], proof='formal'),
                            statement('Lib.x', 'unit', proof='formal'), statement('Lib.y', 'unit'),
                            statement('Lib.z', 'unit', proof='formal', standing='not_confirmed')])
        elements = model['elements']
        self.assertEqual(knowledge.line_standing(elements['Lib.x']), 'proved; formally verified in Lean')
        # Complete in Lean, and resting on a proof that ends in sorry.
        self.assertEqual(knowledge.line_standing(elements['Lib.root']), 'proved; not yet formally verified in Lean')
        self.assertEqual(model['root_state'], 'informal_proved')
        self.assertEqual(knowledge.root_words(model), 'proved; not yet formally verified in Lean')
        # A proof that Lean has checked and that review did not confirm proves nothing in these words.
        self.assertEqual(knowledge.line_standing(elements['Lib.z']), 'open; the proof has a gap or an error')

    def test_disproved_and_contested_follow_what_review_found_correct(self):
        from test_depmap import statement
        # A refutation that review found correct and held back disproves the statement all the same.
        model = self.model([statement('Lib.root', 'unit', proof=None),
                            statement('Lib.notRoot', 'unit', refutes='Lib.root', standing='held')])
        elements = model['elements']
        self.assertEqual((model['root_state'], elements['Lib.root']['refuted_by']), ('unresolved', []))
        self.assertEqual(knowledge.line_standing(elements['Lib.root']),
                         'disproved; a simpler or more explanatory proof of its negation is sought')
        # A settled refutation names what disproves the statement where the line names names.
        model = self.model([statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit', proof=None),
                            statement('Lib.notA', 'unit', refutes='Lib.a')])
        elements = model['elements']
        self.assertEqual(knowledge.line_standing(elements['Lib.a']), 'disproved')
        self.assertEqual(knowledge.status_parts(elements['Lib.a'], mark='`'), ['disproved by `Lib.notA`'])
        self.assertEqual(knowledge.line_standing(elements['Lib.root']), 'open; the proof uses a disproved statement')
        # Proofs of a statement and of its negation that review found correct: one of them is wrong.
        model = self.model([statement('Lib.root', 'unit'), statement('Lib.notRoot', 'unit', refutes='Lib.root',
                                                                       standing='held')])
        self.assertEqual(model['contested'], [])
        self.assertIn('only the statement is settled', knowledge.root_words(model))

    def test_opposing_correct_proofs_show_which_side_is_settled(self):
        from test_depmap import statement, write_canon
        for proof, refutation, state, wording in (
                ('accepted', 'held', 'informal_proved', 'only the statement is settled'),
                ('held', 'accepted', 'informal_refuted', 'only the negation is settled'),
                ('held', 'held', 'unresolved', 'neither side is settled'),
                ('accepted', 'accepted', 'contested', 'both sides excluded from settlement')):
            with self.subTest(proof=proof, refutation=refutation):
                temp = tempfile.TemporaryDirectory()
                self.addCleanup(temp.cleanup)
                instance = write_canon(temp.name, [statement('Lib.root', standing=proof),
                                                   statement('Lib.notRoot', refutes='Lib.root', standing=refutation)])
                (instance / 'runner').mkdir()
                write_json(instance / 'runner/state.json', {'schema': 4, 'pipelines': {}})
                model = knowledge.replay(instance)
                self.assertEqual(model['root_state'], state)
                self.assertEqual('Lib.root' in model['contested'], state == 'contested')
                full = canon_tool.view(instance, model, 'Lib.root', full=True)
                short = knowledge.line_standing(model['elements']['Lib.root'])
                self.assertIn('contested', short)
                self.assertNotIn(wording, short)
                for text in (knowledge.root_words(model), knowledge.frontier_lines(model)[0], full):
                    self.assertIn('contested', text)
                    self.assertIn(wording, text)


class DependencyMapTests(ScenarioCase):
    """The map of an instance whose canon was published through candidates, builds and review's verdicts."""

    def run_map(self, *options):
        out = self.root / ('map-' + '-'.join(option.strip('-') for option in options))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(depmap.main([str(self.instance), '--out', str(out), *options]), 0)
        for name in ('dependency_map.svg', 'dependency_map.html'):
            self.assertTrue((out / name).is_file())
        return read_json(out / 'dependency_map.json')

    def test_a_publication_between_derivation_and_record_reads_prevents_a_mixed_map(self):
        self.ways()
        derive = depmap.derive

        def intervening(model, everything):
            data = derive(model, everything)
            self.note('Each odd number completes the next square.')
            return data

        out = self.root / 'interrupted-map'
        with patch.object(depmap, 'derive', side_effect=intervening), contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertEqual(depmap.main([str(self.instance), '--out', str(out)]), 2)
        self.assertIn('Run depmap again', error.getvalue())
        self.assertFalse(out.exists())
        self.assertEqual(self.run_map()['sequence'], knowledge.replay(self.instance)['sequence'])

    def test_two_ways_of_proving_the_root(self):
        self.ways()
        data = self.run_map()
        units = {unit['id']: unit for unit in data['units']}
        # The steps stepE and stepF are folded, and strayS is a unit nothing uses.
        self.assertEqual(sorted(units), ['Small.colA', 'Small.diagD', 'Small.leafH', 'Small.monoB', 'Small.monoBAlt',
                                         'Small.oddSum', 'Small.root', 'Small.rootAlt', 'Small.unitG'])
        edges = {(edge['source'], edge['target']): edge for edge in data['edges']}
        proof_edges = {pair: (edge['kind'], edge['via']) for pair, edge in edges.items() if edge['kind'] != 'mention'}
        self.assertEqual(proof_edges, {
            ('Small.colA', 'Small.root'): ('direct', []),
            ('Small.monoB', 'Small.root'): ('contracted', ['Small.stepE']),
            ('Small.unitG', 'Small.root'): ('direct', []),
            ('Small.rootAlt', 'Small.root'): ('alternative', []),
            ('Small.colA', 'Small.rootAlt'): ('direct', []),
            ('Small.diagD', 'Small.rootAlt'): ('direct', []),
            ('Small.leafH', 'Small.colA'): ('direct', []),
            ('Small.monoBAlt', 'Small.monoB'): ('alternative', []),
            ('Small.leafH', 'Small.monoBAlt'): ('direct', [])})
        # The definition is joined to every statement that mentions it, and to no proof card.
        self.assertEqual(sorted(target for (source, target), edge in edges.items() if edge['kind'] == 'mention'),
                         ['Small.colA', 'Small.diagD', 'Small.leafH', 'Small.monoB', 'Small.root', 'Small.unitG'])
        self.assertEqual(edges[('Small.oddSum', 'Small.diagD')]['proof'], {'direct': False, 'via': ['Small.stepF']})
        self.assertEqual(sorted(data['folded']), ['Small.stepE', 'Small.stepF'])
        shown = {name.split('.')[1]: (unit['label'], unit.get('standing'), unit.get('settled'), unit.get('formal'))
                 for name, unit in units.items()}
        self.assertEqual(shown, {
            'oddSum': ('sum of odd numbers', None, None, None),
            'root': ('odd numbers sum to a square', 'accepted', False, False),
            'rootAlt': ('rootAlt', 'held', False, False),
            'colA': ('Col', 'held', False, False),
            'diagD': ('Diag', 'not_confirmed', False, False),
            'leafH': ('leafH', 'no_proof', False, False),
            'monoB': ('Mono', 'no_proof', False, False),
            'monoBAlt': ('monoBAlt', 'not_confirmed', False, False),
            'unitG': ('unitG', 'accepted', True, True)})
        self.assertEqual(units['Small.rootAlt']['proves'], 'Small.root')
        self.assertEqual(units['Small.colA']['statement'], 'The sum $1 + 3$ equals $4$.')
        self.assertEqual([group['id'] for group in data['groups']], ['Small'])
        self.assertEqual((data['root'], data['root_state'], data['scope']), ('Small.root', 'unresolved', 'root'))

        everything = self.run_map('--all')
        self.assertEqual(sorted(set(unit['id'] for unit in everything['units']) - set(units)), ['Small.strayS'])
        self.assertEqual(everything['scope'], 'all')


if __name__ == '__main__':
    unittest.main()
