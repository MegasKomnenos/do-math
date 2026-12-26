# Controlling an existing run

Identify the run the user means before issuing a command. Check the runner, the work still under way and the mathematical result separately. Sessions can keep working after the runner exits. Review and publication can continue after a proof solves the problem.

## Identify the instance and its installation

Match the absolute path, the problem in `root.md` and the `root` declaration named in `instance.json` to the user’s request. Two instances can study the same problem.

**Identify the installation before running any command.** Even `status` can ask the Lean broker, the service that runs compilations, to save its state. These procedures apply to instances that use `schema` 4 in both `instance.json` and `runner/state.json`. The settings file uses its own schema, 1.

Compare the setup records with the installation history. If sessions have run, look under `commands` in a recent session’s `input.json` for the paths it used. Check for updates since that launch. The same path may now point to a different version.

If the instance is older or you’re unsure of the match, [identify the version you need](../operator/recovery.md#recover-an-earlier-installation) before proceeding. Keep the instance and its settings intact. On Windows, use shells at the same privilege level throughout. A process you can’t query may appear to have exited.

If the instance is ready but research has never started, follow [Starting a run](../operator/start.md). Before launch, check that the user confirmed the proposition and authorized unattended operation.

## Read the current state

In PowerShell, set the paths to the installed skill and the instance. The other operator guides use the same variables.

```powershell
$skill = 'C:/repository/.claude/skills/do-math'
$instance = 'C:/research/my-problem'
$runner = "$skill/runtime/runner.py"
```

If the user wants an immediate pause, run `python $runner stop $instance` now. A status check can take time, and the runner can launch more work while you wait.

```powershell
python $runner status $instance
```

The `status` command returns a JSON object. In a long run, the history alone can fill several megabytes, all on one line. Use a JSON reader to select the fields you need. If you save the full output, keep it private and outside the instance. It may include local paths, user material and error details.

Start with the top-level fields. For the history behind them, look under `state` for the jobs the runner assigned and the sessions that took them up.

To verify the effect of a command, run `status` again. It reads the control files, saved runner state, published mathematics and process information separately. If the readings disagree during a transition, check again.

| What you need to know | Where to look in `status` |
|---|---|
| Which instance you’re looking at and whether the runner is alive | Check `instance` and `runner_alive`. A successful query can describe a runner that has exited. |
| Which controls are in force | `stopped` and `draining` reflect the control files immediately. A pass already in progress can still launch work. |
| Whether processing has finished | `finished` records the runner’s last decision. Check for requests that arrived after that decision and work still waiting for collection. |
| Whether the problem is solved | `root_state` gives the current result. `root_check` records the last comparison with the original proposition. That comparison can remain on file after the problem reopens. See [Results](../operator/results.md) before reporting a solution. |
| How much the run has cost so far | `usage` gives token counts and cost estimates. [Check for missing reports and costs](../operator/results.md#explain-usage-and-its-gaps). |
| Who is working on what | `board` shows unfinished pipelines, descriptions, elements and questions. `questions` shows availability, holders, explorers still choosing a question and `explore_requested`. [Find the current session](#find-the-current-session) in the jobs and sessions. |
| Why launches are on hold | Check `intake`, `deferred_peers`, `attempt_dispatch`, `blocks` and `lean`. [Recovery](../operator/recovery.md) explains waits, failures, retention and restarts. |
| How far a contribution has progressed | Trace the work through `state.pipelines`, `state.jobs` and `state.sessions`, then `state.publish_queue` and `state.publication`. A session uses a slot while `starting`, `running` or `publishing`. |
| What went wrong | Check `state.last_error` and its timestamp, then `state.settings_error` and the job’s status, `last_error` and `not_before`. A later error can replace the first, and a successful retry can leave an old error visible. |

If work is waiting for Lean, check `lean.state_request_answered`. If it’s false, the queue and build lists come from an earlier snapshot, even if `lean.broker_alive` is true. If it’s true, the broker answered this query. New work can still arrive afterward.

The `lean.builds` list can include recently completed builds as well as active ones. Check each build’s `status`.

### Find the current session

The board tracks contributions through publication. To contact a researcher, identify the job and the session handling it now. Each job represents work for one role. A new session can take over the same job.

Match `pipeline` on the board to `pipeline` in `state.jobs`. Once assigned, the board’s `session` field names the producer or the folder holding a submission. It may keep the same ID through peer work and review. Even the description of the work may come from an earlier peer.

Organizers and comprehensive reviewers have no pipeline or board row of their own. Look up their jobs by `role` and inspect `task`. A comprehensive review has role `review` and `task.kind` set to `comprehensive`. Check the requested elements, concerns and conflicts to see what’s already under investigation.

A pending job may have no session yet. For a running job, use its `session` ID to check the corresponding entry in `state.sessions` before [sending a message](../operator/contributions.md#reach-the-right-sessions).

The job may still say `running` when the session says `publishing`. By then, the conversation has ended. Follow `state.publish_queue` and `state.publication` to see what the runner is doing with the output.

### Check what researchers reported to you

Researchers can flag a problem in a change description or assessment. Some reports never reach the published log. Check both the log and the underlying reviews before telling the user what researchers found.

When reviewing progress, search the detailed log for `For the operator:`. Cover all changes since your last check. The following command shows the latest 100 changes. If you save a copy, keep it private and outside the instance.

```powershell
python "$skill/runtime/canon_tool.py" log $instance --full --last 100
```

For each published change, the full log includes the peer’s description and the reviewer’s account of the contribution. If the log omits earlier changes, its first line gives the `--last` value to use for the full log. Read each notice in context.

The log groups an organizer’s summary with the changes assigned when the task began. If there were none, the summary appears on its own. Even an excerpt covering every new change can miss a recent summary grouped with older changes.

Check for reports outside the log as well.

* In `state.sessions`, check reviewers and organizers whose status is `publishing`. They’ve finished their assessments, but an earlier build can hold up publication. Look for notices in `sessions/<id>/output/`. For an organizer, read `description` in `organization.json`. For a comprehensive review, follow the `feedback` path in `assessment.json`. For a candidate, check the review and frozen proposal as described below. Report any warning promptly and verify publication separately.

* Check every organizer decision published since your last check. If a summary is missing, find the organizer job in `state.jobs` and use its `record` as the ID. Read `description` in `knowledge/organizations/<id>/organization.json`.
* For comprehensive reviews, open `knowledge/reviews/<id>/assessment.json` and follow its `feedback` path from that directory.
* For candidate reviews, look in `state.sessions` for reviews whose `status` is `integrated`. If `rejected` is true, the reviewer chose to publish nothing. If `withheld` is true, a conflict prevented the runner from publishing any part of the candidate despite a favorable review. For a published change, check `withheld` in `applied.json` to see which parts, if any, the runner deferred because of conflicts.
* If publication failed, the replacement peer’s job may point to the completed review in `task.previous_review`.

For an unpublished candidate, start in the review session’s `output/` folder. Read `contribution` in `assessment.json` and follow the `feedback` path from that folder for the full judgment. In the reviewer’s `input.json`, `task.candidate` points to the frozen proposal containing the peer’s `change.json`. Check later work for corrections before relying on either account.

The runner can preserve reports of missed index entries separately. An organizer may never see a note marked `For the organizer:` in unpublished feedback. If the warning concerns a published passage, check it against the published evidence.

If an active organizer could use the information, point that session to the passage and evidence without forwarding unpublished feedback. A later organizer won’t receive the message automatically.

Tell the user what researchers reported and what you could confirm. A notice alone changes no verdict. If someone reports a result missing from a listing, compare the declaration and published record with that listing. The runner can keep working despite the discrepancy. If an organizer questions a proof, check the evidence and [request a comprehensive review](#follow-a-request-to-its-effect) of the affected declarations when warranted.

## Choose how to stop or continue

Use `stop` when the user wants a pause. It prevents the runner from starting new sessions and pauses conversations between turns. Use `drain` when the user wants outstanding work to finish. For a shutdown without waiting for that work, [end the processes](#end-the-processes-of-this-run).

Each session has a **host**, a process that can resume the same conversation across several turns. The commands `stop`, `drain` and `resume` control when sessions and turns can start. None of them starts a runner.

**Lifting a stop can release work immediately, even if the runner has exited.** A surviving host checks for the stop itself. As soon as you issue `drain` or `resume`, the host can start another turn if the provider is available. Check which hosts are waiting before lifting the stop.

To issue a control or launch command, use `python $runner <command> $instance`.

| Command | What continues | What to verify |
|---|---|---|
| `stop` | At the next dispatch check, the runner pauses all new sessions, including peers and reviewers. Hosts wait before starting another turn. Current turns, collection, queuing and publication can continue. | `stopped` is true. For cleanup or a change of Lean, [check that the run is ready](../operator/recovery.md#prepare-for-cleanup-or-a-change-of-lean). |
| `drain` | Lifts any stop. The runner holds back fresh attempts, explorations and formalizations. New sessions can take over existing tasks. Peer work, review, repairs, reconciliation, intake, scheduled organizer work and publication can continue. | `draining` is true and `stopped` is false. Check that a runner is alive to process the work. |
| `resume` | Clears **both** stop and drain. The runner can start fresh work again once other conditions allow it. An open intake still blocks new producer sessions. | Both flags are false. If the runner has exited, also use `start` to continue. |
| `start` | Starts a detached runner and leaves existing controls in force. | Check the returned PID and new logs, then `status`. A short run can finish before you check. |
| `run` | Runs in the foreground until exit. Use it when you want to observe an attached runner. | Follow the output and check `status` from another shell. Neither launch command replaces a live runner. |

### Verify a pause or a drain

For a pause, verify `stopped` and report any work that’s still active. Leave the runner available to collect the work. A completed review can still lead to publication. A session [waiting for another turn](../operator/recovery.md#check-how-the-conversation-ended) may have files ready in `output/` that the runner hasn’t collected.

A drain has no time limit. Researchers use the usual criteria to decide when to finish, and successors can continue their work in new sessions. The runner waits for active sessions, publications, open intakes and all pending jobs except those that would start fresh research.

To identify the jobs that can remain pending after the drain, look in `state.jobs` for attempts, explorations and formalizations without `task.continues`. These include retries after a session left nothing.

To pause a drain, use `stop`. Both `stopped` and `draining` can then be true. Issue `drain` again to continue winding down. Using `resume` would also allow fresh research.

Before reporting that the run has drained, check `draining`, `finished`, any remaining jobs and publications, and whether the runner has exited. Compare the `.json` filenames in `control/requests/` with `state.seen_requests`. The runner can exit before collecting a new request and still show `finished` as true. Tell the user what entered the canon and whether the root is settled.

To process a late request while keeping fresh research on hold, leave the drain in force and use `start`. Follow the request through to its outcome. To reopen research after a drain, use `resume`, then `start` if the runner is down.

### Check whether the problem is solved

Use `root_state` and [the evidence in the canon](../operator/results.md) to report the mathematical result. A drain can finish with the problem open. A formal solution stops fresh attempts and explorations, but other work can continue. A later review can reopen the problem. Even after `finished` becomes true, the runner may still be arranging to archive work before it exits.

### Why are formalizers still working?

One proof may settle the root formally while another relies on a lemma proved only in writing. The runner looks for work to formalize along every proposed proof of the root. Once the negation is settled, it also follows proofs of the negation. Dispatch controls and other reasons for waiting still apply.

For a settled statement, [open its view](../operator/results.md#read-a-proof-in-context) and check the alternatives under `proofs`. Look for a single proof that settles the statement and is complete in Lean using only the allowed axioms. If a written proof settles the statement and the only complete Lean proof is on hold, the statement still needs formalization.

To see whether a formalizer can start, check `rests on` for each proof that settles the statement. At least one of those proofs must have all its premises from the canon formally settled. Check each premise in its own view. The declaration that settles it formally may have a different name from the one on the `rests on` line.

### End the processes of this run

Use this procedure when the user wants to shut down a run without waiting for a drain. If they only want to replace the runner, use [Recovery](../operator/recovery.md). Ending the runner alone leaves hosts and the Lean broker running. Several instances can run programs with the same name, so match each process by ID and creation time before ending it.

Before canceling a session, check what the user wants to preserve. Canceling a producer normally sends its retained work to a peer, even if the producer hadn’t finished the investigation. A producer with nothing to pass on can be retried. The runner can replace a canceled peer, reviewer or organizer. [Recovery](../operator/recovery.md) explains how to trace those outcomes.

1. Issue `stop` and verify that `stopped` is true. If the runner exited unexpectedly with work outstanding, diagnose the failure. Restart the runner with the stop still in force so it can collect sessions and finish publications.
2. Let current turns finish where possible. To cancel a session the user wants to end, check its ID and role in `state.sessions` and its task in `state.jobs`. Set `$id` to that session ID and run `python $runner kill-session $instance $id`. Check `terminated` for the intended ID. Verify that the host exited and the runner collected the work.
3. Check for hosts waiting for another turn. A session can still appear as `running` with `end_check.status` set to `waiting_dispatch`. If the user wants to preserve these conversations, keep dispatch paused and leave the runner and hosts alive. Report the pause and end this procedure here. For a full shutdown, cancel the waiting sessions as in step 2 and verify collection. A canceled peer, reviewer or organizer gets a replacement even if its output was already complete.
4. Wait until no sessions are `starting`, `running` or `publishing` and no publication is active or queued. Check for surviving computations, active `lean.builds` and queued or running compilations. If work remains and you can’t explain why, follow [Recovery](../operator/recovery.md) before proceeding. If the runner is still alive, match both `process.pid` and `process.birth` in `runner/process.json` to the live process. The operating system can reuse a PID. End only the verified runner. On Windows, use `Stop-Process -Id` with that ID. Never target all Python processes. Verify the exit and recheck `runner_alive`.
5. Read `status` again. Leave a shared broker (`lean.broker.shared`) running for its other instances. For a live private broker (`lean.broker_alive`), check `lean.state_request_answered`. If it’s false, [investigate the broker](lean-broker.md) before relying on an empty queue. Once all builds have ended and `lean.queued` and `lean.running` are empty, match `lean.broker.process.pid` and the creation time to the live process. End only that process. Confirm that it exited and check for surviving compilations.

Canceling a session also cancels its next turn. On Windows, a host with containment enabled ends the processes in its job when it exits. On Linux or without containment, child processes can survive. Report any surviving processes and pending work.

The instance remains available. When the user wants to continue, use `drain` for outstanding work only or `resume` to allow fresh research. Then use `start`.

## Follow a request to its effect

The commands below save requests for the runner to process. Check first that the runner collected the request, then verify what changed. A successful command tells you only that the request is on disk.

Read [Contributions](../operator/contributions.md) before submitting mathematics or asking the runner to publish questions or index descriptions. That guide also covers three commands that write directly, bypassing this queue. Use `input --file <file>` for future sessions and `message <session-ID> --file <file>` for one current session. The canon command `bibliography` replaces a published bibliography entry.

For the commands below, use `python $runner <command> $instance <options>`. On success, these commands return JSON on stdout. An ordinary refusal returns 1 with an error on stderr. A command-line syntax error returns 2 with usage information. Check the exit code and output before assuming a request exists.

Keep the path returned in `request`. It points to a file under `control/requests/`. A live runner collects requests on a later pass, even during a stop. If the runner has exited, the file waits for a restart. Before restarting, check what else could launch if the problem is open or a review reopens it. Respect any stop or drain the user wants.

Look for the filename **including** `.json` in `state.seen_requests`. This list includes refusals. Check `state.last_error` promptly and trace the outcome using the table below. A runner still using older code may leave an unfamiliar request pending until you restart it with a compatible version.

If a command times out or the runner exits, check the files and state before retrying. Repeating the command can create a duplicate.

The runner uses file times to approximate submission order and breaks ties by filename. If one request depends on the outcome of another, verify that outcome before sending the next request. For a mathematical development whose parts build on one another, use [ordered intake](../operator/contributions.md#bring-in-a-development-in-order).

| Command and options | Result to look for |
|---|---|
| `review` with repeated `--element <name>` or `--concern <id>` and optional `--reason <text>` | Give at least one known target. You can request a first review of a proof in the initial library even if nobody suspects an error. Give the proof’s declaration name with `--element`. Use `--reason` to tell the reviewer what to check and where to find the evidence. Follow the comprehensive review job and [check which findings changed a verdict](../operator/results.md#check-which-proof-a-finding-affects). |
| `organize` | Follow the organizer job even if no new changes were due. Read the organizer’s decision and check what changed in the canon. |
| `reconsider-attempts` | Check `attempt_dispatch` even if attempts were never paused. In `reassess` mode, the runner launches at most one fresh attempt at a time to see whether useful work is available. Normal scheduling resumes when that attempt first describes its work on the board. If the runner accepts a report that every worthwhile route would duplicate ongoing work, fresh attempts pause again. |
| `unblock --provider codex` or `unblock --provider claude` | Once the account can be used again, check which usage and credit blocks disappeared. See [Recovery](../operator/recovery.md) for limits. |
| `questions --file <file>` or `describe --folder <folder> --reason <text> --revision <n>` | Follow the operator’s publication in the queue, then check what appeared and what the runner skipped. |
| `submit --folder <folder> --reason <text>` | Match the copied submission to its peer pipeline and check the review and publications. |
| `intake --folder <part> ... --reason <text>` or `intake --withdraw <request>` | Check the intake in question and each of its parts. A withdrawal affects only parts without an assigned pipeline. |

For `review` and `organize`, the key in `state.jobs` is `operator:` followed by the request filename **without** `.json`. After publication, `record` identifies the directory under `knowledge/reviews/` or `knowledge/organizations/`. Read `assessment.json` or `organization.json` there.

If a comprehensive review calls for repairs, use the review session ID in the job’s `session` field to find the repair. Look in `state.pipelines` for a submission whose `submission.by` matches that ID and whose `submission.role` is `review`. A comprehensive review has no parent pipeline, so `submission.task` is null. [Follow the repair pipeline and its descendants](../operator/contributions.md#follow-a-pipeline-through-review-and-publication).

## Request Fast mode for Codex research sessions

Fast mode can use more of the user’s allowance or credits. Before enabling it, check that the user’s authorization covers the extra use. The [cost estimate](../operator/results.md#explain-usage-and-its-gaps) in `status` doesn’t adjust for Fast mode.

To request Fast mode, create an empty file at `control/CODEX_FAST` in the instance. Remove it to return to the CLI default for new sessions. The switch leaves reasoning effort, Claude sessions, searches, examinations and sub-reviews unchanged.

The host checks for the file once, just before the first turn. A conversation keeps its service tier when it resumes, even if you’ve added or removed the file in the meantime. When another session takes over the task, its host checks the file again.

To see whether the host requested Fast mode, open `sessions/<id>/launch.json` once the first turn has started. Look for `--service-tier` followed by `fast` in `command.argv`. Codex rejects the option on resume, so you won’t see it in the launch records under `turns/`.

## Change settings or maintain the run

To change settings after initialization, edit `settings.json` in the instance itself. Changes to the preparation files won’t reach the runner. See [Starting a run](../operator/start.md) for defaults, tool access and user decisions.

Before changing the search model, reader limit or CLI paths, check that the user’s authorization covers the change for researchers already at work. Their launch packs stay unchanged, but each new search or test of index descriptions reads the instance settings again. It can use the edited values even if the runner rejected an unrelated setting.

Replace the file with complete, valid JSON. Check `state.settings_error` and the broker’s own `lean.config_error` after the change. Verify the settings the runner gives a later session in that session’s `input.json`.

Changing the acceptance policy leaves earlier verdicts in place. Changing the allowed axioms can affect which proofs count as formal. If the runner is down, `status` can show a new result alongside an earlier `finished` or `root_check`. Verify the current proof. If the change reopens the problem, check what processing the user wants.

A live runner keeps its last valid settings after rejecting an edit. A new command can still read the edited file, fail or compute a different result. If `status` itself fails, check `runner/state.json` for the saved error and repair the configuration before relying on a view or restarting.

Follow [Recovery](../operator/recovery.md) for `cleanup [--dry-run]`, `restart-broker` and changes to Lean. Use `render` to regenerate derived views only when the runner is off. It can’t repair the underlying evidence. Preserve the canon, runner state and locks.
