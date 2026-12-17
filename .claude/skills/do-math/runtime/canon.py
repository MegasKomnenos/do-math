"""The canon of an instance keeps one Lean library and its written records.

An element consists of a public declaration and its record. This module holds what
every part of the runtime needs to know about the canon's files: where a record lives, how a
record, an approach entry and a candidate change are written, how a candidate is applied to
the library, and how the structural index is extracted from the compiled library by Lean.
It judges no mathematics. For the formats as a session uses them, see ../reference/records.md for the written texts,
../reference/change-format.md for a candidate change and ../reference/canon.md for the Lean files.

Layout under <instance>/canon/:
    lean/                  the module root of the library; every module is a `module` file
    records/<Name>.md      one record per element, at a path that follows its declaration name
    approaches/<Name>/     the approaches tried on a statement, kept whether or not the statement is settled
    questions/<id>.md      the understanding so far of a question
    evidence/<Name>/       files a record refers to (computations, data)
    history/<Name>/        what a replacement left behind (the difference and where the current text is), and
                           the record of a retired proof
    history/questions/<id>/  what the replacement of a question's understanding left behind, and the
                           understanding of a question merged into this one
    bibliography.bib       the sources of every result taken from the literature
    index.json             the structural index, extracted by machine at each publication that changes a Lean source
    records.json           what the records declare about their elements, gathered at each publication that
                           applies a candidate
    descriptions/          the lines of the modules and the descriptions of the folders (canon_index.py)
"""
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import uuid

from runtime_support import (InstanceLock, first_commit, git, read_json, remove_file, remove_tree, replace_file,
                             write_text)

EXTRACT_MODULE = 'DoMathExtract'
ROW_MARK = '@@canon '
WEIGHTS = ('unit', 'step')
RECORD_KEYS = ('short', 'weight', 'proves', 'refutes', 'source')
RECORD_SECTIONS = ('Description', 'Statement', 'Explanation', 'Proof', 'Literature')
APPROACH_KEYS = ('title', 'sessions')
APPROACH_SECTIONS = ('Idea', 'Established', 'Where it stops')
REVIEW_SECTION = 'Review'  # written by the runner from review's assessment, never by a session
STATEMENT_KINDS = ('theorem',)
ENTRY_KINDS = ('theorem', 'def', 'opaque', 'axiom', 'inductive')
WINDOWS_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
IMPORT_LINE = re.compile(r'^(?:public\s+)?(?:meta\s+)?import\s+(all\s+)?(\S+)')  # group 1: `all`, when it is there; group 2: the module


class CanonError(ValueError):
    """A candidate or a canon file that the runtime cannot carry; the message says what to correct."""


class RevisionChanged(CanonError):
    """A publication overlapped the read. Repeat the command against one revision."""


class Canon:
    """The paths of one instance's canon."""

    def __init__(self, instance):
        self.instance = Path(instance).resolve()
        self.root = self.instance / 'canon'
        self.lean = self.root / 'lean'
        self.records = self.root / 'records'
        self.approaches = self.root / 'approaches'
        self.questions = self.root / 'questions'
        self.evidence = self.root / 'evidence'
        self.history = self.root / 'history'
        self.bibliography = self.root / 'bibliography.bib'
        self.index = self.root / 'index.json'

    def load_index(self):
        return read_index(self.index) if self.index.exists() else empty_index()


def empty_index():
    return {'revision': 0, 'modules': {}, 'entries': {}, 'aux': {}, 'hidden': {}, 'pairs': {}}


def read_index(path):
    """An index file. An entry carries under `axioms` what `Lean.collectAxioms` gave for its declaration
    when its module was last extracted."""
    return read_json(path)


# ----------------------------------------------------------------------------- names and paths

def name_parts(name):
    """The components of a Lean name; a component written between « and » may contain dots."""
    parts, current, quoted = [], '', False
    for char in name:
        if char == '«':
            quoted = True
        elif char == '»':
            quoted = False
        elif char == '.' and not quoted:
            parts.append(current)
            current = ''
        else:
            current += char
    parts.append(current)
    if not all(parts):
        raise CanonError(f'not a declaration name: {name!r}')
    return parts


def path_part(part):
    """One name component as a file name that Windows accepts and that maps back unambiguously."""
    safe = ''.join(c if c not in '<>:"/\\|?*%' and ord(c) >= 32 else '%{:02X}'.format(ord(c)) for c in part)
    if safe.upper() in WINDOWS_RESERVED or safe.endswith(('.', ' ')):
        safe += '%'
    return safe


def name_path(name):
    """The relative path that follows a declaration name: `A.B.c` is `A/B/c`."""
    return '/'.join(path_part(p) for p in name_parts(name))


def record_file(canon, name):
    return canon.records / (name_path(name) + '.md')


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


# Files in a peer's or an organizer's output folder that are no part of the candidate: the receipt that
# `prepare` writes about the other files, and the session's end decision, which its host moves out of the
# folder when the turn ends (ending.py). A receipt that counted the decision would stop matching the
# candidate at that moment, and a finished candidate would be made again by another peer.
PREPARED = 'prepared.json'
BESIDE_CANDIDATE = (PREPARED, 'end-decision.json')


def tree_hash(root, skip=(), *, file_hashes=None):
    """Hash relative paths and contents. Optionally collect each included file's hex digest by relative path."""
    digest = hashlib.sha256()
    root = Path(root)
    for path in sorted(p for p in root.rglob('*') if p.is_file()):
        relative = path.relative_to(root).as_posix()
        if relative in skip:
            continue
        content = hashlib.sha256(path.read_bytes()).digest()
        digest.update(relative.encode('utf-8') + b'\0' + content)
        if file_hashes is not None:
            file_hashes[relative] = content.hex()
    return digest.hexdigest()


# The folder in which Python keeps the compiled form of a module it has imported, beside the module. A script
# that was run where it stands leaves one, and Python makes it again from the source when it is missing, so it
# is no part of a candidate or of the canon. It is removed (remove_derived) before the files of a candidate are
# identified or compared and before a publication is committed, and the identities (tree_hash,
# check.tree_hashes) count every file that is there.
DERIVED = '__pycache__'


def remove_derived(root, keep=()):
    """Remove the files under every `__pycache__` folder of a folder, and each such folder that then holds none.

    `keep` names, by their paths from `root`, files that stay: those that a candidate held when it was frozen
    for review, which the review's check compares like every other file of it.

    Another process can be at work in such a folder meanwhile. A script that a session runs where it stands has
    Python write the compiled form of a module there under a temporary name and move it onto the module's own,
    and a second check of the same candidate removes the same files. So a file or a folder that is gone when it
    is to be removed counts as removed, and a folder into which a file came meanwhile stays, for the next call."""
    root = Path(root)
    # The deepest first, so that no folder is visited after the folder it lies in was removed.
    for folder in sorted((p for p in root.rglob(DERIVED) if p.is_dir()), reverse=True):
        for path in [p for p in folder.rglob('*') if p.is_file()]:
            if path.relative_to(root).as_posix() not in keep:
                try:
                    remove_file(path)
                except FileNotFoundError:
                    pass
        if not any(p.is_file() for p in folder.rglob('*')):
            try:
                remove_tree(folder)
            except OSError:
                # Raised on only where the folder stands and holds no file: the removal itself was refused.
                if folder.is_dir() and not any(p.is_file() for p in folder.rglob('*')):
                    raise


# ----------------------------------------------------------------------------- written files

def parse_sectioned(text, keys, sections, what, review=False):
    """A file with a `key: value` header between two `---` lines and `## Section` parts.

    Every top-level heading must be one of the named sections, at most once each, so that the
    traversal command can return a part by itself. Deeper headings are free. With review, the
    runner's own Review section is accepted and returned under its name."""
    lines = text.replace('\r\n', '\n').split('\n')
    if not lines or lines[0].strip() != '---':
        raise CanonError(f'{what}: check that the file begins with a line "---" and a header of "key: value" lines')
    meta, index = {}, 1
    while index < len(lines) and lines[index].strip() != '---':
        line = lines[index]
        index += 1
        if not line.strip():
            continue
        key, separator, value = line.partition(':')
        key = key.strip()
        if not separator or key not in keys:
            raise CanonError(f'{what}: unknown header line {line!r}. Choose a key from this list — {", ".join(keys)}')
        if key in meta:
            raise CanonError(f'{what}: header key {key} appears twice')
        meta[key] = value.strip()
    if index >= len(lines):
        raise CanonError(f'{what}: the header is not closed by a line "---"')
    allowed = sections + ((REVIEW_SECTION,) if review else ())
    parts, current = {}, None
    fenced = False
    for line in lines[index + 1:]:
        if line.lstrip().startswith('```'):
            fenced = not fenced
        if line.startswith('## ') and not fenced:
            title = line[3:].strip()
            if title not in allowed:
                raise CanonError(f'{what}: unknown section "## {title}". Choose a heading from this list — {", ".join(sections)}')
            if title in parts:
                raise CanonError(f'{what}: section "## {title}" appears twice')
            current = title
            parts[current] = []
            continue
        if current is None:
            if line.strip():
                raise CanonError(f'{what}: text before the first section. Begin with "## {sections[0]}"')
            continue
        parts[current].append(line)
    return {'meta': meta, 'sections': {name: '\n'.join(body).strip() for name, body in parts.items()}}


def parse_record(text, what='record'):
    record = parse_sectioned(text, RECORD_KEYS, RECORD_SECTIONS, what)
    meta, sections = record['meta'], record['sections']
    if meta.get('weight') not in WEIGHTS:
        raise CanonError(f'{what}: the header needs "weight: unit" or "weight: step"')
    if not sections.get('Description'):
        raise CanonError(f'{what}: the record needs a nonempty "## Description"')
    for key in ('proves', 'refutes'):
        if key in meta:
            try:
                name_parts(meta[key])
            except CanonError as error:
                raise CanonError(f'{what}: header key {key}: {error}') from None
    if 'proves' in meta and 'refutes' in meta:
        raise CanonError(f'{what}: use either "proves" or "refutes" in the header, not both')
    return record


def parse_approach(text, what='approach'):
    entry = parse_sectioned(text, APPROACH_KEYS, APPROACH_SECTIONS, what, review=True)
    if not entry['meta'].get('title'):
        raise CanonError(f'{what}: the header needs a "title"')
    for name in ('Idea', 'Where it stops'):
        if not entry['sections'].get(name):
            raise CanonError(f'{what}: the entry needs a nonempty "## {name}"')
    entry['meta']['sessions'] = [s.strip() for s in entry['meta'].get('sessions', '').split(',') if s.strip()]
    return entry


REVIEW_HEADING = re.compile(r'^## ' + REVIEW_SECTION + r'[ \t]*$', re.MULTILINE)


def split_review(text):
    """A text and the Review section the runner appended to it, which a session never writes."""
    text = text.replace('\r\n', '\n')
    found = REVIEW_HEADING.search(text)
    if not found:
        return text.rstrip() + '\n', None
    return text[:found.start()].rstrip() + '\n', text[found.end():].strip()


def with_review(text, review):
    body, _ = split_review(text)
    return body if not review else body + '\n## ' + REVIEW_SECTION + '\n\n' + review.strip() + '\n'


def beneath_sections(text):
    """A text as it can stand inside a section of a sectioned file: each of its lines that begins with `## `
    is made a heading one level deeper.

    Outside a code block such a line opens a section (parse_sectioned), and the line `## Review` ends an
    approach entry also inside one (split_review). An entry with a section it does not have is refused, and
    a refused entry of the canon is left out wherever the entries are read (read_approaches). The runner
    writes the entry of a proof that review declined from texts that sessions wrote for other places, the
    description of the change, the written proof and review's reason (Runner.record_declined), so it passes
    each of them through this."""
    return re.sub(r'^## ', '### ', text, flags=re.MULTILINE)


def read_question_account(canon, question):
    """Read the published account together with its review, including the publication stamp."""
    path = canon.questions / (question + '.md')
    return split_review(path.read_text(encoding='utf-8-sig')) if path.is_file() else ('', None)


# ----------------------------------------------------------------------------- Lean sources

def header_tokens(lines):
    """Yield words with the line and column just after each, ignoring nested comments."""
    depth = 0
    for number, line in enumerate(lines):
        i = 0
        while i < len(line):
            if line.startswith('/-', i):
                depth += 1
                i += 2
            elif depth:
                if line.startswith('-/', i):
                    depth -= 1
                    i += 2
                else:
                    i += 1
            elif line.startswith('--', i):
                break
            elif line[i].isspace():
                i += 1
            else:
                start = i
                while i < len(line) and not line[i].isspace() and not line.startswith(('/-', '--'), i):
                    i += 1
                yield number, i, line[start:i]


def header_code(lines):
    """Yield complete header items with their end positions. Lean can split an
    import across lines or put several commands on one physical line."""
    pending = []
    for number, end, word in header_tokens(lines):
        if not pending and word in ('module', 'prelude'):
            yield number, end, word
            continue
        if pending and pending[-1] in ('import', 'all'):
            if pending[-1] == 'import' and word == 'all':
                pending.append(word)
                continue
            yield number, end, ' '.join([*pending, word])
            pending = []
        elif word == 'import' or (word == 'public' and not pending) or (
                word == 'meta' and pending in ([], ['public'])):
            pending.append(word)
        else:
            return


def header_scan(lines):
    """The line after the last header item, the module flag, and the imports."""
    last, module, imports = 0, False, []
    for number, _, item in header_code(lines):
        last = number + 1
        if item == 'module':
            module = True
        elif found := IMPORT_LINE.match(item):
            imports.append(found[2])
    return last, module, imports


def split_header(text):
    """Split at a command boundary. Keep trailing block comments whole in the body."""
    lines = text.split('\n')
    items = list(header_code(lines))
    if not items:
        return [], '', text
    last, column, _ = items[-1]
    rest = lines[last][column:].lstrip()
    if rest and not rest.startswith('--'):
        prefix = '\n'.join([*lines[:last], lines[last][:column]]) + '\n'
        body = '\n'.join([rest, *lines[last + 1:]])
    else:
        prefix = '\n'.join(lines[:last + 1]) + '\n'
        body = '\n'.join(lines[last + 1:])
    return [item for _, _, item in items], prefix, body


def add_imports(text, imports):
    """Insert missing imports without breaking an inline command or comment."""
    items, prefix, body = split_header(text)
    present = {m[2] for item in items if (m := IMPORT_LINE.match(item))}
    wanted = [name for name in dict.fromkeys(imports) if name not in present]
    if not wanted:
        return text
    keyword = 'public import ' if 'module' in items else 'import '
    return prefix + ''.join(keyword + name + '\n' for name in wanted) + body


def declaration_text(text, span):
    """The source text of a declaration; span is [first line, column, last line, column], lines from 1."""
    return declaration_from_lines(text.split('\n'), span)


def declaration_from_lines(lines, span):
    first, start, last, end = span
    if first == last:
        return lines[first - 1][start:end]
    return '\n'.join([lines[first - 1][start:], *lines[first:last - 1], lines[last - 1][:end]])


def replace_span(text, span, replacement):
    lines = text.split('\n')
    first, start, last, end = span
    merged = lines[first - 1][:start] + replacement.strip('\n') + lines[last - 1][end:]
    return '\n'.join(lines[:first - 1] + merged.split('\n') + lines[last:])


def module_file(module):
    return '/'.join(module.split('.')) + '.lean'


def library_modules(lean_root, library):
    """Every module of the library under a module root, as (module name, path), in name order."""
    lean_root = Path(lean_root)
    found = []
    for path in list((lean_root / library).rglob('*.lean')) + [lean_root / (library + '.lean')]:
        if path.is_file():
            found.append(('.'.join(path.relative_to(lean_root).with_suffix('').parts), path))
    return sorted(found)


