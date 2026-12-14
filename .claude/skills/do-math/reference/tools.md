# Tools and working files

Use the commands in your pack to consult the canon, coordinate with other researchers and check your work. Try out ideas and prepare your contribution in your session folder. The runner makes any changes to the shared files.

If you’re [taking over a task](taking-over.md), use the paths and session ID from your own pack. A command in an earlier report may still point to the session that wrote it.

**If you’re an advisory examiner, a sub-reviewer or a delegate**, use the commands and session ID supplied for that assignment. Keep all your files in the folder assigned to you, even where this guide refers to `work/` or `output/`. Return your findings to the researcher who asked for them. That researcher handles coordination, preparation and submission.

## Files you work with

Keep notes, calculations, working copies and caches under `work/`. Put the work you intend to pass on in `output/`. Your role determines when those files need to be there.

| Role | As you work | What to submit in `output/` |
|---|---|---|
| Producer | Start `output/report.md` when research begins and keep it current. | The [report, results and outcome](retained-work.md) |
| Peer | Keep `work/report.md` and develop the candidate in `output/`. | The [candidate for review](change-format.md) |
| Reviewer | Keep `work/report.md` and draft the review under `work/`. | [Feedback, any repair request and the assessment](review-output.md) once the review is complete |
| Organizer | Keep `work/report.md` and draft the proposal under `work/`. | The [decision and any change](organizer-output.md) once the proposal is substantially complete, in time for preparation and examination |

As a reviewer or organizer, keep inherited drafts under `work/` too. The program that runs your turns, the **session host**, checks `output/` when a turn ends normally. If the files pass, your session can end. A review can pass before you’ve read both independent reports. An organizer’s decision can pass before you’ve addressed the findings of an earlier examination.

### Working with another session’s files

Run the supplied tools in place. To run another researcher’s code, first copy the script and its inputs into your own `work/`. Running a script in a frozen candidate can create a file beside it and invalidate the review. If the runner has archived the earlier session’s `work/`, extract what you need from `work.tar.xz` into your own folder.

Keep results and evidence in your own files as you work, even if you’ve already described them in a message. The runner may be able to retain only part of the conversation. Readers of a published result may have no access to the session folder, so the canon needs to give the argument and include the supporting files or a stable citation.

Leave the runner’s files untouched. These include `pack.md`, `input.json`, the guides under `context/`, launch and process files such as `GO`, `launch.json` and `process.json`, and any `external-usage.jsonl` the examination commands write.

### Reading and writing long files

A tool can report success yet show only the beginning and end of a file. When you need the complete text, check the ranges you received and read missing portions in order. This matters for every search answer. A qualification in a single line can rule out a result you meant to use.

When writing a long script, Lean module or report, use a file editor where available. A long shell command can be cut short. If you need to write through the shell, send the text in smaller pieces and check the finished file. For a background command, look for errors in its output file.

Before retrying, check how much of the file was written and whether you already have a job receipt. If you need to run the command again, save the complete text first, then use a short command that reads it from the file.

## Running a command

Each entry under `commands` at the end of your pack is an array. The first item is the program to run. The remaining items are its arguments in order. You can read the same arrays from `input.json`. Keep the arguments separate, replace placeholders such as `<command>` and `<file>`, and append any extra arguments the guide specifies.

Use the path already in the array. The canon command takes your **session folder** and the Lean broker takes the **instance folder**. Pass each path as a single argument. In Bash, use forward slashes or quote paths so the shell preserves the backslashes.

To read a full record with `commands.canon`, replace `<command>` with `view`. Keep the session folder immediately after `view`, then append the element’s name and `--full`. This Python example runs from your session folder and uses `Tri.two_mul_tri` from the canon guide. Substitute an element from your own canon.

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
| Test new module descriptions as a peer, or module and folder descriptions as an organizer | `canon` with `descent-test` | [The candidate change](change-format.md) and [Organizer output](organizer-output.md) |
| Prepare a change after any description tests | `prepare` | [The candidate change](change-format.md) and [Organizer output](organizer-output.md) |
| Commission an advisory examination as a peer or organizer | `examine` | [Examinations](examinations.md) |
| Obtain an official sub-review when you can’t delegate it on the required model at the required effort | `subreview` | [Examinations](examinations.md) |
| Compile the frozen candidate as its reviewer | `verify` | [Review output](review-output.md) |
| Check your output | `check` | “Checking and ending” below |

