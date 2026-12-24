# Examinations in a fresh conversation

A peer or organizer commissions an **advisory examination** while the proposal can still change. A fresh reader may spot an unstated assumption, a discrepancy between a proof and its record or a result the proposal overlooks. The author investigates the objections and decides what to revise.

An **official review** judges a frozen candidate or investigates work already in the canon. The lead reviewer and two sub-reviewers each examine the entire assignment independently. The lead reviewer weighs the evidence and decides what others can rely on.

| Your role | What to obtain | How to obtain it |
|---|---|---|
| Peer | [An advisory examination](examinations.md#before-submitting-a-peer-or-organizer-proposal) of the candidate | `commands.examine` with a mathematical briefing |
| Organizer | An independent study of the research followed by an examination of the entire proposal | `commands.examine` with an optional briefing for the second stage |
| Lead reviewer | [Two official sub-reviews](examinations.md#official-sub-reviews) | For each report, use your CLI’s delegation tool if it can start a fresh conversation at the required effort. Otherwise, use `commands.subreview`. |

Both commands wait for a report. If the wait ends early, see [Waiting, interruptions and retries](#waiting-interruptions-and-retries).

## Before submitting a peer or organizer proposal

Every peer assignment needs an advisory examination, including intake, repair and reconciliation. An organizer needs one even when proposing no edits.

* **As a peer**, develop the mathematics, assemble the texts and make sure preparation succeeds before requesting the examination.
* **As an organizer**, follow [Organizer output](organizer-output.md#before-the-examination) for the proposal you intend to submit.

Before running `commands.examine`, check what the examiner will see. The command looks for a peer’s `change.json` or an organizer’s `organization.json`. It doesn’t check whether preparation succeeded or the proposal is complete. Your output needs a completed examination to pass the final check. You can still hand over unfinished work if the runner warns that the conversation is nearly full.

### When you continue a task

Check whether a session listed in `task.continues` or `task.previous_partial_sessions` completed an examination. In that session’s `work/examinations/<number>/` folder, look for `status: "completed"` in `examination.json` and read `report.md`. If you’re the organizer, also read `understanding.md` in the same numbered folder. It contains the examiner’s initial account of the research.

Check how the earlier session responded to the findings. See [Taking a task over](taking-over.md) for instructions on recovering the work.

A completed report from a session on either list counts for `commands.check`. Compare the proposal the examiner saw with the one you intend to submit. If the examiner saw only an early draft and the substance of the work came later, have the substantially complete proposal examined. If the proposal was already substantially complete, judge whether the revisions warrant another examination.

You can use `--resume` only for an examination you started in this session. If the previous session never finished its examination and one is still due, commission it here.

### What to put in the briefing

The examiner starts a fresh conversation without your pack or messages. The command supplies the root in words and in Lean, the user conditions in effect at launch, commands for the canon, search and Lean, and paths to the guides. Use your briefing to supply the context specific to this proposal.

Check `commands.updates` and the current sources behind the proposal. Pass on any applicable user instructions you received after launch. Keep those instructions distinct from your explanations. Give absolute paths for additional material.

**As a peer**, explain the problem, where the investigation stands and what the candidate proposes. For a submission, specify its scope and include the relevant context, such as the repair request, conflicting versions or material from the operator.

Identify the sources the examiner needs. Share the terms, full names of definitions and Lean statements you found in the canon for this work. If the candidate uses different terminology, explain how the terms correspond. The examiner can use the canon’s terms in search questions and follow up on leads you missed.

Describe the claims without including your verdict, your suspicions or a list of checks to perform. The examiner can pursue any issue in your contribution. You and the official reviewer remain responsible for comparing the whole candidate with the original work.

**For an organizer’s proposal**, the examiner first studies the research independently and reports what a new researcher needs to understand. That account can reveal an omission even if every sentence in your proposal is accurate.

If you received user instructions after launch that apply during the independent study, the examiner needs them before doing any work. Save them in a separate file under `work/` and append `--conditions <path>` to `commands.examine`. Give the scope of each instruction. Keep your proposal and your own judgments out of that file.

Later in the same conversation, the examiner sees your proposal and any briefing. Use the briefing for instructions specific to examining the proposal and for any additional context. Leave the examiner free to judge what deserves attention.

The examiner compares your account of the whole problem with the research and checks the rest of the proposal, including changes to the library, its descriptions and the questions.

### Run the examination

Write any briefing outside `output/`. In `commands.examine`, replace `<file>` with the path to the briefing. If you’re an organizer submitting no briefing, remove both `--brief` and `<file>`.

Each call without `--resume` creates a numbered folder under `work/examinations/` in this session. Leave the proposal unchanged until the examiner finishes. If the wait ends early, follow [Waiting, interruptions and retries](#waiting-interruptions-and-retries).

The command tries the models listed in `settings.adversarial_models` in order, each at its configured effort. The default is GPT-6.2-Sol at `xhigh`. If a model is blocked, fails to start, refuses or leaves no report, the command can try the next model.

As a last resort, the command tries your own model and effort in a fresh conversation, unless it already tried that combination. If none of the choices produces a report, you still need an examination.

### Use the report

Read the full report. For an organizer’s proposal, read the examiner’s initial account too. Check for updates again. If another publication intervened, compare what the examiner read with what’s in the canon now. Follow up directly with the sessions involved when doing so could prevent a misunderstanding.

Even a completed report can describe an unfinished check. Identify what the examiner saw and what you still need to establish. Check each finding at its source. Correct genuine defects, verify the corrections and keep work the evidence still supports. In the description of your change or organizational decision, explain any unresolved issues and the grounds for them.

If you revise the account of `q0`, check each revised claim against its sources. Compare the new account with the previous version to see whether you’ve lost any qualifications or information.

Decide whether substantial new work or a difficult remaining issue warrants another examination.

The examiner has no veto. A separate reviewer will judge a peer’s candidate. An organizer’s proposal goes to publication without that further review.

## Official sub-reviews

As lead reviewer, obtain one report from `claude/claude-opus-5-6` and one from `codex/gpt-6.3-astra`, both at `medium` effort. Every candidate review and every comprehensive review requires both reports in addition to your own examination, even if you use one of those models yourself.

If `commands.subreview` lists GPT-6.3-Astra as `unavailable` under `tried`, obtain the second report from `claude/claude-opus-5-6` at the same effort. Start a fresh conversation in a new folder. You still need two independent reports.

### Brief both readers on the whole assignment

Give both readers the same complete briefing, whether you use your CLI’s built-in tool or `commands.subreview`. The command explains the reader’s role and assigns a working folder. The reader relies on you for the assignment, the sources and the commands.

Give absolute paths. Include all applicable user conditions, including those you received after launch. Leave out your provisional judgments and the other reader’s conclusions.

- **For a candidate**, identify the frozen copy, the peer’s folder, the originals and any repair request or reconciliation material. List the elements, proposals, resolutions and texts to examine. Include module lines, earlier commentary and what each replacement would displace. Show how to inspect unpublished declarations in the frozen copy.
- **For a comprehensive review**, state the purpose and name any elements the operator asked you to check. Describe each concern and both sides of any conflict. Identify the published proofs, questions and their histories. Ask both readers to trace the arguments back to their premises and see how other proofs use the results.

Give both readers the root in words and in Lean, or point them to those sections of your pack. Supply the paths to `context/roles/review.md` and [the canon guide](canon.md) in your session. Explain that the review guide addresses you as the lead reviewer. The readers apply the same mathematical standards and return their own judgments to you.

Explain how to distinguish an implicit step the author has already justified from a missing argument. Also explain how to distinguish a gap in the proof from a check the reader couldn’t complete. Give both acceptance settings and explain how the computation criterion applies to results established in the literature.

Point out complete Lean proofs. Ask each reader to identify the versions they examined and distinguish a proposal from the published proof under the same name. Require a self-contained report. It must give a judgment on each item, the grounds for that judgment and the precise location of each defect. It must also say what the reader reproduced, couldn’t check or left unfinished.

### Give each reader the means to check the work

If you use native delegation, assign each reader a separate folder under your `work/`. If you use `commands.subreview`, the command assigns a numbered working folder inside the folder you supply. Ask readers to work in English, keep their files in the assigned folder and run computations only from copies there. Each reader should leave the other’s work unopened.

You alone coordinate with other sessions, commission reports and write the official assessment. If a candidate offers a complete Lean proof, run `commands.verify` yourself. A comprehensive review has no candidate to verify. In either kind of review, a sub-reviewer can compile a working copy through the broker.

Supply the full canon and search commands with your session’s paths. Show how to run a search using forward slashes in paths and how to call `view` with the session path **before** the element name. Give the paths to your search answers. Ask each reader to read them in full, check the sources and search again when a new question arises or the answers leave a gap.

Give the names of relevant definitions and the Lean statements you’ve found in the canon. Ask both readers to use the canon’s terms, names and formulations in their questions wherever possible. If they don’t yet know the relevant terms, they can describe what they need and refine the question as they learn more.

Include the broker command, your session ID for builds, Lean conventions, paths to the imported library and relevant [Lean guidance](lean.md). Give the current list of allowed axioms and flag any uncertainty about which list is in force.

Pass on the guidance in [Tools and working files](tools.md) on weighing computations and managing jobs. Ask each reader to keep their comparison of costs and alternatives in their own folder and return it with their findings.

### Obtain the reports

If your CLI’s native tool can start a fresh conversation with the required model and effort, give the reader the briefing and the path to their working folder. Ask for the report in the final message. Make that request outside the shared briefing, since `commands.subreview` asks its reader to write a file. Save the report under your `work/` so a successor can read it even if the transcript is incomplete.

Otherwise, use `commands.subreview` from `input.json` for that report. Replace the four placeholders as shown below.

| Argument | Value |
|---|---|
| `--model <model>` | The full identifier above |
| `--effort <effort>` | The effort required above for that model |
| `--folder <folder>` | A new or empty folder under `work/`, such as `work/opus` when running from your session folder |
| `--brief <file>` | The file containing the briefing, outside both sub-reviewers’ folders |

The command runs only the model you name, at the effort you give.

The command tells the reader to write `report.md` in a numbered subfolder. When the reader finishes, the command copies the report to the folder you passed to `--folder`. Look for the results there. The command records its status and the details of each attempt in `examination.json`.

Check both reports against the frozen candidate or comprehensive assignment and any intervening publications. Verify the models, effort and coverage yourself. The command can’t ensure that both readers examined the entire assignment.

## Waiting, interruptions and retries

Both `commands.examine` and `commands.subreview` wait for the result and can take hours. Allow the longest suitable shell timeout. In Claude, follow the output of the background command. In Codex, save the output and wait for the running command during the same turn. You can work independently in the meantime. Check whether the command itself is still running before you retry.

After a reader’s turn ends, the command resumes the conversation once to ask whether the report is written. A reader who forgot can still write it then. An organizer’s examiner is asked after each stage. If there’s still no file, the attempt fails, even if the reader gave the findings in a message. If a report looks incomplete, look for the rest in the attempt’s `turns/` folder.

On success, both commands print JSON with `ok: true`, the `examination` folder, `report` and `examiner`. For an organizer, `understanding` points to the first stage. Open the returned files and read them in full.

If the command exits with code 1, read `error` and any reasons listed in `tried`. If the provider gives a reset time, wait until then before retrying that model.

If a command stops before printing a result, check the top-level `status` in `examination.json`. For an advisory examination, look in `work/examinations/<number>/`. For an official sub-review, look in the folder you passed to `--folder`.

The command copies `report.md` beside `examination.json` before recording completion, so you may find a report there even after an interruption. The reader’s own copy in the numbered folder may still be a draft. Check the briefing and the recorded attempts. If the status is `completed`, read the report in the same folder. Otherwise, follow the recovery procedure below.

If a completed examination has a missing, empty or unreadable report, look for the reader’s own copy in the successful attempt’s numbered folder. For an organizer, check `understanding.md` as well. If a copy is missing there too, check the final messages under `turns/` in the same folder. Preserve the original files. If the required texts are unavailable, request a new examination. For an advisory examination, omit `--resume`. For an official sub-review, use a new folder and the same required model.

### Recover an advisory examination

First make sure the original command has ended. Recovery can stop an examiner process left behind by an interrupted command.

Remove `--brief` and `--conditions` and their file paths from `commands.examine` if present. Append `--resume <number>` using the number of the folder under this session’s `work/examinations/`.

The command reuses the original conditions and briefing and points to the same proposal folder. The files there may have changed. Check which version the examiner saw. Start a new examination if you need to pass on new instructions or a different briefing, or if the revised work needs a fresh reading.

For a completed examination, `--resume` returns the existing result. After an interruption, the command tries to recover a report or continue the conversation. If the CLI never returned a conversation ID, the command starts again on that model. If every choice failed, it starts over with the first.

### Recover an official sub-review

**In the same session**, wait until the original command has ended. Repeat `commands.subreview` with the same folder, model and briefing to continue an interrupted call or retry a failed one. A completed call returns the saved report. A sub-review continued in its folder keeps the effort it began with, whatever the repeated command says. Use a new folder if you need to change the briefing or the effort, or if the completed report leaves part of the assignment unexamined.

**If you’ve taken over from another reviewer**, check the earlier reports against your assignment. For native delegation, look for the saved final message or recover it from the earlier conversation. For `commands.subreview`, open `examination.json` in the folder the earlier reviewer passed to `--folder`. If the status is `completed`, read `report.md` there. Commission any missing review in a fresh folder under your own `work/`.

If a native tool failed to return a report, recover or repeat that review with the required model and effort. Whichever method you use, keep any completed report from the other reader.

If either report remains unavailable, say which one is missing and why in `work/report.md`. Leave the assessment unfinished even if the files would pass the check.
