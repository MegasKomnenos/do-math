"""Tests of the canon: its names and files, the application of a candidate, the structural index,
the machine checks, the written part of a publication, and the commands that prepare and verify a change.

The expectations follow docs/do-math/lean-canon-design.md and the guides under reference/, not
the present behaviour of the code. Pure functions are tested on hand-written inputs in a temporary
folder. What needs a compiled canon runs on the shared small instance, through a real broker with the
stand-in compiler of tests/canon_lean.py.
"""
from contextlib import contextmanager
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_tool
import lean_broker
from canon import (Canon, CanonError, add_imports, apply_lean, apply_rearrangement, apply_written,
                   beyond_allowed, bibliography_entry, bibliography_lock, build_outcome, candidate_records,
                   check_applied, confirmed_pairs, copy_canon, copy_tree, entry_hash,
                   name_forms, retired_text, standing_pairs, statement_relations, token_difference,
                   declaration_text, drop_modules, empty_index, extraction_source, header_scan, history_entry,
                   library_modules, load_change, merge_bibliography, module_file, name_parts, name_path,
                   parse_approach, parse_record, parse_rows, path_name, path_part, read_approaches,
                   read_record, record_file, remove_derived, replace_bibliography_entry, replace_span,
                   required_pairs, sha256_text, split_review, statement_differences, supporting_files, sync_tree,
                   tree_hash, update_index, with_importers, with_review)
from check import Invalid, check_session, prepared_candidate
from lean_broker import Paths, job_record
from runtime_support import process_identity, read_json, remove_file, remove_tree, write_json
from support import PASS, InstanceCase, module_text, record_text, theorem


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')
    return path


def span_of(text, snippet):
    """The span [first line, column, last line, column] of the one occurrence of a snippet, lines from 1."""
    assert text.count(snippet) == 1, snippet
    start = text.index(snippet)

    def position(offset):
        before = text[:offset]
        return [before.count('\n') + 1, offset - (before.rfind('\n') + 1)]

    return position(start) + position(start + len(snippet))


def apply_diff(lines, diff):
    """The lines that a unified diff, as difflib writes it without line ends, makes of the given lines."""
    result, position = [], 0
    rows = diff.split('\n')
    number = 0
    while number < len(rows):
        hunk = re.match(r'@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@', rows[number])
        number += 1
        if not hunk:
            continue
        count = 1 if hunk[2] is None else int(hunk[2])
        begin = int(hunk[1]) - 1 if count else int(hunk[1])
        result += lines[position:begin]
        position = begin
        while number < len(rows) and not rows[number].startswith('@@'):
            row = rows[number]
            number += 1
            if row.startswith('+'):
                result.append(row[1:])
            elif row.startswith('-'):
                assert lines[position] == row[1:], row
                position += 1
            else:
                assert lines[position] == row[1:], row
                result.append(lines[position])
                position += 1
    return result + lines[position:]


def history_diff(text):
    return text.split('```diff\n', 1)[1].rsplit('\n```', 1)[0]


class TempCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def moves(self, work):
        """The files that `work` moved into place, each with the sizes of the files sent to the disk before its move.

        What reaches the disk is seen at the system call that sends it there, and a move at the call that makes it."""
        flushed, moved = [], []
        fsync, replace = os.fsync, os.replace

        def flush(descriptor):
            flushed.append(os.fstat(descriptor).st_size)
            return fsync(descriptor)

        def move(temporary, destination):
            moved.append((Path(destination).name, list(flushed)))
            return replace(temporary, destination)

        with patch.object(os, 'fsync', side_effect=flush), patch.object(os, 'replace', side_effect=move):
            work()
        return moved


# --------------------------------------------------------------------------------------- names and paths

class NameTests(TempCase):
    def test_name_parts_splits_a_name_at_its_dots(self):
        self.assertEqual(name_parts('Small.Sub.oddSum_succ'), ['Small', 'Sub', 'oddSum_succ'])
        self.assertEqual(name_parts('root'), ['root'])

    def test_name_parts_keeps_the_dots_of_a_component_between_guillemets(self):
        self.assertEqual(name_parts('Small.«b.c».d'), ['Small', 'b.c', 'd'])
        self.assertEqual(name_parts('«a.b.c»'), ['a.b.c'])

    def test_name_parts_refuses_an_empty_component(self):
        for name in ('', '.root', 'Small.', 'Small..root', 'Small.«».root'):
            with self.subTest(name=name), self.assertRaisesRegex(CanonError, 'not a declaration name'):
                name_parts(name)

    def test_an_ordinary_component_is_its_own_file_name(self):
        for part in ('root', 'oddSum_succ', "x'", 'ℕ_sum', 'Auxiliary', 'console', 'COM10', 'b.c'):
            with self.subTest(part=part):
                self.assertEqual(path_part(part), part)

    def test_a_reserved_windows_device_name_gets_a_trailing_percent(self):
        for part in ('Aux', 'con', 'COM1', 'LPT9', 'aux', 'CON', 'nul', 'Prn', 'com5', 'Lpt1'):
            with self.subTest(part=part):
                self.assertEqual(path_part(part), part + '%')

    def test_forbidden_characters_and_the_percent_sign_become_codes(self):
        expected = {'<': '%3C', '>': '%3E', ':': '%3A', '"': '%22', '/': '%2F', '\\': '%5C', '|': '%7C',
                    '?': '%3F', '*': '%2A', '%': '%25', '\t': '%09', '\x1f': '%1F'}
        for char, code in expected.items():
            with self.subTest(char=char):
                self.assertEqual(path_part('a' + char + 'b'), 'a' + code + 'b')
        self.assertEqual(path_part('a:b%c'), 'a%3Ab%25c')

    def test_a_component_ending_in_a_dot_or_a_space_gets_a_trailing_percent(self):
        self.assertEqual(path_part('v1.'), 'v1.%')
        self.assertEqual(path_part('name '), 'name %')

    def test_name_path_follows_the_name(self):
        self.assertEqual(name_path('Parking.Columns.dq_col'), 'Parking/Columns/dq_col')
        self.assertEqual(name_path('Small.Aux'), 'Small/Aux%')
        self.assertEqual(name_path('COM1.lpt9'), 'COM1%/lpt9%')
        self.assertEqual(name_path('Small.«b.c».d'), 'Small/b.c/d')
        self.assertEqual(name_path('Small.«a/b»'), 'Small/a%2Fb')

    def test_path_name_reads_the_name_back_from_a_path(self):
        self.assertEqual(path_name('Parking/Columns/dq_col'), 'Parking.Columns.dq_col')
        self.assertEqual(path_name('Small/Aux%'), 'Small.Aux')
        self.assertEqual(path_name('COM1%/lpt9%'), 'COM1.lpt9')
        self.assertEqual(path_name('Small/b.c/d'), 'Small.«b.c».d')

    def test_round_trip_of_ordinary_and_encoded_names(self):
        names = ('Small.root', 'Small.Sub.oddSum_succ', "Small.x'", 'Small.ℕ_sum', 'root',
                 'Small.Aux', 'Small.con', 'COM1.LPT9', 'Small.aux.nul',
                 'Small.«b.c».d', 'Small.«v1.»', 'Small.«a:b.c»', 'Small.«50%.x»')
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(path_name(name_path(name)), name)

    def test_round_trip_of_a_quoted_component_that_has_no_dot(self):
        # Lean prints such a component between guillemets, and the name read back from a record path is
        # used as a declaration name: in the pairs an extraction is asked for, and as a key of the index.
        for name in ('Small.«a:b»', 'Small.«50%»', 'Small.«a b»', 'Small.«name »', 'Small.«a/b».c',
                     'Small.«ℓ²».bound', 'Small.«Σ»', 'Small.ℓ₂', 'Small.«수학».x'):
            with self.subTest(name=name):
                self.assertEqual(path_name(name_path(name)), name)

    def test_different_names_have_different_paths(self):
        groups = (('Small.Aux', 'Small.«Aux%»'), ('Small.a.b', 'Small.«a.b»'), ('Small.«a:b»', 'Small.«a%3Ab»'),
                  ('Small.«v.»', 'Small.«v.%»'))
        for names in groups:
            with self.subTest(names=names):
                self.assertEqual(len({name_path(name) for name in names}), len(names))

    def test_record_file(self):
        canon = Canon(self.root)
        self.assertEqual(record_file(canon, 'Small.root'), canon.records / 'Small' / 'root.md')
        self.assertEqual(record_file(canon, 'Small.Aux'), canon.records / 'Small' / 'Aux%.md')
        self.assertEqual(record_file(canon, 'Small.«b.c»'), canon.records / 'Small' / 'b.c.md')

    def test_an_encoded_record_file_can_be_written_and_read(self):
        canon = Canon(self.root)
        for name in ('Small.aux', 'Small.CON', 'Small.«a:b»', 'Small.«what?»', 'Small.«v1.»'):
            with self.subTest(name=name):
                path = write(record_file(canon, name), name)
                self.assertEqual(path.read_text(encoding='utf-8'), name)
                self.assertIn(path.name, os.listdir(path.parent))

    def test_names_that_differ_only_in_case_are_found_as_one_record_file(self):
        # Lean names are case-sensitive and each element has one record (design 4.4); the instance's
        # file system on Windows is not case-sensitive. The runtime keeps the readable paths and
        # refuses a candidate that adds such a name (check_applied reports the group).
        from canon import case_collisions
        self.assertEqual(case_collisions(['Small.Col', 'Small.col', 'Small.other', 'Small.Sub.x', 'Small.sub.X']),
                         [('Small.Col', 'Small.col'), ('Small.Sub.x', 'Small.sub.X')])
        self.assertEqual(case_collisions(['Small.a', 'Small.b']), [])


# --------------------------------------------------------------------------------------- written files

RECORD = '''---
short: odd numbers sum to a square
weight: unit
---
## Description

The sum of the first n odd numbers equals n times n.

## Statement

For every natural number n, the sum is n squared.

## Proof

By induction on n.
'''

APPROACH = '''---
title: Induction on the number of terms
sessions: s1, s2
---
## Idea

Compare the sum for n + 1 with the sum for n.

## Established

Small.oddSum_succ

## Where it stops

The arithmetic identity has not been checked.
'''


class RecordFormatTests(unittest.TestCase):
    def test_a_record_is_parsed_into_header_and_sections(self):
        record = parse_record(RECORD)
        self.assertEqual(record['meta'], {'short': 'odd numbers sum to a square', 'weight': 'unit'})
        self.assertEqual(record['sections'], {
            'Description': 'The sum of the first n odd numbers equals n times n.',
            'Statement': 'For every natural number n, the sum is n squared.',
            'Proof': 'By induction on n.'})

    def test_every_header_key_and_section_in_any_order(self):
        text = ('---\nweight: step\nsource: knuth1997\nproves: Small.root\nshort: another proof\n\n---\n'
                '## Literature\n\nKnuth, section 1.2.\n\n## Proof\n\nDirect.\n\n## Explanation\n\nWhy.\n\n'
                '## Statement\n\nWords.\n\n## Description\n\nWhat it is.\n')
        record = parse_record(text)
        self.assertEqual(record['meta'], {'weight': 'step', 'source': 'knuth1997', 'proves': 'Small.root',
                                          'short': 'another proof'})
        self.assertEqual(set(record['sections']), {'Description', 'Statement', 'Explanation', 'Proof', 'Literature'})
        self.assertEqual(parse_record(text.replace('proves:', 'refutes:'))['meta']['refutes'], 'Small.root')

    def test_windows_line_ends_are_read_as_line_ends(self):
        self.assertEqual(parse_record(RECORD.replace('\n', '\r\n')), parse_record(RECORD))

    def test_deeper_headings_and_headings_in_a_code_block_are_free(self):
        text = RECORD + ('\n### The base case\n\nThe empty sum.\n\n#### A remark\n\n```text\n## Not a section\n'
                         '## Proof\n```\n\n   ```lean\n## Statement\n   ```\n')
        proof = parse_record(text)['sections']['Proof']
        for line in ('### The base case', '#### A remark', '## Not a section', '## Proof', '## Statement'):
            self.assertIn(line, proof.split('\n'))

    def test_each_refusal(self):
        cases = {
            'no opening line': (RECORD[4:], 'begins with a line "---"'),
            'unknown header key': (RECORD.replace('weight: unit', 'weight: unit\nauthor: s1'), 'unknown header line.*author'),
            'header line without a colon': (RECORD.replace('weight: unit', 'weight: unit\nunit of the proof'),
                                            'unknown header line'),
            'repeated header key': (RECORD.replace('weight: unit', 'weight: unit\nweight: step'), 'weight appears twice'),
            'unclosed header': ('---\nshort: odd numbers sum to a square\nweight: unit\n', 'header is not closed'),
            'unknown section': (RECORD + '\n## Remarks\n\nA remark.\n', 'unknown section "## Remarks"'),
            'repeated section': (RECORD + '\n## Proof\n\nOnce more.\n', '"## Proof" appears twice'),
            'text before the first section': (RECORD.replace('---\n## Description', '---\nA stray line.\n\n## Description'),
                                              'text before the first section'),
            'no weight': (RECORD.replace('weight: unit\n', ''), 'weight: unit'),
            'invalid weight': (RECORD.replace('weight: unit', 'weight: lemma'), 'weight: unit'),
            'empty weight': (RECORD.replace('weight: unit', 'weight:'), 'weight: unit'),
            'no Description': (RECORD.replace('## Description\n\nThe sum of the first n odd numbers equals n times n.\n\n', ''),
                               'nonempty "## Description"'),
            'empty Description': (RECORD.replace('The sum of the first n odd numbers equals n times n.\n', ''),
                                  'nonempty "## Description"'),
            'proves together with refutes': (RECORD.replace('weight: unit', 'weight: unit\nproves: Small.a\nrefutes: Small.b'),
                                             'not both'),
            'invalid name in proves': (RECORD.replace('weight: unit', 'weight: unit\nproves: Small..root'),
                                       'record: header key proves: not a declaration name'),
            'invalid name in refutes': (RECORD.replace('weight: unit', 'weight: unit\nrefutes: .root'),
                                        'record: header key refutes: not a declaration name'),
        }
        for label, (text, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(CanonError, message):
                parse_record(text)

    def test_the_one_added_header_key_of_the_refusals_is_valid_alone(self):
        # The refusals above each change one thing; these are the same records without the violation.
        for extra in ('proves: Small.a', 'refutes: Small.b', 'source: knuth1997'):
            with self.subTest(extra):
                parse_record(RECORD.replace('weight: unit', 'weight: unit\n' + extra))

    def test_a_record_whose_header_was_left_open_is_refused(self):
        # Without the closing line, the first section heading is read as a line of the header.
        with self.assertRaisesRegex(CanonError, "unknown header line '## Description'"):
            parse_record(RECORD.replace('weight: unit\n---\n', 'weight: unit\n'))

    def test_the_message_names_the_file(self):
        with self.assertRaisesRegex(CanonError, r'^records/Small/root\.md: '):
            parse_record(RECORD.replace('weight: unit', 'weight: lemma'), 'records/Small/root.md')


class ApproachFormatTests(unittest.TestCase):
    def test_an_approach_entry_is_parsed(self):
        entry = parse_approach(APPROACH)
        self.assertEqual(entry['meta'], {'title': 'Induction on the number of terms', 'sessions': ['s1', 's2']})
        self.assertEqual(entry['sections'], {'Idea': 'Compare the sum for n + 1 with the sum for n.',
                                             'Established': 'Small.oddSum_succ',
                                             'Where it stops': 'The arithmetic identity has not been checked.'})

    def test_sessions_are_a_list(self):
        self.assertEqual(parse_approach(APPROACH.replace('sessions: s1, s2', 'sessions: s9'))['meta']['sessions'], ['s9'])
        self.assertEqual(parse_approach(APPROACH.replace('sessions: s1, s2', 'sessions:  s1 ,, s2 ,'))['meta']['sessions'],
                         ['s1', 's2'])
        self.assertEqual(parse_approach(APPROACH.replace('sessions: s1, s2\n', ''))['meta']['sessions'], [])

    def test_established_is_optional(self):
        entry = parse_approach(APPROACH.replace('## Established\n\nSmall.oddSum_succ\n\n', ''))
        self.assertNotIn('Established', entry['sections'])

    def test_each_refusal(self):
        cases = {
            'no title': (APPROACH.replace('title: Induction on the number of terms\n', ''), 'needs a "title"'),
            'empty title': (APPROACH.replace('title: Induction on the number of terms', 'title:'), 'needs a "title"'),
            'no Idea': (APPROACH.replace('## Idea\n\nCompare the sum for n + 1 with the sum for n.\n\n', ''),
                        'nonempty "## Idea"'),
            'empty Idea': (APPROACH.replace('Compare the sum for n + 1 with the sum for n.\n', ''), 'nonempty "## Idea"'),
            'no Where it stops': (APPROACH.replace('## Where it stops\n\nThe arithmetic identity has not been checked.\n', ''),
                                  'nonempty "## Where it stops"'),
            'unknown header key': (APPROACH.replace('sessions: s1, s2', 'weight: unit'), 'unknown header line'),
            'a section of a record': (APPROACH + '\n## Proof\n\nNot here.\n', 'unknown section "## Proof"'),
            'no opening line': (APPROACH[4:], 'begins with a line "---"'),
        }
        for label, (text, message) in cases.items():
            with self.subTest(label), self.assertRaisesRegex(CanonError, message):
                parse_approach(text)

    def test_the_review_section_of_the_runner_is_accepted(self):
        entry = parse_approach(with_review(APPROACH, 'Change c1 (revision 4): Closed the step.'))
        self.assertEqual(entry['sections']['Review'], 'Change c1 (revision 4): Closed the step.')
        self.assertEqual(entry['sections']['Where it stops'], 'The arithmetic identity has not been checked.')

    def test_a_record_has_no_review_section(self):
        with self.assertRaisesRegex(CanonError, 'unknown section "## Review"'):
            parse_record(RECORD + '\n## Review\n\nNot the place.\n')

    def test_split_review(self):
        self.assertEqual(split_review('Understood so far.\n\n## Review\n\nChange c1 (revision 3): Closed it.\n'),
                         ('Understood so far.\n', 'Change c1 (revision 3): Closed it.'))
        self.assertEqual(split_review('Understood so far.'), ('Understood so far.\n', None))
        self.assertEqual(split_review('Understood.\r\n\r\n## Review\r\n\r\nGood.\r\n'), ('Understood.\n', 'Good.'))

    def test_with_review(self):
        self.assertEqual(with_review('Understood so far.\n', None), 'Understood so far.\n')
        self.assertEqual(with_review('Understood so far.\n', '  Closed it.\n'),
                         'Understood so far.\n\n## Review\n\nClosed it.\n')
        once = with_review('Understood so far.\n', 'First assessment.')
        self.assertEqual(with_review(once, 'Second assessment.'), 'Understood so far.\n\n## Review\n\nSecond assessment.\n')
        self.assertEqual(with_review(once, None), 'Understood so far.\n')
        self.assertEqual(split_review(with_review(APPROACH, 'An assessment.')), (APPROACH, 'An assessment.'))


# --------------------------------------------------------------------------------------- Lean sources

SOURCE = '''namespace Small

theorem a : True := trivial  -- note

/-- Doc. -/
theorem b (n : Nat) :
    n = n := by
  rfl

end Small
'''


class LeanSourceTests(TempCase):
    def test_the_header_of_a_module_file(self):
        lines = ['module', '', 'public import Small.Defs', 'public import Small.Step', '', '@[expose] public section']
        self.assertEqual(header_scan(lines), (4, True, ['Small.Defs', 'Small.Step']))

    def test_the_header_of_a_plain_file(self):
        self.assertEqual(header_scan(['import Lean', 'import Small.Defs', '', 'open Lean']),
                         (2, False, ['Lean', 'Small.Defs']))
        self.assertEqual(header_scan(['prelude', 'import Init.Core', 'def x := 1']), (2, False, ['Init.Core']))

    def test_a_header_without_imports(self):
        self.assertEqual(header_scan(['module', '', '@[expose] public section']), (1, True, []))
        self.assertEqual(header_scan(['def x := 1', 'import Late']), (0, False, []))
        self.assertEqual(header_scan([]), (0, False, []))

    def test_the_header_scan_knows_the_forms_of_an_import(self):
        lines = ['module', 'public meta import Small.A', 'import all Small.B', 'meta import Small.C', 'def x := 1']
        self.assertEqual(header_scan(lines), (4, True, ['Small.A', 'Small.B', 'Small.C']))
        # Lean reads a header word by word, so one line can hold several of its items; what follows them is no header.
        self.assertEqual(header_scan(['module public import Small.A import all Small.B', 'meta import Small.C open Small',
                                      'import Small.Late']), (2, True, ['Small.A', 'Small.B', 'Small.C']))

    def test_the_modules_that_import_a_changed_module_are_named_with_it(self):
        # Lean compiles a module in the environment of what it imports, so a module that imports a changed one,
        # directly or through others, can come out different although its own source is the same.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, imports in (('Defs', ()), ('Root', ('Small.Defs',)), ('Step', ('Small.Defs',)),
                                  ('Top', ('Small.Step', 'Mathlib.Tactic')), ('Far', ('Small.Top',))):
                write(root / 'Small' / (name + '.lean'),
                      'module\n\n' + ''.join(f'public import {i}\n' for i in imports) + '\n-- import Small.Root\n')
            write(root / 'DoMathExtract.lean', 'import Small.Step\n')  # no module of the library
            self.assertEqual(with_importers(root, 'Small', ['Small.Step']), ['Small.Far', 'Small.Step', 'Small.Top'])
            self.assertEqual(with_importers(root, 'Small', ['Small.Defs']),
                             ['Small.Defs', 'Small.Far', 'Small.Root', 'Small.Step', 'Small.Top'])
            self.assertEqual(with_importers(root, 'Small', ['Small.Far', 'Small.New']), ['Small.Far', 'Small.New'])
            self.assertEqual(with_importers(root, 'Small', []), [])

    def test_the_header_scan_skips_comments(self):
        lines = ['/- Copyright.', '   import Fake.Module', '   /- nested -/ still a comment', '-/',
                 '-- import Other.Fake', 'module', '', 'public import Small.Defs -- the definitions',
                 '/- between -/ public import Small.Step', '', 'theorem t : True := trivial',
                 'import After.The.Header']
        self.assertEqual(header_scan(lines), (9, True, ['Small.Defs', 'Small.Step']))
        # A comment inside a line separates what stands on its two sides, as it does for Lean and for the Lean
        # broker, which reads a header through the same code (lean_broker.read_header).
        self.assertEqual(header_scan(['import/- why -/Small.Defs', 'def x := 1']), (1, False, ['Small.Defs']))

    def test_split_imports_and_trailing_comments_are_preserved(self):
        from lean_broker import read_header
        text = ('module\npublic /- reason -/ meta\nimport\nall\nSmall.Defs /- Note\n'
                '/- nested -/ -/\ndef x := 1\n')
        self.assertEqual(header_scan(text.splitlines()), (5, True, ['Small.Defs']))
        self.assertEqual(read_header(text.encode()), {'module': True, 'all': True, 'imports': ['Small.Defs']})
        changed = add_imports(text, ['Small.More'])
        self.assertIn('Small.Defs\npublic import Small.More\n/- Note\n/- nested -/ -/', changed)
        self.assertEqual(read_header(changed.encode())['imports'], ['Small.Defs', 'Small.More'])
        self.assertEqual(add_imports('module public import Small.A open Small', ['Small.B']),
                         'module public import Small.A\npublic import Small.B\nopen Small')

    def test_a_module_file_gets_a_public_import(self):
        text = 'module\n\npublic import Small.Defs\n\n@[expose] public section\n'
        self.assertEqual(add_imports(text, ['Small.Step']),
                         'module\n\npublic import Small.Defs\npublic import Small.Step\n\n@[expose] public section\n')

    def test_a_plain_file_gets_an_import(self):
        text = 'import Lean\nimport Small.Defs\n\nopen Lean\n'
        self.assertEqual(add_imports(text, ['Small.Step']), 'import Lean\nimport Small.Defs\nimport Small.Step\n\nopen Lean\n')

    def test_an_import_already_present_is_not_added_again(self):
        text = 'module\n\npublic import Small.Defs\nimport all Small.Step\n\n@[expose] public section\n'
        self.assertEqual(add_imports(text, ['Small.Defs']), text)
        self.assertEqual(add_imports(text, ['Small.Step']), text)
        self.assertEqual(add_imports(text, ['Small.Defs', 'Small.More', 'Small.Step']),
                         text.replace('import all Small.Step\n', 'import all Small.Step\npublic import Small.More\n'))
        self.assertEqual(add_imports(text, []), text)

    def test_several_imports_are_added_in_the_order_given(self):
        text = 'module\n\n@[expose] public section\n'
        self.assertEqual(add_imports(text, ['Small.B', 'Small.A']),
                         'module\npublic import Small.B\npublic import Small.A\n\n@[expose] public section\n')

    def test_imports_go_after_the_last_header_line_past_comments(self):
        text = ('/- A note that says: import nothing by hand. -/\nmodule\n\n-- the definitions\n'
                'public import Small.Defs  -- import Small.Step\n\n/-- Doc. -/\ntheorem t : True := trivial\n')
        self.assertEqual(add_imports(text, ['Small.Step']),
                         text.replace('-- import Small.Step\n', '-- import Small.Step\npublic import Small.Step\n'))

    def test_an_import_that_stands_only_in_a_block_comment_is_added(self):
        # header_scan skips comments, so a line of a comment is not an import of the file.
        text = '/-\nimport Small.Step\n-/\nmodule\n\npublic import Small.Defs\n\ntheorem t : True := trivial\n'
        self.assertIn('public import Small.Step', add_imports(text, ['Small.Step']).split('\n'))

    def test_declaration_text_of_one_line(self):
        self.assertEqual(declaration_text(SOURCE, [3, 0, 3, 27]), 'theorem a : True := trivial')
        self.assertEqual(declaration_text(SOURCE, [3, 8, 3, 16]), 'a : True')

    def test_declaration_text_of_several_lines(self):
        self.assertEqual(declaration_text(SOURCE, [5, 0, 8, 5]), '/-- Doc. -/\ntheorem b (n : Nat) :\n    n = n := by\n  rfl')
        self.assertEqual(declaration_text(SOURCE, [6, 8, 7, 9]), 'b (n : Nat) :\n    n = n')
        self.assertEqual(declaration_text(SOURCE, [7, 4, 8, 5]), 'n = n := by\n  rfl')

    def test_columns_count_characters(self):
        text = 'theorem c (n : ℕ) : n ≤ n := le_refl n  -- ℕ\n'
        start = len('theorem c (n : ℕ) : ')
        self.assertEqual(declaration_text(text, [1, start, 1, start + len('n ≤ n')]), 'n ≤ n')

    def test_replace_span_keeps_what_surrounds_the_span_on_its_lines(self):
        self.assertEqual(replace_span(SOURCE, [3, 8, 3, 16], "a' : False"),
                         SOURCE.replace('theorem a : True := trivial  -- note', "theorem a' : False := trivial  -- note"))
        self.assertEqual(replace_span(SOURCE, [6, 8, 7, 9], 'c : 1 = 1'),
                         SOURCE.replace('theorem b (n : Nat) :\n    n = n := by', 'theorem c : 1 = 1 := by'))

    def test_replace_span_may_change_the_number_of_lines(self):
        longer = replace_span(SOURCE, [3, 0, 3, 27], 'theorem a : True := by\n  have h := b 0\n  trivial')
        self.assertEqual(longer, SOURCE.replace('theorem a : True := trivial  -- note',
                                                'theorem a : True := by\n  have h := b 0\n  trivial  -- note'))
        self.assertEqual(longer.count('\n'), SOURCE.count('\n') + 2)
        shorter = replace_span(SOURCE, [5, 0, 8, 5], 'theorem b (n : Nat) : n = n := rfl')
        self.assertEqual(shorter, SOURCE.replace('/-- Doc. -/\ntheorem b (n : Nat) :\n    n = n := by\n  rfl',
                                                 'theorem b (n : Nat) : n = n := rfl'))
        self.assertEqual(shorter.count('\n'), SOURCE.count('\n') - 3)

    def test_replace_span_drops_the_line_ends_around_a_replacement(self):
        self.assertEqual(replace_span(SOURCE, [3, 0, 3, 27], '\ntheorem a : True :=\n  trivial\n\n'),
                         SOURCE.replace('theorem a : True := trivial', 'theorem a : True :=\n  trivial'))

    def test_the_replacement_is_the_text_at_its_span(self):
        replacement = 'theorem b (n : Nat) : n = n := by\n  cases n\n  · rfl\n  · rfl'
        text = replace_span(SOURCE, [5, 0, 8, 5], replacement)
        self.assertEqual(declaration_text(text, [5, 0, 8, 7]), replacement)

    def test_module_file(self):
        self.assertEqual(module_file('Small.Defs'), 'Small/Defs.lean')
        self.assertEqual(module_file('Small.Sub.Deep'), 'Small/Sub/Deep.lean')
        self.assertEqual(module_file('Small'), 'Small.lean')

    def test_library_modules_are_the_lean_files_of_the_library(self):
        lean = self.root / 'lean'
        for relative in ('Small/Root.lean', 'Small/Defs.lean', 'Small/Sub/Deep.lean', 'Other/Module.lean',
                         'DoMathExtract.lean', 'Small/notes.md'):
            write(lean / relative, 'module\n')
        self.assertEqual(library_modules(lean, 'Small'),
                         [('Small.Defs', lean / 'Small/Defs.lean'), ('Small.Root', lean / 'Small/Root.lean'),
                          ('Small.Sub.Deep', lean / 'Small/Sub/Deep.lean')])
        self.assertEqual(library_modules(lean, 'Absent'), [])

    def test_library_modules_are_in_name_order(self):
        # The order its docstring states, with a module that has submodules and the library's own file.
        lean = self.root / 'lean'
        for relative in ('Small.lean', 'Small/Sub.lean', 'Small/Sub/Deep.lean', 'Small/Defs.lean'):
            write(lean / relative, 'module\n')
        names = [name for name, _ in library_modules(lean, 'Small')]
        self.assertEqual(sorted(names), ['Small', 'Small.Defs', 'Small.Sub', 'Small.Sub.Deep'])
        self.assertEqual(names, sorted(names))


