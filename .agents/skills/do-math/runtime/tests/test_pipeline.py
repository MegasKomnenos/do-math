import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_index
from canon import Canon
from cli_adapter import Command, provider_for_model
from knowledge import replay
from lean_broker import Paths, job_record, terminate_tree
from runner import Runner
from runtime_support import alive, appended_objects, git, process_identity, read_json, write_json
from support import InstanceCase, examiner_cli, light_command_file


HERE = Path(__file__).resolve().parent


class PipelineTests(InstanceCase):
    @staticmethod
    def cleanup_runner(engine):
        handles = [*engine.hosts.values(), engine.archiver, engine.broker]
        for handle in handles:
            if handle is None:
                continue
            identity = process_identity(handle.pid)
            if alive(identity):
                terminate_tree(identity['pid'])
            handle.wait(timeout=10)

    @staticmethod
    def command(cli, model, effort, cwd, servers=None):
        return Command(provider_for_model(model), [sys.executable, '-B', str(HERE / 'pipeline_cli.py')], Path(cwd))

    def light_reader(self):
        """The stand-in for the Claude CLI of a light session (tests/light_cli.py), as a command file that the
        settings can name: (the command file, the folder in which the stand-in records its calls).

        The scripted peer adds the module Small.Step and takes the blind descent test on its line by the
        command a session has. The reader of that test is a light session, and this one opens Small.Step for
        every purpose it is given."""
        scenario = self.root / 'reader'
        scenario.mkdir()
        write_json(scenario / 'script.json', [{'system': 'BEGIN LEVEL', 'answer': json.dumps(
            {'answers': [{'purpose': 1, 'open': ['Small.Step']}]})}])
        cli = light_command_file(self.root, scenario)
        return cli, scenario

    def test_full_pipeline_formalizes_and_drains_followups(self):
        cli, scenario = self.light_reader()
        config = read_json(self.instance / 'settings.json')
        config.update(max_sessions=2, organizer_every_records=1,
                      # A resumed turn is launched by the session host with the configured CLI, which
                      # the stand-in below does not replace; test_ending covers end reconsideration. The Claude
                      # CLI that the settings name is the reader of the blind descent test and nothing else here.
                      max_end_resumptions=0, cli={**config['cli'], 'claude': str(cli)})
        # The examiner of every peer and organizer is the first of the adversarial models, a Codex model, and the
        # Codex CLI that the settings name is the stand-in tests/examiner_cli.py.
        examiners = self.root / 'examiner'
        examiners.mkdir()
        config['cli']['codex'] = examiner_cli(self.root, examiners, 'codex')
        write_json(self.instance / 'settings.json', config)
        runner = Runner(self.instance, self.skill)
        self.addCleanup(self.cleanup_runner, runner)
        deadline = time.monotonic() + 300  # a guard against a hung runner; an idle machine finishes in a fraction
        with patch('runner.worker_command', side_effect=self.command):
            # The scripted producer knows one argument. Launch it and the exploration together.
            # Other attempts may now choose that same objective, so space further launches beyond this run.
            self.assertFalse(runner.tick())
            self.assertCountEqual([session['role'] for session in runner.state['sessions'].values()],
                                  ['attempt', 'explore'])
            write_json(self.instance / 'settings.json', {**config, 'launch_interval': 600})
            while time.monotonic() < deadline:
                if runner.tick():
                    break
                time.sleep(.1)
            else:
                self.fail(f'Runner did not reach exit before the deadline. '
                          f'archive_due={runner.archive_due}, state={runner.state}')
        self.assertTrue(runner.state['finished'], runner.state)
        model = replay(self.instance)
        self.assertEqual(model['root_state'], 'formal_proved')
        root = model['elements']['Small.root']
        self.assertEqual((root['standing'], root['settled'], root['formal'], root['lean_proof']),
                         ('accepted', True, True, 'complete'))
        self.assertEqual(model['remaining'], [])
        self.assertTrue(all(p['stage'] == 'done' for p in runner.state['pipelines'].values()))
        roles = {s['role'] for s in runner.state['sessions'].values()}
        self.assertTrue({'attempt', 'peer', 'review', 'formalizer', 'explore', 'organizer'} <= roles)
        # Every peer and every organizer had its output examined on the first adversarial model before the runner
        # took its output, in one call for a peer and two for an organizer, whose examiner investigates first. What
        # each call used is in the session's external-usage.jsonl, which stays beside the work that the runner
        # archives once the pipeline is done.
        expected_calls = []
        for sid, session in runner.state['sessions'].items():
            if session['role'] not in ('peer', 'organizer'):
                continue
            ledger = runner.session_dir(sid) / 'external-usage.jsonl'
            if session['status'] == 'failed' and not ledger.exists():
                # An interrupted session may never have reached examination.
                # Its successor must have completed the job.
                self.assertEqual(runner.state['jobs'][session['job']]['status'], 'done')
                continue
            lines = list(appended_objects(ledger))
            self.assertTrue(lines, sid)
            last = lines[-1]
            self.assertEqual((last['model'], last['purpose'], last['reported']),
                             ('codex/gpt-6.2-sol', 'adversarial', True), sid)
            self.assertEqual({line['invocation'] for line in lines}, {last['invocation']}, sid)
            self.assertTrue(last['invocation'].startswith(sid + '/'), sid)
            folder = (self.instance / 'sessions' / last['invocation']).resolve()
            expected_calls.append((folder, 1, False))
            if session['role'] == 'organizer':
                expected_calls.append((folder, 2, True))
        calls = [read_json(path) for path in examiners.glob('calls/*.json')]
        self.assertCountEqual([(Path(call['cwd']).resolve(), call['turn'], call['resumed']) for call in calls],
                              expected_calls)
        self.assertEqual(sum(s['role'] == 'attempt' for s in runner.state['sessions'].values()), 1)
        # Each session ended at the configured limit of resumptions, not through a failed resumption. The limit
        # here allows no resumed turn, so no session was asked for the decision on which it would end, and the
        # runner took the output of each peer, review and organizer when it passed the transport check.
        self.assertEqual({s['end_check']['authorization']['basis'] for s in runner.state['sessions'].values()
                          if s['status'] != 'failed'}, {'resumption_limit'})
        # The real dispatch assigns q0 to an explorer, and the question that its peer proposes reaches the
        # frontier through the actual checks and review. The organizer writes the understanding so far of q0.
        held = [read_json(self.instance / 'sessions' / sid / 'declaration.json')['question']
                for sid, s in runner.state['sessions'].items()
                if s['role'] == 'explore' and (self.instance / 'sessions' / sid / 'declaration.json').is_file()]
        self.assertIn(('q0', 'runner'), [(q['id'], q['by']) for q in held])
        self.assertTrue(any(q['origin'] == 'change' for q in model['questions'].values()))
        canon = Canon(self.instance)
        self.assertEqual((canon.questions / 'q0.md').read_text(encoding='utf-8'),
                         'The sum grows by one odd number at a time.\n')
        # The first proof was informal and named what it rests on; the formal one replaced it in place, and
        # what it replaced is in the history. The approach that came with the first proof stays with the root,
        # which that proof settled, with review's commentary on it.
        source = (canon.lean / 'Small/Root.lean').read_text(encoding='utf-8')
        self.assertIn('public import Small.Step', source)
        self.assertNotIn('sorry', source)
        self.assertTrue(model['elements']['Small.root']['settled'])
        revision = model['changes'][root['verdict']['change']]['sequence']
        previous = (canon.history / 'Small/root' / f'{revision:06d}-proof.md').read_text(encoding='utf-8')
        self.assertIn(root['verdict']['change'], previous)
        self.assertIn('+  have step := oddSum_succ\n+  sorry', previous)
        self.assertIn('-  induction n with', previous)
        self.assertTrue((canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8').endswith(
            '): The text records what the work established.\n'))
        self.assertFalse((canon.lean / 'DoMathExtract.lean').exists())
        # The earlier review also compiled a proof, that of Small.oddSum_succ.
        # Check the build of the reviewer who confirmed the final proof of Small.root.
        published = self.instance / 'knowledge/changes' / root['verdict']['change']
        reviewer = read_json(published / 'provenance.json')['review_session']
        verified = read_json(published / 'verify.json')
        self.assertIs(verified['ok'], True)
        assigned = read_json(runner.session_dir(reviewer) / 'input.json')['task']
        self.assertEqual(verified['tree'], read_json(Path(assigned['candidate']) / 'prepared.json')['tree'])
        self.assertEqual(verified['entries']['Small.root']['lean_proof'], 'complete')
        self.assertEqual(verified['build'], read_json(published / 'assessment.json')['formal_check']['build'])
        build = job_record(Paths(self.instance), verified['build'])
        self.assertEqual((build['session'], build['status']), (reviewer, 'finished'))
        self.assertEqual(build['modules']['Small.Root']['status'], 'finished')
        # The peer that added the module Small.Step wrote its line and took the blind descent test on it, by
        # the command a session has, before `prepare` accepted the change: one light session read the level.
        # The canon carries the line as tested, and the index shows it.
        line = (canon.root / 'descriptions/modules/Small/Step.md').read_text(encoding='utf-8')
        self.assertEqual(line, 'The passage from n terms of the sum of odd numbers to n + 1 terms, the step of an '
                               'induction on it.\n')
        described = canon_index.read_summary(self.instance)['modules']
        self.assertEqual((sorted(described), described['Small.Step']['tested'], described['Small.Step']['text'] + '\n'),
                         (['Small.Step'], True, line))
        calls = [read_json(path) for path in (scenario / 'calls').glob('*.json')]
        self.assertEqual(len(calls), 1)
        self.assertIn('BEGIN LEVEL\nThe top of the library Small.\n', calls[0]['system'])
        self.assertIn('- Small.Step\n  ' + line, calls[0]['system'])
        code, text = self.command_line('index', self.instance)
        self.assertEqual(code, 0, text)
        self.assertIn('- Small.Step · 1 element — ' + line, text)
        self.assertIn('- Small.Step · 1 element — ' + line, (self.instance / 'knowledge/folders.md').read_text(encoding='utf-8'))

        def published_bytes():
            return {p.relative_to(self.instance).as_posix(): p.read_bytes()
                    for name in ('knowledge/events', 'knowledge/changes', 'knowledge/reviews',
                                 'knowledge/organizations', 'canon')
                    for p in (self.instance / name).rglob('*') if p.is_file()}

        frozen = published_bytes()
        history = git(self.instance, 'log', '--format=%H', '--', 'knowledge', 'canon')
        restarted = Runner(self.instance, self.skill)
        self.addCleanup(self.cleanup_runner, restarted)
        with patch('runner.worker_command', side_effect=self.command):
            self.assertTrue(restarted.tick())
        self.assertEqual(frozen, published_bytes())
        self.assertEqual(history, git(self.instance, 'log', '--format=%H', '--', 'knowledge', 'canon'))
        # Registered cleanups also run if a tick or assertion above fails.


if __name__ == '__main__':
    unittest.main()
