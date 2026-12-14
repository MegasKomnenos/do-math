# Taking a task over from earlier sessions

Your assignment lists earlier session folders in `task.continues`, oldest first. You have a new conversation and a new folder. You’re responsible for the same task. Start with the handover from the last session on that list. Before you develop the work further, check for anything important that didn’t reach you.

Use the role guide and user conditions in **your** pack. Older instructions tell you what applied when the earlier work was done. A message addressed only to a previous session doesn’t become a standing condition through a handover. Earlier researchers’ suggestions about what to try next are yours to weigh.

## Find the handover

Start with the report named in your pack. Read the account of the current work, results, approaches and remaining work. If the report also contains long proofs or calculations, open those parts as you come to them. You need to know what each result says, how far it was checked and where the evidence is before you decide what to pursue.

| Your role | Report in the earlier folder | What goes with it |
|---|---|---|
| Attempt, explorer or formalizer | `output/report.md` | The session’s own entry in `output/notebook/` if it has one, and the rest of `output/` apart from older notebook files |
| Peer, reviewer or organizer | `work/report.md` | The work in `output/` and any drafts the report identifies under `work/` |

These are the materials you read yourself. On a long task, reading every earlier report and notebook entry would leave less room for the mathematics with every new session. The comparison below lets you recover omissions without bringing that entire history into your conversation. Leave older reports, notebook entries and transcripts to the agents doing the comparison. If you can’t delegate, make the comparison yourself.

**When work was interrupted.** Your pack says how many sessions at the end of the list were cut off in succession. Even a report that survived may simply be a copy of an earlier one. If the last folder has no report, use the latest earlier report the pack can locate. If there’s none, start with the assignment and the files that survived. Check for omissions whenever the last session was cut off or left no report.

**Other assignments and sources.** A peer’s `continues` lists peers on this task. To see which producer originals to read, use your peer guide.

On a retry, `previous_partial_sessions` lists earlier attempts to complete this stage. Read `previous_error` and follow your role guide for those folders. Check both lists if both appear. Keep any copies you make for comparison from `previous_partial_sessions` under `work/`, separate from the handover you assemble from `continues`. A file from a failed session may be more recent than the handover. Check it against the assignment and evidence before deciding what to use.

## Preserve the starting point

Where you keep the files you inherit depends on your role.

* **Producers and peers** use their own empty `output/`. Producers carry forward the report, notebook and results. Peers carry forward the candidate.
* **Reviewers and organizers** use a separate folder under `work/` for the working copy. For a reviewer this includes the assessment, feedback and any `repairs/`. For an organizer it includes the decision and any proposed change.

For reviewers and organizers, a copy in `output/` can end the session before you’ve checked the work. The host checks that folder automatically when a turn ends normally, including the first turn. It can also do so when Claude cuts a response short at its output limit. A reviewer’s files can pass with a sub-review still missing. An organizer’s files can pass on the strength of an earlier examination while its findings still need attention.

Copy the contents of the last folder’s `output/` to the destination for your role. Leave the originals unchanged. Omit `outcome.json` and `end-decision.json` from every copy, including files recovered later. They belong to the session that wrote them.

* **The last folder has a report.** Use that folder’s output as the starting point.
* **The report comes from an earlier folder.** Work backwards from the last folder to the folder that has the report, including both. Add files from each `output/` that aren’t in your copy yet. This recovers work an intervening session may have added before the next session was cut off. If versions differ, keep the one from the later session and flag the difference for investigation.
* **No folder has a report.** Start with the last folder’s output alone. Recover missing files from earlier folders through the comparison below.

Earlier scratch files stay in their own `work/` folders. Resolve a path like `work/run.py` from the folder of the session that wrote it. If you rely on a working file, copy it into your own `work/` or identify its original session and path. Run programs only from your own copies.

### Producers

Keep the current account of the **whole task** in `output/report.md` and the full mathematics in the folder `output/notebook/`. A search of unpublished work reads the report. Another researcher won’t learn of a result that appears only in a notebook.

Number the folders in `continues` from 1. Your number is one more than the number of listed folders. For example, if there are three folders, your own notebook file is `output/notebook/4.md`.

1. Copy the whole notebook unchanged. Of its entries, read only the one belonging to the session whose report you’re using, unless the comparison below requires more. If you have a report to carry forward, place a copy in `output/report.md`.
2. Before changing that report, preserve it in the notebook as `<n>-report.md`, using the number of the folder it came from. Skip this copy if an earlier report in the notebook already has identical text. You can compare the files by program. The first session’s report may contain its entire argument.
3. Start your own `<n>.md` with the material you recover in the comparison below. Use that file for what you establish, compute or learn, in the detail requested under “The report” in [Retained work](retained-work.md). If an earlier entry turns out to be wrong, explain the correction here with its grounds. Never edit another session’s notebook file.