# --------------------------------------------------------------------------------------- candidates

STEP = '''/-- Adding the next odd number. -/
theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by
  rfl'''
INFORMAL = '''/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  have step := oddSum_succ
  sorry'''
ROOT_RECORD = record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                          statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.',
                          proof='By induction on $n$; the step uses `Small.oddSum_succ`.')
STEP_RECORD = record_text('Passing from n to n + 1 adds the odd number 2n + 1 to the sum.')


class LoadChangeTests(TempCase):
    def candidate(self, **change):
        folder = self.root / 'candidate'
        write(folder / 'lean/Small/Step.lean', module_text(STEP))
        write(folder / 'lean/Small/Sub/More.lean', module_text('theorem more : oddSum 0 = 0 := by\n  rfl'))
        write(folder / 'replace/root.lean', INFORMAL + '\n')
        write(folder / 'records/Small/oddSum_succ.md', STEP_RECORD)
        write(folder / 'records/Small/root.md', ROOT_RECORD)
        write(folder / 'approaches/Small/root/induction.md', APPROACH)
        write(folder / 'questions/q0.md', 'The sum grows by one odd number at a time.\n')
        write(folder / 'evidence/Small/root/table.csv', 'n,sum\n1,1\n2,4\n')
        write(folder / 'bibliography.bib', '@book{knuth1997, title = {The Art of Computer Programming}}\n')
        self.manifest(folder, **change)
        return folder

    def manifest(self, folder, **change):
        data = {'title': 'The sum of the first odd numbers', 'description': 'An induction that proves the root.',
                'replace': [{'declaration': 'Small.root', 'file': 'replace/root.lean', 'imports': ['Small.Step']}],
                'questions': [], 'resolutions': []}
        data.update(change)
        # A key given as ... is left out of the manifest.
        write_json(folder / 'change.json', {key: value for key, value in data.items() if value is not ...})

    def refused(self, message, **change):
        with self.assertRaisesRegex(CanonError, message):
            load_change(self.candidate(**change))

    def test_a_valid_folder(self):
        change = load_change(self.candidate())
        self.assertEqual(change['title'], 'The sum of the first odd numbers')
        self.assertEqual(change['replace'], [{'declaration': 'Small.root', 'file': 'replace/root.lean',
                                              'imports': ['Small.Step']}])
        self.assertEqual(change['modules'], ['Small/Step.lean', 'Small/Sub/More.lean'])
        self.assertEqual(change['records'], ['Small/oddSum_succ.md', 'Small/root.md'])
        self.assertEqual(change['approaches'], ['Small/root/induction.md'])
        self.assertEqual(change['understanding'], ['q0.md'])
        self.assertEqual((change['questions'], change['resolutions'], change['retire']), ([], [], []))

    def test_the_smallest_manifest(self):
        folder = self.root / 'small'
        folder.mkdir()
        write_json(folder / 'change.json', {'title': 'A remark', 'description': 'Nothing but its manifest.'})
        change = load_change(folder)
        for key in ('replace', 'questions', 'resolutions', 'retire', 'modules', 'records', 'approaches', 'understanding'):
            self.assertEqual(change[key], [], key)

    def test_imports_of_a_replacement_are_optional(self):
        change = load_change(self.candidate(replace=[{'declaration': 'Small.root', 'file': 'replace/root.lean'}]))
        self.assertEqual(change['replace'][0]['imports'], [])

    def test_the_file_of_a_replacement_is_optional(self):
        folder = self.candidate(replace=[{'declaration': 'Small.root'}])
        (folder / 'records/Small/root.md').unlink()
        change = load_change(folder)
        self.assertEqual(change['replace'], [{'declaration': 'Small.root', 'imports': []}])
        self.assertNotIn('Small/root.md', change['records'])

    def test_manifest_refusals(self):
        replacement = {'declaration': 'Small.root', 'file': 'replace/root.lean'}
        retirement = {'alternative': 'Small.root_alt', 'into': 'Small.root', 'reason': 'The proof stands under the root.'}
        cases = {
            'unknown key': ({'reviewer': 's1'}, 'unknown key in change.json: reviewer'),
            'missing title': ({'title': ...}, 'nonempty "title"'),
            'blank title': ({'title': '  '}, 'nonempty "title"'),
            'title that is no text': ({'title': 7}, 'nonempty "title"'),
            'missing description': ({'description': ...}, 'nonempty "description"'),
            'blank description': ({'description': '\n'}, 'nonempty "description"'),
            'replace that is no array': ({'replace': replacement}, '"replace" is an array'),
            'replacement that is no object': ({'replace': ['Small.root']},
                                              'a replacement has "declaration" and optionally "file" and "imports"'),
            'replacement with an unknown key': ({'replace': [{**replacement, 'reason': 'shorter'}]},
                                                'a replacement has "declaration" and optionally "file" and "imports"'),
            'replacement without a declaration': ({'replace': [{'file': 'replace/root.lean'}]},
                                                  'a replacement needs "declaration"'),
            'repeated declaration': ({'replace': [replacement, dict(replacement)]},
                                     '"replace" lists Small.root twice'),
            'declaration that is no name': ({'replace': [{**replacement, 'declaration': 'Small..root'}]},
                                            'not a declaration name'),
            'replacement whose file is no path': ({'replace': [{'declaration': 'Small.root', 'file': None}]},
                                                  'nonempty relative path'),
            'replacement file that does not exist': ({'replace': [{**replacement, 'file': 'replace/absent.lean'}]},
                                                     'replace/absent.lean is not a file inside the folder'),
            'absolute replacement file': ({'replace': [{**replacement, 'file': '/replace/root.lean'}]},
                                          'a relative path written with "/"'),
            'replacement file with a drive': ({'replace': [{**replacement, 'file': 'C:/replace/root.lean'}]},
                                              'a relative path written with "/"'),
            'replacement file that leaves the folder': ({'replace': [{**replacement, 'file': '../outside.lean'}]},
                                                        'a relative path written with "/"'),
            'replacement file with a backslash': ({'replace': [{**replacement, 'file': 'replace\\root.lean'}]},
                                                  'a relative path written with "/"'),
            'replacement file that is a folder': ({'replace': [{**replacement, 'file': 'replace'}]},
                                                  'replace is not a file inside the folder'),
            'imports that are no array': ({'replace': [{**replacement, 'imports': 'Small.Step'}]},
                                          '"imports" lists module names'),
            'import that is no text': ({'replace': [{**replacement, 'imports': [3]}]}, '"imports" lists module names'),
            'empty import': ({'replace': [{**replacement, 'imports': ['']}]}, '"imports" lists module names'),
            'questions that are no array': ({'questions': {}}, '"questions" is an array'),
            'resolutions that are no array': ({'resolutions': 'q1'}, '"resolutions" is an array'),
            'retire that is no array': ({'retire': {'alternative': 'Small.a'}}, '"retire" is an array'),
            'retirement that is no object': ({'retire': ['Small.root_alt']}, 'a retirement has "alternative", "into" and "reason"'),
            'retirement without the statement it goes into': ({'retire': [{'alternative': 'Small.root_alt', 'reason': 'Moved.'}]},
                                                              'a retirement has "alternative", "into" and "reason"'),
            'retired declaration that is no text': ({'retire': [{**retirement, 'alternative': 7}]},
                                                    'of a retirement are nonempty text'),
            'retirement with a blank reason': ({'retire': [{**retirement, 'reason': ' '}]}, 'of a retirement are nonempty text'),
        }
        write(self.root / 'outside.lean', INFORMAL)  # so that leaving the folder is the only fault of that case
        for label, (change, message) in cases.items():
            with self.subTest(label):
                self.refused(message, **change)
        # The retirement of which the refusals above each change one thing is accepted as it stands.
        self.assertEqual(load_change(self.candidate(retire=[retirement]))['retire'], [retirement])

    def test_a_manifest_that_is_no_object(self):
        folder = self.candidate()
        write_json(folder / 'change.json', [{'title': 'A', 'description': 'B'}])
        with self.assertRaisesRegex(CanonError, 'change.json is an object'):
            load_change(folder)
        # One backslash before a formula's command makes the file no JSON, and the parser's sentence names no file.
        write(folder / 'change.json', '{"title": "$n \\log n$"}')
        with self.assertRaisesRegex(CanonError, r'^change\.json is not JSON \('):
            load_change(folder)

    def test_a_malformed_record_is_refused_with_its_path(self):
        folder = self.candidate()
        write(folder / 'records/Small/root.md', ROOT_RECORD.replace('weight: unit', 'weight: main'))
        with self.assertRaisesRegex(CanonError, r'^records/Small/root\.md: .*weight'):
            load_change(folder)

    def test_a_malformed_approach_is_refused_with_its_path(self):
        folder = self.candidate()
        write(folder / 'approaches/Small/root/induction.md', APPROACH.replace('## Idea', '## Plan'))
        with self.assertRaisesRegex(CanonError, r'^approaches/Small/root/induction\.md: .*## Plan'):
            load_change(folder)

    def test_an_approach_with_the_review_section_is_refused(self):
        # Also where the line stands in a code block, in which a heading is otherwise free: publication cuts an
        # entry at its first line `## Review` (canon.with_review), so what follows that line would be lost.
        fenced = APPROACH.replace('## Established', '```text\n## Review\n```\n\n## Established')
        self.assertNotIn('Review', parse_approach(fenced)['sections'])
        for label, text in (('as a section', with_review(APPROACH, 'It closed the step.')), ('in a code block', fenced)):
            folder = self.candidate()
            write(folder / 'approaches/Small/root/induction.md', text)
            with self.subTest(label), self.assertRaisesRegex(
                    CanonError, r'approaches/Small/root/induction\.md: the "## Review" section is written at publication'):
                load_change(folder)

    def test_an_empty_understanding_text_is_refused(self):
        for text in ('', ' \n\n'):
            folder = self.candidate()
            write(folder / 'questions/q0.md', text)
            with self.subTest(text=text), self.assertRaisesRegex(CanonError, r'questions/q0\.md is empty'):
                load_change(folder)

    def test_an_understanding_text_with_the_review_section_is_refused_wherever_the_heading_stands(self):
        cases = {'after the text, as publication writes it':
                     with_review('The sum grows by one odd number at a time.\n', 'It settles it.'),
                 'as the first line': '## Review\n\nThis settles the question.\n',
                 'as the last line, without a line end': 'The sum grows by one odd number.\n\n## Review',
                 'with spaces after it': 'The sum grows by one odd number.\n\n## Review  \n\nThis settles it.\n'}
        for label, text in cases.items():
            folder = self.candidate()
            write(folder / 'questions/q0.md', text)
            with self.subTest(label), self.assertRaisesRegex(
                    CanonError, r'questions/q0\.md: the "## Review" section is written at publication'):
                load_change(folder)

    def test_files_with_a_byte_order_mark_are_read(self):
        folder = self.candidate()
        for relative in ('records/Small/root.md', 'approaches/Small/root/induction.md', 'questions/q0.md'):
            path = folder / relative
            path.write_bytes(b'\xef\xbb\xbf' + path.read_bytes())
        self.assertEqual(load_change(folder)['records'], ['Small/oddSum_succ.md', 'Small/root.md'])

    def test_candidate_records_are_keyed_by_the_name_path(self):
        folder = self.candidate()
        records = candidate_records(folder, load_change(folder))
        self.assertEqual(sorted(records), ['Small/oddSum_succ', 'Small/root'])
        self.assertEqual(records['Small/root'], parse_record(ROOT_RECORD))

    def test_required_pairs(self):
        records = {'Small/root_again': parse_record(record_text('Another proof.', proves='Small.root')),
                   'Small/Aux%': parse_record(record_text('A counterexample.', refutes='Small.claim')),
                   'Small/dotted.name': parse_record(record_text('Dotted.', proves='Small.root')),
                   'Small/plain': parse_record(record_text('Nothing claimed.'))}
        self.assertEqual(sorted(required_pairs(records)),
                         [('negation', 'Small.Aux', 'Small.claim'), ('same', 'Small.root_again', 'Small.root'),
                          ('same', 'Small.«dotted.name»', 'Small.root')])
        self.assertEqual(required_pairs({}), [])

    def test_the_pairs_lean_confirmed_and_those_the_build_of_a_candidate_asks_about_again(self):
        # The index holds Lean's answers under the kind and the two names. The pairs Lean confirmed are those
        # between two of its entries that hold True, and the build of a candidate asks again about each of them
        # that has a declaration in a module it extracts again or removes.
        index = index_of(entry('Small.first'), entry('Small.second'), entry('Small.third'), entry('Small.«a|b»'))
        for name, module in (('Small.first', 'Small.A'), ('Small.second', 'Small.B'), ('Small.third', 'Small.C'),
                             ('Small.«a|b»', 'Small.C')):
            index['entries'][name]['module'] = module
        index['pairs'] = {'same|Small.first|Small.second': True, 'negation|Small.third|Small.first': True,
                          # Lean denied this one, and the next names a declaration the index no longer has.
                          'same|Small.third|Small.second': False, 'same|Small.retired|Small.first': True,
                          # A name can hold the character that joins the key.
                          'same|Small.«a|b»|Small.second': True}
        first, third, quoted = (('same', 'Small.first', 'Small.second'), ('negation', 'Small.third', 'Small.first'),
                                ('same', 'Small.«a|b»', 'Small.second'))
        self.assertEqual(confirmed_pairs(index), [first, third, quoted])
        self.assertEqual(standing_pairs(index, ['Small.A']), [first, third])
        self.assertEqual(standing_pairs(index, ['Small.B', 'Small.New']), [first, quoted])
        self.assertEqual(standing_pairs(index, ['Small.C']), [third, quoted])
        self.assertEqual(standing_pairs(index, ['Small.New']), [])
        self.assertEqual(standing_pairs(index, []), [])
        self.assertEqual(confirmed_pairs(empty_index()), [])

    def test_standing_pairs_use_index_names_for_imports_and_quoted_names_in_lean(self):
        a, b = 'Small.alt/-✝-/', 'Small.T✝'
        index = index_of(entry(a), entry(b))
        index['entries'][a]['module'] = 'Small.Other'
        index['pairs'] = {f'negation|{a}|{b}': True}
        lean = self.root / 'lean'
        for module in ('M', 'Other'):
            write(lean / 'Small' / (module + '.lean'), 'module\n')
        with patch('lean_broker.build', return_value={'build': 'b'}):
            canon_tool.start_build(self.root, lean, 'Small', 'test', 64, ['Small.M'], [], index=index,
                                   standing=standing_pairs(index, ['Small.M']))
        source = (lean / 'DoMathExtract.lean').read_text(encoding='utf-8')
        self.assertIn('import Small.Other\n', source)
        self.assertIn('("negation", `Small.«alt/-✝-/», `Small.«T✝»)', source)
        answers = {f'negation|{a}|{b}': False}
        self.assertEqual(statement_relations(index, index, b, answers),
                         [{'claim': 'refutes', 'declaration': a, 'target': b, 'confirmed': False}])

    def test_the_claims_of_a_reported_declaration_carry_lean_s_answer_for_the_library_with_the_change(self):
        # `Small.alt` proves the root and `Small.other` refutes `Small.alt`; Lean confirmed both for the canon.
        # `Small.gone` proved `Small.alt` too, and the change retires it. Only fresh answers for surviving
        # pairs count, even when the merged index still holds the old answer.
        old = index_of(entry('Small.alt'), entry('Small.root'), entry('Small.other'), entry('Small.gone'),
                       entry('Small.apart'))
        old['pairs'] = {'same|Small.alt|Small.root': True, 'negation|Small.other|Small.alt': True,
                        'same|Small.gone|Small.alt': True, 'same|Small.apart|Small.root': True,
                        'same|Small.other|Small.root': False}
        new = index_of(entry('Small.alt'), entry('Small.root'), entry('Small.other'), entry('Small.apart'))
        proves = {'claim': 'proves', 'declaration': 'Small.alt', 'target': 'Small.root'}
        refutes = {'claim': 'refutes', 'declaration': 'Small.other', 'target': 'Small.alt'}
        answers = {**old['pairs'], 'negation|Small.other|Small.alt': False}
        new['pairs'] = answers.copy()
        self.assertEqual(statement_relations(old, new, 'Small.alt', answers),
                         [{**proves, 'confirmed': True}, {**refutes, 'confirmed': False}])
        del answers['same|Small.alt|Small.root']
        for name in ('Small.alt', 'Small.other'):
            self.assertEqual(statement_relations(old, new, name, answers), [{**refutes, 'confirmed': False}])
        self.assertEqual(statement_relations(old, new, 'Small.alt', {}), [])
        self.assertEqual(statement_relations(old, new, 'Small.lone', answers), [])


# --------------------------------------------------------------------------------------- applying the Lean part

LIB = '''module

public import Small.Defs

@[expose] public section

namespace Small

/-- First. -/
theorem first (n : Nat) : oddSum n = oddSum n := by
  sorry

theorem second : oddSum 0 = 0 := by
  sorry

def helper : Nat := 1

theorem third : oddSum 1 = 1 := by sorry

end Small
'''
FIRST = '/-- First. -/\ntheorem first (n : Nat) : oddSum n = oddSum n := by\n  sorry'
SECOND = 'theorem second : oddSum 0 = 0 := by\n  sorry'
THIRD = 'theorem third : oddSum 1 = 1 := by sorry'
NEW_FIRST = ('/-- First, with its argument. -/\ntheorem first (n : Nat) : oddSum n = oddSum n := by\n'
             '  have step := oddSum_succ\n  intro\n  rfl')
NEW_SECOND = 'theorem second : oddSum 0 = 0 := rfl'
NEW_THIRD = 'theorem third : oddSum 1 = 1 := by\n  rfl'


def source_index(text, declarations):
    """A structural index, written by hand, of the named declarations of the source file Small/Lib.lean."""
    entries = {name: {'name': name, 'kind': 'theorem', 'module': 'Small.Lib', 'file': 'Small/Lib.lean',
                      'span': span_of(text, snippet), 'source_sha': sha256_text(snippet)}
               for name, snippet in declarations.items()}
    return {'revision': 1, 'modules': {}, 'entries': entries, 'aux': {}, 'hidden': {}, 'pairs': {}}


class ApplyLeanTests(TempCase):
    def setUp(self):
        super().setUp()
        self.lean = self.root / 'lean'
        self.file = write(self.lean / 'Small/Lib.lean', LIB)
        write(self.lean / 'Small/Defs.lean', 'module\n')
        self.index = source_index(LIB, {'Small.first': FIRST, 'Small.second': SECOND, 'Small.third': THIRD})
        self.number = 0

    def candidate(self, modules=None, replace=None, imports=None):
        self.number += 1
        folder = self.root / f'candidate-{self.number}'
        folder.mkdir()
        for relative, text in (modules or {}).items():
            write(folder / 'lean' / relative, text)
        entries = []
        for number, (name, text) in enumerate((replace or {}).items()):
            entries.append({'declaration': name, 'imports': (imports or {}).get(name, [])})
            if text is not None:  # None: a replacement that names no file
                write(folder / f'replace/{number}.lean', text + '\n')
                entries[-1]['file'] = f'replace/{number}.lean'
        write_json(folder / 'change.json', {'title': 'A change', 'description': 'What it does.', 'replace': entries})
        return folder, load_change(folder)

    def text(self):
        return self.file.read_text(encoding='utf-8')

    def test_a_new_module_is_copied_and_reported(self):
        step, deep = module_text(STEP), module_text('theorem deep : oddSum 0 = 0 := rfl')
        folder, change = self.candidate(modules={'Small/Step.lean': step, 'Small/Sub/Deep.lean': deep})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index), ['Small.Step', 'Small.Sub.Deep'])
        self.assertEqual((self.lean / 'Small/Step.lean').read_text(encoding='utf-8'), step)
        self.assertEqual((self.lean / 'Small/Sub/Deep.lean').read_text(encoding='utf-8'), deep)
        self.assertEqual(self.text(), LIB)

    def test_a_new_module_whose_path_exists_is_a_conflict(self):
        folder, change = self.candidate(modules={'Small/Lib.lean': module_text(STEP)})
        with self.assertRaisesRegex(CanonError, 'Small/Lib.lean already exists'):
            apply_lean(self.lean, folder, change, self.index)
        self.assertEqual(self.text(), LIB)

    def test_a_replacement_of_a_name_the_index_does_not_have_is_a_conflict(self):
        folder, change = self.candidate(replace={'Small.fourth': 'theorem fourth : True := trivial'})
        with self.assertRaisesRegex(CanonError, r'Small\.fourth is missing from the canon'):
            apply_lean(self.lean, folder, change, self.index)
        self.assertEqual(self.text(), LIB)

    def test_a_replacement_stands_where_the_declaration_stood(self):
        folder, change = self.candidate(replace={'Small.second': NEW_SECOND})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index), ['Small.Lib'])
        self.assertEqual(self.text(), LIB.replace(SECOND, NEW_SECOND))

    def test_a_replacement_adds_its_imports_to_the_header_of_that_file(self):
        folder, change = self.candidate(replace={'Small.first': NEW_FIRST},
                                        imports={'Small.first': ['Small.Defs', 'Small.Step']})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index), ['Small.Lib'])
        self.assertEqual(self.text(), LIB.replace(FIRST, NEW_FIRST).replace(
            'public import Small.Defs\n', 'public import Small.Defs\npublic import Small.Step\n'))

    def test_several_replacements_in_one_file_all_land(self):
        # The new texts have other numbers of lines than the old ones, in both directions.
        folder, change = self.candidate(replace={'Small.first': NEW_FIRST, 'Small.second': NEW_SECOND,
                                                 'Small.third': NEW_THIRD},
                                        imports={'Small.third': ['Small.Step']})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index), ['Small.Lib'])
        self.assertEqual(self.text(), LIB.replace(FIRST, NEW_FIRST).replace(SECOND, NEW_SECOND).replace(THIRD, NEW_THIRD)
                         .replace('public import Small.Defs\n', 'public import Small.Defs\npublic import Small.Step\n'))

    def test_new_modules_and_replacements_together(self):
        folder, change = self.candidate(modules={'Small/Step.lean': module_text(STEP)}, replace={'Small.third': NEW_THIRD})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index), ['Small.Lib', 'Small.Step'])

    def test_a_replacement_file_with_windows_line_ends(self):
        folder, change = self.candidate(replace={'Small.first': NEW_FIRST})
        (folder / 'replace/0.lean').write_bytes(b'\xef\xbb\xbf' + (NEW_FIRST + '\n').replace('\n', '\r\n').encode('utf-8'))
        apply_lean(self.lean, folder, change, self.index)
        self.assertEqual(self.file.read_bytes().decode('utf-8'), LIB.replace(FIRST, NEW_FIRST))

    def test_a_replacement_with_the_text_the_file_has_leaves_the_bytes_of_the_file_as_they_are(self):
        # The canon can hold a source with Windows line ends: `init` copies the files it is given as they are. A
        # replacement that brings the declaration's own text, as a candidate with a new written proof does, changes
        # nothing in the file, so the file keeps its bytes, which the lock on the definition modules compares
        # (canon.check_definition_modules). The module is still named among those the candidate replaces in.
        self.file.write_bytes(LIB.replace('\n', '\r\n').encode('utf-8'))
        before = self.file.read_bytes()
        folder, change = self.candidate(replace={'Small.second': SECOND})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index), ['Small.Lib'])
        self.assertEqual(self.file.read_bytes(), before)

    def test_a_replacement_that_names_no_file_keeps_the_declaration_and_is_held_to_its_base_like_any_other(self):
        # The candidate names no file for `second` and keeps its Lean text. The file keeps its bytes,
        # as where a candidate copies the declaration out of the canon (the test above), and the module is named
        # among those the candidate replaces in, so it is compiled with the candidate.
        self.file.write_bytes(LIB.replace('\n', '\r\n').encode('utf-8'))
        before = self.file.read_bytes()
        bases = {'Small.second': self.index['entries']['Small.second']['source_sha']}
        folder, change = self.candidate(replace={'Small.second': None, 'Small.third': NEW_THIRD})
        self.assertFalse((folder / 'replace/0.lean').exists())
        self.assertEqual(apply_lean(self.lean, folder, change, self.index, bases), ['Small.Lib'])
        self.assertEqual(self.text(), LIB.replace(THIRD, NEW_THIRD))
        write(self.file, before.decode('utf-8'))
        folder, change = self.candidate(replace={'Small.second': None})
        self.assertEqual(apply_lean(self.lean, folder, change, self.index, bases), ['Small.Lib'])
        self.assertEqual(self.file.read_bytes(), before)
        # Its imports are added as those of any replacement are.
        folder, change = self.candidate(replace={'Small.second': None}, imports={'Small.second': ['Small.Step']})
        apply_lean(self.lean, folder, change, self.index, bases)
        self.assertEqual(self.text(), LIB.replace('public import Small.Defs\n',
                                                  'public import Small.Defs\npublic import Small.Step\n'))
        # Another publication gave `second` another Lean proof after the candidate was prepared: the declaration
        # that the candidate meant to keep is no longer the one the canon holds, and it is refused as a
        # replacement with a file is.
        published = LIB.replace(SECOND, NEW_SECOND)
        write(self.file, published)
        current = source_index(published, {'Small.first': FIRST, 'Small.second': NEW_SECOND, 'Small.third': THIRD})
        folder, change = self.candidate(replace={'Small.second': None})
        with self.assertRaisesRegex(CanonError, r'Another publication replaced the proof of Small\.second'):
            apply_lean(self.lean, folder, change, current, bases)
        self.assertEqual(self.text(), published)
        # And a name the canon does not have is refused as well.
        folder, change = self.candidate(replace={'Small.fourth': None})
        with self.assertRaisesRegex(CanonError, r'Small\.fourth is missing from the canon'):
            apply_lean(self.lean, folder, change, self.index)

    def test_a_stale_index_is_a_conflict(self):
        # The file was changed without the index: the text at the recorded span is not the recorded one.
        changed = LIB.replace(SECOND, 'theorem second : oddSum 0 = 0 := by\n  rfl  ')
        write(self.file, changed)
        folder, change = self.candidate(replace={'Small.second': NEW_SECOND})
        with self.assertRaisesRegex(CanonError, 'Small.second does not match the index'):
            apply_lean(self.lean, folder, change, self.index)
        self.assertEqual(self.text(), changed)

    def test_a_proof_replaced_by_another_publication_is_a_conflict(self):
        # Two candidates were prepared against the same proof of `second`. The first is published, and the
        # index is extracted again; the second then finds that its base is no longer what the canon holds.
        bases = {'Small.second': self.index['entries']['Small.second']['source_sha']}
        folder, change = self.candidate(replace={'Small.second': NEW_SECOND})
        apply_lean(self.lean, folder, change, self.index, bases)
        published = LIB.replace(SECOND, NEW_SECOND)
        self.assertEqual(self.text(), published)
        current = source_index(published, {'Small.first': FIRST, 'Small.second': NEW_SECOND, 'Small.third': THIRD})
        later, change = self.candidate(replace={'Small.second': 'theorem second : oddSum 0 = 0 := by\n  simp [oddSum]'})
        with self.assertRaisesRegex(CanonError, r'Another publication replaced the proof of Small\.second'):
            apply_lean(self.lean, later, change, current, bases)
        self.assertEqual(self.text(), published)

    def test_a_conflict_on_one_replacement_leaves_the_whole_file_unchanged(self):
        folder, change = self.candidate(replace={'Small.first': NEW_FIRST, 'Small.third': NEW_THIRD})
        with self.assertRaisesRegex(CanonError, r'Another publication replaced the proof of Small\.first'):
            apply_lean(self.lean, folder, change, self.index, {'Small.first': sha256_text('another proof')})
        self.assertEqual(self.text(), LIB)

    def test_a_proof_replaced_elsewhere_in_the_file_is_no_conflict(self):
        # Another publication replaced `first` and moved the lines below it; the proof of `third` is still
        # the one this candidate was written against, so it is replaced where it now stands.
        bases = {'Small.third': self.index['entries']['Small.third']['source_sha']}
        published = LIB.replace(FIRST, NEW_FIRST)
        write(self.file, published)
        current = source_index(published, {'Small.first': NEW_FIRST, 'Small.second': SECOND, 'Small.third': THIRD})
        self.assertNotEqual(current['entries']['Small.third']['span'], self.index['entries']['Small.third']['span'])
        folder, change = self.candidate(replace={'Small.third': NEW_THIRD})
        self.assertEqual(apply_lean(self.lean, folder, change, current, bases), ['Small.Lib'])
        self.assertEqual(self.text(), published.replace(THIRD, NEW_THIRD))

    def test_a_rearrangement_writes_its_files_and_deletes_the_listed_modules(self):
        write(self.lean / 'Small/Old.lean', module_text('theorem old : oddSum 0 = 0 := rfl'))
        folder = self.root / 'organizer'
        rewritten = LIB.replace(THIRD, NEW_THIRD)
        moved = module_text('theorem old : oddSum 0 = 0 := rfl')
        write(folder / 'rewrite/lean/Small/Lib.lean', rewritten)
        write(folder / 'rewrite/lean/Small/Sub/Moved.lean', moved)
        write(folder / 'rewrite/notes.md', 'Not a module.')
        written, removed = apply_rearrangement(self.lean, folder, ['Small.Old', 'Small.Absent'])
        self.assertEqual((sorted(written), removed), (['Small.Lib', 'Small.Sub.Moved'], ['Small.Old']))
        self.assertEqual(self.text(), rewritten)
        self.assertEqual((self.lean / 'Small/Sub/Moved.lean').read_text(encoding='utf-8'), moved)
        self.assertFalse((self.lean / 'Small/Old.lean').exists())
        self.assertTrue((self.lean / 'Small/Defs.lean').exists())

    def test_a_rearrangement_checks_all_deletion_names_before_removing_files(self):
        folder = self.root / 'organizer'
        for invalid in (['Small/Lib'], ['Small.Lib', 'Small/Defs'], 'Small.Lib', ['Small..Lib'], [{}], None):
            with self.subTest(delete=invalid):
                with self.assertRaisesRegex(CanonError, 'array of module names'):
                    apply_rearrangement(self.lean, folder, invalid)
                self.assertEqual(self.text(), LIB)
                self.assertTrue((self.lean / 'Small/Defs.lean').is_file())
        if (self.lean / 'Small/lib.lean').is_file():
            with self.assertRaisesRegex(CanonError, 'capitalization'):
                apply_rearrangement(self.lean, folder, ['Small.Defs', 'Small.lib'])
            self.assertTrue((self.lean / 'Small/Defs.lean').is_file())
            self.assertEqual(self.text(), LIB)

    def test_a_rearrangement_without_files(self):
        folder = self.root / 'organizer'
        folder.mkdir()
        self.assertEqual(apply_rearrangement(self.lean, folder, []), ([], []))
        self.assertEqual(self.text(), LIB)


