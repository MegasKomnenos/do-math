# process-janitor

process-janitor is a cleanup program for a Windows computer on which many Claude Code and do-math sessions run. Such a computer collects processes whose work is over and that nothing will end. A shell is stopped because a command ran past its time limit or because its session closed, and some of the programs that the shell had started stay behind. Each of them is small, but they do not go away by themselves. On the computer this program was written for, do-math runs that kept ten to twenty sessions busy left 311 of them in nine days.

The program removes them. Every 30 minutes it reads the system's table of processes once and ends the processes that one of six rules names. A rule describes one kind of leftover and states every condition under which a process of that kind is ended. A process that no rule names is left alone. Some things that need a person's judgment the program does not act on; it writes them to its log.

The program runs on Windows only. It needs Python 3.12 or later and imports nothing beyond Python's standard library. Its rules are written for the tools of the computer it was made for: Git Bash, the Claude Code CLI, the tests of do-math and Microsoft's C++ build tools. On a computer without one of these, the rule for it finds nothing.

## What is ended

Two things hold for every rule. The first keeps the program away from every process whose parent is alive. The second keeps it from ending any process other than the one it judged. Neither shows by itself that a process has no work left: the conditions of each rule are there for that, and the paragraphs after the table of rules say what each condition is for and how far it goes. This section describes the two things first and the six rules after them.

### The parent has exited

Every rule asks that the parent of the process has exited. A process whose parent is alive is never ended.

Windows records for each process the id of the process that started it, and it keeps that record after the parent has ended. It also gives the ids of ended processes to new ones, so the id in the record can come to belong to a process that has nothing to do with the child. The program therefore counts a parent as exited in two cases. In the first, no process has the parent's id. In the second, a process has that id but started after the child, so it cannot be the process that started the child.

The same reasoning decides what counts as a child. Several rules ask that a process has no child, and a process that names this one as its parent but started before it is not counted: it carries the id of an earlier process.

### The check at the moment of ending

A moment passes between reading the table and ending a process. In that moment the process can end by itself, and its id can pass to another process. Just before the program ends a process, it opens the process again and compares the start time and the program name with what the table gave. It ends the process only if both are the same, and it does so through the handle that it has just checked, so the process it ends is the one it compared. If either differs, it ends nothing and goes on to the next.

### The six rules

In the table below, "old" counts from the start of the process. A console host is `conhost.exe`, the process that Windows attaches to a program that has a console; it does no work of its own, so a rule that asks for no child does not count it.

| Rule | The process | It is ended when its parent has exited and |
|---|---|---|
| `helper` | `cygwin-console-helper.exe`, a helper process of Git Bash that has a console host of its own | it is at least 15 minutes old, no other process has the same exited parent, and it has no child except a console host |
| `timeout` | Git Bash's `timeout.exe`, started as `timeout [options] DURATION command` | it has no child except a console host, and more than 120 seconds have passed since the duration on its own command line ran out |
| `statusline` | a Python process whose command line contains `statusline-command.py`, the status-line script of Claude Code on that computer | it is at least 30 minutes old |
| `crawler` | `find.exe` or `du.exe` of Git Bash, or its `grep.exe` when the command line has `-r`, `-R`, `--recursive` or `--dereference-recursive` | it is at least 60 minutes old and has no child except a console host |
| `telemetry` | `vctip.exe`, the telemetry uploader of Microsoft's C++ build tools | it is at least 10 minutes old |
| `testhelper` | a Python process that a do-math test started as `lean_broker.py serve FOLDER` or as `tests\test_*.py session FOLDER`, where the folder on the command line is under the temp folder | it is at least 30 minutes old, has no child except a console host, has used no processor time since the pass before, and no test (`unittest` or `pytest`) is running |

The ages can be changed (see Settings). The rest of this section says what the conditions of each rule are for, and where a rule can reach a process that someone still wants.

A `helper` is the commonest leftover: 220 of the 311 were helpers. It has nothing to do once its shell is gone. The rule still asks that no other process has the same exited parent, because such a process is another program of the same shell that is still running, and the helper may be holding the console that program uses.

A `timeout` wrapper is `timeout 300 python check.py` and the like: it runs a command and stops it after the given time. The rule reads the duration from the wrapper's own command line, with the units `s`, `m`, `h` and `d`. A wrapper whose command still runs has that command as its child and is left alone. A wrapper that is inside its duration is left alone as well. What the rule ends is a wrapper that has outlived both its command and its own limit. The `timeout` of Windows, which is written `timeout /t 5`, does not match.

A `statusline` script is what a Claude Code session starts to draw its status line, and it reads what it is to show from that session. Once the session has exited, the script has nothing to read and no one to show its output to. The ones found on the computer this program was written for had waited for hours without using any processor time. `telemetry` is the program that Microsoft's C++ build tools start to send usage data to Microsoft; it takes no part in the build itself, and one whose parent has exited belongs to a build that is over.

