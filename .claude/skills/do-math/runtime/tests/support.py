"""Shared fixture of the runtime tests: a small instance whose canon is compiled by the stand-in compiler.

An instance is created once per test process for each variant of the root (template), by the operator's
`init` command (runner.main), whose `initialize` builds the canon through a real broker with
tests/canon_lean.py as its compiler. A test works on a copy of its own, made when the test first uses it.
Tests that change the canon go through the real candidate, build and publication path with the
helpers below; nothing here writes the index or the model by hand.
"""
import atexit
from contextlib import contextmanager
from copy import deepcopy
import functools
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import canon_index
from canon_tool import build_candidate, main as canon_tool_main, verify
from check import check_session, tree_hashes
from examine import main as examine_main
import launch
from lean_broker import Paths, broker_alive, terminate_tree
from runner import Runner, main, uid
from runtime_support import alive, read_json, remove_tree, write_json
from settings import defaults, validate

HERE = Path(__file__).resolve().parent
PASS = {'title': 'A pass', 'description': 'What its batch changed.'}  # what an organizer says of its batch
# What verdicts has review write of each approach entry and understanding text of a candidate (entry_reviews).
ENTRY_REVIEW = 'The text records what the work found.'
POPEN = subprocess.Popen  # captured before any test patches it

# The window that the model list of the tests gives each of its models, as the provider's list gives one.
CODEX_LISTED = 872_000


def codex_models(home, *slugs, window=CODEX_LISTED, age=0, **more):
    """Write the model list of a Codex CLI into its folder `home`, in the form in which the CLI keeps it: one
    entry for each of `slugs`, with the fields the runner reads and some of those it passes on. The list says
    that it was fetched `age` seconds ago."""
    home.mkdir(parents=True, exist_ok=True)
    fetched = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(time.time() - age)) + '.491746800Z'
    write_json(home / 'models_cache.json', {
        'fetched_at': fetched, 'etag': 'W/"tests"', 'client_version': '0.173.0',
        'models': [{'slug': slug, 'display_name': slug, 'context_window': 272_000, 'max_context_window': window,
                    'effective_context_window_percent': 95,
                    'model_messages': {'instructions_template': 'The instructions of the provider.'}, **more}
                   for slug in slugs]})
    return home / 'models_cache.json'


# The folder of the Codex CLI as the tests see it. A session that the runner launches on Codex is given the
# entry of its model from the list the CLI keeps there (launch.codex_model_list), and its host looks there for
# the CLI's record of the conversation (ending.followed). The tests have a folder of their own for both, so
# they neither read nor need an installation of the CLI on the machine. It holds the models that the settings
# of the fixture and the session records of the tests name.
CODEX_HOME = Path(tempfile.mkdtemp(prefix='do-math-codex-home-'))
atexit.register(shutil.rmtree, CODEX_HOME, ignore_errors=True)
codex_models(CODEX_HOME, 'gpt-6.1-sol', 'test')
os.environ['CODEX_HOME'] = str(CODEX_HOME)
# Before it reads that list the runtime has the CLI bring it up to date (launch.codex_refresh), by a command of
# the CLI itself. The tests have no CLI to run, and their list is as they wrote it, so the command is stood in
# for throughout a test process; test_context runs the real function against stand-in programs.
CODEX_REFRESH = launch.codex_refresh
launch.codex_refresh = lambda executable: None
launch.CODEX_LIST_SECONDS = 10 ** 9  # a run of the tests can last longer than a list may be old
launch.CODEX_LIST_PAUSE = 0

DEFS = '''module

@[expose] public section

namespace Small

/-- The sum of the first `n` odd numbers. -/
def oddSum : Nat → Nat
  | 0 => 0
  | n + 1 => oddSum n + (2 * n + 1)

end Small
'''
ROOT = '''module

public import Small.Defs

@[expose] public section

namespace Small

/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  sorry

end Small
'''
RECORDS = {
    'Small/oddSum.md': '''---
short: sum of odd numbers
weight: unit
---
## Description

The sum of the first n odd numbers, defined by recursion on n.
''',
    'Small/root.md': '''---
short: odd numbers sum to a square
weight: unit
---
## Description

The sum of the first n odd numbers equals n times n.

## Statement

For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.
''',
}
# The same root as one closed proposition. The stand-in compiler confirms a `refutes:` claim by comparing
# the texts of two statements, which it can do only for statements without binders before the colon. The
# negation of this root, `¬ (∀ n : Nat, oddSum n = n * n)`, is such a statement and is valid Lean as well.
ROOT_CLOSED = ROOT.replace('theorem root (n : Nat) : oddSum n = n * n', 'theorem root : ∀ n : Nat, oddSum n = n * n')
CHALLENGE = DEFS + '-- do-math: root\n' + ROOT.split('public import Small.Defs\n\n')[1]
# The same root with a binder that has no name. Lean names such a binder after the module, so the statement
# hash of this root is another in another module while its text and its term stay the same (canon_lean.py).
ROOT_UNNAMED = ROOT.replace('theorem root (n : Nat) : oddSum n = n * n',
                            'theorem root (n : Nat) [Inhabited Nat] : oddSum n = n * n')
ROOTS = {'default': ROOT, 'closed': ROOT_CLOSED, 'unnamed': ROOT_UNNAMED}


def theorem(name, statement, uses=(), proof='sorry', doc=None):
    """The Lean text of a statement in the stand-in compiler's subset.

    An informal proof names in Lean what it rests on, one `have` per element, and ends in `sorry`.
    With another last line, such as `rfl`, the proof counts as complete in Lean."""
    lines = [f'/-- {doc or "A statement of the test canon."} -/', f'theorem {name} {statement} := by']
    lines += [f'  have h{number} := {used}' for number, used in enumerate(uses, 1)]
    return '\n'.join(lines + ['  ' + proof])


