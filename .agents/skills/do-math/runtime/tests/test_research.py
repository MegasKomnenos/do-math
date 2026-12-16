"""Standing and the frontier, occupancy of elements, and the runner's scheduling and recovery.

The canon of every test is built through the real candidate, build and publication path of
tests/support.py; a test that only needs a research state starts from one of its scenarios.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from availability import no_research_outcome
from canon import Canon
from coordination import board, claims_lock, main as coordination_main, message, updates, work as coordination_work
from ending import authorize
from knowledge import STANDINGS, canonical_question, render, replay, rests_on, root_settlement, root_solved
from lean_broker import Paths, broker_alive, broker_status, cached_entry, ensure_broker, job_record
from runner import Runner, archive_finished, initialize, main, start, status
from runtime_support import InstanceLock, alive, git, read_json, remove_tree, terminate_process, write_json
from settings import defaults, validate
from retention import model_blocked
from test_cli_adapter import FABLE_LIMIT, FABLE_REFUSED_AT, FABLE_RESET
from support import (GAP_REASON, HELD_REASON, RECORDS, ROOT, ROOT_STATEMENTS, SUM_SUCC, SUM_ZERO, RefutedRootCase,
                     ScenarioCase, comprehensive, finding, fixture_settings, kept_copy, module_text, record_text,
                     session_record, shorten_pauses, stop_broker, describe, theorem, write_canon)

# An entry of the approaches tried on a statement, as a candidate carries one.
ENTRY = ('---\ntitle: Induction on the number of terms\nsessions: s-early\n---\n'
         '## Idea\n\nCompare the sum for n + 1 with the sum for n.\n\n'
         '## Where it stops\n\nThe comparison is not carried out.\n')

def concern(cid, *targets, version=0):
    return {'id': cid, 'proof_versions': dict.fromkeys(targets, version), 'reason': 'A boundary case needs checking.',
            'evidence': 'The case n = 0.'}


def frontier_view(instance):
    """The frontier part of frontier.md, without the questions that follow it."""
    return (Path(instance) / 'knowledge/frontier.md').read_text(encoding='utf-8').split('# Questions')[0]


def publish_second_proof(case):
    """Publish Small.rootAlt, another proof of the root's statement, with a written proof that review accepts."""
    folder = case.candidate(
        modules={'Small/Second.lean': module_text(theorem('rootAlt', ROOT_STATEMENTS[case.root_variant]))},
        records={'Small/rootAlt.md': record_text('The root by another argument.', weight='unit',
                                                 proof='Count an n by n square in L-shaped layers.',
                                                 proves='Small.root')})
    case.publish(folder)


def second_proof(case):
    """The root has no proof of its own; Small.rootAlt, another proof of its statement, is accepted."""
    case.scenario('second', lambda: publish_second_proof(case))


def initialized(base, name, root=ROOT, modules=None, records=None, declaration='Small.root'):
    """An instance created through runner.initialize, as the operator creates one: the fixture's canon with
    the given text of the root module, and further modules and records (which replace the fixture's own).
    `declaration` is the name given to init as the root declaration."""
    base = Path(base)
    canon = base / (name + '-canon')
    write_canon(canon, root)
    for relative, text in [('lean/' + k, v) for k, v in (modules or {}).items()] + \
                          [('records/' + k, v) for k, v in (records or {}).items()]:
        path = canon / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='\n')
    (base / 'goal.md').write_text('For every natural number n, the sum of the first n odd numbers is n * n.',
                                  encoding='utf-8')
    write_json(base / 'settings.json', fixture_settings())
    initialize(base / name, base / 'goal.md', canon, declaration, base / 'settings.json')
    return base / name


def comprehensive_jobs(runner):
    return [j for j in runner.state['jobs'].values() if j['role'] == 'review' and j['task']['kind'] == 'comprehensive']


def publish_comprehensive(runner, job, data, sid='scomprehensive'):
    """Publish a comprehensive review's assessment as the runner does when the session `sid` of the review has
    ended: the runner collects the session (Runner.finish), so the output passes the runner's check of it
    before it is published."""
    folder = runner.session_dir(sid)
    (folder / 'output').mkdir(parents=True)
    write_json(folder / 'input.json', {'instance': str(runner.instance), 'session': sid, 'role': 'review',
                                       'pipeline': None, 'task': job['task']})
    write_json(folder / 'output/assessment.json', data)
    (folder / 'output/feedback.md').write_text('What the tracing found.', encoding='utf-8')
    runner.state['sessions'][sid] = session_record(sid, 'review', job['id'], exit_code=0)
    job.update(status='running', session=sid)
    runner.finish(sid, runner.state['sessions'][sid])
    # A refused output leaves the job waiting for another session; the reason is the job's error.
    assert job['status'] == 'done', job.get('last_error')


class ReviewHistoryTests(unittest.TestCase):
    def setUp(self):
        self.model = {'proof_versions': {'Small.root': [0, 12]}, 'verdicts': {}, 'retired': {},
                      'elements': {'Small.root': {}}, 'questions': {}, 'concerns': {}, 'findings': [],
                      'contested': [], 'question_aliases': {}}

    def test_a_late_objection_and_an_early_objection_receive_the_same_investigation(self):
        import knowledge
        import check
        from copy import deepcopy
        states = []
        for early in (True, False):
            model = deepcopy(self.model)
            item = concern('zero', 'Small.root', version=12)
            check.concerns_check([item], model)
            if early:
                knowledge.add_concerns(model, [item], 'v1')
            knowledge.record_versions(model, 'change', {'replaced': ['Small.root'], 'added': []}, 13)
            knowledge.proof_changed(model, 'Small.root')
            if not early:
                knowledge.add_concerns(model, [item], 'v1')
            task = {'kind': 'comprehensive', 'concern_targets': {'v1/zero': ['Small.root']}}
            with self.assertRaises(check.Invalid):
                check.answers_check(comprehensive(), task, model)
            answer = finding('The empty sum is zero.', 'cleared', ['v1/zero'], proof_versions={'Small.root': 12})
            knowledge.apply_findings(model, [answer], 'old')
            self.assertIn('check the current proof', ' '.join(knowledge.frontier_notes(model)))
            states.append(deepcopy(model['concerns']))
            answer['proof_versions']['Small.root'] = 13
            check.answers_check(comprehensive([answer]), task, model)
            knowledge.apply_findings(model, [answer], 'new')
            self.assertEqual(knowledge.frontier_notes(model), [])
        self.assertEqual(*states)

    def test_a_proposed_correction_only_counts_if_it_enters_and_cannot_settle_the_domain(self):
        import knowledge
        import check
        model = self.model
        knowledge.add_concerns(model, [concern('zero', 'Small.root', version=12),
                                       concern('domain', 'Small.root', version='statement')], 'v1')
        answer = finding('The revised base case establishes zero.', 'cleared', ['v1/zero'],
                         proof_versions={'Small.root': 'candidate'})
        task = {'kind': 'candidate', 'concern_targets': {'v1/zero': ['Small.root']}}
        assessment = {'publish': True, 'elements': [{'element': 'Small.root', 'replaces': True}]}
        with self.assertRaises(check.Invalid):
            check.answers_check(assessment, task, model)
        check.answers_check({**assessment, 'findings': [answer]}, task, model)
        knowledge.apply_findings(model, [answer], 'declined')
        self.assertEqual(model['concerns']['v1/zero']['status'], 'pending')
        knowledge.record_versions(model, 'change', {'replaced': ['Small.root'], 'added': []}, 13)
        knowledge.proof_changed(model, 'Small.root')
        knowledge.apply_findings(model, [answer], 'accepted', installed=['Small.root'])
        self.assertEqual(model['concerns']['v1/zero']['status'], 'cleared')
        self.assertEqual(model['concerns']['v1/domain']['status'], 'pending')
        self.assertEqual(model['concerns']['v1/domain']['earlier'], [])
        with self.assertRaises(check.Invalid):
            check.findings_check([{**answer, 'concerns': ['v1/domain']}], model, ['Small.root'])

    def test_two_transfers_keep_both_prior_names(self):
        import knowledge
        import check
        knowledge.add_concerns(self.model, [concern('zero', 'Small.a')], 'v1')
        for i, (old, new) in enumerate([('Small.a', 'Small.b'), ('Small.b', 'Small.root')], 13):
            knowledge.organization_event(self.model, {'id': str(i), 'sequence': i}, {
                'organization.json': {'batch': []}, 'applied.json': {'added': [], 'retired': [
                    {'alternative': old, 'into': new}]}})
            if new == 'Small.b':
                answer = finding('The first term is covered.', 'cleared', ['v1/zero'],
                                 proof_versions={'Small.b': 13})
                check.findings_check([answer], self.model)
                knowledge.apply_findings(self.model, [answer], 'v2')
        self.assertEqual(self.model['retired'], {'Small.root': ['Small.a', 'Small.b']})
        item = self.model['concerns']['v1/zero']
        self.assertEqual(item['current_names'], {'Small.a': 'Small.root'})
        answer = item['answers']['Small.a']
        self.assertEqual((answer['element'], answer['version']), ('Small.b', 13))
        self.assertEqual(item['by_target'], {'Small.a': 'cleared'})


