"""A session's conversation as the runtime keeps it, and what the runtime reads from the streams of the session's CLI.

Kept are the native transcripts and the readable conversation (capture) and the use the CLI reported (usage).
Read from the stream of a turn are the limits of output and of context that ended it (output_limit,
context_limit) and the typed refusal of a provider or of a model (refusal). model_blocked says whether a block
in the runner's state keeps sessions from a model."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from cli_adapter import (claude_answer, codex_error_message, codex_home, detect_usage_limit, provider_for_model,
                         stream_event)
from message_hook import HELD
from runtime_support import copy_to_disk, replace_file, turn_streams, write_json


def readable(value):
    """Expose complete readable content; opaque encrypted transport stays in the raw log. So do the bytes of a
    file that a block carries as base64, as the Claude CLI records an image or a PDF that the Read tool
    returned: no reader of text can use them, and those of one image run to a hundred thousand characters
    and more. BYTES_OUT stands in their place."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return '\n\n'.join(readable(x) for x in value)
    if isinstance(value, dict):
        if value.get('type') in ('text', 'input_text', 'output_text') and isinstance(value.get('text'), str):
            return value['text']
        if value.get('type') == 'base64' and isinstance(value.get('data'), str):
            return BYTES_OUT.format(kind=value.get('media_type') or 'not named', size=len(value['data']))
        return '\n'.join(str(k) + ':\n' + readable(v) for k, v in value.items()
                         if k not in ('encrypted_content', 'signature', 'internal_chat_message_metadata_passthrough'))
    return json.dumps(value, ensure_ascii=False)


PACK_READ = 'For this read, see the requested range in pack.md in this folder.'
PACK_WHOLE = 'For the full launch message, see pack.md in this folder.'
OUTPUT_READ = ('See lines {first} to {last} of {path}. They matched this result at capture. '
               'The file’s SHA-256 was {digest}.')
BYTES_OUT = ('The raw record contains the omitted file bytes ({kind}, {size:,} characters of base64).')


def output_read(path, returned, session):
    """The line that stands for what a Read call returned of the file `path`, or None where the result is shown.

    `session` is the folder of the session whose conversation is being written, and a path that is not
    absolute is one in that folder, where the session's CLI ran. A session leaves under `output/` what the
    sessions after it read: a peer reads the report and the files of its producer there, and a session that
    takes a task over reads those of the sessions before it. No program writes there once the session has
    ended (the runner takes a peer's candidate as a copy, Runner.finish). The session being written has
    ended, and another one has when the runner has retained it, which its retention.json shows (capture). So
    where `path` is a file under `output/` in the folder of such a session, and the file holds the returned
    lines under the numbers the call gave them, a reader finds them there: the result shows OUTPUT_READ, which
    names the file that was compared and gives its hash as it stands, by which the reader tells whether the
    file is still that one.

    Every other result is shown as it is. A file elsewhere can come to hold something else: a file of the
    canon with the next publication, and a file under `work/` until the archiver packs that folder. A file
    under `output/` that its session changed after the call no longer holds what the call returned. And a
    result is compared only in the form in which the Claude CLI returns the lines of a text file, each as its
    number, a tab and its text, with the carriage returns of the file taken off: an error, an image, or the
    lines as another CLI would write them, are shown, and of an image `readable` leaves out the bytes."""
    start = re.match(r'(\d+)\t', returned) if isinstance(returned, str) else None
    if not start:
        return None
    folder = Path(os.path.abspath(session))
    target = Path(os.path.abspath(os.path.join(folder, path)))
    try:
        name, place, *below = target.relative_to(folder.parent).parts
    except ValueError:
        return None
    owner = folder.parent / name
    ended = owner == folder or (owner / 'retention.json').is_file()
    if os.path.normcase(place) != 'output' or not below or not ended:
        return None
    try:
        data = target.read_bytes()
        held = data.decode('utf-8').replace('\r\n', '\n').split('\n')
    except (OSError, ValueError):
        return None
    first, count = int(start.group(1)), returned.count('\n') + 1
    if returned != '\n'.join(f'{first + i}\t{line}' for i, line in enumerate(held[first - 1:first - 1 + count])):
        return None
    return OUTPUT_READ.format(first=first, last=first + count - 1, path=target, digest=hashlib.sha256(data).hexdigest())