def with_importers(lean_root, library, modules):
    """The named modules and every module of the library that imports one of them, directly or through others.

    Lean elaborates a declaration in the environment its module imports. A module whose own source did
    not change can therefore come out different when a module it imports gained an import: an instance
    or a notation that is now in scope can alter what an unchanged statement says. The index of such a
    module is extracted again with the modules that changed, so that the checks of a change see it."""
    reached = set(modules)
    if not reached:
        return []
    importers = {}
    for name, path in library_modules(lean_root, library):
        lines = path.read_text(encoding='utf-8').split('\n')
        for imported in header_scan(lines)[2]:
            importers.setdefault(imported, []).append(name)
    pending = list(reached)
    while pending:
        for name in importers.get(pending.pop(), ()):
            if name not in reached:
                reached.add(name)
                pending.append(name)
    return sorted(reached)


# ----------------------------------------------------------------------------- candidates

CHANGE_KEYS = {'title', 'description', 'replace', 'questions', 'resolutions', 'retire'}


def load_change(candidate):
    """Return the structurally checked manifest and file lists."""
    return load_candidate(candidate)[0]


def load_candidate(candidate):
    """Return the checked manifest, records by name path and normalized descriptions.

    A candidate mirrors the canon: lean/ holds new modules, records/ new or replacing records,
    approaches/ entries, questions/ replacing understanding texts, evidence/ files, and
    bibliography.bib entries to add. change.json names what cannot be read from the layout:
    which existing declarations have replacements, and the questions proposed or resolved. Omitting
    `file` from a replacement keeps the Lean declaration intact (apply_lean).

    descriptions/ holds the lines of modules and the descriptions of folders (canon_index). Their names are
    returned under `module_lines` and `folder_descriptions`. Its file reports.json says which description
    did not lead a session to which element, and those reports are returned under `index_reports`. A
    candidate without that folder gives two empty lists and no report.

    change.json has no key for what stands under descriptions/, and a key it does not have is refused."""
    # Loaded here and not with this module: canon_index imports this module.
    from canon_index import REPORTS, candidate_descriptions, candidate_reports
    candidate = Path(candidate)
    if not (candidate / 'change.json').is_file():
        # Said in words: reading the missing file would answer the session with the system's error text and a path.
        raise CanonError('Missing file in output/ — change.json. Supply a manifest for every change, '
                         'even one that edits only text. See context/reference/change-format.md')
    try:
        data = read_json(candidate / 'change.json')
    except ValueError as exc:
        raise CanonError(f'change.json is not JSON ({exc})') from None
    if not isinstance(data, dict):
        raise CanonError('Make sure change.json is an object. See context/reference/change-format.md for the fields.')
    unknown = sorted(set(data) - CHANGE_KEYS)
    if unknown:
        raise CanonError('unknown key in change.json: ' + ', '.join(unknown) + (
            f'. Put index reports in {REPORTS}. Use an array of objects with the keys '
            '"description", "element" and "purpose". Omit "index_reports" from change.json.'
            if 'index_reports' in unknown else ''))
    # An organizer gives both in organization.json, for its work as a whole (check.organization_check).
    for key in () if (candidate / 'organization.json').is_file() else ('title', 'description'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise CanonError(f'change.json needs a nonempty "{key}"')
    replace = data.setdefault('replace', [])
    if not isinstance(replace, list):
        raise CanonError('change.json "replace" is an array')
    seen = set()
    for item in replace:
        if not isinstance(item, dict) or set(item) - {'declaration', 'file', 'imports'}:
            raise CanonError('a replacement has "declaration" and optionally "file" and "imports". Remove any other keys')
        name = item.get('declaration')
        if not isinstance(name, str):
            raise CanonError('a replacement needs "declaration", the full name of the declaration whose proof it replaces')
        if name in seen:
            raise CanonError(f'"replace" lists {name} twice. Propose just one replacement per declaration.')
        seen.add(name)
        name_parts(name)
        if 'file' in item:
            relative_file(candidate, item['file'], f'"file" of the replacement of {name}')
        imports = item.setdefault('imports', [])
        if not isinstance(imports, list) or not all(isinstance(i, str) and i for i in imports):
            raise CanonError('"imports" lists module names. Use an array of nonempty strings')
    for key in ('questions', 'resolutions', 'retire'):
        if not isinstance(data.setdefault(key, []), list):
            raise CanonError(f'change.json "{key}" is an array')
    for item in data['retire']:
        if not isinstance(item, dict) or set(item) != {'alternative', 'into', 'reason'}:
            raise CanonError('a retirement has "alternative", "into" and "reason"')
        if not all(isinstance(value, str) and value.strip() for value in item.values()):
            raise CanonError('"alternative", "into" and "reason" of a retirement are nonempty text')
    files = lambda folder, suffix: sorted(p.relative_to(candidate / folder).as_posix()
                                          for p in (candidate / folder).rglob('*' + suffix) if p.is_file())
    data['modules'] = files('lean', '.lean')
    data['records'] = files('records', '.md')
    data['approaches'] = files('approaches', '.md')
    data['understanding'] = files('questions', '.md')
    records = candidate_records(candidate, data)
    for relative in data['approaches']:
        text = (candidate / 'approaches' / relative).read_text(encoding='utf-8-sig')
        entry = parse_approach(text, 'approaches/' + relative)
        # A line `## Review` inside a code block is no section of the entry, and publication still cuts the entry
        # at that line (with_review), so it is refused here like the section.
        if REVIEW_SECTION in entry['sections'] or split_review(text)[1] is not None:
            raise CanonError(f'approaches/{relative}: the "## {REVIEW_SECTION}" section is written at publication using the reviewer’s comments, if any. '
                             'Omit that heading from the candidate, even in a code block')
    for relative in data['understanding']:
        text = (candidate / 'questions' / relative).read_text(encoding='utf-8-sig')
        if not text.strip():
            raise CanonError(f'questions/{relative} is empty')
        if split_review(text)[1] is not None:
            raise CanonError(f'questions/{relative}: the "## {REVIEW_SECTION}" section is written at publication using the reviewer’s comments, if any. '
                             'Omit that heading from the candidate, even in a code block')
    described = candidate_descriptions(candidate)
    data['module_lines'], data['folder_descriptions'] = sorted(described['modules']), sorted(described['folders'])
    data['index_reports'] = candidate_reports(candidate)
    return data, records, described


def relative_file(root, name, key):
    """The file under `root` that a JSON file names by a relative path. `key` is what a refusal calls the key
    of that JSON file which holds the path."""
    if not isinstance(name, str) or not name.strip():
        raise CanonError(f'{key}: a file reference is a nonempty relative path')
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or any(c in name for c in ('\\', ':', '\0')):
        raise CanonError(f'{key}: a file reference is a relative path written with "/" and without "..": {name}')
    actual = (Path(root) / name).resolve()
    if not actual.is_relative_to(Path(root).resolve()) or not actual.is_file():
        raise CanonError(name + ' is not a file inside the folder containing the JSON file. Give the path relative to that folder.')
    return actual


# Lean.Name.escapePart uses isIdFirst/isIdRest (Lean 4.36, Init/Meta/Defs.lean).
# Python's \w admits superscripts such as ², which require guillemets in Lean.
LEAN_LETTERS = (r'A-Za-z_\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u017f'
                r'\u0391-\u039f\u03a1\u03a2\u03a4-\u03a9\u03b1-\u03ba\u03bc-\u03fb'
                r'\u1f00-\u1ffe\u2100-\u214f\U0001d49c-\U0001d59f')
LEAN_SUBSCRIPTS = r'\u2080-\u2089\u2090-\u209c\u1d62-\u1d6a\u2c7c'
PLAIN_COMPONENT = re.compile(f"[{LEAN_LETTERS}][{LEAN_LETTERS}{LEAN_SUBSCRIPTS}0-9'!?]*")


def path_name(path):
    """The declaration name a record path follows; the inverse of name_path.

    A component that is not a plain identifier is written between « and » for use in Lean source."""
    parts = []
    for part in PurePosixPath(path).parts:
        if part.endswith('%'):
            part = part[:-1]
        part = re.sub(r'%([0-9A-F]{2})', lambda m: chr(int(m[1], 16)), part)
        parts.append(part if PLAIN_COMPONENT.fullmatch(part) else '«' + part + '»')
    return '.'.join(parts)


def case_collisions(names):
    """Groups of names whose records would be one file where the file system ignores case."""
    groups = {}
    for name in names:
        groups.setdefault(name_path(name).casefold(), []).append(name)
    return sorted(tuple(sorted(group)) for group in groups.values() if len(group) > 1)


def needs_lean_tree(candidate, change, delete):
    """Preparation and publication both stage sources for additions, replacements and rearrangements."""
    return bool(change['modules'] or change['replace'] or (candidate / 'rewrite').is_dir() or delete)


def apply_rearrangement(lean_root, candidate, delete):
    """An organizer's rearrangement: complete module files under rewrite/lean/ and modules to delete.

    Only the organizer rewrites existing files, and what it may change is checked afterwards from the
    index and the text (check_applied): every element keeps its name, its kind and its text, and an element
    whose unchanged text Lean gives another statement hash is reported to the organizer. Returns the modules
    written and those removed."""
    from lean_broker import MODULE_PART

    lean_root, source = Path(lean_root), Path(candidate) / 'rewrite/lean'
    if not isinstance(delete, list) or any(
            not isinstance(name, str) or not all(MODULE_PART.fullmatch(part) for part in name.split('.'))
            for name in delete):
        raise CanonError('In organization.json, use an array of module names such as Small.Old for "delete".')
    written = []
    if source.is_dir():
        for path in sorted(p for p in source.rglob('*.lean') if p.is_file()):
            relative = path.relative_to(source)
            target = lean_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            written.append('.'.join(relative.with_suffix('').parts))
    targets = {}
    if delete:
        files = {p.relative_to(lean_root).as_posix(): p for p in lean_root.rglob('*.lean') if p.is_file()}
        for module in delete:
            relative = module_file(module)
            if relative in files:
                targets[module] = files[relative]
            elif (lean_root / relative).is_file():
                raise CanonError(f'Check the spelling and capitalization of {module} in "delete" against the file.')
    for target in targets.values():
        target.unlink()
    removed = list(targets)
    return written, removed


def apply_lean(lean_root, candidate, change, index, bases=None, library=None):
    """Apply a candidate's Lean part to a module root: add its modules, replace the named declarations.

    A new module never replaces a file. A replacement puts the candidate's complete declaration text
    where the declaration stands now, found through the index, and adds the imports it names. A
    replacement without a file keeps the declaration intact. It can still add imports or change the
    written proof or a claim in the record. The module counts as changed and is compiled with the
    candidate, and review judges the replacement. `bases` maps each replaced declaration to the hash
    of its source at preparation. A different hash in the canon signals an intervening edit that the
    replacement could overwrite. Returns the modules added or marked as changed."""
    lean_root, candidate = Path(lean_root), Path(candidate)
    bases = bases or {}
    changed = []
    for relative in change['modules']:
        target = lean_root / relative
        if library and PurePosixPath(relative).with_suffix('').parts[0] != library:
            raise CanonError(f'module {relative} is outside the library. Put Lean code in '
                             f'{library}.lean or in files under {library}/')
        if target.exists():
            raise CanonError(f'module {relative} already exists in the canon. Check what it contains before '
                             'choosing a new name for any module you still need to add.')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate / 'lean' / relative, target)
        changed.append('.'.join(PurePosixPath(relative).with_suffix('').parts))
    by_file = {}
    for item in change['replace']:
        entry = index['entries'].get(item['declaration'])
        if entry is None:
            raise CanonError(f'{item["declaration"]} is missing from the canon. Check the name and use '
                             '`view <element>` to see whether the proof moved. If it did, inspect the surviving '
                             'declaration and its record before proposing a replacement there. Add new declarations '
                             'in a new module.')
        by_file.setdefault(entry['file'], []).append((entry, item))
    for relative, items in by_file.items():
        path = lean_root / relative
        held = path.read_text(encoding='utf-8').replace('\r\n', '\n')
        text = held
        # From the bottom up, so that earlier spans keep their line numbers.
        for entry, item in sorted(items, key=lambda pair: pair[0]['span'], reverse=True):
            current = declaration_text(text, entry['span'])
            if sha256_text(current) != entry['source_sha']:
                raise CanonError(f'the source of {entry["name"]} does not match the index. Check for an intervening publication and try again.')
            if bases.get(entry['name'], entry['source_sha']) != entry['source_sha']:
                raise replaced_since(entry['name'])
            if 'file' in item:
                replacement = (candidate / item['file']).read_text(encoding='utf-8-sig').replace('\r\n', '\n')
                text = replace_span(text, entry['span'], replacement)
        imports = [name for _, item in items for name in item['imports']]
        if imports:
            text = add_imports(text, imports)
        # A file whose text stays as it was is not written again. Written again it would lose the line endings the
        # canon holds it with, and the lock on the definition modules compares the bytes of a file
        # (check_definition_modules).
        if text != held:
            write_text(path, text)
        changed.append('.'.join(PurePosixPath(relative).with_suffix('').parts))
    return sorted(set(changed))


def replaced_since(name):
    return CanonError(f'Another publication replaced the proof of {name} after this '
                      'candidate was prepared. Compare the current proof and record with the proposal '
                      'before preparing a revised candidate.')


def definition_modules(instance):
    """The modules that the root's module imported when the instance was created, directly or through one another.

    They hold the definitions the root was posed with, and no publication changes their files
    (check_definition_modules). They are read from the instance's first commit: the module of the root from
    the index of that commit, and the imports of each module from the header of its file there. The root's
    own module is not among them, and neither is a module that the root's module does not reach.

    The finalize pipeline finds the same modules in its copy of the first commit (package.definition_modules)
    and refuses a research in which one of them has changed (finalize.Run.start), so the two rules change
    together."""
    instance = Path(instance)
    meta = read_json(instance / 'instance.json')
    commit = first_commit(instance)
    root_module = json.loads(git(instance, 'show', commit + ':canon/index.json'))['entries'][meta['root']]['module']
    reached, pending = set(), [root_module]
    while pending:
        module = pending.pop()
        if module in reached:
            continue
        reached.add(module)
        header = git(instance, 'show', f'{commit}:canon/lean/{module_file(module)}').replace('\r\n', '\n').split('\n')
        pending += [name for name in header_scan(header)[2] if name.split('.')[0] == meta['library']]
    return sorted(reached - {root_module})


def check_definition_modules(instance, lean_root, modules):
    """Refuse an application that changed the file of a definition module.

    lean_root is a copy of the canon's module root to which a candidate was applied, and `modules` are the
    modules the application wrote or removed there. A candidate changes a module when the file under
    lean_root is no longer, byte for byte, the file the canon holds; a module the canon does not have is new
    and is none of the definition modules. Git is asked for the definition modules only when the candidate
    changes a module, so a candidate that only adds modules costs nothing here."""
    held = Canon(instance).lean
    changed = [module for module in modules if (held / module_file(module)).is_file() and not (
        (Path(lean_root) / module_file(module)).is_file()
        and (Path(lean_root) / module_file(module)).read_bytes() == (held / module_file(module)).read_bytes())]
    locked = sorted(set(changed) & set(definition_modules(instance))) if changed else []
    if locked:
        raise CanonError(
            'The candidate changes protected modules — ' + ', '.join(locked) + ". The modules that the root's module "
            'imported when the instance began are protected, including indirect imports. Leave these files unchanged, '
            'including during a rearrangement. A peer can offer a new proof in a new module under a separate '
            'name, with "proves" in its record')


def written_base(canon, name):
    """The identity of the proof as the canon's record of a declaration carries it.

    It covers the written proof and the statement the record says the declaration proves or refutes. With
    the Lean text of the declaration, these are what a replacement replaces (check_applied). A candidate can
    bring a new proof and leave the Lean text as it is, so `prepare` keeps this identity beside that of the
    Lean text for every declaration the candidate replaces. For a retirement it also records this identity
    under the alternative's name, before its proof moves to the statement's own declaration."""
    record = read_record(canon, name)
    meta, sections = (record['meta'], record['sections']) if record else ({}, {})
    return sha256_text('\n'.join([meta.get('proves') or '', meta.get('refutes') or '',
                                  (sections.get('Proof') or '').strip()]))


