"""The intake: a development that the operator gives as an ordered list of parts, each of which goes to a peer as an
operator submission once the part before it is done, while no new attempt, exploration or formalizer is launched.

The operator gives the parts with `intake` (runner.main), the runner collects the request (Runner.ingest_inputs),
gives the parts to peers one at a time (Runner.advance_intake), and holds the producing roles back until the last
part is done (Runner.held, Runner.populate, Runner.schedule). With `intake --withdraw` the operator has the parts that
have not gone to a peer withdrawn. The canon is built through the real candidate, review
and publication path of tests/support.py. The session hosts are stood in for, so a launch starts no process, and the
runner collects each session as it collects one whose host has ended (Runner.finish).
"""
import os
from pathlib import Path
import shutil
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from check import tree_hashes
from ending import authorize
from runner import Runner, intake_hold, status
from runtime_support import read_json, write_json
from settings import PRODUCERS
from support import POPEN, ScenarioCase

REASON = ('The user\'s development of the sum of odd numbers, entered into the canon in parts, in the order in which '
          'they build on one another, before the research begins.')
ZERO = 'Small.sumZero'  # an open statement beneath the root (ScenarioCase.split), settled in ScenarioCase.half


def entry(title):
    """An approach entry on the root with the given title: what the candidates of these tests carry."""
    return (f'---\ntitle: {title}\nsessions: sproducer\n---\n## Idea\n\nCompare the sum for n + 1 with the sum '
            'for n.\n\n## Where it stops\n\nThe arithmetic is unchecked.\n')


class IntakeCase(ScenarioCase):
    def part(self, name, **files):
        """The folder of one part, laid out as for `submit`: report.md, and further files by their relative paths."""
        folder = self.root / name
        folder.mkdir(parents=True)
        (folder / 'report.md').write_text(f'# Part {name}\n\nWhat this part of the development holds.\n',
                                          encoding='utf-8')
        for relative, text in files.items():
            path = folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return folder

    def give(self, *folders, reason=REASON):
        """The operator's command `intake` with the parts `folders` in their order: what it printed."""
        code, answer = self.operator('intake', self.instance, *[a for f in folders for a in ('--folder', f)],
                                     '--reason', reason)
        self.assertEqual(code, 0, answer)
        return answer

    def requests(self):
        """The request files and the folders under control/requests/, by name."""
        return sorted(path.name for path in (self.instance / 'control/requests').iterdir())

    def submissions(self, engine):
        """The pipelines of the submissions, in the order in which they were made."""
        return [pid for pid, pipeline in engine.state['pipelines'].items() if pipeline['role'] == 'submission']

    def given(self, engine, pid):
        """The name under which the runner took the submission of the pipeline `pid` (its submission.json)."""
        return read_json(engine.session_dir(engine.state['pipelines'][pid]['producer']) / 'submission.json')['request']

    def hosted(self, engine, step):
        """A step of the runner (`tick` or `dispatch_pending`) with the session hosts and the archiver stood in for.
        Every other program, Git and the Lean broker among them, is started as it is."""
        def started(argv, *arguments, **options):
            if '_session' in argv or '_archive' in argv:
                stood = Mock(pid=os.getpid())
                stood.poll.return_value = None
                return stood
            return POPEN(argv, *arguments, **options)

        with patch('runner.subprocess.Popen', side_effect=started):
            getattr(engine, step)()

    def launched(self, engine):
        """The roles of all active sessions."""
        return sorted(s['role'] for _, s in engine.active())

    def peer_ends(self, engine, pid, candidate):
        """The peer of the pipeline `pid`, which the runner launched, ends with a copy of the prepared `candidate` as
        its output, which it has had examined, and the runner collects it: the key of the review job its candidate
        goes to."""
        sid = engine.state['pipelines'][pid]['peer']
        folder = engine.session_dir(sid)
        shutil.rmtree(folder / 'output')
        shutil.copytree(candidate, folder / 'output')
        self.examined(folder)
        authorize(folder, {'maximum': 3, 'resumptions': 1, 'request': None}, 'worker', 'task_completed',
                  'The candidate is prepared.')
        engine.state['sessions'][sid].update(exit_code=0, retained=True,
                                             retention={'cli_activity': True, 'native_activity': False})
        engine.finish(sid, engine.state['sessions'][sid])
        return f'{pid}:review:{sid}'

    def review_ends(self, engine, key, publish, repairs=None, exception=None):
        """The review of the job `key`, which the runner launched, ends with an assessment that publishes the
        candidate or publishes nothing, with `repairs` as the report of what it wants repaired where it is given,
        and `exception` as its `repair_exception`, the outstanding defect for which the review of a repair wants a
        further one. The runner collects it, and a publication is carried to its end."""
        job = engine.state['jobs'][key]
        folder = engine.session_dir(job['session'])
        write_json(folder / 'output/assessment.json', {**self.verdicts(Path(job['task']['candidate'])),
                                                       'publish': publish,
                                                       **({'repair_exception': exception} if exception else {})})
        (folder / 'output/feedback.md').write_text('Checked.', encoding='utf-8')
        if repairs:
            (folder / 'output/repairs').mkdir()
            (folder / 'output/repairs/report.md').write_text(repairs, encoding='utf-8')
        authorize(folder, {'maximum': 3, 'resumptions': 0, 'request': None}, 'runner', 'output_checked',
                  'The output passed the transport check.')
        session = engine.state['sessions'][job['session']]
        session.update(exit_code=0, retained=True, retention={'cli_activity': True, 'native_activity': False})
        engine.finish(job['session'], session)
        self.drain(engine)

    def carry(self, engine, pid, candidate, publish=False, repairs=None, exception=None):
        """The pipeline `pid` goes through its peer, which hands on `candidate`, and its review: the key of the
        review's job."""
        self.hosted(engine, 'dispatch_pending')
        key = self.peer_ends(engine, pid, candidate)
        self.hosted(engine, 'dispatch_pending')
        self.review_ends(engine, key, publish, repairs, exception)
        return key