class KnowledgeTests(ScenarioCase):
    def elements(self):
        return replay(self.instance)['elements']

    def test_the_four_states_follow_the_proof_and_the_verdict_review_gave_it(self):
        self.assertEqual(STANDINGS, {'no_proof': 'no proof', 'not_confirmed': 'proof not confirmed',
                                     'held': 'correct, held back', 'accepted': 'accepted'})
        written = ('caseGap', 'caseOpen', 'caseHeld', 'caseDone')
        folder = self.candidate(
            modules={'Small/Cases.lean': module_text('\n\n'.join([
                theorem('caseNone', ': oddSum 1 = 1'), theorem('caseGap', ': oddSum 2 = 4'),
                theorem('caseOpen', ': oddSum 3 = 9'), theorem('caseHeld', ': oddSum 4 = 16'),
                theorem('caseDone', ': oddSum 5 = 25'), theorem('caseLean', SUM_ZERO, proof='rfl')]))},
            records={'Small/caseNone.md': record_text('A statement left open.'),
                     **{f'Small/{name}.md': record_text('A statement with a written proof.', proof='Add the terms.')
                        for name in written},
                     'Small/caseLean.md': record_text('A statement proved in Lean alone.')})
        change, _ = self.publish(folder, self.verdicts(folder, **{
            'Small.caseGap': {'correct': 'not_confirmed', 'accepted': False, 'reason': GAP_REASON},
            'Small.caseOpen': {'correct': 'undetermined', 'accepted': False, 'reason': 'The source could not be read in full.'},
            'Small.caseHeld': {'accepted': False, 'reason': HELD_REASON}}))
        elements = self.elements()
        self.assertEqual({name.removeprefix('Small.'): element['standing'] for name, element in elements.items()},
                         {'oddSum': None, 'root': 'no_proof', 'caseNone': 'no_proof', 'caseGap': 'not_confirmed',
                          'caseOpen': 'not_confirmed', 'caseHeld': 'held', 'caseDone': 'accepted', 'caseLean': 'accepted'})
        # A proof is a complete Lean proof or a written one; the record of caseLean has no written proof.
        self.assertEqual((elements['Small.caseLean']['lean_proof'], elements['Small.caseLean']['written_proof']),
                         ('complete', False))
        self.assertEqual((elements['Small.caseDone']['lean_proof'], elements['Small.caseDone']['written_proof']),
                         ('sorry', True))
        # The verdict stands with the element it judged, with review's reason and the change that carried it.
        held = elements['Small.caseHeld']['verdict']
        self.assertEqual((held['correct'], held['accepted'], held['reason'], held['change']),
                         ('confirmed', False, HELD_REASON, change))
        # A definition has none of the four states and is neither a proof nor settled.
        definition = elements['Small.oddSum']
        self.assertEqual((definition['kind'], definition['proofs'], definition['settled'], definition['statement_of']),
                         ('def', [], False, None))

    def test_a_verdict_belongs_to_the_proof_it_judged(self):
        # The root's accepted proof names statements without a proof, so the root is not settled, and review may
        # put in its place a proof that it holds back (check.assessment_check).
        self.split()
        first = self.elements()['Small.root']['verdict']['change']
        source = Canon(self.instance).lean / 'Small/Root.lean'
        original = source.read_bytes()

        def offer(proof, **verdict):
            folder = self.candidate(replace={'Small.root': self.root_text(proof=proof)},
                                    records={'Small/root.md': self.root_record('By cases on $n$.')})
            return self.publish(folder, self.verdicts(folder, **{'Small.root': verdict}))[0]

        def unjudged(change):
            """The change with the verdicts taken out of its published assessment, where the replay reads them.

            The transport check passes no assessment that leaves a proof of the candidate unjudged, so the
            change is published with a verdict and the file is changed afterwards. The runtime never changes
            a published folder, and the runner's copy of the published events holds the assessment as it was
            published (knowledge.carried_events). That copy is removed, so the replay reads the folder."""
            path = self.instance / 'knowledge/changes' / change / 'assessment.json'
            write_json(path, {**read_json(path), 'elements': []})
            (self.instance / 'runner/events.jsonl').unlink()
            return change

        # Review declined the replacement: the canon keeps its proof, and that proof keeps its verdict.
        offer('cases n <;> sorry', correct='not_confirmed', accepted=False, replaces=False,
              reason='No better than the proof the canon has.')
        root = self.elements()['Small.root']
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual((root['standing'], root['verdict']['change']), ('accepted', first))
        # A proof that takes the place of the old one stands under review's judgment of it.
        second = offer('cases n <;> sorry', accepted=False, reason=HELD_REASON)
        root = self.elements()['Small.root']
        self.assertNotEqual(source.read_bytes(), original)
        self.assertEqual((root['standing'], root['verdict']['change'], root['verdict']['reason']),
                         ('held', second, HELD_REASON))
        # A later proof that the review of its change did not judge does not inherit the judgment of the proof
        # it replaced, and it is not confirmed either.
        third = unjudged(offer('induction n <;> sorry'))
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['verdict']['correct'], root['verdict']['accepted'], root['verdict']['change']),
                         ('undetermined', False, third))
        self.assertEqual((root['standing'], root['settled'], model['root_state']), ('not_confirmed', False, 'unresolved'))
        # The same holds for a proof that is complete in Lean. Lean's check stands where review's judgment would
        # only for the elements an instance began with: a proof that a reviewed change brought without a verdict
        # has had no reading of its statement against what was meant, so it settles nothing.
        folder = self.candidate(replace={'Small.root': self.root_formal()})
        # The verdict is taken out below, so the review gives none that confirms the proof: confirming a proof
        # that is complete in Lean would have it compile the candidate first (InstanceCase.publish).
        undetermined = {'Small.root': {'correct': 'undetermined', 'accepted': False}}
        unjudged(self.publish(folder, self.verdicts(folder, **undetermined))[0])
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['lean_proof'], root['verdict']['correct'], root['standing'], root['settled'],
                          model['root_state']), ('complete', 'undetermined', 'not_confirmed', False, 'unresolved'))

    def test_settled_is_a_least_fixed_point_and_a_held_proof_settles_nothing_that_uses_it(self):
        folder = self.candidate(
            modules={'Small/Chain.lean': module_text('\n\n'.join([
                theorem('chainB', ': oddSum 2 = 4'), theorem('chainA', ': oddSum 1 = 1', uses=['chainB']),
                theorem('heldQ', ': oddSum 3 = 9')]))},
            replace={'Small.root': self.root_text(uses=['chainA', 'heldQ'])}, imports={'Small.root': ['Small.Chain']},
            records={'Small/chainB.md': record_text('Two terms.'),
                     'Small/chainA.md': record_text('One term, through two.', proof='Remove the second term.'),
                     'Small/heldQ.md': record_text('Three terms.', proof='Add the terms one at a time.'),
                     'Small/root.md': self.root_record()})
        self.publish(folder, self.verdicts(folder, **{'Small.heldQ': {'accepted': False, 'reason': HELD_REASON}}))
        model = replay(self.instance)
        elements = model['elements']
        # Accepted proofs above a statement without a proof are not settled, and neither is what a held proof carries.
        self.assertEqual({n: elements['Small.' + n]['standing'] for n in ('root', 'chainA', 'chainB', 'heldQ')},
                         {'root': 'accepted', 'chainA': 'accepted', 'chainB': 'no_proof', 'heldQ': 'held'})
        self.assertFalse(any(elements[name]['settled'] for name in elements))
        self.assertEqual(model['root_state'], 'unresolved')
        # The held proof is used all the same: the root's proof names it, and Lean compiled that.
        self.assertEqual(elements['Small.root']['uses'], ['Small.chainA', 'Small.heldQ'])
        self.assertEqual(elements['Small.heldQ']['used_by'], ['Small.root'])

        self.replace_proof('Small.chainB', theorem('chainB', ': oddSum 2 = 4', proof='unfold oddSum\n  sorry'),
                           'Unfold the definition twice.', weight='step')
        model = replay(self.instance)
        elements = model['elements']
        # A definition the proof uses has no standing and does not enter the computation.
        self.assertIn('Small.oddSum', elements['Small.chainB']['uses'])
        self.assertIsNone(elements['Small.oddSum']['standing'])
        self.assertEqual({n: elements['Small.' + n]['settled'] for n in ('root', 'chainA', 'chainB', 'heldQ')},
                         {'root': False, 'chainA': True, 'chainB': True, 'heldQ': False})
        self.assertEqual(model['root_state'], 'unresolved')

        self.replace_proof('Small.heldQ', theorem('heldQ', ': oddSum 3 = 9'), 'Add the three terms at once.', weight='step')
        model = replay(self.instance)
        self.assertTrue(all(model['elements']['Small.' + n]['settled'] for n in ('root', 'chainA', 'chainB', 'heldQ')))
        self.assertEqual(model['root_state'], 'informal_proved')

    def test_a_finding_confirming_the_proposed_lean_proof_carries_the_reviewers_build(self):
        folder = self.candidate(replace={'Small.root': self.root_formal()})
        assessment = self.verdicts(folder, **{'Small.root': {'correct': 'undetermined', 'accepted': False}})
        assessment['findings'] = [finding('The induction step checks out.', status='cleared',
                                          version='candidate', validates=['Small.root'], accepted=True)]
        cid, _ = self.publish(folder, assessment)
        published = self.instance / 'knowledge/changes' / cid
        build = read_json(published / 'assessment.json')['formal_check']['build']
        self.assertEqual(read_json(published / 'verify.json')['build'], build)
        self.assertEqual(job_record(Paths(self.instance), build)['session'],
                         read_json(published / 'provenance.json')['review_session'])
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['verdict']['later_review'], root['standing'], model['root_state']),
                         (cid, 'accepted', 'formal_proved'))

    def test_a_late_finding_cannot_change_a_rewritten_proof_with_identical_lean(self):
        self.direct()
        name = 'Small.root'
        withdrawal = finding('The induction step is missing.', version=1, invalidates=[name])
        self.event('vfirst', 'review', comprehensive([withdrawal]))
        self.assertEqual(self.elements()[name]['standing'], 'not_confirmed')

        source = Canon(self.instance).lean / 'Small/Root.lean'
        before = source.read_bytes()
        argument = 'Start at zero. Adding 2n + 1 to the square of n gives the next square.'
        change, _ = self.replace_proof(name, self.root_text(), argument)
        self.assertIn(argument, (Canon(self.instance).records / 'Small/root.md').read_text(encoding='utf-8'))
        self.assertEqual(source.read_bytes(), before)
        # Another reviewer examined the original proof. Neither withdrawing nor restoring it with a
        # different acceptance decision may change the replacement after the runner reloads.
        self.event('vlate', 'review', comprehensive([withdrawal]))
        self.assertEqual(self.elements()[name]['standing'], 'accepted')
        restoration = finding('The original step follows, but can be simplified.', status='cleared',
                              version=1, validates=[name], accepted=False)
        self.event('vrestore', 'review', comprehensive([restoration]))
        model = Runner(self.instance, self.skill).model
        verdict = model['elements'][name]['verdict']
        self.assertEqual((verdict['change'], verdict['correct'], verdict['accepted']), (change, 'confirmed', True))
        self.assertNotIn('later_review', verdict)
        self.assertEqual([(item['source'], item['earlier']) for item in model['findings']],
                         [('vfirst', [name]), ('vlate', [name]), ('vrestore', [name])])
        self.event('vcurrent', 'review', comprehensive([
            finding('Check the new induction step.', version=3, invalidates=[name])]))
        self.assertEqual(self.elements()[name]['verdict']['later_review'], 'vcurrent')

    def test_a_statement_is_settled_through_any_one_of_its_proofs_and_findings_withdraw_and_restore(self):
        second_proof(self)
        model = replay(self.instance)
        root, other = model['elements']['Small.root'], model['elements']['Small.rootAlt']
        # Which declarations prove one statement is declared in the record and confirmed by Lean.
        self.assertTrue(model['pairs']['same|Small.rootAlt|Small.root'])
        self.assertEqual((root['proofs'], other['statement_of'], other['proves']),
                         (['Small.root', 'Small.rootAlt'], 'Small.root', 'Small.root'))
        # Each proof keeps its own state; the statement is settled as soon as one of them is.
        self.assertEqual((root['standing'], root['settled'], other['standing'], other['settled']),
                         ('no_proof', False, 'accepted', True))
        self.assertTrue(root['statement_settled'])
        self.assertEqual(model['root_state'], 'informal_proved')
        self.assertEqual(model['remaining'], [])  # the frontier opens no statement that is settled

        withdrawal = finding('The layers are counted twice.', version=1, invalidates=['Small.rootAlt'])
        self.event('v1', 'review', comprehensive([withdrawal]))
        model = replay(self.instance)
        other = model['elements']['Small.rootAlt']
        self.assertEqual((other['standing'], other['verdict']['later_review'], other['verdict']['reason']),
                         ('not_confirmed', 'v1', 'The layers are counted twice.'))
        self.assertEqual(model['root_state'], 'unresolved')
        self.event('v2', 'review', comprehensive([finding('Each layer is counted once after all.', status='cleared',
                                                          version=1, validates=['Small.rootAlt'])]))
        model = replay(self.instance)
        self.assertEqual((model['elements']['Small.rootAlt']['standing'], model['root_state']), ('accepted', 'informal_proved'))

        # With a second accepted proof, the statement survives the withdrawal of either and not of both.
        self.replace_proof('Small.root', self.root_text(), 'By induction on $n$, comparing consecutive squares.')
        self.event('v3', 'review', comprehensive([withdrawal]))
        model = replay(self.instance)
        self.assertEqual({n: model['elements'][n]['standing'] for n in ('Small.root', 'Small.rootAlt')},
                         {'Small.root': 'accepted', 'Small.rootAlt': 'not_confirmed'})
        self.assertEqual(model['root_state'], 'informal_proved')
        self.event('v4', 'review', comprehensive([finding('The induction step fails.',
                                                          version=4, invalidates=['Small.root'])]))
        self.assertEqual(replay(self.instance)['root_state'], 'unresolved')

    def test_statements_whose_proofs_name_each_other_do_not_settle_each_other(self):
        folder = self.candidate(
            modules={'Small/Loop.lean': module_text(theorem('loopB', ': oddSum 2 = 4', uses=['root']),
                                                    imports=('Small.Root',)),
                     'Small/LoopAlt.lean': module_text(theorem('rootAlt', ROOT_STATEMENTS[self.root_variant], uses=['loopB']),
                                                       imports=('Small.Loop',))},
            records={'Small/loopB.md': record_text('Two terms, from the root.', weight='unit', proof='The case n = 2 of the root.'),
                     'Small/rootAlt.md': record_text('The root, from two terms.', weight='unit',
                                                     proof='Extend the case of two terms.', proves='Small.root')})
        self.publish(folder)
        model = replay(self.instance)
        elements = model['elements']
        # Both proofs are accepted, and each rests on the statement the other proves.
        self.assertEqual((elements['Small.loopB']['standing'], elements['Small.rootAlt']['standing']), ('accepted', 'accepted'))
        self.assertEqual((elements['Small.loopB']['uses'], elements['Small.rootAlt']['uses']), (['Small.root'], ['Small.loopB']))
        self.assertFalse(any(elements[name]['settled'] for name in ('Small.root', 'Small.loopB', 'Small.rootAlt')))
        self.assertFalse(elements['Small.root']['statement_settled'])
        self.assertEqual(model['root_state'], 'unresolved')
        # The descent of the frontier ends where the statement comes round again.
        self.assertEqual([(row['name'], row['kind'], row['depth']) for row in model['frontier']],
                         [('Small.root', 'statement', 0), ('Small.rootAlt', 'proof', 1),
                          ('Small.loopB', 'statement', 2), ('Small.root', 'repeat', 3)])
        self.assertEqual(model['remaining'], ['Small.root'])
        # A proof of the root that rests on neither settles all three.
        self.replace_proof('Small.root', self.root_text(), 'By induction on $n$, comparing consecutive squares.')
        model = replay(self.instance)
        self.assertTrue(all(model['elements'][name]['settled'] for name in ('Small.root', 'Small.loopB', 'Small.rootAlt')))
        self.assertEqual(model['root_state'], 'informal_proved')

    def test_formal_follows_the_axioms_through_everything_of_the_canon_a_proof_uses(self):
        self.proved()
        model = replay(self.instance)
        self.assertFalse(any(model['elements']['Small.' + n]['formal'] for n in ('root', 'sumZero', 'sumSucc', 'sumTwo')))
        # A proof that is complete in Lean is not formal while something it uses still rests on sorry.
        self.replace_proof('Small.root', self.root_formal(uses=['sumZero', 'sumSucc']),
                           'By induction on $n$, from the empty sum and the passage from $n$ to $n + 1$.')
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['lean_proof'], root['axioms'], root['formal'], root['settled'], root['statement_formal']),
                         ('complete', ['sorryAx'], False, True, False))
        self.assertEqual((model['root_state'], root_solved(model)), ('informal_proved', False))
        # Once what it uses is proved in Lean as well, the closure is within the allowed axioms.
        folder = self.candidate(replace={'Small.sumZero': theorem('sumZero', SUM_ZERO, proof='rfl'),
                                         'Small.sumSucc': theorem('sumSucc', SUM_SUCC, proof='rfl')})
        self.publish(folder)
        model = replay(self.instance)
        elements = model['elements']
        self.assertEqual({n: (elements['Small.' + n]['axioms'], elements['Small.' + n]['formal'])
                          for n in ('root', 'sumZero', 'sumSucc')},
                         {'root': ([], True), 'sumZero': ([], True), 'sumSucc': ([], True)})
        self.assertEqual((elements['Small.sumTwo']['axioms'], elements['Small.sumTwo']['formal']), (['sorryAx'], False))
        self.assertEqual((model['root_state'], root_solved(model)), ('formal_proved', True))

    def test_nothing_rests_on_a_contested_statement_and_a_refuted_one_needs_another_proof_above_it(self):
        self.proved()
        self.assertEqual(replay(self.instance)['root_state'], 'informal_proved')
        folder = self.candidate(
            modules={'Small/Against.lean': module_text(theorem('notZero', ': ¬ (oddSum 0 = 0)'))},
            records={'Small/notZero.md': record_text('The empty sum is not zero.', weight='unit',
                                                     proof='A miscount of the empty sum.', refutes='Small.sumZero')})
        self.publish(folder)
        model = replay(self.instance)
        elements = model['elements']
        self.assertTrue(model['pairs']['negation|Small.notZero|Small.sumZero'])
        self.assertEqual(elements['Small.notZero']['refutes'], 'Small.sumZero')
        # The statement and its negation both carry settled proofs. Both are contested, and neither counts
        # as settled, so the root's proof, which names one of them, is not settled any more.
        self.assertEqual(model['contested'], ['Small.sumZero'])
        for name in ('Small.sumZero', 'Small.notZero'):
            element = elements[name]
            self.assertEqual((element['contested'], element['settled'], element['statement_settled'],
                              element['statement_formal'], element['refuted_by']), (True, True, False, False, []), name)
        self.assertEqual((elements['Small.root']['standing'], elements['Small.root']['settled'], model['root_state']),
                         ('accepted', False, 'unresolved'))
        # A contested statement is not formalized, and what rests on it waits.
        self.assertEqual(model['formalizable'], ['Small.sumSucc'])
        # The frontier opens it under the root and says so; it is review's to examine, not an attempt's to take on.
        self.assertEqual([(row['name'], row['standing'], row['contested']) for row in model['frontier']],
                         [('Small.root', 'accepted', False), ('Small.sumZero', 'accepted', True)])
        self.assertEqual(model['remaining'], [])
        view = frontier_view(self.instance)
        self.assertIn('  - `Small.sumZero` — The empty sum is zero. — contested: both it and its negation have been '
                      'proved; both sides excluded from settlement\n', view)
        self.assertIn('Contested: accepted arguments support both sides. Until review resolves the conflict, '
                      'neither side can serve as a premise for settlement. Affected statements: `Small.sumZero`.', view)

        # With the proof withdrawn the refutation stands alone: the statement is refuted, not contested.
        self.event('v1', 'review', comprehensive([finding('The empty sum was miscounted.',
                                                          version=2, invalidates=['Small.sumZero'])]))
        model = replay(self.instance)
        elements = model['elements']
        self.assertEqual((model['contested'], elements['Small.sumZero']['contested'], elements['Small.sumZero']['refuted_by']),
                         ([], False, ['Small.notZero']))
        self.assertTrue(elements['Small.notZero']['settled'] and elements['Small.notZero']['statement_settled'])
        # The refutation refutes that statement and not the root, whose proof only named it. That proof
        # cannot become settled as it stands, so the root is work that remains, although its proof is accepted;
        # no work remains on the refuted statement, and nothing is opened beneath it.
        self.assertEqual((model['root_state'], elements['Small.root']['standing'], elements['Small.root']['names_refuted']),
                         ('unresolved', 'accepted', ['Small.sumZero']))
        self.assertEqual([(row['name'], row['refuted_by'], row['names_refuted']) for row in model['frontier']],
                         [('Small.root', [], ['Small.sumZero']), ('Small.sumZero', ['Small.notZero'], [])])
        self.assertEqual(model['remaining'], ['Small.root'])
        render(self.instance, model, [])
        view = frontier_view(self.instance)
        self.assertIn('- `Small.root` — odd numbers sum to a square — open; the proof uses `Small.sumZero`, which has '
                      'been disproved\n', view)
        self.assertIn('  - `Small.sumZero` — The empty sum is zero. — disproved by `Small.notZero`\n', view)
        self.assertNotIn('Contested:', view)

    def test_a_concern_annotates_without_changing_standing_and_a_finding_changes_it(self):
        self.half()
        self.event('v1', 'review', comprehensive(concerns=[concern('boundary', 'Small.sumZero', version=2)]))
        model = replay(self.instance)
        element = model['elements']['Small.sumZero']
        self.assertEqual(model['concerns']['v1/boundary']['status'], 'pending')
        self.assertEqual((element['concerns'], element['standing'], element['settled']), (['v1/boundary'], 'accepted', True))
        # The questioned proof is still accepted mathematics: its formalization goes ahead.
        self.assertEqual(model['formalizable'], ['Small.sumZero'])
        render(self.instance, model, [])
        self.assertIn('- v1/boundary on `Small.sumZero`: A boundary case needs checking. (pending); '
                      'comprehensive review pending assignment', frontier_view(self.instance))
        # Only a finding changes standing: it withdraws the confirmation, and what rested on it is recomputed.
        self.event('v2', 'review', comprehensive([finding('The boundary case fails.', concerns=['v1/boundary'],
                                                          version=2, invalidates=['Small.sumZero'])]))
        model = replay(self.instance)
        element = model['elements']['Small.sumZero']
        self.assertEqual((element['standing'], element['settled'], element['verdict']['later_review']),
                         ('not_confirmed', False, 'v2'))
        self.assertEqual([model['findings'][number]['source'] for number in element['findings']], ['v2'])
        self.assertEqual(model['concerns']['v1/boundary']['status'], 'confirmed')
        self.assertEqual(model['concerns']['v1/boundary']['answers']['Small.sumZero'],
                         {'review': 'v2', 'reason': 'The boundary case fails.', 'element': 'Small.sumZero',
                          'version': 2, 'status': 'confirmed'})
        self.assertEqual((model['formalizable'], model['remaining']), ([], ['Small.sumSucc', 'Small.sumZero']))
        # A finding that clears the concern and restores the confirmation closes it.
        self.event('v3', 'review', comprehensive([finding('The boundary case holds on a second reading.', status='cleared',
                                                          concerns=['v1/boundary'], version=2, validates=['Small.sumZero'])]))
        model = replay(self.instance)
        self.assertEqual((model['elements']['Small.sumZero']['standing'], model['concerns']['v1/boundary']['status']),
                         ('accepted', 'cleared'))
        render(self.instance, model, [])
        self.assertNotIn('## Concerns', frontier_view(self.instance))

    def test_a_finding_on_an_element_the_instance_began_with_judges_the_proof_it_began_with(self):
        # No review has judged an element the instance began with. Lean's check of a complete proof stands
        # where review's judgment would; a proof that is written only waits for a review.
        self.instance = initialized(
            self.root, 'began',
            modules={'Small/Known.lean': module_text('\n\n'.join([theorem('knownLean', SUM_ZERO, proof='rfl'),
                                                                  theorem('knownWritten', ': oddSum 1 = 1')]))},
            records={'Small/knownLean.md': record_text('The empty sum is zero.', weight='unit'),
                     'Small/knownWritten.md': record_text('The first odd number is one.', weight='unit',
                                                          proof='The sum has the one term 1.')})
        self.addCleanup(stop_broker, self.instance)
        names = ('Small.knownLean', 'Small.knownWritten')

        def standings():
            elements = replay(self.instance)['elements']
            return tuple(elements[name]['standing'] for name in names)

        elements = replay(self.instance)['elements']
        self.assertEqual([(elements[n]['lean_proof'], elements[n]['written_proof'], elements[n]['verdict']) for n in names],
                         [('complete', False, None), ('sorry', True, None)])
        self.assertEqual(standings(), ('accepted', 'not_confirmed'))
        self.event('v1', 'review', comprehensive([finding('Both arguments skip the case of no terms.',
                                                          version=0, invalidates=list(names))]))
        self.assertEqual(standings(), ('not_confirmed', 'not_confirmed'))
        # Restoring the confirmation restores what the proof stood on before: Lean's check for the complete
        # proof, which stands accepted again, and no acceptance for the written one, which stands held.
        self.event('v2', 'review', comprehensive([finding('The case of no terms is covered after all.', status='cleared',
                                                          version=0, validates=list(names))]))
        self.assertEqual(standings(), ('accepted', 'held'))
        verdict = replay(self.instance)['elements']['Small.knownLean']['verdict']
        self.assertEqual((verdict['correct'], verdict['accepted'], verdict['change'], verdict['later_review']),
                         ('confirmed', True, None, 'v2'))

    def test_a_finding_that_confirms_a_proof_says_whether_the_proof_is_accepted(self):
        # The review of its change did not confirm diagD, so no review asked of it the two questions that decide
        # acceptance. A later review that confirms it answers them in the same finding, as the review of a
        # candidate does, and its reason becomes the reason of the verdict.
        self.ways()

        def verdict(name):
            element = replay(self.instance)['elements'][name]
            return element['standing'], element['verdict']['reason'], element['verdict'].get('later_review')

        self.assertEqual(verdict('Small.diagD'), ('not_confirmed', GAP_REASON, None))
        accepts = 'The addition is carried out in full, and no step of it can be dropped.'
        self.event('v1', 'review', comprehensive([finding(accepts, status='cleared', version=1, validates=['Small.diagD'],
                                                          accepted=True)]))
        self.assertEqual(verdict('Small.diagD'), ('accepted', accepts, 'v1'))
        # The judgment is taken whichever way it goes: said of a proof that stood accepted, it holds that proof back.
        holds = 'Correct; the step for four terms repeats the step for three.'
        self.event('v2', 'review', comprehensive([finding(holds, version=1, validates=['Small.stepE'], accepted=False)]))
        self.assertEqual(verdict('Small.stepE'), ('held', holds, 'v2'))

    def test_a_status_alone_changes_no_standing(self):
        self.half()
        self.event('v1', 'review', comprehensive(concerns=[concern('boundary', 'Small.sumZero', version=2)]))
        self.event('v2', 'review', comprehensive([finding('The boundary case could not be decided.', status='undetermined',
                                                          concerns=['v1/boundary'], proof_versions={'Small.sumZero': 2})]))
        model = replay(self.instance)
        self.assertEqual(model['concerns']['v1/boundary']['status'], 'undetermined')
        self.assertEqual((model['elements']['Small.sumZero']['standing'], model['elements']['Small.sumZero']['settled']),
                         ('accepted', True))

    def test_questions_are_resolved_by_an_accepted_resolution_reopened_by_a_finding_and_merged(self):
        self.questions('qops', [{'id': 'scale', 'statement': 'Why do the methods stall at the same scale?',
                                 'grounds': 'Several approaches stop there.'},
                                {'id': 'block', 'statement': 'What does the common block say about the object?',
                                 'grounds': 'The same obstruction recurs.'}])
        folder = self.candidate(
            understanding={'scale.md': 'The scale is the first place where two squares overlap.\n',
                           'block.md': 'The block has not been explained.\n'},
            resolutions=[{'id': 'answer', 'question': 'scale'}, {'id': 'guess', 'question': 'block'}])
        assessment = self.verdicts(folder)
        assessment['resolutions'][1].update(resolved=False, reason='The account does not say why the block recurs.')
        change, _ = self.publish(folder, assessment, role='explore', question='scale')
        model = replay(self.instance)
        questions = model['questions']
        self.assertEqual({qid: (q['state'], q['resolutions']) for qid, q in questions.items() if qid != 'q0'},
                         {'scale': ('resolved', [change + '/answer']), 'block': ('open', [])})

        published = {path: path.read_bytes() for path in (self.instance / 'knowledge').rglob('*')
                     if path.is_file() and 'changes' in path.parts}
        # An organizer merges two questions that ask the same thing; the merged one keeps what resolved either.
        self.organize(batch=[change], merge_questions=[{'from': 'scale', 'into': 'block', 'reason': 'Both ask about the block.'}])
        model = replay(self.instance)
        self.assertEqual((canonical_question(model, 'scale'), model['question_aliases']), ('block', {'scale': 'block'}))
        self.assertEqual((model['questions']['block']['state'], model['questions']['block']['resolutions']),
                         ('resolved', [change + '/answer']))
        self.assertEqual(model['questions']['scale']['canonical'], 'block')
        render(self.instance, model, [])
        view = (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8')
        # A resolved question takes one line of the list, with what resolved it and its aliases.
        self.assertNotIn('\n## scale\n', view)
        self.assertNotIn('\n## block\n', view)
        self.assertIn(f'\n## Resolved questions\n\n- block — resolved by {change}/answer · aliases: scale\n', view)
        # A finding reopens the question, and stays beside it as a later review.
        self.event('v1', 'review', comprehensive([finding('The overlap is not the cause.', withdraws=[change + '/answer'])]))
        model = replay(self.instance)
        self.assertEqual((model['questions']['block']['state'], model['questions']['block']['resolutions']), ('open', []))
        render(self.instance, model, [])
        self.assertIn('- Later review (confirmed): The overlap is not the cause. — v1',
                      (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8'))
        # Publications are never rewritten, and replaying them gives the same model.
        self.assertEqual({path: path.read_bytes() for path in published}, published)
        self.assertEqual(replay(self.instance), model)


class RefutationTests(RefutedRootCase):
    def test_a_link_must_keep_the_refutation_on_the_representative(self):
        self.formally_refuted()
        proof = 'intro h\n  exact absurd (h 2) (by decide)'
        self.publish(self.candidate(
            modules={'Small/Other.lean': module_text(theorem('other', self.NEGATION, proof=proof))},
            records={'Small/other.md': record_text('A second proof.')}))
        folder = self.candidate(replace={'Small.notRoot': theorem('notRoot', self.NEGATION, proof=proof)},
                                records={'Small/notRoot.md': record_text('Same result.', proves='Small.other')},
                                prepare=False)
        self.assertIn('last refutes link', ' '.join(self.prepare(folder, expect_ok=False)['errors']))
        self.publish(self.candidate(replace={'Small.other': theorem('other', self.NEGATION, proof=proof)},
                                    records={'Small/other.md': record_text('Same result.', proves='Small.notRoot')}))
        self.assertEqual(replay(self.instance)['root_state'], 'formal_refuted')
        # Reverse the grouping while transferring the link in the same proposal.
        self.publish(self.candidate(
            replace={'Small.' + n: theorem(n, self.NEGATION, proof=proof) for n in ('other', 'notRoot')},
            records={'Small/notRoot.md': record_text('Alternative.', proves='Small.other'),
                     'Small/other.md': record_text('Negation.', refutes='Small.root')}))
        model = replay(self.instance)
        self.assertEqual(model['root_state'], 'formal_refuted')
        self.assertEqual(model['elements']['Small.root']['refuted_by'], ['Small.other'])

    def test_a_settled_refutation_of_the_root_refutes_it_informally_then_formally(self):
        self.refuted()
        model = replay(self.instance)
        self.assertTrue(model['pairs']['negation|Small.notRoot|Small.root'])
        self.assertEqual(model['elements']['Small.notRoot']['refutes'], 'Small.root')
        self.assertEqual((model['root_state'], root_solved(model), model['contested']), ('informal_refuted', False, []))
        self.assertEqual(model['questions']['q0']['state'], 'open')
        self.formally_refuted()
        model = replay(self.instance)
        settlement = {'state': 'formal_refuted', 'proofs': ['Small.notRoot']}
        self.assertEqual((model['root_state'], root_solved(model), root_settlement(model)),
                         ('formal_refuted', True, settlement))
        self.assertEqual((model['questions']['q0']['state'], model['questions']['q0']['root_settlement']),
                         ('resolved', settlement))
        # A refutation whose confirmation is withdrawn refutes nothing.
        self.event('v1', 'review', comprehensive([finding('The sum of the first two is four.',
                                                          version=2, invalidates=['Small.notRoot'])]))
        self.assertEqual(replay(self.instance)['root_state'], 'unresolved')

    def test_a_settled_informal_refutation_of_the_root_is_sent_for_its_formal_proof(self):
        # The obligation to prove formally is unchanged (design record, section 5), and the instance is
        # complete on a formal refutation as on a formal proof. A settled refutation of the root that has
        # no formal proof is therefore work for a formalizer, as a settled proof of the root is.
        self.refuted()
        self.assertEqual(replay(self.instance)['formalizable'], ['Small.notRoot'])

    def test_a_negation_settled_through_another_declaration_refutes_the_root(self):
        # The declaration that carries the negation has no proof of its own. A second declaration with the
        # same statement, marked as another proof of it, is complete in Lean and accepted. The negation is
        # then settled, and the root is refuted through the declaration that holds the proof.
        folder = self.candidate(
            modules={'Small/Against.lean': module_text(theorem('notRoot', self.NEGATION))},
            records={'Small/notRoot.md': record_text('Some initial sum of odd numbers is not a square.', weight='unit',
                                                     refutes='Small.root')})
        self.publish(folder)
        model = replay(self.instance)
        self.assertEqual((model['elements']['Small.notRoot']['standing'], model['root_state']), ('no_proof', 'unresolved'))
        folder = self.candidate(
            modules={'Small/AgainstAlt.lean': module_text(
                theorem('notRootAlt', self.NEGATION, proof='intro h\n  exact absurd (h 2) (by decide)'), imports=('Small.Against',))},
            records={'Small/notRootAlt.md': record_text('The same negation, proved from the second value.', weight='unit',
                                                        proves='Small.notRoot')})
        self.publish(folder)
        model = replay(self.instance)
        elements = model['elements']
        self.assertEqual(elements['Small.notRootAlt']['statement_of'], 'Small.notRoot')
        self.assertEqual((elements['Small.notRoot']['standing'], elements['Small.notRoot']['statement_settled']), ('no_proof', True))
        self.assertEqual(elements['Small.root']['refuted_by'], ['Small.notRoot'])
        settlement = {'state': 'formal_refuted', 'proofs': ['Small.notRootAlt']}
        self.assertEqual((model['root_state'], root_solved(model), root_settlement(model)), ('formal_refuted', True, settlement))
        self.assertEqual((model['remaining'], model['formalizable'], model['contested']), ([], [], []))
        # A proof of the root beside it makes the pair contested, as when the negation's own declaration holds the proof.
        self.replace_proof('Small.root', self.root_text(), 'By induction on $n$, comparing consecutive squares.')
        model = replay(self.instance)
        self.assertEqual((model['root_state'], model['contested']), ('contested', ['Small.root']))

    def test_a_root_with_settled_proofs_of_itself_and_of_its_negation_is_contested(self):
        self.contested()
        model = replay(self.instance)
        self.assertEqual((model['root_state'], model['contested']), ('contested', ['Small.root']))
        for name in ('Small.root', 'Small.notRoot'):
            element = model['elements'][name]
            self.assertEqual((element['contested'], element['statement_settled'], element['statement_formal']),
                             (True, False, False), name)
        self.assertEqual((model['remaining'], model['formalizable']), ([], []))
        # A contested root is not a solved one, although its refutation is formal, and it does not close q0.
        self.assertEqual((root_solved(model), root_settlement(model), model['questions']['q0']['state']),
                         (False, None, 'open'))
        view = frontier_view(self.instance)
        self.assertIn('State: contested: both it and its negation have been proved', view)
        self.assertIn('- `Small.root` — odd numbers sum to a square — contested: both it and its negation have been '
                      'proved; both sides excluded from settlement\n', view)
        self.assertIn('Until review resolves the conflict, neither side can serve as a premise for settlement. '
                      'Affected statements: `Small.root`.', view)


class FrontierTests(ScenarioCase):
    def test_at_the_start_the_frontier_is_the_root_alone_without_a_proof(self):
        model = replay(self.instance)
        self.assertEqual([(row['name'], row['kind'], row['depth'], row['standing']) for row in model['frontier']],
                         [('Small.root', 'statement', 0, 'no_proof')])
        self.assertEqual(model['remaining'], ['Small.root'])

    def test_the_frontier_descends_from_the_root_through_every_proof_and_opens_what_is_not_settled(self):
        self.ways()
        model = replay(self.instance)
        rows = [(row['name'].removeprefix('Small.'), row['kind'], row['depth'], row['standing']) for row in model['frontier']]
        self.assertEqual(rows, [
            ('root', 'statement', 0, 'accepted'),      # opened: its own proof is accepted and rests on unsettled statements
            ('colA', 'statement', 1, 'held'),
            ('leafH', 'statement', 2, 'no_proof'),     # what the held proof names lies beneath it
            ('monoB', 'statement', 1, 'no_proof'),     # reached through stepE, an accepted step, which is passed through
            ('monoBAlt', 'proof', 2, 'not_confirmed'),  # every proof of a statement is shown, whatever its state
            ('leafH', 'repeat', 3, 'no_proof'),
            ('rootAlt', 'proof', 1, 'held'),           # the second way of proving the root
            ('colA', 'repeat', 2, 'held'),             # shown again where another proof names it, and not opened twice
            ('diagD', 'statement', 2, 'not_confirmed'),
            ('stepF', 'statement', 3, 'no_proof'),     # a step that is itself work that remains is shown
        ])
        names = [row[0] for row in rows]
        # unitG is settled and is not opened; stepE is passed through; nothing the root rests on names strayS.
        self.assertFalse({'unitG', 'stepE', 'strayS'} & set(names))
        self.assertEqual(names.count('leafH'), 2)
        self.assertEqual([row for row in rows if row[0] == 'leafH' and row[1] == 'statement'], [('leafH', 'statement', 2, 'no_proof')])
        # The reasons of review stand beside the proofs that remain work; the approaches tried are counted.
        by_name = {row['name']: row for row in model['frontier'] if row['kind'] != 'repeat'}
        self.assertEqual((by_name['Small.colA']['reason'], by_name['Small.diagD']['reason'], by_name['Small.root']['reason']),
                         (HELD_REASON, GAP_REASON, None))
        self.assertEqual((by_name['Small.monoB']['approaches'], by_name['Small.colA']['approaches']), (1, 0))
        self.assertEqual((by_name['Small.stepF']['weight'], by_name['Small.colA']['short']), ('step', 'Col'))

    def test_the_work_that_remains_is_what_the_frontier_shows_without_an_accepted_proof(self):
        self.ways()
        model = replay(self.instance)
        self.assertEqual(model['remaining'], ['Small.colA', 'Small.diagD', 'Small.leafH', 'Small.monoB',
                                              'Small.monoBAlt', 'Small.rootAlt', 'Small.stepF'])
        # The root rests on more than the frontier shows as remaining, and on nothing that no proof of it names.
        self.assertEqual(rests_on(model, 'Small.root'),
                         {'Small.' + n for n in ('root', 'colA', 'leafH', 'stepE', 'monoB', 'unitG', 'diagD', 'stepF')})

    def test_a_settled_part_is_not_opened_and_the_root_is_settled_when_every_part_is(self):
        self.split()
        model = replay(self.instance)
        self.assertEqual([(row['name'], row['depth'], row['standing']) for row in model['frontier']],
                         [('Small.root', 0, 'accepted'), ('Small.sumSucc', 1, 'no_proof'), ('Small.sumZero', 1, 'no_proof')])
        self.assertEqual((model['remaining'], model['root_state']), (['Small.sumSucc', 'Small.sumZero'], 'unresolved'))
        self.half()
        model = replay(self.instance)
        self.assertEqual([(row['name'], row['depth'], row['standing']) for row in model['frontier']],
                         [('Small.root', 0, 'accepted'), ('Small.sumSucc', 1, 'no_proof')])
        self.assertEqual((model['remaining'], model['root_state']), (['Small.sumSucc'], 'unresolved'))
        self.proved()
        model = replay(self.instance)
        self.assertEqual([(row['name'], row['settled']) for row in model['frontier']], [('Small.root', True)])
        self.assertEqual((model['remaining'], model['root_state']), ([], 'informal_proved'))

    def test_a_settled_root_does_not_open_a_second_proof_that_is_not_accepted(self):
        self.direct()
        folder = self.candidate(
            modules={'Small/Second.lean': module_text('\n\n'.join([
                theorem('sideL', ': oddSum 1 = 1'), theorem('rootAlt', ROOT_STATEMENTS[self.root_variant], uses=['sideL'])]))},
            records={'Small/sideL.md': record_text('The first odd number is one.', weight='unit'),
                     'Small/rootAlt.md': record_text('The root by another argument.', weight='unit',
                                                     proof='From the first odd number.', proves='Small.root')})
        self.publish(folder, self.verdicts(folder, **{'Small.rootAlt': {
            'correct': 'not_confirmed', 'accepted': False, 'reason': GAP_REASON}}))
        model = replay(self.instance)
        self.assertTrue(model['elements']['Small.root']['settled'])
        # Nothing remains for a settled root: neither its unconfirmed second proof nor what that proof names.
        self.assertEqual(model['remaining'], [])


class FormalizableTests(ScenarioCase):
    def test_a_proof_is_formalized_once_what_it_names_has_formal_proofs(self):
        self.proved()
        self.assertEqual(replay(self.instance)['formalizable'], ['Small.sumSucc', 'Small.sumZero'])
        folder = self.candidate(replace={'Small.sumZero': theorem('sumZero', SUM_ZERO, proof='rfl')})
        self.publish(folder)
        # sumZero has its formal proof; the root still waits for the other statement its proof names.
        self.assertEqual(replay(self.instance)['formalizable'], ['Small.sumSucc'])
        folder = self.candidate(replace={'Small.sumSucc': theorem('sumSucc', SUM_SUCC, proof='rfl')})
        self.publish(folder)
        self.assertEqual(replay(self.instance)['formalizable'], ['Small.root'])
        self.formal()
        self.assertEqual(replay(self.instance)['formalizable'], [])

    def test_a_complete_lean_proof_that_names_an_open_declaration_is_formalized_once_what_it_names_is_formal(self):
        # The root's own Lean text is complete, but it names sumZero and sumSucc, whose declarations end in sorry,
        # so the root is not formal. Each of the two statements comes to have a formal proof under another
        # declaration; the declarations the root names keep their open Lean proofs.
        self.proved()
        self.replace_proof('Small.root', self.root_formal(uses=['sumZero', 'sumSucc']),
                           'By induction on $n$, from the empty sum and the passage from $n$ to $n + 1$.')
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['lean_proof'], root['formal'], root['settled']), ('complete', False, True))
        self.assertEqual(model['formalizable'], ['Small.sumSucc', 'Small.sumZero'])

        def formal_alternative(name, statement, target):
            folder = self.candidate(
                modules={f'Small/{name}.lean': module_text(theorem(name, statement, proof='rfl'))},
                records={f'Small/{name}.md': record_text('The same statement, proved in Lean.', weight='unit',
                                                         proves=target)})
            self.publish(folder)

        formal_alternative('sumZeroAlt', SUM_ZERO, 'Small.sumZero')
        model = replay(self.instance)
        self.assertEqual((model['elements']['Small.sumZero']['lean_proof'], model['elements']['Small.sumZero']['statement_formal']),
                         ('sorry', True))
        # The root still names a statement without a formal proof, and waits.
        self.assertEqual(model['formalizable'], ['Small.sumSucc'])
        formal_alternative('sumSuccAlt', SUM_SUCC, 'Small.sumSucc')
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['lean_proof'], root['axioms'], root['formal']), ('complete', ['sorryAx'], False))
        self.assertTrue(all(model['elements'][name]['statement_formal'] for name in ('Small.sumZero', 'Small.sumSucc')))
        self.assertEqual(model['formalizable'], ['Small.root'])

    def test_one_proof_per_statement_is_formalized_the_statements_own_declaration_first(self):
        self.direct()
        publish_second_proof(self)
        model = replay(self.instance)
        self.assertTrue(model['elements']['Small.root']['settled'] and model['elements']['Small.rootAlt']['settled'])
        self.assertEqual(model['formalizable'], ['Small.root'])
        # When the statement is settled through the other proof alone, that proof is the one to formalize.
        self.event('v1', 'review', comprehensive([finding('The induction step fails.',
                                                          version=1, invalidates=['Small.root'])]))
        self.assertEqual(replay(self.instance)['formalizable'], ['Small.rootAlt'])


