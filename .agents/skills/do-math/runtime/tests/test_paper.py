"""The paper command, with scripted stand-in sessions and a stand-in TeX command.

No AI session and no TeX is run. The launch is patched as tests/test_pipeline.py patches it: the
command the script starts is tests/paper_cli.py, which then plays the session, and the TeX command
the tests give is the same file. Its head says what a session writes for the `script.json` of a
scenario, when the sessions that `together.json` names wait for each other, and what the TeX command
reports.
"""
import ast
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch

THIS = Path(__file__).resolve()
STAND_IN = THIS.parent / 'paper_cli.py'  # what the tests launch in place of the CLI of a session and of TeX

sys.path[:0] = [str(THIS.parents[1]), str(THIS.parent)]
import command_sessions
import paper
from cli_adapter import Command, provider_for_model
from knowledge import replay, rests_on
from runtime_support import read_json, write_json
from support import (HELD_REASON, InstanceCase, RefutedRootCase, comprehensive, finding, kept_copy, module_text,
                     record_text, theorem)

TEX = [sys.executable, '-B', str(STAND_IN), 'tex']

# ----------------------------------------------------------------------------- the collection of real papers

# Made for the tests, in the order of its manifest, with the field of each paper. The plan chooses six; of the
# others, those in a field of a chosen paper (number theory, combinatorics) come first for the readings beside papers.
FIELDS = [('eta', 'analysis'), ('alpha', 'number theory'), ('theta', 'number theory'), ('beta', 'combinatorics'),
          ('iota', 'algebra'), ('gamma', 'number theory'), ('kappa', 'combinatorics'), ('delta', 'combinatorics'),
          ('lambda', 'geometry'), ('epsilon', 'number theory'), ('mu', 'number theory'), ('zeta', 'combinatorics'),
          ('nu', 'topology'), ('xi', 'combinatorics')]
KEYS = [key for key, _ in FIELDS]
CHOSEN = ['alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta']
FIRST_FOUR = ['theta', 'kappa', 'mu', 'xi']  # the near fields, in the order of the manifest
NEXT_FOUR = ['eta', 'iota', 'lambda', 'nu']  # the rest
# A fetch.py that records each run beside itself and restores what stash/ holds.
FETCH = '\n'.join([
    'import shutil, sys',
    'from pathlib import Path',
    'here = Path(__file__).resolve().parent',
    "with (here / 'runs.txt').open('a', encoding='utf-8') as stream:",
    "    stream.write('run ' + ' '.join(sys.argv[1:]) + chr(10))",
    "for path in sorted((here / 'stash').glob('*.tex')):",
    '    shutil.copyfile(path, here / path.name)',
    "print('stand-in fetch: ' + chr(233))", ''])


def passage(key):
    """A sentence of the paper `key`, as a quotation gives it: on one line."""
    return f'The paper {key} opens with the question it answers and states its main theorem at once.'


def exemplar(key):
    """The paper `key`, with its sentences broken and indented over lines as LaTeX sources are."""
    return ('\\documentclass{amsart}\n\\begin{document}\n\\title{On the paper ' + key + '}\n\\begin{abstract}\n'
            'The paper ' + key + ' opens with the question it answers\n   and states its main theorem at once.\n'
            '\\end{abstract}\n\\maketitle\n\\section{Introduction}\nIn the paper ' + key + ' a lemma is introduced by '
            'a sentence\nthat says what the lemma is for.\n\\end{document}\n')


def make_collection(folder):
    folder.mkdir(parents=True)
    manifest = []
    for key, field in FIELDS:
        (folder / (key + '.tex')).write_text(exemplar(key), encoding='utf-8', newline='\n')
        manifest.append({'key': key, 'arxiv': '1001.0001v1', 'title': f'On the paper {key}',
                         'authors': ['A. Author', 'B. Author'], 'journal': 'Journal of Examples', 'year': 2001,
                         'category': 'math.NT', 'field': field, 'pages': 12, 'licence': 'arXiv non-exclusive',
                         'abstract': f'The paper {key} opens with the question\n it answers.',
                         'sha256': hashlib.sha256(exemplar(key).encode('utf-8')).hexdigest(),
                         'why': f'The introduction of {key} states its theorem at once.'})
    write_json(folder / 'manifest.json', manifest)
    (folder / 'fetch.py').write_text(FETCH, encoding='utf-8')


STUDY = ('# How the chosen papers are written\n\nEach introduction asks its question before it states the theorem:\n\n'
         '> ' + passage('alpha') + '\n')
LIKE ={'likeness': 'The manuscript opens, states and proves as the papers do.', 'departures': []}
ABSTRACT_QUOTE = 'We show that the sum of the first $n$ odd numbers is the square of $n$.'


def departure(difference, keys=('theta', 'kappa'), quote=ABSTRACT_QUOTE):
    return {'where': 'the abstract', 'quote': quote, 'evidence': [{'exemplar': k, 'quote': passage(k)} for k in keys],
            'difference': difference}


def departed(difference):
    return {**LIKE, 'departures': [departure(difference)]}

# ----------------------------------------------------------------------------- the settled research

STEP = module_text('''
/-- Adding the next odd number. -/
theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by
  rfl

/-- The sums increase strictly. -/
theorem oddSum_mono (n : Nat) : oddSum n < oddSum (n + 1) := by
  have step := oddSum_succ n
  omega

/-- The sums do not decrease. -/
theorem oddSum_mono_weak (n : Nat) : oddSum n ≤ oddSum (n + 1) := by
  exact Nat.le_of_lt (oddSum_mono n)
''')
SQUARE = module_text('''
/-- The square of a sum of two terms. -/
theorem expand (a b : Nat) : (a + b) * (a + b) = a * a + 2 * a * b + b * b := by
  ring

/-- Adding 2k + 1 to a square gives the next square. -/
theorem sq_step (k : Nat) : k * k + (2 * k + 1) = (k + 1) * (k + 1) := by
  have h := expand k 1
  omega
''')
ALT = module_text('''
/-- A product written as a sum. -/
theorem alt_helper (k : Nat) : (k + 1) * (k + 1) = k * (k + 1) + (k + 1) := by
  rfl

/-- Adding 2k + 1 to a square gives the next square, by another route. -/
theorem sq_step_alt (k : Nat) : k * k + (2 * k + 1) = (k + 1) * (k + 1) := by
  have h := alt_helper k
  omega
''')
EXTRA = module_text('''
/-- A bound the proof of the root does not use. -/
theorem unused (n : Nat) : oddSum n ≤ oddSum n + 1 := by
  omega
''')
ROOT_PROOF = '''/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  induction n with
  | zero => rfl
  | succ k ih =>
    have grows := oddSum_mono_weak k
    rw [oddSum_succ, ih]
    exact {square} k'''
RECORDS = {
    'Small/oddSum_succ.md': record_text('Passing from n to n + 1 adds the odd number 2n + 1.', short='next odd number',
                                        statement='For every natural number $n$, $S_{n+1} = S_n + (2n + 1)$.'),
    'Small/oddSum_mono.md': record_text('The sums increase strictly.', weight='unit', short='the sums increase',
                                        statement='For every natural number $n$, $S_n < S_{n+1}$.',
                                        proof='The sum grows by $2n + 1 > 0$, by `Small.oddSum_succ`.'),
    'Small/oddSum_mono_weak.md': record_text('The sums do not decrease.', weight='unit',
                                             statement='For every natural number $n$, $S_n \\le S_{n+1}$.',
                                             proof='Immediate from `Small.oddSum_mono`.'),
    'Small/expand.md': record_text('The square of a sum.', source='euclid',
                                   statement='For natural numbers $a$ and $b$, $(a+b)^2 = a^2 + 2ab + b^2$.')
    + '## Literature\n\nEuclid, Elements, Book II, Proposition 4. The statement was read; the proof was not.\n',
    'Small/sq_step.md': record_text('Adding 2k + 1 to a square gives the next square.', weight='unit',
                                    short='completing the square',
                                    statement='For every natural number $k$, $k^2 + (2k + 1) = (k + 1)^2$.',
                                    proof='Expand $(k + 1)^2$ by `Small.expand`.'),
    'Small/alt_helper.md': record_text('A product written as a sum.'),
    'Small/sq_step_alt.md': record_text('The next square, by another route.', proves='Small.sq_step',
                                        proof='Write $(k + 1)^2$ as $k(k + 1) + (k + 1)$.'),
    'Small/unused.md': record_text('A bound the proof of the root does not use.', weight='unit',
                                   statement='For every natural number $n$, $S_n \\le S_n + 1$.'),
    'Small/root.md': record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                                 short='sum of odd numbers',
                                 statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.',
                                 proof='By induction on $n$; the step is `Small.sq_step`.'),
}
BIBLIOGRAPHY = '@book{euclid,\n  author = {Euclid},\n  title = {Elements},\n  note = {Book II}\n}\n'
UNDERSTANDING = 'Each step adds one odd number and completes a square; `Small.root` states the result.\n'

# ----------------------------------------------------------------------------- what the scripted sessions write

PLAN = {
    'exemplars': CHOSEN,
    'title': 'The sum of the first odd numbers',
    'outline': 'Induction on the number of terms; the step is the identity that completes a square.',
    'sections': [{'id': 'intro', 'title': 'Introduction', 'content': 'The problem, the main theorem, an outline.',
                  'exemplars': ['alpha', 'beta']},
                 {'id': 'tools', 'title': 'Preliminaries', 'content': 'The two lemmas the induction uses.',
                  'exemplars': ['gamma', 'delta']},
                 {'id': 'proof', 'title': 'Proof of the main theorem', 'content': 'The induction.',
                  'exemplars': ['epsilon', 'zeta']}],
    'statements': [
        {'element': 'Small.root', 'kind': 'theorem', 'label': 'thm:main', 'section': 'intro', 'proof': 'proof'},
        {'element': 'Small.oddSum_mono', 'kind': 'lemma', 'label': 'lem:increasing', 'section': 'tools'},
        {'element': 'Small.sq_step', 'kind': 'lemma', 'label': 'lem:square', 'section': 'tools'}],
    'others': [
        {'element': 'Small.oddSum', 'treatment': 'absorbed', 'into': ['intro'],
         'reason': 'The object of the problem, defined where the problem is stated.'},
        {'element': 'Small.oddSum_succ', 'treatment': 'absorbed', 'into': ['Small.root', 'Small.oddSum_mono']},
        {'element': 'Small.oddSum_mono_weak', 'treatment': 'not_stated', 'by': 'Small.oddSum_mono',
         'reason': 'The consequence left by a superseded statement; the proof calls the strict form.'},
        {'element': 'Small.expand', 'treatment': 'cited', 'section': 'tools'}],
    'notation': [{'symbol': '$S_n$', 'meaning': 'the sum of the first $n$ odd numbers', 'elements': ['Small.oddSum']}]}
ABSTRACT = 'We show that the sum of the first $n$ odd numbers is the square of $n$.\n'
INTRO = r'''For a natural number $n$ let $S_n$ denote the sum of the first $n$ odd numbers. Which number is $S_n$?

\begin{theorem}\label{thm:main}
For every natural number $n$, we have $S_n = n^2$.
\end{theorem}

The proof, in Section~\ref{sec:proof}, is an induction whose step is Lemma~\ref{lem:square}.
'''
TOOLS = r'''\begin{lemma}\label{lem:increasing}
For every natural number $n$, we have $S_n < S_{n+1}$.
\end{lemma}
\begin{proof}
The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.
\end{proof}

The next lemma is the expansion of a square \cite[Book II, Proposition 4]{euclid} for the pair $k$ and $1$.

\begin{lemma}\label{lem:square}
For every natural number $k$, we have $k^2 + (2k + 1) = (k + 1)^2$.
\end{lemma}
\begin{proof}
Expand the right-hand side.
\end{proof}
'''
PROOF = r'''\begin{proof}[Proof of Theorem~\ref{thm:main}]
By induction on $n$. The sums increase by Lemma~\ref{lem:increasing}, and the step is Lemma~\ref{lem:square}.
\end{proof}
'''
PARTS = {'abstract': ABSTRACT, 'intro': INTRO, 'tools': TOOLS, 'proof': PROOF}
CLEAN = {'understanding': {'main_result': 'The sum of the first n odd numbers is n squared.', 'proof': 'Induction.'},
         'findings': []}
FOUND = {**CLEAN, 'findings': [{'where': 'Lemma 2.2', 'quote': 'Expand the right-hand side.',
                                'problem': 'The expansion is not carried out.'}]}
LABELS = ('thm:main', 'lem:increasing', 'lem:square')
SAME = [{'label': label, 'verdict': 'same', 'difference': ''} for label in LABELS]
# The sessions of one comparison, in the order of the sections; the section `proof` states nothing.
COMPARED = [('compare', 'intro'), ('compare', 'tools')]
# The sessions of one comparison of the running text with the elements, in the order of the sections; the section
# `proof` consists of one proof, so it has no running text and no session.
COVERED = [('cover', 'intro'), ('cover', 'tools')]
# The session that looks for the elements without a number in the manuscript. A run launches it at its end
# when a repair has changed a part since the sections were written, and a pass that changed a part does too.
PLACED = [('place', None)]
# The files of the records that a session finds in its folder besides those of its own task.
RECORD_FILES = ['root.md', 'elements.md', 'references.bib'] + [
    f'elements/Small.{name}.md' for name in ('expand', 'oddSum', 'oddSum_mono', 'oddSum_mono_weak', 'oddSum_succ',
                                             'root', 'sq_step')]


def found_at(*places):
    """What the session that looks for the elements without a number writes when it finds each of them: for every
    (name after `Small.`, place), in the order of the plan's `others`, the element as found at that place."""
    return [{'output/placement.json': json.dumps([{'element': 'Small.' + name, 'found': True, 'where': where, 'note': ''}
                                                  for name, where in places])}]


def good():
    """A scenario in which every session does its work at the first attempt."""
    return {'plan': [{'output/plan.json': json.dumps(PLAN), 'output/study.md': STUDY}],
            'write:intro': [{'output/intro.tex': INTRO, 'output/abstract.tex': ABSTRACT}],
            'write:tools': [{'output/tools.tex': TOOLS}], 'write:proof': [{'output/proof.tex': PROOF}],
            'read': [{'output/reading.json': json.dumps(CLEAN)}],
            'likeness': [{'output/likeness.json': json.dumps(LIKE)}],
            # The statements are compared section by section; the section `proof` states none.
            'compare:intro': [{'output/comparison.json': json.dumps(SAME[:1])}],
            'compare:tools': [{'output/comparison.json': json.dumps(SAME[1:])}],
            # No sentence of the running text asserts more than an element states.
            'cover': [{'output/coverage.json': '[]'}],
            # Where a repair has changed a part, every element without a number is found where the plan put it.
            'place': found_at(('oddSum', 'sec:intro'), ('oddSum_succ', 'thm:main'), ('expand', 'sec:tools'))}


def answered(note, action='revised'):
    """The answer of a repair session to its one finding: what it did, 'revised' unless given, with its note."""
    return json.dumps([{'finding': 1, 'action': action, 'note': note}])


def answers(*actions):
    """The answers of a repair session to its findings, in their order: 'revised' or 'kept', with a note that says which."""
    return json.dumps([{'finding': number, 'action': action, 'note': f'{action} {number}'}
                       for number, action in enumerate(actions, 1)])


def keeps(count):
    """What the session that resolves the open findings of the readings writes when it keeps the text at each of
    `count` findings: its answers, with the reasons `kept 1`, `kept 2` and so on, and no part and no plan."""
    return [{'output/response.json': answers(*['kept'] * count)}]


def kept_by_resolve(check, *findings):
    """The list `kept` at the end of a run whose resolving session kept the text at these findings of one check."""
    return [{'check': check, 'finding': finding, 'reason': f'kept {number}'} for number, finding in enumerate(findings, 1)]


def verdicts(changes, findings):
    """What the session that reads the changed passages writes: for each change (sound, the findings it was made for,
    reason), in the order of the manuscript, and for each finding (number, answered, reason)."""
    return json.dumps({'changes': [{'change': number, 'sound': sound, 'findings': made_for, 'reason': reason}
                                   for number, (sound, made_for, reason) in enumerate(changes, 1)],
                       'findings': [{'finding': number, 'answered': fine, 'reason': reason}
                                    for number, fine, reason in findings]})


# Two findings of a reader in the section `tools`, at passages that an empty line separates: in the proof of the
# second lemma and in the proof of the first. In the manuscript the passage of the second finding comes first.
EXPANSION = {'where': 'Lemma 2.2', 'section': 'sec:tools', 'quote': 'Expand the right-hand side.',
             'problem': 'The expansion is not carried out.'}
GAIN = {'where': 'Lemma 2.1', 'section': 'sec:tools', 'quote': 'exceeds', 'problem': 'By how much is not derived.'}
BASE = {'where': 'the proof', 'section': 'sec:proof', 'quote': 'By induction on $n$.', 'problem': 'The base case is not named.'}
EXPANDED = 'We have $(k + 1)^2 = k^2 + 2k + 1$.'
GAINED = 'The sum $S_{n+1}$ is $S_n + (2n + 1)$, which exceeds $S_n$.'
TOOLS_GAINED = TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', GAINED)
TOOLS_BOTH = TOOLS_GAINED.replace('Expand the right-hand side.', EXPANDED)
PROOF_BASED = PROOF.replace('By induction on $n$.', 'By induction on $n$, from $n = 0$.')


_SETTLED = None
_RUNS = {}  # for each run of the command that several tests start from, the folders that it left
_FOUND = None  # the materials of the instance as it was published, kept for the tests that read them and change no instance


class PaperCase(InstanceCase):
    """An instance whose root is proved in Lean, made once through the real publication path."""

    needs_collection = True

    def starting_instance(self):
        """The published instance once the first test has made it; before that, the one `init` created."""
        return _SETTLED or super().starting_instance()

    @property
    def read_from(self):
        """The instance for a call that reads an instance and writes nothing into it, as the paper command does.

        It is the test's own copy once the test has one, and until then the instance the test starts from, of
        which no copy is then made. A test that changes the instance does so through `instance`."""
        return self.instance if 'instance' in vars(self) else self.starts_from

    def setUp(self):
        global _SETTLED
        super().setUp()
        if _SETTLED is None:
            folder = self.candidate(
                modules={'Small/Step.lean': STEP, 'Small/Square.lean': SQUARE, 'Small/Alt.lean': ALT,
                         'Small/Extra.lean': EXTRA},
                replace={'Small.root': ROOT_PROOF.replace('{square}', 'sq_step')},
                imports={'Small.root': ['Small.Step', 'Small.Square']},
                records=RECORDS, prepare=False)
            (folder / 'bibliography.bib').write_text(BIBLIOGRAPHY, encoding='utf-8')
            self.prepare(folder)
            _, engine = self.publish(folder)
            # The account of the problem as a whole is the organizer's: the check of a peer's change refuses it.
            self.organize(batch=[], account=UNDERSTANDING, engine=engine)
            _SETTLED = kept_copy(self.instance, 'do-math-paper-')
        self.out = self.root / 'paper'
        self.scenario = self.root / 'scenario'
        self.scenario.mkdir()
        self.servers, self.options = [], []
        # A collection made for the test stands in for the skill's own.
        self.exemplars = self.root / 'exemplars'
        if self.needs_collection:
            make_collection(self.exemplars)
        collection = patch('paper.EXEMPLARS', self.exemplars)
        collection.start()
        self.addCleanup(collection.stop)

    def command(self, cli, model, effort, cwd, servers=None, **options):
        recorded = read_json(Path(cwd) / 'session.json')
        self.assertEqual((model, effort), (recorded['model'], recorded['effort']))
        self.servers.append(servers)
        self.options.append(options)
        return Command(provider_for_model(model), [sys.executable, '-B', str(STAND_IN), 'session', str(self.scenario)], Path(cwd))

    def run_paper(self, script, tex=TEX, only=False, parallel=1, resume=False, open_findings=None, **options):
        """One run of the command. Sessions run one at a time unless `parallel` says otherwise, so that the
        order of the calls is the order of the work. `open_findings` is what --open-findings is given, and
        `options` are further arguments of `produce`, or with `only` of `typeset_only`, given by name; a pass over
        open findings takes none of them."""
        write_json(self.scenario / 'script.json', script)
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command), patch('builtins.print'):
            if only:
                return paper.typeset_only(self.read_from, self.out, tex, **options)
            if open_findings is not None:
                return paper.act_on_open(self.read_from, self.out, tex, parallel=parallel, numbers=open_findings)
            return paper.produce(self.read_from, self.out, tex, parallel=parallel, resume=resume, **options)

    def close(self, script):
        """The pass that closes what a finished run left open, as a caller with nobody to ask makes it."""
        write_json(self.scenario / 'script.json', script)
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command), patch('builtins.print'):
            return paper.close_open(self.read_from, self.out, TEX, parallel=1)

    def taken_up(self, name, run):
        """Start the test from a run of the command that several tests take up, under the name `name`.

        `run` makes that run. The first test that asks calls it, and the folder of the paper and the record of the
        sessions are then kept for the test process. Every later test receives a copy of both, so that no test
        sees what another did to the run."""
        if name not in _RUNS:
            run()
            kept = Path(tempfile.mkdtemp(dir=_SETTLED.parent))  # beside the kept instance, and removed with it
            shutil.copytree(self.out, kept / 'paper')
            shutil.copytree(self.scenario, kept / 'scenario')
            _RUNS[name] = kept
        else:
            shutil.copytree(_RUNS[name] / 'paper', self.out)
            shutil.copytree(_RUNS[name] / 'scenario', self.scenario, dirs_exist_ok=True)

    def changed_while_typesetting_later(self):
        """Start the test from a run that was made without TeX and typeset later, where the repair of the LaTeX
        changed a lemma: the run leaves open that the present text of that lemma was not compared.

        The run is made once for the tests that start from it (taken_up). Returns the script of its sessions."""
        script = good()
        broken = TOOLS.replace('For every natural number $k$, we have', 'For every natural number $k$, \\undefinedmacro we have')
        self.assertNotEqual(broken, TOOLS)
        script['write:tools'] = [{'output/tools.tex': broken}]
        script['repair:typeset'] = [{'output/tools.tex': TOOLS}]

        def run():
            # Without TeX the macro goes unnoticed: the manuscript is read and compared, and the lemma is judged as written.
            with patch('paper.shutil.which', return_value=None):
                self.assertEqual(self.run_paper(script, tex=None), 3)
            self.assert_standard_comparisons()
            compared = len(self.calls('compare'))
            # Typesetting later repairs the lemma and does not compare again, so its present text has no verdict.
            self.assertEqual(self.run_paper(script, only=True), 2)
            self.assertEqual(len(self.calls('compare')), compared)

        self.taken_up('a lemma changed while typesetting later', run)
        return script

    def left_uncovered(self):
        """Start the test from a run that ends with one finding open: the sentence of `asserting`, which no element
        covers and which the repair kept.

        The run is made once for the tests that start from it (taken_up). Returns the reason that the repair gave."""
        reason = 'The bound is the content of Lemma 2.1.'
        self.taken_up('a sentence that no element covers',
                      lambda: self.assertEqual(self.run_paper(asserting(kept=reason)), 2))
        return reason

    def said(self, arguments):
        """What the command prints last when it is run with these arguments after the instance, and its exit code."""
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command), patch('builtins.print') as shown:
            code = paper.main([str(self.read_from), '--out', str(self.out), *arguments])
        return code, shown.call_args.args[0]

    def part(self, name):
        return (self.out / 'parts' / (name + '.tex')).read_text(encoding='utf-8')

    def folder(self, call):
        return self.out / 'sessions' / call['folder']

    def calls(self, kind=None):
        calls = read_json(self.scenario / 'calls.json')
        return [c for c in calls if kind in (None, c['kind'])]

    def kinds(self, since=0):
        """The kind and the section of each session that was launched, from the session at position `since` on."""
        return [(c['kind'], c['section']) for c in self.calls()][since:]

    def events(self, kind):
        return [e for e in read_json(self.out / 'log.json') if e['event'] == kind]

    def assert_event_fields(self, kind, index, **expected):
        event = self.events(kind)[index]
        self.assertEqual({key: event[key] for key in expected if key in event}, expected, (kind, index))

    def assert_independent_retry(self, call, problem, *others):
        self.assertFalse(any(name.startswith('previous-output/') for name in call['given']))
        attempts = [c for c in self.calls(call['kind']) if c['section'] == call['section']]
        index = attempts.index(call)
        self.assertGreater(index, 0)
        previous = attempts[index - 1]
        self.assertEqual(call['prompt'], previous['prompt'] + command_sessions.READ_AGAIN)
        self.assertEqual(call['given'], previous['given'])
        folder = 'sessions/' + previous['folder']
        checks = [event for event in self.events('check') if event.get('folder') == folder
                  and event['check'] == 'output of the ' + call['kind'] + ' session']
        self.assertEqual(len(checks), 1, folder)
        reported = '\n'.join(checks[0]['problems'])
        for expected in (problem, *others):
            self.assertIn(expected, reported)

    def assert_standard_comparisons(self):
        """Check that the three statements of PLAN each match their element, in manuscript order."""
        correspondence = read_json(self.out / 'correspondence.json')
        self.assertEqual([(row['label'], row['comparison']['verdict']) for row in correspondence['statements']],
                         [(label, 'same') for label in LABELS])
        return correspondence

    def assert_placements_from_good(self):
        reported = json.loads(good()['place'][0]['output/placement.json'])
        places = {row['element']: {key: row[key] for key in ('found', 'where', 'note')} for row in reported}
        expected = [item if item['treatment'] == 'not_stated' else {**item, 'in_text': places[item['element']]}
                    for item in PLAN['others']]
        self.assertEqual(read_json(self.out / 'correspondence.json')['others'], expected)

    def materials(self):
        return paper.extract(self.read_from, replay(self.read_from))

    def settled_materials(self):
        """The materials of the instance as it was published, for a test that reads them and changes no instance.

        The first test that asks makes them from the instance it reads (read_from), before it changes anything in
        an instance of its own, and they are kept for the test process. Each test receives a copy of them, so that
        no test sees what another did to them, and a test that uses nothing else of the instance is given no copy
        of it."""
        global _FOUND
        if _FOUND is None:
            _FOUND = self.materials()
        return copy.deepcopy(_FOUND)

    def given(self, call):
        """The papers of the collection a session was given, by key."""
        return [name[len('exemplars/'):-len('.tex')] for name in call['given'] if name.startswith('exemplars/')]


class RefusalTests(InstanceCase):
    def test_a_root_without_a_formal_proof_is_refused_before_anything_is_written(self):
        out = self.root / 'paper'
        self.assertEqual(replay(self.instance)['root_state'], 'unresolved')
        with patch('command_sessions.worker_command') as launch, patch('builtins.print') as shown:
            self.assertEqual(paper.main([str(self.instance), '--out', str(out), '--tex', *TEX]), 1)
        self.assertIn('the root is unresolved. A paper requires a formal proof of the root or its negation',
                      shown.call_args.args[0])
        launch.assert_not_called()
        self.assertFalse(out.exists())
        # Called as another command calls it, the function refuses for the same reason and launches nothing.
        with patch('command_sessions.worker_command') as launch, self.assertRaisesRegex(paper.Stop, 'the root is unresolved'):
            paper.produce(self.instance, out)
        launch.assert_not_called()
        self.assertFalse(out.exists())


    def test_the_script_refuses_a_command_line_it_cannot_read_and_writes_nothing(self):
        # Run as the file the operator runs, so that what the script does before it reads its arguments runs too.
        out = self.root / 'paper'
        result = subprocess.run([sys.executable, '-B', str(THIS.parents[1] / 'paper.py'), str(self.instance),
                                 '--out', str(out), '--no-such-option'], capture_output=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertTrue(result.stderr.startswith(b'usage:'), result.stderr)
        self.assertFalse(out.exists())

class RefutedMaterialsTests(RefutedRootCase):
    def assert_refutation_materials(self, proof):
        materials = paper.extract(self.instance, replay(self.instance))
        self.assertEqual(materials['root']['state'], 'formal_refuted')
        self.assertEqual(materials['main'], proof)
        self.assertEqual(materials['elements'][-1]['name'], proof)
        self.assertIn(f'The declaration whose formal proof settles it is `{proof}`. '
                      'It states the negation of the root.', paper.render_materials(materials))

    def test_direct_formal_refutation_is_the_main_result(self):
        self.formally_refuted()
        self.assert_refutation_materials('Small.notRoot')
        # The root is no element of these materials. What its record says of the literature of the problem reaches
        # the sessions in the head of the materials, with the statement and the explanation of that record.
        record = self.instance / 'canon/records/Small/root.md'
        posed = 'Posed in [euler, Problem 3]; the statement of the problem was read.'
        record.write_text(record.read_text(encoding='utf-8') + '\n## Literature\n\n' + posed + '\n', encoding='utf-8',
                          newline='\n')
        materials = paper.extract(self.instance, replay(self.instance))
        self.assertNotIn('Small.root', [element['name'] for element in materials['elements']])
        self.assertIn("**The literature part of the root's record.**\n\n" + posed, paper.record_files(materials)['root.md'])

    def test_formal_alternative_to_an_informal_refutation_is_the_main_result(self):
        self.refuted()
        with self.assertRaisesRegex(paper.Stop, 'informal_refuted'):
            paper.extract(self.instance, replay(self.instance))
        self.publish(self.candidate(
            modules={'Small/AgainstAlt.lean': module_text(theorem(
                'notRootAlt', self.NEGATION, proof='intro h\n  exact absurd (h 2) (by decide)'),
                imports=('Small.Against',))},
            records={'Small/notRootAlt.md': record_text('Another proof of the negation.', proves='Small.notRoot')}))
        self.assert_refutation_materials('Small.notRootAlt')


class MaterialsTests(PaperCase):
    needs_collection = False

    def test_the_materials_are_what_the_formal_proof_rests_on_in_dependence_order(self):
        model = replay(self.read_from)
        self.assertEqual(model['root_state'], 'formal_proved')
        materials = paper.extract(self.read_from, model)
        names = [e['name'] for e in materials['elements']]
        self.assertEqual(sorted(names), ['Small.expand', 'Small.oddSum', 'Small.oddSum_mono', 'Small.oddSum_mono_weak',
                                         'Small.oddSum_succ', 'Small.root', 'Small.sq_step'])
        # Every element comes after what its proof names and its statement mentions; the main result is last.
        for position, element in enumerate(materials['elements']):
            for used in element['uses'] + element['mentions']:
                self.assertLess(names.index(used), position, (element['name'], used))
        self.assertEqual((names[-1], materials['main']), ('Small.root', 'Small.root'))
        # The other proof of the lemma, what only it rests on, and a result the root does not use stay out,
        # although the model counts the other proof among what the root's statement rests on.
        self.assertIn('Small.alt_helper', rests_on(model, 'Small.root'))
        self.assertFalse({'Small.sq_step_alt', 'Small.alt_helper', 'Small.unused'} & set(names))
        by_name = {e['name']: e for e in materials['elements']}
        # A superseded statement arrives with the statement its one-line proof names, for the plan to leave it out.
        self.assertEqual(by_name['Small.oddSum_mono_weak']['uses'], ['Small.oddSum_mono'])
        lemma = by_name['Small.sq_step']
        self.assertEqual((lemma['kind'], lemma['weight'], lemma['short'], lemma['states']),
                         ('statement', 'unit', 'completing the square', None))
        self.assertIn('(k + 1)^2', lemma['statement'])
        self.assertIn('Small.expand', lemma['proof'])
        self.assertEqual(lemma['lean'], 'Small.sq_step (k : Nat) : k * k + (2 * k + 1) = (k + 1) * (k + 1)')
        self.assertEqual(lemma['used_by'], ['Small.root'])
        self.assertEqual((by_name['Small.expand']['source'], by_name['Small.expand']['weight']), ('euclid', 'step'))
        self.assertIn('Proposition 4', by_name['Small.expand']['literature'])
        self.assertEqual(by_name['Small.oddSum']['kind'], 'definition')
        self.assertIn('oddSum n + (2 * n + 1)', by_name['Small.oddSum']['definition_text'])
        root = materials['root']
        self.assertEqual((root['name'], root['state']), ('Small.root', 'formal_proved'))
        self.assertEqual(root['words'], 'For every natural number n, the sum of the first n odd numbers is n * n.')
        self.assertEqual(materials['understanding'], UNDERSTANDING.strip())
        self.assertEqual(materials['bibliography_keys'], ['euclid'])
        self.assertTrue({'Small.unused', 'Small.Alt'} <= set(materials['identifiers']))
        text = paper.render_materials(materials)
        self.assertIn('Proof status at this revision: accepted · settled · formal', text)
        self.assertLess(text.index('`Small.sq_step`'), text.index('### 7. `Small.root`'))
        self.assertIn('@book{euclid', text)
        self.assertNotIn('Small.unused', text)

    def test_another_proof_is_the_one_given_when_the_proof_of_the_root_names_it(self):
        folder = self.candidate(replace={'Small.root': ROOT_PROOF.replace('{square}', 'sq_step_alt')},
                                imports={'Small.root': ['Small.Alt']})
        # The publication lands between reading the verdicts and collecting the records.
        model, stamp = paper.paper_model(self.instance)
        self.publish(folder)
        with self.assertRaisesRegex(paper.Stop, 'research changed while the command was reading the paper materials'):
            paper.paper_materials(self.instance, model, stamp, (), None)
        model, stamp = paper.paper_model(self.instance)
        materials = paper.paper_materials(self.instance, model, stamp, (), None)
        by_name = {e['name']: e for e in materials['elements']}
        self.assertFalse({'Small.sq_step', 'Small.expand'} & set(by_name))
        other = by_name['Small.sq_step_alt']
        self.assertEqual((other['states'], other['statement_from']), ('Small.sq_step', 'Small.sq_step'))
        self.assertIn('(k + 1)^2', other['statement'])
        self.assertIn('k(k + 1)', other['proof'])
        self.assertIn('Small.alt_helper', by_name)
        self.assertIn('another proof of the statement `Small.sq_step`', paper.render_materials(materials))

    def test_the_file_of_a_declaration_whose_own_proof_review_holds_back_gives_the_reason_and_the_other_proof(self):
        # The proof of the root names `Small.sq_step`, and `Small.sq_step_alt` is another proof of that statement. A
        # review holds the first proof back. The statement stays settled through the second, so the root is still
        # settled by a formal proof, and the materials still have the declaration that the proof of the root names,
        # whose record holds the proof that review did not accept.
        same = 'Each theorem here has its own proof marked both settled and formal.'
        self.assertIn(same, paper.render_digest(self.settled_materials()))
        self.event('vheld', 'review', comprehensive([finding(HELD_REASON,
                                                             version=1, validates=['Small.sq_step'], accepted=False)]))
        model = replay(self.instance)
        self.assertEqual(model['root_state'], 'formal_proved')
        materials = paper.extract(self.instance, model)
        by_name = {element['name']: element for element in materials['elements']}
        lemma = by_name['Small.sq_step']
        self.assertEqual((lemma['standing'], lemma['settled'], lemma['review_reason'], lemma['settled_through']),
                         ('held', False, HELD_REASON, ['Small.sq_step_alt']))
        # The other proof is no element, and an element whose own proof is settled carries neither key.
        self.assertNotIn('Small.sq_step_alt', by_name)
        self.assertFalse({'review_reason', 'settled_through'} & set(by_name['Small.root']))
        # The digest leaves the standing out where it is the same for all, and names the element where it is not.
        digest = paper.render_digest(materials)
        self.assertNotIn(same, digest)
        self.assertIn('For the following declarations, the proof lacks one or both of the labels “settled” and “formal”: '
                      '`Small.sq_step`.', digest)
        # The file says how the proof stands, and then gives review's reason and the proof that settles the statement.
        self.assertIn('Proof status at this revision: correct, held back · unsettled · formal\n'
                      'The reviewer’s reason for withholding acceptance: ' + HELD_REASON + '\n'
                      'Another proof of this statement is marked settled (`Small.sq_step_alt`). '
                      'Check the list of elements to see which records are available here.\n'
                      'The statement uses no other element. The proof uses `Small.expand`.',
                      paper.record_files(materials)['elements/Small.sq_step.md'])

    def test_what_only_the_proof_of_a_result_from_the_literature_names_stays_out(self):
        # A result whose record names its source is cited, and the paper does not give its proof (method, section
        # "Results from the literature"), so the materials do not follow that proof. The library proves the step from
        # the expansion of a square, and nothing else names the expansion.
        model = replay(self.read_from)
        cited = copy.deepcopy(model)
        cited['elements']['Small.sq_step']['source'] = 'euclid'
        materials = paper.extract(self.read_from, cited)
        by_name = {e['name']: e for e in materials['elements']}
        self.assertNotIn('Small.expand', by_name)
        self.assertEqual(by_name['Small.sq_step']['uses'], [])
        text = paper.record_files(materials)['elements/Small.sq_step.md']
        self.assertIn('The statement uses no other element.\n', text)
        self.assertNotIn('The proof uses', text)
        # The Lean proof still uses expand. The paper reaches it only through a draft request,
        # including when the main theorem differs from the result that settles the root.
        self.assertIn('Small.sq_step', cited['elements']['Small.root']['uses'])
        self.assertIn('Small.expand', cited['elements']['Small.sq_step']['uses'])
        path = 'elements/Small.expand.md'
        for main in (None, 'Small.oddSum_mono'):
            with self.subTest(main=main):
                plain = paper.extract(self.read_from, cited, main=main)
                self.assertNotIn(path, paper.record_files(plain))
                self.assertNotIn(path, paper.render_digest(plain))
                requested = paper.extract(self.read_from, cited, ['Small.expand'], main=main)
                self.assertEqual(requested['main'], main or 'Small.root')
                self.assertEqual([e['name'] for e in requested['elements']],
                                 ['Small.expand'] + [e['name'] for e in plain['elements']])
                self.assertEqual([e['name'] for e in requested['elements'] if e.get('outside')], ['Small.expand'])
                self.assertEqual(requested['elements'][0]['used_by'], [])
                files = paper.record_files(requested)
                named = {e['name']: e for e in requested['elements']}
                self.assertIn('`Small.expand`', named['Small.sq_step']['proof'])
                self.assertEqual(paper.replacement_note(named['Small.sq_step'], named['Small.expand'], named),
                                 ' The direct proof dependencies listed for this element do not include `Small.expand`. '
                                 'The materials do not link the two as proofs of one statement.')
                self.assertEqual(files['elements/Small.sq_step.md'], paper.record_files(plain)['elements/Small.sq_step.md'])
                self.assertIn(paper.OUTSIDE, files[path])
                self.assertIn('A draft request brought this element', files[path])
                for listing in (files['elements.md'], paper.render_digest(requested)):
                    self.assertIn(path, listing)
                    self.assertEqual(listing.count(paper.OUTSIDE), 1)
                    self.assertIn('only through draft requests', listing)
                    self.assertIn('Lean proof of a cited theorem', listing)
        # What such a proof names stays where a proof that the paper gives names it as well. The step of the sums is
        # named by the proof of the root and by that of the strict increase, which is cited now.
        cited = copy.deepcopy(model)
        cited['elements']['Small.oddSum_mono']['source'] = 'euclid'
        materials = paper.extract(self.read_from, cited)
        by_name = {e['name']: e for e in materials['elements']}
        self.assertEqual(by_name['Small.oddSum_succ']['used_by'], ['Small.root'])
        # A plan can still write the step into the cited result, which has no proof in the paper: the plan is
        # accepted, and the brief of the section that states the result says that the materials trace no dependency
        # of that result on the step. Of the root, whose proof the materials follow, it says no such thing.
        plan = copy.deepcopy(PLAN)
        plan['statements'][1]['proof'] = 'cited'
        self.assertEqual(paper.check_plan(materials, plan, KEYS), [])
        layout = paper.Layout(materials, plan)
        apart = 'The dependencies traced for the paper do not connect lemma `lem:increasing` to this element.'
        self.assertIn(apart, layout.role('Small.oddSum_succ', 'tools'))
        self.assertNotIn('do not connect', layout.role('Small.oddSum_succ', 'proof'))
        plan['others'][1]['into'] = ['Small.root']
        self.assertEqual(paper.check_plan(materials, plan, KEYS), [])
        self.assertNotIn('do not connect', paper.Layout(materials, plan).role('Small.oddSum_succ', 'proof'))

    def test_a_definition_is_not_cut_from_a_file_that_is_ahead_of_the_index(self):
        # A run of the command can begin while a runner still publishes, and the runner puts the modules of a
        # publication into the canon before its index (Runner.install_canon). Here the file of the one
        # definition among the materials has gained a line that the index was not taken from, as the file of a
        # module does when a publication adds an import to it.
        source = self.instance / 'canon/lean/Small/Defs.lean'
        source.write_bytes(b'-- A line that the index was not taken from.\n' + source.read_bytes())
        with self.assertRaisesRegex(ValueError, 'Small.oddSum.*run the command again'):
            self.materials()


class PlanTests(PaperCase):
    needs_collection = False

    def setUp(self):
        super().setUp()
        self.found = self.settled_materials()  # no test of this class changes the instance

    def problems(self, change):
        plan = copy.deepcopy(PLAN)
        change(plan)
        return ' | '.join(paper.check_plan(self.found, plan, KEYS))

    def other(self, plan, name):
        return next(item for item in plan['others'] if item['element'] == name)

    def test_the_plan_checks(self):
        self.assertEqual(self.problems(lambda plan: None), '')
        # Every element of the materials is in the plan once, and nothing else is.
        self.assertIn('the plan omits these elements: Small.expand',
                      self.problems(lambda plan: plan['others'].pop()))
        self.assertIn("'Small.unused' is not in the supplied materials",
                      self.problems(lambda plan: plan['statements'].append(
                          {'element': 'Small.unused', 'kind': 'lemma', 'label': 'lem:extra', 'section': 'tools'})))
        self.assertIn('Small.expand appears twice', self.problems(lambda plan: plan['others'].append(plan['others'][-1])))
        # A departure from the weight carries its reason.
        self.assertIn('a unit that is not numbered', self.problems(lambda plan: self.other(plan, 'Small.oddSum').pop('reason')))

        def number_the_step(plan):
            plan['others'] = [item for item in plan['others'] if item['element'] != 'Small.oddSum_succ']
            plan['statements'].insert(1, {'element': 'Small.oddSum_succ', 'kind': 'lemma', 'label': 'lem:next', 'section': 'tools'})
        self.assertIn('Small.oddSum_succ has the weight step and is numbered', self.problems(number_the_step))
        # What is not stated has another element of the paper in its place, with the reason. Whether that element
        # gives what the omitted one says is the planner's to judge, so a replacement that the proof of the omitted
        # element does not name is accepted, and so is an absorption into a statement that does not rest on the
        # element (test_a_replacement_or_an_absorption_that_the_materials_do_not_show_is_accepted_and_the_brief_says_so).
        self.assertEqual(self.problems(lambda plan: self.other(plan, 'Small.oddSum_mono_weak').update(by='Small.sq_step')), '')
        self.assertIn('an element that is not stated need a "reason"',
                      self.problems(lambda plan: self.other(plan, 'Small.oddSum_mono_weak').pop('reason')))
        self.assertEqual(self.problems(lambda plan: self.other(plan, 'Small.oddSum_succ').update(into=['Small.sq_step'])), '')
        # Only a result with a source is cited, and a result with a source is not proved again.
        self.assertIn('Small.oddSum_succ has no source designated in its record', self.problems(
            lambda plan: self.other(plan, 'Small.oddSum_succ').update(treatment='cited', section='tools')))

        def prove_the_cited(plan):
            plan['others'].pop()
            plan['statements'].insert(1, {'element': 'Small.expand', 'kind': 'lemma', 'label': 'lem:expand',
                                          'section': 'tools', 'reason': 'Used twice.'})
        self.assertIn('Small.expand is taken from the literature. Set "proof" to "cited".', self.problems(prove_the_cited))
        # The main result is first, and it is a theorem of the introduction.
        self.assertIn('state the main result Small.root as a theorem in the first section',
                      self.problems(lambda plan: plan['statements'][0].update(section='tools')))
        self.assertIn('the main result', self.problems(lambda plan: plan['statements'].reverse()))
        # Dependence: a proof after what it rests on, a statement after the definitions it mentions.
        self.assertIn('the proof of Small.root comes before the statement of Small.oddSum_mono',
                      self.problems(lambda plan: plan['statements'][0].update(proof='intro')))

        def define_late(plan):
            plan['others'] = [item for item in plan['others'] if item['element'] != 'Small.oddSum']
            plan['statements'].insert(1, {'element': 'Small.oddSum', 'kind': 'definition', 'label': 'def:sum', 'section': 'tools'})
        self.assertIn('Small.root is stated before Small.oddSum, which its statement mentions', self.problems(define_late))
        # Form.
        self.assertIn('a definition is numbered as a definition',
                      self.problems(lambda plan: plan['statements'][1].update(kind='definition')))
        self.assertIn('"label"', self.problems(lambda plan: plan['statements'][1].update(label='lem:Small.oddSum_mono')))
        self.assertIn('"section" \'nowhere\' is not the id of a section',
                      self.problems(lambda plan: plan['statements'][2].update(section='nowhere')))
        self.assertEqual(paper.check_plan(self.found, ['not', 'an', 'object'], KEYS), ['plan.json holds one JSON object'])
        # A "proof" that is null is one that was left out: the proof follows its statement, and a definition has none.
        self.assertEqual(paper.proof_place({'section': 'tools', 'proof': None}, {'kind': 'statement'}), 'tools')
        self.assertNotIn('has no "proof"',
                         self.problems(lambda plan: (define_late(plan), plan['statements'][1].update(proof=None))))
        # A plan whose form the later steps cannot carry out goes back as well. A part is a file named by the id of
        # its section, and the abstract is one of the parts; a proof stands with its statement or after it, and a
        # statement is cited only from a source; an element without a number is absorbed, cited or not stated, into
        # or by something that the paper has.
        for change, words in (
                (lambda plan: plan['sections'][2].update(id='abstract'),
                 "Replace section id 'abstract' with an id matching [a-z][a-z0-9-]* other than 'abstract' or 'cited'."),
                (lambda plan: plan['sections'][2].update(id='tools'), 'two sections have the same id'),
                (lambda plan: plan['statements'][1].update(proof='cited'),
                 'Small.oddSum_mono has no source designated in its record. Assign a proof instead of using "cited".'),
                (lambda plan: plan['statements'][2].update(proof='intro'),
                 'Small.sq_step: replace "proof" \'intro\' with the id of this section or a later one'),
                (lambda plan: self.other(plan, 'Small.expand').update(treatment='omitted'),
                 'Small.expand: "treatment" is absorbed, cited or not_stated'),
                (lambda plan: self.other(plan, 'Small.oddSum_succ').update(into=['Small.expand']),
                 "Small.oddSum_succ is absorbed into 'Small.expand', which is neither a numbered element nor a section id"),
                (lambda plan: self.other(plan, 'Small.oddSum_mono_weak').update(by='Small.oddSum_mono_weak'),
                 'Small.oddSum_mono_weak: "by" must name a different element that appears in the paper in its place'),
                # A key that is missing or of another form, and numbered statements that "statements" does not list in
                # the order of the sections: the checks of dependence go by the place of a statement in that list.
                (lambda plan: plan.update(title=' '), 'Provide nonempty text for "title".'),
                (lambda plan: plan.update(others='none'), 'Use an array of objects for "others".'),
                (lambda plan: plan.update(sections=[]), '"sections" names at least the introduction'),
                (lambda plan: plan['sections'][1].pop('content'),
                 'section \'tools\' needs nonempty strings for "title" and "content"'),
                (lambda plan: plan['statements'][1].update(kind='remark'), 'Small.oddSum_mono: "kind" is one of theorem'),
                (lambda plan: plan['statements'][1].update(section='proof'),
                 'Small.sq_step: list the numbered statements in manuscript order, section by section, in "statements".'),
                (lambda plan: (define_late(plan), plan['statements'][1].update(section='intro', proof='intro')),
                 'Small.oddSum is a definition and has no "proof"'),
                (lambda plan: self.other(plan, 'Small.oddSum_succ').pop('into'),
                 'Small.oddSum_succ: list at least one numbered element or section id in "into"'),
                (lambda plan: self.other(plan, 'Small.expand').pop('section'),
                 'Small.expand: "section" must identify the section that cites this result')):
            self.assertIn(words, self.problems(change))

    def test_the_checks_of_a_plan_speak_of_the_digest_and_the_briefs_only_where_writers_follow_it(self):
        # The plan and the repair of a draft plan go to section writers, through briefs made with the digest. The
        # session that resolves the findings of the assembled paper revises the plan and the parts itself.
        told = ('The digest lists the dependencies the materials trace. Where they do not connect the statement '
                'to the element, the brief tells the writer so.')
        for writers in (True, False):
            with self.subTest(writers=writers):
                instructions = paper.plan_revision_instructions(PLAN, self.found, writers=writers)
                (self.assertIn if writers else self.assertNotIn)(told, instructions)
                self.assertIn('To absorb an element into a numbered statement, check where the statement or its proof '
                              'uses it.', instructions)
                self.assertIn('Show how each section contributes to the argument.', instructions)
                self.assertIn('For a replacement, explain in "reason" why the other element can take its place.', instructions)
                self.assertNotIn('check in both records', instructions)
                self.assertNotIn('the brief tells the writer who relies on it', instructions)
                if not writers:
                    self.assertNotIn('writer', instructions)
                    self.assertNotIn('brief', instructions)
                self.assertIn('To replace a definition, check that the two definitions agree. A theorem mentioning '
                              'both can show this. If you omit a statement of agreement, name the definition you '
                              'use in its place.', instructions)
                self.assertNotIn('no element states the agreement', instructions)
        self.assertEqual(paper.plan_accepts(), paper.plan_accepts(writers=True))
        self.assertNotIn('{', paper.plan_accepts(writers=False))

    def test_a_replacement_or_an_absorption_that_the_materials_do_not_show_is_accepted_and_the_brief_says_so(self):
        # The method leaves to the planner whether one element can stand for another. The script sees only what the
        # dependencies of the materials show, which is less: a result can follow from a stronger one that its own
        # proof never used. So the plan is not sent back for it, and the writer who relies on the replacement is told
        # what the materials do and do not show.
        shown = 'The direct proof dependencies listed for this element do not include `Small.sq_step`.'
        self.assertNotIn(shown, paper.render_brief(self.found, PLAN, PLAN['sections'][2]))
        plan = copy.deepcopy(PLAN)
        self.other(plan, 'Small.oddSum_mono_weak').update(by='Small.sq_step')
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        # The proof of the root names the omitted result, so the section that writes that proof has its record.
        brief = paper.render_brief(self.found, plan, plan['sections'][2])
        self.assertIn('The plan substitutes `Small.sq_step` for this element (lemma `lem:square`, stated in section '
                      '`tools`). Use the replacement in any proof that relied on the omitted result. Explain how the '
                      'needed case follows unless it is immediate. ' + shown +
                      ' The materials do not link the two as proofs of one statement.', brief)
        # An element that the plan writes into the proof of a statement which does not rest on it.
        plan = copy.deepcopy(PLAN)
        self.other(plan, 'Small.oddSum_succ').update(into=['Small.sq_step'])
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        self.assertIn('The plan includes this element in the proof of lemma `lem:square` without a separate number. '
                      'The dependencies traced for the paper do not connect lemma `lem:square` to this element.',
                      paper.render_brief(self.found, plan, plan['sections'][1]))
        self.assertNotIn('do not connect', paper.render_brief(self.found, PLAN, PLAN['sections'][1]))
        # A record can state the agreement even where no theorem mentions both definitions.
        twin = {**next(e for e in self.found['elements'] if e['name'] == 'Small.oddSum'), 'name': 'Small.oddSum_twin'}
        elements = {'Small.oddSum': twin | {'name': 'Small.oddSum'}, 'Small.oddSum_twin': twin}
        twin['description'] = 'Small.oddSum_twin is an abbreviation for Small.oddSum.'
        self.assertEqual(paper.replacement_note(twin, elements['Small.oddSum'], elements),
                         ' The dependency check did not confirm a link between this definition and `Small.oddSum`.')
        elements['agreement'] = {'kind': 'statement', 'mentions': ['Small.oddSum', 'Small.oddSum_twin']}
        self.assertEqual(paper.replacement_note(twin, elements['Small.oddSum'], elements), '')

    def test_a_title_of_the_plan_names_no_lean_name_and_does_not_mention_lean(self):
        # A repair keeps the plan, so a title that mentions Lean has to go back to a planning session.
        self.assertIn('the title has Lean. Remove references to Lean, Mathlib and canon declarations',
                      self.problems(lambda plan: plan.update(title='A proof checked in Lean')))
        named = self.problems(lambda plan: plan['sections'][1].update(title='Around Small.sq_step and Mathlib'))
        self.assertIn(f"the title of section {PLAN['sections'][1]['id']!r} has Mathlib, Small.sq_step.", named)
        self.assertEqual(self.problems(lambda plan: plan.update(title='A lean proof of a clean identity')), '')

    def test_the_titles_of_the_plan_are_written_in_ascii(self):
        # The machine checks hold the title to ASCII and a repair keeps the plan, so the check of the plan reports it.
        self.assertEqual(self.problems(lambda plan: plan.update(title='A theorem of Erdős')),
                         'the title must use ASCII. Write these characters with LaTeX commands: ő')
        self.assertEqual(self.problems(lambda plan: plan.update(title='A theorem of Erd\\H{o}s')), '')
        # The short title and the title of a section stand in the manuscript as well, and no machine check looks at them.
        self.assertEqual(self.problems(lambda plan: plan.update(short_title='Sums and π')),
                         'the short title must use ASCII. Write these characters with LaTeX commands: π')
        self.assertEqual(self.problems(lambda plan: plan['sections'][1].update(title='Sums and π')),
                         "the title of section 'tools' must use ASCII. Write these characters with LaTeX commands: π")
        self.assertEqual(self.problems(lambda plan: plan['sections'][1].update(title='Sums and $\\pi$')), '')

    def test_the_plan_chooses_six_different_papers_of_the_collection(self):
        self.assertIn('"exemplars" names 5 papers. Choose exactly 6 different articles.',
                      self.problems(lambda plan: plan.update(exemplars=CHOSEN[:5])))
        repeated = self.problems(lambda plan: plan.update(exemplars=CHOSEN[:5] + ['alpha']))
        self.assertIn('"exemplars" names a paper more than once: alpha', repeated)
        self.assertNotIn('names 6 papers', repeated)
        self.assertIn('"exemplars" names unknown keys in the collection: omega',
                      self.problems(lambda plan: plan.update(exemplars=CHOSEN[:5] + ['omega'])))
        self.assertIn('"exemplars" is an array of the keys of the 6 papers', self.problems(lambda plan: plan.pop('exemplars')))
        # The choice is reported beside what else the plan gets wrong.
        both = self.problems(lambda plan: (plan.update(exemplars=CHOSEN[:5]), plan['others'].pop()))
        self.assertIn('names 5 papers', both)
        self.assertIn('the plan omits these elements: Small.expand', both)

    def test_the_plan_names_two_of_its_papers_for_every_section(self):
        said = ('section \'tools\': "exemplars" names 2 different papers. Use two distinct keys from the top-level '
                '"exemplars" array.')
        tools = lambda plan: plan['sections'][1]
        # A plan that names no papers for a section fails like any other plan.
        self.assertIn(said, self.problems(lambda plan: tools(plan).pop('exemplars')))
        self.assertIn(said, self.problems(lambda plan: tools(plan).update(exemplars=['gamma'])))
        self.assertIn(said, self.problems(lambda plan: tools(plan).update(exemplars=['gamma', 'gamma'])))
        self.assertIn(said, self.problems(lambda plan: tools(plan).update(exemplars=['gamma', 'delta', 'alpha'])))
        # A paper of the collection that the plan did not choose is not one of its papers.
        self.assertIn(said, self.problems(lambda plan: tools(plan).update(exemplars=['gamma', 'theta'])))
        self.assertNotIn("section 'intro'", self.problems(lambda plan: tools(plan).pop('exemplars')))
        # Two sections may be written beside the same papers.
        self.assertEqual(self.problems(lambda plan: tools(plan).update(exemplars=['alpha', 'beta'])), '')

    def test_the_plan_fixes_the_notation_of_what_the_writers_of_two_sections_meet(self):
        entry = lambda plan: plan['notation'][0]
        # The sum is defined in the introduction, and elements of the two other sections mention it.
        unnamed = self.problems(lambda plan: entry(plan).pop('elements'))
        self.assertIn('Sections intro, tools, proof share the definition Small.oddSum. Give its symbol or name and '
                      'meaning in "notation" and list the definition under "elements" there.', unnamed)
        self.assertIn('"notation" is an array of objects, each with a "symbol" and a "meaning"',
                      self.problems(lambda plan: plan.pop('notation')))
        self.assertIn('"notation" is an array of objects', self.problems(lambda plan: entry(plan).pop('meaning')))
        self.assertIn('notation $S_n$: "elements" is an array of the names of the definitions',
                      self.problems(lambda plan: entry(plan).update(elements='Small.oddSum')))
        # An entry names definitions of the materials, and each definition has one entry.
        self.assertIn("notation $S_n$: 'Small.sq_step' is not a definition in the supplied materials",
                      self.problems(lambda plan: entry(plan).update(elements=['Small.oddSum', 'Small.sq_step'])))
        self.assertIn("notation $S_n$: 'Small.unused' is not a definition in the supplied materials",
                      self.problems(lambda plan: entry(plan).update(elements=['Small.oddSum', 'Small.unused'])))
        self.assertIn('Small.oddSum is named in two entries of "notation"', self.problems(lambda plan: plan['notation'].append(
            {'symbol': '$T_n$', 'meaning': 'the same sum', 'elements': ['Small.oddSum']})))
        # An entry for an object that is no element of the materials is the planning session's to make.
        self.assertEqual(self.problems(lambda plan: plan['notation'].append(
            {'symbol': '$n$', 'meaning': 'the number of terms, a natural number'})), '')


    def test_a_shared_display_tracks_the_final_draft_in_every_section_that_uses_it(self):
        display = {'section': 'intro', 'label': 'eq:intro-gain', 'formula': 'S_{n+1}-S_n=2n',
                   'element': 'Small.oddSum_mono', 'used_in': ['tools', 'proof']}
        plan = {**PLAN, 'displays': [display.copy()]}
        corrected = 'S_{n+1}-S_n=1+2n'
        for action in ('correct', 'cut', 'unmatched', 'other-section'):
            with self.subTest(action=action):
                formula = {'section': 'intro', 'label': display['label'], 'text': corrected,
                           'element': 'Small.oddSum_succ', 'cut': action == 'cut', 'host': None, 'gap': None}
                if action == 'other-section':
                    # A draft entry from a different section cannot replace this shared display.
                    formula['section'] = 'tools'
                draft = {'statements': [], 'gaps': [], 'formulas': [] if action == 'unmatched' else [formula]}
                carried, _ = paper.carried_plan(self.found, plan, draft)
                self.assertEqual(paper.check_plan(self.found, carried, KEYS), [])
                self.assertEqual(plan['displays'], [display])
                expected = ({**display, 'formula': corrected, 'element': formula['element']}
                            if action == 'correct' else display)
                self.assertEqual(carried.get('displays', []), [] if action == 'cut' else [expected])
                for section in carried['sections']:
                    brief = paper.render_brief(self.found, carried, section, draft=draft)
                    self.assertEqual(display['label'] in brief, action != 'cut', section['id'])
                    self.assertEqual(display['formula'] in brief, action in ('unmatched', 'other-section'), section['id'])
                    if action != 'other-section' or section['id'] != 'tools':
                        self.assertEqual(corrected in brief, action == 'correct', section['id'])

    def test_numbered_statements_leave_equation_and_subsection_labels_to_the_writers(self):
        for label in ('eq:tools-gain', 'subsec:tools-gain'):
            with self.subTest(label=label):
                self.assertIn('replace "label"', self.problems(
                    lambda plan: plan['statements'][1].update(label=label)))

    def test_a_formula_that_several_sections_need_has_one_section_one_label_and_an_element(self):
        display = {'label': 'eq:tools-gain', 'section': 'tools', 'element': 'Small.oddSum_succ',
                   'formula': 'S_{n+1} = S_n + (2n + 1)', 'used_in': ['proof']}
        self.assertEqual(self.problems(lambda plan: plan.update(displays=[display], keywords=['odd numbers', 'squares'])), '')
        for change, words in (({'section': 'nowhere'}, '"section" must identify the section that displays the formula'),
                              ({'label': 'eq:proof-gain'}, "the label 'eq:proof-gain' begins with eq:tools-"),
                              ({'element': 'Small.nothing'}, '"element" must name the element that states the formula'),
                              ({'formula': ' '}, '"formula" must give the formula in LaTeX'),
                              # The section that displays the formula is the first that needs it.
                              ({'used_in': ['intro']}, 'in "used_in", list the ids of the later sections that refer to the formula. '
                                                       'At least one section after tools must use it.'),
                              ({'used_in': []}, 'in "used_in", list the ids of the later sections that refer to the formula. '
                                                'At least one section after tools must use it.')):
            self.assertIn(words, self.problems(lambda plan: plan.update(displays=[{**display, **change}])), change)
        self.assertIn('the label', self.problems(lambda plan: plan.update(displays=[display, display])))
        self.assertIn('"displays", when the plan has it, is an array of objects',
                      self.problems(lambda plan: plan.update(displays='eq:tools-gain')))
        # The key words are printed, so they are held to what a title is held to.
        self.assertIn('"keywords", when the plan has it, is an array', self.problems(lambda plan: plan.update(keywords='sums')))
        self.assertIn('"keywords" has Small.oddSum_succ',
                      self.problems(lambda plan: plan.update(keywords=['Small.oddSum_succ'])))
        # The briefs: the section that owns the formula displays it under the label, and a section that uses it
        # refers to it; a section that neither owns nor uses one is told nothing.
        plan = {**copy.deepcopy(PLAN), 'displays': [display]}
        materials = self.found
        intro, tools, proof = (paper.render_brief(materials, plan, section) for section in plan['sections'])
        self.assertIn('## Displayed formulas that several sections use', tools)
        for brief in (tools, proof):
            self.assertIn('Check each formula against its named element, including the hypotheses and notation', brief)
            self.assertIn('Check it against `Small.oddSum_succ`', brief)
            self.assertIn('  S_{n+1} = S_n + (2n + 1)\n', brief)
        self.assertIn('This section displays the formula below with `\\label{eq:tools-gain}`', tools)
        self.assertIn('The section `proof` refers to it', tools)
        self.assertIn('Section `tools` is to display the formula below', proof)
        self.assertIn('before referring to it as `\\eqref{eq:tools-gain}`', proof)
        self.assertNotIn('Displayed formulas that several sections use', intro)
        self.assertEqual(paper.render_brief(materials, PLAN, PLAN['sections'][1]),
                         paper.render_brief(materials, {**PLAN, 'displays': []}, PLAN['sections'][1]))


class ManuscriptTests(PaperCase):
    needs_collection = False

    def setUp(self):
        super().setUp()
        self.found = self.settled_materials()  # no test of this class changes the instance

    def problems(self, plan=PLAN, **changed):
        found = paper.machine_findings(self.found, plan, {**PARTS, **changed})
        return ' | '.join(finding['problem'] for finding in found)

    def test_a_changed_domain_invalidates_the_judgment_even_when_the_lemma_is_unchanged(self):
        run = paper.Paper(self.read_from, self.out, TEX, {})
        run.materials = self.found
        run.take_plan(PLAN, STUDY)
        self.out.mkdir()
        run.keep({**PARTS, 'intro': 'Let S consist of the positive integers.\n' + INTRO})
        rows = run.assemble()[2]
        run.compared = run.kept_verdicts(SAME, rows)

        def verdicts():
            return [row['comparison']['verdict'] for row in run.assemble()[2]]

        self.assertEqual(verdicts(), ['same'] * 3)
        original = run.parts['intro']
        run.parts['intro'] = original.replace('positive integers', 'nonnegative integers')
        self.assertEqual(verdicts(), ['not compared'] * 3)
        run.parts['intro'] = original
        run.authors = [{'name': 'Another author'}]
        self.assertEqual(verdicts(), ['same'] * 3)
        run.materials['elements'][0]['statement'] = 'A revised definition.'
        self.assertEqual(verdicts(), ['not compared'] * 3)

    def test_the_formula_that_several_sections_use_stands_in_the_section_that_the_plan_names(self):
        display = {'label': 'eq:tools-gain', 'section': 'tools', 'element': 'Small.oddSum_succ',
                   'formula': 'S_{n+1} = S_n + (2n + 1)', 'used_in': ['proof']}
        plan = {**PLAN, 'displays': [display]}
        self.assertIn('part tools: missing \\label{eq:tools-gain}. '
                      'Section proof needs this shared formula', self.problems(plan))
        labelled = TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.',
                                 'We have\n\\begin{equation}\\label{eq:tools-gain}\nS_{n+1} = S_n + (2n + 1).\n\\end{equation}')
        referring = PROOF.replace('The sums increase', 'The sums increase by \\eqref{eq:tools-gain}, that is,')
        self.assertEqual(self.problems(plan, tools=labelled, proof=referring), '')
        # A reference to it from a section that uses it is owed by the section that owns it.
        found = paper.machine_findings(self.found, plan, {**PARTS, 'proof': referring})
        self.assertEqual({finding['part'] for finding in found}, {'tools'})

    def test_an_absorbed_result_from_the_literature_keeps_its_citation(self):
        plan = copy.deepcopy(PLAN)
        plan['others'][-1] = {'element': 'Small.expand', 'treatment': 'absorbed', 'into': ['Small.sq_step']}
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        tools = TOOLS.replace(r' \cite[Book II, Proposition 4]{euclid}', '')
        self.assertIn('part tools: cite the source of Small.expand at the point of use', self.problems(plan, tools=tools))
        cited = tools.replace('Expand the right-hand side.', r'Apply \cite[Book II, Proposition 4]{euclid}.')
        self.assertEqual(self.problems(plan, tools=cited), '')
        brief = paper.render_brief(self.found, plan, plan['sections'][1])
        self.assertIn('Cite `euclid` at the point of use in place of a proof.', brief)

    def test_a_proposed_specialisation_is_no_finding_and_the_correspondence_says_whether_its_work_is_cited(self):
        # The draft can propose to prove a statement from a cited general theorem. The writer checks the proposal
        # against the record and can prove the statement otherwise, so a proof without that citation is no problem of
        # the manuscript. The correspondence file names the proposed theorem at the statement and says whether the
        # part that holds the proof cites the work.
        instance = {'element': 'Small.sq_step', 'key': 'euclid', 'where': 'Book II, Proposition 4',
                    'states': 'For natural numbers $a$ and $b$, $(a+b)^2 = a^2 + 2ab + b^2$.',
                    'specialisation': 'Take $a = k$ and $b = 1$.'}
        run = paper.Paper(self.read_from, self.out, TEX, {})
        run.materials = self.found
        run.take_plan(PLAN, STUDY)
        run.sketched = {'instances': [instance]}
        self.out.mkdir()
        citation = r'\cite[Book II, Proposition 4]{euclid}'
        # A work cited only in another section is not cited where the lemma is proved.
        elsewhere = {**PARTS, 'tools': TOOLS.replace(citation, ''), 'proof': PROOF + citation + '\n'}
        for parts, cited in ((PARTS, True), (elsewhere, False)):
            run.parts = dict(parts)
            problems = ' | '.join(finding['problem'] for finding in paper.machine_findings(self.found, PLAN, parts))
            self.assertNotIn('lem:square', problems)
            _, _, rows = run.assemble()
            row = next(row for row in rows if row['label'] == 'lem:square')
            self.assertEqual(row['instance_of'], {'key': 'euclid', 'where': 'Book II, Proposition 4', 'key_cited': cited})

    def test_the_manuscript_of_the_plan_passes_and_is_assembled_in_its_order(self):
        self.assertEqual(self.problems(), '')
        tex, spans = paper.assemble(PLAN, PARTS)
        lines = tex.split('\n')
        self.assertEqual([name for name, _, _ in spans], ['abstract', 'intro', 'tools', 'proof'])
        for name, first, last in spans:
            self.assertEqual('\n'.join(lines[first - 1:last]), PARTS[name].strip('\n'))
        self.assertIn('\\documentclass{amsart}', lines[0])
        # An entry of the bibliography may give an address with \url, which amsart does not define.
        self.assertEqual(lines[1], '\\usepackage{amssymb,url}')
        self.assertIn('\\section{Preliminaries}\\label{sec:tools}', lines)
        # What the script adds to the parts carries no formal statement and no remark on formal verification.
        for word in ('Small.', 'Lean', 'verification'):
            self.assertNotIn(word, tex)
        self.assertLess(tex.index('\\bibliography{references}'), tex.index('\\end{document}'))
        self.assertNotIn('\\bibliography', paper.assemble(PLAN, {**PARTS, 'tools': 'Nothing is cited.'})[0])
        found = paper.found_statements(PLAN, PARTS)
        self.assertEqual([(f['label'], f['kind'], f['number']) for f in found],
                         [('thm:main', 'theorem', '1.1'), ('lem:increasing', 'lemma', '2.1'), ('lem:square', 'lemma', '2.2')])
        self.assertEqual(found[0]['text'], 'For every natural number $n$, we have $S_n = n^2$.')

    def test_multiline_headings_count_toward_the_part_spans(self):
        plan = copy.deepcopy(PLAN)
        plan['sections'][1]['title'] = 'Preliminary\nidentities'
        tex, spans = paper.assemble(plan, PARTS)
        lines = tex.split('\n')
        for name, first, last in spans:
            self.assertEqual(lines[first - 1:last], paper.part_lines(PARTS[name]))
        self.assertEqual(paper.part_at(spans, lines.index('Expand the right-hand side.') + 2), 'tools')

    def test_citation_keys_are_distinct_from_the_words_a_reader_sees(self):
        self.found['bibliography_keys'].append('Small.oddSum')
        self.assertEqual(self.problems(proof=PROOF + r'See \cite[p.~4]{Small.oddSum,euclid}.'), '')
        self.assertIn('replace these Lean identifiers', self.problems(proof=PROOF + r'\cite[Small.oddSum]{euclid}'))
        self.assertIn('missing from references.bib', self.problems(proof=PROOF + r'\cite{Small.Step}'))

    def test_a_citation_in_a_heading_alone_needs_a_bibliography(self):
        plan = copy.deepcopy(PLAN)
        plan['sections'][0]['title'] += r' \cite{euclid}'
        tex, _ = paper.assemble(plan, {k: 'Text.' for k in PARTS})
        self.assertIn(r'\bibliography{references}', tex)
        plan['sections'][0]['title'] += r' \cite{missing}'
        self.assertIn("cites 'missing'", ' '.join(paper.check_plan(self.found, plan, [])))

    def test_lean_names_of_the_canon_are_found_anywhere_in_a_part(self):
        self.assertIn('tools: replace these Lean identifiers with mathematical names: Small.oddSum_succ (method, '
                      'section "Presenting the mathematics without the software")',
                      self.problems(tools=TOOLS + 'This is the declaration Small.oddSum_succ.\n'))
        # A last component that no ordinary word resembles is found alone, with TeX's escaped underscore as well,
        # in a comment and in a label; a name of a result the paper does not use is a name of the canon too.
        self.assertIn('oddSum_succ', self.problems(proof=PROOF + 'By \\texttt{oddSum\\_succ}.\n'))
        self.assertIn('sq_step_alt', self.problems(proof=PROOF + '% compare sq_step_alt\n'))
        self.assertIn('tools: replace these Lean identifiers with mathematical names: oddSum (method, section '
                      '"Presenting the mathematics without the software")',
                      self.problems(tools=TOOLS.replace('lem:increasing', 'lem:oddSum')))
        self.assertIn('Small.Step', self.problems(abstract=ABSTRACT + 'See the module Small.Step.\n'))
        # An ordinary word that happens to end a Lean name is not one, and neither is ordinary mathematics.
        self.assertEqual(self.problems(proof=PROOF + 'The root of the induction is the case $n = 0$; we expand $x_n$.\n'), '')

    def test_the_words_lean_and_mathlib_are_found_anywhere_in_a_part(self):
        said = 'remove the reference to the proof software. This passage contains the word '
        where = ' (method, section "Presenting the mathematics without the software")'
        self.assertIn('intro: ' + said + 'Lean' + where,
                      self.problems(intro=INTRO + 'Theorem~\\ref{thm:main} has been verified in Lean 4.\n'))
        self.assertIn('proof: ' + said.replace('the word ', 'the words ') + 'Lean, Mathlib' + where,
                      self.problems(proof=PROOF + 'We use \\texttt{Mathlib} and Lean4.\n'))
        # In a comment, in a label, in the abstract and in the title as well.
        self.assertIn('tools: ' + said + 'Mathlib', self.problems(tools=TOOLS + '% as in Mathlib\n'))
        self.assertIn('tools: ' + said + 'Lean', self.problems(tools=TOOLS + '\\begin{equation}\\label{eq:Lean}a = a\\end{equation}\n'))
        self.assertIn('abstract: ' + said + 'Lean', self.problems(abstract=ABSTRACT + 'The proof is checked in Lean.\n'))
        plan = {**PLAN, 'title': 'The sum of the first odd numbers, in Lean'}
        self.assertIn('the title: ' + said + 'Lean', self.problems(plan))
        # Other words that contain the letters are ordinary words; only the two words with these capitals are looked for.
        ordinary = 'The lean case, the clean bound, Leaning on Lemma~\\ref{lem:square}, LEAN and mathlib are not names.\n'
        self.assertEqual(self.problems(proof=PROOF + ordinary), '')

    def test_the_abstract_cannot_hide_a_statement_or_proof_from_both_comparisons(self):
        for kind in (*paper.NUMBERED, 'proof'):
            block = r'\begin{' + kind + r'}An extra claim.\end{' + kind + '}'
            self.assertIn('abstract: state the main result in prose', self.problems(abstract=ABSTRACT + block))
            self.assertEqual(self.problems(abstract=ABSTRACT + '% ' + block), '')

    def test_references_citations_statements_and_form_are_checked(self):
        self.assertIn('\\ref{lem:missing} points to a label', self.problems(proof=PROOF + 'See Lemma~\\ref{lem:missing}.\n'))
        self.assertIn("'gauss' in \\cite{gauss} is missing from references.bib. Cite only works listed there.",
                      self.problems(proof=PROOF + 'See \\cite[p.~1]{gauss}.\n'))
        self.assertIn('\\label{lem:square} is defined more than once', self.problems(proof=PROOF + '\\label{lem:square}\n'))
        # A label of the plan stays with the section that the plan gives it to, also where an earlier part defines it
        # as well: the finding goes to that other part, whose session can take another label.
        twice = paper.machine_findings(self.found, PLAN, {**PARTS, 'intro': INTRO + '\\label{lem:square}\n'})
        self.assertEqual([finding['part'] for finding in twice], ['intro'])
        self.assertIn('\\label{lem:square} is defined more than once, here and in tools', twice[0]['problem'])
        # Every numbered statement is one of the plan, and every one of the plan is there.
        extra = '\\begin{proposition}\\label{prop:own}\nA claim of the writer.\n\\end{proposition}\n'
        self.assertIn('the proposition numbered 3.1 with \\label{prop:own} is missing from the plan',
                      self.problems(proof=extra + PROOF))
        # A numbered statement without a label is reported beside the labelled statements of the plan.
        self.assertIn('the proposition numbered 3.1 without a \\label is missing from the plan',
                      self.problems(proof='\\begin{proposition}\nA claim of the writer.\n\\end{proposition}\n' + PROOF))
        self.assertIn('the plan requires a lemma with \\label{lem:square} here',
                      self.problems(tools=TOOLS.split('The next lemma')[0]))
        self.assertIn('not in the order of the plan', self.problems(
            tools=TOOLS.replace('lem:increasing', 'lem:x').replace('lem:square', 'lem:increasing').replace('lem:x', 'lem:square')))
        self.assertIn("cite the source of Small.expand in the running text. The required citation with key 'euclid' is missing.",
                      self.problems(tools=TOOLS.replace(' \\cite[Book II, Proposition 4]{euclid}', '')))
        # A statement is followed by its proof, or proved where the plan says, or cited and left without one.
        self.assertIn('put the proof of lem:increasing immediately after its statement in a proof environment.',
                      self.problems(tools=TOOLS.replace('\\begin{proof}\nThe sum', 'Because the sum').replace(
                          '$2n + 1$.\n\\end{proof}', '$2n + 1$.')))
        self.assertIn('the plan puts the proof of thm:main here',
                      self.problems(proof=PROOF.replace('[Proof of Theorem~\\ref{thm:main}]', '')))
        # The form of a part.
        self.assertIn('remove the following commands from this part: \\newcommand, \\section',
                      self.problems(proof='\\section{More}\n\\newcommand{\\S}{S}\n' + PROOF))
        self.assertIn('remove the following commands from this part: \\DeclareMathOperator, \\let, \\newenvironment',
                      self.problems(proof='\\newenvironment{claim}{}{}\n\\DeclareMathOperator{\\rk}{rk}\n\\let\\phi\\varphi\n'
                                    + PROOF))
        self.assertIn('written in ASCII', self.problems(proof=PROOF + 'Erdős.\n'))
        self.assertIn('the abstract stands by itself', self.problems(abstract='As in \\cite{euclid}, squares appear.\n'))
        self.assertIn('the abstract stands by itself', self.problems(abstract=ABSTRACT + 'See Theorem~\\ref{thm:main}.\n'))
        # The label of a section is the script's: a part that defines one is told so, the part of that section included.
        self.assertIn('proof: \\label{sec:proof} is defined more than once', self.problems(proof=PROOF + '\\label{sec:proof}\n'))

    def test_a_numbered_result_from_the_literature_carries_its_citation_and_no_proof(self):
        plan = copy.deepcopy(PLAN)
        plan['others'].pop()
        plan['statements'].insert(1, {'element': 'Small.expand', 'kind': 'lemma', 'label': 'lem:expand', 'section': 'tools',
                                      'proof': 'cited', 'reason': 'It is used in the form stated.'})
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        source = '[{\\cite[Book II, Proposition 4]{euclid}}]'
        tools = ('\\begin{lemma}' + source + '\\label{lem:expand}\nFor natural numbers $a$ and $b$, we have '
                 '$(a+b)^2 = a^2 + 2ab + b^2$.\n\\end{lemma}\n\n' + TOOLS.replace(' \\cite[Book II, Proposition 4]{euclid}', ''))
        check = lambda text: self.problems(plan, tools=text)
        self.assertEqual(check(tools), '')
        self.assertIn('lem:expand lacks the required citation. Include \\cite{euclid} in the statement, with the '
                      'location if supplied.', check(tools.replace(source, '')))
        self.assertIn('lem:expand has a proof. Cite the source in its place.',
                      check(tools.replace('\\end{lemma}\n\n', '\\end{lemma}\n\\begin{proof}\nExpand.\n\\end{proof}\n\n', 1)))

    def test_the_running_head_is_the_short_title_when_the_plan_gives_one(self):
        title = PLAN['title'].strip()
        tex = paper.assemble({**PLAN, 'short_title': ' A short title of $x^2$ '}, PARTS)[0]
        self.assertIn('\\newcommand{\\RunningHead}{A short title of $x^2$}\n\\uppercasenonmath\\RunningHead\n'
                      '\\begin{document}\n\\title{' + title + '}\n', tex)
        # With the key, it is a text, and it names no Lean name.
        materials = self.found
        self.assertEqual(paper.check_plan(materials, {**PLAN, 'short_title': 'A short title'}, KEYS), [])
        self.assertIn('If you include "short_title", provide a nonempty string.',
                      paper.check_plan(materials, {**PLAN, 'short_title': ''}, KEYS))
        self.assertTrue(any(problem.startswith('the short title has Lean')
                            for problem in paper.check_plan(materials, {**PLAN, 'short_title': 'Squares in Lean'}, KEYS)))


class TypesettingTests(unittest.TestCase):
    """What the script writes around the parts for TeX, how it runs the TeX command, and what it reads from the
    log of TeX. No instance is needed."""

    def test_the_running_head_is_the_title_with_its_formulas_left_as_they_are(self):
        # amsart capitalizes the title for the head, and with no author it does so twice, formulas included.
        tex = paper.assemble(PLAN, PARTS)[0]
        title = PLAN['title'].strip()
        self.assertIn('\\newcommand{\\RunningHead}{' + title + '}\n\\uppercasenonmath\\RunningHead\n\\begin{document}\n'
                      '\\title{' + title + '}\n', tex)
        # The head is printed when it has room beside the page number, and left out when it has not.
        self.assertIn('\\maketitle\n\\sbox0{\\normalfont\\scriptsize\\RunningHead}\\ifdim\\wd0>.85\\textwidth\\markboth{}{}'
                      '\\else\\markboth{\\RunningHead}{\\RunningHead}\\fi\n', tex)

    def test_the_subsection_headings_set_their_formulas_bold(self):
        self.assertIn('{-.5em}{\\normalfont\\bfseries\\boldmath}}', paper.assemble(PLAN, PARTS)[0])

    def test_the_capitals_of_a_title_in_the_bibliography_are_kept_where_a_command_writes_them(self):
        entry = ('@article{a,\n  author = {{\\L}ukasiewicz, Jan},\n'
                 '  title = {Paths of {\\L}ukasiewicz and {\\\'E}tale maps over {$Q$} with {\\ss} and {{\\O}}re {B}ases},\n'
                 '  booktitle = {On {\\L}ukasiewicz},\n}\n')
        kept = paper.capitals_kept(entry)
        # Only the title is put in lower case by a style; a group without a capital and a group that already has
        # its second pair of braces stay as they are.
        self.assertEqual(kept, entry.replace('Paths of {\\L}ukasiewicz and {\\\'E}tale',
                                             'Paths of {{\\L}}ukasiewicz and {{\\\'E}}tale'))
        self.assertEqual(paper.capitals_kept(kept), kept)
        self.assertEqual(paper.capitals_kept(''), '')

    def test_the_displays_without_room_are_found_by_a_second_typesetting(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            text = ('\\documentclass{amsart}\n\\begin{document}\n\\[ a = b \\] % tight\n\\[ c = d \\] % wide\n'
                    'A sentence. % nearly\n\\[ e = f \\] % squeezed\n\\end{document}\n')
            (folder / 'paper.tex').write_text(text, encoding='utf-8', newline='\n')
            recipe = paper.tex_recipe(TEX)
            self.assertEqual(paper.typeset(folder, recipe), [])
            # The display that wide_lines reports from the manuscript's own log is left to it. The other two are found
            # here: one that this log does not report, and one that it reports as wider by less than wide_lines counts.
            self.assertEqual(paper.wide_lines(folder / 'paper.log'),
                             ['paper.tex, line 4: TeX set a line 69pt wider than the text block'])
            made = (folder / 'paper.pdf').read_bytes()
            found = paper.tight_displays(folder, recipe)
            self.assertEqual([entry.split(':')[0] for entry in found], ['paper.tex, line 3', 'paper.tex, line 6'])
            for entry in found:
                self.assertRegex(entry, r'^paper\.tex, line \d: the displayed formula that ends here is 12pt wider than '
                                        r'the room it has on its line')
            # What is measured is the manuscript with lines added in front of \begin{document}, on its own line, so
            # that a line of the one is the same line of the other; the PDF of the manuscript is not touched.
            measured = (folder / 'displays' / 'paper.tex').read_text(encoding='utf-8')
            self.assertEqual(measured, text.replace('\\begin{document}', paper.DISPLAY_ROOM + '\\begin{document}'))
            self.assertEqual(len(measured.splitlines()), len(text.splitlines()))
            self.assertEqual((folder / 'paper.pdf').read_bytes(), made)
            # A second typesetting that fails reports nothing.
            (folder / 'paper.tex').write_text(text.replace('A sentence.', '\\undefinedmacro'), encoding='utf-8')
            self.assertEqual(paper.tight_displays(folder, recipe), [])

    @unittest.skipUnless(sys.platform == 'win32', 'only Windows keeps a file that a program has open from being removed')
    def test_a_pdf_that_another_program_has_open_stops_the_run_and_says_what_frees_it(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'paper.tex').write_text('\\documentclass{amsart}\n\\begin{document}\nA sentence.\n\\end{document}\n',
                                              encoding='utf-8', newline='\n')
            recipe = paper.tex_recipe(TEX)
            self.assertEqual(paper.typeset(folder, recipe), [])
            # A viewer keeps the PDF of the last typesetting open, and the next typesetting cannot take it away.
            with (folder / 'paper.pdf').open('rb'):
                with self.assertRaisesRegex(paper.Stop, 'Close the file there and give the command again'):
                    paper.typeset(folder, recipe)
            self.assertEqual(paper.typeset(folder, recipe), [])

    def test_a_typesetting_starts_without_what_an_earlier_one_left_beside_the_manuscript(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'paper.tex').write_text('\\documentclass{amsart}\n\\begin{document}\nA sentence.\n\\end{document}\n',
                                              encoding='utf-8', newline='\n')
            (folder / 'references.bib').write_text('', encoding='utf-8')
            # What a TeX command leaves when it is ended in the middle of a run: a file that is cut off inside a line.
            for name in ('paper.aux', 'paper.bbl'):
                (folder / name).write_text('\\newlabel{thm:main}{{1.1}{1', encoding='utf-8')
            self.assertEqual(paper.typeset(folder, paper.tex_recipe(TEX)), [])
            # The stand-in for TeX writes neither file, so one that is there now is the one that was left.
            self.assertEqual([name for name in ('paper.aux', 'paper.bbl') if (folder / name).exists()], [])
            self.assertTrue((folder / 'references.bib').is_file())

    def test_a_tex_command_that_does_not_finish_stops_the_run_and_goes_to_no_repair(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'paper.tex').write_text('\\documentclass{amsart}\n\\begin{document}\nA sentence.\n\\end{document}\n',
                                              encoding='utf-8', newline='\n')
            recipe = paper.tex_recipe(TEX)
            with patch('paper.subprocess.run', side_effect=subprocess.TimeoutExpired(recipe[0], paper.TEX_SECONDS)):
                # No part of the manuscript causes this, so it is not returned as an error for a repair session.
                with self.assertRaisesRegex(paper.Stop, 'did not finish within 600 seconds'):
                    paper.typeset(folder, recipe)
                # The second typesetting only measures: when it does not finish, nothing is reported.
                self.assertEqual(paper.tight_displays(folder, recipe), [])

    def test_the_time_limit_of_a_tex_command_holds_while_a_program_it_started_goes_on(self):
        # latexmk runs pdflatex as a program of its own, and when the time is up only the command itself is ended.
        # The program it started goes on and still holds the place the output goes to; the run stops all the same.
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'paper.tex').write_text('', encoding='utf-8')
            # The child inherits stdout and signals that it has started. Removing the test
            # directory releases it. Keep a fallback deadline if the command waits for EOF.
            ready = folder / 'child-ready'
            child = ('import os, sys, time\n'
                     'os.mkdir(sys.argv[1])\n'
                     'until = time.monotonic() + 30\n'
                     'while os.path.isdir(sys.argv[1]) and time.monotonic() < until:\n'
                     '    time.sleep(0.1)\n')
            lasting = ('import subprocess, sys\n'
                       'subprocess.run([sys.executable, "-c", sys.argv[1], sys.argv[2]], '
                       'stdout=sys.stdout, cwd=sys.prefix)\n')
            began = time.monotonic()
            with patch('paper.TEX_SECONDS', 2), self.assertRaisesRegex(paper.Stop, 'did not finish within 2 seconds'):
                paper.typeset(folder, paper.tex_recipe([sys.executable, '-c', lasting, child, str(ready)]))
            self.assertLess(time.monotonic() - began, 15)
            self.assertTrue(ready.is_dir(), 'The child did not start before the timeout.')

    def test_a_file_that_the_tex_installation_lacks_stops_the_run_and_goes_to_no_repair(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'paper.tex').write_text('\\documentclass{amsart}\n\\begin{document}\nA sentence.\n\\end{document}\n',
                                              encoding='utf-8', newline='\n')
            recipe = paper.tex_recipe(TEX)
            # What TeX reports when the class of the preamble, which the script supplies, is not installed. The
            # stand-in prints it where typeset has the command print, and ends with the exit code of an error.
            def failed(command, stdout, **options):
                stdout.write(b"./paper.tex:1: LaTeX Error: File `amsart.cls' not found.\n")
                return subprocess.CompletedProcess(command, 1)

            with patch('paper.subprocess.run', side_effect=failed):
                # No part of the manuscript names the class, so this is not returned as an error for a repair session.
                with self.assertRaisesRegex(paper.Stop, "File `amsart.cls' not found"):
                    paper.typeset(folder, recipe)

    def test_a_tex_command_that_ends_without_an_error_and_without_a_pdf_is_reported_and_an_earlier_pdf_is_gone(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'paper.tex').write_text('\\documentclass{amsart}\n\\begin{document}\nA sentence.\n\\end{document}\n',
                                              encoding='utf-8', newline='\n')
            self.assertEqual(paper.typeset(folder, paper.tex_recipe(TEX)), [])
            self.assertTrue((folder / 'paper.pdf').is_file())
            # A command that ends with exit code 0 and writes nothing, as a wrapper around an engine can. The PDF of
            # the typesetting before is taken away first, so it does not stand for the output of this one, and the
            # one error says that no PDF was made.
            silent = paper.tex_recipe([sys.executable, '-c', 'pass'])
            errors = paper.typeset(folder, silent)
            self.assertEqual(len(errors), 1)
            self.assertIn('left no paper.pdf', errors[0])
            self.assertFalse((folder / 'paper.pdf').exists())

    def test_bibtex_is_run_only_for_a_manuscript_that_cites_and_its_warnings_are_no_error(self):
        # With pdflatex the recipe runs BibTeX between the passes of the engine. BibTeX fails on a manuscript that
        # cites nothing, and it ends with exit code 1 when it has only warnings.
        recipe = [['pdflatex', 'paper.tex'], ['bibtex', 'paper'], ['pdflatex', 'paper.tex']]
        with tempfile.TemporaryDirectory() as directory:
            folder, ran = Path(directory), []

            def run(command, stdout, **options):
                ran.append(command[0])
                if command[0] == 'bibtex':
                    stdout.write(b'Warning--empty year in euclid\n')
                    return subprocess.CompletedProcess(command, 1)
                (folder / 'paper.pdf').write_bytes(b'%PDF-1.4 stand-in\n')
                return subprocess.CompletedProcess(command, 0)

            for body, commands in (('A sentence.', ['pdflatex', 'pdflatex']),
                                   ('See \\cite{euclid}.', ['pdflatex', 'bibtex', 'pdflatex']),
                                   ('See \\cite\n{euclid}.', ['pdflatex', 'bibtex', 'pdflatex'])):
                (folder / 'paper.tex').write_text('\\documentclass{amsart}\n\\begin{document}\n' + body + '\n\\end{document}\n',
                                                  encoding='utf-8', newline='\n')
                del ran[:]
                (folder / 'typeset.log').unlink(missing_ok=True)
                with patch('paper.subprocess.run', side_effect=run):
                    self.assertEqual(paper.typeset(folder, recipe), [])
                self.assertEqual(ran, commands, body)
                log = (folder / 'typeset.log').read_text(encoding='utf-8')
                self.assertEqual(log.count('Warning--empty year in euclid'), commands.count('bibtex'))

    def test_the_last_pass_must_resolve_references(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source, _ = paper.assemble({'title': 'Test', 'sections': [{'id': 's', 'title': 'Results'}]},
                                       {'abstract': 'An example.', 's': 'See \\cite\n[Theorem 1]\n{euclid}.'})
            self.assertIn('\\bibliography{references}', source)
            self.assertEqual(paper.cited_keys(source), ['euclid'])
            (folder / 'paper.tex').write_text(source, encoding='utf-8')

            def render(command, **kwargs):
                (folder / 'paper.pdf').write_bytes(b'PDF')
                (folder / 'paper.log').write_text(command[1], encoding='utf-8')
                return subprocess.CompletedProcess(command, 0)

            warning = "LaTeX Warning: Citation 'euclid' on page 1 undefined on input line 3."
            with patch('paper.subprocess.run', side_effect=render):
                self.assertEqual(paper.typeset(folder, [['tex', warning], ['tex', 'resolved']]), [])
                self.assertIn(warning, paper.typeset(folder, [['tex', warning]]))

    def test_the_lines_wider_than_the_text_block_are_read_from_the_log_of_tex(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / 'paper.log'
            self.assertEqual(paper.wide_lines(log), [])  # no log, nothing to report
            body = ('Overfull \\hbox (69.23543pt too wide) detected at line 31\n[]\n'
                    'Overfull \\hbox (12.4pt too wide) in paragraph at lines 40--44\n'
                    'Overfull \\hbox (7.0pt too wide) in alignment at lines 50--53\n'
                    'Overfull \\hbox (2.5pt too wide) in paragraph at lines 60--61\n'
                    'Underfull \\vbox (badness 6575) has occurred while \\output is active\n'
                    'Overfull \\hbox (69.23543pt too wide) detected at line 31\n')
            lines = ['paper.tex, line 31: TeX set a line 69pt wider than the text block',
                     'paper.tex, lines 40 to 44: TeX set a line 12pt wider than the text block',
                     'paper.tex, lines 50 to 53: TeX set a line 7pt wider than the text block']
            log.write_text(body, encoding='utf-8')
            self.assertEqual(paper.wide_lines(log), lines)
            # From the place where TeX opens the bibliography, a number of the log is a line of paper.bbl. A wide line
            # there is reported without a line of paper.tex, also where the log breaks its line inside the file name.
            for opened in ('[7] (./paper.bbl\n', '[7] (paper.bbl\n', '[7] (./pap\ner.bbl\n'):
                log.write_text(body + opened + 'Overfull \\hbox (20.6pt too wide) in paragraph at lines 40--44\n[]\n)\n',
                               encoding='utf-8')
                self.assertEqual(paper.wide_lines(log), lines + [
                    'the bibliography, or the addresses below it: TeX set a line 21pt wider than the text block'])


class CollectionTests(PaperCase):
    def runs(self):
        runs = self.exemplars / 'runs.txt'
        return runs.read_text(encoding='utf-8').splitlines() if runs.is_file() else []

    def test_the_reader_receives_the_bytes_that_matched_the_manifest(self):
        target = self.exemplars / 'beta.tex'
        read_bytes = Path.read_bytes

        def replace_after_read(path):
            data = read_bytes(path)
            if path == target:
                target.write_bytes(b'A later edit.\n')
            return data

        for load in (paper.load_collection, paper.unfetched_collection):
            with self.subTest(load=load.__name__):
                target.write_bytes(exemplar('beta').encode('utf-8'))
                with patch.object(Path, 'read_bytes', replace_after_read):
                    _, papers, _ = load()
                self.assertEqual(read_bytes(target), b'A later edit.\n')
                self.assertEqual(papers['beta'], exemplar('beta'))
        self.assertEqual(self.runs(), [])

    def test_a_missing_paper_is_fetched_once_and_the_command_stops_when_it_stays_missing(self):
        (self.exemplars / 'gamma.tex').unlink()
        # After its first line the stand-in prints a line for each of twenty papers, as fetch.py does for its papers.
        with (self.exemplars / 'fetch.py').open('a', encoding='utf-8') as stream:
            stream.write("for number in range(20):\n    print('paper %d: FAILED' % number)\n")
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(good())
        self.assertEqual(self.runs(), ['run '])
        message = str(stopped.exception)
        self.assertIn('after fetch.py ran (exit code 0): gamma.', message)
        self.assertIn(f'"{sys.executable}" "{self.exemplars / "fetch.py"}" --only gamma', message)
        # Every line that fetch.py printed, from the first, as it was printed, whatever encoding the locale gives a pipe.
        printed = ['stand-in fetch: é'] + [f'paper {number}: FAILED' for number in range(20)]
        self.assertIn('\n'.join(printed), message)
        # Nothing was launched and nothing was written.
        self.assertFalse((self.scenario / 'calls.json').exists())
        self.assertFalse(self.out.exists())

    def test_a_paper_that_differs_is_fetched_again_and_then_used(self):
        (self.exemplars / 'stash').mkdir()
        shutil.copyfile(self.exemplars / 'beta.tex', self.exemplars / 'stash' / 'beta.tex')
        (self.exemplars / 'beta.tex').write_text(exemplar('beta') + 'An edit.\n', encoding='utf-8', newline='\n')
        # The stand-in prints several thousand characters after its first line.
        with (self.exemplars / 'fetch.py').open('a', encoding='utf-8') as stream:
            stream.write("print('x' * 5000)\n")
        manifest, papers, fetched = paper.load_collection()
        self.assertEqual(self.runs(), ['run '])
        self.assertEqual((fetched['missing_or_different'], fetched['exit_code']), (['beta'], 0))
        # The record of the run holds everything that fetch.py printed, from its first line.
        self.assertEqual(fetched['output'], 'stand-in fetch: é\n' + 'x' * 5000 + '\n')
        self.assertEqual(papers['beta'], exemplar('beta'))
        self.assertEqual([entry['key'] for entry in manifest], KEYS)
        # A collection that agrees with its manifest is used as it is.
        self.assertIsNone(paper.load_collection()[2])
        self.assertEqual(len(self.runs()), 1)

    def test_the_list_for_the_sessions_and_the_order_of_the_papers_for_the_readings(self):
        manifest, _, _ = paper.load_collection()
        text = paper.render_exemplars(manifest)
        entry = text[text.index('## `kappa`'):text.index('## `delta`')]
        for words in ('`kappa`: On the paper kappa', 'A. Author, B. Author. Journal of Examples, 2001.',
                      'Field: combinatorics. Pages: 12.', 'Abstract: The paper kappa opens with the question it answers.',
                      'What to look for: The introduction of kappa states its theorem at once.'):
            self.assertIn(words, entry)
        self.assertEqual(paper.likeness_papers(manifest, CHOSEN), FIRST_FOUR + NEXT_FOUR)


class FetchTests(unittest.TestCase):
    """The collection's own fetch.py, with the requests to arXiv answered by the test."""

    def setUp(self):
        # The script is compiled from its source here, so that the tests leave no bytecode beside the collection.
        script = THIS.parents[2] / 'exemplars' / 'fetch.py'
        self.fetch = types.ModuleType('exemplars_fetch')
        self.fetch.__file__ = str(script)
        exec(compile(script.read_text(encoding='utf-8'), str(script), 'exec'), self.fetch.__dict__)
        self.folder = Path(tempfile.mkdtemp(prefix='do-math-fetch-'))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def fetched(self, papers, request, arguments=()):
        """Run the script with `arguments` on a manifest of these papers, each (key, SHA-256), with `request` answering
        for arXiv.

        The papers have the arXiv identifiers 0001.00001v1, 0001.00002v1 and so on. Returns the exit code and
        the lines the script printed."""
        (self.folder / 'manifest.json').write_text(json.dumps(
            [{'key': key, 'arxiv': f'0001.0000{number}v1', 'sha256': digest}
             for number, (key, digest) in enumerate(papers, 1)]), encoding='utf-8')
        with patch.object(self.fetch, 'HERE', str(self.folder)), patch.object(self.fetch, '_request', side_effect=request), \
                patch('builtins.print') as shown:
            code = self.fetch.main(list(arguments))
        return code, [str(call.args[0]) for call in shown.call_args_list]

    def test_a_failed_replacement_keeps_the_previous_reading_copy(self):
        source = b'\\documentclass{amsart}\n\\begin{document}\nA paper.\n\\end{document}\n'
        target = self.folder / 'whole.tex'
        target.write_bytes(b'An earlier copy.')
        with patch.object(self.fetch.os, 'replace', side_effect=PermissionError('busy')) as replace:
            code, said = self.fetched([('whole', hashlib.sha256(source).hexdigest())], lambda url: source)
        replace.assert_called_once()
        self.assertEqual(Path(replace.call_args.args[1]), target)
        self.assertIn('whole: FAILED, could not save the reading copy: busy', said)
        self.assertEqual(code, 1)
        self.assertIn('Failed entries (1): whole', said)
        self.assertEqual(target.read_bytes(), b'An earlier copy.')
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ['manifest.json', 'whole.tex'])

    def test_a_download_that_was_cut_short_fails_its_paper_and_the_other_papers_are_fetched(self):
        import gzip
        import http.client
        import io
        import tarfile
        source = b'\\documentclass{amsart}\n\\begin{document}\n\\maketitle\nA paper.\n\\end{document}\n'
        digest = hashlib.sha256(source).hexdigest()
        packed = gzip.compress(source)
        # An archive that is not compressed, with the source as its one member.
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode='w') as tar:
            member = tarfile.TarInfo('main.tex')
            member.size = len(source)
            tar.addfile(member, io.BytesIO(source))

        def request(url):
            # The first paper's connection ends inside the body at both hosts, the second paper's body arrives without
            # its end, and the third paper's archive ends inside its member, behind a header that is whole. The
            # fourth paper's connection ends inside the body at the first host only, and the second host answers.
            if url.endswith('0001.00001v1') or url == self.fetch.HOSTS[0] + '0001.00004v1':
                raise http.client.IncompleteRead(b'')
            if url.endswith('0001.00003v1'):
                return archive.getvalue()[:520]
            return packed[:-12] if url.endswith('0001.00002v1') else packed

        code, said = self.fetched([(key, digest) for key in ('broken', 'cut', 'short', 'whole')], request)
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith('broken: FAILED, download failed') for line in said), said)
        self.assertTrue(any(line.startswith('cut: FAILED, the e-print is not a complete gzip file') for line in said), said)
        self.assertTrue(any(line.startswith('short: FAILED, the e-print is not a complete tar archive') for line in said), said)
        self.assertEqual(said[-1], 'Failed entries (3): broken, cut, short')
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ['manifest.json', 'whole.tex'])
        self.assertEqual((self.folder / 'whole.tex').read_bytes(), source)

    def test_the_files_of_a_source_are_joined_as_the_script_says_and_written_only_with_the_digest_of_the_manifest(self):
        import io
        import tarfile
        # The main file has a comment line, a comment behind text, a comment environment, a file that it inputs and
        # a bibliography whose .bbl the archive holds, and it goes on behind the end of the document.
        files = {'main.tex': '% A comment line.\n\\documentclass{amsart}\n\\begin{document}\n\\maketitle\n\\input{part}\n'
                             'Kept. % behind text\n\\begin{comment}\nLeft out.\n\\end{comment}\n\\bibliography{refs}\n'
                             '\\end{document}\nBehind the end.\n',
                 'part.tex': 'A part.\n', 'main.bbl': '\\begin{thebibliography}{1}\n\\end{thebibliography}\n'}
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode='w') as tar:
            for name, text in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(text)
                tar.addfile(member, io.BytesIO(text.encode('ascii')))
        joined = (b'\\documentclass{amsart}\n\\begin{document}\n\\maketitle\nA part.\nKept. % behind text\n'
                  b'\\begin{thebibliography}{1}\n\\end{thebibliography}\n\\end{document}\n')
        self.assertEqual(self.fetch.build(archive.getvalue()), joined)
        # The same source answers for two papers. The file of the one for which the manifest records another
        # digest is not written.
        digest = hashlib.sha256(joined).hexdigest()
        code, said = self.fetched([('joined', digest), ('other', '0' * 64)], lambda url: archive.getvalue())
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith(f'other: FAILED, rebuilt file has SHA-256 {digest}. The manifest records')
                            for line in said), said)
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ['joined.tex', 'manifest.json'])
        self.assertEqual((self.folder / 'joined.tex').read_bytes(), joined)
        # A paper that is there as the manifest records it is not fetched again, and one that is there and differs is.
        (self.folder / 'other.tex').write_bytes(joined + b'An edit.\n')
        asked = []
        code, said = self.fetched([('joined', digest), ('other', digest)], lambda url: asked.append(url) or archive.getvalue())
        self.assertEqual((code, asked), (0, [self.fetch.HOSTS[0] + '0001.00002v1']))
        self.assertEqual(said[0], 'joined: local copy matches the manifest')
        self.assertEqual((self.folder / 'other.tex').read_bytes(), joined)
        # With --only the script fetches the papers that are named and no other, and with --to it writes them into
        # another folder. A key that the manifest does not have fails the run.
        asked = []
        code, said = self.fetched([('joined', digest), ('other', '0' * 64)], lambda url: asked.append(url) or archive.getvalue(),
                                  ['--only', 'joined', '--only', 'absent', '--to', str(self.folder / 'elsewhere')])
        self.assertEqual((code, asked), (1, [self.fetch.HOSTS[0] + '0001.00001v1']))
        self.assertEqual((said[0], said[-1]), ('absent: no such key in manifest.json',
                                               'Failed entries (1): absent'))
        self.assertEqual((self.folder / 'elsewhere' / 'joined.tex').read_bytes(), joined)

    def test_a_body_that_ends_before_the_length_its_server_gave_is_asked_for_again_after_the_wait_between_requests(self):
        source = b'\\documentclass{amsart}\n\\begin{document}\n\\maketitle\nA paper.\n\\end{document}\n'
        asked = []

        class Answer:
            """What urlopen returns: the bytes that arrived, and the length that the server gave for the whole body."""
            headers = {'Content-Length': str(len(source))}

            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *raised):
                return False

            def read(self, amount):
                return self.body[:amount]

        def urlopen(request, timeout):
            # The connection of the first request ends inside the body. urllib hands over what arrived and raises
            # nothing, so the script sees by the length that the body is not whole. The second request brings all of it.
            asked.append(request.full_url)
            return Answer(source[:20] if len(asked) == 1 else source)

        # The clock stands still unless the script sleeps, so the second request comes when no time has passed
        # since the first, and the script waits the whole interval that it keeps between two requests to arXiv.
        clock, slept = [1000.0], []

        def sleep(seconds):
            slept.append(seconds)
            clock[0] += seconds

        with patch.object(self.fetch.time, 'time', side_effect=lambda: clock[0]), \
                patch.object(self.fetch.time, 'sleep', side_effect=sleep), \
                patch.object(self.fetch.urllib.request, 'urlopen', side_effect=urlopen):
            self.assertEqual(self.fetch.download('0001.00001v1'), source)
        self.assertEqual(asked, [self.fetch.HOSTS[0] + '0001.00001v1'] * 2)
        self.assertEqual(slept, [self.fetch.WAIT_SECONDS])


class MethodTests(unittest.TestCase):
    """The titles by which the prompts and the method document name sections of the method document."""

    def test_a_section_of_the_method_that_a_prompt_or_the_method_names_is_a_heading_of_the_method(self):
        # A writer looking for the section "Writing a section or abstract in LaTeX" needs
        # that exact heading in the method. Check every section named this way in the
        # prompts and in the method itself. A missing heading need not stop a run.
        method = paper.read_file(paper.METHOD)
        headings = {line[3:] for line in method.splitlines() if line.startswith('## ')}
        # A function of the script writes some of what a session is told: the reasons with which a plan or a part
        # goes back, and the note on a main result that was chosen. So the texts are all those of the script's
        # source, less the description at its head, which names a section of the operator's manual.
        source = ast.parse(paper.read_file(paper.__file__))
        texts = [(f'paper.py, line {node.lineno}', node.value) for statement in source.body[1:]
                 for node in ast.walk(statement) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        named = {(name, title) for name, text in [*texts, ('paper-method.md', method)]
                 for title in re.findall(r'\bsections? "([^"{}]+)"', text)}
        self.assertEqual(sorted(item for item in named if item[1] not in headings), [])
        # The script and the method do name sections in this form, so the comparison above is made on something.
        # The second title is named by functions alone: by the checks of the plan and of the manuscript.
        of_script = {title for name, title in named if name != 'paper-method.md'}
        self.assertIn('Writing a section or abstract in LaTeX', of_script)
        self.assertIn('Presenting the mathematics without the software', of_script)
        self.assertIn(('paper-method.md', 'The reader'), named)


class LikenessShapeTests(unittest.TestCase):
    """A report of a reading beside papers is checked for its shape, and for nothing that carries meaning."""

    def problems(self, report):
        return ' | '.join(paper.check_likeness(report))

    def test_the_shape_of_a_report_is_checked_and_its_quotations_are_not_looked_up(self):
        self.assertEqual(self.problems(LIKE), '')
        self.assertEqual(self.problems(departed('The abstract says more than theirs.')), '')
        self.assertEqual(self.problems({**LIKE, 'departures': [departure('An outline is missing.', quote='')]}), '')
        # A quotation that stands nowhere, a short one, evidence from one paper or from none: the readings judge these.
        loose = departure('Loose.', keys=('omega',), quote='Nowhere in the manuscript.')
        loose['evidence'][0]['quote'] = 'short'
        self.assertEqual(self.problems({**LIKE, 'departures': [loose, {**departure('No evidence.'), 'evidence': []}]}), '')
        # The shape.
        self.assertIn('"likeness" must be a nonempty string', self.problems({**LIKE, 'likeness': ' '}))
        self.assertIn('"departures" must be an array', self.problems({'likeness': 'Alike.'}))
        self.assertIn('departure 1 is not an object', self.problems({**LIKE, 'departures': ['a place']}))
        self.assertIn('departure 2: "where" must be a nonempty string',
                      self.problems({**LIKE, 'departures': [departure('Fine.'), {**departure('No place.'), 'where': ''}]}))
        self.assertIn('departure 1: "difference" must be a nonempty string', self.problems(departed('')))
        self.assertIn('departure 1: "quote" must be a string',
                      self.problems({**LIKE, 'departures': [{**departure('No quote.'), 'quote': None}]}))
        self.assertIn('departure 1: "evidence" must be an array of objects with string fields "exemplar" and "quote".',
                      self.problems({**LIKE, 'departures': [{**departure('Bare.'), 'evidence': [{'exemplar': 'theta'}]}]}))
        self.assertIn('"evidence" must be an array of objects',
                      self.problems({**LIKE, 'departures': [{**departure('Text.'), 'evidence': 'theta and kappa'}]}))


class RunTests(PaperCase):
    def assert_production_guidance(self, delivered):
        self.assertIn('Leave out accounts of alternative approaches, whether they succeeded or were abandoned.', delivered)
        self.assertIn('explain what you compute, how you obtain the result and why it suffices.', delivered)
        self.assertIn('Do not name or describe the software used to compute or verify results or say where '
                      'the software or its output is kept.', delivered)

    def test_one_command_leaves_the_paper_and_what_stands_beside_it(self):
        # The test instance sends every role to the common list; review gets its own list, as in the default settings.
        self.configure(roles={'review': [{'model': 'claude/opus', 'effort': 'high'}]})
        script = good()
        wrong = copy.deepcopy(PLAN)
        wrong['others'].pop()
        wrong['exemplars'] = CHOSEN[:5] + ['alpha']
        script['plan'].insert(0, {'output/plan.json': json.dumps(wrong), 'output/study.md': STUDY})
        # The comparison of one section finds that the words and the Lean statement of an element disagree.
        disagreement = 'The record states the inequality for n >= 1; the Lean statement holds for every n.'
        script['compare:tools'] = [{'output/comparison.json': json.dumps([{**SAME[1], 'record_disagreement': disagreement},
                                                                          SAME[2]])}]
        write_json(self.scenario / 'script.json', script)
        code, said = self.said(['--parallel', '1', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('paper.pdf', said)
        for name in ('paper.tex', 'references.bib', 'paper.pdf', 'plan.json', 'correspondence.json', 'log.json',
                     'materials.md'):
            self.assertTrue((self.out / name).is_file(), name)
        self.assertEqual(read_json(self.out / 'plan.json'), PLAN)
        self.assertEqual((self.out / 'references.bib').read_text(encoding='utf-8'), BIBLIOGRAPHY)
        # One session at a time, each in its own folder, in the order of the work; none receives literature tools.
        calls = self.calls()
        self.assertEqual([(c['kind'], c['section']) for c in calls],
                         [('plan', None), ('plan', None), ('write', 'intro'), ('write', 'tools'), ('write', 'proof'),
                          ('read', None), ('likeness', None), ('likeness', None), *COMPARED, *COVERED])
        self.assertEqual([c['folder'] for c in calls], ['01-plan', '02-plan', '03-write-intro', '04-write-tools',
                                                        '05-write-proof', '06-read', '07-likeness', '08-likeness',
                                                        '09-compare-intro', '10-compare-tools', '11-cover-intro',
                                                        '12-cover-tools'])
        self.assertEqual(self.servers, [{}] * 12)
        # Each was launched without the tools by which a session of the Claude CLI arranges to be called again later.
        self.assertEqual(self.options, [{'withheld': ('ScheduleWakeup', 'CronCreate', 'CronDelete', 'CronList', 'Monitor')}] * 12)
        # The plan the script could not carry out went back with the reasons, to a new session.
        self.assertIn('the plan omits these elements: Small.expand', calls[1]['prompt'])
        self.assertIn('"exemplars" names a paper more than once: alpha', calls[1]['prompt'])
        self.assertIn('previous-output/plan.json', calls[1]['given'])
        self.assertEqual(self.events('check')[0]['check'], 'output of the plan session')
        # The collection was used as it stands; the planning session had all of it and chose from it.
        self.assertEqual(self.events('collection')[0]['fetched'], None)
        self.assertEqual(sorted(self.given(calls[0])), sorted(KEYS))
        self.assertIn('exemplars.md', calls[0]['given'])
        self.assertNotIn('study.md', calls[0]['given'])
        # It plans from the digest of the materials and has the record of every element as a file of its own;
        # the materials as one text are kept beside the paper and given to no session.
        self.assertTrue({'materials-digest.md', *RECORD_FILES[3:]} <= set(calls[0]['given']))
        for call in calls:
            self.assertNotIn('materials.md', call['given'])
        self.assertEqual(self.events('plan')[0]['papers'], {s['id']: s['exemplars'] for s in PLAN['sections']})
        self.assertIn('"exemplars" gives the 6 distinct keys chosen for this article', calls[0]['prompt'])
        self.assertIn('output/study.md', calls[0]['prompt'])
        # Only a draft planner is asked to request searches for sources.
        self.assertNotIn('"citations"', calls[0]['prompt'])
        self.assertEqual(self.events('plan')[0]['exemplars'], CHOSEN)
        # The planning session's account of the papers is kept beside the paper.
        self.assertEqual((self.out / 'study.md').read_text(encoding='utf-8'), STUDY)
        # A writing session has the method, the brief of its section, the records, the plan, the parts that were
        # finished when it started, the planning session's account of the chosen papers and the two papers the
        # plan names for its section; it leaves no account of its own.
        self.assertEqual(calls[3]['given'], sorted(
            ['brief.md', 'paper-method.md', 'parts/abstract.tex', 'parts/intro.tex', 'plan.json', 'prompt.txt',
             'session.json', 'study.md', 'exemplars/gamma.tex', 'exemplars/delta.tex']
            + RECORD_FILES))
        self.assertEqual([self.given(call) for call in calls[2:5]], [['alpha', 'beta'], ['delta', 'gamma'], ['epsilon', 'zeta']])
        self.assertNotIn('parts/abstract.tex', calls[2]['given'])
        self.assertEqual((self.out / 'sessions' / '04-write-tools' / 'study.md').read_text(encoding='utf-8'), STUDY)
        self.assertNotIn('output/study', calls[3]['prompt'])
        # Planners and writers get the title and the method from The reader up to the checking sections.
        # They do not get the operator's confirmation page or instructions for the later readings.
        whole = paper.read_file(paper.METHOD)
        cut = whole.index('\n## Comparing the manuscript with published articles\n') + 1
        later = [line[3:] for line in whole[cut:].splitlines() if line.startswith('## ')]
        self.assertEqual(later, ['Comparing the manuscript with published articles', 'What each session works from',
                                 'What is checked after writing'])
        start = whole.index('\n## The reader\n') + 1
        self.assertEqual([title for title in later if title in whole[start:cut]], [])
        for call in (calls[0], calls[3]):
            delivered = (self.folder(call) / 'paper-method.md').read_text(encoding='utf-8')
            self.assertEqual(delivered.splitlines()[0], whole.splitlines()[0])
            self.assertNotIn('## What you are confirming', delivered)
            self.assert_production_guidance(delivered)
            self.assertEqual(delivered[delivered.index('## The reader\n'):].strip(), whole[start:cut].strip())
        # Two readings beside papers the plan did not choose, each with papers of its own, found nothing.
        likeness = self.calls('likeness')
        for call, keys in zip(likeness, (FIRST_FOUR, NEXT_FOUR)):
            self.assertEqual(call['given'], sorted(['paper.tex', 'prompt.txt', 'references.bib', 'session.json']
                                                   + [f'exemplars/{key}.tex' for key in keys]))
            self.assertIn(', '.join(f'`exemplars/{key}.tex`' for key in keys), call['prompt'])
            self.assertIn(paper.method_part('Comparing the manuscript with published articles'), call['prompt'])
            for word in ('materials', 'Small.', 'plan.json'):
                self.assertNotIn(word, call['prompt'])
        self.assertEqual([(e['round'], e['exemplars'], e['likeness'], e['departures']) for e in self.events('likeness')],
                         [(1, FIRST_FOUR, LIKE['likeness'], []), (2, NEXT_FOUR, LIKE['likeness'], [])])
        # What the plan puts into a section is in the brief of the section.
        tools, proof = ((self.folder(call) / 'brief.md').read_text(encoding='utf-8') for call in calls[3:5])
        self.assertIn('State `Small.sq_step` as lemma `lem:square`. Give the proof immediately afterwards.', tools)
        self.assertIn('absorbed into lemma `lem:increasing`: `Small.oddSum_succ`', tools)
        self.assertIn('cited in the running text: `Small.expand`', tools)
        self.assertIn('proved here: theorem `thm:main` (`Small.root`), stated in section `intro`', proof)
        self.assertEqual(tools, paper.render_brief(self.materials(), PLAN, PLAN['sections'][1]))
        self.assertIn('output/abstract.tex', calls[2]['prompt'])
        # The reader has the manuscript and the method's description of the reader, and nothing else.
        self.assertEqual(calls[5]['given'], ['paper.tex', 'prompt.txt', 'references.bib', 'session.json'])
        self.assertIn(paper.method_part('The reader'), calls[5]['prompt'])
        for word in ('canon', 'materials', 'Small.'):
            self.assertNotIn(word, calls[5]['prompt'])
        # The correspondence is beside the paper and not in it.
        rows = read_json(self.out / 'correspondence.json')
        self.assertEqual([(r['number'], r['label'], r['element'], r['comparison']['verdict']) for r in rows['statements']],
                         [('Theorem 1.1', 'thm:main', 'Small.root', 'same'), ('Lemma 2.1', 'lem:increasing', 'Small.oddSum_mono', 'same'),
                          ('Lemma 2.2', 'lem:square', 'Small.sq_step', 'same')])
        # The manuscript is not repaired for a disagreement inside a record; the correspondence file and the log carry it.
        self.assertIn('"record_disagreement"', calls[8]['prompt'])
        self.assertEqual([r['comparison']['record_disagreement'] for r in rows['statements']], ['', disagreement, ''])
        self.assertEqual(self.events('comparison')[0]['record_disagreements'],
                         [{'label': 'lem:increasing', 'record_disagreement': disagreement}])
        self.assertIn('n^2', rows['statements'][0]['record_statement'])
        self.assertEqual(rows['statements'][0]['paper_statement'], 'For every natural number $n$, we have $S_n = n^2$.')
        self.assertEqual({o['element']: o['treatment'] for o in rows['others']}['Small.oddSum_mono_weak'], 'not_stated')
        self.assertEqual(self.events('materials')[0]['warnings'], [])
        # The correspondence file gives the Lean statement of every numbered statement.
        self.assertEqual(rows['statements'][2]['lean_statement'],
                         'Small.sq_step (k : Nat) : k * k + (2 * k + 1) = (k + 1) * (k + 1)')
        self.assertIn('statements.json', calls[8]['given'])
        self.assert_event_fields('end', 0, status='complete', open=[])
        self.assertEqual(len(self.events('session')), 12)
        # Planning and writing use the first common model; the readings and the comparisons the first model of review.
        chosen = set()
        for call in calls:
            session = read_json(self.folder(call) / 'session.json')
            chosen.add((call['kind'], (session['model'], session['effort'])))
        self.assertEqual(chosen, {('plan', ('codex/gpt-6.1-sol', 'xhigh')), ('write', ('codex/gpt-6.1-sol', 'xhigh')),
                                  ('read', ('claude/opus', 'high')), ('likeness', ('claude/opus', 'high')),
                                  ('compare', ('claude/opus', 'high')), ('cover', ('claude/opus', 'high'))})

    def test_a_model_and_an_effort_given_on_the_command_line_are_those_of_the_sessions(self):
        # The settings give the review role a model of its own, with which a run reads and compares by default.
        self.configure(roles={'review': [{'model': 'claude/opus', 'effort': 'high'}]})
        first = read_json(self.instance / 'settings.json')['models'][0]
        # An effort alone is that of planning, writing and repair; the readings and the comparisons keep their own.
        run = paper.Paper(self.instance, self.out, TEX, {'model': None, 'effort': 'low'})
        self.assertEqual((run.writer, run.assessor),
                         ({'model': first['model'], 'effort': 'low'}, {'model': 'claude/opus', 'effort': 'high'}))
        # A model is that of every session, the readings and the comparisons included, with the effort given beside
        # it, or without one with the effort of the first common model.
        run = paper.Paper(self.instance, self.out, TEX, {'model': 'claude/sonnet', 'effort': 'low'})
        self.assertEqual((run.writer, run.assessor), ({'model': 'claude/sonnet', 'effort': 'low'},) * 2)
        run = paper.Paper(self.instance, self.out, TEX, {'model': 'claude/sonnet', 'effort': None})
        self.assertEqual((run.writer, run.assessor), ({'model': 'claude/sonnet', 'effort': first['effort']},) * 2)
        # The command line hands both options to the run: the planning sessions of a run that stops there carry them.
        script = good()
        script['plan'] = [{}]  # the planning session leaves nothing
        write_json(self.scenario / 'script.json', script)
        self.assertEqual(self.said(['--model', 'claude/sonnet', '--effort', 'low', '--tex', *TEX])[0], 1)
        sessions = [read_json(self.folder(call) / 'session.json') for call in self.calls()]
        self.assertEqual([(s['kind'], s['model'], s['effort']) for s in sessions],
                         [('plan', 'claude/sonnet', 'low')] * paper.PLAN_ATTEMPTS)

    def test_a_compile_error_goes_to_a_repair_session_and_the_manuscript_is_typeset_again(self):
        script = good()
        broken = PROOF + '\\undefinedmacro\n'
        script['write:proof'] = [{'output/proof.tex': broken}]
        # The first repair writes the part as it was, in the way a program on Windows may write a file: with a byte
        # order mark at its head and CRLF line ends. A part is read without them, so that session changed nothing, and
        # the one that follows it is told so.
        script['repair:typeset'] = [{'output/proof.tex': '\ufeff' + broken.replace('\n', '\r\n')}, {'output/proof.tex': PROOF}]
        self.assertEqual(self.run_paper(script), 0)
        repair = self.calls('repair')
        self.assertEqual([c['section'] for c in repair], ['typeset'] * 2)
        self.assertIn('no part was changed', repair[1]['prompt'])
        # The successful edit has its own log event. The final outcome has no closing pass to report.
        self.assertEqual([(e['of'], e['changed']) for e in self.events('repair')], [('typeset', ['proof'])])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], []))
        self.assertNotIn('closed', end)
        findings = read_json(self.out / 'sessions' / repair[0]['folder'] / 'findings.json')
        self.assertIn('Undefined control sequence', ' '.join(findings))
        self.assertIn('`parts/proof.tex` — lines ', repair[0]['prompt'])
        # TeX names the line at which it noticed the error, which need not be where the cause lies: the repair goes
        # to the session that may change every part. It has the manuscript, the parts, the plan and the records.
        self.assertTrue({'paper.tex', 'parts/abstract.tex', 'parts/intro.tex', 'parts/tools.tex', 'parts/proof.tex',
                         'findings.json', 'plan.json', *RECORD_FILES} <= set(repair[0]['given']))
        self.assertFalse({'materials.md', 'brief.md', 'exemplars.md'} & set(repair[0]['given']))
        # The repairer gets the same production excerpt as the writer.
        delivered = (self.folder(repair[0]) / 'paper-method.md').read_text(encoding='utf-8')
        self.assert_production_guidance(delivered)
        self.assertEqual(delivered, paper.method_before_checks())
        # It has the planning session's account of the chosen papers and the papers the plan names for the sections.
        self.assertEqual(self.given(repair[0]), sorted(CHOSEN))
        self.assertIn('study.md', repair[0]['given'])
        self.assertIn('section `tools`, `exemplars/gamma.tex` and `exemplars/delta.tex`', repair[0]['prompt'])
        self.assertIn('Read the study and both assigned articles in full for each section whose prose you rewrite.', repair[0]['prompt'])
        self.assertNotIn('output/study', repair[0]['prompt'])
        checks = [(e['check'], bool(e['problems'])) for e in self.events('check')]
        self.assertEqual(checks[:5], [('machine checks of the manuscript', False), ('typesetting', True),
                                      ('output of the repair session', True),
                                      ('machine checks of the manuscript', False), ('typesetting', False)])
        self.assertEqual((self.out / 'parts/proof.tex').read_text(encoding='utf-8'), PROOF)
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_a_wide_line_and_a_display_without_room_go_to_a_repair_session(self):
        script = good()
        # The first display stands out into the margin. TeX reports no line of the second as too wide, because it fits by
        # closing up its spaces; the typesetting that measures the displays finds it.
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\[ a = b \\] % wide\nA sentence. % nearly\n\\[ c = d \\] % tight\n'}]
        script['repair:wide'] = [{'output/proof.tex': PROOF + '\\[ a = b \\]\nA sentence. % nearly\n'
                                                              '\\begin{align*} c &= d \\end{align*}\n'}]
        self.assertEqual(self.run_paper(script), 0)
        repair = self.calls('repair')
        # Both lie in one section, so the session of that section repairs them, with the brief of the section.
        self.assertEqual([c['section'] for c in repair], ['wide-proof'])
        self.assertTrue({'brief.md', 'paper.tex', 'parts/proof.tex'} <= set(repair[0]['given']))
        self.assertFalse({'parts/tools.tex', 'parts/intro.tex'} & set(repair[0]['given']))
        self.assertEqual(self.given(repair[0]), ['epsilon', 'zeta'])
        findings = read_json(self.out / 'sessions' / repair[0]['folder'] / 'findings.json')
        self.assertEqual(len(findings), 2)  # the line that is 2.5pt too wide is left as it is
        self.assertRegex(findings[0], r'^paper\.tex, line \d+: TeX set a line 69pt wider than the text block$')
        self.assertRegex(findings[1], r'^paper\.tex, line \d+: the displayed formula that ends here is 12pt wider than the '
                                      r'room it has on its line')
        self.assertIn('stand out into the margin', repair[0]['prompt'])
        self.assertIn('closes up the spaces inside the formula', repair[0]['prompt'])
        self.assertIn('`parts/proof.tex` — lines ', repair[0]['prompt'])
        checks = [(e['check'], bool(e['problems'])) for e in self.events('check')]
        self.assertEqual(checks[:6], [('machine checks of the manuscript', False), ('typesetting', False), (paper.WIDE, True),
                                      ('machine checks of the manuscript', False), ('typesetting', False), (paper.WIDE, False)])
        self.assertEqual(self.events('end')[0]['open'], [])
        # The PDF beside the manuscript is that of the manuscript, not that of the measuring: the stand-in for TeX
        # writes the digest of its text into the PDF, and the measured text has lines that the manuscript lacks.
        pdf = (self.out / 'paper.pdf').read_bytes()
        self.assertEqual(pdf, (self.out / 'typeset' / 'paper.pdf').read_bytes())
        manuscript = (self.out / 'paper.tex').read_text(encoding='utf-8')
        digest = hashlib.sha256(manuscript.encode('utf-8')).hexdigest()
        self.assertEqual(pdf, f'%PDF-1.4 stand-in for the text {digest}\n'.encode('ascii'))
        self.assertNotEqual((self.out / 'paper.pdf').read_bytes(),
                            (self.out / 'typeset' / 'displays' / 'paper.pdf').read_bytes())
        self.assertNotIn('\\paper@equation', paper.read_file(self.out / 'typeset' / 'paper.tex'))

    def test_a_wide_line_that_stays_is_reported_and_the_paper_is_typeset_with_it(self):
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\[ a = b \\] % wide\n'}]
        script['repair:wide'] = [{'output/proof.tex': PROOF + f'\\[ a = b \\] % wide, attempt {n}\n'} for n in range(9)]
        self.assertEqual(self.run_paper(script), 2)
        self.assertEqual(len(self.calls('repair')), paper.REPAIR_ROUNDS)
        # The paper is typeset, so the reading and the comparison are made as for any other manuscript.
        self.assertEqual((len(self.calls('read')), [(c['kind'], c['section']) for c in self.calls('compare')]), (1, COMPARED))
        end = self.events('end')[0]
        self.assertEqual((end['status'], [item['check'] for item in end['open']]), ('open_findings', [paper.WIDE]))
        self.assertIn('69pt wider than the text block', end['open'][0]['problems'][0])
        self.assertTrue((self.out / 'paper.pdf').is_file())
        pdf = (self.out / 'paper.pdf').read_bytes()
        with patch('paper.shutil.which', return_value=None):
            self.assertEqual(self.run_paper(script, tex=None, open_findings='1'), 2)
        pending = self.events('end')[-1]['open']
        self.assertEqual([item['check'] for item in pending], [paper.WIDE])
        self.assertIn('not rechecked', pending[0]['problems'][0])
        self.assertIn(end['open'][0]['problems'][0], pending[0]['problems'][0])
        self.assertEqual((self.out / 'paper.pdf').read_bytes(), pdf)
        # A person takes the line up with --open-findings. It is no finding of a comparison, so no narrow repair is
        # made: the manuscript is typeset again, the line goes to the session of its section as in the run, a session
        # reads the passage that this repair changed, for no finding, and the running text of the section that
        # changed is compared with the elements once more.
        launched = len(self.calls())
        script['repair:wide'] = [{'output/proof.tex': PROOF + '\\[ a = b \\]\n'}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [], 'Read with the proof before it.')], [])}]
        self.assertEqual(self.run_paper(script, open_findings='1'), 0)
        self.assertEqual(self.kinds(launched), [('repair', 'wide-proof'), ('changes', None), *COMPARED, ('cover', 'proof'), *PLACED])
        given = read_json(self.folder(self.calls('changes')[0]) / 'changes.json')
        self.assertEqual((given['findings'], [(c['part'], c['before'], c['after'], c['findings']) for c in given['changes']]),
                         ([], [('proof', f'\\[ a = b \\] % wide, attempt {paper.REPAIR_ROUNDS - 1}', '\\[ a = b \\]', [])]))
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))

    def test_a_repair_of_a_wide_line_that_leaves_the_manuscript_failing_is_undone_and_the_run_goes_on(self):
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\[ a = b \\] % wide\n'}]
        # The repairs of the wide line use up the bound, and the last of them writes a macro that TeX does not know.
        kept = [PROOF + f'\\[ a = b \\] % wide, attempt {n}\n' for n in range(paper.REPAIR_ROUNDS - 1)]
        script['repair:wide'] = [{'output/proof.tex': text} for text in kept + [PROOF + '\\undefinedmacro\n']]
        self.assertEqual(self.run_paper(script), 2)
        self.assertEqual([c['section'] for c in self.calls('repair')], ['wide-proof'] * paper.REPAIR_ROUNDS)
        # The part is put back as it was typeset before the last repair, and the paper is typeset with the wide line.
        self.assertEqual([e['parts'] for e in self.events('repair undone')], [['proof']])
        self.assertEqual(self.part('proof'), kept[-1])
        end = self.events('end')[0]
        self.assertEqual((end['status'], [(item['check'], item['after_repairs']) for item in end['open']]),
                         ('open_findings', [(paper.WIDE, paper.REPAIR_ROUNDS)]))
        self.assertTrue((self.out / 'paper.pdf').is_file())
        # The readings and the comparison are made as for any other manuscript that was typeset.
        self.assertEqual((len(self.calls('read')), [(c['kind'], c['section']) for c in self.calls('compare')]), (1, COMPARED))

    def test_a_wide_line_outside_every_part_is_reported_and_goes_to_no_repair_session(self):
        # The heading of a section is the plan's, and a repair keeps the plan: no session can make this line fit.
        plan = copy.deepcopy(PLAN)
        plan['sections'][1]['title'] = 'Preliminaries % wide'
        script = good()
        script['plan'] = [{'output/plan.json': json.dumps(plan), 'output/study.md': STUDY}]
        # Keeping the abstract after a reading must not restart typesetting for the same wide heading.
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))},
                              {'output/likeness.json': json.dumps(LIKE)}]
        script['repair:likeness'] = [{'output/response.json': answered('The abstract needs the hypothesis.', 'kept')}]
        self.assertEqual(self.run_paper(script), 2)
        self.assertEqual([call['section'] for call in self.calls('repair')], ['likeness'])
        self.assertEqual(sum(event['check'] == paper.TYPESETTING for event in self.events('check')), 1)
        end = self.events('end')[0]
        self.assertEqual((end['status'], [(item['check'], item['after_repairs']) for item in end['open']]),
                         ('open_findings', [(paper.WIDE, 0)]))
        self.assertRegex(end['open'][0]['problems'][0], r'^paper\.tex, line \d+: TeX set a line 69pt wider than the text block$')
        # The paper is typeset with the line, and the stages after the settling are made as for any other manuscript.
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assertEqual((len(self.calls('read')), [(c['kind'], c['section']) for c in self.calls('compare')]), (1, COMPARED))
        # A caller with nobody to ask closes what the run left open. No session can make this line fit, so the pass
        # launches none: the line is listed among what was closed, and the run ends with nothing open.
        launched = len(self.calls())
        self.assertEqual(self.close(good()), 0)
        closing = self.events('end')[-1]
        self.assertEqual((closing['status'], closing['open'], closing['closed']),
                         ('complete', [], [{'kind': 'wide', 'problem': end['open'][0]['problems'][0]}]))
        self.assertEqual(len(self.calls()), launched)

    def test_repairs_are_bounded_and_what_stays_open_is_reported(self):
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\undefinedmacro\n'}]
        script['repair:typeset'] = [{'output/proof.tex': PROOF + f'\\undefinedmacro % attempt {n}\n'} for n in range(9)]
        with patch.object(paper, 'print', create=True) as shown:
            self.assertEqual(self.run_paper(script), 2)
        shown.assert_any_call('The writing run failed machine checks or typesetting. '
                              '--resume retries with the saved plan and materials.')
        self.assertEqual(len(self.calls('repair')), 3)  # One session per round, up to three rounds.
        self.assertEqual(self.calls('read') + self.calls('compare'), [])
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open'][0]['check'], end['open'][0]['after_repairs']),
                         ('open_findings', 'typesetting', paper.REPAIR_ROUNDS))
        self.assertTrue((self.out / 'paper.tex').is_file())
        self.assertFalse((self.out / 'paper.pdf').exists())
        # The writing run left typesetting open, so no pass over a finished manuscript takes it up.
        with self.assertRaisesRegex(paper.Stop, r'--typeset-only requires the writing run in .* to end without '
                                                r'leaving machine checks or typesetting open\.'):
            self.run_paper(script, only=True)
        with self.assertRaisesRegex(paper.Stop, r'The writing run in .* failed machine checks or typesetting\. '
                                                r'--resume retries with the saved plan and materials\.'):
            self.run_paper(script, open_findings='all')
        # The run itself is continued: the manuscript is settled anew, with the repairs of one settling, and the
        # stages that the run had not reached are made.
        launched = len(self.calls())
        again = good()
        again['repair:typeset'] = [{'output/proof.tex': PROOF}]
        self.assertEqual(self.run_paper(again, resume=True), 0)
        self.assertEqual(self.kinds(launched), [('repair', 'typeset'), ('read', None), ('likeness', None),
                                                ('likeness', None), *COMPARED, *COVERED, *PLACED])
        self.assertEqual([event['status'] for event in self.events('end')], ['open_findings', 'complete'])
        self.assertTrue((self.out / 'paper.pdf').is_file())
        # The end of the run that wrote the manuscript is now the second one, so the passes over a finished
        # manuscript take it up.
        log = read_json(self.out / 'log.json')
        self.assertIs(paper.written_end(log), log[-1])
        self.assertEqual(self.run_paper(good(), only=True), 0)
        with self.assertRaisesRegex(paper.Stop, 'There is nothing to resume'):
            self.run_paper(good(), resume=True)

    def test_a_repair_session_that_keeps_every_part_is_accepted_and_the_problem_is_reported_with_its_reason(self):
        # The cause of a problem can lie outside the parts, as in the bibliography, which the command supplies. The
        # session then keeps the parts and says why. It is not sent back for that, and no further repair is asked
        # for on the manuscript that was checked: the problem is reported with the reason. A session that changes a
        # part returns the part alone, as the scripts of the other tests do.
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\undefinedmacro\n'}]
        script['repair:typeset'] = [{'@answers': 'kept'}]
        self.assertEqual(self.run_paper(script), 2)
        repair, = self.calls('repair')
        self.assertIn('The command supplies the title and bibliography separately.', repair['prompt'])
        for task in (paper.SECTION_KINDS['machine'], paper.WHOLE_KINDS['machine']):
            self.assertNotIn('leave the parts unchanged', task)
        self.assertIn('If you leave every part unchanged, write `output/response.json` to say why.', repair['prompt'])
        self.assertNotIn('Also write `output/response.json`.', repair['prompt'])
        findings = read_json(self.folder(repair) / 'findings.json')
        event, = self.events('repair')
        self.assertEqual((event['of'], event['changed'], [(a['finding'], a['action']) for a in event['response']]),
                         ('typeset', [], [(number, 'kept') for number in range(1, len(findings) + 1)]))
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open'][0]['check'], end['open'][0]['after_repairs']),
                         ('open_findings', paper.TYPESETTING, 1))
        self.assertEqual(end['open'][0]['problems'],
                         [f'{problem} (the editor left the parts unchanged: kept {number})'
                          for number, problem in enumerate(findings, 1)])
        self.assertEqual(self.part('proof'), PROOF + '\\undefinedmacro\n')
        # A line that is too wide and that its session keeps stays in the paper, and the run goes on with it.
        self.out = self.root / 'paper-wide'
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\[ a = b \\] % wide\n'}]
        script['repair:wide'] = [{'@answers': 'kept'}]
        launched = len(self.calls())
        self.assertEqual(self.run_paper(script), 2)
        self.assertEqual([c['section'] for c in self.calls('repair')[1:]], ['wide-proof'])
        prompt = self.calls('repair')[1]['prompt']
        self.assertIn('If you leave every part unchanged, write `output/response.json` to say why.', prompt)
        self.assertIn('Give an array with one object for each assigned finding in order. '
                      'Number the findings from 1 within this assignment.', prompt)
        self.assertNotIn('The command records each reason with its problem.', prompt)
        self.assertNotIn('If no such change removes', prompt)
        self.assertNotIn('A line that stays is printed as it is.', prompt)
        end = self.events('end')[0]
        self.assertEqual((end['status'], [(item['check'], item['after_repairs']) for item in end['open']]),
                         ('open_findings', [(paper.WIDE, 1)]))
        self.assertRegex(end['open'][0]['problems'][0], r'^paper\.tex, line \d+: TeX set a line 69pt wider than the text '
                                                        r'block \(the editor left the parts unchanged: kept 1\)$')
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assertFalse((self.out / 'typeset' / 'parts').exists())
        self.assertEqual([kind for kind, _ in self.kinds(launched)].count('read'), 1)
        # A session that changes no part and gives no reason for each finding is sent back, whether it wrote nothing
        # or answered that it revised.
        self.out = self.root / 'paper-claimed'
        script['repair:wide-proof'] = [{}, {'@answers': 'revised'}]
        with self.assertRaisesRegex(paper.Stop, r'No usable output for repair \(wide-proof\) after 2 attempts'):
            self.run_paper(script)
        first, second = self.calls('repair')[2:]
        rejected = ('In the previous submission no part was changed and `output/response.json` did not match the '
                    'required format (expected 1 response).')
        self.assertIn(rejected, second['prompt'])
        self.assertNotIn(rejected, first['prompt'])
        self.assertEqual(rejected, self.events('check')[-1]['problems'][0])

    def test_two_problems_with_one_text_are_each_reported_with_the_reason_given_for_it(self):
        # TeX writes an error to its log and to the console, and the command reads both, so one error makes two
        # problems with the same text. The session answers each under its number, and each keeps its own answer.
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\loggedmacro\n'}]
        script['repair:typeset'] = [{'@answers': 'kept'}]
        self.assertEqual(self.run_paper(script), 2)
        repair, = self.calls('repair')
        findings = read_json(self.folder(repair) / 'findings.json')
        self.assertEqual(len(findings), 3)
        self.assertEqual(findings[1], findings[2])
        end = self.events('end')[0]
        self.assertEqual(end['open'][0]['problems'],
                         [f'{problem} (the editor left the parts unchanged: kept {number})'
                          for number, problem in enumerate(findings, 1)])

    def test_a_repair_after_a_reading_that_leaves_the_manuscript_failing_is_put_back_and_the_run_goes_on(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps(FOUND)}]
        # The repair of what the reader found writes a macro that TeX does not know, and the repairs of the
        # typesetting leave it there.
        script['repair:reading'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', 'Expand. \\undefinedmacro'),
                                     'output/response.json': answered('The expansion is written out.')}]
        script['repair:typeset'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.',
                                                                       f'Expand. \\undefinedmacro % attempt {n}')}
                                    for n in range(9)]
        script['resolve'] = keeps(1)
        self.assertEqual(self.run_paper(script), 0)
        # The manuscript passed its checks before the repair, so the parts are put back as they stood then. The same
        # text would go to the next reader, so the readings end, and the run goes on with the stages that follow.
        self.assertEqual(self.kinds(4), [('read', None), ('repair', 'reading')] + [('repair', 'typeset')] * paper.REPAIR_ROUNDS
                         + [('likeness', None)] * paper.LIKENESS_CLEAN + COMPARED + [('resolve', None)] + COVERED)
        undone, = self.events('repair undone')
        self.assertEqual((undone['parts'], undone['check']), (['tools'], paper.TYPESETTING))
        self.assertIn('Undefined control sequence', ' '.join(undone['problems']))
        self.assertEqual(self.part('tools'), TOOLS)
        self.assertFalse((self.out / 'typeset' / 'parts').exists())
        # What the reader found stays open with the reason, and goes to the session that resolves such findings.
        given = read_json(self.folder(self.calls('resolve')[0]) / 'findings.json')['findings']
        reason = given[0]['reported']['open_because']
        self.assertTrue(reason.startswith(paper.FAILING), reason)
        self.assertIn('Undefined control sequence', reason)
        self.assertEqual({key: given[0]['reported'][key] for key in FOUND['findings'][0]}, FOUND['findings'][0])
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open'], [(item['check'], item['reason']) for item in end['kept']]),
                         ('complete', [], [(paper.READING, 'kept 1')]))
        state = read_json(self.out / 'state.json')
        self.assertEqual((set(state['done'].values()), state['rewritten']), ({True}, False))
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assert_standard_comparisons()

    def test_a_repair_after_a_comparison_that_leaves_the_manuscript_failing_is_put_back_and_the_difference_stays_open(self):
        # A statement that differs from its element is repaired, and the repair writes a macro that TeX does not know.
        differs = [dict(row) for row in SAME]
        differs[2].update(verdict='differs', difference='The manuscript has k^2 + 2k = (k + 1)^2.')
        script = good()
        script['compare:tools'] = [{'output/comparison.json': json.dumps(differs[1:])}]
        script['repair:comparison'] = [{'output/tools.tex': TOOLS.replace('k^2 + (2k + 1)', 'k^2 + (2k + 1) \\undefinedmacro'),
                                        'output/response.json': answered('The term is restored.')}]
        script['repair:typeset'] = [{'output/tools.tex': TOOLS.replace('k^2 + (2k + 1)', f'k^2 + (2k + 1) \\undefinedmacro % {n}')}
                                    for n in range(9)]
        self.assertEqual(self.run_paper(script), 2)
        # The parts are put back. The manuscript is the text that was compared, so it keeps its verdicts, is not
        # compared or read again, and the difference stays open with what became of its repair.
        self.assertEqual(self.part('tools'), TOOLS)
        self.assertEqual(([(c['kind'], c['section']) for c in self.calls('compare')], len(self.calls('read'))), (COMPARED, 1))
        self.assertNotIn('the command requests a fresh reading of the manuscript', self.calls('repair')[0]['prompt'])
        self.assertEqual([(e['parts'], e['check']) for e in self.events('repair undone')], [(['tools'], paper.TYPESETTING)])
        end = self.events('end')[0]
        self.assertEqual((end['status'], [(item['check'], item['after_repairs']) for item in end['open']]),
                         ('open_findings', [(paper.COMPARISON, 1)]))
        problem, = end['open'][0]['problems']
        self.assertEqual((problem['label'], problem['difference']), ('lem:square', differs[2]['difference']))
        self.assertTrue(problem['open_because'].startswith(paper.FAILING), problem['open_because'])
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([row['comparison']['verdict'] for row in rows], ['same', 'same', 'differs'])
        self.assertEqual(read_json(self.out / 'state.json')['rewritten'], False)
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_a_repair_after_a_reading_beside_papers_that_leaves_the_manuscript_failing_is_put_back_as_well(self):
        # A departure from the papers is repaired, and that repair leaves the abstract failing. The parts are put back,
        # the next readings read the text as it was, and no reading of the manuscript by itself follows: no rewriting
        # is left in it.
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says less than theirs.'))},
                              {'output/likeness.json': json.dumps(LIKE)}]
        script['repair:likeness'] = [{'output/abstract.tex': ABSTRACT + '\\undefinedmacro\n',
                                      'output/response.json': answered('The abstract says more now.')}]
        script['repair:typeset'] = [{'output/abstract.tex': ABSTRACT + f'\\undefinedmacro % {n}\n'}
                                    for n in range(9)]
        self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(self.kinds(4), [('read', None), ('likeness', None), ('repair', 'likeness')]
                         + [('repair', 'typeset')] * paper.REPAIR_ROUNDS + [('likeness', None)] * paper.LIKENESS_CLEAN
                         + COMPARED + COVERED)
        self.assertEqual(self.part('abstract'), ABSTRACT)
        self.assertEqual(len(self.events('repair undone')), 1)
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open']), ('complete', []))

    def test_the_reading_loop_is_bounded(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps(FOUND)}]
        answer = answered('The expansion is now written out.')
        script['repair:reading'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', f'Expand, version {n}.'),
                                     'output/response.json': answer} for n in range(9)]
        # What the last reading finds goes to a narrow repair, and a session reads the passage that it changed.
        script['repair:narrow'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', EXPANDED),
                                    'output/response.json': answered('The expansion is written out.')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], 'Read with the proof of Lemma 2.2.')],
                                                               [(1, True, '')])}]
        self.assertEqual(self.run_paper(script), 0)
        kinds = self.kinds(4)
        # A repair follows every reading. The one after the last reading is narrow and is followed by a reading of
        # what it changed, and by no other reading of the manuscript by itself.
        self.assertEqual(kinds, [('read', None), ('repair', 'reading')] * (paper.READING_ROUNDS - 1)
                         + [('read', None), ('repair', 'narrow-reading'), ('changes', None)]
                         + [('likeness', None)] * paper.LIKENESS_CLEAN + COMPARED + COVERED + PLACED)
        repair = self.calls('repair')[0]
        findings = read_json(self.out / 'sessions' / repair['folder'] / 'findings.json')
        self.assertEqual((findings['findings'], findings['understanding']), (FOUND['findings'], FOUND['understanding']))
        self.assertEqual(len(self.events('reading')), 3)  # Findings from the third reading go to narrow repair.
        self.assertEqual(self.events('repair')[0]['response'][0]['action'], 'revised')
        # The second reader read what the first repair left, and the last reader what the last repair left.
        readers = [(self.out / 'sessions' / call['folder'] / 'paper.tex').read_text(encoding='utf-8')
                   for call in self.calls('read')]
        self.assertIn('Expand, version 0.', readers[1])
        self.assertIn(f'Expand, version {paper.READING_ROUNDS - 2}.', readers[-1])
        # The narrow repair had the manuscript that the last reader read, and what that reader found and understood.
        narrow = self.calls('repair')[-1]
        self.assertEqual((self.folder(narrow) / 'paper.tex').read_text(encoding='utf-8'), readers[-1])
        self.assertEqual(read_json(self.folder(narrow) / 'findings.json'), FOUND)
        self.assertIn('Keep this repair narrow. Change only the passages named in the findings', narrow['prompt'])
        self.assertNotIn('Compare the reader\'s understanding with `root.md`, the outline and the records', narrow['prompt'])
        self.assertIn('Identify every passage you changed for each finding in your note.', narrow['prompt'])
        self.assertIn('For a finding about the title, keep it unchanged and explain that the plan fixes it.', narrow['prompt'])
        self.assertNotIn('Keep this repair narrow. Change only the passages named in the findings', repair['prompt'])
        # The session that reads the changes has the manuscript as the repair left it and the one passage that differs
        # from what the last reader read, with its text before and after and the place where it stands.
        reader = self.calls('changes')[0]
        self.assertEqual(reader['given'], ['changes.json', 'paper.tex', 'prompt.txt', 'references.bib', 'session.json'])
        self.assertIn(paper.method_part('The reader'), reader['prompt'])
        tex = (self.folder(reader) / 'paper.tex').read_text(encoding='utf-8')
        given = read_json(self.folder(reader) / 'changes.json')
        self.assertEqual(given['changes'], [{'change': 1, 'part': 'tools', 'lines': given['changes'][0]['lines'],
                                             'before': f'Expand, version {paper.READING_ROUNDS - 2}.', 'after': EXPANDED,
                                             'findings': [1]}])
        self.assertEqual(tex.split('\n')[int(given['changes'][0]['lines']) - 1], EXPANDED)
        self.assertEqual(given['findings'], [{'finding': 1, 'check': paper.READING, 'reported': FOUND['findings'][0],
                                              'repair': 'The expansion is written out.'}])
        # The change was found sound and to answer the finding: it stays, and nothing is left open.
        self.assertEqual((self.out / 'paper.tex').read_text(encoding='utf-8'), tex)
        last = self.events('repair')[-1]
        self.assertEqual((last['of'], last['narrow'], last['changed']), ('reading', True, ['tools']))
        self.assertEqual(self.events('changes')[0]['undone'], [])
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['narrow'], state['rewritten']), (None, False))
        self.assertFalse((self.out / 'narrow').exists())
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_without_a_tex_command_everything_else_is_done_and_the_manuscript_is_typeset_later(self):
        with patch('paper.shutil.which', return_value=None):
            self.assertEqual(self.run_paper(good(), tex=None), 3)
            with self.assertRaisesRegex(paper.Stop, 'no TeX command is available'):
                self.run_paper(good(), tex=None, only=True)
        self.assertFalse((self.out / 'paper.pdf').exists())
        self.assertFalse((self.out / 'typeset').exists())
        for name in ('paper.tex', 'references.bib', 'plan.json', 'correspondence.json', 'log.json'):
            self.assertTrue((self.out / name).is_file(), name)
        self.assertEqual([c['kind'] for c in self.calls()],
                         ['plan', 'write', 'write', 'write', 'read', 'likeness', 'likeness', 'compare', 'compare',
                          'cover', 'cover'])
        self.assertEqual((self.events('end')[0]['status'], self.events('materials')[0]['tex']), ('no_tex', None))
        self.assertEqual([e['check'] for e in self.events('check')], ['machine checks of the manuscript'])
        launched = len(self.calls())
        # Typesetting later does not use the collection: a paper missing from it is neither fetched nor missed.
        (self.exemplars / 'alpha.tex').unlink()
        self.assertEqual(self.run_paper(good(), only=True), 0)
        self.assertFalse((self.exemplars / 'runs.txt').exists())
        self.assertEqual(len(self.calls()), launched)
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assert_standard_comparisons()
        self.assertEqual([e['status'] for e in self.events('end')], ['no_tex', 'complete'])
        with self.assertRaisesRegex(paper.Stop, 'the TeX command no-such-tex-command was not found'):
            paper.tex_recipe(['no-such-tex-command'])

    def test_typesetting_later_keeps_what_stayed_open_and_needs_a_run_that_finished_its_checks(self):
        script = good()
        differs = [dict(row) for row in SAME]
        differs[2].update(verdict='differs', difference='The manuscript has k^2 + 2k = (k + 1)^2.')
        script['write:tools'] = [{'output/tools.tex': TOOLS.replace('k^2 + (2k + 1)', 'k^2 + 2k')}]
        script['compare:tools'] = [{'output/comparison.json': json.dumps(differs[1:])}]
        script['repair:comparison'] = [{'output/tools.tex': TOOLS.replace('k^2 + (2k + 1)', 'k^2 + 2k + 0'),
                                        'output/response.json': answered('A term was added.')}]
        with patch('paper.shutil.which', return_value=None):
            self.assertEqual(self.run_paper(script, tex=None), 2)
        self.assertFalse((self.out / 'paper.pdf').exists())
        # The statement still differs after the comparisons and the repair that the bound allows, and that is reported.
        self.assertEqual([(c['kind'], c['section']) for c in self.calls('compare')], COMPARED * paper.COMPARISON_ROUNDS)
        self.assertEqual(len(self.calls('repair')), paper.COMPARISON_ROUNDS - 1)
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual(rows[2]['comparison'], {'verdict': 'differs', 'difference': differs[2]['difference'],
                                                 'record_disagreement': ''})
        self.assertEqual(self.events('end')[0]['open'][0]['problems'][0]['label'], 'lem:square')
        # Typesetting does not compare again, so the difference the comparison left stays open.
        self.assertEqual(self.run_paper(script, only=True), 2)
        self.assertTrue((self.out / 'paper.pdf').is_file())
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'][0]['problems'][0]['label']), ('open_findings', 'lem:square'))
        # Machine checks left open in the writing run also rule out a separate typesetting pass.
        self.out = self.root / 'paper-unread'
        script = good()
        script['write:tools'] = [{'output/tools.tex': TOOLS + 'This is Small.oddSum_succ.\n'}]
        script['repair:machine'] = [{'output/tools.tex': TOOLS + f'This is Small.oddSum_succ, version {n}.\n'}
                                    for n in range(9)]
        readings = len(self.calls('read'))
        with patch('paper.shutil.which', return_value=None):
            self.assertEqual(self.run_paper(script, tex=None), 2)
        self.assertEqual(len(self.calls('read')), readings)
        with self.assertRaisesRegex(paper.Stop, r'--typeset-only requires the writing run in .* to end without '
                                                r'leaving machine checks or typesetting open\.'):
            self.run_paper(script, only=True)
        with self.assertRaisesRegex(paper.Stop, r'The writing run in .* failed machine checks or typesetting\. '
                                                r'--resume retries with the saved plan and materials\.'):
            self.run_paper(script, open_findings='all')

    def test_typesetting_can_fail_on_resume_after_the_readings_and_comparisons_are_done(self):
        # Stop after saving the completed stages but before recording the first end.
        with patch('paper.shutil.which', return_value=None):
            with patch.object(paper.Paper, 'finish', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                self.run_paper(good(), tex=None)
        self.assertEqual(self.events('end'), [])
        done = read_json(self.out / 'state.json')['done']
        self.assertEqual(done, {name: True for name, _ in paper.STAGES})
        failing = [sys.executable, '-c', 'print("! Emergency stop."); raise SystemExit(1)']
        script = good()
        script['repair:typeset'] = [{'@answers': 'kept'}]
        with patch.object(paper, 'print', create=True) as shown:
            self.assertEqual(self.run_paper(script, tex=failing, resume=True), 2)
        self.assertEqual(read_json(self.out / 'state.json')['done'], done)
        shown.assert_any_call('The writing run failed machine checks or typesetting. '
                              '--resume retries with the saved plan and materials.')
        with self.assertRaises(paper.Stop) as refused:
            self.run_paper(script, open_findings='all')
        self.assertEqual(str(refused.exception), f'The writing run in {self.out} failed machine checks or typesetting. '
                         '--resume retries with the saved plan and materials.')
        with self.assertRaises(paper.Stop) as refused:
            self.run_paper(script, only=True)
        self.assertEqual(str(refused.exception), f'--typeset-only requires the writing run in {self.out} to end '
                         'without leaving machine checks or typesetting open.')

    def test_a_finished_manuscript_that_a_later_typesetting_leaves_failing_is_typeset_again(self):
        self.taken_up('complete', lambda: self.assertEqual(self.run_paper(good()), 0))
        # A TeX command that fails for a reason which lies in no part, so that no repair of the manuscript removes it.
        failing = [sys.executable, '-c', 'print("! Emergency stop."); raise SystemExit(1)']
        script = good()
        script['repair:typeset'] = [{'output/tools.tex': TOOLS + f'% {n}\n'} for n in range(paper.REPAIR_ROUNDS)]
        # A caller that bounds its sessions gives the pass its gate, and the repair sessions are launched under it.
        gate = Mock(wraps=threading.BoundedSemaphore(1))
        self.assertEqual(self.run_paper(script, tex=failing, only=True, gate=gate), 2)
        self.assertEqual([item['check'] for item in self.events('end')[-1]['open']], [paper.TYPESETTING, paper.UNCOMPARED])
        self.assertTrue(gate.acquire.called)
        script['repair:typeset'] = [{'@answers': 'kept'}]
        with patch.object(paper, 'print', create=True) as shown:
            self.assertEqual(self.run_paper(script, tex=failing, only=True), 2)
        shown.assert_any_call('A later pass failed on a finished manuscript. --typeset-only repeats the checks '
                              'and typesetting with the saved plan and materials.')
        # The pass that left the manuscript failing only typeset it, and the log says so: typeset_only was tried.
        self.assertFalse(paper.typeset_untried(read_json(self.out / 'log.json')))
        # The failure was in a later pass. Even listing open findings has to wait for successful typesetting.
        retry = r'--typeset-only repeats the checks and typesetting with the saved plan and materials\.'
        with self.assertRaisesRegex(paper.Stop, r'A later pass failed machine checks or typesetting after repairs\. ' + retry):
            self.run_paper(script, resume=True)
        with self.assertRaisesRegex(paper.Stop, r'A later pass on the finished manuscript in .* failed machine '
                                                r'checks or typesetting after repairs\. ' + retry) as refused:
            self.run_paper(script, open_findings='all')
        with self.assertRaises(paper.Stop) as preview:
            paper.act_on_open(self.read_from, self.out, tex=TEX, dry=True)
        self.assertEqual(str(preview.exception), str(refused.exception))
        self.assertEqual(self.run_paper(script, only=True), 2)
        self.assertEqual([item['check'] for item in self.events('end')[-1]['open']], [paper.UNCOMPARED])
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assertEqual(self.run_paper(script, open_findings='all'), 0)
        self.assert_standard_comparisons()

    def test_a_statement_that_a_repair_changes_while_typesetting_later_is_reported_as_not_compared(self):
        # The run was made without TeX and typeset later, and the repair of the LaTeX changed the second lemma.
        script = self.changed_while_typesetting_later()
        self.assertEqual([c['section'] for c in self.calls('repair')], ['typeset'])
        # The repair changed a part, so the pass that typeset the manuscript looked for the elements without a number
        # in the text it left, and the correspondence file says where that text has them.
        self.assertEqual(self.kinds()[-2:], [('repair', 'typeset'), *PLACED])
        self.assert_placements_from_good()
        self.assertTrue((self.out / 'paper.pdf').is_file())
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([r['comparison']['verdict'] for r in rows], ['not compared'] * 3)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], [item['check'] for item in end['open']]), ('open_findings', [paper.UNCOMPARED]))
        self.assertEqual([problem['label'] for problem in end['open'][0]['problems']], list(LABELS))
        # Typesetting it once more finds the same statement without a verdict and reports it once.
        self.assertEqual(self.run_paper(script, only=True), 2)
        end = self.events('end')[-1]
        self.assertEqual([(item['check'], [problem['label'] for problem in item['problems']]) for item in end['open']],
                         [(paper.UNCOMPARED, list(LABELS))])
        # A caller with nobody to ask closes what is open: the statement is compared with its element, once, and
        # nothing is left open. The pass that typeset the manuscript has looked for the elements without a number,
        # and no part has changed since, so they are not looked for again.
        launched = len(self.calls())
        closing = good()

        self.assertEqual(self.close(closing), 0)
        self.assertEqual(self.kinds(launched), COMPARED)
        self.assertEqual([s['label'] for s in read_json(self.folder(self.calls('compare')[-1]) / 'statements.json')], list(LABELS[1:]))
        self.assert_standard_comparisons()
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))

    def test_a_fresh_planner_can_correct_a_rejected_selection_and_replace_its_study(self):
        run = paper.Paper(self.read_from, self.out, TEX, {})
        run.materials = self.settled_materials()
        run.collection, run.papers, _ = paper.load_collection()
        self.out.mkdir()
        wrong = copy.deepcopy(PLAN)
        wrong['exemplars'][-1] = 'alpha'
        wrong['sections'][-1]['exemplars'][-1] = 'alpha'
        study = STUDY + '\n'.join(passage(key) for key in CHOSEN[1:]) + '\n'
        write_json(self.scenario / 'script.json', {'plan': [
            {'output/marker.txt': 'No plan was produced.'},
            {'output/plan.json': json.dumps(wrong), 'output/study.md': 'First selection.'},
            {'output/plan.json': json.dumps(PLAN), 'output/study.md': study}]})
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command):
            run.make_plan(draft=False)
        _, missing, duplicate = self.calls('plan')
        self.assertIn('output/plan.json was not written', missing['prompt'])
        self.assertNotIn('previous-output/plan.json', missing['given'])
        self.assertIn('"exemplars" names a paper more than once: alpha', duplicate['prompt'])
        self.assertEqual(read_json(self.folder(duplicate) / 'previous-output/plan.json'), wrong)
        for retry in (missing, duplicate):
            self.assertIn('choose the papers afresh', retry['prompt'])
            self.assertNotIn('preserve this array exactly', retry['prompt'])
        self.assertEqual(read_json(self.out / 'plan.json'), PLAN)
        self.assertEqual((self.out / 'study.md').read_text(encoding='utf-8'), study)
        for section in run.plan['sections']:
            kit = run.kit(section)
            self.assertEqual(kit['study.md'], study)
            self.assertCountEqual([name for name in kit if name.startswith('exemplars/')],
                                  [f'exemplars/{key}.tex' for key in section['exemplars']])

    def test_the_planner_receives_the_error_and_a_new_reader_gets_only_the_original_evidence(self):
        script = good()
        script['plan'] = [{'output/plan.json': json.dumps(PLAN)}, {'output/plan.json': json.dumps(PLAN), 'output/study.md': ' \n'},
                          *script['plan']]
        shapeless = {'likeness': '', 'departures': [{'where': 'the abstract', 'quote': None,
                                                     'evidence': [{'exemplar': 'theta'}], 'difference': 'Longer.'}]}
        script['likeness'].insert(0, {'output/likeness.json': json.dumps(shapeless)})
        self.assertEqual(self.run_paper(script), 0)
        plans, likeness = self.calls('plan'), self.calls('likeness')
        self.assertEqual((len(plans), len(likeness)), (paper.PLAN_ATTEMPTS, 3))
        for call in plans[1:]:
            self.assertIn('output/study.md is missing or empty. Explain how the selected articles present their '
                          'results and proofs.',
                          call['prompt'])
        self.assertEqual((self.out / 'study.md').read_text(encoding='utf-8'), STUDY)
        self.assert_independent_retry(
            likeness[1], '"likeness" must be a nonempty string', 'departure 1: "quote" must be a string',
            'departure 1: "evidence" must be an array of objects with string fields "exemplar" and "quote".')
        # The reading done again has the papers of the reading it replaces; the next reading has others.
        self.assertEqual([self.given(c) for c in likeness], [sorted(FIRST_FOUR), sorted(FIRST_FOUR), sorted(NEXT_FOUR)])
        self.assertEqual([e['round'] for e in self.events('likeness')], [1, 2])
        self.assertIn('output of the likeness session', [e['check'] for e in self.events('check')])

    def test_a_departure_from_the_papers_is_repaired_and_the_manuscript_read_again_beside_other_papers_and_by_itself(self):
        script = good()
        # The first of the readings beside real papers finds a departure that concerns no single section, and one in
        # the section `tools`.
        whole = departure('The abstract says more than theirs.')
        named = {**departure('The lemma is announced by no sentence.'), 'where': 'Lemma 2.2', 'section': 'sec:tools',
                 'quote': 'Expand the right-hand side.'}
        script['likeness'] = [{'output/likeness.json': json.dumps({**LIKE, 'departures': [whole, named]})},
                              {'output/likeness.json': json.dumps(LIKE)}]
        script['repair:likeness-tools'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', 'We expand.'),
                                            'output/response.json': answered('A sentence was added.')}]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + 'Version 0 of the introduction.\n',
                                      'output/response.json': answered('The opening is rewritten.')}]
        # The reader finds nothing before the readings beside real papers, and a gap after the repair that followed one.
        script['read'] = [{'output/reading.json': json.dumps(report)} for report in (CLEAN, FOUND, CLEAN)]
        script['repair:reading'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', 'Expand, version 0.'),
                                     'output/response.json': answered('The expansion is now written out.')}]
        self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(self.kinds(4), [('read', None), ('likeness', None), ('repair', 'likeness-tools'),
                                         ('repair', 'likeness'), ('likeness', None), ('likeness', None), ('read', None),
                                         ('repair', 'reading'), ('read', None), *COMPARED, *COVERED, *PLACED])
        self.assertEqual([e['of'] for e in self.events('repair')], ['likeness', 'reading'])
        # The departure that names a section goes to the session of that section, with the papers of the section.
        of_section, repair = self.calls('repair')[:2]
        self.assertEqual(read_json(self.folder(of_section) / 'findings.json'), [named])
        self.assertIn('Revise the section to address these departures in structure, wording or flow.', of_section['prompt'])
        self.assertEqual(self.given(of_section), ['delta', 'gamma'])
        self.assertIn('Read the study and both articles in full before rewriting prose.', of_section['prompt'])
        # The other goes to the session that may change every part.
        self.assertEqual(read_json(self.folder(repair) / 'findings.json'), [whole])
        self.assertIn('each reported departure affecting the whole paper gives the location', repair['prompt'])
        self.assertIn('Preserve the mathematics, plan and conventions in the method.', repair['prompt'])
        self.assertIn('output/response.json', repair['prompt'])
        self.assertEqual(self.given(repair), sorted(CHOSEN))
        self.assertIn('study.md', repair['given'])
        # The repaired manuscript was settled and read again, beside other papers, until two readings found nothing.
        second = (self.folder(self.calls('likeness')[1]) / 'paper.tex').read_text(encoding='utf-8')
        self.assertIn('Version 0 of the introduction.', second)
        self.assertEqual([(e['round'], e['exemplars'], len(e['departures'])) for e in self.events('likeness')],
                         [(1, FIRST_FOUR, 2), (2, NEXT_FOUR, 0), (3, FIRST_FOUR, 0)])
        # The repair rewrote the manuscript after it had been read by itself, so it was read in that way again: by a
        # session that has what the first reader had, and that reads what the repair left. What it found was repaired,
        # and the manuscript was read once more. The readings are counted over the whole run.
        first, again, last = self.calls('read')
        self.assertEqual(again['given'], first['given'])
        self.assertIn('Version 0 of the introduction.', (self.folder(again) / 'paper.tex').read_text(encoding='utf-8'))
        self.assertEqual([(e['round'], len(e['findings'])) for e in self.events('reading')], [(1, 0), (2, 1), (3, 0)])
        # The last reader and the comparison had the manuscript as both repairs left it.
        for call in (last, self.calls('compare')[0]):
            tex = (self.folder(call) / 'paper.tex').read_text(encoding='utf-8')
            self.assertIn('Version 0 of the introduction.', tex)
            self.assertIn('Expand, version 0.', tex)
        self.assert_event_fields('end', 0, status='complete', open=[])

    def test_readings_without_two_clean_ones_in_succession_leave_the_last_departures_to_the_resolving_session(self):
        # Every odd reading has a departure and every even one has none, so no two clean readings follow each other.
        # The bound is eight, which the user set and which the method states. It is named here as a number, so
        # that a command whose bound is another number fails this test.
        rounds = 8
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed(f'reading {n}') if n % 2 else LIKE)}
                              for n in range(1, rounds + 1)]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + f'Version {n} of the introduction.\n',
                                      'output/response.json': answered('Rewritten.')} for n in range(rounds)]
        script['resolve'] = keeps(1)
        self.assertEqual(self.run_paper(script), 0)
        kinds = self.kinds(5)
        self.assertEqual(kinds, [('likeness', None), ('repair', 'likeness'), ('likeness', None)] * (rounds // 2)
                         + [('read', None), *COMPARED, ('resolve', None), *COVERED, *PLACED])
        self.assertEqual(len(self.calls('likeness')), rounds)
        # The last reading found nothing, and the departures of the one before it stayed open: one clean reading
        # after their repair is not two. The resolving session was given them with that reason. It kept the text,
        # so they are listed with its reason, and they are not open.
        left = {**departure(f'reading {rounds - 1}'), 'open_because': paper.ONCE_CONFIRMED}
        resolver = self.calls('resolve')[0]
        self.assertEqual(read_json(self.folder(resolver) / 'findings.json')['findings'],
                         [{'finding': 1, 'check': paper.LIKENESS, 'reported': left}])
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open'], end['kept']),
                         ('complete', [], kept_by_resolve(paper.LIKENESS, left)))
        # When the papers the plan did not choose are used up, the readings take them again from the first.
        self.assertEqual([e['exemplars'] for e in self.events('likeness')], [FIRST_FOUR, NEXT_FOUR] * (rounds // 2))
        # The comparison still runs, and its verdicts stand beside the paper.
        self.assert_standard_comparisons()
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_what_the_repair_after_the_last_reading_beside_real_papers_keeps_goes_on_with_its_reason(self):
        # Two readings show what this test is about: a repair that rewrites, and then the narrow repair after the last
        # reading that the bound allows. That the readings end at the bound of the command is in the test above.
        rounds = 2
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed(f'reading {n}'))} for n in range(1, rounds + 1)]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + f'Version {n} of the introduction.\n',
                                      'output/response.json': answered('Rewritten.')} for n in range(rounds)]
        # The repair after the last of these readings is narrow, and its session keeps the text.
        script['repair:narrow'] = [{'output/response.json': answered('A shorter abstract would drop a hypothesis.', 'kept')}]
        script['resolve'] = keeps(1)
        with patch('paper.LIKENESS_ROUNDS', rounds):
            self.assertEqual(self.run_paper(script), 0)
        kinds = self.kinds(5)
        # It changed nothing, so no session reads changes. The repairs before it rewrote the introduction, so the
        # manuscript is read by itself once more, as before.
        self.assertEqual(kinds, [('likeness', None), ('repair', 'likeness')] * (rounds - 1)
                         + [('likeness', None), ('repair', 'narrow-likeness'), ('read', None), *COMPARED,
                            ('resolve', None), *COVERED, *PLACED])
        narrow = self.calls('repair')[-1]
        self.assertEqual(read_json(self.folder(narrow) / 'findings.json'), [departure(f'reading {rounds}')])
        self.assertIn('Keep this repair narrow. Change only the passages named in the findings', narrow['prompt'])
        self.assertNotIn('Address the departures across the affected parts.', narrow['prompt'])
        # What the narrow repair kept went to the resolving session with the reason of that repair, and is listed
        # at the end with the reason of the resolving session.
        end = self.events('end')[0]
        self.assertEqual((end['open'], end['kept']), ([], kept_by_resolve(paper.LIKENESS, {
            **departure(f'reading {rounds}'),
            'open_because': paper.KEPT + 'A shorter abstract would drop a hypothesis.'})))
        self.assertEqual(self.events('changes'), [])
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_the_repair_after_the_last_reading_beside_real_papers_is_narrow_and_its_changes_are_read(self):
        named = {**departure('The lemma is announced by no sentence.'), 'where': 'Lemma 2.2', 'section': 'sec:tools',
                 'quote': 'Expand the right-hand side.'}
        kept = {**departure('The proof is one line.'), 'where': 'Lemma 2.1', 'section': 'sec:tools', 'quote': 'exceeds'}
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(
            {**LIKE, 'departures': [departure('The abstract says more than theirs.'), named, kept]})}]
        # The session of the section revises one passage and keeps the other; the session for what concerns no single
        # section shortens the abstract.
        script['repair:narrow-likeness-tools'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', EXPANDED),
                                                   'output/response.json': answers('revised', 'kept')}]
        script['repair:narrow-likeness'] = [{'output/abstract.tex': 'The sum of the first $n$ odd numbers is $n^2$.\n',
                                             'output/response.json': answers('revised')}]
        # Both changes are sound. The one in the abstract does not answer its finding.
        script['changes'] = [{'output/verdicts.json': verdicts(
            [(True, [1], 'Read with the introduction.'), (True, [2], 'Read with the proof of Lemma 2.2.')],
            [(1, False, 'The abstract still names the method.'), (2, True, '')])}]
        script['resolve'] = keeps(2)
        with patch('paper.LIKENESS_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        # The first of these readings is here the last that the bound allows. No repair that may rewrite was made, and
        # the changes of the narrow repair were read where they stand, so the manuscript is not read by itself again.
        self.assertEqual(self.kinds(4),
                         [('read', None), ('likeness', None), ('repair', 'narrow-likeness-tools'),
                          ('repair', 'narrow-likeness'), ('changes', None), *COMPARED, ('resolve', None), *COVERED, *PLACED])
        tools, whole = self.calls('repair')
        self.assertEqual(read_json(self.folder(tools) / 'findings.json'), [named, kept])
        for call in (tools, whole):
            self.assertIn('Keep this repair narrow. Change only the passages named in the findings', call['prompt'])
            self.assertIn('change the passage that the finding quotes', call['prompt'])
        self.assertNotIn('Revise the section to address these departures', tools['prompt'])
        # The reader of the changes has both passages in the order of the manuscript, each with the findings whose
        # session changed its part and that the session answered by a change.
        given = read_json(self.folder(self.calls('changes')[0]) / 'changes.json')
        self.assertEqual([(c['change'], c['part'], c['before'], c['after'], c['findings']) for c in given['changes']],
                         [(1, 'abstract', ABSTRACT.strip(), 'The sum of the first $n$ odd numbers is $n^2$.', [1]),
                          (2, 'tools', 'Expand the right-hand side.', EXPANDED, [2])])
        self.assertEqual([(f['finding'], f['check'], f['repair']) for f in given['findings']],
                         [(1, paper.LIKENESS, 'revised 1'), (2, paper.LIKENESS, 'revised 1')])
        # Both changes stay. The finding that its change does not answer and the one that was kept went on to the
        # resolving session, each with its reason.
        self.assertEqual(self.part('abstract'), 'The sum of the first $n$ odd numbers is $n^2$.\n')
        self.assertIn(EXPANDED, self.part('tools'))
        end = self.events('end')[0]
        self.assertEqual((end['open'], end['kept']), ([], kept_by_resolve(
            paper.LIKENESS,
            {**departure('The abstract says more than theirs.'),
             'open_because': paper.UNANSWERED + 'The abstract still names the method.'},
            {**kept, 'open_because': paper.KEPT + 'kept 2'})))
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['narrow'], state['rewritten']), (None, False))
        # The statements were compared afterwards, in the normal course.
        self.assert_standard_comparisons()

    def test_a_change_that_the_reading_of_the_changes_faults_is_undone_and_its_finding_goes_on_with_the_reason(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION, GAIN]})}]
        script['repair:narrow-reading-tools'] = [{'output/tools.tex': TOOLS_BOTH, 'output/response.json': answers('revised', 'revised')}]
        # In the manuscript the passage of the second finding comes first. Its change is sound; the other loses a term.
        script['changes'] = [{'output/verdicts.json': verdicts(
            [(True, [2], 'Read with the proof of Lemma 2.1.'), (False, [1], 'The expansion drops the factor of $k$.')],
            [(1, True, ''), (2, True, '')])}]
        script['resolve'] = keeps(1)
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        # Both findings lie in one section, so one session repairs them, and none is launched for the whole.
        self.assertEqual(self.kinds(4),
                         [('read', None), ('repair', 'narrow-reading-tools'), ('changes', None), ('likeness', None),
                          ('likeness', None), *COMPARED, ('resolve', None), *COVERED, *PLACED])
        repair = self.calls('repair')[0]
        self.assertIn('Otherwise revise the passage named in the finding', repair['prompt'])
        self.assertNotIn('You may need to reconstruct it from the records', repair['prompt'])
        self.assertNotIn('open_because', repair['prompt'])
        given = read_json(self.folder(self.calls('changes')[0]) / 'changes.json')
        self.assertEqual([(c['before'], c['after'], c['findings']) for c in given['changes']],
                         [('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', GAINED, [1, 2]),
                          ('Expand the right-hand side.', EXPANDED, [1, 2])])
        # The faulted passage reads again as the reader read it, and the sound change beside it stays.
        self.assertEqual(self.part('tools'), TOOLS_GAINED)
        compared = self.calls('compare')[1]
        self.assertEqual((self.folder(compared) / 'paper.tex').read_text(encoding='utf-8'),
                         (self.out / 'paper.tex').read_text(encoding='utf-8'))
        self.assertIn(GAINED, (self.out / 'paper.tex').read_text(encoding='utf-8'))
        self.assertNotIn(EXPANDED, (self.out / 'paper.tex').read_text(encoding='utf-8'))
        changes = self.events('changes')[0]
        self.assertEqual((changes['undone'], [c['sound'] for c in changes['changes']]), ([2], [True, False]))
        # The finding whose change was undone went on to the resolving session, with what the reading of the
        # changes found.
        end = self.events('end')[0]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], kept_by_resolve(
            paper.READING, {**EXPANSION, 'open_because': paper.UNDONE + 'The expansion drops the factor of $k$.'})))
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assertFalse((self.out / 'narrow').exists())

    def test_a_boolean_cannot_link_an_unsound_change_to_finding_one(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION]})}]
        script['repair:narrow-reading-tools'] = [{'output/tools.tex': TOOLS_BOTH,
                                                  'output/response.json': answers('revised')}]
        script['changes'] = [{'output/verdicts.json': verdicts(
            [(True, [1], 'Checked the first passage.'), (False, [True], 'The second passage lost a term.')],
            [(1, True, '')])}, {'output/verdicts.json': verdicts(
            [(True, [1], 'Checked the first passage.'), (True, [1], 'Checked the expansion.')],
            [(1, True, '')])}]
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(len(self.calls('changes')), 2)
        self.assertEqual(self.events('changes')[0]['undone'], [])
        self.assertEqual(self.part('tools'), TOOLS_BOTH)

    def test_the_changes_made_for_one_finding_are_undone_together(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION, BASE]})}]
        script['repair:narrow-reading-tools'] = [{'output/tools.tex': TOOLS_BOTH, 'output/response.json': answers('revised')}]
        script['repair:narrow-reading-proof'] = [{'output/proof.tex': PROOF_BASED, 'output/response.json': answers('revised')}]
        # The session of `tools` changed two passages for its one finding. The reading faults the second of them.
        script['changes'] = [{'output/verdicts.json': verdicts(
            [(True, [1], 'Read with the proof of Lemma 2.1.'), (False, [1], 'The expansion drops the factor of $k$.'),
             (True, [2], 'Read with the proof.')], [(1, False, 'Nothing is expanded.'), (2, True, '')])}]
        script['resolve'] = keeps(1)
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        self.assertEqual((self.part('tools'), self.part('proof')), (TOOLS, PROOF_BASED))
        self.assertEqual(self.events('changes')[0]['undone'], [1, 2])
        self.assertEqual(self.events('end')[0]['kept'], kept_by_resolve(
            paper.READING, {**EXPANSION, 'open_because': paper.UNDONE + 'The expansion drops the factor of $k$.'}))

    def test_changes_with_which_the_manuscript_cannot_be_typeset_are_all_undone(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps(FOUND)}]
        script['repair:narrow'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', EXPANDED + ' \\undefinedmacro'),
                                    'output/response.json': answered('The expansion is written out.')}]
        script['repair:typeset'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.',
                                                                       EXPANDED + f' \\undefinedmacro % attempt {n}')}
                                    for n in range(9)]
        script['resolve'] = keeps(1)
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        # The bounded repairs of the typesetting did not help. The text that the reader read is put back, the finding
        # stays open for the resolving session, and the run goes on; no session reads changes, since none is left.
        self.assertEqual(self.kinds(4),
                         [('read', None), ('repair', 'narrow-reading')] + [('repair', 'typeset')] * paper.REPAIR_ROUNDS
                         + [('likeness', None), ('likeness', None), *COMPARED, ('resolve', None), *COVERED])
        self.assertEqual(self.part('tools'), TOOLS)
        end = self.events('end')[0]
        self.assertEqual(([item['check'] for item in end['kept']], end['open']), ([paper.READING], []))
        self.assertTrue(end['kept'][0]['finding']['open_because'].startswith(paper.FAILING))
        self.assertIn('Undefined control sequence', end['kept'][0]['finding']['open_because'])
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assertNotIn('undefinedmacro', (self.out / 'paper.tex').read_text(encoding='utf-8'))

    def test_changes_that_do_not_pass_the_checks_without_an_undone_one_are_all_undone(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION, GAIN]})}]
        # The change for the second finding displays a formula with nine labels, and the change for the first refers
        # to each of them, so that the machine checks find nine problems and the reason they leave is several lines long.
        labels = ['eq:tools-gain'] + [f'eq:tools-gain-{n}' for n in range(1, 9)]
        gain = ('The gain is \\begin{equation}' + ''.join(f'\\label{{{label}}}' for label in labels)
                + ' S_{n+1} - S_n = 2n + 1. \\end{equation}')
        expansion = 'Expand the right-hand side as in ' + ', '.join(f'\\eqref{{{label}}}' for label in labels) + '.'
        script['repair:narrow-reading-tools'] = [{
            'output/tools.tex': TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', gain)
            .replace('Expand the right-hand side.', expansion), 'output/response.json': answers('revised', 'revised')}]
        script['changes'] = [{'output/verdicts.json': verdicts(
            [(False, [2], 'The display states the gain and proves nothing.'), (True, [1], 'Read with the proof.')],
            [(1, True, ''), (2, False, 'Not derived.')])}]
        script['resolve'] = keeps(2)
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        # With the display undone, the reference of the other change points nowhere, which the machine checks find.
        # No repair is made for it: the other change is undone as well.
        self.assertEqual(self.calls('repair')[1:], [])
        self.assertEqual(self.part('tools'), TOOLS)
        checks = [(e['check'], bool(e['problems'])) for e in self.events('check')]
        self.assertIn((paper.MACHINE, True), checks)
        self.assertEqual(checks[-3:], [(paper.MACHINE, False), (paper.TYPESETTING, False), (paper.WIDE, False)])
        end = self.events('end')[0]
        self.assertEqual(([item['check'] for item in end['kept']], end['open']), ([paper.READING] * 2, []))
        self.assertEqual([item['finding']['where'] for item in end['kept']], ['Lemma 2.2', 'Lemma 2.1'])
        for item in end['kept']:
            self.assertTrue(item['finding']['open_because'].startswith(paper.FAILING))
            # The reason carries every problem that the machine checks found, also where they come to several lines.
            for label in labels:
                self.assertIn(f'\\ref{{{label}}} points to a label', item['finding']['open_because'])
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_the_readings_after_those_repairs_are_bounded_as_the_first_ones_are(self):
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))},
                              {'output/likeness.json': json.dumps(LIKE)}]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + 'Version 0 of the introduction.\n',
                                      'output/response.json': answered('The opening is rewritten.')}]
        # Every reading after the repair has a finding: the script's last entry serves each of them.
        script['read'] = [{'output/reading.json': json.dumps(report)} for report in (CLEAN, FOUND)]
        script['repair:reading'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', f'Expand, version {n}.'),
                                     'output/response.json': answered('The expansion is now written out.')} for n in range(9)]
        # The repair after the last of them is narrow, and the reading of its change finds that it loses a term.
        script['repair:narrow'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', EXPANDED),
                                    'output/response.json': answered('The expansion is written out.')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(False, [1], 'The expansion drops the factor of $k$.')],
                                                               [(1, False, 'Nothing is expanded.')])}]
        script['resolve'] = keeps(1)
        self.assertEqual(self.run_paper(script), 0)
        kinds = self.kinds(9)
        self.assertEqual(kinds, [('read', None), ('repair', 'reading')] * (paper.READING_ROUNDS - 1)
                         + [('read', None), ('repair', 'narrow-reading'), ('changes', None), *COMPARED,
                            ('resolve', None), *COVERED, *PLACED])
        self.assertEqual([e['round'] for e in self.events('reading')], list(range(1, paper.READING_ROUNDS + 2)))
        # The change is undone, so the finding goes on to the resolving session, and the comparison has the text
        # that the last reader read.
        end = self.events('end')[0]
        self.assertEqual((end['open'], end['kept']), ([], kept_by_resolve(paper.READING, {
            **FOUND['findings'][0], 'open_because': paper.UNDONE + 'The expansion drops the factor of $k$.'})))
        last, compared = (self.out / 'sessions' / self.calls(kind)[-1]['folder'] / 'paper.tex' for kind in ('read', 'compare'))
        self.assertEqual(last.read_text(encoding='utf-8'), compared.read_text(encoding='utf-8'))
        self.assertEqual(compared.read_text(encoding='utf-8'), (self.out / 'paper.tex').read_text(encoding='utf-8'))

    def test_a_repair_that_keeps_every_passage_is_not_followed_by_another_reading(self):
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))},
                              {'output/likeness.json': json.dumps(LIKE)}]
        script['repair:likeness'] = [{'output/response.json': answered('Shortening the abstract would drop a hypothesis.', 'kept')}]
        self.assertEqual(self.run_paper(script), 0)
        kinds = self.kinds(4)
        # Nothing was rewritten, so the manuscript is as its one reader left it.
        self.assertEqual(kinds, [('read', None), ('likeness', None), ('repair', 'likeness'), ('likeness', None),
                                 ('likeness', None), *COMPARED, *COVERED])
        self.assertEqual(self.events('repair')[0]['changed'], [])
        self.assertEqual([event['check'] for event in self.events('check')
                          if event['check'] in (paper.MACHINE, paper.TYPESETTING, paper.WIDE)],
                         [paper.MACHINE, paper.TYPESETTING, paper.WIDE])

    def test_the_known_engines_are_run_in_the_way_each_needs(self):
        found = {'latexmk': 'C:/tex/latexmk.exe', 'pdflatex': 'C:/tex/pdflatex.exe', 'C:/tex/pdflatex.exe': 'C:/tex/pdflatex.exe',
                 'C:/tex/tectonic.exe': 'C:/tex/tectonic.exe', 'tectonic-0.15': 'tectonic-0.15'}
        with patch('paper.shutil.which', side_effect=found.get):
            # Without --tex: the first of tectonic, latexmk and pdflatex that is on PATH.
            self.assertEqual(paper.tex_recipe(None)[0][:2], ['C:/tex/latexmk.exe', '-pdf'])
            recipe = paper.tex_recipe(['C:/tex/pdflatex.exe'])
            self.assertEqual([Path(command[0]).stem for command in recipe], ['pdflatex', 'bibtex', 'pdflatex', 'pdflatex'])
            # tectonic is run once and is told to keep the log of TeX, in which the lines wider than the text block are found.
            self.assertEqual(paper.tex_recipe(['C:/tex/tectonic.exe']), [['C:/tex/tectonic.exe', '--keep-logs', 'paper.tex']])
            # Any other command is run once, with the manuscript as its last argument.
            self.assertEqual(paper.tex_recipe(['tectonic-0.15', '-X', 'compile']), [['tectonic-0.15', '-X', 'compile', 'paper.tex']])
            with self.assertRaisesRegex(paper.Stop, 'the TeX command tectonic was not found'):
                paper.tex_recipe(['tectonic'])
        self.assertEqual(paper.tex_recipe(TEX), [[*TEX, 'paper.tex']])
        # --tex takes the rest of the command line, so an option of this command after it is a mistake.
        with patch('builtins.print') as shown:
            self.assertEqual(paper.main([str(self.read_from), '--out', str(self.out), '--tex', 'tectonic', '--model', 'x/y']), 1)
        self.assertIn('put it last', shown.call_args.args[0])
        self.assertFalse(self.out.exists())

    def test_a_model_or_an_effort_that_the_cli_does_not_take_is_refused_before_anything_is_written(self):
        for arguments, reason in ((['--model', 'opus'], "Expected codex/<model> or claude/<model>: 'opus'"),
                                  (['--model', 'claude/opus', '--effort', 'utmost'], "Unsupported Claude effort: 'utmost'")):
            self.assertEqual(self.said([*arguments, '--tex', *TEX]), (1, 'paper.py: ' + reason))
            self.assertFalse(self.out.exists())
        self.assertFalse((self.scenario / 'calls.json').exists())

class BriefTests(PaperCase):
    """What the script makes for the sessions from the plan and the materials: the digest, the records, the briefs."""

    def setUp(self):
        super().setUp()
        self.found = self.settled_materials()  # no test of this class changes the instance
        self.layout = paper.Layout(self.found, PLAN)

    def brief(self, sid):
        """The brief of a section: the whole, the records it gives in full, and the elements it gives by their statements."""
        section = next(section for section in PLAN['sections'] if section['id'] == sid)
        text = paper.render_brief(self.found, PLAN, section)
        head, cited = text.split('\n## Dependencies on other sections\n')
        return text, head.split('\n## The records in full\n')[1], cited

    def headings(self, text):
        """The names under the headings of the elements, in their order."""
        return [line.split('`')[1] for line in text.splitlines() if line.startswith('### ') and '`' in line]

    def test_a_saved_section_named_cited_never_receives_a_proof_assignment_for_a_citation(self):
        plan = copy.deepcopy(PLAN)
        plan['others'].pop()
        plan['statements'].insert(1, {'element': 'Small.expand', 'kind': 'lemma', 'label': 'lem:expand',
                                      'section': 'tools', 'proof': 'cited', 'reason': 'Used in the next identity.'})
        extra = dict(plan['sections'][1], id='background', title='Background', content='Historical notes.')
        plan['sections'].append(extra)
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        extra['id'] = 'cited'
        for prior in (None, PLAN):
            problem, = paper.check_plan(self.found, plan, KEYS, prior=prior)
            self.assertIn("Rename section 'cited'", problem)

        # With an introduction already on disk, resumption must accept the saved plan or stop.
        run = paper.Paper(self.read_from, self.out, TEX, {})
        run.materials = self.found
        run.collection, run.papers, _ = paper.load_collection()
        self.out.mkdir()
        write_json(self.out / 'plan.json', plan)
        (self.out / 'study.md').write_text(STUDY, encoding='utf-8')
        (self.out / 'parts').mkdir()
        (self.out / 'parts/intro.tex').write_text(INTRO, encoding='utf-8')
        (self.out / 'parts/abstract.tex').write_text(ABSTRACT, encoding='utf-8')
        run.take_up()
        self.assertEqual(run.plan, plan)
        self.assertEqual(run.parts['intro'].strip(), INTRO.strip())
        self.assertEqual(run.layout.homes('Small.expand'), ['tools'])
        self.assertEqual(run.layout.homes('Small.sq_step'), ['tools'])
        self.assertEqual(run.layout.homes('Small.root'), ['intro', 'proof'])
        tools, proof, background = [run.kit(section)['brief.md'] for section in run.plan['sections'][1:]]
        self.assertIn('State `Small.expand` as lemma `lem:expand`. Cite the source in place of a proof.', tools)
        self.assertIn('State `Small.sq_step` as lemma `lem:square`. Give the proof immediately afterwards.', tools)
        self.assertIn('proved here: theorem `thm:main`', proof)
        assignment = background.split('## Assignments for this section')[1].split('## The records')[0]
        self.assertNotIn('lem:expand', assignment)
        self.assertNotIn('Small.expand', run.layout.full['cited'])
        # A formula may survive the change from proving a result to citing it. Only its section survives.
        formula = {'section': 'cited', 'label': 'eq:cited-square', 'host': 'lem:expand', 'text': '(a+b)^2',
                   'element': 'Small.expand'}
        run.sketched = {'formulas': [formula], 'instances': [
            {'element': 'Small.expand', 'key': 'euclid', 'where': 'Book II', 'states': EXPAND_TEXT,
             'specialisation': 'Use the same identity.'}]}
        brief = run.kit(run.plan['sections'][-1])['brief.md']
        self.assertIn('`eq:cited-square`, in the running text', brief)
        self.assertNotIn('## Applying a general theorem from the literature', brief)
        self.assertEqual(run.instances(), [])
        run.sketched = None
        (self.out / 'sketch').mkdir()
        sketch = {'statements': [], 'formulas': [formula], 'assertions': []}
        corrected = dict(sketch, formulas=[dict(formula, host=None)])
        write_json(self.scenario / 'script.json', {'sketch:cited': [
            {'output/sketch.json': json.dumps(value)} for value in (sketch, corrected)]})
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command):
            result = run.sketch_section(run.plan['sections'][-1])
        self.assertIsNone(result['formulas'][0]['host'])
        self.assertIn('formula eq:cited-square: "host"', self.calls('sketch')[1]['prompt'])

    def test_the_planning_session_has_every_element_by_its_statement_and_each_record_as_a_file(self):
        digest = paper.render_digest(self.found)
        names = [element['name'] for element in self.found['elements']]
        # Every element is there by what it says, in dependence order, with the file of its record and its lengths.
        self.assertEqual(self.headings(digest), ['Small.root'] + names)
        lemma = digest[digest.index('### 6. `Small.sq_step`'):digest.index('### 7. `Small.root`')]
        for words in ('statement · weight: unit · short name: completing the square',
                      'theorem Small.sq_step (k : Nat) : k * k + (2 * k + 1) = (k + 1) * (k + 1)',
                      'The statement uses no other element. The proof uses `Small.expand`. Other elements that '
                      'use this declaration: `Small.root`.',
                      '**Description.** Adding 2k + 1 to a square gives the next square.',
                      '**Statement.** For every natural number $k$, $k^2 + (2k + 1) = (k + 1)^2$.',
                      'Full record: `elements/Small.sq_step.md` (no explanation in words; proof in words: '
                      + str(len(self.found['elements'][5]['proof'])) + ' characters).'):
            self.assertIn(words, lemma)
        # The proofs in words are left to the files, except that of the declaration that settles the root.
        self.assertNotIn('**Proof.**', lemma)
        self.assertNotIn('Expand $(k + 1)^2$ by `Small.expand`.', digest)
        self.assertEqual(digest.count('**Proof.**'), 1)
        settles = digest[digest.index('## The declaration that settles the root, with its record in full'):
                         digest.index('## Elements and dependencies')]
        self.assertIn('**Proof.**\n\nBy induction on $n$; the step is `Small.sq_step`.', settles)
        # The root, the account of the problem, and the bibliography are there as in the materials.
        whole = paper.render_materials(self.found)
        head = whole[whole.index('## The root'):whole.index('## Elements and dependencies')]
        self.assertIn(head, digest)
        self.assertIn(UNDERSTANDING.strip(), head)
        self.assertIn('@book{euclid', digest)
        # The record of every element is a file of its own, and the list of the files names each.
        files = paper.record_files(self.found)
        self.assertEqual(sorted(files), sorted(RECORD_FILES[:2] + RECORD_FILES[3:]))
        self.assertIn('**Proof.**\n\nExpand $(k + 1)^2$ by `Small.expand`.', files['elements/Small.sq_step.md'])
        self.assertIn('- `Small.sq_step` · statement · unit · completing the square · `elements/Small.sq_step.md`', files['elements.md'])
        self.assertEqual(files['root.md'].split('\n## The root\n', 1)[1].strip(), head.split('## The root\n', 1)[1].strip())
        # Names that a file system would not tell apart are given different files.
        twins = {'elements': [{'name': name} for name in ('A.b', 'a.B', 'A/b', 'A.b-2')]}
        self.assertEqual(paper.element_files(twins), {'A.b': 'elements/A.b.md', 'a.B': 'elements/a.B-2.md',
                                                      'A/b': 'elements/A_b.md', 'A.b-2': 'elements/A.b-2-2.md'})

    def test_element_files_avoid_windows_devices_and_keep_distinct_paths(self):
        names = ('Aux.bound', '_Aux.bound', 'con')
        with patch('paper.sys.platform', 'win32'):
            files = paper.element_files({'elements': [{'name': name} for name in names]})
        self.assertEqual(list(files.values()), ['elements/_Aux.bound.md', 'elements/_Aux.bound-2.md', 'elements/_con.md'])

    def test_a_numbered_statement_without_a_short_name_is_listed_in_a_brief_by_its_whole_description(self):
        # A record describes its element in one or two lines, completely enough that a session recognises it.
        described = ('The square of the successor of a natural number is the square of the number plus the odd number '
                     'that follows twice the number: the step from one square to the next in the induction.')
        lemma = next(element for element in self.found['elements'] if element['name'] == 'Small.sq_step')
        lemma.update(short='', description=described)
        self.assertIn(f'- lemma `lem:square` · section `tools` · {described} · `Small.sq_step`', self.brief('intro')[0])

    def test_a_section_has_its_own_elements_in_full_and_the_others_by_their_statements(self):
        layout = self.layout
        # The elements the plan puts into each section. The step absorbed into the main theorem is written where
        # that theorem is proved; the statement the paper does not state goes where a proof names it.
        self.assertEqual(layout.own, {'intro': ['Small.oddSum', 'Small.root'],
                                      'tools': ['Small.oddSum_succ', 'Small.oddSum_mono', 'Small.expand', 'Small.sq_step'],
                                      'proof': ['Small.oddSum_succ', 'Small.oddSum_mono_weak', 'Small.root']})
        text, full, cited = self.brief('tools')
        # Own elements: the whole record, in an order in which each comes after what it names.
        self.assertEqual(self.headings(full), layout.own['tools'])
        by_name = {element['name']: element for element in self.found['elements']}
        for position, name in enumerate(self.headings(full)):
            for used in by_name[name]['uses'] + by_name[name]['mentions']:
                if used in self.headings(full):
                    self.assertLess(self.headings(full).index(used), position, (name, used))
        for words in ('**Proof.**\n\nExpand $(k + 1)^2$ by `Small.expand`.', '**Proof.**\n\nThe sum grows by $2n + 1 > 0$',
                      'Euclid, Elements, Book II, Proposition 4. The statement was read; the proof was not.',
                      'The plan assigns lemma `lem:square` to this section. The proof follows immediately.',
                      'The plan includes this element in the proof of lemma `lem:increasing` without a separate number.',
                      'The plan calls for a citation in the running text, without a numbered statement.',
                      'The plan assigns lemma `lem:square` to this section. The proof follows immediately. Check '
                      'how this result is used in theorem `thm:main` (section `proof`).'):
            self.assertIn(words, full)
        # An element of another section: what it says, where the paper has it, how the paper writes it, its file.
        self.assertEqual(self.headings(cited), ['Small.oddSum'])
        self.assertIn('Planned location: unnumbered definition in the running text of section `intro`. Shared '
                      'notation: $S_n$ denotes the sum of the first $n$ odd numbers. Full record: '
                      '`elements/Small.oddSum.md`.', cited)
        self.assertIn('oddSum n + (2 * n + 1)', cited)
        self.assertIn('**Description.** The sum of the first n odd numbers, defined by recursion on n.', cited)
        # The part of the plan that every section needs, and the part of this section.
        for words in ('Title: The sum of the first odd numbers', PLAN['outline'],
                      '2. `tools`, "Preliminaries" (this section): The two lemmas the induction uses.',
                      '- $S_n$: the sum of the first $n$ odd numbers (defined by `Small.oddSum`)',
                      '- theorem `thm:main` · section `intro` · proved in section `proof` · sum of odd numbers · `Small.root`',
                      '- lemma `lem:square` · section `tools` · completing the square · `Small.sq_step`',
                      '- cited in the running text: `Small.expand`'):
            self.assertIn(words, text)

        text, full, cited = self.brief('proof')
        self.assertEqual(self.headings(full), layout.own['proof'])
        # A lemma of another section is used by its statement: the brief has what it says and not how it is proved.
        self.assertEqual(self.headings(cited), ['Small.oddSum', 'Small.oddSum_mono', 'Small.sq_step'])
        lemma = cited[cited.index('### `Small.sq_step`'):]
        self.assertIn('Planned location: lemma `lem:square`, stated in section `tools`. Full record: '
                      '`elements/Small.sq_step.md`.', lemma)
        self.assertIn('**Statement.** For every natural number $k$, $k^2 + (2k + 1) = (k + 1)^2$.', lemma)
        self.assertNotIn('Expand $(k + 1)^2$ by `Small.expand`.', text)
        self.assertNotIn('**Proof.**', cited)
        # What the paper does not state is given whole where a proof names it, with what stands in its place.
        self.assertIn('The plan substitutes `Small.oddSum_mono` for this element (lemma `lem:increasing`, stated '
                      'in section `tools`).', full)
        self.assertIn('- stated nowhere in the paper: `Small.oddSum_mono_weak`; `Small.oddSum_mono` stands in its place', text)
        self.assertIn('**Proof.**\n\nImmediate from `Small.oddSum_mono`.', full)

        # The introduction states the main result and leaves its proof to a later section. It has in full what the
        # proof of the main result names directly, for the outline of the proof, and meets nothing else through it.
        text, full, cited = self.brief('intro')
        self.assertEqual(self.headings(full), ['Small.oddSum', 'Small.oddSum_succ', 'Small.oddSum_mono_weak', 'Small.sq_step',
                                               'Small.root'])
        self.assertIn('Planned location: lemma `lem:square`, stated in section `tools`. The Lean proof of the '
                      'main result uses this declaration directly. The introduction writer receives this record '
                      'to help outline the argument.', full)
        self.assertIn('The plan includes this element in the running text without a separate number.', full)
        self.assertEqual(self.headings(cited), ['Small.oddSum_mono'])
        self.assertEqual({sid: layout.cited[sid] for sid in layout.ids},
                         {'intro': ['Small.oddSum_mono'], 'tools': ['Small.oddSum'],
                          'proof': ['Small.oddSum', 'Small.oddSum_mono', 'Small.sq_step']})

    def test_a_step_that_another_section_absorbs_is_given_in_full_where_a_proof_names_it(self):
        # The plan writes the step into the lemma alone, although the proof of the main theorem names it as well.
        plan = copy.deepcopy(PLAN)
        next(item for item in plan['others'] if item['element'] == 'Small.oddSum_succ')['into'] = ['Small.oddSum_mono']
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        layout = paper.Layout(self.found, plan)
        self.assertEqual(layout.own['proof'], ['Small.oddSum_mono_weak', 'Small.root'])
        self.assertEqual(layout.full['proof'], ['Small.oddSum_succ', 'Small.oddSum_mono_weak', 'Small.root'])
        text = paper.render_brief(self.found, plan, plan['sections'][2], layout)
        self.assertIn('Planned location: unnumbered step with lemma `lem:increasing` (used in section `tools`). '
                      'This step has no number. Any proof here that needs the step must give the argument at the '
                      'point of use.', text)
        self.assertIn('Passing from n to n + 1 adds the odd number 2n + 1.', text)

    def test_a_definition_that_the_plan_writes_into_two_sections_is_defined_by_the_first_of_them(self):
        # The plan writes the sum into the main theorem, which the introduction states and the last section proves.
        # A definition is needed where the statement stands and where its proof is written, and it is defined once.
        plan = copy.deepcopy(PLAN)
        next(item for item in plan['others'] if item['element'] == 'Small.oddSum')['into'] = ['Small.root']
        self.assertEqual(paper.check_plan(self.found, plan, KEYS), [])
        intro, _, proof = (paper.render_brief(self.found, plan, section) for section in plan['sections'])
        written = 'The plan includes this element in theorem `thm:main` without a separate number.'
        self.assertIn(written + ' This section defines the object before later sections use it.', intro)
        self.assertIn(written + ' Section `intro` defines the object. This section uses the shared notation '
                                'without repeating the definition.', proof)
        # A definition that the plan writes into one section is told neither.
        self.assertNotIn('defines the object', paper.render_brief(self.found, PLAN, PLAN['sections'][0]))


class NamedPartTests(unittest.TestCase):
    def test_the_section_that_a_reader_names_is_understood_in_the_forms_a_reader_gives_it(self):
        for value, part in (('sec:tools', 'tools'), ('tools', 'tools'), (' Sec:Proof ', 'proof'), ('Section 2', 'tools'),
                            (3, 'proof'), ('1', 'intro'), ('Preliminaries', 'tools'), ('proof of the main theorem', 'proof'),
                            ('Section ²', None), ('Section ０２', 'tools'),
                            ('abstract', 'abstract'), ('Abstract', 'abstract'), ('', None), (None, None), ('sec:nowhere', None),
                            (0, None), (4, None), (True, None), (['sec:tools'], None), ('the title', None)):
            self.assertEqual(paper.named_part(PLAN, value), part, value)


class PassageTests(unittest.TestCase):
    """The passages in which a part differs from the text that was read, and the numbers --open-findings is given."""

    BEFORE = 'One a.\nOne b.\n\nTwo a.\nTwo b.\nTwo c.\n\nThree.\n'
    AFTER = 'One a.\nOne B.\n\nTwo A.\nTwo b.\nTwo C.\n\nThree.\nFour.\n'

    def test_the_changes_of_a_paragraph_are_one_passage_that_is_put_back_by_itself(self):
        # The two changed lines of the second paragraph are one passage; the lines are counted from 0.
        self.assertEqual(paper.changed_passages(self.BEFORE, self.AFTER), [(1, 2, 1, 2), (3, 6, 3, 6), (8, 8, 8, 9)])
        self.assertEqual(paper.changed_passages(self.BEFORE, self.BEFORE), [])
        # Empty lines at the two ends of a part are not lines of the manuscript.
        self.assertEqual(paper.changed_passages(self.BEFORE, '\n' + self.BEFORE + '\n'), [])
        undone = lambda *positions: paper.with_passages_undone(self.BEFORE, self.AFTER, set(positions))
        self.assertEqual(undone(), self.AFTER)
        self.assertEqual(undone(1), 'One a.\nOne B.\n\nTwo a.\nTwo b.\nTwo c.\n\nThree.\nFour.\n')
        self.assertEqual(undone(0, 2), 'One a.\nOne b.\n\nTwo A.\nTwo b.\nTwo C.\n\nThree.\n')
        self.assertEqual(undone(0, 1, 2), self.BEFORE)

    def test_the_numbers_of_the_chosen_findings(self):
        self.assertEqual(paper.chosen_numbers('all', 3), [1, 2, 3])
        self.assertEqual(paper.chosen_numbers('5-7, 2,6', 9), [2, 5, 6, 7])
        # What is no list of numbers is refused as that, and a number outside the list as that.
        form = 'takes the numbers of the findings as its dry run lists them'
        outside = 'the run has 9 open findings, numbered from 1 to 9'
        for wrong, reason in (('', form), ('two', form), ('1,,2', form), ('0', outside), ('4-2', outside), ('10', outside)):
            with self.assertRaisesRegex(paper.Stop, reason, msg=wrong):
                paper.chosen_numbers(wrong, 9)


class WritingTests(unittest.TestCase):
    def test_files_written_from_several_threads_at_once_are_whole(self):
        # Each write of the runtime's writers goes through a buffer of its own, so files written at once are whole.
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            texts = {f'{letter}{number}.txt': (letter * 70 + '\n') * 3000 for letter in 'abcdef' for number in range(8)}

            def write(letter):
                for name, text in texts.items():
                    if name.startswith(letter):
                        paper.write_text(folder / name, text)
                        paper.write_json(folder / (name + '.json'), {'text': text})

            threads = [threading.Thread(target=write, args=(letter,)) for letter in 'abcdef']
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            for name, text in texts.items():
                self.assertEqual((folder / name).read_text(encoding='utf-8'), text, name)
                self.assertEqual(read_json(folder / (name + '.json')), {'text': text}, name)
            self.assertEqual(len(list(folder.iterdir())), 2 * len(texts))  # no temporary file is left


class SideBySideTests(PaperCase):
    """Sections, repairs and comparisons that run at the same time, and a run that is stopped and continued."""

    def together(self, *groups):
        write_json(self.scenario / 'together.json', [list(group) for group in groups])

    def stop(self, script, parallel=1):
        """A run that the script of the sessions brings to a stop; the message it stops with."""
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(script, parallel=parallel)
        self.assertEqual(self.events('end')[-1]['status'], 'failed')
        return str(stopped.exception)

    def test_the_sections_after_the_introduction_and_their_repairs_and_comparisons_run_side_by_side(self):
        script = good()
        # Each of the two later sections has a Lean name in it, so each needs a repair of its own.
        script['write:tools'] = [{'output/tools.tex': TOOLS + '% This is \\texttt{Small.oddSum\\_succ}.\n'}]
        script['write:proof'] = [{'output/proof.tex': PROOF + '% See Small.sq_step.\n'}]
        script['repair:machine-tools'] = [{'output/tools.tex': TOOLS}]
        script['repair:machine-proof'] = [{'output/proof.tex': PROOF}]
        # Every session of a pair waits until the other has started, which only sessions side by side can do.
        self.together(('write:tools', 'write:proof'), ('repair:machine-tools', 'repair:machine-proof'),
                      ('compare:intro', 'compare:tools'))
        self.assertEqual(self.run_paper(script, parallel=2), 0)
        calls = self.calls()
        pairs = [c for c in calls if c['met'] is not None]
        self.assertEqual(sorted((c['kind'], c['section']) for c in pairs),
                         [('compare', 'intro'), ('compare', 'tools'), ('repair', 'machine-proof'), ('repair', 'machine-tools'),
                          ('write', 'proof'), ('write', 'tools')])
        self.assertTrue(all(c['met'] for c in pairs))
        # The introduction is written before them, alone, and both have it and not each other.
        self.assertEqual(self.kinds()[:2], [('plan', None), ('write', 'intro')])
        self.assertEqual(sorted(self.kinds()[2:4]), [('write', 'proof'), ('write', 'tools')])
        for call in self.calls('write')[1:]:
            parts = sorted(name for name in call['given'] if name.startswith('parts/'))
            self.assertEqual(parts, ['parts/abstract.tex', 'parts/intro.tex'])
            self.assertIn('Match the terminology and style of the completed sections in `parts/`. The following files '
                          'were available when this session began: `parts/intro.tex` with `parts/abstract.tex` '
                          '(the introduction and the abstract).', call['prompt'])
            self.assertIn('Other writers may still be working in parallel.', call['prompt'])
            self.assertIn(f"`eq:{call['section']}-`", call['prompt'])
            self.assertIn('Refer to another section as `Section~\\ref{sec:<id>}`', call['prompt'])
        first = self.calls('write')[0]
        self.assertIn('No section was finished when this session started, so this folder has no `parts/`.', first['prompt'])
        self.assertIn('Write the introduction first. The other writers will receive it and the abstract.', first['prompt'])
        self.assertIn('Read the whole file for the introduction.', first['prompt'])
        # The sessions share the numbering of their folders and the log: no number is given twice, none is lost.
        folders = sorted(c['folder'] for c in calls)
        self.assertEqual([folder[:2] for folder in folders], [f'{number:02d}' for number in range(1, len(calls) + 1)])
        self.assertEqual(sorted(e['folder'] for e in self.events('session')), [f'sessions/{folder}' for folder in folders])
        # Each repair had its own section to change, and the manuscript came out whole.
        repair = self.events('repair')[0]
        self.assertEqual((repair['of'], repair['changed']), ('machine', ['proof', 'tools']))
        self.assertEqual(repair['sessions'], [{'section': 'tools', 'findings': [1], 'changed': ['tools']},
                                              {'section': 'proof', 'findings': [2], 'changed': ['proof']}])
        for name, text in PARTS.items():
            self.assertEqual((self.out / 'parts' / (name + '.tex')).read_text(encoding='utf-8'), text)
        self.assert_standard_comparisons()
        self.assertEqual(self.events('materials')[0]['parallel'], 2)

    def test_a_run_stopped_between_sections_keeps_what_was_written_and_is_continued(self):
        script = good()
        script['write:tools'] = [{}]  # the session of one section leaves nothing, twice
        self.together(('write:tools', 'write:proof'))
        message = self.stop(script, parallel=2)
        self.assertIn('No usable output for write (tools) after 2 attempts.\noutput/tools.tex was not written', message)
        # The first session of that section left no file, and the session that followed it was told so and given none.
        told = [c for c in self.calls('write') if c['section'] == 'tools'][1]
        self.assertIn('That attempt left no files in `output/`. Complete the original assignment', told['prompt'])
        self.assertFalse(any(name.startswith('previous-output/') for name in told['given']))
        self.assertNotIn('previous-output', told['prompt'])
        # The section that was being written beside it came to its end and is kept.
        self.assertEqual(sorted(path.name for path in (self.out / 'parts').iterdir()), ['abstract.tex', 'intro.tex', 'proof.tex'])
        self.assertTrue(next(c for c in self.calls('write') if c['section'] == 'proof')['met'])
        self.assertFalse((self.out / 'paper.tex').exists())
        launched = len(self.calls())
        # A new run does not write over the folder; a dry run of the continuation says what is left to do.
        with self.assertRaisesRegex(paper.Stop, 'is not empty; give a new folder to --out'):
            self.run_paper(good())
        before = sorted((path.relative_to(self.out).as_posix(), path.stat().st_mtime_ns) for path in self.out.rglob('*'))
        code, said = self.said(['--resume', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('Dry run: no session is launched and nothing is written.', said)
        self.assertIn('The required library data match the saved materials.json: 7 elements.', said)
        self.assertIn('Parts that are written: abstract, intro, proof.', said)
        self.assertIn('Sections still to write, up to 4 at a time: tools.', said)
        self.assertRegex(said, r'\n  tools +\d+ +4 +1 +\d+ +\d+ +\d+')
        self.assertEqual(before, sorted((path.relative_to(self.out).as_posix(), path.stat().st_mtime_ns)
                                        for path in self.out.rglob('*')))
        self.assertEqual(len(self.calls()), launched)
        # The continuation writes the section that is missing, with the parts that are there, and goes on to the end.
        self.assertEqual(self.run_paper(good(), resume=True), 0)
        self.assertEqual(self.kinds(launched), [('write', 'tools'), ('read', None), ('likeness', None), ('likeness', None),
                                                *COMPARED, *COVERED])
        again = self.calls()[launched]
        self.assertEqual(sorted(name for name in again['given'] if name.startswith('parts/')),
                         ['parts/abstract.tex', 'parts/intro.tex', 'parts/proof.tex'])
        self.assertIn('Match the terminology and style of the completed sections in `parts/`. The following files '
                      'were available when this session began: `parts/intro.tex` with `parts/abstract.tex` '
                      '(the introduction and the abstract), `parts/proof.tex` (Section 3, "Proof of the main theorem").',
                      again['prompt'])
        self.assertEqual(again['folder'][:2], f'{launched + 1:02d}')
        resumed = self.events('resume')[0]
        self.assertEqual((resumed['plan'], sorted(resumed['parts']), resumed['done']), (True, ['abstract', 'intro', 'proof'], {}))
        self.assertEqual([e['status'] for e in self.events('end')], ['failed', 'complete'])
        self.assertTrue((self.out / 'paper.pdf').is_file())
        for name, text in PARTS.items():
            self.assertEqual((self.out / 'parts' / (name + '.tex')).read_text(encoding='utf-8'), text)
        # A run that came to its end has nothing to continue.
        with patch('paper.load_collection', wraps=paper.load_collection) as load:
            with self.assertRaisesRegex(paper.Stop, r'finished \(complete\)\. There is nothing to resume'):
                self.run_paper(good(), resume=True)
            load.assert_not_called()
        self.assertEqual(self.run_paper(good(), only=True), 0)

    def test_an_interrupt_ends_the_sessions_that_run_side_by_side_and_the_run_can_be_continued(self):
        import _thread
        import signal
        # The sessions of the two later sections wait for a session that never starts, so both are running when the
        # interrupt comes. It comes as Ctrl-C does: as a KeyboardInterrupt in the thread that waits for the sessions.
        # A process started in the background of a shell may ignore the signal, so the test gives it Python's handler.
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous or signal.SIG_DFL)
        self.together(('write:tools', 'write:proof', 'write:never'))
        running = [self.scenario / f'present-write-{section}' for section in ('tools', 'proof')]
        over = threading.Event()
        self.addCleanup(over.set)

        def interrupt():
            while not over.wait(0.05):
                if all(mark.exists() for mark in running):
                    return _thread.interrupt_main()

        threading.Thread(target=interrupt, daemon=True).start()
        with self.assertRaises(KeyboardInterrupt):
            self.run_paper(good(), parallel=2)
        # Both sessions were ended before they wrote a part or recorded their call, and no other session was begun.
        self.assertEqual(self.kinds(), [('plan', None), ('write', 'intro')])
        self.assertEqual(len(list((self.out / 'sessions').iterdir())), 4)
        self.assertEqual(sorted(path.name for path in (self.out / 'parts').iterdir()), ['abstract.tex', 'intro.tex'])
        # The folder holds a run that --resume continues with the two sections.
        code, said = self.said(['--resume', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('Sections still to write, up to 4 at a time: tools, proof.', said)

    def test_a_run_is_not_continued_when_the_canon_or_the_plan_is_no_longer_what_it_was(self):
        script = good()
        script['write:tools'] = [{}]
        self.stop(script)
        launched = len(self.calls())
        # The run was begun as a paper, so it is not continued as a draft.
        with self.assertRaisesRegex(paper.Stop, 'was not begun with --draft; continue it with --resume alone'):
            self.run_paper(good(), resume=True, draft=True)
        # The materials are taken from the canon again and compared with those the run began with.
        materials = read_json(self.out / 'materials.json')
        kept = copy.deepcopy(materials)
        materials['elements'][5]['proof'] = 'Another proof.'
        materials['elements'].pop(0)
        write_json(self.out / 'materials.json', materials)
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(good(), resume=True)
        for words in ('The current materials differ from', 'new elements: Small.oddSum',
                      'elements whose record or standing changed: Small.sq_step'):
            self.assertIn(words, str(stopped.exception))
        # A publication that changes nothing the proof rests on does not stop the run: it raises the revision, and it
        # can add a declaration, a work of the bibliography and another account of the problem as a whole.
        write_json(self.out / 'materials.json', {
            **kept, 'revision': kept['revision'] - 1, 'identifiers': kept['identifiers'][1:], 'bibliography': '',
            'bibliography_keys': [], 'understanding': 'An earlier account.'})
        self.assertEqual(paper.changed_materials(read_json(self.out / 'materials.json'), self.materials()), [])
        # What the proof rests on beside the elements is compared key by key.
        self.assertEqual(paper.changed_materials({**kept, 'main': 'Small.sq_step'}, self.materials()), ['"main"'])
        # A plan that does not pass the check, with parts written from it, is not a run that can go on.
        plan = read_json(self.out / 'plan.json')
        plan['sections'][1].pop('exemplars')
        write_json(self.out / 'plan.json', plan)
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(good(), resume=True)
        self.assertIn('plan.json failed validation. Some parts already use this plan, so the run cannot resume.',
                      str(stopped.exception))
        self.assertIn("section 'tools': \"exemplars\" names 2 different papers", str(stopped.exception))
        self.assertEqual(len(self.calls()), launched)
        # A folder that holds no run is not continued either.
        with self.assertRaisesRegex(paper.Stop, 'holds no run of this command to continue'):
            paper.produce(self.read_from, self.root / 'elsewhere', TEX, resume=True)

    def continued(self, script, after, again=None):
        """Stop a run with `script`, continue it with the sessions that do their work, and compare what was launched then."""
        self.stop(script)
        launched = len(self.calls())
        state = read_json(self.out / 'state.json')
        self.assertEqual(self.run_paper(again or good(), resume=True), 0)
        self.assertEqual(self.kinds(launched), after)
        return state

    def test_a_run_stopped_while_the_manuscript_is_settled_is_continued_with_the_repair(self):
        script = good()
        script['write:proof'] = [{'output/proof.tex': PROOF + '\\undefinedmacro\n'}]
        script['repair:typeset'] = [{}]
        again = good()
        again['repair:typeset'] = [{'output/proof.tex': PROOF}]
        state = self.continued(script, [('repair', 'typeset'), ('read', None), ('likeness', None), ('likeness', None), *COMPARED,
                                        *COVERED, *PLACED], again=again)
        self.assertEqual((state['done'], state['open']), ({}, []))  # no stage after the writing had been reached
        self.assertEqual(len(self.calls('write')), 3)

    def test_a_run_stopped_after_a_repair_of_a_wide_line_still_puts_the_parts_back_when_it_is_continued(self):
        script = good()
        wide = PROOF + '\\[ a = b \\] % wide\n'
        script['write:proof'] = [{'output/proof.tex': wide}]
        # The repair of the wide line writes a macro that TeX does not know, and the session that is to repair the
        # typesetting leaves nothing, twice: the run stops with the part as the repair of the wide line left it.
        script['repair:wide'] = [{'output/proof.tex': PROOF + '\\undefinedmacro\n'}]
        script['repair:typeset'] = [{}]
        self.stop(script)
        self.assertEqual(self.part('proof'), PROOF + '\\undefinedmacro\n')
        # The continued run repairs the typesetting up to its bound, and the macro stays. The part is then put back
        # as it was typeset before the repair of the wide line, as in a run that was not stopped, and the run goes
        # on to its end with that line reported.
        again = good()
        again['repair:typeset'] = [{'output/proof.tex': PROOF + f'\\undefinedmacro % attempt {n}\n'} for n in range(9)]
        self.assertEqual(self.run_paper(again, resume=True), 2)
        self.assertEqual(len(self.calls('repair')), 3 + paper.REPAIR_ROUNDS)
        self.assertEqual([e['parts'] for e in self.events('repair undone')], [['proof']])
        self.assertEqual(self.part('proof'), wide)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], [item['check'] for item in end['open']]), ('open_findings', [paper.WIDE]))
        self.assertTrue((self.out / 'paper.pdf').is_file())
        self.assertFalse((self.out / 'typeset' / 'parts').exists())

    def test_a_run_stopped_after_a_repair_of_what_a_reader_found_still_puts_the_parts_back_when_it_is_continued(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps(FOUND)}]
        broken = TOOLS.replace('Expand the right-hand side.', 'Expand. \\undefinedmacro')
        # The repair of what the reader found writes a macro that TeX does not know, and the session that is to repair
        # the typesetting leaves nothing, twice: the run stops with the part as the first repair left it. The parts as
        # they stood before that repair are files of the run.
        script['repair:reading'] = [{'output/tools.tex': broken, 'output/response.json': answered('The expansion is written out.')}]
        script['repair:typeset'] = [{}]
        self.stop(script)
        self.assertEqual(self.part('tools'), broken)
        self.assertEqual((self.out / 'typeset' / 'parts' / 'tools.tex').read_text(encoding='utf-8'), TOOLS)
        # The continued run repairs the typesetting up to its bound, and the macro stays. The part is then put back as
        # it stood before the repair of what the reader found, as in a run that was not stopped, and the stage of the
        # reading is made again from its start, on the text as it was.
        again = good()
        again['repair:typeset'] = [{'output/tools.tex': broken + f'% attempt {n}\n'} for n in range(9)]
        launched = len(self.calls())
        self.assertEqual(self.run_paper(again, resume=True), 0)
        self.assertEqual(self.kinds(launched), [('repair', 'typeset')] * paper.REPAIR_ROUNDS
                         + [('read', None), ('likeness', None), ('likeness', None), *COMPARED, *COVERED])
        self.assertEqual([e['parts'] for e in self.events('repair undone')], [['tools']])
        self.assertEqual(self.part('tools'), TOOLS)
        self.assertFalse((self.out / 'typeset' / 'parts').exists())
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))

    def test_a_run_stopped_in_the_first_reading_is_continued_with_that_reading_and_with_no_failure_of_an_earlier_settling(self):
        script = good()
        script['read'] = [{}]
        self.stop(script)
        launched = len(self.calls())
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['done'], state['open']), ({}, []))
        # A run that has not come to its end has no list of open findings to act on.
        with self.assertRaisesRegex(paper.Stop, r'has no final list of findings\..*continue with --resume\.'):
            self.run_paper(good(), open_findings='all')
        # A run that ended between a settling that failed and the record of its stage has that failure in its state.
        # The manuscript passes when the run is continued, so nothing of it is left.
        state['open'] = [{'check': paper.TYPESETTING, 'after_repairs': paper.REPAIR_ROUNDS, 'problems': ['an error']}]
        write_json(self.out / 'state.json', state)
        self.assertEqual(self.run_paper(good(), resume=True), 0)
        self.assertEqual(self.kinds(launched), [('read', None), ('likeness', None), ('likeness', None), *COMPARED, *COVERED])
        self.assertEqual((len(self.calls('plan')), len(self.calls('write'))), (1, 3))
        # The readings are counted over the run and its continuation.
        self.assertEqual([e['round'] for e in self.events('reading')], [2])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))

    def test_a_run_stopped_in_the_readings_beside_real_papers_makes_them_again_and_not_the_reading_before(self):
        script = good()
        # The first of these readings finds a departure, which is repaired; the second leaves nothing.
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))}, {}]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + 'Version 0 of the introduction.\n',
                                      'output/response.json': answered('The opening is rewritten.')}]
        # The continuation finds no departure. The repair of the stopped run had rewritten the introduction, which
        # the state recorded when it happened, so the manuscript is read by itself again all the same.
        state = self.continued(script, [('likeness', None), ('likeness', None), ('read', None), *COMPARED, *COVERED, *PLACED])
        self.assertEqual((state['done'], state['rewritten']), ({'reading': True}, True))
        self.assertEqual(len(self.calls('read')), 2)
        reread = self.calls('read')[-1]
        self.assertIn('Version 0 of the introduction.', (self.folder(reread) / 'paper.tex').read_text(encoding='utf-8'))
        final = read_json(self.out / 'state.json')
        self.assertEqual((final['done'], final['rewritten']),
                         ({'reading': True, 'likeness': True, 'rereading': True, 'comparison': True, 'resolve': True,
                           'coverage': True, 'placement': True}, False))
        self.assert_event_fields('end', -1, status='complete', open=[])

    def test_a_run_stopped_in_the_reading_after_those_readings_is_continued_with_it(self):
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))},
                              {'output/likeness.json': json.dumps(LIKE)}]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + 'Version 0 of the introduction.\n',
                                      'output/response.json': answered('The opening is rewritten.')}]
        script['read'] = [{'output/reading.json': json.dumps(CLEAN)}, {}]
        state = self.continued(script, [('read', None), *COMPARED, *COVERED, *PLACED])
        self.assertEqual((state['done'], state['rewritten']), ({'reading': True, 'likeness': True}, True))
        self.assertEqual(len(self.calls('likeness')), 3)

    def test_a_run_stopped_in_the_comparison_is_continued_with_the_comparison_of_every_section(self):
        script = good()
        script['compare:tools'] = [{}]
        state = self.continued(script, COMPARED + COVERED)
        self.assertEqual(state['done'], {'reading': True, 'likeness': True, 'rereading': True})
        self.assert_standard_comparisons()

    def test_a_run_stopped_after_a_repair_of_a_statement_reads_the_manuscript_before_it_compares_again(self):
        script = good()
        differs = [dict(row) for row in SAME]
        differs[2].update(verdict='differs', difference='The manuscript has k^2 + 2k = (k + 1)^2.')
        script['write:tools'] = [{'output/tools.tex': TOOLS.replace('k^2 + (2k + 1)', 'k^2 + 2k')}]
        script['compare:tools'] = [{'output/comparison.json': json.dumps(differs[1:])}]
        script['repair:comparison'] = [{'output/tools.tex': TOOLS, 'output/response.json': answered('The term 1 is restored.')}]
        script['read'] = [{'output/reading.json': json.dumps(CLEAN)}, {}]  # the reading after the repair leaves nothing
        state = self.continued(script, [('read', None), *COMPARED, *COVERED, *PLACED])
        self.assertEqual((state['done'], state['rewritten']), ({'reading': True, 'likeness': True, 'rereading': True}, True))
        self.assertEqual((self.out / 'parts/tools.tex').read_text(encoding='utf-8'), TOOLS)
        self.assert_standard_comparisons()
        self.assert_event_fields('end', -1, status='complete', open=[])

    def test_a_run_stopped_in_the_repair_after_the_last_reading_makes_that_repair_again_and_not_the_readings(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION, BASE]})}]
        script['repair:narrow-reading-tools'] = [{'output/tools.tex': TOOLS_BOTH, 'output/response.json': answers('revised')}]
        script['repair:narrow-reading-proof'] = [{}]  # the session of the other section leaves nothing, twice
        again = good()
        again['repair:narrow-reading-tools'] = script['repair:narrow-reading-tools']
        again['repair:narrow-reading-proof'] = [{'output/proof.tex': PROOF_BASED, 'output/response.json': answers('revised')}]
        again['changes'] = [{'output/verdicts.json': verdicts(
            [(True, [1], 'Read.'), (True, [1], 'Read.'), (True, [2], 'Read.')], [(1, True, ''), (2, True, '')])}]
        with patch('paper.READING_ROUNDS', 1):
            self.stop(script)
            launched = len(self.calls())
            # The state says that the repair is under way, with the findings it takes up, and <out>/narrow keeps the
            # parts as the reader read them; the section whose session came to its end is changed already.
            state = read_json(self.out / 'state.json')
            self.assertEqual((state['done'], state['narrow']['step'], [f['number'] for f in state['narrow']['findings']],
                              [f['finding'] for f in state['narrow']['findings']]), ({}, 'repair', [1, 2], [EXPANSION, BASE]))
            self.assertEqual(state['open'], [{'check': paper.READING, 'after_repairs': 0, 'problems': [EXPANSION, BASE]}])
            self.assertEqual((self.part('tools'), (self.out / 'narrow/before/tools.tex').read_text(encoding='utf-8')),
                             (TOOLS_BOTH, TOOLS))
            code, said = self.said(['--resume', '--dry-run', '--tex', *TEX])
            self.assertEqual(code, 0)
            self.assertIn('The run paused during a narrow repair of 2 findings, at the step "repair"', said)
            self.assertEqual(len(self.calls()), launched)
            self.assertEqual(self.run_paper(again, resume=True), 0)
        # The repair is made again from the text that was read, by the sessions of both sections, and is followed by
        # the reading of the changes. The manuscript is not read by itself again.
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-reading-tools'), ('repair', 'narrow-reading-proof'),
                                                ('changes', None), ('likeness', None), ('likeness', None), *COMPARED, *COVERED, *PLACED])
        tools = self.calls()[launched]
        self.assertEqual((self.folder(tools) / 'parts/tools.tex').read_text(encoding='utf-8'), TOOLS)
        self.assertEqual((self.part('tools'), self.part('proof')), (TOOLS_BOTH, PROOF_BASED))
        self.assertEqual([e['round'] for e in self.events('reading')], [1])
        final = read_json(self.out / 'state.json')
        self.assertEqual((final['done'], final['narrow'], final['open']),
                         ({'reading': True, 'likeness': True, 'rereading': True, 'comparison': True, 'resolve': True,
                           'coverage': True, 'placement': True}, None, []))
        self.assertEqual([e['status'] for e in self.events('end')], ['failed', 'complete'])
        self.assertFalse((self.out / 'narrow').exists())

    def test_a_run_stopped_in_the_reading_of_the_changes_is_continued_with_that_reading(self):
        script = good()
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))}]
        script['repair:narrow'] = [{'output/abstract.tex': 'The sum of the first $n$ odd numbers is $n^2$.\n',
                                    'output/response.json': answered('The abstract is shortened.')}]
        script['changes'] = [{}]
        again = good()
        again['changes'] = [{'output/verdicts.json': verdicts([(False, [1], 'The abstract no longer says what $n$ is.')],
                                                              [(1, True, '')])}]
        again['resolve'] = keeps(1)
        with patch('paper.LIKENESS_ROUNDS', 1):
            message = self.stop(script)
            self.assertIn('No usable output for changes', message)
            launched = len(self.calls())
            state = read_json(self.out / 'state.json')
            self.assertEqual((state['done'], state['narrow']['step'], state['narrow']['response']),
                             ({'reading': True}, 'read', [{'finding': 1, 'action': 'revised', 'note': 'The abstract is shortened.'}]))
            self.assertEqual(self.run_paper(again, resume=True), 0)
        # Neither the readings beside real papers nor the repair are made again.
        self.assertEqual(self.kinds(launched), [('changes', None), *COMPARED, ('resolve', None), *COVERED])
        self.assertEqual(len(self.calls('likeness')), 1)
        self.assertEqual(self.part('abstract'), ABSTRACT)
        self.assertEqual(self.events('end')[-1]['kept'], kept_by_resolve(paper.LIKENESS, {
            **departure('The abstract says more than theirs.'),
            'open_because': paper.UNDONE + 'The abstract no longer says what $n$ is.'}))
        self.assertIn(ABSTRACT.strip(), (self.out / 'paper.tex').read_text(encoding='utf-8'))

    def test_what_a_reader_finds_goes_to_the_sections_it_names_and_the_rest_to_one_session_after_them(self):
        script = good()
        first = {**CLEAN, 'findings': [
            {'where': 'Lemma 2.2', 'section': 'sec:tools', 'quote': 'Expand the right-hand side.', 'problem': 'Not carried out.'},
            {'where': 'the title', 'section': '', 'quote': '', 'problem': 'The title names no result.'},
            {'where': 'the abstract', 'section': 'abstract', 'quote': ABSTRACT_QUOTE, 'problem': 'The range of n is missing.'},
            {'where': 'Lemma 2.1', 'section': 'Section 2', 'quote': 'exceeds', 'problem': 'By how much is not derived.'}]}
        second = {**CLEAN, 'findings': [{'where': 'the proof', 'section': 'sec:proof', 'quote': 'By induction on $n$.',
                                         'problem': 'The base case is not named.'}]}
        script['read'] = [{'output/reading.json': json.dumps(report)} for report in (first, second, CLEAN)]
        script['repair:reading-intro'] = [{'output/abstract.tex': ABSTRACT + 'Here $n$ is a natural number.\n',
                                           'output/response.json': answers('revised')}]
        script['repair:reading-tools'] = [{'output/tools.tex': TOOLS.replace('Expand the right-hand side.', 'Expand, written out.'),
                                           'output/proof.tex': 'A session of one section does not change another.\n',
                                           'output/response.json': answers('revised', 'kept')}]
        script['repair:reading-proof'] = [{'output/proof.tex': PROOF.replace('By induction on $n$.', 'By induction on $n$ from $0$.'),
                                           'output/response.json': answers('revised')}]
        script['repair:reading'] = [{'output/response.json': answers('kept')}, {'output/response.json': '[]'}]
        self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(self.kinds(4), [
            ('read', None), ('repair', 'reading-intro'), ('repair', 'reading-tools'), ('repair', 'reading'),
            ('read', None), ('repair', 'reading-proof'), ('repair', 'reading'),
            ('read', None), ('likeness', None), ('likeness', None), *COMPARED, *COVERED, *PLACED])
        intro, tools, whole, proof, last = self.calls('repair')
        found = lambda call: read_json(self.folder(call) / 'findings.json')
        # Each session of a section has the findings of that section, in the order of the report, and what the reader
        # understood; the abstract goes with the introduction.
        self.assertEqual([f['where'] for f in found(intro)['findings']], ['the abstract'])
        self.assertEqual([f['where'] for f in found(tools)['findings']], ['Lemma 2.2', 'Lemma 2.1'])
        self.assertEqual(found(tools)['understanding'], CLEAN['understanding'])
        # It has the brief and the papers of its section and may change that section only.
        self.assertTrue({'brief.md', 'paper.tex', 'parts/tools.tex', 'study.md', *RECORD_FILES} <= set(tools['given']))
        self.assertEqual(sorted(name for name in tools['given'] if name.startswith('parts/')), ['parts/tools.tex'])
        self.assertEqual(sorted(name for name in intro['given'] if name.startswith('parts/')),
                         ['parts/abstract.tex', 'parts/intro.tex'])
        self.assertEqual((self.given(intro), self.given(tools)), (['alpha', 'beta'], ['delta', 'gamma']))
        self.assertEqual((self.folder(tools) / 'brief.md').read_text(encoding='utf-8'),
                         paper.render_brief(self.materials(), PLAN, PLAN['sections'][1]))
        self.assertIn('Repair only "Preliminaries" (section `tools`).', tools['prompt'])
        self.assertIn('Limit your edits to the contents of `parts/tools.tex`.', tools['prompt'])
        self.assertIn('Write the full text of each changed part to its corresponding file (`output/tools.tex`).', tools['prompt'])
        self.assertIn('Write the full text of each changed part to its corresponding file (`output/intro.tex` and '
                      '`output/abstract.tex`).', intro['prompt'])
        self.assertIn('Another session compares that understanding with the research', tools['prompt'])
        self.assertEqual((self.out / 'parts/proof.tex').read_text(encoding='utf-8'),
                         PROOF.replace('By induction on $n$.', 'By induction on $n$ from $0$.'))
        # What names no section goes to one session after the others, with the manuscript as they left it. That
        # session also compares what the reader understood with the research, so it follows every such reading.
        self.assertEqual([f['where'] for f in found(whole)['findings']], ['the title'])
        self.assertEqual(found(whole)['section_notes'],
                         [{'section': 'tools', 'reported': first['findings'][3], 'note': 'kept 2'}])
        self.assertNotIn('section_notes', found(tools))
        self.assertFalse(any('findings.json' in call['given'] for call in self.calls('read')))
        tex = (self.folder(whole) / 'paper.tex').read_text(encoding='utf-8')
        self.assertIn('Here $n$ is a natural number.', tex)
        self.assertIn('Expand, written out.', tex)
        self.assertTrue({'plan.json', 'parts/intro.tex', 'parts/tools.tex', 'parts/proof.tex', *RECORD_FILES} <= set(whole['given']))
        self.assertNotIn('brief.md', whole['given'])
        self.assertIn('Compare the reader\'s understanding with `root.md`, the outline and the records', whole['prompt'])
        self.assertEqual(found(last), {'understanding': CLEAN['understanding'], 'findings': []})
        self.assertIn('an empty array when there is no finding', last['prompt'])
        # The log has one repair for each reading, with the answers in the order of the findings as they were reported.
        one, two = self.events('repair')
        self.assertEqual([(r['finding'], r['action'], r['note']) for r in one['response']],
                         [(1, 'revised', 'revised 1'), (2, 'kept', 'kept 1'), (3, 'revised', 'revised 1'), (4, 'kept', 'kept 2')])
        self.assertEqual(one['sessions'], [{'section': 'intro', 'findings': [3], 'changed': ['abstract']},
                                           {'section': 'tools', 'findings': [1, 4], 'changed': ['tools']},
                                           {'section': None, 'findings': [2], 'changed': []}])
        self.assertEqual((one['changed'], two['changed']), (['abstract', 'tools'], ['proof']))
        self.assertEqual(two['sessions'], [{'section': 'proof', 'findings': [1], 'changed': ['proof']},
                                           {'section': None, 'findings': [], 'changed': []}])
        # The readers are asked for the section of each place.
        for call in self.calls('read') + self.calls('likeness'):
            self.assertIn('Set "section" to the label immediately after the relevant section heading', call['prompt'])

    def test_the_statements_of_a_section_are_compared_with_the_records_of_their_elements(self):
        script = good()
        differs = [dict(row) for row in SAME]
        differs[2].update(verdict='differs', difference='The manuscript has k^2 + 2k = (k + 1)^2.')
        script['write:tools'] = [{'output/tools.tex': TOOLS.replace('k^2 + (2k + 1)', 'k^2 + 2k')}]
        # The first session for the section answers for the statements of the whole paper, which is not its task.
        script['compare:tools'] = [{'output/comparison.json': json.dumps(differs)},
                                   {'output/comparison.json': json.dumps(differs[1:])},
                                   {'output/comparison.json': json.dumps(SAME[1:])}]
        script['repair:comparison-tools'] = [{'output/tools.tex': TOOLS, 'output/response.json': answered('The term 1 is restored.')}]
        self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(self.kinds(7), [('compare', 'intro'), ('compare', 'tools'), ('compare', 'tools'),
                                         ('repair', 'comparison-tools'), ('read', None), *COMPARED, *COVERED, *PLACED])
        intro, tools, again = self.calls('compare')[:3]
        self.assert_independent_retry(again, 'one object for each entry of statements.json, in their order')
        # A session has the statements of its section, the records of their elements in full, and what those mention.
        self.assertEqual(tools['given'], sorted(['paper-method.md', 'paper.tex', 'prompt.txt', 'records.md', 'session.json',
                                                 'statements.json', 'elements.md'] + RECORD_FILES[3:]))
        # Of the method it has the sections by which it judges.
        method = (self.folder(tools) / 'paper-method.md').read_text(encoding='utf-8')
        self.assertEqual([line[3:] for line in method.splitlines() if line.startswith('## ')],
                         ['When one element can replace another', 'Matching a numbered statement to its declaration'])
        statements = read_json(self.folder(tools) / 'statements.json')
        self.assertEqual([s['label'] for s in statements], ['lem:increasing', 'lem:square'])
        self.assertEqual([s['label'] for s in read_json(self.folder(intro) / 'statements.json')], ['thm:main'])
        self.assertIn('k^2 + 2k = (k + 1)^2', statements[1]['paper_statement'])
        self.assertIn('k^2 + (2k + 1) = (k + 1)^2', statements[1]['record_statement'])
        records = (self.folder(tools) / 'records.md').read_text(encoding='utf-8')
        stated, mentioned = records.split('\n## Dependencies of the assigned statements\n')
        self.assertEqual([line for line in stated.splitlines() if line.startswith('### ')],
                         ['### `Small.oddSum_mono`', '### `Small.sq_step`'])
        self.assertIn('**Proof.**\n\nExpand $(k + 1)^2$ by `Small.expand`.', stated)
        self.assertIn('### `Small.oddSum`', mentioned)
        self.assertIn('Shared notation: $S_n$ denotes the sum of the first $n$ odd numbers.', mentioned)
        self.assertIn('Compare the numbered statements assigned to you in "Preliminaries" against their elements.', tools['prompt'])
        self.assertRegex(tools['prompt'], r'This section occupies lines \d+ to \d+\.')
        # The statement that differs is corrected by the session of its section, which has the brief of the section.
        repair = self.calls('repair')[0]
        self.assertEqual(read_json(self.folder(repair) / 'findings.json'), [{'label': 'lem:square', 'difference': differs[2]['difference']}])
        self.assertTrue({'brief.md', 'parts/tools.tex'} <= set(repair['given']))
        self.assertIn('adjust the proof and any uses in this section as necessary', repair['prompt'])
        self.assertEqual(self.events('repair')[0]['sessions'], [{'section': 'tools', 'findings': [1], 'changed': ['tools']}])
        self.assertEqual([len(e['differing']) for e in self.events('comparison')], [1, 0])
        # The repair changed a statement and may have adjusted its proof, so the manuscript was read by itself
        # again before its statements were compared once more: that reader had the statement as the repair left it.
        reread = self.calls('read')[-1]
        self.assertIn('k^2 + (2k + 1)', (self.folder(reread) / 'paper.tex').read_text(encoding='utf-8'))
        rows = self.assert_standard_comparisons()['statements']
        self.assertIn('k^2 + (2k + 1)', rows[2]['paper_statement'])

    def test_a_dry_run_of_a_new_paper_launches_nothing_and_writes_nothing(self):
        write_json(self.scenario / 'script.json', good())
        (self.exemplars / 'gamma.tex').unlink()
        code, said = self.said(['--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        for words in ('Dry run: no session is launched and nothing is written.',
                      'Production would fetch these missing or mismatched articles: gamma.',
                      'The materials contain 7 elements.',
                      'The next session plans the paper. Input sizes in bytes:',
                      'materials-digest.md, which it reads in full',
                      'elements/, 7 records, available for the planner to consult'):
            self.assertIn(words, said)
        self.assertFalse(self.out.exists())
        self.assertFalse((self.scenario / 'calls.json').exists())
        self.assertFalse((self.exemplars / 'runs.txt').exists())
        # The options that do not go together are refused, each for its own reason.
        with patch('builtins.print') as shown:
            self.assertEqual(paper.main([str(self.read_from), '--out', str(self.out), '--typeset-only', '--resume']), 1)
            self.assertEqual(paper.main([str(self.read_from), '--out', str(self.out), '--parallel', '0']), 1)
        first, second = (call.args[0] for call in shown.call_args_list)
        self.assertIn('Use --typeset-only on a finished manuscript without --resume or --dry-run.', first)
        self.assertIn('--parallel requires a positive number of concurrent sessions.', second)

    def test_a_command_given_while_another_is_at_work_in_the_folder_is_refused_and_a_dry_run_is_not(self):
        # A command that is at work holds the lock beside the folder of the run. It is held here as that command holds it.
        lock = self.out.with_name('paper.lock')
        with command_sessions.alone(self.out):
            code, said = self.said(['--tex', *TEX])
            self.assertEqual(code, 1)
            self.assertIn('another command is at work in', said)
            self.assertFalse(self.out.exists())
            self.assertFalse((self.scenario / 'calls.json').exists())
            self.assertTrue(lock.is_file())  # the refused command left the lock of the other alone
            # A dry run writes nothing, so it is not refused.
            self.assertEqual(self.said(['--dry-run', '--tex', *TEX])[0], 0)
        if sys.platform == 'win32':
            self.assertFalse(lock.exists())
        else:
            self.assertTrue(lock.is_file())
        with command_sessions.alone(self.out):
            self.assertTrue(lock.is_file())


class OpenFindingsTests(PaperCase):
    """A run that came to its end, taken up again with --open-findings.

    Most of these tests start from the run of `leave_open`, which leaves three findings open: a statement
    that differs from its element, and two sentences of the running text that no element covers. The option
    acts on the findings that are chosen, and after a pass it compares the running text of the sections that
    the pass changed."""

    # The difference is longer than a line of a terminal: the list of the open findings gives it whole.
    DIFFERENCE = ('The manuscript has k^2 + 2k = (k + 1)^2. The element has k^2 + (2k + 1) = (k + 1)^2, so the statement '
                  'of the manuscript fails at every natural number k: its left-hand side is smaller by one than its '
                  'right-hand side. The term 1 was lost when the second summand was written without its parentheses, '
                  'and the proof below the statement still expands the square with that term.')
    # The sentence at the end of the introduction that no element covers, and what the session that compares the
    # running text of the introduction reports of it. A session writes what it likes, and this report holds a
    # character that ASCII lacks.
    EVEN = 'Moreover $S_n$ is even whenever $n$ is even.'
    PARITY = {'entry': 4, 'quote': EVEN, 'asserts': 'The sums of an even number of terms are even.',
              'nearest': 'Small.root', 'difference': 'No element speaks of parity: the root gives S_n = n² alone.'}
    PARITY_REPORTED = {'where': 'the running text of the section "Introduction"', 'section': 'sec:intro',
                       'quote': EVEN, 'asserts': PARITY['asserts'], 'nearest': PARITY['nearest'],
                       'difference': PARITY['difference']}
    REASON = 'The bound is the content of Lemma 2.1.'

    def leave_open(self):
        """A run that ends with a statement that differs from its element after the bounded comparisons, and with
        a sentence at the end of the introduction and one at the end of the section `tools` that no element
        covers and that the repair kept; the number of sessions it launched."""
        # The section `tools` ends with the sentence that no element covers (asserting), and its second lemma
        # differs from its element.
        self.off = TOOLS_SHARP.replace('k^2 + (2k + 1)', 'k^2 + 2k')
        script = asserting(kept=self.REASON)
        differs = [dict(row) for row in SAME]
        differs[2].update(verdict='differs', difference=self.DIFFERENCE)
        script['write:intro'] = [{'output/intro.tex': INTRO + '\n' + self.EVEN + '\n', 'output/abstract.tex': ABSTRACT}]
        script['write:tools'] = [{'output/tools.tex': self.off}]
        script['compare:tools'] = [{'output/comparison.json': json.dumps(differs[1:])}]
        script['repair:comparison'] = [{'output/response.json': answered('The statement is that of the record.', 'kept')}]
        script['cover:intro'] = [{'output/coverage.json': json.dumps([self.PARITY])}]
        self.taken_up('findings left open', lambda: self.assertEqual(self.run_paper(script), 2))
        self.kept = paper.KEPT + self.REASON
        self.left = [{'check': paper.COMPARISON, 'after_repairs': paper.COMPARISON_ROUNDS - 1,
                      'problems': [{'label': 'lem:square', 'difference': self.DIFFERENCE}]},
                     {'check': paper.COVERAGE, 'after_repairs': 1,
                      'problems': [{**self.PARITY_REPORTED, 'open_because': self.kept}, {**REPORTED, 'open_because': self.kept}]}]
        self.assertEqual(self.events('end')[-1]['open'], self.left)
        return len(self.calls())

    def tree(self):
        return sorted((path.relative_to(self.out).as_posix(), path.stat().st_mtime_ns) for path in self.out.rglob('*'))

    def test_the_open_findings_of_a_finished_run_are_listed_and_the_chosen_ones_are_acted_on(self):
        launched = self.leave_open()
        # The dry run lists the open findings with their numbers, the check each comes from and the place it points
        # to. It launches nothing and writes nothing.
        before = self.tree()
        code, said = self.said(['--open-findings', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        for words in ('Dry run: no session is launched and nothing is written.',
                      'finished (open_findings) with 3 open findings',
                      'all numbered statements',
                      'as in --open-findings 2,5-7',
                      f'{paper.COMPARISON}: 1 open after 1 repair.',
                      '    1. the statement with \\label{lem:square}', '       difference: ' + self.DIFFERENCE,
                      f'{paper.COVERAGE}: 2 open after 1 repair.',
                      '    2. the running text of the section "Introduction" [part intro]', '       quote: ' + self.EVEN,
                      '       open because: ' + self.kept,
                      '    3. the running text of the section "Preliminaries" [part tools]'):
            self.assertIn(words, said)
        self.assertEqual((self.tree(), len(self.calls())), (before, launched))
        # Acting on the third finding alone: the session of its section repairs it narrowly, and a session reads the change.
        cut = self.off.replace('\n' + SHARP + '\n', '')
        script = good()
        script['compare:tools'] = [{'output/comparison.json': json.dumps(
            [SAME[1], {**SAME[2], 'verdict': 'differs', 'difference': self.DIFFERENCE}])}]
        script['repair:narrow-coverage-tools'] = [{'output/tools.tex': cut, 'output/response.json': answered('The sentence is cut.')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [3], 'Nothing after it rests on the sentence.')], [(3, True, '')])}]
        self.assertEqual(self.run_paper(script, open_findings='3'), 2)
        # The pass changed the section `tools`, so its running text is compared with the elements afterwards.
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-coverage-tools'), ('changes', None), *COMPARED, ('cover', 'tools'), *PLACED])
        repair = self.calls()[launched]
        self.assertEqual(read_json(self.folder(repair) / 'findings.json'), [{**REPORTED, 'open_because': self.kept}])
        self.assertIn('Keep this repair narrow. Change only the passages named in the findings', repair['prompt'])
        self.assertIn('Where "open_because" appears, it explains why the finding remains open.', repair['prompt'])
        self.assertEqual(self.part('tools'), cut)
        # The findings that were not chosen are open as they were; the one that was acted on is closed.
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('open_findings', [self.left[0], {
            'check': paper.COVERAGE, 'after_repairs': 2, 'problems': [{**self.PARITY_REPORTED, 'open_because': self.kept}]}]))
        self.assert_event_fields('open findings', 0, chosen=[3], listed=3)
        # The changed context was checked, and the reader confirmed the same difference.
        self.assertEqual(len(self.events('comparison')), paper.COMPARISON_ROUNDS + 1)
        self.assertEqual(read_json(self.out / 'state.json')['narrow'], None)
        launched = len(self.calls())
        # Acting on all that is left: the statement that differs, which the session of its section corrects, and the
        # sentence of the introduction, which the session of that section cuts. The changes are read, the changed
        # statement is compared, and the running text of both sections is compared with the elements.
        script = good()
        script['repair:narrow-comparison-tools'] = [{'output/tools.tex': TOOLS, 'output/response.json': answers('revised')}]
        script['repair:narrow-coverage-intro'] = [{'output/intro.tex': INTRO, 'output/response.json': answers('revised')}]
        script['changes'] = [{'output/verdicts.json': verdicts(
            [(True, [2], 'Nothing after it rests on the sentence.'), (True, [1], 'Read with its proof.')], [(1, True, ''), (2, True, '')])}]

        self.assertEqual(self.run_paper(script, open_findings='all'), 0)
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-comparison-tools'), ('repair', 'narrow-coverage-intro'),
                                                ('changes', None), *COMPARED, ('cover', 'intro'), ('cover', 'tools'),
                                                *PLACED])
        corrected = self.calls()[launched]
        self.assertEqual(read_json(self.folder(corrected) / 'findings.json'), [{'label': 'lem:square', 'difference': self.DIFFERENCE}])
        self.assertIn('Keep this repair narrow. Change only the passages named in the findings', corrected['prompt'])
        self.assertNotIn('The whole manuscript is read again after this repair.', corrected['prompt'])
        given = read_json(self.folder(self.calls('changes')[-1]) / 'changes.json')
        self.assertEqual([(c['part'], c['findings']) for c in given['changes']], [('intro', [2]), ('tools', [1])])
        self.assertEqual([(f['finding'], f['check']) for f in given['findings']], [(1, paper.COMPARISON), (2, paper.COVERAGE)])
        # The reader checks both lemmas against the revised manuscript.
        compared = self.calls('compare')[-1]
        self.assertEqual([s['label'] for s in read_json(self.folder(compared) / 'statements.json')], list(LABELS[1:]))
        self.assertIn('lists only statements in this section without a current comparison', compared['prompt'])
        self.assert_event_fields('comparison', -1, statements=list(LABELS), differing=[])
        self.assert_standard_comparisons()
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual((self.part('intro'), self.part('tools')), (INTRO, TOOLS))
        self.assertTrue((self.out / 'paper.pdf').is_file())
        # Nothing is open now, and typesetting later reports the same.
        launched = len(self.calls())
        self.assertEqual(self.run_paper(good(), only=True), 0)
        self.assertEqual(self.events('end')[-1]['open'], [])
        self.assertEqual(len(self.calls()), launched)

    def test_a_statement_that_still_differs_after_its_repair_stays_open_and_typesetting_later_reports_what_is_open_now(self):
        launched = self.leave_open()
        script = good()
        # The session changes the statement, and the comparison of the changed statement still finds a difference.
        script['repair:narrow-comparison-tools'] = [{'output/tools.tex': self.off.replace('k^2 + 2k', 'k^2 + 2k + 0'),
                                                     'output/response.json': answers('revised')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], 'Read with its proof.')], [(1, True, '')])}]
        still = 'The manuscript has k^2 + 2k + 0 = (k + 1)^2.'
        script['compare:tools'] = [{'output/comparison.json': json.dumps([SAME[1], {**SAME[2], 'verdict': 'differs', 'difference': still}])}]
        # The pass changed the section `tools`, so its running text is compared once more, and the sentence at its
        # end is reported again.
        script['cover:tools'] = [{}, {'output/coverage.json': json.dumps([UNCOVERED])}]
        self.assertEqual(self.run_paper(script, open_findings='1'), 2)
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-comparison-tools'), ('changes', None), *COMPARED,
                                                ('cover', 'tools'), *PLACED])
        # It is not repaired again in the same pass: it is open with the difference that was found now. The sentences
        # that were not chosen are open as they were.
        end = self.events('end')[-1]
        self.assertEqual(end['open'], [{
            'check': paper.COMPARISON, 'after_repairs': paper.COMPARISON_ROUNDS,
            'problems': [{'label': 'lem:square', 'difference': still, 'open_because': paper.DIFFERS_NOW}]}, self.left[1]])
        # Typesetting later keeps what is open after this pass, and not what the run itself had left.
        self.assertEqual(self.run_paper(good(), only=True), 2)
        self.assertEqual(self.events('end')[-1]['open'], end['open'])

    def test_only_the_selected_statement_is_compared_if_this_pass_leaves_the_parts_unchanged(self):
        script = self.changed_while_typesetting_later()
        self.assertEqual(self.run_paper(script, open_findings='1'), 2)
        self.assertEqual(self.events('comparison')[-1]['statements'], [LABELS[0]])
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([row['comparison']['verdict'] for row in rows], ['same', 'not compared', 'not compared'])

    def test_a_statement_without_a_verdict_is_compared_and_one_that_differs_then_says_that_no_repair_followed(self):
        # A run without TeX, and a typesetting later whose repair of the LaTeX changes a lemma: the run then leaves
        # open that the present text of the lemma was not compared.
        script = self.changed_while_typesetting_later()
        self.assertEqual([item['check'] for item in self.events('end')[-1]['open']], [paper.UNCOMPARED])
        launched = len(self.calls())
        # Acting on it compares the statement, once. It differs, and it is open as a statement that was changed after
        # the comparisons had ended: no repair of this pass changed it, and none follows the comparison.
        late = 'The manuscript has the identity for positive $k$ only.'
        script['compare:tools'] = [{'output/comparison.json': json.dumps([SAME[1], {**SAME[2], 'verdict': 'differs', 'difference': late}])}]
        self.assertEqual(self.run_paper(script, open_findings='all'), 2)
        self.assertEqual(self.kinds(launched), COMPARED)
        self.assertEqual(self.events('end')[-1]['open'], [{
            'check': paper.COMPARISON, 'after_repairs': 0,
            'problems': [{'label': 'lem:square', 'difference': late, 'open_because': paper.DIFFERS_LATE}]}])

    def test_a_pass_over_open_findings_that_was_stopped_is_continued(self):
        launched = self.leave_open()
        script = good()
        script['repair:narrow-coverage-intro'] = [{'output/intro.tex': INTRO, 'output/response.json': answered('The sentence is cut.')}]
        script['repair:narrow-coverage-tools'] = [{'output/response.json': answered('The proof of the theorem uses the bound.', 'kept')}]
        script['changes'] = [{}]
        with self.assertRaises(paper.Stop):
            self.run_paper(script, open_findings='2-3')
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-coverage-intro'), ('repair', 'narrow-coverage-tools'),
                                                ('changes', None), ('changes', None)])
        self.assertEqual(self.events('end')[-1]['status'], 'failed')
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['narrow']['step'], state['narrow']['pass'], [f['number'] for f in state['narrow']['findings']]),
                         ('read', True, [2, 3]))
        launched = len(self.calls())
        # A pass that was stopped is neither begun again nor typeset; it is continued with --resume.
        with self.assertRaisesRegex(paper.Stop, 'has no final list of findings'):
            self.run_paper(script, open_findings='all')
        with self.assertRaisesRegex(paper.Stop, r'A pass on open findings in .* was interrupted\. Use --resume to '
                                                r'finish that pass before running --typeset-only\.'):
            self.run_paper(script, only=True)
        script['compare:tools'] = [{'output/comparison.json': json.dumps(
            [SAME[1], {**SAME[2], 'verdict': 'differs', 'difference': self.DIFFERENCE}])}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [2], 'Nothing after it rests on the sentence.')], [(2, True, '')])}]
        self.assertEqual(self.run_paper(script, resume=True), 2)
        # The repair is not made again: the changes are read, the running text of the section that changed is
        # compared, and the run ends anew. The statement that differs was not chosen and is open as it was; the
        # finding that the repair kept is open with the new reason.
        self.assertEqual(self.kinds(launched), [('changes', None), *COMPARED, ('cover', 'intro'), *PLACED])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('open_findings', [self.left[0], {
            'check': paper.COVERAGE, 'after_repairs': 2,
            'problems': [{**REPORTED, 'open_because': paper.KEPT + 'The proof of the theorem uses the bound.'}]}]))
        self.assertEqual(self.part('intro'), INTRO)
        self.assertEqual(read_json(self.out / 'state.json')['narrow'], None)
        self.assertFalse((self.out / 'narrow').exists())

    def test_the_listing_is_printed_where_the_output_cannot_encode_a_character_of_a_finding(self):
        # Output that is redirected is encoded as the system's locale has it, and a finding quotes what a session
        # wrote: the session that compared the introduction of this run with the elements wrote a character that
        # ASCII lacks. A character that the encoding lacks is printed as an escape, and the command ends as it
        # does otherwise.
        import io
        self.leave_open()
        shown = io.TextIOWrapper(io.BytesIO(), encoding='ascii', newline='\n')
        with patch('sys.stdout', shown):
            code = paper.main([str(self.read_from), '--out', str(self.out), '--open-findings', '--dry-run', '--tex', *TEX])
        shown.flush()
        self.assertEqual(code, 0)
        self.assertIn(b'       difference: No element speaks of parity: the root gives S_n = n\\xb2 alone.',
                      shown.buffer.getvalue())

    def test_the_end_of_a_run_is_printed_where_the_output_cannot_encode_a_character_of_the_folder(self):
        # The command names the folder of the run when it ends, and the name of a folder can hold a character that
        # the encoding of redirected output lacks. The name is printed with an escape, and the exit code is that of
        # the run and not that of a command that failed.
        import io
        self.taken_up('complete', lambda: self.assertEqual(self.run_paper(good()), 0))
        folder = self.out.rename(self.out.with_name('paper²'))
        shown = io.TextIOWrapper(io.BytesIO(), encoding='ascii', newline='\n')
        with patch('command_sessions.worker_command', side_effect=self.command), patch('sys.stdout', shown):
            code = paper.main([str(self.read_from), '--out', str(folder), '--typeset-only', '--tex', *TEX])
        shown.flush()
        self.assertEqual(code, 0)
        self.assertIn(b'paper\\xb2', shown.buffer.getvalue())

    def test_a_run_without_open_findings_and_a_folder_without_a_run_are_refused(self):
        self.taken_up('complete', lambda: self.assertEqual(self.run_paper(good()), 0))
        launched = len(self.calls())
        with self.assertRaisesRegex(paper.Stop, r'finished \(complete\) with no open findings\.'):
            self.run_paper(good(), open_findings='all')
        code, said = self.said(['--open-findings', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 1)
        self.assertIn('paper.py: The run in', said)
        self.assertIn('finished (complete) with no open findings.', said)
        # The option goes with neither --resume nor --typeset-only, and its numbers are those of the list.
        for arguments in (['--open-findings', '--resume'], ['--open-findings', '2', '--typeset-only']):
            code, said = self.said(arguments)
            self.assertEqual(code, 1)
            self.assertIn('Use --open-findings without --typeset-only or --resume.', said)
        self.assertEqual(len(self.calls()), launched)
        # A folder without a run has no list of open findings.
        with self.assertRaisesRegex(paper.Stop, r'lacks files required for a finished run\.'):
            paper.act_on_open(self.read_from, self.root / 'elsewhere', TEX)

    def test_the_numbers_given_are_those_of_the_list(self):
        launched = self.leave_open()
        outside = 'the run has 3 open findings, numbered from 1 to 3'
        for wrong, reason in (('4', outside), ('0', outside),
                              ('tools', 'takes the numbers of the findings as its dry run lists them')):
            with self.assertRaisesRegex(paper.Stop, reason):
                self.run_paper(good(), open_findings=wrong)
        self.assertEqual(len(self.calls()), launched)
        self.assertEqual(self.events('end')[-1]['open'], self.left)
        # As --resume does, the option refuses a canon that is no longer what the run began with, and says in what.
        materials = read_json(self.out / 'materials.json')
        materials['elements'][5]['proof'] = 'Another proof.'
        write_json(self.out / 'materials.json', materials)
        with self.assertRaisesRegex(paper.Stop, r'its open findings cannot be repaired from the records as they '
                                                r'are now\. Start a new run in a new folder\. Differences: '
                                                r'elements whose record or standing changed: Small\.sq_step'):
            self.run_paper(good(), open_findings='all')
        self.assertEqual(len(self.calls()), launched)


class TerminationTests(unittest.TestCase):
    def test_a_request_to_end_the_command_interrupts_it_as_ctrl_c_does(self):
        import signal
        # A handler that passes the signal over stands first, so that a command which no longer set its own would
        # fail this test and not end the process that runs the tests.
        previous = signal.signal(signal.SIGTERM, lambda number, frame: None)
        self.addCleanup(signal.signal, signal.SIGTERM, previous or signal.SIG_DFL)
        command_sessions.interrupt_on_termination()
        with self.assertRaises(KeyboardInterrupt):
            signal.raise_signal(signal.SIGTERM)


class SessionsTests(PaperCase):
    """The class that launches sessions, used by itself as another command of the skill uses it."""

    needs_collection = False

    def test_recovery_names_the_checked_output_even_if_a_later_session_was_stopped(self):
        sessions = paper.Sessions(self.instance, self.root / 'work')
        checked, stopped = [sessions.out / 'sessions' / f'{i}-write' for i in ('01', '02')]

        def launch(*args):
            folder = stopped if checked.exists() else checked
            (folder / 'output').mkdir(parents=True)
            sessions.event('session', folder=folder.relative_to(sessions.out).as_posix(), exit_code=0)
            return folder

        with patch.object(sessions, 'launch', side_effect=launch), \
                patch('command_sessions.stopped_by_safeguard', side_effect=[False, True]), \
                self.assertRaises(command_sessions.Unmade) as failed:
            sessions.session('write', 'Write.', {}, lambda output: sessions.load(output / 'part.json'), sessions.writer)
        self.assertIn('part.json was not written', str(failed.exception))
        self.assertIn(checked.as_posix(), failed.exception.todo)
        self.assertNotIn(stopped.as_posix(), failed.exception.todo)

    def test_an_independent_retry_cannot_read_a_previous_verdict_in_files_or_diagnostics(self):
        sessions = paper.Sessions(self.instance, self.root / 'work')
        original = {'source.md': 'Evidence'}
        marker = 'Earlier verdict: the result fails at zero.'
        for kind in ('read', 'likeness', 'changes', 'compare', 'cover', 'place', 'selection-read',
                     'records-compare', 'sources', 'draft-compare', 'history-read', 'package-read'):
            calls = []

            def launch(name, prompt, files, *args):
                folder = sessions.out / 'sessions' / f'{name}-{len(calls)}'
                (folder / 'output').mkdir(parents=True)
                calls.append((prompt, files))
                sessions.event('session', folder=folder.relative_to(sessions.out).as_posix(), exit_code=0)
                return folder

            def read(output):
                if len(calls) == 1:
                    (output / 'result.txt').write_text(marker, encoding='utf-8')
                    raise command_sessions.Unusable([marker])
                return 'checked'

            with self.subTest(kind=kind), patch.object(sessions, 'launch', side_effect=launch), \
                    patch('command_sessions.stopped_by_safeguard', return_value=False):
                self.assertEqual(sessions.session(kind, 'Assess.', original, read, sessions.assessor), 'checked')
                self.assertEqual(calls, [('Assess.', original), ('Assess.' + command_sessions.READ_AGAIN, original)])
                self.assertEqual(sessions.log[-2]['problems'], [marker])

    def test_sessions_are_launched_without_a_paper_with_servers_and_with_files_of_bytes(self):
        write_json(self.scenario / 'script.json', {'probe': [{'output/found.json': '{"found": 1}'},
                                                             {'output/found.json': '[]'},
                                                             {'output/found.json': '{"other": 1}'},
                                                             {'output/found.json': '{"found": 2}'}]})
        out = self.root / 'work'
        servers = {'literature': {'command': 'python', 'args': ['server.py']}}
        with patch('command_sessions.worker_command', side_effect=self.command):
            sessions = paper.Sessions(self.instance, out, parallel=3)
            self.assertEqual((sessions.instance, sessions.out, sessions.parallel, sessions.dry, sessions.gate, sessions.log),
                             (self.instance.resolve(), out.resolve(), 3, False, None, []))
            # The writer is the first of the models; the assessor is the first of the review role, or of the models.
            first = sessions.settings['models'][0]
            self.assertEqual((sessions.writer, sessions.assessor),
                             ({'model': first['model'], 'effort': first['effort']}, first))
            # A file of a session is a text or bytes, and bytes are written as they are.
            folder = sessions.launch('probe', 'Find it.', {'data/blob.bin': b'\x00\xff\r\n', 'note.md': 'A note.\n'},
                                     sessions.writer, 'one', servers)
            self.assertEqual(folder, out.resolve() / 'sessions' / '01-probe-one')
            self.assertEqual((folder / 'data' / 'blob.bin').read_bytes(), b'\x00\xff\r\n')
            self.assertEqual(read_json(folder / 'output' / 'found.json'), {'found': 1})

            # A task is given to another session, with the reasons, when a session leaves output that cannot be used:
            # output that `read` refuses, and output of another form than `read` expects, at which Python fails.
            def read(output):
                return paper.Sessions.load(output / 'found.json')['found']

            self.assertEqual(sessions.session('probe', 'Find it.', {}, read, sessions.writer, attempts=3, servers=servers), 2)
            self.assertEqual(sessions.side_by_side([lambda: 1, lambda: 2]), [1, 2])
        calls = self.calls()
        self.assertEqual([c['folder'] for c in calls], ['01-probe-one', '02-probe', '03-probe', '04-probe'])
        self.assertTrue({'data/blob.bin', 'note.md'} <= set(calls[0]['given']))
        self.assertIn('output/found.json must contain a JSON object', calls[2]['prompt'])
        self.assertIn('previous-output/found.json', calls[2]['given'])
        self.assertIn('The `previous-output/` folder contains text copies', calls[2]['prompt'])
        self.assertIn('Could not read the output (KeyError', calls[3]['prompt'])
        # Every session received the servers it was launched with, and the log is beside the sessions.
        self.assertEqual(self.servers, [servers] * 4)
        # Each was launched without the tools by which a session of the Claude CLI arranges to be called again later,
        # and with no other option.
        self.assertEqual(self.options, [{'withheld': ('ScheduleWakeup', 'CronCreate', 'CronDelete', 'CronList', 'Monitor')}] * 4)
        log = read_json(out / 'log.json')
        self.assertEqual([e['event'] for e in log],
                         ['session', 'session', 'check', 'session', 'check', 'session'])
        self.assertEqual([e['folder'] for e in log if e['event'] == 'check'],
                         ['sessions/02-probe', 'sessions/03-probe'])
        # With a review role in the settings, the assessor is its first model.
        self.configure(roles={'review': [{'model': 'claude/opus', 'effort': 'high'}]})
        self.assertEqual(paper.Sessions(self.instance, out).assessor, {'model': 'claude/opus', 'effort': 'high'})
        self.assertEqual(paper.Sessions(self.instance, out).count, 4)

    def test_a_cli_that_cannot_be_started_stops_the_command_and_gives_the_gate_back(self):
        gate = threading.BoundedSemaphore(1)
        sessions = paper.Sessions(self.read_from, self.root / 'work', gate=gate)
        missing = Command(provider_for_model(sessions.writer['model']), [str(self.root / 'no-such-cli')], self.root)
        with patch('command_sessions.worker_command', return_value=missing), \
                self.assertRaisesRegex(paper.Stop, 'the probe session could not be started'):
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        # The gate is free for the sessions of whoever shares it, and no session is recorded as run.
        self.assertTrue(gate.acquire(blocking=False))
        gate.release()
        self.assertEqual(sessions.log, [])

    def test_the_gate_is_held_while_a_session_runs_and_not_while_it_waits_for_a_usage_limit(self):
        write_json(self.scenario / 'script.json', {'probe': [{'output/done.txt': 'done'}]})
        seen = []

        class Gate:
            """Counts who holds it, as a semaphore would."""
            held, calls = 0, []

            def acquire(self, timeout=None):
                Gate.held += 1
                Gate.calls.append('acquire')
                return True

            def release(self):
                Gate.held -= 1
                Gate.calls.append('release')

        clock = Mock(wraps=time)
        clock.time.return_value = 1000.0
        limits = [{'reason': 'usage_limit', 'until': 1001.0}, None]

        def command(*arguments, **options):
            seen.append(('process', Gate.held, clock.time()))
            return self.command(*arguments, **options)

        def limit(*arguments, **options):
            seen.append(('limit', Gate.held, clock.time()))
            return limits.pop(0)

        def wait(seconds):
            self.assertEqual(Gate.held, 0)
            if clock.time() < 1001.0:
                self.assertGreater(seconds, 0)
            clock.time.return_value += seconds
            return False

        sessions = paper.Sessions(self.read_from, self.root / 'work', gate=Gate())
        process_wait = subprocess.Popen.wait
        waited = {}

        def wait_for_process(process, *args, **kwargs):
            waited.setdefault(process, set()).add(Gate.held)
            return process_wait(process, *args, **kwargs)

        # Only the provider wait advances this clock. Both CLI processes still run.
        with patch('command_sessions.worker_command', side_effect=command), \
                patch.object(subprocess.Popen, 'wait', wait_for_process), \
                patch('command_sessions.refusal', side_effect=limit), \
                patch('command_sessions.time', clock), patch.object(sessions.stopping, 'wait', side_effect=wait):
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        self.assertEqual(list(waited.values()), [{1}, {1}])
        self.assertEqual(seen, [('process', 1, 1000.0), ('limit', 0, 1000.0),
                                ('process', 1, 1001.0), ('limit', 0, 1001.0)])
        self.assertEqual(Gate.calls, ['acquire', 'release'] * 2)
        self.assertEqual([(e['refused'], e['refused_until'] is None) for e in sessions.log],
                         [('usage_limit', False), (None, True)])
        self.assertEqual(len(self.calls()), 2)
        # A semaphore is free again after a session, and a run of the paper command holds the gate it is given.
        gate = threading.BoundedSemaphore(1)
        with patch('command_sessions.worker_command', side_effect=self.command):
            sessions = paper.Sessions(self.read_from, self.root / 'work-2', gate=gate)
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        self.assertTrue(gate.acquire(blocking=False))
        gate.release()
        self.assertIs(paper.Paper(self.read_from, self.out, TEX, {}, gate=gate).gate, gate)

    def test_a_session_that_its_provider_refuses_is_waited_for_and_started_again_with_the_same_model(self):
        # The provider has no capacity for the model when the session first runs, after the session has written a
        # file, changed a file it was given and left a note of its own, and has it at the second run.
        write_json(self.scenario / 'script.json',
                   {'probe': [{'@refused': '', 'output/half.txt': 'half', 'lean/A.lean': 'edited', 'note.md': 'trial'},
                              {'output/done.txt': 'done'}]})
        self.configure(retry_max_seconds=1)  # the wait for a refusal that names no time
        with patch('command_sessions.worker_command', side_effect=self.command):
            sessions = paper.Sessions(self.instance, self.root / 'work')
            folder = sessions.launch('probe', 'Wait.', {'lean/A.lean': 'given'}, sessions.writer)
        self.assertEqual((folder / 'output' / 'done.txt').read_text(encoding='utf-8'), 'done')
        # What the refused run did is no finished work: the second run found the folder as the first had found it.
        self.assertEqual([path.name for path in (folder / 'output').iterdir()], ['done.txt'])
        self.assertEqual((folder / 'lean' / 'A.lean').read_text(encoding='utf-8'), 'given')
        self.assertEqual(self.calls()[0]['given'], self.calls()[1]['given'])
        # The one session ran twice in its folder with its model, and the log says for what the command waited.
        model = sessions.writer['model']
        self.assertEqual([(e['folder'], e['model'], e['refused']) for e in sessions.log],
                         [('sessions/01-probe', model, 'model_capacity'), ('sessions/01-probe', model, None)])
        self.assertEqual([e['refused_until'] is None for e in sessions.log], [False, True])
        # A provider that still refuses when the waits are used up stops the command, which names the reason.
        write_json(self.scenario / 'script.json', {'probe': [{'@refused': ''}]})
        said = 'The provider refused the only attempt at probe .* The last refusal was model_capacity'
        with patch('command_sessions.worker_command', side_effect=self.command), patch('command_sessions.LIMIT_WAITS', 0), \
                self.assertRaisesRegex(command_sessions.Refused, said) as refused:
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        self.assertEqual(refused.exception.todo, command_sessions.REFUSED)
        self.assertEqual([call['folder'] for call in self.calls()], ['01-probe', '01-probe', '02-probe'])

    def test_a_session_that_starts_while_the_command_is_being_stopped_is_ended_at_once(self):
        write_json(self.scenario / 'script.json', {'probe': [{'output/done.txt': 'done'}]})
        sessions = paper.Sessions(self.read_from, self.root / 'work')

        def command(*arguments, **options):
            # An interrupt ends the sessions that run and sets this mark. Here it comes while the session is
            # being started: after the check that launch makes first, and before the process exists.
            sessions.stopping.set()
            return self.command(*arguments, **options)

        with patch('command_sessions.worker_command', side_effect=command), \
                self.assertRaisesRegex(paper.Stop, 'the command was interrupted'):
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        # The process was ended as soon as it existed: the session did nothing, and none is left running.
        self.assertFalse((self.scenario / 'calls.json').exists())
        self.assertEqual(sessions.running, set())

    def test_an_interrupt_reaches_the_thread_that_waits_for_a_session_or_for_a_provider(self):
        import _thread
        import signal
        # The interrupt comes as Ctrl-C does: as a KeyboardInterrupt in the thread of the command, which here launched
        # the session itself and waits for it. On Windows it is raised only when a wait of that thread has ended.
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous or signal.SIG_DFL)
        write_json(self.scenario / 'script.json', {'probe': [{'output/done.txt': 'done'}]})
        # The session waits for a session that never starts; left alone, it then records its call and ends.
        write_json(self.scenario / 'together.json', [['probe:None', 'probe:never']])
        running = self.scenario / 'present-probe-None'
        over = threading.Event()
        self.addCleanup(over.set)

        def interrupt():
            while not over.wait(0.05):
                if running.exists():
                    return _thread.interrupt_main()

        sessions = paper.Sessions(self.read_from, self.root / 'work')
        threading.Thread(target=interrupt, daemon=True).start()
        with patch('command_sessions.worker_command', side_effect=self.command), self.assertRaises(KeyboardInterrupt):
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        # The session was ended while it waited: it recorded no call, and none is left running.
        self.assertFalse((self.scenario / 'calls.json').exists())
        self.assertEqual(sessions.running, set())
        # The wait for a provider that refused the session ends with the interrupt as well, long before its time.
        write_json(self.scenario / 'together.json', [])

        def limit(*arguments, **options):
            threading.Timer(0.2, _thread.interrupt_main).start()
            return {'reason': 'usage_limit', 'until': time.time() + 60}

        begun = time.time()
        with patch('command_sessions.worker_command', side_effect=self.command), \
                patch('command_sessions.refusal', side_effect=limit), self.assertRaises(KeyboardInterrupt):
            sessions.launch('probe', 'Wait.', {}, sessions.writer)
        self.assertLess(time.time() - begun, 30)
        self.assertEqual(len(self.calls()), 1)


class TitlePageTests(unittest.TestCase):
    def test_the_author_lines_are_the_script_s_and_there_are_none_without_an_author(self):
        authors = [{'name': 'Ada Lovelace', 'address': 'Dept. of Analysis & Engines, London', 'email': 'ada_l@example.org'},
                   {'name': 'C. Babbage'}]
        tex, spans = paper.assemble(PLAN, PARTS, authors)
        lines = tex.split('\n')
        title = lines.index('\\title{The sum of the first odd numbers}')
        # After the title, for each author the name and what the title page gives of address and email; a
        # character that TeX reads as a command is written so that it is printed.
        self.assertEqual(lines[title + 1:title + 6],
                         ['\\author{Ada Lovelace}', '\\address{Dept. of Analysis \\& Engines, London}',
                          '\\email{ada\\_l@example.org}', '\\author{C. Babbage}', '\\begin{abstract}'])
        # The lines of the parts are counted with the author lines in place.
        name, first, last = spans[0]
        self.assertEqual((name, '\n'.join(lines[first - 1:last])), ('abstract', ABSTRACT.strip('\n')))
        # Without an author, and with an empty list, the manuscript is as it was: it has no author line.
        self.assertEqual(paper.assemble(PLAN, PARTS, [])[0], paper.assemble(PLAN, PARTS)[0])
        self.assertNotIn('\\author', paper.assemble(PLAN, PARTS)[0])

    def test_the_title_page_file_names_the_authors(self):
        folder = Path(tempfile.mkdtemp(prefix='do-math-title-'))
        self.addCleanup(shutil.rmtree, folder, True)
        page = folder / 'title-page.json'
        write_json(page, {'authors': [{'name': 'Ada Lovelace', 'email': 'ada@example.org', 'orcid': '0000'}, {'name': 'C. Babbage'}]})
        self.assertEqual(paper.read_title_page(page), [{'name': 'Ada Lovelace', 'email': 'ada@example.org'}, {'name': 'C. Babbage'}])
        write_json(page, {'authors': []})
        self.assertEqual(paper.read_title_page(page), [])
        # A file of another form is refused with the form that is wanted, and a file that is no JSON as that.
        for wrong in ({'authors': [{'name': ''}]}, {'authors': 'Ada'}, {'authors': [{'name': 'Ada', 'email': 3}]}, ['Ada']):
            write_json(page, wrong)
            with self.assertRaisesRegex(paper.Stop, r'The array may be empty\. Each author needs a nonempty "name"\.'):
                paper.read_title_page(page)
        page.write_text('{', encoding='utf-8')
        with self.assertRaisesRegex(paper.Stop, 'cannot be read as JSON'):
            paper.read_title_page(page)

    def test_a_letter_outside_ascii_becomes_its_tex_command_and_a_character_without_one_is_named(self):
        # A Latin letter with one accent becomes the accent command with the letter, also where the text gives the
        # accent as a character of its own, and a letter that TeX has a command for becomes that command; an i
        # under an accent loses its dot.
        for text, written in (('Paul Erd\u0151s', r'Paul Erd\H{o}s'),
                              ('Universit\u00e9 de Gen\u00e8ve', r"Universit\'{e} de Gen\`{e}ve"),
                              ('Ji\u0159\u00ed', r"Ji\v{r}\'{\i}"), ('\u0141\u00f3d\u017a', r"{\L}\'{o}d\'{z}"),
                              ('Fran\u00e7ois, Stra\u00dfe & Co', r'Fran\c{c}ois, Stra{\ss}e \& Co'),
                              ('Cafe\u0301', r"Caf\'{e}")):
            self.assertEqual(paper.tex_plain(text), written)
        self.assertIn('\\author{Paul Erd\\H{o}s}\n', paper.assemble(PLAN, PARTS, [{'name': 'Paul Erd\u0151s'}])[0])
        # The script has no command for a letter of another script or for a letter with an ogonek. Such a character
        # stays as it is in the text, and it is named, once, among those of the name, the address and the email.
        authors = [{'name': '\uae40\ucca0\uc218'},
                   {'name': 'Stanis\u0142aw \u015awi\u0105tek', 'address': 'Krak\u00f3w, \uae40', 'orcid': '\uc774'}]
        self.assertEqual(paper.unwritable(authors),
                         ['\u0105 (U+0105)', '\uae40 (U+AE40)', '\uc218 (U+C218)', '\ucca0 (U+CCA0)'])
        self.assertEqual(paper.unwritable([{'name': 'Stanis\u0142aw', 'address': 'Krak\u00f3w'}]), [])
        self.assertEqual(paper.tex_plain('\u015awi\u0105tek'), "\\'{S}wi\u0105tek")

    def test_the_classification_and_the_key_words_stand_before_the_abstract_when_they_are_given(self):
        folder = Path(tempfile.mkdtemp(prefix='do-math-title-'))
        self.addCleanup(shutil.rmtree, folder, True)
        page = folder / 'title-page.json'
        write_json(page, {'authors': [], 'msc2020': ['05A15', '11B83']})
        self.assertEqual(paper.read_classification(page), ['05A15', '11B83'])
        write_json(page, {'authors': []})
        self.assertEqual(paper.read_classification(page), [])
        for wrong in ({'msc2020': '05A15'}, {'msc2020': ['5A15']}, {'msc2020': [5]}, ['05A15']):
            write_json(page, wrong)
            with self.assertRaisesRegex(paper.Stop, '"msc2020", when it is given, is an array of codes'):
                paper.read_classification(page)
        # The codes come from the title page and the key words from the plan; amsart prints both on the first page.
        plan = {**PLAN, 'keywords': ['odd numbers', ' squares ']}
        lines = paper.assemble(plan, PARTS, [{'name': 'A. Author'}], ['05A15', '11B83'])[0].split('\n')
        title = lines.index('\\title{The sum of the first odd numbers}')
        self.assertEqual(lines[title + 1:title + 5], ['\\author{A. Author}', '\\subjclass[2020]{05A15, 11B83}',
                                                      '\\keywords{odd numbers, squares}', '\\begin{abstract}'])
        # Each is written only when it is given: a manuscript without them is as it was.
        self.assertEqual(paper.assemble(PLAN, PARTS, [], [])[0], paper.assemble(PLAN, PARTS)[0])
        self.assertNotIn('\\subjclass', paper.assemble(plan, PARTS)[0])
        self.assertNotIn('\\keywords', paper.assemble(PLAN, PARTS, [], ['05A15'])[0])


# ----------------------------------------------------------------------------- the draft, and the paper from it

# What the sketching sessions of the three sections write. The main theorem is declared as a gap that is none; the
# first lemma is sketched weaker than its element without a word; the second is wanted in more generality.
MAIN_TEXT = 'For every natural number $n$, we have $S_n = n^2$.'
WEAK = 'For every natural number $n$, we have $S_n \\le S_{n+1}$.'
STRICT = 'For every natural number $n$, the sum $S_{n+1}$ is strictly larger than $S_n$.'
REAL = 'For every real number $x$, we have $x^2 + (2x + 1) = (x + 1)^2$.'
GAIN_FORMULA = 'S_{n+1} = S_n + (2n + 1)'
WANTED = {'wanted': 'The identity $x^2 + (2x + 1) = (x + 1)^2$ for every real number $x$.',
          'has': 'The identity for natural numbers.', 'reason': 'A paper states an identity in the generality in which it holds.'}
BOUND = {'element': 'Small.oddSum_mono', 'wanted': 'The bound $S_n \\ge n$ for every natural number $n$.',
         'has': 'That the sums increase.', 'reason': 'The proof of the main theorem refers to the bound.'}
SHARPNESS = {'host': None, 'element': 'Small.sq_step', 'wanted': 'The identity holds for no other increment than $2k + 1$.',
             'has': 'The identity for the increment $2k + 1$.', 'reason': 'The section remarks on it after the lemma.'}
SKETCHES = {
    'intro': {'statements': [{'label': 'thm:main', 'text': MAIN_TEXT,
                              'gap': {'wanted': 'The sum is $n^2$.', 'has': 'The sum is $n \\cdot n$.', 'reason': 'Squares are written as squares.'}}],
              'formulas': [], 'assertions': []},
    'tools': {'statements': [{'label': 'lem:increasing', 'text': WEAK, 'gap': None},
                             {'label': 'lem:square', 'text': REAL, 'gap': WANTED}],
              'formulas': [{'label': 'eq:tools-gain', 'host': 'lem:increasing', 'text': GAIN_FORMULA,
                            'element': 'Small.oddSum_succ', 'gap': None},
                           {'label': 'eq:tools-bound', 'host': None, 'text': 'S_n \\ge n', 'element': None, 'gap': BOUND}],
              'assertions': [SHARPNESS]},
    'proof': {'statements': [], 'formulas': [], 'assertions': []}}
CITATIONS = [{'element': 'Small.sq_step', 'result': 'completing the square', 'reason': 'An identity of the textbooks.'}]
DRAFT_VERDICTS = {
    'intro': [{'label': 'thm:main', 'verdict': 'same', 'difference': '', 'text': ''}],
    'tools': [{'label': 'lem:increasing', 'verdict': 'differs', 'difference': 'The sketch has a weak inequality.', 'text': STRICT},
              {'label': 'lem:square', 'verdict': 'differs', 'difference': 'The sketch speaks of real numbers.', 'text': ''},
              {'label': 'eq:tools-gain', 'verdict': 'same', 'difference': '', 'text': ''}]}


def drafting():
    """A draft with requests to find sources, sketches and comparisons."""
    return {'plan': [{'output/plan.json': json.dumps({**PLAN, 'citations': CITATIONS}), 'output/study.md': STUDY}],
            **{f'sketch:{sid}': [{'output/sketch.json': json.dumps(sketch)}] for sid, sketch in SKETCHES.items()},
            **{f'compare:{sid}': [{'output/comparison.json': json.dumps(found)}] for sid, found in DRAFT_VERDICTS.items()}}


class DraftTests(PaperCase):
    """The draft of a paper: the plan, a sketch of every section, and the sketched statements compared with the elements."""

    def test_a_draft_holds_the_statements_the_formulas_the_gaps_and_the_requests_to_find_sources(self):
        script = drafting()
        # The first plan lacks the list of source requests, and the first sketch of the last section states what the
        # plan gives to another section.
        script['plan'].insert(0, {'output/plan.json': json.dumps(PLAN), 'output/study.md': STUDY})
        script['sketch:proof'].insert(0, {'output/sketch.json': json.dumps({**SKETCHES['proof'], 'statements': SKETCHES['intro']['statements']})})
        write_json(self.scenario / 'script.json', script)
        code, summary = self.said(['--parallel', '1', '--draft', '--tex', *TEX])
        self.assertEqual(code, 0, summary)
        self.assertIn('1 request to look for sources', summary)
        calls = self.calls()
        self.assertEqual([(c['kind'], c['section']) for c in calls],
                         [('plan', None), ('plan', None), ('sketch', 'intro'), ('sketch', 'tools'), ('sketch', 'proof'),
                          ('sketch', 'proof'), ('compare', 'intro'), ('compare', 'tools')])
        # The draft planner must include the list even when no search is needed.
        self.assertIn('"citations"', calls[0]['prompt'])
        self.assertIn('"citations" is an array', calls[1]['prompt'])
        self.assertIn('"statements" contains one object per numbered statement assigned here, in order.',
                      calls[4]['prompt'])
        self.assertIn('Use these labels in order: none (use [])', calls[5]['prompt'])
        self.assertEqual(read_json(self.folder(calls[5]) / 'previous-output/sketch.json'), SKETCHES['intro'])
        # A sketching session has what the writer of its section will have, and writes no part.
        sketching = calls[3]
        self.assertEqual(sketching['given'], sorted(['brief.md', 'paper-method.md', 'plan.json', 'prompt.txt', 'session.json',
                                                     'study.md', 'exemplars/gamma.tex', 'exemplars/delta.tex'] + RECORD_FILES))
        self.assertEqual((self.folder(sketching) / 'brief.md').read_text(encoding='utf-8'),
                         paper.render_brief(self.materials(), read_json(self.out / 'plan.json'), PLAN['sections'][1]))
        # The comparison has the sketched statements of its section and its formulas that name an element, each with
        # the gap that was declared for it; there is no manuscript yet.
        self.assertEqual(read_json(self.folder(sketching) / 'plan.json'), {**PLAN, 'citations': CITATIONS})
        for call in self.calls('compare'):
            self.assertEqual(read_json(self.folder(call) / 'plan.json'), {'notation': PLAN['notation']})
        comparing = calls[7]
        self.assertEqual(comparing['given'], sorted(['paper-method.md', 'plan.json', 'prompt.txt', 'records.md', 'session.json',
                                                     'statements.json', 'elements.md'] + RECORD_FILES[3:]))
        self.assertEqual((self.folder(comparing) / 'paper-method.md').read_text(encoding='utf-8'),
                         paper.method_sections('When one element can replace another',
                                               'Matching a numbered statement to its declaration',
                                               'Drafting the statements and formulas'))
        rows = read_json(self.folder(comparing) / 'statements.json')
        self.assertEqual([(r['label'], r['kind'], r['element'], r['draft_statement'], r['declared_gap']) for r in rows],
                         [('lem:increasing', 'numbered statement', 'Small.oddSum_mono', WEAK, None),
                          ('lem:square', 'numbered statement', 'Small.sq_step', REAL, WANTED),
                          ('eq:tools-gain', 'displayed formula', 'Small.oddSum_succ', GAIN_FORMULA, None)])
        self.assertIn('S_n < S_{n+1}', rows[0]['record_statement'])
        self.assertIn('oddSum n < oddSum (n + 1)', rows[0]['lean_statement'])
        # The folder holds the plan, the account of the papers and the draft, and no part of a paper.
        self.assertEqual(read_json(self.out / 'plan.json'), {**PLAN, 'citations': CITATIONS})
        self.assertEqual((self.out / 'study.md').read_text(encoding='utf-8'), STUDY)
        for name in ('parts', 'paper.tex', 'state.json', 'correspondence.json'):
            self.assertFalse((self.out / name).exists(), name)
        draft = read_json(self.out / 'draft.json')
        # A gap that the comparison found to be none is dropped; a statement that differs without a declared gap is
        # replaced by the statement as its element says it; a declared gap stays with the text that was wanted.
        self.assertEqual(draft['statements'], [
            {'label': 'thm:main', 'section': 'intro', 'element': 'Small.root', 'text': MAIN_TEXT, 'gap': None},
            {'label': 'lem:increasing', 'section': 'tools', 'element': 'Small.oddSum_mono', 'text': STRICT, 'gap': None},
            {'label': 'lem:square', 'section': 'tools', 'element': 'Small.sq_step', 'text': REAL, 'gap': 'g1'}])
        self.assertEqual(draft['formulas'], [
            {'label': 'eq:tools-gain', 'section': 'tools', 'host': 'lem:increasing', 'text': GAIN_FORMULA,
             'element': 'Small.oddSum_succ', 'gap': None},
            {'label': 'eq:tools-bound', 'section': 'tools', 'host': None, 'text': 'S_n \\ge n', 'element': None, 'gap': 'g2'}])
        common = {'section': 'tools', 'closed_by': None}
        self.assertEqual(draft['gaps'], [
            {'id': 'g1', 'kind': 'statement', 'label': 'lem:square', 'host': None, 'element': 'Small.sq_step', **WANTED, **common},
            {'id': 'g2', 'kind': 'formula', 'label': 'eq:tools-bound', 'host': None, **BOUND, **common},
            {'id': 'g3', 'kind': 'assertion', 'label': None, **SHARPNESS, **common}])
        self.assertEqual(draft['citations'], CITATIONS)
        self.assertNotIn('main', draft)
        drafted = self.events('draft')[0]
        self.assertEqual((drafted['slips'], drafted['gaps_dropped']),
                         ([{'label': 'lem:increasing', 'difference': 'The sketch has a weak inequality.'}], ['thm:main']))
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('draft', [], []))
        # A draft that came to its end is not continued, and it is no manuscript to typeset.
        with self.assertRaisesRegex(paper.Stop, r'finished \(draft\)'):
            self.run_paper(drafting(), resume=True)
        with self.assertRaisesRegex(paper.Stop, 'does not hold a manuscript of this command'):
            self.run_paper(drafting(), only=True)

    def test_a_draft_that_was_stopped_is_continued_with_what_was_sketched_and_compared(self):
        script = drafting()
        script['compare:tools'] = [{}]  # the comparison of one section leaves nothing, twice
        with self.assertRaises(paper.Stop):
            self.run_paper(script, draft=True)
        launched = len(self.calls())
        self.assertEqual(sorted(path.name for path in (self.out / 'sketch').iterdir()),
                         ['intro.compared.json', 'intro.json', 'proof.json', 'tools.json'])
        self.assertFalse((self.out / 'draft.json').exists())
        # Every section has its sketch, so a dry run of the continuation names no section that is still to be sketched.
        self.assertIn('Every section is sketched.', self.said(['--resume', '--dry-run', '--tex', *TEX])[1])
        # The run is continued as the draft it was begun as, with the one session that is missing.
        self.assertEqual(self.run_paper(drafting(), resume=True), 0)
        self.assertEqual(self.kinds(launched), [('compare', 'tools')])
        self.assertEqual([entry['text'] for entry in read_json(self.out / 'draft.json')['statements']], [MAIN_TEXT, STRICT, REAL])
        self.assertEqual([e['status'] for e in self.events('end')], ['failed', 'draft'])
        # A run makes the draft of a paper or writes the paper from a draft, and not both.
        with self.assertRaisesRegex(paper.Stop, r'Choose one mode\. Use --draft to prepare a draft or --from-draft '
                                                r'to write the paper from one\.'):
            paper.produce(self.read_from, self.root / 'other', TEX, draft=True, from_draft=self.out)

    def test_a_dry_run_of_a_draft_says_what_is_sketched_and_what_a_sketching_session_is_given(self):
        # Before the plan, a dry run says that the sections of a draft are sketched after it. It writes nothing.
        code, said = self.said(['--draft', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('The plan supplies a brief for each section. The next step is sketching the sections.', said)
        script = drafting()
        script['sketch:tools'] = [{}]  # the sketch of one section leaves nothing, twice
        with self.assertRaises(paper.Stop):
            self.run_paper(script, draft=True)
        launched = len(self.calls())
        # The run has the sketch of the first section. A dry run of its continuation names the sections that have
        # none, and gives for each of them, and for no other, what its sketching session would be given.
        code, said = self.said(['--resume', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('Omit --dry-run to produce the draft.', said)
        self.assertIn('Sections that are still to be sketched, up to 4 at a time: tools, proof.', said)
        self.assertIn('Inputs for sketching each section, excluding prompts, session metadata, finished parts, '
                      'the manuscript and findings.', said)
        for words in ('Parts that are written', 'still to write', 'writes or repairs', '\n  intro '):
            self.assertNotIn(words, said)
        row = re.search(r'\n  tools +\d+ +\d+ +\d+ +\d+ +(\d+) +(\d+)', said)
        self.assertIsNotNone(row, said)
        # Compare the preview with the files actually delivered to the sketching session.
        self.assertEqual(self.run_paper(drafting(), resume=True), 0)
        sketching = self.calls()[launched]
        self.assertEqual((sketching['kind'], sketching['section']), ('sketch', 'tools'))
        self.assertNotIn('user-writing-preferences.md', sketching['given'])
        self.assertEqual(int(row[1]) + int(row[2]),
                         sum((self.folder(sketching) / name).stat().st_size for name in sketching['given']
                             if name not in ('prompt.txt', 'session.json')))

    def test_a_run_that_was_cut_before_its_kind_was_on_record_is_no_run_to_continue(self):
        # The process ends while the new run writes the event that says what kind of run it is.
        with patch.object(paper.Paper, 'event', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_paper(drafting(), draft=True)
        # --resume knows a run by its materials.json, and so does a caller that continues a run by itself
        # (finalize.Run.paper_run). A new run writes that file last, so this folder holds no run: it is not continued
        # as a run of another kind, and such a caller begins anew in it.
        self.assertFalse((self.out / 'materials.json').exists())
        with self.assertRaisesRegex(paper.Stop, 'holds no run of this command to continue'):
            self.run_paper(drafting(), resume=True, draft=True)

    def test_a_sketched_statement_that_gives_only_some_parts_of_its_element_stays_and_becomes_a_gap(self):
        script = drafting()
        # The comparison finds that the sketch of the first lemma gives one part of what its element states.
        difference = 'The text gives the inequality and leaves out that it is strict.'
        found = [dict(row) for row in DRAFT_VERDICTS['tools']]
        found[0].update(difference=difference, partial=True, text='')  # the sketched text stays, so none is given
        # A text with a declared gap is no such case, whatever the session says of it.
        found[1].update(partial=True)
        script['compare:tools'] = [{'output/comparison.json': json.dumps(found)}]
        self.assertEqual(self.run_paper(script, draft=True), 0)
        draft = read_json(self.out / 'draft.json')
        # The sketched text stays, and what it wants is asked of the library: a declaration of that part alone.
        self.assertEqual(draft['statements'][1], {'label': 'lem:increasing', 'section': 'tools',
                                                  'element': 'Small.oddSum_mono', 'text': WEAK, 'gap': 'g1'})
        self.assertEqual(draft['gaps'][0], {'id': 'g1', 'kind': 'statement', 'section': 'tools', 'label': 'lem:increasing',
                                            'host': None, 'element': 'Small.oddSum_mono', 'wanted': WEAK, 'has': difference,
                                            'reason': paper.PARTIAL, 'closed_by': None})
        self.assertEqual([gap['label'] for gap in draft['gaps']], ['lem:increasing', 'lem:square', 'eq:tools-bound', None])
        drafted = self.events('draft')[0]
        self.assertEqual((drafted['slips'], drafted['partial']), ([], ['lem:increasing']))
        # The comparison is told of the case.
        self.assertIn('set "partial" to true', self.calls('compare')[1]['prompt'])

    def test_source_requests_are_for_statements_whose_record_names_no_source(self):
        materials = self.settled_materials()
        check = lambda citations: paper.check_plan(materials, {**PLAN, 'citations': citations}, KEYS)
        self.assertEqual(check(CITATIONS), [])
        self.assertEqual(check([]), [])
        entry = CITATIONS[0]
        for citations, words in (([{**entry, 'element': 'Small.expand'}], 'has the source euclid in its record'),
                                 ([{**entry, 'element': 'Small.oddSum'}], "'Small.oddSum' does not name a theorem "
                                                                          'in the supplied materials'),
                                 ([{**entry, 'result': ''}], 'needs a "result"'),
                                 ([entry, entry], 'is listed twice'),
                                 ('Small.sq_step', '"citations", when the plan has it, is an array of objects')):
            self.assertIn(words, ' '.join(check(citations)))


# The plan as it was when the paper was drafted, before the library had its final form. The first lemma stated the
# weak inequality, which the library then had; the expansion of a square had no source and was a lemma with a proof;
# two elements that are gone were in the plan, and the step that the first lemma absorbs did not exist. Neither did
# `Small.unused`, which the proof of the root does not rest on: it closed the gap of an assertion.
DRAFT_PLAN = {
    **PLAN,
    'statements': [
        PLAN['statements'][0],
        {'element': 'Small.oddSum_mono_weak', 'kind': 'lemma', 'label': 'lem:increasing', 'section': 'tools'},
        {'element': 'Small.gone', 'kind': 'lemma', 'label': 'lem:gone', 'section': 'tools'},
        {'element': 'Small.expand', 'kind': 'lemma', 'label': 'lem:expand', 'section': 'tools',
         'reason': 'The second lemma is this identity at one pair, and the reader has it at hand.'},
        PLAN['statements'][2]],
    'others': [PLAN['others'][0],
               {'element': 'Small.vanished', 'treatment': 'absorbed', 'into': ['Small.gone']}],
    'citations': [{'element': 'Small.expand', 'result': 'the square of a sum', 'reason': 'Euclid has it.'}]}
EXPAND_TEXT = 'For natural numbers $a$ and $b$, we have $(a+b)^2 = a^2 + 2ab + b^2$.'
# The draft as the pipeline hands it over: each statement with the element that states it now, the gaps with the
# declarations that closed them, and a statement and a formula that had to go.
DRAFT = {
    'statements': [
        {'label': 'thm:main', 'section': 'intro', 'element': 'Small.root', 'text': MAIN_TEXT, 'gap': None},
        {'label': 'lem:increasing', 'section': 'tools', 'element': 'Small.oddSum_mono', 'text': STRICT, 'gap': 'g1'},
        {'label': 'lem:gone', 'section': 'tools', 'element': 'Small.gone', 'text': 'A statement that had to go.', 'gap': None,
         'cut': True},
        {'label': 'lem:expand', 'section': 'tools', 'element': 'Small.expand', 'text': EXPAND_TEXT, 'gap': None},
        {'label': 'lem:square', 'section': 'tools', 'element': 'Small.sq_step',
         'text': 'For every natural number $k$, we have $k^2 + (2k + 1) = (k + 1)^2$.', 'gap': None}],
    'formulas': [{'label': 'eq:tools-gain', 'section': 'tools', 'host': 'lem:increasing', 'text': GAIN_FORMULA,
                  'element': 'Small.oddSum_succ', 'gap': 'g2'},
                 {'label': 'eq:tools-bound', 'section': 'tools', 'host': None, 'text': 'S_n \\ge n', 'element': None,
                  'gap': None, 'cut': True}],
    'gaps': [{'id': 'g1', 'kind': 'statement', 'section': 'tools', 'label': 'lem:increasing', 'host': None,
              'element': 'Small.oddSum_mono_weak', 'wanted': 'The strict inequality.', 'has': 'The weak inequality.',
              'reason': 'The proof of the main theorem uses the strict form.', 'closed_by': 'Small.oddSum_mono'},
             {'id': 'g2', 'kind': 'formula', 'section': 'tools', 'label': 'eq:tools-gain', 'host': 'lem:increasing',
              'element': 'Small.oddSum_mono_weak', 'wanted': 'The gain of one step.', 'has': 'Nothing.',
              'reason': 'A later proof refers to it.', 'closed_by': 'Small.oddSum_succ'},
             {'id': 'g3', 'kind': 'assertion', 'section': 'tools', 'label': None, 'host': 'lem:increasing',
              'element': 'Small.oddSum_mono_weak', 'wanted': 'Each sum is at most itself and one.', 'has': 'Nothing.',
              'reason': 'The section remarks on it after the lemma.', 'closed_by': 'Small.unused'},
             {'id': 'g4', 'kind': 'assertion', 'section': 'tools', 'label': None, 'host': None, 'element': 'Small.sq_step',
              'wanted': 'A remark.', 'has': 'Nothing.', 'reason': 'It was not closed.', 'closed_by': None}],
    'citations': DRAFT_PLAN['citations']}
# The plan that the script makes of it for the library as it now is.
CARRIED = {
    **PLAN,
    'statements': [
        PLAN['statements'][0],
        {'element': 'Small.oddSum_mono', 'kind': 'lemma', 'label': 'lem:increasing', 'section': 'tools'},
        {**DRAFT_PLAN['statements'][3], 'proof': 'cited'},
        PLAN['statements'][2]],
    'others': [PLAN['others'][0],
               {'element': 'Small.oddSum_mono_weak', 'treatment': 'not_stated', 'by': 'Small.oddSum_mono',
                'reason': 'The element named in "by" now has the numbered statement that the draft assigned to '
                          'this element.'},
               {'element': 'Small.oddSum_succ', 'treatment': 'absorbed', 'into': ['Small.oddSum_mono'],
                'reason': 'The draft identifies this element as supplying the result requested here.'},
               {'element': 'Small.unused', 'treatment': 'absorbed', 'into': ['tools'],
                'reason': 'The draft identifies this element as supplying the result requested here.'}],
    'citations': []}
TOOLS_CITED = r'''\begin{lemma}\label{lem:increasing}
For every natural number $n$, the sum $S_{n+1}$ is strictly larger than $S_n$.
\end{lemma}
\begin{proof}
The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.
\end{proof}

\begin{lemma}[{\cite[Book II, Proposition 4]{euclid}}]\label{lem:expand}
For natural numbers $a$ and $b$, we have $(a+b)^2 = a^2 + 2ab + b^2$.
\end{lemma}

\begin{lemma}\label{lem:square}
For every natural number $k$, we have $k^2 + (2k + 1) = (k + 1)^2$.
\end{lemma}
\begin{proof}
Expand the right-hand side by Lemma~\ref{lem:expand}.
\end{proof}
'''
CITED_LABELS = ('lem:increasing', 'lem:expand', 'lem:square')


def written_from_draft():
    """A scenario in which the paper is written from the carried plan; no session plans it."""
    script = good()
    del script['plan']
    script['write:tools'] = [{'output/tools.tex': TOOLS_CITED}]
    script['compare:tools'] = [{'output/comparison.json': json.dumps(
        [{'label': label, 'verdict': 'same', 'difference': ''} for label in CITED_LABELS])}]
    # The carried plan gives no number to other elements than the plan of `good` does.
    script['place'] = found_at(('oddSum', 'sec:intro'), ('oddSum_succ', 'lem:increasing'), ('unused', 'sec:tools'))
    return script


class FromDraftTests(PaperCase):
    """A paper that is written from a draft, after the library has changed."""

    def draft_folder(self, plan=DRAFT_PLAN, draft=DRAFT):
        folder = self.root / 'draft'
        folder.mkdir()
        write_json(folder / 'plan.json', plan)
        write_json(folder / 'draft.json', draft)
        (folder / 'study.md').write_text(STUDY, encoding='utf-8', newline='\n')
        return folder

    def test_a_dry_run_from_a_draft_previews_the_adapted_plan_or_explains_why_it_needs_repair(self):
        folder = self.draft_folder()
        args = ['--from-draft', str(folder), '--dry-run', '--tex', *TEX]
        code, preview = self.said(args)
        self.assertEqual(code, 0, preview)
        self.assertIn('Inputs for writing or repairing each section', preview)
        for section in ('intro', 'tools', 'proof'):
            self.assertRegex(preview, rf'\n  {section} +\d+ +\d+ +\d+ +\d+ +\d+ +\d+')
        write_json(folder / 'plan.json', {**DRAFT_PLAN, 'outline': ''})
        code, preview = self.said(args)
        self.assertEqual(code, 0, preview)
        self.assertIn('repair the adapted plan', preview)
        self.assertIn('outline', preview)
        self.assertNotIn('Inputs for writing or repairing each section', preview)
        self.assertFalse(self.out.exists())
        self.assertFalse((self.scenario / 'calls.json').exists())

    def test_the_plan_of_the_draft_is_brought_to_the_library_by_script_and_the_briefs_carry_the_draft(self):
        folder = self.draft_folder()
        page = self.root / 'title-page.json'
        write_json(page, {'authors': [{'name': 'Ada Lovelace', 'address': 'London', 'email': 'ada_l@example.org'}],
                          'msc2020': ['05A15']})
        self.assertEqual(self.run_paper(written_from_draft(), from_draft=folder, title_page=page), 0)
        calls = self.calls()
        # The check of the plan passed, so no session planned anything and none read the collection.
        self.assertEqual([(c['kind'], c['section']) for c in calls],
                         [('write', 'intro'), ('write', 'tools'), ('write', 'proof'), ('read', None), ('likeness', None),
                          ('likeness', None), *COMPARED, ('cover', 'intro')])
        # A statement that was cut and an element that is gone left the plan; the declaration that closed the gap of
        # the first lemma is stated under its kind and label, and the form the library had before is not stated; the
        # declaration that closed the gap of a formula is absorbed where the gap stood; the lemma whose element now has
        # a source is cited.
        self.assertEqual(read_json(self.out / 'plan.json'), CARRIED)
        # The materials of the run hold the declaration that closed a gap and that the proof of the root does not
        # rest on, marked as such, and the main result is still the last element. The script enters it where the
        # gap stood: the lemma in whose proof the gap stood does not rest on it, so into the running text.
        materials = read_json(self.out / 'materials.json')
        names = [element['name'] for element in materials['elements']]
        self.assertEqual(sorted(names), sorted([element['name'] for element in self.materials()['elements']] + ['Small.unused']))
        self.assertEqual((names[-1], materials['further'], [e['name'] for e in materials['elements'] if e.get('outside')]),
                         ('Small.root', ['Small.oddSum_mono', 'Small.oddSum_succ', 'Small.unused'], ['Small.unused']))
        self.assertEqual(self.events('materials')[0]['further'], materials['further'])
        self.assertEqual(paper.carried_plan(materials, DRAFT_PLAN, DRAFT)[0], CARRIED)
        self.assertEqual(paper.check_plan(materials, CARRIED, KEYS), [])
        planned = self.events('plan')[0]
        self.assertEqual((planned['from_draft'], planned['repaired']), (True, False))
        notes = ' '.join(planned['carried'])
        for words in ('The draft cut `lem:gone`', 'The plan omits `Small.vanished`',
                      'The label `lem:increasing` now refers to `Small.oddSum_mono`',
                      'The plan calls for a citation in place of a proof of `lem:expand`.',
                      '`Small.oddSum_succ`, which closed the gap g2, is absorbed into `Small.oddSum_mono`',
                      '`Small.unused`, which closed the gap g3, is absorbed into `tools`'):
            self.assertIn(words, notes)
        # The account of the papers and the draft are taken over.
        self.assertEqual((self.out / 'study.md').read_text(encoding='utf-8'), STUDY)
        self.assertEqual(read_json(self.out / 'draft.json'), DRAFT)
        # The brief of a section carries its statements and formulas as they were drafted, and the writer is told so;
        # a section for which nothing was drafted is written as in any run.
        tools, proof = calls[1], calls[2]
        brief = (self.folder(tools) / 'brief.md').read_text(encoding='utf-8')
        drafted = brief.split('## Draft statements and formulas\n')[1].split('\n## ')[0]
        for words in (STRICT, EXPAND_TEXT, GAIN_FORMULA, 'lemma `lem:increasing`, from `Small.oddSum_mono`',
                      '`eq:tools-gain`, in the proof of `lem:increasing`'):
            self.assertIn(words, drafted)
        self.assertNotIn('A statement that had to go.', brief)
        self.assertNotIn('S_n \\ge n', brief)
        self.assertEqual(brief, paper.render_brief(materials, CARRIED, CARRIED['sections'][1], draft=DRAFT))
        # The writer of the section has the record of that declaration in full, and is told what it is.
        self.assertIn('written into the running text: `Small.unused`', brief)
        added = brief.split('### `Small.unused`\n')[1].split('\n### ')[0]
        self.assertIn(paper.OUTSIDE, added)
        self.assertIn('A draft request brought this element', added)
        self.assertEqual(read_json(self.folder(tools) / 'plan.json')['citations'], [])
        self.assertIn('State `Small.expand` as lemma `lem:expand`. Cite the source in place of a proof.', brief)
        method = (self.folder(tools) / 'paper-method.md').read_text(encoding='utf-8')
        self.assertIn('empty or absent array', method)
        self.assertIn('designates a direct source', method)
        self.assertIn('elements/Small.unused.md', tools['given'])
        self.assertIn(paper.DRAFTED.strip(), tools['prompt'])
        self.assertNotIn(paper.DRAFTED.strip(), proof['prompt'])
        self.assertNotIn('Draft statements and formulas', (self.folder(proof) / 'brief.md').read_text(encoding='utf-8'))
        # The lemma from the literature is cited and has no proof, and the manuscript is checked as in any run.
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([(r['label'], r['comparison']['verdict']) for r in rows],
                         [('thm:main', 'same'), ('lem:increasing', 'same'), ('lem:expand', 'same'), ('lem:square', 'same')])
        # The correspondence file names the source of the statement that the paper cites in place of a proof.
        self.assertEqual([r['cited'] for r in rows], [None, None, 'euclid', None])
        self.assert_event_fields('end', -1, status='complete', open=[], kept=[])
        # The author line and the subject classification are written by the script from the title page, of which the
        # folder keeps a copy.
        lines = (self.out / 'paper.tex').read_text(encoding='utf-8').split('\n')
        title = lines.index('\\title{The sum of the first odd numbers}')
        self.assertEqual(lines[title + 1:title + 6],
                         ['\\author{Ada Lovelace}', '\\address{London}', '\\email{ada\\_l@example.org}',
                          '\\subjclass[2020]{05A15}', '\\begin{abstract}'])
        self.assertEqual(read_json(self.out / 'title-page.json'), read_json(page))
        # Typesetting later keeps both, read from that copy, and with another title page it sets both anew.
        launched = len(calls)
        self.assertEqual(self.run_paper(good(), only=True), 0)
        kept = (self.out / 'paper.tex').read_text(encoding='utf-8')
        self.assertIn('\\author{Ada Lovelace}', kept)
        self.assertIn('\\subjclass[2020]{05A15}', kept)
        write_json(page, {'authors': []})
        self.assertEqual(self.run_paper(good(), only=True, title_page=page), 0)
        anew = (self.out / 'paper.tex').read_text(encoding='utf-8')
        self.assertNotIn('\\author', anew)
        self.assertNotIn('\\subjclass', anew)
        self.assertEqual(len(self.calls()), launched)

    def test_rechecked_claims_on_one_quote_keep_their_own_reasons(self):
        quoted = {'key': 'euclid', 'declaration': 'Small.expand', 'place': 'Book II, Proposition 4',
                  'sentence': 'The expansion is in [euclid, Book II, Proposition 4].',
                  'quote': 'The stand-in words of the work at that place.'}
        folder = self.draft_folder(draft={**DRAFT, 'attributions': [quoted]})
        claim = 'Euclid proves that every sum is positive \\cite{euclid}.'
        extra = 'The sums are even.'
        math = {'entry': 4, 'quote': claim, 'nearest': 'Small.root', 'asserts': 'All sums are positive.',
                'difference': 'The empty sum is zero.'}
        source = {'entry': 4, 'quote': claim, 'source': 'euclid', 'asserts': 'Euclid proves positivity.',
                  'difference': 'The passage gives an expansion.'}
        unrelated = {'entry': 5, 'quote': extra, 'nearest': 'Small.root', 'asserts': 'All sums are even.',
                     'difference': 'The first sum is odd.'}
        kept = INTRO + '\n' + claim + '\n'
        script = written_from_draft()
        script['write:intro'] = [{'output/intro.tex': kept + '\n' + extra + '\n', 'output/abstract.tex': ABSTRACT}]
        script['cover:intro'] = [{'output/coverage.json': json.dumps(items)}
                                 for items in ([math, source, unrelated], [source, math])]
        script['repair:narrow'] = [{'output/intro.tex': kept, 'output/response.json': answers('kept', 'kept', 'revised')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [3], '')], [(3, True, '')])}]
        self.assertEqual(self.run_paper(script, from_draft=folder), 2)
        current, = self.events('end')[-1]['open']
        self.assertEqual([(p['difference'], p['open_because']) for p in current['problems']], [
            (source['difference'], paper.KEPT + 'kept 2'), (math['difference'], paper.KEPT + 'kept 1')])
        code, shown = self.said(['--open-findings', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0, shown)
        for number, finding, note in ((1, source, 'kept 2'), (2, math, 'kept 1')):
            entry = shown.split(f'  {number:3d}. ', 1)[1]
            self.assertIn('difference: ' + finding['difference'] + '\n       open because: ' + paper.KEPT + note,
                          entry.split(f'  {number + 1:3d}. ', 1)[0])
        script = good()
        script['repair:narrow-coverage-intro'] = [{'output/response.json': answers('kept', 'kept')}]
        self.assertEqual(self.run_paper(script, open_findings='all'), 2)
        self.assertEqual(read_json(self.folder(self.calls('repair')[-1]) / 'findings.json'), current['problems'])

    def test_the_draft_carries_what_the_cited_works_say_and_the_results_that_a_cited_theorem_contains(self):
        quoted = {'key': 'euclid', 'declaration': 'Small.expand', 'place': 'Book II, Proposition 4',
                  'sentence': 'The square of a sum is expanded in [euclid, Book II, Proposition 4].',
                  'quote': 'The stand-in words of the work at that place.'}
        instance = {'element': 'Small.sq_step', 'key': 'euclid', 'where': 'Book II, Proposition 4', 'states': EXPAND_TEXT,
                    'specialisation': 'Take $a = k$ and $b = 1$.'}
        # A draft whose lists do not have their form is refused before anything is written.
        with self.assertRaisesRegex(paper.Stop, r'draft\.json, use an array of objects for the optional "instances" field'):
            self.run_paper(written_from_draft(), from_draft=self.draft_folder(draft={**DRAFT, 'instances': [{'element': 'x'}]}))
        shutil.rmtree(self.root / 'draft')
        # So is a draft in which such a list is no array: the command names the list and does not end on a TypeError.
        with self.assertRaisesRegex(paper.Stop, r'draft\.json, use an array of objects for the optional "attributions" field'):
            self.run_paper(written_from_draft(), from_draft=self.draft_folder(draft={**DRAFT, 'attributions': 1}))
        shutil.rmtree(self.root / 'draft')
        # The direct source for expand clears its request. The request for the special case survives.
        requests = DRAFT_PLAN['citations'] + CITATIONS
        folder = self.draft_folder(plan=dict(DRAFT_PLAN, citations=requests),
                                   draft=dict(DRAFT, citations=requests, attributions=[quoted], instances=[instance]))
        # The introduction says of the cited work something that the words kept of it do not show.
        claim = 'The expansion of a square goes back to the first book of the Elements \\cite[Book I]{euclid}.'
        reported = {'entry': 4, 'quote': claim, 'asserts': 'The work has the expansion in its first book.', 'source': 'euclid',
                    'difference': 'The words kept of the work are those of Book II, Proposition 4.'}
        script = written_from_draft()
        script['write:intro'] = [{'output/intro.tex': INTRO + '\n' + claim + '\n', 'output/abstract.tex': ABSTRACT}]
        script['cover:intro'] = [{'output/coverage.json': json.dumps([reported])}, {'output/coverage.json': '[]'}]
        script['repair:narrow'] = [{'output/intro.tex': INTRO, 'output/response.json': answered('The sentence is cut.')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], '')], [(1, True, '')])}]
        self.assertEqual(self.run_paper(script, from_draft=folder), 0)
        self.assertEqual(self.kinds(6), [*COMPARED, ('cover', 'intro'), ('repair', 'narrow-coverage-intro'), ('changes', None),
                                         ('cover', 'intro'), ('place', None), *COMPARED])
        # The session that compares the running text has the words of the cited works and is told what they are for.
        covering = self.calls('cover')[0]
        self.assertTrue({'attributions.json', 'references.bib'} <= set(covering['given']))
        self.assertEqual(read_json(self.folder(covering) / 'attributions.json'), [quoted])
        self.assertIn('Check attributions separately. The evidence in `attributions.json` comes from earlier source checks.', covering['prompt'])
        self.assertIn('replace "nearest" with "source" and give the work’s key from references.bib.',
                      covering['prompt'])
        self.assertNotIn('Do not judge attributions to the literature.', covering['prompt'])
        # What it reports goes to the repair with the same words of the works, as a finding that names the work.
        repair = self.calls('repair')[0]
        self.assertIn('attributions.json', repair['given'])
        self.assertEqual(read_json(self.folder(repair) / 'findings.json'), [
            {'where': 'the running text of the section "Introduction"', 'section': 'sec:intro', 'quote': claim,
             'asserts': reported['asserts'], 'nearest': '', 'source': 'euclid', 'difference': reported['difference']}])
        self.assertIn('Check a positive attribution against a quotation from the specified location', covering['prompt'])
        self.assertIn('omits something, require the same observation in a supplied record sentence', covering['prompt'])
        self.assertIn('work contains against a quotation from the stated location', repair['prompt'])
        self.assertIn('what the work omits, require the same observation in a supplied record sentence', repair['prompt'])
        changed = self.calls('changes')[0]
        self.assertIn('without inferring how much of the work anyone read', changed['prompt'])
        self.assertIn('Moving a passage does not resolve an unsupported attribution.', changed['prompt'])
        self.assertEqual(set(changed['given']), {'paper.tex', 'references.bib', 'changes.json', 'prompt.txt', 'session.json'})
        self.assertEqual(self.part('intro'), INTRO)
        # The section that proves the second lemma is told that a cited theorem contains it, with the specialisation.
        writer = self.folder(self.calls('write')[1])
        brief = (writer / 'brief.md').read_text(encoding='utf-8')
        self.assertEqual(read_json(writer / 'plan.json')['citations'], CITATIONS)
        self.assertIn('State `Small.sq_step` as lemma `lem:square`. Give the proof immediately afterwards.', brief)
        self.assertIn('## Applying a general theorem from the literature', brief)
        self.assertIn('The section "Results from the literature" in `paper-method.md` explains how to assess '
                      'these proposals.', brief)
        self.assertNotIn('Check each proposed application', brief)
        self.assertNotIn('prove the result from the records', brief)
        method = (writer / 'paper-method.md').read_text(encoding='utf-8')
        self.assertIn('## Requests for sources in a draft', method)
        self.assertIn('show how the particular result follows', method)
        self.assertIn('- lemma `lem:square`, which states `Small.sq_step`. Proposed source: '
                      '`\\cite[Book II, Proposition 4]{euclid}`.', brief)
        self.assertIn('  Proposed substitution: Take $a = k$ and $b = 1$.', brief)
        self.assertNotIn('Applying a general theorem from the literature',
                         (self.folder(self.calls('write')[0]) / 'brief.md').read_text(encoding='utf-8'))
        # The correspondence file names the theorem at the statement and lists the element.
        correspondence = read_json(self.out / 'correspondence.json')
        row = next(row for row in correspondence['statements'] if row['label'] == 'lem:square')
        self.assertEqual(row['instance_of'], {'key': 'euclid', 'where': 'Book II, Proposition 4', 'key_cited': True})
        self.assertEqual(correspondence['instances'], [{'element': 'Small.sq_step', 'key': 'euclid',
                                                        'where': 'Book II, Proposition 4'}])
        self.assertNotIn('instance_of', correspondence['statements'][0])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))

    def test_a_plan_that_fails_the_check_is_repaired_by_a_session_that_does_not_read_the_collection(self):
        # The draft's plan says nothing of the object of the problem, which the script cannot place.
        lacking = {**DRAFT_PLAN, 'others': DRAFT_PLAN['others'][1:]}
        folder = self.draft_folder(plan=lacking)
        script = written_from_draft()
        # Missing and duplicate keys are also invalid when adapting a plan. The last try leaves no file.
        script['plan:from-draft'] = [
            {'output/plan.json': json.dumps({k: v for k, v in CARRIED.items() if k != 'exemplars'})},
            {'output/plan.json': json.dumps(dict(CARRIED, exemplars=CHOSEN[:-1] + ['alpha']))}, {}]
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(script, from_draft=folder)
        self.assertIn(f'No usable output for plan (from-draft) after {paper.PLAN_ATTEMPTS} attempts', str(stopped.exception))
        repairing = self.calls()
        self.assertEqual([(c['kind'], c['section']) for c in repairing], [('plan', 'from-draft')] * paper.PLAN_ATTEMPTS)
        self.assertIn('"exemplars" is an array', repairing[1]['prompt'])
        self.assertIn('"exemplars" names a paper more than once: alpha', repairing[2]['prompt'])
        for call in repairing:
            self.assertEqual(read_json(self.folder(call) / 'plan.json')['exemplars'], CHOSEN)
            self.assertIn('including its order', call['prompt'])
            self.assertNotIn('choose the papers afresh', call['prompt'])
        # It has the plan as the script carried it over, what the check found, the account of the papers and the
        # draft, with the digest and the records, and no paper of the collection.
        self.assertEqual(repairing[0]['given'], sorted(['carried.md', 'draft.json', 'materials-digest.md', 'paper-method.md',
                                                        'plan.json', 'problems.md', 'prompt.txt', 'session.json', 'study.md',
                                                        'elements/Small.unused.md'] + RECORD_FILES[3:]))
        self.assertEqual((self.folder(repairing[0]) / 'paper-method.md').read_text(encoding='utf-8'),
                         paper.method_before_checks())
        self.assertEqual(read_json(self.folder(repairing[0]) / 'plan.json'), {**CARRIED, 'others': CARRIED['others'][1:]})
        problem = 'the plan omits these elements: Small.oddSum'
        self.assertIn(problem, (self.folder(repairing[0]) / 'problems.md').read_text(encoding='utf-8'))
        self.assertFalse((self.out / 'plan.json').exists())
        self.assertEqual(self.events('check')[0]['check'], 'the plan of the draft, brought to the materials')
        # The run is continued without the folder of the draft being named again. A plan with other papers is not
        # accepted, since no session reads the collection for it; the plan that passes is written from. That plan
        # has another title than the draft's: this run was not told to keep its title (`keep_title`), so it takes it.
        retitled = {**CARRIED, 'title': 'Odd numbers and squares'}
        again = written_from_draft()
        again['plan:from-draft'] = [{}] * paper.PLAN_ATTEMPTS + [
            {'output/plan.json': json.dumps({**CARRIED, 'exemplars': CHOSEN[::-1]})},
            {'output/plan.json': json.dumps(retitled)}]
        # The run ends with one finding open, so that it can be taken up afterwards.
        again['cover:intro'] = [{'output/coverage.json': json.dumps([{
            'entry': 2, 'quote': 'Which number is $S_n$?', 'asserts': 'Nothing.', 'nearest': 'Small.root',
            'difference': 'A question is put where a result is expected.'}])}]
        again['repair:narrow'] = [{'output/response.json': answered('A question asserts nothing.', 'kept')}]
        # The continued run has the draft it recorded when it began, and takes from it the declarations that its
        # materials hold beside what the proof of the root rests on, whatever the folder of the draft says now.
        self.assertIn('Small.unused', [e['name'] for e in read_json(self.out / 'materials.json')['elements']])
        self.assertEqual(read_json(self.out / 'draft.json'), DRAFT)
        write_json(folder / 'draft.json', {**DRAFT, 'gaps': []})
        self.assertEqual(self.run_paper(again, resume=True), 2)
        calls = self.calls()[paper.PLAN_ATTEMPTS:]
        self.assertEqual([(c['kind'], c['section']) for c in calls][:3],
                         [('plan', 'from-draft'), ('plan', 'from-draft'), ('write', 'intro')])
        self.assertIn('Copy "exemplars" from plan.json in the original order.', calls[1]['prompt'])
        self.assertEqual(read_json(self.out / 'plan.json'), retitled)
        self.assertNotIn('keep_title', self.events('materials')[0])
        planned = self.events('plan')[0]
        self.assertEqual((planned['from_draft'], planned['repaired']), (True, True))
        self.assertIn(STRICT, (self.folder(calls[3]) / 'brief.md').read_text(encoding='utf-8'))
        # A pass over the open findings compares the canon with the materials of the run in the same way.
        code, said = self.said(['--open-findings', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('finished (open_findings) with 1 open finding', said)

    def test_a_run_that_keeps_its_title_sends_back_a_plan_with_another_title_and_keeps_a_finding_about_the_title(self):
        # As the finalize pipeline has the paper written: from its draft, whose title it has already written into a
        # file of the frozen library. The plan of the draft fails the check as in the test above, so a session
        # repairs it, and every plan that this session returns has another title than the draft's.
        folder = self.draft_folder(plan={**DRAFT_PLAN, 'others': DRAFT_PLAN['others'][1:]})
        renamed = {'output/plan.json': json.dumps({**CARRIED, 'title': 'Odd numbers and squares'})}
        script = written_from_draft()
        script['plan:from-draft'] = [renamed]
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(script, from_draft=folder, keep_title=True)
        self.assertIn(f'No usable output for plan (from-draft) after {paper.PLAN_ATTEMPTS} attempts.\n'
                      + paper.TITLE_KEPT, str(stopped.exception))
        self.assertIn(paper.TITLE_KEPT, self.calls()[1]['prompt'])
        self.assertFalse((self.out / 'plan.json').exists())
        self.assertIs(self.events('materials')[0]['keep_title'], True)
        # The run is continued without being told again that it keeps its title, which its first event says. The
        # first plan it is given has the other title again and goes back; the plan with the title of the draft is
        # taken. The one reader then finds the title wanting, and the narrow repair, which keeps the plan, keeps it.
        wanting = {'where': 'the title', 'section': '', 'quote': PLAN['title'],
                   'problem': 'The title does not say what the sum is.'}
        fixed = 'The title was fixed before the paper was written, and files published with the paper carry it.'
        again = written_from_draft()
        again['plan:from-draft'] = [renamed] * (paper.PLAN_ATTEMPTS + 1) + [{'output/plan.json': json.dumps(CARRIED)}]
        again['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [wanting]})}]
        again['repair:narrow'] = [{'output/response.json': answered('The title stands in the plan.', 'kept')}]
        # The first resolving session answers the finding by a plan with another title, the second with the reason.
        again['resolve'] = [{**renamed, 'output/response.json': answered('The title names the squares now.')},
                            {'output/response.json': answered(fixed, 'kept')}]
        launched = len(self.calls())
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(again, resume=True), 0)
        self.assertEqual(self.kinds(launched), [
            ('plan', 'from-draft'), ('plan', 'from-draft'), ('write', 'intro'), ('write', 'tools'), ('write', 'proof'),
            ('read', None), ('repair', 'narrow-reading'), ('likeness', None), ('likeness', None), *COMPARED,
            ('resolve', None), ('resolve', None), ('cover', 'intro')])
        self.assertIn(paper.TITLE_KEPT, self.calls()[launched + 1]['prompt'])
        # The resolving session is told that it may change the titles of the sections, that the title of the paper
        # stays and why, and how a finding about it is answered. Its plan with another title goes back with the reason.
        first, second = self.calls('resolve')
        self.assertIn('change the title of a section,', first['prompt'])
        self.assertNotIn('the title of the paper or of a section', first['prompt'])
        self.assertIn(paper.RESOLVE_TITLE_KEPT.strip(), first['prompt'])
        self.assertIn('output/plan.json: ' + paper.TITLE_KEPT, second['prompt'])
        # The paper has the title of the draft, and the run ends with nothing open: the finding about the title is
        # listed among those that were answered with a reason, with the reason of the resolving session.
        self.assertEqual(read_json(self.out / 'plan.json'), CARRIED)
        self.assertIn('\\title{' + PLAN['title'] + '}', (self.out / 'paper.tex').read_text(encoding='utf-8'))
        end = self.events('end')[-1]
        left = {**wanting, 'open_because': paper.KEPT + 'The title stands in the plan.'}
        self.assertEqual((end['status'], end['open'], end['kept']),
                         ('complete', [], [{'check': paper.READING, 'finding': left, 'reason': fixed}]))

    def test_the_materials_hold_further_declarations_with_what_they_rest_on_and_are_as_before_without_them(self):
        model = replay(self.read_from)
        plain = paper.extract(self.read_from, model)
        # One declaration that the proof of the root does not rest on, named twice; one that the instance does not
        # have; and one that the proof of the root rests on already.
        materials = paper.extract(self.read_from, model, ['Small.unused', 'Small.unused', 'Small.nothing', 'Small.sq_step'])
        names = [element['name'] for element in materials['elements']]
        self.assertEqual(sorted(names), sorted([element['name'] for element in plain['elements']] + ['Small.unused']))
        self.assertEqual(materials['further'], ['Small.unused', 'Small.sq_step'])
        # The order is one of dependence, and the main result is the last element.
        for position, element in enumerate(materials['elements']):
            for used in element['uses'] + element['mentions']:
                self.assertLess(names.index(used), position, (element['name'], used))
        self.assertEqual((names[-1], materials['elements'][-1]['main']), ('Small.root', True))
        # Only elements reached exclusively through draft requests carry the mark.
        self.assertEqual([element['name'] for element in materials['elements'] if element.get('outside')], ['Small.unused'])
        self.assertIn(paper.OUTSIDE, paper.render_digest(materials))
        self.assertIn('only through draft requests', paper.record_files(materials)['elements.md'])
        # The list also identifies the settling declaration when a different result leads the article.
        chosen = paper.extract(self.read_from, model, ['Small.unused'], main='Small.sq_step')
        self.assertIn(f"The declaration that settles the root is `{chosen['settles']}`.", paper.record_files(chosen)['elements.md'])
        self.assertIn('only through draft requests', paper.record_files(chosen)['elements.md'])
        # Without further declarations the materials are what they were: no key and no mark is added.
        self.assertEqual(paper.extract(self.read_from, model, []), plain)
        self.assertNotIn('further', plain)
        self.assertFalse(any('outside' in element for element in plain['elements']))
        self.assertNotIn(paper.OUTSIDE, paper.render_digest(plain) + paper.render_materials(plain))
        # A statement among the further declarations is taken only when its own proof is settled and formal. A proof
        # that Lean has checked and review has held back is formal and not settled, so each of the two is taken away
        # in turn: the declaration then stays out, and the materials are those without it.
        for lacking in ('settled', 'formal'):
            other = copy.deepcopy(model)
            other['elements']['Small.unused'][lacking] = False
            self.assertEqual(paper.extract(self.read_from, other, ['Small.unused']), plain, lacking)
        # The further declarations of a paper from a draft are those that closed a gap and that the instance has.
        self.assertEqual(paper.closing(DRAFT, model), ['Small.oddSum_mono', 'Small.oddSum_succ', 'Small.unused'])
        self.assertEqual(paper.closing({**DRAFT, 'gaps': [{**DRAFT['gaps'][0], 'closed_by': 'Small.nothing'}]}, model), [])

    def test_a_folder_without_a_draft_is_refused_before_anything_is_written(self):
        folder = self.draft_folder()
        (folder / 'draft.json').unlink()
        with self.assertRaisesRegex(paper.Stop, r'is missing the following draft files: draft\.json'):
            self.run_paper(good(), from_draft=folder)
        self.assertFalse(self.out.exists())
        code, said = self.said(['--draft', '--typeset-only'])
        self.assertEqual(code, 1)
        self.assertIn('Omit --draft, --from-draft and --main with --typeset-only or --open-findings.', said)
        # A title page that cannot be used is refused in the same way when the command line names it, and the
        # option does not go with --open-findings, which keeps the author line of the run it takes up.
        page = self.root / 'title-page.json'
        write_json(page, {'authors': 'Ada'})
        code, said = self.said(['--title-page', str(page), '--tex', *TEX])
        self.assertEqual(code, 1)
        self.assertIn(f'{page}: provide {{"authors": [...]}}', said)
        self.assertFalse(self.out.exists())
        # A title page with a character for which the script has no TeX command is refused as well, with the character
        # named, whether a run is begun with it or a finished manuscript is typeset with it.
        write_json(page, {'authors': [{'name': '\uae40\ucca0\uc218'}]})
        for arguments in (['--title-page', str(page), '--tex', *TEX],
                          ['--typeset-only', '--title-page', str(page), '--tex', *TEX]):
            code, said = self.said(arguments)
            self.assertEqual(code, 1)
            self.assertIn('\uae40 (U+AE40)', said)
            self.assertFalse(self.out.exists())
        code, said = self.said(['--title-page', str(page), '--open-findings'])
        self.assertEqual(code, 1)
        self.assertIn('--open-findings keeps the saved title page.', said)


# ----------------------------------------------------------------------------- a main result that is not the root

# A paper that is built around the identity of the step, from which the root follows: the identity is the main
# theorem, stated first and proved in the second section, and the root stands as a corollary in the last section.
MAIN_PLAN = {
    **PLAN,
    'statements': [
        {'element': 'Small.sq_step', 'kind': 'theorem', 'label': 'thm:square', 'section': 'intro', 'proof': 'tools'},
        PLAN['statements'][1],
        {'element': 'Small.root', 'kind': 'corollary', 'label': 'cor:sum', 'section': 'proof'}]}
INTRO_MAIN = r'''For a natural number $n$ let $S_n$ denote the sum of the first $n$ odd numbers. One identity carries what follows.

\begin{theorem}\label{thm:square}
For every natural number $k$, we have $k^2 + (2k + 1) = (k + 1)^2$.
\end{theorem}

It is proved in Section~\ref{sec:tools}, and Corollary~\ref{cor:sum} draws the value of $S_n$ from it.
'''
TOOLS_MAIN = r'''\begin{lemma}\label{lem:increasing}
For every natural number $n$, we have $S_n < S_{n+1}$.
\end{lemma}
\begin{proof}
The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.
\end{proof}

The theorem is the expansion of a square \cite[Book II, Proposition 4]{euclid} for the pair $k$ and $1$.

\begin{proof}[Proof of Theorem~\ref{thm:square}]
Expand the right-hand side.
\end{proof}
'''
PROOF_MAIN = r'''\begin{corollary}\label{cor:sum}
For every natural number $n$, we have $S_n = n^2$.
\end{corollary}
\begin{proof}
By induction on $n$. The sums increase by Lemma~\ref{lem:increasing}, and the step is Theorem~\ref{thm:square}.
\end{proof}
'''
MAIN_STATED = {'intro': 'thm:square', 'tools': 'lem:increasing', 'proof': 'cor:sum'}


def around_the_step():
    """A scenario in which the paper is written around `Small.sq_step` at the first attempt of every session."""
    return {'plan': [{'output/plan.json': json.dumps(MAIN_PLAN), 'output/study.md': STUDY}],
            'write:intro': [{'output/intro.tex': INTRO_MAIN, 'output/abstract.tex': ABSTRACT}],
            'write:tools': [{'output/tools.tex': TOOLS_MAIN}], 'write:proof': [{'output/proof.tex': PROOF_MAIN}],
            'read': [{'output/reading.json': json.dumps(CLEAN)}],
            'likeness': [{'output/likeness.json': json.dumps(LIKE)}],
            **{f'compare:{sid}': [{'output/comparison.json': json.dumps([{'label': label, 'verdict': 'same', 'difference': ''}])}]
               for sid, label in MAIN_STATED.items()},
            'cover': [{'output/coverage.json': '[]'}]}


class MainResultTests(PaperCase):
    """A paper whose main result is a theorem that was chosen for it, and not the declaration that settles the root."""

    def test_the_materials_and_the_plan_check_follow_a_chosen_main_result_and_are_as_before_without_one(self):
        model = replay(self.read_from)
        plain = paper.extract(self.read_from, model)
        materials = paper.extract(self.read_from, model, main='Small.sq_step')
        # The materials name the chosen theorem as the main result and still say which declaration settles the root.
        # They hold what both rest on, in dependence order, each of the two marked.
        self.assertEqual((materials['main'], materials['settles'], materials['root']['name']),
                         ('Small.sq_step', 'Small.root', 'Small.root'))
        names = [element['name'] for element in materials['elements']]
        self.assertEqual(sorted(names), sorted(element['name'] for element in plain['elements']))
        for position, element in enumerate(materials['elements']):
            for used in element['uses'] + element['mentions']:
                self.assertLess(names.index(used), position, (element['name'], used))
        self.assertEqual(([e['name'] for e in materials['elements'] if e['main']],
                          [e['name'] for e in materials['elements'] if e.get('settles')]), (['Small.sq_step'], ['Small.root']))
        # What the sessions are given says so: the head of the materials, the digest with both records in full, and
        # the list of the elements.
        files = paper.record_files(materials)
        self.assertIn('The declaration whose formal proof settles it is `Small.root`.', files['root.md'])
        self.assertEqual(paper.main_lines(materials)[0], '## The main result of the paper')
        self.assertIn('\n'.join(paper.main_lines(materials)), files['root.md'])
        self.assertIn('The recorded dependencies of `Small.root` include `Small.sq_step`. Check how the proof uses it.',
                      files['root.md'])
        self.assertIn('Give `Small.root` its own number, as a corollary or a separate theorem.', files['root.md'])
        digest = paper.render_digest(materials)
        for heading in ('## The main result of the paper, with its record in full\n\n### `Small.sq_step`',
                        '## The declaration that settles the root, with its record in full\n\n### `Small.root`'):
            self.assertIn(heading, digest)
        listed = files['elements.md'].splitlines()
        self.assertIn(' · the main result', next(line for line in listed if line.startswith('- `Small.sq_step`')))
        self.assertIn(' · settles the root', next(line for line in listed if line.startswith('- `Small.root`')))
        # The plan has the chosen theorem first in the first section, and the settling declaration as a numbered
        # statement, so that the root stands in the paper with its exact statement.
        check = lambda plan: ' '.join(paper.check_plan(materials, plan, KEYS))
        self.assertEqual(check(MAIN_PLAN), '')
        self.assertIn('state the main result Small.sq_step as a theorem in the first section', check(PLAN))
        absorbed = {**MAIN_PLAN, 'statements': MAIN_PLAN['statements'][:2], 'others': [
            PLAN['others'][0], {**PLAN['others'][1], 'into': ['Small.oddSum_mono']}, *PLAN['others'][2:],
            {'element': 'Small.root', 'treatment': 'absorbed', 'into': ['proof'], 'reason': 'It is the last step.'}]}
        self.assertIn('Give `Small.root`, the declaration that settles the root, its own number.', check(absorbed))
        # The brief of a section says which statement is the main theorem and which one states the root.
        brief = paper.render_brief(materials, MAIN_PLAN, MAIN_PLAN['sections'][2])
        self.assertIn('The paper presents `Small.sq_step` as its main result (theorem `thm:square`).', brief)
        self.assertIn('A separate declaration, `Small.root`, settles the root in Lean. The paper presents it '
                      'as corollary `cor:sum`.', brief)
        # Without a chosen main result, and when the one named is the settling declaration, nothing is different:
        # the materials, the plan check, and every text made of them.
        self.assertEqual(paper.extract(self.read_from, model, main='Small.root'), plain)
        self.assertEqual(paper.extract(self.read_from, model, main=None), plain)
        self.assertNotIn('settles', plain)
        self.assertFalse(any('settles' in element for element in plain['elements']))
        self.assertEqual((paper.main_lines(plain), paper.main_note(plain), paper.chosen_said(plain)), ([], '', []))
        self.assertEqual(paper.check_plan(plain, PLAN, KEYS), [])
        self.assertIn('state the main result Small.root as a theorem in the first section',
                      ' '.join(paper.check_plan(plain, MAIN_PLAN, KEYS)))
        self.assertNotIn('The paper presents', paper.render_brief(plain, PLAN, PLAN['sections'][2]))
        self.assertNotIn('settles the root', paper.render_digest(plain).replace('that settles the root', ''))

    def test_a_main_result_that_is_no_settled_formal_theorem_is_refused_before_anything_is_written(self):
        model = replay(self.read_from)
        self.assertEqual([paper.chosen_main(model, name) for name in (None, 'Small.root', 'Small.sq_step')],
                         [None, None, 'Small.sq_step'])
        # A proof that Lean has checked and review has held back is formal and not settled; either lack refuses it.
        informal, held = copy.deepcopy(model), copy.deepcopy(model)
        informal['elements']['Small.sq_step']['formal'] = False
        held['elements']['Small.sq_step']['settled'] = False
        neither = copy.deepcopy(held)
        neither['elements']['Small.sq_step']['formal'] = False
        for given, name, reason in ((model, 'Small.oddSum', 'it is a definition'),
                                    (model, 'Small.nothing', 'the instance has no declaration of that name'),
                                    (informal, 'Small.sq_step', 'its proof is marked settled but is not formal'),
                                    (held, 'Small.sq_step', 'its proof is formal but is not marked settled'),
                                    (neither, 'Small.sq_step', 'its proof is neither settled nor formal')):
            with self.assertRaises(paper.Stop) as refused:
                paper.chosen_main(given, name)
            self.assertIn(reason, str(refused.exception))
        # The command refuses such a main result before it launches a session or writes a file.
        with self.assertRaisesRegex(paper.Stop, 'it is a definition'):
            self.run_paper(around_the_step(), main='Small.oddSum')
        code, said = self.said(['--main', 'Small.nothing', '--tex', *TEX])
        self.assertEqual(code, 1)
        self.assertIn('--main Small.nothing: cannot use this declaration because the instance has no declaration of that name. '
                      'Choose a theorem of this instance whose own proof is marked both settled and formal.', said)
        self.assertFalse(self.out.exists())
        self.assertFalse((self.scenario / 'calls.json').exists())
        # The option belongs to a run; typesetting later and a pass over open findings keep the main result they find.
        code, said = self.said(['--main', 'Small.sq_step', '--typeset-only'])
        self.assertEqual(code, 1)
        self.assertIn('Omit --draft, --from-draft and --main with --typeset-only or --open-findings.', said)

    def test_a_paper_around_a_chosen_main_result_states_the_root_beside_it_and_keeps_the_choice_when_it_is_continued(self):
        script = around_the_step()
        script['plan'] = [{}]  # the planning session leaves nothing
        with self.assertRaises(paper.Stop):
            self.run_paper(script, main='Small.sq_step')
        launched = len(self.calls())
        materials = read_json(self.out / 'materials.json')
        self.assertEqual((materials['main'], materials['settles']), ('Small.sq_step', 'Small.root'))
        started = self.events('materials')[0]
        self.assertEqual((started['settled_by'], started['main']), ('Small.root', 'Small.sq_step'))
        # The planning session was told which theorem the paper is built around, and its digest has that record in full.
        planning = self.calls('plan')[0]
        self.assertTrue(paper.main_note(materials))
        self.assertIn(paper.main_note(materials), planning['prompt'])
        self.assertIn('## The main result of the paper, with its record in full',
                      (self.folder(planning) / 'materials-digest.md').read_text(encoding='utf-8'))
        # The run is not continued around another main result, and not around the settling declaration either.
        for other in ('Small.oddSum_mono', 'Small.root'):
            with self.assertRaisesRegex(paper.Stop, rf'used Small.sq_step as its main result\. The option --main {other} '
                                                    'conflicts with that choice'):
                self.run_paper(around_the_step(), resume=True, main=other)
        self.assertEqual(len(self.calls()), launched)
        # Continued without the option, it takes the main result from its materials. The first plan it is given has
        # the root as the main theorem and is not accepted. The run ends with one finding open.
        again = around_the_step()
        again['plan'] = ([{}] * paper.PLAN_ATTEMPTS + [{'output/plan.json': json.dumps(PLAN), 'output/study.md': STUDY}]
                         + again['plan'])
        again['cover:tools'] = [{'output/coverage.json': json.dumps([{
            'entry': 1, 'quote': 'The theorem is the expansion of a square', 'asserts': 'The theorem is a case of a known identity.',
            'nearest': 'Small.expand', 'difference': 'No element says that one is the other.'}])}]
        again['repair:narrow'] = [{'output/response.json': answered('The sentence cites the identity and asserts nothing more.', 'kept')}]
        self.assertEqual(self.run_paper(again, resume=True), 2)
        self.assertEqual(self.kinds(launched), [
            ('plan', None), ('plan', None), ('write', 'intro'), ('write', 'tools'), ('write', 'proof'), ('read', None),
            ('likeness', None), ('likeness', None), ('compare', 'intro'), ('compare', 'tools'), ('compare', 'proof'),
            ('cover', 'intro'), ('cover', 'tools'), ('repair', 'narrow-coverage-tools')])
        self.assertIn('state the main result Small.sq_step as a theorem in the first section',
                      self.calls('plan')[-1]['prompt'])
        self.assertEqual(read_json(self.out / 'plan.json'), MAIN_PLAN)
        # The writers have the head of the materials and a brief that say which statement is which.
        intro, _, proof = self.calls('write')
        self.assertIn('## The main result of the paper', (self.folder(intro) / 'root.md').read_text(encoding='utf-8'))
        brief = (self.folder(proof) / 'brief.md').read_text(encoding='utf-8')
        self.assertIn('A separate declaration, `Small.root`, settles the root in Lean. The paper presents it '
                      'as corollary `cor:sum`.', brief)
        self.assertEqual(brief, paper.render_brief(materials, MAIN_PLAN, MAIN_PLAN['sections'][2]))
        # The chosen theorem is Theorem 1.1, and the root stands in the paper as a numbered statement of its own. The
        # correspondence file names the main result and the declaration that settles the root.
        correspondence = read_json(self.out / 'correspondence.json')
        self.assertEqual((correspondence['root'], correspondence['main_result'], correspondence['settled_by']),
                         ('Small.root', 'Small.sq_step', 'Small.root'))
        self.assertEqual([(r['number'], r['label'], r['element'], r['comparison']['verdict']) for r in correspondence['statements']],
                         [('Theorem 1.1', 'thm:square', 'Small.sq_step', 'same'), ('Lemma 2.1', 'lem:increasing', 'Small.oddSum_mono', 'same'),
                          ('Corollary 3.1', 'cor:sum', 'Small.root', 'same')])
        self.assertEqual(correspondence['statements'][2]['paper_statement'], 'For every natural number $n$, we have $S_n = n^2$.')
        # A pass over the open findings and typesetting later read the materials around the same main result.
        launched = len(self.calls())
        code, said = self.said(['--open-findings', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('finished (open_findings) with 1 open finding', said)
        self.assertEqual(self.run_paper(around_the_step(), only=True), 2)
        self.assertEqual(read_json(self.out / 'correspondence.json')['main_result'], 'Small.sq_step')
        self.assertEqual(len(self.calls()), launched)

    def test_a_draft_records_its_main_result_and_the_paper_from_it_is_written_around_the_same_one(self):
        texts = {'thm:square': 'For every natural number $k$, we have $k^2 + (2k + 1) = (k + 1)^2$.',
                 'lem:increasing': 'For every natural number $n$, we have $S_n < S_{n+1}$.', 'cor:sum': MAIN_TEXT}
        script = {'plan': [{'output/plan.json': json.dumps({**MAIN_PLAN, 'citations': []}), 'output/study.md': STUDY}],
                  **{f'sketch:{sid}': [{'output/sketch.json': json.dumps(
                      {'statements': [{'label': label, 'text': texts[label], 'gap': None}], 'formulas': [], 'assertions': []})}]
                     for sid, label in MAIN_STATED.items()},
                  **{f'compare:{sid}': [{'output/comparison.json': json.dumps(
                      [{'label': label, 'verdict': 'same', 'difference': '', 'text': ''}])}] for sid, label in MAIN_STATED.items()}}
        self.assertEqual(self.run_paper(script, draft=True, main='Small.sq_step'), 0)
        draft = read_json(self.out / 'draft.json')
        self.assertEqual((draft['main'], [(s['label'], s['element']) for s in draft['statements']]),
                         ('Small.sq_step', [('thm:square', 'Small.sq_step'), ('lem:increasing', 'Small.oddSum_mono'),
                                            ('cor:sum', 'Small.root')]))
        launched = len(self.calls())
        folder, self.out = self.out, self.root / 'paper-from-draft'
        # A paper from this draft is not written around another main result, whether another theorem is named or
        # the settling declaration.
        for other in ('Small.oddSum_mono', 'Small.root'):
            with self.assertRaisesRegex(paper.Stop, rf'used Small.sq_step as its main result\. The option --main {other} '
                                                    'conflicts with that choice'):
                self.run_paper(around_the_step(), from_draft=folder, main=other)
        self.assertFalse(self.out.exists())
        # Without the option, the run takes the main result from the draft, and the same one may be named again.
        for arguments in ([], ['--main', 'Small.sq_step']):
            code, said = self.said(['--from-draft', str(folder), '--dry-run', *arguments, '--tex', *TEX])
            self.assertEqual(code, 0)
            self.assertIn('The main result of the paper is Small.sq_step; the declaration that settles the root is Small.root.', said)
        # A draft that was made around the settling declaration is not turned into a paper around another theorem.
        plain = self.root / 'plain-draft'
        plain.mkdir()
        write_json(plain / 'plan.json', PLAN)
        write_json(plain / 'draft.json', {'statements': [], 'formulas': [], 'gaps': [], 'citations': []})
        (plain / 'study.md').write_text(STUDY, encoding='utf-8', newline='\n')
        with self.assertRaisesRegex(paper.Stop, 'used the declaration that settles the root as its main result'):
            self.run_paper(around_the_step(), from_draft=plain, main='Small.sq_step')
        code, said = self.said(['--from-draft', str(plain), '--dry-run', '--main', 'Small.root', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertNotIn('The main result of the paper is', said)
        self.assertFalse(self.out.exists())
        self.assertEqual(len(self.calls()), launched)
        # Write from the first draft without repeating --main.
        self.assertEqual(self.run_paper(around_the_step(), from_draft=folder), 0)
        self.assertEqual(self.kinds(launched)[0], ('write', 'intro'))
        intro = next(call for call in self.calls('cover') if call['section'] == 'intro')
        self.assertIn('Check its account of the main result against `Small.sq_step`.', intro['prompt'])
        result = read_json(self.out / 'correspondence.json')
        self.assertEqual((result['main_result'], result['settled_by']), ('Small.sq_step', 'Small.root'))
        self.assertEqual([(row['label'], row['element']) for row in result['statements']],
                         [(row['label'], row['element']) for row in draft['statements']])


# ----------------------------------------------------------------------------- what the readings leave open

# The manuscript as the resolving session leaves it: the first lemma has no number any more and is written into the
# proof of the main theorem, and the second lemma stands in the section that uses it, so the section `tools` is gone.
JOINED_PLAN = {
    **PLAN,
    'sections': [PLAN['sections'][0],
                 {'id': 'proof', 'title': 'Proof of the main theorem', 'content': 'The identity of the step, and the induction.',
                  'exemplars': ['epsilon', 'zeta']}],
    'statements': [PLAN['statements'][0],
                   {'element': 'Small.sq_step', 'kind': 'lemma', 'label': 'lem:square', 'section': 'proof'}],
    'others': [PLAN['others'][0],
               {'element': 'Small.oddSum_succ', 'treatment': 'absorbed', 'into': ['Small.root']},
               {'element': 'Small.oddSum_mono', 'treatment': 'absorbed', 'into': ['Small.root'],
                'reason': 'The induction uses it in one clause, and nothing else refers to it.'},
               PLAN['others'][2],
               {'element': 'Small.expand', 'treatment': 'cited', 'section': 'proof'}]}
JOINED_PROOF = r'''The induction rests on one identity, the expansion of a square \cite[Book II, Proposition 4]{euclid} for the pair $k$ and $1$.

\begin{lemma}\label{lem:square}
For every natural number $k$, $k^2 + (2k + 1) = (k + 1)^2$.
\end{lemma}
\begin{proof}
We have $(k + 1)^2 = k^2 + 2k + 1$.
\end{proof}

\begin{proof}[Proof of Theorem~\ref{thm:main}]
By induction on $n$. The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$, and the step is Lemma~\ref{lem:square}.
\end{proof}
'''
EXPECTED = 'The reader is expected to expand a square.'


def restructuring():
    """A scenario in which the one reading leaves a finding, and the resolving session answers it by another structure.

    The narrow repair after each reading keeps the text. The first resolving session returns a plan that says
    nothing of the lemma that lost its number; the second returns the plan of the manuscript it leaves. The
    reading after it finds something in the section that was rewritten."""
    script = good()
    script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION]})},
                      {'output/reading.json': json.dumps({**CLEAN, 'findings': [BASE]})}]
    script['repair:narrow'] = [{'output/response.json': answered(EXPECTED, 'kept')}]
    moved = {'output/proof.tex': JOINED_PROOF,
             'output/response.json': answered('The lemma stands where it is used, with its expansion written out.')}
    script['resolve'] = [{**moved, 'output/plan.json': json.dumps({**JOINED_PLAN, 'others': JOINED_PLAN['others'][:2]
                                                                    + JOINED_PLAN['others'][3:]})},
                         {**moved, 'output/plan.json': json.dumps(JOINED_PLAN)}]
    # The lemma was reworded, so its present text has no verdict; it is compared before the running text is.
    script['compare:proof'] = [{'output/comparison.json': json.dumps([SAME[2]])}]
    # The plan that the second resolving session returns gives no number to the first lemma, and cites in `proof`.
    script['place'] = found_at(('oddSum', 'sec:intro'), ('oddSum_succ', 'thm:main'), ('oddSum_mono', 'thm:main'),
                               ('expand', 'sec:proof'))
    return script


# The plan of JOINED_PLAN with one section more, which states nothing, and the text of that section.
REMARKED_PLAN = {**JOINED_PLAN, 'sections': JOINED_PLAN['sections'] + [
    {'id': 'remarks', 'title': 'Remarks', 'content': 'How the identity of the step is used.', 'exemplars': ['alpha', 'beta']}]}
REMARKS = 'The identity of the step is used for one value of $k$ at a time.\n'


def unsettled():
    """A scenario in which the manuscript that the resolving session returns cannot be typeset, whatever is repaired.

    The one reading leaves two findings, and the narrow repair keeps the text at both. The resolving session
    answers the first by the structure of `restructuring` and by a section of its own, in which a macro stands
    that TeX does not know, and keeps the text at the second. Every repair of the typesetting leaves the macro."""
    script = good()
    script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION, GAIN]})}]
    script['repair:narrow'] = [{'output/response.json': answers('kept', 'kept')}]
    script['resolve'] = [{'output/proof.tex': JOINED_PROOF, 'output/remarks.tex': REMARKS + '\\undefinedmacro\n',
                          'output/plan.json': json.dumps(REMARKED_PLAN), 'output/response.json': answers('revised', 'kept')}]
    script['repair:typeset'] = [{'output/remarks.tex': REMARKS + f'\\undefinedmacro % attempt {n}\n'} for n in range(9)]
    return script


def kept_when_put_back():
    """The list `kept` at the end of a run of that scenario in which the manuscript of the resolving session was put
    back: the finding that the session answered by a change, and the one at which it kept the text."""
    return [{'check': paper.READING, 'finding': {**EXPANSION, 'open_because': paper.KEPT + 'kept 1'},
             'reason': paper.RESOLVE_UNDONE},
            {'check': paper.READING, 'finding': {**GAIN, 'open_because': paper.KEPT + 'kept 2'}, 'reason': 'kept 2'}]


class ResolveTests(PaperCase):
    """The session that closes what the readings left open, and may change the structure of the paper for it."""

    def test_resolution_can_change_the_sections_but_must_keep_the_six_papers_in_order(self):
        run = paper.Paper(self.read_from, self.out, TEX, {})
        run.materials = self.settled_materials()
        run.collection, run.papers, _ = paper.load_collection()
        run.take_plan(PLAN, STUDY)
        self.out.mkdir()
        run.keep(PARTS)
        revised = restructuring()['resolve'][1]
        wrong = dict(JOINED_PLAN, exemplars=CHOSEN[::-1])
        self.assertEqual(paper.check_plan(run.materials, wrong, KEYS), [])
        write_json(self.scenario / 'script.json', {'resolve': [
            {**revised, 'output/plan.json': json.dumps(wrong)}, revised]})
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command):
            plan, parts, _ = run.resolve_session([{'finding': 1, 'check': paper.READING, 'reported': EXPANSION}])
        first, retry = self.calls('resolve')
        self.assertIn('including its order', first['prompt'])
        self.assertNotIn('choose the papers afresh', first['prompt'])
        self.assertIn('Copy "exemplars" from plan.json in the original order.', retry['prompt'])
        self.assertEqual(read_json(self.folder(retry) / 'plan.json'), PLAN)
        self.assertEqual(read_json(self.folder(retry) / 'previous-output/plan.json'), wrong)
        self.assertEqual(plan, JOINED_PLAN)
        self.assertEqual(parts['proof'], JOINED_PROOF)

    def test_the_resolving_session_may_change_the_structure_and_the_run_follows_the_plan_it_returns(self):
        self.configure(roles={'review': [{'model': 'claude/opus', 'effort': 'high'}]})
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(restructuring()), 0)
        self.assertEqual(self.kinds(4), [
            ('read', None), ('repair', 'narrow-reading-tools'), ('likeness', None), ('likeness', None), *COMPARED,
            ('resolve', None), ('resolve', None), ('read', None), ('repair', 'narrow-reading-proof'),
            ('compare', 'intro'), ('compare', 'proof'), ('cover', 'intro'), ('cover', 'proof'), *PLACED])
        # The resolving session has what a repair of the whole manuscript has, and every open finding of the readings
        # with the reason it was left open. It is a session of the model that writes.
        first, second = self.calls('resolve')
        left = {**EXPANSION, 'open_because': paper.KEPT + EXPECTED}
        self.assertEqual(read_json(self.folder(first) / 'findings.json'),
                         {'understanding': CLEAN['understanding'], 'findings': [{'finding': 1, 'check': paper.READING, 'reported': left}]})
        self.assertTrue({'paper-method.md', 'plan.json', 'paper.tex', 'study.md', 'parts/abstract.tex', 'parts/intro.tex',
                         'parts/tools.tex', 'parts/proof.tex', *RECORD_FILES} <= set(first['given']))
        self.assertEqual((self.folder(first) / 'paper-method.md').read_text(encoding='utf-8'),
                         paper.method_before_checks())
        self.assertEqual(self.given(first), sorted(CHOSEN))
        writer = read_json(self.instance / 'settings.json')['models'][0]
        for call in (self.calls('write')[0], first, second):
            session = read_json(self.folder(call) / 'session.json')
            self.assertEqual((session['model'], session['effort']), (writer['model'], writer['effort']))
        # This run was not told to keep its title (`keep_title`): the session may change the title of the paper too.
        self.assertIn('change the title of the paper or of a section,', first['prompt'])
        self.assertNotIn(paper.RESOLVE_TITLE_KEPT.strip(), first['prompt'])
        # A plan that does not pass the check of the plan goes back with the reasons, as the first plan does.
        self.assertIn('output/plan.json: the plan omits these elements: Small.oddSum_mono',
                      second['prompt'])
        # The parts on disk, the plan and the correspondence follow the plan that was returned.
        self.assertEqual(read_json(self.out / 'plan.json'), JOINED_PLAN)
        self.assertEqual(sorted(path.name for path in (self.out / 'parts').iterdir()), ['abstract.tex', 'intro.tex', 'proof.tex'])
        self.assertEqual(self.part('proof'), JOINED_PROOF)
        tex = (self.out / 'paper.tex').read_text(encoding='utf-8')
        self.assertNotIn('\\section{Preliminaries}', tex)
        self.assertNotIn('lem:increasing', tex)
        resolved = self.events('resolve')[0]
        self.assertEqual((resolved['changed'], resolved['removed'], resolved['plan'], resolved['response'][0]['action']),
                         (['proof'], ['tools'], True, 'revised'))
        correspondence = read_json(self.out / 'correspondence.json')
        self.assertEqual([(r['number'], r['label'], r['comparison']['verdict']) for r in correspondence['statements']],
                         [('Theorem 1.1', 'thm:main', 'same'), ('Lemma 2.1', 'lem:square', 'same')])
        self.assertEqual({o['element']: o['treatment'] for o in correspondence['others']}['Small.oddSum_mono'], 'absorbed')
        # The merger changes the context of both numbered results. The dropped label has no verdict.
        self.assertEqual([call['section'] for call in self.calls('compare')[-2:]], ['intro', 'proof'])
        compared = self.calls('compare')[-1]
        self.assertEqual([s['label'] for s in read_json(self.folder(compared) / 'statements.json')], ['lem:square'])
        self.assertEqual(sorted(read_json(self.out / 'state.json')['compared']), ['lem:square', 'thm:main'])
        # The manuscript was read by itself after the session that may rewrite, and the repair of what that reader
        # found worked from the brief of the new plan.
        reread = self.calls('read')[-1]
        self.assertIn('We have $(k + 1)^2 = k^2 + 2k + 1$.', (self.folder(reread) / 'paper.tex').read_text(encoding='utf-8'))
        repair = self.calls('repair')[-1]
        self.assertEqual((self.folder(repair) / 'brief.md').read_text(encoding='utf-8'),
                         paper.render_brief(self.materials(), JOINED_PLAN, JOINED_PLAN['sections'][1]))
        # The findings of the readings are closed. The one that the resolving session answered by a change is gone;
        # the one that the last narrow repair answered with a reason is listed with that reason, and nothing is open.
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']),
                         ('complete', [], [{'check': paper.READING, 'finding': BASE, 'reason': paper.KEPT + EXPECTED}]))
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['done'], state['resolve'], state['kept']),
                         ({'reading': True, 'likeness': True, 'rereading': True, 'comparison': True, 'resolve': True,
                           'coverage': True, 'placement': True}, None, end['kept']))
        self.assertFalse((self.out / 'resolve').exists())
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def test_a_run_stopped_after_the_resolving_session_is_continued_with_the_plan_and_the_parts_it_returned(self):
        script = restructuring()
        script['read'][1] = {}  # the reading after the resolving session leaves nothing
        with patch('paper.READING_ROUNDS', 1):
            with self.assertRaises(paper.Stop):
                self.run_paper(script)
            launched = len(self.calls())
            state = read_json(self.out / 'state.json')
            self.assertEqual((state['resolve']['step'], state['rewritten'], 'resolve' in state['done'], state['open'], state['kept']),
                             ('read', True, False, [], []))
            self.assertEqual(read_json(self.out / 'plan.json'), JOINED_PLAN)
            # As a run would be that was stopped while it put the parts and the plan in place: the state says that
            # this is to be done, and the folder still has the section that is gone and the plan before.
            write_json(self.out / 'state.json', {**state, 'resolve': {**state['resolve'], 'step': 'place'}})
            write_json(self.out / 'plan.json', PLAN)
            (self.out / 'parts' / 'tools.tex').write_text(TOOLS, encoding='utf-8', newline='\n')
            (self.out / 'parts' / 'proof.tex').write_text(PROOF, encoding='utf-8', newline='\n')
            # A dry run says at which step the run goes on, and that the resolving session is not launched again.
            code, said = self.said(['--resume', '--dry-run', '--tex', *TEX])
            self.assertEqual(code, 0)
            self.assertIn('The resolution editor returned the revisions. The run paused at step "place" of '
                          'resolve. Resuming continues from there without repeating the editorial session, then '
                          'runs the remaining stages.', said)
            again = restructuring()
            again['read'] = [{'output/reading.json': json.dumps(CLEAN)}]
            self.assertEqual(self.run_paper(again, resume=True), 0)
        # The resolving session is not launched again: what it returned is put in place, and the run goes on with
        # the reading, the comparison of the reworded lemma and the comparison of the running text.
        self.assertEqual(self.kinds(launched), [('read', None), ('compare', 'intro'), ('compare', 'proof'), ('cover', 'intro'), ('cover', 'proof'), *PLACED])
        self.assertEqual(read_json(self.out / 'plan.json'), JOINED_PLAN)
        self.assertEqual(sorted(path.name for path in (self.out / 'parts').iterdir()), ['abstract.tex', 'intro.tex', 'proof.tex'])
        self.assertEqual(self.part('proof'), JOINED_PROOF)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], []))
        self.assertFalse((self.out / 'resolve').exists())

    def test_a_late_difference_is_open_even_if_the_run_stops_at_the_comparison_event(self):
        script = restructuring()
        difference = 'The manuscript omits the range of the identity.'
        script['compare:proof'] = [{'output/comparison.json': json.dumps([
            {**SAME[2], 'verdict': 'differs', 'difference': difference}])}]
        expected = [{'check': paper.COMPARISON, 'after_repairs': 0, 'problems': [
            {'label': 'lem:square', 'difference': difference, 'open_because': paper.DIFFERS_LATE}]}]
        event = paper.Paper.event

        def interrupt(run, name, **fields):
            event(run, name, **fields)
            if name == 'comparison' and fields.get('statements') == ['thm:main', 'lem:square']:
                raise KeyboardInterrupt

        with patch('paper.READING_ROUNDS', 1):
            with patch.object(paper.Paper, 'event', interrupt), self.assertRaises(KeyboardInterrupt):
                self.run_paper(script)
            state = read_json(self.out / 'state.json')
            self.assertEqual(state['compared']['lem:square']['verdict'], 'differs')
            self.assertEqual(state['open'], expected)
            # The first continuation stops again when neither reader of the introduction submits a report.
            launched = len(self.calls())
            script['cover:intro'] = [{}]
            with self.assertRaisesRegex(paper.Stop, r'No usable output for cover \(intro\)'):
                self.run_paper(script, resume=True)
            self.assertEqual(self.kinds(launched), [('cover', 'intro')] * 2)
            # Both continuations reuse the verdict and keep the difference open.
            launched = len(self.calls())
            self.assertEqual(self.run_paper(restructuring(), resume=True), 2)
        self.assertEqual(self.kinds(launched), [('cover', 'intro'), ('cover', 'proof'), *PLACED])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('open_findings', expected))

    def test_a_resolving_session_that_changes_the_notation_has_every_numbered_statement_compared_again(self):
        late = 'With the sum counted from zero, the manuscript states the identity for $k + 1$.'
        script = restructuring()
        # The resolving session changes what a symbol of the plan means, and no part.
        counted = {**PLAN, 'notation': [{**PLAN['notation'][0], 'meaning': 'the sum of the odd numbers up to $2n + 1$'}]}
        script['resolve'] = [{'output/plan.json': json.dumps(counted),
                              'output/response.json': answered('The sum is counted from zero.')}]
        # The comparison that follows finds that the second lemma, read with that notation, says something else.
        script['compare:tools'] = [{'output/comparison.json': json.dumps(SAME[1:])},
                                   {'output/comparison.json': json.dumps([SAME[1], {**SAME[2], 'verdict': 'differs',
                                                                                    'difference': late}])}]
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 2)
        # No statement has another text, and each had its verdict. All are compared once more, before the running
        # text, by sessions that are told why; no part changed, so the manuscript is not read again.
        self.assertEqual(self.kinds(4), [('read', None), ('repair', 'narrow-reading-tools'), ('likeness', None),
                                         ('likeness', None), *COMPARED, ('resolve', None), *COMPARED, *COVERED])
        again = self.calls('compare')[-2:]
        self.assertEqual([[s['label'] for s in read_json(self.folder(call) / 'statements.json')] for call in again],
                         [['thm:main'], ['lem:increasing', 'lem:square']])
        for call in again:
            self.assertIn('only statements in this section without a current comparison. A repair may have '
                          'changed the text or notation', call['prompt'])
        self.assertEqual(read_json(self.out / 'plan.json'), counted)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['kept'], end['open']), ('open_findings', [], [
            {'check': paper.COMPARISON, 'after_repairs': 0, 'problems': [
                {'label': 'lem:square', 'difference': late, 'open_because': paper.DIFFERS_LATE}]}]))

    def test_a_part_that_a_repair_changes_after_the_resolving_session_returned_a_plan_alone_is_read_again(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps({**CLEAN, 'findings': [EXPANSION]})},
                          {'output/reading.json': json.dumps(CLEAN)}]
        script['repair:narrow'] = [{'output/response.json': answered(EXPECTED, 'kept')}]
        # The resolving session returns a plan in which the second lemma is a proposition, and no part.
        renamed = {**PLAN, 'statements': PLAN['statements'][:2] + [{**PLAN['statements'][2], 'kind': 'proposition'}]}
        script['resolve'] = [{'output/plan.json': json.dumps(renamed),
                              'output/response.json': answered('The identity is stated as a proposition.')}]
        # The machine checks find a lemma where that plan has a proposition, and their repair changes the part.
        stated = TOOLS.replace('\\begin{lemma}\\label{lem:square}', '\\begin{proposition}\\label{lem:square}') \
            .replace('(k + 1)^2$.\n\\end{lemma}', '(k + 1)^2$.\n\\end{proposition}')
        script['repair:machine'] = [{'output/tools.tex': stated}]
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(script), 0)
        # The session changed no part and the repair that followed it changed one, so the manuscript is read again.
        self.assertEqual(self.kinds(4), [('read', None), ('repair', 'narrow-reading-tools'), ('likeness', None),
                                         ('likeness', None), *COMPARED, ('resolve', None), ('repair', 'machine-tools'),
                                         ('read', None), *COMPARED, *COVERED, *PLACED])
        resolved = self.events('resolve')[0]
        self.assertEqual((resolved['changed'], resolved['removed'], resolved['plan']), ([], [], True))
        reread = self.calls('read')[-1]
        self.assertIn('\\begin{proposition}\\label{lem:square}',
                      (self.folder(reread) / 'paper.tex').read_text(encoding='utf-8'))
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], []))

    def test_a_manuscript_that_fails_as_the_resolving_session_leaves_it_is_put_back_and_the_run_goes_on(self):
        with patch('paper.READING_ROUNDS', 1):
            self.assertEqual(self.run_paper(unsettled()), 0)
        # The repairs of the typesetting did not help. The resolving session is not launched again and nothing is read
        # again: the run goes on with the comparison of the running text, of the sections of the plan that is back.
        self.assertEqual(self.kinds(4), [('read', None), ('repair', 'narrow-reading-tools'), ('likeness', None),
                                         ('likeness', None), *COMPARED, ('resolve', None)]
                         + [('repair', 'typeset')] * paper.REPAIR_ROUNDS + COVERED)
        undone = self.events('resolve undone')
        self.assertEqual([event['check'] for event in undone], [paper.TYPESETTING])
        self.assertIn('Undefined control sequence', ' '.join(undone[0]['problems']))
        # The plan and the parts are those that the readings left: the section that the session had taken out is
        # back, and the section that it had made is gone.
        self.assertEqual(read_json(self.out / 'plan.json'), PLAN)
        self.assertEqual(sorted(path.name for path in (self.out / 'parts').iterdir()),
                         ['abstract.tex', 'intro.tex', 'proof.tex', 'tools.tex'])
        self.assertEqual((self.part('tools'), self.part('proof')), (TOOLS, PROOF))
        self.assertNotIn('undefinedmacro', (self.out / 'paper.tex').read_text(encoding='utf-8'))
        self.assertTrue((self.out / 'paper.pdf').is_file())
        # So are the verdicts: the lemma that had lost its number has the verdict it had, and nothing is compared again.
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([(row['label'], row['comparison']['verdict']) for row in rows], [(label, 'same') for label in LABELS])
        # Both findings are closed with a reason: the one that the session had answered by a change with the reason
        # that the change was put back, the other with the reason of the session.
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], kept_when_put_back()))
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['resolve'], state['done']['resolve'], state['done']['placement']), (None, True, True))
        self.assertFalse((self.out / 'resolve').exists())

    def test_a_run_stopped_while_such_a_manuscript_is_settled_or_put_back_is_continued_there(self):
        late = 'The manuscript states the inequality without its range.'
        script = unsettled()
        # The one comparison finds that the first lemma differs. No repair follows it, so the difference is open.
        script['compare:tools'] = [{'output/comparison.json': json.dumps([{**SAME[1], 'verdict': 'differs', 'difference': late},
                                                                          SAME[2]])}]
        differing = [{'check': paper.COMPARISON, 'after_repairs': 0, 'problems': [{'label': 'lem:increasing', 'difference': late}]}]
        real = paper.Paper.settle

        def halted(run, rounds=paper.REPAIR_ROUNDS):
            """The settling of a run, which is stopped where the manuscript is checked without repairs."""
            if rounds == 0:
                raise paper.Stop('halted for the test')
            return real(run, rounds)

        with patch('paper.READING_ROUNDS', 1), patch('paper.COMPARISON_ROUNDS', 1):
            # The first repair of the typesetting leaves nothing, so the run stops while the manuscript of the
            # resolving session is settled. That session took the number from the lemma that differs.
            with self.assertRaises(paper.Stop):
                self.run_paper({**script, 'repair:typeset': [{}]})
            state = read_json(self.out / 'state.json')
            self.assertEqual((state['resolve']['step'], [item['check'] for item in state['open']], sorted(state['compared'])),
                             ('settle', [paper.READING], ['lem:square', 'thm:main']))
            # Continued, the run settles that manuscript once, with the repairs of one settling, and then puts back the
            # manuscript before it. There the run is stopped again.
            launched = len(self.calls())
            with patch.object(paper.Paper, 'settle', halted), self.assertRaises(paper.Stop):
                self.run_paper(script, resume=True)
            self.assertEqual(self.kinds(launched), [('repair', 'typeset')] * paper.REPAIR_ROUNDS)
            self.assertEqual(read_json(self.out / 'state.json')['resolve']['step'], 'undo')
            self.assertEqual((read_json(self.out / 'plan.json'), (self.out / 'parts' / 'remarks.tex').exists()), (PLAN, False))
            # As a run would be that was stopped while it put the manuscript back, after the parts and before the
            # plan: the state says that this is to be done, and the folder has the plan of the session, of which the
            # section that the session made has no part any more.
            write_json(self.out / 'plan.json', REMARKED_PLAN)
            launched = len(self.calls())
            self.assertEqual(self.run_paper(script, resume=True), 2)
        # No session is launched for the manuscript again: it is put back, and the run goes on with the running text.
        self.assertEqual(self.kinds(launched), COVERED)
        self.assertEqual(len(self.events('resolve undone')), 1)
        self.assertEqual(read_json(self.out / 'plan.json'), PLAN)
        self.assertEqual((self.part('tools'), self.part('proof')), (TOOLS, PROOF))
        # The difference of the lemma is open again, with its verdict, and the findings of the readings are closed.
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([row['comparison']['verdict'] for row in rows], ['same', 'differs', 'same'])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('open_findings', differing, kept_when_put_back()))
        self.assertEqual(read_json(self.out / 'state.json')['resolve'], None)
        self.assertFalse((self.out / 'resolve').exists())


# ----------------------------------------------------------------------------- the running text

SHARP = 'In particular $S_n \\ge n$ for every $n$, and this bound is sharp.'
TOOLS_SHARP = TOOLS + '\n' + SHARP + '\n'
UNCOVERED = {'entry': 2, 'quote': SHARP, 'asserts': 'The sums are at least $n$, with equality somewhere.',
             'nearest': 'Small.oddSum_mono', 'difference': 'No element bounds $S_n$ from below by $n$ or says where equality holds.'}
REPORTED = {'where': 'the running text of the section "Preliminaries"', 'section': 'sec:tools',
            **{key: UNCOVERED[key] for key in ('quote', 'asserts', 'nearest', 'difference')}}


def asserting(kept=None):
    """A scenario in which the section `tools` ends with a sentence that no element covers.

    The repair cuts the sentence, or with `kept` keeps it and gives that as its reason."""
    script = good()
    script['write:tools'] = [{'output/tools.tex': TOOLS_SHARP}]
    script['cover:tools'] = [{'output/coverage.json': json.dumps([UNCOVERED])}, {'output/coverage.json': '[]'}]
    script['repair:narrow'] = [{'output/response.json': answered(kept, 'kept')}] if kept \
        else [{'output/tools.tex': TOOLS, 'output/response.json': answered('The sentence is cut.')}]
    script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], 'Nothing after it rests on the sentence.')], [(1, True, '')])}]
    return script


class CoverageTests(PaperCase):
    """The running text of the manuscript compared with the elements, and the pass that closes what a finished run left open."""

    def test_commented_proof_boundaries_leave_the_claim_in_running_text(self):
        claim = r'Only $5\%$ of the sums are positive.'
        parts = {**PARTS, 'tools': TOOLS + '\n' + r'% \begin{proof}' + '\n' + claim + '\n' + r'% \end{proof}' + '\n'}
        spans = paper.assemble(PLAN, parts)[1]
        entries = paper.running_text(PLAN, parts, spans)['tools']
        self.assertIn(claim, [entry['text'] for entry in entries])
        self.assertEqual(paper.uncommented(r'row\\% comment'), 'row' + r'\\')

    def test_the_running_text_is_what_stands_outside_the_statements_and_the_proofs(self):
        tools = TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', '\n'.join([
            'We have', '\\begin{equation}\\label{eq:tools-gain}', 'S_{n+1} - S_n = 2n + 1.', '\\end{equation}',
            'A second display is used here alone:', '\\begin{equation}\\label{eq:tools-local}', '2n + 1 > 0.', '\\end{equation}',
            'By \\eqref{eq:tools-local} the claim follows.'])) + '\n% A comment alone asserts nothing.\n'
        proof = PROOF.replace('The sums increase by', 'The sums increase by \\eqref{eq:tools-gain} and')
        parts = {**PARTS, 'tools': tools, 'proof': proof}
        tex, spans = paper.assemble(PLAN, parts)
        found = paper.running_text(PLAN, parts, spans)
        # The abstract goes with the first section. A numbered statement and a proof are left out, and what stands
        # before and after them is given paragraph by paragraph.
        self.assertEqual([(e['entry'], e['kind'], e['part'], e['text']) for e in found['intro']], [
            (1, 'running text', 'abstract', ABSTRACT.strip()),
            (2, 'running text', 'intro', INTRO.split('\n')[0]),
            (3, 'running text', 'intro', 'The proof, in Section~\\ref{sec:proof}, is an induction whose step is Lemma~\\ref{lem:square}.')])
        # Of a proof, a displayed formula is given when text outside that proof refers to it, and no other.
        self.assertEqual([(e['entry'], e['kind'], e.get('labels')) for e in found['tools']],
                         [(1, 'formula of a proof, referred to from outside that proof', ['eq:tools-gain']),
                          (2, 'running text', None)])
        self.assertIn('S_{n+1} - S_n = 2n + 1.', found['tools'][0]['text'])
        self.assertTrue(found['tools'][1]['text'].startswith('The next lemma is the expansion of a square'))
        # A section that consists of a proof has no running text.
        self.assertEqual(found['proof'], [])
        # Each entry names the lines of the manuscript at which it stands.
        lines = tex.split('\n')
        for entry in found['intro'] + found['tools'][1:]:
            self.assertEqual(lines[int(entry['lines']) - 1], entry['text'])
        first, last = map(int, found['tools'][0]['lines'].split(' to '))
        self.assertEqual((lines[first - 1], lines[last - 1]), ('\\begin{equation}\\label{eq:tools-gain}', '\\end{equation}'))

    def test_a_sentence_that_no_element_covers_is_cut_and_the_section_is_compared_once_more(self):
        script = asserting()
        # The first session for the introduction names an absent entry but a real element.
        script['cover:intro'] = [{'output/coverage.json': json.dumps([{**UNCOVERED, 'entry': 9, 'quote': ABSTRACT_QUOTE}])},
                                 {'output/coverage.json': '[]'}]
        # On rechecking the edited section, only the element name is invalid.
        unknown = {**UNCOVERED, 'entry': 1, 'quote': 'The next lemma is the expansion of a square', 'nearest': 'Small.nothing'}
        script['cover:tools'].insert(1, {'output/coverage.json': json.dumps([unknown])})
        # The first session for the section `tools` gives the sentence it reports in other words than the text has.
        script['cover:tools'].insert(0, {'output/coverage.json': json.dumps([{**UNCOVERED, 'quote': 'The bound $S_n \\ge n$ is sharp.'}])})
        self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(self.kinds(7), [*COMPARED, ('cover', 'intro'), ('cover', 'intro'), ('cover', 'tools'), ('cover', 'tools'),
                                         ('repair', 'narrow-coverage-tools'), ('changes', None),
                                         ('cover', 'tools'), ('cover', 'tools'), *PLACED, *COMPARED])
        # The session of a section has the running text of the section as a list, the records in full of the
        # section's elements and every other element by what it says, and the manuscript.
        again, covering, requoted = self.calls('cover')[1:4]
        self.assert_independent_retry(again, '"entry", the number of an entry of text.json')
        self.assert_independent_retry(self.calls('cover')[-1], '"nearest", the name of an element as elements.md gives it')
        # A reported passage is later found in the manuscript by the words quoted for it, so a report whose quotation
        # the text does not have word for word goes back, with the entry it names.
        self.assert_independent_retry(requoted, '"quote" is copied exactly from the text of its entry',
                                      'it is not in entry 2')
        self.assertEqual(covering['given'], sorted(['paper-method.md', 'paper.tex', 'prompt.txt', 'records.md', 'session.json',
                                                    'text.json', 'elements.md'] + RECORD_FILES[3:]))
        # Of the method it has the sections by which it judges.
        method = (self.folder(covering) / 'paper-method.md').read_text(encoding='utf-8')
        self.assertEqual([line[3:] for line in method.splitlines() if line.startswith('## ')],
                         ['The reader', 'What the running text asserts', 'Results from the literature'])
        entries = read_json(self.folder(covering) / 'text.json')
        self.assertEqual([(e['entry'], e['kind'], e['part']) for e in entries],
                         [(1, 'running text', 'tools'), (2, 'running text', 'tools')])
        self.assertEqual(entries[1]['text'], SHARP)
        self.assertEqual([e['part'] for e in read_json(self.folder(again) / 'text.json')], ['abstract', 'intro', 'intro'])
        full, rest = (self.folder(covering) / 'records.md').read_text(encoding='utf-8').split(
            '\n## Summaries of the remaining elements\n')
        self.assertEqual([line for line in full.splitlines() if line.startswith('### ')],
                         ['### `Small.oddSum_succ`', '### `Small.oddSum_mono`', '### `Small.expand`', '### `Small.sq_step`'])
        self.assertIn('**Proof.**\n\nExpand $(k + 1)^2$ by `Small.expand`.', full)
        self.assertEqual([line for line in rest.splitlines() if line.startswith('### ')],
                         ['### `Small.oddSum`', '### `Small.oddSum_mono_weak`', '### `Small.root`'])
        self.assertNotIn('**Proof.**', rest)
        self.assertEqual(read_json(self.folder(covering) / 'session.json')['model'],
                         read_json(self.folder(self.calls('compare')[0]) / 'session.json')['model'])
        # What was reported goes to the narrow repair of its section, as a finding of its own kind.
        repair = self.calls('repair')[0]
        self.assertEqual(read_json(self.folder(repair) / 'findings.json'), [REPORTED])
        self.assertIn('Keep this repair narrow. Change only the passages named in the findings', repair['prompt'])
        self.assertTrue({'brief.md', 'parts/tools.tex'} <= set(repair['given']))
        # The change is read as after every narrow repair, by a session that is told what kind of finding it answers.
        given = read_json(self.folder(self.calls('changes')[0]) / 'changes.json')
        self.assertEqual([(f['finding'], f['check'], f['reported']) for f in given['findings']], [(1, paper.COVERAGE, REPORTED)])
        self.assertEqual([(c['part'], c['before'], c['after']) for c in given['changes']], [('tools', '\n' + SHARP, '')])
        # The section that changed is compared once more, alone, on the text as it stands; nothing is open.
        last = self.calls('cover')[-1]
        self.assertEqual([e['text'] for e in read_json(self.folder(last) / 'text.json')], [entries[0]['text']])
        self.assertEqual([(e['round'], e['sections'], len(e['uncovered'])) for e in self.events('coverage')],
                         [(1, ['intro', 'tools'], 1), (2, ['tools'], 0)])
        self.assertEqual(self.part('tools'), TOOLS)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], []))
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['narrow'], state['done']['coverage']), (None, True))
        self.assertFalse((self.out / 'narrow').exists())

    def test_what_stays_uncovered_is_open_and_is_acted_on_as_an_open_finding(self):
        reason = self.left_uncovered()
        # The repair kept the sentence, so nothing changed: no session reads changes, and no section is compared again.
        self.assertEqual(self.kinds(7), [*COMPARED, *COVERED, ('repair', 'narrow-coverage-tools')])
        left = [{'check': paper.COVERAGE, 'after_repairs': 1, 'problems': [{**REPORTED, 'open_because': paper.KEPT + reason}]}]
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('open_findings', left, []))
        self.assertEqual(self.part('tools'), TOOLS_SHARP)
        launched = len(self.calls())
        code, said = self.said(['--open-findings', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        for words in (f'{paper.COVERAGE}: 1 open after 1 repair.', '    1. the running text of the section "Preliminaries" [part tools]',
                      '       open because: ' + paper.KEPT + reason):
            self.assertIn(words, said)
        # Acting on it: the sentence is reworded and still says more than an element states, which the comparison
        # of the section that follows the repair reports. It is open with that, and is not repaired in the same pass.
        weaker = 'In particular $S_n \\ge n$ for every $n$.'
        still = {**UNCOVERED, 'quote': weaker, 'asserts': 'The sums are at least $n$.'}
        script = good()
        script['repair:narrow-coverage-tools'] = [{'output/tools.tex': TOOLS + '\n' + weaker + '\n',
                                                   'output/response.json': answered('The remark on sharpness is cut.')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], 'Read with the lemma before it.')], [(1, True, '')])}]
        script['cover:tools'] = [{}, {'output/coverage.json': json.dumps([still])}]
        self.assertEqual(self.run_paper(script, open_findings='all'), 2)
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-coverage-tools'), ('changes', None), *COMPARED, ('cover', 'tools'), *PLACED])
        repair = self.calls()[launched]
        self.assertEqual(read_json(self.folder(repair) / 'findings.json'), left[0]['problems'])
        self.assertIn('Where "open_because" appears, it explains why the finding remains open.', repair['prompt'])
        end = self.events('end')[-1]
        self.assertEqual(end['open'], [{'check': paper.COVERAGE, 'after_repairs': 2, 'problems': [
            {**REPORTED, 'quote': weaker, 'asserts': 'The sums are at least $n$.', 'open_because': paper.COVERED_AGAIN}]}])
        self.assertIn(weaker, self.part('tools'))

    def test_an_ambiguous_recheck_keeps_the_new_difference_without_guessing_a_reason(self):
        before = {**REPORTED, 'open_because': 'First reason.'}
        other = {**REPORTED, 'open_because': 'Second reason.'}
        fresh = {**REPORTED, 'difference': 'New comparison of this passage.'}
        for prior, new in (([before, other], [fresh]), ([before], [fresh, fresh])):
            with self.subTest(initial=len(prior), rechecked=len(new)), tempfile.TemporaryDirectory() as tmp:
                run = object.__new__(paper.Paper)
                run.out, run.plan = Path(tmp), PLAN
                run.narrow = {'step': 'done', 'findings': [], 'left': []}
                run.open = [{'check': paper.COVERAGE, 'after_repairs': 1, 'problems': prior}]
                with patch.object(run, 'save'):
                    run.narrow_end({'tools': new})
                self.assertEqual([row for _, _, _, row in run.listed()],
                                 [{**f, 'open_because': paper.COVERED_AGAIN} for f in new])

    def test_a_sentence_that_a_pass_did_not_choose_keeps_its_reason_when_its_section_is_compared_again(self):
        even = 'Moreover $S_n$ is even whenever $n$ is even.'
        second = {**UNCOVERED, 'entry': 3, 'quote': even, 'asserts': 'The sums of an even number of terms are even.',
                  'difference': 'No element speaks of parity.'}
        script = asserting()
        # The section ends with two sentences that no element covers, and the repair keeps both.
        script['write:tools'] = [{'output/tools.tex': TOOLS_SHARP + '\n' + even + '\n'}]
        script['cover:tools'] = [{'output/coverage.json': json.dumps([UNCOVERED, second])}]
        script['repair:narrow'] = [{'output/response.json': answers('kept', 'kept')}]
        self.assertEqual(self.run_paper(script), 2)
        launched = len(self.calls())
        # A pass over the first sentence alone cuts it. The section changed, so it is compared once more, and the
        # second sentence is reported again: it stays open with the reason of the repair that kept it.
        script = good()
        script['repair:narrow-coverage-tools'] = [{'output/tools.tex': TOOLS + '\n' + even + '\n',
                                                   'output/response.json': answered('The sentence is cut.')}]
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], 'Nothing after it rests on the sentence.')], [(1, True, '')])}]
        script['cover:tools'] = [{'output/coverage.json': json.dumps([{**second, 'entry': 2}])}]
        self.assertEqual(self.run_paper(script, open_findings='1'), 2)
        self.assertEqual(self.kinds(launched), [('repair', 'narrow-coverage-tools'), ('changes', None), *COMPARED, ('cover', 'tools'), *PLACED])
        self.assertEqual(self.events('end')[-1]['open'], [{'check': paper.COVERAGE, 'after_repairs': 2, 'problems': [
            {**REPORTED, 'quote': even, 'asserts': second['asserts'], 'difference': second['difference'],
             'open_because': paper.KEPT + 'kept 2'}]}])

    def test_what_a_repair_writes_during_the_closing_pass_is_compared_once_and_recorded(self):
        self.left_uncovered()
        launched = len(self.calls())
        # The session that takes the sentence out takes the citation of the plan with it. The repair that the
        # machine checks then ask for puts the citation back and writes a sentence of its own.
        added = 'Hence $S_n \\ge 0$ for every $n$.'
        still = {**UNCOVERED, 'quote': added, 'asserts': 'The sums are not negative.'}
        script = good()
        script['remove'] = [{'output/tools.tex': TOOLS.replace(' \\cite[Book II, Proposition 4]{euclid}', '')}]
        script['repair:machine'] = [{'output/tools.tex': TOOLS + '\n' + added + '\n'}]
        script['cover:tools'] = [{'output/coverage.json': json.dumps([still])}]
        self.assertEqual(self.close(script), 0)
        # The section that the repair changed is compared with the elements once, and no repair follows.
        self.assertEqual(self.kinds(launched), [('remove', None), ('repair', 'machine-tools'), *COMPARED, ('cover', 'tools'), *PLACED])
        self.assertEqual(self.part('tools'), TOOLS + '\n' + added + '\n')
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual(end['closed'], [{'kind': 'removed', **REPORTED},
                                         {'kind': 'uncovered', **REPORTED, 'quote': added,
                                          'asserts': 'The sums are not negative.'}])

    def test_a_closing_repair_is_due_for_coverage_before_the_group_event(self):
        self.left_uncovered()
        added = r'Hence $S_n \ge 0$ for every $n$.'
        script = good()
        script['remove'] = [{'output/tools.tex': TOOLS.replace(r' \cite[Book II, Proposition 4]{euclid}', '')}]
        script['repair:machine'] = [{'output/tools.tex': TOOLS + '\n' + added + '\n'}]
        script['cover:tools'] = [{'output/coverage.json': json.dumps([{**UNCOVERED, 'quote': added}])}]
        event = paper.Paper.event

        def interrupt(run, name, **fields):
            if name == 'repair' and fields['of'] == 'machine':
                raise KeyboardInterrupt
            event(run, name, **fields)

        with patch.object(paper.Paper, 'event', interrupt), self.assertRaises(KeyboardInterrupt):
            self.close(script)
        self.assertIn(added, self.part('tools'))
        launched = len(self.calls())
        self.assertEqual(self.run_paper(script, resume=True), 2)
        self.assertIn(('cover', 'tools'), self.kinds(launched))
        self.assertEqual([row['quote'] for row in self.events('end')[-1]['closed']
                          if row['kind'] == 'uncovered'], [added])

    def test_a_section_without_running_text_that_a_repair_changed_in_the_closing_pass_leaves_no_coverage_event(self):
        self.left_uncovered()
        launched, compared = len(self.calls()), self.events('coverage')
        # The session that takes the sentence out also drops the heading of the proof in the section `proof`, which
        # consists of that one proof. The repair that the machine checks then ask for puts the heading back.
        script = good()
        script['remove'] = [{'output/tools.tex': TOOLS,
                             'output/proof.tex': PROOF.replace('[Proof of Theorem~\\ref{thm:main}]', '')}]
        script['repair:machine'] = [{'output/proof.tex': PROOF}]
        self.assertEqual(self.close(script), 0)
        self.assertEqual((self.events('repair')[-1]['changed'], self.part('proof')), (['proof'], PROOF))
        # The section has no running text, so no session compares it, and the log receives no `coverage` event.
        self.assertEqual(self.kinds(launched), [('remove', None), ('repair', 'machine-proof'), *COMPARED, *PLACED])
        self.assertEqual(self.events('coverage'), compared)

    def test_what_one_repair_left_uncovered_is_taken_out_and_the_run_ends_without_a_person(self):
        self.left_uncovered()
        launched = len(self.calls())
        script = good()
        # The first session says the same in other words, which is no deletion. The second deletes.
        script['remove'] = [{'output/tools.tex': TOOLS_SHARP.replace('this bound is sharp', 'equality holds for some $n$')},
                            {'output/tools.tex': TOOLS}]
        self.assertEqual(self.close(script), 0)
        self.assertEqual(self.kinds(launched), [('remove', None), ('remove', None), *COMPARED, *PLACED])
        first, second = self.calls('remove')
        self.assertEqual(read_json(self.folder(first) / 'removals.json'), [
            {'number': 1, 'part': 'tools', **{key: REPORTED[key] for key in ('where', 'quote', 'asserts', 'nearest')}}])
        self.assertIn('This pass only deletes material.', first['prompt'])
        self.assertIn('is not shorter than it was', second['prompt'])
        self.assertEqual(self.part('tools'), TOOLS)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual(end['closed'], [{'kind': 'removed', **REPORTED}])
        self.assertEqual(read_json(self.out / 'state.json')['closed'], end['closed'])
        # Nothing compares the text after a deletion, and every statement keeps the verdict it had.
        self.assert_standard_comparisons()
        # Typesetting the manuscript later keeps what was closed: its `end` event and the state carry the same list.
        self.assertEqual(self.run_paper(good(), only=True), 0)
        self.assertEqual(self.events('end')[-1]['closed'], end['closed'])
        self.assertEqual(read_json(self.out / 'state.json')['closed'], end['closed'])
        # A run with nothing open has nothing to close.
        with self.assertRaisesRegex(paper.Stop, r'finished \(complete\) with no open findings\.'):
            self.close(good())

    def test_a_closing_pass_that_leaves_the_manuscript_failing_is_carried_on_after_a_typesetting(self):
        # The calls that the finalize pipeline makes here by itself (finalize.Run.paper_run).
        self.left_uncovered()
        left, launched = self.events('end')[-1]['open'], len(self.calls())
        # The session that takes the sentence out writes a macro that TeX does not know, and the repairs leave it.
        script = good()
        script['remove'] = [{'output/tools.tex': TOOLS + '\n\\undefinedmacro\n'}]
        script['repair:typeset'] = [{'output/tools.tex': TOOLS + f'\n\\undefinedmacro % attempt {n}\n'}
                                    for n in range(paper.REPAIR_ROUNDS)]
        self.assertEqual(self.close(script), 2)
        self.assertEqual(self.kinds(launched), [('remove', None)] + [('repair', 'typeset')] * paper.REPAIR_ROUNDS)
        # The finding stays open beside the typesetting, and the pass does not say that it closed it.
        end = self.events('end')[-1]
        self.assertEqual(([item['check'] for item in end['open']], 'closed' in end),
                         ([paper.COVERAGE, paper.TYPESETTING, paper.UNCOMPARED], False))
        self.assertFalse((self.out / 'paper.pdf').exists())
        self.assertTrue(paper.typeset_untried(read_json(self.out / 'log.json')))
        # Typesetting the manuscript again repairs it and leaves open what was open before the closing pass.
        launched = len(self.calls())
        script['repair:typeset'] = [{'output/tools.tex': TOOLS}]
        self.assertEqual(self.run_paper(script, only=True), 2)
        self.assertEqual(self.kinds(launched), [('repair', 'typeset'), *PLACED])
        after = self.events('end')[-1]['open']
        self.assertEqual(after[:-1], left)
        self.assertEqual(after[-1]['check'], paper.UNCOMPARED)
        # The next closing pass finds the sentence gone and launches no session to remove it. It compares the section
        # that the repairs of the LaTeX changed with the elements, and the run ends with nothing open.
        launched = len(self.calls())
        self.assertEqual(self.close(good()), 0)
        self.assertEqual(self.kinds(launched), [*COMPARED, ('cover', 'tools')])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['closed']), ('complete', [], [{'kind': 'removed', **REPORTED}]))
        self.assertTrue((self.out / 'paper.pdf').is_file())

    def differing(self):
        """A run that ends with the second lemma of the section `tools` differing from its element, after the one
        repair of the comparison kept it; the difference that was reported, and the text of the section."""
        difference = 'The manuscript has k^2 + 2k = (k + 1)^2.'
        off = TOOLS.replace('k^2 + (2k + 1)', 'k^2 + 2k')  # the section `tools` with a statement that differs
        differs = [dict(row) for row in SAME]
        differs[2].update(verdict='differs', difference=difference)
        script = good()
        script['write:tools'] = [{'output/tools.tex': off}]
        script['compare:tools'] = [{'output/comparison.json': json.dumps(differs[1:])}]
        script['repair:comparison'] = [{'output/response.json': answered('The statement is that of the record.', 'kept')}]
        self.taken_up('a statement that differs', lambda: self.assertEqual(self.run_paper(script), 2))
        return difference, off

    def test_a_statement_that_still_differs_after_its_repair_is_restated_and_compared_once(self):
        difference, off = self.differing()
        self.assertEqual([item['check'] for item in self.events('end')[-1]['open']], [paper.COMPARISON])
        launched = len(self.calls())
        script = good()
        # The first session leaves the statement as it was. The second restates it.
        script['restate'] = [{'output/tools.tex': off + '\n% a comment\n'}, {'output/tools.tex': TOOLS}]

        self.assertEqual(self.close(script), 0)
        self.assertEqual(self.kinds(launched), [('restate', None), ('restate', None), *COMPARED, *PLACED])
        first, second = self.calls('restate')
        self.assertIn('all numbered statements', first['prompt'])
        given = read_json(self.folder(first) / 'statements.json')
        self.assertEqual([(entry['label'], entry['difference']) for entry in given], [('lem:square', difference)])
        self.assertTrue({'records.md', 'elements.md', 'parts/tools.tex', 'paper-method.md'} <= set(first['given']))
        self.assertEqual((self.folder(first) / 'paper-method.md').read_text(encoding='utf-8'),
                         paper.method_sections('The reader', 'When one element can replace another',
                                               'Matching a numbered statement to its declaration',
                                               'Results from the literature',
                                               'Presenting the mathematics without the software',
                                               'Explaining the argument', 'Writing a section or abstract in LaTeX'))
        self.assertIn('is unchanged. Restate it to match its declaration.', second['prompt'])
        self.assertEqual(self.part('tools'), TOOLS)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual([(entry['kind'], entry['label'], entry['difference'], entry['verdict']) for entry in end['closed']],
                         [('restated', 'lem:square', difference, 'same')])
        self.assertIn('k^2 + 2k', end['closed'][0]['before'])
        self.assertIn('k^2 + (2k + 1)', end['closed'][0]['after'])

    def test_rechecking_a_definition_reports_a_new_difference_in_the_main_theorem(self):
        plan = copy.deepcopy(PLAN)
        plan['others'] = [item for item in plan['others'] if item['element'] != 'Small.oddSum']
        plan['statements'].insert(0, {'kind': 'definition', 'label': 'def:sum', 'element': 'Small.oddSum',
                                      'section': 'intro', 'reason': 'Used in every section.'})
        intro = (r"""\begin{definition}\label{def:sum}
For each natural number $n$, let $S_n$ be one plus the sum of the first $n$ positive odd numbers.
\end{definition}

""" + INTRO[INTRO.index(r'\begin{theorem}'):].replace('n^2', 'n^2+1'))
        definition = {'label': 'def:sum', 'verdict': 'differs', 'difference': 'The definition adds one.'}
        script = good()
        script['plan'] = [{'output/plan.json': json.dumps(plan), 'output/study.md': STUDY}]
        script['write:intro'] = [{'output/intro.tex': intro, 'output/abstract.tex': ABSTRACT}]
        script['compare:intro'] = [{'output/comparison.json': json.dumps([definition, SAME[0]])}]
        script['repair:comparison'] = [{'output/response.json': answered('The equation includes the offset.', 'kept')}]
        script['place'] = found_at(('oddSum_succ', 'thm:main'), ('expand', 'sec:tools'))
        self.assertEqual(self.run_paper(script), 2)

        # The closing editor must leave the unlisted theorem alone.
        script['restate'] = [{'output/intro.tex': intro.replace('one plus the sum', 'the sum')}]
        difference = 'With the new definition, the empty sum is zero but the formula gives one.'
        revised = [dict(definition, verdict='same', difference=''),
                   dict(SAME[0], verdict='differs', difference=difference)]
        script['compare:intro'] = [{'output/comparison.json': json.dumps(revised)}]
        self.assertEqual(self.close(script), 0)
        end = self.events('end')[-1]
        self.assertEqual(end['open'], [])
        self.assertEqual([(e['kind'], e['label']) for e in end['closed']],
                         [('restated', 'def:sum'), ('differs', 'thm:main')])
        self.assertEqual(end['closed'][1]['difference'], difference)
        self.assertEqual(read_json(self.out / 'state.json')['closed'], end['closed'])

    def test_a_restatement_changes_a_display_used_by_another_proof(self):
        script = good()
        display = r'\begin{equation}\label{eq:tools-gain}S_{n+1}-S_n=2n+1.\end{equation}'
        tools = TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', display)
        plan = {**PLAN, 'displays': [{'label': 'eq:tools-gain', 'section': 'tools', 'element': 'Small.oddSum_succ',
                                     'formula': 'S_{n+1}-S_n=2n+1', 'used_in': ['proof']}]}
        script['plan'] = [{'output/plan.json': json.dumps(plan), 'output/study.md': STUDY}]
        script['write:proof'] = [{'output/proof.tex': PROOF.replace(r'Lemma~\ref{lem:increasing}', r'\eqref{eq:tools-gain}')}]
        script['write:tools'] = [{'output/tools.tex': tools.replace('S_n <', r'S_n \le').replace('=2n+1', r'\ge 0')}]
        differs = {**SAME[1], 'verdict': 'differs', 'difference': 'The inequality must be strict.'}
        script['compare:tools'] = [{'output/comparison.json': json.dumps([differs, SAME[2]])}] * 2
        script['repair:comparison'] = [{'output/response.json': answered('I read the bound as weak.', 'kept')}]
        self.assertEqual(self.run_paper(script), 2)
        launched = len(self.calls())
        script['restate'] = [{'output/tools.tex': tools}]
        script['compare:tools'].append({'output/comparison.json': json.dumps(SAME[1:])})
        self.assertEqual(self.close(script), 0)
        self.assertEqual(self.kinds(launched), [('restate', None), *COMPARED, ('cover', 'tools'), *PLACED])
        entries = read_json(self.folder(self.calls('cover')[-1]) / 'text.json')
        self.assertIn(display, [entry['text'] for entry in entries])

    def test_a_restatement_whose_comparison_was_not_made_is_not_said_to_differ(self):
        self.differing()
        script = good()
        script['restate'] = [{'output/tools.tex': TOOLS}]
        # A safeguard stops the session that compares the restated statement, in each of its attempts. The sign of such
        # a stop is known for the Claude CLI, so the pass puts its sessions on a Claude model.
        script['compare:tools'] = [{'@stopped': ''}]
        write_json(self.scenario / 'script.json', script)
        with patch('command_sessions.worker_command', autospec=True, side_effect=self.command), \
                patch('builtins.print') as shown:
            code = paper.close_open(self.read_from, self.out, TEX, {'model': 'claude/opus', 'effort': 'high'}, parallel=1)
        self.assertEqual(code, 0)
        self.assertEqual([(entry['kind'], entry['label'], entry['verdict']) for entry in self.events('end')[-1]['closed']],
                         [('restated', 'lem:square', 'not compared')])
        # The command says that the statement was restated and that its comparison was not made. No comparison found
        # the restated statement to differ, and the command does not say that one did.
        printed = '\n'.join(' '.join(map(str, call.args)) for call in shown.call_args_list)
        self.assertIn('(\\label{lem:square}) with the element', printed)
        self.assertIn('- statements rewritten for another comparison: 1', printed)
        self.assertNotIn('statements still reported to differ from their elements', printed)

    def test_a_restatement_is_recorded_when_the_pass_is_stopped_before_its_comparison(self):
        difference, _ = self.differing()
        script = good()
        script['restate'] = [{'output/tools.tex': TOOLS}]
        script['compare:tools'] = [{}]  # the session that compares the restated statement leaves nothing
        with self.assertRaises(paper.Stop):
            self.close(script)
        # The statement stands restated in its part, and the state says so already, without a text after.
        self.assertEqual(self.part('tools'), TOOLS)
        self.assertEqual([(entry['kind'], entry['label'], entry['verdict'])
                          for entry in read_json(self.out / 'state.json')['closed']],
                         [('restated', 'lem:square', 'not compared')])
        # Resuming completes the final comparison and records both texts without restating the lemma again.
        again = good()
        self.assertEqual(self.run_paper(again, resume=True), 0)
        self.assertEqual(len(self.calls('restate')), 1)
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual([(entry['kind'], entry['label'], entry['difference'], entry['verdict']) for entry in end['closed']],
                         [('restated', 'lem:square', difference, 'same')])
        self.assertIn('k^2 + 2k', end['closed'][0]['before'])
        self.assertIn('k^2 + (2k + 1)', end['closed'][0]['after'])

    def test_a_restatement_that_was_recorded_and_never_reached_its_part_is_made_again(self):
        _, off = self.differing()
        script = good()
        script['restate'] = [{'output/tools.tex': TOOLS}]

        # The pass is stopped when it has recorded the restatement and before the part has received the new text.
        with patch.object(paper.Paper, 'keep', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.close(script)
        self.assertEqual(self.part('tools'), off)
        self.assertEqual([entry['verdict'] for entry in read_json(self.out / 'state.json')['closed']], ['not compared'])
        # The continued run ends with the statement as it was. The pass that follows restates it and records that once.
        self.assertEqual(self.run_paper(script, resume=True), 2)
        self.assertEqual(self.close(script), 0)
        self.assertEqual(len(self.calls('restate')), 2)
        self.assertEqual(self.part('tools'), TOOLS)
        self.assertEqual([(entry['kind'], entry['label'], entry['verdict']) for entry in self.events('end')[-1]['closed']],
                         [('restated', 'lem:square', 'same')])

    def test_a_run_stopped_in_the_repair_of_the_running_text_or_after_it_is_continued_there(self):
        script = asserting()
        script['changes'] = [{}]  # the session that reads the change leaves nothing
        with self.assertRaises(paper.Stop):
            self.run_paper(script)
        launched = len(self.calls())
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['narrow']['step'], [f['check'] for f in state['narrow']['findings']], 'coverage' in state['done'],
                          state['done']['resolve']), ('read', [paper.COVERAGE], False, True))
        # The continuation reads the change; the session that then compares the section again leaves nothing.
        again = asserting()
        again['cover:tools'] = [{}, {}, {}, {'output/coverage.json': '[]'}]
        with self.assertRaises(paper.Stop):
            self.run_paper(again, resume=True)
        self.assertEqual(self.kinds(launched), [('changes', None), ('cover', 'tools'), ('cover', 'tools')])
        launched = len(self.calls())
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['narrow']['step'], self.part('tools')), ('done', TOOLS))
        # A dry run of the continuation names the comparison of the section as the step at which the run stands.
        code, said = self.said(['--resume', '--dry-run', '--tex', *TEX])
        self.assertEqual(code, 0)
        self.assertIn('The run paused during a narrow repair of 1 finding, at the step "compare". Resuming '
                      'finishes the repair and continues with the remaining stages.', said)
        self.assertEqual(len(self.calls()), launched)
        # The repair and the reading of its change are not made again: the section is compared, and the run ends.
        self.assertEqual(self.run_paper(again, resume=True), 0)
        self.assertEqual(self.kinds(launched), [('cover', 'tools'), *PLACED, *COMPARED])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual(read_json(self.out / 'state.json')['narrow'], None)

    def test_a_derivation_that_a_proof_uses_is_moved_into_that_proof_as_it_is(self):
        # The section ends with a derivation that the proof of its second lemma uses.
        derived = 'Indeed $(k + 1)^2 = k^2 + 2k + 1$.'
        outside = {'entry': 2, 'quote': derived, 'asserts': 'The square of $k + 1$, expanded.', 'nearest': 'Small.sq_step',
                   'difference': 'No element states the expansion by itself.'}
        inside = TOOLS.replace('Expand the right-hand side.', 'Expand the right-hand side. ' + derived)
        moved = answered('Into the proof of the second lemma.', 'moved')
        script = good()
        script['write:tools'] = [{'output/tools.tex': TOOLS + '\n' + derived + '\n'}]
        script['cover:tools'] = [{'output/coverage.json': json.dumps([outside])}, {'output/coverage.json': '[]'}]
        # The first session says that it moved the passage, and reworded it on the way. The second moves it as it is.
        script['repair:narrow'] = [
            {'output/tools.tex': TOOLS.replace('Expand the right-hand side.', 'Expand: $(k + 1)^2 = k^2 + 2k + 1$.'),
             'output/response.json': moved},
            {'output/tools.tex': inside, 'output/response.json': moved}]
        # The place it left and the place it went to are one passage: no empty line stands between them.
        script['changes'] = [{'output/verdicts.json': verdicts([(True, [1], '')], [(1, True, '')])}]
        self.assertEqual(self.run_paper(script), 0)
        first, second = self.calls('repair')
        self.assertIn('If a derivation belongs in just one proof in this section, move it unchanged', first['prompt'])
        self.assertIn('"action": "revised", "moved" or "kept"', first['prompt'])
        self.assertIn('as "moved", but it does not appear unchanged inside a proof.', second['prompt'])
        self.assertEqual(self.part('tools'), inside)
        # From there the move is a change like every other: it is read, and the section is compared once more.
        self.assertEqual(self.events('repair')[-1]['response'],
                         [{'finding': 1, 'action': 'revised', 'moved': True, 'note': 'Into the proof of the second lemma.'}])
        self.assertEqual(self.kinds(7), [*COMPARED, *COVERED, ('repair', 'narrow-coverage-tools'),
                                         ('repair', 'narrow-coverage-tools'), ('changes', None), ('cover', 'tools'),
                                         ('place', None), *COMPARED])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        # A repair of findings of another kind has two answers.
        self.assertNotIn('"moved"', paper.RESPONSE)

    def test_a_move_is_refused_when_the_passage_still_stands_outside_or_behind_a_place_that_uses_it(self):
        run = paper.Paper.__new__(paper.Paper)
        run.plan = PLAN
        display = '\\begin{equation}\\label{eq:tools-gain}\nS_{n+1} = S_n + (2n + 1).\n\\end{equation}'
        finding = {'quote': display}
        # The formula went into the proof of the second lemma, and the proof of the first refers to it.
        behind = TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', 'This is \\eqref{eq:tools-gain}.') \
            .replace('Expand the right-hand side.', 'Expand the right-hand side.\n' + display)
        parts = {**PARTS, 'tools': behind}
        spans = paper.assemble(PLAN, parts)[1]
        faults = run.move_faults(finding, parts, spans)
        self.assertEqual(len(faults), 2)
        self.assertIn('the text still appears outside a proof or an outside reference still points to its '
                      'formula', faults[0])
        self.assertIn('The first reference to \\label{eq:tools-gain} now precedes the formula.', faults[1])
        # Inside the proof that uses it, and before that use, the move stands.
        within = TOOLS.replace('The sum $S_{n+1}$ exceeds $S_n$ by $2n + 1$.', display + '\nSo the sums increase by \\eqref{eq:tools-gain}.')
        parts = {**PARTS, 'tools': within}
        self.assertEqual(run.move_faults(finding, parts, paper.assemble(PLAN, parts)[1]), [])
        # A passage that is not in a proof at all was not moved into one.
        self.assertIn('does not appear unchanged inside a proof',
                      run.move_faults(finding, PARTS, paper.assemble(PLAN, PARTS)[1])[0])

    def test_moving_a_derivation_cannot_resolve_an_attribution_on_the_same_passage(self):
        run = paper.Paper.__new__(paper.Paper)
        run.plan = PLAN
        quote = r'By \cite[Book I]{euclid}, $(k + 1)^2 = k^2 + 2k + 1$.'
        parts = {**PARTS, 'tools': TOOLS.replace('Expand the right-hand side.', quote)}
        spans = paper.assemble(PLAN, parts)[1]
        derivation = {'quote': quote, 'nearest': 'Small.sq_step'}
        attribution = {'quote': quote, 'nearest': '', 'source': 'euclid'}
        self.assertEqual(run.move_faults(derivation, parts, spans), [])
        faults = run.move_faults(attribution, parts, spans)
        self.assertIn('concerns an attribution. Moving the passage cannot correct it.', ' '.join(faults))

    def test_the_abstract_is_held_to_the_main_result_as_a_numbered_statement_is(self):
        self.taken_up('complete', lambda: self.assertEqual(self.run_paper(good()), 0))
        intro, tools = self.calls('cover')
        self.assertIn('Check its account of the main result against `Small.root`.', intro['prompt'])
        self.assertIn('The abstract may state only part of the theorem in words. '
                      'Every case it claims must be covered by that element.', intro['prompt'])
        # The general exclusions precede the special rule for the abstract.
        general = ('distinguish mathematical claims that need support from explanations and textbook facts '
                   'that need none.')
        self.assertIn(general, tools['prompt'])
        self.assertIn(general, intro['prompt'])
        self.assertLess(intro['prompt'].index(general), intro['prompt'].index('The abstract is among the entries'))
        self.assertNotIn('The abstract is among the entries', tools['prompt'])
        # Without the words of the cited works, what the text says about the literature is not compared.
        self.assertIn('No source passages are supplied for this comparison. Do not judge attributions to the literature.', tools['prompt'])
        self.assertNotIn('attributions.json', tools['given'])
        # No repair changed a part, so nothing looked for the elements without a number, and the file says no more
        # of them than the plan does.
        self.assertEqual(self.calls('place'), [])
        correspondence = read_json(self.out / 'correspondence.json')
        self.assertEqual(correspondence['others'], PLAN['others'])
        self.assertEqual((correspondence['instances'], correspondence['not_done']), ([], []))


class PlacementTests(PaperCase):
    """Where the manuscript has the elements without a number, once a repair has changed a part."""

    def test_the_elements_without_a_number_are_looked_for_in_the_text_that_a_repair_left(self):
        note = 'The proof of the first lemma gives the difference and no longer the recursion.'
        found = [{'element': 'Small.oddSum', 'found': True, 'where': 'sec:intro', 'note': ''},
                 {'element': 'Small.oddSum_succ', 'found': False, 'where': 'sec:tools', 'note': note},
                 {'element': 'Small.expand', 'found': True, 'where': ' sec:tools ', 'note': ''}]
        script = asserting()  # a sentence of the section `tools` is cut by the repair of the running text
        # The first session answers for two of the three elements.
        script['place'] = [{'output/placement.json': json.dumps(found[:2])}, {'output/placement.json': json.dumps(found)}]
        self.assertEqual(self.run_paper(script), 0)
        self.assertEqual(self.kinds()[-5:], [('cover', 'tools'), ('place', None), ('place', None), *COMPARED])
        first, second = self.calls('place')
        self.assert_independent_retry(second, 'output/placement.json has one object for each entry of placed.json')
        self.assertNotIn('## Retrying this task', first['prompt'])
        # The session has the manuscript, the list, and the records of the elements.
        self.assertTrue({'paper.tex', 'placed.json', 'elements.md', 'elements/Small.oddSum_succ.md'} <= set(first['given']))
        before = next(call for call in self.calls('cover') if call['section'] == 'tools')
        self.assertIn(SHARP, (self.folder(before) / 'paper.tex').read_text(encoding='utf-8'))
        final = (self.out / 'paper.tex').read_text(encoding='utf-8')
        self.assertNotIn(SHARP, final)
        for call in (first, second):
            self.assertEqual((self.folder(call) / 'paper.tex').read_text(encoding='utf-8'), final)
        listed = read_json(self.folder(first) / 'placed.json')
        self.assertEqual([(entry['element'], entry['treatment'], entry['planned']) for entry in listed],
                         [('Small.oddSum', 'absorbed', ['sec:intro']),
                          ('Small.oddSum_succ', 'absorbed', ['thm:main', 'lem:increasing']),
                          ('Small.expand', 'cited', ['sec:tools'])])
        self.assertTrue(all(entry['statement'].strip() for entry in listed))
        # The definition has no statement in words, so it is given by its Lean text, which says what it defines.
        self.assertIn('oddSum n + (2 * n + 1)', listed[0]['statement'])
        # The correspondence file carries what was found beside what the plan did; an element that the paper does
        # not state has no place to look at.
        others = {item['element']: item for item in read_json(self.out / 'correspondence.json')['others']}
        self.assertEqual(others['Small.oddSum']['in_text'], {'found': True, 'where': 'sec:intro', 'note': ''})
        self.assertEqual(others['Small.oddSum_succ']['in_text'], {'found': False, 'where': '', 'note': note})
        self.assertEqual(others['Small.expand']['in_text'], {'found': True, 'where': 'sec:tools', 'note': ''})
        self.assertNotIn('in_text', others['Small.oddSum_mono_weak'])
        self.assertEqual({key: value for key, value in others['Small.expand'].items() if key != 'in_text'}, PLAN['others'][3])
        self.assertEqual(self.events('placement')[-1]['missing'], ['Small.oddSum_succ'])
        state = read_json(self.out / 'state.json')
        self.assertEqual((state['done']['placement'], state['placed']['found']['Small.oddSum_succ']['found']), (True, False))
        # Typesetting the manuscript later changes no part: nothing is looked for again, and the file keeps it.
        self.assertEqual(self.run_paper(good(), only=True), 0)
        self.assertEqual(len(self.calls('place')), 2)
        self.assertIn('in_text', read_json(self.out / 'correspondence.json')['others'][0])

    def test_the_check_is_made_again_after_a_pass_that_changed_a_part(self):
        self.left_uncovered()
        # The repair kept the sentence, so the parts are as their writers left them, and nothing was looked for.
        self.assertEqual(self.calls('place'), [])
        script = good()
        script['remove'] = [{'output/tools.tex': TOOLS}]
        self.assertEqual(self.close(script), 0)
        self.assertEqual(self.kinds()[-4:], [('remove', None), *COMPARED, ('place', None)])
        self.assert_placements_from_good()

    def test_a_closing_pass_stopped_in_the_check_makes_it_when_the_run_is_continued(self):
        self.left_uncovered()
        script = good()
        script['remove'] = [{'output/tools.tex': TOOLS}]
        script['place'] = [{}]  # the session that looks for the elements leaves nothing, in each of its attempts
        with self.assertRaises(paper.Stop):
            self.close(script)
        launched = len(self.calls())
        # The pass has taken the sentence out and recorded that in state.json, and the last end of the run still
        # lists the sentence as open: the manuscript is not typeset from that list before the pass is continued.
        with self.assertRaisesRegex(paper.Stop, r'A pass on open findings in .* was interrupted\. Use --resume to '
                                                r'finish that pass before running --typeset-only\.'):
            self.run_paper(good(), only=True)
        # The pass took the sentence out and left nothing open, so the continued run ends with exit code 0 and no
        # closing pass follows it. It makes the check itself, for the text as the pass left it.
        self.assertEqual(self.run_paper(good(), resume=True), 0)
        self.assertEqual(self.kinds(launched), PLACED)
        self.assert_placements_from_good()


class SafeguardTests(PaperCase):
    """Sessions that a safeguard of the AI system stops before they have finished."""

    STOPPED = [{'@stopped': ''}]
    # The sign of such a stop is known for the Claude CLI, so these runs put every session on a Claude model.
    CLAUDE = {'model': 'claude/opus', 'effort': 'high'}

    def test_the_sign_is_the_result_of_the_turn_with_the_stop_reason_refusal_in_the_claude_cli(self):
        folder = self.root / 'session'
        folder.mkdir()
        stream = folder / 'cli.stdout.jsonl'
        self.assertFalse(command_sessions.stopped_by_safeguard(folder, 'claude'))  # a session that left no stream
        refused = [{'type': 'system', 'subtype': 'init'},
                   {'type': 'result', 'subtype': 'success', 'is_error': True, 'stop_reason': 'refusal', 'result': 'API Error'}]
        stream.write_text('\n'.join(map(json.dumps, refused)) + '\nnot json\n', encoding='utf-8')
        self.assertTrue(command_sessions.stopped_by_safeguard(folder, 'claude'))
        self.assertFalse(command_sessions.stopped_by_safeguard(folder, 'codex'))
        # A turn that ended well and speaks of a refusal is none, and neither is another error.
        for other in ({'type': 'result', 'is_error': False, 'stop_reason': 'end_turn', 'result': 'The stop reason "refusal".'},
                      {'type': 'result', 'is_error': True, 'stop_reason': 'max_tokens'},
                      {'type': 'assistant', 'is_error': True, 'stop_reason': 'refusal'}):
            stream.write_text(json.dumps(other) + '\n', encoding='utf-8')
            self.assertFalse(command_sessions.stopped_by_safeguard(folder, 'claude'), other)
        # Neither is a session whose call went on after such a result: a command it had left in the background
        # ended, the CLI started it again, and the model answered it. A stop after that answer is one again.
        answer = {'type': 'assistant', 'message': {'model': 'claude-model', 'role': 'assistant', 'content': []}}
        stream.write_text('\n'.join(map(json.dumps, refused + [answer])) + '\n', encoding='utf-8')
        self.assertFalse(command_sessions.stopped_by_safeguard(folder, 'claude'))
        stream.write_text('\n'.join(map(json.dumps, refused + [answer] + refused)) + '\n', encoding='utf-8')
        self.assertTrue(command_sessions.stopped_by_safeguard(folder, 'claude'))

    def test_a_stopped_session_is_started_again_with_the_same_prompt_and_no_word_of_the_stop(self):
        script = good()
        script['write:tools'] = self.STOPPED + good()['write:tools']
        script['read'] = self.STOPPED + good()['read']
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 0)
        for stopped, again in ([call for call in self.calls('write') if call['section'] == 'tools'], self.calls('read')):
            self.assertEqual((stopped['prompt'], stopped['given']), (again['prompt'], again['given']))
            self.assertNotIn('## Retrying this task', again['prompt'])
        self.assertEqual([(event['kind'], event['section']) for event in self.events('safeguard')],
                         [('write', 'tools'), ('read', None)])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], 'not_done' in end), ('complete', [], False))
        self.assertFalse((self.out / 'not-done.json').exists())
        self.assertEqual(self.part('tools'), TOOLS)

    def test_a_check_that_is_stopped_every_time_is_recorded_as_not_done_and_the_run_goes_on(self):
        script = good()
        script['compare:tools'] = self.STOPPED
        script['cover:intro'] = self.STOPPED
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 0)
        # The comparison of the section was tried in its stage and once more before the running text was compared,
        # each time within its two attempts and each time with the same prompt.
        compared = [call for call in self.calls('compare') if call['section'] == 'tools']
        self.assertEqual(len(compared), 4)
        self.assertEqual(len(self.calls('cover')), 3)
        introduction = [call for call in self.calls('cover') if call['section'] == 'intro']
        for first, retry in (compared[:2], compared[2:], introduction):
            self.assertEqual((retry['prompt'], retry['given']), (first['prompt'], first['given']))
        made = [(event['kind'], event['section']) for event in self.events('not done')]
        self.assertEqual(made, [('compare', 'tools'), ('compare', 'tools'), ('cover', 'intro')])
        # The statements stay without a verdict, with the reason, and are not open; the file lists what was not made.
        correspondence = read_json(self.out / 'correspondence.json')
        rows = {row['label']: row['comparison'] for row in correspondence['statements']}
        self.assertEqual(rows['thm:main']['verdict'], 'same')
        said = ('Check skipped after 2 attempts: the comparison of Lemma 2.1 (\\label{lem:increasing}) with the '
                'element `Small.oddSum_mono` that it states. A model safeguard stopped every attempt.')
        self.assertEqual(rows['lem:increasing'], {'verdict': 'not compared', 'not_done': said})
        self.assertEqual(rows['lem:square']['verdict'], 'not compared')
        self.assertEqual(len(correspondence['not_done']), 3)
        self.assertIn(said, correspondence['not_done'])
        self.assertIn('Check skipped after 2 attempts: the comparison of the running text of the section '
                      '"Introduction" with the elements. A model safeguard stopped every attempt.',
                      correspondence['not_done'])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('complete', []))
        self.assertEqual([(entry['kind'], entry['section'], entry['about'], entry['attempts']) for entry in end['not_done']],
                         [('compare', 'tools', 'lem:increasing', 2), ('compare', 'tools', 'lem:square', 2),
                          ('cover', 'intro', None, 2)])
        self.assertEqual(read_json(self.out / 'not-done.json'), end['not_done'])
        # A command that takes the folder up later reads that file. Typesetting the manuscript again leaves the two
        # statements without a verdict and not open, and the correspondence file and the `end` event name the same checks.
        self.assertEqual(self.run_paper(good(), only=True), 0)
        self.assertEqual(read_json(self.out / 'correspondence.json')['not_done'], correspondence['not_done'])
        self.assertEqual(self.events('end')[-1]['not_done'], end['not_done'])

    def test_a_skipped_comparison_covers_only_the_statement_as_it_was_then(self):
        script = good()
        broken = TOOLS.replace('For every natural number $k$', r'For every natural number $\undefinedmacro k$')
        self.assertNotEqual(broken, TOOLS)
        script['write:tools'] = [{'output/tools.tex': broken}]
        script['compare:tools'] = self.STOPPED
        with patch('paper.shutil.which', return_value=None):
            self.assertEqual(self.run_paper(script, tex=None, choice=self.CLAUDE), 3)
        script['repair:typeset'] = [{'output/tools.tex': TOOLS}]
        self.assertEqual(self.run_paper(script, only=True), 2)
        rows = read_json(self.out / 'correspondence.json')['statements']
        self.assertEqual([row['comparison'] for row in rows], [{'verdict': 'not compared'}] * 3)
        end = self.events('end')[-1]
        self.assertNotIn('not_done', end)
        self.assertEqual([e['check'] for e in end['open']], [paper.UNCOMPARED])
        self.assertEqual([p['label'] for p in end['open'][0]['problems']], list(LABELS))

    def test_a_check_that_is_made_later_takes_the_record_away(self):
        script = good()
        # The comparison of the section is stopped twice in its stage, and made before the running text is compared.
        script['compare:tools'] = self.STOPPED * 2 + good()['compare:tools']
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 0)
        self.assertEqual(len(self.events('not done')), 1)
        correspondence = self.assert_standard_comparisons()
        self.assertFalse(any('not_done' in row['comparison'] for row in correspondence['statements']))
        self.assertEqual((correspondence['not_done'], read_json(self.out / 'not-done.json')), ([], []))
        self.assertNotIn('not_done', self.events('end')[-1])

    def test_a_difference_is_not_lost_when_the_next_comparison_of_its_section_is_not_made(self):
        found = {'label': 'lem:increasing', 'verdict': 'differs', 'difference': 'The paper has a strict inequality.'}
        script = good()
        # The first comparison of the section finds a difference, the repair keeps the statement, and the second
        # comparison of the section is stopped in each of its attempts.
        script['compare:tools'] = [{'output/comparison.json': json.dumps([found, SAME[2]])}] + self.STOPPED
        script['repair:comparison'] = [{'output/response.json': answered('The statement is the one of the element.', 'kept')}]
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 2)
        self.assertEqual(len([call for call in self.calls('compare') if call['section'] == 'tools']), 3)
        self.assertEqual(len(self.events('not done')), 1)
        # The text that was found to differ still stands, so its verdict stands and the difference is open at the
        # end. The other statement of the section keeps its verdict as well, and nothing is listed as not made.
        rows = {row['label']: row['comparison'] for row in read_json(self.out / 'correspondence.json')['statements']}
        self.assertEqual([rows[label]['verdict'] for label in LABELS], ['same', 'differs', 'same'])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], [(item['check'], item['problems']) for item in end['open']], 'not_done' in end),
                         ('open_findings', [(paper.COMPARISON, [{'label': found['label'], 'difference': found['difference']}])],
                          False))

    def test_a_sentence_that_the_repair_kept_stays_open_when_the_next_comparison_of_its_section_is_not_made(self):
        even = 'Moreover $S_n$ is even whenever $n$ is even.'
        second = {**UNCOVERED, 'entry': 3, 'quote': even, 'asserts': 'The sums of an even number of terms are even.',
                  'difference': 'No element speaks of parity.'}
        script = asserting()
        # The section ends with two sentences that no element covers. The repair cuts the first and keeps the second,
        # and the comparison of the section that follows the repair is stopped in each of its attempts.
        script['write:tools'] = [{'output/tools.tex': TOOLS_SHARP + '\n' + even + '\n'}]
        script['cover:tools'] = [{'output/coverage.json': json.dumps([UNCOVERED, second])}] + self.STOPPED
        script['repair:narrow'] = [{'output/tools.tex': TOOLS + '\n' + even + '\n',
                                    'output/response.json': answers('revised', 'kept')}]
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 2)
        self.assertEqual(len([call for call in self.calls('cover') if call['section'] == 'tools']), 3)
        self.assertEqual(self.part('tools'), TOOLS + '\n' + even + '\n')
        # No comparison spoke for the section as it now stands, so the sentence that the repair kept is open with
        # the reason of the repair, and the comparison is listed as not made.
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open']), ('open_findings', [{'check': paper.COVERAGE, 'after_repairs': 1, 'problems': [
            {**REPORTED, 'quote': even, 'asserts': second['asserts'], 'difference': second['difference'],
             'open_because': paper.KEPT + 'kept 2'}]}]))
        self.assertEqual([(entry['kind'], entry['section']) for entry in end['not_done']], [('cover', 'tools')])

    def test_a_reading_that_is_not_made_ends_the_readings_and_unread_changes_stay(self):
        script = asserting()  # the repair of the running text cuts a sentence, and a session reads the change
        script['read'] = self.STOPPED
        script['changes'] = self.STOPPED
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 0)
        # Neither reading was made, so the log has no reading and no verdict on a change.
        self.assertEqual((len(self.calls('read')), len(self.calls('changes')), self.events('reading'), self.events('changes')),
                         (2, 2, [], []))
        # The change of the repair stays, and the record says that nobody read it.
        self.assertEqual(self.part('tools'), TOOLS)
        whats = [entry['what'] for entry in self.events('end')[-1]['not_done']]
        self.assertEqual(whats, [
            'the independent reading of the manuscript with its bibliography and intended readership',
            'review of 1 passage changed for findings of the comparison of the running text with the elements. '
            'The edits remain in the paper without a verdict'])
        self.assertEqual(self.events('end')[-1]['status'], 'complete')

    def test_a_skipped_follow_up_reading_leaves_the_previous_finding_for_resolution(self):
        script = good()
        script['read'] = [{'output/reading.json': json.dumps(FOUND)}] + self.STOPPED
        note = 'The expansion is immediate by multiplication.'
        script['repair:reading'] = [{'output/response.json': answered(note, 'kept')}]
        script['resolve'] = keeps(1)
        self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 0)
        self.assertEqual(len(self.calls('resolve')), 1)
        end = self.events('end')[-1]
        self.assertEqual([item['kind'] for item in end['not_done']], ['read'])
        self.assertEqual(len(end['kept']), 1)
        kept = end['kept'][0]
        self.assertEqual(kept['finding']['problem'], FOUND['findings'][0]['problem'])
        self.assertIn(note, kept['finding']['open_because'])
        self.assertEqual(kept['reason'], 'kept 1')

    def test_a_reading_beside_real_papers_and_a_check_of_the_places_that_are_not_made_are_recorded_and_the_run_goes_on(self):
        script = good()
        # The first reading beside real papers finds a departure, and its repair rewrites the introduction. The one
        # reading that the bound then still allows is stopped in each of its attempts, and so is the session that
        # looks for the elements without a number in the text that the repair left.
        script['likeness'] = [{'output/likeness.json': json.dumps(departed('The abstract says more than theirs.'))},
                              *self.STOPPED]
        script['repair:likeness'] = [{'output/intro.tex': INTRO + 'Version 0 of the introduction.\n',
                                      'output/response.json': answered('The opening is rewritten.')}]
        script['resolve'] = keeps(1)
        script['place'] = self.STOPPED
        with patch('paper.LIKENESS_ROUNDS', 2):
            self.assertEqual(self.run_paper(script, choice=self.CLAUDE), 0)
        self.assertEqual(self.kinds(4), [('read', None), ('likeness', None), ('repair', 'likeness'), ('likeness', None),
                                         ('likeness', None), ('read', None), *COMPARED, ('resolve', None), *COVERED,
                                         ('place', None), ('place', None)])
        # The reading that was not made confirmed nothing. The departure went on to the resolving session as one
        # whose repair no reading confirmed, and it is listed with the reason of that session.
        self.assertEqual([event['round'] for event in self.events('likeness')], [1])
        end = self.events('end')[-1]
        self.assertEqual((end['status'], end['open'], end['kept']), ('complete', [], kept_by_resolve(paper.LIKENESS, {
            **departure('The abstract says more than theirs.'), 'open_because': paper.NOT_CONFIRMED})))
        # Both checks are recorded as not made, and the correspondence file says of no element where the text has it.
        self.assertEqual([(entry['kind'], entry['section']) for entry in end['not_done']],
                         [('likeness', None), ('place', None)])
        self.assertEqual(self.events('placement'), [])
        self.assertFalse(any('in_text' in item for item in read_json(self.out / 'correspondence.json')['others']))

    def test_a_session_that_makes_what_the_run_needs_and_is_stopped_every_time_stops_the_run(self):
        script = good()
        script['write:tools'] = self.STOPPED
        with self.assertRaises(paper.Stop) as stopped:
            self.run_paper(script, choice=self.CLAUDE)
        self.assertIn('A model safeguard stopped both attempts at write (tools). The CLI reported a refusal. '
                      'The run needs this result to continue. See sessions/', str(stopped.exception))
        self.assertEqual(stopped.exception.todo, command_sessions.STOPPED)
        self.assertEqual(self.events('end')[-1]['status'], 'failed')
        # Run as the operator runs it, the command says after the reason what the person does next.
        code, said = self.said(['--resume', '--parallel', '1', '--model', 'claude/opus', '--effort', 'high', '--tex', *TEX])
        self.assertEqual(code, 1)
        self.assertTrue(said.startswith('paper.py: A model safeguard stopped both attempts at write (tools)'), said)
        self.assertIn(command_sessions.STOPPED, said)
        restart = said.partition(command_sessions.STOPPED)[2]
        self.assertIn('--resume', restart)
        self.assertIn('--out', restart)
        # Continued, the run starts the same session again, and comes to its end.
        launched = len(self.calls())
        self.assertEqual(self.run_paper(good(), resume=True, choice=self.CLAUDE), 0)
        self.assertEqual(self.kinds(launched)[:2], [('write', 'tools'), ('write', 'proof')])

    def test_a_comparison_of_a_sketch_that_is_not_made_leaves_the_section_as_it_was_sketched(self):
        script = drafting()
        script['compare:tools'] = self.STOPPED
        self.assertEqual(self.run_paper(script, draft=True, choice=self.CLAUDE), 0)
        self.assertEqual(self.kinds(1), [('sketch', 'intro'), ('sketch', 'tools'), ('sketch', 'proof'), ('compare', 'intro'),
                                         ('compare', 'tools'), ('compare', 'tools')])
        # No verdict was given for the section. Its first lemma, which the sketch states weaker than its element
        # without declaring a gap, stands as it was sketched, and the gap that the sketch declared stays.
        draft = read_json(self.out / 'draft.json')
        self.assertEqual([(entry['label'], entry['text'], entry['gap']) for entry in draft['statements']],
                         [('thm:main', MAIN_TEXT, None), ('lem:increasing', WEAK, None), ('lem:square', REAL, 'g1')])
        self.assertEqual(self.events('draft')[0]['slips'], [])
        # The comparison is recorded as not made, and no list of verdicts is kept for the section.
        end = self.events('end')[-1]
        self.assertEqual((end['status'], [(entry['kind'], entry['section']) for entry in end['not_done']]),
                         ('draft', [('compare', 'tools')]))
        self.assertFalse((self.out / 'sketch' / 'tools.compared.json').exists())

    def test_a_session_of_another_provider_that_leaves_nothing_is_retried_as_unusable(self):
        self.assertEqual(provider_for_model(read_json(self.read_from / 'settings.json')['models'][0]['model']), 'codex')
        script = good()
        script['cover:intro'] = self.STOPPED
        with self.assertRaisesRegex(paper.Stop, r'No usable output for cover \(intro\) after 2 attempts'):
            self.run_paper(script)
        self.assertIn('## Retrying this task', self.calls('cover')[1]['prompt'])
        self.assertEqual(self.events('safeguard'), [])


if __name__ == '__main__':
    unittest.main()
