"""A stand-in for `lean` that reads a small subset of Lean, for tests of the canon; no Lean is involved.

It accepts what the broker passes (`-R root`, `-o file`, `--threads=N`, the source last) and
`--version`. A module is "compiled" by parsing its declarations and writing four of the five files
that Lean 4.36 emits for a `module` file; it does not write the fifth, `.ir.sig`. The public file
depends on names, kinds, statements and the bodies of definitions, so a changed proof leaves it
unchanged. Lean 4.36 leaves its public files unchanged only when the auxiliary declarations and the
axioms of every declaration stay the same: it keeps those axioms in the compiled module, so a proof
that becomes complete or is opened again changes them. A `module` file above such a proof is
therefore taken from the cache here and compiled again under Lean, which test_formal.LeanItselfTests
shows. The source
`DoMathExtract.lean` is answered with the rows canon.extraction_source asks for, computed from the
sources under the root instead of from a compiled environment. As in Lean, a pair is decided only
between declarations of the modules that file imports, directly or through others, and a name that a
`have` of a proof gives is known only when the proof's file, or a module it imports in that way,
declares it.

The subset: `namespace`/`end`, an optional `/-- … -/` doc comment, then `theorem`, `def`, `axiom`,
`structure` or `inductive` (optionally `private`) with a name, a statement up to the first `:=`
and a body. A declaration ends where the next one begins. What a declaration uses is every known
declaration name that occurs in it. A row says whether the declaration's own body contains `sorry`.
As the axioms Lean would collect for the declaration it gives `sorryAx` when its body, or the body of
anything it reaches through what it uses, contains `sorry`, and every `axiom` declaration it reaches.
A statement with a binder in brackets that has no name, such as `[Inhabited Nat]`, has another hash
`statement` in another module and the same hash `term`, since Lean names such a binder after the module.
A line `-- fail: <message>` makes the compile fail with that message.

What the real compiler answers, which this file imitates, is tested with Lean itself in test_formal.py.

Run as `canon_lean.py serve <instance>` this file is no compiler: it runs the real Lean broker of the instance
(lean_broker.py) with a shorter pause between its looks, as support.shorten_pauses has it started.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

START = re.compile(r'^(private\s+)?(theorem|def|axiom|structure|inductive)\s+([^\s(:{\[]+)')
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_'.]*")
IMPORT = re.compile(r'^(?:public\s+)?(?:meta\s+)?import\s+(?:all\s+)?(\S+)')
SUFFIXES = ('.olean', '.olean.private', '.olean.server', '.ir')
UNNAMED = re.compile(r'\[[^\]:]*\]')  # a binder in brackets that has no name


def module_of(root, path):
    return '.'.join(Path(path).resolve().relative_to(Path(root).resolve()).with_suffix('').parts)


def parse(module, text):
    """The declarations of one module: name, kind, span, statement, body."""
    lines = text.replace('\r\n', '\n').split('\n')
    namespaces, declarations, current, doc = [], [], None, None

    def close(last):
        nonlocal current
        if current is None:
            return
        while last > current['start'] and not lines[last - 1].strip():
            last -= 1
        body = '\n'.join(lines[current['line'] - 1:last])
        head, separator, value = body.partition(':=')
        statement = ' '.join(head.split())
        statement = statement[statement.index(current['short']) + len(current['short']):].strip()
        current.update(span=[current['start'], 0, last, len(lines[last - 1])], statement=statement,
                       body=value if separator else '', text=body)
        declarations.append(current)
        current = None

    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if line.startswith('namespace '):
            close(number - 1)
            namespaces.append(stripped.split()[1])
        elif line.startswith('end ') or stripped == 'end':
            close(number - 1)
            if namespaces:
                namespaces.pop()
        elif line.startswith('/--'):
            close(number - 1)
            doc = number
        elif (match := START.match(line)):
            close((doc or number) - 1)
            short = match[3]
            name = '.'.join(namespaces + [short])
            private = bool(match[1])
            current = {'name': f'_private.{module}.0.{name}' if private else name, 'user': name, 'short': short,
                       'kind': 'inductive' if match[2] in ('structure', 'inductive') else match[2],
                       'private': private, 'module': module, 'start': doc or number, 'line': number,
                       'namespaces': list(namespaces)}
            doc = None
        elif line.startswith(('instance', 'section', 'public section', 'open ', 'module', 'import ',
                              'public import ')) and current is not None:
            close(number - 1)
    close(len(lines))
    return declarations


def library(root):
    declarations = []
    for path in sorted(Path(root).rglob('*.lean')):
        module = module_of(root, path)
        if module != 'DoMathExtract':
            declarations += parse(module, path.read_text(encoding='utf-8'))
    return declarations


def imported(root, modules):
    """The modules under root that the named modules import, directly or through others, with themselves."""
    seen, pending = set(), list(modules)
    while pending:
        module = pending.pop()
        path = Path(root, *module.split('.')).with_suffix('.lean')
        if module in seen or not path.is_file():
            continue
        seen.add(module)
        lines = path.read_text(encoding='utf-8').splitlines()
        pending += [found[1] for found in (IMPORT.match(line.strip()) for line in lines) if found]
    return seen


def uses(text, declaration, names):
    found = []
    for token in IDENT.findall(text):
        candidates = [token] + ['.'.join(declaration['namespaces'][:i] + [token])
                                for i in range(len(declaration['namespaces']), 0, -1)]
        for candidate in candidates:
            target = names.get(candidate)
            if target and target != declaration['name'] and target not in found:
                found.append(target)
                break
    return found


def statement_hash(statement):
    return hashlib.sha256(' '.join(statement.split()).encode('utf-8')).hexdigest()[:24]


def bare(statement):
    """A statement without binders' spacing and outer parentheses, to compare one with a negation of another."""
    text = ''.join(statement.split())
    text = text[1:] if text.startswith(':') else text
    while text.startswith('(') and text.endswith(')'):
        text = text[1:-1]
    return text


