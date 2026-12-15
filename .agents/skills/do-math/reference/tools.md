# Tools and working files

Use the commands in your pack to consult the canon, coordinate with other researchers and check your work. Your session folder is where you try out ideas and prepare your contribution. The runner makes any changes to shared files.

If you’re [taking over a task](taking-over.md), use the paths and session ID in your own pack. A command in an earlier report may still point to the session that wrote it.

**If you’re an advisory examiner, a sub-reviewer or a delegate**, use the commands and session ID supplied for that assignment. Keep all your files in the folder assigned to you, even when this guide refers to `work/` or `output/`. Return your findings to the researcher who asked for them. That researcher handles coordination, preparation and submission.

## Files you work with

Keep notes, calculations, working copies and caches under `work/`. Put the work you intend to pass on in `output/`. When to put the files there depends on your role.

| Role | As you work | What to submit in `output/` |
|---|---|---|
| Producer | Start `output/report.md` when research begins and keep it up to date. | The [report, results and outcome](retained-work.md) |
| Peer | Keep `work/report.md` and develop the candidate in `output/`. | The [candidate for review](change-format.md) |
| Reviewer | Keep `work/report.md` and draft the review under `work/`. | [Feedback, any repair request and the assessment](review-output.md) once the review is complete |
| Organizer | Keep `work/report.md` and draft the proposal under `work/`. | The [decision and any change](organizer-output.md) once the proposal is substantially complete, in time for preparation and examination |

As a reviewer or organizer, keep inherited drafts under `work/` too. The **session host**, the program that runs your turns, checks `output/` whenever a turn ends normally. If the files pass, your session can end. A review can pass before you’ve read both independent reports. An organizer’s decision can pass before you’ve addressed the findings of an earlier examination.

### Working with another session’s files

Run the supplied tools in place. Before running another researcher’s code, copy the script and its inputs into your own `work/`. Running a script in a frozen candidate can create a file beside it and invalidate the review. If the runner has archived the earlier session’s `work/`, extract what you need from `work.tar.xz` into your own folder.

Keep results and evidence in your own files as you work, even if you’ve already described them in a message. The runner may be able to retain only part of the conversation. Readers of a published result may have no access to the session folder. The canon therefore needs to give the argument and include the supporting files or a stable citation.

Leave the runner’s files untouched. These include `pack.md`, `input.json`, the guides under `context/`, launch and process files such as `GO`, `launch.json` and `process.json`, and any `external-usage.jsonl` file the examination commands write.

### Reading and writing long files

A tool can report success while showing only the beginning and end of a file. When you need the complete text, check which ranges you received and read the missing portions in order. This applies to the guides, to reports you inherit and to every search answer. A qualification on a single line can rule out a result you meant to use.

When writing a long script, Lean module or report, use a file editor if one is available. A shell tool can cut a long command short, sometimes leaving what looks like a quoting or syntax error. If you need to write through the shell, send the text in smaller pieces and check the finished file. For a background command, check the output file for errors.

Before retrying, check how much of the file was written and whether you already have a job receipt. If you need to run the command again, save the complete text first. Then use a short command that reads it from the file.

## Running a command

Each entry under `commands` at the end of your pack is an array. The first item is the program to run. The remaining items are its arguments, in order. You’ll find the same arrays in `input.json`.

Keep the arguments separate. Replace placeholders such as `<command>` and `<file>`, then append any extra arguments the guide specifies.

Use the path already in the array. The canon command takes your **session folder** and the Lean broker takes the **instance folder**. Pass each path as a single argument. In Bash, use forward slashes or quote paths to preserve backslashes.

To read a full record with `commands.canon`, replace `<command>` with `view`. Keep the session folder immediately after `view`, then append the element’s name and `--full`.

This Python example runs from your session folder and uses `Tri.two_mul_tri` from the canon guide. Substitute an element from your own canon.

```python
import json
import subprocess
from pathlib import Path

commands = json.loads(Path("input.json").read_text(encoding="utf-8"))["commands"]
view = ["view" if arg == "<command>" else arg for arg in commands["canon"]]
subprocess.run([*view, "Tri.two_mul_tri", "--full"], check=True)
```