class TreeTests(TempCase):
    def tree(self, name, files):
        for relative, text in files.items():
            write(self.root / name / relative, text)
        return self.root / name

    def test_tree_hash_follows_paths_and_contents(self):
        files = {'change.json': '{}', 'lean/Small/Step.lean': 'module\n', 'records/Small/step.md': 'text'}
        first = tree_hash(self.tree('a', files))
        self.assertEqual(tree_hash(self.tree('b', dict(reversed(files.items())))), first)
        self.assertNotEqual(tree_hash(self.tree('c', {**files, 'records/Small/step.md': 'other text'})), first)
        self.assertNotEqual(tree_hash(self.tree('d', {**files, 'evidence/table.csv': ''})), first)
        renamed = {('records/Small/moved.md' if key.startswith('records') else key): value for key, value in files.items()}
        self.assertNotEqual(tree_hash(self.tree('e', renamed)), first)

    def test_tree_hash_skips_the_named_files(self):
        files = {'change.json': '{}', 'lean/Small/Step.lean': 'module\n'}
        plain = tree_hash(self.tree('a', files))
        receipt = self.tree('b', {**files, 'prepared.json': '{"ok": true}'})
        self.assertNotEqual(tree_hash(receipt), plain)
        self.assertEqual(tree_hash(receipt, skip=('prepared.json',)), plain)

    def test_remove_derived_removes_what_python_left_apart_from_the_named_files(self):
        # Python keeps the compiled form of an imported module in a folder `__pycache__` beside it. A candidate
        # that was frozen with such a file is compared with it in place, so the file named in `keep` stays.
        own = {'change.json': '{}', 'evidence/Small/root/sums.py': 'print(1)\n'}
        kept = 'evidence/Small/root/__pycache__/sums.cpython-312.pyc'
        folder = self.tree('a', {**own, kept: 'frozen with the candidate',
                                 'evidence/Small/root/__pycache__/sums.cpython-313.pyc': 'left by a run',
                                 'evidence/Small/step/__pycache__/table.cpython-312.pyc': 'left by a run',
                                 'evidence/Small/step/__pycache__/inner/__pycache__/part.cpython-312.pyc': 'left by a run',
                                 '__pycache__/tool.cpython-312.pyc': 'left by a run'})
        remove_derived(folder, keep={kept: 'the hash it was frozen with'})
        # A folder that holds no file afterwards is gone, and the one with the kept file holds that file alone.
        self.assertEqual(sorted(p.relative_to(folder).as_posix() for p in folder.rglob('__pycache__')),
                         ['evidence/Small/root/__pycache__'])
        self.assertEqual(tree_hash(folder), tree_hash(self.tree('b', {**own, kept: 'frozen with the candidate'})))
        remove_derived(folder)
        self.assertEqual(list(folder.rglob('__pycache__')), [])
        self.assertEqual(tree_hash(folder), tree_hash(self.tree('c', own)))

    def test_remove_derived_passes_over_what_another_process_moved_or_removed_meanwhile(self):
        # A script that a session runs where it stands has Python write the compiled form of a module under a
        # temporary name in `__pycache__` and move it onto the module's own. Here that move is made at the moment
        # the temporary file is to be removed: the file is gone, and the folder holds a file again and stays.
        folder = self.tree('a', {'evidence/Small/root/sums.py': 'print(1)\n',
                                 'evidence/Small/root/__pycache__/sums.cpython-312.pyc.1234': 'being written'})
        cache = folder / 'evidence/Small/root/__pycache__'

        def moved_first(path):
            os.replace(path, cache / 'sums.cpython-312.pyc')
            remove_file(path)

        with patch('canon.remove_file', side_effect=moved_first):
            remove_derived(folder)
        self.assertEqual([p.name for p in cache.iterdir()], ['sums.cpython-312.pyc'])

        # A second check of the same candidate removes the same folder. Here it is gone when it is to be removed.
        def removed_first(path):
            shutil.rmtree(path)
            remove_tree(path)

        with patch('canon.remove_tree', side_effect=removed_first):
            remove_derived(folder)
        self.assertEqual(list(folder.rglob('__pycache__')), [])

    def test_sync_tree_makes_the_target_hold_the_files_of_the_source(self):
        source = self.tree('source', {'Small/Defs.lean': 'defs', 'Small/Root.lean': 'new root', 'Small/Sub/New.lean': 'new'})
        target = self.tree('target', {'Small/Defs.lean': 'defs', 'Small/Root.lean': 'old root', 'Small/Gone.lean': 'gone'})
        untouched = os.stat(target / 'Small/Defs.lean')
        sync_tree(source, target)
        files = {p.relative_to(target).as_posix(): p.read_text(encoding='utf-8') for p in target.rglob('*') if p.is_file()}
        self.assertEqual(files, {'Small/Defs.lean': 'defs', 'Small/Root.lean': 'new root', 'Small/Sub/New.lean': 'new'})
        after = os.stat(target / 'Small/Defs.lean')
        self.assertEqual((after.st_mtime_ns, after.st_ino), (untouched.st_mtime_ns, untouched.st_ino))

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_sync_tree_waits_for_a_reader_that_holds_a_file_it_removes(self):
        # A rearrangement takes a module out of the canon while a session reads it. The reader holds the file
        # open without delete sharing, as Python's `open` does, and Windows removes no file held so. The
        # removal waits for the reader, as the replacement of a changed file does.
        source = self.tree('source', {'Small/Defs.lean': 'defs'})
        target = self.tree('target', {'Small/Defs.lean': 'defs', 'Small/Gone.lean': 'gone'})
        reader = (target / 'Small/Gone.lean').open(encoding='utf-8')
        self.addCleanup(reader.close)
        with patch('runtime_support.time.sleep', side_effect=lambda seconds: reader.close()) as sleep:
            sync_tree(source, target)
        self.assertTrue(sleep.called)
        self.assertEqual([p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()], ['Small/Defs.lean'])

    def test_sync_tree_has_a_changed_file_on_the_disk_before_it_takes_its_name(self):
        # The runner saves, through to the disk, that a publication is installed, and then removes the stage the
        # modules came from. A module that the system still held in memory when the machine lost power would stand
        # in the canon without its content, and the runner that follows would install nothing again.
        source = self.tree('source', {'Small/Defs.lean': 'defs', 'Small/Root.lean': 'new root'})
        target = self.tree('target', {'Small/Defs.lean': 'defs', 'Small/Root.lean': 'old root'})
        self.assertEqual(self.moves(lambda: sync_tree(source, target)), [('Root.lean', [len('new root')])])
        self.assertEqual((target / 'Small/Root.lean').read_text(encoding='utf-8'), 'new root')

    def test_copy_tree_replaces_what_the_target_held(self):
        source = self.tree('source', {'Small/Defs.lean': 'defs'})
        target = self.tree('target', {'Small/Stale.lean': 'stale'})
        copy_tree(source, target)
        self.assertEqual([p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()], ['Small/Defs.lean'])
        copy_tree(source, self.root / 'fresh')
        self.assertEqual((self.root / 'fresh/Small/Defs.lean').read_text(encoding='utf-8'), 'defs')

    def instance_at(self, revision, publication=None, runner=True):
        """What copy_canon reads of an instance: one module, the index at a revision, the publication in the
        runner's saved state, and the receipt of a runner, which is this process, unless `runner` is false."""
        instance = self.root / 'instance'
        write(instance / 'canon/lean/Small/Defs.lean', 'defs')
        write(instance / 'canon/index.json', json.dumps({**empty_index(), 'revision': revision}))
        write(instance / 'runner/state.json', json.dumps({'publication': publication}))
        receipt = instance / 'runner/process.json'
        if runner:
            write(receipt, json.dumps({'process': process_identity(os.getpid())}))
        else:
            receipt.unlink(missing_ok=True)
        return instance

    def test_copy_canon_keeps_a_copy_that_no_installation_was_written_under(self):
        writing = {'stage': 'commit', 'changed': ['Small.Defs'], 'removed': []}
        for publication, runner in ((None, True),                            # no publication is under way
                                    ({**writing, 'stage': 'build'}, True),   # one that has not reached its commit
                                    ({**writing, 'changed': []}, True),      # one that changes no module
                                    ({**writing, 'installed': True}, True),  # one whose index is in place
                                    ({**writing, 'installed': True}, False)):  # the runner stopped after installation
            with self.subTest(publication=publication, runner=runner):
                copy_canon(self.instance_at(3, publication, runner), self.root / 'copy', 3)
                self.assertEqual((self.root / 'copy/Small/Defs.lean').read_text(encoding='utf-8'), 'defs')

    def test_copy_canon_keeps_no_copy_that_an_installation_can_have_been_written_under(self):
        # The runner stopped after replacing just one module. The index still has the old revision.
        writing = {'stage': 'commit', 'changed': ['Small.Defs', 'Small.Root'], 'removed': []}
        instance = self.instance_at(3, writing, runner=False)
        write(instance / 'canon/lean/Small/Defs.lean', 'new definitions')
        write(instance / 'canon/lean/Small/Root.lean', 'old root')
        with self.assertRaisesRegex(CanonError, 'run the command again'):
            copy_canon(instance, self.root / 'copy', 3)
        self.assertFalse((self.root / 'copy').exists())
        # A live installation or a change in the index revision also invalidates the copy.
        for publication, held in (({'stage': 'commit', 'changed': ['Small.Defs'], 'removed': []}, 3),
                                  ({'stage': 'commit', 'changed': [], 'removed': ['Small.Gone']}, 3),
                                  (None, 4)):
            with self.subTest(publication=publication, held=held):
                with self.assertRaisesRegex(CanonError, 'run the command again'):
                    copy_canon(self.instance_at(held, publication), self.root / 'copy', 3)
                self.assertFalse((self.root / 'copy').exists())
        # A file that went away under the copy. With an installation under way the command is to be run again;
        # with none, the failure is the copy's own and is raised as it is.
        gone = shutil.Error([('Small/Gone.lean', 'copy/Small/Gone.lean', 'No such file or directory')])
        with patch('canon.copy_tree', side_effect=gone):
            with self.assertRaisesRegex(CanonError, 'run the command again'):
                copy_canon(self.instance_at(3, {'stage': 'commit', 'changed': [], 'removed': ['Small.Gone']}),
                           self.root / 'copy', 3)
            with self.assertRaises(shutil.Error):
                copy_canon(self.instance_at(3), self.root / 'copy', 3)


# --------------------------------------------------------------------------------------- the structural index

def row(name, kind='theorem', module='Small.A', span=None, user=None, private=False, internal=False,
        type_uses=(), value_uses=(), library=(), sorry=False, collected=()):
    """One row of an extraction, in the shape the stand-in compiler and canon.extraction_source print.

    `sorry` says whether the constant's own term contains `sorry`; `collected` is what Lean collects as
    the axioms of the constant, through everything it uses."""
    user = user or name
    return {'name': name, 'kind': kind, 'module': module, 'private': private, 'internal': internal, 'user': user,
            'span': span, 'sig': user + ' : statement', 'prop': kind in ('theorem', 'axiom'),
            'statement': 'hash-of-' + user, 'term': 'hash-of-' + user, 'type_uses': list(type_uses),
            'value_uses': list(value_uses),
            'library': list(library), 'sorry': sorry, 'collected': list(collected)}


class RowTests(unittest.TestCase):
    def test_rows_and_pairs_are_read_from_the_marked_lines(self):
        first, second = row('Small.a'), row('Small.b', kind='def')
        output = '\n'.join([
            'Small/A.lean:3:8: warning: declaration uses `sorry`',
            '@@canon ' + json.dumps(first),
            'a line that mentions @@canon {"name": "not a row"}',
            '@@canon ' + json.dumps(second),
            '@@canon ' + json.dumps({'pair': 'same', 'a': 'Small.b', 'b': 'Small.a', 'holds': True}),
            '@@canon ' + json.dumps({'pair': 'negation', 'a': 'Small.c', 'b': 'Small.a', 'holds': False}),
            '@@canon ' + json.dumps({'done': True}), ''])
        rows, pairs = parse_rows(output)
        self.assertEqual(rows, [first, second])
        self.assertEqual(pairs, {'same|Small.b|Small.a': True, 'negation|Small.c|Small.a': False})

    def test_an_extraction_without_rows(self):
        self.assertEqual(parse_rows('@@canon {"done": true}\n'), ([], {}))

    def test_an_extraction_that_did_not_reach_its_last_row_is_refused(self):
        for output in ('', '@@canon ' + json.dumps(row('Small.a')) + '\nerror: maximum recursion depth\n'):
            with self.subTest(output=output), self.assertRaisesRegex(CanonError, 'extraction did not finish'):
                parse_rows(output)

    def test_the_extraction_source_names_its_modules_and_pairs(self):
        source = extraction_source('Small', ['Small.Defs', 'Small.Root'], [('same', 'Small.again', 'Small.root'),
                                                                           ('negation', 'Small.no', 'Small.root')])
        lines = source.split('\n')
        self.assertNotEqual(lines[0].strip(), 'module')  # a plain file, so that it reads the proofs
        for line in ('import Small.Defs', 'import Small.Root', 'def targets : Array Name := #[`Small.Defs, `Small.Root]',
                     'def library : Name := `Small',
                     'def pairs : Array (String × Name × Name) := #[("same", `Small.again, `Small.root), '
                     '("negation", `Small.no, `Small.root)]'):
            self.assertIn(line, lines)
        self.assertIn('"@@canon "', source)

    def test_the_extraction_asks_lean_for_the_axioms(self):
        source = extraction_source('Small', ['Small.Defs'], [])
        self.assertIn('let axioms ← collectAxioms name', source)
        self.assertIn('("collected", toJson (axioms.map toString))', source)
        self.assertIn('("sorry", used.contains ``sorryAx)', source)


A_SOURCE = '''module

@[expose] public section

namespace Small

def base : Nat := 0

def count : Nat → Nat
  | 0 => base
  | n + 1 => count n + 1

structure Point where
  x : Nat
  y : Nat

theorem lemma1 : base = 0 := by
  rfl

private theorem helper : count 0 = 0 := by
  have h := lemma1
  sorry

theorem main : base = 0 := by
  have h := helper
  exact lemma1

theorem open_statement : count 1 = 1 := by
  sorry

axiom assumed : base = 1

end Small
'''
BASE = 'def base : Nat := 0'
COUNT = 'def count : Nat → Nat\n  | 0 => base\n  | n + 1 => count n + 1'
POINT = 'structure Point where\n  x : Nat\n  y : Nat'
LEMMA1 = 'theorem lemma1 : base = 0 := by\n  rfl'
HELPER = 'private theorem helper : count 0 = 0 := by\n  have h := lemma1\n  sorry'
MAIN = 'theorem main : base = 0 := by\n  have h := helper\n  exact lemma1'
OPEN = 'theorem open_statement : count 1 = 1 := by\n  sorry'
ASSUMED = 'axiom assumed : base = 1'
PRIVATE_HELPER = '_private.Small.A.0.Small.helper'

B_SOURCE = '''module

public import Small.A

@[expose] public section

namespace Small

theorem uses_field (p : Point) : p.x = p.x := by
  rfl

theorem doomed : base = 0 := by
  exact lemma1

end Small
'''
USES_FIELD = 'theorem uses_field (p : Point) : p.x = p.x := by\n  rfl'
DOOMED = 'theorem doomed : base = 0 := by\n  exact lemma1'
B_LATER = B_SOURCE.replace(DOOMED + '\n\n', '').replace(
    'theorem uses_field', 'theorem fresh : count 0 = base := by\n  exact lemma1\n\ntheorem uses_field')
FRESH = 'theorem fresh : count 0 = base := by\n  exact lemma1'


def rows_a():
    at = lambda snippet: span_of(A_SOURCE, snippet)
    return [
        row('Small.base', 'def', span=at(BASE)),
        row('Small.count', 'def', span=at(COUNT), value_uses=['Small.base', 'Small.count']),
        # Generated by Lean for `count`: no place in the source.
        row('Small.count.eq_1', span=None, type_uses=['Small.count', 'Small.base'], value_uses=['Small.count']),
        row('Small.Point', 'inductive', span=at(POINT), value_uses=['Small.Point.mk']),
        # The constructor and the fields of a structure lie inside the structure they extend the name of.
        row('Small.Point.mk', 'ctor', span=at(POINT), type_uses=['Small.Point']),
        row('Small.Point.x', 'def', span=at('x : Nat'), type_uses=['Small.Point'], value_uses=['Small.Point.rec']),
        row('Small.Point.y', 'def', span=at('y : Nat'), type_uses=['Small.Point'], value_uses=['Small.Point.rec']),
        row('Small.Point.rec', 'rec', span=None, type_uses=['Small.Point']),
        row('Small.lemma1', span=at(LEMMA1), type_uses=['Small.base'], library=['Nat.zero_eq']),
        row(PRIVATE_HELPER, span=at(HELPER), user='Small.helper', private=True, type_uses=['Small.count'],
            value_uses=['Small.lemma1'], library=['Nat.add_comm'], sorry=True, collected=['sorryAx']),
        # Lean collects the axioms of `main` through the helper and through `main._proof_1`.
        row('Small.main', span=at(MAIN), type_uses=['Small.base'],
            value_uses=[PRIVATE_HELPER, 'Small.main._proof_1', 'Small.lemma1'], library=['Nat.le_refl'],
            collected=['Classical.choice', 'propext', 'sorryAx']),
        # Generated by Lean for `main`, marked internal; it names a field of the structure.
        row('Small.main._proof_1', span=at(MAIN), internal=True, value_uses=['Small.Point.x'],
            library=['Nat.succ_le_of_lt'], collected=['Classical.choice']),
        row('Small.open_statement', span=at(OPEN), type_uses=['Small.count'], sorry=True, collected=['sorryAx']),
        row('Small.assumed', 'axiom', span=at(ASSUMED), type_uses=['Small.base'], collected=['Small.assumed']),
    ]


def rows_b(source=B_SOURCE):
    at = lambda snippet: span_of(source, snippet)
    rows = [row('Small.uses_field', module='Small.B', span=at(USES_FIELD), type_uses=['Small.Point', 'Small.Point.x'],
                value_uses=['Small.count.eq_1'])]
    if DOOMED in source:
        rows.append(row('Small.doomed', module='Small.B', span=at(DOOMED), type_uses=['Small.base'],
                        value_uses=['Small.lemma1']))
    if FRESH in source:
        rows.append(row('Small.fresh', module='Small.B', span=at(FRESH), type_uses=['Small.count', 'Small.base'],
                        value_uses=['Small.lemma1']))
    return rows


