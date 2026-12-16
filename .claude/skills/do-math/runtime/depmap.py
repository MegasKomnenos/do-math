"""Draw a map of the statements, definitions and proofs in a do-math library.

    python depmap.py <instance> --out <folder> [--all]
    python depmap.py <folder>/dependency_map.json --out <folder>

Open dependency_map.html locally to trace an argument or search for a declaration.
The output folder also contains the static drawing (dependency_map.svg) and the data
needed to redraw the map without the instance (dependency_map.json).

For an instance, knowledge.replay reconstructs the research from the structural index,
records and published verdicts. This command writes only to the output folder. The
renderer in depmap/draw.py needs only Python and the saved map data.

How the map represents the library

An item is a statement or a definition, including inductive types and opaque constants.
A theorem’s `proves:` field can identify it as another proof of a statement. Lean
checks that the statements match. The verdict on the proof is a separate judgment.
The map treats a reference to any proof as a reference to the statement. Check the
Lean source to see which declaration the proof actually uses.

The default map starts at the root. It also starts at each confirmed negation of the
root with an accepted proof on settled premises. These starting items always get cards,
even when a conflict excludes both sides from settlement. A negation still awaiting
acceptance may be absent.

From each item the map follows references in statements and types, in the bodies of
definitions and in every proof, regardless of its verdict. Other than the starting
items, only items whose records specify `weight: unit` get cards. With `--all` the
map includes every unit in the library. Other items are intermediate steps.

Each displayed statement has a card for the original declaration and a separate
card for each alternative proof, regardless of that proof’s weight. Each proof’s
dependencies lead to its own card. A step and its alternative proofs are folded
together into the links between cards. Steps outside these links are omitted.

Thin arrows show references. Heavy arrows connect separate proofs to their
statements and negations of the root to the root itself. The map records five kinds of edges.

    direct       A proof or definition body names the source directly.
    contracted   The body reaches the source only through intermediate steps.
    mention      A statement or type refers to the source, directly or through steps.
    alternative  A separate proof points to the statement it proves.
    refutation   A confirmed negation points to the root. The record identifies the
                 relation with `refutes:` and Lean checks that the source states
                 the negation of the root. The link alone says nothing about the verdict.

A folded item contributes references from its statement and all its proofs. For each
pair of distinct endpoints, `proof` and `statement` record the two kinds of dependency
separately. Each records whether the reference is direct. Its `via` list includes
all intermediate items on any path between the endpoints through folded steps alone.
If both relations exist, the line shows a mention for a definition and a use for a
statement. A direct line omits the step labels even when there are indirect paths too.
An alternative proof can rely on a result that uses the original statement. The
layout therefore allows cycles.

Cards use Lean names as identifiers and module folders as groups. On a statement card
`standing`, `proof_settled` and `proof_formal` describe the original declaration. The
`settled` flag describes the statement and `formal` says whether any proof is complete
in Lean using only allowed axioms. Different proofs can supply those two flags. On a
separate proof card the flags all describe that declaration. Use `root_state` for the
overall result. The labels come from knowledge.status_parts and knowledge.status.
Redrawing an older map preserves only the evidence saved in that file.
"""
import argparse
import importlib.util
from pathlib import Path
import sys

from canon import name_parts
from knowledge import status, status_parts

HERE = Path(__file__).resolve().parent
SCHEMA = 1
FILES = {'data': 'dependency_map.json', 'svg': 'dependency_map.svg', 'html': 'dependency_map.html'}


def drawing():
    """Load the renderer, which can redraw a map from its JSON alone."""
    name = 'depmap_draw'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, HERE / 'depmap' / 'draw.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


# Load the renderer and its HTML template together at startup. Packaging can run for hours
# before drawing the map, and the installation on disk may change during that time.
drawing()


def folder_of(module):
    """The folder of a module: its name without the last component. A top-level module is its own folder."""
    return module.rsplit('.', 1)[0] if '.' in module else module


