"""Tests of the search by meaning and of the blind descent test (search.py, light.py).

tests/light_cli.py stands in for the Claude CLI: the settings of the test instance name a small command
file that starts it, so the command line that light.py builds, the environment, the slots and the reading
of the stream are the real ones. The process that does the work of a search is run inside the test
process (`inline`), except where a test is about that process itself.

A command waits for its answer however long the work takes (search.submit). A test that looks at a search
while it is at work therefore runs the command in a thread of the test process (SearchCase.background)
and holds the stand-in's light session (the `hold` rule of tests/light_cli.py) while it looks.
"""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_index
import light
import search
from canon_tool import head, main as canon_tool_main
from knowledge import replay
from launch import open_messages
from accounting import search_usage
from runner import Runner
from runtime_support import InstanceLock, appended_objects, process_identity, read_json, remove_tree, write_json
from settings import load_settings
from canon import Canon
from canon_tool import lean_text
from support import PASS, InstanceCase, light_command_file, module_text, record_text, session_record, theorem

NOTHING = '{"hits": [], "unpublished": []}'


# The second reader of a search (search.SEARCH_FALLBACK). A test has the first reader alone unless it asks for the
# second (SearchCase.setUp, second_reader). The process that a test starts for the work of a search has the second
# reader of the program, so the settings of every test name a Codex CLI that is not there (NO_CODEX): a call of
# the second reader that is not replaced by a test then fails to start, and no test reaches the Codex CLI of the
# machine.
SECOND = search.SEARCH_FALLBACK
NO_CODEX = 'codex-absent-in-tests'
# The longest that the work of one search may take in a test. Work that has not ended by then fails the test
# instead of holding it: a command waits for its work without a limit of its own (search.submit).
WORK_SECONDS = 300
LINES ={'Small.Defs': 'The definition of the sum of the first odd numbers.',
         'Small.Sums.Low': 'Values of the sum for zero and two terms.',
         'Small.Sums.High': 'Values of the sum for three terms.',
         'Small.Steps.Next': 'How the sum changes when one more odd number is added.'}
FOLDERS = {'Small.Sums': 'Particular values of the sum of the first odd numbers, each computed outright.\n\n'
                         'It serves as a stock of base cases.',
           'Small.Steps': 'Statements that pass from one number of terms to the next.'}


class Ended:
    """What `search.start` returns in a test that does the work inside the test process: a process that has ended."""

    def poll(self):
        return 0


def inline(folder):
    """`search.start` in a test that does the work inside the test process: the work is done before the command
    looks for its result. It runs in a thread, so that work that does not end fails the test after WORK_SECONDS
    and does not hold it; what the work raises is raised here."""
    box = {}

    def run():
        try:
            search.work(folder)
        except BaseException as exc:  # handed to the command, as the work would end the process that does it
            box['raised'] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(WORK_SECONDS)
    if thread.is_alive():
        raise AssertionError(f'the work of {folder} had not ended after {WORK_SECONDS} seconds')
    if 'raised' in box:
        raise box['raised']
    return Ended()


class Pending:
    """What `search.start` returns in a test whose process has not done the work yet: one that still runs. The
    test then does the work itself, by search.work, as that process would."""

    def poll(self):
        return None


class Working:
    """`search.start` in a test whose command waits while the work is done: the work runs in a thread of the test
    process, and the process that this stands for runs until the work has ended."""

    def __init__(self, folder):
        self.thread = threading.Thread(target=search.work, args=(folder,), daemon=True)
        self.thread.start()

    def poll(self):
        return None if self.thread.is_alive() else 0


class Leaping:
    """The time module as search.py sees it, with a monotonic clock that moves on an hour at every look. A wait
    that ends at a deadline ends at its first look on it."""

    def __init__(self):
        self.looks = 0

    def monotonic(self):
        self.looks += 1
        return time.monotonic() + 3600 * self.looks

    def __getattr__(self, name):
        return getattr(time, name)


class PerThread:
    """sys.stdout for commands that run side by side in threads of the test process: each thread writes into a
    stream of its own (SearchCase.background)."""

    def __init__(self):
        self.streams, self.lock = {}, threading.Lock()

    def stream(self):
        with self.lock:
            return self.streams.setdefault(threading.get_ident(),
                                           io.TextIOWrapper(io.BytesIO(), encoding='utf-8', newline='\n'))

    def __getattr__(self, name):
        return getattr(self.stream(), name)


def answer(**lists):
    return json.dumps(lists)


def locked(path):
    """Whether a process, or another thread of this one, holds the lock on `path`."""
    lock = InstanceLock(path)
    try:
        lock.__enter__()
    except RuntimeError:
        return True
    lock.__exit__(None, None, None)
    return False


class ReaderCLI:
    """Install the stand-in used by both direct reader calls and search commands."""

    def install_reader(self):
        self.scenario_folder = self.root / 'cli'
        self.scenario_folder.mkdir()
        self.script([])
        self.cli = str(light_command_file(self.root, self.scenario_folder))
        # A light session's answer is looked for at pauses that suit the turn of a provider (light.run_turns). The
        # stand-in answers at once.
        looks = patch.object(light, 'TURN_POLL_SECONDS', 0.02)
        looks.start()
        self.addCleanup(looks.stop)

    def script(self, rules):
        write_json(self.scenario_folder / 'script.json', rules)

    def calls(self):
        folder = self.scenario_folder / 'calls'
        return [read_json(path) for path in sorted(folder.glob('*.json'))] if folder.is_dir() else []


class SearchCase(ReaderCLI, InstanceCase):
    """A canon of two folders, two modules directly under the library and six elements, with descriptions."""

    def setUp(self):
        super().setUp()
        self.scenario('filed for the search', self.filed)
        # The descriptions as a canon holds them: the files, and the summary that a publication gathers from them.
        for kind, texts in (('module', LINES), ('folder', FOLDERS)):
            for name, text in texts.items():
                path = canon_index.description_file(self.instance / 'canon', kind, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text + '\n', encoding='utf-8', newline='\n')
        # The summary has the form in which canon_index.gather writes it: a text without its last line end, and
        # for each module the sequence of the publication at which it first stood in the index.
        write_json(self.instance / 'canon' / 'descriptions.json', {
            'modules': {name: {'text': text, 'revision': 1, 'published': 1, 'tested': True}
                        for name, text in LINES.items()},
            'folders': {name: {'text': text, 'revision': 1, 'published': 1, 'tested': True, 'boundary': None}
                        for name, text in FOLDERS.items()},
            'since': {'Small.Defs': 0, 'Small.Root': 0, 'Small.Steps.Next': 1, 'Small.Sums.High': 1,
                      'Small.Sums.Low': 1}})
        self.install_reader()
        self.configure(cli={'codex': NO_CODEX, 'claude': self.cli},
                       search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 2})
        started = patch.object(search, 'start', side_effect=inline)
        alone = patch.object(search, 'SEARCH_FALLBACK', None)
        alone.start()
        self.addCleanup(alone.stop)
        started.start()
        self.addCleanup(started.stop)
        self.inline = started
        self.home = self.instance / 'runner' / 'search'

    def filed(self):
        folder = self.candidate(
            modules={'Small/Sums/Low.lean': module_text('\n\n'.join([theorem('sumZero', ': oddSum 0 = 0'),
                                                                     theorem('sumTwo', ': oddSum 2 = 4')])),
                     'Small/Sums/High.lean': module_text(theorem('sumThree', ': oddSum 3 = 9')),
                     'Small/Steps/Next.lean': module_text(theorem(
                         'sumSucc', '(n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1)'))},
            records={'Small/sumZero.md': record_text('The empty sum is zero.', weight='unit'),
                     'Small/sumTwo.md': record_text('The first two odd numbers sum to four.', weight='unit'),
                     'Small/sumThree.md': record_text('The first three odd numbers sum to nine.'),
                     'Small/sumSucc.md': record_text('Passing from n to n + 1 adds the odd number 2n + 1.')})
        self.publish(folder)

    def command(self, *argv, main=search.main):
        """The exit code and the output of one command line of search.py, or of the canon tool."""
        return self.command_line(*argv, program=main)

    def request(self, text='Where is the sum of the first two odd numbers worked out?', name='request.md'):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        return path

    def searcher(self):
        return self.reader('ssearcher')

    def answers(self, text):
        """The answers whose files the list that a command prints names, in the order of its questions
        (search.render): each line of the list ends in the path of one answer."""
        return [Path(line.rsplit(': ', 1)[1]).read_text(encoding='utf-8')
                for line in text.splitlines() if line.startswith('- Question ')]

    def whole(self, text):
        """The answer of a search of one question, whose file the printed list names."""
        answer, = self.answers(text)
        return answer

    def folders(self):
        """The folders of the searches and tests, by name; not joint/, where searches wait for the reading of a
        part (search.joint_entry)."""
        return sorted((path for path in self.home.iterdir() if path.is_dir() and path.name != 'joint'),
                      key=lambda path: path.name)

    def told(self, sid='stold'):
        """The folder of a session that receives messages, made as the runner makes it for every session it
        launches (launch.open_messages)."""
        folder = self.reader(sid)
        open_messages(folder)
        return folder

    def messages(self, folder):
        box = folder / 'messages'
        return [read_json(path) for path in sorted(box.glob('*.json'))] if box.is_dir() else []

    def interrupted(self, *arguments):
        """One command that is ended while it waits, as an interruption or the session's end ends it, before the
        process it started has done the work: the folder of the work. The work is done afterwards by
        search.work(folder), as by that process."""
        started = []

        def ended(folder):
            started.append(folder)   # the request is written and the process is being started: no answer is there
            raise KeyboardInterrupt  # the command is ended while it waits

        with patch.object(search, 'start', side_effect=ended), self.assertRaises(KeyboardInterrupt):
            self.command(*arguments)
        folder, = started
        return folder

    def background(self, *argv, main=search.main):
        """Start one command line in a thread of the test process and return a function that waits for it, up to
        the seconds it is given, and returns (exit code, output); what the command raised is raised there. The
        thread is `.thread` of that function. While commands run so, sys.stdout gives each thread a stream of
        its own (PerThread); a test calls `command` only when no such command is running."""
        if not isinstance(sys.stdout, PerThread):
            streams = patch('sys.stdout', PerThread())
            streams.start()
            self.addCleanup(streams.stop)
        box = {}

        def run():
            try:
                code = main([str(argument) for argument in argv])
                stream = sys.stdout.stream()
                stream.flush()
                box['done'] = code, stream.buffer.getvalue().decode('utf-8')
            except BaseException as exc:  # raised in the test by the function below
                box['raised'] = exc

        thread = threading.Thread(target=run, daemon=True)
        thread.start()

        def finished(seconds=WORK_SECONDS):
            thread.join(seconds)
            self.assertFalse(thread.is_alive(), f'the command {argv} had not ended after {seconds} seconds')
            if 'raised' in box:
                raise box['raised']
            return box['done']

        finished.thread = thread
        return finished

    def until(self, condition, seconds=120):
        """Wait until `condition()` holds, and fail the test if it does not within so many seconds."""
        deadline = time.monotonic() + seconds
        while not condition() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(condition(), f'not reached within {seconds} seconds')

    def entries(self):
        """The files by which searches wait for a reading of a part (search.joint_entry), in their order."""
        return sorted(self.home.glob('joint/*/*.json'))

    def ledger(self):
        """The lines of the ledger of the instance's searches and tests (search.record), in their order."""
        return [json.loads(row) for row in (self.home / 'ledger.jsonl').read_text(encoding='utf-8').splitlines()]

    def side_by_side(self, first, second, ready=None):
        """Start two search commands, each in a thread (background), so that one reading takes the questions of
        both: every slot of the instance is held until the first command's process holds the lock of the
        reading of its part (search.read_search_parts) and the second's question waits for that part as well.
        `ready(entries)` is called then, before the slots are given back. Returns the two waiting functions.

        Each of the two searches holds a turn while it reads the research, so the instance is configured with
        enough turns and slots for both."""
        parallel = read_json(self.instance / 'settings.json')['search']['parallel']
        with contextlib.ExitStack() as held:
            for _ in range(parallel):
                held.enter_context(light.slot(self.home, parallel))
            one = self.background(*first)
            self.until(lambda: any(locked(path) for path in self.home.glob('joint/*.lock')))
            two = self.background(*second)
            self.until(lambda: len(self.entries()) == 2)
            if ready:
                ready(self.entries())
        return one, two

    def approach(self, element, key, title, idea, stops, established=None):
        """An approach entry under canon/approaches, as a publication leaves it there."""
        path = self.instance / 'canon' / 'approaches' / Path(*element.split('.')) / (key + '.md')
        path.parent.mkdir(parents=True, exist_ok=True)
        text = f'---\ntitle: {title}\nsessions: searly\n---\n## Idea\n\n{idea}\n\n'
        if established:
            text += f'## Established\n\n{established}\n\n'
        path.write_text(text + f'## Where it stops\n\n{stops}\n', encoding='utf-8', newline='\n')

    def replaced_record(self):
        """A replaced text of Small.sumTwo under canon/history, which a search with --history reads."""
        history = self.instance / 'canon' / 'history' / 'Small' / 'sumTwo'
        history.mkdir(parents=True)
        (history / '000002-record.md').write_text('# Small.sumTwo: record replaced\n\n+An earlier wording.\n',
                                                  encoding='utf-8')

    def small_parts(self, limit=900):
        """Parts of at most so many characters. At 900 the test canon is four of them: the two modules directly
        under the library together, the folder Small.Steps, and the two modules of Small.Sums, a folder
        longer than a part, each alone."""
        limited = patch.object(search, 'PART_CHARS', limit)
        limited.start()
        self.addCleanup(limited.stop)

    def unpublished(self):
        """Two pipelines whose work is not in the canon: one with its peer, one with a review of its candidate."""
        engine = Runner(self.instance, self.skill)
        for sid in ('swithpeer', 'swithreview'):
            folder = self.session(engine, sid)
            (folder / 'output' / 'report.md').write_text(
                f'# Report of {sid}\n\n## Part 2\n\nAn inequality cut by distances, worked out by {sid}.\n', encoding='utf-8')
        pipelines = {sid: engine.state['jobs'][engine.state['sessions'][sid]['job']]['pipeline']
                     for sid in ('swithpeer', 'swithreview')}
        engine.state['pipelines'][pipelines['swithpeer']]['stage'] = 'peer'
        candidate = self.root / 'frozen-candidate'
        (candidate / 'records' / 'Small').mkdir(parents=True)
        (candidate / 'records' / 'Small' / 'cutByDistances.md').write_text(
            record_text('The sum is bounded by a count of pairs at each distance.'), encoding='utf-8')
        pid = pipelines['swithreview']
        engine.state['pipelines'][pid]['stage'] = 'review'
        engine.state['jobs'][pid + ':review:speer'] = {
            'id': pid + ':review:speer', 'role': 'review', 'pipeline': pid, 'status': 'running', 'session': None,
            'retries': 0, 'not_before': 0, 'task': {'kind': 'candidate', 'candidate': str(candidate)}}
        engine.save()
        return candidate


def top(module):
    """The top-level folder of a module, as the tests name it; '' for a module directly under the library."""
    return '.'.join(module.split('.')[:2]) if module.count('.') > 1 else ''


class CorpusTests(SearchCase):
    # Further modules, each with so many elements, for a canon of six top-level folders. In the order of their
    # names these are Small.Alpha, Small.Big, Small.Mid, Small.Steps, Small.Sums and Small.Wide.
    WIDER = {'Small.Alpha.One': 1, 'Small.Big.One': 4, 'Small.Big.Three': 4, 'Small.Big.Two': 4,
             'Small.Mid.One': 2, 'Small.Wide.One': 10}
    # A part of so many characters. Of the folders of the wider canon Small.Big is then longer than a part,
    # and Small.Wide is longer than the four fifths to which a part is filled and not longer than a part.
    PART = 1900

    def parts(self, model=None, **request):
        model = model or replay(self.instance)
        corpus, texts = search.build_parts(self.instance, {'folders': [], 'history': False, 'own': None, **request}, model,
                                           read_json(self.instance / 'runner' / 'state.json'))
        return model, corpus, texts

    def test_reader_explanation_keeps_the_title_and_size_of_the_version_read(self):
        self.approach('Small.sumTwo', 'pairing', 'First estimate', 'Use pairs.', 'Fails for two terms.')
        path = self.instance / 'canon/approaches/Small/sumTwo/pairing.md'
        size = len(path.read_text(encoding='utf-8'))
        model, corpus, _ = self.parts()
        self.approach('Small.sumTwo', 'pairing', 'Improved estimate for two terms', 'Use pairs.', 'Fails for three.')
        request = dict(instance=str(self.instance), text='Pairs?', files=['q.md'], folders=[],
                       history=False, model='claude/sonnet', effort='low')
        hit = dict(question=1, name='Small.sumTwo', approach='pairing', why='Fails for two terms.')
        outcomes = [dict(ok=True, answer=[hit] if p['kind'] == 'approaches' else []) for p in corpus['parts']]
        (text,), *_ = search.render(request, json.loads(json.dumps(corpus)), outcomes,
                                  search.compact(model, corpus['modules']), Path('/answers'))
        self.assertIn(f'First estimate\n  {size} characters when read.', text)
        self.assertIn('Fails for two terms.', text)
        self.assertNotIn('Improved estimate', text)

    def test_group_hits_by_published_statement_without_enlarging_the_search(self):
        self.publish(self.candidate(
            modules={'Small/Other.lean': module_text(theorem('empty', ': oddSum 0 = 0', proof='rfl'))},
            records={'Small/empty.md': record_text('Direct computation.', proves='Small.sumZero')}))
        def results(folders):
            model, corpus, _ = self.parts(folders=folders)
            request = dict(instance=str(self.instance), text='Small.sumZero', files=['q.md'], folders=folders,
                           history=False, model='claude/sonnet', effort='low')
            outcomes = [dict(ok=True, answer=[
                dict(name='Small.empty', why='Computation.', question=1),
                dict(name='Small.sumTwo', why='Two terms.', question=1),
                dict(name='Small.sumZero', why='Original.', question=1)]) for _ in corpus['parts']]
            (answer,), _, read, hits = search.render(
                request, corpus, outcomes, search.compact(model, corpus['modules']), Path('/answers'))
            return answer, [hit['name'] for hit in hits['canon']]
        answer, hits = results([])
        self.assertEqual(hits, ['Small.empty', 'Small.sumZero', 'Small.sumTwo'])
        self.assertIn('2 hits for the statement of Small.sumZero', answer)
        self.assertIn('filed in Small.Sums.Low · named in your request', answer)
        self.assertIn('why: Computation.', answer)
        self.assertIn('why: Original.', answer)
        answer, hits = results(['Small.Other'])
        self.assertEqual(hits, ['Small.empty'])
        self.assertNotIn('2 hits for', answer)
        self.assertNotIn('why: Original.', answer)

    def grown(self, model, modules):
        """A copy of the model with further modules in it, as their publication would leave it for the corpus:
        {module: number of elements}. An element is a copy of one of the canon under a name and a description
        of its own."""
        model = copy.deepcopy(model)
        model['modules'] = sorted({*model['modules'], *modules})
        for module, count in modules.items():
            for number in range(1, count + 1):
                name = 'Small.in' + ''.join(module.split('.')[1:]) + str(number)
                model['elements'][name] = {**model['elements']['Small.sumThree'], 'name': name, 'module': module,
                                           'statement_of': name,
                                           'description': f'Statement {number} of the module {module}.'}
        return model

    def definitions(self, model):
        """The heads of the parts of the index of the model (search.Definitions)."""
        return search.Definitions(model, search.lean_blocks(self.instance, model, Canon(self.instance).load_index()))

    def alone(self, model, *folders):
        """The parts into which the index of the modules of `folders`, taken by themselves, is cut
        (search.pack_whole): what a part holds of those folders where it holds nothing else."""
        modules = search.scope_modules(canon_index.modules_of(model), folders)
        blocks = search.lean_blocks(self.instance, model, Canon(self.instance).load_index())
        units = search.canon_units(model, canon_index.read_summary(self.instance), modules, blocks)
        return search.pack_whole(units, search.PART_CHARS, search.PART_FILL, search.top_folder, self.definitions(model))

    def together(self, model, *pieces):
        """The text of a part that holds the pieces cut by `alone`, one after another: the head of everything they
        hold, and their texts without their own heads."""
        return (self.definitions(model)([tag for piece in pieces for tag, _ in piece['held']])
                + ''.join(piece['body'] for piece in pieces))

    def assert_whole(self, model, texts, limit):
        """Every element and every module of the model stands once in the texts, below their heads, and no text
        exceeds the limit."""
        bodies = [text[min(text.find(mark) for mark in ('\n## Folder ', '\n### Module ') if mark in text):]
                  for text in texts]
        for name, element in model['elements'].items():
            line = '- ' + canon_index.one_line(head(element)) + '\n'
            self.assertEqual(sum(body.count(line) for body in bodies), 1, name)
        self.assertEqual(sum(body.count('\n- ') for body in bodies), len(model['elements']))
        for module in model['modules']:
            self.assertEqual(sum(text.count(f'### Module {module}\n') for text in texts), 1, module)
        self.assertTrue(all(search.measure(text) <= limit for text in texts), [search.measure(text) for text in texts])

    def test_the_corpus_holds_every_element_once_and_is_cut_where_a_module_ends(self):
        self.small_parts()
        model, corpus, texts = self.parts()
        self.assertEqual(len(texts), 4)
        self.assert_whole(model, texts, 900)
        self.assertFalse(any('(continued)' in text for text in texts))
        # What parts.json says of the parts is what the texts hold.
        self.assertEqual(corpus['modules'], {module: len(names) for module, names in canon_index.modules_of(model).items()})
        self.assertEqual([list(part['modules']) for part in corpus['parts']],
                         [['Small.Defs', 'Small.Root'], ['Small.Steps.Next'], ['Small.Sums.High'], ['Small.Sums.Low']])
        self.assertEqual([part['kind'] for part in corpus['parts']], ['canon'] * len(texts))
        for part, text in zip(corpus['parts'], texts):
            for module, count in part['modules'].items():
                self.assertIn(f'### Module {module}\n', text)
            # The element lines of the modules, and the definition at the head of the parts that do not hold it.
            self.assertEqual(sum(part['modules'].values()) + len(part.get('definitions', [])), text.count('\n- '))
        self.assertEqual([part.get('definitions') for part in corpus['parts']],
                         [None, ['Small.oddSum'], ['Small.oddSum'], ['Small.oddSum']])

    def test_a_part_shows_the_descriptions_above_its_elements(self):
        _, corpus, texts = self.parts()
        self.assertEqual(len(texts), 1)
        text = texts[0]
        self.assertIn('## Folder Small.Sums\n' + FOLDERS['Small.Sums'] + '\n', text)
        self.assertEqual(text.count('## Folder Small.Sums\n'), 1)
        self.assertIn('### Module Small.Sums.Low\n' + LINES['Small.Sums.Low'] + '\n- Small.sumTwo · ', text)
        self.assertIn('### Module Small.Root\n(no line yet)\n- Small.root · ', text)
        # The order of the tree: the modules of one folder stand together.
        places = [text.index(f'### Module {module}\n') for module in
                  ('Small.Defs', 'Small.Root', 'Small.Steps.Next', 'Small.Sums.High', 'Small.Sums.Low')]
        self.assertEqual(places, sorted(places))
        # In small parts the description of a folder stands in each part that holds one of its modules.
        self.small_parts()
        _, _, texts = self.parts()
        holding = [text for text in texts if '### Module Small.Sums.' in text]
        self.assertEqual(len(holding), 2)
        self.assertTrue(all('## Folder Small.Sums\n' in text for text in holding))

    def test_a_part_holds_whole_top_level_folders_and_a_folder_longer_than_a_part_is_cut_alone(self):
        self.small_parts(self.PART)
        model = self.grown(replay(self.instance), self.WIDER)
        _, corpus, texts = self.parts(model)
        self.assertEqual([list(part['modules']) for part in corpus['parts']], [
            # The modules directly under the library stand first, and the next folder fits beside them.
            ['Small.Defs', 'Small.Root', 'Small.Alpha.One'],
            # A folder longer than a part is cut where a module ends, into parts that hold nothing else.
            ['Small.Big.One', 'Small.Big.Three'],
            ['Small.Big.Two'],
            ['Small.Mid.One', 'Small.Steps.Next'],
            ['Small.Sums.High', 'Small.Sums.Low'],
            ['Small.Wide.One']])
        self.assert_whole(model, texts, self.PART)
        # A top-level folder has the same text alone and beside others, so the text of a part is the texts of its
        # folders one after another; and a search narrowed to folders reads the very parts of this cut that hold
        # them.
        direct, = self.alone(model, 'Small.Defs', 'Small.Root')
        alone = {folder: self.alone(model, 'Small.' + folder) for folder in ('Alpha', 'Big', 'Mid', 'Steps', 'Sums', 'Wide')}
        self.assertEqual([len(alone[folder]) for folder in ('Alpha', 'Big', 'Mid', 'Steps', 'Sums', 'Wide')], [1, 2, 1, 1, 1, 1])
        self.assertEqual(texts, [self.together(model, direct, alone['Alpha'][0]),
                                 *(piece['text'] for piece in alone['Big']),
                                 self.together(model, alone['Mid'][0], alone['Steps'][0]),
                                 alone['Sums'][0]['text'], alone['Wide'][0]['text']])
        # A part that holds two folders gives the definitions they both use once, at its head.
        self.assertEqual(texts[3].count('- Small.oddSum · '), 1)
        self.assertTrue(texts[3].startswith('\n' + search.DEFINITIONS_ELSEWHERE + '\n'))
        self.assertEqual(self.parts(model, folders=['Small.Mid', 'Small.Steps'])[2], [texts[3]])
        # Whole folders fill a part to four fifths. Small.Sums would fit beside Small.Mid and Small.Steps in a
        # part and stands in the next one; Small.Wide, longer than four fifths by itself, is one part and whole.
        full = search.PART_FILL * self.PART
        self.assertEqual(search.PART_FILL, 0.8)
        beside = search.measure(self.together(model, alone['Mid'][0], alone['Steps'][0], alone['Sums'][0]))
        self.assertLessEqual(beside, self.PART)
        self.assertGreater(beside, full)
        self.assertGreater(search.measure(texts[5]), full)
        self.assertGreater(search.measure(self.together(model, *alone['Big'])), self.PART)
        self.assertNotIn('(continued)', ''.join(texts))

    def test_a_new_module_leaves_every_part_that_does_not_hold_its_top_level_folder_the_same(self):
        self.small_parts(self.PART)
        model = self.grown(replay(self.instance), self.WIDER)
        _, corpus, texts = self.parts(model)
        holding = [{top(module) for module in part['modules']} for part in corpus['parts']]
        for new in ('Small.Extra', 'Small.Alpha.Two', 'Small.Big.Above', 'Small.Big.Zed', 'Small.Mid.Two',
                    'Small.Steps.Back', 'Small.Sums.Mid', 'Small.Wide.Two'):
            with self.subTest(new=new):
                after, corpus_after, texts_after = self.parts(self.grown(model, {new: 1}))
                self.assert_whole(after, texts_after, self.PART)
                holding_after = [{top(module) for module in part['modules']} for part in corpus_after['parts']]
                # Byte for byte, and in the same order, the parts without the folder are those there were before.
                self.assertEqual([text for folders, text in zip(holding_after, texts_after) if top(new) not in folders],
                                 [text for folders, text in zip(holding, texts) if top(new) not in folders])
                self.assertEqual(sum(top(new) not in folders for folders in holding), 5 if top(new) != 'Small.Big' else 4)
        # A module early in a folder that is cut inside moves the cut within that folder; a late one does not.
        self.assertEqual(self.parts(self.grown(model, {'Small.Big.Zed': 1}))[2][1], texts[1])
        self.assertNotEqual(self.parts(self.grown(model, {'Small.Big.Above': 1}))[2][1], texts[1])
        # A new top-level folder changes the part it comes to stand in, and no other.
        _, corpus_after, texts_after = self.parts(self.grown(model, {'Small.New.One': 1}))
        self.assertEqual(list(corpus_after['parts'][3]['modules']), ['Small.Mid.One', 'Small.New.One', 'Small.Steps.Next'])
        self.assertEqual(texts_after[:3] + texts_after[4:], texts[:3] + texts[4:])

    def test_a_folder_that_no_longer_fits_beside_its_neighbour_moves_on_and_the_cut_meets_the_earlier_one(self):
        # The cut is made from the canon as it stands. A folder that grows past what its part takes sends the
        # folder after it to the next part: here the text of two parts changes though only one folder did.
        self.small_parts(self.PART)
        model = self.grown(replay(self.instance), self.WIDER)
        _, corpus, texts = self.parts(model)
        after, corpus_after, texts_after = self.parts(self.grown(model, {'Small.Mid.Two': 5}))
        self.assert_whole(after, texts_after, self.PART)
        self.assertEqual([list(part['modules']) for part in corpus_after['parts']], [
            ['Small.Defs', 'Small.Root', 'Small.Alpha.One'], ['Small.Big.One', 'Small.Big.Three'], ['Small.Big.Two'],
            ['Small.Mid.One', 'Small.Mid.Two'],
            ['Small.Steps.Next', 'Small.Sums.High', 'Small.Sums.Low'],
            ['Small.Wide.One']])
        self.assertEqual(texts_after[:3] + texts_after[5:], texts[:3] + texts[5:])
        self.assertNotIn(texts_after[4], texts)
        steps, = self.alone(model, 'Small.Steps')
        sums, = self.alone(model, 'Small.Sums')
        self.assertEqual(texts[4], sums['text'])
        self.assertEqual(texts_after[4], self.together(model, steps, sums))

    def test_narrowing_selects_folders_and_modules_and_refuses_an_unknown_name(self):
        _, corpus, texts = self.parts(folders=['Small.Sums', 'Small.Defs'])
        self.assertEqual(sorted(corpus['modules']), ['Small.Defs', 'Small.Sums.High', 'Small.Sums.Low'])
        # The whole canon is one part here. The search reads it, and parts.json says what it holds of the scope.
        self.assertEqual(texts, self.parts()[2])
        part, = corpus['parts']
        self.assertEqual(part['modules'], {'Small.Defs': 1, 'Small.Sums.High': 1, 'Small.Sums.Low': 2})
        self.assertEqual(part['outside'], ['Small.Root', 'Small.Steps.Next'])
        with self.assertRaisesRegex(search.CanonError, 'no folder or module of the canon has the name Small.Sum$'):
            self.parts(folders=['Small.Sum'])

    def test_a_search_narrowed_to_folders_reads_the_parts_of_the_whole_cut_that_hold_something_of_its_scope(self):
        self.small_parts(self.PART)
        # Small.Huge.One is a module longer than a part, which the cut divides between parts of its own.
        model = self.grown(replay(self.instance), {**self.WIDER, 'Small.Huge.One': 30})
        _, whole, texts = self.parts(model)
        holding = [list(part['modules']) for part in whole['parts']]
        huge = holding.count(['Small.Huge.One'])
        self.assertGreater(huge, 1)
        # A scope in one part beside another folder, in two parts of its own, in two parts beside others, and in
        # the parts of a module that the cut divides.
        for folders, expected in ((['Small.Steps'], [['Small.Mid.One', 'Small.Steps.Next']]),
                                  (['Small.Big'], [['Small.Big.One', 'Small.Big.Three'], ['Small.Big.Two']]),
                                  (['Small.Root', 'Small.Wide'], [['Small.Defs', 'Small.Root', 'Small.Alpha.One'],
                                                                  ['Small.Wide.One']]),
                                  (['Small.Huge'], [['Small.Huge.One']] * huge)):
            with self.subTest(folders=folders):
                _, corpus, narrowed = self.parts(model, folders=folders)
                scope = set(corpus['modules'])
                self.assertEqual(scope, search.scope_modules(canon_index.modules_of(model), folders))
                # The parts read are those of the whole cut that hold a module of the scope, in their order and
                # with their very texts; the parts that hold nothing of the scope are not read.
                numbers = [number for number, modules in enumerate(holding) if scope & set(modules)]
                self.assertEqual([holding[number] for number in numbers], expected)
                self.assertEqual(narrowed, [texts[number] for number in numbers])
                # parts.json says what a part holds of the scope, and names the other modules whose lines it holds.
                for part, number in zip(corpus['parts'], numbers):
                    held = whole['parts'][number]['modules']
                    self.assertEqual(part['modules'], {module: count for module, count in held.items() if module in scope})
                    self.assertEqual(part.get('outside', []), [module for module in held if module not in scope])
                # Over the parts, each module of the scope is counted with all its element lines, also where the cut
                # divides it.
                for module, count in corpus['modules'].items():
                    self.assertEqual(sum(part['modules'].get(module, 0) for part in corpus['parts']), count)
        # The answer of such a search counts the scope alone, and a divided module of which one part was not read
        # stands under "Not read" with the lines of that part.
        _, corpus, _ = self.parts(model, folders=['Small.Big', 'Small.Huge'])
        outcomes = [{'ok': True, 'answer': [{'name': 'Small.inHugeOne1', 'why': 'One.', 'question': 1},
                                            {'name': 'Small.inBigOne1', 'why': 'Big.', 'question': 1},
                                            {'name': 'Small.sumTwo', 'why': 'Beside.', 'question': 1}]}
                    for _ in corpus['parts']]
        # The last part of Small.Huge.One is not read; its first, which holds Small.inHugeOne1, is.
        missed = max(number for number, part in enumerate(corpus['parts']) if 'Small.Huge.One' in part['modules'])
        outcomes[missed] = {'ok': False, 'reason': 'its light session died'}
        first = next(i for i, part in enumerate(corpus['parts']) if 'Small.Huge.One' in part['modules'])
        last_name = sorted(name for name, item in model['elements'].items()
                           if item['module'] == 'Small.Huge.One')[-1]
        outcomes[first]['answer'].append({'name': last_name, 'why': 'Copied from the request.', 'question': 1})
        request = {'instance': str(self.instance), 'text': 'The statements of the big folders.', 'files': ['/q.md'],
                   'folders': ['Small.Big', 'Small.Huge'], 'history': False, 'model': 'claude/sonnet', 'effort': 'low'}
        kept = search.compact(model, corpus['modules'])
        self.assertEqual(kept['elements']['Small.sumTwo'], {'module': 'Small.Sums.Low'})
        (printed,), _, read, hits = search.render(request, corpus, outcomes, kept, Path('/answers'))
        unread = corpus['parts'][missed]['modules']['Small.Huge.One']
        self.assertEqual((read['elements'], read['modules'], read['parts'], read['parts_not_read']),
                         (42 - unread, 4, 2 + huge, 1))
        self.assertIn('Modules counted above with only partial coverage:', printed)
        self.assertIn(f"- Small.Huge.One: {search.plural(unread, 'element')} missing. Check with index Small.Huge.One.", printed)
        self.assertIn('Readers can see other modules for context.', printed)
        self.assertIn('The folder limit does not apply to unpublished work.', printed)
        self.assertIn('Read:\n- Current index (--folder Small.Big and Small.Huge) — '
                      f'{42 - unread} of 42 elements in 4 of 4 modules\n', printed)
        self.assertIn(f"Not read:\n- Small.Huge ({search.plural(unread, 'element')} in 1 module): its light session "
                      'died\n', printed)
        # The hits are the elements of the scope that stood in a part that was read, each once.
        self.assertEqual([hit['name'] for hit in hits['canon']], ['Small.inHugeOne1', 'Small.inBigOne1'])
        self.assertNotIn('Small.sumTwo', printed)

    def test_a_split_module_supplies_its_own_definitions_and_only_points_to_visible_statements(self):
        self.small_parts(900)
        model = self.grown(replay(self.instance), {'Small.Defs': 12, 'Small.Other': 20})
        for name, item in model['elements'].items():
            if name.startswith('Small.inOther'):
                item['statement_uses'] = []
        _, corpus, texts = self.parts(model, folders=['Small.Defs'])
        search.point(corpus, model, ['Where is Small.oddSum used?'])
        self.assertGreater(len(texts), 1)
        for part, text in zip(corpus['parts'], texts):
            self.assertEqual(text.count('- Small.oddSum · '), 1)
            self.assertIn('def oddSum : Nat → Nat', text)
            here = [name for name in sorted(model['elements']) if name.startswith('Small.inDefs')
                    and f'- {name} · ' in text]
            self.assertEqual([p['elements'] for p in part.get('pointers', [])], [here] if here else [])
            self.assertLessEqual(search.measure(text), 900)

    def test_unpublished_work_and_history_are_parts_of_their_own(self):
        candidate = self.unpublished()
        self.replaced_record()
        _, corpus, texts = self.parts(history=True)
        # The work of each session is a part of its own, however little it is.
        self.assertEqual([part['kind'] for part in corpus['parts']], ['canon', 'unpublished', 'unpublished', 'history'])
        self.assertEqual([part['sessions'] for part in corpus['parts'][1:3]], [['swithpeer'], ['swithreview']])
        self.assertTrue(texts[1].startswith('\n<unpublished session="swithpeer" role="attempt" stage="peer" source="report">\n'
                                            '# Report of swithpeer\n'))
        self.assertTrue(texts[1].endswith('worked out by swithpeer.\n</unpublished>\n'))
        self.assertTrue(texts[2].startswith('\n<unpublished session="swithreview" role="attempt" stage="review" source="report">\n'))
        self.assertTrue(texts[2].endswith(
            '<unpublished session="swithreview" role="attempt" stage="review" source="candidate records">\n'
            '- Small.cutByDistances — The sum is bounded by a count of pairs at each distance.\n'
            '</unpublished>\n'))
        self.assertNotIn('swithreview', texts[1])
        self.assertNotIn('swithpeer', texts[2])
        self.assertEqual(corpus['unpublished']['swithreview'],
                         {'role': 'attempt', 'stage': 'review', 'candidate': str(candidate),
                          'report': str(self.instance / 'sessions' / 'swithreview' / 'output' / 'report.md')})
        self.assertIsNone(corpus['unpublished']['swithpeer']['candidate'])
        self.assertIn('<history element="Small.sumTwo" file="000002-record.md">\n# Small.sumTwo: record replaced', texts[3])
        self.assertEqual(corpus['parts'][3]['elements'], ['Small.sumTwo'])
        # A session whose work is published or given up leaves; the part of another session stays the same text.
        state = read_json(self.instance / 'runner' / 'state.json')
        pid, = (pid for pid, pipeline in state['pipelines'].items() if pipeline.get('producer') == 'swithpeer')
        state['pipelines'][pid]['stage'] = 'done'
        write_json(self.instance / 'runner' / 'state.json', state)
        _, corpus, left = self.parts()
        self.assertEqual([part.get('sessions') for part in corpus['parts']], [None, ['swithreview']])
        self.assertEqual(left, [texts[0], texts[2]])
        # A search narrowed to folders reads the canon of those folders, and of the history what belongs to them;
        # the unpublished work it reads whole, as a search of the whole canon does, in the same parts.
        _, corpus, narrowed = self.parts(folders=['Small.Steps'], history=True)
        self.assertEqual([part['kind'] for part in corpus['parts']], ['canon', 'unpublished'])
        self.assertEqual((corpus['parts'][1]['sessions'], narrowed[1]), (['swithreview'], texts[2]))

    def test_the_approaches_tried_on_a_statement_are_read_whether_or_not_the_statement_is_settled(self):
        # What an approach found about a method can bear on other work after its own statement is settled, so a
        # search reads the approaches tried on every statement of its scope. An accepted proof that is not
        # settled, as a derivation of the statement from an open conjecture, leaves the statement open, and a
        # settled proof settles it; neither changes what is read.
        self.approach('Small.sumTwo', 'pairing', 'Pairing the odd numbers', 'Pair the first odd number with the last.',
                      'The pairing is not carried out.')

        def read(**changes):
            model = copy.deepcopy(replay(self.instance))
            for name, change in changes.items():
                model['elements']['Small.' + name].update(change)
            corpus = self.parts(model)[1]
            return [part['elements'] for part in corpus['parts'] if part['kind'] == 'approaches']

        self.assertEqual(read(), [['Small.sumTwo']])
        # Its own proof is accepted and rests on a statement that is not settled.
        self.assertEqual(read(sumTwo={'standing': 'accepted', 'settled': False}), [['Small.sumTwo']])
        # Another declaration proves it from such a statement.
        self.assertEqual(read(sumThree={'statement_of': 'Small.sumTwo', 'standing': 'accepted', 'settled': False}),
                         [['Small.sumTwo']])
        # Settled, by its own proof or by a proof under another declaration, its entries are read all the same.
        self.assertEqual(read(sumTwo={'standing': 'accepted', 'settled': True}), [['Small.sumTwo']])
        self.assertEqual(read(sumThree={'statement_of': 'Small.sumTwo', 'standing': 'accepted', 'settled': True}),
                         [['Small.sumTwo']])



