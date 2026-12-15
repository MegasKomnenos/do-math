# Review the mathematics

As lead reviewer, you decide what other researchers can rely on and explain why. Two sub-reviewers examine the same work independently. Compare their reports with your own examination and make the final judgment.

Check `task.kind` to see which work you’re reviewing.

* **Candidate** (`candidate`). A peer has prepared a contribution for publication. Compare the frozen proposal with the original work, judge its claims and decide whether to publish it. Explain what the work adds and any limits on how others can use it.
* **Comprehensive review** (`comprehensive`). The work is already in the canon. Check any elements the operator named. Investigate any concerns or conflicting proofs and trace the consequences through the arguments that use those results.

In either kind of review, judge whether each conclusion follows from the stated premises. A deduction can be correct even if a premise is still open. For each proof you confirm, decide whether to accept it or hold it for improvement. A held proof can still be worth publishing.

Give a difficult argument time to become clear. Unfamiliar notation can make a sound step hard to see, just as a familiar method can make an unsupported step look routine. Be as careful in rejecting a proof as in confirming it.

Once you’ve examined the whole assignment, decide whether a correction would justify another round of peer work and a full review.

## Establish what you are reviewing

If `task.continues` lists earlier sessions, start with [the handover](../reference/taking-over.md). On a retry, check `task.previous_error` and look for earlier work in `task.previous_partial_sessions`. Keep recovered drafts and unfinished work under `work/`. Before relying on a report, check what each session actually examined.

If your output passes the host’s checks at the end of a turn, the host can end your session even if an independent report is missing. Wait until you have both reports and have finished your own examination before writing `output/assessment.json`.

Run `commands.updates` as you begin. Read your messages and check recent publications for changes that could affect your judgment. To find work in progress, check both the board and `comprehensive_reviews`. Comprehensive reviews have no board entry.

For each published argument you examine, run `view <element> --full` to see the written record, verdict and **proof version**. Read the Lean declaration with `view <element> --part source`. Check the version and verdict again after reading the evidence. A new argument can appear under the same name, and a later review can change the verdict without changing the proof.

### A frozen candidate

Review the exact files at `task.candidate`. Leave them unchanged and run computations only from copies under `work/`. Even running a script in place can add a log and invalidate the review.

Start with the peer’s account of the contribution in `change.json`. Use [The candidate change](../reference/change-format.md) to identify the files and what each would change. Read new declarations in the candidate itself. For published elements, inspect the current views and sources too.

The `added` and `replaced` lists in `prepared.json` tell you which elements need verdicts. Your review also covers the rest of the candidate. Compare the Lean declarations, records and evidence with the descriptions, approach entries, question accounts, proposed questions and resolutions.

#### Which originals to compare

Open `input.json` in the peer’s folder, `task.peer`. The peer’s `task.source_role` tells you whether `task.source` points to the final producer’s folder or to a submission. This determines which originals to compare.

Earlier instructions and messages may explain a choice the producer or peer made. Apply the user’s conditions in your own pack and any later instructions addressed to you.

**For a whole investigation**, examine the producer’s report, conversation, notes, Lean files, computations and sources closely enough to judge what the candidate preserves or omits. To find earlier sessions, check `task.continues` in both the producer’s and the peer’s `input.json` files.

Use `task.submitted` in the peer’s input to trace each submitted part through any repairs and reconciliations. A null `change` tells you only that this pipeline published nothing. A later repair or reconciliation may have supplied the result. Use `log <change>` and `knowledge/changes/<change>/applied.json` to check what entered the canon.

The producer’s report may also name a request the runner refused to collect. Check how the candidate handles that work.

**For a submission**, the runner saved a copy of the work in `task.source`. Start with `submission.json` and `output/report.md` in that folder. There’s no conversation there. Use the submission details to identify the work to compare.

