import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import janitor

NOW = 1_800_000_000.0
TEMP = r'C:\Users\tester\AppData\Local\Temp'
GIT = r'C:\Program Files\Git\usr\bin'
HIDDEN = subprocess.CREATE_NO_WINDOW


def started(minutes_ago, now=NOW):
    """The Windows time of a process that started so many minutes before `now`."""
    return int((now - minutes_ago * 60 + janitor.FILETIME_UNIX) * janitor.TICKS)


class Table:
    """A table of processes, built row by row. A row that is given no parent gets the id of a process
    that is not in the table, another for each row, so it is an orphan with no sibling. Ages are counted
    back from `now`."""

    def __init__(self, now=NOW):
        self.rows, self.next, self.now = [], 1000, now

    def add(self, name, minutes=120, parent=None, command='', path='', cpu=0, private=0):
        self.next += 4
        parent = 900_000 + self.next if parent is None else parent.pid if isinstance(parent, janitor.Process) else parent
        row = janitor.Process(self.next, parent, name, started(minutes, self.now), cpu, private, command, path)
        self.rows.append(row)
        return row


def settings(**overrides):
    with tempfile.TemporaryDirectory() as root:
        return janitor.load_config(root, overrides)


def named(table, previous=None, **overrides):
    """What decide() names in a table, as (rule, pid) pairs."""
    decision = janitor.decide(table.rows, NOW, previous, settings(**overrides), TEMP)
    return [(rule, process.pid) for rule, process, _ in decision.candidates]


def state(minutes_ago, *rows):
    """The state that a pass so many minutes before NOW left, with the processor times of these rows as they
    stand now."""
    return {'time': NOW - minutes_ago * 60, 'cpu': {row.key(): row.cpu for row in rows}}


# Each maker returns a table in which exactly one process meets every condition of one rule, that
# process, and the state of the pass before where the rule needs one. A test of what a rule leaves
# alone starts from such a table and changes one thing.

def helper(now=NOW):
    table = Table(now)
    target = table.add('cygwin-console-helper.exe', 20)
    table.add('conhost.exe', 20, parent=target)
    return table, target, None


def telemetry():
    table = Table()
    return table, table.add('vctip.exe', 15), None


def timeout():
    table = Table()
    return table, table.add('timeout.exe', 8, command=f'"{GIT}\\timeout.exe" 300 python -u check.py'), None


def crawler():
    table = Table()
    return table, table.add('find.exe', 90, command=f'"{GIT}\\find.exe" / -name Basic.lean', path=f'{GIT}\\find.exe'), None


def statusline():
    table = Table()
    return table, table.add('python.exe', 40, command='python "C:/Users/tester/.claude/statusline-command.py"'), None


def testhelper():
    table = Table()
    target = table.add('python.exe', 40, cpu=500,
                       command=f'python.exe -B C:\\repo\\runtime\\lean_broker.py serve {TEMP}\\tmpab12\\instance')
    return table, target, state(30, target)


MAKERS = {'helper': helper, 'telemetry': telemetry, 'timeout': timeout, 'crawler': crawler,
          'statusline': statusline, 'testhelper': testhelper}


