# claude-rotate

claude-rotate lets work that runs on the Claude Code CLI go on across several Claude accounts. A Claude subscription limits how much an account may use in each week, and on most plans in each window of five hours as well. Once an account has used a window up, every Claude Code session on the computer is refused until that window resets. A person with more than one account can log in to another and go on, but that has to be done by hand at the moment the limit is reached, and a long unattended run, such as a do-math research, reaches it at any hour.

This program does that change of account without the operator. It runs in the background, reads how much of its limits each account has used, and before the account in use reaches a limit it replaces the login that the CLI reads with that of an account that has room. It was written for the do-math runs of this repository, and it does not depend on do-math: it watches accounts, and every Claude Code session on the computer uses the login it sets.

The program runs on Windows only. It needs Python 3.12 or later and the Claude Code CLI, and it imports nothing beyond Python's standard library.

## How it works

The program is one file, `rotate.py`. The rest of this section describes what it does on each pass, because the settings and the messages in its log are stated in these terms.

**The accounts.** Each account is known to the program by a token, a single string that the command `claude setup-token` prints while the CLI is signed in to that account. A token is valid for a year and is not renewed in that time, so it can be kept in a file and used from several places at once. The tokens stand one to a line in `data/tokens.txt`. The file is read again on every pass, so a token can be added or removed while the program runs.

**The live login.** The CLI reads its login from `.credentials.json` in its configuration folder, `~/.claude` unless `CLAUDE_CONFIG_DIR` names another. A session that is running reads that file again when it changes, so a login written there serves the sessions already started as well as new ones. The account whose token stands in that file is the account in use.

**A usage check.** To learn how much an account has used, the program makes one small request to the Haiku model with the CLI, under that account's token. The CLI reports with every answer how much of each window the whole account has used, as a share between 0 and 1, and when each window resets. The windows of an account are the ones it reports: an account of a plan without a five-hour limit reports the week alone, and `status` shows it with the words `no 5-hour limit`. A check uses about 640 tokens. The account in use is checked every 5 to 30 seconds, more often the faster it fills, and at least every 10 seconds once a window is within five points of its threshold; an account that is not in use is checked every 5 minutes.

**The five-hour window.** An account's window of five hours begins with the first request after the one before it has ended. An account that is not in use would therefore start its next window only when it is switched to, and that window would end five hours after that. The program checks each account 20 seconds after its window resets, and that check is the request that starts the next window. Every account's windows then follow one another without a gap, whether the account is in use or not. An account without a five-hour limit has no window to start; while it is not in use the program checks it every 5 minutes and just after its week resets.

**A switch.** The program looks for another account only when the account in use reaches 98% of its five-hour allowance or 99% of its week, is refused, or has a login that no longer works, and once each time its week resets. Until then it stays, even where another account would come first in the order below. The accounts it can move to are the tokens below both entry thresholds, 85% of the five-hour window and 96% of the week. It takes the first of them in this order:

1. Accounts with a five-hour limit come before weekly-only accounts.
2. Among accounts with a five-hour limit, the one whose five-hour window resets soonest comes first. Where two reset at the same time, the one with more of that window remaining comes first.
3. Among weekly-only accounts, the one whose week resets soonest comes first. Where two reset at the same time, the one with more of its week remaining comes first.

When the week of the account in use resets, that account has a place in the order too, and the program switches only if another account comes before it. Otherwise the live login is not touched. An account whose reset is at the same time does not come before it, whatever its usage, because the two may be one Claude account listed twice. This use of the order keeps the program from spending a new week while the unused rest of another account's week is about to be lost.

Before switching, the watcher rechecks a destination whose reading is older than 20 seconds. It updates the Claude login in `.credentials.json` and preserves the MCP server logins in that file.

**When no account has room.** Where no other account is below the entry threshold, the account in use stays until it is refused or 99% full, and the program then moves to another account that is less than 99% full, taken in the same order. Where every account is refused, the live login stays as it is and sessions are refused, as they would be with one account. Each account is checked again just after its limit resets, and the first that has room becomes the live login.

**do-math.** A do-math runner that had a session refused holds a block on Claude for some time afterwards, and it does not learn by itself that the account has changed. After each switch, and when the account in use was refused and has usage again, the program gives the command `unblock --provider claude` to every do-math runner it finds running on the computer. It finds them in the list of processes and uses each runner's own copy of the skill. A runner ends on a command it does not know, so the program gives the command only to a runner whose process started after the `runner.py` of its copy was last changed; it names any other runner in its log, and that runner receives the command once it has been started again. Where the search for runners or a command fails, the program tries again after 30 seconds, then after waits that double up to 10 minutes, and tells only the runners not yet told. It stops when all are told, when the setting `unblock_tries` allows no more, or when the account in use is refused. The operating guide of do-math describes the command and the blocks under "Refusals, failed outputs and damaged candidates".

## Setting it up

All commands below are given from the root of the repository.

1. For each account, sign the browser in to that account and run `claude setup-token` in a terminal. The command prints a token that begins with `sk-ant-oat`.
2. Put each token on a line of its own in `services/claude-rotate/data/tokens.txt`. A name before the token is optional, as in `work = sk-ant-oat01-...`; a token without one is shown as `acct-` and four characters. Where the file does not exist yet, `python services/claude-rotate/rotate.py status` creates it with these instructions in it.
3. Run `python services/claude-rotate/rotate.py install`. This registers a scheduled task of the current user, `ClaudeRotate`, which starts the program at logon and looks every five minutes whether it still runs, and it starts the program at once. The task runs at normal priority, since the default for scheduled tasks is below normal.