def shown(block, pack, reads):
    """One block of a Claude message as the readable conversation shows it.

    A session has its pack from its first prompt (context.assemble), and it can read pack.md with its Read tool
    all the same. What the tool returns of the
    pack stands in the session folder already. Use PACK_READ in place of that text, retaining any
    result marked as an error so a later reader can see what went wrong. The result of a call that read another file shows the line of `output_read` where that
    gives one. The call, with the range it read, and every other block are shown as they are.
    `reads` collects, under the ID of each call of the Read tool, the file that the call named."""
    if not isinstance(block, dict):
        return block
    if block.get('type') == 'tool_use' and block.get('name') == 'Read' and isinstance(block.get('input'), dict):
        path = block['input'].get('file_path')
        if isinstance(path, str) and isinstance(block.get('id'), str):
            reads[block['id']] = path
    elif (block.get('type') == 'tool_result' and not block.get('is_error')
          and isinstance(block.get('tool_use_id'), str)
          and block['tool_use_id'] in reads):
        path = reads[block['tool_use_id']]
        line = (PACK_READ if Path(os.path.abspath(os.path.join(pack.parent, path))) == pack
                else output_read(path, block.get('content'), pack.parent))
        if line:
            return {**block, 'content': line}
    return block


def conversation(source, destination, native, *, append=False, label=None, note=None, observe=None):
    """Retain all canonical messages and tool contents without truncating their middles, except the text of the
    pack.md that stands beside the destination, what a Claude session read of a file that an ended session
    left under its `output/`, and the bytes of a file that a block carries as base64 (readable). The first
    prompt of a session carries the text of the pack whole
    (context.assemble): hundreds of thousands of bytes, which a peer or a review that reads this conversation
    from beginning to end finds in pack.md. A message or a tool result that carries the whole pack therefore
    shows PACK_WHOLE in its place. What a Claude session read of the file is left out as `shown` describes,
    and so is what it read of a file under `output/` that still holds it (output_read). A session that takes
    a task over reads the report of the session before it, tens of thousands of bytes at each call, and the
    reader of this conversation reads that report where it stands.

    A note, when given, follows the heading: where content the source holds only by reference is kept."""
    written = 0
    pack, reads = Path(os.path.abspath(destination)).with_name('pack.md'), {}
    # The pack as a message carries it. Whether a CLI records a prompt with the white space at its end is the
    # CLI's affair, so the pack is looked for without its own.
    whole = pack.read_bytes().decode('utf-8', errors='replace').strip() if pack.is_file() else ''
    # A line of the source can hold half of a surrogate pair as an escape, which UTF-8 does not encode. It is
    # written as that escape (backslashreplace), so that one such character does not keep the rest from being retained.
    with Path(source).open(encoding='utf-8', errors='replace') as inp, Path(destination).open('a' if append else 'w', encoding='utf-8', errors='backslashreplace', newline='\n') as out:
        if not append:
            out.write('# Retained conversation\n\n'
                      'This record shows selected messages and tool results from the session. '
                      'See `retention.json` for the source files and any known gaps. If you can’t find '
                      'a check here, the record alone can’t tell you whether it ran.\n\n')
            if not native and not note:
                out.write('No native transcript was available. This account uses the CLI stream. '
                          'Messages and tool results may be missing.\n\n')
            out.write('Each heading gives the source file, line number and event type. To inspect the original event '
                      'or recover omitted binary data, open that file here in the session folder. After archiving, '
                      'look for the same path in `raw.tar.xz`.\n\n'
                      'Some entries point to files instead of repeating their contents.\n\n'
                      '* Open `pack.md` here for the full launch message. If the session used `Read` on that file, '
                      'the tool call shows the range requested. Check the original result to see how much the '
                      'tool returned. This record includes any errors the tool marked.\n'
                      '* For a reference to lines in `output/`, compare the file’s SHA-256 with the recorded hash '
                      'before relying on those lines. If the instance moved, find the named session under '
                      '`sessions/` and follow the path from `output/` onward. The archive `raw.tar.xz` doesn’t '
                      'include `output/`. If the file is missing or the hash differs, try to recover the result '
                      'from the original event.\n\n')
            if note:
                out.write(note + '\n\n')
        for number, line in enumerate(inp, 1):
            event = stream_event(line)
            if event is None:
                continue
            kind = event.get('type')
            payload = None
            if native and kind == 'response_item':
                item = event.get('payload', {})
                if not isinstance(item, dict):
                    continue
                if item.get('type') == 'reasoning':
                    payload = {key: item[key] for key in ('summary', 'content')
                               if item.get(key)} or None
                else:
                    payload = item
            elif native and kind == 'compacted':
                payload = event.get('payload')
            elif native and kind in ('assistant', 'user'):
                payload = event.get('message', event)
            elif native and kind == 'attachment':
                # What reaches a Claude session while it is at work in a turn is recorded by the CLI as an
                # attachment, and as no message. A notification is one of the type queued_command: the report
                # of a sub-agent that finished meanwhile, and the notice that a command left in the
                # background has ended. A message of the runner or of the operator, which the session's hook
                # hands it (message_hook.py), is one of the type hook_additional_context, with the text in a list.
                item = event.get('attachment')
                if isinstance(item, dict) and item.get('type') == 'queued_command':
                    payload = item.get('prompt')
                elif isinstance(item, dict) and item.get('type') == 'hook_additional_context':
                    payload = item.get('content') or None
            elif not native and kind in ('item.completed', 'assistant', 'user', 'error', 'turn.failed'):
                payload = event.get('item', event.get('message', event))
            if kind in ('assistant', 'user') and isinstance(payload, dict) and 'content' in payload:
                # A Claude message arrives inside the API's account of the call (model, stop reason, token
                # counts). The role and the content are what was said; the rest stays in the raw source.
                payload = {key: payload[key] for key in ('role', 'content') if key in payload}
                if isinstance(payload['content'], list):
                    # Where the CLI keeps no text of a thinking block, it records the block with its signature
                    # alone, and `readable` leaves a signature out. Such a block holds nothing to read, so it is
                    # no part of the conversation, and a message that held nothing else is no item, as a
                    # reasoning item of Codex that has neither a summary nor content is none above.
                    blocks = [block for block in payload['content']
                              if not (isinstance(block, dict) and block.get('type') == 'thinking'
                                      and not str(block.get('thinking') or '').strip())]
                    if payload['content'] and not blocks:
                        payload = None
                    else:
                        payload['content'] = [shown(block, pack, reads) for block in blocks]
            if observe is not None:
                observe(event, payload is not None)
            if payload is None:
                continue
            body = readable(payload)
            if whole:
                body = body.replace(whole, PACK_WHOLE)
            fence = '`' * max(3, 1 + max((len(x) for x in re.findall(r'`+', body)), default=0))
            out.write(f'## {label or Path(source).name}:{number} — {kind}\n\n{fence}text\n{body}\n{fence}\n\n')
            written += 1
        # On the disk when this returns, as the copies that capture makes are: the runner saves, through to the
        # disk, that the session is retained once capture has returned, and nothing captures it again.
        out.flush()
        os.fsync(out.fileno())
    return written


