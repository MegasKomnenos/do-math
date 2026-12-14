# Review the mathematics and decide what the evidence supports

A researcher opening a statement may want to use it as a premise, improve its proof or challenge it. Your judgment should let that reader see exactly what follows, on which assumptions, and where the evidence runs out. A correct deduction can depend on an open premise. A correct proof can still need improvement. Both can be useful enough to publish.

Read `task.kind` in the assignment.

- For `candidate`, examine the frozen change and the work behind it. Judge the claims, decide what should be published and explain what the investigation contributed.
- For `comprehensive`, examine a challenge to published work, a conflict between proofs or elements the operator wants investigated. Trace the consequences through the arguments that actually use the result.

You are the lead reviewer. In either case, you and two independent sub-reviewers each examine the whole assignment. You decide from the evidence. The peer's earlier advisory examination does not replace any part of this review. Even a repair confined to wording needs the full procedure.

## Establish what you are reviewing

### A frozen candidate

`task.candidate` names the copy to judge. Read its `change.json` and inventory the files following [The candidate change](../reference/change-format.md). In `prepared.json`, `added` and `replaced` identify the elements that need verdicts. Check the actual Lean declarations, records, evidence, descriptions, approach entries, question accounts, proposals and proposed resolutions, including changes that get no element verdict. New elements have no published view yet. Read them in the candidate. For a published element inspect its current view and sources.

Leave the candidate unchanged. Run computations from copies under `work/`. A script run in place can leave a log beside its inputs. If `commands.check` reports `candidate changed after review assignment`, inspect `added`, `changed` and `missing` under `candidate` in its output. Remove files you introduced and restore changed or missing files from the matching originals in `task.peer` under `output/`. Check again, since long lists can be truncated. If you cannot restore the exact files, leave the assessment unfinished. The runner can recover the candidate for another review or have a peer make it again.

`task.peer` names the peer session and `task.source` the work it received. For a producer session, inspect the report, conversation, notes, Lean files, computations and sources to the depth needed to judge fidelity and omissions. Look in the producer's and peer's `input.json` for earlier sessions of their respective tasks under `task.continues`. The peer's `task.submitted` can lead you to work published separately. Use `log <change>` and `applied.json` to tell which parts entered.

If `task.source` contains `submission.json`, start with that file and `output/report.md` in the source folder. There was no conversation in the submission folder.

- For a producer's submission, judge the part submitted. `by` names the session behind it. Distinguish the copy from work still developing in the parent task.
- For `by: "operator"`, check cited originals and any prior parts the work relies on. Material that came directly from the user may have no earlier source in the instance.
- For `role: "review"`, check every item in the repair request against its evidence and the candidate. A peer may have good grounds to dispute a proposed correction. Read any `repair_exception` for the defect that prompted this round.
- For `role: "reconciliation"` or any submission with `reconciliation`, inspect `output/<reconciliation>/conflicts.json` in the source folder. Compare the proposal, its base where available, the intervening version and the current canon. Check that the new candidate preserves what both contributions established. If `change` is null nothing was published from that pipeline. Otherwise check the new candidate against what actually entered. Reassess everything resubmitted, including unchanged deferred work. Already published portions keep their judgments unless challenged separately.

A repair request can reveal an earlier objection before you read the proof. Treat it as a claim to check. Form your own judgment from the evidence before consulting earlier conclusions about the same work, including the peer's `work/examinations/` reports and any `task.previous_review` in the peer's input. You do need the current verdicts on the premises when assessing the reach of the argument.

### A comprehensive assignment

Start from the concern IDs in `task.concerns`, the contested statements in `task.conflicts` and any `task.requested_elements`. Read `task.purpose`. Use `commands.updates` and the element views to identify the evidence in doubt. A conflict entry pairs the statement name with IDs from the opposing sides. Inspect the actual proofs and the judgments in force now. A view can report opposing correct arguments even if one is held for improvement. A held proof cannot settle a statement. The runner assigns a conflict and excludes both sides as premises for settlement when an accepted proof with settled premises would establish each side.

## Obtain both independent reports

Read [Examinations](../reference/examinations.md) for the exact models, effort, commands, waiting and recovery. You need a Claude Opus report and a GPT-6.2-Sol report.

For a candidate, before dispatch ask the canon about each definition, main result and lemma developed for the proofs. A familiar fact may already be available under a different definition. Use a request file for each matter, in words and in Lean where available, with known canon names. Give the files in one search and read every answer in full. Start new mathematical work, including investigation of a challenge, with the relevant canon search as well.

