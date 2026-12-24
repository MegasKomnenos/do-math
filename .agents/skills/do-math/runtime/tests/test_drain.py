"""What holds new research and peers back besides the slots in use: the slots that waiting peers and reviews keep from it,
the peer of a task that waits for the task's submission, and the drain that ends a run once its work is processed.

- A new attempt, exploration or formalizer starts only while more slots remain than peers and reviews wait, whatever
  they wait for (Runner.room_for_new_producer). Every other job, such as a task that goes on in a further session, can use
  the slots.
- The peer of a producing task's work waits, without a slot, until each submission of the task has come to its end
  with what descends from it (runner.awaited_submissions), and its assignment then names them (Runner.dispatch).
- `drain` lets the work under way and its processing go on, begins no new attempt, exploration or formalizer, and
  ends the run once nothing is left to process (main, Runner.held, Runner.populate, Runner.tick). `resume` lifts
  the drain and the stop.

The session hosts are stood in for, so a launch starts no process. The steps of the runner that move work between
stages are made on the state directly, as the runner leaves it at each stage.
"""
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from runner import Runner, awaited_submissions, main, status
from runtime_support import read_json
from support import ScenarioCase

PEER_MODEL = 'claude/opus'


class ScheduleCase(ScenarioCase):
    def runner(self, peer_blocked=False):
        """A runner whose peers and reviews have a model of their own, which `peer_blocked` holds back for an hour,
        while attempts and explorations launch on the other model of the test settings."""
        self.configure(roles={'peer': [{'model': PEER_MODEL, 'effort': 'xhigh'}],
                              'review': [{'model': PEER_MODEL, 'effort': 'xhigh'}]}, max_sessions=4)
        engine = Runner(self.instance, self.skill)
        engine.ensure_broker = lambda: None  # a pass of the runner (tick) starts no Lean broker here
        if peer_blocked:
            self.block(engine)
        return engine

    def block(self, engine):
        engine.state['blocks']['model:' + PEER_MODEL] = {'until': time.time() + 3600, 'reason': 'usage_limit',
                                                         'source': 'test'}
        engine.save()

    def hosts(self, engine):
        """Session hosts are stood in for: a launch is recorded and starts no process."""
        self.enterContext(self.mock_launch(engine))

    def producing_folder(self, engine, sid):
        folder = engine.session_dir(sid)
        (folder / 'output').mkdir(parents=True)
        (folder / 'output/report.md').write_text('# Work\n\nAn argument.\n', encoding='utf-8')
        return folder

    def waiting_peer(self, engine, role='attempt'):
        """A producing task whose session has ended, with its work waiting for a peer, as Runner.finish leaves it:
        the ID of its pipeline. Its peer job is `<pipeline>:peer`."""
        key = engine.producer(role)
        pid = engine.state['jobs'][key]['pipeline']
        sid = 's' + pid[1:]
        folder = self.producing_folder(engine, sid)
        engine.state['jobs'][key]['status'] = 'done'
        engine.state['pipelines'][pid].update(stage='peer', producer=sid)
        engine.enqueue('peer', {'source': str(folder), 'source_role': role, 'element': None, 'work': None,
                                'question': None}, pid, pid + ':peer')
        return pid

    def continuing(self, engine, role='attempt'):
        """A producing task whose session handed it over, waiting for the session that continues it: its job."""
        key = engine.producer(role)
        job = engine.state['jobs'][key]
        job['task']['continues'] = [str(self.producing_folder(engine, 's' + key[1:].split(':')[0]))]
        engine.save()
        return job

    def submission(self, engine, task, by='sproducer', role='attempt'):
        """A submission of the task of the pipeline `task`, collected by the runner (Runner.take_submission): the ID
        of its pipeline. Its peer job is `<pipeline>:peer`."""
        folder = self.root / ('material-' + by + str(len(engine.state['pipelines'])))
        folder.mkdir()
        (folder / 'report.md').write_text('# Part\n\nA lemma.\n', encoding='utf-8')
        submission = {'by': by, 'role': role, 'task': task, 'reason': None}
        name = by + str(len(engine.state['pipelines'])) + '.json'
        pid = 'p' + name.split('.')[0]
        engine.take_submission(name, engine.submission_source(name, folder, submission), submission, pid)
        return pid

    def roles(self, engine):
        return sorted(s['role'] for _, s in engine.active())


