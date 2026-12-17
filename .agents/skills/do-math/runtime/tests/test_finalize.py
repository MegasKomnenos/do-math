"""The finalize pipeline and its scripts, with stand-in sessions, the stand-in compiler and a stand-in Lake.

No AI session, no Lean and no Lake is run. The launch of a session is patched as tests/test_paper.py
patches it: the command the program starts is tests/finalize_cli.py, which then plays the session. The
same file is Lake and Lean's version command, and its description says what `script.json` and
`lake.json` of a scenario make the stand-ins do.

The paper command is not run: `finalize.produce` is replaced by a function that writes the files the
pipeline reads of a run of that command and records what it was called with. Its own tests are test_paper.py.
"""
import functools
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import tomllib
import unittest
from unittest.mock import patch

import yaml

THIS = Path(__file__).resolve()
CLI = THIS.with_name('finalize_cli.py')  # the stand-in for the CLI of a session, for Lake and for Lean's version command

sys.path[:0] = [str(THIS.parents[1]), str(THIS.parent)]
import canon
import finalize
import lean_broker
import package
import paper
from cli_adapter import Command, provider_for_model
from knowledge import replay
from runtime_support import first_commit, git, read_json, remove_tree, write_json
from support import (CHALLENGE, DEFS, ROOT, InstanceCase, fixture_settings, kept_copy, module_text, record_text, stop_broker,
                     template, theorem)

INSTALLED = THIS.parents[2]
MATCH_HASH_WORDS = ('For `match_hash`, Lean numbers universe parameters in declaration order and pairs their count '
                    'with the statement’s 32-bit term hash. The hash ignores binder names and whether arguments are implicit.')
ROOT_STATEMENT = '(n : Nat) : oddSum n = n * n'
# The statement has a binder without a name, which Lean names after the module that holds the statement.
STEP = module_text(theorem('sq_step', '(n : Nat) [Inhabited Nat] : oddSum (n + 1) = oddSum n + (2 * n + 1)', proof='rfl'))
UNUSED = theorem('unused_two', ': oddSum 2 = 4', proof='rfl')
HELPER_PARTS = [
    'def twice (n : Nat) : Nat := oddSum n + oddSum n',
    theorem('twice_zero', ': twice 0 = 0', proof='rfl'),
    theorem('helper_zero', ': oddSum 0 = 0', proof='rfl'),
    '/-- A rewriting rule. -/\n@[simp]\ntheorem simp_one : oddSum 1 = 1 := by\n  rfl',
    UNUSED,
    theorem('named_four', ': oddSum 4 = 16', proof='rfl'),
    '/-- A helper that is no element. -/\nprivate theorem hidden_three : oddSum 3 = 9 := by\n  have h1 := named_four\n  rfl']
HELPER = module_text('\n\n'.join(HELPER_PARTS))
# The module as a simplifying session returns it: the taken module, which is without `unused_two`, with one lemma added.
HELPER_SIMPLIFIED = module_text('\n\n'.join([part for part in HELPER_PARTS if part != UNUSED]
                                             + [theorem('added_six', ': oddSum 6 = 36', proof='rfl')]))
EXTRA = module_text(theorem('stray', ': oddSum 5 = 25', proof='rfl'))
ROOT_PROOF = theorem('root', ROOT_STATEMENT, uses=['sq_step', 'helper_zero', 'twice_zero'], proof='rfl',
                     doc='The sum of the first `n` odd numbers is the square of `n`.')
BIBLIOGRAPHY = '@book{gauss1801,\n  author = {Gauss, Carl Friedrich},\n  title = {Disquisitiones {A}rithmeticae},\n  year = {1801}\n}\n'
RECORDS = {
    'Small/sq_step.md': record_text('Passing from n to n + 1 adds the odd number 2n + 1.', weight='unit', source='gauss1801',
                                    statement='For every $n$, $s(n+1) = s(n) + 2n + 1$.'),
    'Small/twice.md': record_text('Twice the sum of the first n odd numbers.', weight='unit'),
    'Small/twice_zero.md': record_text('Twice the empty sum is zero.', weight='unit'),
    'Small/helper_zero.md': record_text('The empty sum is zero.'),
    'Small/simp_one.md': record_text('The first odd number is one.'),
    'Small/unused_two.md': record_text('The first two odd numbers sum to four.'),
    'Small/named_four.md': record_text('The first four odd numbers sum to sixteen, as `Small.unused_two` suggests.'),
    'Small/stray.md': record_text('The first five odd numbers sum to twenty-five.'),
    'Small/root.md': record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                                 proof='By induction, from `Small.sq_step`.',
                                 statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.',
                                 short='odd numbers sum to a square'),
}
ACCOUNT = 'The stand-in account of the chosen proof: induction on n through the step.'
# What the session that checks the sources keeps of the one work the records cite: the sentence of the record whose
# header names the work, the place in the work, and the words of the work there.
QUOTED = {'declaration': 'Small.sq_step', 'sentence': 'Passing from n to n + 1 adds the odd number 2n + 1.',
          'place': 'Section 1', 'quote': 'The stand-in words of the work at that place.'}
# The instruction files of the skill, by the names under which the command asks for them (finalize.Run.prompt): every
# file of the installed `finalize` folder except common.md, the text that each of their prompts begins with. They are
# read from the folder, so that the tests which go through all of them go through a file that is added there.
INSTRUCTIONS = tuple(sorted(path.stem for path in (INSTALLED / 'finalize').glob('*.md') if path.stem != 'common'))
_SETTLED = None
_RECORDED = None  # the repository and the scenario of a run that stopped before the draft (FinalizeCase.from_the_records)
# What the paper command closed without a person, as the `end` event of its log carries it.
CLOSED = [{'kind': 'removed', 'where': 'the abstract', 'section': 'abstract',
           'quote': 'equivalently, the block sums to a difference of squares',
           'asserts': 'The block sum is a difference of squares.', 'nearest': 'Small.sq_step',
           'difference': 'It states the sum additively.'},
          {'kind': 'removed', 'where': 'the proof of Lemma 1.1', 'section': 'sec:step',
           'quote': 'as Gauss shows for every block', 'asserts': '', 'nearest': '',
           'difference': 'The words kept of the work speak of the single step.', 'source': 'gauss1801'},
          {'kind': 'restated', 'label': 'lem:step', 'number': 'Lemma 1.1', 'element': 'Small.sq_step',
           'before': 'For $n \\ge 1$ the step holds.', 'difference': 'The element has every n.',
           'after': 'For every $n$ the step holds.', 'verdict': 'differs', 'difference_after': 'The range of n.'},
          {'kind': 'uncovered', 'where': 'the running text of the section "The step"', 'section': 'sec:step',
           'quote': 'Hence every block sum is positive.', 'asserts': 'The block sums are positive.',
           'nearest': 'Small.sq_step', 'difference': 'No declaration bounds a block sum.'},
          {'kind': 'differs', 'label': 'thm:main', 'number': 'Theorem 1.2', 'element': 'Small.root',
           'difference': 'The sum starts at 1.'},
          {'kind': 'wide', 'problem': 'paper.tex, line 40: TeX set a line 12pt wider than the text block'}]


# A finding of a reading that the paper command answered with a reason and kept, in the form in which the `end` event
# of its log carries one. The passage and the problem are long: the decisions have each whole, and a cut would show.
KEPT = {'where': 'the introduction', 'quote': 'We prove that the odd numbers sum to squares. ' * 8,
        'problem': 'The introduction names no earlier work. ' + 'A reader looks there for the place of the result. ' * 16}


def decision(main='Small.sq_step', options=None, choice='a', runner_up=None, **more):
    options = options or [{'id': 'a', 'main': main, 'route': 'present', 'proves': 'The root.', 'rests_on': 'The step.',
                           'size': 'Small.', 'for': 'It shows why.', 'against': 'Nothing.'}]
    return json.dumps({'options': options, 'choice': choice, 'runner_up': runner_up, 'reasons': 'It is the only route.',
                       'sentence': 'The first n odd numbers sum to n squared.', 'account': ACCOUNT,
                       'registry': {'arxiv': ['math.CO'], 'msc2020': ['05A15'], 'origin': 'original',
                                    'sources': [{'key': 'gauss1801', 'relationship': 'background',
                                                 'note': 'It has the step in its first section.'}],
                                    'related_formalizations': [],
                                    'divergences': 'The Lean sum starts at index 0; the empty sum is 0.',
                                    'settles': 'The identity is classical; the records name nobody who posed it.',
                                    'novelty': 'The records name no proof of it and report no search for one.',
                                    'stated_in': 'root.md; the record of Small.sq_step.'}, **more})


def script(**changes):
    """What the stand-in sessions write in a run that comes to its end; `changes` replace entries by key."""
    plain = {
        'selection': [{'output/decision.json': decision()}],
        'selection-read': [{'output/reading.json': json.dumps({'claims': [{'option': 'a', 'claim': 'It rests on the step.',
                                                                           'holds': True}]})}],
        'review': [{'output/review.json': json.dumps({
            'parts': [{'id': 'core', 'title': 'The core', 'modules': ['Small.Root', 'Small.Helper'], 'inside': 'One lemma.'},
                      {'id': 'aux', 'title': 'The step', 'modules': ['Small.Step'], 'inside': 'Nothing.'}],
            'cross': [{'id': 'x1', 'owner': 'core', 'what': 'Add the sum of six terms.', 'touches': ['aux']}]})}],
        'simplify:core': [{'output/lean/Small/Helper.lean': HELPER_SIMPLIFIED,
                           'output/report.json': json.dumps({'deleted': [], 'cross': [{'id': 'x1', 'done': True, 'note': ''}],
                                                             'notes': ''})}],
        # The first session of this part leaves a report that does not parse, the second a module that does not compile.
        'simplify:aux': [{'output/report.json': '{"deleted": [], '},
                         {'output/lean/Small/Step.lean': STEP + '-- fail: this simplification does not compile\n',
                          'output/report.json': json.dumps({'deleted': [], 'cross': [], 'notes': ''})}],
        'arrange': [{'@copy': [['lean', 'output/lean']], 'output/renames.json': '{}', 'output/removed.json': '[]'}],
        'records-write:5-01': [{'output/records/Small/added_six.md': record_text('The first six odd numbers sum to thirty-six.'),
                                'output/records/Small/named_four.md': record_text('The first four odd numbers sum to sixteen.'),
                                'output/findings.json': json.dumps([{'declaration': 'Small.added_six', 'kind': 'conclusion',
                                                                     'detail': 'Nothing uses it.'}])}],
        'records-compare:5-01': [{'output/verdicts.json': json.dumps([
            {'declaration': name, 'verdict': 'agrees', 'difference': ''} for name in ('Small.added_six', 'Small.named_four')])}],
        'sources': [{'@copy': [['bibliography.bib', 'output/bibliography.bib']], 'output/requests.json': '[]',
                     'output/sources.json': json.dumps([{'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1',
                                                         'opened': 'parts', 'note': '', 'attributions': [QUOTED]}])}],
        'foldback': [{'output/lean/Small/Step.lean': STEP.replace('\n\nend Small', '\n\n' + theorem(
            'sq_step_strict', '(n : Nat) : oddSum n < oddSum (n + 1)', uses=['sq_step'], proof='rfl') + '\n\nend Small'),
            # Where the session has nothing to say it writes null: no note for the item it closed, no declaration for the other.
            'output/report.json': json.dumps({'deleted': [], 'items': [
                {'id': 'g1', 'closed': True, 'declarations': ['Small.sq_step_strict'], 'note': None},
                {'id': 'r1', 'closed': False, 'declarations': None, 'note': 'The lemma is wanted by the cross-part item.'}]})}],
        'records-write:6-01': [{'output/records/Small/sq_step_strict.md': record_text('The sums increase strictly.'),
                                'output/findings.json': json.dumps([{'declaration': 'Small.sq_step_strict', 'kind': 'other',
                                                                     'detail': 'Its doc comment says less than it states.'}])}],
        'records-compare:6-01': [{'output/verdicts.json': json.dumps([{'declaration': 'Small.sq_step_strict',
                                                                       'verdict': 'corrected', 'difference': 'A word.'}]),
                                  'output/records/Small/sq_step_strict.md': record_text('The sums increase strictly with n.')}],
        'draft-compare': [{'output/verdicts.json': json.dumps([{'id': 'g1', 'verdict': 'rewritten',
                                                                'text': 'For every $n$, $s(n) < s(n+1)$.'}])}],
        'history-write': [{'output/entries.json': json.dumps([
            {'event': 1, 'date': '', 'text': 'A change gave the root its proof.'},
            {'event': 2, 'date': '', 'text': 'An organizer studied that change.'},
            {'event': 3, 'date': '', 'text': 'The root question was understood.'}])}],
        'history-read': [{'output/verdicts.json': json.dumps([{'event': 1, 'verdict': 'stands', 'text': ''},
                                                              {'event': 2, 'verdict': 'stands', 'text': ''},
                                                              {'event': 3, 'verdict': 'corrected',
                                                               'text': 'The account of the root question was written.'}])}],
        'readme-write': [{'output/outline.md': 'The proof is by induction, in {{facts.modules}} modules.\n',
                          'output/obtained.md': 'The research made {{facts.publications}} publications.\n'}],
        'package-read': [{'output/findings.json': '[]'}],
    }
    plain.update({key.replace('_', '-'): value for key, value in changes.items()})
    return plain


DRAFT = {'statements': [{'label': 'thm:main', 'section': 'intro', 'element': 'Small.root', 'text': 'The sum is a square.',
                         'gap': None},
                        {'label': 'lem:step', 'section': 'intro', 'element': 'Small.sq_step', 'text': 'The sums increase.',
                         'gap': 'g1'}],
         'formulas': [],
         'gaps': [{'id': 'g1', 'kind': 'statement', 'section': 'intro', 'label': 'lem:step', 'host': None,
                   'element': 'Small.sq_step', 'wanted': 'The sums increase strictly.', 'has': 'The step as an equation.',
                   'reason': 'A paper states the inequality.', 'closed_by': None}],
         'citations': []}
PLAN = {'title': 'Odd numbers sum to squares', 'sections': [{'id': 'intro', 'title': 'Introduction'}],
        'statements': [{'label': 'thm:main', 'element': 'Small.root'},
                       {'label': 'lem:step', 'element': 'Small.sq_step', 'proof': 'cited'}]}


class FinalizeCase(InstanceCase):
    """An instance whose root is proved in Lean through a step, made once through the real publication path."""

    root_variant = 'challenge'
    changes_guides = True  # `skill` below writes the stand-in instruction files into the copy
    reads_the_instance = False  # set by a class whose tests read the published instance and write nothing into it

    def starting_instance(self):
        """The published instance once the first test has made it; before that, the one `init` created."""
        return _SETTLED or super().starting_instance()

    @functools.cached_property
    def skill(self):
        """The copy of the guides that InstanceCase makes, with what the command reads from the `finalize` folder.

        Every instruction file is one line of text with the names the program fills, and the licence texts are
        the installed ones. The folder is made when it is first asked for: by the runner that publishes the
        instance once per test process, by the command, or by a test that changes an instruction file. A test
        of a script alone reads nothing of the skill, so nothing is copied or written for it."""
        folder = super().skill
        for name in INSTRUCTIONS:
            path = folder / 'finalize' / (name + '.md')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'Instruction {name} for {{{{root}}}}, main {{{{main}}}}.\n', encoding='utf-8')
        (folder / 'finalize' / 'simplify.md').write_text('Simplify the part {{part}}.\n', encoding='utf-8')
        (folder / 'finalize' / 'common.md').write_text(
            'Common: work {{work}}, skill {{skill}}, python {{python}}, library {{library}}, source {{imported_source}}, '
            'memory {{expect_mb}}.\n', encoding='utf-8')
        shutil.copytree(INSTALLED / 'finalize' / 'licences', folder / 'finalize' / 'licences')
        return folder

    def prove_root(self, helper=HELPER, records=RECORDS):
        """Publish into the instance, through the real path, a change that proves the root, with `helper` as the module
        of its lemmas and with these records, and after it an organizer's account of q0."""
        folder = self.candidate(
            modules={'Small/Step.lean': STEP, 'Small/Helper.lean': helper, 'Small/Extra.lean': EXTRA},
            replace={'Small.root': ROOT_PROOF}, imports={'Small.root': ['Small.Step', 'Small.Helper']},
            records=records, prepare=False)
        (folder / 'bibliography.bib').write_text(BIBLIOGRAPHY, encoding='utf-8')
        self.prepare(folder)
        self.publish(folder)
        self.organize(account='The step from n to n + 1 is the whole proof.\n')
        self.configure(lean={'version_command': [sys.executable, '-B', str(CLI), 'version']})

    def setUp(self):
        global _SETTLED
        super().setUp()
        if _SETTLED is None:
            self.prove_root()
            _SETTLED = kept_copy(self.instance, 'do-math-finalize-')
        if self.reads_the_instance:
            # The kept instance itself and no copy of it: the tests of such a class write nothing into it.
            self.instance = _SETTLED
        self.repository = self.root / 'repository'
        self.repository.mkdir()
        (self.repository / 'README.md').write_text('# The repository\n\n## Solved problems\n\n- An earlier one.\n\n## Other\n',
                                                   encoding='utf-8')
        self.work = self.repository / '.skill-workspace' / 'finalize-odd'
        self.solved = self.repository / 'solved' / 'odd'
        self.scenario = self.root / 'scenario'
        self.scenario.mkdir()
        self.produced, self.paper_code, self.draft = [], 0, DRAFT
        self.closed = []  # what the stand-in for the paper command says it closed without a person
        # Whether the stand-in leaves a manuscript that fails its typesetting: True when the run that writes it does,
        # 'closing' when that run finishes the manuscript and the pass that closes what it left open does.
        self.failing = False
        self.disagreements = []  # what the stand-in's comparison of the draft reports of the records
        self.addCleanup(stop_broker, self.work)

    def command(self, cli, model, effort, cwd, servers=None, **options):
        return Command(provider_for_model(model), [sys.executable, '-B', str(CLI), 'session', str(self.scenario)], Path(cwd))

    def produce(self, instance, out, tex=None, choice=None, parallel=4, resume=False, dry=False, draft=False,
                from_draft=None, title_page=None, gate=None, main=None, keep_title=False):
        """Stands in for paper.produce: writes the files that the pipeline reads of a run of the paper command.

        It is put in that function's place with the function's own signature (run_command), so a call that
        paper.produce would refuse, as one with an argument it does not have, fails here as well."""
        out = Path(out)
        self.produced.append({'instance': Path(instance).name, 'out': out.name, 'resume': resume, 'draft': draft,
                              'gate': gate, 'parallel': parallel, 'main': main, 'keep_title': keep_title,
                              'title_page': read_json(title_page) if title_page else None,
                              'root_state': replay(instance)['root_state'],
                              'drafted': read_json(Path(from_draft) / 'draft.json') if from_draft else None})
        out.mkdir(parents=True, exist_ok=True)
        write_json(out / 'materials.json', {})
        write_json(out / 'plan.json', PLAN)
        session = {'event': 'session', 'kind': 'write', 'model': 'codex/paper-model'}
        if draft:
            (out / 'study.md').write_text('How the chosen papers are written.\n', encoding='utf-8')
            write_json(out / 'draft.json', self.draft)
            write_json(out / 'log.json', [session] + ([{'event': 'draft', 'record_disagreements': self.disagreements}]
                                                      if self.disagreements else []))
            return self.paper_code
        failed = {'event': 'end', 'status': 'open_findings', 'kept': [], 'open': [
            {'check': paper.TYPESETTING, 'after_repairs': 3,
             'problems': ['TeX stopped at line 12.', 'The log ends: ' + 'Overfull hbox. ' * 60]}]}
        if self.failing is True:
            write_json(out / 'log.json', [session, failed])
            return 2
        (out / 'parts').mkdir(exist_ok=True)
        (out / 'parts' / 'intro.tex').write_text('We prove that the odd numbers sum to squares.\n', encoding='utf-8')
        # As the paper command writes them: with LF line endings on every platform.
        (out / 'paper.tex').write_text('\\documentclass{amsart}\n', encoding='utf-8', newline='\n')
        (out / 'references.bib').write_text(BIBLIOGRAPHY, encoding='utf-8', newline='\n')
        instances = (read_json(Path(from_draft) / 'draft.json').get('instances') or []) if from_draft else []
        # Each numbered statement carries the verdict of its comparison, as the paper command writes it.
        same = {'verdict': 'same', 'difference': '', 'record_disagreement': ''}
        write_json(out / 'correspondence.json', {'root': 'Small.root', 'statements': [
            {'label': 'thm:main', 'element': 'Small.root', 'cited': None, 'comparison': same},
            {'label': 'lem:step', 'element': 'Small.sq_step', 'cited': 'gauss1801', 'comparison': same}],
            'instances': [{key: entry[key] for key in ('element', 'key', 'where')} for entry in instances]})
        if self.failing == 'closing':
            # The log of a folder in which the run came to its end with a finding left open and the closing pass
            # (paper.close_open) then left the typesetting failing. The manuscript is there, and no PDF of it.
            write_json(out / 'log.json', [session, {'event': 'end', 'status': 'open_findings', 'kept': [], 'open': [
                {'check': paper.COVERAGE, 'after_repairs': 1, 'problems': [{'quote': 'This bound is sharp.'}]}]},
                {'event': 'closing'}, failed])
            return 2
        (out / 'paper.pdf').write_bytes(b'%PDF-1.4 stand-in\n')
        write_json(out / 'log.json', [session, {'event': 'end', 'status': 'complete', 'open': [],
                                                # The first finding ends without a full stop, as a session can leave it.
                                                'kept': [{'check': 'reading', 'finding': 'The title is long',
                                                          'reason': 'It names the result.'},
                                                         {'check': 'reading', 'finding': KEPT,
                                                          'reason': 'The paper is short.'}],
                                                **({'closed': self.closed} if self.closed else {})}])
        return self.paper_code

    def run_command(self, plan=None, config=None, name='odd', lake=None):
        """One start of the command with the stand-ins in place; returns its exit code.

        The run reduces the Lean settings of the instance to what names the Lean environment, so its broker
        would run the stand-in compiler with the defaults of a real one: at low priority, and reserving
        2 GiB for each compile. The reduced settings are therefore given the values the other tests of the
        runtime give the stand-in compiler, so that no test waits on the machine's load. `self.kept` holds
        the keys that the program itself kept of the Lean settings, before those values were added."""
        real = package.reduced_settings

        def reduced(settings):
            value = real(settings)
            self.kept = set(value['lean'])
            given = fixture_settings()['lean']
            value['lean'].update({key: given[key] for key in ('priority', 'min_free_memory_mb', 'memory_budget_mb',
                                                              'calibration_expect_mb')})
            return value

        if plan is not None:
            write_json(self.scenario / 'script.json', plan)
        if lake is not None:
            write_json(self.scenario / 'lake.json', lake)
        arguments = [str(self.instance), '--name', name]
        if config is not None:
            write_json(self.root / 'config.json', config)
            arguments += ['--config', str(self.root / 'config.json')]
        with patch('finalize.REPOSITORY', self.repository), patch('finalize.SKILL', self.skill), \
                patch('command_sessions.worker_command', side_effect=self.command), \
                patch('finalize.produce', autospec=True, side_effect=self.produce), \
                patch('paper.load_collection', return_value=([], {}, None)), \
                patch('package.reduced_settings', side_effect=reduced), \
                patch('package.lake_command', return_value=[sys.executable, '-B', str(CLI), 'lake', str(self.scenario)]), \
                patch('builtins.print') as shown:
            code = finalize.main(arguments)
        self.said = shown.call_args.args[0] if shown.call_args else ''
        return code

    def config(self, **more):
        return {'tex': [sys.executable], 'parallel': 2, **more}

    def calls(self, kind=None):
        calls = read_json(self.scenario / 'calls.json') if (self.scenario / 'calls.json').exists() else []
        return [call for call in calls if kind in (None, call['kind'])]

    def assert_independent_retry(self, call, problem, *, first=None, log=None):
        self.assertIn('Make your own assessment', call['prompt'])
        self.assertFalse(any(name.startswith('previous-output/') for name in call['given']))
        if log is None:
            log = read_json(self.work / 'log.json')
        errors = [reason for event in log
                  if event.get('check') == 'output of the ' + call['kind'] + ' session'
                  and (first is None or event.get('folder') == 'sessions/' + first['folder'])
                  for reason in event['problems']]
        self.assertIn(problem, '\n'.join(errors))

    def steps(self):
        return [event['step'] for event in read_json(self.work / 'log.json') if event['event'] == 'step']

    def decisions(self):
        return (self.work / 'decisions.md').read_text(encoding='utf-8')

    def noted(self, text):
        """Add a text to what the research understood of its root question and commit it; returns the commit."""
        note = self.instance / 'canon' / 'questions' / 'q0.md'
        note.write_text(note.read_text(encoding='utf-8') + text, encoding='utf-8', newline='\n')
        git(self.instance, 'commit', '-m', 'a note', '--', 'canon/questions/q0.md')
        return package.head_commit(self.instance)

    def lake_project(self, release, lakefile=''):
        """A Lake project as the Lean environment of a research that imports a library; returns it and its one package.

        The project requires `mathlib` at `release`, and `lakefile` is what its lakefile holds after that. The
        package stands in the packages folder as a Git repository at the revision that the manifest names."""
        project = self.root / 'project'
        mathlib = project / '.lake' / 'packages' / 'mathlib'
        mathlib.mkdir(parents=True)
        (project / 'lean-toolchain').write_text(f'leanprover/lean4:{release}\n', encoding='utf-8')
        (project / 'lakefile.toml').write_text(
            f'name = "env"\n\n[[require]]\nname = "mathlib"\nrev = "{release}"\n' + lakefile, encoding='utf-8')
        git(mathlib, 'init')
        (mathlib / 'file').write_text('x', encoding='utf-8')
        git(mathlib, 'add', 'file')
        git(mathlib, 'commit', '-m', 'one')
        entry = {'name': 'mathlib', 'type': 'git', 'rev': git(mathlib, 'rev-parse', 'HEAD'), 'inputRev': release,
                 'inherited': False}
        write_json(project / 'lake-manifest.json', {'version': '1.3.0', 'packagesDir': '.lake/packages', 'packages': [entry]})
        return project, entry

    def lake_with_helper(self, release, source):
        project, entry = self.lake_project(release, '\n[[require]]\nname = "helper"\npath = "../helper"\n')
        helper = {'type': 'path', 'name': 'helper', 'dir': '../helper', 'inherited': False}
        write_json(project / 'lake-manifest.json', {'version': '1.3.0', 'packages': [entry, helper]})
        package.write_text(self.root / 'helper/lakefile.toml', 'name = "helper"\n[[lean_lib]]\nname = "Helper"\n')
        package.write_text(self.root / 'helper/Helper.lean', source)
        return project, entry, helper

    def from_the_records(self):
        """Begin this test at a run that has passed every step before the draft, with the plain script.

        The first test that asks makes that run with the command itself, stopped at the draft, and a copy
        of its repository and of its scenario is kept for the test process. Every test that asks then
        has that run in its own folders, and its next start of the command continues at the draft, as
        the command continues any run that stopped. A run names its instance by the path, so these
        tests give the command the kept instance itself; the command reads an instance and writes
        nothing into it. This is for a test whose subject lies after the records: its script entries for
        the earlier steps, its configuration and its instance are the plain ones."""
        global _RECORDED
        self.instance = _SETTLED
        if _RECORDED is None:
            with patch('finalize.Run.draft', side_effect=paper.Stop('halted for the test')):
                self.assertEqual(self.run_command(script(), config=self.config()), 2, self.said)
            self.assertIn('The run stopped at the step `2.6-draft`', (self.work / 'report.md').read_text(encoding='utf-8'))
            # The run has ended its broker, so nothing writes into the folders while they are copied.
            _RECORDED = (kept_copy(self.repository, 'do-math-finalize-run-'), kept_copy(self.scenario, 'do-math-finalize-run-'))
        else:
            for kept, folder in zip(_RECORDED, (self.repository, self.scenario)):
                shutil.copytree(kept, folder, dirs_exist_ok=True)


# ----------------------------------------------------------------------------- the scripts, each alone

class TakeTests(FinalizeCase):
    reads_the_instance = True

    def setUp(self):
        super().setUp()
        self.index = canon.read_index(self.instance / 'canon' / 'index.json')
        self.lean = self.instance / 'canon' / 'lean'
        self.allowed = ['propext', 'Classical.choice', 'Quot.sound']  # the axioms the instance allows, as the command gives them
        self.plan = package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs'], self.allowed)

    def test_what_the_root_rests_on_is_kept_with_attributes_definitions_and_what_a_private_declaration_names(self):
        kept, removed = set(self.plan['kept']), set(self.plan['removed'])
        self.assertLessEqual({'Small.root', 'Small.sq_step', 'Small.helper_zero', 'Small.twice_zero', 'Small.twice'}, kept)
        self.assertIn('Small.oddSum', kept)       # an element of a definition module
        self.assertIn('Small.simp_one', kept)     # carries an attribute, and no proof names it
        self.assertIn('Small.named_four', kept)   # named by a private declaration, which is no element and stays
        self.assertEqual(removed, {'Small.unused_two', 'Small.stray'})
        self.assertEqual(self.plan['deleted'], ['Small.Extra'])
        self.assertNotIn('Small/Extra.lean', self.plan['files'])
        # An element of a definition module is kept though nothing reaches it. `oddSum` above is named by the
        # statement of the root, so the module of `stray` is given as a definition module here.
        posed = package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs', 'Small.Extra'], self.allowed)
        self.assertIn('Small.stray', posed['kept'])
        self.assertEqual((posed['removed'], posed['deleted']), (['Small.unused_two'], []))

    def test_a_kept_file_is_the_source_less_whole_removed_elements(self):
        before = (self.lean / 'Small' / 'Helper.lean').read_text(encoding='utf-8')
        after = self.plan['files']['Small/Helper.lean']
        gone = canon.declaration_text(before, self.index['entries']['Small.unused_two']['span'])
        self.assertIn('theorem unused_two', gone)
        self.assertTrue(gone.startswith('/--'))  # the doc comment goes with its declaration
        self.assertNotIn('unused_two', after)
        self.assertEqual(before.count(gone + '\n\n'), 1)
        self.assertEqual(after, before.replace(gone + '\n\n', ''))  # the declaration and the blank line that set it off
        self.assertIn('private theorem hidden_three', after)  # what is no element is never removed
        self.assertEqual(self.plan['files']['Small/Defs.lean'], DEFS)
        self.assertEqual(self.plan['files']['Small/Step.lean'], STEP)

    def test_an_index_that_is_not_of_these_sources_is_refused(self):
        self.index['entries']['Small.unused_two']['span'][0] += 1
        with self.assertRaisesRegex(canon.CanonError, 'the source of Small.unused_two is not the text the index was extracted'):
            package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs'], self.allowed)

    def test_an_attribute_given_by_a_separate_command_keeps_the_element(self):
        target = self.root / 'lean'
        shutil.copytree(self.lean, target)
        path = target / 'Small' / 'Helper.lean'
        path.write_text(path.read_text(encoding='utf-8').replace('\nend Small', '\nattribute [simp] unused_two\n\nend Small'),
                        encoding='utf-8', newline='\n')
        self.assertIn('Small.unused_two',
                      package.take(self.index, target, 'Small', 'Small.root', ['Small.Defs'], self.allowed)['kept'])

    def test_an_instance_is_kept_though_no_proof_names_it(self):
        # Lean finds an instance by its type, so no proof names it. Here the declaration that the root does not rest
        # on is an instance behind a modifier, and the index has the hash of that source, as an extraction gives it.
        # Lean passes over the white space between the modifier and the keyword, however much of it there is, so
        # the keyword counts wherever it stands in the source.
        target = self.root / 'lean'
        shutil.copytree(self.lean, target)
        path = target / 'Small' / 'Helper.lean'
        text = path.read_text(encoding='utf-8').replace('theorem unused_two',
                                                        'noncomputable' + ' ' * 500 + 'instance unused_two')
        path.write_text(text, encoding='utf-8', newline='\n')
        entry = self.index['entries']['Small.unused_two']
        entry['source_sha'] = canon.sha256_text(canon.declaration_text(text, entry['span']))
        self.assertIn('Small.unused_two',
                      package.take(self.index, target, 'Small', 'Small.root', ['Small.Defs'], self.allowed)['kept'])

    def test_a_command_that_ends_with_in_is_removed_with_the_element_it_stands_above(self):
        # `open Classical in` applies to the one declaration that follows it, and Lean gives that declaration a
        # span that begins below the line. Left behind, the line would apply to whatever follows the removed element.
        target = self.root / 'lean'
        shutil.copytree(self.lean, target)
        path = target / 'Small' / 'Helper.lean'
        before = path.read_text(encoding='utf-8')
        entries = self.index['entries']
        gone = canon.declaration_text(before, entries['Small.unused_two']['span'])
        path.write_text(before.replace(gone, 'set_option maxHeartbeats 400000 in\nopen Classical in\n' + gone),
                        encoding='utf-8', newline='\n')
        # The spans as Lean gives them for that file: from the two lines on, every declaration stands two lines lower.
        first = entries['Small.unused_two']['span'][0]
        for entry in entries.values():
            if entry['file'] == 'Small/Helper.lean' and entry['span'][0] >= first:
                entry['span'][0] += 2
                entry['span'][2] += 2
        plan = package.take(self.index, target, 'Small', 'Small.root', ['Small.Defs'], self.allowed)
        self.assertEqual(plan['removed'], self.plan['removed'])
        self.assertEqual(plan['files']['Small/Helper.lean'], self.plan['files']['Small/Helper.lean'])

    def test_a_module_that_a_staying_module_imports_stays_though_none_of_its_elements_is_kept(self):
        # A module can import another and use nothing of it. The take then keeps no element of the imported module,
        # and the module stays all the same, less its elements: the module that imports it does not compile without it.
        target = self.root / 'lean'
        shutil.copytree(self.lean, target)
        path = target / 'Small' / 'Step.lean'
        path.write_text(path.read_text(encoding='utf-8').replace(
            'public import Small.Defs\n', 'public import Small.Defs\npublic import Small.Extra\n'),
            encoding='utf-8', newline='\n')
        # The span as Lean gives it for that file: its one declaration stands one line lower.
        span = self.index['entries']['Small.sq_step']['span']
        span[0] += 1
        span[2] += 1
        plan = package.take(self.index, target, 'Small', 'Small.root', ['Small.Defs'], self.allowed)
        self.assertEqual((plan['deleted'], plan['removed']), ([], self.plan['removed']))
        self.assertNotIn('stray', plan['files']['Small/Extra.lean'])

    def test_a_theorem_that_is_not_proved_is_not_kept_for_its_attribute(self):
        self.assertIn('Small.simp_one', self.plan['kept'])
        self.index['entries']['Small.simp_one']['axioms'] = ['sorryAx']
        plan = package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs'], self.allowed)
        self.assertIn('Small.simp_one', plan['removed'])
        self.assertIn('Small.root', plan['kept'])

    def test_a_definition_that_uses_a_theorem_without_a_proof_is_not_kept_for_its_attribute(self):
        # A definition can name a theorem that the research left without a proof: its own text is complete, and Lean
        # reports `sorryAx` for it through that theorem. Kept for its attribute, it would keep the theorem in the
        # library, and no check of the library passes a theorem without a proof. The index is made to say of
        # `simp_one`, which carries an attribute, what it says of such a definition.
        entries = self.index['entries']
        entries['Small.unused_two']['axioms'] = ['sorryAx']
        entries['Small.simp_one'].update(kind='def', uses=['Small.unused_two'], axioms=['sorryAx'])
        plan = package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs'], self.allowed)
        self.assertLessEqual({'Small.simp_one', 'Small.unused_two'}, set(plan['removed']))
        self.assertEqual([item['declaration'] for item in plan['spans'] if not item['proved']],
                         ['Small.simp_one', 'Small.unused_two'])

    def test_an_element_with_an_axiom_beyond_the_allowed_is_not_kept_though_the_index_lists_it_under_the_root(self):
        # The index counts the use of a declaration that is no element and is declared under an element's name as a
        # use of that element (canon.update_index). A root that is proved can use such a declaration under the name
        # of a theorem that is not proved, and the index then lists that theorem under the root, whose own term does
        # not use it. The index is made to say of `twice_zero`, which it lists under the root, what it says of such
        # a theorem. The theorem goes, and so does the definition that the take reached through it alone.
        self.assertLessEqual({'Small.twice_zero', 'Small.twice'}, set(self.plan['kept']))
        self.index['entries']['Small.twice_zero'].update(lean_proof='sorry', axioms=['sorryAx'])
        plan = package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs'], self.allowed)
        self.assertLessEqual({'Small.root', 'Small.helper_zero', 'Small.sq_step'}, set(plan['kept']))
        self.assertEqual([(item['declaration'], item['proved']) for item in plan['spans']],
                         [('Small.twice', True), ('Small.twice_zero', False), ('Small.unused_two', True)])
        # What the review session reads of the kept elements names no element that the library no longer has.
        self.assertNotIn('Small.twice_zero', package.rests_on_text(self.index, set(plan['kept'])))

    def test_a_restore_puts_removed_elements_back_and_deletes_lines_and_does_nothing_else(self):
        before = {relative: (self.lean / relative).read_text(encoding='utf-8') for relative in self.plan['files']}
        whole = before['Small/Helper.lean']

        def restored(plan, text, relative='Small/Helper.lean'):
            return package.restored_files(plan['spans'], plan['held'], before, {relative: text})

        back, files, deleted, problems = restored(self.plan, whole)
        self.assertEqual((back, deleted, problems), (['Small.unused_two'], {}, []))
        self.assertEqual(files['Small/Helper.lean'], whole)
        for changed, word in ((whole.replace('oddSum 4 = 16', 'oddSum 4 = 17'),
                               'contains edits beyond the permitted restorations and deletions'),
                              (whole + '\ntheorem new_one : oddSum 0 = 0 := by\n  rfl\n',
                               'contains edits beyond the permitted restorations and deletions')):
            back, files, deleted, problems = restored(self.plan, changed)
            self.assertEqual((back, files, deleted), ([], {}, {}))
            self.assertIn(word, problems[0])
        self.assertIn('is missing from the reduced library', restored(self.plan, EXTRA, 'Small/Extra.lean')[3][0])
        # A theorem that the research left without a proof is removed although a private declaration names it, and it
        # may not come back. The session deletes the private declaration, and no line of an element that stays.
        self.index['entries']['Small.named_four']['axioms'] = ['sorryAx']
        plan = package.take(self.index, self.lean, 'Small', 'Small.root', ['Small.Defs'], self.allowed)
        self.assertEqual([item['declaration'] for item in plan['spans'] if not item['proved']], ['Small.named_four'])
        hidden = HELPER_PARTS[-1]
        without = plan['files']['Small/Helper.lean'].replace('\n\n' + hidden, '')
        back, files, deleted, problems = restored(plan, without)
        self.assertEqual((back, files, problems), ([], {'Small/Helper.lean': without}, []))
        self.assertEqual(deleted, {'Small/Helper.lean': hidden.split('\n')})
        for changed, word in ((whole.replace(UNUSED + '\n\n', ''), 'puts back Small.named_four'),
                              (without.replace('@[simp]\n', ''), 'Small.simp_one')):
            back, files, deleted, problems = restored(plan, changed)
            self.assertEqual((back, files, deleted), ([], {}, {}))
            self.assertIn(word, problems[0])

    def test_the_texts_by_which_sessions_read_the_library_say_what_the_index_and_the_records_hold(self):
        # The digest of the selection: the declaration whose proof settles the root, the units under it with the
        # descriptions of their records, and the settled units that proof does not rest on, of which this research
        # has none. An element of weight step that the proof rests on is not listed.
        digest = package.selection_digest(replay(self.instance), self.index)
        # The counts are of the declaration with what it rests on: the root and the five elements below it, which
        # stand in four modules.
        self.assertIn('## Declarations whose proof formally settles the root\n\n### `Small.root`\n\n'
                      'This proof and its dependencies span 6 elements in 4 modules, ', digest)
        self.assertIn('\n- `Small.sq_step`: Passing from n to n + 1 adds the odd number 2n + 1.\n', digest)
        self.assertNotIn('Small.helper_zero', digest)
        self.assertTrue(digest.endswith('## Other eligible theorems marked `unit`\n\nNone.\n'), digest)
        # A settled formal theorem of weight unit that the proof of the root does not rest on is listed there, with
        # its statement and the description of its record: the selection may choose a theorem from which the root
        # is still to be derived. The model is made to say of `stray` what it says of such a theorem.
        model = replay(self.instance)
        model['elements']['Small.stray'].update(weight='unit', settled=True, formal=True)
        listed = package.selection_digest(model, self.index)
        self.assertTrue(listed.endswith(
            '## Other eligible theorems marked `unit`\n\n### `Small.stray`\n\n```lean\n'
            + self.index['entries']['Small.stray']['statement']
            + '\n```\n\nThe first five odd numbers sum to twenty-five.\n'), listed)
        # What rests on what, for the elements the take keeps: the line of the root names what its proof names.
        rests = package.rests_on_text(self.index, set(self.plan['kept']))
        self.assertIn(' · proof or definition: `Small.helper_zero`, `Small.sq_step`, `Small.twice_zero`\n', rests)
        self.assertNotIn('Small.stray', rests)
        # The declarations by module, each with its statement; the module of the step is the last by name.
        self.assertTrue(package.declarations_text(self.index).endswith(
            '\n## `Small.Step`\n\n- theorem `Small.sq_step (n : Nat) [Inhabited Nat] : oddSum (n + 1) = oddSum n + '
            '(2 * n + 1)`\n'))


class LibraryCheckTests(FinalizeCase):
    reads_the_instance = True

    def test_each_fault_of_a_lean_file_and_of_a_definition_module_is_found(self):
        lean = self.root / 'lean'
        shutil.copytree(self.instance / 'canon' / 'lean', lean)
        first = self.instance / 'canon' / 'lean'
        self.assertEqual(package.lean_form_problems(lean) + package.definition_problems(lean, first, ['Small.Defs']), [])
        (lean / 'Small' / 'Plain.lean').write_text('-- a comment\nimport Small.Defs\n', encoding='utf-8')
        (lean / 'Small' / 'Long.lean').write_text('module\n' + '-- line\n' * 10_000, encoding='utf-8')
        (lean / 'Small' / 'Fits.lean').write_text('/- a comment -/\nmodule\n' + '-- line\n' * 9_998, encoding='utf-8')
        (lean / 'Small' / 'notes.txt').write_text('What a session left beside its modules.\n', encoding='utf-8')
        problems = package.lean_form_problems(lean)
        self.assertEqual(len(problems), 3, problems)
        self.assertIn('Small/Plain.lean does not begin with `module`', problems)
        self.assertTrue(any('Small/Long.lean has 10001 lines' in problem for problem in problems))
        self.assertTrue(any('Small/notes.txt is not a Lean file' in problem for problem in problems))
        (lean / 'Small' / 'Defs.lean').write_text(DEFS + '\n-- a comment\n', encoding='utf-8')
        self.assertIn('Small.Defs is not the file it was when the root was posed',
                      package.definition_problems(lean, first, ['Small.Defs'])[0])
        (lean / 'Small' / 'Defs.lean').unlink()
        self.assertIn('is missing', package.definition_problems(lean, first, ['Small.Defs'])[0])

    def test_a_lean_file_outside_the_library_is_a_fault_found_before_the_build(self):
        # A run builds the modules of the library alone, so a trial file that a session left beside them would reach the
        # package without a compile.
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.library, run.definitions, run.sessions = 'Small', [], unittest.mock.Mock()
        problems, _ = run.library_ok('outside', base=self.instance / 'canon' / 'lean', files={'Trial.lean': 'module\n'})
        self.assertEqual(problems, ['Trial.lean is outside the library. Return only Small.lean and modules under '
                                    'Small/.'])

    def test_the_checks_of_an_index_each_find_their_fault(self):
        index = canon.read_index(self.instance / 'canon' / 'index.json')
        hash_ = index['entries']['Small.root']['statement_hash']
        allowed = ['propext', 'Classical.choice', 'Quot.sound']
        records = package.read_records(self.instance / 'canon' / 'records')
        check = lambda changed, given=records, wanted=hash_: package.index_problems(changed, 'Small.root', wanted, allowed, given)
        self.assertEqual(check(index), [])
        self.assertEqual(package.index_problems(index, 'Small.root', hash_, allowed), [])
        # A generated binder name alone can change the statement hash. The required value precedes
        # the separate match_hash comparison.
        differing = check(index, wanted='another')[0]
        self.assertEqual(differing, f'the statement hash of the root Small.root is {hash_}. The package must prove the '
                                    'root as posed, with the recorded `statement_hash` another. This hash covers Lean’s '
                                    'internal type string, including binder names, and the universe parameter count.')
        # With the root's second hash as the research has it, the report says whether that one differs too.
        match = index['entries']['Small.root']['match_hash']
        for posed, words in ((match, 'agrees with'), ('another', 'differs from')):
            found = package.index_problems(index, 'Small.root', 'another', allowed, posed_match=posed)[0]
            self.assertEqual(found, f'{differing} {MATCH_HASH_WORDS} The root’s `match_hash` {words} the one in '
                                    'the research index.')

        def with_entry(name, **changes):
            copy = json.loads(json.dumps(index))
            copy['entries'][name].update(changes)
            return copy

        self.assertIn('Small.helper_zero is not proved from the allowed axioms: sorryAx',
                      check(with_entry('Small.helper_zero', axioms=['sorryAx'], lean_proof='sorry')))
        # The index counts to a theorem the open proof of a declaration that is no element and is declared under its
        # name, and Lean's list of axioms for the theorem is then without `sorryAx` (canon.update_index). Such a
        # theorem is not proved for the package either.
        self.assertIn('Small.helper_zero is not proved from the allowed axioms: sorryAx',
                      check(with_entry('Small.helper_zero', lean_proof='sorry')))
        self.assertTrue(any('not a theorem' in problem for problem in check(with_entry('Small.root', kind='def'))))
        cased = json.loads(json.dumps(index))
        cased['entries']['Small.Helper_zero'] = {**cased['entries']['Small.helper_zero'], 'name': 'Small.Helper_zero'}
        self.assertTrue(any('differ only in the case' in problem for problem in package.index_problems(
            cased, 'Small.root', hash_, allowed)))
        # A private lemma is no element, so no entry shows a proof that it leaves open. The index holds it apart.
        opened = json.loads(json.dumps(index))
        self.assertTrue(opened['hidden'])
        for item in opened['hidden'].values():
            item['sorry'] = True
        self.assertIn('Small.hidden_three has an unfinished proof (`sorry`). It has no separate record.', check(opened))
        # The start of a run makes the check of the proofs of the definition modules alone, which no step changes.
        # This open proof stands in the module of the helpers, so the check of the definition module finds nothing.
        self.assertEqual(package.proof_problems(opened, allowed, ['Small.Defs']), [])
        self.assertEqual(package.proof_problems(opened, allowed, ['Small.Helper']),
                         ['Small.hidden_three has an unfinished proof (`sorry`). It has no separate record.'])
        # Records are checked only where they are due.
        lacking = {path: record for path, record in records.items() if path != 'Small/helper_zero'}
        self.assertTrue(any('Small.helper_zero has no record' in problem for problem in check(index, lacking)))
        orphan = {**records, 'Small/gone': records['Small/root']}
        self.assertTrue(any('records/Small/gone.md belongs to no declaration' in problem for problem in check(index, orphan)))
        claim = json.loads(json.dumps(records))
        claim['Small/helper_zero']['meta']['proves'] = 'Small.simp_one'
        self.assertTrue(any('Lean did not confirm' in problem for problem in check(index, claim)))

    def test_a_definition_under_the_statement_of_the_root_is_compared_where_the_main_theorem_is_another_theorem(self):
        # A definition in the root's own module can change without changing the root's statement hash
        # or any definition module. The root depends on Small.goal, but the main theorem here does not.
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.root, run.state = 'Small.root', {'main': 'Small.helper_zero'}
        before = canon.read_index(self.instance / 'canon' / 'index.json')
        entries = before['entries']
        entries['Small.goal'] = {**entries['Small.twice'], 'name': 'Small.goal', 'module': 'Small.Root'}
        entries['Small.root'] = {**entries['Small.root'], 'statement_uses': ['Small.goal', 'Small.oddSum']}
        after = json.loads(json.dumps(before))
        self.assertEqual(run.root_changed(before, after), [])
        after['entries']['Small.goal']['source_sha'] = 'another body'
        self.assertEqual(run.main_changed(before, after), [])
        self.assertEqual(run.root_changed(before, after), [
            'In the check of the root Small.root against the library before this step, the text defining Small.goal '
            'differs. The package proves the root as it was posed.'])
        # Where the root is the main theorem, the comparison of the main theorem is the one of the root.
        run.state = {'main': 'Small.root'}
        self.assertEqual(run.root_changed(before, after), [])
        self.assertEqual(len(run.main_changed(before, after)), 1)
        # A theorem under the comparison whose statement hash differs is reported with what the index holds of its
        # second hash, which leaves binder names out: the same where the theorem only moved to another module and
        # Lean named a binder of its statement after that module, another where the statement is another term.
        run.state = {'main': 'Small.sq_step'}
        moved = json.loads(json.dumps(before))
        moved['entries']['Small.sq_step'].update(statement_hash='the hash in another module', module='Small.Other')
        found, = run.main_changed(before, moved)
        self.assertEqual(found, 'In the check of the main theorem Small.sq_step against the library before this step, '
                                f'the statement hash of Small.sq_step differs. {MATCH_HASH_WORDS} '
                                '`match_hash` is the same in both libraries for Small.sq_step. The package '
                                'describes the main theorem as stated at selection.')
        moved['entries']['Small.sq_step']['match_hash'] = 'another term'
        self.assertIn(f'{MATCH_HASH_WORDS} `match_hash` differs for Small.sq_step. The package',
                      run.main_changed(before, moved)[0])
        del moved['entries']['Small.sq_step']['match_hash']
        for left, right in ((before, moved), (moved, before)):
            self.assertIn(f'{MATCH_HASH_WORDS} No `match_hash` comparison is available for Small.sq_step. The package',
                          run.main_changed(left, right)[0])
        # The selection compares the main theorem of a derivation with the research library (read_decision), and
        # says the same of it.
        moved['entries']['Small.sq_step']['match_hash'] = before['entries']['Small.sq_step'].get('match_hash')
        why = 'The package describes the main theorem as the research library states it.'
        found, = run.statement_found(before, moved, 'the main theorem Small.sq_step', 'Small.sq_step', why,
                                     'the research library')
        self.assertEqual(found, 'In the check of the main theorem Small.sq_step against the research library, '
                                f'the statement hash of Small.sq_step differs. {MATCH_HASH_WORDS} '
                                f'`match_hash` is the same in both libraries for Small.sq_step. {why}')
        # The index keeps that hash for theorems only, so a definition is reported by its statement hash alone.
        run.root, run.state = 'Small.root', {'main': 'Small.helper_zero'}
        typed = json.loads(json.dumps(before))
        typed['entries']['Small.goal']['statement_hash'] = 'another type'
        found, = run.root_changed(before, typed)
        self.assertEqual(found, 'In the check of the root Small.root against the library before this step, '
                                'the statement hash of Small.goal differs. The package proves the root as it was posed.')
        typed['entries']['Small.oddSum']['source_sha'] = 'another definition'
        found, = run.root_changed(before, typed)
        self.assertEqual(found.count('the library before this step'), 1)
        self.assertIn('the statement hash of Small.goal differs; the text defining Small.oddSum differs.', found)

    def test_the_claims_of_the_records_are_asked_about_under_the_names_that_an_arrangement_gives(self):
        # The arrangement can rename a declaration. Lean is asked whether a record's claim to prove or refute another
        # declaration holds in the returned library, which has the new names: asked under the old ones, a claim about
        # a renamed declaration would not be confirmed, and the record would be told to drop a relation that holds.
        records = package.read_records(self.instance / 'canon' / 'records')
        records['Small/helper_zero'] = {**records['Small/helper_zero'],
                                        'meta': {**records['Small/helper_zero']['meta'], 'proves': 'Small.simp_one'}}
        records['Small/twice_zero'] = {**records['Small/twice_zero'],
                                       'meta': {**records['Small/twice_zero']['meta'], 'refutes': 'Small.stray'}}
        unreadable = canon.CanonError('records/Small/named_four.md cannot be read')
        records['Small/named_four'] = unreadable
        self.assertEqual(canon.required_pairs({path: record for path, record in records.items() if record is not unreadable}),
                         [('same', 'Small.helper_zero', 'Small.simp_one'), ('negation', 'Small.twice_zero', 'Small.stray')])
        renamed = package.renamed_records(records, {'Small.simp_one': 'Small.first_odd', 'Small.helper_zero': 'Small.empty_sum'},
                                          ['Small.unused_two'])
        self.assertEqual(set(records) - set(renamed), {'Small/helper_zero', 'Small/simp_one', 'Small/unused_two'})
        self.assertEqual(set(renamed) - set(records), {'Small/empty_sum', 'Small/first_odd'})
        self.assertIs(renamed['Small/named_four'], unreadable)
        self.assertEqual(canon.required_pairs({path: record for path, record in renamed.items() if record is not unreadable}),
                         [('same', 'Small.empty_sum', 'Small.first_odd'), ('negation', 'Small.twice_zero', 'Small.stray')])
        self.assertEqual(records['Small/helper_zero']['meta']['proves'], 'Small.simp_one')  # the records given are left as they are
        self.assertEqual(package.renamed_records(records, {}, []), records)

    def test_what_a_part_returns_is_held_to_the_modules_it_may_change(self):
        # A part returns files under lean/ and names in its report the files it deleted. Each is a module that the
        # part owns or, for a new file, one that it may add. A definition module is neither.
        base, output = self.instance / 'canon' / 'lean', self.root / 'output'
        for relative in ('Small/Step.lean', 'Small/Sums/New.lean'):
            package.write_text(output / 'lean' / relative, STEP)
        owns = lambda module: module in ('Small.Step', 'Small.Helper', 'Small.Absent')
        files, deleted, problems = package.part_output(output, {'deleted': ['lean/Small/Helper.lean']}, base, owns,
                                                       ['Small.Defs'])
        self.assertEqual((sorted(files), deleted, problems),
                         (['Small/Step.lean', 'Small/Sums/New.lean'], ['Small/Helper.lean'], []))
        for path in ('Small/Step.lean', 'lean/Small/Step.lean'):
            _, _, conflict = package.part_output(output, {'deleted': [path]}, base, owns, ['Small.Defs'])
            self.assertEqual(len(conflict), 1)
            self.assertIn('You returned lean/Small/Step.lean and listed it in "deleted"', conflict[0])
        report = {'deleted': ['Small/Absent.lean', 'Small/Defs.lean', 'Small/Root.lean', 'Small/notes.txt']}
        _, _, problems = package.part_output(output, report, base, owns, ['Small.Defs'], lambda module: False)
        wanted = ('Add new modules only in your assigned folder. Small.Sums.New is outside it.',
                  'report.json lists lean/Small/Absent.lean as deleted, but the original library has no such file.',
                  'Small.Defs is a fixed definition module', 'Small.Root is not a module of this part',
                  'lean/Small/notes.txt must have a .lean extension.')
        self.assertEqual(len(problems), len(wanted), problems)
        for problem, reason in zip(problems, wanted):
            self.assertIn(reason, problem)
        _, deleted, problems = package.part_output(output, {'deleted': 'Small/Helper.lean'}, base, owns, ['Small.Defs'])
        self.assertEqual(deleted, [])
        self.assertIn('"deleted" in report.json is an array of paths', problems[0])


class RecordTests(FinalizeCase):
    reads_the_instance = True

    def test_both_record_tasks_get_the_format_and_the_status_of_previous_relations(self):
        from types import SimpleNamespace
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.root, run.statement_hash, run.allowed = 'Lib.root', 'original', []
        run.sessions = SimpleNamespace(writer={}, assessor={}, side_by_side=lambda tasks: [task() for task in tasks])
        source = self.root / 'library'
        (source / 'records/Lib').mkdir(parents=True)
        (source / 'lean').mkdir()
        (source / 'lean/Lib.lean').write_text('theorem Lib.root : True := trivial', encoding='utf-8')
        (source / 'bibliography.bib').write_text('', encoding='utf-8')
        record = record_text('The assertion holds.')
        (source / 'records/Lib/other.md').write_text(record, encoding='utf-8')
        entries = {name: {'file': 'Lib.lean', 'source_sha': 'hash'} for name in ('Lib.root', 'Lib.other')}
        for relation, kind in (('proves', 'same'), ('refutes', 'negation')):
            for confirmed in (True, False):
                previous = record_text('The assertion holds.', **{relation: 'Lib.other'})
                (source / 'records/Lib/root.md').write_text(previous, encoding='utf-8')
                index = {'entries': entries, 'pairs': {kind + '|Lib.root|Lib.other': confirmed}}
                delivered = {}

                def task(name, files, read, *args, **kwargs):
                    delivered[name] = files
                    rows = {row['declaration']: row for row in json.loads(files['todo.json'])}
                    self.assertEqual(rows['Lib.root']['why'], 'changed')
                    self.assertIs(rows['Lib.root']['confirmed'], confirmed)
                    self.assertNotIn('confirmed', rows['Lib.other'])
                    # Both tasks get the status of the earlier header, even when the new one omits the relation.
                    current = files[rows['Lib.root']['record']].decode('utf-8')
                    header = canon.parse_record(current, 'Lib.root')['meta']
                    self.assertEqual(header.get(relation), 'Lib.other' if name == 'records-write' or confirmed else None)
                    if name == 'records-write':
                        return {'Lib.root': previous if confirmed else record, 'Lib.other': record}, []
                    return [{'declaration': key, 'verdict': 'agrees'} for key in rows], {}

                with self.subTest(relation=relation, confirmed=confirmed), patch.object(run, 'task', side_effect=task), \
                        patch.object(package, 'index_problems', return_value=[]):
                    run.bring_records('5', source / 'lean', index, {'entries': {}}, source / 'records',
                                      source / 'bibliography.bib', [], self.root / (relation + str(confirmed)))
                    self.assertEqual(set(delivered), {'records-write', 'records-compare'})
                    for files in delivered.values():
                        self.assertNotIn('user-writing-preferences.md', files)
                        excerpt = files['records-format.md']
                        if isinstance(excerpt, bytes):
                            excerpt = excerpt.decode('utf-8')
                        self.assertTrue(excerpt.lstrip().startswith('## The record\n'))
                        self.assertIn('## Description\n', excerpt)
                        self.assertIn('## Weight: units and steps\n', excerpt)
                        self.assertNotIn('## Approaches tried', excerpt)

    def test_a_change_in_proof_dependencies_alone_requires_a_new_record(self):
        base = canon.read_index(self.instance / 'canon' / 'index.json')
        records = self.instance / 'canon' / 'records'
        root = base['entries']['Small.root']
        self.assertIn('Small.helper_zero', root['uses'])
        now = json.loads(json.dumps(base))
        uses = now['entries']['Small.root']['uses']
        uses.remove('Small.helper_zero')
        uses.append('Small.named_four')
        todo = lambda index: {row['declaration']: row['why'] for row in package.record_todo(index, base, records)}
        self.assertNotIn('Small.root', todo(base))
        self.assertEqual(todo(now)['Small.root'], 'changed')

    def test_the_list_holds_new_and_changed_elements_and_records_that_name_what_is_gone(self):
        base = canon.read_index(self.instance / 'canon' / 'index.json')
        records = self.root / 'records'
        shutil.copytree(self.instance / 'canon' / 'records', records)
        now = json.loads(json.dumps(base))
        del now['entries']['Small.unused_two'], now['entries']['Small.stray']
        now['entries']['Small.helper_zero']['source_sha'] = 'another'
        now['entries']['Small.root']['statement_hash'] = 'another statement with the same source'
        now['entries']['Small.fresh'] = {**now['entries']['Small.simp_one'], 'name': 'Small.fresh'}
        # A record can name what is gone in its header alone, as the statement it proves, and nowhere between backticks.
        (records / 'Small' / 'twice_zero.md').write_text(
            record_text('Twice the empty sum is zero.', weight='unit', proves='Small.stray'), encoding='utf-8')
        # And it can name what is gone without the library's first component, as a text inside the namespace does.
        (records / 'Small' / 'simp_one.md').write_text(
            record_text('The first odd number is one, the case that `stray` goes on from.'), encoding='utf-8')
        todo = {item['declaration']: item for item in package.record_todo(now, base, records)}
        self.assertEqual({name: item['why'] for name, item in todo.items()},
                         {'Small.helper_zero': 'changed', 'Small.root': 'changed', 'Small.fresh': 'new',
                          'Small.named_four': 'names a declaration that is gone',
                          'Small.simp_one': 'names a declaration that is gone',
                          'Small.twice_zero': 'names a declaration that is gone'})
        self.assertIsNone(todo['Small.fresh']['record'])
        self.assertEqual(todo['Small.named_four']['record'], 'records/Small/named_four.md')
        self.assertEqual(package.drop_orphans(records, now), ['Small.stray', 'Small.unused_two'])
        self.assertFalse((records / 'Small' / 'stray.md').exists())
        # A record that claims, under `proves`, what Lean did not confirm for this index is written again: the check
        # of the records requires every such claim to be confirmed, and only a writer can leave the claim out.
        (records / 'Small' / 'twice_zero.md').write_text(
            record_text('Twice the empty sum is zero.', weight='unit', proves='Small.simp_one'),
            encoding='utf-8', newline='\n')
        listed = lambda: {item['declaration']: item['why'] for item in package.record_todo(now, base, records)}
        self.assertEqual(listed().get('Small.twice_zero'), 'claims what Lean did not confirm')
        now['pairs'] = {'same|Small.twice_zero|Small.simp_one': True}
        self.assertNotIn('Small.twice_zero', listed())

    def test_what_is_due_goes_to_the_sessions_in_groups_of_one_folder_and_of_a_bounded_size(self):
        # The groups are numbered in the order of their folders, and inside a folder in the order of the list.
        due = ['Small/Sums/a', 'Small/p', 'Small/q', 'Small/r']
        self.assertEqual(package.batches(due, 2, key=lambda item: item.rsplit('/', 1)[0]),
                         [('01', ['Small/p', 'Small/q']), ('02', ['Small/r']), ('03', ['Small/Sums/a'])])
        # Without a key, as the events of the history are divided, the list is cut in its own order.
        self.assertEqual(package.batches(due, 3), [('01', due[:3]), ('02', due[3:])])

    def test_records_follow_renamed_and_removed_declarations(self):
        records = self.root / 'records'
        shutil.copytree(self.instance / 'canon' / 'records', records)
        # A record names the renamed declaration in its header too, as the statement it proves.
        (records / 'Small' / 'twice_zero.md').write_text(
            record_text('Twice the empty sum is zero.', weight='unit', proves='Small.unused_two'), encoding='utf-8')
        package.follow_renames(records, {'Small.unused_two': 'Small.Sums.two'}, ['Small.stray'])
        self.assertFalse((records / 'Small' / 'unused_two.md').exists())
        self.assertFalse((records / 'Small' / 'stray.md').exists())
        self.assertIn('first two odd numbers', (records / 'Small' / 'Sums' / 'two.md').read_text(encoding='utf-8'))
        self.assertIn('`Small.Sums.two`', (records / 'Small' / 'named_four.md').read_text(encoding='utf-8'))
        self.assertIn('\nproves: Small.Sums.two\n', (records / 'Small' / 'twice_zero.md').read_text(encoding='utf-8'))

    def test_the_cited_sources_are_listed_with_the_records_that_cite_them_in_the_header_or_in_the_text(self):
        index = canon.read_index(self.instance / 'canon' / 'index.json')
        # As the research left its records, one of them cites a work, in its header.
        cited = package.cited(self.instance / 'canon' / 'records', index, package.bibliography_keys(BIBLIOGRAPHY))
        self.assertEqual([(item['key'], [row['declaration'] for row in item['records']]) for item in cited],
                         [('gauss1801', ['Small.sq_step'])])
        self.assertEqual(package.bibliography_field(BIBLIOGRAPHY, 'gauss1801', 'title'), 'Disquisitiones Arithmeticae')
        # A field can stand between quotation marks, and a quotation mark between braces is then part of the field.
        quoted = '@article{g1931,\n  author = "G{\\"o}del, Kurt",\n  title = "{\\"U}ber formal unentscheidbare S{\\"a}tze"\n}\n'
        self.assertEqual([package.bibliography_field(quoted, 'g1931', field) for field in ('author', 'title')],
                         ['G\u00f6del, Kurt', '\u00dcber formal unentscheidbare S\u00e4tze'])
        records = self.root / 'records'
        shutil.copytree(self.instance / 'canon' / 'records', records)
        # A record cites a work by its key in brackets, with or without the place. A bracket that holds no key of the
        # bibliography is other text: an interval, a set of indices, a key that the bibliography does not have.
        said = ('The empty sum is zero. The step is in the first section [gauss1801, Section 1], and the sums over the '
                'interval [0, n] are tabulated there as well [gauss1801]. See also [nobody1900, p. 2] and the set [n].')
        (records / 'Small' / 'helper_zero.md').write_text(record_text(said), encoding='utf-8', newline='\n')
        keys = package.bibliography_keys(BIBLIOGRAPHY)
        cited = package.cited(records, index, keys)
        self.assertEqual([(item['key'], [(row['declaration'], row['header'], row['citations']) for row in item['records']])
                          for item in cited],
                         [('gauss1801', [('Small.helper_zero', False, ['[gauss1801, Section 1]', '[gauss1801]']),
                                         ('Small.sq_step', True, [])])])


class RegistryTests(FinalizeCase):
    reads_the_instance = True

    def first(self):
        folder = self.root / 'first'
        package.export_commit(self.instance, first_commit(self.instance), ['canon/lean'], folder, 'canon/')
        return folder / 'lean'

    def test_the_challenge_is_preserved_from_initialization(self):
        first = self.first()
        self.assertEqual(package.definition_modules(first, 'Small', 'Small.Root'), ['Small.Defs'])
        text = (self.instance / 'canon/Challenge.lean').read_text(encoding='utf-8')
        self.assertEqual(text, CHALLENGE)
        self.assertEqual((first / 'Small/Defs.lean').read_text(encoding='utf-8'), DEFS)
        both = package.with_main_statement(text, 'Small.sq_step (n : Nat) : oddSum (n + 1) = 7')
        self.assertTrue(both.startswith(CHALLENGE))
        self.assertTrue(both.endswith('theorem Small.sq_step (n : Nat) : oddSum (n + 1) = 7 := by\n  sorry\n'))
        self.assertEqual(package.challenge_measure(text)['fails'], [])
        fails = package.challenge_measure('module\n\nimport Elsewhere.Thing\n' + 'x\n' * 1001)['fails']
        self.assertEqual(len(fails), 2)
        self.assertTrue(any('1004 lines' in fail for fail in fails) and any('Elsewhere.Thing' in fail for fail in fails))
        # The size of the file is measured as well: the registry accepts 100 KiB, and one long comment is more.
        large = package.challenge_measure('module\n\n-- ' + 'x' * (100 * 1024) + '\n')['fails']
        self.assertEqual(len(large), 1, large)
        self.assertIn('102412 bytes', large[0])

    def test_the_root_boundary_is_explicit_and_unique(self):
        for text in (DEFS, ROOT, CHALLENGE + '\n-- do-math: root\n', 'module\n-- do-math: root\n'):
            with self.subTest(text=text), self.assertRaises(package.CanonError):
                package.challenge_modules(text, 'Small')

    def frozen(self, compared=('Small.root',), authors=()):
        lean = self.root / 'package' / 'lean'
        shutil.copytree(self.instance / 'canon' / 'lean', lean)
        for name, text in package.build_files('Small', 'odd-squares', None, 'Lean (version 4.99.0, x)', False).items():
            (lean / name).write_text(text, encoding='utf-8')
        config = {**finalize.default_config(), 'authors': list(authors)}
        record = package.read_records(self.instance / 'canon' / 'records')['Small/root']
        data = package.formalization('A title', json.loads(decision()), BIBLIOGRAPHY, config, 'CC-BY-4.0', ['codex/m'],
                                     'Small', list(compared), record, {name: 'Small.Root' for name in compared},
                                     'leanprover/lean4:v4.99.0')
        (lean / 'formalization.yaml').write_text(package.yaml_text(data) + '\n', encoding='utf-8')
        (lean / 'Challenge.lean').write_text(CHALLENGE, encoding='utf-8')
        (lean / 'Solution.lean').write_text(package.solution_text(['Small.Root', 'Small.Step']), encoding='utf-8')
        (lean / 'Check.lean').write_text(package.check_text(['Small.Root', 'Small.Step'], ['Small.root', 'Small.sq_step']),
                                         encoding='utf-8')
        write_json(lean / 'comparator.json', package.comparator(compared))
        return lean

    def test_the_files_of_the_freeze_have_the_form_the_registry_reads(self):
        lean = self.frozen(compared=('Small.root', 'Small.sq_step'), authors=[
            {'name': 'A. Author', 'address': 'A town', 'email': 'a@example.org'},
            {'name': 'B. Author', 'email': 'b@example.org', 'github': 'b-author', 'orcid': '0000-0002-1825-0097'}])
        self.assertEqual(package.registry_problems(lean, 'CC-BY-4.0'), [])
        self.assertEqual((lean / 'lean-toolchain').read_text(encoding='utf-8'), 'leanprover/lean4:v4.99.0\n')
        lakefile = (lean / 'lakefile.toml').read_text(encoding='utf-8')
        self.assertIn('defaultTargets = ["Small", "Challenge", "Solution"]', lakefile)
        self.assertIn('globs = ["Small.+"]', lakefile)
        self.assertNotIn('[[require]]', lakefile)
        self.assertEqual(read_json(lean / 'lake-manifest.json')['packages'], [])
        self.assertEqual(read_json(lean / 'comparator.json'),
                         {'challenge_module': 'Challenge', 'solution_module': 'Solution',
                          'theorem_names': ['Small.root', 'Small.sq_step'],
                          'permitted_axioms': ['propext', 'Quot.sound', 'Classical.choice']})
        self.assertEqual((lean / 'Solution.lean').read_text(encoding='utf-8'),
                         'module\n\npublic import Small.Root\npublic import Small.Step\n')
        check = (lean / 'Check.lean').read_text(encoding='utf-8')
        self.assertTrue(check.startswith('module\n\nimport Small.Root\nimport Small.Step\n\n'))
        self.assertIn('#print axioms Small.root\n#check @Small.sq_step\n#print axioms Small.sq_step\n', check)
        data = yaml.safe_load((lean / 'formalization.yaml').read_text(encoding='utf-8'))
        # An author with a GitHub login or an ORCID iD is a mapping of the name and those, as the registry reads an
        # author; one without them is the name alone, and so is every responsible maintainer. The address and the
        # e-mail of an author are for the paper and do not stand here.
        self.assertEqual(data['project'], {'name': 'A title', 'description': 'The first n odd numbers sum to n squared.',
                                           'authors': ['A. Author', {'name': 'B. Author', 'github': 'b-author',
                                                                     'orcid': '0000-0002-1825-0097'}],
                                           'license': 'CC-BY-4.0',
                                           'responsible_maintainers': ['A. Author', 'B. Author']})
        self.assertEqual(data['classification'], {'arxiv': ['math.CO'], 'msc2020': ['05A15']})
        # The entry that records the result as original carries the selection's grounds for it.
        self.assertEqual(data['sources'][0], {'title': 'The first n odd numbers sum to n squared.', 'type': 'original-proof',
                                              'relationship': 'other',
                                              'note': 'The records name no proof of it and report no search for one.'})
        self.assertEqual(data['sources'][1], {'title': 'Disquisitiones Arithmeticae', 'authors': ['Gauss, Carl Friedrich'],
                                              'id': 'gauss1801', 'relationship': 'background',
                                              'note': 'It has the step in its first section.'})
        self.assertEqual(data['related_formalizations'], [])
        self.assertEqual(package.registry_sources(lean / 'formalization.yaml'), len(data['sources']))
        self.assertEqual(data['review']['status'], 'agent-reviewed')
        # Fidelity is what the selection wrote of the Lean statement, and not the explanation of the root's record.
        self.assertEqual(data['fidelity'], {'divergences': 'The Lean sum starts at index 0; the empty sum is 0.'})
        # The notes name the proofs of the research that were published without a review.
        self.assertIn('Organizers could add complete Lean proofs without that review.', data['review']['notes'])
        self.assertIn('The original reviews do not cover those edits.', data['review']['notes'])
        self.assertIn('The configuration records no human review', data['review']['notes'])
        self.assertEqual(data['automation']['methods'][0]['method'], 'autonomous')
        self.assertEqual(data['automation']['methods'][0]['framework'], 'do-math')
        # The account of the compared theorem is the root's record, verbatim.
        self.assertEqual(data['status']['scope'], 'For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.')
        self.assertEqual([row['lean'] for row in data['alignment']['statements']], ['Small.root', 'Small.sq_step'])

    def test_no_author_means_empty_lists_and_a_configured_review_is_stated_as_it_was(self):
        data = yaml.safe_load((self.frozen() / 'formalization.yaml').read_text(encoding='utf-8'))
        self.assertEqual((data['project']['authors'], data['project']['responsible_maintainers']), ([], []))
        config = {**finalize.default_config(), 'human_review': {'status': 'self-assessed', 'reviewers': ['R.'], 'notes': 'Read.'}}
        data = package.formalization('T', json.loads(decision()), BIBLIOGRAPHY, config, 'CC-BY-4.0', [], 'Small', [], None, {}, 't')
        self.assertEqual(data['review'], {'status': 'self-assessed', 'reviewers': ['R.'], 'notes': 'Read.'})

    def test_a_known_result_lists_the_source_that_the_record_of_the_root_names(self):
        config, known = finalize.default_config(), json.loads(decision())
        known['registry'].update(origin='source-based', sources=[])
        arguments = ('CC-BY-4.0', [], 'Small', [])
        named = {'meta': {'source': 'gauss1801'}, 'sections': {}}
        data = package.formalization('T', known, BIBLIOGRAPHY, config, *arguments, named, {}, 't')
        self.assertEqual([(s['id'], s['title'], s['relationship']) for s in data['sources']],
                         [('gauss1801', 'Disquisitiones Arithmeticae', 'other')])
        # Without such a record the list stays empty, and a result first proved here does not take the source.
        self.assertEqual(package.formalization('T', known, BIBLIOGRAPHY, config, *arguments, None, {}, 't')['sources'], [])
        first = package.formalization('T', json.loads(decision()), BIBLIOGRAPHY, config, *arguments, named, {}, 't')
        self.assertEqual([s.get('id') for s in first['sources']], [None, 'gauss1801'])
        # The axioms that Lean reports are listed, the standard ones among them, as the format asks.
        self.assertEqual((data['status']['axioms'], package.formalization(
            'T', known, BIBLIOGRAPHY, config, *arguments, named, {}, 't', None, ['Quot.sound', 'propext'])['status']['axioms']),
            ([], ['Quot.sound', 'propext']))
        self.assertIn('The relationship between the library proof and this work has not been established.',
                      data['sources'][0]['note'])
        rooted = package.formalization('T', known, BIBLIOGRAPHY, config, 'CC-BY-4.0', [], 'Small', ['Small.root'], named,
                                       {'Small.root': 'Small.Root'}, 't')
        self.assertIn('The record of `Small.root`, `records/Small/root.md`, names this work', rooted['sources'][0]['note'])
        # A header identifies the work. It gives no evidence of independent proof.
        path = self.root / 'formalization.yaml'
        package.write_text(path, package.yaml_text(rooted) + '\n')
        listed = package.provenance_lines(package.provenance(known['registry'], path))
        self.assertTrue(any(line.endswith(
            'The record of `Small.root`, `records/Small/root.md`, names this work for the statement. '
            'The relationship between the library proof and this work has not been established.')
            for line in listed), listed)
        self.assertNotIn('The library gives an independent proof', '\n'.join(listed))
        # A compared theorem is aligned with the statement of its own record.
        both = package.formalization('T', known, BIBLIOGRAPHY, config, 'CC-BY-4.0', [], 'Small', ['Small.root', 'Small.a'],
                                     named, {'Small.root': 'Small.Root', 'Small.a': 'Small.A'}, 't', {'Small.a': 'The step.'})
        self.assertEqual([row['source'] for row in both['alignment']['statements']],
                         ['The first n odd numbers sum to n squared.', 'The step.'])
        self.assertEqual(first['sources'][1]['relationship'], 'background')

    def test_a_source_carries_the_identifier_of_its_entry_and_the_note_of_the_selection(self):
        bibliography = ('@article{a1,\n  title = {One},\n  doi = {10.1000/1},\n  eprint = {2501.00001}\n}\n'
                        '@misc{a2,\n  title = {Two},\n  eprint = {2501.00002},\n  url = {https://example.org/two}\n}\n'
                        '@misc{a3,\n  title = {Three},\n  url = {https://example.org/three}\n}\n')
        earlier = [{'id': 'https://example.org/formal', 'relationship': 'independent', 'note': 'In another prover.'}]
        chosen = json.loads(decision())
        chosen['registry'].update(origin='source-based', related_formalizations=earlier, sources=[
            {'key': 'a1', 'relationship': 'formalizes', 'note': 'Theorem 1.'},
            {'key': 'a2', 'relationship': 'background', 'note': 'It poses the question.'},
            {'key': 'a3', 'relationship': 'other', 'note': 'A table of values.'}])
        data = package.formalization('T', chosen, bibliography, finalize.default_config(), 'CC-BY-4.0', [], 'Small', [],
                                     None, {}, 't')
        self.assertEqual([(s['id'], s['note']) for s in data['sources']],
                         [('doi:10.1000/1', 'Theorem 1.'), ('arXiv:2501.00002', 'It poses the question.'),
                          ('https://example.org/three', 'A table of values.')])
        # A work that the check of the sources did not find has left the bibliography by the freeze, and the file
        # names no work that the bibliography of the package lacks.
        left = package.formalization('T', chosen, bibliography[:bibliography.index('@misc{a3')],
                                     finalize.default_config(), 'CC-BY-4.0', [], 'Small', [], None, {}, 't')
        self.assertEqual([s['id'] for s in left['sources']], ['doi:10.1000/1', 'arXiv:2501.00002'])
        self.assertEqual(yaml.safe_load(package.yaml_text(data))['related_formalizations'], earlier)
        # The README lists the works and the earlier formal proofs as the registry's file does, under the result.
        path = self.root / 'formalization.yaml'
        package.write_text(path, package.yaml_text(data) + '\n')
        lines = package.provenance_lines(package.provenance(chosen['registry'], path))
        self.assertEqual(lines[:5], ['### Where the result comes from', '',
                                     'The identity is classical; the records name nobody who posed it.', '',
                                     'The AI session that chose the proof used the label `source-based` because the '
                                     'research records established prior publication. The label can apply even if the '
                                     'proof is new. The records name no proof of it and report no search for one.'])
        self.assertIn('- One (doi:10.1000/1). The library formalizes the proof in this work. Theorem 1.', lines)
        self.assertIn('- Three (https://example.org/three). A table of values.', lines)
        self.assertIn('- https://example.org/formal. In another prover.', lines)

    def test_a_title_and_a_name_written_in_tex_stand_in_the_registry_file_with_the_letters_tex_prints(self):
        # A bibliography writes an accented letter with TeX's accent command, and so does the title of the paper,
        # whose source is ASCII. The registry's file and the README are no TeX: they have the letter. A formula
        # keeps its braces, and a web address is no TeX, so its `\~r` is no accent.
        bibliography = ('@article{er1960,\n'
                        '  author = {Erd{\\H o}s, Paul and S{\\o}rensen, J{\\"u}rgen and {\\L}uczak, Tomasz},\n'
                        '  title = {On {$\\mathbb{F}_q^n$} and a theorem of {E}rd{\\H{o}}s and {T}ur{\\\'a}n},\n'
                        '  url = {http://example.org/\\~rado/{a}}\n}\n')
        entry = package.source_entry(bibliography, 'er1960', 'background', '')
        self.assertEqual((entry['title'], entry['authors'], entry['id']),
                         ('On $\\mathbb{F}_q^n$ and a theorem of Erd\u0151s and Tur\u00e1n',
                          ['Erd\u0151s, Paul', 'S\u00f8rensen, J\u00fcrgen', '\u0141uczak, Tomasz'],
                          'http://example.org/\\~rado/a'))
        # The bibliography names these authors with the family name first. A name then holds a comma, so the README
        # parts the names by semicolons. The work goes there as the freeze writes it into the registry's file.
        chosen = json.loads(decision())
        chosen['registry']['sources'] = [{'key': 'er1960', 'relationship': 'background', 'note': 'It poses the problem.'}]
        path = self.root / 'formalization.yaml'
        package.write_text(path, package.yaml_text(package.formalization(
            'T', chosen, bibliography, finalize.default_config(), 'CC-BY-4.0', [], 'Small', [], None, {}, 't')) + '\n')
        self.assertIn('- On $\\mathbb{F}_q^n$ and a theorem of Erd\u0151s and Tur\u00e1n, Erd\u0151s, Paul; '
                      'S\u00f8rensen, J\u00fcrgen; \u0141uczak, Tomasz (http://example.org/\\~rado/a). '
                      'The AI session cited this work for the problem statement or for context. It poses the problem.',
                      package.provenance_lines(package.provenance(chosen['registry'], path)))
        data = package.formalization('Sums after Erd\\H{o}s and Szemer\\\'edi', json.loads(decision()), BIBLIOGRAPHY,
                                     finalize.default_config(), 'CC-BY-4.0', [], 'Small', [], None, {}, 't')
        self.assertEqual(data['project']['name'], 'Sums after Erd\u0151s and Szemer\u00e9di')
        # TeX prints two hyphens as the dash between two names and three as the dash of a sentence. A formula keeps
        # the hyphens it has.
        self.assertEqual(package.plain('The {E}rd{\\H{o}}s--{R}ado problem---a survey for $a--b$'),
                         'The Erd\u0151s\u2013Rado problem\u2014a survey for $a--b$')
        # A sign that TeX prints only behind a backslash loses it, and the space at which TeX breaks no line is a space.
        self.assertEqual(package.plain('Erd{\\H{o}}s Problem~\\#124: primes \\& squares of $a \\& b$'),
                         'Erd\u0151s Problem #124: primes & squares of $a \\& b$')

    def test_each_rule_of_the_registry_that_the_pipeline_controls_is_checked(self):
        lean = self.frozen()

        def broken(change):
            copy = self.root / ('copy-' + str(len(list(self.root.iterdir()))))
            shutil.copytree(lean, copy)
            change(copy)
            return package.registry_problems(copy, 'CC-BY-4.0')

        def edit_json(name, **changes):
            def change(copy):
                write_json(copy / name, {**read_json(copy / name), **changes})
            return change

        def edit_yaml(path, value):
            def change(copy):
                data = yaml.safe_load((copy / 'formalization.yaml').read_text(encoding='utf-8'))
                target = data
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                (copy / 'formalization.yaml').write_text(package.yaml_text(data) + '\n', encoding='utf-8')
            return change

        cases = [(lambda copy: (copy / 'Solution.lean').unlink(), 'lean/Solution.lean is missing'),
                 (lambda copy: (copy / 'lakefile.lean').write_text('module\n', encoding='utf-8'), 'exactly one'),
                 (lambda copy: (copy / 'Small' / 'Step.lean').write_text('import Small.Defs\n', encoding='utf-8'),
                  'Small/Step.lean does not begin with `module`'),
                 (edit_json('comparator.json', extra=1), 'keys the registry does not accept: extra'),
                 (edit_json('comparator.json', theorem_names=[]), 'names no theorem'),
                 (edit_json('comparator.json', permitted_axioms=['propext', 'sorryAx']),
                  'does not permit exactly propext, Quot.sound, Classical.choice'),
                 (lambda copy: write_json(copy / 'comparator.json', {key: value for key, value in read_json(
                     copy / 'comparator.json').items() if key != 'solution_module'}), 'comparator.json lacks solution_module'),
                 (edit_yaml(['project', 'name'], 'x' * 301), 'project.name'),
                 (edit_yaml(['project', 'description'], ''), 'project.description'),
                 (edit_yaml(['project', 'license'], 'MIT'), 'project.license'),
                 (edit_yaml(['classification', 'arxiv'], []), 'classification.arxiv'),
                 (edit_yaml(['classification', 'arxiv'], ['math.CO', 'math.NT', 'math.PR']), 'classification.arxiv'),
                 (edit_yaml(['classification', 'msc2020'], ['5A15']), 'classification.msc2020'),
                 (edit_yaml(['sources'], [{'title': 'T', 'relationship': 'inspired'}]),
                  'each source needs a title and one of these relationships'),
                 (edit_yaml(['related_formalizations'], [{'note': 'In another prover.'}]),
                  'each entry in related_formalizations needs an id'),
                 (lambda copy: (copy / 'formalization.yaml').write_text('project: [\n', encoding='utf-8'),
                  'formalization.yaml is not YAML'),
                 (edit_yaml(['automation', 'methods'], []), 'automation.methods'),
                 (edit_yaml(['review', 'status'], ''), 'review.status')]
        for change, wanted in cases:
            problems = broken(change)
            self.assertEqual(len(problems), 1, (wanted, problems))
            self.assertIn(wanted, problems[0])

    def test_the_build_files_come_from_the_lake_project_of_the_lean_environment(self):
        project, entry = self.lake_project('v4.36.0', '\n[[lean_lib]]\nname = "Env"\n')
        self.assertEqual(package.lake_project({'lean': {'cwd': str(project)}}), project)
        self.assertIsNone(package.lake_project({'lean': {'cwd': None}}))
        files = package.build_files('Small', 'odd', project, None, True)
        self.assertEqual(files['lean-toolchain'], 'leanprover/lean4:v4.36.0\n')
        self.assertIn('[[require]]\nname = "mathlib"\nrev = "v4.36.0"\n', files['lakefile.toml'])
        self.assertNotIn('"Env"', files['lakefile.toml'])
        self.assertIn('globs = ["Small.*"]', files['lakefile.toml'])  # the library has a top module
        manifest = json.loads(files['lake-manifest.json'])
        self.assertEqual((manifest['packages'], manifest['packagesDir']), ([entry], '.lake/packages'))
        # Before Lake runs: every package stands at the manifest's revision, or Lake would fetch it.
        self.assertEqual(package.packages_problems(manifest, project / '.lake' / 'packages'), [])
        stale = {'packages': [{**entry, 'rev': 'f' * 40}, {**entry, 'name': 'absent'}]}
        problems = package.packages_problems(stale, project / '.lake' / 'packages')
        self.assertEqual(len(problems), 2)
        self.assertIn('mathlib is not at ffffffffffff', problems[0])
        self.assertIn('found: nothing', problems[1])
        # The version of a manifest says which form its entries have, so the package states the version of the
        # manifest its entries come from, whichever that is.
        self.assertEqual(manifest['version'], '1.3.0')
        write_json(project / 'lake-manifest.json', {'version': '1.1.0', 'packagesDir': '.lake/packages', 'packages': [entry]})
        earlier = json.loads(package.build_files('Small', 'odd', project, None, True)['lake-manifest.json'])
        self.assertEqual((earlier['version'], earlier['packages']), ('1.1.0', [entry]))

    def test_package_preserves_lake_dependencies_with_comments_and_options(self):
        project, mathlib = self.lake_project('v4.36.0')
        source = '''name = "env"
[[require]] # match the Lean toolchain
name = "mathlib"
rev = "v4.36.0"
  [[require]]
name = "local"
path = "../local"
[require.options]
"a.b" = "enabled"
[[lean_lib]]
name = "Env"
'''
        (project / 'lakefile.toml').write_text(source, encoding='utf-8')
        local = self.root / 'local'
        local.mkdir()
        (local / 'lakefile.toml').write_text('name = "local"\n[[lean_lib]]\nname = "Local"\n', encoding='utf-8')
        (local / 'Local.lean').write_text('module\npublic def answer := 42\n', encoding='utf-8')
        notices = ('LICENSE', 'LICENSE-MIT', 'License-Apache.txt', 'THIRD-PARTY-NOTICES.md', 'NOTICE', 'COPYING.LESSER')
        for filename in notices:
            (local / filename).write_text('Terms in ' + filename, encoding='utf-8')
        (local / 'Licensees.txt').write_text('Private contacts', encoding='utf-8')
        (local / 'Notes.lean').write_text('Private experiment', encoding='utf-8')
        entry = {'name': 'local', 'type': 'path', 'dir': '../local', 'inherited': False}
        write_json(project / 'lake-manifest.json', {'version': '1.3.0', 'packages': [mathlib, entry]})
        generated = package.build_files('Small', 'odd', project, None, True)
        lakefile = tomllib.loads(generated['lakefile.toml'])
        expected = tomllib.loads(source)['require']
        expected[1]['path'] = 'local-packages/local'
        self.assertEqual(lakefile['require'], expected)
        manifest = json.loads(generated['lake-manifest.json'])
        self.assertEqual(manifest['packages'], [mathlib, {**entry, 'dir': 'local-packages/local'}])
        self.assertEqual({p for p in generated if p.startswith('local-packages/')},
                         {'local-packages/local/' + n for n in ('Local.lean', 'lakefile.toml', *notices)})
        for filename in notices:
            self.assertEqual(generated['local-packages/local/' + filename], 'Terms in ' + filename)
        self.assertNotIn('Env', [lib['name'] for lib in lakefile['lean_lib']])
        entry['dir'] = '../other'
        write_json(project / 'lake-manifest.json', {'version': '1.3.0', 'packages': [mathlib, entry]})
        with self.assertRaisesRegex(canon.CanonError, 'local disagrees with lake-manifest'):
            package.build_files('Small', 'odd', project, None, True)

    def test_the_lake_program_is_the_one_of_the_lean_command(self):
        self.assertEqual(package.lake_command({'lean': {'command': ['C:/t/bin/lake.exe', 'env', 'lean']}}), ['C:/t/bin/lake.exe'])
        beside = package.lake_command({'lean': {'command': [str(Path('C:/t/bin/lean.exe'))]}})
        self.assertEqual(Path(beside[0]), Path('C:/t/bin/lake.exe'))

    def test_the_axioms_are_read_from_what_lean_prints(self):
        # A name can hold an apostrophe, and so can the statement that `#check` prints on the line before it.
        printed = ("Small.root (n : Nat) : x\n'Small.root' depends on axioms: [propext,\n Classical.choice,\n Quot.sound]\n"
                   "'Small.clean' does not depend on any axioms\n'Small.open' depends on axioms: [sorryAx]\n"
                   "Small.step' (h' : x) : y\n'Small.step'' depends on axioms: [propext]\n"
                   "'Small.end'' does not depend on any axioms\n")
        self.assertEqual(package.axioms_printed(printed), {'Small.root': ['propext', 'Classical.choice', 'Quot.sound'],
                                                           'Small.clean': [], 'Small.open': ['sorryAx'],
                                                           "Small.step'": ['propext'], "Small.end'": []})


class ArchiveTests(FinalizeCase):
    def test_the_archive_is_the_commit_with_the_account_name_replaced(self):
        # The research wrote paths of its machine into a text of the canon: the home folder of the account `pat` with
        # either separator, with the doubled backslash of a JSON string, and as another system writes it; the home
        # folder of another account, whose name begins with that name; and a folder that is no home folder. The
        # name stands there as a word by itself too, and as a part of the word "path".
        paths = ('Computed in C:\\Users\\{0}\\work and C:/Users/{0}/work, logged under "C:\\\\Users\\\\{0}\\\\log.json", '
                 'and on the server in /home/{0}/work. Checked in /home/patricia/work. The data is in D:\\srv\\pat\\data. '
                 'Run by pat along the path above.\n')
        commit = self.noted(paths.format('pat'))
        info = package.knowledge_archive(self.instance, commit, self.root / 'knowledge', 'odd', ['pat'])
        archive = self.root / 'knowledge' / 'odd-knowledge.tar.xz'
        members = package.archive_members(archive)
        tree = {}
        for line in git(self.instance, 'ls-tree', '-r', '-z', commit, '--', 'canon', 'knowledge').split('\0'):
            if line:
                head, path = line.split('\t', 1)
                tree[path] = head.split()[2]
        blob = lambda data: hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        # Every member has its path, and the bytes of the commit but for the name inside the paths of the home folder.
        self.assertEqual({path: blob(data.replace(b'<account>', b'pat')) for path, data in members.items()}, tree)
        self.assertTrue(members['canon/questions/q0.md'].decode('utf-8').endswith(paths.format('<account>')))
        self.assertEqual((info['files'], info['touched']), (len(tree), 1))
        manifest = (self.root / 'knowledge' / 'MANIFEST.md').read_text(encoding='utf-8')
        self.assertEqual(package.manifest_sha(self.root / 'knowledge' / 'MANIFEST.md'), package.sha256_file(archive))
        self.assertIn('The last section lists the 1 file affected. Other paths', manifest)
        # That section says which hashes of the research no longer hold, and for which file.
        self.assertTrue(manifest.endswith(
            '## The changed files\n\nChecksums inside the archive describe the files as committed. '
            'For example, `canon/index.json` records SHA-256 hashes for Lean files and individual '
            'declarations. Masking a name changes the hash of the affected file. Check the files '
            'listed below before relying on a recorded hash.\n\n- `canon/questions/q0.md`\n'))
        self.assertIn(commit, manifest)
        # The same commit gives the same archive.
        again = package.knowledge_archive(self.instance, commit, self.root / 'again', 'odd', ['pat'])
        self.assertEqual(again['sha256'], info['sha256'])
        # A name that stands in the research only as a word by itself is replaced nowhere: `Small` is the library.
        self.assertEqual(package.knowledge_archive(self.instance, commit, self.root / 'word', 'odd', ['Small'])['touched'], 0)
        # The manifest of an archive in which nothing was changed says how far the files were read for the name.
        unchanged = (self.root / 'word' / 'MANIFEST.md').read_text(encoding='utf-8')
        self.assertIn('The archive preserves the files as committed. The scan found no home-directory path matching '
                      'the local account name or the name of its home folder.', unchanged)
        self.assertIn('The scan covered each file’s bytes.', unchanged)
        self.assertIn('It did not unpack other formats, concatenated streams or further layers of compression.', unchanged)
        # A home folder that lies neither under `Users` nor under `home` is known by its own path.
        with patch.object(Path, 'home', return_value=Path('D:/srv/pat')):
            package.knowledge_archive(self.instance, commit, self.root / 'elsewhere', 'odd', ['pat'])
        elsewhere = package.archive_members(self.root / 'elsewhere' / 'odd-knowledge.tar.xz')['canon/questions/q0.md']
        self.assertIn(b'The data is in D:\\srv\\<account>\\data.', elsewhere)
        # The home folder of an account can have another name than the account: Windows adds a suffix to the name of
        # the folder when a folder of the account's name exists already. Both are the names of the account, the same
        # name once, and the folder's name is replaced whole, with nothing of it left after `<account>`.
        with patch('getpass.getuser', return_value='pat'), patch.object(Path, 'home', return_value=Path('C:/Users/pat')):
            self.assertEqual(package.account_names(), ['pat'])
        renamed = self.noted('Kept in C:\\Users\\pat.STUDY\\notes, and before that in C:/Users/pat/notes.\n')
        with patch('getpass.getuser', return_value='pat'), \
                patch.object(Path, 'home', return_value=Path('C:/Users/pat.STUDY')):
            names = package.account_names()
            package.knowledge_archive(self.instance, renamed, self.root / 'renamed', 'odd', names)
        self.assertEqual(names, ['pat', 'pat.STUDY'])
        kept = package.archive_members(self.root / 'renamed' / 'odd-knowledge.tar.xz')['canon/questions/q0.md']
        self.assertTrue(kept.endswith(b'Kept in C:\\Users\\<account>\\notes, and before that in C:/Users/<account>/notes.\n'))

    def test_history_without_publications_keeps_undated_accounts_and_can_be_empty(self):
        rows = package.ledger({'canon/questions/q0.md': b'The initial proof settles the question.'})
        self.assertEqual([(row['event'], row['kind']) for row in rows], [(1, 'question')])
        self.assertNotIn('description', rows[0])
        self.assertEqual(rows[0]['record'], 'canon/questions/q0.md')
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.root = 'Small.root'
        run.sessions = finalize.Sessions(self.instance, run.work, parallel=1)
        package.write_json(run.work / 'history/archive.json', {'archive': 'demo.tar.xz'})
        package.write_json(run.work / 'history/ledger.json', package.ledger({}))
        with patch.object(package, 'archive_members', return_value={}), \
                patch.object(package, 'sha256_file', return_value='digest'), \
                patch.object(package, 'manifest_sha', return_value='digest'), patch.object(run, 'task') as task:
            run.history()
            task.assert_not_called()
        self.assertTrue((run.work / 'history/entries').is_dir())
        self.assertEqual(package.files_under(run.work / 'history/entries'), {})
        self.assertTrue((run.package / 'history/timeline.md').is_file())

    def test_independent_history_reader_gets_the_proof_version_at_publication_without_the_ledger(self):
        # A review of the original argument was published after a replacement under the same name.
        members = {name: json.dumps(value).encode() for name, value in {
            'knowledge/events/1.json': {'sequence': 1, 'kind': 'change', 'folder': 'changes/c1'},
            'knowledge/changes/c1/change.json': {'title': 'New proof', 'description': 'An induction.'},
            'knowledge/changes/c1/applied.json': {'added': [], 'replaced': ['Small.root']},
            'knowledge/changes/c1/assessment.json': {'findings': []},
            'knowledge/events/2.json': {'sequence': 2, 'kind': 'review', 'folder': 'reviews/v1'},
            'knowledge/reviews/v1/assessment.json': {'findings': [
                {'invalidates': ['Small.root'], 'proof_versions': {'Small.root': 0},
                 'reason': 'The earlier argument omits the base case.'}]},
        }.items()}
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.sessions = finalize.Sessions(self.instance, run.work, parallel=1)
        package.write_json(run.work / 'history/archive.json', {'archive': 'demo.tar.xz'})
        package.write_json(run.work / 'history/ledger.json', package.ledger(members))

        def task(kind, files, *args, **kwargs):
            if kind == 'history-write':
                rows = json.loads(files['ledger.json'])
                self.assertEqual(rows[1]['versions_at_publication'], {'Small.root': 1})
                return [dict(row, text=row['title'], list=[]) for row in rows]
            self.assertEqual(kind, 'history-read')
            self.assertNotIn('ledger.json', files)
            change, review = json.loads(files['entries.json'])
            self.assertEqual(review['by'], 'review')
            self.assertEqual(review['versions_at_publication'], {'Small.root': 1})
            self.assertNotIn('versions_at_publication', change)
            raise InterruptedError('captured reader inputs')

        with patch.object(package, 'archive_members', return_value=members), patch.object(run, 'task', side_effect=task), \
                self.assertRaisesRegex(InterruptedError, 'captured reader inputs'):
            run.history()

    def test_history_reports_the_answers_left_after_a_queued_review_and_a_merge(self):
        members = {}

        def publish(number, kind, key, **files):
            folder = f'{kind}s/{key}'
            event = {'id': key, 'sequence': number, 'folder': folder, 'kind': kind}
            members[f'knowledge/events/{key}.json'] = json.dumps(event).encode()
            for name, data in files.items():
                members[f'knowledge/{folder}/{name}.json'] = json.dumps(data).encode()

        applied = {'added': [], 'replaced': []}
        publish(1, 'change', 'c1', applied=applied,
                change={'resolutions': [{'id': 'a', 'question': 'qa'}, {'id': 'b', 'question': 'qb'}]},
                assessment={'resolutions': [{'proposal': 'a', 'resolved': True}, {'proposal': 'b', 'resolved': True},
                                            {'proposal': 'deferred', 'resolved': True}]})
        publish(2, 'organization', 'o2', applied=applied,
                organization={'title': 'One question', 'description': 'The two questions coincide.',
                              'merge_questions': [{'from': 'qa', 'into': 'qb'}]})
        publish(3, 'review', 'v3', assessment={'findings': [{'reopens': {'qa': ['c1/a']}}]})
        publish(4, 'change', 'c4', applied=applied, change={},
                assessment={'findings': [{'withdraws': ['c1/a', 'c1/b']}]})
        rows = package.ledger(members)
        self.assertEqual(rows[2]['resolution_effects'], {'qb': {'withdrawn': ['c1/a'], 'remaining': ['c1/b']}})
        self.assertEqual(rows[3]['resolution_effects'], {'qb': {'withdrawn': ['c1/b'], 'remaining': []}})
        publish(5, 'review', 'v5', assessment={'findings': [{'withdraws': ['c1/a']}]})
        self.assertEqual(package.ledger(members)[-1]['resolution_effects'], {})
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.sessions = finalize.Sessions(self.instance, run.work, parallel=1)
        package.write_json(run.work / 'history/archive.json', {'archive': 'demo.tar.xz'})
        package.write_json(run.work / 'history/ledger.json', rows)
        seen = []

        def task(kind, files, *args, **kwargs):
            writing = kind == 'history-write'
            group = json.loads(files['ledger.json' if writing else 'entries.json'])
            if group[0]['event'] == 3:
                seen.append(kind)
                self.assertNotIn('archive/knowledge/organizations/o2/organization.json', files)
                self.assertEqual([item['resolution_effects'] for item in group],
                                 [item['resolution_effects'] for item in rows[2:]])
                if not writing:
                    raise InterruptedError('captured reader inputs')
            if writing:
                return [dict(row, text='An event.', list=[]) for row in group]
            return None

        with patch.object(package, 'HISTORY_BATCH', 2), patch.object(package, 'archive_members', return_value=members), \
                patch.object(run, 'task', side_effect=task), self.assertRaisesRegex(InterruptedError, 'captured reader'):
            run.history()
        self.assertCountEqual(seen, ['history-write', 'history-read'])

    def test_the_ledger_points_into_the_archive_and_the_timeline_has_a_heading_for_each_of_its_lines(self):
        # The ledger is made from the members of the archive. This archive is of the research as its last commit
        # has it, and it is made under an account whose name stands in none of its files.
        package.knowledge_archive(self.instance, package.head_commit(self.instance), self.root / 'knowledge', 'odd',
                                  ['nobody-of-this-name'])
        members = package.archive_members(self.root / 'knowledge' / 'odd-knowledge.tar.xz')
        rows = package.ledger({path: data for path, data in members.items()
                               if path.startswith(('knowledge/', 'canon/approaches/', 'canon/questions/'))})
        self.assertEqual([(row['event'], row['kind']) for row in rows],
                         [(1, 'change'), (2, 'organization'), (3, 'question')])
        self.assertEqual(rows[0]['title'], 'A contribution')
        self.assertEqual(rows[0]['review'], 'Useful work.')
        self.assertEqual(rows[0]['contribution'], 'Closed what it took on.')
        self.assertIn('Small.sq_step', rows[0]['elements'])
        self.assertTrue(all(row['record'] in members for row in rows))
        self.assertEqual(rows[2]['record'], 'canon/questions/q0.md')
        pointed = package.event_members(rows, members)
        self.assertEqual(pointed[rows[2]['event']], ['canon/questions/q0.md'])
        beside = pointed[rows[0]['event']]
        self.assertIn(rows[0]['record'], beside)
        self.assertTrue(all(name.startswith(rows[0]['record'].rsplit('/', 1)[0] + '/') for name in beside))
        self.assertEqual(rows[0]['by'], 'attempt')  # the kind of session whose work the publication carries
        self.assertEqual([row['by'] for row in rows[1:]], ['organizer', ''])
        # What was tried on a statement stands under the canon's approaches, in the folder that follows the
        # statement's name, whether or not the statement was settled later. Such an entry is a line with its title
        # and that statement, after the line of the publication. What the canon's history holds is no line.
        published = {'knowledge/events/1.json': json.dumps({'sequence': 1, 'kind': 'questions',
                                                            'folder': 'questions/e1'}).encode('utf-8')}
        _, *tried = package.ledger({**published, 'canon/approaches/Small/root/by-induction.md':
                                    b'---\ntitle: Induction on n\n---\n## Idea\n\nInduct.\n',
                                    'canon/history/Small/root/000001-record.md': b'An earlier record.\n'})
        self.assertNotIn('description', tried[0])
        self.assertEqual([(row['kind'], row['title'], row['elements'], row['record']) for row in tried],
                         [('approach', 'Induction on n', ['Small.root'], 'canon/approaches/Small/root/by-induction.md')])
        _, *open_ = package.ledger({**published, 'canon/approaches/Small/sq_step/by-cases.md':
                                    b'---\ntitle: Cases on n\n---\n## Idea\n\nSplit.\n'})
        self.assertEqual([(row['kind'], row['title'], row['elements'], row['record']) for row in open_],
                         [('approach', 'Cases on n', ['Small.sq_step'], 'canon/approaches/Small/sq_step/by-cases.md')])
        # A change proposes questions and says which questions it resolves, and review judges each proposal and each
        # resolution. A question that review did not admit was not placed, and a resolution that review did not
        # accept resolved nothing, so the line of the change names neither. A finding of the same review can reopen
        # a question that was resolved before, and the line names that question.
        judged = package.ledger({name: json.dumps(value).encode('utf-8') for name, value in {
            'knowledge/events/1.json': {'sequence': 1, 'kind': 'change', 'folder': 'changes/c1', 'at': 129600},
            'knowledge/changes/c1/applied.json': {'added': ['Small.a'], 'replaced': []},
            'knowledge/changes/c1/change.json': {'questions': [{'id': 'q4', 'statement': 'Is the bound attained?'},
                                                               {'id': 'q5', 'statement': 'Does it hold for sets?'}],
                                                 'resolutions': [{'id': 'r1', 'question': 'q1'},
                                                                 {'id': 'r2', 'question': 'q2'}]},
            'knowledge/changes/c1/assessment.json': {'questions': [{'proposal': 'q4', 'verdict': 'admitted'},
                                                                   {'proposal': 'q5', 'verdict': 'revise'}],
                                                     'resolutions': [{'proposal': 'r1', 'resolved': True},
                                                                     {'proposal': 'r2', 'resolved': False}],
                                                     'findings': [{'concerns': [], 'status': 'confirmed',
                                                                   'reason': 'Its answer leaves a case out.',
                                                                   'withdraws': ['c/q0']}]},
            # The other three kinds of publication: a comprehensive review, an organization, questions of the operator.
            'knowledge/events/2.json': {'sequence': 2, 'kind': 'review', 'folder': 'reviews/v1'},
            'knowledge/reviews/v1/assessment.json': {'findings': [
                {'reason': 'The induction skips a case.', 'invalidates': ['Small.b'], 'validates': ['Small.a'],
                 'proof_versions': {'Small.a': 1, 'Small.b': 0}, 'withdraws': ['c/q1']}]},
            'knowledge/events/3.json': {'sequence': 3, 'kind': 'organization', 'folder': 'organizations/o1'},
            'knowledge/organizations/o1/organization.json': {
                'title': 'Two bounds are one', 'description': 'The batch showed it.',
                'merge_questions': [{'from': 'q2', 'into': 'q1'}]},
            'knowledge/organizations/o1/applied.json': {'added': ['Small.joined']},
            'knowledge/events/4.json': {'sequence': 4, 'kind': 'questions', 'folder': 'questions/e1'},
            'knowledge/questions/e1/questions.json': {'reason': 'The user asked.',
                                                      'questions': [{'id': 'q3', 'statement': 'Is it sharp?'}]},
            # Descriptions of modules and folders that the operator published. The event has the kind of an
            # organization and says that it comes from the operator; its own record is descriptions.json.
            'knowledge/events/5.json': {'sequence': 5, 'kind': 'organization', 'folder': 'descriptions/d1',
                                        'source': 'operator'},
            'knowledge/descriptions/d1/descriptions.json': {'source': 'operator', 'reason': 'The canon as it stood.',
                                                            'revision': 4, 'modules': ['Small.Defs'], 'folders': [],
                                                            'skipped': []},
            'knowledge/descriptions/d1/organization.json': {'batch': [], 'merge_questions': []},
            'knowledge/descriptions/d1/applied.json': {'added': [], 'replaced': [], 'records': [], 'retired': []},
        }.items()})
        self.assertEqual(judged[0]['questions'], ['proposed q4: Is the bound attained?', 'resolves q1', 'withdraws c/q0'])
        # The line of a publication carries the day of its event in UTC, and its heading in the timeline has that
        # day between the number and the kind. An event that gives no time has no day.
        self.assertEqual((judged[0]['date'], judged[1]['date']), ('1970-01-02', ''))
        self.assertIn('### 1 · 1970-01-02 · change\n\nA change resolved a question.\n',
                      package.timeline([{**judged[0], 'text': 'A change resolved a question.'}], 'Small.root'))
        # Each is a line with the kind of session it comes from, its elements, its questions and its record.
        self.assertEqual([(row['kind'], row['by'], row['title'], row['elements'], row['questions'], row['record'])
                          for row in judged[1:]],
                         [('review', 'review', 'A comprehensive review', ['Small.a', 'Small.b'], ['withdraws c/q1'],
                           'knowledge/reviews/v1/assessment.json'),
                          ('organization', 'organizer', 'Two bounds are one', ['Small.joined'],
                           ['merges q2 into q1'],
                           'knowledge/organizations/o1/organization.json'),
                          ('questions', 'operator', 'Questions placed by the operator', [], ['q3: Is it sharp?'],
                           'knowledge/questions/e1/questions.json'),
                          ('descriptions', 'operator', 'Descriptions of modules and folders published by the operator',
                           [], [], 'knowledge/descriptions/d1/descriptions.json')])
        self.assertEqual((judged[1]['review'], judged[3]['description'], judged[4]['description']),
                         ('The induction skips a case.', 'The user asked.', 'The canon as it stood.'))
        self.assertEqual(judged[1]['versions_at_publication'], {'Small.a': 1, 'Small.b': 0})
        pointed = package.event_members(judged, [
            'knowledge/organizations/o1/organization.json', 'knowledge/organizations/o1/applied.json',
            'knowledge/organizations/o1/details/note.md', 'knowledge/organizations/o10/organization.json',
            'knowledge/questions/e1/questions.json', 'knowledge/descriptions/d1/descriptions.json',
            'knowledge/descriptions/d1/applied.json'])
        self.assertCountEqual(pointed[judged[2]['event']], [
            'knowledge/organizations/o1/organization.json', 'knowledge/organizations/o1/applied.json',
            'knowledge/organizations/o1/details/note.md'])
        self.assertEqual(pointed[judged[4]['event']], ['knowledge/descriptions/d1/descriptions.json',
                                                     'knowledge/descriptions/d1/applied.json'])
        self.assertIn('### 5 \u00b7 descriptions of modules and folders published by the operator\n\nThe operator '
                      'described the modules.\n',
                      package.timeline([{**judged[4], 'text': 'The operator described the modules.'}], 'Small.root'))
        listed = [{'group': 'Steps', 'items': ['`Small.sq_step`:  the step of the square']},
                  {'group': '', 'items': ['`Small.twice`: doubling']}]
        text = package.timeline([{**rows[0], 'text': 'A change   gave the root its proof.', 'list': listed},
                                 {**rows[2], 'text': 'The question was understood.'},
                                 {**tried[0], 'text': 'Induction was tried first.'}], 'Small.root')
        # One heading for each entry: a publication by its number, date and kind; then the text, the list, the record.
        head = ' \u00b7 '.join(part for part in (str(rows[0]['event']), rows[0]['date'], 'change') if part)
        self.assertIn('### ' + head + '\n\nA change gave the root its proof.\n\n'
                      '- **Steps**\n  - `Small.sq_step`: the step of the square\n- `Small.twice`: doubling\n\n'
                      f"Record: `{rows[0]['record']}`\n", text)
        self.assertIn('### Question `q0`\n\nThe question was understood.\n\nRecord: `canon/questions/q0.md`\n', text)
        # An entry beyond the form is refused: too long a text, too long an item, a list that is no list of groups.
        self.assertEqual(package.entry_problems(1, 'Short.', listed), [])
        self.assertIn('121 words', package.entry_problems(1, 'word ' * 121, [])[0])
        self.assertIn('has 1 item of more than 30 words',
                      package.entry_problems(1, 'Short.', [{'group': '', 'items': ['w ' * 31]}])[0])
        self.assertIn('array of groups', package.entry_problems(1, 'Short.', ['an item'])[0])
        # What was tried on a statement stands under the statement and the title of the approach, between the
        # publications and the questions.
        self.assertIn('### `Small.root`: Induction on n\n\nInduction was tried first.\n\n'
                      'Record: `canon/approaches/Small/root/by-induction.md`\n', text)
        self.assertLess(text.index('## Publications'), text.index('## Approaches to individual statements'))
        self.assertLess(text.index('## Approaches to individual statements'),
                        text.index('## What the researchers learned about each question'))

    def test_a_name_is_replaced_in_each_way_a_file_writes_it_and_a_file_that_is_no_text_keeps_its_length(self):
        import pickle
        # The account `quill` has a home folder with a long name, for which Windows keeps a short one. A program of
        # the machine that names no encoding writes a text in the code page 949.
        quill = {'name': 'quill', 'home': 'C:\\Users\\Quill Example', 'short': 'C:\\Users\\QUILLE~1',
                 'encodings': ['cp949']}
        with patch('package.machine_account', return_value=quill):
            names = package.account_names()
            named = package.account_pattern(names)
        self.assertEqual(names, ['quill', 'Quill Example'])
        replaced = lambda text, pattern: package.without_account(text.encode('utf-8'), pattern)[0].decode('utf-8')
        for text, wanted in (
                # Windows reads a path in any case of its letters.
                ('c:\\users\\QUILL EXAMPLE\\work', 'c:\\users\\<account>\\work'),
                ('C:/USERS/Quill/work', 'C:/USERS/<account>/work'),
                # The short name that Windows keeps for the folder, as the variable TEMP gives it. The short name of
                # another folder is another name.
                ('C:\\Users\\QUILLE~1\\AppData\\Local\\Temp', 'C:\\Users\\<account>\\AppData\\Local\\Temp'),
                ('c:\\users\\quille~1\\x and C:\\Users\\QUILLE~2\\x', 'c:\\users\\<account>\\x and C:\\Users\\QUILLE~2\\x'),
                # A `file:` URL writes the space of the name as `%20`.
                ('file:///C:/Users/Quill%20Example/notes.txt', 'file:///C:/Users/<account>/notes.txt'),
                # A JSON string that holds a JSON string has each backslash of the path four times.
                (json.dumps(json.dumps('C:\\Users\\quill\\a')), json.dumps(json.dumps('C:\\Users\\<account>\\a'))),
                # `home` holds home folders in lower case alone, and a name is no name as a word by itself.
                ('$HOME/quill and /Home/quill, run by quill on QUILLE~1',
                 '$HOME/quill and /Home/quill, run by quill on QUILLE~1')):
            self.assertEqual(replaced(text, named), wanted)
        # A home folder that lies neither under `Users` nor under `home` is known by its own path. A folder on the
        # way to it can have a short name as well, and the path counts under either name of that folder. The short
        # name of another folder in the same place is another path.
        afar = {'name': 'quill', 'home': 'D:\\Home Folders\\quill', 'short': 'D:\\HOMEFO~1\\quill', 'encodings': []}
        with patch('package.machine_account', return_value=afar):
            apart = package.account_pattern(package.account_names())
        self.assertEqual(
            package.without_account(b'D:\\Home Folders\\quill\\a, d:/homefo~1/quill/b, D:\\HOMEFO~2\\quill\\c', apart)[0],
            b'D:\\Home Folders\\<account>\\a, d:/homefo~1/<account>/b, D:\\HOMEFO~2\\quill\\c')
        # A name outside ASCII. A JSON file that is written in ASCII gives each character as an escape, with digits
        # in either case, and so does what Python prints where its output cannot hold the name. The backslash of
        # the escape follows those of the separator, and the file must still be JSON when the name is gone.
        name = '\ud64d\uae38\ub3d9'
        with patch('package.machine_account', return_value={'name': name, 'home': 'C:\\Users\\' + name, 'short': None,
                                                              'encodings': ['cp949']}):
            escaped = package.account_pattern(package.account_names())
        path, gone = 'C:\\Users\\' + name + '\\a.txt', 'C:\\Users\\<account>\\a.txt'
        printed = path.encode('ascii', 'backslashreplace').decode('ascii')
        self.assertEqual(json.dumps(path), '"C:\\\\Users\\\\\\ud64d\\uae38\\ub3d9\\\\a.txt"')
        self.assertEqual(printed, 'C:\\Users\\\\ud64d\\uae38\\ub3d9\\a.txt')
        self.assertEqual(json.loads(replaced(json.dumps(path), escaped)), gone)
        self.assertEqual(json.loads(replaced(json.dumps(path).replace('\\ud64d', '\\uD64D'), escaped)), gone)
        self.assertEqual(json.loads(json.loads(replaced(json.dumps(json.dumps(path)), escaped))), gone)
        self.assertEqual(replaced(printed, escaped), gone)
        self.assertEqual(json.loads(replaced(json.dumps(printed), escaped)), gone)
        self.assertEqual(replaced('file:///C:/Users/%ED%99%8D%ea%b8%b8%EB%8F%99/a.txt', escaped),
                         'file:///C:/Users/<account>/a.txt')
        # The same path in the code page of the machine is no UTF-8 text, and such a file keeps its length.
        changed, as_text = package.without_account(('Result in ' + path + '\n').encode('cp949'), escaped)
        self.assertEqual((as_text, changed.decode('cp949')), (False, 'Result in C:\\Users\\******\\a.txt\n'))
        # A file that holds a NUL byte is no text either, although its bytes are UTF-8, as those of a tar file of
        # texts are. Such a file says where each of its parts begins, so it keeps its length in the same way.
        self.assertEqual(package.without_account(b'notes.txt\x00C:\\Users\\quill\\work\x00', named),
                         (b'notes.txt\x00C:\\Users\\*****\\work\x00', False))
        # A bytes pattern ignores the case of ASCII letters alone, so a letter outside ASCII is looked for in both
        # cases. A name comes composed or decomposed, and Python prints a character below U+0100 as `\xXX`.
        with patch('package.machine_account', return_value={'name': 'Zo\u00eb', 'home': '/home/Zo\u00eb', 'short': None,
                                                              'encodings': []}):
            accented = package.account_pattern(package.account_names())
        self.assertEqual(replaced('/home/ZO\u00cb/x, /home/zoe\u0308/x, /home/Zo\\xeb/x, /home/Zoey/x', accented),
                         '/home/<account>/x, /home/<account>/x, /home/<account>/x, /home/Zoey/x')
        # One commit of the research with such paths in a JSON file, in a text that Windows PowerShell wrote, which
        # is UTF-16, and in a pickle, which states the length of each text it holds.
        folder = self.instance / 'canon' / 'evidence' / 'run'
        folder.mkdir(parents=True)
        pickled = pickle.dumps({'script': 'C:\\Users\\Quill Example\\run.py', 'temp': 'C:\\Users\\QUILLE~1\\AppData'},
                               protocol=4)
        wide = b'\xff\xfe' + 'Line one.\nRan in c:\\users\\quill\\work.\n'.encode('utf-16-le')
        (folder / 'state.pkl').write_bytes(pickled)
        (folder / 'log.txt').write_bytes(wide)
        (folder / 'notes.md').write_bytes(b'Nothing of the machine.\n')
        (folder / 'paths.json').write_bytes(json.dumps({'cwd': 'C:\\Users\\Quill Example'}).encode('utf-8'))
        git(self.instance, '-c', 'core.autocrlf=false', 'add', '-f', '--', 'canon/evidence/run')
        git(self.instance, '-c', 'core.autocrlf=false', 'commit', '-m', 'the evidence of a run', '--', 'canon/evidence/run')
        with patch('package.machine_account', return_value=quill):
            info = package.knowledge_archive(self.instance, package.head_commit(self.instance), self.root / 'forms',
                                             'odd', names)
        members = package.archive_members(self.root / 'forms' / 'odd-knowledge.tar.xz')
        kept = members['canon/evidence/run/state.pkl']
        self.assertEqual(len(kept), len(pickled))
        self.assertEqual(pickle.loads(kept), {'script': 'C:\\Users\\*************\\run.py',
                                              'temp': 'C:\\Users\\********\\AppData'})
        self.assertEqual(members['canon/evidence/run/log.txt'],
                         b'\xff\xfe' + 'Line one.\nRan in c:\\users\\<account>\\work.\n'.encode('utf-16-le'))
        self.assertEqual(json.loads(members['canon/evidence/run/paths.json']), {'cwd': 'C:\\Users\\<account>'})
        self.assertEqual(members['canon/evidence/run/notes.md'], b'Nothing of the machine.\n')
        self.assertEqual(info['touched'], 3)
        manifest = (self.root / 'forms' / 'MANIFEST.md').read_text(encoding='utf-8')
        self.assertIn('In UTF-8 and recognized UTF-16 text it replaced the name with `<account>`. In other files it '
                      'replaced each byte of the name with an asterisk to preserve the length of the data. '
                      'The last section lists the 3 files affected.', manifest)
        self.assertTrue(manifest.endswith(
            'before relying on a recorded hash.\n\n- `canon/evidence/run/log.txt`\n- `canon/evidence/run/paths.json`\n'
            '- `canon/evidence/run/state.pkl` (each byte of the name replaced with an asterisk)\n'))
        # The final check looks for the names as the archive does. It finds none in a member of this archive, and in
        # the bytes of the commit it says where: the line of a text, the offset of the byte in any other file.
        self.assertEqual({package.account_place(data, named) for data in members.values()}, {None})
        self.assertEqual(package.account_place(wide, named), 'in line 2')
        self.assertEqual(package.account_place(pickled, named), 'at byte offset ' + str(pickled.index(b'C:')))
        # The list of the files that hold a name as a word by itself reads the text of the UTF-16 file as well.
        self.assertIn('odd-knowledge.tar.xz, member canon/evidence/run/log.txt',
                      package.account_words(self.root / 'forms', ['Ran']))

    def test_the_system_is_asked_for_the_home_folder_and_for_the_short_name_that_windows_keeps_for_it(self):
        # Every other test of the names of an account gives the program an account in the place of the system's
        # answer, or asserts nothing of that answer. This one asks the system, as a run does. On Windows the short
        # form of the home folder is a path of that folder: with its short names where Windows keeps some, and the
        # path itself where it keeps none. Each encoding is one that Python knows, since a name is not looked for
        # in an encoding that Python does not know (package.written).
        account = package.machine_account()
        home = Path.home()
        self.assertEqual(account['home'], str(home))
        if sys.platform == 'win32' and home.is_dir():
            self.assertTrue(Path(account['short']).samefile(home), account['short'])
        else:
            self.assertIsNone(account['short'])
        self.assertTrue(account['encodings'])
        self.assertEqual(['a'.encode(encoding) for encoding in account['encodings']], [b'a'] * len(account['encodings']))

    def test_a_working_tree_that_differs_from_the_commit_does_not_reach_the_archive(self):
        commit = package.head_commit(self.instance)
        path = self.instance / 'canon' / 'questions' / 'q0.md'
        committed = path.read_bytes()
        path.write_bytes(b'Changed after the commit.\r\n')
        package.knowledge_archive(self.instance, commit, self.root / 'knowledge', 'odd', ['nobody-of-this-name'])
        members = package.archive_members(self.root / 'knowledge' / 'odd-knowledge.tar.xz')
        self.assertEqual(members['canon/questions/q0.md'], committed)
        # Git ends with an error for a commit that the repository does not have, and writes no archive. The reader
        # of Git's output passes that on in Git's words, where it would otherwise have read an archive of no files.
        with self.assertRaisesRegex(canon.CanonError, '^Git: '):
            package.export_commit(self.instance, 'f' * 40, ['canon'], self.root / 'absent')
        self.assertFalse((self.root / 'absent').exists())

    def test_a_short_archive_is_an_error_even_when_git_exits_successfully(self):
        import io
        import tarfile

        member = tarfile.TarInfo('knowledge/events/1.json')
        member.size = 10
        with patch.object(package.subprocess, 'Popen') as launch:
            process = launch.return_value
            process.stdout = io.BytesIO(member.tobuf() + b'{')
            process.stderr = io.BytesIO()
            process.wait.return_value = 0
            with self.assertRaisesRegex(canon.CanonError, 'Could not read the Git archive'):
                list(package.git_members(self.instance, 'HEAD', ['knowledge']))
            process.wait.assert_called_once_with()

    def test_a_text_file_that_git_holds_with_windows_line_endings_is_read_with_line_feeds_alone(self):
        # `init` copies the operator's files into the instance as they are, and where Git converts no line ending the
        # first commit holds them so: here a definition module with Windows line endings. The run writes every file
        # with line feeds alone and compares a definition module with the file of the first commit by its bytes, so
        # it reads such a file without its carriage returns. The archive is the research's own bytes and keeps them.
        stored = DEFS.replace('\n', '\r\n').encode('utf-8')
        (self.instance / 'canon' / 'lean' / 'Small' / 'Defs.lean').write_bytes(stored)
        git(self.instance, '-c', 'core.autocrlf=false', 'commit', '-m', 'Windows line endings', '--',
            'canon/lean/Small/Defs.lean')
        commit = package.head_commit(self.instance)
        package.export_commit(self.instance, commit, ['canon/lean'], self.root / 'read', 'canon/')
        self.assertEqual((self.root / 'read' / 'lean' / 'Small' / 'Defs.lean').read_bytes(), DEFS.encode('utf-8'))
        package.knowledge_archive(self.instance, commit, self.root / 'knowledge', 'odd', ['nobody-of-this-name'])
        members = package.archive_members(self.root / 'knowledge' / 'odd-knowledge.tar.xz')
        self.assertEqual(members['canon/lean/Small/Defs.lean'], stored)

    def test_a_member_that_is_one_compressed_stream_has_the_name_replaced_in_the_content_it_unpacks_to(self):
        import bz2
        import gzip
        import lzma
        # The research kept the log of a run compressed, once in each of the three forms that the archive unpacks: a
        # text that holds a path of the home folder of the account `pat`, and that name as a word by itself. Beside
        # them stand a stream that holds no such path, and a file that begins as a gzip stream and breaks off before
        # its end. That one was written without compression, so the path stands in its bytes as it stands in the text.
        # The last file is the gzip stream of the text twice, one after the other, as a log is to which a later run
        # was added: a file of two streams, and not the one stream that the archive unpacks.
        text = b'Step done.\n' * 9 + b'Ran in /home/pat/work, by pat.\n'
        streams = {'log.gz': gzip.compress(text), 'log.bz2': bz2.compress(text), 'log.xz': lzma.compress(text)}
        clean, cut = gzip.compress(b'Nothing of the machine.\n'), gzip.compress(text, compresslevel=0)[:-8]
        twice = streams['log.gz'] * 2
        folder = self.instance / 'canon' / 'evidence' / 'run'
        folder.mkdir(parents=True)
        for name, data in {**streams, 'clean.gz': clean, 'cut.gz': cut, 'twice.gz': twice}.items():
            (folder / name).write_bytes(data)
        git(self.instance, '-c', 'core.autocrlf=false', 'add', '-f', '--', 'canon/evidence/run')
        git(self.instance, '-c', 'core.autocrlf=false', 'commit', '-m', 'the logs of a run', '--', 'canon/evidence/run')
        commit = package.head_commit(self.instance)
        info = package.knowledge_archive(self.instance, commit, self.root / 'packed', 'odd', ['pat'])
        run = 'canon/evidence/run/'
        members = package.archive_members(self.root / 'packed' / 'odd-knowledge.tar.xz', lambda name: name.startswith(run))
        # Each of the three is still one stream of its form, and it unpacks to the text with the name replaced in
        # the path.
        replaced = text.replace(b'/home/pat/', b'/home/<account>/')
        unpack = {'log.gz': gzip.decompress, 'log.bz2': bz2.decompress,
                  'log.xz': functools.partial(lzma.decompress, format=lzma.FORMAT_XZ)}
        self.assertEqual({name: unpack[name](members[run + name]) for name in streams}, dict.fromkeys(streams, replaced))
        # A stream whose content holds no such path is in the archive with the bytes of the commit. The file that
        # does not unpack is read by its bytes, as any file that is no text: asterisks stand for the name.
        self.assertEqual(members[run + 'clean.gz'], clean)
        self.assertEqual(members[run + 'cut.gz'], cut.replace(b'/home/pat/', b'/home/***/'))
        # The file of two streams is read by its bytes as well. Both streams are compressed, so the name stands in
        # neither, and the file is in the archive as the commit has it. Unpacked as one stream, it would be packed
        # again as the content of its first stream alone, and what the second holds would be gone from the archive.
        self.assertEqual(members[run + 'twice.gz'], twice)
        self.assertEqual(info['touched'], 4)
        # The manifest says that such files were compressed again, and names each among the changed files.
        manifest = (self.root / 'packed' / 'MANIFEST.md').read_text(encoding='utf-8')
        self.assertIn('For a single gzip, bz2 or xz stream, the program masked names in the decompressed data '
                      'and compressed the result again in the same format. '
                      'The last section lists the 4 files affected.', manifest)
        self.assertIn('For a file consisting of a single gzip, bz2 or xz stream, it also covered the decompressed '
                      'contents. It did not unpack other formats, concatenated streams or further layers of compression.',
                      manifest)
        again = ' (recompressed after masking the name)'
        self.assertTrue(manifest.endswith(
            f'before relying on a recorded hash.\n\n- `{run}cut.gz` (each byte of the name replaced with an asterisk)\n'
            + ''.join(f'- `{run}{name}`{again}\n' for name in sorted(streams))), manifest)
        # The same commit gives the same archive, also where members were compressed again: the gzip stream is
        # written with the time 0, which is the field after the first four bytes of its header.
        second = package.knowledge_archive(self.instance, commit, self.root / 'second', 'odd', ['pat'])
        self.assertEqual((second['sha256'], members[run + 'log.gz'][4:8]), (info['sha256'], bytes(4)))
        # The final check reads a file as the archive does. In the bytes of the commit it finds the name inside the
        # content of each of the three streams, and says that the place is one of that content; in the file that
        # does not unpack it finds the name in the bytes. In the members of the archive it finds none.
        named = package.account_pattern(['pat'])
        self.assertEqual({name: package.account_place(data, named) for name, data in streams.items()},
                         dict.fromkeys(streams, 'in line 10 in the decompressed file'))
        self.assertEqual((package.account_place(clean, named), package.account_place(cut, named)),
                         (None, 'at byte offset ' + str(cut.index(b'home'))))
        self.assertEqual({package.account_place(data, named) for data in members.values()}, {None})
        # The list of the files that hold the name as a word by itself reads such a member unpacked as well.
        words = package.account_words(self.root / 'packed', ['pat'])
        self.assertLessEqual({f'odd-knowledge.tar.xz, member {run}{name}' for name in streams}, set(words))
        self.assertNotIn(f'odd-knowledge.tar.xz, member {run}clean.gz', words)


class DocumentTests(FinalizeCase):
    def packed(self):
        """A small package with every kind of file the final check reads."""
        folder = self.root / 'package'
        for relative, text in (('lean/Small/Defs.lean', DEFS), ('lean/lakefile.toml', 'name = "x"\n'),
                               # A record has formulas between dollar signs and names of elements between backticks.
                               # A bracket before a parenthesis there is mathematics or code, and no link.
                               ('records/Small/root.md', 'The coefficient $[X^n](fg)$, displayed\n$$[X^n](gf),$$\n'
                                                         'and `coeff[n](fg)`.\n'),
                               ('history/timeline.md', '# History\n'),
                               ('README.md', '# Title\n\n[the timeline](history/timeline.md) and [a site](https://example.org/a)\n'),
                               ('dependency-map/dependency_map.html', '<a href="dependency_map.svg">map</a>\n'),
                               ('dependency-map/dependency_map.svg', '<svg/>\n')):
            (folder / relative).parent.mkdir(parents=True, exist_ok=True)
            (folder / relative).write_text(text, encoding='utf-8', newline='\n')
        # The research wrote a path of a home folder into a text of its canon, and the archive is made under another account.
        package.knowledge_archive(self.instance, self.noted('Computed in /home/pat/work.\n'), folder / 'knowledge', 'odd',
                                  ['no-such-account'])
        freeze = package.freeze_hashes(folder)
        (folder / 'MANIFEST.sha256').write_text(package.manifest_text(folder), encoding='utf-8', newline='\n')
        return folder, freeze

    def test_local_links_use_the_decoded_file_name(self):
        folder = self.root / 'links'
        path = folder / 'records' / (canon.name_path('Lib.Aux') + '.md')
        package.write_text(path, 'A record.')
        package.write_text(folder / 'a%20b.md', 'A different file.')
        links = ('[record](records/Lib/Aux%25.md#proof) <a href="a%2520b.md">file</a> '
                 '[missing](a%20b.md) [outside](%2E%2E/README.md)')
        self.assertEqual(package.unresolved_links(links, folder, folder), ['a%20b.md', '%2E%2E/README.md'])

    def test_a_package_that_stands_alone_passes_and_each_fault_is_found(self):
        folder, freeze = self.packed()
        work = self.root / 'work-folder'
        # The check is given an account whose home folder is no path of this test. Asked of the machine, the account
        # of a user `pat` would make `C:\Users\pat` below the home folder itself, which is found from the drive on.
        nobody = {'name': 'nobody', 'home': '/srv/nobody', 'short': None, 'encodings': []}

        def check(*names):
            with patch('package.machine_account', return_value=nobody):
                return package.standalone_problems(folder, work, list(names) or ['no-such-account'], freeze)

        self.assertEqual(check(), [])

        def faulty(relative, text, wanted, names=(), manifest=True):
            path = folder / relative
            before = path.read_bytes() if path.exists() else None
            path.write_text(text, encoding='utf-8', newline='\n')
            listing = (folder / 'MANIFEST.sha256').read_bytes()
            if manifest:
                (folder / 'MANIFEST.sha256').write_text(package.manifest_text(folder), encoding='utf-8', newline='\n')
            problems = check(*names)
            self.assertTrue(any(wanted in problem for problem in problems), (wanted, problems))
            path.write_bytes(before) if before is not None else path.unlink()
            (folder / 'MANIFEST.sha256').write_bytes(listing)
            self.assertEqual(check(), [])
            return problems

        # A link that stands between two formulas is a link.
        faulty('README.md', 'For $n$, see [the notes](history/absent.md) on $s(n)$.\n',
               'README.md: the link history/absent.md does not resolve')
        faulty('README.md', '[out](../outside.md)\n', 'the link ../outside.md does not resolve inside the package')
        faulty('dependency-map/dependency_map.html', '<img src="missing.svg">\n', 'the link missing.svg')
        faulty('history/timeline.md', 'Computed in C:\\Users\\pat\\work.\n',
               'history/timeline.md holds the local account name or home folder name in a home-directory path',
               names=['pat'])
        # The name of the home folder is looked for as the account name is, where the two differ.
        faulty('history/timeline.md', 'Computed in C:\\Users\\quill\\work.\n',
               'history/timeline.md holds the local account name or home folder name in a home-directory path',
               names=['pat', 'quill'])
        # The path is found in another case of its letters, as the archive finds it, and the problem says in which
        # line it stands.
        faulty('history/timeline.md', '# History\n\nComputed in c:\\users\\PAT\\work.\n',
               'history/timeline.md holds the local account name or home folder name in a home-directory path, '
               'in line 3', names=['pat'])
        # The name as a word by itself is no fault: `oddSum` is a definition of the library. The files that hold it so
        # are found for the report of the run, a member of the archive after the archive.
        self.assertEqual(check('oddSum'), [])
        words = package.account_words(folder, ['oddSum'])
        self.assertLessEqual({'lean/Small/Defs.lean', 'knowledge/odd-knowledge.tar.xz, member canon/lean/Small/Defs.lean'},
                             set(words))
        self.assertNotIn('README.md', words)
        # A word of which the name is only a part is not the name: the manifest of the archive says "machine".
        self.assertEqual(package.account_words(folder, ['achin']), [])
        # Each of the names is looked for: the second one here is the word that the files above hold.
        self.assertEqual(package.account_words(folder, ['achin', 'oddSum']), words)
        # The archive is read by its members and not by its packed bytes, in which a name can stand only by chance.
        # Those bytes begin with the signature of the format, which holds `7zXZ`, and no member has that word.
        self.assertEqual(package.account_words(folder, ['7zXZ']), [])
        # In a document a colon before a backslash is a formula, so a drive path is found there by its form with a slash.
        # The problem gives the line, and the path with what follows it on that line, however long that is.
        deep = 'C:/Users/someone/' + 'folder/' * 8 + 'lean, where the log is.'
        faulty('README.md', '# Title\n\nBuilt in ' + deep + '\n', f'README.md holds a drive path in line 3: {deep!r}')
        faulty('lean/lakefile.toml', "path = 'C:\\Users\\someone\\lean'\n", 'lean/lakefile.toml holds a drive path')
        faulty('lean/lakefile.toml', f'path = "{work.as_posix()}/stage"\n', "holds the work folder's path")
        # The work folder's path is found in a document in the form in which the system writes it. On Windows that
        # form has backslashes, which the search for a drive path passes over in a document.
        faulty('README.md', f'Made in {work.resolve()}.\n', "README.md holds the work folder's path")
        faulty('lean/Small/Defs.lean', DEFS + '-- changed after the freeze\n',
               'lean/ differs from the frozen version: lean/Small/Defs.lean')
        faulty('records/Small/new.md', 'A record added after the freeze.\n', 'records/ differs from the frozen version')
        faulty('history/timeline.md', '# Another history\n',
               'The checksum for history/timeline.md differs from the one in MANIFEST.sha256', manifest=False)
        faulty('history/unlisted.md', 'x\n', 'MANIFEST.sha256 has no line for history/unlisted.md', manifest=False)
        faulty('history/timeline.md', '# The history\r\n\r\nOne entry.\r\n', 'history/timeline.md has line endings other than LF')
        # The manifest is held against the package from both sides: a line for a file that the package does not have
        # is a fault as well. Every other line of this manifest holds, so the check reports that line alone.
        listing = (folder / 'MANIFEST.sha256').read_bytes()
        (folder / 'MANIFEST.sha256').write_bytes(listing + b'0' * 64 + b'  history/gone.md\n')
        self.assertEqual(check(), ['MANIFEST.sha256 lists history/gone.md, which the package does not have'])
        (folder / 'MANIFEST.sha256').write_bytes(b'0' * 64 + b'  README.md\n' + listing)
        self.assertEqual(check(), ['The checksum for README.md differs from the one in MANIFEST.sha256'])
        (folder / 'MANIFEST.sha256').write_bytes(listing)
        # A file that is no text, as the typeset paper is, is not read for its line endings. It is read for the names
        # of an account, and this one holds a path of the home folder of the account `pat`.
        pdf = b'%PDF-1.5\r\n%\xd0\xd4\xc5\xd8\r\n/Source (C:\\Users\\pat\\paper.tex)\r\n'
        (folder / 'paper').mkdir(exist_ok=True)
        (folder / 'paper' / 'paper.pdf').write_bytes(pdf)
        (folder / 'MANIFEST.sha256').write_text(package.manifest_text(folder), encoding='utf-8', newline='\n')
        self.assertEqual(check(), [])
        # A formula with a colon before a command is no drive path, in a document and in the source of the paper.
        formula = 'A map $f:\\mathbb{N}\\to\\mathbb{N}$ and the set $X:\\ M$.\n'
        (folder / 'README.md').write_text('# Title\n\n' + formula, encoding='utf-8', newline='\n')
        (folder / 'paper' / 'paper.tex').write_text(formula, encoding='utf-8', newline='\n')
        (folder / 'MANIFEST.sha256').write_text(package.manifest_text(folder), encoding='utf-8', newline='\n')
        self.assertEqual(check(), [])
        # A JSON file writes the end of a line inside a text as a backslash and a letter, so a statement with a line
        # that ends in "case A:" stands there as `A:\n`, which is no drive path. The same holds for the YAML that the
        # program writes with JSON's strings. A path in its form with a slash is found in such a file as well.
        (folder / 'paper' / 'correspondence.json').write_text(
            json.dumps({'paper_statement': 'In case A:\nthe sum is even.'}), encoding='utf-8', newline='\n')
        (folder / 'lean' / 'formalization.yaml').write_text(
            'scope: ' + json.dumps('In case A:\nthe sum is even.') + '\n', encoding='utf-8', newline='\n')
        # Challenge.lean holds the definition modules as the research posed them, with their doc comments, and such a
        # comment can hold the same formula.
        (folder / 'lean' / 'Challenge.lean').write_text('module\n\n/-- ' + formula.strip() + ' -/\ndef f : Nat := 0\n',
                                                         encoding='utf-8', newline='\n')
        freeze = package.freeze_hashes(folder)
        (folder / 'MANIFEST.sha256').write_text(package.manifest_text(folder), encoding='utf-8', newline='\n')
        self.assertEqual(check(), [])
        faulty('paper/correspondence.json', json.dumps({'paper_statement': 'Built in D:/lean-work.'}),
               'paper/correspondence.json holds a drive path')
        # A member of the archive that holds the account name inside a path of a home folder is found inside the archive,
        # with the line: the note is the last line of the member. A file that is no text is found with the offset of
        # the byte at which the path begins.
        note = package.archive_members(folder / 'knowledge' / 'odd-knowledge.tar.xz')['canon/questions/q0.md']
        line = note.count(b'\n')
        held = 'holds the local account name or home folder name in a home-directory path'
        self.assertEqual(check('pat'), [
            f'knowledge/odd-knowledge.tar.xz: the member canon/questions/q0.md {held}, in line {line}',
            f"paper/paper.pdf {held}, at byte offset {pdf.index(b'Users')}"])
        # A drive path in a file the pipeline did not write, such as a record of the research, is not its concern.
        (folder / 'records' / 'Small' / 'root.md').write_text('Computed in D:\\data.\n', encoding='utf-8', newline='\n')
        freeze = package.freeze_hashes(folder)
        (folder / 'MANIFEST.sha256').write_text(package.manifest_text(folder), encoding='utf-8', newline='\n')
        self.assertEqual(package.standalone_problems(folder, work, ['no-such-account'], freeze), [])

    def test_a_file_the_pipeline_writes_ends_its_lines_with_a_line_feed(self):
        path = self.root / 'written.md'
        package.write_text(path, 'One line.\r\nAnother.\r\n')
        self.assertEqual(path.read_bytes(), b'One line.\nAnother.\n')

    def test_what_the_decisions_and_the_report_say_of_a_passage_or_of_a_finding_stands_there_whole(self):
        # The log of the paper command and the findings of the package's reader go with the work folder at the end of
        # a run, so decisions.md and report.md are then the only place that has these texts. The user judges a
        # passage that the paper lost by what the decisions hold of it, so each text stands there whole, on one line.
        passage = 'Hence every block sum is positive,\nand so is the sum of any two blocks. ' * 20
        whole = ' '.join(passage.split())
        removed, = package.closed_lines([{'kind': 'removed', 'where': 'the abstract', 'quote': passage,
                                          'asserts': 'The block sums are positive.', 'nearest': 'Small.sq_step',
                                          'difference': passage}])
        self.assertEqual(removed, f'- The removal check found no match in the running text for “{whole}” (from the abstract). '
                                  f'The comparison identified the claim as "The block sums are positive." '
                                  f'The nearest declaration was `Small.sq_step`. {whole}')
        found, = package.finding_lines([{'file': 'README.md', 'quote': passage, 'problem': passage}])
        self.assertEqual(found, f'- README.md, at "{whole}": {whole}')

    def test_a_passage_of_which_the_comparison_did_not_say_what_it_asserts_is_recorded_in_whole_sentences(self):
        # The comparison of the running text is accepted without "asserts" (paper.py), so a passage can come without
        # what it asserts. The line of the decisions then says so in a sentence that ends before the next begins.
        unsaid = {'where': 'the abstract', 'quote': 'A passage.', 'asserts': '', 'nearest': 'Small.sq_step',
                  'difference': 'A difference.'}
        removed, stays = package.closed_lines([{**unsaid, 'kind': kind} for kind in ('removed', 'uncovered')])
        self.assertEqual(removed, '- The removal check found no match in the running text for “A passage.” '
                                  '(from the abstract). The comparison did not specify the claim. '
                                  'The nearest declaration was `Small.sq_step`. A difference.')
        self.assertTrue(stays.endswith('The comparison did not specify the claim. The nearest declaration was '
                                       '`Small.sq_step`. A difference.'), stays)
        # What the comparison wrote of a passage can end without a full stop, as a sentence that ends with a formula
        # does. The sentence of the program that follows it begins after a full stop all the same.
        removed, stays = package.closed_lines([{**unsaid, 'kind': kind, 'asserts': 'The sum is $n^2$'}
                                               for kind in ('removed', 'uncovered')])
        for line in (removed, stays):
            self.assertIn('The comparison identified the claim as "The sum is $n^2$". '
                          'The nearest declaration was `Small.sq_step`.', line)

    def test_a_restated_statement_is_recorded_with_what_the_comparison_after_the_restatement_found(self):
        # The paper command compares a restated statement once more. The line of the decisions ends with what that
        # comparison found, and where the comparison was not made it says so.
        restated = {'kind': 'restated', 'label': 'lem:step', 'number': 'Lemma 1.1', 'element': 'Small.sq_step',
                    'before': 'For $n \\ge 1$ the step holds.', 'difference': 'The element has every n.',
                    'after': 'For every $n$ the step holds.', 'difference_after': 'The range of n.'}
        same, differs, unmade = package.closed_lines([{**restated, 'verdict': verdict}
                                                      for verdict in ('same', 'differs', 'not compared')])
        start = ('- Lemma 1.1 (`lem:step`) was restated to match `Small.sq_step`. Original wording: "For $n \\ge 1$ '
                 'the step holds." Reported difference: The element has every n. Revised wording: "For every $n$ '
                 'the step holds." The comparison after the restatement ')
        self.assertEqual(same, start + 'found that the revised statement matches the declaration.')
        self.assertEqual(differs, start + 'still found a difference: The range of n.')
        self.assertEqual(unmade, start + 'was not made.')
        # The difference that the comparison had found is a sentence of a session as well, and a text follows it.
        bare, = package.closed_lines([{**restated, 'verdict': 'same', 'difference': 'The element has every n'}])
        self.assertEqual(bare, same)

    def test_the_original_proposition_is_identified_even_without_a_statement_in_its_record(self):
        root, general = 'Lib.root : 0 = 0', 'Lib.main (n : Nat) : n = n'
        origin = {'settles': 'An equality.', 'novelty': 'No claim of priority.', 'origin': 'original',
                  'sources': [], 'related': []}
        for main, sentence, blocks in (
                ('Lib.main', 'Every natural number equals itself.', [root, general]),
                ('Lib.root', 'Zero equals zero.', [root])):
            with self.subTest(main=main):
                facts = {'title': 'An equality', 'library': 'Lib', 'root': 'Lib.root', 'main': main,
                         'toolchain': 'leanprover/lean4:v4.99.0', 'requires': '', 'axioms_root': 'none',
                         'axioms_main': 'none', 'models': 'codex/m', 'archive': 'demo.tar.xz',
                         'compared': ', '.join(f'`{block.split()[0]}`' for block in blocks),
                         'modules': 1, 'lines': 10, 'declarations': len(blocks), 'records': len(blocks),
                         'statements': 1, 'statements_differing': 0, 'timeline_entries': 1, 'archive_files': 1}
                readme = package.readme_text(facts, sentence, root, blocks[-1], 'Outline.', 'History.', '',
                                             finalize.default_config(), 'CC-BY-4.0', [], [], origin)
                opening = readme.split('## The result\n', 1)[1].split('### Where the result comes from', 1)[0]
                lead, *parts = opening.strip().split('```lean\n')
                self.assertTrue(lead.startswith(sentence + '\n\n'))
                self.assertIn('originally posed in Lean', lead)
                self.assertIn('`Lib.root`', lead)
                self.assertEqual([part.split('\n```', 1)[0] for part in parts], blocks)
                label = lead if main == 'Lib.root' else parts[0].split('\n```', 1)[1]
                self.assertIn('main theorem', label)
                self.assertIn(f'`{main}`', label)
                self.assertIn('`Lib.root` has the same elaborated Lean statement', readme)

    def test_the_readme_gives_each_count_with_its_noun_in_the_number_of_the_count(self):
        # A package can have one of a kind: one numbered statement in its paper, one entry in its timeline.
        facts = {'title': 'Odd numbers sum to squares', 'library': 'Small', 'root': 'Small.root', 'main': 'Small.root',
                 'toolchain': 'leanprover/lean4:v4.99.0', 'requires': '', 'axioms_root': 'none', 'axioms_main': 'none',
                 'models': 'codex/m', 'archive': 'odd-knowledge.tar.xz', 'compared': '`Small.root`'}
        counts = ('modules', 'lines', 'declarations', 'records', 'statements', 'statements_differing',
                  'timeline_entries', 'archive_files')
        origin = {'settles': 'It settles a question.', 'novelty': 'It is new.', 'origin': 'original', 'sources': [],
                  'related': []}
        readme = lambda count, fails=(): package.readme_text(
            {**facts, **dict.fromkeys(counts, count)}, 'The result in words.', ROOT_STATEMENT, ROOT_STATEMENT,
            'An outline.', 'How it was obtained.', 'What the check printed.', finalize.default_config(), 'CC-BY-4.0',
            fails, [], origin)
        for count, sentences in (
                (1, ('1 module, 1 line, 1 public declaration.', '(1 record)', 'The paper contains 1 numbered statement.',
                     'The comparison found differences in 1 statement.',
                     '(history/timeline.md), 1 entry.', '(1 file), with')),
                (2, ('2 modules, 2 lines, 2 public declarations.', '(2 records)', 'The paper contains 2 numbered statements.',
                     'The comparison found differences in 2 statements.', '(history/timeline.md), 2 entries.', '(2 files), with'))):
            text = readme(count)
            for sentence in sentences:
                self.assertIn(sentence, text)
        # Where no statement differs, the item ends with the sentence on the verdicts.
        self.assertIn('marks the comparison as `same`, `differs` or `not compared`.\n', readme(0))
        facts['statements_uncompared'] = 1
        self.assertIn('The file marks 1 statement as `not compared`.', readme(2))
        del facts['statements_uncompared']
        # A rule of the registry that the package does not meet is the last sentence of the README, where the
        # registry is described: the registry will not take the package as it is, and its reader is told so.
        rule = 'Challenge.lean has 1004 lines; the registry accepts at most 1000'
        self.assertTrue(readme(2, [rule]).endswith('the registry requires both.\n' + rule + '.\n'))
        # A library that requires another names it with the Lean release, where the README says what Lean compiled
        # and where it says with what the library is built.
        facts['requires'] = 'mathlib v4.99.0'
        text = readme(2)
        self.assertIn('- Lean compiled the library with `lake build` on Lean 4.99.0 with mathlib v4.99.0: 2 modules, ', text)
        self.assertIn('The library is built with Lean 4.99.0 and mathlib v4.99.0. '
                      'Install elan, Lean’s toolchain manager', text)

    def test_the_entry_goes_under_solved_problems_once(self):
        readme = self.root / 'README.md'
        readme.write_text('# R\n\n## Solved problems\n\n- An earlier one.\n\n## Other\n\nText.\n', encoding='utf-8')
        entry = '- [T](solved/odd/README.md): S.'
        self.assertTrue(package.add_solved_entry(readme, 'odd', entry))
        self.assertEqual(readme.read_text(encoding='utf-8'),
                         '# R\n\n## Solved problems\n\n- An earlier one.\n' + entry + '\n\n## Other\n\nText.\n')
        self.assertFalse(package.add_solved_entry(readme, 'odd', entry))
        bare = self.root / 'bare.md'
        bare.write_text('# R\n', encoding='utf-8')
        package.add_solved_entry(bare, 'odd', entry)
        self.assertEqual(bare.read_text(encoding='utf-8'), '# R\n\n## Solved problems\n\n' + entry + '\n')
        # The file is the repository's and keeps the line endings it has: a checkout on Windows gives it CRLF.
        windows = self.root / 'windows.md'
        windows.write_bytes(b'# R\r\n\r\n## Solved problems\r\n\r\n- An earlier one.\r\n')
        package.add_solved_entry(windows, 'odd', entry)
        self.assertEqual(windows.read_bytes(), b'# R\r\n\r\n## Solved problems\r\n\r\n- An earlier one.\r\n'
                         + entry.encode('utf-8') + b'\r\n')
        unix = self.root / 'unix.md'
        unix.write_bytes(b'# R\n')
        package.add_solved_entry(unix, 'odd', entry)
        self.assertEqual(unix.read_bytes(), b'# R\n\n## Solved problems\n\n' + entry.encode('utf-8') + b'\n')


class PaperRunTests(FinalizeCase):
    reads_the_instance = True

    def test_attribution_findings_in_decisions_preserve_the_limits_of_the_supplied_evidence(self):
        from types import SimpleNamespace
        section = {'id': 'intro', 'title': 'Introduction'}
        comparison = paper.Paper(self.instance, self.work, [sys.executable], {})
        comparison.plan = {'sections': [section]}
        comparison.layout = SimpleNamespace(elements={}, full={'intro': []})
        comparison.research = {'elements.md': ''}
        bibliography = '@book{smith, title={S}}\n@book{jones, title={J}}\n'
        comparison.materials = {'revision': 1, 'root': {'name': 'Small.root'}, 'main': 'Small.root',
                                'bibliography_keys': ['smith', 'jones'], 'bibliography': bibliography}
        evidence = [{'key': 'smith', 'declaration': 'Small.sq_step', 'place': 'Page 1',
                     'sentence': 'Smith treats the step but omits the base case.', 'quote': 'Here is the step.'}]
        comparison.sketched = {'attributions': evidence}
        # The scripted reader lets the two supported statements stand. Smith has an excerpt, Jones has none.
        claims = ['Smith treats the step.', 'Smith omits the base case.', 'Smith proves the bound.',
                  'Smith omits the endpoint.', 'Jones proves the bound.', 'Jones omits the endpoint.']
        entries = [{'entry': n, 'text': text, 'kind': 'running text', 'part': 'intro'}
                   for n, text in enumerate(claims, 1)]
        issues = [('smith', 'The quotation covers only the step.'),
                  ('smith', 'The record mentions only the missing base case.'),
                  ('jones', 'No quotation for Jones was supplied.'),
                  ('jones', 'No record observation for Jones was supplied.')]
        answer = [{'entry': n, 'source': key, 'quote': claims[n - 1], 'asserts': claims[n - 1], 'difference': detail}
                  for n, (key, detail) in enumerate(issues, 3)]
        write_json(self.scenario / 'script.json', {'cover': [
            {'output/coverage.json': json.dumps([{**answer[0], 'source': 'absent-from-bibliography'}])},
            {'output/coverage.json': json.dumps(answer)}]})
        with patch('command_sessions.worker_command', side_effect=self.command):
            findings = comparison.cover_section(section, entries, '\n'.join(claims), [('intro', 1, len(entries))])
        first, retry = self.calls('cover')
        self.assert_independent_retry(retry, 'a key of references.bib')
        for call in (first, retry):
            folder = self.work / 'sessions' / call['folder']
            self.assertEqual(read_json(folder / 'attributions.json'), evidence)
            self.assertEqual(package.read_text(folder / 'references.bib'), bibliography)
            self.assertIn('Check a positive attribution against a quotation', call['prompt'])
            self.assertIn('require the same observation in a supplied record sentence', call['prompt'])
            self.assertIn('including one about a work with no evidence in the file', call['prompt'])
        self.assertEqual([row['source'] for row in findings], ['smith', 'smith', 'jones', 'jones'])

        # Supply both possible closing outcomes for each finding at the paper log boundary.
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.root, run.state = 'Small.root', {'main': 'Small.root'}
        package.write_json(self.work / 'lib/0-selected/decision.json', json.loads(decision(main='Small.root')))
        out = self.work / 'paper'
        closed = [{'kind': kind, **row} for kind in ('removed', 'uncovered') for row in findings]
        package.write_json(out / 'log.json', [{'event': 'end', 'closed': closed}])
        for name in ('paper.tex', 'paper.pdf', 'references.bib', 'correspondence.json'):
            (out / name).touch()
        with patch.object(run, 'paper_run', return_value=0):
            run.write_paper()
        lines = [line for line in self.decisions().splitlines() if line.startswith('- ')]
        self.assertEqual(lines, package.closed_lines(closed))
        self.assertEqual(len(lines), 2 * len(answer))
        for line, item in zip(lines, answer * 2):
            self.assertIn(f'“{item["quote"]}” (from the running text of the section "Introduction")', line)
            self.assertIn(f'identified the claim as "{item["asserts"]}"', line)
            self.assertIn(f'no support in the supplied evidence for the attribution to `{item["source"]}`.', line)
            self.assertTrue(line.endswith(item['difference']), line)
            self.assertNotIn('excerpt from', line)
        for line in lines[:len(answer)]:
            self.assertIn('The removal check found no match', line)
            self.assertNotIn('remains unresolved', line)
        for line in lines[len(answer):]:
            self.assertIn('The comparison after a typesetting repair flagged', line)
            self.assertIn('This finding remains unresolved.', line)

    def test_a_folder_that_holds_a_run_of_the_paper_command_is_continued_as_that_command_continues_it(self):
        run = finalize.Run(self.instance, 'odd', {**finalize.default_config(), 'parallel': 3, 'tex': ['tex']})
        out = self.root / 'paper'
        session = {'event': 'session', 'kind': 'write'}

        def called(log=None, materials=True):
            if out.exists():
                shutil.rmtree(out)
            if log is not None:
                out.mkdir()
                write_json(out / 'log.json', log)
                if materials:
                    write_json(out / 'materials.json', {})
            with patch('finalize.produce', autospec=True, return_value=7) as made, \
                    patch('paper.close_open', autospec=True, return_value=9) as acted:
                code = run.paper_run(self.root / 'view', out, from_draft=self.root / 'draft')
            return code, made.call_args, acted.call_args

        code, made, acted = called()
        self.assertEqual((code, acted), (7, None))
        self.assertEqual(made.kwargs, {'tex': ['tex'], 'parallel': 3, 'resume': False, 'gate': run.gate,
                                       'from_draft': self.root / 'draft'})
        # Stopped in the middle, or ended as a failure: resumed.
        for log in ([session], [session, {'event': 'end', 'status': 'failed', 'error': 'x'}]):
            code, made, acted = called(log)
            self.assertEqual((code, acted, made.kwargs['resume']), (7, None, True))
        # Ended with findings left open: the paper command closes them without a person, and stage 4 is judged by
        # that exit code.
        code, made, acted = called([session, {'event': 'end', 'status': 'open_findings', 'open': [{'check': 'c'}]}])
        self.assertEqual((code, made), (9, None))
        self.assertEqual(acted.args, (self.root / 'view', out, ['tex'], None, 3))
        # The run that wrote the manuscript ended with it failing the typesetting: nothing takes that manuscript up,
        # and the paper is written anew.
        code, made, acted = called([session, {'event': 'end', 'status': 'open_findings',
                                              'open': [{'check': paper.TYPESETTING, 'problems': ['x']}]}])
        self.assertEqual((code, acted, made.kwargs['resume'], out.exists()), (7, None, False, False))
        # A run that comes to its end with open findings while this command runs is closed in the same way.
        ending = [session, {'event': 'end', 'status': 'open_findings', 'open': [{'check': 'c'}]}]

        def produced(view, folder, **options):
            folder.mkdir()
            write_json(folder / 'log.json', ending)
            return 2

        shutil.rmtree(out, ignore_errors=True)
        with patch('finalize.produce', autospec=True, side_effect=produced), \
                patch('paper.close_open', autospec=True, return_value=0) as acted:
            self.assertEqual(run.paper_run(self.root / 'view', out), 0)
        self.assertEqual(acted.call_args.args, (self.root / 'view', out, ['tex'], None, 3))
        # Ended without them: done, and nothing is launched.
        for status in ('complete', 'draft'):
            self.assertEqual(called([session, {'event': 'end', 'status': status, 'open': []}]), (0, None, None))
        # A folder that holds something else is cleared and the run begins anew.
        code, made, acted = called([], materials=False)
        self.assertEqual((code, made.kwargs['resume'], out.exists()), (7, False, False))

    def test_a_finished_manuscript_that_a_later_pass_left_failing_is_typeset_once_before_the_paper_is_written_anew(self):
        run = finalize.Run(self.instance, 'odd', {**finalize.default_config(), 'parallel': 3, 'tex': ['tex']})
        out = self.root / 'paper'

        def end(*checks):
            """The `end` event of a run or a pass that left these checks open; of a complete one without them."""
            return {'event': 'end', 'status': 'open_findings' if checks else 'complete',
                    'open': [{'check': check, 'problems': ['x']} for check in checks]}

        # The run wrote its manuscript and left a finding open, and the pass that closes it left the typesetting failing.
        left = [{'event': 'session', 'kind': 'write'}, end('c'), {'event': 'closing'}, end('c', paper.TYPESETTING)]

        def started(log, *ending):
            """One start on a folder with this log, where a pass of paper.typeset_only would leave `ending` open.

            Returns the exit code and the calls of paper.typeset_only, of the paper command and of the closing pass."""
            shutil.rmtree(out, ignore_errors=True)
            out.mkdir()
            write_json(out / 'log.json', log)
            write_json(out / 'materials.json', {})

            def typeset_only(view, folder, *given, **options):
                write_json(folder / 'log.json', log + [{'event': 'typeset only'}, end(*ending)])
                return 2 if ending else 0

            with patch('paper.typeset_only', autospec=True, side_effect=typeset_only) as typeset, \
                    patch('finalize.produce', autospec=True, return_value=7) as made, \
                    patch('paper.close_open', autospec=True, return_value=9) as acted:
                code = run.paper_run(self.root / 'view', out, from_draft=self.root / 'draft')
            return code, typeset.call_args, made.call_args, acted.call_args

        # The manuscript is kept, and its machine checks and its typesetting are made once more, under the run's bound
        # on sessions. Nothing is open after that pass: the paper is done.
        code, typeset, made, acted = started(left)
        self.assertEqual((code, made, acted, out.exists()), (0, None, None, True))
        self.assertEqual((typeset.args, typeset.kwargs), ((self.root / 'view', out, ['tex'], None, 3), {'gate': run.gate}))
        # A closing pass that was stopped and continued before it failed is such a pass as well.
        code, typeset, made, acted = started(left[:3] + [{'event': 'resume'}, left[3]])
        self.assertEqual((code, typeset is None, made, acted), (0, False, None, None))
        # What the pass of the typesetting leaves open is closed as after any run.
        code, typeset, made, acted = started(left, 'c')
        self.assertEqual((code, typeset is None, made), (9, False, None))
        self.assertEqual(acted.args, (self.root / 'view', out, ['tex'], None, 3))
        # The pass of the typesetting fails as well: stage 4 is judged by its exit code, and the manuscript is still there.
        code, typeset, made, acted = started(left, paper.TYPESETTING)
        self.assertEqual((code, typeset is None, made, acted, out.exists()), (2, False, None, None, True))
        # The start after that takes the manuscript up no more: it is deleted, and the paper is written anew. So it is
        # when the pass of the typesetting was stopped and continued before it failed.
        twice = read_json(out / 'log.json')  # the log as the start above left it
        continued = left + [{'event': 'typeset only'}, {'event': 'end', 'status': 'failed', 'error': 'x'},
                            {'event': 'resume'}, end(paper.TYPESETTING)]
        for log in (twice, continued):
            code, typeset, made, acted = started(log)
            self.assertEqual((code, typeset, acted, made.kwargs['resume'], out.exists()), (7, None, None, False, False))


class BuildTests(FinalizeCase):
    reads_the_instance = True

    def test_a_broker_that_does_not_come_up_stops_the_step_and_is_no_fault_of_the_library(self):
        # What `build` returns as faults goes to a session as the faults of its output, and a part is discarded for
        # them. A broker that does not come up is raised instead, as the error with which a step stops the run.
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.library, run.expect_mb = 'Small', 64
        absent = RuntimeError('No Lean broker became ready')
        with patch('finalize.Run.ensure_broker'), patch('finalize.BROKER_SECONDS', 0), \
                patch('canon.start_build', side_effect=absent) as asked, self.assertRaises(RuntimeError) as raised:
            run.build(self.instance / 'canon' / 'lean', False, None, None, None)
        self.assertEqual(str(raised.exception),
                         'The package run could not keep its Lean broker running: No Lean broker became ready')
        self.assertEqual(asked.call_count, 6)  # asked once, and once more after each of five waits

    def test_a_build_whose_compile_did_not_run_to_its_end_is_asked_for_again_and_a_refused_one_is_not(self):
        # A compile that the operating system ended says nothing about the library, so the same library is built
        # again; the module that waited for the ended one does not make it a fault of the library. What Lean
        # rejected, and a build that the broker refused for its sources before any compile, are faults at once. A
        # compile that ends early at each of three builds is returned as a fault too: a source can end its compile.
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.library, run.expect_mb = 'Small', 64
        row = lambda module, status, code, reason=None: {'module': module, 'status': status, 'exit_code': code,
                                                         'reason': reason, 'output': ''}
        waited = row('Small.Root', 'failed', None, 'dependency Small.Step ended with exit code 3221225477')
        ended = {'ok': False, 'errors': [row('Small.Step', 'finished', 3221225477), waited]}
        rejected = {'ok': False, 'errors': [row('Small.Step', 'finished', 1)]}
        refused = {'ok': False, 'errors': [{'module': None, 'status': 'failed', 'reason': 'import cycle', 'output': ''}]}
        sound = {'ok': True, 'errors': [], 'rows': [], 'pairs': {}}
        for outcomes, faults in (([ended, sound], 0), ([rejected], 1), ([refused], 1), ([ended, ended, ended], 2)):
            with patch('finalize.Run.ensure_broker'), patch('canon.start_build', return_value='b') as asked, \
                    patch('canon.wait_build', side_effect=outcomes):
                problems, _ = run.build(self.instance / 'canon' / 'lean', False, None, None, None)
            # One build for each outcome: a build that ended early is asked for anew, and no other is.
            self.assertEqual((asked.call_count, len(problems)), (len(outcomes), faults), outcomes)
            # A build that the broker refused before any compile has no module, and its problem names none.
            self.assertFalse(any(problem.startswith('None') for problem in problems), outcomes)

    def test_a_broker_that_was_started_and_has_not_written_its_receipt_ends_with_the_run(self):
        # A broker writes its receipt some seconds after it was started. A run that stops within those seconds finds
        # no receipt; a broker left behind then would go on holding broker.log in the work folder. The stand-in is a
        # broker that never gets as far as its receipt, started as the watcher starts one and as the client inside a
        # build does.
        slow = self.root / 'slow_broker.py'
        slow.write_text('import time\ntime.sleep(120)\n', encoding='utf-8')
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        paths = lean_broker.Paths(run.work)

        def ended():
            for process in lean_broker.started_brokers(paths):
                process.kill()
                process.wait()

        self.addCleanup(ended)
        with patch('lean_broker.SCRIPT', slow):
            run.ensure_broker()
            lean_broker.launch_broker(paths)
            started = lean_broker.started_brokers(paths)
            self.assertEqual(len(started), 2)
            self.assertIsNone(lean_broker.broker_alive(paths))  # they run, and there is no receipt of either
            run.stop_broker()
            self.assertEqual([process.poll() is None for process in started], [False, False])
            run.broker_attempt = float('-inf')
            run.ensure_broker()  # the watcher's next look, were it to come after the stop
            self.assertEqual(lean_broker.started_brokers(paths), [])

    def test_the_command_holds_the_broker_module_from_its_start(self):
        # A run lasts hours, and the files of the skill can change under it. A module that the command first loaded in
        # the middle of a run would come from the files as they then are, beside the modules loaded at the start, and
        # fails where it names something those do not have. So a fresh process that has imported finalize.py already
        # holds the broker module, which a run first uses some seconds or minutes after it began.
        probe = 'import sys; sys.path.insert(0, sys.argv[1]); import finalize; print("lean_broker" in sys.modules)'
        result = subprocess.run([sys.executable, '-B', '-c', probe, str(THIS.parents[1])], capture_output=True, text=True,
                                timeout=120)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'True'), result.stderr)


class EndTests(FinalizeCase):
    reads_the_instance = True

    def test_a_package_that_cannot_be_moved_stays_whole_in_the_work_folder(self):
        # The package goes into solved/ by one rename, which moves all of it or nothing. Here a folder stands where
        # the package is to go: the end fails, the package is not put inside that folder, and both stay as they were.
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        for relative in ('freeze.json', 'facts.json', 'lib/0-selected/decision.json'):
            package.write_json(run.work / relative, {})
        package.write_text(run.package / 'README.md', '# The package\n')
        package.write_text(run.solved / 'kept.md', 'It stood here before the run came to its end.\n')
        with self.assertRaises(FileExistsError):
            run.finish()
        self.assertEqual(set(package.files_under(run.package)), {'README.md'})
        self.assertEqual(set(package.files_under(run.solved)), {'kept.md'})


class StepTests(FinalizeCase):
    reads_the_instance = True

    def test_a_step_that_is_entered_again_decides_anew_and_stage_3_leaves_the_decisions_as_they_are(self):
        # A step that stopped is made again from its start, and what its first start decided may no longer be so.
        # Here the part that the first start discarded is accepted by the second, and decisions.md says that alone.
        with patch('finalize.REPOSITORY', self.repository):
            run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.state = {'steps': {}}
        run.decide('Stage 0: start', 'The research is read.')
        run.sessions = finalize.Sessions(self.instance, run.work)

        def halts():
            raise paper.Stop('halted for the test')

        def discards():
            run.decide('Step 3: the simplification of the part aux', 'Discarded; that part keeps the form it had.')
            halts()

        # Stage 3 is entered first, before a step of the library has decided anything, and stops.
        with self.assertRaises(finalize.Halt):
            run.step('3-history', [], [], halts, decides=False)
        with self.assertRaises(finalize.Halt):
            run.step('2.3-simplify', [], [], discards)
        self.assertIn('Discarded', self.decisions())
        run.step('2.3-simplify', [], [], lambda: run.decide('Step 3: the parts', 'Every part was accepted.'))
        # Entered again after that, stage 3 takes nothing away from what the step of the library decided.
        run.step('3-history', [], [], lambda: None, decides=False)
        self.assertEqual(self.decisions(), '# Decisions of the run\n\n## Stage 0: start\n\nThe research is read.\n'
                                           '\n## Step 3: the parts\n\nEvery part was accepted.\n')
        self.assertEqual(list(read_json(run.work / 'state.json')['steps']), ['2.3-simplify', '3-history'])
        # A value that the work of a step returns is entered with the step and not before. A state that is saved
        # while the step is under way, as a step of stage 3 saves it, holds neither the value nor the step.
        saved = []

        def renames():
            run.save()
            saved.append(read_json(run.work / 'state.json'))
            return {'main': 'Small.renamed'}

        run.state['main'] = 'Small.chosen'
        run.step('2.4-arrange', [], [], renames, decides=False)
        self.assertEqual((saved[0]['main'], '2.4-arrange' in saved[0]['steps']), ('Small.chosen', False))
        state = read_json(run.work / 'state.json')
        self.assertEqual((state['main'], '2.4-arrange' in state['steps']), ('Small.renamed', True))


class PromptTests(FinalizeCase):
    reads_the_instance = True

    def prepared(self):
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.settings, run.library, run.root, run.expect_mb = {'lean': {'cwd': None}}, 'Small', 'Small.root', 64
        run.allowed = ['propext', 'Lean.ofReduceBool']
        run.state = {'main': 'Small.sq_step'}
        return run

    def test_every_instruction_file_of_the_skill_is_filled_with_the_names_the_command_gives(self):
        run = self.prepared()
        common = package.read_text(INSTALLED / 'finalize' / 'common.md')
        # The section on Lean that every session has except those that work on the history, on the README or on the
        # finished package, and what the two sections hold that only a session whose step writes Lean has.
        reading = '## Reading the imported library\n'
        writing = ('## Compiling\n', INSTALLED.as_posix() + '/runtime/lean_broker.py', '--expect-mb 64',
                   '## Requirements for Lean files\n')
        shared, separator, _ = common.partition('## The result and its history')
        self.assertTrue(separator)
        self.assertTrue(shared.strip())
        for name in INSTRUCTIONS:
            text = run.prompt(name, {'part': 'core'} if name in ('simplify', 'foldback') else None)
            self.assertTrue(text.startswith(shared.split('{{')[0]), name)
            self.assertEqual(separator in text, name != 'package-read', name)
            if name == 'package-read':
                self.assertNotIn(run.root, text)
                self.assertIn('lean/local-packages/', text)
                self.assertIn('`status.axioms`', text)
            guide = '## Interpreting a publication in the timeline'
            self.assertEqual(guide in text, name in ('history-write', 'history-read'), name)
            if guide in text:
                rows = 'ledger.json' if name == 'history-write' else 'entries.json'
                self.assertLess(text.index(rows), text.index(guide), name)
                self.assertIn('`resolution_effects`', text)
                self.assertIn('`withdrawn`', text)
                self.assertIn('`remaining`', text)
            given = name not in ('history-write', 'history-read', 'readme-write', 'package-read')
            self.assertEqual(reading in text, given, name)
            compiles = name in ('selection', 'restore', 'simplify', 'arrange', 'foldback')
            self.assertEqual([part in text for part in writing], [compiles] * len(writing), name)
            if compiles:
                self.assertIn(Path(sys.executable).as_posix(), text, name)
        self.assertIn('There is no project path configured', run.prompt('review'))
        # The axioms a theorem may rest on are those the research allows, as the run read them from its settings.
        self.assertIn('`propext`, `Lean.ofReduceBool`', run.prompt('arrange'))
        run.settings = {'lean': {'cwd': 'C:/toolchains/mathlib'}}
        self.assertIn('C:/toolchains/mathlib', run.prompt('review'))
        self.assertIn('`packagesDir`', run.prompt('review'))
        self.assertIn('`dir`', run.prompt('review'))

    def test_a_name_the_command_does_not_give_stops_the_run_and_is_named(self):
        (self.skill / 'finalize' / 'review.md').write_text('Review {{library}} in {{folder}}.\n', encoding='utf-8')
        (self.skill / 'finalize' / 'simplify.md').write_text('Simplify the part {{part}} in {{folder}}.\n', encoding='utf-8')
        run = self.prepared()
        with patch('finalize.SKILL', self.skill), self.assertRaises(paper.Stop) as raised:
            run.prompt('review')
        self.assertIn('review.md uses {{folder}}', str(raised.exception))
        # A part is discarded for what its sessions left. This fault of its instruction stops the run like any other.
        with patch('finalize.SKILL', self.skill), self.assertRaises(paper.Stop) as raised:
            run.discardable('Step 3: the simplification of the part core', lambda: run.task(
                'simplify', {}, None, None, names={'part': 'core'}))
        self.assertIn('simplify.md uses {{folder}}', str(raised.exception))


# ----------------------------------------------------------------------------- the command

class RefusalTests(FinalizeCase):
    def refused(self, wanted, **options):
        self.assertEqual(self.run_command(script(), **options), 1)
        self.assertIn(wanted, self.said)
        self.assertFalse((self.work / 'state.json').exists())
        self.assertEqual(self.calls(), [])

    def test_a_local_dependency_that_cannot_be_distributed_fails_before_any_session(self):
        project, _, _ = self.lake_with_helper('v4.36.0', 'def bound := 1\n')
        self.configure(lean={'cwd': str(project)})
        self.refused('local-packages/helper/Helper.lean does not begin with `module`', config=self.config())

    def test_what_cannot_be_packaged_is_refused_before_any_work(self):
        self.refused('Invalid package name', config=self.config(), name='Odd_Squares')
        self.refused('unknown configuration key: author', config=self.config(author='A'))
        # A later stage cannot use an empty field of an author or a reviewer that is no name, and the configuration
        # of a run that has begun cannot be changed, so both are refused here.
        self.refused('Use a nonempty string for each field you supply.',
                     config=self.config(authors=[{'name': 'A. Author', 'email': ''}]))
        self.refused('"reviewers" (a list of names)',
                     config=self.config(human_review={'status': 'self-assessed', 'reviewers': [{'name': 'R. Reader'}]}))
        # A character that the paper command cannot write on the title page is refused at the start of a new run too:
        # the paper is written after the freeze, when the configuration can no longer be changed.
        self.refused('\uae40 (U+AE40)', config=self.config(authors=[{'name': '\uae40\ucca0\uc218'}]))
        self.refused('"parallel" is the number of sessions', config={'parallel': 0})
        self.refused('no licence text for MIT', config=self.config(licence='MIT'))
        other = self.skill / 'finalize' / 'notes.txt'
        other.write_text('Working notes.', encoding='utf-8')
        for name in ('../notes', str(other.with_suffix(''))):
            self.refused('Do not supply a file path', config=self.config(licence=name))
        with patch.dict(sys.modules, {'yaml': None}):
            self.refused('has no PyYAML', config=self.config())
        self.refused('was not found', config={'tex': ['no-such-tex-command']})
        self.solved.mkdir(parents=True)
        self.refused(f'{self.solved} exists', config=self.config())
        self.solved.rmdir()
        write_json(self.instance / 'settings.json', {**read_json(self.instance / 'settings.json'), 'no_such_setting': 1})
        self.refused('the settings of the instance are not valid: unknown setting: no_such_setting', config=self.config())
        self.assertFalse(self.work.exists())
        remove_tree(self.instance / '.git')
        self.refused('is not an instance of this runtime with a Git repository', config=self.config())

    def test_clearing_the_work_folder_cannot_delete_the_input_instance(self):
        self.instance = self.work / 'research'
        shutil.copytree(template(), self.instance)
        commit = package.head_commit(self.instance)
        self.refused('contains the research instance', config=self.config())
        self.assertEqual(package.head_commit(self.instance), commit)

    def test_a_root_that_is_not_proved_formally_is_refused(self):
        self.instance = self.root / 'pristine'  # the instance as it was created: its root has no proof
        shutil.copytree(template(), self.instance)
        self.refused('the root is unresolved', config=self.config())

    def test_a_lean_environment_that_does_not_answer_is_refused(self):
        self.configure(lean={'version_command': [sys.executable, '-c', 'raise SystemExit(3)']})
        self.refused('The Lean version command failed:', config=self.config())

    def test_a_lean_environment_from_which_the_build_files_cannot_be_taken_is_refused(self):
        # The freeze takes the toolchain and the `[[require]]` blocks of the package from the Lake project that the
        # settings name as `lean.cwd`. A project without a lakefile.toml, as a checkout of Mathlib itself is, would
        # stop the run at the freeze, after every session of the library, and no new start would get past it.
        project = self.root / 'project'
        project.mkdir()
        write_json(project / 'lake-manifest.json', {'version': '1.3.0', 'packagesDir': '.lake/packages', 'packages': []})
        (project / 'lean-toolchain').write_text('leanprover/lean4:v4.99.0\n', encoding='utf-8')
        (project / 'lakefile.lean').write_text('import Lake\n', encoding='utf-8')
        self.configure(lean={'cwd': str(project)})
        self.refused('Cannot prepare build files. The package requires lakefile.toml in', config=self.config())

    def test_a_research_that_changed_a_definition_module_is_refused(self):
        # Every step that writes Lean requires the definition modules as the first commit has them. A run on a
        # research that changed one would stop at the take, after the sessions of the selection, and no new start
        # would get past it.
        with (self.instance / 'canon' / 'lean' / 'Small' / 'Defs.lean').open('ab') as module:
            module.write(b'-- a line that a publication added\n')
        git(self.instance, 'commit', '-m', 'a changed definition module', '--', 'canon/lean/Small/Defs.lean')
        self.refused('the definition module Small.Defs is not the file it was when the root was posed', config=self.config())

    def test_a_research_that_left_a_proof_open_in_a_definition_module_is_refused(self):
        # Simulate an older research that began before init checked the fixed modules.
        from test_research import initialized
        with patch.object(package, 'proof_problems', return_value=[]):
            self.instance = initialized(
                self.root, 'layered', ROOT.replace('import Small.Defs', 'import Small.Facts'),
                modules={'Small/Facts.lean': module_text(theorem('factZero', ': oddSum 0 = 0'))},
                records={'Small/factZero.md': record_text('The empty sum is zero.')})
        self.addCleanup(stop_broker, self.instance)
        proved = theorem('root', ROOT_STATEMENT, proof='rfl', doc='The sum of the first `n` odd numbers is the square of `n`.')
        self.publish(self.candidate(replace={'Small.root': proved}, records={'Small/root.md': record_text(
            'The sum of the first n odd numbers equals n times n.', weight='unit', proof='Both sides are computed.')}))
        self.configure(lean={'version_command': [sys.executable, '-B', str(CLI), 'version']})
        self.refused('Small.factZero is not proved from the allowed axioms: sorryAx', config=self.config())

    def test_resume_rejects_a_changed_lean_policy_before_launching_sessions(self):
        self.from_the_records()
        path = self.work / 'settings.json'
        settings = read_json(path)
        settings['lean']['allowed_axioms'] = ['propext']
        write_json(path, settings)
        before = self.calls()
        self.assertEqual(self.run_command(config=self.config(parallel=3)), 1, self.said)
        self.assertIn('differ from the saved research settings', self.said)
        self.assertEqual(self.calls(), before)
        self.assertEqual(read_json(path), settings)

    def test_resume_preserves_the_decisions_of_completed_steps(self):
        self.from_the_records()
        path = self.work / 'decisions.md'
        original = path.read_bytes()
        before = self.calls()
        for damaged in (None, b'!' + original[1:]):
            if damaged is None:
                path.unlink()
            else:
                path.write_bytes(damaged)
            self.assertEqual(self.run_command(config=self.config()), 1)
            self.assertIn('The completed decisions', self.said)
            self.assertEqual(self.calls(), before)
        path.write_bytes(original + b'Unfinished decision.\n')
        with patch('finalize.Run.draft', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(config=self.config()), 2)
        self.assertEqual(path.read_bytes(), original)

    def test_a_run_whose_paper_is_still_to_be_written_is_not_continued_without_a_tex_command(self):
        # Where the configuration names no TeX command, the command is the first engine on PATH. When a run is
        # continued and none is found, the paper command would write the whole paper and end it untypeset, and no
        # later start of this command takes such a paper up. So the start refuses, as the start of a new run does.
        self.from_the_records()
        events = lambda: [event['event'] for event in read_json(self.work / 'log.json')]
        with patch('paper.tex_recipe', return_value=None):
            self.assertEqual(self.run_command(config=self.config()), 1, self.said)
        self.assertIn('no TeX command is available', self.said)
        self.assertEqual((self.produced, events().count('resume')), ([], 0))  # nothing was launched or entered
        # With a TeX command the same command continues the run where it had stopped.
        with patch('finalize.Run.draft', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(config=self.config()), 2, self.said)
        self.assertEqual(events().count('resume'), 1)

    def test_a_command_given_while_another_is_at_work_for_the_name_is_refused(self):
        # A command that is at work holds the lock beside its work folder. It is held here as that command holds it.
        lock = self.work.with_name('finalize-odd.lock')
        with finalize.alone(self.work):
            self.refused('another command is at work in', config=self.config())
            self.assertFalse(self.work.exists())
            self.assertTrue(lock.is_file())  # the refused command left the lock of the other alone
        if sys.platform == 'win32':
            self.assertFalse(lock.exists())
        else:
            self.assertTrue(lock.is_file())
        with finalize.alone(self.work):
            self.assertTrue(lock.is_file())

    def test_the_settings_are_the_working_file_and_the_research_is_the_commit(self):
        # The committed settings hold a key the runtime refuses; the working file is valid. The working tree of the
        # canon was changed after the commit; the run reads the commit.
        valid = (self.instance / 'settings.json').read_bytes()
        write_json(self.instance / 'settings.json', {**json.loads(valid), 'no_such_setting': 1})
        git(self.instance, 'commit', '-am', 'stale')
        (self.instance / 'settings.json').write_bytes(valid)
        self.configure(lean={'min_free_memory_mb': 1_000_000})
        (self.instance / 'canon' / 'lean' / 'Small' / 'Step.lean').write_text(STEP + '-- fail: changed after the commit\n',
                                                                            encoding='utf-8')
        # The instance's compile service is still at work: two files of its store stand under the names it writes
        # them to first, not yet moved into place. Such a file is not seeded.
        store = self.instance / 'runner' / 'lean' / 'cache'
        unfinished = {'.' + 'b' * 32 + '.olean.' + 'a' * 32, 'b' * 32 + '.artifacts.json.' + 'a' * 32 + '.tmp'}
        for name in unfinished:
            (store / name).write_bytes(b'half a file')
        self.assertEqual(self.run_command(script(review=[{}]), config=self.config()), 2)
        settings = read_json(self.work / 'settings.json')
        # Of the Lean settings the program keeps what names the Lean environment, so the free memory that this
        # instance insists on is not among them. The file of the run holds those keys and the four values that
        # the fixture gives the stand-in compiler.
        self.assertEqual(self.kept, {'command', 'version_command', 'cwd', 'env', 'cache_epoch', 'allowed_axioms'})
        self.assertEqual(set(settings['lean']),
                         self.kept | {'priority', 'min_free_memory_mb', 'memory_budget_mb', 'calibration_expect_mb'})
        self.assertNotIn('no_such_setting', settings)
        self.assertEqual((self.work / 'source' / 'canon' / 'lean' / 'Small' / 'Step.lean').read_text(encoding='utf-8'), STEP)
        self.assertEqual(read_json(self.work / 'state.json')['run']['commit'], package.head_commit(self.instance))
        # The first commit holds the definition module and the root as it was posed.
        self.assertEqual((self.work / 'first' / 'lean' / 'Small' / 'Root.lean').read_text(encoding='utf-8'),
                         package.challenge_modules(CHALLENGE, 'Small')['Root.lean'])
        self.assertEqual(read_json(self.work / 'state.json')['definitions'], ['Small.Defs'])
        self.assertIn('2.1-take', read_json(self.work / 'state.json')['steps'])  # the build ran with the reduced settings
        # The run's compile service is its own, and began with what the instance's had compiled: the files of its
        # store that were in place, and not the two that were not yet moved there.
        cached = {path.name for path in store.iterdir()} - unfinished
        seeded = {path.name for path in (self.work / 'runner' / 'lean' / 'cache').iterdir()}
        self.assertTrue(cached)
        self.assertLessEqual(cached, seeded)
        self.assertFalse(unfinished & seeded)
        self.assertTrue((self.work / 'runner' / 'lean' / 'broker.log').is_file())

    def test_the_definition_modules_are_those_of_the_module_the_root_was_posed_in(self):
        # The root's own module is not locked, and an organizer moves declarations between modules until a proof
        # stands under its statement (roles/organizer.md), so the root can stand in another module than the one it
        # was posed in. The definition modules and the challenge go by the module that held the root in the first
        # commit, as the runner's lock on those modules does (canon.definition_modules). The head commit is made by
        # hand here, as in the test of a changed definition module above: its index names for the root a module
        # that the first commit does not have. The run is stopped at its first two steps.
        index = self.instance / 'canon' / 'index.json'
        moved = read_json(index)
        moved['entries']['Small.root']['module'] = 'Small.Step'
        write_json(index, moved)
        git(self.instance, 'commit', '-m', 'the root in another module', '--', 'canon/index.json')
        halted = paper.Stop('halted for the test')
        with patch('finalize.Run.selection', side_effect=halted), patch('finalize.Run.archive', side_effect=halted):
            self.assertEqual(self.run_command(script(), config=self.config()), 2, self.said)
        state = read_json(self.work / 'state.json')
        self.assertEqual((state['definitions'], state['posed_module'], state['root_module']),
                         (['Small.Defs'], 'Small.Root', 'Small.Step'))

    def test_the_script_refuses_a_command_line_it_cannot_read(self):
        # Run as the file the operator runs, so that what the script does before it reads its arguments runs too.
        # Without --name the command line cannot be read, and the run does not begin.
        result = subprocess.run([sys.executable, '-B', str(THIS.parents[1] / 'finalize.py'), str(self.instance)],
                                capture_output=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertTrue(result.stderr.startswith(b'usage:'), result.stderr)


class RunTests(FinalizeCase):
    def test_bundled_sources_are_identified_in_the_delivered_package_and_report(self):
        project, _, _ = self.lake_with_helper('v4.36.0', 'module\npublic def bound := 1\n')
        package.write_text(self.root / 'helper/LICENSE-MIT', 'Separate terms for Helper.\n')
        self.configure(lean={'cwd': str(project)})
        self.assertEqual(self.run_command(script(), config=self.config()), 0, self.said)
        relative = 'lean/local-packages/helper/LICENSE-MIT'
        self.assertEqual(package.read_text(self.solved / relative), 'Separate terms for Helper.\n')
        self.assertIn(relative, package.read_text(self.solved / 'MANIFEST.sha256'))
        readme = package.read_text(self.solved / 'README.md')
        report = package.read_text(self.work / 'report.md')
        for text in (readme, report):
            self.assertIn('lean/local-packages/', text)
            self.assertIn('helper', text)
            # The stand-in for Lake reports two axioms that the earlier extraction did not see.
            self.assertIn('reported different axioms for `Small.root` (none)', text)
        self.assertNotIn('Everything in this folder', readme)
        self.assertIn('CC-BY-4.0', readme)
        self.assertIn('Bundled libraries may have separate terms.', readme)
        self.assertIn('This comparison excludes external dependencies.', report)
        meta = yaml.safe_load(package.read_text(self.solved / 'lean/formalization.yaml'))
        self.assertEqual(meta['status']['axioms'], ['Quot.sound', 'propext'])

    def test_a_run_comes_to_its_end_with_the_package_in_place(self):
        config = self.config(authors=[{'name': 'A. Author', 'email': 'a@example.org', 'orcid': '0000'}],
                             human_review={'status': 'self-assessed', 'reviewers': ['R. Reader'],
                                           'notes': 'The Lean statement was read against the proposition.'})
        # The repository is under Git, as the one that holds the skill is, with its README committed. Git is called
        # as the runtime calls it (runtime_support.git), so that the Git configuration of this machine, which can
        # sign every commit or run a hook on it, does not decide whether the commit below is made.
        repo_git = functools.partial(git, self.repository)
        repo_git('init')
        repo_git('add', 'README.md')
        repo_git('commit', '-m', 'before the run')
        head = repo_git('rev-parse', 'HEAD')
        self.assertEqual(self.run_command(script(), config=config), 0, self.said)
        # The run commits nothing: the head is the commit it found, nothing is staged, and the package and the entry in
        # the README stand in the working tree alone.
        self.assertEqual((repo_git('rev-parse', 'HEAD'), repo_git('diff', '--cached', '--name-only')), (head, ''))
        self.assertEqual(repo_git('ls-files'), 'README.md')
        # The order of the stages is the program's: each step of the library stage after the one before it.
        steps = self.steps()
        main = [step for step in steps if not step.startswith('3-')]
        self.assertEqual(main, ['1-selection', '2.1-take', '2.2-review', '2.3-simplify', '2.4-merge', '2.4-arrange',
                                '2.5-records', '2.6-draft', '2.6-sources', '2.6-foldback', '2.6-records', '2.6-compare',
                                '2.7-freeze',
                                '4-map', '4-paper', '5-documents', '6-check'])
        self.assertLess(steps.index('3-archive'), steps.index('3-history'))
        self.assertLess(steps.index('3-history'), steps.index('5-documents'))
        kinds = [call['kind'] for call in self.calls() if call['kind'] not in ('history-write', 'history-read', 'simplify')]
        self.assertEqual(kinds, ['selection', 'selection-read', 'review', 'arrange', 'records-write', 'records-compare',
                                 'sources', 'foldback', 'records-write', 'records-compare', 'draft-compare', 'readme-write',
                                 'package-read'])
        # One part was accepted at once. The other was tried twice and discarded: its first session left a report that
        # does not parse, and the second, which was told so, left a module that does not compile.
        self.assertEqual(sorted(call['section'] for call in self.calls('simplify')), ['aux', 'aux', 'core'])
        self.assertIn('output/report.json is not JSON', [call for call in self.calls('simplify')
                                                       if call['section'] == 'aux'][1]['prompt'])
        self.assertIn('this simplification does not compile', self.decisions())
        self.assertEqual([call['kind'] for call in self.calls() if call['kind'].startswith('history')],
                         ['history-write', 'history-read'])

        # What each session was given, as the part "What you are given" of its instruction file lists it.
        given = {call['kind'] + ':' + str(call['section']): set(call['given']) for call in self.calls()}
        library = {'lean/Small/Defs.lean', 'lean/Small/Root.lean', 'lean/Small/Step.lean', 'lean/Small/Helper.lean'}
        self.assertLessEqual({'digest.md', 'root.md', 'index.json', 'canon/lean/Small/Extra.lean', 'canon/records/Small/root.md',
                              'canon/questions/q0.md', 'canon/bibliography.bib'}, given['selection:None'])
        self.assertLessEqual({'decision.json', 'digest.md', 'canon/lean/Small/Root.lean'}, given['selection-read:None'])
        self.assertLessEqual(library | {'records/Small/root.md', 'rests-on.md'}, given['review:None'])
        self.assertNotIn('lean/Small/Extra.lean', given['review:None'])  # the take deleted the module
        self.assertLessEqual(library | {'part.json'}, given['simplify:core'])
        self.assertLessEqual(library | {'review.json', 'reports/core.json', 'declarations.md'}, given['arrange:None'])
        self.assertNotIn('reports/aux.json', given['arrange:None'])
        self.assertLessEqual(library | {'todo.json', 'records/Small/root.md', 'bibliography.bib', 'records-format.md'},
                             given['records-write:5-01'])
        for kind, files in given.items():
            self.assertNotIn('user-writing-preferences.md', files, kind)
        self.assertLessEqual(library | {'todo.json', 'records/Small/added_six.md', 'records-format.md'},
                             given['records-compare:5-01'])
        self.assertLessEqual({'bibliography.bib', 'cited.json', 'requests.json', 'records/Small/sq_step.md'}, given['sources:5'])
        self.assertLessEqual(library | {'part.json', 'items.json', 'records/Small/added_six.md'}, given['foldback:Small'])
        self.assertLessEqual({'rows.json', 'lean/Small/Step.lean', 'records/Small/sq_step_strict.md'}, given['draft-compare:None'])
        self.assertLessEqual({'ledger.json'}, given['history-write:01'])
        self.assertTrue(any(name.startswith('archive/knowledge/changes/') for name in given['history-write:01']))
        self.assertIn('archive/canon/questions/q0.md', given['history-write:01'])
        self.assertLessEqual({'entries.json', 'archive/canon/questions/q0.md'}, given['history-read:01'])
        self.assertNotIn('ledger.json', given['history-read:01'])
        self.assertLessEqual({'facts.json', 'introduction.tex', 'account.md', 'timeline.md', 'declarations.md'},
                             given['readme-write:None'])
        reader = given['package-read:None']
        self.assertLessEqual({'package/README.md', 'package/LICENSE', 'package/lean/Challenge.lean', 'package/paper/paper.pdf',
                              'package/knowledge/MANIFEST.md', 'package/history/timeline.md'}, reader)
        self.assertNotIn('package/knowledge/odd-knowledge.tar.xz', reader)
        self.assertFalse(any(not name.startswith(('package/', 'prompt.txt', 'session.json')) for name in reader), reader)
        prompts = {call['kind'] + ':' + str(call['section']): call['prompt'] for call in self.calls()}
        self.assertIn(f'work {self.work.as_posix()}, skill {self.skill.as_posix()}', prompts['selection:None'])
        self.assertIn('Instruction selection for Small.root, main .', prompts['selection:None'])
        self.assertIn('Instruction review for Small.root, main Small.sq_step.', prompts['review:None'])
        self.assertIn('Simplify the part core.', prompts['simplify:core'])

        # The paper command was called twice, in this process, on views, with the run's one semaphore.
        draft, written = self.produced
        self.assertEqual((draft['instance'], draft['out'], draft['draft'], draft['root_state']), ('4', 'draft', True, 'formal_proved'))
        self.assertEqual((written['instance'], written['out'], written['draft'], written['root_state']),
                         ('frozen', 'paper', False, 'formal_proved'))
        self.assertIsInstance(draft['gate'], type(threading.BoundedSemaphore()))
        self.assertIs(draft['gate'], written['gate'])
        self.assertEqual((draft['parallel'], written['parallel']), (2, 2))
        # Both are given the main theorem that the selection chose, which is not the root here.
        self.assertEqual((draft['main'], written['main']), ('Small.sq_step', 'Small.sq_step'))
        # The freeze wrote the title of the draft into lean/formalization.yaml, so the paper is told to keep it.
        self.assertEqual((draft['keep_title'], written['keep_title']), (False, True))
        # The title page names the authors, and the subject classification that the selection chose for the registry.
        self.assertEqual(written['title_page'], {'authors': [{'name': 'A. Author', 'email': 'a@example.org'}],
                                                 'msc2020': ['05A15']})
        # What the works say at the places where the records cite them goes to the paper with the draft.
        self.assertEqual(written['drafted']['attributions'], [{'key': 'gauss1801', **QUOTED}])
        self.assertEqual(written['drafted']['instances'], [])
        # Before --from-draft reads the draft, it was brought to the library.
        drafted = written['drafted']
        step = next(item for item in drafted['statements'] if item['label'] == 'lem:step')
        self.assertEqual((step['text'], step['element']), ('For every $n$, $s(n) < s(n+1)$.', 'Small.sq_step_strict'))
        self.assertEqual(drafted['gaps'][0]['closed_by'], 'Small.sq_step_strict')
        self.assertEqual(drafted['statements'][0], DRAFT['statements'][0])

        # The package.
        package_files = set(package.files_under(self.solved))
        self.assertLessEqual({'README.md', 'LICENSE', 'MANIFEST.sha256', 'lean/lean-toolchain', 'lean/lakefile.toml',
                              'lean/lake-manifest.json', 'lean/Check.lean', 'lean/Challenge.lean', 'lean/Solution.lean',
                              'lean/comparator.json', 'lean/formalization.yaml', 'lean/Small/Root.lean',
                              'records/Small/root.md', 'records/bibliography.bib', 'dependency-map/dependency_map.html',
                              'paper/paper.pdf', 'paper/paper.tex', 'paper/references.bib', 'paper/correspondence.json',
                              'history/timeline.md', 'knowledge/odd-knowledge.tar.xz', 'knowledge/MANIFEST.md'}, package_files)
        self.assertFalse(any('DoMathExtract' in name or name.startswith('lean/.lake') for name in package_files))
        self.assertNotIn('lean/Small/Extra.lean', package_files)
        # The licence's text as the skill has it, with LF line endings whatever a checkout gave the skill's file.
        self.assertEqual((self.solved / 'LICENSE').read_bytes(),
                         (INSTALLED / 'finalize' / 'licences' / 'CC-BY-4.0.txt').read_bytes().replace(b'\r\n', b'\n'))
        helper = (self.solved / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8')
        self.assertIn('theorem added_six', helper)       # the accepted simplification
        self.assertNotIn('unused_two', helper)           # removed by the take
        step_module = (self.solved / 'lean' / 'Small' / 'Step.lean').read_text(encoding='utf-8')
        self.assertNotIn('-- fail', step_module)         # the discarded simplification left the part as it was
        self.assertIn('theorem sq_step_strict', step_module)  # the fold-back closed the gap
        self.assertEqual((self.solved / 'lean' / 'Small' / 'Defs.lean').read_text(encoding='utf-8'), DEFS)
        records = set(package.files_under(self.solved / 'records'))
        self.assertEqual(records, {'bibliography.bib'} | {f'Small/{name}.md' for name in (
            'oddSum', 'root', 'sq_step', 'sq_step_strict', 'twice', 'twice_zero', 'helper_zero', 'simp_one', 'named_four',
            'added_six')})
        self.assertIn('increase strictly with n', (self.solved / 'records' / 'Small' / 'sq_step_strict.md').read_text(encoding='utf-8'))
        # The main theorem names only the definition module's elements, so it is compared beside the root. Its
        # statement has a binder without a name, and it is the library's statement in Challenge.lean all the same.
        self.assertEqual(read_json(self.solved / 'lean' / 'comparator.json')['theorem_names'], ['Small.root', 'Small.sq_step'])
        challenge = (self.solved / 'lean' / 'Challenge.lean').read_text(encoding='utf-8')
        self.assertIn('theorem root (n : Nat) : oddSum n = n * n := by\n  sorry', challenge)
        self.assertTrue(challenge.startswith(CHALLENGE))
        self.assertTrue(challenge.endswith('theorem Small.sq_step (n : Nat) [Inhabited Nat] : oddSum (n + 1) = oddSum n + '
                                           '(2 * n + 1) := by\n  sorry\n'))
        self.assertEqual((self.solved / 'lean' / 'Solution.lean').read_text(encoding='utf-8'),
                         'module\n\npublic import Small.Root\npublic import Small.Step\n')
        # Check.lean imports the module of each theorem it asks about. Lean loads for it what the root's module
        # imports only where that import is `public`, so the module of the main theorem is named there itself.
        self.assertTrue((self.solved / 'lean' / 'Check.lean').read_text(encoding='utf-8').startswith(
            'module\n\nimport Small.Root\nimport Small.Step\n\n'))
        meta = yaml.safe_load((self.solved / 'lean' / 'formalization.yaml').read_text(encoding='utf-8'))
        # The ORCID iD of the author goes with the name into the registry's file; the maintainer is named alone.
        self.assertEqual((meta['project']['name'], meta['project']['authors'], meta['project']['responsible_maintainers']),
                         ('Odd numbers sum to squares', [{'name': 'A. Author', 'orcid': '0000'}], ['A. Author']))
        lake = (self.scenario / 'lake-calls.txt').read_text(encoding='utf-8').split('\n')
        # One Lake build, then the statements of Challenge.lean and those of the library.
        self.assertEqual(lake[:5], ['build', *['env lean DoMathExtract.lean'] * 2, 'env lean Check.lean', ''])
        readme = (self.solved / 'README.md').read_text(encoding='utf-8')
        self.assertIn('# Odd numbers sum to squares\n\nA. Author\n', readme)
        self.assertNotIn('lean/local-packages/', readme)
        self.assertIn('The proof is by induction, in 4 modules.', readme)
        self.assertIn('The research made 2 publications.', readme)
        self.assertIn("'Small.root' depends on axioms: [propext, Quot.sound]", readme)
        # The main theorem is another theorem than the root here: the README states it after the root, and gives the
        # axioms that Lean reports for it after those of the root.
        opening = readme.split('### Where the result comes from', 1)[0]
        root, step = opening.split('```lean\n')[1:]
        self.assertEqual(root.split('\n```')[0], 'Small.root ' + ROOT_STATEMENT)
        self.assertIn('The main theorem of the paper is `Small.sq_step`.', root)
        self.assertIn('To check whether the proof of `Small.root` uses the library’s main theorem, '
                      '`Small.sq_step`, follow the argument in the Lean files.', readme)
        self.assertEqual(step.strip(), 'Small.sq_step (n : Nat) [Inhabited Nat] : '
                                       'oddSum (n + 1) = oddSum n + (2 * n + 1)\n```')
        self.assertIn('- Lean reports the following axioms for `Small.root`: propext, Quot.sound. For `Small.sq_step`: '
                      'propext, Quot.sound.\n', readme)
        # The result is the selection's sentence and the statement of the root's record. root.md is not printed.
        self.assertIn('## The result\n\nThe first n odd numbers sum to n squared.\n\nThe package record for '
                      '`Small.root` states the original proposition as follows.\n\n'
                      'For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.\n\n', opening)
        self.assertNotIn('For every natural number n, the sum of the first n odd numbers is n * n.', readme)
        self.assertIn('Install elan, Lean’s toolchain manager', readme)
        self.assertIn('Expect `sorry` warnings in `Challenge.lean`', readme)
        self.assertIn('The library itself must contain no unfinished proofs.', readme)
        self.assertIn('The research used do-math to coordinate AI researchers and reviewers.', readme)
        self.assertIn('under `evidence/`, look in `canon/evidence/` in the knowledge archive. Check the archived '
                      'version before applying it to a proof edited for this package.', readme)
        # The models are those of the sessions that made the package; nothing is said of the models of the research.
        self.assertIn('Models recorded for package work before the README and visitor review: ', readme)
        self.assertIn('The comparison list in `comparator.json` is `Small.root`, `Small.sq_step`.', readme)
        # Human review comes from the configuration. Research review has a narrower scope.
        self.assertIn('Organizers could add complete Lean proofs without that review.', readme)
        self.assertIn('The research reviews do not cover subsequent changes', readme)
        self.assertIn('self-assessed', readme)
        self.assertIn('R. Reader', readme)
        self.assertIn('The Lean statement was read against the proposition.', readme)
        self.assertIn('The AI session that chose the proof assessed that separately', readme)
        self.assertNotIn('The configuration records no human review', readme)
        self.assertIn('### Where the result comes from\n\nThe identity is classical; the records name nobody who posed it.\n\n'
                      'The AI session that chose the proof used the label `original` because the research '
                      'records did not establish prior publication. In `lean/formalization.yaml`, the entry '
                      'of type `original-proof` under `sources` includes the session’s account of earlier work. '
                      'Neither label establishes priority. '
                      'The records name no proof of it and report no search for one.\n', readme)
        # The bibliography gives no DOI, arXiv number or web address for this work, so it stands with its key, and
        # the sentence before the list says what the parentheses hold.
        self.assertIn('The identifier in parentheses is a DOI, arXiv number or web address when available. '
                      'Otherwise it is the key in `records/bibliography.bib`.\n\n'
                      '- Disquisitiones Arithmeticae, Gauss, Carl Friedrich (gauss1801). The AI session cited this work '
                      'for the problem statement or for context. It has the step in its first section.\n', readme)
        self.assertIn('The registry file lists no earlier formal proof. '
                      'The packaging run conducted no separate search for earlier formal proofs.'
                      '\n\n## Outline of the proof', readme)
        self.assertIn('For a numbered statement, `cited` identifies any source the plan calls for in place of a proof. '
                      'The `instances` list records proposed applications of general theorems. '
                      'The following declarations are marked for citation: `Small.sq_step`. '
                      'The library proves the corresponding statements in Lean.', readme)
        self.assertIn('look under `instance_of` for the source and passage. Its `key_cited` field says whether the '
                      'section containing the proof cites that source. The separate `instances` list', readme)
        self.assertIn('Open the downloaded HTML file in a browser.', readme)
        self.assertIn('The program used the research repository’s first commit to identify the module that '
                      'stated `Small.root`. It followed that module’s direct and indirect imports within `Small`. '
                      'Each imported file in `lean/` matches its version in that commit after line-ending normalization.',
                      readme)
        self.assertIn('The map follows the dependencies of `Small.root` in the library shipped in `lean/`.', readme)
        self.assertIn('The first command builds the library, `Challenge.lean` and `Solution.lean`.', readme)
        self.assertIn('the comparator configuration in `comparator.json` and the registry metadata in `formalization.yaml`',
                      readme)
        self.assertIn('defaultTargets = ["Small", "Challenge", "Solution"]',
                      (self.solved / 'lean/lakefile.toml').read_text(encoding='utf-8'))
        self.assertNotIn('names no author', readme)
        timeline = (self.solved / 'history' / 'timeline.md').read_text(encoding='utf-8')
        self.assertIn('The account of the root question was written.\n\nRecord: `canon/questions/q0.md`', timeline)  # the reader's text
        self.assertIn('A change gave the root its proof.\n\nRecord: `knowledge/changes/', timeline)
        self.assertIn('[the archive instructions](../knowledge/MANIFEST.md)', timeline)
        self.assertIn('This timeline follows the investigation, including work outside the proof presented in `lean/`.', timeline)
        self.assertIn('`withdraws` lists individual answer IDs', timeline)
        self.assertIn('In `reopens`, look under each question ID', timeline)

        # What the run leaves: the entry in the repository's README, and three files in the work folder.
        listing = (self.repository / 'README.md').read_text(encoding='utf-8')
        self.assertIn('- An earlier one.\n- [Odd numbers sum to squares](solved/odd/README.md): The first n odd numbers sum '
                      'to n squared. Lean 4.99.0; root `Small.root`.\n\n## Other\n', listing)
        self.assertEqual(sorted(path.name for path in self.work.iterdir()), ['decisions.md', 'log.json', 'report.md'])
        decisions = self.decisions()
        self.assertIn('The main theorem is `Small.sq_step` (option a)', decisions)
        self.assertIn('## Step 3: the simplification of the part aux\n\nThe program discarded the proposed edits and kept '
                      'the previous files. No usable output for simplify (aux) after 2 attempts', decisions)
        self.assertIn('g1 (draft, `Small.sq_step`): closed by `Small.sq_step_strict`', decisions)
        self.assertIn('r1 (records, `Small.added_six`): not closed. The lemma is wanted by the cross-part item.', decisions)
        self.assertIn('Cut from the draft: nothing. Rewritten in the comparison: g1.', decisions)
        self.assertIn('For a claim requested separately (`kind` set to `assertion`)', decisions)
        self.assertIn('The title is long. Kept because: It names the result.', decisions)
        # A finding that carries its passage stands there whole, on one line: the log that holds it goes with the work folder.
        self.assertIn('- the introduction: "' + KEPT['quote'].strip() + '" ' + KEPT['problem'].strip()
                      + ' Kept because: The paper is short.', decisions)
        # What the writers of the records found after the fold-back is kept in the decisions, since the work folder goes.
        self.assertIn('- `Small.sq_step_strict` (other): Its doc comment says less than it states.', decisions)
        self.assertIn('## Step 6: findings reported after the last Lean edits\n\n'
                      'After the last library edits, the record writers reported', decisions)
        # So is what the comparer of a record says of its correction, where it also says what it could not compare.
        self.assertIn('## Step 6: record corrections and limits of comparison\n\n- `Small.sq_step_strict`: A word.\n',
                      decisions)
        # The record of the step names a work in its header, and the session that checked the sources opened parts of
        # that work. sources.json goes with the work folder, so the decisions name the work with the record.
        self.assertIn('\n- gauss1801 (opened: parts of it): `Small.sq_step`\n', decisions)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The package is in place: `solved/odd/`', report)
        # Partial access limits the check even if this source is later dropped.
        self.assertIn('\n- For the final records, the retained source checks do not show full access to '
                      'gauss1801 (opened: parts of it). See `decisions.md` for the affected records '
                      'and the final paper for actual uses.\n', report)
        self.assertIn('It skipped external URLs and did not verify anchors.', report)
        self.assertNotIn('`project.authors`', report)
        # What only the user can add before a submission, and the release the registry's tools depend on.
        self.assertIn("- The library uses leanprover/lean4:v4.99.0. The registry uses tools from that Lean release", report)
        self.assertIn("read the registry's open issues for this release", report)
        self.assertIn('Check the stated publication history and source relationships.', report)
        self.assertIn('`related_formalizations` in `lean/formalization.yaml` is empty', report)
        self.assertIn('`author_endorsement` of each source', report)
        self.assertIn('The selector classified the result as original for the registry. '
                      'The records name no proof of it', decisions)
        # Started again, the command refuses: the package exists.
        self.assertEqual(self.run_command(config=config), 1)
        self.assertIn(f'{self.solved} exists', self.said)

    def test_a_stopped_run_keeps_its_work_folder_and_continues_at_the_step_that_stopped(self):
        # The review leaves no partition, twice: the step stops the run.
        broken = json.dumps({'parts': [{'id': 'core', 'modules': ['Small.Root']}], 'cross': []})
        plan = script(review=[{'output/review.json': broken}])
        plan['selection'] = [{'output/decision.json': decision(), 'output/marker.txt': 'kept'}]
        self.assertEqual(self.run_command(plan, config=self.config(), lake={'build_fails_when': 'theorem Small.sq_step'}), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.2-review`', report)
        self.assertIn('Assign these missing modules to a part: Small.Helper, Small.Step', report)
        # The report says what the user does. What sessions left is not the user's to repair.
        self.assertIn('## What to do\n\nLeave the session files intact. The reported problems come from '
                      f'the last output check, in {self.work.resolve().as_posix()}/sessions/', report)
        self.assertIn('Compare prompt.txt with output/ there.', report)
        self.assertIn('The same command with the same arguments continues at the step `2.2-review`', report)
        state = read_json(self.work / 'state.json')
        self.assertEqual([step for step in state['steps'] if not step.startswith('3-')], ['0-start', '1-selection', '2.1-take'])
        self.assertLessEqual({'state.json', 'log.json', 'decisions.md', 'report.md', 'settings.json', 'source', 'first',
                              'lib', 'sessions', 'runner'}, {path.name for path in self.work.iterdir()})
        self.assertFalse(self.solved.exists())
        self.assertEqual(len(self.calls('review')), 2)        # at most two sessions for a task
        self.assertIn('Assign these missing modules to a part:',
                      self.calls('review')[1]['prompt'])  # the second is told the reasons
        self.assertEqual((len(self.calls('selection')), len(self.calls('simplify'))), (1, 0))
        # Each product has its hash in the state, with the hashes of what its step read.
        taken = state['steps']['2.1-take']
        self.assertEqual(taken['products'], {'lib/1-taken': canon.tree_hash(self.work / 'lib' / '1-taken')})
        self.assertEqual(taken['read']['lib/0-selected'], state['steps']['1-selection']['products']['lib/0-selected'])
        self.assertEqual(read_json(self.work / 'lib' / '1-taken' / 'taken.json')['removed'], ['Small.stray', 'Small.unused_two'])

        # A product that was changed between two starts stops the run, and is named.
        helper = self.work / 'lib' / '1-taken' / 'lean' / 'Small' / 'Helper.lean'
        original = helper.read_bytes()
        helper.write_bytes(original + b'-- repaired by hand\n')
        # This start is given another bound on sessions. No product holds that bound, so the run is continued.
        self.assertEqual(self.run_command(script(), config=self.config(parallel=3)), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.2-review`', report)
        self.assertIn('The saved product lib/1-taken is missing or differs from the version recorded in state.json.', report)
        self.assertIn('If a saved product changed, restore the version that passed its step and whose hash is '
                      'recorded in `state.json`.', report)
        self.assertEqual(len(self.calls('review')), 2)
        helper.write_bytes(original)

        # A run is not continued with a configuration that differs in what its products hold, as the human review does.
        self.assertEqual(self.run_command(script(), config=self.config(human_review={'status': 'self-assessed'})), 1)
        self.assertIn('differs from this one in: configuration', self.said)

        # Started again with the same arguments, the run continues at the review and comes to its end.
        again = script()
        again['selection'] = [{'output/decision.json': decision(main='Small.root')}]  # would be another choice, were it asked
        # The session that checks the sources of this start opens in full the work that the header of a record names.
        again['sources'] = [{**again['sources'][0], 'output/sources.json': json.dumps([
            {'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1', 'opened': 'full', 'note': '',
             'attributions': [QUOTED]}])}]
        self.closed = CLOSED  # what the paper command of this start closes without a person
        self.assertEqual(self.run_command(again, config=self.config()), 0, self.said)
        self.assertEqual(len(self.calls('selection')), 1)      # an accepted output is not made again
        self.assertEqual(len(self.calls('selection-read')), 1)
        self.assertEqual(len(self.calls('review')), 3)
        self.assertEqual(self.steps().count('2.1-take'), 1)    # a step that passed is not made again
        self.assertEqual(self.steps().count('2.2-review'), 2)  # the start that found the changed product did not enter it
        self.assertEqual(self.steps().count('3-archive'), 1)
        self.assertEqual(self.produced[0]['resume'], False)
        # With the main theorem, Challenge.lean did not build: the root alone is compared, and the reason is recorded.
        self.assertEqual(read_json(self.solved / 'lean' / 'comparator.json')['theorem_names'], ['Small.root'])
        self.assertNotIn('Small.sq_step', (self.solved / 'lean' / 'Challenge.lean').read_text(encoding='utf-8'))
        self.assertEqual((self.solved / 'lean' / 'Solution.lean').read_text(encoding='utf-8'), 'module\n\npublic import Small.Root\n')
        self.assertIn('Only the root was compared. Including the main theorem `Small.sq_step` in Challenge.lean failed: '
                      'lake build ended with exit code 1', self.decisions())
        self.assertEqual((self.scenario / 'lake-calls.txt').read_text(encoding='utf-8').split('\n')[:6],
                         ['build', 'build', *['env lean DoMathExtract.lean'] * 2, 'env lean Check.lean', ''])
        self.assertIn('#print axioms Small.sq_step', (self.solved / 'lean' / 'Check.lean').read_text(encoding='utf-8'))
        self.assertIn('#check @Small.sq_step\n#print axioms Small.sq_step',
                      (self.solved / 'lean/Check.lean').read_text(encoding='utf-8'))
        # No author was configured: no line stands between the title and the result, the README says that
        # `lean/formalization.yaml` names none, and the report says what the user fills in.
        self.assertTrue((self.solved / 'README.md').read_text(encoding='utf-8').startswith(
            '# Odd numbers sum to squares\n\n## The result\n'))
        self.assertIn('names no author and no responsible maintainer', (self.solved / 'README.md').read_text(encoding='utf-8'))
        # No review by a person was configured either, and the README says so.
        self.assertIn('The configuration records no human review of the proof or human comparison of the Lean '
                      'statement with the original question.\n', (self.solved / 'README.md').read_text(encoding='utf-8'))
        self.assertIn('`project.authors` and `project.responsible_maintainers`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(self.produced[-1]['title_page'], {'authors': [], 'msc2020': ['05A15']})
        # What the paper command closed without a person is in the decisions and in the report.
        decisions, report = self.decisions(), (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('## Stage 4: changes and remaining findings after paper repairs', decisions)
        self.assertIn('- The removal check found no match in the running text for “equivalently, the block sums '
                      'to a difference of squares” (from the abstract). The comparison identified the claim as '
                      '"The block sum is a difference of squares." The nearest declaration was `Small.sq_step`. '
                      'It states the sum additively.', decisions)
        self.assertIn('- The removal check found no match in the running text for “as Gauss shows for every block” '
                      '(from the proof of Lemma 1.1). The comparison found no support in the supplied evidence for '
                      'the attribution to `gauss1801`. The words kept of the work speak of the single step.', decisions)
        self.assertIn('clear a finding while leaving the formula in the proof.', decisions)
        self.assertIn('- Lemma 1.1 (`lem:step`) was restated to match `Small.sq_step`.', decisions)
        self.assertIn('The comparison after the restatement still found a difference: The range of n.', decisions)
        self.assertIn('The removal check cleared 2 findings because it found no match for the quoted material '
                      'in the running text. Several findings can concern one passage.', report)
        self.assertIn('The closing pass restated 1 statement to address reported differences.', report)
        self.assertIn('- In the paper, Lemma 1.1 still differs from the declaration `Small.sq_step` that it states: The '
                      'range of n.', report)
        # A passage that a repair wrote during the closing pass and that no declaration covers stays, and both say so.
        self.assertIn('The comparison after a typesetting repair flagged “Hence every block sum is positive.” '
                      '(from the running text of the section "The step"). This finding remains unresolved.', decisions)
        self.assertIn('The comparison identified the claim as "The block sums are positive." The nearest declaration '
                      'was `Small.sq_step`. No declaration bounds a block sum.', decisions)
        self.assertIn('Readers checking attributions in the running text had source quotations only when '
                      'the draft supplied them.', report)
        self.assertIn('The comparison of the running text after typesetting repairs reported 1 finding about '
                      'unsupported claims or attributions.', report)
        # A statement that a repair of the typesetting changed and that then differs stays as it is, and so does a
        # line that is still too wide. The decisions have each, and the report lists both as not verified.
        self.assertIn('- In the final manuscript, Theorem 1.2 (`thm:main`) differs '
                      'from `Small.root`. The sum starts at 1.', decisions)
        self.assertIn('- A line of the typeset paper is wider than the text block: paper.tex, line 40: TeX set a line '
                      '12pt wider than the text block', decisions)
        self.assertIn('- In the paper, Theorem 1.2 still differs from the declaration `Small.root` that it states: The '
                      'sum starts at 1.', report)
        self.assertIn('- The typeset paper has 1 line wider than the text block; `decisions.md` names each.', report)
        # Every work that a header names was opened in full, so neither file says of a work that it was not.
        self.assertNotIn('the retained source checks do not show full access', report)
        self.assertNotIn('limits on source access', decisions)
        self.assertIn("The library is built with Lean 4.99.0. Install elan, Lean’s toolchain manager, "
                      "following Lean’s installation instructions.",
                      (self.solved / 'README.md').read_text(encoding='utf-8'))
        self.assertEqual(sorted(path.name for path in self.work.iterdir()), ['decisions.md', 'log.json', 'report.md'])

    def test_an_output_that_fails_its_exit_check_is_sent_back_with_what_the_check_found(self):
        """A production retry receives diagnostics. Independent assessments restart with the original evidence."""
        # Give these tasks their actual guides on both launches, in place of the one-line fixture instructions.
        for name in ('common', 'history-write', 'history-read', 'records-write', 'records-compare'):
            shutil.copyfile(INSTALLED / 'finalize' / (name + '.md'), self.skill / 'finalize' / (name + '.md'))
        good = script()
        taken_helper = module_text('\n\n'.join(part for part in HELPER_PARTS if part != UNUSED))
        strict = record_text('The sums increase strictly.')
        # A summary can identify a listed proof by name. Only the extra word exceeds the limit.
        items = [{'group': '', 'items': [f'`Small.{name}`: a proof' for name in
                                          ('root', 'sq_step', 'twice_zero', 'helper_zero')]}]
        summary = 'The reviewer checked `Small.root`. ' + 'word ' * 115 + 'end.'
        self.assertEqual(len(summary.split()), 120)
        entries = json.loads(good['history-write'][0]['output/entries.json'])
        entries[0].update(text=summary, list=items)
        good['history-write'][0]['output/entries.json'] = json.dumps(entries)
        long_entry = dict(entries[0], text=summary + ' More.')
        self.assertEqual(package.entry_problems(17, summary, items), [])
        length_error, = package.entry_problems(17, long_entry['text'], items)
        self.assertIn('event 17 has 121 words', length_error)
        self.assertIn('at most 120 words', length_error)
        self.assertNotIn('not in these sentences', length_error)
        faulty = {
            # The first claim has no verdict. The second does not hold and does not say whether it is printed.
            'selection-read': {'output/reading.json': json.dumps({'claims': [
                {'option': 'a', 'claim': 'It rests on the step.'},
                {'option': 'a', 'claim': 'It has four modules.', 'holds': False, 'correction': 'It has three.',
                 'changes_comparison': False}]})},
            'review': {'output/review.json': json.dumps({'parts': [{'id': 'core', 'modules': ['Small.Root', 'Small.Helper']}],
                                                         'cross': [{'id': 'x1', 'owner': 'nobody', 'what': 'w'}]})},
            'simplify:core': {'output/lean/Small/Step.lean': STEP, 'output/report.json': json.dumps(
                {'deleted': [], 'cross': [{'id': 'x1', 'done': True}]})},
            'arrange': {'@copy': [['lean', 'output/lean']], 'output/lean/Small/Helper.lean': taken_helper,
                        'output/renames.json': '{}', 'output/removed.json': '[]'},
            'records-write:5-01': {'output/records/Small/added_six.md': record_text('Six terms.'), 'output/findings.json': '[]'},
            'records-compare:5-01': {'output/verdicts.json': json.dumps([{'declaration': 'Small.added_six', 'verdict': 'agrees'}])},
            # The second entry is of a work that no record cites: it keeps words of the work and names no sentence.
            'sources': {'@copy': [['bibliography.bib', 'output/bibliography.bib']], 'output/requests.json': '[]',
                        'output/sources.json': json.dumps([
                            {'status': 'verified', 'identifier': 'isbn:1'},
                            {'key': 'euler1748', 'status': 'verified', 'identifier': 'isbn:2', 'opened': 'parts',
                             'attributions': [{'declaration': 'Small.sq_step', 'place': 'Chapter 1',
                                               'quote': 'Words of the work.'}]}])},
            'foldback': {'output/report.json': json.dumps({'deleted': [], 'items': [
                {'id': 'g1', 'closed': True, 'declarations': ['Small.sq_step_strict'], 'note': ''}]})},
            'records-write:6-01': {'output/records/Small/sq_step_strict.md': strict.replace('---\n', '---\nproves: Small.sq_step\n', 1),
                                   'output/findings.json': '[]'},
            'records-compare:6-01': {'output/verdicts.json': json.dumps([{'declaration': 'Small.sq_step_strict',
                                                                          'verdict': 'corrected', 'difference': 'A word.'}])},
            'draft-compare': {'output/verdicts.json': json.dumps([{'id': 'g1', 'verdict': 'rewritten', 'text': ''}])},
            'history-write': {'output/entries.json': json.dumps([long_entry])},
            'history-read': {'output/verdicts.json': json.dumps([{'event': 1, 'verdict': 'corrected', 'text': long_entry['text']},
                                                                 {'event': 2, 'verdict': 'corrected', 'text': ''}])},
            # The first file uses a figure that facts.json does not have. The second links to a file that the package
            # does not have, and holds a placeholder whose key has a form that the program does not fill.
            'readme-write': {'output/outline.md': 'The paper has {{facts.pages}} pages.\n',
                             'output/obtained.md': 'See [the notes](notes/absent.md), of {{facts.days-of-work}} days.\n'},
            'package-read': {'output/findings.json': json.dumps([{'file': 'README.md', 'quote': 'by induction'}])},
        }
        plan = {key: ([faulty[key]] if key in faulty else []) + entries for key, entries in good.items()}
        plan['package-read'][1] = {'output/findings.json': json.dumps([
            {'file': 'README.md', 'quote': 'The proof is by induction', 'problem': 'The outline does not say on what.'}])}
        plan['readme-write:correction'] = [{'output/outline.md': 'The proof is by induction on n.\n',
                                            'output/obtained.md': 'The research made {{facts.publications}} publication.\n'}]
        self.assertEqual(self.run_command(plan, config=self.config()), 0, self.said)
        attempts = {}
        for call in self.calls():
            attempts.setdefault(call['kind'] + ':' + str(call['section']), []).append(call)
        log = read_json(self.work / 'log.json')
        for key, wanted in (
                ('selection-read:None', 'claim 1 has no verdict'),
                ('selection-read:None', 'Claim 2: when "holds" is false, supply a nonempty "correction" and '
                                        'Boolean values for "changes_comparison" and "printed".'),
                ('review:None', 'Assign these missing modules to a part: Small.Step'),
                ('review:None', 'Item x1: set owner to the ID of an existing part.'),
                ('simplify:core', 'Small.Step is not a module of this part'),
                ('arrange:None', 'nor among those removed: Small.added_six'),
                ('records-write:5-01', 'records/Small/named_four.md was not written'),
                ('records-compare:5-01', "Small.named_four: give a verdict of 'agrees' or 'corrected'."),
                ('sources:5', 'sources.json has no status of "verified" or "removed" for gauss1801'),
                ('sources:5', 'An entry in sources.json is missing its bibliography key. Supply it in "key".'),
                ('sources:5', 'sources.json: for euler1748, supply an array of "attributions". '
                              'Each entry needs nonempty strings for "declaration", "sentence", "place", "quote"'),
                ('foldback:Small', 'Item r1: include an entry in the `items` array in report.json. '
                                   'Set `closed` to true or false and explain the outcome in `note`.'),
                ('records-write:6-01', 'omit the header entry `proves: Small.sq_step`. '
                                       'Lean did not confirm that relationship in this library.'),
                ('records-compare:6-01', 'records/Small/sq_step_strict.md was not written'),
                ('draft-compare:None', 'g1 is rewritten and verdicts.json does not give the text'),
                ('history-write:01', 'Event 2: provide a nonempty text field in entries.json.'),
                ('history-write:01', 'event 1 has 121 words'),
                ('history-read:01', 'event 1 has 121 words'),
                ('history-read:01', 'Event 1: return the full list with the corrected text.'),
                ('history-read:01', 'Event 2: include the corrected text.'),
                ('readme-write:None', 'outline.md: {{facts.pages}} refers to a missing key. Use a key from facts.json'),
                ('readme-write:None', 'obtained.md: the link to notes/absent.md does not resolve.'),
                ('readme-write:None', 'obtained.md: use {{facts.<key>}} for each figure. '
                                      'Replace <key> with the exact key from facts.json.'),
                ('package-read:None', 'Each finding needs a file path in "file", a description in "problem" and '
                                      'a string in "quote".')):
            self.assertEqual(len(attempts[key]), 2, key)
            first, retry = attempts[key]
            self.assertNotIn(wanted, first['prompt'])
            if retry['kind'] in ('selection-read', 'records-compare', 'sources', 'draft-compare', 'history-read', 'package-read'):
                self.assert_independent_retry(retry, wanted, first=first, log=log)
            else:
                self.assertIn(wanted, retry['prompt'], key)
                self.assertTrue(any(name.startswith('previous-output/') for name in retry['given']), key)
        retry = attempts['history-write:01'][1]['prompt'].split('## Retrying this task', 1)[1]
        self.assertIn('at most 120 words', retry)
        self.assertNotIn('not in these sentences', retry)
        self.assertNotIn('121 words', attempts['history-read:01'][1]['prompt'])
        timeline = (self.solved / 'history/timeline.md').read_text(encoding='utf-8')
        self.assertIn(summary + '\n\n' + '\n'.join('- ' + item for item in items[0]['items']), timeline)
        for key, limits in {
                'history-write:01': ('versions_at_publication', 'A different number means another proof was in place.'),
                'history-read:01': ('versions_at_publication', 'An accepted resolution can cite a proof that was deferred.'),
                'records-write:5-01': ('When the earlier header has one', 'with `confirmed` true'),
                'records-compare:5-01': ('`confirmed` tells you whether Lean confirmed that relation',
                                         'even if the writer removed the key', 'applies only to the earlier relation',
                                         'You have no bibliography, so leave source verification to the source reader.'),
        }.items():
            for call in attempts[key]:
                for limit in limits:
                    self.assertIn(limit, call['prompt'], key)
        # What the reader of the package found in the prose went to a correcting session, with the prose as it was.
        correction = attempts['readme-write:correction'][0]
        self.assertLessEqual({'findings.json', 'previous/outline.md', 'previous/obtained.md', 'facts.json'}, set(correction['given']))
        readme = (self.solved / 'README.md').read_text(encoding='utf-8')
        self.assertIn('The proof is by induction on n.', readme)
        self.assertNotIn('in 4 modules', readme)
        self.assertIn('The visitor reported the following issues. The writer returned both the proof outline and '
                      'the history section of the README. The visitor did not read the replacement text again.', self.decisions())
        self.assertEqual(self.decisions().count('README.md, at "The proof is by induction": The outline does not say on what.'), 1)
        self.assertIn('added_six', (self.solved / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'))

    def test_a_part_that_builds_and_leaves_a_proof_open_is_discarded_at_the_merge(self):
        # A part is accepted on its build, which a proof left open passes. The merge reads the index and finds it.
        plan = script()
        plan['simplify:aux'] = [{
            'output/lean/Small/Step.lean': STEP.replace('\n\nend Small', '\n\n' + theorem('open_seven', ': oddSum 7 = 49')
                                                        + '\n\n' + theorem('open_eight', ': oddSum 8 = 64') + '\n\nend Small'),
            'output/report.json': json.dumps({'deleted': [], 'cross': [], 'notes': ''})}]
        # The other part moves what one of its two modules holds into the other and deletes the emptied module.
        joined = module_text('\n\n'.join([part for part in HELPER_PARTS if part != UNUSED]
                                         + [theorem('added_six', ': oddSum 6 = 36', proof='rfl'), ROOT_PROOF]),
                             imports=('Small.Defs', 'Small.Step'))
        plan['simplify:core'] = [{
            'output/lean/Small/Root.lean': joined,
            'output/report.json': json.dumps({'deleted': ['lean/Small/Helper.lean'],
                                              'cross': [{'id': 'x1', 'done': True, 'note': ''}], 'notes': ''})}]
        with patch('finalize.Run.arrange', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.4-arrange`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(read_json(self.work / 'lib' / '3-parts' / 'parts.json'), {'accepted': ['core', 'aux'], 'discarded': []})
        # A step that builds the library holds its definition modules against the files of the first commit, so
        # `first` is among the products whose hash the step compared before it began.
        steps = read_json(self.work / 'state.json')['steps']
        self.assertEqual([steps[sid]['read'].get('first') for sid in ('2.3-simplify', '2.4-merge')],
                         [steps['0-start']['products']['first']] * 2)
        # The library with both parts does not pass the check of the merge, so the parts are added one at a time under
        # that check: the part that brought the open proof is discarded, and the run goes on with the other.
        self.assertEqual(read_json(self.work / 'lib' / '4-merged' / 'merge.json'), {'merged': ['core'], 'discarded': ['aux']})
        # Every problem of that check is in the decisions, and not the first of them alone.
        self.assertIn('The program discarded part aux because the merged library failed this check: Small.open_eight is '
                      'not proved from the allowed axioms: sorryAx; Small.open_seven is not proved from the allowed axioms: '
                      'sorryAx', self.decisions())
        merged = self.work / 'lib' / '4-merged' / 'lean' / 'Small'
        self.assertEqual((merged / 'Step.lean').read_text(encoding='utf-8'), STEP)
        # The module that the accepted part deleted is gone from the merged library, and what it held is in the other.
        self.assertFalse((merged / 'Helper.lean').exists())
        self.assertEqual((merged / 'Root.lean').read_text(encoding='utf-8'), joined)

    def test_a_part_and_an_arrangement_that_change_the_main_theorem_or_do_without_it_are_not_accepted(self):
        # The package describes the main theorem as stated at selection, and
        # presents the root as proved from that theorem. A part that states the theorem otherwise passes its
        # build, since what uses the theorem still compiles. So does a part that gives the root a proof without the
        # theorem, which stays in the library and states what it stated. An arrangement that does both builds as well.
        # Each part and the arrangement are compared with the theorem as it stood before, and what the proofs name is
        # followed from the root.
        weaker = STEP.replace('oddSum (n + 1) = oddSum n + (2 * n + 1)', 'oddSum n < oddSum (n + 1) + 1')
        self.assertNotEqual(weaker, STEP)
        apart = module_text(theorem('root', ROOT_STATEMENT, uses=['helper_zero', 'twice_zero'], proof='rfl',
                                    doc='The sum of the first `n` odd numbers is the square of `n`.'),
                            imports=('Small.Defs', 'Small.Helper'))
        plan = script()
        plan['simplify:core'] = [{'output/lean/Small/Root.lean': apart,
                                  'output/report.json': json.dumps({'deleted': [], 'notes': '',
                                                                    'cross': [{'id': 'x1', 'done': False, 'note': ''}]})}]
        plan['simplify:aux'] = [{'output/lean/Small/Step.lean': weaker,
                                 'output/report.json': json.dumps({'deleted': [], 'cross': [], 'notes': ''})}]
        plan['arrange'] = [{**plan['arrange'][0], 'output/lean/Small/Root.lean': apart,
                            'output/lean/Small/Step.lean': weaker}] + plan['arrange']
        with patch('finalize.Run.records', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.5-records`', (self.work / 'report.md').read_text(encoding='utf-8'))
        # Each part is held to the comparison that the merge makes when its session returns it, so the session is told
        # what was found. The second session of each part returns the same files, and the part is discarded with that
        # reason: nothing of either reaches the merge.
        self.assertEqual(read_json(self.work / 'lib' / '3-parts' / 'parts.json'), {'accepted': [], 'discarded': ['core', 'aux']})
        self.assertEqual(read_json(self.work / 'lib' / '4-merged' / 'merge.json'), {'merged': [], 'discarded': []})
        without = ('The revised proof of Small.root no longer depends on the main theorem Small.sq_step. '
                   'The package requires a proof that uses it.')
        changed = ('In the check of the main theorem Small.sq_step against the library before this step, '
                   f'the statement hash of Small.sq_step differs. {MATCH_HASH_WORDS} `match_hash` differs for '
                   'Small.sq_step. The package describes the main theorem as stated at selection.')
        decisions = self.decisions()
        for part, reason in (('core', without), ('aux', changed)):
            first, second = [call for call in self.calls('simplify') if call['section'] == part]
            self.assertTrue(reason not in first['prompt'] and reason in second['prompt'], second['prompt'])
            self.assertIn(f'## Step 3: the simplification of the part {part}\n\nThe program discarded the proposed edits and '
                          f'kept the previous files. No usable output for simplify ({part}) after 2 attempts.', decisions)
            self.assertIn(reason, decisions)
        # The first arrangement went back to a second session, which was told both.
        first, second = self.calls('arrange')
        for reason in (without, changed):
            self.assertTrue(reason not in first['prompt'] and reason in second['prompt'], second['prompt'])
        for folder in ('4-merged', '4-arranged'):
            modules = self.work / 'lib' / folder / 'lean' / 'Small'
            self.assertEqual((modules / 'Step.lean').read_text(encoding='utf-8'), STEP)
            self.assertIn('have h1 := sq_step', (modules / 'Root.lean').read_text(encoding='utf-8'))

    def test_a_rename_cannot_overwrite_the_record_of_a_declaration_that_kept_its_name(self):
        plan = script()
        plan['arrange'].insert(0, {**plan['arrange'][0],
                                   'output/renames.json': json.dumps({'Small.helper_zero': 'Small.root'})})
        with patch('finalize.Run.records', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
        first, retry = self.calls('arrange')
        self.assertIn('would both supply the record for Small.root', retry['prompt'])
        records = self.work / 'lib/4-arranged/records/Small'
        before = self.work / 'lib/1-taken/records/Small'
        for name in ('root', 'helper_zero'):
            self.assertEqual((records / (name + '.md')).read_bytes(), (before / (name + '.md')).read_bytes())

    def test_a_last_change_that_changes_what_the_main_theorem_states_goes_back_to_its_session_and_is_discarded(self):
        self.from_the_records()
        plan = script()
        plan['foldback'][0]['output/lean/Small/Step.lean'] = plan['foldback'][0]['output/lean/Small/Step.lean'].replace(
            'oddSum (n + 1) = oddSum n + (2 * n + 1)', 'oddSum n < oddSum (n + 1) + 1')
        with patch('finalize.Run.records_again', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        folded = self.work / 'lib' / '6-folded'
        outcome = read_json(folded / 'foldback.json')
        self.assertEqual((outcome['merged'], outcome['discarded']), ([], []))
        self.assertEqual((folded / 'lean' / 'Small' / 'Step.lean').read_text(encoding='utf-8'), STEP)
        # The session was told what the comparison found, and a second session returned the same change.
        found = ('In the check of the main theorem Small.sq_step against the library before this step, '
                 'the statement hash of Small.sq_step differs.')
        first, second = self.calls('foldback')
        self.assertTrue(found not in first['prompt'] and found in second['prompt'], second['prompt'])
        decisions = self.decisions()
        self.assertIn('## Step 6: the fold-back of the part Small\n\nThe program discarded the proposed edits and kept the '
                      'previous files. No usable output for foldback (Small) after 2 attempts.', decisions)
        self.assertIn(found, decisions)
        self.assertIn('g1 (draft, `Small.sq_step`): not closed. '
                      'The program discarded the edits to this part and kept the previous files.',
                      decisions)

    def test_a_manuscript_that_fails_its_typesetting_as_it_is_written_stops_the_run_and_the_next_start_writes_it_anew(self):
        self.from_the_records()
        self.failing = True
        self.assertEqual(self.run_command(script(), config=self.config()), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `4-paper`', report)
        self.assertIn('- typesetting, after 3 repairs: TeX stopped at line 12.\n', report)
        # A problem is given whole, however long it is: the operator reads in it what TeX lacks.
        self.assertIn('- typesetting, after 3 repairs: The log ends: ' + ('Overfull hbox. ' * 60).strip() + '\n', report)
        # The report says what the user does, and prints no JSON.
        self.assertIn('## What to do\n\nReview the reported problems.', report)
        self.assertIn('On restart, the command deletes the failed manuscript and writes a new one from the draft.', report)
        self.assertNotIn('{"', report)
        # Nothing takes up a manuscript that failed in the run that wrote it: started again, the command deletes it and
        # writes the paper anew.
        self.failing = False
        # At the end of this start another program holds the folder of the sessions, which Windows then refuses to delete.
        real = finalize.remove_tree

        def held(path):
            if Path(path) == self.work / 'sessions':
                raise PermissionError(13, 'The folder is in use by another program', str(path))
            real(path)

        with patch('finalize.remove_tree', side_effect=held):
            self.assertEqual(self.run_command(script(), config=self.config()), 0, self.said)
        self.assertEqual([call['resume'] for call in self.produced if call['out'] == 'paper'], [False, False])
        # The run has come to its end all the same: the package is in place, and the report names what is left.
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The package is in place: `solved/odd/`', report)
        self.assertIn('## What could not be deleted', report)
        self.assertIn('- `sessions`: ', report)
        self.assertEqual(sorted(path.name for path in self.work.iterdir()), ['decisions.md', 'log.json', 'report.md', 'sessions'])

    def test_a_finished_manuscript_that_its_closing_pass_leaves_failing_is_typeset_once_and_only_then_written_anew(self):
        self.from_the_records()
        folder = self.work / 'paper'
        kept = 'On restart, the command keeps the manuscript and repeats the automated checks, typesetting and repairs.'
        anew = 'On restart, the command deletes the failed manuscript and writes a new one from the draft.'
        written = lambda: [call['resume'] for call in self.produced if call['out'] == 'paper']

        def typeset_pass(complete):
            """Stands in for paper.typeset_only: the pass adds its events to the log, and the PDF when it is complete."""
            def made(view, out, *given, **options):
                log = read_json(out / 'log.json')
                if complete:
                    (out / 'paper.pdf').write_bytes(b'%PDF-1.4 typeset later\n')
                write_json(out / 'log.json', log + [{'event': 'typeset only'}, {
                    'event': 'end', 'status': 'complete', 'open': [], 'kept': []} if complete else log[-1]])
                return 0 if complete else 2
            return made

        def stopped():
            """A start that the manuscript stops at the paper: what its report tells the user to do."""
            self.assertEqual(self.run_command(script(), config=self.config()), 2, self.said)
            report = (self.work / 'report.md').read_text(encoding='utf-8')
            self.assertIn('The run stopped at the step `4-paper`', report)
            self.assertIn('- typesetting, after 3 repairs: TeX stopped at line 12.\n', report)
            return report.split('## What to do\n\n')[1]

        # The paper command finishes the manuscript, and the pass that closes what it left open leaves the typesetting
        # failing. The readings and the comparisons of that manuscript stand, so the next start keeps it.
        self.failing = 'closing'
        todo = stopped()
        self.assertIn(kept, todo)
        self.assertNotIn(anew, todo)
        # That start makes the machine checks and the typesetting once more, on the manuscript that is there. They
        # fail again, and the report now says that the next start writes the paper anew.
        with patch('paper.typeset_only', side_effect=typeset_pass(False)) as typeset:
            todo = stopped()
        self.assertEqual((typeset.call_count, written()), (1, [False]))
        self.assertIn(anew, todo)
        self.assertNotIn(kept, todo)
        # The start after that deletes the manuscript and has the paper written anew. This paper fails in its closing
        # pass as well; were paper.typeset_only called in this start, it would refuse the stand-in's folder.
        todo = stopped()
        self.assertEqual(written(), [False, False])
        self.assertIn(kept, todo)
        self.assertFalse((folder / 'paper.pdf').exists())
        # This time the typesetting passes: the paper is the manuscript that was kept, and the run comes to its end.
        self.failing = False
        with patch('paper.typeset_only', side_effect=typeset_pass(True)) as typeset:
            self.assertEqual(self.run_command(script(), config=self.config()), 0, self.said)
        self.assertEqual((typeset.call_count, written()), (1, [False, False]))
        self.assertEqual((self.solved / 'paper' / 'paper.pdf').read_bytes(), b'%PDF-1.4 typeset later\n')

    def test_restart_before_the_final_check_verifies_the_listing_and_report_inputs(self):
        self.from_the_records()
        with patch('finalize.Run.final_check', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(script(), config=self.config()), 2)
        facts = self.work / 'facts.json'
        original = facts.read_bytes()
        write_json(facts, {**read_json(facts), 'title': 'Another result'})
        self.assertEqual(self.run_command(config=self.config()), 2)
        self.assertIn('The saved product facts.json is missing or differs', package.read_text(self.work / 'report.md'))
        self.assertNotIn('6-check', read_json(self.work / 'state.json')['steps'])
        self.assertFalse(self.solved.exists())
        self.assertNotIn('(solved/odd/README.md)', package.read_text(self.repository / 'README.md'))
        facts.write_bytes(original)
        self.assertEqual(self.run_command(config=self.config()), 0, self.said)
        self.assertIn('[Odd numbers sum to squares](solved/odd/README.md)', package.read_text(self.repository / 'README.md'))

    def test_placement_rechecks_the_package_on_either_side_of_the_rename(self):
        self.from_the_records()
        with patch('finalize.rename_directory', side_effect=PermissionError('busy')):
            self.assertEqual(self.run_command(script(), config=self.config()), 2)
        for folder in (self.work / 'package', self.solved):
            pdf = folder / 'paper' / 'paper.pdf'
            manifest = folder / 'MANIFEST.sha256'
            before, listing = pdf.read_bytes(), manifest.read_bytes()
            pdf.unlink()
            self.assertEqual(self.run_command(config=self.config()), 2)
            self.assertIn('differs from the package', package.read_text(self.work / 'report.md'))
            package.write_text(manifest, package.manifest_text(folder))
            self.assertEqual(self.run_command(config=self.config()), 2)
            self.assertTrue((self.work / 'state.json').is_file())
            self.assertNotIn('(solved/odd/README.md)', package.read_text(self.repository / 'README.md'))
            pdf.write_bytes(before)
            manifest.write_bytes(listing)
            if folder != self.solved:
                with patch('package.add_solved_entry', side_effect=PermissionError('busy')):
                    self.assertEqual(self.run_command(config=self.config()), 2)
        self.assertEqual(self.run_command(config=self.config()), 0, self.said)

    def test_an_end_that_is_held_up_or_interrupted_is_entered_again_or_refused_by_the_next_start(self):
        self.from_the_records()
        held = PermissionError(13, 'It is in use by another program')

        def stopped_at_the_end():
            report = (self.work / 'report.md').read_text(encoding='utf-8')
            self.assertIn('The run stopped at its end, after every step had passed.', report)
            self.assertIn('It is in use by another program', report)

        # The first start cannot move the package, because another program holds its folder. The run stops there as
        # a step stops it, and the package stays whole in the work folder.
        with patch('finalize.rename_directory', side_effect=held):
            self.assertEqual(self.run_command(script(), config=self.config()), 2)
        stopped_at_the_end()
        self.assertTrue((self.work / 'package' / 'README.md').is_file())
        self.assertFalse(self.solved.exists())
        # The second start moves the package, and is interrupted when the repository's README has no entry yet.
        with patch('package.add_solved_entry', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_command(config=self.config())
        self.assertTrue((self.solved / 'README.md').is_file())
        self.assertFalse((self.work / 'package').exists())
        self.assertNotIn('(solved/odd/README.md)', (self.repository / 'README.md').read_text(encoding='utf-8'))
        # The third start enters the end again and cannot write the repository's README. It stops in the same way,
        # with a report of its own and not with an error of the program.
        (self.work / 'report.md').unlink()
        with patch('package.add_solved_entry', side_effect=held):
            self.assertEqual(self.run_command(config=self.config()), 2)
        stopped_at_the_end()
        # The fourth start enters the end again, and is interrupted while it deletes the files of the run.
        real = finalize.remove_tree

        def interrupted(path):
            if Path(path) == self.work / 'sessions':
                raise KeyboardInterrupt
            real(path)

        with patch('finalize.remove_tree', side_effect=interrupted), self.assertRaises(KeyboardInterrupt):
            self.run_command(config=self.config())
        self.assertEqual((self.repository / 'README.md').read_text(encoding='utf-8').count('(solved/odd/README.md)'), 1)
        self.assertIn('The package is in place: `solved/odd/`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertTrue((self.work / 'sessions').is_dir())
        # The run has ended. The next start refuses as after any run that ended, although files of the run are left.
        self.assertEqual(self.run_command(config=self.config()), 1)
        self.assertIn(f'{self.solved} exists', self.said)

    def test_resume_after_repository_readme_lock_timeout_preserves_the_other_entry(self):
        self.from_the_records()
        readme = self.repository / 'README.md'
        lock = self.work.parent / 'solved-readme.lock'
        with patch('finalize.InstanceLock') as acquire, patch('package.add_solved_entry') as add:
            acquire.return_value.__enter__.side_effect = RuntimeError('The repository README lock is already held.')
            self.assertEqual(self.run_command(script(), config=self.config()), 2, self.said)
            self.assertEqual(acquire.call_args.args[0], lock)
            add.assert_not_called()
        self.assertIn('repository README lock', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertTrue((self.solved / 'README.md').is_file())
        self.assertNotIn('(solved/odd/README.md)', readme.read_text(encoding='utf-8'))

        original = package.add_solved_entry
        with finalize.InstanceLock(lock):
            self.assertTrue(original(readme, 'even', '- [Even](solved/even/README.md)'))

        def check_lock(path, name, entry):
            with self.assertRaises(RuntimeError), finalize.InstanceLock(lock):
                self.fail('A second writer acquired the repository README lock during the update.')
            return original(path, name, entry)

        with patch('package.add_solved_entry', side_effect=check_lock) as update:
            self.assertEqual(self.run_command(config=self.config()), 0, self.said)
        update.assert_called_once()
        with finalize.InstanceLock(lock):
            listing = readme.read_text(encoding='utf-8')
        for name in ('odd', 'even'):
            self.assertEqual(listing.count(f'(solved/{name}/README.md)'), 1)

    def test_a_state_that_cannot_be_deleted_at_the_end_keeps_the_files_of_the_run_for_the_start_that_ends_it(self):
        self.from_the_records()
        real = Path.unlink

        def held(path, missing_ok=False):
            if path == self.work / 'state.json':
                raise PermissionError(13, 'The file is in use by another program', str(path))
            real(path, missing_ok=missing_ok)

        # At the end of this start another program holds state.json, which Windows then refuses to delete.
        with patch.object(Path, 'unlink', autospec=True, side_effect=held):
            self.assertEqual(self.run_command(script(), config=self.config()), 0, self.said)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The package is in place: `solved/odd/`', report)
        self.assertIn('## What could not be deleted', report)
        self.assertIn('- `state.json`: ', report)
        self.assertIn('Start the same command again with the same arguments', report)
        # With the state kept, a start takes the run up again, so nothing that such a start reads was deleted.
        self.assertLessEqual({'state.json', 'settings.json', 'source', 'freeze.json', 'facts.json', 'lib', 'paper'},
                             {path.name for path in self.work.iterdir()})
        # That start enters the end again, deletes what the first could not, and leaves what any run leaves.
        self.assertEqual(self.run_command(config=self.config()), 0, self.said)
        self.assertNotIn('## What could not be deleted', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(sorted(path.name for path in self.work.iterdir()), ['decisions.md', 'log.json', 'report.md'])
        self.assertEqual((self.repository / 'README.md').read_text(encoding='utf-8').count('(solved/odd/README.md)'), 1)

    def test_a_start_that_ends_before_it_wrote_its_state_leaves_no_run_to_continue(self):
        # A new run writes state.json after its `start` event and its first decision. This start is interrupted
        # at that decision, so it leaves a folder that holds no run.
        with patch('finalize.Run.decide', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_command(config=self.config())
        self.assertTrue((self.work / 'log.json').is_file())
        self.assertFalse((self.work / 'state.json').exists())
        # The next start begins anew and continues nothing: its log opens with `start`, and its decisions with the
        # commit and the definition modules. It is interrupted before the first stage.
        with patch('finalize.Run.load', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_command(config=self.config())
        self.assertTrue((self.work / 'state.json').is_file())
        self.assertEqual([event['event'] for event in read_json(self.work / 'log.json')], ['start'])
        self.assertIn('## Stage 0: start\n\nThis run uses commit `', self.decisions())

    def test_an_interrupt_of_the_command_ends_the_session_of_the_history_that_runs_beside_the_library(self):
        # The stand-in of a session waits for the lock of the scenario, which this test holds, so the first session
        # of the history is running when the interrupt comes. It comes where Ctrl-C does, in the thread of the
        # command, which is at its first step and waits for no session of its own.
        lock = self.scenario / 'calls.lock'
        lock.write_bytes(b'')
        # Were the session not ended, the command would wait for it without end. The lock is given up after a
        # while, so that the session then records its call and the test fails.
        release = threading.Timer(30, lock.unlink)
        release.start()
        self.addCleanup(lock.unlink, missing_ok=True)
        self.addCleanup(release.cancel)
        pause = threading.Event()

        def interrupted():
            # The wait has an end. Where stage 3 stops before it launches a session, no such file comes: the selection
            # then returns, the run goes on without the interrupt, and the test fails where it expects the interrupt.
            for _ in range(2400):
                if list((self.work / 'sessions').glob('*-history-write-01/cli.stdout.jsonl')):
                    raise KeyboardInterrupt
                pause.wait(0.05)

        with patch('finalize.Run.selection', side_effect=interrupted), self.assertRaises(KeyboardInterrupt):
            self.run_command(script(), config=self.config())
        # The session was ended before it recorded its call, and the step of the history stopped for the interrupt
        # before the command came back.
        self.assertEqual(self.calls(), [])
        checks = [(event['check'], event['problems']) for event in read_json(self.work / 'log.json')
                  if event['event'] == 'check']
        self.assertIn(('exit check of 3-history', ['the command was interrupted']), checks)

    def test_a_fault_the_reader_finds_in_a_sentence_of_the_script_is_reported_and_the_run_ends(self):
        self.draft = {'statements': [DRAFT['statements'][0]], 'formulas': [], 'gaps': [], 'citations': []}
        # The plan of this run's paper gives a title with an accent, which the source of a paper writes as a command.
        plan_title = patch.dict(PLAN, title='Sums of odd numbers, after Erd\\H{o}s')
        plan_title.start()
        self.addCleanup(plan_title.stop)
        # The selection of this run chooses the root itself as the main theorem of the package. It records the result
        # as known, and the one work it lists gives context.
        known = json.loads(decision(main='Small.root'))
        known['registry']['origin'] = 'source-based'
        # The provider refuses the first start of the review, which is started again after a wait of one second. The
        # prose of the README gives the number of sessions that made the package.
        self.configure(retry_max_seconds=1)
        refused_once = [{'@refused': ''}] + script()['review']
        prose = [{'output/outline.md': 'The proof is by induction.\n',
                  'output/obtained.md': 'The package was made by {{facts.sessions}} sessions.\n'}]
        # The reader of the package leaves nothing at its first two sessions, and its findings at the third.
        plan = script(selection=[{'output/decision.json': json.dumps(known)}], review=refused_once, readme_write=prose,
                      package_read=[{}, {}, {
            'output/findings.json': json.dumps([
                {'file': 'README.md', 'quote': 'The project licence is', 'problem': 'The reader asks who selected the licence.'},
                {'file': 'README.md', 'quote': '', 'problem': 'It was not read to its end: the last section is missing here.'}])}])
        # So the first start stops in the documents stage, after the prose of the README was accepted.
        self.assertEqual(self.run_command(plan, config=self.config()), 2)
        self.assertIn('The run stopped at the step `5-documents`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual((len(self.calls('readme-write')), len(self.calls('package-read'))), (1, 2))
        writer, = self.calls('readme-write')
        account = self.work / 'sessions' / writer['folder'] / 'account.md'
        self.assertEqual(account.read_text(encoding='utf-8'),
                         (self.work / 'view/frozen/canon/questions/q0.md').read_text(encoding='utf-8'))
        self.assertIn('This paper is part of a publication package. The session that chose the proof wrote this account '
                      'before the library edits.', account.read_text(encoding='utf-8'))
        self.assertEqual(self.run_command(config=self.config()), 0, self.said)
        # No session may rewrite a sentence of the program: the finding is reported with the package, and the run ends.
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('## Visitor findings outside the two editable passages', report)
        self.assertIn('- README.md, at "The project licence is": The reader asks who selected the licence.', report)
        # A document that the reader could not read is reported without a quote, and is no finding in the prose.
        self.assertIn('- README.md: It was not read to its end: the last section is missing here.', report)
        # The registry asks a result that was known for a work that has it. The work that is listed gives context, so
        # the report leaves the field to the user although the list is not empty.
        self.assertIn('has no qualifying relationship.', report)
        self.assertIn('A matching statement alone does not establish how the proofs relate.', report)
        self.assertIn('A visitor read a copy without the research archive or the final checksum list.', report)
        self.assertIn('## Stage 5: visitor findings outside the two editable passages', self.decisions())
        # Nothing was found in the prose, so no session corrects. And the stage that was entered again gave the writer
        # of the prose the figures it had given before, so the accepted prose was not written a second time.
        self.assertEqual(len(self.calls('readme-write')), 1)
        self.assertTrue((self.solved / 'README.md').is_file())
        # A start that the provider refused is a call of the stand-in and no session. The figure counts the other
        # calls before the documents stage and the one session that the stand-in logs for each run of the paper command.
        before = [call for call in self.calls() if call['kind'] not in ('readme-write', 'package-read')]
        self.assertEqual(len(self.calls('review')), 2)
        self.assertIn(f'The package was made by {len(before) + 1} sessions.',
                      (self.solved / 'README.md').read_text(encoding='utf-8'))
        # With the root as the main theorem, Challenge.lean states the root once, as it was posed, and the root alone
        # is compared. The paper command is given no other main result, and the README names no second theorem.
        lean = self.solved / 'lean'
        self.assertEqual((lean / 'Challenge.lean').read_text(encoding='utf-8').count('root (n : Nat) : oddSum n = n * n'), 1)
        self.assertEqual(read_json(lean / 'comparator.json')['theorem_names'], ['Small.root'])
        self.assertEqual((lean / 'Solution.lean').read_text(encoding='utf-8'), 'module\n\npublic import Small.Root\n')
        self.assertEqual([call['main'] for call in self.produced], [None, None])
        opening = (self.solved / 'README.md').read_text(encoding='utf-8').split('### Where the result comes from', 1)[0]
        lead, block = opening.split('```lean\n')
        self.assertIn('The package record for `Small.root`', lead)
        self.assertIn('main theorem `Small.root`', lead)
        self.assertEqual(block.strip(), 'Small.root ' + ROOT_STATEMENT + '\n```')
        # The title stands in the documents with the letter that the command prints: in the README of the package,
        # in the registry's file and in the entry of the repository's README.
        titled = 'Sums of odd numbers, after Erd\u0151s'
        self.assertTrue((self.solved / 'README.md').read_text(encoding='utf-8').startswith(f'# {titled}\n'))
        self.assertEqual(yaml.safe_load((lean / 'formalization.yaml').read_text(encoding='utf-8'))['project']['name'], titled)
        self.assertIn(f'- [{titled}](solved/odd/README.md): ', (self.repository / 'README.md').read_text(encoding='utf-8'))

    def halted_after_the_freeze(self, plan, **options):
        """A run that is stopped at the map, so that the freeze can be looked at in the work folder."""
        with patch('finalize.Run.depmap', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config(), **options), 2, self.said)
        self.assertIn('The run stopped at the step `4-map`', (self.work / 'report.md').read_text(encoding='utf-8'))
        return self.work / 'package' / 'lean'

    def test_a_main_theorem_whose_statement_needs_more_than_the_definitions_is_not_compared(self):
        self.draft = {'statements': [DRAFT['statements'][0]], 'formulas': [], 'gaps': [], 'citations': []}
        # The account of this selection names three declarations. The arrangement renames one of them, and the take
        # removes another, as a later step can remove a declaration or rename it without a table.
        account = 'The proof goes through `Small.simp_one` and `Small.twice_zero`, and it leaves `Small.unused_two` aside.'
        arrangement = {'@copy': [['lean', 'output/lean']],
                       'output/lean/Small/Helper.lean': HELPER_SIMPLIFIED.replace('simp_one', 'first_odd'),
                       'output/renames.json': json.dumps({'Small.simp_one': 'Small.first_odd'}),
                       'output/removed.json': json.dumps([{'declaration': 'Small.unused_two',
                                                           'reason': 'A check of one value\nthat no proof uses.'}])}
        # The first arranging session returns that library with three values that are no names of declarations: an
        # old name that is empty, a new name with an empty component, and a removed declaration without a name.
        unnamed = {**arrangement, 'output/renames.json': json.dumps({'Small.simp_one': 'Small.first_odd', '': 'Small..odd'}),
                   'output/removed.json': json.dumps([{'declaration': None, 'reason': 'Nothing uses it.'}])}
        plan = script(selection=[{'output/decision.json': decision(main='Small.twice_zero', account=account)}],
                      arrange=[unnamed, arrangement])
        plan['records-write:5-01'][0]['output/findings.json'] = '[]'  # the writers found nothing, and the draft has no gap
        # The record of the renamed declaration is due: the research's index has no declaration of that name.
        plan['records-write:5-01'][0]['output/records/Small/first_odd.md'] = record_text('The first odd number is one.')
        plan['records-compare:5-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': name, 'verdict': 'agrees', 'difference': ''}
            for name in ('Small.added_six', 'Small.first_odd', 'Small.named_four')])}]
        # Lake is run in the Lean environment of the settings: the stand-in fails without the variable `lean.env` gives.
        # The instance allows one axiom beyond the three of the registry, and Lean reports it for the root. And its
        # Lean environment is a Lake project (`lean.cwd`), as that of a research that imports a library is.
        project, entry, helper = self.lake_with_helper('v4.99.0', 'module\npublic def bound := 1\n')
        self.configure(lean={'cwd': str(project), 'env': {'DO_MATH_TEST_LAKE': 'given'},
                             'allowed_axioms': ['propext', 'Classical.choice', 'Quot.sound', 'Lean.ofReduceBool']})
        with patch('package.renamed_records', wraps=package.renamed_records) as renamed:
            lean = self.halted_after_the_freeze(plan, lake={'needs_variable': 'DO_MATH_TEST_LAKE',
                                                            'axioms': {'Small.root': ['propext', 'Lean.ofReduceBool']}})
        # The library of the arrangement that was accepted was asked about the claims of the records under its names.
        self.assertEqual(renamed.call_args.args[1:], ({'Small.simp_one': 'Small.first_odd'}, ['Small.unused_two']))
        # The package takes its toolchain, its `[[require]]` blocks and its packages from that project. Its manifest
        # names the packages folder of the published layout, and the one Lake build of the freeze was made on a copy
        # whose manifest names the folder in which the project already holds the packages, so that Lake fetches nothing.
        self.assertEqual((lean / 'lean-toolchain').read_text(encoding='utf-8'), 'leanprover/lean4:v4.99.0\n')
        self.assertIn('[[require]]\nname = "mathlib"\nrev = "v4.99.0"\n', (lean / 'lakefile.toml').read_text(encoding='utf-8'))
        manifest = read_json(lean / 'lake-manifest.json')
        self.assertEqual(manifest['packages'], [entry, {**helper, 'dir': 'local-packages/helper'}])
        self.assertEqual(manifest['packagesDir'], '.lake/packages')
        self.assertTrue((lean / 'local-packages/helper/Helper.lean').is_file())
        self.assertEqual(read_json(self.scenario / 'built.json'),
                         {'packagesDir': (project / '.lake' / 'packages').as_posix()})
        self.assertEqual(read_json(self.work / 'freeze.json')['requires'], 'mathlib v4.99.0, helper (bundled)')
        self.assertEqual(read_json(lean / 'comparator.json')['theorem_names'], ['Small.root'])
        self.assertNotIn('twice_zero', (lean / 'Challenge.lean').read_text(encoding='utf-8'))
        self.assertIn('The statement of the main theorem `Small.twice_zero` names declarations outside the definition '
                      'modules (`Small.twice`)', self.decisions())
        self.assertIn('#print axioms Small.twice_zero', (lean / 'Check.lean').read_text(encoding='utf-8'))
        self.assertEqual(yaml.safe_load(package.read_text(lean / 'formalization.yaml'))['status']['axioms'],
                         ['Lean.ofReduceBool', 'Quot.sound', 'propext'])
        frozen = read_json(self.work / 'view/frozen/canon/index.json')['entries']
        self.assertEqual(frozen['Small.root']['axioms'], ['Lean.ofReduceBool', 'propext'])
        self.assertEqual(frozen['Small.twice_zero']['axioms'], ['Quot.sound', 'propext'])
        # The root and the main theorem keep their names and statements, and the part that holds them is told so,
        # although no module of another part uses either. So does the definition that the statement of the main
        # theorem names: with another body the theorem would say something else under the same text.
        core = next(call for call in self.calls('simplify') if call['section'] == 'core')
        self.assertEqual([item['declaration'] for item in self.session_file(core, 'part.json')['interface']],
                         ['Small.root', 'Small.twice', 'Small.twice_zero'])
        freeze = read_json(self.work / 'freeze.json')
        self.assertEqual(freeze['compared'], ['Small.root'])
        # The freeze passes, since the instance allows the axiom, and the package says that the registry will not.
        self.assertEqual(freeze['fails'], ["The compared theorems depend on Lean.ofReduceBool, which the settings of the "
                                           "research allow; the registry's comparator permits propext, Quot.sound, "
                                           'Classical.choice only'])
        self.assertEqual(freeze['folders']['lean'], canon.tree_hash(lean))
        self.assertEqual(replay(self.work / 'view' / 'frozen')['root_state'], 'formal_proved')
        # The output with the values that are no names was not accepted: the records are moved and deleted by these
        # names after that. It went back to a second session, which was told the values as the first wrote them.
        first, second = self.calls('arrange')
        told = 'Invalid names: "", "Small..odd", null'
        self.assertTrue(told not in first['prompt'] and told in second['prompt'], second['prompt'])
        # The renamed declaration has its record under the new name, and the account of the selection goes to both
        # runs of the paper command with that name.
        self.assertIn('Renamed: `Small.simp_one` to `Small.first_odd`', self.decisions())
        # The reason that the session gave for a removal stands with the name: removed.json goes with the work folder.
        self.assertIn('\n- `Small.unused_two`: A check of one value that no proof uses.\n', self.decisions())
        arranged = set(package.files_under(self.work / 'lib' / '4-arranged' / 'records'))
        self.assertTrue('Small/first_odd.md' in arranged and 'Small/simp_one.md' not in arranged, arranged)
        todo = self.session_file(self.calls('records-write')[0], 'todo.json')
        self.assertEqual({item['declaration']: item['why'] for item in todo},
                         {'Small.added_six': 'new', 'Small.first_odd': 'changed',
                          'Small.named_four': 'names a declaration that is gone'})
        # The name that the library no longer has is listed after the account, for the sessions that read it.
        for view in ('4', 'frozen'):
            self.assertEqual((self.work / 'view' / view / 'canon' / 'questions' / 'q0.md').read_text(encoding='utf-8'),
                             'This paper is part of a publication package. The session that chose the proof wrote this '
                             'account before the library edits. A declaration can keep its name even when its proof '
                             'changes. Check the account against the current materials for your task.\n\n'
                             'The proof goes through `Small.first_odd` and `Small.twice_zero`, and it leaves '
                             '`Small.unused_two` aside.\n\nThese names from the account no longer appear in '
                             'the library: `Small.unused_two`.\n')
        self.assertFalse((self.work / 'stage' / 'lake').exists())
        # Nothing was to be folded back, so no fold-back session ran and nothing was built for it.
        self.assertEqual((self.calls('foldback'), self.calls('draft-compare')), ([], []))
        log = read_json(self.work / 'log.json')
        self.assertFalse([event for event in log if event['event'] == 'check' and event['check'].startswith('library fold')])
        self.assertEqual(canon.tree_hash(self.work / 'lib' / '6-folded' / 'lean'), canon.tree_hash(self.work / 'lib' / '4-arranged' / 'lean'))
        self.assertEqual([call['section'] for call in self.calls('records-write')], ['5-01'])
        # The sources step 5 verified were not verified again in step 6.
        self.assertEqual([call['section'] for call in self.calls('sources')], ['5'])

    STRONGER = {'key': 'euler1748', 'states': 'For all $m$ and $n$, $s(m+n) = s(m) + n(2m+n)$.',
                'where': 'Chapter 1, section 2'}
    EULER = BIBLIOGRAPHY + '@book{euler1748,\n  author = {Euler, Leonhard},\n  title = {Introductio},\n  year = {1748}\n}\n'
    VERIFIED = json.dumps([{'key': 'euler1748', 'status': 'verified', 'identifier': 'isbn:2', 'opened': 'parts', 'note': ''}])
    # The same entry once a record cites the work: with the sentence of that record and the words of the work.
    ENTERED = json.dumps([{'key': 'euler1748', 'status': 'verified', 'identifier': 'isbn:2', 'opened': 'parts', 'note': '',
                           'attributions': [{'declaration': 'Small.block_sum', 'place': 'Chapter 1, section 2',
                                             'sentence': 'Every block of consecutive odd numbers has a closed sum.',
                                             'quote': 'The stand-in words of the work at that place.'}]}])

    def asking_to_cite(self):
        """A scenario whose draft asks to cite `Small.helper_zero`, of which the search finds a stronger form in a source."""
        self.draft = {**DRAFT, 'citations': [{'element': 'Small.helper_zero', 'result': 'the empty sum',
                                              'reason': 'It is classical.'}]}
        plan = script()
        plan['sources:6-search'] = [{
            'output/bibliography.bib': self.EULER, 'output/sources.json': self.VERIFIED,
            'output/requests.json': json.dumps([{'declaration': 'Small.helper_zero', 'found': False, 'key': None,
                                                 'note': 'It has every block.', 'stronger': self.STRONGER}])}]
        return plan

    def session_file(self, call, name):
        return read_json(self.work / 'sessions' / call['folder'] / name)

    def test_record_finding_carries_the_matching_draft_text_even_without_a_gap(self):
        self.from_the_records()
        linked = {'element': 'Small.added_six', 'label': 'lem:six', 'section': 'intro',
                  'text': 'The first six terms sum to thirty-six.', 'gap': None}
        self.draft = {**DRAFT, 'statements': [*DRAFT['statements'], linked]}
        with patch('finalize.Run.records_again', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(script(), config=self.config()), 2, self.said)
        items = self.session_file(self.calls('foldback')[0], 'items.json')
        self.assertEqual([item['draft_texts'] for item in items if item['from'] == 'records'], [[linked['text']]])
        self.assertTrue(all('draft_texts' not in item for item in items if item['from'] == 'draft'))

    def test_an_exact_match_requires_the_same_source_in_the_record(self):
        self.from_the_records()
        plan = self.asking_to_cite()
        search = plan['sources:6-search'][0]
        search['output/requests.json'] = json.dumps([
            {'declaration': 'Small.helper_zero', 'found': True, 'key': 'euler1748'}])
        self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('For an exact match to Small.helper_zero', package.read_text(self.work / 'report.md'))
        self.assertNotIn('2.6-sources', read_json(self.work / 'state.json')['steps'])
        self.assertEqual(self.calls('foldback'), [])

    def test_a_source_that_states_more_than_the_library_becomes_a_gap_and_is_cited_once_the_library_has_its_form(self):
        self.from_the_records()
        plan = self.asking_to_cite()
        block = theorem('block_sum', '(m n : Nat) : oddSum (m + n) = oddSum m + n * (2 * m + n)', proof='rfl')
        strict = theorem('sq_step_strict', '(n : Nat) : oddSum n < oddSum (n + 1)', uses=['sq_step'], proof='rfl')
        plan['foldback'] = [{
            'output/lean/Small/Step.lean': STEP.replace('\n\nend Small', '\n\n' + strict + '\n\n' + block + '\n\nend Small'),
            'output/report.json': json.dumps({'deleted': [], 'items': [
                {'id': 'g1', 'closed': True, 'declarations': ['Small.sq_step_strict'], 'note': ''},
                {'id': 'r1', 'closed': False, 'declarations': [], 'note': 'The lemma is wanted by the cross-part item.'},
                {'id': 'c1', 'closed': True, 'declarations': ['Small.block_sum'], 'note': ''}]})}]
        closed = record_text('Every block of consecutive odd numbers has a closed sum.', weight='unit')
        plan['records-write:6-01'][0]['output/records/Small/block_sum.md'] = closed
        plan['records-compare:6-01'] = [{
            'output/verdicts.json': json.dumps([{'declaration': name, 'verdict': 'agrees', 'difference': ''}
                                                for name in ('Small.block_sum', 'Small.sq_step_strict')])}]
        plan['sources:6'] = [{
            '@copy': [['bibliography.bib', 'output/bibliography.bib']], 'output/sources.json': self.ENTERED,
            'output/requests.json': json.dumps([{'declaration': 'Small.block_sum', 'found': True, 'key': 'euler1748',
                                                 'note': 'It is Theorem 2.', 'stronger': None}]),
            'output/records/Small/block_sum.md': record_text('Every block of consecutive odd numbers has a closed sum.',
                                                             weight='unit', source='euler1748')}]
        plan['draft-compare'] = [{'output/verdicts.json': json.dumps([
            {'id': 'g1', 'verdict': 'rewritten', 'text': 'For every $n$, $s(n) < s(n+1)$.'}, {'id': 'c1', 'verdict': 'same'}])}]
        self.halted_after_the_freeze(plan)
        # The search comes before the fold-back, and the source is checked against the new declaration after it.
        kinds = [(call['kind'], call['section']) for call in self.calls()
                 if call['kind'] in ('sources', 'foldback') and call['section'] != '5']
        self.assertEqual(kinds, [('sources', '6-search'), ('foldback', 'Small'), ('sources', '6')])
        search, _, check = [call for call in self.calls() if (call['kind'], call['section']) in kinds]
        self.assertEqual(self.session_file(search, 'requests.json'), [
            {'declaration': 'Small.helper_zero', 'result': 'the empty sum', 'reason': 'It is classical.'}])
        self.assertEqual(self.session_file(search, 'cited.json'), [])  # what step 5 verified is not verified again
        # What the source states is a gap of the draft, and the fold-back has it as an item of its own kind.
        gap = read_json(self.work / 'lib' / '6-sources' / 'draft.json')['gaps'][-1]
        self.assertEqual({key: gap[key] for key in ('id', 'kind', 'element', 'source', 'where', 'wanted', 'closed_by')},
                         {'id': 'c1', 'kind': 'assertion', 'element': 'Small.helper_zero', 'source': 'euler1748',
                          'where': 'Chapter 1, section 2', 'wanted': self.STRONGER['states'], 'closed_by': None})
        item = next(item for item in self.session_file(self.calls('foldback')[0], 'items.json') if item['id'] == 'c1')
        self.assertEqual((item['from'], item['declaration'], item['wanted']),
                         ('source', 'Small.helper_zero', self.STRONGER['states']))
        self.assertIn('The source reader reports this stronger form in the work with bibliography key '
                      '`euler1748` (Chapter 1, section 2)', item['detail'])
        # The fold-back session of the part that holds the root and the main theorem is told that both stay as they are,
        # and with them the definition that their statements name, which lies in a module of the part's folder.
        part = self.session_file(self.calls('foldback')[0], 'part.json')
        self.assertEqual([entry['declaration'] for entry in part['interface']],
                         ['Small.oddSum', 'Small.root', 'Small.sq_step'])
        # The source is entered for the declaration that has its form, by the session that opened it again.
        self.assertEqual([(r['declaration'], r['source'], r['result']) for r in self.session_file(check, 'requests.json')],
                         [('Small.block_sum', 'euler1748', 'the empty sum')])
        folded = self.work / 'lib' / '6-folded'
        self.assertIn('source: euler1748', (folded / 'records' / 'Small' / 'block_sum.md').read_text(encoding='utf-8'))
        self.assertIn('euler1748', (folded / 'bibliography.bib').read_text(encoding='utf-8'))
        self.assertEqual(read_json(self.work / 'lib' / '6-draft' / 'draft.json')['gaps'][-1]['closed_by'], 'Small.block_sum')
        self.assertIn('- `Small.helper_zero`: the source reader reported a stronger or more general form in '
                      '`euler1748` (Chapter 1, section 2): For all $m$ and $n$, $s(m+n) = s(m) + n(2m+n)$. '
                      'It has every block. The editor identified `Small.block_sum` as the declaration to check '
                      'against that passage. The source reader reported an exact match in euler1748. '
                      'It is Theorem 2.', self.decisions())
        self.assertIn('Check the final paper and `paper/correspondence.json` for actual uses.', self.decisions())

    def test_a_source_whose_form_the_library_cannot_be_given_is_recorded_and_the_paper_proves_the_result(self):
        self.from_the_records()
        # The session's note ends without a full stop; the decisions end it as a sentence before they go on.
        plan = self.not_closed(self.asking_to_cite(), 'The general form needs a lemma on products that does not compile')
        self.halted_after_the_freeze(plan)
        # Nothing has the source's form, so nothing is entered and no source is checked a second time.
        self.assertEqual([call['section'] for call in self.calls('sources')], ['5', '6-search'])
        self.assertIsNone(read_json(self.work / 'lib' / '6-draft' / 'draft.json')['gaps'][-1]['closed_by'])
        self.assertNotIn('source:', (self.work / 'lib' / '6-folded' / 'records' / 'Small' / 'helper_zero.md')
                         .read_text(encoding='utf-8'))
        self.assertIn('The request remains open. The general form needs a lemma on products that does not compile.',
                      self.decisions())
        self.assertIn('These are search results and proposed uses before the freeze.', self.decisions())

    def test_a_finding_of_the_records_that_is_closed_by_taking_its_declaration_out_is_recorded_as_closed(self):
        # The writer of a record found a lemma that nothing uses. The fold-back takes the lemma out, so its report has
        # no declaration to name for that item, and the item is closed all the same.
        self.from_the_records()
        plan = script()
        added = theorem('added_six', ': oddSum 6 = 36', proof='rfl')
        plan['foldback'][0]['output/lean/Small/Helper.lean'] = HELPER_SIMPLIFIED.replace('\n\n' + added, '')
        plan['foldback'][0]['output/report.json'] = json.dumps({'deleted': [], 'items': [
            {'id': 'g1', 'closed': True, 'declarations': ['Small.sq_step_strict'], 'note': None},
            {'id': 'r1', 'closed': True, 'declarations': [], 'note': 'Nothing used the lemma, so it is removed.'}]})
        with patch('finalize.Run.records_again', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertEqual(len(self.calls('foldback')), 1)  # the report is accepted as the first session left it
        self.assertNotIn('Small.added_six', read_json(self.work / 'lib' / '6-folded' / 'index.json')['entries'])
        decisions = self.decisions()
        self.assertIn('g1 (draft, `Small.sq_step`): closed by `Small.sq_step_strict`', decisions)
        self.assertIn('r1 (records, `Small.added_six`): closed. Nothing used the lemma, so it is removed.', decisions)

    def test_foldback_rejects_two_answers_to_the_same_request(self):
        self.from_the_records()
        plan = script()
        good = plan['foldback'][0]
        report = json.loads(good['output/report.json'])
        report['items'].insert(0, {'id': 'g1', 'closed': 'false', 'declarations': ['Small.root']})
        plan['foldback'].insert(0, {**good, 'output/report.json': json.dumps(report)})
        with patch('finalize.Run.records_again', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
        first, second = self.calls('foldback')
        self.assertIn('Item g1: give only one answer', second['prompt'])
        items = read_json(self.work / 'lib/6-folded/foldback.json')['items']
        self.assertEqual([i['declarations'] for i in items if i['id'] == 'g1'], [['Small.sq_step_strict']])

    def test_a_gap_beside_a_declaration_of_a_definition_module_goes_to_the_part_of_its_folder(self):
        # A definition module stays as it was posed. What the draft wants said near a declaration of one can be stated
        # in another module of the folder, so the gap is an item of the session that has the part of that folder.
        self.from_the_records()
        self.draft = {**DRAFT, 'gaps': DRAFT['gaps'] + [{
            'id': 'g2', 'kind': 'assertion', 'section': 'intro', 'label': None, 'host': None, 'element': 'Small.oddSum',
            'wanted': 'The sums are positive from $n = 1$ on.', 'has': 'The definition.',
            'reason': 'The introduction says so.', 'closed_by': None}]}
        plan = script()
        report = json.loads(plan['foldback'][0]['output/report.json'])
        report['items'].append({'id': 'g2', 'closed': False, 'declarations': [], 'note': 'It does not compile.'})
        plan['foldback'][0]['output/report.json'] = json.dumps(report)
        with patch('finalize.Run.records_again', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        call, = self.calls('foldback')
        self.assertEqual([item['id'] for item in self.session_file(call, 'items.json')], ['g1', 'g2', 'r1'])
        self.assertNotIn('Small.Defs', self.session_file(call, 'part.json')['modules'])
        self.assertIn('g2 (draft, `Small.oddSum`): not closed. It does not compile.', self.decisions())

    def test_a_finding_of_a_record_written_again_in_the_search_for_sources_is_an_item_of_the_fold_back(self):
        # The search takes the header key out of the record of the step, so that record is written again from the
        # Lean before the fold-back. What its writer finds in the library is folded back with the findings of step 5.
        self.from_the_records()
        plan = self.not_closed(self.asking_to_cite())
        said = 'The work has the step for $n \\ge 1$ only [gauss1801, Section 1].'
        unsourced = (record_text('Passing from n to n + 1 adds the odd number 2n + 1.', weight='unit',
                                 statement='For every $n$, $s(n+1) = s(n) + 2n + 1$.')
                     + '## Literature\n\n' + said + '\n')
        search = plan['sources:6-search'][0]
        search['output/records/Small/sq_step.md'] = unsourced
        search['output/sources.json'] = json.dumps(json.loads(self.VERIFIED) + [{
            'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1', 'opened': 'parts', 'note': '',
            'attributions': [{'declaration': 'Small.sq_step', 'sentence': said, 'place': 'Section 1',
                              'quote': 'The stand-in words of the work at that place.'}]}])
        proved = unsourced.replace('## Literature', '## Proof\n\nBoth sides unfold to the same sum.\n\n## Literature')
        plan['records-write:6-search-unsourced-01'] = [{
            'output/records/Small/sq_step.md': proved,
            'output/findings.json': json.dumps([{'declaration': 'Small.sq_step', 'kind': 'comment',
                                                 'detail': 'Its doc comment names no step.'}])}]
        plan['records-compare:6-search-unsourced-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': 'Small.sq_step', 'verdict': 'agrees', 'difference': ''}])}]
        report = json.loads(plan['foldback'][0]['output/report.json'])
        report['items'].append({'id': 'r2', 'closed': False, 'declarations': [], 'note': 'The comment stays.'})
        plan['foldback'][0]['output/report.json'] = json.dumps(report)
        with patch('finalize.Run.records_again', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        items = self.session_file(self.calls('foldback')[0], 'items.json')
        found = [(item['id'], item['declaration'], item['detail']) for item in items if item['from'] == 'records']
        self.assertEqual(found, [('r1', 'Small.added_six', 'Nothing uses it.'),
                                 ('r2', 'Small.sq_step', 'Its doc comment names no step.')])
        # The session of the fold-back has the record as the search left it: without the header key and with its proof.
        given = (self.work / 'sessions' / self.calls('foldback')[0]['folder'] / 'records' / 'Small' / 'sq_step.md').read_text(
            encoding='utf-8')
        self.assertIn('Both sides unfold to the same sum.', given)
        self.assertNotIn('source: gauss1801', given)
        # The search is a part of step 6, and decisions.md heads what it recorded with the number of that step.
        self.assertIn('## Step 6: records that no longer name a source', self.decisions())

    def test_a_report_of_a_stronger_form_names_a_verified_entry_and_what_the_source_states(self):
        self.from_the_records()
        plan = self.asking_to_cite()
        loose = json.loads(plan['sources:6-search'][0]['output/requests.json'])
        loose[0]['stronger'] = {'key': 'absent1900', 'states': 'More.', 'where': 'Somewhere.'}
        plan['sources:6-search'] = [{**plan['sources:6-search'][0], 'output/requests.json': json.dumps(loose)}]
        self.assertEqual(self.run_command(plan, config=self.config()), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.6-sources`', report)
        self.assertIn('to propose a stronger result for Small.helper_zero, set "found" to false. '
                      'In "stronger", give the verified bibliography "key", the result in "states" '
                      'and its location in "where".', report)
        self.assertEqual(self.calls('foldback'), [])

    def test_a_registry_entry_alone_cannot_support_either_proposed_use(self):
        self.from_the_records()
        plan = self.asking_to_cite()
        search = plan['sources:6-search'][0]
        work, = json.loads(search['output/sources.json'])
        search['output/sources.json'] = json.dumps([{**work, 'opened': 'none'}])
        answer, = json.loads(search['output/requests.json'])
        answer['instance'] = {**self.STRONGER, 'specialisation': 'Take m and n equal to zero.'}
        search['output/requests.json'] = json.dumps([answer])
        search['output/records/Small/helper_zero.md'] = (
            record_text('The empty sum is zero.')
            + '## Literature\n\nThe block sum formula [euler1748, Chapter 1, section 2] includes the empty sum.\n')
        self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        report = package.read_text(self.work / 'report.md')
        self.assertIn('to propose a stronger result for Small.helper_zero', report)
        self.assertIn('to propose a specialization for Small.helper_zero', report)
        self.assertEqual(self.calls('foldback'), [])

    def not_closed(self, plan, note='It does not compile.'):
        """The scenario `plan` with a fold-back that does not close the gap of the source, and a comparison that cuts it."""
        report = json.loads(plan['foldback'][0]['output/report.json'])
        report['items'].append({'id': 'c1', 'closed': False, 'declarations': [], 'note': note})
        plan['foldback'][0]['output/report.json'] = json.dumps(report)
        plan['draft-compare'] = [{'output/verdicts.json': json.dumps([
            {'id': 'g1', 'verdict': 'rewritten', 'text': 'For every $n$, $s(n) < s(n+1)$.'}, {'id': 'c1', 'verdict': 'cut'}])}]
        return plan

    def test_a_sentence_that_cites_a_work_is_kept_with_the_words_of_the_work_and_an_unopened_work_is_not_cited(self):
        plan = self.not_closed(self.asking_to_cite())
        # Step 5: the first session verifies the work and keeps words for a sentence that the record does not have.
        loose = json.dumps([{'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1', 'opened': 'parts', 'note': '',
                             'attributions': [{**QUOTED, 'sentence': 'It adds an odd number.'}]}])
        plan['sources:5'] = [{**plan['sources'][0], 'output/sources.json': loose}, plan['sources'][0]]
        # The search: the first session enters a work that it could not open into a record, in brackets.
        unopened = json.dumps([{'key': 'euler1748', 'status': 'verified', 'identifier': 'isbn:2', 'opened': 'none',
                                'note': '', 'attributions': []}])
        plan['sources:6-search'] = [{
            'output/bibliography.bib': self.EULER, 'output/sources.json': unopened,
            'output/requests.json': json.dumps([{'declaration': 'Small.helper_zero', 'found': False, 'key': None, 'note': ''}]),
            'output/records/Small/helper_zero.md': record_text('The empty sum is zero, as in [euler1748, Chapter 1].')},
            plan['sources:6-search'][0]]
        self.halted_after_the_freeze(plan)
        first, second = [call for call in self.calls('sources') if call['section'] == '5']
        cited = self.session_file(first, 'cited.json')
        self.assertEqual(cited, [{'key': 'gauss1801', 'records': [
            {'declaration': 'Small.sq_step', 'path': 'records/Small/sq_step.md', 'header': True, 'citations': []}]}])
        relative = cited[0]['records'][0]['path']
        supplied = self.work / 'sessions' / first['folder'] / relative
        self.assertEqual(supplied.read_bytes(), (self.work / 'lib/4-arranged' / relative).read_bytes())
        self.assert_independent_retry(second, 'sources.json: missing attribution for gauss1801 in the record for '
                                      'Small.sq_step. Check the source named in the header.')
        search = [call for call in self.calls('sources') if call['section'] == '6-search']
        self.assertEqual(len(search), 2)
        self.assert_independent_retry(search[1], 'euler1748 could not be opened, but the records for Small.helper_zero '
                                      'still cite it.')
        self.assertNotIn('euler1748 could not be opened', search[1]['prompt'])
        # The record that cited the unopened work was not taken, and what was kept of the works goes to the paper.
        folded = self.work / 'lib' / '6-folded'
        self.assertNotIn('euler1748', (folded / 'records' / 'Small' / 'helper_zero.md').read_text(encoding='utf-8'))
        self.assertEqual(read_json(self.work / 'lib' / '6-draft' / 'draft.json')['attributions'],
                         [{'key': 'gauss1801', **QUOTED}])
        self.assertEqual([row.get('attributions') for row in read_json(folded / 'sources.json')], [[QUOTED]])

    def test_a_result_that_a_cited_theorem_contains_is_proved_in_the_paper_from_that_theorem(self):
        self.from_the_records()
        self.draft = {**DRAFT, 'citations': [{'element': 'Small.helper_zero', 'result': 'the empty sum',
                                              'reason': 'It is classical.'}]}
        instance = {**self.STRONGER, 'specialisation': 'Take $m = 0$ and $n = 0$; both sides are then $s(0)$ and $0$.'}
        sentence = 'The statement is the case of no terms of a theorem on blocks [euler1748, Chapter 1, section 2].'
        literature = record_text('The empty sum is zero.') + '## Literature\n\n' + sentence + '\n'
        entered = json.dumps([{'key': 'euler1748', 'status': 'verified', 'identifier': 'isbn:2', 'opened': 'parts', 'note': '',
                               'attributions': [{'declaration': 'Small.helper_zero', 'sentence': sentence,
                                                 'place': 'Chapter 1, section 2',
                                                 'quote': 'The stand-in words of the work at that place.'}]}])
        plan = script()
        answer = {'declaration': 'Small.helper_zero', 'found': False, 'key': None, 'note': 'No work has the empty sum alone.'}
        # The first session reports the theorem without saying how the statement follows from it. In the same record
        # it also cites the work that step 5 verified, and keeps no words of that work for the new sentence.
        plan['sources:6-search'] = [
            {'output/bibliography.bib': self.EULER, 'output/sources.json': entered,
             'output/records/Small/helper_zero.md': literature + 'Compare [gauss1801, Section 1].\n',
             'output/requests.json': json.dumps([{**answer, 'instance': self.STRONGER}])},
            {'output/bibliography.bib': self.EULER, 'output/sources.json': entered,
             'output/records/Small/helper_zero.md': literature,
             'output/requests.json': json.dumps([{**answer, 'instance': instance}])}]
        self.assertEqual(self.run_command(plan, config=self.config()), 0, self.said)
        search = [call for call in self.calls('sources') if call['section'] == '6-search']
        self.assert_independent_retry(search[1], 'to propose a specialization for Small.helper_zero, set "found" to false. '
                                                 'In "instance", give the verified bibliography "key", the theorem in "states", '
                                                 'its location in "where" and the derivation in "specialisation".')
        self.assert_independent_retry(search[1], 'sources.json: missing attribution for gauss1801 in the record for '
                                      'Small.helper_zero. Check these citations: [gauss1801, Section 1].')
        # Nothing is asked of the library for it, and the paper is given the theorem with the specialisation.
        self.assertEqual([call['section'] for call in self.calls('sources')], ['5', '6-search', '6-search'])
        drafted = self.produced[-1]['drafted']
        self.assertEqual(drafted['instances'], [{'element': 'Small.helper_zero', 'result': 'the empty sum', **instance}])
        self.assertEqual([gap['id'] for gap in drafted['gaps']], ['g1'])
        self.assertIn({'key': 'euler1748', 'declaration': 'Small.helper_zero', 'sentence': sentence,
                       'place': 'Chapter 1, section 2', 'quote': 'The stand-in words of the work at that place.'},
                      drafted['attributions'])
        # The record says where the result comes from and names no source in its header.
        record = (self.solved / 'records' / 'Small' / 'helper_zero.md').read_text(encoding='utf-8')
        self.assertIn(sentence, record)
        self.assertNotIn('source:', record)
        self.assertIn('- `Small.helper_zero`: no exact match was reported. No work has the empty sum alone.\n'
                      '  - The source reader also identified a possible specialization of euler1748 (Chapter 1, section 2).',
                      self.decisions())
        self.assertIn('The draft proposed specializations for `Small.helper_zero`.',
                      (self.solved / 'README.md').read_text(encoding='utf-8'))
        # The draft proposed this use. The final manuscript determines whether it survived.
        self.assertIn('## Step 6: limits on source access for proposed specializations\n\n', self.decisions())
        self.assertIn('\n- euler1748 (opened: parts of it): `Small.helper_zero`\n', self.decisions())
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('For the final records, the retained source checks do not show full access to gauss1801 (opened: parts of it). See `decisions.md`', report)
        self.assertIn('For proposed specializations, the retained source checks do not show full access to '
                      'euler1748 (opened: parts of it). See `decisions.md` for the results and check the final paper for actual uses.', report)

    def test_a_source_search_that_revises_a_record_sends_only_the_new_sentence_to_the_paper(self):
        self.from_the_records()
        self.draft = {**DRAFT, 'citations': [{'element': 'Small.helper_zero', 'result': 'The empty sum',
                                              'reason': 'Find a reference.'}]}
        plan = script()
        sentence = 'The difference of consecutive sums is the next odd number.'
        revised = {**QUOTED, 'sentence': sentence, 'place': 'Section 2'}
        work, = json.loads(plan['sources'][0]['output/sources.json'])
        plan['sources:6-search'] = [{
            '@copy': [['bibliography.bib', 'output/bibliography.bib']],
            'output/requests.json': json.dumps([{'declaration': 'Small.helper_zero', 'found': False}]),
            'output/records/Small/sq_step.md': RECORDS['Small/sq_step.md'].replace(QUOTED['sentence'], sentence),
            # Only the revised sentence belongs to a current record that cites this work.
            'output/sources.json': json.dumps([{**work, 'attributions': [
                revised,
                {**QUOTED, 'sentence': 'The author omits the empty case.'},
                {**QUOTED, 'declaration': 'Small.helper_zero', 'sentence': 'The empty sum is zero.'}]}])}]
        self.assertEqual(self.run_command(plan, config=self.config()), 0, self.said)
        record = package.read_text(self.solved / 'records/Small/sq_step.md')
        self.assertIn(sentence, record)
        self.assertNotIn(QUOTED['sentence'], record)
        self.assertEqual(self.produced[-1]['drafted']['attributions'], [{'key': 'gauss1801', **revised}])

    def test_a_record_that_loses_its_source_is_written_from_the_lean_and_compared_after_the_check_of_the_sources(self):
        # The research's record of the step names a work in its header and has no proof in words. The record that is
        # written after the fold-back names the work as well, so the work is checked once more, and this time the
        # session finds another form in the work and takes the header key out of both records.
        self.from_the_records()
        plan = script()
        cites = 'The sums increase strictly, as the step shows [gauss1801, Section 1].'
        plan['records-write:6-01'][0]['output/records/Small/sq_step_strict.md'] = record_text(cites, source='gauss1801')
        plan['records-compare:6-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': 'Small.sq_step_strict', 'verdict': 'agrees', 'difference': ''}])}]
        said = 'The work has the step for $n \\ge 1$ only [gauss1801, Section 1].'
        unsourced = (record_text('Passing from n to n + 1 adds the odd number 2n + 1.', weight='unit',
                                 statement='For every $n$, $s(n+1) = s(n) + 2n + 1$.')
                     + '## Literature\n\n' + said + '\n')
        words = {'place': 'Section 1', 'quote': 'The stand-in words of the work at that place.'}
        plan['sources:6'] = [{
            '@copy': [['bibliography.bib', 'output/bibliography.bib']], 'output/requests.json': '[]',
            'output/records/Small/sq_step.md': unsourced, 'output/records/Small/sq_step_strict.md': record_text(cites),
            'output/sources.json': json.dumps([{
                'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1', 'opened': 'parts', 'note': '',
                'attributions': [{'declaration': 'Small.sq_step', 'sentence': said, **words},
                                 {'declaration': 'Small.sq_step_strict', 'sentence': cites, **words}]},
                # A work that the session did not find in any registry: it says where it searched.
                {'key': 'lost1850', 'status': 'removed', 'identifier': '', 'opened': 'none',
                 'note': 'Searched zbMATH and Crossref by title and author; no entry.', 'attributions': []}])}]
        proved = unsourced.replace('## Literature', '## Proof\n\nBoth sides unfold to the same sum.\n\n## Literature')
        plan['records-write:6-unsourced-01'] = [{'output/records/Small/sq_step.md': proved,
                                                 'output/findings.json': '[]'}]
        plan['records-compare:6-unsourced-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': 'Small.sq_step', 'verdict': 'agrees', 'difference': ''}])}]
        with patch('finalize.Run.compare_draft', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.6-compare`',
                      (self.work / 'report.md').read_text(encoding='utf-8'))
        # The record of the step was not written in this step, so it is written and compared after the sources. The
        # other record was, and has its proof from the Lean: no session is launched for it.
        sections = ('6-01', '6', '6-unsourced-01')
        self.assertEqual([(call['kind'], call['section']) for call in self.calls() if call['section'] in sections],
                         [('records-write', '6-01'), ('records-compare', '6-01'), ('sources', '6'),
                          ('records-write', '6-unsourced-01'), ('records-compare', '6-unsourced-01')])
        write, compare = (next(call for call in self.calls(kind) if call['section'] == '6-unsourced-01')
                          for kind in ('records-write', 'records-compare'))
        entry = {'declaration': 'Small.sq_step', 'file': 'Small/Step.lean', 'why': finalize.UNSOURCED,
                 'record': 'records/Small/sq_step.md'}
        self.assertEqual(self.session_file(write, 'todo.json'), [entry])
        self.assertEqual(self.session_file(compare, 'todo.json'), [entry])
        # The writer has the record as the check of the sources left it, and the comparer has it as the writer left it.
        given = lambda call: (self.work / 'sessions' / call['folder'] / 'records' / 'Small' / 'sq_step.md').read_text(
            encoding='utf-8')
        self.assertEqual((given(write), given(compare)), (unsourced, proved))
        folded = self.work / 'lib' / '6-folded'
        self.assertEqual((folded / 'records' / 'Small' / 'sq_step.md').read_text(encoding='utf-8'), proved)
        self.assertNotIn('source:', (folded / 'records' / 'Small' / 'sq_step_strict.md').read_text(encoding='utf-8'))
        self.assertEqual([verdict['declaration'] for verdict in read_json(folded / 'verdicts.json')],
                         ['Small.sq_step_strict', 'Small.sq_step'])
        self.assertIn('## Step 6: records that no longer name a source', self.decisions())
        self.assertIn('\n- `Small.sq_step`: written again\n- `Small.sq_step_strict`\n', self.decisions())
        # Where the session searched for a work that it removed stands in the decisions: its file goes with the work folder.
        self.assertIn('\n- lost1850: Searched zbMATH and Crossref by title and author; no entry.\n', self.decisions())
        # The work was opened in parts, and no header names it any more, so the paper cites it for no result.
        self.assertNotIn('limits on source access', self.decisions())
        self.assertEqual(read_json(self.work / 'state.json')['partly_opened'], [])

    def test_a_rewrite_after_source_review_cannot_restore_the_header(self):
        self.from_the_records()
        plan = script()
        sentence = 'Only positive indices are covered [gauss1801, Section 1].'
        revised = record_text('The step.', weight='unit') + '## Literature\n\n' + sentence + '\n'
        self.draft = {**DRAFT, 'citations': [{'element': 'Small.helper_zero', 'result': 'The empty sum',
                                              'reason': 'Find a reference.'}]}
        plan['sources:6-search'] = [{
            '@copy': [['bibliography.bib', 'output/bibliography.bib']],
            'output/requests.json': json.dumps([{'declaration': 'Small.helper_zero', 'found': False}]),
            'output/records/Small/sq_step.md': revised,
            'output/sources.json': json.dumps([{'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1',
                                                'opened': 'parts', 'attributions': [{**QUOTED, 'sentence': sentence}]}])}]
        path = 'output/records/Small/sq_step.md'
        restored = revised.replace('---\n', '---\nsource: gauss1801\n', 1)
        plan['records-write:6-search-unsourced-01'] = [
            {path: restored, 'output/findings.json': '[]'}, {path: revised, 'output/findings.json': '[]'}]
        plan['records-compare:6-search-unsourced-01'] = [{
            path: restored, 'output/verdicts.json': json.dumps([
                {'declaration': 'Small.sq_step', 'verdict': 'corrected', 'difference': 'Restored the source.'}])}]
        self.assertEqual(self.run_command(plan, config=self.config()), 2)
        message = 'Small.sq_step: leave out the source header'
        writers = [c for c in self.calls('records-write') if c['section'] == '6-search-unsourced-01']
        self.assertIn(message, writers[1]['prompt'])
        self.assertIn(message, package.read_text(self.work / 'report.md'))
        self.assertNotIn('2.6-sources', read_json(self.work / 'state.json')['steps'])

    def test_source_access_disclosure_follows_the_retained_check(self):
        # Start before step 5 so the full reading below actually precedes the abstract-only recheck.
        plan = script()
        first, = json.loads(plan['sources'][0]['output/sources.json'])
        first['opened'] = 'full'
        plan['sources'][0]['output/sources.json'] = json.dumps([first])
        strict = 'The sums increase strictly.'
        plan['records-write:6-01'][0]['output/records/Small/sq_step_strict.md'] = record_text(strict, source='gauss1801')
        plan['records-compare:6-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': 'Small.sq_step_strict', 'verdict': 'agrees', 'difference': ''}])}]
        latest = {**first, 'opened': 'abstract', 'attributions': [
            QUOTED, {'declaration': 'Small.sq_step_strict', 'sentence': strict, 'place': 'Abstract',
                     'quote': 'The stand-in words of the abstract.'}]}
        plan['sources:6'] = [{'@copy': [['bibliography.bib', 'output/bibliography.bib']],
                              'output/requests.json': '[]', 'output/sources.json': json.dumps([latest])}]
        self.assertEqual(self.run_command(plan, config=self.config()), 0, self.said)
        self.assertEqual([c['section'] for c in self.calls('sources')], ['5', '6'])
        decisions = self.decisions()
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('gauss1801 (opened: the abstract only): `Small.sq_step`, `Small.sq_step_strict`', decisions)
        self.assertIn('gauss1801 (opened: the abstract only)', report)
        self.assertNotIn('No session that checked the sources reported', report)
        self.assertNotIn('no source reader reported opening in full', decisions)
        uses = [('gauss1801', 'Small.sq_step')]
        self.assertEqual(finalize.partly_opened([first, latest], uses), {})
        self.assertEqual(finalize.partly_opened([latest, first], uses), {})

    def test_a_source_that_a_header_names_and_that_no_session_opened_in_full_is_named_with_its_records(self):
        # How much of a work was opened stands in sources.json, which goes with the work folder. The paper cites a
        # work in the place of a proof where the header of a record names it, so the works that headers name and that
        # were not opened in full are named in the decisions, each with those records, and kept for the report. Here
        # the record that is written after the fold-back names in its header the work that the record of the step
        # names, so the work is checked once more, and the entry of that check does not say how much was opened. The
        # same session enters two works into the headers of other records: of one it opened the abstract, and the
        # other it opened in full.
        self.from_the_records()
        plan = script()
        strict = 'The sums increase strictly.'
        plan['records-write:6-01'][0]['output/records/Small/sq_step_strict.md'] = record_text(strict, source='gauss1801')
        plan['records-compare:6-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': 'Small.sq_step_strict', 'verdict': 'agrees', 'difference': ''}])}]
        words = {'place': 'Section 1', 'quote': 'The stand-in words of the work at that place.'}
        plan['sources:6'] = [{
            'output/bibliography.bib': self.EULER + '@book{hardy1908,\n  author = {Hardy, G. H.},\n  title = {A Course '
                                                    'of Pure Mathematics},\n  year = {1908}\n}\n',
            'output/requests.json': '[]',
            'output/records/Small/helper_zero.md': record_text('The empty sum is zero.', source='euler1748'),
            'output/records/Small/twice_zero.md': record_text('Twice the empty sum is zero.', weight='unit',
                                                              source='hardy1908'),
            'output/sources.json': json.dumps([
                {'key': 'gauss1801', 'status': 'verified', 'identifier': 'isbn:1', 'note': '',
                 'attributions': [QUOTED, {'declaration': 'Small.sq_step_strict', 'sentence': strict, **words}]},
                {'key': 'euler1748', 'status': 'verified', 'identifier': 'isbn:2', 'opened': 'abstract', 'note': '',
                 'attributions': [{'declaration': 'Small.helper_zero', 'sentence': 'The empty sum is zero.', **words}]},
                {'key': 'hardy1908', 'status': 'verified', 'identifier': 'isbn:3', 'opened': 'full', 'note': '',
                 'attributions': [{'declaration': 'Small.twice_zero', 'sentence': 'Twice the empty sum is zero.',
                                   **words}]}])}]
        with patch('finalize.Run.compare_draft', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.6-compare`',
                      (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(len([call for call in self.calls('sources') if call['section'] == '6']), 1)
        decisions = self.decisions()
        self.assertIn('## Step 6: limits on source access for the final records\n\nThe headers of the records below '
                      'name these works. The source checks retained for the final records do not show that the full '
                      'texts were opened. Treat each attribution as supported only to the extent of the text checked. '
                      'See the final paper for actual citations.\n\n'
                      '- euler1748 (opened: the abstract only): `Small.helper_zero`\n'
                      '- gauss1801 (opened: not recorded): `Small.sq_step`, `Small.sq_step_strict`\n', decisions)
        self.assertNotIn('hardy1908', decisions)
        # The step keeps for the report the works and how much of each was opened, as the decisions give them.
        self.assertEqual(read_json(self.work / 'state.json')['partly_opened'],
                         ['euler1748 (opened: the abstract only)', 'gauss1801 (opened: not recorded)'])

    def test_a_session_that_a_safeguard_stops_every_time_stops_the_run_where_it_is_needed_and_not_where_it_checks(self):
        # The sign of such a stop is known for the Claude CLI, so the sessions that check are given a Claude model.
        self.configure(roles={'review': [{'model': 'claude/opus', 'effort': 'high'}]})
        plan = script()
        plan['records-compare:5-01'] = [{'@stopped': ''}]
        plan['package-read'] = [{'@stopped': ''}]
        # A session that was stopped once is started again as it was, and what it then leaves is taken.
        plan['selection-read'] = [{'@stopped': ''}, plan['selection-read'][0]]
        # The session that checks the sources makes what the run needs. It is stopped both times that the first start
        # of the command launches it, and that start ends there.
        plan['sources'] = [{'@stopped': ''}] * 2 + plan['sources']
        # The account under which this run is made has the name of the library, and its home folder the name of a
        # definition: words that stand in most files of the package, and in no path of a home folder.
        with patch('package.account_names', return_value=['Small', 'oddSum']):
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
            report = (self.work / 'report.md').read_text(encoding='utf-8')
            self.assertIn('The run stopped at the step `2.5-records`', report)
            self.assertIn('A model safeguard stopped both attempts at sources (5)', report)
            self.assertIn('## What to do\n\nInspect prompt.txt and the CLI logs', report)
            # Started again, the command tries the same session again, and the run comes to its end.
            self.assertEqual(self.run_command(config=self.config()), 0, self.said)
        self.assertEqual(len(self.calls('sources')), 3)
        for kind, section in (('records-compare', '5-01'), ('package-read', None), ('selection-read', None), ('sources', '5')):
            first, second, *_ = [call for call in self.calls(kind) if call['section'] == section]
            # The same prompt and the same files, with no word of the stop and nothing of the stopped session.
            self.assertEqual((first['prompt'], first['given']), (second['prompt'], second['given']), kind)
        log = read_json(self.work / 'log.json')
        self.assertEqual([(event['kind'], event['section']) for event in log if event['event'] == 'safeguard'].count(
            ('selection-read', None)), 1)
        # The comparison of the records belongs to the step that each start entered, so both starts tried it.
        self.assertEqual(sorted((event['kind'], event['section'], event['attempts']) for event in log
                                if event['event'] == 'not done'),
                         [('package-read', None, 2), ('records-compare', '5-01', 2), ('records-compare', '5-01', 2)])
        # The sessions that check ran on the first model of the role `review`, and every other session on the first
        # entry of `models`, so that a different model checks than wrote.
        writer = read_json(self.instance / 'settings.json')['models'][0]['model']
        checking = {'selection-read', 'records-compare', 'sources', 'draft-compare', 'history-read', 'package-read'}
        self.assertEqual({call['kind'] for call in self.calls() if call['model'] == 'claude/opus'}, checking)
        self.assertEqual({call['model'] for call in self.calls() if call['kind'] not in checking}, {writer})
        readme = (self.solved / 'README.md').read_text(encoding='utf-8')
        self.assertIn('The following checks were skipped because a safeguard stopped every attempt.', readme)
        self.assertIn('independent comparison of the following records with Lean: '
                      '`Small.added_six`, `Small.named_four`', readme)
        self.assertIn("independent reading of the proposed package without "
                      "the research archive or final checksum list", readme)
        self.assertNotIn('independent check of the factual claims '
                         'in the first selection decision', readme)  # that reading was made
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('- A safeguard stopped every attempt at the following checks.', report)
        self.assertIn("  - independent reading of the proposed package without "
                      "the research archive or final checksum list.", report)
        # The final check did not stop for either name as a word by itself, and the report gives both names and lists
        # the files that hold one so, a member of the archive after the archive.
        self.assertIn('## Possible references to the local account\n\nThe packaging command ran under the account `Small` '
                      'with home folder `oddSum`. The scan found no matching home-directory path. '
                      'The files below contain either name as a word on its own.',
                      report)
        self.assertIn('\n- lean/Small/Root.lean\n', report)
        self.assertIn('\n- knowledge/odd-knowledge.tar.xz, member canon/lean/Small/Root.lean\n', report)
        self.assertNotIn('\n- paper/paper.pdf\n', report)

    def test_a_part_whose_session_the_provider_refuses_is_not_discarded_and_the_run_stops_until_it_is_taken(self):
        self.configure(retry_max_seconds=1)  # the wait for a refusal that names no time
        plan = script()
        # The provider has no capacity for the model at the first two runs of the session. At the next two the CLI
        # ends with an error before the session writes anything, as when the network fails. The fifth run is sound.
        plan['simplify:core'] = [{'@refused': ''}, {'@refused': ''}, {'@failed': ''}, {'@failed': ''}] + plan['simplify:core']
        with patch('command_sessions.LIMIT_WAITS', 1):
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
        # The session was waited for and started again once, in its folder. Then the run stopped and named the reason.
        refused = [call for call in self.calls('simplify') if call['section'] == 'core']
        self.assertEqual((len(refused), refused[0]['folder']), (2, refused[1]['folder']))
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.3-simplify`', report)
        self.assertIn('The provider refused both attempts at simplify (core)', report)
        self.assertIn('The last refusal was model_capacity', report)
        self.assertIn('## What to do\n\nWait until the provider can run this model again', report)
        # The part was not discarded for it. Started again, the command launches the session, and the CLI of both
        # attempts ends with an error before the session writes anything. That is nothing a session wrote, so the part
        # is not discarded for it either: the run stops again, and the report says where the words of the CLI are.
        self.assertEqual(self.run_command(config=self.config()), 2)
        self.assertEqual(len([call for call in self.calls('simplify') if call['section'] == 'core']), 4)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.3-simplify`', report)
        self.assertIn('No usable output for simplify (core) after 2 attempts. For every attempt checked, the CLI '
                      'exited with an error and output/ was empty.\noutput/report.json was not written', report)
        self.assertIn('## What to do\n\nUse the session entries in log.json', report)
        self.assertNotIn('the simplification of the part core', self.decisions())
        # Started once more, the command launches the session and accepts the part.
        with patch('finalize.Run.merge', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.4-merge`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(len([call for call in self.calls('simplify') if call['section'] == 'core']), 5)
        self.assertEqual(read_json(self.work / 'lib' / '3-parts' / 'parts.json'), {'accepted': ['core'], 'discarded': ['aux']})
        self.assertNotIn('the simplification of the part core', self.decisions())

    def test_record_comparison_rejects_a_missing_or_contradictory_explanation(self):
        self.from_the_records()
        plan = script()
        first = plan['records-compare:6-01'][0]
        name = 'Small.sq_step_strict'
        plan['records-compare:6-01'] = [
            {**first, 'output/verdicts.json': json.dumps([
                {'declaration': name, 'verdict': 'corrected', 'difference': ' '}])},
            {'output/verdicts.json': json.dumps([
                {'declaration': name, 'verdict': 'agrees', 'difference': 'I could not check the proof.'}])}]
        self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        retry = [c for c in self.calls('records-compare') if c['section'] == '6-01'][1]
        self.assert_independent_retry(retry, f"{name}: explain in 'difference' what you corrected")
        self.assertIn(f"{name}: leave 'difference' empty for 'agrees'", package.read_text(self.work / 'report.md'))
        self.assertNotIn('2.6-records', read_json(self.work / 'state.json')['steps'])

    def test_duplicate_rows_do_not_override_a_correction(self):
        plan = script()
        cases = [('history-write', 'entries', 'event', {'text': 'A different account.'}),
                 ('history-read', 'verdicts', 'event', {'verdict': 'corrected', 'text': 'A correction.'}),
                 ('records-compare:5-01', 'verdicts', 'declaration',
                  {'verdict': 'corrected', 'difference': 'I could not check this step.'}),
                 ('sources', 'sources', 'key', {'opened': 'none', 'attributions': []}),
                 ('draft-compare', 'verdicts', 'id', {'verdict': 'cut'})]
        for key, file, field, earlier in cases:
            path = f'output/{file}.json'
            rows = json.loads(plan[key][0][path])
            plan[key].insert(0, {**plan[key][0], path: json.dumps([{**rows[0], **earlier}, *rows])})
        self.assertEqual(self.run_command(plan, config=self.config()), 0, self.said)
        for key, file, field, _ in cases:
            kind, _, section = key.partition(':')
            first, retry = [call for call in self.calls(kind) if not section or call['section'] == section]
            message = f'{file}.json: give only one row for {field}'
            if kind == 'history-write':
                self.assertIn(message, retry['prompt'])
            else:
                self.assert_independent_retry(retry, message)

    def test_a_record_whose_statement_says_more_than_lean_is_written_again_before_the_freeze(self):
        self.from_the_records()
        said = 'The record adds that both sides are 0 for n = 0, which the Lean statement does not say.'
        self.disagreements = [{'label': 'thm:main', 'record_disagreement': said}]
        plan = script()
        plan['records-write:6-01'][0]['output/records/Small/root.md'] = RECORDS['Small/root.md']
        plan['records-compare:6-01'] = [{
            'output/verdicts.json': json.dumps([{'declaration': name, 'verdict': 'agrees', 'difference': ''}
                                                for name in ('Small.root', 'Small.sq_step_strict')])}]
        plan['draft-compare'] = [{'output/verdicts.json': json.dumps([
            {'id': 'g1', 'verdict': 'rewritten', 'text': 'For every $n$, $s(n) < s(n+1)$.'},
            {'id': 's:thm:main', 'verdict': 'same'}])}]
        self.halted_after_the_freeze(plan)
        # The record is due like one whose declaration changed, and its writer and its comparer are told why.
        entry = {'declaration': 'Small.root', 'file': 'Small/Root.lean', 'why': finalize.DISAGREES,
                 'record': 'records/Small/root.md', 'disagreement': said}
        write = next(call for call in self.calls('records-write') if call['section'] == '6-01')
        compare = next(call for call in self.calls('records-compare') if call['section'] == '6-01')
        self.assertIn(entry, self.session_file(write, 'todo.json'))
        self.assertIn(entry, self.session_file(compare, 'todo.json'))
        # The drafted statement that was made from that record is compared with the declaration again.
        rows = self.session_file(self.calls('draft-compare')[0], 'rows.json')
        self.assertEqual([row['id'] for row in rows], ['s:thm:main', 'g1'])
        self.assertIn('## Step 6: possible overstatements in the records', self.decisions())
        self.assertIn('- `Small.root`: ' + said, self.decisions())

    def test_the_record_of_a_root_that_a_derivation_proves_is_listed_as_changed(self):
        derived = module_text(theorem('root', ROOT_STATEMENT, uses=['named_four'], proof='rfl',
                                      doc='The sum of the first `n` odd numbers is the square of `n`.'),
                              imports=('Small.Defs', 'Small.Helper'))
        option = {'id': 'a', 'main': 'Small.named_four', 'route': 'derivation', 'proves': 'p', 'rests_on': 'r', 'size': 's',
                  'for': 'f', 'against': 'a'}
        plan = script(selection=[{'output/decision.json': decision(options=[option]), 'output/derivations/a.lean': derived}],
                      review=[{'output/review.json': json.dumps({
                          'parts': [{'id': 'core', 'modules': ['Small.Root', 'Small.Helper']}], 'cross': []})}])
        plan['simplify:core'] = [{'output/report.json': json.dumps({'deleted': [], 'cross': [], 'notes': ''})}]
        plan['records-write:5-01'] = [{
            'output/records/Small/root.md': record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                                                        proof='From `Small.named_four`.'),
            'output/records/Small/named_four.md': record_text('The first four odd numbers sum to sixteen.'),
            'output/findings.json': '[]'}]
        plan['records-compare:5-01'] = [{'output/verdicts.json': json.dumps([
            {'declaration': name, 'verdict': 'agrees', 'difference': ''} for name in ('Small.root', 'Small.named_four')])}]
        with patch('finalize.Run.draft', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.6-draft`', (self.work / 'report.md').read_text(encoding='utf-8'))
        # The research wrote the root's record for the proof it gave. The root now has the proof of the derivation,
        # so its record is listed as written for another Lean text, whatever the old record names.
        todo = self.session_file(self.calls('records-write')[0], 'todo.json')
        self.assertEqual({item['declaration']: item['why'] for item in todo},
                         {'Small.named_four': 'names a declaration that is gone', 'Small.root': 'changed'})

    def test_each_fault_of_what_lean_reports_and_of_the_registry_files_stops_the_run_at_the_freeze(self):
        self.from_the_records()
        self.draft = {'statements': [DRAFT['statements'][0]], 'formulas': [], 'gaps': [], 'citations': []}
        # Lean reports for the root an axiom that the instance does not allow, what it prints for the main theorem has
        # no axioms line, and the title that the plan of the paper gives is longer than the registry takes for a name.
        # Before that, Lean elaborates the statement that Challenge.lean prints for the main theorem to another term
        # than the library's. That alone stops nothing: the root alone is compared, and the reason is recorded.
        lake = {'axioms': {'Small.root': ['propext', 'sorryAx'], 'Small.sq_step': None},
                'elaborates_otherwise': 'theorem Small.sq_step'}
        with patch.dict(PLAN, title='T' * 301):
            self.assertEqual(self.run_command(script(), config=self.config(), lake=lake), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.7-freeze`', report)
        self.assertIn('Small.root depends on axioms that the instance does not allow: sorryAx', report)
        self.assertIn('Check.lean prints no axioms line for Small.sq_step', report)
        self.assertIn('formalization.yaml: project.name is a nonempty text of at most 300 characters', report)
        self.assertNotIn('2.7-freeze', read_json(self.work / 'state.json')['steps'])
        self.assertFalse(self.solved.exists())
        self.assertIn('Only the root was compared. Including the main theorem `Small.sq_step` in Challenge.lean failed: '
                      'These statements differ between Challenge.lean and the library: Small.sq_step', self.decisions())
        registry = self.work / 'package' / 'lean'
        self.assertEqual(read_json(registry / 'comparator.json')['theorem_names'], ['Small.root'])
        self.assertNotIn('Small.sq_step', (registry / 'Challenge.lean').read_text(encoding='utf-8'))

    def test_what_lake_prints_for_a_build_that_fails_is_in_the_report_whole(self):
        self.from_the_records()
        self.draft = {'statements': [DRAFT['statements'][0]], 'formulas': [], 'gaps': [], 'citations': []}
        # The stand-in for Lake fails every call and names in what it prints the variable it was started without. The
        # name is long here, so that the beginning of the line lies far from the end of what Lake printed.
        missing = 'DO_MATH_TEST_' + 'X' * 1600
        self.assertEqual(self.run_command(script(), config=self.config(), lake={'needs_variable': missing}), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.7-freeze`', report)
        self.assertIn('lake build ended with exit code 1: error: the stand-in for Lake was started without ' + missing
                      + ' in its environment', report)

    def test_a_draft_that_the_paper_command_does_not_make_stops_the_run(self):
        self.from_the_records()
        self.paper_code = 1  # the paper command ends without having made the draft
        self.assertEqual(self.run_command(script(), config=self.config()), 2)
        self.assertIn('the paper command did not make the draft: exit code 1', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertNotIn('2.6-draft', read_json(self.work / 'state.json')['steps'])
        self.assertEqual(self.steps()[-1], '2.6-draft')  # no later step was entered

    def test_a_defect_of_the_program_in_a_step_stops_the_run_at_that_step_with_the_traceback(self):
        # An exception that no exit check raises is a defect of the program. The run stops at the step all the same:
        # the report names the step and holds the traceback, and the step is not recorded as passed.
        self.from_the_records()
        with patch('finalize.Run.draft', side_effect=TypeError('a defect of the program')):
            self.assertEqual(self.run_command(script(), config=self.config()), 2, self.said)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.6-draft`', report)
        self.assertIn('the program failed in this step:\nTraceback (most recent call last):', report)
        self.assertIn('TypeError: a defect of the program', report)
        self.assertNotIn('2.6-draft', read_json(self.work / 'state.json')['steps'])

    def test_a_package_that_fails_the_final_check_stops_the_run_and_is_not_moved(self):
        self.from_the_records()
        # The session that writes the prose of the README gives a path of a machine, which its instruction forbids.
        # The check of the prose does not read for that, so the final check is the first to find it.
        plan = script(readme_write=[{'output/outline.md': 'The proof is by induction; it was checked in D:/lean-work.\n',
                                     'output/obtained.md': 'The research made {{facts.publications}} publication.\n'}])
        self.assertEqual(self.run_command(plan, config=self.config()), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `6-check`', report)
        self.assertIn('the package does not pass its final check: README.md holds a drive path', report)
        self.assertNotIn('6-check', read_json(self.work / 'state.json')['steps'])
        self.assertTrue((self.work / 'package' / 'README.md').is_file())
        self.assertFalse(self.solved.exists())
        # No step before the final check is made again, and the report says so where it says what the user does.
        self.assertIn('## What to do\n\nThe final check reads the finished package.', report)


class SelectionTests(FinalizeCase):
    def stopped_at_the_take(self, plan):
        with patch('finalize.Run.take', side_effect=paper.Stop('halted for the test')):
            code = self.run_command(plan, config=self.config())
        return code

    def test_an_empty_reading_has_no_verdict_on_the_selected_result(self):
        plan = script()
        plan['selection-read'].insert(0, {'output/reading.json': json.dumps({'claims': []})})
        self.assertEqual(self.stopped_at_the_take(plan), 2)
        first, retry = self.calls('selection-read')
        self.assert_independent_retry(retry, 'Report the factual claims you checked')
        self.assertEqual(len(self.calls('selection')), 1)
        self.assertIn('1-selection', read_json(self.work / 'state.json')['steps'])

    def test_a_derivation_is_compiled_and_becomes_the_module_of_the_root(self):
        derived = module_text(theorem('root', ROOT_STATEMENT, uses=['named_four'], proof='rfl',
                                      doc='The sum of the first `n` odd numbers is the square of `n`.'),
                              imports=('Small.Defs', 'Small.Helper'))
        options = [{'id': 'a', 'main': 'Small.sq_step', 'route': 'present', 'proves': 'p', 'rests_on': 'r', 'size': 's',
                    'for': 'f', 'against': 'a'},
                   {'id': 'b', 'main': 'Small.named_four', 'route': 'derivation', 'proves': 'p', 'rests_on': 'r', 'size': 's',
                    'for': 'f', 'against': 'a'}]
        reading = {'claims': [{'option': 'a', 'claim': 'The root uses Small.sq_step.', 'holds': True,
                               'changes_comparison': False, 'printed': False},
                              {'option': 'b', 'claim': 'It is shorter.', 'holds': False, 'correction': 'It is not shorter.',
                               'changes_comparison': True, 'printed': False}]}
        plan = script(selection=[{'output/decision.json': decision(options=options, choice='b', runner_up='a'),
                                  'output/derivations/b.lean': derived}],
                      selection_read=[{'output/reading.json': json.dumps(reading)}])
        self.assertEqual(self.stopped_at_the_take(plan), 2)
        selected = self.work / 'lib' / '0-selected'
        self.assertEqual((selected / 'lean' / 'Small' / 'Root.lean').read_text(encoding='utf-8'), derived)
        index = read_json(selected / 'index.json')
        self.assertEqual(index['entries']['Small.root']['uses'], ['Small.named_four'])
        self.assertEqual(read_json(self.work / 'state.json')['main'], 'Small.named_four')
        # The reading corrected a ground of the comparison, so the selection decided once more, and that was the end.
        calls = [call for call in self.calls() if not call['kind'].startswith('history')]  # stage 3 runs beside
        self.assertEqual([(call['kind'], call['section']) for call in calls],
                         [('selection', None), ('selection-read', None), ('selection', 'again')])
        self.assertLessEqual({'reading.json', 'previous/decision.json', 'previous/derivations/b.lean'}, set(calls[2]['given']))
        self.assertIn('derivations/b.lean', calls[1]['given'])
        self.assertIn('Option b, claim: It is shorter. Reader’s finding: It is not shorter.', self.decisions())
        self.assertIn('The independent reader did not check that second decision.', self.decisions())
        # What the session wrote for and against an option ends as a sentence before the words that follow it.
        self.assertIn('- b: `Small.named_four`. For: f. Against: a.\n', self.decisions())

    def test_a_derivation_cannot_replace_the_selected_theorem(self):
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.root, run.state = 'Small.root', {'main': None, 'root_module': 'Small.Root'}
        index = canon.read_index(self.instance / 'canon/index.json')
        index['entries']['Small.sq_step']['module'] = 'Small.Root'
        run.statement_hash = index['entries'][run.root]['statement_hash']
        run.allowed = index['entries'][run.root]['axioms']
        model = replay(self.instance)
        output = self.root / 'output'
        selected = json.loads(decision())
        selected['options'][0]['route'] = 'derivation'
        package.write_json(output / 'decision.json', selected)
        package.write_text(output / 'derivations/a.lean', ROOT_PROOF)
        for key in ('statement_hash', 'source_sha'):
            changed = json.loads(json.dumps(index))
            changed['entries']['Small.sq_step'][key] = 'different'
            with self.subTest(key=key), patch.object(run, 'library_ok', return_value=([], changed)), \
                    self.assertRaises(paper.Unusable) as error:
                run.read_decision(output, index, model, BIBLIOGRAPHY)
            self.assertIn('Small.sq_step', ' '.join(error.exception.problems))

    def test_a_corrected_claim_in_a_text_the_package_prints_sends_the_decision_back(self):
        reading = {'claims': [{'option': 'a', 'claim': 'It settles a conjecture.', 'holds': False,
                               'correction': 'root.md names no conjecture.', 'changes_comparison': False, 'printed': True}]}
        self.assertEqual(self.stopped_at_the_take(script(selection_read=[{'output/reading.json': json.dumps(reading)}])), 2)
        calls = [call for call in self.calls() if not call['kind'].startswith('history')]  # stage 3 runs beside
        self.assertEqual([(call['kind'], call['section']) for call in calls],
                         [('selection', None), ('selection-read', None), ('selection', 'again')])
        self.assertIn('Option a, claim: It settles a conjecture. Reader’s finding: root.md names no conjecture.', self.decisions())
        self.assertIn('The independent reader did not check that second decision.', self.decisions())

    def test_a_corrected_claim_that_is_not_printed_and_changes_no_ground_is_recorded_and_no_more(self):
        reading = {'claims': [{'option': 'a', 'claim': 'It has four modules.', 'holds': False, 'correction': 'It has three.',
                               'changes_comparison': False, 'printed': False}]}
        self.assertEqual(self.stopped_at_the_take(script(selection_read=[{'output/reading.json': json.dumps(reading)}])), 2)
        self.assertEqual(len(self.calls('selection')), 1)
        self.assertIn('Option a, claim: It has four modules. Reader’s finding: It has three.\n', self.decisions())
        self.assertNotIn('that second decision', self.decisions())

    def test_selection_requires_a_reading_for_each_option(self):
        option = json.loads(decision())['options'][0]
        options = [option, dict(option, id='b', main='Small.root')]
        plan = script(selection=[{'output/decision.json': decision(options=options, runner_up='b')}])
        plan['selection-read'].insert(0, {'output/reading.json': '{"claims": []}'})
        self.assertEqual(self.stopped_at_the_take(plan), 2)
        first, second = self.calls('selection-read')
        self.assert_independent_retry(second, 'No factual claim was assessed for these options: a, b')
        self.assertIn('No factual claim was assessed for these options: b', package.read_text(self.work / 'report.md'))
        self.assertNotIn('1-selection', read_json(self.work / 'state.json')['steps'])

    def test_an_accepted_output_inside_a_step_that_stopped_is_not_made_again_and_may_not_change(self):
        unread = {'output/reading.json': json.dumps({'claims': 'none'})}
        self.assertEqual(self.run_command(script(selection_read=[unread]), config=self.config()), 2)
        self.assertIn('The run stopped at the step `1-selection`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual((len(self.calls('selection')), len(self.calls('selection-read'))), (1, 2))
        state = read_json(self.work / 'state.json')
        self.assertNotIn('1-selection', state['steps'])
        accepted = state['accepted']['selection']
        output = self.work / accepted['folder'] / 'output'
        self.assertEqual(accepted['hash'], canon.tree_hash(output))  # hashed when it was accepted
        # The accepted output was changed between two starts: the run stops and names it.
        original = (output / 'decision.json').read_bytes()
        (output / 'decision.json').write_bytes(original + b'\n')
        self.assertEqual(self.run_command(script(), config=self.config()), 2)
        self.assertIn(f"Session {accepted['folder']} has missing or changed output. "
                      "Restore the accepted output whose hash appears in state.json.",
                      (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual((len(self.calls('selection')), len(self.calls('selection-read'))), (1, 2))
        (output / 'decision.json').write_bytes(original)
        # The step is made again from its start, except for the session whose output was accepted.
        self.assertEqual(self.stopped_at_the_take(script()), 2)
        self.assertIn('The run stopped at the step `2.1-take`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual((len(self.calls('selection')), len(self.calls('selection-read'))), (1, 3))
        self.assertEqual(len(self.calls('history-write')), 1)  # stage 3 had come to its end beside the stopped step
        self.assertIn('1-selection', read_json(self.work / 'state.json')['steps'])

    def test_a_choice_that_is_not_eligible_is_sent_back_with_the_eligible_options(self):
        wrong_statement = module_text(theorem('root', '(n : Nat) : oddSum n = n', uses=['named_four'], proof='rfl'),
                                      imports=('Small.Defs', 'Small.Helper'))
        options = [{'id': 'a', 'main': 'Small.sq_step', 'route': 'present', 'proves': 'p', 'rests_on': 'r', 'size': 's',
                    'for': 'f', 'against': 'a'},
                   {'id': 'b', 'main': 'Small.named_four', 'route': 'derivation', 'proves': 'p', 'rests_on': 'r', 'size': 's',
                    'for': 'f', 'against': 'a'},
                   {'id': 'c', 'main': 'Small.unused_two', 'route': 'present', 'proves': 'p', 'rests_on': 'r', 'size': 's',
                    'for': 'f', 'against': 'a'}]
        plan = script(selection=[{'output/decision.json': decision(options=options, choice='b', runner_up='a'),
                                  'output/derivations/b.lean': wrong_statement},
                                 {'output/decision.json': decision(options=options[:1])}])
        self.assertEqual(self.stopped_at_the_take(plan), 2)
        second = self.calls('selection')[1]['prompt']
        self.assertIn('its derivation is not accepted: the statement hash of the root Small.root is ', second)
        self.assertIn('The root’s `match_hash` differs from the one in the research index.', second)
        self.assertIn("Option c: to keep the existing proof, the root declaration itself must have a complete proof "
                      "using only the allowed axioms and relying on Small.unused_two.", second)
        self.assertIn('The chosen option is ineligible. Eligible options: a', second)
        self.assertEqual(read_json(self.work / 'state.json')['main'], 'Small.sq_step')

    def test_a_decision_without_its_parts_is_not_accepted(self):
        faults = [({'runner_up': 'a'}, 'Set "runner_up" to null when there is only one option.'),
                  ({'reasons': ' '}, '"reasons" is empty'),
                  ({'registry': {'arxiv': ['Math CO'], 'msc2020': ['05A15', '5A'], 'origin': 'new',
                                 'sources': [{'key': 'absent', 'relationship': 'background'}]}}, 'registry.msc2020')]
        entries = [{'output/decision.json': decision(**fault)} for fault, _ in faults[:2]]
        plan = script(selection=entries)
        with patch('finalize.Run.take', side_effect=paper.Stop('halted')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `1-selection`', report)
        self.assertIn(faults[1][1], report)
        self.assertIn(faults[0][1], self.calls('selection')[1]['prompt'])
        run = finalize.Run(self.instance, 'odd', finalize.default_config())
        run.definitions, run.allowed, run.root = ['Small.Defs'], ['propext'], 'Small.root'
        output = self.root / 'output'
        output.mkdir()
        (output / 'decision.json').write_text(decision(**faults[2][0]), encoding='utf-8')
        with self.assertRaises(paper.Unusable) as raised:
            run.read_decision(output, canon.read_index(self.instance / 'canon' / 'index.json'), replay(self.instance), BIBLIOGRAPHY)
        # Four faults of the values given, and what this registry block lacks: the account of fidelity, the three
        # texts on where the result comes from, and the list of earlier formalisations.
        self.assertEqual(len(raised.exception.problems), 9, raised.exception.problems)
        # Each of the nine has a sentence of its own, which names its key. Two are looked for here: the codes that
        # were given, and the account of fidelity, which the block lacks.
        for key in (faults[2][1], '"registry.divergences"'):
            self.assertTrue(any(key in problem for problem in raised.exception.problems), key)


class TakeStepTests(FinalizeCase):
    def blind_take(self):
        """A patch of `package.take` under which the take removes a lemma that the root's proof needs.

        Lean uses a lemma that the index does not show under the root, as `simp` uses a lemma without a trace in the
        term: here the index is made blind to one use."""
        real = package.take

        def blind(index, *rest):
            index = json.loads(json.dumps(index))
            index['entries']['Small.root']['uses'].remove('Small.helper_zero')
            return real(index, *rest)

        return patch('package.take', side_effect=blind)

    def test_a_take_that_does_not_build_is_repaired_by_putting_elements_back_and_by_nothing_else(self):
        helper = (self.instance / 'canon' / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8')
        plan = script(restore=[{'output/lean/Small/Helper.lean': helper.replace('oddSum 4 = 16', 'oddSum 4 = 61')},
                               {'output/lean/Small/Helper.lean': helper}])
        with patch('finalize.Run.review', side_effect=paper.Stop('halted for the test')), self.blind_take():
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
        self.assertIn('The run stopped at the step `2.2-review`', (self.work / 'report.md').read_text(encoding='utf-8'))
        first, second = self.calls('restore')
        self.assertLessEqual({'lean/Small/Helper.lean', 'before/Small/Helper.lean', 'removed.json', 'errors.txt'}, set(first['given']))
        folder = self.work / 'sessions' / first['folder']
        self.assertIn("unknown identifier 'helper_zero'", (folder / 'errors.txt').read_text(encoding='utf-8'))
        self.assertNotIn('helper_zero', (folder / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'))
        self.assertIn('theorem helper_zero', (folder / 'before' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'))
        self.assertEqual(read_json(folder / 'removed.json'), [
            {'declaration': 'Small.helper_zero', 'file': 'Small/Helper.lean', 'proved': True},
            {'declaration': 'Small.unused_two', 'file': 'Small/Helper.lean', 'proved': True}])
        self.assertIn('contains edits beyond the permitted restorations and deletions. '
                      'Copy each restored block exactly from before/', second['prompt'])
        taken = read_json(self.work / 'lib' / '1-taken' / 'taken.json')
        self.assertEqual((taken['restored'], taken['removed']), (['Small.helper_zero', 'Small.unused_two'], ['Small.stray']))
        self.assertEqual((self.work / 'lib' / '1-taken' / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'), helper)
        self.assertTrue((self.work / 'lib' / '1-taken' / 'records' / 'Small' / 'helper_zero.md').is_file())
        self.assertIn('Restored declarations: `Small.helper_zero`, `Small.unused_two`', self.decisions())

    def test_a_restore_that_returns_no_file_stops_the_run_with_the_modules_that_still_fail(self):
        # Two sessions find nothing to put back and return no file, as the instruction has them do. The program builds
        # the library as the take left it, so the report and the second session's prompt name what fails.
        with self.blind_take():
            self.assertEqual(self.run_command(script(restore=[{}]), config=self.config()), 2)
        report = (self.work / 'report.md').read_text(encoding='utf-8')
        self.assertIn('The run stopped at the step `2.1-take`', report)
        self.assertIn("unknown identifier 'helper_zero'", report)
        _, second = self.calls('restore')  # two sessions for the task, and no third
        self.assertIn("unknown identifier 'helper_zero'", second['prompt'])

    def test_a_theorem_without_a_proof_is_not_put_back_and_the_private_declaration_that_names_it_is_deleted(self):
        # The research left `named_four` without a proof, which its index says, and a private declaration of a module
        # that stays names it. The take removes the theorem, the module no longer builds, and the theorem may not come
        # back: the first session puts it back and is refused, the second deletes the private declaration.
        real = package.take

        def unproved(index, *rest):
            index = json.loads(json.dumps(index))
            index['entries']['Small.named_four']['axioms'] = ['sorryAx']
            return real(index, *rest)

        helper = (self.instance / 'canon' / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8')
        with_theorem = helper.replace(UNUSED + '\n\n', '')
        without = with_theorem.replace(HELPER_PARTS[5] + '\n\n' + HELPER_PARTS[6] + '\n\n', '')
        plan = script(restore=[{'output/lean/Small/Helper.lean': with_theorem}, {'output/lean/Small/Helper.lean': without}])
        with patch('finalize.Run.review', side_effect=paper.Stop('halted for the test')), \
                patch('package.take', side_effect=unproved):
            self.assertEqual(self.run_command(plan, config=self.config()), 2)
        self.assertIn('The run stopped at the step `2.2-review`', (self.work / 'report.md').read_text(encoding='utf-8'))
        first, second = self.calls('restore')
        folder = self.work / 'sessions' / first['folder']
        self.assertIn("unknown identifier 'named_four'", (folder / 'errors.txt').read_text(encoding='utf-8'))
        self.assertIn({'declaration': 'Small.named_four', 'file': 'Small/Helper.lean', 'proved': False},
                      read_json(folder / 'removed.json'))
        self.assertIn('puts back Small.named_four', second['prompt'])
        taken = read_json(self.work / 'lib' / '1-taken' / 'taken.json')
        self.assertEqual((taken['restored'], taken['removed']), ([], ['Small.named_four', 'Small.stray', 'Small.unused_two']))
        self.assertEqual((self.work / 'lib' / '1-taken' / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'), without)
        self.assertFalse((self.work / 'lib' / '1-taken' / 'records' / 'Small' / 'named_four.md').exists())
        decisions = self.decisions()
        self.assertIn('Restored declarations: none.', decisions)
        self.assertIn('  have h1 := named_four', decisions)  # the deleted lines are kept for the user

    def test_a_private_declaration_whose_own_proof_is_open_is_deleted_at_the_take(self):
        # The research left the proof of a private declaration open. What is no element stays through the take, and the
        # module builds with the open proof, so only the index shows it. The session of the take is told of it: the
        # first returns the module as the take left it and is refused, the second deletes the declaration.
        private = HELPER_PARTS[6]
        left_open = private[:-len('rfl')] + 'sorry'
        lean = self.instance / 'canon' / 'lean' / 'Small' / 'Helper.lean'
        lean.write_text(lean.read_text(encoding='utf-8').replace(private, left_open), encoding='utf-8', newline='\n')
        index = read_json(self.instance / 'canon' / 'index.json')
        for item in index['hidden'].values():
            item['sorry'] = item.get('user') == 'Small.hidden_three'
        write_json(self.instance / 'canon' / 'index.json', index)
        git(self.instance, 'commit', '-m', 'an open private proof', '--', 'canon/lean/Small/Helper.lean', 'canon/index.json')
        taken = lean.read_text(encoding='utf-8').replace(UNUSED + '\n\n', '')
        without = taken.replace(left_open + '\n\n', '')
        plan = script(restore=[{'output/lean/Small/Helper.lean': taken}, {'output/lean/Small/Helper.lean': without}])
        with patch('finalize.Run.review', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.2-review`', (self.work / 'report.md').read_text(encoding='utf-8'))
        first, second = self.calls('restore')
        told = 'Small.Helper: Small.hidden_three has an unfinished proof (`sorry`). It has no separate record.'
        errors = (self.work / 'sessions' / first['folder'] / 'errors.txt').read_text(encoding='utf-8')
        self.assertEqual(errors.count(told), 1)
        self.assertIn(told, second['prompt'])
        self.assertEqual((self.work / 'lib' / '1-taken' / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'), without)
        decisions = self.decisions()
        self.assertIn('The reduced library compiled but retained unfinished proofs outside its public declarations.',
                      decisions)
        self.assertIn('    private theorem hidden_three : oddSum 3 = 9 := by', decisions)

    def test_an_open_proof_under_the_name_of_an_element_is_deleted_at_the_take(self):
        # Each private helper is an independent source declaration. One shares the
        # prefix of a removed theorem, the other that of a theorem the package needs.
        # Both unfinished helpers must be identified for removal.
        nine = theorem('open_nine', ': oddSum 9 = 81')
        left = 'private theorem open_nine.first : oddSum 0 = 0 := by\n  sorry'
        under = 'private theorem helper_zero.first : oddSum 0 = 0 := by\n  sorry'
        helper = module_text('\n\n'.join(HELPER_PARTS[:3] + [under] + HELPER_PARTS[3:] + [nine, left]))
        self.instance = self.root / 'open'
        shutil.copytree(template('challenge'), self.instance)
        self.addCleanup(stop_broker, self.instance)
        self.prove_root(helper, {
            **RECORDS, 'Small/open_nine.md': record_text('The first nine odd numbers sum to eighty-one.', weight='unit'),
            'Small/helper_zero.md': record_text('The empty sum is zero.', proof='Both sides are the empty sum.')})
        index = read_json(self.instance / 'canon' / 'index.json')
        entry = index['entries']['Small.helper_zero']
        self.assertEqual((entry['lean_proof'], entry['axioms']), ('complete', []))
        self.assertEqual(index['entries']['Small.open_nine']['lean_proof'], 'sorry')
        self.assertEqual(sorted(item['user'] for item in index['hidden'].values() if item['user'].endswith('.first')),
                         ['Small.helper_zero.first', 'Small.open_nine.first'])
        self.assertEqual(replay(self.instance)['root_state'], 'formal_proved')
        taken = helper.replace(UNUSED + '\n\n', '').replace(nine + '\n\n', '')
        without = taken.replace(under + '\n\n', '').replace(left + '\n\n', '')
        plan = script(restore=[{'output/lean/Small/Helper.lean': taken}, {'output/lean/Small/Helper.lean': without}])
        with patch('finalize.Run.review', side_effect=paper.Stop('halted for the test')):
            self.assertEqual(self.run_command(plan, config=self.config()), 2, self.said)
        self.assertIn('The run stopped at the step `2.2-review`', (self.work / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual(len(self.calls('restore')), 2)
        first, second = self.calls('restore')
        errors = (self.work / 'sessions' / first['folder'] / 'errors.txt').read_text(encoding='utf-8')
        for told in ('Small.Helper: Small.open_nine.first has an unfinished proof (`sorry`). It has no separate record.',
                     'Small.Helper: Small.helper_zero.first has an unfinished proof (`sorry`). It has no separate record.'):
            self.assertEqual(errors.count(told), 1)
            self.assertIn(told, second['prompt'])
        library = self.work / 'lib' / '1-taken'
        self.assertEqual((library / 'lean' / 'Small' / 'Helper.lean').read_text(encoding='utf-8'), without)
        record = read_json(library / 'taken.json')
        self.assertIn('Small.open_nine', record['removed'])
        self.assertIn('Small.helper_zero', record['kept'])
        decisions = self.decisions()
        self.assertIn('The reduced library compiled but retained unfinished proofs outside its public declarations.',
                      decisions)
        self.assertIn('    private theorem open_nine.first : oddSum 0 = 0 := by', decisions)
        self.assertIn('    private theorem helper_zero.first : oddSum 0 = 0 := by', decisions)


if __name__ == '__main__':
    unittest.main()