The `crawler` rule is meant for a search through folders that nothing waits for any more. Two `find /` commands of that kind, whose shells had ended, ran for more than seven hours on the computer this program was written for before they were noticed. A `grep` that filters the output of another command walks no folders and is never named. The `find.exe` of Windows, which searches for text, is not named either: the rule asks that the program is under the `usr\bin` folder of Git Bash or of MSYS2. This is the rule for which a case is known in which it ends work that someone still wants. Git Bash often starts a command in a way that leaves it with an exited parent while the shell that waits for it is alive (see the next section), and the rule cannot tell that case from an abandoned search. A `find`, `du` or recursive `grep` of Git Bash that has run for 60 minutes or more and shows an exited parent is therefore ended whether or not a shell still waits for its output. Where such runs are expected, raise `crawler_min_age_minutes`.

The `testhelper` rule is for the processes that a do-math test starts to stand in for parts of a run, and that outlive the test when the test is stopped. They come in the two forms of the table, a broker and a session, and this paragraph calls either a test helper. The rule tells a test helper from the real thing by the folder on its command line. The temp folder is the one that the environment variable `TMP` names for the user who runs the program, or `TEMP` where `TMP` is not set; on Windows that is usually `AppData\Local\Temp` in the user's profile. The broker of a research serves the folder of that research, which is not under the temp folder, so the rule does not name it; a research that was set up under the temp folder would have its broker taken for a test helper. The rule asks that no test is running because a test may be using the test helper; it looks for a test anywhere on the computer, by the command lines of the Python processes, and not only for the test that started this one. It asks for idleness for the same reason, and idleness is judged from one pass to the next: the pass before must be at least 20 minutes old, it must have recorded the processor time of this process, and that time must not have moved since. A test helper that a pass sees for the first time is therefore never ended by that pass; the next pass is the earliest that can end it.

## What is only written down

Three things are written to the log and are not acted on.

The first is a background program that was switched off and runs again. The setting `watch_apps` lists program names; its default, which the table under Settings gives in full, holds the programs that were switched off on the computer this was written for, among them OneDrive and the Widgets of Windows. When one of them runs, the line of the pass carries `returned-apps=[...]`. The program does not end it. Whether such a program may run is the operator's decision, and a program that comes back has something that starts it, which ending the program would leave in place.

The second is the largest processes at a moment when memory is nearly used up. When less than 800 MB of memory is available, or 85% of the commit limit is committed, the pass writes five `low-memory` lines. The commit limit is the most memory that Windows can promise to all processes together, which is the physical memory and the paging file; a computer can run short of it while physical memory is still free. The five lines name the five processes with the most private memory, which is the memory that a process has asked for itself and shares with no other, each with its size and the end of its command line. These lines are how the operator finds out afterwards which job filled the memory. No process is ended for its size.

The third is a shell of the Claude Code Bash tool that looks abandoned. A shell is counted when its command line shows that the Bash tool started it (it reads a file under `shell-snapshots`), its parent has exited, it has no child except a console host, it is at least 60 minutes old, and it has used no processor time since the pass before. The line of the pass then carries `idle-shells=N`. Such a shell is not ended, because the table does not show reliably what a Git Bash shell is running. On the computer this was written for, commands that a live shell had started appeared in the table again and again with an exited parent, and not as children of that shell. A shell that drives a loop of long jobs can therefore look parentless, childless and idle while one of the jobs runs, and ending it would end the loop.

## Setting it up

The commands below are given from the root of the repository.

1. To see what a pass would end on this computer, run `python services/process-janitor/janitor.py run --dry-run`. It prints a `would kill` line for each process and ends nothing.
2. Run `python services/process-janitor/janitor.py install`. This registers a scheduled task of the current user, `ProcessJanitor`, which makes a pass every 30 minutes, and it starts a pass at once. A task of that name that already exists is replaced.

The task needs no administrator rights and runs without a window. A pass uses about a tenth of a second of processor time and less than 20 MB of memory, measured on a four-core computer with 265 processes, and nothing of the program stays running between passes. The task calls the program by its full path, so after the repository has been moved, `install` has to be run again.

## Commands

| Command | What it does |
|---|---|
| `python services/process-janitor/janitor.py run` | Makes one pass. `--dry-run` writes what the pass would end, ends nothing, and leaves `state.json` as it is. Only one pass runs at a time; a second ends at once. |
| `... janitor.py status` | Shows the state of the scheduled task, and from the log the passes of the last 24 hours: how many there were, what they ended by rule, and the line of the last pass. |
| `... janitor.py install` / `uninstall` | Registers the scheduled task and starts a pass, or removes the task. `uninstall` leaves the `data` folder as it is. |

