# Examinations in a fresh conversation

A peer or organizer asks an independent reader to look for problems while the proposal can still change. This **advisory examination** gives the author a chance to investigate objections and correct the work before submitting it.

An **official review** judges a frozen candidate or investigates work already in the canon. The lead reviewer and two sub-reviewers each examine the entire assignment independently. The lead weighs the evidence and decides what others can rely on.

| Your role | What to obtain | How to obtain it |
|---|---|---|
| Peer | [An advisory examination](#before-submitting-a-peer-or-organizer-proposal) of the candidate | `commands.examine` with a mathematical briefing |
| Organizer | An independent study of the research followed by an examination of the entire proposal | `commands.examine` with an optional briefing for the second stage |
| Lead reviewer | [Two official sub-reviews](#official-sub-reviews) | For each model, use your CLI’s delegation tool if it can start a fresh conversation at the required effort. Otherwise use `commands.subreview`. |

Both commands wait for a report. If the wait ends early, see [Waiting, interruptions and retries](#waiting-interruptions-and-retries).

## Before submitting a peer or organizer proposal

Commission an independent examination once the proposal is substantially complete. Every peer assignment needs one, including intake, repair and reconciliation. An organizer needs one even when proposing no edits. You decide how to respond to the findings.

* **Peer.** Develop the mathematics, assemble the texts and prepare the candidate successfully before requesting the examination.
* **Organizer.** Follow [Organizer output](organizer-output.md) to put the proposal in `output/`. Prepare any change to the canon with `organization.json` in place. A decision alone needs no preparation.

`commands.examine` looks for a peer’s `change.json` or an organizer’s `organization.json`. It doesn’t check whether preparation succeeded or the proposal is complete. Check what the examiner will actually see before you run the command.

### When you continue a task

Check whether a session listed in `task.continues` or `task.previous_partial_sessions` completed an examination. In that session’s `work/examinations/<number>/` folder, look for `status: "completed"` in `examination.json` and read `report.md`. If you’re the organizer, read `understanding.md` in the same numbered folder for the examiner’s initial account of the research. Check how the earlier session responded to the findings. See [Taking a task over](taking-over.md) for how to recover the work.

`commands.check` counts a completed report from either list. Compare the proposal the examiner saw with the one you intend to submit. If the examiner saw only an early draft and the substance of the work came later, have the substantially complete proposal examined. For revisions to a proposal that was already substantially complete, judge whether another examination would help.

You can use `--resume` only for an examination started in your own session. If the previous session never finished its examination and one is still due, commission it here.

### What to put in the briefing

An examiner starts a fresh conversation without your pack or messages. The command supplies the root in words and Lean, the user conditions at launch, commands for the canon, search and Lean, and paths to guides. Your briefing supplies the context specific to this proposal.

Check `commands.updates` and the current sources behind the proposal. Pass on any applicable user instructions you received after launch. Distinguish them from your explanations. Give absolute paths for additional material.

**Peer.** Explain the problem, where the investigation stands and what the candidate proposes. For a submission, specify its scope and include the relevant context, such as the repair request, conflicting versions or operator material.

Identify the sources the examiner needs. Pass on the terms, full names of definitions and Lean statements you’ve found in the canon for this work. If the candidate uses different terminology, explain the connection. The examiner can use these terms in search questions and follow up on leads you missed.

Describe the claims without giving your verdict, suspicions or a list of checks to perform. The examiner can pursue any issue in your contribution. You and the official reviewer remain responsible for comparing the whole candidate with the original work.

**Organizer.** The examiner first studies the research independently and reports what an incoming researcher needs to understand. That account can reveal a gap in coverage even if every sentence in your proposal is accurate. Only after receiving the account does the command show the examiner your proposal and any briefing, in the same conversation.

Include a briefing if the examiner needs later user instructions or additional context for the proposal. The examiner receives it only at this second stage. Leave the examiner free to judge what deserves attention.

### Run the examination

Write any briefing outside `output/`. In `commands.examine`, replace `<file>` with the path to the briefing. If you’re an organizer submitting no briefing, remove both `--brief` and `<file>`.

Each new call without `--resume` creates a numbered folder under `work/examinations/` in this session. Keep the proposal unchanged until the examiner finishes. If the wait ends early, follow [Waiting, interruptions and retries](#waiting-interruptions-and-retries).

The command tries the models in `settings.adversarial_models` in order, each at its configured effort. The default is GPT-6.2-Sol at `xhigh`. If a model is blocked, fails to start, refuses or returns no final message, the command can try the next choice. As a last resort it tries your own model and effort in a fresh conversation, unless it already tried that combination. If no choice produces a report, the examination remains outstanding.

### Use the report

Read the full report. For an organizer’s proposal, read the examiner’s initial account too. Check updates again. If another publication intervened, compare what the examiner read with what’s in the canon now. Follow up directly with the sessions involved where that could prevent a misunderstanding.

Even a completed report can describe an unfinished check. Identify what the examiner saw and what you still need to establish. Check each finding at its source. Correct genuine defects, verify the corrections and keep work the evidence still supports. Explain unresolved issues and their grounds in the change or organization description.

If you revise the account of `q0`, check each revised claim against its sources and compare the account with its predecessor for lost qualifications or information.

Repeat the blind descent test for changed descriptions and prepare any revised change again. Decide whether substantial new work or a difficult remaining issue warrants another examination. The examiner has no veto. A separate reviewer will judge a peer’s candidate. An organizer’s proposal goes to publication without that further review.

## Official sub-reviews

As lead reviewer, obtain one report from `claude/claude-opus-5-5` and one from `codex/gpt-6.2-sol`. Use the effort recorded in `end_check.effort` in your `launch.json` for both. Every candidate and comprehensive review needs both reports in addition to your own examination, even if you use one of those models yourself.

### Brief both readers on the whole assignment

Give both readers the same complete briefing, whether you use your CLI’s built-in tool or `commands.subreview`. The command explains the reader’s role and assigns a working folder. The reader relies on you for the assignment, the sources and the commands. Give absolute paths and include all applicable user conditions, including those you received after launch. Leave out your provisional judgments and the other reader’s conclusions.

- **Candidate.** Identify the frozen copy, the peer’s folder, the originals and any repair request or reconciliation material. List the elements, proposals, resolutions and texts to examine, including module lines, earlier commentary and what each replacement would displace. Show how to inspect unpublished declarations in the frozen copy.
- **Comprehensive review.** State the purpose and name any elements the operator asked you to check. Describe each concern and both sides of any conflict. Identify the published proofs, questions and their histories. Ask both readers to trace the arguments back to their premises and see how other proofs use the results.

Give both readers the root in words and in Lean, or point them to those sections of your pack. Supply the paths to `context/roles/review.md` and [the canon guide](canon.md) in your session. Explain that the review guide addresses you as lead. The readers apply the same mathematical standards and return their own judgments to you.

Explain how to distinguish an implicit step the author has already justified from a missing argument, and a gap in the proof from a check the reader couldn’t complete. Give both acceptance settings and explain how the computation criterion applies to results established in the literature.

Point out complete Lean proofs. Ask each reader to identify the versions examined and distinguish a proposal from the published proof under the same name. Require a self-contained final message with a judgment on each item, the grounds, the precise location of each defect and what the reader reproduced, could not check or left unfinished.

### Give each reader the means to check the work

For native delegation, assign each reader a separate folder under your `work/`. With `commands.subreview`, the command assigns a numbered working folder inside the one you supply. Ask readers to work in English, keep their files in the assigned folder and run computations only from copies there. Each reader should leave the other’s work unopened.

Only you coordinate with other sessions, commission reports and write the official assessment. For a candidate offering a complete Lean proof, you run `commands.verify` yourself. A comprehensive review has no candidate to verify. In either review a sub-reviewer can compile a working copy through the broker.

Supply the complete canon and search commands with your session’s paths. Show how to run a search with forward slashes in paths and how to call `view` with the session path **before** the element name. Give the paths to your search answers. Ask each reader to read them in full, check the sources and search again when a new question arises or the answers leave a gap.

Give the names of relevant definitions and the Lean statements you’ve found in the canon. Ask both readers to use the canon’s terms, names and formulations in their questions wherever they can. If they don’t yet know the relevant terms, they can describe what they need and refine the question as they learn more.

Include the broker command, your session ID for builds, Lean conventions, paths to the imported library and relevant [Lean guidance](lean.md). Give the current list of allowed axioms and flag any uncertainty about which list is in force. Pass on the guidance in [Tools and working files](tools.md) on weighing computations and managing jobs. Ask each reader to keep the comparison of costs and alternatives in their own folder and return it with their findings.

### Obtain the reports

If your CLI’s native tool can start a fresh conversation with the required model and effort, give the reader the briefing and the path to their working folder. The reader’s final message is the report. Save it under your `work/` so a successor can read it even if the transcript is incomplete.

Otherwise, use `commands.subreview` from `input.json` for that model. Replace the three placeholders.

| Argument | Value |
|---|---|
| `--model <model>` | The full identifier above |
| `--folder <folder>` | A new or empty folder under `work/`, such as `work/sol` when running from your session folder |
| `--brief <file>` | The file containing the briefing, outside both sub-reviewers' folders |

Keep the default effort from `end_check.effort` in `launch.json`. The command runs only the model you name.

The reader works in a numbered subfolder. Look for `examination.json` and `report.md` directly in the folder you passed to `--folder`. The command records its status and the details of each attempt in `examination.json`. It saves the reader’s final message in `report.md`.

Check both reports against the frozen candidate or comprehensive assignment and any intervening publications. Verify the models, effort and coverage yourself. The command cannot ensure that you have both required readings of the entire assignment.

## Waiting, interruptions and retries

`commands.examine` and `commands.subreview` both wait for the result and can take hours. Allow the longest suitable shell timeout. In Claude, follow the output of the background command. In Codex, save the output and wait for the running command within the turn. You can work independently in the meantime. Check whether the command itself is still running before you retry.

On success, both commands print JSON with `ok: true`, the `examination` folder, `report` and `examiner`. For an organizer, `understanding` points to the first stage. Open the returned files and read them in full.

On exit 1, read `error` and any reasons listed in `tried`. If the provider gives a reset time, wait until then before retrying that model.

If a command stops before printing a result, check the top-level `status` in `examination.json`. For an advisory examination, look in `work/examinations/<number>/`. For an official sub-review, look in the folder you passed to `--folder`.

The command writes `report.md` before it records completion, so a report can survive an interrupted attempt. Check the briefing and recorded attempts. If the status is `completed`, read the report in the same folder. Otherwise, follow the recovery procedure below.

### Recover an advisory examination

First make sure the original command has ended. Recovery can stop an examiner process left behind by an interrupted command.

In `commands.examine`, replace `--brief <file>` with `--resume <number>`. If you omitted the briefing, append `--resume <number>`. Use the number of the folder under this session’s `work/examinations/`.

Resuming reuses the briefing and points to the same proposal folder. The files there may have changed. Check which version the examiner saw. If the revised work or a different briefing needs a fresh reading, start a new examination.

For a completed examination, `--resume` returns the existing result. After an interruption, the command tries to recover a report or continue the conversation. If the CLI never returned a conversation ID, it starts again on that model. If all choices failed, it retries from the first.

### Recover an official sub-review

Once the command has ended, repeat `commands.subreview` with the same folder, model and briefing to continue an interrupted call or retry a failed attempt in this session. A completed call returns the saved report. Use a new folder if you need to change the briefing or the completed report leaves part of the assignment unexamined.

If you’ve taken over from another reviewer, check the earlier reports against your assignment. For native delegation, look for the saved final message or recover it from the earlier conversation. For `commands.subreview`, open `examination.json` in the folder the earlier reviewer passed to `--folder`. If the status is `completed`, read `report.md` there. Commission any missing review in a fresh folder under your own `work/`.

If a native tool failed to return a report, recover or repeat that review with the required model and effort.

Whichever route you used, keep any completed report from the other reader. If you still lack either report, say which one and why in `work/report.md` and leave the assessment unfinished. A passing file check cannot supply the missing judgment.
