import json
import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from check import check_session
from cli_adapter import Command
from coordination import board, session_live
from ending import CHECK_FAULT, context_message, request_prompt, run_turn
from examine import MANDATE_FAULT
from launch import (CODEX_CONTEXT_MESSAGE_TOKENS, CONTEXT_WINDOW, MAX_OUTPUT_TOKENS, codex_model_list, open_messages,
                    send_message, worker_command)
from message_hook import WHOLE, deliver
from runner import Runner, main
from runtime_support import alive, process_identity, read_json, session_host, write_json
from settings import defaults, validate
from support import CODEX_LISTED, InstanceCase, codex_models, describe, examiner_clis

RUNTIME = Path(__file__).resolve().parents[1]

# A deterministic CLI conversation, used only by these tests. It stands in for the external CLI that
# the session host launches for every turn: it reads work/ending-test.json for what the test wants
# of this run, counts its turns in work/turns.jsonl, and speaks the Codex stream unless told to speak
# Claude's. A peer leaves a candidate change as a peer does: its files in output/ and the receipt of
# commands.prepare for exactly those files (a change without Lean is prepared without a build).
CLI = r'''
import json
import os
from pathlib import Path
import sys
import time

session = Path.cwd()
config = json.loads((session / 'work/ending-test.json').read_text())
sys.stdin.reconfigure(encoding='utf-8')  # the host hands over the bytes of a UTF-8 file, whatever the locale
prompt = sys.stdin.read()
history = session / 'work/turns.jsonl'
number = len(history.read_text().splitlines()) if history.exists() else 0
with history.open('a', encoding='utf-8') as stream:
    stream.write(json.dumps({'turn': number, 'prompt': prompt}) + '\n')
identity = '01234567-89ab-cdef-0123-456789abcdef'
if config.get('change_identity_at') == number:
    identity = 'fedcba98-7654-3210-fedc-ba9876543210'
work = f'Retained mathematical work from turn {number}.'
if config.get('claude_stream'):
    print(json.dumps({'type': 'system', 'subtype': 'init', 'session_id': identity}), flush=True)
    print(json.dumps({'type': 'assistant', 'session_id': identity, 'parent_tool_use_id': None,
                      'message': {'model': 'claude-opus', 'role': 'assistant',
                                  'content': [{'type': 'text', 'text': work}]}}), flush=True)
else:
    if not config.get('omit_identity'):
        print(json.dumps({'type': 'thread.started', 'thread_id': identity}), flush=True)
    print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': work}}), flush=True)
# In a turn that idle_at names the session writes nothing under output/, as in a turn that is cut off before
# the session has taken its work up again; in every other turn it writes its report anew.
idle = number in config.get('idle_at', [])
inp = json.loads((session / 'input.json').read_text(encoding='utf-8'))
if not idle and inp['role'] != 'organizer':
    (session / 'output/report.md').write_text(f'Research through turn {number}.', encoding='utf-8')
if inp['role'] == 'organizer' and not idle:
    (session / 'output/organization.json').write_text(json.dumps({
        'title': 'A pass', 'description': 'The account needs no change.'}), encoding='utf-8')
if inp['role'] == 'peer' and not idle:
    sys.path.insert(0, sys.argv[1])
    from canon_tool import build_candidate
    from runtime_support import write_json
    write_json(session / 'output/change.json', {'title': 'Retained investigation',
                                                'description': 'A developed contribution.'})
    write_json(session / 'output/prepared.json', build_candidate(
        inp['instance'], inp['session'], session / 'output', session / 'work/prepare', 64, None, 'peer'))
if inp['role'] in ('peer', 'organizer') and not idle:
    if not config.get('unexamined'):
        # Before it ends, a peer or organizer has its output examined by the command it is given (examine.py). The
        # examiner is the stand-in tests/examiner_cli.py, which the settings of the session name as each CLI.
        import subprocess
        (session / 'work/brief.md').write_text('The context of the candidate.', encoding='utf-8')
        examined = subprocess.run([str(session / 'work/brief.md') if part == '<file>' else part
                                   for part in inp['commands']['examine']], capture_output=True)
        if examined.returncode:
            raise SystemExit('the examination failed: ' + examined.stdout.decode() + examined.stderr.decode())
if inp['role'] == 'review' and number >= config.get('assess_at', 0):
    # A reviewer leaves its assessment in the turn in which it has its sub-reviews; before that turn, none.
    (session / 'output/feedback.md').write_text('The questioned proof was examined.', encoding='utf-8')
    (session / 'output/assessment.json').write_text(json.dumps({'feedback': 'feedback.md', 'findings': [],
                                                                'concerns': []}))
if number in config.get('context_at', []):
    # A turn in which a request of the session itself has reached the size at which the host sends its
    # message. The CLI's hook would hand the message over with the next tool calls; here the session
    # is taken to have it once it waits, and answers the request the host opened when the test says how.
    # The Claude CLI gives the size of a request in its stream. The Codex CLI gives it in its own record of
    # the conversation, a file in its folder that is named after the conversation; the record is taken away
    # again when the session has its message, so that no later test finds it.
    (session / 'work/compaction-off').write_text(os.environ.get('DISABLE_AUTO_COMPACT', ''), encoding='utf-8')
    record = Path(os.environ['CODEX_HOME']) / 'sessions/2026/12/03' / f'rollout-2026-12-03T09-00-00-{identity}.jsonl'
    if config.get('claude_stream'):
        print(json.dumps({'type': 'assistant', 'session_id': identity, 'parent_tool_use_id': None, 'message': {
            'role': 'assistant', 'content': [], 'usage': {
                'input_tokens': 5, 'cache_creation_input_tokens': 1000, 'cache_read_input_tokens': 851_340}}}),
              flush=True)
    else:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
            'last_token_usage': {'input_tokens': 791_234, 'cached_input_tokens': 790_000},
            'model_context_window': 1_656_800}}}) + '\n', encoding='utf-8')
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not list((session / 'messages').glob('*.json')):
        time.sleep(.02)
    record.unlink(missing_ok=True)
    if config.get('context_basis'):
        if config['context_basis'] == 'handed_over' and inp['role'] in ('peer', 'review'):
            (session / 'work/report.md').write_text('What remains for my successor.', encoding='utf-8')
        asked = json.loads((session / 'end-request.json').read_text(encoding='utf-8'))
        (session / 'output/end-decision.json').write_text(json.dumps({
            'request_id': asked['id'], 'decision': 'end', 'basis': config['context_basis'],
            'explanation': 'Answered in the turn in which the message came.'}))
if number in config.get('context_limit_at', []):
    # The Claude CLI's own stream when, with automatic compaction off, the next request no longer fits the window.
    print(json.dumps({'type': 'assistant', 'session_id': identity, 'error': 'invalid_request',
                      'is_api_error_message': True,
                      'message': {'model': '<synthetic>', 'role': 'assistant',
                                  'content': [{'type': 'text', 'text': 'Prompt is too long'}]}}), flush=True)
    print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': True, 'session_id': identity,
                      'stop_reason': 'stop_sequence', 'terminal_reason': 'blocking_limit',
                      'result': 'Prompt is too long'}), flush=True)
    raise SystemExit(1)
if number in config.get('window_full_at', []):
    # The Codex CLI's own stream when its provider refuses a request that the model's window no longer holds.
    full = "Codex ran out of room in the model's context window. Start a new thread or clear earlier history before retrying."
    print(json.dumps({'type': 'error', 'message': full}), flush=True)
    print(json.dumps({'type': 'turn.failed', 'error': {'message': full}}), flush=True)
    raise SystemExit(1)
if number in config.get('compaction_held_at', []):
    # A Codex turn that the session's hook ended where the CLI would have compacted the conversation: the hook
    # leaves its file in the folder of the turn, and the CLI ends with an error code and writes nothing of it.
    sys.path.insert(0, sys.argv[1])
    import message_hook
    message_hook.hold(str(session), {'trigger': 'auto'})
    raise SystemExit(1)
if config.get('hold_at') == number:
    # A turn still running when the operator ends the session; only termination ends it early.
    (session / 'work/holding').write_text('', encoding='utf-8')
    time.sleep(120)
if config.get('refuse_at') == number:
    if config.get('claude_stream'):
        print(json.dumps({'type': 'assistant', 'session_id': identity, 'is_api_error_message': True,
                          'api_error': 'usage_limit_reached', 'parent_tool_use_id': None,
                          'message': {'model': '<synthetic>', 'content': []}}), flush=True)
    else:
        print(json.dumps({'type': 'error', 'message': "You've hit your usage limit. Try again later."}), flush=True)
    raise SystemExit(config.get('refuse_exit', 1))
if config.get('fail_at') == number:
    raise SystemExit(2)
if number in config.get('output_limit_at', []):
    # The Claude CLI's own stream when one response reaches the output-token cap.
    message = ("API Error: Claude's response exceeded the 64000 output token maximum. "
               "To configure this behavior, set the CLAUDE_CODE_MAX_OUTPUT_TOKENS environment variable.")
    print(json.dumps({'type': 'assistant', 'session_id': identity, 'error': 'max_output_tokens',
                      'is_api_error_message': True, 'api_error': 'max_output_tokens',
                      'message': {'model': '<synthetic>', 'role': 'assistant',
                                  'content': [{'type': 'text', 'text': message}]}}), flush=True)
    print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': True, 'session_id': identity,
                      'api_error': 'max_output_tokens', 'terminal_reason': 'api_error',
                      'result': message}), flush=True)
    raise SystemExit(1)
if config.get('no_research'):
    (session / 'output/outcome.json').write_text('{"disposition":"no_research"}')
if config.get('decide_unasked') and not number:
    # A decision the session wrote in its first turn, before the host had asked for one.
    (session / 'output/end-decision.json').write_text(json.dumps({
        'request_id': 'no request yet', 'decision': 'end', 'basis': 'task_completed',
        'explanation': 'Decided before being asked.'}))
if number:
    request = json.loads((session / 'end-request.json').read_text(encoding='utf-8'))
    target = session / 'output/end-decision.json'
    if config.get('malformed_at') == number:
        target.write_text('{broken')
    elif config.get('stale_at') == number:
        target.write_text(json.dumps({'request_id': 'old-request', 'decision': 'end',
                                     'basis': 'task_completed', 'explanation': 'Stale decision.'}))
    elif number >= config.get('end_after', 100):
        target.write_text(json.dumps({'request_id': request['id'], 'decision': 'end',
                                     'basis': config.get('basis', 'no_way_forward'),
                                     'explanation': config.get('explanation',
                                                               'The scripted investigation has reached its endpoint.'),
                                     **config.get('extra_fields', {})}))
'''


# These tests run the session host inside the test process. The real host puts its own process into a
# job that nothing can leave (runtime_support.contain_session_processes), and a process in such a job can
# no longer start a Lean broker (lean_broker.ensure_broker): every later test of the same run that builds
# through a broker would wait for one and fail. Here a stand-in answers for the containment, and the host
# is checked for asking it before its first turn and recording the answer; the containment itself is
# tested on real host processes in test_containment.
CONTAINMENT = patch('runtime_support.contain_session_processes', return_value={'contained': True})


def setUpModule():
    CONTAINMENT.start()


def tearDownModule():
    CONTAINMENT.stop()