class LeanReaderTests(SearchCase):
    """What the reader of a part of the index is given of the Lean of the canon (search.lean_blocks, Definitions),
    and the elements of its part that it is pointed at for a request (search.point)."""

    def parts(self, **request):
        model = replay(self.instance)
        corpus, texts = search.build_parts(self.instance, {'folders': [], 'history': False, 'own': None, **request}, model,
                                           read_json(self.instance / 'runner' / 'state.json'))
        return model, corpus, texts

    def notions(self):
        """Two definitions in two further top-level folders, `Small.bump` and `Small.wide`, the second built from the
        first and from the canon's `Small.oddSum`, and two statements in a third folder that use `Small.wide`."""
        folder = self.candidate(
            modules={'Small/Base/Core.lean': module_text('/-- One more than a number. -/\ndef bump (n : Nat) : Nat := n + 1'),
                     'Small/Notions/Ext.lean': module_text(
                         '/-- The sum of the odd numbers below one past twice n. -/\ndef wide (n : Nat) : Nat := oddSum (bump n)',
                         imports=('Small.Defs', 'Small.Base.Core')),
                     'Small/Far/Use.lean': module_text('\n\n'.join([
                         theorem('wideZero', ': wide 0 = 1'),
                         theorem('wideBump', '(n : Nat) : wide n = oddSum (bump n)')]), imports=('Small.Notions.Ext',))},
            records={'Small/bump.md': record_text('One more than a number.', weight='unit'),
                     'Small/wide.md': record_text('The sum of the first n + 1 odd numbers.', weight='unit'),
                     'Small/wideZero.md': record_text('The first odd number is one.'),
                     'Small/wideBump.md': record_text('The wider sum unfolds into the sum at one more term.')})
        self.publish(folder)

    def test_a_part_gives_each_statement_with_its_lean_and_each_definition_with_its_lean_text(self):
        model, corpus, texts = self.parts()
        text, = texts
        elements = model['elements']
        self.assertIn('- ' + canon_index.one_line(head(elements['Small.sumTwo'])) + '\n  Lean: Small.sumTwo : oddSum 2 = 4\n',
                      text)
        # A definition has its text as it stands in its module, indented under the line, with its doc comment.
        self.assertIn('- ' + canon_index.one_line(head(elements['Small.oddSum'])) + '\n  Lean:\n'
                      '    /-- The sum of the first `n` odd numbers. -/\n    def oddSum : Nat → Nat\n      | 0 => 0\n'
                      '      | n + 1 => oddSum n + (2 * n + 1)\n', text)
        # The part holds every definition its statements use, so it has no head.
        self.assertNotIn(search.DEFINITIONS_ELSEWHERE, text)
        self.assertNotIn('definitions', corpus['parts'][0])
        # The instructions say what the indented lines and the head are.
        self.assertIn('"Lean:"', search.GIVEN['canon'])
        self.assertIn('"Uses:"', search.GIVEN['canon'])
        self.assertIn(f'"{search.DEFINITIONS_ELSEWHERE}"', search.GIVEN['canon'])

    def test_the_definitions_a_part_uses_from_other_parts_stand_at_its_head_followed_through_their_bodies(self):
        self.notions()
        # Every top-level folder a part of its own: no part holds two groups.
        with patch.object(search, 'PART_FILL', 0):
            model, corpus, texts = self.parts()
        parts = {tuple(part['modules']): (part, text) for part, text in zip(corpus['parts'], texts)}
        self.assertEqual({modules: part.get('definitions') for modules, (part, _) in parts.items()}, {
            ('Small.Defs', 'Small.Root'): None,
            ('Small.Base.Core',): None,
            # `Small.wideZero` names `Small.wide` alone; the body of `Small.wide` uses the other two.
            ('Small.Far.Use',): ['Small.bump', 'Small.oddSum', 'Small.wide'],
            ('Small.Notions.Ext',): ['Small.bump', 'Small.oddSum'],
            ('Small.Steps.Next',): ['Small.oddSum'],
            ('Small.Sums.High', 'Small.Sums.Low'): ['Small.oddSum']})
        _, far = parts[('Small.Far.Use',)]
        elements = model['elements']
        # The head stands first, each definition in the form of the index with the module it is filed in and its Lean;
        # a definition's line ends in the full names of the definitions its type and body use.
        self.assertTrue(far.startswith(
            f'\n{search.DEFINITIONS_ELSEWHERE}\n\n'
            f"- {head(elements['Small.bump'])}\n  filed in Small.Base.Core\n  Lean:\n"
            '    /-- One more than a number. -/\n    def bump (n : Nat) : Nat := n + 1\n'
            f"- {head(elements['Small.oddSum'])}\n  filed in Small.Defs\n  Lean:\n"), far[:400])
        self.assertIn(f"- {head(elements['Small.wide'])}\n  filed in Small.Notions.Ext\n  Lean:\n"
                      '    /-- The sum of the odd numbers below one past twice n. -/\n'
                      '    def wide (n : Nat) : Nat := oddSum (bump n)\n  Uses: Small.bump, Small.oddSum\n'
                      '\n## Folder Small.Far\n', far)
        # The elements of the part follow, each once.
        self.assertEqual(far.count('- Small.wideZero · '), 1)
        # Cut with the parts filled as usual, the whole test canon is one part: every definition stands in it once,
        # in its module, and none at a head.
        _, corpus, texts = self.parts()
        text, = texts
        self.assertNotIn('definitions', corpus['parts'][0])
        self.assertEqual(text.count('- Small.wide · '), 1)

    def test_a_definition_whose_lean_text_is_long_is_given_by_its_signature_and_its_length(self):
        entry = Canon(self.instance).load_index()['entries']['Small.oddSum']
        length = len(lean_text(Canon(self.instance), entry))
        with patch.object(search, 'DEFINITION_CHARS', length - 1):
            model, _, texts = self.parts()
        oddsum = model['elements']['Small.oddSum']
        self.assertIn('- ' + canon_index.one_line(head(oddsum)) + '\n  Lean: ' + canon_index.one_line(oddsum['statement'])
                      + f'\n  Only the signature is shown. The source contains {length} characters.\n', texts[0])
        self.assertNotIn('/-- The sum of the first `n` odd numbers. -/', texts[0])
        with patch.object(search, 'DEFINITION_CHARS', length):
            self.assertIn('/-- The sum of the first `n` odd numbers. -/', self.parts()[2][0])

    def test_the_lean_text_of_a_definition_that_is_not_where_the_index_places_it_stops_the_search(self):
        # No publication has come since the research was read, so reading it again would find the same files; the
        # search ends with an error that says so, and does not wait.
        path = self.instance / 'canon' / 'lean' / 'Small' / 'Defs.lean'
        path.write_text('-- a line the index does not know\n' + path.read_text(encoding='utf-8'), encoding='utf-8',
                        newline='\n')
        with self.assertRaisesRegex(search.LeanMoved, '^the Lean text of Small.oddSum is not where'):
            self.parts()
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 1, text)
        self.assertRegex(json.loads(text)['error'], r'^the search ended with an error: the Lean text of Small\.oddSum is '
                                                     r'not where .*, but no publication intervened\. '
                                                     r'The canon files and index disagree\.')
        self.assertEqual(self.calls(), [])
        # An index of another revision than the research is refused as well (search.lean_blocks).
        model = replay(self.instance)
        index = Canon(self.instance).load_index()
        with self.assertRaisesRegex(search.LeanMoved, 'index is at revision'):
            search.lean_blocks(self.instance, {**model, 'revision': model['revision'] - 1}, index)

    def test_the_reader_is_pointed_at_the_elements_that_use_the_most_definitions_a_request_names(self):
        self.notions()
        questions = ['Is `Small.wide` ever described through `Small.bump`?',
                     # Most elements of the canon use `Small.oddSum`, so it singles out nothing.
                     'What is `Small.oddSum` of three?',
                     'Where is the sum of the first two odd numbers worked out?',
                     # A plain word is no name, as `bump` here.
                     'Is Small.wide of n the sum up to bump n?']
        model, corpus, _ = self.parts()
        search.point(corpus, model, questions)
        part, = corpus['parts']
        self.assertEqual(part['pointers'], [
            {'named': ['Small.bump', 'Small.wide'], 'most': 2, 'elements': ['Small.wideBump']},
            None, None,
            {'named': ['Small.wide'], 'most': 1, 'elements': ['Small.wideBump', 'Small.wideZero']}])
        # A narrowed search is pointed at elements of its scope alone, in the same part.
        model, corpus, _ = self.parts(folders=['Small.Notions'])
        search.point(corpus, model, questions[:1])
        part, = corpus['parts']
        self.assertEqual(part['pointers'], [{'named': ['Small.bump', 'Small.wide'], 'most': 1, 'elements': ['Small.wide']}])
        # The elements taken are those of the whole scope that use the most of the names, and each part is pointed
        # at those of them it holds: a part that holds none has no entry.
        with patch.object(search, 'PART_FILL', 0):
            model, corpus, _ = self.parts()
        search.point(corpus, model, questions)
        self.assertEqual({tuple(part['modules']): part.get('pointers') for part in corpus['parts'] if part.get('pointers')}, {
            ('Small.Far.Use',): [
                {'named': ['Small.bump', 'Small.wide'], 'most': 2, 'elements': ['Small.wideBump']}, None, None,
                {'named': ['Small.wide'], 'most': 1, 'elements': ['Small.wideBump', 'Small.wideZero']}]})
        # The turn of each question carries its pointers, and the part is the same text for both turns.
        files = [self.request(questions[0], 'first.md'), self.request(questions[2], 'second.md')]
        code, text = self.command(self.searcher(), '--file', files[0], '--file', files[1])
        self.assertEqual(code, 0, text)
        first, second = self.calls()
        self.assertEqual(first['system'], second['system'])
        self.assertIn('END REQUEST\n\nThe request mentions `Small.bump` and `Small.wide`. The following declarations '
                      'use 2 of these 2 definitions, the highest count in scope: `Small.wideBump`. ' + search.POINTERS
                      + '\n\nReturn only the requested JSON object.', first['request'])
        self.assertIn('END REQUEST\n\nReturn only the requested JSON object.', second['request'])
        folder, = self.folders()
        self.assertEqual(read_json(folder / 'parts.json')['parts'][0]['pointers'][1], None)

    def test_the_records_of_a_candidate_under_review_are_given_with_their_lean_statements(self):
        self.unpublished()
        # The review's candidate as a peer prepares it: its own check printed each statement (prepared.json).
        candidate = self.candidate(modules={'Small/Cut.lean': module_text(theorem('cutByDistances', ': oddSum 3 ≤ 9'))},
                                   records={'Small/cutByDistances.md': record_text('The sum is bounded by nine.')})
        state = read_json(self.instance / 'runner' / 'state.json')
        job, = (job for key, job in state['jobs'].items() if key.endswith(':review:speer'))
        job['task']['candidate'] = str(candidate)
        write_json(self.instance / 'runner' / 'state.json', state)
        _, corpus, texts = self.parts()
        work, = (text for part, text in zip(corpus['parts'], texts) if part.get('sessions') == ['swithreview'])
        self.assertIn('<unpublished session="swithreview" role="attempt" stage="review" source="candidate records">\n'
                      '- Small.cutByDistances — The sum is bounded by nine.\n'
                      '  Lean: Small.cutByDistances : oddSum 3 ≤ 9\n</unpublished>\n', work)


