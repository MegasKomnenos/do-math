"""The stand-in that tests/test_search.py and tests/test_pipeline.py launch in place of the Claude CLI of a light session.

Run as `light_cli.py <scenario folder> <the options a light session's CLI is given>` it reads the system
prompt from the file that --system-prompt-file names, finds in <scenario>/script.json what to do, and writes
the stream that the Claude CLI writes in print mode. It is given its requests as the CLI of a light session is
(light.run_turns), with `--input-format stream-json`: it reads its standard input line by line. Each line that
is a JSON user message, {"type": "user", "message": {"role": "user", "content": <text>}}, is a turn: the
stand-in answers it with one `result` event before it reads the next line, and it ends at the end of its
input. As the CLI does, the `result` event of a turn reports the use of the conversation so far (`modelUsage`
and `total_cost_usd` add up from turn to turn) and the time of that turn alone (`duration_ms`).

script.json is a list of rules, tried in order for each request. A rule applies when the text of `system`,
if it has one, occurs in the system prompt, and the text of `request`, if it has one, occurs in the request,
the text of the turn's message; with `times` it applies only to the first so many requests it matches, so
that a later rule answers the next. The first rule that applies says what the request is given, by one of
    "answer": <text>      the request is answered with this text as the final answer
    "refuse": <reason>    the provider or the model refuses: usage_limit, model_requires_usage_credits, model_refusal
    "exit": <code>        the CLI ends at once with this exit code and reports no result
    "error": <text>       the CLI reports an error that is no refusal
    "error_subtype": <subtype>   the CLI reports an error by a result of that subtype, which carries no text
and it may carry "hold": <file name>: the request is recorded (below) and then waits, before the CLI writes
anything for it, until that file is there under the scenario folder (up to a minute), so a test finds the
record of a request that is being held. A rule with "deaf": <file name> instead is read once, when the CLI
starts: where its `system` occurs in the system prompt, the CLI reads nothing of its input until that file is
there (up to a minute), as a CLI that hangs before it reads, and then goes on as without the rule. A rule with
"linger": <file name> is read once as well, at the end of the input: where its `system` occurs in the system
prompt, the CLI does not end until that file is there (up to a minute), as a CLI that hangs after it has
answered. A rule with "gone": <code> is read once, when the CLI starts: where its `system` occurs in the
system prompt, the CLI ends at once with that exit code, reads nothing of its input and records no request,
as a CLI that fails before it reads. A request that no rule applies to is answered with an empty list of
hits. After a request the CLI goes on to the next line of its input, unless the rule was `exit`, and at the
end of its input it ends with the exit code of its last request: 1 after a refusal or an error, and
otherwise 0.

Each request leaves <scenario>/calls/<time>-<pid>-<turn>.json, named so that the records sort by the time at
which they were written: the arguments, the working folder, the system prompt, the request, the rule that
applied, `beside`, the number of stand-ins that were running when the process started, itself included, `pid`,
the process, `turn`, the number of the request in that process, from 1, and `output_tokens`, what the
environment gave as CLAUDE_CODE_MAX_OUTPUT_TOKENS. The tests read the limit on light sessions off `beside`,
which light session answered off `pid`, and the cap on what a light session may write off `output_tokens`.
"""
import json
import os
from pathlib import Path
import sys
import time

# What one request uses, as the CLI reports it; a turn reports this many times the number of turns so far.
USAGE = {'inputTokens': 3, 'outputTokens': 40, 'cacheReadInputTokens': 1000, 'cacheCreationInputTokens': 200}
COST = 0.0125


def emit(event):
    print(json.dumps(event), flush=True)


def result(text, turns=1, error=False, **more):
    return {'type': 'result', 'subtype': 'success', 'is_error': error, 'result': text, 'duration_ms': 1200,
            'total_cost_usd': COST * turns,
            'modelUsage': {'claude-stand-in': {**{key: value * turns for key, value in USAGE.items()},
                                               'costUSD': COST * turns}}, **more}


def message_text(line):
    """The text of a user message of stream-json input, or None for a line that is none."""
    try:
        event = json.loads(line)
    except ValueError:
        return None
    if not isinstance(event, dict) or event.get('type') != 'user':
        return None
    content = (event.get('message') or {}).get('content')
    return content if isinstance(content, str) else None