def record_text(description, weight='step', proof=None, statement=None, **meta):
    lines = ['---', f'weight: {weight}'] + [f'{key}: {value}' for key, value in meta.items()] + ['---',
             '## Description', '', description, '']
    if statement:
        lines += ['## Statement', '', statement, '']
    if proof:
        lines += ['## Proof', '', proof, '']
    return '\n'.join(lines)


def module_text(body, imports=('Small.Defs',)):
    header = ''.join(f'public import {name}\n' for name in imports)
    return f'module\n\n{header}\n@[expose] public section\n\nnamespace Small\n\n{body.strip()}\n\nend Small\n'


# The canon of the variant 'layered'. The root's module imports `Small.Facts`, which imports the definitions
# and holds a proved theorem. `Small.Side` imports the definitions as well, and the root's module does
# not import it. The modules that the root's module imports, directly or through one another, are `Small.Defs`
# and `Small.Facts` (canon.definition_modules).
ROOTS['layered'] = ROOT.replace('public import Small.Defs', 'public import Small.Facts')
LAYERED = {
    'lean/Small/Facts.lean': module_text(theorem('factZero', ': oddSum 0 = 0', proof='exact rfl')),
    'lean/Small/Side.lean': module_text(theorem('sideOne', ': oddSum 1 = 1')),
    'records/Small/factZero.md': record_text('The empty sum is zero.', weight='unit'),
    'records/Small/sideOne.md': record_text('The first odd number is one.'),
}


# One model of each provider, so that the tests can exercise a list's alternatives and the fallback between them.
TEST_MODELS = [{'model': 'codex/gpt-6.1-sol', 'effort': 'xhigh'}, {'model': 'claude/opus', 'effort': 'xhigh'}]


def fixture_settings():
    config = defaults()
    # Derive the thread budget from the host and keep the tests independent of the literature server.
    config.update(max_sessions=2, retry_seconds=1, retry_max_seconds=2, launch_interval=0,
                  models=deepcopy(TEST_MODELS), roles={}, mcp_servers={})
    config['lean'].update(command=[sys.executable, '-B', str(HERE / 'canon_lean.py')],
                          version_command=[sys.executable, '-B', str(HERE / 'canon_lean.py'), '--version'],
                          min_free_memory_mb=0, memory_budget_mb=512, cpu_threads_budget=None, calibration_expect_mb=64,
                          priority='normal')  # the stand-in compiler competes on equal terms with other load
    return config


def write_canon(folder, root=ROOT, more=()):
    """The canon a test instance is created from; `more` holds the further files of a variant by their paths."""
    for name, text in (('lean/Small/Defs.lean', DEFS), ('lean/Small/Root.lean', root),
                       *(('records/' + key, value) for key, value in RECORDS.items()), *dict(more).items()):
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='\n')


def stop_broker(instance):
    info = broker_alive(Paths(instance))
    if info and alive(info['process']):
        terminate_tree(info['process']['pid'])
        deadline = time.monotonic() + 10
        while alive(info['process']) and time.monotonic() < deadline:
            time.sleep(0.05)


def kept_copy(instance, prefix):
    """A copy of an instance that is kept for the whole test process: taken with the instance's broker
    stopped, in a temporary folder that is removed when the process ends."""
    stop_broker(instance)
    base = Path(tempfile.mkdtemp(prefix=prefix))
    atexit.register(remove_tree, base)
    shutil.copytree(instance, base / 'instance')
    return base / 'instance'


def _command_file(folder, name, script, scenario):
    """Forward the CLI arguments to a test script after its scenario folder."""
    cli = Path(folder) / (name + '.cmd' if os.name == 'nt' else name)
    command = f'"{sys.executable}" -B "{HERE / script}" "{scenario}"'
    if os.name == 'nt':
        cli.write_text(f'@{command} %*\r\n', encoding='utf-8')
    else:
        cli.write_text(f'#!/bin/sh\nexec {command} "$@"\n', encoding='utf-8')
        cli.chmod(0o755)
    return cli


def light_command_file(folder, scenario):
    """The Claude CLI for light.py. The script reads its instructions and records each call in scenario."""
    return _command_file(folder, 'claude', 'light_cli.py', scenario)


def examiner_cli(folder, scenario, provider):
    """The CLI for one provider in examine.py. The script records its calls in scenario."""
    return str(_command_file(folder, provider + '-examiner', 'examiner_cli.py', scenario))


def examiner_clis(folder, scenario):
    return {provider: examiner_cli(folder, scenario, provider) for provider in ('codex', 'claude')}


def session_record(sid, role, job, status='running', **fields):
    """A session's entry in the runner's state, with every key that dispatch writes (Runner.dispatch).

    `fields` replace a value given here or add a key that a later step of the runner writes, such as `exit_code`."""
    return {'id': sid, 'role': role, 'job': job, 'status': status, 'model': 'codex/gpt-6.1-sol', 'effort': 'xhigh',
            'provider': 'codex', 'started_at': time.time(), 'host': None, 'cli': None, 'record': None,
            **fields}


_TEMPLATES = {}
_SCENARIOS = {}


