"""What sets an organizer off and what it says of its work: the changes it answers for, the log, and the account of q0."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import canon_index
from knowledge import replay
from runner import Runner
from runtime_support import read_json, write_json
from support import PASS, InstanceCase


class StudyTests(InstanceCase):
    def changes(self, count):
        return [self.note(f'Note {number}.')[0] for number in range(count)]

    def assigned(self):
        """The task the runner gives an organizer that it launches now."""
        job = {'role': 'organizer', 'pipeline': None, 'task': {}}
        with patch('context.assemble'):
            Runner(self.instance, self.skill).make_pack('sorganizer', job)
        return job['task']

    def test_the_changes_that_set_an_organizer_off_are_its_batch_and_no_older_change_is_assigned(self):
        # The published changes no organizer has answered for set one off, and are recorded as its batch. They are
        # the runner's account of what made the organizer due: nothing assigns older changes to study again,
        # since the organizer studies the whole research on the same footing.
        self.configure(organizer_every_records=2)
        first = self.changes(3)
        self.assertEqual(self.assigned(), {'batch': first, 'batch_frozen': True})
        self.organize()
        second = self.changes(1)
        self.assertEqual(self.assigned(), {'batch': second, 'batch_frozen': True})
        self.assertEqual(replay(self.instance)['organized'], {cid: 4 for cid in first})

    def test_the_runner_records_the_batch_whatever_the_output_says_of_it(self):
        # The organizer's output does not name its batch, and the transport check asks nothing of it. The
        # publication records the changes the runner gave the organizer, so a list in the output, as an older
        # guide asked for, changes nothing.
        from check import organization_check
        model, folder = replay(self.instance), self.root / 'out'
        folder.mkdir()
        organization_check(dict(PASS), folder, model)
        organization_check({**PASS, 'batch': ['cother'], 'reread': ['cother']}, folder, model)
        one, two = self.changes(2)
        oid, _ = self.organize(batch=[one, two], **{'reread': [one]})
        published = read_json(self.instance / 'knowledge/organizations' / oid / 'organization.json')
        self.assertEqual(published['batch'], [one, two])
        engine = Runner(self.instance, self.skill)
        three, = self.changes(1)
        sid = 'sstale'
        output = engine.session_dir(sid) / 'output'
        output.mkdir(parents=True)
        write_json(engine.session_dir(sid) / 'input.json', {
            'instance': str(self.instance), 'session': sid, 'role': 'organizer', 'pipeline': None,
            'task': {'batch': [three], 'batch_frozen': True}})
        write_json(output / 'organization.json', {**PASS, 'batch': [one]})
        oid, _ = self.publish_organization(engine.session_dir(sid))
        published = read_json(self.instance / 'knowledge/organizations' / oid / 'organization.json')
        self.assertEqual(published['batch'], [three])
        self.assertEqual(replay(self.instance)['organized'], {one: 3, two: 3, three: 5})

    def test_the_log_shows_what_the_organizer_wrote_above_the_changes_of_its_batch(self):
        one, two = self.changes(2)
        self.organize(title='One route', description='Both come down to one lemma.')
        three, = self.changes(1)
        reader = self.reader()

        def log(*args, expected=0):
            code, output = self.command_line('log', reader, *args)
            self.assertEqual(code, expected, (args, output))
            return output

        shown = log()
        lines = shown.splitlines()
        self.assertEqual(lines[0], 'Organized at revision 3 · One route')
        self.assertEqual(lines[1], '  Both come down to one lemma.')
        self.assertEqual([line.split(' ')[0] for line in lines[3:5]], [one, two])
        self.assertEqual(lines[6], 'Changes not yet grouped under an organizer’s published decision')
        self.assertTrue(lines[8].startswith(three + ' · revision 4'))
        self.assertNotIn('Review:', shown)
        # One change whole, and all of them.
        whole = log(two)
        self.assertTrue(whole.startswith(two))
        self.assertEqual(whole.splitlines()[1], '  Question explored: q0')
        self.assertIn('  Review: ', whole)
        self.assertNotIn(one, whole)
        full = log('--full')
        self.assertEqual(full.count('  Review: '), 3)
        self.assertIn('Both come down to one lemma.', full)
        self.assertIn('no published change has the ID', log('cnone', expected=1))
        # A log that is cut short says what it left out and keeps the heading of what it shows.
        cut = log('--last', '2')
        self.assertTrue(cut.startswith('1 earlier change not printed'))
        self.assertIn('Organized at revision 3', cut)
        self.assertNotIn(one, cut)
        # What an organizer wrote for which no change was waiting stands in its turn.
        self.organize()
        self.organize(title='The account', description='It is built around that lemma now.')
        self.assertEqual(log().splitlines()[-3:],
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
                                            'pipeline': None, 'task': {'batch': []}})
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
