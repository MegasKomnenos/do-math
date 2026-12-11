"""Turn a finished do-math research into a package under solved/.

    python finalize.py <instance> --name <name> [--config <file>]

<instance> is a finished do-math instance whose root is proved formally. The package ends as
<repository>/solved/<name>/, where <repository> is the repository that holds this skill. The run keeps
everything that is not the package in <repository>/.skill-workspace/finalize-<name>/, and started again
with the same arguments it continues the run that this folder holds. It asks nothing while it runs.

Exit codes: 0 the package is in place; 1 the command refused before any work; 2 a stage could not
meet its exit condition, and report.md in the work folder says which and why.

This program conducts: it holds the order of the stages and their exit checks, and no session decides
either. A step writes into folders of its own, records the hashes of its products in state.json when
its exit check has passed, and compares the hash of every product it reads before it reads it. What
needs no session is in package.py; the sessions are launched as the paper command launches them
(command_sessions.Sessions), from the instruction files under <skill>/finalize/.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

import canon
from canon import CanonError, module_file, name_path, parse_record
from command_sessions import Held, Sessions, Stop, Unmade, Unusable, alone, collapsed, interrupt_on_termination, is_text
import depmap
import knowledge
# At the head like the others: a run holds for hours the modules it loaded at its start, and one first loaded
# in the middle of a run would come from the skill's files as they have become.
from lean_broker import Paths, broker_alive, end_brokers, launch_broker, link_or_copy
import package
import paper
from paper import produce
from package import write_json, write_text  # they make a file's folder and write its lines with LF ends
from runtime_support import (contain_session_processes, first_commit, git, popen_options, read_json, remove_tree,
                             rename_directory)
from settings import load_settings, validate

RUNTIME = Path(__file__).resolve().parent
SKILL = RUNTIME.parent
REPOSITORY = Path(__file__).resolve().parents[4]
NAME = re.compile(r'[a-z0-9][a-z0-9-]*')
PART_ID = re.compile(r'[a-z0-9][a-z0-9-]*')
PLACEHOLDER = re.compile(r'\{\{([a-z_]+)\}\}')
# The sections of finalize/common.md that concern the library's Lean files, and the instructions whose sessions
# work on the history, on the README or on the finished package: their prompts carry the common text without
# those sections. Of the other instructions, those whose step writes Lean are the only ones that compile, and the
# only ones given more of these sections than the first.
LEAN_SECTIONS = ('Reading the imported library', 'Compiling', 'What every Lean file of the library keeps')
WITHOUT_LEAN = ('history-write', 'history-read', 'readme-write', 'package-read')
COMPILING = ('selection', 'restore', 'simplify', 'arrange', 'foldback')
FINDING_KINDS = ('hypothesis', 'conclusion', 'comment', 'other')
# What the entry of a cited work holds for each sentence of a record that cites it (bring_records): the record, the
# sentence, the place in the work, and the words of the work at that place as they were read.
ATTRIBUTION = ('declaration', 'sentence', 'place', 'quote')
# How much of a cited work was opened where that was less than the full text, as decisions.md and report.md say it
# (partly_opened). The entry of the work gives it under "opened": `parts` or `abstract`.
PARTLY_OPENED = {'parts': 'parts of it', 'abstract': 'the abstract only'}
KEPT_AT_END = ('report.md', 'decisions.md', 'log.json')
# Why a record is written again although its declaration did not change (records_again).
DISAGREES = 'its statement in words says something that its Lean statement does not'
# Why a record is written again after the check of the sources (bring_records).
UNSOURCED = 'the source that its header named was taken out'
BUILD_SECONDS = 10      # one wait for a build before the broker is looked at again
BROKER_SECONDS = 5      # how often the run looks whether its broker is alive


class Refusal(Exception):
    """The command does not begin; the message says why."""


class Halt(Exception):
    """A step could not meet its exit condition; the run stops here and continues here when started again."""

    def __init__(self, step, message, todo=None):
        super().__init__(message)
        self.step, self.message, self.todo = step, message, todo


class Changed(ValueError):
    """Something a step accepted is no longer what was accepted. It stops the run and discards nothing."""


def default_config():
    return {'authors': [], 'licence': 'CC-BY-4.0',
            'human_review': {'status': 'none', 'reviewers': [], 'notes': ''}, 'parallel': 8, 'tex': None}


def load_config(path):
    """The configuration of a run: the defaults with what the file gives; a key the command does not know is refused."""
    config = default_config()
    if path is None:
        return config
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as error:
        raise Refusal(f'the configuration {path} cannot be read: {error}')
    if not isinstance(raw, dict):
        raise Refusal('the configuration is a JSON object')
    unknown = sorted(set(raw) - set(config))
    if unknown:
        raise Refusal('unknown configuration key: ' + ', '.join(unknown))
    config.update(raw)
    authors = config['authors']
    if not isinstance(authors, list) or not all(
            isinstance(a, dict) and is_text(a.get('name')) and not set(a) - {'name', 'address', 'email', 'orcid', 'github'}
            and all(is_text(value) for value in a.values()) for a in authors):
        raise Refusal('"authors" is a list of objects with "name" and optionally "address", "email", "orcid", "github", '
                      'each a text that is not empty')
    if not is_text(config['licence']):
        raise Refusal('"licence" is an SPDX identifier')
    review = config['human_review']
    # The README names the reviewers in one sentence (package.readme_text), so each of them is a name in words.
    if (not isinstance(review, dict) or set(review) - {'status', 'reviewers', 'notes'} or not is_text(review.get('status'))
            or not isinstance(review.get('reviewers', []), list) or not all(map(is_text, review.get('reviewers', [])))
            or not isinstance(review.get('notes', ''), str)):
        raise Refusal('"human_review" is an object with "status", "reviewers" (a list of names) and "notes"')
    config['human_review'] = {'status': review['status'], 'reviewers': list(review.get('reviewers', [])),
                              'notes': review.get('notes', '')}
    if type(config['parallel']) is not int or config['parallel'] < 1:
        raise Refusal('"parallel" is the number of sessions that run at once, at least 1')
    if config['tex'] is not None and not (isinstance(config['tex'], list) and config['tex']
                                          and all(is_text(word) for word in config['tex'])):
        raise Refusal('"tex" is the TeX command as an array, or null')
    return config


def tree(prefix, folder, only=None):
    """The files of a folder for a session, by their path under `prefix`; `only` names the entries of the folder to take."""
    found = {}
    for relative, path in package.files_under(folder).items():
        if only is None or relative.split('/')[0] in only:
            found[prefix + relative] = path.read_bytes()
    return found


def as_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def run_settings(settings, parallel):
    """The settings.json of the work folder: the instance's reduced settings, with the sessions of this run.

    The run's compile service reserves memory for each AI session that may run at one time, and it counts them
    from `max_sessions` and `subinstances` (runtime_support.allowed_sessions). The instance's values count the
    sessions of its research. This run has `parallel` at the most, those of its runs of the paper command
    included, and no subinstance."""
    return {**settings, 'max_sessions': parallel, 'subinstances': {**settings['subinstances'], 'max': 0}}


def given_digest(prompt, files):
    """One identity for what a session is given: its prompt and its files."""
    digest = hashlib.sha256(prompt.encode('utf-8'))
    for name in sorted(files):
        content = files[name]
        digest.update(name.encode('utf-8') + b'\0'
                      + hashlib.sha256(content if isinstance(content, bytes) else content.encode('utf-8')).digest())
    return digest.hexdigest()


def partly_opened(rows, uses):
    """The works that the paper cites in the place of a proof, or of a part of one, and that were not opened in full.

    `rows` are the verified entries of sources.json, and `uses` pairs of the key of such a work and the declaration
    it is cited for. A work is left out when one of its entries says that the full text was opened. Each other is
    named with how much of it was opened, with its declarations: what sources.json says of it goes with the work
    folder, so the decisions and the report name it in these words."""
    in_full = {row['key'] for row in rows if row.get('opened') == 'full'}
    opened = {row['key']: row.get('opened') for row in rows}
    found = {}
    for key, declaration in sorted(uses):
        if key not in in_full:
            how = PARTLY_OPENED.get(opened.get(key), 'not recorded')
            found.setdefault(f'{key} (opened: {how})', []).append(f'`{declaration}`')
    return found


class Run:
    """One run of the command: its work folder, its state, its sessions and its compile service."""

    def __init__(self, instance, name, config):
        self.instance, self.name, self.config = Path(instance).resolve(), name, config
        self.work = REPOSITORY / '.skill-workspace' / ('finalize-' + name)
        self.solved = REPOSITORY / 'solved' / name
        self.package = self.work / 'package'
        self.lock = threading.RLock()
        self.gate = threading.BoundedSemaphore(config['parallel'])
        self.ending = threading.Event()
        self.broker_lock, self.broker_attempt = threading.Lock(), float('-inf')
        self.state = self.sessions = self.settings = None

    # -- state, products and steps ----------------------------------------------------------------------

    def path(self, relative):
        return self.work / relative

    def save(self):
        with self.lock:
            write_json(self.work / 'state.json', self.state)

    def recorded(self, relative):
        """The hash that the step which wrote a product recorded for it, or None when no step has finished it."""
        with self.lock:
            for step in self.state['steps'].values():
                if relative in step['products']:
                    return step['products'][relative]
        return None

    def step(self, sid, reads, writes, work, keep=(), decides=True):
        """One step: its inputs compared with what their steps left, its own folders cleared, its work, its record.

        A step that has an entry in state.json has passed its exit check and is not made again. `work`
        returns when the exit check has passed and raises otherwise. Where it returns values of the
        state (the main theorem, after the selection and after the arrangement, and what the records of
        step 6, the comparison of the draft and the final check collected for the report), they are entered
        together with the step: a state that another thread saves while the step is under way does not
        hold them, so a step that is entered again starts from the state it started from. `keep` names
        the products that are not cleared when the step is entered again, for a step that continues
        what it has on disk.

        A step that is entered again is made again from its start, so what its earlier start wrote into
        decisions.md goes: the state keeps the length of that file as the step first found it, and the
        file is cut back to that length. The steps of the library, the paper and the documents follow one
        another, so what stands after that length is this step's. Stage 3 runs beside them and decides
        nothing; its steps are given `decides=False` and leave the file as it is."""
        with self.lock:
            if sid in self.state['steps']:
                return
            if decides:
                path = self.work / 'decisions.md'
                text = path.read_text(encoding='utf-8') if path.is_file() else ''
                began = self.state.setdefault('decided', {}).setdefault(sid, len(text))
                if len(text) > began:
                    write_text(path, text[:began])
                self.save()
        try:
            for relative in reads:
                known = self.recorded(relative)
                if known is None:
                    raise Stop(f'the product {relative} has no entry in state.json: the step that writes it has not '
                               'passed its exit check')
                if not self.path(relative).exists() or package.product_hash(self.path(relative)) != known:
                    raise Stop(f'the product {relative} is not what the step that wrote it left: its hash differs from '
                               'the one in state.json. A product is written once: put it back as it was. A run whose '
                               'product cannot be put back is abandoned by removing its work folder, after which the '
                               'command starts anew')
            for relative in writes:
                target = self.path(relative)
                if relative in keep or not target.exists():
                    continue
                remove_tree(target) if target.is_dir() else target.unlink()
            self.sessions.event('step', step=sid)
            found = work()
            record = {'products': {relative: package.product_hash(self.path(relative)) for relative in writes
                                   if self.path(relative).exists()},
                      'read': {relative: self.recorded(relative) for relative in reads}}
        except (Stop, CanonError, OSError, ValueError, RuntimeError) as error:
            self.sessions.event('check', check='exit check of ' + sid, problems=[str(error)])
            raise Halt(sid, str(error), getattr(error, 'todo', None))
        except Exception:
            raise Halt(sid, 'the program failed in this step:\n' + traceback.format_exc())
        with self.lock:
            self.state.update(found or {})
            self.state['steps'][sid] = record
            self.save()
        self.sessions.event('check', check='exit check of ' + sid, problems=[])

    def decide(self, stage, text):
        """One choice, with its reason, appended to decisions.md."""
        with self.lock:
            path = self.work / 'decisions.md'
            before = path.read_text(encoding='utf-8') if path.is_file() else '# Decisions of the run\n'
            write_text(path, before + f'\n## {stage}\n\n{text.strip()}\n')

    # -- sessions ---------------------------------------------------------------------------------------

    def prompt(self, instruction, names=None):
        """`finalize/common.md` followed by the instruction file, with every `{{name}}` replaced.

        An instruction of WITHOUT_LEAN is given the common text without its LEAN_SECTIONS, and any other
        instruction that is not of COMPILING with the first of them alone. A section runs from its heading
        to the next line that begins with `## `."""
        folder = SKILL / 'finalize'
        common = package.read_text(folder / 'common.md')
        left_out = LEAN_SECTIONS if instruction in WITHOUT_LEAN else () if instruction in COMPILING else LEAN_SECTIONS[1:]
        if left_out:
            common = re.sub(r'^## (?:' + '|'.join(map(re.escape, left_out)) + r')\n.*?(?=^## |\Z)', '',
                            common, flags=re.M | re.S)
        text = common + '\n' + package.read_text(folder / (instruction + '.md'))
        source = self.settings['lean']['cwd']
        values = {'work': self.work.as_posix(), 'skill': SKILL.as_posix(), 'python': Path(sys.executable).as_posix(),
                  'library': self.library, 'root': self.root, 'main': self.state.get('main') or '',
                  'imported_source': source if source else
                  'There is none: the library imports nothing beyond what Lean itself brings.',
                  'expect_mb': str(self.expect_mb),
                  'allowed_axioms': ', '.join(f'`{axiom}`' for axiom in self.allowed) or 'none', **(names or {})}

        def value(match):
            if match[1] not in values:
                raise Stop(f'{instruction}.md uses {{{{{match[1]}}}}}, a name the command does not give')
            return values[match[1]]

        return PLACEHOLDER.sub(value, text)

    def task(self, kind, files, read, model, label=None, names=None, servers=None, check=None):
        """One task of a session: launched until `read` accepts its output, and not launched again once it was accepted.

        The accepted output is hashed and entered in state.json with the identity of what the session
        was given. When the run is started again and gives the task the same prompt and files, the
        output is read from its folder; an accepted output that has changed since stops the run.

        `check` says, for a task that is a check of what the run has made, what the check is, in the
        words of a report. When a safeguard of the AI system stopped every session of such a task, it
        is recorded as not done and None is returned (Sessions.session); nothing is entered as
        accepted, so a run that makes the step again tries the check again. A task without `check`
        makes something the run needs, and the run stops when every session of it was stopped."""
        prompt = self.prompt(kind, names)  # the kind of a task is the name of its instruction file
        given = given_digest(prompt, files)
        key = kind + (':' + label if label else '')
        with self.lock:
            kept = self.state['accepted'].get(key)
        if kept and kept['given'] == given:
            output = self.work / kept['folder'] / 'output'
            if not output.is_dir() or canon.tree_hash(output) != kept['hash']:
                raise Changed(f"the accepted output of the session {kept['folder']} is not what was accepted: its hash "
                              'differs from the one in state.json')
            try:
                return read(output)
            except Unusable as error:
                raise Changed(f"the accepted output of the session {kept['folder']} is no longer usable: {error}")
        found = {}

        def reading(output):
            result = read(output)
            found['output'] = output
            return result

        result = self.sessions.session(kind, prompt, files, reading, model, section=label, servers=servers,
                                       check={None: check} if check else None)
        if result is None and check:
            return None
        with self.lock:
            self.state['accepted'][key] = {'given': given, 'hash': canon.tree_hash(found['output']),
                                           'folder': found['output'].parent.relative_to(self.work).as_posix()}
            self.save()
        return result

    def not_done(self):
        """The checks that were not made, each named in words: those of the run and of its two runs of the paper command.

        A safeguard of the AI system stopped every session that had such a check (Sessions.session).
        Each of the three keeps its list in the file not-done.json of its folder."""
        entries = list(self.sessions.undone)
        for name in ('draft', 'paper'):
            path = self.work / name / 'not-done.json'
            entries += read_json(path) if path.is_file() else []
        return [entry['what'] for entry in entries]

    def discardable(self, what, work):
        """A simplification: when its sessions leave nothing usable it is discarded and the fact recorded.

        Returns what `work` returns, or None when the part was discarded. A part is discarded for what
        its sessions wrote and for nothing else (Unmade). Whatever else stops the task stops the run: an
        instruction file with a name the command does not give, a session that could not be started or
        that a safeguard stopped every time, sessions whose CLI ended with an error before they wrote
        anything (Unmade.died), a session that its provider refused through every wait (Refused), an
        interruption of the command. The same command, started again, tries the part again."""
        try:
            return work()
        except Unmade as error:
            if error.died:
                raise
            self.decide(what, f'Discarded; that part of the library keeps the form it had. The reason: {error}')
            return None

    def paper_main(self):
        """The main result of the paper when it is not the root: the theorem the selection built the package around.

        The paper command takes the declaration that settles the root as its main result unless it is given
        another. Where the selection chose a stronger theorem, the paper states that theorem first and the
        root as its corollary."""
        return self.state['main'] if self.state['main'] != self.root else None

    def proof_account(self, index):
        """The selection's account of the chosen proof, for a library that has the given index.

        The account names elements between backticks, by their names in the research's library, and the
        arrangement may rename them. The README's writer takes the names of declarations from the account
        alone, so each renamed name is given its new one, as in the records (package.follow_renames). The
        steps that simplify, arrange and fold back can also remove such an element, or give it another name
        of which no table tells. The names of the research that the library no longer has are therefore
        listed in a last paragraph."""
        account = package.with_new_names(read_json(self.work / 'lib' / '0-selected' / 'decision.json')['account'],
                                         read_json(self.work / 'lib' / '4-arranged' / 'renames.json'))
        research = canon.read_index(self.work / 'source' / 'canon' / 'index.json')['entries']
        gone = sorted({name for name in package.BACKTICKED.findall(account)
                       if name in research and name not in index['entries']})
        return account.strip() + ('\n\nThe library no longer has these declarations under the names that the account '
                                  'above gives them: ' + ', '.join(f'`{name}`' for name in gone) + '.' if gone else '') + '\n'

    def paper_run(self, view, out, **options):
        """The paper command in this process, on a view, with the run's bound on sessions; returns its exit code.

        A folder that holds a run of the paper command is continued as that command continues it. A run
        that was stopped, or whose last end is a failure, is resumed. A run that came to its end without
        open findings is done, and nothing is launched for it.

        A run that comes to its end with findings left open, now or before this command was started
        again, is not left to a person: `paper.close_open` restates the statements that still differ
        from their elements and takes out the passages that no element covers, and the run ends anew.

        A manuscript that fails its machine checks or its typesetting after their repairs ends this
        call with the exit code 2, and the next start reads from the log where it failed
        (`paper.typeset_untried`). Where a pass over the finished manuscript left it failing, as the
        closing pass can, its readings and its comparisons stand: the manuscript is kept,
        `paper.typeset_only` makes the machine checks and the typesetting once more, and what that
        pass leaves open is closed as above. Where that pass failed as well, and where the run that
        wrote the manuscript failed, nothing takes the manuscript up: the folder is deleted, and the
        paper is written anew."""
        out = Path(out)

        def log():
            return read_json(out / 'log.json') if (out / 'log.json').is_file() else []

        found = log()
        ended, code = paper.last_end(found), None
        if ended is not None and ended['status'] != 'open_findings':
            return 0 if ended['status'] in ('complete', 'draft') else 3
        if paper.typeset_untried(found):
            code = paper.typeset_only(view, out, self.config['tex'], None, self.config['parallel'], gate=self.gate)
        elif ended is not None and paper.left_failing(ended):
            remove_tree(out)
            ended = None
        if ended is None:
            resume = (out / 'materials.json').is_file()
            if out.exists() and not resume:
                remove_tree(out)
            code = produce(view, out, tex=self.config['tex'], parallel=self.config['parallel'], resume=resume,
                           gate=self.gate, **options)
        if code is not None:
            # A pass was made now. Unless it left findings open that the closing pass acts on, its exit code stands.
            ended = paper.last_end(log())
            if code != 2 or ended is None or ended['status'] != 'open_findings' or paper.left_failing(ended):
                return code
        return paper.close_open(view, out, self.config['tex'], None, self.config['parallel'], gate=self.gate)

    # -- compiling --------------------------------------------------------------------------------------

    def ensure_broker(self):
        """Start the run's Lean broker when none is alive, and none once the run is ending."""
        paths = Paths(self.work)
        with self.broker_lock:
            if (self.ending.is_set() or broker_alive(paths)
                    or time.monotonic() - self.broker_attempt < BROKER_SECONDS):
                return
            self.broker_attempt = time.monotonic()
            launch_broker(paths)

    def watch_broker(self):
        """Sessions compile through the broker while the program waits for them, so it is looked after all the time."""
        while not self.ending.wait(BROKER_SECONDS):
            try:
                self.ensure_broker()
            except OSError:
                pass

    def stop_broker(self):
        """End the run's broker: the one whose receipt is alive, and any that this command started.

        A broker writes its receipt some seconds after it was started. A run that stops within those
        seconds finds no receipt, so it ends what this command started for the work folder as well:
        by the watcher, before a build, or by the client inside a build. With `ending` set and the
        lock taken, a start by the watcher that was under way has returned and none follows."""
        self.ending.set()
        with self.broker_lock:
            end_brokers(Paths(self.work))

    def library_ok(self, label, base=None, files=None, replace=None, delete=(), extract=False, records=None,
                   keep=None, modules=None, onto=None, whole=True):
        """The exit check of every step that writes Lean, on a library put together in stage/<label>/lean.

        The library is the folder `base`, or exactly `files` (path to text), with `replace` written
        over it and `delete` removed. Checked: every file is a module of the library, of at most 10,000
        lines; each definition module has its first bytes; the build of all modules through the run's broker
        succeeds. With `extract` the build includes the extraction, and the index is checked: the root's
        statement, complete proofs from the allowed axioms, names that differ only in case, and
        `canon.check_applied` with an empty record for every element. `records` are the records whose
        claims of another proof the extraction asks Lean about. `modules` with `onto` extracts only
        those modules into the index `onto`, and without `whole` the checks of the index are left to
        the caller, who has a library in which not every theorem is proved. With `keep` the library is
        left in that folder. Returns (problems, index)."""
        stage = self.work / 'stage' / label / 'lean'
        if stage.parent.exists():
            remove_tree(stage.parent)
        if base is not None:
            shutil.copytree(base, stage)
        stage.mkdir(parents=True, exist_ok=True)
        for relative, text in {**(files or {}), **(replace or {})}.items():
            write_text(stage / relative, text)
        for relative in delete:
            (stage / relative).unlink(missing_ok=True)
        try:
            # The run builds the modules of the library, and the Lake project of the package knows no others. A file
            # beside them would be published without a compile, or stop the run at the freeze where a module imports it.
            inside = {path for _, path in canon.library_modules(stage, self.library)}
            problems = package.lean_form_problems(stage) + package.definition_problems(
                stage, self.work / 'first' / 'lean', self.definitions) + [
                f'{relative} is no module of the library: its modules are {self.library}.lean and the files under '
                f'{self.library}/' for relative, path in package.files_under(stage).items()
                if relative.endswith('.lean') and path not in inside]
            index = None
            if not problems:
                problems, index = self.build(stage, extract, records, modules, onto)
            if not problems and extract and whole:
                problems = package.index_problems(index, self.root, self.statement_hash, self.allowed)
            if not problems and keep is not None:
                (stage / (canon.EXTRACT_MODULE + '.lean')).unlink(missing_ok=True)
                canon.copy_tree(stage, keep)
        finally:
            remove_tree(stage.parent)
        self.sessions.event('check', check='library ' + label, problems=problems)
        return problems, index

    def build(self, stage, extract, records, modules, onto):
        """One build of a staged library through the run's broker; returns (errors, index or None).

        A build in which a compile did not run to its end (canon.ended_early) is asked for again, canon.BUILD_AGAIN
        times at the most."""
        names = [module for module, _ in canon.library_modules(stage, self.library)]
        given = {path: record for path, record in (records or {}).items() if not isinstance(record, CanonError)}
        pairs = canon.required_pairs(given) if extract else []
        targets = (modules if modules is not None else names) if extract else []
        failures = again = 0
        build = None
        while True:
            try:
                self.ensure_broker()
                if build is None:
                    build = canon.start_build(self.work, stage, self.library, 'finalize', self.expect_mb, targets,
                                              pairs)
                outcome = canon.wait_build(self.work, build, timeout=BUILD_SECONDS)
                failures = 0
                if outcome is None:
                    continue
                # A compile that did not run to its end says nothing about the library, so the library is built
                # again. What the last of these builds gives is returned like any other fault, because a source
                # can end its own compile each time as well, as a proof whose elaboration overflows the stack does.
                if outcome['ok'] or again == canon.BUILD_AGAIN or not canon.ended_early(outcome['errors']):
                    break
                again, build = again + 1, None
            except RuntimeError as error:  # no broker became ready; it is started again and asked again
                failures += 1
                if failures > 5:
                    # This is no fault of the library, so it is not returned as one: no session can repair it, and
                    # no part is discarded for it. The step stops the run, and the same command continues there.
                    raise RuntimeError(f'the Lean broker of the run does not stay alive: {error}')
                time.sleep(BROKER_SECONDS)
            except ValueError as error:  # the library cannot be built as it stands: no module, a file outside the root
                return [str(error)], None
        if not outcome['ok']:
            return [f"{e['module'] or 'build'}: {e['status']}" + (f" ({e['reason']})" if e.get('reason') else '')
                    + (f", exit code {e['exit_code']}" if e.get('exit_code') else '') + ('\n' + e['output'] if e['output'] else '')
                    for e in outcome['errors']], None
        if not extract:
            return [], None
        return [], canon.update_index(onto if onto is not None else canon.empty_index(), outcome['rows'],
                                      outcome['pairs'], stage, 0, modules=targets)

    # -- stage 0: start ---------------------------------------------------------------------------------

    def start(self):
        """Stage 0: the refusals, and for a new run the pinned research, the settings and the seeded cache."""
        instance = self.instance
        if not ((instance / 'instance.json').is_file() and (instance / 'canon').is_dir() and (instance / '.git').exists()):
            raise Refusal(f'{instance} is not an instance of this runtime with a Git repository of its own')
        licence = SKILL / 'finalize' / 'licences' / (self.config['licence'] + '.txt')
        if not licence.is_file():
            raise Refusal(f"the skill has no licence text for {self.config['licence']}: {licence} is missing")
        try:
            import yaml  # noqa: F401
        except ImportError:
            # The check of the registry's files at the freeze reads formalization.yaml back with it.
            raise Refusal('this Python has no PyYAML (the module `yaml`), with which the freeze reads '
                          'formalization.yaml back; install it and start again')
        # A continued run has to have the configuration it began with where the package holds it: the authors, the
        # licence and the human review stand in the files of the freeze, on the title page of the paper, in the README
        # and in the licence file. The bound on sessions and the TeX command stand in no product, so a continued run
        # takes them as this start gives them.
        made_with = {key: value for key, value in self.config.items() if key not in ('parallel', 'tex')}
        identity = hashlib.sha256(json.dumps(made_with, sort_keys=True).encode('utf-8')).hexdigest()
        if (self.work / 'state.json').is_file():
            self.state = read_json(self.work / 'state.json')
            run = self.state['run']
            differing = [name for name, value in (('instance', str(instance)), ('name', self.name), ('configuration', identity))
                         if run[{'configuration': 'config'}.get(name, name)] != value]
            try:
                git(instance, 'cat-file', '-e', run['commit'] + '^{commit}')
            except RuntimeError:
                differing.append('pinned commit')
            if differing:
                raise Refusal(f'{self.work} holds a run that differs from this one in: ' + ', '.join(differing)
                              + '; continue it with its own arguments, or remove the folder to begin anew')
            if self.solved.exists() and not ('6-check' in self.state['steps'] and not self.package.exists()):
                raise Refusal(f'{self.solved} exists')
            # Without a TeX command the paper command writes the whole paper and ends it untypeset, and no later
            # start takes that paper up. So a run whose paper is still to be written is not continued without one.
            if '4-paper' not in self.state['steps']:
                self.tex_found()
            # The bound on sessions is this start's (above), and the compile service counts it (run_settings).
            write_json(self.work / 'settings.json', run_settings(read_json(self.work / 'settings.json'),
                                                                 self.config['parallel']))
            self.settings = load_settings(self.work)
            self.sessions = Sessions(self.work, self.work, self.config['parallel'], gate=self.gate)
            self.sessions.event('resume', steps=list(self.state['steps']))
            return
        if self.solved.exists():
            raise Refusal(f'{self.solved} exists')
        # The name, the address and the email of an author go to the title page of the paper, where the paper command
        # writes them in ASCII and leaves a character for which it has no TeX command as it is (paper.tex_plain). The
        # TeX command may fail on such a character, and the paper is written after the freeze, when the
        # configuration of the run can no longer be changed. So a new run refuses it here, as the paper command
        # refuses it in a title page file.
        strange = paper.unwritable(self.config['authors'])
        if strange:
            raise Refusal('"authors": a "name", an "address" or an "email" has characters for which the paper command '
                          'has no TeX command: ' + ', '.join(strange) + paper.UNWRITABLE)
        try:
            settings = load_settings(instance)
        except (OSError, ValueError) as error:
            raise Refusal(f"the settings of the instance are not valid: {error}")
        reduced = package.reduced_settings(settings)
        self.settings = validate(reduced)
        self.tex_found()
        try:
            paper.load_collection()
        except Stop as error:
            raise Refusal(str(error))
        try:
            commit = package.head_commit(instance)
            first = first_commit(instance, commit)
        except RuntimeError as error:
            raise Refusal(f'the repository of the instance cannot be read: {error}')
        if self.work.exists():
            # What a refused start left, or the report, the decisions and the log that a run which came to its end
            # kept (KEPT_AT_END). A run that began and has not come to its end has state.json.
            remove_tree(self.work)
        source = self.work / 'source'
        package.export_commit(instance, commit, ['canon', 'knowledge', 'root.md', 'instance.json'], source)
        write_json(self.work / 'settings.json', run_settings(reduced, self.config['parallel']))
        write_json(source / 'settings.json', reduced)  # replay reads the allowed axioms beside the canon
        try:
            model = knowledge.replay(source)
        except (OSError, ValueError, KeyError) as error:
            raise Refusal(f'the research at the commit {commit[:12]} cannot be read: {error}')
        if model['root_state'] == 'formal_refuted':
            raise Refusal('the root is formally refuted; the packaging of a refutation is not built')
        if model['root_state'] != 'formal_proved':
            raise Refusal(f"the root is {model['root_state']} at the commit {commit[:12]}; a research is packaged once "
                          'its root is proved formally')
        lean = self.settings['lean']
        try:
            done = subprocess.run(lean['version_command'], cwd=lean['cwd'] or None, env={**os.environ, **lean['env']},
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  timeout=300, **popen_options())
            version = done.stdout.decode('utf-8', errors='replace').strip()
            if done.returncode:
                raise OSError(f'exit code {done.returncode}: {version}')
        except (OSError, subprocess.SubprocessError) as error:
            raise Refusal(f'the Lean environment does not answer its version command: {error}')
        meta = read_json(source / 'instance.json')
        try:
            # The freeze takes the build files of the package from the Lean environment. What keeps it from that is
            # so already, and a run that met it at the freeze could not be continued past it.
            package.build_files(meta['library'], self.name, package.lake_project(self.settings), version, False)
        except (OSError, ValueError, KeyError) as error:
            raise Refusal(f'the build files of the package cannot be taken from the Lean environment: {error}')
        package.export_commit(instance, first, ['canon/lean'], self.work / 'first', strip='canon/')
        index = canon.read_index(source / 'canon' / 'index.json')
        root_module = index['entries'][meta['root']]['module']
        # The definition modules and the challenge go by the module the root was posed in, which the index of the
        # first commit names, as the runner's lock on those modules does (canon.definition_modules). The root's own
        # module is not locked, and a rearrangement can have moved the root to another module since then.
        posed_module = json.loads(git(instance, 'show', first + ':canon/index.json'))['entries'][meta['root']]['module']
        definitions = package.definition_modules(self.work / 'first' / 'lean', meta['library'], posed_module)
        # Every step that writes Lean requires each definition module to be the file of the first commit
        # (library_ok). A research that changed one would stop the run at the take, after the sessions of the
        # selection, and no new start would get past it.
        changed = package.definition_problems(source / 'canon' / 'lean', self.work / 'first' / 'lean', definitions)
        if changed:
            raise Refusal("the package keeps the modules that the root's module imported in the first commit as they "
                          'were posed, and the research at the commit ' + commit[:12] + ' does not have them so: '
                          + '; '.join(changed))
        # The merged library has to have every proof complete (package.index_problems), and no step changes a
        # definition module. A research that left a proof open in one would stop the run at the merge, after the
        # sessions of the selection, the review and the simplification, and no new start would get past it.
        opened = package.proof_problems(index, self.settings['lean']['allowed_axioms'], definitions)
        if opened:
            raise Refusal("the package keeps the modules that the root's module imported in the first commit as they "
                          'were posed, and every theorem of a package is proved from the allowed axioms. The research '
                          'at the commit ' + commit[:12] + ' leaves a proof open in those modules: ' + '; '.join(opened))
        cache = Paths(instance).cache
        if cache.is_dir():
            # The broker of a runner that is still at work writes each file of this folder under another name first,
            # one that begins with a dot or ends in .tmp, and then moves it into place (lean_broker.cache_module,
            # runtime_support.write_json). Such a file is no part of an entry and can be gone or held when the copy
            # comes to it. An entry counts only with all its files in place, and those are the seed. No broker writes
            # into a file that is in place, so the seed is links to the files of the instance where links can be made.
            shutil.copytree(cache, Paths(self.work).cache, dirs_exist_ok=True, copy_function=link_or_copy,
                            ignore=shutil.ignore_patterns('.*', '*.tmp'))
        measured = package.challenge_measure(package.challenge_text(self.work / 'first' / 'lean', definitions, posed_module))
        self.state = {'run': {'instance': str(instance), 'name': self.name, 'commit': commit, 'first': first,
                              'config': identity},
                      'definitions': definitions, 'root_module': root_module, 'posed_module': posed_module,
                      'version': version,
                      'main': None, 'accepted': {},
                      'steps': {'0-start': {'products': {name: package.product_hash(self.work / name)
                                                         for name in ('source', 'first', 'settings.json')}, 'read': {}}}}
        self.sessions = Sessions(self.work, self.work, self.config['parallel'], gate=self.gate)
        self.sessions.event('start', instance=str(instance), commit=commit, first=first, definitions=definitions,
                            version=version, measured=measured)
        self.decide('Stage 0: start', f'The research is read at the commit `{commit}`, the head of the instance\'s '
                    f'repository when the run began. The definition modules are: ' + (', '.join(definitions) or 'none') + '.')
        # state.json last: a start that ends before this line leaves a folder without it, which the next start removes
        # (above) and begins anew. Written before the log and the decisions, it would let that start continue a run
        # whose log has no `start` event and whose decisions do not name the commit and the definition modules.
        self.save()

    def tex_found(self):
        """Refuse a start when no TeX command is found, or when the one that the configuration names is not."""
        try:
            if paper.tex_recipe(self.config['tex']) is None:
                raise Refusal('no TeX command is available: none of ' + ', '.join(paper.ENGINES)
                              + ' is on PATH, and the configuration names none')
        except Stop as error:
            raise Refusal(str(error))

    def load(self):
        """The values every stage uses, from the pinned research and the state."""
        meta = read_json(self.work / 'source' / 'instance.json')
        self.library, self.root, self.statement_hash = meta['library'], meta['root'], meta['root_statement_hash']
        self.allowed = self.settings['lean']['allowed_axioms']
        self.expect_mb = self.settings['lean']['calibration_expect_mb']
        self.definitions = self.state['definitions']
        self.account_names = package.account_names()

    def posed(self):
        """The first line of a file that a session reads the library by: which modules stay as they were posed."""
        named = ', '.join(f'`{module}`' for module in self.definitions)
        return (('The definition modules are ' + named if named else 'There is no definition module')
                + f"; the root's module is `{self.state['root_module']}`.\n\n")

    # -- stage 1: selection -----------------------------------------------------------------------------

    def selection(self):
        source = self.work / 'source'
        index = canon.read_index(source / 'canon' / 'index.json')
        model = knowledge.replay(source)
        bibliography = package.read_text(source / 'canon' / 'bibliography.bib') \
            if (source / 'canon' / 'bibliography.bib').is_file() else ''
        files = {'digest.md': self.posed() + package.selection_digest(model, index),
                 'root.md': (source / 'root.md').read_bytes(),
                 'index.json': as_json(index),
                 **tree('canon/', source / 'canon', ('lean', 'records', 'questions', 'approaches', 'bibliography.bib'))}
        check = lambda output: self.read_decision(output, index, model, bibliography)
        chosen = self.task('selection', files, check, self.sessions.writer)

        def read_reading(output):
            data = Sessions.load(output / 'reading.json')
            claims = data.get('claims')
            ids = {option['id'] for option in chosen['decision']['options']}
            problems = []
            if not isinstance(claims, list):
                raise Unusable(['"claims" in reading.json is an array'])
            for number, claim in enumerate(claims, 1):
                if not isinstance(claim, dict) or claim.get('option') not in ids or not is_text(claim.get('claim')):
                    problems.append(f'claim {number} does not name an option of the decision under "option", or gives '
                                    'no claim under "claim"')
                elif type(claim.get('holds')) is not bool:
                    problems.append(f'claim {number} has no verdict: "holds" is true or false')
                elif not claim['holds'] and (not is_text(claim.get('correction'))
                                             or type(claim.get('changes_comparison')) is not bool
                                             or type(claim.get('printed')) is not bool):
                    problems.append(f'claim {number} does not hold and gives no correction, or does not say whether the '
                                    'correction changes a ground of the comparison ("changes_comparison"), or whether '
                                    'the claim stands in a text that later steps take as the decision has it '
                                    '("printed")')
            if problems:
                raise Unusable(problems)
            return data

        given = {**files, 'decision.json': as_json(chosen['decision']),
                 **{f'derivations/{oid}.lean': text for oid, text in chosen['derivations'].items()}}
        reading = self.task('selection-read', given, read_reading, self.sessions.assessor,
                            check='the independent reading of what the selection claims about the theorems it compared')
        if reading is None:
            reading = {'claims': []}  # not made: the decision stands as the selection made it, and the report says so
        wrong = [claim for claim in reading['claims'] if not claim['holds']]
        # The sentence and the registry's texts go into the package as the decision has them, the account goes to the
        # sessions that plan the paper and write the README, and no later step rewrites any of them. The reading marks
        # a corrected claim in one of them "printed", and it is acted on by a decision made once more, as a changed
        # ground is.
        if any(claim['changes_comparison'] or claim['printed'] for claim in wrong):
            again = {**files, 'reading.json': as_json(reading), 'previous/decision.json': as_json(chosen['decision']),
                     **{f'previous/derivations/{oid}.lean': text for oid, text in chosen['derivations'].items()}}
            chosen = self.task('selection', again, check, self.sessions.writer, label='again')
        decision = chosen['decision']
        option = next(o for o in decision['options'] if o['id'] == decision['choice'])
        target = self.work / 'lib' / '0-selected'
        shutil.copytree(source / 'canon' / 'lean', target / 'lean')
        derivation = chosen['derivations'].get(option['id'])
        if derivation is not None:
            write_text(target / 'lean' / module_file(self.state['root_module']), derivation)
        if (source / 'canon' / 'records').is_dir():
            shutil.copytree(source / 'canon' / 'records', target / 'records')
        else:
            (target / 'records').mkdir()
        write_text(target / 'bibliography.bib', bibliography)
        write_json(target / 'index.json', chosen['index'])
        write_json(target / 'decision.json', decision)
        write_json(target / 'reading.json', reading)
        lines = [f"The main theorem is `{option['main']}` (option {option['id']}"
                 + (', with the root derived from it by a module the program compiled' if derivation is not None else '')
                 + f"). {decision['reasons'].strip()}", '', 'The options compared:']
        # What a session wrote stands before words of the program here, so it is ended as a sentence (package.sentence).
        lines += [f"- {o['id']}: `{o['main']}`. For: {package.sentence(o['for'])} Against: {package.sentence(o['against'])}"
                  for o in decision['options']]
        lines += ['', 'The runner-up: ' + (decision.get('runner_up') or 'none, there was one option') + '.']
        lines += [f"- The independent reading corrected a claim about option {c['option']}: {package.sentence(c['correction'])}"
                  + (' This changed a ground of the comparison, and the selection decided once more.'
                     if c['changes_comparison'] else
                     ' The claim stood in a text that later steps take as the decision has it, and the selection '
                     'decided once more.'
                     if c['printed'] else '') for c in wrong]
        registry = decision['registry']
        lines += ['', f"For the registry the result is recorded as {registry['origin']}. "
                  + registry['novelty'].strip()]
        self.decide('Stage 1: selection', '\n'.join(lines))
        return {'main': option['main']}

    def read_decision(self, output, index, model, bibliography):
        """The exit check of the selection on one output; returns the decision, its derivations and the index of the choice."""
        data = Sessions.load(output / 'decision.json')
        options = data.get('options')
        problems = []
        if not isinstance(options, list) or not options or not all(isinstance(o, dict) for o in options):
            raise Unusable(['"options" in decision.json is a nonempty array of objects'])
        ids = [o.get('id') for o in options]
        if len(set(ids)) != len(ids) or not all(isinstance(i, str) and PART_ID.fullmatch(i) for i in ids):
            raise Unusable(['every option has an "id" of lower-case letters, digits and hyphens, and no two share one'])
        for option in options:
            problems += [f"option {option['id']}: \"{key}\" is empty" for key in
                         ('main', 'route', 'proves', 'rests_on', 'size', 'for', 'against') if not is_text(option.get(key))]
        problems += [f'"{key}" is empty' for key in ('reasons', 'sentence', 'account') if not is_text(data.get(key))]
        if data.get('choice') not in ids:
            problems.append('"choice" names none of the options')
        runner = data.get('runner_up')
        if len(ids) > 1 and (runner not in ids or runner == data.get('choice')):
            problems.append('"runner_up" names another option than the choice; it is null only when there is one option')
        if len(ids) == 1 and runner is not None:
            problems.append('"runner_up" is null when there is one option')
        registry = data.get('registry')
        if not isinstance(registry, dict):
            problems.append('"registry" is an object with "arxiv", "msc2020", "origin", "sources", '
                            '"related_formalizations", "divergences", "settles", "novelty" and "stated_in"')
        else:
            arxiv, msc = registry.get('arxiv'), registry.get('msc2020')
            if not (isinstance(arxiv, list) and 1 <= len(arxiv) <= 2
                    and all(isinstance(c, str) and package.ARXIV.fullmatch(c) for c in arxiv)):
                problems.append('"registry.arxiv" holds one or two arXiv categories, such as math.CO')
            if not (isinstance(msc, list) and 1 <= len(msc) <= 8
                    and all(isinstance(c, str) and package.MSC.fullmatch(c) for c in msc)):
                problems.append('"registry.msc2020" holds one to eight MSC2020 codes of five characters, such as 05A15')
            if registry.get('origin') not in ('original', 'source-based'):
                problems.append('"registry.origin" is "original" or "source-based"')
            if not is_text(registry.get('divergences')):
                problems.append('"registry.divergences" says where the Lean statement of the root departs from the '
                                'proposition in words, or in a plain sentence that it does not')
            problems += [f'"registry.{key}" says {what}' for key, what in (
                ('settles', 'what the result is, whose conjecture or question it settles and where that was posed, as '
                            'far as root.md and the records say'),
                ('novelty', 'what the research recorded about whether the result was known before, and what it did '
                            'not look into'),
                ('stated_in', 'where each statement of "settles", of "novelty", of the notes and of the earlier '
                              'formalisations stands')) if not is_text(registry.get(key))]
            keys = package.bibliography_keys(bibliography)
            sources = registry.get('sources')
            if not isinstance(sources, list) or not all(
                    isinstance(s, dict) and s.get('key') in keys and s.get('relationship') in package.RELATIONSHIPS
                    and is_text(s.get('note')) for s in sources):
                problems.append('"registry.sources" gives, for sources of the bibliography by their keys, a relationship '
                                'of ' + ', '.join(package.RELATIONSHIPS) + ', and a note that says what the source '
                                'has of the result and where')
            related = registry.get('related_formalizations')
            if not isinstance(related, list) or not all(
                    isinstance(r, dict) and is_text(r.get('id')) and r.get('relationship') in package.RELATED
                    and is_text(r.get('note')) for r in related):
                problems.append('"registry.related_formalizations" is an array, empty when root.md and the records '
                                'name no earlier formalisation; each entry has an "id", a "relationship" of '
                                + ', '.join(package.RELATED) + ', and a "note"')
        if problems:
            raise Unusable(problems)
        elements, entries = model['elements'], index['entries']
        derivations, indexes, eligible = {}, {}, []
        for option in options:
            main = option['main']
            if main not in elements or elements[main]['kind'] != 'theorem' or not (
                    elements[main]['settled'] and elements[main]['formal']):
                problems.append(f"option {option['id']}: {main} is not a settled formal theorem of the canon")
                continue
            path = output / 'derivations' / (option['id'] + '.lean')
            if path.is_file():
                text = package.read_text(path)
                relative = module_file(self.state['root_module'])
                found, derived = self.library_ok(f"{output.parent.name}-{option['id']}", base=self.work / 'source' / 'canon' / 'lean',
                                                 replace={relative: text}, extract=True,
                                                 modules=[self.state['root_module']], onto=index, whole=False)
                if not found:
                    root = derived['entries'].get(self.root)
                    if root is None or root['kind'] != 'theorem' or root['statement_hash'] != self.statement_hash:
                        found = ['the root does not have the statement that was posed']
                    elif self.root_changed(index, derived):
                        found = self.root_changed(index, derived)
                    elif canon.beyond_allowed(root, self.allowed):
                        found = ['the root is not proved from the allowed axioms: '
                                 + ', '.join(canon.beyond_allowed(root, self.allowed))]
                    elif main not in package.rests_from(derived, self.root):
                        found = [f'the root does not rest on {main} in this derivation']
                if found:
                    problems.append(f"option {option['id']}: its derivation is not accepted: " + '; '.join(found))
                    continue
                derivations[option['id']], indexes[option['id']] = text, derived
            elif option['route'] != 'present':
                problems.append(f"option {option['id']}: its route is not the root's present proof, and "
                                f"derivations/{option['id']}.lean was not written")
                continue
            elif canon.beyond_allowed(entries[self.root], self.allowed) or main not in package.rests_from(index, self.root):
                problems.append(f"option {option['id']}: without a derivation an option is eligible when the root's own "
                                f'declaration is proved from the allowed axioms and rests on {main}')
                continue
            else:
                indexes[option['id']] = index
            eligible.append(option['id'])
        if data['choice'] not in eligible:
            raise Unusable(problems + ['the choice is not eligible; the eligible options are: '
                                       + (', '.join(eligible) or 'none')])
        return {'decision': data, 'derivations': derivations, 'index': indexes[data['choice']]}

    # -- stage 2, step 1: the take ----------------------------------------------------------------------

    def take(self):
        selected, target = self.work / 'lib' / '0-selected', self.work / 'lib' / '1-taken'
        index = read_json(selected / 'index.json')
        plan = package.take(index, selected / 'lean', self.library, self.root, self.definitions, self.allowed)
        files, back = plan['files'], []

        def open_proofs(found, names):
            """The open proofs that an index shows outside the terms of its elements, in modules the take may change.

            One line for each declaration that is no element and has an open proof, and one for each element of
            `names` under whose name such a declaration is declared (package.open_under). `names` are the
            elements of that index which the library holds."""
            changeable = set(plan['modules']) - set(self.definitions)
            entries = found['entries']
            return sorted({f"{item['user']}, a declaration of the module {item['module']} that is no "
                           'element, has an open proof (`sorry`)' for item in found['hidden'].values()
                           if item['sorry'] and item['module'] in changeable}
                          | {f"a declaration of the module {entries[name]['module']} that is no element and is "
                             f'declared under the name of the element {name} has an open proof (`sorry`), or uses a '
                             'declaration that is no element and has one'
                             for name in package.open_under(found, names, self.allowed)
                             if entries[name]['module'] in changeable})

        # A declaration that is no element stays through the take, and one whose proof is open builds, so the build
        # does not report it. The check of the merged library would: after the sessions of the simplification, and
        # again at every new start. An index says which declarations these are, or, for one that is declared under
        # the name of an element, which element that is, and the session deletes them here. The index that says it
        # of the taken library is the one extracted from that library, so the build of the take includes the
        # extraction. The index of the selection does not say it of every such declaration: it counts a declaration
        # that is declared under the name of an element to that element (canon.update_index), and where the take
        # removed the element, the declaration stays in its file and belongs to no element. A library that does not
        # build has no index of its own. The index of the selection then names what it can, and the build of what
        # the session returns, which includes the extraction as well, names the rest.
        problems, built = self.library_ok('take', files=files, extract=True, whole=False)
        opened = open_proofs(index, plan['kept']) if problems else open_proofs(built, built['entries'])
        if problems or opened:
            before = {relative: package.read_text(selected / 'lean' / relative) for relative in files}
            given = {**{'lean/' + relative: text for relative, text in files.items()},
                     **{'before/' + relative: text for relative, text in before.items()},
                     'removed.json': as_json([{key: item[key] for key in ('declaration', 'file', 'proved')}
                                              for item in plan['spans']]),
                     'errors.txt': '\n\n'.join(problems + opened) + '\n'}

            def read(output):
                returned = {relative: package.read_text(path)
                            for relative, path in package.files_under(output / 'lean').items()}
                # A session that found nothing to put back or to delete returns no file, as its instruction says. The
                # library is then built as the take left it, so that the reasons name the modules that still fail.
                again, texts, deleted, bad = package.restored_files(plan['spans'], plan['held'], before, returned)
                if bad:
                    raise Unusable(bad)
                merged = {**files, **texts}
                # The build includes the extraction, whose index says whether an open proof is left.
                found, taken = self.library_ok('take-' + output.parent.name, files=merged, extract=True, whole=False)
                if found:
                    raise Unusable(['the library does not pass its check with what was put back and what was '
                                    'deleted:'] + found)
                left = open_proofs(taken, taken['entries'])
                if left:
                    raise Unusable(left)
                return again, merged, deleted

            back, files, deleted = self.task('restore', given, read, self.sessions.writer)
            # The work folder goes at the end, so the lines that the session deleted are kept in the decisions.
            self.decide('Step 1: the take', '\n'.join([
                ('The library did not build after the take' if problems else
                 'The library built after the take and held declarations that are no element with an open proof')
                + ', and these removed elements were put back: '
                + (', '.join(f'`{name}`' for name in back) or 'none') + '.',
                *(['', 'A theorem that the research left without a proof, or a definition that uses one, is not put '
                   'back, and no declaration of the package keeps an open proof. The session deleted these lines '
                   'instead, as declarations that are no element and that rest on such a theorem or have an open proof '
                   'of their own. The program checked that no line was added or altered, that every element which '
                   'stays stands as it stood, and that the library builds, and it read from the index of that build '
                   'that no such open proof is left. It cannot tell whether the lines are exactly such declarations.',
                   *[line for relative in sorted(deleted)
                     for line in ('', f'`{relative}`:', '', *('    ' + gone for gone in deleted[relative]))]]
                  if deleted else [])]))
        for relative, text in files.items():
            write_text(target / 'lean' / relative, text)
        kept = sorted(set(plan['kept']) | set(back))
        (target / 'records').mkdir(parents=True, exist_ok=True)
        for name in kept:
            record = selected / 'records' / (name_path(name) + '.md')
            if record.is_file():
                (target / 'records' / (name_path(name) + '.md')).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(record, target / 'records' / (name_path(name) + '.md'))
        shutil.copyfile(selected / 'bibliography.bib', target / 'bibliography.bib')
        write_json(target / 'taken.json', {'kept': kept, 'removed': sorted(set(plan['removed']) - set(back)),
                                           'restored': back, 'modules': plan['modules'], 'deleted': plan['deleted'],
                                           'definitions': self.definitions})
        self.decide('Step 1: the take', f"Kept {package.counted(len(kept), 'element')} in "
                    f"{package.counted(len(plan['modules']), 'module')}; removed "
                    f"{package.counted(len(plan['removed']) - len(back), 'element')} that the chosen theorem and the root "
                    f"do not rest on, and {package.counted(len(plan['deleted']), 'module')} that no kept module imports.")

    # -- stage 2, steps 2 to 4: review, simplify, merge, arrange ----------------------------------------

    def review(self):
        taken = self.work / 'lib' / '1-taken'
        index = read_json(self.work / 'lib' / '0-selected' / 'index.json')
        kept = set(read_json(taken / 'taken.json')['kept'])
        modules = {module for module, _ in canon.library_modules(taken / 'lean', self.library)} - set(self.definitions)
        files = {**tree('lean/', taken / 'lean'), **tree('records/', taken / 'records'),
                 'rests-on.md': self.posed() + package.rests_on_text(index, kept)}

        def read(output):
            data = Sessions.load(output / 'review.json')
            parts, cross = data.get('parts'), data.get('cross', [])
            if not isinstance(parts, list) or not parts or not all(
                    isinstance(p, dict) and isinstance(p.get('id'), str) and PART_ID.fullmatch(p['id'])
                    and isinstance(p.get('modules'), list) for p in parts):
                raise Unusable(['"parts" is a nonempty array; each part has an "id" of lower-case letters, digits and '
                                'hyphens and its "modules"'])
            ids = [p['id'] for p in parts]
            listed = [module for p in parts for module in p['modules']]
            problems = []
            if len(set(ids)) != len(ids):
                problems.append('two parts have the same id')
            twice = sorted({module for module in listed if listed.count(module) > 1})
            if twice:
                problems.append('modules in more than one part: ' + ', '.join(twice))
            if set(listed) - modules:
                problems.append('not modules of the library outside the definition modules: '
                                + ', '.join(sorted(set(listed) - modules)))
            if modules - set(listed):
                problems.append('modules in no part: ' + ', '.join(sorted(modules - set(listed))))
            if not isinstance(cross, list) or not all(isinstance(c, dict) and is_text(c.get('id')) and is_text(c.get('what'))
                                                      for c in cross):
                problems.append('"cross" is an array of items with "id", "owner" and "what"')
            else:
                if len({c['id'] for c in cross}) != len(cross):
                    problems.append('two cross-part items have the same id')
                problems += [f"the cross-part item {c['id']} has no owner that is a part" for c in cross
                             if c.get('owner') not in ids]
            if problems:
                raise Unusable(problems)
            return {'parts': parts, 'cross': cross}

        data = self.task('review', files, read, self.sessions.writer)
        write_json(self.work / 'lib' / '2-review' / 'review.json', data)

    def simplify(self):
        taken = self.work / 'lib' / '1-taken' / 'lean'
        review = read_json(self.work / 'lib' / '2-review' / 'review.json')
        kept = set(read_json(self.work / 'lib' / '1-taken' / 'taken.json')['kept'])
        index = {'entries': {name: entry for name, entry in
                             read_json(self.work / 'lib' / '0-selected' / 'index.json')['entries'].items() if name in kept}}
        library = tree('lean/', taken)
        target = self.work / 'lib' / '3-parts'

        def simplify(part):
            owned = [c for c in review['cross'] if c['owner'] == part['id']]
            given = {**library, 'part.json': as_json({
                'id': part['id'], 'title': part.get('title', ''), 'modules': part['modules'], 'inside': part.get('inside', ''),
                'interface': package.interface(index, part['modules'], (self.root, self.state['main'])),
                'cross': [{'id': c['id'], 'what': c['what']} for c in owned]})}

            def read(output):
                report = Sessions.load(output / 'report.json')  # first: a report that does not parse goes back to a session
                files, deleted, problems = package.part_output(output, report, taken, lambda m: m in part['modules'],
                                                               self.definitions)
                answered = {c.get('id'): c for c in report.get('cross', []) if isinstance(c, dict)}
                problems += [f"report.json does not say whether the cross-part item {c['id']} is done" for c in owned
                             if type(answered.get(c['id'], {}).get('done')) is not bool]
                if not problems and (files or deleted):
                    problems, _ = self.library_ok('part-' + output.parent.name, base=taken, replace=files, delete=deleted)
                if problems:
                    raise Unusable(problems)
                return {'files': files, 'deleted': deleted, 'report': report}

            return self.discardable(f"Step 3: the simplification of the part {part['id']}", lambda: self.task(
                'simplify', given, read, self.sessions.writer, label=part['id'], names={'part': part['id']}))

        results = self.sessions.side_by_side([lambda part=part: simplify(part) for part in review['parts']])
        summary = {'accepted': [], 'discarded': []}
        target.mkdir(parents=True, exist_ok=True)
        for part, result in zip(review['parts'], results):
            if result is None:
                summary['discarded'].append(part['id'])
                continue
            summary['accepted'].append(part['id'])
            for relative, text in result['files'].items():
                write_text(target / part['id'] / 'lean' / relative, text)
            write_json(target / part['id'] / 'report.json', {**result['report'], 'deleted': result['deleted']})
        write_json(target / 'parts.json', summary)

    def merge_parts(self, what, label, base, before, parts, records, keep):
        """Put accepted parts together and check the library with the extraction; when that fails, add them one at a time.

        `parts` are (id, files, deleted) in the order they are added. A part that touches a file an
        earlier part touched is discarded. So is a part with which the library does not pass the check
        that the merged library has to pass. A part was accepted on its build alone, so a proof that it
        left open, an axiom, or a name that differs from another only in case shows first in the index.
        So does a part that changed what the main theorem states, or after which the proof of the root no
        longer rests on that theorem: the index is compared with `before`, the index of the library that
        the parts were made from, and followed from the root (main_changed). Each part is therefore
        added under that same check. Every discarded part is recorded.
        Returns (index, the ids merged, the ids discarded)."""
        merged, discarded, replace, delete = [], [], {}, []
        for pid, files, deleted in parts:
            if (set(files) | set(deleted)) & (set(replace) | set(delete)):
                discarded.append(pid)
                self.decide(what, f'The part {pid} was discarded: it changes a file that an earlier part changed.')
                continue
            merged.append(pid)
            replace.update(files)
            delete += deleted

        def checked(name, replace, delete, keep=None):
            """What is wrong with the library that has these changes, and its index."""
            problems, index = self.library_ok(name, base=base, replace=replace, delete=delete, extract=True,
                                              records=records, keep=keep)
            return problems or self.main_changed(before, index) + self.root_changed(before, index), index

        problems, index = checked(label, replace, delete, keep)
        if problems and merged:
            candidates, merged, replace, delete = merged, [], {}, []
            by_id = {pid: (files, deleted) for pid, files, deleted in parts}
            for pid in candidates:
                files, deleted = by_id[pid]
                # Where there is one part, the library that has just failed is the one with this part added.
                found = problems if len(candidates) == 1 else checked(f'{label}-{pid}', {**replace, **files},
                                                                      delete + deleted)[0]
                if found:
                    discarded.append(pid)
                    self.decide(what, f'The part {pid} was discarded. The library does not pass its check with it '
                                'added: ' + '; '.join(found))
                else:
                    merged.append(pid)
                    replace.update(files)
                    delete += deleted
            problems, index = checked(label, replace, delete, keep)
        if problems:
            raise Stop('the merged library does not pass its check: ' + '; '.join(problems))
        return index, merged, discarded

    def main_changed(self, before, index, name=None):
        """What a step changed in what the main theorem states, or that the root no longer rests on it; empty otherwise.

        `before` is the index of the library that the step was given and `index` the index of the library
        it made. `name` is the theorem's name in `index` where the arrangement gave it another. The
        selection wrote the sentence, the account and the registry's texts from the main theorem as it
        stood, and the package carries them as they were written. A library in which the theorem states
        something else still builds where the proofs that use it compile as they are, and its index
        passes every other check. So the two indexes are compared as the runner compares the root with
        the one that was posed (canon.statement_differences): the statement, every element that it
        names, and from a definition among them what its body names, a definition also by its source
        text, which includes its comment.

        The selection also chose a proof of the root that rests on the main theorem (read_decision), and
        the account and the README present the root as proved from that theorem. A step that leaves the
        root and the theorem their statements can still give a proof on the way from one to the other a
        route that does without the theorem. The theorem then stays in the library, every other check
        passes, and those texts describe a proof that the library does not have. So the theorem has to be
        among what `index` reaches from the root through what each proof names and each statement
        mentions (package.rests_from), as it is in every library where it is the root itself. Nothing is
        compiled."""
        main = self.state['main']
        name = name or main
        entries = before['entries']
        stood = before if name == main else {'entries': {**entries, name: entries[main]}}
        found = canon.statement_differences(stood, index, name, 'the library before this step')
        problems = [f'the main theorem {name} does not state what it stated before this step, and the package describes '
                    'it in the words that the selection wrote of it as it stood: ' + '; '.join(found)] if found else []
        if name not in package.rests_from(index, self.root):
            problems.append(f'the proof of the root {self.root} does not rest on the main theorem {name} after this '
                            'step, and the package presents the root as proved from that theorem')
        return problems

    def root_changed(self, before, index):
        """What a step changed in what the root states, where the main theorem is another theorem; empty when nothing.

        `before` is the index of the library that the step was given and `index` the index of the library
        it made. Every check of a library holds the root to the statement the instance fixed by the
        identity of Lean's term (package.index_problems), and that term names the definitions under the
        statement without their bodies. The bodies are held where they stand in a definition module,
        whose bytes stay (package.definition_problems). A definition that the root's statement rests on
        can also stand in the root's own module, which is no definition module, and a step can then give
        it another body under a root whose term is the same. So the root is compared between the two
        indexes as the main theorem is (main_changed), whose comparison is this one where the root is the
        main theorem. Nothing is compiled."""
        if self.root == self.state['main']:
            return []
        found = canon.statement_differences(before, index, self.root, 'the library before this step')
        return [f'the root {self.root} does not state what it stated before this step: '
                + '; '.join(found)] if found else []

    def part_files(self, folder):
        """What an accepted part left in its folder: its files by path under lean/, and the files it deleted."""
        files = {relative: package.read_text(path) for relative, path in package.files_under(folder / 'lean').items()}
        return files, read_json(folder / 'report.json')['deleted']

    def merge(self):
        taken, parts = self.work / 'lib' / '1-taken', self.work / 'lib' / '3-parts'
        target = self.work / 'lib' / '4-merged'
        accepted = read_json(parts / 'parts.json')['accepted']
        # The index of the selection is that of the taken library for every element that stays: the take removes
        # whole elements and leaves each other element as it stood.
        index, merged, discarded = self.merge_parts(
            'Step 4: the merge', 'merge', taken / 'lean', read_json(self.work / 'lib' / '0-selected' / 'index.json'),
            [(pid, *self.part_files(parts / pid)) for pid in accepted],
            package.read_records(taken / 'records'), target / 'lean')
        write_json(target / 'index.json', index)
        write_json(target / 'merge.json', {'merged': merged, 'discarded': discarded})

    def arrange(self):
        merged, taken = self.work / 'lib' / '4-merged', self.work / 'lib' / '1-taken'
        target = self.work / 'lib' / '4-arranged'
        index = read_json(merged / 'index.json')
        records = package.read_records(taken / 'records')
        parts = self.work / 'lib' / '3-parts'
        files = {**tree('lean/', merged / 'lean'),
                 'review.json': (self.work / 'lib' / '2-review' / 'review.json').read_bytes(),
                 **{f'reports/{pid}.json': (parts / pid / 'report.json').read_bytes()
                    for pid in read_json(merged / 'merge.json')['merged']},
                 'declarations.md': self.posed() + package.declarations_text(index)}

        def named(value):
            """Whether a value of the session's output is the name of a declaration, from which the path of a record is made."""
            try:
                return isinstance(value, str) and bool(name_path(value))
            except CanonError:
                return False

        def read(output):
            texts = {relative: package.read_text(path) for relative, path in package.files_under(output / 'lean').items()}
            renames = Sessions.load(output / 'renames.json')
            gone = Sessions.load(output / 'removed.json', list)
            removed = [item['declaration'] for item in gone]
            if not texts:
                raise Unusable(['output/lean holds no file; it has to hold the library, with every file of it'])
            # Once the output is accepted, the records are moved and deleted by these names (package.follow_renames).
            strange = [value for value in (*renames, *renames.values(), *removed) if not named(value)]
            if strange:
                raise Unusable(['renames.json maps the full old name of each renamed declaration to its full new name, and '
                                'removed.json gives the full name of each removed one under "declaration"; these are not '
                                'names of declarations: ' + ', '.join(json.dumps(value, ensure_ascii=False) for value in strange)])
            problems, arranged = self.library_ok('arrange-' + output.parent.name, files=texts, extract=True, records=records)
            if not problems:
                now = arranged['entries']
                lost = [name for name in index['entries'] if renames.get(name, name) not in now and name not in removed]
                if lost:
                    problems.append('elements of the merged library that are neither in the arranged library, under '
                                    'their name or their new name, nor among those removed: ' + ', '.join(sorted(lost)))
                main = renames.get(self.state['main'], self.state['main'])
                if main not in now:
                    problems.append(f"the main theorem {self.state['main']} is not in the arranged library")
                else:
                    problems += self.main_changed(index, arranged, main)
                problems += self.root_changed(index, arranged)
            if problems:
                raise Unusable(problems)
            # The session gives in removed.json the reason for each removal. The work folder goes at the end, so the
            # reasons are returned with the names and kept in the decisions.
            return {'files': texts, 'index': arranged, 'renames': renames, 'removed': removed,
                    'reasons': {item['declaration']: collapsed(item['reason']) for item in gone
                                if is_text(item.get('reason'))}}

        result = self.discardable('Step 4: the arrangement', lambda: self.task(
            'arrange', files, read, self.sessions.writer))
        if result is None:
            shutil.copytree(merged / 'lean', target / 'lean')
            result = {'index': index, 'renames': {}, 'removed': []}
        else:
            for relative, text in result['files'].items():
                write_text(target / 'lean' / relative, text)
            if result['renames'] or result['removed']:
                self.decide('Step 4: the arrangement', '\n'.join([
                    'Renamed: ' + (', '.join(f'`{old}` to `{new}`' for old, new in sorted(result['renames'].items()))
                                   or 'nothing') + '.', '',
                    'Removed' + (', each with the reason that the arranging session gave:' if result['removed']
                                 else ': nothing.'), '',
                    *[f'- `{name}`' + (f": {result['reasons'][name]}" if name in result['reasons'] else '')
                      for name in result['removed']]]))
        shutil.copytree(taken / 'records', target / 'records')
        package.follow_renames(target / 'records', result['renames'], result['removed'])
        package.drop_orphans(target / 'records', result['index'])
        shutil.copyfile(taken / 'bibliography.bib', target / 'bibliography.bib')
        write_json(target / 'index.json', result['index'])
        write_json(target / 'renames.json', result['renames'])
        return {'main': result['renames'].get(self.state['main'], self.state['main'])}

    # -- stage 2, step 5 and the records of step 6 ------------------------------------------------------

    def bring_records(self, tag, lean, index, base, records_in, bibliography_in, requests, target, earlier=(),
                      disagreeing=None):
        """Write the records that are due, have each compared by a session that did not write it, and check the sources.

        `base` is the index the lists are made against, `requests` the results the draft asks to cite,
        `earlier` the sources an earlier step verified. `disagreeing` gives, for elements whose record
        says in its statement something the Lean statement does not, what was reported: such a record
        is due as well, and its writer is told what was reported. The records go to <target>/records,
        with bibliography.bib, findings.json, sources.json, verdicts.json and requests.json beside them.

        The session that checks the sources writes no mathematics. Where it takes the header key
        `source` out of a record, the paper no longer cites the work in the place of a proof and proves
        the result from the record's proof in words, for which a record of the research can have the
        reference alone. So a record that loses the key is written from the Lean and compared after
        the check of the sources (UNSOURCED), unless it was written in this call and has such a proof."""
        # decisions.md heads what it records of a step with the number of the step. The search for sources is a part
        # of step 6; its tag, `6-search`, tells its sessions from those that write the records after the fold-back.
        step = tag.split('-')[0]
        records, bibliography = target / 'records', target / 'bibliography.bib'
        canon.copy_tree(records_in, records)
        shutil.copyfile(bibliography_in, bibliography)
        dropped = package.drop_orphans(records, index)
        todo = package.record_todo(index, base, records)
        disagreeing = disagreeing or {}
        for item in todo:
            if item['declaration'] in disagreeing:
                item['disagreement'] = disagreeing[item['declaration']]
        due = {item['declaration'] for item in todo}
        todo += [{'declaration': name, 'file': index['entries'][name]['file'], 'why': DISAGREES,
                  'record': 'records/' + name_path(name) + '.md', 'disagreement': text}
                 for name, text in sorted(disagreeing.items())
                 if name in index['entries'] and name not in due and (records / (name_path(name) + '.md')).is_file()]
        groups = package.batches(todo, package.WRITER_BATCH, key=lambda item: PurePosixPath(item['file']).parent.as_posix())
        library = tree('lean/', lean)
        reference = SKILL / 'reference'
        confirmed = index['pairs']

        def parsed(output, item, problems):
            path = output / 'records' / (name_path(item['declaration']) + '.md')
            if not path.is_file():
                problems.append(f"records/{name_path(item['declaration'])}.md was not written")
                return None
            text = package.read_text(path)
            try:
                meta = parse_record(text, path.name)['meta']
            except CanonError as error:
                problems.append(str(error))
                return None
            for key, kind in (('proves', 'same'), ('refutes', 'negation')):
                if meta.get(key) and not confirmed.get(f"{kind}|{item['declaration']}|{meta[key]}"):
                    problems.append(f"{item['declaration']}: \"{key}: {meta[key]}\" is a claim that Lean did not confirm "
                                    'in this library; leave it out')
            return text

        def write(number, group):
            given = {**library, 'todo.json': as_json(group), **tree('records/', records),
                     'bibliography.bib': bibliography.read_bytes(),
                     'records-format.md': (reference / 'records.md').read_bytes(),
                     'user-writing-preferences.md': (reference / 'user-writing-preferences.md').read_bytes()}

            def read(output):
                problems, texts = [], {}
                for item in group:
                    texts[item['declaration']] = parsed(output, item, problems)
                findings = Sessions.load(output / 'findings.json', list)
                names = set(index['entries'])
                problems += [f'finding {n} does not have its form: "declaration" names a public declaration of the '
                             'library, "kind" is one of ' + ', '.join(FINDING_KINDS) + ', and "detail" is a text that '
                             'is not empty' for n, f in enumerate(findings, 1)
                             if not (isinstance(f, dict) and f.get('declaration') in names
                                     and f.get('kind') in FINDING_KINDS and is_text(f.get('detail')))]
                if problems:
                    raise Unusable(problems)
                return texts, findings

            return self.task('records-write', given, read, self.sessions.writer, label=f'{tag}-{number}')

        def compare(number, group):
            given = {**library, 'todo.json': as_json([{**item, 'record': 'records/' + name_path(item['declaration']) + '.md'}
                                                      for item in group]),
                     **tree('records/', records), 'records-format.md': (reference / 'records.md').read_bytes()}

            def read(output):
                verdicts = {v.get('declaration'): v for v in Sessions.load(output / 'verdicts.json', list)
                            if isinstance(v, dict)}
                problems, texts = [], {}
                for item in group:
                    verdict = verdicts.get(item['declaration'], {}).get('verdict')
                    if verdict not in ('agrees', 'corrected'):
                        problems.append(f"{item['declaration']} has no verdict of \"agrees\" or \"corrected\"")
                    elif verdict == 'corrected':
                        texts[item['declaration']] = parsed(output, item, problems)
                if problems:
                    raise Unusable(problems)
                return [verdicts[item['declaration']] for item in group], texts

            names = ', '.join(f"`{item['declaration']}`" for item in group)
            found = self.task('records-compare', given, read, self.sessions.assessor,
                              label=f'{tag}-{number}',
                              check='the comparison, by a session that did not write them, of these records with the Lean '
                                    f'text: {names}')
            # Not made: the records stand as their writers left them, each with a verdict that says so.
            return found if found is not None else (
                [{'declaration': item['declaration'], 'verdict': 'not compared'} for item in group], {})

        findings, verdicts = [], []

        def written_and_compared(groups):
            """The records of these groups written, and then each compared by a session that did not write it."""
            written = self.sessions.side_by_side([lambda n=n, g=g: write(n, g) for n, g in groups])
            for texts, found in written:
                findings.extend(found)
                for name, text in texts.items():
                    write_text(records / (name_path(name) + '.md'), text)
            compared = self.sessions.side_by_side([lambda n=n, g=g: compare(n, g) for n, g in groups])
            for found, texts in compared:
                verdicts.extend(found)
                for name, text in texts.items():
                    write_text(records / (name_path(name) + '.md'), text)

        written_and_compared(groups)

        def source_of(text):
            """The key that the header of a record names as the source of its result, or None."""
            try:
                return parse_record(text, 'record')['meta'].get('source')
            except CanonError:
                return None

        # A source that an earlier step verified is not verified again, unless a record that cites it is listed now.
        listed = {item['declaration'] for item in todo}
        # A record cites a work in its header, as the source of its result, and in its text, as `[key, place]`.
        known = package.bibliography_keys(package.read_text(bibliography))
        every = package.cited(records, index, known)
        cited = [item for item in every if not any(row['key'] == item['key'] and row.get('status') == 'verified'
                                                   for row in earlier)
                 or any(row['declaration'] in listed for row in item['records'])]
        still = [row for row in earlier if row.get('status') == 'verified'
                 and row['key'] in {item['key'] for item in every} - {item['key'] for item in cited}]
        settled = {row['key'] for row in still}
        kept = {}  # the words that the entries of those steps hold of each such work
        for row in still:
            kept.setdefault(row['key'], []).extend(row.get('attributions') or [])
        sources, answers = list(still), []
        if cited or requests:
            given = {'bibliography.bib': bibliography.read_bytes(), 'cited.json': as_json(cited),
                     'requests.json': as_json(requests), **tree('records/', records), **library}

            def read(output):
                loaded = [row for row in Sessions.load(output / 'sources.json', list) if isinstance(row, dict)]
                # The steps after this one find every entry by its key, so an entry without one goes back to a session.
                problems = ['sources.json has an entry without "key", the key of its work in the bibliography'] \
                    if not all(is_text(row.get('key')) for row in loaded) else []
                rows = {row['key']: row for row in loaded if is_text(row.get('key'))}
                problems += [f"sources.json has no status of \"verified\" or \"removed\" for {item['key']}" for item in cited
                            if rows.get(item['key'], {}).get('status') not in ('verified', 'removed')]
                problems += [f'{key} is verified without an identifier' for key, row in rows.items()
                             if row.get('status') == 'verified' and not is_text(row.get('identifier'))]
                # compare_draft carries the entries under "attributions" of every verified work to the paper, also of
                # a work that no record cites, so the form is required wherever an entry has them.
                unformed = sorted(key for key, row in rows.items() if not (
                    isinstance(row.get('attributions', []), list)
                    and all(isinstance(entry, dict) and all(is_text(entry.get(field)) for field in ATTRIBUTION)
                            for entry in row.get('attributions', []))))
                problems += [f'sources.json: "attributions" of {key} is an array of objects, each with '
                             + ', '.join(f'"{field}"' for field in ATTRIBUTION) + ' as texts that are not empty'
                             for key in unformed]
                if not (output / 'bibliography.bib').is_file():
                    raise Unusable(problems + ['output/bibliography.bib was not written'])
                keys = package.bibliography_keys(package.read_text(output / 'bibliography.bib'))
                changed = {}
                for relative, path in package.files_under(output / 'records').items():
                    try:
                        parse_record(package.read_text(path), relative)
                        changed[relative] = package.read_text(path)
                    except CanonError as error:
                        problems.append(str(error))
                paths = {name_path(name) + '.md': name for name in index['entries']}
                problems += [f'records/{relative} belongs to no declaration of the library' for relative in changed
                             if relative not in paths]
                texts = {}  # the records as this session leaves them, by declaration
                for name in index['entries']:
                    relative = name_path(name) + '.md'
                    text = changed.get(relative) or (package.read_text(records / relative)
                                                     if (records / relative).is_file() else None)
                    if text is not None:
                        texts[name] = text
                # Every work that a record cites, in its header or in its text, is a verified entry of the returned
                # bibliography. And every citation rests on words of the work that were read: the entry of the work
                # holds, for each record that cites it, the sentence, the place and the words of the work there.
                for item in package.cited_in(texts, keys | known):
                    key, row = item['key'], rows.get(item['key'], {})
                    # A work that an earlier step verified and that is not checked again needs no entry of this
                    # session. Its entry of that step holds the words for the sentences that stood then, and a
                    # sentence that this session wrote about it needs its words like any other.
                    earlier_one = key in settled and key in keys
                    names = ', '.join(record['declaration'] for record in item['records'])
                    if not earlier_one and (key not in keys or row.get('status') != 'verified'):
                        problems.append(f'the records of {names} cite {key}, which is not a verified entry of the '
                                        'returned bibliography')
                        continue
                    if not earlier_one and row.get('opened') == 'none':
                        problems.append(f'{key} could not be opened, and the records of {names} still cite it. A record '
                                        'says of a work only what was read in it: let each sentence cite a work that was '
                                        'opened and states the same, or take the citation and what it attributed to '
                                        f'{key} out of the sentence, and the header key `source` where it names {key}')
                        continue
                    if key in unformed:
                        continue
                    held = (kept[key] if earlier_one else []) + row.get('attributions', [])
                    for record in item['records']:
                        mine = [entry for entry in held if entry['declaration'] == record['declaration']
                                and collapsed(entry['sentence']) in collapsed(record['text'])]
                        lacking = [citation for citation in record['citations']
                                   if not any(collapsed(citation) in collapsed(entry['sentence']) for entry in mine)]
                        if lacking or (record['header'] and not mine):
                            problems.append(
                                f"sources.json: \"attributions\" of {key} has no entry for "
                                + ('the citations ' + ', '.join(lacking) if lacking else 'the result that the header '
                                   'attributes to the work') + f" in the record of {record['declaration']}: an entry "
                                'gives the sentence exactly as the record you return has it, the place in the work, and '
                                'the words of the work at that place')
                answered = Sessions.load(output / 'requests.json', list) if requests else []
                by_name = {a.get('declaration'): a for a in answered if isinstance(a, dict)}
                problems += [f"requests.json does not say whether a source was found for {r['declaration']}"
                             for r in requests if type(by_name.get(r['declaration'], {}).get('found')) is not bool]
                for name, answer in by_name.items():
                    stronger = answer.get('stronger')
                    if stronger is not None and (answer.get('found') or not (
                            isinstance(stronger, dict) and is_text(stronger.get('states')) and is_text(stronger.get('where'))
                            and stronger.get('key') in keys
                            and (stronger['key'] in settled or rows.get(stronger['key'], {}).get('status') == 'verified'))):
                        problems.append(f'requests.json: "stronger" of {name} goes with "found": false, and it gives the '
                                        '"key" of a verified entry of the returned bibliography, what the source "states" '
                                        'and "where"')
                    instance = answer.get('instance')
                    if instance is not None and (answer.get('found') or not (
                            isinstance(instance, dict)
                            and all(is_text(instance.get(field)) for field in ('states', 'where', 'specialisation'))
                            and instance.get('key') in keys
                            and (instance['key'] in settled or rows.get(instance['key'], {}).get('status') == 'verified'))):
                        problems.append(f'requests.json: "instance" of {name} goes with "found": false, and it gives the '
                                        '"key" of a verified entry of the returned bibliography, what the theorem '
                                        '"states", "where" it stands, and the "specialisation" by which the library\'s '
                                        'statement follows from it')
                if problems:
                    raise Unusable(problems)
                return list(rows.values()), package.read_text(output / 'bibliography.bib'), changed, answered

            found, text, changed, answers = self.task('sources', given, read, self.sessions.assessor,
                                                      label=tag, servers=self.settings['mcp_servers'])
            sources += found
            write_text(bibliography, text)
            lost = [name for name in sorted(index['entries'])
                    if (relative := name_path(name) + '.md') in changed and (records / relative).is_file()
                    and source_of(package.read_text(records / relative)) and not source_of(changed[relative])]
            for relative, content in changed.items():
                write_text(records / relative, content)
            again = [{'declaration': name, 'file': index['entries'][name]['file'], 'why': UNSOURCED,
                      'record': 'records/' + name_path(name) + '.md'} for name in lost if name not in listed]
            if again:
                todo += again
                written_and_compared([('unsourced-' + number, group)
                                      for number, group in package.batches(again, package.WRITER_BATCH)])
            if lost:
                rewritten = {item['declaration'] for item in again}
                self.decide(f'Step {step}: records that no longer name a source', '\n'.join([
                    'The session that checked the sources took the header key `source` out of these records: the work '
                    'that the key named was not found, could not be opened, or does not state the result in the form '
                    'the library has. The paper does not cite a work in the place of a proof of these results. It '
                    'proves them from the proof in words of the record, so a record among them that was not written in '
                    'this step was written again from the Lean and compared by a session that did not write it.', '',
                    *[f'- `{name}`' + (': written again and compared' if name in rewritten else '') for name in lost]]))
            gone = [row for row in sources if row.get('status') == 'removed']
            if gone:
                # The session says in `note` where it searched for a work that it did not find. The work folder goes at
                # the end, so its words are kept here.
                self.decide(f'Step {step}: the sources', '\n'.join([
                    'Removed from the bibliography, because the session that checks the sources did not find the work '
                    'in a registry of publications. Where it searched, in its own words:', '',
                    *[f"- {row['key']}" + (f": {collapsed(row['note'])}" if is_text(row.get('note')) else '')
                      for row in gone]]))
        write_json(target / 'findings.json', findings)
        write_json(target / 'sources.json', sources)
        write_json(target / 'verdicts.json', verdicts)
        write_json(target / 'requests.json', answers)
        # The exit check.
        current = package.read_records(records)
        problems = package.index_problems(index, self.root, self.statement_hash, self.allowed, current)
        judged = {verdict['declaration'] for verdict in verdicts}
        problems += [f"the record of {item['declaration']} was listed and has no verdict" for item in todo
                     if item['declaration'] not in judged]
        keys = package.bibliography_keys(package.read_text(bibliography))
        verified = {row['key'] for row in sources if row.get('status') == 'verified'}
        problems += [f"the record of {row['declaration']} cites {item['key']}, which is not verified in the bibliography"
                     for item in package.cited(records, index, keys | known) for row in item['records']
                     if item['key'] not in keys or item['key'] not in verified]
        if problems:
            raise Stop('the records do not pass their check: ' + '; '.join(problems))
        if dropped:
            self.decide(f'Step {step}: the records', 'The records of declarations the library no longer has were deleted: '
                        + ', '.join(f'`{name}`' for name in dropped) + '.')
        # What a comparer says of a record that it corrected is kept in the decisions, since the work folder goes at
        # the end; its instruction has it say there as well which part of a record it could not compare.
        corrected = [verdict for verdict in verdicts
                     if verdict['verdict'] == 'corrected' and is_text(verdict.get('difference'))]
        if corrected:
            self.decide(f'Step {step}: what the comparison of the records corrected', '\n'.join(
                f"- `{verdict['declaration']}`: {collapsed(verdict['difference'])}" for verdict in corrected))
        return findings

    def records(self):
        arranged = self.work / 'lib' / '4-arranged'
        # The records that stand were written by the research, so the list is made against the research's index.
        # The index of the selection already holds the root as a derivation proves it; against that index the
        # root's record, which tells the proof the research gave, would count as written for the derivation.
        self.bring_records('5', arranged / 'lean', read_json(arranged / 'index.json'),
                           canon.read_index(self.work / 'source' / 'canon' / 'index.json'), arranged / 'records',
                           arranged / 'bibliography.bib', [], self.work / 'lib' / '5-records')

    # -- stage 2, step 6: draft and fold-back -----------------------------------------------------------

    def draft(self):
        arranged, records = self.work / 'lib' / '4-arranged', self.work / 'lib' / '5-records'
        index = read_json(arranged / 'index.json')
        view = package.make_view(self.work / 'view' / '4', arranged / 'lean', records / 'records',
                                 records / 'bibliography.bib', index, self.work / 'source', self.settings,
                                 self.proof_account(index))
        code = self.paper_run(view, self.work / 'draft', draft=True, main=self.paper_main())
        lacking = [name for name in ('plan.json', 'study.md', 'draft.json') if not (self.work / 'draft' / name).is_file()]
        if code != 0 or lacking:
            raise Stop(f'the paper command did not make the draft: exit code {code}'
                       + ('; missing: ' + ', '.join(lacking) if lacking else ''))
        draft = read_json(self.work / 'draft' / 'draft.json')
        if not all(isinstance(draft.get(key), list) for key in ('statements', 'formulas', 'gaps', 'citations')):
            raise Stop('draft.json does not hold "statements", "formulas", "gaps" and "citations"')

    def record_disagreements(self, draft):
        """The elements whose record says, in its statement in words, something that its Lean statement does not.

        The comparison of the draft reports this beside its verdict on a drafted statement or formula,
        and the paper command keeps it in the `draft` event of its log. Returns what was reported, by
        element."""
        log = self.work / 'draft' / 'log.json'
        event = next((e for e in reversed(read_json(log) if log.is_file() else []) if e.get('event') == 'draft'), {})
        states = {item.get('label'): item.get('element') for item in draft['statements'] + draft['formulas']}
        found = {}
        for entry in event.get('record_disagreements') or []:
            name = states.get(entry.get('label'))
            if name and is_text(entry.get('record_disagreement')):
                found[name] = ' '.join(filter(None, [found.get(name), entry['record_disagreement'].strip()]))
        return found

    def search_sources(self):
        """Step 6, before the fold-back: the search for sources of the results that the draft asks to cite.

        The search is made on the library and the records of step 5, by the session that checks
        sources. A source that states a result in the form the library has is entered into the record.
        A source that states a stronger or a more general form is not entered: the session reports it,
        and it becomes a gap of the draft, so that the fold-back can give the library that form. The
        draft with these gaps is <lib>/6-sources/draft.json, which the later steps of step 6 read in
        the place of the draft that the paper command made. Such a gap carries the key of the source,
        the place in it, and the name of the result; where the element is a numbered statement of the
        draft that has no gap of its own, it is that statement's gap."""
        arranged, written, target = (self.work / 'lib' / name for name in ('4-arranged', '5-records', '6-sources'))
        index = read_json(arranged / 'index.json')
        draft = read_json(self.work / 'draft' / 'draft.json')
        requests = [{'declaration': c['element'], 'result': c['result'], 'reason': c['reason']}
                    for c in draft['citations'] if c['element'] in index['entries']]
        self.bring_records('6-search', arranged / 'lean', index, index, written / 'records', written / 'bibliography.bib',
                           requests, target, read_json(written / 'sources.json'))
        answers = {answer.get('declaration'): answer for answer in read_json(target / 'requests.json')
                   if isinstance(answer, dict)}
        stated = {item['element']: item for item in draft['statements']}
        sections = read_json(self.work / 'draft' / 'plan.json')['sections']
        for number, request in enumerate(requests, 1):
            name = request['declaration']
            stronger = answers.get(name, {}).get('stronger')
            if not stronger:
                continue
            item = stated.get(name)
            free = item is not None and not item.get('gap')
            draft['gaps'].append({
                'id': f'c{number}', 'kind': 'statement' if free else 'assertion',
                'section': item['section'] if item else sections[0]['id'], 'label': item['label'] if free else None,
                'host': None, 'element': name, 'wanted': stronger['states'].strip(),
                'has': f'`{name}`, which is weaker or more special',
                'reason': f"The work {stronger['key']} states this form ({stronger['where'].strip()}), and the "
                          "library's form of the result follows from it.",
                'closed_by': None, 'source': stronger['key'], 'where': stronger['where'].strip(),
                'result': request['result']})
            if free:
                item['gap'] = f'c{number}'
        # A result that is an instance of a general theorem which a source states: the paper will state the result,
        # cite the theorem and give the specialisation as its proof (compare_draft decides which of these stand).
        draft['instances'] = [
            {'element': request['declaration'], 'result': request['result'],
             **{key: answers[request['declaration']]['instance'][key].strip()
                for key in ('key', 'where', 'states', 'specialisation')}}
            for request in requests if isinstance(answers.get(request['declaration'], {}).get('instance'), dict)]
        write_json(target / 'draft.json', draft)

    def foldback(self):
        arranged, folded = self.work / 'lib' / '4-arranged', self.work / 'lib' / '6-folded'
        index = read_json(arranged / 'index.json')
        entries = index['entries']
        draft = read_json(self.work / 'lib' / '6-sources' / 'draft.json')
        items = [{'id': gap['id'], 'from': 'source' if gap.get('source') else 'draft', 'declaration': gap['element'],
                  'kind': gap['kind'],
                  'detail': f"{package.sentence(gap['reason'])} What the library has: {gap['has']}", 'wanted': gap['wanted']}
                 for gap in draft['gaps']]
        # What the writers of the records found before this step: in step 5, and in the search for sources, where a
        # record that lost its header key `source` was written again from the Lean (bring_records).
        found = [finding for name in ('5-records', '6-sources')
                 for finding in read_json(self.work / 'lib' / name / 'findings.json')]
        items += [{'id': f'r{number}', 'from': 'records', 'declaration': finding['declaration'], 'kind': finding['kind'],
                   'detail': finding['detail']}
                  for number, finding in enumerate(found, 1)]
        by_part, outcome = {}, []
        for item in items:
            entry = entries.get(item['declaration'])
            # What the writer of a record found in a definition module is no item for a session, since the module stays
            # as it was posed. What the paper wants said near a declaration of one is stated in another module.
            if entry is None or (item['from'] == 'records' and entry['module'] in self.definitions):
                outcome.append({**item, 'part': None, 'closed': False, 'declarations': [],
                                'note': 'The declaration it concerns is in no part: it is not in the library, or it '
                                        'stands in a definition module, which stays as it was posed.'})
            else:
                by_part.setdefault(depmap.folder_of(entry['module']), []).append(item)
        modules = [module for module, _ in canon.library_modules(arranged / 'lean', self.library)]
        library, records = tree('lean/', arranged / 'lean'), tree('records/', self.work / 'lib' / '6-sources' / 'records')
        target = self.work / 'lib' / '6-parts'

        def fold(part, given_items):
            inside = lambda module: depmap.folder_of(module) == part
            given = {**library, **records, 'items.json': as_json(given_items), 'part.json': as_json({
                'id': part, 'modules': [m for m in modules if inside(m) and m not in self.definitions],
                'interface': package.interface(index, [m for m in modules if inside(m)],
                                               (self.root, self.state['main']))})}

            def read(output):
                report = Sessions.load(output / 'report.json')  # first: a report that does not parse goes back to a session
                files, deleted, problems = package.part_output(output, report, arranged / 'lean', inside,
                                                               self.definitions, inside)
                answers = {a.get('id'): a for a in report.get('items', []) if isinstance(a, dict)}
                for item in given_items:
                    answer = answers.get(item['id'], {})
                    if type(answer.get('closed')) is not bool:
                        problems.append(f"report.json does not say whether the item {item['id']} is closed")
                    elif answer['closed'] and item['from'] != 'records' and not (
                            isinstance(answer.get('declarations'), list) and answer['declarations']):
                        problems.append(f"the item {item['id']} is closed and report.json names no declaration that closes it")
                    elif not answer['closed'] and not is_text(answer.get('note')):
                        problems.append(f"the item {item['id']} is not closed and report.json gives no reason")
                if not problems and (files or deleted):
                    problems, _ = self.library_ok('fold-' + output.parent.name, base=arranged / 'lean', replace=files,
                                                  delete=deleted)
                if problems:
                    raise Unusable(problems)
                return {'files': files, 'deleted': deleted, 'report': report}

            return self.discardable(f'Step 6: the fold-back of the part {part}', lambda: self.task(
                'foldback', given, read, self.sessions.writer, label=part.replace('.', '-'), names={'part': part}))

        parts = sorted(by_part)
        results = self.sessions.side_by_side([lambda part=part: fold(part, by_part[part]) for part in parts])
        accepted = []
        target.mkdir(parents=True, exist_ok=True)
        for part, result in zip(parts, results):
            if result is None:
                continue
            label = part.replace('.', '-')
            for relative, text in result['files'].items():
                write_text(target / label / 'lean' / relative, text)
            write_json(target / label / 'report.json', {**result['report'], 'deleted': result['deleted']})
            accepted.append((part, result))
        if accepted:
            new, merged, discarded = self.merge_parts(
                'Step 6: the fold-back', 'fold', arranged / 'lean', index,
                [(part, result['files'], result['deleted']) for part, result in accepted],
                package.read_records(self.work / 'lib' / '6-sources' / 'records'), folded / 'lean')
        else:
            # Nothing changed, so the library and its index are those of step 4, and nothing is built for them.
            shutil.copytree(arranged / 'lean', folded / 'lean')
            new, merged, discarded = index, [], []
        reports = {part: result['report'] for part, result in accepted}
        for part in parts:
            for item in by_part[part]:
                answer = next((a for a in reports.get(part, {}).get('items', [])
                               if isinstance(a, dict) and a.get('id') == item['id']), {})
                # A report can give null where it has nothing to say: the declarations of an item it did not close, a note.
                closes = [name for name in answer.get('declarations') or []
                          if isinstance(name, str) and name in new['entries']]
                # An item of the records can be done by taking a declaration out, and then it has none to name.
                closed = bool(part in merged and answer.get('closed') and (closes or item['from'] == 'records'))
                outcome.append({**item, 'part': part, 'closed': closed, 'declarations': closes if closed else [],
                                'note': str(answer.get('note') or '') if part in merged else
                                'The part was discarded, so the library keeps the form it had.'})
        write_json(folded / 'index.json', new)
        write_json(folded / 'foldback.json', {'items': outcome, 'merged': merged, 'discarded': discarded})
        lines = [f"- {item['id']} ({item['from']}, `{item['declaration']}`): "
                 + ('closed' + (' by ' + ', '.join(f'`{name}`' for name in item['declarations'])
                                if item['declarations'] else '') if item['closed']
                    else 'not closed') + (f". {item['note'].strip()}" if item['note'].strip() else '') for item in outcome]
        self.decide('Step 6: the fold-back', '\n'.join(lines) or 'Nothing was to be folded back.')

    def records_again(self):
        folded, arranged, searched = (self.work / 'lib' / name for name in ('6-folded', '4-arranged', '6-sources'))
        index = read_json(folded / 'index.json')
        draft = read_json(searched / 'draft.json')
        outcome = {item['id']: item for item in read_json(folded / 'foldback.json')['items']}
        raised = [gap for gap in draft['gaps'] if gap.get('source')]
        # A declaration that the fold-back gave the library in the form of a source. The session that checks sources
        # opens the source once more, and enters it into the record only if it states the declaration as it now is.
        requests = [{'declaration': outcome[gap['id']]['declarations'][0], 'result': gap['result'], 'source': gap['source'],
                     'reason': f"This declaration was added so that the library states the form that {gap['source']} "
                               f"was found to state ({gap['where']})."}
                    for gap in raised if outcome.get(gap['id'], {}).get('closed')]
        disagreeing = {name: text for name, text in self.record_disagreements(draft).items() if name in index['entries']}
        late = self.bring_records('6', folded / 'lean', index, read_json(arranged / 'index.json'), searched / 'records',
                                  searched / 'bibliography.bib', requests, folded, read_json(searched / 'sources.json'),
                                  disagreeing)
        entered = {answer.get('declaration'): answer for answer in read_json(folded / 'requests.json')
                   if isinstance(answer, dict)}
        gaps = {gap['element']: gap for gap in raised}
        # The works that are verified now, after the records of the fold-back were written: a theorem of which a
        # result is an instance is cited by the paper only while a record still cites its work.
        verified = {row.get('key') for row in read_json(folded / 'sources.json') if row.get('status') == 'verified'}
        lines = []
        for answer in read_json(searched / 'requests.json'):
            name = answer.get('declaration') if isinstance(answer, dict) else None
            if not name:
                continue
            gap, note = gaps.get(name), f" {answer['note'].strip()}" if is_text(answer.get('note')) else ''
            instance = answer.get('instance') if isinstance(answer.get('instance'), dict) \
                and answer['instance'].get('key') in verified else None
            # What the paper does with a result that a cited general theorem contains, when the library keeps its form.
            specialised = (f" {instance['key']} states a general theorem of which the result is an instance "
                           f"({collapsed(instance['where'])}). The paper states the result in the library's form, cites "
                           'that theorem and gives the specialisation as its proof; the library proves the result by '
                           'an argument of its own.') if instance else ''
            if answer.get('found'):
                lines.append(f"- `{name}`: cited from {answer.get('key')}.{note}")
            elif gap is None and instance:
                lines.append(f'- `{name}`: no source found that states it in the form the library has.{specialised}{note}')
            elif gap is None:
                lines.append(f'- `{name}`: no source found that states it in the form the library has; the paper proves '
                             f'it.{note}')
            else:
                item = outcome.get(gap['id'], {})
                said = (f"- `{name}`: {gap['source']} states a stronger or more general form ({gap['where']}): "
                        f"{package.sentence(gap['wanted'])}")
                if item.get('closed'):
                    new = item['declarations'][0]
                    checked = entered.get(new, {})
                    lines.append(f'{said} The fold-back gave the library that form as `{new}`. ' + (
                        f"Where the paper states it, the paper cites it from {checked.get('key')} and does not prove it."
                        if checked.get('found')
                        else 'The check of the source did not find that it states the declaration as it now is, so '
                             'where the paper states it, the paper proves it.'
                             + (f" {checked['note'].strip()}" if is_text(checked.get('note')) else '')))
                elif instance:
                    lines.append(f'{said} The library could not be brought to that form, so it keeps its own. '
                                 + package.sentence(item.get('note', '').strip() or 'The fold-back did not take the gap up.')
                                 + specialised)
                else:
                    lines.append(f'{said} The library could not be brought to that form, so it keeps its own, and the '
                                 f'paper proves `{name}`. '
                                 + package.sentence(item.get('note', '').strip() or 'The fold-back did not take the gap up.')
                                 + ' A reader who knows the source will ask why the paper does not cite it; this is '
                                   'the answer.')
        if lines:
            self.decide('Step 6: the sources the draft asked for', '\n'.join(lines))
        # The paper cites a work in the place of a proof where it states a result whose record names the work in its
        # header. Where such a work was not opened in full, the decisions name it, and the state keeps it for the report.
        rows = [row for row in read_json(folded / 'sources.json') if row.get('status') == 'verified']
        partly = partly_opened(rows, [(item['key'], record['declaration'])
                                      for item in package.cited(folded / 'records', index, {row['key'] for row in rows})
                                      for record in item['records'] if record['header']])
        if partly:
            self.decide('Step 6: sources that were not opened in full', '\n'.join([
                'The header of each of these records names a work as the source of its result, and where the paper '
                'states such a result it cites the work in the place of a proof. No session that checked the sources '
                'reported that it opened the full text of these works, so what the records say of a work was held '
                'against no more than what was opened of it.', '',
                *[f'- {work}: ' + ', '.join(names) for work, names in partly.items()]]))
        if disagreeing:
            self.decide('Step 6: records whose statement said more than the Lean statement', '\n'.join([
                'The comparison of the draft found that the statement in words of these records asserts something that '
                'the Lean statement does not. Each was written again from the Lean and compared by a session that did '
                'not write it. A remark that is true and worth keeping stands in the explanation of the record.', '',
                *[f'- `{name}`: {collapsed(text)}' for name, text in sorted(disagreeing.items())]]))
        if late:
            self.decide('Step 6: what the writers of the records found after the fold-back', '\n'.join([
                'The writers of the records of what the fold-back changed reported '
                f"{package.counted(len(late), 'further finding')}. The fold-back is one pass, so the library was not "
                'changed for what they reported:', '',
                *[f"- `{finding['declaration']}` ({finding['kind']}): {collapsed(finding['detail'])}" for finding in late]]))
        return {'partly_opened': list(partly)}

    def compare_draft(self):
        folded, target = self.work / 'lib' / '6-folded', self.work / 'lib' / '6-draft'
        index, before = read_json(folded / 'index.json'), read_json(self.work / 'lib' / '4-arranged' / 'index.json')
        entries = index['entries']
        draft = read_json(self.work / 'lib' / '6-sources' / 'draft.json')
        closed = {item['id']: item['declarations'][0] for item in read_json(folded / 'foldback.json')['items']
                  if item['closed'] and item['declarations']}
        gaps = {gap['id']: gap for gap in draft['gaps']}
        # A drafted text was made from the record of its element. Where that record said more than the Lean
        # statement and was written again, the text is compared with the declaration as a changed one is.
        disagreeing = self.record_disagreements(draft)

        def changed(name):
            return name is not None and (name not in entries or name not in before['entries']
                                         or entries[name]['source_sha'] != before['entries'][name]['source_sha']
                                         or name in disagreeing)

        def row(rid, kind, item, text, declaration):
            declaration = declaration if declaration in entries else None
            record = folded / 'records' / (name_path(declaration) + '.md') if declaration else None
            lean = canon.declaration_text(package.read_text(folded / 'lean' / entries[declaration]['file']),
                                          entries[declaration]['span']) if declaration else ''
            return {'id': rid, 'kind': kind, 'label': item.get('label'), 'section': item.get('section'), 'draft': text,
                    'declaration': declaration, 'lean': lean,
                    'record': package.read_text(record) if record and record.is_file() else ''}

        rows, placed = [], set()
        for kind, prefix, listed in (('statement', 's:', draft['statements']), ('formula', 'f:', draft['formulas'])):
            for item in listed:
                gap = item.get('gap')
                if gap:
                    placed.add(gap)
                    rows.append(row(gap, kind, item, item['text'], closed.get(gap) or item.get('element')))
                elif changed(item.get('element')):
                    rows.append(row(prefix + item['label'], kind, item, item['text'], item['element']))
        rows += [row(gid, gap['kind'], gap, gap['wanted'], closed.get(gid)) for gid, gap in gaps.items() if gid not in placed]
        verdicts = []
        if rows:
            given = {'rows.json': as_json(rows), **tree('lean/', folded / 'lean'), **tree('records/', folded / 'records')}

            def read(output):
                found = {v.get('id'): v for v in Sessions.load(output / 'verdicts.json', list) if isinstance(v, dict)}
                problems = []
                for item in rows:
                    verdict = found.get(item['id'], {})
                    if verdict.get('verdict') not in ('same', 'rewritten', 'cut'):
                        problems.append(f"{item['id']} has no verdict of \"same\", \"rewritten\" or \"cut\"")
                    elif verdict['verdict'] == 'rewritten' and not is_text(verdict.get('text')):
                        problems.append(f"{item['id']} is rewritten and verdicts.json does not give the text")
                    elif verdict['verdict'] != 'cut' and item['declaration'] is None:
                        problems.append(f"{item['id']}: no declaration states it, so it is cut")
                if problems:
                    raise Unusable(problems)
                return [found[item['id']] for item in rows]

            verdicts = self.task('draft-compare', given, read, self.sessions.assessor)
        judged = {verdict['id']: verdict for verdict in verdicts}
        by_id = {item['id']: item for item in rows}
        for kind, prefix, listed in (('statement', 's:', draft['statements']), ('formula', 'f:', draft['formulas'])):
            for item in listed:
                verdict = judged.get(item.get('gap') or prefix + item['label'])
                if verdict is None:
                    continue
                if verdict['verdict'] == 'cut':
                    item['cut'] = True
                    continue
                if verdict['verdict'] == 'rewritten':
                    item['text'] = verdict['text']
                item['element'] = by_id[verdict['id']]['declaration']
        for gid, gap in gaps.items():
            gap['closed_by'] = closed[gid] if gid in closed and judged[gid]['verdict'] != 'cut' else None
        problems = [f"the drafted {kind} {item.get('label')} has no declaration that states it"
                    for kind, listed in (('statement', draft['statements']), ('formula', draft['formulas']))
                    for item in listed if not item.get('cut') and item.get('element') not in entries]
        if problems:
            raise Stop('the draft asks for more than the library has: ' + '; '.join(problems))
        # What the draft carries to the paper about the literature. A result is taken from a cited general theorem
        # by a specialisation when its element is still in the library, the library was not given the form of the
        # source after all, and the work is verified. And the paper is held to the words of the cited works: for
        # every sentence of a record that cites a work, the place and what the work says there.
        sources = [row for row in read_json(folded / 'sources.json') if row.get('status') == 'verified']
        verified = {row['key'] for row in sources}
        given_form = {gap['element'] for gap in gaps.values() if gap.get('source') and gap.get('closed_by')}
        draft['instances'] = [entry for entry in draft['instances']
                              if entry['element'] in entries and entry['element'] not in given_form
                              and entry['key'] in verified]
        draft['attributions'] = [{'key': row['key'], **{field: entry[field] for field in ATTRIBUTION}}
                                 for row in sources for entry in row.get('attributions') or []
                                 if entry.get('declaration') in entries]
        target.mkdir(parents=True, exist_ok=True)
        for name in ('plan.json', 'study.md'):
            shutil.copyfile(self.work / 'draft' / name, target / name)
        write_json(target / 'draft.json', draft)
        write_json(target / 'verdicts.json', verdicts)
        cut = [verdict['id'] for verdict in verdicts if verdict['verdict'] == 'cut']
        rewritten = [verdict['id'] for verdict in verdicts if verdict['verdict'] == 'rewritten']
        if cut or rewritten:
            self.decide('Step 6: the draft brought to the library', 'Cut from the draft, because no declaration states '
                        'it: ' + (', '.join(cut) or 'nothing') + '. Restated as the declaration says it: '
                        + (', '.join(rewritten) or 'nothing') + '.')
        # A proof of the paper also rests on the work of a general theorem from which the paper proves a result by a
        # specialisation, and no header names such a work (records_again names the works that a header names).
        partly = partly_opened(sources, [(entry['key'], entry['element']) for entry in draft['instances']])
        if partly:
            self.decide('Step 6: general theorems whose work was not opened in full', '\n'.join([
                'The paper proves each of these results from a general theorem of a work by a specialisation, and '
                'cites the work for the theorem. No session that checked the sources reported that it opened the full '
                'text of these works, so the theorem as the paper cites it, and what the records say of the work, '
                'were held against no more than what was opened of it.', '',
                *[f'- {work}: ' + ', '.join(names) for work, names in partly.items()]]))
        return {'partly_opened_theorems': list(partly)}

    # -- stage 2, step 7: the freeze --------------------------------------------------------------------

    def freeze(self):
        folded, lean = self.work / 'lib' / '6-folded', self.package / 'lean'
        index = read_json(folded / 'index.json')
        entries, main = index['entries'], self.state['main']
        shutil.copytree(folded / 'lean', lean)
        shutil.copytree(folded / 'records', self.package / 'records')
        shutil.copyfile(folded / 'bibliography.bib', self.package / 'records' / 'bibliography.bib')
        modules = dict(canon.library_modules(lean, self.library))
        stale = [module for module in set(modules) | set(index['modules'])
                 if module not in modules or module not in index['modules']
                 or package.sha256_file(modules[module]) != index['modules'][module]['sha256']]
        if stale:
            raise Stop('the index of step 6 is not of the bytes that are frozen: ' + ', '.join(sorted(stale)))
        project = package.lake_project(self.settings)
        build = package.build_files(self.library, self.name, project, self.state['version'],
                                    (lean / (self.library + '.lean')).is_file())
        for name, text in build.items():
            write_text(lean / name, text)
        toolchain = build['lean-toolchain'].strip()
        # Challenge.lean holds the root as it was posed: in the module of the first commit that held it (start).
        first, root_module = self.work / 'first' / 'lean', self.state['posed_module']
        decision = read_json(self.work / 'lib' / '0-selected' / 'decision.json')
        title = read_json(self.work / 'lib' / '6-draft' / 'plan.json')['title']
        records = package.read_records(self.package / 'records')
        record = records.get(name_path(self.root))
        models = list(dict.fromkeys([self.sessions.writer['model'], self.sessions.assessor['model']]))
        stage = self.work / 'stage' / 'lake'
        lake = package.lake_command(self.settings)
        environment = self.settings['lean']['env']  # Lake runs in the Lean environment, as every compile of the run does

        def registry(compared):
            # The root stands in Challenge.lean as it was posed. The main theorem is stated after it only when it
            # is another theorem: with the root as the main theorem, the root would be declared there twice.
            both = main != self.root and main in compared
            texts = {'Challenge.lean': package.challenge_text(first, self.definitions, root_module,
                                                              entries[main]['statement'] if both else None),
                     'Solution.lean': package.solution_text([entries[self.root]['module']]
                                                            + ([entries[main]['module']] if both else [])),
                     'comparator.json': as_json(package.comparator(compared)),
                     'Check.lean': package.check_text([entries[self.root]['module'], entries[main]['module']],
                                                      [self.root, main]),
                     'formalization.yaml': package.yaml_text(package.formalization(
                         title, decision, package.read_text(folded / 'bibliography.bib'), self.config,
                         self.config['licence'], models, self.library, compared, record,
                         {name: entries[name]['module'] for name in compared}, toolchain,
                         {name: ((records.get(name_path(name)) or {}).get('sections') or {}).get('Statement')
                          for name in compared},
                         sorted({axiom for name in (self.root, main) for axiom in entries[name]['axioms']})))
                     + '\n'}
            for name, text in texts.items():
                write_text(lean / name, text)
                write_text(stage / name, text)
            return texts['Challenge.lean']

        def built(compared):
            """Lake on the staged project: the build, then the statements of Challenge.lean; returns what failed.

            A statement of Challenge.lean is held against the library's by the hash of its term (`term`,
            canon.extraction_source). The hash of the index holds the names of the binders as well, and Lean names a
            binder that a statement leaves without a name, such as `[Field K]`, after the module. Challenge.lean is
            another module than the library's, so by that hash such a statement never is the library's."""
            code, out, err = package.lake_run(lake, stage, 'build', env=environment)
            self.sessions.event('check', check='lake build', problems=[] if code == 0 else [out + err])
            if code != 0:
                return f'lake build ended with exit code {code}: ' + out + err
            terms = []  # of the statements of Challenge.lean, and of the library's modules that hold the compared theorems
            for top, holders in (('Challenge', ['Challenge']),
                                 (self.library, sorted({entries[name]['module'] for name in compared}))):
                write_text(stage / (canon.EXTRACT_MODULE + '.lean'), canon.extraction_source(top, holders, []))
                code, out, err = package.lake_run(lake, stage, 'env', 'lean', canon.EXTRACT_MODULE + '.lean',
                                                  env=environment)
                (stage / (canon.EXTRACT_MODULE + '.lean')).unlink()
                if code != 0:
                    return (f"the statements of {', '.join(holders)} could not be extracted: exit code {code}: "
                            + out + err)
                terms.append({row['name']: row['term'] for row in canon.parse_rows(out)[0]})
            posed, proved = terms
            differing = [name for name in compared if posed.get(name) != proved[name]]
            return ('Challenge.lean does not state as the library does: ' + ', '.join(differing)) if differing else None

        if stage.exists():
            remove_tree(stage)
        shutil.copytree(lean, stage)
        if project is not None:
            manifest = read_json(lean / 'lake-manifest.json')
            packages = project / read_json(project / 'lake-manifest.json').get('packagesDir', '.lake/packages')
            problems = package.packages_problems(manifest, packages)
            if problems:
                raise Stop('; '.join(problems))
            write_text(stage / 'lake-manifest.json', json.dumps({**manifest, 'packagesDir': packages.as_posix()}, indent=1) + '\n')
        compared, failed = [self.root], None
        named = entries[main]['statement_uses']
        if main != self.root and all(used in entries and entries[used]['module'] in self.definitions for used in named):
            measure = package.challenge_measure(registry([self.root, main]))
            limits = [fail for fail in measure['fails'] if 'imports' not in fail]
            failed = '; '.join(limits) if limits else built([self.root, main])
            if failed is None:
                compared = [self.root, main]
            else:
                self.decide('Step 7: what is compared', f'The root alone is compared. With the main theorem `{main}` '
                            f'added to Challenge.lean: {failed}')
        elif main != self.root:
            self.decide('Step 7: what is compared', f'The root alone is compared: the statement of the main theorem '
                        f'`{main}` names declarations outside the definition modules ('
                        + ', '.join(f'`{used}`' for used in named
                                    if used not in entries or entries[used]['module'] not in self.definitions)
                        + '), so it cannot be stated in Challenge.lean. It is named in formalization.yaml only.')
        if compared == [self.root]:
            measure = package.challenge_measure(registry(compared))
            failed = built(compared)
            if failed is not None:
                raise Stop(failed)
        code, out, err = package.lake_run(lake, stage, 'env', 'lean', 'Check.lean', env=environment)
        if code != 0:
            raise Stop(f'lake env lean Check.lean ended with exit code {code}: ' + out + err)
        axioms = package.axioms_printed(out)
        problems = [f'Check.lean prints no axioms line for {name}' for name in (self.root, main) if name not in axioms]
        problems += [f'{name} depends on axioms that the instance does not allow: '
                     + ', '.join(sorted(set(found) - set(self.allowed)))
                     for name, found in axioms.items() if set(found) - set(self.allowed)]
        problems += package.definition_problems(lean, first, self.definitions)
        if entries[self.root]['statement_hash'] != self.statement_hash:
            problems.append('the statement of the root is not the statement that was posed')
        problems += package.registry_problems(lean, self.config['licence'])
        if problems:
            raise Stop('the frozen library does not pass its check: ' + '; '.join(problems))
        remove_tree(stage)
        package.make_view(self.work / 'view' / 'frozen', folded / 'lean', self.package / 'records',
                          folded / 'bibliography.bib', index, self.work / 'source', self.settings,
                          self.proof_account(index))
        requires = ', '.join(f"{p['name']} {p.get('inputRev') or p['rev'][:12]}" for p in
                             read_json(lean / 'lake-manifest.json')['packages'] if not p.get('inherited'))
        # The instance may allow an axiom beyond the three that the registry's comparator permits (comparator.json).
        # A compared theorem that depends on one passes the check above, and the registry will not take it.
        outside = sorted({axiom for name in compared for axiom in axioms[name]} - set(package.PERMITTED_AXIOMS))
        fails = measure['fails'] + ([f"The compared theorems depend on {', '.join(outside)}, which the settings of the "
                                     "research allow; the registry's comparator permits "
                                     + ', '.join(package.PERMITTED_AXIOMS) + ' only'] if outside else [])
        write_json(self.work / 'freeze.json', {**package.freeze_hashes(self.package), 'compared': compared,
                                               'axioms': {name: axioms[name] for name in (self.root, main)},
                                               'check_output': out, 'toolchain': toolchain, 'requires': requires,
                                               'title': title, 'fails': fails})

    # -- stage 3: history and knowledge archive ---------------------------------------------------------

    def archive(self):
        info = package.knowledge_archive(self.instance, self.state['run']['commit'], self.package / 'knowledge',
                                         self.name, self.account_names)
        wanted = lambda name: name.startswith(('knowledge/', 'canon/approaches/', 'canon/questions/', 'canon/history/'))
        members = package.archive_members(self.package / 'knowledge' / info['archive'], wanted)
        write_json(self.work / 'history' / 'ledger.json', package.ledger(members))
        write_json(self.work / 'history' / 'archive.json', info)

    def history(self):
        archive = read_json(self.work / 'history' / 'archive.json')
        rows = read_json(self.work / 'history' / 'ledger.json')
        path = self.package / 'knowledge' / archive['archive']
        # The archive is unpacked once. What a line of the ledger points to lies in the folder of its record
        # (package.event_members), so the members of those folders are taken, and each line is given its own.
        folders = tuple({row['record'].rsplit('/', 1)[0] + '/' for row in rows})
        members = package.archive_members(path, lambda name: name.startswith(folders))
        pointed = {row['event']: package.event_members(row, members) for row in rows}

        def given_members(group):
            return {'archive/' + name: members[name] for row in group for name in pointed[row['event']]}

        def write(number, group):
            def read(output):
                found = {e.get('event'): e for e in Sessions.load(output / 'entries.json', list) if isinstance(e, dict)}
                problems = [f"entries.json has no entry with a text for the event {row['event']}" for row in group
                            if not is_text(found.get(row['event'], {}).get('text'))]
                problems += [f"the entry of the event {row['event']} names another record than its ledger line"
                             for row in group if row['event'] in found
                             and found[row['event']].get('record', row['record']) != row['record']]
                for row in group:
                    entry = found.get(row['event'])
                    if entry and is_text(entry.get('text')):
                        problems += package.entry_problems(row['event'], entry['text'], entry.get('list', []))
                if problems:
                    raise Unusable(problems)
                return [{'event': row['event'], 'date': row['date'], 'kind': row['kind'], 'title': row['title'],
                         'elements': row['elements'], 'text': found[row['event']]['text'],
                         'list': found[row['event']].get('list') or [], 'record': row['record']} for row in group]

            return self.task('history-write', {'ledger.json': as_json(group), **given_members(group)},
                             read, self.sessions.writer, label=number)

        groups = package.batches(rows, package.HISTORY_BATCH)
        written = self.sessions.side_by_side([lambda n=n, g=g: write(n, g) for n, g in groups])

        def check(number, group, entries):
            given = {'entries.json': as_json([{key: entry[key] for key in ('event', 'date', 'text', 'list', 'record')}
                                              for entry in entries]), **given_members(group)}

            def read(output):
                found = {v.get('event'): v for v in Sessions.load(output / 'verdicts.json', list) if isinstance(v, dict)}
                problems = []
                for entry in entries:
                    verdict = found.get(entry['event'], {})
                    if verdict.get('verdict') not in ('stands', 'corrected'):
                        problems.append(f"the entry of the event {entry['event']} has no verdict of \"stands\" or \"corrected\"")
                    elif verdict['verdict'] == 'corrected' and not is_text(verdict.get('text')):
                        problems.append(f"the entry of the event {entry['event']} is corrected and no text is given")
                    elif verdict['verdict'] == 'corrected':
                        problems += package.entry_problems(entry['event'], verdict['text'], verdict.get('list', []))
                if problems:
                    raise Unusable(problems)
                corrected = lambda entry: found[entry['event']]['verdict'] == 'corrected'
                return [{**entry, 'verdict': found[entry['event']]['verdict'],
                         'text': found[entry['event']]['text'] if corrected(entry) else entry['text'],
                         'list': (found[entry['event']].get('list') or []) if corrected(entry) else entry['list']}
                        for entry in entries]

            found = self.task('history-read', given, read, self.sessions.assessor, label=number,
                              check=f"the reading of the timeline's entries for the events {entries[0]['event']} to "
                                    f"{entries[-1]['event']} against the records of the archive")
            # Not made: the entries stand as they were written, each with a verdict that says so.
            return found if found is not None else [{**entry, 'verdict': 'not read'} for entry in entries]

        read_through = self.sessions.side_by_side([lambda n=n, g=g, e=e: check(n, g, e)
                                                   for (n, g), e in zip(groups, written)])
        entries = []
        for (number, _), found in zip(groups, read_through):
            write_json(self.work / 'history' / 'entries' / (number + '.json'), found)
            entries += found
        problems = [f"the entry of the event {entry['event']} points to {entry['record']}, which is no member of the archive"
                    for entry in entries if entry['record'] not in members]
        if package.sha256_file(path) != package.manifest_sha(self.package / 'knowledge' / 'MANIFEST.md'):
            problems.append('the SHA-256 of the archive is not the one MANIFEST.md states')
        if problems:
            raise Stop('the history does not pass its check: ' + '; '.join(problems))
        write_text(self.package / 'history' / 'timeline.md', package.timeline(entries, self.root))

    # -- stage 4: map and paper -------------------------------------------------------------------------

    def depmap(self):
        # In this process, as the paper command is run. What the map command answers with exit code 2, a view
        # that cannot be read or a folder that cannot be written, is raised here and stops the step with its message.
        depmap.write(depmap.from_instance(self.work / 'view' / 'frozen'), self.package / 'dependency-map')

    def write_paper(self):
        out = self.work / 'paper'
        page = self.work / 'title-page.json'
        # The subject classification of the paper is the one that the selection chose for the registry.
        codes = read_json(self.work / 'lib' / '0-selected' / 'decision.json')['registry']['msc2020']
        write_json(page, {'authors': [{key: author[key] for key in ('name', 'address', 'email') if key in author}
                                      for author in self.config['authors']], 'msc2020': list(codes)})
        # The freeze wrote the title of the draft into lean/formalization.yaml, and the README and the entry in the
        # repository's README.md take the title of the paper. So the paper keeps the title of the draft: a session
        # of the paper command that returns a plan with another title is sent back (paper.produce, `keep_title`).
        code = self.paper_run(self.work / 'view' / 'frozen', out, from_draft=self.work / 'lib' / '6-draft', title_page=page,
                              main=self.paper_main(), keep_title=True)
        log = read_json(out / 'log.json') if (out / 'log.json').is_file() else []
        end = next((event for event in reversed(log) if event['event'] == 'end'), {})
        if code != 0:
            failing = [item for item in end.get('open') or [] if item['check'] in (paper.MACHINE, paper.TYPESETTING)]
            if not failing:
                raise Stop(f"the paper command ended with exit code {code}; the last `end` event of {out / 'log.json'} "
                           f"has the status {end.get('status', 'of no run that ended')}")
            # What the next start does with this manuscript, as paper_run decides it then from the same log.
            again = ('Started again, the command keeps the manuscript and makes its machine checks and its typesetting '
                     'once more, with their repair sessions. If the manuscript fails them again, the start after that '
                     'writes the paper anew from the draft and deletes the manuscript that failed.'
                     if paper.typeset_untried(log)
                     else 'Started again, the command writes the paper anew from the draft, with new sessions, and '
                          'deletes the manuscript that failed; copy the folder `paper` of the work folder first if you '
                          'want to keep it.')
            raise Stop('the manuscript of the paper does not pass, after the repairs that the paper command makes:\n'
                       + '\n'.join(f"- {item['check']}, after {item['after_repairs']} repairs: "
                                   + collapsed(str(problem))
                                   for item in failing for problem in item['problems'])
                       + f"\nThe last `end` event of {out / 'log.json'} has these problems in full.",
                       todo='Read the problems. Where they name the TeX command, or something it lacks, put that right '
                            'first. Otherwise nothing is to be repaired by hand. ' + again)
        target = self.package / 'paper'
        target.mkdir(parents=True, exist_ok=True)
        for name in ('paper.tex', 'paper.pdf', 'references.bib', 'correspondence.json'):
            if not (out / name).is_file():
                raise Stop(f'the paper command left no {name}')
            shutil.copyfile(out / name, target / name)
        closed = end.get('closed') or []
        if closed:
            self.decide('Stage 4: what the paper lost so that it says no more than the library', '\n'.join([
                'The bounded repairs of the paper command left these open, and it closed them without asking. A passage '
                'that was removed asserted mathematics that no declaration of the library states, or it said of a '
                'cited work something that the words copied from that work do not show. Whether the library should '
                'have had the mathematics is a question about the research; the paper cannot say more than the '
                'library, nor more about a work than was read.'
                + (' A passage that stays is the one exception: the comparison that reported it came after a repair '
                   'of the typesetting, and no repair follows that comparison.'
                   if any(entry['kind'] == 'uncovered' for entry in closed) else ''), '',
                *package.closed_lines(closed)]))
        kept = end.get('kept') or []

        def told(finding):
            """A finding of a reading in a sentence: where it is, the passage, and what the reader found."""
            if not isinstance(finding, dict):
                return collapsed(str(finding))
            said = [collapsed(str(finding.get('where') or '')) + ':' if finding.get('where') else '']
            # Each text whole: the log of the paper command, which holds the finding, goes with the work folder.
            said += ['"' + collapsed(str(finding['quote'])) + '"' if finding.get('quote') else '']
            said += [collapsed(str(finding[key])) for key in ('problem', 'difference') if finding.get(key)]
            return ' '.join(part for part in said if part) or collapsed(str(finding))

        if kept:
            self.decide('Stage 4: findings of the readings that the paper keeps', '\n'.join(
                f"- {package.sentence(told(item.get('finding')))} Kept because: {collapsed(str(item.get('reason')))}"
                for item in kept))

    # -- stage 5: documents -----------------------------------------------------------------------------

    def documents(self):
        freeze = read_json(self.work / 'freeze.json')
        decision = read_json(self.work / 'lib' / '0-selected' / 'decision.json')
        index = read_json(self.work / 'lib' / '6-folded' / 'index.json')
        entries, main = index['entries'], self.state['main']
        archive = read_json(self.work / 'history' / 'archive.json')
        timeline = [entry for path in sorted((self.work / 'history' / 'entries').glob('*.json')) for entry in read_json(path)]
        correspondence = read_json(self.package / 'paper' / 'correspondence.json')
        plan = read_json(self.work / 'paper' / 'plan.json')
        # The sessions of the run are in its own log and in the logs of its two runs of the paper command. Those of
        # this stage are left out: the figures go to the session that writes the prose of the README, and a stage
        # that is entered again gives that session the figures it gave before, or its accepted output is made again.
        # A start that the provider refused is no session: Sessions.launch writes a `session` event for it as for
        # every start, with the reason under `refused`, and starts the same session again.
        launched = [event for log in (self.sessions.log, *(read_json(self.work / name / 'log.json')
                                                           for name in ('draft', 'paper')))
                    for event in log if event['event'] == 'session' and not event.get('refused')
                    and event['kind'] not in ('readme-write', 'package-read')]
        models = list(dict.fromkeys(event['model'] for event in launched))
        # The numbered statements that the paper cites and does not prove; the library proves each of them.
        cited = [row['element'] for row in correspondence['statements'] if row['cited']]
        facts = package.package_facts(
            self.package, self.name, self.library, self.root, main, index, freeze, archive, timeline, correspondence,
            cited, plan['title'], freeze['toolchain'], freeze['requires'], models, len(launched),
            self.state['run']['commit'])
        write_json(self.work / 'facts.json', facts)
        # The text of the licence as the skill has it, with LF line endings: a checkout on Windows can give the
        # skill's file Windows line endings, and no text file of the package has them.
        write_text(self.package / 'LICENSE',
                   package.read_text(SKILL / 'finalize' / 'licences' / (self.config['licence'] + '.txt')))
        fails = freeze['fails']
        introduction = self.work / 'paper' / 'parts' / (plan['sections'][0]['id'] + '.tex')
        given = {'facts.json': as_json(facts), 'account.md': self.proof_account(index),
                 'introduction.tex': introduction.read_bytes(),
                 'timeline.md': (self.package / 'history' / 'timeline.md').read_bytes()}

        def prose(output):
            texts, problems = {}, []
            for name in ('outline.md', 'obtained.md'):
                if not (output / name).is_file() or not package.read_text(output / name).strip():
                    problems.append(f'output/{name} was not written')
                    continue
                texts[name], missing = package.fill(package.read_text(output / name), facts)
                problems += [f'{name} uses {{{{facts.{key}}}}}, and facts.json has no such key' for key in missing]
                # A placeholder in another form, such as one whose key holds a hyphen, is not filled and names no key.
                # It is refused here, where the session can still be told of it.
                if not missing and '{{facts.' in texts[name]:
                    problems.append(f'{name} holds a placeholder that is not filled: its form is {{{{facts.<key>}}}}, '
                                    'with a key of facts.json and nothing else between the full stop and the braces')
                # A link is read here, where the session can still be told of it. The final check reads every link
                # as well, and no step before it is made again. README.md and MANIFEST.sha256 are written after the
                # prose, so a link to one of them is left to that check.
                problems += [f'{name} links to {target}, which the package does not have; a link is a path relative to '
                             "the package's root" for target in package.unresolved_links(texts[name], self.package, self.package)
                             if target not in ('README.md', 'MANIFEST.sha256')]
            if problems:
                raise Unusable(problems)
            return texts

        # The result in words: the selection's sentence, and the proposition as the record of the root states it.
        # root.md is not printed. It is a document of the research: it poses a task, and it names the research's files.
        posed = ((package.read_records(self.package / 'records').get(name_path(self.root)) or {}).get('sections')
                 or {}).get('Statement') or ''
        result = decision['sentence'].strip() + (
            f'\n\nThe proposition that was posed, as the record of `{self.root}` states it:\n\n{posed.strip()}'
            if posed.strip() else '')

        def compose(texts):
            write_text(self.package / 'README.md', package.readme_text(
                facts, result, entries[self.root]['statement'],
                entries[main]['statement'], texts['outline.md'], texts['obtained.md'], freeze['check_output'],
                self.config, self.config['licence'], fails, cited,
                package.provenance(decision['registry'], self.package / 'lean' / 'formalization.yaml'),
                instances=correspondence['instances'], not_done=self.not_done()))

        texts = self.task('readme-write', given, prose, self.sessions.writer)
        compose(texts)
        unmade = self.not_done()
        copy = {'package/' + relative: path.read_bytes() for relative, path in package.files_under(self.package).items()
                if relative != 'knowledge/' + archive['archive']}

        def read_findings(output):
            findings = Sessions.load(output / 'findings.json', list)
            # The quote is empty in the one case the instruction names: a document that the reader could not read.
            if not all(isinstance(f, dict) and is_text(f.get('file')) and isinstance(f.get('quote'), str)
                       and is_text(f.get('problem')) for f in findings):
                raise Unusable(['every finding has "file", "quote" and "problem"; "quote" is a text, and it is empty only '
                                'for a document that could not be read'])
            return findings

        findings = self.task('package-read', copy, read_findings, self.sessions.assessor,
                             check="the reading of the package's documents by a session that has the package and nothing "
                                   'else') or []  # not made: nothing was found, and the report says that nobody looked
        if self.not_done() != unmade:
            compose(texts)  # the README says which checks were not made, and this reading is now one of them
        # A finding in one of the two prose sections is corrected by a session. Any other finding is in a sentence
        # that the program writes or that an earlier stage fixed, which no session of this stage may rewrite: it is
        # reported to the user with the package, and the run goes on.
        whole = collapsed(' '.join(texts.values()))
        findings = [{**f, 'in_prose': bool(f['quote'].strip()) and f['file'].endswith('README.md')
                     and collapsed(f['quote']) in whole} for f in findings]
        write_json(self.work / 'findings.json', findings)
        inside = [{key: f[key] for key in ('file', 'quote', 'problem')} for f in findings if f['in_prose']]
        outside = [f for f in findings if not f['in_prose']]
        if inside:
            again = {**given, 'findings.json': as_json(inside),
                     **{'previous/' + name: (self.work / self.state['accepted']['readme-write']['folder'] / 'output' / name).read_bytes()
                        for name in ('outline.md', 'obtained.md')}}
            texts = self.task('readme-write', again, prose, self.sessions.writer, label='correction')
            compose(texts)
            self.decide('Stage 5: the documents', 'The reader of the package found '
                        f"{package.counted(len(inside), 'fault')} in the two prose sections of the README; a session "
                        'corrected the prose.')
        if outside:
            self.decide('Stage 5: what the reader of the package found and the run did not correct', '\n'.join([
                'These passages stand in the package as they are. The program writes them, or an earlier stage fixed '
                'them, and no session of this stage may rewrite them.', '', *package.finding_lines(outside)]))
        write_text(self.package / 'MANIFEST.sha256', package.manifest_text(self.package))

    # -- stage 6: the final check, and the end ----------------------------------------------------------

    def final_check(self):
        problems = package.standalone_problems(self.package, self.work, self.account_names,
                                               read_json(self.work / 'freeze.json'))
        if problems:
            # No step before this one is made again, so a new start meets the same package and stops here again.
            raise Stop('the package does not pass its final check: ' + '; '.join(problems), todo=(
                'The final check reads the finished package. The steps that made the package have passed and are not '
                'made again, so the same command stops here again while the package is as it is. A file that was '
                'changed after its step is put back as it was. A fault that a session wrote into the package cannot be '
                'repaired in the work folder: the run is abandoned by removing its work folder, and the command then '
                'starts anew. A fault of the program is repaired in the program, after which the same command '
                'continues here.'))
        # The files that hold the account name or the name of its home folder as a word by itself stop nothing. They
        # are kept for the report.
        return {'account_words': package.account_words(self.package, self.account_names) if self.account_names else []}

    def finish(self):
        """Move the package into solved/, list it in the repository's README, write the report, delete the rest."""
        freeze, facts = read_json(self.work / 'freeze.json'), read_json(self.work / 'facts.json')
        decision = read_json(self.work / 'lib' / '0-selected' / 'decision.json')
        if self.package.exists():
            self.solved.parent.mkdir(parents=True, exist_ok=True)
            # One rename moves the whole folder or nothing. shutil.move copies and deletes where the rename is
            # refused, which can leave a part of the package in each place, and it moves the package into a folder
            # that already stands at the destination.
            rename_directory(self.package, self.solved)
        package.add_solved_entry(REPOSITORY / 'README.md', self.name,
                                 f"- [{facts['title']}](solved/{self.name}/README.md): {collapsed(decision['sentence'])} "
                                 + package.release_of(freeze['toolchain'])
                                 + (f", {freeze['requires']}" if freeze['requires'] else '')
                                 + f"; root `{self.root}`.")
        fails = freeze['fails']
        fill = []
        if not self.config['authors']:
            fill.append('`project.authors` and `project.responsible_maintainers` in `lean/formalization.yaml`: the '
                        'configuration names no author, and the registry requires people in both.')
        registry = decision['registry']
        # The registry asks a result that was known for a work that has it, and a work that gives context is none.
        # The works are read from the file the freeze wrote, which also lists the one the record of the root names.
        listed = package.provenance(registry, self.solved / 'lean' / 'formalization.yaml')['sources']
        if registry['origin'] != 'original' and not any(
                work.get('relationship') in ('formalizes', 'adapts', 'independently-proves') for work in listed):
            fill.append('`sources` in `lean/formalization.yaml`: the selection recorded the result as known, and '
                        'neither the selection nor the record of the root names a work that has it. The registry '
                        'requires at least one source with the relationship `formalizes`, `adapts` or '
                        '`independently-proves`.')
        fill += [f'{rule}. The registry will not accept the package as it is.' for rule in fails]
        fill.append('What the result is in the literature. '
                    'Under "Where the result comes from" the README says what the research\'s records hold: whose '
                    'question the result settles, where that was posed, and on what grounds the result is recorded '
                    'as original or as known. '
                    "The registry's review rejects a result for which it cannot identify a research area and a "
                    'reader, and it marks down a claim of novelty that has no search of the literature behind it. The '
                    'run adds no such claim of its own. '
                    'Read that part, and add what you know and the records do not, each with its source.')
        if registry['origin'] == 'original':
            fill.append('`sources` in `lean/formalization.yaml`: an earlier public account of the result that the '
                        "research's records do not name belongs there, your own included, such as a preprint, a note "
                        'or a deposited record of earlier work. With such an account the result may be source-based '
                        'and no longer original.')
        if not registry['related_formalizations']:
            fill.append("`related_formalizations` in `lean/formalization.yaml` is empty: the research's records name no "
                        'earlier formal proof of the result, and the run did not search for one. Add each one you '
                        'know, with how this library relates to it.')
        if facts['registry_sources'] > (registry['origin'] == 'original'):
            fill.append('`author_endorsement` of each source in `lean/formalization.yaml`: whether the authors of a '
                        'source took part, were contacted or answered is known to you alone, so the field is not '
                        'written. Its values are `participated`, `endorsed`, `no-response`, `not-contacted`, '
                        '`declined`, `n/a` and `other`; the registry does not require it.')
        fill.append(f"The Lean release. The library is on {freeze['toolchain']}. The registry takes the tools with which "
                    'it renders and exports a submission from the Lean release of the submitted library, so a '
                    'submission can fail there because of the release alone, with a library that passes every check. '
                    "Before submitting, read the registry's open issues for this release, and the minimum release it "
                    'accepts, which it changes.')
        fill.append('A submission is the package published as a repository of its own, with `lean` as the project '
                    'directory; the pipeline prepares and does not submit.')
        log = self.work / 'paper' / 'log.json'
        closed = next((event.get('closed') or [] for event in reversed(read_json(log))
                       if event.get('event') == 'end'), [])
        count = lambda kind: sum(entry['kind'] == kind for entry in closed)
        differing = [entry for entry in closed if entry['kind'] == 'differs'
                     or (entry['kind'] == 'restated' and entry['verdict'] != 'same')]
        unmade = self.not_done()
        found = self.work / 'findings.json'
        uncorrected = [f for f in read_json(found) if not f['in_prose']]
        words, names = self.state['account_words'], self.account_names
        which = 'either name' if names[1:] else 'that name'
        partly, theorems = self.state['partly_opened'], self.state['partly_opened_theorems']
        self.stop_broker()
        write_text(self.work / 'report.md', '\n'.join([
            f'# Report of the run: {self.name}', '',
            f"The package is in place: `solved/{self.name}/`. The repository's README lists it under \"Solved problems\". "
            'Nothing was committed and nothing was pushed.', '',
            '## What was made', '',
            f"- `lean/`: the library `{self.library}`, {package.counted(facts['modules'], 'module')}, "
            f"{package.counted(facts['lines'], 'line')}, {package.counted(facts['declarations'], 'public declaration')}; "
            "the build files; `Check.lean`; the registry's files.",
            f"- `records/`: {package.counted(facts['records'], 'record')} and the bibliography "
            f"({package.counted(facts['sources'], 'entry', 'entries')}).",
            '- `dependency-map/`, `paper/`, `history/timeline.md`, `knowledge/` with the archive and its manifest, '
            '`README.md`, `LICENSE`, `MANIFEST.sha256`.', '',
            '## The checks, and what each established', '',
            f"- The research was read at the commit `{self.state['run']['commit']}`; its root was formally proved there.",
            '- Every step that wrote Lean: each file a module of at most 10,000 lines; the definition modules byte for '
            'byte those of the first commit, apart from the form of their line endings; the build of all modules '
            'through the run\'s compile service.',
            f"- The freeze: `lake build` ended with exit code 0; Lean reports for `{self.root}`: {facts['axioms_root']}; "
            f"for `{self.state['main']}`: {facts['axioms_main']}; the root has the statement that was posed, by the "
            f"term Lean elaborates; Challenge.lean states the compared theorems ({facts['compared']}) as the library does.",
            '- The records: each parses; each record that was written was compared by a session that did not write it; '
            'every cited source is in the bibliography and was verified by the sources session.',
            '- The draft: every drafted statement and formula has a declaration that states it.',
            '- The paper command ended with exit code 0: typeset, every numbered statement compared with its element, '
            + ('the running text compared with the declarations, which cover it except for the passages listed under '
               'what was not verified.' if count('uncovered') else 'the running text covered by declarations.')
            + (' To end so, it '
               + ' and '.join(text for text in (
                   f"took {package.counted(count('removed'), 'passage')} out of the paper (asserting what no "
                   'declaration states, or saying of a cited work what the words copied from it do not show)'
                   if count('removed')
                   else '', f"restated {package.counted(count('restated'), 'statement')} "
                   + ('as its declaration says it' if count('restated') == 1 else 'as their declarations say them')
                   if count('restated') else '') if text)
               + '; `decisions.md` has each, with the declaration that came nearest where it names one.'
               if count('removed') or count('restated') else ''),
            '- The history: every entry points to a member of the archive and was read by a session that had only the '
            'entries and those records; the archive has the SHA-256 its manifest states.',
            '- The final check: every relative link resolves inside the package; no file and no member of the archive '
            'holds the name of the account or of its home folder inside a path of a home folder, each read by its '
            'bytes and one that is a gzip, bz2 or xz stream also in its unpacked content, with no other compressed '
            'content unpacked, as `knowledge/MANIFEST.md` of the package describes; no document the pipeline wrote '
            'holds the path of the work folder or a drive path written with a slash, and `MANIFEST.sha256`, '
            '`lean/lean-toolchain` and `lean/lakefile.toml` hold none written with a backslash either; every text '
            'file ends its lines with LF; `lean/` and `records/` have the hashes of the freeze; every line of '
            '`MANIFEST.sha256` holds.', '',
            '## What was not verified', '',
            "- The classification codes were checked for their form, not against the registry's lists.",
            "- The registry's verifier and Lean's comparator were not run on the package.",
            '- No second complete check of the frozen library was made beyond the Lake build and the axioms Lean reports.',
            '- No person read the Lean statement against the proposition, unless the configuration says so.',
            *(['- No session that checked the sources reported that it opened the full text of these works: '
               + ', '.join(partly) + '. A record names each as the source of its result, and where the paper states '
               'such a result it cites the work in the place of a proof; `decisions.md` names the records.']
              if partly else []),
            *(['- No session that checked the sources reported that it opened the full text of these works: '
               + ', '.join(theorems) + '. Each states a general theorem from which the paper proves a result by a '
               'specialisation, and the paper cites the work for the theorem; `decisions.md` names the results.']
              if theorems else []),
            *[f"- In the paper, {entry['number']} was restated as the declaration `{entry['element']}` says it, and the "
              'restated text was not compared with the declaration.'
              if entry['kind'] == 'restated' and entry['verdict'] == 'not compared' else
              f"- In the paper, {entry['number']} still differs from the declaration `{entry['element']}` that it states: "
              + collapsed(entry.get('difference_after') or entry['difference']) for entry in differing],
            *([f"- In the paper, the running text keeps {package.counted(count('uncovered'), 'passage')} asserting what "
               'no declaration states, or saying of a cited work what the words copied from it do not show. The '
               'comparison that reported this came after a repair of the typesetting, and no repair follows it; '
               '`decisions.md` has each.']
              if count('uncovered') else []),
            *([f"- The typeset paper has {package.counted(count('wide'), 'line')} wider than the text block; "
               '`decisions.md` names each.']
              if count('wide') else []),
            *(['- Some of the checks that the list above describes were not made. A safeguard of the AI system stopped '
               'the session that had the task. The run started the session again with the same prompt, as often as it '
               'allows for a task, and each time the session was stopped; the run then recorded the check as not done '
               'and went on. The README of the package names these checks as well, and `paper/correspondence.json` '
               'those of the paper. They are:', *['  - ' + what + '.' for what in unmade]] if unmade else []), '',
            *(['## What the reader of the package found and the run did not correct', '',
               'One session read the package as a visitor who has nothing else. What it found in the two prose sections '
               'of the README was corrected. What it found elsewhere is listed here and stands in the package as it '
               'is: the program writes those sentences, or an earlier stage fixed them. Judge each. A fault of the '
               "program is repaired in the program, for the next run. A file of this package that you correct by hand "
               'needs its line in `MANIFEST.sha256` written again, and under `lean/` and `records/` a change is a '
               'change to what was built and compared.', '', *package.finding_lines(uncorrected), '']
              if uncorrected else []),
            *(['## Where the account name stands as a word by itself', '',
               f'The account of this run is named `{names[0]}`'
               + (f', and its home folder `{names[1]}`' if names[1:] else '')
               + f'. The final check stops a run when a file holds {which} inside a path of a home folder, and it found '
               f'no such file. These files hold {which} as a word by itself, where it can be a declaration, a folder or '
               'a word of a sentence, and the run did not stop for them. Judge each: where the word is your name, the '
               'file gives it to every reader of the package. A file of the package that you then change needs its '
               'line in `MANIFEST.sha256` written again.', '',
               *['- ' + place for place in words], ''] if words else []),
            '## What you fill in before a submission to the registry', '', *['- ' + item for item in fill], '',
            '## The choices', '', 'Every choice the run made, with its reason, is in `decisions.md` beside this file.', '']))
        # The run is at its end here, so what cannot be deleted stops nothing and is named in the report. Windows
        # refuses to delete a file that another program holds open, and a folder that holds one.
        left, state_left = [], False
        # state.json is deleted first. Without it a start that finds the package in solved/ refuses, as after any
        # run that ended. With it and without the files deleted here, that start would take the run up and fail on
        # a file that is gone. So where state.json cannot be deleted, nothing else is: that start then enters this
        # end with everything the end reads, and deletes again.
        for path in sorted(self.work.iterdir(), key=lambda path: path.name != 'state.json'):
            if path.name not in KEPT_AT_END:
                try:
                    remove_tree(path) if path.is_dir() else path.unlink()
                except OSError as error:
                    left.append(f'- `{path.name}`: {error}')
                    if path.name == 'state.json':
                        state_left = True
                        break
        if left:
            write_text(self.work / 'report.md', package.read_text(self.work / 'report.md') + '\n'.join([
                '', '## What could not be deleted', '',
                'The package is complete. `state.json` could not be deleted, because another program held it when the '
                'run came to its end, so the other temporary files of the run were left in the work folder with it. '
                'Start the same command again with the same arguments: it enters the end again and deletes them.'
                if state_left else
                'The package is complete. These temporary files of the run are still in the work folder, because another '
                'program held them when the run came to its end. Delete them by hand.', '', *left, '']))

    def stopped(self, halt):
        """report.md of a run that stops: the step, what the check found, and what the user does.

        `halt.step` is None where every step had passed and the end of the run could not be made (end)."""
        todo = halt.todo or ('What the check found says what is in the way. Where it names something outside the run, '
                             'such as a tool, a file that was changed, or the memory of the machine, put that right '
                             'first. Where it names only what sessions wrote, nothing is to be repaired by hand.')
        where = (f'at the step `{halt.step}`, which could not meet its exit condition' if halt.step
                 else 'at its end, after every step had passed')
        write_text(self.work / 'report.md', '\n'.join([
            f'# Report of the run: {self.name}', '',
            f'The run stopped {where}.', '',
            '## What the check found', '', halt.message.strip(), '',
            '## What to do', '', todo, '',
            'The work folder is whole. The same command with the same arguments continues at '
            + (f'the step `{halt.step}`' if halt.step else 'the end') + '; the steps that passed are not made again.', '',
            'The steps that passed: ' + ', '.join(f'`{sid}`' for sid in self.state['steps']) + '.', '']))

    def end(self):
        """The end of the run (finish); returns the exit code.

        What keeps the end from being made, such as a file or a folder that another program holds, stops
        the run as a failed exit check stops it: report.md says what it was, and the same command enters
        the end again."""
        try:
            self.finish()
        except OSError as error:
            self.stopped(Halt(None, f'the run could not be brought to its end: {error}'))
            return 2
        return 0

    # -- the order --------------------------------------------------------------------------------------

    def run(self):
        """The whole command; returns the exit code. It holds the work folder for itself while it runs (alone)."""
        if not NAME.fullmatch(self.name):
            raise Refusal(f'the name {self.name!r} does not name a package: lower-case letters, digits and hyphens, '
                          'beginning with a letter or a digit')
        try:
            with alone(self.work):
                return self.stages()
        except Held as held:
            raise Refusal(str(held))

    def stages(self):
        """The stages in their order; returns the exit code."""
        self.start()
        self.load()
        if '6-check' in self.state['steps'] and not self.package.exists():
            return self.end()  # the run was stopped after the package had been moved
        watcher = threading.Thread(target=self.watch_broker, daemon=True)
        watcher.start()
        lib = 'lib/'
        failed = []

        def beside():
            try:
                self.step('3-archive', [], ['package/knowledge', 'history/ledger.json', 'history/archive.json'], self.archive,
                          decides=False)
                self.step('3-history', ['package/knowledge', 'history/ledger.json', 'history/archive.json'],
                          ['history/entries', 'package/history'], self.history, decides=False)
            except BaseException as error:
                failed.append(error)

        history = threading.Thread(target=beside)
        try:
            history.start()
            try:
                self.step('1-selection', ['source', 'first'], [lib + '0-selected'], self.selection)
                self.step('2.1-take', [lib + '0-selected', 'first'], [lib + '1-taken'], self.take)
                self.step('2.2-review', [lib + '0-selected', lib + '1-taken'], [lib + '2-review'], self.review)
                self.step('2.3-simplify', [lib + '0-selected', 'first', lib + '1-taken', lib + '2-review'],
                          [lib + '3-parts'], self.simplify)
                self.step('2.4-merge', ['first', lib + '0-selected', lib + '1-taken', lib + '3-parts'], [lib + '4-merged'],
                          self.merge)
                self.step('2.4-arrange', ['first', lib + '1-taken', lib + '2-review', lib + '3-parts', lib + '4-merged'],
                          [lib + '4-arranged'], self.arrange)
                self.step('2.5-records', ['source', lib + '4-arranged'], [lib + '5-records'], self.records)
                self.step('2.6-draft', ['source', lib + '0-selected', lib + '4-arranged', lib + '5-records'],
                          ['view/4', 'draft'], self.draft, keep=('draft',))
                folded = lib + '6-folded/'
                self.step('2.6-sources', [lib + '4-arranged', lib + '5-records', 'draft'], [lib + '6-sources'],
                          self.search_sources)
                self.step('2.6-foldback', ['first', lib + '4-arranged', lib + '5-records', lib + '6-sources'],
                          [lib + '6-parts', folded + 'lean', folded + 'index.json', folded + 'foldback.json'], self.foldback)
                self.step('2.6-records', [lib + '4-arranged', 'draft', lib + '6-sources', folded + 'lean',
                                          folded + 'index.json', folded + 'foldback.json'],
                          [folded + name for name in ('records', 'bibliography.bib', 'findings.json', 'sources.json',
                                                      'verdicts.json', 'requests.json')], self.records_again)
                self.step('2.6-compare', [lib + '4-arranged', 'draft', lib + '6-sources', folded + 'lean', folded + 'index.json',
                                          folded + 'foldback.json', folded + 'records', folded + 'sources.json'],
                          [lib + '6-draft'], self.compare_draft)
                self.step('2.7-freeze', ['source', 'first', lib + '0-selected', lib + '4-arranged', lib + '6-draft',
                                         folded + 'lean', folded + 'index.json', folded + 'records',
                                         folded + 'bibliography.bib'],
                          ['package/lean', 'package/records', 'view/frozen', 'freeze.json'], self.freeze)
                self.step('4-map', ['view/frozen'], ['package/dependency-map'], self.depmap)
                self.step('4-paper', [lib + '0-selected', 'view/frozen', lib + '6-draft'],
                          ['paper', 'package/paper', 'title-page.json'],
                          self.write_paper, keep=('paper',))
            except Halt as halt:
                failed.insert(0, halt)  # the step of this thread that stopped is reported before a step of stage 3
            while history.is_alive():
                history.join(0.5)  # a wait with an end, so that an interrupt reaches this thread
            if failed:
                raise failed[0]
            self.step('5-documents', ['source', lib + '0-selected', lib + '4-arranged', folded + 'index.json',
                                      'freeze.json', 'draft', 'paper', 'history/entries', 'history/archive.json',
                                      'package/lean', 'package/records', 'package/knowledge', 'package/history',
                                      'package/dependency-map', 'package/paper'],
                      ['facts.json', 'findings.json', 'package/LICENSE', 'package/README.md', 'package/MANIFEST.sha256'],
                      self.documents)
            self.step('6-check', ['freeze.json', 'package/lean', 'package/records', 'package/knowledge', 'package/history',
                                  'package/dependency-map', 'package/paper', 'package/LICENSE', 'package/README.md',
                                  'package/MANIFEST.sha256'], [], self.final_check)
            return self.end()
        except Halt as halt:
            self.stopped(halt)
            return 2
        except BaseException:
            # The command is being stopped from outside. An interrupt reaches this thread alone, so the sessions of
            # stage 3 are ended here, as those that run side by side are, and the command ends when its thread has.
            self.sessions.interrupt()
            if history.is_alive():
                history.join()
            raise
        finally:
            self.stop_broker()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('instance', type=Path, help='a finished do-math instance')
    parser.add_argument('--name', required=True, help='the name of the package: solved/<name>/')
    parser.add_argument('--config', type=Path, help='a JSON file with authors, licence, human_review, parallel, tex')
    args = parser.parse_args(argv)
    try:
        code = Run(args.instance, args.name, load_config(args.config)).run()
    except Refusal as refusal:
        print('finalize.py: ' + str(refusal), file=sys.stderr)
        return 1
    work = REPOSITORY / '.skill-workspace' / ('finalize-' + args.name)
    print(f'finalize.py: the package is in {REPOSITORY / "solved" / args.name}; the report is {work / "report.md"}'
          if code == 0 else f'finalize.py: the run stopped; {work / "report.md"} says where and why', file=sys.stderr)
    return code


if __name__ == '__main__':
    contain_session_processes()  # whatever a session or the compile service starts ends with this command
    interrupt_on_termination()  # where the system has no such job, a command that is ended still ends them
    raise SystemExit(main())
