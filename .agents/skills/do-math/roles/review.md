# Review the mathematics

As lead reviewer, you decide what other researchers can rely on and explain why. Two sub-reviewers examine the same work independently. Compare their reports with your own examination and make the final judgment.

Check `task.kind` to see which work you’re reviewing.

* **Candidate** (`candidate`). A peer has prepared a contribution for publication. Compare the frozen proposal with the original work, judge its claims and decide whether to publish it. Explain what the work adds and any limits on how others can use it.
* **Comprehensive review** (`comprehensive`). The work is already in the canon. Check any elements the operator named. Investigate any concerns or conflicting proofs and trace the consequences through the arguments that use those results.

In either kind of review, judge whether each conclusion follows from the stated premises. A deduction can be correct even if a premise is still open. For each proof you confirm, decide whether to accept it or hold it for improvement. A held proof can still be worth publishing.

Examine the whole assignment even if you find a serious error early on. Then decide whether a correction would justify another round of peer work and a full review.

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

Use `task.submitted` in the peer’s input to trace each submitted part through any repairs and reconciliations. For each nonempty `change`, use `log <change>` and `knowledge/changes/<change>/applied.json` to check what entered the canon.

A null `change` tells you only that this pipeline published nothing. A later repair or reconciliation may have supplied the result. If the candidate brings back work from that pipeline, examine the work yourself first. Then look up the `pipeline` ID under `pipelines` in the instance’s `runner/state.json`. Use its `review` field to find `sessions/<review>/output/assessment.json` and the feedback it names. Check whether any earlier objection still applies. The `by` field in `task.submitted` identifies the producer for the initial submission and the parent candidate’s reviewer for a repair or reconciliation.

The producer’s report may also name a request the runner refused to collect. Check how the candidate handles that work.

**For a submission**, the runner saved a copy of the work in `task.source`. Start with `submission.json` and `output/report.md` in that folder. There’s no conversation there. Use the submission details to identify the work to compare.

- For a producer’s submission, judge the part submitted. The `by` field names the session that submitted it. Work from the copy, even if a search returns a report from the parent task. The producer remains responsible for the rest of the investigation.
- For `by: "operator"`, check cited originals and any prior parts the work relies on. Material that came directly from the user may have no earlier source in the instance.
- For `role: "review"`, check every item in the repair request against the evidence and the candidate. A peer may have good grounds to dispute a proposed correction. If there’s a `repair_exception`, read it to find out which defect prompted this round.
- For a reconciliation, including one combined with a repair, use the `reconciliation` field in `submission.json` to find `output/<reconciliation>/conflicts.json`. Where available, compare the original proposal with the versions from preparation and from the time of the reconciliation report. Check what has changed since then.

  In `conflicts.json`, a null `change` means the runner deferred the entire proposal. Otherwise, `change` identifies the partial publication. Check what the runner installed and what the new candidate preserves from both contributions. Judge all resubmitted work afresh, even if it’s unchanged. Earlier verdicts on published work stand unless a reviewer changes them in a separate finding.

#### Which earlier judgments to consult

Check the current verdicts on premises to determine how far an argument reaches. For a revised approach entry or question account, read the previous text and its published commentary too. Check which warnings still apply.

Form your own judgment before consulting the peer’s advisory reports under `work/examinations/` or the review named by `task.previous_review` in the peer’s input. If a repair request alerts you to an objection first, treat it as a claim to investigate. Then compare earlier assessments with what you found, taking account of which version each reader saw.

#### If the frozen copy has changed

If `commands.check` reports `candidate changed after review assignment`, first move any `output/assessment.json` back under `work/`. Keep it there until you’ve checked the coverage of all three readings and obtained any missing reports. Otherwise the host could accept the assessment as soon as the files match.

Inspect the lists `added`, `changed` and `missing` under `candidate` in the command output. Remove any files you introduced. Restore a changed or missing file from the peer’s `output/` only if the copy’s SHA-256 matches the value for that path in `task.candidate_hashes`. You’ll find those hashes in your `input.json`. The pack omits them.

