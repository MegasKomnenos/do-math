"""Stands in for the `claude` CLI in the tests. Like the CLI, it uses the token of the environment where
one is set and the login file of CLAUDE_CONFIG_DIR otherwise. It answers from FAKE_SCENARIO, a JSON file
that maps a token to the limit report to print, and it notes each call."""
import json
import os
from pathlib import Path
import sys

token, via = os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'), 'token'
if token is None:
    folder = Path(os.environ['CLAUDE_CONFIG_DIR'])
    token, via = json.loads((folder / '.credentials.json').read_text(encoding='utf-8'))['claudeAiOauth']['accessToken'], 'live'
scenario = json.loads(Path(os.environ['FAKE_SCENARIO']).read_text(encoding='utf-8'))
with open(os.environ['FAKE_CALLS'], 'a', encoding='utf-8') as calls:
    calls.write(json.dumps({'token': token, 'via': via}) + '\n')
answer = scenario[token]
if 'error' in answer:
    print(json.dumps({'type': 'result', 'is_error': True, 'result': answer['error']}))
    sys.exit(1)
if answer.get('refused'):
    print(json.dumps({'type': 'assistant', 'is_api_error_message': True, 'api_error': 'usage_limit_reached',
                      'api_error_params': {'rate_limit_info': answer['info']}}))
    print(json.dumps({'type': 'result', 'is_error': True, 'result': "You've hit your session limit"}))
    sys.exit(1)
print(json.dumps({'type': 'rate_limit_event', 'rate_limit_info': answer['info']}))
print(json.dumps({'type': 'result', 'is_error': False, 'result': 'ok'}))
