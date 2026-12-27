# Investigating a wait or recovering a run

Before restarting or canceling anything, find out which work is still under way and what’s holding up the next step. The runner schedules sessions and publishes results. Each session has a host that manages its conversation, and the Lean broker handles compilation. Hosts and the broker can keep working after the runner exits. Even with a live runner, publication may be waiting for a build.

[Identify the instance and installation](../reference/operations.md) before issuing commands. Keep the saved state, locks, candidates and canon intact. Use `status` from the matching installation to record the controls and the affected job, session or publication. Once you’ve identified the cause of a delay, check whether work resumes when that condition clears.

| What you observe | Where to start |
|---|---|
| You can’t match the instance to the installation | [Recover an earlier installation](#recover-an-earlier-installation) |
| The runner has exited | [Check for completion or failure before restarting](#restart-the-runner) |
| The runner is alive but work is waiting | Check [dispatch](#why-no-new-session-has-started), [model availability](#refusals-failed-outputs-and-damaged-candidates) or [publication](#when-publication-is-waiting-or-fails). |
| A conversation ended unexpectedly | [Find the next assignment and the retained evidence](#find-out-where-interrupted-work-went) |
| Maintenance is due | [Update the installation](#update-an-installation) or [prepare for cleanup or a change of Lean](#prepare-for-cleanup-or-a-change-of-lean) |

## Recover an earlier installation

Use the installation that created the instance, even if research never started. Older versions may store pending jobs and reviews differently. Preserve the metadata, settings, saved jobs, requests and publication queue. Editing the schema number or removing an unfamiliar setting would leave the underlying work in its old format.

Compare the setup records, launch logs and paths in session commands with the installation history. If the matching installation is available, use its guides and commands.

For the version immediately preceding instance schema 3, see `docs/do-math/archive/README.md` in the repository for instructions on restoring it separately. Several versions used schema 2. If you can’t establish a match, preserve the files and tell the user what information is missing.

Keep the original paths available to surviving processes. Do not replace a working installation or point an older run at a new shared broker. Restoring the software doesn’t restart the run. Before restarting, follow the instructions for that installation to check the saved controls, surviving hosts and broker, pending work and the user’s authorization.

## Why no new session has started

Check `runner_alive` first. If the runner is down, [find out why it exited](#restart-the-runner). If it’s alive, look for the task in `state.jobs`. The runner may wait to create a job until it has work to assign.

If the job is already pending, a nonempty `task.continues` means the next session would take over earlier work. The controls affect fresh work and continuing tasks differently.

* `stopped` prevents all new sessions and holds existing conversations between turns.
* `draining` prevents fresh attempts, explorations and formalizations. It lets new sessions take over unfinished tasks.
* `intake.held` blocks new sessions for those three roles even if they would continue earlier work.

None of these controls interrupts a running turn. Of the three, only `stopped` holds up the next turn of an existing conversation. A surviving host can start that turn as soon as you lift the stop, even before you restart a failed runner.

### Check capacity and eligibility

Compare the number of sessions marked `starting`, `running` or `publishing` with `max_sessions`. As slots become available, the runner considers jobs that continue earlier work before other pending jobs. Within each group, the order is organizer, reviewer, peer, formalizer, explorer, then attempt.

Fresh attempts and explorations share the delay set by `launch_interval`. This gives researchers time to describe their work or take a question before the next session reads the board. A fresh attempt also needs work remaining on the frontier. Formal settlement of the root or its negation stops fresh launches of both roles.

| Observation | What to check next |
|---|---|
| Slots are free but no fresh attempt, exploration or formalization starts | The runner starts one only if more slots remain than peers and reviewers are waiting. Count the jobs in `state.jobs` with role `peer` or `review` and status `pending`, whatever they’re waiting for. Continuing tasks and other roles aren’t subject to this rule. |
| A peer has a matching entry in `deferred_peers` | The peer responsible for the whole task is waiting for earlier submissions, repairs or reconciliation of conflicts. Follow the pipeline IDs in that entry’s `awaits` list to `state.pipelines`. Once a pipeline finishes, `record` names its published change or is null if it published nothing. The waiting peer uses no slot, but it keeps one free slot from fresh attempts, explorations and formalizations. |
| A job is `pending` with a future `not_before` | If only the retry delay is holding up the job, the runner can keep a slot free for it ahead of lower-priority jobs. A job waiting for a model or for another job of the same kind reserves no slot. Comprehensive reviews run one at a time, as do organizers. |
| A session is `publishing` | It still counts against capacity. Check the current publication and the broker queue. |
| No new formalizer | Check whether a [statement is ready for formalization](../reference/operations.md#why-are-formalizers-still-working). Look for an unfinished `formalizer` pipeline for the same statement. It prevents another assignment even after the formalizer has finished and the work has gone to a peer or reviewer. |
| No new organizer | Count published changes still awaiting organization. By default, three trigger a pass. Comprehensive reviews and organizer outputs don’t count. The user can request a pass with `organize` even without a batch. |

### Attempts and explorations that found no work

When a pipeline ends without a peer, look in `state.pipelines`. If `stage` is `done` and `disposition` is `no_research`, the runner accepted a request in `output/outcome.json` to close the task before research began. To explain the outcome, distinguish what the researcher chose from what the runner could verify.

The researcher may choose `no_research` only if the entire task, including earlier sessions, went no further than assessing what work was available. Once anyone tests an idea, even unsuccessfully, the researcher should preserve that work for a peer.

Check `declaration.json` in the producer’s session folder. Either of the following entries rules out `no_research` for the rest of the task, even if a new session takes over before the investigation begins.

* An attempt posts its objective and current investigation before beginning research. This creates a `work` entry and commits the researcher to reporting the work. Other attempts can still take a different approach to the same difficulty.
* An explorer gets a `question` entry when it takes a question or the runner assigns one. The runner can assign `q0` before the first turn.

For a successor, check every folder listed under `task.continues` in `input.json`. An earlier `output/report.md` rules out `no_research` even if the latest session left no report.

The runner can check the files, but it can’t detect an investigation that left no record. If a session was cut off, [trace the interrupted work](#find-out-where-interrupted-work-went) before drawing conclusions.

### Why fresh attempts can pause

Closing an attempt with `no_research` doesn’t by itself pause fresh attempts. To request a pause, the researcher can report that every worthwhile route they see would duplicate work under way. The optional report identifies the snapshot of the board and remaining work they assessed.

In `state.sessions`, check the reporting session’s `availability_report.status`. Only an accepted report can trigger a pause. Check `attempt_dispatch` to see whether it’s still in force.

The runner can launch one fresh attempt at a time to reassess the available work. Check `attempt_dispatch.reason` to see what prompted reassessment.

Compare successive readings of `list --remaining`. A name may have appeared or reappeared on the list. If the reason is `all_proofs_blocked`, look for a statement that stayed on the list. A refutation can rule out the only remaining proof without adding a new name.

A task covered by the report can prompt reassessment if it ends or changes its objective. Compare `work.objective` for the same pipeline across successive readings of the board, even when a peer takes over. A change in `work.investigation` alone leaves the pause in place. So does a publication that opens no new work.

The pause has no time limit. Before reassessment begins, an attempt already running can end the pause by posting its first description. To request a fresh assessment yourself, use `reconsider-attempts`.

### Why a question can stay open without a new explorer

Check `questions` in `status` for free questions, holders and explorers still choosing. An open question can still be occupied. Before launching a fresh exploration, the runner checks that free questions outnumber explorers still choosing one.

Then check `questions.explore_requested`. Fresh attempts request explorations at the configured frequency. Repeated requests set the same flag. If no question is free, the request stays pending and attempts can still start.

If the frontier has no work for an attempt or the runner has paused attempts to avoid duplication, the runner can keep requesting explorations to use spare capacity.

#### Find out who holds the question

Look for the question on the board. After a merge, several explorations may still hold it. A new explorer must wait for all those holds to end.

An exploration can finish while its question stays open. Submitting part of the work leaves the question with the exploration. Follow the candidate prepared by the peer for the whole task, including any work deferred for reconciliation. At either stage, the reviewer can release the hold by excluding the candidate that contains the contribution.

* For `q0`, the question about the whole problem, the peer puts the findings in the change description. Even a partial publication includes the full description and releases the hold. If the runner defers the entire candidate, the hold continues through reconciliation. Once `q0` is open and free, it takes precedence. The next explorer needn’t wait for the organizer’s account.
* For a narrower question, publishing the peer’s written account releases the hold. If a conflict delays that account, the question stays occupied even if the runner publishes other parts of the candidate.

An explorer can temporarily reserve a question while deciding whether to take it. This reservation is called a **lease**. While a live session holds the lease or waits in line for it, the runner leaves the question out of the count for fresh launches. An explorer can release an unused lease. Taking the question ends the lease and records the choice in `declaration.json`.

When an exploration fails before leaving any research material, the runner releases its question as it queues a fresh start. A task waiting for a successor keeps its question. If dispatch stops after the runner saves an assignment but before it registers a session, the board can show a queued assignment. The runner checks availability again at the next fresh exploration launch and replaces any provisional assignments then.

#### Check what the last explorer left open

After an explorer ends with `no_research`, the runner can wait before offering the same questions again. Check `state.questions_left.session` for the most recent such session. The wait continues while both of the following conditions hold.

* The publication sequence still matches `state.questions_left.sequence`, the sequence when that exploration began. Read the number after `revision` in `python "$skill/runtime/canon_tool.py" index $instance`. A publication can advance this number without changing the structural revision in `canon/index.json`.
* The questions now in `questions.free` are the same ones listed in `state.questions_left.free`. That list includes only questions that were free both when the exploration began and when the runner collected the outcome, even if several sessions worked on the task.

## Refusals, failed outputs and damaged candidates

Start with the job’s `last_error` and `not_before`. Compare them with the session’s `refusal`, `launch_error` and `end_check`. A single job may be waiting for a retry, a conversation may need its original model to resume, or a provider limit may be delaying several jobs.

### Check model availability

The job’s `not_before` time tells you when the runner can next consider it. Check `blocks` separately for limits on the model or provider. Read the reason, source and `until` time. An expired block may still appear in the list. A provider block affects all its models.

If a launch fails or a producer’s client exits without leaving any material, the runner can block that model and set the job’s `not_before` time just one second ahead. Once the other launch conditions are met, a new session can use another available model on the role’s list. A host resuming the same conversation must wait for the original model.

For a usage limit, the runner uses the provider’s reset time when available. Otherwise, the block starts at `retry_seconds` and doubles on repeated refusals after each wait, up to `retry_max_seconds`. Capacity and credit refusals follow the same schedule. A successful invocation launched after a block expires can clear the history of earlier delays.

Invalid output ordinarily delays the job itself. The delay starts at `retry_seconds` and doubles on successive failures up to `retry_max_seconds`. Choosing another model won’t shorten it.

A `model_refusal` affects only the job that received it. Other jobs can still use the same provider and model. Check the retained decisions and files before concluding that the stage failed.

To see which model the runner can try next, exclude models with an active model or provider block from the role’s list. If several remain, check this job’s sessions, including those before a handover, for `refusal.reason` set to `model_refusal`.

The runner prefers the first available model in the configured order with no such refusal on this job. If all have refused it this way, it chooses the one whose most recent refusal was longest ago.

For an advisory examination, check the [examiner’s model choices](start.md#choose-capacity-and-models). An official review still requires both independent reports. If GPT-6.3-Astra is unavailable, the reviewer can [obtain the second report from Claude Opus](../reference/examinations.md#official-sub-reviews).

If a Codex launch fails while reading the model list, check `launch_error`. If a resumption fails, check `end_check.authorization.basis`. When it says `resume_unavailable`, read `end_check.authorization.explanation` for the cause. The diagnostic can identify an outdated list, a missing or duplicate model entry or a context window too small for the handover warning.

Check the executable and the account supplying the list before changing any model choice. The `unblock` command can’t correct the list.

### Clear a usage or credit block

Once you confirm the account can run sessions again, use `python $runner unblock $instance --provider claude` or substitute `codex`. The runner relies on your confirmation. [Track the request](../reference/operations.md#follow-a-request-to-its-effect) and check `blocks` to see whether the usage and model credit blocks for that provider disappeared.

Capacity limits, retry blocks, job delays and dispatch controls can still prevent a launch. A new refusal can reinstate a block.

An existing `services/claude-rotate` watcher can make this request for eligible Claude runners after an account change. Check its log for skipped runners. Paper and package processes manage their own waits.

### When publication is waiting or fails

Find the request in `state.publish_queue` or the active publication in `state.publication`. The runner publishes one change at a time. It stages Lean changes on a copy of the library, runs any required builds and checks, then commits the result. Publication continues during a stop.

An edit to a question account alone requires no build. Replacing a written proof triggers a build even if the Lean source stays the same. If publication is waiting for Lean, check `lean` in `status` and consult [the broker guide](../reference/lean-broker.md). After a system interruption, the runner can retry a publication build up to twice. Look for `built_again` in `state.publication`.

If the expected work never appeared, trace what happened to the candidate. A publication conflict and a failed build lead to different jobs.

#### A frozen candidate changed

If the frozen files changed during review, the runner checks the peer’s original output against the version assigned for review. If the original still matches, the runner can restore it and have it reviewed again. Otherwise, a replacement peer prepares a new candidate. The earlier assessment can’t authorize the replacement.

#### Another publication changed the canon

At publication, the runner checks whether the proofs or texts the peer proposes to replace have changed since preparation. To avoid overwriting another researcher’s corrections, it can defer the conflicting parts or the whole candidate.

* For a partial publication, read `withheld` in `applied.json` and follow its `pipeline`. Check any published account or resolution against the files the runner installed. An account may credit a proof that never entered the canon. [Check each finding against the proof it names](results.md#check-which-proof-a-finding-affects) before reporting a change of verdict.
* If a conflict over a module or name blocked the entire candidate, the original pipeline ends without a published record. Use its `review` ID to find the session in `state.sessions`, where the runner sets `status` to `integrated` and `withheld` to true.

In either case, the runner sends the deferred work to a peer in a separate pipeline. In `state.pipelines`, find the child whose `submission.task` names the original pipeline and whose `submission.reconciliation` names a folder. If the peer will also make repairs, `submission.role` is `review`.

Use the child’s `producer` ID to open `sessions/<producer>/output/`. In the folder named by `submission.reconciliation`, open `conflicts.json`. For each affected text or proof, compare the versions the runner could recover.

* `base` shows what was in the canon when the peer ran preparation. The peer may have started writing against an earlier version. Use `base_state` to distinguish an empty starting point from a version the runner couldn’t recover.
* `proposed` is the version in the frozen candidate. For a proof, `null` means the replacement omitted `file` and kept the Lean declaration as it stood at preparation.
* `current` shows what the canon contained when the runner prepared the reconciliation report, **after** any partial publication.

For a disputed proof, compare the written records too. Look in `texts` for any deferred record. The argument can change while the Lean declaration stays the same. Check the live canon for later changes and follow the new pipeline through review.

#### A build or publication check failed

For a candidate, look for a replacement peer **on the same pipeline**. The runner cancels the old review job and points the peer to the completed review in `task.previous_review`. That peer handles any requested repairs without a separate repair pipeline. Follow the new candidate through review.

An organizer’s change goes back to an organizer if it conflicts with other work or fails a check. For either kind of proposal, read `task.previous_error` on the replacement’s job.

If compilation failed, find the first module that failed. If a build succeeded but a check found a changed reference, trace the imports of the affected module. A new import can change how Lean interprets a definition or proof in a file nobody edited.

If the reason includes `The check at the publication reports a changed statement hash`, the [Lean guide](../reference/lean.md#when-the-same-text-gets-a-different-statement-hash) explains how to interpret the old and new hashes for the named declaration.

A failed publication doesn’t by itself refute the argument.

#### A reviewer requested mathematical repairs

The reviewer can request one ordinary round of repairs in a comprehensive review or in the initial review of a candidate. Look for the request in the reviewer’s `output/repairs/report.md`. One peer handles the entire request and submits a new candidate for review.

For a candidate review, check `task.repair_round` in the reviewer’s `input.json`. Zero means the ordinary round is still available. A positive number means the reviewer can request another round only for a serious outstanding defect. If the reviewer requests one, `repair_exception` in `output/assessment.json` must explain the defect and why it warrants another peer and a full review.

If a publication conflict accompanies a repair request, the same peer handles both. Reconciliation alone uses no repair round. Replacing a session within the same pipeline also leaves the count unchanged.

## Find out where interrupted work went

After an interruption, a new researcher in the same role may continue the work, or the work may go to the next stage. To find out which happened, open the affected entry in `state.sessions`. Follow its `job` to `state.jobs` and read `task`, `session` and `pipeline`.

A pending retry may have a null `session`. Look for other sessions with the same job ID and check the pipeline’s current stage. If the runner is down, the session’s own `end-check.json` may be more recent than the entry in `status`. For a comprehensive review or an organizer, look for the publication `record` on the job itself.

### Check how the conversation ended

A host can resume the same conversation many times in one slot. Open `end_check` in the session entry. Compare `resumptions` with `maximum` to see how many more turns the host can start.

For a live session, compare `status` inside `end_check` with the session’s `end-check.json`. A host marked `waiting_dispatch` is either paused by a stop or about to check whether it can start the next turn. A host marked `waiting_provider` is waiting for the model or provider. A peer, reviewer or organizer in either state may already have written its output. The runner collects it only after the session ends.

If the conversation has ended, read `source`, `basis` and `explanation` under `authorization` to find out who ended it and why.

Researchers in every role normally reconsider whether their work is complete after a turn. Both `task_completed` and `no_way_forward` can send work on to the next stage. Read the explanation and report to see what the researcher finished. An explorer can complete a worthwhile investigation while the question stays open. An attempt may have proved several lemmas without resolving the difficulty that prompted it.

For a producer, check `retention.cli_activity` and `retention.native_activity` after collection. Either kind of activity counts as retained material, as does anything left inside `output/` or `work/`. A board description or question assignment in `declaration.json` alone doesn’t count. Read the files and conversation to see what mathematics survived.

When a peer, reviewer or organizer decides to finish, the host checks the structure and references the next stage needs. For a peer or organizer, it also checks for a completed advisory examination. This **transport check** can’t certify the mathematics.

If the host rejects the decision, look under `error` in that turn’s `decision-check.json`. If the conversation resumes, the next prompt includes the reason.

If the check reports only [a changed frozen candidate](#a-frozen-candidate-changed), the host accepts the reviewer’s decision to end. The runner records `candidate changed after review assignment` as the review job’s `last_error`.

A provider refusal can arrive after the session has written a valid `output/end-decision.json` for the current request. The host can still accept the decision. If the host sees a cancellation from the operator before it decides, the cancellation takes precedence.

| What ended the conversation | Where to look |
|---|---|
| `handed_over` or `context_limit` | The job returns to `pending` with the folder in `task.continues`, normally without a failure delay. A new session in that role gets a new pack. The work and any held question stay with the task. |
| `interrupted` or `resume_unavailable` for a producer | If material survived, the task normally continues in a new session. For `interrupted`, the exception below can send the work directly to a peer. If nothing survived, the runner can retry the job from the start. |
| Interrupted peer, reviewer or organizer | Look for a replacement with access to the partial work. If a peer was cut off after its host requested a resumed turn, a candidate that passes the transport check can still go to review. Check the job and candidate before assuming there was a replacement. A reviewer or organizer cut off at that point is replaced even if its output was complete. |
| `resumption_limit` | The last allowed turn ended without a decision the host accepted. Retained producer work goes to a peer. For other roles, the output goes on if it passes the transport check at collection. Otherwise, another session is needed. |
| `kill-session` | User-directed cancellation can override an ending already written. Retained producer work goes to a peer. If the host recorded cancellation as an interruption, a peer, reviewer or organizer needs a replacement. Verify collection and any retry. |

If a peer, reviewer or organizer ended with `resume_unavailable`, look for `resumption_identity_error` in `end_check`. If the resumed client reported a different, invalid or conflicting conversation ID, the runner assigns a replacement to check the partial work. Otherwise, the existing output can proceed if it passes the transport check.

### When an interrupted producer can go directly to a peer

A producer may finish its work on one turn and get cut off while reconsidering that decision on the next. If the files indicate that the producer hasn’t changed its output since then, the runner can send the work to a peer without a valid end decision. This exception requires both an ordinary request to reconsider and `interrupted` as the value of `end_check.authorization.basis`.

The host can also record a cancellation as `interrupted`, so first look for `CANCEL` in the session folder. If it’s there, follow the `kill-session` row above. The runner queues a peer for the retained work without comparing outcomes.

Otherwise, check `end_check.request`. A `context` field means the host recorded a warning that the conversation was filling up. That rules out the exception even if the warning never reached the producer. Reaching the limit itself can end the session with `context_limit`. In every case, follow the job to confirm the next stage.

The host records the number of the next turn in `round`. To see how the [preceding turn](#trace-the-turns-of-a-session) ended, open its `turn-termination.json`. If `round` is 1, you’ll find the file for turn 0 directly in the session folder. For later rounds, subtract one from `round` and use that number in `turns/<number>/turn-termination.json`, adding leading zeros to make four digits.

Check all of the following before attributing a transfer to this exception.

1. The preceding turn’s `result.exit_code` is zero.
2. The modification time of `output/outcome.json` is at or after `result.invocation_started_at`. The outcome omits `disposition`.
3. The outcome differs from every earlier one. Check the folders in `task.continues` in the interrupted session’s `input.json`. Compare each available `output/outcome.json` with the interrupted producer’s file. The runner compares the parsed JSON, so a new timestamp or different spacing won’t distinguish a copy.
4. The report named in the outcome exists under `output/`. If the outcome omits `report`, look for `output/report.md`.
5. Neither `output/` nor anything inside it has a modification time later than `end-request.json`.

A matching earlier outcome sends the task to a new session in the same role. The timestamp check can miss changes confined to `work/` or copies that preserved old timestamps.

### Trace the turns of a session

The files for the first turn (turn 0) are directly in `sessions/<id>/`. Open `pack.md` and `input.json` there to see what the researcher received at launch.

Each resumed turn has its own folder under `turns/`, starting with `turns/0001/` for turn 1. Look for `prompt.txt`, `guidance/`, `turn-termination.json`, `submitted-end-decision.json` and `decision-check.json` where present.

The host issues a warning near 840,000 tokens on Claude and 780,000 on Codex. The warning can arrive during the first turn and recur with the same request ID. If Claude reaches its response limit, the same conversation may continue on another turn. For Codex, `context-limit.json` may explain why a turn stopped before compaction even if the command-line output gives no reason.

For a successor, follow `task.continues` in `input.json` back to the last available `output/report.md` for producers or `work/report.md` for other roles. An interrupted session may have done more work after writing its report or never written one. Check the files and conversation.

For a replacement, `task.previous_partial_sessions` lists earlier attempts at that stage. A message addressed to one session doesn’t automatically reach its successor. Check [Contributions](contributions.md) if a condition still needs to reach the new session.

### Recover the underlying evidence

After collection, read `conversation.md` and check the limits on what was captured in `retention.json`. The readable conversation may refer to files and lines without reproducing the text. Keep the original outputs.

For Claude, look for subagent reports in a turn’s `cli.stdout.jsonl` and transcripts under `transcript-<id>/subagents/`. Codex can retain a report without a separate subagent transcript. For external examinations and sub-reviews, look under `work/`, including `work/examinations/`, for the briefing, report and invocation records.

Once processing finishes, the archiver may replace `work/` with `work.tar.xz`, raw streams and transcripts with `raw.tar.xz`, and Claude subagent conversations with `subagents.tar.xz`. It checks each archive separately. If originals remain, check `runner/archive.log` for unreadable files, links and verification failures.

When a file of 16 KiB or more in `work/` repeats, within a session or across sessions, the archiver keeps one copy under `runner/archive-store/`. If `work.tar.xz` contains `shared-files.json`, that list identifies the files the session needs from the store. The archive alone can’t supply them, so include the store whenever you back up the sessions.

To recover working files, run `python "$skill/runtime/canon_tool.py" restore $instance <session-ID> <path> --to <destination>` with a new folder outside the instance. You can name several files or folders, or omit the path to restore everything. Without `--to`, the command only lists the files. The [tools guide](../reference/tools.md#restoring-archived-work) explains the result.

Extract the other archives into your own directory outside the session. The archiver can remove a copy extracted in place. Retained session evidence belongs to the user.

## Restart the runner

Restarting the runner can release pending work immediately. Check the user’s authorization and which controls they want in force. To keep dispatch paused during recovery, use `stop` before starting the runner.

1. Check `runner_alive`. If it’s false, distinguish completion from failure. Read the latest launch logs and compare `state.last_error.at` with `at` in `runner/process.json`. A detached start writes errors to `runner/start-<token>.stderr.log`. Check stderr even if the runner couldn’t save an error in the state.

   An old error alone needn’t indicate a crash. The runner can keep working after refusing a request, losing contact with a broker or failing to save an event cache or index report.
2. Fix persistent problems first, including invalid settings, paths, permissions or lack of disk space. A live runner that logged `Runner memory reserve released` can suspend all passes until at least 512 MiB is available. Relieve memory pressure and check again.
3. If you’re deliberately replacing a live runner, verify its current identity in `runner/process.json`. End only that process by PID and confirm that it exited. Leave the session hosts and broker running.
4. Run `python $runner start $instance` on the same instance. The runner reads the research before reporting that it’s ready. If the shell times out, check status and logs before repeating the command.
5. Verify the new PID, launch logs and `status`. Check existing sessions, any interrupted publication and its follow-ups. The runner follows surviving processes, collects work from sessions that ended and recovers the saved publication. Stop and drain settings persist. No supervisor automatically restarts a runner that has exited.

### Update an installation

Coordinate updates with everyone using the installation. An installation update leaves previously indexed declarations untouched. If an older index grouped a private helper with a definition or theorem solely because their names shared a prefix, check the caller’s actual premises in Lean before relying on its recorded settlement. Rebuilding the same sources in a separate copy can reveal differences. Preserve the original research and verdicts while you investigate. Even within a single session, different parts of an update can take effect at different times.

* A live runner, host or broker keeps the code it has already loaded. Each separate command a session calls loads its installed script afresh.
* New sessions receive updated guides. Existing sessions keep their launch pack, but the host rereads the guidance before each resumed turn. Which files it reads depends on the code the host loaded when it started. A host started from this version inserts `resume/<role>.md`, followed for a producer or peer by `resume/research.md`, into `resume/common.md`. Missing or invalid guidance can end the host. Inspect `host.log`, correct the installation and verify the next resumption.

Avoid mixing incompatible versions. Update between paper and package runs where possible. Those processes may read new instructions while running old code. If an update can’t wait, preserve the work and use the appropriate [paper](paper.md) or [package](package.md) continuation procedure afterward.

After a Codex update, check the next launch, `codex-window.json`, message pickup and `context_read` in the first completed turn’s termination record.

#### Replace broker code with Lean unchanged

Check that the update is compatible with every affected instance. Coordinate any interruption of a shared service with all its members. Install the updated code before ending any process. Restart the runner first if needed.

* **Private broker.** Confirm that `runner_alive` is true. Wait for the broker to answer a status request with `lean.state_request_answered` set to true. If it doesn’t answer, investigate startup or service trouble before relying on empty `lean.queued` and `lean.running` lists. Check `lean.builds` too. A build may still have modules to schedule, and recently completed builds can remain in the list.

  Once no builds or compilations are active, verify the broker’s process ID and creation time. End only that process. A separate host manages each compile, so a compile that began after your last check can survive the restart. While the run remains unfinished, the runner normally tries to replace a missing broker within seconds. Check for a new process record and the expected Lean version.
* **Shared service.** [Check every member before restarting the pool](../reference/lean-broker.md#check-the-pool-before-replacing-its-broker). Never stop the shared service to update just one instance.

If a compile spanned the restart, follow its original ID and allow for gaps in the measurements.

If replacement stalls, check the runner, `runner/lean/broker.log` and any shared service log. Check `lean.config_error` and `lean.version_error`. A missing version during startup may simply mean Lake hasn’t finished responding. A version error leaves the cache identity unreliable. Correct it and replace the broker again. A client can time out waiting for service even if submitted work survives.

### When compilation waits for memory on Windows

Check the [broker’s reservations and resource budgets](../reference/lean-broker.md#compare-the-queue-with-both-budgets), including other instances in a shared pool. A null `waiting_for` on a queued job doesn’t establish why it’s waiting. A reservation can be missing or out of date.

Even with free physical memory, Windows may be close to its commit limit. [Compare the remaining capacity with the broker’s requirements](../reference/lean-broker.md#check-available-memory-on-the-machine) before discussing a page file change with the user. Leave that decision and any change to the user.

## Prepare for cleanup or a change of Lean

Record whether the user wants the run active, paused or draining after maintenance. Issue `stop`. A drain still allows launches and further turns on existing tasks. If the runner exited unexpectedly before it could update the session or publication records, restore enough disk space for writes. Then use `start` with the stop in force so the runner can collect outstanding work.

Preview the cleanup to check whether the instance is ready for maintenance.

```powershell
python $runner cleanup $instance --dry-run
```

You can preview at any time. If `conditions` lists obstacles, resolve them and repeat the preview. Proceed only when the list is empty.

The preview describes one moment. Even when dispatch is stopped, the runner can collect a request to publish questions or descriptions. Check for uncollected requests and coordinate with anyone submitting work.

Wait for current turns, queued and active publications, builds and compilations to finish. A host can remain if `end-check.json` shows `waiting_dispatch` and the recorded CLI process has ended.

The preview can miss a compilation the broker hasn’t registered yet. Trace recent submissions by ID and investigate any request still marked `submitted`. If the broker is running, confirm `lean.state_request_answered: true` before relying on the lists of builds and jobs. Check that none are active.

Keep dispatch stopped throughout maintenance. When the work and checks are complete, restore the controls the user requested. Use `resume` for normal operation, issue `drain` to continue winding down or leave the stop in place. If the runner has exited, use `start` when work should continue.

### Reclaim disk space

Inspect `removable`, `kept` and `cache_skipped` while the volume still has working space. First save any build results and logs you need outside the instance. Cleanup can remove completed work submitted under `--session operator` even if you haven’t read it yet.

Cleanup can remove completed build and job folders and obsolete cache entries. It retains calibration evidence and material needed by unfinished sessions. If it can’t confirm the current module keys, it can skip the cache.

Once the callers finish, cleanup can remove working files from completed searches and tests. The ledger and the answers under `runner/search/<search>/answers/` remain, but repeating a search or test can incur new model use. Preserve the canon, history, control files, session records and `runner/archive-store/`.

For an authorized cleanup, run `python $runner cleanup $instance`. The command can take several minutes. It suspends the broker service for this instance during removal, tries to restore it if it was active and asks Git to pack the repository.

Check `removed`, `left`, `cache_skipped`, the broker result and actual free space. A later cleanup can retry files held open by another process.

### Changing Lean

Before changing a shared library or toolchain, apply the maintenance checks to **every affected instance**, including those with separate brokers. Update each instance’s `lean` settings, including a fresh `cache_epoch`. Run `python $runner restart-broker $instance` for each one.

Wait for `lean.state_request_answered: true` in the runner’s `status` report. Verify that `lean.environment_key` and `lean.version` match the new environment. A shared broker can keep its PID while reconnecting one member.

In the `restart-broker` response, `held_sessions` lists the IDs of sessions paused between turns. These sessions can stay open during the restart. Use each ID to look in `sessions/<id>/` for saved candidate checks that may predate the change. [Check which environment each build used](#what-a-compatibility-build-leaves-unchecked) before relying on it.

Before restoring dispatch, build the canon through the broker to check compatibility. Set `$targets` to an array of paths relative to `canon/lean/` that covers every module in the library. On Windows, split long lists of targets into successive builds.

For targets without matching measurements in the new environment, the client uses `lean.calibration_expect_mb`. The option `--expect-mb <MiB>` sets the build’s [estimate for one compile](../reference/lean.md#how-much-memory-the-broker-reserves).

```powershell
python "$skill/runtime/lean_broker.py" build $instance "$instance/canon/lean" $targets --session operator --no-wait
```

Save the returned `build` value as `$buildId`. Collect each build with `python "$skill/runtime/lean_broker.py" wait $instance $buildId`. If the wait is interrupted, use the same ID again.

In the final `lean-broker:` summary on stderr, check that `status` is `finished` and `exit_code` is zero. Account for every module. Each must appear in `cached` or in `modules` with status `finished` and exit code zero. A build that failed before a compiler ran can still show exit code zero in the summary.

On failure, report the error and restore the working environment and cache identity before resuming.

### What a compatibility build leaves unchecked

A successful compatibility build covers the canon. A fresh `cache_epoch` prevents reuse of modules cached under the old key. A peer or organizer repeating `prepare` or a reviewer repeating `verify` can still get a saved candidate build if the candidate files and structural revision haven’t changed.

Check `revision` in `canon/index.json`. It starts at zero and takes the publication’s sequence number when the runner rebuilds the library. Even a proof replacement with identical Lean text triggers a build. Updating only a question account advances the publication count shown by `canon_tool.py index` but leaves the structural revision unchanged.

To check which environment a candidate build used, follow the evidence for that check.

1. For a paused session, find `build` in `work/prepare/state.json` or `work/verify/state.json`. For a published change, look in `knowledge/changes/<change-ID>/verify.json` if present. A candidate with no Lean work may have no build.
2. Set `$buildId` to that ID. Run `python "$skill/runtime/lean_broker.py" result $instance $buildId` and follow any `duplicate_of` reference to the original build.
3. Once the runner reports `lean.state_request_answered: true`, compare the original build’s `environment_key` and `version` with `lean.environment_key` and `lean.version` in `status`. The key reflects `command`, `cwd`, `env` and `cache_epoch`. When the broker registers a build, it records the version it read at startup. That version can change independently of the key.

Treat missing, null or empty values as unknown. Check any independent evidence saved at the time. If the records disagree or evidence is missing, including after cleanup, don’t count the earlier build as a fresh check. Even matching keys and versions can miss changes to library files in place. Report which checks ran in the new environment and what remains unverified.

A compatibility build leaves the structural index unchanged. Lean can interpret the same source differently in a new environment. The next extraction of an affected module during preparation, verification or publication may reveal [a different statement hash](../reference/lean.md#when-the-same-text-gets-a-different-statement-hash). If the candidate itself can’t explain the difference, investigate the environment change and tell the user.
