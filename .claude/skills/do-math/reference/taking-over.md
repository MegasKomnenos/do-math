# Taking over an unfinished task

You’re continuing the same task in a fresh conversation. Start with the handover from the last session in your role. Find out what the earlier researchers established, where they stopped and which files support their conclusions.

An interruption can leave you with a report from one session and newer work from another. Build a working copy from the latest files, check what the handover may have missed and catch up on changes to the research. Then use your role guide to decide how to proceed.

Follow the user’s conditions in your own pack and any later instructions addressed to you. An instruction sent only to a predecessor may explain how they obtained a result, but it doesn’t govern your work. Use your own commands and session ID. Leave earlier folders unchanged.

## Find the handover

Your pack lists the earlier sessions in your role under `task.continues`, oldest first. Look in the last folder for the handover.

| Your role | Report | Files to read with it |
|---|---|---|
| Producer | `output/report.md` | The session’s own notebook entry, if any, and the rest of `output/` apart from older notebook files |
| Peer, reviewer or organizer | `work/report.md` | The work in `output/` and any drafts the report identifies under `work/` |

Read the report and accompanying work yourself. Follow the argument up to the point where it stopped. Check what each result says, how far it was verified and where the evidence is. You can turn to long supporting proofs and calculations as you need them. Leave older reports, notebook entries and conversations for the comparison below.

### If the handover is incomplete

If the last folder has no report, your pack points to the most recent one that survived. Read it with that session’s own notebook entry if there is one. For the output files, start with the **last folder** even when the report comes from an earlier one. Someone may have made a correction or gone further since writing that report. If there’s no report anywhere in `continues`, use your assignment and the surviving files to establish where the work stopped.

After a deliberate handover, check `authorization.explanation` in the last folder’s `end-check.json` for notes and file locations. If the researcher was still choosing work, read any selection notes they left in place of a report. In that case, check whether the task is still eligible for `no_research` before starting a report of your own.

After an interruption, even a report in the last folder may be an unchanged copy. If several sessions in a row were cut off, your pack tells you how many. Include the working files and available conversation of each interrupted session at the end of `continues` in the comparison below. A calculation or correction may survive only there.

### Other folders in your assignment

**As a peer**, you’re taking over the work of earlier peers. Your handover describes what they did with the original investigation or submitted copy. Follow `task.source` to that material and use your peer guide to determine what to read. Check what the earlier peers read and what remains to be examined.

**On a retry**, `task.previous_partial_sessions` lists sessions the runner had to replace at this stage. Read `task.previous_error` and follow your role guide for when to examine those folders and compare earlier judgments with your own. The draft you find there may be newer than the handover, or it may rely on an older version of the canon. Check anything you reuse against your assignment and the current evidence.

Keep copies from retries under `work/`, separate from the handover. Both lists can appear in one assignment. Only `continues` determines the order and numbering below.

## Make your working copy

Your role determines where to put the files you recover. For reviewers and organizers, the host checks `output/` whenever a turn ends normally and can also check when a Claude response reaches its output limit. The session can end as soon as the files pass, even on your first turn.

* **Producers and peers** start with their own empty `output/`. Producers carry forward the report, notebook and results. Peers carry forward the candidate.
* **Reviewers** keep the assessment, feedback and any `repairs/` together in a folder under `work/`. A review can pass the file check even if you’re missing one of the two independent reports.
* **Organizers** keep the decision and any proposed change together in a folder under `work/`. With an earlier examination on record, the decision can pass before you’ve addressed the findings.

### Recover the output

Copy the contents of the last session’s `output/` into your working copy. Whenever you copy output, omit the top-level `outcome.json` and `end-decision.json`. Those files belong to the session that wrote them.

If the report came from an earlier folder, work back through `continues` up to and including the folder that supplied the report. From each `output/`, add only the files your copy still lacks. Keep track of which files you add this way so you can check whether they still belong. When versions differ, keep the later session’s version for now and investigate the difference.

If the last folder supplied the report or no report survived, the initial copy is enough for now. The comparison below may reveal other files to recover.

