"""Subinstances: the organizer's launch, their slots and their queue, what their sessions see, and their end."""

import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from check import Invalid, organization_check
from coordination import question_lease, updates
from ending import authorize
from knowledge import question_lines, replay, settle_questions
from runner import Runner, main, status
from runtime_support import allowed_sessions, read_json, write_json
from settings import defaults, validate
from support import PASS, SUM_ZERO, ScenarioCase, comprehensive, describe, finding, theorem

ZERO, SUCC = 'Small.sumZero', 'Small.sumSucc'  # the two open statements beneath the root (ScenarioCase.split)
QUESTION = 'goal-Small-sumZero'


class SubinstanceCase(ScenarioCase):
    def launch(self, *goals):
        """The runner after an organizer launched a subinstance for each goal in the research of ScenarioCase.split."""
        def build():
            self.split()
            self.organize(subinstances=[{'goal': goal, 'reason': f'Every line of work stops at {goal}.'}
                                        for goal in goals])

        self.scenario(' '.join(['launched', *goals]), build)
        engine = Runner(self.instance, self.skill)
        engine.oversee()
        return engine

    def statuses(self, engine):
        return {goal: one['status'] for goal, one in engine.state['subinstances'].items()}

    def hosts(self, engine):
        """Session hosts are stood in for: a launch is recorded and starts no process."""
        started = patch('runner.subprocess.Popen')
        started.start().return_value.pid = engine.identity['pid']
        self.addCleanup(started.stop)

    def sessions(self, engine, pool):
        return sorted(s['role'] for _, s in engine.active() if s['pool'] == pool)


class LaunchTests(SubinstanceCase):
    def test_the_goal_is_an_open_statement_of_the_canon_other_than_the_root(self):
        self.split()
        model = replay(self.instance)
        output = self.root / 'organizer-output'
        output.mkdir()

        def checked(*items):
            organization_check({**PASS, 'subinstances': list(items)}, output, model)

        checked({'goal': ZERO, 'reason': 'Why.'})
        for item, said in (({'goal': 'Small.root', 'reason': 'Why.'}, 'narrower than the root'),
                           ({'goal': 'Small.sumTwo', 'reason': 'Why.'}, 'is settled'),
                           ({'goal': 'Small.oddSum', 'reason': 'Why.'}, 'a statement of the canon'),
                           ({'goal': 'Small.nowhere', 'reason': 'Why.'}, 'a statement of the canon'),
                           ({'goal': ZERO}, 'exactly "goal" and "reason"'),
                           ({'goal': ZERO, 'reason': ' '}, 'reason')):
            with self.subTest(item=item), self.assertRaisesRegex(Invalid, said):
                checked(item)
        model['subinstances'][ZERO] = {}
        with self.assertRaisesRegex(Invalid, 'already'):
            checked({'goal': ZERO, 'reason': 'Why.'})

    def test_a_launch_opens_a_question_about_the_goal_and_the_subinstance_runs(self):
        engine = self.launch(ZERO)
        question = engine.model['questions'][QUESTION]
        self.assertEqual((question['state'], question['origin']), ('open', 'organizer'))
        self.assertIn(f'`{ZERO}`', question['statement'])
        self.assertIn('stops at', question['grounds'])
        self.assertIn('Every line of work stops at', self.command_line('question', self.reader(), QUESTION)[1])
        # The pass that follows the publication takes the subinstance up and launches a session of it. The other
        # tests call the steps of a pass themselves.
        engine.state['subinstances'].clear()
        self.hosts(engine)
        engine.tick()
        self.assertEqual(self.statuses(engine), {ZERO: 'running'})
        self.assertEqual(self.sessions(engine, ZERO), ['attempt'])

    def test_the_queue_moves_when_one_ends_the_operator_stops_one_or_the_limit_is_raised(self):
        engine = self.launch(ZERO, SUCC)
        self.assertEqual(self.statuses(engine), {ZERO: 'running', SUCC: 'queued'})
        element = engine.model['elements'][ZERO]
        element['statement_settled'] = True
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'settled', SUCC: 'running'})
        # What settled the goal is withdrawn: it waits for its turn again.
        element['statement_settled'] = False
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'queued', SUCC: 'running'})
        with patch('builtins.print'):
            self.assertEqual(main(['subinstance', str(self.instance), '--goal', SUCC, '--stop', '--sessions', '3']), 0)
        engine.ingest_inputs()
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'running', SUCC: 'stopped'})
        self.assertEqual(engine.state['subinstances'][SUCC]['sessions'], 3)
        with patch('builtins.print'):
            self.assertEqual(main(['subinstance', str(self.instance), '--goal', SUCC, '--resume']), 0)
        engine.ingest_inputs()
        engine.oversee()
        self.assertEqual(self.statuses(engine)[SUCC], 'queued')
        engine.settings['subinstances'] = {'max': 2, 'sessions': 1}
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'running', SUCC: 'running'})
        # A limit that is lowered sends back the one that was launched last.
        engine.settings['subinstances'] = {'max': 1, 'sessions': 1}
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'running', SUCC: 'queued'})
        # The operator's stop outlasts a settlement that a review withdraws.
        engine.state['subinstances'][ZERO]['stopped'] = True
        for settled, status in ((True, 'settled'), (False, 'stopped')):
            element['statement_settled'] = settled
            engine.oversee()
            self.assertEqual(self.statuses(engine)[ZERO], status)
        element['refuted_by'] = ['Small.notZero']
        engine.oversee()
        self.assertEqual(self.statuses(engine)[ZERO], 'refuted')

    def test_the_command_names_what_it_can_act_on(self):
        self.launch(ZERO)
        for argv, said in ((['--goal', SUCC, '--stop'], 'no subinstance has the goal'),
                           (['--goal', ZERO], 'needs --stop, --resume or --sessions'),
                           (['--goal', ZERO, '--sessions', '0'], 'at least 1')):
            with self.subTest(argv=argv), patch('builtins.print') as shown:
                self.assertEqual(main(['subinstance', str(self.instance), *argv]), 1)
                self.assertIn(said, json.loads(shown.call_args.args[0])['error'])
        [shown] = status(self.instance)['subinstances']
        self.assertEqual((shown['goal'], shown['status'], shown['active']), (ZERO, 'running', []))