def extract(root, source):
    text = Path(source).read_text(encoding='utf-8')
    targets = re.search(r'def targets : Array Name := #\[(.*?)\]', text)[1]
    targets = [name.strip().lstrip('`') for name in targets.split(',') if name.strip()]
    pairs = re.findall(r'\("(\w+)", `([^,\s]+), `([^)\s]+)\)', re.search(r'def pairs .*? := #\[(.*)\]', text)[1])
    declarations = library(root)
    names = {d['user']: d['name'] for d in declarations}
    # Lean's environment holds the modules the file imports, directly or through others, and no other.
    visible = imported(root, re.findall(r'^import (\S+)$', text, re.MULTILINE))
    by_name = {d['name']: d for d in declarations if d['module'] in visible}

    def collected(declaration):
        """The axioms of everything the declaration reaches through what it uses, itself included."""
        reached, pending = {}, [declaration]
        while pending:
            current = pending.pop()
            if current['name'] not in reached:
                reached[current['name']] = current
                pending += [by_name[name] for name in uses(current['statement'] + ' ' + current['body'], current, names)
                            if name in by_name]
        return sorted({'sorryAx' for d in reached.values() if re.search(r'\bsorry\b', d['body'])}
                      | {d['name'] for d in reached.values() if d['kind'] == 'axiom'})

    for declaration in declarations:
        if declaration['module'] not in targets:
            continue
        row = {'name': declaration['name'], 'kind': declaration['kind'], 'module': declaration['module'],
               'private': declaration['private'], 'internal': False, 'user': declaration['user'],
               'span': declaration['span'], 'sig': (declaration['user'] + ' ' + declaration['statement']).strip(),
               'prop': declaration['kind'] in ('theorem', 'axiom'),
               'statement': statement_hash(declaration['statement'] + (
                   ' in ' + declaration['module'] if UNNAMED.search(declaration['statement']) else '')),
               'term': statement_hash(declaration['statement']),
               'type_uses': uses(declaration['statement'], declaration, names),
               'value_uses': uses(declaration['body'], declaration, names),
               'library': [], 'sorry': bool(re.search(r'\bsorry\b', declaration['body'])),
               'collected': collected(declaration)}
        print('@@canon ' + json.dumps(row))
    for kind, a, b in pairs:
        left, right = by_name.get(a), by_name.get(b)
        if left is None or right is None:
            holds = False
        elif kind == 'same':
            holds = statement_hash(left['statement']) == statement_hash(right['statement'])
        else:
            negated = bare(left['statement'])
            holds = negated.startswith('¬') and bare(negated[1:]) == bare(right['statement'])
        print('@@canon ' + json.dumps({'pair': kind, 'a': a, 'b': b, 'holds': holds}))
    print('@@canon ' + json.dumps({'done': True}))
    return 0


