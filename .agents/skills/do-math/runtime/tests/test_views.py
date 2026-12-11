"""The derived views of the research, the text views a session reads the canon through, and the dependency map of a
published instance."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_tool
import depmap
import knowledge
from canon import Canon
from coordination import board, lease, lease_table, wait
from runner import Runner, main
from runtime_support import InstanceLock, file_stamp, read_json, write_json
from support import (GAP_REASON, HELD_REASON, SUM_ZERO, ScenarioCase, comprehensive, finding, module_text, record_text,
                     take, theorem)

FRONTIER = '''\
- `Small.root` — odd numbers sum to a square — accepted
  - `Small.colA` — Col — correct, held back: The two cases can be merged into one.
    - `Small.leafH` — The first odd number is one. — no proof
  - `Small.monoB` — Mono — no proof · 1 approach tried
    - other proof: `Small.monoBAlt` — Mono from the first odd number. — proof not confirmed: The addition is not carried out.
      - `Small.leafH` — The first odd number is one. — shown above
  - other proof: `Small.rootAlt` — The root by way 2, from Col and Diag. — correct, held back: Way 2 repeats the case split of way 1.
    - `Small.colA` — Col — shown above
    - `Small.diagD` — Diag — proof not confirmed: The induction step is not justified.
      - `Small.stepF` (step) — The first five odd numbers sum to twenty-five. — no proof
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

    def test_a_board_change_writes_the_board_and_the_frontier_only_where_it_shows_the_holders(self):
        self.ways()
        model = knowledge.replay(self.instance)
        knowledge.render(self.instance, model, [])
        row = {'pipeline': 'p1', 'session': 's1', 'role': 'attempt', 'stage': 'producing', 'elements': [],
               'sections': [], 'question': None}
        before = self.stamps()
        knowledge.render(self.instance, model, [row])
        self.assertEqual(self.rewritten(before), ['board.md'])
        self.assertIn('a row does not say whether its session is running at this moment', self.view('board.md'))
        self.assertIn('- p1 · producer: s1 · attempt · producing · elements: (choosing)', self.view('board.md'))
        # The frontier counts the pipelines that hold each element, so it follows a change of what is held. A row
        # of the board is one pipeline and counts once, here with a section of its producer and one of its peer.
        section = {'id': 's1-1', 'element': 'Small.colA', 'session': 's1', 'whole': False,
                   'statement': 'The first of the two cases.', 'new': None}
        further = {**section, 'id': 's2-1', 'session': 's2', 'statement': 'The second of the two cases.'}
        held = {**row, 'stage': 'peer', 'elements': ['Small.colA'], 'sections': [section, further]}
        before = self.stamps()
        knowledge.render(self.instance, model, [held])
        self.assertEqual(self.rewritten(before), ['frontier.md', 'board.md'])
        self.assertIn('  - `Small.colA` — Col — correct, held back: The two cases can be merged into one. · held by 1 pipeline\n',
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
        self.assertIn(f"Revision: {model['sequence']} · Root: `Small.root` · State: unresolved\n", self.view('frontier.md'))
        self.assertIn(f"Revision: {model['sequence']}\n", self.view('index.md'))
        self.assertIn(f"Research revision: {model['sequence']}\n", self.view('board.md'))
        self.assertNotIn('Small.sumZero', self.view('frontier.md'))
        self.assertIn('- `Small.sumZero` · unit · accepted — The empty sum is zero.', self.view('index.md'))

    def test_the_frontier_view_shows_every_way_with_standings_reasons_approaches_and_holders(self):
        self.ways()
        view = self.view('frontier.md')
        self.assertTrue(view.startswith('# Frontier\n\nRevision: 2 · Root: `Small.root` · State: unresolved\n'))
        # The head says which lines are work that remains, in the words that the standings have on the lines.
        self.assertIn('A statement that is settled is not opened. The work that remains is every line whose standing '
                      'is "no proof", "proof not confirmed" or "correct, held back", and every line whose proof names '
                      'a statement that has since been refuted. A refuted statement is not among them.\n\n', view)
        self.assertEqual(view.split('\n\n')[3] + '\n', FRONTIER)
        # Nothing the frontier passes over is listed: the settled unit, the accepted step, the unused statement.
        for name in ('unitG', 'stepE', 'strayS'):
            self.assertNotIn(name, view)
        # Who holds what stands beside the element, wherever it is shown.
        runner = Runner(self.instance, self.skill)
        a, b, c = (self.session(runner, sid) for sid in ('sa', 'sb', 'sc'))
        first = take(a, 'Small.colA', 'The first of the two cases.')['section']
        self.assertTrue(take(b, 'Small.colA', 'The second of the two cases.', {first['id']: 'The other case.'})['registered'])
        self.assertTrue(take(c, 'Small.monoB')['registered'])
        knowledge.render(self.instance, runner.model, board(self.instance))
        lines = self.view('frontier.md').splitlines()
        self.assertIn('  - `Small.colA` — Col — correct, held back: The two cases can be merged into one. · held by 2 pipelines', lines)
        self.assertIn('    - `Small.colA` — Col — shown above · held by 2 pipelines', lines)
        self.assertIn('  - `Small.monoB` — Mono — no proof · 1 approach tried · held by 1 pipeline', lines)
        self.assertIn('    - `Small.leafH` — The first odd number is one. — no proof', lines)

    def test_the_frontier_view_names_concerns_with_the_review_that_examines_them(self):
        self.ways()
        self.event('v1', 'review', comprehensive(concerns=[
            {'id': 'gap', 'targets': ['Small.colA', 'Small.unitG'], 'reason': 'A boundary case needs checking.',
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
        self.assertIn('\n# Questions\n\nAn open question is listed with its statement. The canon command '
                      '`question <question>` prints the grounds on which a question was asked and its understanding '
                      'so far. A resolved question takes one line here, and `questions --resolved` prints the resolved '
                      'questions with their statements.\n\n## q0\n\nThe root problem itself, taken as a whole.\n\n'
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
        self.assertIn('This view is derived; nothing here is written by hand.', view)
        self.assertEqual([line for line in view.splitlines() if line.startswith(('## ', '- '))], [
            '## Small.Defs',
            '- `Small.oddSum` · unit · def — The sum of the first n odd numbers, defined by recursion on n.',
            '## Small.Root',
            # A proof that review accepted and that is not settled says so here, as on its line in `list`: the root's
            # own proof names Small.colA, whose proof is held back, and the proof of Small.stepE names Small.monoB,
            # which has no proof. The line of a settled proof, as that of Small.unitG, reads `accepted`.
            '- `Small.root` · unit · accepted, not settled — The sum of the first n odd numbers equals n times n.',
            '## Small.Way2',
            '- `Small.monoBAlt` · unit · proof not confirmed — Mono from the first odd number.',
            '- `Small.rootAlt` · unit · correct, held back — The root by way 2, from Col and Diag.',
            '## Small.Ways',
            '- `Small.colA` · unit · correct, held back — The first two odd numbers sum to four.',
            '- `Small.diagD` · unit · proof not confirmed — The first six odd numbers sum to thirty-six.',
            '- `Small.leafH` · unit · no proof — The first odd number is one.',
            '- `Small.monoB` · unit · no proof — The first three odd numbers sum to nine.',
            '- `Small.stepE` · step · accepted, not settled — The first four odd numbers sum to sixteen.',
            '- `Small.stepF` · step · no proof — The first five odd numbers sum to twenty-five.',
            # Text of a record is shown as text: a sign that Markdown would read as markup is escaped.
            '- `Small.strayS` · unit · no proof — Seven odd numbers sum to forty-nine, which is &lt; 50.',
            '- `Small.unitG` · unit · accepted — The empty sum is zero.'])

    def test_the_board_shows_the_work_under_way_its_sections_and_the_leases(self):
        self.split()
        runner = Runner(self.instance, self.skill)
        a, b, c, d = (self.session(runner, sid) for sid in ('sa', 'sb', 'sc', 'sd'))
        whole = take(a, 'Small.sumZero')['section']
        # A part as long as sessions write them: the board and the view each show it whole.
        passage = ('The passage from n to n + 1 for even n: for every even natural number n, the sum of the first '
                   'n + 1 odd numbers is the sum of the first n odd numbers with the odd number 2n + 1 added to it.')
        part = take(b, 'Small.sumSucc', passage)['section']
        bridge = {'lean': 'theorem sumDouble (n : Nat) : oddSum (n + 2) = oddSum n + 4 * n + 4',
                  'statement': 'Two more odd numbers add 4n + 4.'}
        new = take(c, 'Small.sumSucc', new=bridge, reasons={part['id']: 'A different statement.'})['section']
        self.assertTrue(lease(c, 'Small.sumSucc')['leased'])
        self.assertFalse(wait(d, 'Small.sumSucc', timeout=0)['leased'])
        knowledge.render(self.instance, runner.model, board(self.instance), lease_table(self.instance))
        view = self.view('board.md')
        self.assertTrue(view.startswith(f"# Research work and occupied sections\n\nResearch revision: {runner.model['sequence']}\n"))
        self.assertIn('Sections and questions remain occupied through peer and review.', view)
        pipelines = {sid: runner.state['jobs'][runner.state['sessions'][sid]['job']]['pipeline'] for sid in ('sa', 'sb', 'sc', 'sd')}
        self.assertIn(f"- {pipelines['sa']} · producer: sa · attempt · producing · elements: Small.sumZero\n"
                      f"  Section {whole['id']} on Small.sumZero (session sa): the whole element\n", view)
        self.assertIn(f"- {pipelines['sb']} · producer: sb · attempt · producing · elements: Small.sumSucc\n"
                      f"  Section {part['id']} on Small.sumSucc (session sb): {passage}\n", view)
        self.assertIn(f"  Section {new['id']} on Small.sumSucc (session sc): a new statement aimed at this element: "
                      'theorem sumDouble (n : Nat) : oddSum (n + 2) = oddSum n + 4 * n + 4\n', view)
        self.assertIn(f"- {pipelines['sd']} · producer: sd · attempt · producing · elements: (choosing)\n", view)
        self.assertIn('\n## Element leases\n\n- Small.sumSucc · lease: sc · waiting: sd\n', view)
        # The view of an element says of each section held on it which of the three kinds it is.
        zero = canon_tool.view(self.instance, runner.model, 'Small.sumZero').splitlines()
        self.assertIn('held by       sa (attempt, producing): the whole element', zero)
        succ = canon_tool.view(self.instance, runner.model, 'Small.sumSucc').splitlines()
        self.assertIn('held by       sb (attempt, producing): ' + passage, succ)
        self.assertIn('held by       sc (attempt, producing): a new statement aimed at it: '
                      'theorem sumDouble (n : Nat) : oddSum (n + 2) = oddSum n + 4 * n + 4', succ)

    def test_board_can_show_a_producer_waiting_for_its_first_model(self):
        runner = Runner(self.instance, self.skill)
        runner.producer('attempt')
        rows = board(self.instance, runner.state)
        self.assertEqual(rows[0]['stage'], 'queued')
        self.assertIsNone(rows[0]['session'])
        self.assertEqual(runner.available_elements(), ['Small.root'])
        runner.producer('explore')
        knowledge.render(self.instance, knowledge.replay(self.instance), board(self.instance, runner.state))
        visible = self.view('board.md')
        self.assertIn('producer: (not launched)', visible)
        # The attempt is still choosing an element; the exploration is still choosing a question.
        self.assertIn('· attempt · queued · elements: (choosing)', visible)
        self.assertIn('· explore · queued · question: (choosing)', visible)

    def test_board_view_lists_the_sections_an_exploration_peer_registers(self):
        # Any peer may register a further section through the element's lease. The board rows already count
        # it as occupancy; board.md must show it under the exploration as well.
        runner = Runner(self.instance, self.skill)
        self.session(runner, 'sexplore', role='explore')
        peer = self.peer_session(runner, 'sexplore', 'speer')
        self.assertTrue(take(peer, 'Small.root')['registered'])
        self.assertEqual(runner.available_elements(), [])
        knowledge.render(self.instance, knowledge.replay(self.instance), board(self.instance, runner.state))
        visible = self.view('board.md')
        self.assertIn('· explore · peer · question: (none)', visible)
        self.assertIn('  Section speer-1 on Small.root (session speer): the whole element', visible)

    def test_render_command_rebuilds_the_views_only_while_the_runner_is_off(self):
        self.direct()
        views = [self.instance / 'knowledge' / name for name in ('frontier.md', 'index.md', 'board.md', 'state.json')]
        for path in views:
            path.unlink()
        with InstanceLock(self.instance / 'runner/lock'), patch('builtins.print'):
            self.assertEqual(main(['render', str(self.instance)]), 1)
        self.assertFalse(any(path.exists() for path in views))
        with patch('builtins.print'):
            self.assertEqual(main(['render', str(self.instance)]), 0)
        self.assertIn('State: informal_proved', self.view('frontier.md'))
        # A settled root is the whole frontier, and its line says that no formal proof settles it yet.
        self.assertIn('- `Small.root` — odd numbers sum to a square — settled; no formal proof yet',
                      self.view('frontier.md').splitlines())
        self.assertIn('- `Small.root` · unit · accepted — The sum of the first n odd numbers equals n times n.', self.view('index.md'))
        self.assertIn('Research work and occupied sections', self.view('board.md'))
        self.assertEqual(read_json(views[3]), knowledge.replay(self.instance))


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
        self.assertTrue(take(self.session(runner, 'sa'), 'Small.diagD')['registered'])
        text = self.tool('frontier')
        lines = text.splitlines()
        self.assertEqual(lines[0], 'Root: Small.root · state: unresolved · revision 2')
        expected = FRONTIER.splitlines()
        expected[8] += ' · held by 1 pipeline'
        self.assertEqual(lines[2:12], expected)
        count = ('Elements of this view that are work that remains: 7. Each has one of the standings "no proof", '
                 '"proof not confirmed", "correct, held back", or a proof that names a statement refuted since.')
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
            {'id': 'gap', 'targets': ['Small.colA'], 'reason': 'A boundary case needs checking.', 'evidence': 'The case n = 0.'}]))
        self.assertIn('\n## Concerns\n\n- v1/gap on `Small.colA`: A boundary case needs checking. (pending)\n', self.tool('frontier'))

    def test_view_joins_the_structure_lean_gave_with_what_the_record_says(self):
        self.ways()
        first = self.changes()[0]
        model = knowledge.replay(self.instance)
        text = self.tool('view', 'Small.colA')
        lines = text.splitlines()
        self.assertEqual(lines[0], 'Small.colA · theorem · unit · correct, held back — The first two odd numbers sum to four.')
        for line in ('Lean          Small.colA : oddSum 2 = 4',
                     'short name    Col',
                     'proof         written in the record; its Lean proof ends in sorry',
                     'rests on      Small.leafH (no proof, unsettled, not formal)',
                     'settled       no',
                     'objects       Small.oddSum',
                     'used by       Small.root (accepted), Small.rootAlt (correct, held back)',
                     'axioms        sorryAx',
                     # Review's verdict is bound to the statement it saw, and carries its reason.
                     f"verdict       for statement {model['elements']['Small.colA']['statement_hash']}: confirmed, not accepted ({first})",
                     '              ' + HELD_REASON,
                     'record parts  statement, proof (read one with --part, all with --full; --part source prints the Lean text)'):
            self.assertIn(line, lines)
        source = next(line for line in lines if line.startswith('source'))
        self.assertRegex(source, r'^source        canon/lean/Small/Ways\.lean, lines \d+-\d+$')
        # The parts of the record are read separately; the head view does not carry them.
        self.assertNotIn('Split into the two terms', text)
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'proof'), 'Split into the two terms and add them.\n')
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'statement'), 'The sum $1 + 3$ equals $4$.\n')
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'explanation'), 'The record has no "Explanation" part.\n')
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'source'),
                         theorem('colA', ': oddSum 2 = 4', uses=['leafH']) + '\n')
        full = self.tool('view', 'Small.colA', '--full')
        self.assertIn('\n## Statement\n\nThe sum $1 + 3$ equals $4$.\n', full)
        self.assertIn('\n## Proof\n\nSplit into the two terms and add them.\n', full)
        self.assertNotIn('record parts', full)

    def test_view_shows_a_formal_proof_other_proofs_and_what_is_not_confirmed(self):
        self.ways()
        formal = self.tool('view', 'Small.unitG').splitlines()
        self.assertIn('proof         complete in Lean', formal)
        self.assertIn('settled       yes · proved in Lean from the allowed axioms', formal)
        self.assertIn('rests on      (none)', formal)
        self.assertFalse([line for line in formal if line.startswith('axioms')])
        open_statement = self.tool('view', 'Small.monoB').splitlines()
        self.assertEqual(open_statement[0], 'Small.monoB · theorem · unit · no proof — The first three odd numbers sum to nine.')
        self.assertIn('proof         none', open_statement)
        self.assertIn('proofs        Small.monoB (no proof), Small.monoBAlt (proof not confirmed)', open_statement)
        self.assertIn('used by       Small.stepE (accepted)', open_statement)
        other = self.tool('view', 'Small.monoBAlt').splitlines()
        self.assertEqual(other[0], 'Small.monoBAlt · theorem · unit · proof not confirmed · another proof of Small.monoB '
                                   '— Mono from the first odd number.')
        self.assertIn('rests on      Small.leafH (no proof, unsettled, not formal)', other)
        self.assertIn('              The addition is not carried out.', other)
        gap = self.tool('view', 'Small.diagD').splitlines()
        self.assertIn('rests on      Small.stepF (no proof, unsettled, not formal)', gap)
        self.assertTrue([line for line in gap if line.startswith('verdict') and line.endswith(f': not_confirmed ({self.changes()[0]})')])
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
        self.assertEqual(verdict('Small.stepE'),
                         f"verdict       for statement {statement['Small.stepE']}: confirmed, accepted ({first})")
        self.assertEqual(verdict('Small.colA'),
                         f"verdict       for statement {statement['Small.colA']}: confirmed, not accepted ({first})")
        # A reason of the length a review writes: what is missing, and then where work on the proof begins.
        reason = ('The additions are asserted and not carried out: the record gives the value of each sum and adds no '
                  'two of its terms. Work on either proof begins with the first addition, which the record of the '
                  'first odd number already carries out.')
        self.event('v1', 'review', comprehensive([finding(reason, invalidates=list(names))]))
        for name in names:
            with self.subTest(name=name):
                # The acceptance given with the confirmation is not in force, so the line says nothing of it,
                # and it names the review that withdrew the confirmation and, after it, the change that
                # brought the proof.
                self.assertEqual(verdict(name), f'verdict       for statement {statement[name]}: not_confirmed '
                                                f'(v1; the proof came with {first})')
                self.assertIn('              ' + reason, self.tool('view', name).splitlines())
        # The frontier carries the reason whole on the line of the proof, however long it is: an attempt chooses
        # its work from that view, and what it needs can stand anywhere in the reason.
        self.assertIn('  - `Small.colA` — Col — proof not confirmed: ' + reason, self.tool('frontier').splitlines())
        # A later review that restores the confirmations brings back the reasons they were given with, so the
        # held proof shows again where it can be improved, in its view and on the frontier.
        self.event('v2', 'review', comprehensive([finding('The additions are carried out after all.', status='cleared',
                                                          validates=list(names))]))
        self.assertEqual(verdict('Small.stepE'), f"verdict       for statement {statement['Small.stepE']}: "
                                                 f"confirmed, accepted (v2; the proof came with {first})")
        self.assertEqual(verdict('Small.colA'), f"verdict       for statement {statement['Small.colA']}: "
                                                f"confirmed, not accepted (v2; the proof came with {first})")
        self.assertIn('              Argument checked.', self.tool('view', 'Small.stepE').splitlines())
        self.assertIn('              ' + HELD_REASON, self.tool('view', 'Small.colA').splitlines())
        self.assertIn('  - `Small.colA` — Col — correct, held back: ' + HELD_REASON, self.tool('frontier').splitlines())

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
                    'error': argv[0] + ' works in a session folder; the instance folder serves the reading commands only'}))
        self.assertFalse(target.exists())
        self.assertEqual(sorted(p.relative_to(self.instance).as_posix() for p in self.instance.rglob('*')), before)

    def test_view_of_a_definition_carries_its_lean_text(self):
        self.ways()
        text = self.tool('view', 'Small.oddSum')
        lines = text.splitlines()
        self.assertEqual(lines[0], 'Small.oddSum · def · unit — The sum of the first n odd numbers, defined by recursion on n.')
        self.assertIn('```lean\n/-- The sum of the first `n` odd numbers. -/\ndef oddSum : Nat → Nat\n  | 0 => 0\n'
                      '  | n + 1 => oddSum n + (2 * n + 1)\n```\n', text)
        # A definition has no proof and none of the four states.
        self.assertFalse([line for line in lines if line.startswith(('proof ', 'rests on', 'settled', 'verdict'))])
        self.assertIn('stated with   11 statements mention it (list --about Small.oddSum)', lines)

    def test_view_counts_the_one_statement_that_mentions_an_element_in_the_singular(self):
        # In the instance as `init` created it one statement mentions the definition: the root.
        self.assertIn('stated with   1 statement mentions it (list --about Small.oddSum)',
                      self.tool('view', 'Small.oddSum').splitlines())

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
            {'id': 'gap', 'targets': ['Small.colA'], 'reason': 'A boundary case needs checking.', 'evidence': 'The case n = 0.'}]))
        self.event('v2', 'review', comprehensive([finding('The merged case fails at the boundary.', concerns=['v1/gap'],
                                                          invalidates=['Small.colA'])]))
        lines = self.tool('view', 'Small.colA').splitlines()
        self.assertEqual(lines[0], 'Small.colA · theorem · unit · proof not confirmed — The first two odd numbers sum to four.')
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
        self.assertIn(f'## Review\n\nChange {first} (revision 1): Closed what it took on.\n', approaches)
        self.assertIn('### Approach induction', self.tool('view', 'Small.monoB', '--full'))
        self.assertEqual(self.tool('view', 'Small.colA', '--part', 'approaches'), 'No approaches recorded.\n')
        # The entries stand under the statement's own declaration, so the view of another proof of the statement
        # lists none of them: it says how many the statement carries and which view lists them.
        other = self.tool('view', 'Small.monoBAlt').splitlines()
        self.assertFalse([line for line in other if line.startswith('approach ')])
        self.assertIn('approaches    1 approach tried on Small.monoB, the statement this declaration is another proof '
                      'of: view Small.monoB', other)
        self.assertEqual(self.tool('view', 'Small.monoBAlt', '--part', 'approaches'),
                         'No approaches recorded under Small.monoBAlt; 1 approach tried on Small.monoB, the statement '
                         'this declaration is another proof of: view Small.monoB\n')
        # Another proof of a statement on which nothing was tried says nothing of approaches.
        self.assertFalse([line for line in self.tool('view', 'Small.rootAlt').splitlines() if line.startswith('approach')])
        self.assertEqual(self.tool('view', 'Small.rootAlt', '--part', 'approaches'), 'No approaches recorded.\n')
        # One entry is printed by its key: the file whole, as the part prints it, and nothing of another entry. A
        # search names an approach by its statement and its key, and this is the command that shows the entry.
        folder = Canon(self.instance).approaches / 'Small/monoB'
        (folder / 'pairing.md').write_text('---\ntitle: Pairing the terms\nsessions: s-late\n---\n## Idea\n\nPair the first '
                                           'term with the last.\n\n## Where it stops\n\nThe middle term has no partner.\n',
                                           encoding='utf-8', newline='\n')
        one = self.tool('view', 'Small.monoB', '--approach', 'pairing')
        self.assertEqual(one, '### Approach pairing\n\n' + (folder / 'pairing.md').read_text(encoding='utf-8') + '\n')
        self.assertNotIn('induction', one)
        both = self.tool('view', 'Small.monoB', '--part', 'approaches')
        self.assertEqual(both, approaches[:-1] + '\n\n' + one)  # each output ends with the line end the command adds
        # Several keys print their entries in the order given, each once.
        self.assertEqual(self.tool('view', 'Small.monoB', '--approach', 'pairing', '--approach', 'induction',
                                   '--approach', 'pairing'), one[:-1] + '\n\n' + approaches)
        # Publication writes review's assessment of a change under every entry the change carried. Where several
        # entries that one command prints end in the same assessment, it is printed under the first of them, and
        # the later ones say where it stands; an entry printed by itself has it.
        body = ('---\ntitle: Folding the sum\nsessions: s-late\n---\n## Idea\n\nFold the sum in the middle.\n\n'
                '## Where it stops\n\nThe fold leaves one term over.\n')
        review = (folder / 'induction.md').read_text(encoding='utf-8').split('## Review\n\n')[1]
        (folder / 'folding.md').write_text(body + '\n## Review\n\n' + review, encoding='utf-8', newline='\n')
        alone = self.tool('view', 'Small.monoB', '--approach', 'folding')
        self.assertEqual(alone, '### Approach folding\n\n' + body + '\n## Review\n\n' + review + '\n')
        said = "Review's assessment is the one printed above under approach induction."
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
        # An entry that was set aside when its statement was settled is in the history of the statement, and
        # the refusal says so for the key that is found there.
        aside = Canon(self.instance).history / 'Small/colA/000001-approaches'
        aside.mkdir(parents=True)
        (aside / 'induction.md').write_text(body, encoding='utf-8', newline='\n')
        refused = json.loads(self.tool('view', 'Small.colA', '--approach', 'induction', '--approach', 'folding', code=1))
        self.assertEqual(refused['error'], 'no approach induction, folding is recorded on Small.colA. The history of the '
                                           'statement holds induction, set aside when the statement was settled: '
                                           'view Small.colA --part history')
        (aside / 'induction.md').unlink()
        aside.rmdir()
        (folder / 'pairing.md').unlink()
        # A text that goes on beyond its line ends there in ` ...`, and the part prints the text whole.
        once = 'The comparison needs the sum of two terms in a form not yet stated.'
        stops = ' '.join([once] * 4)
        entry = Canon(self.instance).approaches / 'Small/monoB/induction.md'
        entry.write_text(entry.read_text(encoding='utf-8').replace(once, stops), encoding='utf-8', newline='\n')
        self.assertIn('approach      induction: Induction on the number of terms — stops: ' + stops[:200] + ' ...',
                      self.tool('view', 'Small.monoB').splitlines())
        self.assertIn('## Where it stops\n\n' + stops + '\n', self.tool('view', 'Small.monoB', '--part', 'approaches'))
        # Who holds the element, or the statement it proves, stands in its view with the part held.
        runner = Runner(self.instance, self.skill)
        # The part is printed whole, however long its statement is.
        part = ' '.join(['The addition of three and five, carried out term by term.'] * 4)
        self.assertTrue(take(self.session(runner, 'sa'), 'Small.monoBAlt', part)['registered'])
        for name in ('Small.monoB', 'Small.monoBAlt'):
            self.assertIn('held by       sa (attempt, producing): ' + part, self.tool('view', name).splitlines())
        self.assertFalse([line for line in self.tool('view', 'Small.colA').splitlines() if line.startswith('held by')])
        # What a replacement left is shown only when asked for: the record and the proof that were replaced.
        history = self.tool('view', 'Small.root', '--part', 'history')
        self.assertIn(f'# Small.root: record replaced at revision 1 by {first}', history)
        self.assertIn(f'# Small.root: proof replaced at revision 1 by {first}', history)
        self.assertIn('The current text is at `lean/Small/Root.lean`.', history)
        self.assertIn('The current text is at `records/Small/root.md`.', history)
        self.assertNotIn('record replaced', self.tool('view', 'Small.root', '--full'))
        self.assertEqual(self.tool('view', 'Small.leafH', '--part', 'history'), 'No history.\n')

    def test_a_concern_stays_with_the_proof_it_was_raised_about_when_that_proof_is_replaced(self):
        # One concern is raised about the proofs of `colA` and `diagD` and another about that of `colA` alone, and a
        # comprehensive review confirms the first and withdraws the confirmation of `colA`. A later change gives
        # `colA` another proof, which its review confirms and accepts. Neither concern was raised about that proof:
        # the first stands on the frontier against `diagD` alone, the second has left the frontier and no
        # comprehensive review is assigned to it, and the view of `colA` marks both.
        self.ways()
        gap, order = 'A boundary case needs checking.', 'The two terms are added in the wrong order.'
        self.event('v1', 'review', comprehensive(concerns=[
            {'id': 'gap', 'targets': ['Small.colA', 'Small.diagD'], 'reason': gap, 'evidence': 'The case n = 0.'},
            {'id': 'order', 'targets': ['Small.colA'], 'reason': order, 'evidence': 'The second line of the proof.'}]))
        self.event('v2', 'review', comprehensive([finding('The merged case fails at the boundary.', concerns=['v1/gap'],
                                                          invalidates=['Small.colA'])]))
        self.assertIn(f'\n## Concerns\n\n- v1/gap on `Small.colA`, `Small.diagD`: {gap} (confirmed)\n'
                      f'- v1/order on `Small.colA`: {order} (pending)\n', self.tool('frontier'))
        self.assertIn('concern       v1/gap (confirmed): ' + gap, self.tool('view', 'Small.colA').splitlines())
        self.replace_proof('Small.colA', theorem('colA', ': oddSum 2 = 4', uses=['leafH']), 'Add three to one.',
                           description='The first two odd numbers sum to four.')
        lines = self.tool('view', 'Small.colA').splitlines()
        # The new proof names Small.leafH, which has no proof: review accepted it, and it is not settled.
        self.assertEqual(lines[0], 'Small.colA · theorem · unit · accepted, not settled — The first two odd numbers sum '
                                   'to four.')
        self.assertIn('concern       v1/gap (confirmed, raised about an earlier proof): ' + gap, lines)
        self.assertIn('concern       v1/order (pending, raised about an earlier proof): ' + order, lines)
        self.assertIn('concern       v1/gap (confirmed): ' + gap, self.tool('view', 'Small.diagD').splitlines())
        # The finding of v2 was about the proofs the two elements had when it was published. Its line stays in both
        # views, and in the view of `colA` it says that the proof it judged is an earlier one.
        fails = 'The merged case fails at the boundary.'
        self.assertIn(f'later review  v2 (confirmed, about an earlier proof): {fails}', lines)
        self.assertIn(f'later review  v2 (confirmed): {fails}', self.tool('view', 'Small.diagD').splitlines())
        text = self.tool('frontier')
        self.assertIn(f'\n## Concerns\n\n- v1/gap on `Small.diagD`: {gap} (confirmed)\n\nElements of this view', text)
        self.assertNotIn('v1/order', text)
        # `commands.updates` gives a session the concerns of the same model: the elements each was raised about, and
        # under `earlier` those of them whose present proof came in after it.
        self.assertEqual({cid: (concern['targets'], concern['earlier'])
                          for cid, concern in knowledge.replay(self.instance)['concerns'].items()},
                         {'v1/gap': (['Small.colA', 'Small.diagD'], ['Small.colA']),
                          'v1/order': (['Small.colA'], ['Small.colA'])})
        runner = Runner(self.instance, self.skill)
        runner.populate()
        [job] = [j for j in runner.state['jobs'].values() if j['role'] == 'review' and j['task']['kind'] == 'comprehensive']
        self.assertEqual(job['task']['concerns'], ['v1/gap'])
        # A review that then judges the first concern reaches `colA` only through that concern, which was raised about
        # the proof `colA` had before: its finding is about that earlier proof as well. A finding that withdraws the
        # confirmation of the proof `colA` has now is about the present proof, and of the three findings it alone
        # stands beside the root question, whose settlement could rest on `colA`.
        holds, twice = 'The boundary case holds.', 'The three is added twice.'
        self.event('v3', 'review', comprehensive([finding(holds, status='cleared', concerns=['v1/gap'])]))
        self.event('v4', 'review', comprehensive([finding(twice, invalidates=['Small.colA'])]))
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
        # Its history gives what its replaced proof left and the approach entry that was set aside when it
        # was settled; the history of `Small.root` gives neither.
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
        self.assertIn(tried, own)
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
        contested = ('contested     it and its negation both carry settled proofs; nothing rests on either until a '
                     'comprehensive review locates the failure')
        for name in ('Small.sumZero', 'Small.notZero'):
            self.assertIn(contested, self.tool('view', name).splitlines())
        self.assertNotIn(contested, self.tool('view', 'Small.root').splitlines())
        text = self.tool('frontier')
        self.assertIn('  - `Small.sumZero` — The empty sum is zero. — accepted · contested: it and its negation both carry '
                      'settled proofs\n', text)
        self.assertIn('\nContested: a statement and its negation both carry settled proofs, and nothing rests on either '
                      'until a comprehensive review locates the failure: `Small.sumZero`.\n', text)
        # Once the proof is withdrawn, the statement is refuted, and the proof above it names a refuted statement.
        self.event('v1', 'review', comprehensive([finding('The empty sum was miscounted.', invalidates=['Small.sumZero'])]))
        refuted = self.tool('view', 'Small.sumZero').splitlines()
        self.assertIn('refuted by    Small.notZero (accepted)', refuted)
        self.assertNotIn(contested, refuted)
        self.assertIn('names refuted Small.sumZero (its proof cannot become settled as it stands)',
                      self.tool('view', 'Small.root').splitlines())
        text = self.tool('frontier')
        self.assertIn('  - `Small.sumZero` — The empty sum is zero. — refuted by `Small.notZero`\n', text)
        self.assertIn('\nElements of this view that are work that remains: 1. Each has one of the standings "no proof", '
                      '"proof not confirmed", "correct, held back", or a proof that names a statement refuted since.'
                      '\n\n# Questions\n', text)

    def test_a_step_that_names_a_refuted_statement_and_a_refuted_step_are_not_passed_through(self):
        # The view passes through a step whose proof is accepted. Two such steps are shown all the same. The
        # proof of `midS` names `leafR`, which is refuted, so `midS` needs another proof and is work that
        # remains. `midT` is refuted itself: its line says by which element, and `leafQ` beneath it is not shown.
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
        another = ', refuted since; the statement needs another proof'
        self.assertEqual(self.tool('frontier').splitlines()[2:7], [
            '- `Small.root` — odd numbers sum to a square — accepted · its proof names `Small.midT`' + another,
            '  - `Small.midS` (step) — The first two odd numbers sum to four. — accepted · its proof names '
            '`Small.leafR`' + another,
            '    - `Small.leafR` — The first odd number is one. — refuted by `Small.notR`',
            '  - `Small.midT` (step) — The first four odd numbers sum to sixteen. — refuted by `Small.notT`',
            ''])
        self.assertEqual(self.listed('--remaining'), ['midS', 'root'])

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
        self.assertEqual(self.tool('frontier').splitlines()[2:5], [
            '- `Small.root` — odd numbers sum to a square — accepted',
            '  - `Small.leafR` — The first odd number is one. — no proof',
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
        self.assertEqual(error, 'Small.root is not a session folder: it holds no input.json. The session folder comes '
                                'directly after the name of the command, and the arguments of the command follow it')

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
        # One head line per element: what the record says of it, with the current standing.
        lines = self.tool('list', '--module', 'Small.Way2').splitlines()
        self.assertEqual(lines, ['Small.monoBAlt · theorem · unit · proof not confirmed · another proof of Small.monoB '
                                 '— Mono from the first odd number.',
                                 'Small.rootAlt · theorem · unit · correct, held back · another proof of Small.root '
                                 '— The root by way 2, from Col and Diag.',
                                 '2 elements.'])
        # A proof that review accepted and that is not settled says so on its line: the root's own proof names
        # Small.colA, whose proof is held back. The line of a settled proof, as that of Small.unitG, reads `accepted`.
        self.assertEqual(self.tool('list', '--module', 'Small.Root').splitlines(),
                         ['Small.root · theorem · unit · accepted, not settled — The sum of the first n odd numbers '
                          'equals n times n.', '1 element.'])
        self.assertIn('Small.unitG · theorem · unit · accepted — The empty sum is zero.',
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
        self.assertTrue(text.startswith('q0 · open\n\nThe root problem itself, taken as a whole.\n\nGrounds: An explorer holding'))
        self.assertIn('No understanding has been written for this question yet.', text)
        self.questions('qops', [{'id': 'scale', 'statement': 'Why do the methods stall at the same scale?',
                                 'grounds': 'Several approaches stop there.'},
                                {'id': 'block', 'statement': 'What does the common block say about the object?',
                                 'grounds': 'The same obstruction recurs.'},
                                {'id': 'wide', 'statement': 'What does each step show?', 'grounds': 'It is not said.'}])
        head = '\n\nWhat does the common block say about the object?\n\nGrounds: The same obstruction recurs.\n'
        text = self.tool('question', 'block')
        self.assertTrue(text.startswith('block · open' + head))
        self.assertIn('No understanding has been written for this question yet.', text)
        self.assertNotIn('## Understanding so far', text)
        folder = self.candidate(understanding={'wide.md': 'The sum grows by one odd number at a time.\n',
                                               'block.md': 'The block is the overlap of two squares.\n'},
                                resolutions=[{'id': 'answer', 'question': 'block'}])
        change, _ = self.publish(folder, role='explore', question='block')
        text = self.tool('question', 'wide')
        self.assertIn('## Understanding so far\n\nThe sum grows by one odd number at a time.\n', text)
        self.assertIn(f'## Review of the work that wrote it\n\nChange {change} (revision 2): Closed what it took on.\n', text)
        text = self.tool('question', 'block')
        self.assertTrue(text.startswith('block · resolved' + head))
        self.assertNotIn('No understanding has been written', text)
        # The statement, the understanding and review's assessment of the work that wrote it stand in that order.
        places = [text.index(part) for part in (head, '## Understanding so far', 'The block is the overlap of two squares.',
                                                '## Review of the work that wrote it',
                                                f'Change {change} (revision 2): Closed what it took on.')]
        self.assertEqual(places, sorted(places))
        # The command prints the view as the function that makes it returns it.
        self.assertEqual(text, canon_tool.question_view(self.instance, knowledge.replay(self.instance), 'block') + '\n')
        self.assertIn('No understanding has been written', self.tool('question', 'scale'))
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
        self.assertIn('1 earlier text of this understanding can be read with --history.', current)
        earlier = self.tool('question', 'wide', '--history')
        self.assertIn(f'# Question wide: understanding replaced at revision 4 by {later}', earlier)
        self.assertIn('+The sum grows by one odd number at a time.', earlier)

    def test_log_prints_the_recent_changes_with_reviews_assessment_of_each(self):
        self.assertEqual(self.tool('log'), 'No change has been published yet.\n')
        self.ways()
        first, second = self.changes()
        text = self.tool('log')
        self.assertEqual(text.splitlines(), ['No organizer has written of these changes yet', '',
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


class DependencyMapTests(ScenarioCase):
    """The map of an instance whose canon was published through candidates, builds and review's verdicts."""

    def run_map(self, *options):
        out = self.root / ('map-' + '-'.join(option.strip('-') for option in options))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(depmap.main([str(self.instance), '--out', str(out), *options]), 0)
        for name in ('dependency_map.svg', 'dependency_map.html'):
            self.assertTrue((out / name).is_file())
        return read_json(out / 'dependency_map.json')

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