class UpdateIndexTests(TempCase):
    def setUp(self):
        super().setUp()
        self.lean = self.root / 'lean'
        write(self.lean / 'Small/A.lean', A_SOURCE)
        write(self.lean / 'Small/B.lean', B_SOURCE)
        self.first = update_index(empty_index(), rows_a(), {}, self.lean, 1)
        self.both = update_index(self.first, rows_b(), {}, self.lean, 2)

    def test_the_entries_are_the_declarations_the_author_wrote(self):
        self.assertEqual(sorted(self.first['entries']),
                         ['Small.Point', 'Small.assumed', 'Small.base', 'Small.count', 'Small.lemma1', 'Small.main',
                          'Small.open_statement'])
        self.assertEqual({name: entry['kind'] for name, entry in self.first['entries'].items()},
                         {'Small.Point': 'inductive', 'Small.assumed': 'axiom', 'Small.base': 'def',
                          'Small.count': 'def', 'Small.lemma1': 'theorem', 'Small.main': 'theorem',
                          'Small.open_statement': 'theorem'})

    def test_what_an_entry_records(self):
        entry = self.first['entries']['Small.lemma1']
        expected = {'name': 'Small.lemma1', 'kind': 'theorem', 'module': 'Small.A', 'file': 'Small/A.lean',
                    'span': span_of(A_SOURCE, LEMMA1), 'source_sha': sha256_text(LEMMA1),
                    'statement': 'Small.lemma1 : statement', 'statement_hash': 'hash-of-Small.lemma1', 'prop': True,
                    'statement_uses': ['Small.base'], 'uses': [], 'library': ['Nat.zero_eq'], 'lean_proof': 'complete'}
        self.assertEqual({key: entry[key] for key in expected}, expected)
        self.assertEqual(entry['axioms'], [])
        self.assertFalse(self.first['entries']['Small.base']['prop'])

    def test_the_axioms_of_an_entry_are_those_lean_collected_for_its_declaration(self):
        # They are stored as the row gives them. Nothing is added from the auxiliaries folded into the entry or
        # from the entries it uses, and nothing is taken away: Lean's list already runs through all of them.
        entries = self.first['entries']
        self.assertEqual(entries['Small.main']['axioms'], ['Classical.choice', 'propext', 'sorryAx'])
        self.assertEqual(entries['Small.open_statement']['axioms'], ['sorryAx'])
        self.assertEqual(entries['Small.assumed']['axioms'], ['Small.assumed'])
        self.assertEqual(entries['Small.count']['axioms'], [])
        # A theorem whose own proof is complete and that names an open statement: Lean reports `sorryAx` for
        # it, so it is not formal, and its own proof is complete all the same.
        write(self.lean / 'Small/C.lean', 'theorem above : count 1 = 1 := by\n  exact open_statement\n')
        rows = [row('Small.above', module='Small.C', span=[1, 0, 2, 22], type_uses=['Small.count'],
                    value_uses=['Small.open_statement'], collected=['sorryAx'])]
        above = update_index(self.first, rows, {}, self.lean, 2)['entries']['Small.above']
        self.assertEqual((above['axioms'], above['lean_proof'], above['uses']),
                         (['sorryAx'], 'complete', ['Small.open_statement']))

    def test_the_source_identity_is_that_of_the_declaration_text(self):
        for name, snippet in (('Small.base', BASE), ('Small.count', COUNT), ('Small.Point', POINT), ('Small.main', MAIN)):
            with self.subTest(name):
                entry = self.first['entries'][name]
                self.assertEqual(entry['source_sha'], sha256_text(snippet))
                self.assertEqual(declaration_text(A_SOURCE, entry['span']), snippet)

    def test_the_revision_is_the_one_given(self):
        self.assertEqual((self.first['revision'], self.both['revision']), (1, 2))

    def test_an_auxiliary_declaration_is_folded_into_its_entry(self):
        aux = self.first['aux']
        for name in ('Small.Point.mk', 'Small.Point.x', 'Small.Point.y', 'Small.Point.rec'):
            self.assertEqual(aux[name], 'Small.Point', name)
        self.assertEqual(aux['Small.count.eq_1'], 'Small.count')
        self.assertEqual(aux['Small.main._proof_1'], 'Small.main')
        for name in aux:
            self.assertNotIn(name, self.first['entries'])

    def test_what_an_auxiliary_uses_counts_as_used_by_its_entry(self):
        # `main._proof_1` belongs to `main` and names a field of `Point`, which belongs to `Point`.
        main = self.first['entries']['Small.main']
        self.assertIn('Small.Point', main['uses'])
        self.assertIn('Nat.succ_le_of_lt', main['library'])

    def test_a_use_of_an_auxiliary_of_another_entry_is_a_use_of_that_entry(self):
        field = self.both['entries']['Small.uses_field']
        self.assertEqual(field['statement_uses'], ['Small.Point'])
        self.assertEqual(field['uses'], ['Small.count'])

    def test_a_private_helper_is_no_entry_and_is_replaced_by_what_it_uses(self):
        self.assertNotIn(PRIVATE_HELPER, self.first['entries'])
        self.assertNotIn('Small.helper', self.first['entries'])
        self.assertIsNone(self.first['aux'][PRIVATE_HELPER])
        main = self.first['entries']['Small.main']
        # The helper's statement speaks of `count` and its proof names `lemma1`.
        self.assertEqual(main['uses'], ['Small.Point', 'Small.count', 'Small.lemma1'])
        self.assertEqual(main['library'], ['Nat.add_comm', 'Nat.le_refl', 'Nat.succ_le_of_lt'])

    def test_statement_uses_and_proof_uses_are_recorded_separately(self):
        entries = self.both['entries']
        self.assertEqual(entries['Small.main']['statement_uses'], ['Small.base'])
        self.assertNotIn('Small.base', entries['Small.main']['uses'])
        self.assertEqual((entries['Small.doomed']['statement_uses'], entries['Small.doomed']['uses']),
                         (['Small.base'], ['Small.lemma1']))
        self.assertEqual((entries['Small.open_statement']['statement_uses'], entries['Small.open_statement']['uses']),
                         (['Small.count'], []))

    def test_whether_the_lean_proof_is_complete(self):
        entries = self.first['entries']
        self.assertEqual(entries['Small.lemma1']['lean_proof'], 'complete')
        self.assertEqual(entries['Small.count']['lean_proof'], 'complete')
        self.assertEqual(entries['Small.open_statement']['lean_proof'], 'sorry')
        self.assertEqual(entries['Small.main']['lean_proof'], 'sorry')  # through the private helper only
        self.assertFalse(next(r for r in rows_a() if r['name'] == 'Small.main')['sorry'])
        self.assertIsNone(entries['Small.Point']['lean_proof'])

    def test_sorry_in_a_definition_and_in_an_opaque_constant(self):
        write(self.lean / 'Small/C.lean', 'def partial : Nat := sorry\nopaque hidden : Nat\n')
        rows = [row('Small.partial', 'def', 'Small.C', [1, 0, 1, 26], sorry=True, collected=['sorryAx']),
                row('Small.hidden', 'opaque', 'Small.C', [2, 0, 2, 19])]
        entries = update_index(empty_index(), rows, {}, self.lean, 1)['entries']
        self.assertEqual((entries['Small.partial']['lean_proof'], entries['Small.hidden']['lean_proof']), ('sorry', 'complete'))

    def test_a_reference_to_itself_is_not_a_use(self):
        entries = self.first['entries']
        self.assertEqual(entries['Small.count']['uses'], ['Small.base'])  # the recursion names `count`
        self.assertEqual(entries['Small.Point']['uses'], [])  # the constructor's type names `Point`
        self.assertEqual(entries['Small.Point']['statement_uses'], [])

    def test_a_declaration_named_under_an_entry_and_written_elsewhere_is_an_entry(self):
        # `theorem base.zero` extends the name of `base` and has its own place in the source.
        write(self.lean / 'Small/C.lean', 'theorem base.zero : base = 0 := by\n  rfl\n')
        rows = [row('Small.base.zero', module='Small.C', span=[1, 0, 2, 5], type_uses=['Small.base'])]
        index = update_index(self.first, rows, {}, self.lean, 2)
        self.assertEqual(index['entries']['Small.base.zero']['statement_uses'], ['Small.base'])
        self.assertNotIn('Small.base.zero', index['aux'])
        # In the module of `count` as well, as long as it does not lie inside the declaration of `count`.
        rows = rows_a() + [row('Small.count.zero', span=span_of(A_SOURCE, OPEN), type_uses=['Small.count'])]
        self.assertIn('Small.count.zero', update_index(empty_index(), rows, {}, self.lean, 1)['entries'])

    def test_a_private_helper_named_under_an_entry_of_another_module_leaves_its_sorry_with_what_names_it(self):
        # `private theorem base.aux … := by sorry` in a later module: its name extends the entry `base`,
        # which stands in another module, so the helper belongs to no entry. The theorem that names it has
        # no proof of its own that is complete.
        source = ('private theorem base.aux : base = 0 := by sorry\n\n'
                  'theorem depends : base = 0 := by\n  have h := base.aux\n  exact h\n')
        write(self.lean / 'Small/C.lean', source)
        helper = '_private.Small.C.0.Small.base.aux'
        rows = [row(helper, module='Small.C', span=[1, 0, 1, 47], user='Small.base.aux', private=True,
                    type_uses=['Small.base'], sorry=True, collected=['sorryAx']),
                row('Small.depends', module='Small.C', span=[3, 0, 5, 9], type_uses=['Small.base'], value_uses=[helper],
                    collected=['sorryAx'])]
        index = update_index(self.first, rows, {}, self.lean, 2)
        self.assertNotIn(helper, index['entries'])
        depends = index['entries']['Small.depends']
        self.assertEqual((depends['lean_proof'], depends['axioms']), ('sorry', ['sorryAx']))

    def test_a_private_helper_in_a_theorem_namespace_contributes_to_its_callers(self):
        first_text = 'theorem first : base = 0 := by\n  rfl'
        aux_text = 'private theorem first.aux : count 0 = 0 := by\n  sorry'
        second_text = 'theorem second : base = 0 := by\n  have h := first.aux\n  exact lemma1'
        source = '\n\n'.join([first_text, aux_text, second_text]) + '\n'
        write(self.lean / 'Small/C.lean', source)
        helper = '_private.Small.C.0.Small.first.aux'
        rows = [row('Small.first', module='Small.C', span=span_of(source, first_text), type_uses=['Small.base']),
                row(helper, module='Small.C', span=span_of(source, aux_text), user='Small.first.aux', private=True,
                    type_uses=['Small.count'], library=['Nat.add_comm'], sorry=True, collected=['sorryAx']),
                row('Small.second', module='Small.C', span=span_of(source, second_text), type_uses=['Small.base'],
                    value_uses=[helper, 'Small.lemma1'], collected=['sorryAx'])]
        index = update_index(self.first, rows, {}, self.lean, 2)
        entries = index['entries']
        self.assertNotIn(helper, entries)
        self.assertIsNone(index['aux'][helper])
        first, second = entries['Small.first'], entries['Small.second']
        self.assertEqual((first['uses'], first['library'], first['lean_proof']), ([], [], 'complete'))
        self.assertEqual(second['uses'], ['Small.count', 'Small.lemma1'])
        self.assertIn('Nat.add_comm', second['library'])
        self.assertEqual((second['axioms'], second['lean_proof']), (['sorryAx'], 'sorry'))
        self.assertEqual(beyond_allowed(first, ['propext']), [])
        # `sorryAx` is allowed under no list. A command takes the list from settings.json as the file stands, also
        # while the file holds an edit that settings.validate refuses, so a list that names it can reach here.
        self.assertEqual(beyond_allowed(second, ['propext', 'sorryAx']), ['sorryAx'])

    def test_what_keeps_an_entry_from_being_proved_from_the_allowed_axioms(self):
        allowed = ['propext', 'Classical.choice', 'Quot.sound']
        entries = self.first['entries']
        self.assertEqual(beyond_allowed(entries['Small.lemma1'], allowed), [])
        self.assertEqual(beyond_allowed(entries['Small.main'], allowed), ['sorryAx'])
        self.assertEqual(beyond_allowed(entries['Small.main'], []), ['Classical.choice', 'propext', 'sorryAx'])
        self.assertEqual(beyond_allowed(entries['Small.assumed'], allowed), ['Small.assumed'])

    def test_an_axiom_that_is_no_entry_is_named_among_the_hidden_declarations(self):
        # `private axiom shortcut` is no entry. Lean reports it for the theorem that rests on it and for a
        # theorem that names that theorem, so neither is proved from the allowed axioms although both proofs
        # are complete. The index names the axiom under `hidden`, where the check of a candidate finds it.
        axiom_text = 'private axiom shortcut : base = 1'
        rests_text = 'theorem rests : base = 1 := by\n  exact shortcut'
        further_text = 'theorem further : base = 1 := by\n  exact rests'
        source = '\n\n'.join([axiom_text, rests_text, further_text]) + '\n'
        write(self.lean / 'Small/C.lean', source)
        shortcut = '_private.Small.C.0.Small.shortcut'
        rows = [row(shortcut, 'axiom', module='Small.C', span=span_of(source, axiom_text), user='Small.shortcut',
                    private=True, type_uses=['Small.base'], collected=[shortcut]),
                row('Small.rests', module='Small.C', span=span_of(source, rests_text), type_uses=['Small.base'],
                    value_uses=[shortcut], collected=[shortcut]),
                row('Small.further', module='Small.C', span=span_of(source, further_text), type_uses=['Small.base'],
                    value_uses=['Small.rests'], collected=[shortcut])]
        index = update_index(self.first, rows, {}, self.lean, 2)
        self.assertNotIn(shortcut, index['entries'])
        rests, further = index['entries']['Small.rests'], index['entries']['Small.further']
        self.assertEqual((rests['axioms'], rests['lean_proof']), ([shortcut], 'complete'))
        self.assertEqual((further['axioms'], further['lean_proof']), ([shortcut], 'complete'))
        self.assertEqual({key: index['hidden'][shortcut][key] for key in ('module', 'user', 'axiom', 'generated')},
                         {'module': 'Small.C', 'user': 'Small.shortcut', 'axiom': True, 'generated': False})

    def test_an_axiom_that_lean_generates_under_an_entry_belongs_to_that_entry(self):
        # `native_decide` adds an axiom for each computation. Lean 4.36 names it under the declaration that
        # uses it, as a private and internal name. It belongs to that entry, and Lean reports it for the
        # entry and for what names the entry.
        computed_text = 'theorem computed : count 3 = 3 := by\n  native_decide'
        from_it_text = 'theorem from_it : count 3 = 3 := by\n  exact computed'
        source = computed_text + '\n\n' + from_it_text + '\n'
        write(self.lean / 'Small/C.lean', source)
        generated = '_private.Small.C.0.Small.computed._native.native_decide.ax_1_1'
        rows = [row('Small.computed', module='Small.C', span=span_of(source, computed_text), type_uses=['Small.count'],
                    value_uses=[generated], collected=[generated]),
                row(generated, 'axiom', module='Small.C', span=span_of(source, computed_text), private=True, internal=True,
                    user='Small.computed._native.native_decide.ax_1_1', type_uses=['Small.count'], collected=[generated]),
                row('Small.from_it', module='Small.C', span=span_of(source, from_it_text), type_uses=['Small.count'],
                    value_uses=['Small.computed'], collected=[generated])]
        index = update_index(self.first, rows, {}, self.lean, 2)
        self.assertEqual(index['aux'][generated], 'Small.computed')
        computed = index['entries']['Small.computed']
        self.assertEqual((computed['axioms'], computed['lean_proof']), ([generated], 'complete'))
        self.assertEqual(index['entries']['Small.from_it']['axioms'], [generated])
        self.assertEqual((index['hidden'][generated]['axiom'], index['hidden'][generated]['generated']), (True, True))

    def test_an_auxiliary_of_no_entry_is_passed_through_from_a_module_extracted_later(self):
        # `theorem _aid.step … := by sorry` has an internal name, so it is no entry and belongs to none. A
        # theorem of a module extracted later names it. The proof of that theorem is not complete and uses
        # `lemma1` through the auxiliary, although the row of the auxiliary is not among the rows of that extraction.
        aid_text = 'theorem _aid.step : count 0 = 0 := by\n  have h := lemma1\n  sorry'
        write(self.lean / 'Small/C.lean', aid_text + '\n')
        rows = [row('Small._aid.step', module='Small.C', span=span_of(aid_text, aid_text), internal=True,
                    type_uses=['Small.count'], value_uses=['Small.lemma1'], library=['Nat.add_comm'], sorry=True,
                    collected=['sorryAx'])]
        with_aid = update_index(self.first, rows, {}, self.lean, 2)
        self.assertEqual({key: with_aid['hidden']['Small._aid.step'][key] for key in ('module', 'uses', 'sorry', 'library')},
                         {'module': 'Small.C', 'uses': ['Small.count', 'Small.lemma1'], 'sorry': True,
                          'library': ['Nat.add_comm']})
        later_text = 'theorem later : count 0 = 0 := by\n  exact _aid.step'
        write(self.lean / 'Small/D.lean', later_text + '\n')
        rows = [row('Small.later', module='Small.D', span=span_of(later_text, later_text), type_uses=['Small.count'],
                    value_uses=['Small._aid.step'], collected=['sorryAx'])]
        index = update_index(with_aid, rows, {}, self.lean, 3)
        later = index['entries']['Small.later']
        self.assertEqual((later['uses'], later['axioms'], later['library'], later['lean_proof']),
                         (['Small.count', 'Small.lemma1'], ['sorryAx'], ['Nat.add_comm'], 'sorry'))
        # The auxiliary stays known until its own module is extracted again or removed.
        self.assertIn('Small._aid.step', index['hidden'])
        self.assertIsNone(index['aux']['Small._aid.step'])
        dropped = drop_modules(index, ['Small.C'])
        write(self.lean / 'Small/C.lean', 'module\n')
        refreshed = update_index(with_aid, [], {}, self.lean, 4, modules=['Small.C'])
        for result in (dropped, refreshed):
            self.assertNotIn('Small._aid.step', result['hidden'])
            self.assertNotIn('Small._aid.step', result['aux'])
            self.assertIsNone(result['aux'][PRIVATE_HELPER])

    def test_extracting_one_module_again_replaces_its_entries_and_keeps_the_others(self):
        write(self.lean / 'Small/B.lean', B_LATER)
        later = update_index(self.both, rows_b(B_LATER), {}, self.lean, 3)
        self.assertEqual(later['revision'], 3)
        self.assertEqual(sorted(name for name, entry in later['entries'].items() if entry['module'] == 'Small.B'),
                         ['Small.fresh', 'Small.uses_field'])
        self.assertNotIn('Small.doomed', later['entries'])
        for name, entry in self.first['entries'].items():
            self.assertEqual(later['entries'][name], entry, name)
        # The lines of `uses_field` moved and its text did not change.
        before, after = self.both['entries']['Small.uses_field'], later['entries']['Small.uses_field']
        self.assertNotEqual(after['span'], before['span'])
        self.assertEqual(after['span'], span_of(B_LATER, USES_FIELD))
        self.assertEqual(after['source_sha'], before['source_sha'])
        self.assertEqual(later['entries']['Small.fresh']['uses'], ['Small.lemma1'])
        self.assertEqual(later['aux'], self.both['aux'])

    def test_auxiliaries_of_a_declaration_that_is_gone_are_dropped(self):
        write(self.lean / 'Small/B.lean', B_SOURCE)
        rows = rows_b() + [row('Small.doomed._proof_1', module='Small.B', internal=True)]
        index = update_index(self.first, rows, {}, self.lean, 2)
        self.assertEqual(index['aux']['Small.doomed._proof_1'], 'Small.doomed')
        write(self.lean / 'Small/B.lean', B_LATER)
        later = update_index(index, rows_b(B_LATER), {}, self.lean, 3)
        self.assertNotIn('Small.doomed._proof_1', later['aux'])

    def test_the_result_does_not_depend_on_extracting_together_or_in_turn(self):
        together = update_index(empty_index(), rows_a() + rows_b(), {}, self.lean, 2)
        self.assertEqual(together, self.both)

    def test_only_lean_can_confirm_a_hash_match_and_a_missing_answer_is_reported(self):
        from canon import match_plan, confirm_matches, surviving_matches
        index = empty_index()
        for name in ('a', 'b', 'c'):
            index['entries'][name] = dict(kind='theorem', statement_hash=name, match_hash='collision')
        index['matches'] = [['a', 'b']]
        pairs = match_plan(index, ['c'], {})
        self.assertEqual(pairs, [('same', 'c', 'a')])
        confirm_matches(index, pairs, dict(ok=True, pairs={'same|c|a': False}))
        self.assertEqual(index['matches'], [['a', 'b']])
        self.assertEqual(index['pairs'], {})
        missing = copy.deepcopy(index)
        confirm_matches(missing, pairs, dict(ok=True, pairs={}, build='lost'))
        self.assertEqual(missing['match_check_failed'], 'lost')
        confirm_matches(index, pairs, dict(ok=True, pairs={'same|c|a': True}))
        self.assertEqual(surviving_matches(index, {'b', 'c'}), [['b', 'c']])
        self.assertEqual(surviving_matches(index, {'c'}), [])

    def test_pairs_are_merged(self):
        index = update_index(empty_index(), rows_a(), {'same|Small.main|Small.lemma1': True}, self.lean, 1)
        self.assertEqual(index['pairs'], {'same|Small.main|Small.lemma1': True})
        later = update_index(index, rows_b(), {'negation|Small.doomed|Small.main': False,
                                               'same|Small.main|Small.lemma1': False}, self.lean, 2)
        self.assertEqual(later['pairs'], {'same|Small.main|Small.lemma1': False, 'negation|Small.doomed|Small.main': False})

    def test_the_modules_table_has_the_file_and_its_identity(self):
        digest = lambda relative: hashlib.sha256((self.lean / relative).read_bytes()).hexdigest()
        self.assertEqual(self.first['modules'], {'Small.A': {'file': 'Small/A.lean', 'sha256': digest('Small/A.lean')}})
        self.assertEqual(self.both['modules'], {'Small.A': {'file': 'Small/A.lean', 'sha256': digest('Small/A.lean')},
                                                'Small.B': {'file': 'Small/B.lean', 'sha256': digest('Small/B.lean')}})
        write(self.lean / 'Small/B.lean', B_LATER)
        later = update_index(self.both, rows_b(B_LATER), {}, self.lean, 3)
        self.assertEqual(later['modules']['Small.B']['sha256'], digest('Small/B.lean'))
        self.assertEqual(later['modules']['Small.A'], self.both['modules']['Small.A'])

    def test_the_index_given_is_not_changed(self):
        before = copy.deepcopy(self.first)
        update_index(self.first, rows_b(), {'same|a|b': True}, self.lean, 2)
        self.assertEqual(self.first, before)

    def test_drop_modules(self):
        dropped = drop_modules(self.both, ['Small.B'])
        self.assertEqual(dropped['entries'], self.first['entries'])
        self.assertEqual(dropped['modules'], self.first['modules'])
        self.assertEqual(dropped['revision'], self.both['revision'])
        without_a = drop_modules(self.both, ['Small.A'])
        self.assertEqual(sorted(without_a['entries']), ['Small.doomed', 'Small.uses_field'])
        self.assertEqual(sorted(without_a['modules']), ['Small.B'])
        # What belonged to an entry of the dropped module goes with it.
        self.assertEqual({name for name, parent in without_a['aux'].items() if parent is not None}, set())
        self.assertEqual(drop_modules(self.both, []), self.both)


def entry(name, kind='theorem', uses=(), statement_uses=(), axioms=(), proof='complete', source=None):
    """An entry of the structural index, written by hand."""
    return {'name': name, 'kind': kind, 'module': 'Small.M', 'file': 'Small/M.lean', 'span': [1, 0, 2, 0],
            'source_sha': source or 'source-of-' + name, 'statement': name + ' : statement',
            'statement_hash': 'statement-of-' + name, 'prop': kind == 'theorem',
            'statement_uses': list(statement_uses), 'uses': list(uses), 'library': [], 'axioms': list(axioms),
            'lean_proof': proof if kind in ('theorem', 'def', 'opaque') else None}


def index_of(*entries):
    return {'revision': 1, 'modules': {}, 'entries': {e['name']: e for e in entries}, 'aux': {}, 'hidden': {},
            'pairs': {}}


class StatementDifferenceTests(unittest.TestCase):
    """Whether a statement, with every definition under it, is the same in two indexes (canon.statement_differences)."""

    def setUp(self):
        self.first = index_of(
            entry('S.base', 'def'), entry('S.shape', 'inductive'),
            entry('S.object', 'def', uses=['S.base', 'S.exists'], statement_uses=['S.shape']),
            entry('S.exists', statement_uses=['S.base'], uses=['S.lemma'], proof='sorry'),
            entry('S.lemma', proof='sorry'),
            entry('S.root', statement_uses=['S.object'], uses=['S.lemma'], proof='sorry'),
            entry('S.aside', 'def'))
        self.now = copy.deepcopy(self.first)

    def differences(self):
        return statement_differences(self.first, self.now, 'S.root')

    def test_a_canon_that_only_gained_proofs_states_the_same_root(self):
        self.now['entries']['S.root'].update(lean_proof='complete', source_sha='another proof', uses=['S.new'])
        self.now['entries']['S.exists'].update(lean_proof='complete', source_sha='another proof', uses=[])
        self.now['entries']['S.new'] = entry('S.new')
        self.assertEqual(self.differences(), [])

    def test_what_the_statement_does_not_reach_may_differ(self):
        self.now['entries']['S.aside'].update(source_sha='rewritten', statement_hash='restated')
        self.now['entries']['S.lemma'].update(statement_hash='restated')  # named by proofs only
        self.assertEqual(self.differences(), [])

    def test_a_changed_statement_of_the_root(self):
        self.now['entries']['S.root']['statement_hash'] = 'restated'
        self.assertEqual(self.differences(), ['the statement hash of S.root differs from the one in the first commit'])

    def test_a_changed_definition_under_the_statement(self):
        for name in ('S.object', 'S.base', 'S.shape'):  # named by the statement, by a body, by a type
            with self.subTest(name):
                self.now = copy.deepcopy(self.first)
                self.now['entries'][name]['source_sha'] = 'rewritten'
                self.assertEqual(self.differences(),
                                 [f'the text defining {name} differs from the version in the first commit'])

    def test_a_changed_statement_of_a_theorem_that_a_definition_names(self):
        self.now['entries']['S.exists']['statement_hash'] = 'restated'
        self.assertEqual(self.differences(), ['the statement hash of S.exists differs from the one in the first commit'])

    def test_a_declaration_under_the_statement_that_is_in_one_canon_only(self):
        del self.now['entries']['S.base']
        self.assertEqual(self.differences(),
                         ['S.base is part of the statement or its dependencies but is missing from the current canon'])
        self.now = copy.deepcopy(self.first)
        self.now['entries']['S.object']['uses'].append('S.instance')
        self.now['entries']['S.instance'] = entry('S.instance', 'def')
        self.assertEqual(self.differences(),
                         ['S.instance is part of the statement or its dependencies but is '
                          'missing from the first commit'])
        self.assertEqual(statement_differences(self.first, self.now, 'S.root', earlier=None),
                         ['S.instance is part of the statement or its dependencies but is missing from the earlier library'])

    def test_a_changed_kind(self):
        self.now['entries']['S.base']['kind'] = 'opaque'
        self.assertEqual(self.differences(), ['S.base was declared as def and is now declared as opaque'])

# --------------------------------------------------------------------------------------- the machine checks

ALLOWED = ['propext', 'Classical.choice', 'Quot.sound']
ODD_SUM_RECORD = record_text('The sum of the first n odd numbers, defined by recursion on n.', weight='unit')
UNTOUCHED = ('the record changes the written proof, "proves" or "refutes" of an element whose proof the candidate '
             'does not replace')