def main(argv):
    if '--version' in argv:
        print('Lean (canon test stand-in)')
        return 0
    source = argv[-1]
    root = next((argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == '-R'), str(Path(source).parent))
    olean = next((argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == '-o'), None)
    text = Path(source).read_text(encoding='utf-8')
    search = [p for p in os.environ.get('LEAN_PATH', '').split(os.pathsep) if p]
    for line in text.splitlines():
        match = IMPORT.match(line.strip())
        if not match or match[1].split('.')[0] in ('Lean', 'Init', 'Std', 'Mathlib'):
            continue
        if not any(all(os.path.isfile(os.path.join(entry, *match[1].split('.')) + suffix) for suffix in SUFFIXES)
                   for entry in search):
            print(f"{source}:1:0: error: unknown module '{match[1]}'")
            return 1
    failure = re.search(r'^-- fail: (.*)$', text, re.MULTILINE)
    if failure:
        print(f'{source}:1:0: error: {failure[1]}')
        return 1
    if Path(source).name == 'DoMathExtract.lean':
        code = extract(root, source)
    else:
        module = module_of(root, source)
        declarations = parse(module, text)
        visible = imported(root, [module])  # as for a pair in `extract`: what the file imports, and itself
        known = {d['user'] for d in library(root) if d['module'] in visible}
        for declaration in declarations:
            if declaration['kind'] == 'theorem' and ':=' not in declaration['text']:
                print(f"{source}:{declaration['line']}:0: error: theorem {declaration['user']} has no proof term")
                return 1
            for token in re.findall(r'have\s+\w+\s*:=\s*([A-Za-z_][A-Za-z0-9_.\']*)', declaration['body']):
                qualified = [token] + ['.'.join(declaration['namespaces'][:i] + [token])
                                       for i in range(len(declaration['namespaces']), 0, -1)]
                if not any(q in known for q in qualified):
                    print(f"{source}:{declaration['line']}:0: error: unknown identifier '{token}'")
                    return 1
            if re.search(r'\bsorry\b', declaration['body']):
                print(f"{source}:{declaration['line']}:8: warning: declaration uses `sorry`")
        code = 0
    if olean and code == 0:
        public = json.dumps([[d['user'], d['kind'], d['statement']] + ([d['body']] if d['kind'] == 'def' else [])
                             for d in parse(module_of(root, source), text) if not d['private']])
        stem = olean[:-len('.olean')] if olean.endswith('.olean') else os.path.splitext(olean)[0]
        Path(stem).parent.mkdir(parents=True, exist_ok=True)
        for suffix, content in (('.olean', public), ('.ir', public), ('.olean.private', text), ('.olean.server', text)):
            with open(stem + suffix, 'w', encoding='utf-8') as stream:
                stream.write(content)
    sys.stdout.flush()
    return code


if __name__ == '__main__':
    if sys.argv[1:2] == ['serve']:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import lean_broker
        lean_broker.POLL = 0.05
        raise SystemExit(lean_broker.main())
    raise SystemExit(main(sys.argv[1:]))
