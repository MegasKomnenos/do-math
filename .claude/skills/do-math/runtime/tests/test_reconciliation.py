"""Partial publication and reconciliation: a reviewed candidate that meets a canon changed under it.

While a candidate waits for its review and for its turn, other publications change the canon. Where one of them
replaced a text or a proof that the candidate replaces as well, the runner holds that part back with what cannot be
published apart from it, publishes the rest with the verdicts of the review, and gives what it held back to one peer
with the versions that conflict, the original candidate and the review (Runner.separate_candidate,
Runner.queue_reconciliation). Where nothing can be published by itself, the whole candidate goes to that peer
(Runner.reconcile). A candidate that Lean rejects on the current canon is no conflict: it goes to a replacement peer
as before, which is now also given the review (test_publication.py).
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import runner as runtime
from check import check_session, tree_hashes
from knowledge import replay
from coordination import board, question_availability, question_blocked, repair_round
from runner import intake_chain
from runtime_support import read_json, write_json
from support import InstanceCase, RECORDS, SUM_ZERO, module_text, theorem, record_text
from canon_tool import log
from test_publication import (APPROACH, FURTHER, INFORMAL, ORIGINAL, PAIRING, ROOT_RECORD, SKETCH, STEP, STEP_RECORD,
                              UNDERSTANDING, UNDERSTOOD, ZERO, ZERO_RECORD, PublicationCase, write)

PAIRING_APPROACH = APPROACH.replace('Compare the sum', 'Relate the sum')


class ReconciliationCase(PublicationCase):
    def reconciliations(self, engine, parent):
        """The pipelines whose submission reconciles or repairs the work of `parent`."""
        return [pipeline for pipeline in engine.state['pipelines'].values()
                if (pipeline.get('submission') or {}).get('task') == parent]

    def parent(self, engine, folder):
        return engine.state['pipelines'][self.review_job(engine, folder)['pipeline']]

    def one_reconciliation(self, engine, folder):
        """The one pipeline that reconciles the candidate `folder`, its submission folder's output and the task of
        its peer, after checking what every reconciliation shares."""
        parent = self.parent(engine, folder)
        [pipeline] = self.reconciliations(engine, parent['id'])
        source = engine.session_dir(pipeline['producer'])
        job = engine.state['jobs'][pipeline['id'] + ':peer']
        self.assertEqual((pipeline['role'], pipeline['stage'], job['status'], job['role']),
                         ('submission', 'peer', 'pending', 'peer'))
        self.assertEqual(job['task']['submission'], pipeline['submission'])
        self.assertEqual(job['task']['source'], str(source))
        self.assertEqual(read_json(source / 'submission.json')['task'], parent['id'])
        # The parent's review is not cancelled and no peer of the parent's pipeline makes the candidate again.
        self.assertFalse([j for j in engine.state['jobs'].values()
                          if j['pipeline'] == parent['id'] and j['status'] == 'pending'])
        self.assertEqual(engine.state['sessions'][parent['review']]['status'], 'integrated')
        self.assertEqual(self.review_job(engine, folder)['status'], 'done')
        # What descends from a pipeline is found through `task`, as the repairs of a part of an intake are.
        self.assertIn(pipeline['id'], intake_chain(engine.state['pipelines'], parent['id']))
        return pipeline, source / 'output', job['task']

    def material(self, output, folder='reconciliation'):
        return read_json(output / folder / 'conflicts.json')

    def entry_conflict(self, *, step=False, pairing=None):
        """Prepare an edit to the published induction entry, then publish a competing edit first."""
        path = 'Small/root/induction.md'
        _, engine = self.publish(self.candidate(approaches={path: APPROACH}))
        entries = {path: FURTHER}
        if pairing is not None:
            entries['Small/root/pairing.md'] = pairing
        waiting = self.candidate(approaches=entries,
                                 modules={'Small/Step.lean': STEP} if step else None,
                                 records={'Small/oddSum_succ.md': STEP_RECORD} if step else None)
        self.publish(self.candidate(approaches={path: PAIRING_APPROACH}), engine=engine)
        return waiting, engine


class PartialPublicationTests(ReconciliationCase):
    def test_the_elements_are_published_and_an_approach_entry_replaced_meanwhile_goes_to_reconciliation(self):
        # Case L09 of the post-mortem: a candidate adds a module of new elements and carries an approach entry
        # further. While it waits, another publication carries the same entry further in its own way. The elements
        # do not depend on the entry, so they are published with the review's verdicts; the newer entry stays; the
        # candidate's entry goes, with both versions and the one it was written against, to one peer.
        _, engine = self.publish(self.candidate(approaches={'Small/root/induction.md': APPROACH}))
        entry = self.canon().approaches / 'Small/root/induction.md'
        against = entry.read_bytes()
        waiting = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD},
                                 approaches={'Small/root/induction.md': FURTHER})
        self.publish(self.candidate(approaches={'Small/root/induction.md': PAIRING_APPROACH}), engine=engine)
        newer = entry.read_bytes()
        flushed = set()
        fsync = runtime.os.fsync

        def flush(fd):
            flushed.add(runtime.os.fstat(fd).st_ino)
            return fsync(fd)

        with patch.object(runtime.os, 'fsync', side_effect=flush):
            cid, engine = self.publish(waiting, engine=engine)
        self.assertIsNotNone(cid)
        canon = self.canon()
        with self.subTest('the elements are published with the verdicts of the review'):
            self.assertEqual((canon.lean / 'Small/Step.lean').read_text(encoding='utf-8'), STEP)
            self.assertEqual((canon.records / 'Small/oddSum_succ.md').read_text(encoding='utf-8'), STEP_RECORD)
            model = replay(self.instance)
            self.assertEqual(model['elements']['Small.oddSum_succ']['standing'], 'accepted')
            self.assertEqual(model['elements']['Small.oddSum_succ']['verdict']['change'], cid)
        with self.subTest('the entry the other publication wrote stays'):
            self.assertEqual(entry.read_bytes(), newer)
        withheld = {'texts': ['approaches/Small/root/induction.md'], 'replace': [], 'resolutions': []}
        with self.subTest('the published change names what it held back'):
            folder = self.instance / 'knowledge/changes' / cid
            applied = read_json(folder / 'applied.json')
            self.assertEqual({key: applied['withheld'][key] for key in withheld}, withheld)
            self.assertEqual(applied['added'], ['Small.oddSum_succ'])
            self.assertIn('approaches/Small/root/induction.md has changed since preparation',
                          applied['withheld']['conflicts'][0]['reason'])
            self.assertEqual(replay(self.instance)['changes'][cid]['withheld'], applied['withheld'])
            self.assertIn('Deferred because of conflicting publications: approaches/Small/root/induction.md. '
                          'See pipeline ' + applied['withheld']['pipeline'],
                          log(replay(self.instance), 20, name=cid))
        pipeline, output, task = self.one_reconciliation(engine, waiting)
        parent = self.parent(engine, waiting)
        with self.subTest('one peer reconciles it, with a submission of the review and no repair'):
            self.assertEqual(pipeline['id'], applied['withheld']['pipeline'])
            self.assertEqual({key: pipeline['submission'][key] for key in ('by', 'role', 'task', 'change', 'repair',
                                                                         'reconciliation')},
                             {'by': parent['review'], 'role': 'reconciliation', 'task': parent['id'], 'change': cid,
                              'repair': False, 'reconciliation': 'reconciliation'})
            self.assertEqual((parent['stage'], parent['record']), ('done', cid))
            self.assertIn(parent['review'] + ':reconciliation', engine.state['seen_requests'])
        with self.subTest('the material holds the three versions, the candidate and the review'):
            material = self.material(output)
            [row] = material['texts']
            self.assertEqual((row['candidate'], row['canon'], row['base_state']),
                             ('approaches/Small/root/induction.md', 'approaches/Small/root/induction.md', 'found'))
            self.assertEqual((output / row['proposed']).read_text(encoding='utf-8'), FURTHER)
            self.assertEqual((output / row['base']).read_bytes(), against)
            self.assertEqual((output / row['current']).read_bytes(), newer)
            for version in ('proposed', 'base', 'current'):
                with (output / row[version]).open('rb') as stream:
                    self.assertIn(runtime.os.fstat(stream.fileno()).st_ino, flushed, version)
            self.assertEqual(row['base_commit'], runtime.git(self.instance, 'log', '-1', '--format=%H', '--',
                                                             f"knowledge/events/{self.events()[0]['id']}.json"))
            self.assertEqual((material['change'], material['whole'], material['candidate'], material['review']),
                             (cid, False, str(waiting), str(engine.session_dir(parent['review']))))
            report = (output / 'report.md').read_text(encoding='utf-8')
            for named in (cid, str(waiting), str(engine.session_dir(parent['review'])), row['proposed'], row['base'],
                          row['current'], 'has changed since preparation'):
                self.assertIn(named, report)
        with self.subTest('nothing remains of the publication'):
            self.assertIsNone(engine.state['publication'])
            self.assertEqual(self.leftovers(), [])
            self.assertEqual(runtime.git(self.instance, 'status', '--porcelain', '--', 'canon', 'knowledge'), '')

    def test_an_unrelated_record_edit_meanwhile_holds_back_that_record_and_its_evidence_alone(self):
        # The candidate adds an element and rewords the record of Small.oddSum, a definition whose proof it does not
        # replace, with a table beside it. Another publication rewords the same record and brings a table of the
        # same name and contents first. Only the record is held back: the element is published, the record and the table the
        # canon holds stay, and a file of evidence the canon does not have enters.
        reworded = RECORDS['Small/oddSum.md'] + '\n## Explanation\n\nThe sum of the first n odd numbers.\n'
        waiting = self.candidate(modules={'Small/Step.lean': STEP},
                                 records={'Small/oddSum_succ.md': STEP_RECORD, 'Small/oddSum.md': reworded},
                                 prepare=False)
        write(waiting / 'evidence/Small/oddSum/table.csv', 'n,sum\n0,0\n')
        write(waiting / 'evidence/Small/oddSum/more.csv', 'n,sum\n2,4\n')
        self.prepare(waiting)
        first = self.note_candidate('Each term is odd.')
        write(first / 'evidence/Small/oddSum/table.csv', 'n,sum\n0,0\n')
        self.prepare(first)
        _, engine = self.publish(first, role='explore', question='q0')
        record = (self.canon().records / 'Small/oddSum.md').read_bytes()
        cid, engine = self.publish(waiting, engine=engine)
        canon = self.canon()
        self.assertTrue((canon.lean / 'Small/Step.lean').is_file())
        self.assertEqual((canon.records / 'Small/oddSum.md').read_bytes(), record)
        self.assertEqual((canon.evidence / 'Small/oddSum/table.csv').read_text(encoding='utf-8'), 'n,sum\n0,0\n')
        self.assertEqual((canon.evidence / 'Small/oddSum/more.csv').read_text(encoding='utf-8'), 'n,sum\n2,4\n')
        applied = read_json(self.instance / 'knowledge/changes' / cid / 'applied.json')
        self.assertEqual((applied['records'], applied['withheld']['texts']),
                         (['Small.oddSum_succ'], ['records/Small/oddSum.md']))
        _, output, _ = self.one_reconciliation(engine, waiting)
        [row] = self.material(output)['texts']
        self.assertEqual(((output / row['proposed']).read_text(encoding='utf-8'), (output / row['current']).read_bytes(),
                          (output / row['base']).read_text(encoding='utf-8')),
                         (reworded, record, RECORDS['Small/oddSum.md']))

    def test_a_proof_replaced_meanwhile_is_held_back_with_its_record_and_entry_and_the_new_elements_are_published(self):
        # The candidate adds the inductive step, gives the root an informal proof from it, rewrites the root's
        # record and enters its approach. Another publication gives the root a proof first. The new proof, its
        # record and the approach entry on the root belong together and are held back; the step is published.
        waiting = self.induction()
        _, engine = self.publish(self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD}))
        current = self.root_declaration()
        record = (self.canon().records / 'Small/root.md').read_bytes()
        cid, engine = self.publish(waiting, self.verdicts(waiting), engine=engine)
        canon = self.canon()
        self.assertEqual((canon.lean / 'Small/Step.lean').read_text(encoding='utf-8'), STEP)
        self.assertEqual((self.root_declaration(), (canon.records / 'Small/root.md').read_bytes()), (current, record))
        self.assertFalse((canon.approaches / 'Small/root/induction.md').exists())
        self.assertEqual(replay(self.instance)['elements']['Small.root']['uses'], [])
        applied = read_json(self.instance / 'knowledge/changes' / cid / 'applied.json')
        self.assertEqual((applied['added'], applied['replaced']), (['Small.oddSum_succ'], []))
        self.assertEqual({key: applied['withheld'][key] for key in ('replace', 'texts')},
                         {'replace': ['Small.root'],
                          'texts': ['approaches/Small/root/induction.md', 'records/Small/root.md']})
        # The change that a replay reads names no replacement it did not make.
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'change.json')['replace'], [])
        _, output, _ = self.one_reconciliation(engine, waiting)
        material = self.material(output)
        [proof] = material['proofs']
        self.assertEqual((proof['declaration'], proof['imports'], proof['base_state']), ('Small.root', ['Small.Step'], 'found'))
        self.assertEqual(((output / proof['proposed']).read_text(encoding='utf-8'),
                          (output / proof['base']).read_text(encoding='utf-8'),
                          (output / proof['current']).read_text(encoding='utf-8')), (INFORMAL, ORIGINAL, current))
        self.assertIn('the proof of Small.root was replaced by another publication', material['conflicts'][0]['reason'])
        self.assertEqual(sorted(row['candidate'] for row in material['texts']),
                         ['approaches/Small/root/induction.md', 'records/Small/root.md'])
        report = (output / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The written argument can change', report)
        self.assertIn('records/Small/root.md', report)
        self.assertIn('claims that rely on the deferred work', report)

    def test_merged_questions_keep_each_proposals_base_for_reconciliation(self):
        self.questions('qops', [{'id': q, 'statement': 'Why squares?', 'grounds': 'The same pattern.'}
                                for q in ('op-a', 'op-b')])
        _, engine = self.publish(self.candidate(understanding={'op-a.md': UNDERSTANDING, 'op-b.md': UNDERSTOOD}))
        before = {f'questions/{q}.md': (self.canon().questions / f'{q}.md').read_bytes()
                  for q in ('op-a', 'op-b')}
        waiting = self.candidate(understanding={'op-a.md': UNDERSTOOD, 'op-b.md': UNDERSTANDING})
        self.organize(merge_questions=[{'from': 'op-a', 'into': 'op-b', 'reason': 'Same question.'}],
                      engine=engine)
        cid, _ = self.publish(waiting, engine=engine, role='explore', question='op-a', expect=False)
        self.assertIsNone(cid)
        pipeline, output, _ = self.one_reconciliation(engine, waiting)
        self.assertEqual(pipeline['submission']['held_question'], 'op-b')
        rows = self.material(output)['texts']
        self.assertCountEqual([row['candidate'] for row in rows], list(before))
        self.assertEqual(len({row['base'] for row in rows}), 2)
        for row in rows:
            self.assertEqual((row['canon'], row['base_state']), ('questions/op-b.md', 'found'))
            self.assertEqual((output / row['base']).read_bytes(), before[row['candidate']])
            self.assertEqual((output / row['current']).read_bytes(), before['questions/op-b.md'])
            self.assertEqual((output / row['proposed']).read_bytes(), (waiting / row['candidate']).read_bytes())

    def test_a_question_id_taken_during_review_defers_only_the_admitted_proposal(self):
        from check import change_check
        proposed = {'id': 'speer-scale', 'statement': 'Why this scale?', 'grounds': 'A shared loss.'}
        independent = {**proposed, 'id': 'speer-limit', 'statement': 'Does the limit exist?'}
        waiting = self.candidate(questions=[proposed, independent])
        change_check(waiting, replay(self.instance), 'speer')
        self.questions('qops', [{**proposed, 'id': 'speer-Scale', 'statement': 'Which examples are extremal?'}])
        cid, engine = self.publish(waiting)
        model = replay(self.instance)
        self.assertEqual(model['questions']['speer-Scale']['source'], 'qops')
        self.assertNotIn('speer-scale', model['questions'])
        self.assertEqual(model['questions']['speer-limit']['source'], cid)
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'change.json')['questions'],
                         [independent])
        pipeline, output, _ = self.one_reconciliation(engine, waiting)
        self.assertEqual(model['changes'][cid]['withheld']['pipeline'], pipeline['id'])
        self.assertEqual(self.material(output)['conflicts'][0]['question'], 'speer-scale')
        self.assertIn('the proposal for question speer-scale', log(model, 20, name=cid))

    def test_an_understanding_text_replaced_meanwhile_is_held_back_with_the_resolution_it_carries(self):
        self.questions('qops', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        explored = {'role': 'explore', 'question': 'op-a'}
        _, engine = self.publish(self.candidate(understanding={'op-a.md': UNDERSTANDING}), **explored)
        waiting = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD},
                                 understanding={'op-a.md': UNDERSTOOD},
                                 resolutions=[{'id': 'r1', 'question': 'op-a', 'explanation': 'Settled.'}])
        self.publish(self.candidate(understanding={'op-a.md': UNDERSTANDING.replace('grows', 'increases')}),
                     engine=engine, **explored)
        cid, engine = self.publish(waiting, engine=engine, **explored)
        model = replay(self.instance)
        self.assertEqual(model['questions']['op-a']['resolutions'], [])
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'change.json')['resolutions'], [])
        self.assertIn('Small.oddSum_succ', model['elements'])
        _, output, _ = self.one_reconciliation(engine, waiting)
        material = self.material(output)
        self.assertEqual([item['id'] for item in material['resolutions']], ['r1'])
        self.assertEqual([row['candidate'] for row in material['texts']], ['questions/op-a.md'])
        report = (output / 'report.md').read_text(encoding='utf-8')
        self.assertIn('resolution `r1` with the account of question `op-a`', report)
        self.assertIn('only if it answers that question', report)
        # The old pipeline has ended, but a second explorer would start from an obsolete account.
        recovered = runtime.Runner(self.instance, self.skill)
        rows = board(self.instance, recovered.state, recovered.model)
        self.assertNotIn('op-a', recovered.question_view()['free'])
        self.assertIn('holds this question', question_blocked(model, rows, {}, 'op-a', 'new', 'other'))
        pipeline, _, _ = self.one_reconciliation(recovered, waiting)
        self.assertEqual(pipeline['submission']['held_question'], 'op-a')
        pipeline['stage'] = 'done'
        self.assertIn('op-a', question_availability(self.instance, recovered.state, model)['free'])

    def test_a_reviewed_q0_description_can_be_the_entire_contribution(self):
        folder = self.candidate(title='A connection between two approaches')
        cid, engine = self.publish(folder, role='explore', question='q0')
        self.assertIsNotNone(cid)
        current = runtime.Runner(self.instance, self.skill)
        self.assertEqual(current.model['changes'][cid]['description'], read_json(folder / 'change.json')['description'])
        self.assertIn('q0', current.question_view()['free'])
        self.assertFalse(any(p.get('submission') for p in engine.state['pipelines'].values()))

    def test_q0_is_free_when_the_change_description_is_published_even_with_a_deferred_entry(self):
        waiting, engine = self.entry_conflict(pairing=PAIRING_APPROACH)
        cid, _ = self.publish(waiting, engine=engine, role='explore', question='q0')
        self.assertIsNotNone(cid)
        recovered = runtime.Runner(self.instance, self.skill)
        pipeline, _, _ = self.one_reconciliation(recovered, waiting)
        self.assertNotIn('held_question', pipeline['submission'])
        self.assertEqual(recovered.model['changes'][cid]['question'], 'q0')
        self.assertEqual(recovered.model['changes'][cid]['description'], read_json(waiting / 'change.json')['description'])
        self.assertIn('q0', recovered.question_view()['free'])
        self.assertFalse((self.canon().questions / 'q0.md').exists())

    def test_review_s_commentary_is_published_for_the_texts_published_alone(self):
        pairing = APPROACH.replace('Induction on the number of terms', 'Pairing each odd number with a gnomon')
        waiting, engine = self.entry_conflict(pairing=pairing)
        assessment = {**self.verdicts(waiting), 'entry_reviews': {'approaches/Small/root/induction.md': 'Further.',
                                                                  'approaches/Small/root/pairing.md': None}}
        cid, engine = self.publish(waiting, assessment, engine=engine)
        published = read_json(self.instance / 'knowledge/changes' / cid / 'assessment.json')
        self.assertEqual(published['entry_reviews'], {'approaches/Small/root/pairing.md': None})
        self.assertTrue((self.canon().approaches / 'Small/root/pairing.md').is_file())


class CombinedAndRepairTests(ReconciliationCase):
    def queued_conflict(self):
        """Leave the reviewed candidate in the queue so the test can change the repair request."""
        waiting, engine = self.entry_conflict(step=True)
        with patch.object(InstanceCase, 'drain'):
            self.publish(waiting, engine=engine, expect=False)
        return waiting, engine, self.review_job(engine, waiting)

    def test_what_the_review_wants_repaired_goes_to_the_same_peer_as_the_reconciliation(self):
        waiting, engine, job = self.queued_conflict()
        review = engine.session_dir(job['session'])
        write(review / 'output/repairs/report.md', 'Repair the record of the step: name the parity.\n')
        self.assertEqual(check_session(review), [])
        self.drain(engine)
        parent = self.parent(engine, waiting)
        pipeline, output, _ = self.one_reconciliation(engine, waiting)
        # One peer, given the repairs as a submission of the review, which the repair allowance counts.
        self.assertEqual(repair_round(engine.state['pipelines'], pipeline['id']), 1)
        self.assertEqual({key: pipeline['submission'][key] for key in ('by', 'role', 'task', 'reconciliation')},
                         {'by': parent['review'], 'role': 'review', 'task': parent['id'],
                          'reconciliation': 'reconciliation'})
        self.assertIn(parent['review'] + ':repairs', engine.state['seen_requests'])
        self.assertNotIn(parent['review'] + ':reconciliation', engine.state['seen_requests'])
        report = (output / 'report.md').read_text(encoding='utf-8')
        self.assertTrue(report.startswith('Repair the record of the step: name the parity.'))
        self.assertIn('reconciliation/report.md', report)
        self.assertIn('in one candidate', report)
        handoff = (output / 'reconciliation/report.md').read_text(encoding='utf-8')
        self.assertIn(f"knowledge/changes/{parent['record']}/applied.json", handoff)
        self.assertIn('task.source', handoff)
        self.assertIn('later changes', handoff)
        self.assertIn('approaches/Small/root/induction.md', (output / 'reconciliation/report.md').read_text(encoding='utf-8'))
        self.assertEqual([row['candidate'] for row in self.material(output)['texts']],
                         ['approaches/Small/root/induction.md'])

    def test_only_an_explicit_exception_can_combine_a_further_repair_with_reconciliation(self):
        waiting, engine, job = self.queued_conflict()
        parent = engine.state['pipelines'][job['pipeline']]
        parent['submission'] = {'by': 'searlier', 'role': 'review', 'task': 'pearlier', 'reason': None}
        review = engine.session_dir(job['session'])
        write(review / 'output/repairs/report.md', 'Supply the missing base case.\n')
        engine.save()
        fault, = check_session(review)
        self.assertIn('The candidate you review is itself a repair (round 1)', fault)
        self.assertIn('repair_exception', fault)
        self.assertIsNone(engine.repair_submission(job['session'], job))
        path = review / 'output/assessment.json'
        exception = 'Without the base case the induction does not prove the theorem.'
        runtime.write_json(path, {**read_json(path), 'repair_exception': exception})
        self.assertEqual(check_session(review), [])
        self.drain(engine)
        recovered = runtime.Runner(self.instance, self.skill)
        pipeline, _, _ = self.one_reconciliation(recovered, waiting)
        self.assertEqual(pipeline['submission']['repair_exception'], exception)
        self.assertEqual(repair_round(recovered.state['pipelines'], pipeline['id']), 2)

    def test_a_reconciliation_of_a_repair_says_that_it_is_one(self):
        waiting, engine, job = self.queued_conflict()
        parent = engine.state['pipelines'][job['pipeline']]
        parent['submission'] = {'by': 'searlier', 'role': 'review', 'task': 'pearlier', 'reason': None}
        engine.save()
        self.drain(engine)
        pipeline, _, _ = self.one_reconciliation(engine, waiting)
        self.assertEqual((pipeline['submission']['role'], pipeline['submission']['repair']), ('reconciliation', True))


class WholeReconciliationTests(ReconciliationCase):
    def test_opposite_links_prepared_together_need_reconciliation(self):
        self.publish(self.candidate(
            modules={'Small/Pair.lean': module_text('\n\n'.join(theorem(n, SUM_ZERO, proof='rfl')
                                                                for n in ('east', 'west')))},
            records={f'Small/{n}.md': record_text('Zero.') for n in ('east', 'west')}))

        def link(name, other):
            return self.candidate(replace={'Small.' + name: theorem(name, SUM_ZERO, proof='rfl')},
                                  records={f'Small/{name}.md': record_text('Zero.', proves='Small.' + other)})
        first, second = link('east', 'west'), link('west', 'east')
        # Both reviewers finish against the unlinked canon. Publish in queue order.
        with patch.object(InstanceCase, 'drain'):
            _, engine = self.publish(first, expect=False)
            self.publish(second, engine=engine, expect=False)
        self.drain(engine)
        self.assertIsNone(self.parent(engine, second)['record'])
        _, output, _ = self.one_reconciliation(engine, second)
        self.assertIn('Cycle in proves', (output / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(engine.model['elements']['Small.west']['proofs'], ['Small.west', 'Small.east'])
        self.assertIn('Cycle in proves', ' '.join(self.prepare(second, expect_ok=False)['errors']))


    def test_publications_cannot_redirect_an_earlier_approach_to_different_evidence_or_sources(self):
        for kind, path, contents in (
                ('evidence', 'evidence/Small/root/values.csv', ['lower', 'upper']),
                ('citation', 'bibliography.bib', ['@book{Sum, title={East}}', '@book{Sum, title={West}}'])):
            with self.subTest(kind=kind):
                candidates = []
                for i, text in enumerate(contents):
                    key = f'Small/root/{kind}{i}.md'
                    folder = self.candidate(approaches={key: APPROACH + '\nSee ' + path + ' and [Sum].\n'}, prepare=False)
                    write(folder / path, text)
                    self.prepare(folder)
                    candidates.append(folder)
                _, engine = self.publish(candidates[0])
                cid, engine = self.publish(candidates[1], engine=engine, expect=False)
                self.assertIsNone(cid)
                self.one_reconciliation(engine, candidates[1])
                self.assertIn(contents[0], (self.canon().root / path).read_text(encoding='utf-8'))
                self.assertFalse((self.canon().approaches / f'Small/root/{kind}1.md').exists())
                self.assertFalse(self.prepare(candidates[1], expect_ok=False)['ok'])


    def test_a_published_bibliography_entry_is_replaced_only_where_the_candidate_names_it_and_review_agrees(self):
        first, corrected, other = ('@book{Sum,\n  title = {East}\n}', '@book{Sum,\n  title = {East},\n  year = {1801}\n}',
                                   '@book{Sum,\n  title = {East},\n  year = {1802}\n}')

        def cites(name, entry, *named):
            folder = self.candidate(approaches={f'Small/root/{name}.md': APPROACH + '\nSee [Sum].\n'}, prepare=False)
            write(folder / 'bibliography.bib', entry + '\n')
            write_json(folder / 'change.json', {**read_json(folder / 'change.json'), 'replace_bibliography': list(named)})
            return folder

        bibliography = self.canon().bibliography
        base = cites('base', first)
        self.prepare(base)
        _, engine = self.publish(base)
        # Two candidates correct the same entry against the same published text, and a third does it for review to decline.
        candidates = [cites('year', corrected, 'Sum'), cites('late', other, 'Sum'), cites('declined', other, 'Sum')]
        for folder in candidates:
            receipt = self.prepare(folder)
            self.assertEqual(receipt['bibliography_bases'], {'Sum': first})
        declined = {**self.verdicts(candidates[2]),
                    'bibliography': [{'key': 'Sum', 'replaces': False, 'reason': 'The year is not in the source.'}]}
        kept, engine = self.publish(candidates[2], declined, engine=engine)
        self.assertEqual(bibliography.read_text(encoding='utf-8'), first + '\n')
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / kept / 'applied.json')['bibliography'], [])
        self.assertFalse((self.canon().history / 'bibliography').exists())
        cid, engine = self.publish(candidates[0], engine=engine)
        self.assertEqual(bibliography.read_text(encoding='utf-8'), corrected + '\n')
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json')['bibliography'], ['Sum'])
        self.assertEqual(engine.model['changes'][cid]['bibliography'], ['Sum'])
        self.assertIn('Bibliography entries replaced: Sum', log(engine.model, 1, name=cid))
        [left] = (self.canon().history / 'bibliography/Sum').iterdir()
        self.assertIn(cid, left.read_text(encoding='utf-8'))
        # The entry changed under the second candidate after it was prepared, so the whole of it is reconciled.
        late, engine = self.publish(candidates[1], engine=engine, expect=False)
        self.assertIsNone(late)
        _, output, _ = self.one_reconciliation(engine, candidates[1])
        self.assertIn('under Sum changed after this candidate was prepared', (output / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(bibliography.read_text(encoding='utf-8'), corrected + '\n')
        # An assessment that leaves a named key without a judgment does not pass.
        again = cites('unjudged', other, 'Sum')
        self.prepare(again)
        session = self.root / 'review-without-judgment'
        (session / 'output').mkdir(parents=True)
        write_json(session / 'input.json', {'instance': str(self.instance), 'session': 'review-without-judgment',
                                            'role': 'review', 'pipeline': None,
                                            'task': {'kind': 'candidate', 'candidate': str(again),
                                                     'candidate_hashes': tree_hashes(again)}})
        write_json(session / 'output/assessment.json', {**self.verdicts(again), 'bibliography': []})
        write(session / 'output/feedback.md', 'Checked.')
        [fault] = check_session(session)
        self.assertIn('"bibliography" needs one entry per key under "replace_bibliography"', fault)


    def assert_whole(self, engine, folder, reason, canon_before, events_before):
        """Nothing of the candidate was published, and the whole of it goes to one peer with the review."""
        self.assertEqual(self.canon_bytes(), canon_before)
        self.assertEqual([event['id'] for event in self.events()], events_before)
        parent = self.parent(engine, folder)
        self.assertEqual((parent['stage'], parent['record']), ('done', None))
        self.assertTrue(engine.state['sessions'][parent['review']]['withheld'])
        pipeline, output, task = self.one_reconciliation(engine, folder)
        material = self.material(output)
        self.assertEqual((material['change'], material['whole'], pipeline['submission']['change']), (None, True, None))
        self.assertIn(reason, ' '.join(conflict['reason'] for conflict in material['conflicts']))
        report = (output / 'report.md').read_text(encoding='utf-8')
        self.assertIn('published none of this candidate', report)
        self.assertIn('entire candidate', report)
        self.assertIn('recommended publication', report)
        self.assertIn('assessment.json', report)
        self.assertNotIn('accepted the candidate', task['submission']['reason'])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(engine.state['publish_queue'], [])
        self.assertEqual(self.leftovers(), [])
        return material, output

    def test_q0_stays_occupied_when_no_part_of_the_exploration_was_published(self):
        waiting, engine = self.entry_conflict()
        cid, _ = self.publish(waiting, engine=engine, role='explore', question='q0', expect=False)
        self.assertIsNone(cid)
        recovered = runtime.Runner(self.instance, self.skill)
        pipeline, _, _ = self.one_reconciliation(recovered, waiting)
        self.assertEqual(pipeline['submission']['held_question'], 'q0')
        self.assertNotIn('q0', recovered.question_view()['free'])

    def test_a_module_whose_name_another_publication_took_meanwhile_sends_the_whole_candidate(self):
        first = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD})
        second = self.candidate(modules={'Small/Step.lean': ZERO}, records={'Small/oddSum_zero.md': ZERO_RECORD},
                                approaches={'Small/root/induction.md': APPROACH})
        cid, engine = self.publish(first)
        before = self.canon_bytes()
        # The review was made before the other publication, so it compiled the candidate; that compile is not
        # made again here, and the proof is left undetermined, which needs none (InstanceCase.publish).
        unconfirmed = self.verdicts(second, **{'Small.oddSum_zero': {'correct': 'undetermined', 'accepted': False}})
        with patch('runner.start_build', wraps=runtime.start_build) as started:
            record, _ = self.publish(second, unconfirmed, engine=engine, expect=False)
        started.assert_not_called()
        self.assertIsNone(record)
        self.assert_whole(engine, second, 'the module Small/Step.lean already exists in the canon', before, [cid])

    def test_a_name_that_another_publication_declared_meanwhile_sends_the_whole_candidate(self):
        first = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD})
        second = self.candidate(modules={'Small/Next.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD})
        cid, engine = self.publish(first)
        before = self.canon_bytes()
        unconfirmed = self.verdicts(second, **{'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}})
        record, _ = self.publish(second, unconfirmed, engine=engine, expect=False)
        self.assertIsNone(record)
        self.assert_whole(engine, second, 'Small.oddSum_succ is declared in Small.Next', before, [cid])

    def test_a_new_statement_must_still_match_the_one_reviewed(self):
        waiting = self.candidate(modules={'Small/Step.lean': STEP},
                                 records={'Small/oddSum_succ.md': STEP_RECORD})
        before = self.canon_bytes()
        extract = runtime.update_index

        def changed_statement(*args, **kwargs):
            # Model a different elaboration in the publication build alone.
            index = extract(*args, **kwargs)
            index['entries']['Small.oddSum_succ']['statement_hash'] += '-changed'
            return index

        with patch('runner.update_index', side_effect=changed_statement):
            record, engine = self.publish(waiting, expect=False)
        self.assertIsNone(record)
        self.assert_whole(engine, waiting, 'Small.oddSum_succ no longer matches prepared.json', before, [])

    def test_a_runner_that_ends_after_the_reconciliation_was_queued_queues_it_once(self):
        first = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        second = self.candidate(replace={'Small.root': PAIRING}, records={'Small/root.md': ROOT_RECORD})
        cid, engine = self.publish(first)
        before = self.canon_bytes()
        real = runtime.Runner.close

        def ended(runner, job, status):
            if job['role'] == 'review' and job['task'].get('candidate') == str(second):
                raise RuntimeError('simulated end of the runner')
            return real(runner, job, status)

        with patch.object(runtime.Runner, 'close', autospec=True, side_effect=ended), \
                self.assertRaisesRegex(RuntimeError, 'simulated end of the runner'):
            self.publish(second, engine=engine, expect=False)
        engine = runtime.Runner(self.instance, self.skill)
        self.assertIsNotNone(engine.state['publication'])
        parent = self.parent(engine, second)['id']
        queued, = self.reconciliations(engine, parent)
        assignment = (queued['id'], queued['producer'])
        # The child already owns the work. Damage to the old candidate after that save
        # must not launch another peer or review in the original pipeline.
        write(second / 'late.md', 'Written after the reconciliation was queued.')
        self.drain(engine)
        self.assert_whole(engine, second, 'the proof of Small.root was replaced by another publication', before, [cid])
        current, = self.reconciliations(engine, parent)
        self.assertEqual((current['id'], current['producer']), assignment)


class InterruptedPartialPublicationTests(ReconciliationCase):
    def test_a_runner_that_ends_after_the_reconciliation_of_a_published_part_was_queued_queues_it_once(self):
        waiting, engine = self.entry_conflict(step=True)

        def ended(runner, event):
            raise RuntimeError('simulated end of the runner')

        with patch.object(runtime.Runner, 'notify', autospec=True, side_effect=ended), \
                self.assertRaisesRegex(RuntimeError, 'simulated end of the runner'):
            self.publish(waiting, engine=engine, expect=False)
        saved = read_json(self.instance / 'runner/state.json')
        self.assertTrue(saved['publication']['installed'])
        queued, = [p for p in saved['pipelines'].values()
                   if (p.get('submission') or {}).get('role') == 'reconciliation']
        engine = runtime.Runner(self.instance, self.skill)
        self.drain(engine)
        pipeline, _, _ = self.one_reconciliation(engine, waiting)
        self.assertEqual((pipeline['id'], pipeline['producer']), (queued['id'], queued['producer']))
        self.assertEqual(pipeline['id'], read_json(self.instance / 'knowledge/changes' / self.parent(engine, waiting)['record']
                                                   / 'applied.json')['withheld']['pipeline'])


if __name__ == '__main__':
    unittest.main()
