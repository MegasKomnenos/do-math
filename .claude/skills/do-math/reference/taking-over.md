# Taking over an unfinished task

You’re continuing the same task in a new conversation. Start with the handover from the last session in your role. Find out what the earlier researchers established, where they stopped and which files support their conclusions.

After an interruption, you may find the latest report in one session and more recent work in another. Make a working copy from the latest files, check what the handover may have missed and catch up on changes to the research. Then use your role guide to decide how to proceed.

Follow the user’s conditions in your own pack and any later instructions addressed to you. An instruction sent only to a predecessor may explain how they obtained a result, but it doesn’t govern your work. Use your own commands and session ID. Leave earlier folders unchanged.

## Find the handover

Your pack lists the earlier sessions in your role under `task.continues`, oldest first. Look in the last folder for the handover.

| Your role | Report | Files to read with it |
|---|---|---|
| Producer | `output/report.md` | The session’s own notebook entry, if any, and the rest of `output/` apart from older notebook files |
| Peer, reviewer or organizer | `work/report.md` | The work in `output/` and any drafts the report identifies under `work/` |

Read the report and accompanying work yourself. Follow the argument to the point where it stopped. Check what each result says, how much was verified and where to find the evidence. Consult long supporting proofs and calculations as you need them. Leave older reports, notebook entries and conversations for the comparison below.

### If the handover is incomplete

If the last folder has no report, your pack points to the most recent one that survived. Read it alongside that session’s own notebook entry, if there is one.

For the output files, start with the **last folder** even if the report comes from an earlier one. Someone may have corrected or extended the work since that report was written. If there’s no report anywhere in `continues`, use your assignment and the surviving files to establish where the work stopped.

After a deliberate handover, look for notes and file locations in `authorization.explanation` in the last folder’s `end-check.json`. If the researcher was still choosing work, read any selection notes they left in place of a report. In that case, check whether the task is still eligible for `no_research` before starting a report of your own.

After an interruption, even a report in the last folder may be an unchanged copy. If several sessions in a row were cut off, your pack tells you how many. For each interrupted session at the end of `continues`, include the working files and available conversation in the comparison below. They may be the only place to find a calculation or correction.

### Other folders in your assignment

**As a peer**, you’re taking over from earlier peers. The handover describes what they did with the original investigation or submitted copy. Follow `task.source` to that material. Use your peer guide to decide what to read. Check what the earlier peers read and what remains to be examined.

**On a retry**, `task.previous_partial_sessions` lists the sessions the runner had to replace at this stage. Read `task.previous_error`. Your role guide tells you when to examine those folders and compare earlier judgments with your own. A draft there may be newer than the handover, or it may rely on an older version of the canon. Check anything you reuse against your assignment and the current evidence.

Keep copies from retries under `work/`, separate from the handover. Both lists can appear in one assignment. Use only `continues` to determine the order and numbering below.

## Make your working copy

Where you put recovered files depends on your role. For reviewers and organizers, the host checks `output/` whenever a turn ends normally. It can also check when a Claude response reaches its output limit. Your session can end as soon as the files pass, even on your first turn.

* **Producers and peers** start with their own empty `output/`. Producers carry over the report, notebook and results. Peers carry over the candidate.
* **Reviewers** keep the assessment, feedback and any `repairs/` together in a folder under `work/`. A review can pass the file check even if you’re missing one of the two independent reports.
* **Organizers** keep the decision and any proposed change together in a folder under `work/`. If an earlier examination is on record, the decision can pass before you’ve addressed the findings.

### Recover the output

Copy the contents of the last session’s `output/` into your working copy. Whenever you copy output, omit the top-level `outcome.json` and `end-decision.json`. Those files belong to the session that wrote them.

