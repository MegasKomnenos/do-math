"""The stand-ins that tests/test_paper.py launches in place of the CLI of a session and of TeX.

Run as `paper_cli.py session <scenario folder>` this file reads session.json in its working folder, writes
the files the scenario scripts for that kind of session, and records what the session was given. Run
as `paper_cli.py tex paper.tex` it is the TeX command: it fails on `\\undefinedmacro` and otherwise
leaves paper.log and a paper.pdf that carries the SHA-256 of the manuscript it was given, so that a
test can tell the PDF of one text from that of another. The log reports, in the words of TeX, a line of
the manuscript with `% wide` as 69pt wider than the text block and one with `% nearly` as 2.5pt wider. A
line with `% tight` stands for a display that fits its line only with its spaces closed up: it is reported,
as 12.5pt too wide, only when the manuscript carries the lines with which the paper command measures the
room of the displays. A line with `% squeezed` stands for a display that is too wide even so: it is
reported as 2.5pt too wide without those lines and as 12.5pt too wide with them.

The script of a scenario gives, for a key, what the sessions with that key write, one entry for each
session in turn and the last entry for every later one. A session looks for `<kind>:<section>`, then,
when its section is `<word>-<rest>`, as that of a repair of one section is, for `<kind>:<word>`, then
for `<kind>`. An entry maps each file to its text. With the key `@answers` and an action, `revised` or
`kept`, a repair session also writes `output/response.json` with that answer to every finding of its
`findings.json`, each with the note `<action> <number>`, as a session does that repairs the LaTeX and
leaves every part unchanged. With the key `@stopped` it stands for a session
that a safeguard of the AI system stopped, and with `@refused` for one whose provider has no capacity
for the model: the session writes the files of the entry, prints what the CLI prints in that case and
ends with the exit code 1. Sessions may run side by side, so the record of the calls is kept under a
lock file.
The kinds and the sections are those with which paper.py launches its sessions. Those of a narrow repair have the
section `narrow-<kind>` or `narrow-<kind>-<section>`, so `repair:narrow` scripts all of them.

`together.json` in the scenario folder lists groups of keys: a session whose own key is in a group
waits, before it writes anything, until a session of every key of the group has started, and its
call records under "met" whether they all did. Sessions that the command runs one after another
never meet.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time


def stand_in_session(scenario):
    folder = Path.cwd()
    task = json.loads((folder / 'session.json').read_text(encoding='utf-8'))
    own = f"{task['kind']}:{task['section']}"
    names = [own] + ([own.split('-')[0]] if '-' in (task['section'] or '') else []) + [task['kind']]
    # Sessions of one group wait for each other, which they can only do when the command runs them side by side.
    groups = scenario / 'together.json'
    group = next((g for g in (json.loads(groups.read_text(encoding='utf-8')) if groups.exists() else []) if own in g), None)
    met = None
    if group:
        present = lambda k: scenario / ('present-' + k.replace(':', '-'))
        present(own).touch()
        deadline = time.time() + 20
        while not (met := all(present(k).exists() for k in group)) and time.time() < deadline:
            time.sleep(0.05)
    entry = play(scenario, folder, task, names, met=met)
    return ended('@stopped' in entry, '@refused' in entry)


# What follows, up to the stand-in for TeX, tests/finalize_cli.py uses for its sessions as well.

def play(scenario, folder, task, names, **more):
    """Write into the session's folder what the script of the scenario gives for the first of the keys `names` that
    it has, and record the call, with `more` beside what every record holds. Returns the entry of the script that
    was played, which is empty where the script has none of the keys."""
    sys.stdin.reconfigure(encoding='utf-8')  # the command hands over the bytes of a UTF-8 file, whatever the locale
    prompt = sys.stdin.read()
    script = json.loads((scenario / 'script.json').read_text(encoding='utf-8'))
    key = next((k for k in names if k in script), None)
    generated = {'cli.stdout.jsonl', 'cli.stderr.log', 'worker-settings.json', 'worker-mcp.json'}
    given = sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*')
                   if p.is_file() and not (p.parent == folder and p.name in generated))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from runtime_support import InstanceLock, write_text
    finally:
        sys.path.pop(0)
    # The interruption test in test_finalize.py holds this marker until it releases the session.
    while (scenario / 'calls.lock').exists():
        time.sleep(0.01)
    entry = {}
    with InstanceLock(scenario / 'calls.os-lock', holder='scenario', wait=float('inf')):
        record = scenario / 'calls.json'
        calls = json.loads(record.read_text(encoding='utf-8')) if record.exists() else []
        if key is not None:
            entries = script[key]
            entry = entries[min(sum(c['key'] == key for c in calls), len(entries) - 1)]
            for source, target in entry.get('@copy', []):
                if (folder / source).is_dir():
                    shutil.copytree(folder / source, folder / target, dirs_exist_ok=True)
                else:
                    (folder / target).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(folder / source, folder / target)
            for name, content in entry.items():
                if not name.startswith('@'):
                    (folder / name).parent.mkdir(parents=True, exist_ok=True)
                    (folder / name).write_text(content, encoding='utf-8', newline='\n')
            if '@answers' in entry:
                found = json.loads((folder / 'findings.json').read_text(encoding='utf-8'))
                count = len(found['findings'] if isinstance(found, dict) else found)
                (folder / 'output' / 'response.json').write_text(json.dumps(
                    [{'finding': number, 'action': entry['@answers'], 'note': f"{entry['@answers']} {number}"}
                     for number in range(1, count + 1)]), encoding='utf-8', newline='\n')
        calls.append({'key': key, 'kind': task['kind'], 'section': task['section'], 'folder': folder.name,
                      'given': given, 'prompt': prompt, **more})
        write_text(record, json.dumps(calls))
    return entry


def ended(stopped, refused):
    """Write what the CLI of a session writes as it ends, and return its exit code. `refused` stands for a provider
    that has no capacity for the model, `stopped` for a safeguard of the AI system that stopped the session, and
    neither for a session that did its work."""
    if refused:
        # What the Codex CLI writes when the provider has no capacity for the model.
        print(json.dumps({'type': 'error', 'message': 'Selected model is at capacity'}))
        return 1
    if stopped:
        # What the Claude CLI writes when the model refuses a request and the CLI has no other model to give it to.
        message = "API Error: the model's safeguards flagged this message. Try rephrasing the request or change your model."
        print(json.dumps({'type': 'assistant', 'is_api_error_message': True, 'error': 'invalid_request',
                          'message': {'model': '<synthetic>', 'role': 'assistant', 'stop_reason': 'refusal',
                                      'content': [{'type': 'text', 'text': message}]}}))
        print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': True, 'stop_reason': 'refusal',
                          'terminal_reason': 'api_error', 'result': message}))
        return 1
    print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Scripted session.'}}))
    return 0


def stand_in_tex(arguments):
    text = Path(arguments[-1]).read_text(encoding='utf-8')
    for number, line in enumerate(text.splitlines(), 1):
        if '\\undefinedmacro' in line:
            print(f'./paper.tex:{number}: Undefined control sequence.\nl.{number} \\undefinedmacro')
            return 1
        if '\\loggedmacro' in line:
            # TeX writes an error to its log and to the console alike, and the paper command reads both.
            error = '\n'.join(['! Undefined control sequence.', f'l.{number} \\loggedmacro', '',
                               'The control sequence above was never defined.', ''])
            Path('paper.log').write_text(error + '\n', encoding='utf-8')
            print(error)
            return 1
    log = ['This is a stand-in for TeX.']
    for number, line in enumerate(text.splitlines(), 1):
        if '% wide' in line:
            log += [f'Overfull \\hbox (69.23543pt too wide) detected at line {number}', '[]']
        if '% nearly' in line:
            log += [f'Overfull \\hbox (2.5pt too wide) in paragraph at lines {number}--{number + 1}', '[]']
        # The lines with which the paper command measures the displays name \paper@equation.
        if '% tight' in line and '\\paper@equation' in text:
            log += [f'Overfull \\hbox (12.5pt too wide) detected at line {number}', '[]']
        if '% squeezed' in line:
            width = '12.5pt' if '\\paper@equation' in text else '2.5pt'
            log += [f'Overfull \\hbox ({width} too wide) detected at line {number}', '[]']
    Path('paper.log').write_text('\n'.join(log) + '\n', encoding='utf-8')
    # The PDF carries the digest of the text it was made from, as the PDF that TeX makes depends on the manuscript.
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
    Path('paper.pdf').write_bytes(f'%PDF-1.4 stand-in for the text {digest}\n'.encode('ascii'))
    return 0


if __name__ == '__main__' and sys.argv[1:2] == ['session']:
    raise SystemExit(stand_in_session(Path(sys.argv[2])))
if __name__ == '__main__' and sys.argv[1:2] == ['tex']:
    raise SystemExit(stand_in_tex(sys.argv[2:]))