def text_bases(canon, change, question_id=lambda qid: qid):
    """What the canon held, when a candidate was prepared, at each place where the candidate brings a written text.

    A record, an approach entry and an understanding text of a candidate each take the place of the file the
    canon holds there: a record and an approach entry at the same path, an understanding text at the question
    its name stands for now (question_id), which is where the publication puts it (apply_written). The result
    maps the path of each such file, from the folder of the candidate, to the identity of the canon's file as
    it stands, byte for byte. For an approach entry and an understanding text whose place the canon leaves
    empty it holds None: another publication can put a text there before the candidate's turn comes, as where
    two peers choose one key for a new entry on one statement, and where two candidates each bring the first
    text of one question. A record whose place is empty is not named: it belongs to a declaration the candidate
    adds, and of two candidates that add one name only the first is published (apply_lean, check_applied).
    `prepare` keeps the result in the receipt, beside the proofs the candidate was written against
    (written_base), so that the publication can tell a text that came into such a place since
    (publication_conflicts)."""
    places = ([('records/' + relative, canon.records / relative, False) for relative in change['records']]
              + [('approaches/' + relative, canon.approaches / relative, True) for relative in change['approaches']]
              + [('questions/' + relative, canon.questions / (question_id(PurePosixPath(relative).stem) + '.md'), True)
                 for relative in change['understanding']])
    found = {}
    for key, path, named_empty in places:
        if path.is_file():
            found[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif named_empty:
            found[key] = None
    return found


def publication_conflicts(canon, change, records, receipt, index, question_id=lambda qid: qid):
    """The places at which the canon changed under a candidate after it was prepared, as a list of conflicts.

    A proof conflict names the affected `declaration`. For a retirement this can be the alternative or
    the destination. A text conflict gives `text`, the path in the candidate, and `place`, the path in
    the canon. The runner gives the next organizer the first conflict's `reason`.

    For a replacement, compare the Lean source (`bases`) and the written proof and its relationship to
    the statement (`written_bases`). A retirement needs the same written comparison for the alternative.
    organizer_text_errors checks the proposed Lean proof against the current alternative. It takes only
    the statement from the destination, so compare the destination's full Lean source with `bases` here
    even when the organizer rewrites the module without a `replace` entry.

    A written text conflicts where the canon holds another text at its place than the one the receipt names
    (`text_bases`, text_bases), or holds a text at a place that the receipt names as empty. The texts asked are
    those the publication puts in place (apply_written): the records of `records`, by the name path of their file
    and without those of the replacements review declined (Runner.effective_change), the approach entries, and the
    understanding texts, each at the question its name stands for now (question_id). Put over the present text,
    the candidate's would leave that text in the history alone, where no session that takes the statement or the
    question up reads it. A place that the receipt does not name is that of a record and was empty (text_bases),
    and it is not asked. A place that is empty now has nothing to replace.

    For a peer's candidate the runner holds back what conflicts and what cannot be published without it
    (separate). An organizer's change goes back as a whole (Runner.advance_build)."""
    found = []
    # The alternative's record goes to history, so text_bases covers only the destination. Without a
    # baseline for the alternative, an old argument could inherit the verdict on a newer proof.
    for item in change['retire']:
        name = item['alternative']
        written = receipt.get('written_bases')
        if not isinstance(written, dict) or not isinstance(written.get(name), str):
            return [{'declaration': name, 'reason': f'The preparation receipt does not identify the written '
                     f'proof of {name} for retirement'}]
        if name not in index['entries']:
            found.append({'declaration': name, 'reason': f'{name} is no longer available for retirement'})
        elif written[name] != written_base(canon, name):
            found.append({'declaration': name, 'reason': f'{name} no longer matches the preparation receipt. '
                          'Check its written proof and the "proves" and "refutes" fields'})
        into = item['into']
        lean = receipt.get('bases')
        if not isinstance(lean, dict) or not isinstance(lean.get(into), str) or not lean[into]:
            return [{'declaration': into, 'reason': f'the preparation receipt does not identify the Lean '
                     f'declaration of {into} for retirement'}]
        entry = index['entries'].get(into)
        if not entry or not entry.get('source_sha'):
            return [{'declaration': into, 'reason': f'the current index does not identify the Lean '
                     f'declaration of {into} for retirement'}]
        if lean[into] != entry['source_sha'] and not any(r['declaration'] == into for r in change['replace']):
            found.append({'declaration': into, 'reason': f'the Lean declaration of {into} changed after preparation. '
                          f'Check which proof would be displaced by {name}'})
    for item in change['replace']:
        name = item['declaration']
        entry = index['entries'].get(name)
        if entry is None:
            found.append({'declaration': name, 'reason': f'{name} is no longer in the canon. A publication '
                          'removed the declaration or moved its proof to another name after preparation. '
                          'Check the history before reusing the argument'})
        elif (receipt['bases'].get(name, entry['source_sha']) != entry['source_sha']
              or (current := written_base(canon, name)) != receipt['written_bases'].get(name, current)):
            found.append({'declaration': name, 'reason': f'the proof of {name} was replaced by another publication '
                          'after this candidate was prepared. Compare the Lean declaration, the written proof '
                          'and the "proves" and "refutes" fields. The written argument can change even when '
                          'the Lean text stays the same'})
    bases = receipt['text_bases']
    places = ([('records/' + path + '.md', canon.records / (path + '.md')) for path in records]
              + [('approaches/' + relative, canon.approaches / relative) for relative in change['approaches']]
              + [('questions/' + relative, canon.questions / (question_id(PurePosixPath(relative).stem) + '.md'))
                 for relative in change['understanding']])
    account_counts = {}
    for key, path in places:
        if key.startswith('questions/'):
            account_counts[path] = account_counts.get(path, 0) + 1
    for key, path in places:
        place = path.relative_to(canon.root).as_posix()
        if account_counts.get(path, 0) > 1:
            found.append({'text': key, 'place': place, 'reason': (
                f'Several accounts in this candidate now address {place}. '
                'Combine them and reassess any proposed resolutions for the surviving question')})
            continue
        if key not in bases or not path.is_file():
            continue
        if bases[key] is None:
            found.append({'text': key, 'place': place, 'reason': (
                f'The preparation receipt lists no earlier text for this item. The current version at {place} '
                'would be overwritten. Compare both contributions before replacing that text')})
        elif hashlib.sha256(path.read_bytes()).hexdigest() != bases[key]:
            found.append({'text': key, 'place': place, 'reason': (
                f'{place} has changed since preparation. Compare the proposed text '
                'with the current version and preserve what still applies')})
    return found


def separate(change, conflicts, index, statement_of=lambda name: None, question_id=lambda qid: qid):
    """What of a candidate is held back from its publication because of `conflicts` (publication_conflicts), with
    the other items linked to those conflicts by the file and declaration rules below: {'replace': declarations, 'texts': paths from the candidate
    folder, 'resolutions': IDs}.

    The rest of the candidate is published as it was reviewed. That is sound only where it does not change in
    meaning without what is held back, so the parts that belong together stay together:

    - A new proof and its record agree with each other: the proof of a declaration and the declaration's record are
      held back together, whichever of the two conflicts.
    - The replacements that one candidate writes into one module file were prepared as one edit of that file, with
      the imports of all of them, so they are held back together.
    - An approach entry on the statement of a held-back proof, or under that proof's own declaration, can describe
      that proof, and it is held back with it.
    - A resolution of a question is published with the understanding text that settles it (check.change_check), so
      it is held back with that text.

    These are structural checks. They cannot detect dependencies in prose. A record that conflicts and belongs to a
    declaration whose proof the candidate does not replace changes its words alone, and the elements the candidate
    adds stand in modules of their own, whose compile does not read the proof of a declaration they use. The
    runner asks again, of the proofs that remain, what keeps a settled statement settled (Runner.advance_build)."""
    texts = {conflict['text'] for conflict in conflicts if 'text' in conflict}
    replaced = {item['declaration'] for item in change['replace']}
    held = {conflict['declaration'] for conflict in conflicts if 'declaration' in conflict} & replaced
    held |= {path_name(text[len('records/'):-len('.md')]) for text in texts if text.startswith('records/')} & replaced
    files = {index['entries'][name]['file'] for name in held if name in index['entries']}
    held |= {name for name in replaced if index['entries'].get(name, {}).get('file') in files}
    folders = set()
    for name in held:
        texts.add('records/' + name_path(name) + '.md')
        folders |= {name_path(name), name_path(statement_of(name) or name)}
    texts |= {'approaches/' + relative for relative in change['approaches']
              if PurePosixPath(relative).parent.as_posix() in folders}
    carried = ({'records/' + relative for relative in change['records']}
               | {'approaches/' + relative for relative in change['approaches']}
               | {'questions/' + relative for relative in change['understanding']})
    texts &= carried
    questions = {question_id(PurePosixPath(text).stem) for text in texts if text.startswith('questions/')}
    return {'replace': sorted(held), 'texts': sorted(texts),
            'resolutions': [item['id'] for item in change['resolutions']
                            if question_id(item.get('question')) in questions]}


def withhold(change, withheld):
    """A candidate's change without what `withheld` holds back (separate): its replacements, records, approach
    entries, understanding texts and resolutions. The lists of the change are copied, and `change` is left as it
    is."""
    texts = set(withheld.get('texts', ()))
    return {**change,
            'replace': [item for item in change['replace'] if item['declaration'] not in withheld.get('replace', ())],
            'records': [relative for relative in change['records'] if 'records/' + relative not in texts],
            'approaches': [relative for relative in change['approaches'] if 'approaches/' + relative not in texts],
            'questions': [item for item in change.get('questions', []) if item['id'] not in withheld.get('questions', ())],
            'understanding': [relative for relative in change['understanding'] if 'questions/' + relative not in texts],
            'resolutions': [item for item in change['resolutions'] if item['id'] not in withheld.get('resolutions', ())]}


def carries_anything(change):
    """After a conflict, does the remainder still contain material for the canon?

    Module and folder descriptions count because they update the index. The change log description
    does not count here. A conflict-free proposal can consist of that description alone.
    """
    return any(change[key] for key in ('modules', 'replace', 'records', 'approaches', 'understanding', 'questions',
                                       'resolutions', 'module_lines', 'folder_descriptions'))


def sync_tree(source, target):
    """Make a module root hold exactly the files of another, changing only the files that differ.

    The canon is read by running sessions, and on Windows a folder with an open file cannot be renamed.
    So the canon's module root is never swapped as a whole: each changed file is replaced by itself and
    a file that is gone from the source is removed, each with the runtime's retry for a file that a
    reader holds for a moment. Doing it again after an interruption completes it."""
    source, target = Path(source), Path(target)
    wanted = set()
    for path in sorted(p for p in source.rglob('*') if p.is_file()):
        relative = path.relative_to(source)
        wanted.add(relative.as_posix())
        destination = target / relative
        data = path.read_bytes()
        if destination.is_file() and destination.read_bytes() == data:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + '.installing')
        # On the disk before it takes its name. The runner saves, through to the disk, that the publication is
        # installed and then removes the stage these files came from; after a loss of power the canon must not
        # hold, under that record, a file whose content never arrived there.
        with temporary.open('wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(temporary, destination)
    for path in sorted(p for p in target.rglob('*') if p.is_file()):
        if path.relative_to(target).as_posix() not in wanted:
            remove_file(path)


def copy_tree(source, target):
    """A fresh copy of a module root; the copy is what a session or the runner builds."""
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)


def copy_canon(instance, target, revision):
    """A fresh copy of the canon's module root, as copy_tree makes it, for a command that read the index at
    `revision`; CanonError when the copy cannot be taken for the library of that revision.

    The runner puts a publication into the canon while sessions run their commands: each changed module by
    itself, then the removal of each module that is gone, then the index (Runner.install_canon). A copy made
    meanwhile can hold one module as the publication leaves it and another as it was, or fail on a file that
    went away under it, and what is built on it then fails for a reason that is in no file of the session.
    The runner saves that a publication has reached the stage `commit` before it writes into the canon, and
    that it is installed once the index is in place (Runner.publish). So the saved state is read after the
    copy, and the index after the state. Between those saves the files can contain a mixture of revisions.
    If the runner stopped during installation, the mixture can persist until recovery. Read the state first
    so an installation that finishes between the two reads shows up in the index revision."""
    instance = Path(instance)
    canon = Canon(instance)
    failed = None
    try:
        copy_tree(canon.lean, target)
    except OSError as exc:
        failed = exc
    publication = read_json(instance / 'runner/state.json').get('publication') or {}
    installing = (publication.get('stage') == 'commit' and not publication.get('installed')
                  and bool(publication.get('changed') or publication.get('removed')))
    if installing or canon.load_index()['revision'] != revision:
        shutil.rmtree(target, ignore_errors=True)
        raise RevisionChanged('The canon changed or a publication was in progress during this command. '
                         'The command discarded its copy of the library. Check the current sources '
                         'and run the command again')
    if failed is not None:
        raise failed


# ----------------------------------------------------------------------------- extraction

def lean_name(name):
    return '`' + name