class SettingsTests(unittest.TestCase):
    def test_the_settings_are_whole_numbers(self):
        self.assertEqual(defaults()['subinstances'], {'max': 2, 'sessions': 2})
        self.assertEqual(validate({'subinstances': {'max': 0}})['subinstances'], {'max': 0, 'sessions': 2})
        for bad in ({'max': -1}, {'sessions': 0}, {'sessions': True}, {'most': 1}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'subinstances'):
                validate({'subinstances': bad})


class SlotTests(SubinstanceCase):
    def test_a_subinstance_and_the_research_have_slots_of_their_own(self):
        engine = self.launch(ZERO)
        engine.settings['max_sessions'] = 1
        self.hosts(engine)
        engine.schedule()
        self.assertEqual((engine.room(), engine.room(ZERO)), (0, 0))
        self.assertEqual(len(self.sessions(engine, None)), 1)
        self.assertEqual(self.sessions(engine, ZERO), ['attempt'])
        engine.schedule()  # neither takes the other's
        self.assertEqual(len(engine.active()), 2)
        # The Lean broker reserves memory for as many sessions as the runner runs with every slot taken.
        self.assertEqual(allowed_sessions(engine.settings, engine.state), 2)
        engine.state['subinstances'][ZERO]['sessions'] = 2
        engine.schedule()
        self.assertEqual(self.sessions(engine, ZERO), ['attempt', 'explore'])
        self.assertEqual(allowed_sessions(engine.settings, engine.state), len(engine.active()))
        # The launches of the subinstance are none of the research's, whose counter asks for its explorations.
        self.assertEqual(engine.state['attempt_launches'], self.sessions(engine, None).count('attempt'))

    def test_a_job_that_waits_out_a_delay_keeps_a_slot_of_the_side_on_which_it_will_run(self):
        engine = self.launch(ZERO)
        engine.settings['max_sessions'] = 1
        job = engine.state['jobs'][engine.producer('attempt', subinstance=ZERO)]
        job['not_before'] = time.time() + 600
        self.assertEqual((engine.room(), engine.room(ZERO)), (1, 0))
        # What a stopped subinstance left is carried on in the slots of the research.
        engine.state['subinstances'][ZERO]['status'] = 'stopped'
        self.assertEqual((engine.room(), engine.room(ZERO)), (0, 1))

    def test_the_explorer_of_a_subinstance_holds_the_question_about_its_goal(self):
        engine = self.launch(ZERO)
        self.hosts(engine)
        engine.state['subinstances'][ZERO]['explore_requested'] = True
        engine.schedule_subinstance(ZERO)
        [(sid, session)] = engine.active()
        self.assertEqual(session['role'], 'explore')
        held = read_json(engine.session_dir(sid) / 'declaration.json')['question']['id']
        self.assertEqual(held, QUESTION)
        self.assertFalse(engine.state['subinstances'][ZERO]['explore_requested'])
        self.assertIn('q0', engine.question_view()['free'])
        # Where a session holds the question by the time of the launch, no explorer is launched without it.
        later = engine.producer('explore', subinstance=ZERO)
        folders = sorted((self.instance / 'sessions').iterdir())
        self.assertFalse(engine.dispatch(later))
        self.assertEqual(engine.state['jobs'][later]['status'], 'pending')
        self.assertEqual(sorted((self.instance / 'sessions').iterdir()), folders)

    def test_an_attempt_that_found_no_work_is_followed_by_another_once_something_is_published(self):
        engine = self.launch(ZERO)
        self.hosts(engine)
        engine.schedule_subinstance(ZERO)
        [(sid, session)] = engine.active()
        job = engine.state['jobs'][session['job']]
        # The operator stops the subinstance before the attempt ends, and resumes it afterwards.
        engine.state['subinstances'][ZERO]['status'] = 'stopped'
        engine.finish_no_research(sid, session, job, {'disposition': 'no_research'})
        engine.state['subinstances'][ZERO]['status'] = 'running'
        self.assertFalse(engine.attempt_due(ZERO))
        # Something that was published while it worked counts as well.
        engine.state['subinstances'][ZERO]['idle_since'] -= 1
        self.assertTrue(engine.attempt_due(ZERO))
        engine.state['subinstances'][ZERO]['idle_since'] += 1
        self.assertIsNone(engine.state['attempt_dispatch_gate'])  # it holds back no attempt of the research
        engine.model['sequence'] += 1
        self.assertTrue(engine.attempt_due(ZERO))

    def test_what_a_stopped_subinstance_left_with_a_peer_is_finished_by_the_research(self):
        engine = self.launch(ZERO)
        self.hosts(engine)
        producing = engine.state['jobs'][engine.producer('attempt', subinstance=ZERO)]
        peer = engine.state['jobs'][engine.enqueue('peer', {}, producing['pipeline'], producing['pipeline'] + ':peer')]
        self.assertEqual((engine.pool(producing), engine.pool(peer)), (ZERO, ZERO))
        engine.state['subinstances'][ZERO]['status'] = 'stopped'
        self.assertIsNone(engine.pool(peer))
        # A task that goes on in a further session is carried on in the slots of the research; one that has not
        # begun is cancelled.
        going = engine.state['jobs'][engine.producer('attempt', subinstance=ZERO)]
        before = engine.session_dir('sbefore')
        (before / 'output').mkdir(parents=True)
        going['task']['continues'] = [str(before)]
        engine.settings['max_sessions'] = 8
        engine.dispatch_pending()
        self.assertEqual((producing['status'], going['status'], peer['status']), ('cancelled', 'running', 'running'))
        self.assertEqual(engine.state['pipelines'][producing['pipeline']]['stage'], 'done')
        for job in (going, peer):
            self.assertIsNone(engine.state['sessions'][job['session']]['pool'])
        self.assertEqual(engine.state['attempt_launches'], 0)

    def test_a_part_that_a_task_of_a_subinstance_submits_stays_with_it(self):
        engine = self.launch(ZERO)
        pipeline = engine.state['jobs'][engine.producer('attempt', subinstance=ZERO)]['pipeline']
        folder = self.root / 'part'
        folder.mkdir()
        submission = {'by': 'sproducer', 'role': 'attempt', 'task': pipeline, 'reason': None}
        engine.take_submission('request', engine.submission_source('request', folder, submission), submission)
        [taken] = [p for p in engine.state['pipelines'].values() if p['role'] == 'submission']
        self.assertEqual(taken['subinstance'], ZERO)

    def test_a_subinstance_description_does_not_reopen_attempts_in_the_main_research(self):
        engine = self.launch(ZERO)
        self.hosts(engine)
        for pool, says in ((ZERO, False), (None, True)):
            with self.subTest(pool=pool):
                key = engine.producer('attempt', subinstance=pool)
                self.assertTrue(engine.dispatch(key))
                job = engine.state['jobs'][key]
                baseline = engine.current_availability()
                self.assertNotIn(job['pipeline'], baseline['work'])
                session = engine.session_dir(job['session'])
                self.assertTrue(describe(session, ZERO, objective='Prove the empty sum is zero.')['described'])
                current = engine.current_availability()
                self.assertEqual(current['work'][job['pipeline']]['by'], job['session'])
                self.assertEqual(engine.attempt_registered_since(baseline, current), says)
                self.assertFalse(engine.attempt_registered_since(current, current))

    def test_a_launch_that_fails_does_not_pile_up_others_and_is_made_again(self):
        engine = self.launch(ZERO)
        with patch.object(engine, 'dispatch', return_value=False):
            for _ in range(3):
                engine.schedule_subinstance(ZERO)
        self.assertEqual(len([j for j in engine.state['jobs'].values() if j['status'] == 'pending']), 1)
        self.hosts(engine)
        engine.dispatch_pending()
        self.assertEqual(self.sessions(engine, ZERO), ['attempt'])

    def test_a_waiting_job_that_cannot_launch_does_not_hold_back_the_other_role(self):
        # The job waits as after a launch that failed. No attempt is due, or the question about the goal is not free.
        engine = self.launch(ZERO)
        self.hosts(engine)
        for waits, launched, condition in (('attempt', 'explore', 'attempt_due'),
                                           ('explore', 'attempt', 'goal_question_free')):
            with self.subTest(waits=waits):
                for key in ('sessions', 'jobs', 'pipelines'):
                    engine.state[key].clear()
                engine.producer(waits, subinstance=ZERO)
                with patch.object(engine, condition, return_value=False):
                    engine.dispatch_pending()
                    engine.schedule_subinstance(ZERO)
                self.assertEqual(self.sessions(engine, ZERO), [launched])