def template(variant='default'):
    """One compiled instance per root variant for the whole test process; every test works on a copy of it."""
    if variant not in _TEMPLATES:
        base = Path(tempfile.mkdtemp(prefix='do-math-template-'))
        atexit.register(remove_tree, base)
        (base / 'goal.md').write_text('For every natural number n, the sum of the first n odd numbers is n * n.',
                                      encoding='utf-8')
        write_json(base / 'settings.json', fixture_settings())
        if variant == 'challenge':
            source = base / 'canon'
            (source / 'records' / 'Small').mkdir(parents=True)
            (source / 'Challenge.lean').write_text(CHALLENGE, encoding='utf-8')
            for relative, text in RECORDS.items():
                (source / 'records' / relative).write_text(text, encoding='utf-8')
        else:
            write_canon(base / 'canon', ROOTS[variant], LAYERED if variant == 'layered' else ())
        # By the command the operator runs, so that its arguments and its exit code are part of every test's start.
        with patch('builtins.print') as shown:
            refused = main(['init', str(base / 'instance'), '--root', str(base / 'goal.md'),
                            '--canon', str(base / 'canon'), '--root-declaration', 'Small.root',
                            '--settings', str(base / 'settings.json')])
        if refused:
            raise RuntimeError(f'init refused the canon of the fixture: {shown.call_args}')
        _TEMPLATES[variant] = base / 'instance'
    return _TEMPLATES[variant]


def shorten_pauses(case):
    """Shorten the pauses of every build that the test `case` waits for.

    A client that waits for a build looks for its result at pauses that grow to a second
    (lean_broker.await_record), and the broker looks four times a second for what it has to do and starts one
    compile at a look. That suits a compile of minutes. A build of the stand-in compiler ends within seconds,
    and much of what a test waits for it would be those pauses, so both are shortened here: the broker is
    started through canon_lean.py, which runs the real one with a shorter pause. The pauses of a client are
    tested on a stand-in clock in test_waiting.py."""
    pauses = patch.multiple('lean_broker', WAIT_FIRST=0.05, WAIT_CAP=0.05, SCRIPT=HERE / 'canon_lean.py')
    pauses.start()
    case.addCleanup(pauses.stop)


