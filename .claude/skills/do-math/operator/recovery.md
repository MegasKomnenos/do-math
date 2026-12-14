# Investigating a wait or recovering a run

Begin with [Operations](../reference/operations.md). Record the instance, the current control flags and the affected job, session or publication. Take another reading after the event that should let it proceed. An idle slot, a long-running process or a failed CLI alone tells you little about the mathematics.

If the runner is dead, check the [restart procedure](#restart-the-runner) before changing anything. A session host can outlive it. Keep the saved state, locks, candidates and canon intact.

## Why no new session has started

Check `stopped`, `draining` and `intake.held` first. A stop holds even resumed turns. A drain allows new sessions to continue existing tasks. An intake holds even those continuations for all three producer roles (attempts, explorers and formalizers). Neither a drain nor an intake prevents a running session from taking another turn. Look in `state.jobs` for the particular task.

| Observation | What to check next |
|---|---|
| `research_paused` names the main pool (`null`) or a subinstance | Pending peers or reviews pause fresh attempts and explorations in that pool. Take the job IDs from the pool’s `waiting` list in `research_paused`. Find each job in `state.jobs` and check for retry delays and model blocks. A running reviewer waiting for reports already has its slot. |
| `deferred_peers` lists the peer for a whole task | The peer’s `awaits` list in `deferred_peers` gives the pipeline IDs of unfinished submissions, repairs and reconciliations. Follow each ID in `state.pipelines`. The waiting peer holds no slot, even though it counts toward the pool's pause. When each pipeline finishes, check its `record` for the published change ID. A null value means that pipeline published nothing. |
| A job is `pending` with a future `not_before` | A retry delay can reserve capacity against lower-priority work. Jobs waiting for a model, another comprehensive review or another organizer reserve none. Comprehensive reviews run one at a time, as do organizers. |
| A session is `publishing` | It still counts against capacity. Check the current publication and the broker queue. |
| No new formalizer | Check statements along proof routes for the root and for any settled refutation. A statement needs formalization if settled only informally. It becomes ready when all premises of one settling proof have formal proofs. One formalizer works on it at a time. |
| No new organizer | Count published changes still awaiting organization. By default three trigger a pass. Comprehensive reviews and organizer outputs do not count. The user can request a pass with `organize` even without a batch. |

The runner offers slots to continuations first. Within each priority group, organizers precede reviews, then peers, formalizers, eligible explorations and attempts. Current sessions keep running. Fresh attempts and explorations share `launch_interval` across pools. An attempt requires work remaining on its frontier. Formal settlement of the root ends fresh attempts and explorations everywhere.

### Attempts and explorations that found no work

An attempt or exploration can end as `no_research` only if every session on the task went no further than assessing what was available. Once anyone tests an idea, even unsuccessfully, the researcher should preserve that work for a peer.

A task can already be committed to work before any investigation begins. Check `declaration.json` in the producer's session folder. Either of the following entries rules out `no_research` and carries over to each successor.

* An attempt posts a work description on the board as soon as it chooses a direction. That creates a `work` entry and commits the attempt to reporting its work. Other attempts remain free to pursue the same objective.
* An explorer gets a `question` entry when it takes a question or the runner assigns one. The runner can assign `q0` or a subinstance's goal question before the first turn.

For a successor, also check every folder listed under `task.continues` in `input.json`. A single earlier `output/report.md` rules out `no_research`, even if the most recent session left no report. The runner checks these files but cannot tell whether someone investigated an idea without recording it. If a session was cut off, [trace the interrupted work](#find-out-where-interrupted-work-went) before drawing conclusions from a missing report.

The producer requests this ending in `output/outcome.json`. To confirm that the runner closed the pipeline without a peer or review, look in `state.pipelines` for `stage` set to `done` and `disposition` set to `no_research`.

Only an attempt in the main pool can include a separate availability report in that outcome. If the runner accepts its judgment that every worthwhile route would duplicate work under way, it pauses fresh attempts in that pool. Check `attempt_dispatch` for the current wait. An invalid or stale report cannot impose a pause.

The runner can launch one attempt at a time to reassess the available work. This can happen when a statement joins or returns to the work remaining on the frontier, when work tracked in the report ends or changes objective, or when you issue `reconsider-attempts`. Compare `work.objective` on the same pipeline's board entry across status readings. Elapsed time or a change in `work.investigation` alone cannot clear the wait. If an attempt in the main pool was already running without a board description, its first description can clear the wait directly.

If a subinstance attempt ends as `no_research`, check `revision` in the `input.json` of the session that reported it. Another attempt on that goal can become due once a publication advances the revision past that value. A publication during that session counts.

Use `questions` in `status` to see which questions are free, occupied or still being chosen. An exploration can finish with its question still open. It normally holds one question through publication or exclusion. For a narrower question, the peer updates the written account of what the research has learned about that question. A conflict over that text can keep the question occupied through reconciliation. Merged questions can retain both existing holders. `q0` takes precedence when free. Its next exploration can build on a published change description before the organizer incorporates it into the whole account.

While choosing, an explorer can request a temporary lease on a particular question. The lease gives it a turn to take the question. As long as a live session holds that lease or is waiting in line for it, the question is unavailable for a fresh launch. An explorer can release an unused lease. Taking the question ends the lease and records the choice in `declaration.json`.

In the main pool, fresh attempts request an exploration at the configured frequency. Repeated requests leave a single flag set, `questions.explore_requested`. Spare main capacity can also go to exploration when attempts have no work or are suppressed. The runner launches another explorer in this pool only when free questions outnumber explorers still choosing. In a subinstance, the runner can launch an explorer when the goal question is free and either the configured number of attempts has been reached or no attempt is due.

For the most recent main exploration collected as `no_research`, `state.questions_left.session` identifies the session that reported it. The runner remembers what was available when the exploration began, even across handovers. It waits to create another exploration in the main pool while both of these conditions hold.

* The current revision still matches `state.questions_left.sequence`, the revision when the exploration began. Check it with `python "$skill/runtime/canon_tool.py" index $instance`.
* The set in `questions.free` matches `state.questions_left.free`, the questions that were free both when the exploration began and when the runner collected the outcome.

A failed launch can leave a recorded holder on the board. When retrying, the runner excludes all pending explorations that would start fresh from the counts of holders and explorers still choosing. A question held only by those jobs can therefore be available for the retry. Tasks waiting for a successor still count.

## Refusals, failed outputs and damaged candidates

Compare the job's `last_error` and `not_before` with the session's `refusal`, `launch_error` and `end_check`. Read `blocks` for the affected provider or model, reason, source and deadline. A provider-wide limit affects all its models. A model limit leaves the others available. When no reset time is known, waits normally double from `retry_seconds` to `retry_max_seconds`. Capacity and credit refusals also use backoff.

Fresh sessions can use the next available configured model. A resumed conversation waits for its own model. An examiner can fall back as described in [Starting a run](start.md), but both official sub-reviews remain required. A failed launch or producer CLI that left nothing can delay a model. A job failure such as invalid output ordinarily delays that job alone. A later success launched after the block deadline can clear the old backoff history.

After confirming the account has usage again, use `python $runner unblock $instance --provider claude` or substitute `codex`. The runner trusts this report. Follow the request and check `blocks`. It clears usage limits and model credit blocks for that provider. Capacity and retry blocks, job delays and dispatch controls can still prevent a launch. Another refusal can reinstate a block. An existing `services/claude-rotate` watcher can make this request for eligible Claude runners after an account change. Check its log for skipped runners. Paper and package processes keep their own waits.

A session-specific `model_refusal` sets no provider or model block. The job can retry after a delay, preferring an available listed model that has not refused that job. If all available choices have refused it, the runner favors the least recently refused. Inspect retained decisions and work before concluding that the stage failed.

### When publication is waiting or fails

Follow `state.publish_queue` and `state.publication`. Publications proceed one at a time through the applicable stages of applying a change, building, checking and committing. A text-only change may need no build. A running or queued publication can finish during a stop. If it waits at a build, check `lean` and [the broker guide](../reference/lean-broker.md). A system interruption of a build can lead to two more attempts before replacement.

* If frozen candidate files changed, the runner can recover matching bytes from the peer's output for fresh review. Otherwise a replacement peer prepares a new candidate. The old assessment cannot authorize that replacement.
* If the canon changed, the runner can publish the portion that stands independently. Look for `withheld` in `applied.json` or on the integrated review session for a wholly deferred candidate. Module or name collisions can defer everything. Follow the submission for reconciliation to its own review. Its copies reflect the conflict at preparation time. Check the current canon as well.
* If a candidate fails to build or fails a publication check, inspect the replacement peer job's `task.previous_error` and the earlier review. A conflicting organizer change returns to an organizer. A failed publication alone gives no verdict on the argument.

Reconciliation alone consumes no mathematical repair round. If the review also commissioned repairs, one peer receives both. A further repair after the ordinary round needs the reviewer's explicit `repair_exception` for a serious remaining defect. Recovery of a failed session creates no extra allowance.

## Find out where interrupted work went

Follow the job and pipeline across session IDs. A session host can resume the same CLI conversation many times in one slot. In `state.sessions` read `end_check.status`, `resumptions`, `maximum` and `authorization`, including the source, basis and explanation. Compare the live session's `end-check.json`. `waiting_dispatch` means the host is waiting behind a stop or about to check dispatch. `waiting_provider` means it is waiting on availability.

Producers and peers normally reconsider their ending after a turn. Read their explanation and report for what `task_completed` or `no_way_forward` means mathematically. A reviewer or organizer normally finishes when its output passes the transport check, which verifies the structure and references needed for the next stage. If `output_checked` mentions a changed candidate, the runner has to recover the candidate. The check never certifies the mathematics.

| What ended the conversation | Where to look |
|---|---|
| `handed_over` or `context_limit` | The job returns to `pending` with the folder in `task.continues`, normally without a failure delay. A fresh session in that role gets a new pack. The work and any held question stay with the task. |
| `interrupted` or `resume_unavailable` for a producer with material | Normally the task continues in a new session after failure handling. Check the exception below for a producer already finished. A producer with nothing to pass on can be retried from the start. |
| Interrupted peer, reviewer or organizer | Look for a replacement with access to partial work. A peer cut off after its host requested a resumed turn can still send a candidate that passes the transport check to review. Check the job and candidate before assuming replacement. |
| `resumption_limit` | The host ended the session at the configured count. Retained producer work goes to a peer. Peer, review and organizer output still faces the transport check. Failed output needs another session. |
| `kill-session` | User-directed cancellation can override an ending already written. Retained producer work goes to a peer. A cancelled peer, reviewer or organizer needs a replacement. Verify collection and any retry. |

After collection, check `retention.cli_activity` and `retention.native_activity` in the producer's session record. Either kind of activity or anything left inside `output/` or `work/` counts as retained material. A declaration alone does not. Read the files and conversation to see what mathematics survived.

A valid decision written before a refusal can still count. Even without one, a producer cut off while reconsidering a successful turn can pass directly to a peer if the previous turn left its own normal `output/outcome.json` with a report available under `output/`. The outcome must omit `disposition`. The runner excludes an outcome that matches a predecessor’s or predates the start of that turn.

Compare the modification times of `output/` and everything inside it with that of `end-request.json`. Any later time rules out this exception. The check can miss changes confined to `work/` or copies that preserved old timestamps.

This exception applies only to `interrupted` during an ordinary request. If `end_check.request` contains `context`, the host recorded a warning that the conversation was filling up. That warning rules out the exception even if the session never saw it. Reaching the limit itself can end the session as `context_limit`. Check the job's actual next stage.

Look under `sessions/<id>/`. Use `pack.md` and `input.json` for the launch snapshot. For resumed turns inspect `turns/0001/` and subsequent folders, including `prompt.txt`, `guidance/`, `turn-termination.json`, `submitted-end-decision.json` and `decision-check.json` where present. The first turn's files are in the session directory. The host warns near 840,000 tokens on Claude and 780,000 on Codex. A warning can arrive on the first turn and be repeated with the same request ID. A response hitting Claude's output cap can cause another turn in the same conversation. `context-limit.json` can explain an otherwise silent stop before Codex compaction.

For a successor, follow `continues` back to the last available `output/report.md` for producers or `work/report.md` for other roles. An interrupted session may have written more since its report or never written one. Check the files and conversation. A replacement's `previous_partial_sessions` give earlier attempts at that stage. A message addressed to one session does not automatically follow it. Check [Contributions](contributions.md) if a condition still needs to reach a successor.

### Recover the underlying evidence

After collection read `conversation.md` and the capture limits in `retention.json`. The readable conversation can refer to files and lines instead of repeating their contents. Keep the original outputs. For Claude, subagent reports can appear in a turn's `cli.stdout.jsonl` and their transcripts under `transcript-<id>/subagents/`. Codex capture can retain a report without a separate subagent transcript. External examinations and sub-reviews keep briefing, report and invocation records under `work/`, including `work/examinations/`.

When processing finishes, the archiver can replace work, raw streams and transcripts, and Claude subagent conversations with `work.tar.xz`, `raw.tar.xz` and `subagents.tar.xz` respectively. Extract into your own directory outside the session. A copy restored in place can be removed again. Check `runner/archive.log` if originals remain after an unreadable file, link or verification failure. Each archive is checked separately. Retained session evidence belongs to the user.

## Restart the runner

1. Check `runner_alive`. If false, distinguish a completed run from a crash. Read the latest launch logs and compare `state.last_error.at` with `at` in `runner/process.json`. A detached start uses `runner/start-<token>.stderr.log`. Check stderr even if no error could be saved. A request refusal, missing broker or failed write of a derived event cache or index report can leave an error while the runner continues.
2. Correct persistent faults first, including invalid settings, paths, permissions or lack of disk space. A live runner that logged `Runner memory reserve released` can suspend all passes until at least 512 MiB is available. Relieve memory pressure and check again.
3. Use `python $runner start $instance` on the same instance. It reads the research before confirming readiness. If your shell times out, check status and logs before repeating. To replace a live runner deliberately, first verify the current identity in `runner/process.json`, end only that process by PID and confirm exit. Leave session hosts and broker alone.
4. Verify the new PID, launch logs and `status`. Check existing sessions, any interrupted publication and its follow-ups. The runner follows surviving processes, collects ended work and recovers the saved publication. Stop and drain persist. No supervisor automatically brings back a dead runner.

### Update an installation

A live runner, host or broker retains loaded code. New sessions receive updated guides. Existing sessions keep their launch pack, but each command loads its installed script anew. Before each resumed turn the host also rereads `resume/<role>.md` and its frame, `resume/output.md` for review and organization or `resume/common.md` otherwise. Missing or invalid guidance can end the host. Inspect `host.log`, correct the installation and verify the next resumption.

Coordinate changes across users of that installation. Avoid mixing incompatible versions. Update between paper and package runs where possible. Those processes can read new instructions with old code. If an update cannot wait, preserve the work and use the appropriate [paper](paper.md) or [package](package.md) continuation procedure afterward. After a Codex update, check the next launch, `codex-window.json`, message pickup and `context_read` in the first completed turn's termination record.

For a broker code update with **unchanged Lean**, install the updated code before ending any process. Restart the runner first if needed. For a private broker, check `runner_alive` and wait for empty `lean.queued` and `lean.running`. Verify the live broker receipt and end only its PID. The runner normally tries to replace a missing broker within seconds. Verify a new receipt after installation and the same expected Lean version. For a shared service, check all members for idle queues and compiles and follow [the shared broker procedure](../reference/lean-broker.md) for `shared stop` and `shared start`. Never terminate a shared PID to update one instance.

If replacement stalls, check the runner, `runner/lean/broker.log` and any shared service log. Check `lean.config_error` and `lean.version_error`. A missing version during startup may simply mean Lake is still responding. A version error leaves the cache identity unreliable. Correct it and replace the broker again. A client can time out waiting for service even though submitted work survives.

### When compiles wait for memory on Windows

Check the broker's reservations, thread and memory budgets and all shared members before blaming system memory. A queued compile with `waiting_for` null gives no definitive diagnosis. A reservation can be missing or old. Compare the Windows Task Manager memory view's **Committed** figures with the remaining headroom and `min_free_memory_mb`. Windows can be short of commit even with free physical memory. If commit pressure is the constraint, explain that increasing the page file can raise the limit. The user chooses whether and by how much. Do not change it yourself or promise a particular speedup.

## Prepare for cleanup or a change of Lean

Record whether the user wants the run active, paused or draining afterward. Issue `stop`. A drain alone is insufficient. If a dead runner left stale session or publication records, restore enough disk space for writes and use `start` under the stop to collect them.

```powershell
python $runner cleanup $instance --dry-run
```

The preview can run at any time. Before either operation wait until `conditions` is empty. Running turns, queued and active publications and outstanding compiles must finish. Hosts held behind the stop for another turn can stay. Keep dispatch stopped throughout. Restore the previous intention afterward with `resume` for normal operation, `drain` to continue draining, or leave the stop in place.

### Reclaim disk space

Inspect `removable`, `kept` and `cache_skipped` while the volume still has working space. Run `python $runner cleanup $instance` for the authorized cleanup. Allow minutes. It suspends this instance's broker service during removal, attempts to restore it if active and asks Git to pack the repository. Check `removed`, `left`, `cache_skipped`, the broker result and actual free space. A later cleanup can retry files held open by another process.

Eligible completed build and job folders and obsolete cache entries can go. Calibration evidence and material needed by unfinished sessions stay. The cache can be skipped if current module keys cannot be confirmed. Completed searches and tests can lose working files once their callers finish. Search answers under `runner/search/<search>/answers/` and the ledger stay. Repeating a search or test after cleanup can incur new model use. Preserve the canon, history, control files and session records.

### Changing Lean

Before changing a shared library or toolchain, apply the maintenance checks to **every affected instance**, including ones with separate brokers. Update each instance's `lean` settings, including a fresh `cache_epoch`. Run `python $runner restart-broker $instance` for each. Check `held_sessions`, service for the instance, `lean.environment_key` and the expected `lean.version`. A shared broker can keep its PID while reconnecting one member.

Before restoring dispatch, check compatibility by building the canon through the broker. Set `$targets` to an array of paths relative to `canon/lean/` covering all the library modules. Set `$estimate` to the probable peak private memory in MiB for the largest individual compile, as described in [Lean](../reference/lean.md). Split long target lists into successive builds on Windows.

```powershell
python "$skill/runtime/lean_broker.py" build $instance "$instance/canon/lean" $targets --expect-mb $estimate --session operator
```

For every build require `finished` and zero compiler exit codes. If the wait times out, retrieve the result with `python "$skill/runtime/lean_broker.py" wait $instance $buildId` using the reported build ID. On failure, report the error and restore the working environment and cache identity before resuming. A successful build does not regenerate the structural index. Unchanged source can elaborate differently. Later preparation, verification or publication can detect a changed statement when extracting an affected module. If the candidate itself cannot explain the difference, investigate the environment change and tell the user.