def events(path):
    if not Path(path).exists():
        return
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            item = stream_event(line)
            if item is not None:
                yield item


def conversation_identity(event, provider):
    """The native conversation identity one CLI stream event announces, or None.

    Codex announces its thread once in thread.started; Claude stamps session_id on its events.
    Retention and the session host both read this rule here, so a provider change is one edit."""
    if provider == 'codex':
        return event.get('thread_id') if event.get('type') == 'thread.started' else None
    return event.get('session_id')


def codex_transcripts(identity):
    """The files in which the Codex CLI keeps the conversation with the given identity, under its own folder.

    The CLI names the file of a conversation after the time it began and its identity, and files it by
    date. The retained copy (capture) and the session host, which reads from the file how large the
    conversation has grown while a turn runs (ending.followed), both find it by this rule."""
    return (codex_home() / 'sessions').glob('**/*' + identity + '*.jsonl')


def model_refused(event):
    """Whether a Claude CLI stream event says that a refusal of the model ended the turn.

    The model refused a request and the CLI had no other model to give it to, so the turn ended there:
    its result is an error with the stop reason "refusal". The call of the CLI ends with that result
    unless the session had left a command or an agent at work in the background. When that work ends,
    the CLI starts the session again within the same call, and the stream goes on with responses of the
    model and a further result: in one research a session worked on for an hour after such a result and
    ended its call with a success. `refusal` below therefore counts the event only where no response to
    the session follows it.
    refusal below and the sessions of the paper command and of the finalize pipeline
    (command_sessions.stopped_by_safeguard) both read this rule here, so a change of the CLI is one edit."""
    return event.get('type') == 'result' and event.get('is_error') is True and event.get('stop_reason') == 'refusal'