class InstanceCase(unittest.TestCase):
    root_variant = 'default'  # 'closed' states the root without binders, so that its negation can be stated
    expect_mb, patience = 64, 120  # of a build: the memory expected for one compile in MiB, the seconds it may take
    changes_guides = False  # set by a class or a test that writes into the guides; it then works on a copy of them

    def setUp(self):
        shorten_pauses(self)
        # The folder is removed by remove_tree, as the folders this fixture keeps are. The host of a compile holds
        # its log for a moment after it has recorded the exit, and that removal waits for the file.
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.root)
        self.starts_from = self.starting_instance()

    @functools.cached_property
    def instance(self):
        """The test's own copy of the instance it starts from, made when the test first asks for it.

        A test that asks for a scenario before it has used its instance is given a copy of that scenario
        and no other (scenario), and a test that uses no instance is given none."""
        folder = self.root / 'instance'
        shutil.copytree(self.starts_from, folder)
        self.addCleanup(stop_broker, folder)
        return folder

    @functools.cached_property
    def skill(self):
        """The folder of guides a runner is given; a session's pack and its resume texts are read from it.

        It is the installed skill, which a runner and a session host read and do not write. Where
        `changes_guides` is set, by a class for all of its tests or by one test before it first asks, it is
        the test's own copy of the installed guides, made when the test first asks for it."""
        installed = Path(__file__).resolve().parents[2]
        if not self.changes_guides:
            return installed
        folder = self.root / 'skill'
        for name in ('reference', 'roles', 'resume'):
            shutil.copytree(installed / name, folder / name)
        return folder

    def starting_instance(self):
        """The instance a test receives a copy of: the one `init` created.

        A subclass that keeps a published state for the whole test process returns that state once it
        has made it, so that each of its tests receives one copy and not a second one in its place."""
        return template(self.root_variant)

    @contextmanager
    def mock_launch(self, engine):
        """Record Popen calls without starting children. Give each host the test runner's live PID."""
        with patch('runner.subprocess.Popen') as launch:
            launch.return_value.pid = engine.identity['pid']
            yield launch

    def configure(self, **changes):
        """Change settings.json of the instance; keys given under `lean` are merged into the Lean settings."""
        config = read_json(self.instance / 'settings.json')
        config['lean'].update(changes.pop('lean', {}))
        config.update(changes)
        write_json(self.instance / 'settings.json', config)

    def scenario(self, name, build):
        """Research state that several tests start from, published once per test process.

        The first test that asks for a scenario builds it through the real publication path, on a
        fresh copy of the instance as it was created, and a copy of the built instance is kept. Every
        test that asks receives the scenario in place of its instance, whatever it did before; a test
        that has not used its instance yet is given the scenario as its one copy. The settings of the
        asking test stay in force. A build can start from another scenario by asking for that one first.

        A scenario is kept under its name, the root variant and the module that defines `build`. The scenarios
        that this file defines are shared by every module that asks for them, and two test modules that run in
        one process and give two different states the same name each have their own."""
        key = (build.__module__, self.root_variant, name)
        # A test works on a copy once it has asked for `instance`; until then there is none to replace.
        settings = read_json((self.instance if 'instance' in vars(self) else self.starts_from) / 'settings.json')

        def replace_instance(source):
            if 'instance' in vars(self):
                stop_broker(self.instance)
                remove_tree(self.instance)
                shutil.copytree(source, self.instance)
            else:
                self.starts_from = source

        if key not in _SCENARIOS:
            replace_instance(template(self.root_variant))
            build()
            _SCENARIOS[key] = kept_copy(self.instance, 'do-math-scenario-')
        else:
            replace_instance(_SCENARIOS[key])
        write_json(self.instance / 'settings.json', settings)

    # -- candidates and their publication, through the real path ------------------------------------------

    def candidate(self, modules=None, replace=None, records=None, approaches=None, understanding=None,
                  questions=None, resolutions=None, imports=None, title='A contribution', prepare=True):
        """A prepared candidate folder. modules, records, approaches and understanding map relative
        paths to text; replace maps a declaration to its new complete text, or to None for a replacement that
        names no file and keeps the declaration the canon has."""
        folder = self.root / ('candidate-' + uuid.uuid4().hex)
        for sub, files in (('lean', modules), ('records', records), ('approaches', approaches),
                           ('questions', understanding)):
            for name, text in (files or {}).items():
                path = folder / sub / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding='utf-8', newline='\n')
        entries = []
        for number, (name, text) in enumerate((replace or {}).items()):
            entries.append({'declaration': name, 'imports': (imports or {}).get(name, [])})
            if text is not None:
                path = folder / 'replace' / f'{number}.lean'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding='utf-8', newline='\n')
                entries[-1]['file'] = f'replace/{number}.lean'
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / 'change.json', {'title': title, 'description': 'A precise contribution with its limitations.',
                                            'replace': entries, 'questions': questions or [],
                                            'resolutions': resolutions or []})
        if prepare:
            self.prepare(folder)
        return folder

    def prepare(self, folder, role='peer', expect_ok=True):
        """The receipt of a candidate, written into its folder as prepared.json: the candidate is built and
        checked as the command `prepare` builds and checks one, without the check of its descriptions.

        The command has build_candidate check the descriptions as well (canon_tool.prepare, `descriptions=True`).
        It then refuses a change that adds a module without the line of that module, and its receipt names the
        descriptions the change carries with the revision they were prepared against, which the publication of
        a change with descriptions reads (canon.apply_written). The receipt made here has no such part. So a
        candidate of a test can add a module without a line, which the command refuses to a session, and a test
        whose candidate carries descriptions, or that is about what `prepare` asks of them, prepares by the
        command (IndexCase.prepare_command in test_index.py, DescentTests.prepared in test_search.py)."""
        result = build_candidate(self.instance, 'test', folder, self.root / ('prepare-' + uuid.uuid4().hex),
                                 self.expect_mb, self.patience, role)
        self.assertIsNotNone(result, 'the candidate build did not finish')
        write_json(folder / 'prepared.json', result)
        if expect_ok:
            self.assertTrue(result['ok'], result['errors'])
        return result

    def receipt(self, output, *results):
        """descriptions/tests.json as the command descent-test writes it, with the folder of the test it names
        as that command's work leaves it (search.submit, search.descent_work). A result is (kind, name,
        purpose, outcome): True for a test that passed, False for one that failed, 'unavailable' for a reader
        that was refused. The tests of the command itself, with a stand-in for the reader, are in test_search.py."""
        output = Path(output)
        rows = []
        for kind, name, purpose, outcome in results:
            text = canon_index.description_file(output, kind, name).read_text(encoding='utf-8')
            row = {'target': name, 'kind': kind, 'text_sha': canon_index.text_sha(text),
                   'level': canon_index.parent(name, 'Small'), 'purpose': purpose}
            row.update({'unavailable': 'usage_limit'} if outcome == 'unavailable' else
                       {'opened': [name] if outcome else ['Small.Root'], 'passed': bool(outcome)})
            rows.append(row)
        tests = {'reader': {'model': 'claude/sonnet', 'effort': 'low'}, 'revision': 0, 'results': rows}
        work = 't-' + uid('w')
        folder = self.instance / 'runner/search' / work
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / 'request.json', {'kind': 'descent-test', 'key': work, 'caller': output.parent.name})
        write_json(folder / 'result.json', {'complete': True, 'text': '', 'tests': tests})
        write_json(output / 'descriptions/tests.json', {**tests, 'work': work})
        return work

    def verdicts(self, folder, **overrides):
        """An assessment that confirms and accepts every proof of a prepared candidate, unless overridden, with
        ENTRY_REVIEW as the commentary on each approach entry and understanding text the candidate carries."""
        receipt = read_json(folder / 'prepared.json')
        change = read_json(folder / 'change.json')
        rows = []
        for name in receipt['added'] + receipt['replaced']:
            entry = receipt['entries'][name]
            proved = entry['kind'] == 'theorem' and (entry['lean_proof'] == 'complete' or entry['written_proof'])
            row = {'element': name, 'correct': 'confirmed' if proved else 'not_applicable',
                   'accepted': bool(proved), 'reason': 'Argument checked.'}
            if name in receipt['replaced']:
                row['replaces'] = True
            row.update(overrides.get(name, {}))
            rows.append(row)
        texts = [path.relative_to(folder).as_posix() for sub in ('approaches', 'questions')
                 for path in sorted((folder / sub).rglob('*.md'))]
        return {'publish': True, 'reason': 'Useful work.', 'contribution': 'Closed what it took on.',
                'entry_reviews': {text: ENTRY_REVIEW for text in texts},
                'feedback': 'feedback.md', 'elements': rows, 'concerns': [], 'findings': [],
                'questions': [{'proposal': q['id'], 'verdict': 'admitted', 'reason': 'Important and exactly stated.'}
                              for q in change['questions']],
                'resolutions': [{'proposal': r['id'], 'resolved': True, 'reason': 'The account settles the question.'}
                                for r in change['resolutions']]}

    def publish(self, folder, assessment=None, role='attempt', question=None, engine=None, expect=True):
        """Publish a prepared candidate as the runner does after a review: queue it and carry it through.

        The review's output passes the transport check first, which the runner makes before it queues a
        publication. If a verdict or a finding confirms a complete Lean proof in the candidate and the
        assessment names no build, run the reviewer's verification command. A finding about an earlier
        published version does not require a build of this candidate."""
        engine = engine or Runner(self.instance, self.skill)
        state = engine.state
        producer, peer, review, pid = uid('s'), uid('s'), uid('s'), uid('p')
        for sid in (producer, peer, review):
            (engine.session_dir(sid) / 'output').mkdir(parents=True)
        if question:
            write_json(engine.session_dir(producer) / 'declaration.json',
                       {'question': {'id': question, 'at': time.time(), 'by': 'session'}, 'at': time.time()})
        session = engine.session_dir(review)
        task = {'kind': 'candidate', 'candidate': str(folder), 'candidate_hashes': tree_hashes(folder),
                'source': str(engine.session_dir(producer)), 'peer': str(engine.session_dir(peer))}
        write_json(session / 'input.json', {'instance': str(self.instance), 'session': review, 'role': 'review',
                                            'pipeline': pid, 'task': task})
        assessment = assessment or self.verdicts(folder)
        entries = read_json(folder / 'prepared.json')['entries']
        confirmed = {row['element'] for row in assessment.get('elements', []) if row.get('correct') == 'confirmed'}
        confirmed.update(name for item in assessment.get('findings', []) for name in item.get('validates', [])
                         if item.get('proof_versions', {}).get(name) == 'candidate')
        if 'formal_check' not in assessment and any(
                entries.get(name, {}).get('lean_proof') == 'complete' for name in confirmed):
            with patch.object(subprocess, 'Popen', POPEN), patch('builtins.print') as shown:
                self.assertEqual(verify(session, self.expect_mb, self.patience), 0, shown.call_args)
            build = read_json(session / 'work/verify/outcome.json')['build']
            assessment = {**assessment, 'formal_check': {'build': build}}
        write_json(session / 'output/assessment.json', assessment)
        (session / 'output/feedback.md').write_text('Checked.', encoding='utf-8')
        self.assertEqual(check_session(session), [])
        key = pid + ':review:' + peer
        state['pipelines'][pid] = {'id': pid, 'role': role, 'stage': 'review', 'producer': producer, 'peer': peer,
                                   'review': review, 'record': None, 'element': None, 'previous_peers': []}
        state['jobs'][pid + ':producer'] = {'id': pid + ':producer', 'role': role, 'task': {}, 'pipeline': pid,
                                            'status': 'done', 'session': producer, 'retries': 0, 'not_before': 0}
        state['jobs'][key] = {'id': key, 'role': 'review', 'pipeline': pid, 'status': 'running', 'session': review,
                              'retries': 0, 'not_before': 0, 'task': task}
        for sid, session_role, job in ((producer, role, pid + ':producer'), (peer, 'peer', key), (review, 'review', key)):
            state['sessions'][sid] = session_record(sid, session_role, job, 'ended', model='codex/test', effort='low')
        state['sessions'][review]['status'] = 'publishing'
        state['publish_queue'].append({'session': review, 'job': key, 'kind': 'change'})
        engine.save()
        self.drain(engine)
        record = state['pipelines'][pid]['record']
        if expect:
            self.assertEqual(state['pipelines'][pid]['stage'], 'done', state['jobs'][key].get('last_error'))
            self.assertIsNotNone(record, f'Pipeline {pid} ended without publishing the candidate')
            self.assertIn(record, engine.model['changes'])
            self.assertEqual(read_json(self.instance / 'knowledge/events' / (record + '.json'))['pipeline'], pid)
        return record, engine

    def drain(self, engine):
        """Carry queued publications to their end; a build goes through the instance's broker."""
        deadline = time.monotonic() + self.patience
        while engine.state['publication'] or engine.state['publish_queue']:
            with patch.object(subprocess, 'Popen', POPEN):
                engine.publish()
            self.assertLess(time.monotonic(), deadline, 'publication did not finish')
            if engine.state['publication']:
                time.sleep(0.05)  # its build is still running; a publication waits for nothing else

    def event(self, eid, kind, data):
        """A comprehensive review as the replay reads one: its output and its event, written here by hand.

        The output passes the transport check first, as the output of a review session does before the runner
        publishes it. The runner takes no part after that: no view is rendered and nothing is committed."""
        session = self.root / ('review-' + uuid.uuid4().hex)
        output = session / 'output'
        output.mkdir(parents=True)
        write_json(session / 'input.json', {'instance': str(self.instance), 'session': session.name, 'role': 'review',
                                            'pipeline': None, 'task': {'kind': 'comprehensive'}})
        write_json(output / 'assessment.json', data)
        (output / 'feedback.md').write_text('What the tracing found.', encoding='utf-8')
        self.assertEqual(check_session(session), [])
        sequence = max([read_json(p)['sequence'] for p in (self.instance / 'knowledge/events').glob('*.json')], default=0) + 1
        shutil.copytree(output, self.instance / 'knowledge/reviews' / eid)
        write_json(self.instance / 'knowledge/events' / (eid + '.json'),
                   {'id': eid, 'sequence': sequence, 'kind': kind, 'folder': 'reviews/' + eid})

    def questions(self, eid, items):
        """An operator publication of questions, made as the operator makes it."""
        source = self.root / ('questions-' + uuid.uuid4().hex + '.json')
        write_json(source, {'reason': 'The operator placed these questions on the frontier.', 'questions': items})
        code, answer = self.operator('questions', self.instance, '--file', source)
        self.assertEqual(code, 0, answer)
        with patch.object(subprocess, 'Popen', POPEN), \
                patch('runner.uid', side_effect=lambda prefix: eid if prefix == 'q' else uid(prefix)):
            engine = Runner(self.instance, self.skill)
            engine.ingest_inputs()
        event = self.instance / 'knowledge/events' / (eid + '.json')
        self.assertTrue(event.is_file(), engine.state['last_error'])

    def note_candidate(self, text):
        """The candidate of a change that touches no Lean: it replaces a record, and nothing is built for it."""
        record = RECORDS['Small/oddSum.md'] + '\n## Explanation\n\n' + text + '\n'
        return self.candidate(records={'Small/oddSum.md': record})

    def note(self, text, engine=None):
        """Publish a note_candidate as the work of an exploration of q0, where a test needs a published change
        and not its mathematics."""
        return self.publish(self.note_candidate(text), role='explore', question='q0', engine=engine)

    @functools.cached_property
    def examiner_commands(self):
        scenario = self.root / 'examiner'
        scenario.mkdir(exist_ok=True)
        return examiner_clis(self.root, scenario)

    def examined(self, session, brief='What the output contributes, and the results it builds on.'):
        """Have the output of a peer or an organizer examined as the session itself has it examined, by the command
        `examine` (examine.py), with the stand-in tests/examiner_cli.py in place of both CLIs; returns what the
        command printed. The transport check of a peer's or an organizer's output asks for such an examination.

        The session's input.json gains what dispatch gives every session and a session folder written by a test
        may lack: the settings, with the stand-in as both CLIs, the commands that the examiner is told to read the
        research with, and the user conditions."""
        session = Path(session)
        inp = read_json(session / 'input.json')
        settings = validate(inp.get('settings') or read_json(self.instance / 'settings.json'))
        inp['settings'] = {**settings, 'cli': self.examiner_commands}
        runtime = HERE.parent
        inp.setdefault('commands', {
            'canon': [sys.executable, str(runtime / 'canon_tool.py'), '<command>', str(session)],
            'lean': [sys.executable, str(runtime / 'lean_broker.py'), '<command>', str(self.instance)],
            'search': [sys.executable, str(runtime / 'search.py'), str(session)]})
        inp.setdefault('user_inputs', [])
        write_json(session / 'input.json', inp)
        written = self.root / ('brief-' + uuid.uuid4().hex + '.md')
        written.write_text(brief, encoding='utf-8')
        code, printed = self.command_line('examine', session, '--brief', written, program=examine_main)
        self.assertEqual(code, 0, printed)
        return json.loads(printed)

    def organize(self, batch=None, merge_questions=(), engine=None, account=None, **more):
        """Publish an organizer's output, as the runner publishes one. With `account`, it carries that text as its
        account of q0, in a change of its own; otherwise it carries no change."""
        engine = engine or Runner(self.instance, self.skill)
        sid = uid('s')
        session = engine.session_dir(sid)
        output = session / 'output'
        output.mkdir(parents=True)
        if batch is None:
            batch = [cid for cid in engine.model['changes'] if cid not in engine.model['organized']]
        write_json(session / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': 'organizer',
                                            'pipeline': None, 'task': {'batch': batch, 'batch_frozen': True}})
        write_json(output / 'organization.json', {**PASS, 'merge_questions': list(merge_questions), **more})
        if account is not None:
            (output / 'questions').mkdir()
            (output / 'questions/q0.md').write_text(account, encoding='utf-8', newline='\n')
            write_json(output / 'change.json', {})
            self.prepare(output, role='organizer')
        return self.publish_organization(session, engine)

    def publish_organization(self, session, engine=None, *, retry_because=None):
        """Publish what the session folder of an organizer holds, as the runner publishes it: (the ID of the
        publication, the runner). The job has the task that the session's input.json names.

        The organizer has its output examined before it ends (examined), and the output then passes the transport
        check, which the runner makes before it queues a publication."""
        engine = engine or Runner(self.instance, self.skill)
        state = engine.state
        sid, key = session.name, uid('j')
        self.examined(session)
        self.assertEqual(check_session(session), [])
        state['jobs'][key] = {'id': key, 'role': 'organizer', 'pipeline': None, 'status': 'running', 'session': sid,
                              'retries': 0, 'not_before': 0, 'task': read_json(session / 'input.json')['task']}
        state['sessions'][sid] = session_record(sid, 'organizer', key, 'publishing', model='codex/test', effort='low')
        state['publish_queue'].append({'session': sid, 'job': key, 'kind': 'organization'})
        engine.save()
        self.drain(engine)
        if retry_because:
            self.assertEqual(state['jobs'][key]['status'], 'pending')
            self.assertIn(retry_because, state['jobs'][key]['last_error'])
            return None, engine
        self.assertEqual(state['jobs'][key]['status'], 'done', state['jobs'][key].get('last_error'))
        return state['jobs'][key]['record'], engine

    def reader(self, sid='sreader', role='attempt'):
        """A session folder from which the reading commands of canon_tool can be run."""
        folder = self.instance / 'sessions' / sid
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': role,
                                           'pipeline': None, 'task': {}, 'user_inputs': []})
        return folder

    def command_line(self, *argv, program=canon_tool_main):
        """The exit code and the output of one command line of canon_tool, or of the program whose `main` is given."""
        stream = io.TextIOWrapper(io.BytesIO(), encoding='utf-8', newline='\n')
        with patch('sys.stdout', stream):
            returned = program([str(argument) for argument in argv])
        stream.flush()
        return returned, stream.buffer.getvalue().decode('utf-8')

    def operator(self, *argv):
        """One command of the operator (runner.main): its exit code and what it printed."""
        with patch('builtins.print') as shown:
            code = main([str(argument) for argument in argv])
        return code, json.loads(shown.call_args.args[0])

    def coordination(self, *argv):
        """Run coordination.main with the command's arguments in order and return its exit code and JSON."""
        from coordination import main as coordination_main
        with patch('sys.argv', ['coordination.py', *map(str, argv)]), patch('builtins.print') as shown:
            code = coordination_main()
        return code, json.loads(shown.call_args.args[0])

    def session(self, engine, sid, role='attempt'):
        """A producing session as dispatch leaves it: its pipeline on the board and its input.json in place."""
        key = engine.producer(role)
        job = engine.state['jobs'][key]
        folder = engine.session_dir(sid)
        for name in ('output', 'work', 'inbox'):
            (folder / name).mkdir(parents=True)
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': role,
                                           'pipeline': job['pipeline'], 'task': {}, 'user_inputs': []})
        engine.state['pipelines'][job['pipeline']]['producer'] = sid
        engine.state['sessions'][sid] = session_record(sid, role, key)
        job.update(status='running', session=sid)
        engine.save()
        return folder