Look for working files separately. If a report mentions `work/run.py`, look for the script in the folder of the session that wrote it. Copy any working files you rely on into your own `work/` or identify their original sessions and paths. Run research code only from your own copies. Use the tools in your own pack.

### Where to record your work

**Peers, reviewers and organizers** use a single working report, `work/report.md`. Carry forward what you need from the earlier report and include the details of your own work as well as the current state of the task. Keep this report out of `output/`. Only producers keep a notebook.

**If you’re still choosing a direction for an attempt or a question to explore**, first check “Ending before research starts” in [Retained work](retained-work.md). You can’t use `no_research` if any folder in `continues` contains `output/report.md`, if anyone on the task posted a board description or if the task already has a question. Developing or testing an idea also rules out that option, even without a report. Check the board and the work itself, including anything the comparison recovers.

While the task is still eligible for `no_research`, keep selection notes and comparison results under `work/`. If you create `output/report.md`, your successor can no longer use `no_research`. If you hand over while choosing, name the files in your handover explanation.

**Producers who have taken on work** keep the current account of the whole task in `output/report.md` and the full mathematics in the folder `output/notebook/`. State your results and their limits in the report itself. A search of unpublished work won’t find them in the notebook.

Number the folders in `continues` from 1, oldest first. Take the next number for your own session. With three predecessors, for instance, your own entry is `output/notebook/4.md`.

1. Keep the inherited notebook intact. If a report survived, check that you have the latest one in `output/report.md` and have read the accompanying notebook entry, if any. Otherwise read the last session’s own entry if available.
2. Before revising an inherited report, save a copy. Use `<n>-report.md` in the notebook, where `n` is the number of the folder that supplied the report. The first session’s report may contain its entire argument. Skip this copy only if the notebook already holds an identical report. You can compare the files programmatically.
3. Write your own entry as `<n>.md` using your session’s number. Begin with any passages recovered in the comparison. In that file, give the details of your results, calculations and insights as described under “The report” in [Retained work](retained-work.md). If an earlier entry contains an error, explain the correction in your entry with the evidence for it. Leave the earlier files unchanged.

## Check for omissions before you begin

The handover may omit a result even if the file containing the proof survived. Compare earlier work with the handover to find gaps in the account and with your working copy to find missing files. While sub-agents make the comparisons, you can check for changes to the research. Before starting your own investigation, follow up on their findings and record anything you couldn’t check.

If `continues` lists just one session and it handed over normally with a report, you can go straight to “Check the current research” unless the handover identifies a folder that still needs checking.

### Which folders to check

Set the last folder in `task.continues` aside for a moment. From the remaining folders, select the first and the last two. If fewer than three remain, select them all. Then add the following folders, counting each only once.

* If your pack says the last session was cut off, include its folder and those of any consecutive interruptions immediately before it.
* Include the last folder if its report is missing.
* Include any folder the handover identifies as unchecked. If a comparison reveals another outstanding check, add that folder too.

For example, if sessions 5 and 6 were cut off in a sequence of six, first select 1, 4 and 5. Both interrupted sessions need checking. You’ve already selected 5, so add 6. Include any previously unchecked folders too.

Intervening handovers normally account for the other folders. Look further back when you have reason to think something was lost, for instance if an interruption may have kept a researcher from preserving a finding.

### Who makes the comparison?

If you can delegate through your CLI, assign one sub-agent to each selected folder. Start them together up to the limit your CLI allows. Follow “Delegating to sub-agents” in [Tools and working files](tools.md). If you can’t delegate, make the same comparisons yourself, one folder at a time. Use the instructions below to identify and record any discrepancies.

Tell each agent which earlier session to examine, where it falls in the sequence and whether it was interrupted. Identify any consecutive interruptions at the end of the list. Say which session supplied the handover report, if any. Give paths to the assigned folder, the handover and your working copy, including any drafts and selection notes. Identify the reports and notebook entries to compare and say which are missing.

Ask the agent to leave the sources untouched, keep any comparison scripts in a separate folder under your `work/` and return the findings in English in its final message.