def extraction_source(library, modules, pairs, imports=None):
    """A plain Lean file that prints one JSON row for every constant of the named modules.

    It is not a `module` file, so it reads the private data of the modules it imports and sees the
    proof terms. A row gives what Lean alone can know: the kind, the source span, the printed
    statement, hashes of the statement, the canon constants the statement and the proof use, the
    library theorems the proof uses, whether the constant's own term contains `sorry`, and the axioms
    the constant depends on. `statement` hashes the internal type string (including binder names)
    and the universe parameter count. `term` is Lean's expression hash, which ignores binder names.
    `match_hash` pairs the count with that hash after numbering universe parameters in declaration order.

    The axioms are the answer of `Lean.collectAxioms`, the function behind `#print axioms`: every
    axiom reached from the constant through everything it uses, in the canon and in the imported
    library alike, in the environment this file loads. No other part of do-math works out axioms.
    Lean 4.36 keeps that answer for every declaration in the compiled module, so asking costs a
    lookup. The answer for a declaration of a module is as current as the module's compiled form:
    it changes only when the module is compiled again, and the broker compiles a module again
    whenever the compiled output of a module it imports changed, which includes a change in the
    axioms of any declaration there (lean_broker.module_key). The modules to extract are therefore
    the changed ones and every module that imports one of them (with_importers).

    Which rows are elements, and how auxiliary declarations fold into them, is decided in update_index.
    A pair asks whether two declarations state the same proposition, or whether one states the negation
    of the other. Lean finds a declaration only in a module the file imports, directly or through others.
    The file imports `imports` when it is given, which can name more modules than those extracted, and
    the extracted modules otherwise.

    The rows are printed by one command that visits every constant once. Lean limits the work of a
    command by default, and that limit is lifted for this one: its work grows with the canon, and a
    canon of a few thousand constants passed the default after a third of its rows, every time."""
    imports = '\n'.join('import ' + m for m in (modules if imports is None else imports))
    targets = ', '.join(lean_name(m) for m in modules)
    listed = ', '.join(f'("{kind}", {lean_name(a)}, {lean_name(b)})' for kind, a, b in pairs)
    return f'''import Lean
{imports}
open Lean Meta

namespace {EXTRACT_MODULE}

def targets : Array Name := #[{targets}]
def library : Name := {lean_name(library)}
def pairs : Array (String × Name × Name) := #[{listed}]

def fnv (seed : UInt64) (s : String) : UInt64 :=
  s.foldl (fun h c => (h ^^^ c.toNat.toUInt64) * 1099511628211) seed

def moduleOf (env : Environment) (c : Name) : Option Name :=
  (env.getModuleIdxFor? c).map fun i => env.header.moduleNames[i.toNat]!

def inCanon (env : Environment) (c : Name) : Bool :=
  match moduleOf env c with
  | some m => m.getRoot == library
  | none => false

def kindOf (ci : ConstantInfo) : String :=
  match ci with
  | .thmInfo _ => "theorem" | .defnInfo _ => "def" | .axiomInfo _ => "axiom"
  | .opaqueInfo _ => "opaque" | .inductInfo _ => "inductive" | .ctorInfo _ => "ctor"
  | .recInfo _ => "rec" | .quotInfo _ => "quot"

def row (env : Environment) (name : Name) (ci : ConstantInfo) : MetaM Json := do
  let ranges ← findDeclarationRanges? name
  let span : Json := match ranges with
    | some r => toJson #[r.range.pos.line, r.range.pos.column, r.range.endPos.line, r.range.endPos.column]
    | none => Json.null
  let value : Array Name := match ci with
    | .thmInfo v => v.value.getUsedConstants
    | .defnInfo v => v.value.getUsedConstants
    | .opaqueInfo v => v.value.getUsedConstants
    | .inductInfo v => v.ctors.toArray
    | _ => #[]
  let typeUses := ci.type.getUsedConstants
  let used := typeUses ++ value
  let mut lib : Array Name := #[]
  for d in used do
    if !inCanon env d then
      if let some (.thmInfo _) := env.find? d then
        if !lib.contains d then lib := lib.push d
  let axioms ← collectAxioms name
  let sig ← try
      let f ← (PrettyPrinter.ppSignature name : MetaM _)
      pure (f.fmt.pretty 100)
    catch _ => pure (toString (← ppExpr ci.type))
  let text := toString ci.type ++ "|" ++ toString ci.levelParams.length
  let prop ← try isProp ci.type catch _ => pure false
  let levels := (List.range ci.levelParams.length).map fun i => mkLevelParam (Name.num Name.anonymous i)
  let normalized := ci.type.instantiateLevelParams ci.levelParams levels
  return Json.mkObj [
    ("name", toString name), ("kind", kindOf ci), ("module", toString ((moduleOf env name).getD .anonymous)),
    ("private", isPrivateName name), ("internal", (privateToUserName name).isInternal),
    ("user", toString (privateToUserName name)), ("span", span), ("sig", sig), ("prop", prop),
    ("statement", toString (fnv 14695981039346656037 text) ++ "-" ++ toString (fnv 1099511628211 text)),
    ("term", toString ci.type.hash),
    ("match_hash", toString levels.length ++ "-" ++ toString normalized.hash),
    ("type_uses", toJson ((typeUses.filter (inCanon env)).map toString)),
    ("value_uses", toJson ((value.filter (inCanon env)).map toString)),
    ("library", toJson (lib.map toString)), ("sorry", used.contains ``sorryAx),
    ("collected", toJson (axioms.map toString))]

def samePair (env : Environment) (kind : String) (a b : Name) : Bool :=
  match env.find? a, env.find? b with
  | some ca, some cb =>
    if ca.levelParams.length != cb.levelParams.length then false
    else
      let ta := ca.type.instantiateLevelParams ca.levelParams (cb.levelParams.map mkLevelParam)
      if kind == "negation" then ta == mkApp (mkConst ``Not) cb.type else ta == cb.type
  | _, _ => false

def run : MetaM Unit := do
  let env ← getEnv
  for (name, ci) in env.constants.map₁.toList do
    if let some m := moduleOf env name then
      if targets.contains m then
        IO.println ("{ROW_MARK}" ++ (← row env name ci).compress)
  for (kind, a, b) in pairs do
    IO.println ("{ROW_MARK}" ++ (Json.mkObj [("pair", kind), ("a", toString a), ("b", toString b),
      ("holds", samePair env kind a b)]).compress)
  IO.println ("{ROW_MARK}" ++ (Json.mkObj [("done", true)]).compress)

set_option maxHeartbeats 0 in
#eval run

end {EXTRACT_MODULE}
'''


# The identity of the extraction apart from the modules and pairs it is asked about.
EXTRACTION = sha256_text('private dependencies v2\n' + extraction_source('', [], []))[:16]


def parse_rows(output):
    """The rows an extraction printed, or an error when its last line never came."""
    rows, pairs, done = [], {}, False
    for line in output.splitlines():
        if not line.startswith(ROW_MARK):
            continue
        row = json.loads(line[len(ROW_MARK):])
        if 'done' in row:
            done = True
        elif 'pair' in row:
            pairs[row['pair'] + '|' + row['a'] + '|' + row['b']] = bool(row['holds'])
        else:
            rows.append(row)
    if not done:
        raise CanonError('The extraction did not finish. Read the Lean output for this build.')
    return rows, pairs


def contains(outer, inner):
    return (outer[0], outer[1]) <= (inner[0], inner[1]) and (inner[2], inner[3]) <= (outer[2], outer[3])


def update_index(index, rows, pairs, lean_root, revision, modules=()):
    """The structural index after the named modules were extracted again.

    The rows replace everything the index held for the modules extracted, which are those named and
    those of the rows; a module that now declares nothing has no rows. An entry is a declaration the
    author wrote: it has a source span, a public name, and its span is not inside the span of a
    declaration whose name it extends (a structure's fields and constructor are inside the
    structure). Every other constant of the canon is auxiliary. An auxiliary generated under an
    entry of its own module belongs to that entry: it counts as that entry wherever it is used, and
    what it uses is the entry's as well. An auxiliary that belongs to no entry, such as a private
    helper, is replaced by what it uses. The index keeps under `hidden` what each such auxiliary was
    replaced by, because a later extraction of another module has to pass through it and no longer
    has its row.

    Two things are recorded about an entry's proof, and they answer different questions.

    `axioms` is what Lean reported for the declaration (the row's `collected`): every axiom its proof
    depends on through everything it uses. It is stored as Lean gave it and nothing is added to it
    here. Formality requires a complete proof and only allowed axioms (beyond_allowed), so a
    `sorry` anywhere below it, an axiom the author declared, and the axiom that `native_decide`
    generates for each computation all keep it from being formal.

    `lean_proof` says whether the declaration's own proof is written out: `sorry` when the term of the
    declaration, or of an auxiliary that is folded into it, contains `sorry`, and `complete` otherwise.
    It does not look into the entries the proof names. A proof that is complete and names a statement
    still open is a proof, of this statement from that one, and the standing of statements and the
    frontier are built on that.

    `hidden` also names every axiom of the canon that is no entry, whether the author wrote it as
    private or Lean generated it, because a candidate that declares an axiom is refused (check_applied)."""
    lean_root = Path(lean_root)
    modules = set(modules) | {row['module'] for row in rows}
    entries, aux, hidden = retained_declarations(index, modules)
    raw = {row['name']: row for row in rows}
    candidates = [row for row in rows if row['span'] and not row['private'] and not row['internal']
                  and row['kind'] in ENTRY_KINDS]
    # Only a strict prefix in the same module can enclose a declaration.
    # Compare name components so a dot inside «…» stays part of one component.
    spans = {}
    for row in candidates:
        parts = tuple(name_parts(row['name']))
        spans.setdefault((row['module'], parts), []).append(row['span'])
    new = {}
    for row in candidates:
        parts = tuple(name_parts(row['name']))
        inside = any(contains(span, row['span'])
                     for length in range(1, len(parts))
                     for span in spans.get((row['module'], parts[:length]), ()))
        if not inside:
            new[row['name']] = row
    known = set(entries) | set(new)

    # A source-level private declaration can share a namespace with a public
    # definition or theorem. Trace it through its callers, including any helpers
    # generated beneath it. A shared name prefix alone creates no dependency.
    private = {(row['module'], tuple(name_parts(row['user']))) for row in rows
               if row['private'] and not row['internal'] and row['span'] and row['kind'] in ENTRY_KINDS}

    def parent(row):
        # Only an entry of the same module: that entry is extracted together with the auxiliary, so
        # what the auxiliary uses can be made the entry's. An entry elsewhere is not touched.
        parts = name_parts(row['user'])
        if row['private'] and any((row['module'], tuple(parts[:n])) in private
                                  for n in range(1, len(parts) + 1)):
            return None
        for length in range(len(parts) - 1, 0, -1):
            prefix = '.'.join(parts[:length])
            if prefix in new and new[prefix]['module'] == row['module']:
                return prefix
        return None

    for row in rows:
        if row['name'] not in new:
            aux[row['name']] = parent(row)

    def resolve(name, owner, seen, into, folded):
        """Add to `into` the entries that a used canon constant stands for, seen from `owner`.

        `folded` receives what the auxiliaries passed through on the way bring with them: the library
        theorems they use, and whether one of them contains `sorry`."""
        if name in known:
            if name != owner:
                into.add(name)
            return
        target = aux.get(name)
        if target is not None and target != owner:
            into.add(target)
            return
        if name in seen:
            return
        row = raw.get(name)
        if row is None:
            # An auxiliary of a module that is not extracted now: what it was replaced by when its module was.
            kept = hidden.get(name)
            if kept is not None:
                seen.add(name)
                folded['sorry'] = folded['sorry'] or kept['sorry']
                folded['library'].update(kept['library'])
                into.update(used for used in kept['uses'] if used != owner)
            return
        seen.add(name)
        folded['sorry'] = folded['sorry'] or row['sorry']
        folded['library'].update(row['library'])
        for used in row['type_uses'] + row['value_uses']:
            resolve(used, owner, seen, into, folded)

    # The auxiliaries that belong to each entry, in the order of the rows. They are gathered once, so that an
    # extraction of the whole library does not go through every row again for every entry.
    owned = {}
    for child in rows:
        owner = aux.get(child['name'])
        if owner is not None:
            owned.setdefault(owner, []).append(child['name'])
    # The text of each module file, read once for all the entries that the module declares.
    sources = {}
    for name, row in new.items():
        statement_uses, uses = set(), set()
        folded = {'library': set(row['library']), 'sorry': row['sorry']}
        seen = {name}
        for used in row['type_uses']:
            resolve(used, name, seen, statement_uses, folded)
        for used in row['value_uses']:
            resolve(used, name, seen, uses, folded)
        for child in owned.get(name, ()):
            if child not in seen:
                resolve(child, name, seen, uses, folded)
        relative = module_file(row['module'])
        if relative not in sources:
            sources[relative] = (lean_root / relative).read_text(encoding='utf-8').replace('\r\n', '\n').split('\n')
        lines = sources[relative]
        entries[name] = {
            'name': name, 'kind': row['kind'], 'module': row['module'], 'file': relative, 'span': row['span'],
            'source_sha': sha256_text(declaration_from_lines(lines, row['span'])),
            'statement': row['sig'], 'statement_hash': row['statement'], 'prop': bool(row['prop']),
            'statement_uses': sorted(statement_uses), 'uses': sorted(uses - {name}),
            'library': sorted(folded['library']), 'axioms': sorted(row['collected']),
            'lean_proof': None if row['kind'] not in ('theorem', 'def', 'opaque')
            else 'sorry' if folded['sorry'] else 'complete'}
        if row['kind'] == 'theorem':
            entries[name]['match_hash'] = row.get('match_hash', row.get('term'))
    for row in rows:
        name = row['name']
        if name in new or (aux.get(name) is not None and row['kind'] != 'axiom'):
            continue
        uses, folded = set(), {'library': set(), 'sorry': False}
        if aux.get(name) is None:
            resolve(name, None, set(), uses, folded)
        hidden[name] = {'module': row['module'], 'user': row['user'], 'axiom': row['kind'] == 'axiom',
                        'generated': bool(row['internal']), 'uses': sorted(uses),
                        'library': sorted(folded['library']), 'sorry': folded['sorry']}
    table = dict(index['modules'])
    for module in sorted(modules):
        relative = module_file(module)
        if (lean_root / relative).is_file():
            table[module] = {'file': relative, 'sha256': hashlib.sha256((lean_root / relative).read_bytes()).hexdigest()}
        else:
            table.pop(module, None)
    return {'revision': revision, 'modules': table, 'entries': entries, 'aux': aux, 'hidden': hidden,
            'pairs': {**index['pairs'], **pairs},
            'matches': surviving_matches(index, entries),
            **({'match_check_failed': index['match_check_failed']} if 'match_check_failed' in index else {})}


def retained_declarations(index, modules):
    """Keep declarations outside the modules being removed or extracted again."""
    entries = {n: e for n, e in index['entries'].items() if e['module'] not in modules}
    hidden = {n: item for n, item in index['hidden'].items() if item['module'] not in modules}
    # An auxiliary without an owning entry has its module recorded in hidden.
    aux = {n: owner for n, owner in index['aux'].items()
           if (n in hidden if owner is None else owner in entries)}
    return entries, aux, hidden


def drop_modules(index, modules):
    """The index without the entries of modules that no longer exist."""
    modules = set(modules)
    entries, aux, hidden = retained_declarations(index, modules)
    return {**index, 'entries': entries, 'aux': aux, 'hidden': hidden,
            'modules': {m: v for m, v in index['modules'].items() if m not in modules}}


def beyond_allowed(entry, allowed):
    """What keeps a statement from being proved in Lean from the allowed axioms; empty when it is so proved.

    These are the axioms Lean reported for the declaration that are not allowed: `sorryAx` for a `sorry`
    anywhere below it, an axiom declared in the canon, the axiom of a `native_decide`. `sorryAx` is
    named as well when the declaration's own proof is not complete although Lean's list is without it.
    That happens when the `sorry` stands in an auxiliary declared under the entry's name which the
    entry's own term does not reach: the auxiliary's open proof counts as the entry's (update_index).

    `sorryAx` is not allowed whatever `allowed` holds. The commands that read the research take the list from
    settings.json as the file stands (knowledge.new_model), also while it holds an edit that settings.validate
    refuses, so that check does not keep the name out of the list given here."""
    found = set(entry['axioms']) - (set(allowed) - {'sorryAx'})
    if entry['lean_proof'] == 'sorry':
        found.add('sorryAx')
    return sorted(found)


def statement_scope(indexes, names):
    """The names of the entries that the statements of `names` rest on in any of the given indexes, `names`
    among them.

    `indexes` holds the entries of each index: of one, or of the two that a comparison is between. The walk
    starts at each of `names` and goes to every entry its statement names, and from a definition also to
    what its body names, since the body of a definition is part of what a statement built on it says. A
    theorem met on the way is followed by its statement alone, whatever its proof names. What is reached is
    followed in every index, so a dependency that only one of them has is reached as well."""
    reached, pending = set(), list(names)
    while pending:
        current = pending.pop()
        if current in reached:
            continue
        reached.add(current)
        for entries in indexes:
            entry = entries.get(current)
            if entry is not None:
                pending += entry['statement_uses'] + ([] if entry['kind'] in STATEMENT_KINDS else entry['uses'])
    return reached


def statement_differences(first, now, name, earlier='the first commit'):
    """How a statement, with every definition under it, differs between two indexes of one canon.

    `first` is the index as the instance's first commit has it and `now` the index as it stands. The
    result is empty when the comparison finds the statement of `name` the same in both, and otherwise
    says what differs. The comparison covers `name` and every entry its statement rests on in either
    index (statement_scope). A theorem met on the way counts by its statement alone, whatever its proof
    became. Each entry reached must be in both indexes with the same kind and the same statement hash
    (`statement_hash`), and a definition also with the same source text (`source_sha`).

    The statement hash covers Lean's internal type string, including binder names, and the number
    of universe parameters (extraction_source). Moving a declaration can change a generated binder
    name alone. The reviewer of the root (Runner.check_root) or the package editor judges what a
    difference means. The latter also gets the comparison without binder names when available
    (finalize.Run.statement_found).

    The comparison reads the two indexes and compiles nothing. What it cannot see is a declaration
    that is no entry, such as a private helper of a definition, and a definition whose unchanged text
    Lean would read as another term.

    The finalize pipeline compares the library before and after one of its steps in the same way
    (finalize.Run.main_changed). Pass `earlier=None` when the caller names the baseline once for the list."""
    before, after = first['entries'], now['entries']
    found = []
    for current in statement_scope((before, after), [name]):
        old, new = before.get(current), after.get(current)
        if old is None or new is None:
            found.append(f'{current} is part of the statement or its dependencies but is missing '
                         + (f'from {earlier or "the earlier library"}' if old is None else 'from the current canon'))
        elif old['kind'] != new['kind']:
            found.append(f"{current} was declared as {old['kind']} and is now declared as {new['kind']}")
        elif old['statement_hash'] != new['statement_hash']:
            found.append(f'the statement hash of {current} differs' + (f' from the one in {earlier}' if earlier else ''))
        elif old['kind'] not in STATEMENT_KINDS and old['source_sha'] != new['source_sha']:
            found.append(f'the text defining {current} differs' + (f' from the version in {earlier}' if earlier else ''))
    return sorted(found)


