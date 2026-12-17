"""Prepare, describe and check the files of a do-math publication package.

`finalize.py` schedules the stages and launches the sessions. The helpers here
prepare their inputs, check their submissions and assemble the package.
"""
import bz2
import gzip
import hashlib
import io
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import time
import tomllib
import unicodedata
from urllib.parse import unquote
import zlib

import canon
from canon import (BIB_ENTRY, CanonError, declaration_text, header_scan, library_modules, module_file,
                   name_path, parse_record, path_name, sha256_text, tree_hash)
from command_sessions import read_file as read_text
from launch import toml
from runtime_support import git, git_environment, popen_options, read_json, write_text as write_file

MAX_LINES = 10_000       # physical lines of a Lean file, the registry's rule
CHALLENGE_LINES = 1_000   # the registry's limits on Challenge.lean
CHALLENGE_BYTES = 100 * 1024
CHALLENGE_IMPORTS = ('Init', 'Lean', 'Std', 'Mathlib')
COMPARATOR_REQUIRED = ('challenge_module', 'solution_module', 'theorem_names', 'permitted_axioms')
COMPARATOR_OPTIONAL = ('definition_names', 'enable_nanoda')
PERMITTED_AXIOMS = ['propext', 'Quot.sound', 'Classical.choice']
RELATIONSHIPS = ('formalizes', 'adapts', 'independently-proves', 'background', 'other')
RELATED = ('builds-on', 'adapts', 'independent', 'supersedes', 'other')  # this library and an earlier formalisation
ARXIV = re.compile(r'[a-z][a-z-]*(\.[A-Za-z][A-Za-z-]*)?')
MSC = re.compile(r'\d\d[A-Z-]([0-9]{2}|[xX]{2})')
ACCOUNT = '<account>'
WRITER_BATCH = 40   # records one writer or comparer takes
HISTORY_BATCH = 12  # events one history writer takes
MODIFIERS = ('private', 'protected', 'public', 'noncomputable', 'unsafe', 'partial', 'nonrec', 'meta', 'scoped', 'local')
ATTRIBUTE_COMMAND = re.compile(r'^\s*attribute\s*\[[^\]]*\]\s+([^\n]*)$', re.M)
BACKTICKED = re.compile(r'`([^`\n]+)`')
DRIVE_PATH = re.compile(r'(?<![A-Za-z])[A-Za-z]:[\\/](?![\\/])')
# In Markdown, TeX and BibTeX a backslash after a colon begins a command of a formula, as in $f:\mathbb{N}\to X$,
# and a doc comment of a Lean file can hold such a formula: Challenge.lean holds the modules of the first commit.
# In JSON, and in the YAML that yaml_text writes with JSON's strings, it begins an escape: a text with a line that
# ends in "case A:" stands there as `A:\n`, and the backslash of a path stands there twice. So a drive path is
# looked for in these files in its form with a slash, which is the form a session is given paths in.
DRIVE_PATH_IN_MARKUP = re.compile(r'(?<![A-Za-z])[A-Za-z]:/(?!/)')
MARKDOWN_LINK = re.compile(r'\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HTML_LINK = re.compile(r'(?:href|src)\s*=\s*"([^"]*)"')
# A record has its formulas between dollar signs and its names of elements between backticks, and Markdown reads
# no link there: the coefficient $[X^n](fg)$ of a product is a bracket before a parenthesis and no link.
FORMULA_OR_CODE = re.compile(r'\$\$.*?\$\$|\$[^$\n]+\$|`[^`\n]+`', re.S)
# Lean prints the name between apostrophes, and a name can hold one itself, as `step'` does: the apostrophe that
# closes the name is the one that a space follows.
AXIOM_LINE = re.compile(r"'((?:[^'\n]|'(?=[^ \n]))+)' (?:depends on axioms: \[(.*?)\]|does not depend on any axioms)", re.S)


def write_text(path, content):
    """Write a complete UTF-8 file, with its folder, by writing beside it and replacing it.

    Every line of the file ends with a line feed alone: a text that came with Windows line endings,
    from a file or from a value of a session's JSON, is written without their carriage returns.
    The file is written and put in place by the runtime's writer (runtime_support.write_text)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_file(path, content.replace('\r\n', '\n'))


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def sha256_file(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def product_hash(path):
    """The identity of a product: the SHA-256 of a file, `canon.tree_hash` of a folder."""
    path = Path(path)
    return tree_hash(path) if path.is_dir() else sha256_file(path)


def files_under(root):
    """The files of a folder by their relative /-separated path."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): path for path in sorted(root.rglob('*')) if path.is_file()} \
        if root.is_dir() else {}


def counted(count, noun, plural=None):
    """A count with its noun in the number the count asks for: `1 file`, `3 files`; `1 entry`, `2 entries`."""
    return f'{count} {noun if count == 1 else plural or noun + "s"}'


# ----------------------------------------------------------------------------- the research as Git has it

def head_commit(repository):
    return git(repository, 'rev-parse', 'HEAD')


def commit_time(repository, commit):
    return int(git(repository, 'show', '-s', '--format=%ct', commit))


def git_members(repository, commit, paths):
    """The regular files of a commit under the given paths, as (path, bytes), from `git archive`.

    The files come as Git stores them: `core.autocrlf` is off for the command, so no line ending is
    converted on the way out."""
    environment = git_environment()
    process = subprocess.Popen(['git', '-C', str(repository), '-c', 'core.autocrlf=false', 'archive', '--format=tar',
                                commit, '--', *paths], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment,
                               **popen_options())
    try:
        with tarfile.open(fileobj=process.stdout, mode='r|') as stream:
            for member in stream:
                if member.isreg():
                    yield member.name, stream.extractfile(member).read()
    except tarfile.ReadError as error:
        raise CanonError(f'Could not read the Git archive for {commit}: {error}') from error
    finally:
        process.stdout.read()  # the padding after the last member: Git fails when its output is closed before the end
        process.stdout.close()
        message = process.stderr.read().decode('utf-8', errors='replace').strip()
        process.stderr.close()
        if process.wait():
            raise CanonError('Git: ' + message)


def is_text_file(data):
    """Whether the bytes of a file are a text: UTF-8, and no NUL byte among them."""
    if b'\0' in data:
        return False
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        return False
    return True


def export_commit(repository, commit, paths, target, strip=''):
    """Write the files of a commit under the given paths into a folder; `strip` is a path prefix to leave out.

    A text file (is_text_file) is written with line feeds alone, whatever line endings Git holds it with. `init`
    copies the operator's files into an instance as they are, so where Git converts nothing the first commit
    holds a definition module or a record with Windows line endings. The run writes every file with line feeds
    alone (write_text), compares each definition module with what this function wrote of the first commit, byte
    for byte (definition_problems), and passes no text file of the package with another line ending
    (standalone_problems). So it reads the research as it writes it."""
    target = Path(target)
    for name, data in git_members(repository, commit, paths):
        relative = name[len(strip):] if strip and name.startswith(strip) else name
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.replace(b'\r\n', b'\n') if is_text_file(data) else data)


def reduced_settings(settings):
    """The instance's settings with the Lean block reduced to what names the Lean environment.

    The operating values of an instance (budgets, the free memory it insists on) would stop this
    run or slow it, so they take their defaults here; the cache key of a module depends on none of them."""
    kept = ('command', 'version_command', 'cwd', 'env', 'cache_epoch', 'allowed_axioms')
    return {**settings, 'lean': {key: settings['lean'][key] for key in kept if key in settings['lean']}}


# ----------------------------------------------------------------------------- modules

def local_imports(lean_root, library):
    """For each module of the library, the modules of the library it imports directly."""
    modules = dict(library_modules(lean_root, library))
    return {name: [i for i in header_scan(read_text(path).split('\n'))[2] if i in modules]
            for name, path in modules.items()}


def import_closure(imports, modules):
    """The named modules and everything they import, directly or through one another."""
    reached, pending = set(), list(modules)
    while pending:
        module = pending.pop()
        if module not in reached and module in imports:
            reached.add(module)
            pending += imports[module]
    return reached


def import_order(imports, modules):
    """The named modules so that each comes after the modules it imports; ties by name."""
    ordered, seen = [], set()

    def visit(module):
        if module in seen:
            return
        seen.add(module)
        for imported in sorted(imports.get(module, ())):
            if imported in modules:
                visit(imported)
        ordered.append(module)

    for module in sorted(modules):
        visit(module)
    return ordered


def definition_modules(first_lean, library, root_module):
    """The modules the root's module imported in the first commit, directly or through one another, in import order.

    The lock that keeps a publication from changing these modules finds them in the first commit through Git
    (canon.definition_modules), so the two rules change together."""
    imports = local_imports(first_lean, library)
    if root_module not in imports:
        raise CanonError(f'the first commit has no module {root_module}')
    return import_order(imports, import_closure(imports, imports[root_module]))


# ----------------------------------------------------------------------------- step 1: the take

def carries_attribute(text):
    """Whether a declaration's source carries an attribute or is an instance.

    Lean uses such a declaration without naming it in a proof term: a `simp` lemma, an instance, an
    `ext` lemma. The text is the declaration as its span gives it, doc comment and modifiers included."""
    rest = text.lstrip()
    if rest.startswith('/--'):
        rest = rest[rest.find('-/') + 2:].lstrip()
    if rest.startswith('@['):
        return True
    for found in re.finditer(r"[A-Za-z_][A-Za-z_0-9']*", rest):
        if found[0] not in MODIFIERS:
            return found[0] == 'instance'
    return False


def attribute_named(texts):
    """The names that an `attribute [...] names` command gives an attribute to, as they are written."""
    names = set()
    for text in texts:
        for found in ATTRIBUTE_COMMAND.findall(text):
            for word in found.split():
                if word == 'in':
                    break
                names.add(word)
    return names


IN_PREFIX = re.compile(r'\s*[A-Za-z_].*\bin\s*')  # a command that ends with `in`, as `open Classical in` does


def without_elements(text, spans):
    """A source text less the declarations at the given spans, each removed as a whole.

    The lines directly above a declaration that end with `in`, such as `open Classical in` or
    `set_option maxHeartbeats 400000 in`, are commands that apply to that declaration alone, and Lean
    gives the declaration a span that begins below them. They are removed with it: left behind, they
    would apply to whatever follows. A line that the removal leaves empty goes with it, and where two
    blank lines then meet one of them goes, so that the file reads as it would had the declaration
    never stood there."""
    lines = text.split('\n')
    for first, start, last, end in sorted((list(span) for span in spans), reverse=True):
        while first > 1 and not lines[first - 1][:start].strip() and IN_PREFIX.fullmatch(lines[first - 2]):
            first, start = first - 1, 0
        merged = lines[first - 1][:start] + lines[last - 1][end:]
        lines[first - 1:last] = [merged] if merged.strip() else []
        at = first - 1
        if not merged.strip() and 0 < at < len(lines) and not lines[at - 1].strip() and not lines[at].strip():
            del lines[at]
    return '\n'.join(lines)


def take(index, lean_root, library, root, definitions, allowed):
    """What step 1 keeps of a library and what it removes; nothing is written.

    Kept are the elements reached from the root through `uses` and `statement_uses`, every element of
    a definition module, every element that carries an attribute or is an instance, and what any of
    these reach. A declaration that is no element stays in its file, so the elements such a
    declaration names are kept as well (the index holds them under `hidden`). Every other element is
    removed as a whole: its span, and the lines above it that end with `in` (without_elements).

    `allowed` are the axioms the instance allows. An element outside the definition modules to which
    the index counts an open proof or an axiom beyond those (canon.beyond_allowed) is not kept for its
    attribute or because a declaration that is no element names it. Where Lean itself reports an axiom
    beyond those for it, it is not kept at all, and nothing is kept for being reached through it: that
    is a theorem that is not proved from them, and a definition that uses such a theorem or such an
    axiom. The index can list one under an element that is proved, since it counts the use of a
    declaration that is no element and is declared under an element's name as a use of that element
    (canon.update_index); the term of the proved element does not use it, or Lean would report the
    axiom for that element too. A finished research holds such theorems
    beside the proof of its root, and the frozen library has to be proved throughout, which it would
    not be with a definition that kept its theorem in; for what the term of the root uses, Lean reports
    no such axiom, since it reports none for the root. When a file then no longer compiles, the build
    of step 1 says so, and the restore session deletes the declaration that named the element
    (restored_files). A declaration that is no element stays in its file even where its proof is open or
    where it is declared under the name of a removed element; the restore session deletes those with an
    open proof (open_under, finalize.Run.take). A module stays when it holds a
    kept element, is a definition module or the root's module, or is imported by a module that stays;
    every other module is deleted.

    Returns `kept` and `removed` (names), `spans` (for each removed element of a file that stays its
    file, its span and, under `proved`, whether it is proved from the allowed axioms), `held` (for each
    kept element its file and span), `modules` and `deleted` (module names), and `files`: the text of
    every file that stays."""
    lean_root = Path(lean_root)
    entries = index['entries']
    if root not in entries:
        raise CanonError(f'the root {root} is not in the index')
    modules = dict(library_modules(lean_root, library))
    texts = {module_file(name): read_text(path) for name, path in modules.items()}
    named = attribute_named(texts.values())
    seeds = {root}
    open_ = {name for name, entry in entries.items()
             if entry['module'] not in definitions and canon.beyond_allowed(entry, allowed)}
    # Those of them for which Lean itself reports an axiom beyond the allowed ones.
    unproved = {name for name in open_ if set(entries[name]['axioms']) - set(allowed)}
    for name, entry in entries.items():
        if entry['file'] not in texts:
            raise CanonError(f"the index names {entry['file']} for {name}, and the library has no such file")
        source = declaration_text(texts[entry['file']], entry['span'])
        if sha256_text(source) != entry['source_sha']:
            raise CanonError(f'the source of {name} is not the text the index was extracted from')
        if name not in open_ and (
                entry['module'] in definitions or carries_attribute(source) or name in named
                or any(name.endswith('.' + word) for word in named)):
            seeds.add(name)
    imports = local_imports(lean_root, library)
    hidden = index['hidden']
    kept, staying = set(), set()
    while True:
        extend_dependencies(index, seeds, kept, unproved)
        holders = {entries[name]['module'] for name in kept} | set(definitions) | {entries[root]['module']}
        staying = import_closure(imports, holders)
        # What a declaration that is no element names stays with it.
        more = {used for item in hidden.values() if item['module'] in staying for used in item['uses']
                if used in entries} - kept - open_
        if not more:
            break
        seeds |= more
    removed = sorted(set(entries) - kept)
    place = lambda name: {'declaration': name, 'file': entries[name]['file'], 'span': entries[name]['span']}
    spans = [{**place(name), 'proved': name not in open_} for name in removed if entries[name]['module'] in staying]
    files = {}
    for module in sorted(staying):
        relative = module_file(module)
        cut = [item['span'] for item in spans if item['file'] == relative]
        files[relative] = without_elements(texts[relative], cut) if cut else texts[relative]
    return {'kept': sorted(kept), 'removed': removed, 'spans': spans, 'held': [place(name) for name in sorted(kept)],
            'modules': sorted(staying), 'deleted': sorted(set(modules) - staying), 'files': files}