ROOT_STATEMENTS = {'default': '(n : Nat) : oddSum n = n * n', 'closed': ': ∀ n : Nat, oddSum n = n * n'}
SUM_ZERO = ': oddSum 0 = 0'
SUM_SUCC = '(n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1)'
HELD_REASON = 'The two cases can be merged into one.'
GAP_REASON = 'The induction step is not justified.'


def finding(reason, status='confirmed', concerns=(), *, version=None, **changes):
    """Give the version the reviewer saw or 'candidate' for a proof in the proposal.

    When the targets have different versions, pass proof_versions explicitly.
    """
    if version is not None:
        names = changes.get('invalidates', []) + changes.get('validates', [])
        changes['proof_versions'] = dict.fromkeys(names, version)
    return {'concerns': list(concerns), 'status': status, 'reason': reason, **changes}


def comprehensive(findings=(), concerns=()):
    """The assessment of a comprehensive review."""
    return {'feedback': 'feedback.md', 'findings': list(findings), 'concerns': list(concerns)}


def describe(session, *elements, objective='Settle the root.', investigation='An induction on n.'):
    """Describe the work of a session's task through the command `work`: its objective, its investigation and
    the elements it names."""
    from coordination import work
    session = Path(session)
    request = session / ('work-' + uuid.uuid4().hex + '.json')
    write_json(request, {'objective': objective, 'investigation': investigation, 'elements': list(elements)})
    return work(session, request)