# ----------------------------------------------------------------------------- building through the broker

def start_build(instance, lean_root, library, session, expect_mb, extract, pairs, fresh=False, targets=None,
                index=None, unmeasured=None, standing=()):
    """Queue one broker build of the library under lean_root, with an extraction of the named modules.

    `expect_mb` is the memory estimate that goes with every module the build compiles. With None the broker's
    client takes it from what the broker has measured of compiles with the targets' imports, and for imports
    it has not measured from `unmeasured` or, without that, from the instance's settings
    (lean_broker.default_estimate).

    The extraction file is one more target of the same build, so it is compiled after the modules it
    imports and its output is kept with the build like any target's. A pair can name a declaration in a
    module that no extracted module imports. This holds both for the claims in `pairs` and for the
    previously confirmed pairs that `prepare` and `verify` pass in `standing` for their reports.
    The extraction therefore imports the modules of the declarations in both lists. `index`
    is the index of the canon that the tree under lean_root was copied from, and it gives the module of
    each declaration that canon has. A module the change left as it was still holds its declarations. A
    declaration the change brought or moved stands in a module the change wrote, and such a module is
    among the extracted ones (with_importers). The compile of the extraction loads every module the file imports, with its
    proofs, so the file imports these modules and no others. Without `index` it imports every module of
    the library. Returns the build ID."""
    from lean_broker import Paths, build
    lean_root = Path(lean_root)
    names = [module for module, _ in library_modules(lean_root, library)]
    if not names:
        raise CanonError(f'no module of the library {library} under {lean_root}')
    files = [str(lean_root / module_file(m)) for m in (targets if targets is not None else names)]
    asked = [*pairs, *standing] if standing else pairs
    if extract or asked:
        imports = None
        if asked and index is None:
            imports = names
        elif asked:
            named = {index['entries'][name]['module'] for _, declaration, target in asked
                     for name in (declaration, target) if name in index['entries']}
            imports = sorted(set(extract) | (named & set(names)))
        if standing:
            # Look up modules by the names Lean printed. For source, quote their components as for records:
            # Lean can print a name such as Small.alt✝ without the « » it needs here.
            pairs = list(pairs) + [(kind, path_name(name_path(a)), path_name(name_path(b))) for kind, a, b in standing]
        write_text(lean_root / (EXTRACT_MODULE + '.lean'), extraction_source(library, extract, pairs, imports))
        files.append(str(lean_root / (EXTRACT_MODULE + '.lean')))
    return build(Paths(instance), lean_root, files, expect_mb, session, fresh_targets=fresh,
                 unmeasured=unmeasured)['build']


def build_outcome(instance, build_id):
    """None while the build runs; afterwards whether it succeeded, what failed, and the extracted rows."""
    from lean_broker import FINISHED, Paths, job_record
    paths = Paths(instance)
    record = job_record(paths, build_id)
    if record is None:
        raise CanonError('unknown build: ' + build_id)
    if record['status'] == 'duplicate':
        return build_outcome(instance, record['duplicate_of'])
    if record['status'] not in FINISHED:
        return None

    def logs(entry):
        if entry.get('job'):
            folder = paths.job(entry['job'])
            return folder / 'stdout.log', folder / 'stderr.log'
        return paths.cache / (entry['key'] + '.stdout.log'), paths.cache / (entry['key'] + '.stderr.log')

    def read(path):
        return path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''

    errors = []
    modules = record.get('modules', {})
    for name, entry in modules.items():
        good = entry.get('status') == 'cached' or (entry.get('status') == 'finished' and entry.get('exit_code') == 0)
        if not good:
            out, err = logs(entry) if entry.get('job') or entry.get('key') else (None, None)
            parts = [(path, read(path)) for path in (out, err) if path]
            text = ''.join(content for _, content in parts).strip()
            # The end of the output is given, and where that is not all of it the text says so first and names
            # the files that hold the whole. What is left out can hold the first error Lean reported, and a
            # compile can print far more than its diagnostics, as the compile of the extraction does, which
            # prints the rows of the index before the error that ends it. What is given here is written into the
            # receipt of `prepare`, printed for the session, and, for a publication, kept in the runner's state as
            # the reason and handed to the next peer, so the whole output would make all of these that much larger.
            shown = text[-4000:]
            if len(shown) < len(text):
                held = ' and '.join(str(path) for path, content in parts if content)
                shown = (f'[the last {len(shown):,} of the {len(text):,} characters that the compile printed; '
                         f'the whole output is in {held}]\n{shown}')
            errors.append({'module': name, 'status': entry.get('status'), 'exit_code': entry.get('exit_code'),
                           'reason': entry.get('reason'), 'output': shown})
    if record['status'] != 'finished' and not errors:
        errors.append({'module': None, 'status': record['status'], 'reason': record.get('reason'), 'output': ''})
    outcome = {'ok': not errors, 'build': record['id'], 'errors': errors, 'rows': [], 'pairs': {}}
    if outcome['ok'] and EXTRACT_MODULE in modules:
        try:
            outcome['rows'], outcome['pairs'] = parse_rows(read(logs(modules[EXTRACT_MODULE])[0]))
        except (CanonError, ValueError) as exc:
            outcome.update(ok=False, errors=[{'module': EXTRACT_MODULE, 'status': 'failed', 'reason': str(exc), 'output': ''}])
    return outcome


def wait_build(instance, build_id, timeout=None):
    """The outcome of a build, or None when the timeout passes first; the build continues either way.

    A build makes progress only while a broker is alive. Like the broker's own `wait`, this asks for
    one every few seconds, and reports that none came instead of waiting without end. The waiting is
    the broker client's (`lean_broker.await_record`), which looks for the build's result file and does
    not read the broker's whole state at every look."""
    from lean_broker import Paths, await_record
    outcome = build_outcome(instance, build_id)
    if outcome is not None:
        return outcome
    _, _, ended = await_record(Paths(instance), build_id, timeout)
    return build_outcome(instance, build_id) if ended else None


BUILD_AGAIN = 2  # how often a library is built again after a compile of its build did not run to its end


def ended_early(errors):
    """Whether a build failed only because compiles did not run to their end, which says nothing about its sources.

    `errors` are those of build_outcome. Lean's verdict on a module is an exit code from 1 up to 2**31 - 1.
    A compile that the operating system ended has a negative code, a POSIX signal, or a Windows code of 2**31
    and above, and a job that left no exit code is `failed` with the code None, as the broker tells them
    (lean_broker.Broker.finish). A module that waited for such a module is `failed` without a code as well. An
    error that carries no exit code of a compile is another matter: the broker refused the build for its sources
    before any compile (an import cycle, a file that cannot be read, an import under the library's name whose
    file is missing), or the output of the extraction could not be read.

    Such a build is made again, BUILD_AGAIN times at the most, before its failure is taken for one of the
    sources: by the runner for the candidate of a publication (Runner.advance_build), and by the finalize
    pipeline for a library of its run (finalize.Run.build)."""
    def early(error):
        code = error.get('exit_code', 0)
        return (error['status'] == 'failed' and code is None) or (
            error['status'] == 'finished' and code is not None and not 0 < code < 2 ** 31)

    return all(early(error) for error in errors)


# ----------------------------------------------------------------------------- validating a candidate against its index

def required_pairs(records_by_path):
    """The (kind, declaration, target) pairs that records claim: another proof of, or a refutation of."""
    pairs = []
    for path, record in records_by_path.items():
        name = path_name(path)
        if record['meta'].get('proves'):
            pairs.append(('same', name, record['meta']['proves']))
        if record['meta'].get('refutes'):
            pairs.append(('negation', name, record['meta']['refutes']))
    return pairs


def confirmed_pairs(index):
    """The (kind, declaration, target) pairs between two entries of the index that Lean confirmed.

    The index keeps Lean's answer to a pair under the kind and the two names, joined by `|` (parse_rows). A Lean
    name can contain that character, so a split counts only if both names are entries in the index."""
    entries = index['entries']
    return [(kind, names[:at], names[at + 1:])
            for kind, _, names in (key.partition('|') for key, confirmed in index['pairs'].items() if confirmed)
            for at, char in enumerate(names)
            if char == '|' and names[:at] in entries and names[at + 1:] in entries]


def standing_pairs(index, modules):
    """The pairs that Lean confirmed for the canon whose index this is (confirmed_pairs) and that have a
    declaration the index has in one of `modules`: for the build of a candidate, the modules it extracts again
    and the modules the change removes (canon_tool.build_candidate).

    Lean's answer is about the two statements as Lean read them when the pair was asked about. A change can
    give a declaration another statement hash under its unchanged text, and that is reported to the session
    that judges the change (check_applied). Whether Lean still confirms the claims the declaration is part of
    bears on that judgment, and it is a comparison of two statements that Lean makes exactly and a session can
    hardly make by hand. So the build of a candidate asks Lean about these pairs again, and the report carries
    the answers (statement_relations). A build reads again the declarations of the modules it extracts and no
    others, and a declaration that the change takes out of its module stood in a module the change wrote,
    which is extracted (with_importers), or in one it removed."""
    modules = set(modules)
    entries = index['entries']
    return [(kind, declaration, target) for kind, declaration, target in confirmed_pairs(index)
            if entries[declaration]['module'] in modules or entries[target]['module'] in modules]


def statement_relations(old, new, name, answers):
    """Lean's answers in this build for pairs involving `name` that the old index marked as confirmed.

    Both declarations must remain. The merged index also holds earlier answers, so only pairs in this
    build's `answers` appear in the report."""
    return [{'claim': 'proves' if kind == 'same' else 'refutes', 'declaration': declaration, 'target': target,
             'confirmed': answers[key]}
            for kind, declaration, target in confirmed_pairs(old)
            if name in (declaration, target) and declaration in new['entries'] and target in new['entries']
            and (key := f'{kind}|{declaration}|{target}') in answers]


def surviving_matches(index, entries):
    # A rearrangement can move a theorem out of a deleted module. Its old entry has already
    # been dropped, but check_applied still requires the declaration to survive under this name.
    result = []
    for group in index.get('matches', ()):
        remaining = [name for name in group if name in entries]
        if len(remaining) > 1:
            result.append(remaining)
    return result


def combine_matches(index, links):
    """Keep equivalence classes of theorem types, separate from the relationships in reviewed records.
    Only comparisons Lean confirmed supply edges. Removing a name needn't disconnect the others."""
    groups = {g[0]: set(g) for g in index.get('matches', ())}
    owners = {n: head for head, group in groups.items() for n in group}
    for a, b in links:
        left, right = owners.get(a, a), owners.get(b, b)
        if left == right:
            continue
        if len(groups.get(left, ())) < len(groups.get(right, ())):
            left, right = right, left
        moving = groups.pop(right, {right})
        groups.setdefault(left, {left}).update(moving)
        owners.update(dict.fromkeys(moving, left))
    index['matches'] = sorted(sorted(group) for group in groups.values())


def match_plan(index, added, records):
    """Compare one representative per known class in each hash bucket touched by an addition.
    Only the additions are compared: a theorem of the canon whose statement the change alters is reported
    or refused by check_applied, and its place in a class is not asked about again here. A declared
    alternative already checked by the main build needs no second comparison. Older entries without a
    normalized hash can still match by printed type."""
    entries = index['entries']
    combine_matches(index, ((a, b) for kind, a, b in required_pairs(records)
                            if kind == 'same' and index['pairs'].get(f'same|{a}|{b}')))
    added = set(added)
    reps = {}
    for group in index['matches']:
        reps.update(dict.fromkeys(group, min(group, key=lambda n: (n in added, n))))
    fresh = {n for n in added if entries[n]['kind'] == 'theorem' and reps.get(n, n) == n}
    if not fresh:
        return []

    def hashes(item):
        return item['statement_hash'], item.get('match_hash')

    buckets = {key: set() for n in fresh for key in hashes(entries[n]) if key}
    for name, item in entries.items():
        if item['kind'] == 'theorem':
            for key in hashes(item):
                if key in buckets:
                    buckets[key].add(reps.get(name, name))
    return sorted({('same', a, b) for group in buckets.values() for a in group & fresh
                   for b in group if b not in fresh or a < b})


def confirm_matches(index, pairs, outcome):
    """A failed extra build leaves the research intact. Never use its results for settlement."""
    if not outcome['ok'] or any(f'same|{a}|{b}' not in outcome['pairs'] for _, a, b in pairs):
        index['match_check_failed'] = outcome['build']
        return
    combine_matches(index, ((a, b) for _, a, b in pairs if outcome['pairs'][f'same|{a}|{b}']))


def candidate_records(candidate, change):
    """The candidate's records by the name path of their file."""
    result = {}
    for relative in change['records']:
        text = (Path(candidate) / 'records' / relative).read_text(encoding='utf-8-sig')
        result[relative[:-3]] = parse_record(text, 'records/' + relative)
    return result


LEAN_TOKEN = re.compile(r":=|(?:«[^»]*»|[^\W\d][\w'!?]*)(?:\.(?:«[^»]*»|[^\W\d][\w'!?]*))*|\S")
NAME_COMPONENT = re.compile(r'«[^»]*»|[^.«»]+')


def name_forms(name):
    """The ways a source can write a reference to `name`: the name itself and each of its shorter forms, which
    leave out leading components and are read inside the namespaces those components open."""
    parts = NAME_COMPONENT.findall(name)
    return {'.'.join(parts[i:]) for i in range(len(parts))}


def first_difference(first, second, renames=()):
    """The position of the first token at which the token lists `first` and `second` differ, or None.

    A token of `first` may stand as another in `second` only where a pair of `renames` allows it: a pair is a
    set of the forms of the names that may be replaced and a set of the forms of the names that may take their
    place (name_forms)."""
    for number in range(max(len(first), len(second))):
        a = first[number] if number < len(first) else None
        b = second[number] if number < len(second) else None
        if a == b or (a is not None and b is not None and any(a in was and b in now for was, now in renames)):
            continue
        return number
    return None


def token_difference(old, new, renames=()):
    """Where the source text `new` departs from `old`, quoted around the first token that differs in each, or
    None where it is the same text: the same tokens, whatever the white space between them, apart from what
    `renames` allows (first_difference)."""
    first, second = LEAN_TOKEN.findall(old), LEAN_TOKEN.findall(new)
    number = first_difference(first, second, renames)
    if number is None:
        return None
    quote = lambda tokens: ' '.join(tokens[max(0, number - 3):number + 4]) or 'the end of the text'
    return f'"{quote(first)}" against "{quote(second)}"'


def retired_text(statement, proof, written, renames=()):
    """Whether `written`, the new text of the declaration a proof is retired into, is that declaration's own
    text up to a `:=`, its statement, followed by the text of the retired declaration from a `:=` on, its proof.

    Each `:=` of the two texts is tried, since a statement can hold one as well (a `let`). Where the proof of a
    declaration is not written after `:=`, as with equations that each begin with `|`, there is no such split
    and the retirement is refused."""
    head, tail, whole = LEAN_TOKEN.findall(statement), LEAN_TOKEN.findall(proof), LEAN_TOKEN.findall(written)
    for i in (i for i, token in enumerate(head) if token == ':='):
        if first_difference(head[:i], whole[:i], renames) is not None:
            continue
        if any(first_difference(tail[j:], whole[i:], renames) is None
               for j, token in enumerate(tail) if token == ':='):
            return True
    return False