# What a CLI reports of its use when a call ends: the stream event that carries the report, the keys kept
# from that event, and the kinds of tokens that a session's totals count.
USAGE_REPORTS = {
    'claude': ('result', ('total_cost_usd', 'modelUsage'),
               ('inputTokens', 'outputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens')),
    'codex': ('turn.completed', ('usage',),
              ('input_tokens', 'cached_input_tokens', 'cache_write_input_tokens', 'output_tokens',
               'reasoning_output_tokens')),
}


def report_totals(report, provider):
    """The tokens by kind and the cost that one report of a CLI's use states: (tokens, cost).

    `report` is the stream event that carries the report, or what `usage` below kept of it. Of either, only
    the keys that USAGE_REPORTS keeps for the provider are read. Claude gives the counts for each model, and
    they are added up over the models; Codex gives one table. A count that is no integer is left out, and a
    cost that is no number is None. The totals of a research session (usage) and the use of a light session
    (light.usage_of) both read this rule here, so the two count the same kinds under the same names."""
    _, kept, counted = USAGE_REPORTS[provider]
    report = {key: report[key] for key in kept if key in report}
    by_model = report.get('modelUsage')
    tables = list(by_model.values()) if isinstance(by_model, dict) else [report.get('usage')]
    tokens = {}
    for table in tables:
        for key in counted:
            if isinstance(table, dict) and type(table.get(key)) is int:
                tokens[key] = tokens.get(key, 0) + table[key]
    cost = report.get('total_cost_usd')
    return tokens, cost if type(cost) in (int, float) else None