## Current research and coordination

Your pack shows the research at launch. Even your own assignment may be too recent to appear on that board. Run `commands.updates` when you take up the task, at natural pauses, before you post or revise a description and before you finish.

### What has changed?

Compare the `revision` in the update with the last one you saw. Use `log` in `commands.canon` to see recent changes published after peer work and review. Other publications can advance the revision too. A comprehensive review can change a verdict, and the operator can publish questions or index descriptions directly.

Even at the same revision, check the board and messages. Researchers can change plans, revise unpublished work or send corrections between publications.

Check the current evidence for the results you rely on. A written argument can change under the same name even when the Lean text stays identical.

* **The root.** Check `root_state` to see whether the root or its negation is settled. Use `frontier` in `commands.canon` to see what the proposed proofs still need.
* **Challenges to published work.** Read `concerns` and look under `earlier` for challenges to superseded proofs. A concern alone leaves the verdict in force. Look in `comprehensive_reviews` for pending and running investigations of published work. These have no board row.
* **Work in progress.** Each row of `board` identifies an unfinished `pipeline`, its original `role` and its current `stage`. If your `input.json` names a pipeline, use that ID to find your row. The latest description under `work`, when present, gives the objective, current investigation and relevant elements. On a formalization pipeline, the `elements` list also includes the assigned statement.
* **Messages.** The `messages` list includes earlier entries as well as new ones. A researcher’s message gives `from` and `text`. A publication notice gives `event`, `kind` and `revision`. The operator can publish module or folder descriptions without a notice. Use `index <name>` in `commands.canon` to check the current description.

If your role is `attempt`, the update also includes an `availability_snapshot` token for this view. Your role guide explains when to use it to report that every worthwhile route you see would duplicate work under way.

### Who holds a question?

Look in `questions` for the question’s `state` and whether it’s `free`. To find the investigations that hold it, look for every row on the live board whose `question` matches the current ID. After a merge, several pipelines can hold the same question. If publication deferred a narrower question’s account, look for that question on the submission sent for reconciliation.

The `occupied_by` list gives the `session` value from each matching row. A `null` entry means a task in the queue already holds the question.

Look in `question_leases` to see who has a turn to take a question and who’s waiting. An explorer with a lease can still give up that turn. Taking the question commits the exploration to it.

### Messages

