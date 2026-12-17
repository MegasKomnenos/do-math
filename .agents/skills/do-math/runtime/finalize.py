"""Prepare a local publication package for a problem solved in Lean with do-math.

    python finalize.py <instance> --name <name> [--config <file>]

A new run takes the research from the instance’s current Git commit and the settings
from its working files. The root must be formally proved at that commit. For an older
instance or an unfinished package from it, use the version of do-math that created
the instance. Leave the saved files intact.

The command runs unattended and can launch many AI sessions. It creates solved/<name>/
in the repository containing this skill and links to the package from the repository
README unless the link already exists. It does not submit, commit or push the package.

Confirm the authors, licence, human review and permission for unattended use before
starting. Lake path dependencies contribute source files to the package. Check
what can be shared before launch. Before the user’s first paper, have them read and confirm
reference/paper-method.md. See operator/package.md for configuration and checks.

The work folder is .skill-workspace/finalize-<name>/ in the same repository. After a
successful run it normally contains only report.md, decisions.md and log.json.
Before reusing a name, preserve any files you need. If state.json is absent, a new
run can delete the entire work folder, including the reports.

Repeat the command to continue with the saved commit and instance settings. Use the
same instance and name. Supply the run configuration again, including any nondefault
authors, licence and human review. Only parallel and tex can change.

Exit 0 means the package is in place. Read report.md and decisions.md for limitations
and remaining work. Exit 1 means the command refused to proceed. Exit 2 can indicate
invalid arguments (usage on stderr) or a stopped run (see the report path on stderr).
"""
import argparse
from collections import Counter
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
# Load the broker now so a long run cannot pick up a newer version midway through packaging.
from lean_broker import Paths, broker_alive, end_brokers, launch_broker, link_or_copy
import package
import paper
from paper import produce
from package import write_json, write_text  # they make a file's folder and write its lines with LF ends
from runtime_support import (InstanceLock, contain_session_processes, first_commit, git, popen_options, read_json, remove_tree,
                             rename_directory, require_current_instance)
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
LEAN_SECTIONS = ('Reading the imported library', 'Compiling', 'Requirements for Lean files')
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
# Products used for the repository listing and report, both before placement and on a retry.
REPORT_INPUTS = ('lib/0-selected', 'freeze.json', 'facts.json', 'findings.json', 'draft', 'paper')
# Why a record is written again although its declaration did not change (records_again).
DISAGREES = 'its statement in words says something that its Lean statement does not'
# Why a record is written again after the check of the sources (bring_records).
UNSOURCED = 'the source that its header named was taken out'
BUILD_SECONDS = 10      # one wait for a build before the broker is looked at again
BROKER_SECONDS = 5      # how often the run looks whether its broker is alive


class Refusal(Exception):
    """Explain why the command cannot start."""


class Halt(Exception):
    """Report the step where the run stopped and will resume on restart."""

    def __init__(self, step, message, todo=None):
        super().__init__(message)
        self.step, self.message, self.todo = step, message, todo


class Changed(ValueError):
    """Stop the run and preserve the files if a previously accepted output changed or disappeared."""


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
        raise Refusal(f'Cannot read the configuration file {path}: {error}')
    if not isinstance(raw, dict):
        raise Refusal('Use a JSON object for the configuration.')
    unknown = sorted(set(raw) - set(config))
    if unknown:
        raise Refusal('unknown configuration key: ' + ', '.join(unknown))
    config.update(raw)
    authors = config['authors']
    if not isinstance(authors, list) or not all(
            isinstance(a, dict) and is_text(a.get('name')) and not set(a) - {'name', 'address', 'email', 'orcid', 'github'}
            and all(is_text(value) for value in a.values()) for a in authors):
        raise Refusal('Use a list of objects for "authors". Each author needs a "name". Optional fields are '
                      '"address", "email", "orcid" and "github". Use a nonempty string for each field you supply.')
    if not is_text(config['licence']) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+-]*', config['licence']):
        raise Refusal('Set "licence" to an SPDX identifier such as CC-BY-4.0. Do not supply a file path.')
    review = config['human_review']
    # The README names the reviewers in one sentence (package.readme_text), so each of them is a name in words.
    if (not isinstance(review, dict) or set(review) - {'status', 'reviewers', 'notes'} or not is_text(review.get('status'))
            or not isinstance(review.get('reviewers', []), list) or not all(map(is_text, review.get('reviewers', [])))
            or not isinstance(review.get('notes', ''), str)):
        raise Refusal('Use an object for "human_review". Supply a nonempty "status". Optional fields are '
                      '"reviewers" (a list of names) and "notes" (a string).')
    config['human_review'] = {'status': review['status'], 'reviewers': list(review.get('reviewers', [])),
                              'notes': review.get('notes', '')}
    if type(config['parallel']) is not int or config['parallel'] < 1:
        raise Refusal('"parallel" is the number of sessions that can run at once. Use a positive integer.')
    if config['tex'] is not None and not (isinstance(config['tex'], list) and config['tex']
                                          and all(is_text(word) for word in config['tex'])):
        raise Refusal('Set "tex" to null or give the TeX command as a nonempty array of nonempty strings.')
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
    """The package broker reserves memory for up to `parallel` sessions, including paper sessions."""
    return {**settings, 'max_sessions': parallel}


def given_digest(prompt, files):
    """One identity for what a session is given: its prompt and its files."""
    digest = hashlib.sha256(prompt.encode('utf-8'))
    for name in sorted(files):
        content = files[name]
        digest.update(name.encode('utf-8') + b'\0'
                      + hashlib.sha256(content if isinstance(content, bytes) else content.encode('utf-8')).digest())
    return digest.hexdigest()


def records_format():
    """Only the two self-contained sections that package writers and comparers use.

    The record example itself contains level-two headings. Start looking for the
    end of the excerpt only after the weight heading.
    """
    text = package.read_text(SKILL / 'reference' / 'records.md')
    start = text.find('\n## The record\n')
    weight = text.find('\n## Weight: units and steps\n')
    if start < 0 or weight <= start:
        raise Stop('reference/records.md must contain “The record” followed by “Weight: units and steps”.')
    end = text.find('\n## ', weight + 1)
    return text[start + 1:end if end >= 0 else None].rstrip() + '\n'


def partly_opened(rows, uses):
    """Group uses of works for which no retained source check records full access.

    `rows` are the verified entries retained in sources.json. A recheck can replace earlier evidence.
    `uses` pairs each key with a declaration whose record names it or for which the draft proposes
    a specialization. One retained full reading covers the key for this warning. Otherwise, report
    the last retained access value and the declarations before cleanup removes sources.json."""
    in_full = {row['key'] for row in rows if row.get('opened') == 'full'}
    opened = {row['key']: row.get('opened') for row in rows}
    found = {}
    for key, declaration in sorted(uses):
        if key not in in_full:
            how = PARTLY_OPENED.get(opened.get(key), 'not recorded')
            found.setdefault(f'{key} (opened: {how})', []).append(f'`{declaration}`')
    return found