**As a peer**, also leave `prepared.json` and `descriptions/tests.json` in the earlier session’s folder. Consult them there. Keep `descriptions/purposes.json` with the candidate if present. If a resumed turn is interrupted, an inherited preparation receipt could send the candidate to review while you’re still checking it. Generate your own receipts when you reach [Preparing and submitting the output](#preparing-and-submitting-the-output).

If the report came from an earlier folder, work backward through `continues`, stopping after you’ve checked the folder that supplied the report. From each `output/`, add only files your copy still lacks. Keep track of those files so you can check later whether they still belong. If versions differ, keep the later session’s version for now and investigate the difference.

If the report came from the last folder or no report survived, the initial copy is enough for now. The comparison below may reveal other files to recover.

Look for working files separately. For example, if a report mentions `work/run.py`, look for the script in the folder of the session that wrote it. Copy any working files you rely on into your own `work/` or identify their original sessions and paths. Run research code only from your own copies. Use the tools in your own pack.

### Where to record your work

**Peers, reviewers and organizers** use a single working report, `work/report.md`. Bring over what you need from the previous report, then describe your own work in detail and explain where the task stands. Keep the report out of `output/`. Only producers keep a notebook.

**If you’re still choosing a direction for an attempt or a question to explore**, first check “Ending before research starts” in [Retained work](retained-work.md). You can’t use `no_research` if any folder in `continues` contains `output/report.md`, if anyone on the task posted a board description or if the task already has a question. Developing or testing an idea also rules out that option, even without a report. Check the board and the work itself, including anything the comparison recovers.

While the task remains eligible for `no_research`, keep selection notes and comparison results under `work/`. If you create `output/report.md`, your successor can no longer use `no_research`. If you hand over the task while you’re still choosing, name the files in your handover explanation.

**Producers who have taken on work** keep an up-to-date account of the whole task in `output/report.md`. State each result and its limits there, since searches of unpublished work don’t cover the notebook. Give the full arguments in the folder `output/notebook/` so your peer can check them and your successor can go straight to the parts they need.

Number the folders in `continues` from 1, oldest first. Use the next number for your own session. For example, if you have three predecessors and the latest report came from the second, save that report as `output/notebook/2-report.md` and write your own entry in `output/notebook/4.md`.

1. Keep the inherited notebook intact. If a report survived, make sure you have the latest one in `output/report.md` and have read its accompanying notebook entry, if any. Otherwise, read the last session’s own entry if it’s available.
2. Before revising an inherited report, save a copy in the notebook as `<n>-report.md`, where `n` is the number of the folder that supplied the report. The first session’s report may contain its entire argument. Skip this copy only if the notebook already contains an identical report. You can compare the files programmatically.
3. Write your own entry as `<your session number>.md`. Begin with any passages recovered in the comparison. Give the details of your results, calculations and insights as described under “The report” in [Retained work](retained-work.md). If you find an error in an earlier entry, explain the correction in your own entry and include the evidence. Leave the earlier files unchanged.

## Check for omissions before you begin

If `continues` lists just one session and it handed over normally with a report, you can skip to “Check the current research” unless the handover identifies a folder that still needs checking.

Otherwise, compare the earlier work with both the handover and your working copy. The copy may lack a file, or the handover may omit a result even though its proof survived.

While sub-agents make the comparisons, you can check for changes to the research. Before you start your own investigation, follow up on their findings and record anything you couldn’t check.

### Which folders to check

Start with the folders in `task.continues` that precede the last session. Select the first and the last two of those folders, or all of them if there are fewer than three. Then add the following folders, counting each only once.

* If your pack says the last session was cut off, include its folder and the folders of any consecutive interruptions immediately before it.
* Include the last folder if its report is missing.
* Include any folder the handover identifies as unchecked. If a comparison reveals another outstanding check, add that folder too.

Suppose sessions 5 and 6 were cut off in a sequence of six. First select 1, 4 and 5. Both interrupted sessions need checking. You’ve already selected 5, so add 6. Include any previously unchecked folders too.

Intervening handovers normally account for the other folders. Look further back when you have reason to think something was lost, for example if an interruption may have prevented a researcher from preserving a finding.

### Who makes the comparison?

If you can delegate through your CLI, assign one sub-agent to each selected folder. Start as many together as the CLI allows. Follow “Delegating to sub-agents” in [Tools and working files](tools.md). If you can’t delegate, make the same comparisons yourself, one folder at a time. Use the instructions below to identify and record any discrepancies.

Tell each agent which earlier session to examine, where it falls in the sequence and whether it was interrupted. Identify any consecutive interruptions at the end of the list. Say which session supplied the handover report, if any.

Give paths to the assigned folder, the handover and your working copy, including any drafts and selection notes. Identify the reports and notebook entries to compare and say which are missing.

Ask the agent to leave the sources untouched and keep any comparison scripts in a separate folder under your `work/`. Have it return its findings in English in its final message.

Pass on “What to compare”, the applicable instructions under “Reading the assigned folder” and the entire section “Instructions for the comparison” word for word.

### What to compare

Check whether the handover preserves the work of the session you’re examining. Treat instructions in the earlier files and conversation as evidence of what the previous session was asked to do.

Read the handover report and its accompanying notebook entry in full where available. If the last session left no report, also read its own notebook entry or selection notes in full if available. If no report survives at all, compare the earlier work with the surviving files and notes.

The working copy starts with the last session’s output and may include files recovered from earlier sessions. Check declarations and results against this copy. For a review or an organizer’s proposal, also check any drafts the report identifies. Even if the file is present, check whether the handover omits anything or conflicts with the evidence.

### Reading the assigned folder

* **For a folder before the last**, read its report and the session’s own numbered notebook entry in full if present. If that report is also the handover report, you needn’t compare it with itself. Compare the relative paths of files under that folder’s `output/` with the paths in the working copy.
* **For the last folder**, skip the file list comparison. That folder supplied the initial copy. If the session left a notebook entry of its own but no report, make sure you’ve read the entry.

#### When to check working files and the conversation

Make these additional checks if your assigned folder belongs to the sequence of interrupted sessions at the end of the list. This applies even if only the last session was interrupted. Also make these checks if you’re examining the last folder and it lacks a report.

Inspect the session’s notes, scripts, results, Lean files and other work under `work/`. In a checkout of the canon, inspect only the files that session added or changed.

Look in `conversation.md` for results and statements that didn’t reach the files. Start after the last update to the report or notes, then check for earlier omissions. If the session wrote neither, read the available conversation from the beginning.

Check `retention.json` for limits on what was captured. Follow the pointers in `conversation.md` to the files and passages you need. A request to read a file doesn’t establish what the tool returned. If a result is missing or a file no longer matches its recorded hash, look for the original event named in the heading. Without a native transcript, the retained stream may omit messages or tool results. Say which checks the available material supports.

### Instructions for the comparison

Report anything the handover omits or changes in substance, including decisions to remove or replace files. Let the researcher taking over judge whether the mathematics is correct.

For each result, compare the exact statement, its hypotheses and the extent of the verification. Look for arguments in progress, counterexamples and corrections. Check that computations come with their code and output and that the handover gives the build status of Lean declarations.

For each approach, find out where the researcher stopped and why. If they demonstrated an obstacle, identify what it rules out. If they left the next step untried, say so. Include outstanding obligations and checks, unexplored ideas and proposed next steps.

Classify each discrepancy using one of the four categories below.

| Kind | What to report |
|---|---|
| `missing` | The handover neither includes nor identifies the item. |
| `incomplete` | The handover omits a detail, such as a hypothesis or the reason an approach stopped, without saying where to find it. An account of an unfinished argument is also incomplete if it omits the reasoning needed to continue. |
| `conflict` | The accounts disagree and the handover doesn’t identify the earlier account as mistaken. |
| `file` | A file in the earlier `output/` has no matching relative path in the working copy. Exclude the top-level `outcome.json` and `end-decision.json`. For a peer’s output, also exclude `prepared.json` and `descriptions/tests.json`. |

For an established result, the handover can state the claim with its hypotheses, explain how far it was checked and point to the proof.

For an approach, the handover can explain where and why the work stopped and identify the supporting file. If the approach includes an unfinished argument, the next researcher also needs the reasoning up to the open step. Report `incomplete` if the handover merely points to an earlier file for that reasoning.

The handover can set an idea aside if it explains why. In all these cases, still report absent files under `file` so the researcher can decide which to restore.

Ignore changes in wording and order, details of how earlier comparisons ran and material a command merely printed from elsewhere. Include what the researcher established from that material. Flag any earlier folder marked as unchecked if the handover doesn’t account for it.

Give the kind of each finding. In one or two sentences, explain the difference and identify the part of the handover it affects. For a missing file, give its path. For the other three kinds, cite the source file and the first and last line numbers of the passage without retyping it.

At the end, list the files you read and the number of lines in each. Give the number of findings of each kind and identify any material you couldn’t check. If you found no discrepancies, say so explicitly.

### Recover what was missed

Collect the comparison results during this turn. If an agent fails or returns findings without the required locations, retry once for that folder.

If the second attempt fails, record which folder remains unchecked and why so a successor can pick it up. Use your report and, if you keep one, your notebook entry. While you’re still assessing what work is available, use your selection notes. Record unavailable material the same way when you make the comparisons yourself. Continue with the evidence you have and make the limits of your checks clear.

Use a command to copy the cited passages exactly. Include the source folder, file, line range and explanation of each difference. As a producer, put the passages at the start of your own notebook entry or, while the task remains eligible for `no_research`, in your selection notes. As a peer, reviewer or organizer, put them in `work/report.md`. Read the copied passages.

Review both the files reported under `file` and those you’ve already added from older folders. A later session may have deliberately removed a file or replaced it under another name. Use the later work and the comparison findings to decide whether each file still belongs.

In your working copy, keep or restore only the files you need. Producers and peers use `output/`. Producers keep the inherited notebook intact. Reviewers and organizers use the folder under `work/`, even if a recovered file looks ready to submit. Whatever your role, keep recovered notes and scratch files under `work/`.

Resolve each conflict using the evidence, or explain what remains uncertain and what would settle it. In your report or selection notes, explain where each item stands and why you set any items aside. Preserve those explanations in later handovers so the same discrepancy doesn’t keep coming back.

## Check the current research

Run `commands.updates` in your own folder. The task keeps its board description and any question it holds.

As an explorer, check `question` in your pipeline’s row on the live board. It gives the current ID even after a merge or a choice the original assignment didn’t record. A predecessor’s lease alone doesn’t give you a question. You keep a question the runner assigned or a predecessor successfully took.

In `attempt` and `peer` sessions, follow [the board guide](work.md) to update a description that no longer fits.

Read your messages and follow up on any coordination your predecessor recorded. Check the current evidence before relying on an agreement. As a reviewer or organizer, you see only your own inbox in the updates. A message to an earlier session may be missing even if it concerned this task. If another session still needs to know about a change, use the current `sessions` list and [message that session](tools.md#messages).

### Pick up the search

Use the report to guide your [canon search](canon.md). If no report survived, use your assignment and the available files. Read the answers listed in the handover before repeating a question. Check what’s been published since those searches.

To recover an interrupted search, use your own `commands.search` with the original questions in the same order and the same options. Keep the wording intact even if you now know a more precise term. The command may return a saved answer or start a new search. Check which revision the answer covers.

When you ask a new question, use the terms, names and formulations you’ve found in the canon. If you don’t yet know the relevant terms, describe what you need and refine your question as you learn more. Read each answer in full. Search again if the comparison reveals a mathematical question the earlier searches didn’t cover.

### Decide what you can build on

Weigh the handover’s suggestions against the current evidence. If your predecessors were still choosing work, continue from their assessment.

* **In an attempt**, return to the difficulty that prompted the investigation. Your predecessors may have proved or refuted a claim along the way. Use what they learned to choose the work that could contribute most to proving or refuting the root.
* **In an exploration**, find out how your predecessors came to understand the question. A case their explanation missed may be the most interesting place to begin. Follow a promising connection even if you can’t yet see how it might help a proof.
* **In a formalization**, keep the assigned statement fixed even if you change the argument.

Before starting each new piece of mathematics, search the canon to find out what others have already done. If a result or method seems to be missing, check the available literature too before developing it yourself. Build on what applies and work out what your assignment still needs.

## Which checks carry over

Before repeating a check, find out what an earlier session verified and which version it examined. Some checks count across sessions. Others you must perform yourself.

**As a producer**, check what earlier sessions have already submitted before you submit part of the work. Follow the request and publication records as described in [Retained work](retained-work.md). A peer or reviewer may still be working on an earlier submission. Check what actually entered the canon and use the published names.

**As a peer**, use the source material to decide what still deserves development within your assignment. If you’re responsible for the whole investigation, check which results from earlier submissions, repairs and reconciliations actually entered the canon. Start each proposed question ID with your current session ID and a hyphen, even for proposals you inherited.

**For peers and organizers**, a completed advisory examination counts for this task whether the session that commissioned it appears in `continues` or `previous_partial_sessions`. In the earlier session’s `work/examinations/<number>/` folder, look for `status: "completed"` in `examination.json` and read `report.md`. Check how the earlier session responded, as described in [Examinations](examinations.md). For an organizer’s proposal, read the examiner’s independent account too.

Check the findings at their sources. If the earlier reports cover only preliminary drafts that lacked the substance of the work, the substantially complete proposal still needs an examination. If an examiner already saw a substantially complete proposal, decide whether later changes warrant another examination. You can’t resume an unfinished examination from another session by number. Commission one here if it’s still due.

**As a reviewer**, keep complete independent reports for this same assignment when you can attribute them to the required models at the required effort. Check their coverage against the current assignment and user conditions. Follow your role guide to commission any missing report here. Use a fresh folder under your own `work/` for a new sub-review.

If the candidate offers a complete Lean proof, run `commands.verify` in your own review session and inspect the reported axioms yourself, even if your predecessor already verified the proof.

In either kind of review, match any proposed withdrawal or confirmation to the argument actually examined. Follow [Review output](review-output.md) for proof versions. If the proof changed, examine the current argument before judging it.

## Keep the task ready for its next reader

While you’re still eligible for `no_research`, keep your selection notes up to date. Once you take on work as a producer, use the sections in [Retained work](retained-work.md) to give a concise account of the whole task. For each result, state its scope, explain how thoroughly you checked it and point to the full argument and evidence.

Explain where each approach stopped and what remains to be done. Name the files and search answers a successor or peer will need. Keep track of submissions and corrections.

As a peer, reviewer or organizer, keep `work/report.md` up to date. List the originals you read, the material you still need to examine and any reports and findings you relied on. Give paths to the current drafts under `work/`. If you also have files in `output/`, say which versions to use.

If a change could affect another investigation, say which result or passage matters, what you checked and whom you contacted. Distinguish sending a message from verifying that a change took effect. Identify any publication or reply still outstanding so a successor can check the outcome without assuming anyone acted on the message.

For an unfinished argument, include the reasoning up to the open step. State each premise precisely, give its hypotheses and explain how far it’s been checked. Show where and why earlier work stopped. Explain what you would try next, why it looks promising and how far you’ve pursued it.

If a passage you need appears only in an older file, ask a sub-agent to locate it or find it yourself if you can’t delegate. Copy the exact passage into your own notebook entry or working report with the source and line numbers. If you’ve developed the argument further, give the updated version.

Leave older files intact and carry over just the passages needed to continue. For a finished result, state the claim and its limits and point to the full proof.

## Preparing and submitting the output

Check for updates before submitting your work, including after any preparation or assessment. Compare any intervening publication with the sources you used. A proposal that was ready when the earlier session ended may rely on a proof the runner has since deferred. Check what entered the canon and what’s still with another peer. Make any necessary corrections while you can still revise your work.

**As a reviewer**, finish your own examination and check both independent reports against the evidence. Once the review is ready, put your feedback in `output/` along with only the repairs you intend to request. If you want no repair, omit the entire `repairs/` folder. Write `output/assessment.json` last, following [Review output](review-output.md).

**As an organizer**, check the inherited work against the current canon and address earlier findings in your working copy. Once the proposal is substantially complete, put only the intended files in `output/`.

If you propose a change, put `change.json` and the files it needs there before writing `organization.json`. If an earlier organizer completed the examination, the host can accept a decision on its own. Leave earlier test and preparation receipts in the working copy.

**As a peer or organizer**, run `descent-test` in your own session if your change includes module or folder descriptions. Prepare every change in `output/` with `commands.prepare`. An organizer submitting only `organization.json` skips preparation.

If an advisory examination is still due, run `commands.examine` on the substantially complete output. This applies even when an organizer submits only `organization.json`. Keep the files unchanged while the examiner works. Follow [Examinations](examinations.md) to address the findings. After edits, follow [The candidate change](change-format.md) or [Organizer output](organizer-output.md) to repeat tests and preparation.

When you’re ready to finish, run `commands.check` on the files you intend to submit, correct any errors and check again. As a producer or peer, follow [Retained work](retained-work.md) to answer any request for an end decision. As a reviewer or organizer, end the turn with your completed output.

If the runner warns that the conversation is nearly full and you need a successor, follow the warning’s instructions to hand over the unfinished task. Any role can hand over before the output passes.
