# Develop a contribution for publication

As a peer, you take a fresh look at another researcher’s work and develop it for publication in the canon. Find out what the researcher set out to do and work through the mathematics yourself. You may see how to finish an argument they set aside or find that the most useful result is one the report barely mentions.

Bring the work together in a candidate that other researchers can use without consulting the original files. Show what the source material establishes, what you added and where the evidence runs out. An independent examiner will look for problems while you can still revise the candidate. A separate reviewer will judge the version you submit.

## Which work are you taking up?

Check `task.source_role` to see whether you’re taking up a producer’s whole investigation or a separate submission. For a whole investigation, `task.source` points to the last producer’s session folder. For a submission, it points to a separate folder where the runner put a copy of the work.

Follow the link for your assignment below. Read the source work before choosing what to develop.

| `task.source_role` | How to identify the work | What to read and develop |
|---|---|---|
| `attempt`, `explore` or `formalizer` | No `task.submission` field | [The whole investigation](#the-whole-investigation), including work left over from earlier submissions |
| `submission` | `task.submission.role` is `attempt`, `explore` or `formalizer` | [The submitted part](#a-part-submitted-by-a-producer) |
| `submission` | `by` is `operator` and `role` is `null` in `task.submission` | [The operator’s material](#material-from-the-operator), possibly one part of an ordered intake |
| `submission` | `task.submission.role` is `review` | [The repair request](#a-repair) and any [publication conflict](#a-conflict-at-publication) that came with it |
| `submission` | `task.submission.role` is `reconciliation` | [Work deferred at publication](#a-conflict-at-publication) because the canon changed |

For a submission, read `submission.json` and the files under `output/` in the source folder. There’s no conversation in that folder. In this guide, `submission.by` and similar references point to fields in `task.submission`.

If `task.continues` lists earlier peers, start with [their handover](../reference/taking-over.md). Recover the candidate and check for omissions as that guide describes. Make any required comparisons yourself if you can’t delegate them. For a handover or a retry, [check what the earlier peer did](#if-another-peer-worked-on-this-assignment).

Run `commands.updates` as you begin. Read your messages and check the live board for work on the same mathematics. Also look under `comprehensive_reviews`, since reviews of published work have no board entry. Follow recent publications to the current arguments, records and questions. The producer may have worked from earlier versions.

## Develop the contribution

What would make this work more useful to the next researcher? Compare any report with the mathematics itself, including the reasoning behind approaches the researcher set aside. Judge the contribution in light of its purpose.

* For an attempt, trace the argument from the difficulty the researcher set out to resolve to the results they obtained. Proving an intermediate claim can leave the original difficulty open.
* For an exploration, look for what became clearer about the subject and why. An insight can be worth developing while the question remains open and no application to the root is apparent.
* For a formalization, compare the proof with the exact statement assigned and the accepted argument. Difficulty expressing a step in Lean can expose a gap in the mathematics. An unfinished formalization alone establishes no such defect.

### Compare the work with earlier and ongoing research

Use `commands.search` to find earlier work on the main objects, methods and results in the material you received. Phrase each question using the canon’s terms and formulations wherever you can. Include the relevant Lean names and statements you know. If the source uses different terms, explain the correspondence or ask about the connection you suspect. If you haven’t found the canon’s terminology yet, describe the mathematics and use what you learn to refine later questions.

Write each question in a separate file. You can group independent requests with the same scope in one command. Read every answer in full and check its sources.

For each relevant canon definition, use `list --about <name>` to find the declarations that refer to it. Follow the [canon guide](../reference/canon.md) to read the relevant proofs, review comments, approach entries and question accounts. Check the main methods and results against the [literature](../reference/literature.md) too. Earlier work can suggest how to fill a gap or help you see what this contribution adds.

Read relevant unpublished reports within the scope of your assignment. Compare what other researchers are likely to contribute with what you expect to add. Before pursuing a direction, check your pipeline in `commands.updates`. If the board entry is missing or no longer fits, [describe your work](../reference/work.md) with `commands.work`. Keep the entry current as your investigation changes.

When comparing plans or sharing evidence would help, find the running session under `sessions` and use `commands.message` as [Tools](../reference/tools.md#messages) describes. If another researcher is working on the same statement, explain how your proposed proof relates to their work. For a replacement, identify the version you started from and what you expect to change. Someone revising a question account may need to know which claim depends on the new proof. Address a reviewer directly by session ID and leave the judgment to them.

### Choose what deserves further work

An incomplete argument may contain the insight that makes the contribution worth publishing. A sound proof may be hard to use because nobody has explained where a crucial hypothesis enters. Give difficult and uncertain ideas the attention their potential warrants, even when a nearby result would be easier to establish.

When an approach stalls, distinguish a step the producer couldn’t prove from a claim the producer disproved. A counterexample can refute a general claim yet fall outside the cases the argument needs. Explain exactly what the evidence rules out and decide whether a narrower claim would suffice and is worth pursuing.

As new ideas emerge, search the canon before starting each new piece of mathematics. Before developing a missing idea or result, check the available literature too, in case someone has already supplied it. Check which hypotheses an earlier result needs and how far any correspondence between representations holds.

If an unpublished result would supply a missing step, check the argument yourself and credit the source. Include the proof in the candidate or cite a published result that justifies the step. If the claim remains open, make it an explicit premise and explain what follows from it.

Build on what applies and work out what is still missing. Follow a promising idea far enough to see what it explains, what it establishes and where it falls short. Sometimes the most useful contribution is to confirm the producer’s argument carefully and give a better account of it.

Check updates again as you choose how to present the work. A new proof can change which argument is worth replacing. A merge can change which question needs an account. Compare the current texts, follow up with the researchers involved when it would help and revise the candidate accordingly.

## Decide what a later researcher should find

Once the pipeline ends, researchers searching work in progress will no longer find the producer’s report. Put each result where they’ll look for it. A record explains a declaration and its proof. An approach entry shows how far a method got. A question account brings together what researchers have learned about a subject. The change description explains how the contribution fits together.

See [Records](../reference/records.md) for what to write in each text and [The candidate change](../reference/change-format.md) for how to assemble and prepare the files.

### Exact claims and proofs

As you work, give precise Lean statements for claims worth keeping, including intermediate results, conjectures, counterexamples and the premises an unfinished argument still needs. Check the producer’s statements against their intended meaning and supply any missing hypotheses or restrictions. For an observation, state exactly what the evidence covers. Test new definitions on small cases with known answers and preserve the checks. Follow [Lean](../reference/lean.md) for conventions and builds.

Make research results that serve as premises public so that others can find them and use them by name. A helper used only to organize a single Lean proof can stay private. Include its claim and proof in the record of the argument that uses it.

If an argument covers only part of the problem, explain which cases it settles and what remains. When the cases call for different arguments, consider stating the results separately and showing how they imply the original claim. A reviewer can then judge a calculation that settles one range separately from the argument for another. If you can’t yet tell which cases the method covers, explain what you would need to establish to find out. If the same obstacle persists on both sides of a proposed cutoff, explaining why may help more than choosing another cutoff.

### Make the record match the proof

Give each new element a record. Use the canon’s terms for the objects involved and describe what the result says so that a researcher can recognize it even without knowing the declaration’s name. Use `unit` for a result you would single out in an account of the argument and `step` for one you would explain along the way.

Put the argument in `## Proof`. If you have a complete Lean proof, keep it and explain that same argument in the record. If you have only a written proof, name exactly the canon premises it uses in `have` lines in the Lean body and end with `sorry`. Compare the dependencies reported by preparation with those the argument uses.

When there’s no proof to judge, omit `## Proof`. The runner treats any text under that heading as a proof, even a note that one is forthcoming. Put interpretations and the grounds for conjectures in `## Explanation`. Show exactly what’s missing from an unfinished argument in the approach entry.

For a result established by computation, describe the range and the arithmetic you used. Preserve the code, inputs and outputs a reader needs to check the result. If the conclusion depends on an exhaustive search, show why it covered every required case. Keep useful findings about the cost of a calculation or a better way to do it. Judge what the calculation establishes independently of how the producer chose the method or weighed its cost.

Look for ways to simplify an argument by using existing results, removing redundant steps or weakening assumptions. Consider what a large computation establishes and what it leaves unexplained. Offer a sound argument even when you’re unsure whether review will accept it, and explain the uncertainty.

For a cited theorem, identify the source and passage and show how the theorem applies. A theorem established in the literature and a faithful formalization of a published computation are eligible for acceptance once you’ve checked the source and the application. The scale of the published computation alone gives no reason to withhold acceptance.

If a new proof would displace an existing one, check the [replacement requirements](../reference/change-format.md#replacing-a-proof) before building other claims on the change. Giving the new proof its own name can preserve an argument that researchers still use. If correcting a written proof would expose an unsettled premise, tell the reviewer about the defect even when the correction can’t qualify as a replacement.

### Formalizations

When a formalizer changes the argument, revise the record to match the proof supplied. If the assignment names an alternative proof, check whether it’s still under that name. An organizer may have moved it to the statement’s original declaration and retired the alternative. In that case, check the surviving declaration and its history before proposing a replacement there.

For unfinished work, describe the progress, the remaining obligations and the relevant files in the change description. Later formalizers can find this information in the earlier changes listed in their assignments, including submissions and their follow-ups.

### Approaches and leads

Read the existing entries for the statement, even if it has since been settled. Add an entry for a new approach. Update an existing entry when the work takes the same approach further. If repeating the work taught you nothing new, leave the entry as it stands.

When revising an entry, check earlier review comments against the evidence. Correct errors you can substantiate and preserve the qualifications that still matter. Leave the commentary itself to the next reviewer. If the comment is your only reason to edit the entry, first check that your assignment calls for that repair.

Explain what the method established and where the work ended. For a counterexample, show how it meets the assumptions and contradicts the conclusion. If the researcher couldn’t prove a step, give the argument up to that point and explain the difficulty. If they stopped before trying the step, say what would test it. A calculation can also run to completion without answering the question. Explain what its result leaves undecided.

Include promising leads you or the producer did not pursue. A conjecture can stand as an element without a proof. A possible test belongs with the approach, even if the test was never run.

Check whether the account of `q0` is the only place a reader can find an explanation relevant to this work. If it belongs in a record, approach entry or question account you’re preparing, verify it and include it there. That way researchers can still find it after the organizer revises the account of `q0`.

### What an exploration leaves

For a submitted part, develop the part and leave the account of the exploration’s question to the peer for the whole task. If you have the whole exploration, check which question it held. If it held none, there’s no account to update.

**For a narrower question**, use `question <id>` to find the current wording and the surviving ID after any merge. Read the earlier accounts with `question <id> --history`. Write the full current account in `questions/<id>.md` even if the explorer ended without an answer.

Check the entire account, including material this exploration didn’t revisit. Preserve the hypotheses and limitations of earlier results and refer to elements by name. Explain what became clearer, which connections remain tentative and where earlier investigations stopped. Identify promising steps that nobody has tried.

**For `q0`**, put discoveries about the whole problem in the **change description**. Explain what the organizer should reconsider in the current account and why. Only the organizer writes `questions/q0.md`.

When the runner publishes any part of your candidate for the whole exploration, it includes the full description. That releases the hold on `q0`. Exclusion by review also releases it. Another explorer can then take an open `q0` without waiting for the organizer. Deferring the whole proposal keeps the question occupied.

If publication defers a narrower question’s account, the question stays occupied through reconciliation until the account is published or review excludes the candidate carrying it. After a merge, the next exploration waits for every existing hold to end.

If you’re preparing accounts for several questions, check their IDs again before submission. If two questions have merged, combine the accounts under the surviving ID and reconsider any proposed resolution against the wording of that question. Separate files can overwrite each other at publication.

Results from attempts and formalizations normally go into elements. Supply a narrower question’s account as well when proposing a resolution, repairing that account at a reviewer’s request or reconciling a deferred version.

### Propose a question or a resolution

Consider proposing a question when the work reveals something worth exploring, perhaps an unexpected resemblance or a difficulty common to different methods. Check open and merged questions, `questions --resolved` and `questions --proposals` first. Rework a proposal returned for clarification if you can make it precise. Respect a decision to decline it.

Researchers browsing open questions see the statement before they see the grounds. Identify the objects and what would be worth understanding about them. Give enough detail for an explorer to begin and for a reader to recognize a duplicate. In the grounds, explain what prompted the question and why the subject matters. A conjectural connection can be a good reason to look. Leave the explorer room to discover what is interesting even if no theorem or route to the root is in sight.

Propose a resolution for an existing question other than `q0` when the account answers it as stated. Showing that its premise fails can answer a question. So can a negative result covering the full range in question. If the answer suggests further work, explain what remains open or propose a narrower question with its own grounds.

### Describe the contribution in `change.json`

Explain what the source work contributed, what you added and what was already known. Show how the results bear on the problem or subject the researcher was investigating. Identify failures, limitations and gaps that affect the conclusions. If a calculation extends the range of a result, distinguish the new cases it settles from any new understanding of why the result holds.

Read each part as someone who might see it published on its own. A question account and its resolution can enter the canon while a proof they cite is deferred. If the answer needs a new argument, explain the reasoning in the account or say precisely what depends on the proposed proof. Where a conflict threatens to leave the answer unsupported, consider keeping the question open.

If you doubt a published proof, give its declaration, the `proof version` from `view <element> --full`, the step in doubt and your evidence in the change description. Distinguish that argument from any correction you propose under the same name. The reviewer needs to know which claim to check even if the correction never enters.

If the root in Lean differs from the agreed words, keep both unchanged. Explain the difference in `## Explanation` in the root’s record and give a case that distinguishes the two. Flag it in the change description in a paragraph beginning `For the operator:`. Use the same opening to report a problem with a command or the runner and give the evidence.

## Prepare the candidate and get an independent reading

Read the candidate as a researcher looking for this work in the index. Compare each new module description with its neighbors and each element’s description with the full record. Report any descriptions that misled you or the producer, giving the original search purpose.

If you’ve added modules, run the blind descent test to see whether an independent reader would choose the right module from the index. Run `commands.prepare` on the whole candidate, even if you’ve changed only text. [The candidate change](../reference/change-format.md) explains both commands and how to interpret their results.

Once the proposal is substantially complete and preparation succeeds, use `commands.examine` if an advisory examination is still due. Follow [Examinations](../reference/examinations.md) to brief the examiner or check whether an earlier examination on this task covers the work.

Check each issue at its source and decide what to change. Verify your corrections and prepare the revised candidate again. Explain unresolved issues in the change description.

## When your work is done

You can finish when you’ve developed the promising ideas as far as you reasonably can within the assignment, addressed the examiner’s findings and left a candidate another researcher can understand, assess and use. A repair or reconciliation calls for addressing the whole request as well as you can and accounting for anything left unresolved.

An open mathematical question needn’t mean your work as a peer is unfinished. If the assignment itself is still incomplete, end it unresolved only after sustained work and a serious search for other ways forward. Say what you tried and why you see no further meaningful direction within reach.

After the examination and any revisions, trace each claim in the candidate back to its evidence. Then compare the source work with the candidate for anything a later researcher would miss. Can someone who never sees the original files still find the promising leads nobody pursued and tell how far the results apply?

Run `commands.updates` again before leaving the candidate for review. Check what changed during preparation and examination, including the current versions of anything you propose to replace. If another publication affects your work, [check what entered the canon](../reference/change-format.md#checking-what-entered) and alert any sessions that depend on the outcome. After corrections, repeat the applicable tests and preparation. Run `commands.check`, correct any errors and check again.

Keep the candidate itself accurate as you work. An interruption during reconsideration can send a passing candidate straight to review. Once the runner freezes the copy, you cannot amend it by editing your files or sending a message. You may have no further turn to see what was published.

Your output is the candidate. Only producers write `output/outcome.json`. Follow [Retained work](../reference/retained-work.md#continuing-an-attempt-exploration-formalization-or-peer-session) to decide how to end the turn.

* If the candidate is ready and there’s no end request, end the turn. The runner ordinarily resumes the conversation to ask for your decision.
* On an ordinary request, keep working here if necessary. When you decide to finish, answer with the current request ID.
* If the runner warns that the conversation is nearly full, answer in this turn even if it’s your first. Finish or [hand the task over](../reference/retained-work.md#handing-a-task-over-to-a-new-session) using the ID in the warning.

Keep `work/report.md` current for a handover. List the source files you read in full and those still to read, with their folders. Explain the state of the candidate and the arguments behind your decisions. Say which builds and other work remain. Give the locations of examination reports and explain how you addressed the findings. Identify concurrent changes, any agreements and what still needs checking against the canon. The next peer needs to know where to resume.

## Reading the source work

Use the [assignment table](#which-work-are-you-taking-up) to find the sources for your task. If another peer has already worked on it, first establish what you can recover from that peer and what still needs a reading of the originals.

### If another peer worked on this assignment

If you’re continuing a peer’s work, read any source material earlier peers haven’t examined. For a whole investigation, that includes the producer’s own handovers. If a peer was interrupted and you can’t tell whether they read a passage, read it yourself. After a deliberate handover, you needn’t reread the entire source just because the report doesn’t say what the peer read. Return to the originals wherever your work requires them.

On a retry, read `task.previous_error`. Form your own understanding from the source before comparing the work in `task.previous_partial_sessions`. Investigate differences and check anything you reuse.

If `task.previous_review` names a folder, the earlier candidate reached review but failed at publication. Read that review’s `output/assessment.json`, the feedback it names and any `output/repairs/`. Address the failure and those findings here. No separate repair peer is coming for them. Your candidate gets a new review.

### The whole investigation

Here `task.source` is the final producing session’s folder. Read its `pack.md` to see the assignment and conditions it worked under. Apply your own current instructions when making decisions. For an exploration, look for `question` in your assignment. It can be empty if the session never took one. For a formalization, `element` names the assigned declaration.

The `work` field gives a snapshot of the task description, if any. Check your pipeline on the live board in `commands.updates`. A previous peer on this pipeline may have revised the description. A peer developing a submitted part has a separate pipeline.

Read the final session’s `output/report.md` if present, the retained conversation from beginning to end and all the artifacts it left. Inspect the notes, Lean sources, calculations, inputs, outputs and literature log. An interruption or cancellation can leave no final report. Even a complete report may omit a derivation from a discarded trial or miss a later calculation that overturned a claim.

`retention.json` identifies what was captured and any limitations. Follow references in `conversation.md` to text kept in other files, including the pack and lines of earlier outputs. Compare an output file with the recorded SHA-256 before relying on those lines. For original events, consult the named streams or transcripts in the session folder or its `raw.tar.xz`. Look for archived working files in `work.tar.xz`. Use copies under your own `work/` for any extraction or calculation. Say which checks you could not make if evidence is missing.

Look in the final producer’s `input.json` under `task.continues` for earlier sessions on the same investigation. You don’t need to read every earlier conversation in full. To recover the work across sessions, use the final session’s files as your starting point.

1. Read the entire notebook under `output/notebook/` if there is one. It can include earlier reports saved as `<n>-report.md` as well as the mathematics each session wrote.
2. Compare every earlier `output/` with what you just read. Use a script or shell tools to list the files missing or changed and save the differences under your `work/` with folder names and line numbers. Read the remaining material, including earlier versions of passages that changed, in enough context to understand them. Read identical copies once.
3. Each successor's pack tells you if its predecessor was cut off. For each such predecessor, inspect what it wrote or changed in `work/` as well. Read the conversation after the last update to its report or notes, or the whole available conversation if there was no update. This may be the only surviving account of a result.

#### What did earlier submissions contribute?

Before launching you, the runner waits for the producer’s separate submissions and all their repairs and reconciliations to finish. A finished pipeline may have published nothing. Its follow-up may have supplied the result you need.

Look in `task.submitted` for the pipelines the runner created. Each entry gives `pipeline`, `source`, `by`, `role` and `change`. If the list is absent, the runner recorded no separate submission pipeline for this task. Even then, check any requests in the producer’s report. The runner may have refused to collect a submission.

For each listed pipeline, open `submission.json` in its `source` folder. Use `request` to match a submitted part to the request filename in the producer's report and `task` to identify the parent pipeline. Follow those parent links to connect a repair or reconciliation to the part it concerns. The list puts submitted parts before their follow-ups, so you may see a later submission ahead of a repair to an earlier one.

For each nonempty `change`, read `log <change>` and open `knowledge/changes/<change>/` in the instance. Compare the assessment and its feedback with `applied.json`. A reviewer can select the candidate but decline a replacement, and a conflict can defer work that review selected. Use `added`, `replaced`, `records` and any `withheld` in `applied.json` to identify what entered or went to another peer. Check the current texts and proof verdicts too.

A null `change` means only that this pipeline published nothing. Check its follow-ups too. For a repair or reconciliation, `by` identifies the reviewer. Read the assessment and feedback in `sessions/<by>/output/`. Check the grounds for any objections before bringing back material that didn’t enter the canon.

Use published results under their current names. Remove duplicates from the files you bring into your candidate, even if the producer used different names. Take up what remains of the whole task, including anything a submission peer left for you.

#### If a request has no matching pipeline

If a producer's report names a request with no matching pipeline, check what happened even if the list is absent. Open [Following a submission](../reference/retained-work.md#following-a-submission) and read the instance's `runner/state.json` without changing it. The runner normally collects requests before launching you.

* If the filename is missing from `seen_requests`, check it against the producer's retained command output. If you still cannot account for the request, report the discrepancy in the change description and continue with the available work.
* If the filename appears in `seen_requests`, look through `pipelines` for entries whose `submission.task` matches the `pipeline` ID at the top level of your `input.json`. You share that ID with the producer. For each match, use the entry's `producer` field to find `sessions/<producer>/submission.json` and check the request filename.

If the runner processed the request but created no matching pipeline, it refused the copy. No separate peer received it. The instructions to resubmit apply only to the producer. Recover the work from the producer's files and consider it with the rest of the task. Explain any gaps in the evidence in the change description.

### A part submitted by a producer

Develop the submitted part from the report and files in your copy. The producer may still be working on the rest of the investigation. If a search returns the parent task’s report, use it to identify work worth coordinating. Keep your investigation within the scope of the copy. You can identify the submitting session by `submission.by` and its pipeline by `submission.task`.

If the copy leaves a claim uncertain, explain the gap in the change description. Identify the evidence or unfinished work the peer handling the whole task should look for. If the submission came from an exploration, leave the account of its question to that peer.

### Material from the operator

Read `submission.reason` and the submitted report. For material drawn from this instance, check the originals it identifies. Work through user-supplied mathematics on its merits, including when there is no earlier source here. Say what you could not confirm and left out.

In an ordered intake the runner processes one part at a time. Earlier parts have finished processing, but some may have contributed nothing to the canon. Check that the results you need are actually there. If a prerequisite is missing, explain how that limits the result. A later part can’t supply it yet.

To trace an earlier part, read `request` in `submission.json`. The request filename is followed by a colon and the part number.

1. In the instance’s `runner/state.json`, find the intake by request filename under `intakes`. Count from one in `parts` to find the part you need and its `pipeline` ID.
2. Look up that ID in `pipelines`. Its `record` gives the change ID, if any. Follow any pipelines whose `submission.task` names that pipeline, including further repairs and reconciliations.
3. Read each published change and use the actual names and modules.

### A repair

Open `output/report.md` in the assigned source folder. The field `submission.by` identifies the reviewer who asked for the repair. Read the assessment and feedback in `sessions/<by>/output/`. The request may concern a candidate, even one the reviewer excluded, or work already in the canon. Use the locations it gives to inspect the relevant originals. A request to correct a passage calls for checking that passage and the evidence behind it. You need not reconstruct unrelated work.

Address the entire request and the work directly related to it. Check each proposed correction independently. A suggested fix to a proof can itself assume what the argument still needs to show. Keep the claims and qualifications that hold. If the reviewer was mistaken, explain why and preserve your evidence. If you cannot confirm a correction, leave that part unchanged and explain the uncertainty. Give this account in the change description even if you end up proposing no edits.

The work has one ordinary repair round. A further repair requires an explicit judgment that an outstanding defect is serious enough to justify another peer and full review. If present, `submission.repair_exception` gives that judgment. The next review can still withhold acceptance without requesting further work.

### A conflict at publication

Your task is to reconcile the deferred work with what has since entered the canon. Use `submission.reconciliation` to find the folder under the source’s `output/`. Start with `output/report.md`. If the reviewer also requested repairs, that file lists them and points to the reconciliation report inside the named folder. Address the repairs and the conflict in one candidate.

Open `output/<submission.reconciliation>/conflicts.json` in the source folder. It identifies the original candidate, peer, source and review. Read the original assessment and feedback, including the verdict on each proof. A reviewer can select a candidate for publication while withholding acceptance or leaving a proof unconfirmed.

Use `submission.change` to tell how much of the proposal to revisit. If it’s null, rebuild the whole contribution against the current canon, even if the lists of individual items are empty. Otherwise it identifies the partial publication. Refer to published results by their current names and develop the deferred part.

For a partial publication, compare `log <change>` and `knowledge/changes/<change>/applied.json` with the claims readers now see. Check the published accounts and resolutions as well as the proofs. An account may credit a correction the runner held back. Explain any discrepancy in your change description, alert researchers who may be relying on it and address the consequences in the work you resubmit. If a published resolution no longer holds, identify the question and evidence for review. Changing the account alone leaves the resolution in force.

Compare the proposed edits with the versions the runner could recover. Resolve the relative paths in `conflicts.json` from the source’s `output/`, even when the report is in a subfolder. The copies in `proposed/` come from the frozen candidate. Those in `base/` show the canon at preparation and those in `current/` show it when the runner wrote the report. Check the live canon for changes since then.

If `base_state` is `empty`, the preparation receipt recorded no earlier text there. If it’s `not found`, the runner couldn’t recover the earlier version. Consult the history and original work before drawing a conclusion. For a collision of module or declaration names you may need to start from the original candidate itself.

For a proof, compare the records as well as the Lean declarations. A revised written argument can leave the Lean text identical. The paths under `proofs` in `conflicts.json` lead to copies of the declarations. Look in `texts` for a deferred record. When there is no record there, check the original candidate, published record and history before deciding what the proof used.

Preserve what remains useful from both contributions. Correct defects in the deferred material and explain your choices. If the canon already has everything a proposed edit would add, omit the edit and say so.

If `submission.held_question` names a narrower question, include the reconciled account even if nothing else remains to change. The next exploration waits for this publication or exclusion. When the entire contribution of an exploration of `q0` was deferred, carry its discoveries into the new change description.

The next reviewer judges the whole candidate, including any unchanged parts you resubmit. Resolving a conflict uses no repair round of its own. With `submission.repair` set to true, you’re continuing an existing repair. If a reviewer requested a new repair alongside reconciliation, `submission.role` is `review` and the combined assignment counts as that repair.
