"""Summarize the model usage that the runner reports in `status`.

The totals combine three sets of records. Each covers work the other two omit.

* The runner saves each research session's cumulative usage when it collects the session.
  Use the reported totals for each model, including any native subagents in a Claude
  report. Counting those agents separately would count their work twice.
* A session can launch a separate CLI for an advisory examination or official sub-review.
  Read its last cumulative report from external-usage.jsonl in the launching session's
  folder, even if that session has already ended.
* Search readers and blind descent tests record their usage in runner/search/ledger.jsonl.
  Calls made with --out use a separate ledger outside these totals.

The five breakdowns group the same usage by provider, model, role, purpose and work.
For a separate call, use the role and work of the session that requested it. A peer
repairing a contribution, its reviewer and their examinations and searches can all
contribute to `repair`. A submission specifically for reconciliation counts under
`reconciliation`, including one that follows an earlier repair.

Keep token counts separate by provider. Claude's inputTokens excludes cache reads
(cacheReadInputTokens). Codex's input_tokens includes cached_input_tokens. Add up
the costs as recorded. Each cost is the CLI's own estimate. Where the CLI gave none,
it is an amount calculated from the price stored for the model when the usage was
recorded (retention.calculated_cost). A report recorded without a cost is `unpriced`.
It still contributes tokens.

The `gaps` counts identify known omissions. A session still awaiting collection
counts as `running`. Use `unreported` when there is no usage report and `partial`
when a session lacks a turn report or an external conversation continued after its
last report. These three groups contribute to `unmeasured` in each breakdown.
A partial report can also be `unpriced`.

Each bucket counts distinct source IDs. A session with several models can appear
in several model buckets but only once in the overall count for a given gap.
The `unreadable_lines` count includes only external records that reached the
validator as JSON objects. Missing calls and malformed lines can leave no trace.
"""
from collections import defaultdict
from itertools import chain
from pathlib import Path

from cli_adapter import provider_for_model
from runtime_support import appended_objects


DIMENSIONS = ('provider', 'model', 'role', 'purpose', 'work')
EXTERNAL = 'external-usage.jsonl'


def number(value):
    return value if type(value) in (int, float) else None


def counted_tokens(tokens):
    return {kind: count for kind, count in tokens.items() if type(count) is int} if isinstance(tokens, dict) else {}


def provider_of(model):
    try:
        return provider_for_model(model)
    except ValueError:
        return 'unknown'


def session_sources(state):
    """Yield the usage reported for each model in a session.

    The rows for a session share a source ID. Before collection or in the
    absence of a report, use the configured model to attribute the gap.
    Skip collected sessions whose host never started a turn.
    """
    for sid, session in state['sessions'].items():
        base = {'source': 'session:' + sid, 'session': sid, 'purpose': 'session'}
        used = session.get('usage')
        if used is None:
            yield {**base, 'provider': session['provider'], 'model': session['model'], 'tokens': {}, 'cost_usd': None,
                   'gap': 'running'}
            continue
        if not used['turns']:
            continue
        if used['turns'] == used['turns_without_report']:
            yield {**base, 'provider': session['provider'], 'model': session['model'], 'tokens': {}, 'cost_usd': None,
                   'gap': 'unreported'}
            continue
        # Claude can report zero cost and no per-model entries when it refuses the first request.
        models = used['models'] or {session['model']: used}
        for model, entry in models.items():
            yield {**base, 'provider': session['provider'], 'model': model, 'tokens': entry['tokens'],
                   'cost_usd': entry['cost_usd'], 'gap': 'partial' if used['turns_without_report'] else None}


def external_sources(instance):
    """Return external usage by conversation and a count of malformed records.

    Group by session folder and invocation ID. A CLI can log an invocation before
    it starts, again on completion and again on each resumption. Each report covers
    the conversation so far. Keep the last report and mark it partial if a later
    invocation has no report. If none reported usage, mark the source unreported.

    Read every session folder. A separate process can report before or after the
    runner collects the session that launched it. Count objects with missing or
    invalid fields separately from conversations that never reported usage.
    """
    sources, unreadable = [], 0
    for path in sorted(Path(instance, 'sessions').glob('*/' + EXTERNAL)):
        sid, last, pending = path.parent.name, {}, set()
        for line in appended_objects(path):
            identity, provider, model = line.get('invocation'), line.get('provider'), line.get('model')
            if not (isinstance(identity, str) and identity and isinstance(provider, str) and provider
                    and isinstance(model, str) and model and isinstance(line.get('purpose'), str) and line['purpose']
                    and isinstance(line.get('tokens'), dict) and type(line.get('reported')) is bool
                    and 'cost_usd' in line and (line['cost_usd'] is None or number(line['cost_usd']) is not None)):
                unreadable += 1
                continue
            # A second turn of the same conversation may be interrupted. Count the last cumulative
            # report once, and mark what happened after that report as unmeasured.
            if line['reported']:
                pending.discard(identity)
                last[identity] = line
            else:
                pending.add(identity)
                last.setdefault(identity, line)
        for identity, line in last.items():
            provider, model = line['provider'], line['model']
            sources.append({'source': 'external:' + sid + ':' + identity, 'session': sid, 'provider': provider,
                            'model': model if model.startswith(provider + '/') else provider + '/' + model,
                            'purpose': line['purpose'], 'tokens': counted_tokens(line['tokens']),
                            'cost_usd': number(line['cost_usd']),
                            'gap': ('unreported' if not line['reported'] else 'partial' if identity in pending else None)})
    return sources, unreadable