class CoordinationTests(ScenarioCase):
    def runner(self):
        return Runner(self.instance, self.skill)

    def pipeline(self, runner, sid):
        return runner.state['jobs'][runner.state['sessions'][sid]['job']]['pipeline']

    def test_a_description_is_kept_in_the_declaration_and_a_new_one_replaces_it(self):
        runner = self.runner()
        a = self.session(runner, 'sa')
        first = describe(a, 'Small.root', objective='Prove the root.', investigation='An induction on n.')
        self.assertEqual((first['described'], first['work']['objective'], first['work']['elements']),
                         (True, 'Prove the root.', ['Small.root']))
        # The investigation moves on, and the elements it names change: the description written last stands.
        second = describe(a, 'Small.oddSum', 'Small.root', 'Small.root', objective='  Prove the root.  ',
                          investigation='Unfold oddSum and telescope.')
        held = read_json(a / 'declaration.json')
        self.assertEqual(held['work'], second['work'])
        self.assertEqual((held['work']['objective'], held['work']['investigation'], held['work']['elements']),
                         ('Prove the root.', 'Unfold oddSum and telescope.', ['Small.oddSum', 'Small.root']))
        [row] = board(self.instance)
        self.assertEqual((row['work'], row['elements'], row['element']),
                         ({**second['work'], 'session': 'sa'}, ['Small.oddSum', 'Small.root'], None))
        # Posting a description commits the task to reporting research.
        write_json(a / 'output/outcome.json', {'disposition': 'no_research'})
        with self.assertRaisesRegex(ValueError, 'already has a work description'):
            no_research_outcome(a, 'attempt')

    def test_several_tasks_describe_work_on_the_same_objective_and_nothing_refuses_any_of_them(self):
        # No element is held: two attempts pursue the same statement, a third the same objective under a
        # declaration that is another proof of it, and none of them is refused or holds the others back. Whether
        # one would reproduce another's mathematics is the judgment of the sessions that read the board.
        self.ways()
        runner = self.runner()
        a, b, c = (self.session(runner, sid) for sid in ('sa', 'sb', 'sc'))
        for folder, element, investigation in ((a, 'Small.monoB', 'Add the terms one at a time.'),
                                               (b, 'Small.monoB', 'Compare with the square directly.'),
                                               (c, 'Small.monoBAlt', 'Repair the addition in the other proof.')):
            self.assertTrue(describe(folder, element, objective='Prove Mono.', investigation=investigation)['described'])
        rows = {row['session']: row for row in board(self.instance)}
        self.assertEqual({sid: (row['work']['objective'], row['elements']) for sid, row in rows.items()},
                         {'sa': ('Prove Mono.', ['Small.monoB']), 'sb': ('Prove Mono.', ['Small.monoB']),
                          'sc': ('Prove Mono.', ['Small.monoBAlt'])})
        # A settled statement and a definition can be named as well: a description points at the canon.
        self.assertTrue(describe(a, 'Small.unitG', 'Small.oddSum', objective='Prove Mono.')['described'])
        # The runner launches another attempt on the same work that remains: what the descriptions name holds
        # nothing back (Runner.dispatch_pending, Runner.schedule_research).
        self.assertTrue(runner.attempt_dispatch_ready())
        runner.settings['max_sessions'] = 8  # the three sessions above leave room for another
        key = runner.producer('attempt')
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(runner.state['jobs'][key]['status'], 'running')

    def test_the_board_shows_the_description_written_last_by_a_session_of_the_pipeline(self):
        runner = self.runner()
        a = self.session(runner, 'sa')
        describe(a, 'Small.root', objective='Prove the root.', investigation='An induction on n.')
        pipeline = self.pipeline(runner, 'sa')
        # Its peer has written none: the board shows the producer's, and the peer is given it in its assignment.
        peer = self.peer_session(runner, 'sa', 'speer')
        self.assertEqual(board(self.instance)[0]['work']['session'], 'sa')
        self.assertEqual(runner.task_work(runner.state['pipelines'][pipeline]),
                         {'objective': 'Prove the root.', 'investigation': 'An induction on n.',
                          'elements': ['Small.root'], 'session': 'sa'})
        # The peer develops the work and describes it: its description is the pipeline's from then on, also
        # after the peer failed and another took its place.
        with patch('coordination.time.time', return_value=1):
            describe(peer, 'Small.root', 'Small.oddSum', objective='Prove the root.', investigation='The peer telescopes.')
        self.assertEqual((board(self.instance)[0]['work']['session'], board(self.instance)[0]['elements']),
                         ('speer', ['Small.oddSum', 'Small.root']))
        runner.state['pipelines'][pipeline].update(peer='slater', previous_peers=['speer'])
        runner.save()
        self.assertEqual(board(self.instance)[0]['work']['investigation'], 'The peer telescopes.')
        runner.state['pipelines'][pipeline]['stage'] = 'done'
        runner.save()
        self.assertEqual(board(self.instance), [])

    def test_a_description_names_only_elements_of_the_canon_and_leaves_one_that_left_it(self):
        runner = self.runner()
        a = self.session(runner, 'sa')
        with self.assertRaisesRegex(ValueError, r'not elements of the canon: Small\.absent, Small\.other\.'):
            describe(a, 'Small.root', 'Small.absent', 'Small.other')
        self.assertFalse((a / 'declaration.json').exists())
        describe(a, 'Small.root')
        # An organizer can retire a declaration that a description names; the board leaves it out.
        held = read_json(a / 'declaration.json')
        held['work']['elements'].append('Small.retired')
        write_json(a / 'declaration.json', held)
        self.assertEqual(board(self.instance)[0]['elements'], ['Small.root'])

    def test_the_command_refuses_only_what_is_no_description(self):
        runner = self.runner()
        a = self.session(runner, 'sa')
        request = a / 'request.json'
        right = {'objective': 'Prove the root.', 'investigation': 'An induction on n.', 'elements': []}
        fields = 'The board description must be a JSON object with exactly three fields'
        for refusal, wrong in ((fields, [right]), (fields, {k: v for k, v in right.items() if k != 'elements'}),
                               (fields, {**right, 'whole': True}),
                               ('Give "objective" as a nonempty string', {**right, 'objective': ' '}),
                               ('Give "investigation" as a nonempty string', {**right, 'investigation': 3}),
                               ('Give "elements" as a list of full Lean names', {**right, 'elements': 'Small.root'}),
                               ('Give "elements" as a list of full Lean names', {**right, 'elements': [None]})):
            write_json(request, wrong)
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, refusal):
                coordination_work(a, request)
        # A file that is not JSON is refused by its path, where the parser's own sentence names no file.
        request.write_text('{"objective": tru', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, r'request\.json is not UTF-8 JSON: Expecting'):
            coordination_work(a, request)
        with self.assertRaisesRegex(ValueError, 'is not a file'):
            coordination_work(a, a / 'missing.json')
        self.assertFalse((a / 'declaration.json').exists())
        # An explorer occupies a question instead, and the other roles describe no work.
        write_json(request, right)
        for role in ('explore', 'formalizer', 'review', 'organizer'):
            other = self.reader('s' + role, role)
            with self.subTest(role=role), self.assertRaisesRegex(ValueError, 'only attempts and peers'):
                coordination_work(other, request)
        self.assertTrue(coordination_work(a, request)['described'])

    def test_coordination_commands_answer_through_the_command_line_with_the_documented_exit_codes(self):
        # Attempts and peers reach these commands only through the argv in input.json.
        runner = self.runner()
        a = self.session(runner, 'sa')
        request = a / 'work.json'
        write_json(request, {'objective': 'Prove the root.', 'investigation': 'An induction on n.',
                             'elements': ['Small.missing']})

        run = self.coordination

        code, answer = run('work', str(a), '--file', str(request))
        self.assertEqual(code, 1)
        self.assertIn('not elements of the canon: Small.missing', answer['error'])
        write_json(request, {'objective': 'Prove the root.', 'investigation': 'An induction on n.',
                             'elements': ['Small.root']})
        code, answer = run('work', str(a), '--file', str(request))
        self.assertEqual((code, answer['described'], answer['work']['elements']), (0, True, ['Small.root']))
        code, answer = run('updates', str(a))
        self.assertEqual((code, answer['root_state'], answer['board'][0]['work']['objective']),
                         (0, 'unresolved', 'Prove the root.'))
        # The element commands are gone.
        for gone in ('lease', 'wait', 'release', 'section'):
            with self.subTest(command=gone), patch('sys.argv', ['coordination.py', gone, str(a), 'Small.root']), \
                    patch('sys.stderr'), self.assertRaises(SystemExit):
                coordination_main()
        # A command that still finds the coordination lock held when its wait for it ends answers in the same
        # form. Another command holds the lock here, and only the length of the wait is cut, to nothing.
        with claims_lock(self.instance), patch('coordination.CLAIM_LOCK_SECONDS', 0):
            code, answer = run('updates', str(a))
        self.assertEqual((code, answer), (1, {'error': 'another coordination change is still in progress; '
                                                       'run the command again'}))

    def test_a_description_carried_over_to_the_session_that_continues_the_task_stays_the_tasks(self):
        runner = self.runner()
        a = self.session(runner, 'sa')
        describe(a, 'Small.root', investigation='The first half of an induction.')
        job = runner.state['jobs'][runner.state['sessions']['sa']['job']]
        authorize(a, {'maximum': 3, 'resumptions': 0, 'request': None}, 'worker', 'handed_over',
                  'The conversation is nearly full; the task goes on in a new session.')
        runner.state['sessions']['sa'].update(exit_code=0, retained=True, retention={'cli_activity': True})
        runner.finish('sa', runner.state['sessions']['sa'])
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(job['id']))
        later = job['session']
        self.assertEqual(read_json(runner.session_dir(later) / 'declaration.json'), read_json(a / 'declaration.json'))
        [row] = board(self.instance)
        self.assertEqual((row['session'], row['work']['session'], row['work']['investigation']),
                         (later, later, 'The first half of an induction.'))
        render(self.instance, runner.model, [row])
        visible = (self.instance / 'knowledge/board.md').read_text(encoding='utf-8')
        self.assertIn(f'  Description source: session folder {later}\n  Objective: Settle the root.', visible)
        self.assertIn('  Investigation: The first half of an induction.', visible)
        self.assertNotIn(f'as {later} described it', visible)
        # The successor can replace the inherited description with its own.
        describe(runner.session_dir(later), 'Small.root', objective='Prove the induction step.')
        runner.refresh()
        updated = (self.instance / 'knowledge/board.md').read_text(encoding='utf-8')
        self.assertIn(f'  Description source: session folder {later}\n  Objective: Prove the induction step.', updated)
        self.assertNotIn('Settle the root.', updated)

    def test_messages_reach_the_recipient_inbox_and_its_updates(self):
        runner = self.runner()
        sender, recipient = (self.session(runner, sid) for sid in ('ssender', 'srecipient'))
        note = sender / 'note.md'
        # A message file can begin with a byte order mark, as Windows PowerShell writes UTF-8; it is no part of the text.
        note.write_text('Our arguments meet at n = 7; I leave that case to you.', encoding='utf-8-sig')
        delivered = Path(message(sender, 'srecipient', note)['delivered'])
        self.assertEqual(delivered.resolve().parent, (recipient / 'inbox').resolve())
        with self.assertRaisesRegex(ValueError, 'unknown recipient'):
            message(sender, 'snobody', note)
        (sender / 'blank.md').write_text(' \n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'empty coordination message'):
            message(sender, 'srecipient', sender / 'blank.md')
        # A publication leaves a notice in every running session's inbox; it names no sender.
        runner.notify({'id': 'c9', 'kind': 'change', 'sequence': 1})
        runner.notify({'id': 'c1', 'kind': 'review', 'sequence': 2})
        # updates returns an inbox in the order of arrival. The names of the files say nothing of it: a message
        # has a random one, and here the later notice has the earlier name. The files are given times a second
        # apart, as files that arrived a second apart have them, so the test waits for nothing.
        start = time.time()
        arrived = {delivered.name: start, 'c9.json': start + 1, 'c1.json': start + 2}
        for folder in (recipient, sender):
            for path in (folder / 'inbox').iterdir():
                os.utime(path, (arrived[path.name], arrived[path.name]))
        received = updates(recipient)['messages']
        self.assertEqual([m.get('from') or m.get('event') for m in received], ['ssender', 'c9', 'c1'])
        self.assertEqual(received[0]['text'], 'Our arguments meet at n = 7; I leave that case to you.')
        self.assertEqual([(m['event'], m['kind'], m['revision']) for m in updates(sender)['messages']],
                         [('c9', 'change', 1), ('c1', 'review', 2)])

    def test_a_message_to_a_session_that_held_the_work_before_reaches_the_session_that_holds_it_now(self):
        # A successor may inherit the producer's description under its own session ID. An earlier
        # peer's description keeps that peer's ID until updated. A message addressed to a previous
        # session reaches the successor and then the peer through updates, with its original address.
        runner = self.runner()
        sender, producer = (self.session(runner, sid) for sid in ('ssender', 'sproducer'))
        note = sender / 'note.md'
        note.write_text('Our arguments meet at n = 7; I leave that case to you.', encoding='utf-8')
        message(sender, 'sproducer', note)
        # The notice of a publication told the producer that the canon had changed. It is not passed on.
        runner.notify({'id': 'c1', 'kind': 'change', 'sequence': 1})
        own = updates(producer)['messages']
        self.assertCountEqual([m.get('from') or m.get('event') for m in own], ['ssender', 'c1'])
        self.assertFalse([m for m in own if 'to' in m])
        passed_on = [('ssender', 'sproducer', 'Our arguments meet at n = 7; I leave that case to you.')]
        job = runner.state['jobs'][runner.state['sessions']['sproducer']['job']]
        runner.hand_over(job, runner.state['sessions']['sproducer'])
        later = runner.session_dir('slater')
        later.mkdir()
        write_json(later / 'input.json', {'instance': str(self.instance), 'session': 'slater', 'role': 'attempt',
                                          'pipeline': job['pipeline'], 'task': job['task'], 'user_inputs': []})
        runner.state['pipelines'][job['pipeline']]['producer'] = 'slater'
        runner.state['sessions']['slater'] = session_record('slater', 'attempt', job['id'])
        job.update(status='running', session='slater')
        runner.save()
        self.assertEqual([(m['from'], m['to'], m['text']) for m in updates(later)['messages']], passed_on)
        peer = self.peer_session(runner, 'slater', 'speer')
        self.assertEqual([(m['from'], m['to'], m['text']) for m in updates(peer)['messages']], passed_on)
        # A session of another pipeline is given nothing of it.
        self.assertEqual([m.get('from') or m.get('event') for m in updates(sender)['messages']], ['c1'])

    def test_updates_report_the_board_the_questions_and_the_work_that_remains(self):
        self.split()
        self.event('v1', 'review', comprehensive(concerns=[concern('gap', 'Small.sumTwo', version=1)]))
        runner = self.runner()
        a, b = (self.session(runner, sid) for sid in ('sa', 'sb'))
        describe(a, 'Small.sumZero', objective='Prove the empty sum is zero.', investigation='Unfold the definition.')
        runner.populate()
        peer = self.peer_session(runner, 'sa', 'speer')
        seen = updates(b)
        self.assertEqual((seen['revision'], seen['root_state']), (runner.model['sequence'], 'unresolved'))
        rows = {row['session']: row for row in seen['board']}
        self.assertEqual((rows['sa']['role'], rows['sa']['stage'], rows['sa']['elements'], rows['sa']['question']),
                         ('attempt', 'peer', ['Small.sumZero'], None))
        work = rows['sa']['work']
        self.assertEqual((work['objective'], work['investigation'], work['elements'], work['session']),
                         ('Prove the empty sum is zero.', 'Unfold the definition.', ['Small.sumZero'], 'sa'))
        self.assertEqual((rows['sb']['stage'], rows['sb']['elements'], rows['sb']['work']), ('producing', [], None))
        self.assertNotIn('leases', seen)
        self.assertEqual(seen['questions'], [{'id': 'q0', 'state': 'open', 'occupied_by': [], 'free': True}])
        self.assertEqual({cid: (c['targets'], c['status']) for cid, c in seen['concerns'].items()},
                         {'v1/gap': (['Small.sumTwo'], 'pending')})
        self.assertEqual([(r['status'], r['task']['concerns']) for r in seen['comprehensive_reviews']],
                         [('pending', ['v1/gap'])])
        # An attempt receives the token of what it saw: the elements that remain and the work under way.
        snapshot = read_json(b / 'availability' / (seen['availability_snapshot'] + '.json'))
        self.assertEqual(snapshot, {'epoch': 0, 'remaining': ['Small.sumSucc', 'Small.sumZero'], 'work': {
            self.pipeline(runner, 'sa'): {'objective': 'Prove the empty sum is zero.', 'by': 'sa'}}})
        self.assertEqual(updates(b)['availability_snapshot'], seen['availability_snapshot'])
        # Only attempts judge whether worthwhile nonduplicative work remains; a peer receives no token.
        self.assertIsNone(updates(peer)['availability_snapshot'])
        self.assertFalse((peer / 'availability').exists())


_SCHEDULED = None  # the instance that RunnerTests starts from


class RunnerTests(ScenarioCase):
    def starting_instance(self):
        """Use installed timing and capacity with two fixture models so retries can switch providers."""
        global _SCHEDULED
        if _SCHEDULED is None:
            kept, installed = kept_copy(super().starting_instance(), 'do-math-scheduled-'), defaults()
            config = read_json(kept / 'settings.json')
            for key in ('max_sessions', 'explore_every', 'organizer_every_records', 'launch_interval',
                        'retry_seconds', 'retry_max_seconds'):
                config[key] = installed[key]
            config['roles'] = {role: list(reversed(config['models'])) for role in ('peer', 'review')}
            write_json(kept / 'settings.json', config)
            _SCHEDULED = kept
        return _SCHEDULED

    def runner(self):
        return Runner(self.instance, self.skill)

    def ended(self, runner, role, exit_code=42):
        """A producing session that has ended with retained research material, at the limit of its resumptions.

        The host records how a session ended in end-check.json (ending.supervise), and the runner reads the basis
        of that end there (Runner.finish). On the basis written here, `resumption_limit`, the work that the
        session left goes to a peer. A test of a session that was cut off puts that end in the place of this one
        (cut_off): the task of such a session goes on in a new session, unless the session had finished before it
        was cut off (runner.finished_before_reconsideration)."""
        sid = 's' + role
        folder = self.session(runner, sid, role)  # as dispatch leaves it; the rest is what the CLI that ended left
        (folder / 'cli.stdout.jsonl').write_text(json.dumps(
            {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'A retained observation.'}}), encoding='utf-8')
        (folder / 'cli.stderr.log').write_text('', encoding='utf-8')
        (folder / 'work/notes.md').write_text('An unfinished mathematical argument.', encoding='utf-8')
        authorize(folder, {'maximum': 0, 'resumptions': 0, 'request': None}, 'runner', 'resumption_limit',
                  'The configured maximum of resumptions has been reached without a valid end decision of the session.')
        session = runner.state['sessions'][sid]
        session.update(started_at=1, exit_code=exit_code)
        runner.save()
        return sid, session, runner.state['jobs'][session['job']]

    def launched(self, runner, role):
        return [sid for sid, s in runner.active() if s['role'] == role]

    # -- retries, blocks and refusals ------------------------------------------------------------------

    def test_invalid_processing_output_delays_only_its_job(self):
        runner = self.runner()
        key = runner.enqueue('organizer', {'batch': []})
        sid = 'sbadoutput'
        folder = runner.session_dir(sid)
        (folder / 'output').mkdir(parents=True)
        (folder / 'work').mkdir()
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid,
                                           'role': 'organizer', 'task': {'batch': []}})
        (folder / 'cli.stdout.jsonl').write_text(json.dumps(
            {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Organization attempted.'}}), encoding='utf-8')
        (folder / 'cli.stderr.log').write_text('', encoding='utf-8')
        session = session_record(sid, 'organizer', key, started_at=900, exit_code=0)
        runner.state['sessions'][sid] = session
        job = runner.state['jobs'][key]
        job.update(status='running', session=sid)
        runner.save()
        # The actual output checker rejects the missing organization.json.
        with patch('runner.time.time', return_value=1000):
            runner.finish(sid, session)
        self.assertEqual(job['status'], 'pending')
        self.assertEqual(job['not_before'], 1060)
        self.assertIn('organization.json', job['last_error'])
        self.assertEqual(runner.state['blocks'], {})
        self.assertEqual(runner.selection('attempt')['model'], 'codex/gpt-6.1-sol')
        self.assertEqual(job['task']['previous_partial_sessions'], [str(folder)])
        # The organizer that takes its place is told why, in the words of the job's error.
        self.assertEqual(job['task']['previous_error'], job['last_error'])

    def test_successful_post_backoff_launch_resets_availability_history(self):
        runner = self.runner()
        sid, session, _ = self.ended(runner, 'attempt', exit_code=0)
        session['started_at'] = 1001
        for key in ('provider:codex', 'model:codex/gpt-6.1-sol'):
            runner.state['blocks'][key] = {'until': 1000, 'attempts': 5, 'source': 'backoff'}
        with patch('runner.time.time', return_value=1002):
            runner.finish(sid, session)
        self.assertEqual(runner.state['blocks'], {})
        self.assertEqual(self.runner().state['blocks'], {})

        later, limited, _ = self.ended(runner, 'explore', exit_code=0)
        limited['started_at'] = 2001
        (runner.session_dir(later) / 'cli.stdout.jsonl').write_text(json.dumps(
            {'type': 'error', 'message': "You've hit your usage limit. Try again later."}), encoding='utf-8')
        with patch('runner.time.time', return_value=2002):
            runner.finish(later, limited)
        block = runner.state['blocks']['provider:codex']
        self.assertEqual(block['attempts'], 1)
        self.assertEqual(block['until'], 2062)

    def test_old_inflight_success_does_not_erase_newer_availability_blocks(self):
        runner = self.runner()
        sid, session, _ = self.ended(runner, 'attempt', exit_code=0)
        session['started_at'] = 1000
        expected = {
            'provider:codex': {'until': 2000, 'attempts': 5, 'source': 'backoff'},
            'model:codex/gpt-6.1-sol': {'until': 4000, 'attempts': 2, 'source': 'backoff'},
        }
        runner.state['blocks'].update({key: dict(value) for key, value in expected.items()})
        with patch('runner.time.time', return_value=3000):
            runner.finish(sid, session)
        self.assertEqual(runner.state['blocks'], expected)

    def test_sessions_refused_in_flight_together_count_once_and_a_refusal_after_the_wait_counts_again(self):
        # One refusal by a provider meets every session that is in flight on the model. The wait doubles with
        # each failure that follows a wait (Runner.backoff), so the refusal of a session that was launched
        # before the block was set leaves the count as it is, and the refusal of one launched after the wait
        # had passed raises it.
        runner = self.runner()
        capacity = json.dumps({'type': 'error', 'message': 'Selected model is at capacity'})

        def refused(role, started, now):
            sid, session, _ = self.ended(runner, role)
            session['started_at'] = started
            with (runner.session_dir(sid) / 'cli.stdout.jsonl').open('a', encoding='utf-8') as stream:
                stream.write('\n' + capacity + '\n')
            with patch('runner.time.time', return_value=now):
                runner.finish(sid, session)
            block = runner.state['blocks']['model:codex/gpt-6.1-sol']
            return block['attempts'], block['until']

        self.assertEqual(refused('attempt', 1000, 2000), (1, 2060))
        self.assertEqual(refused('explore', 1500, 2010), (1, 2070))  # in flight when the block was set
        self.assertEqual(refused('formalizer', 2070, 2100), (2, 2220))  # launched once the wait had passed

    def test_a_session_whose_host_has_ended_is_collected_only_once_its_cli_has_ended_too(self):
        # The runner takes the identity of a session's CLI from the receipt that the host writes when it starts
        # a turn (process.json), and it collects the session once the host and that CLI have both ended
        # (operator/recovery.md). A host can end while the CLI it
        # started still runs, as where the session is not contained. That CLI still writes the session's
        # files, so the session waits. The CLI of the receipt is first this test's own process, which is
        # alive, and then a process that is gone.
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt', exit_code=None)
        folder = runner.session_dir(sid)
        (folder / 'GO').write_bytes(b'go\n')  # the gate that dispatch opened
        # What a host that ends inside a turn leaves, in the place of the end that `ended` recorded: its record
        # of the session, in which no end is authorized, and no exit.json, so the runner knows no exit code.
        write_json(folder / 'end-check.json', {'status': 'running', 'maximum': 3, 'resumptions': 0,
                                               'conversation_id': None, 'request': None, 'authorization': None})

        def receipt(process):
            write_json(folder / 'process.json', {'process': process, 'pid': process['pid'], 'started_at': 2})

        receipt(runner.identity)
        runner.collect()
        self.assertEqual((session['status'], session['cli']), ('running', runner.identity))
        self.assertNotIn('continues', job['task'])
        gone = {'pid': 2 ** 22, 'birth': 'gone'}
        receipt(gone)
        runner.collect()
        # The loss of its host is no decision of the session, which had left work: the runner authorizes the end
        # as an interruption, and the task goes on in a new session of the role (Runner.finish).
        self.assertEqual((session['status'], session['cli']), ('failed', gone))
        self.assertEqual(session['end_check']['authorization']['basis'], 'interrupted')
        self.assertEqual((job['status'], job['task']['continues']), ('pending', [str(folder)]))
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])

    def test_collect_reads_the_last_cli_receipt_after_detecting_host_loss(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt', exit_code=None)
        folder = runner.session_dir(sid)
        gone = {'pid': 2 ** 22, 'birth': 'gone'}
        session['host'] = gone
        write_json(folder / 'process.json', {'process': gone})

        def check(identity):
            if identity == gone:
                write_json(folder / 'process.json', {'process': runner.identity})
                return False
            return alive(identity)

        with patch('runner.alive', side_effect=check):
            runner.collect()
        self.assertEqual((session['cli'], job['status']), (runner.identity, 'running'))
        self.assertFalse((folder / 'retention.json').exists())

    def test_what_each_session_used_is_recorded_when_it_is_collected_and_status_gives_the_total_of_the_run(self):
        # A call of the CLI ends with a report of what it used. Claude's `result` event gives the cost and, for
        # each model, the token counts and the cost of the whole conversation so far, the turns before it
        # included; Codex's `turn.completed` event gives token counts and no cost. When the runner collects a
        # session it writes the last report of each turn into the session's usage.json and keeps the session's
        # totals, those of the last turn that has a report, in its state, where status adds them up. The attempt
        # has a first and a resumed turn, whose stream holds two reports; the resumed turn of the explorer was
        # ended from outside and reports nothing; the formalizer ran on Codex; one more session is still running.
        runner = self.runner()

        def counts(read, written, cost=None):
            return {'inputTokens': 10, 'outputTokens': written, 'cacheReadInputTokens': read,
                    'cacheCreationInputTokens': 5, 'thinkingTokens': 3, 'maxOutputTokens': 128000,
                    **({'costUSD': cost} if cost is not None else {})}

        def report(cost, **models):
            return {'type': 'result', 'is_error': False, 'total_cost_usd': cost, 'usage': {'output_tokens': 1},
                    'modelUsage': models}

        def collected(role, provider, *turns):
            sid, session, _ = self.ended(runner, role)
            session.update(model=provider + '/model', provider=provider)
            folder = runner.session_dir(sid)
            (folder / 'GO').write_bytes(b'go\n')  # the gate that dispatch opened
            for number, rows in enumerate(turns):
                stream = (folder if number == 0 else folder / 'turns' / f'{number:04d}') / 'cli.stdout.jsonl'
                stream.parent.mkdir(parents=True, exist_ok=True)
                stream.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
            runner.collect()
            return session['usage'], read_json(folder / 'usage.json')

        def kinds(read, written):
            return {'inputTokens': 10, 'outputTokens': written, 'cacheReadInputTokens': read, 'cacheCreationInputTokens': 5}

        said = {'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'At work.'}]}}
        # The attempt's sub-agent ran on another model, which its reports name with its own use and cost.
        first = report(1.5, main=counts(1000, 100, 1.25), helper=counts(200, 20, 0.25))
        last = report(2.75, main=counts(1800, 160, 2.5), helper=counts(200, 20, 0.25))
        used, record = collected('attempt', 'claude', [said, first],
                                 [report(2.0, main=counts(1500, 140, 1.75), helper=counts(200, 20, 0.25)), last])
        tokens = {'inputTokens': 20, 'outputTokens': 180, 'cacheReadInputTokens': 2000, 'cacheCreationInputTokens': 10}
        self.assertEqual(used, {'tokens': tokens, 'cost_usd': 2.75, 'turns': 2, 'turns_without_report': 0,
                                'models': {'claude/main': {'tokens': kinds(1800, 160), 'cost_usd': 2.5},
                                           'claude/helper': {'tokens': kinds(200, 20), 'cost_usd': 0.25}}})
        self.assertEqual(record, {'provider': 'claude', 'totals': used, 'turns': [
            {'stream': 'cli.stdout.jsonl', 'report': {'total_cost_usd': 1.5, 'modelUsage': first['modelUsage']}},
            {'stream': 'turns/0001/cli.stdout.jsonl',
             'report': {'total_cost_usd': 2.75, 'modelUsage': last['modelUsage']}}]})
        # The explorer's report gives no cost for its model, so the total is put on the model it was launched on.
        used, record = collected('explore', 'claude', [report(0.5, main=counts(300, 30))], [said])
        self.assertEqual(used, {'tokens': kinds(300, 30), 'cost_usd': 0.5, 'turns': 2, 'turns_without_report': 1,
                                'models': {'claude/main': {'tokens': kinds(300, 30), 'cost_usd': None},
                                           'claude/model': {'tokens': {}, 'cost_usd': 0.5}}})
        self.assertIsNone(record['turns'][1]['report'])
        given = {'input_tokens': 700, 'cached_input_tokens': 600, 'output_tokens': 50, 'reasoning_output_tokens': 9}
        used, record = collected('formalizer', 'codex', [{'type': 'turn.completed', 'usage': given}])
        self.assertEqual(used, {'tokens': given, 'cost_usd': None, 'turns': 1, 'turns_without_report': 0,
                                'models': {'codex/model': {'tokens': given, 'cost_usd': None}}})
        self.assertEqual(record['turns'], [{'stream': 'cli.stdout.jsonl', 'report': {'usage': given}}])
        self.session(runner, 'srunning')
        shown = status(self.instance)['usage']
        claude = {'inputTokens': 30, 'outputTokens': 210, 'cacheReadInputTokens': 2300, 'cacheCreationInputTokens': 15}
        self.assertEqual({key: shown[key] for key in ('cost_usd', 'tokens', 'gaps', 'sessions', 'external_invocations')}, {
            'cost_usd': 3.25, 'tokens': {'claude': claude, 'codex': given},
            # The explorer's last turn left no report; the formalizer's report gives no cost; one session runs.
            'gaps': {'running': 1, 'unreported': 0, 'partial': 1, 'unpriced': 2, 'unreadable_lines': 0},
            'sessions': 4, 'external_invocations': 0})
        # The breakdowns divide the same total. The explorer is unpriced through its model `main`, whose cost its
        # report does not give.
        self.assertEqual(shown['by_model'], {
            'claude/helper': {'cost_usd': 0.25, 'tokens': {'claude': kinds(200, 20)}, 'unpriced': 0, 'unmeasured': 0},
            'claude/main': {'cost_usd': 2.5, 'tokens': {'claude': {
                'inputTokens': 20, 'outputTokens': 190, 'cacheReadInputTokens': 2100, 'cacheCreationInputTokens': 10}},
                'unpriced': 1, 'unmeasured': 1},
            'claude/model': {'cost_usd': 0.5, 'tokens': {}, 'unpriced': 0, 'unmeasured': 1},
            'codex/gpt-6.1-sol': {'cost_usd': 0, 'tokens': {}, 'unpriced': 0, 'unmeasured': 1},
            'codex/model': {'cost_usd': 0, 'tokens': {'codex': given}, 'unpriced': 1, 'unmeasured': 0}})
        self.assertEqual({role: (row['cost_usd'], row['unmeasured']) for role, row in shown['by_role'].items()},
                         {'attempt': (2.75, 1), 'explore': (0.5, 1), 'formalizer': (0, 0)})
        self.assertEqual(list(shown['by_purpose']), ['session'])
        # No search and no blind descent test has run in this instance (accounting.search_ledger).
        self.assertEqual(shown['search'], {'searches': 0, 'descent_tests': 0, 'light_sessions': 0, 'cost_usd': 0,
                                           'without_cost': 0, 'seconds': 0, 'tokens': {}})

    def test_collection_reuses_saved_usage_when_retrying_a_handoff(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        folder = runner.session_dir(sid)
        (folder / 'GO').write_bytes(b'go\n')
        with patch('runner.claims_lock', side_effect=RuntimeError('busy')):
            runner.collect()
        self.assertEqual(session['status'], 'running')
        self.assertTrue(session['retained'])
        totals = read_json(folder / 'usage.json')['totals']
        self.assertEqual(totals['turns'], 1)
        recovered = self.runner()
        with patch('runner.usage', side_effect=AssertionError('usage already saved')):
            recovered.collect()
        saved = read_json(recovered.state_path)
        self.assertEqual(saved['sessions'][sid]['usage'], totals)
        self.assertEqual(saved['jobs'][job['pipeline'] + ':peer']['status'], 'pending')

    def test_retention_file_error_retries_preservation_after_restart(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        with patch('runner.capture', side_effect=OSError('native transcript temporarily unreadable')):
            with self.assertRaisesRegex(OSError, 'temporarily unreadable'):
                runner.finish(sid, session)
        self.assertFalse(session.get('retained'))
        self.assertEqual(job['status'], 'running')
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        runner.save()
        recovered = self.runner()
        recovered.finish(sid, recovered.state['sessions'][sid])
        self.assertTrue(recovered.state['sessions'][sid]['retained'])
        self.assertTrue((runner.session_dir(sid) / 'retention.json').is_file())
        self.assertEqual(recovered.state['jobs'][job['pipeline'] + ':peer']['task']['source'],
                         str(runner.session_dir(sid)))

    def test_termination_file_error_does_not_persist_a_retained_marker(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')

        def fail_termination(path, value):
            if Path(path).name == 'termination.json':
                raise OSError('termination receipt temporarily unwritable')
            return write_json(path, value)

        with patch('runner.write_json', side_effect=fail_termination):
            with self.assertRaisesRegex(OSError, 'temporarily unwritable'):
                runner.finish(sid, session)
        self.assertFalse(session.get('retained'))
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        runner.save()
        recovered = self.runner()
        recovered.finish(sid, recovered.state['sessions'][sid])
        self.assertTrue(recovered.state['sessions'][sid]['retained'])
        self.assertEqual(read_json(runner.session_dir(sid) / 'termination.json')['exit_code'], 42)
        self.assertEqual(recovered.state['jobs'][job['pipeline'] + ':peer']['status'], 'pending')

    def test_a_declaration_that_cannot_be_read_leaves_the_ended_producer_to_be_collected_again(self):
        self.check_declaration_recovery(restore=False)

    def test_the_peer_receives_the_work_description_restored_before_restart(self):
        self.check_declaration_recovery(restore=True)

    def check_declaration_recovery(self, restore):
        # The runner reads the attempt's description before it closes the producing job.
        # If that read fails, the next runner must collect the same session.
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        declaration = runner.session_dir(sid) / 'declaration.json'
        expected = None
        if restore:
            describe(declaration.parent, 'Small.root', objective='Prove the root.', investigation='Pair the terms.')
            original = declaration.read_bytes()
            expected = {'objective': 'Prove the root.', 'investigation': 'Pair the terms.',
                        'elements': ['Small.root'], 'session': sid}
        declaration.write_text('{not json', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Expecting property name'):
            runner.finish(sid, session)
        self.assertEqual((session['status'], job['status']), ('running', 'running'))
        self.assertEqual(runner.state['pipelines'][job['pipeline']]['stage'], 'producing')
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        runner.save()
        if restore:
            declaration.write_bytes(original)
        else:
            declaration.unlink()
        recovered = self.runner()
        recovered.finish(sid, recovered.state['sessions'][sid])
        self.assertEqual(recovered.state['sessions'][sid]['status'], 'ended')
        peer = recovered.state['jobs'][job['pipeline'] + ':peer']
        self.assertEqual(peer['status'], 'pending')
        self.assertEqual(peer['task']['work'], expected)

    def test_a_board_that_cannot_be_read_leaves_an_explorer_that_took_no_question_to_be_collected_again(self):
        # When an explorer ends without research, the runner records the questions it can have left, and it
        # reads the board for that, with the declaration of every session whose pipeline is not done
        # (Runner.finish_no_research). The declaration of another session does not parse here, which fails
        # that read, on which the runner ends and saves its state (Runner.run). The explorer is not yet
        # marked as ended in that state, so once the file is repaired the next runner collects the session
        # again and makes the record.
        runner = self.runner()
        sid, session, job = self.ended(runner, 'explore', exit_code=0)
        write_json(runner.session_dir(sid) / 'output/outcome.json', {'disposition': 'no_research'})
        # What dispatch keeps with the job of an explorer it launches: the questions that were free then.
        job['questions_met'] = {'sequence': runner.model['sequence'], 'free': ['q0']}
        declaration = self.session(runner, 'sother') / 'declaration.json'
        declaration.write_text('{not json', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Expecting property name'):
            runner.finish(sid, session)
        self.assertEqual((session['status'], job['status']), ('running', 'running'))
        self.assertEqual(runner.state['pipelines'][job['pipeline']]['stage'], 'producing')
        self.assertNotIn('questions_left', runner.state)
        runner.save()
        declaration.unlink()
        recovered = self.runner()
        recovered.finish(sid, recovered.state['sessions'][sid])
        ended = recovered.state['sessions'][sid]
        self.assertEqual((ended['status'], ended['disposition']), ('ended', 'no_research'))
        self.assertEqual(recovered.state['questions_left'],
                         {'session': sid, 'sequence': runner.model['sequence'], 'free': ['q0']})

    def test_a_defect_of_the_runner_met_while_an_opt_out_is_read_is_not_charged_to_the_session(self):
        # What a session wrote wrongly in outcome.json, or in the report of availability with it, fails with a
        # ValueError, and a file that cannot be read with an OSError: the opt-out or the report is then not
        # taken, and the session is carried on without it. A KeyError there comes from the runner's own code,
        # and no file of a session causes it. It goes up to the runner's loop, which records it and ends
        # (Runner.run), and the session waits as it stood: once the defect is repaired, it is collected.
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt', exit_code=0)
        write_json(runner.session_dir(sid) / 'output/outcome.json', {'disposition': 'no_research'})
        for reader in ('runner.no_research_outcome', 'runner.reported_availability'):
            with self.subTest(reader=reader):
                with patch(reader, side_effect=KeyError('work')), self.assertRaises(KeyError):
                    runner.finish(sid, session)
                self.assertEqual((session['status'], job['status']), ('running', 'running'))
                self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        runner.finish(sid, session)
        self.assertEqual((session['status'], session['disposition'], job['status']), ('ended', 'no_research', 'done'))
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])

    def native_profile(self, folder, rows):
        """A Codex profile holding the native transcript of the session in folder."""
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        (folder / 'work/notes.md').unlink()
        (folder / 'cli.stdout.jsonl').write_text(json.dumps({'type': 'thread.started', 'thread_id': identity}), encoding='utf-8')
        profile = self.root / 'native-profile'
        (profile / 'sessions').mkdir(parents=True)
        prompt = {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                                                      'content': [{'type': 'input_text', 'text': 'Study the root.'}]}}
        (profile / 'sessions' / (identity + '.jsonl')).write_text(
            '\n'.join(json.dumps(row) for row in [prompt, *rows]), encoding='utf-8')
        return profile

    def test_restart_keeps_native_only_work_after_the_retention_receipt_was_written(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        folder = runner.session_dir(sid)
        profile = self.native_profile(folder, [{'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'A lemma.'}]}}])
        with patch.dict(os.environ, {'CODEX_HOME': str(profile)}), \
                patch('runner.write_json', side_effect=OSError('termination failed')), \
                self.assertRaisesRegex(OSError, 'termination failed'):
            runner.finish(sid, session)
        saved = read_json(folder / 'retention.json')
        self.assertTrue(saved['native_activity'])
        with patch.dict(os.environ, {'CODEX_HOME': str(self.root / 'empty-profile')}):
            recovered = self.runner()
            recovered.finish(sid, recovered.state['sessions'][sid])
        self.assertEqual(recovered.state['sessions'][sid]['retention'], saved)
        self.assertIn('A lemma.', (folder / 'conversation.md').read_text(encoding='utf-8'))
        self.assertEqual(recovered.state['pipelines'][job['pipeline']]['stage'], 'peer')

    def test_restart_recovers_a_transcript_copied_before_the_retention_receipt(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        folder = runner.session_dir(sid)
        profile = self.native_profile(folder, [{'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'A lemma.'}]}}])
        with patch.dict(os.environ, {'CODEX_HOME': str(profile)}), \
                patch('retention.write_json', side_effect=OSError('receipt failed')), \
                self.assertRaisesRegex(OSError, 'receipt failed'):
            runner.finish(sid, session)
        self.assertFalse((folder / 'retention.json').exists())
        with patch.dict(os.environ, {'CODEX_HOME': str(self.root / 'empty-profile')}):
            recovered = self.runner()
            recovered.finish(sid, recovered.state['sessions'][sid])
        self.assertTrue(read_json(folder / 'retention.json')['native_activity'])
        self.assertIn('A lemma.', (folder / 'conversation.md').read_text(encoding='utf-8'))
        self.assertEqual(recovered.state['pipelines'][job['pipeline']]['stage'], 'peer')

    def test_native_only_research_reaches_peer(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        folder = runner.session_dir(sid)
        observation = 'A mathematical observation retained before interruption.'
        profile = self.native_profile(folder, [{'type': 'response_item', 'payload': {
            'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': observation}]}}])
        with patch.dict('os.environ', {'CODEX_HOME': str(profile)}):
            runner.finish(sid, session)
        pipeline = runner.state['pipelines'][job['pipeline']]
        self.assertEqual(pipeline['stage'], 'peer')
        self.assertEqual(job['status'], 'done')
        self.assertEqual(session['status'], 'ended')
        self.assertEqual(runner.state['jobs'][pipeline['id'] + ':peer']['task']['source'], str(folder))
        self.assertIn(observation, (folder / 'conversation.md').read_text(encoding='utf-8'))

    def test_native_prompt_without_research_remains_a_launch_retry(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        profile = self.native_profile(runner.session_dir(sid), [{'type': 'response_item', 'payload': {
            'type': 'reasoning', 'summary': [], 'encrypted_content': 'OPAQUE_TRANSPORT'}}])
        with patch.dict('os.environ', {'CODEX_HOME': str(profile)}):
            runner.finish(sid, session)
        self.assertEqual(job['status'], 'pending')
        self.assertEqual(session['status'], 'failed')
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        self.assertTrue(session['retention']['native_transcripts'])

    def without_material(self, runner):
        """An attempt that ended without any research material; its job waits to be launched again."""
        sid, session, job = self.ended(runner, 'attempt')
        folder = runner.session_dir(sid)
        (folder / 'work/notes.md').unlink()
        (folder / 'cli.stdout.jsonl').write_text('', encoding='utf-8')
        return sid, session, job

    def test_a_cancelled_producer_without_research_is_relaunched_without_blocking_its_model(self):
        # kill-session ends a producer as an interruption; one that left no research material is
        # launched again. The cancellation is not a refusal or a failed launch, so the role keeps
        # its configured first model.
        runner = self.runner()
        sid, session, job = self.without_material(runner)
        (runner.session_dir(sid) / 'CANCEL').touch()
        runner.finish(sid, session)
        self.assertEqual((session['status'], job['status']), ('failed', 'pending'))
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        self.assertEqual(runner.state['blocks'], {})
        self.assertEqual(runner.selection('attempt')['model'], 'codex/gpt-6.1-sol')

    def test_a_producer_that_ended_without_work_counts_against_its_model(self):
        runner = self.runner()
        sid, session, job = self.without_material(runner)
        with patch('runner.time.time', return_value=1000):
            runner.finish(sid, session)
            self.assertEqual((session['status'], job['status'], job['retries']), ('failed', 'pending', 1))
            self.assertEqual(job['not_before'], 1001)  # the next model takes the job without the backoff
            self.assertEqual(runner.state['blocks']['model:codex/gpt-6.1-sol']['until'], 1060)
            self.assertEqual(runner.selection('attempt')['model'], 'claude/opus')

    def test_retry_extends_short_blocks_and_preserves_long_blocks(self):
        for deadline, expected_until, expected_model in (
                (1020, 1060, 'codex/gpt-6.1-sol'),
                (1480, 1480, 'claude/opus')):
            with self.subTest(deadline=deadline):
                runner = self.runner()
                runner.settings['roles']['attempt'] = [{'model': name, 'effort': 'xhigh'}
                                                      for name in ('codex/gpt-6.1-sol', 'claude/opus')]
                key = runner.enqueue('review', {'kind': 'comprehensive', 'concerns': []})
                session = {'id': 'spartial', 'model': 'codex/gpt-6.1-sol', 'provider': 'codex'}
                block_key = 'model:' + session['model']
                previous = {'until': deadline, 'reason': 'model_capacity', 'source': 'backoff'}
                runner.state['blocks'][block_key] = dict(previous)
                with patch('runner.time.time', return_value=1000):
                    runner.retry(runner.state['jobs'][key], session, 'operational launch failure')
                self.assertEqual(runner.state['blocks'][block_key]['until'], expected_until)
                self.assertEqual(runner.state['jobs'][key]['status'], 'pending')
                if deadline > 1060:
                    self.assertEqual(runner.state['blocks'][block_key], previous)
                with patch('runner.time.time', return_value=1061):
                    self.assertEqual(runner.selection('attempt')['model'], expected_model)

    def test_the_retry_wait_doubles_up_to_its_limit(self):
        runner = self.runner()
        self.assertEqual([runner.backoff(attempts) for attempts in (1, 2, 3, 5, 6, 30)], [60, 120, 240, 960, 1800, 1800])

    def test_a_failure_after_a_hand_over_waits_as_a_first_failure_does(self):
        # The wait of a retry doubles with each failure in a row (Runner.backoff). A session that hands its task
        # over worked until its conversation was nearly full, so the failures of the job before it are no longer
        # counted: the session that continues the task and ends without having left anything is launched again
        # after the first delay. The first session here is cancelled, which delays its job and blocks no model.
        runner = self.runner()
        sid, session, job = self.without_material(runner)
        (runner.session_dir(sid) / 'CANCEL').touch()
        runner.finish(sid, session)
        self.assertEqual((job['status'], job['retries']), ('pending', 1))
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(job['id']))
            second = job['session']
            authorize(runner.session_dir(second), {'maximum': 3, 'resumptions': 0, 'request': None}, 'worker',
                      'handed_over', 'The conversation is nearly full; the task goes on in a new session.')
            runner.finish(second, runner.state['sessions'][second])
            # The error that the first session's failure left on the job goes with the count of failures.
            self.assertEqual((job['status'], job['retries'], job.get('last_error')), ('pending', 0, None))
            self.assertTrue(runner.dispatch(job['id']))
            third = job['session']
            with patch('runner.time.time', return_value=1000):
                runner.finish(third, runner.state['sessions'][third])
        self.assertEqual((job['status'], job['retries'], job['not_before']), ('pending', 1, 1060))

    def cut_off(self, folder):
        """The end that a host authorizes when a refusal, a failed invocation or a cancellation ended the turn
        of its session (ending.supervise)."""
        authorize(folder, {'maximum': 3, 'resumptions': 0, 'request': None}, 'runner', 'interrupted',
                  'Execution ended by cancellation, failure or provider/model refusal.')

    def check_refusal_continuation(self, row, expected_key, expected_model, model='codex/gpt-6.1-sol',
                                   models=('codex/gpt-6.1-sol', 'codex/other', 'claude/opus')):
        # A refusal cut off an attempt that had left work. Its task goes on from its files in a new session of
        # the role, as after a hand-over, and nothing goes to a peer. The refusal blocks what it names, and the
        # next session takes the first model of the role's list that the block does not hold back.
        runner = self.runner()
        runner.settings['roles']['attempt'] = [{'model': name, 'effort': 'xhigh'} for name in models]
        write_json(self.instance / 'settings.json', runner.settings)
        sid, session, job = self.ended(runner, 'attempt')
        # The refused session ran under this model; the row is its provider's refusal in the CLI stream.
        session.update(model=model, provider=model.split('/', 1)[0])
        folder = runner.session_dir(sid)
        with (folder / 'cli.stdout.jsonl').open('a', encoding='utf-8') as stream:
            stream.write('\n' + json.dumps(row) + '\n')
        self.cut_off(folder)
        with patch('runner.time.time', return_value=2000):
            runner.finish(sid, session)
            self.assertEqual(set(runner.state['blocks']), {expected_key})
            self.assertGreater(runner.state['blocks'][expected_key]['until'], 2000)
            # A refusal is a failure of the job, which the block on what refused it times.
            self.assertEqual((session['status'], job['status'], job['retries'], job['not_before']),
                             ('failed', 'pending', 1, 2001))
            self.assertEqual(job['task']['continues'], [str(folder)])
            self.assertEqual(read_json(folder / 'termination.json')['cause'], 'refusal')
            self.assertTrue((folder / 'work/notes.md').is_file())
            pipeline = runner.state['pipelines'][job['pipeline']]
            self.assertEqual(pipeline['stage'], 'producing')
            self.assertNotIn(pipeline['id'] + ':peer', runner.state['jobs'])
            self.assertEqual(runner.selection('attempt', job)['model'], expected_model)
            recovered = self.runner()
            self.assertEqual(set(recovered.state['blocks']), {expected_key})
            self.assertEqual(recovered.selection('attempt', recovered.state['jobs'][job['id']])['model'],
                             expected_model)

    def test_provider_refusal_retains_work_and_falls_back_across_providers(self):
        self.check_refusal_continuation({'type': 'error', 'message': "You've hit your usage limit. Try again later."},
                                        'provider:codex', 'claude/opus')

    def test_model_capacity_refusal_retains_work_and_keeps_other_models_available(self):
        self.check_refusal_continuation({'type': 'error', 'message': 'Selected model is at capacity'},
                                        'model:codex/gpt-6.1-sol', 'codex/other')

    def test_model_capacity_refusal_in_a_failed_turn_is_read_as_the_same_refusal(self):
        # retention.refusal reads the capacity message from a turn.failed error as well as from an error event.
        self.check_refusal_continuation({'type': 'turn.failed', 'error': {'message': 'Selected model is at capacity'}},
                                        'model:codex/gpt-6.1-sol', 'codex/other')

    def test_claude_usage_credits_refusal_blocks_only_that_model_and_retains_work(self):
        # Claude's typed refusal for one model blocks that model, not the claude provider.
        self.check_refusal_continuation({'type': 'assistant', 'is_api_error_message': True,
                                         'api_error': 'model_requires_usage_credits'},
                                        'model:claude/opus', 'claude/sonnet', model='claude/opus',
                                        models=('claude/opus', 'claude/sonnet', 'codex/gpt-6.1-sol'))

    def fable_limit(self, runner, role='organizer'):
        """A processing session on Fable that the recorded Fable limit refused at its first request
        (test_cli_adapter.FABLE_LIMIT), as the runner collects it: the session, its job and its folder."""
        key = runner.enqueue(role, {'batch': []})
        sid = 's' + role + 'fable'
        folder = runner.session_dir(sid)
        (folder / 'output').mkdir(parents=True)
        (folder / 'work').mkdir()
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': role,
                                           'task': {'batch': []}})
        (folder / 'cli.stdout.jsonl').write_text('\n'.join(json.dumps(row) for row in FABLE_LIMIT), encoding='utf-8')
        (folder / 'cli.stderr.log').write_text('', encoding='utf-8')
        self.cut_off(folder)
        session = session_record(sid, role, key, started_at=FABLE_REFUSED_AT - 4, exit_code=1,
                                 model='claude/claude-fable-5-2', provider='claude')
        runner.state['sessions'][sid] = session
        job = runner.state['jobs'][key]
        job.update(status='running', session=sid)
        runner.save()
        return sid, session, job

    def test_a_usage_limit_of_one_claude_model_holds_back_that_model_alone_until_the_reset_it_names(self):
        # The research of 12 December 2026: the Fable limit refused a review, the runner blocked the whole Claude
        # provider with a fallback wait because no reset was read, so the configured Opus never took the review,
        # no Opus peer started, and each expiry relaunched the review on Fable to be refused again. The refusal
        # now blocks Fable alone, until the reset of 18 December that it names; the job is free within a second
        # and takes Opus, the next model of its list, and Opus sessions of every other role go on.
        runner = self.runner()
        fable, opus = 'claude/claude-fable-5-2', 'claude/claude-opus-5-5'
        runner.settings['roles']['organizer'] = [{'model': fable, 'effort': 'xhigh'}, {'model': opus, 'effort': 'xhigh'}]
        runner.settings['roles']['peer'] = [{'model': opus, 'effort': 'xhigh'}]
        write_json(self.instance / 'settings.json', runner.settings)
        sid, session, job = self.fable_limit(runner)
        now = FABLE_REFUSED_AT + 6
        with patch('retention.time.time', return_value=now), patch('runner.time.time', return_value=now):
            runner.finish(sid, session)
        self.assertEqual(runner.state['blocks'], {'model:' + fable: {
            'key': 'model:' + fable, 'until': FABLE_RESET, 'reason': 'usage_limit', 'source': 'provider',
            'attempts': 1}})
        self.assertEqual(read_json(runner.session_dir(sid) / 'termination.json')['refusal']['key'], 'model:' + fable)
        self.assertEqual((session['status'], job['status'], job['retries'], job['not_before'], job['last_error']),
                         ('failed', 'pending', 1, now + 1, 'usage_limit'))
        with patch('runner.time.time', return_value=now + 2):
            self.assertEqual(runner.selection('organizer', job)['model'], opus)
            self.assertEqual(runner.selection('peer')['model'], opus)
        # A session host that waits to resume a turn reads the same rule (ending.wait_to_resume).
        self.assertTrue(model_blocked(runner.state['blocks'], 'claude', fable, now))
        self.assertFalse(model_blocked(runner.state['blocks'], 'claude', opus, now))
        # The block holds Fable until that reset and no longer: the job is not sent to Fable before it.
        with patch('runner.time.time', return_value=FABLE_RESET - 1):
            self.assertEqual(runner.selection('organizer', job)['model'], opus)
        with patch('runner.time.time', return_value=FABLE_RESET):
            self.assertEqual(runner.selection('organizer', job)['model'], fable)
        # The block survives a restart of the runner.
        self.assertEqual(set(self.runner().state['blocks']), {'model:' + fable})

    def test_a_usage_limit_of_one_model_without_a_reset_backs_off_on_that_model_alone(self):
        # A limit of one model whose reset cannot be read blocks that model for the doubling wait of a refusal
        # (Runner.backoff), counted on its own key: the provider and its other models stay free throughout.
        runner = self.runner()
        no_reset = {'type': 'assistant', 'is_api_error_message': True, 'api_error': 'usage_limit_reached',
                    'message': {'model': '<synthetic>', 'content': [{'type': 'text', 'text': "You've hit your Fable limit"}]},
                    'api_error_params': {'rate_limit_info': {'status': 'rejected'}}}

        def refused(role, started, now):
            sid, session, _ = self.fable_limit(runner, role)
            session['started_at'] = started
            (runner.session_dir(sid) / 'cli.stdout.jsonl').write_text(json.dumps(no_reset), encoding='utf-8')
            with patch('retention.time.time', return_value=now), patch('runner.time.time', return_value=now):
                runner.finish(sid, session)
            self.assertEqual(set(runner.state['blocks']), {'model:claude/claude-fable-5-2'})
            block = runner.state['blocks']['model:claude/claude-fable-5-2']
            return block['attempts'], block['until'], block['source']

        self.assertEqual(refused('organizer', 1000, 2000), (1, 2060, 'fallback'))
        self.assertEqual(refused('review', 2070, 2100), (2, 2220, 'fallback'))

    def test_a_task_that_a_safeguard_stopped_goes_on_in_a_new_session_on_another_model(self):
        # A safeguard of the AI system stopped a turn of a Claude attempt that had left work: the result of the
        # turn is an error with the stop reason "refusal" and no response follows it (retention.refusal). The
        # task goes on in a new session of the role. The same task on the same model can be stopped again, so
        # that session is launched on another model of the list, however long after the stop: the job passes
        # that model over because of its own session, and the stop sets no block, so every other job goes on
        # using the model at once. Its pack says that the session before it was cut off, and not by what.
        runner = self.runner()
        runner.settings['roles']['attempt'] = [{'model': name, 'effort': 'xhigh'}
                                              for name in ('claude/fable', 'codex/gpt-6.1-sol', 'claude/opus')]
        write_json(self.instance / 'settings.json', runner.settings)
        sid, session, job = self.ended(runner, 'attempt')
        session.update(model='claude/fable', provider='claude')
        folder = runner.session_dir(sid)
        (folder / 'cli.stdout.jsonl').write_text('\n'.join(json.dumps(row) for row in (
            {'type': 'assistant', 'message': {'model': 'claude-fable', 'role': 'assistant',
                                              'content': [{'type': 'text', 'text': 'At work.'}]}},
            {'type': 'result', 'is_error': True, 'stop_reason': 'refusal', 'result': 'Stopped.'})),
            encoding='utf-8')
        self.cut_off(folder)
        with patch('runner.time.time', return_value=2000):
            runner.finish(sid, session)
        self.assertEqual(session['refusal']['reason'], 'model_refusal')
        # The stop concerns that session alone: no model is blocked, so no other job waits, and the job waits
        # the delay of a failure of its own.
        self.assertEqual(runner.state['blocks'], {})
        self.assertEqual(runner.selection('attempt')['model'], 'claude/fable')
        self.assertEqual((job['retries'], job['not_before']), (1, 2060))
        self.assertEqual((job['status'], job['task']['continues']), ('pending', [str(folder)]))
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        with patch('runner.time.time', return_value=2000 + 10 ** 6):
            self.assertEqual(runner.selection('attempt', job)['model'], 'codex/gpt-6.1-sol')
            with self.mock_launch(runner):
                self.assertTrue(runner.dispatch(job['id']))
        self.assertEqual(runner.state['sessions'][job['session']]['model'], 'codex/gpt-6.1-sol')
        pack = (runner.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8')
        # The session that was stopped had left no report, and the pack says that no file stands at its path.
        self.assertIn('The last session was cut off.', pack)
        self.assertIn(f'The last folder has no report at `{folder / "output/report.md"}`.', pack)
        self.assertIn('Look in `conversation.md` for results and statements that didn’t reach the files.', pack)
        self.assertIn('Check `retention.json` for limits', pack)

    def stop_at_a_safeguard(self, folder):
        """Put into a session folder what a safeguard of the AI system leaves when it stops the session at its
        first request: as the CLI stream, the message about the error that the Claude CLI writes itself and the
        result of the turn with the stop reason "refusal" (retention.model_refused), and the end that the host
        authorizes (cut_off). The message is no response of the model, so the session shows no activity
        (retention.capture)."""
        message = "API Error: the model's safeguards flagged this message."
        (folder / 'cli.stdout.jsonl').write_text('\n'.join(json.dumps(row) for row in (
            {'type': 'assistant', 'is_api_error_message': True, 'error': 'invalid_request',
             'message': {'model': '<synthetic>', 'role': 'assistant', 'stop_reason': 'refusal',
                         'content': [{'type': 'text', 'text': message}]}},
            {'type': 'result', 'subtype': 'success', 'is_error': True, 'stop_reason': 'refusal',
             'terminal_reason': 'api_error', 'result': message})), encoding='utf-8')
        self.cut_off(folder)

    def test_a_producer_that_a_safeguard_stopped_before_it_left_work_blocks_no_model_and_waits_its_own_delay(self):
        # A safeguard can stop the first request of a session, which then leaves no research material. A CLI
        # that ended without work for another reason counts against its model. This stop does not: no block
        # is set, and the job waits the delay of a failure of its own.
        runner = self.runner()
        sid, session, job = self.without_material(runner)
        session.update(model='claude/opus', provider='claude')
        self.stop_at_a_safeguard(runner.session_dir(sid))
        with patch('runner.time.time', return_value=1000):
            runner.finish(sid, session)
        self.assertEqual(session['refusal']['reason'], 'model_refusal')
        self.assertFalse(session['retention']['cli_activity'])
        self.assertEqual((session['status'], job['status'], job['retries'], job['not_before']),
                         ('failed', 'pending', 1, 1060))
        self.assertEqual(runner.state['blocks'], {})
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])

    def test_a_processing_session_that_a_safeguard_stopped_blocks_no_model_and_its_job_waits_its_own_delay(self):
        # The same holds for a session that produces no research of its own, an organizer here: no block is
        # set, and its job is retried after the delay of a failure of its own.
        runner = self.runner()
        key = runner.enqueue('organizer', {'batch': []})
        sid = 'sstoppedorganizer'
        folder = runner.session_dir(sid)
        (folder / 'output').mkdir(parents=True)
        (folder / 'work').mkdir()
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid,
                                           'role': 'organizer', 'task': {'batch': []}})
        (folder / 'cli.stderr.log').write_text('', encoding='utf-8')
        session = session_record(sid, 'organizer', key, started_at=900, exit_code=1, model='claude/opus',
                                 provider='claude')
        runner.state['sessions'][sid] = session
        job = runner.state['jobs'][key]
        job.update(status='running', session=sid)
        runner.save()
        self.stop_at_a_safeguard(folder)
        with patch('runner.time.time', return_value=1000):
            runner.finish(sid, session)
        self.assertEqual(session['refusal']['reason'], 'model_refusal')
        self.assertEqual((session['status'], job['status'], job['retries'], job['not_before']),
                         ('failed', 'pending', 1, 1060))
        self.assertEqual(runner.state['blocks'], {})
        # The organizer that takes its place is told that the session before it was cut off, and not by what.
        # The job keeps the word of the stop, which `status` shows to the operator.
        self.assertEqual((job['task']['previous_error'], job['last_error']),
                         ('the earlier session was cut off before it finished', 'model_refusal'))

    def test_a_publication_leaves_the_approaches_of_an_open_statement_and_of_a_settled_one_where_they_are(self):
        # The root's proof is accepted and names statements without a proof, so the root is not settled;
        # Small.sumTwo is settled. One change brings an approach entry on each. Both entries stay where a search
        # and the view of the statement read them: what an approach found can bear on other work after its own
        # statement is settled.
        self.split()
        runner = self.runner()
        self.publish(self.candidate(approaches={'Small/root/induction.md': ENTRY, 'Small/sumTwo/induction.md': ENTRY}),
                     engine=runner)
        canon, elements = Canon(self.instance), runner.model['elements']
        self.assertEqual((elements['Small.root']['standing'], elements['Small.root']['settled']), ('accepted', False))
        self.assertTrue(elements['Small.sumTwo']['settled'])
        for name, folder in (('Small.root', 'Small/root'), ('Small.sumTwo', 'Small/sumTwo')):
            with self.subTest(name=name):
                self.assertTrue((canon.approaches / folder / 'induction.md').is_file())
                self.assertEqual(elements[name]['approaches'], ['induction'])
                self.assertEqual(read_json(canon.root / 'records.json')[name]['approaches'], ['induction'])
        self.assertFalse(canon.history.exists() and any(canon.history.rglob('*induction*')))

    def test_unblock_lifts_the_blocks_that_the_usage_of_the_provider_s_account_set_and_no_other(self):
        # The operator says that the account of one provider has usage again (the command `unblock`). The
        # blocks that a refusal set for that account end: the provider's after a usage limit, a model's after a
        # usage limit of that model alone, and a model's after the provider asked for usage credits for it. A block that stands for another reason stays, and
        # so does every block of the other provider. The saved state loses the blocks as well, since a session
        # host that waits to resume reads them there (ending.wait_to_resume).
        runner = self.runner()
        runner.settings['roles']['review'] = [{'model': 'claude/claude-fable-5-2', 'effort': 'xhigh'},
                                              {'model': 'claude/opus', 'effort': 'xhigh'}]
        write_json(self.instance / 'settings.json', runner.settings)
        later = time.time() + 600
        runner.state['blocks'].update({
            'provider:claude': {'key': 'provider:claude', 'until': later, 'reason': 'usage_limit',
                                'source': 'fallback', 'attempts': 4},
            'model:claude/opus': {'until': later, 'reason': 'model_requires_usage_credits', 'source': 'backoff'},
            'model:claude/claude-fable-5-2': {'key': 'model:claude/claude-fable-5-2', 'until': later,
                                              'reason': 'usage_limit', 'source': 'provider', 'attempts': 1},
            'model:claude/sonnet': {'until': later, 'reason': 'session ended without retained research material',
                                    'source': 'retry'},
            'provider:codex': {'until': later, 'reason': 'usage_limit', 'source': 'provider'},
            'model:codex/gpt-6.1-sol': {'until': later, 'reason': 'model_capacity', 'source': 'backoff'}})
        runner.save()
        self.assertIsNone(runner.selection('review'))
        with patch('builtins.print'):
            self.assertEqual(main(['unblock', str(self.instance), '--provider', 'claude']), 0)
        runner.ingest_inputs()
        self.assertEqual(sorted(runner.state['blocks']),
                         ['model:claude/sonnet', 'model:codex/gpt-6.1-sol', 'provider:codex'])
        self.assertEqual(read_json(self.instance / 'runner/state.json')['blocks'], runner.state['blocks'])
        # Fable, first in the list, is free again: the limit of that model alone was the account's as well.
        self.assertEqual(runner.selection('review')['model'], 'claude/claude-fable-5-2')
        # The request is collected once, and a provider must be named.
        runner.state['blocks']['provider:claude'] = {'until': later, 'reason': 'usage_limit'}
        runner.ingest_inputs()
        self.assertIn('provider:claude', runner.state['blocks'])
        with patch('sys.stderr'), self.assertRaises(SystemExit):
            main(['unblock', str(self.instance)])

    def test_a_job_passes_over_the_models_a_safeguard_stopped_it_on_and_then_takes_the_one_stopped_longest_ago(self):
        # A job passes over the models on which a safeguard stopped one of its sessions, and once it has been
        # stopped on every model of the list it takes the one on which it was last stopped longest ago
        # (Runner.selection). The rule holds for every role, and it reads the sessions of the job alone: a
        # review job here, with a session that a safeguard stopped on the first model of the list.
        runner = self.runner()
        runner.settings['roles']['review'] = [{'model': name, 'effort': 'xhigh'}
                                              for name in ('claude/opus', 'codex/gpt-6.1-sol')]
        key = runner.enqueue('review', {'kind': 'comprehensive', 'concerns': []})
        job = runner.state['jobs'][key]
        stopped = {'key': 'model:claude/opus', 'until': 0, 'reason': 'model_refusal', 'source': 'backoff'}

        def ended(sid, job_key, model, refusal):
            # Each session is launched a second after the one before it, so the order of the calls is the order
            # in which the sessions ran.
            runner.state['sessions'][sid] = session_record(sid, 'review', job_key, status='failed', model=model,
                                                           provider=model.split('/', 1)[0], refusal=refusal,
                                                           started_at=1000 + len(runner.state['sessions']))

        ended('sstopped', key, 'claude/opus', stopped)
        self.assertEqual(runner.selection('review', job)['model'], 'codex/gpt-6.1-sol')
        self.assertEqual(runner.selection('review')['model'], 'claude/opus')
        # While the rest of the list is blocked, the job takes the model it passes over, and it waits only
        # where a block holds that model back as well.
        runner.state['blocks']['provider:codex'] = {'until': time.time() + 600, 'reason': 'usage_limit'}
        self.assertEqual(runner.selection('review', job)['model'], 'claude/opus')
        runner.state['blocks']['model:claude/opus'] = {'until': time.time() + 600, 'reason': 'model_capacity'}
        self.assertIsNone(runner.selection('review', job))
        runner.state['blocks'].clear()
        # A session of the job that another refusal ended, and a session of another job that a safeguard
        # stopped, pass nothing over.
        ended('scapacity', key, 'codex/gpt-6.1-sol', {**stopped, 'reason': 'model_capacity'})
        ended('sother', runner.enqueue('organizer', {'batch': []}), 'codex/gpt-6.1-sol', stopped)
        self.assertEqual(runner.selection('review', job)['model'], 'codex/gpt-6.1-sol')
        # Once a safeguard has stopped a session of the job on every model of the list, the job takes the model
        # on which it was last stopped longest ago: the first of the list here, stopped before the second.
        ended('sstoppedagain', key, 'codex/gpt-6.1-sol', stopped)
        self.assertEqual(runner.selection('review', job)['model'], 'claude/opus')
        # A further stop on that model sends the next session to the other one, and not back to the model that
        # has just stopped the job.
        ended('sstoppedthird', key, 'claude/opus', stopped)
        self.assertEqual(runner.selection('review', job)['model'], 'codex/gpt-6.1-sol')

    def check_cut_off_continuation(self, basis):
        # Neither a refusal nor the operator ended the attempt, which had left work; its end has the basis given.
        # The task goes on in a new session of the role, nothing goes to a peer and no model is blocked. The end
        # is a failure, so the job waits the delay of one, and the wait doubles when the session that continues
        # the task is cut off as well.
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        folder = runner.session_dir(sid)
        (folder / 'output/report.md').write_text('Where the task stood.', encoding='utf-8')
        authorize(folder, {'maximum': 3, 'resumptions': 0, 'request': None}, 'runner', basis, 'Cut off.')
        with patch('runner.time.time', return_value=1000):
            runner.finish(sid, session)
        self.assertEqual((session['status'], job['status'], job['retries'], job['not_before']),
                         ('failed', 'pending', 1, 1060))
        self.assertEqual(job['task']['continues'], [str(folder)])
        self.assertNotIn('previous_error', job['task'])
        self.assertEqual(runner.state['blocks'], {})
        self.assertEqual(runner.state['pipelines'][job['pipeline']]['stage'], 'producing')
        self.assertNotIn(job['pipeline'] + ':peer', runner.state['jobs'])
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(job['id']))
        second = job['session']
        successor = runner.session_dir(second)
        # The session that was cut off had left a report, and the pack of the next session starts from it.
        pack = (successor / 'pack.md').read_text(encoding='utf-8')
        self.assertIn('The last session was cut off.', pack)
        self.assertIn(f'Start with the latest available report, `{folder / "output/report.md"}`.', pack)
        self.assertIn('Look in `conversation.md` for results and statements that didn’t reach the files.', pack)
        (successor / 'work/notes.md').write_text('More of the argument.', encoding='utf-8')
        authorize(successor, {'maximum': 3, 'resumptions': 0, 'request': None}, 'runner', basis, 'Cut off.')
        with patch('runner.time.time', return_value=2000):
            runner.finish(second, runner.state['sessions'][second])
        self.assertEqual((job['status'], job['retries'], job['not_before']), ('pending', 2, 2120))
        self.assertEqual(job['task']['continues'], [str(folder), str(successor)])

    def test_a_producer_cut_off_after_it_left_work_goes_on_in_a_new_session_after_the_delay_of_a_failure(self):
        # The turn failed, or the host was lost, and the host or the runner authorized the end as an interruption.
        self.check_cut_off_continuation('interrupted')

    def test_a_producer_whose_conversation_could_not_be_resumed_goes_on_in_a_new_session(self):
        # The session neither decided to end nor could go on.
        self.check_cut_off_continuation('resume_unavailable')

    def test_configured_provider_fallback(self):
        runner = self.runner()
        self.assertEqual(runner.settings['max_sessions'], 4)
        self.assertEqual(runner.selection('attempt')['model'], 'codex/gpt-6.1-sol')
        for role in ('peer', 'review'):
            self.assertEqual(runner.selection(role)['model'], 'claude/opus')
        runner.state['blocks']['provider:codex'] = {'until': 10**12}
        self.assertEqual(runner.selection('attempt')['model'], 'claude/opus')
        self.assertEqual(runner.selection('review')['model'], 'claude/opus')
        runner.state['blocks']['provider:claude'] = {'until': 10**12}
        self.assertIsNone(runner.selection('review'))
        del runner.state['blocks']['provider:codex']
        self.assertEqual(runner.selection('review')['model'], 'codex/gpt-6.1-sol')
        self.assertEqual(runner.settings['roles']['peer'], runner.settings['roles']['review'])

    # -- retained work and the archive ------------------------------------------------------------------

    def test_archiver_keeps_producer_work_until_its_pipeline_is_done(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        runner.finish(sid, session)
        folder = runner.session_dir(sid)
        work, stream = folder / 'work', folder / 'cli.stdout.jsonl'
        # The conversation of a sub-agent of the producer, where the collection of a Claude session
        # leaves it (retention.capture).
        delegated = folder / 'transcript-0a/subagents/agent-a1.jsonl'
        delegated.parent.mkdir(parents=True)
        delegated.write_text('{"type": "assistant"}\n', encoding='utf-8')
        # The producer has ended, but its peer still has to read the retained work and can open the raw conversation.
        archive_finished(self.instance)
        self.assertTrue((work / 'notes.md').is_file())
        self.assertTrue(stream.is_file())
        self.assertTrue(delegated.is_file())
        runner.state['pipelines'][job['pipeline']]['stage'] = 'done'
        runner.save()
        archive_finished(self.instance)
        self.assertFalse(work.exists())
        self.assertTrue((folder / 'work.tar.xz').is_file())
        # The raw conversation is packed in the same pass. The readable conversation stays, and so does the
        # receipt, which names the stream by the path it has inside raw.tar.xz.
        self.assertFalse(stream.exists())
        self.assertTrue((folder / 'raw.tar.xz').is_file())
        # So are the conversations of the sub-agents, into an archive of their own.
        self.assertFalse(delegated.parent.exists())
        self.assertTrue((folder / 'subagents.tar.xz').is_file())
        self.assertIn('A retained observation.', (folder / 'conversation.md').read_text(encoding='utf-8'))
        self.assertEqual(read_json(folder / 'retention.json')['streams'], ['cli.stdout.jsonl', 'cli.stderr.log'])

    def test_a_session_whose_work_cannot_be_archived_does_not_keep_the_archiver_from_the_next(self):
        # The archiver leaves in place a work/ that it cannot verify, writes the session and the error to its
        # stderr, which the runner sends to runner/archive.log, and goes on to the sessions after it
        # (operator/recovery.md). The work.tar.xz of the first session is no archive.
        import contextlib
        import io
        runner = self.runner()
        folders = {}
        for role in ('attempt', 'explore'):
            sid, session, job = self.ended(runner, role)
            session['status'] = 'ended'
            runner.state['pipelines'][job['pipeline']]['stage'] = 'done'
            folders[sid] = runner.session_dir(sid)
        runner.save()
        (folders['sattempt'] / 'work.tar.xz').write_bytes(b'no archive')
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(archive_finished(self.instance), 0)
        self.assertEqual([json.loads(line)['session'] for line in stderr.getvalue().splitlines()], ['sattempt'])
        self.assertTrue((folders['sattempt'] / 'work/notes.md').is_file())
        self.assertEqual((folders['sattempt'] / 'work.tar.xz').read_bytes(), b'no archive')
        self.assertFalse((folders['sexplore'] / 'work').exists())
        self.assertTrue((folders['sexplore'] / 'work.tar.xz').is_file())
        # What kept the work of the first session from being packed does not keep its raw conversation in place.
        self.assertFalse((folders['sattempt'] / 'cli.stdout.jsonl').exists())
        self.assertTrue((folders['sattempt'] / 'raw.tar.xz').is_file())

    def test_the_work_of_a_review_without_a_pipeline_is_packed_only_once_its_job_has_ended(self):
        # A comprehensive review and an organizer belong to no pipeline, and their work is packed once their own
        # job has completed (operator/recovery.md). Until then the job can launch
        # another session that reads the folder of this one. The review here handed its task over, and the pack
        # of the session that continues it names work/report.md of this one (context.assemble).
        runner = self.runner()
        key = runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})
        job = runner.state['jobs'][key]
        folder = runner.session_dir('stracing')
        (folder / 'work').mkdir(parents=True)
        (folder / 'work/report.md').write_text('Where the tracing stands.', encoding='utf-8')
        session = runner.state['sessions']['stracing'] = session_record('stracing', 'review', key)
        job.update(status='running', session='stracing')
        runner.hand_over(job, session)
        self.assertEqual((session['status'], job['status']), ('ended', 'pending'))
        archive_finished(self.instance)
        self.assertTrue((folder / 'work/report.md').is_file())
        # Once the job is done, no later session of it reads the folder, and the next pass packs the work.
        job['status'] = 'done'
        runner.save()
        archive_finished(self.instance)
        self.assertFalse((folder / 'work').exists())
        self.assertTrue((folder / 'work.tar.xz').is_file())

    def test_final_archive_request_is_dispatched_before_runner_exit(self):
        self.formal()
        runner = self.runner()
        self.assertTrue(root_solved(runner.model))
        runner.check_root()  # an earlier pass compared the settled root with the first commit; no process starts below
        with patch('runner.subprocess.Popen') as launch:
            # An earlier archiver is still processing its older state snapshot
            # when the final publication requests another archive pass.
            runner.archiver = launch.return_value
            runner.archiver.poll.return_value = None
            runner.archive_due = True
            self.assertFalse(runner.tick())
            self.assertTrue(runner.state['finished'])
            self.assertTrue(runner.archive_due)
            launch.assert_not_called()

            runner.archiver.poll.return_value = 0
            self.assertTrue(runner.tick())
            self.assertFalse(runner.archive_due)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][-2:], ['_archive', str(self.instance)])

    def test_the_description_stays_on_the_board_after_the_producer_exits(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        describe(runner.session_dir(sid), 'Small.root', objective='Prove the root.')
        for stage in ('producing', 'peer'):
            if stage == 'peer':
                runner.finish(sid, session)
            rows = board(self.instance, runner.state)
            self.assertEqual((rows[0]['elements'], rows[0]['work']['objective']), (['Small.root'], 'Prove the root.'))
            self.assertEqual(rows[0]['stage'], stage)
            render(self.instance, replay(self.instance), rows)
            visible = (self.instance / 'knowledge/board.md').read_text(encoding='utf-8')
            self.assertIn(f'producer: {sid}', visible)
            self.assertIn(f'· {stage} · elements: Small.root\n  Description source: session folder {sid}\n  Objective: Prove the root.', visible)

    def test_the_board_view_is_drawn_again_when_a_description_changes_and_not_on_every_pass(self):
        # The runner looks at the board on every pass (Runner.refresh) and renders the views only when the
        # pipelines, their descriptions, the revision or the comprehensive reviews have changed.
        runner = self.runner()
        a = self.session(runner, 'sa')
        view = self.instance / 'knowledge/board.md'
        research = [self.instance / 'knowledge' / name for name in ('index.md', 'state.json')]
        with patch('runner.render', wraps=render) as drawn:
            runner.refresh()
            runner.refresh()
            self.assertEqual(drawn.call_count, 1)
            # index.md and state.json hold the research alone, which no change of the board alters. A runner's
            # first refresh writes them, and a later one neither builds nor reads them. They are taken away
            # here, so that a refresh which handled them would be seen to put them back.
            for path in research:
                path.unlink()
            describe(a, 'Small.root', objective='Prove the root.', investigation='An induction on n.')
            runner.refresh()
            runner.refresh()
            self.assertEqual(drawn.call_count, 2)
            self.assertIn('  Investigation: An induction on n.', view.read_text(encoding='utf-8'))
            describe(a, 'Small.root', objective='Prove the root.', investigation='A telescoping sum.')
            runner.refresh()
            runner.refresh()
            self.assertEqual(drawn.call_count, 3)
            self.assertIn('  Investigation: A telescoping sum.', view.read_text(encoding='utf-8'))
            self.assertFalse(any(path.exists() for path in research))
        self.runner().refresh()
        self.assertTrue(all(path.is_file() for path in research))

    def test_peer_task_carries_the_description_of_the_tasks_work(self):
        runner = self.runner()
        sid, session, job = self.ended(runner, 'attempt')
        describe(runner.session_dir(sid), 'Small.root', objective='Prove the root for every even n.',
                 investigation='Pair the terms.')
        runner.finish(sid, session)
        task = runner.state['jobs'][job['pipeline'] + ':peer']['task']
        self.assertEqual(task['work'], {'objective': 'Prove the root for every even n.', 'investigation': 'Pair the terms.',
                                        'elements': ['Small.root'], 'session': sid})
        self.assertEqual((task['source_role'], task['element'], task['question']), ('attempt', None, None))
        self.assertNotIn('sections', task)

    def test_the_description_of_a_failed_peer_stays_with_its_pipeline_under_the_peer_that_replaces_it(self):
        # A peer can describe the work it develops. When it fails, its job launches another peer, which takes the
        # pipeline's peer slot; what the failed peer described stays the pipeline's until a later one is written.
        runner = self.runner()
        producer = self.session(runner, 'sa')
        describe(producer, 'Small.root', objective='Prove the root.', investigation='Pair the terms.')
        pid = runner.state['jobs'][runner.state['sessions']['sa']['job']]['pipeline']
        runner.state['pipelines'][pid]['stage'] = 'peer'
        key = runner.enqueue('peer', {'source': str(producer), 'source_role': 'attempt'}, pid, pid + ':peer')
        job = runner.state['jobs'][key]
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(key))
            first = job['session']
            describe(runner.session_dir(first), 'Small.root', 'Small.oddSum', objective='Prove the root.',
                     investigation='The peer telescopes instead.')
            runner.retry(job, runner.state['sessions'][first], 'incomplete output', availability=False)
            self.assertTrue(runner.dispatch(key))
        second = job['session']
        pipeline = runner.state['pipelines'][pid]
        self.assertEqual((pipeline['previous_peers'], pipeline['peer']), ([first], second))
        self.assertEqual(job['task']['previous_partial_sessions'], [str(runner.session_dir(first))])
        [row] = board(self.instance, runner.state)
        self.assertEqual((row['work']['session'], row['work']['investigation'], row['elements']),
                         (first, 'The peer telescopes instead.', ['Small.oddSum', 'Small.root']))
        runner.refresh()
        path = self.instance / 'knowledge/board.md'
        self.assertIn(f'  Description source: session folder {first}\n  Objective: Prove the root.', path.read_text(encoding='utf-8'))
        describe(runner.session_dir(second), 'Small.root', objective='Check the telescoping argument.')
        runner.refresh()
        visible = path.read_text(encoding='utf-8')
        self.assertIn(f'  Description source: session folder {second}\n  Objective: Check the telescoping argument.', visible)
        self.assertIn('producer: sa', visible)
        self.assertNotIn(f'  Description source: session folder {first}\n  Objective: Prove the root.', visible)

    # -- a publication that the next runner completes ----------------------------------------------------

    def test_approaches_stay_in_place_when_their_statement_is_no_longer_settled_and_when_it_is_again(self):
        # A review's finding can withdraw the confirmation of the proof through which a statement is settled, and a
        # later one can restore it. Neither moves the approaches tried on the statement: a session that takes it up
        # while it is open finds them where it looks, and so does a search after it is settled again. The entry and
        # the reviews are published by the runner, as in a research.
        self.direct()  # the root is settled
        runner = self.runner()
        self.publish(self.candidate(approaches={'Small/root/induction.md': ENTRY}), engine=runner)
        canon = Canon(self.instance)
        entry = (canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8')
        self.assertEqual(runner.model['elements']['Small.root']['approaches'], ['induction'])

        def tried():
            root = runner.model['elements']['Small.root']
            return ((root['standing'], root['settled'], root['approaches']),
                    (canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'),
                    read_json(canon.root / 'records.json')['Small.root']['approaches'])

        job = runner.state['jobs'][runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})]
        publish_comprehensive(runner, job, comprehensive([finding('The induction step fails.',
                                                                  version=1, invalidates=['Small.root'])]))
        self.assertEqual(tried(), (('not_confirmed', False, ['induction']), entry, ['induction']))
        job = runner.state['jobs'][runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})]
        restored = comprehensive([finding('The induction step holds after all.', status='cleared',
                                          version=1, validates=['Small.root'])])
        publish_comprehensive(runner, job, restored, sid='srestoring')
        self.assertEqual(tried(), (('accepted', True, ['induction']), entry, ['induction']))
        self.assertEqual(list((canon.history / 'Small/root').glob('*approach*')), [])

    def test_a_review_refused_at_publication_while_another_session_is_collected_is_left_alone_in_that_pass(self):
        # A pass collects the sessions that were active when it began (Runner.collect), and collecting a review
        # carries the publication queue forward (Runner.finish). The publication of a review that waited in the
        # queue can so end in the middle of a pass. Here staging fails for the second candidate.
        # A conflict with a concurrent proof would instead send that work to reconciliation.
        # The pass then leaves that review alone. Collected as a session that has just ended, it would be
        # queued again, under a job that is cancelled. Three sessions stand in the order of their launch: a
        # comprehensive review that has ended and is not collected yet, the review of a note, which the pass
        # publishes first, and the review of the candidate whose staging fails.
        runner = self.runner()
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': []}
        key = runner.enqueue('review', task)
        tracing = runner.session_dir('stracing')
        (tracing / 'output').mkdir(parents=True)
        write_json(tracing / 'input.json', {'instance': str(self.instance), 'session': 'stracing', 'role': 'review',
                                            'pipeline': None, 'task': task})
        write_json(tracing / 'output/assessment.json', comprehensive(concerns=[concern('gap', 'Small.root')]))
        (tracing / 'output/feedback.md').write_text('What the tracing found.', encoding='utf-8')
        (tracing / 'cli.stdout.jsonl').write_text(json.dumps(
            {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Tracing done.'}}), encoding='utf-8')
        (tracing / 'cli.stderr.log').write_text('', encoding='utf-8')
        (tracing / 'GO').write_bytes(b'go\n')  # the gate that dispatch opened
        runner.state['sessions']['stracing'] = session_record('stracing', 'review', key, exit_code=0)
        runner.state['jobs'][key].update(status='running', session='stracing')
        late = self.candidate(replace={'Small.root': self.root_text(proof='cases n <;> sorry')},
                              records={'Small/root.md': self.root_record('By cases on $n$.')})
        note = self.note_candidate('The sum grows by one odd number at a time.')
        with patch.object(self, 'drain'):  # the two are queued and carried no further
            self.publish(note, role='explore', question='q0', engine=runner, expect=False)
            self.publish(late, engine=runner, expect=False)
        queued = runner.state['publish_queue'][-1]
        review, job = runner.state['sessions'][queued['session']], runner.state['jobs'][queued['job']]
        # What the runner had recorded of the review when it queued its work (Runner.finish).
        review.update(exit_code=0, retained=True, retention={'cli_activity': True, 'native_activity': False})
        from runner import apply_lean

        def fail_second(stage, candidate, *args):
            if candidate == late:
                raise ValueError('simulated failure applying the second candidate')
            return apply_lean(stage, candidate, *args)

        with patch('runner.apply_lean', side_effect=fail_second):
            runner.collect()
        pipeline = runner.state['pipelines'][job['pipeline']]
        self.assertEqual((review['status'], job['status'], pipeline['stage']), ('failed', 'cancelled', 'peer'))
        self.assertIn('could not be published on the current canon', job['last_error'])
        self.assertIn('simulated failure applying the second candidate', job['last_error'])
        # The comprehensive review was collected in the pass and waits for its turn; nothing else is queued.
        self.assertEqual(runner.state['publish_queue'], [{'session': 'stracing', 'job': key, 'kind': 'review'}])
        # A running job can belong to a reviewer who has finished and cannot act on a message.
        seen = updates(self.reader())
        self.assertEqual(seen['comprehensive_reviews'][0]['status'], 'running')
        self.assertEqual(seen['sessions'], [
            {'session': 'stracing', 'role': 'review', 'pipeline': None, 'status': 'publishing'}])
        self.drain(runner)
        self.assertEqual((runner.state['sessions']['stracing']['status'], review['status']), ('integrated', 'failed'))
        self.assertEqual([j['status'] for j in runner.state['jobs'].values()
                          if j['role'] == 'peer' and j['pipeline'] == pipeline['id']], ['pending'])

    def test_a_review_whose_candidate_goes_to_a_new_peer_is_never_saved_as_waiting_for_another_session(self):
        # A candidate that cannot be published goes to a new peer, and its review is cancelled
        # (Runner.replace_peer). No save on the way holds the review's job as pending. A runner that started
        # from such a state, or a pass made again from it after a lack of memory (Runner.run), would launch
        # another review of the candidate that has just been found unpublishable. Record every real save
        # while simulating a failure to apply an otherwise valid candidate.
        runner = self.runner()
        late = self.candidate(replace={'Small.root': self.root_text(proof='cases n <;> sorry')},
                              records={'Small/root.md': self.root_record('By cases on $n$.')})
        saved, save = [], runner.save

        def noting():
            saved.extend(job['status'] for job in runner.state['jobs'].values()
                         if job['role'] == 'review' and job['task'].get('candidate') == str(late))
            save()

        with patch.object(runner, 'save', side_effect=noting), \
                patch('runner.apply_lean', side_effect=ValueError('simulated staging error')) as apply:
            self.publish(late, engine=runner, expect=False)
        apply.assert_called_once()
        self.assertEqual((saved[0], saved[-1], set(saved)), ('running', 'cancelled', {'running', 'cancelled'}))

    def test_what_python_left_in_a_frozen_candidate_after_its_review_ended_is_no_change_at_its_publication(self):
        # Python leaves the compiled form of a module that a script imports beside the script (canon.DERIVED),
        # and that is no change to a candidate: the check of the review's output removes it before it compares
        # the files (check.check_session). A candidate that its review accepted then waits for its turn to be
        # published, and a session that checks unpublished work can run one of its scripts where it stands.
        # The runner compares the files once more when the turn comes (Runner.advance_build), and it removes
        # such a file first as well. Counted as a change, the file would set the review aside and have the
        # work reviewed or made again. The candidate here is queued, and the file appears before its turn.
        runner = self.runner()
        candidate = self.note_candidate('The sum grows by one odd number at a time.')
        with patch.object(self, 'drain'):  # the candidate is queued and carried no further
            self.publish(candidate, role='explore', question='q0', engine=runner, expect=False)
        queued = runner.state['publish_queue'][-1]
        review, job = runner.state['sessions'][queued['session']], runner.state['jobs'][queued['job']]
        left = candidate / '__pycache__/table.cpython-312.pyc'
        left.parent.mkdir()
        left.write_bytes(b'compiled')
        self.drain(runner)
        self.assertEqual((review['status'], job['status'], runner.state['pipelines'][job['pipeline']]['stage']),
                         ('integrated', 'done', 'done'))
        self.assertFalse(left.parent.exists())

    def test_the_stage_of_a_publication_that_is_given_up_for_a_changed_candidate_is_removed(self):
        # A publication can come to its staging step a second time: after a build that ended early, after a change
        # of the extraction, or in a runner that started after the stage was made and before its build was saved
        # (Runner.advance_build). The copy of the canon's modules that the earlier pass made then stands under
        # runner/stage-<event>. Where the candidate is found changed at that step, the publication is given up and
        # its work goes to a new peer, so nothing names that stage again, and the runner removes it. The runner
        # that ended is simulated at apply_lean, after copying the library for a proof replacement.
        runner = self.runner()
        candidate = self.candidate(replace={'Small.root': self.root_text(proof='cases n <;> sorry')},
                                   records={'Small/root.md': self.root_record('By cases on $n$.')})
        with patch.object(self, 'drain'):  # the candidate is queued and carried no further
            self.publish(candidate, engine=runner, expect=False)
        job = runner.state['jobs'][runner.state['publish_queue'][-1]['job']]
        with patch('runner.apply_lean', side_effect=RuntimeError('simulated end of the runner')), \
                self.assertRaisesRegex(RuntimeError, 'simulated'):
            runner.publish()
        [stage] = (self.instance / 'runner').glob('stage-*')
        self.assertTrue((stage / 'lean').is_dir())
        (candidate / 'late.md').write_text('Written after the candidate was frozen.', encoding='utf-8')
        runner.publish()
        # The publication was given up for the changed candidate, and its stage went with it.
        self.assertIsNone(runner.state['publication'])
        self.assertEqual((job['status'], runner.state['pipelines'][job['pipeline']]['stage']), ('cancelled', 'peer'))
        self.assertFalse(stage.exists())

    # -- launch spacing, exploration requests and priority ----------------------------------------------

    def test_attempts_and_explorations_share_one_spacing(self):
        self.split()  # sumZero and sumSucc are work that remains
        runner = self.runner()
        self.assertEqual(runner.settings['launch_interval'], 180)
        with self.mock_launch(runner):
            runner.schedule()
            runner.schedule()
            self.assertEqual((len(self.launched(runner, 'attempt')), len(self.launched(runner, 'explore'))), (1, 0))
            # The attempt launch requested an exploration, which waits for the same interval.
            self.assertTrue(runner.state['explore_requested'])
            # The spacing survives a restart.
            runner = self.runner()
            runner.schedule()
            self.assertEqual((len(self.launched(runner, 'attempt')), len(self.launched(runner, 'explore'))), (1, 0))
            runner.state['last_launch'] -= 181
            runner.schedule()
            # The requested exploration goes ahead of the next attempt and restarts the interval.
            self.assertEqual((len(self.launched(runner, 'attempt')), len(self.launched(runner, 'explore'))), (1, 1))
            self.assertFalse(runner.state['explore_requested'])
            runner.state['last_launch'] -= 181
            runner.schedule()
            attempts = self.launched(runner, 'attempt')
            self.assertEqual((len(attempts), len(self.launched(runner, 'explore'))), (2, 1))

    def test_waiting_attempt_and_exploration_jobs_also_keep_the_shared_spacing(self):
        # Pending or retried jobs launch from dispatch_pending(), not schedule(); they wait too.
        self.split()
        runner = self.runner()
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(runner.producer('attempt')))
            explore = runner.producer('explore')
            runner.dispatch_pending()
            self.assertEqual(runner.state['jobs'][explore]['status'], 'pending')
            runner.state['last_launch'] -= 181
            runner.dispatch_pending()
            self.assertEqual(runner.state['jobs'][explore]['status'], 'running')
            attempt = runner.producer('attempt')
            runner.dispatch_pending()
            self.assertEqual(runner.state['jobs'][attempt]['status'], 'pending')
            runner.state['last_launch'] -= 181
            runner.dispatch_pending()
            self.assertEqual(runner.state['jobs'][attempt]['status'], 'running')
        self.assertEqual((len(self.launched(runner, 'attempt')), len(self.launched(runner, 'explore'))), (2, 1))

    def test_periodic_exploration_survives_restart_and_coalesces_requests(self):
        runner = self.runner()
        # Every attempt launch requests exploration by default; a longer cadence shows the counting.
        self.assertEqual(runner.settings['explore_every'], 1)
        runner.settings['explore_every'] = 3
        write_json(self.instance / 'settings.json', runner.settings)

        def launch_attempt():
            # The launch alone counts; whether the attempt later describes its work does not matter.
            self.assertTrue(runner.dispatch(runner.producer('attempt')))

        self.assertIs(runner.state['explore_requested'], False)
        with patch('runner.subprocess.Popen'), patch('runner.process_identity', return_value=None):
            for expected in (1, 2):
                launch_attempt()
                self.assertEqual(runner.state['attempt_launches'], expected)
                self.assertIs(runner.state['explore_requested'], False)

            runner = self.runner()
            self.assertEqual(runner.state['attempt_launches'], 2)
            self.assertIs(runner.state['explore_requested'], False)
            for expected in (3, 4, 5, 6):
                launch_attempt()
                self.assertEqual(runner.state['attempt_launches'], expected)
                self.assertIs(runner.state['explore_requested'], True)

            runner = self.runner()
            self.assertEqual(runner.state['attempt_launches'], 6)
            self.assertIs(runner.state['explore_requested'], True)
            self.assertTrue(runner.dispatch(runner.producer('explore')))
            self.assertEqual(runner.state['attempt_launches'], 6)
            self.assertIs(runner.state['explore_requested'], False)
            launch_attempt()
            self.assertEqual(runner.state['attempt_launches'], 7)
            self.assertIs(runner.state['explore_requested'], False)

    def test_a_review_waiting_for_a_model_pauses_fresh_attempts_even_with_free_slots(self):
        # A waiting review pauses new producers. A continuation can still use the other provider.
        runner = self.runner()
        runner.settings['launch_interval'] = 0  # launch spacing has its own test
        runner.settings['roles']['review'] = [{'model': 'codex/gpt-6.1-sol', 'effort': 'xhigh'}]
        runner.state['blocks']['provider:codex'] = {'until': 10**12}
        review = runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})
        with self.mock_launch(runner):
            runner.schedule()
        self.assertEqual(runner.state['jobs'][review]['status'], 'pending')
        self.assertEqual(runner.active(), [])
        self.assertGreater(runner.room(), 0)
        fresh = runner.state['jobs'][runner.producer('attempt')]
        self.assertEqual(runner.held(fresh), 'backlog')
        earlier = runner.session_dir('searlier')
        earlier.mkdir()
        fresh['task']['continues'] = [str(earlier)]
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual([s['role'] for _, s in runner.active()], ['attempt'])

    def test_waiting_organizer_does_not_block_attempt_while_another_organizer_runs(self):
        runner = self.runner()
        runner.settings['max_sessions'] = 3
        runner.settings['launch_interval'] = 0  # launch spacing has its own test
        first = runner.enqueue('organizer', {})
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(first))
            second = runner.enqueue('organizer', {})
            self.assertTrue(runner.dispatch(runner.producer('explore')))
            runner.schedule()
        self.assertEqual(runner.state['jobs'][first]['status'], 'running')
        self.assertEqual(runner.state['jobs'][second]['status'], 'pending')
        self.assertCountEqual([s['role'] for _, s in runner.active()], ['organizer', 'explore', 'attempt'])

    def test_a_waiting_comprehensive_review_pauses_attempts_until_it_launches(self):
        # Comprehensive reviews launch one at a time. The second counts as backlog until dispatch.
        runner = self.runner()
        runner.settings['max_sessions'] = 3
        runner.settings['launch_interval'] = 0  # launch spacing has its own test
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': []}
        first = runner.enqueue('review', dict(task))
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(first))
            second = runner.enqueue('review', dict(task))
            self.assertTrue(runner.dispatch(runner.producer('explore')))
            runner.schedule()
            self.assertEqual(runner.state['jobs'][first]['status'], 'running')
            self.assertEqual(runner.state['jobs'][second]['status'], 'pending')
            self.assertCountEqual([s['role'] for _, s in runner.active()], ['review', 'explore'])
            self.assertGreater(runner.room(), 0)
            self.release_slot(runner, runner.state['jobs'][first])
            runner.schedule()
        self.assertEqual(runner.state['jobs'][second]['status'], 'running')
        self.assertCountEqual([s['role'] for _, s in runner.active()], ['review', 'explore', 'attempt'])

    def test_ready_jobs_dispatch_in_the_complete_role_priority_order(self):
        self.half()  # sumZero waits for its formal proof, and sumSucc remains for the attempt
        runner = self.runner()
        runner.settings['max_sessions'] = 1
        runner.settings['launch_interval'] = 0  # launch spacing has its own test
        before = len(runner.state['sessions'])
        # Reverse insertion order makes dictionary order an incorrect scheduler.
        runner.producer('attempt')
        runner.producer('explore')
        runner.producer('formalizer', {'element': 'Small.sumZero', 'previous_changes': []})
        runner.enqueue('peer', {'source': str(self.instance / 'sessions/source'), 'source_role': 'attempt'})
        runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})
        runner.enqueue('organizer', {})
        with self.mock_launch(runner):
            for expected in ('organizer', 'review', 'peer', 'formalizer', 'explore', 'attempt'):
                with self.subTest(role=expected):
                    runner.dispatch_pending()
                    active = runner.active()
                    self.assertEqual([s['role'] for _, s in active], [expected])
                    sid, session = active[0]
                    self.assertEqual(read_json(runner.session_dir(sid) / 'input.json')['role'], expected)
                    count = len(runner.state['sessions'])
                    runner.dispatch_pending()
                    self.assertEqual(len(runner.state['sessions']), count)
                    self.release_slot(runner, runner.state['jobs'][session['job']])
        self.assertEqual(len(runner.state['sessions']) - before, 6)
        self.assertTrue(all(j['status'] == 'done' for j in runner.state['jobs'].values()))
        # The last launch, the attempt, requests the next exploration (explore_every 1).
        self.assertTrue(runner.state['explore_requested'])

    def release_slot(self, runner, job):
        """Close a running job and its session, so that the slot they held is free; lifecycle handoffs have
        their own tests."""
        runner.state['sessions'][job['session']]['status'] = 'integrated'
        job['status'] = 'done'
        if job['pipeline']:
            runner.state['pipelines'][job['pipeline']]['stage'] = 'done'
        runner.save()

    def handed_over(self, runner):
        """An attempt that held the one slot of the runner and handed its task over while a comprehensive
        review waited for a slot: the job of the attempt, which waits for the session that continues it, and
        the job of the review. Called while the launch of a host is replaced."""
        runner.settings['max_sessions'] = 1
        job = runner.state['jobs'][runner.producer('attempt')]
        self.assertTrue(runner.dispatch(job['id']))
        review = runner.state['jobs'][runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [],
                                                                'conflicts': []})]
        runner.schedule()
        self.assertEqual(review['status'], 'pending')
        # The attempt's conversation fills, and its host authorizes the end on the basis of a hand-over, which
        # test_ending follows through a host. The runner collects the session.
        first = job['session']
        authorize(runner.session_dir(first), {'maximum': 3, 'resumptions': 0, 'request': None}, 'worker',
                  'handed_over', 'The conversation is nearly full; the task goes on in a new session.')
        runner.finish(first, runner.state['sessions'][first])
        self.assertEqual((job['status'], job['task']['continues']), ('pending', [str(runner.session_dir(first))]))
        self.assertEqual(runner.active(), [])
        return job, review

    def test_a_task_that_was_handed_over_takes_the_freed_slot_ahead_of_a_waiting_review(self):
        # The sessions that hand a task on are one stage, and one long session would have kept its slot. So
        # the job that waits for the next of them is offered a slot before every role, here an attempt, the
        # last of the roles, before a review. The pass is the one the runner makes after
        # it has collected the session (tick): what is due is queued and what waits is launched.
        runner = self.runner()
        with self.mock_launch(runner):
            job, review = self.handed_over(runner)
            runner.schedule()
            self.assertEqual((job['status'], review['status']), ('running', 'pending'))
            self.assertEqual([s['job'] for _, s in runner.active()], [job['id']])
            # The review has lost nothing but that one slot: the next slot that opens is its own.
            self.release_slot(runner, job)
            runner.schedule()
            self.assertEqual(review['status'], 'running')
            self.assertEqual([s['job'] for _, s in runner.active()], [review['id']])

    def test_a_task_that_was_handed_over_and_cannot_launch_leaves_the_slot_to_the_work_after_it(self):
        # Being first in the order reserves nothing for a job that has no model to launch on: it is passed
        # by, as such a job of any role is, and the slot goes to the next job that can launch.
        runner = self.runner()
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': []}
        with self.mock_launch(runner):
            job, review = self.handed_over(runner)
            # No model of the attempt's role is available, and a review has another.
            runner.settings['roles']['attempt'] = [{'model': 'codex/gpt-6.1-sol', 'effort': 'xhigh'}]
            runner.state['blocks']['provider:codex'] = {'until': 10**12}
            runner.schedule()
            self.assertEqual((job['status'], review['status']), ('pending', 'running'))
            # With a model and a slot the task goes on. The session that continues it then ends without having
            # left anything, so its job waits out a delay (retry), with its count of retries as it was set, and
            # the task still names the session that handed it over. A job keeps a slot through its delay only
            # while it has a model to launch on (Runner.delayed): with the model blocked again, the job is
            # passed by and the slot goes to the review that waits.
            runner.state['blocks'].clear()
            self.release_slot(runner, review)
            runner.schedule()
            self.assertEqual(job['status'], 'running')
            second = job['session']
            runner.finish(second, runner.state['sessions'][second])
            self.assertEqual((job['status'], job['retries'], len(job['task']['continues'])), ('pending', 1, 1))
            self.assertGreater(job['not_before'], time.time())
            runner.state['blocks']['provider:codex'] = {'until': 10**12}
            other = runner.state['jobs'][runner.enqueue('review', dict(task))]
            runner.schedule()
            self.assertEqual((job['status'], job['retries'], other['status']), ('pending', 1, 'running'))

    def test_a_job_that_waits_out_the_delay_of_a_failure_keeps_its_slot(self):
        # A session that is cut off leaves its job waiting out a delay (Runner.retry). The slot of that session
        # stays the job's for that time: the job is counted with the active sessions (Runner.delayed), so the
        # slot goes neither to waiting work that comes after the job in the order nor to a new attempt or
        # exploration. Either would hold it for as long as its session ran, and the job, its delay over, would
        # wait for that session to end. The attempt here continues a task that was handed over, so it comes
        # before every other job, and ends without having left anything. The runner has the one slot, a review
        # waits for it, and an exploration is requested and could launch.
        runner = self.runner()
        runner.settings['launch_interval'] = 0  # launch spacing has its own test
        with self.mock_launch(runner):
            job, review = self.handed_over(runner)
            runner.schedule()
            self.assertEqual((job['status'], review['status']), ('running', 'pending'))
            second = job['session']
            runner.finish(second, runner.state['sessions'][second])
            self.assertEqual((job['status'], job['retries']), ('pending', 1))
            self.assertGreater(job['not_before'], time.time())
            self.assertTrue(runner.state['explore_requested'] and runner.question_slot())
            jobs = set(runner.state['jobs'])
            runner.schedule()
            # The one slot is the job's: the review still waits, and nothing new was created or launched.
            self.assertEqual((job['status'], review['status'], runner.active()), ('pending', 'pending', []))
            self.assertEqual(set(runner.state['jobs']), jobs)
            # When the delay is over, the task goes on in the slot it kept.
            job['not_before'] = 0
            runner.schedule()
            self.assertEqual((job['status'], review['status']), ('running', 'pending'))
            self.assertEqual([s['job'] for _, s in runner.active()], [job['id']])

    def test_a_job_that_waits_out_a_delay_does_not_hold_back_the_work_before_it_in_the_order(self):
        # The slot that a job keeps through its delay is kept from the work that would be offered a slot after
        # it. A job that comes before it in the order would be offered the slot first when the delay is over
        # as well: held back until then, it would leave the slot empty through the delay and take it at the
        # end, and the waiting job would be no better off. The runner has the one slot. An organizer failed
        # the check of its output (Runner.finish), and its job waits out the delay.
        runner = self.runner()
        runner.settings['max_sessions'] = 1
        job = runner.state['jobs'][runner.enqueue('organizer', {})]
        runner.retry(job, {'id': 'sorganizer', 'model': 'codex/gpt-6.1-sol', 'provider': 'codex'},
                     'incomplete output', availability=False)
        self.assertGreater(job['not_before'], time.time())
        with self.mock_launch(runner):
            # A new attempt comes after every waiting job, so the slot is kept from it.
            jobs = set(runner.state['jobs'])
            runner.schedule()
            self.assertEqual((set(runner.state['jobs']), runner.active()), (jobs, []))
            # A continuing review comes before even an organizer starting a new task.
            earlier = runner.session_dir('sreview')
            earlier.mkdir()
            review = runner.state['jobs'][runner.enqueue('review', {'kind': 'comprehensive', 'concerns': [],
                                                                    'conflicts': [], 'continues': [str(earlier)]})]
            runner.schedule()
            self.assertEqual((job['status'], review['status']), ('pending', 'running'))
            self.assertEqual([s['job'] for _, s in runner.active()], [review['id']])

    def test_eligible_exploration_precedes_a_pending_attempt_retry(self):
        runner = self.runner()
        runner.settings['max_sessions'] = 1
        sid, session, job = self.ended(runner, 'attempt')
        runner.retry(job, session, 'launch ended without research')
        job['not_before'] = 0
        runner.state['explore_requested'] = True
        self.assertIsNotNone(runner.selection('attempt'))
        self.assertIsNotNone(runner.selection('explore'))
        with self.mock_launch(runner):
            runner.schedule()
        self.assertEqual([s['role'] for _, s in runner.active()], ['explore'])
        self.assertEqual(job['status'], 'pending')
        self.assertFalse(runner.state['explore_requested'])
        self.assertEqual(sum(p['role'] == 'explore' and p['stage'] != 'done'
                             for p in runner.state['pipelines'].values()), 1)

    def test_exploration_in_peer_keeps_its_question_and_does_not_hold_a_pending_attempt(self):
        runner = self.runner()
        runner.settings['max_sessions'] = 1
        # The first attempt must not replace a request lost while q0 was occupied.
        runner.settings['explore_every'] = 2
        previous = runner.producer('explore')
        runner.state['jobs'][previous]['status'] = 'done'
        pipeline = runner.state['pipelines'][runner.state['jobs'][previous]['pipeline']]
        pipeline.update(stage='peer', producer='sprevious')
        runner.session_dir('sprevious').mkdir()
        write_json(runner.session_dir('sprevious') / 'declaration.json',
                   {'question': {'id': 'q0', 'at': 1, 'by': 'runner'}, 'at': 1})
        attempt = runner.producer('attempt')
        runner.state['explore_requested'] = True
        # The only question is occupied through peer and review, so no explorer can launch;
        # the request stays in force and the attempt is not held for it.
        self.assertFalse(runner.question_slot())
        with self.mock_launch(runner):
            runner.schedule()
        self.assertEqual([s['role'] for _, s in runner.active()], ['attempt'])
        self.assertEqual(runner.state['jobs'][attempt]['status'], 'running')
        self.assertEqual(pipeline['stage'], 'peer')
        self.assertTrue(runner.state['explore_requested'])
        self.assertEqual(sum(p['role'] == 'explore' and p['stage'] != 'done'
                             for p in runner.state['pipelines'].values()), 1)

    # -- attempts launch while work remains for the root ----------------------------------------------------

    def test_attempt_retry_launches_while_the_work_under_way_names_every_element_that_remains(self):
        # The work under way holds nothing. The root, the only element that remains, is the objective of an
        # attempt and of a peer and the statement of a formalizer, and a waiting attempt is launched all the same:
        # whether it would reproduce their mathematics is its own judgment (finish_no_research).
        runner = self.runner()
        runner.settings['max_sessions'] = 4
        sid, session, job = self.without_material(runner)
        runner.finish(sid, session)
        self.assertEqual(job['status'], 'pending')
        job['not_before'] = 0
        runner.state['blocks'].clear()
        holder = self.session(runner, 'sholder')
        describe(holder, 'Small.root', objective='Prove the root.')
        self.peer_session(runner, 'sholder', 'speer')
        describe(runner.session_dir('speer'), 'Small.root', objective='Prove the root.', investigation='The peer goes on.')
        formalizer = runner.state['jobs'][runner.producer('formalizer', {'element': 'Small.root'})]
        formalizer['status'] = 'done'
        runner.save()
        self.assertEqual(runner.model['remaining'], ['Small.root'])
        self.assertEqual({row['role']: row['elements'] for row in board(self.instance, runner.state)},
                         {'attempt': ['Small.root'], 'formalizer': ['Small.root']})
        before = set(runner.state['sessions'])
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        self.assertEqual(set(runner.state['sessions']) - before, {job['session']})

    def test_attempt_retry_waits_when_no_work_remains_for_the_root(self):
        runner = self.runner()
        runner.settings['max_sessions'] = 2
        sid, session, job = self.without_material(runner)
        runner.finish(sid, session)
        self.assertEqual(job['status'], 'pending')
        job['not_before'] = 0
        runner.state['blocks'].clear()
        runner.save()
        self.replace_proof('Small.root', self.root_text(), 'By induction on $n$, comparing consecutive squares.', engine=runner)
        self.assertEqual((runner.model['root_state'], runner.model['remaining']), ('informal_proved', []))
        self.assertFalse(runner.state['complete'])
        with self.mock_launch(runner):
            self.assertTrue(runner.dispatch(runner.producer('explore')))
            runner.state['last_launch'] -= runner.settings['launch_interval'] + 1
            self.assertTrue(runner.launch_due())
            self.assertEqual(runner.room(), 1)
            before = set(runner.state['sessions'])
            runner.dispatch_pending()
        self.assertEqual(set(runner.state['sessions']), before)
        self.assertEqual(job['status'], 'pending')
        self.assertEqual([s['role'] for _, s in runner.active()], ['explore'])

    def test_spare_capacity_explores_and_formalizes_when_no_work_remains_for_the_root(self):
        # Spare capacity requests exploration whether elements are occupied or none remains.
        self.direct()
        runner = self.runner()
        runner.settings['max_sessions'] = 2
        with self.mock_launch(runner):
            runner.schedule()
        self.assertCountEqual([s['role'] for _, s in runner.active()], ['formalizer', 'explore'])
        self.assertFalse(any(p['role'] == 'attempt' and p['stage'] != 'done' for p in runner.state['pipelines'].values()))
        self.assertFalse(runner.state['explore_requested'])

    def test_a_solved_root_cancels_waiting_attempts_and_explorations(self):
        self.formal()
        runner = self.runner()
        attempt, explore = runner.producer('attempt'), runner.producer('explore')
        runner.check_root()  # an earlier pass compared the settled root with the first commit; no process starts below
        with self.mock_launch(runner):
            runner.tick()
        self.assertTrue(runner.state['complete'])
        self.assertEqual([runner.state['jobs'][key]['status'] for key in (attempt, explore)], ['cancelled', 'cancelled'])
        self.assertEqual(runner.active(), [])
        self.assertTrue(all(p['stage'] == 'done' for p in runner.state['pipelines'].values()))

    # -- organizer batches -----------------------------------------------------------------------------

    def test_organizer_batch_is_the_changes_published_and_not_yet_organized_at_its_launch(self):
        self.configure(organizer_every_records=2)
        first, _ = self.note('The sum grows by one odd number at a time.')
        runner = self.runner()
        runner.populate()
        # The organizer is due after the configured number of changes not yet in a batch.
        self.assertFalse(any(j['role'] == 'organizer' for j in runner.state['jobs'].values()))
        second, _ = self.note('Each step completes a square.', engine=runner)
        runner.populate()
        runner.populate()
        [job] = [j for j in runner.state['jobs'].values() if j['role'] == 'organizer']
        self.assertEqual(job['task'], {})
        # A change that arrives while the organizer waits for its launch belongs to its batch.
        third, _ = self.note('The squares are consecutive.', engine=runner)
        batch = [first, second, third]
        runner.session_dir('sorganizer').mkdir()
        runner.make_pack('sorganizer', job)
        self.assertEqual(read_json(runner.session_dir('sorganizer') / 'input.json')['task']['batch'], batch)
        # One that arrives while it works belongs to the next batch, also where the job launches another session.
        fourth, _ = self.note('Two consecutive squares differ by an odd number.', engine=runner)
        runner.session_dir('sretry').mkdir()
        runner.make_pack('sretry', job)
        self.assertEqual(job['task']['batch'], batch)
        job['status'] = 'done'
        self.organize(batch=batch, engine=runner)
        self.assertEqual(sorted(runner.model['organized']), sorted(batch))
        self.assertEqual([cid for cid in runner.model['changes'] if cid not in runner.model['organized']], [fourth])
        runner.populate()
        self.assertFalse(any(j['role'] == 'organizer' and j['status'] == 'pending' for j in runner.state['jobs'].values()))

    # -- formalizers ------------------------------------------------------------------------------------

    def formalizers(self, runner):
        return [(p['element'], p['stage']) for p in runner.state['pipelines'].values() if p['role'] == 'formalizer']

    def test_a_formalizer_is_sent_for_each_statement_ready_for_its_formal_proof(self):
        self.half()
        runner = self.runner()
        runner.populate()
        runner.populate()
        # sumTwo is settled, and the root does not rest on it; the root itself is not settled yet.
        self.assertEqual(self.formalizers(runner), [('Small.sumZero', 'producing')])
        job = next(j for j in runner.state['jobs'].values() if j['role'] == 'formalizer')
        self.assertEqual(job['task'], {'element': 'Small.sumZero', 'previous_changes': []})
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        # The board shows the assigned statement from the pipeline; nothing is declared for the formalizer.
        self.assertFalse((runner.session_dir(job['session']) / 'declaration.json').exists())
        row = next(r for r in board(self.instance, runner.state) if r['role'] == 'formalizer')
        self.assertEqual((row['element'], row['elements'], row['work'], row['stage']),
                         ('Small.sumZero', ['Small.sumZero'], None, 'producing'))
        self.assertEqual(read_json(runner.session_dir(job['session']) / 'input.json')['task']['element'], 'Small.sumZero')

    def test_a_formalizer_whose_element_is_no_longer_ready_is_cancelled_at_dispatch(self):
        self.half()
        runner = self.runner()
        runner.populate()
        ready = next(j for j in runner.state['jobs'].values() if j['role'] == 'formalizer')
        # A job for a settled statement the root does not rest on, and one whose proof a finding withdrew.
        stray = runner.producer('formalizer', {'element': 'Small.sumTwo', 'previous_changes': []})
        self.event('v1', 'review', comprehensive([finding('The empty sum was miscounted.',
                                                          version=2, invalidates=['Small.sumZero'])]))
        runner.model = replay(self.instance)
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual((runner.state['jobs'][stray]['status'], ready['status']), ('cancelled', 'cancelled'))
        self.assertEqual(sorted(self.formalizers(runner)), [('Small.sumTwo', 'done'), ('Small.sumZero', 'done')])
        self.assertFalse(self.launched(runner, 'formalizer'))
        runner.populate()
        self.assertFalse([j for j in runner.state['jobs'].values() if j['role'] == 'formalizer' and j['status'] == 'pending'])

    def test_a_formalizer_of_another_proof_holds_the_statement_that_proof_proves(self):
        second_proof(self)  # the root is settled through rootAlt alone, which has no formal proof
        runner = self.runner()
        runner.populate()
        job = next(j for j in runner.state['jobs'].values() if j['role'] == 'formalizer')
        self.assertEqual(job['task'], {'element': 'Small.rootAlt', 'previous_changes': []})
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        # The board shows the statement the proof proves, which is what the formalizer settles formally.
        row = next(r for r in board(self.instance, runner.state) if r['role'] == 'formalizer')
        self.assertEqual((row['element'], row['elements']), ('Small.root', ['Small.root']))
        folder = runner.session_dir(job['session'])
        self.assertEqual(read_json(folder / 'input.json')['task']['element'], 'Small.rootAlt')
        guide = (folder / 'pack.md').read_text(encoding='utf-8').split('<!-- begin roles/formalizer.md -->')[1]
        guide = guide.split('<!-- end roles/formalizer.md -->')[0]
        self.assertIn("`element` gives the statement’s own current name", guide)
        self.assertIn("`elements` includes the statement’s name", guide)
        self.assertIn('any current names in a peer’s description', guide)
        # A peer can name a different declaration in the same pipeline. The first item in the sorted
        # list is now the definition the peer is investigating, while the assignment stays the root.
        peer = self.peer_session(runner, job['session'], 'speer')
        describe(peer, 'Small.oddSum', investigation='Unfold the sum.')
        current = next(r for r in updates(peer)['board'] if r['pipeline'] == job['pipeline'])
        self.assertEqual(current['work']['elements'], ['Small.oddSum'])
        self.assertEqual(current['element'], 'Small.root')
        self.assertEqual(current['elements'], ['Small.oddSum', 'Small.root'])

    def test_one_formalizer_at_a_time_holds_a_statement_whichever_of_its_proofs_is_to_be_formalized(self):
        # The root's own proof and rootAlt both settle the root. A finding withdraws the own proof, so rootAlt is
        # the proof to formalize, and its formalizer holds the root whole.
        self.direct()
        publish_second_proof(self)
        self.event('v1', 'review', comprehensive([finding('The induction step fails.',
                                                          version=1, invalidates=['Small.root'])]))
        runner = self.runner()
        runner.populate()
        job = next(j for j in runner.state['jobs'].values() if j['role'] == 'formalizer')
        self.assertEqual(job['task']['element'], 'Small.rootAlt')
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        # A later review restores the own proof, which comes first again. The formalizer at work still holds the
        # root whole, so no second formalizer is sent to the same statement.
        self.event('v2', 'review', comprehensive([finding('The induction step holds.', version=1, validates=['Small.root'])]))
        runner.model = replay(self.instance)
        self.assertEqual(runner.model['formalizable'], ['Small.root'])
        runner.populate()
        self.assertEqual(self.formalizers(runner), [('Small.rootAlt', 'producing')])
        # The formalizer's conversation fills, and it hands its task over. The job is work under way and no new
        # launch: the session that continues it is launched although rootAlt is no longer the proof a new formalizer
        # would be given, its pipeline still shows the root on the board, and no second formalizer is sent.
        first = job['session']
        authorize(runner.session_dir(first), {'maximum': 3, 'resumptions': 0, 'request': None}, 'worker',
                  'handed_over', 'The conversation is nearly full; the task goes on in a new session.')
        runner.finish(first, runner.state['sessions'][first])
        self.assertEqual((job['status'], job['task']['continues']), ('pending', [str(runner.session_dir(first))]))
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        self.assertNotEqual(job['session'], first)
        row = next(r for r in board(self.instance, runner.state) if r['role'] == 'formalizer')
        self.assertEqual((row['session'], row['elements']), (job['session'], ['Small.root']))
        runner.populate()
        self.assertEqual(self.formalizers(runner), [('Small.rootAlt', 'producing')])

    def test_the_root_waits_for_the_formal_proofs_of_what_its_proof_names(self):
        self.proved()
        runner = self.runner()
        runner.populate()
        self.assertEqual(sorted(self.formalizers(runner)), [('Small.sumSucc', 'producing'), ('Small.sumZero', 'producing')])

    def test_formalization_has_no_round_cap_and_carries_the_earlier_changes(self):
        self.direct()
        runner = self.runner()
        for i in range(30):
            runner.state['pipelines']['old' + str(i)] = {'id': 'old' + str(i), 'role': 'formalizer', 'stage': 'done',
                                                         'element': 'Small.root', 'record': 'c' + str(i)}
        runner.state['pipelines']['other'] = {'id': 'other', 'role': 'formalizer', 'stage': 'done',
                                              'element': 'Small.sumZero', 'record': 'cother'}
        # What a formalizer submitted while its task went on is published from a pipeline of its own, which the
        # runner makes with the pipeline of that task named under `submission` (Runner.take_submission). The
        # change published from it is among the earlier changes of the element as well: here the one that the
        # task old0 submitted. Three others are not: one that the formalizer of another element submitted, one
        # that the operator submitted, and a submission of the task old1 that is not published yet.
        for number, (task, record) in enumerate((('old0', 'csubmitted'), ('other', 'celsewhere'),
                                                 (None, 'coperator'), ('old1', None))):
            runner.take_submission(f'request{number}.json', f'ssubmitted{number}',
                                   {'by': 'sformalizer', 'role': 'formalizer', 'task': task, 'reason': None} if task
                                   else {'by': 'operator', 'role': None, 'task': None, 'reason': 'Repairs of texts.'})
            if record:
                # As the publication of its change leaves the pipeline (Runner.publish).
                list(runner.state['pipelines'].values())[-1].update(stage='done', record=record)
        # A review wanted something repaired in the submitted change, and what a peer made of it is among them too.
        submitted = next(pid for pid, p in runner.state['pipelines'].items() if p['record'] == 'csubmitted')
        runner.take_submission('sreview:repairs', 'ssubmitted4',
                               {'by': 'sreview', 'role': 'review', 'task': submitted, 'reason': None})
        list(runner.state['pipelines'].values())[-1].update(stage='done', record='crepaired')
        runner.populate()
        job = next(j for j in runner.state['jobs'].values() if j['role'] == 'formalizer' and j['status'] == 'pending')
        self.assertEqual(job['task'], {'element': 'Small.root',
                                       'previous_changes': ['c' + str(i) for i in range(30)] + ['csubmitted', 'crepaired']})

    # -- comprehensive review ---------------------------------------------------------------------------

    def test_replacement_review_receives_only_the_outstanding_objections_to_its_proof(self):
        self.event('v1', 'review', comprehensive(concerns=[
            concern('zero', 'Small.root'), concern('domain', 'Small.root', version='statement'),
            concern('written', 'Small.root'), concern('other', 'Small.oddSum')]))
        self.event('v2', 'review', comprehensive([finding(
            'The record states the base case.', 'cleared', ['v1/written'], proof_versions={'Small.root': 0})]))
        runner = self.runner()
        task = {'kind': 'candidate', 'replacements': ['Small.root']}
        job = {'role': 'review', 'pipeline': 'p', 'task': task}
        with patch('context.assemble') as assemble:
            runner.make_pack('sreview', job)
        self.assertEqual(assemble.call_args.args[4]['concern_targets'], {'v1/zero': ['Small.root']})

    def test_published_comprehensive_review_is_not_reassigned_for_its_open_concern(self):
        self.event('v1', 'review', comprehensive(concerns=[concern('gap', 'Small.root')]))
        runner = self.runner()
        runner.populate()
        runner.populate()
        [job] = comprehensive_jobs(runner)
        self.assertEqual((job['task']['concerns'], job['task']['conflicts']), (['v1/gap'], []))
        with patch('context.assemble'):
            runner.make_pack('scomprehensive', job)
        self.assertEqual(job['task']['concern_targets'], {'v1/gap': ['Small.root']})
        # The review could not settle the concern, so the concern itself stays open.
        publish_comprehensive(runner, job, comprehensive([finding(
            'Still checking zero.', status='undetermined', concerns=['v1/gap'], proof_versions={'Small.root': 0})]))
        self.assertEqual(runner.model['concerns']['v1/gap']['status'], 'undetermined')
        self.assertEqual(runner.state['processed_concerns'], ['v1/gap'])
        runner.populate()
        self.assertEqual([j['id'] for j in comprehensive_jobs(runner)], [job['id']])
        # A concern raised afterwards is a new cause.
        self.event('v2', 'review', comprehensive(concerns=[concern('later', 'Small.root')]))
        runner.model = replay(self.instance)
        runner.populate()
        self.assertEqual([j['task']['concerns'] for j in comprehensive_jobs(runner) if j['status'] == 'pending'],
                         [['v2/later']])

    def test_a_cleared_concern_is_not_assigned(self):
        self.event('v1', 'review', comprehensive(concerns=[concern('gap', 'Small.root')]))
        self.event('v2', 'review', comprehensive([finding('The case holds.', status='cleared', concerns=['v1/gap'],
                                                          proof_versions={'Small.root': 0})]))
        runner = self.runner()
        runner.populate()
        self.assertEqual(comprehensive_jobs(runner), [])

    def test_an_automatic_withdrawal_preserves_concerns_named_by_review(self):
        self.direct()
        folder = self.note_candidate('A separate check of the induction.')
        assessment = self.verdicts(folder)
        assessment['concerns'] = [concern(key, 'Small.root') for key in ('withdrawal-0', 'withdrawal-0-1')]
        assessment['findings'] = [finding('The step fails.', version=1, invalidates=['Small.root'])]
        change, _ = self.publish(folder, assessment, role='explore', question='q0')
        raised = replay(self.instance)['concerns']
        for item in assessment['concerns']:
            self.assertEqual(raised[change + '/' + item['id']]['reason'], item['reason'])
        self.assertEqual(raised[change + '/withdrawal-0-2']['reason'], 'The step fails.')

    def test_candidate_review_withdrawal_without_a_named_concern_opens_a_comprehensive_review(self):
        self.direct()
        folder = self.note_candidate('The induction was read again.')
        assessment = self.verdicts(folder)
        assessment['findings'] = [finding('The case n = 0 fails.', version=1, invalidates=['Small.root'])]
        change, _ = self.publish(folder, assessment, role='explore', question='q0')
        model = replay(self.instance)
        self.assertEqual((model['root_state'], model['elements']['Small.root']['standing']), ('unresolved', 'not_confirmed'))
        raised = model['concerns'][change + '/withdrawal-0']
        self.assertEqual((raised['targets'], raised['status'], raised['source']), (['Small.root'], 'pending', change))
        runner = self.runner()
        runner.populate()
        self.assertEqual([j['task']['concerns'] for j in comprehensive_jobs(runner)], [[change + '/withdrawal-0']])
        # A comprehensive review's own withdrawal ends that tracing; it does not open another one.
        self.event('v1', 'review', comprehensive([finding('Traced.', version=1, invalidates=['Small.root'])]))
        self.assertEqual([cid for cid in replay(self.instance)['concerns'] if cid.startswith('v1/')], [])

    def test_the_check_of_a_collected_review_takes_the_model_of_the_runner_also_after_a_rejected_settings_edit(self):
        # The check of a peer's, a review's or an organizer's output reads the research. When the runner
        # collects such a session, the check takes the model the runner holds and builds none of its own
        # (Runner.held_research, check.check_session). The first review is collected with the research as the
        # runner read it, so the one reading is that of its publication. Before the second is collected,
        # settings.json is left unreadable, as an edit that the runner rejects can leave it. The runner then
        # reads the research once more under its last valid settings, and the publication reads it again.
        runner = self.runner()
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': []}
        first, second = (runner.state['jobs'][runner.enqueue('review', dict(task))] for _ in range(2))
        with patch('check.replay', side_effect=AssertionError('the check built the research')), \
                patch('runner.replay', wraps=replay) as read:
            publish_comprehensive(runner, first, comprehensive(), 'sfirst')
            self.assertEqual(read.call_count, 1)
            (self.instance / 'settings.json').write_text('{not json', encoding='utf-8')
            publish_comprehensive(runner, second, comprehensive(), 'ssecond')
            self.assertEqual(read.call_count, 3)

    # -- operator commands ------------------------------------------------------------------------------

    def test_restart_broker_admits_sessions_held_behind_stop(self):
        runner = self.runner()
        for sid in ('sheld', 'sturn'):
            runner.state['sessions'][sid] = {'id': sid, 'role': 'attempt', 'status': 'running', 'cli': None}
            runner.session_dir(sid).mkdir(parents=True, exist_ok=True)
        write_json(runner.session_dir('sheld') / 'end-check.json', {'status': 'waiting_dispatch'})
        runner.save()
        # The broker's own state file, which the command reads for the compiles; no broker process is alive.
        compiles = self.instance / 'runner/lean/state.json'
        compiles.parent.mkdir(parents=True, exist_ok=True)
        write_json(compiles, {'jobs': {'jrun': {'id': 'jrun', 'status': 'running', 'session': 'sheld'}}})

        def refused(reason):
            self.assertEqual(main(['restart-broker', str(self.instance)]), 1)
            self.assertIn(reason, json.loads(shown.call_args.args[0])['error'])

        with patch('lean_broker.ensure_broker', return_value={'started': True}) as begin, \
                patch('builtins.print') as shown:
            refused('Run stop first to pause new sessions and further turns.')
            (self.instance / 'control/STOP').touch()
            # A session without a held turn is still an active turn and blocks replacement.
            refused('Cannot confirm that these active sessions are paused: sturn')
            # A session whose work waits for publication has no CLI turn, and the refusal says what it waits for.
            runner.state['sessions']['sturn']['status'] = 'publishing'
            runner.save()
            refused('A publication is in progress or queued. Check state.publication and state.publish_queue. '
                    'Sessions awaiting publication: sturn')
            runner.state['sessions']['sturn']['status'] = 'ended'
            runner.save()
            # A compile still running blocks it as well.
            refused('Lean compiles are queued or running: jrun')
            begin.assert_not_called()
            write_json(compiles, {'jobs': {}})
            self.assertEqual(main(['restart-broker', str(self.instance)]), 0)
        begin.assert_called_once()
        self.assertEqual(json.loads(shown.call_args.args[0])['held_sessions'], ['sheld'])

    def test_restart_broker_ends_the_live_broker_and_starts_another(self):
        # A broker of the instance is alive, as it is after any compile; it is started here as a client starts one.
        paths = Paths(self.instance)
        first = ensure_broker(paths)['process']
        (self.instance / 'control/STOP').touch()
        with patch('builtins.print') as shown:
            self.assertEqual(main(['restart-broker', str(self.instance)]), 0, shown.call_args)
        second = json.loads(shown.call_args.args[0])['broker']['process']
        # The command returns once the old process has ended and another broker has written its receipt.
        self.assertFalse(alive(first))
        self.assertNotEqual(second, first)
        # The instance is then served by that broker: asked for its state, the live broker is the new process.
        self.assertEqual(broker_status(paths)['broker']['process'], second)

    def test_restart_broker_starts_another_broker_when_the_live_one_ended_before_the_command_could_end_it(self):
        # The command finds the broker alive and then ends it. A broker that has ended between the two leaves
        # that call no process to end, and the command goes on to start the broker that takes its place. Which
        # of the two comes first is a matter of timing, so only that is stood in for: the real call ends the
        # real broker, and the command is then given the answer of a caller that finds the process gone.
        paths = Paths(self.instance)
        first = ensure_broker(paths)['process']
        (self.instance / 'control/STOP').touch()

        def gone(process):
            terminate_process(process)
            deadline = time.monotonic() + 30
            while alive(process) and time.monotonic() < deadline:
                time.sleep(0.05)
            raise RuntimeError('Process no longer exists or cannot be opened')

        with patch('lean_broker.terminate_process', side_effect=gone) as asked, patch('builtins.print') as shown:
            self.assertEqual(main(['restart-broker', str(self.instance)]), 0, shown.call_args)
        asked.assert_called_once_with(first)
        second = json.loads(shown.call_args.args[0])['broker']['process']
        self.assertFalse(alive(first))
        self.assertNotEqual(second, first)

    def test_cleanup_keeps_the_entries_of_a_published_canon_and_gives_up_the_module_the_publication_replaced(self):
        # The cache of this instance was made as the cache of a research is made: init compiled the canon, a
        # session's `prepare` compiled a candidate that replaces the root's module and adds one, and the runner
        # published it (ScenarioCase.split). cleanup tells the entries the canon uses from the others by making
        # the keys of the canon's files again (cleanup.canon_keys), so it rests on the canon holding the bytes
        # that the publication's build compiled. The tests of test_cleanup.py show the sweep on a library that
        # the test builds in the canon folder itself; here the canon and its cache come from init and a publication.
        self.split()
        paths = Paths(self.instance)
        [first] = [record for record in map(read_json, paths.builds.glob('*/result.json'))
                   if record.get('session') == 'operator']  # the build of init
        posed = first['modules']['Small.Root']['key']
        self.assertIsNotNone(cached_entry(paths.cache, posed))
        with patch('builtins.print') as shown:
            self.assertEqual(main(['stop', str(self.instance)]), 0)
            self.assertEqual(main(['cleanup', str(self.instance)]), 0, shown.call_args)
        done = json.loads(shown.call_args.args[0])
        # Every module of the canon was found in the cache under the key made from its file, and those entries stay.
        self.assertIsNone(done['cache_skipped'], done)
        self.assertEqual(done['kept']['cache']['canon'], 3)
        # The root's module as init compiled it is a module of no canon and of no build that stays.
        self.assertIsNone(cached_entry(paths.cache, posed))
        # The next build of the canon compiles the module it adds and takes the canon's own from the cache.
        folder = self.candidate(modules={'Small/More.lean': module_text(theorem('sumThree', ': oddSum 3 = 9'))},
                                records={'Small/sumThree.md': record_text('The first three odd numbers sum to nine.')})
        modules = job_record(paths, read_json(folder / 'prepared.json')['build'])['modules']
        self.assertEqual({name: modules[name]['status'] for name in ('Small.Defs', 'Small.Parts', 'Small.Root')},
                         dict.fromkeys(('Small.Defs', 'Small.Parts', 'Small.Root'), 'cached'))

    def test_stop_holds_new_sessions_and_queued_follow_ups_until_resume(self):
        # stop and resume write and remove control/STOP. The runner's own pass reads it: while it
        # exists, neither a fresh attempt nor a queued follow-up launches, and after resume both do.
        # The pass still collects under the stop. A session that has ended leaves `running`, which is what the
        # operator waits for before ending the runner (reference/operations.md, Commands), and the peer work that
        # its collection creates waits like the follow-up that was queued before.
        runner = self.runner()
        peer = runner.enqueue('peer', {'source': str(self.instance / 'sessions/source'), 'source_role': 'attempt'})
        sid, session, job = self.ended(runner, 'attempt')
        (runner.session_dir(sid) / 'GO').write_bytes(b'go\n')  # the gate that dispatch opened
        with self.mock_launch(runner), patch('builtins.print'):
            self.assertEqual(main(['stop', str(self.instance)]), 0)
            runner.tick()
            self.assertEqual(runner.active(), [])
            self.assertEqual(runner.state['jobs'][peer]['status'], 'pending')
            self.assertEqual((session['status'], runner.state['jobs'][job['pipeline'] + ':peer']['status']),
                             ('ended', 'pending'))
            self.assertEqual(main(['resume', str(self.instance)]), 0)
            runner.tick()
        self.assertCountEqual([s['role'] for _, s in runner.active()], ['peer', 'peer', 'attempt'])

    def test_work_that_falls_due_under_the_stop_is_queued_and_keeps_the_runner_from_finishing(self):
        # The stop holds back dispatch and nothing else. The root is formally proved, and an organizer is due for
        # the one published change. Under the stop the runner queues that job and does not launch it, so it does
        # not take itself for finished and exit; after resume the organizer launches.
        self.formal()
        self.configure(organizer_every_records=1)
        runner = self.runner()
        runner.check_root()  # an earlier pass compared the settled root with the first commit; no process starts below
        with self.mock_launch(runner), patch('builtins.print'):
            self.assertEqual(main(['stop', str(self.instance)]), 0)
            self.assertFalse(runner.tick())
            self.assertFalse(runner.state['finished'])
            self.assertEqual(runner.active(), [])
            self.assertEqual([job['role'] for job in runner.state['jobs'].values() if job['status'] == 'pending'],
                             ['organizer'])
            self.assertEqual(main(['resume', str(self.instance)]), 0)
            runner.tick()
        self.assertEqual([s['role'] for _, s in runner.active()], ['organizer'])

    def test_status_reports_the_runner_alive_while_the_process_of_its_start_record_lives(self):
        # Runner.run writes its start record, runner/process.json, before its first pass: the runner's process,
        # the token that start gave it and the time. start confirms the runner from that record and from the
        # token on the runner's standard output, and status reports the runner alive while the recorded process
        # lives (reference/operations.md reads a runner that ended by itself from `runner_alive` false). The root
        # is formally proved and dispatch is stopped here, so the runner's own pass finds nothing to do and run
        # returns after it. The runner is this test's own process, which stays alive.
        self.formal()
        runner = self.runner()
        runner.check_root()  # an earlier pass compared the settled root with the first commit; no process starts below
        reported = status(self.instance)
        self.assertEqual((reported['runner_alive'], reported['stopped']), (False, False))  # no runner was started yet
        # `lean` is the broker's own account of this instance (lean_broker.broker_status), where
        # reference/operations.md has the operator read the compiles that wait, under `lean.queued`.
        broker = Paths(self.instance)
        self.assertEqual((reported['lean']['instance'], reported['lean']['calibration']),
                         (str(broker.instance), str(broker.calibration)))
        self.assertIn('queued', reported['lean'])
        self.assertIs(type(reported['lean']['state_request_answered']), bool)
        with patch('runner.subprocess.Popen'), patch('builtins.print') as shown:
            self.assertEqual(main(['stop', str(self.instance)]), 0)
            runner.run('token-1')
        record = read_json(self.instance / 'runner/process.json')
        self.assertEqual((record['process'], record['token']), (runner.identity, 'token-1'))
        self.assertIsInstance(record['at'], float)
        self.assertEqual(json.loads(shown.call_args.args[0])['token'], 'token-1')
        reported = status(self.instance)
        self.assertEqual((reported['runner_alive'], reported['finished'], reported['stopped']), (True, True, True))
        # The record outlives its process. Once it names a process that is gone, the runner is reported as not alive.
        write_json(self.instance / 'runner/process.json', {**record, 'process': {'pid': 2 ** 22, 'birth': 'gone'}})
        self.assertFalse(status(self.instance)['runner_alive'])

    def test_a_runner_works_from_the_state_and_the_research_as_they_stand_once_it_holds_the_lock(self):
        # A runner is built before it asks for the instance lock (runner.main), and until it holds the lock
        # another runner can still publish, save its state and end. So Runner.run reads the state and the
        # research again once it holds the lock. Here another runner publishes a note between the two, through
        # the real publication path. Only the pass is stood in for; it records what the runner then works from.
        runner = self.runner()
        built_at = runner.model['sequence']
        _, other = self.note('The sum grows by one odd number at a time.')
        seen = []

        def tick():
            seen.append((runner.model['sequence'], sorted(runner.state['sessions'])))
            return True

        with patch.object(runner, 'tick', side_effect=tick), patch('builtins.print'):
            runner.run()
        self.assertEqual(seen, [(built_at + 1, sorted(other.state['sessions']))])

    def test_a_runner_does_not_start_in_a_folder_whose_init_ended_before_its_first_commit(self):
        # init makes the first commit as its last step (runner.initialize). The lock on the definition modules, the
        # check of a settled root and the commit of every publication read from it, so a runner without it ends
        # at its first publication. An init that is ended inside its Git commands leaves instance.json and a
        # repository without a commit. That folder is made here by the real Git: the repository of the instance
        # is removed and made again, which is how init leaves it between `git init` and `git commit`. `run` is
        # the command that start launches. A pass of the runner would mean that it had started.
        remove_tree(self.instance / '.git')
        git(self.instance, 'init')
        with patch.object(Runner, 'tick', side_effect=AssertionError('the runner began its passes')), \
                patch('builtins.print') as shown:
            self.assertEqual(main(['run', str(self.instance)]), 1)
        self.assertIn('the first commit of this instance cannot be read', json.loads(shown.call_args.args[0])['error'])
        self.assertFalse((self.instance / 'runner/process.json').exists())

    def test_a_runner_does_not_start_in_a_folder_that_has_no_repository_of_its_own(self):
        # init writes instance.json before it makes the repository of the instance (runner.initialize), so an init
        # that is ended between the two leaves a folder with instance.json and without a .git folder. Git, run in
        # such a folder, would use the repository of a folder above it, where there is one. The runner refuses the
        # folder before it reads anything else. `run` is the command that start launches. A pass of the runner
        # would mean that it had started.
        remove_tree(self.instance / '.git')
        with patch.object(Runner, 'tick', side_effect=AssertionError('the runner began its passes')), \
                patch('builtins.print') as shown:
            self.assertEqual(main(['run', str(self.instance)]), 1)
        self.assertIn('has no Git repository of its own (no .git folder)',
                      json.loads(shown.call_args.args[0])['error'])
        self.assertFalse((self.instance / 'runner/process.json').exists())

    def test_operator_review_and_organize_requests_become_assignments(self):
        self.event('v1', 'review', comprehensive(concerns=[concern('gap', 'Small.root')]))
        with patch('builtins.print') as shown:
            form = ('. For --element, use the declaration name shown in the canon. '
                    'For --concern, use the concern ID listed in knowledge/frontier.md.')
            for arguments, reason in ((['--element', 'Small.missing'], 'unknown review target: Small.missing' + form),
                                      (['--concern', 'v1/absent'], 'unknown review target: v1/absent' + form),
                                      # The refusal names the unknown targets alone.
                                      (['--element', 'Small.root', '--element', 'Small.missing', '--concern', 'v1/gap'],
                                       'unknown review target: Small.missing' + form),
                                      (['--reason', 'Look again.'], 'name the evidence to review with --element or --concern')):
                with self.subTest(arguments=arguments):
                    self.assertEqual(main(['review', str(self.instance), *arguments]), 1)
                    self.assertEqual(json.loads(shown.call_args.args[0]), {'error': reason})
            self.assertEqual(list((self.instance / 'control/requests').glob('*.json')), [])
            self.assertEqual(main(['review', str(self.instance), '--element', 'Small.root', '--element', 'Small.oddSum',
                                   '--concern', 'v1/gap', '--reason', 'Check the base case.']), 0)
            self.assertEqual(main(['organize', str(self.instance)]), 0)
        runner = self.runner()
        runner.ingest_inputs()
        runner.ingest_inputs()
        requested = [j for j in comprehensive_jobs(runner) if j['id'].startswith('operator:')]
        self.assertEqual([j['task'] for j in requested], [{
            'kind': 'comprehensive', 'concerns': ['v1/gap'], 'conflicts': [],
            'requested_elements': ['Small.root', 'Small.oddSum'], 'purpose': 'Check the base case.'}])
        organizers = [j for j in runner.state['jobs'].values() if j['role'] == 'organizer'
                      and j['id'].startswith('operator:')]
        self.assertEqual([j['status'] for j in organizers], ['pending'])
        # The requests are collected once, also by a restarted runner.
        restarted = self.runner()
        restarted.ingest_inputs()
        self.assertEqual(len(restarted.state['jobs']), len(runner.state['jobs']))

    def test_requests_that_waited_together_are_collected_in_the_order_in_which_they_were_made(self):
        # A request made while no runner is alive waits until `start` (reference/operations.md, Commands),
        # so several can wait together, and the name of a request file is random. Two requests, each made
        # by the real command, place a question under one ID. The request made first is published, and the
        # one made second is refused, because the ID is taken by then. The two files are given names of
        # which the second sorts first, as chance can give them, and times a second apart, as requests
        # made a second apart have them, so the test waits for nothing.
        requests, start = self.instance / 'control/requests', time.time()
        made = (('request-b.json', 'Why does each step complete a square?'),
                ('request-a.json', 'What does the square of n count?'))
        with patch('builtins.print') as shown:
            for number, (name, statement) in enumerate(made):
                source = self.root / name
                write_json(source, {'reason': 'Placed by the operator.', 'questions': [
                    {'id': 'op-square', 'statement': statement,
                     'grounds': 'The proof uses the identity without saying what it shows.'}]})
                self.assertEqual(main(['questions', str(self.instance), '--file', str(source)]), 0)
                Path(json.loads(shown.call_args.args[0])['request']).rename(requests / name)
                os.utime(requests / name, (start + number, start + number))
        runner = self.runner()
        runner.ingest_inputs()
        self.assertEqual(runner.model['questions']['op-square']['statement'], made[0][1])
        self.assertIn('questions request request-a.json refused', runner.state['last_error']['error'])

    def test_a_request_that_the_runner_does_not_know_waits_for_the_next_runner(self):
        # An installation can be updated while a runner goes on with the code it loaded at its start, and a command
        # of the update then leaves a request that this runner does not know. The runner takes up the others.
        runner = self.runner()
        unknown = self.instance / 'control/requests/request-later.json'
        write_json(unknown, {'kind': 'of-a-later-installation'})
        with patch('builtins.print'):
            self.assertEqual(main(['organize', str(self.instance)]), 0)
        runner.ingest_inputs()
        self.assertEqual([j['role'] for j in runner.state['jobs'].values() if j['id'].startswith('operator:')],
                         ['organizer'])
        self.assertIn(unknown.name, runner.state['last_error']['error'])
        # It is told once, so that a later error is not written over, and the request goes on waiting.
        runner.state['last_error'] = None
        runner.ingest_inputs()
        self.assertIsNone(runner.state['last_error'])
        self.assertNotIn(unknown.name, runner.state['seen_requests'])

    def test_a_request_made_after_the_instance_finished_is_taken_up_and_the_runner_goes_on(self):
        # Once the root is formally settled and the runner has finished the work it still had, the instance is
        # finished and the runner exits. A review requested after that takes effect at the next start, whose
        # runner goes on until the work of that request has ended (reference/operations.md, Commands). So the pass
        # that collects the request takes `finished` back: the runner does not exit while the requested session
        # works, and it keeps a broker alive for that session again, which a session cannot start for itself
        # (Runner.ensure_broker).
        self.formal()
        runner = self.runner()
        runner.check_root()  # an earlier pass compared the settled root with the first commit; no process starts below
        with self.mock_launch(runner) as host, patch('builtins.print'):
            self.assertTrue(runner.tick())
            self.assertTrue(runner.state['finished'])
            host.assert_not_called()
            self.assertEqual(main(['review', str(self.instance), '--element', 'Small.root']), 0)
            self.assertFalse(runner.tick())
        self.assertFalse(runner.state['finished'])
        self.assertEqual([s['role'] for _, s in runner.active()], ['review'])
        # The pass started the host of that session and then the broker.
        self.assertEqual([call.args[0][3] for call in host.call_args_list], ['_session', 'serve'])

    def test_an_operator_request_that_waits_in_the_publication_queue_keeps_the_runner_from_finishing(self):
        # A `questions` or `describe` request has no job and no session. Collected while another publication is
        # under way, it waits in the publication queue, and the runner goes on until it is published
        # (reference/operations.md, Commands). The root is formally proved and no job is left. Two requests were
        # collected while a publication was under way, which leaves the queue as it is, and the turn of the first
        # has come: its publication is prepared. The pass that completes it leaves the second in the queue, so
        # the runner has not finished, and the next pass publishes the second. The publications and their
        # commits are real; the archiver and the broker, processes that a pass starts, are stood in for.
        self.formal()
        with patch('builtins.print'):
            for name in ('op-first', 'op-second'):
                source = self.root / (name + '.json')
                write_json(source, {'reason': 'Placed by the operator.', 'questions': [
                    {'id': name, 'statement': 'Why does each step complete a square?',
                     'grounds': 'The proof uses the identity without saying what it shows.'}]})
                self.assertEqual(main(['questions', str(self.instance), '--file', str(source)]), 0)
        runner = self.runner()
        with patch.object(runner, 'publish'):
            runner.ingest_inputs()
        first, second = runner.state['publish_queue']
        runner.prepare_questions(first)

        def archived():
            runner.archive_due = False

        with patch.object(runner, 'archive', side_effect=archived), patch.object(runner, 'ensure_broker'):
            self.assertFalse(runner.tick())
            self.assertEqual((runner.state['finished'], runner.state['publish_queue']), (False, [second]))
            self.assertIn(first['questions'][0]['id'], runner.model['questions'])
            self.assertTrue(runner.tick())
        self.assertEqual((runner.state['finished'], runner.state['publish_queue']), (True, []))
        self.assertIn(second['questions'][0]['id'], runner.model['questions'])

    def test_root_change_requires_new_instance(self):
        self.runner()
        (self.instance / 'root.md').write_text('A different proposition.', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'new instance'):
            self.runner()

    def test_a_changed_lean_statement_of_the_root_requires_a_new_instance(self):
        # The root is fixed in Lean as well: its statement hash is recorded when the instance is created.
        index = self.instance / 'canon/index.json'
        data = read_json(index)
        data['entries']['Small.root']['statement_hash'] = 'another-statement'
        write_json(index, data)
        with self.assertRaisesRegex(ValueError, 'new instance'):
            self.runner()

    def test_commands_refuse_an_instance_of_another_schema(self):
        meta = read_json(self.instance / 'instance.json')
        self.assertEqual(meta['schema'], 4)
        state_path = self.instance / 'runner/state.json'
        state = read_json(state_path)
        self.assertEqual(state['schema'], 4)
        for schema in (1, 2, 3):
            with self.subTest(schema=schema), patch('builtins.print') as shown:
                write_json(self.instance / 'instance.json', {**meta, 'schema': schema})
                self.assertEqual(main(['status', str(self.instance)]), 1)
                error = json.loads(shown.call_args.args[0])['error']
                self.assertIn('instance schema 4', error)
                self.assertIn('docs/do-math/archive/README.md', error)
                self.assertEqual(read_json(state_path), state)
        # A current instance.json does not make an older queue safe to process.
        write_json(self.instance / 'instance.json', meta)
        write_json(state_path, {**state, 'schema': 2})
        before = state_path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'saved runner state does not match'):
            self.runner()
        self.assertEqual(state_path.read_bytes(), before)

    def test_kill_session_refuses_an_unknown_session_and_one_that_has_ended(self):
        # The command acts on a session whose host or CLI is alive. Any other session it refuses with the
        # reason, and it writes no cancellation into the folder of a session that has ended.
        runner = self.runner()
        runner.state['sessions']['sended'] = {'id': 'sended', 'role': 'attempt', 'status': 'ended',
                                              'host': None, 'cli': None}
        runner.session_dir('sended').mkdir(parents=True)
        runner.save()
        with patch('builtins.print') as shown:
            for sid, reason in (('snobody', 'unknown session'), ('sended', 'session is no longer running')):
                with self.subTest(session=sid):
                    self.assertEqual(main(['kill-session', str(self.instance), sid]), 1)
                    self.assertEqual(json.loads(shown.call_args.args[0]), {'error': reason})
        self.assertEqual(list(runner.session_dir('sended').iterdir()), [])

    def test_kill_session_reports_the_cancellation_when_the_cli_ended_before_the_command_could_end_it(self):
        # kill-session writes CANCEL and then ends the CLI, and the host ends the CLI as well once it sees
        # CANCEL (ending.run_turn). A CLI that has ended between the command's look at it and its call leaves
        # that call no process to end. The cancellation stands in the session's folder all the same, so the
        # command reports the session as terminated. Which of the two comes first is a matter of timing, so
        # only that is stood in for: the real call ends the real process, and the command is then given the
        # answer of a caller that finds the process gone.
        from runtime_support import popen_options, process_identity
        runner = self.runner()
        folder = runner.session_dir('srunning')
        folder.mkdir(parents=True)
        cli = subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.read()'], stdin=subprocess.PIPE,
                               **popen_options())
        self.addCleanup(cli.wait)
        self.addCleanup(cli.stdin.close)  # the process ends when its input ends
        identity = process_identity(cli.pid)
        write_json(folder / 'process.json', {'process': identity})
        runner.state['sessions']['srunning'] = {'id': 'srunning', 'role': 'attempt', 'status': 'running',
                                                'host': None, 'cli': identity}
        runner.save()

        def gone(process):
            terminate_process(process)
            cli.wait(timeout=30)
            raise RuntimeError('Process no longer exists or cannot be opened')

        with patch('runner.terminate_process', side_effect=gone) as asked, patch('builtins.print') as shown:
            self.assertEqual(main(['kill-session', str(self.instance), 'srunning']), 0)
        asked.assert_called_once_with(identity)
        self.assertEqual(json.loads(shown.call_args.args[0])['terminated'], 'srunning')
        self.assertTrue((folder / 'CANCEL').exists())

    def test_rejected_settings_edit_keeps_the_last_valid_settings(self):
        runner = self.runner()
        # The settings in force are not the installed ones, which a return to the defaults would give as well.
        self.configure(max_sessions=5)
        runner.reload_settings()
        self.assertEqual(runner.settings['max_sessions'], 5)
        (self.instance / 'settings.json').write_text('{not json', encoding='utf-8')
        runner.reload_settings()
        self.assertEqual(runner.settings['max_sessions'], 5)
        self.assertIn('error', runner.state['settings_error'])
        self.assertEqual(read_json(self.instance / 'runner/state.json')['settings_error'],
                         runner.state['settings_error'])
        config = defaults()
        config['max_sessions'] = 3
        write_json(self.instance / 'settings.json', config)
        runner.reload_settings()
        self.assertEqual(runner.settings['max_sessions'], 3)
        self.assertIsNone(runner.state['settings_error'])
        self.assertIsNone(read_json(self.instance / 'runner/state.json')['settings_error'])

    def test_a_settings_file_edited_where_it_stands_without_a_change_of_size_is_read_again(self):
        # The runner detects changes to settings.json (reference/operations.md) by the file's time, size and
        # identity (runtime_support.file_stamp). An editor that writes into the file where it stands leaves the identity
        # as it was, and a change of one digit leaves the size, so the time alone tells such an edit. The file
        # is written here in that way, and its time is set ten seconds on, which every file system shows as
        # another time.
        runner = self.runner()
        self.configure(max_sessions=5)
        runner.reload_settings()
        self.assertEqual(runner.settings['max_sessions'], 5)
        path = self.instance / 'settings.json'
        before, held = path.stat(), path.read_bytes()
        edited = held.replace(b'"max_sessions": 5', b'"max_sessions": 6')
        self.assertEqual((len(edited), edited.count(b'"max_sessions": 6')), (len(held), 1))
        with path.open('r+b') as stream:
            stream.write(edited)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 10_000_000_000))
        after = path.stat()
        self.assertEqual((after.st_ino, after.st_size), (before.st_ino, before.st_size))
        runner.reload_settings()
        self.assertEqual(runner.settings['max_sessions'], 6)

    def test_a_formalizer_can_check_axiom_permissions_after_launch_and_after_handover(self):
        self.direct()
        runner = self.runner()
        runner.populate()
        job = next(j for j in runner.state['jobs'].values() if j['role'] == 'formalizer')
        with self.mock_launch(runner):
            runner.dispatch_pending()
        first = runner.session_dir(job['session'])
        original = read_json(first / 'input.json')
        instance = Path(original['instance'])
        self.assertEqual(instance, self.instance.resolve())
        self.assertIn('propext', original['settings']['lean']['allowed_axioms'])
        runner.refresh()
        saved = instance / 'knowledge/state.json'
        # The working proof has no published standing. The last saved view can lag behind an edit.
        self.configure(lean={'allowed_axioms': []})
        self.assertEqual(read_json(instance / 'settings.json')['lean']['allowed_axioms'], [])
        self.assertIn('propext', read_json(saved)['allowed_axioms'])
        runner.reload_settings()
        self.assertEqual(runner.settings['lean']['allowed_axioms'], [])
        runner.refresh()
        self.assertEqual(read_json(saved)['allowed_axioms'], [])
        self.assertEqual(read_json(first / 'input.json'), original)
        self.assertEqual(updates(first)['root_state'], 'informal_proved')

        authorize(first, {'maximum': 3, 'resumptions': 0, 'request': None}, 'worker',
                  'handed_over', 'Check the axiom report against the current settings.')
        runner.finish(job['session'], runner.state['sessions'][job['session']])
        with self.mock_launch(runner):
            runner.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        successor = runner.session_dir(job['session'])
        latest = read_json(successor / 'input.json')
        self.assertEqual(latest['task']['continues'], [str(first)])
        self.assertEqual(latest['settings']['lean']['allowed_axioms'], [])
        for session in (first, successor):
            pack = (session / 'pack.md').read_text(encoding='utf-8')
            lean = pack.split('<!-- begin reference/lean.md -->')[1].split('<!-- end reference/lean.md -->')[0]
            for source in ('settings.json', 'lean.allowed_axioms', 'runner/state.json', 'settings_error',
                           'knowledge/state.json'):
                self.assertIn(source, lean)

    def test_an_edit_of_the_allowed_axioms_reaches_the_research_the_runner_holds(self):
        # Which statements are formal is computed when the research is read, from the allowed axioms that
        # are in force then (Runner.read_research), and the runner holds one model from one publication to
        # the next. An edit of `lean.allowed_axioms` therefore has the runner read the research again
        # (Runner.reload_settings): otherwise it would go on deciding by the earlier list whether the root is
        # solved, while `status` and every command of a session read the research under the new one. The
        # root here is formally proved. The stand-in compiler names no axiom for a complete proof, so the
        # axiom that Lean would name for this one is written into the index. The operator then takes that
        # axiom off the list.
        self.formal()
        index = self.instance / 'canon/index.json'
        data = read_json(index)
        data['entries']['Small.root']['axioms'] = ['propext']
        write_json(index, data)
        runner = self.runner()
        runner.refresh()
        self.assertTrue(root_solved(runner.model))
        self.assertIn('State: proved; formally verified in Lean', frontier_view(self.instance))
        self.configure(lean={'allowed_axioms': ['Classical.choice', 'Quot.sound']})
        runner.reload_settings()
        self.assertEqual(runner.settings['lean']['allowed_axioms'], ['Classical.choice', 'Quot.sound'])
        self.assertEqual((runner.model['root_state'], root_solved(runner.model)), ('informal_proved', False))
        # The views that hold the research are written again from that model when the runner next looks at
        # the board, although nothing on the board has changed.
        runner.refresh()
        self.assertIn('State: proved; not yet formally verified in Lean', frontier_view(self.instance))

    def test_start_does_not_replace_a_live_runner(self):
        # A live runner holds the instance lock. The runner that start launches cannot take it and exits,
        # and start reports that exit, not a readiness it never reached.
        with InstanceLock(self.instance / 'runner/lock'):
            with self.assertRaisesRegex(RuntimeError, 'exited before readiness'):
                start(self.instance)
        # The refused runner wrote no start record that could stand in for the live runner's receipt.
        self.assertFalse((self.instance / 'runner/process.json').exists())
        [log] = (self.instance / 'runner').glob('start-*.stderr.log')
        self.assertIn('The runner lock is already held.', log.read_text(encoding='utf-8'))

    def test_start_waits_for_a_runner_that_is_slow_to_write_its_start_record(self):
        # A runner reads the whole research before it writes its start record (Runner.__init__, Runner.run), so
        # the record comes later as the research grows, and start waits for it as long as the process it
        # launched lives: the wait has no limit of its own. That process and the clock are stood in for: the
        # process stays alive, each pause of the wait moves the clock on by a second, and at the hundred and
        # fiftieth second the start record and the line on standard output appear as Runner.run writes them. A
        # wait that gave up after a number of seconds would end before that. The test waits for nothing.
        runner = self.runner()
        clock = [0.0]

        def pause(seconds):
            clock[0] += 1.0
            # A wait that went on after the record was written would never end before these stand-ins; it fails here.
            self.assertLess(clock[0], 300.0, 'start went on waiting after the start record was written')
            if clock[0] == 150.0:
                argv = launch.call_args.args[0]
                token = argv[argv.index('--token') + 1]
                write_json(self.instance / 'runner/process.json',
                           {'process': runner.identity, 'token': token, 'at': time.time()})
                (self.instance / 'runner' / ('start-' + token + '.stdout.log')).write_text(
                    json.dumps({'started': runner.identity, 'token': token, 'instance': str(self.instance)}),
                    encoding='utf-8')

        with patch('runner.subprocess.Popen') as launch, patch('runner.time.sleep', side_effect=pause), \
                patch('runner.time.monotonic', side_effect=lambda: clock[0]):
            launch.return_value.poll.return_value = None
            started = start(self.instance)
        # The record came at the hundred and fiftieth second, and start returned with the process that the
        # record names.
        self.assertEqual(clock[0], 150.0)
        self.assertEqual(started['pid'], runner.identity['pid'])

    def test_start_returns_a_runner_that_ended_at_once_only_on_an_instance_that_is_finished(self):
        # On an instance that is finished, the runner writes its start record, makes one pass and ends
        # (Runner.run, Runner.tick), which can be before start reads the record. start then finds the recorded
        # process gone and returns it all the same, because the saved state says that the instance is finished.
        # While the state does not say so, the same record is that of a runner that ended on a failure, and
        # start reports the exit. The process is stood in for: it has ended when start first asks, and it has
        # written what Runner.run writes, the start record and the line on its standard output.
        runner = self.runner()
        gone = {'pid': 2 ** 22, 'birth': 'gone'}

        def ended_at_once(argv, **options):
            token = argv[argv.index('--token') + 1]
            write_json(self.instance / 'runner/process.json', {'process': gone, 'token': token, 'at': time.time()})
            options['stdout'].write(json.dumps({'started': gone, 'token': token,
                                                'instance': str(self.instance)}).encode('utf-8'))
            options['stdout'].flush()
            return launch.return_value

        with patch('runner.subprocess.Popen', side_effect=ended_at_once) as launch:
            launch.return_value.poll.return_value = 0
            with self.assertRaisesRegex(RuntimeError, 'exited before readiness'):
                start(self.instance)
            runner.state['finished'] = True  # as the last pass of a runner saves it (Runner.tick)
            runner.save()
            self.assertEqual(start(self.instance)['pid'], gone['pid'])
            # A failed first pass can leave the previous run's finished flag in place.
            launch.return_value.poll.return_value = 1
            with self.assertRaisesRegex(RuntimeError, 'exited before readiness'):
                start(self.instance)

    def test_start_launches_the_runner_and_returns_once_its_start_record_names_this_launch(self):
        # start launches the detached runner through the run command. It returns that runner's PID and the two log
        # files of this launch once the runner has written its start record with the token start gave it and has
        # printed that token (reference/operations.md). Dispatch is stopped first, so the runner launches no
        # session. The runner is the real process, as are the archiver and the broker that its first pass starts.
        receipt = self.instance / 'runner/process.json'
        lock = self.instance / 'runner/archive-lock'
        self.assertFalse(lock.exists())

        def end_runner():
            # As the operator ends a runner: the one process that runner/process.json names.
            if receipt.exists():
                process = read_json(receipt)['process']
                if alive(process):
                    terminate_process(process)
                deadline = time.monotonic() + 10
                while alive(process) and time.monotonic() < deadline:
                    time.sleep(0.05)

        with patch('builtins.print') as shown:
            self.assertEqual(main(['stop', str(self.instance)]), 0)
            self.addCleanup(end_runner)
            self.assertEqual(main(['start', str(self.instance)]), 0, shown.call_args)
        started, record = json.loads(shown.call_args.args[0]), read_json(receipt)
        self.assertEqual((started['pid'], Path(started['stdout']).name, Path(started['stderr']).name),
                         (record['process']['pid'], f"start-{record['token']}.stdout.log",
                          f"start-{record['token']}.stderr.log"))
        # The runner's own start record is the first line of the returned stdout log.
        printed = json.loads(Path(started['stdout']).read_text(encoding='utf-8').splitlines()[0])
        self.assertEqual((printed['started'], printed['token']), (record['process'], record['token']))
        # The root is open, so this runner goes on; under the stop it has launched no session.
        self.assertTrue(alive(record['process']))
        self.assertEqual(read_json(self.instance / 'runner/state.json')['sessions'], {})
        # Wait for the archiver to create its lock file before opening it ourselves. If it holds the
        # lock, wait for it to finish. The file alone does not tell us who acquired the lock first.
        # Wait for the runner's broker receipt too, so cleanup can stop that broker. Starting a second
        # broker here could leave it serving the instance and holding broker.log after the first stops.
        deadline = time.monotonic() + 30
        while not lock.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(lock.is_file(), 'the archiver did not create runner/archive-lock')
        with InstanceLock(lock, 'archiver', wait=30):
            pass
        paths = Paths(self.instance)
        deadline = time.monotonic() + 30
        while broker_alive(paths) is None and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertIsNotNone(broker_alive(paths), 'the broker that the runner started did not record itself')
        end_runner()
        self.assertFalse(alive(record['process']))