def organizer_text_errors(old, new, change, sources, private, public):
    """The declarations of an organizer's change that do not stand in it as the canon now has them.

    `sources` holds the module root that `old` was extracted from, which is the canon now, and the one that `new`
    was extracted from. A declaration that stands in both indexes with another text has to be the canon's text
    apart from the references that a rearrangement turns: a reference to a retired declaration, which becomes a
    reference to the statement it was retired into, and a reference to a private declaration of the canon, one
    of `private`, which becomes a reference to a theorem of `public`, those that the change adds. The
    declaration a proof is retired into has its own text up to its proof and the text of the retired
    declaration from its proof on (retired_text).

    So a module that an organizer copied before another publication replaced a proof in it, and that it rewrites
    or from which it moves declarations, does not put the older proof back: the check reads the canon at the
    moment it is made, when the change is prepared and again when it is published, and the older text is then
    no longer the canon's. The same holds for a module that the change deletes: its declarations stand elsewhere
    in the change, retired or moved, and are read there."""
    old_root, new_root = (Path(root) for root in sources)
    files = {}

    def text(root, entry):
        path = root / entry['file']
        if path not in files:
            files[path] = path.read_text(encoding='utf-8').replace('\r\n', '\n').split('\n')
        return declaration_from_lines(files[path], entry['span'])

    def canon_text(name):
        entry = old['entries'][name]
        found = text(old_root, entry)
        if sha256_text(found) != entry['source_sha']:
            raise CanonError('A publication changed the canon during this check. Please '
                             'run the command again')
        return found

    moved = {item['alternative']: item['into'] for item in change['retire']}
    renames = [(name_forms(alternative), name_forms(into)) for alternative, into in moved.items()]
    if private and public:
        renames.append((set().union(*map(name_forms, private)), set().union(*map(name_forms, public))))
    errors = []
    try:
        for name in sorted(set(old['entries']) & set(new['entries'])):
            before, after = old['entries'][name], new['entries'][name]
            if name in moved.values() or before['source_sha'] == after['source_sha']:
                continue
            difference = token_difference(canon_text(name), text(new_root, after), renames)
            if difference:
                errors.append(f"{name} differs from its current declaration in the canon ({difference}). "
                              f"Compare {before['file']} in the canon with {after['file']} in the proposal. "
                              'Check for intervening publications. Start again from the current declaration, '
                              'redirect only references to proofs you retire or private lemmas you make public, '
                              'and prepare again')
        for alternative, into in sorted(moved.items()):
            if alternative not in old['entries'] or into not in old['entries'] or into not in new['entries']:
                continue  # refused with the retirement itself (check_applied)
            if not retired_text(canon_text(into), canon_text(alternative), text(new_root, new['entries'][into]),
                                renames):
                errors.append(f'To retire {alternative}, give {into} its original statement '
                              f'followed by the proof of {alternative}. Check both current declarations. '
                              f'Keep the text of {into} up to its `:=` and use the text of {alternative} '
                              'from its own `:=` onward. Prepare again')
    except CanonError as exc:
        return [str(exc)]
    return errors


def relationship_errors(model, records, added, replaced):
    """Check the relationships left by this exact selection of proofs, including earlier links.

    At initialization every record is new. At publication the caller supplies only
    the records that survived review and conflict resolution. Never infer a link
    from an advisory statement match.
    """
    previous = model['elements'] if model else {}
    errors = []
    if model and added:
        reserved = {name_path(n).casefold(): n for names in model['retired'].values() for n in names}
        for name in added:
            old = reserved.get(name_path(name).casefold())
            if old:
                errors.append(f'{name} would reuse the retired name {old}. Choose a fresh name to preserve '
                              'the history and approach entries of the earlier proof.')
    updates = {n: records[name_path(n)]['meta'] for n in [*added, *replaced] if name_path(n) in records}
    if not any(meta.get('proves') or previous.get(n, {}).get('refutes') for n, meta in updates.items()):
        return errors
    links = {n: item['proves'] for n, item in previous.items() if item['proves'] and n not in updates}
    links.update({n: meta['proves'] for n, meta in updates.items() if meta.get('proves')})
    heads = {}

    def head(name):
        path = {}
        while name in links and name not in heads:
            if name in path:
                cycle = list(path)[path[name]:] + [name]
                raise CanonError('Cycle in proves links: ' + ' -> '.join(cycle) +
                                 '. Choose one declaration to represent the statement and leave its proves field empty.')
            path[name] = len(path)
            name = links[name]
        root = heads.get(name, name)
        heads.update(dict.fromkeys(path, root))
        return root

    try:
        for name in links:
            head(name)
    except CanonError as exc:
        return errors + [str(exc)]
    # Transferring a negation to an equivalent declaration is safe only if
    # the resulting group still identifies the proposition it refutes.
    removed = [(n, previous[n]['refutes']) for n, meta in updates.items()
               if previous.get(n, {}).get('refutes') and previous[n]['refutes'] != meta.get('refutes')]
    if removed:
        remaining = {(head(n), head(item['refutes'])) for n, item in previous.items()
                     if n not in updates and item['refutes']}
        remaining.update((head(n), head(meta['refutes'])) for n, meta in updates.items() if meta.get('refutes'))
        for name, target in removed:
            if (head(name), head(target)) not in remaining:
                errors.append(f'{name} would lose the last refutes link to {target}. Keep the refutation '
                              'and link the other proof to it, or transfer the refutation to the new representative.')
    return errors


def statement_report(name, before, after):
    """What the index holds, before and after a change, of a declaration to which the change gives another
    statement hash (check_applied).

    The statement hash covers Lean's internal type string, including binder names, and the number of
    universe parameters (extraction_source). For a theorem, `match_hash` combines that count with the
    term hash after numbering universe parameters in declaration order. It ignores binder names.
    The report compares the two entries' `match_hash` values when both are available. The signatures
    in `statement_before` and `statement_after` can hide generated names and inferred instances, so
    they can read the same even when the hashes differ.

    A session reads the report in the summary of `prepare` or `verify`, in the receipt and in the result that
    `verify` leaves. There it also holds `relations`, the claims the declaration is part of with what Lean
    answered about them in that build (statement_relations), which the build of a candidate adds
    (canon_tool.build_candidate). The publication compares what it finds with those two files by
    `declaration` and `statement_hash_after` (Runner.advance_build), and its reports hold no `relations`."""
    if after['kind'] != 'theorem':
        match = 'not recorded: the index keeps this hash for theorems only'
    elif not before.get('match_hash') or not after.get('match_hash'):
        match = "not recorded: the canon's index entry has none"
    else:
        match = 'same' if before['match_hash'] == after['match_hash'] else 'different'
    return {'declaration': name, 'kind': after['kind'],
            'module_before': before['module'], 'module_after': after['module'],
            'source_text': 'unchanged' if before['source_sha'] == after['source_sha'] else 'changed',
            'statement_before': before['statement'], 'statement_after': after['statement'],
            'statement_hash_before': before['statement_hash'], 'statement_hash_after': after['statement_hash'],
            'match_hash': match}


def statement_report_words(report):
    """A statement report in words, for a refusal and for the reason of a publication that failed."""
    module = (f"It stands in {report['module_before']}" if report['module_before'] == report['module_after'] else
              f"It stands in {report['module_before']} in the canon and in {report['module_after']} with this change")
    match = {'same': 'is the same in both', 'different': 'differs as well'}.get(
        report['match_hash'], 'is ' + report['match_hash'])
    printed = (f"Lean prints the statement the same way in both: `{report['statement_after']}`."
               if report['statement_before'] == report['statement_after'] else
               f"Statement as printed in the canon: `{report['statement_before']}`. "
               f"Statement as printed with this change: `{report['statement_after']}`.")
    return (f"{report['declaration']} ({report['kind']}): the text of the declaration is {report['source_text']}, "
            f"and its statement hash is {report['statement_hash_before']} in the canon and "
            f"{report['statement_hash_after']} with this change. {module}. The hash that leaves binder names "
            f"out (match_hash) {match}. {printed}")


def proof_change_words(before, after, expected, found):
    """What a refusal says of a proof or a body that Lean made differently with a change: the dependencies it
    has now and had not, those it has no longer, and whether it is complete in Lean before and after.

    `before` and `after` are the two index entries. `expected` and `found` are the dependencies as the
    caller compares them, which for an organizer's change are those of the canon with the references the
    change redirects already turned."""
    words = {'complete': 'complete', 'sorry': 'open, with sorry', None: 'absent'}
    gained, lost = sorted(set(found) - set(expected)), sorted(set(expected) - set(found))
    parts = []
    if gained:
        parts.append('Dependencies added — ' + ', '.join(gained) + '.')
    if lost:
        parts.append('Dependencies removed — ' + ', '.join(lost) + '.')
    if before['lean_proof'] != after['lean_proof']:
        parts.append(f"Lean proof in the canon — {words[before['lean_proof']]}. "
                     f"With this change — {words[after['lean_proof']]}.")
    return ' '.join(parts)