class EndingTests(InstanceCase):
    def prepare(self, maximum=3, role='attempt', config=None, task=None):
        engine = Runner(self.instance, self.skill)
        engine.settings['max_end_resumptions'] = maximum
        engine.settings['roles'] = {}
        if (config or {}).get('claude_stream'):
            engine.settings['roles'][role] = [{'model': 'claude/opus', 'effort': 'xhigh'}]
        # The CLIs of the examination that a scripted peer commissions are the stand-in tests/examiner_cli.py; the
        # sessions themselves are launched through `command` below, whichever CLI the settings name.
        (self.root / 'examiner').mkdir(exist_ok=True)
        engine.settings['cli'] = examiner_clis(self.root, self.root / 'examiner')
        if role == 'review':
            # A comprehensive review, unless the test gives the assignment of a candidate's review.
            key = engine.enqueue('review', task or {'kind': 'comprehensive', 'concerns': [], 'conflicts': [],
                                                    'purpose': 'Examine the questioned proof.'})
        elif role == 'organizer':
            key = engine.enqueue('organizer', {})
        else:
            key = engine.producer('attempt' if role == 'peer' else role,
                                  {'element': 'Small.root', 'previous_changes': []} if role == 'formalizer' else None)
        if role == 'peer':
            pipeline = engine.state['jobs'][key]['pipeline']
            engine.state['jobs'][key]['status'] = 'done'
            engine.state['pipelines'][pipeline].update(role='attempt', stage='peer', producer='source')
            key = engine.enqueue('peer', {'source': str(self.instance / 'sessions/source'), 'source_role': 'attempt',
                                          'element': None, 'work': None, 'question': None}, pipeline)
        with self.mock_launch(engine), patch('runner.worker_command') as build:
            build.return_value = self.command(None, None, None, self.instance)
            self.assertTrue(engine.dispatch(key))
        sid = engine.state['jobs'][key]['session']
        directory = engine.session_dir(sid)
        launch = read_json(directory / 'launch.json')
        launch['command']['cwd'] = str(directory)
        write_json(directory / 'launch.json', launch)
        write_json(directory / 'work/ending-test.json', config or {})
        if role == 'attempt' and not (config or {}).get('no_research'):
            self.assertTrue(describe(directory, 'Small.root')['described'])
        return engine, sid, directory

    @staticmethod
    def command(executable, model, effort, session, *args, **kwargs):
        return Command('codex', [sys.executable, '-B', '-c', CLI, str(RUNTIME)], Path(session))

    def run_host(self, directory):
        with patch('ending.worker_command', side_effect=self.command):
            self.assertEqual(session_host(directory), 0)
        # The host contains its session before the first turn (runtime_support.contain_session_processes)
        # and leaves the answer in the session folder.
        receipt = read_json(directory / 'process-job.json')
        self.assertIs(receipt['contained'], True)
        self.assertLessEqual(receipt['at'], read_json(directory / 'turn-termination.json')['result']['invocation_started_at'])
        return read_json(directory / 'end-check.json')

    def waiting(self, directory, status):
        """The host's end-check record once it reports the given status, looked for over at most ten seconds."""
        path = directory / 'end-check.json'
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not (path.exists() and read_json(path)['status'] == status):
            time.sleep(.05)
        record = read_json(path)
        self.assertEqual(record['status'], status)
        return record

    def resume_text(self, role):
        """The text of a role for a resumed turn, as the host puts it into the prompt of such a turn.

        Read as the tests read a prompt, with the line endings of the file turned into `\\n`, so that the
        two compare in a tree that is checked out with either line ending."""
        return (self.skill / 'resume' / (role + '.md')).read_text(encoding='utf-8-sig').strip()

    def test_fast_mode_applies_to_new_codex_conversations_only(self):
        # Let dispatch and the host build both commands. Stand in for the CLI only once the host has
        # recorded the command it is about to run, so the test sees the actual options on each turn.
        engine = Runner(self.instance, self.skill)
        engine.settings['max_end_resumptions'] = 1
        switch = self.instance / 'control/CODEX_FAST'

        def scripted_turn(session, folder, command, state, provider):
            self.assertEqual(command, read_json(folder / 'launch.json')['command'])
            script = self.command(None, None, None, session)
            return run_turn(session, folder, dict(command, argv=script.argv), state, provider)

        for model, enabled in (('codex/gpt-6.1-sol', True), ('claude/opus', True), ('codex/gpt-6.1-sol', False)):
            with self.subTest(model=model, enabled=enabled):
                engine.settings['roles']['attempt'] = [{'model': model, 'effort': 'xhigh'}]
                key = engine.producer('attempt')
                with self.mock_launch(engine):
                    self.assertTrue(engine.dispatch(key))
                sid = engine.state['jobs'][key]['session']
                folder = engine.session_dir(sid)
                expected = read_json(folder / 'launch.json')['command']['argv']
                self.assertNotIn('--service-tier', expected)
                # The operator can change the switch after dispatch and before the host starts the CLI.
                if enabled:
                    switch.touch()
                else:
                    switch.unlink()
                claude = model.startswith('claude/')
                write_json(folder / 'work/ending-test.json', {'end_after': 1, 'claude_stream': claude})
                with patch('ending.run_turn', side_effect=scripted_turn):
                    self.assertEqual(session_host(folder), 0)
                state = read_json(folder / 'end-check.json')
                self.assertEqual((state['resumptions'], state['authorization']['basis']), (1, 'no_way_forward'))
                first = read_json(folder / 'launch.json')['command']['argv']
                resumed = read_json(folder / 'turns/0001/launch.json')['command']['argv']
                self.assertNotIn('--service-tier', resumed)
                if enabled and not claude:
                    self.assertEqual(first, [*expected[:-1], '--service-tier', 'fast', '-'])
                else:
                    self.assertEqual(first, expected)
                self.collected(engine, sid, folder)

    def test_worker_end_resumes_exact_conversation_and_preserves_context(self):
        for role in ('attempt', 'formalizer', 'explore', 'peer'):
            with self.subTest(role=role):
                engine, sid, directory = self.prepare(role=role, config={'end_after': 1})
                pack = (directory / 'pack.md').read_bytes()
                declaration_path = directory / 'declaration.json'
                declaration = declaration_path.read_bytes() if declaration_path.exists() else None
                with patch('ending.worker_command', side_effect=self.command) as resume:
                    session_host(directory)
                self.assertEqual(resume.call_count, 1)
                self.assertEqual(resume.call_args.kwargs['resume_id'], '01234567-89ab-cdef-0123-456789abcdef')
                state = read_json(directory / 'end-check.json')
                self.assertEqual(state['authorization']['source'], 'worker')
                self.assertEqual(state['authorization']['basis'], 'no_way_forward')
                self.assertEqual(state['resumptions'], 1)
                self.assertEqual(pack, (directory / 'pack.md').read_bytes())
                # The CLI of the first turn had the pack itself on its standard input: the pack is the first prompt
                # (context.assemble), and the host hands over pack.md as the runner wrote it.
                first = json.loads((directory / 'work/turns.jsonl').read_text().splitlines()[0])
                self.assertEqual(first['prompt'], pack.decode('utf-8'))
                self.assertEqual(declaration, declaration_path.read_bytes() if declaration_path.exists() else None)
                # The resumed turn was given the text of its role for a resumed turn and, as a role that ends on
                # a decision is, the ID of the request that its decision answers.
                prompt = (directory / 'turns/0001/prompt.txt').read_text(encoding='utf-8')
                self.assertIn(self.resume_text(role), prompt)
                if role == 'formalizer':
                    # The reminder must lead back to a procedure this conversation actually received.
                    guide = 'context/reference/lean.md'
                    heading = 'Which axioms does the instance allow now?'
                    self.assertIn(guide, prompt)
                    self.assertIn(heading, prompt)
                    self.assertIn(heading, (directory / guide).read_text(encoding='utf-8'))
                    self.assertIn(heading, first['prompt'])
                self.assertIn(read_json(directory / 'turns/0001/request.json')['id'], prompt)
                self.assertTrue((directory / 'turns/0001/turn-termination.json').is_file())
                # The resumed turn put the receipt of its own CLI in the place of the first turn's: the runner
                # and kill-session find the running CLI through the session's process.json.
                self.assertEqual(read_json(directory / 'process.json'),
                                 read_json(directory / 'turns/0001/process.json'))
                # Runner restart sees the same logical session, then collects it once.
                engine = Runner(self.instance, self.skill)
                s = engine.state['sessions'][sid]
                s.update(read_json(directory / 'exit.json'))
                s.update(host=None, cli=None)
                engine.finish(sid, s)
                engine.finish(sid, s)
                pipeline = engine.state['jobs'][s['job']]['pipeline']
                self.assertEqual(engine.state['pipelines'][pipeline]['stage'], 'review' if role == 'peer' else 'peer')
                if role == 'peer':
                    self.assertEqual((directory / 'candidate/report.md').read_text(), 'Research through turn 1.')
                    self.assertEqual(read_json(directory / 'candidate/change.json')['title'], 'Retained investigation')
                    # The end decision stays with its turn; it is not frozen into the candidate.
                    self.assertFalse((directory / 'candidate/end-decision.json').exists())
                    self.assertTrue((directory / 'turns/0001/submitted-end-decision.json').is_file())
                    self.assertEqual(len([j for j in engine.state['jobs'].values()
                                          if j['role'] == 'review' and j['pipeline'] == pipeline]), 1)
                self.assertEqual(len([j for j in engine.state['jobs'].values()
                                      if j['role'] == 'peer' and j['pipeline'] == pipeline]), 1)
                body = (directory / 'conversation.md').read_text(encoding='utf-8')
                self.assertIn('work from turn 0', body)
                self.assertIn('work from turn 1', body)
                self.assertEqual(len(s['retention']['streams']), 4)
                # Finish this role's pipeline so that the next role can take the root.
                engine.state['pipelines'][pipeline]['stage'] = 'done'
                engine.save()

    def test_a_review_whose_turn_ended_without_its_assessment_is_asked_in_the_same_conversation(self):
        # The first turn ends as a reviewer's does while the sub-reviewers it delegated to are still at work:
        # cleanly, and without an assessment. The second turn leaves one, and the decision to end.
        engine, sid, directory = self.prepare(role='review', config={'assess_at': 1, 'end_after': 1,
                                                                    'basis': 'task_completed'})
        with patch('ending.worker_command', side_effect=self.command) as resume:
            self.assertEqual(session_host(directory), 0)
        self.assertEqual(resume.call_count, 1)
        self.assertEqual(resume.call_args.kwargs['resume_id'], '01234567-89ab-cdef-0123-456789abcdef')
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['resumptions'], state['authorization']['source'], state['authorization']['basis']),
                         (1, 'worker', 'task_completed'))
        # The next turn was asked as the resumed turn of every role is: with the text of a review for a resumed
        # turn and the ID of the request that its decision answers. The first turn left no decision, so the host
        # made no check of its output, and nothing is reported of it.
        prompt = (directory / 'turns/0001/prompt.txt').read_text(encoding='utf-8')
        request = read_json(directory / 'turns/0001/request.json')
        self.assertIsNone(request['previous_error'])
        self.assertIn(self.resume_text('review'), prompt)
        self.assertIn(request['id'], prompt)
        # The decision ended the session once the output had passed the transport check.
        checked = read_json(directory / 'turns/0001/decision-check.json')
        self.assertEqual((checked['decision']['request_id'], checked['error']), (request['id'], None))
        # The runner collects that same session with its assessment; no second review takes the assignment.
        engine = Runner(self.instance, self.skill)
        _, job = self.collected(engine, sid, directory)
        self.assertEqual(job['status'], 'done')
        self.assertEqual(len([j for j in engine.state['jobs'].values() if j['role'] == 'review']), 1)

    def test_output_that_passes_the_check_does_not_end_a_review_or_an_organizer_that_has_not_decided(self):
        # The first turn leaves output that passes the transport check, and no turn leaves a decision. The host
        # ends nothing on the output: it asks after each turn, and ends the session at the limit of resumptions,
        # as it ends a peer there (test_output_limit_at_the_last_allowed_peer_turn_sends_its_candidate_to_review).
        for role in ('review', 'organizer'):
            with self.subTest(role=role):
                engine, sid, directory = self.prepare(maximum=1, role=role)
                with patch('ending.worker_command', side_effect=self.command) as resume:
                    self.assertEqual(session_host(directory), 0)
                self.assertEqual(resume.call_count, 1)
                state = read_json(directory / 'end-check.json')
                self.assertEqual((state['resumptions'], state['authorization']['source'],
                                  state['authorization']['basis']), (1, 'runner', 'resumption_limit'))
                self.assertIsNone(read_json(directory / 'turns/0001/request.json')['previous_error'])
                self.assertEqual(read_json(directory / 'turns/0001/decision-check.json'),
                                 {'decision': None, 'error': None})
                self.assertEqual(check_session(directory), [])
                if role == 'review':
                    # At that limit the runner puts the output to the transport check and takes what passes.
                    _, job = self.collected(engine, sid, directory)
                    self.assertEqual(job['status'], 'done')

    def test_a_decision_to_end_counts_only_once_the_output_passes_the_transport_check(self):
        # The session answers the request of its second turn with a decision to end while its output lacks the
        # file its role leaves. The host runs the transport check on the decision, does not end the session, and
        # tells the next turn what the check found, under a new request. The third turn leaves the output and
        # decides again, and the session ends on that decision. No new session takes the assignment.
        for role, config, missing in (('review', {'assess_at': 2}, 'assessment.json'),
                                      ('organizer', {'idle_at': [0, 1]}, 'organization.json'),
                                      ('peer', {'idle_at': [0, 1]}, 'change.json')):
            with self.subTest(role=role):
                engine, sid, directory = self.prepare(role=role, config={**config, 'end_after': 1,
                                                                        'basis': 'task_completed'})
                state = self.run_host(directory)
                self.assertEqual((state['resumptions'], state['authorization']['source'],
                                  state['authorization']['basis']), (2, 'worker', 'task_completed'))
                first, second = (read_json(directory / f'turns/{turn}/request.json') for turn in ('0001', '0002'))
                fault = second['previous_error']
                self.assertIsNone(first['previous_error'])
                self.assertTrue(fault.startswith(CHECK_FAULT.format(fault='Missing file in output/ — ' + missing)))
                self.assertNotEqual(first['id'], second['id'])
                self.assertIn(fault, (directory / 'turns/0002/prompt.txt').read_text(encoding='utf-8'))
                self.assertEqual(read_json(directory / 'turns/0001/decision-check.json'),
                                 {'decision': None, 'error': fault})
                self.assertIsNone(read_json(directory / 'turns/0002/decision-check.json')['error'])
                s, job = self.collected(engine, sid, directory)
                self.assertEqual((s['status'] == 'failed', job['retries']), (False, 0))

    def test_a_peer_whose_candidate_changed_after_it_was_prepared_is_told_so_and_ends_in_the_same_session(self):
        # The peer decided to end, and a file of its candidate was written after the candidate had been prepared.
        # The runner's transport check refuses such a candidate, and a new peer would take the task up. The host
        # makes that check when it reads the decision: the peer is told what the check found, prepares the
        # candidate again in the next turn and ends on its decision there, and its candidate goes to review.
        engine, sid, directory = self.prepare(role='peer', config={'end_after': 1, 'basis': 'task_completed'})

        def edited_after_preparation(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if Path(folder).name == '0001':
                (directory / 'output/report.md').write_text('Rewritten after the candidate was prepared.',
                                                            encoding='utf-8')
            return result

        with patch('ending.run_turn', side_effect=edited_after_preparation):
            state = self.run_host(directory)
        self.assertEqual((state['resumptions'], state['authorization']['source']), (2, 'worker'))
        self.assertEqual(read_json(directory / 'turns/0002/request.json')['previous_error'], CHECK_FAULT.format(
            fault='the candidate changed after it was prepared; run commands.prepare again'))
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['status'], job['status'], job['retries']), ('ended', 'done', 0))
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'review')
        self.assertEqual((directory / 'candidate/report.md').read_text(), 'Research through turn 2.')

    def test_a_peer_or_an_organizer_cannot_end_on_its_decision_before_its_examination(self):
        # The output is complete but for the report of the adversarial examination that the task needs. The
        # transport check asks for that report last, so the decision to end does not count, and the session is
        # told why. At the limit of resumptions the runner's check refuses the output for the same reason, and
        # a new session of the role takes the assignment.
        for role in ('peer', 'organizer'):
            with self.subTest(role=role):
                engine, sid, directory = self.prepare(maximum=1, role=role, config={
                    'unexamined': True, 'end_after': 1, 'basis': 'task_completed'})
                state = self.run_host(directory)
                self.assertEqual((state['resumptions'], state['authorization']['basis']), (1, 'resumption_limit'))
                self.assertEqual(read_json(directory / 'turns/0001/decision-check.json'),
                                 {'decision': None, 'error': CHECK_FAULT.format(fault=MANDATE_FAULT)})
                s, job = self.collected(engine, sid, directory)
                self.assertEqual((s['status'], job['status'], job['last_error']),
                                 ('failed', 'pending', MANDATE_FAULT))

    def test_an_organizer_ends_on_its_decision_and_can_hand_its_task_over(self):
        # The first turn omitted the organization. The resumed turn leaves it, with no change to the canon, and
        # the decision to end.
        _, _, folder = self.prepare(role='organizer', config={'idle_at': [0], 'end_after': 1,
                                                              'basis': 'task_completed'})
        state = self.run_host(folder)
        self.assertEqual((state['resumptions'], state['authorization']['source'], state['authorization']['basis']),
                         (1, 'worker', 'task_completed'))
        prompt = (folder / 'turns/0001/prompt.txt').read_text(encoding='utf-8')
        request = read_json(folder / 'turns/0001/request.json')
        self.assertIsNone(request['previous_error'])
        self.assertIn(self.resume_text('organizer'), prompt)
        self.assertIn(request['id'], prompt)
        self.assertEqual(read_json(folder / 'output/organization.json')['title'], 'A pass')
        self.assertEqual(read_json(folder / 'turns/0001/submitted-end-decision.json')['request_id'], request['id'])
        # The decision is a receipt of its turn and no part of the output that is published.
        self.assertFalse((folder / 'output/end-decision.json').exists())

        # An unfinished pass can instead answer the warning and leave the organization for its successor.
        _, _, folder = self.told(role='organizer', config={'idle_at': [0], 'context_at': [0],
                                                           'context_basis': 'handed_over'})
        state = self.run_host(folder)
        self.assertEqual((state['resumptions'], state['authorization']['basis']), (0, 'handed_over'))
        self.assertEqual(read_json(folder / 'submitted-end-decision.json')['request_id'], state['request']['id'])
        self.assertFalse((folder / 'output/organization.json').exists())

    def test_a_review_that_never_leaves_its_assessment_goes_to_a_new_session_at_the_limit(self):
        engine, sid, directory = self.prepare(maximum=1, role='review', config={'assess_at': 9})
        with patch('ending.worker_command', side_effect=self.command):
            self.assertEqual(session_host(directory), 0)
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['resumptions'], state['authorization']['basis']), (1, 'resumption_limit'))
        engine = Runner(self.instance, self.skill)
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['status'], job['status']), ('failed', 'pending'))
        self.assertIn('assessment.json', job['last_error'])
        # The review that takes its place is told why, and where what this one left is kept.
        self.assertEqual((job['task']['previous_error'], job['task']['previous_partial_sessions']),
                         (job['last_error'], [str(directory)]))

    def test_a_review_whose_candidate_changed_ends_on_its_decision_without_a_further_turn(self):
        # Restoring a candidate that changed after the review was assigned is the runner's work. When that is
        # the one finding of the transport check, it does not hold the review's decision to end back: the host
        # resumes no further turn for it, as it does for every other finding
        # (test_a_decision_to_end_counts_only_once_the_output_passes_the_transport_check), and the session ends
        # on its decision. What the runner then does with the candidate is tested in test_publication.
        candidate = self.root / 'candidate'
        candidate.mkdir()
        (candidate / 'report.md').write_text('The candidate as it stands now.', encoding='utf-8')
        _, _, directory = self.prepare(role='review', config={'assess_at': 9, 'end_after': 1}, task={
            'kind': 'candidate', 'candidate': str(candidate),
            'candidate_hashes': {'report.md': 'the hash fixed when the review was assigned'}})
        with patch('ending.worker_command', side_effect=self.command) as resume:
            self.assertEqual(session_host(directory), 0)
        # One resumed turn, in which the review was asked and decided; none after the check of that decision.
        self.assertEqual(resume.call_count, 1)
        self.assertEqual(check_session(directory), ['candidate changed after review assignment'])
        authorization = read_json(directory / 'end-check.json')['authorization']
        self.assertEqual((authorization['source'], authorization['basis'], authorization['resumptions']),
                         ('worker', 'no_way_forward', 1))
        self.assertIsNone(read_json(directory / 'turns/0001/decision-check.json')['error'])

    def test_guidance_edits_reach_next_turn_without_restarting_host(self):
        self.changes_guides = True  # this test rewrites two resume texts, so it works on its own copy of the guides
        _, _, directory = self.prepare(maximum=2, role='explore')
        guidance = self.skill / 'resume'
        original_common = (guidance / 'common.md').read_bytes()
        original_role = (guidance / 'explore.md').read_bytes()
        def update_after_turn(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if Path(folder) == directory:
                (guidance / 'common.md').write_bytes(original_common + b'\nCommon update between turns.\n')
            else:
                (guidance / 'explore.md').write_bytes(original_role + b'\nRole update between turns.\n')
            return result
        with patch('ending.run_turn', side_effect=update_after_turn):
            state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 2)
        first = directory / 'turns/0001'
        second = directory / 'turns/0002'
        self.assertIn('Common update between turns.', (first / 'prompt.txt').read_text(encoding='utf-8'))
        self.assertNotIn('Role update between turns.', (first / 'prompt.txt').read_text(encoding='utf-8'))
        self.assertIn('Role update between turns.', (second / 'prompt.txt').read_text(encoding='utf-8'))
        self.assertEqual((first / 'guidance/explore.md').read_bytes(), original_role)
        # The folder of a turn keeps every text its prompt was made from, the one on research among them.
        self.assertEqual((first / 'guidance/research.md').read_bytes(), (guidance / 'research.md').read_bytes())
        self.assertIn(b'Role update between turns.', (second / 'guidance/explore.md').read_bytes())

    def test_limit_authorizes_end_instead_of_waiting_or_resuming_indefinitely(self):
        _, _, directory = self.prepare(maximum=2)
        state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 2)
        self.assertEqual(state['authorization']['source'], 'runner')
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')
        self.assertTrue(state['authorization']['authorized'])
        self.assertEqual(len((directory / 'work/turns.jsonl').read_text().splitlines()), 3)

    def test_zero_limit_authorizes_initial_exit_without_native_id(self):
        _, _, directory = self.prepare(maximum=0, config={'omit_identity': True})
        state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 0)
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')

    def test_stale_decision_is_not_reused_and_can_be_corrected(self):
        _, _, directory = self.prepare(config={'end_after': 1, 'stale_at': 1})
        state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 2)
        self.assertEqual(state['authorization']['source'], 'worker')
        first = read_json(directory / 'turns/0001/request.json')
        second = read_json(directory / 'turns/0002/request.json')
        self.assertNotEqual(first['id'], second['id'])
        self.assertIn('another request', second['previous_error'])
        self.assertEqual(read_json(directory / 'turns/0001/submitted-end-decision.json')['request_id'], 'old-request')

    def test_rejected_decision_is_not_reported_again_after_a_continuing_turn(self):
        _, _, directory = self.prepare(config={'stale_at': 1})
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')
        self.assertIn('another request', read_json(directory / 'turns/0002/request.json')['previous_error'])
        # Turn 2 continued without a decision; the rejected file remains only in turn 1's receipts.
        self.assertIsNone(read_json(directory / 'turns/0003/request.json')['previous_error'])
        self.assertFalse((directory / 'output/end-decision.json').exists())
        self.assertEqual(read_json(directory / 'turns/0001/submitted-end-decision.json')['request_id'], 'old-request')

    def test_a_decision_written_before_any_request_is_set_aside_and_the_session_is_asked(self):
        # A decision counts only as the answer to a request (reference/retained-work.md). One written in the
        # first turn is taken out of output/ unchecked, and the session is resumed to be asked.
        _, _, directory = self.prepare(maximum=1, config={'decide_unasked': True, 'end_after': 1})
        state = self.run_host(directory)
        self.assertEqual((state['resumptions'], state['authorization']['source']), (1, 'worker'))
        self.assertEqual(read_json(directory / 'submitted-end-decision.json')['request_id'], 'no request yet')
        self.assertFalse((directory / 'decision-check.json').exists())
        self.assertIsNone(read_json(directory / 'turns/0001/request.json')['previous_error'])

    def test_malformed_decision_still_ends_at_configured_limit(self):
        _, _, directory = self.prepare(maximum=1, config={'malformed_at': 1})
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')
        self.assertIn('not valid JSON', read_json(directory / 'turns/0001/decision-check.json')['error'])

    def test_an_unpaired_surrogate_in_the_explanation_can_be_corrected_on_the_next_turn(self):
        _, _, directory = self.prepare(maximum=2, config={'end_after': 1})

        def turn(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if folder.name == '0001':
                path = directory / 'output/end-decision.json'
                path.write_text(json.dumps({**read_json(path), 'explanation': '\ud800'}), encoding='utf-8')
            return result

        with patch('ending.run_turn', side_effect=turn):
            state = self.run_host(directory)
        self.assertEqual((state['resumptions'], state['authorization']['source']), (2, 'worker'))
        self.assertIn('UTF-8', read_json(directory / 'turns/0002/request.json')['previous_error'])
        self.assertTrue((directory / 'turns/0001/submitted-end-decision.json').is_file())

    def test_availability_only_exit_skips_reconsideration(self):
        _, _, directory = self.prepare(config={'no_research': True})
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['basis'], 'no_research')
        self.assertEqual(state['resumptions'], 0)

    def test_a_rejected_no_research_outcome_is_reported_to_the_next_turn(self):
        # An attempt that described its work cannot close through no_research (reference/retained-work.md).
        # The host resumes it and names the reason, as the transport check would. The second turn leaves the
        # same outcome and a decision that answers another request, and the third turn is told both problems.
        _, _, directory = self.prepare(maximum=2, config={'no_research': True, 'stale_at': 1})
        self.assertTrue(describe(directory, 'Small.root')['described'])
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')
        rejection = read_json(directory / 'turns/0001/request.json')['previous_error']
        self.assertIn('already has a work description. You cannot use no_research', rejection)
        self.assertIn('Omit disposition and availability from output/outcome.json.', rejection)
        self.assertIn('Keep output/report.md up to date for the peer', rejection)
        told = read_json(directory / 'turns/0002/request.json')['previous_error']
        # The next turn receives the full rejection followed by a separate decision error.
        self.assertEqual(told, rejection + ' End decision check: End decision belongs to another request.')

    def test_a_defect_of_the_program_met_while_an_opt_out_is_read_ends_the_host_and_is_not_told_to_the_session(self):
        # What a session wrote wrongly in outcome.json fails with a ValueError, and a file that cannot be read
        # with an OSError; the next turn is told either, as in the test above. A KeyError comes from the program's
        # own code, and no file of a session causes it. The host ends with it and resumes nothing, and the runner
        # collects the session as one whose host was lost
        # (test_host_loss_is_recorded_as_interruption_and_the_task_goes_on_in_a_new_session).
        _, _, directory = self.prepare(maximum=1)
        with patch('ending.no_research_outcome', side_effect=KeyError('work')), \
                patch('ending.worker_command', side_effect=self.command) as resume, self.assertRaises(KeyError):
            session_host(directory)
        resume.assert_not_called()
        self.assertIsNone(read_json(directory / 'end-check.json')['authorization'])
        self.assertFalse((directory / 'exit.json').exists())

    def test_refusal_is_interruption_not_worker_authorization(self):
        # The refusal in the turn's stream ends the session, whatever exit code the CLI gave the refused turn:
        # the host starts no further turn against a provider that has just refused one.
        for code in (1, 0):
            with self.subTest(exit_code=code):
                engine, sid, directory = self.prepare(config={'refuse_at': 1, 'refuse_exit': code})
                state = self.run_host(directory)
                self.assertEqual((state['authorization']['basis'], state['resumptions']), ('interrupted', 1))
                receipt = read_json(directory / 'turns/0001/turn-termination.json')
                self.assertEqual(receipt['refusal']['reason'], 'usage_limit')
                self.assertEqual(read_json(directory / 'exit.json')['exit_code'], code)
                self.assertEqual(len((directory / 'work/turns.jsonl').read_text().splitlines()), 2)
                pipeline = engine.state['jobs'][engine.state['sessions'][sid]['job']]['pipeline']
                engine.state['pipelines'][pipeline]['stage'] = 'done'
                engine.save()

    def prepare_claude(self, maximum=3, role='attempt', config=None):
        engine, sid, directory = self.prepare(maximum, role, {'claude_stream': True, **(config or {})})
        policy = read_json(directory / 'launch.json')['end_check']
        for record in (policy, engine.state['sessions'][sid]):
            self.assertEqual((record['provider'], record['model']), ('claude', 'claude/opus'))
        return engine, sid, directory

    def test_a_claude_usage_limit_survives_collection(self):
        engine, sid, directory = self.prepare_claude(config={'refuse_at': 1})
        self.assertEqual(self.run_host(directory)['authorization']['basis'], 'interrupted')
        session, _ = self.collected(engine, sid, directory)
        self.assertEqual(session['refusal']['key'], 'provider:claude')
        self.assertEqual(engine.state['blocks']['provider:claude']['reason'], 'usage_limit')

    def test_output_limit_resumes_same_conversation_with_the_reason(self):
        _, _, directory = self.prepare_claude(config={'output_limit_at': [0], 'end_after': 1})
        state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 1)
        self.assertEqual(state['authorization']['source'], 'worker')
        self.assertEqual(state['authorization']['basis'], 'no_way_forward')
        self.assertEqual(read_json(directory / 'turn-termination.json')['result']['exit_code'], 1)
        request = read_json(directory / 'turns/0001/request.json')
        self.assertIn('exceeded the output-token limit', request['previous_error'])
        self.assertIn('exceeded the 64000 output token maximum', request['previous_error'])
        self.assertIn(request['previous_error'], (directory / 'turns/0001/prompt.txt').read_text(encoding='utf-8'))
        # The resumption continues the conversation the failed turn announced.
        self.assertEqual(state['conversation_id'], '01234567-89ab-cdef-0123-456789abcdef')

    def test_a_saved_no_research_outcome_precedes_a_decision_after_the_output_limit(self):
        for remove in (False, True):
            with self.subTest(remove=remove):
                engine, sid, directory = self.prepare_claude(config={'no_research': True})
                write_json(directory / 'work/ending-test.json',
                           {'claude_stream': True, 'output_limit_at': [0], 'idle_at': [0, 1],
                            'context_at': [1], 'context_basis': 'handed_over'})
                path = directory / 'output/outcome.json'

                def turn(session, folder, command, state, provider):
                    result = run_turn(session, folder, command, state, provider)
                    if Path(folder) == directory:
                        write_json(path, {'disposition': 'no_research'})
                    elif remove:
                        path.unlink()
                    return result

                with patch('ending.run_turn', side_effect=turn):
                    state = self.run_host(directory)
                self.assertEqual(state['resumptions'], 1)
                self.assertEqual(state['authorization']['basis'], 'handed_over' if remove else 'no_research')
                decision = read_json(directory / 'turns/0001/submitted-end-decision.json')
                self.assertEqual(decision['basis'], 'handed_over')
                self.assertEqual(decision['request_id'], state['request']['id'])
                _, job = self.collected(engine, sid, directory)
                self.assertEqual(job['status'], 'pending' if remove else 'done')

    def test_output_limit_during_reconsideration_keeps_decision_error_and_counts_resumption(self):
        _, _, directory = self.prepare_claude(config={'output_limit_at': [1], 'end_after': 2})

        def decided_before_the_limit(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if Path(folder).name == '0001':
                # What the session had written in the turn that then reached the limit: a decision nobody can read.
                (directory / 'output/end-decision.json').write_text('{broken', encoding='utf-8')
            return result

        with patch('ending.run_turn', side_effect=decided_before_the_limit):
            state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 2)
        self.assertEqual(state['authorization']['basis'], 'no_way_forward')
        self.assertIsNone(read_json(directory / 'turns/0001/request.json')['previous_error'])
        told = read_json(directory / 'turns/0002/request.json')['previous_error']
        self.assertIn('output-token limit', told)
        self.assertIn('End decision check: ', told)
        self.assertIn('not valid JSON', told)

    def test_output_limit_at_the_last_allowed_turn_ends_the_session_with_the_reason_and_sends_its_work_to_a_peer(self):
        engine, sid, directory = self.prepare_claude(maximum=1, config={'output_limit_at': [0, 1]})
        state = self.run_host(directory)
        self.assertEqual(state['resumptions'], 1)
        self.assertEqual(state['authorization']['source'], 'runner')
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')
        self.assertIn('output-token limit', state['authorization']['explanation'])
        # The producer's retained work still reaches peer even though its last CLI exit failed.
        s = engine.state['sessions'][sid]
        s.update(read_json(directory / 'exit.json'))
        s.update(host=None, cli=None)
        self.assertEqual(s['exit_code'], 1)
        engine.finish(sid, s)
        self.assertEqual(s['status'], 'ended')
        self.assertEqual(engine.state['pipelines'][engine.state['jobs'][s['job']]['pipeline']]['stage'], 'peer')

    def test_output_limit_at_the_last_allowed_peer_turn_sends_its_candidate_to_review(self):
        engine, sid, directory = self.prepare_claude(maximum=1, role='peer', config={'output_limit_at': [0, 1]})
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['basis'], 'resumption_limit')
        s = engine.state['sessions'][sid]
        s.update(read_json(directory / 'exit.json'))
        s.update(host=None, cli=None)
        self.assertEqual(s['exit_code'], 1)
        engine.finish(sid, s)
        # The host's own end authorization is not an interruption: the candidate is frozen for
        # review instead of the stage being handed to a replacement peer.
        pipeline = engine.state['jobs'][s['job']]['pipeline']
        self.assertEqual(s['status'], 'ended')
        self.assertEqual(engine.state['pipelines'][pipeline]['stage'], 'review')
        self.assertTrue(read_json(directory / 'candidate/prepared.json')['ok'])
        self.assertEqual(read_json(directory / 'candidate/change.json')['title'], 'Retained investigation')

    def test_a_review_whose_turn_ended_at_the_output_limit_is_told_the_reason_and_asked(self):
        # A review runs on Claude by default, where one response can reach the output-token cap. Its turn then
        # ends with a failed exit and without an assessment. The host resumes the same conversation, tells it
        # why the turn ended and asks whether it has finished, as it does a producing session and a peer
        # (test_output_limit_resumes_same_conversation_with_the_reason). The turn left no decision, so no check
        # of its output was made. The review ends on the decision of the resumed turn.
        _, _, directory = self.prepare_claude(role='review', config={'output_limit_at': [0], 'assess_at': 1,
                                                                     'end_after': 1, 'basis': 'task_completed'})
        state = self.run_host(directory)
        self.assertEqual(read_json(directory / 'turn-termination.json')['result']['exit_code'], 1)
        self.assertEqual((state['resumptions'], state['authorization']['source'], state['authorization']['basis']),
                         (1, 'worker', 'task_completed'))
        told = read_json(directory / 'turns/0001/request.json')['previous_error']
        self.assertIn('exceeded the output-token limit', told)
        self.assertNotIn('assessment.json', told)
        self.assertNotIn('End decision check', told)

    def test_output_limit_is_resumable_only_for_the_claude_stream(self):
        _, _, directory = self.prepare(config={'output_limit_at': [0]})
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['basis'], 'interrupted')
        self.assertEqual(state['resumptions'], 0)

    def test_failed_turn_is_interruption_not_worker_authorization(self):
        _, _, directory = self.prepare(config={'fail_at': 1})
        state = self.run_host(directory)
        self.assertEqual(state['authorization']['source'], 'runner')
        self.assertEqual(state['authorization']['basis'], 'interrupted')
        self.assertEqual(state['resumptions'], 1)
        receipt = read_json(directory / 'turns/0001/turn-termination.json')
        self.assertEqual(receipt['result']['exit_code'], 2)
        self.assertIsNone(receipt['refusal'])

    def test_a_decision_written_before_the_turn_failed_or_was_refused_ends_the_session_on_it(self):
        # The session answered the request of its resumed turn, and a request after its answer failed or was
        # refused, as the request for the closing words of a turn can be. That request took nothing from its
        # files, so the session ends on its answer, as at the limit of the window
        # (test_a_decision_written_before_the_turn_met_the_limit_of_the_window_ends_the_session): its work goes to
        # a peer, and no session of the role is launched to continue the task. Only the moment of the write is
        # arranged, once the CLI of the turn has ended; the turn fails or is refused as in operation.
        for config in ({'fail_at': 1}, {'refuse_at': 1}):
            with self.subTest(config=config):
                engine, sid, directory = self.prepare(config=config)

                def answered_before_the_end(session, folder, command, state, provider):
                    result = run_turn(session, folder, command, state, provider)
                    if Path(folder).name == '0001':
                        write_json(directory / 'output/end-decision.json', {
                            'request_id': state['request']['id'], 'decision': 'end', 'basis': 'no_way_forward',
                            'explanation': 'Every approach in reach was tried, and where each stopped is recorded.'})
                    return result

                with patch('ending.run_turn', side_effect=answered_before_the_end):
                    state = self.run_host(directory)
                self.assertEqual((state['authorization']['source'], state['authorization']['basis'],
                                  state['resumptions']), ('worker', 'no_way_forward', 1))
                s, job = self.collected(engine, sid, directory)
                self.assertNotIn(s['exit_code'], (0, None))
                self.assertEqual((s['status'], job['status']), ('ended', 'done'))
                self.assertNotIn('continues', job['task'])
                pipeline = engine.state['pipelines'][job['pipeline']]
                self.assertEqual(pipeline['stage'], 'peer')
                pipeline['stage'] = 'done'
                engine.save()

    # The outcome of a normal ending (reference/retained-work.md). It names the report that the scripted CLI
    # writes in every turn in which it writes at all.
    FINISHED = {'summary': 'What the session established.', 'report': 'report.md', 'remaining': []}

    def cut_off_producer(self, config, outcome, turn=1, *, claude=False, basis='interrupted'):
        """A producer that wrote `outcome` as output/outcome.json at the end of its first turn, where one is
        given, and whose resumed turn `turn` the host then recorded as ended on `basis`, as `config` has the
        scripted CLI end it: (session, job, pipeline, runner, folder) once the runner has collected it. With
        `claude` the session is one on Claude that receives messages, as the runner launches one (told)."""
        engine, sid, directory = self.told(config=config) if claude else self.prepare(config=config)

        def left_the_outcome(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if Path(folder) == directory and outcome is not None:
                write_json(directory / 'output/outcome.json', outcome)
                # Where the session then ends another whole turn, the runner compares the time of this file
                # with the start of that turn, which the host takes from time.time. On Windows that clock
                # moves in steps of up to 16 ms, so that turn is kept from starting within such a step of this
                # write.
                time.sleep(.05)
            return result

        with patch('ending.run_turn', side_effect=left_the_outcome):
            state = self.run_host(directory)
        self.assertEqual((state['authorization']['basis'], state['resumptions'], state['request']['round']),
                         (basis, turn, turn))
        s, job = self.collected(engine, sid, directory)
        return s, job, engine.state['pipelines'][job['pipeline']], engine, directory

    def assert_continued(self, cut_off):
        """The task of the session that was cut off goes on in a new session of its role, and nothing went to a
        peer. `cut_off` is what cut_off_producer returned."""
        s, job, pipeline, engine, directory = cut_off
        self.assertEqual((s['status'], job['status'], pipeline['stage']), ('failed', 'pending', 'producing'))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertNotIn(pipeline['id'] + ':peer', engine.state['jobs'])

    def test_a_producer_cut_off_after_it_had_finished_sends_its_work_to_a_peer(self):
        # The first turn ended cleanly, and the session wrote the outcome of a normal ending in it, beside its
        # report. The turn in which it was to judge its ending again failed or was refused before the session
        # had written anything under output/. The host records an interruption, and the work goes to a peer
        # all the same: no further session of the role is launched on the task, and no failure is counted. The
        # refused turn comes last: the block it leaves on the provider holds back a later dispatch.
        for config in ({'fail_at': 1, 'idle_at': [1]}, {'refuse_at': 1, 'idle_at': [1]}):
            with self.subTest(config=config):
                s, job, pipeline, engine, directory = self.cut_off_producer(config, self.FINISHED)
                self.assertEqual((s['status'], job['status'], pipeline['stage']), ('ended', 'done', 'peer'))
                self.assertEqual((job['retries'], 'continues' in job['task'], 'reason' in s), (0, False, False))
                self.assertEqual(engine.state['jobs'][pipeline['id'] + ':peer']['task']['source'], str(directory))
                # The record still says what the host saw, and a refusal keeps its block on the provider.
                self.assertEqual(s['end_check']['authorization']['basis'], 'interrupted')
                if 'refuse_at' in config:
                    self.assertEqual(s['refusal']['reason'], 'usage_limit')
                    self.assertEqual(engine.state['blocks']['provider:codex']['reason'], 'usage_limit')
                pipeline['stage'] = 'done'
                engine.save()

    def test_a_producer_that_had_finished_and_whose_host_is_then_lost_sends_its_work_to_a_peer(self):
        # The first turn ended cleanly with the outcome of a normal ending, and the host recorded the request of
        # the turn in which the session judges its ending again. A host that is then lost, as every host is when
        # the machine goes down, writes no exit.json: while it waits to start that turn, or once it has begun the
        # turn. Nothing under output/ was written after the request, so the work goes to a peer, as the candidate
        # of a peer whose host is lost at these points goes to review
        # (test_a_peer_whose_host_is_lost_after_its_first_turn_sends_the_candidate_it_had_prepared_to_review).
        # The host is lost here by an error that leaves it at the point named, in the second case before the CLI
        # of the resumed turn is started.
        from ending import wait_to_resume

        def lost(*args):
            raise RuntimeError('the host is lost')

        for point in ('wait', 'resumed turn'):
            with self.subTest(point=point):
                engine, sid, directory = self.prepare()

                def turn(session, folder, command, state, provider):
                    if Path(folder) != directory:
                        lost()
                    result = run_turn(session, folder, command, state, provider)
                    write_json(directory / 'output/outcome.json', self.FINISHED)
                    return result

                with patch('ending.worker_command', side_effect=self.command), \
                        patch('ending.run_turn', side_effect=turn), \
                        patch('ending.wait_to_resume', side_effect=lost if point == 'wait' else wait_to_resume), \
                        self.assertRaisesRegex(RuntimeError, 'the host is lost'):
                    session_host(directory)
                self.assertFalse((directory / 'exit.json').exists())
                s = engine.state['sessions'][sid]
                s.update(host=None, cli=None)
                engine.finish(sid, s)
                job = engine.state['jobs'][s['job']]
                pipeline = engine.state['pipelines'][job['pipeline']]
                self.assertEqual((s['end_check']['authorization']['basis'], s['end_check']['request']['round']),
                                 ('interrupted', 1))
                self.assertEqual((s['status'], job['status'], pipeline['stage']), ('ended', 'done', 'peer'))
                self.assertEqual(engine.state['jobs'][pipeline['id'] + ':peer']['task']['source'], str(directory))
                pipeline['stage'] = 'done'
                engine.save()

    def test_a_producer_that_wrote_in_its_output_in_the_resumed_turn_and_was_cut_off_is_continued(self):
        # The session had ended its first turn with the outcome of a normal ending. Asked to judge that ending
        # again, it took the work up: the scripted CLI writes the report anew in the resumed turn, and the turn
        # then fails. What stands under output/ is no longer what the session ended a turn on, so the session
        # was cut off like any other, and its task goes on in a new session of the role.
        self.assert_continued(self.cut_off_producer({'fail_at': 1}, self.FINISHED))

    def test_a_producer_that_removed_a_file_of_its_output_in_the_resumed_turn_and_was_cut_off_is_continued(self):
        # As in the test above, the session took its results up again in the resumed turn, here by removing a file
        # that it had left under output/. No file there carries a later time than the request; the folder does.
        engine, sid, directory = self.prepare(config={'fail_at': 1, 'idle_at': [1]})

        def turn(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if Path(folder) == directory:
                write_json(directory / 'output/outcome.json', self.FINISHED)
                (directory / 'output/notes.md').write_text('A note of the first turn.', encoding='utf-8')
            else:
                (directory / 'output/notes.md').unlink()
            return result

        with patch('ending.run_turn', side_effect=turn):
            self.assertEqual(self.run_host(directory)['authorization']['basis'], 'interrupted')
        s, job = self.collected(engine, sid, directory)
        self.assert_continued((s, job, engine.state['pipelines'][job['pipeline']], engine, directory))

    def test_a_producer_cut_off_in_its_resumed_turn_without_an_outcome_is_continued_by_a_new_session(self):
        # The resumed turn was cut off before the session wrote anything under output/, and no outcome of a
        # normal ending stands there: the session had ended a turn without saying that it was finishing. It was
        # cut off like any other, and its task goes on in a new session of the role from its files.
        self.assert_continued(self.cut_off_producer({'fail_at': 1, 'idle_at': [1]}, None))

    def test_a_producer_cut_off_in_its_resumed_turn_with_an_outcome_that_names_no_report_is_continued(self):
        # The outcome names a report that is not in the output, so it is not the outcome of a normal ending.
        self.assert_continued(self.cut_off_producer(
            {'fail_at': 1, 'idle_at': [1]}, {'summary': 'What the session established.', 'report': 'missing.md'}))

    def test_a_producer_cut_off_in_its_resumed_turn_with_an_outcome_whose_report_is_outside_output_is_continued(self):
        # The outcome names a file that is there, the pack in the session folder, and not a report under output/.
        self.assert_continued(self.cut_off_producer(
            {'fail_at': 1, 'idle_at': [1]}, {'summary': 'What the session established.', 'report': '../pack.md'}))

    def test_a_producer_cut_off_in_its_resumed_turn_with_an_outcome_of_no_research_is_continued(self):
        # The session described its work and wrote the outcome of a session that undertook no research. The
        # host does not accept that outcome and resumes the session to say so, and the resumed turn was cut off
        # before the session wrote anything. Such an outcome is not that of a normal ending, so the task goes on
        # in a new session of the role.
        self.assert_continued(self.cut_off_producer({'fail_at': 1, 'idle_at': [1]}, {'disposition': 'no_research'}))

    def test_a_producer_that_was_sent_the_message_about_its_conversation_is_continued_when_it_is_cut_off(self):
        # In its first turn the session reached the size at which the host sends its message that the
        # conversation is nearly full, and it ended that turn with the outcome of a normal ending and without
        # answering the message. The request of the resumed turn is then the one of the message, which offers a
        # hand-over, and the resumed turn was cut off before the session wrote anything. The task goes on in a
        # new session of the role.
        cut_off = self.cut_off_producer({'context_at': [0], 'fail_at': 1, 'idle_at': [1]}, self.FINISHED,
                                        claude=True)
        self.assertIn('context', cut_off[0]['end_check']['request'])
        self.assert_continued(cut_off)

    def test_a_producer_whose_turn_before_ended_at_the_output_limit_is_continued_when_it_is_cut_off(self):
        # The outcome stands in the output, and the resumed turn was cut off before the session wrote anything.
        # But the turn before it was not ended by the session: one response reached the output-token cap and
        # was discarded, and the host resumes such a turn as well. What that response was producing is lost, so
        # the session had not finished, and its task goes on in a new session of the role.
        self.assert_continued(self.cut_off_producer({'output_limit_at': [0], 'fail_at': 1, 'idle_at': [1]},
                                                     self.FINISHED, claude=True))

    def test_a_producer_whose_outcome_is_older_than_the_last_turn_it_ended_is_continued_when_it_is_cut_off(self):
        # The session wrote its outcome in the first turn. In the second it went on with the work, wrote its
        # report anew and ended the turn without a decision and without a new outcome. The third turn was cut
        # off before the session wrote anything. Nothing under output/ has changed since the session last ended
        # a turn, but it did not end that turn with the outcome of a normal ending: the outcome that stands
        # there is that of the first turn and says nothing of the second. The task goes on in a new session.
        self.assert_continued(self.cut_off_producer({'fail_at': 2, 'idle_at': [2]}, self.FINISHED, turn=2))

    def test_a_producer_whose_resumed_turn_ran_in_another_conversation_is_continued_although_it_had_finished(self):
        # The resumed turn returned another conversation identity, which the host records as resume_unavailable
        # and not as an interruption. The session had ended its first turn with the outcome of a normal ending
        # and wrote nothing in the resumed turn, and its task goes on in a new session all the same, as after
        # every resumption that could not be made (operator/recovery.md).
        self.assert_continued(self.cut_off_producer({'change_identity_at': 1, 'idle_at': [1]}, self.FINISHED,
                                                     basis='resume_unavailable'))

    def cut_off_successor(self, outcome):
        """A producer that continues a task and was cut off in its resumed turn before it wrote anything under
        output/: (session, job, pipeline, runner, the folder of the session before it, its own folder) once the
        runner has collected it. The session before it left the outcome FINISHED and handed the task over. The
        session itself ended its first turn with its report and with `outcome` as output/outcome.json, a file
        made in that turn."""
        engine, sid, directory = self.told(config={'context_at': [0], 'context_basis': 'handed_over'})
        self.assertEqual(self.run_host(directory)['authorization']['basis'], 'handed_over')
        write_json(directory / 'output/outcome.json', self.FINISHED)
        s, job = self.collected(engine, sid, directory)
        self.relaunch(engine, engine.dispatch_pending)
        second = job['session']
        successor = engine.session_dir(second)
        self.assertEqual(read_json(successor / 'input.json')['task']['continues'], [str(directory)])
        launch = read_json(successor / 'launch.json')
        launch['command']['cwd'] = str(successor)
        write_json(successor / 'launch.json', launch)
        write_json(successor / 'work/ending-test.json', {'claude_stream': True, 'fail_at': 1, 'idle_at': [1]})

        def left_the_outcome(session, folder, command, state, provider):
            result = run_turn(session, folder, command, state, provider)
            if Path(folder) == successor:
                write_json(successor / 'output/outcome.json', outcome)
            return result

        with patch('ending.run_turn', side_effect=left_the_outcome):
            state = self.run_host(successor)
        self.assertEqual((state['authorization']['basis'], state['request']['round']), ('interrupted', 1))
        s, job = self.collected(engine, second, successor)
        return s, job, engine.state['pipelines'][job['pipeline']], engine, directory, successor

    def test_a_producer_whose_outcome_is_the_one_carried_over_from_the_session_before_it_is_continued(self):
        # A session that continues a task carries over the output/ of the session before it
        # (reference/taking-over.md), the outcome of that session with it, and the copy is a file made in the
        # new session's first turn. The session ended that turn without an outcome of its own, and the resumed
        # turn was cut off before it wrote anything. The outcome that stands there says what the earlier session
        # established and nothing of this one, so the session had not finished: the task goes on in a new
        # session of the role, and nothing goes to a peer.
        s, job, pipeline, engine, directory, successor = self.cut_off_successor(self.FINISHED)
        self.assertEqual((s['status'], job['status'], pipeline['stage']), ('failed', 'pending', 'producing'))
        self.assertEqual(job['task']['continues'], [str(directory), str(successor)])
        self.assertNotIn(pipeline['id'] + ':peer', engine.state['jobs'])

    def test_a_producer_that_continues_a_task_and_had_finished_with_its_own_outcome_sends_its_work_to_a_peer(self):
        # As in the test above, but the outcome that the session left at the end of its first turn is its own
        # and says something else than the one of the session before it. The session had finished, and its
        # work goes to a peer.
        s, job, pipeline, engine, directory, successor = self.cut_off_successor(
            {**self.FINISHED, 'summary': 'What the second session established.'})
        self.assertEqual((s['status'], job['status'], pipeline['stage']), ('ended', 'done', 'peer'))
        self.assertEqual(engine.state['jobs'][pipeline['id'] + ':peer']['task']['source'], str(successor))

    def test_only_a_complete_decision_on_the_two_ending_bases_authorizes_a_worker_end(self):
        # reference/retained-work.md asks for exactly four fields, one of the two bases and an explanation
        # of the grounds; any other decision is rejected and the session continues to the limit.
        cases = (({'basis': 'task_completed'}, 'task_completed', None),
                 ({'basis': 'partial_result'}, 'resumption_limit', 'task_completed or no_way_forward'),
                 # The basis that hands a task over answers only the request of the host's message.
                 ({'basis': 'handed_over'}, 'resumption_limit', 'task_completed or no_way_forward.'),
                 ({'explanation': ' '}, 'resumption_limit', 'nonempty explanation'),
                 ({'extra_fields': {'confidence': 'high'}}, 'resumption_limit',
                  'request_id, decision, basis and explanation'))
        for decision, expected, error in cases:
            with self.subTest(decision=decision):
                engine, sid, directory = self.prepare(maximum=1, config={'end_after': 1, **decision})
                state = self.run_host(directory)
                self.assertEqual(state['authorization']['basis'], expected)
                found = read_json(directory / 'turns/0001/decision-check.json')['error']
                if error is None:
                    self.assertIsNone(found)
                else:
                    self.assertIn(error, found)
                pipeline = engine.state['jobs'][engine.state['sessions'][sid]['job']]['pipeline']
                engine.state['pipelines'][pipeline]['stage'] = 'done'
                engine.save()

    def test_a_different_conversation_cannot_finish_the_investigation(self):
        for failure in (False, True):
            with self.subTest(failure=failure):
                engine, sid, directory = self.prepare(config={'no_research': True})
                write_json(directory / 'work/ending-test.json',
                           {'change_identity_at': 1, 'idle_at': [0, 1], 'fail_at': 1 if failure else None})

                def turn(session, folder, command, state, provider):
                    result = run_turn(session, folder, command, state, provider)
                    if folder != directory:
                        if failure:
                            write_json(directory / 'output/end-decision.json', {
                                'request_id': state['request']['id'], 'decision': 'end',
                                'basis': 'task_completed', 'explanation': 'Finished.'})
                        else:
                            write_json(directory / 'output/outcome.json', {'disposition': 'no_research'})
                    return result

                with patch('ending.run_turn', side_effect=turn):
                    state = self.run_host(directory)
                self.assertEqual(state['authorization']['basis'], 'resume_unavailable')
                _, job = self.collected(engine, sid, directory)
                self.assertEqual(job['task']['continues'], [str(directory)])
                engine.state['pipelines'][job['pipeline']]['stage'] = 'done'
                engine.save()

    def test_a_different_conversation_cannot_supply_a_review_assessment(self):
        engine, sid, folder = self.prepare(role='review', config={'assess_at': 1, 'change_identity_at': 1})
        state = self.run_host(folder)
        self.assertEqual(state['authorization']['basis'], 'resume_unavailable')
        self.assertTrue((folder / 'output/assessment.json').is_file())
        s, job = self.collected(engine, sid, folder)
        self.assertEqual((s['status'], job['status']), ('failed', 'pending'))
        self.assertIn('different conversation identity', job['task']['previous_error'])
        self.assertEqual(job['task']['previous_partial_sessions'], [str(folder)])
        self.assertEqual(engine.state['publish_queue'], [])
        self.assertIsNone(engine.state['publication'])

    def test_missing_or_changed_identity_does_not_start_a_fresh_conversation(self):
        for config in ({'omit_identity': True}, {'change_identity_at': 1, 'end_after': 1}):
            engine, sid, directory = self.prepare(config=config)
            state = self.run_host(directory)
            self.assertEqual(state['authorization']['basis'], 'resume_unavailable')
            pipeline = engine.state['jobs'][engine.state['sessions'][sid]['job']]['pipeline']
            engine.state['pipelines'][pipeline]['stage'] = 'done'
            engine.save()

    def test_cancellation_during_command_preparation_starts_no_resumed_turn(self):
        _, _, directory = self.prepare(maximum=1)

        def cancel(*args, **kwargs):
            (directory / 'CANCEL').touch()
            return self.command(*args, **kwargs)

        with patch('ending.worker_command', side_effect=cancel):
            self.assertEqual(session_host(directory), 0)
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['resumptions'], state['authorization']['basis']), (0, 'interrupted'))
        self.assertFalse((directory / 'turns').exists())

    def test_stop_holds_same_host_and_scope_until_resumed(self):
        engine, sid, directory = self.prepare(maximum=1)
        stop = self.instance / 'control/STOP'
        stop.touch()
        result = []
        with patch('ending.worker_command', side_effect=self.command):
            thread = threading.Thread(target=lambda: result.append(session_host(directory)), daemon=True)
            thread.start()
            try:
                self.assertEqual(self.waiting(directory, 'waiting_dispatch')['resumptions'], 0)
                self.assertTrue(thread.is_alive())
                self.assertTrue(session_live(engine.state, sid))
                self.assertEqual(board(self.instance)[0]['stage'], 'producing')
                restarted = Runner(self.instance, self.skill)
                restarted.collect()
                self.assertEqual(len(restarted.active()), 1)
                # The runner's state carries the record of a host that still holds its session, and `status`
                # returns that state: the wait behind the stop and the count of resumed turns show there
                # (operator/recovery.md).
                self.assertEqual(read_json(restarted.state_path)['sessions'][sid]['end_check']['status'],
                                 'waiting_dispatch')
                self.assertFalse(any(j['role'] == 'peer' for j in restarted.state['jobs'].values()))
                stop.unlink()
                thread.join(10)
                self.assertFalse(thread.is_alive())
                self.assertEqual(result, [0])
            finally:
                (directory / 'CANCEL').touch()
                thread.join(10)

    def test_kill_session_ends_a_running_turn_and_retained_work_reaches_peer(self):
        # kill-session while a CLI turn is still running: the command terminates the identified CLI,
        # the host records an interruption without launching another turn, and the producer's
        # retained work goes to peer (reference/operations.md, Commands).
        engine, sid, directory = self.prepare(config={'hold_at': 0})
        errors = []
        def run():
            try:
                session_host(directory)
            except Exception as exc:
                errors.append(exc)
        with patch('ending.worker_command', side_effect=self.command):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline and not (
                        (directory / 'work/holding').exists() and (directory / 'process.json').exists()):
                    time.sleep(.05)
                cli = read_json(directory / 'process.json')['process']
                self.assertTrue(alive(cli))
                import io
                with patch('sys.stdout', new=io.StringIO()):
                    self.assertEqual(main(['kill-session', str(self.instance), sid]), 0)
                # The command left the cancellation in the session's folder. That file is what sends the work to
                # a peer below: without it the task of a session that was cut off goes on in a new session.
                self.assertTrue((directory / 'CANCEL').exists())
                thread.join(10)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors, [])
            finally:
                (directory / 'CANCEL').touch()
                thread.join(10)
        self.assertFalse(alive(cli))
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['authorization']['basis'], state['resumptions']), ('interrupted', 0))
        self.assertEqual(len((directory / 'work/turns.jsonl').read_text().splitlines()), 1)
        s = engine.state['sessions'][sid]
        s.update(read_json(directory / 'exit.json'))
        self.assertNotIn(s['exit_code'], (0, None))
        s.update(host=None, cli=None)
        engine.finish(sid, s)
        # A cancellation is the operator's decision: the work goes to a peer as it stands, and the task is not
        # given to a new session of the role.
        job = engine.state['jobs'][s['job']]
        self.assertEqual((s['status'], job['status']), ('ended', 'done'))
        self.assertNotIn('continues', job['task'])
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'peer')
        self.assertEqual(engine.state['jobs'][job['pipeline'] + ':peer']['task']['source'], str(directory))

    def test_cancelled_peer_resumption_gets_a_replacement_instead_of_review(self):
        engine, sid, directory = self.prepare(role='peer')
        (self.instance / 'control/STOP').touch()
        with patch('ending.worker_command', side_effect=self.command):
            thread = threading.Thread(target=session_host, args=(directory,), daemon=True)
            thread.start()
            try:
                self.waiting(directory, 'waiting_dispatch')
                import io
                with patch('sys.stdout', new=io.StringIO()):
                    self.assertEqual(main(['kill-session', str(self.instance), sid]), 0)
                thread.join(10)
                self.assertFalse(thread.is_alive())
            finally:
                (directory / 'CANCEL').touch()
                thread.join(10)
        # The first turn exited cleanly with a structurally valid candidate, but the operator
        # cancelled the pending resumption: the peer stage is unfinished, not ready for review.
        s, job = self.collected(engine, sid, directory)
        # kill-session cancelled the pending resumption, so no further turn was launched.
        self.assertEqual((s['end_check']['authorization']['basis'], s['end_check']['resumptions']), ('interrupted', 0))
        self.assertFalse((directory / 'candidate').exists())
        self.assertEqual((job['status'], s['status']), ('pending', 'failed'))
        self.assertIn(str(directory), job['task']['previous_partial_sessions'])
        self.assertFalse(any(j['role'] == 'review' for j in engine.state['jobs'].values()))

    def test_a_peer_whose_resumed_turn_failed_sends_the_candidate_it_had_prepared_to_review(self):
        # The first turn ended cleanly and left a prepared candidate; the turn in which the peer was to judge its
        # ending again failed, or the provider refused it. The host records an interruption, and the runner puts
        # the output to the transport check all the same. A candidate changed after it was prepared is refused,
        # and a replacement peer takes the stage: the job keeps the error of the failed turn, and the assignment
        # of that peer says only that the earlier session was cut off. A prepared candidate is frozen for review.
        # The refused turn comes last: the block it leaves on the provider holds back a later dispatch.
        for config, changed in (({'fail_at': 1}, True), ({'refuse_at': 1}, False)):
            with self.subTest(config=config):
                engine, sid, directory = self.prepare(role='peer', config=config)
                state = self.run_host(directory)
                self.assertEqual((state['authorization']['basis'], state['resumptions']), ('interrupted', 1))
                self.assertEqual(read_json(directory / 'turn-termination.json')['result']['exit_code'], 0)
                if changed:
                    (directory / 'output/report.md').write_text('Rewritten after the candidate was prepared.',
                                                                encoding='utf-8')
                s, job = self.collected(engine, sid, directory)
                stage = engine.state['pipelines'][job['pipeline']]['stage']
                reviews = [j for j in engine.state['jobs'].values()
                           if j['role'] == 'review' and j['pipeline'] == job['pipeline']]
                if changed:
                    self.assertEqual((job['status'], s['status'], stage), ('pending', 'failed', 'peer'))
                    self.assertIn('exit_code=2', job['last_error'])
                    self.assertEqual(job['task']['previous_error'],
                                     'the earlier session was cut off before it finished')
                    self.assertIn(str(directory), job['task']['previous_partial_sessions'])
                    self.assertFalse((directory / 'candidate').exists())
                    self.assertEqual(reviews, [])
                else:
                    self.assertEqual((job['status'], s['status'], stage), ('done', 'ended', 'review'))
                    self.assertEqual((directory / 'candidate/report.md').read_text(), 'Research through turn 1.')
                    self.assertTrue(read_json(directory / 'candidate/prepared.json')['ok'])
                    self.assertEqual(len(reviews), 1)
                    # The record still says what the host saw, and the refusal keeps its block on the provider.
                    self.assertEqual(s['end_check']['authorization']['basis'], 'interrupted')
                    self.assertEqual(engine.state['blocks']['provider:codex']['reason'], 'usage_limit')

    def test_a_peer_whose_host_is_lost_after_its_first_turn_sends_the_candidate_it_had_prepared_to_review(self):
        # The first turn ended cleanly and left a prepared candidate, and the host recorded the request of the turn
        # in which the peer judges its ending again. A host that is then lost, as every host is when the machine
        # goes down, writes no exit.json: while it waits to start that turn, or while the turn runs. The runner
        # records an interruption and puts the output to the transport check all the same, and the candidate is
        # frozen for review. A host lost before it recorded how the first turn ended has recorded no such request:
        # that peer is replaced, although the same candidate stands in its output. The host is lost here by an
        # error that leaves it at the point named, so the session folder holds what a host ended there leaves.
        from ending import wait_to_resume

        def lost(*args):
            raise RuntimeError('the host is lost')

        for point, kept in (('first turn', False), ('wait', True), ('resumed turn', True)):
            with self.subTest(point=point):
                engine, sid, directory = self.prepare(role='peer')

                def turn(session, folder, command, state, provider):
                    if point == 'resumed turn' and Path(folder) != directory:
                        lost()
                    result = run_turn(session, folder, command, state, provider)
                    if point == 'first turn':
                        lost()
                    return result

                with patch('ending.worker_command', side_effect=self.command), \
                        patch('ending.run_turn', side_effect=turn), \
                        patch('ending.wait_to_resume', side_effect=lost if point == 'wait' else wait_to_resume), \
                        self.assertRaisesRegex(RuntimeError, 'the host is lost'):
                    session_host(directory)
                self.assertFalse((directory / 'exit.json').exists())
                s = engine.state['sessions'][sid]
                s.update(host=None, cli=None)
                engine.finish(sid, s)
                job = engine.state['jobs'][s['job']]
                stage = engine.state['pipelines'][job['pipeline']]['stage']
                reviews = [j for j in engine.state['jobs'].values()
                           if j['role'] == 'review' and j['pipeline'] == job['pipeline']]
                self.assertEqual(s['end_check']['authorization']['basis'], 'interrupted')
                if kept:
                    self.assertEqual((job['status'], s['status'], stage), ('done', 'ended', 'review'))
                    self.assertEqual((directory / 'candidate/report.md').read_text(), 'Research through turn 0.')
                    self.assertTrue(read_json(directory / 'candidate/prepared.json')['ok'])
                    self.assertEqual(len(reviews), 1)
                else:
                    self.assertEqual((job['status'], s['status'], stage), ('pending', 'failed', 'peer'))
                    self.assertIn(str(directory), job['task']['previous_partial_sessions'])
                    self.assertFalse((directory / 'candidate').exists())
                    self.assertEqual(reviews, [])

    def test_a_peer_that_ended_on_its_decision_sends_its_candidate_to_review_although_a_refusal_followed(self):
        # The peer answered the host's message in its first turn with an ending of its own, and the provider
        # refused the request after the answer. The host ends the session on the decision, as for a producer
        # (test_a_decision_written_before_the_turn_failed_or_was_refused_ends_the_session_on_it), and the runner
        # takes the same end: the output goes to the transport check and the candidate to review, no peer
        # replaces this one, and the refusal keeps its block on the provider. The scripted CLI speaks the Codex
        # stream, and the session is one on Codex that receives messages.
        engine, sid, directory = self.told_codex(role='peer', config={'context_at': [0], 'context_basis': 'task_completed',
                                                                      'refuse_at': 0})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'task_completed', 0))
        self.assertEqual(read_json(directory / 'turn-termination.json')['refusal']['reason'], 'usage_limit')
        s, job = self.collected(engine, sid, directory)
        stage = engine.state['pipelines'][job['pipeline']]['stage']
        self.assertEqual((job['status'], s['status'], stage), ('done', 'ended', 'review'))
        self.assertTrue(read_json(directory / 'candidate/prepared.json')['ok'])
        self.assertEqual(len([j for j in engine.state['jobs'].values()
                              if j['role'] == 'review' and j['pipeline'] == job['pipeline']]), 1)
        self.assertEqual(engine.state['blocks']['provider:codex']['reason'], 'usage_limit')

    def test_another_sessions_provider_block_holds_resumption(self):
        engine, _, directory = self.prepare(maximum=1)
        engine.state['blocks']['provider:codex'] = {'until': time.time() + 60, 'reason': 'usage_limit'}
        engine.save()
        with patch('ending.worker_command', side_effect=self.command):
            thread = threading.Thread(target=session_host, args=(directory,), daemon=True)
            thread.start()
            try:
                self.assertEqual(self.waiting(directory, 'waiting_provider')['resumptions'], 0)
                engine.state['blocks'].clear()
                engine.save()
                thread.join(10)
                self.assertFalse(thread.is_alive())
                self.assertEqual(read_json(directory / 'end-check.json')['authorization']['basis'], 'resumption_limit')
            finally:
                (directory / 'CANCEL').touch()
                thread.join(10)

    def test_host_loss_is_recorded_as_interruption_and_the_task_goes_on_in_a_new_session(self):
        # The loss of the host is no decision of the session, so its task goes on from its files in a new
        # session of the role, and nothing goes to a peer. The host is lost here by an error once the CLI of the
        # first turn has ended and before the host records how that turn ended, so the session folder holds what
        # a host that is lost there leaves: its first record of the session, in which no end is authorized, the
        # report that the session wrote in that turn, and no exit.json.
        engine, sid, directory = self.prepare()

        def turn(session, folder, command, state, provider):
            run_turn(session, folder, command, state, provider)
            raise RuntimeError('the host is lost')

        with patch('ending.run_turn', side_effect=turn), self.assertRaisesRegex(RuntimeError, 'the host is lost'):
            session_host(directory)
        self.assertIsNone(read_json(directory / 'end-check.json')['authorization'])
        self.assertEqual((directory / 'output/report.md').read_text(), 'Research through turn 0.')
        self.assertFalse((directory / 'exit.json').exists())
        s = engine.state['sessions'][sid]
        s.update(host=None, cli=None)
        engine.finish(sid, s)
        self.assertEqual(s['end_check']['authorization']['basis'], 'interrupted')
        job = engine.state['jobs'][s['job']]
        self.assertEqual((s['status'], job['status'], job['task']['continues']), ('failed', 'pending', [str(directory)]))
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'producing')

    def told(self, role='attempt', config=None):
        """A session on Claude that receives messages, as the runner launches every session, with the scripted
        CLI."""
        return self.prepare_claude(role=role, config=config)

    def told_codex(self, role='attempt', config=None):
        """A session on Codex that receives messages, with the scripted CLI, which speaks the Codex stream. The
        runner's stand-in for the command at dispatch (prepare) leaves out what the real command writes into
        the session folder for such a session, so the model list and the record of its window are written here."""
        engine, sid, directory = self.prepare(role=role, config=config)
        codex_model_list('codex', engine.state['sessions'][sid]['model'], directory)
        return engine, sid, directory

    def collected(self, engine, sid, directory):
        """The session and its job once the runner has collected the ended session."""
        s = engine.state['sessions'][sid]
        s.update(read_json(directory / 'exit.json'))
        s.update(host=None, cli=None)
        engine.finish(sid, s)
        return s, engine.state['jobs'][s['job']]

    def relaunch(self, engine, launch):
        """Have the runner launch what waits, with the stand-ins of `prepare` for the host and the command."""
        with self.mock_launch(engine), patch('runner.worker_command') as build:
            build.return_value = self.command(None, None, None, self.instance)
            return launch()

    def test_a_session_that_hands_its_task_over_is_continued_by_a_new_session_of_its_role(self):
        engine, sid, directory = self.told(config={'context_at': [0], 'context_basis': 'handed_over'})
        with patch('ending.worker_command', side_effect=self.command) as resume:
            self.assertEqual(session_host(directory), 0)
        # The message opened a request, and the decision of the same turn answers it: no turn follows.
        resume.assert_not_called()
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'handed_over', 0))
        self.assertEqual(state['request']['context'], 852_345)
        (message,) = (directory / 'messages').glob('*.json')
        self.assertIn('Its request ID is ' + state['request']['id'], read_json(message)['text'])
        # The CLI of a session that is told when its context is nearly full runs with compaction off.
        self.assertEqual((directory / 'work/compaction-off').read_text(encoding='utf-8'), '1')
        s, job = self.collected(engine, sid, directory)
        pipeline = engine.state['pipelines'][job['pipeline']]
        # The same job waits for a successor. Its description stays on the board so other
        # researchers can judge whether their plans would duplicate this work.
        self.assertEqual((s['status'], job['status'], job['retries'], job['not_before'], pipeline['stage']),
                         ('ended', 'pending', 0, 0, 'producing'))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertEqual(engine.state['blocks'], {})
        self.assertFalse(any(j['role'] == 'peer' for j in engine.state['jobs'].values()))
        before = board(self.instance, engine.state)[0]
        self.assertEqual(before['elements'], ['Small.root'])
        # Continuing the same task does not count as launching a fresh attempt.
        launches = engine.state['attempt_launches']
        self.relaunch(engine, engine.dispatch_pending)
        self.assertEqual((job['status'], engine.state['attempt_launches']), ('running', launches))
        self.assertNotEqual(job['session'], sid)
        successor = engine.session_dir(job['session'])
        row = board(self.instance, engine.state)[0]
        self.assertEqual((row['session'], row['elements']), (job['session'], ['Small.root']))
        self.assertEqual(row['work'], {**before['work'], 'session': job['session']})
        self.assertEqual(read_json(successor / 'input.json')['task']['continues'], [str(directory)])
        # The pack tells the new session where the report of the session before it is, a session that handed the
        # task over and was not cut off.
        self.assertIn(str(directory / 'output/report.md'), (successor / 'pack.md').read_text(encoding='utf-8'))
        self.assertIn('The last session handed the task over to you.', (successor / 'pack.md').read_text(encoding='utf-8'))
        # The guide to taking a task over is among the guides of the pack of a session that continues one.
        self.assertIn('<!-- begin reference/taking-over.md -->', (successor / 'pack.md').read_text(encoding='utf-8'))
        # The task is handed over a second time. It then lists both folders, oldest first, and the session
        # that follows is pointed at the report of the second session and not at that of the first.
        second = job['session']
        launch = read_json(successor / 'launch.json')
        launch['command']['cwd'] = str(successor)
        self.assertEqual(launch['end_check']['provider'], 'claude')
        write_json(successor / 'launch.json', launch)
        write_json(successor / 'work/ending-test.json',
                   {'claude_stream': True, 'context_at': [0], 'context_basis': 'handed_over'})
        self.assertEqual(self.run_host(successor)['authorization']['basis'], 'handed_over')
        s, job = self.collected(engine, second, successor)
        self.assertEqual(job['task']['continues'], [str(directory), str(successor)])
        self.relaunch(engine, engine.dispatch_pending)
        self.assertNotIn(job['session'], (None, sid, second))
        pack = (engine.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8')
        self.assertIn(str(successor / 'output/report.md'), pack)
        self.assertNotIn(str(directory / 'output/report.md'), pack)

    def test_a_handed_over_exploration_keeps_its_question_for_the_session_that_continues_it(self):
        engine, sid, directory = self.told(role='explore', config={'context_at': [0],
                                                                   'context_basis': 'handed_over'})
        self.run_host(directory)
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((job['status'], job['task']['continues']), ('pending', [str(directory)]))
        # While the task waits for its next session, no other exploration is launched onto its question.
        self.assertNotIn('q0', engine.question_view(launching=True)['free'])
        self.assertTrue(self.relaunch(engine, lambda: engine.dispatch(job['id'])))
        successor = engine.session_dir(job['session'])
        self.assertEqual(job['task']['question'], 'q0')
        self.assertEqual(read_json(successor / 'declaration.json'), read_json(directory / 'declaration.json'))
        row = board(self.instance, engine.state)[0]
        self.assertEqual((row['session'], row['question']), (job['session'], 'q0'))

    def test_a_peer_that_hands_its_task_over_keeps_its_description_for_the_peer_that_continues_it(self):
        engine, sid, directory = self.told(role='peer', config={'context_at': [0], 'context_basis': 'handed_over'})
        # A peer can describe the work it develops.
        self.assertTrue(describe(directory, 'Small.root', objective='Develop the induction.')['described'])
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis']), ('worker', 'handed_over'))
        s, job = self.collected(engine, sid, directory)
        pipeline = engine.state['pipelines'][job['pipeline']]
        # The stage is not over. The same job waits for its next peer, with the folder of this one; the candidate
        # this peer had prepared is not frozen, and nothing goes to review.
        self.assertEqual((s['status'], job['status'], job['retries'], pipeline['stage']), ('ended', 'pending', 0, 'peer'))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertFalse((directory / 'candidate').exists())
        self.assertFalse(any(j['role'] == 'review' for j in engine.state['jobs'].values()))
        self.assertTrue(self.relaunch(engine, lambda: engine.dispatch(job['id'])))
        # The next peer takes the peer's place in the pipeline. What the first peer described goes on standing
        # for the pipeline, as after a peer that failed, and the pack names the report that a peer leaves in work/.
        self.assertEqual((pipeline['peer'], pipeline['previous_peers']), (job['session'], [sid]))
        [row] = board(self.instance, engine.state)
        self.assertEqual((row['work']['session'], row['work']['objective']), (sid, 'Develop the induction.'))
        self.assertIn(f'Start with the latest available report, `{directory / "work/report.md"}`.',
                      (engine.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8'))

    def test_an_ending_decided_in_answer_to_the_message_needs_no_further_turn(self):
        engine, sid, directory = self.told(config={'context_at': [0], 'context_basis': 'task_completed'})
        with patch('ending.worker_command', side_effect=self.command) as resume:
            self.assertEqual(session_host(directory), 0)
        resume.assert_not_called()
        authorization = read_json(directory / 'end-check.json')['authorization']
        self.assertEqual((authorization['source'], authorization['basis'], authorization['resumptions']),
                         ('worker', 'task_completed', 0))
        # The work is done, so it goes to a peer as after any ending the session decided.
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['status'], job['status']), ('ended', 'done'))
        self.assertNotIn('continues', job['task'])
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'peer')

    def test_a_session_that_ended_its_turn_without_answering_the_message_is_asked_the_same_request_again(self):
        # The message is handed over with the results of tool calls, so a turn can end before the session has it.
        _, _, directory = self.told(config={'context_at': [0], 'end_after': 1, 'basis': 'handed_over'})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'handed_over', 1))
        # Sent once: the resumed turn holds the same request, under the ID the waiting message names.
        (message,) = (directory / 'messages').glob('*.json')
        text = read_json(message)['text']
        request_id = read_json(directory / 'turns/0001/request.json')['id']
        self.assertIn('Its request ID is ' + request_id, text)
        # The prompt of the resumed turn ends with the text of the message. What stands before it is what every
        # resumed turn of the role is asked: the text of the role, and the ID of the request to answer.
        prompt = (directory / 'turns/0001/prompt.txt').read_text(encoding='utf-8')
        self.assertTrue(prompt.endswith(text + '\n'))
        asked = prompt[:-len(text + '\n')]
        self.assertIn(self.resume_text('attempt'), asked)
        self.assertIn(request_id, asked)

    def test_a_turn_that_ends_at_the_limit_of_the_context_window_is_continued_from_the_files(self):
        for role in ('attempt', 'review'):
            with self.subTest(role=role):
                engine, sid, directory = self.told(role=role, config={'context_limit_at': [0], 'assess_at': 9})
                state = self.run_host(directory)
                # No provider and no model refused anything, and no further turn of a full conversation is started.
                self.assertEqual((state['authorization']['source'], state['authorization']['basis'],
                                  state['resumptions']), ('runner', 'context_limit', 0))
                self.assertIsNone(read_json(directory / 'turn-termination.json')['refusal'])
                s, job = self.collected(engine, sid, directory)
                self.assertEqual(s['exit_code'], 1)
                self.assertEqual((s['status'], job['status'], job['retries']), ('ended', 'pending', 0))
                self.assertEqual(job['task']['continues'], [str(directory)])
                self.assertNotIn('previous_error', job['task'])
                self.assertEqual(engine.state['blocks'], {})
                # The session wrote no hand-over, so the pack of the session that continues the task says that
                # it was cut off, as after an interruption, and names its report only where its folder holds
                # one: without a handover the scripted reviewer writes no work/report.md.
                self.assertTrue(self.relaunch(engine, lambda: engine.dispatch(job['id'])))
                pack = (engine.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8')
                self.assertIn('The last session was cut off.', pack)
                self.assertIn(f'Start with the latest available report, `{directory / "output/report.md"}`.'
                              if role == 'attempt' else
                              f'The last folder has no report at `{directory / "work/report.md"}`.', pack)

    def test_a_decision_written_before_the_turn_met_the_limit_of_the_window_ends_the_session(self):
        # The session answered the message with an ending, and the request after its answer no longer fitted.
        engine, sid, directory = self.told(config={'context_at': [0], 'context_basis': 'task_completed',
                                                   'context_limit_at': [0]})
        authorization = self.run_host(directory)['authorization']
        self.assertEqual((authorization['source'], authorization['basis']), ('worker', 'task_completed'))
        self.assertEqual(read_json(directory / 'decision-check.json')['decision']['basis'], 'task_completed')
        # The work is done: it goes to a peer, and no session of the role is launched to continue it.
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['exit_code'], s['status'], job['status']), (1, 'ended', 'done'))
        self.assertNotIn('continues', job['task'])
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'peer')

    def test_a_review_answers_the_message_about_its_conversation_as_every_role_does(self):
        # A review can answer the message that its conversation is nearly full by handing its task over, before
        # its output passes the transport check.
        engine, sid, directory = self.told(role='review', config={'context_at': [0], 'context_basis': 'handed_over',
                                                                  'assess_at': 9})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'handed_over', 0))
        s, job = self.collected(engine, sid, directory)
        # The assignment waits for its next review, which is told where this one left its report.
        self.assertEqual((s['status'], job['status'], job['retries']), ('ended', 'pending', 0))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertTrue(self.relaunch(engine, lambda: engine.dispatch(job['id'])))
        pack = (engine.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8')
        self.assertIn(f'Start with the latest available report, `{directory / "work/report.md"}`.', pack)
        # The guide to taking a task over goes to every session that continues a task, whatever its role, so the
        # pack of this review holds it among its guides (context.assemble).
        self.assertIn('<!-- begin reference/taking-over.md -->', pack)
        # A review that answers the message with the decision to finish ends on it in that turn, the first one
        # here, when it has left its assessment and the output passes the transport check.
        _, _, directory = self.told(role='review', config={'context_at': [0], 'context_basis': 'task_completed'})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'task_completed', 0))
        # Without its assessment the same answer does not end the session. The next turn is told what the check
        # found and is asked the request of the message again, under the ID that the message names.
        _, _, directory = self.prepare_claude(maximum=1, role='review', config={
            'context_at': [0], 'context_basis': 'task_completed', 'assess_at': 9})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['basis'], state['resumptions']), ('resumption_limit', 1))
        request = read_json(directory / 'turns/0001/request.json')
        self.assertEqual((request['id'], request['previous_error']),
                         (read_json(directory / 'submitted-end-decision.json')['request_id'],
                          CHECK_FAULT.format(fault='Missing file in output/ — assessment.json')))
        self.assertIn('context', request)
        # A review that had written the decision which hands its task over, and whose next request then no longer
        # fitted the window, has handed the task over all the same, as a producing session has ended on its answer
        # there (test_a_decision_written_before_the_turn_met_the_limit_of_the_window_ends_the_session): the review
        # that continues the assignment is given its report and is not told that this one was cut off.
        engine, sid, directory = self.told(role='review', config={'context_at': [0], 'context_basis': 'handed_over',
                                                                  'context_limit_at': [0], 'assess_at': 9})
        authorization = self.run_host(directory)['authorization']
        self.assertEqual((authorization['source'], authorization['basis']), ('worker', 'handed_over'))
        self.assertEqual(read_json(directory / 'decision-check.json')['decision']['basis'], 'handed_over')
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['exit_code'], s['status'], job['status']), (1, 'ended', 'pending'))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertTrue(self.relaunch(engine, lambda: engine.dispatch(job['id'])))
        pack = (engine.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8')
        self.assertIn(f'Start with the latest available report, `{directory / "work/report.md"}`.', pack)
        self.assertIn('The last session handed the task over to you.', pack)

    def test_a_codex_session_is_sent_the_message_and_hands_its_task_over(self):
        # The host reads the size of a Codex session's requests from the CLI's own record of the conversation,
        # sends the message at the size set for such a session, and the task goes on as a Claude session's does.
        engine, sid, directory = self.told_codex(config={'context_at': [0], 'context_basis': 'handed_over'})
        with patch('ending.worker_command', side_effect=self.command) as resume:
            self.assertEqual(session_host(directory), 0)
        resume.assert_not_called()
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'handed_over', 0))
        # The request carries the size and the window of the session's model, which is the one the provider's
        # list gave it at the launch and not the one the runner asked the CLI for.
        self.assertGreaterEqual(791_234, CODEX_CONTEXT_MESSAGE_TOKENS)
        self.assertEqual((state['request']['context'], state['request']['window']), (791_234, CODEX_LISTED))
        # The turn's result keeps the size of the latest request the host read.
        self.assertEqual(read_json(directory / 'turn-termination.json')['result']['context_read'], 791_234)
        (message,) = (directory / 'messages').glob('*.json')
        text = read_json(message)['text']
        self.assertIn('Its request ID is ' + state['request']['id'], text)
        self.assertIn('the conversation had reached about 791,234 tokens. '
                      f'Your provider lists a window of {CODEX_LISTED:,} tokens.', text)
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['status'], job['status'], job['retries'], job['not_before']), ('ended', 'pending', 0, 0))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertEqual(engine.state['blocks'], {})
        self.assertFalse(any(j['role'] == 'peer' for j in engine.state['jobs'].values()))

    def test_a_codex_session_that_ended_its_turn_without_answering_is_given_the_same_text_again(self):
        _, _, directory = self.told_codex(config={'context_at': [0], 'end_after': 1, 'basis': 'handed_over'})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('worker', 'handed_over', 1))
        (message,) = (directory / 'messages').glob('*.json')
        text = read_json(message)['text']
        # The request of the resumed turn is the one the message opened, with its size and its window, and the
        # prompt of that turn ends with the text in the words for a session on Codex.
        request = read_json(directory / 'turns/0001/request.json')
        self.assertEqual((request['context'], request['window'], request['round']), (791_234, CODEX_LISTED, 1))
        self.assertIn('Its request ID is ' + request['id'], text)
        self.assertTrue((directory / 'turns/0001/prompt.txt').read_text(encoding='utf-8').endswith(text + '\n'))
        self.assertIn(f'Your provider lists a window of {CODEX_LISTED:,} tokens.', text)

    def codex_limit(self, ending):
        """A Codex session whose first turn ends at the limit of its window in the way `ending` names, run and
        collected: no refusal of the provider or the model as such, so nothing is blocked, and the task goes on
        in a new session of the role."""
        engine, sid, directory = self.told_codex(config={ending: [0]})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('runner', 'context_limit', 0))
        self.assertIsNone(read_json(directory / 'turn-termination.json')['refusal'])
        s, job = self.collected(engine, sid, directory)
        self.assertEqual(s['exit_code'], 1)
        self.assertEqual((s['status'], job['status'], job['retries']), ('ended', 'pending', 0))
        self.assertEqual(job['task']['continues'], [str(directory)])
        self.assertEqual(engine.state['blocks'], {})
        self.assertTrue(self.relaunch(engine, lambda: engine.dispatch(job['id'])))
        self.assertIn('The last session was cut off.',
                      (engine.session_dir(job['session']) / 'pack.md').read_text(encoding='utf-8'))
        return directory

    def test_a_codex_turn_in_which_the_provider_refused_a_request_the_window_no_longer_holds_is_continued(self):
        directory = self.codex_limit('window_full_at')
        self.assertFalse((directory / 'context-limit.json').exists())

    def test_a_codex_turn_that_the_hook_ended_where_the_cli_would_have_compacted_is_continued(self):
        # The CLI writes nothing of such an end to its stream. The file the hook leaves in the folder of the
        # turn is what tells the host.
        directory = self.codex_limit('compaction_held_at')
        self.assertNotIn('error', (directory / 'cli.stdout.jsonl').read_text(encoding='utf-8'))
        self.assertEqual(read_json(directory / 'context-limit.json')['trigger'], 'auto')

    def test_a_resumed_codex_turn_that_the_hook_ended_leaves_the_hooks_file_in_the_folder_of_that_turn(self):
        # The first turn ends without a decision, and the hook ends the resumed one. The file stands in the
        # folder of the turn it ended, where the host looks for it, and the session folder holds none.
        engine, sid, directory = self.told_codex(config={'compaction_held_at': [1]})
        state = self.run_host(directory)
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'], state['resumptions']),
                         ('runner', 'context_limit', 1))
        self.assertTrue((directory / 'turns/0001/context-limit.json').is_file())
        self.assertFalse((directory / 'context-limit.json').exists())
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['status'], job['status'], job['task']['continues']), ('ended', 'pending', [str(directory)]))

    def test_a_decision_written_before_a_codex_turn_met_the_limit_of_the_window_ends_the_session(self):
        engine, sid, directory = self.told_codex(config={'context_at': [0], 'context_basis': 'task_completed',
                                                         'window_full_at': [0]})
        authorization = self.run_host(directory)['authorization']
        self.assertEqual((authorization['source'], authorization['basis']), ('worker', 'task_completed'))
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((s['exit_code'], s['status'], job['status']), (1, 'ended', 'done'))

    def test_a_turn_whose_command_cannot_be_made_is_not_started_and_the_task_goes_on_in_a_new_session(self):
        # The command of a Codex session is made anew for each turn from the CLI's model list. Where the list no
        # longer gives what the runner reads from it, the turn is not started with an entry nobody chose: the
        # host records why, and the runner continues the task as after a conversation that could not be resumed.
        engine, sid, directory = self.told_codex()
        refusal = 'the model list of the Codex CLI holds 0 entries for the model gpt-6.1-sol'
        with patch('ending.worker_command', side_effect=ValueError(refusal)):
            self.assertEqual(session_host(directory), 0)
        state = read_json(directory / 'end-check.json')
        self.assertEqual((state['authorization']['source'], state['authorization']['basis'],
                          state['authorization']['explanation'], state['resumptions']),
                         ('runner', 'resume_unavailable', refusal, 0))
        self.assertFalse((directory / 'turns').exists())
        s, job = self.collected(engine, sid, directory)
        self.assertEqual((job['status'], job['task']['continues']), ('pending', [str(directory)]))