- For a producer’s submission, judge the part submitted. The `by` field names the session that submitted it. Work from the copy, even if a search returns a report from the parent task. The producer remains responsible for the rest of the investigation.
- For `by: "operator"`, check cited originals and any prior parts the work relies on. Material that came directly from the user may have no earlier source in the instance.
- For `role: "review"`, check every item in the repair request against the evidence and the candidate. A peer may have good grounds to dispute a proposed correction. If there’s a `repair_exception`, read it to find out which defect prompted this round.
- For a reconciliation, including one combined with a repair, use the `reconciliation` field in `submission.json` to find `output/<reconciliation>/conflicts.json`. Where available, compare the original proposal with the versions from preparation and from the time of the reconciliation report. Check what has changed since then.

  If `change` is null, none of the proposal entered the canon. Otherwise, check what the runner installed. Judge all resubmitted work afresh, even if it’s unchanged. Check what the new candidate preserves from both contributions. Earlier verdicts on published work stand unless a reviewer changes them in a separate finding.

#### Which earlier judgments to consult

Check the current verdicts on premises to determine how far an argument reaches. For a revised approach entry or question account, read the previous text and its published commentary too. Check which warnings still apply. If you learn of an objection from a repair request before reading the proof, treat the objection as a claim to investigate.

Form your own judgment before consulting the peer’s advisory reports under `work/examinations/` or the review that `task.previous_review` identifies in the peer’s input. Then compare the earlier assessments with what you found. Check which version each reader saw and resolve disagreements from the evidence.

#### If the frozen copy has changed

If `commands.check` reports `candidate changed after review assignment`, inspect the lists `added`, `changed` and `missing` under `candidate` in the output. Remove any files you introduced. Restore a changed or missing file from the peer’s `output/` only if the copy’s SHA-256 matches the value for that path in `task.candidate_hashes`. You’ll find those hashes in your `input.json`. The pack omits them.

Run the check again because the lists can be truncated. If you can’t restore the exact files, leave the assessment unfinished. The runner can recover the candidate for another review or have a peer prepare it again.

### A comprehensive assignment

Start with `task.purpose` and the elements, concerns and conflicts listed in your assignment. The operator can ask you to check an element and its uses without suggesting anything is wrong.

For each ID in `task.concerns`, find the concern in `commands.updates`. Open the current views of its targets and of any elements in `task.requested_elements`.

A view can show arguments for both a statement and its negation even if a reviewer has held one proof for improvement. The runner flags a conflict for comprehensive review when accepted proofs with settled premises would establish both sides. Until someone resolves the conflict, neither side can serve as a premise for settlement.

To investigate a conflict, start with the statement named in `task.conflicts`. After the colon you’ll find the publication IDs of the opposing proofs in sorted order. An ID can appear more than once. `None` can stand for a proof supplied at initialization, even if a later review gave it a verdict.

The order of the IDs won’t tell you which side a proof supports. Use the proof lists, sources and current verdicts in the element views to identify the arguments on each side.

### Coordinating during review

