import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rotate

FAKE = str(Path(__file__).resolve().parent / 'fake_claude.py')
NOW = 1_800_000_000.0
TOKENS = {name: f'sk-ant-oat01-{name * 40}' for name in 'ABCD'}
ORDINARY = {'accessToken': 'sk-ant-oat01-' + 'L' * 40, 'refreshToken': 'sk-ant-ort01-' + 'R' * 40,
            'expiresAt': 1, 'scopes': ['user:inference', 'user:profile'], 'subscriptionType': 'max'}


def report(five, week, five_reset=NOW + 9000, week_reset=NOW + 300000, refused=None):
    """What the CLI reports for an account: the used share of its two windows, and optionally a refusal."""
    info = {'status': 'allowed', 'rateLimitType': 'five_hour', 'resetsAt': five_reset, 'unifiedWindows': {
        'five_hour': {'utilization': five, 'resetsAt': five_reset, 'status': 'allowed'},
        'seven_day': {'utilization': week, 'resetsAt': week_reset, 'status': 'allowed'}}}
    if refused:
        info.update(status='rejected', rateLimitType=refused, resetsAt=five_reset if refused == 'five_hour' else week_reset)
        info['unifiedWindows'][refused]['status'] = 'rejected'
        return {'refused': True, 'info': info}
    return {'info': info}


def week_only(week, week_reset=NOW + 300000, refused=False):
    """What the CLI reports for an account of a plan without a 5-hour limit: the week alone."""
    status = 'rejected' if refused else 'allowed_warning' if week >= 0.75 else 'allowed'
    window = {'utilization': week, 'resetsAt': week_reset, 'status': status}
    info = {'status': status, 'resetsAt': week_reset, 'rateLimitType': 'seven_day', 'utilization': week,
            'unifiedWindows': {'seven_day': window}}
    return {'refused': True, 'info': info} if refused else {'info': info}


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.live = self.root / 'live' / '.credentials.json'
        self.now = NOW
        os.environ['FAKE_SCENARIO'] = str(self.root / 'scenario.json')
        os.environ['FAKE_CALLS'] = str(self.root / 'calls.jsonl')
        self.tokens('A', 'B', 'C')
        self.install('A')

    def tokens(self, *names):
        (self.root / 'tokens.txt').write_text('# the accounts\n' + ''.join(f'{name} = {TOKENS[name]}\n' for name in names),
                                              encoding='utf-8')

    def install(self, name):
        rotate.write_json(self.live, {'mcpOAuth': {'server': {'token': 'keep-me'}},
                                      'claudeAiOauth': rotate.token_login(TOKENS[name])})

    def scenario(self, **accounts):
        rotate.write_json(self.root / 'scenario.json',
                          {TOKENS.get(name, ORDINARY['accessToken']): value for name, value in accounts.items()})

    def rotator(self, **overrides):
        # No test may reach the do-math runners of this computer: telling them is off unless a test patches it.
        # The thresholds and waits that the tests reason with are fixed here, so that a change of the
        # defaults does not change what a test shows.
        settings = {'live_dir': str(self.root / 'live'), 'claude': [sys.executable, FAKE], 'unblock_tries': 0,
                    'switch_at': {'five_hour': 0.90, 'seven_day': 0.98},
                    'enter_below': {'five_hour': 0.75, 'seven_day': 0.96},
                    'active_poll_seconds': [15, 120], 'idle_poll_seconds': 900}
        settings.update(overrides)
        dry_run = settings.pop('dry_run', False)
        return rotate.Rotator(self.root, settings, clock=lambda: self.now, dry_run=dry_run)

    def live_account(self):
        token = json.loads(self.live.read_text(encoding='utf-8'))['claudeAiOauth']['accessToken']
        return next((name for name, value in TOKENS.items() if value == token), 'login')

    def calls(self):
        path = self.root / 'calls.jsonl'
        if not path.exists():
            return []
        names = {value: name for name, value in TOKENS.items()}
        return [(names.get(row['token'], 'login'), row['via'])
                for row in map(json.loads, path.read_text(encoding='utf-8').splitlines())]


