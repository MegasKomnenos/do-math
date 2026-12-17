"""Submissions: work given to a peer without the ending of a producing task.

A producing session submits a folder of its work while its task goes on, an organizer submits work that its own
change may not carry (coordination.submit), and the operator submits material of its own (runner.main `submit`).
The runner gives a copy of the folder to a peer of a pipeline
of its own (Runner.take_submission), and from there the work goes the way of every other: the peer makes a
candidate, a review judges it, and the runner publishes it. The canon is built through the real candidate, build
and publication path of tests/support.py.
"""
import copy
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from availability import NO_NONDUPLICATIVE_WORK
from check import check_session, tree_hashes
from coordination import board, question_availability, updates
from ending import authorize
from knowledge import replay
from runner import Runner
from runtime_support import read_json, write_json
import search
from support import ScenarioCase, comprehensive, describe, session_record

REPORT = '# What the work establishes\n\nThe sum of the first two odd numbers is four, by adding one and three.\n'
ENTRY = ('---\ntitle: Induction on the number of terms\nsessions: sproducer\n---\n## Idea\n\n'
         'Compare the sum for n + 1 with the sum for n.\n\n## Where it stops\n\nThe arithmetic is unchecked.\n')


def link(target, place):
    """A filesystem link at `place` that leads to the folder `target`: a symbolic link where the system allows
    one, and on Windows without that right a junction, which needs none."""
    try:
        os.symlink(target, place, target_is_directory=True)
    except OSError:
        import _winapi
        _winapi.CreateJunction(str(target), str(place))


def copy_cut_off(source, target, **options):
    """shutil.copytree on a disk that is full before it has made the copy."""
    Path(target).mkdir(parents=True)
    (Path(target) / 'report.md').write_text('part of a copy', encoding='utf-8')
    raise OSError(28, 'There is not enough space on the disk')


class SubmissionCase(ScenarioCase):
    def work(self, folder, report=REPORT, **files):
        """A folder of work laid out as an output/: report.md, and further files by their relative paths."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        if report is not None:
            (folder / 'report.md').write_text(report, encoding='utf-8')
        for name, text in files.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return folder

    def requests(self):
        """The request files and the folders under control/requests/, by name."""
        return sorted(path.name for path in (self.instance / 'control/requests').iterdir())

    def submissions(self, engine):
        return [pid for pid, pipeline in engine.state['pipelines'].items() if pipeline['role'] == 'submission']

    def submitted(self, engine, reason='Approach entries that reviews asked for.', **files):
        """An operator submission, collected by the runner: (its pipeline ID, the folder of the submission)."""
        folder = self.work(self.root / 'material', **files)
        code, answer = self.operator('submit', self.instance, '--folder', folder, '--reason', reason)
        self.assertEqual(code, 0, answer)
        engine.ingest_inputs()
        pid, = self.submissions(engine)
        return pid, engine.session_dir(engine.state['pipelines'][pid]['producer'])

    def dispatched_peer(self, engine, pid):
        """The peer of a submission's pipeline, launched by dispatch_pending with its host held back: its folder."""
        with self.mock_launch(engine):
            engine.dispatch_pending()
        job = engine.state['jobs'][pid + ':peer']
        self.assertEqual(job['status'], 'running')
        return engine.session_dir(job['session'])

    def finish_submission_peer(self, engine, peer):
        """Prepare and examine an approach entry, then let the runner assign its review."""
        candidate = self.candidate(approaches={'Small/root/induction.md': ENTRY}, prepare=False)
        shutil.rmtree(peer / 'output')
        shutil.copytree(candidate, peer / 'output')
        self.prepare(peer / 'output')
        self.examined(peer)
        authorize(peer, {'maximum': 3, 'resumptions': 1, 'request': None}, 'worker', 'task_completed',
                  'The candidate is prepared.')
        session = engine.state['sessions'][peer.name]
        session.update(exit_code=0, retained=True, retention={'cli_activity': True, 'native_activity': False})
        engine.finish(peer.name, session)

    def ended_review(self, engine, key, assessment):
        """The session sreview, which ran the review job `key` and ended on its own decision with an output that
        passed the host's check, as the runner finds it to collect: its folder."""
        job, review = engine.state['jobs'][key], engine.session_dir('sreview')
        (review / 'output').mkdir(parents=True)
        write_json(review / 'input.json', {'instance': str(self.instance), 'session': 'sreview', 'role': 'review',
                                           'pipeline': job['pipeline'], 'task': job['task']})
        write_json(review / 'output/assessment.json', assessment)
        (review / 'output/feedback.md').write_text('Checked.', encoding='utf-8')
        authorize(review, {'maximum': 3, 'resumptions': 1, 'request': None}, 'worker', 'task_completed',
                  'The assessment is complete.')
        engine.state['sessions']['sreview'] = session_record(
            'sreview', 'review', key, exit_code=0, retained=True,
            retention={'cli_activity': True, 'native_activity': False})
        job.update(status='running', session='sreview')
        engine.save()
        return review

    def repair_after_restart(self, engine, parent, repairs):
        """Interrupt publication after the repair is queued. Recovery must keep that one assignment."""
        def assignment(runner):
            ids = repairs(runner)
            self.assertEqual(len(ids), 1, ids)
            repair = ids[0]
            return repair, runner.state['pipelines'][repair]['producer']

        with patch.object(Runner, 'notify', side_effect=RuntimeError('simulated end of the runner')), \
                self.assertRaisesRegex(RuntimeError, 'simulated'):
            engine.finish('sreview', engine.state['sessions']['sreview'])
            self.drain(engine)
        recovered = Runner(self.instance, self.skill)
        self.assertIsNotNone(recovered.state['publication'])
        queued = assignment(recovered)
        self.drain(recovered)
        self.assertIsNotNone(recovered.state['pipelines'][parent]['record'])
        self.assertEqual(assignment(recovered), queued)
        return recovered, queued[0]


