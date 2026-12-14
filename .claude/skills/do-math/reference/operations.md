# Controlling an existing run

Identify the instance by its absolute path, `root.md` and the root declaration in `instance.json`. Check that this is the run the user means, especially if the same problem was posed twice. Use the installation that runs it. The procedures here are for new instances of this version. Schema 2 alone does not establish that an older run uses the same commands or state. On Windows use shells at the same privilege level throughout, since a process you cannot query may appear dead.

For a new run, follow [Starting a run](../operator/start.md) from [the operator entry point](../SKILL.md). Obtain the user's confirmation of the proposition and permission for unattended operation before launch.

## Read the current state

In PowerShell, set these paths to the installed skill and the instance. The other operator guides use the same variables.

```powershell
$skill = 'C:/repository/.claude/skills/do-math'
$instance = 'C:/research/my-problem'
$runner = "$skill/runtime/runner.py"
python $runner status $instance
```

`status` reads the run without changing it. Capture the full JSON outside the instance and select the fields you need with a JSON reader. A long run can have megabytes of history on one line. Take a fresh reading after an action. The command reads control files, saved runner state, published mathematics and process information separately. If they disagree during a transition, check again before drawing a conclusion.

| What you need to know | Where to look in `status` |
|---|---|
| Which run and whether the process is alive | `instance` and `runner_alive`. A successful query can describe a dead runner. |
| What the user has asked the runner to do | `stopped` and `draining` reflect the control files immediately. A pass already in progress can still be launching work. |
| Whether the runner finished processing | `finished` records the runner's last determination. Check for later requests and for a restart that has yet to process them. |
| What has been proved | `root_state` and `root_check`. Follow [Results](../operator/results.md) before reporting settlement, cost or a dependency map. |
| Who is working on what | `board` reads current descriptions, elements, questions and pipeline stages. `questions` shows availability, holders, explorers still choosing a question and `explore_requested`. Check `state.sessions` for actual session status. |
| Why launches are waiting | Check `intake`, `research_paused`, `deferred_peers`, `attempt_dispatch`, `subinstances`, `blocks` and `lean`. [Recovery](../operator/recovery.md) explains waits, failures, retention and restarts. |
| How far work has gone | Follow `state.jobs`, `state.pipelines` and `state.sessions` through `state.publish_queue` and `state.publication`. A session can hold capacity while `starting`, `running` or `publishing`. |
| What went wrong | Check `state.last_error` with its time, `state.settings_error` and the particular job's status, `last_error` and `not_before`. A later error can replace the first, and a successful retry can leave an old error visible. |

### Check what researchers reported to you

Whenever you inspect a run, save the full change log outside the instance and search for `For the operator:`. Include everything since the previous check. If unsure, use the count on the first line to retrieve all earlier changes too.

```powershell
python "$skill/runtime/canon_tool.py" log $instance --full --last 100
```

Read each notice in context. The log includes published change descriptions, review contributions and organizer accounts. Also check `knowledge/organizations/<id>/organization.json` for notices from organizers who summarized groups of changes outside the log range, and the feedback file named by each comprehensive assessment under `knowledge/reviews/<id>/`. When review excluded a candidate or publication withheld it entirely, read the `contribution` field in the review session’s `output/assessment.json` and the peer's candidate description. Look for `rejected` or `withheld` in `state.sessions`. Those candidates have no published change to search.

Tell the user what was reported and what you could confirm. A missing result in a view can go unnoticed by the runner. An organizer may also flag a proof that needs investigation. Request a comprehensive review of the affected declarations when warranted. A notice alone changes no verdict.

## Choose how to stop or continue

Use `python $runner <command> $instance`. Match the action to the user's intention. The runner launches sessions. Each has its own **host**, a process that can resume the same conversation across several CLI turns.

