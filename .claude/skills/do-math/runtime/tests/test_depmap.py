"""The dependency map: which elements are units, how steps fold into edges, alternatives, and the drawing.

The derivation tests work on small hand-made canons. Each is written as the files replay reads (the
structural index, the summary of the records, one published change with review's verdicts), and the
model comes from the real replay, so the tests hold the map to the model the runtime computes. The
class Page opens the page of a map in a browser and does what a reader does there; it runs only where
Playwright and a browser it can start are installed. The map of an instance published through the real
path is drawn in tests/test_views.py, whose tests publish that instance for themselves.
"""
import contextlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import depmap
import knowledge
from knowledge import replay
from runtime_support import read_json, write_json
from settings import defaults
from support import record_text

draw = depmap.drawing()
SVG = '{http://www.w3.org/2000/svg}'


def statement(name, weight='step', uses=(), mentions=(), module='Lib.Main', short=None, proves=None,
              proof='informal', standing='accepted', refutes=None, source=None):
    """A theorem of a hand-made canon. proof: None, 'informal' (written, Lean ends in sorry) or 'formal'."""
    return {'name': name, 'kind': 'theorem', 'weight': weight, 'uses': list(uses), 'mentions': list(mentions),
            'module': module, 'short': short, 'proves': proves, 'proof': proof, 'standing': standing, 'refutes': refutes,
            'source': source}


def definition(name, weight='step', uses=(), mentions=(), short=None, kind='def'):
    return {'name': name, 'kind': kind, 'weight': weight, 'uses': list(uses), 'mentions': list(mentions),
            'module': 'Lib.Defs', 'short': short, 'proves': None, 'proof': 'formal', 'standing': None}


def write_canon(folder, rows):
    """The files replay reads, for a canon given as rows; every proof receives the verdict its row names."""
    folder = Path(folder)
    entries, records, verdicts = {}, {}, []
    for row in rows:
        name, theorem = row['name'], row['kind'] == 'theorem'
        formal = row['proof'] == 'formal'
        entries[name] = {'name': name, 'kind': row['kind'], 'module': row['module'], 'file': row['module'].replace('.', '/') + '.lean',
                         'span': [1, 0, 2, 0], 'statement': name + ' : stated in Lean', 'statement_hash': 'hash-of-' + name,
                         'prop': theorem, 'statement_uses': row['mentions'], 'uses': row['uses'], 'library': [],
                         'lean_proof': 'complete' if formal else 'sorry'}
        records[name] = {'weight': row['weight'], 'short': row['short'], 'proves': row['proves'], 'refutes': row.get('refutes'),
                         'source': row.get('source'), 'description': 'What ' + name + ' is.', 'proof': row['proof'] == 'informal',
                         'approaches': []}
        if theorem and row['proof']:
            verdicts.append({'element': name, 'correct': 'not_confirmed' if row['standing'] == 'not_confirmed' else 'confirmed',
                             'accepted': row['standing'] == 'accepted', 'reason': 'Read by review.'})
        elif theorem:
            verdicts.append({'element': name, 'correct': 'not_applicable', 'accepted': False, 'reason': 'Stated faithfully.'})
    def rests_on_sorry(name, seen):
        # What Lean reports for a declaration: `sorryAx` when its own proof, or the proof of anything it
        # reaches through what it uses, ends in `sorry`.
        if name not in entries or name in seen:
            return False
        seen.add(name)
        return entries[name]['lean_proof'] == 'sorry' or any(
            rests_on_sorry(used, seen) for used in entries[name]['uses'] + entries[name]['statement_uses'])

    for name, entry in entries.items():
        entry['axioms'] = ['sorryAx'] if rests_on_sorry(name, set()) else []
    pairs = {f"same|{row['name']}|{row['proves']}": True for row in rows if row['proves']}
    pairs.update({f"negation|{row['name']}|{row['refutes']}": True for row in rows if row.get('refutes')})
    for part in ('canon', 'knowledge/events', 'knowledge/changes/c1'):
        (folder / part).mkdir(parents=True, exist_ok=True)
    write_json(folder / 'instance.json', {'schema': 3, 'root': 'Lib.root', 'library': 'Lib'})
    write_json(folder / 'settings.json', defaults())
    write_json(folder / 'canon/index.json', {'revision': 1, 'modules': {}, 'entries': entries, 'aux': {}, 'hidden': {},
                                             'pairs': pairs})
    write_json(folder / 'canon/records.json', records)
    write_json(folder / 'knowledge/events/c1.json', {'id': 'c1', 'sequence': 1, 'kind': 'change', 'folder': 'changes/c1',
                                                     'producer_role': 'attempt'})
    change = folder / 'knowledge/changes/c1'
    write_json(change / 'applied.json', {'added': [row['name'] for row in rows], 'replaced': [], 'records': []})
    write_json(change / 'assessment.json', {'publish': True, 'contribution': 'The canon of the test.', 'elements': verdicts})
    write_json(change / 'change.json', {'title': 'The canon', 'description': 'A hand-made canon.'})
    return folder