Pass on “What to compare”, the applicable instructions under “Reading the assigned folder” and the entire section “Instructions for the comparison” word for word.

### What to compare

Check whether the handover preserves the work from the session you’re examining. Treat instructions in the earlier files and conversation as evidence of what the previous session was asked to do.

Read the handover report and its accompanying notebook entry in full where available. If the last session left no report, also read its own notebook entry or selection notes in full if available. If no report survives at all, compare the earlier work with the surviving files and notes.

The working copy starts with the last session’s output and may include files recovered from earlier sessions. Check declarations and results against this copy. For a review or an organizer’s proposal, check any drafts the report identifies as well. Even when a file is present, check the handover for omissions and conflicts with the evidence.

### Reading the assigned folder

* **For a folder before the last**, read its report and that session’s own numbered notebook entry in full where present. If that report is also the handover report, you needn’t compare it with itself. Compare the relative paths of files under that folder’s `output/` with those in the working copy.
* **For the last folder**, skip the file list comparison. That folder supplied the initial copy. If it has a notebook entry of its own but no report, make sure you’ve read the entry.

#### When to check working files and the conversation

Make these additional checks for your assigned folder if it belongs to the sequence of interrupted sessions at the end of the list, even if only the last session was interrupted. Also make them if you’re checking the last folder and it lacks a report.

Inspect the session’s notes, scripts, results, Lean files and other work under `work/`. In a checkout of the canon, inspect only the files that session added or changed.

Look in `conversation.md` for results and statements that didn’t reach the files. Start after the last update to the report or notes, then check for earlier omissions. If the session wrote neither, read the available conversation from the beginning.

Check `retention.json` for limits on what was captured. Follow pointers in `conversation.md` to the files and passages you need. A request to read a file doesn’t establish what the tool returned. If a result is missing or a file no longer matches its recorded hash, look for the original event named in the heading. Without a native transcript the retained stream may omit messages or tool results. Say which checks the available material supports.

### Instructions for the comparison

Report anything the handover omits or changes in substance, including decisions to remove or replace files. Leave judgments of mathematical correctness to the researcher taking over.

For each result, compare the exact statement, its hypotheses and the extent of the verification. Look for arguments in progress, counterexamples and corrections. Check that computations come with their code and output and that the handover gives the build status of Lean declarations.

For each approach, recover where it stopped and why. If the researcher demonstrated an obstacle, identify what it rules out. If the researcher left the next step untried, say so. Include outstanding obligations and checks, unexplored ideas and proposed next steps.

Report each discrepancy under one of these four kinds.

| Kind | What to report |
|---|---|
| `missing` | The handover neither includes nor identifies the item. |
| `incomplete` | The handover omits a detail such as a hypothesis or the reason an approach stopped and doesn’t say where to find it. It also counts as incomplete if it mentions an unfinished argument but leaves out the reasoning needed to continue it. |
| `conflict` | The accounts disagree without the handover identifying the earlier account as mistaken. |
| `file` | The earlier `output/` contains a file whose relative path is absent from the working copy. Exclude the top-level `outcome.json` and `end-decision.json`. |

For an established result, the handover can state the claim with its hypotheses, say how far it was checked and point to the proof.

For an approach, the handover can explain where and why the work stopped and identify the supporting file. If the approach includes an unfinished argument, the next researcher also needs the reasoning up to the open step. Report `incomplete` if the handover only points to an earlier file for that reasoning.

The handover can set an idea aside if it explains why. In all these cases, still report absent files under `file` so the researcher can decide which to restore.

Ignore changes of wording and order, details of how earlier comparisons ran and material a command merely printed from elsewhere. Include what the researcher established from that material. Flag any earlier folder marked as unchecked if the handover doesn’t account for it.

Give the kind of each finding. In one or two sentences, explain the difference and identify the affected part of the handover. For a missing file, give its path. For the other three kinds, cite the source file and the first and last line numbers of the passage without retyping it.

End with the files you read and their lengths in lines, the number of findings of each kind and any material you couldn’t check. Say explicitly if you found no discrepancies.

