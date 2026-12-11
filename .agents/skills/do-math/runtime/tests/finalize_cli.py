"""The stand-ins that tests/test_finalize.py launches in place of the CLI of a session, of Lake and of the command that reports the version of Lean.

Run as `finalize_cli.py session <scenario folder>` it reads session.json in its working folder and writes
what `script.json` of the scenario gives for that kind of session: for the key `<kind>:<section>`,
or else `<kind>`, one entry for each session in turn and the last entry for every later one. An
entry maps a path under the session's folder to its text; the key `@copy` lists pairs of paths, each
a file or folder of the session copied to another place in it. An entry with the key `@stopped` stands
for a session that a safeguard of the AI system stopped, one with `@refused` for one whose provider has
no capacity for the model, and one with `@failed` for one whose CLI ended with an error that is neither,
before the session wrote anything: the stand-in then prints what such a CLI prints and ends with exit
code 1, and the value of the key is not read. Every call is recorded with the files the session was
given. Run as `finalize_cli.py lake ...` it is Lake, and it adds the arguments of every call as one line
to `lake-calls.txt` of the scenario: `build` fails where Challenge.lean holds the text that `lake.json` of the
scenario names under `build_fails_when`, and otherwise succeeds and writes into `built.json` of the
scenario the packages folder that the manifest of the built project names; `env lean DoMathExtract.lean`
runs the stand-in compiler's extraction, after one more hypothesis was put behind the text of Challenge.lean
that `lake.json` names under `elaborates_otherwise`, as where Lean elaborates what that file prints to another
statement than the library's; `env lean Check.lean` prints an axioms line for every name
that Check.lean asks about, with the axioms that `lake.json` gives the name under `axioms` (`propext` and
`Quot.sound` for a name it does not give there) and no such line for a name it gives null, and fails at a
name that no module Check.lean imports declares; and every
call fails when `lake.json` names under `needs_variable` a variable that its environment does not have.
Run as `finalize_cli.py version` it is Lean's version command.
"""
import json
import os
from pathlib import Path
import re
import sys

from paper_cli import ended, play  # how a session is played and what its CLI writes as it ends


def stand_in_session(scenario):
    folder = Path.cwd()
    task = json.loads((folder / 'session.json').read_text(encoding='utf-8'))
    entry = play(scenario, folder, task, [f"{task['kind']}:{task['section']}", task['kind']], model=task.get('model'))
    if '@failed' in entry:
        # An error of the CLI that is no refusal of the provider, as when the connection to it is lost.
        print(json.dumps({'type': 'error', 'message': 'stream disconnected before completion'}))
        return 1
    return ended('@stopped' in entry, '@refused' in entry)


def stand_in_lake(scenario, arguments):
    settings = json.loads((scenario / 'lake.json').read_text(encoding='utf-8')) if (scenario / 'lake.json').exists() else {}
    with (scenario / 'lake-calls.txt').open('a', encoding='utf-8') as stream:
        stream.write(' '.join(arguments) + '\n')
    needed = settings.get('needs_variable')
    if needed and not os.environ.get(needed):
        print(f'error: the stand-in for Lake was started without {needed} in its environment')
        return 1
    if arguments == ['build']:
        failing = settings.get('build_fails_when')
        if failing and failing in Path('Challenge.lean').read_text(encoding='utf-8'):
            print('error: Challenge.lean: the stand-in refuses this text')
            return 1
        manifest = json.loads(Path('lake-manifest.json').read_text(encoding='utf-8'))
        (scenario / 'built.json').write_text(json.dumps({'packagesDir': manifest['packagesDir']}), encoding='utf-8')
        return 0
    if arguments[:2] == ['env', 'lean'] and arguments[2] == 'DoMathExtract.lean':
        import canon_lean
        other = settings.get('elaborates_otherwise')
        if other:
            # The stand-in compiler makes a statement's hash from its text, so a statement that is printed and read
            # again always has the hash it had. Lean can elaborate it to another term; this stands for that.
            challenge = Path('Challenge.lean')
            challenge.write_text(challenge.read_text(encoding='utf-8').replace(other, other + ' (h : True)'),
                                 encoding='utf-8', newline='\n')
        return canon_lean.extract('.', 'DoMathExtract.lean')
    if arguments[:2] == ['env', 'lean'] and arguments[2] == 'Check.lean':
        import canon_lean
        text = Path('Check.lean').read_text(encoding='utf-8')
        # As in Lean, a name is known when a module that the file imports, directly or through others, declares it.
        visible = canon_lean.imported('.', re.findall(r'^import (\S+)$', text, re.M))
        declared = {declaration['user'] for declaration in canon_lean.library('.')
                    if declaration['module'] in visible and not declaration['private']}
        for name in re.findall(r'^#print axioms (\S+)$', text, re.M):
            if name not in declared:
                print(f'Check.lean: the stand-in finds no declaration {name} in the modules the file imports')
                return 1
            axioms = settings.get('axioms', {}).get(name, ['propext', 'Quot.sound'])
            if axioms is None:  # what is printed for this name holds no axioms line that the program can read
                print(f'{name} : a statement')
                continue
            print(f"{name} : a statement\n'{name}' depends on axioms: [{', '.join(axioms)}]" if axioms
                  else f"'{name}' does not depend on any axioms")
        return 0
    return 2


if __name__ == '__main__' and sys.argv[1:2] == ['session']:
    raise SystemExit(stand_in_session(Path(sys.argv[2])))
if __name__ == '__main__' and sys.argv[1:2] == ['lake']:
    raise SystemExit(stand_in_lake(Path(sys.argv[2]), sys.argv[3:]))
if __name__ == '__main__' and sys.argv[1:2] == ['version']:
    print('Lean (version 4.99.0, stand-in)')
    raise SystemExit(0)