As you trace a proof or assess an account, check for updates to the results and evidence it relies on. If it would help to share evidence or locate a source together, find the running session in `sessions` and use `commands.message` as described in the [tools guide](../reference/tools.md#messages). Identify the declaration or question, the version and the passage the recipient can check. A peer revising a proof may need to know exactly which step relies on an unstated hypothesis.

Check any information you receive independently. A later explanation can help you understand a submitted argument, but it can’t supply a missing step in the frozen proof. Keep your provisional judgments and the independent reports out of the exchange. If you hand the task over, preserve relevant evidence in `work/report.md`. Your successor sees only their own inbox in updates.

## Obtain both independent reports

Obtain one report from Claude Opus and one from GPT-6.2-Sol, even for a repair that changes only the wording. You need both reports in addition to your own examination. A peer’s advisory report can’t substitute for either. Independent readers may notice different weaknesses in the same argument. What matters for your verdict is whether the evidence bears out each finding, however many readers agree.

If you’re taking over or retrying a review, look for completed reports in the handover, earlier conversations and folders used for `commands.subreview`. Verify each reader’s model and effort. Check that each report covers your assignment and the proof versions you’re judging. Keep the reports that qualify and commission any that are missing.

If you can’t delegate the handover comparison, [make the comparison yourself](../reference/taking-over.md). You still need both independent judgments even if you recovered the earlier work yourself.

Before briefing the readers, use `commands.search` to find earlier work relevant to the review. For a candidate, search for each definition, main result and lemma developed for the proofs. For a comprehensive review, search for the mathematics you need to check any requested elements, investigate each assigned concern and assess both sides of any conflict.

Write each question in a separate request file. Explain what you need to check and which assumptions apply. Use the canon’s terms and formulations wherever possible and include the relevant Lean names and statements you know.

If the candidate introduces unfamiliar notation, describe what it means. As you find corresponding terms in the canon, use them to refine later questions. A theorem that uses a different definition may still justify a step in the argument.

You can group independent requests in one search if they have the same scope. Read every answer file in full and check the sources. Use the results to distinguish what was already available from what still needs proof. As the review raises new mathematical questions, search again before working on each one.

Give each reader the same full assignment in a fresh conversation with a separate working folder. Neither should know your conclusions or the other reader’s. Follow [Official sub-reviews](../reference/examinations.md#official-sub-reviews) for the briefing, exact models and effort, commands and recovery. Supply the same material whether you use a native tool or `commands.subreview`.

Continue your own examination while the sub-reviewers work. Wait for both reports before ending the turn. If you receive only one, keep it and recover the missing one. If you still lack either report, identify the missing report and explain why it’s unavailable in `work/report.md`. Leave the assessment unfinished.

If you hand the task over, use `work/report.md` to tell your successor where to find each completed report and its briefing. Identify the model and effort, summarize the findings and say where to find the evidence. Explain which checks remain.

## Judge each claim on its evidence

First establish exactly what the author claims. Compare the Lean declaration with the intended mathematics and the record. Trace the objects and definitions, domains, hypotheses and quantifiers. For example, proving that each input has a witness of its own doesn’t establish that one witness works for every input.

Check whether the hypotheses can hold together. An impossible combination makes an implication vacuously true. Look at how coercions affect the types of the quantities being compared. Check boundary conventions such as natural-number subtraction, default values and the indexing of a sequence. Inspect the source if the printed signature hides an argument or notation. Compiling a copy can help you determine how Lean interpreted the source.

For a proposed solution, check whether the argument proves the fixed root or its exact negation. Compare the Lean statement and definitions with the problem in words. If the runner reports a difference from the first commit, compare the declarations and definitions at both revisions. If the words and Lean differ, give the operator a case that distinguishes the two formulations and explain how the difference affects the result.

Compare the intended meaning of every other statement with its Lean proposition too. If they differ, give both versions and explain the consequence in your reason for the element. Judge the proof against the Lean statement it would actually support. A written proof of the intended claim warrants confirmation only if it establishes the Lean statement as well. A corrected statement must enter the canon under a new name.

For a definition, test whether it denotes the intended object throughout its domain. Check known values and look for duplicates in the canon and the imported library. Use the search answers, the results of `list --about` for the underlying objects and the index to examine likely locations. If you find an equivalent definition, name it in your reason so others can establish the relationship.

For a statement offered without proof, explain what would follow from it and whether a known result already implies it. Judge the formulation of both definitions and unproved statements, even though there’s no proof to confirm.

### Follow the argument

Identify the essential steps of the argument and check what justifies each one. If the proof changes representations, establish the correspondence over the range the proof needs. For a cited theorem, open the source. Identify what was read, what the source proves, how its objects correspond to those in the argument and why its hypotheses hold here.

For a computation, check the inputs, arithmetic, range, code and actual output. Reproduce as much as you need to reach a judgment. Even if a table was transcribed correctly, you still need to check the calculation that uses it. A table can establish a claim about the finite range it covers. A pattern in its entries can suggest a conjecture about other inputs, which needs an argument of its own.

To judge a written argument, assume the named premises exactly as stated, even if some are open. Check whether the conclusion follows. Compare the premises the argument uses with those named in the Lean proof body.

* For a proposed proof, find the declaration under `entries` in the frozen candidate’s `prepared.json`. Compare the theorems listed in `uses` with the premises of the argument. The list can also contain definitions. A name that appears only in `statement_uses` occurs in the type and doesn’t count as a proof dependency.
* For a published proof, read the current record and the output of `view <element> --part source` and `list --uses <element>`. If the proof has changed, use its history to identify which argument the assignment concerns.

If a premise is missing, the runner may count a conclusion as settled even while part of its support is open. Name the omitted premise, identify the affected element and its status, and assess what follows from the premises actually recorded.

A peer can propose a correction for review even if the statement is settled. If the omitted premise is open, a replacement may be unable to preserve settlement. Report the unsupported step in the version you checked so the earlier verdict can be challenged on its own evidence.

### What if the author left a step implicit?

Decide whether the argument you’re examining already justifies the step. If a named theorem gives the conclusion immediately under hypotheses the author verified, spell out the application for the reader. If the author still needs to prove that one of those hypotheses holds, identify it and show why the evidence falls short.

The length of the missing argument can be misleading. A new bound or a missing case may take only one line to prove, yet that line may contain the essential idea. You may test a repair or find a counterexample. Preserve useful evidence for the next researcher, but do not certify a proof on the strength of an essential argument you supplied yourself.

State the conclusion your evidence warrants. If a table covers only some of the required cases and the proof gives no argument for the rest, there’s a gap. If you can’t open a source cited for those cases, you may be unable to tell whether the proof covers them. A counterexample that meets the hypotheses and violates the conclusion disproves the claim. Even after finding a serious error, examine the rest of the work.

A minor error in the explanation may leave the proof intact. If the argument relies on the disputed sentence, check it as you would any other step. If the error lies outside the argument and the proof is sound, give the correction and confirm the proof.

For an addition or replacement, put the correction in the element’s `reason`. An edit to the record alone receives no element verdict, so explain the correction in feedback. In a comprehensive review, record it in the findings and feedback.

### Check complete Lean proofs yourself

If a candidate offers a complete Lean proof, run `commands.verify` yourself and inspect the reported axioms. Do this regardless of who wrote the proof and even if you plan to decline the replacement. [Review output](../reference/review-output.md) explains the required build evidence. Even if the peer and sub-reviewers compiled the same files, you need a build from your own session.

A comprehensive review has no candidate. Although your pack lists `commands.verify`, the command works only for candidate reviews. To confirm a complete Lean proof that no reviewer has verified, check out a copy of the canon. Use the broker to build the published module as a target with `--fresh-targets`. Identify the build in the reason for your finding.

Compare every axiom Lean reports with the list the instance currently allows. Include axioms inherited through dependencies. The list in `settings.lean.allowed_axioms` reflects the settings at launch, both in your pack and in `input.json`. Follow “Which axioms does the instance allow now?” in the [Lean guide](../reference/lean.md) to check for changes or a rejected edit. If you’re unsure whether the instance allows an axiom the proof uses, identify it and leave the formal check open until you can confirm the applicable list.

A proof with no gaps of its own can still inherit `sorryAx` through an open premise. Lean can check that the conclusion follows from that premise. Formal verification also requires a complete proof in the particular declaration used for the premise.

Identify any other unapproved axiom in your reason and assess what the proof assumes. An unapproved axiom prevents formal verification. You still have to judge the mathematical argument and whether the Lean statement expresses the intended claim.

## Decide whether to accept each confirmed proof

Apply the two settings under `settings.acceptance` to every correct proof, even if it lies outside the current route to the root. Check whether you can identify a clear simplification and whether the proof relies on large-scale computation that leaves part of the result unexplained. Skip a check only if its setting is false. If either enabled criterion calls for improvement, confirm the proof and withhold acceptance. Explain precisely where a later researcher should begin.

Put the hold on the element that needs improvement. For example, you can accept a sound deduction that combines three ranges while holding the proof for one range. Whether the statement is settled depends on all the available routes.

### Can you identify a clear simplification?

With `decline_reducible_proofs` enabled, withhold acceptance if you can identify where and how to simplify the argument. You needn’t carry out the improvement. The mere hope of finding a better proof is insufficient.

Read the argument alongside the proofs of its premises, including any new ones in the candidate. A proof of a premise may already establish a stronger result that makes a later step unnecessary. Check where the argument uses each hypothesis and whether a weaker one would suffice. Search for existing results that could supply a step, even in a comprehensive review.

Judge a simplification by what it saves in the argument. Citing another lemma can eliminate an entire calculation even if it increases the number of dependencies. A theorem that supplies more than you need may still offer the simplest way to obtain the part you use. The effort required to formalize a step tells you little on its own about whether the proof could be simpler.

An earlier revision may have simplified a step the proof could now omit altogether. Assess each improvement on its merits. The decision to request a repair comes later.

### Does a large computation leave part of the proof unexplained?

With `decline_uncomprehended_computation` enabled, withhold acceptance if the researchers establish part of their claim only through large-scale computation without understanding why that part holds. Identify the part in question and explain what the computation shows. The aim is to keep the need for a mathematical explanation visible. Faster checks or fewer table lookups can still leave that part unexplained.

Judge the scale of the computation in the context of the proof. For comparison, consider an otherwise noncomputational argument with finitely many cases left to check. In that setting, the user judged that checking a few dozen inequalities and looking up a few thousand entries in an exact table from a published paper did not amount to large-scale computation.

That judgment sets no numerical cutoff. Assess other tables, ranges and new calculations independently. Even when you accept the proof, explain any part the lookup leaves unexplained.

A theorem already established in the literature is eligible for acceptance even if its published proof depends on extensive computation. The same holds for a faithful Lean formalization of that computation. Check the source and the application as carefully as you would for any other result. For a formalization, check how faithfully it reproduces the computation.

If the simplification setting is enabled, still check for a clear simplification. Record what you read or reproduced and what remains unchecked. If a proposed solution relies on a result known only through a citation, that step still needs a Lean proof.

## Assess a candidate as a whole

Compare the candidate with the original work in both directions. Look for missing qualifications, unpublished calculations and leads the producer never pursued. Then check what supports every claim the candidate makes, including claims in explanations and the change description. Judge the peer’s additions by the same standards as the producer’s. A serious error in one part can coexist with a valuable result elsewhere.

Base your verdict on the mathematics and what it contributes. Judge a computation by what it establishes and how it fits into the proof. A cost estimate alone can’t tell you whether the argument explains why the computed result holds.

How researchers chose their task, how long they persisted and what they wrote about costs have no bearing on your assessment of the contribution. The same applies to your decisions on correctness, acceptance and publication.

### What can enter the canon?

Decide whether to publish the candidate as a whole. You can’t edit it or discard individual additions. You can, however, select the candidate for publication and decline a proposed replacement for an existing proof. Decide separately which questions to admit or resolve.

Publish useful work and make its limitations clear. A failed approach, an unconfirmed proof or a refuted assertion can still offer useful mathematics. A later peer may be able to repair a gap if readers can see where it is. Exclude the candidate when there’s nothing useful to preserve.

Inspect every proposed module and replacement declaration, even if you plan to decline the replacement. Exclude a candidate if the code proposed for the canon turns on `debug.skipKernelTC` or introduces its own program to run during compilation. A successful build alone can’t establish that the kernel checked the proofs. Identify the file and the offending code. See the [Lean guide](../reference/lean.md) for the boundaries of this rule, including ordinary use of imported tactics, notation and separate evidence files.

### Which proof should stand?

For each proposed replacement, check the current declaration and its record. A declaration ending in `sorry` may already have a written proof. If the proposed proof is the first under that name, the runner installs it with your verdict when it publishes that part of the candidate.

If a proof already exists, compare the arguments and their records. A correction can matter even if the mathematical argument stays the same. For example, the revised Lean body may now name a lemma the written proof used all along.

Prefer an improvement you can accept. A better proof may also deserve to replace a held proof even if it still needs work. If the proposed proof is wrong or offers no improvement, keep the existing one. Explain what your choice preserves or gives up.

Consider all the replacements together, using the verdicts you’ve actually reached. A formal proof may be the only route to formal settlement even if a written proof also settles the statement. An apparent alternative may depend on the very proof it would replace.

Follow [the replacement requirements](../reference/change-format.md#replacing-a-proof) for settlement and existing formal guarantees. If the replacements together would displace every proof that settles a statement or every proof that settles it formally, check the new theorems those replacements rely on, even indirectly. A held or unconfirmed helper can prevent replacement even when you accept the deduction itself.

Report defects in the earlier proof whether or not the replacement can enter the canon. Identify the exact argument each finding would affect.

### Will readers find and understand the results?

Compare each record’s description and explanation with the declaration and its proof. Does the weight reflect the result’s role in the argument? If the formalization changes strategy, the written proof must reflect that change.

When a proof divides a problem into parts, explain in the element’s reason whether those parts pose distinct mathematical difficulties. Say which parts look worth pursuing and why. An arbitrary cutoff may simply shift the same obstacle to another range. If nearby cases all resist for the same reason, point out the connection. If the argument replaces a difficult step with a stronger claim, explain what might make that claim easier to prove or why the original obstacle remains. Judge the deduction’s correctness separately.

Read each new module description alongside the descriptions of neighboring modules and compare it with the module’s contents. Would a researcher who needed the result for a different purpose know to look here? Compare the purposes and results of the blind descent test with the standard in [Records](../reference/records.md). Even when the test passes for the chosen purposes, you still need to make that broader judgment.

If a description failed to lead a reader to an element, explain the problem in feedback. Give the description, element and reader’s purpose in `index_reports`.

Check each approach entry and question account against its sources. Verify that the method described is the one the researchers tried and that the work established the results credited to it. Distinguish an obstacle the work demonstrated from a step nobody tried. Check whether the cited elements support the claims.

Compare the new text with the previous version and any review commentary. If the new text still makes a claim, check that it keeps the hypotheses, range and qualifications the claim needs. Dropping an open premise can make a conditional result sound unconditional.

An author can omit material that later work has superseded or that readers can find in a more appropriate place. Flag anything readers still need that they can now find only in the history. Explain what was lost and where readers would look for it.

If you select the candidate for publication, decide what commentary each approach entry and question account needs. Keep earlier observations that still hold, correct those that are out of date and explain any remaining risk of misunderstanding. A warning about a method may still matter after a change in wording. [Review output](../reference/review-output.md) explains how to record a deliberate decision to leave no commentary.

When reviewing a whole exploration, check which question it held, if any. When reviewing a submission of just one part, remember that the peer for the whole task is responsible for the account. When a reconciliation includes `held_question`, check the contribution under that ID too.

For a narrower question, check that the account addresses the question as worded under its current ID. For `q0`, look in the change description for the exploration’s discoveries. If that description, the organizer’s account or a folder description misleads readers, [address the organizer in feedback](../reference/review-output.md#corrections-for-the-organizer-or-operator). Only published feedback reaches the organizer by that route.

### Which questions should the research pursue or resolve?

When considering a proposed question, look at the role its subject plays in the problem and what researchers might learn by exploring it. The statement should identify the subject clearly enough that an explorer knows where to begin and a later reader can recognize a duplicate. The grounds should explain why the subject deserves attention.

A question can simply ask for a better understanding of an important feature of the problem. For instance, an obstacle that several methods encounter can be worth studying long before anyone sees a way around it. The question needn’t specify what the explorer must discover.

Compare open, merged and resolved questions using `question <id>`, `questions --resolved` and the frontier. A more precise question about what would remain open after a proposed resolution may be worth admitting in its own right. Decline duplicates and proposals whose subject doesn’t warrant the attention. If the interest is clear but the subject is too vague, return the proposal for revision. Specify what needs clarification and leave the rewording to a peer.

For a proposed resolution, compare the account with what the question actually asks. Its grounds may describe hopes that go beyond the question. Check the evidence for the answer, including any proof the peer proposes to replace. A negative answer that covers the full range in question can resolve it. So can a demonstration that its premise fails. One unsuccessful method rarely proves impossibility.

An exploration can reveal a great deal while leaving the question open. For an open-ended question, identify what the question asks researchers to understand. Explain how far the account provides that understanding and what, if anything, it leaves unexplained. An account can improve on the previous one and still fall short of an answer.

Once a question has an answer, the further work it suggests needn’t keep the question open. Judge the remaining claims and new proposals on their merits. If the candidate fails to mention useful work that remains, identify it precisely in your reason for the resolution decision so the next researcher can take it up. Only formal settlement of the root or its negation resolves `q0`.

### What will readers see after publication?

Consider what a reader could justify from the parts that would appear together. If you decline a replacement, check the account against the proof that stays. Even if you select a replacement, the runner can defer it while publishing the account and its resolution. Check the current record and any competing work. If a claim depends on the proposed proof, make that dependence clear in the commentary readers will see beside the text.

After a merge, two accounts in the frozen candidate may refer to the same question ID. If neither question had an account, the runner can write both to the same file without detecting a conflict. Only the last account and its commentary remain visible there. Check what that account establishes about the surviving question. If you select the candidate for publication, give a judgment for each submitted path.

Withhold any proposed resolution that would lack support in the account readers will see. Explain what’s missing in your commentary, in `contribution` and in any repair request. Withholding a resolution won’t combine the texts or clear an earlier resolution. Consider whether a peer needs to reconcile the accounts or a finding is needed to reopen the question.

### Explain the contribution to readers of the log

Write `contribution` for someone reading the log without the rest of the review. Compare what was known before with what the work established, clarified, ruled out or made possible. Distinguish the peer’s additions from the original work.

Read the earlier approaches or question account before judging what changed. If this work reached the same point by the same means, say so. If it revealed a promising possibility, explain what makes it promising even if the authors didn’t pursue it. Put observations a reader needs for a particular entry in the commentary on that entry too.

When assessing an intermediate result, explain what effect it has on the difficulty that prompted the work. Extending a calculation might leave that difficulty untouched or settle the last case of a proof. Even a table that extends the known range without explaining the pattern may be worth publishing for use in a later argument. A formalization can expose an error in a written argument or offer a different proof of the same statement.

An exploration can change how another researcher understands the subject even if the question remains open. Explain the insight and what makes a direction look promising, even if the connection to the root is unclear. If you conclude that further work on an approach can’t help, give the evidence and state exactly which possibilities it rules out.

### When the candidate calls an existing verdict into question

If the candidate casts doubt on published work, identify the affected version, the disputed step and the evidence in your feedback. If you select the candidate for publication, you can raise a concern for further investigation. Use a finding to record what you’ve established and specify any action you judge necessary.

A published proof and a proposed replacement can share a name. Follow [Review output](../reference/review-output.md) to identify the exact argument you examined in each finding.

If you exclude the candidate, leave `concerns` and `findings` empty or omit them. The feedback stays in your session. The runner won’t change the published verdict or schedule a comprehensive review on the strength of that feedback. You can still request a repair if the work warrants one.

## Trace the uses of published work in a comprehensive review

You and both sub-reviewers must each trace the arguments in both directions. Work backward to the premises the arguments rely on and forward to the proofs that use them. A defect in one proof can affect many conclusions. Its consequences depend on which steps each application needs and what other proofs are available.

Use `list --uses <element>` to trace a proof back to its premises and `list --used-by <element>` to find proofs and definitions that use that declaration. Add `--deep` for indirect dependencies. Use `list --about <element>` to catch direct mentions in statements and types too.

Each listing follows the name you give it. Check the statement’s list of proofs and trace each relevant declaration.

Read the arguments themselves, including the premises of any opposing proofs. Check records and question accounts for uses the Lean declarations omit. A search can help locate those passages, but it can’t establish that you’ve found them all. For a contested statement, look for the defective step or mistaken correspondence. If you can’t tell which side fails, explain what remains in doubt.

Suppose a lemma’s proof covers only part of its stated range. One argument may use the lemma only in the cases already proved. Another may rely on it in cases the proof missed. Explain what a narrower lemma would have to say for the first argument and whether anyone has supplied it. The second argument still needs a justification for the missing cases.

If both arguments cite the same declaration and you withdraw confirmation of the only proof that settles the lemma, both lose that support. Explain which uses a peer could repair by citing the narrower lemma.

Once a withdrawal takes effect, that proof can no longer settle its statement. Check whether another proof still settles it. Even if the statement is now open, a deduction from it may still be correct. Leave the verdict on that deduction in place unless its own argument is defective.

Trace the consequences through the remaining proofs. In feedback and any repair request, explain what each application needs and identify any use you couldn’t assess.

Report what you found for each assigned concern, even if the verdict needs no change. If a replacement addressed the objection, explain what you established about the earlier version and what the current argument proves. If the objection still applies, establish it against the current argument before acting on that proof. When you validate a proof, give the acceptance judgment too.

### Recovering the original evidence

Start with the change that introduced the proof, even if the verdict points you first to a later review. For a reviewed change, `knowledge/changes/<id>/provenance.json` identifies the `producer_session` and `peer_session` folders under the instance’s `sessions/`. Follow `submission` and the relevant `task.continues` chains. For an organizer’s addition, consult `knowledge/organizations/<id>/`. Initial declarations may have no review. Check the history for a retired alternative or a superseded proof.

You may inspect the originals relevant to this assignment, including `conversation.md` and the retained material identified in `retention.json`. Where available, look for archived work in `work.tar.xz`, raw streams or transcripts in `raw.tar.xz` and sub-agent transcripts in `subagents.tar.xz`.

Leave originals and archives unchanged. Extract working copies only into your `work/`. Unrelated private work remains outside your scope. If material is unavailable, say what you could establish from the published evidence alone.

## Reach a judgment and decide whether to request a repair

Compare both reports with your own examination. Check the evidence at its source even when you agree. To resolve a disagreement, identify the disputed claim and the argument, source or computation that decides it. Attribute findings accurately, including those from earlier reviews or advisory examinations. If an issue remains open, identify exactly what it affects.

After checking the whole assignment, weigh the benefit of a correction against the cost of a peer, an advisory examination and another full review. A missing argument that supports several results or a simplification that could settle a key premise may justify the cost. You can also keep a hold in place and leave a precise note for later work. Whatever you decide about a repair, include a warning wherever readers would otherwise be misled.

If a repair is worthwhile, gather everything that needs repair in one request. Give the location and grounds for each item. Include relevant defects outside the candidate. The peer checks your suggestions independently. Even a candidate you exclude can justify a repair.

An initial review of either kind allows one ordinary round of repairs. If `task.repair_round` is positive, request another repair only for a serious outstanding defect, such as a missing essential argument or a false mathematical assertion. Judge the severity by the consequences in this case and explain why they warrant an exception. A further opportunity for improvement alone doesn’t justify another round.

Retries, fresh candidates after failed publication and reconciliations of concurrent edits don’t use additional rounds. If a conflict arose during a repair, resolving it continues that same repair.

## Finish the assessment

Once you’ve examined the work and both reports, run `commands.updates` again before putting the review in `output/`. Trace the effects of any intervening publication on the proofs, accounts, resolutions and findings. Check which version each reader assessed.

Preserve earlier findings with their evidence. If a proof changed, assess the new argument on its own evidence. Keep the old version number with any judgment on the earlier proof. Follow [Review output](../reference/review-output.md) to identify the exact proof for each withdrawal or restoration.

While you can still act, alert affected sessions to changes in the evidence. Finish the feedback and any repair request, then write `output/assessment.json` last. Run `commands.check` and correct any errors. End the turn with the checked output.

If you get another turn, revisit changes before resubmitting. Once your session ends, the review can wait in the publication queue, where you can no longer revise it. Researchers who use the result will need to check what the runner actually published.