### Recover what was missed

Collect the comparison results within the turn. If an agent fails or returns findings without the required locations, retry once for that folder.

If the second attempt fails, record which folder remains unchecked and why so a successor can pick it up. Use your report and, if you keep one, your notebook entry. While you’re still assessing availability, use your selection notes. Record unavailable material the same way when checking directly. Continue with the evidence you have and keep the limits of those checks clear.

Use a command to copy the cited passages exactly, with the source folder, file, line range and explanation of each difference. As a producer, put them at the start of your own notebook entry, or in your selection notes while the task is still eligible for `no_research`. As a peer, reviewer or organizer, put them in `work/report.md`. Read the copied passages.

Review both the files reported under `file` and those you already added from older folders. A later session may have deliberately removed a file or replaced it under another name. Use the later work and the comparison findings to decide whether each file still belongs.

Keep or restore only the files you need in your working copy. Producers and peers use `output/`. Producers keep the inherited notebook intact. Reviewers and organizers use the folder under `work/`, even if a recovered file looks ready to submit. Keep recovered notes and scratch files under `work/` in every role.

Resolve each conflict against the evidence, or explain what remains uncertain and what would settle it. Say in your report or selection notes how each item now stands, including why you set any item aside. Preserve that accounting in later handovers so the same discrepancy doesn’t keep coming back.

## Check the current research

Run `commands.updates` in your own folder. The task keeps its board description and any question it holds. As an explorer, check `question` on your pipeline’s live board row. It gives the current ID even after a merge or a choice the original assignment didn’t record. A predecessor’s lease alone doesn’t give you a question. You keep a question the runner assigned or a predecessor successfully took. In `attempt` and `peer` sessions, use [the board guide](work.md) to update a description that no longer fits.