def unique_rows(path, field):
    """Index one submission without choosing between competing answers for the same item."""
    result = {}
    for number, row in enumerate(Sessions.load(path, list), 1):
        key = row.get(field) if isinstance(row, dict) else None
        if not (type(key) is int if field == 'event' else is_text(key)):
            raise Unusable([f'{path.name}, row {number}: copy the assigned {field} exactly.'])
        if key in result:
            raise Unusable([f'{path.name}: give only one row for {field} {key}.'])
        result[key] = row
    return result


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
        # The root's hash that leaves binder names out, as the index of the research has it (load).
        self.root_match = None

    # -- state, products and steps ----------------------------------------------------------------------

    def path(self, relative):
        return self.work / relative

    def save(self):
        with self.lock:
            write_json(self.work / 'state.json', self.state)

    def record_decisions(self):
        """Save the prefix that must survive a restart along with the step that completed it."""
        text = (self.work / 'decisions.md').read_text(encoding='utf-8')
        self.state['decision_prefix'] = {'length': len(text), 'hash': canon.sha256_text(text)}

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
                    raise Stop(f'The step that produces {relative} has not passed its checks. '
                               'There is no entry for this product in state.json.')
                if not self.path(relative).exists() or package.product_hash(self.path(relative)) != known:
                    raise Stop(f'The saved product {relative} is missing or differs from the version recorded in state.json. '
                               'Restore the version that passed the check. If you cannot recover it, preserve the '
                               'evidence and ask the user before abandoning the run. Removing the work folder '
                               'allows the command to start a new run.')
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
            if decides:
                self.record_decisions()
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
        """Shared context, assignment and applicable Lean reference, with `{{name}}` fields filled.

        Only the two timeline tasks receive the guide to interpreting publications.
        The visitor receives just the workspace instructions. Tasks that work with Lean
        receive the reading guide and, if they compile, the build and file requirements.
        Each section runs up to the next level-two heading."""
        folder = SKILL / 'finalize'
        common = package.read_text(folder / 'common.md')
        left_out = LEAN_SECTIONS if instruction in WITHOUT_LEAN else () if instruction in COMPILING else LEAN_SECTIONS[1:]
        if left_out:
            common = re.sub(r'^## (?:' + '|'.join(map(re.escape, left_out)) + r')\n.*?(?=^## |\Z)', '',
                            common, flags=re.M | re.S)
        # A visitor should have to learn the result and the package layout from the package itself.
        if instruction == 'package-read':
            common = common.split('## The result and its history\n', 1)[0]
        # Each timeline assignment introduces its own input before explaining the publication fields.
        context, heading, reference = common.partition('## ' + LEAN_SECTIONS[0] + '\n')
        context, title, guide = context.partition('## Interpreting a publication in the timeline\n')
        text = context + '\n' + package.read_text(folder / (instruction + '.md'))
        if heading:
            text += '\n# Lean reference for this assignment\n\n' + heading + reference
        source = self.settings['lean']['cwd']
        values = {'work': self.work.as_posix(), 'skill': SKILL.as_posix(), 'python': Path(sys.executable).as_posix(),
                  'library': self.library, 'root': self.root, 'main': self.state.get('main') or '',
                  'publication_guide': (title + guide).rstrip(),
                  'imported_source': source if source else
                  'There is no project path configured. Use the supplied files and do not search for another checkout.',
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
                raise Changed(f"Session {kept['folder']} has missing or changed output. "
                              'Restore the accepted output whose hash appears in state.json.')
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
            self.decide(what, f'The program discarded the proposed edits and kept the previous files. {error}')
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
        arrangement may rename them. The README writer checks those names against the frozen declarations.
        Apply known renames as in the records (package.follow_renames). The
        steps that simplify, arrange and fold back can also remove such an element, or give it another name
        of which no table tells. The names of the research that the library no longer has are therefore
        listed in a last paragraph."""
        account = package.with_new_names(read_json(self.work / 'lib' / '0-selected' / 'decision.json')['account'],
                                         read_json(self.work / 'lib' / '4-arranged' / 'renames.json'))
        research = canon.read_index(self.work / 'source' / 'canon' / 'index.json')['entries']
        gone = sorted({name for name in package.BACKTICKED.findall(account)
                       if name in research and name not in index['entries']})
        notice = ('This paper is part of a publication package. The session that chose the proof wrote this account '
                  'before the library edits. A declaration can keep its name even when its proof changes. '
                  'Check the account against the current materials for your task.\n\n')
        return notice + account.strip() + ('\n\nThese names from the account no longer appear in the library: ' + ', '.join(f'`{name}`' for name in gone) + '.' if gone else '') + '\n'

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
        wrote the manuscript left it failing, this pipeline does not take the manuscript up: the folder
        is deleted, and the paper is written anew."""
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
                f'{relative} is outside the library. Return only {self.library}.lean and modules under {self.library}/.' for relative, path in package.files_under(stage).items()
                if relative.endswith('.lean') and path not in inside]
            index = None
            if not problems:
                problems, index = self.build(stage, extract, records, modules, onto)
            if not problems and extract and whole:
                problems = package.index_problems(index, self.root, self.statement_hash, self.allowed,
                                                  posed_match=self.root_match)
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
                    raise RuntimeError(f'The package run could not keep its Lean broker running: {error}')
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
        licence = SKILL / 'finalize' / 'licences' / (self.config['licence'] + '.txt')
        if not licence.is_file():
            raise Refusal(f"the skill has no licence text for {self.config['licence']}: {licence} is missing")
        try:
            import yaml  # noqa: F401
        except ImportError:
            # The check of the registry's files at the freeze reads formalization.yaml back with it.
            raise Refusal('This Python environment has no PyYAML. Run the command in an environment '
                          'that provides it so the program can check formalization.yaml.')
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
                              + '. Continue with the saved arguments or choose a different name for a new run.')
            if self.solved.exists() and not ('6-check' in self.state['steps'] and not self.package.exists()):
                raise Refusal(f'{self.solved} exists')
            # A path can be reused. Check the pinned source and saved settings before changing the work folder.
            try:
                source = self.work / 'source'
                require_current_instance(source)
                if package.product_hash(source) != self.recorded('source'):
                    raise Refusal(f'The saved research in {source} has changed. Restore the copy recorded in state.json.')
                prefix = self.state.get('decision_prefix')
                if prefix is None:
                    raise Refusal('This run has no saved hash for the completed decisions. '
                                  'Keep the work folder intact and check which installation started the run.')
                path = self.work / 'decisions.md'
                text = path.read_text(encoding='utf-8') if path.is_file() else ''
                if canon.sha256_text(text[:prefix['length']]) != prefix['hash']:
                    raise Refusal(f'The completed decisions in {path} are missing or have changed. '
                                  'Restore the file from this run before continuing.')
                settings = run_settings(read_json(self.work / 'settings.json'), self.config['parallel'])
                if settings != run_settings(read_json(source / 'settings.json'), self.config['parallel']):
                    raise Refusal(f'The settings in {self.work} differ from the saved research settings. '
                                  'Restore settings.json from source/settings.json in the work folder. '
                                  'The command sets max_sessions from parallel on each start.')
                self.settings = validate(settings)
            except (OSError, ValueError) as error:
                raise Refusal(f'Cannot continue the saved package run in {self.work}. {error}')
            # Without a TeX command the paper command writes the whole paper and ends it untypeset, and no later
            # start takes that paper up. So a run whose paper is still to be written is not continued without one.
            if '4-paper' not in self.state['steps']:
                self.tex_found()
            # The bound on sessions is this start's (above), and the compile service counts it (run_settings).
            write_json(self.work / 'settings.json', settings)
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
            raise Refusal('The paper command cannot render these characters in an author’s name, address or email '
                          'on the title page: ' + ', '.join(strange) + paper.UNWRITABLE)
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
            raise Refusal(f'Cannot read the instance’s Git repository: {error}')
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
            raise Refusal(f'Cannot read the research at commit {commit[:12]}: {error}')
        if model['root_state'] == 'formal_refuted':
            raise Refusal('The root is formally refuted. Use paper.py for a paper on the refutation. A package requires formal_proved.')
        if model['root_state'] != 'formal_proved':
            raise Refusal(f"At commit {commit[:12]} the root is {model['root_state']}. "
                          "Packaging requires formal_proved.")
        lean = self.settings['lean']
        try:
            done = subprocess.run(lean['version_command'], cwd=lean['cwd'] or None, env={**os.environ, **lean['env']},
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  timeout=300, **popen_options())
            version = done.stdout.decode('utf-8', errors='replace').strip()
            if done.returncode:
                raise OSError(f'exit code {done.returncode}: {version}')
        except (OSError, subprocess.SubprocessError) as error:
            raise Refusal(f'The Lean version command failed: {error}')
        meta = read_json(source / 'instance.json')
        try:
            # The freeze takes the build files of the package from the Lean environment. What keeps it from that is
            # so already, and a run that met it at the freeze could not be continued past it.
            build = package.build_files(meta['library'], self.name, package.lake_project(self.settings), version, False)
            problems = [error for path, text in build.items() if path.endswith('.lean')
                        for error in package.module_problems(path, text)]
            if problems:
                raise ValueError('Local sources must meet the publication limits. Use a pinned Git dependency '
                                 'if these files cannot be bundled. ' + ' '.join(problems))
        except (OSError, ValueError, KeyError) as error:
            raise Refusal(f'Cannot prepare the package’s build files from the Lean environment: {error}')
        package.export_commit(instance, first, ['canon/lean'], self.work / 'first', strip='canon/')
        index = canon.read_index(source / 'canon' / 'index.json')
        root_module = index['entries'][meta['root']]['module']
        # The definition modules and the challenge go by the module the root was posed in, which the index of the
        # first commit names, as the runner's lock on those modules does (canon.definition_modules). The root's own
        # module is not locked, and a rearrangement can have moved the root to another module since then.
        posed_index = json.loads(git(instance, 'show', first + ':canon/index.json'))
        posed_module = posed_index['entries'][meta['root']]['module']
        definitions = package.definition_modules(self.work / 'first' / 'lean', meta['library'], posed_module)
        # Every step that writes Lean requires each definition module to be the file of the first commit
        # (library_ok). A research that changed one would stop the run at the take, after the sessions of the
        # selection, and no new start would get past it.
        changed = package.definition_problems(source / 'canon' / 'lean', self.work / 'first' / 'lean', definitions)
        if changed:
            raise Refusal(f'Commit {commit[:12]} differs from the first commit in the local modules imported '
                          'directly or indirectly by the original root module. Packaging requires the original '
                          'versions of these files. ' + '; '.join(changed))
        # The merged library has to have every proof complete (package.index_problems), and no step changes a
        # definition module. A research that left a proof open in one would stop the run at the merge, after the
        # sessions of the selection, the review and the simplification, and no new start would get past it.
        opened = package.proof_problems(index, self.settings['lean']['allowed_axioms'], definitions)
        if opened:
            raise Refusal(f'At commit {commit[:12]} at least one proof in a fixed definition module is incomplete '
                          'or uses a disallowed axiom. The package must preserve these modules unchanged. '
                          + '; '.join(opened))
        cache = Paths(instance).cache
        if cache.is_dir():
            # The broker of a runner that is still at work writes each file of this folder under another name first,
            # one that begins with a dot or ends in .tmp, and then moves it into place (lean_broker.cache_module,
            # runtime_support.write_json). Such a file is no part of an entry and can be gone or held when the copy
            # comes to it. An entry counts only with all its files in place, and those are the seed. No broker writes
            # into a file that is in place, so the seed is links to the files of the instance where links can be made.
            shutil.copytree(cache, Paths(self.work).cache, dirs_exist_ok=True, copy_function=link_or_copy,
                            ignore=shutil.ignore_patterns('.*', '*.tmp'))
        if not (source / 'canon' / 'Challenge.lean').is_file():
            raise Refusal('Packaging needs the approved Challenge.lean from initialization. '
                          'This research has no challenge. Use paper.py for a standalone paper.')
        package.export_commit(instance, first, ['canon/Challenge.lean'], self.work / 'first', strip='canon/')
        challenge = package.read_text(self.work / 'first' / 'Challenge.lean')
        measured = package.challenge_measure(challenge)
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
        self.decide('Stage 0: start', f'This run uses commit `{commit}`, the head of the research repository '
                    f'when packaging began. Fixed definition modules: ' + (', '.join(definitions) or 'none') + '.')
        self.record_decisions()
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
        research = canon.read_index(self.work / 'source' / 'canon' / 'index.json')['entries'].get(self.root) or {}
        self.root_match = research.get('match_hash') if research.get('statement_hash') == self.statement_hash else None
        self.allowed = self.settings['lean']['allowed_axioms']
        self.expect_mb = self.settings['lean']['calibration_expect_mb']
        self.definitions = self.state['definitions']
        self.account_names = package.account_names()

    def posed(self):
        """The first line of a file that a session reads the library by: which modules stay as they were posed."""
        named = ', '.join(f'`{module}`' for module in self.definitions)
        return (('Fixed definition modules: ' + named if named else 'There are no fixed definition modules')
                + f". In the research library, `{self.state['root_module']}` declares the root.\n\n")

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
                    problems.append(f'Claim {number}: give a valid option ID in "option" and a nonempty statement in "claim".')
                elif type(claim.get('holds')) is not bool:
                    problems.append(f'claim {number} has no verdict: "holds" is true or false')
                elif not claim['holds'] and (not is_text(claim.get('correction'))
                                             or type(claim.get('changes_comparison')) is not bool
                                             or type(claim.get('printed')) is not bool):
                    problems.append(f'Claim {number}: when "holds" is false, supply a nonempty "correction" and '
                                    'Boolean values for "changes_comparison" and "printed".')
            if not problems:
                missing = ids - {claim['option'] for claim in claims}
                if not claims:
                    problems.append('Report the factual claims you checked, including those that hold. '
                                    'If you could not check a claim, identify it and explain why in "correction".')
                if missing:
                    problems.append('No factual claim was assessed for these options: ' + ', '.join(sorted(missing)))
            if problems:
                raise Unusable(problems)
            return data

        given = {**files, 'decision.json': as_json(chosen['decision']),
                 **{f'derivations/{oid}.lean': text for oid, text in chosen['derivations'].items()}}
        reading = self.task('selection-read', given, read_reading, self.sessions.assessor,
                            check='independent check of the factual claims in the first selection decision')
        skipped = reading is None
        if skipped:
            reading = {'claims': []}  # not made: the decision stands as the selection made it, and the report says so
        wrong = [claim for claim in reading['claims'] if not claim['holds']]
        # These fields supply public text or guide later sessions. One material correction
        # reopens selection once, even when the ranking itself would stay the same.
        reconsidered = any(claim['changes_comparison'] or claim['printed'] for claim in wrong)
        if reconsidered:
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
                 + (', with a new Lean proof of the root that the program compiled' if derivation is not None else '')
                 + f"). {decision['reasons'].strip()}", '',
                 'The options below give the main theorem for each route and the selector’s assessment. '
                 'The chosen option passed the program’s checks. Other options may have failed them.']
        # What a session wrote stands before words of the program here, so it is ended as a sentence (package.sentence).
        lines += [f"- {o['id']}: `{o['main']}`. For: {package.sentence(o['for'])} Against: {package.sentence(o['against'])}"
                  for o in decision['options']]
        lines += ['', 'Runner-up: ' + decision['runner_up'] + '.' if decision.get('runner_up') else 'The selector considered one option.']
        if reconsidered:
            lines[:0] = ['This is the selector’s second decision. The independent reader’s findings on the first '
                         'decision follow the comparison.', '']
        if skipped:
            lines += ['', 'The independent reading was skipped. The decision stands without that check.']
        elif not wrong:
            lines += ['', 'The independent reader reported no corrections to the first decision.']
        if wrong:
            lines += ['', 'The independent reader flagged these claims in the first decision. '
                      'Option IDs below refer to that decision.', '']
            lines += [f"- Option {c['option']}, claim: {package.sentence(c['claim'])} "
                      f"Reader’s finding: {package.sentence(c['correction'])}" for c in wrong]
            if reconsidered:
                effects = []
                if any(c['changes_comparison'] for c in wrong):
                    effects.append('the grounds for ranking the options')
                if any(c['printed'] for c in wrong):
                    effects.append('material used by later stages')
                lines += ['', 'The reader’s findings affected ' + ' and '.join(effects) + '. '
                          'The independent reader did not check that second decision.']
        registry = decision['registry']
        lines += ['', f"The selector classified the result as {registry['origin']} for the registry. "
                  + registry['novelty'].strip()]
        lines += ['', 'The selector based the account of earlier work on the evidence below. '
                  'If a reference names `root.md`, consult the research at the saved commit. The package does not '
                  'include that file.',
                  '', registry['stated_in'].strip()]
        lines += ['', 'Stage 2 prepares the library in the numbered steps below. '
                  'Stage 3 prepares the archive and timeline in parallel. Later stages use both products.']
        self.decide('Stage 1: selection', '\n'.join(lines))
        return {'main': option['main']}

    def read_decision(self, output, index, model, bibliography):
        """The exit check of the selection on one output; returns the decision, its derivations and the index of the choice."""
        data = Sessions.load(output / 'decision.json')
        options = data.get('options')
        problems = []
        if not isinstance(options, list) or not options or not all(isinstance(o, dict) for o in options):
            raise Unusable(['In decision.json, give "options" as a nonempty array of objects.'])
        ids = [o.get('id') for o in options]
        if len(set(ids)) != len(ids) or not all(isinstance(i, str) and PART_ID.fullmatch(i) for i in ids):
            raise Unusable(['Give each option a unique "id". Start with a lowercase letter and use only lowercase letters, digits and hyphens.'])
        for option in options:
            problems += [f"option {option['id']}: \"{key}\" is empty" for key in
                         ('main', 'route', 'proves', 'rests_on', 'size', 'for', 'against') if not is_text(option.get(key))]
        problems += [f'"{key}" is empty' for key in ('reasons', 'sentence', 'account') if not is_text(data.get(key))]
        if data.get('choice') not in ids:
            problems.append('Set "choice" to the ID of a listed option.')
        runner = data.get('runner_up')
        if len(ids) > 1 and (runner not in ids or runner == data.get('choice')):
            problems.append('Set "runner_up" to the ID of an option other than "choice". '
                            'Use null only when there is a single option.')
        if len(ids) == 1 and runner is not None:
            problems.append('Set "runner_up" to null when there is only one option.')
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
                problems.append('In "registry.divergences", describe any differences between the Lean root statement '
                                'and the problem in words. If they agree, say so.')
            problems += [f'In "registry.{key}", explain {what}.' for key, what in (
                ('settles', 'what the result is, whose conjecture or question it settles and where it was '
                            'posed, as far as root.md, the records, canon/questions/ and canon/bibliography.bib show'),
                ('novelty', 'what the files establish about earlier work, which searches they report and what '
                            'remains unknown'),
                ('stated_in', 'where to check each claim in "settles", "novelty", the source notes and '
                              '"related_formalizations". Cite root.md, declaration records by name, files in '
                              'canon/questions/ or bibliography keys')) if not is_text(registry.get(key))]
            keys = package.bibliography_keys(bibliography)
            sources = registry.get('sources')
            if not isinstance(sources, list) or not all(
                    isinstance(s, dict) and s.get('key') in keys and s.get('relationship') in package.RELATIONSHIPS
                    and is_text(s.get('note')) for s in sources):
                problems.append('Use an array for "registry.sources". For each work bearing on the result, '
                                'give its bibliography "key" and a "note" locating what the work states or proves. '
                                'Set "relationship" to one of ' + ', '.join(package.RELATIONSHIPS) + '.')
            related = registry.get('related_formalizations')
            if not isinstance(related, list) or not all(
                    isinstance(r, dict) and is_text(r.get('id')) and r.get('relationship') in package.RELATED
                    and is_text(r.get('note')) for r in related):
                problems.append('Use an array for "registry.related_formalizations". Include every earlier formal '
                                'proof of all or part of the result identified in root.md, the records, '
                                'canon/questions/ or canon/bibliography.bib. Give each entry a nonempty "id" '
                                'and "note". Set "relationship" to one of ' + ', '.join(package.RELATED) + '.')
        if problems:
            raise Unusable(problems)
        elements, entries = model['elements'], index['entries']
        derivations, indexes, eligible = {}, {}, []
        for option in options:
            main = option['main']
            if main not in elements or elements[main]['kind'] != 'theorem' or not (
                    elements[main]['settled'] and elements[main]['formal']):
                problems.append(f"option {option['id']}: {main} does not qualify as the main theorem. "
                                "Choose a proof of the root or an eligible unit listed in digest.md. The theorem’s own "
                                "proof must be accepted, have settled premises and be complete in Lean using "
                                "only the allowed axioms.")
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
                    if root is None or root['kind'] != 'theorem':
                        found = [f'the root {self.root} is not a theorem of the library']
                    elif root['statement_hash'] != self.statement_hash:
                        found = [package.posed_hash_problem(self.root, root, self.statement_hash, self.root_match)]
                    elif self.root_changed(index, derived):
                        found = self.root_changed(index, derived)
                    elif canon.beyond_allowed(root, self.allowed):
                        found = ['the root is not proved from the allowed axioms: '
                                 + ', '.join(canon.beyond_allowed(root, self.allowed))]
                    elif main not in package.rests_from(derived, self.root):
                        found = [f'the root does not rest on {main} in this derivation']
                    elif main != self.root:
                        found = self.statement_found(index, derived, f'the main theorem {main}', main,
                                                     'The package describes the main theorem as the research '
                                                     'library states it.', 'the research library')
                        if not found and derived['entries'][main]['source_sha'] != entries[main]['source_sha']:
                            found = [f'The derivation changed {main}. Keep that declaration intact and replace '
                                     'only the proof of the root.']
                if found:
                    problems.append(f"option {option['id']}: its derivation is not accepted: " + '; '.join(found))
                    continue
                derivations[option['id']], indexes[option['id']] = text, derived
            elif option['route'] != 'present':
                problems.append(f"Option {option['id']}: supply the replacement root module in "
                                f"output/derivations/{option['id']}.lean or use 'present' for the existing proof.")
                continue
            elif canon.beyond_allowed(entries[self.root], self.allowed) or main not in package.rests_from(index, self.root):
                problems.append(f"Option {option['id']}: to keep the existing proof, the root declaration itself "
                                f"must have a complete proof using only the allowed axioms and relying on {main}.")
                continue
            else:
                indexes[option['id']] = index
            eligible.append(option['id'])
        if data['choice'] not in eligible:
            raise Unusable(problems + ['The chosen option is ineligible. Eligible options: '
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
            return sorted({f"{item['module']}: {item['user']} has an unfinished proof (`sorry`). "
                           "It has no separate record." for item in found['hidden'].values()
                           if item['sorry'] and item['module'] in changeable}
                          | {f"{entries[name]['module']}: the index groups a declaration under {name} that "
                             "contains `sorry` or depends on another such declaration. Locate the unfinished "
                             "proof before deleting anything. Preserve the public declaration."
                             for name in package.open_under(found, names, self.allowed)
                             if entries[name]['module'] in changeable})

        # A surviving private lemma can contain sorry even if the reduced library
        # builds. Use the new index when possible and check again after restoration.
        problems, built = self.library_ok('take', files=files, extract=True, whole=False)
        opened = open_proofs(index, plan['kept']) if problems else open_proofs(built, built['entries'])
        if problems or opened:
            before = {relative: package.read_text(selected / 'lean' / relative) for relative in files}
            given = {**{'lean/' + relative: text for relative, text in files.items()},
                     **{'before/' + relative: text for relative, text in before.items()},
                     'removed.json': as_json([{key: item[key] for key in ('declaration', 'file', 'proved')}
                                              for item in plan['spans']]),
                     'errors.txt': self.posed() + '\n\n'.join(problems + opened) + '\n'}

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
                    raise Unusable(['The reduced library still failed its check after the proposed repair. '
                                    'Compare these diagnostics with errors.txt and the originals under before/.']
                                   + found)
                left = open_proofs(taken, taken['entries'])
                if left:
                    raise Unusable(left)
                return again, merged, deleted

            back, files, deleted = self.task('restore', given, read, self.sessions.writer)
            # The work folder goes at the end, so the lines that the session deleted are kept in the decisions.
            self.decide('Step 1: restoring the reduced library', '\n'.join([
                ('The reduced library initially failed to build.' if problems else
                 'The reduced library compiled but retained unfinished proofs outside its public declarations.')
                + ' The repaired library built successfully. Restored declarations: '
                + (', '.join(f'`{name}`' for name in back) or 'none') + '.',
                *(['', 'The restoration session deleted the lines below. It could remove unfinished private proofs '
                   'and nonpublic material that depended on declarations it could not restore. The program compared '
                   'the remaining lines with the source, ignoring blank lines and trailing spaces, checked for '
                   'intact public declarations and rebuilt the library. The index showed no remaining open proofs '
                   'of the kinds reported here. Review the deletions yourself. The program cannot judge whether '
                   'each one was necessary.',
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
        self.decide('Step 1: reducing the library', f"Kept {package.counted(len(kept), 'element')} in "
                    f"{package.counted(len(plan['modules']), 'module')}. Removed "
                    f"{package.counted(len(plan['removed']) - len(back), 'element')} and {package.counted(len(plan['deleted']), 'module')}.")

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
                raise Unusable(['Give "parts" as a nonempty array. Each part needs a short lowercase "id" '
                                'beginning with a letter and containing only letters, digits and hyphens, '
                                'and a "modules" array of module names.'])
            ids = [p['id'] for p in parts]
            listed = Counter(module for p in parts for module in p['modules'])
            problems = []
            if len(set(ids)) != len(ids):
                problems.append('Two parts have the same ID. Give each part a unique "id".')
            twice = sorted(module for module, count in listed.items() if count > 1)
            if twice:
                problems.append('List each module only once. Repeated modules: ' + ', '.join(twice))
            extra = listed.keys() - modules
            missing = modules - listed.keys()
            if extra:
                problems.append('Remove these fixed or unknown modules from the assignments: '
                                + ', '.join(sorted(extra)))
            if missing:
                problems.append('Assign these missing modules to a part: ' + ', '.join(sorted(missing)))
            if not isinstance(cross, list) or not all(isinstance(c, dict) and is_text(c.get('id')) and is_text(c.get('what'))
                                                      for c in cross):
                problems.append('Give "cross" as an array. Each item needs "id", "owner", "what" and "touches".')
            else:
                if len({c['id'] for c in cross}) != len(cross):
                    problems.append('Two items in "cross" have the same ID. Give each item a unique "id".')
                problems += [f"Item {c['id']}: set owner to the ID of an existing part." for c in cross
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
        selected = read_json(self.work / 'lib' / '0-selected' / 'index.json')
        index = {'entries': {name: entry for name, entry in selected['entries'].items() if name in kept}}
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
                problems += [f"Item {c['id']}: include an entry in the `cross` array in report.json. Set `done` to true "
                             "only if you changed your part and finished your share of the item. Otherwise use false." for c in owned
                             if type(answered.get(c['id'], {}).get('done')) is not bool]
                if not problems and (files or deleted):
                    # The merge compares the main theorem and the root with those before the step, and discards a
                    # part for what it finds (merge_parts). No session of the part is left then, so the comparison
                    # is made here as well, where the session can still be told what it found.
                    problems, made = self.library_ok('part-' + output.parent.name, base=taken, replace=files,
                                                     delete=deleted, extract=True, whole=False)
                    problems = problems or self.fixed_changed(selected, made)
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
        that the merged library has to pass. A part was accepted on its build and on the comparison of
        the main theorem and the root with those before (fixed_changed), so a proof that it left open,
        an axiom, or a name that differs from another only in case shows first in the index of the
        merged library. So does what the main theorem or the root states where two parts changed it
        together: the index is compared with `before`, the index of the library that the parts were
        made from, and followed from the root. Each part is therefore added under that same check.
        Every discarded part is recorded. Returns (index, the ids merged, the ids discarded)."""
        merged, discarded, replace, delete = [], [], {}, []
        for pid, files, deleted in parts:
            if (set(files) | set(deleted)) & (set(replace) | set(delete)):
                discarded.append(pid)
                self.decide(what, f'The program discarded part {pid} because an earlier part changed the same file.')
                continue
            merged.append(pid)
            replace.update(files)
            delete += deleted

        def checked(name, replace, delete, keep=None):
            """What is wrong with the library that has these changes, and its index."""
            problems, index = self.library_ok(name, base=base, replace=replace, delete=delete, extract=True,
                                              records=records, keep=keep)
            return problems or self.fixed_changed(before, index), index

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
                    self.decide(what, f'The program discarded part {pid} because the merged library failed this check: ' + '; '.join(found))
                else:
                    merged.append(pid)
                    replace.update(files)
                    delete += deleted
            problems, index = checked(label, replace, delete, keep)
        if problems:
            raise Stop('The merged library failed its checks: ' + '; '.join(problems))
        return index, merged, discarded

    def main_changed(self, before, index, name=None):
        """What a step changed in what the main theorem states, or that the root no longer rests on it; empty otherwise.

        `before` is the index of the library that the step was given and `index` the index of the library
        it made. `name` is the theorem's name in `index` where the arrangement gave it another. The
        selection wrote the sentence, the account and the registry's texts from the main theorem as it
        stood, and the package carries them as they were written. A library in which the theorem states
        something else still builds where the proofs that use it compile as they are, and its index
        passes every other check. So the two indexes are compared as the runner compares the root with
        the one that was posed (canon.statement_differences): the statement and every element it rests
        on (canon.statement_scope), a definition also by its source text, which includes its comment.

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
        problems = self.statement_found(stood, index, f'the main theorem {name}', name,
                                        'The package describes the main theorem as stated at selection.')
        if name not in package.rests_from(index, self.root):
            problems.append(f'The revised proof of {self.root} no longer depends on the main theorem {name}. '
                            'The package requires a proof that uses it.')
        return problems

    def root_changed(self, before, index):
        """What a step changed in what the root states, where the main theorem is another theorem; empty when nothing.

        The root's statement hash (package.index_problems) covers the names of definitions used
        in the statement. Their bodies can change outside the modules kept byte for byte
        (package.definition_problems), even in the root's own module. Compare the two indexes
        for those changes too. When the root is the main theorem, main_changed already does this."""
        if self.root == self.state['main']:
            return []
        return self.statement_found(before, index, f'the root {self.root}', self.root,
                                    'The package proves the root as it was posed.')

    def statement_found(self, before, index, what, name, why, earlier='the library before this step'):
        """What the comparison of one statement between two indexes found, as one problem; empty when nothing.

        `earlier` names the library used for comparison. The problem gives the differences, the
        comparison of theorem hashes without binder names where available (package.term_hash_words)
        and the reason for preserving the statement."""
        found = canon.statement_differences(before, index, name, earlier=None)
        if not found:
            return []
        hashes = package.term_hash_words(before, index,
                                         canon.statement_scope((before['entries'], index['entries']), [name]))
        return [f'In the check of {what} against {earlier}, '
                + '; '.join(found) + '.' + hashes + f' {why}']

    def fixed_changed(self, before, index):
        """What a step changed in what the main theorem or the root states (main_changed, root_changed)."""
        return self.main_changed(before, index) + self.root_changed(before, index)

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
                raise Unusable(['output/lean/ is empty. Return the entire arranged library there, '
                                'including unchanged modules.'])
            # Once the output is accepted, the records are moved and deleted by these names (package.follow_renames).
            strange = [value for value in (*renames, *renames.values(), *removed) if not named(value)]
            if strange:
                raise Unusable(['Use full declaration names as keys and values in renames.json and in the '
                                '"declaration" field of removed.json. Invalid names: ' + ', '.join(json.dumps(value, ensure_ascii=False) for value in strange)])
            # Lean is asked about what the records claim to prove or refute under the names that the returned
            # library has. A record that names a renamed declaration would otherwise lose a claim that still holds.
            problems, arranged = self.library_ok('arrange-' + output.parent.name, files=texts, extract=True,
                                                 records=package.renamed_records(records, renames, removed))
            if not problems:
                now = arranged['entries']
                for old in renames:
                    if old not in index['entries'] or old in removed:
                        problems.append(f'In renames.json, {old} must name a merged declaration that you did not remove.')
                owners = {}
                for old in index['entries']:
                    if old in removed:
                        continue
                    new = renames.get(old, old)
                    if new in owners:
                        problems.append(f'{owners[new]} and {old} would both supply the record for {new}. '
                                        'If you merged them, list the eliminated name in removed.json.')
                    owners[new] = old
                lost = [name for name in index['entries'] if renames.get(name, name) not in now and name not in removed]
                if lost:
                    problems.append('These merged declarations appear neither in the returned library under '
                                    'their original or recorded new names nor among those removed: '
                                    + ', '.join(sorted(lost))
                                    + '. Check output/lean/, renames.json and removed.json together.')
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
                    'Removed' + (' (with the editor’s reasons):' if result['removed']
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
        format_guide = records_format()
        confirmed = index['pairs']

        def parsed(output, item, problems):
            path = output / 'records' / (name_path(item['declaration']) + '.md')
            if not path.is_file():
                problems.append(f"records/{name_path(item['declaration'])}.md was not written")
                return None
            text = package.read_text(path)
            try:
                meta = parse_record(text, path.name)['meta']
                if item['why'] == UNSOURCED and meta.get('source'):
                    problems.append(f"{item['declaration']}: leave out the source header. The source reader "
                                    "removed it. Explain the Lean proof in the record.")
            except CanonError as error:
                problems.append(str(error))
                return None
            for key, kind in (('proves', 'same'), ('refutes', 'negation')):
                if meta.get(key) and not confirmed.get(f"{kind}|{item['declaration']}|{meta[key]}"):
                    problems.append(f"{item['declaration']}: omit the header entry `{key}: {meta[key]}`. "
                                    'Lean did not confirm that relationship in this library.')
            return text

        def write(number, group, shared):
            given = {**shared, 'todo.json': as_json(group)}

            def read(output):
                problems, texts = [], {}
                for item in group:
                    texts[item['declaration']] = parsed(output, item, problems)
                findings = Sessions.load(output / 'findings.json', list)
                names = set(index['entries'])
                problems += [f'Finding {n}: name a public declaration in "declaration", set "kind" to one of '
                             + ', '.join(FINDING_KINDS) + ' and give a nonempty explanation in "detail".' for n, f in enumerate(findings, 1)
                             if not (isinstance(f, dict) and f.get('declaration') in names
                                     and f.get('kind') in FINDING_KINDS and is_text(f.get('detail')))]
                if problems:
                    raise Unusable(problems)
                return texts, findings

            return self.task('records-write', given, read, self.sessions.writer, label=f'{tag}-{number}')

        def compare(number, group, shared):
            todo = [{**item, 'record': 'records/' + name_path(item['declaration']) + '.md'}
                    for item in group]
            given = {**shared, 'todo.json': as_json(todo)}

            def read(output):
                verdicts = unique_rows(output / 'verdicts.json', 'declaration')
                problems, texts = [], {}
                for item in group:
                    row = verdicts.get(item['declaration'], {})
                    verdict = row.get('verdict')
                    if verdict not in ('agrees', 'corrected'):
                        problems.append(f"{item['declaration']}: give a verdict of 'agrees' or 'corrected'.")
                    elif verdict == 'corrected':
                        if not is_text(row.get('difference')):
                            problems.append(f"{item['declaration']}: explain in 'difference' what you corrected "
                                            "or what you could not check and why.")
                        texts[item['declaration']] = parsed(output, item, problems)
                    elif row.get('difference', '') != '':
                        problems.append(f"{item['declaration']}: leave 'difference' empty for 'agrees'. If you "
                                        "corrected the record or could not finish checking it, use 'corrected' "
                                        "and return the full record.")
                if problems:
                    raise Unusable(problems)
                return [verdicts[item['declaration']] for item in group], texts

            names = ', '.join(f"`{item['declaration']}`" for item in group)
            found = self.task('records-compare', given, read, self.sessions.assessor,
                              label=f'{tag}-{number}',
                              check=f'independent comparison of the following records with Lean: {names}')
            # Not made: the records stand as their writers left them, each with a verdict that says so.
            return found if found is not None else (
                [{'declaration': item['declaration'], 'verdict': 'not compared'} for item in group], {})

        findings, verdicts = [], []

        def written_and_compared(groups):
            """Write all records in these groups, then have independent sessions compare them with Lean."""
            if not groups:
                return

            def run_batches(task, extra):
                shared = {**library, **tree('records/', records), 'records-format.md': format_guide, **extra}
                return self.sessions.side_by_side([lambda n=n, g=g: task(n, g, shared) for n, g in groups])

            # A rewrite can be due for several reasons. The first reason alone cannot tell
            # the writer whether Lean confirmed the record's existing relation in this index.
            for _, group in groups:
                for item in group:
                    if not item['record']:
                        continue
                    try:
                        meta = parse_record(package.read_text(target / item['record']))['meta']
                    except CanonError:
                        continue  # no usable header to preserve
                    for key, kind in (('proves', 'same'), ('refutes', 'negation')):
                        if key in meta:
                            item['confirmed'] = bool(confirmed.get(f"{kind}|{item['declaration']}|{meta[key]}"))
            written = run_batches(write, {'bibliography.bib': bibliography.read_bytes()})
            for texts, found in written:
                findings.extend(found)
                for name, text in texts.items():
                    write_text(records / (name_path(name) + '.md'), text)
            # Read the records again so every comparer sees all the writers' changes.
            compared = run_batches(compare, {})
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
        verified_before = {row['key'] for row in earlier if row.get('status') == 'verified'}
        settled = {item['key'] for item in every if item['key'] in verified_before
                   and not any(row['declaration'] in listed for row in item['records'])}
        cited = [item for item in every if item['key'] not in settled]
        still = [row for row in earlier if row.get('status') == 'verified' and row['key'] in settled]
        kept = {}  # the words that the entries of those steps hold of each such work
        for row in still:
            kept.setdefault(row['key'], []).extend(row.get('attributions') or [])
        sources, answers = list(still), []
        if cited or requests:
            # The session receives each full record once at its listed path under records/.
            for item in cited:
                for record in item['records']:
                    del record['text']
            given = {'bibliography.bib': bibliography.read_bytes(), 'cited.json': as_json(cited),
                     'requests.json': as_json(requests), **tree('records/', records), **library}

            def read(output):
                rows, problems = {}, []
                for row in Sessions.load(output / 'sources.json', list):
                    key = row.get('key') if isinstance(row, dict) else None
                    if not is_text(key):
                        problems.append('An entry in sources.json is missing its bibliography key. Supply it in "key".')
                    elif key in rows:
                        problems.append(f'sources.json: give only one row for key {key}. '
                                        'List all its attributions in that row.')
                    else:
                        rows[key] = row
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
                problems += [f'sources.json: for {key}, supply an array of "attributions". Each entry needs nonempty strings for '
                             + ', '.join(f'"{field}"' for field in ATTRIBUTION)
                             for key in unformed]
                if not (output / 'bibliography.bib').is_file():
                    raise Unusable(problems + ['output/bibliography.bib was not written'])
                returned_bibliography = package.read_text(output / 'bibliography.bib')
                keys = package.bibliography_keys(returned_bibliography)
                changed = {}
                for relative, path in package.files_under(output / 'records').items():
                    try:
                        text = package.read_text(path)
                        parse_record(text, relative)
                        changed[relative] = text
                    except CanonError as error:
                        problems.append(str(error))
                paths = {name_path(name) + '.md': name for name in index['entries']}
                problems += [f'No declaration in the library corresponds to records/{relative}.' for relative in changed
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
                        problems.append(f'{key} could not be opened, but the records for {names} still cite it. '
                                        'Cite a work you could read that supports the claim, or remove the citation '
                                        f'and the unsupported attribution. Keep `source` only for an exact match.')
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
                                f"sources.json: missing attribution for {key} in the record for {record['declaration']}. "
                                + ('Check these citations: ' + ', '.join(lacking) + '. ' if lacking else
                                   'Check the source named in the header. ')
                                + 'Copy the exact sentence from the final record and give the location and '
                                'verbatim quotation from the work.')
                answered = Sessions.load(output / 'requests.json', list) if requests else []
                by_name = {a.get('declaration'): a for a in answered if isinstance(a, dict)}
                problems += [f"requests.json does not say whether a source was found for {r['declaration']}"
                             for r in requests if type(by_name.get(r['declaration'], {}).get('found')) is not bool]
                def reported_read(key):
                    if not is_text(key) or key not in keys:
                        return False
                    row = rows.get(key, {})
                    return row.get('status') == 'verified' and row.get('opened') in ('full', 'parts', 'abstract')

                for answer in answered:
                    name = answer.get('declaration') if isinstance(answer, dict) else None
                    if not is_text(name) or type(answer.get('found')) is not bool:
                        problems.append('Give a declaration and a Boolean "found" in each row of requests.json.')
                        continue
                    if answer['found']:
                        key = answer.get('key')
                        if not reported_read(key) or name not in texts or source_of(texts[name]) != key:
                            problems.append(f'For an exact match to {name}, give the same bibliography key in '
                                            'requests.json, sources.json and the record’s "source" header. '
                                            'Report what you read in "opened". If you could not verify the match, '
                                            'set "found" to false.')
                    stronger = answer.get('stronger')
                    if stronger is not None and (answer.get('found') or not (
                            isinstance(stronger, dict) and is_text(stronger.get('states')) and is_text(stronger.get('where'))
                            and reported_read(stronger.get('key')))):
                        problems.append(f'requests.json: to propose a stronger result for {name}, set "found" to false. '
                                        'In "stronger", give the verified bibliography "key", the result in "states" '
                                        'and its location in "where". In sources.json, report what you read '
                                        'to verify the result in "opened".')
                    instance = answer.get('instance')
                    if instance is not None and (answer.get('found') or not (
                            isinstance(instance, dict)
                            and all(is_text(instance.get(field)) for field in ('states', 'where', 'specialisation'))
                            and reported_read(instance.get('key'))
                            and package.citations(texts.get(name, ''), {instance['key']}))):
                        problems.append(f'requests.json: to propose a specialization for {name}, set "found" to false. '
                                        'In "instance", give the verified bibliography "key", the theorem in '
                                        '"states", its location in "where" and the derivation in "specialisation". '
                                        'Cite the theorem in brackets in the record’s Literature section. '
                                        'Report what you read in the "opened" field of sources.json.')
                if problems:
                    raise Unusable(problems)
                return list(rows.values()), returned_bibliography, changed, answered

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
                    'The source reader removed the `source` key from these records. The reader could not identify '
                    'the work, obtain the text or verify an exact match. Records that had not yet gone to a writer '
                    'in this round went back for a rewrite from Lean and a separate comparison. '
                    'See the report for skipped checks and the comparison notes here for any limits.', '',
                    *[f'- `{name}`' + (': written again' if name in rewritten else '') for name in lost]]))
            gone = [row for row in sources if row.get('status') == 'removed']
            if gone:
                # The session says in `note` where it searched for a work that it did not find. The work folder goes at
                # the end, so its words are kept here.
                self.decide(f'Step {step}: the sources', '\n'.join([
                    'The source reader could not identify these works in a publication registry and removed '
                    'them from the bibliography. The reader’s search notes follow.', '',
                    *[f"- {row['key']}" + (f": {collapsed(row['note'])}" if is_text(row.get('note')) else '')
                      for row in gone]]))
        write_json(target / 'findings.json', findings)
        write_json(target / 'sources.json', sources)
        write_json(target / 'verdicts.json', verdicts)
        write_json(target / 'requests.json', answers)
        # The exit check.
        current = package.read_records(records)
        problems = package.index_problems(index, self.root, self.statement_hash, self.allowed, current,
                                          self.root_match)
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
            self.decide(f'Step {step}: the records', 'The program removed the records for these deleted declarations: '
                        + ', '.join(f'`{name}`' for name in dropped) + '.')
        # What a comparer says of a record that it corrected is kept in the decisions, since the work folder goes at
        # the end; its instruction has it say there as well which part of a record it could not compare.
        corrected = [verdict for verdict in verdicts
                     if verdict['verdict'] == 'corrected' and is_text(verdict.get('difference'))]
        if corrected:
            self.decide(f'Step {step}: record corrections and limits of comparison', '\n'.join(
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
                'has': f'`{name}`, a weaker or more specific result',
                'reason': f"The source reader reports this stronger form in the work with bibliography key "
                          f"`{stronger['key']}` ({stronger['where'].strip()}). Check that the library’s result "
                          "follows from this form.",
                'closed_by': None, 'source': stronger['key'], 'where': stronger['where'].strip(),
                'result': request['result']})
            if free:
                item['gap'] = f'c{number}'
        # The source reader proposes applications of general theorems. compare_draft filters them
        # before the paper command assigns the surviving applications to section writers.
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
                                'note': 'No editor received this item. The declaration is missing from the library '
                                        'or belongs to a fixed definition module.'})
            else:
                by_part.setdefault(depmap.folder_of(entry['module']), []).append(item)
        if by_part:
            modules = [module for module, _ in canon.library_modules(arranged / 'lean', self.library)]
            library = tree('lean/', arranged / 'lean')
            records = tree('records/', self.work / 'lib' / '6-sources' / 'records')

        def fold(part, given_items):
            inside = lambda module: depmap.folder_of(module) == part
            # A conclusion can matter to a passage that needed no gap request.
            # Show those direct uses to the editor considering its removal.
            supplied = []
            for item in given_items:
                if item['from'] == 'records' and item['kind'] == 'conclusion':
                    linked = [row['text'] for row in draft['statements'] + draft['formulas']
                              if row.get('element') == item['declaration']]
                    item = {**item, 'draft_texts': linked}
                supplied.append(item)
            given = {**library, **records, 'items.json': as_json(supplied), 'part.json': as_json({
                'id': part, 'modules': [m for m in modules if inside(m) and m not in self.definitions],
                'interface': package.interface(index, [m for m in modules if inside(m)],
                                               (self.root, self.state['main']))})}

            def read(output):
                report = Sessions.load(output / 'report.json')  # first: a report that does not parse goes back to a session
                files, deleted, problems = package.part_output(output, report, arranged / 'lean', inside,
                                                               self.definitions, inside)
                answers = {}
                for answer in report.get('items', []):
                    if not isinstance(answer, dict) or not is_text(answer.get('id')):
                        problems.append('Each item in report.json needs an ID from items.json.')
                        continue
                    rid = answer['id']
                    if rid in answers:
                        problems.append(f'Item {rid}: give only one answer in report.json.')
                    answers[rid] = answer
                for item in given_items:
                    answer = answers.get(item['id'], {})
                    if type(answer.get('closed')) is not bool:
                        problems.append(f"Item {item['id']}: include an entry in the `items` array in report.json. "
                                        "Set `closed` to true or false and explain the outcome in `note`.")
                    elif answer['closed'] and item['from'] != 'records' and not (
                            isinstance(answer.get('declarations'), list) and answer['declarations']):
                        problems.append(f"Item {item['id']}: put the declaration that supplies the requested result "
                                        "first in `declarations`.")
                    elif not answer['closed'] and not is_text(answer.get('note')):
                        problems.append(f"Item {item['id']}: explain in note why the request remains open.")
                if not problems and (files or deleted):
                    # As for a part of the simplification (simplify): the comparison that the merge makes is made
                    # here too, where the session can still be told what it found.
                    problems, made = self.library_ok('fold-' + output.parent.name, base=arranged / 'lean', replace=files,
                                                     delete=deleted, extract=True, whole=False)
                    problems = problems or self.fixed_changed(index, made)
                if problems:
                    raise Unusable(problems)
                return {'files': files, 'deleted': deleted, 'report': report}

            return self.discardable(f'Step 6: the fold-back of the part {part}', lambda: self.task(
                'foldback', given, read, self.sessions.writer, label=part.replace('.', '-'), names={'part': part}))

        parts = sorted(by_part)
        results = self.sessions.side_by_side([lambda part=part: fold(part, by_part[part]) for part in parts])
        accepted = [(part, result) for part, result in zip(parts, results) if result is not None]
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
                                'The program discarded the edits to this part and kept the previous files.'})
        write_json(folded / 'index.json', new)
        write_json(folded / 'foldback.json', {'items': outcome, 'merged': merged, 'discarded': discarded})
        lines = []
        for item in outcome:
            result = ('closed' + (' by ' + ', '.join(f'`{name}`' for name in item['declarations'])
                                   if item['declarations'] else '') if item['closed'] else 'not closed')
            lines.append(f"- {item['id']} ({item['from']}, `{item['declaration']}`): {result}."
                         + (f" {item['note'].strip()}" if item['note'].strip() else ''))
            if not item['closed']:
                # This request otherwise disappears during cleanup, leaving only an ID and a reply.
                lines.append('  - Request: ' + collapsed(item.get('wanted') or item['detail']))
        self.decide('Step 6: last library edits before the freeze',
                    'A closed request means the editor reported completing the work and the program accepted '
                    'that part of the library in the merge. An open request can reflect an unfinished proof, '
                    'a change the editor judged unnecessary or a proposal that never entered the library. '
                    'Check the reasons below and compare the final paper and records with the library.\n\n' + '\n'.join(lines)
                    if lines else 'No changes were requested.')

    def records_again(self):
        folded, arranged, searched = (self.work / 'lib' / name for name in ('6-folded', '4-arranged', '6-sources'))
        index = read_json(folded / 'index.json')
        draft = read_json(searched / 'draft.json')
        outcome = {item['id']: item for item in read_json(folded / 'foldback.json')['items']}
        raised = [gap for gap in draft['gaps'] if gap.get('source')]
        # A declaration that the fold-back gave the library in the form of a source. The session that checks sources
        # opens the source once more, and enters it into the record only if it states the declaration as it now is.
        requests = [{'declaration': outcome[gap['id']]['declarations'][0], 'result': gap['result'], 'source': gap['source'],
                     'reason': f"An earlier reading of {gap['source']} ({gap['where']}) prompted this request. "
                               "Compare the current declaration with that passage."}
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
        rows = [row for row in read_json(folded / 'sources.json') if row.get('status') == 'verified']
        verified = {row['key'] for row in rows}
        lines = []
        for answer in read_json(searched / 'requests.json'):
            name = answer.get('declaration') if isinstance(answer, dict) else None
            if not name:
                continue
            gap, note = gaps.get(name), f" {answer['note'].strip()}" if is_text(answer.get('note')) else ''
            instance = answer.get('instance') if isinstance(answer.get('instance'), dict) \
                and answer['instance'].get('key') in verified else None
            if answer.get('found'):
                lines.append(f"- `{name}`: the search reported an exact match in {answer.get('key')}.{note}")
            elif gap is None:
                lines.append(f'- `{name}`: no exact match was reported.{note}')
            else:
                item = outcome.get(gap['id'], {})
                said = (f"- `{name}`: the source reader reported a stronger or more general form in "
                        f"`{gap['source']}` ({gap['where']}): "
                        f"{package.sentence(gap['wanted'])}")
                if note:
                    said += ' ' + package.sentence(note)
                if item.get('closed'):
                    new = item['declarations'][0]
                    checked = entered.get(new, {})
                    result = (f"The source reader reported an exact match in {checked.get('key')}."
                              if checked.get('found') else 'The source reader did not confirm an exact match.')
                    if is_text(checked.get('note')):
                        result += ' ' + package.sentence(checked['note'])
                    lines.append(f'{said} The editor identified `{new}` as the declaration to check against that passage. {result}')
                else:
                    lines.append(f'{said} The request remains open. '
                                 + package.sentence(item.get('note', '').strip() or 'No change was made.'))
            if instance:
                lines.append(f"  - The source reader also identified a possible specialization of "
                             f"{instance['key']} ({collapsed(instance['where'])}).")
        if lines:
            self.decide('Step 6: the sources the draft asked for', '\n'.join([
                'These are search results and proposed uses before the freeze. Later edits can change the '
                'declarations or citations. Check the final paper and `paper/correspondence.json` for actual uses.',
                '', *lines]))
        # Record the scope of the evidence behind header citations before cleanup.
        # The finished paper can use a different set of citations.
        cited = package.cited(folded / 'records', index, verified) if verified else []
        partly = partly_opened(rows, [(item['key'], record['declaration'])
                                      for item in cited for record in item['records'] if record['header']])
        if partly:
            self.decide('Step 6: limits on source access for the final records', '\n'.join([
                'The headers of the records below name these works. The source checks retained for the final '
                'records do not show that the full texts were opened. Treat each attribution as supported only '
                'to the extent of the text checked. See the final paper for actual citations.', '',
                *[f'- {work}: ' + ', '.join(names) for work, names in partly.items()]]))
        if disagreeing:
            self.decide('Step 6: possible overstatements in the records', '\n'.join([
                'The draft reader flagged possible overstatements in these records. The writers were asked to '
                'check them against the Lean declarations. See the comparison notes '
                'for corrections and limitations, and the report for any skipped checks.', '',
                *[f'- `{name}`: {collapsed(text)}' for name, text in sorted(disagreeing.items())]]))
        if late:
            self.decide('Step 6: findings reported after the last Lean edits', '\n'.join([
                'After the last library edits, the record writers reported '
                f"{package.counted(len(late), 'further finding')}. There is no further round of library edits "
                'to address these findings.', '',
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
            return name is not None and (
                name in disagreeing or package.declaration_changed(before['entries'].get(name), entries.get(name)))

        def row(rid, kind, item, text, declaration):
            entry = entries.get(declaration)
            if entry is None:
                declaration = None
            record = 'records/' + name_path(declaration) + '.md' if declaration else None
            return {'id': rid, 'kind': kind, 'label': item.get('label'), 'section': item.get('section'), 'draft': text,
                    'declaration': declaration, 'lean': 'lean/' + entry['file'] if entry else None,
                    'span': entry['span'] if entry else None,
                    'record': record if record and (folded / record).is_file() else None}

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
                found = unique_rows(output / 'verdicts.json', 'id')
                problems = []
                for item in rows:
                    verdict = found.get(item['id'], {})
                    if verdict.get('verdict') not in ('same', 'rewritten', 'cut'):
                        problems.append(f"{item['id']} has no verdict of \"same\", \"rewritten\" or \"cut\"")
                    elif verdict['verdict'] == 'rewritten' and not is_text(verdict.get('text')):
                        problems.append(f"{item['id']} is rewritten and verdicts.json does not give the text")
                    elif verdict['verdict'] != 'cut' and item['declaration'] is None:
                        problems.append(f"{item['id']}: use 'cut' because no declaration was assigned.")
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
            raise Stop('The following passages have no supporting declaration: ' + '; '.join(problems))
        # Retain proposed applications by surviving declaration and verified key, unless
        # the draft adopted the stronger form. Only the manuscript shows which were used.
        sources = [row for row in read_json(folded / 'sources.json') if row.get('status') == 'verified']
        verified = {row['key'] for row in sources}
        given_form = {gap['element'] for gap in gaps.values() if gap.get('source') and gap.get('closed_by')}
        draft['instances'] = [entry for entry in draft['instances']
                              if entry['element'] in entries and entry['element'] not in given_form
                              and entry['key'] in verified]
        # A later revision can remove a citation or a sentence without removing the declaration.
        cited = package.cited(folded / 'records', index, verified) if verified else []
        current = {(item['key'], record['declaration']): collapsed(record['text'])
                   for item in cited for record in item['records']}
        draft['attributions'] = []
        for row in sources:
            for entry in row.get('attributions') or []:
                text = current.get((row['key'], entry['declaration']))
                if text and collapsed(entry['sentence']) in text:
                    draft['attributions'].append({'key': row['key'], **{field: entry[field] for field in ATTRIBUTION}})
        target.mkdir(parents=True, exist_ok=True)
        for name in ('plan.json', 'study.md'):
            shutil.copyfile(self.work / 'draft' / name, target / name)
        write_json(target / 'draft.json', draft)
        write_json(target / 'verdicts.json', verdicts)
        cut = [verdict['id'] for verdict in verdicts if verdict['verdict'] == 'cut']
        rewritten = [verdict['id'] for verdict in verdicts if verdict['verdict'] == 'rewritten']
        if cut or rewritten:
            self.decide('Step 6: matching the draft to the revised library', 'Cut from the draft: '
                        + (', '.join(cut) or 'nothing') + '. Rewritten in the comparison: '
                        + (', '.join(rewritten) or 'nothing') + '. '
                        'For a numbered statement or displayed formula, a rewrite changes the draft itself. '
                        'For a claim requested separately (`kind` set to `assertion`), the comparison keeps or '
                        'drops the link to a supporting declaration. Only the comparison file contains the '
                        'proposed replacement wording for that claim. Cleanup normally removes this file.')
        # A draft can propose an application even when the record has no header citation.
        # Report these uses separately so the operator can check them in the finished paper.
        partly = partly_opened(sources, [(entry['key'], entry['element']) for entry in draft['instances']])
        if partly:
            self.decide('Step 6: limits on source access for proposed specializations', '\n'.join([
                'The draft proposes using a general theorem from each work below. The retained source checks '
                'do not show that the full texts were opened. Check the final paper for actual uses.', '',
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
            raise Stop('These modules differ from the versions indexed in step 6: ' + ', '.join(sorted(stale)))
        project = package.lake_project(self.settings)
        build = package.build_files(self.library, self.name, project, self.state['version'],
                                    (lean / (self.library + '.lean')).is_file())
        for name, text in build.items():
            write_text(lean / name, text)
        toolchain = build['lean-toolchain'].strip()
        first = self.work / 'first' / 'lean'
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
            challenge = package.read_text(first.parent / 'Challenge.lean')
            if both:
                challenge = package.with_main_statement(challenge, entries[main]['statement'])
            texts = {'Challenge.lean': challenge,
                     'Solution.lean': package.solution_text([entries[self.root]['module']]
                                                            + ([entries[main]['module']] if both else [])),
                     'comparator.json': as_json(package.comparator(compared)),
                     'Check.lean': package.check_text([entries[self.root]['module'], entries[main]['module']],
                                                      [self.root, main])}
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
            return ('These statements differ between Challenge.lean and the library: ' + ', '.join(differing)) if differing else None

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
                self.decide('Step 7: what is compared', f'Only the root was compared. Including the main theorem `{main}` '
                            f'in Challenge.lean failed: {failed}')
        elif main != self.root:
            self.decide('Step 7: what is compared', f'Only the root was compared. The statement of the main theorem '
                        f'`{main}` names declarations outside the definition modules ('
                        + ', '.join(f'`{used}`' for used in named
                                    if used not in entries or entries[used]['module'] not in self.definitions)
                        + '), so it cannot be stated in Challenge.lean. Check.lean still prints the main theorem and its axioms.')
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
            problems.append(package.posed_hash_problem(self.root, entries[self.root], self.statement_hash,
                                                       self.root_match))
        # Lake rebuilds bundled libraries from source. Use the same Check.lean results for the
        # registry, paper materials and README, even when only the root was compared.
        checked = {name: axioms[name] for name in (self.root, main) if name in axioms}
        metadata = package.formalization(
            title, decision, package.read_text(folded / 'bibliography.bib'), self.config,
            self.config['licence'], models, self.library, compared, record,
            {name: entries[name]['module'] for name in compared}, toolchain,
            {name: ((records.get(name_path(name)) or {}).get('sections') or {}).get('Statement')
             or entries[name]['statement'] for name in compared},
            sorted({axiom for found in checked.values() for axiom in found}))
        write_text(lean / 'formalization.yaml', package.yaml_text(metadata) + '\n')
        problems += package.registry_problems(lean, self.config['licence'])
        if problems:
            raise Stop('the frozen library does not pass its check: ' + '; '.join(problems))
        remove_tree(stage)
        # Only this in-memory index goes to the paper and map. Keep the pre-freeze index for comparison.
        for name, found in checked.items():
            entries[name]['axioms'] = sorted(found)
        package.make_view(self.work / 'view' / 'frozen', folded / 'lean', self.package / 'records',
                          folded / 'bibliography.bib', index, self.work / 'source', self.settings,
                          self.proof_account(index))
        requires = ', '.join(f"{p['name']} (bundled)" if p.get('type') == 'path'
                             else f"{p['name']} {p.get('inputRev') or p['rev'][:12]}" for p in
                             read_json(lean / 'lake-manifest.json')['packages'] if not p.get('inherited'))
        # The instance may allow an axiom beyond the three that the registry's comparator permits (comparator.json).
        # A compared theorem that depends on one passes the check above, and the registry will not take it.
        outside = sorted({axiom for name in compared for axiom in axioms[name]} - set(package.PERMITTED_AXIOMS))
        fails = measure['fails'] + ([f"The compared theorems depend on {', '.join(outside)}, which the settings of the "
                                     "research allow; the registry's comparator permits "
                                     + ', '.join(package.PERMITTED_AXIOMS) + ' only'] if outside else [])
        write_json(self.work / 'freeze.json', {**package.freeze_hashes(self.package), 'compared': compared,
                                               'axioms': checked,
                                               'check_output': out, 'toolchain': toolchain, 'requires': requires,
                                               'title': title, 'fails': fails})

    # -- stage 3: history and knowledge archive ---------------------------------------------------------

    def archive(self):
        info = package.knowledge_archive(self.instance, self.state['run']['commit'], self.package / 'knowledge',
                                         self.name, self.account_names)
        wanted = lambda name: name.startswith(('knowledge/', 'canon/approaches/', 'canon/questions/'))
        members = package.archive_members(self.package / 'knowledge' / info['archive'], wanted)
        write_json(self.work / 'history' / 'ledger.json', package.ledger(members))
        write_json(self.work / 'history' / 'archive.json', info)

    def history(self):
        archive = read_json(self.work / 'history' / 'archive.json')
        rows = read_json(self.work / 'history' / 'ledger.json')
        path = self.package / 'knowledge' / archive['archive']
        # Keep publication folders (including nested files) and only the assigned undated records.
        folders = {row['record'].rsplit('/', 1)[0] + '/' for row in rows
                   if row['kind'] not in ('approach', 'question')}
        records = {row['record'] for row in rows}
        members = package.archive_members(path, lambda name: name in records or any(
            folder in folders for folder in package.parent_folders(name)))
        pointed = package.event_members(rows, members)

        def given_members(group):
            return {'archive/' + name: members[name] for row in group for name in pointed[row['event']]}

        def write(number, group):
            def read(output):
                found = unique_rows(output / 'entries.json', 'event')
                problems = [f"Event {row['event']}: provide a nonempty text field in entries.json." for row in group
                            if not is_text(found.get(row['event'], {}).get('text'))]
                problems += [f"Event {row['event']}: copy the record path exactly from ledger.json."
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
            # Supply the evidence from earlier batches independently of the writer's account.
            assigned = []
            for row, entry in zip(group, entries):
                item = {key: entry[key] for key in ('event', 'date', 'text', 'list', 'record')}
                item['by'] = row['by']
                for key in ('versions_at_publication', 'resolution_effects'):
                    if key in row:
                        item[key] = row[key]
                assigned.append(item)
            given = {'entries.json': as_json(assigned), **given_members(group)}

            def read(output):
                found = unique_rows(output / 'verdicts.json', 'event')
                problems = []
                for entry in entries:
                    verdict = found.get(entry['event'], {})
                    if verdict.get('verdict') not in ('stands', 'corrected'):
                        problems.append(f"Event {entry['event']}: give a verdict of 'stands' or 'corrected'.")
                    elif verdict['verdict'] == 'corrected' and not is_text(verdict.get('text')):
                        problems.append(f"Event {entry['event']}: include the corrected text.")
                    elif verdict['verdict'] == 'corrected':
                        if entry['list'] and 'list' not in verdict:
                            problems.append(f"Event {entry['event']}: return the full list with the corrected text. "
                                            "Use an empty array only if no items should remain.")
                        problems += package.entry_problems(entry['event'], verdict['text'], verdict.get('list', []))
                if problems:
                    raise Unusable(problems)
                corrected = lambda entry: found[entry['event']]['verdict'] == 'corrected'
                return [{**entry, 'verdict': found[entry['event']]['verdict'],
                         'text': found[entry['event']]['text'] if corrected(entry) else entry['text'],
                         'list': (found[entry['event']].get('list') or []) if corrected(entry) else entry['list']}
                        for entry in entries]

            found = self.task('history-read', given, read, self.sessions.assessor, label=number,
                              check=f"independent comparison of timeline entries {entries[0]['event']} to "
                                    f"{entries[-1]['event']} with the archived records")
            # Not made: the entries stand as they were written, each with a verdict that says so.
            return found if found is not None else [{**entry, 'verdict': 'not read'} for entry in entries]

        read_through = self.sessions.side_by_side([lambda n=n, g=g, e=e: check(n, g, e)
                                                   for (n, g), e in zip(groups, written)])
        entries = []
        destination = self.work / 'history' / 'entries'
        destination.mkdir(parents=True, exist_ok=True)
        for (number, _), found in zip(groups, read_through):
            write_json(destination / (number + '.json'), found)
            entries += found
        problems = [f"Event {entry['event']} points to {entry['record']}, which is missing from the archive."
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
                raise Stop(f"The paper command exited with code {code}. "
                           + (f"The last `end` event in {out / 'log.json'} reports {end.get('status')}."
                              if end else f"No `end` event was found in {out / 'log.json'}."))
            # What the next start does with this manuscript, as paper_run decides it then from the same log.
            again = ('On restart, the command keeps the manuscript and repeats the automated checks, '
                     'typesetting and repairs. If they fail again, the following restart deletes the manuscript '
                     'and writes a new one from the draft.'
                     if paper.typeset_untried(log)
                     else 'On restart, the command deletes the failed manuscript and writes a new one from the draft. '
                          'To keep the failed version, first copy the work folder’s `paper/` directory elsewhere.')
            raise Stop('The manuscript still failed these checks after repair:\n'
                       + '\n'.join(f"- {item['check']}, after {item['after_repairs']} repairs: "
                                   + collapsed(str(problem))
                                   for item in failing for problem in item['problems'])
                       + f"\nThe last `end` event of {out / 'log.json'} has these problems in full.",
                       todo='Review the reported problems. If they identify a missing or misconfigured TeX '
                            'command or dependency, correct that first. Leave the manuscript unchanged. ' + again)
        target = self.package / 'paper'
        target.mkdir(parents=True, exist_ok=True)
        for name in ('paper.tex', 'paper.pdf', 'references.bib', 'correspondence.json'):
            if not (out / name).is_file():
                raise Stop(f'the paper command left no {name}')
            shutil.copyfile(out / name, target / name)
        closed = end.get('closed') or []
        if closed:
            self.decide('Stage 4: changes and remaining findings after paper repairs', '\n'.join([
                'The closing pass can remove unsupported claims or restate numbered results. The entries below '
                'also record any findings that remain unresolved.', '',
                *(['Several findings can concern the same passage. The running text includes the abstract and '
                   'the text outside numbered statements and proofs. A displayed formula inside a proof also '
                   'counts if something outside the proof refers to it. Deleting the references can therefore '
                   'clear a finding while leaving the formula in the proof.', '']
                  if any(entry['kind'] in ('removed', 'uncovered') for entry in closed) else []),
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
            self.decide('Stage 4: reasons for keeping passages the readers questioned', '\n'.join(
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
                 'declarations.md': package.declarations_text(index),
                 'introduction.tex': introduction.read_bytes(),
                 'timeline.md': (self.package / 'history' / 'timeline.md').read_bytes()}

        def prose(output):
            texts, problems = {}, []
            for name in ('outline.md', 'obtained.md'):
                if not (output / name).is_file() or not package.read_text(output / name).strip():
                    problems.append(f'output/{name} was not written')
                    continue
                texts[name], missing = package.fill(package.read_text(output / name), facts)
                problems += [f'{name}: {{{{facts.{key}}}}} refers to a missing key. Use a key from facts.json or omit the figure.' for key in missing]
                # A placeholder in another form, such as one whose key holds a hyphen, is not filled and names no key.
                # It is refused here, where the session can still be told of it.
                if not missing and '{{facts.' in texts[name]:
                    problems.append(f'{name}: use {{{{facts.<key>}}}} for each figure. Replace <key> with the exact '
                                    'key from facts.json.')
                # A link is read here, where the session can still be told of it. The final check reads every link
                # as well, and no step before it is made again. README.md and MANIFEST.sha256 are written after the
                # prose, so a link to one of them is left to that check.
                problems += [f'{name}: the link to {target} does not resolve. Use a path relative to the package root.' for target in package.unresolved_links(texts[name], self.package, self.package)
                             if target not in ('README.md', 'MANIFEST.sha256')]
            if problems:
                raise Unusable(problems)
            return texts

        # The result in words: the selection's sentence, and the proposition as the record of the root states it.
        # root.md is not printed. It is a document of the research: it poses a task, and it names the research's files.
        root_file = self.package / 'records' / (name_path(self.root) + '.md')
        posed = ''
        if root_file.is_file():
            posed = parse_record(package.read_text(root_file), root_file.name)['sections'].get('Statement', '')
        result = decision['sentence'].strip() + (
            f'\n\nThe package record for `{self.root}` states the original proposition as follows.\n\n{posed.strip()}'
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
                raise Unusable(['Each finding needs a file path in "file", a description in "problem" and a string in '
                                '"quote". Leave "quote" empty only for an unreadable document.'])
            return findings

        findings = self.task('package-read', copy, read_findings, self.sessions.assessor,
                             check='independent reading of the proposed package without the research archive or final checksum list') or []  # not made: nothing was found, and the report says that nobody looked
        if self.not_done() != unmade:
            compose(texts)  # the README says which checks were not made, and this reading is now one of them
        # A finding in one of the two prose sections is corrected by a session. Any other finding is in a sentence
        # that the program writes or that an earlier stage fixed, which no session of this stage may rewrite: it is
        # reported to the user with the package, and the run goes on.
        findings = [{**f, 'in_prose': f['file'] == 'README.md' and bool(f['quote'].strip())
                     and any(collapsed(f['quote']) in collapsed(text) for text in texts.values())} for f in findings]
        write_json(self.work / 'findings.json', findings)
        inside = [{key: f[key] for key in ('file', 'quote', 'problem')} for f in findings if f['in_prose']]
        outside = [f for f in findings if not f['in_prose']]
        if inside:
            again = {**given, 'findings.json': as_json(inside),
                     **{'previous/' + name: (self.work / self.state['accepted']['readme-write']['folder'] / 'output' / name).read_bytes()
                        for name in ('outline.md', 'obtained.md')}}
            texts = self.task('readme-write', again, prose, self.sessions.writer, label='correction')
            compose(texts)
            self.decide('Stage 5: the documents', 'An independent AI reader checked the package as a visitor. '
                        'The visitor reported the following issues. The writer returned '
                        'both the proof outline and the history section of the README. The visitor did not read '
                        'the replacement text again.\n\n'
                        + '\n'.join(package.finding_lines(inside)))
        if outside:
            self.decide('Stage 5: visitor findings outside the two editable passages', '\n'.join([
                'These findings did not match either editable README passage, so the writer did not receive them. '
                'Check them against the final files.', '', *package.finding_lines(outside)]))
        write_text(self.package / 'MANIFEST.sha256', package.manifest_text(self.package))

    # -- stage 6: the final check, and the end ----------------------------------------------------------

    def final_check(self):
        problems = package.standalone_problems(self.package, self.work, self.account_names,
                                               read_json(self.work / 'freeze.json'))
        if problems:
            # No step before this one is made again, so a new start meets the same package and stops here again.
            raise Stop('the package does not pass its final check: ' + '; '.join(problems), todo=(
                'The final check reads the finished package. Repeating the command reuses the same files. '
                'Restore any accidentally changed product to its recorded version. If an earlier step produced '
                'a defective file, preserve the evidence and obtain the user’s decision before abandoning the run. '
                'Do not edit a saved product to bypass the check. If the check itself was faulty, correct the '
                'program. The same command then '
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
        entry = (f"- [{facts['title']}](solved/{self.name}/README.md): {collapsed(decision['sentence'])} "
                 + package.release_of(freeze['toolchain'])
                 + (f", {freeze['requires']}" if freeze['requires'] else '')
                 + f"; root `{self.root}`.")
        # Different packages share the listing. Hold the lock from the first read through replacement.
        try:
            with InstanceLock(self.work.parent / 'solved-readme.lock', holder='repository README', wait=10):
                added = package.add_solved_entry(REPOSITORY / 'README.md', self.name, entry)
        except RuntimeError as error:
            raise OSError(f'Could not update the repository README: {error}') from error
        fails = freeze['fails']
        fill = []
        if not self.config['authors']:
            fill.append('The configuration named no authors. The registry requires people in both '
                        '`project.authors` and `project.responsible_maintainers` in `lean/formalization.yaml`.')
        registry = decision['registry']
        # The registry asks a result that was known for a work that has it, and a work that gives context is none.
        # The works are read from the file the freeze wrote, which also lists the one the record of the root names.
        listed = package.provenance(registry, self.solved / 'lean' / 'formalization.yaml')['sources']
        if registry['origin'] != 'original' and not any(
                work.get('relationship') in ('formalizes', 'adapts', 'independently-proves') for work in listed):
            fill.append('The result is marked source-based, but `sources` in `lean/formalization.yaml` has no '
                        'qualifying relationship. Check the evidence before adding `formalizes`, `adapts` or '
                        '`independently-proves`. A matching statement alone does not establish how the proofs relate.')
        fill += [f'{rule}. The registry will not accept the package as it is.' for rule in fails]
        fill.append('Review “Where the result comes from” in the README. Check the stated publication history '
                    'and source relationships. These judgments came from selection. Check that they still describe the '
                    'proof after editing. Document any additional claims with evidence, including the scope '
                    'of any search for earlier work. Explain the research area and intended readership.')
        if registry['origin'] == 'original':
            fill.append('Check for earlier public accounts missing from the research records, including your own '
                        'preprints, notes or deposited work. Include applicable accounts under `sources` in '
                        '`lean/formalization.yaml`. Reconsider the classification if the result was already published.')
        if not registry['related_formalizations']:
            fill.append("`related_formalizations` in `lean/formalization.yaml` is empty. The packaging run did not "
                        'conduct a separate search for earlier formal proofs. Add any you know and explain their relationship to this work.')
        if facts['registry_sources'] > (registry['origin'] == 'original'):
            fill.append('`author_endorsement` of each source is left out of `lean/formalization.yaml`. Confirm what '
                        'contact or participation actually occurred before recording a status. The choices are '
                        '`participated`, `endorsed`, `no-response`, `not-contacted`, `declined`, `n/a` and `other`.')
        fill.append(f"The library uses {freeze['toolchain']}. The registry uses tools from that Lean release "
                    'to render and export the submission. Those steps can fail even after a successful local build. '
                    "Before submitting, check the current minimum version and read the registry's open issues for this release.")
        fill.append('Submission requires a separate repository with this package at its root and `lean` as the project '
                    'directory. Nothing was submitted.')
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
            f"The package is in place: `solved/{self.name}/`. "
            + ('The command added a link under “Solved problems” in the repository README.' if added else
               'The repository README already linked to this package. Check that its description is still current.')
            + ' Nothing was committed or pushed.', '',
            'The package presents one selected proof. The archive and timeline cover the wider research '
            'at the saved commit. See `decisions.md` for the choice of proof, later edits, discarded changes '
            'and unresolved requests. Check the limitations below before sharing the package.', '',
            '## What was made', '',
            f"- The library `{self.library}` in `lean/` has {package.counted(facts['modules'], 'module')}, "
            f"{package.counted(facts['lines'], 'line')} and {package.counted(facts['declarations'], 'public declaration')}. "
            "The folder also contains the build files, `Check.lean`, `Challenge.lean`, `Solution.lean`, "
            "the comparator configuration (`comparator.json`) and the registry metadata (`formalization.yaml`).",
            *([f"- `lean/local-packages/` contains {facts['bundled']}. Compare these copies with the original "
               "dependencies before sharing the package. Check for private files, missing notices and separate "
               "licence terms, including for modules the proof never imports."] if facts.get('bundled') else []),
            f"- `records/`: {package.counted(facts['records'], 'record')} and the bibliography "
            f"({package.counted(facts['sources'], 'entry', 'entries')}).",
            '- `paper/` contains the paper and its comparison with the library. `dependency-map/` shows how '
            'the results depend on one another.',
            '- `history/timeline.md` points to records in the research archive. The archive and its '
            'manifest are in `knowledge/`.',
            '- The package root contains `README.md`, `LICENSE` and the checksum list `MANIFEST.sha256`.', '',
            '## What the checks established', '',
            '### The proof and the Lean library', '',
            f"- The research had a formal proof of the root at commit `{self.state['run']['commit']}`.",
            '- The run checked the library module format and the 10,000-line limit per file. '
            + package.import_check(self.root, self.library),
            f"- The staged Lake build succeeded. The root `{self.root}` has the original elaborated statement. "
            f"Lean reports these axioms for it: {facts['axioms_root']}."
            + (f" For the main theorem `{self.state['main']}` it reports: {facts['axioms_main']}."
               if self.state['main'] != self.root else '')
            + f" The program compared the statements of {facts['compared']} in `Challenge.lean` and the "
            'library after Lean elaborated them. The statements matched. The program did not run an external comparator.',
            *(['- ' + facts['axiom_warning']] if facts.get('axiom_warning') else []),
            '', '### Records, sources and paper', '',
            f'- Each public declaration of `{self.library}` has a record that parses. Rewritten records were assigned for separate '
            'comparison against Lean. See any record corrections and limits of comparison in `decisions.md` '
            'and skipped checks below. Inherited records and later citation edits may have had no such comparison.',
            '- Every record citation the program recognized matches a bibliography entry marked `verified`. '
            'That status means the source reader identified the work in a registry. It does not establish that the '
            'full text was available or that every attribution is correct.',
            '- Each retained draft statement and formula names a declaration in the library. The final draft comparison '
            'targets gaps, changed declarations and reported disagreements. It does not repeat every earlier check.',
            '- The paper was typeset. See `paper/correspondence.json` for each numbered statement and its comparison '
            'status. Readers checking attributions in the running text had source quotations only when '
            'the draft supplied them. See the exceptions '
            'below and any findings retained in `decisions.md`.'
            + (f" The final manuscript lacks a comparison verdict for {package.counted(facts['statements_uncompared'], 'numbered statement')}."
               if facts.get('statements_uncompared') else '')
            + (f" The removal check cleared {package.counted(count('removed'), 'finding')} because it found no "
               'match for the quoted material in the running text. Several findings can concern one passage.'
               if count('removed') else '')
            + (f" The closing pass restated {package.counted(count('restated'), 'statement')} to address reported "
               'differences.' if count('restated') else ''),
            '- Check citations in the manuscript itself. The correspondence file identifies planned citations and '
            'proposed specializations. It cannot tell you whether each application appears or is justified.',
            '', '### Timeline, archive and package files', '',
            '- Each timeline entry points to a file in the archive. A separate reader was assigned to compare entries '
            'with their records. The archive matches the SHA-256 in its manifest.',
            '- The final check resolved the relative file targets it detected in Markdown and HTML. It skipped '
            'external URLs and did not verify anchors. The frozen library and records matched their hashes. '
            'The file list and hashes in `MANIFEST.sha256` matched the package, and the checked text files used LF.',
            '- The scan found no home-directory path matching the local account name or home folder name. See '
            '`knowledge/MANIFEST.md` for limits on compressed content. The run also checked selected documents '
            'for the path to the work folder and for drive paths with forward slashes. It checked drive paths '
            'with backslashes only in '
            '`MANIFEST.sha256`, `lean/lean-toolchain` and `lean/lakefile.toml`.', '',
            '## What was not verified', '',
            "- The program checked only the format of the classification codes. Check the codes against the registry’s lists.",
            "- The registry's verifier and Lean's comparator were not run on the package.",
            '- The program did not independently replay the frozen proofs. Before sharing the package, inspect all '
            'Lean sources for settings or custom code that could bypass kernel checking. A build and axiom list '
            'alone cannot exclude that possibility.',
            '- Human review is reported from the configuration. The run did not verify it independently.',
            '- Source access warnings cover record headers and proposed specializations. They identify works by '
            'bibliography key. The program omits a key from the warning if any retained source check reports '
            'access to the full text. That does not tell you which passages were checked. See the literature '
            'sections of the records for the available evidence.',
            *(['- For the final records, the retained source checks do not show full access to '
               + ', '.join(partly) + '. See `decisions.md` for the affected records '
               'and the final paper for actual uses.']
              if partly else []),
            *(['- For proposed specializations, the retained source checks do not show full access to '
               + ', '.join(theorems) + '. See `decisions.md` for the results '
               'and check the final paper for actual uses.']
              if theorems else []),
            *[f"- In the paper, {entry['number']} was restated to match `{entry['element']}`, but the "
              'restated text was not compared with the declaration.'
              if entry['kind'] == 'restated' and entry['verdict'] == 'not compared' else
              f"- In the paper, {entry['number']} still differs from the declaration `{entry['element']}` that it states: "
              + collapsed(entry.get('difference_after') or entry['difference']) for entry in differing],
            *([f"- The comparison of the running text after typesetting repairs reported "
               f"{package.counted(count('uncovered'), 'finding')} about unsupported claims or attributions. "
               'The closing pass leaves these findings unresolved. See `decisions.md` for details.']
              if count('uncovered') else []),
            *([f"- The typeset paper has {package.counted(count('wide'), 'line')} wider than the text block; "
               '`decisions.md` names each.']
              if count('wide') else []),
            *(['- A safeguard stopped every attempt at the following checks. The README lists these skips. '
               'Only notices still on record appear here. A later check can clear an earlier notice. See '
               '`paper/correspondence.json` for current notices about the final paper.',
               *['  - ' + what + '.' for what in unmade]] if unmade else []), '',
            *(['## Visitor findings outside the two editable passages', '',
               'A visitor read a copy without the research archive or the final checksum list. These findings were '
               'not matched to either README passage the writer could revise. Check each against the final files. '
               'For a program defect, fix the program before the next run. A manual edit invalidates the file’s '
               'entry in `MANIFEST.sha256`. Changes under `lean/` or `records/` also change the material covered '
               'by the build or comparison checks.', '', *package.finding_lines(uncorrected), '']
              if uncorrected else []),
            *(['## Possible references to the local account', '',
               f'The packaging command ran under the account `{names[0]}`'
               + (f' with home folder `{names[1]}`' if names[1:] else '')
               + f'. The scan found no matching home-directory path. The files below contain {which} '
               'as a word on its own. Check each occurrence before sharing the package. It may identify you, '
               'or it may simply name a declaration or folder. A manual change invalidates the corresponding '
               'entry in `MANIFEST.sha256`.', '',
               *['- ' + place for place in words], ''] if words else []),
            '## What to check before submitting to the registry', '',
            'Prepare any submission in a separate repository. Editing a file in this package invalidates its '
            'entry in `MANIFEST.sha256` and can invalidate the checks reported here.', '',
            *['- ' + item for item in fill], '']))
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
                'The package is complete. Cleanup could not remove `state.json`, so the program left the other '
                'temporary files in place. Resolve the error below. Start the same command again with the same arguments '
                'to retry cleanup.'
                if state_left else
                'The package is complete. Cleanup left the files below. Preserve any evidence you need and check '
                'the reported errors before removing temporary files.', '', *left, '']))

    def stopped(self, halt):
        """report.md of a run that stops: the step, what the check found, and what the user does.

        `halt.step` is None where every step had passed and the end of the run could not be made (end)."""
        todo = halt.todo or ('Check the reported failure against `log.json` and the files for that step. '
                             'Resolve any identified problem with the environment before restarting. If a saved '
                             'product changed, restore the version that passed its step and whose hash is recorded in '
                             '`state.json`. Do not edit session outputs by hand.')
        where = (f'at the step `{halt.step}`' if halt.step
                 else 'at its end, after every step had passed')
        write_text(self.work / 'report.md', '\n'.join([
            f'# Report of the run: {self.name}', '',
            f'The run stopped {where}.', '',
            '## What the check found', '', halt.message.strip(), '',
            '## What to do', '', todo, '',
            'The same command with the same arguments continues at '
            + (f'the step `{halt.step}`' if halt.step else 'the final placement and reporting stage') + '. The program reuses completed steps. '
            'Work on the archive and timeline can proceed in parallel with work on the proof, so more '
            'than one step can fail. '
            'This report describes one failure. Check `log.json` for others.', '',
            'Completed steps: ' + ', '.join(f'`{sid}`' for sid in self.state['steps']) + '.', '']))

    def end(self):
        """The end of the run (finish); returns the exit code.

        What keeps the end from being made, such as a file or a folder that another program holds, stops
        the run as a failed exit check stops it: report.md says what it was, and the same command enters
        the end again."""
        try:
            self.finish()
        except OSError as error:
            self.stopped(Halt(None, f'Could not finish placing the package and writing the reports: {error}'))
            return 2
        return 0

    # -- the order --------------------------------------------------------------------------------------

    def run(self):
        """The whole command; returns the exit code. It holds the work folder for itself while it runs (alone)."""
        if not NAME.fullmatch(self.name):
            raise Refusal(f'Invalid package name {self.name!r}. Use lowercase letters, digits and hyphens. '
                          'Start with a letter or digit.')
        instance = self.instance
        if instance.is_relative_to(self.work.resolve()):
            raise Refusal(f'The work folder {self.work} contains the research instance {instance}. '
                          'Choose another package name so that clearing the work folder cannot delete the research.')
        if not ((instance / 'instance.json').is_file() and (instance / 'canon').is_dir() and (instance / '.git').exists()):
            raise Refusal(f'{instance} is not an instance of this runtime with a Git repository of its own')
        try:
            require_current_instance(instance)
        except (OSError, ValueError) as error:
            raise Refusal(str(error))
        try:
            with alone(self.work):
                return self.stages()
        except Held as held:
            raise Refusal(str(held))

    def stages(self):
        """The stages in their order; returns the exit code."""
        self.start()
        self.load()
        if '6-check' in self.state['steps']:
            # Placement may have stopped on either side of the rename.
            folder = self.package if self.package.exists() else self.solved
            manifest = folder / 'MANIFEST.sha256'
            try:
                if (not manifest.is_file()
                        or package.sha256_file(manifest) != self.recorded('package/MANIFEST.sha256')
                        or manifest.read_bytes() != package.manifest_text(folder).encode('utf-8')):
                    raise Changed(f'{folder} is missing or differs from the package that passed the final check.')
                for relative in REPORT_INPUTS:
                    path = self.path(relative)
                    if not path.exists() or package.product_hash(path) != self.recorded(relative):
                        raise Changed(f'The saved product {relative} is missing or has changed since its check.')
            except (OSError, Changed) as error:
                self.stopped(Halt(None, str(error)))
                return 2
            return self.end()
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
                          [folded + 'lean', folded + 'index.json', folded + 'foldback.json'], self.foldback)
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
            self.step('6-check', [*REPORT_INPUTS, 'package/lean', 'package/records', 'package/knowledge', 'package/history',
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
    parser.add_argument('instance', type=Path, help='path to the instance with root state formal_proved at the selected Git commit')
    parser.add_argument('--name', required=True, help='package name matching [a-z0-9][a-z0-9-]*')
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