def derive(model, everything=False):
    """Build the graph of cards, groups, links and intermediate steps from the replayed library.

    from_instance adds the statements in words from the records. The renderer computes the layout."""
    elements = model['elements']

    def theorem(name):
        return elements[name]['kind'] == 'theorem'

    def item(name):
        return elements[name]['statement_of'] if theorem(name) else name

    def declarations(name):
        return elements[name]['proofs'] if theorem(name) else [name]

    def named(declaration, key):
        """The items a declaration names in its proof (`uses`) or mentions in its statement (`statement_uses`)."""
        found = {}
        for used in elements[declaration][key]:
            if used in elements:
                name = item(used)
                if name != declaration:
                    found[name] = None
        return found

    brought = {}

    def brings(name):
        """Everything an item rests on: what each of its proofs names and what its statement mentions."""
        if name not in brought:
            found = {}
            for declaration in declarations(name):
                for key in ('uses', 'statement_uses'):
                    found.update(named(declaration, key))
            brought[name] = list(found)
        return brought[name]

    def order(names):
        return sorted(names, key=lambda n: (elements[n]['module'], n))

    root = item(model['root'])
    # A proof can be accepted on settled premises even when a conflict excludes its statement.
    # Include such a negation regardless of its weight. The root state records the outcome.

    refuting = order({item(name) for name, element in elements.items()
                      if theorem(name) and element.get('refutes') and item(element['refutes']) == root})
    settled_refuting = [name for name in refuting if any(elements[p]['settled'] for p in elements[name]['proofs'])]

    def is_unit(name):
        return name == root or elements[name]['weight'] == 'unit' or name in settled_refuting

    def reach(start, through):
        """The items reached from `start`, continuing only through the items `through` accepts."""
        seen, pending = {}, list(start)
        while pending:
            name = pending.pop()
            if name in seen:
                continue
            seen[name] = True
            if through(name):
                pending += brings(name)
        return list(seen)

    scope = ({name for name in elements if item(name) == name} if everything
             else set(reach([root] + settled_refuting, lambda name: True)))
    shown = order(name for name in scope if is_unit(name))

    users = {}
    for name in scope:
        if not is_unit(name):
            for used in brings(name):
                users.setdefault(used, []).append(name)
    leads = {}

    def leading(unit):
        """The folded items from which a unit is reached through folded items alone."""
        if unit not in leads:
            seen, pending = set(), list(users.get(unit, ()))
            while pending:
                name = pending.pop()
                if name not in seen:
                    seen.add(name)
                    pending += users.get(name, ())
            leads[unit] = seen
        return leads[unit]

    def relation(start, own):
        """The units a list of items leads to: named directly, or through the folded items listed in `via`.

        A folded item is on a path to a unit when it is reached from `start` and the unit is reached from it."""
        found = {x: {'direct': True, 'via': set()} for x in start if is_unit(x)}
        passed = reach([x for x in start if not is_unit(x)], lambda x: not is_unit(x))
        folded = {x for x in passed if not is_unit(x)}
        for unit in passed:
            if unit not in folded:
                found.setdefault(unit, {'direct': False, 'via': set()})['via'] = folded & leading(unit)
        found.pop(own, None)
        return found

    edges, folded_names = [], set()

    def join(target, declaration, with_statement):
        # An alternative proof can depend on the very statement its card points to.
        proof = relation(named(declaration, 'uses'), target)
        statement = relation(named(declaration, 'statement_uses'), target) if with_statement else {}
        for source in order(set(proof) | set(statement)):
            by_proof = source in proof and (theorem(source) or source not in statement)
            sides = {}
            for key, side in (('proof', proof.get(source)), ('statement', statement.get(source))):
                sides[key] = {'direct': side['direct'], 'via': order(side['via'])} if side else None
                folded_names.update(side['via'] if side else ())
            found = sides['proof' if by_proof else 'statement']
            edges.append({'source': source, 'target': target,
                          'kind': 'mention' if not by_proof else 'direct' if found['direct'] else 'contracted',
                          'via': [] if found['direct'] else found['via'], **sides})

    units = []

    def card(name, role):
        element = elements[name]
        unit = {'id': name, 'label': element['short'] or name_parts(name)[-1], 'role': role, 'kind': element['kind'],
                'module': element['module'], 'group': folder_of(element['module']), 'root': name == root,
                'description': element['description'], 'lean': element['statement']}
        if role == 'proof':
            unit['proves'] = item(name)
        if name == root and theorem(name):
            unit['refuted'] = bool(element['refuted_by'])
        if name in refuting:
            unit['refutes'] = root
        if theorem(name):
            proofs = element['proofs'] if role == 'statement' else [name]
            unit.update(standing=element['standing'],
                        settled=element['statement_settled'] if role == 'statement' else element['settled'],
                        formal=any(elements[p]['formal'] for p in proofs),
                        # A statement can be settled by one proof and have a different, unaccepted formal proof.
                        # Preserve the individual facts for the selected declaration as well as the aggregate pair.
                        proof_settled=element['settled'], proof_formal=element['formal'],
                        # Use the same status labels as the canon views.
                        status=status(element, role == 'statement'), words=status_parts(element, role == 'statement'))
            if element['standing'] == 'not_confirmed' and element.get('verdict'):
                unit['proof_judgment'] = element['verdict'].get('correct')
        if role == 'statement' and unit['status'] == 'contested':
            # The same short label covers conflicts with and without opposing settlements.
            unit['conflict'] = ('excluded' if element['contested'] else
                                'statement' if element['statement_settled'] else
                                'negation' if element['refuted_by'] else 'neither')
        if element.get('source'):
            unit['source'] = element['source']
        units.append(unit)

    for name in shown:
        card(name, 'statement' if theorem(name) else 'definition')
        join(name, name, True)
        for proof in declarations(name)[1:]:
            card(proof, 'proof')
            join(proof, proof, False)
            edges.append({'source': proof, 'target': name, 'kind': 'alternative', 'via': [],
                          'proof': None, 'statement': None})
    for name in refuting:
        if name in shown:
            edges.append({'source': name, 'target': root, 'kind': 'refutation', 'via': [],
                          'proof': None, 'statement': None})

    groups = {}
    for unit in units:
        groups.setdefault(unit['group'], []).append(unit['id'])
    root_element = elements[root]
    return {'schema': SCHEMA, 'title': 'Dependency map of ' + root,
            'root': root, 'root_label': root_element['short'] or name_parts(root)[-1],
            'root_state': model.get('root_state'), 'library': model.get('library'),
            'revision': model.get('revision'), 'sequence': model.get('sequence'),
            'scope': 'all' if everything else 'root',
            'units': units, 'edges': edges,
            'groups': [{'id': key, 'label': key, 'units': groups[key]} for key in sorted(groups)],
            'folded': {name: {'label': elements[name]['short'] or name_parts(name)[-1], 'kind': elements[name]['kind'],
                              'description': elements[name]['description']} for name in order(folded_names)},
            'counts': {'elements': len(elements), 'units': len(units), 'edges': len(edges), 'groups': len(groups)}}


