"""What `status` shows of what a research used (accounting.usage), from records written as the runtime writes them:
the totals that the runner keeps for each session it collected, the lines that a session's commands append to
external-usage.jsonl for each CLI they launch, and the search ledger."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from accounting import DIMENSIONS, search_usage, usage
from retention import calculated_cost, model_totals
import settings


def tokens(**counts):
    return dict(counts)


def collected(models, turns=1, unreported=0):
    """A session's `usage` as the runner keeps it after collecting the session (retention.usage)."""
    total = {}
    for entry in models.values():
        for kind, count in entry['tokens'].items():
            total[kind] = total.get(kind, 0) + count
    costs = [entry['cost_usd'] for entry in models.values() if entry['cost_usd'] is not None]
    return {'tokens': total, 'cost_usd': sum(costs) if costs else None, 'models': models, 'turns': turns,
            'turns_without_report': unreported}


class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.instance = Path(self.temp.name)
        (self.instance / 'sessions').mkdir()
        self.state = {'sessions': {}, 'jobs': {}, 'pipelines': {}}

    def session(self, sid, role, model='claude/claude-opus-5-5', used=None, submission=None):
        """A session of the state, in a pipeline of its own; `submission` makes that pipeline one that a
        submission opened, as a review's repairs and a reconciliation open one (Runner.take_submission)."""
        pid = 'p' + sid
        self.state['pipelines'][pid] = {'id': pid, **({'submission': submission} if submission else {})}
        self.state['jobs'][sid + ':job'] = {'id': sid + ':job', 'pipeline': pid}
        self.state['sessions'][sid] = {'id': sid, 'role': role, 'job': sid + ':job', 'model': model,
                                       'provider': model.split('/')[0], 'status': 'done',
                                       **({'usage': used} if used is not None else {})}
        (self.instance / 'sessions' / sid).mkdir(exist_ok=True)

    def external(self, sid, *lines, tail=b''):
        folder = self.instance / 'sessions' / sid
        folder.mkdir(exist_ok=True)
        with (folder / 'external-usage.jsonl').open('ab') as out:
            for line in lines:
                out.write((json.dumps(line) + '\n').encode('utf-8'))
            out.write(tail)

    def ledger(self, *lines):
        path = self.instance / 'runner/search/ledger.jsonl'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join(json.dumps(line) + '\n' for line in lines), encoding='utf-8')

    def assertBreakdownsAddUp(self, shown):
        """Each breakdown divides the total: every source stands under exactly one value of each dimension."""
        for dimension in DIMENSIONS:
            rows = shown['by_' + dimension].values()
            self.assertAlmostEqual(sum(row['cost_usd'] for row in rows), shown['cost_usd'], places=6)
            added = {}
            for row in rows:
                for provider, counts in row['tokens'].items():
                    for kind, count in counts.items():
                        added.setdefault(provider, {}).setdefault(kind, 0)
                        added[provider][kind] += count
            self.assertEqual(added, shown['tokens'])

    # -- the session's own report ---------------------------------------------------------------------------

    def test_claude_reports_divide_the_total_cost_among_their_models_and_codex_reports_name_the_session_model(self):
        report = {'total_cost_usd': 3.0, 'usage': {'output_tokens': 7}, 'modelUsage': {
            'claude-opus-5-5': {'inputTokens': 4, 'outputTokens': 90, 'costUSD': 2.5, 'contextWindow': 1000000},
            'claude-haiku-5-5': {'inputTokens': 9, 'outputTokens': 3, 'costUSD': 0.5}}}
        # The top-level `usage` of the event is what the last call used, and it is in modelUsage already.
        self.assertEqual(model_totals(report, 'claude', 'claude/opus'), {
            'claude/claude-opus-5-5': {'tokens': {'inputTokens': 4, 'outputTokens': 90}, 'cost_usd': 2.5},
            'claude/claude-haiku-5-5': {'tokens': {'inputTokens': 9, 'outputTokens': 3}, 'cost_usd': 0.5}})
        # A model whose table gives no cost keeps none, and what the total states beyond the models' costs is put
        # on the model the session was launched on, so that the costs of the models still add up to the total.
        del report['modelUsage']['claude-haiku-5-5']['costUSD']
        self.assertEqual(model_totals(report, 'claude', 'claude/opus'), {
            'claude/claude-opus-5-5': {'tokens': {'inputTokens': 4, 'outputTokens': 90}, 'cost_usd': 2.5},
            'claude/claude-haiku-5-5': {'tokens': {'inputTokens': 9, 'outputTokens': 3}, 'cost_usd': None},
            'claude/opus': {'tokens': {}, 'cost_usd': 0.5}})
        given = {'input_tokens': 100, 'cached_input_tokens': 80, 'cache_write_input_tokens': 0, 'output_tokens': 5,
                 'reasoning_output_tokens': 2}
        self.assertEqual(model_totals({'usage': given}, 'codex', 'codex/gpt-6.2-sol'),
                         {'codex/gpt-6.2-sol': {'tokens': given, 'cost_usd': None}})
        self.assertEqual(model_totals({}, 'claude', 'claude/opus'), {})
        self.assertEqual(model_totals({}, 'codex', 'codex/gpt-6.2-sol'), {})

    def test_a_report_without_a_cost_is_priced_where_the_settings_store_a_price_for_its_model(self):
        from retention import usage as session_usage

        price = {'input': 8, 'cached_input': 0.4, 'cache_write': 10, 'output': 40}
        # Codex counts cached and cache-written input within input_tokens, and reasoning within output_tokens:
        # 300,000 at 8, 600,000 at 0.4, 100,000 at 10 and 50,000 at 40 dollars per million.
        codex = tokens(input_tokens=1_000_000, cached_input_tokens=600_000, cache_write_input_tokens=100_000,
                       output_tokens=50_000, reasoning_output_tokens=20_000)
        self.assertAlmostEqual(calculated_cost(codex, 'codex/example', {'codex/example': price}), 5.64, places=9)
        # Claude counts each kind apart: 1,000,000 at 8 and the rest as above.
        claude = tokens(inputTokens=1_000_000, cacheReadInputTokens=600_000, cacheCreationInputTokens=100_000,
                        outputTokens=50_000)
        self.assertAlmostEqual(calculated_cost(claude, 'claude/example', {'claude/example': price}), 11.24, places=9)
        self.assertIsNone(calculated_cost(codex, 'codex/example', {'codex/other': price}))
        self.assertIsNone(calculated_cost({}, 'codex/example', {'codex/example': price}))

        # A session collected while a price is stored keeps the calculated cost, in total and under its model.
        report = json.dumps({'type': 'turn.completed', 'usage': codex})
        for sid, prices, cost, unpriced in (('spriced', {'codex/example': price}, 5.64, 0), ('splain', {}, None, 1)):
            self.session(sid, 'attempt', model='codex/example')
            folder = self.instance / 'sessions' / sid
            (folder / 'cli.stdout.jsonl').write_text(report, encoding='utf-8')
            used = session_usage(folder, 'codex', 'codex/example', prices)
            for found in (used['cost_usd'], used['models']['codex/example']['cost_usd']):
                self.assertEqual(found is None, cost is None)
                if cost is not None:
                    self.assertAlmostEqual(found, cost, places=9)
            self.state['sessions'] = {sid: {**self.state['sessions'][sid], 'usage': used}}
            shown = usage(self.instance, self.state)
            self.assertAlmostEqual(shown['cost_usd'], cost or 0, places=6)
            self.assertEqual(shown['gaps']['unpriced'], unpriced)

    def test_a_stored_price_needs_a_model_name_and_four_rates(self):
        price = {'input': 8, 'cached_input': 0.4, 'cache_write': 10, 'output': 40}
        self.assertEqual(settings.defaults()['prices'], {})
        self.assertEqual(settings.validate({'prices': {'codex/example': price}})['prices'], {'codex/example': price})
        for given, said in (([], 'prices must be an object'),
                            ({'example': price}, 'Expected codex/<model> or claude/<model>'),
                            ({'codex/example': {**price, 'output': -1}}, 'prices.codex/example needs exactly four rates'),
                            ({'codex/example': {**price, 'output': True}}, 'prices.codex/example needs exactly four rates'),
                            ({'codex/example': {**price, 'output': 10 ** 400}}, 'prices.codex/example needs exactly four rates'),
                            ({'codex/example': {'input': 8, 'output': 40}}, 'prices.codex/example needs exactly four rates'),
                            ({'codex/example': {**price, 'long': 16}}, 'prices.codex/example needs exactly four rates')):
            with self.subTest(given=given), self.assertRaisesRegex(ValueError, said):
                settings.validate({'prices': given})
        # A command of a session reads the map from the file as it stands and takes an invalid one as empty.
        for written, read in (({'codex/example': price}, {'codex/example': price}),
                              ({'codex/example': {'input': 8}}, {}), (None, {})):
            path = self.instance / 'settings.json'
            path.write_text(json.dumps({} if written is None else {'prices': written}), encoding='utf-8')
            self.assertEqual(settings.stored_prices(self.instance), read)

    def test_a_refusal_with_a_reported_cost_of_zero_has_no_usage_gap(self):
        from retention import usage as session_usage

        model = 'claude/claude-fable-5-2'
        self.session('sreview', 'review', model=model)
        folder = self.instance / 'sessions/sreview'
        event = {'type': 'result', 'is_error': True, 'api_error': 'usage_limit_reached',
                 'total_cost_usd': 0, 'modelUsage': {}}
        (folder / 'cli.stdout.jsonl').write_text(json.dumps(event), encoding='utf-8')
        self.state['sessions']['sreview']['usage'] = session_usage(folder, 'claude', model, {})
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['gaps']['unreported'], 0)
        self.assertEqual(shown['by_model'][model],
                         {'cost_usd': 0, 'tokens': {}, 'unmeasured': 0, 'unpriced': 0})

    def test_an_empty_terminal_event_preserves_the_previous_report(self):
        from examine import turn_result
        from retention import usage as session_usage

        self.session('sreader', 'review', model='codex/example')
        folder = self.instance / 'sessions/sreader'
        later = folder / 'turns/0001'
        later.mkdir(parents=True)
        first = {'type': 'turn.completed', 'usage': {'output_tokens': 40}}
        (folder / 'cli.stdout.jsonl').write_text(json.dumps(first), encoding='utf-8')
        stream = later / 'cli.stdout.jsonl'
        empty = '{"type":"turn.completed"}'
        stream.write_text(empty, encoding='utf-8')
        self.assertIsNone(turn_result(stream, 'codex')[1])
        self.state['sessions']['sreader']['usage'] = session_usage(folder, 'codex', 'codex/example', {})
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['tokens'], {'codex': {'output_tokens': 40}})
        self.assertEqual((shown['gaps']['partial'], shown['gaps']['unreported']), (1, 0))
        stream.write_text(json.dumps(first) + '\n' + empty, encoding='utf-8')
        self.assertEqual(turn_result(stream, 'codex')[1], ({'output_tokens': 40}, None))
        stream.write_text('{"type":"turn.completed","usage":{"output_tokens":0}}', encoding='utf-8')
        self.assertEqual(turn_result(stream, 'codex')[1], ({'output_tokens': 0}, None))

    def test_a_session_counts_once_under_each_model_it_used_and_what_it_did_not_report_is_a_gap(self):
        opus = {'tokens': tokens(inputTokens=10, outputTokens=100, cacheReadInputTokens=5000), 'cost_usd': 4.0}
        haiku = {'tokens': tokens(inputTokens=50, outputTokens=5), 'cost_usd': 0.125}
        sol = {'tokens': tokens(input_tokens=9000, cached_input_tokens=8000, output_tokens=60), 'cost_usd': None}
        # A session with a native sub-agent: the sub-agent's model is in the session's report, and its
        # conversation, which the runner copies into the session folder, is no source of its own.
        self.session('sattempt', 'attempt', used=collected({'claude/claude-opus-5-5': opus,
                                                            'claude/claude-haiku-5-5': haiku}, turns=2))
        sub = self.instance / 'sessions/sattempt/transcript-x/subagents'
        sub.mkdir(parents=True)
        (sub / 'agent-1.jsonl').write_text(json.dumps({'type': 'result', 'total_cost_usd': 9.0}), encoding='utf-8')
        self.session('sreview', 'review', model='codex/gpt-6.2-sol',
                     used=collected({'codex/gpt-6.2-sol': sol}, turns=3, unreported=1))
        self.session('sexplore', 'explore', used=collected({}, turns=2, unreported=2))
        self.session('sstarted', 'organizer', used=collected({}, turns=0))
        self.session('srunning', 'peer')
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['cost_usd'], 4.125)
        self.assertEqual(shown['tokens'], {
            'claude': {'inputTokens': 60, 'outputTokens': 105, 'cacheReadInputTokens': 5000},
            'codex': {'input_tokens': 9000, 'cached_input_tokens': 8000, 'output_tokens': 60}})
        # The review's last turn left no report, so its figures stop at the report before; the explorer's turns
        # left none at all; the peer has not been collected. The organizer's host started no turn: it used nothing.
        self.assertEqual(shown['gaps'], {'running': 1, 'unreported': 1, 'partial': 1, 'unpriced': 1,
                                         'unreadable_lines': 0})
        self.assertEqual(shown['by_model']['claude/claude-haiku-5-5'],
                         {'cost_usd': 0.125, 'tokens': {'claude': haiku['tokens']}, 'unpriced': 0, 'unmeasured': 0})
        self.assertEqual(shown['by_role']['review'],
                         {'cost_usd': 0, 'tokens': {'codex': sol['tokens']}, 'unpriced': 1, 'unmeasured': 1})
        self.assertEqual(shown['by_role']['explore'], {'cost_usd': 0, 'tokens': {}, 'unpriced': 0, 'unmeasured': 1})
        self.assertEqual(shown['by_role']['peer'], {'cost_usd': 0, 'tokens': {}, 'unpriced': 0, 'unmeasured': 1})
        self.assertNotIn('organizer', shown['by_role'])
        self.assertEqual(shown['by_provider']['claude']['cost_usd'], 4.125)
        self.assertEqual((shown['sessions'], shown['external_invocations']), (5, 0))
        self.assertBreakdownsAddUp(shown)

    # -- what a session launched ----------------------------------------------------------------------------

    def test_each_external_conversation_counts_once_by_its_last_report_and_one_that_never_reported_is_a_gap(self):
        self.session('speer', 'peer', used=collected({'claude/claude-opus-5-5': {
            'tokens': tokens(outputTokens=10), 'cost_usd': 1.0}}))
        sol = {'provider': 'codex', 'model': 'gpt-6.2-sol', 'purpose': 'adversarial'}
        opus = {'provider': 'claude', 'model': 'claude/claude-opus-5-5', 'purpose': 'adversarial'}
        self.external(
            'speer',
            # The examination on Sol: a line before the CLI starts, its report when it ends, and a follow-up that
            # resumed the same conversation, whose report includes the call before it.
            {'invocation': 'a1', **sol, 'tokens': {}, 'cost_usd': None, 'reported': False},
            {'invocation': 'a1', **sol, 'tokens': {'input_tokens': 500, 'output_tokens': 20}, 'cost_usd': None,
             'reported': True},
            {'invocation': 'a1', **sol, 'tokens': {'input_tokens': 900, 'output_tokens': 30}, 'cost_usd': None,
             'reported': True},
            # A second examination, on Opus, whose line of the start comes again after its report, as from a
            # command that was given once more for the same conversation and then interrupted. Count the earlier report and flag the gap.
            {'invocation': 'a2', **opus, 'tokens': {'outputTokens': 40}, 'cost_usd': 0.75, 'reported': True},
            {'invocation': 'a2', **opus, 'tokens': {}, 'cost_usd': None, 'reported': False},
            # A third, whose session was ended while its CLI ran: nobody reported what it used.
            {'invocation': 'a3', **opus, 'tokens': {}, 'cost_usd': None, 'reported': False},
            # A line without the fields of the contract.
            {'invocation': 'a4', 'provider': 'claude', 'purpose': 'adversarial', 'tokens': {}, 'reported': True},
            # A line that its writer did not finish is no line.
            tail=b'{"invocation": "a5", "provider": "cla')
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['cost_usd'], 1.75)
        self.assertEqual(shown['tokens'], {'claude': {'outputTokens': 50},
                                           'codex': {'input_tokens': 900, 'output_tokens': 30}})
        self.assertEqual(shown['external_invocations'], 3)
        self.assertEqual(shown['gaps'], {'running': 0, 'unreported': 1, 'partial': 1, 'unpriced': 1,
                                         'unreadable_lines': 1})
        self.assertEqual(shown['by_purpose'], {
            'adversarial': {'cost_usd': 0.75, 'tokens': {'claude': {'outputTokens': 40},
                                                         'codex': {'input_tokens': 900, 'output_tokens': 30}},
                            'unpriced': 1, 'unmeasured': 2},
            'session': {'cost_usd': 1.0, 'tokens': {'claude': {'outputTokens': 10}}, 'unpriced': 0, 'unmeasured': 0}})
        # A model named without its provider is named with it, as the settings name models.
        self.assertEqual(set(shown['by_model']), {'claude/claude-opus-5-5', 'codex/gpt-6.2-sol'})
        self.assertEqual(shown['by_role']['peer']['cost_usd'], 1.75)
        self.assertBreakdownsAddUp(shown)

    def test_an_absent_cost_is_unreadable_but_a_null_cost_preserves_the_reported_tokens(self):
        entry = {'provider': 'codex', 'model': 'gpt-6.2-sol', 'purpose': 'subreview',
                 'tokens': {'input_tokens': 3}, 'reported': True}
        self.external('sreview', {**entry, 'invocation': 'missing'},
                      {**entry, 'invocation': 'valid', 'cost_usd': None})
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['external_invocations'], 1)
        self.assertEqual(shown['tokens'], {'codex': {'input_tokens': 3}})
        self.assertEqual(shown['gaps'], {'running': 0, 'unreported': 0, 'partial': 0,
                                         'unpriced': 1, 'unreadable_lines': 1})
        self.assertBreakdownsAddUp(shown)

    def test_external_use_is_counted_while_its_session_runs_and_after_the_session_was_collected(self):
        line = {'provider': 'claude', 'model': 'claude-opus-5-5', 'purpose': 'subreview',
                'tokens': {'outputTokens': 5}, 'cost_usd': 0.5, 'reported': True}
        self.session('sreview', 'review')  # not yet collected
        self.external('sreview', {'invocation': 'r1', **line})
        shown = usage(self.instance, self.state)
        self.assertEqual((shown['cost_usd'], shown['gaps']['running']), (0.5, 1))
        self.assertEqual(shown['by_role']['review']['unmeasured'], 1)
        # The session is collected; a sub-review it had launched ends afterwards and appends its line.
        self.state['sessions']['sreview']['usage'] = collected({'claude/claude-opus-5-5': {
            'tokens': tokens(outputTokens=1), 'cost_usd': 2.0}})
        self.external('sreview', {'invocation': 'r2', **line, 'cost_usd': 0.25})
        shown = usage(self.instance, self.state)
        self.assertEqual((shown['cost_usd'], shown['gaps']['running'], shown['external_invocations']), (2.75, 0, 2))
        # A folder that no session of the state names, as one that a submission was copied into, is read as
        # well, and what it holds is unattributed.
        self.external('sorphan', {'invocation': 'o1', **line})
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['by_role']['unattributed']['cost_usd'], 0.5)
        self.assertBreakdownsAddUp(shown)

    def test_repairs_and_reconciliations_hold_everything_their_sessions_used_and_launched(self):
        one = lambda cost: collected({'claude/claude-opus-5-5': {'tokens': tokens(outputTokens=1), 'cost_usd': cost}})
        self.session('sreview', 'review', used=one(8.0))
        # A peer and the review of what a review wanted repaired; a reconciliation; the reconciliation that
        # follows up a repair; and the review of a repair that a submission marks as one (submission.repair).
        self.session('srepairpeer', 'peer', used=one(2.0), submission={'role': 'review', 'task': 'p1'})
        self.session('srepairreview', 'review', used=one(3.0), submission={'role': 'review', 'task': 'p1'})
        self.session('sreconcile', 'peer', used=one(1.0), submission={'role': 'reconciliation', 'task': 'p2'})
        self.session('sreconcilerepair', 'peer', used=one(0.5),
                     submission={'role': 'reconciliation', 'task': 'p3', 'repair': True})
        self.session('smarked', 'review', used=one(0.25), submission={'role': 'operator', 'task': 'p4', 'repair': True})
        self.external('srepairreview', {'invocation': 'x', 'provider': 'codex', 'model': 'gpt-6.2-sol',
                                        'purpose': 'subreview', 'tokens': {'input_tokens': 7}, 'cost_usd': None,
                                        'reported': True})
        self.external('srepairpeer', {'invocation': 'y', 'provider': 'claude', 'model': 'claude-opus-5-5',
                                      'purpose': 'adversarial', 'tokens': {'outputTokens': 2}, 'cost_usd': 0.125,
                                      'reported': True})
        self.ledger({'kind': 'search', 'key': 's-1', 'session': 'srepairpeer', 'model': 'claude/sonnet',
                     'light_sessions': 1, 'tokens': {'inputTokens': 3}, 'cost_usd': 0.0625, 'seconds': 1})
        shown = usage(self.instance, self.state)
        self.assertEqual({work: row['cost_usd'] for work, row in shown['by_work'].items()},
                         {'other': 8.0, 'reconciliation': 1.5, 'repair': 5.4375})
        self.assertEqual(shown['by_work']['repair']['tokens']['codex'], {'input_tokens': 7})
        self.assertEqual({purpose: row['cost_usd'] for purpose, row in shown['by_purpose'].items()},
                         {'adversarial': 0.125, 'search': 0.0625, 'session': 14.75, 'subreview': 0})
        self.assertEqual(shown['by_role']['review']['cost_usd'], 11.25)
        self.assertBreakdownsAddUp(shown)

    # -- searches and blind descent tests -------------------------------------------------------------------

    def test_light_sessions_are_counted_under_their_model_and_the_session_that_asked(self):
        self.session('sattempt', 'attempt', used=collected({}, turns=0))
        claude = {'model': 'claude/sonnet', 'effort': 'low'}
        self.ledger(
            {'kind': 'search', 'key': 's-a', 'session': 'sattempt', **claude, 'light_sessions': 1,
             'tokens': {'inputTokens': 10}, 'cost_usd': 0.5, 'seconds': 4},
            # The second reader of the same search, on Codex, which reports no cost.
            {'kind': 'search', 'key': 's-a', 'session': 'sattempt', 'model': 'codex/gpt-6.1-terra', 'effort': 'medium',
             'light_sessions': 1, 'tokens': {'input_tokens': 30, 'cached_input_tokens': 20}, 'cost_usd': None,
             'seconds': 6},
            # A light session whose CLI left no report, and the line that closes the run, which adds no use.
            {'kind': 'search', 'key': 's-a', 'session': 'sattempt', **claude, 'light_sessions': 1, 'tokens': {},
             'cost_usd': None, 'seconds': 2},
            {'kind': 'search', 'key': 's-a', 'session': 'sattempt', **claude, 'light_sessions': 0, 'tokens': {},
             'cost_usd': 0, 'seconds': 0, 'read': {'parts': 1, 'parts_not_read': 0}},
            {'kind': 'descent-test', 'key': 't-a', 'session': 'operator', **claude, 'light_sessions': 1,
             'tokens': {'inputTokens': 1}, 'cost_usd': 0.25, 'seconds': 1})
        self.assertEqual(search_usage(self.instance), {
            'searches': 1, 'descent_tests': 1, 'light_sessions': 4, 'cost_usd': 0.75, 'without_cost': 2, 'seconds': 13,
            'tokens': {'claude': {'inputTokens': 11}, 'codex': {'input_tokens': 30, 'cached_input_tokens': 20}}})
        shown = usage(self.instance, self.state)
        self.assertEqual(shown['search'], search_usage(self.instance))
        self.assertEqual(shown['gaps'], {'running': 0, 'unreported': 1, 'partial': 0, 'unpriced': 1,
                                         'unreadable_lines': 0})
        self.assertEqual(shown['by_purpose'], {
            'descent_test': {'cost_usd': 0.25, 'tokens': {'claude': {'inputTokens': 1}}, 'unpriced': 0,
                             'unmeasured': 0},
            'search': {'cost_usd': 0.5, 'tokens': {'claude': {'inputTokens': 10},
                                                   'codex': {'input_tokens': 30, 'cached_input_tokens': 20}},
                       'unpriced': 1, 'unmeasured': 1}})
        self.assertEqual({role: row['cost_usd'] for role, row in shown['by_role'].items()},
                         {'attempt': 0.5, 'operator': 0.25})
        self.assertEqual(set(shown['by_model']), {'claude/sonnet', 'codex/gpt-6.1-terra'})
        self.assertBreakdownsAddUp(shown)

    def test_an_instance_that_has_used_nothing_shows_nothing_and_no_gap(self):
        self.assertEqual(usage(self.instance, self.state), {
            'cost_usd': 0, 'tokens': {}, 'sessions': 0, 'external_invocations': 0,
            'gaps': {'running': 0, 'unreported': 0, 'partial': 0, 'unpriced': 0, 'unreadable_lines': 0},
            'search': {'searches': 0, 'descent_tests': 0, 'light_sessions': 0, 'cost_usd': 0, 'without_cost': 0,
                       'seconds': 0, 'tokens': {}},
            'by_provider': {}, 'by_model': {}, 'by_role': {}, 'by_purpose': {}, 'by_work': {}})


if __name__ == '__main__':
    unittest.main()