If you’re still deciding whether to take on work as an attempt or which question to take as an explorer, check whether anyone on the task already began research. Even testing an approach without writing a report counts. Follow “Ending before research starts” in [Retained work](retained-work.md) if it applies. An earlier report rules out `no_research`. The absence of a report does not show that no research took place.

### Peers, reviewers and organizers

Use `work/report.md` for both the state of the task and the details of your work. Carry forward the material you need from the previous working report. Keep it out of `output/`. You don’t keep a producer’s notebook.

## Check for omissions before you begin

With one earlier session that handed over a report normally, you can go straight to checking the current research. Make the comparison below if `continues` lists two or more folders, if the last session was cut off, or if its report is missing.

Use the handover you just identified as the basis for every comparison. Include the report, if any, and the notebook entry of the session whose report you’re using, if it has one. A comparison reads both in full. Include the files you carried forward, consulting them for declarations and results stored as files. For reviewers and organizers, give the path to the working copy and identify any drafts the report points to. Older notebook files copied into a producer’s output don’t count as evidence that a result made it into the handover.

### Which folders to check

Set the last folder aside for a moment. From the folders **before** it, select the first and the last two, or all of them if there are fewer than three. Add the following folders, counting each folder only once.

* Every folder in the run of interruptions the pack identifies, including the last.
* The last folder if its report is missing.
* Any folder the handover you’re reading identifies as unchecked. If a comparison reveals another outstanding check, add that folder too.

For example, if `continues` lists folders 1 through 6 and 5 and 6 were cut off, select 1, 4 and 5 from the first five folders, then add 6. Include any previously unchecked folders as well. The intervening handovers normally account for the other folders. Check further back when you have reason to think material didn’t get through, for instance when an interruption may have prevented the next session from preserving a finding.

### Who reads what

If you can delegate, launch one sub-agent per selected folder, together up to the limit your CLI allows. Follow “Delegating to sub-agents” in [Tools and working files](tools.md). Give each agent the paths to the handover and its assigned folder, the readings below that apply to that folder and the next section, “Instructions for the comparison”, word for word. Have the agent leave the sources untouched, write in English and put any comparison scripts under your `work/`. Its answer belongs in its final message.

If you can’t delegate, follow the same instructions yourself, one selected folder at a time. You may read earlier material directly for this comparison and to retrieve a passage you need later.

* For a folder before the last, read the report and that session’s own numbered notebook file in full where present. Compare the names in its `output/` with those in the handover. If you’re already using that folder’s report as the handover, you needn’t compare the report with itself.
* For each interrupted session in the final run, **also** inspect the notes, scripts, results, Lean files and other work it wrote under `work/`. If the session checked out a copy of the canon under `work/`, inspect just the files it added or changed there. Inspect `conversation.md` for results of commands and statements the session made that didn’t reach the files. Start with the part after the last time it wrote its report or notes, then check for earlier omissions. If it wrote neither, read the available conversation from the beginning. Check `retention.json` for limits on what was captured. Do the same for the last session if its report is missing.
* The last folder supplied the initial copy, so there’s no need to compare its list of output files with itself. If it has a notebook entry of its own but no report, read that entry as well.

While agents compare, check the current research as described below. Wait for their answers within the turn. If an agent fails or returns findings without the required locations, retry once for that folder. If the second attempt fails, record the unchecked folder and why in your report and your notebook entry if you keep one. Record unavailable material the same way if you’re checking directly. The next session will know where the comparison still needs work.

### Instructions for the comparison

Find work in the assigned folder that the handover may have lost or changed. Compare the substance. Leave judgments of mathematical correctness to the researcher taking over.

Look for results with their exact statements, hypotheses and verification status, arguments in progress, counterexamples, corrections, computations with their code and output, and Lean declarations with their build status. For an approach, recover where it stopped and why. Distinguish a demonstrated obstacle and what it excludes from a step nobody tried. Include outstanding obligations and checks, ideas left unexplored and proposed next steps.

Report each discrepancy under one of these four kinds.

| Kind | What to report |
|---|---|
| `missing` | The handover neither includes nor identifies the item. |
| `incomplete` | A detail such as a hypothesis or the reason an approach stopped is absent and the handover doesn’t say where to find it. An unfinished argument is also incomplete if the handover only points back to an earlier file for it. |
| `conflict` | The accounts disagree without the handover identifying the earlier account as mistaken. |
| `file` | A file in the earlier `output/` is absent from the handover. Exclude `outcome.json` and `end-decision.json`. |

A result stated with its verification status and a pointer to its proof is accounted for. So is an approach whose stopping point, reason and supporting file are clear. An idea explicitly set aside with an explanation is accounted for too. Still report absent files under `file` so the researcher can decide which ones to restore. Ignore changes of wording and order, details of how earlier comparisons were run and material a command merely printed from elsewhere. Include what the researcher established from that material. Flag any earlier folder marked as unchecked if the handover doesn’t account for it.