def restored_files(spans, held, before, returned):
    """What a restore session put back and what it deleted, and the problems of its output.

    `spans` are the removed elements of the files that stay, each with whether it is proved from the
    allowed axioms, `held` the kept elements, `before` the text of each file before the take, and
    `returned` the files the session wrote, by path under `lean/`. A removed element counts as put
    back when its whole source stands in the returned file. A theorem that is not proved may not come
    back, since the frozen library has to be proved throughout. A declaration that is no element and
    names such a theorem cannot stay then, and the session deletes it, because the index does not
    record where a declaration that is no element stands. So a returned file is the file before the
    take less the elements that stay removed and less further lines: apart from blank lines and
    trailing spaces, no line is added and none is altered. Where no further line went, the file the
    script writes is its own. Where lines went, the source of every kept element has to stand whole in
    the returned file, and that file is written. No program can tell whether the deleted lines are
    exactly such declarations; they are returned so that the run records them.
    Returns (names put back, files to write, the deleted lines of each file that lost some, problems)."""
    squeezed = lambda text: [line.rstrip() for line in text.replace('\r\n', '\n').split('\n') if line.strip()]
    back, files, deleted, problems = [], {}, {}, []
    for relative, text in returned.items():
        if relative not in before:
            problems.append(f'lean/{relative} is missing from the reduced library. Restore each declaration in its original file.')
            continue
        text = text.replace('\r\n', '\n')
        source = lambda item: declaration_text(before[relative], item['span']).strip()
        here = [item for item in spans if item['file'] == relative]
        again = [item for item in here if source(item) in text]
        unproved = [item['declaration'] for item in again if not item['proved']]
        if unproved:
            problems.append(f'lean/{relative} puts back ' + ', '.join(unproved) + '. These entries have '
                            '"proved" set to false in removed.json. Leave them out. Remove only the nonpublic '
                            'declarations or commands that cannot stand without them. Preserve public declarations.')
            continue
        expected = without_elements(before[relative], [item['span'] for item in here if item not in again])
        got, at, gone = squeezed(text), 0, []
        for line in squeezed(expected):
            if at < len(got) and got[at] == line:
                at += 1
            else:
                gone.append(line)
        if at < len(got):
            problems.append(f'lean/{relative} contains edits beyond the permitted restorations and deletions. '
                            'Copy each restored block exactly from before/ at its original '
                            'position. Delete only permitted remnants, by whole lines.')
            continue
        altered = [item['declaration'] for item in held if item['file'] == relative and source(item) not in text] \
            if gone else []
        if altered:
            problems.append(f'lean/{relative} must preserve these public declarations exactly: ' + ', '.join(altered)
                            + '. Restore their entire text and check the limits on deleting private helpers.')
            continue
        back += [item['declaration'] for item in again]
        files[relative] = text if gone else expected
        if gone:
            deleted[relative] = gone
    return sorted(back), files, deleted, problems


def open_under(index, names, allowed):
    """The elements of `names` whose proof the index calls open although Lean reports no axiom beyond `allowed` for them.

    An unused generated auxiliary can contain a hole while its owner has no
    axiom dependency. Independently written private helpers have their own
    entries in the hidden table and are checked separately by proof_problems."""
    entries = index['entries']
    return sorted(name for name in names if entries[name]['lean_proof'] == 'sorry'
                  and not set(entries[name]['axioms']) - set(allowed))


# ----------------------------------------------------------------------------- the checks of a library

def module_problems(relative, text):
    problems = []
    lines = text.split('\n')
    if not header_scan(lines)[1]:
        problems.append(f'{relative} does not begin with `module`')
    count = len(lines) - (1 if lines and lines[-1] == '' else 0)
    if count > MAX_LINES:
        problems.append(f'{relative} has {count} lines. The limit is {MAX_LINES} lines per Lean file.')
    return problems


def lean_form_problems(lean_root, lean_only=True):
    """Every `.lean` file begins with `module` after its comments and has at most 10,000 physical lines.

    A module root holds .lean files only, so any other file there is a problem. Without `lean_only` the
    folder is a Lake project, which holds other files too: they are passed over."""
    problems = []
    for relative, path in files_under(lean_root).items():
        if not relative.endswith('.lean'):
            if lean_only:
                problems.append(f'{relative} is not a Lean file. Include only .lean files in the module root.')
            continue
        problems.extend(module_problems(relative, read_text(path)))
    return problems


def definition_problems(lean_root, first_lean, definitions):
    """Each definition module has the bytes it has in the first commit."""
    problems = []
    for module in definitions:
        now, first = Path(lean_root) / module_file(module), Path(first_lean) / module_file(module)
        if not now.is_file():
            problems.append(f'the definition module {module} is missing')
        elif sha256_file(now) != sha256_file(first):
            problems.append(f'the definition module {module} is not the file it was when the root was posed')
    return problems


def read_records(records_root):
    """The records under a folder by the name path of their file, each parsed or as the error it gives."""
    found = {}
    for relative, path in files_under(records_root).items():
        if relative.endswith('.md'):
            try:
                found[relative[:-3]] = parse_record(path.read_text(encoding='utf-8-sig'), 'records/' + relative)
            except CanonError as error:
                found[relative[:-3]] = error
    return found


def proof_problems(index, allowed, modules=None):
    """Every theorem has a complete proof from the allowed axioms, and no declaration that is no element has an
    open proof.

    With `modules`, the check is of the declarations of those modules alone. The start of a run makes it of the
    definition modules (finalize.Run.start): no step changes them, so a proof that is open in one of them is
    open in the library of every later step."""
    within = lambda item: modules is None or item['module'] in modules
    problems = []
    for name, item in sorted(index['entries'].items()):
        if item['kind'] == 'theorem' and within(item):
            foreign = canon.beyond_allowed(item, allowed)
            if foreign:
                problems.append(f'{name} is not proved from the allowed axioms: ' + ', '.join(foreign))
    # A declaration that is no element, such as a private lemma, stays in its file through every step. Where no
    # element uses it, no element's list of axioms shows that its proof is open, so the index is asked for it.
    opened = {item['user'] for item in index['hidden'].values() if item['sorry'] and within(item)}
    return problems + [f'{name} has an unfinished proof (`sorry`). It has no separate record.'
                       for name in sorted(opened)]


TERM_HASH = ('For `match_hash`, Lean numbers universe parameters in declaration order and pairs their count '
             'with the statement’s 32-bit term hash. The hash ignores binder names and whether arguments are implicit.')


def posed_hash_problem(root, entry, statement_hash, posed_match=None):
    """What a check says of a root whose statement hash is not the one the instance recorded when the root was posed.

    A generated binder name alone can change the statement hash. When both indexes have
    `match_hash`, compare it with the research value (`posed_match`) for context."""
    match = ''
    if posed_match and entry.get('match_hash'):
        match = (f' {TERM_HASH} The root’s `match_hash` '
                 + ('agrees with' if entry['match_hash'] == posed_match else 'differs from')
                 + ' the one in the research index.')
    return (f"the statement hash of the root {root} is {entry['statement_hash']}. The package must prove the "
            f'root as posed, with the recorded `statement_hash` {statement_hash}. This hash covers Lean’s '
            f'internal type string, including binder names, and the universe parameter count.{match}')


def index_problems(index, root, statement_hash, allowed, records=None, posed_match=None):
    """The checks of a library that read its index.

    The root is a theorem with the statement hash the instance fixed (posed_hash_problem); every theorem
    has a complete proof from the allowed axioms, and no declaration that is no element has an open proof
    (proof_problems); and `canon.check_applied` reports nothing, which includes that no two names differ
    only in case. With `records` (by name path) the records are due: every element has one, every record
    has an element, and what a record claims to prove or refute Lean confirmed. Without, the same
    check runs with an empty record for every element, so that it reports what does not concern records."""
    entries = index['entries']
    problems = []
    entry = entries.get(root)
    if entry is None or entry['kind'] != 'theorem':
        problems.append(f'the root {root} is not a theorem of the library')
    elif entry['statement_hash'] != statement_hash:
        problems.append(posed_hash_problem(root, entry, statement_hash, posed_match))
    problems += proof_problems(index, allowed)
    if records is None:
        given = {name_path(name): {'meta': {}, 'sections': {}} for name in entries}
    else:
        problems += [str(record) for record in records.values() if isinstance(record, CanonError)]
        given = {path: record for path, record in records.items() if not isinstance(record, CanonError)}
    problems += canon.check_applied(canon.empty_index(), index, {'replace': [], 'retire': []}, given,
                                    lambda name: False, allowed)['errors']
    return problems


# ----------------------------------------------------------------------------- views

def make_view(view, lean_root, records_root, bibliography, index, source, settings, account):
    """A folder that `knowledge.replay`, `depmap.py` and `paper.py` read as an instance: a library and no history.

    `source` is the research at the pinned commit, from which the root in words and `instance.json`
    come; `account` is the account of the chosen proof, which stands as the understanding of the root
    question in place of the research's own."""
    import knowledge
    view, source = Path(view), Path(source)
    (view / 'canon' / 'questions').mkdir(parents=True)
    shutil.copytree(lean_root, view / 'canon' / 'lean')
    shutil.copytree(records_root, view / 'canon' / 'records')
    shutil.copyfile(bibliography, view / 'canon' / 'bibliography.bib')
    write_json(view / 'canon' / 'index.json', index)
    shutil.copyfile(source / 'root.md', view / 'root.md')
    write_json(view / 'instance.json', read_json(source / 'instance.json'))
    write_json(view / 'settings.json', settings)
    write_text(view / 'canon' / 'questions' / 'q0.md', account.strip() + '\n')
    write_json(view / 'canon' / 'records.json', knowledge.record_summary(view, index))
    return view


# ----------------------------------------------------------------------------- records

def declaration_changed(old, current):
    """An edit outside the declaration can change how Lean interprets its statement."""
    return (old is None or current is None or old['source_sha'] != current['source_sha']
            or old.get('statement_hash') != current.get('statement_hash'))


def record_todo(index, base, records_root):
    """The elements whose record is to be written, in the form of `todo.json`.

    Those without a record, those absent from the base index, those whose source, elaborated statement,
    dependencies or proof completeness changed, and those whose record names a declaration that disappeared:
    between backticks, by its full name or by its name without the library's first component, or
    after `proves:` or `refutes:`, as the declaration it claims to prove or to refute. The check of
    the records refuses a claim about a declaration that is gone, so the record that makes it is due.
    So is a record whose claim under `proves` or `refutes` Lean did not confirm when `index` was
    extracted, as after a rename of the declaration it names: the check requires every such claim to
    be confirmed, and only a session changes a record."""
    records_root = Path(records_root)
    confirmed = index['pairs']

    def unconfirmed(name, text):
        try:
            meta = parse_record(text, name)['meta']
        except CanonError:
            return False  # the check of the records reports a record that does not parse
        return any(meta.get(key) and not confirmed.get(f'{kind}|{name}|{meta[key]}')
                   for key, kind in (('proves', 'same'), ('refutes', 'negation')))

    gone = set(base['entries']) - set(index['entries'])
    short = lambda name: name.split('.', 1)[1] if '.' in name else name
    standing = {short(name) for name in index['entries']}
    names = gone | {short(name) for name in gone if short(name) not in standing}
    todo = []
    for name, entry in sorted(index['entries'].items()):
        relative = 'records/' + name_path(name) + '.md'
        path = records_root / (name_path(name) + '.md')
        old = base['entries'].get(name)
        if not path.is_file():
            why = 'new'
        elif declaration_changed(old, entry) or any(
                old.get(field) != entry.get(field) for field in ('uses', 'statement_uses', 'library', 'lean_proof')):
            why = 'changed'
        elif (set(BACKTICKED.findall(text := read_text(path)))
              | set(re.findall(r'^(?:proves|refutes):[ \t]*(\S+)[ \t]*$', text, re.M))) & names:
            why = 'names a declaration that is gone'
        elif unconfirmed(name, text):
            why = 'claims what Lean did not confirm'
        else:
            continue
        todo.append({'declaration': name, 'file': entry['file'], 'why': why, 'record': relative if path.is_file() else None})
    return todo


def batches(items, size, key=lambda item: ''):
    """Items in groups of at most `size`, each group from one key (a folder of modules); with their numbers."""
    groups = {}
    for item in items:
        groups.setdefault(key(item), []).append(item)
    found = []
    for name in sorted(groups):
        for start in range(0, len(groups[name]), size):
            found.append(groups[name][start:start + size])
    return [(f'{number:02d}', group) for number, group in enumerate(found, 1)]


def with_new_names(text, renames):
    """A text in which every renamed declaration that stands between backticks has its new name."""
    return BACKTICKED.sub(lambda match: '`' + renames.get(match[1], match[1]) + '`', text)


def renamed_records(records, renames, removed):
    """The records of `read_records` under a table of renamed declarations and a list of removed ones.

    Each record stands under the new name of its declaration, a renamed declaration that its header names
    after `proves` or `refutes` has its new name there, and the record of a removed declaration is left
    out, as `follow_renames` leaves the files. A library in which declarations were renamed is asked
    with these whether Lean confirms what the records claim (canon.required_pairs): asked under the old
    names, it has no such declarations, and no claim about a renamed one would be confirmed."""
    found = {}
    for path, record in records.items():
        name = path_name(path)
        if name in removed:
            continue
        if not isinstance(record, CanonError):
            record = {**record, 'meta': {key: renames.get(value, value) if key in ('proves', 'refutes') else value
                                         for key, value in record['meta'].items()}}
        found[name_path(renames.get(name, name))] = record
    return found