class TokenFile(Case):
    def test_every_form_of_line_is_read_and_a_token_is_never_quoted(self):
        (self.root / 'tokens.txt').write_text(
            f'# note\n\nwork = {TOKENS["A"]}\n{TOKENS["B"]}\nexport CLAUDE_CODE_OAUTH_TOKEN="{TOKENS["C"]}"\n'
            f'work = {TOKENS["D"]}\n{TOKENS["A"]}\nsk-ant-api03-notasubscriptiontoken\nrubbish\n', encoding='utf-8')
        accounts, problems = rotate.read_tokens(self.root / 'tokens.txt')
        self.assertEqual([account.token for account in accounts], [TOKENS[name] for name in 'ABCD'])
        self.assertEqual(accounts[0].name, 'work')
        self.assertTrue(all(account.name == 'acct-' + account.key[:4] for account in accounts[1:]))
        self.assertEqual(len(problems), 5)       # two unusable names, a repeat, an API key, a line with no token
        self.assertFalse(any(token in problem for token in TOKENS.values() for problem in problems))

    def test_a_token_added_to_the_file_is_watched_from_the_next_pass(self):
        self.scenario(A=report(0.1, 0.1), B=report(0.1, 0.1), C=report(0.1, 0.1), D=report(0.2, 0.1))
        rotator = self.rotator()
        rotator.tick()
        self.tokens('A', 'B', 'C', 'D')
        self.now += 5
        rotator.tick()
        self.assertEqual(self.calls().count(('D', 'token')), 1)
        state = json.loads((self.root / 'state.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(entry['name'] for entry in state['accounts'].values()), ['A', 'B', 'C', 'D'])
        self.assertNotIn('sk-ant', json.dumps(state))

    def test_a_missing_file_is_created_with_instructions(self):
        (self.root / 'tokens.txt').unlink()
        self.rotator()
        self.assertIn('claude setup-token', (self.root / 'tokens.txt').read_text(encoding='utf-8'))


class StatusFile(Case):
    def test_every_pass_writes_the_usage_and_the_last_switches_in_words(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.99), C=week_only(0.60))
        rotator = self.rotator()
        rotator.tick()
        text = (self.root / 'status.txt').read_text(encoding='utf-8')
        self.assertIn('* C              no 5-hour limit, seven_day 60% (resets ', text)
        self.assertIn('  A              five_hour 91% (resets ', text)
        self.assertRegex(text, r'\n  \w{3} \d\d:\d\d:\d\d  A -> C\n')
        self.assertNotIn('resets in', text)       # clock times, since the file is read later than it is written
        self.assertNotIn('sk-ant', text)
        # A watcher that is started again still shows the switch, and a later pass gives the new time.
        self.now += 60
        self.rotator().tick()
        later = (self.root / 'status.txt').read_text(encoding='utf-8')
        self.assertIn('  A -> C\n', later)
        self.assertNotEqual(later.splitlines()[1], text.splitlines()[1])

    def test_a_reset_a_week_ahead_is_shown_with_its_date(self):
        line = json.dumps({'type': 'rate_limit_event', 'rate_limit_info': report(0.2, 0.0, week_reset=NOW + 7 * 86400 - 60)['info']})
        text = rotate.describe(rotate.parse_probe(line, '', 0, NOW), NOW, absolute=True)
        self.assertRegex(text, r'^five_hour 20% \(resets \w{3} \d\d:\d\d\), seven_day 0% \(resets \w{3} \d\d \w{3} \d\d:\d\d\)$')

    def test_a_status_file_that_cannot_be_replaced_does_not_stop_the_pass(self):
        (self.root / 'status.txt').mkdir()        # stands for a file that another program holds
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        with self.assertLogs('claude-rotate') as logged:
            rotator = self.rotator()
            rotator.tick()
            self.now += 5
            rotator.tick()
        self.assertEqual(self.live_account(), 'C')
        self.assertEqual(sum('status.txt could not be written' in line for line in logged.output), 1)


class Switching(Case):
    def test_below_the_threshold_nothing_changes(self):
        self.scenario(A=report(0.5, 0.2), B=report(0.1, 0.1), C=report(0.1, 0.1))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'A')

    def test_below_the_threshold_no_better_account_displaces_the_one_in_use(self):
        self.scenario(A=week_only(0.5), B=report(0, 0), C=week_only(0, NOW + 5000))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'A')

    def test_when_its_week_resets_the_account_in_use_gives_way_to_a_sooner_reset(self):
        self.scenario(A=week_only(0.5, NOW + 1000), B=week_only(0, NOW + 200000), C=week_only(0, NOW + 300000))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')
        self.now = NOW + 1021
        self.scenario(A=week_only(0, NOW + 605800), B=week_only(0, NOW + 200000), C=week_only(0, NOW + 300000))
        rotator.tick()
        self.assertEqual(self.live_account(), 'B')

    def test_when_its_week_resets_and_it_still_comes_first_nothing_is_switched(self):
        # B stands for the same account listed twice: it resets at the same time, and its reading shows less usage.
        self.scenario(A=week_only(0.5, NOW + 1000), B=week_only(0.5, NOW + 1000), C=week_only(0, NOW + 700000))
        rotator = self.rotator()
        rotator.tick()
        before = self.live.read_bytes()
        self.now = NOW + 1021
        self.scenario(A=week_only(0.01, NOW + 605800), B=week_only(0, NOW + 605800), C=week_only(0, NOW + 700000))
        with patch.object(rotator, 'switch') as switch:
            rotator.tick()
            self.assertIsNone(rotator.renewed)
            # The order was applied at the reset. An account that comes first later does not displace this one.
            self.now += 1000
            self.scenario(A=week_only(0.01, NOW + 605800), B=week_only(0, NOW + 605800), C=week_only(0, NOW + 5000))
            rotator.tick()
        switch.assert_not_called()
        self.assertEqual(self.live.read_bytes(), before)

    def test_a_week_reset_is_acted_on_later_where_the_better_account_could_not_be_checked(self):
        self.scenario(A=week_only(0.5, NOW + 800), B=week_only(0, NOW + 200000), C=week_only(0.99, NOW + 300000))
        self.rotator().tick()
        self.now = NOW + 821
        self.scenario(A=week_only(0, NOW + 605600), B={'error': 'fetch failed'}, C=week_only(0.99, NOW + 300000))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'A')
        self.now += 60
        self.scenario(A=week_only(0, NOW + 605600), B=week_only(0, NOW + 200000), C=week_only(0.99, NOW + 300000))
        self.rotator().tick()             # a watcher that was started again still knows of the reset
        self.assertEqual(self.live_account(), 'B')

    def test_an_ordinary_login_gives_way_when_its_week_resets_and_is_saved(self):
        rotate.write_json(self.live, {'claudeAiOauth': ORDINARY})
        self.tokens('A')
        self.scenario(login=week_only(0.5, NOW + 1000), A=week_only(0, NOW + 200000))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'login')
        self.now = NOW + 1021
        self.scenario(login=week_only(0, NOW + 605800), A=week_only(0, NOW + 200000))
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')
        self.assertEqual(json.loads((self.root / 'saved-login.json').read_text(encoding='utf-8'))['claudeAiOauth'], ORDINARY)

    def test_five_hour_accounts_are_taken_by_the_sooner_five_hour_reset(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.8, five_reset=NOW + 5000),
                      C=report(0.10, 0.1, week_reset=NOW + 6000))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'B')

    def test_week_only_accounts_are_taken_by_the_sooner_reset(self):
        self.scenario(A=week_only(0.98), B=week_only(0.5, NOW + 100000), C=week_only(0, NOW + 200000))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'B')

    def test_week_only_accounts_that_reset_together_are_taken_by_the_usage_remaining(self):
        self.scenario(A=week_only(0.98), B=week_only(0.5), C=week_only(0.2))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'C')

    def test_the_order_also_holds_among_accounts_above_the_entry_threshold(self):
        self.scenario(A=report(1.0, 0.2, refused='five_hour'), B=report(0.80, 0.1),
                      C=report(0.85, 0.1, five_reset=NOW + 5000))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'C')

    def test_where_the_five_hour_windows_reset_together_the_emptiest_account_becomes_live(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        self.rotator().tick()
        document = json.loads(self.live.read_text(encoding='utf-8'))
        self.assertEqual(document['claudeAiOauth'], rotate.token_login(TOKENS['C']))
        self.assertEqual(document['mcpOAuth'], {'server': {'token': 'keep-me'}})     # the rest of the file is kept
        self.assertEqual(self.calls()[-1], ('C', 'live'))                           # and the new login is tried

    def test_the_weekly_threshold_switches_too(self):
        self.scenario(A=report(0.10, 0.99), B=report(0.10, 0.1), C=report(0.50, 0.1))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'B')

    def test_eligible_five_hour_account_precedes_week_only_account(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.05, 0.1), C=week_only(0.60, NOW + 5000))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'B')

    def test_week_only_fallback_stays_until_its_own_threshold(self):
        self.scenario(A=report(0.97, 0.2), B=report(0, 0.99), C=week_only(0.25))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'C')
        self.now += 200
        rotator.tick()
        self.assertEqual(self.live_account(), 'C')
        self.now = NOW + 9021
        later = self.now + 18000
        self.scenario(A=report(0, 0.2, later), B=report(0, 0.99, later), C=week_only(0.25))
        rotator.tick()
        self.assertEqual(self.live_account(), 'C')            # A has room again, but C has not reached a threshold
        self.now += 200
        self.scenario(A=report(0, 0.2, later), B=report(0, 0.99, later), C=week_only(0.98))
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')

    def test_with_no_room_elsewhere_it_stays_until_the_account_is_refused(self):
        self.scenario(A=report(0.92, 0.2), B=report(0.80, 0.1), C=report(0.85, 0.1))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')
        self.assertIn('no other account has room', rotator.note)
        self.scenario(A=report(1.0, 0.2, refused='five_hour'), B=report(0.80, 0.1), C=report(0.85, 0.1))
        self.now += 200
        rotator.tick()
        self.assertEqual(self.live_account(), 'B')

    def test_when_every_account_is_refused_it_stays_then_moves_at_the_first_reset(self):
        full = report(1.0, 0.5, refused='five_hour')
        self.scenario(A=full, B=full, C=report(0.2, 1.0, refused='seven_day'))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')
        self.assertIn('no token in tokens.txt has room', rotator.note)
        # The condition is logged when it begins and not again on a later pass, though its countdown has changed.
        self.now += 100
        with self.assertNoLogs('claude-rotate', level='ERROR'):
            rotator.tick()
        self.now += 8921
        self.scenario(A=report(1.0, 0.5, five_reset=self.now + 5000, refused='five_hour'),
                      B=report(0.0, 0.5, five_reset=self.now + 18000), C=report(0.2, 1.0, refused='seven_day'))
        rotator.tick()
        self.assertEqual(self.live_account(), 'B')

    def test_a_token_that_no_longer_works_is_passed_over(self):
        self.scenario(A=report(0.95, 0.2), B={'error': 'Failed to authenticate. API Error: 401 OAuth access token is invalid.'},
                      C=report(0.3, 0.1))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'C')
        self.assertTrue(next(reading for reading in rotator.readings.values() if not reading['ok'])['needs_login'])

    def test_a_failing_network_does_not_cause_a_switch(self):
        self.scenario(A=report(0.5, 0.2), B=report(0.1, 0.1), C=report(0.1, 0.1))
        rotator = self.rotator()
        rotator.tick()
        self.scenario(A={'error': 'fetch failed'}, B=report(0.1, 0.1), C=report(0.1, 0.1))
        self.now += 200
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')

    def test_an_ordinary_login_stays_until_its_threshold_and_is_saved_when_replaced(self):
        rotate.write_json(self.live, {'claudeAiOauth': ORDINARY})
        self.scenario(login=report(0.5, 0.1), A=report(0.1, 0.1), B=report(0.2, 0.1), C=report(0.3, 0.1))
        rotator = self.rotator()
        rotator.tick()
        self.assertEqual(self.live_account(), 'login')
        self.assertIn(('login', 'live'), self.calls())
        self.scenario(login=report(0.93, 0.1), A=report(0.1, 0.1), B=report(0.2, 0.1), C=report(0.3, 0.1))
        self.now += 200
        rotator.tick()
        self.assertEqual(self.live_account(), 'A')
        self.assertEqual(json.loads((self.root / 'saved-login.json').read_text(encoding='utf-8'))['claudeAiOauth'], ORDINARY)

    def test_with_nothing_logged_in_a_token_is_installed(self):
        self.live.unlink()
        self.scenario(A=report(0.5, 0.1), B=report(0.2, 0.1), C=report(0.3, 0.1))
        self.rotator().tick()
        self.assertEqual(self.live_account(), 'B')

    def test_a_switch_made_by_hand_is_followed(self):
        self.scenario(A=report(0.1, 0.1), B=report(0.1, 0.1), C=report(0.1, 0.1))
        rotator = self.rotator()
        rotator.tick()
        self.install('B')
        self.now += 10
        rotator.tick()
        self.assertEqual(self.calls()[-1], ('B', 'token'))
        self.assertEqual(json.loads((self.root / 'state.json').read_text(encoding='utf-8'))['active'], 'B')

    def test_a_dry_run_changes_nothing(self):
        self.scenario(A=report(0.95, 0.2), B=report(0.1, 0.1), C=report(0.1, 0.1))
        before = self.live.read_text(encoding='utf-8')
        self.rotator(dry_run=True).tick()
        self.assertEqual(self.live.read_text(encoding='utf-8'), before)

    def test_a_check_never_goes_through_the_live_login_of_a_token(self):
        self.scenario(A=report(0.5, 0.2), B=report(0.1, 0.1), C=report(0.1, 0.1))
        self.rotator().tick()
        self.assertEqual(sorted(self.calls()), [('A', 'token'), ('B', 'token'), ('C', 'token')])