| Command | What continues | What to verify |
|---|---|---|
| `stop` | At the next dispatch check the runner holds all new sessions, including peers and reviewers. Hosts hold further turns. Current turns, collection, queuing and publications can continue. | `stopped` is true. For maintenance also wait for the conditions in [Recovery](../operator/recovery.md). |
| `drain` | Lifts a stop. Existing tasks can continue in new sessions. Peers, reviews, repairs, reconciliation, intake, due organizers and publications continue. Fresh attempts, explorations and formalizations wait in every pool. | `draining` is true and `stopped` false. Check that a runner is alive to process the work. |
| `resume` | Clears **both** stop and drain. Dispatch becomes possible subject to ordinary waits, including intake. | Both flags are false. If the runner has exited, also use `start` to continue. |
| `start` | Starts a detached runner. Existing controls remain in force. | Check its returned PID and new logs, then `status`. A short run can finish before you check. |
| `run` | Runs in the foreground until exit. Use for observation when you want an attached runner. | Follow its output and check `status` from another shell. Neither launch command replaces a live runner. |

A drain has no time bound. A task can pass through several conversations. In `state.jobs`, a pending attempt, exploration or formalization without `task.continues` would start fresh work. This includes a first launch and a retry after a session left nothing. The runner excludes these jobs from its drain completion check. They can stay pending when all other jobs, sessions, publications and intakes have finished. Check `finished` and `draining`, trace what entered the canon, and report the root's actual state. A drain can finish with the root open. To pause a drain, use `stop`. To continue that drain, issue `drain` again. After a completed drain use `resume` then `start` to reopen research.

Formal settlement also ends fresh attempts and explorations, including those in subinstances. Without a drain the runner can still start ready formalizations on other parts of the argument. It continues unfinished tasks and their follow-up work. A later review can reopen the problem. Check `root_state` again when reporting completion. `finished` can precede process exit while the runner arranges archival work.

### End the processes of this run

Use this procedure when the user wants the run shut down without waiting for a drain. If they only want to replace the runner, use [Recovery](../operator/recovery.md). Killing the runner alone leaves hosts and the Lean compilation service, called the broker, running.

1. Issue `stop`. If the runner died with outstanding work, bring it back under the stop to collect sessions and finish publications. Diagnose any startup error first.
2. Let current turns finish or cancel the sessions the user intends to end. Check IDs, roles and tasks in `state.sessions` before using `python $runner kill-session $instance <session-ID>`. For full shutdown, cancel sessions waiting for another turn too. If the user wants those sessions preserved, leave dispatch paused and the runner and hosts alive. Report the pause and stop this procedure here. A host waiting behind the stop can remain `running` with `end_check.status` set to `waiting_dispatch`.
3. Verify collection. Wait for no `starting`, `running` or `publishing` sessions and no current or queued publication. Check for remaining computations and compiles. If the runner is still alive, confirm the process identity in `runner/process.json` against the live process and end only that PID. Verify exit. Never select processes by program name or rely on an old receipt.
4. Read `status` again. Leave a shared broker (`lean.broker.shared`) running for its other instances. For a private broker, only if `lean.broker_alive` is true and its work has ended, verify its current identity and end `lean.broker.process.pid`. Confirm the result. Report outstanding independent processes or pending work.

Cancellation targets one session, including its next turn. A producer's retained work normally goes to a peer. A producer with nothing to pass on can be retried. A cancelled peer, review or organizer can be replaced. A Windows host with containment applied ends processes in its job when it exits. On Linux and without containment, children can survive. [Recovery](../operator/recovery.md) explains how to trace these outcomes. Ending the processes preserves the instance. To continue later use `resume` then `start`.

## Follow a request to its effect

For the commands below use `python $runner <command> $instance <options>`. Successful short commands return JSON on stdout. An ordinary refusal returns 1 with an error on stderr. A command-line syntax error returns 2 with usage information. Check the exit code and output before assuming a request exists.

When the result contains `request`, keep the returned path. The command has written a file under `control/requests/`. A live runner takes it up on a subsequent pass, even under a stop. After a crash or a finished run it waits until `start`. Before restarting, consider what else can launch if the problem is open or reopens. Respect any stop or drain the user wants.

