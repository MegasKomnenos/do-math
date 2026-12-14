# Controlling an existing run

Identify the run the user means before you issue a command. Check the runner, the work still under way and the mathematical result separately. Sessions can keep working after the runner exits, and review and publication can continue after a proof solves the problem.

## Identify the instance and its installation

Match the absolute path, the problem in `root.md` and the `root` declaration named in `instance.json` to the user’s request. Two instances can study the same problem.

**Identify the installation before running any command.** Even `status` can ask the Lean broker, the service that runs compilations, to save its state. These procedures apply to instances with `schema` 3 in both `instance.json` and `runner/state.json`. The settings file has its own schema, 1.

Compare the setup records with the installation history. If sessions have run, look under `commands` in a recent session’s `input.json` for the paths they used. Check for updates since that launch. The same path may now point to a different version.

If the instance is older or you’re unsure of the match, [identify the version you need](../operator/recovery.md#recover-an-earlier-installation) before proceeding. Keep the instance and its settings intact. On Windows use shells at the same privilege level throughout, since a process you cannot query may appear dead.

If the instance is ready but research has never started, follow [Starting a run](../operator/start.md). Check the user’s confirmation of the proposition and permission for unattended operation before launch.

## Read the current state

In PowerShell, set these paths to the installed skill and the instance. The other operator guides use the same variables.

```powershell
$skill = 'C:/repository/.claude/skills/do-math'
$instance = 'C:/research/my-problem'
$runner = "$skill/runtime/runner.py"
```

If the user wants an immediate pause, run `python $runner stop $instance` now. A status check can take time, and the runner can launch more work while you wait.

```powershell
python $runner status $instance
```

`status` returns a JSON object. On a long run the history alone can take up several megabytes, all on one line. Use a JSON reader to select the fields you need. If you save the full output, keep it private and outside the instance. It can include local paths, user material and error details.

Start with the fields at the top level. For the history behind them, look under `state` for the jobs the runner assigned and the sessions that took them up.

To verify the effect of a command, run `status` again. It reads the control files, saved runner state, published mathematics and process information separately. If the readings disagree during a transition, check again.

| What you need to know | Where to look in `status` |
|---|---|
| Which run and whether the process is alive | `instance` and `runner_alive`. A successful query can describe a dead runner. |
| Which controls are in force | `stopped` and `draining` reflect the control files immediately. A pass already in progress can still launch work. |
| Whether processing has finished | `finished` records the runner’s last decision. Check for requests that arrived after that decision and work still waiting for collection. |
| Whether the problem is solved | `root_state` gives the current result. `root_check` records the last comparison with the original proposition. That comparison can remain on file after the problem reopens. See [Results](../operator/results.md) before reporting a solution. |
| How much account use the runner recorded | `usage` gives recorded tokens and estimated costs. [Check for missing reports and prices](../operator/results.md#explain-usage-and-its-gaps). |
| Who is working on what | `board` shows unfinished pipelines, descriptions, elements and questions. `questions` shows availability, holders, explorers still choosing a question and `explore_requested`. [Find the current session](#find-the-current-session) in the jobs and sessions. |
| Why launches are waiting | Check `intake`, `research_paused`, `deferred_peers`, `attempt_dispatch`, `blocks` and `lean`. [Recovery](../operator/recovery.md) explains waits, failures, retention and restarts. |
| How far a contribution has progressed | Trace the work through `state.pipelines`, `state.jobs` and `state.sessions`, then `state.publish_queue` and `state.publication`. A session uses a slot while `starting`, `running` or `publishing`. |
| What went wrong | Check `state.last_error` with its time, `state.settings_error` and the particular job's status, `last_error` and `not_before`. A later error can replace the first, and a successful retry can leave an old error visible. |

If work is waiting for Lean, check `lean.state_request_answered`. If it’s false, the queue and build lists come from an earlier snapshot, even if `lean.broker_alive` is true. If it’s true, the broker answered this query. New work can still arrive afterward.

The `lean.builds` list can include recently completed builds as well as active ones. Check each build’s `status`.

### Find the current session

The board tracks contributions through publication. To contact a researcher, you need the particular job and the session doing it now. Each job represents work for one role. A new session can take over the same job.

Match `pipeline` on the board to `pipeline` in `state.jobs`. Once assigned, the board’s `session` field names the producer or the folder holding a submission. It can keep that same ID through peer work and review. Even the description of the work can come from an earlier peer.

Organizers and comprehensive reviews have no pipeline or board row of their own. Look for their jobs by `role` and inspect `task`. A comprehensive review has role `review` and `task.kind` set to `comprehensive`. Check its requested elements, concerns and conflicts to see what is already under investigation.

A pending job may have no session yet. For a running job, take its `session` ID and check that entry in `state.sessions` before [sending a message](../operator/contributions.md#reach-the-right-sessions). The job can still say `running` when the session says `publishing`. By then the conversation has ended. Follow `state.publish_queue` and `state.publication` to see what the runner is doing with the output.

### Check what researchers reported to you

Researchers can flag a problem in a change description or assessment. Some of these reports never reach the published log. Look in both the log and the underlying reviews before telling the user what researchers found.

When reviewing progress, search the detailed log for `For the operator:`. Cover all changes since your last check. The following command shows the latest 100 changes. If you save a copy, keep it private and outside the instance.

```powershell
python "$skill/runtime/canon_tool.py" log $instance --full --last 100
```

For each published change, the full log includes the peer’s description and the reviewer’s account of the contribution. When the log omits earlier changes, its first line gives the `--last` value for the full log. Read each notice in context.

The log groups an organizer’s summary with the changes assigned when the task began. If there were none, the summary appears on its own. Even an excerpt covering every new change can miss a recent summary grouped with older changes.

Check for reports outside the log as well.

* Check every organizer decision published since your last check. If a summary is missing, find the organizer job in `state.jobs` and use its `record` as the ID. Read `description` in `knowledge/organizations/<id>/organization.json`.
* For comprehensive reviews, open `knowledge/reviews/<id>/assessment.json` and follow its `feedback` path from that directory.
* For candidate reviews, look in `state.sessions` for reviews with `status` set to `integrated`. If `rejected` is true, the reviewer chose to publish nothing. If `withheld` is true, a conflict prevented the runner from publishing any part of the candidate despite a favorable review. For a published change, check `withheld` in `applied.json` for any parts deferred because of conflicts.
* If publication failed, the replacement peer’s job can point to the completed review in `task.previous_review`.

For an unpublished candidate, start in the review session’s `output/` folder. Read `contribution` in `assessment.json` and follow the `feedback` path from that folder for the full judgment. In the reviewer’s `input.json`, `task.candidate` points to the frozen proposal containing the peer’s `change.json`. Check later work for corrections before relying on either account.

The runner can preserve reports of missed index entries separately. A note marked `For the organizer:` in unpublished feedback may never reach an organizer. If the warning concerns a published passage, check it against the published evidence. When it would help an active organizer, point that session to the passage and evidence without forwarding unpublished feedback. A later organizer won’t receive that message automatically.

Tell the user what researchers reported and what you could confirm. A notice alone changes no verdict. For a result reported missing from a listing, compare the declaration and published record with that listing. The runner can keep working despite such a discrepancy. If an organizer questions a proof, check the evidence and [request a comprehensive review](#follow-a-request-to-its-effect) of the affected declarations when warranted.

## Choose how to stop or continue

If the user wants to pause work, `stop` prevents the runner from starting new sessions and pauses conversations between turns. If the user wants outstanding work to finish, `drain` lets the runner see it through. For a shutdown without waiting for that work, [end the processes](#end-the-processes-of-this-run).

Each session has a **host**, a process that can resume the same conversation across several turns. The commands `stop`, `drain` and `resume` control when sessions and turns can start. None starts a runner.

**Lifting a stop can release work immediately, even if the runner has exited.** A surviving host checks the stop itself. As soon as you issue `drain` or `resume`, it can start another turn if the provider is available. Check which hosts are waiting before lifting the stop.

To issue a control or launch command, use `python $runner <command> $instance`.

| Command | What continues | What to verify |
|---|---|---|
| `stop` | At the next dispatch check the runner pauses all new sessions, including peers and reviewers. Hosts wait before starting another turn. Current turns, collection, queuing and publication can continue. | `stopped` is true. For maintenance also wait for the conditions in [Recovery](../operator/recovery.md). |
| `drain` | The command lifts any stop. The runner holds back fresh attempts, explorations and formalizations. New sessions can take over existing tasks. Peer work, review, repairs, reconciliation, intake, scheduled organizer work and publication can continue. | `draining` is true and `stopped` is false. Check that a runner is alive to process the work. |
| `resume` | Clears **both** stop and drain. The runner can start fresh work again once other conditions allow it. An open intake still blocks new producer sessions. | Both flags are false. If the runner has exited, also use `start` to continue. |
| `start` | Starts a detached runner. Existing controls remain in force. | Check its returned PID and new logs, then `status`. A short run can finish before you check. |
| `run` | Runs in the foreground until exit. Use for observation when you want an attached runner. | Follow its output and check `status` from another shell. Neither launch command replaces a live runner. |

### Verify a pause or a drain

For a pause, verify `stopped` and report any work still active. Leave the runner available to collect it. A host can be waiting for another turn, and a completed review can still lead to publication. For cleanup or a change of Lean, follow the additional checks in [Recovery](../operator/recovery.md#prepare-for-cleanup-or-a-change-of-lean).

A drain can take arbitrarily long because a task can span several conversations. The runner waits for active sessions, outstanding jobs, publications and open intakes. That includes any new sessions needed to continue existing work. It can finish with jobs still pending if those jobs would start fresh research.

To tell which jobs can wait until after the drain, look in `state.jobs` for pending attempts, explorations and formalizations. Those without `task.continues` would start fresh work. This includes retries after a session left nothing.

To pause a drain, use `stop`. Both `stopped` and `draining` can then be true. Issue `drain` again to continue winding down. Using `resume` would also allow fresh research.

Before reporting that the run has drained, check `draining`, `finished`, the remaining jobs and publications, and the runner’s exit. Compare the `.json` filenames in `control/requests/` with `state.seen_requests`. The runner can exit before collecting a new request and still show `finished` as true.

To process a late request while keeping fresh research on hold, leave the drain in force and use `start`. Follow the request through to its outcome. To reopen research after a drain, use `resume` and then `start` if the runner is down.

### Check whether the problem is solved

Use `root_state` and [the evidence in the canon](../operator/results.md) to report the mathematical result. A drain can finish with the problem open. Formal settlement stops fresh attempts and explorations, but unfinished tasks and follow-up work can continue. A later review can reopen the problem. Even once `finished` is true, the runner may still be arranging archival work before it exits.

One proof can solve the problem while another relies on results established only in writing. Unless a control or other wait intervenes, the runner can still launch formalizers for these results. It follows all proposed proofs of the root and, if the negation is settled, proofs of the negation too.

To see whether an informally settled statement is ready for a formalizer, look at `rests on` for each proof that settles it in [the declaration’s view](../operator/results.md#read-a-proof-in-context). All the canon premises of at least one such proof must be formally settled. Open each premise’s own view and check the alternatives under `proofs`. For each premise, look for a single proof that settles it and is complete in Lean using only the allowed axioms. That proof can have a different name from the one on the `rests on` line. If a written proof settles the premise and the only complete Lean proof is on hold, the premise is still only informally settled.

### End the processes of this run

Use this procedure when the user wants the run shut down without waiting for a drain. If they only want to replace the runner, use [Recovery](../operator/recovery.md). Ending only the runner leaves hosts and the Lean broker running.

Before cancelling a session, check what the user wants to preserve. Cancelling a producer normally sends its retained work to a peer, even if the producer hadn’t finished the investigation. A producer with nothing to pass on can be retried. The runner can replace a cancelled peer, reviewer or organizer. [Recovery](../operator/recovery.md) explains how to trace those outcomes.

1. Issue `stop` and verify that `stopped` is true. If the runner died with work outstanding, diagnose the failure and bring it back under the stop so it can collect sessions and finish publications.
2. Let current turns finish or cancel the sessions the user wants to end. Check each session’s ID and role in `state.sessions` and its task in `state.jobs` before using `python $runner kill-session $instance <session-ID>`. The `terminated` response identifies the target. For each cancellation, verify that the host exited and the runner collected the work.
3. Check for hosts waiting for another turn. Such a session can still appear as `running` with `end_check.status` set to `waiting_dispatch`. If the user wants to preserve these conversations, leave dispatch paused and the runner and hosts alive. Report the pause and end this procedure here. For a full shutdown, cancel the waiting sessions as in step 2 and verify collection.
4. Wait until no sessions are `starting`, `running` or `publishing` and no publication is active or queued. Check for remaining computations, active `lean.builds` and queued or running compilations. If the runner is still alive, match both `process.pid` and `process.birth` in `runner/process.json` to the live process. The operating system can reuse a PID. Once you’ve confirmed the match, end only that process and verify exit.
5. Read `status` again. Leave a shared broker (`lean.broker.shared`) running for its other instances. For a live private broker, confirm that it answered the state request and its builds and compilations have ended. If it did not answer, [investigate the broker](lean-broker.md) before relying on an empty queue. Verify the live process identity before ending `lean.broker.process.pid` and confirm exit.

Cancellation targets one session, including its next turn. On Windows, a host with containment enabled ends the processes in its job when it exits. On Linux or without containment, child processes can survive. Report any surviving processes and pending work.

The instance remains available. When the user wants to continue, use `drain` for outstanding work only or `resume` to allow fresh research, then `start`.

## Follow a request to its effect

The commands below save requests for the runner to process. A successful command tells you that the request is on disk. To find out whether the runner acted on it, follow the request through collection and check the outcome for that command.

Read [Contributions](../operator/contributions.md) before submitting mathematics or asking the runner to publish questions or index descriptions. That guide also covers two direct writes that bypass this queue, `input --file <file>` for future sessions and `message <session-ID> --file <file>` for one current session.

For the commands below use `python $runner <command> $instance <options>`. These commands return JSON on stdout when they succeed. An ordinary refusal returns 1 with an error on stderr. A command-line syntax error returns 2 with usage information. Check the exit code and output before assuming a request exists.

Keep the path returned in `request`. It points to the file under `control/requests/`. A live runner collects requests on a later pass, even during a stop. If the runner has exited, the file waits for a restart. Check what else could launch if the problem is open or a review reopens it. Respect any stop or drain the user wants.

Look for the filename **including** `.json` in `state.seen_requests`. This list includes refusals. Check `state.last_error` promptly and trace the outcome in the table below. A runner still using older code can leave an unfamiliar request pending until a compatible restart. If a command times out or the runner exits, check the files and state before retrying. Repeating the command can create a duplicate.

The runner uses file times to approximate submission order and breaks ties by filename. When one request depends on the outcome of another, verify that outcome before sending the next request. For a mathematical development whose parts build on one another, use [ordered intake](../operator/contributions.md#bring-in-a-development-in-order).

| Command and options | Result to look for |
|---|---|
| `review` with repeated `--element <name>` or `--concern <id>` and optional `--reason <text>` | Give at least one known target. You can request a first review of a proof in the initial library even if no one suspects an error. Give the proof’s declaration name with `--element`. Use `--reason` to tell the reviewer what to check and where to find the evidence. Follow the comprehensive review job and [check which findings changed a verdict](../operator/results.md#check-which-proof-a-finding-affects). |
| `organize` | Follow the organizer job even if no new changes were due. Read the organizer’s decision and check what changed in the canon. |
| `reconsider-attempts` | Check `attempt_dispatch` even if attempts were never paused. In `reassess` mode the runner launches at most one fresh attempt at a time to see whether useful work is available. When that attempt first describes its work on the board, normal scheduling resumes. If the runner accepts a report that every worthwhile route would duplicate ongoing work, fresh attempts pause again. |
| `unblock --provider codex` or `unblock --provider claude` | After account usage becomes available, check which usage and credit blocks disappeared. See [Recovery](../operator/recovery.md) for limits. |
| `questions --file <file>` or `describe --folder <folder> --reason <text> [--revision <n>]` | Follow the operator publication in the queue, then inspect what appeared and what was skipped. |
| `submit --folder <folder> --reason <text>` | Match the copied submission to its peer pipeline and check the review and publications. |
| `intake --folder <part> ... --reason <text>` or `intake --withdraw <request>` | Check the specific intake and each part. A withdrawal affects only parts without an assigned pipeline. |

For `review` and `organize`, the key in `state.jobs` is `operator:` followed by the request file name **without** `.json`. After publication, `record` identifies the directory under `knowledge/reviews/` or `knowledge/organizations/`. Read `assessment.json` or `organization.json` there.

If a comprehensive review calls for repairs, use the review session ID in the job’s `session` field to find the repair. Look in `state.pipelines` for a submission whose `submission.by` matches that ID and whose `submission.role` is `review`. A comprehensive review has no parent pipeline, so `submission.task` is null. Follow the repair and its descendants as for [a submission](../operator/contributions.md#submit-mathematics-for-review).

## Change settings or maintain the run

To change settings after initialization, edit `settings.json` in the instance itself. Changes to the preparation files won’t reach the runner. See [Starting a run](../operator/start.md) for defaults, tool access and user decisions. Replace the file with complete valid JSON. Check `state.settings_error` and the broker's own `lean.config_error` after the change. Verify the effective settings in a later session’s `input.json`. Existing sessions keep the settings they received at launch.

Changing the acceptance policy leaves earlier verdicts in place. Changing the allowed axioms can affect which proofs count as formal. If the runner is down, `status` can show a new result alongside an earlier `finished` or `root_check`. Verify the current proof and check what processing the user wants if the change reopens the problem.

A live runner keeps its last valid settings after a rejected edit. A fresh command can still read the edited file, fail or compute a different result. If `status` itself fails, inspect `runner/state.json` for the saved error and repair the configuration before relying on a view or restarting.

Follow [Recovery](../operator/recovery.md) for `cleanup [--dry-run]`, `restart-broker` and changes to Lean. Use `render` only with the runner off to regenerate derived views. It cannot repair the underlying evidence. Preserve the canon, runner state and locks.