class EveryRule(unittest.TestCase):
    """What all the rules share."""

    def test_the_process_that_meets_every_condition_is_named_and_nothing_else_is(self):
        for rule, make in MAKERS.items():
            with self.subTest(rule):
                table, target, previous = make()
                self.assertEqual(named(table, previous), [(rule, target.pid)])

    def test_a_process_whose_parent_is_alive_is_left_alone(self):
        for rule, make in MAKERS.items():
            with self.subTest(rule):
                table, target, previous = make()
                target.parent = table.add('bash.exe', 200).pid
                self.assertEqual(named(table, previous), [])

    def test_a_parent_id_that_a_younger_process_carries_counts_as_an_exited_parent(self):
        for rule, make in MAKERS.items():
            with self.subTest(rule):
                table, target, previous = make()
                target.parent = table.add('notepad.exe', 1).pid          # started after the target: the id was reused
                self.assertEqual(named(table, previous), [(rule, target.pid)])

    def test_a_process_younger_than_the_rule_asks_is_left_alone(self):
        young = {'helper': 14, 'telemetry': 9, 'timeout': 6.5, 'crawler': 59, 'statusline': 29, 'testhelper': 29}
        for rule, make in MAKERS.items():
            with self.subTest(rule):
                table, target, previous = make()
                target.created = started(young[rule])
                if previous:
                    previous = state(30, target)
                self.assertEqual(named(table, previous), [])

    def test_a_process_whose_start_time_is_unknown_is_left_alone(self):
        for rule, make in MAKERS.items():
            with self.subTest(rule):
                table, target, previous = make()
                target.created = 0
                self.assertEqual(named(table, state(30, target) if previous else None), [])

    def test_the_same_process_under_another_program_name_is_left_alone(self):
        for rule, make in MAKERS.items():
            with self.subTest(rule):
                table, target, previous = make()
                target.name = 'notepad.exe'
                self.assertEqual(named(table, previous), [])

    def test_the_age_a_rule_asks_is_the_setting(self):
        for rule, key in (('helper', 'helper_min_age_minutes'), ('telemetry', 'telemetry_min_age_minutes'),
                          ('crawler', 'crawler_min_age_minutes'), ('statusline', 'statusline_min_age_minutes'),
                          ('testhelper', 'test_helper_min_age_minutes')):
            with self.subTest(rule):
                table, target, previous = MAKERS[rule]()
                self.assertEqual(named(table, previous, **{key: 100_000}), [])

    def test_ordinary_work_is_left_alone(self):
        table = Table()
        runner = table.add('python.exe', 600, command='python -B C:\\math\\runtime\\runner.py run C:\\math\\ws\\x --token t')
        host = table.add('python.exe', 90, parent=runner, command='python -B C:\\math\\runtime\\runner.py _session C:\\math\\ws\\x\\s1')
        session = table.add('claude.exe', 90, parent=host)
        shell = table.add('bash.exe', 5, parent=session, command='bash.exe -c "source /c/Users/t/.claude/shell-snapshots/snapshot-bash-1.sh && python job.py"')
        table.add('python.exe', 5, parent=shell, command='python job.py')
        table.add('python.exe', 5000, command='python -B C:\\math\\runtime\\lean_broker.py serve C:\\math\\ws\\x')   # a broker of a research
        table.add('nohup.exe', 300, command=f'"{GIT}\\nohup.exe" python enum.py', path=f'{GIT}\\nohup.exe')
        table.add('python.exe', 300, command='python enum.py')
        table.add('chrome.exe', 900)
        table.add('conhost.exe', 300)
        previous = state(30, *table.rows)
        self.assertEqual(named(table, previous), [])


class Helper(unittest.TestCase):
    def test_another_process_of_the_same_exited_parent_keeps_the_helper(self):
        table, target, _ = helper()
        table.add('python.exe', 20, parent=target.parent)
        self.assertEqual(named(table), [])

    def test_a_child_other_than_a_console_host_keeps_the_helper(self):
        table, target, _ = helper()
        table.add('bash.exe', 10, parent=target)
        self.assertEqual(named(table), [])

    def test_a_process_that_started_before_the_helper_is_not_its_child(self):
        table, target, _ = helper()
        table.add('bash.exe', 500, parent=target)                    # carries the id of an earlier process as its parent
        self.assertEqual(named(table), [('helper', target.pid)])


class Timeout(unittest.TestCase):
    def table(self, command, minutes):
        table = Table()
        return table, table.add('timeout.exe', minutes, command=command)

    def test_the_limit_is_read_from_the_command_line(self):
        for command, limit in ((f'"{GIT}\\timeout.exe" 300 python x.py', 300), ('timeout 90s make', 90),
                               ('timeout 2m make', 120), ('timeout 1h make', 3600),
                               ('timeout -k 5 300 python x.py', 300), ('timeout --foreground 300 python x.py', 300),
                               ('timeout.exe 12.5 python x.py', 12.5)):
            with self.subTest(command):
                passed = (limit + 120) / 60
                table, target = self.table(command, passed + 0.1)
                decision = janitor.decide(table.rows, NOW, None, settings(), TEMP)
                self.assertEqual([(rule, row.pid, detail) for rule, row, detail in decision.candidates],
                                 [('timeout', target.pid, f'limit {limit:,.0f}s')])
                table, target = self.table(command, passed - 0.1)
                self.assertEqual(named(table), [])

    def test_the_grace_past_the_limit_is_the_setting(self):
        table, target = self.table('timeout 300 python x.py', 8)
        self.assertEqual(named(table, timeout_grace_seconds=600), [])

    def test_the_timeout_of_windows_is_left_alone(self):
        table, _ = self.table('C:\\Windows\\System32\\timeout.exe /t 5 /nobreak', 600)
        self.assertEqual(named(table), [])

    def test_a_timeout_whose_command_still_runs_is_left_alone(self):
        table, target = self.table('timeout 300 python x.py', 600)
        table.add('python.exe', 600, parent=target, command='python x.py')
        self.assertEqual(named(table), [])