class EndingConfigurationTests(unittest.TestCase):
    def test_role_guidance_is_selected_and_invalid_templates_fail_before_delivery(self):
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            guidance = Path(tmp) / 'resume'
            shutil.copytree(Path(__file__).resolve().parents[2] / 'resume', guidance)
            request = {'id': 'current-request', 'previous_error': 'Stale decision'}
            # Every role is asked in the one frame: the text of the role, the ID of the request that its decision
            # answers, and what the turn before left to report. The text on taking the mathematics up again follows
            # the text of a producing role and of a peer, before the frame goes on; a review and an organizer are
            # not given it.
            self.assertEqual({path.name for path in guidance.iterdir()},
                             {'common.md', 'research.md', 'attempt.md', 'formalizer.md', 'explore.md', 'peer.md',
                              'review.md', 'organizer.md'})
            research = (guidance / 'research.md').read_bytes().decode('utf-8-sig').strip()
            for role in ('attempt', 'formalizer', 'explore', 'peer', 'review', 'organizer'):
                prompt = request_prompt(request, role, guidance)
                text = (guidance / (role + '.md')).read_bytes().decode('utf-8-sig').strip()
                self.assertIn(text, prompt)
                self.assertIn('current-request', prompt)
                self.assertIn('Stale decision', prompt)
                self.assertNotIn('{{', prompt)
                if role in ('review', 'organizer'):
                    self.assertNotIn(research, prompt)
                    self.assertNotIn('## Continuing the research', prompt)
                else:
                    self.assertIn(text + '\n\n' + research, prompt)
                    self.assertLess(prompt.index(research), prompt.index('## How to respond'))
            (guidance / 'peer.md').unlink()
            with self.assertRaises(FileNotFoundError):
                request_prompt(request, 'peer', guidance)
            # The text that a producing role and a peer are given besides their own is refused when it holds nothing,
            # and a review is asked without it.
            (guidance / 'research.md').write_bytes(b' \n')
            with self.assertRaises(ValueError) as refused:
                request_prompt(request, 'explore', guidance)
            self.assertEqual(str(refused.exception), 'continuation guidance must not be empty')
            self.assertIn('current-request', request_prompt(request, 'review', guidance))
            (guidance / 'research.md').write_bytes((research + '\n').encode('utf-8'))
            # A frame that lacks one of its markers, or holds one twice, is refused, and the refusal names the marker.
            installed = (guidance / 'common.md').read_bytes()
            for marker in ('{{role_guidance}}', '{{previous_error}}', '{{request_id}}'):
                for changed in (installed.replace(marker.encode(), b''), installed + marker.encode()):
                    (guidance / 'common.md').write_bytes(changed)
                    for role in ('explore', 'review'):
                        with self.assertRaises(ValueError) as refused:
                            request_prompt(request, role, guidance)
                        self.assertEqual(str(refused.exception), f'continuation common.md needs exactly one {marker}')
            (guidance / 'common.md').write_bytes(installed)
            # A role text that holds nothing is refused before the placeholders are looked at.
            (guidance / 'attempt.md').write_bytes(b' \n')
            with self.assertRaises(ValueError) as refused:
                request_prompt(request, 'attempt', guidance)
            self.assertEqual(str(refused.exception), 'continuation guidance must not be empty')

    def test_limit_validation(self):
        self.assertEqual(defaults()['max_end_resumptions'], 1000)
        for value in (0, 1, 8, 1000):
            self.assertEqual(validate({'max_end_resumptions': value})['max_end_resumptions'], value)
        for value in (-1, True, 1.5, '3', None):
            with self.assertRaises(ValueError):
                validate({'max_end_resumptions': value})

    def test_turn_order_survives_a_fifth_digit(self):
        import tempfile
        from ending import turn_directory
        from message_hook import turn_folder
        from retention import usage

        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            for number in (9999, 10000):
                folder = turn_directory(session, number)
                folder.mkdir(parents=True)
                write_json_line = json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': number}})
                (folder / 'cli.stdout.jsonl').write_text(write_json_line + '\n', encoding='utf-8')
            self.assertEqual(Path(turn_folder(session)), folder)
            self.assertEqual(usage(session, 'codex', 'codex/example', {})['tokens'], {'input_tokens': 10000})

    def test_resume_cli_keeps_isolation_and_context_options(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            identity = '01234567-89ab-cdef-0123-456789abcdef'
            for model in ('codex/gpt-6.1-sol', 'claude/opus'):
                command = worker_command('cli', model, 'xhigh', tmp, resume_id=identity)
                if command.provider == 'codex':
                    self.assertEqual(command.argv[-3:], ['resume', identity, '-'])
                    self.assertIn('--ignore-user-config', command.argv)
                    self.assertIn('model_context_window=1000000', command.argv)
                else:
                    self.assertEqual(command.argv[-2:], ['--resume', identity])
                    self.assertIn('--strict-mcp-config', command.argv)
                    self.assertIn('opus[1m]', command.argv)

    def test_a_stream_that_names_two_conversations_or_no_valid_one_gives_the_host_none_to_resume(self):
        # supervise records resume_unavailable for either refusal, so no other conversation is resumed in the
        # session's name. The stream file is what the CLI wrote; conversation_id is called as supervise calls it.
        import tempfile
        from ending import conversation_id
        first, second = '01234567-89ab-cdef-0123-456789abcdef', 'fedcba98-7654-3210-fedc-ba9876543210'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def announce(*identities):
                (folder / 'cli.stdout.jsonl').write_text(
                    '\n'.join(json.dumps({'type': 'thread.started', 'thread_id': identity}) for identity in identities),
                    encoding='utf-8')

            self.assertIsNone(conversation_id(folder, 'codex'))
            # One conversation announced twice, in two spellings, is one identity.
            announce(first.upper(), first)
            self.assertEqual(conversation_id(folder, 'codex'), first)
            for identities, message in (((first, second), 'CLI returned multiple conversation identities'),
                                        (('not-an-identity',), 'CLI returned an invalid conversation identity')):
                announce(*identities)
                with self.assertRaises(ValueError) as refused:
                    conversation_id(folder, 'codex')
                self.assertEqual(str(refused.exception), message)

    def test_a_waiting_host_parses_the_runner_state_again_only_when_its_file_has_changed(self):
        # A host can wait behind a dispatch stop or an availability block for hours, and the runner's state,
        # megabytes in a long run, changes far less often than the wait looks at it. Only the clock of the
        # wait is replaced, so the test waits for nothing: each pause is one step of what happens around it.
        import tempfile
        from types import SimpleNamespace
        from ending import wait_to_resume
        with tempfile.TemporaryDirectory() as tmp:
            instance = Path(tmp) / 'instance'
            session = instance / 'sessions/s1'
            for folder in (session, instance / 'control', instance / 'runner'):
                folder.mkdir(parents=True)
            # The block is on the session's model; test_another_sessions_provider_block_holds_resumption holds a
            # host behind a block on its provider.
            write_json(instance / 'runner/state.json', {'blocks': {
                'model:codex/gpt-6.1-sol': {'until': time.time() + 3600, 'reason': 'model_capacity'}}})
            (instance / 'control/STOP').touch()
            policy = {'instance': str(instance), 'provider': 'codex', 'model': 'codex/gpt-6.1-sol'}
            state = {'status': 'running'}
            seen = []

            def pause(seconds):
                seen.append(state['status'])
                if len(seen) == 3:
                    (instance / 'control/STOP').unlink()  # the operator resumes dispatch; the block still holds
                elif len(seen) == 6:
                    write_json(instance / 'runner/state.json', {'blocks': {}})  # the runner clears the block

            with patch('ending.time', SimpleNamespace(time=time.time, sleep=pause)), \
                    patch('ending.read_json', wraps=read_json) as parsed:
                self.assertTrue(wait_to_resume(session, policy, state))
            self.assertEqual(seen, ['waiting_dispatch'] * 3 + ['waiting_provider'] * 3)
            self.assertEqual(read_json(session / 'end-check.json')['status'], 'resuming')
            self.assertEqual(parsed.call_count, 2)


class ContextMessageTests(unittest.TestCase):
    # A stand-in for the Claude CLI during one turn. For each request it is given it writes one `assistant`
    # event, with the context that request held and, for a request of a sub-agent, the tool call that
    # started the agent. Then it stays, as a turn stays at work, until a message waits for the session or
    # the seconds it was given have passed.
    CLI = r'''
import json
from pathlib import Path
import sys
import time

for size, parent in json.loads(sys.argv[1]):
    print(json.dumps({'type': 'assistant', 'parent_tool_use_id': parent, 'message': {
        'role': 'assistant', 'content': [], 'usage': {
            'input_tokens': 5, 'cache_creation_input_tokens': 1000, 'cache_read_input_tokens': size - 1005,
            'output_tokens': 900}}}), flush=True)
deadline = time.monotonic() + float(sys.argv[2])
while time.monotonic() < deadline and not list(Path('messages').glob('*.json')):
    time.sleep(.02)
'''

    def turn(self, session, folder, requests, seconds, state):
        """Run one turn under the host, which keeps `state` as its record of the session; returns the
        messages that wait for the session when the turn has ended."""
        (session / 'pack.md' if folder == session else folder / 'prompt.txt').write_bytes(b'')
        command = {'argv': [sys.executable, '-c', self.CLI, json.dumps(requests), str(seconds)],
                   'cwd': str(session)}
        self.assertEqual(run_turn(session, folder, command, state)['exit_code'], 0)
        return sorted((session / 'messages').glob('*.json'))

    def test_the_host_sends_the_message_once_when_a_request_of_the_session_itself_reaches_the_size(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / 'session'
            (session / 'turns/0001').mkdir(parents=True)
            open_messages(session)
            # The host's record of a session in its first turn, which no request started.
            state = {'role': 'attempt', 'request': None, 'resumptions': 0}
            # A request of a sub-agent above the size and a request of the session just below it send
            # nothing. The message is sent for the session's own request and states the size of that one.
            waiting = self.turn(session, session, [[900_000, 'toolu_1'], [839_999, None], [852_345, None]], 30,
                                state)
            self.assertEqual(len(waiting), 1)
            message = read_json(waiting[0])
            self.assertEqual(message['from'], 'runner')
            self.assertIn('about 852,345 tokens', message['text'])
            self.assertIn('holds 1,000,000', message['text'])
            # The session measures what it still does against the room that is left, so the message states
            # how much one response can add to the conversation: the cap its CLI is launched with.
            self.assertIn(f'one response can hold up to {MAX_OUTPUT_TOKENS:,} tokens', message['text'])
            # The message is a request to decide the ending. The host has opened one, the session finds its ID
            # in the message and in end-request.json, and the request allows the basis that hands the task over.
            request = read_json(session / 'end-request.json')
            self.assertEqual(request, state['request'])
            self.assertEqual(request['context'], 852_345)
            self.assertEqual(read_json(session / 'end-check.json')['request'], request)
            self.assertIn('Its request ID is ' + request['id'], message['text'])
            self.assertIn('"request_id": "' + request['id'] + '", "decision": "end", "basis": "handed_over"',
                          message['text'])
            # The warning gives the procedure itself and points to the guides for both decisions.
            self.assertIn('qualify for `no_research` under `context/reference/retained-work.md`', message['text'])
            self.assertIn('`context/reference/taking-over.md`', message['text'])
            self.assertIn('CLI can stay open for background commands and sub-agents', message['text'])
            guide = Path(__file__).resolve().parents[2] / 'reference/retained-work.md'
            self.assertIn('\n## Handing a task over to a new session\n', guide.read_text(encoding='utf-8'))
            # A session that continues a task writes what it worked out into the notebook of the task. The message
            # names that folder, and it is the folder that the guide to taking a task over gives the notebook.
            self.assertIn('your own file under `output/notebook/`', message['text'])
            self.assertIn('the folder `output/notebook/`',
                          guide.with_name('taking-over.md').read_text(encoding='utf-8'))
            # Once in the life of the session. The hook has handed the message over, and a later turn with
            # a larger context stays a second for a message that must not come.
            waiting[0].rename(session / 'messages/delivered' / waiting[0].name)
            self.assertEqual(self.turn(session, session / 'turns/0001', [[870_000, None]], 1, state), [])
            # A resumed turn was started with a request. The message opens no second one and carries its ID.
            resumed = Path(tmp) / 'resumed'
            resumed.mkdir()
            open_messages(resumed)
            state = {'role': 'attempt', 'request': {'id': 'asked-at-the-resumption', 'round': 1, 'previous_error': None},
                     'resumptions': 1}
            (waiting,) = self.turn(resumed, resumed, [[845_000, None]], 30, state)
            self.assertIn('Its request ID is asked-at-the-resumption.', read_json(waiting)['text'])
            self.assertEqual(state['request'], {'id': 'asked-at-the-resumption', 'round': 1,
                                                'previous_error': None, 'context': 845_000})

    # A stand-in for the Codex CLI during one turn. It announces its conversation, unless told that the turn is
    # a resumed one, and writes into its own record of that conversation, in its folder, one line for each
    # item it is given: a number is the size of a request of the session, and anything else is written as it
    # stands. Then it stays until a message waits for the session or the seconds it was given have passed.
    CODEX_CLI = r'''
import json
import os
from pathlib import Path
import sys
import time

identity, lines, seconds, announce = sys.argv[1], json.loads(sys.argv[2]), float(sys.argv[3]), sys.argv[4] == 'announce'
if announce:
    print(json.dumps({'type': 'thread.started', 'thread_id': identity}), flush=True)
record = Path(os.environ['CODEX_HOME']) / 'sessions/2026/12/03' / f'rollout-2026-12-03T09-00-00-{identity}.jsonl'
record.parent.mkdir(parents=True, exist_ok=True)
with record.open('a', encoding='utf-8') if lines else open(os.devnull, 'w') as stream:
    for line in lines:
        if isinstance(line, int):
            line = {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
                'last_token_usage': {'input_tokens': line, 'cached_input_tokens': line - 300, 'output_tokens': 900},
                'model_context_window': 1656800}}}
        stream.write(json.dumps(line) + '\n')
        stream.flush()
deadline = time.monotonic() + seconds
while time.monotonic() < deadline and not list(Path('messages').glob('*.json')):
    time.sleep(.02)
'''

    def test_the_host_reads_the_size_of_a_codex_session_from_the_clis_record_of_its_conversation(self):
        import tempfile
        identity = '0189abcd-ef01-7234-8567-89abcdef0123'
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'CODEX_HOME': str(Path(tmp) / 'codex')}):
            codex_models(Path(tmp) / 'codex', 'gpt-6.2-astra')
            session = Path(tmp) / 'session'
            (session / 'turns/0001').mkdir(parents=True)
            open_messages(session)
            codex_model_list('codex', 'codex/gpt-6.2-astra', session)

            results = []

            def turn(folder, lines, seconds, state, announce=True):
                (session / 'pack.md' if folder == session else folder / 'prompt.txt').write_bytes(b'')
                command = {'argv': [sys.executable, '-c', self.CODEX_CLI, identity, json.dumps(lines), str(seconds),
                                    'announce' if announce else 'resumed'], 'cwd': str(session)}
                results.append(run_turn(session, folder, command, state, 'codex'))
                self.assertEqual(results[-1]['exit_code'], 0)
                return sorted((session / 'messages').glob('*.json'))

            state = {'role': 'attempt', 'request': None, 'resumptions': 0, 'conversation_id': None}
            # Lines of the record that give no size of a request send nothing: a reading of the account's limits
            # alone, a count of nothing, an item of the conversation, and a line that is no JSON object. Nor does
            # a request just below the size. The message is sent for the first request at the size.
            below = CODEX_CONTEXT_MESSAGE_TOKENS - 1
            waiting = turn(session, [
                {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': None, 'rate_limits': {}}},
                {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {'last_token_usage': {'input_tokens': 0}}}},
                {'type': 'response_item', 'payload': {'type': 'message', 'content': 'A "token_count" in a text.'}},
                'not an object', below, 791_234, 800_000], 30, state)
            self.assertEqual(len(waiting), 1)
            message = read_json(waiting[0])
            self.assertEqual(message['from'], 'runner')
            self.assertIn('about 791,234 tokens', message['text'])
            self.assertIn(f'Your provider lists a window of {CODEX_LISTED:,} tokens.', message['text'])
            # The result of the turn keeps the size of the request at which the host stopped reading.
            self.assertEqual(results[-1]['context_read'], 791_234)
            # The runner sets no cap on a response of the Codex CLI, so the message names none. It says what
            # happens at the limit of that CLI, and that a command its shell tool still runs ends with the turn.
            self.assertNotIn('one response can hold', message['text'])
            self.assertIn('If the provider refuses the next request for lack of space, the turn ends.', message['text'])
            self.assertIn('Codex exits when you end the turn, stopping commands still running in its shell.', message['text'])
            self.assertNotIn('CLI can stay open', message['text'])
            request = read_json(session / 'end-request.json')
            self.assertEqual(request, state['request'])
            self.assertEqual((request['context'], request['window']), (791_234, CODEX_LISTED))
            self.assertIn('"request_id": "' + request['id'] + '", "decision": "end", "basis": "handed_over"',
                          message['text'])
            # Once in the life of the session, also in a later turn of the same conversation.
            waiting[0].rename(session / 'messages/delivered' / waiting[0].name)
            self.assertEqual(turn(session / 'turns/0001', [820_000], 1, state, announce=False), [])
            # A turn whose record the host does not find, here because the CLI wrote none, is sent nothing, and
            # its result says that no size was read, which is how a change of the CLI's record would show.
            unread = Path(tmp) / 'unread'
            unread.mkdir()
            session = unread
            open_messages(session)
            codex_model_list('codex', 'codex/gpt-6.2-astra', session)
            identity = '0189abcd-ef01-7234-8567-000000000000'
            self.assertEqual(turn(session, [], 2, {'request': None, 'resumptions': 0, 'conversation_id': None}), [])
            self.assertIsNone(results[-1]['context_read'])
            # A resumed turn announces no conversation of its own before the host has to find the record: the
            # host has the identity from the turn before. The record holds the earlier turns as well, which were
            # below the size. The message carries the ID of the request the turn was started with.
            resumed = Path(tmp) / 'resumed'
            resumed.mkdir()
            session = resumed
            open_messages(session)
            codex_model_list('codex', 'codex/gpt-6.2-astra', session)
            identity = 'fedcba98-7654-7210-8edc-ba9876543210'
            turn(session, [400_000], 0, {'role': 'attempt', 'request': None, 'resumptions': 0, 'conversation_id': None})
            state = {'role': 'attempt', 'request': {'id': 'asked-at-the-resumption', 'round': 1, 'previous_error': None},
                     'resumptions': 1, 'conversation_id': identity}
            (session / 'turns/0001').mkdir(parents=True)
            (waiting,) = turn(session / 'turns/0001', [785_000], 30, state, announce=False)
            self.assertIn('Its request ID is asked-at-the-resumption.', read_json(waiting)['text'])
            self.assertEqual(state['request'], {'id': 'asked-at-the-resumption', 'round': 1, 'previous_error': None,
                                                'context': 785_000, 'window': CODEX_LISTED})

    def test_the_message_reaches_the_session_whole(self):
        # The CLI passes on what the hook returns whole only up to message_hook.WHOLE characters; of a longer
        # text the session receives the beginning. This message is the text by which a session closes its work,
        # so at its longest, under the line that names its sender, it stays within that size.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / 'session'
            open_messages(session)
            for role in ('attempt', 'explore', 'formalizer', 'peer', 'review', 'organizer'):
                for provider in ('claude', 'codex'):
                    with self.subTest(role=role, provider=provider):
                        request = {'id': 'f' * 32, 'context': CONTEXT_WINDOW, 'previous_error': 'Invalid answer'}
                        if provider == 'codex':
                            request['window'] = CONTEXT_WINDOW
                        text = context_message(request, provider, role=role)
                        send_message(session, 'runner', text)
                        handed = deliver(str(session))
                        self.assertTrue(handed.endswith(text))
                        self.assertLessEqual(len(handed), WHOLE)
                        self.assertIn('A detached computation can outlive your session.', text)
                        self.assertIn('`process-job.json`', text)
                        self.assertIn('If it says `"contained": true`', text)
                        self.assertIn('Stop only your own unneeded work.', text)
                        self.assertIn('process ID for a shell computation', text)
                        self.assertIn('job ID for a Lean job', text)
                        self.assertIn(request['id'], text)
                        producer = role in ('attempt', 'explore', 'formalizer')
                        self.assertEqual('output/notebook/' in text, producer)
                        self.assertIn('`output/report.md`' if producer else '`work/report.md`', text)
                        finish, handover = text.split('## If the task needs another conversation')
                        self.assertEqual('no_research' in finish, role in ('attempt', 'explore'))
                        self.assertEqual('Remove any `no_research` outcome' in handover, role in ('attempt', 'explore'))
                        # Every role finishes on a decision under the ID of the message. A role whose output
                        # the host checks before the decision counts is told of that check.
                        self.assertIn('"request_id": "' + request['id'] + '", "decision": "end", '
                                      '"basis": "task_completed"', finish)
                        self.assertEqual('The host repeats the output check when you decide to finish. If the host '
                                         'resumes the conversation over a fault, the next message gives the fault.'
                                         in finish, role in ('peer', 'review', 'organizer'))
                        self.assertEqual('For a change, check test results for its module lines and folder descriptions, '
                                         'then run `commands.prepare`. A decision alone needs no preparation.'
                                         in finish, role == 'organizer')
                        self.assertEqual('after edits to the proposal.' in finish, role == 'organizer')
                        # A reviewer that hands over is told what its successor starts from, and no further task.
                        self.assertEqual('Your successor starts from `work/report.md` and the work in `output/`, and '
                                         'finds a draft under `work/` where that report names it.' in handover,
                                         role == 'review')
                        self.assertIn('write `output/end-decision.json`', handover)
                        self.assertIn('"basis": "handed_over"', handover)
                        self.assertEqual('both independent sub-reviews' in text, role == 'review')
                        self.assertEqual('a completed advisory examination' in text, role == 'peer')
                        self.assertEqual('Keep the proposal intact until the advisory examination ends. Address its findings. '
                                         'Repeat applicable tests and preparation after edits to the proposal.'
                                         in finish, role == 'organizer')
                        repeated = request_prompt(request, role, RUNTIME.parent / 'resume', provider=provider)
                        self.assertIn('Invalid answer', repeated)
                        self.assertIn(text, repeated)
                        self.assertIn('It’s the `id` in `end-request.json`', text)
                        self.assertIn('Run `commands.check` on your finished output. Fix any errors and check again. '
                                      'Write `output/end-decision.json` with exactly these four fields and your own '
                                      'explanation.', finish)
                        self.assertIn('Use `no_way_forward` only if your role allows you to end with unresolved work. '
                                      'In that case, explain what sustained work on the difficulty and a serious search for '
                                      'alternatives taught you and why you see no meaningful way forward within '
                                      'your assignment. Make the decision your last edit and end the turn.', finish)

    def test_a_message_that_cannot_be_written_leaves_the_turn_running_and_its_request_open(self):
        # The host looks at the stream inside the loop that keeps the turn. When the message cannot be written
        # at such a look, as on a full disk, the error is not the turn's: the CLI works on to its own end. The
        # request that was opened carries the size, so the prompt of the next turn ends with the text of the
        # message, which EndingTests asserts of such a request. Only the file system's answer to the write of
        # the message is stood in for. The stand-in leaves a file that is no message where the message would
        # wait, so that the stand-in CLI ends its wait.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / 'session'
            open_messages(session)
            state = {'role': 'attempt', 'request': None, 'resumptions': 0}

            def not_written(folder, sender, text):
                (folder / 'messages/not-written.json').write_bytes(b'')
                raise OSError('the message could not be written')

            with patch('ending.send_message', side_effect=not_written):
                waiting = self.turn(session, session, [[852_345, None]], 30, state)
            self.assertEqual([path.name for path in waiting], ['not-written.json'])
            self.assertEqual(state['request']['context'], 852_345)
            self.assertEqual(read_json(session / 'end-request.json'), state['request'])


class CancellationTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'the refusal is what Windows answers to a second TerminateProcess')
    def test_a_cli_that_another_caller_is_already_ending_is_not_recorded_as_a_failed_launch(self):
        # kill-session writes CANCEL and terminates the CLI, and the host terminates it too when it sees
        # CANCEL (runner.main, ending.run_turn). Whichever call comes second can find the process already
        # ended by the first, and Windows then refuses it with access denied. Which call comes second is a
        # matter of timing, so only that is stood in for: the real call ends the real CLI, and the host is
        # given the answer the second caller gets. The turn is then a cancelled turn with its exit code,
        # and no launch error is recorded for it.
        import ctypes
        import tempfile
        import runtime_support
        real = runtime_support.WIN.TerminateProcess

        def already_ending(handle, code):
            real(handle, code)
            ctypes.set_last_error(5)  # ERROR_ACCESS_DENIED
            return 0

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'pack.md').write_bytes(b'')
            (folder / 'CANCEL').write_bytes(b'')
            command = {'argv': [sys.executable, '-c', 'import time; time.sleep(120)'], 'cwd': str(folder)}
            with patch.object(runtime_support.WIN, 'TerminateProcess', side_effect=already_ending) as asked:
                result = run_turn(folder, folder, command, {'request': None, 'resumptions': 0})
        self.assertTrue(asked.called)
        self.assertNotIn('launch_error', result)
        self.assertEqual(result['exit_code'], 1)

    def test_an_error_of_the_host_after_the_cli_has_started_is_not_recorded_as_a_failed_launch(self):
        # A CLI that cannot be started is a failed launch, which the runner counts against the model
        # (Runner.finish). Once the CLI runs, an error of the host's own says nothing about the model: the CLI
        # is ended and the error leaves run_turn, so that the host ends with it and the runner collects a lost
        # host. Only the operating system's answer about the started process is stood in for.
        import subprocess
        import tempfile
        state = {'request': None, 'resumptions': 0}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'pack.md').write_bytes(b'')
            missing = {'argv': [str(folder / 'no-such-cli')], 'cwd': str(folder)}
            self.assertIn('launch_error', run_turn(folder, folder, missing, state))
            started = []
            real = subprocess.Popen

            def start(*args, **kwargs):
                started.append(real(*args, **kwargs))
                return started[-1]

            command = {'argv': [sys.executable, '-c', 'import time; time.sleep(120)'], 'cwd': str(folder)}
            with patch('ending.subprocess.Popen', side_effect=start), \
                    patch('ending.process_identity', side_effect=OSError('the process could not be read')), \
                    self.assertRaises(OSError):
                run_turn(folder, folder, command, state)
            self.assertIsNotNone(started[0].poll())