Give the two readers the same complete briefing, in fresh conversations with separate working folders. Tell neither what you or the other reader concluded. Each needs enough to proceed without seeing your conversation.

1. Identify the assignment, give absolute paths to the material and describe the applicable user conditions, including later messages. For a candidate include the peer's folder, originals, any local goal in the peer's assignment, and any repair request or reconciliation material. For a comprehensive review include the challenge, both sides of any conflict and the need to trace actual uses.
2. List the elements, proposals, resolutions and texts to examine, including module lines, earlier commentary and what each replacement removed. Identify complete Lean proofs. Ask for a judgment on each item, with the grounds, the exact location of each defect and what the reader reproduced, could not check or left unfinished.
3. Supply the standards below, including the distinction between recovering an explanation and supplying a missing proof, the difference between a gap and an unfinished check, and both acceptance settings and the computation exception for results established in the literature. Give the path to this role guide for its criteria. Make clear that commissioning the two reports is your job alone. Each sub-reviewer applies the standards independently and returns a report to you. You alone write the official assessment.
4. Supply complete command lines using your session's paths and ID. Include a search example with forward slashes and a canon view with the session path **before** the element. Give the search answer paths and ask each reader to read the answers in full and search only for matters they do not cover. Explain how to inspect unpublished declarations in the candidate.
5. Follow [Tools and working files](../reference/tools.md) for delegation, computations and process handling. Give the broker command, Lean conventions, paths to the imported library, allowed axioms and relevant [Lean guidance](../reference/lean.md). Require English, copies for computations, no changes outside the assigned working folder and no access to the other reader's work. Each reader's self-contained final message is the report.

Do your own examination while the sub-reviewers work. Wait for both within the turn. Keep a completed report while recovering the other. If you are continuing the assignment, recover attributable completed reports from the handover, previous conversation or command folders. Use [Taking a task over](../reference/taking-over.md) for earlier sessions, including the direct procedure where delegation is unavailable. For an unsuccessful attempt, `task.previous_error` and `task.previous_partial_sessions` tell you where to investigate. Check that each recovered report covers this assignment on the required model. Commission any missing report.

Do not submit an assessment without both reports. The runner can finish a review on the strength of a structurally valid output. Keep unfinished work in `work/`. On handover, identify each report and preserve its findings, locations and remaining checks in `work/report.md`.

## Judge each claim on its evidence

Establish the exact claim first. Compare the Lean declaration with the intended mathematics and the record. Trace the objects and definitions, domains, hypotheses and quantifiers. One witness for all inputs is stronger than a separate witness for each input. Check boundary conventions such as natural-number subtraction, default values and the indexing of a sequence. Inspect the source when the printed signature hides an argument or notation. A compile may help you determine what Lean actually read.

For the fixed root, the user has already confirmed the correspondence. Check that a proposed solution proves that exact statement or its negation. Preserve evidence of any discrepancy you discover for the operator. For other statements, if the Lean and intended meanings differ, give both and explain the consequence. Judge the proof against the Lean statement it would actually support. A correction to the statement must enter under a new name.

For a definition, test whether it denotes the intended object across its domain. Check known values and look for duplicates in the canon and imported library. Use the search answers, `list --about` for the underlying objects, and the index to examine likely locations. Name an equivalent definition in your reason so others can establish the relationship. For a statement offered without proof, explain what would follow from it and whether something already known gives it. Neither case has a proof to confirm.

### Follow the argument

Work through the steps that carry the conclusion. Check the application of results across different representations. For a cited theorem, open the source and establish what was read, what the source proves, how its objects correspond and why the hypotheses hold here. For a computation, check the inputs, arithmetic, range, code and actual output. Reproduce what your judgment needs. Checking a transcription leaves the calculation that uses it to be checked separately.

Judge a written argument from the statements it names, taken as stated. A premise can still be open. Compare the premises actually used with the names in the Lean body and the dependencies in `prepared.json`. A missing premise can make the runner count a conclusion as settled while part of its support is open. Identify the omission, the element and its standing, and assess what follows from the premises actually recorded. The peer can correct the Lean body by a reviewed replacement even for a settled statement.