class ContestedReviewTests(RefutedRootCase):
    """The runner's assignment of comprehensive review for a contested statement."""

    def test_review_receives_the_refutation_even_when_it_uses_the_disputed_statement(self):
        self.direct()
        folder = self.candidate(
            modules={'Small/Against.lean': module_text(
                theorem('notRoot', self.NEGATION, uses=['root']), imports=('Small.Root',))},
            records={'Small/notRoot.md': record_text(
                'A purported contradiction from the root.', refutes='Small.root',
                proof='Apply the root at two and claim the sum is five.')})
        negative, runner = self.publish(folder)
        elements = runner.model['elements']
        self.assertEqual(runner.model['root_state'], 'contested')
        self.assertFalse(elements['Small.notRoot']['settled'])
        runner.populate()
        [job] = comprehensive_jobs(runner)
        positive = elements['Small.root']['verdict']['change']
        key = 'Small.root:' + ','.join(sorted([positive, negative]))
        self.assertEqual(job['task']['conflicts'], [key])
        self.assertEqual(job['task']['conflict_proofs'], {
            key: {'statement': {'Small.root': elements['Small.root']['verdict']['sequence']},
                  'negation': {'Small.notRoot': elements['Small.notRoot']['verdict']['sequence']}}})

    def test_published_comprehensive_review_is_not_reassigned_for_a_statement_it_left_contested(self):
        # A contested statement's opposing judgments are assigned once, as <statement>:<change IDs>.
        # A review that leaves the statement contested is not assigned again; a changed opposition is.
        self.contested()
        runner = Runner(self.instance, self.skill)
        elements = runner.model['elements']
        sides = sorted(elements[name]['verdict']['change'] for name in ('Small.root', 'Small.notRoot'))
        runner.populate()
        [job] = comprehensive_jobs(runner)
        key = 'Small.root:' + ','.join(sides)
        self.assertEqual((job['task']['concerns'], job['task']['conflicts']), ([], [key]))
        self.assertEqual(job['task']['conflict_proofs'], {
            key: {'statement': {'Small.root': elements['Small.root']['verdict']['sequence']},
                  'negation': {'Small.notRoot': elements['Small.notRoot']['verdict']['sequence']}}})
        # The review could not locate the failure, so the statement stays contested.
        publish_comprehensive(runner, job, comprehensive())
        self.assertEqual(runner.model['root_state'], 'contested')
        self.assertEqual(runner.state['processed_conflicts'], job['task']['conflicts'])
        runner.populate()
        self.assertEqual([j['id'] for j in comprehensive_jobs(runner)], [job['id']])
        # A proof on either side that is judged again changes the opposition, which has not been assigned yet.
        again, _ = self.replace_proof('Small.root', self.root_text(proof='intro n\n  sorry'),
                                      'By induction on $n$, written out for each step.', engine=runner)
        self.assertEqual(runner.model['root_state'], 'contested')
        runner.populate()
        pending = [j['task']['conflicts'] for j in comprehensive_jobs(runner) if j['status'] == 'pending']
        self.assertEqual(pending, [['Small.root:' + ','.join(sorted([again, elements['Small.notRoot']['verdict']['change']]))]])