class ReservedSlotTests(ScheduleCase):
    """Four slots, and no spacing between the launches of new research, so it fills every slot it may use."""

    def runner(self, **options):
        engine = super().runner(**options)
        engine.settings['launch_interval'] = 0
        self.hosts(engine)
        return engine

    def research(self, engine):
        return [role for role in self.roles(engine) if role in ('attempt', 'explore')]

    def check_waiting_peers(self, peers):
        engine = self.runner(peer_blocked=True)
        for _ in range(peers):
            self.waiting_peer(engine)
        engine.schedule()
        self.assertEqual(len(self.research(engine)), 4 - peers)
        self.assertEqual(len(engine.active()), 4 - peers)
        # The block ends, and the peers take the slots they kept.
        engine.state['blocks'].clear()
        engine.schedule()
        self.assertEqual(self.roles(engine).count('peer'), peers)
        self.assertEqual(len(engine.active()), 4)

    def test_new_research_fills_every_slot_while_no_peer_waits(self):
        self.check_waiting_peers(0)

    def test_a_peer_that_waits_for_its_model_keeps_one_slot_from_new_research(self):
        self.check_waiting_peers(1)

    def test_two_waiting_peers_keep_two_slots(self):
        self.check_waiting_peers(2)

    def test_as_many_waiting_peers_as_slots_leave_none_to_new_research(self):
        engine = self.runner(peer_blocked=True)
        engine.settings['max_sessions'] = 1
        self.waiting_peer(engine)
        fresh = engine.state['jobs'][engine.producer('attempt')]
        engine.schedule()
        self.assertEqual((engine.active(), fresh['status']), ([], 'pending'))
        # A task that goes on in a further session can use the slot.
        job = self.continuing(engine)
        engine.schedule()
        self.assertEqual((job['status'], fresh['status']), ('running', 'pending'))

    def test_a_peer_that_waits_out_a_retry_delay_keeps_one_slot_and_not_two(self):
        engine = self.runner()
        pid = self.waiting_peer(engine)
        engine.state['jobs'][pid + ':peer']['not_before'] = time.time() + 3600
        engine.schedule()
        self.assertEqual(len(self.research(engine)), 3)

    def test_a_new_formalizer_waits_as_the_other_producers_do(self):
        self.direct()  # the root has an accepted written proof, which a formalizer is due to make formal
        engine = self.runner(peer_blocked=True)
        engine.settings['max_sessions'] = 1
        self.waiting_peer(engine)
        engine.schedule()
        self.assertEqual(engine.active(), [])
        engine.settings['max_sessions'] = 2
        engine.schedule()
        self.assertEqual(self.roles(engine), ['formalizer'])

    def test_waiting_reviews_and_peers_add_up_and_a_waiting_organizer_does_not_count(self):
        engine = self.runner(peer_blocked=True)
        engine.settings['roles']['organizer'] = [{'model': PEER_MODEL, 'effort': 'xhigh'}]
        engine.enqueue('review', {'kind': 'comprehensive', 'concerns': [], 'conflicts': []})
        engine.enqueue('organizer', {})
        self.waiting_peer(engine)
        engine.schedule()
        self.assertEqual(len(self.research(engine)), 2)
        self.assertEqual(len(engine.active()), 2)