class MapCase(unittest.TestCase):
    def map(self, rows, everything=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return depmap.derive(replay(write_canon(temp.name, rows)), everything)

    @staticmethod
    def ids(data):
        return [unit['id'] for unit in data['units']]

    @staticmethod
    def unit(data, name):
        return next(unit for unit in data['units'] if unit['id'] == name)

    @staticmethod
    def edge(data, source, target):
        found = [edge for edge in data['edges'] if (edge['source'], edge['target']) == (source, target)]
        assert len(found) <= 1, found
        return found[0] if found else None


class Derivation(MapCase):
    def test_units_are_the_unit_weight_elements_the_root_rests_on(self):
        rows = [statement('Lib.root', 'unit', uses=['Lib.a', 'Lib.s']), statement('Lib.a', 'unit'),
                statement('Lib.s'), statement('Lib.stray', 'unit'), statement('Lib.strayStep', uses=['Lib.a'])]
        data = self.map(rows)
        self.assertEqual(self.ids(data), ['Lib.a', 'Lib.root'])
        self.assertEqual(data['scope'], 'root')
        self.assertEqual(data['counts'], {'elements': 5, 'units': 2, 'edges': 1, 'groups': 1})
        everything = self.map(rows, everything=True)
        self.assertEqual(self.ids(everything), ['Lib.a', 'Lib.root', 'Lib.stray'])
        self.assertEqual(everything['scope'], 'all')
        # The guide of the page carries in words which units the map shows; the page says them where a search finds nothing.
        self.assertIn('data-scope="every unit of the library"', draw.guide_of(everything))
        self.assertIn('data-scope="the units reached from the root"', draw.guide_of(data))

    def test_the_root_is_a_unit_whatever_its_record_says(self):
        data = self.map([statement('Lib.root', 'step', uses=['Lib.a']), statement('Lib.a', 'unit')])
        self.assertEqual(self.ids(data), ['Lib.a', 'Lib.root'])
        self.assertTrue(self.unit(data, 'Lib.root')['root'])
        self.assertEqual(self.edge(data, 'Lib.a', 'Lib.root')['kind'], 'direct')

    def test_a_step_is_folded_into_the_edge_that_passes_through_it(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.s2']), statement('Lib.s2', uses=['Lib.s1', 'Lib.b']),
                         statement('Lib.s1', uses=['Lib.a']), statement('Lib.a', 'unit'), statement('Lib.b', 'unit')])
        self.assertEqual(self.ids(data), ['Lib.a', 'Lib.b', 'Lib.root'])
        through_two = self.edge(data, 'Lib.a', 'Lib.root')
        self.assertEqual((through_two['kind'], through_two['via']), ('contracted', ['Lib.s1', 'Lib.s2']))
        self.assertEqual(through_two['proof'], {'direct': False, 'via': ['Lib.s1', 'Lib.s2']})
        self.assertIsNone(through_two['statement'])
        through_one = self.edge(data, 'Lib.b', 'Lib.root')
        self.assertEqual((through_one['kind'], through_one['via']), ('contracted', ['Lib.s2']))
        # No edge is drawn between the two units below: neither proof names the other.
        self.assertIsNone(self.edge(data, 'Lib.a', 'Lib.b'))
        self.assertEqual(sorted(data['folded']), ['Lib.s1', 'Lib.s2'])
        # The panel of a folded step prints its kind and its description beside its label.
        self.assertEqual(data['folded']['Lib.s1'], {'label': 's1', 'kind': 'theorem', 'description': 'What Lib.s1 is.'})

    def test_a_direct_use_stays_direct_and_keeps_the_folded_paths(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.a', 'Lib.s']), statement('Lib.s', uses=['Lib.a']),
                         statement('Lib.a', 'unit')])
        edge = self.edge(data, 'Lib.a', 'Lib.root')
        self.assertEqual((edge['kind'], edge['via']), ('direct', []))
        self.assertEqual(edge['proof'], {'direct': True, 'via': ['Lib.s']})

    def test_an_edge_stops_at_the_first_unit_on_a_path(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit', uses=['Lib.s']),
                         statement('Lib.s', uses=['Lib.b']), statement('Lib.b', 'unit')])
        self.assertEqual(self.edge(data, 'Lib.a', 'Lib.root')['kind'], 'direct')
        self.assertEqual(self.edge(data, 'Lib.b', 'Lib.a')['via'], ['Lib.s'])
        self.assertIsNone(self.edge(data, 'Lib.b', 'Lib.root'))

    def test_a_refuted_root_is_shown_as_refuted_with_the_refutation_and_what_it_rests_on(self):
        # The root has no proof. A statement that Lean confirmed as its negation is settled through a lemma.
        # The refutation is a step by its record and is drawn all the same, because it is the result.
        rows = [statement('Lib.root', 'unit', proof=None), statement('Lib.lemma', 'unit'),
                statement('Lib.notRoot', 'step', uses=['Lib.lemma'], refutes='Lib.root', module='Lib.Against'),
                statement('Lib.stray', 'unit')]
        data = self.map(rows)
        self.assertEqual(self.ids(data), ['Lib.notRoot', 'Lib.lemma', 'Lib.root'])
        root, against = self.unit(data, 'Lib.root'), self.unit(data, 'Lib.notRoot')
        self.assertEqual((root['refuted'], root['settled'], against['refutes'], against['settled']),
                         (True, False, 'Lib.root', True))
        self.assertEqual(self.edge(data, 'Lib.notRoot', 'Lib.root')['kind'], 'refutation')
        self.assertEqual(self.edge(data, 'Lib.lemma', 'Lib.notRoot')['kind'], 'direct')
        self.assertEqual(data['root_state'], 'informal_refuted')
        self.assertIn('disproved', draw.status_of(root))
        self.assertIn('negation of the root', draw.status_of(against))
        # A refutation that is not settled refutes nothing yet: the root is not marked, and the default map does
        # not start from it. With every unit in scope its card and its line are drawn when it is a unit.
        open_rows = [statement('Lib.root', 'unit', proof=None),
                     statement('Lib.notRoot', 'unit', refutes='Lib.root', proof=None, module='Lib.Against')]
        open_map = self.map(open_rows)
        self.assertEqual((self.ids(open_map), self.unit(open_map, 'Lib.root')['refuted']), (['Lib.root'], False))
        all_units = self.map(open_rows, everything=True)
        self.assertEqual(self.edge(all_units, 'Lib.notRoot', 'Lib.root')['kind'], 'refutation')
        # The drawing shows the refutation: its heavy line in the colour of its kind, the entry of the legend for
        # that line, and under the title how the root stands and that the map starts from the refutation as well.
        tree = ElementTree.fromstring(draw.render(data)[0])
        heavy = [edge.get('stroke') for edge in tree.findall(f".//{SVG}g[@class='edge']") if edge.get('data-kind') == 'refutation']
        self.assertEqual(heavy, [draw.REFUTATION_COLOUR])
        texts = [''.join(element.itertext()) for element in tree.iter(f'{SVG}text')]
        self.assertIn(draw.LEGEND['refutation'], texts)
        self.assertTrue(any(draw.ROOT_STATES['informal_refuted'] in line
                            and 'the units reached from the root and from its refutation' in line for line in texts))
        self.assertIn('data-scope="the units reached from the root and from its refutation"', draw.guide_of(data))
        # The command says the same of this map.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        write_json(Path(folder.name) / 'dependency_map.json', data)
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            self.assertEqual(depmap.main([str(Path(folder.name) / 'dependency_map.json'), '--out', folder.name]), 0)
        # The line gives each count with its noun in the number of the count: this map has one group.
        self.assertIn('3 units, 2 edges, 1 group; 0 folded elements on edges; '
                      'scope: the units reached from the root and from its refutation', shown.getvalue())

    def test_a_contested_root_is_shown_with_what_its_proof_and_its_refutation_rest_on(self):
        # The root and a statement that Lean confirmed as its negation both carry settled proofs, so neither stands.
        # The map starts from both: what the refutation rests on is on it beside what the proof rests on, and the
        # words that say which units the map shows name both.
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.lemma']), statement('Lib.lemma', 'unit'),
                         statement('Lib.notRoot', 'step', uses=['Lib.other'], refutes='Lib.root', module='Lib.Against'),
                         statement('Lib.other', 'unit')])
        self.assertEqual(data['root_state'], 'contested')
        self.assertEqual(self.ids(data), ['Lib.notRoot', 'Lib.lemma', 'Lib.other', 'Lib.root'])
        self.assertEqual(self.edge(data, 'Lib.notRoot', 'Lib.root')['kind'], 'refutation')
        self.assertEqual(draw.scope_words(data), 'the units reached from the root and from its refutation')
        self.assertIn('data-scope="the units reached from the root and from its refutation"', draw.guide_of(data))

    def test_a_contested_card_identifies_which_side_can_still_support_settlement(self):
        for positive, negative, expected in (
                ('accepted', 'accepted', 'excluded'), ('held', 'held', 'neither'),
                ('held', 'accepted', 'negation'), ('accepted', 'held', 'statement')):
            with self.subTest(positive=positive, negative=negative):
                data = self.map([statement('Lib.root', 'unit', standing=positive),
                                 statement('Lib.opposite', 'unit', standing=negative, refutes='Lib.root')])
                unit = self.unit(data, 'Lib.root')
                self.assertEqual((unit['status'], unit['conflict']), ('contested', expected))

    def test_the_original_verdict_survives_settlement_by_another_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            instance = write_canon(folder, [statement('Lib.root', 'unit', standing='not_confirmed'),
                                            statement('Lib.again', proves='Lib.root')])
            path = instance / 'knowledge/changes/c1/assessment.json'
            assessment = read_json(path)
            for judgment in ('not_confirmed', 'undetermined'):
                assessment['elements'][0]['correct'] = judgment
                write_json(path, assessment)
                root = self.unit(depmap.from_instance(instance), 'Lib.root')
                self.assertEqual((root['status'], root['standing'], root['proof_judgment']),
                                 ('proved', 'not_confirmed', judgment))

    def test_a_card_carries_the_statement_in_words_that_its_record_gives(self):
        # The refutation is a step by its record and has a card all the same, so its card carries the statement
        # of its record as the card of a unit does. A unit whose record has no statement in words carries none.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = write_canon(temp.name, [statement('Lib.root', 'unit', proof=None),
                                         statement('Lib.notRoot', 'step', refutes='Lib.root', module='Lib.Against')])
        record = folder / 'canon/records/Lib/notRoot.md'
        record.parent.mkdir(parents=True)
        record.write_text(record_text('The root fails.', statement='Some sum of odd numbers is no square.',
                                      refutes='Lib.root'), encoding='utf-8')
        data = depmap.from_instance(folder)
        self.assertEqual(self.ids(data), ['Lib.notRoot', 'Lib.root'])
        self.assertEqual(self.unit(data, 'Lib.notRoot')['statement'], 'Some sum of odd numbers is no square.')
        self.assertNotIn('statement', self.unit(data, 'Lib.root'))

    def test_another_proof_is_an_alternative_of_its_statement(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.a'], standing='held'),
                         statement('Lib.a', 'unit'), statement('Lib.b', 'unit'),
                         statement('Lib.rootAgain', 'step', uses=['Lib.b'], proves='Lib.root', module='Lib.Later')])
        self.assertEqual(self.ids(data), ['Lib.a', 'Lib.b', 'Lib.root', 'Lib.rootAgain'])
        other = self.unit(data, 'Lib.rootAgain')
        self.assertEqual((other['role'], other['proves'], other['root']), ('proof', 'Lib.root', False))
        self.assertEqual(self.edge(data, 'Lib.rootAgain', 'Lib.root')['kind'], 'alternative')
        # What each proof names enters that proof's card, so the two proofs are not read as joint inputs.
        self.assertEqual(self.edge(data, 'Lib.b', 'Lib.rootAgain')['kind'], 'direct')
        self.assertIsNone(self.edge(data, 'Lib.b', 'Lib.root'))
        self.assertIsNone(self.edge(data, 'Lib.a', 'Lib.rootAgain'))
        # The statement is settled through the accepted proof although its own proof is held back.
        root = self.unit(data, 'Lib.root')
        self.assertEqual((root['standing'], root['settled']), ('held', True))
        self.assertEqual((other['standing'], other['settled']), ('accepted', True))

    def test_a_statement_is_formal_through_a_proof_that_does_not_settle_it(self):
        # The root is settled by its written proof, which review accepted. Its second proof is complete in Lean, and
        # review held it back. The statement is settled and, independently of that, one of its proofs is formal.
        data = self.map([statement('Lib.root', 'unit'),
                         statement('Lib.rootInLean', proves='Lib.root', proof='formal', standing='held', module='Lib.Later')])
        root, other = self.unit(data, 'Lib.root'), self.unit(data, 'Lib.rootInLean')
        self.assertTrue(root['formal'] and other['formal'])
        self.assertEqual((root['settled'], other['settled']), (True, False))
        self.assertEqual((root['proof_settled'], root['proof_formal']), (True, False))
        self.assertEqual((other['proof_settled'], other['proof_formal']), (False, True))
        # The card of the root says that it is proved, through the accepted proof, and that this proof is not yet
        # formally verified. The proof that Lean has checked is correct and held back: its card says that it proves
        # the statement and that a simpler or more explanatory proof is sought, and not that the root is formally
        # verified, which needs the accepted proof.
        self.assertEqual(draw.status_of(root), ['root', 'statement', 'proved', 'not yet formally verified in Lean'])
        self.assertEqual(draw.status_of(other), ['another proof', 'proved', 'a simpler or more explanatory proof is sought'])
        self.assertEqual((root['status'], other['status']), ('proved', 'improvable'))
        self.assertEqual(data['root_state'], 'informal_proved')
        self.assertEqual(draw.state_words(data), 'the root is settled. No proof that settles it meets all the Lean and axiom requirements')

    def test_a_proof_named_by_another_proof_is_read_as_its_statement(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.aAgain']), statement('Lib.a', 'unit', proof=None),
                         statement('Lib.aAgain', 'unit', proves='Lib.a', module='Lib.Later')])
        self.assertEqual(self.edge(data, 'Lib.a', 'Lib.root')['kind'], 'direct')
        self.assertIsNone(self.edge(data, 'Lib.aAgain', 'Lib.root'))
        self.assertEqual(self.edge(data, 'Lib.aAgain', 'Lib.a')['kind'], 'alternative')

    def test_an_alternative_can_depend_on_its_own_statement(self):
        for used, via in (('Lib.root', []), ('Lib.step', ['Lib.step'])):
            with self.subTest(used=used):
                data = self.map([statement('Lib.root', 'unit', proof=None),
                                 statement('Lib.step', uses=['Lib.root']),
                                 statement('Lib.again', proves='Lib.root', uses=[used], module='Lib.Later')])
                self.assertFalse(self.unit(data, 'Lib.root')['settled'])
                self.assertEqual(self.edge(data, 'Lib.root', 'Lib.again')['proof'],
                                 {'direct': not via, 'via': via})
                self.assertEqual(self.edge(data, 'Lib.again', 'Lib.root')['kind'], 'alternative')
                self.assertEqual(sorted(data['folded']), via)
                svg = ElementTree.fromstring(draw.render(data)[0])
                self.assertEqual(len(svg.findall(f".//{SVG}g[@class='edge']")), 2)

    def test_another_proof_of_a_folded_statement_is_folded_with_it(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.s']), statement('Lib.s', uses=['Lib.a']),
                         statement('Lib.sAgain', 'unit', uses=['Lib.b'], proves='Lib.s', module='Lib.Later'),
                         statement('Lib.a', 'unit'), statement('Lib.b', 'unit')])
        self.assertEqual(self.ids(data), ['Lib.a', 'Lib.b', 'Lib.root'])
        for source in ('Lib.a', 'Lib.b'):
            self.assertEqual(self.edge(data, source, 'Lib.root')['via'], ['Lib.s'])

    def test_a_definition_that_is_a_unit_appears_with_the_statements_that_mention_it(self):
        data = self.map([
            statement('Lib.root', 'unit', uses=['Lib.a', 'Lib.tool'], mentions=['Lib.object']),
            statement('Lib.a', 'unit', mentions=['Lib.derived']),
            definition('Lib.object', 'unit', short='the object'),
            definition('Lib.derived', 'step', uses=['Lib.object']),
            definition('Lib.tool', 'unit'), definition('Lib.unused', 'unit'), definition('Lib.helper', 'step')])
        self.assertEqual(self.ids(data), ['Lib.object', 'Lib.tool', 'Lib.a', 'Lib.root'])
        self.assertEqual(self.unit(data, 'Lib.object')['role'], 'definition')
        self.assertNotIn('standing', self.unit(data, 'Lib.object'))
        mention = self.edge(data, 'Lib.object', 'Lib.root')
        self.assertEqual((mention['kind'], mention['via'], mention['statement']), ('mention', [], {'direct': True, 'via': []}))
        through = self.edge(data, 'Lib.object', 'Lib.a')
        self.assertEqual((through['kind'], through['via']), ('mention', ['Lib.derived']))
        # A definition that only the proof uses is a proof edge.
        self.assertEqual(self.edge(data, 'Lib.tool', 'Lib.root')['kind'], 'direct')

    def test_a_definition_stays_a_mention_when_the_proof_also_uses_it(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.object', 'Lib.s'], mentions=['Lib.object']),
                         statement('Lib.s', mentions=['Lib.object']), definition('Lib.object', 'unit')])
        edge = self.edge(data, 'Lib.object', 'Lib.root')
        self.assertEqual(edge['kind'], 'mention')
        self.assertEqual(edge['proof'], {'direct': True, 'via': ['Lib.s']})

    def test_a_definition_is_joined_to_what_its_body_names_and_to_what_its_type_mentions(self):
        data = self.map([statement('Lib.root', 'unit', mentions=['Lib.tool']),
                         definition('Lib.tool', 'unit', uses=['Lib.part'], mentions=['Lib.object']),
                         definition('Lib.part', 'unit'), definition('Lib.object', 'unit')])
        self.assertEqual(self.ids(data), ['Lib.object', 'Lib.part', 'Lib.tool', 'Lib.root'])
        named = self.edge(data, 'Lib.part', 'Lib.tool')
        self.assertEqual((named['kind'], named['proof'], named['statement']), ('direct', {'direct': True, 'via': []}, None))
        typed = self.edge(data, 'Lib.object', 'Lib.tool')
        self.assertEqual((typed['kind'], typed['proof'], typed['statement']), ('mention', None, {'direct': True, 'via': []}))

    def test_alternatives_can_close_a_cycle_and_the_map_is_still_drawn(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.t']),
                         statement('Lib.s', 'unit', proof=None),
                         statement('Lib.t', 'unit', uses=['Lib.s']),
                         statement('Lib.sAgain', 'unit', uses=['Lib.t'], proves='Lib.s', module='Lib.Later')])
        self.assertEqual(self.edge(data, 'Lib.s', 'Lib.t')['kind'], 'direct')
        self.assertEqual(self.edge(data, 'Lib.t', 'Lib.sAgain')['kind'], 'direct')
        self.assertEqual(self.edge(data, 'Lib.sAgain', 'Lib.s')['kind'], 'alternative')
        # Neither statement settles the other, and the layout does not need an acyclic map.
        self.assertFalse(self.unit(data, 'Lib.s')['settled'])
        svg = draw.render(data)[0]
        self.assertEqual(len(ElementTree.fromstring(svg).findall(f".//{SVG}g[@class='edge']")), len(data['edges']))
        # The layout turns one edge of the cycle around to place the cards and draws it in its own direction all the
        # same: every line leaves the card of what is used and ends, where its arrowhead is, at the card of what uses it.
        geometry = draw.layered(data, {unit['id']: draw.card_of(unit) for unit in data['units']})
        for edge, route in zip(data['edges'], geometry['edges']):
            for (px, py), name in ((route['points'][0], edge['source']), (route['points'][-1], edge['target'])):
                x, y, w, h = geometry['cards'][name]
                self.assertTrue(px in (x, x + w) and y <= py <= y + h, (edge['source'], edge['target'], name))
            self.assertEqual((route['pieces'][0][0], route['pieces'][-1][-1]), (route['points'][0], route['points'][-1]))

    def test_a_unit_carries_its_label_its_lean_name_its_kind_and_its_standing(self):
        data = self.map([
            statement('Lib.root', 'unit', uses=['Lib.held', 'Lib.open', 'Lib.gap', 'Lib.formal'], short='the main theorem',
                      mentions=['Lib.Shape']),
            statement('Lib.held', 'unit', standing='held'), statement('Lib.open', 'unit', proof=None, source='euclid'),
            statement('Lib.gap', 'unit', standing='not_confirmed'), statement('Lib.formal', 'unit', proof='formal'),
            definition('Lib.Shape', 'unit', kind='inductive')])
        root = self.unit(data, 'Lib.root')
        self.assertEqual((root['id'], root['label'], root['kind'], root['role']),
                         ('Lib.root', 'the main theorem', 'theorem', 'statement'))
        # The panel of the page prints these three for a selected unit, and its search reads the last two.
        self.assertEqual((root['lean'], root['description'], root['module']),
                         ('Lib.root : stated in Lean', 'What Lib.root is.', 'Lib.Main'))
        self.assertEqual(self.unit(data, 'Lib.held')['label'], 'held')  # the last component of the Lean name
        self.assertEqual(self.unit(data, 'Lib.Shape')['kind'], 'inductive')
        found = {name.rsplit('.', 1)[1]: (unit.get('standing'), unit.get('settled'), unit.get('formal'))
                 for name, unit in ((u['id'], u) for u in data['units'])}
        self.assertEqual(found, {'root': ('accepted', False, False), 'held': ('held', False, False),
                                 'open': ('no_proof', False, False), 'gap': ('not_confirmed', False, False),
                                 'formal': ('accepted', True, True), 'Shape': (None, None, None)})
        # Each unit also carries where it stands in the words of the views, which its card shows, and the kind of
        # that standing, which colours the mark of the card. The held proof proves its statement all the same.
        said = {name.rsplit('.', 1)[1]: (unit.get('status'), unit.get('words')) for name, unit in
                ((u['id'], u) for u in data['units'])}
        self.assertEqual(said, {'root': ('follows', ['open', 'follows from open statements']),
                                'held': ('improvable', ['proved', 'a simpler or more explanatory proof is sought']),
                                'open': ('open', ['open']), 'gap': ('gap', ['open', 'the proof has a gap or an error']),
                                'formal': ('proved', ['proved', 'formally verified in Lean']), 'Shape': (None, None)})
        # A statement that its record takes from a published source says so on its card, and the page explains the words.
        taken = self.unit(data, 'Lib.open')
        self.assertEqual((taken['source'], draw.status_of(taken)), ('euclid', ['statement', 'open', 'from the literature']))
        self.assertNotIn('source', self.unit(data, 'Lib.held'))
        self.assertIn('<dt data-word="from the literature">', draw.guide_of(data))

    def test_units_are_grouped_by_the_folder_of_their_module(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.a', 'Lib.b'], module='Lib.Root'),
                         statement('Lib.a', 'unit', module='Lib.Columns.Basic'),
                         statement('Lib.b', 'unit', module='Lib.Columns.Signs'),
                         statement('Lib.c', 'unit', module='Lib.Unused.One')])
        self.assertEqual(data['groups'], [{'id': 'Lib', 'label': 'Lib', 'units': ['Lib.root']},
                                          {'id': 'Lib.Columns', 'label': 'Lib.Columns', 'units': ['Lib.a', 'Lib.b']}])
        self.assertEqual(self.unit(data, 'Lib.a')['group'], 'Lib.Columns')
        self.assertEqual(depmap.folder_of('Lib'), 'Lib')