## The log

`data/janitor.log` gets one line for each pass and one for each process that the pass ended.

```text
2026-11-29 07:22:52  killed  helper pid 26304 (cygwin-console-helper.exe, 59 min old)
2026-11-29 07:22:52  run  procs=364 avail=5234MB commit=50%  killed: helper=3
2026-12-08 01:22:40  run  procs=293 avail=3851MB commit=47%  killed: nothing  returned-apps=[OneDrive,OneDrive.Sync.Service]
```

In a `run` line, `procs` is the number of processes in the table, `avail` is the available memory, and `commit` is the committed share of the commit limit. After `killed:` come the numbers of processes ended, by rule. Every line names its kind after the time. The kinds other than `run` are these:

| Kind | Meaning |
|---|---|
| `killed` | A process was ended: the rule, the id, the program and the age. A `timeout` line also gives the limit that was read. |
| `would kill` | The same, from a dry run. Nothing was ended. |
| `FAILED` | The system refused to end a process that a rule named, with the system's reason. This happens for a process of another user or one that runs with administrator rights. The pass goes on. |
| `low-memory` | One of the five largest processes when memory was nearly used up. |
| `ERROR` | A pass could not be made, with the reason. No `run` line follows. |

A process that a rule named gets no line and is not counted when the check at the moment of ending finds it gone or finds its id with another process. When the log has grown past 512 KB it becomes `janitor.log.1`, in place of the file of that name from before, and a new log begins.

## Settings

The values below are the defaults. To change one, write it in `services/process-janitor/data/config.json`; a setting that the file omits keeps its default, and the file is read at the start of every pass. A name that is not in this table makes the pass fail with an `ERROR` line.

| Setting | Default | Meaning |
|---|---|---|
| `helper_min_age_minutes` | `15` | The age from which a `helper` is ended. |
| `statusline_min_age_minutes` | `30` | The age from which a `statusline` script is ended. |
| `timeout_grace_seconds` | `120` | How long past its own duration a `timeout` wrapper must be. |
| `telemetry_min_age_minutes` | `10` | The age from which the `telemetry` uploader is ended. |
| `crawler_min_age_minutes` | `60` | The age from which a `crawler` is ended. |
| `test_helper_min_age_minutes` | `30` | The age from which a `testhelper` is ended. |
| `shell_min_age_minutes` | `60` | The age from which an idle shell of the Bash tool is counted. |
| `idle_proof_minutes` | `20` | How old the pass before must be for its readings to show that a process has been idle. |
| `low_available_mb` | `800` | Below this much available memory the largest processes are written to the log. |
| `high_commit_percent` | `85` | At this committed share of the commit limit as well. |
| `watch_apps` | `["OneDrive.exe", "OneDrive.Sync.Service.exe", "Widgets.exe", "WidgetService.exe", "PhoneExperienceHost.exe", "AdobeNotificationClient.exe"]` | The program names whose running is written to the log. The default holds the programs that were switched off on the computer this was written for. |

What a rule looks for, such as the names of the programs and the patterns of the command lines, is not a setting. It is in `decide()` in `janitor.py`, and a change there belongs with a test.

## What the program keeps, and where

Everything the program keeps is in `services/process-janitor/data/`, and the repository's `.gitignore` leaves that folder out of Git.

| File | Content |
|---|---|
| `janitor.log`, `janitor.log.1` | The log and the one before it. They hold program names and the ends of command lines. |
| `state.json` | When the last pass was made, and the processor time of each process that a rule judges by idleness. |
| `config.json` | The settings, where the operator has written any. |
| `run.lock` | The file that keeps two passes from running at once. |

## What it does not cover

No process is ended for the memory or the processor time that it uses. A job that fills the memory is written to the log and goes on.

A process is ended for being one of the six kinds, and never for having an exited parent alone. The Claude Code process of a do-math session whose runner has ended has an exited parent. So does a Python computation that a shell started with `nohup` so that it would outlive the shell. Neither of these is one of the six kinds, and both are left alone. What decides is the program that a process runs, and not the way it was started: a `find` of Git Bash is judged by the `crawler` rule however it was started.

The rules find leftovers by the names and command lines of particular tools. Another shell or another tool leaves processes of its own that this program does not know, and they stay.

A leftover that meets the other conditions of its rule lives until the first pass after it has reached the rule's age. With the defaults, a console helper that meets them can therefore be up to 45 minutes old when it is ended.

## Tests

```powershell
python -m unittest discover -s services/process-janitor/tests
```

The rules are tested on tables of processes that the tests make up, one condition at a time. The part that reads the system's table and ends a process is tested on the real system, with processes that the tests start themselves; the tests end no process that they did not start. They do not show that the rules fit the tools of another computer: `run --dry-run` on that computer does.