class ParentTests(ScheduleCase):
    def test_a_peer_that_waits_for_a_submission_keeps_a_slot_that_only_new_research_may_not_use(self):
        engine = self.runner()
        engine.settings.update(max_sessions=2, launch_interval=0)
        self.hosts(engine)
        parent = self.waiting_peer(engine)
        child = self.submission(engine, parent)
        fresh = engine.state['jobs'][engine.producer('attempt')]
        engine.schedule()
        self.assertEqual(engine.state['jobs'][child + ':peer']['status'], 'running')
        self.assertEqual((engine.held(fresh), fresh['status'], self.roles(engine)), (None, 'pending', ['peer']))
        continuing = self.continuing(engine)
        engine.schedule()
        self.assertEqual((continuing['status'], fresh['status']), ('running', 'pending'))
        # With one more slot than the work under way and the waiting peer need, the new attempt starts.
        engine.settings['max_sessions'] = 4
        engine.schedule()
        self.assertEqual(fresh['status'], 'running')
        self.assertEqual(len(engine.active()), 3)

    def test_the_peer_of_a_task_waits_without_a_slot_for_the_end_of_its_submissions(self):
        engine = self.runner()
        engine.settings['max_sessions'] = 1
        self.hosts(engine)
        parent = self.waiting_peer(engine)
        child = self.submission(engine, parent)
        peer = engine.state['jobs'][parent + ':peer']
        self.assertEqual(awaited_submissions(engine.state, peer), [child])
        engine.dispatch_pending()
        # The one slot goes to the submission's peer; in the order of roles the parent's peer comes first, and a
        # wait in its slot would leave the work it waits for without one.
        self.assertEqual(engine.state['jobs'][child + ':peer']['status'], 'running')
        self.assertEqual((peer['status'], engine.held(peer)), ('pending', 'submission'))
        self.assertEqual(status(self.instance)['deferred_peers'],
                         [{'job': parent + ':peer', 'pipeline': parent, 'awaits': [child]}])
        # A runner that starts again holds it back in the same way: the wait is read from the state.
        self.assertEqual(Runner(self.instance, self.skill).held(peer), 'submission')
        # The submission's review left a repair, which is a submission of that pipeline (Runner.queue_repairs) and is
        # added before the pipeline is marked done; the parent waits for it as well.
        engine.state['jobs'][child + ':peer']['status'] = 'done'
        engine.state['sessions'][engine.state['jobs'][child + ':peer']['session']]['status'] = 'ended'
        repair = self.submission(engine, child, by='sreview', role='review')
        engine.state['pipelines'][child].update(stage='done', record='cpublished')
        self.assertEqual(awaited_submissions(engine.state, peer), [repair])
        engine.state['jobs'][repair + ':peer']['status'] = 'cancelled'
        engine.state['pipelines'][repair]['stage'] = 'done'
        engine.save()
        engine.dispatch_pending()
        self.assertEqual(peer['status'], 'running')
        task = read_json(engine.session_dir(peer['session']) / 'input.json')['task']
        self.assertEqual([(item['pipeline'], item['by'], item['role'], item['change']) for item in task['submitted']],
                         [(child, 'sproducer', 'attempt', 'cpublished'), (repair, 'sreview', 'review', None)])
        self.assertEqual(task['submitted'][0]['source'],
                         str(engine.session_dir(engine.state['pipelines'][child]['producer'])))

    def test_the_parent_peer_can_trace_a_repair_even_when_a_later_submission_appears_first(self):
        engine = self.runner()
        self.hosts(engine)
        parent = self.waiting_peer(engine)
        first = self.submission(engine, parent)
        repair = self.submission(engine, first, by='sreview', role='review')
        second = self.submission(engine, parent)
        for pid in (first, repair, second):
            engine.state['jobs'][pid + ':peer']['status'] = 'done'
            engine.state['pipelines'][pid].update(stage='done', record='c' + pid)
        engine.save()
        engine.dispatch_pending()
        peer = engine.state['jobs'][parent + ':peer']
        task = read_json(engine.session_dir(peer['session']) / 'input.json')['task']
        self.assertEqual([(item['pipeline'], read_json(Path(item['source']) / 'submission.json')['task'],
                           item['change']) for item in task['submitted']],
                         [(first, parent, 'c' + first), (second, parent, 'c' + second), (repair, first, 'c' + repair)])

    def test_the_peer_of_a_submission_and_a_peer_without_submissions_wait_for_nothing(self):
        engine = self.runner()
        lone = self.waiting_peer(engine)
        child = self.submission(engine, None, by='operator', role=None)
        for pid in (lone, child):
            self.assertEqual(awaited_submissions(engine.state, engine.state['jobs'][pid + ':peer']), [])
            self.assertIsNone(engine.held(engine.state['jobs'][pid + ':peer']))