A login made in the ordinary way, with `/login` or `claude auth login`, needs no token. The program watches it as an account named `login` and leaves it in place until it reaches a threshold, or until its week resets and another account comes first. It then saves that login to `data/saved-login.json` and puts a token in its place.

## Commands

| Command | What it does |
|---|---|
| `python services/claude-rotate/rotate.py status` | Shows whether the program is running and, for each account, its usage as last checked. The account in use is marked with `*`. |
| `... rotate.py run` | Runs the program in the foreground. `--once` makes one pass and stops; `--dry-run` checks and decides but never changes the live login. Only one copy runs at a time; a second ends at once. |
| `... rotate.py switch <name>` | Makes the named token the live login now. Where do-math runners could not be told, the command goes on trying as `unblock_tries` says; it can be stopped then, since the switch is already made. |
| `... rotate.py check <name>` | Checks the usage of one token now. |
| `... rotate.py restore-login` | Puts back the ordinary login that a switch replaced. The program goes on running and treats it as before. |
| `... rotate.py install` / `uninstall` | Registers and starts the scheduled task, or stops and removes it. |

The same reading is kept in a file, `services/claude-rotate/data/status.txt`, for looking at without a command. The program rewrites it on every pass, at least every 10 seconds. It shows each account's usage as last checked, with the account in use marked `*`, and the last eight switches the program made. Its times are clock times, so a copy that has been open for a while still reads true, and its second line says when it was written: a time that is not recent means that the program is not running.

`data/rotate.log` records every check, every switch and every command given to a do-math runner.

## Settings

The values below are the defaults. To change one, write it in `services/claude-rotate/data/config.json`; a setting that the file omits keeps its default, and the program reads the file when it starts.

| Setting | Default | Meaning |
|---|---|---|
| `switch_at` | `{"five_hour": 0.98, "seven_day": 0.99}` | The used share of a window at which the account in use is left. |
| `enter_below` | `{"five_hour": 0.85, "seven_day": 0.96}` | An account is moved to only while every window of it is below this. |
| `hard_limit` | `0.99` | Where no account is below `enter_below`, the account in use stays until it is this full. |
| `active_poll_seconds` | `[5, 30]` | The shortest and the longest wait between checks of the account in use. Within five points of a threshold the longest wait is 10 seconds. |
| `idle_poll_seconds` | `300` | The wait between checks of an account that is not in use. |
| `reset_margin_seconds` | `20` | How long after a window's reset the next check is made. |
| `min_dwell_seconds` | `120` | The shortest stay on an account that is not refused. |
| `model` | `"haiku"` | The model of the usage checks. |
| `live_dir` | `~/.claude` | The CLI's configuration folder, which holds the live login. |
| `claude` | found on `PATH` | The path of the CLI. |
| `unblock_tries` | `-1` | How many times the program tries to tell the running do-math runners that the live login has usage again, counted anew after each switch or reset. `-1` tries until it succeeds, `0` never tries, and `1` tries once. |
| `process_list_timeout_seconds` | `300` | How long the search for running do-math runners may take. When it takes longer, that try has failed, and the log says so. No account is checked while the search runs. |

## What the program keeps, and where

Everything the program keeps is in `services/claude-rotate/data/`, and the repository's `.gitignore` leaves that folder out of Git.

| File | Content |
|---|---|
| `tokens.txt` | The tokens. Each gives the use of one account for a year. |
| `saved-login.json` | The ordinary login that a switch replaced, with what the CLI needs to renew it. |
| `config.json` | The settings, where the operator has written any. |
| `state.json` | What the program knows of each account: its usage as last checked and when it is checked next. An account stands there under an ID made from its token, and no token is written to it. |
| `status.txt` | The usage of each account and the last switches, in words, rewritten on every pass. No token is written to it. |
| `rotate.log` | The log. No token is written to it. |
| `probe-home/`, `probe-cwd/` | The folders in which the CLI runs for a usage check. |

`tokens.txt` and `saved-login.json` are secrets of the accounts. The ignore rule keeps `git add` from taking them; `git add -f` would take them all the same.

## What a login by token lacks

The CLI treats a token as a login for requests to the models and for nothing else. The documentation of Claude Code names two things that such a login cannot do: start a Remote Control session, and fetch the connectors of the claude.ai account. Interactive sessions on the computer are without both while a token is the live login, and `restore-login` brings the ordinary login back. The sessions that do-math starts use neither.

## What it does not cover

The program reads the limits that an account reports for all its use: the five-hour window and the week. An account can also carry a weekly limit for one model. The checks made while the program was written, which run on Haiku, did not report such a limit, so a session can still be refused for one while the account as a whole has room. The program then sees no reason to switch.

The `unblock` command reaches the research runner of do-math. A run of the paper command or of the finalize pipeline waits for a usage limit inside its own process, so it goes on waiting after a switch until the time that the refusal named.

Whether Anthropic's terms allow one person to use several accounts in this way was not established when the program was written. The consumer terms read then did not speak of it. That question is the operator's to settle.

## Tests

```powershell
python -m unittest discover -s services/claude-rotate/tests
```

The tests run the program against a stand-in for the CLI and reach neither an account nor a do-math runner. They do not show that a real switch works; the record of real switches is the program's log.