class ScenarioCase(InstanceCase):
    """Research states that tests start from, each published once per test process (InstanceCase.scenario).

    split    the root has an accepted informal proof that names Small.sumZero and Small.sumSucc, which have
             no proof; Small.sumTwo is settled and nothing uses it
    half     split, and Small.sumZero has an accepted informal proof
    proved   half, and Small.sumSucc has one too, so the root is settled informally
    direct   the root has an accepted informal proof that names nothing
    formal   the root has an accepted proof that is complete in Lean
    ways     two ways of proving the root over eight statements in every standing (see ways())"""

    def root_text(self, uses=(), proof='sorry'):
        """The root's declaration with a proof: informal and naming `uses`, or complete with another ending."""
        return theorem('root', ROOT_STATEMENTS[self.root_variant], uses, proof,
                       doc='The sum of the first `n` odd numbers is the square of `n`.')

    def root_formal(self, uses=()):
        """The root's declaration with a proof that is complete in Lean."""
        induction = ('induction n with\n  | zero => rfl\n  | succ k ih =>\n    rw [oddSum, ih]\n'
                     '    simp only [Nat.add_mul, Nat.mul_add, Nat.mul_one, Nat.one_mul]\n    omega')
        return self.root_text(uses, induction if self.root_variant != 'closed' else 'intro n\n  ' + induction)

    def root_record(self, proof='By induction on $n$, from the empty sum and the passage from $n$ to $n + 1$.'):
        return record_text('The sum of the first n odd numbers equals n times n.', weight='unit', proof=proof,
                           statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.',
                           short='odd numbers sum to a square')

    def peer_session(self, engine, producer, sid):
        """The peer of a producing session's pipeline, as dispatch leaves it."""
        pipeline = engine.state['jobs'][engine.state['sessions'][producer]['job']]['pipeline']
        folder = engine.session_dir(sid)
        folder.mkdir()
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': 'peer',
                                           'pipeline': pipeline, 'task': {}, 'user_inputs': []})
        # The peer's job stands in the state under the key the runner gives it (Runner.finish), so that what
        # reads the job of every session finds it (cleanup.finished_sessions).
        key = engine.enqueue('peer', {}, pipeline, pipeline + ':peer')
        engine.state['jobs'][key].update(status='running', session=sid)
        engine.state['pipelines'][pipeline].update(peer=sid, stage='peer')
        engine.state['sessions'][sid] = session_record(sid, 'peer', key)
        engine.save()
        return folder

    def replace_proof(self, name, text, proof, weight='unit', description='A statement of the test canon.',
                      engine=None):
        """Publish a new proof of an existing statement: its Lean text and a record with the written proof."""
        short = name.rsplit('.', 1)[1]
        record = (self.root_record(proof) if short == 'root' else record_text(description, weight=weight, proof=proof))
        folder = self.candidate(replace={name: text}, records={f'Small/{short}.md': record})
        return self.publish(folder, engine=engine)

    def split(self):
        def build():
            folder = self.candidate(
                modules={'Small/Parts.lean': module_text('\n\n'.join([
                    theorem('sumZero', SUM_ZERO), theorem('sumSucc', SUM_SUCC), theorem('sumTwo', ': oddSum 2 = 4')]))},
                replace={'Small.root': self.root_text(uses=['sumZero', 'sumSucc'])},
                imports={'Small.root': ['Small.Parts']},
                records={'Small/sumZero.md': record_text('The empty sum is zero.', weight='unit'),
                         'Small/sumSucc.md': record_text('Passing from n to n + 1 adds the odd number 2n + 1.', weight='unit'),
                         'Small/sumTwo.md': record_text('The first two odd numbers sum to four.', weight='unit',
                                                        proof='One plus three is four.'),
                         'Small/root.md': self.root_record()})
            self.publish(folder)
        self.scenario('split', build)

    def half(self):
        def build():
            self.split()
            self.replace_proof('Small.sumZero', theorem('sumZero', SUM_ZERO), 'A sum without terms is zero.',
                               description='The empty sum is zero.')
        self.scenario('half', build)

    def proved(self):
        def build():
            self.half()
            self.replace_proof('Small.sumSucc', theorem('sumSucc', SUM_SUCC),
                               'The sum of the first n + 1 odd numbers is the sum of the first n and the next one.',
                               description='Passing from n to n + 1 adds the odd number 2n + 1.')
        self.scenario('proved', build)

    def direct(self):
        def build():
            self.replace_proof('Small.root', self.root_text(), 'By induction on $n$, comparing consecutive squares.')
        self.scenario('direct', build)

    def formal(self):
        def build():
            self.replace_proof('Small.root', self.root_formal(), 'By induction on $n$, comparing consecutive squares.')
        self.scenario('formal', build)

    def ways(self):
        """Two ways of proving the root, with a statement in every standing beneath them.

        way 1 (the root's own proof, accepted) names colA, stepE and unitG; way 2 (rootAlt, held) names
        colA and diagD. colA is held and names leafH. stepE is an accepted step that names monoB, which
        has no proof, one recorded approach and a second proof, monoBAlt, that review did not confirm and
        that names leafH. unitG is proved in Lean. diagD is not confirmed and names the step stepF, which
        has no proof. Nothing uses strayS."""
        def build():
            statements = [theorem('leafH', ': oddSum 1 = 1'), theorem('colA', ': oddSum 2 = 4', uses=['leafH']),
                          theorem('monoB', ': oddSum 3 = 9'), theorem('unitG', SUM_ZERO, proof='rfl'),
                          theorem('stepE', ': oddSum 4 = 16', uses=['monoB']), theorem('stepF', ': oddSum 5 = 25'),
                          theorem('diagD', ': oddSum 6 = 36', uses=['stepF']), theorem('strayS', ': oddSum 7 = 49')]
            folder = self.candidate(
                modules={'Small/Ways.lean': module_text('\n\n'.join(statements))},
                replace={'Small.root': self.root_text(uses=['colA', 'stepE', 'unitG'])},
                imports={'Small.root': ['Small.Ways']},
                records={'Small/leafH.md': record_text('The first odd number is one.', weight='unit'),
                         'Small/colA.md': record_text('The first two odd numbers sum to four.', weight='unit',
                                                      proof='Split into the two terms and add them.', short='Col',
                                                      statement='The sum $1 + 3$ equals $4$.'),
                         'Small/monoB.md': record_text('The first three odd numbers sum to nine.', weight='unit', short='Mono'),
                         'Small/unitG.md': record_text('The empty sum is zero.', weight='unit'),
                         'Small/stepE.md': record_text('The first four odd numbers sum to sixteen.', proof='Add seven to nine.'),
                         'Small/stepF.md': record_text('The first five odd numbers sum to twenty-five.'),
                         'Small/diagD.md': record_text('The first six odd numbers sum to thirty-six.', weight='unit',
                                                       proof='Add eleven to twenty-five.', short='Diag'),
                         'Small/strayS.md': record_text('Seven odd numbers sum to forty-nine, which is < 50.', weight='unit'),
                         'Small/root.md': self.root_record('Way 1: from Col and Mono, through the step for four terms.')},
                approaches={'Small/monoB/induction.md': '---\ntitle: Induction on the number of terms\nsessions: s-early\n---\n'
                            '## Idea\n\nCompare the sum of three terms with the sum of two.\n\n'
                            '## Where it stops\n\nThe comparison needs the sum of two terms in a form not yet stated.\n'})
            self.publish(folder, self.verdicts(folder, **{
                'Small.colA': {'accepted': False, 'reason': HELD_REASON},
                'Small.diagD': {'correct': 'not_confirmed', 'accepted': False, 'reason': GAP_REASON}}))
            folder = self.candidate(
                modules={'Small/Way2.lean': module_text('\n\n'.join([
                    theorem('rootAlt', ROOT_STATEMENTS[self.root_variant], uses=['colA', 'diagD']),
                    theorem('monoBAlt', ': oddSum 3 = 9', uses=['leafH'])]), imports=('Small.Ways',))},
                records={'Small/rootAlt.md': record_text('The root by way 2, from Col and Diag.', weight='unit',
                                                         proof='Way 2: from Col and Diag.', proves='Small.root'),
                         'Small/monoBAlt.md': record_text('Mono from the first odd number.', weight='unit',
                                                          proof='Add three and five to one.', proves='Small.monoB')})
            self.publish(folder, self.verdicts(folder, **{
                'Small.rootAlt': {'accepted': False, 'reason': 'Way 2 repeats the case split of way 1.'},
                'Small.monoBAlt': {'correct': 'not_confirmed', 'accepted': False, 'reason': 'The addition is not carried out.'}}))
        self.scenario('ways', build)


