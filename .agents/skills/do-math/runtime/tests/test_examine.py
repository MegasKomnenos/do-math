"""The examinations that a peer, an organizer and a review launch in a fresh conversation of a CLI (examine.py),
with the stand-in tests/examiner_cli.py in place of both CLIs."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from canon_tool import build_candidate
from check import check_session
from context import assemble
import ending
from examine import MANDATE_FAULT, main as examine_main, mandate_fault
from runtime_support import appended_objects, read_json, write_json
from settings import validate
from support import PASS, InstanceCase, examiner_clis

HERE = Path(__file__).resolve().parent
SOL = {'model': 'codex/gpt-6.2-sol', 'effort': 'xhigh'}
OWN = {'model': 'claude/claude-opus-5-5', 'effort': 'xhigh'}


class ExaminationCase(InstanceCase):
    def setUp(self):
        super().setUp()
        self.scenario = self.root / 'examiner'
        self.scenario.mkdir()
        self.clis = examiner_clis(self.root, self.scenario)

    def script(self, *rules):
        write_json(self.scenario / 'script.json', list(rules))

    def calls(self):
        return [read_json(path) for path in sorted((self.scenario / 'calls').glob('*.json'))]

    def session(self, role, sid='sexam', task=None, adversarial=(SOL,), own=OWN):
        """A session folder as dispatch leaves it, with input.json and launch.json, and the output it has made."""
        folder = self.instance / 'sessions' / sid
        settings = validate({**read_json(self.instance / 'settings.json'), 'cli': self.clis,
                             'adversarial_models': list(adversarial)})
        task = task if task is not None else ({'batch': []} if role == 'organizer' else {})
        folder.mkdir(parents=True)
        for name in ('output', 'work', 'inbox'):
            (folder / name).mkdir()
        assemble(self.skill, self.instance, folder, role, task, None, 0, settings)
        if own is not None:
            write_json(folder / 'launch.json', {'end_check': {**own, 'role': role}})
        if role == 'peer':
            write_json(folder / 'output/change.json', {'title': 'A step', 'description': 'The induction step.'})
        elif role == 'organizer':
            write_json(folder / 'output/organization.json', PASS)
        return folder

    def examine(self, session, *argv, brief='The sum of odd numbers, Small.oddSum, and its step.'):
        if brief is not None:
            path = self.root / 'brief.md'
            path.write_text(brief, encoding='utf-8')
            argv = ('--brief', path, *argv)
        code, printed = self.command_line('examine', session, *argv, program=examine_main)
        return code, json.loads(printed)

    def usage(self, session):
        return list(appended_objects(session / 'external-usage.jsonl'))


class AdversarialTests(ExaminationCase):
    def test_a_peer_has_its_candidate_examined_by_the_first_configured_model(self):
        session = self.session('peer')
        code, result = self.examine(session)
        self.assertEqual(code, 0, result)
        folder = session / 'work/examinations/1'
        self.assertEqual((result['examination'], result['report'], result['examiner']),
                         (folder.as_posix(), (folder / 'report.md').as_posix(), SOL))
        self.assertEqual((folder / 'report.md').read_text(encoding='utf-8'), 'A stand-in report. 1\n')
        call, follow = self.calls()
        self.assertTrue(follow['resumed']); self.assertIn('Have you written your complete report', follow['prompt'])
        # A fresh conversation in the attempt's own folder, on the configured model, and a prompt that carries the
        # research, the commands, the candidate and the peer's briefing.
        self.assertEqual((call['provider'], call['model'], call['resumed']), ('codex', 'gpt-6.2-sol', False))
        self.assertEqual(Path(call['cwd']).resolve(), (folder / '1').resolve())
        prompt = call['prompt']
        for text in ('the sum of the first n odd numbers is n * n', 'theorem root', (session / 'output').as_posix(),
                     '- change.json', 'The sum of odd numbers, Small.oddSum, and its step.', '`rests on`',
                     'submissions from organizers and the operator', 'comparing the entire candidate with the original work.',
                     'Open the sources the candidate cites.', 'Do the bibliography entries, new and published, '
                     'identify the right work and version?',
                     '`list --uses <element>`', '`--deep`',
                     json.dumps(read_json(session / 'input.json')['commands']['canon'], ensure_ascii=False),
                     (session / 'context/reference/canon.md').as_posix(), 'Write your report in',
                     'canon_tool.py view ' + session.as_posix() + ' <element> --full'):
            self.assertIn(text, prompt)
        self.assertNotIn('{{', prompt)  # every field of the guides is filled
        record = read_json(folder / 'examination.json')
        self.assertEqual((record['status'], record['material']['file'], [a['status'] for a in record['attempts']]),
                         ('completed', 'change.json', ['completed']))
        self.assertEqual((folder / 'brief.md').read_text(encoding='utf-8'),
                         'The sum of odd numbers, Small.oddSum, and its step.\n')
        # One line when the call started, with nothing reported yet, and one with what the CLI reported at its end.
        invocation = f'sexam/work/examinations/1/1'
        self.assertEqual(self.usage(session)[:2], [
            {'invocation': invocation, 'provider': 'codex', 'model': 'codex/gpt-6.2-sol', 'purpose': 'adversarial',
             'tokens': {}, 'cost_usd': None, 'reported': False, 'at': self.usage(session)[0]['at']},
            {'invocation': invocation, 'provider': 'codex', 'model': 'codex/gpt-6.2-sol', 'purpose': 'adversarial',
             'tokens': {'input_tokens': 100, 'cached_input_tokens': 60, 'output_tokens': 30,
                        'reasoning_output_tokens': 7}, 'cost_usd': None, 'reported': True,
             'at': self.usage(session)[1]['at']}])
        self.assertIsNone(mandate_fault(session, read_json(session / 'input.json')))

    def test_an_examination_on_codex_is_priced_where_the_instance_stores_a_price_for_its_model(self):
        session = self.session('peer')
        # Stored after the session was launched: the command reads the file as it stands.
        path = self.instance / 'settings.json'
        write_json(path, {**read_json(path), 'prices': {
            SOL['model']: {'input': 8, 'cached_input': 0.4, 'cache_write': 10, 'output': 40}}})
        code, result = self.examine(session)
        self.assertEqual(code, 0, result)
        started, ended = self.usage(session)[:2]
        self.assertEqual((started['tokens'], started['cost_usd']), ({}, None))
        # 40 tokens at 8, 60 cached at 0.4 and 30 of output at 40 dollars per million.
        self.assertEqual(ended['tokens'], {'input_tokens': 100, 'cached_input_tokens': 60, 'output_tokens': 30,
                                           'reasoning_output_tokens': 7})
        self.assertAlmostEqual(ended['cost_usd'], 0.001544, places=12)

    def test_a_peer_waits_for_the_index_of_the_new_root_source(self):
        session = self.session('peer')
        source = self.instance / 'canon/lean/Small/Root.lean'
        original = source.read_bytes()
        source.write_bytes(b'-- A new line before the declaration.\n' + original)
        code, result = self.examine(session)
        self.assertEqual(code, 1)
        self.assertIn('does not match the index', result['error'])
        self.assertEqual(self.calls(), [])
        source.write_bytes(original)
        self.assertEqual(self.examine(session)[0], 0)


    def test_a_peer_gives_its_context_and_examines_a_change(self):
        session = self.session('peer')
        code, result = self.examine(session, brief=None)
        self.assertEqual((code, result['ok']), (1, False))
        self.assertIn('--brief', result['error'])
        (session / 'output/change.json').unlink()
        code, result = self.examine(session)
        self.assertEqual(code, 1)
        self.assertIn('no change.json', result['error'])
        self.assertEqual(self.calls(), [])

    def test_an_account_reset_blocks_other_models_of_that_provider_only(self):
        fable = {'model': 'claude/claude-fable-5-2', 'effort': 'high'}
        session = self.session('peer', adversarial=(fable, OWN, SOL))
        self.script({'model': 'fable', 'refuse': 'usage_limit'})
        code, result = self.examine(session)
        self.assertEqual((code, result['examiner']), (0, SOL))
        self.assertEqual([call['model'] for call in self.calls()], ['claude-fable-5-2[1m]', 'gpt-6.2-sol', 'gpt-6.2-sol'])
        self.assertIn('usage limit', result['tried'][1]['reason'])


    def test_unavailable_models_are_passed_over_in_order_down_to_the_sessions_own(self):
        session = self.session('peer', adversarial=(SOL, {'model': 'claude/claude-fable-5-2', 'effort': 'high'}))
        # The runner holds Codex blocked, and the configured Claude model is refused at its usage limit.
        state = read_json(self.instance / 'runner/state.json')
        state['blocks']['provider:codex'] = {'until': time.time() + 600, 'reason': 'usage_limit', 'source': 'provider'}
        write_json(self.instance / 'runner/state.json', state)
        self.script({'model': 'fable', 'refuse': 'model_limit'})
        code, result = self.examine(session)
        self.assertEqual(code, 0, result)
        self.assertEqual([(t['model'], t['status']) for t in result['tried']],
                         [('codex/gpt-6.2-sol', 'unavailable'), ('claude/claude-fable-5-2', 'unavailable'),
                          ('claude/claude-opus-5-5', 'completed')])
        self.assertIn('blocked', result['tried'][0]['reason'])
        self.assertIn('usage_limit', result['tried'][1]['reason'])
        self.assertEqual(result['examiner'], OWN)
        # The blocked model was never called; the refused one was, once.
        # A Claude worker is launched with the window of a million tokens (launch.worker_command).
        self.assertEqual([call['model'] for call in self.calls()], ['claude-fable-5-2[1m]', 'claude-opus-5-5[1m]', 'claude-opus-5-5[1m]'])
        record = read_json(session / 'work/examinations/1/examination.json')
        self.assertEqual([c['source'] for c in record['choices']], ['configured', 'configured', 'own'])
        # The blocked model has no invocation. Fable reported a refusal without usage figures.
        last = {}
        for line in self.usage(session):
            last[line['invocation']] = line
        self.assertEqual({key: (line['tokens'], line['cost_usd'], line['reported']) for key, line in last.items()},
                         {'sexam/work/examinations/1/2': ({}, None, False),
                          'sexam/work/examinations/1/3': (
                              {'inputTokens': 20, 'outputTokens': 40, 'cacheReadInputTokens': 600,
                               'cacheCreationInputTokens': 80}, 0.5, True)})

    def test_a_call_without_a_final_message_moves_on_and_a_failed_examination_can_be_given_again(self):
        session = self.session('peer', own=None)
        self.script({'exit': 3, 'times': 2})
        code, result = self.examine(session)
        self.assertEqual((code, result['ok']), (1, False))
        self.assertEqual([t['status'] for t in result['tried']], ['failed'])
        self.assertIn('--resume 1', result['error'])
        self.assertEqual(mandate_fault(session, read_json(session / 'input.json')), MANDATE_FAULT)
        code, result = self.examine(session, '--resume', 1, brief=None)
        self.assertEqual(code, 0, result)
        self.assertEqual([t['status'] for t in result['tried']], ['failed', 'completed'])

    def test_saved_answers_survive_an_interruption_before_completion_is_recorded(self):
        from unittest.mock import patch
        import examine

        session = self.session('peer', own=None)
        save = examine.save

        def stop_before_completion(record):
            if record['status'] == 'completed':
                raise InterruptedError('before saving completion')
            save(record)

        with patch('examine.save', side_effect=stop_before_completion):
            self.assertEqual(self.examine(session)[0], 1)
        folder = session / 'work/examinations/1'
        record = read_json(folder / 'examination.json')
        [attempt] = record['attempts']
        self.assertEqual((record['status'], attempt['status']), ('running', 'running'))
        self.assertTrue(attempt['turns'][-1]['answered'])
        original = (folder / 'report.md').read_bytes()
        with patch('examine.blocked_until', return_value=time.time() + 600):
            self.assertEqual(self.examine(session, '--resume', 1, brief=None)[0], 0)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual((folder / 'report.md').read_bytes(), original)
        self.assertIsNone(mandate_fault(session, read_json(session / 'input.json')))

    def test_unrecorded_attempt_and_turn_directories_do_not_prevent_recovery(self):
        from unittest.mock import patch
        import examine

        session = self.session('peer')
        folder = session / 'work/examinations/1'
        save = examine.save

        def stop_before_first_attempt(record):
            if record['attempts']:
                raise InterruptedError('before saving the attempt')
            save(record)

        with patch('examine.save', side_effect=stop_before_first_attempt):
            self.assertEqual(self.examine(session)[0], 1)
        self.assertTrue((folder / '1').is_dir())
        with patch('examine.write_text', side_effect=InterruptedError('before writing the prompt')):
            self.assertEqual(self.examine(session, '--resume', 1, brief=None)[0], 1)
        self.assertTrue((folder / '2/turns/1').is_dir())
        self.assertEqual(self.examine(session, '--resume', 1, brief=None)[0], 0)
        self.assertTrue((folder / '2/turns/2/prompt.txt').is_file())
        self.assertEqual(len(self.calls()), 2)


    def test_an_organizers_examiner_investigates_before_it_sees_the_output(self):
        session = self.session('organizer', task={'batch': ['c1', 'c2']})
        (session / 'output/questions').mkdir()
        (session / 'output/questions/q0.md').write_text('The account.\n', encoding='utf-8')
        conditions = session / 'work/conditions.md'
        conditions.write_text('Do not run additional computations.', encoding='utf-8')
        code, result = self.examine(session, '--conditions', conditions,
                                    brief='Is the account fair to the second line of work?')
        self.assertEqual(code, 0, result)
        first, _, second, _ = self.calls()
        output = (session / 'output').as_posix()
        self.assertIn('Do not run additional computations.', first['prompt'])
        self.assertNotIn(output, first['prompt'])
        self.assertNotIn('second line of work', first['prompt'])
        self.assertIn('publication without an official review', first['prompt'])
        for guide in ('organizer-output.md', 'q0-account.md'):
            self.assertIn((session / 'context/reference' / guide).as_posix(), first['prompt'])
        self.assertIn(f'--session {session.name}', first['prompt'])
        self.assertIn(json.dumps(read_json(session / 'input.json')['commands']['lean'], ensure_ascii=False),
                      first['prompt'])
        self.assertIn('c1, c2', first['prompt'])
        self.assertIn('form your own understanding', first['prompt'])
        self.assertNotIn('{{', first['prompt'] + second['prompt'])
        # The output follows in the same conversation, with the organizer's briefing.
        self.assertEqual((second['resumed'], second['conversation']), (True, first['conversation']))
        self.assertIn(output, second['prompt'])
        self.assertIn('- questions/q0.md', second['prompt'])
        self.assertIn('second line of work', second['prompt'])
        # The receipt lists the choices of the blind descent test for the descriptions the change carries alone.
        self.assertIn('For descriptions in the change, `descent_reports` gives the purposes for which a reader '
                      'missed the target and the items they chose at that level of the index.', second['prompt'])
        self.assertIn('Each declaration in `statement_reports` has unchanged text but a new statement hash. '
                      'Binder names alone can change the hash (`lean.md`). Under `relations`, the report lists '
                      '`proves` and `refutes` pairs involving this declaration. A pair appears only if the old '
                      'index marks it as confirmed and both declarations remain. `confirmed` gives Lean’s answer in this build.',
                      second['prompt'])
        self.assertNotIn('For each statement report in the receipt', second['prompt'])
        self.assertNotIn('For a theorem the report says whether', second['prompt'])
        sources = second['prompt'].index('Check every claim against its sources.')
        coverage = second['prompt'].index('Compare the `q0` account’s coverage and emphasis')
        literature = ('For a revised literature passage in a record or a new bibliography entry, open the source. '
                      'Does the cited passage support the claim? Does the entry identify the right work and version?')
        self.assertIn(literature, second['prompt'][sources:coverage])
        self.assertEqual(second['prompt'].count(literature), 1)
        folder = session / 'work/examinations/1'
        self.assertEqual((folder / 'understanding.md').read_text(encoding='utf-8'), 'A stand-in report. 1\n')
        self.assertEqual((folder / 'report.md').read_text(encoding='utf-8'), 'A stand-in report. 3\n')
        self.assertEqual(result['understanding'], (folder / 'understanding.md').as_posix())
        # One invocation: the second report includes the first, and the last line holds both turns.
        lines = self.usage(session)
        self.assertEqual({line['invocation'] for line in lines}, {'sexam/work/examinations/1/1'})
        self.assertEqual(lines[-1]['tokens']['output_tokens'], 120)

    def test_recovery_supplies_the_proposal_if_the_second_prompt_never_reached_the_cli(self):
        from unittest.mock import patch
        import examine

        session = self.session('organizer')
        call = examine.run_call

        def stop_before_delivery(session, record, attempt, phase, prompt, resume):
            if phase == 'investigate':
                return call(session, record, attempt, phase, prompt, resume)
            place = session / attempt['folder'] / 'turns/3'
            place.mkdir()
            (place / 'cli.stdout.jsonl').touch()
            (place / 'cli.stderr.log').touch()
            attempt['turns'].append({'phase': phase, 'folder': place.relative_to(session).as_posix(),
                                     'process': None, 'started_at': time.time(), 'exit_code': None,
                                     'answered': False, 'launch_error': None, 'refusal': None})
            examine.save(record)
            raise InterruptedError('before delivering the proposal')

        with patch('examine.run_call', side_effect=stop_before_delivery):
            self.assertEqual(self.examine(session, brief='See the work on squares.')[0], 1)
        self.assertEqual(self.examine(session, '--resume', 1, brief=None)[0], 0)
        first, _, last, _ = self.calls()
        self.assertNotIn('See the work on squares.', first['prompt'])
        self.assertEqual((last['resumed'], last['conversation']), (True, first['conversation']))
        self.assertIn((session / 'output').as_posix(), last['prompt'])
        self.assertIn('See the work on squares.', last['prompt'])
        self.assertIn('Now examine the proposal', last['prompt'])

    def test_a_different_conversation_cannot_complete_the_organizers_examination(self):
        session = self.session('organizer')
        self.script({'request': 'Now examine the proposal', 'model': 'sol', 'new_id': True,
                     'answer': 'I never saw the first stage.'})
        code, result = self.examine(session, brief=None)
        self.assertEqual((code, result['examiner']), (0, OWN))
        self.assertIn('different conversation ID', result['tried'][0]['reason'])
        self.assertEqual([call['resumed'] for call in self.calls()], [False, True, True, False, True, True, True])
        self.assertEqual(Path(result['report']).read_text(encoding='utf-8'), 'A stand-in report. 3\n')


    def test_the_check_of_an_organizer_asks_for_an_examination_of_its_task(self):
        session = self.session('organizer')
        self.assertEqual(check_session(session), [MANDATE_FAULT])
        code, result = self.examine(session, brief=None)
        self.assertEqual(code, 0, result)
        self.assertEqual(check_session(session), [])
        # A later session of the same task, which the earlier one handed over to, has its examination.
        later = self.session('organizer', 'slater', task={'batch': [], 'continues': [str(session)]})
        self.assertEqual(check_session(later), [])
        other = self.session('organizer', 'sother', task={'batch': [],
                                                          'previous_partial_sessions': [str(self.root)]})
        self.assertEqual(check_session(other), [MANDATE_FAULT])

        # The completed examination must still supply both texts when the task is checked or resumed.
        for key in ('report', 'understanding'):
            path = Path(result[key])
            original = path.read_bytes()
            for content in (None, b'  \n', b'\xff'):
                with self.subTest(key=key, content=content):
                    if content is None:
                        path.unlink()
                    else:
                        path.write_bytes(content)
                    self.assertEqual(check_session(session), [MANDATE_FAULT])
                    code, failed = self.examine(session, '--resume', 1, brief=None)
                    self.assertEqual((code, failed['ok']), (1, False))
                    self.assertIn(path.name, failed['error'])
                    path.write_bytes(original)
        self.assertEqual(check_session(session), [])
        self.assertEqual(len(self.calls()), 4)


    def test_a_peer_cannot_end_before_its_examination(self):
        # The host puts the output to the transport check when the peer decides to end (ending.own_ending). The
        # candidate is prepared, so the one thing the check still asks for is the report of the examination.
        session = self.session('peer')
        write_json(session / 'output/prepared.json', build_candidate(
            self.instance, session.name, session / 'output', session / 'work/prepare', 64, None, 'peer'))
        turn = session / 'turns/0001'
        turn.mkdir(parents=True)
        state = {'request': {'id': 'r1', 'round': 1, 'previous_error': None}}

        def decide():
            write_json(turn / 'submitted-end-decision.json',
                       {'request_id': 'r1', 'decision': 'end', 'basis': 'task_completed', 'explanation': 'Done.'})
            return ending.own_ending(session, turn / 'submitted-end-decision.json', state, 'peer')

        decision, problem = decide()
        self.assertIsNone(decision)
        self.assertEqual(problem, ending.CHECK_FAULT.format(fault=MANDATE_FAULT))
        self.assertEqual(read_json(turn / 'decision-check.json'), {'decision': None, 'error': problem})
        self.assertEqual(self.examine(session)[0], 0)
        decision, problem = decide()
        self.assertEqual((decision['basis'], problem), ('task_completed', None))

    def test_a_failed_usage_write_reaps_the_examiner_before_returning(self):
        from unittest.mock import patch
        session = self.session('peer')
        children = []
        spawn = subprocess.Popen

        def start(*args, **kwargs):
            child = spawn(*args, **kwargs)
            children.append(child)
            return child

        with patch('examine.subprocess.Popen', side_effect=start), \
                patch('examine.log_usage', side_effect=PermissionError('cannot record usage')):
            code, result = self.examine(session)
        self.assertEqual((code, result['error']), (1, 'cannot record usage'))
        [child] = children
        try:
            self.assertIsNotNone(child.returncode)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()


    def test_an_unfinished_followup_leaves_no_final_report(self):
        from examine import turn_result

        stream = self.root / 'cli.stdout.jsonl'
        for provider, previous, started, finished in (
                ('claude', [{'type': 'result', 'subtype': 'success', 'result': 'Checking.'}],
                 [{'type': 'assistant', 'message': {'model': 'claude-opus-5-5', 'content': []}}],
                 [{'type': 'result', 'subtype': 'success', 'result': 'Checked.'}]),
                ('codex', [{'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Checking.'}},
                           {'type': 'turn.completed'}], [{'type': 'turn.started'}],
                 [{'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Checked.'}},
                  {'type': 'turn.completed'}])):
            with self.subTest(provider=provider):
                for rows, expected in ((previous, 'Checking.'), (previous + started, None),
                                       (previous + started + finished, 'Checked.')):
                    stream.write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
                    self.assertEqual(turn_result(stream, provider)[0], expected)

    def test_an_ended_command_is_continued_from_the_examiners_conversation(self):
        session = self.session('peer')
        self.script({'hold': 'release', 'times': 1})
        brief = self.root / 'brief.md'
        brief.write_text('Context.', encoding='utf-8')
        command = read_json(session / 'input.json')['commands']['examine']
        command = [str(brief) if part == '<file>' else part for part in command]
        running = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: running.poll() is None and running.kill())
        deadline = time.monotonic() + 60
        while not list((self.scenario / 'calls').glob('*.json')) and time.monotonic() < deadline:
            time.sleep(0.05)
        [held] = list((self.scenario / 'calls').glob('*.json'))
        stream = session / 'work/examinations/1/1/turns/1/cli.stdout.jsonl'
        while 'thread.started' not in (stream.read_text(encoding='utf-8') if stream.is_file() else ''):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        # The command is ended, and then the CLI it left behind: the turn has no final message.
        running.kill()
        running.wait()
        os.kill(int(held.stem.split('-')[1]), signal.SIGTERM)
        self.assertEqual(read_json(session / 'work/examinations/1/examination.json')['status'], 'running')
        code, result = self.examine(session, '--resume', 1, brief=None)
        self.assertEqual(code, 0, result)
        first, second, _ = self.calls()
        self.assertEqual((second['resumed'], second['conversation']), (True, first['conversation']))
        self.assertIn('Your previous turn ended early', second['prompt'])
        self.assertEqual([t['status'] for t in result['tried']], ['completed'])
        lines = self.usage(session)
        self.assertEqual([line['reported'] for line in lines], [False, False, False, True, False, True])

    def test_a_report_given_after_the_command_ended_is_read_without_a_new_call(self):
        session = self.session('peer')
        self.script({'hold': 'release', 'times': 1})
        brief = self.root / 'brief.md'
        brief.write_text('Context.', encoding='utf-8')
        command = [str(brief) if part == '<file>' else part
                   for part in read_json(session / 'input.json')['commands']['examine']]
        running = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: running.poll() is None and running.kill())
        stream = session / 'work/examinations/1/1/turns/1/cli.stdout.jsonl'
        deadline = time.monotonic() + 60
        while 'thread.started' not in (stream.read_text(encoding='utf-8') if stream.is_file() else ''):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        running.kill()
        running.wait()
        (self.scenario / 'release').touch()
        while 'turn.completed' not in stream.read_text(encoding='utf-8'):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        code, result = self.examine(session, '--resume', 1, brief=None)
        self.assertEqual(code, 0, result)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual((session / 'work/examinations/1/report.md').read_text(encoding='utf-8'), 'A stand-in report. 1\n')


class SubreviewTests(ExaminationCase):
    def brief(self, text='Examine the candidate. The commands are in the briefing.'):
        path = self.root / 'subreview-brief.md'
        path.write_text(text, encoding='utf-8')
        return path

    def subreview(self, session, *argv):
        code, printed = self.command_line('subreview', session, *argv, program=examine_main)
        return code, json.loads(printed)

    def test_a_review_gives_a_subreview_to_exactly_the_model_it_names(self):
        session = self.session('review', task={'kind': 'comprehensive'}, adversarial=())
        self.assertIn('subreview', read_json(session / 'input.json')['commands'])
        self.assertNotIn('examine', read_json(session / 'input.json')['commands'])
        folder = session / 'work/sol'
        self.script({'refuse': 'usage_limit', 'times': 1})
        # A new sub-review is given its effort, as it is given its model: the review's own effort is not taken.
        code, result = self.subreview(session, '--model', 'codex/gpt-6.2-sol', '--folder', folder,
                                      '--brief', self.brief())
        self.assertEqual((code, result['error']), (1, (
            'Supply --effort with the effort that this model’s official report requires. '
            'context/reference/examinations.md gives it for each model.')))
        self.assertEqual((self.calls(), folder.exists()), ([], False))
        code, result = self.subreview(session, '--model', 'codex/gpt-6.2-sol', '--effort', 'medium',
                                      '--folder', folder, '--brief', self.brief())
        # No other model is tried in its place.
        self.assertEqual((code, [(t['model'], t['effort'], t['status']) for t in result['tried']]),
                         (1, [('codex/gpt-6.2-sol', 'medium', 'unavailable')]))
        # The same command, given again, starts it again on the same model. Continued in its folder, it needs
        # no effort and keeps the one it began with.
        code, result = self.subreview(session, '--model', 'codex/gpt-6.2-sol', '--folder', folder)
        self.assertEqual(code, 0, result)
        self.assertEqual(result['report'], (folder / 'report.md').as_posix())
        calls = self.calls()
        self.assertEqual([(c['model'], c['resumed']) for c in calls], [('gpt-6.2-sol', False)] * 2 + [('gpt-6.2-sol', True)])
        self.assertIn('Examine the candidate. The commands are in the briefing.', calls[1]['prompt'])
        self.assertFalse([call for call in calls if '{{' in call['prompt']])
        self.assertIn(folder.as_posix(), calls[1]['prompt'])
        self.assertEqual(read_json(folder / 'examination.json')['choices'][0]['effort'], 'medium')
        self.assertEqual(result['examiner'], {'model': 'codex/gpt-6.2-sol', 'effort': 'medium'})
        self.assertEqual({line['purpose'] for line in self.usage(session)}, {'subreview'})
        # A completed sub-review is printed again, and a different briefing needs a new folder.
        self.assertEqual(self.subreview(session, '--model', 'codex/gpt-6.2-sol', '--folder', folder)[1]['ok'], True)
        code, result = self.subreview(session, '--model', 'codex/gpt-6.2-sol', '--folder', folder,
                                      '--brief', self.brief('Something else.'))
        self.assertEqual(code, 1)
        self.assertIn('another briefing', result['error'])
        self.assertEqual(len(self.calls()), 3)

    def test_a_late_retry_cannot_overwrite_another_commands_completed_review(self):
        import examine

        session = self.session('review', task={'kind': 'comprehensive'})
        folder = session / 'work/sol'
        args = ('--model', SOL['model'], '--effort', SOL['effort'], '--folder', folder, '--brief', self.brief())
        self.script({'exit': 3, 'times': 2})
        self.assertEqual(self.subreview(session, *args)[0], 1)
        stale = examine.load(folder)
        self.assertEqual(self.subreview(session, *args)[0], 0)
        saved = (folder / 'examination.json').read_bytes()
        result = examine.carry_out(session, read_json(session / 'input.json'), stale)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual((folder / 'examination.json').read_bytes(), saved)
        self.assertEqual(len(self.calls()), 4)

    def test_a_message_is_never_taken_for_the_report(self):
        # The first turn breaks off and the follow-up is answered with a remark, or the examiner gives its findings
        # in a message each time and writes no file. The same command then starts a new conversation.
        remark = {'request': 'Have you written', 'answer': 'No. I could not finish.', 'unwritten': True, 'times': 1}
        for name, first in (('broken', {'exit': 3, 'times': 1}),
                            ('unwritten', {'answer': 'The findings.', 'unwritten': True, 'times': 1})):
            with self.subTest(first=name):
                session = self.session('review', 's' + name, task={'kind': 'comprehensive'})
                folder = session / 'work/sol'
                (self.scenario / 'used.json').unlink(missing_ok=True)
                self.script(remark, first)
                args = ('--model', SOL['model'], '--effort', SOL['effort'], '--folder', folder, '--brief', self.brief())
                code, result = self.subreview(session, *args)
                self.assertEqual((code, [t['status'] for t in result['tried']]), (1, ['failed']))
                self.assertIn('left no report.md', result['tried'][0]['reason'])
                self.assertFalse((folder / 'report.md').exists())
                code, result = self.subreview(session, *args)
                self.assertEqual((code, [t['status'] for t in result['tried']]), (0, ['failed', 'completed']))
                self.assertEqual((folder / 'report.md').read_text(encoding='utf-8'), 'A stand-in report. 1\n')

    def test_only_the_roles_that_have_the_command_give_it(self):
        peer = self.session('peer', 'speer')
        # A request complete in every other way: the role alone is what refuses it.
        code, result = self.subreview(peer, '--model', 'codex/gpt-6.2-sol', '--effort', 'medium',
                                      '--folder', peer / 'work/x', '--brief', self.brief())
        self.assertEqual(code, 1)
        self.assertIn('This command is unavailable to the peer role. Only a lead reviewer can request official '
                      'sub-reviews.', result['error'])
        review = self.session('review', 'sreview', task={'kind': 'comprehensive'})
        self.assertEqual(self.examine(review)[0], 1)
        code, result = self.subreview(review, '--model', 'codex/gpt-6.2-sol', '--effort', 'medium',
                                      '--folder', self.root / 'outside', '--brief', self.brief())
        self.assertEqual(code, 1)
        self.assertIn('under', result['error'])
        self.assertEqual(self.calls(), [])


class SettingsTests(unittest.TestCase):
    def test_the_adversarial_models_default_to_sol_and_may_be_empty(self):
        self.assertEqual(validate({})['adversarial_models'], [SOL])
        self.assertEqual(validate({'adversarial_models': []})['adversarial_models'], [])
        for wrong in ({'adversarial_models': SOL}, {'adversarial_models': [{'model': 'gpt'}]},
                      {'adversarial_models': [{'model': 'other/x', 'effort': 'high'}]}):
            with self.assertRaises(ValueError):
                validate(wrong)


if __name__ == '__main__':
    unittest.main()