class LightTests(ReaderCLI, unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(remove_tree, self.root)
        self.install_reader()

    def test_the_command_of_a_light_session_has_no_tools_and_none_of_the_operators_settings(self):
        folder = self.root / 'light'
        folder.mkdir()
        line = light.command('claude', 'claude/sonnet', 'low', folder, folder / 'system.txt')
        argv = line.argv
        self.assertEqual(argv[argv.index('--model') + 1], 'sonnet')  # without the [1m] of a worker
        for option, value in (('--tools', ''), ('--setting-sources', ''), ('--system-prompt-file', str(folder / 'system.txt')),
                              ('--mcp-config', str(folder / 'worker-mcp.json')), ('--effort', 'low')):
            self.assertEqual(argv[argv.index(option) + 1], value, option)
        for option in ('--print', '--strict-mcp-config', '--disable-slash-commands', '--no-session-persistence'):
            self.assertIn(option, argv)
        self.assertEqual(read_json(folder / 'worker-mcp.json'), {'mcpServers': {}})
        self.assertTrue(read_json(folder / 'worker-settings.json')['disableAllHooks'])
        self.assertEqual(line.cwd, folder.resolve())
        with self.assertRaisesRegex(ValueError, 'The primary reader requires a Claude model'):
            light.command('codex', 'codex/gpt', 'low', folder, folder / 'system.txt')

    def test_a_refusal_an_error_and_a_cli_that_died_are_told_apart(self):
        for name, rule, expected in (
                ('limit', {'refuse': 'usage_limit'}, ('refused', 'usage_limit')),
                ('credits', {'refuse': 'model_requires_usage_credits'}, ('refused', 'model_requires_usage_credits')),
                ('safeguard', {'refuse': 'model_refusal'}, ('refused', 'model_refusal')),
                ('died', {'exit': 3}, ('error', 'the Claude CLI exited with code 3 before answering this request')),
                # A result of another subtype than `success` carries no text; what is said of it is its subtype.
                ('broken', {'error_subtype': 'error_during_execution'},
                 ('error', 'the Claude CLI ended the turn with an error: error_during_execution'))):
            self.script([rule])
            folder, (answered, usage, code) = self.run_turns(['The request.'], name)
            kind, said = expected
            turn, = answered
            self.assertIsNone(turn['text'], name)
            if kind == 'refused':
                self.assertEqual(turn['refused']['reason'], said, name)
                self.assertGreater(turn['refused']['until'], time.time(), name)
                self.assertIsNone(turn['error'], name)
            else:
                self.assertIsNone(turn['refused'], name)
                self.assertIn(said, turn['error'], name)
        # A CLI that cannot be started is an error as well: the first request has that error and no other request
        # an entry. The call of a second reader (light.codex_turn) says it in the same words.
        (self.root / 'system.txt').write_text('x', encoding='utf-8')
        for cli, model in (('Claude', 'claude/sonnet'), ('Codex', SECOND)):
            answered, usage, code = light.run_turns(
                self.root / f'missing-turns-{cli}', self.root / 'system.txt', ['r', 's'],
                executable=str(self.root / 'no-such-cli'), model=model, effort='low', retry_seconds=5)
            self.assertEqual(([(turn['text'], turn['refused']) for turn in answered], usage['tokens'], code),
                             ([(None, None)], {}, None))
            self.assertIn(f'the {cli} CLI could not be started: ', answered[0]['error'])

    def test_a_slot_is_held_by_one_holder_at_a_time(self):
        slots, order = self.root / 'slots', []

        def second():
            with light.slot(slots, 1):
                order.append('second')

        with light.slot(slots, 1) as first:
            thread = threading.Thread(target=second)
            thread.start()
            time.sleep(3 * light.SLOT_POLL_SECONDS)
            order.append('first releases')
        thread.join(timeout=30)
        self.assertEqual((first, order), (0, ['first releases', 'second']))
        with light.slot(slots, 2) as one, light.slot(slots, 2) as two:
            self.assertEqual({one, two}, {0, 1})

    # Three requests of twelve characters, each answered with eleven, after a system prompt of twenty-four.
    REQUESTS = ['Request one.', 'Request two.', 'Request six.']

    def answering(self, *more):
        """The script that answers each of REQUESTS with its own text, after the rules `more`."""
        self.script(list(more) + [{'request': text, 'answer': 'Answer ' + text.split()[1]} for text in self.REQUESTS])

    def run_turns(self, requests, name='turns'):
        folder = self.root / name
        (self.root / 'system.txt').write_text('Instructions and a text.', encoding='utf-8')
        return folder, light.run_turns(folder, self.root / 'system.txt', requests, executable=self.cli,
                                       model='claude/sonnet', effort='low', retry_seconds=5)

    def test_a_light_session_answers_each_request_in_a_turn_of_its_own_and_in_their_order(self):
        self.answering()
        folder, (answered, usage, code) = self.run_turns(self.REQUESTS)
        self.assertEqual(answered, [{'text': 'Answer ' + text.split()[1], 'refused': None, 'error': None}
                                    for text in self.REQUESTS])
        self.assertEqual(code, 0)
        # The use is that of the whole conversation, which the last turn reports, and the time that of the three
        # turns together, each of which reports its own.
        self.assertEqual((usage['tokens'], round(usage['cost_usd'], 6), usage['seconds']), (
            {'inputTokens': 9, 'outputTokens': 120, 'cacheReadInputTokens': 3000, 'cacheCreationInputTokens': 600},
            0.0375, 3.6))
        calls = self.calls()
        self.assertEqual([(call['pid'], call['turn'], call['request']) for call in calls],
                         [(calls[0]['pid'], turn, text) for turn, text in enumerate(self.REQUESTS, 1)])
        # What the CLI was given: the options through the command file, the system prompt, the requests as
        # messages on its standard input, the session's own folder as its working folder, and the smaller cap on
        # what it writes.
        argv = calls[0]['argv']
        self.assertEqual((argv[argv.index('--input-format') + 1], argv[argv.index('--tools') + 1]), ('stream-json', ''))
        self.assertEqual({call['system'] for call in calls}, {'Instructions and a text.'})
        self.assertEqual(Path(calls[0]['cwd']), folder.resolve())
        self.assertEqual(calls[0]['output_tokens'], str(light.OUTPUT_TOKENS))
        self.assertTrue((folder / 'cli.stdout.jsonl').is_file())
        self.assertEqual([json.loads(line) for line in (folder / 'request.txt').read_text(encoding='utf-8').splitlines()],
                         self.REQUESTS)
        # A turn that ends in an error ends the session, and what the CLI says of the error is given whole. The
        # stand-in answers every line it is given, so the request after it was not written: a turn is asked once the
        # one before has been answered.
        long = ' '.join(['Prompt is too long.'] + ['The text exceeds the window.'] * 12)
        self.answering({'request': 'Request two.', 'error': long})
        folder, (answered, usage, code) = self.run_turns(self.REQUESTS, 'failed')
        self.assertEqual([turn['text'] for turn in answered], ['Answer one.', None])
        self.assertEqual(answered[1]['error'], 'the Claude CLI ended the turn with an error: ' + long)
        self.assertEqual([call['request'] for call in self.calls()[3:]], self.REQUESTS[:2])
        # A turn that ends without an answer ends the session too, and is not reported as an error of the CLI.
        self.answering({'request': 'Request two.', 'answer': ' '})
        folder, (answered, usage, code) = self.run_turns(self.REQUESTS, 'silent')
        self.assertEqual([turn['text'] for turn in answered], ['Answer one.', None])
        self.assertEqual(answered[1]['error'], 'the reader finished the turn without answering')

    def test_a_result_without_usage_keeps_the_readers_last_cumulative_report(self):
        self.answering({'request': 'Request two.', 'error_without_usage': 'Interrupted.'})
        _, (answered, usage, _) = self.run_turns(self.REQUESTS)
        self.assertEqual([turn['text'] for turn in answered], ['Answer one.', None])
        self.assertEqual(answered[1]['error'], 'the Claude CLI ended the turn with an error: Interrupted.')
        self.assertEqual(usage['tokens']['outputTokens'], 40)
        self.assertEqual((usage['cost_usd'], usage['seconds'], usage['partial']), (0.0125, 2.4, True))

    def test_a_light_session_asks_no_request_that_its_window_has_no_more_room_for(self):
        # The part is 24 / 2.5 = 9.6 tokens, a request 12 / 2.5 = 4.8 and an answer 11 / 2.5 = 4.4. Before the
        # second request the conversation holds 18.8 tokens, and before the third 28. With room for 28 besides what
        # the session may write, the second fits (23.6) and the third does not (32.8).
        self.answering()
        with patch.object(light, 'WINDOW_TOKENS', light.OUTPUT_TOKENS + 28):
            folder, (answered, usage, code) = self.run_turns(self.REQUESTS)
        self.assertEqual([turn['text'] for turn in answered], ['Answer one.', 'Answer two.'])
        self.assertEqual([call['request'] for call in self.calls()], self.REQUESTS[:2])
        # The first request is asked however little room there is.
        with patch.object(light, 'WINDOW_TOKENS', 1):
            folder, (answered, usage, code) = self.run_turns(self.REQUESTS, 'small')
        self.assertEqual([turn['text'] for turn in answered], ['Answer one.'])
        self.assertEqual(len(self.calls()), 3)

    def test_a_turn_not_answered_within_the_limit_ends_the_session_and_the_requests_after_it_are_not_asked(self):
        # The stand-in holds the second turn until the file `go` is there, which is made when the test is over. Once
        # the stand-in has that turn's request, the clock of light.py is an hour ahead: the limit has passed, and the
        # test does not wait for it.
        self.answering({'request': 'Request two.', 'hold': 'go', 'answer': 'Late.'})
        self.addCleanup((self.scenario_folder / 'go').touch)

        def pause(seconds):
            time.sleep(seconds)
            if len(self.calls()) == 2:
                clock.monotonic.side_effect = lambda: time.monotonic() + 3600

        with patch.object(light, 'time', wraps=time) as clock:
            clock.sleep.side_effect = pause
            folder, (answered, usage, code) = self.run_turns(self.REQUESTS)
        self.assertEqual(answered, [{'text': 'Answer one.', 'refused': None, 'error': None},
                                    {'text': None, 'refused': None, 'error': (
                                        f'the reader timed out after {light.LIMIT_SECONDS} seconds without answering')}])
        self.assertIsNone(code)  # the CLI was ended here
        self.assertEqual([call['request'] for call in self.calls()], self.REQUESTS[:2])
        from accounting import usage as totals
        home = self.root / 'runner/search'
        home.mkdir(parents=True, exist_ok=True)
        search.record(home, {'kind': 'search', 'key': 'two-turns', 'caller': 'operator',
                             'model': 'claude/sonnet', 'effort': 'low'}, usage=usage)
        shown = totals(self.root, {'sessions': {}})
        self.assertEqual(shown['tokens']['claude']['outputTokens'], 40)
        self.assertEqual(shown['gaps']['partial'], 1)
        self.assertEqual(shown['by_role']['operator']['unmeasured'], 1)

    def test_a_cli_that_does_not_end_once_its_input_is_closed_is_ended_and_its_answers_stand(self):
        # The stand-in answers its one request and then, at the end of its input, does not end until the file `go`
        # is there, which is made when the test is over. Left to itself it would end after a minute, with the exit
        # code 0. The session waits END_SECONDS for it and then ends it.
        self.answering({'linger': 'go'})
        self.addCleanup((self.scenario_folder / 'go').touch)
        with patch.object(light, 'END_SECONDS', 1):
            folder, (answered, usage, code) = self.run_turns(self.REQUESTS[:1])
        self.assertIsNone(code)  # the CLI was ended here
        # What the session answered before stands, with what the CLI reported of its use.
        self.assertEqual(answered, [{'text': 'Answer one.', 'refused': None, 'error': None}])
        self.assertEqual(usage['tokens']['outputTokens'], 40)

    def test_a_session_that_does_not_take_a_long_request_is_ended_at_the_limit(self):
        # The stand-in reads nothing of its input until the file `go` is there, and the request is longer than a
        # pipe holds, so writing it waits for a reader: a pipe holds a few kilobytes on Windows and sixteen pages
        # on Linux, a megabyte where a page is 64 KB. The file is made once the test has looked.
        self.script([{'deaf': 'go'}])
        go = self.scenario_folder / 'go'
        self.addCleanup(go.touch)
        long = 'A request longer than a pipe holds. ' * 32000
        self.assertGreater(len(long), 1 << 20)
        done = []
        with patch.object(light, 'LIMIT_SECONDS', 1):
            thread = threading.Thread(target=lambda: done.append(self.run_turns([long, 'Request two.'])), daemon=True)
            began = time.monotonic()
            thread.start()
            thread.join(30)
            waited = thread.is_alive()
            go.touch()  # whatever happened, the stand-in reads now, and nothing of the test stays at work
            thread.join(120)
        self.assertFalse(waited, 'run_turns had not returned 30 seconds after the limit of 1 second')
        self.assertLess(time.monotonic() - began, 30)
        _, (answered, usage, code) = done[0]
        self.assertEqual(answered, [{'text': None, 'refused': None,
                                     'error': 'the request could not be written to the reader within 1 s'}])

    def test_a_cli_that_ends_before_it_reads_a_long_request_leaves_the_request_not_taken(self):
        # The stand-in ends as it starts, with the exit code 3, and reads nothing of its input (the rule `gone` of
        # tests/light_cli.py). The request is longer than a pipe holds, so writing it waits for a reader and fails
        # once the CLI has ended. The request after it is not asked.
        self.script([{'gone': 3}])
        long = 'A request longer than a pipe holds. ' * 32000
        self.assertGreater(len(long), 1 << 20)
        _, (answered, usage, code) = self.run_turns([long, 'Request two.'])
        self.assertEqual(answered, [{'text': None, 'refused': None,
                                     'error': 'the input stream failed before the request could be delivered to the reader'}])
        self.assertEqual((code, self.calls()), (3, []))

    def test_the_second_reader_is_a_codex_call_that_reads_only_what_it_is_given_and_answers_the_first_request(self):
        system = self.root / 'system.txt'
        system.write_text('Instructions and a text.', encoding='utf-8')
        given = []

        def codex(argv, **options):
            """The Codex CLI: it writes the stream of a turn that it completes."""
            given.append((argv, options['stdin'].read().decode('utf-8')))
            for event in ({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'The answer.'}},
                          {'type': 'turn.completed', 'usage': {'input_tokens': 50, 'output_tokens': 4}}):
                options['stdout'].write((json.dumps(event) + '\n').encode('utf-8'))
            return subprocess.CompletedProcess(argv, 0)

        with patch.object(light.subprocess, 'run', side_effect=codex):
            answered, usage, code = light.run_turns(self.root / 'second', system, self.REQUESTS, executable='codex',
                                                    model='codex/gpt', effort='medium', retry_seconds=5)
        self.assertEqual(answered, [{'text': 'The answer.', 'refused': None, 'error': None}])
        self.assertEqual((usage['tokens'], usage['cost_usd'], code), ({'input_tokens': 50, 'output_tokens': 4}, None, 0))
        (argv, request), = given
        self.assertEqual((request, argv[-1]), (self.REQUESTS[0], '-'))
        # The part stands where the CLI takes its instructions from; the call changes nothing, has neither a shell
        # nor the web, and leaves no conversation.
        self.assertIn('model_instructions_file=' + json.dumps(system.resolve().as_posix(), ensure_ascii=False), argv)
        self.assertEqual(argv[argv.index('--sandbox') + 1], 'read-only')
        for tool in ('shell_tool', 'unified_exec'):
            self.assertEqual(argv[argv.index(tool) - 1], '--disable')
        self.assertIn('web_search="disabled"', argv)
        self.assertNotIn('web_search="live"', argv)
        self.assertIn('--ephemeral', argv)

    def read_turns(self, texts, refused):
        """search.read_turns on a part of its own, with the use of each session in the ledger of self.root / 'home'."""
        base, home = self.root / 'part', self.root / 'home'
        for folder in (base, home):
            folder.mkdir(exist_ok=True)
        (base / 'system.txt').write_text('Instructions and a text.', encoding='utf-8')
        request = {'kind': 'search', 'key': 's-turns-r1', 'caller': 'ssearcher', 'model': 'claude/sonnet', 'effort': 'low',
                   'cli': self.cli, 'parallel': 1, 'retry_seconds': 5}
        return search.read_turns(base, texts, search.hits_of('canon'), request, home, refused)

    def test_a_question_whose_turn_gave_no_answer_in_the_form_asked_for_is_asked_again_in_another_session(self):
        found = answer(hits=[{'name': 'Small.one', 'why': 'One.'}])
        self.script([{'request': 'Question one.', 'times': 1, 'answer': 'Not in the form.'},
                     {'request': 'Question one.', 'answer': found},
                     {'request': 'Question two.', 'answer': 'Never in the form.'}])
        previous = self.root / 'part' / 'run-2' / 'request.txt'
        previous.parent.mkdir(parents=True)
        previous.write_text('Earlier attempt.', encoding='utf-8')
        with patch.object(search, 'LIGHT_TRIES', 3):
            outcomes = self.read_turns(['Question one.', 'Question two.'], {})
        self.assertEqual(previous.read_text(encoding='utf-8'), 'Earlier attempt.')
        self.assertEqual(len(list(previous.parent.parent.glob('run-*/request.txt'))), 4)
        self.assertEqual(outcomes, [
            {'ok': True, 'answer': [{'name': 'Small.one', 'why': 'One.'}]},
            {'ok': False, 'reason': 'the reader returned an answer in the wrong format'}])
        # Each session asked every question that had no outcome yet; the second was given up after three tries.
        calls = self.calls()
        sessions = list(dict.fromkeys(call['pid'] for call in calls))
        self.assertEqual([[call['request'] for call in calls if call['pid'] == pid] for pid in sessions],
                         [['Question one.', 'Question two.'], ['Question one.', 'Question two.'], ['Question two.']])
        ledger = [json.loads(line) for line in (self.root / 'home' / 'ledger.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([line['light_sessions'] for line in ledger], [1, 1, 1])

    def test_a_refusal_of_the_provider_leaves_the_questions_not_answered_unavailable_and_starts_no_session(self):
        self.script([{'request': 'Question two.', 'refuse': 'usage_limit'},
                     {'answer': answer(hits=[{'name': 'Small.one', 'why': 'One.'}])}])
        refused = {}
        outcomes = self.read_turns(['Question one.', 'Question two.', 'Question three.'], refused)
        # The turn answered before the refusal stands.
        self.assertTrue(outcomes[0]['ok'])
        self.assertEqual((outcomes[1]['ok'], outcomes[1]['unavailable']), (False, 'usage_limit'))
        self.assertRegex(outcomes[1]['reason'], r'^the provider refused this reader \(usage_limit\)\. '
                                                r'Estimated retry time: \d{4}-\d\d-\d\d \d\d:\d\d$')
        # The question that was not asked names the same time as the one that was refused.
        self.assertEqual(outcomes[2], {'ok': False, 'unavailable': 'usage_limit', 'reason': (
            'not started: the provider refused another reader for this request (usage_limit). Estimated retry time: '
            + outcomes[1]['reason'].split('Estimated retry time: ')[1])})
        self.assertEqual(refused['reason'], 'usage_limit')
        self.assertEqual([call['request'] for call in self.calls()], ['Question one.', 'Question two.'])
        # Another part of the same work starts no session either.
        again, = self.read_turns(['Question four.'], refused)
        self.assertEqual((again['ok'], again['unavailable']), (False, 'usage_limit'))
        self.assertEqual(len(self.calls()), 2)


class SearchTests(SearchCase):
    def test_a_search_returns_hits_filled_in_from_the_canon_and_drops_a_name_the_canon_does_not_have(self):
        # A row may still carry keys that the form does not ask for, as a kind of match; they are not kept.
        self.script([{'answer': answer(hits=[
            {'name': '`Small.oddSum`', 'match': 'related', 'why': 'The definition of the sum.'},
            {'name': 'Small.invented', 'why': 'It would be exactly what is asked.'},
            {'name': 'Small.sumTwo', 'why': 'It states the value of the sum for two terms.'},
            {'name': 'Small.sumTwo', 'why': 'Named twice.'}])}])
        request = self.request()
        code, text = self.command(self.searcher(), '--file', request)
        self.assertEqual(code, 0, text)
        model = replay(self.instance)
        folder, = self.folders()
        first = (f"Search of the canon · revision {model['sequence']} · read by claude/sonnet at low effort · "
                 f"{text.splitlines()[0][-16:]}")
        # The command prints the list of the answer files: one file, for the one question.
        self.assertEqual(text, f"""{first}

{search.READ_WHOLE}

- Question in {request.resolve()}: {folder / 'answers' / '1.txt'}
  hits: 2 in the canon, 0 among the approaches tried, 0 in unpublished work
""")
        # The answer gives the question it answers, every hit with the line of its element in the order in which
        # its reader named them, and what was read and what was not.
        self.assertEqual((folder / 'answers' / '1.txt').read_text(encoding='utf-8'), f"""{first}
Question in {request.resolve()}: Where is the sum of the first two odd numbers worked out?

Hits in the canon (2)

- {head(model['elements']['Small.oddSum'])}
  filed in Small.Defs
  why: The definition of the sum.

- {head(model['elements']['Small.sumTwo'])}
  filed in Small.Sums.Low
  why: It states the value of the sum for two terms.

Hits in approaches tried on statements of the canon (0)

Hits in unpublished work (0)

Read:
- Current index (all modules) — 6 of 6 elements in 5 of 5 modules
- approach entries for 0 elements in scope
- unpublished work from 0 sources. Each producer or submission folder counts once if all its parts were read.
Not read:
- the account of the whole problem (use `question q0`)
- earlier versions of elements (add --history to include them)

A search can miss useful work. A part counts as read only if readers answer every question. Index readers see theorem statements without proofs and only the signature and source length of very long definitions. Use `log --full` for recent changes and `index <name>` to list a whole level. Check the current record and verdict with `view <element> --full` and the Lean declaration with `view <element> --part source`.
""")
        text = self.whole(text)
        self.assertIn('The first two odd numbers sum to four.', text)  # the self-description, from the record
        self.assertNotIn('Small.invented', text)
        self.assertNotIn('Named twice', text)  # the first time an element is named is the one that counts
        call, = self.calls()
        self.assertIn('BEGIN REQUEST\nWhere is the sum of the first two odd numbers worked out?\nEND REQUEST\n',
                      call['request'])
        self.assertTrue(call['system'].startswith(search.READER))
        self.assertIn('\nBEGIN PART\n', call['system'])
        # The files of the search, under the instance's runner folder, named by the request and the number of
        # publications at its start.
        self.assertRegex(folder.name, r'^s-[0-9a-f]{16}-r1$')
        self.assertEqual(read_json(folder / 'request.json')['caller'], 'ssearcher')
        # parts.json says what each part holds, and the identity of the whole text its light sessions are given,
        # by which searches of the same part are read together (search.read_joint).
        part, = read_json(folder / 'parts.json')['parts']
        self.assertEqual(part.pop('sha'), search.part_sha(call['system'], {
            'instance': str(self.instance.resolve()), 'model': 'claude/sonnet', 'effort': 'low'}))
        self.assertEqual(part, {'kind': 'canon', 'modules': {
            'Small.Defs': 1, 'Small.Root': 1, 'Small.Steps.Next': 1, 'Small.Sums.High': 1, 'Small.Sums.Low': 2}})
        # The part was read, so its text is kept no longer, and neither is the folder of its light session:
        # the outcome holds what that session gave.
        self.assertFalse((folder / 'parts' / '01' / 'system.txt').exists())
        self.assertTrue(read_json(folder / 'parts' / '01' / 'outcome.json')['ok'])
        self.assertEqual(list((folder / 'parts' / '01').glob('run-*')), [])
        result = read_json(folder / 'result.json')
        self.assertTrue(result['complete'])
        self.assertEqual(result['answers'], [str(folder / 'answers' / '1.txt')])
        self.assertEqual(result['text'] + '\n', self.command(self.searcher(), '--file', request)[1])
        self.assertEqual([(hit['name'], hit['why']) for hit in result['hits']['canon']],
                         [('Small.oddSum', 'The definition of the sum.'),
                          ('Small.sumTwo', 'It states the value of the sum for two terms.')])
        self.assertEqual(len(self.calls()), 1)  # the same command, given again, is answered from the search
        self.assertEqual((result['hits']['approaches'], result['read']['approach_elements']), ([], 0))

    def test_the_hits_of_the_canon_stand_by_how_close_their_readers_judged_them_with_no_kinds(self):
        self.small_parts()
        # Four parts: the modules directly under the library, Small.Steps, Small.Sums.High and Small.Sums.Low. A row
        # that still says what kind of match it is keeps its place: the order is the reader's order alone.
        self.script([{'system': '### Module Small.Defs', 'answer': answer(hits=[
                         {'name': 'Small.oddSum', 'why': 'The definition of the sum.'},
                         {'name': 'Small.root', 'why': 'The root.'}])},
                     {'system': '### Module Small.Steps.Next', 'answer': answer(hits=[
                         {'name': 'Small.sumSucc', 'why': 'The step gives every value.'}])},
                     {'system': '### Module Small.Sums.High', 'answer': answer(hits=[
                         {'name': 'Small.sumThree', 'why': 'Nine.'}])},
                     {'system': '### Module Small.Sums.Low', 'answer': answer(hits=[
                         {'name': 'Small.sumZero', 'match': 7, 'why': 'Zero.'},
                         {'name': 'Small.sumTwo', 'match': 'direct', 'why': 'Four.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertIn('  hits: 6 in the canon, 0 among the approaches tried, 0 in unpublished work\n', text)
        elements = replay(self.instance)['elements']
        # The first hit of every part comes first, in the order of the parts, and then the second of each:
        # Small.root and Small.sumTwo, the second hits of the first and the last part, follow the first hits.
        order = ('Small.oddSum', 'Small.sumSucc', 'Small.sumThree', 'Small.sumZero', 'Small.root', 'Small.sumTwo')
        hits = self.whole(text).split('\nRead:\n')[0]
        lines = [line for line in hits.splitlines() if line.startswith(('Hits in', '- '))]
        self.assertEqual(lines, ['Hits in the canon (6)'] + ['- ' + head(elements[name]) for name in order]
                         + ['Hits in approaches tried on statements of the canon (0)',
                            'Hits in unpublished work (0)'])
        for said in ('direct', 'related', 'Direct', 'Related'):
            self.assertNotIn(said, hits)

    def test_a_hit_counts_only_where_the_element_stood_in_the_part_that_named_it(self):
        self.small_parts()
        # The part of the modules directly under the library names an element of another part, as a light
        # session can that knows the name from the request. The element's own part names it with its own sentence.
        elsewhere = {'name': 'Small.sumTwo', 'why': 'Named from the request, not from this part.'}
        self.script([{'system': '### Module Small.Defs', 'answer': answer(hits=[
                         elsewhere, {'name': 'Small.oddSum', 'why': 'The definition of the sum.'}])},
                     {'system': '### Module Small.Sums.Low', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        text = self.whole(text)
        self.assertIn('Hits in the canon (2)', text)
        self.assertIn('  why: Four.\n', text)
        self.assertNotIn('Named from the request', text)
        # Where the element's own part was not read, the name is no hit at all.
        self.script([{'system': '### Module Small.Defs', 'answer': answer(hits=[elsewhere])},
                     {'system': '### Module Small.Sums.Low', 'exit': 3}])
        code, text = self.command(self.searcher(), '--file', self.request('Another request.', 'other.md'))
        self.assertEqual(code, 0, text)
        text = self.whole(text)
        self.assertIn('Hits in the canon (0)', text)
        self.assertIn('Not read:\n- Small.Sums (1 of its 2 modules: Small.Sums.Low)', text)
        self.assertNotIn('Small.sumTwo', text)
        # A search narrowed to a folder prints no element that is filed outside it.
        self.script([{'answer': answer(hits=[elsewhere, {'name': 'Small.sumSucc', 'why': 'The step.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request(), '--folder', 'Small.Steps')
        self.assertEqual(code, 0, text)
        text = self.whole(text)
        self.assertIn('Hits in the canon (1)', text)
        self.assertNotIn('Small.sumTwo', text)

    def test_a_name_with_the_module_before_the_elements_own_name_is_the_one_element_of_the_part_that_ends_so(self):
        # A light session sometimes writes the module, or a part of it, before the last component of the name of
        # an element whose line it read. The first two names are such names of elements of the part. The third
        # begins with another library, and no element ends as the fourth does.
        self.script([{'answer': answer(hits=[
            {'name': 'Small.Sums.Low.sumTwo', 'why': 'Four.'},
            {'name': 'Small.Steps.sumSucc', 'why': 'The step.'},
            {'name': 'Other.Sums.Low.sumZero', 'why': 'Of another library.'},
            {'name': 'Small.Sums.Low.sumFour', 'why': 'No element ends so.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        text = self.whole(text)
        self.assertIn('Hits in the canon (2)', text)
        elements = replay(self.instance)['elements']
        # The hit is the element, with its line from the canon and the sentence of the reader that named it.
        self.assertIn('- ' + head(elements['Small.sumTwo']) + '\n  filed in Small.Sums.Low\n  why: Four.\n',
                      text)
        self.assertIn('- ' + head(elements['Small.sumSucc']) + '\n  filed in Small.Steps.Next\n  why: The step.\n',
                      text)
        for said in ('Small.Sums.Low.sumTwo', 'Small.Steps.sumSucc', 'Of another library', 'No element ends so'):
            self.assertNotIn(said, text)
        result = read_json(self.folders()[0] / 'result.json')
        self.assertEqual([hit['name'] for hit in result['hits']['canon']], ['Small.sumTwo', 'Small.sumSucc'])

    def test_the_last_object_of_an_answer_that_corrects_itself_is_the_answer(self):
        self.script([{'answer': answer(hits=[{'name': 'Small.sumZero', 'why': 'Zero.'}])
                      + '\n\nOn reflection that element is about no terms. Corrected:\n\n```json\n'
                      + answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}]) + '\n```\nThat is all.'}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual((code, len(self.calls())), (0, 1), text)
        text = self.whole(text)
        self.assertIn('Hits in the canon (1)', text)
        self.assertIn('- Small.sumTwo · ', text)
        self.assertNotIn('Small.sumZero', text)
        # An object of another form after the answer does not hide it, and a text without the form is no answer.
        parse = search.hits_of('canon')
        self.assertEqual([hit['name'] for hit in parse('{"hits": [{"name": "A"}]} and a note: {"checked": true}')], ['A'])
        self.assertIsNone(parse('{"note": "nothing in the form"} {broken'))
        self.assertEqual(search.opened_of(2)('{"answers": [{"purpose": 1, "open": ["A"]}]} I left one out. '
                                            '{"answers": [{"purpose": 1, "open": ["A"]}, {"purpose": 2, "open": []}]}'),
                         {'1': ['A'], '2': []})

    def test_a_pending_publication_does_not_imply_a_verdict_on_every_claim(self):
        candidate = self.unpublished()
        # The review of swithreview has ended with the decision to publish: its session waits for the publication.
        engine = Runner(self.instance, self.skill)
        job = next(job for job in engine.state['jobs'].values() if job['role'] == 'review' and job['status'] == 'running')
        job['session'] = 'sreviewer'
        engine.state['sessions']['sreviewer'] = {'id': 'sreviewer', 'role': 'review', 'job': job['id'], 'status': 'publishing'}
        engine.save()
        self.script([{'system': '<unpublished session="swithreview"', 'answer': answer(unpublished=[
                         {'session': 'swithreview', 'where': 'Part 2 of the report', 'why': 'It bounds the sum.'}])},
                     {'system': '<unpublished session="swithpeer"', 'answer': answer(unpublished=[
                         {'session': 'swithpeer', 'where': 'Part 2', 'why': 'The same inequality, earlier.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request('An inequality cut by distances.'))
        self.assertEqual(code, 0, text)
        sessions = self.instance / 'sessions'
        # Each of the two sections says what is known of its work above its hits.
        self.assertIn(f'''Hits in unpublished work (1)

These reports and proposals can help you coordinate. Check the current work and the published canon before relying on a result.

- session swithpeer · attempt · with a peer
  report {sessions / 'swithpeer' / 'output' / 'report.md'}
  where: Part 2
  why: The same inequality, earlier.

Hits in work with a candidate awaiting publication (1)

The reviewer selected the candidate for publication. The producer’s report may include claims the candidate leaves out. Review can withhold acceptance of a proof or decline a replacement. A conflict can delay publication of part or all of the change. Check what entered the canon with `log --full` and the current verdict with `view <element>`.

- session swithreview · attempt · candidate awaiting publication
  report {sessions / 'swithreview' / 'output' / 'report.md'} · candidate {candidate}
  where: Part 2 of the report
  why: It bounds the sum.

Read:
- Current index (all modules) — 6 of 6 elements in 5 of 5 modules
- approach entries for 0 elements in scope
- unpublished work from 2 sources. Each producer or submission folder counts once if all its parts were read.
''', self.whole(text))
        self.assertIn('  hits: 0 in the canon, 0 among the approaches tried, 2 in unpublished work\n', text)
        # The light session is told the stage, and what it is told of the work says what that stage means.
        given = next(call['system'] for call in self.calls() if '<unpublished session="swithreview"' in call['system'])
        self.assertIn('<unpublished session="swithreview" role="attempt" stage="accepted" source="report">', given)
        self.assertIn('If the stage is "accepted", the reviewer has selected the candidate for publication.', given)
        self.assertIn('That decision alone tells you neither which claims will enter the canon nor which '
                      'proofs the reviewer accepted.', given)
        self.assertIn('In "where", identify the report and its heading or passage, or the candidate record and '
                      'its declaration name. If both mention a result, distinguish what each says.', given)
        # Only the section with hits gets a warning about how to interpret them.
        self.script([{'system': '<unpublished session="swithreview"', 'answer': answer(unpublished=[
            {'session': 'swithreview', 'where': 'Part 2', 'why': 'It bounds the sum.'}])}])
        text = self.whole(self.command(self.searcher(), '--file', self.request('Another request.', 'other.md'))[1])
        self.assertIn('Hits in unpublished work (0)\n\nHits in work with a candidate awaiting publication (1)\n', text)
        self.assertNotIn(search.NOT_JUDGED, text)
        self.script([])
        text = self.whole(self.command(self.searcher(), '--file', self.request('A third request.', 'third.md'))[1])
        self.assertIn('Hits in unpublished work (0)\n\nRead:', text)
        self.assertNotIn('candidate awaiting publication', text)

    def test_a_search_given_while_a_publication_is_put_in_place_reads_the_canon_as_that_publication_leaves_it(self):
        arguments = (self.searcher(), '--file', self.request())
        real, asked = search.replay, []

        def behind(instance, index=None):
            """The research as a replay gives it while the index of the latest publication is not in place."""
            asked.append(instance)
            model = real(instance, index)
            return {**model, 'sequence': model['sequence'] - 1} if len(asked) <= self.calls_behind else model

        waits = patch.object(search, 'INDEX_POLL_SECONDS', 0.05)
        # The index of a recorded publication is not in place and no runner of the instance lives to put it there:
        # nothing is read, nothing is kept as the answer, and the command says so at its first look.
        self.calls_behind = 10 ** 6
        with waits, patch.object(search, 'replay', side_effect=behind):
            code, text = self.command(*arguments)
        self.assertEqual(code, 1, text)
        self.assertRegex(json.loads(text)['error'], r'^the search ended with an error: '
                                                     r'publication 1 is recorded, but the canon still reads as revision 0\. '
                                                     r'No runner is available to finish publication\. Retry after '
                                                     r'the operator has checked the instance and publication has finished\.$')
        self.assertEqual(self.calls(), [])
        folder, = (path for path in self.folders())
        self.assertFalse((folder / 'parts.json').exists())
        # A runner lives, here the process of the test: the search waits for the index however long that takes, and
        # reads the canon of the publication its key counts. The clock of search.py moves on an hour at every look
        # (Leaping), so a wait that ended after a number of seconds would end at its first look.
        write_json(self.instance / 'runner' / 'process.json', {'process': process_identity(os.getpid())})
        asked.clear()
        self.calls_behind = 2
        with waits, patch.object(search, 'time', Leaping()), patch.object(search, 'replay', side_effect=behind):
            code, text = self.command(*arguments)
        self.assertEqual((code, len(asked), len(self.calls())), (0, 3, 1), text)
        self.assertTrue(text.startswith('Search of the canon · revision 1 · '), text)
        self.assertEqual(read_json(folder / 'parts.json')['revision'], 1)

    def test_a_search_given_after_a_change_is_in_the_canon_and_before_its_publication_ends_reads_it_with_the_canon(self):
        import runner as runner_module
        folder = self.candidate(modules={'Small/Sums/Five.lean': module_text(theorem('sumFive', ': oddSum 5 = 25'))},
                                records={'Small/sumFive.md': record_text('The first five odd numbers sum to twenty-five.')})
        self.script([{'system': '### Module Small.Sums.Five', 'answer': answer(hits=[
            {'name': 'Small.sumFive', 'why': 'It is the sum asked for.'}])}])
        arguments = (self.searcher(), '--file', self.request('What do the first five odd numbers add up to?'))
        real, given = runner_module.render, []

        def rendering(*args, **kwargs):
            """The runner renders the views after it has put the change into the canon and marked the publication
            as installed, and before the save that ends the publication. A session gives its command then."""
            state = read_json(self.instance / 'runner' / 'state.json')
            review = state['sessions'][state['publication']['session']]
            given.append((state['publication'].get('installed'), review['status'],
                          [pipeline['stage'] for pipeline in state['pipelines'].values()], self.command(*arguments)))
            return real(*args, **kwargs)

        with patch('runner.render', side_effect=rendering):
            self.publish(folder)
        (installed, status, stages, (code, text)), = given
        # The pipeline is still at its review and the review session still waits for the publication.
        self.assertEqual((installed, status, stages[-1], code), (True, 'publishing', 'review', 0), text)
        # The elements of the change are hits in the canon, and its work is no unpublished work: no light
        # session was given it, and no section says that it waits to be published.
        printed = text
        text = self.whole(printed)
        self.assertIn('Hits in the canon (1)\n', text)
        self.assertIn('- Small.sumFive · theorem · ', text)
        self.assertIn('Hits in unpublished work (0)\n\nRead:\n'
                      '- Current index (all modules) — 7 of 7 elements in 6 of 6 modules\n'
                      '- approach entries for 0 elements in scope\n'
                      '- unpublished work from 0 sources. '
                      'Each producer or submission folder counts once if all its parts were read.\n', text)
        self.assertNotIn('candidate awaiting publication', text)
        self.assertFalse(any('<unpublished session=' in call['system'] for call in self.calls()))
        # The answer is final: the same command after the publication has ended is given the same text.
        self.assertEqual(self.command(*arguments), (0, printed))

    def test_a_search_given_once_a_publication_is_installed_reads_the_canon_it_leaves(self):
        # Small.sumTwo is settled: its proof is accepted and names no statement. A later change brings an approach
        # that was tried on it. Once the runner has marked that publication as installed it writes nothing more
        # into the canon, its history included: it renders the views, commits and ends the publication. A search
        # given in that time, with the history or without, is answered with the canon the publication leaves, and
        # the approach stands among the approaches tried, read like those of a statement that is not settled.
        import runner as runner_module
        proved = self.candidate(
            replace={'Small.sumTwo': theorem('sumTwo', ': oddSum 2 = 4', proof='-- one and three\n  sorry')},
            records={'Small/sumTwo.md': record_text('The first two odd numbers sum to four.', weight='unit',
                                                    proof='The first two odd numbers are $1$ and $3$, and $1 + 3 = 4$.')})
        self.publish(proved)
        sum_two = replay(self.instance)['elements']['Small.sumTwo']
        self.assertEqual((sum_two['standing'], sum_two['settled']), ('accepted', True))
        tried = self.candidate(approaches={'Small/sumTwo/pairing.md': (
            '---\ntitle: Pairing the odd numbers\nsessions: searly\n---\n## Idea\n\n'
            'Pair the first odd number with the last.\n\n## Where it stops\n\nThe pairing is not carried out.\n')})
        self.script([{'system': '<approaches element="Small.sumTwo"', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'A pairing was tried on it.'}])}])
        plain = (self.searcher(), '--file', self.request('Was a pairing of the odd numbers tried?'))
        history = (*plain, '--history')
        real, given = runner_module.render, []

        def rendering(*args, **kwargs):
            """The runner has marked the publication as installed and renders the views. A session gives its
            commands then: the search of the history and the same search without it."""
            if not given:
                state = read_json(self.instance / 'runner' / 'state.json')
                given.append((state['publication'].get('installed'), self.command(*history), self.command(*plain)))
            return real(*args, **kwargs)

        with patch('runner.render', side_effect=rendering):
            self.publish(tried)
        (installed, with_history, without), = given
        self.assertTrue(installed)
        for code, text in (with_history, without):
            with self.subTest(text=text[:200]):
                self.assertEqual(code, 0, text)
                self.assertTrue(text.startswith('Search of the canon · revision 3 · '), text)
                text = self.whole(text)
                self.assertIn('- approach entries for 1 element in scope\n', text)
                self.assertIn('- approach pairing on Small.sumTwo: Pairing the odd numbers\n', text)
                self.assertIn('  why: A pairing was tried on it.\n', text)
        self.assertIn("- earlier versions of elements (add --history to include them)\n",
                      self.whole(without[1]))
        self.assertIn('- the history of ', self.whole(with_history[1]))

    def test_a_search_given_while_a_publication_without_lean_is_put_in_place_reads_nothing_until_it_is_in_place(self):
        from runner import main as runner_main
        source = self.root / 'described'
        path = canon_index.description_file(source, 'folder', 'Small.Sums')
        path.parent.mkdir(parents=True)
        path.write_text('The small cases, described anew at this publication.\n', encoding='utf-8')
        with patch('builtins.print'):
            self.assertEqual(runner_main(['describe', str(self.instance), '--folder', str(source), '--reason', 'R.', '--revision', '1']), 0)
        arguments = (self.searcher(), '--file', self.request())
        real, during = Runner.write_descriptions, []

        def writing(engine, summary):
            """The event of the publication is written and the texts are in the canon; their summary, from which
            every reader takes them, is not. A session gives its command then, and no runner process lives here
            to put the publication in place."""
            self.assertEqual(len(list((self.instance / 'knowledge' / 'events').glob('*.json'))), 2)
            # The process that does the work prints what ended it; here that process is the test's own.
            with patch('traceback.print_exc'):
                during.append(self.command(*arguments))
            return real(engine, summary)

        with patch.object(Runner, 'write_descriptions', autospec=True, side_effect=writing):
            Runner(self.instance, self.skill).ingest_inputs()
        (code, text), = during
        # Nothing was read and nothing kept: the canon was neither the one before the publication nor the one after.
        self.assertEqual((code, json.loads(text)['error']), (1, (
            'the search ended with an error: publication is incomplete and no runner is available to finish it. '
            'Retry after the operator has checked the instance and publication has finished.')))
        self.assertEqual(self.calls(), [])
        folder, = (path for path in self.folders())
        self.assertFalse((folder / 'parts.json').exists())
        # The same command after the publication reads the canon as the publication left it.
        self.assertIsNone(read_json(self.instance / 'runner' / 'state.json')['publication'])
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertTrue(text.startswith('Search of the canon · revision 2 · '), text)
        self.assertIn('## Folder Small.Sums\nThe small cases, described anew at this publication.\n', self.calls()[-1]['system'])

    def test_a_question_merge_started_during_the_cut_prevents_saving_the_old_revision(self):
        self.questions('qops', [{'id': 'op-scale', 'statement': 'What sets the scale?',
                                 'grounds': 'Several lines of work stop there.'}])
        account = Canon(self.instance).questions / 'op-scale.md'
        account.parent.mkdir(exist_ok=True)
        account.write_text('The last term sets the scale.', encoding='utf-8')
        state_path = self.instance / 'runner/state.json'
        original = search.question_units

        def moving(instance, model):
            state = read_json(state_path)
            state['publication'] = {'stage': 'commit', 'event': {'id': 'omerge', 'kind': 'organization',
                                                                  'sequence': model['sequence'] + 1}}
            write_json(state_path, state)
            account.replace(self.root / 'merged.md')
            return original(instance, model)

        with patch.object(search, 'question_units', side_effect=moving), patch.object(search, 'runner_at_work',
                                                                                       return_value=False):
            code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 1, text)
        self.assertIn('publication is incomplete', json.loads(text)['error'])
        self.assertFalse((self.folders()[0] / 'parts.json').exists())
        self.assertEqual(self.calls(), [])

    def test_a_candidate_that_is_still_being_built_keeps_no_search_waiting(self):
        # The build stage precedes the commit stage, when question accounts can move.
        engine = Runner(self.instance, self.skill)
        engine.state['publication'] = {'event': {'id': 'cbuilding', 'kind': 'change', 'sequence': 2}, 'job': None,
                                       'session': None, 'stage': 'build'}
        engine.save()
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertTrue(text.startswith('Search of the canon · revision 1 · '), text)

    def test_each_kind_of_part_asks_for_a_sentence_with_its_qualifications_and_for_no_kind_of_match(self):
        for kind in ('canon', 'unpublished', 'history', 'questions', 'approaches'):
            with self.subTest(kind=kind):
                asked = search.ASKED[kind]
                # Every reader is told what its sentence has to say, differences from what is needed included.
                self.assertIn(search.WHY, asked)
                if kind != 'approaches':
                    self.assertIn(search.MATCHES, asked)
                form, = (line for line in asked.splitlines() if line.startswith('{"'))
                self.assertIn('"why": "<', form)
                for word in ('match', 'direct', 'related'):
                    self.assertNotIn(word, form)
                # The form is JSON as it stands: each placeholder is the text of a string.
                json.loads(form)
        # The approaches have a form of their own, which names each approach by its element and its key.
        form, = (line for line in search.ASKED['approaches'].splitlines() if line.startswith('{"'))
        self.assertIn('"approach": "<the key of the approach', form)
        for text in (search.READER, search.REQUEST_SAID, *search.GIVEN.values(), *search.ASKED.values()):
            self.assertNotIn('"direct"', text)
            self.assertNotIn('"related"', text)
        # What a light session is given holds what is asked of its part.
        self.command(self.searcher(), '--file', self.request())
        call, = self.calls()
        self.assertIn(search.ASKED['canon'], call['system'])

    def test_a_light_session_whose_cli_reported_no_cost_is_priced_where_the_instance_stores_a_price(self):
        import tempfile
        request = {'kind': 'search', 'key': 'k', 'caller': 'ssearcher', 'model': SECOND, 'effort': 'low',
                   'instance': str(self.instance)}
        used = {'tokens': {'input_tokens': 50, 'cached_input_tokens': 10, 'output_tokens': 4}, 'cost_usd': None,
                'seconds': 1}
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            search.record(home, request, usage=used)
            path = self.instance / 'settings.json'
            write_json(path, {**read_json(path), 'prices': {
                SECOND: {'input': 8, 'cached_input': 0.4, 'cache_write': 10, 'output': 40}}})
            search.record(home, request, usage=used)
            without, priced = (line['cost_usd'] for line in appended_objects(home / 'ledger.jsonl'))
        self.assertIsNone(without)
        # 40 tokens at 8, 10 cached at 0.4 and 4 of output at 40 dollars per million.
        self.assertAlmostEqual(priced, 0.000484, places=12)

    def test_the_ledger_has_a_line_for_each_light_session_and_one_for_the_run_and_none_for_an_answer_given_again(self):
        self.small_parts()
        arguments = (self.searcher(), '--file', self.request())
        self.assertEqual(self.command(*arguments)[0], 0)
        lines = self.ledger()
        folder, = (path for path in self.folders())
        said = {'kind': 'search', 'key': folder.name, 'session': 'ssearcher', 'model': 'claude/sonnet', 'effort': 'low'}
        for line in lines:
            self.assertLess(abs(line.pop('at') - time.time()), 60)
        # Each of the four light sessions has its line, with what it used and the searches it answered: here the
        # search alone (search.read_joint).
        self.assertEqual(lines[:4], [{**said, 'light_sessions': 1, 'cost_usd': 0.0125, 'seconds': 1.2, 'tokens': {
            'inputTokens': 3, 'outputTokens': 40, 'cacheReadInputTokens': 1000, 'cacheCreationInputTokens': 200},
            'for': [folder.name]}] * 4)
        # The run that ended the search has one more, which says what was read and adds no use.
        self.assertEqual(lines[4:], [{
            **said, 'light_sessions': 0, 'tokens': {}, 'cost_usd': 0, 'seconds': 0,
            'read': {'revision': replay(self.instance)['sequence'], 'folders': None, 'elements': 6, 'modules': 5,
                     'unpublished_sessions': 0, 'history_elements': 0, 'approach_elements': 0, 'parts': 4,
                     'parts_not_read': 0, 'questions': 1}}])
        # The same command again is given the same answer; nothing is read, so nothing is added.
        first = self.command(*arguments)
        self.assertEqual((first[0], len(self.calls())), (0, 4))
        self.assertEqual(len(self.ledger()), 5)
        # Added up, the lines are one search of four light sessions. Their tokens are kept under the provider of
        # the model they ran on, whose kinds they are.
        usage = search_usage(self.instance)
        self.assertEqual((round(usage.pop('cost_usd'), 6), round(usage.pop('seconds'), 6)), (0.05, 4.8))
        self.assertEqual(usage, {
            'searches': 1, 'descent_tests': 0, 'light_sessions': 4, 'without_cost': 0, 'tokens': {'claude': {
                'inputTokens': 12, 'outputTokens': 160, 'cacheReadInputTokens': 4000, 'cacheCreationInputTokens': 800}}})

    def test_the_light_sessions_of_a_process_that_was_ended_are_in_the_ledger_and_the_next_run_adds_only_its_own(self):
        self.small_parts()
        self.configure(search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 1})
        arguments = (self.searcher(), '--file', self.request())
        real, runs = light.run_turns, []

        def ended(*args, **kwargs):
            """The first two light sessions run; the process is ended while it starts the third."""
            runs.append(args)
            if len(runs) > 2:
                raise KeyboardInterrupt('the process that does the work is ended')
            return real(*args, **kwargs)

        with patch.object(light, 'run_turns', side_effect=ended), self.assertRaises(KeyboardInterrupt):
            self.command(*arguments)
        folder, = (path for path in self.folders())
        self.assertFalse((folder / 'result.json').exists())
        self.assertEqual(len(list(folder.glob('parts/*/outcome.json'))), 2)
        # The two light sessions that ended are counted, though the work has no result and no closing line.
        self.assertEqual([(line['light_sessions'], 'read' in line) for line in self.ledger()], [(1, False)] * 2)
        # The same command again: the two parts that were not read are read, and only they are added.
        code, text = self.command(*arguments)
        self.assertEqual((code, len(self.calls())), (0, 4), text)
        self.assertIn('Read:\n- Current index (all modules) — 6 of 6 elements in 5 of 5 modules\n', self.whole(text))
        lines = self.ledger()
        self.assertEqual([(line['light_sessions'], 'read' in line) for line in lines], [(1, False)] * 4 + [(0, True)])
        self.assertEqual({line['key'] for line in lines}, {folder.name})
        usage = search_usage(self.instance)
        self.assertEqual((usage['searches'], usage['light_sessions'], round(usage['cost_usd'], 6)), (1, 4, 0.05))

    def test_a_ledger_line_cut_inside_a_character_is_left_out_and_the_lines_appended_after_it_are_counted(self):
        self.assertEqual(self.command(self.searcher(), '--file', self.request())[0], 0)
        ledger = self.home / 'ledger.jsonl'
        whole = ledger.read_bytes()
        self.assertEqual(len(whole.splitlines()), 2)  # one light session, and the run that ended the search
        # The machine goes down inside the write of a line: the line ends inside a character of two bytes and
        # has no line end. Read as text, the file is no UTF-8.
        cut = '{"at": 3.0, "kind": "search", "key": "s-é'.encode('utf-8')[:-1]
        ledger.write_bytes(whole + cut)
        with self.assertRaises(UnicodeDecodeError):
            ledger.read_text(encoding='utf-8')
        usage = search_usage(self.instance)
        self.assertEqual((usage['searches'], usage['light_sessions']), (1, 1))
        # The next search appends its lines. The first of them begins a line of its own and is counted: it
        # is the line of the light session, and the line that closes the run carries no use.
        self.assertEqual(self.command(self.searcher(), '--file', self.request('Another request.', 'other.md'))[0], 0)
        self.assertTrue(ledger.read_bytes().startswith(whole + cut + b'\n{"at": '))
        usage = search_usage(self.instance)
        self.assertEqual((usage['searches'], usage['light_sessions'], round(usage['cost_usd'], 6)), (2, 2, 0.025))

    def test_a_search_narrowed_to_a_folder_reads_that_folder_and_the_unpublished_work_and_says_what_it_left_out(self):
        self.unpublished()
        self.script([{'system': '<unpublished session="swithpeer"', 'answer': answer(unpublished=[
            {'session': 'swithpeer', 'where': 'Part 2', 'why': 'The same inequality, at work.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request(), '--folder', 'Small.Sums')
        self.assertEqual(code, 0, text)
        canon, = (call['system'] for call in self.calls() if '<unpublished session="' not in call['system'])
        self.assertIn('- Small.sumZero · ', canon)
        # The whole canon is one part, and the search reads that part, Small.Steps in it (build_parts).
        self.assertIn('- Small.sumSucc · ', canon)
        # The work of the two sessions is read, each in a part of its own, as in a search of the whole canon: only
        # the canon is narrowed.
        # The instructions name the form of the line too; the part's own line is the last.
        self.assertEqual(sorted(call['system'].split('<unpublished session="')[-1].split('"')[0]
                                for call in self.calls() if '<unpublished session="' in call['system']),
                         ['swithpeer', 'swithreview'])
        self.assertEqual(len(self.calls()), 3)
        self.assertIn('1 in unpublished work', text)
        text = self.whole(text)
        self.assertIn('Hits in unpublished work (1)\n', text)
        self.assertIn('- session swithpeer · attempt · with a peer\n', text)
        self.assertIn('Read:\n- Current index (--folder Small.Sums) — 3 of 3 elements in 2 of 2 modules\n'
                      '- approach entries for 0 elements in scope\n'
                      '- unpublished work from 2 sources. '
                      'Each producer or submission folder counts once if all its parts were read.\nNot read:\n'
                      '- question accounts (--folder)\n'
                      '- earlier versions of elements (add --history to include them)\n', text)
        self.assertEqual(read_json(self.folders()[0] / 'result.json')['read']['unpublished_sessions'], 2)
        code, text = self.command(self.searcher(), '--file', self.request(), '--folder', 'Small.Nowhere')
        self.assertEqual((code, json.loads(text)), (1, {'error': 'no folder or module of the canon has the name Small.Nowhere'}))

    def test_an_unpublished_hit_names_its_session_and_says_that_no_review_judged_it(self):
        candidate = self.unpublished()
        # The work of each session is a part of its own. The reader of one names a session that was not given
        # and the session of the other part; only the session whose work it read counts.
        self.script([{'system': '<unpublished session="swithreview"', 'answer': answer(unpublished=[
            {'session': 'swithreview', 'where': 'Part 2 of the report', 'why': 'It bounds the sum by distances.'},
            {'session': 'sinvented', 'where': 'somewhere', 'why': 'No such session was given.'},
            {'session': 'swithpeer', 'where': 'Part 9', 'why': 'Its work stood in another part.'}])},
                     {'system': '<unpublished session="swithpeer"', 'answer': answer(unpublished=[
                         {'session': 'swithpeer', 'where': 'Part 2', 'why': 'The same inequality, earlier.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request('An inequality cut by distances.'))
        self.assertEqual(code, 0, text)
        sessions = self.instance / 'sessions'
        # The work of swithpeer is the earlier part, and its reader's first hit stands first, as the first of
        # swithreview's part does: the first hit of every part comes before the second of any.
        text = self.whole(text)
        self.assertIn(f'''Hits in unpublished work (2)

These reports and proposals can help you coordinate. Check the current work and the published canon before relying on a result.

- session swithpeer · attempt · with a peer
  report {sessions / 'swithpeer' / 'output' / 'report.md'}
  where: Part 2
  why: The same inequality, earlier.

- session swithreview · attempt · candidate under review
  report {sessions / 'swithreview' / 'output' / 'report.md'} · candidate {candidate}
  where: Part 2 of the report
  why: It bounds the sum by distances.

Read:
- Current index (all modules) — 6 of 6 elements in 5 of 5 modules
- approach entries for 0 elements in scope
- unpublished work from 2 sources. Each producer or submission folder counts once if all its parts were read.
''', text)
        self.assertNotIn('sinvented', text)
        self.assertNotIn('Part 9', text)
        self.assertEqual(len(self.calls()), 3)

    def test_the_history_is_read_when_asked_for_and_a_hit_is_an_element_whose_texts_were_read(self):
        self.replaced_record()
        self.script([{'system': '<history', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'why': 'Its earlier record worded the value differently.'},
            {'name': 'Small.sumZero', 'why': 'An element of the canon, but none of its texts was given.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request(), '--history')
        self.assertEqual(code, 0, text)
        self.assertIn('  hits: 0 in the canon, 0 among the approaches tried, 0 in unpublished work, 1 in the history\n',
                      text)
        text = self.whole(text)
        self.assertIn('Hits in the history of the canon (1)\n\n- Small.sumTwo · ', text)
        self.assertIn('  its history: view Small.sumTwo --part history\n'
                      '  why: Its earlier record worded the value differently.\n', text)
        self.assertIn('- the history of 1 element\nNot read:\n- the account of the whole problem (use `question q0`)\n\nA search can miss', text)
        self.assertNotIn('add --history to include them', text)

    def test_an_element_whose_replaced_texts_stand_in_two_parts_is_counted_once_and_not_when_one_part_was_not_read(self):
        self.small_parts()
        # Two texts of one element, each shorter than a part and the two together longer: two parts of the
        # history, and both hold texts of Small.sumTwo.
        history = self.instance / 'canon' / 'history' / 'Small' / 'sumTwo'
        history.mkdir(parents=True)
        for number in (2, 3):
            (history / f'00000{number}-record.md').write_text(
                ''.join(f'+Line {line} of the wording that publication {number} replaced.\n' for line in range(1, 9)),
                encoding='utf-8')
        self.script([{'system': 'file="000002-record.md"', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'why': 'Revision 2 gives the argument.'}])},
                     {'system': 'file="000003-record.md"', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'why': 'Revision 3 identifies a missing assumption.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request(), '--history')
        self.assertEqual(code, 0, text)
        text = self.whole(text)
        self.assertIn('Hits in the history of the canon (1)', text)
        self.assertIn('Revision 2 gives the argument.', text)
        self.assertIn('Revision 3 identifies a missing assumption.', text)
        folder, = (path for path in self.folders())
        self.assertEqual([part['elements'] for part in read_json(folder / 'parts.json')['parts'] if part['kind'] == 'history'],
                         [['Small.sumTwo'], ['Small.sumTwo']])
        # Both parts were read: the element is counted once, in the answer and in the ledger.
        self.assertIn('- unpublished work from 0 sources. '
                      'Each producer or submission folder counts once if all its parts were read.\n'
                      '- the history of 1 element\nNot read:\n- the account of the whole problem (use `question q0`)\n\nA search can miss',
                      text)
        self.assertEqual(self.ledger()[-1]['read']['history_elements'], 1)
        # One of the two parts is not read: the element is named under "Not read" and is not counted as read.
        self.script([{'system': 'file="000003-record.md"', 'exit': 3}])
        code, text = self.command(self.searcher(), '--file', self.request('Another request.', 'other.md'), '--history')
        self.assertEqual(code, 0, text)
        self.assertIn('Incomplete: the search lacks a full set of answers for 1 of 6 parts', text)
        text = self.whole(text)
        # The CLI of each try ended at the turn without a result (light.run_turns). The part is named by where the
        # elements whose history it holds are filed.
        self.assertRegex(text, r'- the history of 0 elements\nNot read:\n- the history of 1 element, filed in '
                               r'Small\.Sums \(1 of its 2 modules: Small\.Sums\.Low\): the Claude CLI exited with code 3 '
                               r'before answering this request\. See [^\n]+\n')
        closing = self.ledger()[-1]['read']
        self.assertEqual((closing['history_elements'], closing['parts_not_read']), (0, 1))

    def test_a_part_whose_light_session_failed_is_named_under_not_read_and_read_by_the_next_command(self):
        self.small_parts()
        self.script([{'system': '### Module Small.Sums.Low', 'exit': 3},
                     {'system': '### Module Small.Sums.High', 'answer': 'I found nothing of use.', 'times': 1},
                     {'system': '### Module Small.Sums.High', 'answer': answer(hits=[{'name': 'Small.sumThree', 'why': 'Nine.'}])}])
        arguments = (self.searcher(), '--file', self.request())
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        # The list says at its head that the search is incomplete, and where the parts not read are named.
        self.assertIn('Incomplete: the search lacks a full set of answers for 1 of 4 parts. See "Not read" in each answer '
                      'for the gaps and reasons. Repeat the original request to retry. If the provider refused a '
                      'request, wait until it accepts calls again.', text)
        text = self.whole(text)
        # The answer that was not in the form asked for was asked for once more, in the same run, and then read.
        self.assertIn('Hits in the canon (1)\n\n- Small.sumThree · ', text)
        self.assertIn('Incomplete: the search lacks a full set of answers for 1 of 4 parts. See "Not read" below '
                      'for the gaps and reasons. Repeat the original request to retry. If the provider refused a '
                      'request, wait until it accepts calls again.', text)
        self.assertIn('Read:\n- Current index (all modules) — 4 of 6 elements in 4 of 5 modules\n', text)
        folder, = (path for path in self.folders())
        failed = folder / 'parts' / '04'
        self.assertEqual(list(read_json(folder / 'parts.json')['parts'][3]['modules']), ['Small.Sums.Low'])
        self.assertRegex(text, r'Not read:\n- Small\.Sums \(1 of its 2 modules: Small\.Sums\.Low\) \(2 elements in 1 '
                               r'module\): the Claude CLI exited with code 3 before answering this request\. '
                               r'See [^\n]+\n')
        self.assertTrue((failed / 'run-2' / 'cli.stdout.jsonl').is_file())  # the second try, kept with what it wrote
        self.assertEqual(len(self.calls()), 4 + 1 + 1)  # the dead part and the malformed answer were each tried once more
        self.assertFalse(read_json(failed.parents[1] / 'result.json')['complete'])
        # The same command again: the part that was not read is read, and no other.
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        code, text = self.command(*arguments)
        self.assertEqual((code, len(self.calls())), (0, 7), text)
        self.assertNotIn('Incomplete', text)
        answer_ = self.whole(text)
        self.assertNotIn('Incomplete', answer_)
        self.assertIn('Hits in the canon (2)', answer_)
        self.assertIn('Read:\n- Current index (all modules) — 6 of 6 elements in 5 of 5 modules\n', answer_)
        # Complete now: a third command is given the same answer and reads nothing.
        self.assertEqual((self.command(*arguments)[1], len(self.calls())), (text, 7))
        # Seven light sessions, each with its line, and the two runs of the one search, each with the line that
        # says what had been read by then.
        lines = self.ledger()
        self.assertEqual([line['light_sessions'] for line in lines], [1] * 6 + [0] + [1] + [0])
        self.assertEqual([line['read']['parts_not_read'] for line in lines if 'read' in line], [1, 0])
        self.assertEqual((search_usage(self.instance)['searches'], search_usage(self.instance)['light_sessions']), (1, 7))

    def test_a_part_that_was_read_keeps_no_copy_of_its_text_and_one_that_was_not_keeps_it_for_the_next_command(self):
        self.small_parts()
        self.script([{'system': '### Module Small.Steps.Next', 'exit': 3}])
        arguments = (self.searcher(), '--file', self.request())
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertIn('Incomplete: the search lacks a full set of answers for 1 of 4 parts', text)
        folder, = (path for path in self.folders())
        # Of the four parts only the one that was not read still has the file with its text.
        self.assertEqual([path.is_file() for path in sorted(folder.glob('parts/*/outcome.json'))], [True] * 4)
        kept, = folder.glob('parts/*/system.txt')
        self.assertEqual(kept, folder / 'parts' / '02' / 'system.txt')
        system = kept.read_text(encoding='utf-8')
        # It begins with the definition its statement uses, which another part holds, and then its folder.
        self.assertIn(f'\nBEGIN PART\n\n{search.DEFINITIONS_ELSEWHERE}\n\n- Small.oddSum · ', system)
        self.assertIn('\n\n## Folder Small.Steps\n', system)
        self.assertEqual([call['system'] for call in self.calls()].count(system), search.LIGHT_TRIES)
        # What each part held is still told by parts.json. The folders of the light sessions are kept as the
        # text is: the part that was not read has one for each try, with what the CLI wrote, and no other has any.
        self.assertEqual([list(part['modules']) for part in read_json(folder / 'parts.json')['parts']],
                         [['Small.Defs', 'Small.Root'], ['Small.Steps.Next'], ['Small.Sums.High'], ['Small.Sums.Low']])
        self.assertEqual(sorted(path.relative_to(folder).as_posix() for path in folder.glob('parts/*/run-*')),
                         [f'parts/02/run-{number}' for number in range(1, search.LIGHT_TRIES + 1)])
        self.assertTrue((folder / 'parts' / '02' / 'run-1' / 'cli.stdout.jsonl').is_file())
        # The same command again has that part read from the file that was kept, the same text, and no other
        # part; then that file goes as well, and no file of the search holds the text of a part.
        self.script([{'answer': answer(hits=[{'name': 'Small.sumSucc', 'why': 'The step.'}])}])
        code, text = self.command(*arguments)
        self.assertEqual((code, len(self.calls())), (0, 3 + search.LIGHT_TRIES + 1), text)
        self.assertEqual(self.calls()[-1]['system'], system)
        self.assertNotIn('Incomplete', text)
        self.assertIn('Hits in the canon (1)\n\n- Small.sumSucc · ', self.whole(text))
        self.assertEqual(list(folder.glob('parts/*/system.txt')), [])
        self.assertEqual(list(folder.glob('parts/*/run-*')), [])  # the folders of its light sessions went with it
        for path in folder.rglob('*'):
            if path.is_file():
                self.assertNotIn(b'BEGIN PART', path.read_bytes(), path)

    def test_after_a_publication_in_one_folder_the_light_sessions_are_given_the_other_parts_unchanged(self):
        self.small_parts()
        arguments = (self.searcher(), '--file', self.request())
        code, first = self.command(*arguments)
        self.assertEqual(code, 0, first)
        before = [call['system'] for call in self.calls()]
        self.assertEqual(len(before), 4)
        self.publish(self.candidate(
            modules={'Small/Steps/Back.lean': module_text(theorem('sumOne', ': oddSum 1 = 1'))},
            records={'Small/sumOne.md': record_text('The first odd number is one.')}))
        # The first answer was printed, so after a publication the same request is a new search of the canon as
        # it now stands (search.search_folder).
        code, second = self.command(*arguments)
        self.assertEqual(code, 0, second)
        # The canon has another revision and one element more, and the answer says so.
        self.assertNotEqual(first.splitlines()[0].split(' · ')[1], second.splitlines()[0].split(' · ')[1])
        self.assertIn('Read:\n- Current index (all modules) — 7 of 7 elements in 6 of 6 modules\n', self.whole(second))
        after = [call['system'] for call in self.calls()[4:]]
        # The system prompt is what the provider keeps in its cache. For every part without the folder that was
        # published to, it is, character for character, the one of the search before; so nothing in it tells
        # of the revision, of the day or of the size of the canon.
        elsewhere = [system for system in after if '## Folder Small.Steps\n' not in system]
        self.assertEqual(sorted(elsewhere), sorted(system for system in before if '## Folder Small.Steps\n' not in system))
        self.assertEqual(len(elsewhere), 3)
        changed = [system for system in after if '## Folder Small.Steps\n' in system]
        self.assertTrue(changed and all(system not in before for system in changed))
        self.assertEqual(sum(system.count('### Module Small.Steps.Back\n') for system in changed), 1)

    def second_reader(self, turn, code=0):
        """Give the search its second reader for the rest of the test, with `turn` as what every call of it
        returns (light.codex_turn): the mock, whose calls the test counts."""
        named = patch.object(search, 'SEARCH_FALLBACK', SECOND)
        named.start()
        self.addCleanup(named.stop)
        asked = patch.object(light, 'codex_turn', return_value=(
            [turn], {'tokens': {'input_tokens': 50}, 'cost_usd': None, 'seconds': 1}, code))
        self.addCleanup(asked.stop)
        return asked.start()

    def test_a_question_that_the_first_reader_left_unread_for_another_reason_goes_to_the_second_reader_as_well(self):
        # A safeguard of the model stops every light session of the first reader, in each of its tries.
        self.script([{'refuse': 'model_refusal'}])
        second = self.second_reader({'text': NOTHING, 'refused': None, 'error': None})
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertNotIn('Incomplete:', text)
        self.assertIn(f'fallback {SECOND} at {search.SEARCH_FALLBACK_EFFORT} effort', text)
        self.assertEqual(len(self.calls()), search.LIGHT_TRIES)
        self.assertEqual(second.call_count, 1)
        folder, = self.folders()
        self.assertTrue(read_json(folder / 'parts' / '01' / 'outcome.json').get('fallback'))

    def test_an_array_without_a_usable_identifier_needs_another_reading(self):
        self.script([{'answer': answer(hits=['Small.sumTwo'])}])
        second = self.second_reader({'text': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}]),
                                     'refused': None, 'error': None})
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertEqual((len(self.calls()), second.call_count), (search.LIGHT_TRIES, 1))
        self.assertIn('why: Four.', self.whole(text))
        self.assertIsNone(search.hits_of('approaches')(answer(hits=[{'name': 'Small.sumTwo'}])))
        self.assertIsNone(search.hits_of('unpublished')(answer(unpublished=[{'session': '  '}])))
        self.assertEqual(search.hits_of('canon')(answer(hits=[])), [])

    def test_a_part_that_neither_reader_read_is_not_read_and_its_reason_names_both(self):
        self.script([{'refuse': 'model_refusal'}])
        second = self.second_reader({'text': None, 'refused': None, 'error': 'the Codex CLI ended with exit code 1'}, 1)
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertEqual(second.call_count, search.LIGHT_TRIES)
        self.assertIn('Incomplete: the search lacks a full set of answers for the only part.', text)
        self.assertNotIn('fallback', text.splitlines()[0])
        self.assertIn(f': a model safeguard stopped the reader — second reader ({SECOND}) also failed: '
                      'the Codex CLI ended with exit code 1\n', self.whole(text))
        folder, = self.folders()
        outcome = read_json(folder / 'parts' / '01' / 'outcome.json')
        self.assertEqual((outcome['ok'], outcome.get('unavailable'), outcome.get('fallback')), (False, 'model_refusal', None))
        # Of the two questions of another search the second reader reads the one. The part is not read all the same,
        # so the answer holds nothing that the second reader gave, and its first line does not name that reader.
        second.side_effect = lambda folder, system, text, *rest: ([
            {'text': NOTHING, 'refused': None, 'error': None} if 'two odd numbers' in text else
            {'text': None, 'refused': None, 'error': 'the Codex CLI ended with exit code 1'}],
            {'tokens': {}, 'cost_usd': None, 'seconds': 1}, 0)
        code, text = self.command(self.searcher(), '--file', self.request(),
                                  '--file', self.request('Another request.', 'other.md'))
        self.assertEqual(code, 0, text)
        self.assertIn('Incomplete: the search lacks a full set of answers for the only part.', text)
        self.assertNotIn('fallback', text.splitlines()[0])

    def test_search_uses_the_second_reader_for_parts_refused_at_the_claude_limit(self):
        self.small_parts()
        self.configure(search={'model': 'claude/sonnet', 'effort': 'medium', 'parallel': 1})
        self.script([{'refuse': 'usage_limit'}])
        fallback = self.second_reader({'text': NOTHING, 'refused': None, 'error': None})
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertNotIn('Incomplete:', text)
        self.assertIn(f'fallback {SECOND} at {search.SEARCH_FALLBACK_EFFORT} effort', text)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual([call.args[3:6] for call in fallback.call_args_list],
                         [(NO_CODEX, SECOND, search.SEARCH_FALLBACK_EFFORT)] * 4)
        ledger = [json.loads(line) for line in (self.home / 'ledger.jsonl').read_text().splitlines()]
        self.assertEqual(sum(row['tokens'].get('input_tokens', 0) for row in ledger
                             if row['model'] == SECOND), 200)

    def test_limits_on_both_providers_leave_the_parts_unread(self):
        self.small_parts()
        self.configure(search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 1})
        self.script([{'refuse': 'usage_limit'}])
        denied = {'text': None, 'refused': {'reason': 'usage_limit', 'until': time.time() + 90}, 'error': None}
        fallback = self.second_reader(denied, 1)
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(fallback.call_count, 1)
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.calls()), 1)
        self.assertIn('Incomplete: the search lacks a full set of answers for 4 of 4 parts', text)
        text = self.whole(text)
        self.assertIn('Hits in the canon (0)', text)
        self.assertIn('Read:\n- Current index (all modules) — 0 of 6 elements in 0 of 5 modules\n', text)
        self.assertRegex(text, r'Not read:\n- module Small\.Defs; module Small\.Root \(2 elements in 2 modules\): the provider '
                               r'refused this reader \(usage_limit\)\. Estimated retry time: (\d{4}-\d\d-\d\d \d\d:\d\d) '
                               r'— second reader \(' + re.escape(SECOND) + r'\) also failed: the provider refused '
                               r'this reader \(usage_limit\)\. Estimated retry time: [^\n]*\n'
                               r'- Small\.Steps \(1 element in 1 module\): not started: the provider refused '
                               r'another reader for this request \(usage_limit\)\. Estimated retry time: \1 '
                               r'— second reader \(' + re.escape(SECOND) + r'\) also failed: not started: [^\n]*\n'
                               # The parts after it were not read for the same reason, which is not given again.
                               r'- Small\.Sums \(1 of its 2 modules: Small\.Sums\.High\) \(1 element in 1 module\): the '
                               r'same reason as the line above\n'
                               r'- Small\.Sums \(1 of its 2 modules: Small\.Sums\.Low\) \(2 elements in 1 module\): the '
                               r'same reason as the line above\n')

    def test_external_search_reuse_is_local_to_the_instance(self):
        out, other = self.root / 'kept', self.root / 'other'
        shutil.copytree(self.instance, other, ignore=shutil.ignore_patterns('.git', 'lean', 'sessions'))
        # Keep the canonical sources. Only the broker workspace is dispensable.
        shutil.copytree(self.instance / 'canon/lean', other / 'canon/lean')
        (other / 'sessions').mkdir()
        results = []
        for instance in (self.instance, other, self.instance, other):
            code, text = self.command(instance, '--file', self.request(), '--out', out)
            self.assertEqual(code, 0, text)
            answer = next(line for line in text.splitlines() if line.startswith('- Question '))
            folder = Path(answer.rsplit(': ', 1)[1]).parent.parent
            self.assertEqual(read_json(folder / 'request.json')['instance'], str(instance.resolve()))
            results.append(folder)
        self.assertNotEqual(*results[:2])
        self.assertEqual(results[:2], results[2:])
        self.assertNotEqual(*(read_json(path / 'parts.json')['parts'][0]['sha'] for path in results[:2]))

    def test_the_operator_chooses_a_configuration_and_a_folder_and_a_session_does_not(self):
        out = self.root / 'kept'
        code, text = self.command(self.instance, '--file', self.request(), '--model', 'claude/opus', '--effort', 'medium',
                                  '--out', out)
        self.assertEqual(code, 0, text)
        self.assertIn('read by claude/opus at medium effort', text)
        argv = self.calls()[0]['argv']
        self.assertEqual((argv[argv.index('--model') + 1], argv[argv.index('--effort') + 1]), ('opus', 'medium'))
        self.assertFalse(self.home.exists())  # nothing was written in the instance
        # The folder of the search, the folder of the readings of its parts, the ledger and the lock under which
        # a line is appended to it, the slot of its light session and the turn of its process.
        self.assertEqual(sorted(path.name[:2] for path in out.iterdir()), ['jo', 'le', 'le', 's-', 'sl', 'tu'])
        self.assertEqual({json.loads(row)['session'] for row in (out / 'ledger.jsonl').read_text(encoding='utf-8').splitlines()},
                         {'operator'})
        for option in (('--model', 'claude/opus'), ('--effort', 'high'), ('--out', out)):
            code, text = self.command(self.searcher(), '--file', self.request(), *option)
            self.assertEqual(code, 1)
            self.assertIn('Only the operator can use --model, --effort or --out. Give the instance folder for these options.',
                          json.loads(text)['error'])
        for arguments, said in (((self.instance, '--file', self.request(), '--model', 'codex/gpt'), 'claude/<model>'),
                                ((self.instance, '--file', self.request(), '--effort', 'huge'), 'effort'),
                                ((self.searcher(),), '--file'),
                                ((self.searcher(), '--file', self.request('  \n', 'empty.md')), 'is empty'),
                                ((self.root, '--file', self.request()), 'not a session folder')):
            code, text = self.command(*arguments)
            self.assertEqual(code, 1, text)
            self.assertIn(said, json.loads(text)['error'])


    def test_the_command_waits_for_its_answer_however_long_the_search_takes(self):
        # The clock of search.py moves on an hour at every look (Leaping), so a wait that ends at a deadline, as
        # the command's once did after 50 seconds, would end at once. The work runs while the command waits, and
        # its light session is held until the test lets it go.
        go = self.scenario_folder / 'go-1'
        self.addCleanup(go.touch)
        self.script([{'hold': go.name, 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        started = []
        with patch.object(search, 'start', side_effect=lambda folder: started.append(Working(folder)) or started[-1]), \
                patch.object(search, 'time', Leaping()):
            finished = self.background(self.searcher(), '--file', self.request('Request 1.', 'request-1.md'))
            self.until(lambda: len(self.calls()) == 1)
            time.sleep(1)  # the command looks for its answer every WAIT_POLL_SECONDS meanwhile
            self.assertTrue(finished.thread.is_alive(), 'the command stopped waiting')
            go.touch()
            code, text = finished()
            started[0].thread.join(WORK_SECONDS)
        self.assertEqual(code, 0, text)
        self.assertTrue(text.startswith('Search of the canon · revision 1 · '), text)
        self.assertIn('Hits in the canon (1)', self.whole(text))

    def test_a_command_whose_work_has_no_process_says_so_and_waits_no_longer(self):
        # A process holds the lock of the work and ends without a result: the command waits while that process
        # lives, and says so when it has ended.
        lived = []

        def dying(folder):
            held = threading.Event()

            def run():
                with InstanceLock(folder / 'worker.lock', holder='search'):
                    held.set()
                    time.sleep(1.5)
                lived.append(time.monotonic())

            threading.Thread(target=run, daemon=True).start()
            held.wait(30)
            return Ended()

        began = time.monotonic()
        with patch.object(search, 'start', side_effect=dying):
            code, text = self.background(self.searcher(), '--file', self.request('Another request.', 'other.md'))(60)
        self.assertEqual(code, 1, text)
        self.assertIn('worker stopped before returning a result', json.loads(text)['error'])
        self.assertGreaterEqual(time.monotonic() - began, 1.4)
        self.assertEqual(len(lived), 1)
        self.assertEqual(self.calls(), [])

    def test_a_result_written_between_the_two_looks_of_a_command_is_given_and_the_work_is_not_started_again(self):
        arguments = (self.searcher(), '--file', self.request())
        folder = self.interrupted(*arguments)
        request = read_json(folder / 'request.json')
        real, looks = search.working, []

        def finishing(path):
            """The process that does the work writes its result and ends after the command has looked for a
            result and before it looks whether a process is at work."""
            looks.append(path)
            if len(looks) == 1:
                search.work(path)
            return real(path)

        with patch.object(search, 'working', side_effect=finishing), \
                patch.object(search, 'start', side_effect=AssertionError('the work was started again')):
            result = search.submit(folder, request)
        self.assertTrue(result['complete'])
        self.assertEqual(len(self.calls()), 1)
        self.assertTrue((folder / 'delivered').exists())

    def test_several_request_files_are_one_search_that_answers_each_question_by_itself(self):
        one = self.request('Where is the sum of two odd numbers?', 'one.md')
        two = self.request('Where is the sum of three odd numbers?', 'two.md')
        # Each turn is given one question.
        self.script([{'request': 'two odd numbers', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'why': 'Four.'}])},
                     {'request': 'three odd numbers', 'answer': answer(hits=[
                         {'name': 'Small.sumThree', 'why': 'Nine.'},
                         {'name': 'Small.sumTwo', 'why': 'Two terms, beside three.'}])}])
        code, text = self.command(self.searcher(), '--file', one, '--file', two)
        self.assertEqual(code, 0, text)
        # One light session read the part for both questions, each in a turn of its own and in their order.
        calls = self.calls()
        self.assertEqual([(call['pid'], call['turn']) for call in calls], [(calls[0]['pid'], 1), (calls[0]['pid'], 2)])
        for call, question in zip(calls, ('Where is the sum of two odd numbers?', 'Where is the sum of three odd numbers?')):
            self.assertIn(f'BEGIN REQUEST\n{question}\nEND REQUEST\n', call['request'])
        # Each question has an answer file of its own, in the order of the files, and the list names each file with
        # its question's request file and its hits.
        folder, = self.folders()
        self.assertEqual(text.split(search.READ_WHOLE + '\n\n')[1], f'''- Question 1 of 2, in {one.resolve()}: {folder / 'answers' / '1.txt'}
  hits: 1 in the canon, 0 among the approaches tried, 0 in unpublished work
- Question 2 of 2, in {two.resolve()}: {folder / 'answers' / '2.txt'}
  hits: 2 in the canon, 0 among the approaches tried, 0 in unpublished work
''')
        # Each answer stands by itself: it says which question it answers, and what was read and what was not.
        first, second = self.answers(text)
        self.assertEqual(first.splitlines()[1], f'Question 1 of 2, in {one.resolve()}: Where is the sum of two odd numbers?')
        self.assertEqual(second.splitlines()[1],
                         f'Question 2 of 2, in {two.resolve()}: Where is the sum of three odd numbers?')
        self.assertIn('Hits in the canon (1)\n', first)
        self.assertIn('- Small.sumTwo · ', first)
        self.assertNotIn('Small.sumThree', first)
        self.assertIn('Hits in the canon (2)\n', second)
        self.assertIn('- Small.sumThree · ', second)
        self.assertIn('  why: Two terms, beside three.\n', second)
        for answer_ in (first, second):
            self.assertEqual((answer_.count('Hits in the canon ('), answer_.count('Hits in unpublished work ('),
                              answer_.count('\nRead:\n')), (1, 1, 1))
            self.assertLess(answer_.index('Hits in the canon'), answer_.index('\nRead:\n'))
            self.assertTrue(answer_.endswith(search.CAN_MISS + '\n'))
        self.assertEqual(first.split('\nRead:\n')[1], second.split('\nRead:\n')[1])
        asked = read_json(folder / 'request.json')
        self.assertEqual((asked['file'], asked['files'], asked['text']),
                         (str(one.resolve()), [str(one.resolve()), str(two.resolve())],
                          ['Where is the sum of two odd numbers?', 'Where is the sum of three odd numbers?']))
        result = read_json(folder / 'result.json')
        self.assertEqual([(hit['question'], hit['name']) for hit in result['hits']['canon']],
                         [(1, 'Small.sumTwo'), (2, 'Small.sumThree'), (2, 'Small.sumTwo')])
        self.assertEqual(result['answers'], [str(folder / 'answers' / '1.txt'), str(folder / 'answers' / '2.txt')])
        self.assertEqual(result['read']['questions'], 2)

        # The `text` of a request of one file is the text itself, and the key is made of it; two files are
        # another search.
        def key(text):
            return search.key_of('s', {'text': text, 'folders': [], 'history': False, 'model': 'claude/sonnet',
                                       'effort': 'low', 'own': None,
                                       'allowed_axioms': sorted(load_settings(self.instance)['lean']['allowed_axioms'])})

        self.assertEqual(folder.name, key(asked['text']) + '-r1')
        code, single = self.command(self.searcher(), '--file', one)
        self.assertEqual(code, 0, single)
        alone = self.home / (key('Where is the sum of two odd numbers?') + '-r1')
        self.assertEqual(self.folders(), sorted([folder, alone]))
        self.assertEqual(read_json(alone / 'request.json')['text'], 'Where is the sum of two odd numbers?')
        self.assertNotIn('Question 1 of', single)
        self.assertIn(f'- Question in {one.resolve()}: ', single)
        # Each file holds one question, and the error names the file that does not.
        code, text = self.command(self.searcher(), '--file', one, '--file', self.request(' \n', 'empty.md'))
        self.assertEqual(code, 1, text)
        self.assertIn('empty.md is empty', json.loads(text)['error'])
        # A file that is not there is refused under the path that was read, with the folder from which a
        # relative path is taken.
        absent = self.root / 'absent.md'
        code, text = self.command(self.searcher(), '--file', one, '--file', absent)
        self.assertEqual((code, json.loads(text)), (1, {'error': (
            f'No request file found at {absent.resolve()}. Relative paths start in the shell’s current directory.')}))
        code, text = self.command(self.searcher(), '--file', self.request('x' * (search.REQUEST_CHARS + 1), 'long.md'),
                                  '--file', one)
        self.assertEqual(code, 1, text)
        self.assertIn('Put separate questions into separate files and give --file once for each', json.loads(text)['error'])

    def test_questions_the_window_of_a_light_session_has_no_room_for_are_asked_in_further_sessions(self):
        questions = ['Where is the sum of two odd numbers worked out?', 'Where is the sum of three odd numbers worked out?',
                     'Where is the sum of no odd numbers worked out?']
        files = [self.request(text, f'q{number}.md') for number, text in enumerate(questions, 1)]
        self.script([{'request': 'two odd', 'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Two.'}])},
                     {'request': 'three odd', 'answer': answer(hits=[{'name': 'Small.sumThree', 'why': 'Three.'}])},
                     {'request': 'no odd', 'answer': answer(hits=[{'name': 'Small.sumZero', 'why': 'None.'}])}])
        arguments = [argument for path in files for argument in ('--file', path)]
        # A window of one token: a session is given its first request whatever its size, and has no room for a second.
        with patch.object(light, 'WINDOW_TOKENS', 1):
            code, text = self.command(self.searcher(), *arguments)
        self.assertEqual(code, 0, text)
        calls = self.calls()
        self.assertEqual([call['turn'] for call in calls], [1, 1, 1])
        self.assertEqual(len({call['pid'] for call in calls}), 3)  # three light sessions
        for call, question in zip(calls, questions):
            self.assertIn(f'BEGIN REQUEST\n{question}\nEND REQUEST\n', call['request'])
        self.assertEqual(len({call['system'] for call in calls}), 1)
        self.assertNotIn('Incomplete', text)
        folder, = self.folders()
        result = read_json(folder / 'result.json')
        self.assertEqual([(hit['question'], hit['name']) for hit in result['hits']['canon']],
                         [(1, 'Small.sumTwo'), (2, 'Small.sumThree'), (3, 'Small.sumZero')])
        # A request that a session had no room for counts as no try: each was asked once, and each session has its
        # line in the ledger.
        self.assertEqual([line['light_sessions'] for line in self.ledger()], [1, 1, 1, 0])
        # With the window as it is, one session answers the three, each in a turn of its own.
        code, text = self.command(self.searcher(), *arguments, '--folder', 'Small.Sums')
        self.assertEqual(code, 0, text)
        later = self.calls()[3:]
        self.assertEqual([(call['pid'], call['turn']) for call in later], [(later[0]['pid'], turn) for turn in (1, 2, 3)])


class JointTests(SearchCase):
    """A part whose text is the same for several searches at work is read once for all their questions
    (search.read_search_parts, read_joint)."""

    def setUp(self):
        super().setUp()
        # Two searches at once: each holds a turn while it reads the research, and the test holds every slot
        # until both wait for their part (side_by_side).
        self.configure(search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 4})

    def asking(self, *files):
        """The folder of the search whose request files are these."""
        folder, = (path for path in self.folders() if (path / 'request.json').is_file()
                   and read_json(path / 'request.json')['files'] == [str(Path(file).resolve()) for file in files])
        return folder

    def test_two_searches_of_three_questions_that_wait_for_the_same_part_are_answered_by_one_light_session(self):
        # Each question has a hit of its own, which the stand-in gives in the turn that asks it.
        hit_of = {'Where is the sum defined?': 'Small.oddSum', 'What lies below the root?': 'Small.root',
                  'What do no odd numbers add up to?': 'Small.sumZero', 'What do two odd numbers add up to?': 'Small.sumTwo',
                  'What do three odd numbers add up to?': 'Small.sumThree', 'How does one more odd number change it?':
                  'Small.sumSucc'}
        self.script([{'request': f'\n{question}\n', 'answer': answer(hits=[
            {'name': name, 'why': 'For: ' + question}])} for question, name in hit_of.items()])
        questions = list(hit_of)
        first_files = [self.request(text, f'a{number}.md') for number, text in enumerate(questions[:3], 1)]
        second_files = [self.request(text, f'b{number}.md') for number, text in enumerate(questions[3:], 1)]
        order = []

        def ready(entries):
            order.extend(question for path in entries for question in read_json(path)['questions'])

        first, second = self.side_by_side((self.searcher(), *(argument for path in first_files for argument in ('--file', path))),
                                          (self.searcher(), *(argument for path in second_files for argument in ('--file', path))),
                                          ready)
        (code, first_text), (code_second, second_text) = first(), second()
        self.assertEqual((code, code_second), (0, 0), first_text + second_text)
        # One light session, which was asked the six questions, each in a turn of its own with the one request
        # it answers, in the order of the waiting searches and of their files.
        calls = self.calls()
        self.assertEqual([(call['pid'], call['turn']) for call in calls], [(calls[0]['pid'], turn) for turn in range(1, 7)])
        self.assertEqual(sorted(order), sorted(questions))
        for call, question in zip(calls, order):
            self.assertIn(f'BEGIN REQUEST\n{question}\nEND REQUEST\n', call['request'])
        # Each search is given the hits of its own questions, numbered as its own files are, and none of the other's.
        for files, text, own in ((first_files, first_text, questions[:3]), (second_files, second_text, questions[3:])):
            folder = self.asking(*files)
            result = read_json(folder / 'result.json')
            self.assertEqual([(hit['question'], hit['name']) for hit in result['hits']['canon']],
                             [(number, hit_of[question]) for number, question in enumerate(own, 1)])
            answers = self.answers(text)
            for number, (path, question, answer_) in enumerate(zip(files, own, answers), 1):
                self.assertIn(f'- Question {number} of 3, in {path.resolve()}: ', text)
                self.assertIn(f'Question {number} of 3, in {path.resolve()}: {question}\n', answer_)
                self.assertIn(f'For: {question}', answer_)
            for question in questions:
                if question not in own:
                    self.assertNotIn(f'For: {question}', ''.join(answers))
            outcome = read_json(folder / 'parts' / '01' / 'outcome.json')
            self.assertEqual(sorted(outcome), ['answer', 'ok', 'searches'])
            self.assertEqual((outcome['ok'], outcome['searches']), (True, 2))
            self.assertEqual([hit['question'] for hit in outcome['answer']], [1, 2, 3])
        # The light session stands once in the ledger, under the key of the search whose process read the part,
        # with the keys of both, and with what the whole conversation used: the use that its last turn reported
        # and the time of its six turns together. Each search has its line of what it read.
        first_folder, second_folder = self.asking(*first_files), self.asking(*second_files)
        lines = self.ledger()
        used, = (line for line in lines if line['light_sessions'])
        keys = sorted([first_folder.name, second_folder.name])
        self.assertEqual((used['key'], used['for']), (first_folder.name, keys))
        self.assertEqual((used['tokens'], round(used['cost_usd'], 6), used['seconds']), (
            {'inputTokens': 18, 'outputTokens': 240, 'cacheReadInputTokens': 6000, 'cacheCreationInputTokens': 1200},
            0.075, 7.2))
        self.assertEqual(sorted(line['key'] for line in lines if 'read' in line), keys)
        usage = search_usage(self.instance)
        self.assertEqual((usage['searches'], usage['light_sessions']), (2, 1))
        # Nothing waits for the part any more, and neither search keeps the text of its part or a light session's folder.
        self.assertEqual(self.entries(), [])
        self.assertEqual(list(self.home.glob('s-*/parts/*/system.txt')), [])
        self.assertEqual(list(self.home.glob('s-*/parts/*/run-*')), [])

    def test_an_entry_whose_search_has_died_has_its_outcome_has_no_folder_or_asks_nothing_is_dropped_unread(self):
        self.assertEqual(self.command(self.searcher(), '--file', self.request())[0], 0)
        folder, = self.folders()
        box = self.home / 'joint' / read_json(folder / 'parts.json')['parts'][0]['sha']
        # A search whose process died while it waited for the part: no process holds the lock of its folder.
        dead = self.home / 's-dead-r1'
        (dead / 'parts' / '01').mkdir(parents=True)
        write_json(box / 's-dead-r1-01.json', {'folder': str(dead), 'part': 1,
                                               'questions': ['A question that nobody waits for.']})
        # A search whose process is at work and whose outcome is written already.
        done = self.home / 's-done-r1'
        (done / 'parts' / '01').mkdir(parents=True)
        write_json(done / 'parts' / '01' / 'outcome.json', {'ok': True, 'answer': []})
        written = (done / 'parts' / '01' / 'outcome.json').read_bytes()
        write_json(box / 's-done-r1-01.json', {'folder': str(done), 'part': 1,
                                               'questions': ['A question answered already.']})
        # A search whose folder is no longer there, and one whose process is at work and which asks nothing.
        gone = self.home / 's-gone-r1'
        write_json(box / 's-gone-r1-01.json', {'folder': str(gone), 'part': 1,
                                               'questions': ['A question of a search that was removed.']})
        empty = self.home / 's-empty-r1'
        (empty / 'parts' / '01').mkdir(parents=True)
        write_json(box / 's-empty-r1-01.json', {'folder': str(empty), 'part': 1, 'questions': []})
        with InstanceLock(done / 'worker.lock', holder='search'), InstanceLock(empty / 'worker.lock', holder='search'):
            code, text = self.command(self.searcher(), '--file', self.request('Another request.', 'other.md'))
        self.assertEqual(code, 0, text)
        call = self.calls()[-1]
        self.assertIn('BEGIN REQUEST\nAnother request.\nEND REQUEST\n', call['request'])
        for said in ('nobody waits', 'answered already', 'was removed'):
            self.assertFalse(any(said in call['request'] for call in self.calls()), said)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.entries(), [])
        self.assertFalse((dead / 'parts' / '01' / 'outcome.json').exists())
        self.assertEqual((done / 'parts' / '01' / 'outcome.json').read_bytes(), written)
        self.assertFalse(gone.exists())
        self.assertFalse((empty / 'parts' / '01' / 'outcome.json').exists())
        # The reading answered the search that read alone: no other search was counted as answered by it.
        other, = (path for path in self.folders() if (path / 'request.json').is_file()
                  and read_json(path / 'request.json')['text'] == 'Another request.')
        self.assertEqual(read_json(other / 'parts' / '01' / 'outcome.json')['searches'], 1)

    def test_a_question_whose_reading_was_cut_off_is_read_by_the_next_reader(self):
        # Every request a light session is given has a hit, so that each search's hit is there whichever reading
        # takes its question.
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        real, runs = light.run_turns, []

        def cut(*args, **kwargs):
            """The process that reads the part for both searches is ended when its light session has answered."""
            outcome = real(*args, **kwargs)
            runs.append(outcome)
            if len(runs) == 1:
                raise KeyboardInterrupt('the process that reads the part is ended')
            return outcome

        one, two = self.request('Request 1.', 'one.md'), self.request('Request 2.', 'two.md')
        with patch.object(light, 'run_turns', side_effect=cut):
            first, second = self.side_by_side((self.searcher(), '--file', one), (self.searcher(), '--file', two))
            with self.assertRaises(KeyboardInterrupt):
                first()
            code, text = second()
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        # The session of the reading that was cut off was asked both questions, one in each turn.
        cut_off, after = self.calls()[:2], self.calls()[2]
        self.assertEqual({call['pid'] for call in cut_off}, {cut_off[0]['pid']})
        self.assertEqual(sorted(call['request'].split('BEGIN REQUEST\n')[1].split('\n')[0] for call in cut_off),
                         ['Request 1.', 'Request 2.'])
        # The question of the search that waited stayed when the reading was cut off, and the next reading read it.
        self.assertNotEqual(after['pid'], cut_off[0]['pid'])
        self.assertIn('\nRequest 2.\n', after['request'])
        self.assertTrue(read_json(self.asking(two) / 'parts' / '01' / 'outcome.json')['ok'])
        # The command of the search whose process was ended, given again, has its question read or finds it read.
        code, text = self.command(self.searcher(), '--file', one)
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        self.assertEqual(self.entries(), [])

    def test_a_failure_to_save_our_outcome_does_not_repeat_the_reading(self):
        attempts = []

        def save(path, value):
            if path.name == 'outcome.json':
                attempts.append(path)
                if len(attempts) > 1:
                    raise AssertionError('repeated the reading after a write error')
                raise PermissionError('cannot save reader outcome')
            write_json(path, value)

        arguments = (self.searcher(), '--file', self.request())
        with patch.object(search, 'write_json', side_effect=save), patch.object(search.traceback, 'print_exc'):
            code, text = self.command(*arguments)
        self.assertEqual(code, 1, text)
        self.assertIn('PermissionError: cannot save reader outcome', json.loads(text)['error'])
        self.assertEqual((len(attempts), len(self.calls())), (1, 1))
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertNotIn('Incomplete:', text)
        self.assertEqual(len(self.calls()), 2)

    def test_a_joint_reading_that_was_not_had_leaves_the_part_not_read_for_every_search_it_answered(self):
        self.script([{'exit': 3}])
        one, two = self.request('Request 1.', 'one.md'), self.request('Request 2.', 'two.md')
        first, second = self.side_by_side((self.searcher(), '--file', one), (self.searcher(), '--file', two))
        texts = [first(), second()]
        for code, text in texts:
            self.assertEqual(code, 0, text)
            self.assertIn('Incomplete: the search lacks a full set of answers for the only part.', text)
            self.assertIn('the Claude CLI exited with code 3 before answering this request', self.whole(text))
        # The CLI of each session ended at its first turn, so the question after it was not asked there and was
        # asked in the next session without counting as tried: each question was tried LIGHT_TRIES times, each in
        # a session of its own.
        calls = self.calls()
        self.assertEqual(len(calls), 2 * search.LIGHT_TRIES)
        self.assertEqual([call['turn'] for call in calls], [1] * len(calls))
        self.assertEqual(len({call['pid'] for call in calls}), len(calls))
        for asked in ('\nRequest 1.\n', '\nRequest 2.\n'):
            self.assertEqual(sum(asked in call['request'] for call in calls), search.LIGHT_TRIES)
        outcomes = [read_json(self.asking(path) / 'parts' / '01' / 'outcome.json') for path in (one, two)]
        self.assertEqual([outcome['ok'] for outcome in outcomes], [False, False])
        # Each names the folder of its own last try.
        for outcome in outcomes:
            self.assertTrue(outcome['reason'].startswith(
                'the Claude CLI exited with code 3 before answering this request. See '))
        # The next command of each search has its part read again.
        self.script([])
        code, text = self.command(self.searcher(), '--file', two)
        self.assertEqual(code, 0, text)
        self.assertNotIn('Incomplete', text)
        self.assertEqual(len(self.calls()), 2 * search.LIGHT_TRIES + 1)


class AnswerTests(SearchCase):
    """What a search reads besides the canon, and the answers it gives (search.render)."""

    def test_a_session_that_continues_a_task_is_read_in_the_report_before_it_until_it_writes_its_own(self):
        engine = Runner(self.instance, self.skill)
        folder = self.session(engine, 'scontinuing')
        earlier = self.instance / 'sessions' / 'searlier'
        (earlier / 'output').mkdir(parents=True)
        report = earlier / 'output' / 'report.md'
        report.write_text('# Report of searlier\n\n## Part 3\n\nThe class of halved families.\n', encoding='utf-8')
        engine.state['jobs'][engine.state['sessions']['scontinuing']['job']]['task']['continues'] = [str(earlier)]
        engine.save()
        self.assertFalse((folder / 'output' / 'report.md').exists())
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        given = [call['system'] for call in self.calls() if '<unpublished session="scontinuing"' in call['system']]
        self.assertEqual(len(given), 1)
        self.assertIn('stage="producing" source="report">\n# Report of searlier\n', given[0])
        corpus = read_json(self.folders()[0] / 'parts.json')
        self.assertEqual(corpus['unpublished']['scontinuing']['report'], str(report))
        # Once the session has written its own report, a search reads that one and the earlier one no longer.
        (folder / 'output' / 'report.md').write_text(
            '# Report of scontinuing\n\n## Part 4\n\nThe halved families, carried further.\n', encoding='utf-8')
        asked = len(self.calls())
        code, text = self.command(self.searcher(), '--file', self.request('Another request.', 'other.md'))
        self.assertEqual(code, 0, text)
        given = [call['system'] for call in self.calls()[asked:]
                 if '<unpublished session="scontinuing"' in call['system']]
        self.assertEqual(len(given), 1)
        self.assertIn('stage="producing" source="report">\n# Report of scontinuing\n', given[0])
        self.assertNotIn('Report of searlier', given[0])
        later, = (path for path in self.folders() if read_json(path / 'request.json')['text'] == 'Another request.')
        self.assertEqual(read_json(later / 'parts.json')['unpublished']['scontinuing']['report'],
                         str(self.instance / 'sessions' / 'scontinuing' / 'output' / 'report.md'))

    def test_a_task_whose_last_session_left_no_report_is_read_in_the_latest_report_of_the_task(self):
        # A session that was cut off before it carried the report over stands last in `continues` and has none
        # (Runner.finish); the search then reads the report of the session before it.
        engine = Runner(self.instance, self.skill)
        self.session(engine, 'scontinuing')
        earlier, cut = (self.instance / 'sessions' / name for name in ('searlier', 'scut'))
        (earlier / 'output').mkdir(parents=True)
        (cut / 'work').mkdir(parents=True)
        report = earlier / 'output' / 'report.md'
        report.write_text('# Report of searlier\n\n## Part 3\n\nThe class of halved families.\n', encoding='utf-8')
        task = engine.state['jobs'][engine.state['sessions']['scontinuing']['job']]['task']
        task['continues'] = [str(earlier), str(cut)]
        engine.save()
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        given = [call['system'] for call in self.calls() if '<unpublished session="scontinuing"' in call['system']]
        self.assertEqual(len(given), 1)
        self.assertIn('stage="producing" source="report">\n# Report of searlier\n', given[0])
        self.assertEqual(read_json(self.folders()[0] / 'parts.json')['unpublished']['scontinuing']['report'],
                         str(report))

    def test_work_with_a_peer_whose_last_session_left_no_report_is_read_in_the_latest_report_of_the_task(self):
        # What a producing session that the operator cancelled left goes to a peer (Runner.finish), also where the
        # session continued a task and had not carried the report over: its folder holds none, the pipeline is
        # at the stage `peer`, and the search reads the report of the session before it.
        engine = Runner(self.instance, self.skill)
        self.session(engine, 'scancelled')
        earlier = self.instance / 'sessions' / 'searlier'
        (earlier / 'output').mkdir(parents=True)
        report = earlier / 'output' / 'report.md'
        report.write_text('# Report of searlier\n\n## Part 3\n\nThe class of halved families.\n', encoding='utf-8')
        job = engine.state['jobs'][engine.state['sessions']['scancelled']['job']]
        job['task']['continues'] = [str(earlier)]
        engine.state['pipelines'][job['pipeline']]['stage'] = 'peer'
        engine.save()
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        given = [call['system'] for call in self.calls() if '<unpublished session="scancelled"' in call['system']]
        self.assertEqual(len(given), 1)
        self.assertIn('stage="peer" source="report">\n# Report of searlier\n', given[0])
        self.assertEqual(read_json(self.folders()[0] / 'parts.json')['unpublished']['scancelled']['report'],
                         str(report))

    def test_the_report_of_a_session_still_at_work_is_read_and_printed_as_still_being_produced(self):
        folder = self.session(Runner(self.instance, self.skill), 'sproducing')
        (folder / 'output' / 'report.md').write_text(
            '# Report of sproducing\n\n## Part 1\n\nThe same sum, bounded by pairs, as far as it goes.\n', encoding='utf-8')
        report = self.instance / 'sessions' / 'sproducing' / 'output' / 'report.md'
        self.script([{'system': '<unpublished session="sproducing"', 'answer': answer(unpublished=[
            {'session': 'sproducing', 'where': 'Part 1', 'why': 'It is at work on the same bound.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        # The light session is given the report as the session last wrote it, under the stage `producing`, and is
        # told what that stage means.
        given = next(call['system'] for call in self.calls() if '<unpublished session="sproducing"' in call['system'])
        self.assertIn('\n<unpublished session="sproducing" role="attempt" stage="producing" source="report">\n'
                      '# Report of sproducing\n', given)
        self.assertIn('The stages are investigation ("producing"), preparation of the candidate ("peer") '
                      'and independent review ("review").', given)
        text = self.whole(text)
        self.assertIn(f'''Hits in unpublished work (1)

{search.NOT_JUDGED}

- session sproducing · attempt · work in progress
  report {report}
  where: Part 1
  why: It is at work on the same bound.
''', text)
        self.assertIn('- unpublished work from 1 source. '
                      'Each producer or submission folder counts once if all its parts were read.\n', text)
        corpus = read_json(self.folders()[0] / 'parts.json')
        self.assertEqual(corpus['unpublished'], {'sproducing': {'role': 'attempt', 'stage': 'producing',
                                                                'report': str(report), 'candidate': None}})

    def test_work_and_approaches_that_were_not_read_and_a_session_without_a_report_stand_under_not_read(self):
        # A session at work with a report, one that has written none yet, and an approach tried on a statement.
        engine = Runner(self.instance, self.skill)
        folder = self.session(engine, 'sproducing')
        (folder / 'output' / 'report.md').write_text('# Report of sproducing\n\nThe same sum, bounded by pairs.\n',
                                                     encoding='utf-8')
        self.session(engine, 'sstarting')
        self.approach('Small.sumSucc', 'telescoping', 'A telescoping sum', 'Write each term as a difference of squares.',
                      'The squares are not yet defined.')
        # The CLI dies in the part that holds the report and in the part that holds the approaches.
        self.script([{'system': '<unpublished session="sproducing"', 'exit': 3},
                     {'system': '<approaches element="Small.sumSucc"', 'exit': 3}])
        with patch.object(search, 'LIGHT_TRIES', 1):
            code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertIn('Incomplete: the search lacks a full set of answers for 2 of 3 parts', text)
        text = self.whole(text)
        # Neither counts as read, each stands under "Not read" with what happened, and the session that has no
        # report yet stands there as well. The part of the approaches is named by where its statements are filed.
        died = r'the Claude CLI exited with code 3 before answering this request\. See [^\n]+\n'
        self.assertRegex(text, r'Read:\n- Current index \(all modules\) — 6 of 6 elements in 5 of 5 modules\n'
                               r'- approach entries for 0 elements in scope\n'
                               r'- unpublished work from 0 sources\. '
                               r'Each producer or submission folder counts once if all its parts were read\.\nNot read:\n'
                               r'- approach entries for 1 element, filed in Small\.Steps: ' + died
                               + r'- unpublished work from session sproducing: ' + died
                               + r'- unpublished work from session sstarting: no report\.md and no candidate records were found\n')

    def test_the_work_of_the_asking_sessions_own_pipeline_is_not_read_and_is_named_under_not_read(self):
        self.unpublished()
        # The peer of swithpeer's pipeline asks: the work of that pipeline is what it has before it.
        engine = Runner(self.instance, self.skill)
        job = engine.state['sessions']['swithpeer']['job']
        engine.state['sessions']['speer'] = session_record('speer', 'peer', job)
        engine.save()
        peer = self.reader('speer', role='peer')
        code, text = self.command(peer, '--file', self.request())
        self.assertEqual(code, 0, text)
        systems = [call['system'] for call in self.calls()]
        self.assertFalse(any('<unpublished session="swithpeer"' in system for system in systems))
        self.assertEqual(sum('<unpublished session="swithreview"' in system for system in systems), 1)
        self.assertIn('- unpublished work from 1 source. '
                      'Each producer or submission folder counts once if all its parts were read.\nNot read:\n'
                      '- work in your own pipeline (sessions/swithpeer)\n', self.whole(text))
        folder, = self.folders()
        corpus = read_json(folder / 'parts.json')
        self.assertEqual((sorted(corpus['unpublished']), corpus['own']), (['swithreview'], 'session swithpeer'))
        self.assertEqual(read_json(folder / 'request.json')['own'], engine.state['jobs'][job]['pipeline'])
        # The same request from a session outside that pipeline is another search, and it reads that work.
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.folders()), 2)
        self.assertEqual(sum('<unpublished session="swithpeer"' in call['system'] for call in self.calls()), 1)
        self.assertNotIn('in your own pipeline', self.whole(text))

    def test_what_a_producing_session_submitted_is_not_read_in_its_own_search_and_is_named_under_not_read(self):
        # A producing session gives part of its work to a peer while its task goes on (coordination.submit). The
        # work of the submission's pipeline is work that the session has before it, as its own report is.
        from coordination import submit
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'ssubmitter')
        (producer / 'output/report.md').write_text('# Report of ssubmitter\n\nThe task so far.\n', encoding='utf-8')
        part = producer / 'work/part'
        part.mkdir()
        (part / 'report.md').write_text('# Submitted\n\nAn inequality cut by distances, submitted.\n', encoding='utf-8')
        submit(producer, part)
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        folder, = [p['producer'] for p in engine.state['pipelines'].values() if p['role'] == 'submission']
        code, text = self.command(producer, '--file', self.request())
        self.assertEqual(code, 0, text)
        systems = [call['system'] for call in self.calls()]
        self.assertFalse(any(f'<unpublished session="{sid}"' in system for system in systems
                             for sid in ('ssubmitter', folder)))
        self.assertIn('- unpublished work from 0 sources. '
                      'Each producer or submission folder counts once if all its parts were read.\nNot read:\n'
                      '- work in your own pipeline (sessions/ssubmitter)\n'
                      f"- your task's submissions under sessions/: {folder}\n", self.whole(text))
        corpus = read_json(self.folders()[0] / 'parts.json')
        self.assertEqual((corpus['unpublished'], corpus['own'], corpus['own_submissions']),
                         ({}, 'session ssubmitter', [folder]))
        # Another session reads the submitted work, under the folder that holds it and the role `submission`.
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertEqual(sum(f'<unpublished session="{folder}" role="submission" stage="peer" source="report">'
                             in call['system'] for call in self.calls()), 1)
        self.assertNotIn('submitted to a peer', self.whole(text))

    def test_a_search_of_the_whole_canon_reads_the_accounts_of_the_questions_other_than_that_of_q0(self):
        self.questions('qops', [{'id': 'op-scale', 'statement': 'What sets the scale\nof the sum?',
                                 'grounds': 'Several lines of work stop there.'}])
        folder = self.instance / 'canon' / 'questions'
        folder.mkdir(exist_ok=True)
        (folder / 'op-scale.md').write_text('The last term sets the scale.\n\n## Review\n\nSound.\n', encoding='utf-8')
        (folder / 'q0.md').write_text('The problem as a whole.\n', encoding='utf-8')
        self.script([{'system': '<question id="op-scale"', 'answer': answer(hits=[
            {'name': 'op-scale', 'why': 'The account says what sets the scale.'},
            {'name': 'op-scale', 'why': 'Named a second time.'},
            {'name': 'q0', 'why': 'Its account was not in the part.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        given, = [call['system'] for call in self.calls() if '<question id="' in call['system'].split('BEGIN PART')[-1]]
        self.assertTrue(given.startswith(search.READER + search.GIVEN['questions']))
        self.assertIn('\n<question id="op-scale">\nWhat sets the scale of the sum?\n\nThe last term sets the scale.\n\n'
                      '## Review\n\nSound.\n</question>\n', given)
        self.assertNotIn('The problem as a whole.', given)
        self.assertIn('  hits: 0 in the canon, 0 among the approaches tried, 1 in question accounts, '
                      '0 in unpublished work\n', text)
        text = self.whole(text)
        self.assertIn('''Hits in question accounts (1)

- question op-scale: What sets the scale of the sum?
  read the account: question op-scale
  why: The account says what sets the scale.

Hits in unpublished work (0)
''', text)
        self.assertIn('\n- 1 question account\n', text)
        # A question is filed in no folder, so a search narrowed to folders reads no account.
        count = len(self.calls())
        code, text = self.command(self.searcher(), '--file', self.request(), '--folder', 'Small.Sums')
        self.assertEqual(code, 0, text)
        self.assertNotIn('in question accounts', text)
        text = self.whole(text)
        self.assertFalse(any('<question id="' in call['system'].split('BEGIN PART')[-1] for call in self.calls()[count:]))
        self.assertNotIn('Hits in question accounts', text)
        self.assertNotIn(' accounts for ', text)
        self.assertNotRegex(text, r'\b\d+ question accounts?\b')
        self.assertIn('- question accounts (--folder)\n', text)

    def test_the_approaches_tried_on_the_statements_are_read_and_a_hit_must_name_an_approach_of_its_part(self):
        # An idea of two paragraphs, longer than the few hundred characters an entry was once cut to, and a long
        # account of where it stops: the light session is given both whole, and the answer holds neither.
        idea = (' '.join(f'Pair the odd number {number} with its mirror.' for number in range(20)) + '\n\n'
                + ' '.join(f'Then fold pair {number} onto the middle.' for number in range(20)))
        stops = ' '.join(f'The pairing of step {number} is not carried out.' for number in range(12))
        self.approach('Small.sumTwo', 'pairing', 'Pairing the odd numbers', idea, stops)
        self.approach('Small.sumSucc', 'telescoping', 'A telescoping sum', 'Write each term as a difference of squares.',
                      'The squares are not yet defined.', established='Small.sumZero')
        # The section that the runner appends from a review's assessment is a section of the entry as well.
        telescoping = self.instance / 'canon' / 'approaches' / 'Small' / 'sumSucc' / 'telescoping.md'
        telescoping.write_text(telescoping.read_text(encoding='utf-8')
                               + '\n## Review\n\nThe review found the\ndifference of squares sound.\n',
                               encoding='utf-8', newline='\n')
        self.script([{'system': '<approaches element="Small.sumSucc"', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'approach': 'invented', 'why': 'No such approach.'},
            {'name': 'Small.sumZero', 'approach': 'pairing', 'why': 'Its approaches were not in the part.'},
            {'name': 'Small.sumTwo', 'why': 'It names no approach.'},
            {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'A pairing was tried on two terms.'},
            {'name': 'Small.sumSucc', 'approach': 'telescoping', 'why': 'A telescoping of the step.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        folder, = self.folders()
        self.assertEqual([{key: value for key, value in part.items() if key != 'sha'}
                          for part in read_json(folder / 'parts.json')['parts'][1:]],
                         [{'kind': 'approaches', 'elements': ['Small.sumSucc', 'Small.sumTwo'],
                           'entries': {'Small.sumSucc': ['telescoping'], 'Small.sumTwo': ['pairing']}}])
        # The light session is given each entry by its key and title, and then each of its sections whole, on one
        # line each, in the order of the entry.
        given = next(call['system'] for call in self.calls() if '<approaches element="Small.sumSucc"' in call['system'])
        self.assertTrue(given.startswith(search.READER + search.GIVEN['approaches']))
        self.assertIn(search.ASKED['approaches'], given)
        # The block begins with the statement the approaches were tried on, as Lean printed it.
        self.assertIn('\n<approaches element="Small.sumSucc" module="Small.Steps.Next">\n'
                      'Lean: Small.sumSucc (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1)\n'
                      '- telescoping: A telescoping sum\n'
                      '  Idea: Write each term as a difference of squares.\n'
                      '  Established: Small.sumZero\n'
                      '  Where it stops: The squares are not yet defined.\n'
                      '  Review: The review found the difference of squares sound.\n'
                      '</approaches>\n', given)
        self.assertIn('\n<approaches element="Small.sumTwo" module="Small.Sums.Low">\n'
                      'Lean: Small.sumTwo : oddSum 2 = 4\n'
                      '- pairing: Pairing the odd numbers\n'
                      f"  Idea: {canon_index.one_line(idea)}\n"
                      f'  Where it stops: {stops}\n'
                      '</approaches>\n', given)
        self.assertNotIn('…', given)
        # A hit names its entry and holds no text of it. It gives the key and the title, the statement, the number
        # of characters of the entry's file with the command that prints that one entry, and the reader's sentence.
        approaches = self.instance / 'canon' / 'approaches' / 'Small'
        pairing = len((approaches / 'sumTwo' / 'pairing.md').read_text(encoding='utf-8'))
        stepping = len(telescoping.read_text(encoding='utf-8'))
        whole = self.whole(text)
        self.assertIn(f'''Hits in approaches tried on statements of the canon (2)

- approach pairing on Small.sumTwo: Pairing the odd numbers
  {pairing} characters when read. Current entry: view Small.sumTwo --approach pairing
  why: A pairing was tried on two terms.

- approach telescoping on Small.sumSucc: A telescoping sum
  {stepping} characters when read. Current entry: view Small.sumSucc --approach telescoping
  why: A telescoping of the step.

Hits in unpublished work (0)

Read:
''', whole)
        # The answer holds no text of an entry.
        for kept in ('  where it stops:', 'is not carried out', 'The squares are not yet defined', 'mirror',
                     'difference of squares', '--part approaches', 'the statement is filed in'):
            self.assertNotIn(kept, whole)
        # The command a hit names prints the entry whole, where it stops among the rest.
        code, entry = self.command('view', self.searcher(), 'Small.sumTwo', '--approach', 'pairing', main=canon_tool_main)
        self.assertEqual(code, 0, entry)
        self.assertEqual(entry, '### Approach pairing\n\n' + (approaches / 'sumTwo' / 'pairing.md').read_text(encoding='utf-8')
                         + '\n')
        self.assertIn(f'## Idea\n\n{idea}\n\n## Where it stops\n\n{stops}\n', entry)
        # A hit under a key its element does not have, of an element whose approaches the part did not hold, or
        # without a key is no hit.
        for said in ('No such approach.', 'were not in the part', 'It names no approach.'):
            self.assertNotIn(said, whole)
        self.assertIn('- approach entries for 2 elements in scope\n', whole)
        self.assertIn('  hits: 0 in the canon, 2 among the approaches tried, 0 in unpublished work\n', text)
        result = read_json(folder / 'result.json')
        self.assertEqual([(hit['name'], hit['approach']) for hit in result['hits']['approaches']],
                         [('Small.sumTwo', 'pairing'), ('Small.sumSucc', 'telescoping')])
        self.assertEqual(result['read']['approach_elements'], 2)

    def test_a_hit_among_the_approaches_counts_only_where_its_entry_stood_in_the_part_that_named_it(self):
        self.small_parts()
        # Two entries of one statement, each shorter than a part and the two together longer. The second ends in
        # an assessment of review, so each is a block of its own, and the two stand in two parts.
        for key, verb in (('folding', 'Fold'), ('pairing', 'Pair')):
            self.approach('Small.sumTwo', key, f'The {key} way',
                          ' '.join(f'{verb} term {number} onto the middle.' for number in range(12)),
                          f'The {key} stops at the middle term.')
        pairing = self.instance / 'canon' / 'approaches' / 'Small' / 'sumTwo' / 'pairing.md'
        pairing.write_text(pairing.read_text(encoding='utf-8')
                           + '\n## Review\n\nChange c1 (revision 2): The middle term has no partner.\n',
                           encoding='utf-8', newline='\n')
        # The reader of the first part names the entry of the second, as a light session can that knows the key
        # from another entry. The reader of the second part, which holds the entry, names it with its own sentence.
        self.script([{'system': '- folding: The folding way', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'Named by its key and not read.'}])},
                     {'system': '- pairing: The pairing way', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'approach': 'pairing',
                          'why': 'It paired the terms.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        folder, = self.folders()
        self.assertEqual([part['entries'] for part in read_json(folder / 'parts.json')['parts']
                          if part['kind'] == 'approaches'],
                         [{'Small.sumTwo': ['folding']}, {'Small.sumTwo': ['pairing']}])
        # The hit is that of the reader whose part held the entry, with its sentence.
        text = self.whole(text)
        self.assertIn('Hits in approaches tried on statements of the canon (1)\n', text)
        self.assertIn('  why: It paired the terms.\n', text)
        self.assertNotIn('Named by its key', text)

    def test_a_group_too_large_for_one_part_keeps_each_key_with_its_entry(self):
        self.small_parts()
        for key in ('folding', 'pairing'):
            self.approach('Small.sumTwo', key, key.title(), 'Try this. ' * 50, 'No conclusion.')
        self.script([{'system': '- folding: Folding', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'Guessed.'}])},
            {'system': '- pairing: Pairing', 'answer': answer(hits=[
                {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'Read here.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        parts = read_json(self.folders()[0] / 'parts.json')['parts']
        self.assertEqual([part['entries'] for part in parts if part['kind'] == 'approaches'],
                         [{'Small.sumTwo': ['folding']}, {'Small.sumTwo': ['pairing']}])
        self.assertIn('why: Read here.', self.whole(text))
        self.assertNotIn('Guessed.', self.whole(text))

    def test_a_hit_remains_an_account_of_the_text_read_even_if_the_source_goes_away(self):
        from canon import Canon
        self.approach('Small.sumTwo', 'pairing', 'Pairing the odd numbers', 'Pair the first odd number with the last.',
                      'The pairing is not carried out.')
        self.script([{'system': '<approaches element="Small.sumTwo"', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'It tried the pairing.'}])}])
        real = search.read_search_parts

        def removed_meanwhile(folder, corpus, request):
            outcomes = real(folder, corpus, request)
            (Canon(self.instance).approaches / 'Small' / 'sumTwo' / 'pairing.md').unlink()
            return outcomes

        with patch.object(search, 'read_search_parts', side_effect=removed_meanwhile):
            code, text = self.command(self.searcher(), '--file', self.request('Has a pairing been tried?'))
        self.assertEqual(code, 0, text)
        self.assertIn('approach pairing on Small.sumTwo: Pairing the odd numbers', text + self.whole(text))

    def test_an_assessment_that_several_entries_of_a_statement_share_is_given_to_the_light_session_once(self):
        # Publication writes beneath each entry review's commentary on it (canon.apply_written), and one review can
        # write the same commentary on several entries. Two entries of Small.sumTwo end in the same assessment;
        # between them in the order of the keys stands an entry with an assessment of its own, and a fourth entry
        # has none.
        shared = 'Change c1 (revision 2): Both ways stop at\nthe middle term.'
        for key, review in (('folding', shared), ('halving', 'Change c2 (revision 3): The halves differ.'),
                            ('pairing', shared), ('summing', None)):
            self.approach('Small.sumTwo', key, f'The {key} way', f'Try {key}.', f'The {key} stops.')
            if review:
                path = self.instance / 'canon' / 'approaches' / 'Small' / 'sumTwo' / (key + '.md')
                path.write_text(path.read_text(encoding='utf-8') + f'\n## Review\n\n{review}\n', encoding='utf-8',
                                newline='\n')
        self.script([{'system': '<approaches element="Small.sumTwo"', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'It paired the terms.'},
            {'name': 'Small.sumTwo', 'approach': 'halving', 'why': 'It halved the sum.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        given = next(call['system'] for call in self.calls() if '<approaches element="Small.sumTwo"' in call['system'])
        opening = '\n<approaches element="Small.sumTwo" module="Small.Sums.Low">\nLean: Small.sumTwo : oddSum 2 = 4\n'

        def entry(key):
            return f'- {key}: The {key} way\n  Idea: Try {key}.\n  Where it stops: The {key} stops.\n'

        # The two entries stand in a block of their own without the assessment, and the last line of the block
        # gives it once. The entry with an assessment of its own keeps it as a section, and the entry without
        # one is given as it is; each of the two is a block as well.
        self.assertEqual(given.split('\nBEGIN PART\n')[1], (
            opening + entry('folding') + entry('pairing')
            + 'Review of every approach of this block: Change c1 (revision 2): Both ways stop at the middle term.\n'
            + '</approaches>\n'
            + opening + entry('halving') + '  Review: Change c2 (revision 3): The halves differ.\n</approaches>\n'
            + opening + entry('summing') + '</approaches>\n\nEND PART\n'))
        # The instructions name that last line by its words.
        self.assertIn('"Review of every approach of this block:"', search.GIVEN['approaches'])
        # A hit names an entry by its statement and its key, whichever block held it, and the statement is one
        # element in what the part holds and in what was read.
        folder, = self.folders()
        self.assertEqual([part['elements'] for part in read_json(folder / 'parts.json')['parts'][1:]],
                         [['Small.sumTwo']])
        result = read_json(folder / 'result.json')
        self.assertEqual([(hit['name'], hit['approach']) for hit in result['hits']['approaches']],
                         [('Small.sumTwo', 'pairing'), ('Small.sumTwo', 'halving')])
        self.assertIn('- approach entries for 1 element in scope\n', self.whole(text))

    def test_the_answer_to_each_question_names_an_entry_with_its_own_sentence_and_the_command_that_prints_it(self):
        self.approach('Small.sumTwo', 'pairing', 'Pairing the odd numbers', 'Pair the first odd number with the last.',
                      'The pairing is not carried out.')
        one = self.request('Has a pairing of the odd numbers been tried?', 'one.md')
        two = self.request('What would an induction on the number of terms meet?', 'two.md')
        hit = {'name': 'Small.sumTwo', 'approach': 'pairing'}
        # One entry is a hit of both questions, each with the sentence its question drew.
        self.script([{'system': '<approaches element="Small.sumTwo"', 'request': 'a pairing', 'answer': answer(hits=[
                         {**hit, 'why': 'It tried the pairing the request asks about.'}])},
                     {'system': '<approaches element="Small.sumTwo"', 'request': 'an induction', 'answer': answer(hits=[
                         {**hit, 'why': 'Its obstacle, the middle term, is one an induction meets as well.'}])}])
        code, text = self.command(self.searcher(), '--file', one, '--file', two)
        self.assertEqual(code, 0, text)
        size = len((self.instance / 'canon/approaches/Small/sumTwo/pairing.md').read_text(encoding='utf-8'))
        for answer_, why in zip(self.answers(text), ('It tried the pairing the request asks about.',
                                                     'Its obstacle, the middle term, is one an induction meets as well.')):
            self.assertIn('- approach pairing on Small.sumTwo: Pairing the odd numbers\n'
                          f'  {size} characters when read. Current entry: view Small.sumTwo --approach pairing\n'
                          f'  why: {why}\n', answer_)
            self.assertEqual(answer_.count('view Small.sumTwo --approach pairing'), 1)
            # No text of the entry stands in the answer: the command prints it.
            self.assertNotIn('The pairing is not carried out.', answer_)
            self.assertNotIn('Pair the first odd number with the last.', answer_)
        result = read_json(self.folders()[0] / 'result.json')
        self.assertEqual([(row['question'], row['name'], row['approach']) for row in result['hits']['approaches']],
                         [(1, 'Small.sumTwo', 'pairing'), (2, 'Small.sumTwo', 'pairing')])
        # An answer that names no approach names no such command.
        self.script([])
        code, text = self.command(self.searcher(), '--file', self.request('Another matter.', 'other.md'))
        self.assertEqual(code, 0, text)
        self.assertNotIn('--approach', text + self.whole(text))

    def test_a_search_narrowed_to_a_folder_reads_the_approaches_of_its_scope_alone(self):
        self.approach('Small.sumTwo', 'pairing', 'Pairing the odd numbers', 'Pair the first odd number with the last.',
                      'The pairing is not carried out.')
        self.approach('Small.sumSucc', 'telescoping', 'A telescoping sum', 'Write each term as a difference of squares.',
                      'The squares are not yet defined.')
        self.script([{'system': '<approaches element="Small.sumTwo"', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'approach': 'pairing', 'why': 'A pairing was tried on two terms.'},
            {'name': 'Small.sumSucc', 'approach': 'telescoping', 'why': 'Outside the scope.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request(), '--folder', 'Small.Sums')
        self.assertEqual(code, 0, text)
        folder, = self.folders()
        parts = read_json(folder / 'parts.json')['parts']
        self.assertEqual([(part['kind'], part.get('elements')) for part in parts],
                         [('canon', None), ('approaches', ['Small.sumTwo'])])
        # The part is the one a search of the whole canon reads, so its reader is given the entry outside the
        # scope as well and names it; the answer holds only what is of the scope.
        self.assertTrue(any('telescoping' in call['system'] for call in self.calls()))
        text = self.whole(text)
        self.assertIn('Hits in approaches tried on statements of the canon (1)\n', text)
        self.assertNotIn('Outside the scope', text)
        self.assertIn('Read:\n- Current index (--folder Small.Sums) — 3 of 3 elements in 2 of 2 modules\n'
                      '- approach entries for 1 element in scope\n'
                      '- unpublished work from 0 sources. '
                      'Each producer or submission folder counts once if all its parts were read.\n'
                      'Not read:\n', text)

    def test_the_answer_gives_every_hit_with_the_line_of_its_element_and_its_whole_reason(self):
        # A reason longer than the 220 characters a printed line once gave of it and the 500 characters a hit
        # once kept of it.
        long = ' '.join(f'reason{number}' for number in range(120))
        self.assertGreater(len(long), 500)
        self.script([{'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'why': 'Four.'},
            {'name': 'Small.oddSum', 'why': long},
            {'name': 'Small.root', 'why': 'The root.'},
            {'name': 'Small.sumZero', 'why': 'Zero.'},
            {'name': 'Small.sumThree', 'why': 'Nine.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        folder, = self.folders()
        elements = replay(self.instance)['elements']
        # The list names the answer file and holds no hit; the answer holds every hit, closest first, each in one
        # form: the line of its element, where it is filed, and its whole reason.
        self.assertNotIn('Small.sumTwo', text)
        whole = self.whole(text)
        self.assertIn(''.join(f"- {head(elements[name])}\n  filed in {elements[name]['module']}\n  why: {why}\n\n"
                              for name, why in (('Small.sumTwo', 'Four.'), ('Small.oddSum', long),
                                                ('Small.root', 'The root.'), ('Small.sumZero', 'Zero.'),
                                                ('Small.sumThree', 'Nine.'))), whole)
        self.assertNotIn('…', whole)
        result = read_json(folder / 'result.json')
        self.assertEqual((result['text'] + '\n', len(result['hits']['canon'])), (text, 5))

    def test_a_hit_whose_statement_follows_from_an_open_one_says_so_on_its_line(self):
        # Small.sumTwo gets a written proof that names Small.sumZero, which has no proof, and its review accepts
        # it: the proof is accepted and not settled, as a derivation of a statement from an open one is, and the
        # line says that the statement is open and follows from open statements.
        self.publish(self.candidate(
            replace={'Small.sumTwo': theorem('sumTwo', ': oddSum 2 = 4', uses=['sumZero'])},
            records={'Small/sumTwo.md': record_text('The first two odd numbers sum to four.', weight='unit',
                                                    proof='Add the first two odd numbers to the empty sum.')}))
        sum_two = replay(self.instance)['elements']['Small.sumTwo']
        self.assertEqual((sum_two['standing'], sum_two['settled']), ('accepted', False))
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        line = ('Small.sumTwo · theorem · unit · open; follows from open statements — The first two odd numbers sum '
                'to four.')
        # The reader is given the line so, and the answer gives the hit with it.
        self.assertIn(f'\n- {line}\n', self.calls()[0]['system'])
        self.assertIn(f'- {line}\n  filed in Small.Sums.Low\n  why: Four.\n', self.whole(text))

    def test_hits_named_in_the_request_follow_the_other_hits_of_the_canon_and_are_marked(self):
        self.script([{'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'why': 'Four.'},
            {'name': 'Small.oddSum', 'why': 'The definition of the sum.'},
            {'name': 'Small.sumThree', 'why': 'Nine.'}])}])
        # The request names Small.sumTwo in full and Small.sumThree without the library in front.
        code, text = self.command(self.searcher(), '--file', self.request('Prove Small.sumTwo; what lies beside sumThree?'))
        self.assertEqual(code, 0, text)
        elements = replay(self.instance)['elements']
        # The researcher has the named elements in hand, so what the request does not name comes first; the named
        # ones follow in their readers' order, each whole, with its reason and a mark.
        self.assertIn(f'''Hits in the canon (3)

- {head(elements['Small.oddSum'])}
  filed in Small.Defs
  why: The definition of the sum.

- {head(elements['Small.sumTwo'])}
  filed in Small.Sums.Low · named in your request
  why: Four.

- {head(elements['Small.sumThree'])}
  filed in Small.Sums.High · named in your request
  why: Nine.

Hits in approaches tried''', self.whole(text))

    def test_a_settings_file_refused_for_a_key_the_search_does_not_use_still_lets_a_search_run(self):
        # A key of the Lean settings that no program knows: the runner and the broker refuse the file.
        self.configure(lean={'stray': 1})
        with self.assertRaisesRegex(ValueError, 'unknown setting: lean.stray'):
            load_settings(self.instance)
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertIn('read by claude/sonnet at low effort', text)
        self.assertEqual(len(self.calls()), 1)

    def test_a_refused_search_setting_stops_the_search_with_both_reasons(self):
        self.configure(lean={'stray': 1}, search={'model': 'codex/gpt-6.1-sol', 'effort': 'low', 'parallel': 2})
        code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 1, text)
        error = json.loads(text)['error']
        self.assertIn('unknown setting: lean.stray', error)
        self.assertIn('The settings needed for this search are also invalid: search.model must be a Claude model', error)
        self.assertEqual(self.calls(), [])

    def test_what_a_search_keeps_of_the_research_for_its_answer_gives_the_answer_the_research_gives(self):
        self.replaced_record()
        self.script([{'system': '<history element="Small.sumTwo"', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'why': 'Its earlier record.'}])},
                     {'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'},
                                             {'name': 'Small.oddSum', 'why': 'The definition.'},
                                             {'name': 'Small.root', 'why': 'The root.'},
                                             {'name': 'Small.sumThree', 'why': 'Nine.'}])}])
        code, text = self.command(self.searcher(), '--file', self.request('What lies beside sumThree?'), '--history')
        self.assertEqual(code, 0, text)
        folder, = self.folders()
        request, corpus = read_json(folder / 'request.json'), read_json(folder / 'parts.json')
        outcomes = [read_json(path) for path in sorted(folder.glob('parts/*/outcome.json'))]
        model, _ = search.current_research(self.instance, request['published'])
        kept = corpus.pop('model')
        self.assertEqual(set(kept), {'elements'})
        self.assertEqual(set(kept['elements']), set(model['elements']))
        self.assertTrue(all(set(element) == {'head', 'module'} for element in kept['elements'].values()))
        # The answer, as what was kept gives it, says of each hit what the research says of it: a hit with its line,
        # a hit named in the request, and one of the history.
        (whole,), printed = search.render(request, corpus, outcomes, kept, folder / 'answers')[:2]
        elements = model['elements']
        for name, why in (('Small.sumTwo', 'Four.'), ('Small.oddSum', 'The definition.'), ('Small.root', 'The root.')):
            self.assertIn(f"- {head(elements[name])}\n  filed in {elements[name]['module']}\n  why: {why}\n", whole)
        self.assertIn(f"- {head(elements['Small.sumThree'])}\n  filed in Small.Sums.High · named in your request\n", whole)
        self.assertIn('  its history: view Small.sumTwo --part history\n  why: Its earlier record.\n', whole)
        self.assertEqual(read_json(folder / 'result.json')['text'].split('\n', 1)[1], printed.split('\n', 1)[1])
        self.assertEqual(self.whole(text).split('\n', 1)[1], whole.split('\n', 1)[1] + '\n')


class ReuseTests(SearchCase):
    """Which search answers a request (search.search_folder, search.reused)."""

    def test_an_incomplete_answer_that_was_printed_is_followed_after_a_publication_by_a_new_search(self):
        arguments = (self.searcher(), '--file', self.request())
        self.script([{'exit': 3}])
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertIn('Incomplete: the search lacks a full set of answers for the only part.', text)
        self.note('The sum grows by one odd number at a time.')
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        # The incomplete answer was printed, and the canon has had a publication since its search began: the same
        # request is a new search of the canon as it now stands, which reads every part, and its answer is of the
        # new revision and says nothing of an earlier one.
        old, new = self.folders()
        self.assertEqual((old.name[-3:], new.name, read_json(new / 'request.json')['published']),
                         ('-r1', old.name[:-len('-r1')] + '-r2', 2))
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith('Search of the canon · revision 2 · '), lines[0])
        self.assertNotIn('These answers date from', text)
        self.assertNotIn('Incomplete', text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        self.assertEqual(len(self.calls()), search.LIGHT_TRIES + 1)

    def test_an_answer_no_command_printed_is_given_after_a_publication_and_says_so_and_then_a_new_search_follows(self):
        arguments = (self.searcher(), '--file', self.request())
        # The command was ended before the answer came, and the process wrote the answer afterwards.
        folder = self.interrupted(*arguments)
        search.work(folder)
        self.assertEqual(len(self.calls()), 1)
        self.note('The sum grows by one odd number at a time.')
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        # No light session ran and no other folder was made: the answer is that of the finished search, of the
        # canon at revision 1, and the paragraph after its first line says that the canon has had a publication
        # since.
        self.assertEqual((len(self.calls()), self.folders()), (1, [folder]))
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith('Search of the canon · revision 1 · '), lines[0])
        self.assertEqual((lines[1], lines[3]), ('', ''))
        self.assertRegex(lines[2], r'^These answers date from \d\d:\d\d\. Since the revision searched, the runner '
                                   r'has recorded 1 publication\. Check the current views\. Repeat the original '
                                   r'request after receiving this list to search again\.$')
        made = read_json(folder / 'result.json')['text']
        first, _, rest = made.partition('\n')
        self.assertEqual(text, first + '\n\n' + lines[2] + '\n' + rest + '\n')
        # The answer file holds the revision it was made from.
        self.assertTrue(self.whole(text).startswith('Search of the canon · revision 1 · '))
        # Printed now, the answer is not given again after the publication: the same request is a new search.
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.calls()), 2)
        old, new = self.folders()
        self.assertEqual((old, new.name), (folder, folder.name[:-len('-r1')] + '-r2'))
        self.assertTrue(text.startswith('Search of the canon · revision 2 · '), text)
        self.assertNotIn('These answers date from', text)
        # Each is a search of its own in the ledger, which counts the searches by their keys.
        self.assertEqual(search_usage(self.instance)['searches'], 2)

    def test_a_new_axiom_policy_requires_a_new_reading_at_the_same_revision(self):
        arguments = (self.searcher(), '--file', self.request())
        self.assertEqual(self.command(*arguments)[0], 0)
        settings = load_settings(self.instance)
        settings['lean']['allowed_axioms'].reverse()
        write_json(self.instance / 'settings.json', settings)
        self.assertEqual(self.command(*arguments)[0], 0)
        self.assertEqual(len(self.calls()), 1)
        settings['lean']['allowed_axioms'].remove('propext')
        write_json(self.instance / 'settings.json', settings)
        self.assertEqual(self.command(*arguments)[0], 0)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(len(self.folders()), 2)

    def test_the_same_request_is_answered_from_its_search_until_a_publication_and_then_is_a_new_search(self):
        arguments = (self.searcher(), '--file', self.request())
        code, first = self.command(*arguments)
        self.assertEqual(code, 0, first)
        # Nothing published since the search began: its answer is given again, however long ago it was made (a
        # week here, where a search was once answered again for 30 minutes).
        old, = self.folders()
        stamp = time.time() - 7 * 24 * 3600
        for path in (old / 'result.json', old / 'request.json', old):
            os.utime(path, (stamp, stamp))
        self.assertEqual(self.command(*arguments), (0, first))
        self.assertEqual((len(self.calls()), self.folders()), (1, [old]))
        # After a publication the printed answer is not given again: a new search in a folder of the new count.
        self.note('The sum grows by one odd number at a time.')
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.calls()), 2)
        old, new = self.folders()
        self.assertRegex(old.name, r'^s-[0-9a-f]{16}-r1$')
        self.assertEqual(new.name, old.name[:-len('-r1')] + '-r2')
        self.assertEqual(read_json(new / 'request.json')['published'], 2)
        self.assertTrue(text.startswith('Search of the canon · revision 2 · '), text)
        self.assertNotIn('These answers date from', text)

    def test_a_publication_while_readers_work_is_reported_when_the_command_prints(self):
        read_parts = search.read_search_parts

        def publish_then_read(folder, corpus, request):
            self.note('The sum grows by one odd number at a time.')
            return read_parts(folder, corpus, request)

        with patch.object(search, 'read_search_parts', side_effect=publish_then_read):
            code, text = self.command(self.searcher(), '--file', self.request())
        self.assertEqual(code, 0, text)
        self.assertIn('revision 1 ·', self.whole(text))
        self.assertIn('Since the revision searched, the runner has recorded 1 publication.', text)

    def test_a_publication_between_the_command_and_the_reading_of_the_canon_is_none_that_came_since(self):
        arguments = (self.searcher(), '--file', self.request())
        # A publication comes after the command was given and before its process reads the canon, as while the
        # process waits for its turn.
        folder = self.interrupted(*arguments)
        self.note('The sum grows by one odd number at a time.')
        search.work(folder)
        # The answer is of the canon with that publication in it, and it is given as such, the first time and again.
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertTrue(text.startswith('Search of the canon · revision 2 · '), text)
        self.assertNotIn('These answers date from', text)
        self.assertEqual(self.command(*arguments), (0, text))
        self.assertEqual((len(self.calls()), self.folders()), (1, [folder]))

    def test_a_resumed_search_keeps_the_verdict_its_reader_saw(self):
        arguments = (self.searcher(), '--file', self.request())
        before = head(replay(self.instance)['elements']['Small.sumTwo'])
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        with patch.object(search, 'read_search_parts', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.command(*arguments)
        folder, = self.folders()
        self.assertTrue((folder / 'parts.json').is_file())

        def publish_before_restart(selected):
            self.assertEqual(selected, folder)
            self.publish(self.candidate(
                replace={'Small.sumTwo': theorem('sumTwo', ': oddSum 2 = 4', proof='-- one and three\n  sorry')},
                records={'Small/sumTwo.md': record_text('The first two odd numbers sum to four.', weight='unit',
                                                        proof='The first two odd numbers are $1$ and $3$, and $1 + 3 = 4$.')}))
            with patch.object(search, 'replay', side_effect=AssertionError('replayed the canon on resume')):
                return inline(selected)

        with patch.object(search, 'start', side_effect=publish_before_restart):
            code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        after = head(replay(self.instance)['elements']['Small.sumTwo'])
        self.assertNotEqual(before, after)
        self.assertIn('revision 1 ·', self.whole(text))
        self.assertIn('Since the revision searched, the runner has recorded 1 publication.', text)
        self.assertIn(before, self.calls()[0]['system'])
        self.assertIn('- ' + before + '\n', self.whole(text))
        self.assertNotIn(after, self.whole(text))

    def test_a_search_whose_list_of_parts_was_removed_cuts_its_parts_anew_and_reads_each_of_them(self):
        arguments = (self.searcher(), '--file', self.request())
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (0)', self.whole(text))
        folder, = self.folders()
        # `cleanup` empties the folder of a finished search, the result and the list of its parts first
        # (cleanup.sweep). Cut short after those, it leaves the request and the outcome of every part in place.
        for name in ('result.json', 'delivered', 'parts.json'):
            (folder / name).unlink()
        self.assertTrue(read_json(folder / 'parts' / '01' / 'outcome.json')['ok'])
        # The same command carries the search out again in that folder: it cuts the parts anew and has each of
        # them read, and takes no outcome of the earlier cut for the reading of a part.
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        code, text = self.command(*arguments)
        self.assertEqual((code, len(self.calls()), self.folders()), (0, 2, [folder]), text)
        self.assertIn('Hits in the canon (1)', self.whole(text))


class NoticeTests(SearchCase):
    """A session whose command was ended while it waited is told by a message when its search has ended
    (search.ask_notice, tell); a session whose command waits, and so prints the list of the answers, is not."""

    def setUp(self):
        super().setUp()
        # Whether the way up from a command reaches the CLI that gave it depends on who started the test process:
        # a shell of the Claude or the Codex CLI reaches it, a terminal does not (search.listener). The tests
        # of this class are about a command that can tell whether it is still read, so the listener says so
        # here; the test of the listener itself follows the processes (PiecesTests).
        reached = patch.object(search, 'listener', return_value=((lambda: True), True))
        reached.start()
        self.addCleanup(reached.stop)

    def test_no_message_goes_to_a_session_whose_command_is_waiting_when_its_search_ends(self):
        session, request = self.told(), self.request()
        folder = self.interrupted(session, '--file', request)
        # A second command of the session waits for the answer when the search ends: it will print the answer,
        # so no message is sent, and the notice of the first command stays for that command to take back.
        waiting = search.waiting_on(folder, session)
        waiting.__enter__()
        try:
            search.work(folder)
        finally:
            waiting.__exit__(None, None, None)
        self.assertEqual(self.messages(session), [])
        self.assertTrue((folder / 'notify' / 'stold.json').is_file())
        code, text = self.command(session, '--file', request)
        self.assertEqual(code, 0, text)
        self.assertEqual((self.messages(session), list((folder / 'notify').glob('*.json'))), ([], []))

    def test_the_message_gives_the_list_of_the_answer_files_with_the_hits_of_each_question(self):
        session = self.told()
        one = self.request('Where is the sum of two odd numbers?', 'one.md')
        two = self.request('Where is the sum of three odd numbers?', 'two.md')
        self.script([{'request': 'two odd numbers', 'answer': answer(hits=[
                         {'name': 'Small.sumTwo', 'why': 'Four.'}])},
                     {'request': 'three odd numbers', 'answer': answer(hits=[
                         {'name': 'Small.sumThree', 'why': 'Nine.'},
                         {'name': 'Small.sumTwo', 'why': 'Two terms, beside three.'}])}])
        folder = self.interrupted(session, '--file', one, '--file', two)
        # The first file holds another question by now; the message names the files the search was given and
        # quotes no question. The answers say what they answer.
        one.write_text('A later question in the same file.', encoding='utf-8')
        search.work(folder)
        message, = self.messages(session)
        result = read_json(folder / 'result.json')
        self.assertEqual(message['text'], 'A canon search from your session folder has finished.\n\n' + result['text'])
        self.assertIn(search.READ_WHOLE, message['text'])
        self.assertIn(f"- Question 1 of 2, in {one.resolve()}: {folder / 'answers' / '1.txt'}\n"
                      '  hits: 1 in the canon, 0 among the approaches tried, 0 in unpublished work\n'
                      f"- Question 2 of 2, in {two.resolve()}: {folder / 'answers' / '2.txt'}\n"
                      '  hits: 2 in the canon, 0 among the approaches tried, 0 in unpublished work', message['text'])
        self.assertNotIn('question in the same file', message['text'])
        self.assertNotIn('Where is the sum', message['text'])
        self.assertIn('Where is the sum of two odd numbers?', (folder / 'answers' / '1.txt').read_text(encoding='utf-8'))

    def test_the_message_of_a_search_that_read_the_history_counts_the_hits_in_the_history(self):
        self.replaced_record()
        self.script([{'system': '<history element="Small.sumTwo"', 'answer': answer(hits=[
            {'name': 'Small.sumTwo', 'why': 'Its earlier record worded the value differently.'}])}])
        session = self.told()
        folder = self.interrupted(session, '--file', self.request(), '--history')
        search.work(folder)
        message, = self.messages(session)
        # The history has a section of its own in the answer, and the message counts its hits as well.
        self.assertTrue(message['text'].endswith(
            '  hits: 0 in the canon, 0 among the approaches tried, 0 in unpublished work, 1 in the history'))

    def test_a_session_told_to_wait_receives_one_message_when_its_search_ends(self):
        session, request = self.told(), self.request()
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        folder = self.interrupted(session, '--file', request)
        self.assertEqual(read_json(folder / 'notify' / 'stold.json')['file'], str(request.resolve()))
        self.assertEqual(self.messages(session), [])
        search.work(folder)  # the process ends the search
        message, = self.messages(session)
        self.assertEqual(message['from'], 'runner')
        for said in ('\n\nSearch of the canon · revision 1 · ',
                     f"- Question in {request.resolve()}: {folder / 'answers' / '1.txt'}\n  hits: 1 in the canon, "):
            self.assertIn(said, message['text'])
        self.assertEqual(list((folder / 'notify').glob('*.json')), [])  # the lock file of a waiting command stays
        # The command given again prints the list, and no second message comes.
        code, text = self.command(session, '--file', request)
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        self.assertEqual((len(self.messages(session)), len(self.calls())), (1, 1))

    def test_a_session_whose_command_printed_the_answer_receives_no_message(self):
        # A session whose command was ended and that gives it again after the process has written the answer
        # and before it has sent the message takes its notice back with the answer it is given.
        session, request = self.told(), self.request()
        folder = self.interrupted(session, '--file', request)
        with patch.object(search, 'tell'):
            search.work(folder)
        code, text = self.command(session, '--file', request)
        self.assertEqual(code, 0, text)
        self.assertEqual(list((folder / 'notify').glob('*.json')), [])  # the lock file of a waiting command stays
        search.tell(folder, read_json(folder / 'result.json'))
        self.assertEqual(self.messages(session), [])

    def test_a_session_whose_command_waits_while_the_search_ends_is_printed_the_answer_and_sent_no_message(self):
        session, request = self.told(), self.request()
        self.script([{'hold': 'go', 'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        self.addCleanup((self.scenario_folder / 'go').touch)
        started = []
        with patch.object(search, 'start', side_effect=lambda folder: started.append(Working(folder)) or started[-1]):
            finished = self.background(session, '--file', request)
            self.until(lambda: len(self.calls()) == 1)
            folder, = self.folders()
            # While the command waits, its notice is in place and it holds the lock that says that it waits.
            self.assertTrue((folder / 'notify' / 'stold.json').is_file())
            self.assertTrue(search.command_waiting(folder, session))
            (self.scenario_folder / 'go').touch()
            code, text = finished()
            started[0].thread.join(WORK_SECONDS)
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        self.assertEqual((self.messages(session), list((folder / 'notify').glob('*.json'))), ([], []))

    def test_the_operator_receives_no_message(self):
        open_messages(self.instance)  # so that only the caller, and not the folder, decides
        code, text = self.command(self.instance, '--file', self.request())
        self.assertEqual(code, 0, text)
        folder, = self.folders()
        self.assertFalse((folder / 'notify').exists())
        # Ended while it waits, the operator's command leaves no notice either.
        folder = self.interrupted(self.instance, '--file', self.request('Another request.', 'other.md'))
        self.assertFalse((folder / 'notify').exists())
        search.work(folder)
        self.assertTrue(read_json(folder / 'result.json')['complete'])
        self.assertEqual(self.messages(self.instance), [])

    def test_an_incomplete_result_announced_by_message_is_read_again_by_the_next_command(self):
        session, request = self.told(), self.request()
        self.script([{'exit': 3}])
        folder = self.interrupted(session, '--file', request)
        search.work(folder)
        message, = self.messages(session)
        self.assertIn('Incomplete: the search lacks a full set of answers for the only part. See "Not read" in each answer '
                      'for the gaps and reasons. Repeat the original request to retry. If the provider refused a '
                      'request, wait until it accepts calls again.', message['text'])
        self.assertFalse(read_json(folder / 'result.json')['complete'])
        # The message counts as the one time an incomplete result is given: the next command has the part read.
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        code, text = self.command(session, '--file', request)
        self.assertEqual((code, len(self.calls())), (0, search.LIGHT_TRIES + 1), text)
        self.assertNotIn('Incomplete', text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        self.assertEqual(len(self.messages(session)), 1)

    def test_a_session_whose_search_ended_with_an_error_is_told_that_it_has_no_answer_and_why(self):
        session, request = self.told(), self.request()
        folder = self.interrupted(session, '--file', request)
        # The process cannot read the pipelines, as in WaitingTests: the search ends with an error and has no answer.
        state = self.instance / 'runner' / 'state.json'
        write_json(state, {key: value for key, value in read_json(state).items() if key != 'pipelines'})
        # The process that does the work prints what ended it; here that process is the test's own.
        with patch('traceback.print_exc'):
            search.work(folder)
        message, = self.messages(session)
        self.assertEqual(message['text'], (
            'A canon search from your session folder ended without an answer.\n'
            f'Request: {request.resolve()}\n'
            "Error: KeyError: 'pipelines'. Repeat the search command to retry."))
        self.assertFalse((folder / 'answers').exists())

    def test_the_notice_is_taken_back_while_the_command_still_holds_the_lock_by_which_it_waits(self):
        session, request = self.told(), self.request()
        real, seen = search.withdraw_notice, []

        def withdrawing(folder, told):
            """The process that did the work tells the sessions at this moment, as it may once it has written the
            answer and the command has found it."""
            seen.append(search.command_waiting(folder, told))
            search.tell(folder, read_json(folder / 'result.json'))
            return real(folder, told)

        with patch.object(search, 'withdraw_notice', side_effect=withdrawing):
            code, text = self.command(session, '--file', request)
        self.assertEqual(code, 0, text)
        self.assertEqual(seen, [True])
        folder, = self.folders()
        self.assertEqual((self.messages(session), list((folder / 'notify').glob('*.json'))), ([], []))

    def test_submit_stops_waiting_once_nobody_listens_and_leaves_the_work_at_work(self):
        folder = self.home / 's-listened-r1'
        folder.mkdir(parents=True)
        listening, box = {'yes': True}, {}
        # A process is at work on the folder: it holds the lock of the work.
        with patch.object(search, 'LISTENING_SECONDS', 0.05), InstanceLock(folder / 'worker.lock', holder='search'):
            thread = threading.Thread(target=lambda: box.update(result=search.submit(
                folder, {'kind': 'search'}, lambda: listening['yes'])), daemon=True)
            thread.start()
            time.sleep(1)
            self.assertTrue(thread.is_alive(), 'the command stopped waiting while it was listened to')
            listening['yes'] = False
            thread.join(30)
            self.assertFalse(thread.is_alive(), 'the command waited on with nobody listening')
        self.assertIsNone(box['result'])
        self.assertFalse((folder / 'request.json').exists())  # the work was not started again
        self.assertFalse((folder / 'delivered').exists())

    def test_a_result_ready_before_the_next_shell_check_still_reaches_the_session(self):
        session, request = self.told(), self.request()
        with patch.object(search, 'listener', return_value=(lambda: False, True)):
            code, text = self.command(session, '--file', request)
        self.assertEqual((code, json.loads(text)['waiting']), (124, True))
        message, = self.messages(session)
        self.assertIn(f'- Question in {request.resolve()}: ', message['text'])
        self.assertEqual(len(self.calls()), 1)

    def test_a_command_whose_shell_has_gone_ends_and_the_session_is_told_by_a_message(self):
        session = self.told()
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        started = []

        def gone(work):
            """The listener of a command whose shell has gone: it says so at its first look, after `work`."""
            def listening():
                work()
                return False
            return lambda: (listening, True)  # the way up reached the CLI, so the command kept the message back

        def command(request, work=lambda: None):
            with patch.object(search, 'start', side_effect=lambda folder: started.append(folder) or Pending()), \
                    patch.object(search, 'listener', side_effect=gone(work)), patch.object(search, 'LISTENING_SECONDS', 0):
                return self.command(session, '--file', request)

        # The search is still at work: the command ends with the waiting object, and its notice stays for the message.
        request = self.request()
        code, text = command(request)
        self.assertEqual((code, json.loads(text)), (124, {
            'waiting': True, 'hint': 'The wait ended. Repeat the same request to recover the search result.'}))
        folder = started[-1]
        self.assertTrue((folder / 'notify' / 'stold.json').is_file())
        self.assertFalse(search.command_waiting(folder, session))
        self.assertEqual(self.messages(session), [])
        search.work(folder)  # the process ends the search and sends the message
        message, = self.messages(session)
        self.assertIn(f'- Question in {request.resolve()}: ', message['text'])
        # The search ends while the command still waits, and the process sends no message to a session whose command
        # waits: the command that finds nobody listening sends it itself.
        other = self.request('Another request.', 'other.md')
        code, text = command(other, lambda: search.work(started[-1]))
        self.assertEqual((code, json.loads(text)['waiting']), (124, True))
        self.assertEqual(len(self.messages(session)), 2)
        self.assertIn(f'- Question in {other.resolve()}: ', self.messages(session)[-1]['text'])
        self.assertIn('  hits: 1 in the canon, ', self.messages(session)[-1]['text'])
        self.assertEqual(list((started[-1] / 'notify').glob('*.json')), [])
        # The same command given again prints the list, and no further message comes.
        code, text = self.command(session, '--file', other)
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        self.assertEqual(len(self.messages(session)), 2)

    def test_a_command_that_cannot_tell_whether_it_is_read_prints_the_answer_and_lets_the_message_come(self):
        # The way up from the command does not reach the CLI, as through a program that is neither a shell nor one
        # that runs another (search.GO_BETWEENS): the command holds no lock while it waits, so the process that
        # ends the search sends the message, and the command prints the answer as well.
        session, request = self.told(), self.request()
        self.script([{'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        with patch.object(search, 'listener', return_value=((lambda: True), False)):
            code, text = self.command(session, '--file', request)
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)', self.whole(text))
        folder, = self.folders()
        message, = self.messages(session)
        self.assertIn(f'- Question in {request.resolve()}: ', message['text'])
        self.assertEqual(list((folder / 'notify').glob('*.json')), [])
        # Such a command can find the answer before the process that wrote it has sent the message. The notice
        # stays, and the message comes all the same: here the process sends it once the command has printed.
        other = self.request('Another request.', 'other.md')
        folder = self.interrupted(session, '--file', other)
        with patch.object(search, 'tell'):
            search.work(folder)
        with patch.object(search, 'listener', return_value=((lambda: True), False)):
            code, text = self.command(session, '--file', other)
        self.assertEqual(code, 0, text)
        search.tell(folder, read_json(folder / 'result.json'))
        self.assertEqual(len(self.messages(session)), 2)
        self.assertIn(f'- Question in {other.resolve()}: ', self.messages(session)[-1]['text'])
        self.assertEqual(list((folder / 'notify').glob('*.json')), [])


class PiecesTests(unittest.TestCase):
    """Pieces of the search and of a light session that need no instance."""

    def test_a_unit_longer_than_a_part_is_continued_and_no_line_is_lost(self):
        def unit(tag, count):
            return {'tag': tag, 'intro': lambda shown, continued: (f"[{tag}{' again' if continued else ''}]\n", shown),
                    'outro': f'[/{tag}]\n', 'lines': [f'{tag} line {number:03d}' for number in range(count)]}

        parts = search.pack([unit('a', 3), unit('b', 40), unit('c', 2)], 200)
        text = ''.join(part['text'] for part in parts)
        for tag, count in (('a', 3), ('b', 40), ('c', 2)):
            self.assertEqual([line for line in text.split('\n') if line.startswith(tag + ' line')],
                             [f'{tag} line {number:03d}' for number in range(count)])
        self.assertTrue(all(len(part['text']) <= 200 for part in parts))
        # `b` does not fit beside `a`, so it begins a part of its own, and it alone is cut inside.
        self.assertEqual(parts[0]['held'], [('a', 3)])
        self.assertEqual({tag for part in parts[1:-1] for tag, _ in part['held']}, {'b'})
        self.assertEqual(sum(count for part in parts for tag, count in part['held'] if tag == 'b'), 40)
        self.assertIn('[b again]', parts[2]['text'])
        self.assertEqual(text.count('[b]') + text.count('[b again]'), text.count('[/b]'))

    def test_the_head_of_a_part_is_counted_with_each_unit_it_takes_and_a_part_takes_groups_under_one_head(self):
        def unit(tag, text):
            return {'tag': tag, 'intro': lambda shown, continued: ('', shown), 'outro': '', 'lines': [text]}

        # The head of a part: what its units use and it does not hold. `a` holds d; `b` and `c` use it.
        def head(tags):
            return '' if 'a' in tags or not tags else '[d]' * 10

        # `b` and `c` together are 82 characters and fit in 100 without their head, which is 30 more.
        parts = search.pack([unit('b', 'b' * 40), unit('c', 'c' * 40)], 100, head)
        self.assertEqual([part['held'] for part in parts], [[('b', 1)], [('c', 1)]])
        self.assertEqual(parts[0]['text'], '[d]' * 10 + 'b' * 40 + '\n')
        self.assertEqual(parts[0]['body'], 'b' * 40 + '\n')
        self.assertTrue(all(search.measure(part['text']) <= 100 for part in parts))
        # A part that holds `a` beside `b` has no head, and it takes `b` where the two fit without one.
        parts = search.pack_whole([unit('a', 'a' * 40), unit('b', 'b' * 40)], 120, 1.0, lambda tag: tag, head)
        self.assertEqual([part['text'] for part in parts], ['a' * 40 + '\n' + 'b' * 40 + '\n'])
        # Two groups that both use d stand under one head where they fit beside each other with it.
        parts = search.pack_whole([unit('b', 'b' * 20), unit('c', 'c' * 20)], 100, 1.0, lambda tag: tag, head)
        self.assertEqual([part['text'] for part in parts], ['[d]' * 10 + 'b' * 20 + '\n' + 'c' * 20 + '\n'])

    def test_a_part_counts_a_character_as_the_bytes_of_its_utf8_form(self):
        # Two lines of thirty arrows: 91 bytes each with its line end, and 31 characters.
        line = {'intro': lambda shown, continued: ('', shown), 'outro': '', 'lines': ['→' * 30]}
        parts = search.pack([{**line, 'tag': 'a'}, {**line, 'tag': 'b'}], 150)
        self.assertEqual([part['held'] for part in parts], [[('a', 1)], [('b', 1)]])
        self.assertEqual(len(search.pack([{**line, 'tag': 'a'}, {**line, 'tag': 'b'}], 182)), 1)

    def test_within_a_section_the_first_hit_of_every_part_comes_before_the_second_of_any(self):
        hits = [{'name': f'p{part}r{rank}', 'rank': rank, 'part': part}
                for part, count in ((2, 2), (0, 3), (1, 1)) for rank in range(count)]
        hits.append({'name': 'p2r2', 'rank': 2, 'part': 2})
        lines, ordered = search.section('a place', hits, lambda hit: ['- ' + hit['name']])
        order = ['p0r0', 'p1r0', 'p2r0', 'p0r1', 'p2r1', 'p0r2', 'p2r2']
        self.assertEqual([hit['name'] for hit in ordered], order)
        self.assertEqual(lines, ['Hits in a place (7)', ''] + [line for name in order for line in ('- ' + name, '')])
        # The hits for which `last` holds follow the others, in the same order among themselves.
        lines, ordered = search.section('a place', hits, lambda hit: ['- ' + hit['name']], preface=('Said once.', ''),
                                        last=lambda hit: hit['part'] == 0)
        self.assertEqual([hit['name'] for hit in ordered], ['p1r0', 'p2r0', 'p2r1', 'p2r2', 'p0r0', 'p0r1', 'p0r2'])
        self.assertEqual(lines[:4], ['Hits in a place (7)', '', 'Said once.', ''])
        # A section without hits is its heading alone.
        self.assertEqual(search.section('a place', [], None, preface=('Said once.', '')), (['Hits in a place (0)', ''], []))

    def test_a_request_names_an_element_by_its_full_name_or_by_a_shorter_form_that_has_the_look_of_a_lean_name(self):
        named = search.named_in('Is sum_two_eq proved? It would give Small.root, and oddSum. Compare `sumThree`.')
        for name in ('Small.root', 'Small.oddSum', 'Small.Sums.sum_two_eq', 'Small.sumThree', 'Small.Sums.sumThree'):
            self.assertTrue(named(name), name)
        self.assertFalse(named('Small.sumTwo'))
        # A plain word stands in requests for the mathematics, so an element whose name is a plain word is named
        # only in full.
        named = search.named_in('Every link of the triangle tower; compare Small.star.')
        for name in ('Small.link', 'Small.tower', 'Small.Towers.tower'):
            self.assertFalse(named(name), name)
        self.assertTrue(named('Small.star'))
        named = search.named_in('Compare Small.width₁, Small.α and Small.«odd.sum».')
        for name in ('Small.width₁', 'Small.α', 'Small.«odd.sum»'):
            self.assertTrue(named(name), name)
        self.assertFalse(named('Small.width'))
        self.assertFalse(named('Small.sum'))

    def test_a_last_component_gives_an_element_of_the_modules_only_where_exactly_one_ends_in_it(self):
        elements = {'Lib.sumTwo': {'module': 'Lib.Sums.Low'}, 'Lib.Odd.step': {'module': 'Lib.Sums.Low'},
                    'Lib.Even.step': {'module': 'Lib.Sums.Low'}, 'Lib.sumNine': {'module': 'Lib.Sums.High'}}
        # Two elements of the module end in `step`, and Lib.sumNine is filed in a module that was not asked.
        self.assertEqual(search.last_components(elements, {'Lib.Sums.Low': 3}), {'sumTwo': 'Lib.sumTwo'})
        self.assertEqual(search.last_components(elements, {'Lib.Sums.Low': 3, 'Lib.Sums.High': 1}),
                         {'sumTwo': 'Lib.sumTwo', 'sumNine': 'Lib.sumNine'})

    def test_a_dot_inside_a_quoted_name_does_not_identify_another_declaration(self):
        module = 'Lib.Sums'
        elements = {name: {'module': module, 'head': name} for name in ('Lib.«odd.sum»', 'Lib.«even.sum»')}
        self.assertEqual(search.last_components(elements, {module}),
                         {'«odd.sum»': 'Lib.«odd.sum»', '«even.sum»': 'Lib.«even.sum»'})
        corpus = {'revision': 1, 'library': 'Lib', 'modules': {module: 1}, 'unpublished': {},
                  'own': None, 'own_submissions': [], 'parts': [{'kind': 'canon', 'modules': {module: 1}}]}
        request = {'instance': tempfile.gettempdir(), 'text': 'Which sum?', 'files': ['/q.md'],
                   'folders': [], 'history': False, 'model': 'claude/sonnet', 'effort': 'low'}
        outcomes = [{'ok': True, 'answer': [
            {'name': 'Lib.Sums.«even.sum»', 'why': 'Even.', 'question': 1},
            {'name': 'Lib.Sums.«odd.sum»', 'why': 'Odd.', 'question': 1}]}]
        del elements['Lib.«even.sum»']
        hits = search.render(request, corpus, outcomes, {'elements': elements}, Path('/answers'))[3]
        self.assertEqual([(hit['name'], hit['why']) for hit in hits['canon']], [('Lib.«odd.sum»', 'Odd.')])

    def test_name_recovery_counts_only_visible_declarations_including_the_header(self):
        module = 'Lib.Sums'
        elements = {name: {'module': module, 'head': name} for name in ('Lib.Odd.step', 'Lib.Even.step')}
        part = {'kind': 'canon', 'modules': {module: 1}, 'partial': {module: ['Lib.Odd.step']}}
        corpus = {'revision': 1, 'library': 'Lib', 'modules': {module: 2}, 'unpublished': {},
                  'own': None, 'own_submissions': [], 'parts': [part]}
        request = {'instance': tempfile.gettempdir(), 'text': 'Which step?', 'files': ['/q.md'],
                   'folders': [module], 'history': False, 'model': 'claude/sonnet', 'effort': 'low'}
        outcomes = [{'ok': True, 'answer': [{'name': 'Lib.Sums.step', 'why': 'A step.', 'question': 1}]}]

        def names():
            hits = search.render(request, corpus, outcomes, {'elements': elements}, Path('/answers'))[3]
            return [hit['name'] for hit in hits['canon']]

        self.assertEqual(names(), ['Lib.Odd.step'])
        elements['Lib.Even.step']['module'] = 'Lib.Defs'
        corpus['modules'][module] = 1
        part['definitions'] = ['Lib.Even.step']
        self.assertEqual(names(), [])

    def test_search_folder_reuses_the_latest_search_at_work_unchanged_or_with_an_answer_no_command_printed(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        key = 's-0123456789abcdef'
        first = home / f'{key}-r1'
        first.mkdir()
        write_json(first / 'request.json', {'published': 1})
        # Nothing published since it began: the latest search answers, whatever it has done.
        self.assertEqual(search.search_folder(home, key, 1), first)
        # Publications since, no process at work on it and no answer: a new search, in a folder of the new count.
        self.assertEqual(search.search_folder(home, key, 3), home / f'{key}-r3')
        # A process at work on it: that search, whatever was published since.
        with InstanceLock(first / 'worker.lock'):
            self.assertEqual(search.search_folder(home, key, 3), first)
        # An answer that no command has printed is given after publications ...
        write_json(first / 'result.json', {'complete': True})
        self.assertEqual(search.search_folder(home, key, 3), first)
        # ... and one that was printed is not.
        (first / 'delivered').touch()
        self.assertEqual(search.search_folder(home, key, 3), home / f'{key}-r3')
        # The latest search decides, by when it was made. A folder whose request was never written is no search,
        # and a new search at a count whose folder name is taken takes the next number.
        stamp = time.time() - 3600
        for path in (first / 'result.json', first / 'request.json', first / 'delivered', first):
            os.utime(path, (stamp, stamp))
        (home / f'{key}-r3').mkdir()
        self.assertEqual(search.search_folder(home, key, 3), home / f'{key}-r3-2')
        write_json(home / f'{key}-r3' / 'request.json', {'published': 3})
        self.assertEqual(search.search_folder(home, key, 3), home / f'{key}-r3')

    def test_every_row_answers_the_one_request_of_its_turn_and_every_row_is_kept_whole(self):
        # A turn asks one request, so every row answers it: one without a number, and one with another number,
        # since no other request was asked.
        rows = search.hits_of('canon')(json.dumps({'hits': [
            {'name': 'A'}, {'request': 1, 'name': 'B'}, {'request': 2, 'name': 'C'}]}))
        self.assertEqual(rows, [{'name': name, 'why': ''} for name in 'ABC'])
        # Every row is kept, more than the ten a light session was once asked for, with its place and its reason
        # whole, each on one line.
        long = 'word\n' * 300
        rows = search.hits_of('unpublished')(json.dumps({'unpublished': [
            {'session': f's{number}', 'where': long, 'why': long} for number in range(25)]}))
        self.assertEqual([row['session'] for row in rows], [f's{number}' for number in range(25)])
        self.assertTrue(all(row['where'] == row['why'] == canon_index.one_line(long) for row in rows))

    def test_a_blind_reader_must_give_one_choice_list_per_purpose_without_duplicate_fields(self):
        parse = search.opened_of(1)
        rows = [{'purpose': 1, 'open': []}, {'purpose': 1, 'open': ['Small.Sums.Four']}]
        correction = answer(answers=[rows[0]])
        for reply in (answer(answers=rows), answer(answers=rows[::-1]),
                      '{"answers":[{"purpose":1,"open":[],"open":["Small.Sums.Four"]}]}',
                      '{"answers":[{"purpose":1,"open":["Small.Sums.Four"],"open":[]}]}',
                      '{"answers":[],"answers":[{"purpose":1,"open":["Small.Sums.Four"]}]}'):
            with self.subTest(reply=reply):
                self.assertIsNone(parse(reply))
                self.assertEqual(parse(reply + '\n' + correction), {'1': []})

    def test_a_joint_reading_depends_on_the_instance_text_model_and_effort(self):
        asked = {'instance': 'first', 'model': 'claude/sonnet', 'effort': 'low'}
        sha = search.part_sha('The text of a part.', asked)
        self.assertRegex(sha, r'^[0-9a-f]{32}$')
        self.assertEqual(search.part_sha('The text of a part.', dict(asked)), sha)
        # A search read by another model, or at another effort, has its parts read by a light session of its own.
        others = {search.part_sha('The text of a part.', {**asked, 'instance': 'second'}),
                  search.part_sha('The text of a part.', {**asked, 'model': 'claude/opus'}),
                  search.part_sha('The text of a part.', {**asked, 'effort': 'medium'}),
                  search.part_sha('Another text.', asked)}
        self.assertEqual(len(others), 4)
        self.assertNotIn(sha, others)

    def test_what_every_answer_repeats_stays_short_however_much_was_not_read(self):
        # A part of the approaches that holds the entries of 300 statements, and the unpublished work of a session,
        # neither read for the same refusal; two questions, the first longer than an answer repeats.
        statements = [f'Lib.step{number}' for number in range(300)]
        elements = {name: {'head': f'{name} · theorem · step · open — A step.', 'module': 'Lib.A.M'} for name in statements}
        elements['Lib.goal'] = {'head': 'Lib.goal · theorem · unit · open — The goal.', 'module': 'Lib.B.N'}
        corpus = {'revision': 4, 'library': 'Lib', 'modules': {'Lib.A.M': 300, 'Lib.B.N': 1},
                  'unpublished': {'swork': {'role': 'attempt', 'stage': 'producing', 'report': '/r.md', 'candidate': None}},
                  'own': None, 'own_submissions': [],
                  'parts': [{'kind': 'canon', 'modules': {'Lib.A.M': 300, 'Lib.B.N': 1}},
                            {'kind': 'approaches', 'elements': statements,
                             'entries': {name: ['tried'] for name in statements}},
                            {'kind': 'unpublished', 'sessions': ['swork']}]}
        refused = 'the provider refused the light session (usage_limit); it may take sessions again from about 12:00'
        outcomes = [{'ok': True, 'answer': [{'name': 'Lib.goal', 'why': 'The goal itself.', 'question': 1},
                                            {'name': 'Lib.step7', 'why': 'One step.', 'question': 2}]},
                    {'ok': False, 'reason': refused}, {'ok': False, 'reason': refused}]
        long = ' '.join(f'word{number}' for number in range(200))
        request = {'instance': str(Path(tempfile.gettempdir()) / 'no-instance'), 'text': [long, 'Which step?'],
                   'files': ['/a.md', '/b.md'], 'folders': [], 'history': False, 'model': 'claude/sonnet', 'effort': 'low'}
        answers, listing, read, hits = search.render(request, corpus, outcomes, {'elements': elements}, Path('/answers'))
        self.assertEqual(len(answers), 2)
        coverage = answers[0].split('\nRead:\n')[1]
        self.assertEqual(coverage, answers[1].split('\nRead:\n')[1])
        # The part of the approaches is named by where its statements are filed, and the second part, refused for
        # the same reason, does not repeat it.
        self.assertIn(f'Not read:\n- approach entries for 300 elements, filed in Lib.A: {refused}\n'
                      '- unpublished work from session swork: the same reason as the line above\n', coverage)
        self.assertNotIn('Lib.step', coverage)
        self.assertLess(len(coverage), 1000)
        # The first answer repeats its question cut after QUESTION_SHOWN characters, the second whole.
        shown = answers[0].splitlines()[1]
        self.assertTrue(shown.startswith('Question 1 of 2, in /a.md: word0 word1 '), shown)
        self.assertTrue(shown.endswith(' [cut here]'), shown)
        self.assertLessEqual(len(shown), len('Question 1 of 2, in /a.md: ') + search.QUESTION_SHOWN + len(' [cut here]'))
        self.assertEqual(answers[1].splitlines()[1], 'Question 2 of 2, in /b.md: Which step?')
        self.assertIn('- Lib.goal · theorem · unit · open — The goal.\n  filed in Lib.B.N\n  why: The goal itself.\n',
                      answers[0])
        self.assertNotIn('Lib.goal', answers[1])
        # The list names each answer once, with its hits, and holds no hit itself.
        self.assertIn(f"- Question 1 of 2, in /a.md: {Path('/answers') / '1.txt'}\n"
                      '  hits: 1 in the canon, 0 among the approaches tried, 0 in unpublished work\n'
                      f"- Question 2 of 2, in /b.md: {Path('/answers') / '2.txt'}\n"
                      '  hits: 1 in the canon, 0 among the approaches tried, 0 in unpublished work', listing)
        self.assertNotIn('Lib.goal', listing)
        self.assertNotIn('word0', listing)
        self.assertEqual((read['parts'], read['parts_not_read'], [hit['name'] for hit in hits['canon']]),
                         (3, 2, ['Lib.goal', 'Lib.step7']))

    def test_the_listener_of_a_command_follows_its_shells_to_the_program_that_gave_it(self):
        # The command (python) was started by a shell (12), which a second shell (13) started, which the CLI (14)
        # started; the CLI was started by a program that has ended (15), which is not between the two.
        processes = {12: (13, 'bash'), 13: (14, 'bash'), 14: (15, 'claude'), 15: (0, 'explorer')}
        living = {12, 13, 14}
        looked = []

        def identity(pid):
            looked.append(pid)
            return {'pid': pid, 'birth': 1.0} if pid in living else None

        with patch.object(search.os, 'getppid', return_value=12), \
                patch.object(search, 'parent_and_name', side_effect=processes.get), \
                patch.object(search, 'process_identity', side_effect=identity), \
                patch.object(search, 'alive', side_effect=lambda found: found['pid'] in living):
            listening, reached = search.listener()
            # Its own process first, for its creation time, then up to the CLI, and no further.
            self.assertEqual(looked[1:], [12, 13, 14])
            self.assertTrue(reached)
            self.assertTrue(listening())
            # The outer shell ends, as the CLI ends a command it moved to the background: nobody listens.
            living.discard(13)
            self.assertFalse(listening())
            living.add(13)
            self.assertTrue(listening())
            living.discard(14)  # the CLI itself ends
            self.assertFalse(listening())
            # The shell tool of the Codex CLI starts the shell of a command itself, and that CLI is known as well.
            living.update({12, 13, 14})
            processes[13], looked[:] = (14, 'pwsh'), []
            processes[14] = (15, 'codex')
            listening, reached = search.listener()
            self.assertEqual((looked[1:], reached, listening()), ([12, 13, 14], True, True))
            processes[13], processes[14] = (14, 'bash'), (15, 'claude')
            # Where not even the parent can be identified, the command is taken to be listened to while it waits.
            living.clear()
            listening, reached = search.listener()
            self.assertTrue(listening())
            self.assertFalse(reached)
        with patch.object(search.os, 'getppid', return_value=12), \
                patch.object(search, 'parent_and_name', return_value=None):
            listening, reached = search.listener()
            self.assertEqual((listening(), reached), (True, False))
        # A parent that is younger than its child holds the number of one that has ended: the way up stops there,
        # short of the CLI, and the command does not keep the runner's message back.
        births = {99: 10, 12: 5, 13: 20, 14: 1}
        with patch.object(search.os, 'getpid', return_value=99), \
                patch.object(search.os, 'getppid', return_value=12), \
                patch.object(search, 'parent_and_name', side_effect=processes.get), \
                patch.object(search, 'process_identity',
                             side_effect=lambda pid: {'pid': pid, 'birth': str(births[pid])}), \
                patch.object(search, 'alive', return_value=True):
            listening, reached = search.listener()
            self.assertEqual((listening(), reached), (True, False))


class WaitingTests(SearchCase):
    """The process that does the work is a real one here, started as a command of a session starts it. A command
    waits for that process, so a test that looks at the work meanwhile runs the command in a thread (background)."""

    def setUp(self):
        super().setUp()
        self.inline.stop()
        real, self.started = search.start, []

        def kept(folder):
            self.started.append(real(folder))
            return self.started[-1]

        started = patch.object(search, 'start', side_effect=kept)
        started.start()
        self.addCleanup(started.stop)
        # No process of a test outlives it: the folder of the test is removed when the test ends. A light session
        # that a test holds waits for the file `go` for up to a minute (tests/light_cli.py). A test that fails
        # before it makes the file would leave its processes at work past the wait below, so the file is made
        # first: cleanups run in the reverse of the order in which they are registered.
        self.addCleanup(self.end_processes)
        self.addCleanup((self.scenario_folder / 'go').touch)

    def end_processes(self):
        """Wait for the processes the test started, and end one that is still at work a minute later, as one whose
        search waits for a turn or a slot that does not come free."""
        for process in self.started:
            try:
                process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def test_a_command_waits_for_its_search_and_the_same_request_from_another_session_waits_for_the_same(self):
        self.script([{'hold': 'go', 'answer': answer(hits=[{'name': 'Small.sumTwo', 'why': 'Four.'}])}])
        arguments = (self.searcher(), '--file', self.request())
        first = self.background(*arguments)
        self.until(lambda: len(self.calls()) == 1)
        # Another session with the same request, scope and options waits for the same search.
        other = self.background(self.reader('sother'), '--file', self.request())
        time.sleep(2)
        self.assertTrue(first.thread.is_alive() and other.thread.is_alive())
        folder, = self.folders()
        (self.scenario_folder / 'go').touch()
        code, text = first()
        self.assertEqual(code, 0, text)
        self.assertIn('Hits in the canon (1)\n\n- Small.sumTwo · ', self.whole(text))
        self.assertEqual(other(), (0, text))
        self.assertEqual((len(self.calls()), len(self.started)), (1, 1))  # one process did the work, once
        # Another request, another scope and another option are each another search.
        for more in (('--file', self.request('Something else.', 'else.md')), ('--file', self.request(), '--folder', 'Small.Sums'),
                     ('--file', self.request(), '--history')):
            self.assertEqual(self.command(self.searcher(), *more)[0], 0)
        self.assertEqual(len(self.folders()), 4)
        self.assertEqual((folder / 'worker.log').read_bytes(), b'')

    def test_searches_at_once_share_the_slots_of_the_instance(self):
        # Three searches, each in a process of its own, with `parallel` 2. Each search has three parts, the canon
        # and the work of two sessions, and its process reads two of them at a time (search.read_search_parts).
        # The only thing that keeps the processes from running more light sessions beside each other is the slot
        # a light session's reading holds while its CLI runs (search.read_joint), which the processes take from
        # one folder.
        self.configure(search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 2})
        self.unpublished()
        # Every light session waits for the file `go`, so that the test sees how many run beside each other
        # without depending on how fast a process starts on the machine.
        self.script([{'hold': 'go', 'answer': NOTHING}])
        commands = [(self.searcher(), '--file', self.request(f'Request {number}.', f'request-{number}.md')) for number in range(3)]
        waiting = [self.background(*arguments) for arguments in commands]
        running = self.scenario_folder / 'running'

        def beside():
            return len(list(running.iterdir())) if running.is_dir() else 0

        deadline = time.monotonic() + 50
        while beside() < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        # Two light sessions run beside each other, and further readings stand ready and find no slot: the
        # number stays at two.
        self.assertEqual(beside(), 2)
        time.sleep(3)
        self.assertEqual(beside(), 2)
        (self.scenario_folder / 'go').touch()
        for finished in waiting:
            self.assertEqual(finished()[0], 0)
        calls = self.calls()
        # The three searches have the same three parts. A part that several of them wait for at one time is read
        # once for all of them (search.read_joint), so there were at least three light sessions and at most nine,
        # and each question was asked of each part once, in a turn of its own.
        self.assertTrue(3 <= len({call['pid'] for call in calls}) <= 9, calls)
        self.assertEqual(len(calls), 9)
        # Two light sessions did run beside each other, and never more than two.
        self.assertEqual(max(call['beside'] for call in calls), 2)
        self.assertEqual(sorted(path.name for path in self.home.glob('slot-*.lock')), ['slot-0.lock', 'slot-1.lock'])
        for folder in self.folders():
            self.assertEqual([read_json(path)['ok'] for path in sorted(folder.glob('parts/*/outcome.json'))], [True] * 3)

    def test_with_one_turn_a_second_search_cuts_its_parts_while_the_light_session_of_the_first_runs(self):
        # The turn bounds the searches that read the research into memory at one time. A search gives it back
        # once it has cut its parts (search.search_work), so with `parallel` 1 a second search reads the research
        # while the light session of the first runs; the one slot keeps its own light session waiting.
        self.configure(search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 1})
        self.script([{'hold': 'go', 'answer': NOTHING}])
        first = (self.searcher(), '--file', self.request('Request 1.', 'request-1.md'))
        second = (self.searcher(), '--file', self.request('Request 2.', 'request-2.md'))
        one = self.background(*first)
        self.until(lambda: len(self.calls()) == 1)
        folder, = self.folders()
        self.assertTrue((folder / 'parts.json').is_file())
        # The process of the first search holds no turn while its light session runs.
        self.assertFalse(locked(self.home / 'turn-0.lock'))
        two = self.background(*second)
        self.until(lambda: any(path != folder and (path / 'parts.json').is_file() for path in self.folders()))
        # The second search waits for the same part, whose reading the first holds with the only slot: its
        # question stands beside the first's, and no second light session has started.
        self.until(lambda: len(self.entries()) == 2)
        time.sleep(2)
        self.assertFalse((self.scenario_folder / 'go').exists())
        self.assertEqual(len(self.calls()), 1)
        self.assertTrue(one.thread.is_alive() and two.thread.is_alive())
        # The turns are locks beside the slots, one for each search that may read the research at a time.
        self.assertEqual(sorted(path.name for path in self.home.glob('turn-*.lock')), ['turn-0.lock'])
        (self.scenario_folder / 'go').touch()
        for finished in (one, two):
            self.assertEqual(finished()[0], 0)
        # The second question came after the first reading had taken its questions, so it was read by itself.
        self.assertEqual(len(self.calls()), 2)

    def test_work_that_fails_is_reported_once_and_started_again_by_the_next_command(self):
        arguments = (self.searcher(), '--file', self.request())
        state = self.instance / 'runner' / 'state.json'
        kept = state.read_bytes()
        # The process cannot read the pipelines. The command itself reads the sessions and the jobs, to find the
        # pipeline of the session that asks (search.own_pipeline), and those are left in place.
        write_json(state, {key: value for key, value in read_json(state).items() if key != 'pipelines'})
        code, text = self.command(*arguments)
        self.assertEqual(code, 1, text)
        self.assertIn("the search ended with an error: KeyError: 'pipelines'. Repeat the search command to retry.",
                      json.loads(text)['error'])
        folder, = (path for path in self.folders())
        self.assertIn(b'KeyError', (folder / 'worker.log').read_bytes())
        state.write_bytes(kept)
        code, text = self.command(*arguments)
        self.assertEqual(code, 0, text)


class DescentTests(SearchCase):
    def writer(self, role='peer', sid='swriter'):
        """The session folder of a peer or an organizer, and its output folder, which is its candidate."""
        folder = self.reader(sid, role=role)
        (folder / 'output' / 'descriptions').mkdir(parents=True)
        return folder, folder / 'output'

    def describe(self, candidate, kind, name, text):
        path = canon_index.description_file(candidate, kind, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    def purposes(self, candidate, *items):
        write_json(candidate / 'descriptions' / 'purposes.json',
                   [{'target': target, 'purpose': purpose} for target, purpose in items])

    def peer(self):
        """A peer whose change adds the module Small.Sums.Four with its line."""
        session, output = self.writer()
        (output / 'lean' / 'Small' / 'Sums').mkdir(parents=True)
        (output / 'lean' / 'Small' / 'Sums' / 'Four.lean').write_text(
            module_text(theorem('sumFour', ': oddSum 4 = 16')), encoding='utf-8')
        self.describe(output, 'module', 'Small.Sums.Four', 'The value of the sum for four terms.\n')
        self.purposes(output, ('Small.Sums.Four', 'what the first four odd numbers  add up to'))
        return session, output

    def opens(self, *names_by_purpose):
        return answer(answers=[{'purpose': number, 'open': list(names)} for number, names in enumerate(names_by_purpose, 1)])

    def test_the_test_of_a_peers_module_line_passes_and_leaves_its_receipt(self):
        session, output = self.peer()
        self.script([{'system': 'BEGIN LEVEL', 'answer': self.opens(
            ['Small.Sums.Four', 'Small.Sums.Low', 'Small.Elsewhere', 'Small.Sums.Four'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        revision = replay(self.instance)['sequence']
        receipt = output / 'descriptions' / 'tests.json'
        self.assertEqual(text, f'''Blind descent test · revision {revision} · reader claude/sonnet at low effort

Passed (1)
- Small.Sums.Four at the level Small.Sums — purpose: what the first four odd numbers add up to — the reader chose: Small.Sums.Four and Small.Sums.Low

1 purpose: 1 passed, 0 failed, 0 not tested.
Receipt: {receipt}
''')
        line = 'The value of the sum for four terms.\n'
        # The receipt names the folder in which the test was taken, and the result there holds the same results.
        work, = self.home.glob('t-*')
        self.assertEqual(read_json(receipt), {
            'reader': {'model': 'claude/sonnet', 'effort': 'low'}, 'revision': revision, 'work': work.name,
            'results': [{'target': 'Small.Sums.Four', 'kind': 'module', 'text_sha': canon_index.text_sha(line),
                         'level': 'Small.Sums', 'purpose': 'what the first four odd numbers add up to',
                         'opened': ['Small.Sums.Four', 'Small.Sums.Low'], 'passed': True}]})
        self.assertEqual(read_json(work / 'result.json')['tests']['results'], read_json(receipt)['results'])
        self.assertEqual(read_json(work / 'request.json')['caller'], 'swriter')
        # The receipt is one that the check of a change accepts for this line as it stands.
        taken = canon_index.results_for(canon_index.test_results(output), 'module', 'Small.Sums.Four', line)
        self.assertEqual([result['passed'] for result in taken], [True])
        # What the reader was given: the level that holds the target, with the candidate's module beside the
        # canon's, names and descriptions only.
        call, = self.calls()
        self.assertTrue(call['system'].startswith(search.BLIND))
        self.assertTrue(call['system'].endswith('''
BEGIN LEVEL
The items directly inside the folder Small.Sums.

Modules

- Small.Sums.Four
  The value of the sum for four terms.
- Small.Sums.High
  Values of the sum for three terms.
- Small.Sums.Low
  Values of the sum for zero and two terms.
END LEVEL
'''))
        self.assertIn('BEGIN PURPOSES\n1. what the first four odd numbers add up to\nEND PURPOSES', call['request'])
        for below in ('sumFour', 'sumTwo', 'elements'):
            self.assertNotIn(below, call['system'])
        # Nothing else in the session's output changed, and the ledger has the line of the test.
        self.assertEqual(sorted(path.name for path in (output / 'descriptions').iterdir()),
                         ['modules', 'purposes.json', 'tests.json'])
        used, closing = self.ledger()
        self.assertEqual((used['kind'], used['key'], used['session'], used['light_sessions'], used['cost_usd'], 'read' in used),
                         ('descent-test', work.name, 'swriter', 1, 0.0125, False))
        self.assertEqual((closing['kind'], closing['key'], closing['light_sessions'], closing['read']),
                         ('descent-test', work.name, 0, {'revision': revision, 'levels': 1, 'purposes': 1, 'levels_not_read': 0}))
        # The level was read, so the file with its listing is kept no longer, and neither is the folder of its
        # light session. The outcome holds what the reader gave.
        self.assertEqual(read_json(next(self.home.glob('t-*/parts/01/outcome.json'))),
                         {'ok': True, 'answer': {'1': ['Small.Sums.Four', 'Small.Sums.Low', 'Small.Elsewhere',
                                                       'Small.Sums.Four']}})
        self.assertEqual(list(self.home.glob('t-*/parts/*/system.txt')), [])
        self.assertEqual(list(self.home.glob('t-*/parts/*/run-*')), [])
        # The same test again is not taken again: the same texts and purposes have the same result.
        self.assertEqual(self.command('descent-test', session, main=canon_tool_main), (code, text))
        self.assertEqual(len(self.calls()), 1)

    def test_a_test_is_taken_while_a_search_holds_the_only_turn(self):
        # A search holds a turn while it reads the research, and with `parallel` 1 there is one turn. The lock
        # taken here stands for such a search. The process of a test reads nothing of the research (search.work),
        # so it takes no turn, and its level is read meanwhile.
        self.configure(search={'model': 'claude/sonnet', 'effort': 'low', 'parallel': 1})
        session, _ = self.peer()
        self.script([{'system': 'BEGIN LEVEL', 'answer': self.opens(['Small.Sums.Four'])}])
        self.home.mkdir(parents=True, exist_ok=True)
        taken = []
        command = threading.Thread(
            target=lambda: taken.append(self.command('descent-test', session, main=canon_tool_main)))
        with InstanceLock(self.home / 'turn-0.lock', holder='search'):
            command.start()
            command.join(120)
            waiting = command.is_alive()
        command.join()  # a test that waited for the turn is taken once the turn is free
        self.assertFalse(waiting)
        self.assertEqual(taken[0][0], 0, taken[0][1])
        self.assertEqual(len(self.calls()), 1)

    def test_a_descent_listing_is_rebuilt_if_publication_intervenes(self):
        session, output = self.peer()
        initial = replay(self.instance)['sequence']
        levels_of = search.levels_of
        revisions = []

        def during_listing(instance, candidate, model):
            revisions.append(model['sequence'])
            if len(revisions) == 1:
                self.note('The sum grows by one odd number at a time.')
            return levels_of(instance, candidate, model)

        self.script([{'answer': self.opens(['Small.Sums.Four'])}])
        with patch.object(search, 'levels_of', side_effect=during_listing):
            code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertEqual(revisions, [initial, initial + 1])
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(read_json(output / 'descriptions' / 'tests.json')['revision'], initial + 1)

    def test_a_purpose_fails_when_the_reader_does_not_open_the_target_and_a_new_text_is_tested_anew(self):
        session, output = self.peer()
        self.script([{'system': 'BEGIN LEVEL', 'answer': self.opens(['Small.Sums.High', 'Small.Sums.Low'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        # The test was taken, so the command ends with 0. What the reader chose is in the text and the receipt.
        self.assertEqual(code, 0, text)
        self.assertIn('Failed (1)\n- Small.Sums.Four at the level Small.Sums — purpose: what the first four odd numbers add up to '
                      '— the reader chose instead: Small.Sums.High and Small.Sums.Low\n\n'
                      '1 purpose: 0 passed, 1 failed, 0 not tested.\n', text)
        result, = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual((result['opened'], result['passed']), (['Small.Sums.High', 'Small.Sums.Low'], False))
        # The line is written anew, so the test is taken anew, on the new text. The reader names the target
        # second, and every name it gives counts.
        self.describe(output, 'module', 'Small.Sums.Four', 'The sum of the first four odd numbers, which is sixteen.\n')
        self.script([{'system': 'which is sixteen', 'answer': self.opens(['Small.Sums.Low', 'Small.Sums.Four'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertIn('the reader chose: Small.Sums.Low and Small.Sums.Four\n', text)
        result, = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual((result['text_sha'], result['opened'], result['passed']),
                         (canon_index.text_sha('The sum of the first four odd numbers, which is sixteen.\n'),
                          ['Small.Sums.Low', 'Small.Sums.Four'], True))
        self.assertEqual(len(self.calls()), 2)
        # A reader that opens nothing fails the purpose as well.
        self.describe(output, 'module', 'Small.Sums.Four', 'Sixteen.\n')
        self.script([{'answer': self.opens([])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertIn('the reader chose instead: nothing\n', text)

    def test_an_item_named_without_the_name_of_its_level_before_it_is_that_item(self):
        # A reader often names an item by its last component alone. Every item of the level Small.Sums is that
        # name with one more component, so `Low` is Small.Sums.Low and `Four` is Small.Sums.Four. `Small.Four` is
        # no item of the level, as it stands or with the name of the level before it, and is left out.
        session, output = self.peer()
        self.script([{'system': 'BEGIN LEVEL', 'answer': self.opens(['Low', 'Small.Four', 'Four'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertIn('Passed (1)\n- Small.Sums.Four at the level Small.Sums — purpose: what the first four odd numbers '
                      'add up to — the reader chose: Small.Sums.Low and Small.Sums.Four\n', text)
        result, = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual((result['opened'], result['passed']), (['Small.Sums.Low', 'Small.Sums.Four'], True))

    def test_the_command_waits_for_the_test_however_long_it_takes(self):
        # The clock of search.py moves on an hour at every look (Leaping): a wait that ends at a deadline would
        # end at once.
        session, output = self.peer()
        self.script([{'system': 'BEGIN LEVEL', 'hold': 'go', 'answer': self.opens(['Small.Sums.Four'])}])
        self.addCleanup((self.scenario_folder / 'go').touch)
        started = []
        with patch.object(search, 'start', side_effect=lambda folder: started.append(Working(folder)) or started[-1]), \
                patch.object(search, 'time', Leaping()):
            finished = self.background('descent-test', session, main=canon_tool_main)
            self.until(lambda: len(self.calls()) == 1)
            time.sleep(1)
            self.assertTrue(finished.thread.is_alive(), 'the command stopped waiting')
            # The reading of the level holds a slot of the instance while its light session runs.
            self.assertTrue(locked(self.home / 'slot-0.lock'))
            (self.scenario_folder / 'go').touch()
            code, text = finished()
            started[0].thread.join(WORK_SECONDS)
        self.assertFalse(locked(self.home / 'slot-0.lock'))
        self.assertEqual(code, 0, text)
        self.assertIn('1 purpose: 1 passed, 0 failed, 0 not tested.\n', text)
        self.assertTrue((output / 'descriptions' / 'tests.json').is_file())

    def test_an_organizers_texts_are_laid_over_the_canons_and_each_level_has_its_own_reader(self):
        session, output = self.writer('organizer', 'sorganizer')
        self.describe(output, 'folder', 'Small.Sums', 'Base cases: the sum for small numbers of terms.\n\nBoundary: none of note.\n')
        self.describe(output, 'module', 'Small.Sums.Low', 'The sum for no terms and for two.\n')
        self.purposes(output, ('Small.Sums', 'a base case for an induction'), ('Small.Sums', 'the sum of three odd numbers'),
                      ('Small.Sums.Low', 'the empty sum'), ('Small.Sums', 'a value to test a conjecture against'))
        self.script([{'system': 'The top of the library Small.', 'answer': self.opens(
            ['Small.Sums'], ['Small.Steps', 'Small.Defs'], ['Small.Sums', 'Small.Steps', 'Small.Defs', 'Small.Root', 'Small.Sums'])},
                     {'system': 'directly inside the folder Small.Sums', 'answer': self.opens(['Small.Sums.Low'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertIn('4 purposes: 3 passed, 1 failed, 0 not tested.', text)
        results = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual([(result['target'], result['kind'], result['level'], result['passed']) for result in results],
                         [('Small.Sums', 'folder', 'Small', True), ('Small.Sums', 'folder', 'Small', False),
                          ('Small.Sums', 'folder', 'Small', True), ('Small.Sums.Low', 'module', 'Small.Sums', True)])
        self.assertEqual(results[2]['opened'], ['Small.Sums', 'Small.Steps', 'Small.Defs', 'Small.Root'])
        top, inside = sorted(self.calls(), key=lambda call: 'directly inside' in call['system'])
        self.assertTrue(top['system'].endswith('''
BEGIN LEVEL
The top of the library Small.

Folders

- Small.Steps
  Statements that pass from one number of terms to the next.
- Small.Sums
  Base cases: the sum for small numbers of terms.
  Boundary: none of note.

Modules

- Small.Defs
  The definition of the sum of the first odd numbers.
- Small.Root
  (no line yet)
END LEVEL
'''))
        self.assertIn('BEGIN PURPOSES\n1. a base case for an induction\n2. the sum of three odd numbers\n'
                      '3. a value to test a conjecture against\nEND PURPOSES', top['request'])
        self.assertIn('- Small.Sums.Low\n  The sum for no terms and for two.\n', inside['system'])
        self.assertNotIn(LINES['Small.Sums.Low'], inside['system'])

    def test_a_refusal_of_the_provider_is_recorded_as_unavailable_and_the_next_command_tests_again(self):
        session, output = self.peer()
        self.script([{'refuse': 'usage_limit'}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r'Not tested, recorded as unavailable \(1\)\n- Small\.Sums\.Four at the level Small\.Sums — purpose: '
                               r'what the first four odd numbers add up to — the provider refused this reader \(usage_limit\)')
        self.assertIn('1 purpose: 0 passed, 0 failed, 1 not tested. Repeat the command to retry '
                      'untested levels once the reader is available.\n'
                      'Untested levels: Small.Sums. `prepare` accepts a recorded unavailable result. Without a pass, '
                      '`index --due` lists the published description as untested unless the canon already marks '
                      'that text as tested.\n', text)
        result, = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual(result, {'target': 'Small.Sums.Four', 'kind': 'module', 'level': 'Small.Sums',
                                  'text_sha': canon_index.text_sha('The value of the sum for four terms.\n'),
                                  'purpose': 'what the first four odd numbers add up to', 'unavailable': 'usage_limit'})
        # The level was not read, so the file with its listing is kept, with the folder of the light session that
        # the provider refused; once it has been read, both go.
        kept, = self.home.glob('t-*/parts/*/system.txt')
        system = kept.read_text(encoding='utf-8')
        self.assertIn('\nBEGIN LEVEL\nThe items directly inside the folder Small.Sums.\n', system)
        self.assertEqual([path.name for path in kept.parent.glob('run-*')], ['run-1'])
        self.script([{'answer': self.opens(['Small.Sums.Four'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        result, = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual((result['opened'], result['passed']), (['Small.Sums.Four'], True))
        self.assertEqual(self.calls()[-1]['system'], system)
        self.assertFalse(kept.exists())
        self.assertEqual(list(kept.parent.glob('run-*')), [])
        self.assertTrue(read_json(kept.parent / 'outcome.json')['ok'])

    def test_a_level_that_was_read_is_not_read_again_when_the_same_command_has_another_level_read(self):
        session, output = self.writer('organizer', 'sorganizer')
        self.describe(output, 'folder', 'Small.Sums', 'Base cases of the sum.\n')
        self.describe(output, 'module', 'Small.Sums.Low', 'The sum for no terms and for two.\n')
        self.purposes(output, ('Small.Sums', 'a base case'), ('Small.Sums.Low', 'the empty sum'))
        # Two levels, each with a reader of its own. The reader of the top is had, and the CLI of the reader of
        # the level inside Small.Sums dies in every try.
        self.script([{'system': 'directly inside the folder Small.Sums', 'exit': 3},
                     {'system': 'The top of the library Small.', 'answer': self.opens(['Small.Sums'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, len(self.calls())), (0, 1 + search.LIGHT_TRIES), text)
        self.assertIn('2 purposes: 1 passed, 0 failed, 1 not tested.', text)
        # The same command again has the level read that was not read. The top keeps the outcome it has: its
        # reader is not asked again, and what it opened then is what counts now.
        self.script([{'answer': self.opens(['Small.Sums.Low'])}])
        with patch.object(search, 'write_text', wraps=search.write_text) as writes:
            code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertEqual([call.args[0].parent.name for call in writes.call_args_list
                          if call.args[0].name == 'system.txt'], ['02'])
        self.assertIn('2 purposes: 2 passed, 0 failed, 0 not tested.', text)
        later = self.calls()[1 + search.LIGHT_TRIES:]
        self.assertEqual(len(later), 1)
        self.assertIn('directly inside the folder Small.Sums', later[0]['system'])

    def test_a_reader_that_could_not_be_had_for_any_reason_leaves_a_record_and_the_command_does_not_fail(self):
        session, output = self.peer()
        row = {'target': 'Small.Sums.Four', 'kind': 'module', 'level': 'Small.Sums',
               'text_sha': canon_index.text_sha('The value of the sum for four terms.\n'),
               'purpose': 'what the first four odd numbers add up to'}
        # It speaks of no purpose, both times.
        self.script([{'answer': answer(answers=[])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, len(self.calls())), (0, 2), text)
        said = 'the reader returned an answer in the wrong format'
        self.assertIn('Not tested, recorded as unavailable (1)\n- Small.Sums.Four at the level Small.Sums — purpose: what '
                      f'the first four odd numbers add up to — {said}\n\n'
                      '1 purpose: 0 passed, 0 failed, 1 not tested. Repeat the command to retry '
                      'untested levels once the reader is available.\n'
                      'Untested levels: Small.Sums. `prepare` accepts a recorded unavailable result. Without a pass, '
                      '`index --due` lists the published description as untested unless the canon already marks '
                      'that text as tested.\n', text)
        self.assertEqual(read_json(output / 'descriptions' / 'tests.json')['results'], [{**row, 'unavailable': said}])
        # The reading that was not had gave its slot back.
        self.assertFalse(locked(self.home / 'slot-0.lock'))
        # The CLI dies in both tries of the next command: the same, with what happened as the reason.
        self.script([{'exit': 3}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, len(self.calls())), (0, 4), text)
        result, = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertIn('the Claude CLI exited with code 3 before answering this request', result['unavailable'])
        # The command given again when the reader can be had tests the level.
        self.script([{'answer': self.opens(['Small.Sums.Four'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, len(self.calls())), (0, 5), text)
        self.assertEqual(read_json(output / 'descriptions' / 'tests.json')['results'],
                         [{**row, 'opened': ['Small.Sums.Four'], 'passed': True}])

    def candidate_peer(self, sid='swriter'):
        """A peer whose change adds the module Small.Sums.Four with its record and its line: (its session
        folder, its output folder)."""
        session, output = self.writer(sid=sid)
        for name, content in (('lean/Small/Sums/Four.lean', module_text(theorem('sumFour', ': oddSum 4 = 16'))),
                              ('records/Small/sumFour.md', record_text('The first four odd numbers sum to sixteen.'))):
            (output / name).parent.mkdir(parents=True, exist_ok=True)
            (output / name).write_text(content, encoding='utf-8', newline='\n')
        write_json(output / 'change.json', {'title': 'Four terms', 'description': 'The sum at four terms.',
                                            'replace': [], 'questions': [], 'resolutions': []})
        self.describe(output, 'module', 'Small.Sums.Four', 'The value of the sum for four terms.\n')
        self.purposes(output, ('Small.Sums.Four', 'what the first four odd numbers add up to'))
        return session, output

    def prepared(self, session):
        """The exit code and the printed summary of `prepare`, by the command a session gives."""
        code, text = self.command('prepare', session, '--timeout', self.patience, main=canon_tool_main)
        return code, json.loads(text)

    def test_prepare_takes_the_receipt_of_a_test_that_ran_and_reports_what_its_reader_did_not_name(self):
        session, output = self.candidate_peer()
        receipt = output / 'descriptions' / 'tests.json'
        refusal = ('Invalid receipt in descriptions/tests.json: {}. Run descent-test to generate '
                   'a new receipt. Check its results, then run prepare again.')
        code, printed = self.prepared(session)
        self.assertEqual((code, printed['build']), (1, None))
        self.assertIn('1 distinct purpose for the blind descent test. The receipt covers 0 for the current text.',
                      printed['errors'][0])
        # A receipt that no test produced: the form the command writes, with a passed result, written by hand.
        row = {'target': 'Small.Sums.Four', 'kind': 'module', 'level': 'Small.Sums',
               'text_sha': canon_index.text_sha('The value of the sum for four terms.\n'),
               'purpose': 'what the first four odd numbers add up to', 'opened': ['Small.Sums.Four'], 'passed': True}
        write_json(receipt, {'reader': {'model': 'claude/sonnet', 'effort': 'low'}, 'revision': 1, 'results': [row]})
        self.assertEqual(self.prepared(session), (1, {**printed, 'errors': [
            refusal.format('the test ID or results are missing or invalid')]}))
        self.assertEqual(self.calls(), [])
        # The test that ran: its receipt is taken, and the candidate is built.
        self.script([{'answer': self.opens(['Small.Sums.Four'])}])
        self.assertEqual(self.command('descent-test', session, main=canon_tool_main)[0], 0)
        taken = read_json(receipt)
        self.assertEqual((taken['work'], taken['results']), (next(self.home.glob('t-*')).name, [row]))
        code, printed = self.prepared(session)
        self.assertEqual((code, printed['ok'], printed['added']), (0, True, ['Small.sumFour']), printed)
        # Its results changed by hand are not those of the test.
        write_json(receipt, {**taken, 'results': [{**row, 'purpose': 'another purpose'}]})
        self.assertEqual(self.prepared(session)[1]['errors'],
                         [refusal.format(f"the results differ from those recorded for test {taken['work']}")])
        # The same test taken for another session is another test, with a folder of its own. Its receipt is that
        # of a test that ran, and this session's `prepare` takes it as a session does that takes over the candidate
        # of another: no reader is asked again.
        other, other_output = self.candidate_peer('sother')
        self.script([{'answer': self.opens(['Small.Sums.Low'])}])
        self.assertEqual(self.command('descent-test', other, main=canon_tool_main)[0], 0)
        theirs = read_json(other_output / 'descriptions' / 'tests.json')
        missed = {**row, 'opened': ['Small.Sums.Low'], 'passed': False}
        self.assertEqual((theirs['results'], theirs['work'] != taken['work'], len(self.calls())), ([missed], True, 2))
        write_json(receipt, theirs)
        code, printed = self.prepared(session)
        # In their test the reader named another module. That refuses nothing and is reported with what it named.
        self.assertEqual((code, printed['ok'], printed['errors'], len(self.calls())), (0, True, [], 2), printed)
        self.assertEqual(printed['descent_reports'], [
            {'target': 'Small.Sums.Four', 'kind': 'module', 'level': 'Small.Sums',
             'purpose': 'what the first four odd numbers add up to', 'opened': ['Small.Sums.Low']}])
        # The command, given again, writes the session's own receipt from the test that was taken; nothing is read.
        self.assertEqual(self.command('descent-test', session, main=canon_tool_main)[0], 0)
        self.assertEqual((read_json(receipt), len(self.calls())), (taken, 2))
        code, printed = self.prepared(session)
        self.assertEqual((code, printed['ok'], 'descent_reports' in printed), (0, True, False), printed)
        # Published, the line stands as tested, with the revision of the canon it was prepared against, and the
        # map of when the modules came has the new module at this publication.
        self.publish(output)
        summary = canon_index.read_summary(self.instance)
        self.assertEqual(summary['modules']['Small.Sums.Four'],
                         {'text': 'The value of the sum for four terms.', 'revision': 1, 'published': 2, 'tested': True})
        self.assertEqual(summary['since'], {'Small.Defs': 0, 'Small.Root': 0, 'Small.Steps.Next': 1,
                                            'Small.Sums.Four': 2, 'Small.Sums.High': 1, 'Small.Sums.Low': 1})

    def test_one_purpose_given_three_times_is_one_test_of_a_folder_description(self):
        session, output = self.writer('organizer', 'sorganizer')
        write_json(session / 'input.json', {**read_json(session / 'input.json'),
                                            'task': {'batch': [], 'batch_frozen': True}})
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'description_revision': 0})
        write_json(output / 'change.json', {'title': 'The small cases described', 'description': 'What the folder holds.'})
        self.describe(output, 'folder', 'Small.Sums', 'Base cases: the sum for small numbers of terms.\n')
        self.purposes(output, *[('Small.Sums', 'a base case for an induction')] * 3)
        self.script([{'answer': self.opens(*[['Small.Sums']] * 3)}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        self.assertIn('3 purposes: 3 passed, 0 failed, 0 not tested.', text)
        code, printed = self.prepared(session)
        self.assertEqual((code, printed['errors']), (1, [
            'descriptions/folders/Small/Sums.md needs at least 3 distinct purposes for the blind descent test. '
            'The receipt covers 1 for the current text. In descriptions/purposes.json, give each purpose as '
            '{"target": "Small.Sums (folder)", "purpose": "..."}. Run descent-test.']))
        self.purposes(output, ('Small.Sums', 'a base case for an induction'), ('Small.Sums', 'the sum of three odd numbers'),
                      ('Small.Sums', 'a value to test a conjecture against'))
        self.assertEqual(self.command('descent-test', session, main=canon_tool_main)[0], 0)
        code, printed = self.prepared(session)
        self.assertEqual((code, printed['ok'], printed['errors']), (0, True, []))

    def test_a_folder_and_a_module_of_one_name_are_two_items_and_each_is_judged_by_its_own(self):
        session, output = self.writer()
        # The canon has the folder Small.Sums, and the peer's change brings a module of that name.
        (output / 'lean' / 'Small').mkdir(parents=True)
        (output / 'lean' / 'Small' / 'Sums.lean').write_text(
            module_text(theorem('sumAll', '(n : Nat) : oddSum n = n * n')), encoding='utf-8')
        self.describe(output, 'module', 'Small.Sums', 'The closed form of the sum, for every number of terms.\n')
        # A bare name that is both means the one the candidate describes, the module; a target can also say which.
        self.purposes(output, ('Small.Sums', 'the closed form'), ('Small.Sums (folder)', 'a base case'),
                      ('Small.Sums (module)', 'the general statement'))
        # The reader names the bare name, which is no item, and the folder; then the folder; then both.
        self.script([{'answer': self.opens(['Small.Sums', 'Small.Sums (folder)'], ['Small.Sums (folder)'],
                                           ['Small.Sums (module)', 'Small.Sums (folder)'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        results = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual([(result['target'], result['kind'], result['opened'], result['passed']) for result in results], [
            ('Small.Sums', 'module', ['Small.Sums (folder)'], False),
            ('Small.Sums', 'folder', ['Small.Sums (folder)'], True),
            ('Small.Sums', 'module', ['Small.Sums (module)', 'Small.Sums (folder)'], True)])
        self.assertIn('Passed (2)\n'
                      '- Small.Sums (folder) at the level Small — purpose: a base case — the reader chose: Small.Sums (folder)\n'
                      '- Small.Sums (module) at the level Small — purpose: the general statement — the reader chose: '
                      'Small.Sums (module) and Small.Sums (folder)\n\n'
                      'Failed (1)\n'
                      '- Small.Sums (module) at the level Small — purpose: the closed form — the reader chose instead: '
                      'Small.Sums (folder)\n\n'
                      '3 purposes: 2 passed, 1 failed, 0 not tested.\n', text)
        call, = self.calls()
        self.assertTrue(call['system'].endswith('''
BEGIN LEVEL
The top of the library Small.
A folder and a module share a name here. Keep the suffix (folder) or (module) when listing either one.

Folders

- Small.Steps
  Statements that pass from one number of terms to the next.
- Small.Sums (folder)
  Particular values of the sum of the first odd numbers, each computed outright.
  It serves as a stock of base cases.

Modules

- Small.Defs
  The definition of the sum of the first odd numbers.
- Small.Root
  (no line yet)
- Small.Sums (module)
  The closed form of the sum, for every number of terms.
END LEVEL
'''), call['system'])
        # A level without such a pair has no such sentence and shows every item under its bare name (the other tests).
        self.purposes(output, ('Small.Steps (module)', 'the passage to the next number of terms'))
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, json.loads(text)['error']), (1, 'descriptions/purposes.json, entry 1: the proposed '
                                                               'index has no module named Small.Steps.'))

    def test_a_bare_target_that_is_both_a_folder_and_a_module_gives_two_results_and_the_counts_say_so(self):
        # An organizer's change brings the module Small.Sums beside the folder of that name and describes both, so
        # the bare name means both (search.levels_of): the one purpose is tested on the two descriptions.
        session, output = self.writer('organizer', 'sorganizer')
        (output / 'rewrite' / 'lean' / 'Small').mkdir(parents=True)
        (output / 'rewrite' / 'lean' / 'Small' / 'Sums.lean').write_text(
            module_text(theorem('sumAll', '(n : Nat) : oddSum n = n * n')), encoding='utf-8')
        self.describe(output, 'module', 'Small.Sums', 'The closed form of the sum, for every number of terms.\n')
        self.describe(output, 'folder', 'Small.Sums', 'Particular values of the sum, each computed outright.\n')
        self.purposes(output, ('Small.Sums', 'the closed form'))
        # The reader names the module alone: the line of the module passes and the description of the folder fails.
        self.script([{'answer': self.opens(['Small.Sums (module)'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        results = read_json(output / 'descriptions' / 'tests.json')['results']
        self.assertEqual([(result['target'], result['kind'], result['passed']) for result in results],
                         [('Small.Sums', 'module', True), ('Small.Sums', 'folder', False)])
        # The three numbers count the results, and the line says how many they are beside the one purpose.
        self.assertIn('1 purpose, 2 results, since one or more purposes applied to both a folder and a module: '
                      '1 passed, 1 failed, 0 not tested.\n', text)

    def test_a_folder_description_whose_paragraphs_were_joined_is_another_text_and_is_tested_anew(self):
        session, output = self.writer('organizer', 'sorganizer')
        apart, joined = 'Base cases of the sum.\n\nA stock for inductions.\n', 'Base cases of the sum.\nA stock for inductions.\n'
        self.describe(output, 'folder', 'Small.Sums', apart)
        self.purposes(output, ('Small.Sums', 'a base case for an induction'))
        self.script([{'answer': self.opens(['Small.Sums'])}])
        self.assertEqual(self.command('descent-test', session, main=canon_tool_main)[0], 0)
        first = read_json(output / 'descriptions' / 'tests.json')
        # The two paragraphs joined into one: the reader is given the same listing, and the text is another.
        self.describe(output, 'folder', 'Small.Sums', joined)
        self.assertEqual(self.command('descent-test', session, main=canon_tool_main)[0], 0)
        second = read_json(output / 'descriptions' / 'tests.json')
        one, two = self.calls()
        self.assertEqual(one['system'], two['system'])
        self.assertNotEqual(first['work'], second['work'])
        self.assertEqual((first['results'][0]['text_sha'], second['results'][0]['text_sha']),
                         (canon_index.text_sha(apart), canon_index.text_sha(joined)))
        self.assertEqual(len(canon_index.results_for(canon_index.test_results(output), 'folder', 'Small.Sums', joined)), 1)

    def test_the_modules_that_an_organizers_change_deletes_do_not_stand_in_the_level(self):
        session, output = self.writer('organizer', 'sorganizer')
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'delete': ['Small.Sums.High', 'Small.Steps.Next']})
        self.describe(output, 'module', 'Small.Sums.Low', 'The sum for no terms and for two.\n')
        self.describe(output, 'folder', 'Small.Sums', 'Base cases of the sum.\n')
        self.purposes(output, ('Small.Sums.Low', 'the empty sum'), ('Small.Sums', 'a base case'))
        self.script([{'system': 'The top of the library Small.', 'answer': self.opens(['Small.Sums'])},
                     {'system': 'directly inside the folder Small.Sums', 'answer': self.opens(['Small.Sums.Low'])}])
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual(code, 0, text)
        top, inside = sorted(self.calls(), key=lambda call: 'directly inside' in call['system'])
        # The deleted module is no item of its level, and the folder whose only module is deleted is no item of the top.
        self.assertTrue(inside['system'].endswith('\nBEGIN LEVEL\nThe items directly inside the folder Small.Sums.\n\n'
                                                  'Modules\n\n- Small.Sums.Low\n  The sum for no terms and for two.\nEND LEVEL\n'))
        self.assertNotIn('Small.Steps', top['system'])
        self.assertIn('- Small.Sums\n  Base cases of the sum.\n', top['system'])
        self.purposes(output, ('Small.Sums.High', 'the sum of three odd numbers'))
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, json.loads(text)['error']), (
            1, 'descriptions/purposes.json, entry 1: this change deletes module Small.Sums.High. '
               'Choose a target that will still appear in the index.'))
        # A folder of the canon whose every module the change deletes is refused in the same words, under
        # its bare name and where the target says that the folder is meant.
        for target in ('Small.Steps', 'Small.Steps (folder)'):
            self.purposes(output, (target, 'a step from one number of terms to the next'))
            code, text = self.command('descent-test', session, main=canon_tool_main)
            self.assertEqual((code, json.loads(text)['error']), (
                1, 'descriptions/purposes.json, entry 1: this change removes every module under Small.Steps. '
                   'The folder will disappear from the index.'),
                target)
        # As a module the name was never in the canon, and it is refused as every unknown name is.
        self.purposes(output, ('Small.Steps (module)', 'a step from one number of terms to the next'))
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, json.loads(text)['error']), (1, 'descriptions/purposes.json, entry 1: the proposed '
                                                               'index has no module named Small.Steps.'))
        # A name in `delete` that the canon does not have is refused as every unknown name is.
        write_json(output / 'organization.json', {**PASS, 'batch': [], 'delete': ['Small.Sums.High', 'Small.Sums.Never']})
        self.purposes(output, ('Small.Sums.Never', 'what never was'))
        code, text = self.command('descent-test', session, main=canon_tool_main)
        self.assertEqual((code, json.loads(text)['error']), (1, 'descriptions/purposes.json, entry 1: the proposed '
                                                               'index has no module or folder named Small.Sums.Never.'))

    def test_what_cannot_be_tested_is_refused_in_plain_words(self):
        session, output = self.peer()
        def refused(said, arguments=None, main=canon_tool_main):
            code, text = self.command(*(arguments or ('descent-test', session)), main=main)
            self.assertEqual(code, 1, text)
            self.assertIn(said, json.loads(text)['error'])

        self.purposes(output, ('Small.Sums.Five', 'the sum of five terms'))
        refused('entry 1: the proposed index has no module or folder named Small.Sums.Five.')
        self.purposes(output, ('Small.Root', 'the statement the research is about'))
        refused('entry 1: Small.Root has no description to test. The description belongs in '
                'descriptions/modules/Small/Root.md. A peer can supply it only for a new module. '
                'If you’re a peer testing a folder or an existing module, omit this purpose and '
                'note the missing description for the organizer in your change description.')
        write_json(output / 'descriptions' / 'purposes.json', [{'target': 'Small.Sums.Four'}])
        refused('entry 1: supply exactly two nonempty strings, "target" and "purpose".')
        write_json(output / 'descriptions' / 'purposes.json', [])
        refused('descriptions/purposes.json must contain a nonempty array of objects')
        (output / 'descriptions' / 'purposes.json').write_text('[{"target": ', encoding='utf-8')
        refused('descriptions/purposes.json is not JSON (')
        (output / 'descriptions' / 'purposes.json').unlink()
        refused('purposes.json is missing.')
        refused('a peer or an organizer', arguments=('descent-test', self.searcher()))
        refused('works in the session folder of a peer or an organizer', arguments=('descent-test', self.instance))
        # The operator's own command takes none of the options of a search beside it.
        for more in (('--file', self.request()), ('--folder', 'Small.Sums'), ('--history',)):
            refused('--descent-test takes --model, --effort and --out only',
                    arguments=(self.instance, '--descent-test', output, *more), main=search.main)
        self.assertEqual(self.calls(), [])

    def test_the_operator_tests_the_descriptions_of_a_folder_outside_the_instance(self):
        candidate, out = self.root / 'described', self.root / 'kept'
        self.describe(candidate, 'module', 'Small.Root', 'The statement the research is to settle.\n')
        self.purposes(candidate, ('Small.Root', 'the root statement'))
        self.script([{'answer': self.opens(['Small.Root'])}])
        code, text = self.command(self.instance, '--descent-test', candidate, '--out', out, '--effort', 'medium')
        self.assertEqual(code, 0, text)
        self.assertIn('reader claude/sonnet at medium effort', text)
        self.assertEqual(read_json(candidate / 'descriptions' / 'tests.json')['results'][0]['passed'], True)
        self.assertFalse(self.home.exists())
        self.assertTrue(any(path.name.startswith('t-') for path in out.iterdir()))
        other = self.root / 'other'
        shutil.copytree(self.instance, other, ignore=shutil.ignore_patterns('.git', 'sessions'))
        (other / 'sessions').mkdir()
        receipt = candidate / 'descriptions/tests.json'
        first = read_json(receipt)['work']
        for instance in (other, self.instance):
            code, text = self.command(instance, '--descent-test', candidate, '--out', out, '--effort', 'medium')
            self.assertEqual(code, 0, text)
            key = read_json(receipt)['work']
            self.assertEqual(read_json(out / key / 'request.json')['instance'], str(instance.resolve()))
            self.assertEqual(first == key, instance == self.instance)

    def test_the_operator_is_told_which_results_describe_can_verify(self):
        candidate = self.root / 'described'
        self.describe(candidate, 'module', 'Small.Root', 'The statement the research is to settle.\n')
        self.purposes(candidate, ('Small.Root', 'the root statement'))
        self.script([{'answer': answer(answers=[])}])
        code, text = self.command(self.instance, '--descent-test', candidate)
        self.assertEqual((code, len(self.calls())), (0, 2), text)
        # A direct operator publication can carry evidence from this instance.
        self.assertIn('1 purpose: 0 passed, 0 failed, 1 not tested. Repeat the command to retry '
                      'untested levels once the reader is available.\n'
                      'Untested levels: Small. Test each target listed as unavailable before publishing its description. '
                      'The describe command can verify results saved in this instance only.\n'
                      f"Receipt: {candidate.resolve() / 'descriptions' / 'tests.json'}\n", text)
        self.assertNotIn('`prepare`', text)
        self.assertNotIn('index --due', text)
        result, = read_json(candidate / 'descriptions' / 'tests.json')['results']
        self.assertEqual(result['unavailable'], 'the reader returned an answer in the wrong format')


if __name__ == '__main__':
    unittest.main()