def follow_renames(records_root, renames, removed):
    """Bring the records to a table of renamed declarations and a list of removed ones.

    A record goes to the path of its declaration's new name. Inside every record, a renamed name that
    stands between backticks or after `proves:` or `refutes:` is replaced by the new one. The record of
    a removed declaration is deleted."""
    records_root = Path(records_root)
    for name in removed:
        (records_root / (name_path(name) + '.md')).unlink(missing_ok=True)
    moved = {}
    for old, new in renames.items():
        path = records_root / (name_path(old) + '.md')
        if path.is_file():
            moved[new] = read_text(path)
            path.unlink()
    for new, text in moved.items():
        write_text(records_root / (name_path(new) + '.md'), text)
    if renames:
        header = lambda match: match[1] + renames.get(match[2], match[2])
        for path in files_under(records_root).values():
            text = read_text(path)
            changed = re.sub(r'^((?:proves|refutes):[ \t]*)(\S+)[ \t]*$', header, with_new_names(text, renames),
                             flags=re.M)
            if changed != text:
                write_text(path, changed)
    for folder in sorted((p for p in records_root.rglob('*') if p.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()


def drop_orphans(records_root, index):
    """Delete the records whose declaration the library no longer has; returns their names."""
    paths = {name_path(name) for name in index['entries']}
    gone = []
    for relative, path in files_under(records_root).items():
        if relative.endswith('.md') and relative[:-3] not in paths:
            path.unlink()
            gone.append(path_name(relative[:-3]))
    return gone


CITATION = re.compile(r'\[([A-Za-z0-9][A-Za-z0-9_.+:-]*)(?:\s*,[^\]\n]*)?\]')


def citations(text, keys):
    """The citations in a record's text, as written, each with its key: `[key]` or `[key, place]` for a key of `keys`.

    The records cite a work by its key in the bibliography between square brackets, alone or followed
    by a comma and the place in the work. The keys tell such a citation from other text in brackets."""
    return [(match[1], match[0]) for match in CITATION.finditer(text) if match[1] in keys]


def cited_in(texts, keys):
    """For every bibliography key that a record cites, the records that cite it; `texts` maps a declaration to its record.

    A record cites a work in two ways: its header names the key as the source of the result, and its
    text has a citation of the key (citations), where `keys` are the keys of the bibliography. Each
    record is given with its path, its text, whether its header names the key ("header") and its
    citations of the key as they are written ("citations")."""
    found = {}
    for name in sorted(texts):
        text = texts[name]
        try:
            source = parse_record(text, name)['meta'].get('source')
        except CanonError:
            continue
        written = {}
        for key, citation in citations(text, keys):
            written.setdefault(key, []).append(citation)
        for key in sorted(set(written) | ({source} if source else set())):
            found.setdefault(key, []).append({'declaration': name, 'path': 'records/' + name_path(name) + '.md',
                                              'text': text, 'header': key == source,
                                              'citations': list(dict.fromkeys(written.get(key, [])))})
    return [{'key': key, 'records': records} for key, records in sorted(found.items())]


def cited(records_root, index, keys):
    """Group library records by the bibliography keys they cite, keeping the text for attribution checks."""
    texts = {}
    for name in index['entries']:
        path = Path(records_root) / (name_path(name) + '.md')
        if path.is_file():
            texts[name] = read_text(path)
    return cited_in(texts, keys)


def bibliography_keys(text):
    return set(BIB_ENTRY.findall(text))


# TeX's accent commands by the mark each sets on the letter that follows it, and its commands that print a letter.
TEX_MARKS = {'`': '\u0300', "'": '\u0301', '^': '\u0302', '~': '\u0303', '"': '\u0308', '=': '\u0304', '.': '\u0307',
             'H': '\u030b', 'c': '\u0327', 'v': '\u030c', 'u': '\u0306', 'k': '\u0328', 'r': '\u030a', 'd': '\u0323'}
TEX_LETTERS = {'ss': '\u00df', 'ae': '\u00e6', 'AE': '\u00c6', 'oe': '\u0153', 'OE': '\u0152', 'aa': '\u00e5',
               'AA': '\u00c5', 'o': '\u00f8', 'O': '\u00d8', 'l': '\u0142', 'L': '\u0141', 'i': '\u0131', 'j': '\u0237'}
TEX_ACCENT = re.compile(r'''\\(?:([`'^~"=.])|([Hcvukrd])(?![A-Za-z]))\s*'''
                        r'''(?:\{\s*(\\[ij](?![A-Za-z])|[A-Za-z])\s*\}|(\\[ij](?![A-Za-z])|[A-Za-z]))''')
TEX_LETTER = re.compile(r'\\(ss|ae|AE|oe|OE|aa|AA|[oOlLij])(?![A-Za-z])(?:\{\}|\s+)?')


def plain(text):
    r"""A title or a name written in TeX, as a file that is no TeX gives it.

    An accent command with its letter, such as `\H{o}` or `{\'a}`, and a command for a letter, such as `\o` or
    `\ss`, become the letter that TeX prints for them. The signs `&`, `%` and `#`, which TeX prints only behind a
    backslash, lose it; `~`, the space at which TeX breaks no line, becomes a space; and the braces go. Two hyphens
    and three become the dashes that TeX prints for them, as between the two names of `Erd\H{o}s--Rado`. A formula
    between dollar signs stays as it is written, braces and hyphens included, since its commands stand for no
    letters. Any other command stays as well, without its braces. Spaces and line ends become single spaces."""
    def words(part):
        part = TEX_ACCENT.sub(lambda found: unicodedata.normalize(
            'NFC', (found[3] or found[4])[-1] + TEX_MARKS[found[1] or found[2]]), part)
        part = TEX_LETTER.sub(lambda found: TEX_LETTERS[found[1]], part)
        part = re.sub(r'\\([&%#])', r'\1', part).replace('~', ' ')
        return part.replace('---', '\u2014').replace('--', '\u2013').replace('{', '').replace('}', '')

    parts = re.split(r'(\$[^$]*\$)', text)
    return ' '.join(''.join(part if number % 2 else words(part) for number, part in enumerate(parts)).split())


def bibliography_field(text, key, field):
    """One field of one entry of a BibTeX file, without its braces; empty when it is not there.

    A title and an author are words in TeX and come as `plain` gives them. Any other field is an identifier or
    an address: a web address can hold `\\~n`, which is no accent there, so such a field loses its braces alone."""
    entry = re.search(r'@\w+\s*\{\s*' + re.escape(key) + r'\s*,(.*?)(?=^@|\Z)', text, re.S | re.M)
    if not entry:
        return ''
    found = re.search(r'\b' + field + r'\s*=\s*(\{|")', entry[1], re.I)
    if not found:
        return ''
    # A brace closes a value that a brace opened, and a quotation mark one that a quotation mark opened. Between
    # braces a quotation mark is part of the value: "G{\"o}del" is how such a field writes an umlaut.
    start, depth, out = found.end(), 0, []
    for char in entry[1][start:]:
        if char == '{':
            depth += 1
        elif char == '}':
            if depth == 0 and found[1] == '{':
                break
            depth -= 1
        elif char == '"' and depth == 0 and found[1] == '"':
            break
        out.append(char)
    value = ''.join(out)
    return plain(value) if field in ('title', 'author') else ' '.join(value.replace('{', '').replace('}', '').split())


# ----------------------------------------------------------------------------- parts

def term_hash_words(before, after, names):
    """Compare `match_hash` for theorems with different statement hashes, where both values exist."""
    same, other, none = [], [], []
    for name in sorted(names):
        old, new = before['entries'].get(name), after['entries'].get(name)
        if old is None or new is None or old['kind'] != 'theorem' or new['kind'] != 'theorem' \
                or old['statement_hash'] == new['statement_hash']:
            continue
        if not old.get('match_hash') or not new.get('match_hash'):
            none.append(name)
        else:
            (same if old['match_hash'] == new['match_hash'] else other).append(name)
    if not (same or other or none):
        return ''
    return (f' {TERM_HASH}'
            + (' `match_hash` is the same in both libraries for ' + ', '.join(same) + '.' if same else '')
            + (' `match_hash` differs for ' + ', '.join(other) + '.' if other else '')
            + (' No `match_hash` comparison is available for ' + ', '.join(none) + '.' if none else ''))


def interface(index, modules, fixed=()):
    """The declarations of a set of modules that keep their names and statements, with their statements.

    They are the declarations that elements of other modules use, and those of `fixed` that lie in these
    modules: the root and the main theorem, which every later step of a run finds by name. With each
    of `fixed` comes what its statement rests on (canon.statement_scope). A part that changed one of these
    would change what the theorem says while the text of its statement stays."""
    modules, entries = set(modules), index['entries']
    used = canon.statement_scope([entries], fixed)
    for entry in entries.values():
        if entry['module'] not in modules:
            used.update(entry['uses'] + entry['statement_uses'])
    return [{'declaration': name, 'statement': entries[name]['statement']}
            for name in sorted(used) if name in entries and entries[name]['module'] in modules]


def part_output(output, report, base_lean, owns, definitions, may_add=lambda module: True):
    """What a simplifying or folding session returned for its part, and the problems of it.

    `report` is the session's report.json as its caller read it (Sessions.load), whose "deleted" names the
    files the session deleted. `owns(module)` says whether a module of the library is the part's to change,
    `may_add(module)` whether a module the library does not have yet may enter with this part. A returned
    file is one or the other; a deleted file is a module the part owns; a definition module is neither.
    Returns (files by path under lean/, deleted paths, problems)."""
    output, base_lean = Path(output), Path(base_lean)
    files = {relative: read_text(path) for relative, path in files_under(output / 'lean').items()}
    deleted = report.get('deleted', [])
    problems = []
    if not isinstance(deleted, list) or not all(isinstance(item, str) for item in deleted):
        return files, [], ['"deleted" in report.json is an array of paths under lean/']
    deleted = [item[len('lean/'):] if item.startswith('lean/') else item for item in deleted]
    returned = {Path(relative) for relative in files}
    for relative in deleted:
        if Path(relative) in returned:
            problems.append(f'You returned lean/{relative} and listed it in "deleted". '
                            'To keep the file, remove it from "deleted". To delete it, omit the returned file.')
    for relative in list(files) + deleted:
        module = '.'.join(PurePosixPath(relative).with_suffix('').parts)
        if not relative.endswith('.lean'):
            problems.append(f'lean/{relative} must have a .lean extension.')
        elif module in definitions:
            problems.append(f'{module} is a fixed definition module. Leave it unchanged.')
        elif (base_lean / relative).is_file() or relative in deleted:
            if not owns(module):
                problems.append(f'{module} is not a module of this part')
            elif relative in deleted and not (base_lean / relative).is_file():
                problems.append(f'report.json lists lean/{relative} as deleted, but the original library has no such file.')
        elif not may_add(module):
            problems.append(f'Add new modules only in your assigned folder. {module} is outside it.')
    return files, deleted, problems


# ----------------------------------------------------------------------------- what a session is given, as text

def rests_from(index, name, without=()):
    """Every element reached from one through `uses` and `statement_uses`, itself included.

    An element of `without` is not reached, and nothing is reached through it."""
    reached = set()
    extend_dependencies(index, [name], reached, without)
    return reached


def extend_dependencies(index, names, reached, without):
    """Extend a closure computed with the same index and exclusions."""
    entries = index['entries']
    pending = list(names)
    while pending:
        current = pending.pop()
        if current in reached or current not in entries or current in without:
            continue
        reached.add(current)
        pending += entries[current]['uses'] + entries[current]['statement_uses']


def lines_of(entry):
    return entry['span'][2] - entry['span'][0] + 1


def selection_digest(model, index):
    """List the formal proofs that settle the root and the eligible candidates for main theorem."""
    import knowledge
    elements, entries = model['elements'], index['entries']
    root = model['root_declaration']
    lines = ['# Proofs of the root and candidates for the main theorem', '',
             f'The root is `{root}`: `{entries[root]["statement"]}`.', '',
             'The first list shows the proofs that formally settle the root. You can choose any of these '
             'declarations as the main theorem, or choose an eligible theorem marked `unit` in either list. '
             'The last section lists candidates outside the existing proofs and their dependencies.', '',
             'For each proof of the root, the totals include the declaration itself and all dependencies reached '
             'through statements, definitions and proofs.', '',
             'Each candidate has its own accepted proof with settled premises. That proof is complete in Lean '
             'and uses only the allowed axioms. A conflict with a proof of the negation can still prevent the '
             'statement from settling other claims. This digest does not show those conflicts.', '',
             '## Declarations whose proof formally settles the root', '']
    under = set()
    for proof in knowledge.root_settlement(model)['proofs']:
        reached = rests_from(index, proof)
        under |= reached
        modules = sorted({entries[name]['module'] for name in reached})
        lines += [f'### `{proof}`', '',
                  f"This proof and its dependencies span {counted(len(reached), 'element')} in "
                  f"{counted(len(modules), 'module')}, with "
                  f"{counted(sum(lines_of(entries[name]) for name in reached), 'line')} of declarations.", '',
                  'Modules: ' + ', '.join(f'`{module}`' for module in modules) + '.', '',
                  'Elements whose records mark them as `unit`:', '']
        lines += [f"- `{name}`: {elements[name]['description']}" for name in sorted(reached)
                  if elements[name]['weight'] == 'unit']
        # The index has Lean's evidence but not the research verdict on each individual proof.
        candidates = [name for name in sorted(reached) if elements[name]['weight'] == 'unit'
                      and elements[name]['kind'] == 'theorem' and elements[name]['settled'] and elements[name]['formal']]
        lines += ['', 'Candidates for the main theorem among these units: '
                  + (', '.join(f'`{name}`' for name in candidates) or 'none') + '.', '']
    lines += ['## Other eligible theorems marked `unit`', '']
    others = [name for name, element in sorted(elements.items())
              if element['kind'] == 'theorem' and element['weight'] == 'unit' and element['settled']
              and element['formal'] and name not in under]
    for name in others:
        lines += [f'### `{name}`', '', '```lean', entries[name]['statement'], '```', '', elements[name]['description'], '']
    if not others:
        lines += ['None.', '']
    return '\n'.join(lines)


def rests_on_text(index, kept):
    """`rests-on.md`: for each element of `kept`, what its statement names and what its proof names, of `kept`.

    The index can list under an element one that the take did not keep (take). The library has no declaration
    of that name, so it is not named here."""
    lines = ['# Dependencies in the reduced library', '',
             'For each declaration, the first list shows which other declarations its statement or type refers to. '
             'The second shows which ones its proof or definition uses. Both lists cover only the reduced library.', '']
    named = lambda names: ', '.join(f'`{used}`' for used in names if used in kept) or 'nothing'
    for name, entry in sorted(index['entries'].items()):
        if name not in kept:
            continue
        lines.append(f"- `{name}` ({entry['kind']}, `{entry['module']}`) — statement or type: "
                     + named(entry['statement_uses']) + ' · proof or definition: ' + named(entry['uses']))
    return '\n'.join(lines) + '\n'


def declarations_text(index):
    """`declarations.md`: every element of a library by module, with its statement."""
    lines, module = ['# Public declarations by module'], None
    for name, entry in sorted(index['entries'].items(), key=lambda item: (item[1]['module'], item[1]['span'])):
        if entry['module'] != module:
            module = entry['module']
            lines += ['', f'## `{module}`', '']
        lines.append(f"- {entry['kind']} `{entry['statement']}`")
    return '\n'.join(lines) + '\n'


# ----------------------------------------------------------------------------- the freeze: build files

def lake_command(settings):
    """The `lake` program of the Lean environment: the first word of `lake env lean`, or the one beside Lean."""
    command = settings['lean']['command']
    if len(command) >= 3 and command[1:3] == ['env', 'lean']:
        return [command[0]]
    lean = Path(shutil.which(command[0]) or command[0])
    return [str(lean.with_name('lake' + lean.suffix))]


def lake_project(settings):
    """The Lake project that the settings name as `lean.cwd`, or None when they name none."""
    folder = settings['lean'].get('cwd')
    return Path(folder) if folder and (Path(folder) / 'lake-manifest.json').is_file() else None


def toolchain_of(version):
    """The toolchain name for the version string Lean reports."""
    found = re.search(r'version (\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?)', version or '')
    if not found:
        raise CanonError(f'Could not identify the Lean version in this output: {version!r}')
    return 'leanprover/lean4:v' + found[1]


def release_of(toolchain):
    """`Lean 4.36.0` for the toolchain `leanprover/lean4:v4.36.0`: the release as a sentence names it."""
    version = toolchain.rpartition(':')[2]
    return 'Lean ' + (version[1:] if version[:1] == 'v' and version[1:2].isdigit() else version)


# Match the common licence and notice filenames listed in operator/package.md.
# A separator matters: a list of licensees is not a licence notice.
NOTICE_NAME = re.compile(r'(?:LICEN[CS]E|COPYING|NOTICES?|THIRD[-_]PARTY[-_]NOTICES?)(?:[._-].+)?', re.I)


def local_libraries(project, requires, packages):
    """Make path dependencies travel with the Lake project, including inherited ones.

    Take Lean library sources, their TOML configuration and licence notices. Never
    copy the surrounding checkout, its build products or unrelated working files.
    """
    local = {p['name']: p for p in packages if p.get('type') == 'path'}
    locations = {name: (project / p['dir']).resolve() for name, p in local.items()}
    files = {}

    def relocate(dependencies, origin, prefix):
        for dep in dependencies:
            if 'path' in dep:
                name = dep['name']
                if name not in locations or (origin / dep['path']).resolve() != locations[name]:
                    raise CanonError(f'The local dependency {name} disagrees with lake-manifest.json. '
                                     'Refresh the project manifest and check the dependency before packaging.')
                dep['path'] = prefix + name

    # A hyphen prevents overlap with a module of the research library.
    relocate(requires, project, 'local-packages/')
    for name, package in local.items():
        folder = locations[name]
        if (not re.fullmatch(r'[\w.-]+', name) or name in ('.', '..')
                or package.get('configFile', 'lakefile.toml') != 'lakefile.toml'):
            raise CanonError(f'Cannot bundle local Lake package {name}. Use a TOML library or a pinned Git dependency.')
        target = package['dir'] = 'local-packages/' + name
        config = read_text(folder / 'lakefile.toml')
        settings = tomllib.loads(config)
        nested = settings.get('require', [])
        if any('path' in dep for dep in nested):
            relocate(nested, folder, '../')
            config = ''.join(f'{toml(key)} = {toml(value)}\n' for key, value in settings.items())
            if tomllib.loads(config) != settings:
                raise CanonError(f'Cannot preserve the Lake configuration of {name}.')
        files[target + '/lakefile.toml'] = config

        def include(path):
            if not path.resolve().is_relative_to(folder):
                raise CanonError(f'A source of {name} lies outside its package. Check {path.name}.')
            files[target + '/' + path.relative_to(folder).as_posix()] = read_text(path)

        start = len(files)
        for lib in settings.get('lean_lib', []):
            source = Path(settings.get('srcDir', '.')) / lib.get('srcDir', '.')
            if source.anchor or '..' in source.parts:
                raise CanonError(f'Use a source directory inside the local Lake package {name}.')
            for root in lib.get('roots', [lib['name']]):
                module = folder / source / module_file(root)
                if not module.resolve().is_relative_to(folder):
                    raise CanonError(f'The library root {root} lies outside the local Lake package {name}.')
                if module.is_file():
                    include(module)
                for path in module.with_suffix('').rglob('*.lean'):
                    if path.is_file():
                        include(path)
        if len(files) == start:
            raise CanonError(f'No Lean library sources found for {name}. Check its lean_lib roots or pin it in Git.')
        for path in folder.iterdir():
            if path.is_file() and NOTICE_NAME.fullmatch(path.name):
                include(path)
    return files


def build_files(library, name, project, version, top_module):
    """`lean-toolchain`, `lakefile.toml` and `lake-manifest.json` of the published layout.

    Preserve the project's toolchain, Git revisions and manifest format. Include
    local libraries and rewrite their paths in the TOML and manifest together.
    Without a project, use the version Lean reports and require no packages."""
    package = re.sub(r'[^a-z0-9_]', '_', name.lower())
    requires, packages, form, bundled = [], [], '1.3.0', {}
    if project is not None:
        toolchain = read_text(project / 'lean-toolchain').strip()
        lakefile = project / 'lakefile.toml'
        if not lakefile.is_file():
            raise CanonError(f'Cannot prepare build files. The package requires lakefile.toml in {project}.')
        requires = tomllib.loads(read_text(lakefile)).get('require', [])
        environment = read_json(project / 'lake-manifest.json')
        packages, form = environment['packages'], environment['version']
        bundled = local_libraries(project, requires, packages)
    else:
        toolchain = toolchain_of(version)
    blocks = [f'name = "{package}"\ndefaultTargets = ["{library}", "Challenge", "Solution"]\n']
    # A dependency can have comments on its header and nested options in a separate table.
    for dependency in requires:
        fields = [f'{key if re.fullmatch("[A-Za-z0-9_-]+", key) else toml(key)} = {toml(value)}'
                  for key, value in dependency.items()]
        blocks.append('[[require]]\n' + '\n'.join(fields) + '\n')
    blocks.append(f'[[lean_lib]]\nname = "{library}"\nglobs = ["{library}.{"*" if top_module else "+"}"]\n')
    blocks += [f'[[lean_lib]]\nname = "{target}"\nroots = ["{target}"]\n' for target in ('Challenge', 'Solution')]
    manifest = {'version': form, 'packagesDir': '.lake/packages', 'packages': packages, 'name': package,
                'lakeDir': '.lake'}
    generated = '\n'.join(blocks)
    if tomllib.loads(generated).get('require', []) != requires:
        raise CanonError('The generated lakefile.toml does not preserve the project dependencies.')
    return {**bundled, 'lean-toolchain': toolchain + '\n', 'lakefile.toml': generated,
            'lake-manifest.json': json.dumps(manifest, indent=1) + '\n'}


def packages_problems(manifest, packages_dir):
    """Every Git package of a manifest stands in the packages folder at the manifest's revision."""
    problems = []
    for package in manifest['packages']:
        if package.get('type') != 'git':
            continue
        folder = Path(packages_dir) / package['name']
        try:
            head = git(folder, 'rev-parse', 'HEAD') if folder.is_dir() else None
        except RuntimeError:
            head = None
        if head != package['rev']:
            problems.append(f"the package {package['name']} is not at {package['rev'][:12]} in {packages_dir} "
                            f"(found: {head[:12] if head else 'nothing'}); Lake would fetch it from the network")
    return problems


def lake_run(lake, folder, *arguments, env=None):
    """Run Lake in a project folder; returns (exit code, standard output, standard error).

    `env` holds the variables of `lean.env`, with which the Lean environment is run. They are added to those of
    this process, as the version command of the run and its broker add them."""
    try:
        done = subprocess.run([*lake, *arguments], cwd=folder, env={**os.environ, **(env or {})},
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              **popen_options())
    except OSError as error:
        return None, '', str(error)
    decode = lambda data: data.decode('utf-8', errors='replace').replace('\r\n', '\n')
    return done.returncode, decode(done.stdout), decode(done.stderr)


def axioms_printed(output):
    """What `#print axioms` lines say: for each name the axioms it depends on."""
    return {name: [axiom.strip() for axiom in (listed or '').split(',') if axiom.strip()]
            for name, listed in AXIOM_LINE.findall(output)}


# ----------------------------------------------------------------------------- the freeze: the registry's files

ROOT_MARKER = '-- do-math: root'


def challenge_modules(text, library):
    """The definitions are the verbatim prefix. Only the root starts a fresh module scope."""
    if not header_scan(text.split('\n'))[1]:
        raise CanonError('Begin Challenge.lean with module.')
    parts = re.split(r'^' + re.escape(ROOT_MARKER) + r'[ \t]*\n', text, flags=re.M)
    if len(parts) != 2 or not parts[1].strip():
        raise CanonError(f'Put {ROOT_MARKER} on its own line once, immediately before the public root theorem.')
    definitions, root = parts
    return {'Defs.lean': definitions, 'Root.lean': f'module\npublic import {library}.Defs\n\n' + root}


def checked_challenge(instance, text, root, index, expect_mb, scratch):
    """Compile the independently readable problem, then compare the elaborated root after the split."""
    write_text(scratch / 'Challenge.lean', text)
    build = canon.start_build(instance, scratch, 'Challenge', 'operator', expect_mb, ['Challenge'], [])
    outcome = canon.wait_build(instance, build)
    if not outcome['ok']:
        raise CanonError('Challenge.lean did not compile on its own. ' + str(outcome['errors']))
    posed = next((row for row in outcome['rows'] if row['name'] == root), None)
    original = index['entries'][root]
    if not posed or (posed.get('match_hash') or posed['term']) != original['match_hash']:
        raise CanonError(f'The working statement of {root} differs from Challenge.lean. '
                         'Close local settings before the marker and supply the intended arguments explicitly.')


def with_main_statement(text, main_statement):
    if main_statement:
        text += '\npublic section\ntheorem ' + main_statement + ' := by\n  sorry\n'
    return text


def challenge_measure(text):
    """The registry's rules on Challenge.lean that the research may be unable to meet, measured on a text."""
    lines = text.split('\n')
    count = len(lines) - (1 if lines[-1] == '' else 0)
    size = len(text.encode('utf-8'))
    imports = header_scan(lines)[2]
    fails = []
    if count > CHALLENGE_LINES:
        fails.append(f'Challenge.lean has {count} lines; the registry accepts at most {CHALLENGE_LINES}')
    if size > CHALLENGE_BYTES:
        fails.append(f'Challenge.lean has {size} bytes; the registry accepts at most {CHALLENGE_BYTES}')
    foreign = [name for name in imports if name.split('.')[0] not in CHALLENGE_IMPORTS]
    if foreign:
        fails.append('Challenge.lean imports ' + ', '.join(foreign) + '; the registry accepts imports of Lean and of '
                     'the pinned Mathlib only')
    return {'lines': count, 'bytes': size, 'imports': imports, 'fails': fails}


def solution_text(modules):
    """`Solution.lean`: a module that imports the library's modules of the compared theorems, and nothing else."""
    return 'module\n\n' + ''.join(f'public import {module}\n' for module in dict.fromkeys(modules))


def comparator(theorems):
    return {'challenge_module': 'Challenge', 'solution_module': 'Solution', 'theorem_names': list(theorems),
            'permitted_axioms': list(PERMITTED_AXIOMS)}


def check_text(modules, names):
    """`Check.lean`: prints the statements of the named theorems and the axioms they depend on.

    `modules` are the modules that declare them, and the file imports each. Check.lean is a module, and Lean
    loads for a module what an imported module itself imports only where that import is `public`. A theorem
    that the root's module reaches through a plain `import` is unknown to a file that imports the root's module
    alone."""
    lines = ['module', '', *(f'import {module}' for module in dict.fromkeys(modules)), '',
             '/-! After `lake build`, `lake env lean Check.lean` prints the statements and the axioms they rest on. -/', '']
    for name in dict.fromkeys(names):
        lines += [f'#check @{name}', f'#print axioms {name}']
    return '\n'.join(lines) + '\n'


def yaml_text(value, indent=0):
    """A value of dictionaries, lists, strings, numbers and booleans as YAML; every string is double-quoted."""
    pad = '  ' * indent

    def scalar(item):
        if isinstance(item, bool):
            return 'true' if item else 'false'
        if isinstance(item, (int, float)):
            return str(item)
        if isinstance(item, (dict, list)):
            return '{}' if isinstance(item, dict) else '[]'
        return json.dumps('' if item is None else str(item), ensure_ascii=False)

    lines = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                lines += [f'{pad}{key}:', yaml_text(item, indent + 1)]
            else:
                lines.append(f'{pad}{key}: {scalar(item)}')
    else:
        for item in value:
            if isinstance(item, dict) and item:
                inner = yaml_text(item, indent + 1).split('\n')
                lines += [pad + '- ' + inner[0][len(pad) + 2:], *inner[1:]]
            else:
                lines.append(f'{pad}- {scalar(item)}')
    return '\n'.join(lines)


def source_entry(bibliography, key, relationship, note):
    """One source of `formalization.yaml`, from its entry in the bibliography.

    `id` is the most stable identifier the entry carries: its DOI, else its arXiv number, else its
    URL. An entry that carries none is identified by its key in `records/bibliography.bib`."""
    entry = {'title': bibliography_field(bibliography, key, 'title') or key}
    authors = bibliography_field(bibliography, key, 'author')
    if authors:
        entry['authors'] = [name.strip() for name in authors.split(' and ')]
    doi, eprint = (bibliography_field(bibliography, key, field) for field in ('doi', 'eprint'))
    entry['id'] = ('doi:' + doi if doi else 'arXiv:' + eprint if eprint
                   else bibliography_field(bibliography, key, 'url') or key)
    entry['relationship'] = relationship
    if note:
        entry['note'] = note
    return entry


def formalization(title, decision, bibliography, config, licence, models, library, compared, root_record, modules,
                  toolchain, stated=None, axioms=()):
    """`formalization.yaml` in the mathlib-initiative format v0.4, as far as the run can fill it.

    `axioms` are the axioms that Lean reports for the root and for the main theorem, whether or not
    the main theorem is compared. The format lists under `status.axioms` every axiom used, the
    standard ones among them.

    The selector supplies the classification, description, source relationships, earlier formalizations
    and comparison of the Lean statement with the proposition in words. The root record supplies
    status.scope. The alignment statements come from `stated`, as described below. The authors and responsible maintainers are the configuration's and stay empty when it names none.
    An author for whom the configuration gives a GitHub login or an ORCID iD is entered as a mapping
    with the name and what is given of the two, the form in which the registry reads them; every other
    author, and every responsible maintainer, is entered by name.
    The entry that records a result as original carries the selection's grounds for that as its note.
    A source of the selection whose entry `bibliography` no longer has is left out: the session that
    checks the sources takes the entry of a work it could not find out of the bibliography, and the
    file names no work that the bibliography of the package lacks.

    A source named only by the root record establishes a statement match. It supplies
    no evidence that this proof was developed independently of that work.

    At freeze, `stated` maps each compared theorem to its record's statement or the corresponding
    Lean statement when the record lacks one. Callers without this mapping get the selection's sentence."""
    registry = decision['registry']
    names = [author['name'] for author in config['authors']]
    authors = [{'name': author['name'], **{key: author[key] for key in ('github', 'orcid') if author.get(key)}}
               if author.get('github') or author.get('orcid') else author['name'] for author in config['authors']]
    sources = []
    if registry['origin'] == 'original':
        sources.append({'title': decision['sentence'], 'type': 'original-proof', 'relationship': 'other',
                        'note': registry['novelty']})
    entered = bibliography_keys(bibliography)
    sources += [source_entry(bibliography, source['key'], source['relationship'], source['note'])
                for source in registry['sources'] if source['key'] in entered]
    key = ((root_record or {}).get('meta') or {}).get('source')
    if registry['origin'] != 'original' and key in entered and key not in [s['key'] for s in registry['sources']]:
        sources.append(source_entry(bibliography, key, 'other',
                                    'The record of ' + (f'`{compared[0]}`, `records/{name_path(compared[0])}.md`,'
                                                        if compared else 'the proposition')
                                    + ' names this work for the statement. The relationship between the library proof and this work '
                                    'has not been established.'))
    review = config['human_review']
    if review['status'] == 'none':
        status = {'status': 'agent-reviewed', 'reviewers': [],
                  'notes': 'AI reviewers assessed proposed changes to the research library. Organizers could add '
                           'complete Lean proofs without that review. The package may simplify or replace proofs '
                           'and add declarations. Lean compiled the resulting library. The original reviews do '
                           'not cover those edits. The configuration records no human review of the proof or '
                           'human assessment of how faithfully the Lean statement represents the question.'}
    else:
        status = {'status': review['status'], 'reviewers': list(review['reviewers']), 'notes': review['notes']}
    sections = (root_record or {}).get('sections', {})
    return {
        'version': 'v0.4',
        'project': {'name': plain(title), 'description': decision['sentence'], 'authors': authors, 'license': licence,
                    'responsible_maintainers': names},
        'classification': {'arxiv': list(registry['arxiv']), 'msc2020': list(registry['msc2020'])},
        'sources': sources,
        'related_formalizations': [dict(item) for item in registry['related_formalizations']],
        'status': {'scope': sections.get('Statement', ''), 'sorry_count': 0, 'sorry_in_definitions': 0,
                   'axioms': list(axioms)},
        'automation': {'methods': [{'method': 'autonomous', 'models': list(models), 'framework': 'do-math',
                                    'tool_setup': release_of(toolchain)}]},
        'fidelity': {'divergences': registry['divergences']},
        'review': status,
        'alignment': {'namespace': library,
                      'statements': [{'source': (stated or {}).get(name) or decision['sentence'], 'lean': name,
                                      'module': modules[name],
                                      'status': 'proved'} for name in compared]}}


def registry_problems(lean_folder, licence):
    """The registry's rules that the pipeline controls, checked on the frozen `lean/` folder."""
    import yaml
    lean_folder = Path(lean_folder)
    problems = []
    for name in ('lean-toolchain', 'lakefile.toml', 'lake-manifest.json', 'Challenge.lean', 'Solution.lean',
                 'Check.lean', 'comparator.json', 'formalization.yaml'):
        if not (lean_folder / name).is_file():
            problems.append(f'lean/{name} is missing')
    if (lean_folder / 'lakefile.lean').exists():
        problems.append('lean/ contains both lakefile.lean and lakefile.toml. The registry requires exactly one.')
    problems += lean_form_problems(lean_folder, lean_only=False)
    if (lean_folder / 'comparator.json').is_file():
        data = read_json(lean_folder / 'comparator.json')
        unknown = sorted(set(data) - set(COMPARATOR_REQUIRED) - set(COMPARATOR_OPTIONAL))
        lacking = [key for key in COMPARATOR_REQUIRED if key not in data]
        if unknown:
            problems.append('comparator.json has keys the registry does not accept: ' + ', '.join(unknown))
        if lacking:
            problems.append('comparator.json lacks ' + ', '.join(lacking))
        if not data.get('theorem_names'):
            problems.append('comparator.json names no theorem')
        if sorted(data.get('permitted_axioms', [])) != sorted(PERMITTED_AXIOMS):
            problems.append('comparator.json does not permit exactly ' + ', '.join(PERMITTED_AXIOMS)
                            + ", the axioms that the registry's comparator permits")
    if (lean_folder / 'formalization.yaml').is_file():
        try:
            data = yaml.safe_load(read_text(lean_folder / 'formalization.yaml'))
        except yaml.YAMLError as error:
            return problems + [f'formalization.yaml is not YAML: {error}']
        project = data.get('project', {})
        text = lambda value: isinstance(value, str) and bool(value.strip())
        if not text(project.get('name')) or len(project['name']) > 300:
            problems.append('formalization.yaml: project.name is a nonempty text of at most 300 characters')
        if not text(project.get('description')) or len(project['description']) > 10_000:
            problems.append('formalization.yaml: project.description is a nonempty text of at most 10,000 characters')
        if project.get('license') != licence:
            problems.append(f'formalization.yaml: project.license is not {licence}, the licence of the package')
        arxiv = data.get('classification', {}).get('arxiv', [])
        msc = data.get('classification', {}).get('msc2020', [])
        if not 1 <= len(arxiv) <= 2 or not all(text(code) and ARXIV.fullmatch(code) for code in arxiv):
            problems.append('formalization.yaml: classification.arxiv holds one or two arXiv categories')
        if not 1 <= len(msc) <= 8 or not all(text(code) and MSC.fullmatch(code) for code in msc):
            problems.append('formalization.yaml: classification.msc2020 holds one to eight MSC2020 codes')
        # The list may be empty: for a result that is recorded as known and whose research names no source, the
        # run cannot name one, and the report lists the field among what the user fills in.
        sources = data.get('sources') or []
        if not all(isinstance(s, dict) and text(s.get('title')) and s.get('relationship') in RELATIONSHIPS
                   for s in sources):
            problems.append('formalization.yaml: each source needs a title and one of these relationships: '
                            + ', '.join(RELATIONSHIPS))
        if not all(isinstance(r, dict) and text(r.get('id')) for r in data.get('related_formalizations') or []):
            problems.append('formalization.yaml: each entry in related_formalizations needs an id')
        methods = data.get('automation', {}).get('methods') or []
        if not methods or not all(isinstance(m, dict) and text(m.get('method')) for m in methods):
            problems.append('formalization.yaml: supply a nonempty automation.methods list with a method in every entry')
        if not text(data.get('review', {}).get('status')):
            problems.append('formalization.yaml: provide a nonempty string for review.status')
    return problems


def freeze_hashes(package):
    """The SHA-256 of every file of `lean/` and `records/` of a package, and of the two folders."""
    package = Path(package)
    folders, files = {}, {}
    for name in ('lean', 'records'):
        hashes = {}
        folders[name] = tree_hash(package / name, file_hashes=hashes)
        files.update((name + '/' + relative, digest) for relative, digest in hashes.items())
    return {'folders': folders, 'files': files}


# ----------------------------------------------------------------------------- stage 3: archive and ledger

def machine_account():
    """What the operating system says of the account under which this program runs.

    `name` is the account name and `home` the path of the account's home folder. `short` is that path as
    Windows gives it in the short names it keeps beside long ones, as in `C:\\Users\\PATRIC~1`. It is the
    same path where no folder of the path has a short name, and None on another system and for a folder
    that does not exist. `encodings` are the encodings in which a program of this machine writes a text
    when it is told none: the two code pages of Windows, and elsewhere the encoding of the locale.

    The operating system is asked about the account here and nowhere else in this module, so a test
    gives the functions below an account by replacing this function."""
    import getpass
    import locale
    home, short = str(Path.home()), None
    if os.name == 'nt':
        import ctypes
        ask = ctypes.windll.kernel32.GetShortPathNameW
        size = ask(home, None, 0)  # the length the short path needs, and 0 for a path that does not exist
        buffer = ctypes.create_unicode_buffer(size or 1)
        if size and ask(home, buffer, size):
            short = buffer.value
    return {'name': getpass.getuser(), 'home': home, 'short': short,
            'encodings': ['mbcs', 'oem'] if os.name == 'nt' else [locale.getpreferredencoding(False)]}


def account_names():
    """The account name of the machine's user and the name of that account's home folder, the same name once.

    No file of a package may hold either inside a path of a home folder. The two differ on some machines.
    Windows, for one, keeps the name of the folder when the account is renamed, and adds a suffix to the
    folder's name when a folder of the account's name exists already."""
    account = machine_account()
    return [name for name in dict.fromkeys((account['name'], re.split(r'[\\/]', account['home'])[-1])) if name]


def written(part, encodings=()):
    """A bytes pattern, without a group that captures, for one component of a path in each way a file writes it.

    The case of a letter is free, since Windows reads `C:\\Users\\Pat` and `c:\\users\\pat` as one folder. A
    bytes pattern ignores the case of ASCII letters alone, so a letter outside ASCII is looked for in its
    lower-case and in its upper-case form. A character stands as itself, in UTF-8 or in one of `encodings`.
    One that is no ASCII letter and no digit can stand percent-encoded as well, as in a `file:` URL. One
    outside ASCII can also stand as an escape: `\\uXXXX` for each of its UTF-16 code units, which is how JSON
    writes it, or `\\xXX` or `\\UXXXXXXXX`, which with `\\uXXXX` is how Python writes a character that its
    output cannot hold. The digits of an escape have either case, and its backslash can be doubled, as the
    backslash of a path is inside a JSON string."""
    pattern = b''
    for char in part:
        ways = []
        for case in (char,) if char.isascii() else dict.fromkeys((char, char.lower(), char.upper())):
            if len(case) != 1:
                continue  # a letter whose other case is more than one character has no other case in a file name
            raw = case.encode('utf-8')
            ways.append(re.escape(raw))
            if not (case.isascii() and case.isalnum()):
                ways.append(b''.join(b'%%%02X' % byte for byte in raw))
            if not case.isascii():
                units = case.encode('utf-16-be')
                ways.append(b''.join(rb'\\+u%04X' % int.from_bytes(units[at:at + 2], 'big')
                                     for at in range(0, len(units), 2)))
                if ord(case) < 0x100 or ord(case) > 0xFFFF:
                    ways.append((rb'\\+x%02X' if ord(case) < 0x100 else rb'\\+U%08X') % ord(case))
                for encoding in encodings:
                    try:
                        ways.append(re.escape(case.encode(encoding)))
                    except (LookupError, UnicodeError):
                        pass  # the encoding does not have the character
        ways = list(dict.fromkeys(ways))
        pattern += ways[0] if len(ways) == 1 else b'(?:' + b'|'.join(ways) + b')'
    return b'(?i:' + pattern + b')'


def account_pattern(names):
    """Where a text holds one of these names inside a path of a home folder; group 1 is the path before the name.

    The names are those of an account (account_names). A name counts in two places: as the path component
    that follows `Users` or `home`, and as a component of the path of this account's home folder, wherever
    that folder lies. The components are parted by a slash or by backslashes: a JSON string doubles a
    backslash, and a JSON string that holds another doubles it again.

    A name counts in each way a file writes it (written), and so does each folder on the way to the home
    folder. Where Windows keeps a short name for the home folder, such as `PATRIC~1`, that name counts as
    the folder's own name does, and a folder on the way counts under either of its names (machine_account).

    A longer name is tried before a shorter one, so that a folder `pat.OFFICE` of the account `pat` is found
    whole. As a word by itself a name does not count. An account can be named `root`, `lean` or `main`, and
    such a word is a declaration, a folder of the package or a word of a sentence (account_words lists
    where it stands). `Users` counts in any case of its letters, as Windows reads it. `home` counts in lower
    case alone, as the systems that have `/home` write it: `$HOME/lean` names a folder inside a home folder."""
    account, names = machine_account(), list(names)
    form = lambda part: written(part, account['encodings'])
    # Where a name begins with an escape, the backslashes of the separator run into those of the escape. The
    # separator is then as long as the escape or twice as long: `\\ud64d` in what Python prints, `\\\ud64d` in a
    # JSON string, and each doubled once more in a JSON string that holds either. Another share would leave an
    # odd number of backslashes before `<account>`, and a reader of JSON refuses the file.
    parted = rb'(?:\\*/|\\(?=\\[uUxX])|\\\\(?=\\{1,2}[uUxX])|\\{4}(?=(?:\\{2}|\\{4})[uUxX])|\\+)'
    parts = re.split(r'[\\/]', account['home'])
    brief = re.split(r'[\\/]', account['short'] or '')
    if len(brief) != len(parts):
        brief = parts
    if parts[-1] in names and brief[-1].lower() != parts[-1].lower():
        names.append(brief[-1])
    before = [rb'(?:(?i:users)|home)' + parted]
    for name in names:
        for path in (parts, brief):
            if name in path:
                # The home folder's own path counts where it begins a path, and not where it ends a longer one.
                before.append(rb'(?<![\\/])' + parted.join(
                    form(long) if long == short else b'(?:' + form(long) + b'|' + form(short) + b')'
                    for long, short in zip(parts[:path.index(name)], brief)) + parted)
    # A name can come composed or decomposed: a file system of macOS hands out names with their accents apart.
    spelled = sorted(dict.fromkeys(unicodedata.normalize(kind, name) if kind else name for name in names
                                   for kind in ('', 'NFC', 'NFD')), key=len, reverse=True)
    return re.compile(rb'(?<![A-Za-z0-9_.-])(' + b'|'.join(dict.fromkeys(before)) + rb')(?:'
                      + b'|'.join(form(name) for name in spelled) + rb')(?![A-Za-z0-9])')


UTF16 = {b'\xff\xfe': 'utf-16-le', b'\xfe\xff': 'utf-16-be'}


def utf16_text(data):
    """The text of a file in UTF-8 where the file is UTF-16 behind its byte order mark; None for any other file.

    Windows PowerShell writes an output that it redirects into a file so. A name of the account is looked
    for in this text, since the bytes of the file hold a NUL after every ASCII character."""
    try:
        return data[2:].decode(UTF16[data[:2]]).encode('utf-8')
    except (KeyError, UnicodeError):
        return None


def without_account(data, named):
    """A file's bytes with each name of the account replaced where `named` finds it, and whether as a text.

    In a text, which is a file in UTF-8 (is_text_file) or in UTF-16 (utf16_text), the name becomes
    `<account>`. Any other file keeps its length: each byte of the name becomes `*`. Such a file can state
    the length of what follows, as a pickle and a compiled Python file state the length of each text they
    hold, and a name of another length would leave a file that its reader refuses. A text in another
    encoding than those two is such a file here, and reads the same with the asterisks."""
    if is_text_file(data):
        return named.sub(rb'\g<1>' + ACCOUNT.encode(), data), True
    wide = utf16_text(data)
    if wide is None:
        return named.sub(lambda found: found[1] + b'*' * (found.end() - found.end(1)), data), False
    changed = named.sub(rb'\g<1>' + ACCOUNT.encode(), wide)
    return (data if changed == wide else data[:2] + changed.decode('utf-8').encode(UTF16[data[:2]])), True


def gzip_stream(content):
    """A content as one gzip stream that holds nothing of the run that writes it: the time 0 and no file name."""
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode='wb', mtime=0) as stream:
        stream.write(content)
    return out.getvalue()


def unpacked(data):
    """The content of a file that is one compressed stream, with the function that packs a content in the same form.

    The forms are gzip, bz2 and xz, each known by the bytes that a file of it begins with. A file is one
    stream when one decoder reads it to the end of the stream and no byte follows. Any other file gives
    (None, None): a file of another form, one that begins like a stream and breaks off or is damaged, and one
    that holds more than the one stream. A file that holds several files, as a zip or a tar file does, is not
    opened, and neither is the content of a stream, which can itself be compressed.

    What is packed again is the same for the same content, so that the same commit gives the same archive
    (knowledge_archive): a gzip stream is written with the time 0 and without a file name (gzip_stream), and a
    bz2 and an xz stream hold neither. The whole content is held in memory, as the bytes of the file are."""
    if data[:2] == b'\x1f\x8b':
        decoder, pack = zlib.decompressobj(wbits=zlib.MAX_WBITS | 16), gzip_stream
    elif data[:3] == b'BZh':
        decoder, pack = bz2.BZ2Decompressor(), bz2.compress
    elif data[:6] == b'\xfd7zXZ\x00':
        decoder, pack = lzma.LZMADecompressor(lzma.FORMAT_XZ), lambda content: lzma.compress(content, lzma.FORMAT_XZ)
    else:
        return None, None
    try:
        content = decoder.decompress(data)
    except (OSError, zlib.error, lzma.LZMAError):
        return None, None  # it begins like a stream and is none
    return (content, pack) if decoder.eof and not decoder.unused_data else (None, None)


def member_without_account(data, named):
    """A member of the archive with each name of the account replaced, whether as a text, and whether packed again.

    A member that is one compressed stream (unpacked) is read in its content first. Where a name stands
    there, it is replaced as in any file (without_account), and the member is that content packed again in
    the same form; the second value then says whether the content was changed as a text. Such a member
    differs from the commit's in every byte. The content comes first because a stream can hold its content as
    it is, without compressing it: a name replaced in those bytes would leave a stream whose check sum no
    longer holds. Every other member, and a stream whose content holds no name, is read by the bytes it has."""
    content, pack = unpacked(data)
    if content is not None:
        changed, as_text = without_account(content, named)
        if changed != content:
            return pack(changed), as_text, True
    return (*without_account(data, named), False)


def account_place(data, named):
    """Where a file holds a name of the account inside a path of a home folder (`named`), in words; None if nowhere.

    The place is the line in a text, UTF-8 or UTF-16 (utf16_text), and the offset of the byte in any other
    file. A file that is one compressed stream (unpacked) and holds no name in its own bytes is read in its
    content, as the archive reads a member (member_without_account), and a place there is given as a place of
    that content. The words do not repeat the name: the name can stand there in a form in which its owner
    does not know it at once, as a short name of Windows or as escapes, and the place leads to it."""
    def place(data):
        wide = utf16_text(data)
        read = data if wide is None else wide
        found = named.search(read)
        if not found:
            return None
        if wide is None and not is_text_file(data):
            return f'at byte offset {found.start()}'
        return 'in line ' + str(read.count(b'\n', 0, found.start()) + 1)

    stored = place(data)
    if stored:
        return stored
    content = unpacked(data)[0]
    inside = None if content is None else place(content)
    return inside and inside + ' in the decompressed file'


def knowledge_archive(repository, commit, folder, name, names):
    """`<name>-knowledge.tar.xz` and `MANIFEST.md`: `canon/` and `knowledge/` of a commit, as Git stores them.

    One change is made to the members: in a member's bytes each of `names`, the account name and the name
    of the account's home folder, is replaced wherever it stands inside a path of a home folder
    (account_pattern), by `<account>` in a text and by asterisks of its length in any other file
    (without_account). A member that is one gzip, bz2 or xz stream is read in the content it unpacks to, and
    where a name is replaced there the member is that content packed again (member_without_account). No
    other compressed content is unpacked. MANIFEST.md says how far the files were read and lists the members
    that were changed, since a hash that the research stated of such a member no longer holds for it. A
    member's own path is a path inside the research's repository and is kept.
    The archive is the same for the same commit: members in Git's order, the commit's time on each, no owner,
    and a member that is packed again the same for the same content (unpacked)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / f'{name}-knowledge.tar.xz'
    stamp = commit_time(repository, commit)
    named = account_pattern(names) if names else None
    count = size = 0
    touched = []  # the members that were changed, each with whether as a text and whether it was packed again
    with lzma.open(archive, 'wb', preset=6) as packed, tarfile.open(fileobj=packed, mode='w|', format=tarfile.PAX_FORMAT) as out:
        for path, data in git_members(repository, commit, ['canon', 'knowledge']):
            changed, as_text, again = member_without_account(data, named) if named else (data, True, False)
            if changed != data:
                touched.append((path, as_text, again))
            info = tarfile.TarInfo(path)
            info.size, info.mtime, info.mode = len(changed), stamp, 0o644
            out.addfile(info, io.BytesIO(changed))
            count += 1
            size += len(changed)
    digest = sha256_file(archive)
    date = time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(stamp))
    # How far the files were read for the name. The manifest says it in either form, since what it says of the
    # files, that no such path was found or that these were changed, holds as far as the files were read.
    reading = ('The scan covered each file’s bytes. For a file consisting of a single gzip, bz2 or xz stream, '
               'it also covered the decompressed contents. It did not unpack other formats, concatenated streams '
               'or further layers of compression. Account names may remain in content the scan could not read.')
    write_text(folder / 'MANIFEST.md', '\n'.join([
        '# The knowledge archive', '',
        f'`{archive.name}` contains `canon/` and `knowledge/` from the commit below. These folders preserve the '
        'research library, records, evidence, approaches, question accounts and publications, including any '
        'accompanying reviews. This snapshot predates the edits made for the package. It excludes session '
        'transcripts and the Git history.', '',
        f'- Commit: `{commit}`', f'- Date of the commit: {date}', f'- Files: {count}',
        f'- Size unpacked: {size} bytes', f'- Size of the archive: {archive.stat().st_size} bytes',
        f'- SHA-256 of the archive: `{digest}`', '',
        ('The program masked the local account name or home folder name where it appeared in a matching '
         f'home-directory path. In UTF-8 and recognized UTF-16 text it replaced the name with `{ACCOUNT}`. '
         + ('In other files it replaced each byte of the name with an asterisk to preserve the length of the data. '
            if not all(as_text for _, as_text, _ in touched) else '')
         + ('For a single gzip, bz2 or xz stream, the program masked names in the decompressed data '
            'and compressed the result again in the same format. ' if any(again for _, _, again in touched) else '')
         + f"The last section lists the {counted(len(touched), 'file')} affected. Other paths may still refer "
         'to the original machine. ' + reading
         if touched
         else 'The archive preserves the files as committed. The scan found no home-directory path matching '
              'the local account name or the name of its home folder. ' + reading + ' Other local paths may '
              'refer to the machine where the research ran.'), '',
        '## Verifying and unpacking', '',
        'Run these commands in an empty folder containing a copy of the archive. Compare the first result with '
        'the SHA-256 above before extracting. The second command extracts `canon/` and `knowledge/` into that folder.', '',
        '```text', f'sha256sum {archive.name}', f'tar -xJf {archive.name}', '```',
        *(['', '## The changed files', '',
           'Checksums inside the archive describe the files as committed. For example, `canon/index.json` '
           'records SHA-256 hashes for Lean files and individual declarations. Masking a name changes the '
           'hash of the affected file. Check the files listed below before relying on a recorded hash.', '',
           *(f'- `{path}`' + (' (recompressed after masking ' + ('the name' if as_text else 'each byte of the name with an asterisk')
                              + ')' if again else '' if as_text else ' (each byte of the name replaced with an asterisk)')
             for path, as_text, again in touched)] if touched else []),
        '']))
    return {'archive': archive.name, 'commit': commit, 'date': date, 'files': count, 'bytes': size,
            'archive_bytes': archive.stat().st_size, 'sha256': digest, 'touched': len(touched)}


def each_member(archive, wanted=lambda name: True):
    """The members of a knowledge archive that `wanted` accepts, one at a time, as (path, bytes)."""
    with lzma.open(archive, 'rb') as packed, tarfile.open(fileobj=packed, mode='r|') as stream:
        for member in stream:
            if member.isreg() and wanted(member.name):
                yield member.name, stream.extractfile(member).read()


def archive_members(archive, wanted=lambda name: True):
    """The members of a knowledge archive that `wanted` accepts, as bytes by path."""
    return dict(each_member(archive, wanted))


def manifest_sha(manifest):
    """The SHA-256 that a knowledge archive's MANIFEST.md states."""
    found = re.search(r'SHA-256 of the archive: `([0-9a-f]{64})`', read_text(manifest))
    return found[1] if found else None


def ledger(members):
    """`ledger.json`: the research's reviewed record in time order, each line with the member it comes from.

    `members` are the archive's files under `knowledge/`, `canon/approaches/` and `canon/questions/`.
    Publications come first, in sequence. Each row identifies the source, the work published and
    the review and question decisions. For findings that name numbered proofs, the row also gives
    the versions in place when those findings were applied. For withdrawal requests, it gives the
    answers removed and those still in force after any merges. Undated snapshots of approaches
    and question accounts follow the publications."""
    import knowledge
    load = lambda name: json.loads(members[name].decode('utf-8-sig')) if name in members else {}
    events = sorted((json.loads(data.decode('utf-8-sig')) for name, data in members.items()
                     if re.fullmatch(r'knowledge/events/[^/]+\.json', name)), key=lambda event: event['sequence'])
    rows, versions = [], {'proof_versions': {}}
    aliases, active = {'question_aliases': {}}, {}
    for event in events:
        folder = 'knowledge/' + event['folder']
        # A batch may omit the publication that installed the proof under review. Track the same
        # versions as replay, including replacements within this event, before reading its findings.
        if event['kind'] in ('change', 'organization'):
            applied = load(folder + '/applied.json')
            if not applied:
                versions = None  # A missing manifest cannot establish that an initial proof survived.
            elif versions is not None:
                knowledge.record_versions(versions, event['kind'], applied, event['sequence'])
        row = {'event': event['sequence'],
               'date': time.strftime('%Y-%m-%d', time.gmtime(event['at'])) if event.get('at') else '',
               'kind': event['kind'], 'by': event.get('producer_role') or SESSION_OF.get(event['kind'], ''),
               'title': '', 'description': '', 'elements': [], 'review': '', 'contribution': '',
               'questions': [], 'record': folder}
        if event['kind'] == 'change':
            change, assessment = (load(f'{folder}/{name}.json') for name in ('change', 'assessment'))
            # A change is published with review's judgments. A question that review did not admit was not placed
            # (knowledge.change_event), and a resolution that review did not accept resolved nothing.
            # The same review can report findings on what was published before, and such a finding can reopen a
            # question (knowledge.apply_findings), as a finding of a comprehensive review does below.
            admitted = {q.get('proposal') for q in assessment.get('questions', []) if q.get('verdict') == 'admitted'}
            resolved = {r.get('proposal') for r in assessment.get('resolutions', []) if r.get('resolved')}
            # Published change.json excludes deferred resolutions. As in change_event,
            # install accepted answers before applying this publication's findings.
            cid = event.get('id') or folder.rsplit('/', 1)[-1]
            for answer in change.get('resolutions', []):
                if answer['id'] in resolved:
                    active[cid + '/' + answer['id']] = answer['question']
            row.update(title=change.get('title', ''), description=change.get('description', ''),
                       elements=applied.get('added', []) + applied.get('replaced', []),
                       review=assessment.get('reason', ''), contribution=assessment.get('contribution', ''),
                       questions=[f"proposed {q['id']}: {q.get('statement', '')}" for q in change.get('questions', [])
                                  if q['id'] in admitted]
                       + [f"resolves {r.get('question', '')}" for r in change.get('resolutions', [])
                          if r.get('id') in resolved]
                       + [f'reopens {q}' for f in assessment.get('findings', []) for q in f.get('reopens', {})]
                       + [f'withdraws {q}' for f in assessment.get('findings', []) for q in f.get('withdraws', [])],
                       record=folder + '/change.json')
        elif event['kind'] == 'review':
            assessment = load(folder + '/assessment.json')
            findings = assessment.get('findings', [])
            row.update(title='A comprehensive review', review=' '.join(f.get('reason', '') for f in findings),
                       elements=sorted({name for f in findings for name in f.get('invalidates', []) + f.get('validates', [])}),
                       questions=[f'reopens {q}' for f in findings for q in f.get('reopens', {})]
                       + [f'withdraws {q}' for f in findings for q in f.get('withdraws', [])],
                       record=folder + '/assessment.json')
        elif event['kind'] == 'organization' and event.get('source') == 'operator':
            # Descriptions of modules and folders that the operator published (the runner's describe command).
            # Its event has the kind of an organization and `source: operator`; its own record is
            # descriptions.json.
            data = load(folder + '/descriptions.json')
            row.update(kind='descriptions', by='operator', title='Descriptions of modules and folders published '
                       'by the operator', description=data.get('reason', ''), record=folder + '/descriptions.json')
        elif event['kind'] == 'organization':
            data = load(folder + '/organization.json')
            for merge in data.get('merge_questions', []):
                knowledge.merge_question(aliases, merge)
            row.update(title=data['title'], description=data['description'], elements=applied.get('added', []),
                       questions=[f"merges {m['from']} into {m['into']}" for m in data.get('merge_questions', [])],
                       record=folder + '/organization.json')
        elif event['kind'] == 'questions':
            data = load(folder + '/questions.json')
            row.update(title='Questions placed by the operator', description=data.get('reason', ''),
                       questions=[f"{q['id']}: {q.get('statement', '')}" for q in data.get('questions', [])],
                       record=folder + '/questions.json')
        if event['kind'] in ('change', 'review'):
            # A merge or a second answer can precede this batch. Give both readers
            # the actual withdrawals and the answers left on each surviving question.
            withdrawn = {rid for f in assessment.get('findings', []) for rid in knowledge.withdrawal_ids(f)}
            if withdrawn:
                effects = {}
                for rid in sorted(withdrawn.intersection(active)):
                    qid = knowledge.canonical_question(aliases, active.pop(rid))
                    effects.setdefault(qid, {'withdrawn': [], 'remaining': []})['withdrawn'].append(rid)
                for rid, original in active.items():
                    qid = knowledge.canonical_question(aliases, original)
                    if qid in effects:
                        effects[qid]['remaining'].append(rid)
                row['resolution_effects'] = effects
        if versions is not None and event['kind'] in ('change', 'review'):
            # A candidate's installation can be checked directly in this change's applied.json.
            numbered = {name: knowledge.proof_version(versions, name) for finding in assessment.get('findings', [])
                        for name, version in finding.get('proof_versions', {}).items() if type(version) is int}
            if numbered:
                row['versions_at_publication'] = numbered
        rows.append(row)
    number = max((row['event'] for row in rows), default=0)
    # The lines after the events, in their order: what stands under the canon's approaches, whether or not its
    # statement is settled, and the questions. Each with its kind and, for an approach, the folder of its statement.
    after = [(name, kind, PurePosixPath(name[len(prefix):]).parent)
             for prefix, kind in (('canon/approaches/', 'approach'), ('canon/questions/', 'question'))
             for name in sorted(members) if name.startswith(prefix) and name.endswith('.md')]
    for name, kind, statement in after:
        number += 1
        text = members[name].decode('utf-8-sig').replace('\r\n', '\n')
        stem = PurePosixPath(name).stem
        title = re.search(r'^title:\s*(.*)$', text, re.M)
        rows.append({'event': number, 'date': '', 'kind': kind, 'by': '',
                     'title': title[1].strip() if kind == 'approach' and title else stem,
                     'elements': [path_name(statement)] if kind == 'approach' else [],
                     'review': '', 'contribution': '', 'questions': [stem] if kind == 'question' else [],
                     'record': name})
    return rows


def parent_folders(name):
    """Archive path prefixes ending at a directory separator, including the trailing slash."""
    return (name[:match.end()] for match in re.finditer('/', name))


def event_members(rows, names):
    """Group archive paths by event, preserving archive order within each publication."""
    folders, pointed = {}, {}
    for row in rows:
        if row['kind'] in ('approach', 'question'):
            pointed[row['event']] = [row['record']]
        else:
            folder = row['record'].rsplit('/', 1)[0] + '/'
            pointed[row['event']] = folders.setdefault(folder, [])
    for name in names:
        for folder in parent_folders(name):
            if folder in folders:
                folders[folder].append(name)
    return pointed


# What the research's own words for a publication's source are, where the event does not carry one.
SESSION_OF = {'organization': 'organizer', 'questions': 'operator', 'review': 'review'}
# An entry of the history is two to four sentences, and an item of its list one clause. A longer entry retells
# the mathematics of its elements and is harder to read than the records it condenses, so the program refuses
# an entry beyond these bounds.
HISTORY_TEXT_WORDS, HISTORY_ITEM_WORDS = 120, 30
PUBLICATION = {'change': 'change', 'review': 'review of published proofs', 'organization': 'organization of the library',
               'questions': 'questions placed by the operator',
               'descriptions': 'descriptions of modules and folders published by the operator'}


def entry_problems(event, text, groups):
    """Where an entry of the history has not the form the timeline carries: its length and the shape of its list."""
    problems = []
    words = len(text.split())
    if words > HISTORY_TEXT_WORDS:
        problems.append(f'The `text` for event {event} has {words} words. Shorten it to at most {HISTORY_TEXT_WORDS} words.')
    if not isinstance(groups, list) or not all(
            isinstance(group, dict) and isinstance(group.get('group', ''), str) and isinstance(group.get('items'), list)
            and group['items'] and all(isinstance(item, str) and item.strip() for item in group['items'])
            for group in groups):
        return problems + [f'Event {event}: use an array of groups for "list". Give each group a name in "group" '
                           'and a nonempty array of strings in "items". You can leave the name empty for a single '
                           'group of elements with no question list.']
    long = [item for group in groups for item in group['items'] if len(item.split()) > HISTORY_ITEM_WORDS]
    if long:
        problems.append(f"Event {event} has {counted(len(long), 'item')} of more than {HISTORY_ITEM_WORDS} words. "
                        'Keep the Lean name or question ID in backticks, followed by a colon and one short clause.')
    return problems


def timeline(entries, title):
    """`timeline.md` from the entries: one heading for each, so that a date or a publication is found at a glance.

    A publication's heading carries its number in the order of the research, its date and its kind. Under
    the heading come the summary, any lists of elements or questions, and the path to the record."""
    lines = [f'# Research timeline for `{title}`', '',
             'This timeline follows the investigation, including work outside the proof presented in `lean/`. '
             'Each entry points to a record in the research archive. A declaration '
             'mentioned in an early entry may have changed names or disappeared by the time of the archive.', '',
             '## How to read the timeline', '',
             'A **publication** is a change to the shared library or its records. Publications appear in '
             'order, with dates where available. The sections on approaches and questions describe what '
             'the researchers had tried and understood by the time of the archive. Their order does not '
             'tell you when the discoveries were made.', '',
             'To open a record, follow [the archive instructions](../knowledge/MANIFEST.md) to unpack '
             'the `.tar.xz` file in `knowledge/`. For a publication, read the other files alongside the '
             'record to see what the researchers proposed, reviewed or changed.', '',
             '### Checking the effect of a review', '',
             'Only part of a proposal may have entered the library. For a reviewed change, compare '
             '`assessment.json` with `applied.json` to see what the reviewer approved and what the '
             'program installed or deferred.', '',
             'A reviewer can report a defect without withdrawing confirmation of a proof. A change of verdict '
             'applies only to the proof examined. A later proof under the same name keeps its own verdict.', '',
             'To check a request to change a verdict, look up the declaration in the finding’s '
             '`proof_versions` field in `assessment.json`. Follow the `applied.json` files in publication order up to and '
             'including the event that reported the finding. Include transfers under `retired` when an '
             'organizer moved a proof to another name. Updating a reference alone leaves the proof version unchanged.', '',
             '* A positive number identifies the publication that installed the proof under that name. Zero means '
             'the initial proof. The request applied only if that version remained in place after any '
             'replacements in the same publication.',
             '* For `candidate`, the request applied only if this change installed the proposed proof. '
             'Look for the name under `added` or `replaced` in `applied.json`.', '',
             'For a question, follow its answers in publication order. Match each resolution’s `id` in '
             '`change.json` to `proposal` in the resolutions in `assessment.json`. Count the answer if '
             '`resolved` is true. After a merge in `organization.json`, answers to either question count '
             'for the one that survived.', '',
             'In each finding in `assessment.json`, `withdraws` lists individual answer IDs. In `reopens`, '
             'look under each question ID for the list of answer IDs the reviewer asked to withdraw. '
             'Each answer ID has the form `<change ID>/<resolution ID>`. Remove only the listed answers '
             'still in force. A question reopens when it loses its last active answer. The question about '
             'the whole problem, `q0`, depends instead on whether a formal proof settles the original '
             'proposition or its negation.', '']
    parts = ((tuple(PUBLICATION), 'Publications'), (('approach',), 'Approaches to individual statements'),
             (('question',), 'What the researchers learned about each question'))
    for kinds, heading in parts:
        chosen = [entry for entry in sorted(entries, key=lambda entry: entry['event']) if entry['kind'] in kinds]
        if not chosen:
            continue
        lines += ['## ' + heading, '']
        for entry in chosen:
            if entry['kind'] in PUBLICATION:
                head = ' \u00b7 '.join(part for part in (str(entry['event']), entry['date'], PUBLICATION[entry['kind']])
                                      if part)
            elif entry['kind'] == 'approach':
                head = '`' + (entry.get('elements') or [''])[0] + '`: ' + ' '.join(entry.get('title', '').split())
            else:
                head = 'Question `' + PurePosixPath(entry['record']).stem + '`'
            lines += ['### ' + head, '', ' '.join(entry['text'].split()), '']
            for group in entry.get('list') or []:
                items = ['- ' + ' '.join(item.split()) for item in group['items']]
                named = ' '.join(group.get('group', '').split())
                lines += (['- **' + named + '**'] + ['  ' + item for item in items]) if named else items
            if entry.get('list'):
                lines.append('')
            lines += [f"Record: `{entry['record']}`", '']
    return '\n'.join(lines)


# ----------------------------------------------------------------------------- stage 5: the documents

def fill(text, facts):
    """A text with every `{{facts.<key>}}` replaced; returns (text, the keys that `facts` does not have)."""
    missing = []

    def value(match):
        if match[1] not in facts:
            missing.append(match[1])
            return match[0]
        return str(facts[match[1]])

    return re.sub(r'\{\{facts\.([A-Za-z0-9_]+)\}\}', value, text), sorted(set(missing))


def registry_sources(path):
    """How many sources `formalization.yaml` names; the registry asks for one at the least."""
    import yaml
    return len(yaml.safe_load(read_text(path))['sources'])


def package_facts(package, name, library, root, main, index, freeze, archive, timeline_entries, correspondence, cited,
                  title, toolchain, requires, models, sessions, commit):
    """`facts.json`: every figure of the documents, read from the finished products."""
    package = Path(package)
    modules = [path for relative, path in files_under(package / 'lean' / library).items() if relative.endswith('.lean')]
    top = package / 'lean' / (library + '.lean')
    modules += [top] if top.is_file() else []
    # The short dependency list in "requires" omits inherited packages.
    local = package / 'lean' / 'local-packages'
    bundled = sorted(p.name for p in local.iterdir() if p.is_dir()) if local.is_dir() else []
    entries = index['entries']
    statements = correspondence['statements']
    earlier = [f"`{name}` ({', '.join(entries[name]['axioms']) or 'none'})"
               for name, used in freeze['axioms'].items() if set(used) != set(entries[name]['axioms'])]
    warning = ('The index before the package build reported different axioms for ' + ', '.join(earlier)
               + '. The two builds may have used different versions of a dependency.') if earlier else ''
    return {'name': name, 'title': plain(title), 'library': library, 'root': root, 'main': main,
            'toolchain': toolchain, 'requires': requires, 'bundled': ', '.join(bundled), 'pinned_commit': commit,
            'modules': len(modules), 'lines': sum(len(read_text(path).splitlines()) for path in modules),
            'declarations': len(entries), 'theorems': sum(e['kind'] == 'theorem' for e in entries.values()),
            'definitions': sum(e['kind'] != 'theorem' for e in entries.values()),
            'records': sum(relative.endswith('.md') for relative in files_under(package / 'records')),
            'sources': len(bibliography_keys(read_text(package / 'records' / 'bibliography.bib'))),
            'registry_sources': registry_sources(package / 'lean' / 'formalization.yaml'),
            'compared': ', '.join(f'`{name}`' for name in freeze['compared']),
            'axioms_root': ', '.join(freeze['axioms'][root]) or 'none',
            'axioms_main': ', '.join(freeze['axioms'][main]) or 'none',
            'axiom_warning': warning,
            'timeline_entries': len(timeline_entries),
            'publications': sum(entry['kind'] in PUBLICATION for entry in timeline_entries),
            'archive': archive['archive'], 'archive_files': archive['files'], 'archive_bytes': archive['archive_bytes'],
            'archive_sha256': archive['sha256'],
            'statements': len(statements), 'cited_proved': len(cited),
            'statements_differing': sum(row['comparison']['verdict'] == 'differs' for row in statements),
            'statements_uncompared': sum(row['comparison']['verdict'] == 'not compared' for row in statements),
            'models': ', '.join(models), 'sessions': sessions}


def provenance(registry, path):
    """What the README says of where the result comes from.

    The two texts are the selection's; the sources and the earlier formalisations are read from the
    frozen `formalization.yaml`, so the README lists them as the registry's file does."""
    import yaml
    data = yaml.safe_load(read_text(path))
    return {'settles': registry['settles'], 'novelty': registry['novelty'], 'origin': registry['origin'],
            'sources': data['sources'], 'related': data['related_formalizations']}


def provenance_lines(given):
    """The part of the README that says whose question the result settles, what was known, and from which works."""
    recorded = {'original': 'The AI session that chose the proof used the label `original` because the research '
                            'records did not establish prior publication. In `lean/formalization.yaml`, the entry '
                            'of type `original-proof` under `sources` includes the session’s account of earlier work. '
                            'Neither label establishes priority.',
                'source-based': 'The AI session that chose the proof used the label `source-based` because the '
                                'research records established prior publication. The label can apply even if the '
                                'proof is new.'}
    relation = {'formalizes': 'The library formalizes the proof in this work.',
                'adapts': 'The library adapts the proof in this work to change or extend its result.',
                'independently-proves': 'This work proves the same result. The library gives an independent proof.',
                'background': 'The AI session cited this work for the problem statement or for context.'}
    lines = ['### Where the result comes from', '', given['settles'].strip(), '',
             recorded[given['origin']] + ' ' + given['novelty'].strip(), '']
    works = [source for source in given['sources'] if source.get('type') != 'original-proof']
    if works:
        lines += ['The list below comes from `lean/formalization.yaml`, the file prepared for the formal-proof '
                  'registry. The AI session described how the proof it chose relates to earlier work. Later edits '
                  'may have changed that argument, so check the descriptions against the final proof. The list '
                  'can also include a work cited in the final record of the original proposition.', '',
                  'The identifier in parentheses is a DOI, arXiv number or web address when available. '
                  'Otherwise it is the key in `records/bibliography.bib`.', '']
        for source in works:
            # A name can hold a comma itself, as `Gauss, Carl Friedrich` does. Such names are parted by semicolons.
            names = source.get('authors') or []
            head = source['title'] + (', ' + ('; ' if any(',' in name for name in names) else ', ').join(names)
                                      if names else '')
            parts = [head + (f" ({source['id']})" if source.get('id') else '') + '.',
                     relation.get(source.get('relationship'), ''), (source.get('note') or '').strip()]
            lines.append('- ' + ' '.join(part for part in parts if part))
        lines.append('')
    else:
        lines += ['`lean/formalization.yaml` lists no external work as a source of the result.', '']
    if given['related']:
        lines += ['The research records identify these earlier formal proofs of all or part of the result.', '']
        lines += ['- ' + ' '.join(part for part in (item['id'] + '.', (item.get('note') or '').strip()) if part)
                  for item in given['related']]
        lines.append('')
    else:
        lines += ['The registry file lists no earlier formal proof. The packaging run conducted no separate '
                  'search for earlier formal proofs.', '']
    return lines


def import_check(root, library):
    return (f"The program used the research repository’s first commit to identify the module that stated `{root}`. "
            f"It followed that module’s direct and indirect imports within `{library}`. "
            "Each imported file in `lean/` matches its version in that commit after line-ending normalization. "
            "This comparison excludes external dependencies.")


def readme_text(facts, root_words, root_statement, main_statement, outline, obtained, check_output, config, licence,
                fails, cited_rows, origin, instances=(), not_done=()):
    """`README.md` of a package. The two prose sections come from a session of the documents stage. The result in
    words and the texts of `origin` come from earlier stages, and the notes of a review by a person from the
    configuration. Every other sentence is the program's.

    `root_words` is the result in words: the selection's sentence and, where the record of the root has a
    statement, the proposition as that record states it (finalize.Run.documents). `origin` is what `provenance`
    returns; its texts are the selection's and stand under the result.
    `instances` are proposed specializations carried into the correspondence file from the draft. `not_done` are the checks of the run that were not made, each
    in a sentence."""
    review = config['human_review']
    human = ('The configuration records no human review of the proof or human comparison of the Lean '
             'statement with the original question.'
             if review['status'] == 'none' else
             f"Human review recorded in the configuration: {review['status']}"
             + (', by ' + ', '.join(review['reviewers']) if review['reviewers'] else '') + '.'
             + (' ' + review['notes'].strip() if review['notes'].strip() else ''))
    same = facts['main'] == facts['root']
    lines = [f"# {facts['title']}", '']
    if config['authors']:
        lines += [', '.join(author['name'] for author in config['authors']), '']
    role = 'the main theorem' if same else 'theorem'
    lines += ['## The result', '', root_words.strip(), '',
              f"In the `{facts['library']}` library, {role} `{facts['root']}` states the proposition originally posed in Lean.", '',
              '```lean', root_statement, '```', '']
    if not same:
        lines += [f"The main theorem of the paper is `{facts['main']}`.", '',
                  '```lean', main_statement, '```', '']
    lines += provenance_lines(origin)
    lines += ['## Outline of the proof', '', outline.strip(), '',
              '## How the result was obtained', '', obtained.strip(), '',
              '## What is in this folder', '',
              f"- `lean/` contains the library `{facts['library']}`, its build files, `Check.lean`, "
              '`Challenge.lean` and `Solution.lean`. The same folder holds the comparator configuration '
              'in `comparator.json` and the registry metadata in `formalization.yaml`.',
              *([f"- `lean/local-packages/` contains the Lean sources and Lake configuration for {facts['bundled']}. "
                 "The library counts below exclude these dependencies."]
                if facts.get('bundled') else []),
              f"- `records/` contains one record per public declaration of `{facts['library']}` "
              'and `bibliography.bib`. For research files named '
              'under `evidence/`, look in `canon/evidence/` in the knowledge archive. Check the archived version '
              'before applying it to a proof edited for this package.',
              '- `dependency-map/` contains the [dependency map](dependency-map/dependency_map.html). Open the '
              f"downloaded HTML file in a browser. The map follows the dependencies of `{facts['root']}` in "
              'the library shipped in `lean/`. It can include alternative proofs and does not show the research review history.',
              '- `paper/`: [the paper](paper/paper.pdf), its source, and `correspondence.json`, which names the '
              'declaration behind each numbered statement.',
              '- `history/`: [the timeline of the research](history/timeline.md), '
              f"{counted(facts['timeline_entries'], 'entry', 'entries')}.",
              f"- `knowledge/` contains the research archive `{facts['archive']}` "
              f"({counted(facts['archive_files'], 'file')}), with [its manifest](knowledge/MANIFEST.md).",
              '- `MANIFEST.sha256`: the SHA-256 of every other file of this folder.', '',
              '## What was checked, and what was not', '',
              'The build and statement checks below apply to the library in this package. The research '
              'reviews concern the arguments the reviewers saw at the time. The proofs may have changed '
              'since then.', '',
              '### The Lean library', '',
              f"- Lean compiled the library with `lake build` on {release_of(facts['toolchain'])}"
              + (f" with {facts['requires']}" if facts['requires'] else '') + ': '
              f"{counted(facts['modules'], 'module')}, {counted(facts['lines'], 'line')}, "
              f"{counted(facts['declarations'], 'public declaration')}.",
              f"- Lean reports the following axioms for `{facts['root']}`: {facts['axioms_root']}."
              + ('' if same else f" For `{facts['main']}`: {facts['axioms_main']}."),
              *(['- ' + facts['axiom_warning']] if facts.get('axiom_warning') else []),
              '- ' + import_check(facts['root'], facts['library'])
              + ' The module that stated the original '
              'proposition could itself change as the proof developed.',
              f"- For {facts['compared']}, the program compared the statements in `Challenge.lean` with those in the "
              'library after Lean interpreted them. `Check.lean` can print a theorem and '
              'its axioms even if the theorem was outside this comparison.',
              f"- `{facts['root']}` has the same elaborated Lean statement as when the research began. This check does "
              'not establish that the Lean formulation expresses the intended question in words. The AI '
              'session that chose the proof assessed that separately in `lean/formalization.yaml` under `fidelity`.',
              *([] if same else [f"- To check whether the proof of `{facts['root']}` uses the library’s main theorem, "
                                f"`{facts['main']}`, follow the argument in the Lean files. The dependency map also "
                                'shows references in statements, so a path alone cannot establish that one proof uses another.']),
              '', '### Records and paper', '',
              f"- The library `{facts['library']}` has a written record for each public declaration "
              f"({counted(facts['records'], 'record')}). "
              'The program assigned each rewritten record to an independent AI reader for comparison with '
              'the Lean argument. A record carried over unchanged may have had no such comparison. A later '
              'edit to a citation can also fall outside the comparison.',
              f"- The paper contains {counted(facts['statements'], 'numbered statement')}. "
              'For each one, `paper/correspondence.json` identifies the corresponding Lean declaration and '
              'marks the comparison as `same`, `differs` or `not compared`.'
              + (f" The comparison found differences in {counted(facts['statements_differing'], 'statement')}."
                 if facts['statements_differing'] else '')
              + (f" The file marks {counted(facts['statements_uncompared'], 'statement')} as `not compared`."
                 if facts.get('statements_uncompared') else ''),
              '', '### Review and verification', '',
              '- The research used do-math to coordinate AI researchers and reviewers. Reviewers could confirm '
              'that a proof was correct under its stated premises and still withhold acceptance while seeking '
              'a simpler argument. A proof could settle a statement only if the proof was accepted and '
              'all its premises from the research library were settled. Organizers could add '
              'complete Lean proofs without that review.',
              '- The research reviews do not cover subsequent changes such as simplifying a proof, deriving the original '
              'proposition from another theorem or adding lemmas for the paper.',
              f"- Models recorded for package work before the README and visitor review: {facts['models']}.",
              f"- {human}",
              '- The packaging program did not independently replay the proofs. Compilation and the reported '
              'axioms alone cannot rule out code or settings that bypass kernel checking.',
              '- The program checked the format of the classification codes in `lean/formalization.yaml`. '
              'It did not check them against the registry’s lists or run the registry verifier or Lean comparator.',
              *(['- The following checks were skipped because a safeguard stopped every attempt.',
                 *['  - ' + what for what in not_done]] if not_done else []), '',
              '## Building', '',
              f"The library is built with {release_of(facts['toolchain'])}"
              + (f" and {facts['requires']}" if facts['requires'] else '') + '. Install elan, Lean’s '
              'toolchain manager, following Lean’s installation instructions. It reads '
              '`lean/lean-toolchain`, fetches that release and provides the command `lake`. Open a terminal '
              'in the unpacked `lean/` folder and run these commands. The build may need network access '
              'to obtain dependencies.', '',
              '```text', 'lake build', 'lake env lean Check.lean', '```', '',
              'The first command builds the library, `Challenge.lean` and `Solution.lean`. Expect `sorry` warnings in '
              '`Challenge.lean`, which deliberately leaves proofs open for comparison. The library itself must '
              'contain no unfinished proofs.', '',
              f"The second command prints the statement of `{facts['root']}` and the axioms it uses."
              + ('' if same else f" It does the same for `{facts['main']}`.")
              + ' Here is the output recorded when the package was built.', '',
              '```text', check_output.strip(), '```', '',
              '## Checking the paper against the library', '',
              'Look up a numbered statement in `paper/correspondence.json`. Compare the paper’s wording with '
              'the Lean declaration and any statement in words from the records. A `same` verdict means the '
              'reader judged that the statement matches the declaration and includes any required direct citation. '
              'For `differs`, read the reported difference. A `not compared` entry means there is no verdict '
              'for the statement in the final manuscript. Even an unchanged theorem can mean something '
              'different after a definition changes.', '',
              'Check that the proof establishes the full claim. A `record_disagreement` concerns the written '
              'record and can appear even when the paper states the theorem correctly.', '',
              'For a numbered statement, `cited` identifies any source the plan calls for in place of a proof. '
              'The `instances` list records proposed applications of general theorems.'
              + (' The following declarations are marked for citation: '
                 + ', '.join(f'`{name}`' for name in cited_rows) + '.' if cited_rows else '')
              + (' The draft proposed specializations for '
                 + ', '.join(f"`{entry['element']}`" for entry in instances) + '.' if instances else '')
              + (' The library proves the corresponding statements in Lean.' if cited_rows or instances else ''), '',
              'For a numbered result the draft proposed to prove by specialization, look under `instance_of` '
              'for the source and passage. Its `key_cited` field says whether the section containing the proof '
              'cites that source. The separate `instances` list can also include unnumbered results. '
              'Check which results the paper actually cites and how it verifies the hypotheses of any general '
              'theorem it applies. Consult the records for the passages the source readers could verify.', '',
              '## The licence', '',
              f'The project licence is {licence}. See [LICENSE](LICENSE) for the full text.'
              + (' Bundled libraries may have separate terms. Check the licence and notice files in each '
                 'directory under `lean/local-packages/` and consult the original source for any missing terms.'
                 if facts.get('bundled') else ''), '',
              '## The registry', '',
              'The do-math packaging command prepared these files locally. It did not submit them.', '',
              f"The files in `lean/` are intended for a formal-proof registry that runs Lean’s comparator. "
              f"The comparison list in `comparator.json` is {facts['compared']}. "
              'A submission requires a separate repository with the package contents at its root '
              'and `lean` as the project directory.']
    if not config['authors']:
        lines += ['`lean/formalization.yaml` names no author and no responsible maintainer, though the registry requires both.']
    lines += [rule + '.' for rule in fails]
    return '\n'.join(lines) + '\n'


def said(text, length=None):
    """A text on one line; where a `length` is given and the text is longer, it is cut at a word.

    What the run leaves for the user to judge, a paper finding or a finding of the package's reader, is
    written without a length (closed_lines, finding_lines): the log of the paper command and the findings go with
    the work folder at the end of the run, and decisions.md and report.md are then the only place that has them."""
    text = ' '.join(str(text).split())
    return text if length is None or len(text) <= length else text[:length].rsplit(' ', 1)[0] + ' ...'


def sentence(text):
    """A text on one line that ends as a sentence does: a full stop is added where it ends without one.

    A line of decisions.md gives what a session wrote in a sentence, such as what a passage asserts, and goes on
    with a sentence of the program (closed_lines). Nothing holds the session to a full stop at the end, and without
    one the two sentences read as one. A text ends as a sentence when a full stop, a question mark or an
    exclamation mark is its last character, or the last before a closing quotation mark or bracket."""
    text = said(text)
    return text if text.rstrip('"\')]').endswith(('.', '?', '!')) else text + '.'


def finding_lines(findings):
    """What the reader of the package found, one line for each: the file, the passage, and the problem, each whole."""
    return [f"- {finding['file']}" + (f", at \"{said(finding['quote'])}\"" if finding['quote'].strip() else '')
            + f": {said(finding['problem'])}" for finding in findings]


def closed_lines(closed):
    """What the paper command closed without a person, one line for each, as `decisions.md` has it."""

    lines = []
    for entry in closed:
        if entry['kind'] in ('removed', 'uncovered'):
            quote = f"“{said(entry['quote'])}” (from {entry.get('where') or 'the manuscript'})"
            if entry['kind'] == 'removed':
                result = f"The removal check found no match in the running text for {quote}."
            else:
                result = f"The comparison after a typesetting repair flagged {quote}. This finding remains unresolved."
            details = [result]
            if entry.get('asserts'):
                details.append(sentence(f'The comparison identified the claim as "{said(entry["asserts"])}"'))
            elif not entry.get('source'):
                details.append('The comparison did not specify the claim.')
            if entry.get('source'):
                details.append(f"The comparison found no support in the supplied evidence for the attribution to `{entry['source']}`.")
            elif entry.get('nearest'):
                details.append(f"The nearest declaration was `{entry['nearest']}`.")
            details.append(said(entry.get('difference', '')))
            lines.append('- ' + ' '.join(details).rstrip())
        elif entry['kind'] == 'restated':
            after = 'found that the revised statement matches the declaration.' if entry['verdict'] == 'same' else \
                'still found a difference: ' + said(entry.get('difference_after', '')) if entry['verdict'] == 'differs' \
                else 'was not made.'
            lines.append(f"- {entry['number']} (`{entry['label']}`) was restated to match `{entry['element']}`. "
                         f"Original wording: \"{said(entry['before'])}\" Reported difference: "
                         f"{sentence(entry['difference'])} Revised wording: \"{said(entry['after'])}\" The comparison after the "
                         f'restatement {after}')
        elif entry['kind'] == 'differs':
            lines.append(f"- In the final manuscript, {entry['number']} (`{entry['label']}`) differs "
                         f"from `{entry['element']}`. {said(entry['difference'])}")
        else:
            lines.append(f"- A line of the typeset paper is wider than the text block: {said(entry.get('problem', ''))}")
    return lines


def manifest_text(package):
    """`MANIFEST.sha256`: the SHA-256 and the path of every other file of a package."""
    return ''.join(f'{sha256_file(path)}  {relative}\n' for relative, path in files_under(package).items()
                   if relative != 'MANIFEST.sha256')


# ----------------------------------------------------------------------------- stage 6: the stand-alone check

WRITTEN = ('README.md', 'MANIFEST.sha256', 'knowledge/MANIFEST.md', 'history/timeline.md', 'lean/lean-toolchain',
           'lean/lakefile.toml', 'lean/lake-manifest.json', 'lean/Check.lean', 'lean/Challenge.lean',
           'lean/Solution.lean', 'lean/comparator.json', 'lean/formalization.yaml', 'paper/paper.tex',
           'paper/references.bib', 'paper/correspondence.json')


def unresolved_links(text, folder, package):
    """The relative links of a Markdown or HTML text that do not resolve inside a package; `folder` is where the text stands.

    A link in Markdown's form is looked for outside formulas and code (FORMULA_OR_CODE)."""
    package, broken = Path(package).resolve(), []
    for target in MARKDOWN_LINK.findall(FORMULA_OR_CODE.sub(' ', text)) + HTML_LINK.findall(text):
        target = target.split('#')[0].split('?')[0]
        if not target or re.match(r'[A-Za-z][A-Za-z0-9+.-]*:', target) or target.startswith('//'):
            continue
        try:
            resolved = (Path(folder) / unquote(target, errors='strict')).resolve()
        except (OSError, ValueError):
            broken.append(target)
            continue
        if not resolved.is_relative_to(package) or not resolved.exists():
            broken.append(target)
    return broken


def standalone_problems(package, work, names, freeze):
    """The final check of a package, made once: it stands alone and is what the freeze hashed.

    Every relative link of its Markdown and HTML resolves inside it; no file and no member of the
    archive holds one of `names`, the account name and the name of the account's home folder, inside a
    path of a home folder (account_pattern), and a problem of this kind says where (account_place). A
    file or a member is read for this by its bytes, and one that is a gzip, bz2 or xz stream in the
    content it unpacks to as well, as the archive reads a member; no other compressed content is
    unpacked. No document the pipeline wrote holds a drive path or the work folder's path; every text
    file ends its lines with LF; `lean/` and `records/` have the hashes of the freeze; every line of
    `MANIFEST.sha256` holds and every other file has a line.

    A text file is a file that is UTF-8 and holds no NUL byte. The archive and the typeset paper are
    not, so the members of the archive, which are the research's own bytes, are not read for their line endings."""
    package = Path(package).resolve()
    files = files_under(package)
    problems = []
    for relative, path in files.items():
        if relative.endswith(('.md', '.html', '.htm')):
            text = path.read_text(encoding='utf-8', errors='replace')
            problems += [f'{relative}: the link {target} does not resolve inside the package'
                         for target in unresolved_links(text, path.parent, package)]
    named = account_pattern(names) if names else None
    held = 'the local account name or home folder name in a home-directory path'
    for relative, path in files.items():
        # The XZ archive is binary. Its members retain the research files' line endings.
        if relative.endswith('-knowledge.tar.xz'):
            if named:
                for name, data in each_member(path):
                    place = account_place(data, named)
                    if place:
                        problems.append(f'{relative}: the member {name} holds {held}, {place}')
            continue
        data = path.read_bytes()
        if named:
            place = account_place(data, named)
            if place:
                problems.append(f'{relative} holds {held}, {place}')
        if b'\r' in data and is_text_file(data):
            problems.append(f'{relative} has line endings other than LF')
    places = [str(Path(work).resolve()), Path(work).resolve().as_posix()]
    for relative in WRITTEN:
        if relative not in files:
            continue
        text = files[relative].read_text(encoding='utf-8', errors='replace')
        escaping = relative.endswith(('.md', '.tex', '.bib', '.json', '.yaml', '.lean'))
        found = (DRIVE_PATH_IN_MARKUP if escaping else DRIVE_PATH).search(text)
        if found:
            # The line, and the path with what follows it on that line: the user reads there what wrote the path.
            line = text.count('\n', 0, found.start()) + 1
            rest = text[found.start():].split('\n', 1)[0]
            problems.append(f'{relative} holds a drive path in line {line}: {rest!r}')
        if any(place in text for place in places):
            problems.append(f"{relative} holds the work folder's path")
    now = freeze_hashes(package)
    for name in ('lean', 'records'):
        if now['folders'][name] != freeze['folders'][name]:
            changed = sorted(key for key in set(now['files']) | set(freeze['files']) if key.startswith(name + '/')
                             and now['files'].get(key) != freeze['files'].get(key))
            problems.append(f'{name}/ differs from the frozen version: ' + ', '.join(changed))
    listed = set()
    manifest = package / 'MANIFEST.sha256'
    if not manifest.is_file():
        problems.append('MANIFEST.sha256 is missing')
    for line in read_text(manifest).splitlines() if manifest.is_file() else []:
        digest, _, relative = line.partition('  ')
        listed.add(relative)
        if relative not in files:
            problems.append(f'MANIFEST.sha256 lists {relative}, which the package does not have')
        elif sha256_file(files[relative]) != digest:
            problems.append(f'The checksum for {relative} differs from the one in MANIFEST.sha256')
    problems += [f'MANIFEST.sha256 has no line for {relative}' for relative in files
                 if relative not in listed and relative != 'MANIFEST.sha256']
    return problems


def account_words(package, names):
    """The files of a package that hold one of `names` as a word by itself, for the report of the run.

    The names are the account name and the name of the account's home folder (account_names). The final
    check does not stop for these files, because such a word need not be the name (account_pattern); the
    user judges each. The word is a name with no letter and no digit beside it, so `pat` is not found in
    "path". The archive is read by its members, and a member is given after the archive. Each is read as the
    final check reads it (account_place): a text in UTF-16, which has a NUL byte after every ASCII character, in
    its text (utf16_text), and a file or a member that is one gzip, bz2 or xz stream in the content it unpacks to
    as well (unpacked)."""
    word = re.compile(rb'(?<![A-Za-z0-9])(?:' + b'|'.join(re.escape(name.encode('utf-8')) for name in names)
                      + rb')(?![A-Za-z0-9])')
    holds = lambda data: any(word.search(utf16_text(form) or form) for form in (data, unpacked(data)[0]) if form)
    found = []
    for relative, path in files_under(package).items():
        if relative.endswith('-knowledge.tar.xz'):
            found += [f'{relative}, member {name}' for name, data in each_member(path) if holds(data)]
        elif holds(path.read_bytes()):
            found.append(relative)
    return found


def add_solved_entry(readme, name, entry):
    """Add one entry under "Solved problems" in the repository's README, creating the section when it is absent.

    The entry is one list item. An entry for the same package is not added twice. The file is the
    repository's and keeps the line endings it has: a checkout on Windows can give it CRLF."""
    readme = Path(readme)
    raw = readme.read_bytes().decode('utf-8-sig') if readme.is_file() else ''
    text = raw.replace('\r\n', '\n')
    write = lambda new: write_file(readme, new.replace('\n', '\r\n') if '\r\n' in raw else new)
    if f'(solved/{name}/README.md)' in text:
        return False
    lines = text.split('\n')
    heading = next((i for i, line in enumerate(lines) if re.fullmatch(r'#+\s*Solved problems\s*', line)), None)
    if heading is None:
        body = text.rstrip('\n')
        write((body + '\n\n' if body else '') + '## Solved problems\n\n' + entry + '\n')
        return True
    level = len(lines[heading]) - len(lines[heading].lstrip('#'))
    end = next((i for i in range(heading + 1, len(lines)) if re.match(r'#{1,' + str(level) + r'}\s', lines[i])), len(lines))
    while end > heading + 1 and not lines[end - 1].strip():
        end -= 1
    blank = [''] if end == heading + 1 else []
    lines[end:end] = blank + [entry] + ([''] if end < len(lines) and lines[end].strip() else [])
    write('\n'.join(lines))
    return True