class Crawler(unittest.TestCase):
    def one(self, name, command, path=None, minutes=90):
        table = Table()
        target = table.add(name, minutes, command=command, path=f'{GIT}\\{name}' if path is None else path)
        return table, target

    def test_du_and_recursive_grep_are_named(self):
        for name, command in (('du.exe', 'du -sh .'), ('grep.exe', 'grep -r needle .'), ('grep.exe', 'grep -inR needle .'),
                              ('grep.exe', 'grep --recursive needle .'), ('grep.exe', 'grep --dereference-recursive needle .')):
            with self.subTest(command):
                table, target = self.one(name, command)
                self.assertEqual(named(table), [('crawler', target.pid)])

    def test_a_grep_that_does_not_walk_folders_is_left_alone(self):
        for command in ('grep -v "^$"', 'grep -E "^f =|a vector"', 'grep --color needle file.txt'):
            with self.subTest(command):
                table, _ = self.one('grep.exe', command)
                self.assertEqual(named(table), [])

    def test_a_tool_that_is_not_of_git_bash_is_left_alone(self):
        table, _ = self.one('find.exe', 'find "needle"', path='C:\\Windows\\System32\\find.exe')
        self.assertEqual(named(table), [])

    def test_the_command_line_shows_where_the_tool_is_when_the_path_is_not_readable(self):
        table, target = self.one('find.exe', f'"{GIT}\\find.exe" / -name x', path='')
        self.assertEqual(named(table), [('crawler', target.pid)])
        table, _ = self.one('find.exe', 'find / -name x', path='')
        self.assertEqual(named(table), [])

    def test_a_crawler_with_a_child_is_left_alone(self):
        table, target = self.one('find.exe', 'find . -exec wc {} ;')
        table.add('wc.exe', 1, parent=target)
        self.assertEqual(named(table), [])


class TestHelper(unittest.TestCase):
    def test_a_stub_of_a_test_is_named_as_a_broker_is(self):
        table = Table()
        target = table.add('python.exe', 40, cpu=7, command=f'python -B C:\\repo\\runtime\\tests\\test_paper.py session {TEMP}\\tmpx\\scenario')
        self.assertEqual(named(table, state(30, target)), [('testhelper', target.pid)])

    def test_a_broker_that_serves_a_folder_outside_the_temp_folder_is_left_alone(self):
        table = Table()
        target = table.add('python.exe', 5000, cpu=7, command='python -B C:\\repo\\runtime\\lean_broker.py serve C:\\math\\.skill-workspace\\x')
        self.assertEqual(named(table, state(30, target)), [])

    def test_without_a_pass_before_nothing_shows_that_it_was_idle(self):
        table, target, _ = testhelper()
        self.assertEqual(named(table, None), [])

    def test_a_pass_before_that_is_too_recent_does_not_show_idleness(self):
        table, target, _ = testhelper()
        self.assertEqual(named(table, state(19, target)), [])
        self.assertEqual(named(table, state(21, target)), [('testhelper', target.pid)])

    def test_a_pass_before_that_did_not_see_the_process_does_not_show_idleness(self):
        table, target, _ = testhelper()
        self.assertEqual(named(table, state(30)), [])

    def test_processor_time_that_moved_keeps_it(self):
        table, target, previous = testhelper()
        target.cpu += 1
        self.assertEqual(named(table, previous), [])

    def test_a_running_test_keeps_it(self):
        for command in ('python -B -m unittest tests.test_paper', 'python -m pytest tests'):
            with self.subTest(command):
                table, target, previous = testhelper()
                table.add('python.exe', 2, parent=table.add('bash.exe', 2), command=command)
                self.assertEqual(named(table, previous), [])

    def test_a_child_keeps_it(self):
        table, target, previous = testhelper()
        table.add('lean.exe', 1, parent=target)
        self.assertEqual(named(table, previous), [])