class InitializeTests(unittest.TestCase):
    """runner.initialize: the root is fixed without a proof, since the research is what proves or refutes it."""

    def setUp(self):
        shorten_pauses(self)
        # Removed by remove_tree, which waits for a file that a job host of `initialize` still holds as it ends.
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.root)

    def test_initial_settings_survive_an_interruption_and_reach_the_first_commit_and_pack_on_retry(self):
        from lean_broker import shared_folder
        from runtime_support import first_commit
        shared = self.root / 'shared'
        (shared / 'instances').mkdir(parents=True)
        settings = fixture_settings()
        settings['lean'].update(shared_broker=str(shared), env={'TEST_MARKER': 'fixture-compiler-value'})
        settings['mcp_servers'] = {'example': {'command': sys.executable, 'args': [],
                                               'env': {'TEST_MARKER': 'fixture-server-value'}}}
        partial = self.root / 'partial'
        with patch(__name__ + '.fixture_settings', return_value=settings):
            with patch('runner.start_build', side_effect=InterruptedError('stopped at build')), \
                    self.assertRaisesRegex(InterruptedError, 'stopped at build'):
                initialized(self.root, 'partial')
            self.assertEqual(read_json(partial / 'settings.json'), settings)
            self.assertFalse((partial / 'instance.json').exists())
            self.assertIsNone(shared_folder(Paths(partial)))
            with self.assertRaises(FileExistsError):
                initialized(self.root, 'partial')
            # The same preparation succeeds at an unused path. No tool server or research session starts.
            fresh = initialized(self.root, 'fresh')
        self.assertEqual(shared_folder(Paths(fresh)), shared.resolve())
        self.assertEqual(json.loads(git(fresh, 'show', first_commit(fresh) + ':settings.json')), settings)
        self.assertEqual(list((fresh / 'sessions').iterdir()), [])
        engine = Runner(fresh)
        session = engine.session_dir('spreview')
        session.mkdir()
        engine.make_pack(session.name, {'role': 'attempt', 'task': {}, 'pipeline': None})
        self.assertEqual(read_json(session / 'input.json')['settings'], settings)
        pack = (session / 'pack.md').read_text(encoding='utf-8')
        self.assertIn('fixture-compiler-value', pack)
        self.assertIn('fixture-server-value', pack)

    def test_init_finds_open_proofs_in_indirect_imports_and_lists_only_fixed_files(self):
        root = ROOT.replace('import Small.Defs', 'import Small.Middle')
        modules = {'Small/Middle.lean': module_text('', imports=('Small.Facts',)),
                   'Small/Facts.lean': module_text(theorem('gap', SUM_ZERO) + '\n\nprivate ' +
                                                  'theorem hidden : True := by\n  sorry'),
                   'Small/Side.lean': module_text(theorem('side', SUM_ZERO))}
        records = {'Small/gap.md': record_text('Empty sum.'), 'Small/side.md': record_text('Side claim.')}
        with self.assertRaises(ValueError) as refused:
            initialized(self.root, 'open', root=root, modules=modules, records=records)
        reason = str(refused.exception)
        self.assertIn('Small.gap', reason)
        self.assertIn('hidden', reason)
        self.assertNotIn('Small.side', reason)
        self.assertFalse((self.root / 'open/.git').exists())
        (self.root / 'open-canon/lean/Small/Facts.lean').write_text(
            module_text(theorem('gap', SUM_ZERO, proof='rfl')), encoding='utf-8')
        fixed = initialize(self.root / 'fixed', self.root / 'goal.md', self.root / 'open-canon',
                           'Small.root', self.root / 'settings.json')
        self.assertEqual(fixed, {'Small.Defs': ['Small.oddSum'], 'Small.Middle': [], 'Small.Facts': ['Small.gap']})
        self.assertIn('Small.Middle', read_json(self.root / 'fixed/canon/index.json')['modules'])

    def test_a_canon_refused_after_the_folder_was_created_leaves_no_instance(self):
        # After creating the folder, init can still reject the library (operator/start.md). Change one thing
        # in each case so the library fails to compile, the root is not a theorem, or the root already has a
        # proof in Lean or in its record.
        broken = ROOT.replace('/-- The sum', '-- fail: unknown constant Small.gone\n/-- The sum')
        # A module that imports itself: the broker refuses the build before any compile, so no module is named.
        cyclic = ROOT.replace('public import Small.Defs', 'public import Small.Defs\npublic import Small.Root')
        complete = ROOT.replace('  sorry', '  rfl')
        written = RECORDS['Small/root.md'] + '\n## Proof\n\nBy induction on $n$, comparing consecutive squares.\n'
        proved = ('the root declaration Small.root already has a proof',)
        # The refusal of a module gives the exit code of its compile, which alone tells a compile that Lean rejected
        # from one that the system ended (reference/lean.md); the stand-in compiler rejects with code 1.
        cases = (('broken', ('The initial build failed', 'Small.Root: finished (exit code 1)',
                             'unknown constant Small.gone'), {'root': broken}),
                 ('cycle', ('The initial build failed', 'build: failed', 'import cycle'), {'root': cyclic}),
                 ('definition', ('the root declaration Small.oddSum is not a theorem of the canon',),
                  {'declaration': 'Small.oddSum'}),
                 ('lean', proved, {'root': complete}),
                 ('written', proved, {'records': {'Small/root.md': written}}))
        for name, reasons, changed in cases:
            with self.subTest(name):
                with self.assertRaises(ValueError) as refused:
                    initialized(self.root, name, **changed)
                for reason in reasons:
                    self.assertIn(reason, str(refused.exception))
                self.assertIn('run init with a new destination', str(refused.exception))
                self.assertFalse((self.root / name / 'instance.json').exists())

    def test_a_server_whose_command_is_not_found_is_refused_before_anything_is_created(self):
        # A session whose server does not start begins its turn without the tool and reports nothing.
        config = fixture_settings()
        config['mcp_servers'] = {'scholarly': {'command': str(self.root / 'absent' / 'python.exe'), 'args': []},
                                 'remote': {'url': 'https://example.invalid/mcp'}}
        with patch(__name__ + '.fixture_settings', return_value=config), \
                self.assertRaisesRegex(ValueError, r'mcp_servers names a command that was not found: scholarly \('):
            initialized(self.root, 'unattached')
        self.assertFalse((self.root / 'unattached').exists())

    def test_the_other_refusals_made_before_anything_is_created_leave_nothing_behind(self):
        # Before it creates the instance folder, init also refuses an empty root file, a canon folder without
        # lean/, with a lean/ that holds no Lean file or with more than one top-level module name, a settings file
        # that is not valid, and a path that exists (operator/start.md). A root file that
        # is not UTF-8 it refuses with the sentence of the empty one. Each case differs in one thing from the input
        # of the last case, which init accepts until it meets the existing path.
        goal, blank, settings, invalid = (self.root / name for name in ('goal.md', 'blank.md', 'settings.json', 'invalid.json'))
        goal.write_text('For every natural number n, the sum of the first n odd numbers is n * n.', encoding='utf-8')
        blank.write_text(' \n', encoding='utf-8')
        # The sentence of goal.md in UTF-16, whose first bytes, the byte order mark, are no UTF-8.
        encoded = self.root / 'utf16.md'
        encoded.write_text(goal.read_text(encoding='utf-8'), encoding='utf-16')
        write_json(settings, fixture_settings())
        write_json(invalid, {**fixture_settings(), 'max_sessions': 0})
        # A settings file that is no JSON. Its refusal names the file: the error of the parsing names none.
        garbled = self.root / 'garbled.json'
        garbled.write_text('{not json', encoding='utf-8')
        whole, bare, hollow, two = (self.root / name for name in ('whole', 'bare', 'hollow', 'two'))
        write_canon(whole)
        (bare / 'records').mkdir(parents=True)
        (hollow / 'lean').mkdir(parents=True)
        write_canon(two)
        (two / 'lean/Other.lean').write_text('module\n', encoding='utf-8')
        target = self.root / 'instance'
        cases = (('the root statement must be nonempty UTF-8', blank, whole, settings),
                 ('the root statement must be nonempty UTF-8', encoded, whole, settings),
                 ('the canon folder needs lean/', goal, bare, settings),
                 ('The lean/ folder contains no .lean files', goal, hollow, settings),
                 ('one top-level library name. Found Other, Small', goal, two, settings),
                 ('max_sessions must be a positive integer', goal, whole, invalid),
                 (r'the settings file .*garbled\.json is not UTF-8 JSON', goal, whole, garbled))
        for message, root, canon, config in cases:
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                initialize(target, root, canon, 'Small.root', config)
            self.assertFalse(target.exists())
        for name in ('lean', 'records'):
            nested = whole / name / 'run'
            with self.subTest(folder=name), self.assertRaisesRegex(ValueError, 'outside the folders that init copies'):
                initialize(nested, goal, whole, 'Small.root', settings)
            self.assertFalse(nested.exists())
        target.mkdir()
        with self.assertRaises(FileExistsError):
            initialize(target, goal, whole, 'Small.root', settings)
        self.assertEqual(list(target.iterdir()), [])

    def test_a_record_that_is_not_utf8_is_refused_by_its_path(self):
        # init reads a record for every declaration of the canon folder, so its refusal of one that is not UTF-8
        # names the record, as its refusal of a malformed record does: the error of the decoding names no file.
        # The record of the root is written here in UTF-16, whose first bytes, the byte order mark, are no UTF-8.
        # The refusal comes after the folder was created and before anything is compiled, so no broker is
        # started and the folder is no instance.
        canon, goal, settings = (self.root / name for name in ('canon', 'goal.md', 'settings.json'))
        write_canon(canon)
        (canon / 'records/Small/root.md').write_text(RECORDS['Small/root.md'], encoding='utf-16')
        goal.write_text('For every natural number n, the sum of the first n odd numbers is n * n.', encoding='utf-8')
        write_json(settings, fixture_settings())
        with self.assertRaisesRegex(ValueError, r'^Small/root\.md: the record is not UTF-8$'):
            initialize(self.root / 'instance', goal, canon, 'Small.root', settings)
        self.assertFalse((self.root / 'instance/instance.json').exists())

    def test_a_file_that_an_ignore_rule_names_is_in_the_first_commit(self):
        # The first commit holds the instance as it began: the lock on the definition modules and the check of a
        # settled root read the index and the files of the modules from it (canon.definition_modules,
        # Runner.check_root). Git leaves out of `git add` what an ignore rule names. Such a rule can stand in the
        # canon folder that init was given, as here, or in the Git configuration of whoever runs init. The
        # repository and every Git call are real.
        instance = initialized(self.root, 'ignored', records={'.gitignore': 'oddSum.md\n'})
        self.addCleanup(stop_broker, instance)
        self.assertEqual(git(instance, 'ls-tree', '-r', '--name-only', 'HEAD', '--', 'canon/records').splitlines(),
                         ['canon/records/.gitignore', 'canon/records/Small/oddSum.md', 'canon/records/Small/root.md'])

    def test_a_read_only_file_of_the_canon_folder_is_writable_in_the_instance(self):
        # A file of the canon folder that init is given can carry the read-only flag, as a file does that was
        # protected against change or taken from an archive. Windows refuses to replace or to remove a file with
        # that flag, and a publication replaces the root's module and its record when the root receives its proof
        # (canon.sync_tree, canon.apply_written). So init copies the files without the flag. The flag is set on
        # real files, and the instance is created by runner.initialize.
        canon, goal, settings = (self.root / name for name in ('canon', 'goal.md', 'settings.json'))
        write_canon(canon)
        protected = ('lean/Small/Root.lean', 'records/Small/root.md')
        for name in protected:
            os.chmod(canon / name, 0o444)
        goal.write_text('For every natural number n, the sum of the first n odd numbers is n * n.', encoding='utf-8')
        write_json(settings, fixture_settings())
        initialize(self.root / 'instance', goal, canon, 'Small.root', settings)
        self.addCleanup(stop_broker, self.root / 'instance')
        for name in protected:
            self.assertTrue(os.access(self.root / 'instance/canon' / name, os.W_OK), name)

    def test_a_broker_that_init_started_and_that_has_no_receipt_yet_ends_with_the_command(self):
        # A broker writes its receipt some seconds after it was started, and init refuses when none is alive at
        # the end of the wait of its build (lean_broker.ensure_broker). The broker that the build started has no
        # receipt then, and init ends it all the same: left behind, it would go on holding broker.log in the
        # folder of an instance that was not created, and nothing would end it. The stand-in is a broker that
        # never gets as far as its receipt, as in the test of the finalize pipeline, and the wait is shortened.
        # The canon, the settings and init itself are those of the tests above.
        from lean_broker import started_brokers, terminate_tree
        slow = self.root / 'slow_broker.py'
        slow.write_text('import time\ntime.sleep(120)\n', encoding='utf-8')
        paths = Paths(self.root / 'unready')

        def ended():
            for process in started_brokers(paths):
                terminate_tree(process.pid)
                process.wait(timeout=30)

        self.addCleanup(ended)
        with patch('lean_broker.SCRIPT', slow), patch('lean_broker.READY_SECONDS', 0.5), \
                self.assertRaisesRegex(RuntimeError, 'No Lean broker became ready'):
            initialized(self.root, 'unready')
        self.assertEqual(started_brokers(paths), [])