class CommandTests(IntakeCase):
    def test_the_command_copies_each_part_and_leaves_a_request_that_waits_until_a_runner_collects_it(self):
        # The instance is as init left it, and no runner has ever run on it.
        one = self.part('one', **{'lean/Small/Part.lean': 'module\n'})
        two = self.part('two')
        self.assertFalse(status(self.instance)['runner_alive'])
        answer = self.give(one, two)
        self.assertEqual(set(answer), {'instance', 'request', 'parts'})
        self.assertEqual((answer['instance'], answer['parts']), (str(self.instance), [2, 1]))
        path = Path(answer['request'])
        copy = self.instance / 'control/requests' / (path.stem + '-intake')
        self.assertEqual(read_json(path), {'kind': 'intake', 'folders': [str(copy / '1'), str(copy / '2')],
                                           'reason': REASON})
        self.assertEqual(self.requests(), sorted([path.name, copy.name]))
        given = [tree_hashes(one), tree_hashes(two)]
        self.assertEqual([tree_hashes(copy / '1'), tree_hashes(copy / '2')], given)
        # The folders that were given change afterwards; the copies do not.
        (one / 'report.md').write_text('# Rewritten\n', encoding='utf-8')
        shutil.rmtree(two)
        self.assertEqual([tree_hashes(copy / '1'), tree_hashes(copy / '2')], given)
        # Until a runner collects the request, the instance has no intake.
        self.assertIsNone(status(self.instance)['intake'])
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        [intake] = engine.state['intakes']
        self.assertEqual({key: value for key, value in intake.items() if key != 'at'},
                         {'request': path.name, 'reason': REASON, 'ended_at': None,
                          'parts': [{'folder': str(copy / '1'), 'pipeline': None, 'done_at': None},
                                    {'folder': str(copy / '2'), 'pipeline': None, 'done_at': None}]})
        saved = Runner(self.instance, self.skill).state
        self.assertEqual((saved['intakes'], path.name in saved['seen_requests']), ([intake], True))
        engine.ingest_inputs()
        self.assertEqual(len(engine.state['intakes']), 1)
        shown = status(self.instance)['intake']
        self.assertTrue(shown['held'])
        self.assertEqual([(part['status'], part['pipelines']) for part in shown['intakes'][0]['parts']],
                         [('waiting', {}), ('waiting', {})])

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'requires named pipes in the filesystem')
    def test_a_submission_must_not_require_a_writer_to_open_a_pipe(self):
        from coordination import submission_folder

        folder = self.part('with-pipe')
        os.mkfifo(folder / 'pending')
        with self.assertRaisesRegex(ValueError, 'pending is not a regular file'):
            submission_folder(folder)

    def test_each_refusal_of_the_command_leaves_nothing_behind(self):
        # Each folder is checked by the function that checks the folder of `submit` (coordination.submission_folder),
        # whose refusals test_submission goes through one by one. Here the folder refused stands first in one case
        # and second in the other, so that every folder is seen to be checked.
        good = self.part('good')
        empty = self.part('empty')
        (empty / 'report.md').write_text(' \n', encoding='utf-8')
        cases = [
            (['--reason', 'R.'], 'intake needs --folder, once for each part, and --reason'),
            (['--folder', good], 'intake needs --folder, once for each part, and --reason'),
            (['--folder', good, '--reason', '  '], 'intake needs a nonempty --reason'),
            (['--folder', empty, '--folder', good, '--reason', 'R.'], 'needs a nonempty report.md at the top level'),
            (['--folder', good, '--folder', self.root / 'missing', '--reason', 'R.'], 'missing is not a folder'),
            (['--withdraw', 'request0.json'], 'This instance has no intake request named request0.json'),
            (['--withdraw', 'request0.json', '--reason', 'R.'],
             'To withdraw unassigned parts, use --withdraw with the original request filename. '
             'Omit --folder and --reason.'),
        ]
        for arguments, expected in cases:
            with self.subTest(arguments=[str(argument) for argument in arguments]):
                code, answer = self.operator('intake', self.instance, *arguments)
                self.assertEqual(code, 1, answer)
                self.assertIn(expected, answer['error'])
                self.assertEqual(self.requests(), [])
        # A copy that fails part-way, as on a full disk, leaves no folder among the requests.
        copytree = shutil.copytree

        def full(source, target, **options):
            if Path(target).name == '2':
                raise OSError(28, 'There is not enough space on the disk')
            return copytree(source, target, **options)

        with patch('coordination.shutil.copytree', side_effect=full):
            code, answer = self.operator('intake', self.instance, '--folder', good, '--folder', good, '--reason', 'R.')
        self.assertEqual(code, 1)
        self.assertIn('There is not enough space on the disk', answer['error'])
        self.assertEqual(self.requests(), [])

    def test_a_submission_cannot_contain_the_destination_of_its_own_copy(self):
        parent = self.instance.parent
        (parent / 'report.md').write_text('A development.', encoding='utf-8')
        for command in ('submit', 'intake'):
            with self.subTest(command=command), patch('coordination.shutil.copytree') as copy:
                code, answer = self.operator(command, self.instance, '--folder', parent, '--reason', REASON)
                copy.assert_not_called()
                self.assertEqual(code, 1, answer)
                self.assertIn('contains the destination', answer['error'])
                self.assertEqual(self.requests(), [])

    def test_failed_rename_or_request_write_leaves_only_the_original(self):
        good = self.part('good')
        for command in ('submit', 'intake'):
            for target in ('coordination.rename_directory', 'runner.write_json'):
                with self.subTest(command=command, target=target), patch(target, side_effect=OSError('disk full')):
                    code, answer = self.operator(command, self.instance, '--folder', good, '--reason', REASON)
                    self.assertEqual(code, 1, answer)
                    self.assertIn('disk full', answer['error'])
                    self.assertEqual(self.requests(), [])
                    self.assertTrue((good / 'report.md').is_file())

    def test_error_after_request_publication_preserves_the_copy(self):
        def publish_then_fail(path, request):
            write_json(path, request)
            raise OSError('interrupted after publication')

        good = self.part('good')
        for command in ('submit', 'intake'):
            with self.subTest(command=command), patch('runner.write_json', side_effect=publish_then_fail) as writer:
                code, answer = self.operator(command, self.instance, '--folder', good, '--reason', REASON)
                self.assertEqual(code, 1, answer)
                self.assertIn('interrupted after publication', answer['error'])
                request = read_json(writer.call_args.args[0])
                folder = request['folder'] if command == 'submit' else request['folders'][0]
                self.assertEqual(tree_hashes(Path(folder)), tree_hashes(good))

    def test_memory_pressure_during_collection_leaves_each_request_for_retry(self):
        import errno
        for command in ('submit', 'intake'):
            with self.subTest(command=command):
                code, answer = self.operator(command, self.instance, '--folder', self.part(command), '--reason', REASON)
                self.assertEqual(code, 0, answer)
                name = Path(answer['request']).name
                engine = Runner(self.instance, self.skill)
                with patch('runner.submission_folder', side_effect=OSError(errno.ENOMEM, 'out of memory')):
                    with self.assertRaises(OSError):
                        engine.ingest_inputs()
                recovered = Runner(self.instance, self.skill)
                self.assertNotIn(name, recovered.state['seen_requests'])
                recovered.ingest_inputs()
                recovered.ingest_inputs()
                self.assertEqual(recovered.state['seen_requests'].count(name), 1)
                self.assertIsNone(recovered.state['last_error'])
                if command == 'submit':
                    self.assertEqual([self.given(recovered, pid) for pid in self.submissions(recovered)], [name])
                else:
                    self.assertEqual([item['request'] for item in recovered.state['intakes']], [name])
                    self.assertTrue(intake_hold(recovered.state))

    def test_a_request_whose_copy_cannot_be_taken_up_is_refused_and_the_runner_goes_on(self):
        answer = self.give(self.part('one'), self.part('two'))
        path = Path(answer['request'])
        (Path(read_json(path)['folders'][1]) / 'report.md').unlink()
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        error = engine.state['last_error']['error']
        self.assertTrue(error.startswith(f'intake request {path.name} refused: '), error)
        self.assertIn('needs a nonempty report.md', error)
        self.assertEqual(engine.state.get('intakes', []), [])
        self.assertIn(path.name, Runner(self.instance, self.skill).state['seen_requests'])
        self.assertFalse(intake_hold(engine.state))