class SubmissionTests(SubmissionCase):
    def test_an_operator_submission_becomes_a_pipeline_at_peer_with_a_copy_of_its_own(self):
        folder = self.work(self.root / 'material', **{'approaches/Small/root/induction.md': ENTRY})
        reason = 'Approach entries that reviews asked for.'
        code, answer = self.operator('submit', self.instance, '--folder', folder, '--reason', reason)
        self.assertEqual(code, 0, answer)
        self.assertEqual(set(answer), {'instance', 'request', 'files'})
        self.assertEqual((answer['instance'], answer['files']), (str(self.instance), 2))
        path = Path(answer['request'])
        request = read_json(path)
        copied = Path(request['folder'])
        self.assertEqual(request, {'kind': 'submission', 'folder': str(copied), 'reason': reason, 'by': 'operator',
                                   'role': None, 'task': None})
        self.assertEqual(copied, self.instance / 'control/requests' / (path.stem + '-submission'))
        given = tree_hashes(folder)
        self.assertEqual(tree_hashes(copied), given)
        # The folder that was given changes afterwards; the copy does not.
        (folder / 'report.md').write_text('# Rewritten\n\nSomething else.\n', encoding='utf-8')
        (folder / 'later.md').write_text('A file written later.\n', encoding='utf-8')
        self.assertEqual(tree_hashes(copied), given)

        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        pid, = self.submissions(engine)
        pipeline = engine.state['pipelines'][pid]
        sid = pipeline['producer']
        submission = {'by': 'operator', 'role': None, 'task': None, 'reason': reason}
        self.assertEqual(pipeline, {'id': pid, 'role': 'submission', 'stage': 'peer', 'producer': sid, 'peer': None,
                                    'review': None, 'record': None, 'element': None, 'previous_peers': [],
                                    'submission': submission})
        self.assertEqual(engine.state['jobs'][pid + ':producer'],
                         {'id': pid + ':producer', 'role': 'submission', 'task': {}, 'pipeline': pid,
                          'status': 'done', 'session': None, 'retries': 0, 'not_before': 0})
        source = engine.session_dir(sid)
        self.assertEqual(engine.state['jobs'][pid + ':peer'],
                         {'id': pid + ':peer', 'role': 'peer', 'pipeline': pid, 'status': 'pending', 'session': None,
                          'retries': 0, 'not_before': 0,
                          'task': {'source': str(source), 'source_role': 'submission', 'element': None, 'work': None,
                                   'question': None, 'submission': submission}})
        # The folder of the submission holds what the peer reads, and no session of that ID ever ran.
        self.assertTrue(sid.startswith('s'))
        self.assertNotIn(sid, engine.state['sessions'])
        self.assertEqual(sorted(p.name for p in source.iterdir()), ['inbox', 'output', 'submission.json'])
        self.assertEqual(tree_hashes(source / 'output'), given)
        self.assertEqual(list((source / 'inbox').iterdir()), [])
        record = read_json(source / 'submission.json')
        self.assertEqual({key: record[key] for key in ('by', 'role', 'task', 'reason', 'request')},
                         {**submission, 'request': path.name})
        self.assertIsInstance(record['at'], float)
        # All of it is in the saved state, and the request counts as collected.
        saved = Runner(self.instance, self.skill).state
        self.assertEqual(saved['pipelines'][pid], pipeline)
        self.assertIn(path.name, saved['seen_requests'])
        engine.ingest_inputs()
        self.assertEqual(self.submissions(engine), [pid])

    def test_a_producing_sessions_submission_leaves_its_task_as_it_was_and_a_second_waits_for_the_first(self):
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'sproducer')
        self.assertTrue(describe(producer, 'Small.root', objective='Prove the identity for every even n.')['described'])
        (producer / 'output/report.md').write_text('# The task so far\n\nWork under way.\n', encoding='utf-8')
        established = self.work(producer / 'work/established')
        engine = Runner(self.instance, self.skill)
        job = engine.state['sessions']['sproducer']['job']
        task = engine.state['jobs'][job]['pipeline']
        before = copy.deepcopy((engine.state['pipelines'][task], engine.state['jobs'][job]))
        rows = board(self.instance, engine.state)

        def times():
            return {path.relative_to(producer).as_posix(): (path.stat().st_mtime_ns, path.stat().st_size)
                    for path in (producer, *producer.rglob('*'))}

        stamped = times()
        code, answer = self.coordination('submit', producer, '--folder', established)
        self.assertEqual(code, 0, answer)
        self.assertEqual((set(answer), answer['files']), ({'request', 'files'}, 1))
        request = read_json(Path(answer['request']))
        self.assertEqual(request, {'kind': 'submission', 'folder': request['folder'], 'reason': None,
                                   'by': 'sproducer', 'role': 'attempt', 'task': task})
        # Nothing in the session's own folder was written (runner.finished_before_reconsideration reads the times).
        self.assertEqual(times(), stamped)
        # Reject a second submission before copying it while the first request awaits collection.
        import coordination
        with patch('coordination.copy_submission', wraps=coordination.copy_submission) as copied:
            code, answer = self.coordination('submit', producer, '--folder', established)
        self.assertEqual(code, 1)
        self.assertIn('The runner has yet to collect your earlier submission request', answer['error'])
        copied.assert_not_called()
        engine.ingest_inputs()
        pid, = self.submissions(engine)
        self.assertEqual(engine.state['pipelines'][pid]['submission'],
                         {'by': 'sproducer', 'role': 'attempt', 'task': task, 'reason': None})
        # The task of the session that submitted is as it was, its description with it.
        self.assertEqual((engine.state['pipelines'][task], engine.state['jobs'][job]), before)
        self.assertEqual([row for row in board(self.instance, engine.state) if row['pipeline'] == task],
                         [row for row in rows if row['pipeline'] == task])
        # And refused while the pipeline of the first is not done.
        for stage in ('peer', 'review'):
            engine.state['pipelines'][pid]['stage'] = stage
            engine.save()
            code, answer = self.coordination('submit', producer, '--folder', established)
            self.assertEqual(code, 1)
            self.assertIn(f'Your submission is at the {stage} stage of pipeline {pid}',
                          answer['error'])
        # A refused submission leaves no copy behind.
        self.assertEqual([name for name in self.requests() if name.endswith('-submission')],
                         [Path(request['folder']).name])
        engine.state['pipelines'][pid]['stage'] = 'done'
        engine.save()
        code, answer = self.coordination('submit', producer, '--folder', established)
        self.assertEqual(code, 0, answer)
        self.assertEqual(read_json(Path(answer['request']))['task'], task)

    def test_unreadable_queue_delays_the_parent_peer_until_the_submission_is_collected(self):
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'sproducer')
        part = self.work(producer / 'work/part')
        code, answer = self.coordination('submit', producer, '--folder', part)
        self.assertEqual(code, 0, answer)
        request = Path(answer['request'])
        parent = read_json(request)['task']
        engine.finish('sproducer', engine.state['sessions']['sproducer'])
        with patch('os.listdir', side_effect=PermissionError('request queue unavailable')), \
                self.assertRaisesRegex(PermissionError, 'request queue unavailable'):
            engine.ingest_inputs()
        self.assertNotIn(request.name, engine.state['seen_requests'])
        recovered = Runner(self.instance, self.skill)
        recovered.ingest_inputs()
        child, = self.submissions(recovered)
        self.dispatched_peer(recovered, child)
        self.assertEqual(recovered.held(recovered.state['jobs'][parent + ':peer']), 'submission')
        self.assertIsNone(recovered.state['pipelines'][parent]['peer'])
        self.assertEqual(recovered.state['seen_requests'].count(request.name), 1)

    def test_each_refusal_of_the_sessions_command(self):
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'sproducer')
        ended = self.session(engine, 'sended')
        engine.state['sessions']['sended']['status'] = 'ended'
        engine.save()
        peer = self.reader('speer', role='peer')
        self.work(producer / 'work/empty', report=' \n\n')
        self.work(producer / 'work/none', report=None, **{'notes.md': 'No report.\n'})
        linked = self.work(producer / 'work/linked')
        # To a folder outside the session's: a link to a folder that holds the link would make a copy that follows
        # links go on without end.
        link(self.work(self.root / 'target'), linked / 'elsewhere')
        alias = producer / 'work/alias'
        link(self.work(producer / 'work/draft'), alias)
        outside = self.work(self.root / 'outside')
        cases = [
            (peer, self.work(peer / 'work/part'),
             'Only attempts, explorers, formalizers and organizers can submit work to a peer. '
             'Follow the peer guide to hand on your work.'),
            (ended, self.work(ended / 'work/part'),
             "The runner does not show session sended as active"),
            (producer, outside, f'{outside.resolve()} is not a folder inside your session folder {producer.resolve()}'),
            (producer, producer, f'{producer.resolve()} is not a folder inside your session folder'),
            (producer, producer / 'work/missing', 'work' + os.sep + 'missing is not a folder. Give the path'),
            (producer, producer / 'work/empty', 'needs a nonempty report.md at the top level'),
            (producer, producer / 'work/none', 'needs a nonempty report.md at the top level'),
            (producer, linked, 'elsewhere is a filesystem link. Include a copy'),
            (producer, alias, 'alias is a filesystem link. Include a copy'),
        ]
        for session, folder, expected in cases:
            with self.subTest(folder=str(folder)):
                code, answer = self.coordination('submit', session, '--folder', folder)
                self.assertEqual(code, 1, answer)
                self.assertIn(expected, answer['error'])
                self.assertEqual(self.requests(), [])

    def test_each_refusal_of_the_operators_command(self):
        good = self.work(self.root / 'good')
        none = self.work(self.root / 'none', report=None, **{'notes.md': 'No report.\n'})
        empty = self.work(self.root / 'empty', report='\n')
        linked = self.work(self.root / 'linked')
        link(self.root / 'none', linked / 'elsewhere')
        cases = [
            (['--reason', 'R.'], 'submit needs --folder and --reason'),
            (['--folder', good], 'submit needs --folder and --reason'),
            (['--folder', good, '--reason', '  '], 'submit needs a nonempty --reason'),
            (['--folder', self.root / 'missing', '--reason', 'R.'], 'missing is not a folder'),
            (['--folder', none, '--reason', 'R.'], 'needs a nonempty report.md at the top level'),
            (['--folder', empty, '--reason', 'R.'], 'needs a nonempty report.md at the top level'),
            (['--folder', linked, '--reason', 'R.'], 'elsewhere is a filesystem link'),
        ]
        for arguments, expected in cases:
            with self.subTest(arguments=[str(a) for a in arguments]):
                code, answer = self.operator('submit', self.instance, *arguments)
                self.assertEqual(code, 1, answer)
                self.assertIn(expected, answer['error'])
                self.assertEqual(self.requests(), [])

    def test_a_request_that_cannot_be_taken_up_is_refused_and_the_runner_goes_on_without_a_folder_left(self):
        # The request is counted as collected only once it is taken up or refused. An error that went on from here
        # would end the runner, and the next one at its start.
        held = PermissionError(13, 'The process cannot access the file because it is being used by another process')
        cases = [
            ('the folder is gone', None, lambda request: shutil.rmtree(request['folder']), 'is not a folder'),
            ('the report is gone', None, lambda request: (Path(request['folder']) / 'report.md').unlink(),
             'needs a nonempty report.md'),
            ('the copy fails', patch('runner.shutil.copytree', side_effect=copy_cut_off), None,
             'There is not enough space on the disk'),
            ('the report is held', patch('coordination.read_bytes', side_effect=held), None,
             'being used by another process'),
            ('a field is missing', None, lambda request: request.pop('by'), "'by'"),
            ('the folder is no path', None, lambda request: request.update(folder=7), "not 'int'"),
        ]
        for case, failing, changed, expected in cases:
            with self.subTest(case=case):
                code, answer = self.operator('submit', self.instance, '--folder', self.work(self.root / case),
                                             '--reason', 'R.')
                self.assertEqual(code, 0, answer)
                path = Path(answer['request'])
                if changed:
                    request = read_json(path)
                    changed(request)
                    write_json(path, request)
                sessions = sorted(p.name for p in (self.instance / 'sessions').iterdir())
                engine = Runner(self.instance, self.skill)
                if failing:
                    with failing:
                        engine.ingest_inputs()
                else:
                    engine.ingest_inputs()
                error = engine.state['last_error']
                self.assertTrue(error['error'].startswith(f'submission request {path.name} refused: '), error)
                self.assertIn(expected, error['error'])
                self.assertEqual(self.submissions(engine), [])
                self.assertEqual(sorted(p.name for p in (self.instance / 'sessions').iterdir()), sessions)
                saved = Runner(self.instance, self.skill).state
                self.assertIn(path.name, saved['seen_requests'])
                # The next pass finds nothing to do.
                engine.ingest_inputs()
                self.assertEqual((self.submissions(engine), engine.state['last_error']), ([], error))
                self.assertEqual(engine.state['seen_requests'].count(path.name), 1)

    def test_a_copy_that_fails_leaves_no_folder_among_the_requests(self):
        # Made before the copy is patched: the module is shared, and the fixture copies its instance with it too.
        folder, instance = self.work(self.root / 'material'), self.instance
        with patch('coordination.shutil.copytree', side_effect=copy_cut_off):
            code, answer = self.operator('submit', instance, '--folder', folder, '--reason', 'R.')
        self.assertEqual(code, 1)
        self.assertIn('There is not enough space on the disk', answer['error'])
        self.assertEqual(self.requests(), [])

    def test_a_task_is_held_back_by_its_own_submission_alone(self):
        engine = Runner(self.instance, self.skill)
        first, second = self.session(engine, 'sfirst'), self.session(engine, 'ssecond')
        engine = Runner(self.instance, self.skill)
        # A request of the operator and one of another task that the runner has not collected yet.
        code, answer = self.operator('submit', self.instance, '--folder', self.work(self.root / 'material'),
                                     '--reason', 'R.')
        self.assertEqual(code, 0, answer)
        code, answer = self.coordination('submit', first, '--folder', self.work(first / 'work/part'))
        self.assertEqual(code, 0, answer)
        code, answer = self.coordination('submit', second, '--folder', self.work(second / 'work/part'))
        self.assertEqual(code, 0, answer)
        # Collected, the submission of the other task is in process at its peer.
        engine.ingest_inputs()
        self.assertEqual(len(self.submissions(engine)), 3)
        third = self.session(engine, 'sthird')
        code, answer = self.coordination('submit', third, '--folder', self.work(third / 'work/part'))
        self.assertEqual(code, 0, answer)

    def test_submit_during_collection_cannot_write_after_retention(self):
        import coordination
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'sproducer')
        part = self.work(producer / 'work/part')
        session = engine.state['sessions']['sproducer']
        copy_part = coordination.copy_submission

        def collect_during_copy(*args):
            result = copy_part(*args)
            with patch('runner.claims_lock', side_effect=RuntimeError('busy')):
                engine.finish('sproducer', session)
            self.assertTrue((producer / 'retention.json').is_file())
            self.assertEqual(session['status'], 'running')
            return result

        with patch('coordination.copy_submission', side_effect=collect_during_copy):
            code, reply = self.coordination('submit', producer, '--folder', part)
        self.assertEqual(code, 1)
        self.assertIn('No request was written', reply['error'])
        self.assertEqual(self.requests(), [])
        engine.finish('sproducer', session)
        self.assertEqual(session['status'], 'ended')

    def test_a_message_to_the_folder_of_a_submission_reaches_its_peer(self):
        engine = Runner(self.instance, self.skill)
        pid, source = self.submitted(engine)
        sender = self.session(engine, 'ssender')
        peer = self.dispatched_peer(engine, pid)
        note = self.root / 'note.md'
        note.write_text('The bound for n = 3 is in my report.', encoding='utf-8')
        code, answer = self.coordination('message', sender, source.name, '--file', note)
        self.assertEqual(code, 0, answer)
        self.assertEqual(Path(answer['delivered']).parent, source / 'inbox')
        self.assertEqual([(m['to'], m['from'], m['text']) for m in updates(peer)['messages']],
                         [(source.name, 'ssender', 'The bound for n = 3 is in my report.')])
        # A file that is not there is refused in the command's own words, with the path as the command read it,
        # and nothing more is delivered.
        absent = self.root / 'absent.md'
        code, answer = self.coordination('message', sender, source.name, '--file', absent)
        self.assertEqual(code, 1, answer)
        self.assertIn(f'{absent.resolve()} is not a file. Use --file', answer['error'])
        self.assertEqual(len(list((source / 'inbox').iterdir())), 1)
        # So is a file that is not UTF-8, where the decoder's own sentence names no file.
        latin = self.root / 'latin.md'
        latin.write_bytes('La borne est établie.'.encode('latin-1'))
        code, answer = self.coordination('message', sender, source.name, '--file', latin)
        self.assertEqual((code, answer),
                         (1, {'error': f'{latin.resolve()} is not UTF-8. Save the message as UTF-8 text and send it again.'}))
        self.assertEqual(len(list((source / 'inbox').iterdir())), 1)
        # Once the pipeline is done, and for any other ID that names no session, the message is refused.
        engine.state['pipelines'][pid]['stage'] = 'done'
        engine.save()
        for target in (source.name, 'snobody'):
            with self.subTest(target=target):
                code, answer = self.coordination('message', sender, target, '--file', note)
                self.assertEqual(code, 1)
                self.assertIn('unknown recipient session', answer['error'])
                self.assertIn('session field of a submission that is still with a peer or in review', answer['error'])

    def test_the_peer_of_a_submission_is_launched_and_reads_the_inboxes_of_its_pipeline_through_updates(self):
        engine = Runner(self.instance, self.skill)
        pid, source = self.submitted(engine)
        # dispatch_pending orders every job of the state by its role, the done producing job of the submission too.
        peer = self.dispatched_peer(engine, pid)
        inp = read_json(peer / 'input.json')
        self.assertEqual((inp['role'], inp['pipeline'], inp['task']['source'], inp['task']['submission']['by']),
                         ('peer', pid, str(source), 'operator'))
        self.assertEqual(engine.state['pipelines'][pid]['peer'], peer.name)
        write_json(source / 'inbox/m1.json', {'id': 'm1', 'from': 'sother', 'at': 1, 'text': 'For the submitted work.'})
        answer = updates(peer)
        self.assertEqual([(m['to'], m['text']) for m in answer['messages']], [(source.name, 'For the submitted work.')])
        self.assertEqual(answer['sessions'], [
            {'session': peer.name, 'role': 'peer', 'pipeline': pid, 'status': 'running'}])
        row, = [row for row in answer['board'] if row['pipeline'] == pid]
        self.assertEqual((row['session'], row['role'], row['stage'], row['work'], row['question']),
                         (source.name, 'submission', 'peer', None, None))

    def test_a_new_peer_of_a_submission_is_told_of_the_submission_as_the_first_was(self):
        engine = Runner(self.instance, self.skill)
        pid, source = self.submitted(engine)
        peer = self.dispatched_peer(engine, pid)
        pipeline = engine.state['pipelines'][pid]
        pipeline['stage'] = 'review'
        key = pid + ':review:' + peer.name
        engine.state['jobs'][key] = {'id': key, 'role': 'review', 'pipeline': pid, 'status': 'running',
                                     'session': 'sreview', 'retries': 0, 'not_before': 0,
                                     'task': {'kind': 'candidate', 'candidate': str(peer / 'candidate'),
                                              'candidate_hashes': {}, 'source': str(source), 'peer': str(peer)}}
        engine.state['sessions']['sreview'] = session_record('sreview', 'review', key)
        engine.replace_peer(engine.state['jobs'][key], engine.state['sessions']['sreview'], 'a build failed')
        task = engine.state['jobs'][pid + ':peer-recovery:sreview']['task']
        self.assertEqual(task, {'source': str(source), 'source_role': 'submission', 'element': None, 'work': None,
                                'question': None, 'previous_error': 'a build failed',
                                'previous_partial_sessions': [str(peer)], 'submission': pipeline['submission']})
        self.assertEqual(pipeline['stage'], 'peer')

    def test_the_board_has_a_row_for_a_submission_which_the_questions_and_the_attempt_gate_pass_by(self):
        engine = Runner(self.instance, self.skill)
        pid, source = self.submitted(engine)
        rows = board(self.instance, engine.state)
        row, = [row for row in rows if row['pipeline'] == pid]
        self.assertEqual(row, {'pipeline': pid, 'session': source.name, 'role': 'submission', 'stage': 'peer',
                               'work': None, 'element': None, 'elements': [], 'question': None})
        # The questions are counted as without the row: a submission is neither an exploration nor choosing one.
        others = [other for other in rows if other['pipeline'] != pid]
        self.assertEqual(question_availability(self.instance, engine.state, engine.model, rows),
                         question_availability(self.instance, engine.state, engine.model, others))
        # A description that the peer of a submission writes goes on with work under way, as a peer's does: it
        # does not end the suppression of attempts that a report that no worthwhile nonduplicative work remains set.
        engine.state['attempt_dispatch_gate'] = {'mode': 'suppressed', 'reported_by': 'sreporter', 'snapshot': 'x',
                                                 'baseline': engine.current_availability(), 'probe_session': None,
                                                 'reason': NO_NONDUPLICATIVE_WORK}
        engine.save()
        peer = self.dispatched_peer(engine, pid)
        self.assertTrue(describe(peer, 'Small.root', objective='Prove the identity for every even n.')['described'])
        self.assertFalse(engine.attempt_dispatch_ready())
        self.assertEqual(engine.state['attempt_dispatch_gate']['mode'], 'suppressed')
        row, = [row for row in board(self.instance, engine.state) if row['pipeline'] == pid]
        self.assertEqual((row['elements'], row['work']['session']), (['Small.root'], peer.name))

    def test_a_search_leaves_out_what_the_asking_task_submitted_while_the_task_is_producing(self):
        # What a search reads and names under "Not read", as the parts are cut (search.build_parts); the answer
        # itself is tested with the light sessions in test_search.py.
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'sproducer')
        (producer / 'output/report.md').write_text('# The task so far\n\nWork under way.\n', encoding='utf-8')
        code, answer = self.coordination('submit', producer, '--folder', self.work(producer / 'work/part'))
        self.assertEqual(code, 0, answer)
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        pid, = self.submissions(engine)
        folder = engine.state['pipelines'][pid]['producer']
        task = engine.state['jobs'][engine.state['sessions']['sproducer']['job']]['pipeline']

        def parts(own):
            corpus, _ = search.build_parts(self.instance, {'folders': [], 'history': False, 'own': own},
                                           engine.model, engine.state)
            return sorted(corpus['unpublished']), corpus['own'], corpus['own_submissions']

        self.assertEqual(parts(task), ([], 'session sproducer', [folder]))
        self.assertEqual(parts(None), (sorted([folder, 'sproducer']), None, []))
        # The peer and the review of the submission's pipeline leave out that pipeline alone.
        self.assertEqual(parts(pid), (['sproducer'], 'session ' + folder, []))
        # Once the task has ended, its peer reads the submitted work as other work.
        engine.state['pipelines'][task]['stage'] = 'peer'
        self.assertEqual(parts(task), ([folder], 'session sproducer', []))
        # A submission that is done is neither read nor named.
        engine.state['pipelines'][task]['stage'] = 'producing'
        engine.state['pipelines'][pid]['stage'] = 'done'
        self.assertEqual(parts(task), ([], 'session sproducer', []))

    def test_a_producing_sessions_submission_goes_through_its_peer_and_review_into_the_canon(self):
        engine = Runner(self.instance, self.skill)
        producer = self.session(engine, 'sproducer')
        established = self.work(producer / 'work/established', **{'notes.md': 'The induction, as far as it goes.\n'})
        engine = Runner(self.instance, self.skill)
        task = engine.state['jobs'][engine.state['sessions']['sproducer']['job']]['pipeline']
        code, answer = self.coordination('submit', producer, '--folder', established)
        self.assertEqual(code, 0, answer)
        engine.ingest_inputs()
        pid, = self.submissions(engine)
        source = engine.session_dir(engine.state['pipelines'][pid]['producer'])
        peer = self.dispatched_peer(engine, pid)
        self.finish_submission_peer(engine, peer)
        key = pid + ':review:' + peer.name
        review_task = engine.state['jobs'][key]['task']
        self.assertEqual((engine.state['pipelines'][pid]['stage'], review_task['source'], review_task['peer']),
                         ('review', str(source), str(peer)))
        # The review of the candidate, collected as the runner collects one whose output passed the host's check.
        self.ended_review(engine, key, self.verdicts(Path(review_task['candidate'])))
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.drain(engine)
        pipeline = engine.state['pipelines'][pid]
        self.assertEqual(pipeline['stage'], 'done', engine.state['jobs'][key].get('last_error'))
        event = read_json(self.instance / 'knowledge/events' / (pipeline['record'] + '.json'))
        self.assertEqual((event['kind'], event['producer_role'], event['pipeline'], event['question']),
                         ('change', 'submission', pid, None))
        self.assertEqual(read_json(self.instance / 'knowledge' / event['folder'] / 'provenance.json'),
                         {'producer_session': source.name, 'peer_session': peer.name, 'review_session': 'sreview',
                          'pipeline': pid,
                          'submission': {'by': 'sproducer', 'role': 'attempt', 'task': task, 'reason': None}})
        entry = (self.instance / 'canon/approaches/Small/root/induction.md').read_text(encoding='utf-8')
        self.assertIn(f"## Review\n\nChange {pipeline['record']} (revision {event['sequence']}): ", entry)
        self.assertEqual(replay(self.instance)['changes'][pipeline['record']]['role'], 'submission')
        # The task that submitted the work goes on: its pipeline is still producing.
        self.assertEqual(engine.state['pipelines'][task]['stage'], 'producing')
        self.assertEqual(engine.state['jobs'][task + ':producer']['status'], 'running')

        # The next producer finishes the same task. Its peer needs the earlier submission too.
        def end_producer(folder, basis):
            authorize(folder, {'maximum': 3, 'resumptions': 1, 'request': None}, 'worker', basis,
                      'The report records where the investigation stands.')
            session = engine.state['sessions'][folder.name]
            session.update(exit_code=0, retained=True, retention={'cli_activity': True, 'native_activity': False})
            engine.finish(folder.name, session)

        self.work(producer / 'output', 'The approach is published. The arithmetic remains unchecked.')
        end_producer(producer, 'handed_over')
        engine = Runner(self.instance, self.skill)
        with self.mock_launch(engine):
            engine.dispatch_pending()
        successor = engine.session_dir(engine.state['jobs'][task + ':producer']['session'])
        self.assertEqual(read_json(successor / 'input.json')['task']['continues'], [str(producer)])
        self.work(successor / 'output', 'The induction step follows by adding the next odd number.')
        end_producer(successor, 'task_completed')
        whole = self.dispatched_peer(engine, task)
        assigned = read_json(whole / 'input.json')['task']
        self.assertEqual(assigned['source'], str(successor))
        self.assertEqual(assigned['submitted'], [
            {'pipeline': pid, 'source': str(source), 'by': producer.name, 'role': 'attempt',
             'change': event['id']}])


