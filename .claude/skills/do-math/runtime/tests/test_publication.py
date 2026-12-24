"""The publication path of the runner through real builds, and the transport checks of check.py.

For Lean changes the runner applies a reviewed candidate to a copy of the canon and builds it through
the broker. It checks changes before installing them (design record, section 10). The
tests publish small real candidates and then read the canon, the event and the Git history. A
candidate that cannot be published is followed to the peer that receives it: a replacement peer where
Lean or the check of what it changed refuses it, and a peer that reconciles it where the canon changed
under it since it was prepared (test_reconciliation.py has the partial publications).
"""
import functools
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import unittest
from unittest.mock import patch
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import knowledge
import lean_broker
import runner as runtime
from canon import Canon, declaration_text, parse_approach, tree_hash
from canon_tool import build_candidate, verify, view
from check import Invalid, carried_by, change_check, check_report, check_session, retirement_check
from coordination import board
from knowledge import replay
from runtime_support import git, read_json, write_json
from search import history_units
from support import (ENTRY_REVIEW, InstanceCase, PASS, ROOT, ROOT_UNNAMED, SUM_ZERO, comprehensive, finding, module_text,
                     record_text, session_record, template, theorem)

DOC = '/-- The sum of the first `n` odd numbers is the square of `n`. -/\n'
STATEMENT = 'theorem root (n : Nat) : oddSum n = n * n := by\n'
ORIGINAL = DOC + STATEMENT + '  sorry'
# An informal proof names in Lean what it rests on and ends in sorry.
INFORMAL = DOC + STATEMENT + '  have step := oddSum_succ\n  sorry'
FORMAL = DOC + STATEMENT + '  induction n with\n  | zero => rfl\n  | succ k ih => rw [oddSum_succ, ih]; omega'
SKETCH = DOC + STATEMENT + '  -- induction on n; the step adds 2 * n + 1\n  sorry'
PAIRING = DOC + STATEMENT + '  -- pair the k-th odd number with the gnomon of the k-th square\n  sorry'
STEP = module_text('''/-- Adding the next odd number. -/
theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by
  rfl''')
ZERO = module_text('''/-- The empty sum. -/
theorem oddSum_zero : oddSum 0 = 0 := by
  rfl''')
ROOT_RECORD = record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                          short='odd numbers sum to a square',
                          statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.',
                          proof='By induction on $n$: adding the next odd number $2k + 1$ to $k^2$ gives $(k + 1)^2$.')
STEP_RECORD = record_text('Passing from n to n + 1 adds the odd number 2n + 1 to the sum.', short='next odd number')
ZERO_RECORD = record_text('The sum of no odd numbers is zero.', short='empty sum')
APPROACH = '''---
title: Induction on the number of terms
sessions: sauthor
---
## Idea

Compare the sum for n + 1 with the sum for n.

## Established

Small.oddSum_succ

## Where it stops

The inductive step is stated; the arithmetic identity has not been checked in Lean.
'''
FURTHER = APPROACH.replace('sessions: sauthor', 'sessions: sauthor, slater').replace(
    'The inductive step is stated; the arithmetic identity has not been checked in Lean.',
    'The arithmetic identity is checked by hand for every n; only its Lean form is missing.')
UNDERSTANDING = ('The sum grows by one odd number at a time. What is not understood is why each step '
                 'completes a square. The elements `Small.oddSum` and `Small.root` carry the exact statements.\n')
UNDERSTOOD = ('The sum grows by one odd number at a time, and each odd number is the gnomon that turns '
              'one square into the next. The elements `Small.oddSum` and `Small.root` carry the exact statements.\n')
BIBLIOGRAPHY = '@book{gauss1801,\n  author = {Gauss, C. F.},\n  title = {Disquisitiones Arithmeticae},\n  year = {1801}\n}\n'
HOLD = {'Small.root': {'accepted': False, 'reason': 'Correct; the inductive step can be made shorter.'}}
# The declaration of a producer that described its work on the root.
ROOT_WORK = {'work': {'objective': 'Prove the root.', 'investigation': 'An induction on n.', 'elements': ['Small.root'],
                      'at': 1}, 'at': 1}
# The statements of TransportCheckTests.settled_canon, in the order of their module: the Lean statement
# and the description of each.
SETTLED = {'low': (': oddSum 1 = 1', 'The first odd number is one.'),
           'open3': (': oddSum 3 = 9', 'The first three odd numbers sum to nine.'),
           'heldS': (': oddSum 5 = 25', 'The first five odd numbers sum to twenty-five.'),
           'pair': (': oddSum 2 = 4', 'The first two odd numbers sum to four.'),
           'base': (SUM_ZERO, 'The empty sum is zero.'),
           'twin': (': oddSum 4 = 16', 'The first four odd numbers sum to sixteen.')}
TWIN_ALT = 'The first four odd numbers sum to sixteen, by another argument.'
# A statement from which `oddSum 2 = 4` follows in one line, as the case n = 0.
SHARP = ('(n : Nat) : oddSum (n + 2) = (n + 2) * (n + 2)',
         'The sum of the first n + 2 odd numbers is the square of n + 2.')


def settled_text(name, uses=(), proof='rfl'):
    """The declaration of one of SETTLED with a proof: complete in Lean, unless the proof given is sorry."""
    statement, description = SETTLED[name]
    return theorem(name, statement, uses, proof, doc=description)


def sharp_module():
    return module_text(theorem('sharp', SHARP[0], doc=SHARP[1]))


def sharp_record():
    return record_text(SHARP[1], weight='unit', proof='By induction on $n$, adding $2n + 5$ to $(n + 2)^2$.')


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


class PublicationCase(InstanceCase):
    def canon(self):
        return Canon(self.instance)

    def canon_bytes(self):
        root = self.instance / 'canon'
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}

    def events(self):
        return sorted((read_json(p) for p in (self.instance / 'knowledge/events').glob('*.json')),
                      key=lambda event: event['sequence'])

    def leftovers(self):
        """Folders the runner uses while a publication is underway; none remains once it has ended."""
        return sorted(p.name for pattern in ('stage-*', 'event-*')
                      for p in (self.instance / 'runner').glob(pattern))

    def root_source(self):
        return (self.canon().lean / 'Small/Root.lean').read_text(encoding='utf-8')

    def root_declaration(self):
        return declaration_text(self.root_source(), self.canon().load_index()['entries']['Small.root']['span'])

    def induction(self, extras=False, records=None, **options):
        """The candidate most tests publish: a new module with the inductive step, an informal proof of the
        root that names it and so needs the module imported, the two records, and the approach taken."""
        folder = self.candidate(modules={'Small/Step.lean': STEP}, replace={'Small.root': INFORMAL},
                                imports={'Small.root': ['Small.Step']},
                                records=records or {'Small/root.md': ROOT_RECORD, 'Small/oddSum_succ.md': STEP_RECORD},
                                approaches={'Small/root/induction.md': APPROACH}, prepare=not extras, **options)
        if extras:
            write(folder / 'evidence/Small/root/squares.csv', 'n,sum\n1,1\n2,4\n3,9\n')
            write(folder / 'bibliography.bib', BIBLIOGRAPHY)
            self.prepare(folder)
        return folder

    def review_job(self, engine, folder):
        return next(job for job in engine.state['jobs'].values()
                    if job['role'] == 'review' and job['task'].get('candidate') == str(folder))

    def replacement_peer(self, engine, folder):
        """The task of the one peer that waits in the pipeline of a candidate whose review was cancelled."""
        job = self.review_job(engine, folder)
        self.assertEqual(job['status'], 'cancelled')
        [peer] = [j for j in engine.state['jobs'].values()
                  if j['role'] == 'peer' and j['pipeline'] == job['pipeline'] and j['status'] == 'pending']
        return peer['task']

    def assert_sent_to_a_replacement_peer(self, engine, folder, reason, canon_before, events_before):
        """The candidate was not published: the canon is as it was, and a new peer receives the original
        work, the earlier peer's work and the reason (design record, section 10.4)."""
        job = self.review_job(engine, folder)
        pipeline = engine.state['pipelines'][job['pipeline']]
        self.assertEqual((job['status'], pipeline['stage'], pipeline['record']), ('cancelled', 'peer', None))
        review = engine.state['sessions'][pipeline['review']]
        self.assertEqual((review['status'], review['record']), ('failed', None))
        task = self.replacement_peer(engine, folder)
        self.assertIn('could not be published on the current canon', task['previous_error'])
        self.assertIn(reason, task['previous_error'])
        self.assertEqual(task['source'], job['task']['source'])
        self.assertEqual(task['previous_partial_sessions'], [job['task']['peer']])
        # The review had completed its assessment, and the new peer is given it.
        self.assertEqual(task['previous_review'], str(engine.session_dir(pipeline['review'])))
        self.assertEqual(pipeline['previous_peers'], [Path(job['task']['peer']).name])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(engine.state['publish_queue'], [])
        self.assertEqual(self.canon_bytes(), canon_before)
        self.assertEqual([event['id'] for event in self.events()], events_before)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'canon'), '')

    def reconciliation(self, engine, folder):
        """What the one pipeline that reconciles a candidate was given (Runner.queue_reconciliation): the
        conflicts.json of its material, after checking that the candidate's own pipeline ended with its review."""
        job = self.review_job(engine, folder)
        parent = engine.state['pipelines'][job['pipeline']]
        self.assertEqual((job['status'], parent['stage']), ('done', 'done'))
        self.assertEqual(engine.state['sessions'][parent['review']]['status'], 'integrated')
        [pipeline] = [p for p in engine.state['pipelines'].values() if (p.get('submission') or {}).get('task') == parent['id']]
        self.assertEqual((pipeline['submission']['role'], engine.state['jobs'][pipeline['id'] + ':peer']['status']),
                         ('reconciliation', 'pending'))
        return read_json(engine.session_dir(pipeline['producer']) / 'output/reconciliation/conflicts.json')

    def assert_sent_to_reconciliation(self, engine, folder, reason, canon_before, events_before):
        """Nothing of the candidate was published, since nothing of it stood apart from what conflicts with a
        publication made since it was prepared: the canon is as it was, and one peer is given the whole candidate
        with the review and the versions that conflict (Runner.reconcile). Returns the conflicts.json given."""
        material = self.reconciliation(engine, folder)
        self.assertEqual((material['whole'], material['change']), (True, None))
        self.assertIn(reason, ' '.join(conflict['reason'] for conflict in material['conflicts']))
        self.assertIsNone(self.review_job(engine, folder).get('record'))
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(engine.state['publish_queue'], [])
        self.assertEqual(self.canon_bytes(), canon_before)
        self.assertEqual([event['id'] for event in self.events()], events_before)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'canon'), '')
        return material

    def session(self, engine, sid, role, job, task, pipeline, **extra):
        """A session folder as its CLI left it, and the session's entry in the runner's state."""
        folder = engine.session_dir(sid)
        for name in ('output', 'work', 'inbox'):
            (folder / name).mkdir(parents=True, exist_ok=True)
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': role,
                                           'pipeline': pipeline, 'task': task, 'user_inputs': []})
        (folder / 'cli.stdout.jsonl').write_text('', encoding='utf-8')
        (folder / 'cli.stderr.log').write_text('', encoding='utf-8')
        engine.state['sessions'][sid] = session_record(sid, role, job, **{'started_at': 1, 'exit_code': 0, **extra})
        return folder

    def held_sketch(self):
        """The root with a first proof, correct and held back, in place of the test's instance: published
        through the real path once for the test process (InstanceCase.scenario). Returns the change."""
        def build():
            first = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
            self.publish(first, self.verdicts(first, **HOLD))

        self.scenario('held sketch', build)
        [event] = self.events()
        return event['id']