def from_instance(instance, everything=False):
    """Read the library and its published events, then add each record’s Statement section if present.

    Publication can intervene between these reads. Packaging supplies a frozen library without
    the original events, so the acceptance labels there come from the initial proof rules."""
    from canon import Canon, read_record
    from canon_tool import read_revision
    from knowledge import replay
    before = read_revision(instance, 'depmap')
    model = replay(instance)
    data = derive(model, everything)
    canon = Canon(instance)
    for unit in data['units']:
        record = read_record(canon, unit['id'])
        words = (record['sections'].get('Statement') or '').strip() if record else ''
        if words:
            unit['statement'] = words
    read_revision(instance, 'depmap', before, model)
    return data


def write(data, out):
    """Write the map's data and its two drawings into a folder; returns what was written."""
    from runtime_support import write_json, write_text
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    draw = drawing()
    svg, page = draw.render(data)
    write_json(out / FILES['data'], data)
    write_text(out / FILES['svg'], svg)
    write_text(out / FILES['html'], page)
    return {'files': {key: str(out / name) for key, name in FILES.items()}}


def say(text, stream=None):
    """Print a line; a character the console cannot show is written as an escape instead of ending the command."""
    stream = stream or sys.stdout
    encoding = getattr(stream, 'encoding', None) or 'ascii'
    print(text.encode(encoding, 'backslashreplace').decode(encoding), file=stream)