Researchers write to one another with `commands.message` and read their inboxes with `commands.updates`. The operator and runner can also send [messages with tool results](#messages-delivered-with-tool-results). Those go directly into your conversation.

To see who might need to hear from you, compare your work with the board and relevant unpublished reports from [search](canon.md). Even if your goals differ, changing a proof, a name or an import can affect a result another session is about to use. When comparing plans or sharing evidence would help, contact that researcher while they can still act. Check unpublished results for yourself. They can’t serve as shared premises until they enter the canon.

#### Find the researcher

In the `sessions` list from `commands.updates`, find a `running` session with the right role and assignment. Use its `session` ID as the recipient.

* **Producer, peer or candidate reviewer.** Match the `pipeline` to the board row and check the `role` in `sessions`. The board’s `session` identifies the producer or submission folder even after a peer or reviewer takes over. The field `work.session` tells you where the description came from. A researcher taking over an attempt can inherit that description unchanged, and an earlier peer’s entry can remain on the board.
* **Comprehensive reviewer.** Find the assignment in `comprehensive_reviews` and look up its session ID in `sessions`. A pending job may have no session yet. The job can still say `running` after the session has moved to `publishing`.
* **Organizer.** Find the running session by role. Like a comprehensive reviewer, an organizer has no pipeline.

#### Send the evidence

Write a short UTF-8 message under `work/`. Identify the result or passage, the version you checked, what changed and why it matters. Give a location the recipient can consult within the scope of their assignment. Leave reviewers to judge the evidence independently. If you alert an organizer to a misleading published passage, point to that passage and the public evidence. Keep unpublished review feedback out of the message.

In `commands.message`, replace `<recipient>` with the session ID and `<file>` with the path to your message. On success, `delivered` gives the path written in the recipient’s `inbox/`. A session marked `starting` may never launch. Even a session already running may finish without reading the message. If the work changes hands, find out who can still act and send the information there.

Continue without waiting for acknowledgment. Preserve any agreement or unresolved risk in the work you leave. Give the feedback your role requires even if you sent a message. In `attempt` and `peer` sessions, update your board description when your work changes.

#### Who else can read the message?

Reviewers and organizers see only their own inboxes. To reach either one, address that session directly.

A producer taking over an investigation can read messages sent to earlier producers on that pipeline. A peer can read messages sent to any of those producers, the current producer or submission folder, and earlier peers on the same pipeline. In `commands.updates`, `to` identifies the original recipient of a message from another inbox. Publication notices stay in the inboxes that received them.

You can address a submission folder by its name on the board while the submission is at stage `peer` or `review`. Only peers on that pipeline can pick up the message through `commands.updates`. A repair or reconciliation on a separate pipeline needs its own message.

### Check what happened

If you submit a part, follow its progress as you continue working. [Retained work](retained-work.md#following-a-submission) explains how to distinguish collection, refusal and publication. If you discover a correction, editing your original won’t change the submitted copy. Contact the session handling it if you can.

Once you’ve prepared or assessed a proposal, check updates again while you can still revise your own work. Check any intervening changes against the claims that depend on them. After a peer’s candidate is frozen, the reviewer judges that copy. A session marked `publishing` has finished even if the work is still in the queue. A message cannot change the frozen files, stop publication or bring a finished session back.

Another change can arrive after the last check. The runner can publish an account while deferring the proof it credits. For a published candidate, use `log <change>` and `knowledge/changes/<change>/applied.json` in the instance to check what entered and what was withheld. Look for published comprehensive reviews under `knowledge/reviews/` and organizer decisions under `knowledge/organizations/`. Check the current proofs and records before relying on an account. If the outcome is still pending when you finish, identify what the next reader needs to check.

### Messages delivered with tool results

Messages from the operator and runner wait in `messages/` until one of your own tool calls or batches finishes. The first line of each message identifies the sender. A sub-agent’s calls don’t collect these messages, and they won’t appear in `commands.updates`.

If you see only the beginning of a message and a path, open the file and read the rest before acting. You can also find the full message in `messages/delivered/`.

**Instructions from the user.** In an operator message, distinguish the user’s words from the operator’s explanation. Apply the user’s instructions to the work ahead of you. A later instruction takes precedence on the same matter. A new condition alone doesn’t reopen completed work. If the operator is offering advice, weigh it on its merits.

When you brief another researcher, include the conditions that apply to that work. Instructions you receive here still apply when this conversation resumes. A successor starts with the standing conditions in force at its own launch. If an earlier instruction affected how you obtained a result, explain that with the evidence so the next researcher can judge whether the result applies.

**Notices from the runner.** You may receive search results for a sub-agent that used your session’s commands. Check which questions the search covered and which revision it used. Read the answers in full. For an error or incomplete coverage, follow [the search recovery instructions](canon.md#getting-the-answers).

If the runner warns that the conversation is nearly full, decide in this turn how to finish or hand over your work. Follow the warning even if you’re still on your first turn.

## Literature tools

Use the servers configured for this instance. Start with scholarly-mcp when it’s available. If an earlier session saved a source in the shared store, pass the recorded reference to `extract` to open it. Follow [Literature](literature.md) for finding and verifying sources. If a source or tool is unavailable, record the limitation and try another appropriate source.

## Weighing a computation before you run it

Before you run or delegate a mathematical computation, decide what the result could establish and how much work it would take. Compare it with other ways to answer the same question. Record that comparison even if you decide against the run.

This applies even to small calculations, solver runs and computations in Lean. Looking up a result or checking that a file compiles needs no cost analysis. If compilation also runs a calculation to decide mathematical cases, weigh that calculation first. See [Lean](lean.md) for what belongs in a canon module and what goes in a scratch file.

### What would the computation establish?

Before developing a calculation, [search the canon](canon.md#writing-a-request) for the result or a method you can reuse. Use the canon’s terms, names and formulations wherever you can to explain what you need and under which assumptions. If your briefing already includes answers for that question, start there and search for anything they leave uncovered. Read each answer in full and check the sources.

If a calculation would still help, work out how much evidence your claim requires. A single witness can establish existence. Ruling out every witness requires covering every possibility. That difference affects both the work you can expect and the evidence you’ll need to keep.

### Estimate the work from the actual code

Read the code that will run. Identify the operations that account for most of the work, estimate their cost and work out how often the program performs them as the input grows. Then substitute the sizes you plan to use.

For example, a loop over all six-point subsets of `n` points visits $\binom{n}{6}$ subsets if it runs to completion. At 20 points that’s 38,760 visits. To estimate the cost of the run, you still need to account for the work the loop does on each visit.

For a solver, consider how the encoding affects the search. The numbers of variables and clauses alone tell you little about how many cases the solver will examine. Estimate how often one choice forces others, how early a contradiction can rule out a branch and how often the solver might revisit equivalent cases.

For instance, if six labels are interchangeable and an assignment uses all six, permuting them gives 720 distinct labelings, including the original. Check whether the solver or the encoding takes advantage of that symmetry. Otherwise the solver may repeat the same work for each labeling.

A bound or an order of growth can be enough if it lets you compare methods at the sizes you plan to use. Explain how you obtained it. Use measurements from earlier runs where available. If a trial would help, first estimate its cost from the code and existing measurements. Run the trial only if it’s inexpensive or the measurement is necessary. Revisit the estimate before each run, especially after changing the code, input structure or input size.

### Compare alternatives and record the choice

Look at what accounts for most of the work. Can you avoid that step or reduce how often you need it? Work out what each promising alternative would establish and what it would cost at the same input sizes. If you use symmetry to reduce the number of cases, for example, show why the remaining cases suffice and include the cost of the reduction. A small calculation may need only a line of explanation. For an expensive one, finding a better formulation may itself take substantial mathematical work.

Use the cheaper method when it meets the same need. If the result matters and you find no better way, run the computation even if it will take a long time. Respect any user limits. There’s no default time budget for mathematical computations.

Record how the alternatives compare, even if you decide against the calculation. If you go ahead, do this before you run or delegate the work. Show how you derived your operation count and estimated cost from the code and input sizes. Give the costs and benefits of the alternatives, explain your choice and justify any shortcuts so others can check and reuse them.

* **Producers** record the comparison in `output/report.md` once research begins. If you [took over the task](taking-over.md), put the details in your own entry under `output/notebook/` and point there from the report. While you’re still [deciding whether to take on work](retained-work.md#ending-before-research-starts), keep any comparison in your selection notes under `work/`. Creating a report would rule out `no_research` for a successor.
* **Peers, reviewers and organizers** use `work/report.md`.
* **Examiners and delegates** keep notes in the assigned folder and return the comparison with their findings.

If you delegate the calculation, send your comparison and the applicable limits. Ask the agent to estimate the cost and record a comparison of alternatives before running any further calculation it chooses. Have it return the estimates, alternatives, choices, results and evidence locations in its final message. Include them in your own account.

A reviewer judges the proof by what the calculation establishes. Neither your choice of method nor the existence of a cost comparison determines the verdict on its own.

## Running and recovering a job

For a long run, save progress reports and output under `work/` so you can recover the results if the shell stops waiting. Keep the command, code, inputs, range and process or job ID. Specify the arithmetic used, for example exact integers or floating point at a stated precision.

You can wait or pursue other work. To keep CPU and memory use low, use a blocking wait or resume waiting through the tool. If the shell stops waiting, the job may still be running. Check its status and recover its exit code and output before deciding whether to start another copy.

* **Canon search.** If the wait was interrupted, repeat the original request with the same questions in the same order and the same options. See [Getting the answers](canon.md#getting-the-answers).
* **Lean compilation.** Use the broker’s `wait` with the job or build ID as [Lean](lean.md) describes. If `commands.prepare` or `commands.verify` timed out, repeat that command to finish the checks and obtain the receipt. Waiting on the broker alone won’t produce the receipt.
* **Examination or sub-review.** Check whether the original command has ended before retrying. Use the recovery procedure in [Examinations](examinations.md).

Collect results you need within this turn. Codex stops commands still running in its shell when the turn ends. The Claude CLI can stay open after you return to let background work finish. Your next turn may have to wait until that work finishes or times out. The broker can cancel a compile once it sees that your session has ended.

To stop your own computation, use its process ID. If you lost the ID, identify the process by your session path and script name in its command line. Never stop processes by program name. Stopping every Python process could stop the runner, broker and other sessions. For a Lean job or build, use the broker’s `cancel` command with its ID and then `wait` for the outcome.

Record what finished, what the result establishes and what remains unchecked. An interrupted calculation may still have produced a witness or ruled out the cases it finished.

## Delegating to sub-agents

In Claude, use the CLI’s built-in general-purpose agent when a guide calls for delegation or another researcher could help. The runner disables native delegation in Codex.

If you can’t delegate a handover comparison, [make the comparison yourself](taking-over.md). Independent examinations and sub-reviews still need separate readers. See “Independent examinations” below.

Give an agent the exact question, the material it should read, the scope of its work and the applicable user conditions, including later ones. Don’t assume it received your pack or messages. Ask it to write in English and give it a folder under your `work/`. You remain responsible for the work.

For new mathematics, give the agent the relevant search answers or have it search the canon first. Supply your `commands.search` and `commands.canon` arrays and the path to [the canon guide](canon.md). Pass on the relevant terms, declaration names and Lean statements you’ve found in the canon. Ask the agent to use them when wording its questions. If it doesn’t yet know the relevant terms, it can describe what it needs and refine the question as it learns more.

Have the agent read each answer in full and follow the leads to their sources. Before it develops a missing result or method, make sure it knows what you’ve already checked in the [literature](literature.md) and how to look for anything you haven’t covered.

For work in Lean, supply [the Lean guide](lean.md), your canon and broker commands, your session ID, the source paths and the relevant settings. Ask the agent to follow the canon’s conventions and estimate memory before compiling. A compile belongs to your session even when the agent submits it.

For computations, include the instructions above on estimating costs, comparing alternatives and managing jobs.

Ask the agent to return its findings in the final message, including the files and ranges examined and the locations of supporting evidence. The CLI may let an agent save scripts and data but refuse to let it write a report. If you need a report file, ask for the text and save it yourself.

When a guide calls for parallel work, start as many of the assigned tasks together as your CLI allows. Give each remaining task to a new agent as capacity becomes available. Wait for the answers within your turn. A native agent still working when the CLI process exits stops with it. Keep whatever results later readers need in your own files.

### Independent examinations

Peers and organizers use `commands.examine` for the required advisory examination. Reviewers need two independent sub-reviews. For each required model and effort you can’t select in a fresh native conversation, use `commands.subreview`. These commands preserve the exchanges and record usage. Starting a separate CLI yourself would bypass that accounting.

Follow [Examinations](examinations.md) for the briefing, reports and recovery commands. Include relevant later user instructions in the briefing. An organizer’s examiner sees it only after studying the research independently. A sub-reviewer relies on the lead reviewer’s briefing for all applicable conditions.

## Checking and ending

Before you finish, run `commands.check` on the output you intend to submit. What the command checks depends on your role. You still need to judge whether the mathematics is correct, the explanation is clear and the assignment is complete.

A pass prints `{"ok": true, "errors": []}` and exits with code 0. The check can stop at the first fault. Correct any errors and check again.

* For a producer, the check looks for filesystem links in `output/` and validates a `no_research` outcome and any availability report. An empty `output/` can pass. Check for yourself that you’ve left the report, evidence and outcome your role requires.
* For a peer or organizer, it checks the proposed change or decision and requires a completed advisory examination report for the task.
* For a reviewer, it checks the assessment and supporting files. You are responsible for obtaining both independent reports and judging the evidence.

### What ends the session

**Producers and peers** ordinarily get another turn in the same conversation to decide whether the work is finished. Follow [Retained work](retained-work.md) to end a turn or answer the runner. The host collects `output/end-decision.json` separately after a turn. Even if the output passes, the host can reject a decision with the wrong request ID or an invalid `basis`.

As a peer, keep the candidate consistent with the evidence as you revise it. If a resumed turn is interrupted and the candidate passes the output check, the runner can send it straight to review.

**Reviewers and organizers** finish by submitting their output. Whenever a turn ends normally, the host checks `output/` even if you haven’t run `commands.check` yourself. It can also check when Claude cuts a response short at its output limit. If the files pass, the session can end before you get another turn.

**Handing over.** In any role, if the runner warns that the conversation is filling up and you need a successor, follow the warning to hand over. You can do this before the output passes. A valid handover takes priority over a reviewer’s or organizer’s automatic output check. If you’re handing over an attempt or exploration, first remove any `no_research` outcome. When a turn ends normally, the host reads that outcome before the decision. If the conversation itself runs out of room before you can hand over, a new session continues from the files that survived.