class OrganizerSubmissionTests(SubmissionCase):
    """An organizer gives work that its own change may not carry to a peer (coordination.submit). Its assignment
    has no pipeline, so the submission belongs to no task, as the operator's does."""

    def organizer(self, engine, sid='sorganizer'):
        """An organizer session as dispatch leaves it: its job without a pipeline and its input.json in place."""
        key = engine.enqueue('organizer', {'batch': [], 'batch_frozen': True})
        folder = engine.session_dir(sid)
        for name in ('output', 'work', 'inbox'):
            (folder / name).mkdir(parents=True)
        write_json(folder / 'input.json', {'instance': str(self.instance), 'session': sid, 'role': 'organizer',
                                           'pipeline': None, 'task': engine.state['jobs'][key]['task'],
                                           'user_inputs': []})
        engine.state['sessions'][sid] = session_record(sid, 'organizer', key)
        engine.state['jobs'][key].update(status='running', session=sid)
        engine.save()
        return folder

    def test_an_organizers_submission_is_held_by_no_other_and_holds_none(self):
        engine = Runner(self.instance, self.skill)
        organizer = self.organizer(engine)
        # Work of others is under way: a producing task, a submission of that task which the runner has collected,
        # and a request of the operator that it has not.
        producer = self.session(engine, 'sproducer')
        code, answer = self.coordination('submit', producer, '--folder', self.work(producer / 'work/part'))
        self.assertEqual(code, 0, answer)
        engine.ingest_inputs()
        part, = self.submissions(engine)
        code, answer = self.operator('submit', self.instance, '--folder', self.work(self.root / 'material'),
                                     '--reason', 'R.')
        self.assertEqual(code, 0, answer)
        first = self.work(organizer / 'work/redirect', '# A proof to redirect\n\nSmall.sumTwo restates a public theorem.\n')
        code, answer = self.coordination('submit', organizer, '--folder', first)
        self.assertEqual(code, 0, answer)
        request = read_json(Path(answer['request']))
        self.assertEqual(request, {'kind': 'submission', 'folder': request['folder'], 'reason': None,
                                   'by': 'sorganizer', 'role': 'organizer', 'task': None})
        # A second one does not wait for the first, uncollected or at its peer: they are no parts of one task.
        second = self.work(organizer / 'work/link', '# Two statements to link\n\nThey say the same.\n')
        self.assertEqual(self.coordination('submit', organizer, '--folder', second)[0], 0)
        engine.ingest_inputs()
        self.assertEqual(len(self.submissions(engine)), 4)
        third = self.work(organizer / 'work/implication', '# An implication to formalize\n\nIt is in no record.\n')
        self.assertEqual(self.coordination('submit', organizer, '--folder', third)[0], 0)
        # The producing task is held by its own submission as before, and by none of the organizer's.
        code, answer = self.coordination('submit', producer, '--folder', producer / 'work/part')
        self.assertEqual(code, 1)
        self.assertIn(f'Your submission is at the peer stage of pipeline {part}', answer['error'])
        # The organizer's assignment is as it was, and no peer waits for what it submitted.
        job = engine.state['jobs'][engine.state['sessions']['sorganizer']['job']]
        self.assertEqual((job['status'], job['pipeline'], job['task']), ('running', None, {'batch': [], 'batch_frozen': True}))
        own = [pid for pid in self.submissions(engine) if engine.state['pipelines'][pid]['submission']['by'] == 'sorganizer']
        self.assertEqual([engine.held(engine.state['jobs'][pid + ':peer']) for pid in own], [None, None])

    def test_an_organizers_submission_goes_through_its_peer_and_review_into_the_canon(self):
        engine = Runner(self.instance, self.skill)
        organizer = self.organizer(engine)
        found = self.work(organizer / 'work/found', **{'notes.md': 'The induction, as far as it goes.\n'})
        code, answer = self.coordination('submit', organizer, '--folder', found)
        self.assertEqual(code, 0, answer)
        engine.ingest_inputs()
        pid, = self.submissions(engine)
        submission = {'by': 'sorganizer', 'role': 'organizer', 'task': None, 'reason': None}
        self.assertEqual(engine.state['pipelines'][pid]['submission'], submission)
        source = engine.session_dir(engine.state['pipelines'][pid]['producer'])
        self.assertEqual(tree_hashes(source / 'output'), tree_hashes(found))
        # One peer session, told who submitted the work and in which role.
        peer = self.dispatched_peer(engine, pid)
        assigned = read_json(peer / 'input.json')
        self.assertEqual((assigned['pipeline'], assigned['task']['source'], assigned['task']['source_role'],
                          assigned['task']['submission']),
                         (pid, str(source), 'submission', submission))
        self.finish_submission_peer(engine, peer)
        # One review of that peer's candidate.
        key = pid + ':review:' + peer.name
        review_task = engine.state['jobs'][key]['task']
        self.assertEqual((engine.state['pipelines'][pid]['stage'], review_task['source'], review_task['peer']),
                         ('review', str(source), str(peer)))
        self.ended_review(engine, key, self.verdicts(Path(review_task['candidate'])))
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.drain(engine)
        pipeline = engine.state['pipelines'][pid]
        self.assertEqual(pipeline['stage'], 'done', engine.state['jobs'][key].get('last_error'))
        event = read_json(self.instance / 'knowledge/events' / (pipeline['record'] + '.json'))
        self.assertEqual((event['kind'], event['producer_role'], event['pipeline']), ('change', 'submission', pid))
        self.assertEqual(read_json(self.instance / 'knowledge' / event['folder'] / 'provenance.json'),
                         {'producer_session': source.name, 'peer_session': peer.name, 'review_session': 'sreview',
                          'pipeline': pid, 'submission': submission})
        self.assertTrue((self.instance / 'canon/approaches/Small/root/induction.md').is_file())
        self.assertEqual(replay(self.instance)['changes'][pipeline['record']]['role'], 'submission')
        # The organizer's own assignment went on meanwhile and is as it was.
        job = engine.state['jobs'][engine.state['sessions']['sorganizer']['job']]
        self.assertEqual((job['status'], job['session']), ('running', 'sorganizer'))