def calculated_cost(tokens, model, prices):
    """Calculate what `tokens` cost at the price stored for `model`.

    `prices` is the `prices` map from the settings. For each model it lists, it gives four rates in US
    dollars per million tokens: `input`, `cached_input`, `cache_write` and `output`. The result is None when
    the map has no price for the model or `tokens` is empty.

    Three places call this function when the CLI reported no cost: `usage` below, examine.log_usage and
    search.record. The Codex CLI never reports a cost, so every Codex report reaches it.

    The providers count tokens differently. Codex includes cached and cache-written input in `input_tokens`,
    and reasoning in `output_tokens`. Claude reports each kind separately. For both, the `input` rate applies
    only to input that was neither read from the cache nor written to it.

    `tokens` covers a whole conversation, so every request is priced at the same rates. If a provider charges
    more for requests above some size and `prices` holds its standard rates, the result is lower than the
    charge for a conversation that made such requests."""
    price = prices.get(model)
    if price is None or not tokens:
        return None
    if provider_for_model(model) == 'codex':
        cached, written = tokens.get('cached_input_tokens', 0), tokens.get('cache_write_input_tokens', 0)
        fresh, output = tokens.get('input_tokens', 0) - cached - written, tokens.get('output_tokens', 0)
    else:
        fresh, cached, written, output = (tokens.get(kind, 0) for kind in (
            'inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'outputTokens'))
    return (fresh * price['input'] + cached * price['cached_input'] + written * price['cache_write']
            + output * price['output']) / 1_000_000


def reported_totals(report, provider):
    """Return None when the event states neither a token count nor a total cost."""
    tokens, cost = report_totals(report, provider)
    return (tokens, cost) if tokens or cost is not None else None


def model_totals(report, provider, model):
    """The tokens by kind and the cost of each model that one report of a CLI's use states, under the model's
    name with its provider in front, as the settings name models: {model: {'tokens': ..., 'cost_usd': ...}}.

    Claude names each model it used in `modelUsage`, the models of the session's sub-agents among them, with
    its token counts and its cost (`costUSD`); a model whose table gives no cost has the cost None. Where the
    total cost of the report is more than the costs of its models add up to, the rest is put on `model`, the
    model the session was launched on, so that the costs of the models add up to the total. Codex names no
    model, and its one table is put on `model`. A report that states no use has no model."""
    _, kept, counted = USAGE_REPORTS[provider]
    report = {key: report[key] for key in kept if key in report}
    tokens, cost = report_totals(report, provider)
    by_model = report.get('modelUsage')
    if not isinstance(by_model, dict):
        return {model: {'tokens': tokens, 'cost_usd': cost}} if tokens or cost is not None else {}
    models = {}
    for name, table in by_model.items():
        table = table if isinstance(table, dict) else {}
        own = table.get('costUSD')
        models[provider + '/' + name] = {'tokens': {key: table[key] for key in counted if type(table.get(key)) is int},
                                         'cost_usd': own if type(own) in (int, float) else None}
    rest = (cost or 0) - sum(entry['cost_usd'] or 0 for entry in models.values())
    # Adding up the costs of the models gives the total up to the last digits of a floating-point number.
    if cost is not None and abs(rest) > 1e-9:
        entry = models.setdefault(model, {'tokens': {}, 'cost_usd': None})
        entry['cost_usd'] = (entry['cost_usd'] or 0) + rest
    return models


def usage(session, provider, model, prices):
    """Write usage.json, what the session's CLI reported of its use, and return the session's totals.

    A call of the CLI ends with a report, and the file keeps the last report of each turn as the stream
    gave it. Claude reports the cost and, for each model, the token counts of the whole conversation up
    to that point: the turns before it are in them, and so are the session's sub-agents,
    which the `usage` of the same event leaves out. The totals are therefore those of the last turn
    that has a report, and no sum over the turns, and no conversation of a sub-agent is counted apart. The
    cost is the CLI's own estimate where the CLI gives one. Codex reports never do. Each model that the
    report gives no cost for is priced from its tokens if `prices`, the map from the settings, has a price
    for it (calculated_cost). Otherwise its cost stays None. When the report gives no total cost, the total
    is the sum over the models, provided every model has a cost. The reports of Codex are taken as Claude's
    are: the report of a resumed call includes the calls before it. `models` divides the same totals among
    the models
    (model_totals), so that what the session used can be shown by model (accounting.usage); `model` is the
    model the session was launched on.
    A turn that its CLI did not end itself, as when its host was ended, has
    no report. A stream that is missing or empty is no turn. The stream of the first turn is named
    whether or not it is there (turn_streams), and the host makes the file of a turn before it starts
    the CLI (ending.run_turn): a session whose host started no turn has no stream, and a turn whose
    CLI could not be started has an empty one. No CLI wrote anything there, so the totals lack nothing
    for it, and it is not counted among the turns without a report."""
    session = Path(session)
    kind, kept, _ = USAGE_REPORTS[provider]
    turns = []
    for stream in turn_streams(session):
        if not (stream.is_file() and stream.stat().st_size):
            continue
        report = None
        for event in events(stream):
            if event.get('type') == kind:
                fields = {key: event[key] for key in kept if key in event}
                models = fields.get('modelUsage')
                if reported_totals(fields, provider) is not None or (isinstance(models, dict) and any(
                        isinstance(row, dict) and type(row.get('costUSD')) in (int, float)
                        for row in models.values())):
                    report = fields
        turns.append({'stream': stream.relative_to(session).as_posix(), 'report': report})
    last = next((turn['report'] for turn in reversed(turns) if turn['report'] is not None), {})
    tokens, cost = report_totals(last, provider)
    models = model_totals(last, provider, model)
    for name, entry in models.items():
        if entry['cost_usd'] is None:
            entry['cost_usd'] = calculated_cost(entry['tokens'], name, prices)
    if cost is None and models and all(entry['cost_usd'] is not None for entry in models.values()):
        cost = sum(entry['cost_usd'] for entry in models.values())
    totals = {'tokens': tokens, 'cost_usd': cost, 'models': models, 'turns': len(turns),
              'turns_without_report': sum(turn['report'] is None for turn in turns)}
    write_json(session / 'usage.json', {'provider': provider, 'turns': turns, 'totals': totals})
    return totals


def capture(session, provider):
    session = Path(session)
    ids = set()
    activity = False
    streams = turn_streams(session)
    for event in (event for stream in streams for event in events(stream)):
        identity = conversation_identity(event, provider)
        if isinstance(identity, str):
            ids.add(identity)
        if event.get('type') in ('item.completed', 'item.started') and isinstance(event.get('item'), dict):
            activity |= event['item'].get('type') not in ('error', None)
        if event.get('type') == 'assistant' and not event.get('is_api_error_message'):
            activity = True
    copied, companions = [], []
    recovered_companion = False
    profile = Path.home()
    for identity in ids:
        if not identity or any(c not in '0123456789abcdefABCDEF-' for c in identity):
            continue
        if provider == 'codex':
            paths = codex_transcripts(identity)
        else:
            root = Path(os.environ.get('CLAUDE_CONFIG_DIR', str(profile / '.claude'))) / 'projects'
            # The CLI keeps the conversations of one working folder in one folder of its profile, which it names
            # after the path of the working folder, with `-` in the place of every character that is no letter and
            # no digit: the transcript of each of the 1,460 Claude sessions that three researches had retained stood
            # in the folder so named. A session's CLI runs in the session folder (cli_adapter.build_command), so the
            # transcript is looked for there first. The profile holds one such folder for every session that ran on
            # the machine, and asking each of them for the file took between 1.4 and 2.0 seconds where there were
            # 3,305, once at the collection of every session. They are asked only where the folder named after
            # this session folder does not hold the file, as under a CLI that names its folders in another way.
            # os.path.isfile answers False for a path that the system refuses as too long, where Path.is_file
            # raises the error, which would end the runner (Runner.finish).
            own = root / re.sub(r'[^A-Za-z0-9]', '-', str(session.resolve())) / (identity + '.jsonl')
            paths = [own] if os.path.isfile(own) else root.glob('*/' + identity + '.jsonl')
        destination = session / ('transcript-' + identity + '.jsonl')
        companion = destination.with_suffix('')
        for path in paths:
            # Only a complete, flushed copy can stand in for a profile unavailable after a restart.
            staging = destination.with_suffix('.jsonl.part')
            copy_to_disk(path, staging)
            replace_file(staging, destination)
            if provider == 'claude' and path.with_suffix('').is_dir():
                shutil.copytree(path.with_suffix(''), companion, dirs_exist_ok=True, copy_function=copy_to_disk)
                companions.append(companion.name)
            break
        else:
            if provider == 'claude' and destination.is_file() and companion.is_dir():
                companions.append(companion.name)
                recovered_companion = True
        if destination.is_file():
            copied.append(destination.name)
    receipt = {'native_transcripts': copied, 'native_companions': companions,
               'cli_activity': activity, 'native_activity': False,
               'streams': [str(path.relative_to(session)).replace('\\', '/')
                           for stream in streams for path in (stream, stream.with_name('cli.stderr.log'))],
               'limitation': None if copied else 'The runner found no native transcript. Consult the saved CLI streams and session files.'}
    sources = [session / name for name in sorted(copied)] if copied else [p for p in streams if p.exists()]
    # A Claude transcript keeps only a preview of a large tool result and names the file in the operator's
    # profile that holds the rest; the readable conversation says where this session keeps its copy. The
    # subagents/ of that copy is the one part of it that the archiver packs (runtime_support.archive_subagents).
    note = ('Claude may show only a preview of a tool result. Look for the file named in that preview '
            'under ' + ', '.join(name + '/' for name in companions)
            + '. For sub-agent conversations, look in the `subagents/` folders there or, after archiving, '
            'at the same paths in `subagents.tar.xz`. The tool results stay in place.') if companions else None
    if recovered_companion:
        receipt['limitation'] = 'Some files beside the transcript may be incomplete after an interrupted copy.'
        note += ' ' + receipt['limitation']
    readable_activity = False

    def observe_native(event, visible):
        nonlocal readable_activity
        if readable_activity:
            return
        if provider == 'codex' and event.get('type') == 'response_item':
            item = event.get('payload')
            if not isinstance(item, dict):
                return
            if item.get('type') == 'message':
                active = item.get('role') == 'assistant' and bool(item.get('content'))
            elif item.get('type') == 'reasoning':
                active = bool(item.get('summary') or item.get('content'))
            else:
                active = item.get('type') not in ('error', None)
        elif provider == 'claude' and event.get('type') == 'assistant':
            # The CLI stream calls this flag is_api_error_message.
            active = not event.get('isApiErrorMessage')
        else:
            return
        if active:
            # A signature alone counts as activity for the runner but leaves no entry for the peer.
            receipt['native_activity'] = True
            readable_activity = visible

    if sources:
        receipt['conversation_items'] = sum(conversation(source, session / 'conversation.md', bool(copied),
                                                        append=i > 0, label=source.relative_to(session).as_posix(),
                                                        note=note, observe=observe_native if copied else None)
                                            for i, source in enumerate(sources))
        if copied and (not receipt['conversation_items'] or (activity and not readable_activity)):
            fallback = [stream for stream in streams if stream.is_file()]
            if fallback:
                if receipt['conversation_items']:
                    receipt['limitation'] = ('The CLI recorded activity that the readable entries from the native transcript do not show. '
                                             'The following CLI entries may repeat earlier messages.')
                else:
                    receipt['limitation'] = ('The native transcript yielded no readable items. This account uses the '
                                             'CLI stream. Messages and tool results may be missing.')
                target = session / 'conversation.md'
                with target.open('a', encoding='utf-8', newline='\n') as out:
                    out.write(receipt['limitation'] + '\n\n')
                receipt['conversation_items'] += sum(
                    conversation(stream, target, False, append=True, label=stream.relative_to(session).as_posix())
                    for stream in fallback)
        receipt['conversation'] = 'conversation.md'
    write_json(session / 'retention.json', receipt)
    return receipt


def output_limit(folder, provider):
    """The CLI message when Claude's output-token cap ended the turn whose folder is `folder`, or None.

    The CLI discards the response that reached the cap; the conversation and files remain,
    so the session host can resume the same conversation instead of ending it. The cap counts where a usage
    limit counts (cli_adapter.detect_usage_limit): no response of a model to the session itself follows it in
    the stream. A sub-agent can reach the cap as well, and the turn goes on after it."""
    if provider != 'claude':
        return None
    message = None
    for event in events(Path(folder) / 'cli.stdout.jsonl'):
        if claude_answer(event):
            message = None
        if event.get('parent_tool_use_id') or event.get('api_error') != 'max_output_tokens':
            continue
        if event.get('type') == 'result':
            text = event.get('result')
        else:
            content = (event.get('message') or {}).get('content') or []
            text = ''.join(block.get('text', '') for block in content if isinstance(block, dict))
        if isinstance(text, str) and text.strip():
            message = text.strip()
        elif message is None:
            message = 'max_output_tokens'
    return message


# How the Codex CLI's message begins when its provider has refused a request that the model's window no longer
# holds (CLI 0.173.0: "Codex ran out of room in the model's context window. Start a new thread or clear earlier
# history before retrying."). The stream carries it as an error and as the failure of the turn.
CODEX_WINDOW_FULL = "Codex ran out of room in the model's context window"


def context_limit(folder, provider):
    """Whether the turn whose folder is `folder` ended because its conversation had reached the limit of the
    context window.

    A Claude session that receives messages runs with automatic compaction off (launch.worker_environment),
    so the CLI shortens nothing: it refuses the request that no longer fits, and the result of the turn names
    that ground.

    The compaction point of such a Codex session lies beyond what its provider accepts
    (launch.codex_model_list), so what ends its turn is the provider's refusal of a request, which the CLI
    reports in the words of CODEX_WINDOW_FULL, as the last error of the turn's stream. A further turn of that
    conversation is refused in the same way. Should the CLI come to compact all the same, the session's
    hook ends the turn there and leaves a file in the turn's folder (message_hook.hold); the CLI writes
    nothing of that to its stream.

    The conversation and the files are as they were. No provider and no model refused the session as such,
    and `refusal` below gives no signal for such a turn."""
    folder = Path(folder)
    if provider == 'codex':
        errors = [message for message in map(codex_error_message, events(folder / 'cli.stdout.jsonl'))
                  if isinstance(message, str)]
        return (folder / HELD).is_file() or bool(errors) and errors[-1].startswith(CODEX_WINDOW_FULL)
    return any(event.get('type') == 'result' and event.get('terminal_reason') == 'blocking_limit'
               for event in events(folder / 'cli.stdout.jsonl'))


def refusal(folder, provider, model, started, retry_seconds):
    """The refusal of a provider or of a model that the streams of one turn show, or None.

    `folder` is the folder of that turn, which holds its cli.stdout.jsonl and cli.stderr.log: the session
    folder for a first turn and the turn's own folder for a resumed one (ending.turn_directory).

    A model refusal or a request for usage credits counts only if no model response to the session
    itself follows it in the stream. A later response shows that the turn continued (model_refused).
    A credit notice for a sub-agent does not establish that the session's model requires credits.

    A usage limit is keyed by its scope (cli_adapter.detect_usage_limit): `model:<model>` where it is that
    of the session's model alone, so that the provider's other models go on taking sessions, and
    `provider:<provider>` where it is that of the account."""
    folder = Path(folder)
    try:
        limit = detect_usage_limit(provider, folder / 'cli.stdout.jsonl', folder / 'cli.stderr.log',
                                   now=time.time(), fallback_seconds=retry_seconds, session_started_at=started,
                                   model=model)
    except OSError:
        limit = None
    if limit:
        return {'key': ('model:' + model) if limit.scope == 'model' else ('provider:' + provider),
                'until': limit.retry_at, 'reason': 'usage_limit', 'source': limit.source}
    notice = None
    for event in events(folder / 'cli.stdout.jsonl'):
        if provider == 'claude' and claude_answer(event):
            notice = None
        if provider == 'claude' and event.get('type') == 'assistant' and event.get('is_api_error_message') is True:
            if event.get('api_error') == 'model_requires_usage_credits' and not event.get('parent_tool_use_id'):
                notice = {'key': 'model:' + model, 'until': time.time() + retry_seconds,
                          'reason': 'model_requires_usage_credits', 'source': 'backoff'}
        if provider == 'claude' and model_refused(event):
            notice = {'key': 'model:' + model, 'until': time.time() + retry_seconds,
                      'reason': 'model_refusal', 'source': 'backoff'}
        if provider == 'codex':
            message = codex_error_message(event)
            if isinstance(message, str) and message.startswith('Selected model is at capacity'):
                return {'key': 'model:' + model, 'until': time.time() + retry_seconds,
                        'reason': 'model_capacity', 'source': 'backoff'}
    return notice


def model_blocked(blocks, provider, model, now):
    """Whether a block keeps sessions from a model at the time `now`.

    `blocks` is the table of the runner's state. A block stands there under the key of the provider or
    of the model, as the signal of refusal above names it, and lasts until its `until`. The runner
    dispatches no session to a model while either block lasts (Runner.selection), and a session host
    waits as long before it resumes one (ending.wait_to_resume). Both read this rule here, so the two
    processes cannot come to differ.

    A stop by a safeguard (the reason `model_refusal`) concerns the one session it stopped, and the runner
    sets no block for it (Runner.finish)."""
    return any(blocks.get(key, {}).get('until', 0) > now for key in ('provider:' + provider, 'model:' + model))