class GoalTests(SubinstanceCase):
    def test_a_goal_that_comes_to_be_another_proof_or_is_retired_is_followed(self):
        engine = self.launch(ZERO)
        elements = engine.model['elements']
        elements[ZERO]['statement_of'] = SUCC  # its record now says that it proves another statement
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'running'})
        self.assertEqual(engine.seen_from(ZERO)['root'], SUCC)
        elements[SUCC]['statement_settled'] = True
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'settled'})
        del elements[ZERO]
        engine.model['retired'][SUCC] = [ZERO]
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'settled'})
        # So do the commands of a session that was launched under the earlier name.
        session = self.reader()
        write_json(session / 'input.json', {**read_json(session / 'input.json'), 'task': {'goal': ZERO}})
        with patch('canon_tool.replay', return_value=engine.model):
            self.assertIn(f'Root: {SUCC} ', self.command_line('frontier', session)[1])


class QuestionTests(SubinstanceCase):
    def test_the_question_about_a_goal_is_resolved_while_the_goal_is_settled(self):
        engine = self.launch(ZERO)
        self.assertIn(QUESTION, engine.question_view()['free'])
        self.replace_proof(ZERO, theorem('sumZero', SUM_ZERO), 'A sum without terms is zero.',
                           description='The empty sum is zero.', engine=engine)
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'settled'})
        question = engine.model['questions'][QUESTION]
        self.assertEqual((question['state'], question['resolutions']), ('resolved', []))
        self.assertNotIn(QUESTION, engine.question_view()['free'])  # no explorer is launched for it
        self.assertIn(f'\n- {QUESTION} — resolved by the settlement of `{ZERO}`\n',
                      (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8'))
        # A session that reads the question, and an explorer that asks for it, are told that the goal resolved it.
        self.assertIn(f'\n- Resolved by the settlement of `{ZERO}`\n',
                      self.command_line('question', self.reader(), QUESTION)[1])
        asking = self.session(engine, 'sasking', 'explore')
        self.assertIn(f'the settlement of `{ZERO}`', question_lease(asking, QUESTION)['reason'])
        # A review withdraws the proof: the question is open again, and the subinstance goes on.
        self.event('v1', 'review', comprehensive([finding('The empty sum is miscounted.', invalidates=[ZERO])]))
        engine.read_research()
        engine.oversee()
        self.assertEqual(self.statuses(engine), {ZERO: 'running'})
        self.assertIn(QUESTION, engine.question_view()['free'])

    def test_a_question_about_two_goals_is_resolved_once_both_have_ended(self):
        engine = self.launch(ZERO, SUCC)
        self.organize(merge_questions=[{'from': 'goal-Small-sumSucc', 'into': QUESTION, 'reason': 'One obstacle.'}],
                      engine=engine)
        model = engine.model
        for goal, key, value, state in ((ZERO, 'statement_settled', True, 'open'),
                                        (SUCC, 'refuted_by', ['Small.notSucc'], 'resolved')):
            model['elements'][goal][key] = value
            settle_questions(model)
            self.assertEqual(model['questions'][QUESTION]['state'], state)
        self.assertIn(f'resolved by the settlement of `{ZERO}`, the refutation of `{SUCC}`',
                      '\n'.join(question_lines(model)))


class ViewTests(SubinstanceCase):
    def test_the_sessions_of_a_subinstance_see_the_research_from_its_goal(self):
        engine = self.launch(ZERO)
        self.hosts(engine)
        engine.schedule_subinstance(ZERO)
        [(sid, _)] = engine.active()
        folder = engine.session_dir(sid)
        self.assertEqual(read_json(folder / 'input.json')['task']['goal'], ZERO)
        pack = (folder / 'pack.md').read_text(encoding='utf-8')
        self.assertIn('# The goal of your subinstance\n\nYou work in a **subinstance**', pack)
        self.assertIn(f'devoted to `{ZERO}`', pack)
        self.assertIn('Treat this goal as your local root', pack)
        self.assertIn('Question `q0` still concerns the whole problem.', pack)
        self.assertIn(f'The runner links this subinstance to question `{QUESTION}`', pack)
        reason = f'Every line of work stops at {ZERO}.'
        self.assertEqual(engine.model['subinstances'][ZERO]['reason'], reason)
        self.assertEqual(engine.model['questions'][QUESTION]['grounds'], reason)
        self.assertIn('Why the organizer chose this goal\n\n' + reason, pack)
        self.assertIn('In Lean: Small.sumZero', pack)
        self.assertIn('Root: `Small.sumZero`', pack)
        self.assertNotIn('Root: `Small.root`', pack)
        self.assertIn(f'Understanding so far of question {QUESTION}', pack)
        code, shown = self.command_line('frontier', folder)
        self.assertEqual(code, 0, shown)
        self.assertIn('Root: Small.sumZero · state: open', shown)
        self.assertEqual(self.command_line('list', folder, '--remaining')[1].splitlines()[0].split(' ·')[0], ZERO)
        snapshot = updates(folder)['availability_snapshot']
        self.assertEqual(read_json(folder / 'availability' / (snapshot + '.json'))['remaining'], [ZERO])
        # A session of the research sees it from the root, before and after.
        self.assertIn('Root: Small.root', self.command_line('frontier', self.reader())[1])
        self.assertIn('Root: `Small.root`', (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8'))
        self.assertEqual(engine.model['root'], 'Small.root')

    def check_goal_and_question(self, reason, question):
        # Start from the published events. The runner retains the derived ID but assigns its current representative.
        engine = Runner(self.instance, self.skill)
        engine.oversee()
        qid = question['id']
        self.assertEqual(engine.model['subinstances'][ZERO]['reason'], reason)
        self.assertEqual(engine.state['subinstances'][ZERO]['question'], QUESTION)
        self.assertEqual(self.statuses(engine), {ZERO: 'running'})
        self.assertEqual(engine.goal_question(ZERO), qid)
        self.assertIn(qid, engine.question_view()['free'])
        current = engine.model['questions'][qid]
        self.assertEqual({key: current[key] for key in question}, question)
        self.assertEqual((current['origin'], current['state']), ('operator', 'open'))
        self.hosts(engine)
        engine.state['subinstances'][ZERO]['sessions'] = 2
        for role in ('attempt', 'explore'):
            key = engine.producer(role, subinstance=ZERO)
            self.assertTrue(engine.dispatch(key))
            sid = engine.state['jobs'][key]['session']
            folder = engine.session_dir(sid)
            task = read_json(folder / 'input.json')['task']
            pack = (folder / 'pack.md').read_text(encoding='utf-8')
            opening = pack.split('# Root statement', 1)[0]
            self.assertEqual(task['goal'], ZERO)
            self.assertIn('Why the organizer chose this goal\n\n' + reason, opening)
            self.assertIn(f'Grounds for question `{qid}`\n\n' + question['grounds'], opening)
            self.assertIn(f'Use `question {qid}`', opening)
            self.assertIn('keep `task.goal` as your local root', opening)
            self.assertNotIn(f'Question `{qid}` concerns your goal.', opening)
            self.assertIn(f'# Understanding so far of question {qid}\n', pack)
            self.assertIn(f"## {qid}\n\n{question['statement']}", pack)
            self.assertIn('linked question as resolved on that basis, even if it asks about something else', pack)
            if role == 'attempt':
                self.assertNotIn('question', task)
                self.assertIn(qid, engine.question_view()['free'])
            else:
                self.assertEqual(task['question'], qid)
                self.assertEqual(read_json(folder / 'declaration.json')['question']['id'], qid)
                self.assertIn('flag any mismatch for your peer', opening)
                self.assertIn('flag the mismatch for your peer in `output/report.md`', pack)
                self.assertEqual(engine.question_view()['occupied'][qid], [sid])
        self.assertEqual(self.sessions(engine, ZERO), ['attempt', 'explore'])
        # A peer following the explorer gets the same local goal and the current question's account.
        (folder / 'output/report.md').write_text('I investigated the empty sum.\n', encoding='utf-8')
        authorize(folder, {'maximum': 3, 'resumptions': 0, 'request': None}, 'worker', 'task_completed',
                  'The observations are in the report.')
        session = engine.state['sessions'][sid]
        session['exit_code'] = 0
        engine.finish(sid, session)
        peer_key = engine.state['jobs'][key]['pipeline'] + ':peer'
        self.assertTrue(engine.dispatch(peer_key))
        peer = engine.session_dir(engine.state['jobs'][peer_key]['session'])
        task = read_json(peer / 'input.json')['task']
        self.assertEqual((task['source_role'], task['goal'], task['question']), ('explore', ZERO, qid))
        self.assertEqual(engine.question_view()['occupied'][qid], [sid])
        pack = (peer / 'pack.md').read_text(encoding='utf-8')
        self.assertIn('Why the organizer chose this goal\n\n' + reason, pack)
        self.assertIn(f'Grounds for question `{qid}`\n\n' + question['grounds'], pack)
        self.assertIn('write the full account under the current question ID', pack)
        self.assertIn('work on the goal in the change description', pack)

    def test_an_operator_question_at_the_goal_id_keeps_its_own_grounds(self):
        self.split()
        question = {'id': QUESTION, 'statement': 'Is the upper bound sharp?', 'grounds': 'Check the equality cases.'}
        self.questions('qops', [question])
        reason = 'The induction needs the value of the empty sum.'
        self.organize(subinstances=[{'goal': ZERO, 'reason': reason}])
        self.check_goal_and_question(reason, question)
        # Even here, settlement follows the ID. It does not establish that the wording matches the goal.
        model = replay(self.instance)
        model['elements'][ZERO]['statement_settled'] = True
        settle_questions(model)
        self.assertEqual(model['questions'][QUESTION]['state'], 'resolved')
        self.assertEqual(model['questions'][QUESTION]['statement'], question['statement'])

    def test_a_merge_changes_the_question_in_the_pack_but_keeps_the_choice_of_goal(self):
        self.launch(ZERO)
        question = {'id': 'op-base', 'statement': 'How does the recurrence start?',
                    'grounds': 'The recurrence omits its initial condition.'}
        self.questions('qops', [question])
        self.organize(merge_questions=[{'from': QUESTION, 'into': question['id'], 'reason': 'The same base case.'}])
        self.check_goal_and_question(f'Every line of work stops at {ZERO}.', question)

    def test_an_id_already_merged_before_launch_still_leads_to_the_surviving_question(self):
        self.split()
        question = {'id': 'op-base', 'statement': 'How does the recurrence start?',
                    'grounds': 'The recurrence omits its initial condition.'}
        self.questions('qops', [question, {'id': QUESTION, 'statement': 'What is the base case?',
                                          'grounds': 'Induction needs a starting point.'}])
        self.organize(merge_questions=[{'from': QUESTION, 'into': question['id'], 'reason': 'Same question.'}])
        reason = 'The empty sum is needed in two proofs.'
        self.organize(subinstances=[{'goal': ZERO, 'reason': reason}])
        self.check_goal_and_question(reason, question)

    def test_a_review_judges_for_the_research_as_a_whole(self):
        engine = self.launch(ZERO)
        producing = engine.state['jobs'][engine.producer('attempt', subinstance=ZERO)]
        for role, told in (('peer', True), ('review', False)):
            with self.subTest(role=role):
                job = {'role': role, 'pipeline': producing['pipeline'],
                       'task': {'kind': 'candidate', 'candidate': str(self.root)} if role == 'review' else {}}
                sid = 's' + role
                engine.session_dir(sid).mkdir()
                engine.make_pack(sid, job)
                pack = (engine.session_dir(sid) / 'pack.md').read_text(encoding='utf-8')
                self.assertEqual('# The goal of your subinstance' in pack, told)


if __name__ == '__main__':
    unittest.main()