class PublicationTests(PublicationCase):
    def test_a_publication_adds_modules_replaces_a_proof_in_place_and_regenerates_what_is_derived(self):
        before = self.canon().load_index()['entries']['Small.root']
        folder = self.induction(extras=True)
        flushed, renamed, staged = set(), [], []
        fsync, rename, build = os.fsync, runtime.rename_directory, runtime.start_build

        def flush(descriptor):
            flushed.add(os.fstat(descriptor).st_ino)
            return fsync(descriptor)

        def sent(folder):
            """Each file under a folder by its name, with whether its content was sent to the disk."""
            found = []
            for path in sorted(Path(folder).rglob('*')):
                if path.is_file():
                    with path.open('rb') as stream:
                        found.append((path.name, os.fstat(stream.fileno()).st_ino in flushed))
            return found

        def rename_noting_the_files(source, destination):
            if Path(destination).parent.name == 'changes':
                renamed.extend(sent(source))
            return rename(source, destination)

        def build_noting_the_stage(instance, lean_root, *arguments, **options):
            staged.extend(sent(lean_root))
            return build(instance, lean_root, *arguments, **options)

        with patch.object(os, 'fsync', side_effect=flush), \
                patch('runner.rename_directory', side_effect=rename_noting_the_files), \
                patch('runner.start_build', side_effect=build_noting_the_stage):
            cid, engine = self.publish(folder, self.verdicts(folder, **HOLD))
        with self.subTest('the staged modules are on the disk before their build is started'):
            # The runner saves the build with the stage, and a runner that starts after a loss of power takes the
            # index from the staged files and puts them into the canon. The copy of a module that the change
            # leaves as it is counts as much as the modules the change wrote.
            self.assertEqual(staged, [('Defs.lean', True), ('Root.lean', True), ('Step.lean', True)])
        with self.subTest('the files of the event are on the disk before their folder takes its name'):
            # A runner that finds the folder does not make it again, and every command replays its files. A file that
            # the system still held in memory when the machine lost power would stand there without its content.
            # What reaches the disk is seen at the system call that sends it there.
            self.assertIn(('assessment.json', True), renamed)
            self.assertEqual([name for name, on_disk in renamed if not on_disk], [])
        canon, index = self.canon(), self.canon().load_index()
        with self.subTest('the new module is added as the candidate wrote it'):
            self.assertEqual((canon.lean / 'Small/Step.lean').read_text(encoding='utf-8'), STEP)
            self.assertFalse((canon.lean / 'DoMathExtract.lean').exists())
        with self.subTest('the proof is replaced where it stood, with its imports, and nothing else changes'):
            self.assertEqual(self.root_source(),
                             ROOT.replace('public import Small.Defs\n', 'public import Small.Defs\npublic import Small.Step\n')
                             .replace(ORIGINAL, INFORMAL))
            self.assertEqual(self.root_declaration(), INFORMAL)
        with self.subTest('the structural index is extracted again from the compiled library'):
            self.assertEqual(index['revision'], 1)
            step, root = index['entries']['Small.oddSum_succ'], index['entries']['Small.root']
            self.assertEqual((step['kind'], step['module'], step['file'], step['lean_proof'], step['statement_uses'], step['uses']),
                             ('theorem', 'Small.Step', 'Small/Step.lean', 'complete', ['Small.oddSum'], []))
            self.assertEqual((root['uses'], root['statement_uses'], root['lean_proof']),
                             (['Small.oddSum_succ'], ['Small.oddSum'], 'sorry'))
            # Name and statement stay; only the source of the proof is another.
            self.assertEqual(root['statement_hash'], before['statement_hash'])
            self.assertNotEqual(root['source_sha'], before['source_sha'])
            for module in ('Small.Root', 'Small.Step'):
                source = canon.lean / index['modules'][module]['file']
                self.assertEqual(index['modules'][module]['sha256'], hashlib.sha256(source.read_bytes()).hexdigest())
        with self.subTest('the summary of the records is regenerated'):
            summary = read_json(canon.root / 'records.json')
            self.assertEqual(set(summary), set(index['entries']))
            self.assertEqual((summary['Small.root']['weight'], summary['Small.root']['proof'],
                              summary['Small.root']['approaches']),
                             ('unit', True, ['induction']))
            self.assertEqual((summary['Small.oddSum_succ']['description'], summary['Small.oddSum_succ']['short']),
                             ('Passing from n to n + 1 adds the odd number 2n + 1 to the sum.', 'next odd number'))
        with self.subTest('records are written, and a replaced record leaves its difference in the history'):
            self.assertEqual((canon.records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
            self.assertEqual((canon.records / 'Small/oddSum_succ.md').read_text(encoding='utf-8'), STEP_RECORD)
            left = (canon.history / 'Small/root/000001-record.md').read_text(encoding='utf-8')
            self.assertIn(cid, left)
            self.assertIn('`records/Small/root.md`', left)
            self.assertIn('-## Proof', left)  # the current text has a proof and the replaced one had none
            self.assertFalse((canon.history / 'Small/oddSum_succ').exists())
        with self.subTest('the replaced proof leaves its difference in the history'):
            left = (canon.history / 'Small/root/000001-proof.md').read_text(encoding='utf-8')
            self.assertIn(cid, left)
            self.assertIn('`lean/Small/Root.lean`', left)
            self.assertIn('-  have step := oddSum_succ', left)  # the line the current proof has and the old one had not
            self.assertEqual(sorted(p.name for p in (canon.history / 'Small/root').iterdir()),
                             ['000001-proof.md', '000001-record.md'])
        with self.subTest("the approach entry carries review's commentary on it"):
            text = (canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8')
            self.assertTrue(text.startswith(APPROACH))
            entry = parse_approach(text)
            self.assertEqual(entry['meta']['sessions'], ['sauthor'])
            self.assertEqual(entry['sections']['Review'], f'Change {cid} (revision 1): {ENTRY_REVIEW}')
        with self.subTest('evidence and sources are added'):
            self.assertEqual((canon.evidence / 'Small/root/squares.csv').read_text(encoding='utf-8'), 'n,sum\n1,1\n2,4\n3,9\n')
            self.assertEqual(canon.bibliography.read_text(encoding='utf-8'), BIBLIOGRAPHY)
        with self.subTest('the event and its folder'):
            [event] = self.events()
            job = self.review_job(engine, folder)
            pipeline = engine.state['pipelines'][job['pipeline']]
            self.assertEqual({key: event[key] for key in ('id', 'kind', 'sequence', 'folder', 'session', 'producer_role',
                                                         'pipeline', 'element', 'question')},
                             {'id': cid, 'kind': 'change', 'sequence': 1, 'folder': 'changes/' + cid,
                              'session': pipeline['review'], 'producer_role': 'attempt', 'pipeline': pipeline['id'],
                              'element': None, 'question': None})
            published = self.instance / 'knowledge/changes' / cid
            self.assertEqual(sorted(p.name for p in published.iterdir()),
                             ['applied.json', 'assessment.json', 'change.json', 'feedback.md', 'provenance.json', 'verify.json'])
            self.assertEqual(read_json(published / 'applied.json'),
                             {'added': ['Small.oddSum_succ'], 'replaced': ['Small.root'],
                              'records': ['Small.oddSum_succ', 'Small.root'], 'retired': []})
            self.assertEqual(read_json(published / 'change.json'), read_json(folder / 'change.json'))
            # The assessment confirms the step, which is complete in Lean, so it names the review's own compile.
            compiled = {'formal_check': {'build': read_json(published / 'verify.json')['build']}}
            self.assertEqual(read_json(published / 'assessment.json'), {**self.verdicts(folder, **HOLD), **compiled})
            self.assertEqual(read_json(published / 'provenance.json'),
                             {'producer_session': pipeline['producer'], 'peer_session': pipeline['peer'],
                              'review_session': pipeline['review'], 'pipeline': pipeline['id']})
        with self.subTest('one Git commit holds the canon and the event'):
            self.assertEqual(git(self.instance, 'log', '--format=%s').splitlines(),
                             ['Publish ' + cid, 'Initialize autonomous mathematical research'])
            self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
            # The runner saves that the publication is done once this commit is made. Left to its default, Git does
            # not send to the disk what a commit writes, so the runtime's Git commands ask for it
            # (runtime_support.git). What Git is asked is seen in the configuration such a command runs with.
            self.assertEqual(git(self.instance, 'config', 'core.fsync'), 'all')
            committed = git(self.instance, 'show', '--name-only', '--format=', 'HEAD').splitlines()
            for name in ('canon/lean/Small/Step.lean', 'canon/lean/Small/Root.lean', 'canon/index.json',
                         'canon/records.json', 'canon/records/Small/oddSum_succ.md',
                         'canon/approaches/Small/root/induction.md', 'canon/history/Small/root/000001-record.md',
                         'canon/history/Small/root/000001-proof.md',
                         'knowledge/events/' + cid + '.json', 'knowledge/changes/' + cid + '/applied.json'):
                self.assertIn(name, committed)
        with self.subTest('the research state and the runner state'):
            model = replay(self.instance)
            root = model['elements']['Small.root']
            self.assertEqual((root['standing'], root['verdict']['reason'], root['verdict']['change']),
                             ('held', 'Correct; the inductive step can be made shorter.', cid))
            self.assertEqual(model['elements']['Small.oddSum_succ']['standing'], 'accepted')
            self.assertEqual((model['root_state'], model['remaining'], model['sequence']), ('unresolved', ['Small.root'], 1))
            change = model['changes'][cid]
            self.assertEqual((change['contribution'], change['added'], change['replaced'], change['role']),
                             ('Closed what it took on.', ['Small.oddSum_succ'], ['Small.root'], 'attempt'))
            # The proof is correct and rests on a proved statement, so the root is proved; it stays work that
            # remains, since review seeks a simpler proof, and the line gives review's reason.
            self.assertIn('- `Small.root` — odd numbers sum to a square — proved; a simpler or more explanatory proof is sought: '
                          'Correct; the inductive step can be made shorter. · 1 approach tried',
                          (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8'))
            self.assertEqual(engine.model, model)
            self.assertEqual((job['status'], job['record'], pipeline['stage'], pipeline['record']), ('done', cid, 'done', cid))
            self.assertEqual(engine.state['sessions'][pipeline['review']]['status'], 'integrated')
            self.assertIsNone(engine.state['publication'])
            self.assertFalse(engine.state['complete'])
            self.assertEqual(self.leftovers(), [])

    def test_a_publication_reads_only_the_records_it_put_in_place(self):
        # A canon holds a record for every element, and the summary of the records is gathered at every publication
        # of a candidate. Only a publication writes a record, so the summary in place says what every other record
        # declares: the publication reads the records it wrote and no others, and the summary it leaves is the
        # one that a reading of every record gives.
        folder = self.induction()
        read, names = knowledge.read_record, []

        def noting_the_name(canon, name):
            names.append(name)
            return read(canon, name)

        # The proof of the step is complete in Lean. Its verdict is left undetermined, so that the review owes no
        # compile of its own (InstanceCase.publish): the records the publication reads do not depend on it.
        with patch('knowledge.read_record', side_effect=noting_the_name):
            self.publish(folder, self.verdicts(folder, **HOLD, **{
                'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}}))
        self.assertEqual(sorted(names), ['Small.oddSum_succ', 'Small.root'])
        canon = self.canon()
        self.assertEqual(read_json(canon.root / 'records.json'),
                         knowledge.record_summary(self.instance, canon.load_index()))

    def test_an_accepted_proof_takes_the_place_of_the_old_one_whose_text_goes_to_the_history(self):
        first = self.induction()
        _, engine = self.publish(first, self.verdicts(first, **HOLD))
        canon = self.canon()
        tried = (canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8')
        second = self.candidate(replace={'Small.root': FORMAL})
        assessment = self.verdicts(second)
        assessment['findings'] = [
            finding('The earlier proof left the step implicit.', version=1, invalidates=['Small.root']),
            finding('The proposed proof supplies the step.', status='cleared', version='candidate',
                    validates=['Small.root'])]
        cid, _ = self.publish(second, assessment, engine=engine)
        with self.subTest('the new proof stands under the same name and statement'):
            self.assertEqual(self.root_declaration(), FORMAL)
            self.assertEqual(self.root_source().count('public import Small.Step'), 1)
            self.assertNotIn('sorry', self.root_source())
            model = replay(self.instance)
            root = model['elements']['Small.root']
            self.assertEqual((root['standing'], root['settled'], root['formal'], root['lean_proof']),
                             ('accepted', True, True, 'complete'))
            self.assertEqual((model['root_state'], model['remaining']), ('formal_proved', []))
            self.assertEqual([row['earlier'] for row in model['findings']], [['Small.root'], []])
            self.assertEqual(root['verdict']['later_review'], cid)
            self.assertNotIn(cid + '/withdrawal-0', model['concerns'])
            self.assertTrue(engine.state['complete'])
            # The record was not part of this change, so it stands as the first change wrote it.
            self.assertEqual((canon.records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
            self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json'),
                             {'added': [], 'replaced': ['Small.root'], 'records': [], 'retired': []})
        with self.subTest('the approaches tried on a statement that is settled stay where they were'):
            self.assertEqual((canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'), tried)
            self.assertEqual(read_json(canon.root / 'records.json')['Small.root']['approaches'], ['induction'])
            self.assertEqual(replay(self.instance)['elements']['Small.root']['approaches'], ['induction'])
            self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
        with self.subTest('the replaced proof is kept in the history only'):
            # Design record, sections 4.4 and 10.3 rule 4: what was replaced remains as the element's history,
            # apart from the files of the canon that a traversal reads.
            kept = [p for p in (canon.history / 'Small/root').rglob('*') if p.is_file()
                    and 'have step := oddSum_succ' in p.read_text(encoding='utf-8')]
            self.assertTrue(kept, 'the history of Small.root does not hold the proof that was replaced')
            self.assertFalse([p for p in canon.lean.rglob('*.lean') if 'have step' in p.read_text(encoding='utf-8')])

    def test_a_settled_statement_is_derived_from_a_statement_that_supersedes_it_once_that_one_is_settled(self):
        # A supersession made in two changes (design record, sections 5 and 10.3): the settled statement S keeps
        # its proof while the better statement S' is published and settled, and a later candidate puts the
        # one-line derivation of S from S' in the place of the old proof. One candidate can bring both as well,
        # where S' comes with a proof that review accepts (TransportCheckTests).
        description = SETTLED['pair'][1]
        old = theorem('pair', SETTLED['pair'][0], doc=description)
        first = self.candidate(modules={'Small/Pair.lean': module_text(old)},
                               records={'Small/pair.md': record_text(description, weight='unit',
                                                                     proof='One plus three is four.')})
        _, engine = self.publish(first)
        second = self.candidate(modules={'Small/Sharp.lean': sharp_module()}, records={'Small/sharp.md': sharp_record()})
        self.publish(second, engine=engine)
        elements = replay(self.instance)['elements']
        self.assertEqual([(elements[n]['standing'], elements[n]['settled']) for n in ('Small.pair', 'Small.sharp')],
                         [('accepted', True), ('accepted', True)])
        derivation = theorem('pair', SETTLED['pair'][0], proof='simpa using sharp 0', doc=description)
        third = self.candidate(replace={'Small.pair': derivation}, imports={'Small.pair': ['Small.Sharp']},
                               records={'Small/pair.md': record_text(description, weight='unit',
                                                                     proof='The case $n = 0$ of `Small.sharp`.')})
        # The peer's check carries the derivation, since the statement stays settled under it.
        change_check(third, replay(self.instance), 'speer')
        cid, _ = self.publish(third, engine=engine)
        canon, index = self.canon(), self.canon().load_index()
        with self.subTest('the statement stays settled, under a proof that names the statement superseding it'):
            pair = replay(self.instance)['elements']['Small.pair']
            self.assertEqual((pair['standing'], pair['settled'], pair['statement_settled'], pair['lean_proof'], pair['uses']),
                             ('accepted', True, True, 'complete', ['Small.sharp']))
            source = (canon.lean / 'Small/Pair.lean').read_text(encoding='utf-8')
            self.assertEqual(declaration_text(source, index['entries']['Small.pair']['span']), derivation)
            self.assertIn('public import Small.Sharp\n', source)
            self.assertNotIn('sorry', source)
            self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json'),
                             {'added': [], 'replaced': ['Small.pair'], 'records': ['Small.pair'], 'retired': []})
        with self.subTest('the old proof goes to the history'):
            path = canon.history / 'Small/pair' / f"{index['revision']:06d}-proof.md"
            self.assertTrue(path.is_file(), sorted(p.name for p in (canon.history / 'Small/pair').iterdir()))
            left = path.read_text(encoding='utf-8')
            self.assertIn(cid, left)
            self.assertIn('`lean/Small/Pair.lean`', left)
            # The difference turns the current text into the replaced one: every line of the old declaration
            # stands on the replaced side, and the derivation's line is the one the old proof had not.
            lines = left.splitlines()
            for line in old.splitlines():
                self.assertTrue(' ' + line in lines or '+' + line in lines, line)
            self.assertIn('+  sorry', lines)
            self.assertIn('-  simpa using sharp 0', lines)

    def test_a_replacement_that_changes_the_statement_is_refused_when_prepared_and_again_at_publication(self):
        changed = DOC + 'theorem root (n : Nat) : oddSum n = n * n + 0 := by\n  sorry'
        folder = self.candidate(replace={'Small.root': changed}, prepare=False)
        receipt = self.prepare(folder, expect_ok=False)
        self.assertFalse(receipt['ok'])
        # The refusal carries what the index holds of the declaration before and after the change.
        error, = receipt['errors']
        self.assertRegex(error, r'^Small\.root \(theorem\): the text of the declaration is changed, and its statement '
                                r'hash is \S+ in the canon and \S+ with this change\. It stands in Small\.Root\. The '
                                r'hash that leaves binder names out \(match_hash\) differs as well\. Statement as '
                                r'printed in the canon: `Small\.root \(n : Nat\) : oddSum n = n \* n`\. Statement as '
                                r'printed with this change: `Small\.root \(n : Nat\) : oddSum n = n \* n \+ 0`\. '
                                r'A declaration keeps its statement under its name, binder names included')
        self.assertEqual(receipt['statement_reports'], [])
        # The runner makes the same check itself and does not rely on the receipt a session left.
        write_json(folder / 'prepared.json', {**receipt, 'ok': True, 'errors': []})
        before = self.canon_bytes()
        record, engine = self.publish(folder, expect=False)
        self.assertIsNone(record)
        self.assert_sent_to_a_replacement_peer(
            engine, folder, 'Small.root (theorem): the text of the declaration is changed, and its statement hash is',
            before, [])
        self.assertEqual(self.root_declaration(), ORIGINAL)

    def test_a_statement_report_goes_through_the_publication_only_where_the_receipt_or_the_review_holds_it(self):
        # The stand-in compiler gives a peer's candidate no such report, so the check is made to give one: a
        # publication made after the candidate was prepared changed how Lean reads a declaration the candidate
        # leaves as it is. With no matching report, the candidate goes back with what the report says.
        report = {'declaration': 'Small.oddSum', 'kind': 'def', 'module_before': 'Small.Defs',
                  'module_after': 'Small.Defs', 'source_text': 'unchanged',
                  'statement_before': 'Small.oddSum : Nat → Nat', 'statement_after': 'Small.oddSum : Nat → Nat',
                  'statement_hash_before': 'hash-in-the-canon', 'statement_hash_after': 'hash-with-the-change',
                  'match_hash': 'not recorded: the index keeps this hash for theorems only'}
        check = runtime.check_applied

        def reporting(*args, **kwargs):
            checked = check(*args, **kwargs)
            checked['statement_reports'].append(report)
            return checked

        folder = self.note_candidate('The sum is defined by recursion.')
        self.assertEqual(read_json(folder / 'prepared.json')['statement_reports'], [])
        before = self.canon_bytes()
        with patch('runner.check_applied', side_effect=reporting):
            record, engine = self.publish(folder, expect=False)
        self.assertIsNone(record)
        self.assert_sent_to_a_replacement_peer(
            engine, folder, 'The check at the publication reports a changed statement hash. The runner found no '
            'match for this declaration and new hash in prepared.json or the last completed verify result for this candidate. '
            'Small.oddSum (def): the text of the declaration is '
            'unchanged, and its statement hash is hash-in-the-canon in the canon and hash-with-the-change with this '
            'change. It stands in Small.Defs. The hash that leaves binder names out (match_hash) is not recorded: '
            'the index keeps this hash for theorems only. Lean prints the statement the same way in both: '
            '`Small.oddSum : Nat → Nat`.', before, [])
        earlier = {**report, 'statement_hash_after': 'an earlier hash'}
        drain = self.drain

        def published(receipt=None, verified=None):
            """Whether a candidate is published whose receipt holds the reports `receipt` and whose review left,
            as the result of its `verify`, the content `verified` (the receipt with those keys in place of its own);
            None for a review that ran no `verify`."""
            candidate = self.note_candidate('The sum is defined by recursion on n.')
            prepared = {**read_json(candidate / 'prepared.json'), 'statement_reports': receipt or []}
            write_json(candidate / 'prepared.json', prepared)

            def reviewed(engine):
                # The review's session exists once its work is queued (InstanceCase.publish).
                if verified is not None:
                    folder = engine.session_dir(engine.state['publish_queue'][-1]['session']) / 'work/verify'
                    folder.mkdir(parents=True)
                    write_json(folder / 'outcome.json', {**prepared, **verified})
                return drain(engine)

            with patch('runner.check_applied', side_effect=reporting), patch.object(self, 'drain', side_effect=reviewed):
                record, _ = self.publish(candidate, expect=False)
            return record is not None

        # The same report with another hash after the change is another report.
        self.assertFalse(published(receipt=[earlier]))
        self.assertFalse(published(verified={'statement_reports': [earlier]}))
        # A result of `verify` that is of other files than the receipt counts for nothing, and neither does one
        # that holds no such report.
        self.assertFalse(published(verified={'statement_reports': [report], 'tree': 'the hash of other files'}))
        self.assertFalse(published(verified={'statement_reports': []}))
        # The declaration and new hash match in either result.
        self.assertTrue(published(verified={'statement_reports': [report]}))
        self.assertTrue(published(receipt=[report]))

    def test_a_refused_candidate_is_not_installed_when_the_runner_ended_while_its_stage_was_being_removed(self):
        # The check refused a candidate that changes the statement of the root, and the runner ended while it
        # removed the candidate's stage: the staged index and one module were gone. The state it had saved holds
        # no publication, so the runner that follows takes nothing from what is left of the stage, and the
        # review's session, left as running, is collected again.
        changed = DOC + 'theorem root (n : Nat) : oddSum n = n * n + 0 := by\n  sorry'
        folder = self.candidate(replace={'Small.root': changed}, prepare=False)
        receipt = self.prepare(folder, expect_ok=False)
        write_json(folder / 'prepared.json', {**receipt, 'ok': True, 'errors': []})
        before = self.canon_bytes()

        def partly(stage):
            (stage / 'index.json').unlink()
            (stage / 'lean/Small/Defs.lean').unlink()
            raise RuntimeError('simulated end of the runner')

        engine = runtime.Runner(self.instance, self.skill)
        with patch('runner.remove_tree', side_effect=partly), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.publish(folder, engine=engine, expect=False)
        saved = read_json(self.instance / 'runner/state.json')
        self.assertIsNone(saved['publication'])
        sid = self.review_job(engine, folder)['session']
        self.assertEqual(saved['sessions'][sid]['status'], 'running')
        review = engine.session_dir(sid)
        (review / 'GO').touch()
        write_json(review / 'exit.json', {'exit_code': 0})
        recovered = runtime.Runner(self.instance, self.skill)
        recovered.publish()
        self.assertIsNone(recovered.state['publication'])
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(self.events(), [])
        recovered.collect()
        self.drain(recovered)
        replacement = self.replacement_peer(recovered, folder)
        self.assertIn('Small.root (theorem): the text of the declaration is changed', replacement['previous_error'])
        self.assertEqual(replacement['previous_review'], str(review))
        self.assertEqual(recovered.state['sessions'][sid]['status'], 'failed')
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(self.events(), [])

    def test_a_replacement_that_review_declined_leaves_declaration_and_record_while_the_rest_is_published(self):
        # The root has a proof already, correct and held back; review is asked whether a new one takes its place.
        held, engine = self.held_sketch(), runtime.Runner(self.instance, self.skill)
        # The new evidence is filed separately, so either verdict preserves the old proof’s data.
        write(self.canon().evidence / 'Small/root/earlier.csv', 'n,sum\n1,1\n')
        before = self.canon_bytes()
        folder = self.induction(extras=True,
                                records={'Small/root.md': ROOT_RECORD.replace('By induction on $n$', 'By induction on $n$ again'),
                                         'Small/oddSum_succ.md': STEP_RECORD})
        declined = {'Small.root': {'correct': 'not_confirmed', 'accepted': False, 'replaces': False,
                                   'reason': 'The inductive step is asserted and not derived.'}}
        cid, _ = self.publish(folder, self.verdicts(folder, **declined), engine=engine)
        after, canon = self.canon_bytes(), self.canon()
        # The candidate carries its own approach entry for the statement, so no entry is made from the declined proof.
        self.assertEqual(sorted(p.name for p in (canon.approaches / 'Small/root').iterdir()), ['induction.md'])
        for name in sorted(name for name in before if name.startswith(('lean/', 'records/', 'history/', 'evidence/'))):
            with self.subTest(unchanged=name):
                self.assertEqual(after[name], before[name])
        self.assertEqual(self.root_declaration(), SKETCH)
        self.assertEqual(sorted(name for name in after if name.startswith('history/')),
                         sorted(name for name in before if name.startswith('history/')))
        # The rest of the candidate is published: the new element with its record and verdict, and the
        # attempt stays recorded among the approaches tried, with review's assessment.
        self.assertEqual((canon.lean / 'Small/Step.lean').read_text(encoding='utf-8'), STEP)
        self.assertEqual((canon.records / 'Small/oddSum_succ.md').read_text(encoding='utf-8'), STEP_RECORD)
        entry = parse_approach((canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'))
        self.assertIn(cid, entry['sections']['Review'])
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json'),
                         {'added': ['Small.oddSum_succ'], 'replaced': [], 'records': ['Small.oddSum_succ'], 'retired': []})
        # The proof the canon has keeps the verdict of the change that put it there.
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['standing'], root['verdict']['change'], root['verdict']['reason'], root['uses'], root['approaches']),
                         ('held', held, 'Correct; the inductive step can be made shorter.', [], ['induction']))
        self.assertEqual(model['elements']['Small.oddSum_succ']['standing'], 'accepted')
        self.assertEqual(model['changes'][cid]['replaced'], [])

    def test_a_declined_proof_without_an_approach_entry_is_kept_among_the_approaches_tried(self):
        held, engine = self.held_sketch(), runtime.Runner(self.instance, self.skill)
        before = self.canon_bytes()
        offered = 'Pair the k-th odd number with the gnomon of the k-th square, and add the gnomons.'
        folder = self.candidate(
            replace={'Small.root': PAIRING}, title='Pairing odd numbers with gnomons',
            records={'Small/root.md': ROOT_RECORD.replace(
                'By induction on $n$: adding the next odd number $2k + 1$ to $k^2$ gives $(k + 1)^2$.', offered)})
        # A reason with a heading of its own, as a review may write one. Put into the entry as it stands, the line
        # `## What is missing` would open a section that an approach entry does not have, and the entry would be
        # read in no view and in no search (canon.read_approaches). The runner quotes the entire reason.
        reason = 'The pairing is described and not carried out.\n\n## What is missing\n\nThe sum of the gnomons.'
        declined = {'Small.root': {'correct': 'not_confirmed', 'accepted': False, 'replaces': False, 'reason': reason}}
        cid, _ = self.publish(folder, self.verdicts(folder, **declined), engine=engine)
        after, canon = self.canon_bytes(), self.canon()
        # The declaration and its record stay as the canon had them.
        kept = sorted(name for name in before if name.startswith(('lean/', 'records/', 'history/')))
        self.assertEqual(sorted(name for name in after if name.startswith(('lean/', 'records/', 'history/'))), kept)
        for name in kept:
            with self.subTest(unchanged=name):
                self.assertEqual(after[name], before[name])
        self.assertEqual(self.root_declaration(), SKETCH)
        # The declined proof stays among the approaches tried on the statement, made from what the candidate
        # said of itself, the proof it offered and review's reason, each as it stands.
        self.assertEqual(sorted(name for name in after if name.startswith('approaches/')),
                         [f'approaches/Small/root/declined-{cid}.md'])
        entry = parse_approach((canon.approaches / f'Small/root/declined-{cid}.md').read_text(encoding='utf-8'))
        pipeline = engine.state['pipelines'][self.review_job(engine, folder)['pipeline']]
        self.assertEqual((entry['meta']['title'], entry['meta']['sessions']),
                         (f'Replacement declined in change {cid}', [pipeline['producer'], pipeline['peer']]))
        idea = entry['sections']['Idea']
        for text in ('Pairing odd numbers with gnomons', 'A precise contribution with its limitations.', offered,
                     'replace/0.lean', f"sessions/{pipeline['review']}/input.json"):
            self.assertIn(text, idea)
        task = read_json(engine.session_dir(pipeline['review']) / 'input.json')['task']
        self.assertEqual((Path(task['candidate']) / 'replace/0.lean').read_text(encoding='utf-8'), PAIRING)
        self.assertNotIn('Established', entry['sections'])
        stops = entry['sections']['Where it stops']
        self.assertIn('> ## What is missing', stops)
        self.assertIn('> The sum of the gnomons.', stops)
        self.assertIn(f'log {cid}', stops)
        # Review wrote no commentary on an entry the candidate did not carry, and its assessment of the change as a
        # whole stays with the change.
        self.assertNotIn('Review', entry['sections'])
        self.assertIn(f'canon/approaches/Small/root/declined-{cid}.md',
                      git(self.instance, 'show', '--name-only', '--format=', 'HEAD').splitlines())
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
        # The proof the canon has keeps the verdict of the change that put it there.
        model = replay(self.instance)
        root = model['elements']['Small.root']
        self.assertEqual((root['standing'], root['verdict']['change'], root['approaches']), ('held', held, [f'declined-{cid}']))
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json'),
                         {'added': [], 'replaced': [], 'records': [], 'retired': []})
        self.assertIn('· 1 approach tried', (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8'))

    def test_a_declined_written_proof_whose_replacement_named_no_file_is_kept_with_what_it_proposed(self):
        # The replacement named no file: it kept the Lean declaration, and here it offered a written proof. The
        # entry made from the declined proof says that it kept the declaration where it would otherwise name the
        # file of the proposed declaration, and gives the proof from the record.
        self.held_sketch()
        engine = runtime.Runner(self.instance, self.skill)
        offered = 'Pair the k-th odd number with the gnomon of the k-th square, and add the gnomons.'
        folder = self.candidate(
            replace={'Small.root': None}, title='Pairing odd numbers with gnomons',
            records={'Small/root.md': ROOT_RECORD.replace(
                'By induction on $n$: adding the next odd number $2k + 1$ to $k^2$ gives $(k + 1)^2$.', offered)})
        declined = {'Small.root': {'correct': 'not_confirmed', 'accepted': False, 'replaces': False,
                                   'reason': 'The pairing is described and not carried out.'}}
        cid, _ = self.publish(folder, self.verdicts(folder, **declined), engine=engine)
        self.assertEqual(self.root_declaration(), SKETCH)
        entry = parse_approach((self.canon().approaches / f'Small/root/declined-{cid}.md').read_text(encoding='utf-8'))
        idea = entry['sections']['Idea']
        self.assertIn('The proposal named no Lean file for `Small.root` and so kept the Lean declaration as the '
                      'canon had it.', idea)
        self.assertIn(offered, idea)
        self.assertNotIn('To read the proposed Lean declaration', idea)

    def test_approaches_brought_to_a_settled_statement_stay_with_it(self):
        # The canon keeps the approaches tried on a statement whether or not it is settled: what an approach found
        # can bear on other work. A publication can bring one to a statement that is already settled without
        # adding or replacing its proof: an entry of its own, or the entry made for a replacement review declined.
        # The proof here names no statement, so the root is settled as soon as the proof is accepted.
        first = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        _, engine = self.publish(first)
        root = replay(self.instance)['elements']['Small.root']
        self.assertEqual((root['standing'], root['settled']), ('accepted', True))
        self.publish(self.candidate(approaches={'Small/root/induction.md': APPROACH}), engine=engine)
        folder = self.candidate(replace={'Small.root': PAIRING}, records={'Small/root.md': ROOT_RECORD})
        declined = {'Small.root': {'correct': 'not_confirmed', 'accepted': False, 'replaces': False,
                                   'reason': 'The pairing is described and not carried out.'}}
        cid, _ = self.publish(folder, self.verdicts(folder, **declined), engine=engine)
        canon = self.canon()
        kept = [f'declined-{cid}', 'induction']
        self.assertEqual(sorted(p.stem for p in (canon.approaches / 'Small/root').iterdir()), kept)
        self.assertEqual([p for p in canon.history.rglob('*.md') if 'approach' in p.name], [])
        self.assertEqual(replay(self.instance)['elements']['Small.root']['approaches'], kept)
        self.assertEqual(read_json(canon.root / 'records.json')['Small.root']['approaches'], kept)
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')

    def test_approaches_stay_with_a_statement_derived_from_an_open_one_when_it_is_settled(self):
        # The root is derived from a statement that has no proof. Review accepts the derivation, which is a proof
        # of the root and is not settled, so the root stays open and keeps the approaches tried on it: the one
        # the change brought and one that a later change brings. The publication that proves the open statement
        # settles the root without touching it, and the entries stay where they are, unchanged.
        step = ('/-- Adding the next odd number. -/\n'
                'theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by\n  ')
        first = self.candidate(modules={'Small/Step.lean': module_text(step + 'sorry')},
                               replace={'Small.root': INFORMAL}, imports={'Small.root': ['Small.Step']},
                               records={'Small/root.md': ROOT_RECORD, 'Small/oddSum_succ.md': STEP_RECORD},
                               approaches={'Small/root/induction.md': APPROACH})
        _, engine = self.publish(first)
        canon = self.canon()

        def tried():
            """The standing of the root's proof and whether it is settled, and the approach entries of the root:
            the files of its folder in the canon, the summary of the records and the research state."""
            root = replay(self.instance)['elements']['Small.root']
            folder = canon.approaches / 'Small/root'
            return ((root['standing'], root['settled']),
                    sorted(p.name for p in folder.iterdir()) if folder.exists() else [],
                    read_json(canon.root / 'records.json')['Small.root']['approaches'], root['approaches'])

        self.assertEqual(replay(self.instance)['elements']['Small.oddSum_succ']['standing'], 'no_proof')
        self.assertEqual(tried(), (('accepted', False), ['induction.md'], ['induction'], ['induction']))
        pairing = APPROACH.replace('Induction on the number of terms', 'Pairing each odd number with a gnomon')
        self.publish(self.candidate(approaches={'Small/root/pairing.md': pairing}), engine=engine)
        both = (['induction.md', 'pairing.md'], ['induction', 'pairing'], ['induction', 'pairing'])
        self.assertEqual(tried(), (('accepted', False), *both))
        kept = {p.name: p.read_text(encoding='utf-8') for p in (canon.approaches / 'Small/root').iterdir()}
        self.publish(self.candidate(replace={'Small.oddSum_succ': step + 'rfl'}), engine=engine)
        self.assertEqual(tried(), (('accepted', True), *both))
        self.assertEqual({p.name: p.read_text(encoding='utf-8') for p in (canon.approaches / 'Small/root').iterdir()},
                         kept)
        self.assertEqual(list(canon.history.rglob('*approach*')), [])

    def test_a_replacement_of_a_proof_that_another_publication_replaced_goes_to_reconciliation(self):
        # Two sessions hold parts of the root, and each replaces the proof it saw (design record, 10.3 rule 2).
        first = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        second = self.candidate(replace={'Small.root': PAIRING}, records={'Small/root.md': ROOT_RECORD})
        self.assertEqual(read_json(first / 'prepared.json')['bases'], read_json(second / 'prepared.json')['bases'])
        cid, engine = self.publish(first)
        before = self.canon_bytes()
        with patch('runner.start_build', wraps=runtime.start_build) as started:
            record, _ = self.publish(second, engine=engine, expect=False)
        # The runner finds this as it applies the candidate, before any build.
        started.assert_not_called()
        self.assertIsNone(record)
        self.assert_sent_to_reconciliation(engine, second, 'the proof of Small.root was replaced by another publication',
                                           before, [cid])
        self.assertEqual(self.root_declaration(), SKETCH)

    def test_an_explanation_and_a_new_written_proof_require_different_preparation(self):
        import canon_tool
        self.publish(self.candidate(replace={'Small.root': ORIGINAL}, records={'Small/root.md': ROOT_RECORD}))
        explained = ROOT_RECORD + '\n## Explanation\n\nThe induction starts with the empty sum.\n'
        corrected = ROOT_RECORD.replace('By induction', 'Starting with the empty sum, proceed by induction')
        # A new written proof is a replacement, with the Lean declaration copied out of the canon or, where the
        # replacement names no file, left as the canon has it. The two candidates have the same receipt but for
        # the identity of their files and the build.
        receipts = []
        for record, replace, ok, builds in ((explained, {}, True, 0), (corrected, {}, False, 0),
                                             (corrected, {'Small.root': ORIGINAL}, True, 1),
                                             (corrected, {'Small.root': None}, True, 1)):
            with self.subTest(record=record, replace=replace):
                folder = self.candidate(records={'Small/root.md': record}, replace=replace, prepare=False)
                with patch('canon_tool.start_build', wraps=canon_tool.start_build) as started:
                    receipt = self.prepare(folder, expect_ok=ok)
                self.assertEqual(started.call_count, builds)
                self.assertIs(receipt['ok'], ok)
                if not ok:
                    self.assertIn('Small.root: the record changes the written proof, "proves" or "refutes" of an '
                                  'element whose proof the candidate does not replace. List the declaration in '
                                  '"replace". Where the Lean declaration stays as the canon has it, leave "file" '
                                  'out of that entry.', receipt['errors'][0])
                elif builds:
                    self.assertEqual(receipt['replaced'], ['Small.root'])
                    receipts.append({key: value for key, value in receipt.items() if key not in ('tree', 'build')})
                else:
                    self.assertIsNone(receipt['build'])
        self.assertEqual(receipts[0], receipts[1])
        # Published, the candidate without a file leaves the declaration as it was and brings the new written proof.
        self.publish(folder)
        self.assertEqual(self.root_declaration(), ORIGINAL)
        self.assertIn('Starting with the empty sum, proceed by induction',
                      (self.canon().records / 'Small/root.md').read_text(encoding='utf-8'))

    def test_a_replacement_of_a_written_proof_that_another_publication_replaced_goes_to_reconciliation(self):
        # The first candidate gives the root a written proof and leaves the Lean text of its declaration as it
        # is, as a proof that names no statement of the canon does. That text then does not show that the proof
        # was replaced. The record does, and the receipt of the second candidate holds what the record said.
        first = self.candidate(replace={'Small.root': ORIGINAL}, records={'Small/root.md': ROOT_RECORD})
        second = self.candidate(replace={'Small.root': PAIRING}, records={'Small/root.md': ROOT_RECORD})
        cid, engine = self.publish(first)
        self.assertEqual(self.root_declaration(), ORIGINAL)
        before = self.canon_bytes()
        with patch('runner.start_build', wraps=runtime.start_build) as started:
            record, _ = self.publish(second, engine=engine, expect=False)
        started.assert_not_called()
        self.assertIsNone(record)
        self.assert_sent_to_reconciliation(engine, second, 'the proof of Small.root was replaced by another publication',
                                           before, [cid])
        self.assertEqual(self.root_declaration(), ORIGINAL)

    def test_a_written_proof_alone_goes_to_reconciliation_once_another_publication_replaced_the_proof_it_kept(self):
        # The candidate replaces the written proof of the root and names no file: it keeps the Lean declaration it
        # was prepared against. Another publication then gives the root another Lean proof. The publication
        # treats the candidate as it treats one that brought the declaration as a file: the proof was replaced
        # in between, nothing of the candidate is published, and one peer is given the whole of it.
        corrected = ROOT_RECORD.replace('By induction', 'Starting with the empty sum, proceed by induction')
        kept = self.candidate(replace={'Small.root': None}, records={'Small/root.md': corrected})
        other = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        self.assertEqual(read_json(kept / 'prepared.json')['bases'], read_json(other / 'prepared.json')['bases'])
        cid, engine = self.publish(other)
        before = self.canon_bytes()
        with patch('runner.start_build', wraps=runtime.start_build) as started:
            record, _ = self.publish(kept, engine=engine, expect=False)
        started.assert_not_called()
        self.assertIsNone(record)
        material = self.assert_sent_to_reconciliation(
            engine, kept, 'the proof of Small.root was replaced by another publication', before, [cid])
        self.assertEqual(self.root_declaration(), SKETCH)
        # The material names no proposed declaration, and gives the one the candidate kept and the present one.
        row, = material['proofs']
        self.assertEqual((row['declaration'], row['proposed'], row['base_state'], bool(row['current'])),
                         ('Small.root', None, 'found', True))
        job = self.review_job(engine, kept)
        [pipeline] = [p for p in engine.state['pipelines'].values()
                      if (p.get('submission') or {}).get('task') == job['pipeline']]
        report = (engine.session_dir(pipeline['producer']) / 'output/report.md').read_text(encoding='utf-8')
        self.assertIn('- Proposed declaration — none. The candidate named no Lean file and so kept the Lean '
                      'declaration it was prepared against\n', report)

    def test_a_written_text_that_another_publication_replaced_goes_to_reconciliation(self):
        # A record, an approach entry and an understanding text of a candidate each take the place of the text the
        # canon holds, as a new proof takes the place of the old one, and the receipt of `prepare` names each such
        # text of the canon with its identity (canon.text_bases). For each of the three kinds, two candidates are
        # prepared against the same text and the first is published. Put over it, the second would leave what the
        # first wrote in the history alone, where no session that takes the statement or the question up reads
        # it. The runner finds this as it applies the candidate. The candidate holds that text alone, so nothing
        # of it is published, and a peer receives it to reconcile, with the reason.
        self.questions('qops', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        explored = {'role': 'explore', 'question': 'op-a'}
        _, engine = self.publish(self.candidate(approaches={'Small/root/induction.md': APPROACH},
                                                understanding={'op-a.md': UNDERSTANDING}), **explored)
        reworded = record_text('The first n odd numbers add up to the square of n.', weight='unit')
        restated = record_text('Adding the first n odd numbers gives n times n.', weight='unit')
        cases = (
            ('records/Small/root.md', {}, {'records': {'Small/root.md': reworded}},
             {'records': {'Small/root.md': restated}}),
            ('approaches/Small/root/induction.md', {}, {'approaches': {'Small/root/induction.md': FURTHER}},
             {'approaches': {'Small/root/induction.md': APPROACH.replace('Compare the sum', 'Relate the sum')}}),
            ('questions/op-a.md', explored, {'understanding': {'op-a.md': UNDERSTOOD}},
             {'understanding': {'op-a.md': UNDERSTANDING.replace('grows', 'increases')}}),
        )
        for place, pipeline, earlier, later in cases:
            with self.subTest(place=place):
                first, second = self.candidate(**earlier), self.candidate(**later)
                self.publish(first, engine=engine, **pipeline)
                before, events = self.canon_bytes(), [event['id'] for event in self.events()]
                record, _ = self.publish(second, engine=engine, expect=False, **pipeline)
                self.assertIsNone(record)
                self.assert_sent_to_reconciliation(
                    engine, second, place + ' has changed since preparation', before, events)
                # The receipt of each of the two named the one text it would replace, with the same identity.
                bases = read_json(second / 'prepared.json')['text_bases']
                self.assertEqual((list(bases), bases), ([place], read_json(first / 'prepared.json')['text_bases']))

    def test_a_written_text_takes_its_place_where_no_publication_replaced_the_text_it_was_prepared_against(self):
        # The counterpart of the test before this one: two candidates that carry an approach entry and are
        # published, although the canon changed between their preparation and their turn.
        held = self.canon().approaches / 'Small/root/induction.md'
        _, engine = self.publish(self.candidate(approaches={'Small/root/induction.md': APPROACH}))
        # A publication in between wrote another text, an entry of another key on the same statement. The entry
        # is still the one the candidate was prepared against.
        waiting = self.candidate(approaches={'Small/root/induction.md': FURTHER})
        pairing = APPROACH.replace('Induction on the number of terms', 'Pairing each odd number with a gnomon')
        self.publish(self.candidate(approaches={'Small/root/pairing.md': pairing}), engine=engine)
        self.publish(waiting, engine=engine)
        self.assertTrue(held.read_text(encoding='utf-8').startswith(FURTHER))
        # The statement was settled in between. Its entries stay where they are, so the entry is still the one
        # the candidate was prepared against, and the candidate's text takes its place.
        related = FURTHER.replace('Compare the sum', 'Relate the sum')
        waiting = self.candidate(approaches={'Small/root/induction.md': related})
        self.publish(self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD}), engine=engine)
        self.assertTrue(replay(self.instance)['elements']['Small.root']['settled'])
        self.assertTrue(held.read_text(encoding='utf-8').startswith(FURTHER))
        self.publish(waiting, engine=engine)
        self.assertTrue(held.read_text(encoding='utf-8').startswith(related))
        self.assertEqual(len(list(self.canon().history.glob('Small/root/*-approach-induction.md'))), 2)

    def test_a_written_text_goes_to_reconciliation_once_another_publication_filled_the_place_it_found_empty(self):
        # An approach entry under a new key and the first understanding text of a question each take a place that
        # the canon leaves empty, and the receipt of `prepare` says of each such place that it was empty
        # (canon.text_bases). For each of the two kinds, two candidates are prepared while the place is empty and
        # the first is published. Put over it, the second would leave what the first wrote in the history alone.
        # The runner finds this as it applies the candidate, and a peer receives the candidate to reconcile, with
        # the reason, which names the place.
        self.questions('qops', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        explored = {'role': 'explore', 'question': 'op-a'}
        engine = runtime.Runner(self.instance, self.skill)
        cases = (
            ('approaches/Small/root/induction.md', {}, {'approaches': {'Small/root/induction.md': APPROACH}},
             {'approaches': {'Small/root/induction.md': APPROACH.replace('Compare the sum', 'Relate the sum')}}),
            ('questions/op-a.md', explored, {'understanding': {'op-a.md': UNDERSTANDING}},
             {'understanding': {'op-a.md': UNDERSTOOD}}),
        )
        for place, pipeline, earlier, later in cases:
            with self.subTest(place=place):
                first, second = self.candidate(**earlier), self.candidate(**later)
                self.assertEqual(read_json(second / 'prepared.json')['text_bases'], {place: None})
                self.publish(first, engine=engine, **pipeline)
                before, events = self.canon_bytes(), [event['id'] for event in self.events()]
                record, _ = self.publish(second, engine=engine, expect=False, **pipeline)
                self.assertIsNone(record)
                material = self.assert_sent_to_reconciliation(
                    engine, second, 'The preparation receipt lists no earlier text for this item. '
                    'The current version at ' + place + ' would be overwritten',
                    before, events)
                self.assertEqual([(row['candidate'], row['base_state']) for row in material['texts']], [(place, 'empty')])

    def test_a_text_written_under_the_name_of_a_merged_question_is_tied_to_the_text_of_the_question_that_remains(self):
        # An organizer merged op-a into op-b, whose understanding text the canon holds. A text that a candidate
        # writes under the name op-a takes the place of that text (canon.apply_written), so the receipt of
        # `prepare` names the identity of the text of op-b, under the candidate's own path. Two candidates are
        # prepared against that text. The first is published, and the second, put over it, would leave what
        # the first wrote in the history alone: a peer receives it to reconcile, with the reason.
        self.questions('qops', [{'id': name, 'statement': f'What does {name} ask?', 'grounds': 'Unexplained.'}
                                for name in ('op-a', 'op-b')])
        explored = {'role': 'explore', 'question': 'op-b'}
        _, engine = self.publish(self.candidate(understanding={'op-b.md': UNDERSTANDING}), **explored)
        self.organize(merge_questions=[{'from': 'op-a', 'into': 'op-b', 'reason': 'Both ask the same thing.'}],
                      engine=engine)
        held = self.canon().questions / 'op-b.md'
        identity = hashlib.sha256(held.read_bytes()).hexdigest()
        first = self.candidate(understanding={'op-a.md': UNDERSTOOD})
        second = self.candidate(understanding={'op-a.md': UNDERSTANDING.replace('grows', 'increases')})
        for folder in (first, second):
            self.assertEqual(read_json(folder / 'prepared.json')['text_bases'], {'questions/op-a.md': identity})
        self.publish(first, engine=engine, **explored)
        self.assertTrue(held.read_text(encoding='utf-8').startswith(UNDERSTOOD))
        before, events = self.canon_bytes(), [event['id'] for event in self.events()]
        record, _ = self.publish(second, engine=engine, expect=False, **explored)
        self.assertIsNone(record)
        material = self.assert_sent_to_reconciliation(
            engine, second, 'questions/op-b.md has changed since preparation',
            before, events)
        self.assertEqual([(row['candidate'], row['canon']) for row in material['texts']],
                         [('questions/op-a.md', 'questions/op-b.md')])

    def test_the_summary_of_prepare_names_the_written_texts_that_take_the_place_of_a_text_of_the_canon(self):
        # A peer reads the entries of a statement, writes one under a key that none of them has, and prepares.
        # Where another publication has put an entry under that key in between, the receipt names that entry as
        # the text the candidate was written against (canon.text_bases), and the publication puts the candidate's
        # entry over a text its peer never read; the first text of a question goes the same way. So the summary
        # that `prepare` prints for a candidate in order names every approach entry and understanding text of
        # the candidate whose place the canon fills, for the peer to hold against what it meant to replace. An
        # entry under a key that the canon does not have is not named, and neither is a record, whose place
        # follows from the name of its declaration.
        self.questions('qops', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        self.publish(self.candidate(approaches={'Small/root/induction.md': APPROACH},
                                    understanding={'op-a.md': UNDERSTANDING}), role='explore', question='op-a')
        session = self.reader('speer', role='peer')
        pairing = APPROACH.replace('Induction on the number of terms', 'Pairing each odd number with a gnomon')
        reworded = record_text('The first n odd numbers add up to the square of n.', weight='unit')
        folder = self.candidate(records={'Small/root.md': reworded}, understanding={'op-a.md': UNDERSTOOD},
                                approaches={'Small/root/induction.md': FURTHER, 'Small/root/pairing.md': pairing},
                                prepare=False)
        folder.rename(session / 'output')
        code, text = self.command_line('prepare', session, '--timeout', self.patience)
        self.assertEqual(code, 0, text)
        self.assertEqual(json.loads(text)['replaced_texts'], ['approaches/Small/root/induction.md', 'questions/op-a.md'])
        # The receipt holds what the list is made from: the identity of each text the canon held, and that the
        # place of the new entry was empty.
        bases = read_json(session / 'output/prepared.json')['text_bases']
        self.assertEqual(sorted(bases), ['approaches/Small/root/induction.md', 'approaches/Small/root/pairing.md',
                                         'questions/op-a.md', 'records/Small/root.md'])
        self.assertIsNone(bases['approaches/Small/root/pairing.md'])

    def test_a_candidate_that_does_not_build_on_the_current_canon_goes_to_a_replacement_peer(self):
        # The receipt says what was true when the peer prepared the candidate; the canon may have moved since,
        # so the runner builds the candidate itself before anything is put in place.
        broken = STEP.replace('/-- Adding', '-- fail: unknown constant Small.gone\n/-- Adding')
        folder = self.candidate(modules={'Small/Step.lean': broken}, records={'Small/oddSum_succ.md': STEP_RECORD},
                                prepare=False)
        receipt = self.prepare(folder, expect_ok=False)
        self.assertFalse(receipt['ok'])
        self.assertIn('unknown constant Small.gone', '\n'.join(receipt['errors']))
        write_json(folder / 'prepared.json', {**receipt, 'ok': True, 'errors': [], 'added': ['Small.oddSum_succ'],
                                              'entries': {'Small.oddSum_succ': {'kind': 'theorem', 'lean_proof': 'complete',
                                                                                'written_proof': False}}})
        before = self.canon_bytes()
        # A review cannot compile this candidate either, so it does not confirm the proof.
        unconfirmed = self.verdicts(folder, **{'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}})
        record, engine = self.publish(folder, unconfirmed, expect=False)
        self.assertIsNone(record)
        self.assert_sent_to_a_replacement_peer(engine, folder, 'unknown constant Small.gone', before, [])
        self.assertFalse((self.canon().lean / 'Small/Step.lean').exists())

    def test_a_build_whose_compile_did_not_run_to_its_end_is_made_again_before_it_is_charged_to_the_candidate(self):
        # A compile that the operating system ended says nothing about the candidate (canon.ended_early). The
        # runner stages the candidate and builds it again: the review stands, and no peer is asked for another
        # candidate. A build that ends so each time is charged to the candidate once it has been made again
        # BUILD_AGAIN times, because a source can end its own compile. Every build here is real and succeeds. In
        # place of the record of a build that has ended, the stand-in gives one in which the system ended a compile.
        first = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD})
        second = self.candidate(modules={'Small/Zero.lean': ZERO}, records={'Small/oddSum_zero.md': ZERO_RECORD})
        engine = runtime.Runner(self.instance, self.skill)
        # Each proof is complete in Lean, and its verdict is left undetermined, so that neither review owes a
        # compile of its own (InstanceCase.publish).
        unconfirmed = {'correct': 'undetermined', 'accepted': False}
        recorded = runtime.build_outcome

        def ended_by_the_system(module, times):
            left = [times]

            def outcome(instance, build):
                found = recorded(instance, build)
                if found is None or not left[0]:
                    return found
                left[0] -= 1
                return {**found, 'ok': False, 'rows': [], 'pairs': {}, 'errors': [
                    {'module': module, 'status': 'finished', 'exit_code': 3221225477, 'reason': None, 'output': ''}]}
            return outcome

        with patch('runner.build_outcome', side_effect=ended_by_the_system('Small.Step', 1)), \
                patch('runner.start_build', wraps=runtime.start_build) as started:
            record, _ = self.publish(first, self.verdicts(first, **{'Small.oddSum_succ': unconfirmed}),
                                     engine=engine)
        self.assertEqual(started.call_count, 2)
        self.assertEqual([event['id'] for event in self.events()], [record])
        self.assertFalse([job for job in engine.state['jobs'].values() if job['role'] == 'peer'])
        before, events = self.canon_bytes(), [event['id'] for event in self.events()]
        with patch('runner.build_outcome', side_effect=ended_by_the_system('Small.Zero', 1 + runtime.BUILD_AGAIN)), \
                patch('runner.start_build', wraps=runtime.start_build) as started:
            record, _ = self.publish(second, self.verdicts(second, **{'Small.oddSum_zero': unconfirmed}),
                                     engine=engine, expect=False)
        self.assertIsNone(record)
        self.assertEqual(started.call_count, 1 + runtime.BUILD_AGAIN)
        self.assert_sent_to_a_replacement_peer(engine, second, 'Small.Zero: finished (exit code 3221225477)',
                                               before, events)

    def test_a_defect_of_the_runner_met_while_a_candidate_is_applied_is_not_charged_to_the_candidate(self):
        # A candidate fails to apply on its own account when its files conflict with the canon or cannot be read.
        # A KeyError there comes from the runner's own tables, such as an index entry without a field, and no
        # candidate causes it. It goes up to the runner's loop, which records it and ends (Runner.run), and the
        # publication waits where it stood: once the defect is repaired, the same candidate is published.
        folder = self.candidate(approaches={'Small/root/induction.md': APPROACH})
        engine = runtime.Runner(self.instance, self.skill)
        with patch('runner.apply_lean', side_effect=KeyError('span')), self.assertRaises(KeyError):
            self.publish(folder, engine=engine, expect=False)
        job = self.review_job(engine, folder)
        self.assertEqual((job['status'], engine.state['publication']['stage']), ('running', 'apply'))
        self.assertFalse([j for j in engine.state['jobs'].values() if j['role'] == 'peer'])
        self.assertEqual(self.events(), [])
        self.drain(engine)
        [event] = self.events()
        self.assertEqual((job['status'], job['record']), ('done', event['id']))
        self.assertEqual(self.leftovers(), [])

    def test_two_queued_publications_are_made_one_at_a_time_in_the_order_they_were_queued(self):
        first = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD})
        second = self.candidate(modules={'Small/Zero.lean': ZERO}, records={'Small/oddSum_zero.md': ZERO_RECORD})
        engine = runtime.Runner(self.instance, self.skill)
        # The order of the two publications is the subject. Each proof is complete in Lean, and its verdict is
        # left undetermined, so that neither review owes a compile of its own (InstanceCase.publish).
        unconfirmed = {'correct': 'undetermined', 'accepted': False}
        with patch.object(self, 'drain'):
            self.publish(first, self.verdicts(first, **{'Small.oddSum_succ': unconfirmed}), engine=engine, expect=False)
            self.publish(second, self.verdicts(second, **{'Small.oddSum_zero': unconfirmed}), engine=engine, expect=False)
        self.assertEqual([item['job'] for item in engine.state['publish_queue']],
                         [self.review_job(engine, first)['id'], self.review_job(engine, second)['id']])
        engine.publish()
        # The first is underway and the second waits for it.
        self.assertEqual(engine.state['publication']['job'], self.review_job(engine, first)['id'])
        self.assertEqual([item['job'] for item in engine.state['publish_queue']], [self.review_job(engine, second)['id']])
        self.assertEqual(self.events(), [])
        # While the build runs, a pass of the runner looks only for the build's result file, which the broker
        # writes when the build ends. The broker's state and the canon's index, each read whole, stay unread.
        reread = AssertionError('read again while the build runs')
        with patch('lean_broker.result_file', return_value=self.root / 'no-result.json'), \
                patch('runner.build_outcome', side_effect=reread), \
                patch('runner.Canon.load_index', side_effect=reread):
            engine.publish()
        self.assertEqual(engine.state['publication']['job'], self.review_job(engine, first)['id'])
        self.drain(engine)
        events = self.events()
        self.assertEqual([event['sequence'] for event in events], [1, 2])
        added = [read_json(self.instance / 'knowledge' / event['folder'] / 'applied.json')['added'] for event in events]
        self.assertEqual(added, [['Small.oddSum_succ'], ['Small.oddSum_zero']])
        self.assertEqual([self.review_job(engine, folder)['record'] for folder in (first, second)],
                         [event['id'] for event in events])
        self.assertEqual(git(self.instance, 'log', '--format=%s').splitlines()[:2],
                         ['Publish ' + events[1]['id'], 'Publish ' + events[0]['id']])
        # The second was applied to the canon that the first left: its commit holds its own module only.
        self.assertEqual([name for name in git(self.instance, 'show', '--name-only', '--format=', 'HEAD').splitlines()
                          if name.startswith('canon/lean/')], ['canon/lean/Small/Zero.lean'])
        index = self.canon().load_index()
        self.assertEqual(index['revision'], 2)
        self.assertLessEqual({'Small.oddSum_succ', 'Small.oddSum_zero'}, set(index['entries']))
        self.assertEqual(self.leftovers(), [])

    def test_review_s_commentary_on_each_text_is_written_beneath_it_and_its_overall_assessment_stays_with_the_change(self):
        self.questions('qops', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        canon, library = self.canon(), self.canon().load_index()
        first = self.candidate(approaches={'Small/root/induction.md': APPROACH}, understanding={'op-a.md': UNDERSTANDING})
        overall = 'Let the research see where the induction stops.'
        assessment = {**self.verdicts(first), 'contribution': overall,
                      'entry_reviews': {'approaches/Small/root/induction.md': 'The induction stops at the identity.',
                                        'questions/op-a.md': 'Why each step is a square stays open.'}}
        one, engine = self.publish(first, assessment, role='explore', question='op-a')
        stamp = f'\n## Review\n\nChange {one} (revision 2): '
        self.assertEqual((canon.questions / 'op-a.md').read_text(encoding='utf-8'),
                         UNDERSTANDING + stamp + 'Why each step is a square stays open.\n')
        self.assertEqual((canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'),
                         APPROACH + stamp + 'The induction stops at the identity.\n')
        self.assertFalse(canon.history.exists())
        model = replay(self.instance)
        self.assertEqual((model['changes'][one]['question'], model['changes'][one]['contribution']), ('op-a', overall))
        self.assertEqual(model['elements']['Small.root']['approaches'], ['induction'])
        # A later change carries the approach further and replaces the understanding. Each text holds the
        # commentary that the review of the change that wrote it gave, and what the new text removed, the
        # earlier commentary included, is in the history.
        second = self.candidate(approaches={'Small/root/induction.md': FURTHER}, understanding={'op-a.md': UNDERSTOOD})
        # The commentary on the entry has several parts and a heading of its own, as a review may write it.
        # Everything after `## Review` is review's text, so the entry is still read as an approach tried on the root.
        closed = 'Closed the arithmetic of the inductive step.\n\n## Where the earlier review stands\n\nIt still holds.'
        assessment = {**self.verdicts(second), 'contribution': 'Closed the step.',
                      'entry_reviews': {'approaches/Small/root/induction.md': closed, 'questions/op-a.md': None}}
        two, _ = self.publish(second, assessment, role='explore', question='op-a', engine=engine)
        stamp = f'\n## Review\n\nChange {two} (revision 3): {closed}\n'
        # Review judged that the new understanding needs no commentary: it carries none.
        self.assertEqual((canon.questions / 'op-a.md').read_text(encoding='utf-8'), UNDERSTOOD)
        self.assertEqual((canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'), FURTHER + stamp)
        self.assertEqual(replay(self.instance)['elements']['Small.root']['approaches'], ['induction'])
        left = (canon.history / 'questions/op-a/000003.md').read_text(encoding='utf-8')
        self.assertIn(two, left)
        self.assertIn('+The sum grows by one odd number at a time. What is not understood is why each step', left)
        self.assertIn(one, left)  # the replaced text ended with the assessment of the change that wrote it
        left = (canon.history / 'Small/root/000003-approach-induction.md').read_text(encoding='utf-8')
        self.assertIn('`approaches/Small/root/induction.md`', left)
        self.assertIn('+The inductive step is stated; the arithmetic identity has not been checked in Lean.', left)
        self.assertEqual(sorted(p.name for p in (canon.history / 'Small/root').iterdir()), ['000003-approach-induction.md'])
        # Neither change touched Lean: the library stands as it was, and so does what the index says of it.
        self.assertEqual(self.root_source(), ROOT)
        index = canon.load_index()
        self.assertEqual((index['entries'], index['modules']), (library['entries'], library['modules']))
        self.assertEqual(replay(self.instance)['sequence'], 3)
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')

    def test_the_commit_takes_in_a_file_that_an_ignore_rule_names_and_leaves_out_what_python_left(self):
        # The commit of a publication takes in whatever stands under knowledge/ and canon/, and a package takes its
        # knowledge archive from that commit (package.knowledge_archive). Git leaves out of `git add` what an
        # ignore rule names. Such a rule can stand in a folder of evidence that a candidate brought, as here, or
        # in the Git configuration of whoever runs the instance. The repository and every Git call are real.
        folder = self.canon().evidence / 'Small/root'
        # What Python left beside a script that was run where it stands is the one thing under the two folders
        # that the commit does not take in: the runner removes it first.
        cache = folder / '__pycache__/sums.cpython-312.pyc'
        write(cache, 'The compiled form of a module.')
        write(folder / '.gitignore', '*.log\n')
        write(folder / 'search.log', 'n = 1: 1\n')
        self.questions('qlog', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        self.assertEqual(git(self.instance, 'ls-files', '--', 'canon/evidence').splitlines(),
                         ['canon/evidence/Small/root/.gitignore', 'canon/evidence/Small/root/search.log'])
        self.assertFalse(cache.parent.exists())

    def test_a_settings_file_that_leaves_out_the_allowed_axioms_is_read_with_their_default(self):
        # `lean.allowed_axioms` is optional in settings.json, and so is the whole of `lean`: the runner gives a
        # file without them the defaults (settings.validate). A replay and `prepare` read the file themselves, as
        # it stands, and give it the same default (settings.allowed_axioms). Without that default every command
        # that reads the research ended with an error that held the name of the missing key and nothing else,
        # and so did the runner at its next reading of the research.
        default = ['propext', 'Classical.choice', 'Quot.sound']
        config = read_json(self.instance / 'settings.json')
        without_key = {**config, 'lean': {key: value for key, value in config['lean'].items()
                                          if key != 'allowed_axioms'}}
        without_lean = {key: value for key, value in config.items() if key != 'lean'}
        for number, reduced in enumerate((without_key, without_lean)):
            with self.subTest(omitted=('lean.allowed_axioms', 'lean')[number]):
                write_json(self.instance / 'settings.json', reduced)
                self.assertEqual(replay(self.instance)['allowed_axioms'], default)
                session = self.reader(f'speer{number}', role='peer')
                folder = self.candidate(approaches={'Small/root/induction.md': APPROACH}, prepare=False)
                folder.rename(session / 'output')
                code, text = self.command_line('prepare', session, '--timeout', self.patience)
                self.assertEqual((code, json.loads(text).get('ok')), (0, True), text)
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')

    def test_the_build_of_a_publication_is_reserved_from_the_broker_s_measurements_and_the_accepted_settings(self):
        # The runner gives its build no estimate of its own. The broker's client takes one from what the broker has
        # measured of compiles with these imports, as it does for the `prepare` of a session, and for imports the
        # broker has not measured the runner gives the figure of the settings it has accepted
        # (lean_broker.default_estimate). The client then reads no settings.json, so an edit that the runner
        # rejected, here a figure that is no positive integer, does not reach the build.
        folder = self.candidate(modules={'Small/Step.lean': STEP}, records={'Small/oddSum_succ.md': STEP_RECORD})
        engine = runtime.Runner(self.instance, self.skill)
        accepted = engine.settings['lean']['calibration_expect_mb']
        figures, default_estimate = [], lean_broker.default_estimate
        builds, start_build, publish = [], runtime.start_build, engine.publish

        def estimated(*arguments):
            figures.append((arguments[3], default_estimate(*arguments)))
            return figures[-1][1]

        def started(*arguments, **options):
            builds.append((arguments[4], start_build(*arguments, **options)))
            return builds[-1][1]

        def edited():
            # The operator's edit, made while the reviewed candidate waits for its publication.
            self.configure(lean={'calibration_expect_mb': 0})
            return publish()

        with patch('lean_broker.default_estimate', side_effect=estimated), \
                patch('runner.start_build', side_effect=started), patch.object(engine, 'publish', side_effect=edited):
            self.publish(folder, engine=engine)
        (given, build), = builds
        self.assertEqual((given, figures), (None, [(accepted, figures[0][1])]))
        self.assertEqual(lean_broker.job_record(lean_broker.Paths(self.instance), build)['expect_mb'], figures[0][1])


class InterruptedPublicationTests(PublicationCase):
    """A publication saves each stage it reaches. A runner that ended at any of them is followed by one
    that completes the same publication, and nothing of it is done twice."""

    def builds(self):
        return sorted(p.name for p in (self.instance / 'runner/lean/builds').iterdir())

    def interrupt(self, target, stage, installed=False, builds=0, event_written=False, committed=False,
                  side_effect=None):
        # The candidate is prepared once for the test process (InstanceCase.scenario) and stands in each test's
        # instance as the output of a peer's session.
        self.scenario('prepared induction', lambda: shutil.copytree(
            self.induction(extras=True), self.instance / 'sessions/speer/output'))
        folder = self.instance / 'sessions/speer/output'
        engine = runtime.Runner(self.instance, self.skill)
        failure = side_effect or RuntimeError('simulated end of the runner')
        # The interruptions lie in the runner's publication, after the review, and none of these tests reads the
        # standing of the step. Its proof is complete in Lean and is left undetermined, so that no compile of the
        # review is due (InstanceCase.publish).
        undetermined = {'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}}
        with patch(target, side_effect=failure), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.publish(folder, self.verdicts(folder, **HOLD, **undetermined), engine=engine, expect=False)
        saved = read_json(self.instance / 'runner/state.json')['publication']
        self.assertEqual((saved['stage'], bool(saved.get('installed'))), (stage, installed))
        self.assertEqual(self.events(), [saved['event']] if event_written else [])
        self.assertEqual(('Publish ' + saved['event']['id']) in git(self.instance, 'log', '--format=%s'), committed)
        left = {path: path.read_bytes() for path in self.canon().history.rglob('*') if path.is_file()}
        # The broker makes the folder of a build when it takes the request up, which can be after this line.
        queued = sorted(set(self.builds()) | ({saved['build']} if saved.get('build') else set()))
        recovered = runtime.Runner(self.instance, self.skill)
        with patch('runner.start_build', wraps=runtime.start_build) as started:
            self.drain(recovered)
            recovered.publish()
        # A build that was started is continued, not started again.
        self.assertEqual(started.call_count, builds)
        self.assertEqual(len(self.builds()), len(queued) + builds)
        if saved.get('build'):
            self.assertIn(saved['build'], self.builds())
        self.assert_published_once(recovered, folder, saved['event'])
        # What the runner that ended had written into the history stands as it wrote it.
        for path, data in left.items():
            self.assertEqual(path.read_bytes(), data, path.name)
        # A third runner finds nothing left to do.
        again = runtime.Runner(self.instance, self.skill)
        again.publish()
        self.assert_published_once(again, folder, saved['event'])

    def assert_published_once(self, engine, folder, event):
        cid, canon = event['id'], self.canon()
        self.assertEqual(self.events(), [event])
        self.assertEqual(git(self.instance, 'log', '--format=%s').splitlines(),
                         ['Publish ' + cid, 'Initialize autonomous mathematical research'])
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
        self.assertEqual(self.root_source(),
                         ROOT.replace('public import Small.Defs\n', 'public import Small.Defs\npublic import Small.Step\n')
                         .replace(ORIGINAL, INFORMAL))
        self.assertEqual((canon.lean / 'Small/Step.lean').read_text(encoding='utf-8'), STEP)
        self.assertFalse((canon.lean / 'DoMathExtract.lean').exists())
        self.assertEqual(canon.load_index()['revision'], 1)
        self.assertEqual(read_json(canon.root / 'records.json')['Small.root']['approaches'], ['induction'])
        self.assertEqual((canon.records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
        # The record and the proof were each replaced once, and the history holds nothing else: the approach
        # entry and the evidence were new, so a runner that writes them a second time leaves no difference.
        self.assertEqual(sorted(p.relative_to(canon.history).as_posix() for p in canon.history.rglob('*') if p.is_file()),
                         ['Small/root/000001-proof.md', 'Small/root/000001-record.md'])
        # Each entry still shows what the text it replaced lacked.
        self.assertIn('-## Proof', (canon.history / 'Small/root/000001-record.md').read_text(encoding='utf-8'))
        self.assertIn('-  have step := oddSum_succ',
                      (canon.history / 'Small/root/000001-proof.md').read_text(encoding='utf-8'))
        self.assertEqual((canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'),
                         APPROACH + f'\n## Review\n\nChange {cid} (revision 1): {ENTRY_REVIEW}\n')
        self.assertEqual(canon.bibliography.read_text(encoding='utf-8'), BIBLIOGRAPHY)
        self.assertEqual(sorted(p.name for p in (self.instance / 'knowledge/changes').iterdir()), [cid])
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json'),
                         {'added': ['Small.oddSum_succ'], 'replaced': ['Small.root'],
                          'records': ['Small.oddSum_succ', 'Small.root'], 'retired': []})
        job = self.review_job(engine, folder)
        self.assertEqual((job['status'], job['record']), ('done', cid))
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'done')
        self.assertEqual(engine.state['sessions'][job['session']]['status'], 'integrated')
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(engine.state['publish_queue'], [])
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(replay(self.instance)['elements']['Small.root']['standing'], 'held')

    def test_a_publication_waits_where_no_broker_becomes_ready(self):
        started, calls = runtime.start_build, []

        def start(*args, **kwargs):
            calls.append(args)
            if len(calls) == 1:
                # One is alive by the next pass; without it the publication would go on waiting.
                lean_broker.ensure_broker(lean_broker.Paths(self.instance))
                raise lean_broker.NoBroker('No Lean broker became ready')
            return started(*args, **kwargs)

        with patch('runner.start_build', start):
            self.scenario('prepared induction', lambda: shutil.copytree(
                self.induction(extras=True), self.instance / 'sessions/speer/output'))
            folder = self.instance / 'sessions/speer/output'
            self.publish(folder, self.verdicts(folder, **HOLD, **{
                'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}}), expect=False)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.events()), 1)

    def test_ended_while_applying_the_candidate(self):
        self.interrupt('runner.start_build', 'apply', builds=1)

    def test_ended_while_the_build_ran(self):
        self.interrupt('runner.build_outcome', 'build')

    def test_ended_while_checking_what_changed(self):
        self.interrupt('runner.check_applied', 'check')

    def test_ended_before_the_event_was_written(self):
        self.interrupt('runner.rename_directory', 'commit')

    def test_ended_after_the_written_part_was_put_in_place_and_before_the_modules(self):
        self.interrupt('runner.Runner.install_canon', 'commit', event_written=True)

    def test_ended_after_the_modules_were_put_in_place_and_before_the_index(self):
        # The canon holds the modules of the change while its index is still the one from before it. The runner
        # that follows writes nothing more into the history for the replaced proof, whose source no longer
        # matches that index (Runner.keep_replaced_proofs), and puts the index in place.
        put_in_place = runtime.sync_tree

        def modules_only(source, target):
            put_in_place(source, target)
            raise RuntimeError('simulated end of the runner')

        self.interrupt('runner.sync_tree', 'commit', event_written=True, side_effect=modules_only)

    def test_ended_after_the_replaced_proofs_were_kept_and_before_the_written_part(self):
        self.interrupt('runner.apply_written', 'commit', event_written=True)

    def test_ended_after_the_index_was_put_in_place_and_before_the_summary_of_the_records(self):
        # The modules, the index and the written part are in place, and the summary of the records is still the one
        # from before the change. The runner that follows takes the index from the stage it still has and gathers
        # the summary again from the summary in place and the records that this publication wrote.
        self.interrupt('runner.replace_file', 'commit', event_written=True)

    def test_ended_while_the_stage_was_being_removed(self):
        # The removal had taken the staged index and one module when the runner ended. The canon was installed
        # and saved as installed before the removal began, so the runner that follows installs nothing from
        # what is left of the stage, and the canon keeps the module.
        def partly(stage):
            (stage / 'index.json').unlink()
            (stage / 'lean/Small/Step.lean').unlink()
            raise RuntimeError('simulated end of the runner')

        self.interrupt('runner.remove_tree', 'commit', installed=True, event_written=True, side_effect=partly)

    def test_a_change_without_lean_puts_no_file_of_its_stage_over_the_canon(self):
        # An approach entry needs no copy of the library. Even if an interruption left a stage
        # with empty module files, recovery must leave the canon's modules intact.
        folder = self.candidate(approaches={'Small/root/induction.md': APPROACH})
        ended = RuntimeError('simulated end of the runner')
        with patch('runner.Runner.install_canon', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.publish(folder, role='explore', question='q0', expect=False)
        saved = read_json(self.instance / 'runner/state.json')['publication']
        self.assertEqual((saved['stage'], saved['changed'], saved['removed']), ('commit', [], []))
        lean = self.instance / 'runner' / ('stage-' + saved['event']['id']) / 'lean'
        self.assertFalse(lean.exists())
        shutil.copytree(self.canon().lean, lean, copy_function=shutil.copyfile)
        staged = sorted(lean.rglob('*.lean'))
        self.assertIn('Root.lean', [path.name for path in staged])
        for path in staged:
            path.write_bytes(b'')
        recovered = runtime.Runner(self.instance, self.skill)
        self.drain(recovered)
        self.assertIsNone(recovered.state['publication'])
        self.assertEqual(self.root_source(), ROOT)
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
        self.assertEqual(self.leftovers(), [])

    def test_a_reader_has_the_canon_before_a_change_or_after_it_with_the_verdicts_of_its_review(self):
        # Every command a session runs replays the instance, at whatever moment of a publication it is called.
        # The Lean proof of the step is complete and review did not confirm it. A complete proof without a
        # verdict stands as accepted, as the proofs an instance began with do (knowledge.standing_of), so a
        # reader must not find the step in the index before the event that carries review's verdict on it.
        folder = self.induction()
        doubted = {'correct': 'not_confirmed', 'accepted': False, 'reason': 'The unfolding is asserted and not shown.'}
        ended = RuntimeError('simulated end of the runner')
        gather, gathered = runtime.record_summary, []

        def while_the_index_is_the_earlier_one(instance, index, *given):
            gathered.append((self.canon().load_index()['revision'], 'Small.oddSum_succ' in index['entries']))
            return gather(instance, index, *given)

        with patch('runner.record_summary', side_effect=while_the_index_is_the_earlier_one), \
                patch('runner.Runner.install_canon', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.publish(folder, self.verdicts(folder, **{'Small.oddSum_succ': doubted}), expect=False)
        # The summary of the records is gathered for the index of the change while the index in place is the one
        # from before it: a reader does not wait through the gathering with the elements of the change and without
        # what their records declare.
        self.assertEqual(gathered, [(0, True)])
        [event] = self.events()
        before = replay(self.instance)
        self.assertEqual((before['sequence'], 'Small.oddSum_succ' in before['elements'],
                          before['elements']['Small.root']['standing']), (0, False, 'no_proof'))
        with patch('runner.replace_file', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.drain(runtime.Runner(self.instance, self.skill))
        after = replay(self.instance)
        step = after['elements']['Small.oddSum_succ']
        self.assertEqual((after['sequence'], step['lean_proof'], step['standing']), (1, 'complete', 'not_confirmed'))
        # The old summary is still in place. Replay must already see the new written proof.
        self.assertFalse(read_json(self.canon().root / 'records.json')['Small.root']['proof'])
        root = after['elements']['Small.root']
        self.assertTrue(root['written_proof'])
        self.assertEqual(root['standing'], 'accepted')
        self.assertEqual(root['approaches'], ['induction'])
        # A view also reads the files themselves and must still wait for installation.
        code, message = self.command_line('view', self.instance, 'Small.root', '--full')
        self.assertEqual(code, 1)
        self.assertIn('Run view again', message)
        self.drain(runtime.Runner(self.instance, self.skill))
        self.assertEqual(self.events(), [event])
        self.assertEqual(replay(self.instance)['elements']['Small.oddSum_succ']['standing'], 'not_confirmed')

    def test_ended_at_the_git_commit(self):
        def broken(instance, *args):
            if args[0] == 'commit':
                raise RuntimeError('simulated unavailable commit')
            return git(instance, *args)
        self.interrupt('runner.git', 'commit', installed=True, event_written=True, side_effect=broken)

    def test_ended_after_the_git_commit_and_before_the_publication_was_closed(self):
        # The commit is made, and the runner ends before it saves that the publication is over. The runner that
        # follows finds the commit of this publication and makes no second one.
        self.interrupt('runner.Runner.notify', 'commit', installed=True, event_written=True, committed=True)

    def test_a_lock_that_an_ended_git_command_left_on_the_index_does_not_stop_the_commit(self):
        # Git writes the index under .git/index.lock and, while that file stands, refuses every command that
        # writes the index. A Git command that was ended inside its work, as when the machine went down during a
        # commit, left the file there. Only the runner writes the index of the instance's repository, so the
        # publication that follows takes the file away before its own commit. The repository and every Git call
        # are real.
        lock = self.instance / '.git/index.lock'
        lock.write_bytes(b'')
        self.questions('qlock', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        self.assertFalse(lock.exists())
        self.assertIn('Publish qlock', git(self.instance, 'log', '--format=%s').splitlines())
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')

    def test_what_a_write_that_did_not_finish_left_is_not_published(self):
        # A file is written beside its name and then moved onto it (runtime_support._write_chunks). A runner that
        # ended between the two left the first file where it wrote it, here beside the index and beside a view.
        # The publication that follows takes such files away before its commit, which takes in whatever stands
        # under knowledge/ and canon/. It takes away those files alone: a file of the research whose name only
        # ends in .tmp, here a file of evidence, stays as it is.
        left = [self.canon().index.with_name('index.json.' + 'a' * 32 + '.tmp'),
                self.instance / 'knowledge' / ('frontier.md.' + 'b' * 32 + '.tmp')]
        for path in left:
            path.write_bytes(b'{"revision"')
        kept = self.canon().evidence / 'Small/root/table.tmp'
        kept.parent.mkdir(parents=True)
        kept.write_bytes(b'n,sum\n1,1\n')
        tables = [kept.with_name(prefix + 'c' * 32 + '.tmp') for prefix in ('table.', '')]
        for table in tables:
            table.write_bytes(kept.read_bytes())
        self.questions('qleft', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        self.assertEqual([path.exists() for path in left], [False, False])
        self.assertEqual(kept.read_bytes(), b'n,sum\n1,1\n')
        for table in tables:
            self.assertEqual(table.read_bytes(), kept.read_bytes())
            self.assertEqual(git(self.instance, 'show', 'HEAD:' + table.relative_to(self.instance).as_posix()),
                             'n,sum\n1,1')
        names = {path.name for path in left}
        self.assertEqual([name for name in git(self.instance, 'ls-files', '--', 'knowledge', 'canon').splitlines()
                          if name.rpartition('/')[2] in names], [])

    def test_a_question_text_that_a_merge_moved_is_not_moved_again(self):
        # An organizer merges op-a, which has an understanding text, into op-b, which has none, so the text
        # becomes op-b's before the event is written (Runner.join_question_texts). The runner ends after that
        # move, and the runner after it ends once the event is written. Each is followed by one that meets the
        # merge again: first with the questions as they stood before it, where op-a has no text left to move,
        # and then with op-a an alias of op-b, where the text stands in its place already.
        self.questions('qops', [{'id': name, 'statement': f'What does {name} ask?', 'grounds': 'Unexplained.'}
                                for name in ('op-a', 'op-b')])
        folder = self.candidate(understanding={'op-a.md': 'Each odd number completes the next square.\n'})
        _, engine = self.publish(folder, role='explore', question='op-a')
        questions = self.canon().questions
        text = (questions / 'op-a.md').read_text(encoding='utf-8')
        ended = RuntimeError('simulated end of the runner')
        with patch('runner.rename_directory', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.organize(merge_questions=[{'from': 'op-a', 'into': 'op-b', 'reason': 'Both ask the same thing.'}],
                          engine=engine)
        self.assertEqual(sorted(p.name for p in questions.iterdir()), ['op-b.md'])

        def after_the_event(path, value):
            write_json(path, value)
            if Path(path).parent.name == 'events':
                raise ended

        with patch('runner.write_json', side_effect=after_the_event), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.drain(runtime.Runner(self.instance, self.skill))
        self.assertEqual([event['kind'] for event in self.events()], ['questions', 'change', 'organization'])
        recovered = runtime.Runner(self.instance, self.skill)
        self.drain(recovered)
        self.assertIsNone(recovered.state['publication'])
        self.assertEqual(replay(self.instance)['question_aliases'], {'op-a': 'op-b'})
        self.assertEqual(sorted(p.name for p in questions.iterdir()), ['op-b.md'])
        self.assertEqual((questions / 'op-b.md').read_text(encoding='utf-8'), text)
        self.assertFalse((self.canon().history / 'questions').exists())
        self.assertEqual(self.leftovers(), [])


class CarriedEventsTests(PublicationCase):
    """runner/events.jsonl, the runner's copy of what a replay reads of each published event
    (knowledge.carried_events). The runner writes it at each publication and at its start, and a replay
    returns the same model with the file as without it, whatever state the file is in."""
    REPORT = {'description': 'Small.Root', 'element': 'Small.root', 'purpose': 'the closed form of the sum'}

    def carried(self):
        return self.instance / 'runner/events.jsonl'

    def lines(self):
        return [json.loads(line) for line in self.carried().read_bytes().splitlines()]

    def names(self):
        return [entry['name'] for entry in self.lines()]

    def reading(self):
        """A replay: the model, and how many events it read from their folders and not from the runner's copy."""
        with patch('knowledge.read_event', wraps=knowledge.read_event) as read:
            return replay(self.instance), read.call_count

    def review(self, data):
        """Publish the assessment of a comprehensive review as the runner does when the review's session ends:
        the output passes the transport check, and the runner queues the publication and carries it through."""
        engine = runtime.Runner(self.instance, self.skill)
        sid = runtime.uid('s')
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': [], 'requested_elements': ['Small.root'],
                'purpose': 'A check of the root.'}
        key = engine.enqueue('review', task)
        session = self.session(engine, sid, 'review', key, task, None)
        write_json(session / 'output/assessment.json', data)
        (session / 'output/feedback.md').write_text('What the tracing found.', encoding='utf-8')
        job = engine.state['jobs'][key]
        job.update(status='running', session=sid)
        engine.save()
        engine.finish(sid, engine.state['sessions'][sid])
        self.drain(engine)
        return job['record']

    def every_kind(self):
        """Have a runner publish an event of every kind in the test's instance: a change whose folder holds the
        peer's reports of the index, a change whose folder holds none, an organizer's publication, an operator
        publication of questions and a comprehensive review."""
        folder = self.candidate(approaches={'Small/root/induction.md': APPROACH}, prepare=False)
        (folder / 'descriptions').mkdir()
        write_json(folder / 'descriptions/reports.json', [self.REPORT])
        self.prepare(folder)
        self.publish(folder, role='explore', question='q0')
        self.publish(self.candidate(
            modules={'Small/Parts.lean': module_text(theorem('sumZero', SUM_ZERO))},
            records={'Small/sumZero.md': record_text('The empty sum is zero.', weight='unit',
                                                     proof='A sum without terms is zero.')}))
        self.organize()
        self.questions('qlayers', [{'id': 'op-layers', 'statement': 'Why does each odd number complete a square?',
                                    'grounds': 'The closed form is known and the reason is not.'}])
        self.review(comprehensive(
            [finding('The empty sum was taken for granted.', version=2, invalidates=['Small.sumZero'])],
            [{'id': 'c1', 'proof_versions': {'Small.root': 0}, 'reason': 'A boundary case needs checking.',
              'evidence': 'The case n = 0.'}]))

    def test_a_replay_returns_the_same_model_whatever_the_runner_s_copy_of_the_events_holds(self):
        self.every_kind()
        events = self.events()
        self.assertEqual([event['kind'] for event in events], ['change', 'change', 'organization', 'questions', 'review'])
        reported, plain = events[0]['id'], events[1]['id']
        whole = self.carried().read_bytes()
        # The runner wrote one line for each event, and a replay with the whole file reads no event's folder.
        self.assertEqual(self.names(), [event['id'] + '.json' for event in events])
        model, read = self.reading()
        self.assertEqual(read, 0)
        # Each kind of event has left in the model what a replay takes from its folder.
        self.assertEqual(model['index_reports'], [{'change': reported, 'by': 'peer', 'sequence': 1, **self.REPORT}])
        self.assertEqual((model['elements']['Small.sumZero']['verdict']['change'], model['organized']),
                         (plain, {reported: 3, plain: 3}))
        self.assertEqual((model['questions']['op-layers']['origin'], model['sequence']), ('operator', 5))
        self.assertEqual(([found['status'] for found in model['findings']], list(model['concerns'])),
                         (['confirmed'], [events[4]['id'] + '/c1']))
        # A file the folder can lack is carried as its content where the folder holds it, and named as
        # absent where it does not.
        by_name = {entry['name']: entry for entry in self.lines()}
        self.assertEqual((by_name[reported + '.json']['files']['index_reports.json'], by_name[reported + '.json']['absent']),
                         ([self.REPORT], []))
        self.assertEqual(('index_reports.json' in by_name[plain + '.json']['files'], by_name[plain + '.json']['absent']),
                         (False, ['index_reports.json']))

        def with_file(content):
            if content is None:
                self.carried().unlink()
            else:
                self.carried().write_bytes(content)
            return self.reading()

        cut = whole[:len(whole) // 2]
        self.assertNotIn(cut[-1:], (b'\n', b''))
        incomplete = dict(by_name[reported + '.json'], files={
            name: content for name, content in by_name[reported + '.json']['files'].items() if name != 'index_reports.json'})
        unlisted = dict(by_name[plain + '.json'], name='gone.json',
                        event=dict(by_name[plain + '.json']['event'], id='gone', sequence=9))
        for state, content, from_folders in (
                ('no file', None, 5),
                ('an empty file', b'', 5),
                ('the first half of the file, cut inside a line', cut, 5 - cut.count(b'\n')),
                ('the last line cut', whole[:-20], 1),
                ('the last line cut, and a line appended after it', whole[:-20] + b'\n' + whole.splitlines()[-1] + b'\n', 0),
                ('every event twice', whole + whole, 0),
                ('lines that are no events', b'\n' + b'\x00' * 64 + b'\n[]\n{"name": "x"}\nnull\n'
                 b'{"event": {"kind": "review"}, "files": {"assessment.json": {"findings": []}}}\n' + whole, 0),
                ('a line for an event that knowledge/events does not list',
                 whole + json.dumps(unlisted).encode('ascii') + b'\n', 0),
                # The line of the first change says nothing of index_reports.json: neither its content nor that
                # the folder has none. The event is read from its folder, where the peer's report stands.
                ('a line that neither carries an optional file nor names it as absent',
                 b''.join(json.dumps(incomplete if entry['name'] == reported + '.json' else entry).encode('ascii') + b'\n'
                          for entry in self.lines()), 1)):
            with self.subTest(state=state):
                self.assertEqual(with_file(content), (model, from_folders))

    def test_a_publication_appends_its_event_and_a_starting_runner_adds_the_events_the_file_lacks(self):
        self.assertFalse(self.carried().exists())
        cid, _ = self.note('The sum grows by one odd number at a time.')
        # The line holds the event file and the files of the event's folder that a replay reads, as they
        # stand there.
        [entry] = self.lines()
        folder = self.instance / 'knowledge/changes' / cid
        self.assertEqual(entry, {'name': cid + '.json', 'event': read_json(self.instance / 'knowledge/events' / (cid + '.json')),
                                 'files': {name: read_json(folder / name)
                                           for name in ('applied.json', 'assessment.json', 'change.json')},
                                 'absent': ['index_reports.json']})
        # An event without a line: a runner ended between writing the event and appending it. The event is
        # written here by hand, as a replay reads one.
        self.event('vhand', 'review', comprehensive(concerns=[
            {'id': 'c1', 'proof_versions': {'Small.root': 0}, 'reason': 'A boundary case needs checking.', 'evidence': 'The case n = 0.'}]))
        self.assertEqual(self.names(), [cid + '.json'])
        model, read = self.reading()
        self.assertEqual((read, list(model['concerns'])), (1, ['vhand/c1']))

        def start():
            # A runner as `run` starts it. Only the pass is stood in for, and it ends the runner at once.
            runner = runtime.Runner(self.instance, self.skill)
            with patch.object(runner, 'tick', return_value=True), patch('builtins.print'):
                runner.run()
            return runner

        start()
        self.assertEqual(self.names(), [cid + '.json', 'vhand.json'])
        self.assertEqual(self.lines()[1]['files'], {'assessment.json': read_json(self.instance / 'knowledge/reviews/vhand/assessment.json')})
        self.assertEqual(self.reading(), (model, 0))
        # A runner that finds every event in the file adds nothing.
        start()
        self.assertEqual(self.names(), [cid + '.json', 'vhand.json'])
        # An instance whose file is gone has it written whole at the next start.
        self.carried().unlink()
        start()
        self.assertEqual(self.names(), [cid + '.json', 'vhand.json'])
        self.assertEqual(self.reading(), (model, 0))

    def test_a_reader_inside_a_publication_has_the_research_from_before_it_with_the_file_as_without(self):
        # The runner writes the event of a publication, appends it to its copy of the events and only then puts
        # the publication's index in place. It ends here before the index is in place. A reader that comes then
        # finds the event listed and the index from before it, and has the research as it stood before the
        # publication (knowledge.in_canon), whether it takes the event from the runner's copy or from the folder.
        before = replay(self.instance)
        folder = self.candidate(modules={'Small/Parts.lean': module_text(theorem('sumZero', SUM_ZERO))},
                                records={'Small/sumZero.md': record_text('The empty sum is zero.', weight='unit',
                                                                         proof='A sum without terms is zero.')})
        ended = RuntimeError('simulated end of the runner')
        with patch('runner.Runner.install_canon', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.publish(folder)
        [event] = self.events()
        self.assertEqual((event['kind'], event['sequence'], self.names()), ('change', 1, [event['id'] + '.json']))
        inside, read = self.reading()
        self.assertEqual((read, inside['sequence'], 'Small.sumZero' in inside['elements']), (0, 0, False))
        self.assertEqual(inside, before)
        whole = self.carried().read_bytes()
        self.carried().unlink()
        self.assertEqual(self.reading(), (before, 1))
        self.carried().write_bytes(whole)
        # The runner that follows carries the publication to its end. It finds the event written and does not
        # append it a second time.
        self.drain(runtime.Runner(self.instance, self.skill))
        self.assertEqual(self.names(), [event['id'] + '.json'])
        after, read = self.reading()
        self.assertEqual((read, after['sequence'], after['elements']['Small.sumZero']['standing']), (0, 1, 'accepted'))
        self.carried().unlink()
        self.assertEqual(self.reading(), (after, 1))

    def test_a_publication_goes_on_when_the_runner_s_copy_of_the_events_cannot_be_written(self):
        # Nothing the runner does next depends on the file, so a write of it that fails is left in status for
        # the operator and the publication is carried to its end (Runner.carry_events).
        with patch('runner.carry_events', side_effect=PermissionError(13, 'Permission denied')) as asked:
            cid, engine = self.note('The sum grows by one odd number at a time.')
        self.assertEqual(asked.call_args.args, (engine.instance, [cid + '.json']))
        self.assertIn('runner/events.jsonl was not written', read_json(self.instance / 'runner/state.json')['last_error']['error'])
        self.assertFalse(self.carried().exists())
        model, read = self.reading()
        self.assertEqual((read, model['sequence'], list(model['changes'])), (1, 1, [cid]))

    def test_an_error_of_the_copy_at_a_runner_s_start_is_saved_at_once_and_dated_after_the_start_record(self):
        # A runner adds the events its copy lacks before its first pass (Runner.run), and a pass saves the
        # state only once something in it has changed, while status reads the saved state. So the error of a
        # write that fails there is saved where it is recorded. Its time is later than the `at` of the start
        # record, because the operator tells what the present runner recorded from what an earlier runner
        # left by comparing the two (reference/operations.md). The write and the pass are stood in for, and
        # the clock shows a later second each time it is read.
        runner = runtime.Runner(self.instance, self.skill)
        seconds = [1000.0]

        def clock():
            seconds[0] += 1.0
            return seconds[0]

        with patch('runner.carry_events', side_effect=PermissionError(13, 'Permission denied')) as asked, \
                patch('runner.time.time', side_effect=clock), \
                patch.object(runner, 'tick', return_value=True), patch('builtins.print'):
            runner.run()
        self.assertEqual(asked.call_args.args, (runner.instance, None))
        error = read_json(self.instance / 'runner/state.json')['last_error']
        self.assertIn('runner/events.jsonl was not written', error['error'])
        self.assertGreater(error['at'], read_json(self.instance / 'runner/process.json')['at'])


class ReviewedCandidateTests(PublicationCase):
    """What the runner does with a candidate when its review ends: Runner.finish and the paths from it."""

    def candidate_pipeline(self):
        """A pipeline at review: the producer holds the whole root, the peer's candidate is frozen, and the
        review has written an assessment that confirms and accepts the informal proof.

        The peer's output is prepared once for the test process (InstanceCase.scenario) and stands in each
        test's instance as the output folder of the session speer."""
        def build():
            folder = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
            shutil.copytree(folder, self.instance / 'sessions/speer/output')

        self.scenario('prepared sketch', build)
        engine = runtime.Runner(self.instance, self.skill)
        producer = engine.producer('attempt')
        pid = engine.state['jobs'][producer]['pipeline']
        engine.state['pipelines'][pid].update(producer='sauthor', peer='speer', review='sreview', stage='review')
        engine.state['jobs'][producer]['status'] = 'done'
        engine.session_dir('sauthor').mkdir(parents=True)
        write_json(engine.session_dir('sauthor') / 'declaration.json', ROOT_WORK)
        peer = engine.session_dir('speer')
        candidate = peer / 'candidate'
        shutil.copytree(peer / 'output', candidate)
        task = {'kind': 'candidate', 'candidate': str(candidate), 'candidate_hashes': runtime.tree_hashes(candidate),
                'peer': str(peer), 'source': str(engine.session_dir('sauthor'))}
        jid = engine.enqueue('review', task, pid, pid + ':review')
        session = self.session(engine, 'sreview', 'review', jid, task, pid)
        write_json(session / 'output/assessment.json', self.verdicts(candidate))
        (session / 'output/feedback.md').write_text('Independent assessment.', encoding='utf-8')
        engine.state['jobs'][jid].update(status='running', session='sreview')
        engine.save()
        return engine, engine.state['jobs'][jid]

    def finish_replacement_review(self, engine, job, sid='sreplacement'):
        folder = self.session(engine, sid, 'review', job['id'], job['task'], job['pipeline'], started_at=2)
        shutil.copytree(engine.session_dir('sreview') / 'output', folder / 'output', dirs_exist_ok=True)
        job.update(status='running', session=sid)
        engine.state['pipelines'][job['pipeline']]['review'] = sid
        engine.finish(sid, engine.state['sessions'][sid])
        self.drain(engine)

    def test_review_finish_publishes_the_unchanged_assigned_candidate(self):
        engine, job = self.candidate_pipeline()
        self.assertEqual(check_session(engine.session_dir('sreview')), [])
        # The review compiled the candidate itself; what that compile found is published with its assessment.
        with patch('builtins.print'):
            self.assertEqual(verify(engine.session_dir('sreview'), 64, 120), 0)
        compiled = read_json(engine.session_dir('sreview') / 'work/verify/outcome.json')
        # A script of the candidate that the review ran where it stands left Python's cache in the candidate. That
        # is no change to the candidate: the transport check removes the cache, and the review is published.
        cache = Path(job['task']['candidate']) / 'evidence/Small/root/__pycache__/sums.cpython-312.pyc'
        write(cache, 'The compiled form of a module.')
        # A script that the review ran in its own output left the same there. The output is published whole,
        # and the runner removes the cache from the published folder before the commit: the list of that folder
        # below holds no such entry.
        write(engine.session_dir('sreview') / 'output/__pycache__/tally.cpython-312.pyc', 'The compiled form of a module.')
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.drain(engine)
        self.assertFalse(cache.parent.exists())
        [event] = self.events()
        self.assertEqual((event['kind'], event['session'], event['producer_role']), ('change', 'sreview', 'attempt'))
        self.assertEqual((job['status'], job['record']), ('done', event['id']))
        # A closed job no longer carries the hash of each file of its candidate (Runner.close).
        self.assertNotIn('candidate_hashes', job['task'])
        self.assertEqual(engine.state['sessions']['sreview']['status'], 'integrated')
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'done')
        self.assertEqual(self.root_declaration(), SKETCH)
        self.assertEqual((self.canon().records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
        published = self.instance / 'knowledge' / event['folder']
        self.assertEqual(read_json(published / 'provenance.json'),
                         {'producer_session': 'sauthor', 'peer_session': 'speer', 'review_session': 'sreview',
                          'pipeline': job['pipeline']})
        self.assertEqual((published / 'feedback.md').read_text(encoding='utf-8'), 'Independent assessment.')
        self.assertEqual(sorted(p.name for p in published.iterdir()),
                         ['applied.json', 'assessment.json', 'change.json', 'feedback.md', 'provenance.json', 'verify.json'])
        self.assertEqual(read_json(published / 'verify.json'), compiled)
        self.assertEqual((compiled['ok'], compiled['replaced']), (True, ['Small.root']))
        self.assertEqual(replay(self.instance)['root_state'], 'informal_proved')

    def test_a_producers_declaration_that_cannot_be_read_leaves_the_reviewed_candidate_in_the_queue(self):
        # Preparing the publication of a change reads the question its producer held from that session's
        # declaration. A declaration that does not parse fails that read, on which the runner ends and saves
        # its state (Runner.run). The reviewed candidate still waits in the queue of that state, where the
        # next runner finds it.
        engine, job = self.candidate_pipeline()
        (engine.session_dir('sauthor') / 'declaration.json').write_text('{not json', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Expecting property name'):
            engine.finish('sreview', engine.state['sessions']['sreview'])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(engine.state['publish_queue'], [{'session': 'sreview', 'job': job['id'], 'kind': 'change'}])
        self.assertEqual(engine.state['sessions']['sreview']['status'], 'publishing')

    def test_review_finish_retries_instead_of_publishing_a_changed_candidate(self):
        engine, job = self.candidate_pipeline()
        before = self.canon_bytes()
        candidate = Path(job['task']['candidate'])
        (candidate / 'records/Small/root.md').write_text('A different argument after assignment.', encoding='utf-8')
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.assertEqual((job['status'], job['retries'], job['last_error']),
                         ('pending', 1, 'candidate changed after review assignment'))
        self.assertEqual(engine.state['sessions']['sreview']['status'], 'failed')
        self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'review')
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(self.events(), [])
        self.assertEqual(self.canon_bytes(), before)
        # The peer's own output still has the assigned bytes, so the review is assigned a restored copy,
        # and the damaged folder is kept as it was found.
        restored = Path(job['task']['candidate'])
        self.assertNotEqual(restored, candidate)
        self.assertIn(str(engine.session_dir('sreview')), job['task']['previous_partial_sessions'])
        self.assertEqual(runtime.tree_hashes(restored), job['task']['candidate_hashes'])
        self.assertEqual((candidate / 'records/Small/root.md').read_text(encoding='utf-8'),
                         'A different argument after assignment.')
        self.finish_replacement_review(engine, job)
        self.assertEqual(job['status'], 'done')
        [event] = self.events()
        self.assertEqual((self.canon().records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
        self.assertEqual(self.root_declaration(), SKETCH)

    def test_publication_restart_rechecks_the_copied_candidate(self):
        engine, job = self.candidate_pipeline()
        before = self.canon_bytes()
        self.assertEqual(check_session(engine.session_dir('sreview')), [])
        engine.prepare_publication('sreview', job, 'change')
        candidate = Path(job['task']['candidate'])
        (candidate / 'replace/0.lean').write_text(PAIRING, encoding='utf-8')
        recovered = runtime.Runner(self.instance, self.skill)
        recovered.publish()
        job = recovered.state['jobs'][job['id']]
        self.assertIsNone(recovered.state['publication'])
        self.assertEqual((job['status'], job['last_error']), ('pending', 'candidate changed after review assignment'))
        self.assertEqual(recovered.state['sessions']['sreview']['status'], 'failed')
        self.assertIsNone(recovered.state['sessions']['sreview']['record'])
        self.assertEqual(self.events(), [])
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(self.leftovers(), [])
        restored = Path(job['task']['candidate'])
        self.assertNotEqual(restored, candidate)
        self.assertEqual(runtime.tree_hashes(restored), job['task']['candidate_hashes'])
        self.assertEqual((candidate / 'replace/0.lean').read_text(encoding='utf-8'), PAIRING)
        self.finish_replacement_review(recovered, job)
        self.assertEqual(job['status'], 'done')
        self.assertEqual(len(self.events()), 1)
        self.assertEqual(self.root_declaration(), SKETCH)

    def interrupt_and_edit_proof(self, target, stage):
        engine, job = self.candidate_pipeline()
        before = self.canon_bytes()
        engine.prepare_publication('sreview', job, 'change')
        with patch(target, side_effect=RuntimeError('publication paused')), self.assertRaisesRegex(
                RuntimeError, 'publication paused'):
            self.drain(engine)
        self.assertEqual(read_json(engine.state_path)['publication']['stage'], stage)
        proof = Path(job['task']['candidate']) / 'records/Small/root.md'
        original = proof.read_bytes()
        proof.write_bytes(original.replace(b'By induction', b'By strong induction'))
        self.assertNotEqual(proof.read_bytes(), original)
        return runtime.Runner(self.instance, self.skill), job, proof, original, before

    def check_retry_after_proof_edit(self, target, stage):
        recovered, job, proof, _, before = self.interrupt_and_edit_proof(target, stage)
        recovered.publish()
        review = recovered.state['jobs'][job['id']]
        self.assertEqual((review['status'], review['last_error']), ('pending', runtime.CANDIDATE_CHANGED))
        restored = Path(review['task']['candidate'])
        self.assertNotEqual(restored, Path(job['task']['candidate']))
        self.assertEqual(runtime.tree_hashes(restored), job['task']['candidate_hashes'])
        self.assertIn(b'By strong induction', proof.read_bytes())
        self.assertEqual(self.events(), [])
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(self.leftovers(), [])
        self.finish_replacement_review(recovered, review)
        self.assertEqual((self.canon().records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
        self.assertEqual(len(self.events()), 1)

    def test_restart_before_check_rechecks_the_written_proof(self):
        self.check_retry_after_proof_edit('runner.check_applied', 'check')

    def test_restart_before_publication_rechecks_the_written_proof(self):
        self.check_retry_after_proof_edit('runner.rename_directory', 'commit')

    def test_restart_after_publication_waits_for_the_assigned_proof(self):
        recovered, _, proof, original, _ = self.interrupt_and_edit_proof('runner.apply_written', 'commit')
        publication = recovered.state['publication']
        before = self.canon_bytes()
        with self.assertRaisesRegex(RuntimeError, 'changed after review'):
            recovered.publish()
        self.assertIs(recovered.state['publication'], publication)
        self.assertEqual(self.canon_bytes(), before)
        self.assertIn(b'By strong induction', proof.read_bytes())
        proof.write_bytes(original)
        self.drain(recovered)
        self.assertEqual((self.canon().records / 'Small/root.md').read_text(encoding='utf-8'), ROOT_RECORD)
        self.assertEqual(len(self.events()), 1)
        self.assertEqual(self.leftovers(), [])

    def test_a_failed_restoration_before_publication_leaves_the_review_to_be_collected_again(self):
        # The candidate changed after its review ended, and the copy that would restore it from the peer's
        # output fails. The runner ends on that failure and saves its state (Runner.run). In that state the
        # review no longer waits for a publication, so the next runner collects its session again, meets the
        # changed candidate in the transport check and restores it for a fresh review.
        engine, job = self.candidate_pipeline()
        engine.prepare_publication('sreview', job, 'change')
        candidate = Path(job['task']['candidate'])
        (candidate / 'replace/0.lean').write_text(PAIRING, encoding='utf-8')
        with patch('runner.rename_directory', side_effect=PermissionError('injected persistent failure')), \
                patch('runner.traceback.print_exc'), patch('builtins.print'), \
                self.assertRaisesRegex(PermissionError, 'injected persistent failure'):
            engine.run()
        saved = read_json(self.instance / 'runner/state.json')
        self.assertEqual(saved['last_error']['error'], 'injected persistent failure')
        self.assertIsNone(saved['publication'])
        self.assertEqual(saved['jobs'][job['id']]['status'], 'running')
        recovered = runtime.Runner(self.instance, self.skill)
        recovered.collect()
        self.assertEqual(recovered.state['sessions']['sreview']['status'], 'failed')
        job = recovered.state['jobs'][job['id']]
        self.assertEqual((job['status'], job['last_error']), ('pending', 'candidate changed after review assignment'))
        restored = Path(job['task']['candidate'])
        self.assertNotEqual(restored, candidate)
        self.assertEqual(runtime.tree_hashes(restored), job['task']['candidate_hashes'])
        self.assertEqual(self.events(), [])

    def test_restart_replaces_stale_stages_that_hold_a_read_only_file(self):
        # copytree keeps a read-only flag, which Git gives its object files, and Windows refuses to
        # delete a read-only file. The stages an interrupted publication left are still replaced, and
        # the restart completes the same publication from the frozen candidate.
        engine, job = self.candidate_pipeline()
        engine.prepare_publication('sreview', job, 'change')
        identity = engine.state['publication']['event']['id']
        for name in ('stage-', 'event-'):
            stored = self.instance / 'runner' / (name + identity) / 'evidence/repo/.git/objects/ab/cdef'
            stored.parent.mkdir(parents=True)
            stored.write_bytes(b'A Git object')
            os.chmod(stored, stat.S_IREAD)
        recovered = runtime.Runner(self.instance, self.skill)
        self.drain(recovered)
        self.assertIsNone(recovered.state['publication'])
        self.assertEqual(recovered.state['jobs'][job['id']]['status'], 'done')
        self.assertEqual(self.leftovers(), [])
        [event] = self.events()
        self.assertEqual(event['id'], identity)
        self.assertFalse((self.instance / 'knowledge' / event['folder'] / 'evidence').exists())
        self.assertFalse((self.canon().lean / 'evidence').exists())
        self.assertEqual(self.root_declaration(), SKETCH)

    def test_changed_candidate_and_changed_peer_output_return_to_peer_then_publish(self):
        engine, job = self.candidate_pipeline()
        candidate = Path(job['task']['candidate'])
        for folder in (candidate, candidate.parent / 'output'):
            (folder / 'records/Small/root.md').write_text('Changed retained bytes.', encoding='utf-8')
        engine.finish('sreview', engine.state['sessions']['sreview'])
        pipeline = engine.state['pipelines'][job['pipeline']]
        self.assertEqual((job['status'], pipeline['stage']), ('cancelled', 'peer'))
        self.assertNotIn('candidate_hashes', job['task'])
        peer_job = next(j for j in engine.state['jobs'].values() if j['role'] == 'peer')
        self.assertEqual(peer_job['status'], 'pending')
        self.assertEqual(peer_job['task']['previous_error'], 'candidate changed after review assignment')
        self.assertIn(str(candidate.parent), peer_job['task']['previous_partial_sessions'])
        self.assertEqual(peer_job['task']['work'], {'objective': 'Prove the root.', 'investigation': 'An induction on n.',
                                                    'elements': ['Small.root'], 'session': 'sauthor'})
        self.assertEqual((candidate / 'records/Small/root.md').read_text(encoding='utf-8'), 'Changed retained bytes.')
        self.assertEqual(self.events(), [])
        # The new peer develops a candidate of its own on the current canon.
        peer = self.session(engine, 'snewpeer', 'peer', peer_job['id'], peer_job['task'], pipeline['id'], started_at=2)
        (peer / 'output').rmdir()
        developed = self.candidate(replace={'Small.root': PAIRING}, records={'Small/root.md': ROOT_RECORD})
        developed.rename(peer / 'output')
        peer_job.update(status='running', session='snewpeer')
        pipeline['peer'] = 'snewpeer'
        self.examined(peer)
        engine.finish('snewpeer', engine.state['sessions']['snewpeer'])
        review_job = next(j for j in engine.state['jobs'].values()
                          if j['role'] == 'review' and j['status'] == 'pending')
        self.assertNotEqual(review_job['id'], job['id'])
        self.assertEqual(Path(review_job['task']['candidate']), peer / 'candidate')
        self.assertEqual(review_job['task']['candidate_hashes'], runtime.tree_hashes(peer / 'output'))
        self.assertEqual(review_job['task']['replacements'], ['Small.root'])
        # A replacement for an interrupted review of the new candidate receives that review's partial
        # work, not the assessment of the damaged candidate the new peer replaced.
        cut = self.session(engine, 'sinterrupted', 'review', review_job['id'], review_job['task'], pipeline['id'],
                           started_at=2, exit_code=1)
        review_job.update(status='running', session='sinterrupted')
        engine.finish('sinterrupted', engine.state['sessions']['sinterrupted'])
        self.assertEqual((review_job['status'], review_job['task']['previous_partial_sessions']),
                         ('pending', [str(cut)]))
        self.finish_replacement_review(engine, review_job)
        self.assertEqual(pipeline['stage'], 'done')
        [event] = self.events()
        self.assertEqual(self.root_declaration(), PAIRING)
        self.assertEqual(read_json(self.instance / 'knowledge' / event['folder'] / 'provenance.json')['peer_session'],
                         'snewpeer')

    def test_a_producers_declaration_that_cannot_be_read_leaves_the_review_to_be_collected_again(self):
        # A replacement peer is assigned the description of the work and the question that the producer's declaration
        # records.
        # A declaration that does not parse fails that read, on which the runner ends and saves its state
        # (Runner.run). Nothing of the handover has been made in that state, so once the file is repaired the
        # next runner collects the review again and hands the work to a new peer.
        engine, job = self.candidate_pipeline()
        candidate = Path(job['task']['candidate'])
        for folder in (candidate, candidate.parent / 'output'):
            (folder / 'records/Small/root.md').write_text('Changed retained bytes.', encoding='utf-8')
        declaration = engine.session_dir('sauthor') / 'declaration.json'
        declaration.write_text('{not json', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Expecting property name'):
            engine.finish('sreview', engine.state['sessions']['sreview'])
        pipeline = engine.state['pipelines'][job['pipeline']]
        self.assertEqual((engine.state['sessions']['sreview']['status'], job['status'], pipeline['stage']),
                         ('running', 'running', 'review'))
        self.assertFalse([j for j in engine.state['jobs'].values() if j['role'] == 'peer'])
        engine.save()
        write_json(declaration, ROOT_WORK)
        recovered = runtime.Runner(self.instance, self.skill)
        recovered.finish('sreview', recovered.state['sessions']['sreview'])
        self.assertEqual(recovered.state['jobs'][job['id']]['status'], 'cancelled')
        [peer_job] = [j for j in recovered.state['jobs'].values() if j['role'] == 'peer']
        self.assertEqual((peer_job['status'], peer_job['task']['work']['objective']), ('pending', 'Prove the root.'))

    def test_interrupted_review_does_not_apply_a_structurally_usable_assessment(self):
        engine, job = self.candidate_pipeline()
        before = self.canon_bytes()
        session = engine.state['sessions']['sreview']
        folder = engine.session_dir('sreview')
        verdict = read_json(folder / 'output/assessment.json')
        for publish in (True, False):
            verdict['publish'] = publish
            write_json(folder / 'output/assessment.json', verdict)
            for code, refusal in ((1, None), (None, None),
                                  (0, {'reason': 'usage_limit'})):
                with self.subTest(publish=publish, exit_code=code, refusal=refusal):
                    self.assertEqual(check_session(folder), [])
                    session.update(status='running', exit_code=code, refusal=refusal)
                    job.update(status='running', session='sreview')
                    engine.finish('sreview', session)
                    self.assertEqual((session['status'], job['status']), ('failed', 'pending'))
                    self.assertEqual(engine.state['pipelines'][job['pipeline']]['stage'], 'review')
                    self.assertIn(str(folder), job['task']['previous_partial_sessions'])
                    self.assertIsNone(engine.state['publication'])
                    self.assertEqual(engine.state['publish_queue'], [])
                    self.assertEqual(self.events(), [])
                    self.assertEqual(self.canon_bytes(), before)
                    self.assertFalse(engine.archive_due)

    def test_an_excluded_candidate_changes_nothing_and_leaves_the_board(self):
        engine, job = self.candidate_pipeline()
        before = self.canon_bytes()
        pipeline = engine.state['pipelines'][job['pipeline']]
        self.assertEqual([row['elements'] for row in board(self.instance, engine.state)], [['Small.root']])
        session = engine.session_dir('sreview')
        verdict = read_json(session / 'output/assessment.json')
        verdict.update(publish=False, reason='No useful material: the argument restates the statement.')
        verdict['elements'][0].update(correct='not_confirmed', accepted=False,
                                      reason='The argument does not establish the statement.')
        write_json(session / 'output/assessment.json', verdict)
        self.assertEqual(check_session(session), [])
        reviewer = engine.state['sessions']['sreview']
        engine.finish('sreview', reviewer)
        self.assertEqual((reviewer['status'], job['status'], pipeline['stage']),
                         ('integrated', 'done', 'done'))
        self.assertNotIn('candidate_hashes', job['task'])
        self.assertTrue(reviewer['rejected'])
        self.assertIsNone(pipeline['record'])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(engine.state['publish_queue'], [])
        self.assertEqual(self.events(), [])
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(list((self.instance / 'knowledge/changes').iterdir()), [])
        self.assertEqual(git(self.instance, 'log', '--format=%s').splitlines(), ['Initialize autonomous mathematical research'])
        self.assertEqual(replay(self.instance)['root_state'], 'unresolved')
        self.assertEqual(board(self.instance, engine.state), [])
        recovered = runtime.Runner(self.instance, self.skill)
        self.assertEqual(board(self.instance, recovered.state), [])
        self.assertEqual(recovered.state['jobs'][job['id']]['status'], 'done')

    def test_review_output_cannot_collide_with_the_files_publication_adds(self):
        # Publication adds change.json, applied.json, provenance.json and verify.json to the copied review output.
        # It removes the top-level file or folder named index_reports.json even if the peer supplied no reports.
        engine, _ = self.candidate_pipeline()
        output = engine.session_dir('sreview') / 'output'
        self.assertEqual(check_session(output.parent), [])
        for name, directory in (('change.json', False), ('Change.JSON', False), ('applied.json', False),
                                ('applied.json', True), ('provenance.json', False), ('PROVENANCE.JSON', False),
                                ('verify.json', False), ('verify.json', True),
                                ('index_reports.json', False), ('index_reports.json', True),
                                ('INDEX_REPORTS.JSON', False), ('INDEX_REPORTS.JSON', True)):
            with self.subTest(name=name, directory=directory):
                path = output / name
                if directory:
                    path.mkdir()
                else:
                    path.write_text('Notes of the review.', encoding='utf-8')
                try:
                    errors = check_session(output.parent)
                    self.assertTrue(errors, 'a review file named ' + name + ' was accepted')
                    self.assertIn('reserves', errors[0])
                finally:
                    path.rmdir() if directory else path.unlink()
        # The same names deeper in the output collide with nothing.
        (output / 'notes').mkdir()
        (output / 'notes/change.json').write_text('Notes of the review.', encoding='utf-8')
        self.assertEqual(check_session(output.parent), [])

    def test_a_comprehensive_review_is_published_as_it_was_written_and_changes_no_canon_file(self):
        engine = runtime.Runner(self.instance, self.skill)
        before = self.canon_bytes()
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': [], 'requested_elements': ['Small.root'],
                'purpose': 'Operator requested renewed examination.'}
        jid = engine.enqueue('review', task, key='operator:request1')
        session = self.session(engine, 'sexamine', 'review', jid, task, None)
        assessment = {'feedback': 'feedback.md', 'concerns': [],
                      'findings': [{'concerns': [], 'status': 'undetermined', 'validates': [], 'invalidates': [],
                                    'reason': 'The statement of the root was read against its Lean form; nothing was found.'}]}
        write_json(session / 'output/assessment.json', assessment)
        (session / 'output/feedback.md').write_text('Traced the root to its definitions.', encoding='utf-8')
        engine.state['jobs'][jid].update(status='running', session='sexamine')
        engine.save()
        self.assertEqual(check_session(session), [])
        engine.finish('sexamine', engine.state['sessions']['sexamine'])
        self.drain(engine)
        [event] = self.events()
        self.assertEqual((event['kind'], event['sequence'], event['session']), ('review', 1, 'sexamine'))
        self.assertEqual(event['folder'], 'reviews/' + event['id'])
        published = self.instance / 'knowledge' / event['folder']
        self.assertEqual(sorted(p.name for p in published.iterdir()), ['assessment.json', 'feedback.md'])
        self.assertEqual(read_json(published / 'assessment.json'), assessment)
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(git(self.instance, 'log', '--format=%s').splitlines()[0], 'Publish ' + event['id'])
        self.assertEqual((engine.state['jobs'][jid]['status'], engine.state['jobs'][jid]['record']), ('done', event['id']))
        model = replay(self.instance)
        self.assertEqual(model['elements']['Small.root']['findings'], [])
        self.assertEqual([finding['source'] for finding in model['findings']], [event['id']])


class OrganizerTests(PublicationCase):
    def organizer(self, engine, batch=()):
        """An organizer session as the runner launched it, with its output folder still empty."""
        sid = runtime.uid('s')
        task = {'batch': list(batch), 'batch_frozen': True}
        key = engine.enqueue('organizer', task)
        folder = self.session(engine, sid, 'organizer', key, task, None)
        engine.state['jobs'][key].update(status='running', session=sid)
        engine.save()
        return sid, folder / 'output'

    def finish(self, engine, sid):
        """What the runner does when the organizer's session has ended."""
        folder = engine.session_dir(sid)
        if not (folder / 'work/examinations/1/report.md').is_file():
            self.examined(folder)
        engine.finish(sid, engine.state['sessions'][sid])
        self.drain(engine)
        return engine.state['jobs'][engine.state['sessions'][sid]['job']]

    def test_an_agreement_the_organizer_proves_in_lean_enters_as_accepted_without_review(self):
        engine = runtime.Runner(self.instance, self.skill)
        sid, output = self.organizer(engine)
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'merge_questions': []})
        write_json(output / 'change.json', {'title': 'The square as a definition',
                                            'description': 'A definition of the square and its agreement with the sum at zero.'})
        write(output / 'lean/Small/Square.lean', module_text('''/-- The square of `n`. -/
def square (n : Nat) : Nat := n * n

/-- The sum of no odd numbers is the square of zero. -/
theorem oddSum_zero_square : oddSum 0 = square 0 := by
  rfl'''))
        write(output / 'records/Small/square.md', record_text('The square of a natural number.'))
        write(output / 'records/Small/oddSum_zero_square.md',
              record_text('At zero the sum of odd numbers and the square agree.', proof='Both sides are zero.'))
        receipt = self.prepare(output, role='organizer')
        self.assertEqual(receipt['added'], ['Small.oddSum_zero_square', 'Small.square'])
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        [event] = self.events()
        oid = event['id']
        self.assertEqual((event['kind'], event['folder'], event['sequence'], job['record']),
                         ('organization', 'organizations/' + oid, 1, oid))
        published = self.instance / 'knowledge' / event['folder']
        self.assertEqual(sorted(p.name for p in published.iterdir()), ['applied.json', 'change.json', 'organization.json'])
        self.assertEqual(read_json(published / 'applied.json'),
                         {'added': ['Small.oddSum_zero_square', 'Small.square'], 'replaced': [],
                          'records': ['Small.oddSum_zero_square', 'Small.square'], 'retired': []})
        canon = self.canon()
        self.assertTrue((canon.lean / 'Small/Square.lean').is_file())
        self.assertTrue((canon.records / 'Small/square.md').is_file())
        self.assertEqual(canon.load_index()['revision'], 1)
        self.assertEqual(set(read_json(canon.root / 'records.json')), set(canon.load_index()['entries']))
        model = replay(self.instance)
        agreement = model['elements']['Small.oddSum_zero_square']
        # Lean's check stands for the judgment of correctness, and the two acceptance considerations are not asked.
        self.assertEqual((agreement['standing'], agreement['settled'], agreement['formal']), ('accepted', True, True))
        self.assertEqual((agreement['verdict']['correct'], agreement['verdict']['accepted'], agreement['verdict']['change']),
                         ('confirmed', True, oid))
        # The definition has no proof for Lean's check to stand for: it has no standing, and its verdict says so.
        square = model['elements']['Small.square']
        self.assertEqual((square['standing'], square['verdict']['correct'], square['verdict']['accepted'],
                          square['verdict']['change']), (None, 'not_applicable', False, oid))
        for element in (agreement, square):
            shown = view(self.instance, model, element['name']).splitlines()
            self.assertIn(f"verdict       for statement {element['statement_hash']}: added by the organizer ({oid})",
                          shown)
            self.assertIn('              ' + element['verdict']['reason'], shown)
        self.assertEqual(git(self.instance, 'log', '--format=%s').splitlines()[0], 'Publish ' + oid)
        self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
        self.assertEqual(self.leftovers(), [])

    def test_an_addition_that_is_not_proved_in_lean_is_refused_when_prepared_and_again_at_publication(self):
        engine = runtime.Runner(self.instance, self.skill)
        before = self.canon_bytes()
        sid, output = self.organizer(engine)
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'merge_questions': []})
        write_json(output / 'change.json', {'title': 'An identity', 'description': 'The sum at zero.'})
        write(output / 'lean/Small/Zero.lean', ZERO.replace('  rfl', '  sorry'))
        write(output / 'records/Small/oddSum_zero.md', record_text('The sum of no odd numbers is zero.',
                                                                  proof='The sum is empty.'))
        receipt = self.prepare(output, role='organizer', expect_ok=False)
        # An identity that the organizer cannot prove in Lean it does not establish; it belongs to an attempt.
        self.assertEqual(receipt['errors'], ['Small.oddSum_zero is not proved in Lean from the allowed axioms: sorryAx'])
        errors = check_session(output.parent)
        self.assertEqual(len(errors), 1)
        self.assertIn('prepare reported errors: Small.oddSum_zero is not proved in Lean', errors[0])
        # The runner makes the same check itself: with a receipt that claims success the change is still
        # refused, the canon stays as it was, and the work goes to a replacement organizer with the reason.
        write_json(output / 'prepared.json', {**receipt, 'ok': True, 'errors': []})
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        job = self.finish(engine, sid)
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertIn('could not be published on the current canon', job['last_error'])
        self.assertIn('Small.oddSum_zero is not proved in Lean from the allowed axioms: sorryAx', job['last_error'])
        self.assertEqual(job['task']['previous_partial_sessions'], [str(output.parent)])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(self.events(), [])
        self.assertEqual(self.canon_bytes(), before)
        self.assertEqual(self.leftovers(), [])

    def test_a_rearrangement_that_changes_a_statement_or_drops_an_element_is_refused(self):
        engine = runtime.Runner(self.instance, self.skill)
        sid, output = self.organizer(engine)
        write_json(output / 'change.json', {'title': 'Rearranged modules', 'description': 'The root in another form.'})
        cases = (
            ({'batch': [], 'merge_questions': []},
             {'rewrite/lean/Small/Root.lean': ROOT.replace('oddSum n = n * n', 'n * n = oddSum n')},
             'Small.root (theorem): the text of the declaration is changed, and its statement hash is'),
            ({'batch': [], 'merge_questions': [], 'delete': ['Small.Root']}, {},
             'declarations disappeared from the canon: Small.root'),
        )
        for organization, files, message in cases:
            with self.subTest(message=message):
                shutil.rmtree(output / 'rewrite', ignore_errors=True)
                write_json(output / 'organization.json', {**PASS, **organization})
                for name, text in files.items():
                    write(output / name, text)
                receipt = self.prepare(output, role='organizer', expect_ok=False)
                self.assertFalse(receipt['ok'])
                self.assertIn(message, '\n'.join(receipt['errors']))
                self.assertIn('prepare reported errors', check_session(output.parent)[0])

    def moved_theorem(self, proved_again=False):
        """An organizer's prepared change that moves a theorem to another module and leaves its text as it is. The
        statement has a binder without a name, which Lean names after the module, so its statement hash changes
        with the move and the hash of its term does not. Returns the runner, the session, its output folder and
        the receipt.

        With `proved_again` the canon also holds `Small.halfAgain`, a theorem with the same statement in a module
        that the move leaves alone. Its record says that it proves `Small.halfStep`, and Lean confirmed that when
        it was published."""
        statement = '(n : Nat) [Inhabited Nat] : oddSum (n + 1) = oddSum n + (2 * n + 1)'
        half = theorem('halfStep', statement)
        self.publish(self.candidate(modules={'Small/Step.lean': module_text(half)},
                                    records={'Small/halfStep.md': record_text('The step of the sum.')}))
        if proved_again:
            self.publish(self.candidate(
                modules={'Small/Again.lean': module_text(theorem('halfAgain', statement))},
                records={'Small/halfAgain.md': record_text('The step of the sum by another argument.', weight='unit',
                                                           proof='Unfold the sum once.', proves='Small.halfStep')}))
        engine = runtime.Runner(self.instance, self.skill)
        sid, output = self.organizer(engine)
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'merge_questions': [], 'delete': ['Small.Step']})
        write_json(output / 'change.json', {})
        write(output / 'rewrite/lean/Small/Sums/Step.lean', module_text(half))
        return engine, sid, output, self.prepare(output, role='organizer')

    def test_a_move_that_changes_a_statement_hash_is_reported_and_published(self):
        engine, sid, output, receipt = self.moved_theorem()
        held = Canon(self.instance).load_index()['entries']['Small.halfStep']
        report, = receipt['statement_reports']
        self.assertEqual(report, {
            'declaration': 'Small.halfStep', 'kind': 'theorem', 'module_before': 'Small.Step',
            'module_after': 'Small.Sums.Step', 'source_text': 'unchanged',
            'statement_before': held['statement'], 'statement_after': held['statement'],
            'statement_hash_before': held['statement_hash'], 'statement_hash_after': report['statement_hash_after'],
            'match_hash': 'same', 'relations': []})
        self.assertNotEqual(report['statement_hash_after'], held['statement_hash'])
        # The report is no error: the receipt is in order, and the transport check passes on it.
        self.assertEqual((receipt['ok'], receipt['errors']), (True, []))
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        moved = Canon(self.instance).load_index()['entries']['Small.halfStep']
        self.assertEqual((moved['module'], moved['statement_hash']), ('Small.Sums.Step', report['statement_hash_after']))
        self.assertFalse((Canon(self.instance).lean / 'Small/Step.lean').exists())

    def test_a_statement_report_that_the_receipt_of_an_organizer_does_not_hold_sends_the_change_back(self):
        # A receipt without the key contributes no match. The next organizer gets the report.
        engine, sid, output, receipt = self.moved_theorem()
        write_json(output / 'prepared.json', {key: value for key, value in receipt.items() if key != 'statement_reports'})
        before = self.canon_bytes()
        job = self.finish(engine, sid)
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertIn('could not be published on the current canon', job['last_error'])
        for said in ('The check at the publication reports a changed statement hash. The runner found no match '
                     'for this declaration and new hash in prepared.json. '
                     'Small.halfStep (theorem): the text of the declaration is unchanged, and its statement hash is',
                     'It stands in Small.Step in the canon and in Small.Sums.Step with this change. The hash that '
                     'leaves binder names out (match_hash) is the same in both. Lean prints the statement the same '
                     'way in both: `Small.halfStep (n : Nat) [Inhabited Nat]'):
            self.assertIn(said, job['last_error'])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(self.canon_bytes(), before)

    PAIR = ('same', 'Small.halfAgain', 'Small.halfStep')
    CLAIM = {'claim': 'proves', 'declaration': 'Small.halfAgain', 'target': 'Small.halfStep'}

    def test_a_move_has_lean_answer_again_about_a_claim_of_the_moved_statement_in_its_report(self):
        # `Small.halfAgain` is published as another proof of `Small.halfStep`. The move gives `Small.halfStep` another
        # statement hash, and the answer the index holds to the pair is of the statement as Lean read it before.
        # The build of `prepare` asks Lean about the pair again, and the report of the moved statement holds the
        # claim with Lean's answer. The build of the publication asks about the claims of the change's records
        # alone, here none, and the canon keeps its answer.
        import canon_tool
        with patch('canon_tool.start_build', wraps=canon_tool.start_build) as prepared:
            engine, sid, output, receipt = self.moved_theorem(proved_again=True)
        self.assertEqual(prepared.call_args.args[6], [])
        self.assertEqual(prepared.call_args.kwargs['standing'], [self.PAIR])
        self.assertEqual((receipt['ok'], receipt['errors']), (True, []))
        report, = receipt['statement_reports']
        self.assertEqual((report['declaration'], report['relations']),
                         ('Small.halfStep', [{**self.CLAIM, 'confirmed': True}]))
        with patch('runner.start_build', wraps=runtime.start_build) as published:
            job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertEqual(published.call_args.args[6], [])
        self.assertNotIn('standing', published.call_args.kwargs)
        index = Canon(self.instance).load_index()
        self.assertEqual(index['entries']['Small.halfStep']['module'], 'Small.Sums.Step')
        self.assertIs(index['pairs']['|'.join(self.PAIR)], True)
        self.assertEqual(replay(self.instance)['elements']['Small.halfAgain']['statement_of'], 'Small.halfStep')

    def test_a_move_omits_a_pair_without_an_answer_from_this_build(self):
        import canon_tool
        _, _, output, _ = self.moved_theorem(proved_again=True)
        wait = canon_tool.wait_build

        def unanswered(*arguments, **options):
            outcome = wait(*arguments, **options)
            if outcome is not None:
                del outcome['pairs']['|'.join(self.PAIR)]
            return outcome

        with patch('canon_tool.wait_build', side_effect=unanswered):
            receipt = self.prepare(output, role='organizer')
        report, = receipt['statement_reports']
        self.assertEqual((receipt['ok'], report['relations']), (True, []))

    def test_a_move_after_which_lean_no_longer_confirms_a_claim_is_reported_and_not_refused(self):
        # As above, and Lean does not confirm the pair for the library with the move. The stand-in compiler reads
        # a text the same way in every module, so the answer of the build is changed here. The change is not
        # refused: the report of the moved statement says that Lean does not confirm the claim, and the change
        # is published as the organizer prepared it. Its build asks nothing about the pair, so the canon keeps
        # the answer Lean gave when the claim entered it, and the record that makes the claim stays as it is.
        import canon_tool
        engine, sid, output, receipt = self.moved_theorem(proved_again=True)
        key, wait = '|'.join(self.PAIR), canon_tool.wait_build

        def denied(*arguments, **options):
            outcome = wait(*arguments, **options)
            if outcome is not None:
                outcome['pairs'][key] = False
            return outcome

        with patch('canon_tool.wait_build', side_effect=denied):
            receipt = self.prepare(output, role='organizer')
        self.assertEqual((receipt['ok'], receipt['errors']), (True, []))
        report, = receipt['statement_reports']
        self.assertEqual((report['declaration'], report['relations']),
                         ('Small.halfStep', [{**self.CLAIM, 'confirmed': False}]))
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertIs(Canon(self.instance).load_index()['pairs'][key], True)
        self.assertEqual(replay(self.instance)['elements']['Small.halfAgain']['statement_of'], 'Small.halfStep')
        self.assertIn('proves: Small.halfStep',
                      (Canon(self.instance).records / 'Small/halfAgain.md').read_text(encoding='utf-8'))

    def test_a_move_that_changes_the_statement_hash_of_the_root_is_refused_when_prepared_and_at_publication(self):
        # The root of this instance has a binder without a name, so its statement hash is another in another
        # module, as that of the theorem above is. An organizer moves the root's module and leaves its text as it
        # is. For the root that finding is a refusal and no report, and `prepare` and the publication each make
        # it: each gives the check the root declaration of the instance.
        self.starts_from = template('unnamed')
        engine = runtime.Runner(self.instance, self.skill)
        held = Canon(self.instance).load_index()['entries']['Small.root']
        sid, output = self.organizer(engine)
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'merge_questions': [], 'delete': ['Small.Root']})
        write_json(output / 'change.json', {})
        write(output / 'rewrite/lean/Small/Main/Root.lean', ROOT_UNNAMED)
        begins = ('Small.root (theorem): the text of the declaration is unchanged, and its statement hash is '
                  f"{held['statement_hash']} in the canon and ")
        ends = ('with this change. It stands in Small.Root in the canon and in Small.Main.Root with this change. The '
                'hash that leaves binder names out (match_hash) is the same in both. Lean prints the statement the '
                f"same way in both: `{held['statement']}`. Small.root is the root. The instance keeps the root as it "
                'was posed, and the comparisons that guard it are made by this hash, so the statement hash of the '
                'root and of every declaration its statement rests on has to stay the one the canon holds.')
        receipt = self.prepare(output, role='organizer', expect_ok=False)
        self.assertEqual((receipt['ok'], receipt['statement_reports']), (False, []))
        error, = receipt['errors']
        self.assertTrue(error.startswith(begins) and error.endswith(ends), error)
        # A receipt as `prepare` would write it if it did not hold the root: the finding is a report there, and
        # the receipt is in order. The publication holds the root itself and takes nothing of it from the receipt.
        check = runtime.check_applied

        def without_root(*given, **named):
            return check(*given, **{**named, 'root': None})

        with patch('canon_tool.check_applied', side_effect=without_root):
            receipt = self.prepare(output, role='organizer')
        report, = receipt['statement_reports']
        self.assertEqual((report['declaration'], report['statement_hash_before']), ('Small.root', held['statement_hash']))
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        before = self.canon_bytes()
        job = self.finish(engine, sid)
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertTrue(job['last_error'].startswith('the change could not be published on the current canon: ' + begins)
                        and job['last_error'].endswith(ends), job['last_error'])
        self.assertNotIn('The check at the publication reports', job['last_error'])
        self.assertIsNone(engine.state['publication'])
        self.assertEqual(self.canon_bytes(), before)

    def test_an_organizer_change_brings_bibliography_entries(self):
        engine = runtime.Runner(self.instance, self.skill)
        canon = Canon(self.instance)
        write(canon.bibliography, '@book{euclid, title = {Elements}}\n')
        sid, output = self.organizer(engine)
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'merge_questions': []})
        write_json(output / 'change.json', {})
        write(output / 'bibliography.bib', BIBLIOGRAPHY)
        self.prepare(output, role='organizer')
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertEqual(canon.bibliography.read_text(encoding='utf-8'),
                         '@book{euclid, title = {Elements}}\n\n' + BIBLIOGRAPHY)
        # A key that another publication gave to another work after the change was prepared sends the change back
        # when its publication begins.
        sid, output = self.organizer(engine)
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'merge_questions': []})
        write_json(output / 'change.json', {})
        write(output / 'bibliography.bib', '@book{fermat, title = {Varia Opera}}\n')
        self.prepare(output, role='organizer')
        held = canon.bibliography.read_text(encoding='utf-8') + '\n@book{fermat, title = {Another work}}\n'
        write(canon.bibliography, held)
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'pending')
        self.assertIn('Conflicting bibliography key fermat', job['last_error'])
        self.assertEqual(canon.bibliography.read_text(encoding='utf-8'), held)

    # The written proof of the second proof of the root, which the retirement puts into the root's own record.
    GNOMON = 'Each odd number $2k + 1$ is the gnomon that turns $k^2$ into $(k + 1)^2$.'

    def alternative_proof(self):
        """A second proof of the root as a declaration of its own (design record, section 10.3), in place of the
        test's instance: published through the real path once for the test process (InstanceCase.scenario).
        Returns the change and a runner on the instance."""
        def build():
            alternative = module_text('''/-- Another proof of the root, by pairing terms. -/
theorem root_alt (n : Nat) : oddSum n = n * n := by
  -- pair the k-th odd number with the gnomon of the k-th square
  sorry''')
            first = self.candidate(modules={'Small/Alt.lean': alternative},
                                   records={'Small/root_alt.md': record_text('The root, proved by pairing terms.',
                                                                             proves='Small.root', proof=self.GNOMON)})
            self.publish(first)

        self.scenario('alternative proof', build)
        [event] = self.events()
        return event['id'], runtime.Runner(self.instance, self.skill)

    def retirement(self, engine, cid):
        """An organizer's output, not yet prepared, that moves that proof under the root's own name and
        removes the separate declaration."""
        sid, output = self.organizer(engine, [cid])
        write_json(output / 'organization.json', {**PASS, 'batch': [cid], 'merge_questions': [], 'delete': ['Small.Alt']})
        write_json(output / 'change.json', {
            'title': 'The pairing proof under the root', 'description': 'The alternative proof stands under Small.root.',
            'retire': [{'alternative': 'Small.root_alt', 'into': 'Small.root',
                        'reason': 'The module of the root can hold the proof now.'}]})
        write(output / 'rewrite/lean/Small/Root.lean', ROOT.replace(ORIGINAL, PAIRING))
        write(output / 'records/Small/root.md', ROOT_RECORD.replace(
            'By induction on $n$: adding the next odd number $2k + 1$ to $k^2$ gives $(k + 1)^2$.', self.GNOMON))
        return sid, output

    def test_retirements_recheck_their_joint_support_after_a_verdict_changes(self):
        # The declaration graph is acyclic. Each alternative uses another declaration of
        # the opposite statement. Once both spare proofs lose acceptance, moving both
        # alternatives would leave each statement relying on the other for settlement.
        statements = {'firstOdd': ': oddSum 1 = 1', 'firstPair': ': oddSum 2 = 4'}
        names = list(statements)
        spare = [theorem(name + 'Spare', statements[name]) for name in names]
        old = [theorem(name, statements[name]) for name in names]
        transfers, offered, replacements, records = [], [], [], {}
        for name, other in zip(names, reversed(names)):
            target, alt = 'Small.' + name, name + 'Alt'
            transfers.append({'alternative': 'Small.' + alt, 'into': target, 'reason': 'Keep one route.'})
            offered.append(theorem(alt, statements[name], [other + 'Spare']))
            replacements.append(theorem(name, statements[name], [other + 'Spare']))
            records[f'Small/{name}.md'] = record_text(name, proof='Calculate the sum directly.')
            records[f'Small/{name}Spare.md'] = record_text(name, proof='Add the terms.', proves=target)
            records[f'Small/{alt}.md'] = record_text(name, proof='Use the neighboring sum.', proves=target)
        module = lambda proofs: module_text('\n\n'.join(spare + proofs))
        folder = self.candidate(modules={'Small/Two.lean': module(old + offered)}, records=records)
        cid, engine = self.publish(folder, self.verdicts(folder, **{'Small.firstPairSpare': {'accepted': False}}))
        sid, output = self.organizer(engine, [cid])
        write_json(output / 'organization.json', {**PASS, 'batch': [cid]})
        write_json(output / 'change.json', {'retire': transfers})
        write(output / 'rewrite/lean/Small/Two.lean', module(replacements))
        for name in names:
            write(output / f'records/Small/{name}.md', record_text(name, proof='Use the neighboring sum.'))
        self.prepare(output, role='organizer')
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        # finish normally starts publication immediately. Let another review change the
        # available support after the output check, while this proposal still waits.
        with patch.object(engine, 'publish'):
            engine.finish(sid, engine.state['sessions'][sid])
        self.assertEqual(engine.state['sessions'][sid]['status'], 'publishing')
        self.assertIsNone(engine.state['publication'])
        self.assertEqual([item['session'] for item in engine.state['publish_queue']], [sid])
        self.event('vwithdraw', 'review', comprehensive([finding('The count is missing.',
                                                                 version=1, invalidates=['Small.firstOddSpare'])]))
        engine.model = replay(self.instance)
        for transfer in transfers:
            retirement_check(engine.model, transfer)
        self.assertIn('would lose settlement', check_session(output.parent)[0])
        before = self.canon_bytes()
        self.drain(engine)
        job = engine.state['jobs'][engine.state['sessions'][sid]['job']]
        self.assertEqual(job['status'], 'pending')
        self.assertIn('would lose settlement', job['last_error'])
        self.assertEqual(self.canon_bytes(), before)

    def test_declined_replacement_follows_a_retired_proof_to_its_statement(self):
        cid, engine = self.alternative_proof()
        name = 'Small.root_alt'
        declaration = view(self.instance, engine.model, name, part='source')
        proof = 'Induct from zero using the difference of consecutive squares.'
        candidate = self.candidate(replace={name: declaration}, records={
            'Small/root_alt.md': record_text('The odd sums are squares.', proves='Small.root', proof=proof)})
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        self.assertEqual(self.finish(engine, sid)['status'], 'done')
        reason = 'The proposed induction adds nothing to the argument now under Small.root.'
        assessment = self.verdicts(candidate, **{name: {'replaces': False, 'reason': reason}})
        change, _ = self.publish(candidate, assessment, engine=engine)
        model = replay(self.instance)
        self.assertNotIn(name, model['elements'])
        self.assertIn(f'declined-{change}', model['elements']['Small.root']['approaches'])
        entry = view(self.instance, model, 'Small.root', approach=[f'declined-{change}'])
        for text in (name, proof, reason):
            self.assertIn(text, entry)

    def test_retirement_rechecks_the_alternatives_written_proof_at_publication(self):
        cid, engine = self.alternative_proof()
        canon = self.canon()
        alternative = 'Small.root_alt'
        source = canon.lean / 'Small/Alt.lean'
        original = source.read_bytes()
        entry = canon.load_index()['entries'][alternative]
        declaration = declaration_text(source.read_text(encoding='utf-8'), entry['span'])
        before = (canon.records / 'Small/root.md').read_bytes()
        sid, output = self.retirement(engine, cid)
        receipt = self.prepare(output, role='organizer')
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        # Only the written argument changes. The peer supplies the same Lean declaration under replace.
        proof = 'Induct from zero. The difference between consecutive squares is the next odd number.'
        revised = self.candidate(replace={alternative: declaration}, records={
            'Small/root_alt.md': record_text('The odd sums are squares.', proves='Small.root', proof=proof)})
        assessment = self.verdicts(revised, **{alternative: {'reason': 'The induction proves the recurrence.'}})
        with patch.object(InstanceCase, 'drain'):
            self.publish(revised, assessment, engine=engine, expect=False)
        job = self.finish(engine, sid)
        self.assertEqual(source.read_bytes(), original)
        self.assertIn(alternative, receipt['written_bases'])
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertIn(alternative + ' no longer matches the preparation receipt', job['last_error'])
        self.assertEqual((canon.records / 'Small/root.md').read_bytes(), before)
        self.assertIn(proof, (canon.records / 'Small/root_alt.md').read_text(encoding='utf-8'))
        model = replay(self.instance)
        self.assertEqual(model['elements'][alternative]['verdict']['reason'], 'The induction proves the recurrence.')
        self.assertEqual(model['elements']['Small.root']['standing'], 'no_proof')
        self.assertEqual([e['kind'] for e in self.events()], ['change', 'change'])
        self.assertFalse(self.leftovers())

    def test_retirement_after_an_unrelated_publication_preserves_the_reviewed_proof(self):
        cid, engine = self.alternative_proof()
        sid, output = self.retirement(engine, cid)
        receipt = self.prepare(output, role='organizer')
        self.assertIn('Small.root_alt', receipt['written_bases'])
        self.note('The definition starts at zero.', engine=engine)
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertIn(self.GNOMON, (self.canon().records / 'Small/root.md').read_text(encoding='utf-8'))
        model = replay(self.instance)
        self.assertNotIn('Small.root_alt', model['elements'])
        self.assertEqual(model['elements']['Small.root']['verdict']['change'], cid)

    def test_retirement_rechecks_the_destination_when_only_its_lean_proof_changed(self):
        # Both proofs can settle the statement formally. Neither the rank comparison nor a comparison
        # of the destination's record can detect that the organizer studied an earlier pair.
        argument = ('  induction n with\n  | zero => rfl\n  | succ k ih =>\n'
                    '    rw [oddSum, ih]\n    simp only [Nat.add_mul, Nat.mul_add, Nat.mul_one, Nat.one_mul]\n    omega')
        alternate = DOC + STATEMENT.replace('theorem root ', 'theorem root_alt ') + argument
        first = self.candidate(modules={'Small/Alt.lean': module_text(alternate)}, records={
            'Small/root_alt.md': record_text('The odd sums are squares.', proves='Small.root', proof=self.GNOMON)})
        cid, engine = self.publish(first)
        sid, output = self.retirement(engine, cid)
        write(output / 'rewrite/lean/Small/Root.lean', ROOT.replace(ORIGINAL, DOC + STATEMENT + argument))
        before = self.canon().load_index()['entries']['Small.root']['source_sha']
        record = self.canon().records / 'Small/root.md'
        original = record.read_bytes()
        receipt = self.prepare(output, role='organizer')
        self.assertFalse(read_json(output / 'change.json').get('replace'))
        self.assertEqual(receipt['bases']['Small.root'], before)
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        changed = DOC + STATEMENT + argument.replace('zero => rfl', 'zero => exact rfl')
        peer = self.candidate(replace={'Small.root': changed})
        with patch.object(InstanceCase, 'drain'):
            self.publish(peer, engine=engine, expect=False)
        job = self.finish(engine, sid)
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertIn('the Lean declaration of Small.root changed after preparation', job['last_error'])
        self.assertEqual(record.read_bytes(), original)
        self.assertEqual(self.root_declaration(), changed)
        self.assertNotEqual(self.canon().load_index()['entries']['Small.root']['source_sha'], before)
        elements = replay(self.instance)['elements']
        for name in ('Small.root', 'Small.root_alt'):
            self.assertEqual((elements[name]['standing'], elements[name]['settled'], elements[name]['formal']),
                             ('accepted', True, True))
        self.assertEqual([e['kind'] for e in self.events()], ['change', 'change'])
        self.assertFalse(self.leftovers())

    def test_linking_and_retiring_keep_both_approaches_with_the_same_key_searchable(self):
        from search import approach_units
        from canon_tool import proof_inventory
        code = PAIRING.replace('theorem root ', 'theorem root_alt ')
        record = record_text('The pairing proof.', proof=self.GNOMON)
        first = self.candidate(modules={'Small/Alt.lean': module_text(code)},
                               records={'Small/root_alt.md': record},
                               approaches={'Small/root_alt/induction.md': APPROACH,
                                           'Small/root/induction.md': FURTHER})
        change_check(first, replay(self.instance), 'speer')
        self.assertEqual(read_json(first / 'prepared.json')['matching_statements'],
                         [['Small.root', 'Small.root_alt']])
        self.publish(first)
        self.assertEqual(replay(self.instance)['root_state'], 'unresolved')
        linked = self.candidate(replace={'Small.root_alt': code}, records={
            'Small/root_alt.md': record_text('The pairing proof.', proof=self.GNOMON, proves='Small.root')})
        change_check(linked, replay(self.instance), 'speer')
        cid, engine = self.publish(linked)
        canon = self.canon()
        key = 'induction@Small.root_alt'
        def check_entries():
            model = replay(self.instance)
            self.assertEqual(model['root_state'], 'informal_proved')
            self.assertIn('slater', view(self.instance, model, 'Small.root', approach=['induction']))
            text = view(self.instance, model, 'Small.root', approach=[key])
            self.assertIn(ENTRY_REVIEW, text)
            self.assertNotIn('slater', text)
            details = {}
            found = approach_units(self.instance, model, model['modules'], details)
            self.assertEqual(details['Small.root'][key][0], 'Induction on the number of terms')
            self.assertEqual({(name, k) for unit in found for name, keys in [unit['tag']] for k in keys},
                             {('Small.root', key), ('Small.root', 'induction')})
            self.assertEqual(model['frontier'][0]['approaches'], 2)
            return proof_inventory(self.instance, canon.load_index(), model)
        self.assertIn('Small.root_alt into Small.root', check_entries())
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertNotIn('Small.root_alt into Small.root', check_entries())
        reuse = self.candidate(modules={'Small/Reused.lean': module_text(theorem('root_alt', SUM_ZERO, proof='rfl'))},
                               records={'Small/root_alt.md': record_text('A different statement.')}, prepare=False)
        refused = self.prepare(reuse, expect_ok=False)
        self.assertIn('retired name Small.root_alt', ' '.join(refused['errors']))
        check_entries()

    def test_unlinked_matches_arriving_during_review_remain_advisory(self):
        from canon_tool import proof_inventory
        def proposal(name):
            return self.candidate(modules={f'Small/{name}.lean': module_text(theorem(name, SUM_ZERO, proof='rfl'))},
                                  records={f'Small/{name}.md': record_text('Empty sum.')})
        first, second = proposal('one'), proposal('two')
        self.assertFalse(read_json(second / 'prepared.json').get('matching_statements'))
        self.publish(first)
        self.publish(second)
        model = replay(self.instance)
        self.assertEqual(model['elements']['Small.two']['statement_of'], 'Small.two')
        self.assertIn('Small.one, Small.two', proof_inventory(self.instance, self.canon().load_index(), model))
        self.assertEqual(knowledge.library_counts(model), dict(elements=4, definitions=1, statements=3,
                                                               alternatives=0, settled=2, formally_settled=2))

    def test_a_rearrangement_puts_an_alternative_proof_under_the_statement_s_own_name(self):
        cid, engine = self.alternative_proof()
        model = replay(self.instance)
        self.assertEqual(model['elements']['Small.root']['proofs'], ['Small.root', 'Small.root_alt'])
        self.assertEqual((model['elements']['Small.root']['standing'], model['root_state']), ('no_proof', 'informal_proved'))
        statement = self.canon().load_index()['entries']['Small.root']['statement_hash']
        alt_record = (self.canon().records / 'Small/root_alt.md').read_text(encoding='utf-8')
        # A candidate under review names the alternative declaration.
        waiting = self.candidate(
            modules={'Small/Twice.lean': module_text('''/-- Twice the sum. -/
theorem twice (n : Nat) : oddSum n + oddSum n = 2 * (n * n) := by
  have h := root_alt
  sorry''', imports=('Small.Defs', 'Small.Alt'))},
            records={'Small/twice.md': record_text('Twice the sum of odd numbers is twice the square.',
                                                   proof='Add the root to itself.')})
        # The organizer moves the proof under the statement's own name and removes the separate declaration.
        sid, output = self.retirement(engine, cid)
        receipt = self.prepare(output, role='organizer')
        self.assertEqual(receipt['retired'], [{'alternative': 'Small.root_alt', 'into': 'Small.root'}])
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        canon, index = self.canon(), self.canon().load_index()
        with self.subTest('every other element keeps its name and statement, and the separate declaration is gone'):
            self.assertEqual(sorted(index['entries']), ['Small.oddSum', 'Small.root'])
            self.assertEqual(index['entries']['Small.root']['statement_hash'], statement)
            self.assertEqual(self.root_declaration(), PAIRING)
            self.assertFalse((canon.lean / 'Small/Alt.lean').exists())
            self.assertNotIn('Small.Alt', index['modules'])
        with self.subTest("the alternative's record goes to the history and the statement's own record stays"):
            self.assertFalse((canon.records / 'Small/root_alt.md').exists())
            self.assertEqual((canon.history / 'Small/root_alt/000002-retired.md').read_text(encoding='utf-8'), alt_record)
            # `Small.root_alt` is no element any more, so no view of its own prints that record: the history of
            # the root gives it, in the view and to a search that reads the history.
            history = self.command_line('view', self.reader(), 'Small.root', '--part', 'history')[1]
            self.assertIn('# Former proof name: Small.root_alt\n\nAn organizer moved the proof to Small.root.', history)
            self.assertIn(alt_record, history)
            self.assertIn(alt_record.splitlines(),
                          [unit['lines'] for unit in history_units(self.instance, replay(self.instance), ['Small.Root'])])
            # The name itself is refused, and the refusal says into which statement the declaration was retired
            # and where its record is read.
            code, refusal = self.command_line('view', self.reader(), 'Small.root_alt')
            self.assertEqual(code, 1)
            self.assertIn('An organizer moved this proof to Small.root and retired the old name.',
                          json.loads(refusal)['error'])
            self.assertIn('(view Small.root --part history)', json.loads(refusal)['error'])
            self.assertIn(self.GNOMON, (canon.records / 'Small/root.md').read_text(encoding='utf-8'))
            self.assertEqual(sorted(read_json(canon.root / 'records.json')), ['Small.oddSum', 'Small.root'])
        with self.subTest('the verdict of the proof moves with it'):
            model = replay(self.instance)
            root = model['elements']['Small.root']
            self.assertEqual((root['standing'], root['settled'], root['proofs']), ('accepted', True, ['Small.root']))
            self.assertEqual((root['verdict']['element'], root['verdict']['change'], root['verdict']['correct']),
                             ('Small.root', cid, 'confirmed'))
            self.assertNotIn('Small.root_alt', model['elements'])
            self.assertNotIn('Small.root_alt', model['verdicts'])
            self.assertEqual((model['root_state'], model['organized']), ('informal_proved', {cid: 2}))
        with self.subTest('the event'):
            event = self.events()[-1]
            published = self.instance / 'knowledge' / event['folder']
            self.assertEqual((event['kind'], event['sequence']), ('organization', 2))
            self.assertEqual(read_json(published / 'applied.json')['retired'],
                             [{'alternative': 'Small.root_alt', 'into': 'Small.root'}])
            self.assertEqual(read_json(published / 'change.json'), read_json(output / 'change.json'))
            self.assertEqual(git(self.instance, 'status', '--porcelain', '--', 'knowledge', 'canon'), '')
        with self.subTest('a candidate that names the removed declaration no longer builds when its turn comes'):
            # Design record, section 11: it takes the path of a candidate that does not build.
            before, events = self.canon_bytes(), [event['id'] for event in self.events()]
            record, _ = self.publish(waiting, engine=engine, expect=False)
            self.assertIsNone(record)
            self.assert_sent_to_a_replacement_peer(engine, waiting, 'Small.Alt', before, events)

    def test_a_formalizer_at_work_keeps_the_statement_when_an_organizer_retires_the_proof_it_was_given(self):
        # The root is settled through root_alt alone, so root_alt is the proof to formalize, and its formalizer
        # holds the root whole. While that formalizer is at work, an organizer moves the proof under the root's
        # own name. The proof a new formalizer would be given is then the root's own declaration, and the
        # formalizer at work still holds the root: no second formalizer is sent to the same statement.
        cid, engine = self.alternative_proof()
        engine.populate()
        job = next(j for j in engine.state['jobs'].values() if j['role'] == 'formalizer')
        self.assertEqual(job['task']['element'], 'Small.root_alt')
        with self.mock_launch(engine):
            engine.dispatch_pending()
        self.assertEqual(job['status'], 'running')
        self.assertEqual([row['elements'] for row in board(self.instance, engine.state) if row['role'] == 'formalizer'],
                         [['Small.root']])
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        retired = self.finish(engine, sid)
        self.assertEqual(retired['status'], 'done', retired.get('last_error'))
        self.assertNotIn('Small.root_alt', engine.model['elements'])
        self.assertEqual(engine.model['formalizable'], ['Small.root'])
        engine.populate()
        self.assertEqual([(p['element'], p['stage']) for p in engine.state['pipelines'].values()
                          if p['role'] == 'formalizer'], [('Small.root_alt', 'producing')])

    def test_the_original_root_cannot_be_retired_under_another_name(self):
        other = ORIGINAL.replace('theorem root ', 'theorem other ')
        _, engine = self.publish(self.candidate(
            modules={'Small/Other.lean': module_text(other)},
            records={'Small/other.md': record_text('The same sum.')}))
        record = record_text('The sum of odd numbers.', proof='By induction.', proves='Small.other')
        self.publish(self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': record}),
                     engine=engine)
        model = replay(self.instance)
        self.assertEqual(model['root'], 'Small.other')
        with self.assertRaisesRegex(Invalid, 'original root declaration'):
            retirement_check(model, {'alternative': 'Small.root', 'into': 'Small.other'})

    def test_a_retirement_is_made_again_once_the_proof_it_would_displace_has_come_to_stand_higher(self):
        # When the organizer's output is checked the root has no proof under its own name, so the accepted
        # alternative, a written proof, can go into it. A change that waits in the queue ahead of that output
        # gives the root a proof under its own name that is complete in Lean, and review accepts it. At the
        # organizer's turn the retirement would put the written proof in the place of that one. The
        # destination changed after preparation, so the canon keeps both proofs, and a
        # replacement organizer receives the reason.
        cid, engine = self.alternative_proof()
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        formal = self.candidate(replace={'Small.root': DOC + STATEMENT + '  rfl'})
        with patch.object(InstanceCase, 'drain'):
            self.publish(formal, engine=engine, expect=False)  # queued, and not carried further
        job = self.finish(engine, sid)
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertIn('the Lean declaration of Small.root changed after preparation', job['last_error'])
        # Publication checks the destination identity before the standing check. The new formal proof
        # would also defeat this retirement on rank alone.
        with self.assertRaisesRegex(Invalid, 'Moving Small.root_alt to Small.root would displace a proof with higher standing '
                                             'or replace a complete Lean proof with an incomplete one at the same standing'):
            retirement_check(replay(self.instance), read_json(output / 'change.json')['retire'][0])
        root = replay(self.instance)['elements']['Small.root']
        self.assertEqual((root['lean_proof'], root['standing'], root['proofs']),
                         ('complete', 'accepted', ['Small.root', 'Small.root_alt']))

    def test_a_formalizer_is_given_the_changes_of_the_formalizers_of_a_declaration_retired_into_its_element(self):
        # An earlier formalizer was given root_alt, the proof through which the root is settled, and published a
        # change that left it without a formal proof. An organizer then moves that proof under the root's own
        # name. The formalizer that is sent to the root is given the same proof, so its assignment names the
        # earlier change.
        cid, engine = self.alternative_proof()
        engine.state['pipelines']['earlier'] = {'id': 'earlier', 'role': 'formalizer', 'stage': 'done',
                                                'element': 'Small.root_alt', 'record': 'cearlier'}
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        retired = self.finish(engine, sid)
        self.assertEqual(retired['status'], 'done', retired.get('last_error'))
        engine.populate()
        job = next(j for j in engine.state['jobs'].values() if j['role'] == 'formalizer')
        self.assertEqual(job['task'], {'element': 'Small.root', 'previous_changes': ['cearlier']})

    def test_a_retired_record_that_went_to_the_history_is_not_moved_again(self):
        # The retirement is interrupted twice while it is installed. The first runner writes the event and the
        # written part, with which the record of the retired alternative goes to the history, and ends before the
        # index is in place. Of what its publication applied, a retirement lists nothing as added and nothing as
        # replaced, so only its `retired` list tells a reader that this event is ahead of the index
        # (knowledge.in_canon). The reader has the canon from before the retirement: the alternative with its
        # verdict, and the root without a proof of its own.
        # The second runner meets the written part again, with that record in the history already, and ends before
        # the publication is saved as installed. The one that follows repeats the installation once more.
        cid, engine = self.alternative_proof()
        canon = self.canon()
        alt_record = (canon.records / 'Small/root_alt.md').read_text(encoding='utf-8')
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        ended = RuntimeError('simulated end of the runner')
        with patch('runner.Runner.install_canon', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.finish(engine, sid)
        before = replay(self.instance)
        self.assertEqual((before['sequence'], before['elements']['Small.root_alt']['standing'],
                          before['elements']['Small.root']['standing']), (1, 'accepted', 'no_proof'))
        with patch('runner.record_summary', side_effect=ended), self.assertRaisesRegex(RuntimeError, 'simulated'):
            self.drain(runtime.Runner(self.instance, self.skill))
        self.assertFalse(read_json(self.instance / 'runner/state.json')['publication'].get('installed'))
        self.assertFalse((canon.records / 'Small/root_alt.md').exists())
        recovered = runtime.Runner(self.instance, self.skill)
        self.drain(recovered)
        self.assertIsNone(recovered.state['publication'])
        self.assertEqual(recovered.state['jobs'][recovered.state['sessions'][sid]['job']]['status'], 'done')
        self.assertEqual((canon.history / 'Small/root_alt/000002-retired.md').read_text(encoding='utf-8'), alt_record)
        self.assertEqual(sorted(read_json(canon.root / 'records.json')), ['Small.oddSum', 'Small.root'])
        self.assertEqual(replay(self.instance)['elements']['Small.root']['standing'], 'accepted')
        self.assertEqual(self.leftovers(), [])

    def test_retirement_preserves_separate_answers_about_a_statement_and_its_proof(self):
        import check
        from canon_tool import proof_inventory

        cid, engine = self.alternative_proof()
        original, other = 'Small.root', 'Small.root_alt'
        concern = {'id': 'range', 'proof_versions': {original: 'statement', other: 1},
                   'reason': 'Check the domain and the first case.', 'evidence': 'The empty sum.'}
        self.event('v1', 'review', comprehensive(concerns=[concern]))
        boundary = 'The proposed application needs a wider domain.'
        self.event('v2', 'review', comprehensive([
            finding(boundary, 'confirmed', ['v1/range'], proof_versions={original: 'statement'}),
            finding('The proof covers the stated domain.', 'cleared', ['v1/range'], proof_versions={other: 1})]))
        engine = runtime.Runner(self.instance, self.skill)
        self.assertIn(f'{other} into {original}', proof_inventory(self.instance, self.canon().load_index(), engine.model))
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        self.assertEqual(self.finish(engine, sid)['status'], 'done')
        model = replay(self.instance)
        item = model['concerns']['v1/range']
        self.assertEqual(item['by_target'], {original: 'confirmed', other: 'cleared'})
        self.assertEqual(item['current_names'], {original: original, other: original})
        self.assertEqual(item['answers'][original]['reason'], boundary)
        self.assertEqual(item['status'], 'mixed')
        self.assertIn('confirmed, about the statement', ' '.join(knowledge.frontier_notes(model)))
        shown = view(self.instance, model, original)
        self.assertIn('v1/range (confirmed, about the statement)', shown)
        self.assertIn('v1/range (cleared, about the proof, originally Small.root_alt)', shown)
        self.assertNotIn(other, model['elements'])

        proof = finding('Revisit the argument.', 'undetermined', ['v1/range'],
                        proof_versions={original: knowledge.proof_version(model, original)})
        claim = finding('The narrower domain suffices.', 'cleared', ['v1/range'],
                        proof_versions={original: 'statement'})
        self.event('v3', 'review', comprehensive([proof]))
        model = replay(self.instance)
        task = {'kind': 'comprehensive', 'concern_targets': {'v1/range': [original]}}
        with self.assertRaises(check.Invalid):
            check.answers_check(comprehensive([claim]), task, model)
        with self.assertRaises(check.Invalid):
            check.answers_check(comprehensive([proof]), task, model)
        check.answers_check(comprehensive([claim, proof]), task, model)
        candidate = {'kind': 'candidate', 'replacements': [original]}
        with patch('context.assemble'):
            runtime.Runner(self.instance, self.skill).make_pack(
                'sreview', {'role': 'review', 'pipeline': 'p', 'task': candidate})
        self.assertEqual(candidate['concern_targets'], {'v1/range': [original]})
        answer = finding('The new proof covers the same range.', 'cleared', ['v1/range'],
                         proof_versions={original: 'candidate'})
        check.answers_check({'publish': True, 'findings': [answer]}, candidate, model)
        self.event('v4', 'review', comprehensive([claim]))
        self.assertEqual(replay(self.instance)['concerns']['v1/range']['by_target'],
                         {original: 'cleared', other: 'undetermined'})

    def test_a_concern_goes_with_the_proof_it_was_raised_about_when_a_retirement_moves_that_proof(self):
        # The root has a proof of its own, held back, beside the accepted alternative, and a review publishes a concern
        # and a finding about each of the two proofs. The retirement puts the alternative's proof under the root's own
        # name. The concern and the finding about that proof name the root from then on, and the concern stands on the
        # frontier; the concern and the finding about the proof the root had are about an earlier proof: the concern
        # leaves the frontier, and the view of the root marks the finding.
        cid, engine = self.alternative_proof()
        own = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        self.publish(own, self.verdicts(own, **HOLD), engine=engine)
        pairing, sketch = 'The pairing may skip the first term.', 'The inductive step is only sketched.'
        covers, sound = 'The pairing covers every term from the second on.', 'The induction is sound as far as it goes.'
        self.event('v1', 'review', comprehensive(
            [finding(covers, version=1, validates=['Small.root_alt']),
             finding(sound, version=2, validates=['Small.root'])],
            [{'id': 'pairing', 'proof_versions': {'Small.root_alt': 1}, 'reason': pairing, 'evidence': 'The case n = 1.'},
             {'id': 'sketch', 'proof_versions': {'Small.root': 2}, 'reason': sketch, 'evidence': 'The record gives no derivation.'}]))
        engine = runtime.Runner(self.instance, self.skill)  # the runner as it stands after that review
        sid, output = self.retirement(engine, cid)
        self.prepare(output, role='organizer')
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        model = replay(self.instance)
        self.assertEqual({key: (concern['targets'], concern['earlier']) for key, concern in model['concerns'].items()},
                         {'v1/pairing': (['Small.root'], []), 'v1/sketch': (['Small.root'], ['Small.root'])})
        self.assertEqual(model['elements']['Small.root']['concerns'], ['v1/pairing', 'v1/sketch'])
        frontier = (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8')
        self.assertIn(f'\n## Concerns\n\n- v1/pairing on `Small.root`: {pairing} (pending); comprehensive review ', frontier)
        self.assertIn('v1/sketch on `Small.root`', frontier)
        self.assertEqual([(found['reason'], found['elements'], found['earlier']) for found in model['findings']],
                         [(covers, ['Small.root'], []), (sound, ['Small.root'], ['Small.root'])])
        shown = self.command_line('view', self.reader(), 'Small.root')[1].splitlines()
        self.assertIn(f'later review  v1 (confirmed): {covers}', shown)
        self.assertIn(f'later review  v1 (confirmed, about an earlier proof): {sound}', shown)

    def test_a_candidate_whose_declaration_a_rearrangement_moved_passes_the_review_s_own_compile(self):
        # A rearrangement moves declarations between modules. A candidate that was prepared before it and
        # replaces the proof of a moved declaration still applies, because a replacement finds its declaration
        # through the index, and commands.verify compiles the module in which the declaration now stands. The
        # transport check takes that build, although the module that the peer's receipt names is gone.
        statement, description = ': oddSum 1 = 1', 'The first odd number is one.'
        low = module_text(theorem('low', statement, doc=description))
        cid, engine = self.publish(self.candidate(modules={'Small/Low.lean': low},
                                                  records={'Small/low.md': record_text(description)}))
        waiting = self.candidate(replace={'Small.low': theorem('low', statement, proof='rfl', doc=description)})
        self.assertEqual(read_json(waiting / 'prepared.json')['changed_modules'], ['Small.Low'])
        sid, output = self.organizer(engine, [cid])
        write_json(output / 'organization.json', {**PASS, 'batch': [cid], 'merge_questions': [], 'delete': ['Small.Low']})
        write_json(output / 'change.json', {'title': 'The first odd number in another module',
                                            'description': 'Small.low stands in Small.First with its text unchanged.'})
        write(output / 'rewrite/lean/Small/First.lean', low)
        self.prepare(output, role='organizer')
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertEqual(self.canon().load_index()['entries']['Small.low']['module'], 'Small.First')
        task = {'kind': 'candidate', 'candidate': str(waiting), 'candidate_hashes': runtime.tree_hashes(waiting)}
        review = self.session(engine, 'sreview', 'review', None, task, None)
        (review / 'output/feedback.md').write_text('Independent assessment.', encoding='utf-8')
        with patch('builtins.print'):
            self.assertEqual(verify(review, 64, 120), 0)
        outcome = read_json(review / 'work/verify/outcome.json')
        self.assertEqual(outcome['changed_modules'], ['Small.First'])
        write_json(review / 'output/assessment.json',
                   {**self.verdicts(waiting), 'formal_check': {'build': outcome['build']}})
        self.assertEqual(check_session(review), [])

    # -- what a rearrangement holds to: the canon as it is when the change is prepared and published ------------

    LOW = ': oddSum 1 = 1'
    LOW_DOC = 'The first odd number is one.'

    def low(self, proof):
        return theorem('low', self.LOW, proof=proof, doc=self.LOW_DOC)

    def moved_low(self, engine, cid, text):
        """An organizer's output, not yet prepared, that moves Small.low into the module Small.First, with `text`
        as the text of the declaration there."""
        sid, output = self.organizer(engine, [cid])
        write_json(output / 'organization.json', {**PASS, 'delete': ['Small.Low']})
        write_json(output / 'change.json', {})
        write(output / 'rewrite/lean/Small/First.lean', module_text(text))
        return sid, output

    def published_low(self, *, private=False):
        """Start each test from its own copy of one of the two initial publications."""
        def build():
            records = {'Small/low.md': record_text(self.LOW_DOC)}
            if private:
                modules = {'Small/Low.lean': self.with_private('lowAux', 'low'),
                           'Small/Mid.lean': self.with_private('midAux', 'mid')}
                records['Small/mid.md'] = record_text(self.LOW_DOC)
            else:
                modules = {'Small/Low.lean': module_text(self.low('rfl'))}
            self.publish(self.candidate(modules=modules, records=records))

        self.scenario('low and mid with private proofs' if private else 'low proved by rfl', build)
        [event] = self.events()
        return event['id'], runtime.Runner(self.instance, self.skill)

    def test_copying_a_declaration_without_removing_the_original_is_not_a_move(self):
        cid, engine = self.published_low()
        _, output = self.moved_low(engine, cid, self.low('rfl'))
        write_json(output / 'organization.json', {**PASS})
        result = self.prepare(output, role='organizer', expect_ok=False)
        self.assertFalse(result['ok'])
        self.assertIn('Small.low appears in Small.First while Small.Low still declares it',
                      '\n'.join(result['errors']))
        write_json(output / 'organization.json', {**PASS, 'delete': ['Small.Low']})
        self.prepare(output, role='organizer')

    def test_a_rearrangement_prepared_before_a_proof_was_replaced_does_not_put_the_older_proof_back(self):
        # Case O2 of the post-mortem of 13 December 2026. An organizer copied a module to rewrite it and prepared
        # its change. Before its turn to be published came, a peer's change replaced the proof of a declaration in
        # that module, and review accepted the new proof. Both proofs were complete in Lean and named the same
        # elements of the canon, so the checks of what a proof names and whether it is complete passed, and the
        # organizer's copy put the older proof back. The publication now compares the copy with the canon as it
        # then is, refuses it, and gives the work to a replacement organizer with the reason.
        cid, engine = self.published_low()
        sid, output = self.moved_low(engine, cid, self.low('rfl'))
        self.prepare(output, role='organizer')
        replaced, _ = self.publish(self.candidate(replace={'Small.low': self.low('simp')}), engine=engine)
        newer = self.canon_bytes()
        job = self.finish(engine, sid)
        self.assertEqual((job['status'], engine.state['sessions'][sid]['status']), ('pending', 'failed'))
        self.assertIn('could not be published on the current canon', job['last_error'])
        self.assertIn('Small.low differs from its current declaration in the canon', job['last_error'])
        self.assertIn('("1 := by simp" against "1 := by rfl"). '
                      'Compare Small/Low.lean in the canon with Small/First.lean in the proposal.', job['last_error'])
        self.assertEqual(job['task']['previous_partial_sessions'], [str(output.parent)])
        self.assertEqual(self.canon_bytes(), newer)
        index = self.canon().load_index()
        self.assertEqual(index['entries']['Small.low']['module'], 'Small.Low')
        self.assertIn('simp', (self.canon().lean / 'Small/Low.lean').read_text(encoding='utf-8'))
        self.assertEqual([event['id'] for event in self.events()][-1], replaced)

    def test_a_rearrangement_copied_before_a_proof_was_replaced_is_refused_when_it_is_prepared(self):
        # The organizer copied the module before the peer's change was published and prepares only afterwards.
        # Preparing on the canon as it then is does not make the older copy current: `prepare` refuses it, and a
        # receipt that claims success does not carry it past the publication either.
        cid, engine = self.published_low()
        self.publish(self.candidate(replace={'Small.low': self.low('simp')}), engine=engine)
        sid, output = self.moved_low(engine, cid, self.low('rfl'))
        receipt = self.prepare(output, role='organizer', expect_ok=False)
        self.assertEqual(len(receipt['errors']), 1, receipt['errors'])
        self.assertIn('Small.low differs from its current declaration in the canon', receipt['errors'][0])
        write_json(output / 'prepared.json', {**receipt, 'ok': True, 'errors': []})
        before = self.canon_bytes()
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'pending')
        self.assertIn('Small.low differs from its current declaration in the canon', job['last_error'])
        self.assertEqual(self.canon_bytes(), before)
        # Copied from the canon as it now is, the same move is prepared and published.
        shutil.rmtree(output)
        sid, output = self.moved_low(engine, cid, self.low('simp'))
        self.prepare(output, role='organizer')
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertEqual(self.canon().load_index()['entries']['Small.low']['module'], 'Small.First')

    def test_a_rearrangement_that_alters_a_proof_it_moves_is_refused(self):
        # Not a copy that went stale: the organizer changed the proof as it moved it. The proof still names what it
        # named and is complete in Lean, and no review has judged the new text.
        cid, engine = self.published_low()
        sid, output = self.moved_low(engine, cid, self.low('decide'))
        receipt = self.prepare(output, role='organizer', expect_ok=False)
        self.assertEqual(len(receipt['errors']), 1, receipt['errors'])
        self.assertIn('Small.low differs from its current declaration in the canon', receipt['errors'][0])
        # White space is no part of the text compared, so the same proof laid out otherwise is moved.
        shutil.rmtree(output / 'rewrite')
        write(output / 'rewrite/lean/Small/First.lean', module_text(self.low('rfl').replace(':= by\n  rfl', ':=  by rfl')))
        self.prepare(output, role='organizer')

    def test_a_retirement_prepared_before_the_alternative_s_proof_was_replaced_is_refused(self):
        # The proof that a retirement moves under the statement's own name is read from the canon as well. A peer's
        # change replaced the proof of the alternative after the organizer had copied it. Both proofs are complete
        # in Lean and name nothing of the canon, so the copy would have put the older proof under the root's name
        # while the verdict of the newer one moved with it.
        alternative = '/-- Another proof of the root, by pairing terms. -/\ntheorem root_alt (n : Nat) : oddSum n = n * n := by\n'
        cid, engine = self.publish(self.candidate(
            modules={'Small/Alt.lean': module_text(alternative + '  rfl')},
            records={'Small/root_alt.md': record_text('The root, proved by pairing terms.', proves='Small.root',
                                                      proof=self.GNOMON)}))
        sid, output = self.retirement(engine, cid)
        write(output / 'rewrite/lean/Small/Root.lean', ROOT.replace(ORIGINAL, DOC + STATEMENT + '  rfl'))
        self.prepare(output, role='organizer')
        self.publish(self.candidate(replace={'Small.root_alt': alternative + '  simp'}), engine=engine)
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'pending')
        self.assertIn('To retire Small.root_alt, give Small.root its original statement followed by the proof '
                      'of Small.root_alt', job['last_error'])
        model = replay(self.instance)
        self.assertEqual(model['elements']['Small.root']['proofs'], ['Small.root', 'Small.root_alt'])
        self.assertIn('simp', (self.canon().lean / 'Small/Alt.lean').read_text(encoding='utf-8'))
        # Written from the canon as it now is, the retirement is published.
        shutil.rmtree(output)
        sid, output = self.retirement(engine, cid)
        write(output / 'rewrite/lean/Small/Root.lean', ROOT.replace(ORIGINAL, DOC + STATEMENT + '  simp'))
        self.prepare(output, role='organizer')
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        self.assertEqual(replay(self.instance)['elements']['Small.root']['proofs'], ['Small.root'])

    # -- making a private theorem of the canon public ----------------------------------------------------------

    AUX_DOC = 'The first odd number is one, as a step of the proof below.'

    def with_private(self, name, user, imports=('Small.Defs',)):
        """A module whose theorem `user` names the private theorem `name` in its proof."""
        return module_text(f'private theorem {name} {self.LOW} := by\n  rfl\n\n'
                           + theorem(user, self.LOW, uses=(name,), proof='rfl', doc=self.LOW_DOC), imports=imports)

    def test_an_organizer_makes_a_private_theorem_public_where_it_stands_and_removes_a_private_copy(self):
        # Two modules each prove the same fact with a private theorem of their own. The organizer makes the first
        # public under its name, where it stands, and lets the second module use it in place of its own copy. The
        # proofs of the canon keep their text apart from that one name, and what they rest on stays the same once
        # the public theorem is read as what its proof rests on. The public theorem is proved in Lean from the
        # allowed axioms and enters as accepted, as every theorem an organizer adds does.
        cid, engine = self.published_low(private=True)
        before = self.canon().load_index()
        self.assertEqual((before['entries']['Small.low']['uses'], before['entries']['Small.mid']['uses']),
                         (['Small.oddSum'], ['Small.oddSum']))
        mid = (self.canon().lean / 'Small/Mid.lean').read_text(encoding='utf-8')
        sid, output = self.organizer(engine, [cid])
        write_json(output / 'organization.json', {**PASS})
        write_json(output / 'change.json', {})
        write(output / 'rewrite/lean/Small/Low.lean', self.with_private('lowAux', 'low').replace(
            'private theorem lowAux', f'/-- {self.AUX_DOC} -/\ntheorem lowAux'))
        write(output / 'rewrite/lean/Small/Mid.lean', module_text(
            theorem('mid', self.LOW, uses=('lowAux',), proof='rfl', doc=self.LOW_DOC), imports=('Small.Defs', 'Small.Low')))
        write(output / 'records/Small/lowAux.md', record_text(self.AUX_DOC))
        receipt = self.prepare(output, role='organizer')
        self.assertEqual(receipt['added'], ['Small.lowAux'])
        job = self.finish(engine, sid)
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        index = self.canon().load_index()
        self.assertEqual((index['entries']['Small.lowAux']['module'], index['entries']['Small.low']['uses'],
                          index['entries']['Small.mid']['uses']), ('Small.Low', ['Small.lowAux'], ['Small.lowAux']))
        model = replay(self.instance)
        public = model['elements']['Small.lowAux']
        self.assertEqual((public['standing'], public['settled'], public['formal']), ('accepted', True, True))
        for name in ('Small.low', 'Small.mid'):
            element = model['elements'][name]
            self.assertEqual((element['standing'], element['settled'], element['formal'], element['verdict']['change']),
                             ('accepted', True, True, cid))
        self.assertNotEqual((self.canon().lean / 'Small/Mid.lean').read_text(encoding='utf-8'), mid)

    def test_what_a_promotion_does_not_permit(self):
        cid, engine = self.published_low(private=True)
        sid, output = self.organizer(engine, [cid])
        write_json(output / 'organization.json', {**PASS})
        write_json(output / 'change.json', {})
        cases = (
            # A new theorem in a module the canon has is a promotion only under the name of a private theorem.
            ('Small.lowTwin is declared in Small.Low, an existing module',
             {'Small/Low.lean': self.with_private('lowAux', 'low').replace(
                 '\nend Small', f'\n/-- {self.AUX_DOC} -/\ntheorem lowTwin {self.LOW} := by\n  rfl\n\nend Small')},
             {'Small/lowTwin.md': record_text(self.AUX_DOC)}),
            # A reference turns only from a private theorem to a theorem the change adds; here the proof of `mid`
            # would name `low`, which the canon has, in place of its private copy.
            ('Small.mid differs from its current declaration in the canon',
             {'Small/Mid.lean': module_text(theorem('mid', self.LOW, uses=('low',), proof='rfl', doc=self.LOW_DOC),
                                            imports=('Small.Defs', 'Small.Low'))},
             {}),
            # A public theorem that is not proved in Lean from the allowed axioms takes no private theorem's place.
            ('Small.lowAux is not proved in Lean from the allowed axioms: sorryAx',
             {'Small/Low.lean': self.with_private('lowAux', 'low').replace(
                 f'private theorem lowAux {self.LOW} := by\n  rfl', f'theorem lowAux {self.LOW} := by\n  sorry')},
             {'Small/lowAux.md': record_text(self.AUX_DOC)}),
        )
        for message, modules, records in cases:
            with self.subTest(message=message):
                for folder in ('rewrite', 'records'):
                    shutil.rmtree(output / folder, ignore_errors=True)
                for name, text in modules.items():
                    write(output / 'rewrite/lean' / name, text)
                for name, text in records.items():
                    write(output / 'records' / name, text)
                receipt = self.prepare(output, role='organizer', expect_ok=False)
                self.assertIn(message, '\n'.join(receipt['errors']))

    def test_question_merges_are_published_without_a_build_and_without_a_change(self):
        self.questions('qops', [{'id': 'op-a', 'statement': 'Why do the sums complete squares?', 'grounds': 'Unexplained.'},
                                {'id': 'op-b', 'statement': 'What makes each step a square?', 'grounds': 'Unexplained.'}])
        engine = runtime.Runner(self.instance, self.skill)
        before = self.canon_bytes()
        sid, output = self.organizer(engine)
        organization = {'batch': [], 'merge_questions': [{'from': 'op-a', 'into': 'op-b', 'reason': 'Both ask the same thing.'}]}
        write_json(output / 'organization.json', {**PASS, **organization})
        self.examined(output.parent)
        self.assertEqual(check_session(output.parent), [])
        with patch('runner.start_build', wraps=runtime.start_build) as started:
            job = self.finish(engine, sid)
        started.assert_not_called()
        self.assertEqual(job['status'], 'done', job.get('last_error'))
        event = self.events()[-1]
        published = self.instance / 'knowledge' / event['folder']
        self.assertEqual((event['kind'], event['sequence']), ('organization', 2))
        self.assertEqual(sorted(p.name for p in published.iterdir()), ['applied.json', 'organization.json'])
        self.assertEqual(read_json(published / 'organization.json'), {**PASS, **organization})
        self.assertEqual(read_json(published / 'applied.json'), {'added': [], 'replaced': [], 'records': [], 'retired': []})
        self.assertEqual(self.canon_bytes(), before)
        model = replay(self.instance)
        self.assertEqual(model['question_aliases'], {'op-a': 'op-b'})
        self.assertEqual(model['questions']['op-a']['canonical'], 'op-b')
        self.assertIn('Aliases: op-a', (self.instance / 'knowledge/frontier.md').read_text(encoding='utf-8'))


class TransportCheckTests(PublicationCase):
    """check.py judges no mathematics: it decides whether a session's output can be carried further."""

    @functools.cached_property
    def engine(self):
        """A runner on the test's instance, with a pipeline whose producer and peer the tests install.

        It is made when the test first asks for it. A test that begins with a scenario or with published
        questions asks for those first: the runner then reads them, and a scenario is the one copy of an
        instance that the test is given (InstanceCase.instance)."""
        engine = runtime.Runner(self.instance, self.skill)
        producer = engine.producer('attempt')
        self.pipeline = engine.state['jobs'][producer]['pipeline']
        engine.state['pipelines'][self.pipeline].update(producer='sauthor', peer='speer', stage='peer')
        engine.session_dir('sauthor').mkdir(parents=True)
        engine.save()
        return engine

    def operator_questions(self):
        """The two questions the operator placed on the frontier, for a test whose output names a question."""
        self.questions('qops', [
            {'id': 'op-scale', 'statement': 'Why do the sums complete squares?', 'grounds': 'Unexplained so far.'},
            {'id': 'speer-taken', 'statement': 'What makes each step a square?', 'grounds': 'Unexplained so far.'}])

    def install(self, sid, role, task, folder=None):
        """A session of the pipeline whose output is the given folder. A peer whose output holds a change has had
        it examined, as a peer does before it ends (InstanceCase.examined)."""
        session = self.engine.session_dir(sid)
        if session.exists():
            shutil.rmtree(session)
        session.mkdir(parents=True)
        (session / 'work').mkdir()
        if folder is None:
            (session / 'output').mkdir()
        else:
            shutil.copytree(folder, session / 'output')
        write_json(session / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': role,
                                           'pipeline': self.pipeline, 'task': task, 'user_inputs': []})
        if role == 'peer' and (session / 'output/change.json').is_file():
            self.examined(session)
        return session

    # -- the peer's candidate ---------------------------------------------------------------------------

    def peer_errors(self, change=None, files=None, prepare=True, **options):
        """What the check answers for a peer whose output is this candidate; change adds keys to change.json
        and files adds files, both before the candidate is prepared."""
        folder = self.candidate(prepare=False, **options)
        for name, text in (files or {}).items():
            write(folder / name, text)
        if change:
            write_json(folder / 'change.json', {**read_json(folder / 'change.json'), **change})
        if prepare:
            self.prepare(folder, expect_ok=False)
        return check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder))

    def assert_refused(self, errors, message):
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(message, errors[0])

    def test_a_peer_candidate_is_carried_when_it_is_prepared_and_well_formed(self):
        self.operator_questions()
        proposal = {'id': 'speer-why', 'statement': 'Why is each step a square?', 'grounds': 'The proof does not say.'}
        self.assertEqual(self.peer_errors(
            approaches={'Small/root/induction.md': APPROACH},
            understanding={'op-scale.md': UNDERSTOOD},
            questions=[proposal], resolutions=[{'id': 'settles', 'question': 'op-scale'}]), [])
        self.assert_refused(self.peer_errors(understanding={'q0.md': UNDERSTANDING}), 'is written by the organizer')

    def test_a_peer_candidate_needs_the_receipt_of_prepare_for_exactly_its_files(self):
        self.assert_refused(self.peer_errors(approaches={'Small/root/induction.md': APPROACH}, prepare=False),
                            'the candidate has not been prepared; run commands.prepare')
        session = self.engine.session_dir('speer')
        self.prepare(session / 'output')
        self.assertEqual(check_session(session), [])
        # Any edit after the receipt was written, a new file included, asks for prepare again.
        write(session / 'output/approaches/Small/root/induction.md', FURTHER)
        self.assert_refused(check_session(session), 'the candidate changed after it was prepared; run commands.prepare again')
        self.prepare(session / 'output')
        write(session / 'output/evidence/Small/root/squares.csv', 'n,sum\n1,1\n')
        self.assert_refused(check_session(session), 'the candidate changed after it was prepared')
        self.prepare(session / 'output')
        self.assertEqual(check_session(session), [])
        # What Python leaves beside a script that is run in the folder after the receipt was written is no edit.
        # The check removes it and asks for no new receipt.
        cache = session / 'output/evidence/Small/root/__pycache__/squares.cpython-312.pyc'
        write(cache, 'The compiled form of a module.')
        self.assertEqual(check_session(session), [])
        self.assertFalse(cache.parent.exists())
        # The end decision a peer writes beside its candidate is no part of it. Writing it after the preparation
        # asks for no new one, and its removal by the session's host leaves a later receipt valid.
        decision = session / 'output/end-decision.json'
        write_json(decision, {'request_id': 'r1', 'decision': 'end', 'basis': 'task_completed', 'explanation': 'Done.'})
        self.assertEqual(check_session(session), [])
        self.prepare(session / 'output')
        decision.unlink()
        self.assertEqual(check_session(session), [])
        # A receipt that reports errors does not carry the candidate, and says what prepare said.
        self.assert_refused(self.peer_errors(records={'Small/ghost.md': record_text('A record of nothing.')}),
                            'prepare reported errors: records/Small/ghost.md belongs to no declaration of the canon')

    def test_an_output_without_change_json_is_refused_in_words(self):
        # The candidate passes the check, and then its manifest is taken away. The refusal says in words which file
        # the folder lacks: reading the missing file would answer the session with the system's error text and a path.
        self.assertEqual(self.peer_errors(approaches={'Small/root/induction.md': APPROACH}), [])
        session = self.engine.session_dir('speer')
        (session / 'output/change.json').unlink()
        self.assert_refused(check_session(session), 'Missing file in output/ — change.json')

    def test_any_peer_can_propose_to_replace_the_proof_of_a_statement_whatever_its_task_described(self):
        # Replacing a proof asks nothing of the board: the peer of a pipeline that described no work, and one whose
        # producer described work on another element, can each put a new proof in the place of the root's, and
        # review decides whether it takes that place.
        options = {'replace': {'Small.root': SKETCH}, 'records': {'Small/root.md': ROOT_RECORD}}
        self.assertEqual(self.peer_errors(**options), [])
        write_json(self.engine.session_dir('sauthor') / 'declaration.json',
                   {'work': {**ROOT_WORK['work'], 'elements': ['Small.oddSum']}, 'at': 1})
        self.assertEqual(check_session(self.engine.session_dir('speer')), [])

    # -- the proof of a settled statement -----------------------------------------------------------------

    def settled_canon(self):
        """Statements in each relation to settlement that the replacement of a settled statement's proof
        turns on, published through the real path once for the test process (InstanceCase.scenario):

        low, pair  settled, each through its accepted written proof alone, which names nothing
        base       settled through its accepted proof that is complete in Lean alone, so formal as well
        twin       settled through its own accepted written proof and through that of Small.twinAlt,
                   another proof of the same statement
        heldS      not settled: its written proof is correct and held back
        open3      not settled: it has no proof"""
        def build():
            written = {'low': 'One is the first odd number.', 'pair': 'One plus three is four.',
                       'heldS': 'Add the five terms one at a time.', 'twin': 'Add seven to nine.'}
            body = '\n\n'.join(settled_text(name, proof='rfl' if name == 'base' else 'sorry') for name in SETTLED)
            folder = self.candidate(
                modules={'Small/Settled.lean': module_text(body),
                         'Small/Twin.lean': module_text(theorem('twinAlt', SETTLED['twin'][0], doc=TWIN_ALT),
                                                        imports=('Small.Settled',))},
                records={**{f'Small/{name}.md': record_text(description, weight='unit', proof=written.get(name))
                            for name, (_, description) in SETTLED.items()},
                         'Small/twinAlt.md': record_text(TWIN_ALT, weight='unit', proof='Add the four terms in pairs.',
                                                         proves='Small.twin')})
            self.publish(folder, self.verdicts(folder, **{
                'Small.heldS': {'accepted': False, 'reason': 'Correct; the five terms can be added at once.'}}))

        self.scenario('settled statements', build)
        elements = replay(self.instance)['elements']
        self.assertEqual({name: (elements['Small.' + name]['standing'], elements['Small.' + name]['statement_settled'],
                                 elements['Small.' + name]['statement_formal']) for name in SETTLED},
                         {'low': ('accepted', True, False), 'pair': ('accepted', True, False),
                          'base': ('accepted', True, True), 'twin': ('accepted', True, False),
                          'heldS': ('held', False, False), 'open3': ('no_proof', False, False)})
        self.assertEqual([(elements[n]['standing'], elements[n]['settled']) for n in elements['Small.twin']['proofs']],
                         [('accepted', True), ('accepted', True)])
        self.assertEqual(elements['Small.twin']['proofs'], ['Small.twin', 'Small.twinAlt'])

    @staticmethod
    def sharpened(name='pair', step='rfl', sharp='sorry', written=True, uses=(), imports=('Small.Defs',)):
        """The parts of a candidate that adds `sharpStep` and `sharp`, whose proof names `sharpStep`, and puts in
        the place of the proof of the settled statement `name` one that is complete in Lean and names `sharp`.

        `step` and `sharp` are the last lines of the two added proofs, `uses` is what the proof of `sharpStep`
        names of the canon and `imports` the modules its file reads, and `written` says whether the record of
        `sharp` carries a proof."""
        added = 'Passing from n + 2 to n + 3 adds the odd number 2n + 5.'
        body = '\n\n'.join([theorem('sharpStep', '(n : Nat) : oddSum (n + 3) = oddSum (n + 2) + (2 * n + 5)', uses, step,
                                    doc=added),
                            theorem('sharp', SHARP[0], ['sharpStep'], sharp, doc=SHARP[1])])
        return {'modules': {'Small/Sharp.lean': module_text(body, imports=imports)},
                'records': {'Small/sharpStep.md': record_text(added),
                            'Small/sharp.md': sharp_record() if written else record_text(SHARP[1], weight='unit')},
                'replace': {'Small.' + name: settled_text(name, ['sharp'])},
                'imports': {'Small.' + name: ['Small.Sharp']}}

    def test_the_proof_that_alone_settles_a_statement_is_replaced_only_by_one_under_which_it_stays_settled(self):
        self.settled_canon()
        with self.subTest('what a settled statement has through the proof of one declaration alone'):
            model = replay(self.instance)
            self.assertEqual({name: carried_by(model, 'Small.' + name) for name in (*SETTLED, 'twinAlt', 'root', 'oddSum')},
                             {'low': {'settled'}, 'pair': {'settled'}, 'base': {'settled', 'formal'}, 'twin': set(),
                              'twinAlt': set(), 'heldS': set(), 'open3': set(), 'root': set(), 'oddSum': set()})
        # The pipeline holds no section: a settled statement can no longer be taken, so none is asked for.
        with self.subTest('a proof complete in Lean that names settled statements is carried'):
            self.assertEqual(self.peer_errors(replace={'Small.pair': settled_text('pair', ['low'])}), [])
            # The new proof of a formal statement names only a definition and so stays formal.
            self.assertEqual(self.peer_errors(replace={'Small.base': settled_text('base', proof='simp [oddSum]')}), [])
        with self.subTest('a written proof that names settled statements is carried'):
            # The Lean proof of the settled statement `pair` comes to name what its written argument uses, and the
            # record the canon has keeps that argument: the correction review asks for where a written proof uses
            # a statement that its Lean proof does not name.
            self.assertEqual(self.peer_errors(replace={'Small.pair': settled_text('pair', ['low'], 'sorry')}), [])
            # A new written argument comes with the record that carries it.
            self.assertEqual(self.peer_errors(
                replace={'Small.pair': settled_text('pair', ['low'], 'sorry')},
                records={'Small/pair.md': record_text(SETTLED['pair'][1], weight='unit',
                                                      proof='Add three to the first odd number, which is one.')}), [])
        with self.subTest('a proof that rests on theorems of its own candidate, each with a proof, is carried'):
            # Both added theorems are complete in Lean here, so Lean reports no axiom beyond the allowed ones for
            # the new proof of the formal statement. Whether review accepts them is asked of the assessment.
            self.assertEqual(self.peer_errors(**self.sharpened('base', sharp='rfl')), [])
        # A proof that ends in sorry and whose record has no written proof is no proof.
        incomplete = {'replace': {'Small.pair': settled_text('pair', ['low'], 'sorry')},
                      'records': {'Small/pair.md': record_text(SETTLED['pair'][1], weight='unit')}}
        rests = 'Small.pair is settled, and the new proof of Small.pair rests on '
        formal = 'Small.base is proved in Lean from the allowed axioms, and its new proof is not: Lean reports sorryAx'
        cases = (
            ('Small.pair is settled, and the new proof of Small.pair ends in sorry in Lean and has no written proof in '
             'its record. Keep the existing proof or supply a complete Lean proof', incomplete),
            ('Small.pair is settled, and the new proof of Small.pair names Small.open3, which is not settled',
             {'replace': {'Small.pair': settled_text('pair', ['open3'])}}),
            ('Small.pair is settled, and the new proof of Small.pair names Small.heldS, which is not settled',
             {'replace': {'Small.pair': settled_text('pair', ['heldS'])}}),
            # A written proof is held to the same: what its Lean proof names is what it rests on.
            ('Small.pair is settled, and the new proof of Small.pair names Small.open3, which is not settled',
             {'replace': {'Small.pair': settled_text('pair', ['open3'], 'sorry')}}),
            (rests + 'Small.sharp, which this candidate adds without a proof', self.sharpened(written=False)),
            # `sharpStep` is reached through `sharp`, and what its proof names of the canon is held to the same.
            (rests + 'Small.sharpStep, which this candidate adds without a proof', self.sharpened(step='sorry')),
            (rests + 'Small.sharpStep, a theorem this candidate adds. Its proof uses Small.root, which is not settled',
             self.sharpened(uses=['root'], imports=('Small.Root',))),
            # A formal proof gives way only to another formal proof, which Lean decides when the candidate is
            # prepared: a written proof, a proof complete in Lean that names a statement without a formal proof, and
            # one that rests on a theorem the candidate adds with a written proof each leave the statement without one.
            (formal, {'replace': {'Small.base': settled_text('base', proof='sorry')},
                      'records': {'Small/base.md': record_text(SETTLED['base'][1], weight='unit',
                                                               proof='A sum of no terms is zero.')}}),
            (formal, {'replace': {'Small.base': settled_text('base', ['low'])}}),
            (formal, self.sharpened('base')),
        )
        for message, options in cases:
            with self.subTest(message=message):
                self.assert_refused(self.peer_errors(**options), message)
        with self.subTest('a named proof that is complete in Lean from the allowed axioms and is not settled'):
            # `lowHeld` is another proof of `low`, complete in Lean and held back by review, so `low` has no settled
            # formal proof. Lean reports no axiom beyond the allowed ones for a proof of `base` that names `lowHeld`,
            # and that report decides whether the new proof is formal: the statement stays formal under it.
            evaluated = 'The first odd number is one, by evaluation.'
            held = self.candidate(
                modules={'Small/LowHeld.lean': module_text(theorem('lowHeld', SETTLED['low'][0], proof='rfl',
                                                                   doc=evaluated))},
                records={'Small/lowHeld.md': record_text(evaluated, weight='unit', proves='Small.low')})
            self.publish(held, self.verdicts(held, **{'Small.lowHeld': {'accepted': False}}), engine=self.engine)
            elements = replay(self.instance)['elements']
            self.assertEqual((elements['Small.lowHeld']['formal'], elements['Small.lowHeld']['settled'],
                              elements['Small.low']['statement_formal']), (True, False, False))
            self.assertEqual(self.peer_errors(replace={'Small.base': settled_text('base', ['lowHeld'])},
                                              imports={'Small.base': ['Small.LowHeld']}), [])
        with self.subTest('a statement that is formal through another declaration while its own Lean proof is open'):
            # `low` gains a second proof that is complete in Lean: the statement is formal, and the proof under its
            # own name still ends in sorry. A proof of `base` that names `low` then names a formal statement, and
            # Lean reports the open proof beneath it for the new proof all the same, so that proof is not formal.
            again = self.candidate(
                modules={'Small/LowAgain.lean': module_text(theorem('lowAgain', SETTLED['low'][0], proof='rfl',
                                                                    doc='The first odd number is one, by computation.'))},
                records={'Small/lowAgain.md': record_text('The first odd number is one, by computation.', weight='unit',
                                                          proves='Small.low')})
            self.publish(again, engine=self.engine)
            self.assertTrue(replay(self.instance)['elements']['Small.low']['statement_formal'])
            self.assert_refused(self.peer_errors(replace={'Small.base': settled_text('base', ['low'])}), formal)

    def test_a_replacement_must_keep_the_only_proof_linked_and_independent(self):
        self.settled_canon()
        description = 'The first three odd numbers sum to nine.'
        alternate = theorem('open3Alt', SETTLED['open3'][0], doc=description)
        record = record_text(description, proof='Add one, three and five.', proves='Small.open3')
        self.publish(self.candidate(modules={'Small/OpenAlt.lean': module_text(alternate, imports=('Small.Settled',))},
                                    records={'Small/open3Alt.md': record}), engine=self.engine)
        self.assertEqual(carried_by(replay(self.instance), 'Small.open3Alt'), {'settled'})

        # The only proof of open3 cannot rely on open3 itself.
        for proof in ('exact h1', 'sorry'):
            with self.subTest(proof=proof):
                circular = theorem('open3Alt', SETTLED['open3'][0], ['open3'], proof, doc=description)
                self.assert_refused(self.peer_errors(replace={'Small.open3Alt': circular}),
                                    'Small.open3 is settled, and the new proof of Small.open3Alt names Small.open3, '
                                    'which is settled only through the proof of Small.open3Alt that this candidate '
                                    'replaces')

        # Removing the link loses settlement even when the argument stays the same.
        replace = {'Small.open3Alt': alternate}
        self.assertEqual(self.peer_errors(replace=replace, records={'Small/open3Alt.md': record}), [])
        detached = record_text(description, proof='Add one, three and five.')
        self.assert_refused(self.peer_errors(replace=replace, records={'Small/open3Alt.md': detached}),
                            'Small.open3 would no longer be settled with the new proofs')

    def test_detaching_the_only_formal_proof_would_leave_just_a_written_proof(self):
        self.settled_canon()
        description = 'The first odd number is one by evaluation.'
        alternate = theorem('lowAlt', SETTLED['low'][0], proof='rfl', doc=description)
        self.publish(self.candidate(modules={'Small/LowAlt.lean': module_text(alternate)},
                                    records={'Small/lowAlt.md': record_text(description, proves='Small.low')}),
                     engine=self.engine)
        self.assertEqual(carried_by(replay(self.instance), 'Small.lowAlt'), {'formal'})
        self.assert_refused(self.peer_errors(replace={'Small.lowAlt': alternate},
                                             records={'Small/lowAlt.md': record_text(description)}),
                            'would lose formal settlement of Small.low')

    def test_detaching_an_alternative_preserves_settlement_above_that_name(self):
        self.settled_canon()
        above = theorem('aboveTwin', ': oddSum 4 + 1 = 17', ['twinAlt'])
        self.publish(self.candidate(
            modules={'Small/AboveTwin.lean': module_text(above, imports=('Small.Twin',))},
            records={'Small/aboveTwin.md': record_text('One more than the sum.', proof='Add one to both sides.')}),
            engine=self.engine)
        self.assertTrue(replay(self.instance)['elements']['Small.aboveTwin']['statement_settled'])
        replace = {'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['open3'], doc=TWIN_ALT)}
        self.assertEqual(self.peer_errors(replace=replace), [])
        detached = record_text(TWIN_ALT, proof='Add seven to the sum of the first three terms.')
        self.assert_refused(self.peer_errors(replace=replace, records={'Small/twinAlt.md': detached}),
                            'Small.aboveTwin would no longer be settled')
        # The same change also proves the missing premise under its existing name.
        self.assertEqual(self.peer_errors(replace={**replace, 'Small.open3': settled_text('open3')},
                                          records={'Small/twinAlt.md': detached}), [])

    def test_a_statement_settled_through_another_proof_as_well_leaves_the_replacement_of_either_unconditioned(self):
        self.settled_canon()
        # Each of the two proofs can give way to one that ends in sorry and names a statement without a proof,
        # because the other keeps the statement settled; and, the statement being settled, no section is asked.
        self.assertEqual(self.peer_errors(replace={'Small.twin': settled_text('twin', ['open3'], 'sorry')}), [])
        self.assertEqual(self.peer_errors(replace={
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['open3'], doc=TWIN_ALT)}), [])
        # Replaced by one candidate, neither proof keeps the statement settled for the other, so each new proof
        # is held to what the only proof of a settled statement gives way to.
        self.assert_refused(self.peer_errors(replace={
            'Small.twin': settled_text('twin', ['open3'], 'sorry'),
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['open3'], doc=TWIN_ALT)}),
            'Small.twin is settled only through proofs that this candidate replaces together, and the new proof of '
            'Small.twin names Small.open3, which is not settled')

    def test_new_proofs_of_settled_statements_are_carried_only_when_the_statements_stay_settled_under_all_of_them(self):
        self.settled_canon()
        # Small.low and Small.pair are each settled through one proof. Each new proof names the other statement,
        # which stays settled without the proof it replaces as long as the other old proof stands. With both new
        # proofs in place each statement would rest on the other, and neither would be settled.
        each_other = {'Small.low': settled_text('low', ['pair']), 'Small.pair': settled_text('pair', ['low'])}
        self.assert_refused(self.peer_errors(replace=each_other),
                            'Small.low, Small.pair would no longer be settled with the new proofs of this candidate '
                            'in place')
        # The same holds of written proofs, whose Lean proofs name the statements they rest on.
        self.assert_refused(self.peer_errors(replace={'Small.low': settled_text('low', ['pair'], 'sorry'),
                                                      'Small.pair': settled_text('pair', ['low'], 'sorry')}),
                            'Small.low, Small.pair would no longer be settled with the new proofs of this candidate '
                            'in place')
        # A further proof of Small.low that the same candidate adds keeps Small.low settled, and Small.pair with it.
        again = 'The first odd number is one, by computation.'
        folder = self.candidate(
            replace=each_other,
            modules={'Small/LowAgain.lean': module_text(theorem('lowAgain', SETTLED['low'][0], proof='rfl', doc=again))},
            records={'Small/lowAgain.md': record_text(again, weight='unit', proves='Small.low')})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        # Whether that further proof is accepted is review's to say, so the check of the assessment asks the same
        # under its verdicts. The three proofs are complete in Lean, and confirming them needs the review's own compile.
        session = self.review_of(folder, recorded=True)
        with patch('builtins.print'):
            self.assertEqual(verify(session, 64, 120), 0)
        good = {**self.verdicts(folder), 'formal_check': {'build': read_json(session / 'work/verify/outcome.json')['build']}}
        self.assertEqual(self.review_errors(session, good), [])
        held = self.judged(good, 'Small.lowAgain', accepted=False)
        self.assert_refused(self.review_errors(session, held),
                            'Small.low, Small.pair would no longer be settled under the verdicts of this assessment')
        self.assertEqual(self.review_errors(session, self.judged(held, 'Small.pair', replaces=False)), [])
        # Published with the three proofs accepted, both statements are settled.
        self.publish(folder, engine=self.engine)
        elements = replay(self.instance)['elements']
        self.assertEqual([(elements[name]['uses'], elements[name]['statement_settled'])
                          for name in ('Small.low', 'Small.pair')],
                         [(['Small.pair'], True), (['Small.low'], True)])

    def test_declined_replacements_of_two_proofs_of_one_statement_keep_both_reasons(self):
        self.settled_canon()
        folder = self.candidate(replace={
            'Small.twin': settled_text('twin', ['pair']),
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['pair'], 'rfl', doc=TWIN_ALT)})
        reasons = {'Small.twin': 'The original argument avoids a new premise.',
                   'Small.twinAlt': 'The old alternative works directly with the pairs.'}
        rows = {name: {'replaces': False, 'reason': reason} for name, reason in reasons.items()}
        cid, _ = self.publish(folder, self.verdicts(folder, **rows), engine=self.engine)
        self.assertIsNotNone(cid)
        path = self.canon().approaches / f'Small/twin/declined-{cid}.md'
        entry = parse_approach(path.read_text(encoding='utf-8'))
        for name, reason in reasons.items():
            self.assertIn(f'replacement of `{name}`\n\n> {reason}', entry['sections']['Where it stops'])
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / cid / 'applied.json')['replaced'], [])

    def test_replacements_carried_together_go_to_reconciliation_once_the_statement_would_rest_on_itself_under_them(self):
        self.settled_canon()
        # One candidate replaces both proofs of Small.twin, each by a proof that names Small.pair, which is settled
        # through a proof that names nothing: the peer's check and the review's carry it. A change that waits in
        # the queue ahead of it gives Small.pair a proof that names Small.twin. When the candidate's turn comes,
        # each new proof still passes by itself, since the other old proof of Small.twin keeps Small.pair settled
        # without it. With both in place Small.twin would rest on Small.pair and Small.pair on Small.twin, so the
        # runner asks of the new proofs together: the proofs the canon has stay, and a peer receives the candidate to
        # reconcile, with the reason.
        ahead = self.candidate(replace={'Small.pair': settled_text('pair', ['twin'])})
        with patch.object(InstanceCase, 'drain'):
            self.publish(ahead, engine=self.engine, expect=False)  # queued, and not carried further
        folder = self.candidate(replace={
            'Small.twin': settled_text('twin', ['pair']),
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['pair'], 'rfl', doc=TWIN_ALT)})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        record, engine = self.publish(folder, engine=self.engine, expect=False)
        self.assertIsNone(record)
        self.assertIn('Small.twin would no longer be settled if the runner installed the replacements for',
                      ' '.join(conflict['reason'] for conflict in self.reconciliation(engine, folder)['conflicts']))
        elements = replay(self.instance)['elements']
        self.assertEqual((elements['Small.pair']['uses'], elements['Small.twin']['uses'],
                          elements['Small.twinAlt']['uses'], elements['Small.twin']['statement_settled']),
                         (['Small.twin'], [], [], True))

    def test_a_second_proof_that_rests_on_the_first_does_not_keep_the_statement_settled_for_it(self):
        self.settled_canon()
        # Small.low is given a proof that names Small.pair, and Small.pair a second proof, Small.pairAlt, that
        # names Small.low. Small.pair is then settled through two proofs, of which the second rests on the first.
        self.publish(self.candidate(replace={'Small.low': settled_text('low', ['pair'])}), engine=self.engine)
        another = 'The first two odd numbers sum to four, from the first.'
        self.publish(self.candidate(
            modules={'Small/PairAlt.lean': module_text(theorem('pairAlt', SETTLED['pair'][0], ['low'], 'rfl', doc=another),
                                                       imports=('Small.Settled',))},
            records={'Small/pairAlt.md': record_text(another, weight='unit', proves='Small.pair')}), engine=self.engine)
        elements = replay(self.instance)['elements']
        self.assertEqual([(name, elements[name]['settled']) for name in elements['Small.pair']['proofs']],
                         [('Small.pair', True), ('Small.pairAlt', True)])
        # A new proof of Small.pair that review confirms and accepts takes the place of the first. One that review
        # does not confirm would leave Small.pairAlt waiting for Small.low, and Small.low for Small.pair.
        folder = self.candidate(replace={'Small.pair': settled_text('pair', proof='sorry')})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        session = self.review_of(folder)
        good = self.verdicts(folder)
        self.assertEqual(self.review_errors(session, good), [])
        unconfirmed = self.judged(good, 'Small.pair', correct='not_confirmed', accepted=False)
        self.assert_refused(self.review_errors(session, unconfirmed),
                            'Small.pair would no longer be settled under the verdicts of this assessment')
        self.assertEqual(self.review_errors(session, self.judged(unconfirmed, 'Small.pair', replaces=False)), [])

    def test_a_carried_replacement_goes_to_reconciliation_once_the_statement_would_no_longer_stay_settled(self):
        self.settled_canon()
        # While Small.twinAlt keeps Small.twin settled, the peer's check asks nothing of a new proof of Small.twin
        # that ends in sorry and names a statement without a proof, as the test before this one shows. A
        # comprehensive review then withdraws the confirmation of Small.twinAlt while the candidate waits, so
        # Small.twin is settled through its own proof alone. The review confirms and accepts the new proof, which
        # is all that its check asks, and the runner makes the peer's check again on the research as it now is
        # when it applies the candidate: the proof the canon has stays, and a peer receives the candidate to
        # reconcile, with the reason.
        folder = self.candidate(replace={'Small.twin': settled_text('twin', ['open3'], 'sorry')})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        self.event('v1', 'review', comprehensive([finding('The four terms are paired in the wrong order.',
                                                          version=1, invalidates=['Small.twinAlt'])]))
        engine = runtime.Runner(self.instance, self.skill)  # the runner as it stands after that review
        self.assertEqual(carried_by(engine.model, 'Small.twin'), {'settled'})
        before = self.canon_bytes()
        record, _ = self.publish(folder, engine=engine, expect=False)
        self.assertIsNone(record)
        self.assertIn('Small.twin is settled, and the new proof of Small.twin names Small.open3, which is not settled',
                      ' '.join(conflict['reason'] for conflict in self.reconciliation(engine, folder)['conflicts']))
        self.assertEqual(self.canon_bytes(), before)
        twin = replay(self.instance)['elements']['Small.twin']
        self.assertEqual((twin['lean_proof'], twin['uses'], twin['statement_settled']), ('sorry', [], True))

    def test_a_replacement_that_no_longer_keeps_its_statement_settled_is_held_back_and_the_rest_published(self):
        # As in the test before this one, the proof of Small.twin comes to settle its statement alone while the
        # candidate waits, and the new proof would no longer keep it settled. The candidate also adds an element
        # of its own, which does not rest on that proof: the element is published with the review's verdict, and
        # the replacement, with its record, goes to a peer to reconcile.
        self.settled_canon()
        third = 'The first three odd numbers sum to nine, counted again.'
        folder = self.candidate(
            replace={'Small.twin': settled_text('twin', ['open3'], 'sorry')},
            modules={'Small/Again.lean': module_text(theorem('nineAgain', SETTLED['open3'][0], doc=third),
                                                     imports=('Small.Settled',))},
            records={'Small/twin.md': record_text(SETTLED['twin'][1], weight='unit', proof='Add seven to nine again.'),
                     'Small/nineAgain.md': record_text(third, weight='unit', proof='Add one, three and five.')})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        self.event('v1', 'review', comprehensive([finding('The four terms are paired in the wrong order.',
                                                          version=1, invalidates=['Small.twinAlt'])]))
        engine = runtime.Runner(self.instance, self.skill)
        record = (self.canon().records / 'Small/twin.md').read_bytes()
        assessment = self.verdicts(folder)
        # The finding confirms the proposed argument. Only the independent addition enters.
        assessment['findings'] = [finding('The deduction from the stated premise is correct.', status='cleared',
                                          version='candidate', validates=['Small.twin'])]
        cid, _ = self.publish(folder, assessment, engine=engine)
        model = replay(self.instance)
        self.assertEqual(model['findings'][-1]['unapplied'], ['Small.twin'])
        elements = model['elements']
        self.assertNotIn('later_review', elements['Small.twin']['verdict'])
        self.assertEqual((elements['Small.nineAgain']['standing'], elements['Small.twin']['lean_proof'],
                          elements['Small.twin']['uses']), ('accepted', 'sorry', []))
        self.assertEqual((self.canon().records / 'Small/twin.md').read_bytes(), record)
        applied = read_json(self.instance / 'knowledge/changes' / cid / 'applied.json')
        self.assertEqual((applied['replaced'], applied['withheld']['replace'], applied['withheld']['texts']),
                         ([], ['Small.twin'], ['records/Small/twin.md']))
        material = read_json(engine.session_dir(engine.state['pipelines'][applied['withheld']['pipeline']]['producer'])
                             / 'output/reconciliation/conflicts.json')
        self.assertIn('Small.twin is settled, and the new proof of Small.twin names Small.open3, which is not settled',
                      ' '.join(conflict['reason'] for conflict in material['conflicts']))
        self.assertEqual(([row['declaration'] for row in material['proofs']], material['whole']), (['Small.twin'], False))

    def test_a_replacement_review_did_not_accept_goes_to_reconciliation_once_its_proof_alone_settles_the_statement(self):
        self.settled_canon()
        # While Small.twinAlt keeps Small.twin settled, the check of the review asks no verdict of a new proof
        # that takes the place of the proof of Small.twin: here that proof is complete in Lean and names nothing,
        # and review leaves it undetermined. A change that waits in the queue ahead of the candidate gives
        # Small.twinAlt a proof that names a statement without a proof, so when the candidate's turn comes
        # Small.twin is settled through its own proof alone. The runner asks again what the check of the review
        # asks in that case: the proof the canon has stays, and a peer receives the candidate to reconcile, with the
        # reason.
        ahead = self.candidate(replace={
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['open3'], doc=TWIN_ALT)})
        with patch.object(InstanceCase, 'drain'):
            self.publish(ahead, engine=self.engine, expect=False)  # queued, and not carried further
        folder = self.candidate(replace={'Small.twin': settled_text('twin')})
        undetermined = self.verdicts(folder, **{'Small.twin': {'correct': 'undetermined', 'accepted': False}})
        record, engine = self.publish(folder, undetermined, engine=self.engine, expect=False)
        self.assertIsNone(record)
        self.assertEqual(carried_by(engine.model, 'Small.twin'), {'settled'})
        reason = ' '.join(conflict['reason'] for conflict in self.reconciliation(engine, folder)['conflicts'])
        self.assertIn('providing settlement of Small.twin', reason)
        self.assertIn('Check the verdicts and reasons in assessment.json for Small.twin. '
                      'Each of these proofs lacks confirmation, acceptance or both.', reason)
        elements = replay(self.instance)['elements']
        self.assertEqual((elements['Small.twinAlt']['uses'], elements['Small.twin']['lean_proof'],
                          elements['Small.twin']['statement_settled']), (['Small.open3'], 'sorry', True))

    def test_a_written_proof_takes_the_place_of_the_written_proof_that_alone_settles_a_statement(self):
        self.settled_canon()
        # The Lean proof of `pair`, which is settled through its written proof alone, comes to name `low`, which
        # the written argument uses; the record the canon has keeps that argument. This is the correction review
        # asks for where a written proof uses a statement that its Lean proof does not name.
        folder = self.candidate(replace={'Small.pair': settled_text('pair', ['low'], 'sorry')})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        # The statement stays settled only under a new proof that review confirms and accepts.
        session = self.review_of(folder)
        good = self.verdicts(folder)
        self.assertEqual(self.review_errors(session, good), [])
        errors = self.review_errors(session, self.judged(good, 'Small.pair', accepted=False))
        self.assert_refused(errors, 'Small.pair: this replacement must preserve settlement')
        self.assertIn('"replaces": false', errors[0])
        self.assertEqual(self.review_errors(session, self.judged(good, 'Small.pair', accepted=False, replaces=False)),
                         [])
        before = self.canon().load_index()['entries']['Small.pair']['source_sha']
        self.publish(folder, engine=self.engine)
        pair = replay(self.instance)['elements']['Small.pair']
        self.assertEqual((pair['lean_proof'], pair['written_proof'], pair['uses'], pair['standing'],
                          pair['statement_settled'], pair['statement_formal']),
                         ('sorry', True, ['Small.low'], 'accepted', True, False))
        self.assertNotEqual(self.canon().load_index()['entries']['Small.pair']['source_sha'], before)
        self.assertTrue(list((self.canon().history / 'Small/pair').glob('*-proof.md')))

    def test_a_written_replacement_whose_named_statement_is_no_longer_settled_goes_to_reconciliation(self):
        self.settled_canon()
        # The new written proof of `pair` names `low`, which is settled when the peer and the review check the
        # candidate. A comprehensive review then withdraws the confirmation of the proof of `low` while the
        # candidate waits, and the runner asks again when it applies the candidate.
        folder = self.candidate(replace={'Small.pair': settled_text('pair', ['low'], 'sorry')})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        self.event('v1', 'review', comprehensive([finding('The first odd number is miscounted.',
                                                          version=1, invalidates=['Small.low'])]))
        engine = runtime.Runner(self.instance, self.skill)
        before = self.canon_bytes()
        record, _ = self.publish(folder, engine=engine, expect=False)
        self.assertIsNone(record)
        self.assertIn('Small.pair is settled, and the new proof of Small.pair names Small.low, which is not settled',
                      ' '.join(conflict['reason'] for conflict in self.reconciliation(engine, folder)['conflicts']))
        self.assertEqual(self.canon_bytes(), before)
        pair = replay(self.instance)['elements']['Small.pair']
        self.assertEqual((pair['uses'], pair['statement_settled']), ([], True))

    def test_a_written_proof_does_not_take_from_another_theorem_its_proof_in_lean_from_the_allowed_axioms(self):
        self.settled_canon()
        # `base` gains a second formal proof, so the statement stays formal whichever of the two gives way, and
        # `usesBase`, a formal proof of another statement, names `base` in Lean.
        another, user = 'The empty sum is zero, by computation.', 'Zero added to the empty sum is zero.'
        body = '\n\n'.join([theorem('baseAlt', SETTLED['base'][0], proof='rfl', doc=another),
                             theorem('usesBase', ': oddSum 0 + 0 = 0', ['base'], 'rfl', doc=user)])
        self.publish(self.candidate(
            modules={'Small/BaseAlt.lean': module_text(body, imports=('Small.Settled',))},
            records={'Small/baseAlt.md': record_text(another, weight='unit', proves='Small.base'),
                     'Small/usesBase.md': record_text(user, weight='unit')}), engine=self.engine)
        model = replay(self.instance)
        self.assertEqual(carried_by(model, 'Small.base'), set())
        self.assertEqual((model['elements']['Small.usesBase']['formal'],
                          model['elements']['Small.usesBase']['statement_formal']), (True, True))
        # A written proof of `base` would leave `usesBase` without its proof in Lean from the allowed axioms.
        errors = self.peer_errors(replace={'Small.base': settled_text('base', proof='sorry')},
                                  records={'Small/base.md': record_text(SETTLED['base'][1], weight='unit',
                                                                        proof='A sum of no terms is zero.')})
        self.assert_refused(errors, 'Small.base is proved in Lean from the allowed axioms, and its new proof is not')
        self.assertIn('Lean proves Small.usesBase from the allowed axioms now and would not with this change: its '
                      'proof reaches the new proof of Small.base, which fails the same check', errors[0])

    def test_a_formal_proof_whose_new_proof_rests_on_a_replacement_review_declined_goes_to_a_new_peer(self):
        self.settled_canon()
        # One candidate gives the formal statement `base` a new proof complete in Lean that names `pair`, and the
        # written proof of `pair` a proof complete in Lean. Prepared together, the new proof of `base` is formal,
        # and the peer's check and the review's carry it. Review declines the new proof of `pair`, so the proof of
        # `base` would rest on the written one, and Lean reports sorryAx for it when the runner builds the
        # candidate as it would publish it: the proofs the canon has stay, and a new peer receives the reason.
        folder = self.candidate(replace={'Small.base': settled_text('base', ['pair']), 'Small.pair': settled_text('pair')})
        self.assertEqual(read_json(folder / 'prepared.json')['entries']['Small.base']['axioms'], [])
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        before = self.canon_bytes()
        record, engine = self.publish(folder, self.verdicts(folder, **{'Small.pair': {'replaces': False}}),
                                      engine=self.engine, expect=False)
        self.assertIsNone(record)
        self.assertIn('Small.base is proved in Lean from the allowed axioms, and its new proof is not: Lean reports '
                      'sorryAx for it', self.replacement_peer(engine, folder)['previous_error'])
        self.assertEqual(self.canon_bytes(), before)
        base = replay(self.instance)['elements']['Small.base']
        self.assertEqual((base['uses'], base['formal'], base['statement_formal']), ([], True, True))

    def test_the_proof_of_a_statement_that_is_not_settled_is_replaced_without_conditions_on_its_settlement(self):
        self.settled_canon()
        # A held proof settles nothing, so a proof that ends in sorry and names a statement without a proof is
        # carried in its place, by any peer.
        self.assertEqual(self.peer_errors(replace={'Small.heldS': settled_text('heldS', ['open3'], 'sorry')}), [])

    def test_a_peer_candidate_is_refused_for_what_a_machine_can_decide_about_its_written_part(self):
        # The rules for question proposals, resolutions and understanding texts are checked with the questions
        # (test_questions.QuestionCheckTests); the other machine-decidable rules of the written part are here.
        cases = (
            ('the folder must match an element in the canon or the candidate',
             {'approaches': {'Small/ghost/induction.md': APPROACH}}),
            ("invalid identifier: 'two words'", {'approaches': {'Small/root/two words.md': APPROACH}}),
            ('only the organizer retires an alternative proof',
             {'change': {'retire': [{'alternative': 'Small.root', 'into': 'Small.root', 'reason': 'No.'}]}}),
            ('unknown key in change.json: verdict', {'change': {'verdict': 'accepted'}}),
            ('the "## Review" section is written at publication using the reviewer’s comments',
             {'approaches': {'Small/root/induction.md': APPROACH + '\n## Review\n\nA fine piece of work.\n'}}),
        )
        for message, options in cases:
            with self.subTest(message=message, options=options):
                self.assert_refused(self.peer_errors(**options), message)

    def test_an_approach_entry_stands_under_its_statement_and_not_under_another_proof_of_it(self):
        self.settled_canon()
        # Small.twinAlt is another proof of Small.twin. An entry under its name would be printed by no view of
        # Small.twin, so the check names the folder of the statement.
        self.assert_refused(self.peer_errors(approaches={'Small/twinAlt/induction.md': APPROACH}),
                            'approaches/Small/twinAlt/induction.md: Small.twinAlt is another proof of Small.twin. '
                            'Put this approach entry under the statement it addresses — '
                            'approaches/Small/twin/induction.md')
        self.assertEqual(self.peer_errors(approaches={'Small/open3/induction.md': APPROACH}), [])
        # A declaration that the candidate itself adds as another proof of Small.open3 is not in the research yet.
        # Its record says which statement it proves, and an entry under its name is refused in the same way.
        added = {'modules': {'Small/Third.lean': module_text(theorem('open3Alt', SETTLED['open3'][0]),
                                                             imports=('Small.Settled',))},
                 'records': {'Small/open3Alt.md': record_text('The first three odd numbers sum to nine, by another '
                                                              'argument.', weight='unit', proof='Add five to four.',
                                                              proves='Small.open3')}}
        self.assert_refused(self.peer_errors(approaches={'Small/open3Alt/induction.md': APPROACH}, **added),
                            'approaches/Small/open3Alt/induction.md: Small.open3Alt is another proof of Small.open3. '
                            'Put this approach entry under the statement it addresses — '
                            'approaches/Small/open3/induction.md')
        self.assertEqual(self.peer_errors(approaches={'Small/open3/induction.md': APPROACH}, **added), [])

    # -- the review of a candidate ------------------------------------------------------------------------

    def review_of(self, folder, recorded=False):
        """A review session that was assigned the frozen candidate `folder` and has written its feedback. With
        `recorded`, the runner's state holds the session as well."""
        task = {'kind': 'candidate', 'candidate': str(folder), 'candidate_hashes': runtime.tree_hashes(folder)}
        session = self.install('sreview', 'review', task)
        (session / 'output/feedback.md').write_text('Independent assessment.', encoding='utf-8')
        if recorded:
            self.engine.state['sessions']['sreview'] = session_record('sreview', 'review', None, started_at=1, exit_code=0)
            self.engine.save()
        return session

    def test_the_check_lists_what_another_publication_changed_under_a_prepared_candidate(self):
        # A peer still at work can act on an overlap. The check lists it and refuses nothing, and a publication
        # that changed nothing the candidate replaces is not mentioned.
        peer = self.install('speer', 'peer', {'source_role': 'attempt'}, self.induction())
        self.note('Each term is odd.', engine=self.engine)
        self.assertEqual(check_report(peer), {'ok': True, 'errors': []})
        self.publish(self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD}),
                     engine=self.engine)
        report = check_report(peer)
        self.assertEqual((report['ok'], report['errors']), (True, []))
        self.assertEqual([item.get('declaration') or item['text'] for item in report['overlaps']],
                         ['Small.root', 'records/Small/root.md'])
        self.assertIn('was replaced by another publication', report['overlaps'][0]['reason'])

    def reviewed(self, proved=False):
        """A frozen candidate with every kind of element review judges: a definition, a statement without
        a proof, a statement proved in Lean, and the root with a new informal proof. With proved, the canon
        already has a proof of the root, so the new one would take its place."""
        if proved:
            self.held_sketch()
        more = module_text('''/-- The sum of the first `n` even numbers. -/
def evenSum : Nat → Nat
  | 0 => 0
  | n + 1 => evenSum n + 2 * (n + 1)

/-- Adding the next odd number. -/
theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by
  rfl

/-- A lead: the even sum exceeds the odd sum by `n`. -/
theorem lead (n : Nat) : evenSum n = oddSum n + n := by
  sorry''')
        folder = self.candidate(
            modules={'Small/More.lean': more}, replace={'Small.root': INFORMAL}, imports={'Small.root': ['Small.More']},
            records={'Small/root.md': ROOT_RECORD, 'Small/oddSum_succ.md': STEP_RECORD,
                     'Small/evenSum.md': record_text('The sum of the first n even numbers.'),
                     'Small/lead.md': record_text('The even sum exceeds the odd sum by n; not proved.')},
            questions=[{'id': 'speer-why', 'statement': 'Why is each step a square?', 'grounds': 'The proof does not say.'}])
        self.assertEqual(read_json(folder / 'prepared.json')['added'], ['Small.evenSum', 'Small.lead', 'Small.oddSum_succ'])
        return folder, self.review_of(folder, recorded=True)

    def review_errors(self, session, assessment):
        write_json(session / 'output/assessment.json', assessment)
        return check_session(session)

    @staticmethod
    def judged(assessment, element, **changes):
        """The assessment with one element's verdict changed."""
        rows = [{**row, **changes} if row['element'] == element else row for row in assessment['elements']]
        return {**assessment, 'elements': rows}

    def test_review_judges_each_element_of_the_candidate_exactly_once_and_within_the_rules(self):
        folder, session = self.reviewed(proved=True)
        # The proof that is complete in Lean is left undetermined here, so that no formal check is due.
        good = self.verdicts(folder, **{'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}})
        self.assertEqual([(row['element'], row['correct'], row['accepted'], row.get('replaces')) for row in good['elements']],
                         [('Small.evenSum', 'not_applicable', False, None), ('Small.lead', 'not_applicable', False, None),
                          ('Small.oddSum_succ', 'undetermined', False, None), ('Small.root', 'confirmed', True, True)])
        self.assertEqual(self.review_errors(session, good), [])
        # A new proof that is correct and held back, or one that does not take the place of the old one, is
        # judged like any other; review does not gate.
        self.assertEqual(self.review_errors(session, self.judged(good, 'Small.root', accepted=False)), [])
        self.assertEqual(self.review_errors(session, self.judged(good, 'Small.root', correct='not_confirmed',
                                                                 accepted=False, replaces=False)), [])
        rows = good['elements']
        once = 'judge each element the candidate adds or whose proof it replaces exactly once'
        without_replaces = [{k: v for k, v in row.items() if k != 'replaces'} for row in rows]
        cases = (
            (once, {**good, 'elements': rows[1:]}),
            (once, {**good, 'elements': rows + [rows[0]]}),
            (once, {**good, 'elements': rows[1:] + [{**rows[0], 'element': 'Small.oddSum'}]}),
            ('assessment.elements: array required', {k: v for k, v in good.items() if k != 'elements'}),
            ('Small.root: correct is one of confirmed, not_confirmed, undetermined, not_applicable',
             self.judged(good, 'Small.root', correct='supported')),
            ('Small.lead: accepted must be Boolean', self.judged(good, 'Small.lead', accepted=None)),
            ('Small.lead: reason: nonempty text required', self.judged(good, 'Small.lead', reason=' ')),
            ('Small.root has a proof; judge whether it is correct',
             self.judged(good, 'Small.root', correct='not_applicable', accepted=False)),
            ('Small.oddSum_succ has a proof; judge whether it is correct',
             self.judged(good, 'Small.oddSum_succ', correct='not_applicable')),
            ('Small.evenSum has no proof to judge; use "correct": "not_applicable" and "accepted": false',
             self.judged(good, 'Small.evenSum', correct='confirmed')),
            ('Small.lead has no proof to judge', self.judged(good, 'Small.lead', correct='not_confirmed')),
            ('Small.lead has no proof to judge; use "correct": "not_applicable" and "accepted": false',
             self.judged(good, 'Small.lead', accepted=True)),
            ('Small.root: only a proof confirmed as correct can be accepted',
             self.judged(good, 'Small.root', correct='undetermined')),
            ('Small.root: only a proof confirmed as correct can be accepted',
             self.judged(good, 'Small.root', correct='not_confirmed')),
            ('Small.root already has a proof in the canon; say with "replaces"', {**good, 'elements': without_replaces}),
            ('Small.root already has a proof in the canon; say with "replaces"',
             self.judged(good, 'Small.root', replaces='yes')),
            ('publish must be Boolean', {**good, 'publish': 'yes'}),
            ('assessment.reason', {**good, 'reason': ''}),
            ('assessment.contribution', {k: v for k, v in good.items() if k != 'contribution'}),
            ('absent.md is not a file inside the folder', {**good, 'feedback': 'absent.md'}),
            ('assessment.feedback: a file reference is a relative path written with "/" and without "..": ../input.json',
             {**good, 'feedback': '../input.json'}),
        )
        for message, assessment in cases:
            with self.subTest(message=message):
                self.assert_refused(self.review_errors(session, assessment), message)

    def test_a_first_proof_enters_with_review_s_verdict_and_is_not_asked_whether_it_replaces(self):
        folder = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        session = self.review_of(folder)
        good = self.verdicts(folder)
        self.assertEqual(self.review_errors(session, good), [])
        row = {k: v for k, v in good['elements'][0].items() if k != 'replaces'}
        self.assertEqual(self.review_errors(session, {**good, 'elements': [row]}), [])
        # Whatever the verdict, the first proof enters; a later session does the repair (design record, 10.2).
        self.assertEqual(self.review_errors(session, {**good, 'elements': [{**row, 'correct': 'not_confirmed',
                                                                             'accepted': False}]}), [])
        self.assert_refused(self.review_errors(session, {**good, 'elements': [{**row, 'replaces': False}]}),
                            'Small.root has no proof in the canon yet, so its first proof enters with your verdict')

    def test_review_comments_on_each_approach_entry_and_understanding_text_of_the_candidate_or_gives_null(self):
        # entry_reviews names every approach entry and understanding text of the candidate by its path in the
        # candidate, with review's commentary on it or null; a text that it leaves out, a path that is no such
        # text and an empty commentary are refused. An excluded candidate publishes no text, and its assessment
        # needs none.
        self.questions('qops', [{'id': 'op-a', 'statement': 'What does op-a ask?', 'grounds': 'Unexplained.'}])
        folder = self.candidate(approaches={'Small/root/induction.md': APPROACH, 'Small/root/pairing.md': APPROACH},
                                understanding={'op-a.md': UNDERSTANDING})
        session = self.review_of(folder)
        good = self.verdicts(folder)
        texts = ['approaches/Small/root/induction.md', 'approaches/Small/root/pairing.md', 'questions/op-a.md']
        self.assertEqual(sorted(good['entry_reviews']), texts)
        self.assertEqual(self.review_errors(session, good), [])
        self.assertEqual(self.review_errors(session, {**good, 'entry_reviews': dict.fromkeys(texts)}), [])
        reviews = good['entry_reviews']
        without = {k: v for k, v in good.items() if k != 'entry_reviews'}
        cases = (
            ('entry_reviews: an object required', without),
            ('entry_reviews: an object required', {**good, 'entry_reviews': [ENTRY_REVIEW]}),
            ('entry_reviews is missing a judgment for questions/op-a.md',
             {**good, 'entry_reviews': {k: v for k, v in reviews.items() if k != 'questions/op-a.md'}}),
            ('entry_reviews names approaches/Small/root/direct.md, outside the set of approach entries and '
             'question accounts in this candidate',
             {**good, 'entry_reviews': {**reviews, 'approaches/Small/root/direct.md': ENTRY_REVIEW}}),
            ('entry_reviews names Small/root/pairing.md',
             {**good, 'entry_reviews': {**reviews, 'Small/root/pairing.md': ENTRY_REVIEW}}),
            ('entry_reviews: approaches/Small/root/pairing.md must have nonempty text or null',
             {**good, 'entry_reviews': {**reviews, 'approaches/Small/root/pairing.md': ' '}}),
        )
        for message, assessment in cases:
            with self.subTest(message=message):
                self.assert_refused(self.review_errors(session, assessment), message)
        excluded = {**without, 'publish': False,
                    'questions': [{**row, 'verdict': 'revise'} for row in good['questions']]}
        self.assertEqual(self.review_errors(session, excluded), [])
        # A candidate without such texts needs no member.
        plain = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        session = self.review_of(plain)
        self.assertEqual(self.review_errors(session, {k: v for k, v in self.verdicts(plain).items()
                                                      if k != 'entry_reviews'}), [])
        self.assertEqual(self.review_errors(session, self.verdicts(plain)), [])

    def test_replaces_is_refused_on_an_element_the_candidate_adds(self):
        # The canon has a proof of the root. A declaration that proves the root under another name is an
        # addition all the same: it enters beside that proof with review's verdict, so "replaces" is not asked of it.
        self.held_sketch()
        alternative = module_text('/-- Another proof of the root, by pairing terms. -/\n'
                                  'theorem root_alt (n : Nat) : oddSum n = n * n := by\n  sorry')
        folder = self.candidate(modules={'Small/Alt.lean': alternative},
                                records={'Small/root_alt.md': record_text('The root, proved by pairing terms.', proves='Small.root',
                                                                          proof='Pair each odd number with a gnomon.')})
        receipt = read_json(folder / 'prepared.json')
        self.assertEqual((receipt['added'], receipt['replaced']), (['Small.root_alt'], []))
        session = self.review_of(folder)
        good = self.verdicts(folder)
        self.assertEqual(self.review_errors(session, good), [])
        for value in (True, False):
            with self.subTest(replaces=value):
                self.assert_refused(self.review_errors(session, self.judged(good, 'Small.root_alt', replaces=value)),
                                    'Small.root_alt is added by the candidate. Use "replaces" only for a proof that '
                                    'would take the place of an existing proof')

    def test_a_proof_that_alone_settles_a_statement_gives_way_only_to_a_new_proof_review_confirms_and_accepts(self):
        self.settled_canon()
        # The candidate replaces the proof that alone settles Small.pair, by one that the peer's check carries,
        # and one of the two proofs that settle Small.twin.
        folder = self.candidate(replace={'Small.pair': settled_text('pair', ['low']),
                                         'Small.twin': settled_text('twin', ['low'], 'sorry')})
        session = self.review_of(folder, recorded=True)
        # Confirming the new proof of Small.pair, which is complete in Lean, needs the review's own compile.
        with patch('builtins.print'):
            self.assertEqual(verify(session, 64, 120), 0)
        good = {**self.verdicts(folder), 'formal_check': {'build': read_json(session / 'work/verify/outcome.json')['build']}}
        self.assertEqual([(row['element'], row['correct'], row['accepted'], row['replaces']) for row in good['elements']],
                         [('Small.pair', 'confirmed', True, True), ('Small.twin', 'confirmed', True, True)])
        self.assertEqual(self.review_errors(session, good), [])
        message = 'Small.pair: this replacement must preserve settlement'
        for verdict in ({'correct': 'confirmed', 'accepted': False}, {'correct': 'not_confirmed', 'accepted': False},
                        {'correct': 'undetermined', 'accepted': False}):
            with self.subTest(**verdict):
                errors = self.review_errors(session, self.judged(good, 'Small.pair', replaces=True, **verdict))
                self.assert_refused(errors, message)
                self.assertIn('"replaces": false', errors[0])
                # Leaving the old proof in place is open under every verdict.
                self.assertEqual(self.review_errors(session, self.judged(good, 'Small.pair', replaces=False, **verdict)), [])
                # Small.twin stays settled through Small.twinAlt, so its new proof may take the place of the old one
                # under any verdict.
                self.assertEqual(self.review_errors(session, self.judged(good, 'Small.twin', replaces=True, **verdict)), [])

    def test_two_proofs_that_settle_a_statement_give_way_together_only_to_proofs_review_confirms_and_accepts(self):
        self.settled_canon()
        # The candidate replaces both proofs that settle Small.twin, each by a proof that is complete in Lean and
        # names a settled statement, so the peer's check carries it. Replaced together, neither old proof keeps
        # the statement settled for the other.
        folder = self.candidate(replace={
            'Small.twin': settled_text('twin', ['low']),
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['low'], 'rfl', doc=TWIN_ALT)})
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        session = self.review_of(folder, recorded=True)
        # Confirming the two new proofs, which are complete in Lean, needs the review's own compile.
        with patch('builtins.print'):
            self.assertEqual(verify(session, 64, 120), 0)
        good = {**self.verdicts(folder), 'formal_check': {'build': read_json(session / 'work/verify/outcome.json')['build']}}
        self.assertEqual(self.review_errors(session, good), [])
        held = {'correct': 'confirmed', 'accepted': False}
        errors = self.review_errors(session, self.judged(good, 'Small.twinAlt', replaces=True, **held))
        self.assert_refused(errors, 'Small.twinAlt: this replacement must preserve settlement')
        self.assertIn('"replaces": false', errors[0])
        # Once review leaves the old proof of Small.twinAlt in place, the statement stays settled through it, and
        # the new proof of Small.twin may take the place of the old one under any verdict.
        kept = self.judged(good, 'Small.twinAlt', replaces=False, **held)
        self.assertEqual(self.review_errors(session, kept), [])
        self.assertEqual(self.review_errors(session, self.judged(kept, 'Small.twin', replaces=True, **held)), [])

    def test_a_new_proof_that_rests_on_theorems_of_its_candidate_takes_the_place_only_when_review_accepts_them(self):
        self.settled_canon()
        # The candidate adds Small.sharpStep, proved in Lean, and Small.sharp, whose written proof names it, and
        # derives Small.pair, which is settled through its own proof alone, from Small.sharp in Lean.
        folder = self.candidate(**self.sharpened())
        self.assertEqual(check_session(self.install('speer', 'peer', {'source_role': 'attempt'}, folder)), [])
        session = self.review_of(folder)
        good = self.verdicts(folder)
        self.assertEqual([(row['element'], row['correct'], row['accepted'], row.get('replaces')) for row in good['elements']],
                         [('Small.sharp', 'confirmed', True, None), ('Small.sharpStep', 'confirmed', True, None),
                          ('Small.pair', 'confirmed', True, True)])
        # A theorem the new proof rests on that review holds back or does not confirm is not settled, and the
        # statement would rest on it: the refusal names it, also where the new proof reaches it through another.
        for name, verdict in (('Small.sharp', {'accepted': False}),
                              ('Small.sharpStep', {'correct': 'not_confirmed', 'accepted': False})):
            with self.subTest(name=name):
                self.assert_refused(self.review_errors(session, self.judged(good, name, **verdict)),
                                    f'Small.pair: this replacement depends on {name}, a theorem added by the candidate')
        # Leaving the old proof in place is open. The candidate is then published without the replacement: the
        # added theorems enter with their verdicts, and the statement stays settled through the proof it had.
        held = self.judged(self.judged(good, 'Small.sharp', accepted=False), 'Small.pair', replaces=False)
        self.publish(folder, held, engine=self.engine)
        elements = replay(self.instance)['elements']
        self.assertEqual({name: (elements['Small.' + name]['standing'], elements['Small.' + name]['settled'])
                          for name in ('sharp', 'sharpStep')}, {'sharp': ('held', False), 'sharpStep': ('accepted', True)})
        pair = elements['Small.pair']
        self.assertEqual((pair['lean_proof'], pair['uses'], pair['statement_settled']), ('sorry', [], True))
        # Where review confirms and accepts the added theorem with the new proof, both are settled afterwards.
        wide = ('(n : Nat) : oddSum (n + 1) = (n + 1) * (n + 1)',
                'The sum of the first n + 1 odd numbers is the square of n + 1.')
        second = self.candidate(
            modules={'Small/Wide.lean': module_text(theorem('wide', wide[0], doc=wide[1]))},
            records={'Small/wide.md': record_text(wide[1], weight='unit', proof='By induction on $n$.')},
            replace={'Small.low': settled_text('low', ['wide'])}, imports={'Small.low': ['Small.Wide']})
        self.publish(second, engine=self.engine)
        elements = replay(self.instance)['elements']
        self.assertEqual([(elements[name]['standing'], elements[name]['settled'], elements[name]['lean_proof'])
                          for name in ('Small.wide', 'Small.low')],
                         [('accepted', True, 'sorry'), ('accepted', True, 'complete')])
        self.assertEqual(elements['Small.low']['uses'], ['Small.wide'])

    def test_review_s_concerns_and_findings_name_what_exists(self):
        # The verdicts on question proposals and resolutions are checked with the questions
        # (test_questions.QuestionCheckTests).
        self.operator_questions()
        folder, session = self.reviewed()
        good = self.verdicts(folder, **{'Small.oddSum_succ': {'correct': 'undetermined', 'accepted': False}})
        concern = {'id': 'gap', 'proof_versions': {'Small.root': 'candidate', 'Small.lead': 'candidate'}, 'reason': 'The step is asserted.',
                   'evidence': 'The record gives no derivation.'}
        finding = {'concerns': [], 'status': 'confirmed', 'reason': 'The definition is the intended one.',
                   'validates': ['Small.root'], 'invalidates': [], 'withdraws': [],
                   'proof_versions': {'Small.root': 'candidate'}}
        # A concern may question an element that this candidate adds.
        self.assertEqual(self.review_errors(session, {**good, 'concerns': [concern], 'findings': [finding]}), [])
        verdict = good['questions'][0]
        cases = (
            ('concern targets an unknown element: Small.ghost', {'concerns': [{**concern, 'proof_versions': {'Small.ghost': 0}}]}),
            ('concern.proof_versions must identify each statement or proof', {'concerns': [{**concern, 'proof_versions': {}}]}),
            ('concern.reason', {'concerns': [{**concern, 'reason': ''}]}),
            ('concern.evidence', {'concerns': [{k: v for k, v in concern.items() if k != 'evidence'}]}),
            ('duplicate id: gap', {'concerns': [concern, concern]}),
            ('invalid identifier', {'concerns': [{**concern, 'id': 'a gap'}]}),
            ('finding.status is one of cleared, confirmed, undetermined', {'findings': [{**finding, 'status': 'withdrawn'}]}),
            ('finding.reason', {'findings': [{**finding, 'reason': ' '}]}),
            ("finding.concerns names 'c0/none', which does not identify a published concern",
             {'findings': [{**finding, 'concerns': ['c0/none']}]}),
            ('finding targets an unknown element: Small.ghost', {'findings': [{**finding, 'invalidates': ['Small.ghost']}]}),
            ('finding targets an unknown element: Small.ghost', {'findings': [{**finding, 'validates': ['Small.ghost']}]}),
            ('finding withdraws an unknown or inactive resolution: nope', {'findings': [{**finding, 'withdraws': ['nope']}]}),
            ('finding.accepted is Boolean', {'findings': [{**finding, 'accepted': 'yes'}]}),
            ('finding.accepted is Boolean', {'findings': [{**finding, 'accepted': True, 'validates': [], 'proof_versions': {}}]}),
        )
        for message, changes in cases:
            with self.subTest(message=message):
                self.assert_refused(self.review_errors(session, {**good, **changes}), message)
        # Exclusion rules out question admission, concerns and findings. Index reports can still reach organizers.
        declined = [{**verdict, 'verdict': 'declined'}]
        excluded = {**good, 'publish': False}
        message = 'With "publish": false'
        errors = self.review_errors(session, excluded)
        self.assert_refused(errors, message)
        for field in ('concerns', 'findings'):
            self.assertIn(field, errors[0])
        self.assert_refused(self.review_errors(session, {**excluded, 'questions': declined, 'concerns': [concern]}), message)
        self.assert_refused(self.review_errors(session, {**excluded, 'questions': declined, 'findings': [finding]}), message)
        self.assertEqual(self.review_errors(session, {**excluded, 'questions': declined}), [])
        # What Python leaves beside a script of the candidate that the review ran where it stands is no change to
        # the candidate: the check removes it. A file of that kind that the candidate was frozen with is among the
        # files of the assignment, so it stays where it is and is compared like the others.
        cache = folder / 'evidence/Small/lead/__pycache__'
        write(cache / 'table.cpython-312.pyc', 'What a run in the peer session left.')
        assigned = read_json(session / 'input.json')
        assigned['task']['candidate_hashes'] = runtime.tree_hashes(folder)
        write_json(session / 'input.json', assigned)
        write(cache / 'table.cpython-313.pyc', 'What a run in the review left.')
        write(folder / 'evidence/Small/root/__pycache__/sums.cpython-312.pyc', 'What a run in the review left.')
        self.assertEqual(self.review_errors(session, good), [])
        self.assertEqual([p.name for p in cache.iterdir()], ['table.cpython-312.pyc'])
        self.assertFalse((folder / 'evidence/Small/root/__pycache__').exists())
        # The candidate is the one that was assigned, byte for byte.
        write(folder / 'records/Small/lead.md', record_text('Another description.'))
        self.assertEqual(self.review_errors(session, good), ['candidate changed after review assignment'])
        # What commands.check prints for that fault names the files that differ, by their paths from the candidate
        # folder: here two files that a run wrote beside its script, the record changed above and a record that is
        # gone. A kind with more paths than are listed gives the number of the others.
        write(folder / 'evidence/Small/lead/run/sums.csv', 'What a run wrote.')
        write(folder / 'evidence/Small/lead/run/sums.log', 'What a run wrote.')
        (folder / 'records/Small/evenSum.md').unlink()
        with patch('check.LISTED_PATHS', 1):
            self.assertEqual(check_report(session),
                             {'ok': False, 'errors': ['candidate changed after review assignment'],
                              'candidate': {'added': ['evidence/Small/lead/run/sums.csv', 'and 1 more'],
                                            'changed': ['records/Small/lead.md'],
                                            'missing': ['records/Small/evenSum.md']}})

    def test_confirming_a_proof_that_is_complete_in_lean_needs_the_review_s_own_compile(self):
        folder, session = self.reviewed()
        receipt = read_json(folder / 'prepared.json')
        confirmed = self.verdicts(folder)
        self.assertEqual(next(row for row in confirmed['elements'] if row['element'] == 'Small.oddSum_succ')['correct'],
                         'confirmed')
        # An assessment that leaves the proof unconfirmed needs no build evidence.
        undecided = self.judged(confirmed, 'Small.oddSum_succ', correct='not_confirmed', accepted=False)
        self.assertEqual(self.review_errors(session, undecided), [])
        restored = {**undecided, 'findings': [finding('The recurrence follows by unfolding.', status='cleared',
                                                    version='candidate', validates=['Small.oddSum_succ'], accepted=True)]}
        self.assert_refused(self.review_errors(session, restored),
                            'confirming a proof that is complete in Lean needs formal_check')
        self.assert_refused(self.review_errors(session, confirmed),
                            'confirming a proof that is complete in Lean needs formal_check')
        self.assert_refused(self.review_errors(session, {**confirmed, 'formal_check': {'build': 'the build'}}),
                            'formal_check.build is the ID of the build that commands.verify reported')
        self.assert_refused(self.review_errors(session, {**confirmed, 'formal_check': {'build': 'b' + '0' * 32}}),
                            'formal check must be a finished build of this reviewing session')
        # The peer's own build of the candidate is not the review's.
        self.assert_refused(self.review_errors(session, {**confirmed, 'formal_check': {'build': receipt['build']}}),
                            'formal check must be a finished build of this reviewing session')
        # Nor is a build of the review that took the changed modules from the cache: review compiles them itself.
        cached = build_candidate(self.instance, 'sreview', folder, session / 'work/cached', 64, 120, 'peer')
        self.assertTrue(cached['ok'], cached['errors'])
        self.assert_refused(self.review_errors(session, {**confirmed, 'formal_check': {'build': cached['build']}}),
                            'review must compile the changed module')
        # Restoring the assigned proof cannot make a build of a temporary edit count for it.
        source = folder / 'lean/Small/More.lean'
        original = source.read_bytes()
        altered = original.replace(b'  rfl', b'  exact rfl', 1)
        self.assertNotEqual(altered, original)
        source.write_bytes(altered)
        with patch('builtins.print'):
            self.assertEqual(verify(session, 64, 120), 0)
        other = read_json(session / 'work/verify/outcome.json')
        self.assertNotEqual(other['tree'], receipt['tree'])
        source.write_bytes(original)
        for judgment in (confirmed, restored):
            assessment = {**judgment, 'formal_check': {'build': other['build']}}
            self.assert_refused(self.review_errors(session, assessment),
                                'The verification does not match the frozen candidate')
        # A cache created during review must not change the tree recorded for the fresh build.
        write(folder / 'evidence/Small/lead/__pycache__/table.cpython-312.pyc', 'Compiled during review.')
        with patch('builtins.print'):
            self.assertEqual(verify(session, 64, 120), 0)
        outcome = read_json(session / 'work/verify/outcome.json')
        self.assertTrue(outcome['ok'])
        self.assertEqual(outcome['tree'], tree_hash(folder, skip=('prepared.json',)))
        self.assertEqual(self.review_errors(session, {**confirmed, 'formal_check': {'build': outcome['build']}}), [])
        self.assertEqual(self.review_errors(session, {**restored, 'formal_check': {'build': outcome['build']}}), [])
        # The broker answers a submission repeated while the first still ran with a record that points to
        # the first; the ID of the repeat is audited as the build it stands for.
        repeat = 'b' + 'd' * 32
        (self.instance / 'runner/lean/builds' / repeat).mkdir()
        write_json(self.instance / 'runner/lean/builds' / repeat / 'result.json',
                   {'id': repeat, 'status': 'duplicate', 'duplicate_of': outcome['build']})
        self.assertEqual(self.review_errors(session, {**confirmed, 'formal_check': {'build': repeat}}), [])
        # The build named is the one of the last successful verify.
        write_json(session / 'work/verify/outcome.json', {**outcome, 'ok': False})
        self.assert_refused(self.review_errors(session, {**confirmed, 'formal_check': {'build': outcome['build']}}),
                            'formal_check.build is not the build of the last successful commands.verify')
        (session / 'work/verify/outcome.json').unlink()
        self.assert_refused(self.review_errors(session, {**confirmed, 'formal_check': {'build': outcome['build']}}),
                            'formal_check.build is not the build of the last successful commands.verify')

    # -- a comprehensive review ---------------------------------------------------------------------------

    def test_a_comprehensive_review_gives_findings_about_elements_and_questions_that_exist(self):
        self.operator_questions()
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': [], 'purpose': 'Trace the questioned proofs.'}
        session = self.install('sexamine', 'review', task)
        (session / 'output/feedback.md').write_text('Traced the root to its definitions.', encoding='utf-8')
        finding = {'concerns': [], 'status': 'confirmed', 'reason': 'The proof was not derived.',
                   'invalidates': ['Small.root'], 'validates': [], 'withdraws': [],
                   'proof_versions': {'Small.root': 0}}
        concern = {'id': 'gap', 'proof_versions': {'Small.root': 0}, 'reason': 'The step is asserted.',
                   'evidence': 'The record gives no derivation.'}
        good = {'feedback': 'feedback.md', 'findings': [finding], 'concerns': [concern]}
        self.assertEqual(self.review_errors(session, good), [])
        self.assertEqual(self.review_errors(session, {'feedback': 'feedback.md', 'findings': []}), [])
        missing = {k: v for k, v in finding.items() if k != 'proof_versions'}
        self.assert_refused(self.review_errors(session, {**good, 'findings': [missing]}),
                            'finding.proof_versions must give one version')
        # Only the original declaration exists. A later sequence could match a queued replacement.
        for version, reason in ((2, 'no published version'), (False, 'no published version'),
                                ('candidate', 'no proposed proof')):
            with self.subTest(version=version):
                wrong = {**finding, 'proof_versions': {'Small.root': version}}
                self.assert_refused(self.review_errors(session, {**good, 'findings': [wrong]}), reason)
        cases = (
            ('assessment.feedback: a file reference is a nonempty relative path',
             {k: v for k, v in good.items() if k != 'feedback'}),
            ('findings: array required', {k: v for k, v in good.items() if k != 'findings'}),
            ('finding.status is one of cleared, confirmed, undetermined', {**good, 'findings': [{**finding, 'status': 'open'}]}),
            ('finding.concerns: array required', {**good, 'findings': [{k: v for k, v in finding.items() if k != 'concerns'}]}),
            ('finding targets an unknown element: Small.ghost', {**good, 'findings': [{**finding, 'invalidates': ['Small.ghost']}]}),
            ('finding withdraws an unknown or inactive resolution: nope', {**good, 'findings': [{**finding, 'withdraws': ['nope']}]}),
            ('concern targets an unknown element: Small.ghost', {**good, 'concerns': [{**concern, 'proof_versions': {'Small.ghost': 0}}]}),
        )
        for message, assessment in cases:
            with self.subTest(message=message):
                self.assert_refused(self.review_errors(session, assessment), message)

    # -- the organizer --------------------------------------------------------------------------------------

    def organizer_errors(self, organization, change=None, files=None, prepare=True, batch=('c1', 'c2'), receipt=None):
        session = self.install('sorganizer', 'organizer', {'batch': list(batch), 'batch_frozen': True})
        output = session / 'output'
        write_json(output / 'organization.json', {**PASS, **organization})
        for name, text in (files or {}).items():
            write(output / name, text)
        if change is not None:
            write_json(output / 'change.json', change)
            if prepare:
                self.prepare(output, role='organizer', expect_ok=False)
            if receipt:
                write_json(output / 'prepared.json', {**read_json(output / 'prepared.json'), **receipt})
        self.examined(session)
        return check_session(session)

    def test_an_organizer_does_not_name_the_changes_it_answers_for(self):
        # The changes that set the organizer off are the runner's record (Runner.make_pack, Runner.publish), so the
        # transport check asks nothing of them, and a list in the output is no fault.
        self.operator_questions()
        # The rules for question merges are checked with the questions (test_questions.QuestionKnowledgeTests).
        merge = {'from': 'op-scale', 'into': 'speer-taken', 'reason': 'Both ask why the sums are squares.'}
        self.assertEqual(self.organizer_errors({'merge_questions': [merge]}), [])
        self.assertEqual(self.organizer_errors({}), [])
        self.assertEqual(self.organizer_errors({'batch': ['c2'], 'merge_questions': []}), [])

    def test_an_organizer_change_is_prepared_and_holds_lean_and_records_only(self):
        self.operator_questions()
        organization = {'batch': ['c1', 'c2'], 'merge_questions': []}
        change = {'title': 'Agreements', 'description': 'Elements stating that two definitions agree.'}
        self.assertEqual(self.organizer_errors(organization, change), [])
        self.assert_refused(self.organizer_errors(organization, change, prepare=False),
                            'the candidate has not been prepared; run commands.prepare')
        # Its title and description stand in organization.json, so a change that holds nothing more is well formed.
        self.assertEqual(self.organizer_errors(organization, {}), [])
        self.assert_refused(self.organizer_errors({**organization, 'description': ' '}), '"description" in organization.json')
        only = ('An organizer’s change holds only Lean modules, permitted replacements, records, bibliography '
                'entries, descriptions and the account of q0. Other question accounts, proposed questions, '
                'resolutions and approach entries enter the canon with a peer’s candidate. commands.submit gives a '
                'peer a folder of work with its report.md.')
        proposal = {'id': 'sorganizer-why', 'statement': 'Why?', 'grounds': 'Unexplained.'}
        cases = (
            (only, {'change': {**change, 'questions': [proposal]}}),
            (only, {'change': {**change, 'resolutions': [{'id': 'settles', 'question': 'op-scale'}]},
                    'files': {'questions/op-scale.md': UNDERSTOOD}}),
            (only, {'change': change, 'files': {'approaches/Small/root/induction.md': APPROACH}}),
        )
        for message, options in cases:
            with self.subTest(message=message, options=sorted(options)):
                self.assert_refused(self.organizer_errors(organization, **options), message)
        account = {'questions/q0.md': UNDERSTANDING}
        self.assertEqual(self.organizer_errors(organization, {}, files=account), [])
        self.assert_refused(self.organizer_errors(organization, files=account), 'takes effect only as part of a change')
        # A retirement names a declaration that is another proof of the statement it goes into. The receipt
        # is given as successful here, so that the check of the retirement itself is what answers.
        retire = {'alternative': 'Small.oddSum', 'into': 'Small.root', 'reason': 'The proof can stand under the root.'}
        passed = {'ok': True, 'errors': []}
        cases = (
            ('Small.oddSum is not another proof of Small.root', retire),
            ('a retirement has "alternative", "into" and "reason"', {k: v for k, v in retire.items() if k != 'reason'}),
            ('a retirement has "alternative", "into" and "reason"', {**retire, 'note': 'x'}),
        )
        for message, item in cases:
            with self.subTest(message=message):
                self.assert_refused(self.organizer_errors(organization, {**change, 'retire': [item]}, receipt=passed), message)
        self.assert_refused(self.organizer_errors(organization, {**change, 'retire': [retire]}),
                            'prepare reported errors: To retire Small.oddSum into Small.root')

    def test_an_organizer_change_carries_bibliography_entries_and_no_evidence(self):
        for change in (None, {}):
            with self.subTest(change=change):
                errors = self.organizer_errors({}, change, files={'evidence/Small/root/table.csv': 'Additional material.'})
                self.assert_refused(errors, 'An organizer’s change carries no evidence files. Evidence enters the '
                                            'canon with a peer’s candidate, whose review reads it. commands.submit '
                                            'gives a peer a folder of work with its report.md. Move evidence/ out '
                                            'of output/')
        # A bibliography entry is part of an organizer's change, and like its other parts takes effect only with one.
        entry = {'bibliography.bib': BIBLIOGRAPHY}
        self.assertEqual(self.organizer_errors({}, {}, files=entry), [])
        self.assert_refused(self.organizer_errors({}, files=entry),
                            'bibliography.bib: this takes effect only as part of a change')

    def test_what_the_change_of_an_organizer_holds_takes_effect_only_with_a_change(self):
        organization = {'batch': ['c1', 'c2'], 'merge_questions': []}
        self.assertEqual(self.organizer_errors({**organization, 'delete': []}), [])
        message = (': this takes effect only as part of a change. Include change.json '
                   'and run commands.prepare with organization.json in place')
        cases = (
            ('delete', {**organization, 'delete': ['Small.Root']}, {}),
            ('rewrite/lean', organization, {'rewrite/lean/Small/Root.lean': ROOT}),
            ('lean', organization, {'lean/Small/Zero.lean': ZERO}),
            ('records', organization, {'records/Small/root.md': ROOT_RECORD}),
        )
        for label, data, files in cases:
            with self.subTest(label):
                self.assert_refused(self.organizer_errors(data, files=files), message)

    def test_a_retirement_keeps_the_proof_that_stands_higher(self):
        # The proof under the statement's own name leaves the source, and no review compares the two proofs,
        # so the alternative that takes its place may not stand lower than it.
        organization = {'batch': ['c1', 'c2'], 'merge_questions': []}
        change = {'title': 'The alternative under the root', 'description': 'The alternative proof stands under Small.root.',
                  'retire': [{'alternative': 'Small.root_alt', 'into': 'Small.root',
                              'reason': 'The module of the root can hold the proof now.'}]}
        passed = {'ok': True, 'errors': []}  # the check of the retirement itself is what answers
        lower = ('Moving Small.root_alt to Small.root would displace a proof with higher standing '
                 'or replace a complete Lean proof with an incomplete one at the same standing. '
                 'Keep the current proof in place')

        def standings():
            elements = replay(self.instance)['elements']
            return [(elements[n]['standing'], elements[n]['lean_proof']) for n in ('Small.root_alt', 'Small.root')]

        def publish_finding(reason, **changes):
            self.event(runtime.uid('v'), 'review', comprehensive([finding(reason, **changes)]))

        alternative = module_text('/-- Another proof of the root, by pairing terms. -/\n'
                                  'theorem root_alt (n : Nat) : oddSum n = n * n := by\n  sorry')
        first = self.candidate(modules={'Small/Alt.lean': alternative},
                               records={'Small/root_alt.md': record_text('The root, proved by pairing terms.', proves='Small.root',
                                                                         proof='Pair each odd number with a gnomon.')})
        self.publish(first, engine=self.engine)
        # An accepted alternative may go into a statement without a proof of its own, or with one that stands as high.
        self.assertEqual(standings(), [('accepted', 'sorry'), ('no_proof', 'sorry')])
        self.assertEqual(self.organizer_errors(organization, change, receipt=passed), [])
        own = self.candidate(replace={'Small.root': SKETCH}, records={'Small/root.md': ROOT_RECORD})
        self.publish(own, engine=self.engine)
        self.assertEqual(standings(), [('accepted', 'sorry'), ('accepted', 'sorry')])
        self.assertEqual(self.organizer_errors(organization, change, receipt=passed), [])
        # An alternative that is not confirmed does not take the place of an accepted proof.
        publish_finding('The pairing skips the first term.', version=1, invalidates=['Small.root_alt'])
        self.assertEqual(standings(), [('not_confirmed', 'sorry'), ('accepted', 'sorry')])
        self.assert_refused(self.organizer_errors(organization, change, receipt=passed), lower)
        # An accepted informal alternative does not take the place of an accepted proof that is complete in Lean.
        publish_finding('The first term is paired after all.', version=1, validates=['Small.root_alt'])
        formal = self.candidate(replace={'Small.root': DOC + STATEMENT + '  rfl'})
        self.publish(formal, engine=self.engine)
        self.assertEqual(standings(), [('accepted', 'sorry'), ('accepted', 'complete')])
        self.assert_refused(self.organizer_errors(organization, change, receipt=passed), lower)

    def test_retirement_preserves_relationships_in_other_records(self):
        self.settled_canon()
        transfer = {'alternative': 'Small.twinAlt', 'into': 'Small.twin'}
        retirement_check(replay(self.instance), transfer)
        body = '\n\n'.join([theorem('again', SETTLED['twin'][0]),
                            theorem('againstTwin', ': ¬ (oddSum 4 = 16)')])
        self.publish(self.candidate(
            modules={'Small/Links.lean': module_text(body)},
            records={'Small/again.md': record_text('The same statement.', proves='Small.twinAlt'),
                     'Small/againstTwin.md': record_text('Its negation.', refutes='Small.twinAlt')}),
            engine=self.engine)
        model = replay(self.instance)
        for name, key in (('Small.again', 'proves'), ('Small.againstTwin', 'refutes')):
            with self.subTest(key=key):
                self.assertEqual(model['elements'][name][key], 'Small.twinAlt')
                with self.assertRaisesRegex(Invalid, f'{name} still names Small.twinAlt in "{key}"'):
                    retirement_check(model, transfer)
                model['elements'][name][key] = 'Small.twin'

    def test_a_retirement_leaves_the_statement_settled_and_formal(self):
        # Two accepted proofs stand equally and can differ in what they settle. Where the statement is settled, or
        # formal, through the proof under its own name alone, the alternative's proof is not settled, or not
        # formal, and under it the statement and everything that rests on it would lose that.
        self.settled_canon()
        organization = {'batch': ['c1', 'c2'], 'merge_questions': []}
        passed = {'ok': True, 'errors': []}  # the check of the retirement itself is what answers

        def retiring(alternative, into):
            return {'title': 'The alternative under the statement',
                    'description': 'The alternative proof stands under the statement.',
                    'retire': [{'alternative': alternative, 'into': into,
                                'reason': 'The module of the statement can hold the proof now.'}]}

        def proofs(*names):
            elements = replay(self.instance)['elements']
            return [(elements[n]['standing'], elements[n]['lean_proof'], elements[n]['settled'], elements[n]['formal'])
                    for n in names]

        # Small.twin is settled through its own proof and through that of Small.twinAlt, so either proof can go.
        self.assertEqual(self.organizer_errors(organization, retiring('Small.twinAlt', 'Small.twin'), receipt=passed), [])
        # Small.twinAlt takes a proof that names a statement without a proof: accepted as before, and not settled.
        self.publish(self.candidate(replace={
            'Small.twinAlt': theorem('twinAlt', SETTLED['twin'][0], ['open3'], doc=TWIN_ALT)}), engine=self.engine)
        self.assertEqual(proofs('Small.twinAlt', 'Small.twin'),
                         [('accepted', 'sorry', False, False), ('accepted', 'sorry', True, False)])
        self.assert_refused(self.organizer_errors(organization, retiring('Small.twinAlt', 'Small.twin'), receipt=passed),
                            'Small.twin is settled through the proof under its own name alone')
        # Small.base is formal through its own proof. A second proof of it that is complete in Lean and names
        # Small.low, whose Lean proof ends in sorry, is accepted and settled, and Lean reports sorryAx for it.
        again = 'The empty sum is zero, by another argument.'
        self.publish(self.candidate(
            modules={'Small/BaseAlt.lean': module_text(theorem('baseAlt', SETTLED['base'][0], ['low'], 'rfl', doc=again),
                                                       imports=('Small.Settled',))},
            records={'Small/baseAlt.md': record_text(again, weight='unit', proves='Small.base')}), engine=self.engine)
        self.assertEqual(proofs('Small.baseAlt', 'Small.base'),
                         [('accepted', 'complete', True, False), ('accepted', 'complete', True, True)])
        self.assert_refused(self.organizer_errors(organization, retiring('Small.baseAlt', 'Small.base'), receipt=passed),
                            'Only the proof under Small.base itself gives formal settlement')


if __name__ == '__main__':
    unittest.main()