class RepairTests(SubmissionCase):
    """What a review wants repaired, its folder output/repairs/, goes to one peer as a submission of that review
    (Runner.queue_repairs)."""
    def review(self, repairs, publish=True):
        """The review of a candidate that is about to be collected: (the runner, the pipeline's ID, its folder).
        `repairs` is the text of the report of what it wants repaired."""
        engine = Runner(self.instance, self.skill)
        candidate = self.candidate(approaches={'Small/root/induction.md': ENTRY})
        pid = 'p' + '1' * 32
        for sid in ('sproducer', 'speer'):
            (engine.session_dir(sid) / 'output').mkdir(parents=True)
        engine.state['pipelines'][pid] = {'id': pid, 'role': 'attempt', 'stage': 'review', 'producer': 'sproducer',
                                          'peer': 'speer', 'review': 'sreview', 'record': None, 'element': None,
                                          'previous_peers': []}
        task = {'kind': 'candidate', 'candidate': str(candidate), 'candidate_hashes': tree_hashes(candidate),
                'source': str(engine.session_dir('sproducer')), 'peer': str(engine.session_dir('speer'))}
        key = engine.enqueue('review', task, pid, pid + ':review:speer')
        review = self.ended_review(engine, key, {**self.verdicts(candidate), 'publish': publish})
        self.work(review / 'output/repairs', repairs, **{'check.py': 'print(4)\n'})
        return engine, pid, review

    def test_what_a_review_wants_repaired_goes_to_one_peer_once_its_change_is_published(self):
        engine, pid, review = self.review(repairs='# To repair\n\nThe entry leaves out the case of no terms.\n')
        engine, repair = self.repair_after_restart(engine, pid, self.submissions)
        pipeline = engine.state['pipelines'][repair]
        self.assertEqual((pipeline['stage'], pipeline['submission']),
                         ('peer', {'by': 'sreview', 'role': 'review', 'task': pid, 'reason': None}))
        job = engine.state['jobs'][repair + ':peer']
        self.assertEqual((job['status'], job['task']['submission']), ('pending', pipeline['submission']))
        source = Path(job['task']['source'])
        self.assertEqual({path.name: path.read_bytes() for path in (source / 'output').iterdir()},
                         {path.name: path.read_bytes() for path in (review / 'output/repairs').iterdir()})

    def test_what_a_review_that_excludes_its_candidate_wants_repaired_goes_to_a_peer_as_well(self):
        engine, pid, _ = self.review(publish=False, repairs='# To repair\n\nThe record of the root misstates it.\n')
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.assertEqual((engine.state['pipelines'][pid]['stage'], engine.state['pipelines'][pid]['record']),
                         ('done', None))
        self.assertEqual(len(self.submissions(Runner(self.instance, self.skill))), 1)

    def test_what_a_comprehensive_review_wants_repaired_goes_to_a_peer_as_well(self):
        # Such a review examines the canon and has no pipeline, so the submission names no task.
        engine = Runner(self.instance, self.skill)
        task = {'kind': 'comprehensive', 'concerns': [], 'conflicts': [], 'requested_elements': ['Small.root'],
                'purpose': 'A check of the root.'}
        key = engine.enqueue('review', task)
        review = self.ended_review(engine, key, comprehensive())
        self.work(review / 'output/repairs', '# To repair\n\nThe record of the root misstates it.\n')
        engine.finish('sreview', engine.state['sessions']['sreview'])
        self.drain(engine)
        repair, = self.submissions(engine)
        self.assertEqual(engine.state['pipelines'][repair]['submission'],
                         {'by': 'sreview', 'role': 'review', 'task': None, 'reason': None})
        self.assertEqual(engine.state['jobs'][repair + ':peer']['status'], 'pending')

    def test_a_copy_that_fails_leaves_the_review_to_the_next_runner_which_sends_the_peer(self):
        for publish in (True, False):
            with self.subTest(publish=publish):
                engine, pid, review = self.review(publish=publish, repairs='# To repair\n\nThe record misstates it.\n')
                repairs = review / 'output/repairs'
                given = tree_hashes(repairs)
                sessions = set((self.instance / 'sessions').iterdir())
                copytree = shutil.copytree

                def interrupted(source, target, *args, **options):
                    if Path(source) == repairs:
                        return copy_cut_off(source, target, **options)
                    return copytree(source, target, *args, **options)

                with patch('runner.shutil.copytree', side_effect=interrupted), \
                        self.assertRaisesRegex(OSError, 'There is not enough space on the disk'):
                    engine.finish('sreview', engine.state['sessions']['sreview'])
                    self.drain(engine)
                self.assertEqual(set((self.instance / 'sessions').iterdir()), sessions)
                self.assertEqual(tree_hashes(repairs), given)
                engine.save()  # as the runner does before it ends on an error (Runner.run)
                later = Runner(self.instance, self.skill)
                later.collect()
                self.drain(later)
                self.assertEqual(later.state['pipelines'][pid]['stage'], 'done')
                repair, = self.submissions(later)
                peer = later.state['jobs'][repair + ':peer']
                self.assertEqual(peer['status'], 'pending')
                self.assertEqual(tree_hashes(Path(peer['task']['source']) / 'output'), given)
                for sid in ('sproducer', 'speer', 'sreview'):
                    shutil.rmtree(later.session_dir(sid))
                later.state['pipelines'].clear()
                later.state['jobs'].clear()
                later.state['sessions'].clear()
                later.state['seen_requests'].clear()
                later.save()

    def test_the_transport_check_refuses_a_folder_of_repairs_without_a_report(self):
        _, _, review = self.review(repairs='  \n')
        fault, = check_session(review)
        self.assertIn('needs a nonempty report.md at the top level', fault)


if __name__ == '__main__':
    unittest.main()