Run the check again because the lists can be truncated. The host checks the candidate before looking for your assessment, so you can expect a missing assessment error once the files match. If you can’t restore the exact files, leave the assessment unfinished. The runner can recover the candidate for another review or have a peer prepare it again.

Once the files match, check which versions you and each sub-reviewer examined. The file check can’t tell you what anyone read before the repair. Recheck any part of your judgment that may have relied on different material. Count an independent report only if you can establish that it covers the full assigned candidate. Follow [Obtain both independent reports](#obtain-both-independent-reports) to replace any report that falls short before submitting your assessment.

### A comprehensive assignment

Start with `task.purpose` and the elements, concerns and conflicts listed in your assignment. The operator can ask you to check an element and its uses without suggesting anything is wrong.

For each ID in `task.concerns`, find the concern in `commands.updates`. Open the current views of its targets and of any elements in `task.requested_elements`.

A view can show arguments for both a statement and its negation even if a reviewer has held one proof for improvement. The runner flags a conflict for comprehensive review when accepted proofs with settled premises would establish both sides. Until someone resolves the conflict, neither side can serve as a premise for settlement.

For each entry in `task.conflicts`, use the full string as the key in `task.conflict_proofs`. The `statement` and `negation` fields give the declarations on each side and their proof versions when the runner requested the review.

Use the proof lists, sources and current verdicts in the element views to check each argument. If a proof has changed, use its history and the original publication to identify the disputed step. Check whether it still occurs in the current argument. Tell both sub-reviewers which versions to compare.

### Coordinating during review

As you trace a proof or assess an account, check for changes to the results and evidence it relies on. If sharing evidence or locating a source together would help, find the running session under `sessions` and use `commands.message` as described in the [tools guide](../reference/tools.md#messages). Identify the declaration or question, the version and the passage the recipient can check.

Check any information you receive independently. A later explanation can help you understand a submitted argument, but it can’t supply a missing step in the frozen proof. Keep your provisional judgments and the independent reports out of the exchange.

If you hand the task over, preserve relevant evidence in `work/report.md`. Your successor sees only their own inbox in updates.

## Obtain both independent reports

Obtain two reports from Claude Opus, each from its own fresh conversation, even for a repair that changes only the wording. You need both reports in addition to your own examination. A peer’s advisory report can’t substitute for either.

If you’re taking over or retrying a review, look for completed reports in the handover, earlier conversations and folders used for `commands.subreview`. Verify each reader’s model and effort. Check that each report covers your assignment and the proof versions you’re judging. Keep the reports that qualify and commission any that are missing.

If you can’t delegate the handover comparison, [make the comparison yourself](../reference/taking-over.md). You still need both independent judgments even if you recovered the earlier work yourself.

Before briefing the readers, use `commands.search` to find earlier work relevant to the review. For a candidate, search for each definition, main result and lemma developed for the proofs. For a comprehensive review, search for the mathematics you need to check any requested elements, investigate each assigned concern and assess both sides of any conflict.

In each [request](../reference/canon.md#writing-a-request), explain what you need to check and which assumptions apply. If the candidate introduces unfamiliar notation, describe what it means. A theorem stated using a different definition may still justify a step in the argument.

Read every answer in full and check its sources. Distinguish what was already available from what still needs proof. As the review raises new mathematical questions, search again before working on each one.

Give each reader the same full assignment in a fresh conversation with a separate working folder. Neither should know your conclusions or the other reader’s. Follow [Official sub-reviews](../reference/examinations.md#official-sub-reviews) for the briefing, exact models and effort, commands and recovery. Supply the same material whether you use a native tool or `commands.subreview`.

Continue your own examination while the sub-reviewers work. Wait for both reports before ending the turn. If you receive only one, keep it and recover the missing one. If you still lack either report, identify the missing report and explain why it’s unavailable in `work/report.md`. Leave the assessment unfinished.

If you hand the task over, use `work/report.md` to tell your successor where to find each completed report and its briefing. Identify the model and effort, summarize the findings and say where to find the evidence. Explain which checks remain.

## Judge each claim on its evidence

Compare each Lean declaration with the record and the mathematics the author intended. Check the definitions, domains, hypotheses and quantifiers. For example, proving that each input has a witness of its own doesn’t establish that one witness works for every input.

Check whether the hypotheses can hold together. Inconsistent hypotheses make an implication vacuously true. Look at the types Lean uses after coercion and check conventions at the boundaries, such as how subtraction works on natural numbers or where a sequence starts. Check what Lean inferred from notation, coercions and default arguments. If another instance could change a definition’s meaning, check that the author specified the intended one. When imports change, check the definitions in modules that inherit those imports too.

For a proposed solution, check that the proof establishes the fixed root or its exact negation. Compare the Lean statement and definitions with the problem in words. If the runner reports a difference from the first commit, compare both revisions. If the words and Lean differ, give the operator a case that distinguishes the formulations and explain how the difference affects the result.

For any other mismatch, give both versions in your reason for the element and explain the consequences. Judge the proof against the Lean statement. Confirm a written argument for the intended claim only if it also establishes the Lean proposition. A corrected statement needs a new name.

For a definition, test whether it denotes the intended object throughout its domain. Check known values and look for duplicates in the canon and the imported library. Use the search answers, the results of `list --about` for the underlying objects and the index to examine likely locations. If you find an equivalent definition, name it in your reason so others can establish the relationship.

For a candidate, check any `matching_statements` in the receipt or your verification. Compare the premises and explain what a separate argument contributes or where it repeats earlier work. Judge the links the peer actually proposed.

For a statement offered without proof, explain what would follow from it and whether a known result already implies it. Judge the formulation of both definitions and unproved statements, even though there’s no proof to confirm.

### Follow the argument

Check what justifies each essential step. Give a difficult argument time to become clear. Unfamiliar notation can obscure a sound inference just as a familiar method can make an unsupported step look routine. Be as careful in rejecting a proof as in confirming it.

If the proof changes representations, establish the correspondence over the range it needs. For a cited theorem, open the source. Say what you read, what the source proves, how its objects correspond to those in the argument and why its hypotheses hold here.

For a computation, check the inputs, arithmetic, range, code and actual output. Reproduce as much as you need to reach a judgment. Check the transcription of a table separately from any calculation that uses it. A table can establish a claim over the range it covers. Extending a pattern to other inputs requires an argument of its own.

To judge a written argument, assume the named premises exactly as stated, even if some are open. Check whether the conclusion follows. Compare the premises the argument uses with those named in the Lean proof body.

* For a proposed proof, find the declaration under `entries` in the frozen candidate’s `prepared.json`. Compare `premises` with the argument. The runner follows `uses` through definitions as well. A reference confined to the type appears in `statement_uses` and doesn’t count as a proof dependency.
* For a published proof, compare `rests on` in `view <element> --full` with the written argument. Inspect the proof with `view <element> --part source` and follow any premises reached through definitions. If the proof has changed, use its history to identify which argument the assignment concerns.

If a premise is missing, the runner may count a conclusion as settled even while part of its support is open. Name the omitted premise, identify the affected element and its status, and assess what follows from the premises actually recorded.

A peer can propose a correction for review even if the statement is settled. If the omitted premise is open, a replacement may be unable to preserve settlement. Report the unsupported step in the version you checked so the earlier verdict can be challenged on its own evidence.

### What if the author left a step implicit?

Decide whether the argument you’re examining already justifies the step. If a named theorem gives the conclusion immediately under hypotheses the author verified, spell out the application for the reader. If the author still needs to prove that one of those hypotheses holds, identify it and show why the evidence falls short.

Even a single line proving a new bound or covering a missing case can contain the essential idea. You may test a repair or find a counterexample. Preserve useful evidence for the next researcher, but don’t certify a proof on the strength of an essential argument you supplied yourself.

### Distinguish a gap from an incomplete check

If a table covers only some of the required cases and the proof gives no argument for the rest, you’ve found a gap. If you can’t open the source cited for those cases, you may be unable to tell whether the proof covers them. A counterexample that meets all the hypotheses and violates the conclusion disproves the claim.

An error in the explanation may leave the proof intact. If the argument relies on the disputed sentence, check it as you would any other step. If the error lies outside the argument and the proof is sound, give the correction and confirm the proof.

For an addition or replacement, put the correction in the element’s `reason`. An edit to the record alone receives no element verdict, so explain the correction in feedback. In a comprehensive review, record it in the findings and feedback.

### Check complete Lean proofs yourself

If a candidate offers a complete Lean proof, run `commands.verify` in your own review session and inspect the reported axioms. This applies even if the peer or sub-reviewers compiled the same files, or you plan to decline a replacement. [Review output](../reference/review-output.md) explains the required build evidence.

A comprehensive review has no candidate, so `commands.verify` doesn’t apply. In either kind of review, you may need to confirm a proof already in the canon. If no reviewer has verified that version, check it out and build the published module and a [scratch file that prints the declaration’s axioms](../reference/lean.md#which-axioms-does-this-proof-use) together with `--fresh-targets`. Identify the build in your finding.

Compare every axiom Lean reports with the list the instance currently allows. Include axioms inherited through dependencies. The list in `settings.lean.allowed_axioms` reflects the settings at launch, both in your pack and in `input.json`. Follow “Which axioms does the instance allow now?” in the [Lean guide](../reference/lean.md) to check for changes or a rejected edit. If you’re unsure whether the instance allows an axiom the proof uses, identify it and leave the formal check open until you can confirm the applicable list.

A proof with no gaps of its own can still inherit `sorryAx` through an open premise. Lean can check that the conclusion follows from that premise. Formal verification also requires a complete proof in the particular declaration used for the premise.

Identify any other unapproved axiom in your reason and assess what the proof assumes. An unapproved axiom prevents formal verification. You still have to judge the mathematical argument and whether the Lean statement expresses the intended claim.

## Decide whether to accept each confirmed proof

Apply the two settings under `settings.acceptance` to every correct proof, even if it lies outside the current route to the root. Check whether you can identify a clear simplification and whether the proof relies on large-scale computation that leaves part of the result unexplained. Skip a check only if its setting is false. If either enabled criterion calls for improvement, confirm the proof and withhold acceptance. Explain precisely where a later researcher should begin.

Put the hold on the element that needs improvement. For example, you can accept a sound deduction that combines three ranges while holding the proof for one range. Whether the statement is settled depends on all the available routes.

### Can you identify a clear simplification?

With `decline_reducible_proofs` enabled, withhold acceptance if you can identify where and how to simplify the argument. You needn’t carry out the improvement. A general hope of finding a better proof is insufficient.

Read the argument alongside the proofs of its premises, including any new ones in the candidate. The proof of a premise may already establish a stronger result that makes a later step unnecessary. Check where the argument uses each hypothesis and whether a weaker one would suffice. Search for existing results that could supply a step, even in a comprehensive review.

Judge a simplification by what it saves in the argument. Citing one more lemma can eliminate an entire calculation. A theorem that proves more than you need may still offer the simplest way to obtain the part you use. The number of dependencies and the effort of formalizing a step tell you little on their own.

An earlier revision may have simplified a step you can now omit altogether. Assess the proof as it stands. Decide separately whether another round of repairs is worthwhile.

### Does a large computation leave part of the proof unexplained?

With `decline_uncomprehended_computation` enabled, withhold acceptance if the researchers establish part of their claim only through large-scale computation without understanding why that part holds. Identify what the computation establishes and what still needs a mathematical explanation. Faster checks or fewer table lookups may leave the same point unexplained.

Judge the scale of the computation in the context of the proof. For comparison, consider an otherwise noncomputational argument with finitely many cases left to check. In that setting, the user judged that checking a few dozen inequalities and looking up a few thousand entries in an exact table from a published paper did not amount to large-scale computation.

That judgment sets no numerical cutoff. Assess other tables, ranges and new calculations independently. Even when you accept the proof, explain any part the lookup leaves unexplained.

A theorem already established in the literature is eligible for acceptance even if its published proof depends on extensive computation. The same holds for a faithful Lean formalization of that computation. Check the source and the application as carefully as you would for any other result. For a formalization, check how faithfully it reproduces the computation.

If the simplification setting is enabled, still check for a clear simplification. Record what you read or reproduced and what remains unchecked. If a proposed solution relies on a result known only through a citation, that step still needs a Lean proof.

## Assess a candidate as a whole

Compare the candidate with the original work. Look for missing qualifications, unpublished calculations and leads the producer never pursued. Then check the evidence for every claim in the candidate, including claims in explanations and the change description. Apply the same standards to the peer’s additions as to the producer’s work. A serious error in one part can coexist with a valuable result elsewhere.

Judge a computation by what it establishes and how it fits into the proof. How researchers chose their task, how long they persisted and what they wrote about costs have no bearing on your assessment of the contribution or your decisions on correctness, acceptance and publication.

### What can enter the canon?

Decide whether to publish the candidate as a whole. You can’t edit it or discard individual additions. You can, however, select the candidate for publication and decline a proposed replacement for an existing proof or a correction to a published bibliography entry. Decide separately which questions to admit or resolve.

Publish useful work and make its limitations clear. A failed approach, an unconfirmed proof or a refuted assertion can still offer useful mathematics. A later peer may be able to repair a gap if readers can see where it is. Exclude the candidate when there’s nothing useful to preserve.

Inspect every proposed module and replacement declaration, even if you plan to decline the replacement. Exclude a candidate if the code proposed for the canon turns on `debug.skipKernelTC` or introduces its own program to run during compilation. A successful build alone can’t establish that the kernel checked the proofs. Identify the file and the offending code. See the [Lean guide](../reference/lean.md) for the boundaries of this rule, including ordinary use of imported tactics, notation and separate evidence files.

### Which proof should stand?

For each proposed replacement, check the current declaration and its record. A declaration ending in `sorry` may already have a written proof. If the proposed proof is the first under that name, the runner installs it with your verdict when it publishes that part of the candidate.

If a proof already exists, compare the arguments and their records. A correction can matter even if the mathematical argument stays the same. For example, the revised Lean body may now name a lemma the written proof used all along.

Prefer an improvement you can accept. A better proof may also deserve to replace a held proof even if it still needs work. If the proposed proof is wrong or offers no improvement, keep the existing one. Explain what your choice preserves or gives up.

Consider all the replacements together, using the verdicts you’ve actually reached. A formal proof may be the only route to formal settlement even if a written proof also settles the statement. An apparent alternative may depend on the very proof it would replace.

Follow [the replacement requirements](../reference/change-format.md#replacing-a-proof) for settlement and existing formal guarantees. If the replacements together would displace every proof that settles a statement or every proof that settles it formally, check the new theorems those replacements rely on, even indirectly. A held or unconfirmed helper can prevent replacement even when you accept the deduction itself.

For each replacement you select for publication, check `task.concern_targets`. For each listed concern, [read the evidence](../reference/tools.md#following-an-objection) in `commands.updates` and check whether the objection still applies to the proposed proof. Give a finding about `"candidate"` for each outstanding objection to the argument. Use `undetermined` if necessary. An objection to the statement itself remains separate even when it shares the same concern ID.

Report defects in the earlier proof whether or not the replacement can enter the canon. Identify the exact argument each finding would affect.

### Should a corrected bibliography entry replace the published one?

A candidate can correct a published bibliography entry under its existing key. The manifest lists each such key under `replace_bibliography`. If the corrected entry goes in, every citation of that key in the canon leads to it. That includes records whose `source` field names the key as the work that establishes their result.

Compare the corrected entry with the published one. The frozen `prepared.json` gives the published entry under `bibliography_bases` as it stood at preparation. Check the current `canon/bibliography.bib` too, since another publication may have changed the entry. Confirm in a registry or in the work itself that both entries describe the same work and that each corrected detail is right. Search the records, approach entries and question accounts for the key to see which work and version the citing texts rely on.

A correction that points existing citations to a different work or version changes what published texts claim. Such a work needs its own key. In your reason for each decision, say what you confirmed and what you couldn’t check. [Review output](../reference/review-output.md#corrected-bibliography-entries) explains how to record the decision.

### Will readers find and understand the results?

Compare each record’s description and explanation with the declaration and its proof. Does the weight reflect the result’s role in the argument? If the formalization changes strategy, the written proof must reflect that change.

When a proof divides the problem into parts, explain in the element’s reason whether the parts pose distinct mathematical difficulties. A cutoff in a calculation, for instance, can leave cases on both sides facing the same obstacle. Point out any such connection and say which parts look worth pursuing and why.

If the argument reduces a difficult step to a stronger claim, explain what might make that claim easier to prove or why the original obstacle remains. Judge the correctness of the reduction separately from its usefulness.

Read each new module description alongside the descriptions of neighboring modules and compare it with the module’s contents. Would a researcher who needed the result for a different purpose know to look here? Compare the purposes and results of the blind descent test with the standard in [Records](../reference/records.md). Even when the test passes for the chosen purposes, you still need to make that broader judgment.

If a description failed to lead a reader to an element, explain the problem in feedback. Give the description, element and reader’s purpose in `index_reports`.

Check each approach entry and question account against its sources. Is this the method the researchers tried? Do the cited elements establish the results the text credits to them? Distinguish an obstacle the work demonstrated from a step nobody tried.

Compare the text with its previous version and any review commentary. Check that the claims it retains still have the hypotheses, range and qualifications they need. Dropping an open premise can make a conditional result sound unconditional.

An author can omit superseded material or details readers can find in a more appropriate place. Flag anything readers still need that they can now find only in the history. Explain what was lost and where readers would look for it.

If you select the candidate for publication, decide what commentary each approach entry and question account needs. Keep earlier observations that still hold, correct those that are out of date and explain any remaining risk of misunderstanding. A warning about a method may still matter after a change in wording. [Review output](../reference/review-output.md) explains how to record a deliberate decision to leave no commentary.

When reviewing a whole exploration, check which question it held, if any. When reviewing a submission of just one part, remember that the peer for the whole task is responsible for the account. When a reconciliation includes `held_question`, check the contribution under that ID too.

For a narrower question, check that the account addresses the question as worded under its current ID. For `q0`, look in the change description for the exploration’s discoveries. If that description, the organizer’s account or a folder description misleads readers, [address the organizer in feedback](../reference/review-output.md#corrections-for-the-organizer-or-operator). Only published feedback reaches the organizer by that route.

### Which questions should the research pursue or resolve?

**For a proposed question**, consider what researchers could learn by exploring it. The statement should identify the subject clearly enough for an explorer to begin and for a later reader to recognize a duplicate. The grounds should explain why the subject matters to the problem.

A question can simply ask for a better understanding of an important feature of the problem. For instance, finding out why several methods fail at the same step can be worthwhile long before anyone sees a way past it. The question needn’t specify what the explorer must discover.

Compare open, merged and resolved questions using `question <id>`, `questions --resolved` and the frontier. Decline duplicates and proposals whose subject doesn’t warrant attention. If the interest is clear but the subject is too vague, return the proposal for revision. Specify what needs clarification and leave the rewording to a peer.

**For a proposed resolution**, judge the account against the question as worded. Its grounds may describe hopes that go beyond what it asks. Check the evidence for the answer, including any proof the peer proposes to replace. A negative answer covering the full range in question can resolve it. So can showing that a premise of the question fails. The failure of one method rarely proves impossibility.

For an open-ended question, explain what the question asks researchers to understand, how far the account supplies that understanding and what it leaves unexplained. A fruitful exploration can leave the question open.

Further work suggested by an answer needn’t keep the original question open. A sharper question about what remains may be worth admitting in its own right. Judge any remaining claims and new proposals on their merits. If the candidate overlooks useful work that remains, identify it precisely in your reason for the resolution decision so the next researcher can take it up.

Only formal settlement of the root or its negation resolves `q0`.

### What will readers see after publication?

Consider what a reader could justify from the parts that would appear together. If you decline a replacement, check the account against the proof that stays. Even if you select a replacement, the runner can defer it while publishing the account and its resolution. Check the current record and any competing work. If a claim depends on the proposed proof, make that dependence clear in the commentary readers will see beside the text.

After a merge, several accounts in the frozen candidate may address the same question. Assess each account and proposed resolution against the surviving question. If you select the candidate for publication, the runner defers them together for reconciliation. In your judgment for each submitted path, explain what the peer should preserve and where the evidence falls short.

Withhold any proposed resolution that would lack support in the account readers will see. Explain what’s missing in your commentary, in `contribution` and in any repair request. Withholding a resolution won’t combine the texts or clear an earlier resolution. Consider whether a peer needs to reconcile the accounts or a finding is needed to reopen the question.

### Explain the contribution to readers of the log

Write `contribution` for someone reading the log without the rest of the review. Read the earlier approaches or question account, then explain what the work established, clarified, ruled out or made possible. Distinguish the peer’s additions from the original work.

Judge an intermediate result by what it changes for the difficulty that prompted the investigation. Extending a calculation can finish a proof if it covers the remaining cases. A longer table that leaves the same difficulty open may still be worth publishing for use in a later argument.

For an exploration, explain what researchers can now understand about the subject, even if the question stays open and its bearing on the root remains unclear. For a formalization, explain how the Lean proof compares with the written argument. The formalizer may have exposed a gap or found a different proof.

If the work reached the same point by the same means, say so. If you see a promising lead the authors didn’t pursue, explain why it’s worth following. If you conclude that further work on an approach can’t help, give the evidence and state exactly which possibilities it rules out. Put observations a reader needs for a particular entry in the commentary on that entry too.

### When the candidate calls an existing verdict into question

If the candidate casts doubt on published work, identify the affected version, the disputed step and the evidence in your feedback. If you select the candidate for publication, you can raise a concern for further investigation. Use a finding to record what you’ve established and specify any action you judge necessary.

A published proof and a proposed replacement can share a name. Follow [Review output](../reference/review-output.md) to identify the exact argument you examined in each finding.

If you exclude the candidate, leave `concerns` and `findings` empty or omit them. The feedback stays in your session. The runner won’t change the published verdict or schedule a comprehensive review on the strength of that feedback. You can still request a repair if the work warrants one.

## Trace the uses of published work in a comprehensive review

You and both sub-reviewers must each trace the arguments in both directions. Work backward to the premises the arguments rely on and forward to the proofs that use them. A defect in one proof can affect many conclusions. Its consequences depend on which steps each application needs and what other proofs are available.

Use `list --uses <element>` to find the declarations a proof or definition uses directly and `list --used-by <element>` to follow references in the other direction. Add `--deep` for indirect dependencies. Use `list --about <element>` to catch direct mentions in statements and types too.

Each listing follows the name you give it. Check the statement’s list of proofs and trace each relevant declaration.

Read the arguments themselves, including the premises of any opposing proofs. Check records and question accounts for uses the Lean declarations omit. A search can help locate those passages, but it can’t establish that you’ve found them all. For a contested statement, look for the defective step or mistaken correspondence. If you can’t tell which side fails, explain what remains in doubt.

Once a withdrawal takes effect, that proof can no longer settle its statement. Check whether another proof still settles it. Even if the statement is now open, a deduction from it may still be correct. Leave the deduction’s verdict in place unless its own argument is defective.

Suppose two arguments rely on a lemma whose only proof covers just part of the stated range. If you withdraw confirmation of that proof, both arguments lose its support.

The first argument may use the lemma only within the proved range. Explain what a narrower lemma would have to say for that argument to work and whether anyone has proved it. If the second argument uses the lemma outside that range, identify the cases that still need justification.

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