class CheckAppliedTests(unittest.TestCase):
    """Each refusal starts from one candidate that passes: it adds `Small.step` and replaces the proof of `Small.root`."""

    def setUp(self):
        self.old = index_of(entry('Small.oddSum', 'def'),
                            entry('Small.root', statement_uses=['Small.oddSum'], axioms=['sorryAx'], proof='sorry'))
        self.new = index_of(entry('Small.oddSum', 'def'),
                            entry('Small.step', statement_uses=['Small.oddSum']),
                            entry('Small.root', uses=['Small.step'], statement_uses=['Small.oddSum'], axioms=['sorryAx'],
                                  proof='sorry', source='second-source-of-Small.root'))
        self.change = {'replace': [{'declaration': 'Small.root', 'file': 'replace/root.lean', 'imports': []}], 'retire': []}
        self.records = {'Small/step': parse_record(STEP_RECORD), 'Small/root': parse_record(ROOT_RECORD)}
        # The records the canon has, as canon.read_record gives them.
        self.existing = {'Small.oddSum': parse_record(ODD_SUM_RECORD), 'Small.root': parse_record(OLD_ROOT_RECORD)}

    def check(self, organizer=False, in_place=()):
        # A declaration the candidate adds stands in a module of the candidate's own, unless a test
        # names it as one written into a module the canon already has.
        for name, item in self.new['entries'].items():
            if name not in self.old['entries'] and name not in in_place:
                item.update(module='Small.New', file='Small/New.lean')
        return check_applied(self.old, self.new, self.change, self.records, lambda name: self.existing.get(name),
                             ALLOWED, organizer=organizer)

    def test_a_declaration_added_to_a_module_the_canon_has(self):
        errors = self.check(in_place=('Small.step',))['errors']
        self.assertEqual(len(errors), 1, errors)
        self.assertRegex(errors[0], r'Small\.step is declared in Small\.M, an existing module\. '
                                    r'Use a new module for new declarations\.')

    def test_an_added_name_that_differs_from_another_only_in_case(self):
        self.add(entry('Small.Step'))
        self.records['Small/Step'] = parse_record(STEP_RECORD)
        errors = self.check()['errors']
        self.assertEqual(len(errors), 1, errors)
        self.assertRegex(errors[0], 'the names Small.Step, Small.step differ only in the case of their letters')

    def refused(self, message, organizer=False):
        errors = self.check(organizer)['errors']
        self.assertEqual(len(errors), 1, errors)
        self.assertRegex(errors[0], message)

    def add(self, *entries):
        for item in entries:
            self.new['entries'][item['name']] = item

    def test_a_clean_candidate(self):
        self.assertEqual(self.check(), {'added': ['Small.step'], 'replaced': ['Small.root'],
                                        'records': ['Small.root', 'Small.step'], 'errors': [],
                                        'statement_reports': [], 'retired': []})

    def test_a_candidate_that_changes_nothing(self):
        self.assertEqual(check_applied(self.old, self.old, {'replace': [], 'retire': []}, {}, lambda name: True, ALLOWED),
                         {'added': [], 'replaced': [], 'records': [], 'errors': [], 'statement_reports': [],
                          'retired': []})

    def test_a_statement_hash_changed_with_the_text_of_a_replacement(self):
        self.old['entries']['Small.root']['match_hash'] = self.new['entries']['Small.root']['match_hash'] = '0-7'
        self.new['entries']['Small.root'].update(statement_hash='another statement',
                                                 statement='Small.root : restated')
        result = self.check()
        self.assertEqual(result['statement_reports'], [])
        error, = result['errors']
        self.assertEqual(error, (
            'Small.root (theorem): the text of the declaration is changed, and its statement hash is '
            'statement-of-Small.root in the canon and another statement with this change. It stands in Small.M. '
            'The hash that leaves binder names out (match_hash) is the same in both. Statement as printed in the '
            'canon: `Small.root : statement`. Statement as printed with this change: `Small.root : restated`. '
            'A declaration keeps its statement under its name, binder names included, since the statement hash '
            'is taken with them. A different statement enters under a new name.'))
        # The term itself differs.
        self.new['entries']['Small.root']['match_hash'] = '0-8'
        self.refused(r'The hash that leaves binder names out \(match_hash\) differs as well\.')

    def test_a_statement_hash_changed_with_a_text_the_candidate_does_not_replace(self):
        self.new['entries']['Small.oddSum'].update(statement_hash='another statement', source_sha='edited')
        self.refused(r'Small\.oddSum \(def\): the text of the declaration is changed, and its statement hash is '
                     r'statement-of-Small\.oddSum in the canon and another statement with this change\. .* The hash '
                     r'that leaves binder names out \(match_hash\) is not recorded: the index keeps this hash for '
                     r'theorems only\. Lean prints the statement the same way in both: `Small\.oddSum : statement`\. '
                     r'A declaration keeps its statement under its name')

    def reported(self, name, **more):
        """The report of the one declaration whose unchanged text has another statement hash after the change."""
        before, after = self.old['entries'][name], self.new['entries'][name]
        return {'declaration': name, 'kind': after['kind'], 'module_before': before['module'],
                'module_after': after['module'], 'source_text': 'unchanged',
                'statement_before': before['statement'], 'statement_after': after['statement'],
                'statement_hash_before': before['statement_hash'], 'statement_hash_after': after['statement_hash'],
                **more}

    def test_a_statement_hash_that_changes_although_the_text_is_unchanged_is_reported(self):
        # The candidate did not touch the declaration. Something it brought into the scope of the declaration's
        # module made Lean read the same text otherwise, or name a binder otherwise, which shows when that module
        # is extracted again. The candidate is not refused for it.
        self.old['entries']['Small.lemma'] = entry('Small.lemma')
        self.add(entry('Small.lemma'))
        self.existing['Small.lemma'] = parse_record(STEP_RECORD)
        for name, hashes, said in (
                ('Small.lemma', ('0-7', '0-7'), 'same'), ('Small.lemma', ('0-7', '0-8'), 'different'),
                ('Small.lemma', (None, '0-8'), "not recorded: the canon's index entry has none"),
                ('Small.oddSum', (None, None), 'not recorded: the index keeps this hash for theorems only')):
            with self.subTest(name=name, said=said):
                old, new = copy.deepcopy(self.old), copy.deepcopy(self.new)
                for index, value in zip((self.old, self.new), hashes):
                    if value:
                        index['entries'][name]['match_hash'] = value
                self.new['entries'][name]['statement_hash'] = 'another statement'
                result = self.check()
                self.assertEqual(result['errors'], [])
                self.assertEqual(result['statement_reports'], [self.reported(name, match_hash=said)])
                self.assertEqual(result['added'], ['Small.step'])
                self.old, self.new = old, new

    def test_a_reported_declaration_is_still_checked_for_what_its_proof_and_its_body_name(self):
        # A theorem the candidate does not replace, of which Lean made another proof as well.
        self.old['entries']['Small.user'] = entry('Small.user', uses=['Small.root'], axioms=['sorryAx'])
        self.add(entry('Small.user', uses=['Small.root', 'Small.step'], axioms=['sorryAx']))
        self.new['entries']['Small.user']['statement_hash'] = 'another statement'
        result = self.check()
        self.assertEqual([report['declaration'] for report in result['statement_reports']], ['Small.user'])
        error, = result['errors']
        self.assertRegex(error, r'The source of Small\.user is unchanged\. Lean now reports different dependencies')
        # A definition whose body names another declaration now.
        self.new['entries']['Small.user']['uses'] = ['Small.root']
        self.new['entries']['Small.oddSum'].update(statement_hash='another statement', uses=['Small.step'])
        result = self.check()
        self.assertEqual([report['declaration'] for report in result['statement_reports']],
                         ['Small.oddSum', 'Small.user'])
        error, = result['errors']
        self.assertRegex(error, r'The dependencies of the definition Small\.oddSum changed\. '
                                r'Dependencies added — Small\.step\.')

    def test_a_statement_hash_under_the_root_s_statement_stays_fixed(self):
        # The root and what its statement rests on, here the definition its statement names.
        self.old['entries']['Small.lemma'] = entry('Small.lemma', statement_uses=['Small.oddSum'])
        self.add(entry('Small.lemma', statement_uses=['Small.oddSum']))
        self.existing['Small.lemma'] = parse_record(STEP_RECORD)
        self.change['replace'] = []
        self.new['entries']['Small.root'] = copy.deepcopy(self.old['entries']['Small.root'])
        self.add(entry('Small.step', uses=['Small.root'], statement_uses=['Small.oddSum']))

        def check(name):
            self.new['entries'][name]['statement_hash'] = 'another statement'
            for item in self.new['entries'].values():
                if item['name'] == 'Small.step':
                    item.update(module='Small.New', file='Small/New.lean')
            return check_applied(self.old, self.new, self.change, self.records, lambda name: self.existing.get(name),
                                 ALLOWED, root='Small.root')

        self.records = {'Small/step': parse_record(STEP_RECORD)}
        for name, why in (('Small.root', r'Small\.root is the root\.'),
                          ('Small.oddSum', r'The statement of the root Small\.root rests on Small\.oddSum\.')):
            with self.subTest(name):
                saved = copy.deepcopy(self.new)
                result = check(name)
                self.assertEqual(result['statement_reports'], [])
                error, = result['errors']
                self.assertRegex(error, rf'^{re.escape(name)} \((theorem|def)\): the text of the declaration is '
                                        r'unchanged, and its statement hash is ')
                self.assertRegex(error, r'statement`\. ' + why + ' The instance keeps the root as it was posed, and the comparisons '
                                        'that guard it are made by this hash, so the statement hash of the root '
                                        'and of every declaration its statement rests on has to stay the one the '
                                        r'canon holds\.$')
                self.new = saved
        # A theorem that only shares a definition with the root is reported like any other.
        result = check('Small.lemma')
        self.assertEqual(result['errors'], [])
        self.assertEqual([report['declaration'] for report in result['statement_reports']], ['Small.lemma'])

    def test_a_changed_kind(self):
        self.new['entries']['Small.oddSum']['kind'] = 'opaque'
        self.refused(r'^Small\.oddSum is declared as def in the canon and as opaque with this change\. '
                     r'A declaration keeps its kind under its name\.$')

    def test_a_source_changed_without_a_replacement(self):
        self.new['entries']['Small.oddSum']['source_sha'] = 'edited'
        self.refused('the source of Small.oddSum changed although the candidate does not replace it')

    def test_a_proof_lean_made_anew_from_an_unchanged_text(self):
        # The candidate did not touch `Small.user`. Something it brought into the scope of its module made a tactic
        # of the proof find another lemma, which shows when that module is extracted again.
        self.old['entries']['Small.user'] = entry('Small.user', uses=['Small.root'], axioms=['sorryAx'])
        self.add(entry('Small.user', uses=['Small.root', 'Small.step'], axioms=['sorryAx']))
        self.refused(r'The source of Small\.user is unchanged\. Lean now reports different dependencies or '
                     r'a different completion status for its proof\. Dependencies added — Small\.step\. '
                     r'An added import can change what a tactic finds\.')
        # Its proof left open, with the same dependencies.
        self.new['entries']['Small.user'].update(uses=['Small.root'], lean_proof='sorry')
        self.refused(r'completion status for its proof\. Lean proof in the canon — complete\. With this change — '
                     r'open, with sorry\. An added import')

    def test_a_proof_proved_in_lean_from_the_allowed_axioms_gives_way_only_to_another_such_proof(self):
        # The root is proved in Lean from the allowed axioms, and the candidate puts a written proof in its place.
        self.old['entries']['Small.root'].update(axioms=[], lean_proof='complete')
        self.refused('Small.root is proved in Lean from the allowed axioms, and its new proof is not: Lean reports '
                     'sorryAx for it')
        # An unfinished auxiliary can count against completeness without occurring in the term.
        self.new['entries']['Small.root']['axioms'] = []
        error, = self.check()['errors']
        self.assertIn('the reported axioms omit sorryAx', error)
        self.assertNotIn('Lean reports sorryAx', error)
        # A new proof that Lean proves from the allowed axioms as well takes its place.
        self.new['entries']['Small.root'].update(axioms=['propext'], lean_proof='complete')
        self.assertEqual(self.check()['errors'], [])

    def test_a_replacement_takes_from_no_other_theorem_its_proof_in_lean_from_the_allowed_axioms(self):
        # The old proof of the root ends in sorry only in an auxiliary that its own term does not reach, so the
        # root is not proved in Lean from the allowed axioms, and `Small.user`, which uses the root, is. The new
        # written proof of the root ends in sorry in its own term, and Lean reports that for `Small.user` too.
        self.old['entries']['Small.root']['axioms'] = []
        self.old['entries']['Small.user'] = entry('Small.user', uses=['Small.root'])
        self.add(entry('Small.user', uses=['Small.root'], axioms=['sorryAx']))
        self.refused('Lean proves Small.user from the allowed axioms now and would not with this change: its proof '
                     'reaches the new proof of Small.root, which fails the same check')

    def test_a_name_of_the_canon_that_a_new_module_declares_again_is_refused_as_that(self):
        # Two candidates were prepared against the same canon and each declared `Small.step` in a module of its
        # own; the other one was published first. The index after this candidate places the name in its module.
        # The refusal names that one fault, whatever else differs between the two declarations and their records.
        self.untouched_base()
        self.new['entries']['Small.step'].update(module='Small.New', file='Small/New.lean', source_sha='another proof')
        self.records['Small/step'] = parse_record(record_text('Passing from n to n + 1.', proof='By induction instead.'))
        self.refused(r'Small\.step is declared in Small\.New but already exists in Small\.M')

    def test_a_definition_replaced_in_place(self):
        self.change['replace'].append({'declaration': 'Small.oddSum', 'file': 'replace/oddSum.lean', 'imports': []})
        self.refused('Small.oddSum is a definition; a definition is not replaced in place')
        self.new['entries']['Small.oddSum']['source_sha'] = 'edited'
        result = self.check()
        self.assertEqual(len(result['errors']), 1, result['errors'])
        self.assertRegex(result['errors'][0], 'Small.oddSum is a definition; a definition is not replaced in place')

    def test_a_declaration_that_disappeared(self):
        del self.new['entries']['Small.oddSum']
        self.refused('declarations disappeared from the canon: Small.oddSum')

    def test_an_added_declaration_without_a_record(self):
        del self.records['Small/step']
        self.refused(r'Small.step has no record; write records/Small/step\.md')
        self.assertEqual(self.check()['added'], ['Small.step'])

    def test_the_record_of_an_added_declaration_with_an_encoded_name(self):
        self.add(entry('Small.aux'))
        self.refused(r'Small.aux has no record; write records/Small/aux%\.md')
        self.records['Small/aux%'] = parse_record(STEP_RECORD)
        self.assertEqual(self.check()['errors'], [])
        self.assertIn('Small.aux', self.check()['records'])

    def test_a_record_that_belongs_to_no_declaration(self):
        self.records['Small/ghost'] = parse_record(STEP_RECORD)
        self.refused(r'records/Small/ghost\.md belongs to no declaration of the canon')

    def test_a_record_for_a_declaration_the_candidate_does_not_touch(self):
        # A record can be replaced by itself (design 4.4).
        self.records['Small/oddSum'] = parse_record(record_text('The sum of the first n odd numbers.', weight='unit'))
        result = self.check()
        self.assertEqual((result['errors'], result['records']), ([], ['Small.oddSum', 'Small.root', 'Small.step']))

    def untouched_base(self):
        """The canon already has `Small.step` with a written proof; the candidate replaces the root only."""
        self.old['entries']['Small.step'] = copy.deepcopy(self.new['entries']['Small.step'])
        self.existing['Small.step'] = parse_record(record_text('Passing from n to n + 1.', proof='By unfolding the sum.'))
        self.records['Small/step'] = copy.deepcopy(self.existing['Small.step'])

    def test_the_record_of_an_untouched_element_may_change_outside_its_proof(self):
        self.untouched_base()
        self.assertEqual(self.check()['errors'], [])
        self.records['Small/step'] = parse_record(
            record_text('Passing from n to n + 1 adds 2n + 1.', weight='unit', short='next odd number', source='knuth1997',
                        statement='For every n, the next sum is the sum plus 2n + 1.', proof='\nBy unfolding the sum.\n')
            + '\n## Explanation\n\nThe recursion of the definition, read as a statement.\n')
        result = self.check()
        self.assertEqual((result['errors'], result['added'], result['records']), ([], [], ['Small.root', 'Small.step']))

    def test_the_record_of_an_untouched_element_may_not_change_its_written_proof(self):
        self.untouched_base()
        self.records['Small/step'] = parse_record(record_text('Passing from n to n + 1.', proof='By induction instead.'))
        self.refused('Small.step: ' + UNTOUCHED + r'\. List the declaration in "replace"')

    def test_the_record_of_an_untouched_element_may_not_drop_or_gain_a_written_proof(self):
        self.untouched_base()
        self.records['Small/step'] = parse_record(record_text('Passing from n to n + 1.'))
        self.refused('Small.step: ' + UNTOUCHED)
        self.untouched_base()
        self.records['Small/oddSum'] = parse_record(ODD_SUM_RECORD + '\n## Proof\n\nA proof where the canon has none.\n')
        self.refused('Small.oddSum: ' + UNTOUCHED)

    def test_the_record_of_an_untouched_element_may_not_change_proves_or_refutes(self):
        for key in ('proves', 'refutes'):
            with self.subTest(key):
                self.untouched_base()
                self.records['Small/step'] = parse_record(record_text('Passing from n to n + 1.', proof='By unfolding the sum.',
                                                                      **{key: 'Small.root'}))
                # Lean confirmed the claim, so that the changed record is the candidate's only fault.
                self.new['pairs'] = {('same' if key == 'proves' else 'negation') + '|Small.step|Small.root': True}
                self.refused('Small.step: ' + UNTOUCHED)
                # The other direction: the canon's record makes the claim and the candidate's drops it.
                self.existing['Small.step'], self.records['Small/step'] = self.records['Small/step'], self.existing['Small.step']
                self.refused('Small.step: ' + UNTOUCHED)

    def test_the_record_of_a_replaced_declaration_may_change_its_written_proof(self):
        # The clean candidate itself: the canon's record of the root has no proof, the candidate's has one.
        self.assertNotIn('Proof', self.existing['Small.root']['sections'])
        self.assertIn('Proof', self.records['Small/root']['sections'])
        self.assertEqual(self.check()['errors'], [])
        self.change['replace'] = []
        self.new['entries']['Small.root'] = copy.deepcopy(self.old['entries']['Small.root'])
        self.refused('Small.root: ' + UNTOUCHED)

    def test_an_added_axiom(self):
        self.add(entry('Small.assumed', 'axiom'))
        self.records['Small/assumed'] = parse_record(STEP_RECORD)
        self.refused('Small.assumed is declared as an axiom')

    def test_an_axiom_that_is_no_element(self):
        # `private axiom shortcut` in the module the candidate adds is no entry, and it is refused as an entry is.
        shortcut = {'module': 'Small.New', 'user': 'Small.shortcut', 'axiom': True, 'generated': False,
                    'uses': [], 'library': [], 'sorry': False}
        self.new['hidden'] = {'_private.Small.New.0.Small.shortcut': shortcut}
        self.refused('Small.shortcut is declared as an axiom in Small.New; state it as a theorem')
        # One the canon already had is not this candidate's to answer for.
        self.old['hidden'] = dict(self.new['hidden'])
        self.assertEqual(self.check()['errors'], [])
        # One that Lean generated, as native_decide does, is not refused. What rests on it is not formal.
        generated = '_private.Small.New.0.Small.step._native.native_decide.ax_1_1'
        self.new['hidden'] = {generated: {**shortcut, 'user': 'Small.step._native.native_decide.ax_1_1', 'generated': True}}
        self.assertEqual(self.check()['errors'], [])
        # An auxiliary that is no axiom is never refused for being hidden.
        self.new['hidden'] = {'Small._aid.step': {**shortcut, 'user': 'Small._aid.step', 'axiom': False}}
        self.assertEqual(self.check()['errors'], [])

    def test_an_added_definition_with_sorry(self):
        for kind in ('def', 'opaque'):
            with self.subTest(kind):
                self.add(entry('Small.partial', kind, axioms=['sorryAx'], proof='sorry'))
                self.records['Small/partial'] = parse_record(STEP_RECORD)
                self.refused('the definition Small.partial contains sorry')

    def test_an_organizer_preserves_dependencies_inside_definitions_across_transfers(self):
        self.organizer_base()
        self.old['entries']['Small.value'] = entry('Small.value', 'def', uses=['Small.root_alt'])
        self.add(entry('Small.value', 'def', uses=['Small.root']))
        self.assertEqual(self.check(organizer=True)['errors'], [])
        self.new['entries']['Small.value']['uses'] = ['Small.step']
        self.refused(r'The dependencies of the definition Small\.value changed\. Dependencies added — Small\.step\. '
                     r'Dependencies removed — Small\.root\. Check which lemma or instance Lean selected after the '
                     r'change to the imports\. The body of a definition is part of every statement built on it, so '
                     r'the definition has to keep the dependencies it has in the canon\.$', organizer=True)

    def test_an_added_definition_that_is_complete(self):
        self.add(entry('Small.total', 'def'))
        self.records['Small/total'] = parse_record(STEP_RECORD)
        self.assertEqual(self.check()['errors'], [])

    def test_proves_that_names_no_declaration(self):
        self.records['Small/step'] = parse_record(record_text('Another proof.', proves='Small.absent'))
        self.refused('Small.step: "proves: Small.absent" names no declaration of the canon')

    def test_proves_that_lean_did_not_confirm(self):
        self.records['Small/step'] = parse_record(record_text('Another proof.', proves='Small.root'))
        self.refused('Small.step: Lean did not confirm that its statement is the statement of Small.root')
        self.new['pairs'] = {'same|Small.step|Small.root': False}
        self.refused('Small.step: Lean did not confirm that its statement is the statement of Small.root')
        self.new['pairs'] = {'negation|Small.step|Small.root': True, 'same|Small.root|Small.step': True}
        self.refused('Small.step: Lean did not confirm that its statement is the statement of Small.root')

    def test_a_reported_pair_is_checked_when_the_candidate_carries_the_claim(self):
        self.old['entries']['Small.alt'] = entry('Small.alt')
        self.add(entry('Small.alt'))
        self.new['entries']['Small.alt']['statement_hash'] = 'another hash'
        self.existing['Small.alt'] = parse_record(record_text('Another proof.', proves='Small.root'))
        key = 'same|Small.alt|Small.root'
        self.old['pairs'][key] = True
        self.new['pairs'][key] = False
        self.assertEqual(self.check()['errors'], [])
        self.records['Small/alt'] = self.existing['Small.alt']
        checked = self.check()
        self.assertEqual(checked['errors'],
                         ['Small.alt: Lean did not confirm that its statement is the statement of Small.root'])
        report, = checked['statement_reports']
        self.assertEqual(report['declaration'], 'Small.alt')

    def test_proves_that_lean_confirmed(self):
        self.records['Small/step'] = parse_record(record_text('Another proof.', proves='Small.root'))
        self.new['pairs'] = {'same|Small.step|Small.root': True}
        self.assertEqual(self.check()['errors'], [])

    def test_refutes_that_lean_did_not_confirm(self):
        self.records['Small/step'] = parse_record(record_text('A counterexample.', refutes='Small.root'))
        self.refused('Small.step: Lean did not confirm that its statement is the negation of the statement of Small.root')
        self.new['pairs'] = {'same|Small.step|Small.root': True}
        self.refused('the negation of the statement of Small.root')

    def test_refutes_that_lean_confirmed(self):
        self.records['Small/step'] = parse_record(record_text('A counterexample.', refutes='Small.root'))
        self.new['pairs'] = {'negation|Small.step|Small.root': True}
        self.assertEqual(self.check()['errors'], [])

    def test_refutes_that_names_no_declaration(self):
        self.records['Small/step'] = parse_record(record_text('A counterexample.', refutes='Small.absent'))
        self.refused('Small.step: "refutes: Small.absent" names no declaration of the canon')

    def test_proves_and_refutes_relate_two_theorems(self):
        # A definition has no standing, so a claim is refused when either end of it is one, even where Lean
        # confirms the pair: a `def` can state a proposition, or its negation, as a theorem does.
        self.add(entry('Small.total', 'def'))
        for key, kind in (('proves', 'same'), ('refutes', 'negation')):
            for claimant, target, definition in (('Small.step', 'Small.oddSum', 'Small.oddSum'),
                                                 ('Small.total', 'Small.root', 'Small.total')):
                with self.subTest(key=key, claimant=claimant):
                    self.records['Small/step'] = parse_record(STEP_RECORD)
                    self.records['Small/total'] = parse_record(STEP_RECORD)
                    self.records[name_path(claimant)] = parse_record(record_text('A claim.', **{key: target}))
                    self.new['pairs'] = {f'{kind}|{claimant}|{target}': True}
                    self.refused(f'{claimant}: "{key}: {target}" relates two theorems, '
                                 f'and {definition} is declared as def')

    def test_a_replaced_declaration_without_any_record(self):
        del self.records['Small/root']
        del self.existing['Small.root']
        self.refused(r'Small.root has no record; write records/Small/root\.md')

    def test_a_replaced_declaration_keeps_the_record_the_canon_has(self):
        # A formalizer's peer replaces the proof and may leave the record as it is.
        del self.records['Small/root']
        result = self.check()
        self.assertEqual((result['errors'], result['replaced'], result['records']), ([], ['Small.root'], ['Small.step']))

    def test_a_peer_may_add_a_statement_without_a_lean_proof(self):
        self.add(entry('Small.step', proof='sorry', axioms=['sorryAx']))
        self.assertEqual(self.check()['errors'], [])

    # -- the organizer -------------------------------------------------------------------------------------

    def organizer_base(self, written=None):
        """An alternative proof of the root, entered earlier in a later module, that an organizer moves under the root."""
        self.old = index_of(entry('Small.oddSum', 'def'), entry('Small.step', statement_uses=['Small.oddSum']),
                            entry('Small.root', statement_uses=['Small.oddSum'], axioms=['sorryAx'], proof='sorry'),
                            entry('Small.root_alt', uses=['Small.step'], statement_uses=['Small.oddSum']))
        self.new = index_of(entry('Small.oddSum', 'def'), entry('Small.step', statement_uses=['Small.oddSum']),
                            entry('Small.root', uses=['Small.step'], statement_uses=['Small.oddSum'],
                                  source='moved-source-of-Small.root'))
        self.change = {'replace': [], 'retire': [{'alternative': 'Small.root_alt', 'into': 'Small.root',
                                                  'reason': 'The proof now stands under the statement.'}]}
        self.records = {}
        self.existing = {'Small.oddSum': parse_record(ODD_SUM_RECORD), 'Small.step': parse_record(STEP_RECORD),
                         'Small.root': parse_record(OLD_ROOT_RECORD),
                         'Small.root_alt': parse_record(record_text('Another proof of the root.', proves='Small.root',
                                                                    proof=written))}

    def test_an_organizer_adds_a_theorem_proved_from_the_allowed_axioms(self):
        self.old, self.change = copy.deepcopy(self.new), {'replace': [], 'retire': []}
        self.add(entry('Small.agree', uses=['Small.step'], axioms=['propext', 'Quot.sound']))
        self.records = {'Small/agree': parse_record(STEP_RECORD)}
        self.assertEqual(self.check(organizer=True), {'added': ['Small.agree'], 'replaced': [], 'records': ['Small.agree'],
                                                      'errors': [], 'statement_reports': [], 'retired': []})

    def test_an_organizer_theorem_with_sorry_is_refused(self):
        self.old, self.change = copy.deepcopy(self.new), {'replace': [], 'retire': []}
        self.add(entry('Small.agree', axioms=['sorryAx'], proof='sorry'))
        self.records = {'Small/agree': parse_record(STEP_RECORD)}
        self.refused('Small.agree is not proved in Lean from the allowed axioms: sorryAx', organizer=True)
        self.assertEqual(self.check(organizer=False)['errors'], [])  # a peer may leave a proof open

    def test_an_organizer_theorem_that_rests_on_an_open_proof_is_refused(self):
        self.old, self.change = copy.deepcopy(self.new), {'replace': [], 'retire': []}
        # Complete in itself; the root's proof ends in sorry, and Lean reports that for what names the root.
        self.add(entry('Small.agree', uses=['Small.root'], axioms=['sorryAx']))
        self.records = {'Small/agree': parse_record(STEP_RECORD)}
        self.refused('Small.agree is not proved in Lean from the allowed axioms: sorryAx', organizer=True)

    def test_an_organizer_theorem_from_another_axiom_is_refused(self):
        self.old, self.change = copy.deepcopy(self.new), {'replace': [], 'retire': []}
        self.add(entry('Small.agree', axioms=['propext', 'Lean.ofReduceBool']))
        self.records = {'Small/agree': parse_record(STEP_RECORD)}
        self.refused('Small.agree is not proved in Lean from the allowed axioms: Lean.ofReduceBool', organizer=True)

    def test_a_valid_retirement(self):
        self.organizer_base()
        self.assertEqual(self.check(organizer=True), {
            'added': [], 'replaced': [], 'records': [], 'errors': [], 'statement_reports': [],
            'retired': [{'alternative': 'Small.root_alt', 'into': 'Small.root'}]})

    def test_a_retirement_whose_alternative_is_still_there(self):
        self.organizer_base()
        self.add(self.old['entries']['Small.root_alt'])
        self.refused(r'To retire Small\.root_alt into Small\.root, remove the alternative declaration '
                     'and keep the original one', organizer=True)

    def test_a_retirement_whose_statement_is_gone(self):
        self.organizer_base()
        del self.new['entries']['Small.root']
        errors = self.check(organizer=True)['errors']
        self.assertTrue(any(re.search(r'To retire Small\.root_alt into Small\.root, remove the alternative '
                                      'declaration and keep the original one', e) for e in errors), errors)
        self.assertTrue(any(re.search('declarations disappeared from the canon: Small.root$', e) for e in errors), errors)

    def test_a_retirement_that_changed_what_the_proof_names(self):
        self.organizer_base()
        self.new['entries']['Small.root']['uses'] = []
        self.refused(r'Transferring the proof of Small\.root_alt to Small\.root changes its dependencies '
                     r'or whether it is complete in Lean\. Dependencies removed — Small\.step\. The proof that '
                     r'stands under Small\.root after the transfer has to be the proof of Small\.root_alt, with '
                     r'the same dependencies and the same completeness\.$', organizer=True)

    def test_a_retirement_that_left_the_proof_open(self):
        self.organizer_base()
        self.new['entries']['Small.root'].update(lean_proof='sorry', axioms=['sorryAx'])
        errors = self.check(organizer=True)['errors']
        self.assertTrue(any(re.search(r'Transferring the proof of Small\.root_alt to Small\.root changes its '
                                      r'dependencies or whether it is complete in Lean\. Lean proof in the canon — '
                                      r'complete\. With this change — open, with sorry\.', e)
                            for e in errors), errors)

    def test_a_retirement_that_takes_from_the_statement_s_own_declaration_its_proof_from_the_allowed_axioms(self):
        # The root's own proof is proved in Lean from the allowed axioms. The alternative's proof is complete in Lean
        # and rests on an open proof, so under the root's name it would take that from every proof using the root.
        self.organizer_base()
        self.old['entries']['Small.root'].update(lean_proof='complete', axioms=[])
        self.old['entries']['Small.root_alt']['axioms'] = ['sorryAx']
        self.new['entries']['Small.root']['axioms'] = ['sorryAx']
        self.refused('Small.root is proved in Lean from the allowed axioms, and its new proof is not: Lean reports '
                     'sorryAx for it', organizer=True)

    def test_a_retired_written_proof_needs_its_text_in_the_record_of_the_statement(self):
        # The alternative's proof was written in its record and ended in sorry in Lean. Under the
        # statement's own name it has a standing only if the statement's record carries the text.
        self.organizer_base(written='By induction on $n$.')
        self.old['entries']['Small.root_alt'].update(lean_proof='sorry', axioms=['sorryAx'])
        self.new['entries']['Small.root'].update(lean_proof='sorry', axioms=['sorryAx'])
        self.refused('after retiring Small.root_alt, the record of Small.root needs the written proof that stood '
                     'in the record of the retired declaration', organizer=True)
        self.records['Small/root'] = parse_record(ROOT_RECORD)
        self.assertIn('## Proof', ROOT_RECORD)
        self.refused('after retiring Small.root_alt, the record of Small.root needs the written proof', organizer=True)
        self.records['Small/root']['sections']['Proof'] = self.existing['Small.root_alt']['sections']['Proof']
        self.assertEqual(self.check(organizer=True)['errors'], [])

    def test_a_complete_transfer_drops_the_displaced_argument_and_keeps_the_destination_links(self):
        self.organizer_base()
        self.existing['Small.root'] = parse_record(ROOT_RECORD)
        self.refused('after retiring Small.root_alt', organizer=True)
        self.records['Small/root'] = parse_record(OLD_ROOT_RECORD)
        self.assertEqual(self.check(organizer=True)['errors'], [])
        self.records['Small/root']['meta']['proves'] = 'Small.root'
        self.new['pairs']['same|Small.root|Small.root'] = True
        self.refused('Keep the original proves and refutes fields', organizer=True)

    def test_a_retired_written_proof_is_carried_by_the_change_where_the_statement_has_a_written_proof_of_its_own(self):
        # The record the canon has for the statement holds a written proof already: that of the proof the
        # retirement displaces. Left there, it would stand under the verdict that moves with the retired proof,
        # so the change carries the record of the statement, with the written proof of the retired declaration.
        self.organizer_base(written='By induction on $n$.')
        self.old['entries']['Small.root_alt'].update(lean_proof='sorry', axioms=['sorryAx'])
        self.new['entries']['Small.root'].update(lean_proof='sorry', axioms=['sorryAx'])
        self.existing['Small.root'] = parse_record(ROOT_RECORD)
        self.refused('after retiring Small.root_alt, the record of Small.root needs the written proof that stood '
                     'in the record of the retired declaration', organizer=True)
        self.records['Small/root'] = parse_record(record_text('The sum of the first n odd numbers equals n times n.',
                                                              weight='unit', proof='By induction on $n$.'))
        self.assertEqual(self.check(organizer=True)['errors'], [])

    def test_a_retirement_of_a_proof_that_named_the_statement(self):
        # The alternative derived the statement through the statement's own declaration and a step; under the
        # statement's name the proof names the step alone.
        self.organizer_base()
        self.old['entries']['Small.root_alt']['uses'] = ['Small.root', 'Small.step']
        self.assertEqual(self.check(organizer=True)['errors'], [])

    def test_a_retirement_of_a_proof_that_named_another_retired_declaration(self):
        # Two alternatives are retired by one change, and the proof of the first named the second. Under the
        # statement's own name it names the statement the second was retired into.
        self.organizer_base()
        self.old['entries']['Small.step_alt'] = entry('Small.step_alt', statement_uses=['Small.oddSum'])
        self.old['entries']['Small.root_alt']['uses'] = ['Small.step_alt']
        self.new['entries']['Small.step']['source_sha'] = 'moved-source-of-Small.step'
        self.change['retire'].append({'alternative': 'Small.step_alt', 'into': 'Small.step',
                                      'reason': 'The proof now stands under the statement.'})
        self.assertEqual(self.check(organizer=True)['errors'], [])

    def test_only_an_organizer_retires(self):
        self.organizer_base()
        result = self.check(organizer=False)
        self.assertEqual(result['retired'], [])
        self.assertTrue(any('declarations disappeared from the canon: Small.root_alt' in e for e in result['errors']),
                        result['errors'])

    def test_a_rearrangement_keeps_every_statement(self):
        self.organizer_base()
        moved = self.new['entries']['Small.step']
        moved.update(module='Small.Later', file='Small/Later.lean', span=[9, 0, 11, 5])
        self.assertEqual(self.check(organizer=True)['errors'], [])
        # A moved declaration whose statement hash changed is reported to the organizer with both modules.
        moved['statement_hash'] = 'another statement'
        result = self.check(organizer=True)
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['statement_reports'], [self.reported(
            'Small.step', match_hash="not recorded: the canon's index entry has none")])
        self.assertEqual((result['statement_reports'][0]['module_before'], result['statement_reports'][0]['module_after']),
                         ('Small.M', 'Small.Later'))

    def test_a_rearrangement_does_not_rewrite_a_definition(self):
        self.organizer_base()
        self.new['entries']['Small.oddSum'].update(module='Small.Later', file='Small/Later.lean', source_sha='rewritten')
        self.refused('the text of the definition Small.oddSum changed; a rearrangement moves a definition and does '
                     'not rewrite it', organizer=True)

    def test_a_rearrangement_does_not_change_whether_a_proof_is_complete(self):
        self.organizer_base()
        self.new['entries']['Small.step'].update(lean_proof='sorry', axioms=['sorryAx'])
        self.refused(r'The dependencies of Small\.step or the completeness of its Lean proof changed\. Lean proof in '
                     r'the canon — complete\. With this change — open, with sorry\. A rearrangement leaves each '
                     r'argument as the canon has it\. It can redirect references to a retired proof or to a private '
                     r'theorem this change makes public$', organizer=True)

    def test_a_rearrangement_does_not_change_what_a_proof_names(self):
        for uses in (['Small.oddSum'], ['Small.root']):
            with self.subTest(uses=uses):
                self.organizer_base()
                self.new['entries']['Small.step']['uses'] = uses
                self.refused(r'The dependencies of Small\.step or the completeness of its Lean proof changed',
                             organizer=True)

    def test_a_reference_to_a_retired_declaration_becomes_one_to_its_statement(self):
        self.organizer_base()
        self.old['entries']['Small.user'] = entry('Small.user', uses=['Small.root_alt', 'Small.step'])
        self.add(entry('Small.user', uses=['Small.root', 'Small.step'], source='source-with-the-reference-turned'))
        self.existing['Small.user'] = parse_record(STEP_RECORD)
        self.assertEqual(self.check(organizer=True)['errors'], [])
        # Turned into a reference to anything else, the proof was changed.
        self.new['entries']['Small.user']['uses'] = ['Small.step']
        self.refused(r'The dependencies of Small\.user or the completeness of its Lean proof changed\. '
                     r'Dependencies removed — Small\.root\. A rearrangement', organizer=True)

    def test_an_organizer_does_not_change_the_written_proof_of_a_declaration_it_names_in_replace(self):
        # An organizer names a declaration in "replace" to turn a reference to a retired declaration. No review
        # reads its change, so the record it carries for that declaration keeps the written proof the canon has,
        # as the record of an element it does not name does.
        self.organizer_base()
        self.old['entries']['Small.user'] = entry('Small.user', uses=['Small.root_alt', 'Small.step'])
        self.add(entry('Small.user', uses=['Small.root', 'Small.step'], source='source-with-the-reference-turned'))
        self.existing['Small.user'] = parse_record(record_text('A user of the root.', proof='From the root and the step.'))
        self.change['replace'] = [{'declaration': 'Small.user', 'file': 'replace/user.lean', 'imports': []}]
        self.records = {'Small/user': parse_record(record_text('A user of the root.', proof='A proof nobody reviewed.'))}
        self.refused('Small.user: ' + UNTOUCHED + r'\. An organizer can use "replace" only to redirect references',
                     organizer=True)
        # With the written proof the canon has, the record is carried, here with another self-description.
        self.records = {'Small/user': parse_record(record_text('What follows from the root and the step.',
                                                               proof='From the root and the step.'))}
        self.assertEqual(self.check(organizer=True)['errors'], [])

    def test_an_organizer_change_without_a_retirement_leaves_every_proof_as_it_was(self):
        self.old, self.change = copy.deepcopy(self.new), {'replace': [], 'retire': []}
        self.add(entry('Small.agree', uses=['Small.oddSum']))
        self.records = {'Small/agree': parse_record(STEP_RECORD)}
        self.assertEqual(self.check(organizer=True)['errors'], [])
        # A theorem the change adds may take the place of a private declaration in a proof only where the proof
        # then rests on what it rested on before; this one rests on Small.oddSum, which the proof of step did not.
        self.new['entries']['Small.step']['uses'] = ['Small.agree']
        self.refused(r'The dependencies of Small\.step or the completeness of its Lean proof changed', organizer=True)

    def promotion(self):
        """The canon has a private theorem `Small.lift` in Small.M, folded into the proof of Small.user; the organizer
        makes it public where it stands, under its name, and the proof of Small.user names it from then on."""
        self.old = index_of(entry('Small.oddSum', 'def'),
                            entry('Small.user', uses=['Small.oddSum'], statement_uses=['Small.oddSum']))
        self.old['hidden']['_private.Small.M.0.Small.lift'] = {
            'module': 'Small.M', 'user': 'Small.lift', 'axiom': False, 'generated': False, 'uses': ['Small.oddSum'],
            'library': [], 'sorry': False}
        self.new = index_of(entry('Small.oddSum', 'def'),
                            entry('Small.lift', statement_uses=['Small.oddSum'], source='aux made public'),
                            entry('Small.user', uses=['Small.lift'], statement_uses=['Small.oddSum']))
        self.change, self.records = {'replace': [], 'retire': []}, {'Small/lift': parse_record(STEP_RECORD)}
        self.existing = {'Small.oddSum': parse_record(ODD_SUM_RECORD)}

    def test_an_organizer_makes_a_private_theorem_public_where_it_stands(self):
        self.promotion()
        self.assertEqual(self.check(organizer=True, in_place=('Small.lift',)),
                         {'added': ['Small.lift'], 'replaced': [], 'records': ['Small.lift'], 'errors': [],
                          'statement_reports': [], 'retired': []})
        # Under another name it is a new declaration in a module the canon has.
        self.old['hidden']['_private.Small.M.0.Small.lift']['user'] = 'Small.other'
        errors = self.check(organizer=True, in_place=('Small.lift',))['errors']
        self.assertEqual(len(errors), 1, errors)
        self.assertRegex(errors[0], r'Small\.lift is declared in Small\.M, an existing module\. '
                                    r'Use a new module for new declarations\. An organizer can make an '
                                    'existing private theorem public')

    def test_a_proof_that_names_a_promoted_theorem_keeps_its_axioms(self):
        # The private theorem used a computation that the public one does without: the proof of Small.user would
        # become formal through the change, which no review has judged.
        self.promotion()
        self.old['entries']['Small.user']['axioms'] = ['Lean.ofReduceBool']
        self.refused(r'Small\.user would depend on a different set of unapproved axioms', organizer=True)

    def test_the_statement_a_proof_is_retired_into_takes_that_proof(self):
        # Its Lean proof changes, by the retirement's own rule, and its record may take the written proof.
        self.organizer_base(written=parse_record(ROOT_RECORD)['sections']['Proof'])
        self.change['replace'] = [{'declaration': 'Small.root', 'file': 'replace/root.lean', 'imports': ['Small.Step']}]
        self.records = {'Small/root': parse_record(ROOT_RECORD)}
        result = self.check(organizer=True)
        self.assertEqual((result['errors'], result['replaced'], result['records']), ([], ['Small.root'], ['Small.root']))
        self.change['replace'] = []
        self.assertEqual(self.check(organizer=True)['errors'], [])

    def test_an_organizer_does_not_change_the_written_proof_of_an_element_it_keeps(self):
        self.organizer_base()
        self.records = {'Small/step': parse_record(record_text('Passing from n to n + 1.', proof='A proof nobody reviewed.'))}
        self.refused('Small.step: ' + UNTOUCHED, organizer=True)

    def test_the_rules_of_a_rearrangement_are_the_organizers(self):
        # For a peer a text changed without a replacement is found as a changed source.
        self.new['entries']['Small.oddSum']['source_sha'] = 'rewritten'
        errors = self.check(organizer=False)['errors']
        self.assertEqual(len(errors), 1, errors)
        self.assertNotIn('rearrangement', errors[0])

    def test_a_rearrangement_that_lost_a_declaration(self):
        self.organizer_base()
        del self.new['entries']['Small.step']
        self.new['entries']['Small.root']['uses'] = ['Small.step']
        self.refused('declarations disappeared from the canon: Small.step', organizer=True)