Look for the file name **including** `.json` in `state.seen_requests`. This records processing, including refusals. Check `state.last_error` promptly and trace the specific result below. An older runner can leave an unfamiliar request unread until a compatible restart. If a command times out or the runner exits, check the files and state before retrying. Repeating the command can create a second request.

| Command and options | Result to look for |
|---|---|
| `review` with repeated `--element <name>` or `--concern <id>` and optional `--reason <text>` | Give at least one known target. Follow the comprehensive review job and read the published findings and their effect on the named proofs. |
| `organize` | Follow the organizer job, even if no new changes were due. Read the resulting organization and any changes to the canon. |
| `reconsider-attempts` | Requests reassessment even without a previous hold. Check `attempt_dispatch` and subsequent attempts. In `reassess` mode the runner tries one main attempt at a time. The first description of work by that attempt on the board restores normal scheduling. An accepted report of no worthwhile nonduplicative work suppresses attempts again. |
| `unblock --provider codex` or `unblock --provider claude` | After account usage becomes available, check which usage and credit blocks disappeared. See [Recovery](../operator/recovery.md) for limits. |
| `subinstance --goal <name>` with `--stop`, `--resume` or `--sessions <n>` | Check the named goal's allocation and state as described below. |
| `questions --file <file>` or `describe --folder <folder> --reason <text> [--revision <n>]` | Follow the operator publication in the queue, then inspect what appeared and what was skipped. |
| `submit --folder <folder> --reason <text>` | Match the copied submission to its peer pipeline and check the review and publications. |
| `intake --folder <part> ... --reason <text>` or `intake --withdraw <request>` | Check the specific intake and each part. A withdrawal affects only parts without an assigned pipeline. |

For `review` and `organize`, the key in `state.jobs` is `operator:` followed by the request file name **without** `.json`. After publication, `record` identifies the directory under `knowledge/reviews/` or `knowledge/organizations/`. Read the assessment or organization there. A comprehensive review can commission a repair that follows its own pipeline.

Use [Contributions](../operator/contributions.md) before placing questions, descriptions or mathematics. The same guide covers two direct writes that bypass the request queue, `input --file <file>` for future sessions and `message <session-ID> --file <file>` for one current session. Verify each separately.

### Manage a subinstance

Only an organizer can open one. Its researchers work on the named goal in the same canon, with a separate pool for attempts, explorations of the goal question and their peers and reviews. The main pool handles formalizers, organizers and comprehensive reviews. `subinstances.max` limits concurrent subinstances, with zero disabling their pools. `subinstances.sessions` sets slots per pool. Both default to two, in addition to the main four.

Use the goal exactly as shown in `subinstances`. Use `--stop` or `--resume` alone to change eligibility. To change capacity, give `--sessions` with a positive integer, alone or with either action. Stopping releases the pool for another goal. Running sessions continue, and outstanding follow-up and continuation jobs can use main capacity. Resuming makes the goal eligible to queue again. Check the goal's `stopped` flag, `sessions`, `status` and `active` separately. A settled or refuted goal takes precedence over the stop flag. If a later review invalidates the proof that settled or refuted the goal, the goal can become eligible again unless stopped.

### Change settings or maintain the run

Use the instance's `settings.json` after initialization. See [Starting a run](../operator/start.md) for defaults, tool access and user decisions. Replace the file with complete valid JSON. Check `state.settings_error` and the broker's own `lean.config_error` after the change. Verify the effective settings in a later session's `input.json`. Existing sessions keep their launch snapshot. A change to acceptance policy does not reconsider earlier verdicts. Changes to allowed axioms can change formal standing.

A live runner keeps its last valid settings after a rejected edit. A fresh command can still read the edited file, fail or compute a different result. If `status` itself fails, inspect `runner/state.json` for the saved error and repair the configuration before relying on a view or restarting.

Follow [Recovery](../operator/recovery.md) for `cleanup [--dry-run]`, `restart-broker` and changes to Lean. Use `render` only with the runner off to regenerate derived views. It cannot repair the underlying evidence. Preserve the canon, runner state and locks.