class DoMath(Case):
    def test_after_a_switch_the_runners_are_told(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        with patch('rotate.unblock_do_math', return_value=[]) as told:
            self.rotator(unblock_tries=-1).tick()
        self.assertEqual(self.live_account(), 'C')
        told.assert_called_once_with(rotate.DEFAULTS['process_list_timeout_seconds'], set())

    def test_while_nothing_changes_and_in_a_dry_run_nobody_is_told(self):
        self.scenario(A=report(0.5, 0.2), B=report(0.1, 0.1), C=report(0.1, 0.1))
        with patch('rotate.unblock_do_math', return_value=[]) as told:
            self.rotator(unblock_tries=-1).tick()
            self.scenario(A=report(0.95, 0.2), B=report(0.1, 0.1), C=report(0.1, 0.1))
            self.rotator(unblock_tries=-1, dry_run=True).tick()
        told.assert_not_called()

    def test_when_the_account_in_use_resets_in_place_the_runners_are_told_once(self):
        full = report(1.0, 0.5, refused='five_hour')
        self.scenario(A=full, B=full, C=full)
        with patch('rotate.unblock_do_math', return_value=[]) as told:
            rotator = self.rotator(unblock_tries=-1)
            rotator.tick()
            told.assert_not_called()
            self.now += 9021
            self.scenario(A=report(0.0, 0.5, five_reset=self.now + 18000),
                          B=report(1.0, 0.5, five_reset=self.now + 600, refused='five_hour'),
                          C=report(1.0, 0.5, five_reset=self.now + 600, refused='five_hour'))
            rotator.tick()
            self.assertEqual(self.live_account(), 'A')
            told.assert_called_once_with(rotate.DEFAULTS['process_list_timeout_seconds'], set())
            self.now += 130
            rotator.tick()
            told.assert_called_once_with(rotate.DEFAULTS['process_list_timeout_seconds'], set())

    def test_a_failure_to_tell_the_runners_does_not_stop_the_watch(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        with patch('rotate.unblock_do_math', side_effect=OSError('no process list')), self.assertLogs('claude-rotate'):
            self.rotator(unblock_tries=-1).tick()
        self.assertEqual(self.live_account(), 'C')

    def test_only_a_runner_that_has_read_the_command_is_told(self):
        # Three runners: one whose runner.py has no such command, one that started before its runner.py was last
        # changed, and one that started after. A runner ends on a request it does not know, so only the last is told.
        with_command = ("import json, sys\nCOMMANDS = ('run', 'unblock')\n"
                        "open(__file__ + '.calls', 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
        runners = []
        for name, text, started in (('old', 'COMMANDS = ("run",)\n', 60), ('stale', with_command, -60),
                                    ('current', with_command, 60)):
            script = self.root / name / 'runner.py'
            script.parent.mkdir()
            script.write_text(text, encoding='utf-8')
            runners.append({'python': sys.executable, 'script': str(script), 'instance': str(self.root / name / 'inst'),
                            'started': script.stat().st_mtime + started})
        with patch('rotate.do_math_runners', return_value=runners), self.assertLogs('claude-rotate') as logged:
            told = set()
            self.assertEqual(rotate.unblock_do_math(300, told), [])
        self.assertEqual(told, {runners[2]['instance']})
        self.assertEqual([path.parent.name for path in self.root.glob('*/runner.py.calls')], ['current'])
        self.assertEqual(json.loads((self.root / 'current' / 'runner.py.calls').read_text(encoding='utf-8')),
                         ['unblock', runners[2]['instance'], '--provider', 'claude'])
        self.assertEqual(sum('was not told' in line or 'waits out' in line for line in logged.output), 2)

    def tries(self, setting, passes=4):
        """How often the runners are tried after one switch where every try fails."""
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        with patch('rotate.unblock_do_math', side_effect=OSError('no process list')) as told:
            rotator = self.rotator(unblock_tries=setting)
            for _ in range(passes):
                rotator.tick()
                self.now += 700
        self.assertEqual(self.live_account(), 'C')
        return told.call_count

    def test_without_end_every_failed_try_is_followed_by_another(self):
        self.assertEqual(self.tries(-1), 4)

    def test_with_zero_nothing_is_tried(self):
        self.assertEqual(self.tries(0), 0)

    def test_with_one_a_single_try_is_made(self):
        self.assertEqual(self.tries(1), 1)

    def test_with_a_number_no_more_tries_than_that_are_made(self):
        self.assertEqual(self.tries(3), 3)

    def test_a_later_try_waits_and_survives_a_restart_and_ends_with_success(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        with patch('rotate.unblock_do_math', side_effect=OSError('no process list')) as told:
            self.rotator(unblock_tries=-1).tick()
            self.now += 20
            self.rotator(unblock_tries=-1).tick()         # not due yet
        self.assertEqual(told.call_count, 1)
        with patch('rotate.unblock_do_math', return_value=[]) as told:
            self.now += 20
            rotator = self.rotator(unblock_tries=-1)
            rotator.tick()
            self.now += 700
            rotator.tick()
        self.assertEqual(told.call_count, 1)

    def test_no_try_is_made_once_the_account_in_use_is_refused(self):
        self.tokens('A', 'C')
        self.scenario(A=report(0.91, 0.2), C=report(0.10, 0.1))
        with patch('rotate.unblock_do_math', side_effect=OSError('no process list')) as told:
            rotator = self.rotator(unblock_tries=-1)
            rotator.tick()
            full = report(1.0, 0.2, refused='five_hour')
            self.scenario(A=full, C=full)
            self.now += 1000
            rotator.tick()
        self.assertEqual(told.call_count, 1)
        self.assertIsNone(rotator.untold)

    def test_a_later_try_passes_over_the_runners_already_told(self):
        runners = []
        for name, code in (('works', 0), ('fails', 1)):
            script = self.root / name / 'runner.py'
            script.parent.mkdir()
            script.write_text("import sys\nCOMMANDS = ('run', 'unblock')\n"
                              f"open(__file__ + '.calls', 'a').write('x')\nsys.exit({code})\n", encoding='utf-8')
            runners.append({'python': sys.executable, 'script': str(script), 'instance': name,
                            'started': script.stat().st_mtime + 60})
        told = set()
        with patch('rotate.do_math_runners', return_value=runners):
            for _ in range(2):
                self.assertEqual(rotate.unblock_do_math(300, told), ['fails'])
        self.assertEqual(told, {'works'})
        self.assertEqual((self.root / 'works' / 'runner.py.calls').read_text(encoding='utf-8'), 'x')
        self.assertEqual((self.root / 'fails' / 'runner.py.calls').read_text(encoding='utf-8'), 'xx')

    def test_a_switch_by_command_goes_on_trying_without_holding_the_lock(self):
        rotator = self.rotator(unblock_tries=-1)
        with (patch('rotate.Rotator', return_value=rotator), patch('rotate.time.sleep'),
              patch('rotate.unblock_do_math', side_effect=[OSError('no process list'), []]) as told):
            self.assertEqual(rotate.command_switch(type('Arguments', (), {'name': 'B'})), 0)
            self.assertIsNone(rotator.lock.handle)
        self.assertEqual(self.live_account(), 'B')
        self.assertEqual(told.call_count, 2)

    def test_a_search_that_takes_too_long_is_an_ordinary_failure(self):
        with patch('rotate.subprocess.run', side_effect=rotate.subprocess.TimeoutExpired('powershell', 7)):
            with self.assertRaisesRegex(OSError, 'within 7 seconds'):
                rotate.do_math_runners(7)

    def test_the_search_for_runners_may_take_as_long_as_the_setting_says(self):
        self.scenario(A=report(0.91, 0.2), B=report(0.40, 0.1), C=report(0.10, 0.1))
        with patch('rotate.do_math_runners', return_value=[]) as search:
            self.rotator(unblock_tries=-1, process_list_timeout_seconds=7).tick()
        search.assert_called_once_with(7)
        with patch('rotate.subprocess.run') as run:
            run.return_value.returncode, run.return_value.stdout = 0, b''
            self.assertEqual(rotate.do_math_runners(7), [])
        self.assertEqual(run.call_args.kwargs['timeout'], 7)

    def test_a_command_line_is_split_as_windows_splits_it(self):
        line = r'"C:\Program Files\Py\python.exe" -B "C:\my math\runtime\runner.py" run C:\work\inst --token abc'
        self.assertEqual(rotate.command_line(line), [r'C:\Program Files\Py\python.exe', '-B',
                                                    r'C:\my math\runtime\runner.py', 'run', r'C:\work\inst',
                                                    '--token', 'abc'])


class Schedule(Case):
    def test_an_idle_account_is_checked_again_just_after_its_window_resets(self):
        self.scenario(A=report(0.1, 0.1), B=report(0.3, 0.1, five_reset=NOW + 400), C=report(0.3, 0.1, five_reset=NOW + 9000))
        rotator = self.rotator()
        rotator.tick()
        due = {account.name: rotator.next_probe[account.key] for account in rotator.accounts()[0]}
        self.assertEqual(due['B'], NOW + 420)
        self.assertEqual(due['C'], NOW + 900)
        # The check after the reset is the request that opens the next window.
        self.scenario(A=report(0.1, 0.1), B=report(0.0, 0.1, five_reset=NOW + 18421), C=report(0.3, 0.1))
        self.now = NOW + 421
        rotator.tick()
        self.assertEqual(self.calls().count(('B', 'token')), 2)
        self.assertEqual(self.calls().count(('C', 'token')), 1)

    def test_a_refused_idle_account_is_checked_when_its_limit_resets(self):
        self.scenario(A=report(0.1, 0.1), B=report(1.0, 0.1, five_reset=NOW + 300, refused='five_hour'), C=report(0.1, 0.1))
        rotator = self.rotator()
        rotator.tick()
        due = {account.name: rotator.next_probe[account.key] for account in rotator.accounts()[0]}
        self.assertEqual(due['B'], NOW + 320)

    def test_an_account_without_a_five_hour_limit_is_read_and_checked_at_the_idle_interval(self):
        # An account of a plan without a 5-hour limit reports the week alone. This is the form of a real report.
        self.scenario(A=report(0.1, 0.1), B=week_only(0.95, NOW + 11000), C=report(0.1, 0.1))
        rotator = self.rotator()
        rotator.tick()
        account = next(account for account in rotator.accounts()[0] if account.name == 'B')
        reading = rotator.readings[account.key]
        self.assertEqual(reading['windows'],
                         {'seven_day': {'utilization': 0.95, 'resets_at': NOW + 11000, 'status': 'allowed_warning'}})
        self.assertEqual(rotator.next_probe[account.key], NOW + 900)
        self.assertEqual(rotate.describe(reading, NOW), 'no 5-hour limit, seven_day 95% (resets in 3h03m)')
        # Its next check after the idle wait is the one just after its week resets.
        self.scenario(A=report(0.1, 0.1), B=week_only(0.95, NOW + 1000), C=report(0.1, 0.1))
        self.now = NOW + 900
        rotator.tick()
        self.assertEqual(rotator.next_probe[account.key], NOW + 1020)

    def test_the_active_account_is_checked_sooner_the_faster_it_fills(self):
        self.scenario(A=report(0.30, 0.1), B=report(0.1, 0.1), C=report(0.1, 0.1))
        rotator = self.rotator()
        rotator.tick()
        key = rotator.accounts()[1].key
        self.assertEqual(rotator.next_probe[key], NOW + 60)
        self.now = NOW + 60
        self.scenario(A=report(0.60, 0.1), B=report(0.1, 0.1), C=report(0.1, 0.1))
        rotator.tick()                    # 30 points a minute: the threshold is a minute away
        self.assertAlmostEqual(rotator.next_probe[key], self.now + 20)
        self.now += 20
        rotator.tick()                    # no growth since: the longest wait
        self.assertEqual(rotator.next_probe[key], self.now + 120)
        self.now += 120
        self.scenario(A=report(0.86, 0.1), B=report(0.8, 0.1), C=report(0.8, 0.1))
        rotator.tick()                    # within five points of the threshold: the short wait, whatever the rate
        self.assertEqual(rotator.next_probe[key], self.now + 15)
        self.now += 15
        rotator.tick()
        self.assertEqual(rotator.next_probe[key], self.now + 15)

    def test_the_defaults_leave_an_account_before_it_is_refused_and_enter_below_that(self):
        defaults = rotate.DEFAULTS
        for window in ('five_hour', 'seven_day'):
            self.assertLess(defaults['enter_below'][window], defaults['switch_at'][window])
            self.assertLessEqual(defaults['switch_at'][window], defaults['hard_limit'])
        self.assertLess(defaults['hard_limit'], 1)
        self.assertLessEqual(defaults['active_poll_seconds'][0], defaults['active_poll_seconds'][1])

    def test_a_window_past_its_reset_counts_as_empty(self):
        reading = rotate.parse_probe(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': report(0.99, 0.2)['info']}),
                                     '', 0, NOW)
        table = rotate.DEFAULTS['switch_at']
        self.assertGreaterEqual(rotate.level(reading, NOW, table), 1)
        self.assertLess(rotate.level(reading, NOW + 9001, table), 1)

    def test_a_refusal_whose_reset_time_has_passed_still_counts(self):
        info = report(1.0, 0.2, five_reset=NOW - 5, refused='five_hour')['info']
        reading = rotate.parse_probe(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': info}), '', 1, NOW)
        self.assertTrue(rotate.refused(reading, NOW))

    def test_the_real_report_format_is_read(self):
        line = ('{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","resetsAt":1796332200,'
                '"rateLimitType":"five_hour","overageStatus":"rejected","overageDisabledReason":"org_level_disabled",'
                '"isUsingOverage":false,"unifiedWindows":{"five_hour":{"utilization":0.51,"resetsAt":1796332200,'
                '"status":"allowed"},"seven_day":{"utilization":0.12,"resetsAt":1796374800,"status":"allowed"}}}}')
        reading = rotate.parse_probe(line, '', 0, NOW)
        self.assertTrue(reading['ok'])
        self.assertEqual(reading['windows']['five_hour'], {'utilization': 0.51, 'resets_at': 1796332200.0, 'status': 'allowed'})
        self.assertEqual(reading['windows']['seven_day']['utilization'], 0.12)

    def test_a_success_without_usage_data_is_an_error_but_not_a_login_error(self):
        reading = rotate.parse_probe(json.dumps({'type': 'result', 'is_error': False, 'result': 'ok'}), '', 0, NOW)
        self.assertFalse(reading['ok'])
        self.assertFalse(reading['needs_login'])


if __name__ == '__main__':
    unittest.main()