def check_applied(old, new, change, records_by_path, existing_record, allowed_axioms, organizer=False, sources=None,
                  model=None, root=None):
    """What a candidate added and replaced, the reasons it cannot be published as it is, and what it reports.

    old and new are the index before and after the candidate. records_by_path maps the name path
    of each candidate record to the record; existing_record(name) gives the record the canon has
    for a declaration, or nothing. The refusals, under `errors`, are those a machine can decide: a
    statement hash or a kind that changed with the text of its declaration, a proof changed without
    a replacement, a declaration without a record, a record without a declaration, a claim of another
    proof or a refutation that Lean did not confirm, an axiom, a definition left open, a proof the
    candidate does not replace that Lean made anew from its unchanged text, and a theorem that Lean
    proves from the allowed axioms before the candidate and not after it.

    Outside the fixed scope below, a different statement hash under unchanged text gives a report in
    `statement_reports` (statement_report). The hash changes
    where Lean reads the same text as another term, as it can after a change in what the module imports,
    and it changes as well where only the name differs that Lean makes for a binder the author left
    unnamed, a name that holds the path of the module. Which of the two happened is judged by the session
    that prepared the candidate, and by the review of a peer's candidate, from the report and the sources.
    Each build checks the claims in the records it applies (required_pairs). For the session's judgment,
    `prepare` and `verify` also report Lean's answers about previously confirmed pairs (statement_relations).
    Publication asks only about the records it applies. Other pairs keep the earlier answers (update_index).
    `root` is the root declaration of the instance. For the root and for every declaration its statement
    rests on (statement_scope) the same finding is refused: the instance keeps the root as it was posed,
    and the comparisons that guard it are made by the statement hash (Runner.__init__, Runner.check_root,
    package.index_problems). Without `root` nothing is held in this way, as where the index before the
    change is empty.

    An organizer's change is held to the text of the canon as well. `sources` is then the pair of module
    roots that old and new were extracted from, and every declaration that stands in both indexes with
    another text has to be the canon's text, apart from the references a rearrangement turns: to a retired
    declaration, which become references to the statement it was retired into, and to a private declaration of
    the canon, which become references to a theorem the change adds (organizer_text_errors). This is what keeps
    a module that the organizer copied before another publication changed it from putting the older text back.
    The canon is read as it is at the moment of the check, so `prepare` and the publication each compare with
    the canon they apply the change to."""
    errors = []
    added = sorted(set(new['entries']) - set(old['entries']))
    removed = sorted(set(old['entries']) - set(new['entries']))
    replaced = sorted(item['declaration'] for item in change['replace'])
    retired = {item['alternative'] for item in change['retire']} if organizer else set()
    moved = {item['alternative']: item['into'] for item in change['retire']} if organizer else {}
    # The theorems an organizer adds. Each is proved in Lean from the allowed axioms (below), so a proof of the
    # canon may name one where it named a private declaration of its own module before (organizer_text_errors):
    # what that proof rests on is unchanged once the theorem is read as what its own proof names (folded).
    public = {name for name in added if new['entries'][name]['kind'] in STATEMENT_KINDS} if organizer else set()
    # The theorem that makes public a private declaration of the canon under the name it had there may stand
    # in the module the canon already has; the check below refuses any other new declaration in such a module.
    private = {item['user'] for key, item in old['hidden'].items()
               if key.startswith('_private.') and not item['generated']} if organizer else set()
    # The declarations whose statement hash the instance holds fixed: the root and what its statement rests on.
    fixed = statement_scope((old['entries'], new['entries']), [root]) if root else set()
    reports = []

    def folded(names, seen=frozenset()):
        """`names` with each theorem of `public` among them replaced by what its statement and proof name."""
        found = set()
        for name in names:
            if name in public and name not in seen:
                entry = new['entries'][name]
                found |= folded([*entry['uses'], *entry['statement_uses']], seen | {name})
            else:
                found.add(name)
        return found

    if set(removed) - retired:
        errors.append('declarations disappeared from the canon: ' + ', '.join(sorted(set(removed) - retired)))
    for item in change['retire'] if organizer else []:
        before, after = old['entries'].get(item['alternative']), new['entries'].get(item['into'])
        if item['alternative'] in new['entries'] or before is None or after is None:
            errors.append(f"To retire {item['alternative']} into {item['into']}, "
                          "remove the alternative declaration and keep the original one")
        else:
            found = folded(set(after['uses']) - {item['alternative']}) - {item['into']}
            expected = {moved.get(u, u) for u in before['uses']} - {item['into']}
            if found != expected or after['lean_proof'] != before['lean_proof']:
                errors.append(f"Transferring the proof of {item['alternative']} to {item['into']} changes its "
                              'dependencies or whether it is complete in Lean. '
                              + proof_change_words(before, after, expected, found)
                              + f" The proof that stands under {item['into']} after the transfer has to be the "
                              f"proof of {item['alternative']}, with the same dependencies and the same "
                              'completeness.')
    if organizer and sources is not None:
        errors += organizer_text_errors(old, new, change, sources, private, public)
    # The names that a module of a peer's change declares although the canon has them in another module.
    clashing = set()
    # The theorems whose proof is refused as changed without a replacement, which formality_lost does not refuse
    # a second time.
    remade = set()
    for name in sorted(set(new['entries']) & set(old['entries'])):
        before, after = old['entries'][name], new['entries'][name]
        original = before['module']
        if (organizer and original != after['module'] and original in old['modules']
                and new['modules'].get(original) == old['modules'][original]):
            # An incremental extraction can see the copy without importing the original module.
            clashing.add(name)
            errors.append(f"{name} appears in {after['module']} while {original} still declares it. "
                          f"Remove the declaration from {original} in the rearrangement, or leave it "
                          "in its original module and remove the copy.")
            continue
        if not organizer and before['module'] != after['module']:
            # A peer's change moves no declaration, so the name is declared a second time, in a module the change
            # adds: another publication brought the name in after this candidate was prepared. Lean compiles such
            # a module as long as it does not import the other one, and the rows of its extraction then give the
            # name to the new module (update_index). Published, the canon would hold two declarations of the
            # name, and no later module could import both modules.
            clashing.add(name)
            errors.append(f"{name} is declared in {after['module']} but already exists in {before['module']}. "
                          'Check what the existing declaration provides. Reuse it where it suffices. '
                          'If you have a different result or another proof worth keeping, choose a new name.')
            continue
        refusal = None
        if before['kind'] != after['kind']:
            refusal = (f"{name} is declared as {before['kind']} in the canon and as {after['kind']} with this "
                       'change. A declaration keeps its kind under its name.')
        elif before['statement_hash'] != after['statement_hash']:
            found = statement_report(name, before, after)
            if before['source_sha'] != after['source_sha']:
                refusal = (statement_report_words(found) + ' A declaration keeps its statement under its name, '
                           'binder names included, since the statement hash is taken with them. A different '
                           'statement enters under a new name.')
            elif name in fixed:
                refusal = (statement_report_words(found) + ' '
                           + (f'{name} is the root' if name == root else
                              f'The statement of the root {root} rests on {name}')
                           + '. The instance keeps the root as it was posed, and the comparisons that guard it '
                           'are made by this hash, so the statement hash of the root and of every declaration '
                           'its statement rests on has to stay the one the canon holds.')
            else:
                # The text is the one the canon has, and the extraction gives it another hash now: through what
                # the module imports (with_importers), or through the name Lean makes for a binder that has none,
                # since the hash is taken of the type as it prints with its binder names (extraction_source,
                # `text`). The declaration goes on to the checks below of what its body or its proof names.
                reports.append(found)
        if refusal:
            errors.append(refusal)
        elif name not in replaced and not organizer and before['source_sha'] != after['source_sha']:
            errors.append(f'the source of {name} changed although the candidate does not replace it')
        elif after['kind'] not in STATEMENT_KINDS and set(before['uses']) != set(after['uses']):
            # A tactic inside a definition can select a different lemma after an import.
            # Check the edge where it changed, even if all callers still name this definition.
            expected = {moved.get(u, u) for u in before['uses']} - {name}
            found = folded(after['uses']) - {name}
            if found != expected:
                errors.append(f'The dependencies of the definition {name} changed. '
                              + proof_change_words(before, after, expected, found)
                              + ' Check which lemma or instance Lean selected after the change to the imports. '
                              'The body of a definition is part of every statement built on it, so the '
                              'definition has to keep the dependencies it has in the canon.')
        elif (name not in replaced and not organizer and after['kind'] in STATEMENT_KINDS
              and (after['lean_proof'] != before['lean_proof'] or set(after['uses']) != set(before['uses']))):
            remade.add(name)
            # The text is the one the canon has, and Lean made another proof of it: what its module imports has
            # grown, as where a replacement adds to the imports of the module that holds the proof it replaces,
            # and a tactic of this proof now finds a lemma there. What a proof names decides what its statement
            # rests on (knowledge.settle), and no review has seen this proof.
            errors.append(f'The source of {name} is unchanged. Lean now reports different dependencies or a different '
                          'completion status for its proof. '
                          + proof_change_words(before, after, before['uses'], after['uses'])
                          + ' An added import can change what a tactic finds. Check which import affected this '
                          'proof. What a proof names decides what its statement rests on, and no review has read '
                          'this proof, so the candidate has to leave it as Lean made it for the canon. If a '
                          'replacement needs that import, consider a separate proof in a new module with '
                          '"proves" in its record')
        if name in replaced and before['kind'] not in STATEMENT_KINDS:
            errors.append(f'{name} is a definition; a definition is not replaced in place. '
                          'Remove it from "replace". To revise the explanation, supply just the record. '
                          'Changing the definition could alter the meaning of every declaration that uses it. '
                          'Give a new definition a new name.')
        if organizer and name not in moved.values():
            # A rearrangement moves declarations and turns references to a retired declaration into
            # references to the statement's own. Anything else it did to an element would be a change
            # of mathematics that no review has seen.
            if after['kind'] != 'theorem':
                if before['source_sha'] != after['source_sha']:
                    errors.append(f'the text of the definition {name} changed; a rearrangement moves a '
                                  'definition and does not rewrite it')
            elif (after['lean_proof'] != before['lean_proof']
                  or folded(set(after['uses']) - {name}) - {name} != {moved.get(u, u) for u in before['uses']} - {name}):
                remade.add(name)
                errors.append(f'The dependencies of {name} or the completeness of its Lean proof changed. '
                              + proof_change_words(before, after, {moved.get(u, u) for u in before['uses']} - {name},
                                                   folded(set(after['uses']) - {name}) - {name})
                              + ' A rearrangement leaves each argument as the canon has it. It can redirect '
                              'references to a retired proof or to a private theorem this change makes public')
            elif public & set(after['uses']) and (sorted(beyond_allowed(after, allowed_axioms))
                                                  != sorted(beyond_allowed(before, allowed_axioms))):
                # The theorem it names now is proved in Lean from the allowed axioms, and the private declaration
                # it named before need not have been: the proof would then become formal, which is a change in
                # what the proof establishes and not in where its parts stand.
                errors.append(f'{name} would depend on a different set of unapproved axioms. Check the new theorem '
                              'used in place of a private declaration. Unapproved axioms before the change — '
                              + (', '.join(sorted(beyond_allowed(before, allowed_axioms))) or 'none')
                              + '. Unapproved axioms after the change — '
                              + (', '.join(sorted(beyond_allowed(after, allowed_axioms))) or 'none')
                              + '. Keep the original reference to the private declaration.')
    errors += formality_lost(old, new, replaced, moved, clashing | remade, allowed_axioms)
    paths = {name_path(name): name for name in new['entries']}
    records = {}
    for path, record in records_by_path.items():
        name = paths.get(path)
        if name is None:
            errors.append(f'records/{path}.md belongs to no declaration of the canon after this change')
        else:
            records[name] = record
    standing_modules = {entry['module'] for entry in old['entries'].values()}
    for name in added:
        if new['entries'][name]['module'] in standing_modules and not (name in public and name in private):
            errors.append(f"{name} is declared in {new['entries'][name]['module']}, an existing module. Use "
                          'a new module for new declarations.'
                          + (' An organizer can make an existing private theorem public in its current module '
                             'under its original name.' if organizer else ''))
    for group in case_collisions(new['entries']):
        if set(group) & set(added):
            errors.append('the names ' + ', '.join(group) + ' differ only in the case of their letters, and their '
                          'record paths would collide on a case-insensitive file system. Choose another name.')
    for item in change['retire'] if organizer else []:
        after = new['entries'].get(item['into'])
        if after is None or item['alternative'] not in old['entries']:
            continue
        # The verdict follows the alternative's argument. The destination keeps its own relationships.
        moving = existing_record(item['alternative']) or {}
        destination = existing_record(item['into']) or {}
        record = records.get(item['into'])
        final = record or destination
        proof = moving.get('sections', {}).get('Proof', '').strip()
        if (final.get('sections', {}).get('Proof', '').strip() != proof
                or (after['lean_proof'] != 'complete' and (not record or not proof))):
            errors.append(f"after retiring {item['alternative']}, the record of {item['into']} needs the written "
                          'proof that stood in the record of the retired declaration. Copy that argument intact '
                          f"into `## Proof` in records/{name_path(item['into'])}.md. If the complete Lean proof "
                          'has no written argument, remove the displaced one. Keep an unfinished proof under '
                          'its separate name if it has no written argument')
        if any(final.get('meta', {}).get(key) != destination.get('meta', {}).get(key)
               for key in ('proves', 'refutes')):
            errors.append(f"Keep the original proves and refutes fields of {item['into']} when retiring "
                          f"{item['alternative']} into it")
    axiom_advice = (' As organizer, check that the proposed theorem falls within your authority and give '
                    'a complete Lean proof using only the allowed axioms.' if organizer else '')
    for name in added:
        entry = new['entries'][name]
        if name not in records:
            errors.append(f'{name} has no record; write records/{name_path(name)}.md')
        if entry['kind'] == 'axiom':
            errors.append(f'{name} is declared as an axiom. State a claim as a theorem or give a definition '
                          'for an object.' + axiom_advice)
        if entry['kind'] in ('def', 'opaque') and entry['lean_proof'] == 'sorry':
            errors.append(f'the definition {name} contains sorry; a definition has to be complete')
    for name, item in sorted(new['hidden'].items()):
        # An axiom the author wrote without making it an element. One that Lean generated has an internal
        # name; it is not refused, and what rests on it is simply not proved from the allowed axioms.
        if item['axiom'] and not item['generated'] and name not in old['hidden']:
            errors.append(f"{item['user']} is declared as an axiom in {item['module']}; state it as a theorem "
                          'if it expresses a claim, or give a definition for an object.' + axiom_advice)
    for name in replaced:
        if name in new['entries'] and name not in records and not existing_record(name):
            errors.append(f'{name} has no record; write records/{name_path(name)}.md')
    for name, record in records.items():
        entry = new['entries'][name]
        meta = record['meta']
        for key, kind in (('proves', 'same'), ('refutes', 'negation')):
            target = meta.get(key)
            if not target:
                continue
            if target not in new['entries']:
                errors.append(f'{name}: "{key}: {target}" names no declaration of the canon')
            elif entry['kind'] not in STATEMENT_KINDS or new['entries'][target]['kind'] not in STATEMENT_KINDS:
                # A definition has no standing (knowledge.settle), so neither end of the claim can be one.
                other = name if entry['kind'] not in STATEMENT_KINDS else target
                errors.append(f'{name}: "{key}: {target}" relates two theorems, and {other} is declared as '
                              f"{new['entries'][other]['kind']}; both the original statement and the declaration that proves "
                              'or refutes it must be theorems')
            elif not new['pairs'].get(f'{kind}|{name}|{target}'):
                errors.append(f'{name}: Lean did not confirm that its statement is '
                              + ('the statement of ' if kind == 'same' else 'the negation of the statement of ') + target)
        # The record of a clashing name belongs to the candidate's own declaration, which is refused above.
        # Whether an element has a written proof, and what it proves or refutes, decide its standing. Review
        # judges the elements a peer's candidate adds and the proofs it replaces, so its record may change these
        # only for a declaration the candidate lists in "replace". No review reads an organizer's change, and
        # its "replace" turns a reference to a retired declaration and replaces no proof, so its record may
        # change these only for the statement a proof is retired into, which takes the retired written proof.
        open_to_change = name in clashing or (name in moved.values() if organizer else name in replaced)
        current = existing_record(name) if name in old['entries'] and not open_to_change else None
        if current:
            same = ((current['sections'].get('Proof') or '').strip() == (record['sections'].get('Proof') or '').strip()
                    and all(current['meta'].get(key) == meta.get(key) for key in ('proves', 'refutes')))
            if not same:
                errors.append(f'{name}: the record changes the written proof, "proves" or "refutes" of an element '
                              'whose proof the candidate does not replace. '
                              + ('An organizer can use "replace" only to redirect references. Preserve the '
                                 'existing argument and relationship fields'
                                 if organizer else 'List the declaration in "replace". Where the Lean declaration '
                                 'stays as the canon has it, leave "file" out of that entry. If you meant to edit '
                                 'the explanation alone, check the current record for an intervening change'))
        if organizer and name in added and entry['kind'] in STATEMENT_KINDS:
            foreign = beyond_allowed(entry, allowed_axioms)
            if foreign:
                errors.append(f'{name} is not proved in Lean from the allowed axioms: ' + ', '.join(foreign))
    if not errors:
        errors.extend(relationship_errors(model, records_by_path, added, replaced))
    return {'added': added, 'replaced': replaced, 'records': sorted(records), 'errors': errors,
            'statement_reports': reports,
            'retired': [{'alternative': item['alternative'], 'into': item['into']} for item in change['retire']]
            if organizer else []}


# The theorems that a refusal of formality_lost names, at the most: a proof that many proofs reach in Lean can take
# the formality of hundreds of them, and the refusal is read by a session.
LISTED_THEOREMS = 10


def formality_lost(old, new, replaced, moved, refused, allowed_axioms):
    """The refusals for theorems that Lean proves from the allowed axioms before a change and would not after it.

    Lean reports the axioms of a proof through everything the proof uses (update_index), so a new proof that is
    not proved from the allowed axioms takes that from every theorem whose proof reaches it in Lean, whatever
    settles the statements: the statement of the replaced proof can have another formal proof and still be named
    in Lean by the formal proof of another statement through this declaration. So a proof that is proved in Lean
    from the allowed axioms gives way only to another such proof, and a written proof, which ends in `sorry`,
    takes the place only of a proof that is not so proved and that no such proof reaches. The index after the
    change is Lean's account of the whole library as the change leaves it, so the comparison also finds a theorem
    whose unchanged text Lean made into another proof (check_applied).

    `replaced` are the declarations whose proofs the change replaces, `moved` maps each alternative an organizer
    retires to the statement it goes into, and `refused` are the names that check_applied refuses already, as
    declared a second time or as a proof changed without a replacement."""
    def formal(entry):
        return entry['kind'] in STATEMENT_KINDS and not beyond_allowed(entry, allowed_axioms)

    lost = [name for name in sorted(set(new['entries']) & set(old['entries']))
            if name not in refused and formal(old['entries'][name]) and not formal(new['entries'][name])]
    # The proofs the change puts in place: the replaced ones, and the statements an organizer retires an
    # alternative into, whose proof is then the alternative's.
    put = set(replaced) | set(moved.values())
    errors = [f'{name} is proved in Lean from the allowed axioms, and its new proof is not: '
              + (f"Lean reports {', '.join(beyond_allowed(new['entries'][name], allowed_axioms))} for it. "
                 if 'sorryAx' in new['entries'][name]['axioms'] or new['entries'][name]['lean_proof'] != 'sorry'
                 else 'The declaration or an auxiliary counted with it contains sorry even though '
                      'the reported axioms omit sorryAx. ')
              + 'Other Lean proofs may depend on this declaration by name. Its replacement must also be formal'
              + ('. A peer can propose another proof under a separate name with "proves" in its record'
                 if name not in moved.values() else '. Leave the alternative under its own name')
              for name in lost if name in put]
    others = [name for name in lost if name not in put]
    if others:
        # The new proofs among those put in place that are not so proved and that the proofs of these theorems
        # reach in Lean. There are none where such a theorem lost it otherwise, as where Lean made another proof
        # of its unchanged text without naming other declarations.
        reached, pending = set(), list(others)
        while pending:
            name = pending.pop()
            if name not in reached and name in new['entries']:
                reached.add(name)
                pending += new['entries'][name]['uses'] + new['entries'][name]['statement_uses']
        causes = sorted(name for name in put & reached if not formal(new['entries'][name]))
        listed = ', '.join(others[:LISTED_THEOREMS]) + (
            f' and {len(others) - LISTED_THEOREMS} more' if len(others) > LISTED_THEOREMS else '')
        errors.append(f'Lean proves {listed} from the allowed axioms now and would not with this change'
                      + (f": {'their proofs reach' if len(others) > 1 else 'its proof reaches'} the new proof of "
                         f"{', '.join(causes)}, which fails the same check" if causes else '')
                      + '. Preserve formal proofs for these declarations. Check changes to the proofs '
                      'they use and any imports that could affect their elaboration')
    return errors


# ----------------------------------------------------------------------------- applying the written part

def replaced_text(title, old, new, pointer=None):
    """Show how to recover the previous text from this revision, even after later edits or moves."""
    diff = '\n'.join(difflib.unified_diff(new.splitlines(), old.splitlines(), 'current', 'replaced', lineterm=''))
    where = f'This revision installed the replacement at `{pointer}`. ' if pointer else ''
    where += ('Use this difference to recover the previous version. Lines marked `-` belong to the replacement at this revision. '
              'Lines marked `+` belong to the earlier version. Later changes may have moved or replaced the '
              'text again.\n\n')
    return f'# {title}\n\n{where}```diff\n{diff}\n```\n'


def review_stamp(change_id, revision, review):
    """The Review section of a text that a reviewed change publishes: review's commentary on that text, after the
    change and the revision that wrote it, or None where review left the text without commentary."""
    return f'Change {change_id} (revision {revision}): {review.strip()}' if review else None


def history_entry(canon, name, kind, revision, change_id, old, new, pointer, folder=None):
    """What a replacement leaves behind: where the current text is, and how the old one differed."""
    folder = canon.history / (folder or name_path(name))
    folder.mkdir(parents=True, exist_ok=True)
    write_text(folder / f'{revision:06d}-{kind}.md',
               replaced_text(f'{name}: {kind} replaced at revision {revision} by {change_id}', old, new, pointer))