class OrderTests(IntakeCase):
    def test_the_parts_go_to_peers_one_at_a_time_in_their_order_as_operator_submissions(self):
        folders = [self.part(name) for name in ('one', 'two', 'three')]
        name = Path(self.give(*folders)['request']).name
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        engine.advance_intake()
        [first] = self.submissions(engine)
        # The part is an operator submission as `submit` makes one: its pipeline, its peer's assignment and its source.
        submission = {'by': 'operator', 'role': None, 'task': None, 'reason': REASON}
        pipeline = engine.state['pipelines'][first]
        source = engine.session_dir(pipeline['producer'])
        self.assertEqual(pipeline, {'id': first, 'role': 'submission', 'stage': 'peer', 'producer': source.name,
                                    'peer': None, 'review': None, 'record': None, 'element': None,
                                    'previous_peers': [], 'submission': submission})
        self.assertEqual(engine.state['jobs'][first + ':peer']['task'],
                         {'source': str(source), 'source_role': 'submission', 'element': None, 'work': None,
                          'question': None, 'submission': submission})
        self.assertEqual(tree_hashes(source / 'output'), tree_hashes(folders[0]))
        self.assertEqual(self.given(engine, first), name + ':1')
        self.assertEqual(engine.state['intakes'][0]['parts'][0]['pipeline'], first)
        # Nothing more is given while the first part is not done, at however many passes.
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [first])
        # Its review publishes the candidate and wants nothing repaired: the part is done, and the next is given.
        self.carry(engine, first, self.candidate(approaches={'Small/root/induction.md': entry('Induction')}),
                   publish=True)
        record = engine.state['pipelines'][first]['record']
        self.assertEqual(read_json(self.instance / 'knowledge/changes' / record / 'provenance.json')['submission'],
                         submission)
        engine.advance_intake()
        _, second = self.submissions(engine)
        self.assertEqual(self.given(engine, second), name + ':2')
        self.assertIsNotNone(engine.state['intakes'][0]['parts'][0]['done_at'])
        # Its review publishes nothing and wants nothing repaired: done as well, and the third is given.
        candidate = self.candidate(approaches={'Small/root/telescoping.md': entry('Telescoping')})
        self.carry(engine, second, candidate, publish=False)
        self.assertEqual((engine.state['pipelines'][second]['stage'], engine.state['pipelines'][second]['record']),
                         ('done', None))
        engine.advance_intake()
        *_, third = self.submissions(engine)
        self.assertEqual(self.given(engine, third), name + ':3')
        shown = status(self.instance)['intake']
        self.assertTrue(shown['held'])
        self.assertEqual([(part['status'], part['pipelines']) for part in shown['intakes'][0]['parts']],
                         [('done', {first: 'done'}), ('done', {second: 'done'}), ('in_progress', {third: 'peer'})])
        self.assertIsNone(shown['intakes'][0]['ended_at'])
        # With the last part done, the intake ends and the time is kept.
        self.carry(engine, third, candidate, publish=False)
        before = time.time()
        engine.advance_intake()
        self.assertEqual(len(self.submissions(engine)), 3)
        self.assertFalse(intake_hold(engine.state))
        shown = status(self.instance)['intake']
        self.assertFalse(shown['held'])
        self.assertGreaterEqual(shown['intakes'][0]['ended_at'], before)
        self.assertEqual(shown['intakes'][0]['ended_at'], shown['intakes'][0]['parts'][2]['done_at'])
        # A pass after the end changes nothing.
        saved = (self.instance / 'runner/state.json').read_bytes()
        engine.advance_intake()
        self.assertEqual((self.instance / 'runner/state.json').read_bytes(), saved)

    def test_a_part_is_kept_open_through_a_chain_of_repairs_and_closed_by_a_review_that_asks_for_none(self):
        # A runner is started again at several steps of the part, and goes on from where the one before it was.
        self.give(self.part('one'), self.part('two'))
        Runner(self.instance, self.skill).ingest_inputs()
        # Collected, and not yet given: the hold is in force, and the part is given once.
        engine = Runner(self.instance, self.skill)
        self.assertTrue(intake_hold(engine.state))
        engine.advance_intake()
        engine = Runner(self.instance, self.skill)
        engine.advance_intake()
        [first] = self.submissions(engine)
        self.assertEqual(engine.state['intakes'][0]['parts'][0]['pipeline'], first)
        candidate = self.candidate(approaches={'Small/root/induction.md': entry('Induction')})
        # Its review publishes nothing and wants a repair, which goes to a peer of its own: the ordinary repair.
        key = self.carry(engine, first, candidate, repairs='# To repair\n\nThe entry leaves out the case of no terms.\n')
        self.assertEqual(engine.state['jobs'][key]['task']['repair_round'], 0)
        engine = Runner(self.instance, self.skill)  # with the repair just queued
        engine.advance_intake()
        _, repair = self.submissions(engine)
        self.assertEqual(engine.state['pipelines'][first]['stage'], 'done')
        self.assertEqual(engine.state['pipelines'][repair]['submission']['task'], first)
        self.assertIsNone(engine.state['intakes'][0]['parts'][0]['done_at'])
        # The review of the repair publishes nothing and wants a repair again, for an outstanding defect that it
        # explains: a further repair, the exception to the one ordinary round.
        defect = 'The repaired entry asserts that the sum of no terms is one, which is false.'
        key = self.carry(engine, repair, candidate, repairs='# To repair\n\nThe entry still leaves out that case.\n',
                         exception=defect)
        self.assertEqual(engine.state['jobs'][key]['task']['repair_round'], 1)
        engine.advance_intake()
        *_, again = self.submissions(engine)
        self.assertEqual(engine.state['pipelines'][again]['submission'],
                         {'by': engine.state['jobs'][key]['session'], 'role': 'review', 'task': repair, 'reason': None,
                          'repair_exception': defect})
        # Started again while the peer of the second repair runs.
        self.hosted(engine, 'dispatch_pending')
        engine = Runner(self.instance, self.skill)
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [first, repair, again])
        self.assertIsNone(engine.state['intakes'][0]['parts'][0]['done_at'])
        # The review of the second repair publishes nothing and wants none: the part is done, and the next is given.
        key = self.peer_ends(engine, again, candidate)
        self.assertEqual(engine.state['jobs'][key]['task']['repair_round'], 2)
        self.hosted(engine, 'dispatch_pending')
        self.review_ends(engine, key, publish=False)
        engine = Runner(self.instance, self.skill)
        engine.advance_intake()
        *_, second = self.submissions(engine)
        self.assertEqual(len(self.submissions(engine)), 4)
        self.assertTrue(self.given(engine, second).endswith(':2'))
        self.assertIsNotNone(engine.state['intakes'][0]['parts'][0]['done_at'])
        [shown, _] = status(self.instance)['intake']['intakes'][0]['parts']
        self.assertEqual(shown['pipelines'], {first: 'done', repair: 'done', again: 'done'})

    def test_a_part_stays_open_while_its_stages_fail_or_are_made_again(self):
        self.give(self.part('one'), self.part('two'))
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        engine.advance_intake()
        [first] = self.submissions(engine)
        # The peer is ended with kill-session, and a replacement is to be launched.
        self.hosted(engine, 'dispatch_pending')
        sid = engine.state['pipelines'][first]['peer']
        (engine.session_dir(sid) / 'CANCEL').touch()
        session = engine.state['sessions'][sid]
        session.update(exit_code=1, retained=True, retention={'cli_activity': True, 'native_activity': False})
        engine.finish(sid, session)
        self.assertEqual(engine.state['jobs'][first + ':peer']['status'], 'pending')
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [first])
        # The candidate cannot be published on the canon as it now is, and a new peer makes it again.
        engine.state['jobs'][first + ':peer']['not_before'] = 0
        self.hosted(engine, 'dispatch_pending')
        key = self.peer_ends(engine, first, self.candidate(approaches={'Small/root/induction.md': entry('Induction')}))
        self.hosted(engine, 'dispatch_pending')
        job = engine.state['jobs'][key]
        engine.replace_peer(job, engine.state['sessions'][job['session']], 'a build failed')
        self.assertEqual(engine.state['pipelines'][first]['stage'], 'peer')
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [first])
        self.assertIsNone(engine.state['intakes'][0]['parts'][0]['done_at'])

    def test_an_intake_given_before_another_is_done_follows_its_last_part(self):
        first = Path(self.give(self.part('a1'), self.part('a2'))['request']).name
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        engine.advance_intake()
        later = Path(self.give(self.part('b1'))['request']).name
        engine.ingest_inputs()
        engine.advance_intake()

        def close():
            # The last part given is done, as after a review that published nothing and wanted nothing repaired.
            pid = self.submissions(engine)[-1]
            engine.state['pipelines'][pid]['stage'] = 'done'
            engine.state['jobs'][pid + ':peer']['status'] = 'done'
            engine.save()
            engine.advance_intake()

        self.assertEqual([self.given(engine, pid) for pid in self.submissions(engine)], [first + ':1'])
        close()
        close()
        self.assertEqual([self.given(engine, pid) for pid in self.submissions(engine)],
                         [first + ':1', first + ':2', later + ':1'])
        self.assertIsNotNone(engine.state['intakes'][0]['ended_at'])
        self.assertTrue(intake_hold(engine.state))
        close()
        self.assertFalse(intake_hold(engine.state))
        self.assertGreaterEqual(engine.state['intakes'][1]['ended_at'], engine.state['intakes'][0]['ended_at'])

    def test_a_part_whose_copy_fails_is_given_once_by_the_runner_started_next(self):
        # The copy of a part for its peer fails, as on a full disk. The error ends the runner, which saves its state
        # (Runner.run), and the part is not recorded as given: the runner that is started next gives it, once.
        self.give(self.part('one'), self.part('two'))
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        full = OSError(28, 'There is not enough space on the disk')
        with patch.object(Runner, 'submission_source', side_effect=full), \
                self.assertRaisesRegex(OSError, 'not enough space'):
            engine.advance_intake()
        engine.save()  # as the runner does before it ends on an error (Runner.run)
        self.assertEqual(self.submissions(engine), [])
        self.assertIsNone(engine.state['intakes'][0]['parts'][0]['pipeline'])
        later = Runner(self.instance, self.skill)
        later.advance_intake()
        later.advance_intake()
        [first] = self.submissions(later)
        self.assertEqual(later.state['intakes'][0]['parts'][0]['pipeline'], first)
        self.assertTrue(self.given(later, first).endswith(':1'))


