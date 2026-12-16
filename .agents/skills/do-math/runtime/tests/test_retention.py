import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from message_hook import HELD
from retention import capture, context_limit, conversation, output_limit, refusal
from runtime_support import archive_raw, archive_subagents, archive_work


class ArchiveTests(unittest.TestCase):
    def test_transient_directory_scan_failure_keeps_unarchived_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            nested = session / 'work/nested'
            nested.mkdir(parents=True)
            notes = nested / 'notes.md'
            payload = b'Mathematics that must survive a failed directory scan'
            notes.write_bytes(payload)
            original_scandir = os.scandir
            failed = False

            def scan(path):
                nonlocal failed
                if path == str(nested) and not failed:
                    failed = True
                    raise PermissionError('temporary directory scan failure')
                return original_scandir(path)

            with patch('runtime_support.os.scandir', side_effect=scan):
                with self.assertRaisesRegex(PermissionError, 'temporary directory scan failure'):
                    archive_work(session)
            self.assertTrue(failed)
            self.assertEqual(notes.read_bytes(), payload)
            self.assertFalse((session / 'work.tar.xz').exists())
            self.assertFalse((session / 'work.tar.xz.part').exists())

    def test_archived_work_preserves_bytes_and_directories_before_removing_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            work = session / 'work'
            (work / 'empty').mkdir(parents=True)
            (work / '자료').mkdir()
            payload = bytes(range(256)) * 300
            (work / '자료/calculation.bin').write_bytes(payload)
            (session / 'output').mkdir()
            (session / 'output/report.md').write_bytes(b'Retained report')
            self.assertTrue(archive_work(session))
            self.assertFalse(work.exists())
            with tarfile.open(session / 'work.tar.xz', 'r:xz') as archive:
                self.assertTrue(archive.getmember('work/empty').isdir())
                self.assertEqual(archive.extractfile('work/자료/calculation.bin').read(), payload)
            self.assertEqual((session / 'output/report.md').read_bytes(), b'Retained report')
            saved = (session / 'work.tar.xz').read_bytes()
            self.assertFalse(archive_work(session))
            self.assertEqual((session / 'work.tar.xz').read_bytes(), saved)

    def test_existing_archive_finishes_an_interrupted_removal_and_keeps_mismatched_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            work = session / 'work'
            (work / 'nested').mkdir(parents=True)
            (work / 'notes.md').write_bytes(b'Original mathematics')
            (work / 'nested/table.csv').write_bytes(b'n,value')
            self.assertTrue(archive_work(session))
            saved = (session / 'work.tar.xz').read_bytes()
            # A removal interrupted partway leaves part of work/, all of it already in the archive.
            (work / 'nested').mkdir(parents=True)
            (work / 'nested/table.csv').write_bytes(b'n,value')
            self.assertTrue(archive_work(session))
            self.assertFalse(work.exists())
            self.assertEqual((session / 'work.tar.xz').read_bytes(), saved)
            work.mkdir()
            (work / 'notes.md').write_bytes(b'Work absent from the existing archive')
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                archive_work(session)
            self.assertEqual((work / 'notes.md').read_bytes(), b'Work absent from the existing archive')
            self.assertEqual((session / 'work.tar.xz').read_bytes(), saved)

    def test_work_that_changed_while_it_was_archived_is_kept_and_no_archive_is_left(self):
        # Where a session was not contained, a computation it left behind can still write into work/ while
        # the archiver reads it (operator/recovery.md). The archive then holds other bytes than
        # the scan of work/ recorded, so nothing is removed and no archive is left to stand for work/; the
        # next pass archives work/ as it then is. Only the moment of that write is arranged, between the
        # scan and the writing of the archive; the archive is written and read back as in operation.
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            notes = session / 'work/notes.md'
            notes.parent.mkdir()
            notes.write_bytes(b'Mathematics as the scan read it')
            opened = tarfile.open

            def written_meanwhile(name, mode='r', **options):
                if mode.startswith('w'):
                    notes.write_bytes(b'Mathematics written after the scan')
                return opened(name, mode, **options)

            with patch('runtime_support.tarfile.open', side_effect=written_meanwhile):
                with self.assertRaisesRegex(RuntimeError, 'does not match'):
                    archive_work(session)
            self.assertEqual(notes.read_bytes(), b'Mathematics written after the scan')
            self.assertFalse((session / 'work.tar.xz').exists())
            self.assertFalse((session / 'work.tar.xz.part').exists())
            self.assertTrue(archive_work(session))
            with tarfile.open(session / 'work.tar.xz', 'r:xz') as archive:
                self.assertEqual(archive.extractfile('work/notes.md').read(), b'Mathematics written after the scan')

    def test_work_written_after_tar_read_the_last_file_survives(self):
        for target in ('notes.md', 'result.csv'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as tmp:
                session = Path(tmp)
                work = session / 'work'
                work.mkdir()
                (work / 'notes.md').write_bytes(b'Initial calculation')
                opened = tarfile.open

                def before_readback(name, mode='r', **options):
                    if mode.startswith('r'):
                        (work / target).write_bytes(b'Final calculation')
                    return opened(name, mode, **options)

                with patch('runtime_support.tarfile.open', side_effect=before_readback):
                    with self.assertRaisesRegex(RuntimeError, 'does not match'):
                        archive_work(session)
                self.assertEqual((work / target).read_bytes(), b'Final calculation')
                self.assertFalse((session / 'work.tar.xz').exists())
                self.assertTrue(archive_work(session))
                with tarfile.open(session / 'work.tar.xz', 'r:xz') as archive:
                    self.assertEqual(archive.extractfile('work/' + target).read(), b'Final calculation')


    def test_read_only_work_files_are_removed_once_archived(self):
        # Git creates its object files read-only, and Windows refuses to delete a read-only file;
        # a session that used Git in work/ must still have that work replaced by its archive.
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            stored = session / 'work/repo/.git/objects/ab/cdef'
            stored.parent.mkdir(parents=True)
            stored.write_bytes(b'A Git object')
            os.chmod(stored, stat.S_IREAD)
            self.assertTrue(archive_work(session))
            self.assertFalse((session / 'work').exists())
            with tarfile.open(session / 'work.tar.xz', 'r:xz') as archive:
                self.assertEqual(archive.extractfile('work/repo/.git/objects/ab/cdef').read(), b'A Git object')

    def test_work_that_holds_one_file_under_two_names_is_archived_under_both(self):
        # A hard link gives one file a second name, as Git does for the object files of a repository that it
        # clones from a folder of the same disk. The scan of work/ reads the content under each name, so the
        # archive has to hold a file under each name as well. The link, the archive and the read-back are real.
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            first = session / 'work/clone/table.csv'
            first.parent.mkdir(parents=True)
            first.write_bytes(b'n,value\n1,1\n')
            (session / 'work/origin').mkdir()
            try:
                os.link(first, session / 'work/origin/table.csv')
            except OSError:
                self.skipTest('this file system gives a file no second name')
            self.assertTrue(archive_work(session))
            self.assertFalse((session / 'work').exists())
            with tarfile.open(session / 'work.tar.xz', 'r:xz') as archive:
                for name in ('work/clone/table.csv', 'work/origin/table.csv'):
                    self.assertTrue(archive.getmember(name).isfile(), name)
                    self.assertEqual(archive.extractfile(name).read(), b'n,value\n1,1\n', name)

    def test_linked_work_and_linked_conversations_of_sub_agents_are_refused_and_left_in_place(self):
        # A link leads outside the session. Archiving through it and then removing work/ would
        # record or remove files the session does not own, so both forms of link are refused.
        def link(path, target):
            try:
                os.symlink(target, path, target_is_directory=True)
            except OSError:
                if os.name != 'nt':
                    raise
                # Without the symlink privilege, a junction is the directory link Windows allows.
                subprocess.run(['cmd', '/c', 'mklink', '/J', str(path), str(target)],
                               check=True, capture_output=True)
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / 'outside'
            outside.mkdir()
            (outside / 'shared.md').write_bytes(b'Mathematics outside the session')
            inner = Path(tmp) / 'inner'
            (inner / 'work').mkdir(parents=True)
            (inner / 'work/notes.md').write_bytes(b'Original mathematics')
            link(inner / 'work/linked', outside)
            whole = Path(tmp) / 'whole'
            whole.mkdir()
            link(whole / 'work', outside)
            for session, message in ((inner, 'contains a link'), (whole, 'inside its session folder')):
                with self.subTest(message=message):
                    with self.assertRaisesRegex(ValueError, message):
                        archive_work(session)
                    self.assertFalse((session / 'work.tar.xz').exists())
                    self.assertFalse((session / 'work.tar.xz.part').exists())
            self.assertEqual((inner / 'work/notes.md').read_bytes(), b'Original mathematics')
            self.assertEqual((outside / 'shared.md').read_bytes(), b'Mathematics outside the session')
            # The conversations of sub-agents are refused in the same way: where a link stands in the
            # place of subagents/, in the place of the folder above it, and inside subagents/.
            agents = Path(tmp) / 'agents'
            (agents / 'subagents').mkdir(parents=True)
            (agents / 'subagents/agent-a1.jsonl').write_bytes(b'A conversation outside the session')
            below, above, within = (Path(tmp) / name for name in ('below', 'above', 'within'))
            (below / 'transcript-0a').mkdir(parents=True)
            link(below / 'transcript-0a/subagents', agents / 'subagents')
            above.mkdir()
            link(above / 'transcript-0a', agents)
            (within / 'transcript-0a/subagents').mkdir(parents=True)
            (within / 'transcript-0a/subagents/agent-b2.jsonl').write_bytes(b'A conversation of the session')
            link(within / 'transcript-0a/subagents/linked', outside)
            for session, message in ((below, 'through a link'), (above, 'through a link'), (within, 'contains a link')):
                with self.subTest(session=session.name):
                    with self.assertRaisesRegex(ValueError, message):
                        archive_subagents(session)
                    self.assertFalse((session / 'subagents.tar.xz').exists())
                    self.assertFalse((session / 'subagents.tar.xz.part').exists())
            self.assertEqual((within / 'transcript-0a/subagents/agent-b2.jsonl').read_bytes(),
                             b'A conversation of the session')
            self.assertEqual((agents / 'subagents/agent-a1.jsonl').read_bytes(), b'A conversation outside the session')

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'a named pipe in a folder is a file of POSIX')
    def test_work_that_holds_a_named_pipe_is_refused_and_left_in_place(self):
        # A script of a session can leave a named pipe in work/. A pipe has no content to archive, and opening
        # one that nobody writes to waits without an end: the archiver would stand still under its lock, and no
        # later pass would archive any session (runner.archive_finished). The pipe is real. The archiving runs
        # in a thread, so that a wait at the pipe fails the test; a writer that comes and goes then ends that wait.
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            (session / 'work').mkdir()
            (session / 'work/notes.md').write_bytes(b'Original mathematics')
            os.mkfifo(session / 'work/pipe')
            raised = []

            def archive():
                try:
                    archive_work(session)
                except Exception as exc:
                    raised.append(exc)

            thread = threading.Thread(target=archive, daemon=True)
            thread.start()
            thread.join(10)
            if thread.is_alive():
                os.close(os.open(session / 'work/pipe', os.O_WRONLY))
                thread.join(10)
                self.fail('the archiver waited at the named pipe')
            self.assertEqual([type(exc) for exc in raised], [ValueError])
            self.assertIn('is not a regular file', str(raised[0]))
            self.assertEqual((session / 'work/notes.md').read_bytes(), b'Original mathematics')
            self.assertFalse((session / 'work.tar.xz').exists())
            self.assertFalse((session / 'work.tar.xz.part').exists())

    def test_the_raw_conversation_is_replaced_by_its_archive_and_everything_else_stays(self):
        # The raw conversation is the CLI stream of each turn and the copied transcript file. What a reader
        # opens first stays in the folder: the readable conversation, the receipt that names the raw files,
        # the folder the readable conversation points into, and whatever else a turn left.
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        raw = {'cli.stdout.jsonl': b'{"type": "assistant"}\n' * 400,
               'turns/0001/cli.stdout.jsonl': 'A resumed turn about ℕ.\n'.encode('utf-8'),
               'transcript-' + identity + '.jsonl': bytes(range(256)) * 300}
        kept = {'cli.stderr.log': b'', 'turns/0001/prompt.txt': b'Resume.',
                'conversation.md': b'# Retained conversation\n', 'retention.json': b'{}',
                'transcript-' + identity + '/subagents/agent-a1.jsonl': b'{"type": "assistant"}\n',
                'output/report.md': b'Retained report'}
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            for name, content in {**raw, **kept}.items():
                (session / name).parent.mkdir(parents=True, exist_ok=True)
                (session / name).write_bytes(content)
            self.assertTrue(archive_raw(session))
            for name in raw:
                self.assertFalse((session / name).exists(), name)
            for name, content in kept.items():
                self.assertEqual((session / name).read_bytes(), content, name)
            with tarfile.open(session / 'raw.tar.xz', 'r:xz') as archive:
                self.assertEqual(sorted(archive.getnames()), sorted(raw))
                for name, content in raw.items():
                    self.assertEqual(archive.extractfile(name).read(), content, name)
            self.assertFalse((session / 'raw.tar.xz.part').exists())
            saved = (session / 'raw.tar.xz').read_bytes()
            self.assertFalse(archive_raw(session))
            # A removal interrupted partway leaves a raw file that the archive already holds.
            (session / 'cli.stdout.jsonl').write_bytes(raw['cli.stdout.jsonl'])
            self.assertTrue(archive_raw(session))
            self.assertFalse((session / 'cli.stdout.jsonl').exists())
            # A raw file that the archive does not hold as it stands is kept, and so is the archive.
            (session / 'cli.stdout.jsonl').write_bytes(b'A stream that the archive does not hold')
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                archive_raw(session)
            self.assertEqual((session / 'cli.stdout.jsonl').read_bytes(), b'A stream that the archive does not hold')
            self.assertEqual((session / 'raw.tar.xz').read_bytes(), saved)

    def test_the_conversations_of_sub_agents_are_replaced_by_their_archive_and_the_tool_outputs_stay(self):
        # The Claude CLI keeps the conversation of each sub-agent of a session under subagents/, in
        # the folder that capture copies as transcript-<id>/. That subagents/ goes into subagents.tar.xz with
        # the directories in it. The tool outputs beside it, which the readable conversation points to, stay.
        # The session here already has its raw.tar.xz, as one whose raw conversation an earlier pass packed:
        # an existing archive is never overwritten, so the conversations go into an archive of their own.
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        folder = 'transcript-' + identity + '/subagents'
        raw = {'cli.stdout.jsonl': b'{"type": "assistant"}\n', 'transcript-' + identity + '.jsonl': b'{"type": "user"}\n'}
        packed = {folder + '/agent-a1.jsonl': b'{"type": "assistant"}\n' * 400,
                  folder + '/agent-a1.meta.json': b'{"agentType": "general-purpose"}',
                  folder + '/자료/agent-b2.jsonl': 'A delegated check about ℕ.\n'.encode('utf-8')}
        kept = {'transcript-' + identity + '/tool-results/call1.txt': b'The full output.',
                'conversation.md': b'# Retained conversation\n', 'retention.json': b'{}'}
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            for name, content in {**raw, **packed, **kept}.items():
                (session / name).parent.mkdir(parents=True, exist_ok=True)
                (session / name).write_bytes(content)
            (session / folder / 'empty').mkdir()
            self.assertTrue(archive_raw(session))
            earlier = (session / 'raw.tar.xz').read_bytes()
            self.assertTrue(archive_subagents(session))
            self.assertFalse((session / folder).exists())
            for name, content in kept.items():
                self.assertEqual((session / name).read_bytes(), content, name)
            self.assertEqual((session / 'raw.tar.xz').read_bytes(), earlier)
            with tarfile.open(session / 'subagents.tar.xz', 'r:xz') as archive:
                self.assertEqual(sorted(archive.getnames()), sorted([folder, folder + '/empty', folder + '/자료', *packed]))
                self.assertTrue(archive.getmember(folder + '/empty').isdir())
                for name, content in packed.items():
                    self.assertEqual(archive.extractfile(name).read(), content, name)
            self.assertFalse((session / 'subagents.tar.xz.part').exists())
            saved = (session / 'subagents.tar.xz').read_bytes()
            self.assertFalse(archive_subagents(session))
            # A removal interrupted partway leaves part of subagents/, all of it already in the archive.
            (session / folder).mkdir()
            (session / folder / 'agent-a1.jsonl').write_bytes(packed[folder + '/agent-a1.jsonl'])
            self.assertTrue(archive_subagents(session))
            self.assertFalse((session / folder).exists())
            # A conversation that the archive does not hold as it stands is kept, and so is the archive.
            (session / folder).mkdir()
            (session / folder / 'agent-a1.jsonl').write_bytes(b'A conversation that the archive does not hold')
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                archive_subagents(session)
            self.assertEqual((session / folder / 'agent-a1.jsonl').read_bytes(),
                             b'A conversation that the archive does not hold')
            self.assertEqual((session / 'subagents.tar.xz').read_bytes(), saved)