def apply_written(canon, candidate, change, applied, revision, change_id, entry_reviews, question_id=lambda qid: qid,
                  index=None):
    """Put a candidate's records, approach entries, understanding texts, evidence, sources and descriptions into the canon.

    A replaced text leaves its difference in the history, review section included. `entry_reviews` is what
    review wrote of each approach entry and understanding text of a reviewed change, by its path in the
    candidate (`approaches/...` or `questions/...`, check.assessment_check): the commentary that the text as a
    whole carries from now on, which a session choosing its work reads beneath it, or None where review judged
    that nothing would help that reader. The runner writes it under the Review heading with the change and the
    revision (review_stamp). An organizer's change has no review and gives None for `entry_reviews`, so its
    account of `q0` carries no Review section. Review's assessment of the change as a whole stays with the
    change and its log (knowledge.change_event). question_id gives the identity a question has now, so
    that a text written under the name of a question merged since goes to the surviving one.

    `index` is the structural index the publication leaves, the canon's own when it is not given. The line
    of a module and the description of a folder go into the canon when that module or folder exists in it.
    The result names the descriptions written or found in place with the same text, each with whether a
    blind descent test of its text passed and with the revision of the canon it was written against
    (canon_index.apply_descriptions). The receipt records this revision separately from the
    structural index revision. Without descriptions the result is empty and no receipt is read.

    Evidence files are immutable. A second publication of identical bytes is a no-op.

    The candidate's bibliography entries under keys the canon does not have are added to its file. The file is
    read and written again under the lock that the `bibliography` command holds while it replaces an entry
    (bibliography_lock), so neither loses what the other wrote."""
    candidate = Path(candidate)
    evidence = supporting_files(canon, candidate, change, installing=True)
    paths = {name_path(name): name for name in applied['records']}
    for relative in change['records']:
        name = paths.get(relative[:-3])
        if name is None:
            continue
        target = record_file(canon, name)
        text = (candidate / 'records' / relative).read_text(encoding='utf-8-sig').replace('\r\n', '\n')
        if target.exists():
            old = target.read_text(encoding='utf-8')
            if old != text:
                history_entry(canon, name, 'record', revision, change_id, old, text,
                              target.relative_to(canon.root).as_posix())
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text(target, text)
    reviews = entry_reviews or {}
    for relative in change['approaches']:
        target = canon.approaches / relative
        text = with_review((candidate / 'approaches' / relative).read_text(encoding='utf-8-sig'),
                           review_stamp(change_id, revision, reviews.get('approaches/' + relative)))
        if target.exists():
            old = target.read_text(encoding='utf-8')
            if old != text:
                folder = PurePosixPath(relative).parent
                history_entry(canon, path_name(folder), 'approach-' + PurePosixPath(relative).stem, revision, change_id,
                              old, text, target.relative_to(canon.root).as_posix(), folder=folder)
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text(target, text)
    # publication_conflicts flags every account that would share a destination after a merge.
    for relative in change['understanding']:
        qid = question_id(PurePosixPath(relative).stem)
        target = canon.questions / (qid + '.md')
        text = with_review((candidate / 'questions' / relative).read_text(encoding='utf-8-sig'),
                           review_stamp(change_id, revision, reviews.get('questions/' + relative)))
        if target.exists():
            old = target.read_text(encoding='utf-8')
            if old != text:
                folder = canon.history / 'questions' / qid
                folder.mkdir(parents=True, exist_ok=True)
                write_text(folder / f'{revision:06d}.md', replaced_text(
                    f'Question {qid}: understanding replaced at revision {revision} by {change_id}', old, text))
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text(target, text)
    for path, target in evidence:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(uuid.uuid4().hex + '.installing')
        with path.open('rb') as source, temporary.open('wb') as stream:
            shutil.copyfileobj(source, stream)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(temporary, target)
    addition = candidate / 'bibliography.bib'
    if addition.is_file():
        with bibliography_lock(canon):
            merge_bibliography(canon.bibliography, addition.read_text(encoding='utf-8-sig'), installing=True)
    import canon_index
    described = canon_index.candidate_descriptions(candidate)
    if not (described['modules'] or described['folders']):
        return {'modules': {}, 'folders': {}}
    against = read_json(candidate / PREPARED)['descriptions']['revision']
    return canon_index.apply_descriptions(canon, described, canon_index.test_results(candidate),
                                          index if index is not None else canon.load_index(), revision, change_id,
                                          against)


BIB_ENTRY = re.compile(r'@\w+\s*\{\s*([^,\s]+)\s*,')


def bibliography_pieces(text):
    """A bibliography file cut before each line that begins an entry, as (key, piece) in the order of the file.

    Put together again, the pieces are `text`. The text of an entry is its piece without the white space
    around it: two entries are compared by it (merged_bibliography), and the hash of an entry is taken of it
    (entry_hash). A piece that holds no entry, such as a comment before the first one, has the key None."""
    pieces = []
    for piece in re.split(r'(?=^[ \t]*@)', text, flags=re.MULTILINE):
        match = BIB_ENTRY.match(piece.strip())
        pieces.append((match[1] if match else None, piece))
    return pieces


def merged_bibliography(path, addition, installing=False):
    """Return the extended file or None if there are no new keys.

    Preparation and the start of publication (supporting_files) compare incoming entries with the
    file and earlier entries in the addition. Keys ignore case. Entry text must match after line
    ending normalization and trimming outer whitespace. At installation (apply_written), the first
    entry stands without another comparison, preserving any intervening bibliography correction."""
    current = path.read_text(encoding='utf-8-sig') if path.exists() else ''
    seen, added = {}, []
    for text, incoming in ((current, False), (addition, True)):
        for key, piece in bibliography_pieces(text.replace('\r\n', '\n')):
            if key is None:
                continue
            entry = piece.strip()
            previous = seen.get(key.casefold())
            if previous is None:
                seen[key.casefold()] = entry
                if incoming:
                    added.append(entry)
                continue
            if incoming and previous != entry and not installing:
                raise CanonError(f'Conflicting bibliography key {key}.')
    if added:
        return (current.rstrip() + '\n\n' if current.strip() else '') + '\n\n'.join(added) + '\n'


def merge_bibliography(path, addition, installing=False):
    merged = merged_bibliography(path, addition, installing)
    if merged is not None:
        write_text(path, merged)


# How long a writer of the bibliography waits for another one. The command holds the lock for one read and one
# replacement of the file, and a replacement that Windows refuses is tried again for up to a minute (replace_file).
BIBLIOGRAPHY_LOCK_SECONDS = 90.0


def bibliography_lock(canon):
    """The lock of whoever reads the canon's bibliography in order to write it again: the publication, which adds
    the entries of a candidate (apply_written), and the `bibliography` command, which replaces one entry
    (replace_bibliography_entry). It is held from that read to that write and for nothing else. The file stands
    under runner/ and not in the canon, whose files a publication commits. The OS releases the lock if the
    holder dies."""
    return InstanceLock(canon.instance / 'runner' / 'bibliography.lock', wait=BIBLIOGRAPHY_LOCK_SECONDS,
                        refusal='Another process is writing the bibliography and still holds its lock.')


def entry_hash(entry):
    """The identity of a bibliography entry: the SHA-256 of its text with every line end as LF."""
    return sha256_text(entry.replace('\r\n', '\n'))


def bibliography_entry(canon, key):
    """The text of the entry that the canon's bibliography holds under `key`, or None where it holds none."""
    if not canon.bibliography.is_file():
        return None
    pieces = bibliography_pieces(canon.bibliography.read_bytes().decode('utf-8-sig'))
    return next((piece.strip().replace('\r\n', '\n') for found, piece in pieces if found == key), None)


def malformed_entry(text, key):
    """Why `text` is not one BibTeX entry under `key`, or None where it is one: it begins with `@`, a type and
    `key` between `{` and a comma, no later line of it begins with `@`, and its braces close. The bibliography
    is cut before every line that begins with `@` (bibliography_pieces), whether or not a key can be read
    there, as none can in `@comment{…}`. A replacement with such a line would be read back without it, under
    another hash than the one the command returned for it. Whether the entry describes the right work is not
    asked here."""
    entry = text.strip()
    match = BIB_ENTRY.match(entry)
    if not match or sum(1 for _, piece in bibliography_pieces(entry) if piece.strip()) != 1:
        return ('The replacement has to be one BibTeX entry. It begins with @, the entry type and the key, '
                f'as in @article{{{key}, and no later line of it begins with @.')
    if match[1] != key:
        return f'The replacement has the key {match[1]}. An entry is replaced under its own key, {key}.'
    depth = 0
    for char in entry:
        depth += (char == '{') - (char == '}')
        if depth < 0:
            break
    if depth:
        return 'The braces of the replacement do not close.'
    return None


def replace_bibliography_entry(canon, key, sha256, replacement):
    """Put the entry in the file `replacement` in place of the entry that the canon's bibliography holds under
    `key`, if that entry still has the hash `sha256` (entry_hash). Returns what the `bibliography` command prints.

    Three things are checked, none of which is a judgment: the bibliography has an entry under `key`, its hash
    is `sha256`, and the replacement is one BibTeX entry under the same key (malformed_entry). The hash is the
    one the caller read the entry with, so an entry that another session or a publication changed since is not
    written over. Whether the replacement describes the same work, and whether its details are right, is the
    caller's to establish.

    On success the result names the key and the hash of the entry now in place. A failure names under `failed`
    the check that did not hold (`key`, `sha256`, `replacement`) or `write` for the lock or the file, gives the
    reason and, where the entry exists, its hash as the bibliography holds it. The bibliography is changed by
    one step alone, the replacement of its file by a complete new one (replace_file), so after any failure it
    is the file it was. Every byte outside the entry stays as it is. The new file is written under runner/
    first, as the summary of the records is (Runner.publish): a file in the canon's folder could be taken into
    the commit of a publication or removed by the runner as an unfinished write of its own.

    Once that step has succeeded the result is a success. What follows it, the removal of the staged file and
    the release of the lock, changes nothing in the bibliography, so an error there is no failure of the
    replacement. The OS releases a lock that stays held when the process ends."""
    current = written = None

    def failed(check, reason):
        return {'replaced': False, 'key': key, 'failed': check, 'reason': reason,
                **({'sha256': current} if current else {})}

    try:
        with bibliography_lock(canon):
            text = canon.bibliography.read_bytes().decode('utf-8-sig') if canon.bibliography.is_file() else ''
            pieces = bibliography_pieces(text)
            place = next((number for number, (found, _) in enumerate(pieces) if found == key), None)
            if place is None:
                other = next((found for found, _ in pieces if found and found.casefold() == key.casefold()), None)
                return failed('key', f'The bibliography has no entry under the key {key}.'
                              + (f' It has one under {other}.' if other else ''))
            piece = pieces[place][1]
            current = entry_hash(piece.strip())
            if sha256 != current:
                return failed('sha256', f'The entry that the bibliography holds under {key} has the hash {current}, '
                              f'and the hash given is {sha256}.')
            try:
                entry = Path(replacement).read_text(encoding='utf-8-sig').replace('\r\n', '\n').strip()
            except (OSError, UnicodeDecodeError) as exc:
                return failed('replacement', f'The replacement file could not be read ({exc}).')
            problem = malformed_entry(entry, key)
            if problem:
                return failed('replacement', problem)
            pieces[place] = (key, piece[:len(piece) - len(piece.lstrip())] + entry + piece[len(piece.rstrip()):])
            staged = canon.instance / 'runner' / 'bibliography.staged'
            try:
                write_text(staged, ''.join(piece for _, piece in pieces))
                replace_file(staged, canon.bibliography)
                written = entry_hash(entry)
            finally:
                staged.unlink(missing_ok=True)
    except (OSError, RuntimeError, UnicodeDecodeError) as exc:
        if written is None:
            return failed('write', f'The bibliography was not changed ({exc}).')
    return {'replaced': True, 'key': key, 'sha256': written}


def supporting_files(canon, candidate, change, installing=False):
    """Check before preparation and again where the publication begins and where it installs.

    Any text can refer to evidence or cite a work, including texts belonging
    to another declaration. Resolve conflicting storage before publishing any part.

    Returns the evidence files to install, each with its destination. A bibliography entry of the candidate
    under a key the canon has with another text is refused (merged_bibliography), except with `installing`:
    the installation adds the entries under new keys and compares nothing again (apply_written).
    """
    def digest(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').digest()

    folders = {}

    def destination(folder, relative):
        target = folder / relative
        if target.stem.upper() in WINDOWS_RESERVED:
            raise CanonError(f'{folder.name}/{relative} uses a reserved filename. Choose a different name.')
        if target.parent not in folders:
            folders[target.parent] = ({p.name.casefold(): p.name for p in target.parent.iterdir()}
                                      if target.parent.is_dir() else {})
        other = folders[target.parent].setdefault(target.name.casefold(), target.name)
        if other != target.name:
            raise CanonError(f'{folder.name}/{relative} differs only in case from {other}. '
                             'Choose a distinct filename and update references to it.')
        return target

    for name in change['approaches']:
        destination(canon.approaches, name)
    root = candidate / 'evidence'
    evidence = []
    for source in sorted(root.rglob('*')):
        if not source.is_file() or DERIVED in source.relative_to(root).parts:
            continue
        name = source.relative_to(root).as_posix()
        target = destination(canon.evidence, name)
        if target.is_file() and digest(target) == digest(source):
            continue
        if target.exists() or any(parent.is_file() for parent in target.parents if parent.is_relative_to(canon.evidence)):
            raise CanonError(f'evidence/{name} conflicts with published evidence. Use a fresh path '
                             'and update every reference to the new file.')
        evidence.append((source, target))
    addition = candidate / 'bibliography.bib'
    if addition.is_file() and not installing:
        merged_bibliography(canon.bibliography, addition.read_text(encoding='utf-8-sig'))
    return evidence


def history_files(canon, name):
    """The files that the history holds of an element, sorted by path: what each replacement of one of its texts
    left behind (history_entry). `view --part history` prints them, and a search with `--history` reads them
    (canon_tool.view, search.history_units).

    The folder also holds the folders of the elements whose names extend this name; those are not read."""
    folder = canon.history / name_path(name)
    return sorted(folder.glob('*.md')) if folder.is_dir() else []


def read_record(canon, name):
    path = record_file(canon, name)
    if not path.is_file():
        return None
    try:
        return parse_record(path.read_text(encoding='utf-8-sig'), name)
    except CanonError:
        return None


def read_approach(path):
    """Parse the entry and retain the same text for display or measurement.

    Everything after the Review heading belongs to the reviewer, even lines
    that would start another section in the entry.
    """
    text = path.read_text(encoding='utf-8')
    body, review = split_review(text.removeprefix('\ufeff'))
    entry = parse_approach(body, path.name)
    if review:
        entry['sections'][REVIEW_SECTION] = review
    return entry, text


def read_approaches(canon, name, *, include_text=False, keys=None, also=()):
    """Read valid entries in file order, optionally limiting the keys or retaining the original text."""
    folder = canon.approaches / name_path(name)
    entries = {}
    if folder.is_dir():
        for path in sorted(folder.glob('*.md')):
            if keys is not None and path.stem not in keys:
                continue
            try:
                entry, text = read_approach(path)
            except CanonError:
                continue
            if include_text:
                entry['text'] = text
            entries[path.stem] = entry
    # Keep the original files, review and history under their original names. An approach ID
    # cannot contain @, so an inherited key remains distinct even when two authors used the same ID.
    for source in also:
        wanted = None if keys is None else {k.partition('@')[0] for k in keys if k.partition('@')[2] == source}
        if wanted is None or wanted:
            for key, entry in read_approaches(canon, source, include_text=include_text, keys=wanted).items():
                entries[f'{key}@{source}'] = entry
    return entries
