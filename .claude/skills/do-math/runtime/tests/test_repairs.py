"""The limit on repairs: what a review wants repaired goes to one peer once in each line of work, and to a further
peer only where the review of a repair explains the outstanding defect that warrants one.

The runner counts which repair a candidate is (coordination.repair_round) and tells its review (the task's
`repair_round` and the pack, context.assemble). The check of the review's output holds the folder output/repairs/ of
the review of a repair to an explanation in `repair_exception` (check.repairs_check), and the runner gives the folder
to a peer by the same rule (Runner.repair_submission, Runner.queue_repairs). The canon is built through the real
candidate, review and publication path of tests/support.py.
"""
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from check import check_session, tree_hashes
from context import assemble
from coordination import repair_round
from runner import Runner
from support import comprehensive
from test_submission import ENTRY, SubmissionCase

ORIGINAL = 'p' + '1' * 32  # the pipeline of an attempt, whose review wanted a repair
REPAIR = 'p' + '2' * 32  # the pipeline of that repair
FIRST = {'by': 'sfirst', 'role': 'review', 'task': ORIGINAL, 'reason': None}  # its submission
DEFECT = 'The repaired entry asserts that the sum of no terms is one, which is false, and the proof of the root uses it.'
LISTED = '# To repair\n\nThe entry still leaves out the case of no terms.\n'


class RoundTests(unittest.TestCase):
    def test_the_rounds_are_the_repairs_that_reviews_asked_for_along_the_line_of_work(self):
        def pipeline(submission=None):
            return {'role': 'submission' if submission else 'attempt', 'submission': submission}

        pipelines = {
            'attempt': pipeline(),
            'submitted': pipeline({'by': 'sproducer', 'role': 'attempt', 'task': 'attempt', 'reason': None}),
            'operator': pipeline({'by': 'operator', 'role': None, 'task': None, 'reason': 'Material of the user.'}),
            'repair': pipeline({'by': 'sfirst', 'role': 'review', 'task': 'attempt', 'reason': None}),
            'further': pipeline({'by': 'ssecond', 'role': 'review', 'task': 'repair', 'reason': None,
                                 'repair_exception': DEFECT}),
            'comprehensive': pipeline({'by': 'scheck', 'role': 'review', 'task': None, 'reason': None}),
            'operator-repair': pipeline({'by': 'sthird', 'role': 'review', 'task': 'operator', 'reason': None}),
            # A reconciliation alone repairs nothing. One that follows up a repair is still that repair, and so is
            # one that a peer makes together with the repair a review wanted.
            'reconciled': pipeline({'by': 'runner', 'role': 'reconciliation', 'task': 'attempt', 'reason': None}),
            'reconciled-repair': pipeline({'by': 'runner', 'role': 'reconciliation', 'task': 'repair', 'reason': None,
                                           'repair': True}),
            'joined': pipeline({'by': 'sfirst', 'role': 'review', 'task': 'reconciled', 'reason': None}),
            'after-reconciled-repair': pipeline({'by': 'sfourth', 'role': 'review', 'task': 'reconciled-repair',
                                                 'reason': None}),
        }
        rounds = {pid: repair_round(pipelines, pid) for pid in pipelines}
        self.assertEqual(rounds, {'attempt': 0, 'submitted': 0, 'operator': 0, 'repair': 1, 'further': 2,
                                  'comprehensive': 1, 'operator-repair': 1, 'reconciled': 0, 'reconciled-repair': 1,
                                  'joined': 1, 'after-reconciled-repair': 2})
        # A comprehensive review has no pipeline, and a pipeline the state does not hold is no repair.
        self.assertEqual((repair_round(pipelines, None), repair_round(pipelines, 'gone')), (0, 0))