For each finding, give the kind. In one or two sentences, explain the difference and where it arises in the handover. For a missing file, give its path. For the other three kinds, cite the source file and the first and last lines of the passage without retyping it. End with the files read and their lengths in lines, the count of each kind of finding and any material you couldn’t check. Say explicitly when you found no discrepancies.

### Recover what was missed

At the start of your notebook entry, or in `work/report.md` if you keep no notebook, use a command to copy the cited lines exactly. Identify each folder, file and range and include the explanation of the difference. Read the passages there.

If a missing file still belongs to the task, restore it alongside the files you copied at the start. For producers and peers that’s `output/`. For reviewers and organizers it’s the working copy under `work/`, even if a recovered file looks ready to submit.

Resolve each conflict against the evidence, or explain what remains uncertain and what would settle it. Say in your report how each item now stands, including why you set any item aside. Preserve that accounting in later handovers so the same discrepancy doesn’t keep coming back.

## Check the current research

Run `commands.updates`. The task keeps its board description and any question it holds. For an explorer, the live board can show a question taken after launch or merged since the last session. A lease alone does not carry over. Attempts and peers use [the board guide](work.md) to update a description that no longer fits.

Search the canon about the work you’re considering, starting from the report or, if none survived, the assignment and available files. Read any answer files the handover identifies before repeating a question. Check for publications since those answers, and read new search answers in full. Search again as the comparison brings new mathematics to light.

Start your own investigation once you’ve accounted for the comparison and checked the current research. Weigh the suggestions you inherited against what you now know. An attempt may have a better route to the root. An explorer may still be intrigued by a pattern whose relevance to a proof is unclear. Your role guide gives you the purpose of the task and the grounds for deciding when you’ve done it.

## Which checks carry over

* **Producers.** Check what earlier sessions submitted before submitting anything again. Follow the request and publication records as [Retained work](retained-work.md) describes. A part already submitted can still be with its own peer or reviewer while you continue. Use published results under their current names and check what actually entered the canon.
* **Peers and organizers.** A completed advisory examination of this task counts. Read the report and the earlier session’s response as [Examinations](examinations.md) describes. Check the findings at their sources and decide whether later changes warrant another examination. A peer must give new question proposals the current peer session’s ID prefix.
* **Reviewers.** Keep complete independent reports for this same assignment when you can attribute them to the required models. Recover or commission missing reports as your role guide directs. For a candidate offering a complete Lean proof, run `commands.verify` in your own session and read the axioms yourself. Your predecessor’s build cannot serve as your own.

### Preparing and submitting the output

**Reviewers.** Finish your own examination and check both independent reports against the evidence. Once the review is ready, put your feedback and only the repairs you intend to request in `output/`. Leave out the entire `repairs/` folder if you want no repair. Write `output/assessment.json` last, following [Review output](review-output.md), then run `commands.check`.

**Organizers.** Check the inherited work against the current canon and address earlier findings in your working copy. Once the proposal is substantially complete, put only the intended files in `output/`. If you propose a change, put `change.json` and the files it needs there before writing `organization.json`. A decision on its own can already pass if the task has a completed examination. Leave earlier test and preparation receipts in the working copy.

**Peers and organizers.** If your change includes module or folder descriptions, run `descent-test` in your own session. Prepare every change in `output/` with `commands.prepare`. An organizer with only `organization.json` skips preparation.

If an examination is still due, run `commands.examine` on the substantially complete output, even for a decision alone. Keep the files stable while the examiner works. Follow [Examinations](examinations.md) for the findings and [The candidate change](change-format.md) or [Organizer output](organizer-output.md) for retesting and preparing after edits. Run `commands.check` before finishing.

## Keep the task ready for its next reader

Keep your report current as you work. For a producer, use the sections in [Retained work](retained-work.md) to give a concise account of the whole task. Point to the full argument and evidence for each result, its scope and checks, each approach and where it stopped, and what remains. Name the files and search answers a successor or peer will need. Keep track of submissions and corrections. For the other roles, include which originals you read, what still needs examination and the reports and findings you relied on. Identify the current drafts under `work/` and say which versions to use if you also have files in `output/`.

A successor needs the unfinished argument itself, the precise statements it uses with their hypotheses and checks, and the reason earlier methods stopped. If only an older file has a passage you need, ask a sub-agent to locate it, or locate it yourself when delegation is unavailable. Copy the exact passage into your own notebook entry or working report with its source and lines. If you’ve developed it further, give the updated argument. Bring forward the passages needed to continue, leaving older files intact. A pointer suffices for supporting detail such as the full proof of a result you’ve stated and qualified.

Explain what you would try next, why, and how far you’ve examined it. The researcher who follows you will have a fresh conversation in which to decide how to proceed.