def main(argv=None):
    parser = argparse.ArgumentParser(description=(
        'Draw a map of the proofs and definitions in a do-math library, or redraw a saved map. '
        'Open dependency_map.html locally to explore it. By default, a new map follows all '
        'proposed proofs of the original proposition (the root), including unfinished arguments. '
        'It also follows any recorded negation of the root with an accepted proof on settled '
        'premises, even when the two sides conflict.'),
        epilog=('Select a card and follow thin arrows back to the results and definitions it uses '
                'or mentions. Check the Lean source for the exact declaration used. The command '
                'counts cards as units and links as edges. It counts each intermediate step on '
                'those links once, even if the step appears on several links.'))

    parser.add_argument('source', help='an instance created with this version of do-math, or a saved '
                         'dependency_map.json to redraw without opening the instance')
    parser.add_argument('--out', required=True, help='output folder outside the instance. The command writes or replaces dependency_map.html, '
                        'dependency_map.svg and dependency_map.json')
    parser.add_argument('--all', action='store_true',
                        help='include statements and definitions marked as units throughout the library, '
                             'with their alternative proofs. Steps outside the links are still omitted. '
                             'This option requires an instance.')
    args = parser.parse_args(argv)
    source = Path(args.source)
    try:
        if source.is_file():
            from runtime_support import read_json
            data = read_json(source)
            if (not isinstance(data, dict) or data.get('schema') != SCHEMA
                    or not all(isinstance(data.get(key), list) for key in ('units', 'edges', 'groups'))
                    or not isinstance(data.get('counts'), dict) or not isinstance(data.get('folded'), dict)):
                raise ValueError(f'{source} is not a dependency map written by this command. '
                                 'Use the saved dependency_map.json or the instance folder.')
            try:
                units = {unit['id'] for unit in data['units']}
                stray = sorted({edge[end] for edge in data['edges'] for end in ('source', 'target')} - units)
                if stray:
                    raise ValueError(f'{source} contains a link to or from {stray[0]}, which is not among its units. '
                                     'Use an intact copy of the map or draw it again from the instance.')
                steps = set()
                renderer = drawing()
                for edge in data['edges']:
                    if edge.get('kind') not in renderer.LINES:
                        raise ValueError(f"{source} has an invalid link kind: {edge.get('kind')!r}.")
                    for side in (edge, edge.get('proof'), edge.get('statement')):
                        if side is not None:
                            if not isinstance(side, dict) or not isinstance(side.get('via'), list):
                                raise ValueError(f'{source} has an invalid list of intermediate steps.')
                            steps.update(side['via'])
                if steps != set(data['folded']) or steps & units:
                    raise ValueError(f'{source} has inconsistent intermediate steps. '
                                     'Use an intact copy of the map or draw it again from the instance.')
                members = {}
                for unit in data['units']:
                    if unit.get('role') not in renderer.CARD or unit['role'] == 'root':
                        raise ValueError(f"{source} has an invalid card role for {unit['id']}.")
                    if unit.get('status') is not None and unit['status'] not in renderer.STATUSES:
                        raise ValueError(f"{source} has an invalid card status for {unit['id']}.")
                    members.setdefault(unit['group'], []).append(unit['id'])
                groups = {group['id']: sorted(group['units']) for group in data['groups']}
                roots = [unit['id'] for unit in data['units'] if unit.get('root')]
                if (roots != [data['root']] or len(units) != len(data['units'])
                        or len(groups) != len(data['groups'])
                        or groups != {key: sorted(names) for key, names in members.items()}
                        or any(data['counts'].get(key) != len(data[key]) for key in ('units', 'edges', 'groups'))):
                    raise ValueError(f'{source} has inconsistent map entries. Check the root, units, groups and counts. '
                                     'Use an intact copy of the map or draw it again from the instance.')
            except (KeyError, TypeError) as exc:
                raise ValueError(f'{source} has an invalid map entry. Check unit, link and group identifiers.') from exc
            if args.all:
                raise ValueError('--all needs the instance. Redrawing a saved map keeps its original scope.')
        elif (source / 'instance.json').is_file():
            data = from_instance(source, args.all)
        else:
            raise ValueError(f'{source} is neither an instance folder nor a dependency_map.json file. '
                             'Check the path and pass the saved JSON file to redraw a map.')
        result = write(data, args.out)
    except (ValueError, OSError) as error:
        say('depmap: ' + str(error), sys.stderr)
        return 2
    counts, draw = data['counts'], drawing()
    say(f"{draw.number(counts['units'], 'unit')}, {draw.number(counts['edges'], 'edge')}, "
        f"{draw.number(counts['groups'], 'group')}; {draw.number(len(data['folded']), 'folded element')} on edges; "
        f"scope: {draw.scope_words(data)}")
    if data.get('sequence') is not None:
        say(f"Map drawn from publication sequence {data['sequence']}. Recorded root state: {data.get('root_state')}.")
    for path in result['files'].values():
        say(path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