class OrganizerTextTests(unittest.TestCase):
    """The comparison of an organizer's declarations with the canon's text (canon.organizer_text_errors)."""

    def test_the_forms_of_a_name(self):
        self.assertEqual(name_forms('Small.Rows.cap_width'), {'Small.Rows.cap_width', 'Rows.cap_width', 'cap_width'})
        self.assertEqual(name_forms('A.«b.c»'), {'A.«b.c»', '«b.c»'})

    def test_texts_are_compared_by_their_tokens(self):
        self.assertIsNone(token_difference('theorem a : x = y := by\n  rfl', 'theorem a : x = y :=  by rfl'))
        self.assertEqual(token_difference('theorem a : P := by\n  exact Nat.add_one_mul_choose_eq n',
                                          'theorem a : P := by\n  exact Nat.choose_mul_succ_eq n'),
                         '":= by exact Nat.add_one_mul_choose_eq n" against ":= by exact Nat.choose_mul_succ_eq n"')
        self.assertIsNotNone(token_difference('theorem a : P := h', 'theorem a : P := h h'))
        # A reference may turn only as a pair of renames allows.
        renames = [(name_forms('Small.root_alt'), name_forms('Small.root'))]
        self.assertIsNone(token_difference('exact root_alt n', 'exact Small.root n', renames))
        self.assertIsNotNone(token_difference('exact root_alt n', 'exact Small.step n', renames))
        self.assertIsNotNone(token_difference('exact other n', 'exact root n', renames))

    def test_the_text_a_proof_is_retired_into(self):
        statement = '/-- The root. -/\ntheorem root (n : Nat) : let m := n; f m = m := by\n  sorry'
        proof = '/-- Another proof. -/\ntheorem root_alt (n : Nat) : f n = n := by\n  have h := step\n  simp'
        written = '/-- The root. -/\ntheorem root (n : Nat) : let m := n; f m = m := by\n  have h := step\n  simp'
        self.assertTrue(retired_text(statement, proof, written))
        # The statement may hold a `:=`; the proof of the alternative is the whole of what follows its own.
        self.assertFalse(retired_text(statement, proof, written.replace('simp', 'omega')))
        self.assertFalse(retired_text(statement, proof, written.replace('f m = m', 'f n = n')))
        self.assertFalse(retired_text(statement, proof, statement))


# --------------------------------------------------------------------------------------- the written part

OLD_ROOT_RECORD = record_text('The sum of the first n odd numbers equals n times n.', weight='unit',
                              statement='For every natural number $n$, $1 + 3 + \\dots + (2n - 1) = n^2$.')
OLD_APPROACH = with_review(APPROACH.replace('The arithmetic identity has not been checked.',
                                            'The inductive step has not been stated.'),
                           'Change c-old (revision 3): Opened the approach.')
OLD_UNDERSTANDING = with_review('The sum is a square for small n.\nNothing is known about why.\n',
                                'Change c-old (revision 3): A first account.')
UNDERSTANDING = 'The sum is a square for small n.\nEach step completes a square; see `Small.oddSum_succ`.\n'


