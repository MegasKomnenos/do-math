"""Windows session jobs, failure to create one and the separate lifetime of the Lean broker."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent
sys.path.insert(0, str(RUNTIME))

import lean_broker  # noqa: E402
from runtime_support import (alive, popen_options, process_identity, read_json, remove_tree,  # noqa: E402
                             terminate_process, write_json)

GIT_BASH = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Git/usr/bin/bash.exe'

# A stand-in CLI turn, the external boundary the session host launches: it runs a short-lived
# "shell" that leaves a computation behind and exits, then waits for a release file before exiting.
# The shell is the command line that follows the folder.
CLI = textwrap.dedent("""
    import subprocess, sys, time
    from pathlib import Path
    folder = Path(sys.argv[1])
    subprocess.run(sys.argv[2:], creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    while not (folder / 'release').exists():
        time.sleep(0.05)
""")

# The shell's computation, started the way nohup or a background job leaves it (detached) or with
# the request to leave the job that the broker client makes (breakaway).
SHELL = textwrap.dedent("""
    import subprocess, sys
    sys.path.insert(0, sys.argv[1])
    from runtime_support import popen_options, write_json
    try:
        subprocess.Popen([sys.executable, '-c', sys.argv[4], sys.argv[2], sys.argv[1]],
                         **popen_options(detached=True, breakaway=sys.argv[3] == 'breakaway'))
    except PermissionError:
        write_json(sys.argv[2], None)
""")

# Both shells start a computation that records its own creation identity.
COMPUTATION = textwrap.dedent("""
    import os, sys, time
    sys.path.insert(0, sys.argv[2])
    from runtime_support import process_identity, write_json
    write_json(sys.argv[1], process_identity(os.getpid()))
    time.sleep(120)
""")


def wait_for(predicate, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def kill_if_alive(identity):
    if alive(identity):
        try:
            terminate_process(identity)
        except RuntimeError:
            if alive(identity):
                raise


@unittest.skipUnless(os.name == 'nt', 'Windows job objects')
class ContainmentTests(unittest.TestCase):
    def run_turn(self, shell, hosted=True):
        """Run the stand-in turn under the production session host, from the files dispatch leaves
        for it, or directly without a host for the control. `shell` builds the shell's command line
        from the folder and the file the computation's outcome goes to. Returns the containment the
        host recorded (None without a host) and the computation's process identity, or None
        when the system refused to start it."""
        instance = Path(tempfile.mkdtemp())
        # Windows can hold the working directory briefly after the process exits. Wait for it at cleanup.
        self.addCleanup(remove_tree, instance)
        folder = instance / 'sessions/s1'
        folder.mkdir(parents=True)
        write_json(instance / 'instance.json', {'schema': 4})
        outcome = folder / 'orphan.pid'
        argv = [sys.executable, '-c', CLI, str(folder), *shell(folder, outcome)]
        if hosted:
            # The policy is the one dispatch writes for every session, with no resumption allowed, so the
            # host runs this one turn and ends the session.
            write_json(folder / 'launch.json', {'runner': process_identity(os.getpid()),
                                                'command': {'argv': argv, 'cwd': str(folder)},
                                                'end_check': {'maximum': 0, 'role': 'attempt', 'provider': 'codex',
                                                              'instance': str(instance), 'model': 'stand-in',
                                                              'retry_seconds': 60}})
            (folder / 'pack.md').write_bytes(b'')
            (folder / 'GO').write_bytes(b'go\n')
            argv = [sys.executable, '-B', str(RUNTIME / 'runner.py'), '_session', str(folder)]
        process = subprocess.Popen(argv, cwd=folder, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        self.assertTrue(wait_for(outcome.is_file, 60))
        orphan = read_json(outcome)
        if orphan is not None:
            self.addCleanup(kill_if_alive, orphan)
            # The shell that started it has ended; only job membership can still tie it to the session.
            time.sleep(0.5)
            self.assertTrue(alive(orphan), 'the computation runs while its session lives')
        (folder / 'release').write_text('')
        self.assertEqual(process.wait(timeout=60), 0)
        return (read_json(folder / 'process-job.json')['contained'] if hosted else None), orphan

    @staticmethod
    def python_shell(launch):
        return lambda folder, outcome: [sys.executable, '-c', SHELL, str(RUNTIME), str(outcome), launch, COMPUTATION]

    @staticmethod
    def git_bash_shell(folder, outcome):
        # Git Bash starting a native program in the background, as a session's shell does.
        script = folder / 'computation.py'
        script.write_text(COMPUTATION)
        command = ' '.join(f'"{Path(part).as_posix()}"' for part in (sys.executable, script, outcome, RUNTIME))
        return [str(GIT_BASH), '-c', command + ' &']

    def test_a_host_that_cannot_create_its_windows_job_records_the_failure_and_runs_the_session(self):
        from runtime_support import session_host
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            launch = {'runner': process_identity(os.getpid())}
            write_json(folder / 'launch.json', launch)
            (folder / 'GO').touch()

            def turn(session, job):
                status = read_json(session / 'process-job.json')
                self.assertIs(status['contained'], False)
                self.assertTrue(status['reason'])
                return {'exit_code': 0}

            with patch('runtime_support._SESSION_JOB', None), \
                    patch('runtime_support.WIN.CreateJobObjectW', return_value=None) as create, \
                    patch('ending.supervise', side_effect=turn) as supervise:
                self.assertEqual(session_host(folder), 0)
            create.assert_called_once()
            supervise.assert_called_once_with(folder, launch)
            self.assertEqual(read_json(folder / 'exit.json'), {'exit_code': 0})

    def test_a_detached_computation_ends_with_its_session_host(self):
        contained, orphan = self.run_turn(self.python_shell('detached'))
        self.assertTrue(contained)
        self.assertIsNotNone(orphan)
        self.assertTrue(wait_for(lambda: not alive(orphan), 10),
                        'the detached computation outlived its session host')

    def test_without_a_host_the_detached_computation_survives(self):
        # Control: the stand-in turn reproduces the leak that the host's containment closes.
        _, orphan = self.run_turn(self.python_shell('detached'), hosted=False)
        time.sleep(1)
        self.assertTrue(alive(orphan))

    def test_a_request_to_leave_the_job_is_refused_inside_a_session(self):
        # The request the broker client makes. A job that granted it would also grant it to Git
        # Bash, which asks on every program it starts where its job permits, so the session's job
        # grants it to nothing.
        contained, orphan = self.run_turn(self.python_shell('breakaway'))
        self.assertTrue(contained)
        self.assertIsNone(orphan, 'a process started inside a session left its job')

    @unittest.skipUnless(GIT_BASH.is_file(), 'Git Bash')
    def test_a_computation_started_from_git_bash_ends_with_its_session_host(self):
        # The leak observed in a running instance: computations a session ran from its shell were
        # outside the job and outlived the session.
        contained, orphan = self.run_turn(self.git_bash_shell)
        self.assertTrue(contained)
        self.assertIsNotNone(orphan)
        self.assertTrue(wait_for(lambda: not alive(orphan), 10),
                        'a computation started from Git Bash outlived its session host')


class BrokerClientTests(unittest.TestCase):
    """The production client up to the process boundary (lean_broker.ensure_broker)."""

    def paths(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        (folder / 'runner').mkdir()
        return lean_broker.Paths(folder)

    @staticmethod
    def started(paths):
        # The receipt a started broker writes; this live process stands in for the broker.
        write_json(paths.process, {'process': process_identity(os.getpid())})

    def test_a_client_outside_a_session_starts_the_broker_asking_to_leave_its_job(self):
        paths, requests = self.paths(), []

        def start(argv, **options):
            requests.append(options)
            self.started(paths)

        with patch.object(lean_broker.subprocess, 'Popen', side_effect=start):
            info = lean_broker.ensure_broker(paths)
        self.assertEqual(info['process'], process_identity(os.getpid()))
        expected = popen_options(detached=True, breakaway=True)
        self.assertEqual([{key: options.get(key) for key in expected} for options in requests], [expected])

    def test_a_client_refused_as_in_a_session_starts_nothing_and_takes_the_runners_broker(self):
        # A session's job refuses the request to leave it (the containment test above). The client
        # must not then start the broker inside that job, where it would end with the session; the
        # runner starts one, which the client finds.
        paths, requests = self.paths(), []

        def start(argv, **options):
            requests.append(options)
            raise PermissionError('this job forbids breakaway')

        with patch.object(lean_broker.subprocess, 'Popen', side_effect=start), \
                patch.object(lean_broker, 'time', wraps=time) as clock:
            clock.sleep.side_effect = lambda seconds: self.started(paths)
            info = lean_broker.ensure_broker(paths)
        self.assertEqual(info['process'], process_identity(os.getpid()))
        self.assertEqual(len(requests), 1, 'the refused client started a broker inside its job')

    def test_a_refused_client_says_that_the_runner_starts_the_broker_when_none_appears(self):
        paths, requests = self.paths(), []

        def start(argv, **options):
            requests.append(options)
            raise PermissionError('this job forbids breakaway')

        with patch.object(lean_broker.subprocess, 'Popen', side_effect=start), \
                patch.object(lean_broker, 'READY_SECONDS', 0.3), \
                self.assertRaises(RuntimeError) as raised:
            lean_broker.ensure_broker(paths)
        self.assertEqual(len(requests), 1)
        self.assertIn('the runner starts', str(raised.exception))
        self.assertIn('wait on it again', str(raised.exception))

    def test_a_client_whose_start_was_not_refused_is_sent_to_the_brokers_log_when_none_appears(self):
        # Outside a session the start is not refused. When no broker is alive after it, the broker's own
        # output is the only place that says what became of it, and the client names that file.
        paths, requests = self.paths(), []

        def start(argv, **options):
            requests.append(options)

        with patch.object(lean_broker.subprocess, 'Popen', side_effect=start), \
                patch.object(lean_broker, 'READY_SECONDS', 0.3), \
                self.assertRaises(RuntimeError) as raised:
            lean_broker.ensure_broker(paths)
        self.assertEqual(len(requests), 1)
        self.assertIn('became ready', str(raised.exception))
        self.assertIn(str(paths.log), str(raised.exception))


if __name__ == '__main__':
    unittest.main()