class RetentionTests(unittest.TestCase):
    def test_native_reasoning_preserves_readable_content_with_and_without_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [
                {'type': 'response_item', 'payload': {'type': 'reasoning', 'summary': [],
                 'content': [{'type': 'reasoning_text', 'text': 'An argument without a summary.'}]}},
                {'type': 'response_item', 'payload': {'type': 'reasoning',
                 'summary': [{'type': 'summary_text', 'text': 'A short summary.'}],
                 'content': [{'type': 'reasoning_text', 'text': 'The necessary hypothesis absent from that summary.'}],
                 'encrypted_content': 'OPAQUE_TRANSPORT'}},
                {'type': 'response_item', 'payload': {'type': 'reasoning', 'summary': [],
                 'encrypted_content': 'OPAQUE_ONLY'}},
            ]
            source = root / 'native.jsonl'
            raw = ('\n'.join(json.dumps(row) for row in rows) + '\n').encode('utf-8')
            source.write_bytes(raw)
            destination = root / 'conversation.md'
            self.assertEqual(conversation(source, destination, True), 2)
            body = destination.read_text(encoding='utf-8')
            self.assertIn('An argument without a summary.', body)
            self.assertIn('A short summary.', body)
            self.assertIn('The necessary hypothesis absent from that summary.', body)
            self.assertNotIn('OPAQUE_TRANSPORT', body)
            self.assertNotIn('OPAQUE_ONLY', body)
            self.assertEqual(source.read_bytes(), raw)

    def test_native_messages_and_tool_output_are_not_truncated_or_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            middle = 'begin\n' + ('a' * 4000) + 'THE DECISIVE MIDDLE' + ('z' * 4000) + '\nend'
            rows = [
                {'type': 'event_msg', 'payload': {'type': 'agent_message', 'message': 'Duplicated transport event'}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'The mathematical account.'}]}},
                {'type': 'response_item', 'payload': {'type': 'custom_tool_call', 'name': 'exec', 'input': 'print(1 + 1)'}},
                {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output', 'output': middle}},
                {'type': 'response_item', 'payload': {'type': 'reasoning', 'summary': [], 'encrypted_content': 'OPAQUE_TRANSPORT'}},
                # The summary that took the place of the conversation at a compaction is an item of the record.
                {'type': 'compacted', 'payload': {'message': 'Summary of the conversation so far: the bound holds for every n up to 7.'}},
            ]
            source = root / 'native.jsonl'
            source.write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
            target = root / 'conversation.md'
            self.assertEqual(conversation(source, target, True), 4)
            result = target.read_text(encoding='utf-8')
            self.assertIn(middle, result)
            self.assertIn('The mathematical account.', result)
            self.assertIn('print(1 + 1)', result)
            self.assertIn('Summary of the conversation so far: the bound holds for every n up to 7.', result)
            self.assertNotIn('Duplicated transport event', result)
            self.assertNotIn('OPAQUE_TRANSPORT', result)

    @staticmethod
    def read(call, path, returned, **given):
        """The two rows of a Claude transcript for one call of the Read tool: the call, and what it returned."""
        return [{'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                    {'type': 'tool_use', 'id': call, 'name': 'Read', 'input': {'file_path': str(path), **given}}]}},
                {'type': 'user', 'message': {'role': 'user', 'content': [
                    {'type': 'tool_result', 'tool_use_id': call, 'content': returned}]}}]

    def test_what_a_claude_session_read_of_its_own_pack_is_left_out_of_the_readable_conversation(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            rows = (self.read('call1', session / 'pack.md', '501\tTHE GUIDES OF THE PACK', offset=501)
                    + self.read('call2', session / 'output/report.md', '501\tThe bound holds for every n up to 7.',
                                offset=501)
                    # A path that is not absolute is one in the session's folder, and not in the runner's.
                    + self.read('call3', 'pack.md', '501\tTHE GUIDES OF THE PACK', offset=501))
            source = session / 'transcript.jsonl'
            source.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
            self.assertEqual(conversation(source, session / 'conversation.md', True), 6)
            body = (session / 'conversation.md').read_text(encoding='utf-8')
            # The call stays, with the file and the range it read; what it returned of the pack stands beside
            # the conversation as pack.md. What the other call returned is retained: no file holds it.
            self.assertIn('file_path:\n' + str(session / 'pack.md') + '\noffset:\n501', body)
            self.assertNotIn('THE GUIDES OF THE PACK', body)
            self.assertIn('For this read, see the requested range in pack.md in this folder.', body)
            self.assertIn('The bound holds for every n up to 7.', body)

    def test_a_failed_read_of_the_pack_keeps_the_actual_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            rows = self.read('failed', session / 'pack.md', 'Access denied while opening the pack.')
            rows[1]['message']['content'][0]['is_error'] = True
            source = session / 'transcript.jsonl'
            raw = '\n'.join(json.dumps(row) for row in rows)
            source.write_text(raw, encoding='utf-8')
            target = session / 'conversation.md'
            self.assertEqual(conversation(source, target, True), 2)
            body = target.read_text(encoding='utf-8')
            self.assertIn('Access denied while opening the pack.', body)
            self.assertNotIn('For this read, see the requested range', body)
            self.assertEqual(source.read_text(encoding='utf-8'), raw)

    def test_the_bytes_of_a_file_that_a_tool_returned_as_base64_are_left_out_of_the_readable_conversation(self):
        # The Claude CLI records an image or a PDF that the Read tool returned as a block that carries the bytes
        # of the file as base64: those of one scanned page are more than a hundred thousand characters, and no
        # reader of the conversation can use them. A line with the type and the size stands in their place.
        # The call, which names the file, and the text that a result carries beside the bytes are retained.
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)
            page, paper = 'UEFHRUJZVEVT' * 100, 'UERGQllURVM=' * 100
            rows = (self.read('call1', session / 'work/page.png', [
                        {'type': 'image', 'source': {'type': 'base64', 'data': page, 'media_type': 'image/png'}}])
                    + self.read('call2', session / 'work/paper.pdf', [
                        {'type': 'text', 'text': 'PDF file read: paper.pdf (95.9KB)'},
                        {'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf',
                                                        'data': paper}}]))
            source = session / 'transcript.jsonl'
            source.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
            self.assertEqual(conversation(source, session / 'conversation.md', True), 4)
            body = (session / 'conversation.md').read_text(encoding='utf-8')
            self.assertNotIn(page, body)
            self.assertNotIn(paper, body)
            for kind in ('image/png', 'application/pdf'):
                self.assertIn(f'source:\nThe raw record contains the omitted file bytes ({kind}, 1,200 characters of base64).', body)
            self.assertIn('file_path:\n' + str(session / 'work/page.png'), body)
            self.assertIn('PDF file read: paper.pdf (95.9KB)', body)

    def test_what_a_claude_session_read_under_the_output_of_an_ended_session_is_left_out_where_the_file_holds_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / 'sessions'
            session, earlier, at_work = sessions / 'sA', sessions / 'sB', sessions / 'sC'
            files = {
                # The session before this one on the task, which the runner has retained. Its report has the line
                # ends of Windows, which the Read tool takes off.
                earlier / 'retention.json': b'{}',
                earlier / 'output/report.md': b'# Report\r\nTHE BOUND OF THE EARLIER SESSION\r\nIts proof.\r\n',
                # The session whose conversation is written, as it left its folder: a report that it changed
                # after it had read it, a Lean file that it did not change, and a note under work/.
                session / 'output/report.md': b'# Report\nTHE BOUND AS THE SESSION LEFT IT\n',
                session / 'output/lean/Bound.lean': b'theorem THE_STATEMENT_LEFT_AS_IT_WAS : True := trivial\n',
                session / 'work/notes.md': b'THE NOTE UNDER WORK\n',
                # A session that the runner has not retained, which may write to its report again.
                at_work / 'output/report.md': b'THE REPORT OF A SESSION AT WORK\n',
                # A file of the canon, which stands outside the folders of the sessions.
                Path(tmp) / 'canon/lean/Small/Bound.lean': b'theorem THE_STATEMENT_OF_THE_CANON : True := trivial\n',
            }
            for path, data in files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            lean = '1\ttheorem THE_STATEMENT_LEFT_AS_IT_WAS : True := trivial\n2\t'
            rows = (self.read('call1', earlier / 'output/report.md',
                              '2\tTHE BOUND OF THE EARLIER SESSION\n3\tIts proof.', offset=2, limit=2)
                    + self.read('call2', session / 'output/lean/Bound.lean', lean)
                    + self.read('call3', 'output/lean/Bound.lean', lean)
                    + self.read('call4', session / 'output/report.md', '1\t# Report\n2\tTHE BOUND AS FIRST WRITTEN\n3\t')
                    + self.read('call5', session / 'work/notes.md', '1\tTHE NOTE UNDER WORK\n2\t')
                    + self.read('call6', at_work / 'output/report.md', '1\tTHE REPORT OF A SESSION AT WORK\n2\t')
                    + self.read('call7', earlier / 'output/report.md',
                                'File content (419.5KB) exceeds maximum allowed size (256KB).')
                    + self.read('call8', Path(tmp) / 'canon/lean/Small/Bound.lean',
                                '1\ttheorem THE_STATEMENT_OF_THE_CANON : True := trivial\n2\t'))
            source = session / 'transcript.jsonl'
            source.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
            self.assertEqual(conversation(source, session / 'conversation.md', True), 16)
            body = (session / 'conversation.md').read_text(encoding='utf-8')

            def left_out(path, first, last):
                return (f'content:\nSee lines {first} to {last} of {path}. They matched this result at capture. '
                        'The file’s SHA-256 was '
                        + hashlib.sha256(files[path]).hexdigest() + '.')
            # What the session read of the earlier report stands in that report. The line in its place names
            # the file, the lines and the hash of the file, and the call stays with the range it asked for.
            self.assertIn(left_out(earlier / 'output/report.md', 2, 3), body)
            self.assertNotIn('THE BOUND OF THE EARLIER SESSION', body)
            self.assertIn('file_path:\n' + str(earlier / 'output/report.md') + '\noffset:\n2\nlimit:\n2', body)
            # So does what it read of a file it left under its own output/ as it was, by either path. The file
            # ends with a newline, and the tool returns the empty line after it.
            self.assertEqual(body.count(left_out(session / 'output/lean/Bound.lean', 1, 2)), 2)
            self.assertNotIn('THE_STATEMENT_LEFT_AS_IT_WAS', body)
            # Retained whole: what the report held before the session changed it, what a file under work/
            # holds, what the report of a session that may write again holds, a result that is no lines, and
            # what a file outside the folders of the sessions holds, as a file of the canon is.
            self.assertIn('2\tTHE BOUND AS FIRST WRITTEN', body)
            self.assertIn('1\tTHE NOTE UNDER WORK', body)
            self.assertIn('1\tTHE REPORT OF A SESSION AT WORK', body)
            self.assertIn('File content (419.5KB) exceeds maximum allowed size (256KB).', body)
            self.assertIn('1\ttheorem THE_STATEMENT_OF_THE_CANON', body)
            self.assertEqual(body.count('content:\nSee lines'), 3)

    def test_the_pack_that_a_first_prompt_carries_is_left_out_of_the_readable_conversation(self):
        # A message that carries the whole text of the pack.md beside the conversation shows one line in its place,
        # and what the message holds besides stays, as the lines before the pack here. The pack of a session is its
        # first prompt whole (context.assemble). The first form is the one in which the Claude CLI records a
        # prompt, a string with every character it was given. The second is a list of text blocks, from a CLI
        # that drops the newline at the end of a prompt.
        pack = '# Your do-math session\n\nTHE GUIDES OF THE PACK\n\n# Executable commands\n'
        opening = 'You are a do-math attempt session.\n\n'
        prompts = {'string': {'type': 'user', 'message': {'role': 'user', 'content': opening + pack}},
                   'blocks': {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user', 'content': [
                       {'type': 'input_text', 'text': opening + pack.rstrip('\n')}]}}}
        # A message that quotes a part of the pack is retained as it is.
        quoting = {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'text', 'text': 'My pack ends with the heading "# Executable commands".'}]}}
        for form, prompt in prompts.items():
            with self.subTest(form=form), tempfile.TemporaryDirectory() as tmp:
                session = Path(tmp)
                (session / 'pack.md').write_bytes(pack.encode('utf-8'))
                source = session / 'transcript.jsonl'
                source.write_text('\n'.join(json.dumps(row) for row in (prompt, quoting)), encoding='utf-8')
                self.assertEqual(conversation(source, session / 'conversation.md', True), 2)
                body = (session / 'conversation.md').read_text(encoding='utf-8')
                # The opening lines stay, and a line that names pack.md stands where the pack stood.
                self.assertIn(opening + 'For the full launch message, see pack.md in this folder.', body)
                self.assertNotIn('THE GUIDES OF THE PACK', body)
                self.assertIn('My pack ends with the heading "# Executable commands".', body)

    def test_malformed_native_payload_does_not_hide_later_messages_and_tool_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [{'type': 'response_item', 'payload': value}
                    for value in (None, [], 'invalid', 42)]
            rows += [
                # Half of a surrogate pair, as a text cut between the two halves leaves it. json.dumps writes it as
                # the escape \ud835, and the line parses to a character that UTF-8 does not encode.
                {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output',
                 'output': 'A goal cut after half of a character: \ud835'}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                 'content': [{'type': 'output_text', 'text': 'A recoverable mathematical result.'}]}},
                {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output',
                 'output': 'The calculation supporting the result.'}},
            ]
            source = root / 'native.jsonl'
            raw = ('\n'.join(json.dumps(row) for row in rows) + '\n').encode('utf-8')
            source.write_bytes(raw)
            target = root / 'conversation.md'
            self.assertEqual(conversation(source, target, True), 3)
            body = target.read_text(encoding='utf-8')
            # The half is retained as the escape it arrived as, and what follows it is retained whole.
            self.assertIn('A goal cut after half of a character: \\ud835', body)
            self.assertIn('A recoverable mathematical result.', body)
            self.assertIn('The calculation supporting the result.', body)
            self.assertEqual(source.read_bytes(), raw)

    def test_capture_finds_native_transcripts_and_prefers_them_to_cli_text(self):
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        message = 'The original argument uses ℕ, including zero.'
        tool_output = 'begin\n' + 'a' * 4000 + 'DECISIVE MIDDLE' + 'z' * 4000 + '\nend'
        for provider in ('codex', 'claude'):
            for configured in (False, True):
                with self.subTest(provider=provider, configured=configured), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    profile = root / 'profile'
                    session = root / 'session'
                    session.mkdir()
                    storage = root / 'configured' if configured else profile / ('.codex' if provider == 'codex' else '.claude')
                    if provider == 'codex':
                        native = storage / 'sessions/2026/11/05' / ('rollout-' + identity + '.jsonl')
                        announcement = {'type': 'thread.started', 'thread_id': identity}
                        rows = [
                            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                             'content': [{'type': 'output_text', 'text': message}]}},
                            {'type': 'response_item', 'payload': {'type': 'custom_tool_call_output', 'output': tool_output}},
                        ]
                        stream_item = {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'TRANSPORT_ONLY'}}
                    else:
                        native = storage / 'projects/project' / (identity + '.jsonl')
                        announcement = {'type': 'system', 'session_id': identity}
                        # The report of a sub-agent that finished while the session was at work in a turn, and
                        # a message that the session's hook handed it. The CLI records each as an attachment and as
                        # no message. Beside the message it records what the hook printed, which holds the same text
                        # once more; that and an attachment of any other type are records of the CLI's own.
                        report = 'The delegated check found no counterexample for n up to 9.'
                        handed = 'Message from the operator of this research:\nThe bound is wanted for odd n as well.'
                        rows = [
                            {'type': 'assistant', 'message': {'model': 'claude-model', 'role': 'assistant',
                             'content': [{'type': 'text', 'text': message}], 'stop_reason': 'end_turn',
                             'usage': {'input_tokens': 2, 'cache_read_input_tokens': 861766}}},
                            {'type': 'user', 'message': {'role': 'user',
                             'content': [{'type': 'tool_result', 'tool_use_id': 'call1', 'content': tool_output}]}},
                            {'type': 'attachment', 'attachment': {
                                'type': 'queued_command', 'commandMode': 'task-notification',
                                'prompt': '<task-notification>\n<result>' + report + '</result>\n</task-notification>'}},
                            {'type': 'attachment', 'attachment': {
                                'type': 'hook_success', 'hookEvent': 'PostToolBatch', 'stdout': 'HOOK_OUTPUT_ONLY'}},
                            {'type': 'attachment', 'attachment': {
                                'type': 'hook_additional_context', 'hookEvent': 'PostToolBatch', 'content': [handed]}},
                            {'type': 'attachment', 'attachment': {'type': 'deferred_tools_record',
                                                                  'entries': ['CLI_RECORD_ONLY']}},
                            # Two thinking blocks as the CLI records them: one of which it kept the signature
                            # alone, which holds nothing to read, and one whose text it kept.
                            {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                                {'type': 'thinking', 'thinking': '', 'signature': 'SIGNATURE_ALONE'}]}},
                            {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                                {'type': 'thinking', 'thinking': 'The bound needs n at least 2 here.',
                                 'signature': 'SIGNATURE_BESIDE_TEXT'}]}},
                        ]
                        stream_item = {'type': 'assistant', 'message': {'content': 'TRANSPORT_ONLY'}}
                    native.parent.mkdir(parents=True)
                    raw = ('\n'.join(json.dumps(row, ensure_ascii=False) for row in rows) + '\n').encode('utf-8')
                    native.write_bytes(raw)
                    (session / 'cli.stdout.jsonl').write_text(
                        '\n'.join(json.dumps(row) for row in (announcement, stream_item)), encoding='utf-8')
                    (session / 'cli.stderr.log').write_text('', encoding='utf-8')
                    environment = {('CODEX_HOME' if provider == 'codex' else 'CLAUDE_CONFIG_DIR'): str(storage)} if configured else {}
                    with patch.dict(os.environ, environment, clear=True), patch('retention.Path.home', return_value=profile):
                        receipt = capture(session, provider)
                    copied = 'transcript-' + identity + '.jsonl'
                    self.assertEqual(receipt['native_transcripts'], [copied])
                    self.assertEqual((session / copied).read_bytes(), raw)
                    self.assertTrue(receipt['cli_activity'])
                    self.assertIsNone(receipt['limitation'])
                    self.assertEqual(receipt['conversation_items'], 5 if provider == 'claude' else 2)
                    body = (session / receipt['conversation']).read_text(encoding='utf-8')
                    self.assertIn(message, body)
                    self.assertIn(tool_output, body)
                    self.assertNotIn('TRANSPORT_ONLY', body)
                    if provider == 'claude':
                        # The API's account of the call stays in the copied transcript, out of the readable text.
                        self.assertNotIn('cache_read_input_tokens', body)
                        # What reached the session in the middle of a turn is part of what it was told.
                        self.assertIn(report, body)
                        self.assertIn(handed, body)
                        self.assertNotIn('HOOK_OUTPUT_ONLY', body)
                        self.assertNotIn('CLI_RECORD_ONLY', body)
                        # A thinking block without text is no item of the conversation; one with text is.
                        self.assertEqual(body.count('type:\nthinking\n'), 1)
                        self.assertIn('The bound needs n at least 2 here.', body)

    def test_output_limit_is_read_from_the_claude_stream_only(self):
        message = "API Error: Claude's response exceeded the 64000 output token maximum."
        limited = [{'type': 'system', 'subtype': 'init', 'session_id': 's'},
                   {'type': 'assistant', 'is_api_error_message': True, 'api_error': 'max_output_tokens',
                    'message': {'model': '<synthetic>', 'content': [{'type': 'text', 'text': message}]}},
                   {'type': 'result', 'is_error': True, 'api_error': 'max_output_tokens', 'result': message}]
        other = [{'type': 'result', 'is_error': True, 'api_error': 'overloaded_error', 'result': 'API Error: 529'}]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            stream = folder / 'cli.stdout.jsonl'
            # A line that is no JSON and a line whose JSON is nested too deeply to decode are passed over
            # (cli_adapter.stream_event).
            stream.write_text('\n'.join(map(json.dumps, limited)) + '\nnot json\n'
                              + '[' * 100_000 + ']' * 100_000 + '\n', encoding='utf-8')
            self.assertEqual(output_limit(folder, 'claude'), message)
            self.assertIsNone(output_limit(folder, 'codex'))
            stream.write_text('\n'.join(map(json.dumps, other)), encoding='utf-8')
            self.assertIsNone(output_limit(folder, 'claude'))
            # A sub-agent reached the cap, the session was answered after it, and the turn then failed for another
            # reason: the cap did not end that turn.
            answer = {'type': 'assistant', 'parent_tool_use_id': None,
                      'message': {'model': 'claude-model', 'content': [{'type': 'text', 'text': 'A step.'}]}}
            child = {**limited[1], 'parent_tool_use_id': 'toolu_1'}
            for rows in ([child, answer, *other], [answer, child, *other], [limited[1], answer, *other]):
                with self.subTest(rows=rows):
                    stream.write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
                    self.assertIsNone(output_limit(folder, 'claude'))
            stream.unlink()
            self.assertIsNone(output_limit(folder, 'claude'))

    def test_a_message_handed_to_a_codex_session_stands_in_its_readable_conversation(self):
        # The Codex CLI records what a hook added to the conversation as a message of the developer, among the
        # items of its own record of the conversation (seen on CLI 0.173.0).
        text = 'Message from the operator of this research:\nThe user asks whether the bound is sharp.'
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            record = folder / 'transcript-01a23a63.jsonl'
            record.write_text('\n'.join(json.dumps(line) for line in (
                {'type': 'session_meta', 'payload': {'id': '01a23a63'}},
                {'type': 'response_item', 'payload': {
                    'type': 'message', 'role': 'developer', 'content': [{'type': 'input_text', 'text': text}],
                    'internal_chat_message_metadata_passthrough': {'content_item_kinds': ['hooks.additional_context']}}},
            )), encoding='utf-8')
            self.assertEqual(conversation(record, folder / 'conversation.md', True), 1)
            native = (folder / 'conversation.md').read_text(encoding='utf-8')
            self.assertIn(text, native)
            self.assertNotIn('No native transcript was available.', native)
            stream = folder / 'stream.md'
            conversation(record, stream, False)
            self.assertIn('No native transcript was available. This account uses the CLI stream. '
                          'Messages and tool results may be missing.', stream.read_text(encoding='utf-8'))

    def test_the_limit_of_the_window_is_read_as_each_cli_shows_it(self):
        full = ("Codex ran out of room in the model's context window. Start a new thread or clear earlier "
                'history before retrying.')
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            stream = folder / 'cli.stdout.jsonl'

            def wrote(*events):
                stream.write_text('\n'.join(map(json.dumps, events)), encoding='utf-8')

            # The Claude CLI names the ground in the result of the turn.
            wrote({'type': 'result', 'is_error': True, 'terminal_reason': 'blocking_limit'})
            self.assertTrue(context_limit(folder, 'claude'))
            self.assertFalse(context_limit(folder, 'codex'))
            # The Codex CLI reports the provider's refusal of a request that the window no longer holds, as an
            # error and as the failure of the turn; either alone says it.
            for events in (({'type': 'error', 'message': full},),
                           ({'type': 'turn.failed', 'error': {'message': full}},),
                           ({'type': 'thread.started', 'thread_id': 't'}, {'type': 'error', 'message': full},
                            {'type': 'turn.failed', 'error': {'message': full}})):
                wrote(*events)
                self.assertTrue(context_limit(folder, 'codex'))
                self.assertFalse(context_limit(folder, 'claude'))
                # It is no refusal of the provider or of the model as such, which would keep sessions from them.
                self.assertIsNone(refusal(folder, 'codex', 'codex/gpt-6.2-astra', None, 60))
            # The words say it as the last error of the turn. An error with them that the turn went on from, and
            # that another failure followed, is not what ended the turn.
            wrote({'type': 'error', 'message': full}, {'type': 'item.completed', 'item': {'type': 'agent_message'}},
                  {'type': 'turn.failed', 'error': {'message': 'stream disconnected before completion'}})
            self.assertFalse(context_limit(folder, 'codex'))
            # Another failure of a Codex turn is none, nor are the same words in what the session said.
            wrote({'type': 'error', 'message': 'stream disconnected before completion'},
                  {'type': 'turn.failed', 'error': {'message': 'stream disconnected before completion'}},
                  {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': full}},
                  {'type': 'error', 'message': None})
            self.assertFalse(context_limit(folder, 'codex'))
            # A turn that the session's hook ended before a compaction shows nothing in its stream; the file
            # the hook leaves in the folder of the turn says it, for a Codex turn alone.
            stream.unlink()
            self.assertFalse(context_limit(folder, 'codex'))
            (folder / HELD).write_text('{"at": 1, "trigger": "auto"}', encoding='utf-8')
            self.assertTrue(context_limit(folder, 'codex'))
            self.assertFalse(context_limit(folder, 'claude'))

    def test_a_turn_that_ended_because_the_model_refused_is_a_refusal_of_that_model(self):
        # The Claude CLI's own stream when the model refuses a request and the CLI has no other model to give
        # it to: a message of the CLI's own, and the result of the turn with the stop reason "refusal".
        message = "API Error: the model's safeguards flagged this message. Try rephrasing the request or change your model."
        refused = [{'type': 'system', 'subtype': 'init', 'session_id': 's'},
                   {'type': 'assistant', 'is_api_error_message': True, 'error': 'invalid_request',
                    'message': {'model': '<synthetic>', 'role': 'assistant', 'stop_reason': 'refusal',
                                'content': [{'type': 'text', 'text': message}]}},
                   {'type': 'result', 'subtype': 'success', 'is_error': True, 'stop_reason': 'refusal',
                    'terminal_reason': 'api_error', 'result': message}]
        # A turn that ended well and only speaks of a refusal is none.
        spoken = [{'type': 'result', 'subtype': 'success', 'is_error': False, 'stop_reason': 'end_turn',
                   'result': 'The stop reason "refusal" is discussed here.'}]
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            stream = folder / 'cli.stdout.jsonl'
            (folder / 'cli.stderr.log').write_text('', encoding='utf-8')
            stream.write_text('\n'.join(map(json.dumps, refused)), encoding='utf-8')
            found = refusal(folder, 'claude', 'claude/opus', None, 60)
            self.assertEqual((found['key'], found['reason'], found['source']),
                             ('model:claude/opus', 'model_refusal', 'backoff'))
            self.assertIsNone(refusal(folder, 'codex', 'codex/gpt-6.1-sol', None, 60))
            stream.write_text('\n'.join(map(json.dumps, spoken)), encoding='utf-8')
            self.assertIsNone(refusal(folder, 'claude', 'claude/opus', None, 60))
            # The call does not end with that result while a command or an agent of the session is still at work
            # in the background: when that work ends, the CLI starts the session again in the same call, and the
            # stream goes on with a response of the model and a second result. The refusal did not end such a call.
            answer = {'type': 'assistant', 'parent_tool_use_id': None,
                      'message': {'model': 'claude-model', 'role': 'assistant',
                                  'content': [{'type': 'text', 'text': 'A step.'}]}}
            went_on = refused + [answer, spoken[0]]
            stream.write_text('\n'.join(map(json.dumps, went_on)), encoding='utf-8')
            self.assertIsNone(refusal(folder, 'claude', 'claude/opus', None, 60))
            # A refusal after the last response to the session did end the call.
            stream.write_text('\n'.join(map(json.dumps, went_on + refused[1:])), encoding='utf-8')
            self.assertEqual(refusal(folder, 'claude', 'claude/opus', None, 60)['reason'], 'model_refusal')

    def test_a_notice_of_usage_credits_that_a_response_to_the_session_follows_did_not_end_the_turn(self):
        # The CLI writes the notice into the stream where it occurs, also when a sub-agent of the session met
        # it under another model, and the turn can go on after it. The forms are those of the usage limit in
        # test_cli_adapter: a response of a model names that model, a message of the CLI's own names `<synthetic>`,
        # and an event of a sub-agent names the tool call that started the agent.
        notice = {'type': 'assistant', 'is_api_error_message': True, 'api_error': 'model_requires_usage_credits',
                  'message': {'model': '<synthetic>', 'role': 'assistant', 'content': [{'type': 'text', 'text': 'Credits.'}]}}

        def response(parent=None):
            return {'type': 'assistant', 'parent_tool_use_id': parent,
                    'message': {'model': 'claude-model', 'role': 'assistant', 'content': [{'type': 'text', 'text': 'A step.'}]}}
        result = {'type': 'result', 'subtype': 'success', 'is_error': False}
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'cli.stderr.log').write_text('', encoding='utf-8')

            def found(*rows):
                (folder / 'cli.stdout.jsonl').write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
                signal = refusal(folder, 'claude', 'claude/opus', None, 60)
                return signal and (signal['key'], signal['reason'], signal['source'])
            blocked = ('model:claude/opus', 'model_requires_usage_credits', 'backoff')
            # The session was answered after the notice, so the turn went on and its model is not kept from sessions.
            self.assertIsNone(found(notice, response(), result))
            # A notice after the last response to the session counts, and so does one that only the response to a
            # sub-agent or the result of the turn follows.
            self.assertEqual(found(response(), notice), blocked)
            self.assertEqual(found(notice, response(), notice, result), blocked)
            self.assertEqual(found(notice, response(parent='toolu_1'), result), blocked)
            child_notice = {**notice, 'parent_tool_use_id': 'toolu_1'}
            self.assertIsNone(found(response(), child_notice, result))
            self.assertEqual(found(notice, child_notice, result), blocked)

    def test_claude_native_api_error_is_not_research_activity(self):
        # A refused Claude launch leaves only a synthetic error message in its native transcript.
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        for api_error, expected in ((True, False), (False, True)):
            with self.subTest(api_error=api_error), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                session = root / 'session'
                session.mkdir()
                native = root / 'profile/.claude/projects/project' / (identity + '.jsonl')
                native.parent.mkdir(parents=True)
                text = "You've hit your usage limit" if api_error else 'A first lemma about the root.'
                rows = [{'type': 'user', 'message': {'role': 'user', 'content': 'Begin the assigned research.'}},
                        {'type': 'assistant', 'isApiErrorMessage': api_error,
                         'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': text}]}}]
                native.write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
                (session / 'cli.stdout.jsonl').write_text(
                    json.dumps({'type': 'system', 'session_id': identity}), encoding='utf-8')
                (session / 'cli.stderr.log').write_text('', encoding='utf-8')
                with patch.dict(os.environ, {}, clear=True), patch('retention.Path.home', return_value=root / 'profile'):
                    receipt = capture(session, 'claude')
                self.assertEqual(receipt['native_transcripts'], ['transcript-' + identity + '.jsonl'])
                self.assertFalse(receipt['cli_activity'])
                self.assertIs(receipt['native_activity'], expected)

    def test_capture_retains_cli_text_when_the_identified_native_log_is_missing(self):
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        for provider in ('codex', 'claude'):
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                announcement = ({'type': 'thread.started', 'thread_id': identity} if provider == 'codex'
                                else {'type': 'system', 'session_id': identity})
                item = ({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Available CLI material.'}}
                        if provider == 'codex' else {'type': 'assistant', 'message': {'content': 'Available CLI material.'}})
                (root / 'cli.stdout.jsonl').write_text(
                    '\n'.join(json.dumps(row) for row in (announcement, item)), encoding='utf-8')
                (root / 'cli.stderr.log').write_text('', encoding='utf-8')
                with patch.dict(os.environ, {}, clear=True), patch('retention.Path.home', return_value=root / 'empty-profile'):
                    receipt = capture(root, provider)
                self.assertEqual(receipt['native_transcripts'], [])
                self.assertTrue(receipt['limitation'])
                self.assertEqual(receipt['streams'], ['cli.stdout.jsonl', 'cli.stderr.log'])
                self.assertEqual(receipt['conversation_items'], 1)
                self.assertIn('Available CLI material.', (root / receipt['conversation']).read_text(encoding='utf-8'))

    def test_a_native_log_with_only_metadata_does_not_hide_the_cli_result(self):
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = root / 'profile/sessions/2026/12/16' / ('rollout-' + identity + '.jsonl')
            native.parent.mkdir(parents=True)
            native.write_bytes(b'{"type":"session_meta"}\n')
            rows = [{'type': 'thread.started', 'thread_id': identity},
                    {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'The sum is four.'}}]
            (root / 'cli.stdout.jsonl').write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
            with patch.dict(os.environ, {'CODEX_HOME': str(root / 'profile')}):
                receipt = capture(root, 'codex')
            self.assertEqual((root / receipt['native_transcripts'][0]).read_bytes(), native.read_bytes())
            self.assertEqual(receipt['conversation_items'], 1)
            self.assertIn('no readable items', receipt['limitation'])
            body = (root / receipt['conversation']).read_text(encoding='utf-8')
            self.assertIn(receipt['limitation'], body)
            self.assertIn('The sum is four.', body)


    def test_a_native_prompt_alone_does_not_hide_the_answer_in_the_stream(self):
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = root / 'profile/sessions' / ('rollout-' + identity + '.jsonl')
            native.parent.mkdir(parents=True)
            native.write_text(json.dumps({'type': 'response_item', 'payload': {
                'type': 'message', 'role': 'user', 'content': 'Add one and three.'}}), encoding='utf-8')
            rows = [{'type': 'thread.started', 'thread_id': identity},
                    {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'The sum is four.'}}]
            (root / 'cli.stdout.jsonl').write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
            with patch.dict(os.environ, {'CODEX_HOME': str(root / 'profile')}):
                receipt = capture(root, 'codex')
            body = (root / receipt['conversation']).read_text(encoding='utf-8')
            self.assertEqual(receipt['conversation_items'], 2)
            self.assertIn('Add one and three.', body)
            self.assertIn(receipt['limitation'], body)
            self.assertIn('cli.stdout.jsonl:2', body)
            self.assertIn('The sum is four.', body)

    def test_a_signature_alone_does_not_hide_the_cli_answer(self):
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = root / 'profile/projects/project' / (identity + '.jsonl')
            native.parent.mkdir(parents=True)
            rows = [{'type': 'user', 'message': {'role': 'user', 'content': 'Add one and three.'}},
                    {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                        {'type': 'thinking', 'thinking': '', 'signature': 'SIGNATURE_ALONE'}]}}]
            native.write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
            stream = [{'type': 'system', 'session_id': identity},
                      {'type': 'assistant', 'message': {'role': 'assistant', 'content': 'The sum is four.'}}]
            (root / 'cli.stdout.jsonl').write_text('\n'.join(map(json.dumps, stream)), encoding='utf-8')
            with patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(root / 'profile')}):
                receipt = capture(root, 'claude')
            self.assertTrue(receipt['native_activity'])
            self.assertEqual(receipt['conversation_items'], 2)
            body = (root / receipt['conversation']).read_text(encoding='utf-8')
            self.assertIn('Add one and three.', body)
            self.assertNotIn('SIGNATURE_ALONE', body)
            self.assertIn(receipt['limitation'], body)
            self.assertIn('cli.stdout.jsonl:2', body)
            self.assertIn('The sum is four.', body)

    def test_capture_copies_claude_output_stored_beside_the_transcript(self):
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session = root / 'session'
            session.mkdir()
            # The folder that the CLI keeps for a session whose working folder is `session`: the path of that folder
            # with `-` in the place of every character that is no letter and no digit. capture looks there before it
            # asks every folder of the profile, which the other tests of capture have it do.
            project = root / 'profile/.claude/projects' / ''.join(
                char if char.isascii() and char.isalnum() else '-' for char in str(session.resolve()))
            stored = project / identity / 'tool-results/call1.txt'
            stored.parent.mkdir(parents=True)
            full_output = 'begin\n' + 'a' * 40000 + 'DECISIVE MIDDLE\nend'
            stored.write_text(full_output, encoding='utf-8')
            (project / identity / 'subagents').mkdir()
            (project / identity / 'subagents/agent-a1.jsonl').write_text('{"type": "assistant"}\n', encoding='utf-8')
            preview = ('<persisted-output>\nOutput too large. Full output saved to: ' + str(stored)
                       + '\n\nPreview (first 2KB):\nbegin\n</persisted-output>')
            (project / (identity + '.jsonl')).write_text(json.dumps({'type': 'user', 'message': {'role': 'user',
                'content': [{'type': 'tool_result', 'tool_use_id': 'call1', 'content': preview}]}}) + '\n', encoding='utf-8')
            (session / 'cli.stdout.jsonl').write_text(
                json.dumps({'type': 'system', 'session_id': identity}), encoding='utf-8')
            (session / 'cli.stderr.log').write_text('', encoding='utf-8')
            copy = session / ('transcript-' + identity)
            with patch.dict(os.environ, {}, clear=True), patch('retention.Path.home', return_value=root / 'profile'):
                self.assertEqual(capture(session, 'claude')['native_companions'], [copy.name])
                # Restart recovery can capture the same session again.
                self.assertEqual(capture(session, 'claude')['native_companions'], [copy.name])
            self.assertEqual((copy / 'tool-results/call1.txt').read_text(encoding='utf-8'), full_output)
            self.assertTrue((copy / 'subagents/agent-a1.jsonl').is_file())
            # The readable conversation holds the preview and names the copy that holds the full output.
            self.assertIn(copy.name + '/', (session / 'conversation.md').read_text(encoding='utf-8'))
            # It also names the archive that the conversations of the sub-agents go into once the work of
            # the session has finished processing (runtime_support.archive_subagents).
            self.assertIn('subagents.tar.xz', (session / 'conversation.md').read_text(encoding='utf-8'))

    @unittest.skipUnless(os.name == 'nt', 'Windows sharing semantics')
    def test_capture_waits_for_a_file_of_the_cli_folder_that_another_process_holds(self):
        # The transcript and the folder beside it stand in the CLI's own folder, in the profile of the person who
        # runs the instance, where other programs open files as well. Windows refuses to open a file that another
        # process holds without read sharing. The runner calls capture and ends at any error (Runner.finish,
        # Runner.run), so a refused copy is made again until the file is let go (runtime_support.copy_to_disk).
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session = root / 'session'
            session.mkdir()
            project = root / 'profile/.claude/projects/project'
            stored = project / identity / 'tool-results/call1.txt'
            stored.parent.mkdir(parents=True)
            stored.write_text('The full output.', encoding='utf-8')
            native = project / (identity + '.jsonl')
            raw = (json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                {'type': 'text', 'text': 'A first lemma about the root.'}]}}) + '\n').encode('utf-8')
            native.write_bytes(raw)
            (session / 'cli.stdout.jsonl').write_text(
                json.dumps({'type': 'system', 'session_id': identity}), encoding='utf-8')
            (session / 'cli.stderr.log').write_text('', encoding='utf-8')
            # Real handles that share their file with no reader: one on the transcript, one on a file of the folder.
            held = []
            for path in (native, stored):
                handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
                if handle == ctypes.c_void_p(-1).value:
                    raise ctypes.WinError(ctypes.get_last_error())
                held.append(handle)
            pauses = []

            def let_go(seconds):
                # Each pause of the wait lets one file go, the transcript first.
                pauses.append(seconds)
                if held:
                    kernel.CloseHandle(held.pop(0))

            try:
                with patch.dict(os.environ, {}, clear=True), patch('retention.Path.home', return_value=root / 'profile'), \
                        patch('runtime_support.time.sleep', side_effect=let_go):
                    receipt = capture(session, 'claude')
            finally:
                for handle in held:
                    kernel.CloseHandle(handle)
            # Both files were let go by a pause of the wait, and both copies hold what their sources hold.
            self.assertEqual(held, [])
            self.assertGreaterEqual(len(pauses), 2)
            self.assertEqual((session / receipt['native_transcripts'][0]).read_bytes(), raw)
            self.assertEqual((session / receipt['native_companions'][0] / 'tool-results/call1.txt').read_text(encoding='utf-8'),
                             'The full output.')

    def test_what_capture_retains_is_on_the_disk_when_it_returns(self):
        # The runner saves, through to the disk, that a session is retained once capture has returned
        # (Runner.finish), and nothing captures that session again. A copy that the system still held in memory
        # when the machine lost power would stand in the session folder without its content. What reaches the
        # disk is seen at the system call that sends it there.
        identity = '01234567-89ab-cdef-0123-456789abcdef'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session = root / 'session'
            session.mkdir()
            project = root / 'profile/.claude/projects/project'
            (project / identity / 'tool-results').mkdir(parents=True)
            (project / identity / 'tool-results/call1.txt').write_text('The full output.', encoding='utf-8')
            (project / (identity + '.jsonl')).write_text(json.dumps({'type': 'assistant', 'message': {
                'role': 'assistant', 'content': [{'type': 'text', 'text': 'A first lemma about the root.'}]}}) + '\n',
                encoding='utf-8')
            (session / 'cli.stdout.jsonl').write_text(
                json.dumps({'type': 'system', 'session_id': identity}), encoding='utf-8')
            (session / 'cli.stderr.log').write_text('', encoding='utf-8')
            flushed, fsync = set(), os.fsync

            def flush(descriptor):
                flushed.add(os.fstat(descriptor).st_ino)
                return fsync(descriptor)

            with patch.dict(os.environ, {}, clear=True), patch('retention.Path.home', return_value=root / 'profile'), \
                    patch.object(os, 'fsync', side_effect=flush):
                receipt = capture(session, 'claude')
            retained = [receipt['conversation'], *receipt['native_transcripts'],
                        *(name + '/tool-results/call1.txt' for name in receipt['native_companions'])]
            self.assertEqual(len(retained), 3)
            for name in retained:
                with (session / name).open('rb') as stream:
                    self.assertIn(os.fstat(stream.fileno()).st_ino, flushed, name)


if __name__ == '__main__':
    unittest.main()