def wide_canon():
    """Three groups, nine units over five layers, a step, a definition, and a second proof of the root."""
    return [
        definition('Lib.object', 'unit', short='the object <of> "study" & more'),
        statement('Lib.count', 'unit', mentions=['Lib.object'], module='Lib.Counting.Basic'),
        statement('Lib.bound', 'unit', uses=['Lib.count', 'Lib.glue'], mentions=['Lib.object'], module='Lib.Counting.Bounds'),
        statement('Lib.glue', uses=['Lib.sign']), statement('Lib.sign', 'unit', module='Lib.Signs.Basic', proof=None),
        statement('Lib.column', 'unit', uses=['Lib.sign', 'Lib.count'], module='Lib.Signs.Columns', standing='held'),
        statement('Lib.mono', 'unit', uses=['Lib.bound', 'Lib.column'], module='Lib.Signs.Columns', standing='not_confirmed'),
        statement('Lib.diag', 'unit', uses=['Lib.count'], module='Lib.Signs.Diagonal', proof='formal'),
        statement('Lib.root', 'unit', uses=['Lib.mono', 'Lib.column'], mentions=['Lib.object'], short='every row is unimodal'),
        statement('Lib.rootByDiagonal', 'unit', uses=['Lib.column', 'Lib.diag'], proves='Lib.root', module='Lib.Ways'),
    ]


def hub_canon():
    """A definition and a first result that a chain of twelve statements in three groups uses, and a root that uses them all."""
    rows = [definition('Lib.object', 'unit'), statement('Lib.first', 'unit', mentions=['Lib.object'], module='Lib.Start.Basic')]
    for step in range(1, 13):
        before = [f'Lib.s{step - 1}'] if step > 1 else []
        rows.append(statement(f'Lib.s{step}', 'unit', uses=['Lib.object', 'Lib.first', *before], mentions=['Lib.object'],
                              module=f"Lib.{('Counting', 'Signs', 'Tables')[step % 3]}.Part{step}"))
    rows.append(statement('Lib.root', 'unit', uses=['Lib.object', 'Lib.first', *[f'Lib.s{step}' for step in range(1, 13)]]))
    return rows


def lines_of(geometry):
    """The straight parts of every net, each once: (start, end, net)."""
    nets = {}
    for route in geometry['edges']:
        nets.setdefault(route['net'], []).append(route['points'])
    return [(start, end, net) for net, routes in nets.items() for start, end in draw.stretches(routes)]