def search_ledger(instance):
    """Return the search summary and usage sources from the instance ledger.

    A single search or blind descent test can span several runs. Count each key
    once per kind, but add usage over all runs. Each light session contributes
    one source. Summary lines record progress without adding another source.
    The `without_cost` field counts lines without a cost. A reader
    with neither tokens nor a cost counts as unreported. A reader that
    reported usage before a later turn went unreported counts as partial.

    The ledger may not exist yet. runtime_support.appended_objects skips malformed
    lines, including a final record cut off in the middle of a UTF-8 character.
    """
    search = {'searches': 0, 'descent_tests': 0, 'light_sessions': 0, 'cost_usd': 0, 'without_cost': 0,
              'seconds': 0, 'tokens': {}}
    sources = []
    path = Path(instance) / 'runner/search/ledger.jsonl'
    if not path.exists():
        return search, sources
    keys = set()
    for number_of_line, entry in enumerate(appended_objects(path)):
        kind = 'descent_tests' if entry.get('kind') == 'descent-test' else 'searches'
        if (kind, entry.get('key')) not in keys:
            search[kind] += 1
            keys.add((kind, entry.get('key')))
        cost, tokens = number(entry.get('cost_usd')), counted_tokens(entry.get('tokens'))
        if cost is None:
            search['without_cost'] += 1
        else:
            search['cost_usd'] += cost
        if number(entry.get('seconds')) is not None:
            search['seconds'] += entry['seconds']
        model = entry.get('model') if isinstance(entry.get('model'), str) else 'unknown'
        provider = provider_of(model)
        add_tokens(search['tokens'], provider, tokens)
        if type(entry.get('light_sessions')) is int and entry['light_sessions'] > 0:
            search['light_sessions'] += entry['light_sessions']
            sources.append({'source': f'search:{number_of_line}', 'session': entry.get('session'),
                            'provider': provider, 'model': model,
                            'purpose': 'descent_test' if kind == 'descent_tests' else 'search',
                            'tokens': tokens, 'cost_usd': cost,
                            'gap': ('unreported' if not tokens and cost is None else
                                    'partial' if entry.get('partial') is True else None)})
    return search, sources


def search_usage(instance):
    return search_ledger(instance)[0]


def add_tokens(table, provider, tokens):
    if tokens:
        counts = table.setdefault(provider, {})
        for kind, count in tokens.items():
            counts[kind] = counts.get(kind, 0) + count


def attribution(state, sid):
    """Identify the role and type of work of the session that used or requested this call."""
    session = state['sessions'].get(sid)
    if session is None:
        return ('operator' if sid == 'operator' else 'unattributed'), 'other'
    job = state['jobs'].get(session.get('job')) or {}
    submission = (state['pipelines'].get(job.get('pipeline')) or {}).get('submission') or {}
    if submission.get('role') == 'reconciliation':
        work = 'reconciliation'
    elif submission.get('role') == 'review' or submission.get('repair') is True:
        work = 'repair'
    else:
        work = 'other'
    return session['role'], work


def bucket():
    return {'cost_usd': 0, 'tokens': {}, 'unpriced': set(), 'unmeasured': set()}


def add(into, source):
    if source['cost_usd'] is not None:
        into['cost_usd'] += source['cost_usd']
    add_tokens(into['tokens'], source['provider'], source['tokens'])
    if source['gap'] in ('running', 'unreported', 'partial'):
        into['unmeasured'].add(source['source'])
    if source['gap'] not in ('running', 'unreported') and source['cost_usd'] is None:
        into['unpriced'].add(source['source'])


def shown(into):
    # Six decimals: the CLIs' estimates carry the noise of adding up floating-point numbers, and a millionth of
    # a dollar is below anything a reader of these figures decides on.
    return {'cost_usd': round(into['cost_usd'], 6), 'tokens': into['tokens'], 'unpriced': len(into['unpriced']),
            'unmeasured': len(into['unmeasured'])}


def usage(instance, state):
    """Build the usage section of status, including totals, gaps, search figures and breakdowns."""
    external, unreadable = external_sources(instance)
    search, searched = search_ledger(instance)
    total, gaps = bucket(), {'running': set(), 'unreported': set(), 'partial': set()}
    breakdowns = {dimension: defaultdict(bucket) for dimension in DIMENSIONS}
    for source in chain(session_sources(state), external, searched):
        source['role'], source['work'] = attribution(state, source['session'])
        add(total, source)
        for dimension, groups in breakdowns.items():
            add(groups[source[dimension]], source)
        if source['gap']:
            gaps[source['gap']].add(source['source'])
    gaps['unpriced'] = total['unpriced']
    search['cost_usd'] = round(search['cost_usd'], 6)
    return {'cost_usd': round(total['cost_usd'], 6), 'tokens': total['tokens'],
            'gaps': {**{kind: len(names) for kind, names in gaps.items()}, 'unreadable_lines': unreadable},
            'sessions': len(state['sessions']),
            'external_invocations': len({source['source'] for source in external}),
            'search': search,
            **{'by_' + dimension: {value: shown(into) for value, into in sorted(breakdowns[dimension].items())}
               for dimension in DIMENSIONS}}