class WithdrawalTests(IntakeCase):
    def test_a_withdrawn_intake_gives_no_further_part_and_ends_with_the_part_under_way(self):
        name = Path(self.give(*[self.part(part) for part in ('one', 'two', 'three')])['request']).name
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        engine.advance_intake()
        [first] = self.submissions(engine)
        # The user has the parts that remain corrected, as after the review of a part excluded its candidate. The
        # corrected parts are given as a new intake first, and the earlier intake is withdrawn after it.
        later = Path(self.give(self.part('two-corrected'))['request']).name
        code, answer = self.operator('intake', self.instance, '--withdraw', name)
        self.assertEqual(code, 0, answer)
        self.assertEqual(set(answer), {'instance', 'request'})
        self.assertEqual(read_json(Path(answer['request'])), {'kind': 'withdrawal', 'intake': name})
        engine.ingest_inputs()
        engine.advance_intake()
        # A runner that is started again reads the withdrawal from the state and gives none of those parts either.
        engine = Runner(self.instance, self.skill)
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [first])
        shown = status(self.instance)['intake']
        self.assertTrue(shown['held'])
        self.assertEqual([part['status'] for part in shown['intakes'][0]['parts']],
                         ['in_progress', 'withdrawn', 'withdrawn'])
        # The part under way stays open through the repair that its review asks for.
        candidate = self.candidate(approaches={'Small/root/induction.md': entry('Induction')})
        self.carry(engine, first, candidate, repairs='# To repair\n\nThe entry leaves out the case of no terms.\n')
        engine.advance_intake()
        _, repair = self.submissions(engine)
        self.assertIsNone(engine.state['intakes'][0]['ended_at'])
        # The review of the repair asks for none: the part is done and the intake ends, and in the same pass the first
        # corrected part goes to its peer, so the hold does not lapse in between.
        self.carry(engine, repair, candidate)
        engine.advance_intake()
        *_, corrected = self.submissions(engine)
        self.assertEqual((len(self.submissions(engine)), self.given(engine, corrected)), (3, later + ':1'))
        self.assertIsNotNone(engine.state['intakes'][0]['ended_at'])
        self.assertTrue(intake_hold(engine.state))
        self.assertEqual([part['status'] for part in status(self.instance)['intake']['intakes'][0]['parts']],
                         ['done', 'withdrawn', 'withdrawn'])

    def test_a_withdrawal_that_sorts_before_its_intake_still_prevents_dispatch(self):
        path = Path(self.give(self.part('one'))['request'])
        with patch('runner.uid', return_value='request0000'):
            code, answer = self.operator('intake', self.instance, '--withdraw', path.name)
        self.assertEqual(code, 0, answer)
        withdrawal = Path(answer['request'])
        stamp = 1700000000000000000
        for item in (withdrawal, path):
            os.utime(item, ns=(stamp, stamp))
        self.assertEqual(withdrawal.stat().st_mtime_ns, path.stat().st_mtime_ns)
        self.assertLess(withdrawal.name, path.name)
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        restarted = Runner(self.instance, self.skill)
        restarted.ingest_inputs()
        restarted.advance_intake()
        self.assertEqual(self.submissions(restarted), [])
        self.assertFalse(intake_hold(restarted.state))
        self.assertTrue(restarted.state['intakes'][0]['withdrawn'])
        for request in (path, withdrawal):
            self.assertEqual(restarted.state['seen_requests'].count(request.name), 1)

    def test_withdrawal_records_the_directory_spelling_on_a_case_insensitive_volume(self):
        path = Path(self.give(self.part('one'))['request'])
        alternate = path.with_name(path.name.upper())
        if not alternate.is_file():
            self.skipTest('This volume distinguishes filename case.')
        code, answer = self.operator('intake', self.instance, '--withdraw', alternate.name)
        self.assertEqual(code, 0, answer)
        self.assertEqual(read_json(answer['request'])['intake'], path.name)
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [])
        self.assertTrue(engine.state['intakes'][0]['withdrawn'])

    def test_a_withdrawal_given_before_a_runner_collected_its_intake_gives_no_part(self):
        name = Path(self.give(self.part('one'), self.part('two'))['request']).name
        code, answer = self.operator('intake', self.instance, '--withdraw', name)
        self.assertEqual(code, 0, answer)
        # Exercise a later timestamp as well as the tie in the preceding test.
        stamp = (self.instance / 'control/requests' / name).stat().st_mtime_ns + 10**9
        os.utime(answer['request'], ns=(stamp, stamp))
        engine = Runner(self.instance, self.skill)
        engine.ingest_inputs()
        engine.advance_intake()
        self.assertEqual(self.submissions(engine), [])
        self.assertFalse(intake_hold(engine.state))
        shown = status(self.instance)['intake']
        self.assertFalse(shown['held'])
        self.assertIsNotNone(shown['intakes'][0]['ended_at'])
        self.assertEqual([part['status'] for part in shown['intakes'][0]['parts']], ['withdrawn', 'withdrawn'])


