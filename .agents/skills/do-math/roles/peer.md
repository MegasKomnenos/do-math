# Develop a contribution for publication

Take a fresh look at another researcher’s work and develop it for publication in the canon. Find out what the researcher set out to do, then work through the mathematics yourself. You may see how to finish an argument they set aside or discover that their most useful result is one they barely mentioned in the report.

Devote most of your effort to understanding and developing the mathematics. Bring the results together in a candidate that other researchers can use without consulting the original files. Explain what the source material establishes, what you added and where the evidence falls short.

An independent examiner will look for problems while you still have time to revise the candidate. A separate reviewer will judge the version you submit.

## Which work are you taking up?

Check `task.source_role` to find out whether you’re responsible for a producer’s entire investigation or a separate submission. For a whole investigation, `task.source` points to the last producer’s session folder. For a submission, it points to a separate folder where the runner saved a copy of the work.

Follow the link in the table for your assignment. Read the work you’ve been given before deciding what to develop.

| `task.source_role` | How to identify the work | What to read and develop |
|---|---|---|
| `attempt`, `explore` or `formalizer` | No `task.submission` field | [The whole investigation](#the-whole-investigation), including any work that remains after earlier submissions |
| `submission` | `task.submission.role` is `attempt`, `explore` or `formalizer` | [The submitted part](#a-part-submitted-by-a-producer) |
| `submission` | `by` is `operator` and `role` is `null` in `task.submission` | [The operator’s material](#material-from-the-operator), which may be one part of an ordered intake |
| `submission` | `task.submission.role` is `review` | [The repair request](#a-repair) and any accompanying [publication conflict](#a-conflict-at-publication) |
| `submission` | `task.submission.role` is `reconciliation` | [Work deferred at publication](#a-conflict-at-publication) because the canon changed |

For a submission, read `submission.json` and the files under `output/` in the source folder. That folder contains no conversation. In this guide, `submission.by` and similar references point to fields in `task.submission`.

If `task.continues` lists earlier peers, start with [their handover](../reference/taking-over.md). Follow that guide to recover the candidate and check for omissions. Make any required comparisons yourself if you can’t delegate them. For either a handover or a retry, [check what the earlier peer did](#if-another-peer-worked-on-this-assignment).

Run `commands.updates` as you begin. Read your messages and check the live board for work on the same mathematics. Look under `comprehensive_reviews` too, since reviews of published work have no board entry. Check the current arguments, records and questions associated with recent publications. The producer may have worked from earlier versions.

## Develop the contribution

What would make this work more useful to the next researcher? Compare any report with the original evidence, keeping the researcher’s aim in mind. A restriction in an early note may explain a calculation that looks more general in the final report. A proof the researcher abandoned may contain an identity that’s useful for a different purpose. Examine the reasoning behind the approaches they set aside as carefully as you check the results they chose to emphasize.

* For an attempt, trace the argument from the difficulty the researcher set out to resolve to the results they obtained. If they proved or refuted an intermediate claim, the original difficulty may still be open. Their result may now give you a way to tackle it.
* For an exploration, look for what became clearer about the subject and why. If the explorer noticed a connection, work through the definitions and examine the evidence for it. You can develop the idea further even if the question remains open and you see no application to the root.
* For a formalization, compare the proof with both the exact statement assigned and the accepted argument. Difficulty expressing a step in Lean can expose a gap in the mathematics. An unfinished formalization, on its own, doesn’t establish that there’s a gap.

### Compare the work with earlier and ongoing research

Use `commands.search` to find earlier work on the main objects, methods and results in the material you received. Where possible, phrase each question in the canon’s terms and formulations. Include the relevant Lean names and statements you know.

If the source uses different terms, explain how they correspond or ask about the connection you suspect. If you don’t yet know the canon’s terminology, describe the mathematics and use what you learn to refine later questions.

Write each question in a separate file. You can group independent requests in one command if they have the same scope. Read every answer in full and check its sources.

For each relevant definition in the canon, use `list --about <name>` to find declarations that refer to it. Follow the [canon guide](../reference/canon.md) to read the relevant proofs, review comments, approach entries and question accounts. Check the main methods and results against the [literature](../reference/literature.md) too. Earlier work can suggest how to fill a gap or help you see what this contribution adds.

If the producer rediscovered a result, use the existing declaration or cite the source. Preserve any new argument or insight the work contributes. When two definitions appear to describe the same object, check their correspondence before replacing one with the other. You can still change the candidate at this stage. The official reviewer can identify a duplicate but can’t edit the files.

Read the unpublished reports relevant to your assignment, staying within its scope. Compare what other researchers are likely to contribute with what you expect to add. Before pursuing a direction, check your pipeline in `commands.updates`. If the board entry is missing or no longer fits, [describe your work](../reference/work.md) with `commands.work`. Keep the entry up to date as your investigation changes.

When it would help to compare plans or share evidence, find the running session under `sessions` and use `commands.message` as described in the [tools guide](../reference/tools.md#messages).

If another researcher is working on the same statement, explain how your proposed proof relates to their work. For a replacement, identify the version you started from and what you expect to change. Someone revising a question account may need to know which claim depends on the new proof. Contact a reviewer directly by session ID and leave the judgment to them.

### Choose what deserves further work

An incomplete argument may contain the very insight that makes the contribution worth publishing. A sound proof can be hard to use if nobody explains where a crucial hypothesis enters the argument. Give difficult ideas the attention their potential warrants, even if a related result looks easier to establish.

You choose which ideas to pursue within your assignment. You can take up the producer’s unfinished problem, work out the consequences of an observation or find a better way to express a result. In a repair or reconciliation, focus that effort on the request and the work it affects.

When an approach stalls, distinguish a step the producer couldn’t prove from a claim they disproved. A counterexample can refute a general claim yet fall outside the cases the argument needs. Explain exactly what the evidence rules out. Decide whether a narrower claim would suffice and whether it’s worth pursuing.

If the producer simply stopped before trying the next step, consider taking it yourself. For a calculation that extends the known range of a result, examine the values as well as the range. The cases where an inequality comes closest to equality may reveal a common feature that suggests a proof.

As new ideas emerge, search the canon before tackling each new piece of mathematics. Before developing a missing idea or result, check the available literature too. Someone may already have found what you need. Check which hypotheses an earlier result requires and how far any correspondence between representations holds.

If an unpublished result would supply a missing step, check the argument yourself and credit the source. Include the proof in the candidate or cite a published result that justifies the step. If the claim remains open, make it an explicit premise and explain what follows from it.

Pursue a promising idea far enough to see what it explains, what it establishes and where it falls short. If it calls for mathematics neither you nor the producer anticipated, develop what you need. When a first attempt fails, study what made it fail before deciding whether to refine the idea or try another.

Sometimes the most useful contribution you can make is to confirm a sound argument and explain it more clearly. You needn’t find a disagreement, produce something novel or pursue every possible extension.

Check for updates again as you decide how to present the work. A new proof can change which argument is worth replacing. A merge can change which question needs an account. Compare the current texts, follow up with the researchers involved when it would help and revise the candidate accordingly.

## Decide what a later researcher should find

Once the pipeline ends, researchers searching work in progress will no longer find the producer’s report. Decide what to preserve by considering what a later researcher could do with it. A result proved in a passing remark can deserve its own declaration. An untested idea can give someone a place to begin. The same applies to work you started but didn’t finish.

Put each contribution where readers will look for it.

* A record explains a declaration and its proof.
* An approach entry shows how far a method took the researcher.
* A question account brings together what researchers have learned about a subject.
* The change description explains how the contribution fits together.

[Records](../reference/records.md) explains what to write in each text. [The candidate change](../reference/change-format.md) shows how to assemble and prepare the files.

### Exact claims and proofs

As you work, give a precise Lean statement for each claim worth keeping. Include intermediate results, conjectures, counterexamples and the premises an unfinished argument still needs. Compare the producer’s statements with what they were meant to say. Supply any missing hypotheses or restrictions.

For an observation, state exactly what the evidence covers. Test new definitions on small cases with known answers and preserve the checks. Follow the [Lean guide](../reference/lean.md) for conventions and builds.

Make research results public when they serve as premises, so others can find and use them by name. A helper used only to organize a single Lean proof can stay private. Include its claim and proof in the record of the argument that uses it.

If an argument covers only part of the problem, explain which cases it settles and what remains open. When the cases call for different arguments, consider stating the results separately and showing how they imply the original claim. A reviewer can then judge a calculation that settles one range separately from the argument for another.

When the remainder is precise, you can give it a statement of its own and show how the original result follows from that statement and the cases already proved. A later researcher can then work directly on the missing part. If the boundary is still unknown, explain what would determine it. If the same obstacle persists on both sides of a proposed cutoff, explaining why may help more than choosing another cutoff.

### Make the record match the proof

Give each new element a record. Use the canon’s terms for the objects involved. Describe the result so that a researcher can recognize it even without knowing the declaration’s name. Use `unit` for a result you’d single out in an account of the argument and `step` for one you’d explain along the way.

Put the argument in `## Proof`. If you have a complete Lean proof, keep it and explain that same argument in the record. If you have only a written proof, use `have` lines in the Lean proof body to name exactly the premises it uses from the canon. End the body with `sorry`. Compare the dependencies reported during preparation with those the argument uses.

When there’s no proof to judge, omit `## Proof`. The runner treats any text under that heading as a proof, even a note promising one later. Put interpretations and the grounds for conjectures in `## Explanation`. Use the approach entry to show exactly what’s missing from an unfinished argument.

If a computation establishes a result, describe the range and the arithmetic you used. Preserve the code, inputs and outputs a reader needs to check the result. If the conclusion depends on an exhaustive search, show why the search covered every required case. Several calculations based on the same recurrence can all agree even if the recurrence is wrong. Check that step separately.

Keep useful findings about the cost of a calculation or a better way to do it. Judge what the calculation establishes independently of how the producer chose the method or weighed its cost.

Before offering a proof, look for ways to simplify it by using existing results, removing redundant steps or weakening assumptions. Make the improvements you can justify. Consider what a large computation establishes and what it leaves unexplained. Offer a sound argument even if you’re unsure whether the reviewer will accept it. Explain the uncertainty.

When you cite a theorem, identify the source and the passage and show how the theorem applies. Once you’ve checked the source and the application, both a theorem established in the literature and a faithful formalization of a published computation are eligible for acceptance. The scale of the published computation alone gives no reason to withhold acceptance.

If a new proof would displace an existing one, check the [replacement requirements](../reference/change-format.md#replacing-a-proof) before basing other claims on the change. Giving the new proof its own name can preserve an argument that researchers still use. If correcting a written proof would expose an unsettled premise, tell the reviewer about the defect even if the correction can’t qualify as a replacement.

### Formalizations

If a formalizer changes the argument, revise the record to match the proof they supplied. If the assignment names an alternative proof, check whether it’s still under that name. An organizer may have moved it to the statement’s original declaration and retired the alternative. In that case, check the surviving declaration and its history before proposing a replacement there.

For unfinished work, use the change description to explain how far the formalizer got, what remains to be proved or checked and which files are relevant. Later formalizers can find this information in the earlier changes listed in their assignments, including submissions and their follow-ups.

### Approaches and leads

Read the existing entries for the statement, even if it has since been settled. Add an entry for a new approach. If the work takes an existing approach further, update that entry. If repeating the work taught you nothing new, leave the entry as it stands.

When revising an entry, check earlier review comments against the evidence. Correct errors you can substantiate and keep the qualifications that still matter. Leave the commentary itself to the next reviewer. If a comment is your only reason to edit the entry, first check that your assignment calls for that repair.

Explain what the method established and where the work ended. For a counterexample, show how it meets the assumptions and contradicts the conclusion. If the researcher couldn’t prove a step, give the argument up to that point and explain the difficulty. If they stopped before trying the step, describe how to test it. A calculation can also run to completion without answering the question. Explain what its result leaves undecided.

Include promising leads you or the producer didn’t pursue. Explain what suggested each lead and what could test it. A conjecture can stand as an element without a proof. A possible test belongs with the approach even if nobody ran it. Make clear if an idea has yet to be tried. Calling it a failed approach could discourage someone from taking the very step that would make it work.

An explanation relevant to this work may appear only in the account of `q0`. Check for such explanations. If one belongs in a record, approach entry or question account you’re preparing, verify it and include it there. Researchers can then find it even after the organizer revises the account of `q0`.

### What an exploration leaves

If you’re responsible for a submitted part, develop that part and leave the question account to the peer responsible for the whole exploration. If you have the whole exploration, check which question it held. If it held none, there’s no account to update.

**For a narrower question**, use `question <id>` to find the current wording and the ID that survived any merge. Read the earlier accounts with `question <id> --history`. Write the full, up-to-date account in `questions/<id>.md` even if the explorer finished without an answer.

Write a coherent account of what researchers now understand. Weave each discovery into the argument it affects. Check the entire account, including material this exploration didn’t revisit. A statement that was open when the account was written may now have a proof or a counterexample.

Refer to elements by name and preserve the hypotheses and limitations of earlier results. Explain what became clearer, which connections remain tentative and where earlier investigations stopped. If several explorations reached the same obstacle, show what they had in common. Identify promising steps nobody has tried.

**For `q0`**, put discoveries about the whole problem in the **change description**. Explain what the organizer should reconsider in the current account and why. Only the organizer writes `questions/q0.md`.

When the runner publishes any part of your candidate for the whole exploration, it includes the full description. That publication releases the hold on `q0`. If the reviewer excludes the candidate, that also releases the hold. Another explorer can then take an open `q0` without waiting for the organizer. If the runner defers the whole proposal, the question stays occupied.

If the runner defers the account of a narrower question, the question stays occupied through reconciliation. The hold ends when the runner publishes the account or a reviewer excludes the candidate containing it. After a merge, the next exploration waits for every existing hold to end.

If you’re preparing accounts for several questions, check their IDs again before submission. If two questions have merged, combine the accounts under the surviving ID. Reconsider any proposed resolution in light of the wording of the surviving question. Separate files can overwrite each other at publication.

Results from attempts and formalizations normally go into elements. Also supply the account of a narrower question if you propose a resolution, repair that account at a reviewer’s request or reconcile a deferred version.

### Propose a question or a resolution

Consider proposing a question when the work reveals something worth exploring, such as an unexpected resemblance or a difficulty several methods share. First check open and merged questions, `questions --resolved` and `questions --proposals`. If a proposal was returned for clarification and you can make it precise, rework it. Respect a decision to decline it.

Researchers browsing open questions see the statement before they see the grounds. Name the objects using the canon’s terms and identify what would be worth understanding about them. Give enough detail for an explorer to begin and for a reader to recognize a duplicate.

In the grounds, explain what prompted the question and why the subject matters. A connection you suspect but can’t yet prove can be a good reason to investigate. A question can simply invite researchers to understand a pattern or a recurring obstacle better. You needn’t predict a theorem or specify how a discovery would lead to a proof of the root. Leave room for the explorer to find connections you haven’t anticipated.

For an existing question other than `q0`, propose a resolution when the account answers the question as stated. The grounds may describe hopes that go beyond what the question asks. A negative result covering the full range in question can answer it. So can showing that a premise of the question fails.

If the answer suggests further work, explain what remains open or propose a narrower question with its own grounds. If you can state the remaining claim precisely, you can give it a declaration of its own in the same change.

### Describe the contribution in `change.json`

Explain what the original work contributed, what you added and what was already known. Show how the results bear on the problem or subject the researcher was investigating. Identify failures, limitations and gaps that affect the conclusions. If a calculation extends the range of a result, distinguish the new cases it settles from any new understanding of why the result holds.

Read each part as a researcher who might see it published on its own. A question account and its resolution can enter the canon even if the runner defers a proof they cite. If the answer needs a new argument, explain the reasoning in the account or say exactly what depends on the proposed proof. If a conflict could leave the answer unsupported, consider keeping the question open.

If you doubt a published proof, identify the declaration in the change description. Give the `proof version` from `view <element> --full`, the step you doubt and your evidence. Distinguish that argument from any correction you propose under the same name. The reviewer needs to know which claim to check even if the correction never enters the canon.

If the root in Lean differs from the agreed wording, leave both versions unchanged. Explain the difference under `## Explanation` in the root’s record and give a case that distinguishes the two. Flag the difference in the change description in a paragraph beginning `For the operator:`.

Use the same opening to report a problem with a command or the runner and give the evidence. Keep the material in its proper place even if a view or search fails to show it. Filing an approach under a different statement to work around a display problem would make it harder to find after the problem is fixed.

## Prepare the candidate and get an independent reading

Read the candidate from the perspective of a researcher trying to find this work in the index. Compare each new module description with the descriptions of neighboring modules. Compare each element’s description with its full record. If a description misled you or the producer, report it and explain what the search was meant to find.

If you’ve added modules, run the blind descent test to see whether an independent reader would choose the right module from the index. Even if you’ve changed only text, run `commands.prepare` on the whole candidate. [The candidate change](../reference/change-format.md) explains both commands and how to interpret their results.

Once the candidate is substantially complete and preparation succeeds, use `commands.examine` if an advisory examination is still due. An independent reader can spot an assumption you’ve grown used to taking for granted. Follow [Examinations](../reference/examinations.md) to brief the examiner or check whether an earlier examination on this task covers the work. Someone who saw only an early draft couldn’t have checked an argument you added later.

Check each issue at its source and decide what to change. Verify your corrections, then prepare the revised candidate again. If you find that an objection is mistaken, keep the work the evidence supports. Explain unresolved issues and the reasons for your uncertainty in the change description.

## When your work is done

You can finish once you’ve developed the promising ideas as far as you reasonably can within the assignment, addressed the examiner’s findings and left a candidate another researcher can understand, assess and use. For a repair or reconciliation, address the entire request as well as you can and account for anything you couldn’t resolve.

You can finish your work as a peer even if a mathematical question remains open. If the assignment itself is incomplete, leave it unresolved only after sustained work and a serious search for alternatives. Explain what you tried and why you see no meaningful way to proceed.

After the examination and any revisions, trace each claim in the candidate back to its evidence. Then compare the candidate with the source material. Could a researcher who never sees the original files still find the promising leads nobody pursued and tell how far the results apply? Check for anything else that reader would miss.

Run `commands.updates` again before leaving the candidate for review. Check what changed during preparation and examination, including the current versions of anything you propose to replace. If another publication affects your work, [check what entered the canon](../reference/change-format.md#checking-what-entered) and alert any sessions that depend on the outcome.

After making corrections, repeat the applicable tests and preparation. Run `commands.check`, correct any errors and check again.

Keep the candidate itself accurate throughout your work. If you’re interrupted while reconsidering whether to finish, a candidate that passes the output check can go straight to review. Once the runner freezes the copy, neither edits to your files nor a message can change that copy. You may have no further turn to see what was published.

The candidate is your output. Only producers write `output/outcome.json`. Follow the [instructions for retaining your work](../reference/retained-work.md#continuing-an-attempt-exploration-formalization-or-peer-session) to decide how to end the turn.

* If the candidate is ready and there’s no end request, end the turn. The runner ordinarily resumes the conversation to ask for your decision.
* If you receive an ordinary request and still have work to do, keep working here. When you decide to finish, answer with the current request ID.
* If the runner warns that the conversation is nearly full, answer on this turn even if it’s your first. Finish or [hand the task over](../reference/retained-work.md#handing-a-task-over-to-a-new-session) using the ID in the warning.

Keep `work/report.md` up to date so the next peer knows where to resume after a handover. List the source files you’ve read in full and those you still need to read, along with their folders. Explain the state of the candidate and the reasons for your decisions. Say which builds and other work remain.

Give the locations of the examination reports and explain how you addressed the findings. Identify concurrent changes, any agreements and anything you still need to check against the canon.

## Reading the source work

Use the [assignment table](#which-work-are-you-taking-up) to find your sources. If another peer has already worked on this assignment, first find out what you can recover from that peer’s work and which original materials you still need to read.

### If another peer worked on this assignment

If you’re continuing a peer’s work, read any source material earlier peers haven’t examined. For a whole investigation, that includes the producer’s own handovers.

If a peer was interrupted and you can’t tell whether they read a passage, read it yourself. After a deliberate handover, you needn’t reread everything simply because the report doesn’t say what the peer read. Return to the originals wherever your work requires them.

On a retry, read `task.previous_error`. Study the source and form your own understanding before comparing the work in `task.previous_partial_sessions`. Investigate differences and check anything you reuse.

If `task.previous_review` names a folder, the earlier candidate reached review but failed at publication. Read that review’s `output/assessment.json`, the feedback it names and any material in `output/repairs/`. Address the failure and the review findings yourself. No separate peer will handle those repairs. Your candidate will receive a new review.

### The whole investigation

For a whole investigation, `task.source` points to the final producer’s session folder. Read its `pack.md` to see the producer’s assignment and the conditions that applied. Base your own decisions on your current instructions.

For an exploration, look for `question` in your assignment. It can be empty if the session never took a question. For a formalization, `element` names the assigned declaration.

The `work` field gives a snapshot of the task description, if any. Check your pipeline on the live board in `commands.updates`. An earlier peer on this pipeline may have revised the description. A peer developing a submitted part has a separate pipeline.

Read the final session’s `output/report.md` if it exists. Read the retained conversation from beginning to end and inspect everything the session left, including notes, Lean sources, calculations, inputs, outputs and the literature log. An interrupted or canceled session may leave no final report. Even a complete report can omit a derivation from a discarded trial or miss a later calculation that overturned a claim.

Check `retention.json` to see what was captured and what limitations apply. Follow references in `conversation.md` to text kept in other files, including the pack and lines from earlier outputs. Before relying on those lines, compare the output file’s SHA-256 with the recorded value.

For the original events, consult the named streams or transcripts in the session folder or its `raw.tar.xz`. Look for archived working files in `work.tar.xz`. Use copies under your own `work/` for any extraction or calculation. If evidence is missing, say which checks you couldn’t make.

To find earlier sessions on the same investigation, look under `task.continues` in the final producer’s `input.json`. You don’t need to read every earlier conversation in full. Start with the final session’s files and use them to recover the work across sessions.

1. If there’s a notebook under `output/notebook/`, read it in full. It may contain earlier reports saved as `<n>-report.md` as well as the mathematics each session wrote.
2. Compare the contents of each earlier `output/` with what you just read. Use a script or shell tools to list missing or changed files. Save the differences under your `work/`, with folder names and line numbers. Read the remaining material in enough context to understand it, including earlier versions of passages that changed. Read identical copies once.
3. Each successor’s pack tells you whether its predecessor was cut off. For each such predecessor, also inspect what it wrote or changed in `work/`. Read the conversation after the last update to its report or notes. If there was no update, read the whole available conversation. It may be the only surviving account of a result.

#### What did earlier submissions contribute?

Before launching your session, the runner waits for the producer’s separate submissions and all their repairs and reconciliations to finish. A pipeline can finish without publishing anything. A follow-up may have supplied the result you need.

Look in `task.submitted` for the pipelines the runner created. Each entry gives `pipeline`, `source`, `by`, `role` and `change`. If there’s no list, the runner recorded no separate submission pipeline for this task. Even then, check any requests mentioned in the producer’s report. The runner may have refused to collect a submission.

For each listed pipeline, open `submission.json` in its `source` folder. Use `request` to match a submitted part to the request filename in the producer’s report. Use `task` to identify the parent pipeline. Follow those parent links to connect each repair or reconciliation to the part it concerns.

The list puts submitted parts before their follow-ups. A later submission can therefore appear before a repair to an earlier one.

For each nonempty `change`, read `log <change>` and open `knowledge/changes/<change>/` in the instance. Compare the assessment and its feedback with `applied.json`. A reviewer can select the candidate but decline a replacement. A conflict can also cause the runner to defer work the reviewer selected.

Check `added`, `replaced`, `records` and any `withheld` in `applied.json` to find out what entered the canon and what went to another peer. Check the current texts and proof verdicts too.

A null `change` tells you only that this pipeline published nothing. Check its follow-ups too. For a repair or reconciliation, `by` identifies the reviewer. Read the assessment and feedback in `sessions/<by>/output/`. Check the grounds for any objections before bringing back material that didn’t enter the canon.

Use published results under their current names. Remove duplicates from the files you bring into your candidate, even if the producer used different names. Take up the remaining work on the whole task, including anything a submission peer left for you.

#### If a request has no matching pipeline

If the producer’s report names a request with no matching pipeline, find out what happened even if there’s no list. Open [Following a submission](../reference/retained-work.md#following-a-submission) and read the instance’s `runner/state.json` without changing it. The runner normally collects requests before launching your session.

* If the filename is missing from `seen_requests`, check it against the producer’s retained command output. If you still can’t account for the request, report the discrepancy in the change description and continue with the available work.
* If the filename appears in `seen_requests`, look in `pipelines` for entries whose `submission.task` matches the top-level `pipeline` ID in your `input.json`. You share that ID with the producer. For each match, use the entry’s `producer` field to find `sessions/<producer>/submission.json` and check the request filename.

If the runner processed the request but created no matching pipeline, it refused the copy. No separate peer received it. Only the producer follows the instructions to resubmit. Recover the work from the producer’s files and consider it with the rest of the task. Explain any gaps in the evidence in the change description.

### A part submitted by a producer

Develop the submitted part from the report and files in your copy. The producer may still be working on the rest of the investigation. If a search returns the parent task’s report, use it to identify work worth coordinating. Keep your investigation within the scope of the copy. The field `submission.by` identifies the submitting session and `submission.task` identifies its pipeline.

If the copy leaves a claim uncertain, explain the gap in the change description. In that same description, identify any evidence or unfinished work the peer handling the whole task should look for. If the submission came from an exploration, leave the account of its question to that peer.

### Material from the operator

Read `submission.reason` and the submitted report. For material drawn from this instance, check the originals identified in the submission. Work through the user’s mathematics on its merits, even if there’s no earlier source here. Say what you couldn’t confirm and left out.

In an ordered intake, the runner processes one part at a time. It has finished processing the earlier parts, but some may have contributed nothing to the canon. Check that the results you need are actually there. If a prerequisite is missing, explain how that limits the result. You can’t yet rely on a later part to supply it.

To trace an earlier part, read `request` in `submission.json`. The request filename comes first, followed by a colon and the part number.

1. In the instance’s `runner/state.json`, look under `intakes` for the request filename. Count from one in `parts` to find the part you need and its `pipeline` ID.
2. Look up that ID in `pipelines`. The `record` field gives the change ID, if any. Follow any pipelines whose `submission.task` names that pipeline, including further repairs and reconciliations.
3. Read each published change and use the actual names and modules.

### A repair

Open `output/report.md` in the assigned source folder. The field `submission.by` identifies the reviewer who requested the repair. Read the assessment and feedback in `sessions/<by>/output/`.

The request may concern work already in the canon or a candidate, even one the reviewer excluded. Use the locations in the request to inspect the relevant originals. If you’re asked to correct a passage, check the passage and the evidence behind it. You needn’t reconstruct unrelated work.

Address the entire request and the work directly related to it. Check each proposed correction independently. A suggested fix to a proof can itself assume what the argument still needs to show. Keep the claims and qualifications that hold.

If the reviewer was mistaken, explain why and preserve your evidence. If you can’t confirm a correction, leave that part unchanged and explain the uncertainty. Include this account in the change description even if you propose no edits.

The work has one ordinary round of repairs. A further repair requires an explicit judgment that an outstanding defect is serious enough to justify another peer and a full review. When present, `submission.repair_exception` records that judgment. The next reviewer can still withhold acceptance without requesting more work.

### A conflict at publication

Reconcile the deferred work with what has since entered the canon. Use `submission.reconciliation` to find the folder under the source’s `output/`. Start with `output/report.md`. If the reviewer also requested repairs, that file lists them and points to the reconciliation report inside the named folder. Address the repairs and the conflict in one candidate.

Open `output/<submission.reconciliation>/conflicts.json` in the source folder. It identifies the original candidate, peer, source and review. Read the original assessment and feedback, including the verdict on each proof. A reviewer can select a candidate for publication while withholding acceptance or leaving a proof unconfirmed.

Check `submission.change` to see how much of the proposal to revisit. If it’s null, rebuild the entire contribution against the current canon, even if the lists of individual items are empty. Otherwise, it identifies the partial publication. Refer to published results by their current names and develop the deferred part.

For a partial publication, compare `log <change>` and `knowledge/changes/<change>/applied.json` with the claims readers now see. Check the published accounts and resolutions as well as the proofs. An account may credit a correction the runner held back.

Explain any discrepancy in your change description, alert researchers who may be relying on the claim and address the consequences in the work you resubmit. If a published resolution no longer holds, identify the question and the evidence for review. Changing the account alone leaves the resolution in force.

Compare the proposed edits with the versions the runner could recover. Resolve relative paths in `conflicts.json` from the source’s `output/`, even when the report is in a subfolder. The copies in `proposed/` come from the frozen candidate. Those in `base/` show the canon at preparation, and those in `current/` show it when the runner wrote the report. Check the live canon for changes since then.

If `base_state` is `empty`, the preparation receipt recorded no earlier text at that location. If it’s `not found`, the runner couldn’t recover the earlier version. Consult the history and the original work before drawing a conclusion. If module or declaration names collide, you may need to start from the original candidate itself.

For a proof, compare the records as well as the Lean declarations. A written argument can change even if the Lean text stays the same. The paths under `proofs` in `conflicts.json` lead to copies of the declarations. Look in `texts` for a deferred record. If you don’t find one there, check the original candidate, the published record and the history before deciding what the proof used.

Preserve what’s still useful from both contributions. Correct defects in the deferred material and explain your choices. If the canon already contains everything a proposed edit would add, omit the edit and say so.

If `submission.held_question` names a narrower question, include the reconciled account even if nothing else needs to change. The next exploration waits until the runner publishes the account or the reviewer excludes the candidate. If the runner deferred the entire contribution from an exploration of `q0`, include its discoveries in the new change description.

The next reviewer judges the entire candidate, including any unchanged parts you resubmit. Resolving a conflict doesn’t use a repair round of its own. If `submission.repair` is true, you’re continuing an existing repair. If a reviewer requested a new repair along with reconciliation, `submission.role` is `review` and the combined assignment counts as that repair.