class RefutedRootCase(ScenarioCase):
    """States in which a declaration refutes the root: its record says `refutes:` and Lean confirms the negation.

    The root of these tests is the closed proposition ROOT_CLOSED. The stand-in compiler
    reads only the structure of a proof, so the "refutation" of a true statement compiles here."""
    root_variant = 'closed'
    NEGATION = ': ¬ (∀ n : Nat, oddSum n = n * n)'

    def refuted(self):
        def build():
            folder = self.candidate(
                modules={'Small/Against.lean': module_text(theorem('notRoot', self.NEGATION))},
                records={'Small/notRoot.md': record_text('Some initial sum of odd numbers is not a square.', weight='unit',
                                                         proof='The sum of the first two is taken to be five.',
                                                         refutes='Small.root')})
            self.publish(folder)
        self.scenario('refuted', build)

    def formally_refuted(self):
        def build():
            self.refuted()
            folder = self.candidate(replace={'Small.notRoot': theorem(
                'notRoot', self.NEGATION, proof='intro h\n  exact absurd (h 2) (by decide)')})
            self.publish(folder)
        self.scenario('formally refuted', build)

    def contested(self):
        def build():
            self.formally_refuted()
            self.replace_proof('Small.root', self.root_text(), 'By induction on $n$, comparing consecutive squares.')
        self.scenario('contested', build)