class HoldTests(IntakeCase):
    def test_new_attempts_explorations_and_formalizers_wait_for_the_last_part_and_the_rest_goes_on(self):
        # Beneath the root, Small.sumZero is settled and waits for a formalizer, and Small.sumSucc is work that remains.
        self.half()
        self.configure(max_sessions=10, organizer_every_records=1)
        engine = Runner(self.instance, self.skill)
        self.assertIn(ZERO, engine.model['formalizable'])
        # Work that waited when the intake was given: a new attempt, and a task whose session handed it over.
        waiting = engine.producer('attempt')
        going = engine.producer('attempt')
        before = engine.session_dir('sbefore')
        (before / 'output').mkdir(parents=True)
        engine.state['jobs'][going]['task']['continues'] = [str(before)]
        engine.save()
        producing = {pid for pid, p in engine.state['pipelines'].items() if p['role'] in PRODUCERS}
        self.give(self.part('one'))
        code, answer = self.operator('review', self.instance, '--element', ZERO)
        self.assertEqual(code, 0, answer)
        self.hosted(engine, 'tick')
        # The part's peer, the comprehensive review and the organizer that was due are launched. Nothing of the three
        # roles is made or launched, the task whose session handed it over included: its next session is new.
        self.assertEqual(self.launched(engine), ['organizer', 'peer', 'review'])
        self.assertEqual((engine.state['jobs'][going]['status'], engine.state['jobs'][waiting]['status']),
                         ('pending', 'pending'))
        self.assertEqual({pid for pid, p in engine.state['pipelines'].items() if p['role'] in PRODUCERS}, producing)
        self.assertEqual((engine.state.get('last_launch'), engine.state['attempt_launches'],
                          engine.state['explore_requested']), (None, 0, False))
        # A pass in which nothing has changed writes nothing.
        saved = (self.instance / 'runner/state.json').read_bytes()
        self.hosted(engine, 'tick')
        self.assertEqual((self.instance / 'runner/state.json').read_bytes(), saved)
        self.assertTrue(status(self.instance)['intake']['held'])
        # The part is done: the hold ends in the same pass, and the research goes on as it would have from the start.
        [first] = self.submissions(engine)
        candidate = self.candidate(approaches={'Small/sumSucc/induction.md': entry('Induction')})
        self.carry(engine, first, candidate, publish=False)
        self.hosted(engine, 'tick')
        self.assertFalse(intake_hold(engine.state))
        self.assertIsNotNone(engine.state['intakes'][0]['ended_at'])
        self.assertEqual((engine.state['jobs'][going]['status'], engine.state['jobs'][waiting]['status']),
                         ('running', 'running'))
        self.assertTrue({'attempt', 'explore', 'formalizer'} <= set(self.launched(engine)), self.launched(engine))
        formalizer, = [s for _, s in engine.active() if s['role'] == 'formalizer']
        self.assertEqual(engine.state['jobs'][formalizer['job']]['task']['element'], ZERO)

    def test_a_job_that_the_hold_keeps_back_keeps_no_slot_through_its_delay(self):
        self.half()
        self.configure(max_sessions=2)
        engine = Runner(self.instance, self.skill)
        # A formalizer that waits out the delay of a failure keeps a slot from the work after it in the order.
        formalizer = engine.state['jobs'][engine.producer('formalizer', {'element': ZERO, 'previous_changes': []})]
        formalizer['not_before'] = time.time() + 600
        organizer = engine.state['jobs'][engine.enqueue('organizer', {})]
        engine.save()
        self.assertEqual(engine.room(), 1)
        # Held back by the intake, it keeps none: the hold lasts until the last part is done.
        self.give(self.part('one'))
        engine.ingest_inputs()
        engine.advance_intake()
        self.assertEqual(engine.room(), 2)
        self.hosted(engine, 'dispatch_pending')
        self.assertEqual(self.launched(engine), ['organizer', 'peer'])
        self.assertEqual((formalizer['status'], organizer['status']), ('pending', 'running'))

    def test_the_parts_go_on_under_a_stop_and_a_formally_settled_root_until_the_last_is_done(self):
        # The intake hold is independent of a stop and formal settlement (operator/contributions.md).
        # Under the stop the next part is assigned to a peer, which launches after resume,
        # and the runner does not finish while a part is not done.
        self.formal()
        engine = Runner(self.instance, self.skill)
        self.give(self.part('one'), self.part('two'))
        self.hosted(engine, 'tick')
        self.assertEqual((engine.state['complete'], engine.state['finished']), (True, False))
        [first] = self.submissions(engine)
        candidate = self.candidate(approaches={'Small/root/induction.md': entry('Induction')})
        self.carry(engine, first, candidate)
        (self.instance / 'control/STOP').touch()
        self.hosted(engine, 'tick')
        _, second = self.submissions(engine)
        peer = engine.state['jobs'][second + ':peer']
        self.assertEqual((peer['status'], self.launched(engine), engine.state['finished']), ('pending', [], False))
        (self.instance / 'control/STOP').unlink()
        self.hosted(engine, 'tick')
        self.assertEqual(peer['status'], 'running')
        self.carry(engine, second, candidate)
        self.hosted(engine, 'tick')
        self.assertFalse(intake_hold(engine.state))
        self.assertTrue(engine.state['finished'], engine.state['jobs'])


if __name__ == '__main__':
    unittest.main()