class SettingsTests(unittest.TestCase):
    def test_the_literature_server_is_attached_by_default_and_can_be_left_out(self):
        attached = defaults()['mcp_servers']
        self.assertEqual(list(attached), ['scholarly'])
        # The server of the repository that holds this skill, started without institutional logins.
        home = Path(__file__).resolve().parents[5] / 'services' / 'scholarly-mcp'
        self.assertEqual(attached['scholarly']['args'], [(home / 'server.py').as_posix(), '--public-only'])
        self.assertEqual(Path(attached['scholarly']['command']).parents[1], home / '.venv')
        # An omitted `mcp_servers` receives the default; a given one replaces it, the empty one included.
        self.assertEqual(validate({})['mcp_servers'], attached)
        self.assertEqual(validate({'mcp_servers': {}})['mcp_servers'], {})
        other = {'explicit': {'command': sys.executable, 'args': ['server.py']}}
        self.assertEqual(validate({'mcp_servers': other})['mcp_servers'], other)

    def test_launch_interval_must_be_nonnegative_seconds(self):
        for bad in (-1, 1.5, '180'):
            config = defaults()
            config['launch_interval'] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'launch_interval'):
                validate(config)

    def test_the_installed_scheduling_defaults(self):
        config = defaults()
        self.assertEqual({key: config[key] for key in ('max_sessions', 'explore_every', 'organizer_every_records',
                                                       'launch_interval', 'retry_seconds', 'retry_max_seconds')},
                         {'max_sessions': 4, 'explore_every': 1, 'organizer_every_records': 3,
                          'launch_interval': 180, 'retry_seconds': 60, 'retry_max_seconds': 1800})
        astra = [{'model': 'codex/gpt-6.2-astra', 'effort': 'xhigh'}]
        self.assertEqual(config['models'], astra)
        self.assertEqual(config['roles'], {
            'attempt': astra, 'explore': astra, 'organizer': astra,
            'formalizer': [{'model': 'codex/gpt-6.2-sol', 'effort': 'xhigh'}],
            'peer': [{'model': 'claude/claude-opus-5-5', 'effort': 'xhigh'}],
            'review': [{'model': 'claude/claude-fable-5-2', 'effort': 'xhigh'}],
        })

    def test_sorry_axiom_cannot_be_enabled(self):
        config = defaults()
        config['lean']['allowed_axioms'].append('sorryAx')
        with self.assertRaisesRegex(ValueError, 'sorryAx cannot be allowed'):
            validate(config)

    def test_legacy_or_misspelled_settings_are_rejected(self):
        legacy = {**defaults(), 'limit_wait_seconds': 5}
        misspelled = defaults()
        misspelled['lean']['memory_budget'] = 4096
        executable = defaults()
        executable['cli']['Codex'] = 'C:/tools/codex.exe'
        for name, config in (('legacy', legacy), ('misspelled', misspelled), ('executable', executable)):
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'unknown setting'):
                validate(config)
        role = defaults()
        role['roles']['reviewer'] = role['roles'].pop('review')
        with self.assertRaisesRegex(ValueError, r'unknown setting: roles\.reviewer'):
            validate(role)

    def test_acceptance_criteria_apply_by_default_and_can_be_turned_off(self):
        applied = {'decline_reducible_proofs': True, 'decline_uncomprehended_computation': True}
        self.assertEqual(defaults()['acceptance'], applied)
        self.assertEqual(validate({})['acceptance'], applied)
        one_off = validate({'acceptance': {'decline_uncomprehended_computation': False}})['acceptance']
        self.assertEqual(one_off, {**applied, 'decline_uncomprehended_computation': False})
        cases = (('acceptance must be an object', {'acceptance': True}),
                 (r'unknown setting: acceptance\.decline_computation',
                  {'acceptance': {'decline_computation': False}}),
                 ('acceptance.decline_reducible_proofs must be true or false',
                  {'acceptance': {'decline_reducible_proofs': 0}}))
        for pattern, config in cases:
            with self.subTest(pattern), self.assertRaisesRegex(ValueError, pattern):
                validate(config)

    def test_malformed_setting_structure_is_rejected_by_name(self):
        def lean(**changed):
            config = defaults()
            config['lean'].update(changed)
            return config

        cli_path = defaults()
        cli_path['cli']['codex'] = 5
        cases = (('schema 1 object', {**defaults(), 'schema': 2}),
                 ('cli must be an object', {**defaults(), 'cli': 'C:/tools/codex.exe'}),
                 ('lean must be an object', {**defaults(), 'lean': []}),
                 ('max_sessions must be a positive integer', {**defaults(), 'max_sessions': 0}),
                 ('retry_max_seconds must be at least retry_seconds',
                  {**defaults(), 'retry_seconds': 60, 'retry_max_seconds': 30}),
                 ('roles must be an object', {**defaults(), 'roles': []}),
                 ('mcp_servers must map', {**defaults(), 'mcp_servers': {'scholarly': 'server.py'}}),
                 ('models must be a nonempty list', {**defaults(), 'roles': {}, 'models': []}),
                 ('roles.attempt must be a nonempty list', {'roles': {'attempt': []}}),
                 ('model entries need exactly', {**defaults(), 'models': ['codex/gpt-6.1-sol']}),
                 ('fallback', {**defaults(), 'models': [{'model': 'claude/opus', 'effort': 'xhigh', 'fallback': True}]}),
                 # Every role has a list of its own here, so no role reads `models`. The paper command and the
                 # finalize pipeline still take their writing model from its first entry, so the list is checked.
                 ('models must be a nonempty list',
                  {**defaults(), 'roles': dict.fromkeys(('attempt', 'explore', 'formalizer', 'peer', 'review', 'organizer'),
                                                        defaults()['models']), 'models': []}),
                 ('cli.codex must be', cli_path),
                 ('cli.claude must be', {'roles': {}, 'cli': {'claude': None}}),
                 ('cli.codex must be', {'roles': {}, 'adversarial_models': [], 'cli': {'codex': ' '},
                                        'models': [{'model': 'claude/opus', 'effort': 'xhigh'}]}),
                 ('lean.cache_epoch must be nonempty text', lean(cache_epoch=' ')),
                 ('lean.version_command must be a nonempty command array', lean(version_command=[])),
                 ('lean.cwd must be', lean(cwd=5)),
                 ('lean.env must map strings to strings', lean(env={'PATH': 5})),
                 ('lean.threads must be a positive integer$', lean(threads=2.0)),
                 ('lean.memory_budget_mb must be a positive integer or null', lean(memory_budget_mb=0)),
                 ('lean.confidence must be a nonnegative finite number', lean(confidence='1.3')),
                 ('lean.confidence must be a nonnegative finite number', lean(confidence=10**400)),
                 ('lean.default_spread must be a nonnegative finite number', lean(default_spread=10**400)),
                 ('allowed_axioms must be a string list', lean(allowed_axioms='propext')))
        for pattern, config in cases:
            with self.subTest(pattern), self.assertRaisesRegex(ValueError, pattern):
                validate(config)


if __name__ == '__main__':
    unittest.main()