class LimitTests(SubmissionCase):
    def review(self, repaired=False, publish=True, repairs=LISTED, exception=None):
        """The review of a candidate, about to be collected: (the runner, the key of its job, its folder). The
        candidate is the attempt's, or with `repaired` the one a peer made from what the attempt's review wanted
        repaired. `repairs` is the report of what the review wants repaired, and `exception` its
        `repair_exception`, each left out where it is None."""
        engine = Runner(self.instance, self.skill)
        # A review made before in the same test is left behind whole.
        for sid in ('sproducer', 'speer', 'sreview'):
            shutil.rmtree(engine.session_dir(sid), ignore_errors=True)
        for kept in ('pipelines', 'jobs', 'sessions', 'seen_requests'):
            engine.state[kept].clear()
        candidate = self.candidate(approaches={'Small/root/induction.md': ENTRY})
        for sid in ('sproducer', 'speer'):
            (engine.session_dir(sid) / 'output').mkdir(parents=True)
        common = {'peer': 'speer', 'review': 'sreview', 'record': None, 'element': None, 'previous_peers': []}
        engine.state['pipelines'][ORIGINAL] = {**common, 'id': ORIGINAL, 'role': 'attempt', 'producer': 'sproducer',
                                               'stage': 'done' if repaired else 'review'}
        pid = REPAIR if repaired else ORIGINAL
        if repaired:
            engine.state['pipelines'][REPAIR] = {**common, 'id': REPAIR, 'role': 'submission', 'stage': 'review',
                                                 'producer': 'sproducer', 'submission': FIRST}
        task = {'kind': 'candidate', 'candidate': str(candidate), 'candidate_hashes': tree_hashes(candidate),
                'source': str(engine.session_dir('sproducer')), 'peer': str(engine.session_dir('speer')),
                'repair_round': repair_round(engine.state['pipelines'], pid)}
        key = engine.enqueue('review', task, pid, pid + ':review:speer')
        assessment = {**self.verdicts(candidate), 'publish': publish}
        if exception is not None:
            assessment['repair_exception'] = exception
        review = self.ended_review(engine, key, assessment)
        if repairs is not None:
            self.work(review / 'output/repairs', repairs)
        return engine, key, review

    def further(self, engine):
        """The pipelines of the repairs made after the first."""
        return [pid for pid in self.submissions(engine) if pid != REPAIR]

    def test_the_review_of_a_repair_sends_no_further_peer_without_an_explanation(self):
        engine, key, review = self.review(repaired=True)
        fault, = check_session(review)
        self.assertIn('The candidate you review is itself a repair', fault)
        self.assertIn('"repair_exception"', fault)
        # The runner gives the folder by the same rule, should it meet one that the check did not hold back.
        self.assertIsNone(engine.repair_submission('sreview', engine.state['jobs'][key]))
        # Collected, the review is made again as after any output that the check refuses, in the same pipeline: no
        # peer is sent, and the new session of the review is told what the check found.
        engine.finish('sreview', engine.state['sessions']['sreview'])
        job = engine.state['jobs'][key]
        self.assertEqual((job['status'], engine.state['pipelines'][REPAIR]['stage']), ('pending', 'review'))
        self.assertIn('repair_exception', job['task']['previous_error'])
        self.assertEqual(self.further(Runner(self.instance, self.skill)), [])
        # A review that keeps what remains in its feedback and leaves no folder passes.
        engine, key, review = self.review(repaired=True, repairs=None)
        self.assertEqual(check_session(review), [])

    def test_a_further_peer_repairs_the_outstanding_defect_that_the_review_of_a_repair_explains(self):
        engine, key, review = self.review(repaired=True, exception=DEFECT)
        self.assertEqual(check_session(review), [])
        # The runner ends after it has sent the peer and before it closes the publication. The one that follows comes
        # to the same review again, closes the publication and sends no second peer.
        with patch.object(Runner, 'notify', side_effect=RuntimeError('simulated end of the runner')), \
                self.assertRaisesRegex(RuntimeError, 'simulated'):
            engine.finish('sreview', engine.state['sessions']['sreview'])
            self.drain(engine)
        engine = Runner(self.instance, self.skill)
        queued, = self.further(engine)
        producer = engine.state['pipelines'][queued]['producer']
        self.drain(engine)
        self.assertIsNotNone(engine.state['pipelines'][REPAIR]['record'])
        further, = self.further(engine)
        self.assertEqual((further, engine.state['pipelines'][further]['producer']), (queued, producer))
        submission = {'by': 'sreview', 'role': 'review', 'task': REPAIR, 'reason': None, 'repair_exception': DEFECT}
        self.assertEqual(engine.state['pipelines'][further]['submission'], submission)
        self.assertEqual(engine.state['jobs'][further + ':peer']['task']['submission'], submission)
        self.assertEqual(repair_round(engine.state['pipelines'], further), 2)

    def test_the_review_of_a_repair_that_excludes_it_has_a_further_peer_only_with_an_explanation(self):
        engine, key, review = self.review(repaired=True, publish=False, exception=DEFECT)
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.assertEqual(engine.state['pipelines'][REPAIR]['stage'], 'done')
        engine = Runner(self.instance, self.skill)
        further, = self.further(engine)
        self.assertEqual(engine.state['pipelines'][further]['submission']['repair_exception'], DEFECT)
        peer = self.dispatched_peer(engine, further)
        self.finish_submission_peer(engine, peer)
        review_job = engine.state['jobs'][further + ':review:' + peer.name]
        self.assertEqual(review_job['task']['repair_round'], 2)
        with patch('runner.subprocess.Popen') as host:
            host.return_value.pid = engine.identity['pid']
            engine.dispatch_pending()
        self.assertEqual(review_job['status'], 'running')
        pack = (engine.session_dir(review_job['session']) / 'pack.md').read_text(encoding='utf-8')
        lead = pack.split('<!-- begin ', 1)[0]
        self.assertIn('a repair (round 2)', lead)
        self.assertIn('`repair_exception`', lead)

    def test_an_explanation_stands_only_with_the_folder_of_a_review_of_a_repair(self):
        # The review of work that is no repair gives its folder to a peer without one.
        _, _, review = self.review(exception=DEFECT)
        fault, = check_session(review)
        self.assertIn('repair_exception is written only by the review of a repair', fault)
        # The review of a repair that explains a defect and lists nothing for a peer.
        _, _, review = self.review(repaired=True, repairs=None, exception=DEFECT)
        fault, = check_session(review)
        self.assertIn('output/repairs/ is missing', fault)
        # An explanation without text.
        _, _, review = self.review(repaired=True, exception='  ')
        fault, = check_session(review)
        self.assertIn('assessment.repair_exception: nonempty text required', fault)

    def test_a_comprehensive_review_sends_its_repairs_without_an_explanation_and_takes_none(self):
        engine = Runner(self.instance, self.skill)
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': [], 'requested_elements': ['Small.root'],
                'purpose': 'A check of the root.'}
        key = engine.enqueue('review', task)
        review = self.ended_review(engine, key, {**comprehensive(), 'repair_exception': DEFECT})
        self.work(review / 'output/repairs', LISTED)
        fault, = check_session(review)
        self.assertIn('repair_exception is written only by the review of a repair', fault)

    def test_a_new_peer_of_a_repair_after_a_failure_makes_the_same_repair(self):
        # The candidate of the repair could not be published on the canon as it now is, and a new peer makes it
        # again (Runner.replace_peer): a recovery, which is no further repair.
        engine, key, _ = self.review(repaired=True, repairs=None)
        job = engine.state['jobs'][key]
        engine.replace_peer(job, engine.state['sessions']['sreview'], 'a build failed')
        peer = engine.state['jobs'][REPAIR + ':peer-recovery:sreview']
        self.assertEqual((peer['status'], peer['task']['submission']), ('pending', FIRST))
        self.assertEqual((self.further(engine), repair_round(engine.state['pipelines'], REPAIR)), ([], 1))

    def test_the_pack_of_the_review_of_a_repair_says_which_repair_it_is(self):
        engine = Runner(self.instance, self.skill)

        def lead(sid, rounds):
            folder = self.instance / 'sessions' / sid
            for part in ('output', 'work', 'inbox'):
                (folder / part).mkdir(parents=True)
            assemble(self.skill, self.instance, folder, 'review', {'kind': 'candidate', 'repair_round': rounds},
                     ORIGINAL, engine.model['sequence'], engine.settings)
            text = (folder / 'pack.md').read_text(encoding='utf-8')
            return text[:text.index('<!-- begin ')]

        self.assertNotIn('The candidate you’re reviewing is a repair', lead('soriginal', 0))
        first = lead('sfirst', 1)
        self.assertIn('The candidate you’re reviewing is a repair', first)
        self.assertIn('`repair_exception`', first)
        self.assertIn('a repair (round 1)', first)
        self.assertIn('only for a serious outstanding defect', first)
        self.assertIn('a repair (round 2)', lead('ssecond', 2))


if __name__ == '__main__':
    unittest.main()