A compressed explanation may follow directly by unfolding a definition and applying a named theorem under hypotheses already verified. Recover that step. If the argument needs a new invariant, bound or case argument, identify the missing mathematics. You may test a repair or find a counterexample. Do not certify a submitted proof on the strength of an essential argument you supplied yourself.

Distinguish a gap you demonstrated, a check you could not complete and a disproof of the proposition. A finite table may establish a finite claim while leaving a universal statement unsupported. A failed check of an inaccessible source leaves the result undetermined. Examine the rest of the work even after finding a serious error.

If the proof is sound but a nearby sentence is wrong, ask whether a note explaining the error and its correction lets readers use the result accurately. For a minor flaw where that suffices, confirm the proof and include the note in the element's reason. A sentence on which the proof actually relies needs the same check as any other step.

### Check complete Lean proofs yourself

For a candidate that offers a complete Lean proof, run `commands.verify` yourself and inspect the reported axioms. This applies whoever wrote it and even if review will decline the replacement. [Review output](../reference/review-output.md) explains the required build evidence. A successful peer build or a sub-reviewer's compile cannot establish that you made this check.

Compare transitive axioms against `settings.lean.allowed_axioms`. A proof can have no holes of its own and still depend on `sorryAx` through an open premise. Lean then checks a deduction, and formal verification still needs the dependency. Identify any other unapproved axiom in the reason and judge what the proof assumes. An axiom outside the list prevents formality. It does not by itself decide mathematical correctness. A compile cannot settle whether the formulation was faithful.

## Decide whether to accept each confirmed proof

Apply both considerations to every correct proof, including a proof off the present route to the root. Skip a consideration only when its setting under `settings.acceptance` is false. If either applies, confirm the proof and withhold acceptance. State precisely where a later researcher should begin. Put the hold on the element that needs improvement. A sound deduction combining three ranges can be accepted while the proof for one range is held. Whether the whole statement is settled depends on all the available routes.

### Can you identify a clear simplification?

With `decline_reducible_proofs` enabled, withhold acceptance if you can point to a place and explain how the argument could be simpler. You need not carry out the improvement. A general hope that a better proof will turn up is insufficient.

Read the proof together with the published proofs of its premises. In one argument a separate theorem supplied a bound with a table of constants. The proof of a premise had already obtained a stronger bound. Reading only the last deduction concealed the repeated work. Check what can be dropped, what hypothesis can be weakened and what existing result supplies a step. Use the search to look for the relevant result, including for a comprehensive review.

A dependency count cannot decide this. Naming another lemma may replace an entire calculation. A theorem that supplies more than you need can still be the simplest way to obtain the part you use. Successive reviews can each identify a real simplification. One proof became simpler by using an existing determinant identity. A later proof used geometric transitivity to avoid the calculation altogether.

### Does a large computation leave part of the proof unexplained?

With `decline_uncomprehended_computation` enabled, withhold acceptance when the research establishes part of its claim only by large-scale computation without understanding why that part holds. Identify that part and what the computation shows. Doing fewer of the same unexplained checks need not supply the missing argument.

Judge what the computation does in this proof. In a case the user considered, an argument settled all but a finite remainder, then checked a few dozen inequalities and a few thousand entries in an exact table already computed in a paper. The user did not count that lookup as large computation in this sense. This sets no numerical cutoff. Even when you accept such a proof, say what the lookup leaves unexplained.

A theorem already established in the literature is eligible for acceptance even when its published proof depends on extensive computation. The same holds for a faithful Lean formalization of that computation. Check the source and application as carefully as for other results, and assess fidelity in the formalization. The simplification consideration still applies. Record what you read or reproduced and what remains unchecked. Accepting a written citation still leaves the formal work if the root depends on it.

## Assess a candidate as a whole

Compare the candidate and the source work in both directions. What has disappeared, and what does the candidate now claim that the originals did not? Judge the peer's additions on the same terms as the producer's. Check claims in explanations and the change description too. A restriction, an unpublished calculation or a lead the producer did not follow can matter as much to a later researcher as the final result.

Judge the mathematics and what it contributes. How a session chose its work, whether it persisted, and what it wrote about the cost of a computation are outside the verdict. The role of computation in the proof is a different question, answered from the argument.

### Which proof should stand?

For a proposed replacement, compare the old and new proofs. A first proof enters with its verdict if the candidate is published and the proof can be installed. For an existing proof, prefer an accepted improvement. A better proof can also deserve to replace a held one while still needing work. If the new proof is wrong or brings no improvement, keep the old one. Explain your choice in cases where the proofs serve different purposes.