class OnlyLogged(unittest.TestCase):
    def shell(self):
        table = Table()
        target = table.add('bash.exe', 90, cpu=30, command='"C:\\Program Files\\Git\\bin\\bash.exe" -c "source /c/Users/t/.claude/'
                           'shell-snapshots/snapshot-bash-17.sh 2>/dev/null || true && eval \'sleep 9\'"')
        return table, target

    def test_an_orphaned_idle_shell_of_the_bash_tool_is_counted_and_never_named(self):
        table, target = self.shell()
        decision = janitor.decide(table.rows, NOW, state(30, target), settings(), TEMP)
        self.assertEqual((decision.idle_shells, decision.candidates), (1, []))

    def test_a_shell_is_not_counted_while_it_works_or_is_young_or_has_a_child_or_a_parent(self):
        def count(table, previous):
            return janitor.decide(table.rows, NOW, previous, settings(), TEMP).idle_shells
        table, target = self.shell()
        self.assertEqual(count(table, {'time': NOW - 1800, 'cpu': {target.key(): target.cpu - 1}}), 0)
        table, target = self.shell()
        target.created = started(59)
        self.assertEqual(count(table, state(30, target)), 0)
        table, target = self.shell()
        table.add('python.exe', 5, parent=target)
        self.assertEqual(count(table, state(30, target)), 0)
        table, target = self.shell()
        target.parent = table.add('claude.exe', 500).pid
        self.assertEqual(count(table, state(30, target)), 0)

    def test_the_processor_times_to_compare_next_are_kept_for_the_processes_judged_by_idleness(self):
        table, target = self.shell()
        broker = table.add('python.exe', 40, cpu=11, command=f'python lean_broker.py serve {TEMP}\\t\\i')
        table.add('python.exe', 40, cpu=99, command='python other.py')
        decision = janitor.decide(table.rows, NOW, None, settings(), TEMP)
        self.assertEqual(decision.readings, {target.key(): 30, broker.key(): 11})

    def test_the_watched_programs_that_run_are_reported_once_each_without_the_suffix(self):
        table = Table()
        table.add('onedrive.exe', 5, parent=table.add('explorer.exe', 900))
        table.add('OneDrive.Sync.Service.exe', 5)
        table.add('Widgets.exe', 5)
        table.add('Widgets.exe', 5)
        decision = janitor.decide(table.rows, NOW, None, settings(), TEMP)
        self.assertEqual(decision.returned, ['OneDrive', 'OneDrive.Sync.Service', 'Widgets'])
        self.assertEqual(decision.candidates, [])
        self.assertEqual(janitor.decide(table.rows, NOW, None, settings(watch_apps=[]), TEMP).returned, [])


# ---------------------------------------------------------------- the system, and a stand-in for it

class FakeSystem:
    """A system whose table is a list. end() follows the contract of Windows.end(), which EndContract
    states and runs against both."""

    def __init__(self, rows, memory=(4000, 40)):
        self.rows, self.ended, self.available = list(rows), [], memory
        self.refuse = set()               # ids whose end the system refuses

    def processes(self):
        return list(self.rows)

    def details(self, process):
        return process.command, process.path

    def memory(self):
        return self.available

    def end(self, process):
        live = next((row for row in self.rows if row.pid == process.pid), None)
        if live is None or live.created != process.created or live.name.lower() != process.name.lower():
            return False
        if process.pid in self.refuse:
            raise PermissionError('access is denied')
        self.rows.remove(live)
        self.ended.append(process.pid)
        return True


def child(case, *arguments):
    """A Python process of this test that sleeps, ended when the test ends."""
    process = subprocess.Popen([sys.executable, *arguments], creationflags=HIDDEN, stdin=subprocess.DEVNULL)
    case.addCleanup(process.wait, 60)
    case.addCleanup(process.kill)
    return process