class SessionGateTests(unittest.TestCase):
    # The runner records a host's identity in its state and only then writes GO, so a host that never
    # sees GO starts no CLI the runner could not follow (runtime_support.session_host). The broker's
    # job host keeps the same gate; test_lean_broker tests that one.
    def launch(self, folder, runner):
        # The stand-in CLI only marks that it was started. The policy is the one dispatch writes for every
        # session, with no resumption allowed, so a host that passes the gate runs this one turn and ends.
        write_json(folder / 'launch.json', {'runner': runner, 'command': {
            'argv': [sys.executable, '-c', "open('started', 'w').close()"], 'cwd': str(folder)},
            'end_check': {'maximum': 0, 'role': 'attempt', 'provider': 'codex', 'model': 'stand-in',
                          'instance': str(folder), 'retry_seconds': 60}})
        (folder / 'pack.md').write_bytes(b'')

    def test_host_without_go_exits_on_cancel_or_dead_runner_without_starting_a_cli(self):
        # A failed dispatch, or a restarted runner finding no GO, writes CANCEL (Runner.dispatch, Runner.collect).
        import tempfile
        dead = {'pid': os.getpid(), 'birth': 'a runner that has died'}
        for gate, runner in (('CANCEL', process_identity(os.getpid())), (None, dead)):
            with self.subTest(gate=gate), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                self.launch(folder, runner)
                if gate:
                    (folder / gate).write_bytes(b'')
                self.assertEqual(session_host(folder), 1)
                self.assertFalse((folder / 'started').exists())
                self.assertFalse((folder / 'exit.json').exists())

    def test_a_missing_key_inside_a_host_or_the_archiver_leaves_the_command_as_it_was_raised(self):
        # A session host and the archiver are detached, and host.log and runner/archive.log are all that says why
        # one ended. The failures the command expects, such as a guidance file the host cannot use, it turns
        # into one line of JSON (reference/operations.md). A missing key is a defect of the program, and its name
        # alone would not say where, so it leaves `main` as it was raised and Python writes the call stack to the
        # log, as for the broker's job host (test_lean_broker). The host is given a launch file without the
        # runner's identity, as a runner that loaded other code than the host can write one, and the archiver a
        # runner's state without its jobs.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            instance = Path(tmp)
            write_json(instance / 'instance.json', {'schema': 4})
            folder = instance / 'sessions/s1'
            folder.mkdir(parents=True)
            self.launch(folder, process_identity(os.getpid()))
            launch = read_json(folder / 'launch.json')
            del launch['runner']
            write_json(folder / 'launch.json', launch)
            with self.assertRaisesRegex(KeyError, 'runner'):
                main(['_session', str(folder)])
            self.assertFalse((folder / 'exit.json').exists())
            (instance / 'runner').mkdir()
            write_json(instance / 'runner/state.json', {'schema': 4, 'sessions': {'s1': {'job': 'j1', 'status': 'ended'}}})
            with self.assertRaisesRegex(KeyError, 'jobs'):
                main(['_archive', str(instance)])

    def test_go_written_as_the_runner_dies_still_starts_the_session(self):
        # The runner can die right after writing GO, between the host's look for GO and its look at the
        # runner. The runner's state already names this host, so the host must start the session.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.launch(folder, {'pid': os.getpid(), 'birth': 'a runner that has died'})

            def died_after_go(identity):
                (folder / 'GO').write_bytes(b'go\n')
                return False

            with patch('runtime_support.alive', side_effect=died_after_go):
                self.assertEqual(session_host(folder), 0)
            self.assertTrue((folder / 'started').exists())
            self.assertEqual(read_json(folder / 'exit.json')['exit_code'], 0)


if __name__ == '__main__':
    unittest.main()
