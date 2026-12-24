"""The stand-in that the tests launch in place of the Claude CLI or the Codex CLI of an examiner (examine.py).

Run as `examiner_cli.py <scenario folder> <the arguments launch.worker_command gives the CLI>`, it tells the two
CLIs apart by their arguments (`exec` comes first for Codex), reads its prompt from its standard input, and
writes the stream that the CLI writes: the conversation's identity, the final message and the report of what
the conversation used so far, which grows from call to call of one conversation as the CLIs report it. A call
that resumes a conversation (`--resume <id>` for Claude, `resume <id> -` for Codex) goes on in that one.

<scenario>/script.json is a list of rules, tried in order for each call. A rule applies when the text of
`request`, if it has one, occurs in the prompt and the text of `model`, if it has one, occurs in the model the
call was given; with `times` it applies only to the first so many calls it matches. The first rule that applies
says what the call does:
    "answer": <text>      the final message is this text, and so is the text it writes
    "unwritten": true     the call ends with its final message and writes no file
    "new_id": true        announce a different conversation despite a request to resume
    "refuse": <reason>    usage_limit for the account, model_limit for Claude Fable, or model_capacity for Codex
    "exit": <code>        the CLI announces its conversation and ends with this exit code, without a final message
    "hold": <file name>   the CLI announces its conversation and waits until that file is there under the scenario
                          folder (up to two minutes); it then answers as a call with no rule does
A call that no rule applies to is answered with the text "A stand-in report.", followed by the call's number in
its conversation. A call that ends with a final message also writes that text to the file its prompt asks for,
report.md or understanding.md in its working folder, unless the file is there already.

Each call leaves <scenario>/calls/<time>-<pid>.json: the arguments, the working folder, the provider, the
model, the conversation and whether the call resumed it, the prompt, and the rule that applied."""
import json
import os
from pathlib import Path
import sys
import time
import uuid

USAGE = {'claude': {'inputTokens': 10, 'outputTokens': 20, 'cacheReadInputTokens': 300, 'cacheCreationInputTokens': 40},
         'codex': {'input_tokens': 100, 'cached_input_tokens': 60, 'output_tokens': 30, 'reasoning_output_tokens': 7}}
COST = 0.25


def emit(event):
    print(json.dumps(event), flush=True)


def main():
    scenario, args = Path(sys.argv[1]), sys.argv[2:]
    provider = 'codex' if args[:1] == ['exec'] else 'claude'
    model = args[args.index('--model') + 1]
    if provider == 'codex':
        resumed = args[-2] if args[-3:-2] == ['resume'] else None
    else:
        resumed = args[args.index('--resume') + 1] if '--resume' in args else None
    prompt = sys.stdin.buffer.read().decode('utf-8')
    conversation = resumed or str(uuid.uuid4())
    counts = scenario / 'conversations' / (conversation + '.json')
    counts.parent.mkdir(parents=True, exist_ok=True)
    turns = (json.loads(counts.read_text(encoding='utf-8')) if counts.is_file() else 0) + 1
    counts.write_text(json.dumps(turns), encoding='utf-8')
    rules = json.loads((scenario / 'script.json').read_text(encoding='utf-8')) if (scenario / 'script.json').is_file() else []
    used = scenario / 'used.json'
    taken = json.loads(used.read_text(encoding='utf-8')) if used.is_file() else {}
    rule = {}
    for number, candidate in enumerate(rules):
        if candidate.get('request', '') not in prompt or candidate.get('model', '') not in model:
            continue
        if 'times' in candidate and taken.get(str(number), 0) >= candidate['times']:
            continue
        taken[str(number)] = taken.get(str(number), 0) + 1
        used.write_text(json.dumps(taken), encoding='utf-8')
        rule = candidate
        break
    calls = scenario / 'calls'
    calls.mkdir(exist_ok=True)
    (calls / f'{time.time_ns():020d}-{os.getpid()}.json').write_text(json.dumps(
        {'argv': args, 'cwd': os.getcwd(), 'provider': provider, 'model': model, 'conversation': conversation,
         'resumed': resumed is not None, 'turn': turns, 'prompt': prompt, 'rule': rule}), encoding='utf-8')
    announced = str(uuid.uuid4()) if rule.get('new_id') else conversation
    if provider == 'codex':
        emit({'type': 'thread.started', 'thread_id': announced})
        emit({'type': 'turn.started'})
    else:
        emit({'type': 'system', 'subtype': 'init', 'session_id': announced, 'model': model})
    if 'hold' in rule:
        deadline = time.monotonic() + 120
        while not (scenario / rule['hold']).exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    if 'exit' in rule:
        return rule['exit']
    if 'refuse' in rule:
        if provider == 'codex':
            message = ("You've hit your usage limit. Try again later." if rule['refuse'] == 'usage_limit'
                       else 'Selected model is at capacity. Please try a different model.')
            emit({'type': 'error', 'message': message})
            emit({'type': 'turn.failed', 'error': {'message': message}})
        else:
            notice = "You've hit your Fable limit" if rule['refuse'] == 'model_limit' else "You've hit your limit"
            emit({'type': 'assistant', 'session_id': conversation, 'is_api_error_message': True,
                  'api_error': 'usage_limit_reached',
                  'api_error_params': {'rate_limit_info': {'status': 'rejected', 'rateLimitType': 'five_hour',
                                                           'resetsAt': time.time() + 3600}},
                  'message': {'model': '<synthetic>', 'role': 'assistant',
                              'content': [{'type': 'text', 'text': notice}]}})
            emit({'type': 'result', 'subtype': 'success', 'is_error': True, 'result': notice,
                  'session_id': conversation})
        return 1
    text = rule.get('answer', f'A stand-in report. {turns}')
    for name in ('understanding.md', 'report.md'):
        if f'/{name}`' in prompt and not rule.get('unwritten') and not Path(name).exists():
            Path(name).write_text(text, encoding='utf-8')
    if provider == 'codex':
        emit({'type': 'item.completed', 'item': {'id': 'item_0', 'type': 'agent_message', 'text': text}})
        emit({'type': 'turn.completed', 'usage': {key: value * turns for key, value in USAGE['codex'].items()}})
    else:
        emit({'type': 'assistant', 'session_id': conversation,
              'message': {'model': model, 'role': 'assistant', 'content': [{'type': 'text', 'text': text}]}})
        emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text, 'session_id': conversation,
              'total_cost_usd': COST * turns,
              'modelUsage': {model: {key: value * turns for key, value in USAGE['claude'].items()}}})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