def row_of(system, pid, wait=60):
    """The row of a process in the system's table, waited for."""
    deadline = time.monotonic() + wait
    while True:
        row = next((entry for entry in system.processes() if entry.pid == pid), None)
        if row is not None or time.monotonic() >= deadline:
            return row
        time.sleep(0.05)


def gone(system, pid, wait=60):
    deadline = time.monotonic() + wait
    while any(entry.pid == pid for entry in system.processes()):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


class EndContract:
    """What end() promises, whoever keeps it. A subclass gives `system` and `live()`, a row of a process
    that runs and that the test owns."""

    def copy(self, row, **changes):
        fields = {name: getattr(row, name) for name in janitor.Process.__slots__}
        fields.update(changes)
        return janitor.Process(**fields)

    def test_the_process_of_the_row_is_ended(self):
        row = self.live()
        self.assertIs(self.system.end(row), True)
        self.assertTrue(gone(self.system, row.pid))

    def test_a_row_with_another_start_time_ends_nothing(self):
        row = self.live()
        self.assertIs(self.system.end(self.copy(row, created=row.created - 1)), False)
        self.assertIsNotNone(row_of(self.system, row.pid, wait=0))

    def test_a_row_with_another_name_ends_nothing(self):
        row = self.live()
        self.assertIs(self.system.end(self.copy(row, name='notepad.exe')), False)
        self.assertIsNotNone(row_of(self.system, row.pid, wait=0))

    def test_a_row_of_a_process_that_is_gone_ends_nothing(self):
        row = self.live()
        self.assertIs(self.system.end(row), True)
        self.assertTrue(gone(self.system, row.pid))
        self.assertIs(self.system.end(row), False)


class FakeEnd(EndContract, unittest.TestCase):
    def setUp(self):
        self.table = Table()
        self.system = FakeSystem([])

    def live(self):
        row = self.table.add('python.exe', 5)
        self.system.rows.append(row)
        return row


class WindowsEnd(EndContract, unittest.TestCase):
    def setUp(self):
        self.system = janitor.Windows()

    def live(self):
        return row_of(self.system, child(self, '-c', 'import time; time.sleep(300)').pid)


class WindowsTable(unittest.TestCase):
    def setUp(self):
        self.system = janitor.Windows()

    def test_the_row_of_a_child_of_this_test(self):
        before = time.time()
        process = child(self, '-c', 'import time; time.sleep(300)', 'janitor/test marker')
        row = row_of(self.system, process.pid)
        self.assertIsNotNone(row)
        self.assertEqual((row.parent, row.name.lower()), (os.getpid(), Path(sys.executable).name.lower()))
        self.assertTrue(row.command.endswith('janitor\\test marker') or row.command.endswith('janitor\\test marker"'), row.command)
        self.assertEqual(os.path.normcase(row.path), os.path.normcase(sys.executable))
        began = row.created / janitor.TICKS - janitor.FILETIME_UNIX
        self.assertTrue(before - 5 <= began <= time.time() + 5, (before, began))
        self.assertGreater(row.private, 0)

    def test_the_table_holds_each_id_once_and_this_process_and_its_parent(self):
        table = self.system.processes()
        ids = [row.pid for row in table]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn(os.getpid(), ids)
        self.assertIn(os.getppid(), ids)
        self.assertTrue(all(row.name for row in table))

    def test_the_command_line_is_read_only_for_the_programs_a_rule_reads(self):
        table = self.system.processes()
        self.assertTrue(all(row.name.lower() in janitor.DETAILED for row in table if row.command))
        self.assertTrue(next(row for row in table if row.pid == os.getpid()).command)

    def test_a_process_that_this_user_may_not_open_has_no_details_and_raises_nothing(self):
        system_process = next(row for row in self.system.processes() if row.pid == 4)
        self.assertEqual(self.system.details(system_process), ('', ''))

    def test_memory_is_a_count_of_megabytes_and_a_percentage(self):
        available, commit = self.system.memory()
        self.assertGreater(available, 0)
        self.assertTrue(0 < commit <= 100, commit)

    def test_a_real_orphan_is_named_and_ended_and_a_real_child_is_not_named(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / 'statusline-command.py'
            script.write_text('import time\ntime.sleep(300)\n', encoding='utf-8')
            kept = child(self, str(script))                              # its parent, this test, is alive
            launcher = subprocess.run(
                [sys.executable, '-c', 'import subprocess, sys\n'
                 'quiet = subprocess.DEVNULL\n'
                 f'print(subprocess.Popen([sys.executable, sys.argv[1]], creationflags={HIDDEN}, stdin=quiet, stdout=quiet, stderr=quiet).pid)',
                 str(script)], capture_output=True, text=True, creationflags=HIDDEN, timeout=120)
            orphan = int(launcher.stdout.strip())                        # its parent, the launcher, has ended
            self.addCleanup(subprocess.run, ['taskkill', '/F', '/PID', str(orphan)], capture_output=True, creationflags=HIDDEN)
            row = row_of(self.system, orphan)
            self.assertIsNotNone(row)
            self.assertIsNotNone(row_of(self.system, kept.pid))
            deadline = time.monotonic() + 60                             # until the system has let go of the launcher
            while any(entry.pid == row.parent and entry.created <= row.created for entry in self.system.processes()):
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.05)
            decision = janitor.decide(self.system.processes(), time.time(), None, settings(statusline_min_age_minutes=0),
                                      tempfile.gettempdir())
            mine = [(rule, process.pid) for rule, process, _ in decision.candidates if process.pid in (orphan, kept.pid)]
            self.assertEqual(mine, [('statusline', orphan)])
            self.assertIs(self.system.end(row), True)
            self.assertTrue(gone(self.system, orphan))
            self.assertIsNotNone(row_of(self.system, kept.pid, wait=0))
            kept.kill()
            kept.wait(60)