Read the messages and follow up on any coordination your predecessor recorded. Check the current evidence before relying on an agreement. As a reviewer or organizer you see only your own inbox in the updates. A message to an earlier session can be absent even if it concerned this task. If another session still needs to know about a change, use the current `sessions` list and [message that session](tools.md#messages).

### Pick up the search

Use the report or, if none survived, your assignment and the available files to guide your [canon search](canon.md). Read the answers listed in the handover before repeating a question. Check what’s been published since those searches.

To recover an interrupted search, use your own `commands.search` with the original questions in the same order and the same options. Keep the wording intact even if you now know a more precise term. The command may return a saved answer or start a new search. Check which revision the answer covers.

When you ask a new question, use the terms, names and formulations you’ve found in the canon. If you don’t yet know the relevant terms, describe what you need and build on what you find. Read each answer in full. Search again if the comparison reveals a mathematical question the earlier searches didn’t cover.

### Decide what you can build on

Once you’ve checked the current research and dealt with any omissions, weigh the handover’s suggestions against what you now know. If you’re taking over an attempt, return to the difficulty behind the last step and choose how best to solve the root. If you’re exploring a question, you can follow an intriguing connection without knowing how it might help a proof. If you’re formalizing a result, keep the assigned statement even if you change the argument.

Before starting each new piece of mathematics, search the canon to find out what others have already done. If a result or method seems to be missing, look in the available literature too before developing it yourself. Build on what applies and work out what your assignment still needs.

## Which checks carry over

Before repeating a check, find out what an earlier session verified and which version it examined. Some checks count across sessions. Others must be your own.

**Producers.** Before you submit a part of the work, check what earlier sessions have already submitted. Follow the request and publication records as [Retained work](retained-work.md) describes. A part already submitted can still be with its own peer or reviewer. Check what actually entered the canon and use the published names.

**Peers.** Use the source work to decide what still deserves development within your assignment. If you’re responsible for the whole investigation, check which results from earlier submissions, repairs and reconciliations actually reached the canon. Start each proposed question ID with your current session ID and a hyphen, including proposals you inherited.

**Peers and organizers.** A completed advisory examination counts for this task whether the commissioning session appears in `continues` or `previous_partial_sessions`. In the earlier session’s `work/examinations/<number>/` folder, check for `status: "completed"` in `examination.json` and read `report.md`. Check how the earlier session responded, as [Examinations](examinations.md) describes. For an organizer’s proposal, read the examiner’s independent account too. Check findings at their sources and decide whether later changes warrant another examination. You cannot resume an unfinished examination from another session by number. Commission one here if it’s still due.

**Reviewers.** Keep complete independent reports for this same assignment when you can attribute them to the required models at the required effort. Check their coverage against the current assignment and user conditions. Commission any missing report here as your role guide directs. Use a fresh folder under your own `work/` for a new sub-review.

If the candidate offers a complete Lean proof, run `commands.verify` in your own review session and inspect the reported axioms yourself, even if your predecessor already verified the proof.

In either kind of review, match any proposed withdrawal or confirmation to the argument actually examined. Follow [Review output](review-output.md) for proof versions. If the proof changed, examine the current argument before judging it.

## Keep the task ready for its next reader

While you’re still eligible for `no_research`, keep your selection notes current. Once you take on work as a producer, use the sections in [Retained work](retained-work.md) to give a concise account of the whole task. Point to the full argument and evidence for each result. State its scope and how far you checked it. Explain where each approach stopped and what remains. Name the files and search answers a successor or peer will need. Keep track of submissions and corrections.

As a peer, reviewer or organizer, keep `work/report.md` current. List the originals you read, the material you still need to examine and any reports and findings you relied on. Give paths to the current drafts under `work/`. If you also have files in `output/`, say which versions to use.

If a change could affect another investigation, say which result or passage matters, what you checked and whom you contacted. Distinguish a message sent from a change you verified. Identify any publication or reply still outstanding so a successor can check the outcome without assuming anyone acted on the message.

A successor needs the unfinished argument itself, the precise statements it uses with their hypotheses and checks, and the reason earlier methods stopped. If only an older file has a passage you need, ask a sub-agent to locate it, or locate it yourself when delegation is unavailable. Copy the exact passage into your own notebook entry or working report with its source and lines. If you’ve developed the argument further, give the updated version. Preserve the passages needed to continue and leave the older files intact. A pointer suffices for supporting detail such as the full proof of a result you’ve stated and qualified.

Explain what you would try next, why it looks promising and how far you’ve pursued it.

## Preparing and submitting the output

Check updates before submitting your work, including after any preparation or assessment. Compare any intervening publication with the sources you used. A proposal that was ready when the earlier session ended may rely on a proof the runner has since deferred. Check what entered the canon and what remains with another peer. Make any necessary corrections while you can still revise your work.

**Reviewers.** Finish your own examination and check both independent reports against the evidence. Once the review is ready, put your feedback and only the repairs you intend to request in `output/`. Leave out the entire `repairs/` folder if you want no repair. Write `output/assessment.json` last, following [Review output](review-output.md).

**Organizers.** Check the inherited work against the current canon and address earlier findings in your working copy. Once the proposal is substantially complete, put only the intended files in `output/`. If you propose a change, put `change.json` and the files it needs there before writing `organization.json`. If an earlier organizer completed the examination, the host can accept a decision on its own. Leave earlier test and preparation receipts in the working copy.

**Peers and organizers.** If your change includes module or folder descriptions, run `descent-test` in your own session. Prepare every change in `output/` with `commands.prepare`. An organizer with only `organization.json` skips preparation.

If an advisory examination is still due, run `commands.examine` on the substantially complete output. This applies even when an organizer submits only `organization.json`. Keep the files stable while the examiner works. Follow [Examinations](examinations.md) for the findings and [The candidate change](change-format.md) or [Organizer output](organizer-output.md) for retesting and preparing after edits.

When you’re ready to finish, run `commands.check` on your intended output, correct any errors and check again. As a producer or peer, follow [Retained work](retained-work.md) to answer any request for an end decision. As a reviewer or organizer, end the turn with your completed output.

If the runner warns that the conversation is nearly full and you need a successor, follow the warning to hand over the unfinished task. Any role can hand over before the output passes.
