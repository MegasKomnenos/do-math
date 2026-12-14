# Retaining your work

Keep the results of your investigation together with the evidence behind them. Another researcher should be able to pick up your work, understand what you’ve learned and decide where to go next.

**As a producer**, keep your report in `output/report.md` once research begins. Other researchers can find it through canon search while you work. A successor starts with the latest report available and the files you leave. When you finish, a peer studies the whole investigation and develops the contribution for publication.

You can also submit a finished part while you keep working. If the runner accepts the submission, a separate peer develops that part from the copy you send. The peer for the whole task checks what came of those submissions and takes up what remains.

**As a peer**, keep your own report in `work/report.md` and the candidate in `output/`. To trace a producer’s request, see [Following a submission](#following-a-submission). For your own work, see [how to answer the runner](#continuing-an-attempt-exploration-formalization-or-peer-session) and [how to hand over](#handing-a-task-over-to-a-new-session).

## The report

If you’re still deciding whether to start an attempt or which question to explore, keep your notes under `work/`. Leaving `output/report.md` rules out [ending before research starts](#ending-before-research-starts) for your successor.

Once you take on work as a producer, keep `output/report.md` current for the whole task. State your results and their limits in the report itself. A researcher searching unpublished work can find your report but won’t see your notebook, scratch files or conversation. Once your pipeline ends, new searches of work in progress no longer include the report.

If `task.continues` lists earlier sessions, follow [Taking a task over](taking-over.md) before beginning your own research. Preserve the inherited report before revising it. Put the full argument and the passages needed to continue in your own numbered file under `output/notebook/`. Leave earlier entries intact. Keep the report concise and point to the details in the notebook.

### What to include

Use these sections to explain where the investigation stands. Give each argument in full, either here or in supporting files. When the details are elsewhere, point to the exact passages from the report.

| Section | What the next reader needs |
|---|---|
| Current work | For an attempt, explain the difficulty you took on and how it bears on the root. For an exploration, identify the question or topic and what drew your interest. For a formalization, give the assigned statement. Include the relevant Lean names and explain how far you got. |
| Lean definitions and statements | Explain what each declaration means and how it represents the mathematics. Identify its file, imports, working copy, canon revision and latest build status. |
| Mathematics | Explain how the argument works, including the intermediate steps. Name each premise where you use it and explain what it supplies. Show how computations and sources enter the argument. |
| Results and evidence | Distinguish what you proved under stated assumptions from what you observed or suspect. Explain each insight, what led you to it, what it leaves unexplained and what you couldn’t check. |
| Approaches and where they stopped | For each approach, give the idea, what it achieved and why you stopped there. Identify any earlier approach you repeated or took further. |
| Remaining work and artifacts | Identify what remains to be proved or checked. If you see a promising next step, explain why. Include leads you didn’t pursue and how someone could assess them. Give the locations of supporting files, search answers and any submitted parts. |
| Where the index did not lead | If a description failed to lead you to an element you later found another way, give the folder or module, the element and what you were looking for in the terms you used at the time. Otherwise omit this section. |

A reader deciding whether to return to an approach needs to know what you actually ruled out. For a counterexample, show that it satisfies the assumptions and violates the conclusion. If you needed the claim only in certain cases, explain whether the counterexample falls within that range. If you simply couldn’t derive the conclusion, show how far you got and where someone could continue. If the argument recovered a known result, identify the result and explain what, if anything, the argument adds.

### Keep the evidence with the work

Use `work/` for scratch work and `output/` for results you pass on. Identify the files behind your conclusions, including corrections and abandoned arguments that explain what changed. For earlier working files, give the original session folder. Copy what you still need, since the runner can archive a finished session’s `work/`.

**Computations.** Before running or delegating a mathematical computation, follow “Weighing a computation before you run it” in [Tools](tools.md). Preserve the cost estimate and comparison of alternatives even if you decide against the run.

If you run the computation, keep the code, inputs, commands, outputs and exit status. Explain the range you covered, the arithmetic you used, what follows and what remains unchecked. If a wait ended without a result, the check is still open.

**Sources.** Explain how you used each source. A paper that motivated the work or posed the problem may supply no premise for your proof. Give the precise location, what you read and what you could verify. For a result you rely on, show how the definitions and assumptions match and how the result applies. Point to the search log described in [Literature](literature.md).

### Working Lean files

As you work, define new objects in Lean and give precise Lean statements for the claims worth keeping. Explain tentative ideas in words while you’re still working out what you can state precisely. Keep the working copy under `work/` and build through the broker as [Lean](lean.md) describes. Save the exact sources with the compiler output and axiom checks.

For each file, give the last build or job ID, result and memory estimate. Include the measured peak and duration where available and explain significant differences from the estimate. Mark partial files and untested edits, giving the exact error or missing step.

When you pass the sources to your peer, use the layout that fits the change.

* **New module.** Copy the file into `output/lean/` at its module path. For example, `Tri.Bounds` goes in `output/lean/Tri/Bounds.lean`. A separate proof under a new name goes in a new module too.
* **Replacement.** Change only the proof in your copy and add any necessary imports. Put the whole declaration in a file of its own under `output/replace/`. Include its doc comment and attributes. Write its name as it appears in the surrounding namespace and leave out the surrounding module. Give the full declaration name, file and additional imports in the report.

Your peer decides how to present the results in the canon, writes the records and runs `commands.prepare` on the whole candidate.

## Submitting a part of your work while the task goes on

Consider a separate submission when others could use a result before you finish the investigation. Choose a part that a peer can assess and develop independently. You can even submit an unfinished argument if you’ve finished investigating it and can explain exactly how far it got. Keep material you’re still revising with you.

If you’ve taken over a task, finish the handover checks and trace any earlier submissions first. A correction in another session’s files can change what’s ready to send.

### Prepare a copy the peer can use on its own

Make a folder under `work/` with a nonempty `report.md` at the top. Include the relevant Lean files under `lean/` or `replace/` as above, the evidence and any notebook passages needed to check the argument. Use ordinary files and folders without filesystem links.

In this copy’s `report.md`, explain how the part fits into the investigation. Include the relevant material from “The report” above. Give the statements in words and Lean, the proofs and their dependencies, what you checked and any limitations or unfinished steps. Give paths to the evidence inside the copy.

For an exploration, explain as much of the question as the peer needs to understand this part. The peer for the whole exploration updates the account of a narrower question. For `q0` that peer describes the discoveries in the proposed change and the organizer writes the account.

### Send the copy and continue the investigation

Before sending, check `commands.updates` and read any new work that affects the part. Compare the proof or account you’re using with the current text. If another session is changing something the part depends on, [contact the researcher](tools.md#messages) when it would help resolve a discrepancy or avoid conflicting proposals. Tell the peer what you checked and what still depends on work in progress.

Replace `<folder>` in `commands.submit` with the folder path. On success the command returns a `request` path and a file count under `files`. This confirms that the command copied the folder. The runner still has to collect the request and can refuse the copy. Later edits to the original won’t reach the peer.

If the command refuses the folder, correct the reported problem before trying again. If it names an earlier request or pipeline, [follow that submission](#following-a-submission) first.

You can have only one direct submission pending or active at a time across the whole task. Once that submission’s pipeline ends, you can send another part even if a peer is still repairing the first part or reconciling a conflict.

When the command returns a `request` path, record the request filename, submitting session, date, scope and declarations in your own report. Keep the evidence for this part with the rest of your work. If the runner refuses the copy, the peer for the whole task will still need that material.

You can continue your investigation without waiting for the submission to finish.

### Following a submission

A successful command tells you that a copy exists. To find out what became of it, check whether the runner created a pipeline for the copy. Then follow that pipeline through review and any repairs or reconciliation. Even if the original submission led to no publication, a later repair may have supplied the result.

As a producer, check `commands.updates` while you continue working and again before you finish or hand over. Look for messages, related publications and work on the submitted part. Your searches of unpublished work omit the parts you or a predecessor submitted directly to a peer.

#### Did the runner collect the request?

The producer and the peer for the whole task share the `pipeline` ID at the top level of `input.json`. Each submitted part that the runner accepts gets its own pipeline and a folder under `sessions/`. In that folder, `output/` holds the copy and `submission.json` identifies the request. Match these three fields in `submission.json` against the producer’s report and assignment.

| Field | What to match |
|---|---|
| `task` | The parent pipeline ID |
| `by` | The ID of the session that submitted the part |
| `request` | The request filename |

For work still on the board, look for a row with role `submission` in `commands.updates`. Use the row’s `session` value to open `sessions/<session>/submission.json` under the instance folder. Keep the matching row’s `pipeline` ID.

If you missed the row or need the outcome, open the instance’s `runner/state.json` without changing it. Look for the request filename in `seen_requests`.

* **Filename absent.** The request appears to be pending. As the producer, check again as you work. As the peer for the whole task, check the filename against the producer’s command output as your role guide describes.
* **Filename present.** The runner processed the request. Look under `pipelines` for entries whose `submission.task` names the parent pipeline. Use each entry’s `producer` as the folder name under `sessions/` and check `submission.json` for the three matching fields.

If the runner processed the request but created no matching pipeline, it refused the copy. Look for the filename in `last_error`. A later error can replace the message.

* **As the producer**, correct the cause before resubmitting. If you can’t tell what happened, preserve the part and flag the uncertainty in your report.
* **As the peer for the whole task**, recover the part from the producer’s files. Develop it with the rest of the investigation and identify any gaps in the evidence.

#### What did the runner publish?

In `runner/state.json`, find the pipeline under `pipelines`. Once its `stage` is `done`, read `record` for the published change ID. A null value at that stage means this pipeline published nothing.

Whether or not you found a publication, look for other pipelines whose `submission.task` names **this** pipeline. Each repair or reconciliation has a pipeline of its own. Check the outcome of each and follow any further repairs or reconciliations in the same way. If a peer is already working on a repair or reconciliation, leave that work to them.

For each publication, use `log <change>` in `commands.canon`. Under `knowledge/changes/<change>/`, read `applied.json`, `assessment.json`, the file named by `feedback` in the assessment and `provenance.json`.

Compare the description and any question account with the declarations and records that actually entered the canon. An account can credit a replacement proof with a crucial step even if the runner deferred that proof. Check which proof now stands and qualify any conclusion that needed the missing change.

Check the verdict too. A reviewer can confirm a proof and still withhold acceptance pending improvement. You can use that proof once published. While the hold stands, settlement needs another accepted proof with settled premises.

Use the published names and modules. If your Lean checkout predates a result you need, [check out a fresh copy](lean.md), carry your edits across and rebuild. Preserve the original evidence and any corrections, including work that didn’t enter the canon and the reasons the reviewer gave. As the producer, tell the peer which results are already in the canon so they can avoid proposing them again.

#### Who can act on a correction?

If you discover an error, look under `sessions` in `commands.updates`. While a peer is developing the part, [send the evidence](tools.md#messages) to that peer. Once the candidate reaches review, the copy is frozen. Point a running reviewer directly to evidence they can check independently. A message to the submission folder can reach a peer on that pipeline. It won’t reach the reviewer or a peer on a separate follow-up pipeline.

A board row can still say `review` while the reviewer’s session says `publishing`. At that point the reviewer has finished. If nobody can act now, check for a relevant follow-up as you continue. Even when you send a message, preserve the correction and any uncertainty for your successor or the peer for the whole task.

#### If you finish before the submission does

You can end your investigation without waiting. Give the submission’s last known status in your report. The runner waits for all the submissions and their follow-ups before launching the peer for the whole task. That wait takes no session slot. The peer receives the recorded outcomes in `task.submitted` and can compare them with your report.

## Finishing a producer's work

When you’ve completed the work your role describes or have grounds to end it unresolved, bring the report and files up to date. Compare the finished report with the latest messages and publications while you can still correct it. Alert any researcher who could use a correction and leave the evidence in the report. You may have no further turn.

The **outcome** tells your peer where the investigation ended. The **end decision** answers a request from the runner. You can write the outcome before you receive a request. Write the decision only in response to one.

Write your own `output/outcome.json` for this session. Omit `disposition` and `availability`. If nothing remains, use an empty array for `remaining`.

```json
{
  "summary": "What the investigation established and where it ended.",
  "report": "report.md",
  "remaining": ["A specific obligation still open."]
}
```

Open the files yourself and check that a reader can recover the argument and its limits. The producer check can pass even if the report or a normal outcome is missing. Follow [the procedure below](#continuing-an-attempt-exploration-formalization-or-peer-session) to check your output and decide how to end the turn.

### If you resume work after writing an outcome

Update `output/report.md` as you resume research. If a turn begins with an ordinary request to reconsider and you’re interrupted, the runner can send your work straight to a peer on the strength of your earlier outcome.

If the preceding turn ended successfully with your report and a normal outcome you wrote that turn, the runner checks for later changes in `output/`. It can treat your outcome as final if nothing there has a modification time later than the request. An outcome identical to a predecessor’s counts as inherited and doesn’t qualify. Work saved only under `work/`, a submission request and copies that preserve old timestamps can all escape that check.

Once the runner issues a warning about space, that earlier outcome no longer suffices. If the conversation fills before you leave a valid decision, a new session takes over. Other interruptions normally pass retained research to a successor too. Operator cancellation can send it directly to a peer. None of these events establishes a mathematical conclusion.

## Ending before research starts

The `no_research` outcome closes the task without sending it to a peer. You can use it only if you’re still assessing possible work for an attempt or choosing a question to explore. Check what happened over the **whole task**, including earlier sessions.

Reading the canon and board to decide what’s available can be part of that assessment. Testing a conjecture or developing a counterexample counts as research even if it failed and nobody wrote a report. If anyone began investigating, preserve the work for a peer.

A board description also rules out this exit, as does a question the runner assigned or an explorer took on this task. Check the folders in `task.continues`. If any contains `output/report.md`, you can’t use this exit. Even if you find no report, check the work itself to see whether research began.

If you qualify and choose this exit, release any unused question lease or queue place. Write `output/outcome.json` as follows.

```json
{"disposition": "no_research"}
```

If you’re ending an attempt because every worthwhile direction you see would duplicate ongoing work, you can add an `availability` report. See the attempt guide for the additional fields. Explorers omit this report.

Run `commands.check`. If it rejects an optional availability report, fix or omit the report. Correct any other errors and check again.

End the turn **without an end decision**, even if you received a request. No research report is required. On a successful exit the runner closes this pipeline without a peer or review. A later change in availability won’t reopen it.

If you return to the conversation and decide to continue or hand over instead, remove the obsolete `output/outcome.json` containing `no_research` first. On a normal return the runner checks that outcome before reading an end decision. Leaving it in place can close the task even if you wrote a handover or the optional availability report failed validation.

## Continuing an attempt, exploration, formalization or peer session

Ending a turn can bring you back to the same conversation. Check updates and use your role guide to judge what remains. If an attempt or exploration qualifies for `no_research` and you choose that exit, follow “Ending before research starts” instead of writing a decision.

The runner’s request determines when you need to answer and whether you can hand over. This also applies if you’re still deciding what to investigate and want to continue.

* **No request yet.** If you’re ready to finish, complete your output, run `commands.check`, correct any errors and end the turn. A decision written before a request doesn’t count. The runner normally resumes this conversation to ask for your judgment.
* **Ordinary request to reconsider.** If work remains, continue here without writing an end decision. When you’re ready to finish, follow “Answer the current request” below.
* **Warning that the conversation is nearly full.** Answer in this turn, even if it’s your first. Finish if the task is complete or you have grounds to end it unresolved. If the work needs another conversation, follow “Handing a task over to a new session” below.

Producers finish with the report and outcome above. Peers finish with a candidate. Before finishing, a peer needs a completed [advisory examination](examinations.md) of the substantially complete candidate and must address the findings. A handover can happen earlier.

### Answer the current request

When you’re ready to finish, check the completed output with `commands.check` and correct any errors. If you’re handing over instead, prepare the files as described below. In either case, write `output/end-decision.json` as your last edit with exactly these fields.

```json
{
  "request_id": "<current request ID>",
  "decision": "end",
  "basis": "task_completed",
  "explanation": "What the task called for and why this ending is justified."
}
```

Use the ID in the current message. It’s also the `id` in `end-request.json` beside `input.json`. An ordinary resumption brings a new ID. A repeated warning about remaining space keeps the same ID.

Choose the `basis` that fits your decision.

* Use `task_completed` when you’ve completed the work your role describes. An exploration can be complete with its question still open.
* Use `no_way_forward` when the task remains unfinished after sustained work and a serious search for alternatives. Explain what you pursued and why you see no meaningful way to continue under your role’s criteria.
* Use `handed_over` only when the runner warns that the conversation is nearly full and the task should continue in a new session.

End the turn after writing the decision. The host collects the file separately, so it stays out of a peer’s candidate. Writing the decision alone doesn’t require another `commands.prepare`.

If the runner rejects your decision and you get another turn, read the reason in the new prompt and answer the current request. Once you reach the limit in `settings.max_end_resumptions`, the session can end without your decision. A producer’s retained work then goes to a peer. A peer’s candidate still has to pass the output checks to reach review.

## Handing a task over to a new session

When the runner warns that the conversation is nearly full and the task needs another session, prepare the work for a researcher starting a fresh conversation. Your successor gets a new pack with the paths to earlier folders in `task.continues`. The board description and any question stay with the task. Previously submitted parts continue independently. The handover itself starts no separate peer assignment or review.

Decide what you can usefully complete in the space left. Preserve what the files don’t yet show. Include the argument in progress, the exact hypotheses, the checks still needed and where to pick up the work. If you have a promising lead, explain why it’s worth pursuing.

Retrieve results you need before ending the turn. For any job left unfinished, record the command, inputs, how far it ran and any results you recovered. See [Tools](tools.md) for what happens to running work when a turn ends.

### Where to leave the handover

**If you’re still choosing work** and the whole task remains eligible for `no_research`, leave your selection notes in `work/` and give their path in the handover explanation. Release any unused lease or queue place. Don’t create `output/report.md` just for these notes. That file would rule out `no_research` for your successor. Remove any obsolete `no_research` outcome before handing over.

**Producers who have taken on work** bring `output/report.md` and their Lean files up to date. If `task.continues` lists earlier sessions, include the passages needed to continue in your own notebook entry, even if the argument began several sessions ago. Identify submitted parts and their status. The session that finishes the task writes `output/outcome.json`.

**Peers** leave the candidate in `output/` and the handover in `work/report.md`. Identify the source files you read in full and those still to read. Describe the candidate and explain your decisions. Say what preparation showed and what remains. You can hand over before the advisory examination begins or finishes.

If an examination is unfinished, give the path to the briefing and identify the version of the candidate you asked the examiner to check. Report any progress you can confirm and what remains unchecked. The examination number is the folder name under `work/examinations/` in the commissioning session. Only that session can use the number with `--resume`. If the task still needs an examination, the next peer commissions one in the new session once the candidate is substantially complete and prepared.

For each completed examination, give the path to the report, the examiner’s model, the findings and your response. A completed examination counts for the same task across sessions. Explain what changed afterward so the next peer can judge whether to commission another. See [Examinations](examinations.md) for using an earlier report.

### Complete the handover

Check `commands.updates` for changes since you prepared the handover. Include any agreements or unresolved conflicts that affect the work, the evidence and who else is working on them. Say what still needs checking. A message you sent may never have been read.

Read the handover as someone starting without this conversation. You can hand over before the output passes `commands.check`. Answer the current request in the four-field format above with `basis` set to `handed_over`. Explain what’s done and what remains. Make `output/end-decision.json` your last edit and end the turn.