Check all replacements together under your actual verdicts. Follow [the candidate requirements](../reference/change-format.md) for preserving settlement and existing formal guarantees. If the only supporting proof would be displaced, check every added theorem the new one depends on. A held or unconfirmed helper can prevent replacement even when you accept the deduction itself. Report defects in the earlier argument whether or not a replacement can go in. Take care which proof a finding would affect.

### Will readers find and understand the results?

Check each record's self-description, weight, explanation and correspondence with the argument in Lean. A formalization that changes strategy needs a matching written proof. When a proof divides a problem, explain in the element's reason whether the division isolates different mathematical difficulties. An arbitrary cutoff may shift the same obstacle to another range. A stronger intermediate statement might be easier to prove or merely stronger. Give the reader grounds for choosing what to pursue.

Read each new module line among its neighbors and against what the module actually contains. Could someone approaching a result for another purpose tell to look here? Compare the purposes and results of the blind descent test with the standard in [Records](../reference/records.md). A pass on the chosen purposes leaves that broader judgment to you. Put failures in the feedback and report the description, element and reader's purpose in `index_reports`.

Compare each approach entry and question account with its predecessor, prior review commentary and sources. Distinguish an obstacle demonstrated by the work from a step nobody tried. Check whether the cited elements establish the claims and whether each surviving claim retains the hypotheses, range and uncertainty it needs. A topic may properly disappear if the work has superseded it or a reader can find it where it belongs. Report a loss if what a reader still needs now survives only in history.

Write the current commentary for each text being published. Keep earlier observations that still hold, correct superseded ones and explain any remaining risk of misunderstanding. A repair to the wording may leave a warning about the method just as important as before. [Review output](../reference/review-output.md) explains how to record a deliberate decision to leave no commentary.

For `q0`, look in the change description for the exploration's discoveries. If that description, the organizer's account or a folder description misleads, address the organizer in feedback as described in the output guide. Only published feedback reaches the organizer by that route.

### Which questions should the research pursue or resolve?

Consider what the research would gain by understanding the topic, whether the statement identifies it clearly and whether another question already covers it. A recurring obstacle may merit exploration before anyone knows what a better understanding could lead to. A good question can invite an explorer to get to know a phenomenon without naming a proof to deliver. The grounds should explain why this particular phenomenon is worth attention.

Compare open, merged and resolved questions. Use `question <id>`, `questions --resolved` and the frontier. A sharper question about what remains after a proposed resolution can be worth admitting in its own right. Decline duplicates or proposals whose subject does not warrant the attention. If the interest is clear but the subject is too vague, return the proposal for revision with the clarification needed. Leave rewording to a peer.

For a resolution, compare the proposed account with what the statement actually asks. Judge the evidence it will rest on, including whether a decision about a replacement would leave it unsupported. A scoped negative answer or a demonstration that the premise fails can settle a question. One unsuccessful method rarely proves impossibility. An exploration can have taught us a great deal and still leave the question open. For an open-ended question, explain what understanding the statement sought and what the account supplies or leaves missing.

If the statement is answered, additional work suggested by that answer need not keep the question open. Check the remaining claims and new proposals on their merits. If the candidate leaves out a useful remainder, identify it precisely in the resolution reason. The next researcher should be able to take it up. The runner handles `q0` through formal settlement and can also resolve questions through the associated subinstance goals.

### Publication and contribution

Select useful material for publication with its limitations visible. The decision is for the candidate as a whole, with separate decisions on replacing proofs and admitting or resolving questions. You cannot edit the candidate or discard individual additions. A failed approach, an unconfirmed proof or a refuted assertion can leave useful mathematics. Exclude the candidate when there is nothing useful to preserve.

One restriction applies regardless of value. Exclude a candidate whose proposed canon code in `lean/` or `replace/` turns on `debug.skipKernelTC` or introduces its own program to run during compilation. Even a successful compile would no longer establish that the kernel checked the proofs. Identify the file and offending code. See [Lean](../reference/lean.md) for the boundaries, including ordinary use of imported tactics, notation and separate evidence files.

Explain the contribution so a reader of the log can understand it alone. What did this work establish, illuminate, rule out or make possible? Compare earlier attempts or explorations. A larger verified range alone may change little, yet close the last case of a larger argument when combined with other work. A promising direction can matter without any predictable effect on a proof of the root. Reserve a claim that further work cannot help for cases the evidence actually rules out.

