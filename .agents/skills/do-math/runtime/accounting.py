"""What a research has used, as the processes that did its work reported it: the `usage` that `status` shows.

Three kinds of record are read, and each process that used a model stands in exactly one of them.

- A session of the runner: the totals that the runner kept in its state when it collected the session
  (retention.usage). They come from the last report of the session's CLI, which covers the whole conversation,
  its earlier turns and, on Claude, its native sub-agents. A sub-agent's conversation is never counted apart.
- A CLI that a session launched as a process of its own, an adversarial examination or an official sub-review:
  the lines of external-usage.jsonl in the folder of the session that launched it. Its use is in no report of
  that session, so it is added once here.
- A light session of a search or of a blind descent test: its line in runner/search/ledger.jsonl.

Each such process is one source. A source is put under one value of each of five dimensions, and each breakdown
adds up every source once, so the figures of a breakdown add up to the total:

- `provider` and `model`: the model as its report names it. A Claude session reports the use of each model
  it used, its sub-agents' models among them, and is counted under each. Where no report names a model, the
  configured one stands.
- `role`: the role of the session that used the model or launched the process, `operator` for what the
  operator asked for, and `unattributed` where no session of the state is named.
- `purpose`: `session` for a session's own conversation, `adversarial` and `subreview` for the processes it
  launched, as their lines name them, `search` and `descent_test` for light sessions.
- `work`: `repair` where the session belongs to a pipeline that carries what a review wanted repaired,
  `reconciliation` where it belongs to one that reconciles a candidate with an intervening publication, and
  `other` elsewhere. A source is put under the work of the session that used it or launched it, so `repair`
  holds the repair peers and their reviews with their examinations, sub-reviews and searches.

What is not in the figures is counted, not estimated. `gaps` counts the sources of each kind:

- `running`: a session that the runner has not collected yet, which has no totals.
- `unreported`: a source that used a model and left no report of it: a session whose every turn ended without
  one, an external process with no completed report, a light session without a report.
- `partial`: a session with a missing turn report, or an external conversation interrupted after a report. Its totals are those of its last
  report, and what it used after that is in none of the figures.
- `unpriced`: a source whose report gives tokens and no cost, as every report of Codex does. Its tokens are
  counted, and its cost is in no `cost_usd`.
- `unreadable_lines`: a line of an external-usage.jsonl without the fields that this module reads. What the
  process used is in none of the figures. A line cut off by the end of its writer is no line and is not counted.

Each bucket of a breakdown repeats the count of the sources it holds that are `unpriced`, and under
`unmeasured` of those that are `running`, `unreported` or `partial`.

The cost is the CLI's own estimate in US dollars, as each report gives it. do-math holds no prices. The token
counts keep the kinds and names of each provider, so they are kept apart by provider: a Claude
`inputTokens` excludes what was read from the cache (`cacheReadInputTokens`), and a Codex `input_tokens`
includes it (`cached_input_tokens`)."""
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
    """One source for each model that a collected session's report names, and one for a session not yet collected.

    A collected session's `usage` holds the totals that retention.usage wrote, among them `models`, the tokens
    and the cost of each model. A session whose host started no turn used nothing and has no source."""
    for sid, session in state['sessions'].items():
        base = {'source': 'session:' + sid, 'session': sid, 'purpose': 'session'}
        used = session.get('usage')
        if used is None:
            yield {**base, 'provider': session['provider'], 'model': session['model'], 'tokens': {}, 'cost_usd': None,
                   'gap': 'running'}
            continue
        if not used['turns']:
            continue
        if used['turns'] == used['turns_without_report'] or not used['models']:
            yield {**base, 'provider': session['provider'], 'model': session['model'], 'tokens': {}, 'cost_usd': None,
                   'gap': 'unreported'}
            continue
        for model, entry in used['models'].items():
            yield {**base, 'provider': session['provider'], 'model': model, 'tokens': entry['tokens'],
                   'cost_usd': entry['cost_usd'], 'gap': 'partial' if used['turns_without_report'] else None}


def external_sources(instance):
    """(sources, unreadable): one source for each process that a session launched and recorded in its folder.

    A session's commands append to external-usage.jsonl in its folder a line for each CLI that they launch, with
    `invocation`, the identity of that CLI's conversation, `provider`, `model`, `purpose`, `tokens`, `cost_usd`
    and `reported`, whether the CLI gave a report. A conversation can have several lines: one written before
    the CLI starts, without a report, and one when it ends, or one for each call that resumed the same
    conversation. Both CLIs report the use of the whole conversation up to that point, so the last line with a
    report states the whole use of the conversation, and a conversation is counted once, by that line. A
    conversation that has no line with a report used what nobody reported, as when the session that launched it
    was ended while the CLI ran, and it is a source with the gap `unreported`.

    Each folder under sessions/ is read, so a process is counted while its session still runs, and also when
    its line was written after the runner had collected the session. A line without these fields, of these
    types, is counted in `unreadable`."""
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
    """(search, sources): what the searches and the blind descent tests used, from runner/search/ledger.jsonl.

    A search or a test has several lines in that file (search.record). Each light session it started has
    one, written when the session ended: its `kind`, `search` or `descent-test`, the `key` of the search or
    test it belongs to, the `session` that asked, `light_sessions` 1, the `model` it ran on, the session's
    tokens by kind (`tokens`), its cost as the CLI reported it (`cost_usd`, null where it reported none) and
    its time (`seconds`). Each run of the process that does the work, where it began with a part still to
    read, has one more, which says what had been read by then (`read`) and adds no use. A search whose parts
    were not all read is gone on with by the next identical command, in another run with lines of its own.

    So `search` counts the different keys, each search (`searches`) and each test (`descent_tests`) once; the
    other figures are sums over all lines, the tokens by provider, and `without_cost` is the number of lines
    without a reported cost, which are light sessions. Each light session is a source. One whose line gives
    neither tokens nor a cost left no report.

    An instance in which none has run has no such file. A line that cannot be read, as one cut off when its
    process was ended, is left out, also where the cut fell inside a character of several bytes
    (runtime_support.appended_objects). Searches given with --out keep their ledger outside the instance and
    are not here."""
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
                            'gap': 'unreported' if not tokens and cost is None else None})
    return search, sources


def search_usage(instance):
    return search_ledger(instance)[0]


def add_tokens(table, provider, tokens):
    if tokens:
        counts = table.setdefault(provider, {})
        for kind, count in tokens.items():
            counts[kind] = counts.get(kind, 0) + count


def attribution(state, sid):
    """(role, work) of the session `sid` names, for a source it used or launched."""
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
    """The `usage` of `status`: the total, its gaps, the search's own figures and the five breakdowns."""
    external, unreadable = external_sources(instance)
    search, searched = search_ledger(instance)
    sources = [*session_sources(state), *external, *searched]
    total, gaps = bucket(), {'running': set(), 'unreported': set(), 'partial': set(), 'unpriced': set()}
    breakdowns = {dimension: {} for dimension in DIMENSIONS}
    for source in sources:
        source['role'], source['work'] = attribution(state, source['session'])
        add(total, source)
        for dimension in DIMENSIONS:
            add(breakdowns[dimension].setdefault(source[dimension], bucket()), source)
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