class DrainTests(ScheduleCase):
    def command(self, *argv):
        with patch('builtins.print'):
            self.assertEqual(main([*argv, str(self.instance)]), 0)

    def test_drain_and_resume_are_commands_that_the_status_shows(self):
        self.command('stop')
        self.command('drain')
        shown = status(self.instance)
        # The drain lifts the stop: processing goes on.
        self.assertEqual((shown['draining'], shown['stopped']), (True, False))
        self.command('stop')
        self.assertEqual((status(self.instance)['draining'], status(self.instance)['stopped']), (True, True))
        self.command('resume')
        shown = status(self.instance)
        self.assertEqual((shown['draining'], shown['stopped']), (False, False))

    def test_drain_between_fresh_launches_holds_the_next_one(self):
        engine = self.runner()
        engine.settings['launch_interval'] = 0
        self.hosts(engine)
        dispatch = engine.dispatch

        def drain_after_launch(key):
            started = dispatch(key)
            self.command('drain')
            return started

        with patch.object(engine, 'dispatch', side_effect=drain_after_launch):
            engine.schedule()
        self.assertEqual(len(engine.active()), 1)
        self.assertEqual(len(engine.state['pipelines']), 1)

    def test_stop_between_pending_launches_holds_the_next_one(self):
        engine = self.runner()
        self.hosts(engine)
        first, second = self.waiting_peer(engine), self.waiting_peer(engine)
        dispatch = engine.dispatch

        def stop_after_launch(key):
            started = dispatch(key)
            self.command('stop')
            return started

        with patch.object(engine, 'dispatch', side_effect=stop_after_launch):
            engine.schedule()
        self.assertEqual(engine.state['jobs'][first + ':peer']['status'], 'running')
        self.assertEqual(engine.state['jobs'][second + ':peer']['status'], 'pending')
        self.assertEqual(self.roles(engine), ['peer'])

    def test_a_drain_begins_no_research_and_lets_work_under_way_go_on(self):
        engine = self.runner()
        self.hosts(engine)
        fresh = engine.state['jobs'][engine.producer('explore')]
        job = self.continuing(engine)
        pid = self.waiting_peer(engine)
        pipelines = set(engine.state['pipelines'])
        self.command('drain')
        engine.schedule()
        self.assertEqual((fresh['status'], engine.held(fresh)), ('pending', 'drain'))
        self.assertEqual(job['status'], 'running')
        self.assertEqual(engine.state['jobs'][pid + ':peer']['status'], 'running')
        self.assertEqual(set(engine.state['pipelines']), pipelines)
        self.assertEqual(sorted(self.roles(engine)), ['attempt', 'peer'])

    def test_a_drain_makes_no_formalizer(self):
        self.direct()  # the root has an accepted written proof, which a formalizer is due to make formal
        engine = self.runner()
        self.assertTrue(engine.model['formalizable'])
        self.command('drain')
        engine.populate()
        self.assertFalse(any(p['role'] == 'formalizer' for p in engine.state['pipelines'].values()))
        self.command('resume')
        engine.populate()
        self.assertTrue(any(p['role'] == 'formalizer' for p in engine.state['pipelines'].values()))

    def test_a_drain_ends_the_run_once_nothing_is_left_to_process_and_resume_takes_research_up_again(self):
        engine = self.runner()
        self.hosts(engine)
        fresh = engine.state['jobs'][engine.producer('attempt')]
        pid = self.waiting_peer(engine)
        self.block(engine)  # the peer cannot launch: the drain waits for it
        self.command('drain')
        self.assertFalse(engine.tick())
        self.assertFalse(engine.state['finished'])
        engine.state['jobs'][pid + ':peer']['status'] = 'done'
        engine.state['pipelines'][pid]['stage'] = 'done'
        # An intake that has not ended has parts still to give a peer.
        engine.state['intakes'] = [{'request': 'r.json', 'reason': 'Why.', 'at': 0, 'ended_at': None,
                                    'parts': [{'folder': str(self.root), 'pipeline': None, 'done_at': None}],
                                    'withdrawn': True}]
        engine.save()
        # The withdrawn intake ends in this pass (advance_intake), and the attempt the drain holds is no work
        # under way: the run is drained. The root is not settled by it.
        self.assertTrue(engine.tick())
        self.assertEqual((engine.state['finished'], engine.state['complete']), (True, False))
        self.assertEqual(fresh['status'], 'pending')
        self.assertTrue(status(self.instance)['finished'])
        self.command('resume')
        self.assertFalse(engine.tick())
        self.assertFalse(engine.state['finished'])
        self.assertEqual(fresh['status'], 'running')

    def test_stop_allows_obsolete_retries_to_close_after_formal_settlement(self):
        self.formal()
        engine = self.runner()
        self.command('stop')
        keys = [engine.producer(role) for role in ('attempt', 'explore')]
        for key in keys:
            engine.state['jobs'][key]['not_before'] = time.time() + 3600
        engine.save()
        with patch.object(engine, 'dispatch', side_effect=AssertionError('dispatch during stop')):
            self.assertTrue(engine.tick())
        state = read_json(engine.state_path)
        for key in keys:
            self.assertEqual(state['jobs'][key]['status'], 'cancelled')
            self.assertEqual(state['pipelines'][state['jobs'][key]['pipeline']]['stage'], 'done')

    def test_a_drain_under_a_stop_ends_once_nothing_is_left(self):
        engine = self.runner()
        self.command('drain')
        self.command('stop')
        self.assertTrue(engine.tick())
        self.assertTrue(engine.state['finished'])


if __name__ == '__main__':
    unittest.main()