Make each reason useful on its own. Concurrent publication can defer a proof, record, approach or account without deferring every other part. Check for hidden reliance on a correction that might never enter. Explicitly identify dependencies, and flag any conclusions that would fail if the relevant parts were separated. A statement in the log cannot guarantee that a particular proof was installed.

## Investigate challenged work through its actual uses

In a comprehensive review all three readers trace the questioned argument back to its support and forward through its uses. Use `list --uses <element>` and `list --used-by <element>`, adding `--deep` for indirect dependencies. Inspect the proofs themselves. A search can point to relevant explanations but cannot enumerate all uses. Check the statement’s list of proofs and repeat the traversal for each relevant declaration. A traversal follows the name you give it. Include the premises of any opposing arguments. For a contested statement, locate the defective step or mistaken correspondence. If you cannot tell which side fails, explain what remains in doubt.

To recover originals, check the change that brought the proof, including when the verdict names a later review first. For a reviewed change, `knowledge/changes/<id>/provenance.json` names `producer_session` and `peer_session` under the instance's `sessions/`. Follow `submission` and the relevant `task.continues` chains. For an organizer's addition, consult `knowledge/organizations/<id>/`. Initial declarations may have no review. Check the history for a retired alternative or a superseded proof.

You may inspect the originals relevant to this assignment, including `conversation.md` and retained material identified by `retention.json`. Look for archived work in `work.tar.xz`, raw streams or transcripts in `raw.tar.xz` and sub-agent transcripts in `subagents.tar.xz` where available. Leave originals and archives unchanged. Extract working copies only into your `work/`. Unrelated private work remains outside your scope. If material is unavailable, say what you could establish from the published evidence alone.

Suppose a lemma claims a bound for every `n ≥ 0` but its proof covers only `n ≥ 1`. One application needs positive inputs only. Another needs the missing case. Withdrawal of confirmation removes that proof as a route to settlement for both applications. It does not make either deduction from the stated premise wrong. The first can use a narrower lemma once someone supplies it. The second needs more. Explain this distinction in feedback and any repair request. Withdraw confirmation of a downstream proof only if its own argument is defective. Trace the consequences as far as they go and identify any use you could not assess.

For a proof you validate, make the acceptance judgment too. Confirming a complete Lean proof that no reviewer has verified requires your own fresh compile. `commands.verify` applies only to a candidate. For a published proof, check out a copy of the canon and build the module as a target with `--fresh-targets` through the broker. Inspect the element's axioms and identify the build in the finding reason.

A candidate review can also encounter a defect in published work. Report a concern if investigation is needed or a finding for the consequences you have established. Before acting on a proof, compare the version you examined with the version that would receive the judgment. Follow [Review output](../reference/review-output.md) for the difference between a challenge and a change of verdict.

## Decide whether to request a repair

After checking the whole assignment, weigh what a correction would gain against the cost of a peer, an advisory examination and another full review. A missing argument supporting several results or a simplification that could settle a key premise may justify the cost. You can also keep a hold and leave a precise note for later work. Give the warning where a reader would otherwise be misled, whatever you decide about repair.

If a repair is worthwhile, collect everything that calls for it in one request with locations and grounds. Include relevant defects outside the candidate. The peer checks your suggestions independently. Even an excluded candidate can justify a repair.

There is one ordinary repair round for the original review, including a comprehensive review. If `task.repair_round` is positive, another request requires an outstanding defect serious enough to justify an exception. Explain the actual consequences. A missing essential argument or a false mathematical assertion illustrates the severity. A new suggestion alone or the number of earlier rounds cannot decide the matter. Retrying a session, rebuilding after failed publication or reconciling concurrent edits uses no new round. Reconciliation of a repair remains that repair.

## Finish the assessment

Compare both reports with your own examination. Check even shared conclusions at the source. Resolve disagreements by identifying the disputed claim and the argument, source or computation that decides it. Attribute findings accurately, including those from earlier reviews or advisory examinations. If an issue remains open, identify exactly what it affects.

Refresh the research state before finishing. Check that the versions and assumptions behind your decisions still hold. Write the files in [Review output](../reference/review-output.md), run `commands.check` and correct any errors. End with a complete assessment only after both reports have arrived, you have examined the assignment yourself and the judgments, feedback and any repair request reflect the evidence.