def answer(scenario, argv, system, request, beside, number):
    """Give one request what the first rule that applies says: (whether the process ends here, its exit code)."""
    records = [json.loads(path.read_text(encoding='utf-8')) for path in sorted((scenario / 'calls').glob('*.json'))]
    applied = None
    for index, rule in enumerate(json.loads((scenario / 'script.json').read_text(encoding='utf-8'))):
        if ('deaf' not in rule and 'linger' not in rule and rule.get('system', '') in system
                and rule.get('request', '') in request):
            if 'times' not in rule or sum(record['rule'] == index for record in records) < rule['times']:
                applied = index, rule
                break
    index, rule = applied or (None, {'answer': '{"hits": [], "unpublished": []}'})
    # The record is named by the time, the process and the turn, so two calls that run side by side write two
    # files, and so do two turns of one process within one tick of the clock, which on Windows can be 16 ms.
    # It is written under another name and then given its own: a stand-in that runs beside this one and the
    # test both read every record there is, and each then finds this record whole or not at all.
    record = scenario / 'calls' / f'{time.time_ns():020d}-{os.getpid()}-{number:04d}.json'
    record.with_suffix('.part').write_text(json.dumps({
        'argv': argv, 'cwd': os.getcwd(), 'system': system, 'request': request, 'rule': index, 'beside': beside,
        'pid': os.getpid(), 'turn': number, 'output_tokens': os.environ.get('CLAUDE_CODE_MAX_OUTPUT_TOKENS')}),
        encoding='utf-8')
    record.with_suffix('.part').replace(record)
    if 'hold' in rule:
        deadline = time.time() + 60
        while not (scenario / rule['hold']).exists() and time.time() < deadline:
            time.sleep(0.02)
    if number == 1:
        emit({'type': 'system', 'subtype': 'init', 'tools': [], 'mcp_servers': [], 'model': 'claude-stand-in'})
    if 'exit' in rule:
        return True, rule['exit']
    if 'error' in rule:
        emit(result(rule['error'], number, error=True))
        return False, 1
    if 'error_subtype' in rule:
        event = result(None, number, error=True, subtype=rule['error_subtype'])
        del event['result']  # the CLI gives a result of such a subtype no text
        emit(event)
        return False, 1
    if rule.get('refuse') == 'usage_limit':
        emit({'type': 'assistant', 'is_api_error_message': True, 'api_error': 'usage_limit_reached',
              'api_error_params': {'rate_limit_info': {'status': 'rejected', 'rateLimitType': 'five_hour',
                                                       'resetsAt': time.time() + 3600}},
              'message': {'model': '<synthetic>', 'role': 'assistant', 'content': []}})
        emit(result("You've hit your limit", number, error=True))
        return False, 1
    if rule.get('refuse') == 'model_requires_usage_credits':
        emit({'type': 'assistant', 'is_api_error_message': True, 'api_error': 'model_requires_usage_credits',
              'message': {'model': '<synthetic>', 'role': 'assistant', 'content': []}})
        emit(result('This model requires usage credits', number, error=True))
        return False, 1
    if rule.get('refuse') == 'model_refusal':
        emit(result("API Error: the model's safeguards flagged this message.", number, error=True,
                    stop_reason='refusal'))
        return False, 1
    emit({'type': 'assistant', 'message': {'model': 'claude-stand-in', 'role': 'assistant',
                                           'content': [{'type': 'text', 'text': rule['answer']}]}})
    emit(result(rule['answer'], number))
    return False, 0


def main(scenario, argv):
    sys.stdin.reconfigure(encoding='utf-8')
    system = Path(argv[argv.index('--system-prompt-file') + 1]).read_text(encoding='utf-8')
    for name in ('calls', 'running'):
        (scenario / name).mkdir(exist_ok=True)
    mark = scenario / 'running' / str(os.getpid())
    mark.touch()
    beside = len(list((scenario / 'running').iterdir()))
    try:
        for rule in json.loads((scenario / 'script.json').read_text(encoding='utf-8')):
            if 'gone' in rule and rule.get('system', '') in system:
                return rule['gone']  # before anything of the input is read
        for rule in json.loads((scenario / 'script.json').read_text(encoding='utf-8')):
            if 'deaf' in rule and rule.get('system', '') in system:
                deadline = time.time() + 60
                while not (scenario / rule['deaf']).exists() and time.time() < deadline:
                    time.sleep(0.02)
                break
        number, code = 0, 0
        while True:
            line = sys.stdin.readline()
            if not line:
                # The end of the input ends the conversation, at once unless a rule has the CLI linger.
                for rule in json.loads((scenario / 'script.json').read_text(encoding='utf-8')):
                    if 'linger' in rule and rule.get('system', '') in system:
                        deadline = time.time() + 60
                        while not (scenario / rule['linger']).exists() and time.time() < deadline:
                            time.sleep(0.02)
                        break
                return code
            request = message_text(line)
            if request is None:
                continue
            number += 1
            ends, code = answer(scenario, argv, system, request, beside, number)
            if ends:
                return code
    finally:
        mark.unlink()


if __name__ == '__main__':
    raise SystemExit(main(Path(sys.argv[1]), sys.argv[2:]))
