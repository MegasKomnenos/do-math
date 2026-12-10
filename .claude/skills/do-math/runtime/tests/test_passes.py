"""What an organizer studies and says of it: the older changes it is given, the log, and the account of q0."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_index
from knowledge import replay
from runner import Runner
from runtime_support import write_json
from support import PASS, InstanceCase


class StudyTests(InstanceCase):
    def changes(self, count):
        return [self.note(f'Note {number}.')[0] for number in range(count)]

    def assigned(self, engine):
        """What the runner gives an organizer that it launches now."""
        job = {'role': 'organizer', 'pipeline': None, 'task': {}}
        with patch('context.assemble'):
            engine.make_pack('sorganizer', job)
        return job['task']['batch'], job['task']['reread']

    def test_an_organizer_is_given_the_new_changes_and_those_studied_longest_ago(self):
        first = self.changes(3)
        engine = Runner(self.instance, self.skill)
        engine.settings['organizer_every_records'] = 2
        self.assertEqual(self.assigned(engine), (first, []))
        self.organize()
        second = self.changes(1)
        engine = Runner(self.instance, self.skill)
        engine.settings['organizer_every_records'] = 2
        # As many older changes as make an organizer due, in the order in which they were published.
        self.assertEqual(self.assigned(engine), (second, first[:2]))
        self.organize(batch=second, reread=first[:2])
        engine = Runner(self.instance, self.skill)
        engine.settings['organizer_every_records'] = 2
        # The one that was not studied again comes before those that just were.
        self.assertEqual(self.assigned(engine), ([], [first[2], first[0]]))

    def test_the_lists_are_those_that_were_assigned(self):
        from check import Invalid, organization_check
        model, folder = replay(self.instance), self.root / 'out'
        folder.mkdir()
        organization_check({**PASS, 'batch': [], 'reread': ['c1']}, folder, model, [], ['c1'])
        for given in ({}, {'reread': ['c2']}, {'reread': []}):
            with self.subTest(given=given), self.assertRaisesRegex(Invalid, 'task.reread'):
                organization_check({**PASS, 'batch': [], **given}, folder, model, [], ['c1'])

    def test_the_log_shows_what_the_organizer_wrote_above_the_changes_of_its_batch(self):
        one, two = self.changes(2)
        self.organize(title='One route', description='Both come down to one lemma.')
        three, = self.changes(1)
        shown = self.command_line('log', self.reader())[1]
        lines = shown.splitlines()
        self.assertEqual(lines[0], 'Organized at revision 3 · One route')
        self.assertEqual(lines[1], '  Both come down to one lemma.')
        self.assertEqual([line.split(' ')[0] for line in lines[3:5]], [one, two])
        self.assertEqual(lines[6], 'No organizer has written of these changes yet')
        self.assertTrue(lines[8].startswith(three + ' · revision 4'))
        self.assertNotIn('Review:', shown)
        # One change whole, and all of them.
        whole = self.command_line('log', self.reader(), two)[1]
        self.assertTrue(whole.startswith(two))
        self.assertIn('  Review: ', whole)
        self.assertNotIn(one, whole)
        full = self.command_line('log', self.reader(), '--full')[1]
        self.assertEqual(full.count('  Review: '), 3)
        self.assertIn('Both come down to one lemma.', full)
        self.assertIn('no published change has the ID', self.command_line('log', self.reader(), 'cnone')[1])
        # A log that is cut short says what it left out and keeps the heading of what it shows.
        cut = self.command_line('log', self.reader(), '--last', '2')[1]
        self.assertTrue(cut.startswith('1 earlier change not printed'))
        self.assertIn('Organized at revision 3', cut)
        self.assertNotIn(one, cut)
        # What an organizer wrote for which no change was waiting stands in its turn.
        self.organize()
        self.organize(title='The account', description='It is built around that lemma now.')
        self.assertEqual(self.command_line('log', self.reader())[1].splitlines()[-3:],
                         ['', 'Organized at revision 6 · The account', '  It is built around that lemma now.'])

    def test_the_organizers_account_of_q0_is_published_without_a_build_or_a_review(self):
        engine = Runner(self.instance, self.skill)
        session = engine.session_dir('saccount')
        output = session / 'output'
        (output / 'questions').mkdir(parents=True)
        (output / 'questions/q0.md').write_text('The sum grows by one odd number.\n', encoding='utf-8')
        write_json(output / 'change.json', {})
        write_json(output / 'organization.json', {**PASS, 'batch': []})
        write_json(session / 'input.json', {'instance': str(self.instance), 'session': 'saccount', 'role': 'organizer',
                                            'pipeline': None, 'task': {'batch': [], 'reread': []}})
        code, shown = self.command_line('prepare', session)
        self.assertEqual(code, 0, shown)
        with patch('runner.start_build') as built:
            self.publish_organization(session, engine)
        built.assert_not_called()
        self.assertEqual((self.instance / 'canon/questions/q0.md').read_text(encoding='utf-8'),
                         'The sum grows by one odd number.\n')  # no `## Review` stands beneath it

    def test_the_due_list_names_a_folder_whose_listing_is_very_long(self):
        model, summary = replay(self.instance), canon_index.read_summary(self.instance)
        model['modules'].append('Small.Sums.Zero')  # the canon of the fixture has no folder
        length = len(canon_index.folder_listing(model, summary, 'Small.Sums'))
        line = f'- Small.Sums · 1 module · 0 elements · {length:,} characters'
        for limit, named in ((length, []), (length - 1, [line])):
            with self.subTest(limit=limit), patch.object(canon_index, 'LONG_LISTING', limit):
                lines = canon_index.due_text(model, summary).splitlines()
                heading = f'Folders whose listing is longer than {limit:,} characters ({len(named)})'
                self.assertEqual(lines[lines.index(heading) + 2:], named)


if __name__ == '__main__':
    unittest.main()