### Which command do you need?

Your pack lists commands for several roles. Use the ones your assignment calls for.

| Task | Entry in `commands` | Instructions |
|---|---|---|
| Check what changed or contact another researcher | `updates`, `message` | “Current research and coordination” below |
| Read the canon, follow dependencies or check out a working copy | `canon` | [The canon](canon.md) |
| Find published and unpublished work related to a mathematical question | `search` | [Searching the canon by meaning](canon.md#searching-the-canon-by-meaning) |
| Compile Lean through the broker and recover the result | `lean` | [Lean](lean.md) |
| Post a board description for an `attempt` or `peer` session | `work` | [Describing your work on the board](work.md) |
| Choose and take a question as an explorer | `question_lease`, `question_wait`, `question_take`, `question_release` | Your explorer guide |
| Submit a finished part while continuing an attempt, exploration or formalization | `submit` | [Retained work](retained-work.md) |
| As a peer, test new module descriptions. As an organizer, test module and folder descriptions. | `canon` with `descent-test` | [The candidate change](change-format.md) and [Organizer output](organizer-output.md) |
| Prepare a change after any description tests | `prepare` | [The candidate change](change-format.md) and [Organizer output](organizer-output.md) |
| Commission an advisory examination as a peer or organizer | `examine` | [Examinations](examinations.md) |
| Obtain an official sub-review when you can’t delegate it with the required model and effort | `subreview` | [Examinations](examinations.md) |
| Compile the frozen candidate as its reviewer | `verify` | [Review output](review-output.md) |
| Check your output | `check` | “Checking and ending” below |

## Current research and coordination

Your pack shows the state of the research at launch. Even your own assignment may be too recent to appear on the board in your pack. Run `commands.updates` when you take up the task, at natural pauses, before posting or revising a description and before finishing.

### What has changed?

Compare the `revision` in the update with the last one you saw. Use `log` in `commands.canon` to see recent changes published after peer work and review. Other publications can advance the revision too. For example, a comprehensive review can change a verdict, and the operator can publish questions or index descriptions directly.

Check the board and messages even if the revision hasn’t changed. Between publications, researchers can change plans, revise unpublished work or send corrections.

Check the current evidence for the results you rely on. A written argument can change under the same name even if the Lean text stays the same.

* **For the root**, check `root_state` to see whether the root or its negation is settled. Use `frontier` in `commands.canon` to see what the proposed proofs still need.
* **For challenges to published work**, read `concerns` and look under `earlier` for challenges to superseded proofs. A concern alone leaves the verdict in force. Look in `comprehensive_reviews` for pending and running investigations of published work. These reviews have no board entry.
* **For work in progress**, each row of `board` identifies an unfinished `pipeline`, its original `role` and its current `stage`. If your `input.json` names a pipeline, use that ID to find your row. The latest description under `work`, if present, gives the objective, current investigation and relevant elements. For a formalization, the `elements` list also includes the assigned statement.
* **For messages**, check the `messages` list. It includes earlier entries as well as new ones. A researcher’s message gives `from` and `text`. A publication notice gives `event`, `kind` and `revision`. The operator can publish module or folder descriptions without a notice. Use `index <name>` in `commands.canon` to check the current description.

If your role is `attempt`, the update also includes an `availability_snapshot` token for this view. Your role guide explains when you can use it to report that every worthwhile route you see would duplicate work already under way.

### Who holds a question?

Check `questions` for the question’s `state` and whether it’s `free`. To see which investigations hold it, find every row on the live board whose `question` matches the current ID. After a merge, several pipelines can hold the same question. If the runner deferred the account of a narrower question, look for that question in the submission sent for reconciliation.

The `occupied_by` list gives the `session` value from each matching row. A `null` entry means a task in the queue already holds the question.

Check `question_leases` to see whose turn it is to take a question and who’s waiting. An explorer with a lease can still give up that turn. Once the explorer takes the question, the exploration is committed to it.

### Messages

Researchers write to one another with `commands.message` and read their inboxes with `commands.updates`. The operator and runner can also send [messages with tool results](#messages-delivered-with-tool-results). Those go directly into your conversation.

To see who might need to hear from you, compare your work with the board and relevant unpublished reports from [search](canon.md). Even if your goals differ, changing a proof, a name or an import can affect a result another session is about to use. If comparing plans or sharing evidence would help, contact that researcher while they can still act.

If you’re about to develop the same argument, you may be able to divide the work or pursue different approaches. Check any unpublished results for yourself. They can’t serve as shared premises until they enter the canon.

#### Find the researcher

In the `sessions` list from `commands.updates`, find a `running` session with the right role and assignment. Use its `session` ID as the recipient.

* **For a producer, peer or candidate reviewer**, match the `pipeline` to the board row and check the `role` in `sessions`. The board’s `session` identifies the producer or submission folder even after a peer or reviewer takes over. The field `work.session` tells you where the description came from. A researcher taking over an attempt can inherit that description unchanged, and an earlier peer’s entry can remain on the board.
* **For a comprehensive reviewer**, find the assignment in `comprehensive_reviews` and look up its session ID in `sessions`. A pending job may have no session yet. A job can still say `running` after the session has moved to `publishing`.
* **For an organizer**, find the running session by role. Like a comprehensive reviewer, an organizer has no pipeline.

#### Send the evidence

Write a short UTF-8 message under `work/`. Identify the result or passage and the version you checked. Explain what changed and why it matters. Point to a location the recipient can consult within the scope of their assignment. Leave reviewers to judge the evidence independently.

If you alert an organizer to a misleading published passage, point to the passage and the public evidence. Keep unpublished review feedback out of the message.

In `commands.message`, replace `<recipient>` with the session ID and `<file>` with the path to your message. On success, `delivered` gives the path of the file written to the recipient’s `inbox/`.

A session marked `starting` may never launch. Even a running session may finish without reading the message. If the work changes hands, find out who can still act and send them the information.

Continue without waiting for acknowledgment. Preserve any agreement or unresolved risk in the work you leave. Give the feedback your role requires even if you sent a message. In `attempt` and `peer` sessions, update your board description when your work changes.

#### Who else can read the message?

Reviewers and organizers see only their own inboxes. To reach either one, address that session directly.

A producer taking over an investigation can read messages sent to earlier producers on that pipeline. A peer can read messages sent to any of those producers, to the current producer or submission folder, and to earlier peers on the same pipeline.

In `commands.updates`, `to` identifies the original recipient of a message from another inbox. Publication notices stay in the inboxes that received them.

While a submission is at stage `peer` or `review`, you can address its folder by the name on the board. Only peers on that pipeline can retrieve the message through `commands.updates`. A repair or reconciliation on a separate pipeline needs its own message.

### Check what happened

If you submit part of your work, follow its progress as you continue. [Retained work](retained-work.md#following-a-submission) explains how to distinguish collection, refusal and publication. If you discover a correction, editing your original won’t change the submitted copy. Contact the session handling it if you can.

Once you’ve prepared or assessed a proposal, check for updates again while you can still revise your work. Check how any intervening changes affect the claims that depend on them.

Once the runner freezes a peer’s candidate, the reviewer judges that copy. A session marked `publishing` has finished even if the work is still in the queue. A message can’t change the frozen files, stop publication or bring a finished session back.

Another change can arrive after your last check. The runner can publish an account while deferring a proof it credits. For a published candidate, use `log <change>` and `knowledge/changes/<change>/applied.json` in the instance to check what entered the canon and what the runner withheld. Look for published comprehensive reviews under `knowledge/reviews/` and organizer decisions under `knowledge/organizations/`.

Check the current proofs and records before relying on an account. If the outcome is still pending when you finish, tell the next reader what to check.

### Messages delivered with tool results

Messages from the operator and runner wait in `messages/` until one of your own tool calls or batches finishes. The first line of each message identifies the sender. A sub-agent’s calls don’t collect these messages, and `commands.updates` doesn’t list them.

If you see only the beginning of a message and a path, open the file and read the rest before acting. You can also find the full message in `messages/delivered/`.

**Instructions from the user.** In an operator message, distinguish the user’s words from the operator’s explanation. Apply the user’s instructions to the work ahead of you. If two instructions address the same matter, the later one takes precedence. A new condition alone doesn’t reopen completed work. If the operator offers advice, weigh it on its merits.

When briefing another researcher, include the conditions that apply to that work. Instructions you receive here still apply when this conversation resumes. A successor starts with the standing conditions in effect at the time of their own launch. If an earlier instruction affected how you obtained a result, explain its effect alongside the evidence so the next researcher can judge whether the result applies.

**Notices from the runner.** You may receive search results for a sub-agent that used your session’s commands. Check which questions the search covered and which revision it used. Read the answers in full. If the search reports an error or coverage is incomplete, follow [the search recovery instructions](canon.md#getting-the-answers).

If the runner warns that the conversation is nearly full, decide on this turn how to finish or hand over your work. Follow the warning even if you’re still on your first turn.

## Literature tools

Use the servers configured for this instance. Start with scholarly-mcp when it’s available. If an earlier session saved a source in the shared store, pass the recorded reference to `extract` to open it. Follow the [literature guide](literature.md) to find and verify sources. If a source or tool is unavailable, record the limitation and try another appropriate source.

## Weighing a computation before you run it

Before running a mathematical computation or asking someone else to run it, decide what you want to learn and estimate how much work the computation would take. Compare other ways to answer the same question. Record the comparison even if you decide against running the computation.

This applies even to small calculations, solver runs and computations in Lean. You don’t need to analyze the cost of looking up a result or checking that a file compiles. If compilation also runs a calculation to decide mathematical cases, weigh that calculation first. See the [Lean guide](lean.md) for what belongs in a canon module and what goes in a scratch file.

### What would the computation establish?

Before developing a calculation, [search the canon](canon.md#writing-a-request) for the result or a method you can reuse. Use the canon’s terms, names and formulations wherever possible to explain what you need and under which assumptions. If your briefing already includes answers to that question, start there and search for anything they leave uncovered. Read each answer in full and check the sources.

If a calculation would still help, consider what you could conclude from each possible outcome. A single witness can establish existence. Ruling out every witness requires covering every possibility. A search that stops before it finds a witness or rules them all out may tell you very little. Work out what evidence you’ll need to keep in each case.

### Estimate the work from the actual code

Estimate the complexity by reading the code you plan to run. Identify the operations that account for most of the work and what each costs. How often does the program perform them as the input grows? Express the count in terms of the parameters that determine it, then substitute the input sizes you plan to use.

For example, a loop over all six-point subsets of `n` points visits $\binom{n}{6}$ subsets if it runs to completion. At 20 points, that’s 38,760 visits. To estimate the cost of the run, you still need to account for the work the loop does on each visit.

For a solver, consider both the encoding and the search it calls for. The numbers of variables and clauses alone tell you little about how many cases the solver will examine. Which choices does the input force from the start? How often does one choice force others? How early can the solver detect a contradiction? A different order of choices might expose that contradiction before the search branches further.

Estimate the work for each possible answer. A search that can stop at the first witness may still have to examine every remaining case if no witness exists. Consider how often the solver may repeat the same work on equivalent cases.

For example, if six labels are interchangeable and an assignment uses all six, permuting them gives 720 distinct labelings, including the original. Check whether the solver or the encoding takes advantage of that symmetry. Otherwise, the solver may repeat the same work for each labeling.

A bound or an order of growth can be enough if it lets you compare methods at the sizes you plan to use. Explain how you obtained it. Use measurements from earlier runs when available.

If a trial would help, estimate its cost first from the code and existing measurements. Run the trial only if it’s inexpensive or the measurement is necessary. Revisit the estimate before each run, especially after changing the code, input structure or input size.

### Compare alternatives and record the choice

Look for ways to reduce or eliminate the most expensive part of the calculation. The structure of the problem may force a value you planned to search for. A result for one case might imply the next, or a change in the way you represent the objects could make the search much smaller.

Develop each promising alternative far enough to judge what it would establish and how much work it would take at the same input sizes. For example, if you can use symmetry to reduce the number of cases, show why the remaining cases suffice and include the cost of the reduction. Comparing methods may take only a line for a small calculation. For an expensive one, finding a better formulation can be substantial mathematical work in its own right.

Use the cheaper method when it meets the same need. If the result matters and you find no better way, run the computation even if it will take a long time. Respect any limits the user has set. There’s no default time budget for mathematical computations.

Record the comparison even if you decide against the calculation. If you go ahead, do this before running or delegating the work. Show how you derived the operation count from the code and how you used the input sizes to estimate the cost. Give the costs and benefits of the alternatives you investigated and explain your choice.

If you discovered a symmetry or other useful property, give the argument for it. A later researcher facing the same calculation at a larger size should be able to check and reuse your result.

* **Producers** record the comparison in `output/report.md` once research begins. If you [took over the task](taking-over.md), put the details in your own entry under `output/notebook/` and point to it from the report. While you’re still [deciding whether to take on work](retained-work.md#ending-before-research-starts), keep the comparison in your selection notes under `work/`. Creating a report would rule out `no_research` for a successor.
* **Peers, reviewers and organizers** use `work/report.md`.
* **Examiners and delegates** keep notes in the assigned folder and return the comparison with their findings.

If you delegate the calculation, send the agent your comparison and the applicable limits. For any further calculation the agent proposes, ask it to estimate the cost and record a comparison of alternatives before running it. Have the agent return its estimates, alternatives, choices, results and evidence locations in its final message. Include them in your own account.

The comparison helps other researchers choose a method when they face a similar problem. A reviewer judges the proof by what the calculation establishes. How you selected the method and whether you recorded the comparison have no bearing on the verdict.

## Running and recovering a job

For a long run, save progress reports and output under `work/` so you can recover the results if the shell stops waiting. Keep the command, code, inputs, range and process or job ID. Specify the arithmetic you used, such as exact integers or floating point at a stated precision.

You can wait or work on something else. To keep CPU and memory use low, use a blocking wait or resume waiting through the tool. If the shell stops waiting, the job may still be running. Check its status and recover the exit code and output before deciding whether to start another copy.

* **Canon search.** If the wait was interrupted, repeat the original request with the same questions in the same order and the same options. See [Getting the answers](canon.md#getting-the-answers).
* **Lean compilation.** Use the broker’s `wait` with the job or build ID as described in the [Lean guide](lean.md). If `commands.prepare` or `commands.verify` timed out, repeat that command to finish the checks and obtain the receipt. Waiting on the broker alone won’t produce the receipt.
* **Examination or sub-review.** Check whether the original command has ended before retrying. Follow the recovery procedure in [Examinations](examinations.md).

Collect the results you need during this turn. Codex stops commands still running in its shell when the turn ends. The Claude CLI can stay open after you return to let background work finish. Your next turn may have to wait until that work finishes or times out. The broker can cancel a compile once it sees that your session has ended.

To stop your own computation, use its process ID. If you’ve lost the ID, look for your session path and script name in the process’s command line. Never stop processes by program name. Stopping every Python process could stop the runner, broker and other sessions.

For a Lean job or build, use the broker’s `cancel` command with the job or build ID and then `wait` for the outcome.

Record what finished, what the result establishes and what remains unchecked. Even an interrupted calculation may have produced a witness or ruled out the cases it finished.

## Delegating to sub-agents

In Claude, use the CLI’s built-in general-purpose agent when a guide calls for delegation or another researcher could help. The runner disables native delegation in Codex.

If you can’t delegate a handover comparison, [make the comparison yourself](taking-over.md). Independent examinations and sub-reviews still require separate readers. See “Independent examinations” below.

Give the agent the exact question, the material to read, the scope of the work and all applicable user conditions, including later ones. Don’t assume the agent received your pack or messages. Ask it to write in English and give it a folder under your `work/`. You remain responsible for the work.

For new mathematics, give the agent the relevant search answers or have it search the canon first. Supply your `commands.search` and `commands.canon` arrays and the path to [the canon guide](canon.md).

Pass on the relevant terms, declaration names and Lean statements you’ve found in the canon. Ask the agent to use them in its questions. If it doesn’t yet know the relevant terms, it can describe what it needs and refine the question as it learns more.

Have the agent read each answer in full and follow up on the sources it points to. Before the agent develops a missing result or method, make sure it knows what you’ve already checked in the [literature](literature.md) and how to look for anything you haven’t covered.

For work in Lean, supply [the Lean guide](lean.md), your canon and broker commands, your session ID, the source paths and the relevant settings. Ask the agent to follow the canon’s conventions and estimate memory use before compiling. The compilation job belongs to your session even when the agent submits it.

For computations, include the instructions above on estimating costs, comparing alternatives and managing jobs.

Ask the agent to return its findings in the final message. The message should identify the files and ranges the agent examined and tell you where to find the supporting evidence. The CLI may let an agent save scripts and data but prevent it from writing a report. If you need a report file, ask for the text and save it yourself.

When a guide calls for parallel work, start as many of the assigned tasks together as your CLI allows. Give each remaining task to a new agent as capacity becomes available. Wait for the answers during your turn. Any native agent still working when the CLI process exits stops with it. Keep the results later readers need in your own files.

### Independent examinations

Peers and organizers use `commands.examine` for the required advisory examination. Reviewers need two independent sub-reviews. If you can’t select a required model and effort in a fresh native conversation, use `commands.subreview` for that combination. These commands preserve the exchanges and record usage. Starting a separate CLI yourself would bypass that accounting.

Follow [Examinations](examinations.md) for the briefing, reports and recovery commands. Include relevant user instructions received after launch in the briefing. An organizer’s examiner sees the briefing only after studying the research independently. A sub-reviewer relies on the lead reviewer’s briefing for all applicable conditions.

## Checking and ending

Before you finish, run `commands.check` on the output you intend to submit. What it checks depends on your role. You still need to judge whether the mathematics is correct, the explanation is clear and the assignment is complete.

On success, the command prints `{"ok": true, "errors": []}` and exits with code 0. The check can stop at the first fault. Correct any errors and check again.

* For a producer, the check looks for filesystem links in `output/` and validates a `no_research` outcome and any availability report. An empty `output/` can pass. Check for yourself that you’ve left the report, evidence and outcome your role requires.
* For a peer or organizer, it checks the proposed change or decision and requires a completed advisory examination report for the task.
* For a reviewer, it checks the assessment and supporting files. You are responsible for obtaining both independent reports and judging the evidence.

### What ends the session

**Producers and peers** ordinarily get another turn in the same conversation to decide whether the work is finished. Follow [Retained work](retained-work.md) to end a turn or answer the runner. The host collects `output/end-decision.json` separately after a turn. Even if the output passes, the host can reject a decision with the wrong request ID or an invalid `basis`.

As a peer, keep the candidate consistent with the evidence as you revise it. If an interruption cuts a resumed turn short and the candidate passes the output check, the runner can send it straight to review.

**Reviewers and organizers** finish by submitting their output. Whenever a turn ends normally, the host checks `output/` even if you haven’t run `commands.check` yourself. It can also check when Claude cuts a response short at its output limit. If the files pass, the session can end before you get another turn.

**Handing over.** Whatever your role, if the runner warns that the conversation is nearly full and you need a successor, follow the warning’s instructions to hand over the task. You can do this before the output passes. A valid handover takes priority over a reviewer’s or organizer’s automatic output check.

If you’re handing over an attempt or exploration, first remove any `no_research` outcome. When a turn ends normally, the host reads that outcome before the decision. If the conversation runs out of room before you can hand over the task, a new session continues from the files that survived.