# ---------------------------------------------------------------- a pass

class Pass(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = NOW

    def run_pass(self, system, **options):
        return janitor.run_pass(self.root, system, clock=lambda: self.now, temp=TEMP, **options)

    def log(self):
        return (self.root / 'janitor.log').read_text(encoding='utf-8').splitlines()

    def test_a_pass_ends_what_the_rules_name_and_writes_one_line_for_each_and_one_for_the_pass(self):
        table, target, _ = helper()
        kept = table.add('claude.exe', 600)
        system = FakeSystem(table.rows, memory=(5123, 41))
        lines = self.run_pass(system)
        when = janitor.stamp(NOW)
        self.assertEqual(lines, [f'{when}  killed  helper pid {target.pid} (cygwin-console-helper.exe, 20 min old)',
                                 f'{when}  run  procs=3 avail=5123MB commit=41%  killed: helper=1'])
        self.assertEqual(self.log(), lines)
        self.assertEqual(system.ended, [target.pid])
        self.assertIn(kept, system.rows)

    def test_a_pass_with_nothing_to_end_says_so_with_what_it_saw(self):
        table = Table()
        table.add('OneDrive.exe', 5)
        lines = self.run_pass(FakeSystem(table.rows))
        self.assertEqual(lines, [f'{janitor.stamp(NOW)}  run  procs=1 avail=4000MB commit=40%  killed: nothing  returned-apps=[OneDrive]'])

    def test_a_process_judged_by_idleness_is_ended_on_the_pass_after_the_one_that_first_saw_it(self):
        table, target, _ = testhelper()
        system = FakeSystem(table.rows)
        self.run_pass(system)
        self.assertEqual(system.ended, [])
        self.assertEqual(json.loads((self.root / 'state.json').read_text(encoding='utf-8')),
                         {'time': NOW, 'cpu': {target.key(): 500}})
        self.now += 30 * 60
        lines = self.run_pass(system)
        self.assertEqual(system.ended, [target.pid])
        self.assertIn('killed: testhelper=1', lines[-1])

    def test_a_dry_run_ends_nothing_writes_what_it_would_end_and_leaves_the_state(self):
        table, target, _ = helper()
        system = FakeSystem(table.rows)
        lines = self.run_pass(system, dry_run=True)
        self.assertEqual(system.ended, [])
        self.assertEqual([line.split('  ')[1] for line in lines], ['would kill', 'run'])
        self.assertTrue(lines[-1].endswith('would kill: helper=1'))
        self.assertFalse((self.root / 'state.json').exists())

    def test_a_process_that_is_gone_when_its_turn_comes_is_not_counted(self):
        table, target, _ = helper()
        system = FakeSystem(table.rows)
        snapshot = system.processes()
        system.processes = lambda: snapshot                              # the table as read, while the process ends by itself
        system.rows.remove(target)
        lines = self.run_pass(system)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith('killed: nothing'))

    def test_a_refused_end_is_written_with_its_reason_and_the_pass_goes_on(self):
        table, first, _ = helper()
        second = table.add('vctip.exe', 15)
        system = FakeSystem(table.rows)
        system.refuse.add(first.pid)
        lines = self.run_pass(system)
        self.assertEqual([line.split('  ')[1] for line in lines], ['FAILED', 'killed', 'run'])
        self.assertTrue(lines[0].endswith(': access is denied'), lines[0])
        self.assertTrue(lines[-1].endswith('killed: telemetry=1'))
        self.assertEqual(system.ended, [second.pid])

    def test_the_five_largest_processes_are_written_when_memory_is_nearly_used_up(self):
        table = Table()
        for size in (10, 70, 30, 60, 20, 50, 40):
            table.add(f'job{size}.exe', 5, parent=table.add('bash.exe', 5), private=size << 20, command=f'job --size {size}')
        for memory in ((799, 10), (4000, 85)):
            with self.subTest(memory):
                lines = self.run_pass(FakeSystem(table.rows, memory=memory))
                self.assertEqual([line.split('  ', 2)[2] for line in lines[1:]],
                                 [f'pid {row.pid} job{size}.exe {size} MB | job --size {size}'
                                  for size in (70, 60, 50, 40, 30) for row in table.rows if row.name == f'job{size}.exe'])
        self.assertEqual(len(self.run_pass(FakeSystem(table.rows, memory=(800, 84)))), 1)

    def test_a_log_past_its_size_becomes_the_older_log_and_a_new_one_begins(self):
        (self.root / 'janitor.log').write_text('x' * (janitor.LOG_BYTES + 1), encoding='utf-8')
        lines = self.run_pass(FakeSystem([]))
        self.assertEqual(self.log(), lines)
        self.assertEqual((self.root / 'janitor.log.1').stat().st_size, janitor.LOG_BYTES + 1)

    def test_a_setting_of_the_folder_changes_the_rule_and_an_unknown_one_is_refused(self):
        table, target, _ = helper()
        (self.root / 'config.json').write_text('{"helper_min_age_minutes": 21}', encoding='utf-8')
        system = FakeSystem(table.rows)
        self.run_pass(system)
        self.assertEqual(system.ended, [])
        (self.root / 'config.json').write_text('{"helper_min_age": 21}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '^unknown setting: helper_min_age$'):
            self.run_pass(system)


class Commands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        folder = patch.object(janitor, 'DATA', self.root)
        folder.start()
        self.addCleanup(folder.stop)

    def run_command(self, system):
        with patch.object(janitor, 'Windows', lambda: system), patch.object(janitor, 'say', lambda text: None):
            return janitor.main(['run'])

    def test_the_run_command_makes_a_pass_in_the_data_folder(self):
        table, target, _ = helper(time.time())
        system = FakeSystem(table.rows)
        self.assertEqual(self.run_command(system), 0)
        self.assertEqual(system.ended, [target.pid])
        self.assertIn('killed: helper=1', (self.root / 'janitor.log').read_text(encoding='utf-8'))

    def test_a_pass_that_fails_writes_why_and_returns_one(self):
        class Broken(FakeSystem):
            def processes(self):
                raise OSError('the table could not be read')
        self.assertEqual(self.run_command(Broken([])), 1)
        self.assertRegex((self.root / 'janitor.log').read_text(encoding='utf-8'),
                         r'^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  ERROR  OSError: the table could not be read\n$')

    def test_a_second_pass_ends_at_once_while_one_runs(self):
        table, target, _ = helper(time.time())
        system = FakeSystem(table.rows)
        running = janitor.FileLock(self.root / 'run.lock')
        self.assertTrue(running.acquire())
        try:
            self.assertEqual(self.run_command(system), 0)
            self.assertEqual(system.ended, [])
            self.assertFalse((self.root / 'janitor.log').exists())
        finally:
            running.release()
        self.assertEqual(self.run_command(system), 0)
        self.assertEqual(system.ended, [target.pid])


if __name__ == '__main__':
    unittest.main()