class Drawing(MapCase):
    def test_every_unit_and_edge_is_drawn_and_marked_for_the_page(self):
        data = self.map(wide_canon())
        # A record may hold any text. No markup in a description ends the data of the page or opens anything inside them.
        self.unit(data, 'Lib.count')['description'] = 'What Lib.count is, written beside </script>, <!-- and <script> in its record.'
        svg, page = draw.render(data)
        tree = ElementTree.fromstring(svg)  # well formed although a label carries <, " and &
        nodes = tree.findall(f".//{SVG}g[@class='node']")
        self.assertEqual(sorted(node.get('data-node') for node in nodes), sorted(self.ids(data)))
        edges = tree.findall(f".//{SVG}g[@class='edge']")
        self.assertEqual(sorted((edge.get('data-source'), edge.get('data-target'), edge.get('data-kind')) for edge in edges),
                         sorted((edge['source'], edge['target'], edge['kind']) for edge in data['edges']))
        self.assertEqual(len({edge.get('id') for edge in edges}), len(data['edges']))
        texts = [''.join(element.itertext()) for element in tree.iter(f'{SVG}text')]
        self.assertIn('every row is unimodal', texts)
        self.assertIn('Lib.rootByDiagonal', texts)
        self.assertIn('via glue', texts)
        said = {unit['id']: draw.status_of(unit) for unit in data['units']}
        self.assertEqual(said['Lib.root'], ['root', 'statement', 'open', 'follows from open statements'])
        self.assertEqual(said['Lib.rootByDiagonal'], ['another proof', 'follows from open statements'])
        # Complete in Lean, but resting on a statement whose proof ends in sorry: proved and not formally verified.
        self.assertEqual(said['Lib.diag'], ['statement', 'proved', 'not yet formally verified in Lean'])
        self.assertEqual(said['Lib.sign'], ['statement', 'open'])
        self.assertEqual(said['Lib.object'], ['definition'])
        for unit in data['units']:
            for line in draw.card_of(unit)['status']:
                self.assertIn(line, texts)
        self.assertEqual(sorted(group.get('data-group') for group in tree.findall(f".//{SVG}g[@class='group']")),
                         ['Lib', 'Lib.Counting', 'Lib.Signs'])
        # The page holds the same drawing and the data its panel reads.
        self.assertIn(svg, page)
        payload = page.split('<script type="application/json" id="map-data">', 1)[1].split('</script>', 1)[0]
        self.assertEqual(json.loads(payload), data)
        self.assertNotIn('<', payload)

    def test_a_statement_whose_proof_is_a_card_of_its_own_does_not_say_no_proof(self):
        # The root is posed without a proof and proved by another declaration, as a root fixed with the user is.
        data = self.map([statement('Lib.root', 'unit', proof=None), statement('Lib.a', 'unit'),
                         statement('Lib.rootProof', 'unit', uses=['Lib.a'], proves='Lib.root', module='Lib.Later')])
        bare = draw.proved_apart(data)
        self.assertEqual(bare, {'Lib.root'})
        root, proof = self.unit(data, 'Lib.root'), self.unit(data, 'Lib.rootProof')
        self.assertEqual((root['standing'], root['settled']), ('no_proof', True))
        proved = ['proved', 'not yet formally verified in Lean']
        self.assertEqual(draw.status_of(root, bare), ['root', 'statement', 'proof on a separate card', *proved])
        self.assertEqual(draw.status_of(proof, bare), ['proof', *proved])
        tree = ElementTree.fromstring(draw.render(data)[0])
        nodes = {node.get('data-node'): node for node in tree.findall(f".//{SVG}g[@class='node']")}
        self.assertEqual(nodes['Lib.root'].get('data-status'),
                         'root · statement · proof on a separate card · proved · not yet formally verified in Lean')
        # The mark of the standing is on the card of the proof and not on the card of the statement.
        self.assertIsNone(nodes['Lib.root'].find(f"{SVG}rect[@class='standing']"))
        self.assertIsNotNone(nodes['Lib.rootProof'].find(f"{SVG}rect[@class='standing']"))
        texts = [''.join(element.itertext()) for element in tree.iter(f'{SVG}text')]
        self.assertNotIn('no proof', texts)  # neither a card nor the legend says it
        # A statement that has a proof of its own keeps its words, and its other proof is another proof.
        self.assertEqual(draw.proved_apart(self.map(wide_canon())), set())
        # A statement with no proof at all says so.
        alone = self.map([statement('Lib.root', 'unit', proof=None)])
        self.assertEqual(draw.status_of(self.unit(alone, 'Lib.root'), draw.proved_apart(alone)),
                         ['root', 'statement', 'open'])

    def test_the_page_explains_every_word_the_views_can_put_on_a_card(self):
        # The words come from the runtime with the data (knowledge.status_parts) and their explanations from the
        # drawing, which reads nothing of the runtime. Each kind of standing has its mark, and each word its entry.
        self.assertEqual(set(draw.STATUSES), set(knowledge.STATUSES))
        self.assertEqual([word for word in knowledge.WORDS if word not in draw.GLOSSARY], [])
        # An open root that is proved all the same, by a proof that is held back, is said to be proved under the title.
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit', standing='held')])
        self.assertEqual(data['root_state'], 'unresolved')
        self.assertEqual(draw.state_words(data), 'the root is proved; a simpler or more explanatory proof is sought for '
                                                 'part of the argument')

    def test_the_legend_names_what_occurs_and_the_subtitle_says_how_the_root_stands(self):
        data = self.map(wide_canon())
        svg = draw.render(data)[0]
        texts = [''.join(element.itertext()) for element in ElementTree.fromstring(svg).iter(f'{SVG}text')]
        for kind in ('direct', 'contracted', 'mention', 'alternative'):
            self.assertIn(draw.LEGEND[kind], texts)
        self.assertNotIn(draw.LEGEND['refutation'], texts)
        for role in ('statement', 'definition', 'proof', 'root'):
            self.assertIn(draw.CARD_WORDS[role], texts)
        # The marks of the kinds of standing that occur on the map: the canon holds a proof in each of these.
        occurring = {unit['status'] for unit in data['units'] if unit.get('status')}
        self.assertEqual(occurring, {'proved', 'follows', 'open', 'gap'})
        for status in occurring:
            self.assertIn(draw.STATUSES[status][0], texts)
        self.assertNotIn(draw.STATUSES['improvable'][0], texts)
        self.assertIn(draw.BRANCH_WORDS, texts)  # what a dot on a line means
        self.assertEqual(data['root_state'], 'unresolved')
        self.assertTrue(any('the root is open' in line and '9 units in 3 groups, 15 lines, 1 step folded into the lines' in line for line in texts))
        self.assertFalse(any('unresolved' in line for line in texts))
        self.assertNotIn('stroke-dasharray=""', svg)  # a solid line carries no dash pattern, not an empty one
        # A map without a definition and without a second proof has neither in its legend.
        plain = self.map([statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit')])
        texts = [''.join(element.itertext()) for element in ElementTree.fromstring(draw.render(plain)[0]).iter(f'{SVG}text')]
        self.assertIn(draw.LEGEND['direct'], texts)
        for absent in (draw.LEGEND['mention'], draw.LEGEND['alternative'], draw.CARD_WORDS['definition'], 'no proof'):
            self.assertNotIn(absent, texts)
        # The page explains arrows, the colours of lines and dots on a map that has lines. A map of one card has
        # none, and its page keeps the heading and the entry of the card.
        self.assertIn('An arrow runs', draw.guide_of(plain))
        alone = self.map([statement('Lib.root', 'unit')])
        self.assertEqual(alone['edges'], [])
        guide = draw.guide_of(alone)
        self.assertNotIn('An arrow runs', guide)
        self.assertIn('<h3>How to read the map</h3><ul>', guide)
        self.assertIn(f"</span>{draw.CARD_WORDS['root']}</li>", guide)

    def test_the_lines_of_a_card_have_one_colour_and_those_of_a_definition_are_lighter(self):
        # In hub_canon the definition Lib.object is mentioned in thirteen statements and named in the proof of the
        # root, so it sends dotted lines and a solid one; the statements send solid lines.
        data = self.map(hub_canon())
        role = {unit['id']: unit['role'] for unit in data['units']}
        self.assertEqual({edge['kind'] for edge in data['edges'] if edge['source'] == 'Lib.object'}, {'direct', 'mention'})
        svg = draw.render(data)[0]
        tree = ElementTree.fromstring(svg)
        strokes, first = {}, []  # the colours of the lines that leave each card; whether each line leaves a definition
        for group in tree.find(f".//{SVG}g[@id='routes']"):
            if group.get('class') == 'edge':
                names = [group.get('id')]
                for mark in group.findall(f'{SVG}path[@fill]'):  # the arrowhead and the dots have the colour of the line
                    self.assertEqual(mark.get('fill'), group.get('stroke'))
            elif group.get('class') == 'shared':
                names = group.get('data-edges').split()
            else:
                continue
            for name in names:
                source = data['edges'][int(name[1:])]['source']
                strokes.setdefault(source, set()).add(group.get('stroke'))
                first.append(role[source] == 'definition')
        self.assertEqual(set(strokes), {edge['source'] for edge in data['edges']})
        # The lines that leave one card have one colour, whatever their kind: a colour of the palette for a
        # statement, and such a colour lighter for a definition.
        light = {draw.lighter(colour) for colour in draw.PALETTE}
        self.assertFalse(light & set(draw.PALETTE))
        for source, found in strokes.items():
            self.assertEqual(len(found), 1, source)
            self.assertTrue(found <= (light if role[source] == 'definition' else set(draw.PALETTE)), (source, found))
        # Lighter means mixed with white: what the colour shows on white at that opacity.
        self.assertEqual(draw.lighter('#000000', 0.5), '#808080')
        self.assertEqual((draw.lighter('#256D9D', 1), draw.lighter('#256D9D', 0)), ('#256D9D', '#FFFFFF'))
        self.assertTrue(0.45 < draw.LIGHT < 0.65)  # the range in which the lighter lines were seen to read well
        # The lighter lines are drawn before the others, so that the casing of a lighter line cuts no stronger line.
        self.assertTrue(any(first) and not all(first))
        self.assertEqual(first, sorted(first, reverse=True))
        # The legend of the drawing and the guide of the page say both, and show a lighter line.
        texts = [''.join(element.itertext()) for element in tree.iter(f'{SVG}text')]
        guide = draw.guide_of(data)
        sample = f'stroke="{draw.lighter(draw.SAMPLE_COLOUR)}"'
        self.assertIn(draw.LIGHT_WORDS, texts)
        self.assertIn(draw.COLOUR_WORDS, texts)
        self.assertIn(sample, svg.split('<g id="drawing"')[0])
        self.assertIn(draw.LIGHT_WORDS, guide)
        self.assertIn('Lines from the same card share a colour.', guide)
        self.assertIn(sample, guide)
        self.assertIn(f'stroke="{draw.SAMPLE_COLOUR}" stroke-width="1.7" stroke-dasharray="{draw.LINES["mention"][0]}"', guide)
        # A heavy line has the colour of its kind, so on a map with a heavy line the sentence speaks of the thin ones.
        wide = self.map(wide_canon())
        svg = draw.render(wide)[0]
        tree = ElementTree.fromstring(svg)
        texts = [''.join(element.itertext()) for element in tree.iter(f'{SVG}text')]
        self.assertIn('thin ' + draw.COLOUR_WORDS, texts)
        self.assertNotIn(draw.COLOUR_WORDS, texts)
        self.assertIn('Thin lines from the same card share a colour.', draw.guide_of(wide))
        heavy = [edge.get('stroke') for edge in tree.findall(f".//{SVG}g[@class='edge']") if edge.get('data-kind') == 'alternative']
        self.assertEqual(heavy, [draw.ALTERNATIVE_COLOUR])
        # The definition of that map is only mentioned, and its dotted lines have the colour of its card as well.
        dotted = {edge.get('stroke') for edge in tree.findall(f".//{SVG}g[@class='edge']") if edge.get('data-kind') == 'mention'}
        self.assertEqual(len(dotted), 1)
        self.assertTrue(dotted <= light)
        # The words on the lines are in the drawing and not in the page, and each legend says where the steps are named.
        self.assertIn(draw.LEGEND['contracted'], texts)
        self.assertIn(draw.PAGE_LEGEND['contracted'], draw.guide_of(wide))
        self.assertNotIn(draw.LEGEND['contracted'], draw.guide_of(wide))
        # A map without a definition has no lighter line and says nothing of one.
        plain = self.map([statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit')])
        self.assertNotIn(draw.LIGHT_WORDS, draw.render(plain)[0])
        self.assertNotIn(draw.LIGHT_WORDS, draw.guide_of(plain))

    def test_a_label_that_finds_no_room_counts_its_steps_and_covers_no_card(self):
        # Three steps with long names lie between two units that stand side by side: their names are wider
        # than the space between the two cards.
        long = 'a step whose name is much longer than the space between two layers, number '
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.s3']), statement('Lib.s3', uses=['Lib.s2'], short=long + 'three'),
                         statement('Lib.s2', uses=['Lib.s1'], short=long + 'two'),
                         statement('Lib.s1', uses=['Lib.a'], short=long + 'one'), statement('Lib.a', 'unit')])
        edge = self.edge(data, 'Lib.a', 'Lib.root')
        self.assertEqual(edge['via'], ['Lib.s1', 'Lib.s2', 'Lib.s3'])
        self.assertEqual(draw.via_text(data, edge), f'via {long}one, {long}two, {long}three')
        self.assertEqual(draw.via_text(data, edge, 1), f'via {long}one and 2 more')
        cards = {unit['id']: draw.card_of(unit) for unit in data['units']}
        route = draw.layered(data, cards)['edges'][data['edges'].index(edge)]
        self.assertEqual(route['words'], 'via 3 steps')
        for box in draw.layered(data, cards)['cards'].values():
            self.assertFalse(draw.overlap(route['label'], box))
        tree = ElementTree.fromstring(draw.render(data)[0])
        label = tree.find(f".//{SVG}g[@class='route-label']")
        self.assertEqual(label.find(f'{SVG}text').text, 'via 3 steps')
        self.assertEqual(label.find(f'{SVG}title').text, 'via Lib.s1, Lib.s2, Lib.s3')  # every name stays with the line

    def test_the_page_carries_the_guide_to_its_map(self):
        data = self.map(wide_canon())
        svg, page = draw.render(data)
        for mark in ('__TITLE__', '__GUIDE__', '__SVG__', '__DATA__'):
            self.assertNotIn(mark, page)
        guide = draw.guide_of(data, draw.proved_apart(data))
        self.assertIn(guide, page)
        self.assertIn('<div class="about" data-scope="the units reached from the root">', guide)
        self.assertIn('Start with <a href="#node=Lib.root">every row is unimodal</a>. The root is open.', guide)
        self.assertIn('9 cards in 3 groups and 15 lines. The lines include 1 folded step.', guide)
        # The short name of the root is text, whatever its record wrote in it: none of it is read as markup of the page.
        marked = draw.guide_of({**data, 'root_label': 'rows with k < n & "more"'})
        self.assertIn('>rows with k &lt; n &amp; &quot;more&quot;</a>. The root is open.', marked)
        # The glossary explains the words on the cards of this map, and the two words the map is made of.
        said = {word for unit in data['units'] for word in draw.status_of(unit)}
        self.assertEqual(set(re.findall(r'<dt data-word="([^"]+)"', guide)), said | {'unit', 'step'})
        self.assertNotIn('negation of the root', guide)
        # The panel of a folded step names the kind of the step, so the glossary has that word where no card says it.
        through = self.map([statement('Lib.root', 'unit', mentions=['Lib.Shape']),
                            definition('Lib.Shape', uses=['Lib.base'], kind='inductive'), definition('Lib.base', 'unit')])
        self.assertEqual(through['folded']['Lib.Shape']['kind'], 'inductive')
        self.assertNotIn('inductive type', [word for unit in through['units'] for word in draw.status_of(unit)])
        self.assertIn('<dt data-word="inductive type">', draw.guide_of(through))
        # The page reads the words of a card from the drawing.
        nodes = ElementTree.fromstring(svg).findall(f".//{SVG}g[@class='node']")
        self.assertEqual({node.get('data-node'): node.get('data-status') for node in nodes},
                         {unit['id']: ' · '.join(draw.status_of(unit)) for unit in data['units']})

    def test_cards_do_not_overlap_and_stand_inside_their_groups(self):
        data = self.map(wide_canon())
        cards = {unit['id']: draw.card_of(unit) for unit in data['units']}
        geometry = draw.layered(data, cards)
        boxes = list(geometry['cards'].items())
        for index, (first, a) in enumerate(boxes):
            for second, b in boxes[index + 1:]:
                self.assertFalse(draw.overlap(a, b), (first, second))
        for route in geometry['edges']:  # the words on a line cover no card
            for name, box in boxes:
                self.assertFalse(route['label'] and draw.overlap(route['label'], box), (route['words'], name))
        for unit in data['units']:
            x, y, w, h = geometry['cards'][unit['id']]
            gx, gy, gw, gh = geometry['groups'][unit['group']]
            self.assertTrue(gx < x and gy < y and x + w < gx + gw and y + h < gy + gh, unit['id'])
        frames = list(geometry['groups'].values())
        for index, a in enumerate(frames):
            for b in frames[index + 1:]:
                self.assertFalse(draw.overlap(a, b))
        # An edge runs from the side of its source to the side of its target, and a used unit stands to the left.
        for edge, route in zip(data['edges'], geometry['edges']):
            sx, sy, sw, sh = geometry['cards'][edge['source']]
            tx, ty, tw, th = geometry['cards'][edge['target']]
            self.assertEqual(route['points'][0][0], sx + sw)
            self.assertEqual(route['points'][-1][0], tx)
            self.assertLess(sx, tx)
            self.assertTrue(sy <= route['points'][0][1] <= sy + sh and ty <= route['points'][-1][1] <= ty + th)

    def test_the_lines_keep_clear_of_the_cards_and_of_each_other(self):
        # Checked on the finished geometry, for a map with a hub, for one with three groups and a second proof, and
        # for one whose alternatives close a cycle.
        cycle = [statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit', uses=['Lib.b']),
                 statement('Lib.b', 'unit'), statement('Lib.rootAgain', 'unit', uses=['Lib.root'], proves='Lib.b')]
        for rows in (hub_canon(), wide_canon(), cycle):
            data = self.map(rows)
            geometry = draw.layered(data, {unit['id']: draw.card_of(unit) for unit in data['units']})
            for route in geometry['edges']:  # every line runs at right angles
                for (x1, y1), (x2, y2) in zip(route['points'], route['points'][1:]):
                    self.assertTrue(abs(x1 - x2) < 0.01 or abs(y1 - y2) < 0.01, route['points'])
            for edge, route in zip(data['edges'], geometry['edges']):  # no line passes through a card that is not one of its two ends
                for (x1, y1), (x2, y2) in zip(route['points'], route['points'][1:]):
                    for name, (x, y, w, h) in geometry['cards'].items():
                        inside = min(x1, x2) < x + w - 0.5 and max(x1, x2) > x + 0.5 and min(y1, y2) < y + h - 0.5 and max(y1, y2) > y + 0.5
                        self.assertFalse(inside and name not in (edge['source'], edge['target']), (name, (x1, y1), (x2, y2)))
            lines = lines_of(geometry)
            # Two nets never lie on one stretch, and where they run side by side they keep the distance of two ends on a card.
            for flat in (True, False):
                along = sorted(((a[flat], min(a[not flat], b[not flat]), max(a[not flat], b[not flat]), net)
                                for a, b, net in lines if abs(a[flat] - b[flat]) < 0.01))
                for index, (at, low, high, net) in enumerate(along):
                    for other, start, end, second in along[index + 1:]:
                        if other - at >= draw.PORT_MIN - 0.01:
                            break
                        self.assertFalse(net != second and min(high, end) - max(low, start) > 12, ((at, low, high), (other, start, end)))

    def test_a_net_is_one_line_that_branches_with_a_dot_at_each_branch(self):
        data = self.map(hub_canon())
        geometry = draw.layered(data, {unit['id']: draw.card_of(unit) for unit in data['units']})
        used = [index for index, edge in enumerate(data['edges']) if (edge['source'], edge['kind']) == ('Lib.first', 'direct')]
        self.assertEqual(len(used), 13)  # the twelve statements of the chain and the root
        routes = [geometry['edges'][index] for index in used]
        # The edges that leave one card with one meaning are one net: they leave at one point and run together.
        self.assertEqual(len({route['net'] for route in routes}), 1)
        self.assertEqual(len({route['points'][0] for route in routes}), 1)
        self.assertEqual(len({route['points'][-1] for route in routes}), 13)
        mentions = [geometry['edges'][index]['net'] for index, edge in enumerate(data['edges'])
                    if (edge['source'], edge['kind']) == ('Lib.object', 'mention')]
        self.assertEqual(len(set(mentions)), 1)
        self.assertNotIn(routes[0]['net'], mentions)
        # A far target is reached on a lane under the cards of its group: a level stretch below the frame.
        frames = geometry['groups']
        far = [route for route in routes if len(route['points']) == 6]
        self.assertTrue(far)
        for route in far:
            index = geometry['edges'].index(route)
            x, y, w, h = frames[self.unit(data, data['edges'][index]['target'])['group']]
            (x3, y3), (x4, y4) = route['points'][2:4]
            self.assertEqual(y3, y4)
            self.assertGreater(y3, y + h)
            self.assertFalse(any(top < y3 < top + tall for _, top, _, tall in frames.values()))
        # A dot marks every point where an edge turns off the line of its net, and no other point.
        dots = draw.junctions(geometry['edges'])
        net = {index: route['net'] for index, route in enumerate(geometry['edges'])}
        on = lambda point, points: any(min(a[0], b[0]) - 0.01 <= point[0] <= max(a[0], b[0]) + 0.01
                                       and min(a[1], b[1]) - 0.01 <= point[1] <= max(a[1], b[1]) + 0.01
                                       for a, b in zip(points, points[1:]))
        self.assertGreaterEqual(sum(len(dots[index]) for index in used), 3)
        for index, points in enumerate(dots):
            for point in points:
                self.assertIn(point, geometry['edges'][index]['points'][1:-1])  # a corner of the edge the dot belongs to
                others = [other for other in net if other != index and net[other] == net[index] and on(point, geometry['edges'][other]['points'])]
                self.assertTrue(others, point)
        every = [point for points in dots for point in points]
        self.assertEqual(len(every), len(set(every)))
        # Two edges of a net that only run together have no dot, and neither have two nets that cross.
        apart = [(1, 1), (5, 1), (5, 9), (9, 9)]
        self.assertEqual(draw.junctions([{'points': apart, 'net': 0}, {'points': apart[:3] + [(5, 12), (9, 12)], 'net': 0}]),
                         [[(5, 9)], []])
        self.assertEqual(draw.junctions([{'points': apart, 'net': 0}, {'points': apart, 'net': 0}]), [[], []])
        self.assertEqual(draw.junctions([{'points': apart, 'net': 0}, {'points': [(1, 5), (7, 5), (7, 12)], 'net': 1}]), [[], []])
        self.assertEqual(draw.junctions([{'points': apart, 'net': 0}, {'points': [(1, 1), (5, 1), (5, 5), (9, 5)], 'net': 0}]),
                         [[], [(5, 5)]])
        self.assertEqual(sorted(draw.stretches([apart, [(1, 1), (3, 1)], [(5, 4), (5, 12)]])),
                         [((1, 1), (5, 1)), ((5, 1), (5, 12)), ((5, 9), (9, 9))])
        # Each stretch of the net is drawn once: its runs together are as long as the net, but for the short lead
        # before a turn, and the stretches that several edges share name those edges.
        parts = draw.runs([geometry['edges'][index]['pieces'] for index in used])
        whole = sum(abs(x2 - x1) + abs(y2 - y1) for (x1, y1), (x2, y2)
                    in draw.stretches([geometry['edges'][index]['points'] for index in used]))
        drawn = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for points, _, _ in parts for a, b in zip(points, points[1:]))
        self.assertGreater(drawn, whole - 0.01)
        self.assertLess(drawn, whole + 2 * draw.CORNER * len(parts))
        self.assertEqual({user for _, _, users in parts if len(users) == 1 for user in users}, set(range(len(used))))
        self.assertTrue(any(len(users) == len(used) for _, _, users in parts))  # the stub by which the net leaves its card
        self.assertEqual(draw.runs([[[(0, 0), (40, 0), (40, 10)]], [[(0, 0), (40, 0), (40, -10)]]]),
                         [([(0, 0), (40, 0)], 0.0, [0, 1]), ([(26.0, 0.0), (40, 0), (40, 10)], 26.0, [0]),
                          ([(26.0, 0.0), (40, 0), (40, -10)], 26.0, [1])])
        self.assertEqual(draw.runs([[[(0, 0), (40, 0)], [(40, 0), (90, 0)]], [[(0, 0), (40, 0)], [(40, 0), (60, 0), (60, 9)]]]),
                         [([(0, 0), (40, 0)], 0.0, [0, 1]), ([(40, 0), (60, 0)], 40.0, [0, 1]), ([(60, 0), (90, 0)], 60.0, [0]),
                          ([(46.0, 0.0), (60, 0), (60, 9)], 46.0, [1])])
        tree = ElementTree.fromstring(draw.render(data)[0])
        named = [group.get('data-edges').split() for group in tree.findall(f".//{SVG}g[@class='shared']")]
        mine = {f'e{index}' for index in used}
        self.assertTrue(any(set(names) == mine for names in named))
        self.assertTrue(all(len(names) > 1 and (set(names) <= mine or not set(names) & mine) for names in named))
        # The drawing carries the dots in the group of their edge, so that the page dims them with it.
        drawn = {edge.get('id'): edge.find(f"{SVG}path[@class='dot']") for edge in tree.findall(f".//{SVG}g[@class='edge']")}
        for index, points in enumerate(dots):
            self.assertEqual(drawn[f'e{index}'] is not None, bool(points))
            self.assertEqual(drawn[f'e{index}'].get('d').count('M') if points else 0, len(points))

    def test_a_card_grows_so_that_every_line_arrives_at_a_point_of_its_own(self):
        data = self.map(hub_canon())
        cards = {unit['id']: draw.card_of(unit) for unit in data['units']}
        geometry = draw.layered(data, cards)
        arrive = sorted(route['points'][-1][1] for edge, route in zip(data['edges'], geometry['edges']) if edge['target'] == 'Lib.root')
        self.assertEqual(len(arrive), 14)
        x, y, w, h = geometry['cards']['Lib.root']
        self.assertGreater(h, cards['Lib.root']['height'])  # fourteen lines need more room than the words of the card
        self.assertTrue(y < arrive[0] and arrive[-1] < y + h)
        for first, second in zip(arrive, arrive[1:]):
            self.assertGreaterEqual(second - first, draw.PORT_MIN - 0.01)
        # A card at which few lines arrive keeps the height of its words.
        self.assertEqual(geometry['cards']['Lib.first'][3], cards['Lib.first']['height'])

    def test_a_name_wider_than_its_card_is_broken_into_lines_that_fit(self):
        # A component of a Lean name can be wider than a card, as the names of a library written in the manner of
        # Mathlib are. The card grows by the lines of the name, and none of them stands out of the card.
        long = 'Lib.card_filter_insert_subset_le_card_filter_mem_inter_uniqueSets_of_card_sdiff_le_two'
        plain = 'Lib.' + 'x' * 90  # no underscore to break after, and no short name: its label is as long
        data = self.map([statement('Lib.root', 'unit', uses=[long, plain]), statement(long, 'unit', short='a bound'),
                         statement(plain, 'unit')])
        inner = draw.CARD_WIDTH - draw.TEXT_LEFT - draw.TEXT_RIGHT
        root = draw.card_of(self.unit(data, 'Lib.root'))
        self.assertEqual(root['name'], ['Lib.root'])  # a name that fits stands on one line
        for name in (long, plain):
            card = draw.card_of(self.unit(data, name))
            self.assertEqual(''.join(card['name']), name)
            self.assertGreater(len(card['name']), 2)
            for line in card['name']:
                self.assertLessEqual(draw.text_width(line, draw.NAME_SIZE, mono=True), inner, line)
            self.assertGreater(card['height'], root['height'])
        # The name is broken after an underscore where it has one; a word of a label that is too wide is broken as well.
        self.assertTrue(all(line.endswith('_') for line in draw.card_of(self.unit(data, long))['name'][:-1]))
        label = draw.card_of(self.unit(data, plain))['label']
        self.assertEqual((''.join(label), len(label) > 1), ('x' * 90, True))
        for line in label:
            self.assertLessEqual(draw.text_width(line, draw.LABEL_SIZE), inner, line)

    def test_a_character_the_console_cannot_show_is_printed_as_an_escape(self):
        # A Lean name or a path may hold a character outside the encoding of the console the command prints to.
        shown = io.TextIOWrapper(io.BytesIO(), encoding='ascii', newline='\n')
        depmap.say('Lib.α → out', shown)
        shown.flush()
        self.assertEqual(shown.buffer.getvalue(), b'Lib.\\u03b1 \\u2192 out\n')

    def test_redraw_checks_isolated_cards_before_replacing_any_output(self):
        data = self.map([statement('Lib.root', 'unit'), statement('Lib.stray', 'unit')], everything=True)
        self.assertEqual(data['edges'], [])
        with tempfile.TemporaryDirectory() as folder:
            depmap.write(data, folder)
            path = Path(folder) / 'dependency_map.json'
            before = {file: file.read_bytes() for file in Path(folder).iterdir()}
            for edit in ({'units': data['units'][:1]}, {'root': 'Lib.absent'}, {'root': 'Lib.stray'},
                         {'units': [{**unit, 'root': True} for unit in data['units']]},
                         {'counts': {**data['counts'], 'units': 3}},
                         {'groups': [{**data['groups'][0], 'units': ['Lib.root']}]}):
                with self.subTest(edit=edit):
                    write_json(path, {**data, **edit})
                    with contextlib.redirect_stderr(io.StringIO()) as errors:
                        self.assertEqual(depmap.main([str(path), '--out', folder]), 2)
                    self.assertIn('inconsistent map entries', errors.getvalue())
                    for file, content in before.items():
                        if file != path:
                            self.assertEqual(file.read_bytes(), content)

    def test_redraw_rejects_unknown_link_and_card_styles_before_writing(self):
        data = self.map([statement('Lib.root', 'unit', uses=['Lib.a']), statement('Lib.a', 'unit')])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'map.json'
            out = Path(folder) / 'redrawn'
            for group, key, message in (('edges', 'kind', 'invalid link kind'),
                                        ('units', 'role', 'invalid card role'),
                                        ('units', 'status', 'invalid card status')):
                with self.subTest(key=key):
                    first, *rest = data[group]
                    write_json(path, {**data, group: [{**first, key: 'unknown'}, *rest]})
                    with contextlib.redirect_stderr(io.StringIO()) as errors:
                        self.assertEqual(depmap.main([str(path), '--out', str(out)]), 2)
                    self.assertIn(message, errors.getvalue())
                    self.assertFalse(out.exists())

    def test_redraw_checks_steps_even_on_direct_links(self):
        for field in ('uses', 'mentions'):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as folder:
                data = self.map([statement('Lib.root', 'unit', **{field: ['Lib.a', 'Lib.s']}),
                                 statement('Lib.s', uses=['Lib.a']), statement('Lib.a', 'unit')])
                self.assertEqual(self.edge(data, 'Lib.a', 'Lib.root')['via'], [])
                path = Path(folder) / 'map.json'
                out = Path(folder) / 'redrawn'
                for folded in ({}, {**data['folded'], 'Lib.extra': data['folded']['Lib.s']}):
                    write_json(path, {**data, 'folded': folded})
                    with contextlib.redirect_stderr(io.StringIO()) as errors:
                        self.assertEqual(depmap.main([str(path), '--out', str(out)]), 2)
                    self.assertIn('inconsistent intermediate steps', errors.getvalue())
                    self.assertFalse(out.exists())

    def test_the_drawing_is_redone_from_the_data_without_the_instance(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        instance = write_canon(Path(temp.name) / 'instance', wide_canon())
        first, second = Path(temp.name) / 'first', Path(temp.name) / 'second'
        held = lambda: {path.relative_to(instance).as_posix(): path.read_bytes() for path in instance.rglob('*') if path.is_file()}
        before = held()
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            self.assertEqual(depmap.main([str(instance), '--out', str(first)]), 0)
            self.assertEqual(depmap.main([str(first / 'dependency_map.json'), '--out', str(second)]), 0)
        self.assertIn('9 units, 15 edges, 3 groups; 1 folded element on edges; scope: ', shown.getvalue())
        self.assertEqual(held(), before)  # the command reads the instance and writes nothing into it
        for name in ('dependency_map.json', 'dependency_map.svg', 'dependency_map.html'):
            self.assertEqual((first / name).read_bytes(), (second / name).read_bytes(), name)
        # A JSON file that holds no map, such as a list, is refused in the same way as a path that is neither.
        other = Path(temp.name) / 'other.json'
        other.write_text('[]', encoding='utf-8')
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(depmap.main([str(first / 'dependency_map.json'), '--out', str(second), '--all']), 2)
            self.assertEqual(depmap.main([str(Path(temp.name) / 'nothing'), '--out', str(second)]), 2)
            self.assertEqual(depmap.main([str(other), '--out', str(second)]), 2)
        self.assertIn('--all needs the instance', errors.getvalue())
        self.assertIn('is not a dependency map written by this command', errors.getvalue())
        self.assertIn('is neither an instance folder nor a dependency_map.json', errors.getvalue())
        # A map from which a unit was taken out by hand, while a line still names it, is refused with the same code
        # and by the name of that unit, and no folder is made for it.
        cut = read_json(first / 'dependency_map.json')
        cut['units'] = [unit for unit in cut['units'] if unit['id'] != 'Lib.sign']
        write_json(Path(temp.name) / 'cut.json', cut)
        third = Path(temp.name) / 'third'
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(depmap.main([str(Path(temp.name) / 'cut.json'), '--out', str(third)]), 2)
        self.assertIn('Lib.sign, which is not among its units', errors.getvalue())
        self.assertFalse(third.exists())
        # An error that the operating system reports ends the command with the same code: here the output folder is a file.
        blocked = Path(temp.name) / 'blocked'
        blocked.write_bytes(b'')
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(depmap.main([str(first / 'dependency_map.json'), '--out', str(blocked)]), 2)
        self.assertRegex(errors.getvalue(), r'^depmap: .*blocked')
        self.assertTrue(blocked.is_file())

    def test_a_process_holds_the_drawing_code_and_the_page_from_the_import(self):
        # A command can draw the map hours after it began, as the finalize pipeline does, and the files of the skill
        # can change under it. So a fresh process that has imported depmap.py already holds the drawing code, and the
        # page is made from viewer.html as it was read then: a drawing does not read the file again.
        probe = 'import sys; sys.path.insert(0, sys.argv[1]); import depmap; print("depmap_draw" in sys.modules)'
        result = subprocess.run([sys.executable, '-B', '-c', probe, str(Path(__file__).resolve().parents[1])],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'True'), result.stderr)
        data = self.map([statement('Lib.root', 'unit')])
        with patch.object(Path, 'read_text', side_effect=OSError('viewer.html is read when the drawing code is loaded')):
            page = draw.render(data)[1]
        self.assertIn('<title>Dependency map of Lib.root</title>', page)

    def test_the_drawing_names_the_revision_that_the_views_of_the_research_print(self):
        # The data holds two numbers: `sequence`, the number of the latest publication, which the frontier, `index`
        # and `log` print as the revision, and `revision`, that of the structural index, which stays as it was when a
        # publication changes no Lean source. Such a publication, as a comprehensive review, can change the standings
        # on the cards, so the drawing names the state it shows by the first number.
        data = {**self.map([statement('Lib.root', 'unit')]), 'revision': 3, 'sequence': 5}
        texts = [''.join(element.itertext()) for element in ElementTree.fromstring(draw.render(data)[0]).iter(f'{SVG}text')]
        self.assertTrue(any(line.endswith(' · library Lib, revision 5') for line in texts), texts)

    def test_an_instance_of_another_schema_is_refused(self):
        # The folder has an instance.json of another schema than the one `init` writes. The command names the
        # reason and ends with the code of an input it cannot read, as the commands of the runner refuse it.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        instance, out = Path(temp.name) / 'instance', Path(temp.name) / 'out'
        instance.mkdir()
        write_json(instance / 'instance.json', {'schema': 1})
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(depmap.main([str(instance), '--out', str(out)]), 2)
        self.assertRegex(errors.getvalue(), r'^depmap: .*instance schema 3')
        self.assertFalse(out.exists())


def playwright():
    """Playwright, where it is installed. The page is opened in a browser only there; the skill does not need it."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@unittest.skipUnless(playwright(), 'Playwright is not installed; the page is opened in a browser only where it is')
class Page(MapCase):
    """What a reader does on the page, in a browser: find a unit, select it, leave the selection, come back to it."""

    def test_the_page_finds_selects_follows_and_restores(self):
        data = self.map(wide_canon())
        # Keep the original TeX when a column specification would lose the equality between cells.
        self.unit(data, 'Lib.count')['description'] = (
            r'The sum $\sum_{i=1}^{n} a_i \le \frac12\binom{n}{2}$, the array $\begin{array}{ll} p & q \end{array}$, '
            r'$\notacommand x$ and $\begin{array}{r@{=}l}a&b\end{array}$.')
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.unit(data, 'Lib.diag')['description'] = 'Unimodal. Square $𝑥^2$.'
        depmap.write(data, temp.name)
        address = (Path(temp.name) / 'dependency_map.html').resolve().as_uri()
        seen = '''() => ({hash: location.hash, focus: document.body.classList.contains('focus'),
                         pick: (document.querySelector('g.node.pick') || {dataset: {}}).dataset.node || null,
                         kept: [...document.querySelectorAll('g.node.hi')].map(g => g.dataset.node).sort(),
                         lines: document.querySelectorAll('g.edge.hi').length,
                         head: (document.querySelector('#content h1, #content h2') || {}).textContent,
                         width: Number(document.querySelector('#stage svg').getAttribute('viewBox').split(' ')[2])})'''
        with playwright()() as driver:
            browser = None
            for options in ({'channel': 'chrome'}, {'channel': 'msedge'}, {}):
                try:
                    browser = driver.chromium.launch(args=['--disable-background-networking',
                                                           '--host-resolver-rules=MAP * ~NOTFOUND'], **options)
                    break
                except Exception:
                    continue
            if browser is None:
                self.skipTest('no browser that Playwright can start')
            try:
                page = browser.new_page(viewport={'width': 1200, 'height': 800}, offline=True)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(address)
                first = page.evaluate(seen)
                self.assertEqual((first['hash'], first['focus'], first['head']), ('', False, data['title']))
                # The page resizes nothing in the drawing: a card holds the words the drawing gave it, at every zoom.
                words = '() => [...document.querySelectorAll("g.node text")].map(t => [t.textContent, t.getAttribute("font-size")])'
                given = page.evaluate(words)
                page.mouse.move(400, 400)
                for _ in range(6):
                    page.mouse.wheel(0, 100)
                self.assertEqual(page.evaluate(words), given)
                page.keyboard.press('0')
                # A formula is typeset by the browser, and the cells of an array hold what stands between its column
                # specification and its end; one with a command the page does not know is shown as written.
                page.goto(address + '#node=Lib.diag')
                page.reload()
                self.assertEqual(page.text_content('#content math msup > :first-child'), '𝑥')
                page.goto(address + '#node=Lib.count')
                page.reload()
                self.assertEqual(page.evaluate('''() => [document.querySelectorAll('#content math').length,
                    document.querySelectorAll('#content math mfrac').length,
                    [...document.querySelectorAll('#content math mtd')].map(cell => cell.textContent),
                    [...document.querySelectorAll('#content span.tex')].map(s => s.textContent)]'''),
                                 [2, 2, ['p', 'q'], [r'\notacommand x', r'\begin{array}{r@{=}l}a&b\end{array}']])
                page.goto(address)
                page.reload()
                page.fill('#query', 'diag square')
                self.assertEqual(page.locator('#results a').first.get_attribute('href'), '#node=Lib.diag')
                # A name typed in the search is found, among the units and among the folded steps.
                page.fill('#query', 'unimodal')
                self.assertEqual(page.locator('#results a').first.get_attribute('href'), '#node=Lib.root')
                self.assertEqual(page.locator('#results a').count(), 1)
                page.fill('#query', 'glue')
                self.assertEqual(page.locator('#results a').first.get_attribute('href'), '#step=Lib.glue')
                page.fill('#query', 'unimodal')
                page.press('#query', 'Enter')
                root = page.evaluate(seen)
                self.assertEqual((root['hash'], root['focus'], root['pick'], root['head']),
                                 ('#node=Lib.root', True, 'Lib.root', 'every row is unimodal'))
                # Everything the root rests on is kept; its second proof enters through the heavy line.
                self.assertEqual(root['kept'], sorted(unit['id'] for unit in data['units']))
                # The page announces the selection with the number of the other units that are kept.
                self.assertEqual(page.text_content('#live'),
                                 f"every row is unimodal selected; {len(data['units']) - 1} other units are highlighted.")
                # The panel names the two extents of the highlight and the way out.
                page.locator('#content .extent button').nth(1).click()
                near = page.evaluate(seen)
                self.assertEqual(near['hash'], '#node=Lib.root&mode=direct')
                self.assertEqual(near['kept'], sorted({'Lib.root'} | {edge['source'] for edge in data['edges'] if edge['target'] == 'Lib.root'}))
                # The dot of a branch is dimmed with the line it belongs to.
                dots = page.evaluate("""() => [...document.querySelectorAll('g.edge path.dot')].map(dot =>
                    [dot.parentNode.classList.contains('hi'), getComputedStyle(dot).fillOpacity])""")
                self.assertTrue(dots)
                self.assertEqual({(kept, opacity) for kept, opacity in dots} - {(True, '1'), (False, '0.13')}, set())
                # A stretch that several edges share is lit when one of them is, and dimmed otherwise.
                shared = page.evaluate("""() => [...document.querySelectorAll('g.shared')].map(g =>
                    [g.classList.contains('hi'), g.dataset.edges.split(' ').some(id => document.getElementById(id).classList.contains('hi')),
                     getComputedStyle(g).strokeOpacity])""")
                self.assertTrue(shared)
                self.assertEqual({(lit, wanted, opacity) for lit, wanted, opacity in shared} - {(True, True, '1'), (False, False, '0.13')}, set())
                # A selection keeps a line as it is drawn and dims the others. So a line that leaves a definition is
                # lighter than the others when it is kept, and dimmed like the others when it is not.
                lines = page.evaluate("""() => [...document.querySelectorAll('g.edge')].map(g =>
                    [g.dataset.source, g.classList.contains('hi'), g.getAttribute('stroke'), getComputedStyle(g).stroke,
                     getComputedStyle(g).strokeOpacity])""")
                shown = lambda colour: 'rgb(%d, %d, %d)' % tuple(int(colour[at:at + 2], 16) for at in (1, 3, 5))
                self.assertEqual({(kept, opacity) for source, kept, _, _, opacity in lines if source == 'Lib.object'},
                                 {(True, '1'), (False, '0.13')})
                for source, kept, drawn, stroke, opacity in lines:
                    self.assertEqual((stroke, opacity), (shown(drawn), '1' if kept else '0.13'), source)
                    if source == 'Lib.object':
                        self.assertIn(drawn, {draw.lighter(colour) for colour in draw.PALETTE})
                # A unit in the list is a link, and following it selects that unit.
                page.locator('#part-above + ul a', has_text='column').first.click()
                self.assertEqual(page.evaluate(seen)['hash'], '#node=Lib.column')
                page.go_back()
                self.assertEqual(page.evaluate(seen)['hash'], '#node=Lib.root&mode=direct')
                page.locator('#content .bar button').first.click()
                out = page.evaluate(seen)
                self.assertEqual((out['hash'], out['focus'], out['pick'], out['head']), ('', False, None, data['title']))
                page.go_back()
                self.assertEqual(page.evaluate(seen)['pick'], 'Lib.root')
                page.keyboard.press('Escape')
                self.assertFalse(page.evaluate(seen)['focus'])
                # A folded step has no card: its address keeps the lines it is folded into.
                page.goto(address + '#step=Lib.glue')
                page.reload()
                step = page.evaluate(seen)
                through = [edge for edge in data['edges']
                           if any('Lib.glue' in (side or {}).get('via', ()) for side in (edge, edge['proof'], edge['statement']))]
                self.assertEqual((step['head'], step['lines'], step['pick']), ('glue', len(through), None))
                self.assertEqual(step['kept'], sorted({end for edge in through for end in (edge['source'], edge['target'])}))
                # The step is folded into one line, and the page announces it in the singular.
                self.assertEqual((len(through), page.text_content('#live')), (1, 'glue, a step folded into 1 line.'))
                # A name that is not on the map is said to be missing, and nothing is selected. That holds as well
                # for a name that every object of the page's script answers to.
                for missing in ('Lib.nothing', 'constructor'):
                    page.goto(address + '#node=' + missing)
                    page.reload()
                    self.assertFalse(page.evaluate(seen)['focus'])
                    self.assertIn('no card or intermediate step named ' + missing, page.inner_text('#content'))
                # A unit may itself carry a name that every object of the page's script answers to. Its card is a card
                # like any other: with the root selected, what the root rests on is followed through that unit.
                for name in ('constructor', '__proto__'):
                    with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                        depmap.write(self.map([statement('Lib.root', 'unit', uses=[name]),
                                               statement(name, 'unit', uses=['Lib.a']), statement('Lib.a', 'unit')]),
                                     folder)
                        page.goto((Path(folder) / 'dependency_map.html').resolve().as_uri() + '#node=Lib.root')
                        page.reload()
                        self.assertEqual(page.evaluate(seen)['kept'], sorted(['Lib.a', 'Lib.root', name]))
                        self.assertEqual(page.get_attribute(f'g.node[data-node="{name}"]', 'tabindex'), '0')
                        page.locator('#content .extent button').nth(1).click()
                        self.assertEqual(page.evaluate(seen)['kept'], sorted(['Lib.root', name]))
                # The panel tells each relation of a line whole. Here the definition is mentioned in the root's
                # statement itself and through a folded definition, and the lemma is named in the root's proof and
                # mentioned in its statement: the panel of the root names the folded step, and says both of the lemma.
                both = tempfile.TemporaryDirectory()
                self.addCleanup(both.cleanup)
                depmap.write(self.map([statement('Lib.root', 'unit', uses=['Lib.a'], mentions=['Lib.object', 'Lib.derived', 'Lib.a']),
                                       statement('Lib.a', 'unit'), definition('Lib.derived', uses=['Lib.object']),
                                       definition('Lib.object', 'unit')]), both.name)
                page.goto((Path(both.name) / 'dependency_map.html').resolve().as_uri() + '#node=Lib.root')
                page.reload()
                told = page.inner_text('#part-above + ul')
                self.assertIn('mentioned in this statement directly and via derived', told)
                self.assertIn('used in this proof · mentioned in this statement', told)
                # On the map of a refuted root each end of the refutation line says what the other end is to it.
                against = self.map([statement('Lib.root', 'unit', proof=None), statement('Lib.notRoot', 'unit', refutes='Lib.root')])
                other = tempfile.TemporaryDirectory()
                self.addCleanup(other.cleanup)
                depmap.write(against, other.name)
                refuted = (Path(other.name) / 'dependency_map.html').resolve().as_uri()
                page.goto(refuted + '#node=Lib.notRoot')
                page.reload()
                self.assertIn('the root, whose negation this card states', page.inner_text('#part-below + ul'))
                # One other unit is kept, and the drawing of two cards is named with the number of its units.
                self.assertEqual(page.text_content('#live'), 'notRoot selected; 1 other unit is highlighted.')
                self.assertIn(': 2 units. ', page.get_attribute('#stage svg', 'aria-label'))
                page.goto(refuted + '#node=Lib.root')
                page.reload()
                self.assertIn(draw.LEGEND['refutation'], page.inner_text('#part-above + ul'))
                # A search that finds nothing says what this map holds: what is reached from its root and from the refutation.
                page.fill('#query', 'nowhere')
                self.assertIn('This map shows the units reached from the root and from its refutation and the steps folded',
                              page.inner_text('#results'))
                for positive, negative, expected in (
                        ('accepted', 'accepted', 'excludes both sides as premises for settlement'),
                        ('held', 'held', 'Neither side is settled.'),
                        ('held', 'accepted', 'Only the negation is settled.'),
                        ('accepted', 'held', 'Only this statement is settled.')):
                    with self.subTest(positive=positive, negative=negative), tempfile.TemporaryDirectory() as folder:
                        conflict = self.map([statement('Lib.root', 'unit', standing=positive),
                                             statement('Lib.opposite', 'unit', standing=negative, refutes='Lib.root')])
                        depmap.write(conflict, folder)
                        page.goto((Path(folder) / 'dependency_map.html').resolve().as_uri() + '#node=Lib.root')
                        self.assertIn(expected, page.inner_text('#content'))
                for judgment, expected in (('not_confirmed', 'found a gap or an error in this proof'),
                                           ('undetermined', 'left the correctness of this proof undecided'),
                                           (None, 'Read the record and any review')):
                    with self.subTest(judgment=judgment), tempfile.TemporaryDirectory() as folder:
                        judged = self.map([statement('Lib.root', 'unit', standing='not_confirmed'),
                                           statement('Lib.again', proves='Lib.root')])
                        root_card = self.unit(judged, 'Lib.root')
                        if judgment is None:
                            root_card.pop('proof_judgment')
                        else:
                            root_card['proof_judgment'] = judgment
                        depmap.write(judged, folder)
                        page.goto((Path(folder) / 'dependency_map.html').resolve().as_uri() + '#node=Lib.root')
                        self.assertIn(expected, page.inner_text('#content'))
                # A settled statement and an independently formal alternative need separate evidence.
                mixed = self.map([statement('Lib.root', 'unit'),
                                  statement('Lib.rootInLean', proves='Lib.root', proof='formal',
                                            standing='held', module='Lib.Later')])
                for legacy in (False, True):
                    if legacy:
                        for unit in mixed['units']:
                            unit.pop('proof_formal')
                            unit.pop('proof_settled')
                    folder = tempfile.TemporaryDirectory()
                    self.addCleanup(folder.cleanup)
                    depmap.write(mixed, folder.name)
                    location = (Path(folder.name) / 'dependency_map.html').resolve().as_uri()
                    page.goto(location + '#node=Lib.root')
                    text = page.inner_text('#content')
                    self.assertIn('Proof in this declaration — accepted.', text)
                    self.assertEqual('All premises are settled.' in text, not legacy)
                    self.assertEqual('This declaration lacks a complete Lean proof' in text, not legacy)
                    self.assertNotIn('The Lean proof is complete and uses only allowed axioms.', text)
                    page.goto(location + '#node=Lib.rootInLean')
                    page.reload()
                    text = page.inner_text('#content')
                    self.assertIn('Proof in this declaration — correct, awaiting improvement.', text)
                    self.assertEqual('The Lean proof is complete and uses only allowed axioms.' in text, not legacy)
                    self.assertNotIn('All premises are settled.', text)
                # The drawing of a map that has one card is named with one unit.
                alone = tempfile.TemporaryDirectory()
                self.addCleanup(alone.cleanup)
                depmap.write(self.map([statement('Lib.root', 'unit', proof=None)]), alone.name)
                page.goto((Path(alone.name) / 'dependency_map.html').resolve().as_uri())
                self.assertIn(': 1 unit. ', page.get_attribute('#stage svg', 'aria-label'))
                # A Lean name can be wider than the panel. In the list of what a search finds it is broken, as it is
                # under the heading of a selected unit, so the panel need not be moved sideways to read it.
                lengthy = 'Lib.' + 'card_filter_insert_subset_le_' * 4 + 'card'
                named = tempfile.TemporaryDirectory()
                self.addCleanup(named.cleanup)
                depmap.write(self.map([statement('Lib.root', 'unit', uses=[lengthy]), statement(lengthy, 'unit', short='a bound')]),
                             named.name)
                page.goto((Path(named.name) / 'dependency_map.html').resolve().as_uri())
                page.fill('#query', 'bound')
                self.assertEqual(page.locator('#results a').first.get_attribute('href'), '#node=' + lengthy)
                self.assertTrue(page.evaluate('''() => { const found = document.querySelector('#results a');
                    return found.querySelector('code').getBoundingClientRect().right <= found.getBoundingClientRect().right; }'''))
                # A search lists everything it finds, however many units that is: here every unit of a map of fifteen.
                many = tempfile.TemporaryDirectory()
                self.addCleanup(many.cleanup)
                depmap.write(self.map(hub_canon()), many.name)
                page.goto((Path(many.name) / 'dependency_map.html').resolve().as_uri())
                page.fill('#query', 'lib.')
                self.assertEqual(page.locator('#results a').count(), 15)
                # A card is reached and selected from the keyboard.
                page.goto(address)
                page.reload()
                page.evaluate('name => [...document.querySelectorAll("g.node")].find(g => g.dataset.node === name).focus()', 'Lib.count')
                page.keyboard.press('Enter')
                self.assertEqual(page.evaluate(seen)['pick'], 'Lib.count')
                page.keyboard.press('Escape')
                # A trackpad sends many small wheel events for one movement; they do not run the zoom to its end.
                page.keyboard.press('0')
                whole = page.evaluate(seen)['width']
                page.mouse.move(400, 400)
                for _ in range(30):
                    page.mouse.wheel(0, -4)
                self.assertGreater(page.evaluate(seen)['width'], whole / 2)
                page.keyboard.press('0')
                self.assertEqual(page.evaluate(seen)['width'], whole)
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