class WrittenPartTests(TempCase):
    def setUp(self):
        super().setUp()
        self.canon = Canon(self.root / 'instance')
        self.canon.root.mkdir(parents=True)
        (self.canon.instance / 'runner').mkdir()  # where the lock of the bibliography stands (canon.bibliography_lock)
        self.candidate = self.root / 'candidate'
        self.candidate.mkdir()
        write_json(self.candidate / 'change.json', {'title': 'A change', 'description': 'What it does.'})

    def files(self, folder):
        return sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()) if folder.exists() else []

    def apply(self, records, revision=12, change_id='c-new', review='  Closed the step it took on.\n', reviews=None):
        """Apply the candidate's written part. `reviews` is review's entry_reviews; without it, review wrote `review`
        of every approach entry and understanding text of the candidate, and with `review` None the change has no
        review, as an organizer's has none."""
        change = load_change(self.candidate)
        if reviews is None and review is not None:
            reviews = {key: review for key in ['approaches/' + relative for relative in change['approaches']]
                       + ['questions/' + relative for relative in change['understanding']]}
        apply_written(self.canon, self.candidate, change, {'records': records}, revision, change_id, reviews)

    def test_history_entry(self):
        old = 'First line.\nThe old middle.\nShared end.\n'
        new = 'First line.\nThe new middle.\nShared end.\nAn added line.\n'
        history_entry(self.canon, 'Small.root', 'record', 7, 'c-seven', old, new, 'records/Small/root.md')
        self.assertEqual(self.files(self.canon.history), ['Small/root/000007-record.md'])
        text = (self.canon.history / 'Small/root/000007-record.md').read_text(encoding='utf-8')
        self.assertIn('Small.root', text.split('\n')[0])
        self.assertIn('revision 7', text.split('\n')[0])
        self.assertIn('c-seven', text.split('\n')[0])
        self.assertIn('`records/Small/root.md`', text)
        self.assertEqual(apply_diff(new.splitlines(), history_diff(text)), old.splitlines())
        self.assertIn('-The new middle.', history_diff(text).split('\n'))
        self.assertIn('+The old middle.', history_diff(text).split('\n'))

    def test_history_entries_of_one_element_stand_side_by_side(self):
        history_entry(self.canon, 'Small.aux', 'record', 3, 'c3', 'a\n', 'b\n', 'records/Small/aux%.md')
        history_entry(self.canon, 'Small.aux', 'approach-induction', 3, 'c3', 'a\n', 'b\n', 'approaches/Small/aux%/induction.md')
        history_entry(self.canon, 'Small.aux', 'record', 123456, 'c4', 'b\n', 'c\n', 'records/Small/aux%.md')
        self.assertEqual(self.files(self.canon.history), ['Small/aux%/000003-approach-induction.md',
                                                          'Small/aux%/000003-record.md', 'Small/aux%/123456-record.md'])

    def test_a_new_record_is_written(self):
        write(self.candidate / 'records/Small/oddSum_succ.md', STEP_RECORD)
        self.apply(['Small.oddSum_succ'])
        self.assertEqual(record_file(self.canon, 'Small.oddSum_succ').read_text(encoding='utf-8'), STEP_RECORD)
        self.assertEqual(self.files(self.canon.history), [])

    def test_a_replaced_record_leaves_a_history_entry(self):
        write(record_file(self.canon, 'Small.root'), OLD_ROOT_RECORD)
        write(self.candidate / 'records/Small/root.md', ROOT_RECORD)
        self.apply(['Small.root'])
        self.assertEqual(record_file(self.canon, 'Small.root').read_text(encoding='utf-8'), ROOT_RECORD)
        self.assertEqual(self.files(self.canon.history), ['Small/root/000012-record.md'])
        text = (self.canon.history / 'Small/root/000012-record.md').read_text(encoding='utf-8')
        self.assertIn('c-new', text)
        self.assertIn('`records/Small/root.md`', text)
        self.assertEqual(apply_diff(ROOT_RECORD.splitlines(), history_diff(text)), OLD_ROOT_RECORD.splitlines())

    def test_an_identical_record_leaves_no_history_entry(self):
        write(record_file(self.canon, 'Small.root'), ROOT_RECORD)
        (self.candidate / 'records/Small').mkdir(parents=True)
        (self.candidate / 'records/Small/root.md').write_bytes(ROOT_RECORD.replace('\n', '\r\n').encode('utf-8'))
        self.apply(['Small.root'])
        self.assertEqual(record_file(self.canon, 'Small.root').read_bytes(), ROOT_RECORD.encode('utf-8'))
        self.assertEqual(self.files(self.canon.history), [])

    def test_a_record_that_was_not_applied_is_not_written(self):
        # The record of a replacement that review declined stays as the canon has it.
        write(record_file(self.canon, 'Small.root'), OLD_ROOT_RECORD)
        write(self.candidate / 'records/Small/root.md', ROOT_RECORD)
        write(self.candidate / 'records/Small/oddSum_succ.md', STEP_RECORD)
        self.apply(['Small.oddSum_succ'])
        self.assertEqual(record_file(self.canon, 'Small.root').read_text(encoding='utf-8'), OLD_ROOT_RECORD)
        self.assertEqual(self.files(self.canon.records), ['Small/oddSum_succ.md', 'Small/root.md'])
        self.assertEqual(self.files(self.canon.history), [])

    def test_a_record_with_an_encoded_name(self):
        write(self.candidate / 'records/Small/aux%.md', STEP_RECORD)
        self.apply(['Small.aux'])
        self.assertEqual(read_record(self.canon, 'Small.aux'), parse_record(STEP_RECORD))

    def test_a_new_approach_entry_gets_the_review_stamp(self):
        write(self.candidate / 'approaches/Small/root/induction.md', APPROACH)
        self.apply([])
        text = (self.canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8')
        self.assertEqual(split_review(text), (APPROACH, 'Change c-new (revision 12): Closed the step it took on.'))
        self.assertEqual(read_approaches(self.canon, 'Small.root')['induction']['sections']['Review'],
                         'Change c-new (revision 12): Closed the step it took on.')
        self.assertEqual(self.files(self.canon.history), [])

    def test_a_replaced_approach_entry_leaves_its_difference_in_the_history(self):
        write(self.canon.approaches / 'Small/root/induction.md', OLD_APPROACH)
        write(self.candidate / 'approaches/Small/root/induction.md', APPROACH)
        self.apply([])
        current = (self.canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8')
        self.assertEqual(current, with_review(APPROACH, 'Change c-new (revision 12): Closed the step it took on.'))
        self.assertEqual(self.files(self.canon.history), ['Small/root/000012-approach-induction.md'])
        text = (self.canon.history / 'Small/root/000012-approach-induction.md').read_text(encoding='utf-8')
        self.assertIn('`approaches/Small/root/induction.md`', text)
        self.assertIn('c-new', text)
        self.assertEqual(apply_diff(current.splitlines(), history_diff(text)), OLD_APPROACH.splitlines())

    def test_the_history_of_an_approach_is_with_the_history_of_its_element(self):
        # `Small.aux` has an encoded path; the history of an element is one folder, which `view --part history` reads.
        write(self.canon.approaches / 'Small/aux%/induction.md', OLD_APPROACH)
        write(self.candidate / 'approaches/Small/aux%/induction.md', APPROACH)
        self.apply([])
        self.assertEqual(self.files(self.canon.history), [name_path('Small.aux') + '/000012-approach-induction.md'])

    def test_a_new_understanding_text_gets_the_review_stamp(self):
        write(self.candidate / 'questions/q0.md', UNDERSTANDING)
        self.apply([], revision=5, change_id='c-five', review='Let the research see why.')
        self.assertEqual((self.canon.questions / 'q0.md').read_text(encoding='utf-8'),
                         UNDERSTANDING + '\n## Review\n\nChange c-five (revision 5): Let the research see why.\n')
        self.assertEqual(self.files(self.canon.history), [])

    def test_a_replaced_understanding_text_leaves_its_difference_in_the_history(self):
        write(self.canon.questions / 'q0.md', OLD_UNDERSTANDING)
        write(self.candidate / 'questions/q0.md', UNDERSTANDING)
        self.apply([])
        current = (self.canon.questions / 'q0.md').read_text(encoding='utf-8')
        self.assertEqual(split_review(current), (UNDERSTANDING, 'Change c-new (revision 12): Closed the step it took on.'))
        self.assertEqual(self.files(self.canon.history), ['questions/q0/000012.md'])
        text = (self.canon.history / 'questions/q0/000012.md').read_text(encoding='utf-8')
        self.assertIn('q0', text.split('\n')[0])
        self.assertIn('c-new', text.split('\n')[0])
        self.assertNotIn('installed the replacement at', text)
        self.assertIn('Lines marked `-` belong to the replacement', text)
        self.assertIn('Lines marked `+` belong to the earlier version', text)
        self.assertEqual(apply_diff(current.splitlines(), history_diff(text)), OLD_UNDERSTANDING.splitlines())
        self.assertIn('+Nothing is known about why.', history_diff(text).split('\n'))  # what the new text removed

    def test_three_new_accounts_merged_before_publication_all_conflict(self):
        from canon import publication_conflicts

        paths = ['questions/a.md', 'questions/b.md', 'questions/c.md']
        for path in paths:
            write(self.candidate / path, f'Account from {path}.\n')
        receipt = {'text_bases': dict.fromkeys(paths)}
        conflicts = publication_conflicts(self.canon, load_change(self.candidate), {}, receipt, empty_index(),
                                          question_id=lambda qid: 'c')
        self.assertCountEqual([item['text'] for item in conflicts], paths)
        self.assertEqual({item['place'] for item in conflicts}, {'questions/c.md'})

    def test_without_a_review_no_review_section_is_written(self):
        # An organizer's change has no review: its account of q0 carries no Review section, and the one that stood
        # beneath the account it replaces stays in the history.
        write(self.canon.questions / 'q0.md', OLD_UNDERSTANDING)
        write(self.candidate / 'approaches/Small/root/induction.md', APPROACH)
        write(self.candidate / 'questions/q0.md', UNDERSTANDING)
        self.apply([], review=None)
        self.assertEqual((self.canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'), APPROACH)
        self.assertEqual((self.canon.questions / 'q0.md').read_text(encoding='utf-8'), UNDERSTANDING)
        text = (self.canon.history / 'questions/q0/000012.md').read_text(encoding='utf-8')
        self.assertEqual(apply_diff(UNDERSTANDING.splitlines(), history_diff(text)), OLD_UNDERSTANDING.splitlines())

    def test_each_text_carries_review_s_commentary_on_it_alone(self):
        # Review writes its commentary on each approach entry and understanding text as a whole (entry_reviews):
        # each text receives its own, and a text whose commentary review gave as null carries no Review section.
        # Where that text replaces one with a Review section, the earlier commentary stays in the history only,
        # as review judged it was not worth keeping.
        write(self.canon.approaches / 'Small/root/induction.md', OLD_APPROACH)
        write(self.candidate / 'approaches/Small/root/induction.md', APPROACH)
        write(self.candidate / 'approaches/Small/root/pairing.md', APPROACH.replace('Induction', 'Pairing'))
        write(self.candidate / 'questions/q0.md', UNDERSTANDING)
        self.apply([], reviews={'approaches/Small/root/induction.md': None,
                                'approaches/Small/root/pairing.md': 'The pairing covers odd n alone.',
                                'questions/q0.md': ' Each step was checked.\n'})
        entries = read_approaches(self.canon, 'Small.root')
        self.assertNotIn('Review', entries['induction']['sections'])
        self.assertEqual((self.canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'), APPROACH)
        self.assertEqual(entries['pairing']['sections']['Review'],
                         'Change c-new (revision 12): The pairing covers odd n alone.')
        self.assertEqual(split_review((self.canon.questions / 'q0.md').read_text(encoding='utf-8'))[1],
                         'Change c-new (revision 12): Each step was checked.')
        text = (self.canon.history / 'Small/root/000012-approach-induction.md').read_text(encoding='utf-8')
        self.assertIn('+Change c-old (revision 3): Opened the approach.', history_diff(text).split('\n'))
        self.assertEqual(apply_diff(APPROACH.splitlines(), history_diff(text)), OLD_APPROACH.splitlines())

    def test_commentary_that_review_keeps_stands_beneath_the_new_text(self):
        # Review carries an earlier observation that still holds into its commentary on the text as a whole. The
        # commentary is review's new text, under the change that wrote it; what the old one said stays in the history.
        write(self.canon.approaches / 'Small/root/induction.md', OLD_APPROACH)
        write(self.candidate / 'approaches/Small/root/induction.md', APPROACH)
        kept = 'Opened the approach. The identity is now checked as well.'
        self.apply([], reviews={'approaches/Small/root/induction.md': kept})
        self.assertEqual((self.canon.approaches / 'Small/root/induction.md').read_text(encoding='utf-8'),
                         with_review(APPROACH, 'Change c-new (revision 12): ' + kept))

    def test_evidence_files_are_copied(self):
        write(self.candidate / 'evidence/Small/root/table.csv', 'n,sum\n1,1\n2,4\n')
        (self.candidate / 'evidence/Small/root/data.bin').write_bytes(bytes(range(256)))
        # What Python left beside a script of the candidate that was run there is no evidence and is not copied.
        write(self.candidate / 'evidence/Small/root/__pycache__/table.cpython-312.pyc', 'The compiled form of a module.')
        write(self.canon.evidence / 'Small/root/earlier.txt', 'kept')
        self.apply([])
        self.assertEqual(self.files(self.canon.evidence), ['Small/root/data.bin', 'Small/root/earlier.txt',
                                                           'Small/root/table.csv'])
        self.assertEqual((self.canon.evidence / 'Small/root/data.bin').read_bytes(), bytes(range(256)))

    def test_approach_ids_cannot_differ_from_an_existing_key_only_in_case(self):
        write(self.canon.approaches / 'Small/root/induction.md', APPROACH)
        write(self.candidate / 'approaches/Small/root/Induction.md', APPROACH)
        with self.assertRaisesRegex(CanonError, 'differs only in case'):
            self.apply([])

    def test_evidence_can_be_reused_but_never_overwritten(self):
        relative = 'evidence/Small/root/table.csv'
        old = write(self.canon.root / relative, 'first\n')
        new = write(self.candidate / relative, 'second\n')
        write(self.candidate / 'evidence/Small/root/another.csv', 'other')
        with self.assertRaisesRegex(CanonError, 'table.csv conflicts'):
            self.apply([])
        self.assertEqual(old.read_bytes(), b'first\n')
        self.assertFalse((old.parent / 'another.csv').exists())
        new.write_bytes(old.read_bytes())
        self.assertEqual(self.moves(lambda: self.apply([])), [('another.csv', [5])])
        self.assertEqual(old.read_bytes(), b'first\n')

    def test_an_evidence_file_is_on_the_disk_before_it_takes_its_name(self):
        # As a module of the library is (TreeTests): the publication is saved as installed after this copy, and no
        # runner copies the file a second time.
        (self.candidate / 'evidence/Small/root').mkdir(parents=True)
        (self.candidate / 'evidence/Small/root/data.bin').write_bytes(bytes(range(256)))
        self.assertEqual(self.moves(lambda: self.apply([])), [('data.bin', [256])])
        self.assertEqual((self.canon.evidence / 'Small/root/data.bin').read_bytes(), bytes(range(256)))

    def test_the_bibliography_of_a_candidate_is_merged(self):
        write(self.canon.bibliography, '@book{knuth1997,\n  title = {The Art of Computer Programming}\n}\n')
        write(self.candidate / 'bibliography.bib', '@book{knuth1997,\n  title = {The Art of Computer Programming}\n}\n\n'
                                                   '@article{gauss1801,\n  title = {Disquisitiones}\n}\n')
        self.apply([])
        text = self.canon.bibliography.read_text(encoding='utf-8')
        self.assertIn('The Art of Computer Programming', text)
        self.assertEqual(text.count('@book{knuth1997'), 1)
        self.assertIn('@article{gauss1801,\n  title = {Disquisitiones}\n}', text)

    def test_a_candidate_without_written_files_changes_nothing(self):
        self.apply([])
        self.assertEqual(self.files(self.canon.root), [])
        self.assertFalse(self.canon.history.exists())

    def test_merge_bibliography_creates_the_file(self):
        self.assertFalse(self.canon.bibliography.exists())
        merge_bibliography(self.canon.bibliography,
                           '@book{knuth1997,\r\n  title = {TAOCP}\r\n}\r\n\r\n@misc{oeis, note = {A000290}}\r\n')
        self.assertEqual(self.canon.bibliography.read_text(encoding='utf-8'),
                         '@book{knuth1997,\n  title = {TAOCP}\n}\n\n@misc{oeis, note = {A000290}}\n')

    def test_merge_bibliography_appends_new_keys_and_keeps_existing_entries(self):
        first = '@book{knuth1997,\n  title = {TAOCP}\n}\n'
        write(self.canon.bibliography, first)
        merge_bibliography(self.canon.bibliography, '% a comment of the candidate\n@misc{oeis, note = {A000290}}\n'
                                                    '@book{knuth1997,\n  title = {TAOCP}\n}\n@article{gauss1801, title = {D}}\n')
        self.assertEqual(self.canon.bibliography.read_text(encoding='utf-8'),
                         first + '\n@misc{oeis, note = {A000290}}\n\n@article{gauss1801, title = {D}}\n')

    def test_merge_bibliography_without_a_new_key_writes_nothing(self):
        first = '@book{knuth1997,\n  title = {TAOCP}\n}'
        write(self.canon.bibliography, first)
        with self.assertRaisesRegex(CanonError, r'^Conflicting bibliography key knuth1997\.$'):
            merge_bibliography(self.canon.bibliography, '@book{knuth1997, title = {Changed}}\n')
        with self.assertRaisesRegex(CanonError, r'^Conflicting bibliography key Knuth1997\.$'):
            merge_bibliography(self.canon.bibliography, first.replace('knuth1997', 'Knuth1997'))
        with self.assertRaisesRegex(CanonError, r'^Conflicting bibliography key new\.$'):
            merge_bibliography(self.canon.bibliography, '@misc{new, title={A}}\n@misc{new, title={B}}')
        merge_bibliography(self.canon.bibliography, first)
        self.assertEqual(self.canon.bibliography.read_text(encoding='utf-8'), first)
        (self.root / 'empty').mkdir()
        merge_bibliography(self.root / 'empty/bibliography.bib', '% nothing\n')
        self.assertFalse((self.root / 'empty/bibliography.bib').exists())

    def test_an_entry_replaced_after_the_publication_began_stands_when_the_candidate_is_installed(self):
        # The candidate carries the entry as the canon had it when the candidate was prepared and when its
        # publication began, and brings a new one. Before the publication writes the file, the command replaced
        # the published entry. The installation compares nothing again: the canon's entry stands and the new key
        # is added.
        carried = '@book{knuth1997,\n  title = {TAOCP}\n}'
        write(self.candidate / 'bibliography.bib', carried + '\n\n@misc{oeis, note = {A000290}}\n')
        corrected = '@book{knuth1997,\n  title = {The Art of Computer Programming}\n}'
        write(self.canon.bibliography, corrected + '\n')
        with self.assertRaisesRegex(CanonError, 'Conflicting bibliography key knuth1997'):
            supporting_files(self.canon, self.candidate, load_change(self.candidate))
        self.apply([])
        self.assertEqual(self.canon.bibliography.read_text(encoding='utf-8'),
                         corrected + '\n\n@misc{oeis, note = {A000290}}\n')

    def test_the_installation_waits_for_the_lock_of_the_bibliography(self):
        write(self.candidate / 'bibliography.bib', '@misc{oeis, note = {A000290}}\n')
        with bibliography_lock(self.canon), patch('canon.BIBLIOGRAPHY_LOCK_SECONDS', 0.2):
            with self.assertRaisesRegex(RuntimeError, 'Another process is writing the bibliography'):
                self.apply([])
        self.assertFalse(self.canon.bibliography.exists())
        self.apply([])
        self.assertEqual(self.canon.bibliography.read_text(encoding='utf-8'), '@misc{oeis, note = {A000290}}\n')

    # -- one published entry replaced (the `bibliography` command) ------------------------------------------

    KNUTH = '@book{knuth1997,\n  title = {TAOCP}\n}'
    CORRECTED = '@book{knuth1997,\n  title = {The Art of Computer Programming},\n  year = {1997}\n}'

    def replace(self, key, sha256, text, name='entry.bib'):
        return replace_bibliography_entry(self.canon, key, sha256, write(self.root / name, text))

    def test_an_entry_is_read_with_its_hash(self):
        self.assertIsNone(bibliography_entry(self.canon, 'knuth1997'))
        # The hash is of the entry with every line end as LF, whatever the file holds.
        self.canon.bibliography.write_bytes(('% sources\r\n\r\n' + self.KNUTH.replace('\n', '\r\n')
                                             + '\r\n\r\n@misc{oeis, note = {A000290}}\r\n').encode('utf-8'))
        self.assertEqual(bibliography_entry(self.canon, 'knuth1997'), self.KNUTH)
        self.assertEqual(entry_hash(self.KNUTH.replace('\n', '\r\n')), sha256_text(self.KNUTH))
        self.assertEqual(bibliography_entry(self.canon, 'oeis'), '@misc{oeis, note = {A000290}}')
        self.assertIsNone(bibliography_entry(self.canon, 'Knuth1997'))

    def test_an_entry_is_replaced_when_its_hash_is_the_one_given(self):
        before = '% sources\r\n\r\n' + self.KNUTH.replace('\n', '\r\n') + '\r\n\r\n@misc{oeis, note = {A000290}}\r\n'
        self.canon.bibliography.write_bytes(before.encode('utf-8'))
        moved = self.moves(lambda: self.assertEqual(
            self.replace('knuth1997', sha256_text(self.KNUTH), '\n' + self.CORRECTED.replace('\n', '\r\n') + '\n\n'),
            {'replaced': True, 'key': 'knuth1997', 'sha256': sha256_text(self.CORRECTED)}))
        # Every byte outside the entry is the one the file had, and the file takes its place in one move.
        self.assertEqual(self.canon.bibliography.read_bytes().decode('utf-8'),
                         before.replace(self.KNUTH.replace('\n', '\r\n'), self.CORRECTED))
        self.assertEqual(moved[-1][0], 'bibliography.bib')
        self.assertEqual(sorted(path.name for path in (self.canon.instance / 'runner').iterdir()), ['bibliography.lock'])
        self.assertEqual(sorted(path.name for path in self.canon.root.iterdir()), ['bibliography.bib'])
        self.assertEqual(bibliography_entry(self.canon, 'knuth1997'), self.CORRECTED)

    def refused_replacement(self, check, reason, key='knuth1997', sha256=None, text=None, current=True):
        """A replacement that fails at `check` and leaves every byte of the bibliography as it was."""
        held = self.canon.bibliography.read_bytes() if self.canon.bibliography.exists() else None
        result = self.replace(key, sha256_text(self.KNUTH) if sha256 is None else sha256,
                              self.CORRECTED if text is None else text)
        self.assertEqual({name: value for name, value in result.items() if name != 'reason'},
                         {'replaced': False, 'key': key, 'failed': check,
                          **({'sha256': sha256_text(self.KNUTH)} if current else {})})
        self.assertRegex(result['reason'], reason)
        self.assertEqual(self.canon.bibliography.read_bytes() if self.canon.bibliography.exists() else None, held)
        self.assertFalse((self.canon.instance / 'runner/bibliography.staged').exists())
        return result

    def test_a_replacement_that_fails_leaves_the_bibliography_as_it_was(self):
        self.refused_replacement('key', r'^The bibliography has no entry under the key knuth1997\.$', current=False)
        write(self.canon.bibliography, self.KNUTH + '\n\n@misc{oeis, note = {A000290}}\n')
        self.refused_replacement('key', r'^The bibliography has no entry under the key Knuth1997\. '
                                        r'It has one under knuth1997\.$', key='Knuth1997', current=False)
        stale = sha256_text(self.CORRECTED)
        self.refused_replacement('sha256', rf'^The entry that the bibliography holds under knuth1997 has the hash '
                                           rf'{sha256_text(self.KNUTH)}, and the hash given is {stale}\.$', sha256=stale)
        self.refused_replacement('replacement', r'^The replacement has the key oeis\. An entry is replaced under '
                                                r'its own key, knuth1997\.$', text='@misc{oeis, note = {A000290}}')
        # The last two end in a line that begins with @ and gives no key. The bibliography is cut before such a
        # line as before an entry, so the entry read back would be without it and have another hash than the
        # one returned for the replacement.
        for text in ('title = {TAOCP}', '% a note\n' + self.CORRECTED, self.CORRECTED + '\n@misc{other, note = {x}}\n',
                     self.CORRECTED + '\n@comment{a note}\n', self.CORRECTED + '\n  @string{jan = "January"}'):
            with self.subTest(text=text):
                self.refused_replacement('replacement', r'^The replacement has to be one BibTeX entry\. It begins '
                                                        r'with @, the entry type and the key, as in '
                                                        r'@article\{knuth1997, and no later line of it begins with '
                                                        r'@\.$', text=text)
        for text in (self.CORRECTED[:-1], self.CORRECTED + '}'):
            with self.subTest(text=text):
                self.refused_replacement('replacement', r'^The braces of the replacement do not close\.$', text=text)
        result = replace_bibliography_entry(self.canon, 'knuth1997', sha256_text(self.KNUTH), self.root / 'absent.bib')
        self.assertEqual((result['replaced'], result['failed'], result['sha256']),
                         (False, 'replacement', sha256_text(self.KNUTH)))
        self.assertRegex(result['reason'], r'^The replacement file could not be read \(')
        # The entry is the one read: nothing above changed it.
        self.assertEqual(bibliography_entry(self.canon, 'knuth1997'), self.KNUTH)

    def test_a_replacement_whose_writing_fails_leaves_the_bibliography_as_it_was(self):
        write(self.canon.bibliography, self.KNUTH + '\n')
        # The one step that changes the file is refused.
        with patch('canon.replace_file', side_effect=PermissionError('the file is in use')):
            self.refused_replacement('write', r'^The bibliography was not changed \(the file is in use\)\.$')
        # The new file cannot be written.
        with patch('canon.write_text', side_effect=OSError('the disk is full')):
            self.refused_replacement('write', r'^The bibliography was not changed \(the disk is full\)\.$')
        # Another writer holds the lock. The entry was not read, so the result carries no hash.
        with bibliography_lock(self.canon), patch('canon.BIBLIOGRAPHY_LOCK_SECONDS', 0.2):
            self.refused_replacement('write', r'^The bibliography was not changed \(Another process is writing the '
                                              r'bibliography and still holds its lock\.\)\.$', current=False)
        self.assertEqual(self.replace('knuth1997', sha256_text(self.KNUTH), self.CORRECTED)['replaced'], True)

    def test_a_replacement_is_a_success_once_the_file_is_replaced(self):
        @contextmanager
        def unreleased(canon):
            with bibliography_lock(canon):
                yield
            raise OSError('the lock could not be released')

        write(self.canon.bibliography, self.KNUTH + '\n')
        # The release of the lock fails after the file took its place: the entry is the new one, and so is the
        # result.
        with patch('canon.bibliography_lock', unreleased):
            result = self.replace('knuth1997', sha256_text(self.KNUTH), self.CORRECTED)
        self.assertEqual(result, {'replaced': True, 'key': 'knuth1997', 'sha256': sha256_text(self.CORRECTED)})
        self.assertEqual(bibliography_entry(self.canon, 'knuth1997'), self.CORRECTED)

    def test_read_record(self):
        write(record_file(self.canon, 'Small.root'), ROOT_RECORD)
        write(record_file(self.canon, 'Small.broken'), ROOT_RECORD.replace('weight: unit', 'weight: main'))
        record_file(self.canon, 'Small.marked').write_bytes(b'\xef\xbb\xbf' + STEP_RECORD.encode('utf-8'))
        self.assertEqual(read_record(self.canon, 'Small.root'), parse_record(ROOT_RECORD))
        self.assertEqual(read_record(self.canon, 'Small.marked'), parse_record(STEP_RECORD))
        self.assertIsNone(read_record(self.canon, 'Small.absent'))
        self.assertIsNone(read_record(self.canon, 'Small.broken'))

    def test_read_approaches(self):
        self.assertEqual(read_approaches(self.canon, 'Small.root'), {})
        second = APPROACH.replace('Induction on the number of terms', 'A direct count')
        write(self.canon.approaches / 'Small/root/induction.md', with_review(APPROACH, 'An assessment.'))
        write(self.canon.approaches / 'Small/root/direct.md', second)
        write(self.canon.approaches / 'Small/root/broken.md', APPROACH.replace('## Idea', '## Plan'))
        write(self.canon.approaches / 'Small/root/notes.txt', 'Not an entry.')
        entries = read_approaches(self.canon, 'Small.root')
        self.assertEqual(list(entries), ['direct', 'induction'])
        self.assertEqual(entries['direct'], parse_approach(second))
        self.assertEqual(entries['induction']['sections']['Review'], 'An assessment.')


# --------------------------------------------------------------------------------------- preparing and verifying

class CandidateToolTests(InstanceCase):
    def session(self, role='peer', task=None):
        sid = 's' + uuid.uuid4().hex[:12]
        folder = self.instance / 'sessions' / sid
        (folder / 'output').mkdir(parents=True)
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': role,
                                           'task': task or {}, 'pipeline': None})
        return folder

    def fill(self, target, **parts):
        """Put the files of a candidate, not yet prepared, into a session's output folder."""
        shutil.copytree(self.candidate(prepare=False, **parts), target, dirs_exist_ok=True)

    def with_line(self, output, module):
        """Give the candidate in `output` the line of a module it adds, with the receipt of a blind descent test
        that its session took on the line and passed (InstanceCase.receipt). `prepare` asks for both before it
        compiles anything (canon_tool.description_errors)."""
        write(output / 'descriptions/modules' / (module.replace('.', '/') + '.md'), f'What the module {module} holds.\n')
        self.receipt(output, ('module', module, 'what the module holds', True))

    def tool(self, *arguments):
        """The exit code of a canon_tool command that answers in JSON, and its answer."""
        code, text = self.command_line(*arguments)
        return code, json.loads(text)

    def induction(self):
        return dict(modules={'Small/Step.lean': module_text(STEP)}, replace={'Small.root': INFORMAL},
                    imports={'Small.root': ['Small.Step']},
                    records={'Small/oddSum_succ.md': STEP_RECORD, 'Small/root.md': ROOT_RECORD},
                    approaches={'Small/root/induction.md': APPROACH})

    def test_prepare_writes_the_receipt_of_a_candidate_that_builds(self):
        session = self.session('peer')
        output = session / 'output'
        self.fill(output, **self.induction())
        self.with_line(output, 'Small.Step')
        # A script under evidence/ was run where it stands, and Python left the compiled form of a module beside it.
        write(output / 'evidence/Small/root/sums.py', 'print(sum(range(1, 8, 2)))\n')
        cache = write(output / 'evidence/Small/root/__pycache__/sums.cpython-312.pyc', 'The compiled form of a module.')
        before = Canon(self.instance).load_index()
        # The command line gives no estimate of memory, so the broker's client takes one for the build from what
        # the broker has measured (lean_broker.default_estimate). What it gave is read here.
        self.configure(lean={'calibration_expect_mb': 72})
        figures, default_estimate = [], lean_broker.default_estimate

        def estimated(*arguments):
            figures.append((arguments[3], default_estimate(*arguments)))
            return figures[-1][1]

        # With no time to wait, the command returns while the build runs: exit code 124, and no receipt yet.
        with patch('lean_broker.default_estimate', side_effect=estimated):
            code, answer = self.tool('prepare', session, '--timeout', 0)
        self.assertEqual((code, answer['waiting']), (124, True))
        self.assertFalse((output / 'prepared.json').exists())
        started = read_json(session / 'work/prepare/state.json')['build']
        # The command removed what Python had left before it took the identity of the candidate's files. A run
        # of the script while the build goes on leaves it again, and the next call removes it again.
        self.assertFalse(cache.parent.exists())
        write(cache, 'The compiled form of the module, made again.')
        # The same command comes back for that build and starts no other. Given without --timeout, it asks for a
        # wait that ends with the build alone. Only that wait is given an end here, so that a build which did not
        # end would fail the test and not hold it.
        waits, wait_build = [], canon_tool.wait_build

        def bounded(instance, build, timeout):
            waits.append(timeout)
            return wait_build(instance, build, 120)

        with patch('canon_tool.wait_build', side_effect=bounded):
            code, summary = self.tool('prepare', session)
        self.assertEqual(waits, [None])
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary['build'], started)
        self.assertEqual([p.name for p in (output / 'evidence/Small/root').iterdir()], ['sums.py'])
        receipt = read_json(output / 'prepared.json')
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['errors'], [])
        # No statement hash changed under an unchanged text: the receipt says so, and the summary has no such key.
        self.assertEqual(receipt['statement_reports'], [])
        self.assertNotIn('statement_reports', summary)
        self.assertEqual(receipt['tree'], tree_hash(output, skip=('prepared.json',)))
        self.assertEqual(receipt['revision'], before['revision'])
        self.assertEqual(receipt['changed_modules'], ['Small.Root', 'Small.Step'])
        self.assertEqual(receipt['added'], ['Small.oddSum_succ'])
        self.assertEqual(receipt['replaced'], ['Small.root'])
        self.assertEqual(receipt['records'], ['Small.oddSum_succ', 'Small.root'])
        self.assertEqual(receipt['retired'], [])
        self.assertEqual(sorted(receipt['entries']), ['Small.oddSum_succ', 'Small.root'])
        root, step = receipt['entries']['Small.root'], receipt['entries']['Small.oddSum_succ']
        self.assertEqual({key: root[key] for key in ('kind', 'lean_proof', 'written_proof', 'uses', 'statement_uses', 'axioms')},
                         {'kind': 'theorem', 'lean_proof': 'sorry', 'written_proof': True, 'uses': ['Small.oddSum_succ'],
                          'statement_uses': ['Small.oddSum'], 'axioms': ['sorryAx']})
        self.assertEqual({key: step[key] for key in ('kind', 'lean_proof', 'written_proof', 'uses', 'statement_uses', 'axioms')},
                         {'kind': 'theorem', 'lean_proof': 'complete', 'written_proof': False, 'uses': [],
                          'statement_uses': ['Small.oddSum'], 'axioms': []})
        # The statement of the replaced declaration is the one the canon has; its base is the text it replaces.
        self.assertEqual(root['statement_hash'], before['entries']['Small.root']['statement_hash'])
        self.assertEqual(root['statement'], before['entries']['Small.root']['statement'])
        self.assertTrue(step['statement_hash'] and step['statement'])
        source = (Canon(self.instance).lean / 'Small/Root.lean').read_text(encoding='utf-8')
        self.assertEqual(receipt['bases'], {'Small.root': sha256_text(declaration_text(source, before['entries']['Small.root']['span']))})
        # The build is the session's own and finished. It carries the figure from the broker's measurements. The
        # broker compiled the canon when the instance was made, so it has measured compiles with these imports, and
        # the figure of the settings, which stands for imports that it has not measured, is not the one used.
        # The command gave the client no figure of its own for such imports: the client read the settings.
        (unmeasured, figure), = figures
        record = job_record(Paths(self.instance), receipt['build'])
        self.assertEqual((record['status'], record['session'], record['expect_mb']), ('finished', session.name, figure))
        self.assertEqual((unmeasured, figure == 72), (None, False))
        self.assertEqual({key: summary[key] for key in ('ok', 'build', 'added', 'replaced', 'records', 'errors')},
                         {key: receipt[key] for key in ('ok', 'build', 'added', 'replaced', 'records', 'errors')})
        self.assertEqual(summary['axioms'], {'Small.oddSum_succ': [], 'Small.root': ['sorryAx']})
        # The canon itself is untouched by a preparation.
        self.assertEqual(Canon(self.instance).load_index(), before)
        self.assertEqual((Canon(self.instance).lean / 'Small/Root.lean').read_text(encoding='utf-8'), source)
        self.assertFalse((Canon(self.instance).lean / 'Small/Step.lean').exists())
        # The receipt is for exactly these files: the same files are not built again, edited files need a new receipt.
        self.assertEqual(prepared_candidate(output)['build'], receipt['build'])
        code, again = self.tool('prepare', session, '--timeout', 120)
        self.assertEqual((code, again['build']), (0, receipt['build']))
        write(output / 'records/Small/oddSum_succ.md', STEP_RECORD + '\nA later remark.\n')
        with self.assertRaisesRegex(Invalid, 'changed after it was prepared'):
            prepared_candidate(output)
        # The command builds the edited files afresh, and the receipt it then writes is the one for them.
        code, edited = self.tool('prepare', session, '--timeout', 120)
        self.assertEqual(code, 0, edited)
        self.assertNotEqual(edited['build'], receipt['build'])
        self.assertEqual(prepared_candidate(output)['build'], edited['build'])
        # The broker answers a build submitted again while the first still runs with a record that points to
        # the first (lean_broker.Broker.ingest_build). Whether a repeat arrives in time is a matter of timing,
        # so that record is written here by hand, in the broker's form. Its outcome is that of the first build.
        repeat = 'b' + uuid.uuid4().hex
        (Paths(self.instance).builds / repeat).mkdir()
        write_json(Paths(self.instance).builds / repeat / 'result.json',
                   {'id': repeat, 'status': 'duplicate', 'duplicate_of': receipt['build']})
        outcome = build_outcome(self.instance, repeat)
        self.assertEqual((outcome['ok'], outcome['build']), (True, receipt['build']))
        self.assertEqual(outcome, build_outcome(self.instance, receipt['build']))

    def test_prepare_and_verify_help_give_the_unit_and_the_guide_for_the_memory_estimate(self):
        from contextlib import redirect_stdout
        from io import StringIO

        for command in ('prepare', 'verify'):
            with self.subTest(command=command):
                shown = StringIO()
                with redirect_stdout(shown), self.assertRaises(SystemExit) as exit_:
                    canon_tool.main([command, '--help'])
                self.assertEqual(exit_.exception.code, 0)
                self.assertIn('the peak private memory you expect the largest single compile to reach, '
                              'as a positive integer in MiB (see context/reference/lean.md)',
                              ' '.join(shown.getvalue().split()))

    def test_prepare_gives_its_build_the_estimate_of_the_command_line_and_none_where_it_has_none(self):
        # The client computes the default when no estimate is given and rejects nonpositive estimates.
        session = self.session('peer')
        self.fill(session / 'output', **self.induction())
        self.with_line(session / 'output', 'Small.Step')
        asked, start_build = [], canon_tool.start_build

        def started(*arguments, **options):
            asked.append(arguments[4])
            return start_build(*arguments, **options)

        with patch('canon_tool.start_build', side_effect=started):
            code, answer = self.tool('prepare', session, '--expect-mb', 0, '--timeout', 0)
            self.assertEqual((code, answer), (1, {'error': (
                'The memory estimate must be a positive integer in MiB. It comes from --expect-mb. Without that '
                'option it comes from the broker\'s measurements of such compiles or, where there are none, from '
                'lean.calibration_expect_mb in the instance\'s settings.')}))
            self.assertEqual(list(Paths(self.instance).queue.glob('b*.json')), [])
            # With no time to wait, the command returns while the build runs; what it asked the build with is read here.
            self.assertEqual(self.tool('prepare', session, '--timeout', 0)[0], 124)
        self.assertEqual(asked, [0, None])

    def test_a_candidate_without_lean_needs_no_build(self):
        reworded = record_text('The first n odd numbers add up to the square of n.', weight='unit', short='odd sum',
                               statement='For every natural number $n$, the sum of the first $n$ odd numbers is $n^2$.')
        folder = self.candidate(records={'Small/root.md': reworded}, prepare=False)
        result = canon_tool.build_candidate(self.instance, 'test', folder, self.root / 'work', 64, 5, 'peer')
        self.assertEqual({key: result[key] for key in ('ok', 'errors', 'build', 'changed_modules', 'added', 'replaced',
                                                       'records', 'entries', 'bases')},
                         {'ok': True, 'errors': [], 'build': None, 'changed_modules': [], 'added': [], 'replaced': [],
                          'records': ['Small.root'], 'entries': {}, 'bases': {}})
        self.assertEqual(result['tree'], tree_hash(folder, skip=('prepared.json',)))

    def test_a_written_proof_enters_with_a_replacement_of_the_declaration(self):
        # The canon's record of the root has no proof. A record that adds one changes the standing of the
        # root, which review judges only for a declaration the candidate lists in "replace".
        folder = self.candidate(records={'Small/root.md': ROOT_RECORD}, prepare=False)
        result = canon_tool.build_candidate(self.instance, 'test', folder, self.root / 'work', 64, 5, 'peer')
        self.assertFalse(result['ok'])
        self.assertEqual(len(result['errors']), 1, result['errors'])
        self.assertIn('Small.root: ' + UNTOUCHED + '. List the declaration in "replace"', result['errors'][0])
        self.assertIsNone(result['build'])

    def test_a_candidate_whose_manifest_is_refused(self):
        session = self.session('peer')
        self.fill(session / 'output', records={'Small/root.md': ROOT_RECORD.replace('weight: unit', 'weight: main')})
        code, summary = self.tool('prepare', session)
        self.assertEqual(code, 1)
        receipt = read_json(session / 'output/prepared.json')
        self.assertFalse(receipt['ok'])
        self.assertEqual(len(receipt['errors']), 1)
        self.assertRegex(receipt['errors'][0], r'records/Small/root\.md: .*weight')
        self.assertEqual(summary['errors'], receipt['errors'])
        with self.assertRaisesRegex(Invalid, 'prepare reported errors'):
            prepared_candidate(session / 'output')

    def test_a_candidate_that_does_not_build(self):
        broken = module_text('-- fail: the elaborator gave up on this file\n' + STEP)
        folder = self.candidate(modules={'Small/Broken.lean': broken}, records={'Small/oddSum_succ.md': STEP_RECORD},
                                prepare=False)
        work = self.root / 'work'
        result = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertIsNotNone(result, 'the candidate build did not finish')
        self.assertFalse(result['ok'])
        self.assertTrue(result['build'])
        self.assertIn('the elaborator gave up on this file', '\n'.join(result['errors']))
        self.assertIn('Small.Broken', '\n'.join(result['errors']))
        self.assertEqual((result['added'], result['replaced'], result['entries']), ([], [], {}))
        # Lean rejected a module of this build, so the build is kept: the same command on the same files builds
        # nothing and gives the same outcome, as it does for a session that runs it again after it returned with
        # exit code 124 (canon_tool.build_candidate).
        again = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertIsNotNone(again, 'the candidate build did not finish')
        self.assertEqual((again['ok'], again['build'], again['errors']), (False, result['build'], result['errors']))

        unknown = INFORMAL.replace('have step := oddSum_succ', 'have step := unknown_name')
        folder = self.candidate(replace={'Small.root': unknown}, prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertFalse(result['ok'])
        self.assertIn("unknown identifier 'unknown_name'", '\n'.join(result['errors']))
        self.assertIn('Small.Root', '\n'.join(result['errors']))

    def test_long_errors_are_given_in_part_and_each_part_says_so_and_names_the_whole(self):
        # A compile can print more than a report carries. The report then gives the end of the output, which can
        # leave out the first error, so it says first that it is the end and of how much, and it names the file
        # that holds the whole. The stand-in compiler prints one long diagnostic here.
        first, last = 'the first words of a long diagnostic', 'the last words of that diagnostic'
        long = module_text(f"-- fail: {first} {'x' * 5000} {last}\n" + STEP)
        folder = self.candidate(modules={'Small/Long.lean': long}, records={'Small/oddSum_succ.md': STEP_RECORD},
                                prepare=False)
        result = self.prepare(folder, expect_ok=False)
        reported = '\n'.join(result['errors'])
        self.assertIn(last, reported)
        self.assertNotIn(first, reported)
        job = job_record(Paths(self.instance), result['build'])['modules']['Small.Long']['job']
        log = Paths(self.instance).job(job) / 'stdout.log'
        self.assertIn(first, log.read_text(encoding='utf-8'))
        self.assertRegex(reported, r'\[the last 4,000 of the [\d,]+ characters that the compile printed; '
                                   r'the whole output is in ' + re.escape(str(log)))
        # A receipt can hold more than a refusal of the transport check carries. The refusal then gives the
        # beginning of the errors, says that it is the beginning and of how much, and names the receipt, which
        # holds each of them whole.
        errors = '; '.join(result['errors'])
        with self.assertRaises(Invalid) as refused:
            prepared_candidate(folder)
        self.assertEqual(str(refused.exception),
                         'prepare reported errors: ' + errors[:2000]
                         + f' [the first 2,000 of {len(errors):,} characters; "errors" in '
                           f'{folder / "prepared.json"} holds all of them]')

    def test_a_kept_build_is_made_again_once_the_canon_was_published_to(self):
        # A build is kept for the canon the candidate was applied to. After a publication that changed the
        # library, the same command on the same files applies them to the canon as it now is and builds again.
        folder = self.candidate(modules={'Small/Step.lean': module_text(STEP)},
                                records={'Small/oddSum_succ.md': STEP_RECORD}, prepare=False)
        work = self.root / 'work'
        first = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertTrue(first and first['ok'], first)
        text = 'theorem root_again (n : Nat) : oddSum n = n * n := by\n  sorry'
        self.publish(self.candidate(modules={'Small/Again.lean': module_text(text)},
                                    records={'Small/root_again.md': record_text('The root once more.')}))
        again = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertTrue(again and again['ok'], again)
        self.assertGreater(again['revision'], first['revision'])
        self.assertNotEqual(again['build'], first['build'])

    def test_a_build_is_not_kept_once_a_later_run_has_made_its_files_again(self):
        # The command keeps a build together with the files it applied the candidate to. A run on edited files
        # makes those files again, and it can end without a build of its own, as it does when the edit cannot be
        # applied. The earlier build then no longer belongs to the files that stand there, so the command builds
        # again when the candidate is put back as it was.
        folder = self.candidate(modules={'Small/Step.lean': module_text(STEP)},
                                records={'Small/oddSum_succ.md': STEP_RECORD}, prepare=False)
        work = self.root / 'work'
        first = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertTrue(first and first['ok'], first)
        clash = write(folder / 'lean/Small/Root.lean', module_text(STEP))  # the canon has a module of this name
        refused = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertIn('already exists in the canon', '\n'.join(refused['errors']))
        clash.unlink()
        again = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertTrue(again and again['ok'], again)
        self.assertEqual((again['tree'], again['added']), (first['tree'], first['added']))

    def test_a_build_that_fails_before_any_module_is_compiled_is_reported_with_its_reason(self):
        # A new module imports a module of the library that has no file. The broker fails such a build as a whole
        # before it compiles anything (lean_broker.discover_modules), so the build's record names no module that
        # failed, and the outcome carries the status and the reason of the build itself.
        absent = module_text(STEP, imports=('Small.Defs', 'Small.Absent'))
        folder = self.candidate(modules={'Small/Step.lean': absent}, records={'Small/oddSum_succ.md': STEP_RECORD},
                                prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertFalse(result['ok'])
        self.assertTrue(result['build'])
        self.assertEqual(len(result['errors']), 1, result['errors'])
        self.assertRegex(result['errors'][0], r'^build: failed: .*Small\.Absent')
        self.assertEqual((result['added'], result['replaced'], result['entries']), ([], [], {}))
        # Lean gave no verdict on any module of this build, so the build is not kept: the same command on the
        # same files builds again, as it has to where a compile ended for a reason that is not in the files.
        work = self.root / 'work'
        first = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        again = canon_tool.build_candidate(self.instance, 'test', folder, work, 64, 120, 'peer')
        self.assertNotEqual(again['build'], first['build'])

    def test_a_candidate_with_a_check_error(self):
        session = self.session('peer')
        self.fill(session / 'output', modules={'Small/Step.lean': module_text(STEP)})
        self.with_line(session / 'output', 'Small.Step')
        code, summary = self.tool('prepare', session, '--timeout', 120)
        self.assertEqual(code, 1, summary)
        receipt = read_json(session / 'output/prepared.json')
        self.assertFalse(receipt['ok'])
        self.assertEqual(len(receipt['errors']), 1, receipt['errors'])
        self.assertRegex(receipt['errors'][0], r'Small\.oddSum_succ has no record; write records/Small/oddSum_succ\.md')
        self.assertEqual(receipt['added'], ['Small.oddSum_succ'])
        self.assertEqual(receipt['entries']['Small.oddSum_succ']['lean_proof'], 'complete')

    def test_a_replacement_that_leaves_no_declaration_is_refused(self):
        # The root stands in a module of its own (reference/canon.md). A replacement text that declares
        # nothing removes it, which the check before publication has to find: a declaration disappeared.
        folder = self.candidate(replace={'Small.root': '-- The statement was withdrawn.'}, prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertFalse(result['ok'], result)
        self.assertIn('declarations disappeared from the canon: Small.root', result['errors'])

    def test_a_replacement_under_another_name_is_refused(self):
        renamed = INFORMAL.replace('theorem root ', 'theorem root_two ').replace('have step := oddSum_succ\n  ', '')
        folder = self.candidate(replace={'Small.root': renamed}, prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertFalse(result['ok'])
        errors = '\n'.join(result['errors'])
        self.assertIn('declarations disappeared from the canon: Small.root', errors)
        self.assertIn('Small.root_two has no record', errors)

    def test_a_new_module_that_declares_a_name_of_the_canon_again_is_refused(self):
        # Another publication can bring a name into the canon after a candidate that declares the same name in a
        # module of its own was prepared. That module does not import the module in which the canon declares the
        # name, so it compiles, and the index would place the name in it. Here the text of the declaration is the
        # one the canon has and the candidate carries no record of it, so nothing else differs.
        again = ('/-- The sum of the first `n` odd numbers is the square of `n`. -/\n'
                 'theorem root (n : Nat) : oddSum n = n * n := by\n  sorry')
        folder = self.candidate(modules={'Small/Again.lean': module_text(again)}, prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertEqual(len(result['errors']), 1, result['errors'])
        self.assertIn('Small.root is declared in Small.Again but already exists in Small.Root', result['errors'][0])

    def test_a_module_outside_the_library_is_refused(self):
        # All modules live under one top-level name, the library (reference/canon.md), and the entries of
        # the index are the declarations of the instance's own library (design 8).
        other = 'module\n\n@[expose] public section\n\nnamespace Other\n\ntheorem thing : True := by\n  trivial\n\nend Other\n'
        folder = self.candidate(modules={'Other/Thing.lean': other}, records={'Other/thing.md': record_text('A thing.')},
                                prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertFalse(result['ok'], result)
        self.assertEqual(result['errors'], ['module Other/Thing.lean is outside the library. '
                                            'Put Lean code in Small.lean or in files under Small/'])
        self.assertIsNone(result['build'])  # refused before anything is compiled
        self.assertNotIn('Other.thing', result['added'])

    def test_prepare_resumes_a_separate_comparison_and_reports_its_failure_as_advice(self):
        session = self.session()
        output = session / 'output'
        self.fill(output, modules={'Small/Again.lean': module_text(
            'theorem again (n : Nat) : oddSum n = n * n := by\n  sorry')},
            records={'Small/again.md': record_text('A second statement of the root.')})
        self.with_line(output, 'Small.Again')
        wait = canon_tool.wait_build
        builds = []
        def pause(instance, build, timeout):
            builds.append(build)
            return wait(instance, build, 120) if len(builds) == 1 else None
        with patch.object(canon_tool, 'wait_build', side_effect=pause):
            self.assertEqual(self.tool('prepare', session)[0], 124)
        self.assertEqual(len(set(builds)), 2)
        with patch.object(canon_tool, 'start_build', side_effect=AssertionError('unnecessary rebuild')):
            code, summary = self.tool('prepare', session)
            self.assertEqual((code, summary['build']), (0, builds[0]))
            self.assertEqual(summary['matching_statements'], [['Small.again', 'Small.root']])
            def failed(instance, build, timeout):
                return dict(ok=False, build=build) if build == builds[1] else wait(instance, build, timeout)
            with patch.object(canon_tool, 'wait_build', side_effect=failed):
                code, summary = self.tool('prepare', session)
            self.assertEqual((code, summary['build'], summary['match_check_failed']), (0, builds[0], builds[1]))
            self.assertNotIn('matching_statements', summary)

    def test_proves_added_to_the_record_of_a_published_declaration(self):
        # Which declarations are proofs of one statement is stated in their records, and the check confirms by
        # compilation that the statements are the same (design 4.4, 5). For a declaration of the canon the
        # claim changes its standing, so it comes with the declaration listed in "replace".
        text = 'theorem root_again (n : Nat) : oddSum n = n * n := by\n  sorry'
        self.publish(self.candidate(modules={'Small/Again.lean': module_text(text)},
                                    records={'Small/root_again.md': record_text('The root once more.')}))
        self.assertIn('Small.root_again', Canon(self.instance).load_index()['entries'])
        record = {'Small/root_again.md': record_text('Another way to the root.', proves='Small.root')}
        alone = self.prepare(self.candidate(records=record, prepare=False), expect_ok=False)
        self.assertFalse(alone['ok'])
        self.assertTrue(any('Small.root_again: ' + UNTOUCHED in error for error in alone['errors']), alone['errors'])
        listed = self.prepare(self.candidate(records=record, replace={'Small.root_again': text}, prepare=False),
                              expect_ok=False)
        self.assertEqual(listed['errors'], [])
        self.assertEqual((listed['replaced'], listed['records']), (['Small.root_again'], ['Small.root_again']))

    def test_proves_is_confirmed_by_the_build(self):
        again = module_text('theorem root_again (n : Nat) : oddSum n = n * n := by\n  sorry\n\n'
                            'theorem other (n : Nat) : oddSum n = n + n := by\n  sorry')
        records = {'Small/root_again.md': record_text('Another way to the root.', proves='Small.root'),
                   'Small/other.md': record_text('Not the root.', proves='Small.root')}
        folder = self.candidate(modules={'Small/Again.lean': again}, records=records, prepare=False)
        result = self.prepare(folder, expect_ok=False)
        self.assertEqual(result['added'], ['Small.other', 'Small.root_again'])
        self.assertEqual(len(result['errors']), 1, result['errors'])
        self.assertRegex(result['errors'][0],
                         'Small.other: Lean did not confirm that its statement is the statement of Small.root')
        # `Small.Again` does not import the module of `Small.root`. The extraction that is asked about the two
        # claims imports that module, which the index names, beside the changed one, and no other module of
        # the canon: its compile loads every module it imports.
        (extraction,) = self.root.glob('prepare-*/lean/DoMathExtract.lean')
        self.assertEqual(re.findall(r'^import (\S+)$', extraction.read_text(encoding='utf-8'), re.MULTILINE),
                         ['Lean', 'Small.Again', 'Small.Root'])

    def test_a_build_asks_lean_again_about_the_confirmed_claims_of_the_declarations_it_reads_again(self):
        # `Small.halfAgain` is published as another proof of `Small.halfStep`, and Lean confirmed that in the
        # build of that publication. The answer is of the two statements as Lean read them then. A later candidate
        # whose build reads one of the two declarations again asks Lean about the pair again, whether or not a
        # record of the candidate makes the claim.
        statement = '(n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1)'
        claim = record_text('The step of the sum by another argument.', weight='unit', proof='Unfold the sum once.',
                            proves='Small.halfStep')
        self.publish(self.candidate(modules={'Small/Step.lean': module_text(theorem('halfStep', statement))},
                                    records={'Small/halfStep.md': record_text('The step of the sum.')}))
        self.publish(self.candidate(modules={'Small/Again.lean': module_text(theorem('halfAgain', statement))},
                                    records={'Small/halfAgain.md': claim}))
        pair = ('same', 'Small.halfAgain', 'Small.halfStep')
        self.assertIs(Canon(self.instance).load_index()['pairs']['|'.join(pair)], True)
        asked, start_build = [], canon_tool.start_build

        def started(*arguments, **options):
            asked.append(arguments[6] + options['standing'])
            return start_build(*arguments, **options)

        reworded = claim.replace('Unfold the sum once.', 'Unfold the sum at its last term.')
        candidates = (
            # The Lean proof of the declaration that makes the claim is replaced, and the canon's record stays.
            (dict(replace={'Small.halfAgain': theorem('halfAgain', statement, proof='rfl')}), [pair]),
            # Its written proof alone is replaced, with no Lean file. The candidate's record makes the claim, and
            # the pair is asked about once.
            (dict(replace={'Small.halfAgain': None}, records={'Small/halfAgain.md': reworded}), [pair]),
            # The Lean proof of the statement the claim is about is replaced.
            (dict(replace={'Small.halfStep': theorem('halfStep', statement, proof='rfl')}), [pair]),
            # A new module reads neither declaration again.
            (dict(modules={'Small/More.lean': module_text(theorem('more', ': oddSum 1 = 1'))},
                  records={'Small/more.md': record_text('The first odd number is one.')}), []))
        for parts, expected in candidates:
            with self.subTest(parts=sorted(parts)), patch('canon_tool.start_build', side_effect=started):
                del asked[:]
                result = self.prepare(self.candidate(prepare=False, **parts))
                self.assertEqual(asked, [expected])
                # The statements keep their hashes, so nothing is reported, and nothing is refused for the answer.
                self.assertEqual((result['ok'], result['statement_reports']), (True, []))

    def test_prepare_is_for_a_peer_or_an_organizer(self):
        for role in ('attempt', 'explore', 'formalizer', 'review'):
            session = self.session(role)
            self.fill(session / 'output', records={'Small/root.md': ROOT_RECORD})
            with self.subTest(role):
                with self.assertRaisesRegex(CanonError, 'Only a peer or organizer can run prepare'):
                    canon_tool.prepare(session, 64, 5)
                code, answer = self.tool('prepare', session)
                self.assertEqual(code, 1)
                self.assertIn('Only a peer or organizer can run prepare', answer['error'])
                self.assertFalse((session / 'output/prepared.json').exists())

    def test_an_organizer_change_is_checked_as_one(self):
        session = self.session('organizer', {'batch': []})
        output = session / 'output'
        agree = module_text('theorem agree (n : Nat) : oddSum n = oddSum n := by\n  sorry')
        self.fill(output, modules={'Small/Agree.lean': agree},
                  records={'Small/agree.md': record_text('The sum agrees with itself.')})
        write_json(output / 'organization.json', {**PASS, 'description_revision': 0, 'delete': ['Small.Root']})
        self.with_line(output, 'Small.Agree')
        code, summary = self.tool('prepare', session, '--timeout', 120)
        self.assertEqual(code, 1, summary)
        receipt = read_json(output / 'prepared.json')
        self.assertEqual(receipt['changed_modules'], ['Small.Agree'])
        self.assertEqual(receipt['added'], ['Small.agree'])
        errors = '\n'.join(receipt['errors'])
        self.assertEqual(len(receipt['errors']), 2, receipt['errors'])
        self.assertIn('declarations disappeared from the canon: Small.root', errors)
        self.assertIn('Small.agree is not proved in Lean from the allowed axioms: sorryAx', errors)

    def test_prepare_reports_a_statement_hash_that_changed_under_an_unchanged_text(self):
        # A theorem whose statement has a binder without a name, which Lean names after the module. An organizer
        # moves it to another module and leaves its text as it is.
        half = theorem('halfStep', '(n : Nat) [Inhabited Nat] : oddSum (n + 1) = oddSum n + (2 * n + 1)')
        self.publish(self.candidate(modules={'Small/Step.lean': module_text(half)},
                                    records={'Small/halfStep.md': record_text('The step of the sum.')}))
        held = Canon(self.instance).load_index()['entries']['Small.halfStep']
        session = self.session('organizer', {'batch': []})
        output = session / 'output'
        write_json(output / 'organization.json', {**PASS, 'description_revision': 0, 'delete': ['Small.Step']})
        write_json(output / 'change.json', {})
        write(output / 'rewrite/lean/Small/Sums/Step.lean', module_text(half))
        self.with_line(output, 'Small.Sums.Step')
        code, summary = self.tool('prepare', session, '--timeout', 120)
        # The change is in order, and the summary carries the report beside `ok`.
        self.assertEqual((code, summary['ok'], summary['errors']), (0, True, []), summary)
        report, = summary['statement_reports']
        self.assertEqual(report, {
            'declaration': 'Small.halfStep', 'kind': 'theorem', 'module_before': 'Small.Step',
            'module_after': 'Small.Sums.Step', 'source_text': 'unchanged',
            'statement_before': held['statement'], 'statement_after': held['statement'],
            'statement_hash_before': held['statement_hash'], 'statement_hash_after': report['statement_hash_after'],
            'match_hash': 'same', 'relations': []})
        self.assertNotEqual(report['statement_hash_after'], held['statement_hash'])
        receipt = read_json(output / 'prepared.json')
        self.assertEqual((receipt['ok'], receipt['statement_reports']), (True, [report]))
        # The transport check reads `ok` and passes a receipt that carries a report.
        self.assertEqual(prepared_candidate(output)['statement_reports'], [report])

    def test_an_organizer_that_prepares_before_it_has_written_organization_json_is_told_to_write_it(self):
        # The command reads organization.json for what a rearrangement deletes. Where the file is not there yet,
        # the answer says so in words, and no receipt is written.
        session = self.session('organizer', {'batch': []})
        output = session / 'output'
        write_json(output / 'change.json', {})  # the form reference/organizer-output.md gives an organizer's file
        code, answer = self.tool('prepare', session)
        self.assertEqual(code, 1, answer)
        self.assertIn('Write output/organization.json before running prepare', answer['error'])
        self.assertFalse((output / 'prepared.json').exists())
        # A file that is there and is not JSON is refused by its name.
        write(output / 'organization.json', '{not json')
        code, summary = self.tool('prepare', session)
        self.assertEqual(code, 1, summary)
        self.assertRegex(summary['errors'][0], r'^organization\.json is not JSON \(')

    def test_candidate_commands_recheck_publication_after_the_build(self):
        wait = canon_tool.wait_build

        def publish_during_wait(instance, build, timeout):
            outcome = wait(instance, build, timeout)
            self.assertTrue(outcome['ok'], outcome)
            self.note(f'The sum completes a square. Build {build}.')
            return outcome

        peer = self.session('peer')
        output = peer / 'output'
        self.fill(output, **self.induction())
        self.with_line(output, 'Small.Step')
        with patch('canon_tool.wait_build', side_effect=publish_during_wait):
            code, answer = self.tool('prepare', peer, '--timeout', 120)
        self.assertEqual(code, 1)
        self.assertIn('Run prepare again', answer['error'])
        self.assertFalse((output / 'prepared.json').exists())
        self.assertEqual(self.tool('prepare', peer, '--timeout', 120)[0], 0)
        review = self.session('review', {'kind': 'candidate', 'candidate': str(output)})
        with patch('canon_tool.wait_build', side_effect=publish_during_wait):
            code, answer = self.tool('verify', review, '--timeout', 120)
        self.assertEqual(code, 1)
        self.assertIn('Run verify again', answer['error'])
        self.assertFalse((review / 'work/verify/outcome.json').exists())
        self.assertEqual(self.tool('verify', review, '--timeout', 120)[0], 0)

    def test_verify_compiles_the_changed_modules_afresh(self):
        folder = self.candidate(**self.induction())  # the peer's own preparation compiled the modules once
        paths = Paths(self.instance)
        # Built again without the request to compile afresh, the modules come from the broker's cache.
        cached = canon_tool.build_candidate(self.instance, 'other', folder, self.root / 'again', 64, 120, 'peer')
        self.assertTrue(cached['ok'], cached['errors'])
        modules = job_record(paths, cached['build'])['modules']
        self.assertEqual({modules[name]['status'] for name in cached['changed_modules']}, {'cached'})

        session = self.session('review', {'kind': 'candidate', 'candidate': str(folder)})
        frozen = tree_hash(folder)
        with patch('canon_tool.check_applied', wraps=canon_tool.check_applied) as checked:
            code, summary = self.tool('verify', session, '--expect-mb', 96, '--timeout', 120)
        self.assertEqual(code, 0, summary)
        # The check is given the root of the instance, as `prepare` and the publication give it.
        root = read_json(self.instance / 'instance.json')['root']
        self.assertTrue(root)
        self.assertEqual(checked.call_args.kwargs['root'], root)
        outcome = read_json(session / 'work/verify/outcome.json')
        self.assertTrue(outcome['ok'])
        self.assertEqual(outcome['tree'], tree_hash(folder, skip=('prepared.json',)))
        self.assertEqual((outcome['changed_modules'], outcome['added'], outcome['replaced']),
                         (['Small.Root', 'Small.Step'], ['Small.oddSum_succ'], ['Small.root']))
        self.assertEqual(outcome['entries'], read_json(folder / 'prepared.json')['entries'])
        # The result holds what the check reported of statement hashes, as the receipt does: here nothing.
        self.assertEqual(outcome['statement_reports'], [])
        self.assertEqual(summary['build'], outcome['build'])
        self.assertEqual(summary['axioms'], {'Small.oddSum_succ': [], 'Small.root': ['sorryAx']})
        record = job_record(paths, outcome['build'])
        # The build was asked for with the estimate given on the command line.
        self.assertEqual((record['status'], record['session'], record['expect_mb']), ('finished', session.name, 96))
        for name in outcome['changed_modules']:
            self.assertEqual(record['modules'][name]['status'], 'finished', name)
            self.assertEqual(record['modules'][name]['exit_code'], 0, name)
            self.assertTrue(record['modules'][name].get('job'), name)
        # A module the candidate leaves as it is, is not compiled again: the review takes it from the cache.
        self.assertEqual(record['modules']['Small.Defs']['status'], 'cached')
        # The frozen candidate and the reviewing session's output are left as they were.
        self.assertEqual(tree_hash(folder), frozen)
        self.assertEqual(list((session / 'output').iterdir()), [])

    def test_verify_is_for_the_review_of_a_candidate(self):
        folder = self.candidate(records={'Small/root.md': ROOT_RECORD}, prepare=False)
        candidate = {'kind': 'candidate', 'candidate': str(folder)}
        for role, task in (('peer', candidate), ('organizer', candidate), ('attempt', candidate),
                           ('review', {'kind': 'comprehensive', 'concerns': []})):
            session = self.session(role, task)
            with self.subTest(role=role, kind=task['kind']):
                with self.assertRaisesRegex(CanonError, 'verify is for the review of a candidate'):
                    canon_tool.verify(session, 64, 5)
                code, answer = self.tool('verify', session)
                self.assertEqual(code, 1)
                self.assertIn('verify is for the review of a candidate', answer['error'])
                self.assertFalse((session / 'work/verify/outcome.json').exists())

    def test_an_unknown_build(self):
        with self.assertRaisesRegex(CanonError, 'unknown build'):
            build_outcome(self.instance, 'b' + uuid.uuid4().hex)

    def test_checkout_copies_the_module_root_into_the_session(self):
        session = self.session('attempt')
        canon = Canon(self.instance)
        files = lambda root: {p.relative_to(root).as_posix(): p.read_bytes() for p in Path(root).rglob('*') if p.is_file()}
        answer = canon_tool.checkout(session, 'work/canon')
        self.assertEqual(Path(answer['checked_out']).resolve(), (session / 'work/canon').resolve())
        self.assertEqual(answer['revision'], canon.load_index()['revision'])
        self.assertEqual(files(session / 'work/canon'), files(canon.lean))
        self.assertEqual(sorted(files(canon.lean)), ['Small/Defs.lean', 'Small/Root.lean'])
        # An empty folder that exists, given by its full path, through the command line.
        (session / 'work/empty').mkdir()
        code, answer = self.tool('checkout', session, session / 'work/empty')
        self.assertEqual((code, Path(answer['checked_out']).resolve()), (0, (session / 'work/empty').resolve()))
        self.assertEqual(files(session / 'work/empty'), files(canon.lean))

    def test_checkout_refuses_a_folder_outside_the_session(self):
        session = self.session('attempt')
        for target in (self.root / 'elsewhere', '../elsewhere', self.instance / 'canon/copy',
                       self.instance / 'sessions' / (session.name + '-other')):
            with self.subTest(target=str(target)):
                with self.assertRaisesRegex(CanonError, 'inside your session folder'):
                    canon_tool.checkout(session, target)
                self.assertFalse(Path(session / target).exists())
        code, answer = self.tool('checkout', session, self.root / 'elsewhere')
        self.assertEqual(code, 1)
        self.assertIn('inside your session folder', answer['error'])

    def test_checkout_refuses_a_folder_that_is_not_empty(self):
        session = self.session('attempt')
        own = write(session / 'work/mine/Draft.lean', 'theorem draft : True := trivial\n')
        with self.assertRaisesRegex(CanonError, 'is not empty'):
            canon_tool.checkout(session, 'work/mine')
        self.assertEqual(own.read_text(encoding='utf-8'), 'theorem draft : True := trivial\n')
        self.assertEqual([p.name for p in (session / 'work/mine').iterdir()], ['Draft.lean'])

    def test_checkout_and_prepare_keep_no_copy_made_while_a_publication_is_put_into_the_canon(self):
        # The runner's saved state as it stands between the save of a publication's commit and the save of its
        # installation, under a runner that is alive, for which this process stands in.
        session = self.session('attempt')
        state = read_json(self.instance / 'runner/state.json')
        write_json(self.instance / 'runner/state.json',
                   {**state, 'publication': {'stage': 'commit', 'changed': ['Small.Root'], 'removed': []}})
        write_json(self.instance / 'runner/process.json', {'process': process_identity(os.getpid())})
        code, answer = self.tool('checkout', session, session / 'work/canon')
        self.assertEqual(code, 1)
        self.assertIn('run the command again', answer['error'])
        self.assertFalse((session / 'work/canon').exists())
        folder = self.candidate(modules={'Small/Step.lean': module_text(STEP)},
                                records={'Small/oddSum_succ.md': STEP_RECORD}, prepare=False)
        with self.assertRaisesRegex(CanonError, 'run the command again'):
            canon_tool.build_candidate(self.instance, 'test', folder, self.root / 'work', 64, 5, 'peer')
        self.assertFalse((self.root / 'work/lean').exists())
        # Once the publication is installed the same command copies the canon.
        write_json(self.instance / 'runner/state.json', state)
        code, answer = self.tool('checkout', session, session / 'work/canon')
        self.assertEqual((code, answer['revision']), (0, Canon(self.instance).load_index()['revision']))

    def test_a_link_in_the_output_of_a_session_is_refused_by_the_transport_check(self):
        # A link leads out of the folder whose files are hashed and copied at publication, so the transport
        # check refuses an output that holds one, whichever form of directory link the system allowed.
        session = self.session('attempt').resolve()
        # The check of a producing session reads that session's folder alone: the research is not replayed for it.
        with patch('check.replay', side_effect=AssertionError('the research was replayed')):
            self.assertEqual(check_session(session), [])
        outside = self.root / 'outside'
        outside.mkdir()
        link = session / 'output' / 'linked'
        try:
            os.symlink(outside, link, target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                raise
            # Without the symlink privilege, a junction is the directory link Windows allows.
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], check=True, capture_output=True)
        self.assertEqual(check_session(session), ['filesystem links cannot be published: ' + str(link)])
        # The refusal is made before the roles part, so the output of every role is held to it: the same folder,
        # read as the output of a comprehensive review, is refused for the link before anything else of it is read.
        write_json(session / 'input.json', {**read_json(session / 'input.json'), 'role': 'review',
                                            'task': {'kind': 'comprehensive'}})
        self.assertEqual(check_session(session), ['filesystem links cannot be published: ' + str(link)])

    def test_the_transport_check_says_in_words_that_a_review_or_an_organizer_has_not_written_its_file_yet(self):
        # A review runs the check to see that its candidate is as it was assigned, before it has written its
        # assessment, and an organizer can run it before organization.json is there. The fault names the file
        # and carries neither the system's error text nor a path of this machine.
        for role, task, name in (('review', {'kind': 'comprehensive'}, 'assessment.json'),
                                 ('organizer', {'batch': []}, 'organization.json')):
            with self.subTest(role):
                session = self.session(role, task)
                self.assertEqual(check_session(session), [f'Missing file in output/ — {name}'])
                # Nor does it leave the name out where the file is there and is not JSON.
                write(session / 'output' / name, '{"reason": "$n \\log n$"}')
                [fault] = check_session(session)
                self.assertTrue(fault.startswith(name + ' is not JSON ('), fault)


if __name__ == '__main__':
    unittest.main()
