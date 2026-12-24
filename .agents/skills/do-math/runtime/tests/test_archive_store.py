import contextlib
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import canon_tool
import restore_work
import runtime_support
from runtime_support import SHARED_FILE_BYTES, SHARED_LIST, Repeats, archive_work, shared_file


class ArchiveStoreTests(unittest.TestCase):
    """The archiver keeps a file that repeats in archived work/ once, and `restore` puts it back."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.instance = (Path(folder.name) / 'instance').resolve()
        (self.instance / 'runner').mkdir(parents=True)
        self.big = os.urandom(3 * SHARED_FILE_BYTES)
        self.digest = hashlib.sha256(self.big).hexdigest()
        runtime_support._READ_BACK.clear()

    def session(self, name, files):
        session = self.instance / 'sessions' / name
        for path, data in files.items():
            target = session / 'work' / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return session

    def archive(self, name, files, repeats=None):
        session = self.session(name, files)
        self.assertTrue(archive_work(session, repeats or Repeats(self.instance)))
        self.assertFalse((session / 'work').exists())
        return session

    def shared(self, session):
        with tarfile.open(session / 'work.tar.xz') as archive:
            return sorted(json.load(archive.extractfile(SHARED_LIST))['files']) if SHARED_LIST in archive.getnames() else []

    def stored(self):
        return sorted(path.stem for path in Repeats(self.instance).store.rglob('*') if path.is_file())

    def assert_restores(self, session, files):
        target = self.instance.parent / ('restored-' + session.name)
        restore_work.restore(session, target)
        self.assertEqual({path.relative_to(target / 'work').as_posix(): path.read_bytes()
                          for path in target.rglob('*') if path.is_file()}, files)

    # Which files go to the store

    def test_a_file_seen_for_the_first_time_stays_in_its_own_archive_and_its_next_copy_is_stored(self):
        files = {'script.py': self.big, 'notes.md': b'Small'}
        first, second, third = (self.archive(name, files) for name in ('s1', 's2', 's3'))
        self.assertEqual([self.shared(s) for s in (first, second, third)], [[], ['work/script.py'], ['work/script.py']])
        self.assertEqual(self.stored(), [self.digest])
        for session in (first, second, third):
            self.assert_restores(session, files)

    def test_one_pass_recognizes_the_copies_of_an_earlier_session_of_that_pass(self):
        repeats = Repeats(self.instance)
        self.archive('s1', {'a.bin': self.big}, repeats)
        self.assertEqual(self.shared(self.archive('s2', {'b.bin': self.big}, repeats)), ['work/b.bin'])

    def test_copies_within_one_session_are_stored_once_under_every_path(self):
        files = {'copy/자료/Big.lean': self.big, 'prepare/Big.lean': self.big, 'own.bin': os.urandom(SHARED_FILE_BYTES)}
        session = self.archive('s1', files)
        self.assertEqual(self.shared(session), ['work/copy/자료/Big.lean', 'work/prepare/Big.lean'])
        self.assertEqual(self.stored(), [self.digest])
        self.assert_restores(session, files)

    def test_small_files_stay_in_the_archive_even_if_they_repeat(self):
        small, limit = os.urandom(SHARED_FILE_BYTES - 1), os.urandom(SHARED_FILE_BYTES)
        session = self.archive('s1', {'a/s': small, 'b/s': small, 'a/l': limit, 'b/l': limit})
        self.assertEqual(self.shared(session), ['work/a/l', 'work/b/l'])

    def test_a_list_cut_short_by_an_interruption_is_read_and_continued(self):
        self.archive('s1', {'a.bin': self.big})
        with Repeats(self.instance).seen_path.open('a') as stream:
            stream.write('ab12')
        other = os.urandom(SHARED_FILE_BYTES)
        self.archive('s2', {'o.bin': other})
        self.assertEqual(self.shared(self.archive('s3', {'a.bin': self.big, 'o.bin': other})), ['work/a.bin', 'work/o.bin'])

    # What happens when something goes wrong

    def test_a_damaged_or_missing_stored_file_is_renewed_from_the_next_copy(self):
        files = {'x/Big.lean': self.big, 'y/Big.lean': self.big}
        first, path = self.archive('s1', files), shared_file(Repeats(self.instance).store, self.digest)
        whole = path.read_bytes()
        for n, damage in enumerate((b'not compressed', whole[:-40], lzma.compress(b'other content'), None)):
            with self.subTest(damage=damage if damage is None else len(damage)):
                path.unlink() if damage is None else path.write_bytes(damage)
                self.archive(f't{n}', files)
                self.assertEqual(path.read_bytes(), whole)
        self.assert_restores(first, files)

    def test_originals_stay_if_the_store_cannot_be_written_or_does_not_read_back(self):
        files = {'x/Big.lean': self.big, 'y/Big.lean': self.big}
        session = self.session('s1', files)
        with patch('runtime_support._keep_shared', side_effect=OSError(28, 'No space left')):
            with self.assertRaises(OSError):
                archive_work(session, Repeats(self.instance))
        with patch('runtime_support._keep_shared'):
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                archive_work(session, Repeats(self.instance))
        self.assertEqual((session / 'work/x/Big.lean').read_bytes(), self.big)
        self.assertEqual([p.name for p in session.iterdir()], ['work'])
        self.assertFalse(Repeats(self.instance).seen)
        self.assertTrue(archive_work(session, Repeats(self.instance)))
        self.assert_restores(session, files)

    def test_a_file_that_changes_after_the_scan_is_kept_and_its_new_content_is_not_stored_as_the_old(self):
        session, kept = self.session('s1', {'x/B': self.big, 'y/B': self.big}), runtime_support._keep_shared

        def changed(store, stream, digest):
            (session / 'work/x/B').write_bytes(b'x' * len(self.big))
            stream.seek(0)
            kept(store, stream, digest)

        with patch('runtime_support._keep_shared', side_effect=changed):
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                archive_work(session, Repeats(self.instance))
        self.assertEqual((session / 'work/x/B').read_bytes(), b'x' * len(self.big))
        with lzma.open(shared_file(Repeats(self.instance).store, self.digest)) as stream:
            self.assertEqual(stream.read(), self.big)  # from the copy that did not change

    def test_an_interrupted_removal_is_finished_only_while_the_store_is_whole(self):
        files = {'x/B': self.big, 'y/B': self.big, 'n.md': b'Small'}
        session = self.archive('s1', files)
        self.session('s1', {'x/B': self.big})
        shared_file(Repeats(self.instance).store, self.digest).rename(self.instance / 'away')
        with self.assertRaisesRegex(RuntimeError, 'does not match'):
            archive_work(session, Repeats(self.instance))
        self.assertTrue((session / 'work/x/B').exists())
        (self.instance / 'away').rename(shared_file(Repeats(self.instance).store, self.digest))
        self.assertTrue(archive_work(session, Repeats(self.instance)))
        self.assertFalse((session / 'work').exists())

    # Restoring

    def tool(self, *arguments, caller):
        out = io.TextIOWrapper(io.BytesIO(), encoding='utf-8', write_through=True)
        with patch('canon_tool.context', return_value=(Path(caller).resolve(), {}, self.instance)):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = canon_tool.main(['restore', str(caller), *map(str, arguments)])
        return code, out.buffer.getvalue().decode('utf-8')

    def test_a_session_lists_and_restores_what_it_names_under_names_it_can_paste(self):
        files = {'문헌/기록.md': b'log', 'copy/Big.lean': self.big, 'copy2/Big.lean': self.big, 'with space.txt': b's'}
        old, own = self.archive('s1', files), self.session('me', {'notes.md': b'mine'})
        code, answer = self.tool('s1', caller=own)
        self.assertEqual((code, answer.splitlines()), (0, sorted('work/' + name for name in files)))
        for n, name in enumerate(answer.splitlines()):
            code, reply = self.tool('s1', name, '--to', f'work/r{n}', caller=own)
            self.assertEqual((code, json.loads(reply)['restored']), (0, 1), name)
            self.assertEqual((own / f'work/r{n}' / name).read_bytes(), files[name[5:]])
        self.assertEqual(json.loads(self.tool(old, 'work\\copy\\', '--to', 'work/folder', caller=own)[1])['restored'], 1)
        self.assertFalse((own / 'work/folder/work/copy2').exists())
        self.assertEqual(json.loads(self.tool('s1', '--to', 'work/all', caller=own)[1])['restored'], 4)

    def test_restore_says_what_is_wrong_and_never_reports_a_part_as_the_whole(self):
        self.archive('s1', {'a/Big': self.big, 'b/Big': self.big, 'c.md': b'c'})
        own = self.session('me', {'notes.md': b'mine'})
        (own / 'work/used').mkdir()
        (own / 'work/used/f').write_bytes(b'mine')
        for arguments, reason in (
                (('s1', 'work/c.md', 'work/typo', '--to', 'work/n1'), 'no file under work/typo. The files under the other paths'),
                (('s1', 'work/typo', '--to', 'work/n2'), 'no file under work/typo.'),
                (('s1', 'work/c.md', '--to', 'work/used'), 'not empty'),
                (('s1', 'work/c.md', '--to', self.instance / 'x'), 'inside your session'),
                (('s1', 'work/c.md', '--to', '../s1/work'), 'inside your session'),
                (('me',), 'still in work/'), (('s9',), 'Check the session ID')):
            with self.subTest(arguments=arguments):
                code, answer = self.tool(*arguments, caller=own)
                self.assertNotEqual(code, 0)
                self.assertIn(reason, answer)
        self.assertEqual((own / 'work/used/f').read_bytes(), b'mine')
        code, answer = self.tool('s1', 'work/a', 'work/c.md', caller=own)
        self.assertEqual((code, answer.splitlines()), (0, ['work/a/Big', 'work/c.md']))  # no destination: a list only
        path = shared_file(Repeats(self.instance).store, self.digest)
        for n, word in enumerate(('damaged', 'missing')):
            path.write_bytes(b'damaged') if word == 'damaged' else path.unlink()
            code, answer = self.tool('s1', 'work/a', '--to', f'work/bad{n}', caller=own)
            self.assertNotEqual(code, 0)
            self.assertRegex(answer, f'a.*Big is {word}')
            self.assertFalse([p for p in (own / f'work/bad{n}').rglob('*') if p.is_file()])
            self.assertEqual(self.tool('s1', 'work/c.md', '--to', f'work/good{n}', caller=own)[0], 0)

    def test_the_operator_restores_outside_the_instance(self):
        self.archive('s1', {'c.md': b'c'})
        (self.instance / 'instance.json').write_text('{}', encoding='utf-8')
        outside = self.instance.parent / 'recovered'
        self.assertEqual(self.tool('s1', '--to', outside, caller=self.instance)[0], 0)
        self.assertEqual((outside / 'work/c.md').read_bytes(), b'c')
        code, answer = self.tool('s1', '--to', self.instance / 'inside', caller=self.instance)
        self.assertNotEqual(code, 0)
        self.assertIn('outside the instance', answer)

    def test_archives_written_without_the_store_restore_the_same_way(self):
        files = {'a/Big': self.big, 'b/Big': self.big}
        session = self.session('s1', files)
        archive_work(session)
        self.assertEqual((self.shared(session), self.stored()), ([], []))
        self.assert_restores(session, files)


if __name__ == '__main__':
    unittest.main()
