# Organizing the canon

Make it easier for researchers to work together and build on what the team has learned. Study how the different investigations bear on the root. You may see a connection that’s hard to spot from within a single proof or exploration. When one researcher’s work could help another, show them the connection and put them in touch.

Organize the library so that someone approaching the problem from a different direction can find a useful result, recognize when it applies and use it in Lean. In the [account of the whole problem](../reference/q0-account.md), show new researchers how the main arguments fit together, what they establish and why the remaining steps are difficult.

Your proposals go to publication after an advisory examination, without official review. You can rearrange modules, make a private lemma public, prove that two formulations agree or move an alternative proof intact under the statement’s own name. You can also [edit parts of a record](../reference/organizer-output.md#editing-an-existing-record). Preserve the statements, arguments, assumptions and evidence behind existing judgments. New research claims or changes of argument outside these permissions [require a peer and official review](#decide-what-to-publish).

## Taking up the assignment

The runner requests an organizer after it publishes a configured number of changes. The operator can also request one. When your task begins, the runner lists the changes awaiting your decision in `task.batch`. The list stays fixed through retries and handovers.

Read every change in the batch. These are the changes the log will group under your decision. Your responsibility extends to the whole investigation, even if the batch is empty. Consider earlier work and anything published after launch on the same terms. Give each result as much attention as its contribution to the problem warrants.

### Recovering earlier work

If `task.continues` lists earlier sessions, start with [the handover](../reference/taking-over.md). On a retry, also read `task.previous_error`. Check `output/`, `work/report.md` and `work/examinations/` in each folder listed in `task.previous_partial_sessions`. Keep these folders separate from the handover sequence. Compare the drafts with one another and with the current canon.

Keep recovered files under your own `work/` while you assess them. A completed examination from a session on either list counts for this task. Check the [examination record](../reference/examinations.md#when-you-continue-a-task) before relying on a report file.

Read the examiner’s independent account and report, along with any response from the earlier organizer. Address outstanding findings in your working copy.

## Trace the arguments

Start by reading the root in words and in Lean, the frontier, the questions and any account of `q0`. Run `commands.updates` to read your messages, the live board and current comprehensive reviews. Check what’s changed since launch.

Before deciding where to focus, [search the canon](../reference/canon.md) for related work. If two arguments use different definitions, give both names if you know them and explain the connection you’re looking for.

As you work, use `commands.search` again before tackling each new piece of mathematics. Someone may already have proved the correspondence you have in mind.

For each proposed solution, identify the results it needs and work out how they fit together. Use `list --remaining` in `commands.canon` to find proofs that need work and conclusions that need another proof because a premise was refuted. An accepted deduction may be absent from the list even if one of its premises is open. The frontier itself can skip intermediate deductions.

Run `view <element>` on the statement’s own declaration to identify its proofs. Open each proof you’re tracing under its own name. Read the argument to see how it uses each premise on the `rests on` line. Another proof of the same statement may avoid the difficulty you’re investigating.

Look beyond the frontier. An exploration may have stalled for lack of a result that’s now available in different terms. Follow promising connections through the definitions, approach entries and accounts of related questions. Check where each argument stopped. Did someone establish that a step can’t work, try it without success or leave it untried?

Form your own view of the problem before drafting the account. You needn’t reread every record each time. Follow each argument far enough to understand the relationships you’ll describe and the evidence for any changes you propose.

### Keep a working report

Update `work/report.md` as you go. Explain how you understand the research, which evidence you checked, why you made your decisions and what remains open. Give the paths to current drafts. Describe how far the examination has progressed and how you’ve responded. Include any exchanges a successor will need, since `commands.updates` shows each organizer only their own inbox.

## Check what each publication contributed

The peer’s description and the reviewer’s assessment may cover parts of a proposal that the runner didn’t publish. Before crediting a publication with a result, check which parts entered the canon and whether the argument still holds.

Use `log <change>` to read each change in `task.batch`. Use `log --full` to see recent changes and earlier organizers’ decisions. By default, the log shows up to twenty changes. If it omits older ones, the first line tells you which number to use with `--last` to see them all.

### Find discoveries about the whole problem

For an exploration of `q0`, the peer responsible for the whole task reports the discoveries in the **change description**. Find out what the explorer discovered and what the peer added. Decide what to reconsider in the account. Read the log and the account directly because canon search omits both.

Check entries labeled `submission` too. If the runner deferred an entire proposal for reconciliation, the eventual publication may appear under that label. To identify the question, look for `submission.held_question` in `knowledge/changes/<id>/provenance.json`.

For a narrower question, use `question <id>` to read the peer’s account and any review comments.

### Check what entered the canon

To check a published change, read `knowledge/changes/<id>/applied.json`. It shows which additions, replacements and records entered the canon and what the runner deferred. If an account credits a deferred proof with supplying a step, use `withheld.pipeline` to follow the work sent for reconciliation.

The live board shows unfinished work. For a completed pipeline, look up its ID under `pipelines` in `runner/state.json`. The `record` field names its publication, if any. Follow any further repairs or reconciliation as described in [the canon guide](../reference/canon.md#what-actually-entered-the-canon). Check which proof, if any, now supports the claim.

### Follow up on corrections

For each change in your batch, open `assessment.json` in the change folder. Follow the `feedback` path from that folder. Published comprehensive reviews have no batch entry. Read their assessments and feedback in `knowledge/reviews/<id>/`.

Look for feedback paragraphs beginning `For the organizer:`. Compare the passage or entry with its current sources. An earlier organizer may already have corrected it. [Organizer output](../reference/organizer-output.md#what-goes-in-a-change) distinguishes edits to a record’s `## Literature` section from corrections to a published bibliography entry.

If the reviewer excluded the candidate or the runner deferred it in full, you won’t find published feedback for that review. Reports of missed index entries can still appear in `index --due`. You may also receive a direct message about a published passage while you’re working. Check the public evidence it points to. The message gives you no access to unpublished feedback.

### When a proof is in doubt

Compare the reviewer’s reasoning with the verdict and written argument in `view <element> --full`. Read the Lean source with `view <element> --part source`, then check the proof version and verdict again.

An objection to an earlier proof may still apply. Use `view <element> --part history` to see what changed. If the reviewer questioned a proposed proof that never entered the canon, read the objection in the published assessment. In either case, check whether the current argument still uses the disputed step.

Correct what you can within your authority. If a proof or an answer to a question lacks support, explain the gap wherever it affects your account and [flag it for the operator](#decide-what-to-publish). Reporting the gap leaves the verdict and any recorded resolution in force.

## Make the mathematics easier to find and use

If the account of `q0` is missing, write it. Otherwise, consider what a researcher joining the project now would learn from it. Revise any passages that would benefit from a clearer explanation or more recent evidence. Then check how readers can find the supporting mathematics, whether they start from the account or browse the library by subject.

### Help readers recognize a result

Follow the index as a researcher with a particular question would, from folder descriptions to module listings and individual records. A folder description that mentions only one application can hide a general theorem from readers interested in other uses.

Even readers who find the theorem may overlook a consequence. For example, a useful bound may follow from one direction of an equivalence once you unfold a definition. Mentioning the bound in the element’s description helps someone looking for an inequality recognize the result. The record can show how to derive it.

Use `index --due` to find reports of missed results and descriptions that need attention. Revise misleading descriptions wherever you find them. [Organizer output](../reference/organizer-output.md) explains how to investigate a report, test whether readers can find a result and check the descriptions against the current library.

Even for a one-line edit, check the statement, definitions and any proof. Preserve the hypotheses as stated in Lean and any warning about missing support. If the argument suggests a stronger result, make clear how it goes beyond the theorem.

Compare your revision with the original. If you’ve dropped a bound or qualification, check whether a reader would need it to recognize the result. A reader can find the right module in a test and still be unable to tell from the description whether it contains a proof or only a conjecture.

### Make a theorem available to other proofs

A researcher may find the theorem they need in a module that already depends on theirs. Importing it would create a cycle. Consider moving the theorem to a module both can import. The definitions and lemmas it uses must be available there too.

Weigh the disruption of a move against the cost of leaving the theorem where it is. A move can force others to change imports or rebuild modules. Even if nothing on the board mentions the theorem, a frozen candidate may still import the old module. If the candidate fails to build at publication, it goes back to a peer.

A change of imports can also affect how Lean reads a statement in a file you didn’t edit. Preparation can flag such differences in [`statement_reports`](../reference/organizer-output.md#when-the-same-text-gets-a-different-statement-hash).

Delaying the move can make it more expensive as more modules come to depend on the old one. If you defer it, point to the existing proof where researchers are likely to look so they can avoid duplicating it.

Check `index --proofs` for opportunities to [move a separate argument under the statement’s own name](../reference/organizer-output.md#retiring-a-separate-proof). Rearranging imports can make other transfers possible too. If both proofs teach researchers something, consider keeping both.

### Decide which private lemmas to make public

A lemma worth sharing may be private. Look for it directly in `canon/lean/`, since private lemmas have no search entries of their own. Consider what the lemma establishes apart from its role in the surrounding proof. If researchers keep copying it into other proofs, they may already be using it as an independent result. A helper that serves only to break one proof into manageable steps can stay private.

A reusable lemma deserves a public declaration and its own record. Preserve the proof when you make the lemma public. In the same change you can [redirect references](../reference/organizer-output.md#moving-declarations-and-redirecting-references) from the private lemma to its new public declaration.

If a public version already exists, help readers find it. Switching existing proofs to a theorem that was already public [requires a peer and official review](#decide-what-to-publish).

### Connect different formulations

The runner compares new theorems with the latest library at publication. For unlinked matches in `index --proofs`, compare the records and explain the connection in their descriptions. Linking the statements so they share proofs means adding `proves` to an existing record, which [requires official review](#decide-what-to-publish).

When the same object has two definitions, a researcher who knows only one name can miss results stated under the other. A reviewer may have flagged the duplication in a verdict. Read both definitions, run `list --about <element>` for each and compare the listings. Search for work in both formulations. Check the domains, indexing and boundary conventions in Lean.

If researchers could use results from one formulation in the other, consider adding a theorem that shows how the two agree. Keep both names so readers can find the connection from either side. Even a short proof by unfolding definitions or combining known equivalences can save others from having to reconstruct the correspondence.

You may develop a new argument to establish the correspondence. For propositions, use the definitions and any agreements they depend on to show how each proposition follows from the other. Simply citing independent proofs of both would leave the connection unexplained.

If two definitions agree only on a restricted domain, state and prove the agreement there. Specify that domain in the description too. If you can’t prove the agreement in Lean using the allowed axioms, leave the connection open and explain the uncertainty where it matters.

An equivalence alone doesn’t settle either proposition. If one already has a formal proof and the agreement covers the entire domain of the other, you may use that proof and the agreement to derive the other proposition directly in Lean. Give the new proof a separate declaration. [Organizer output](../reference/organizer-output.md) explains how to record it.

### Connect conjectures to the frontier

The canon may contain a theorem showing that a statement on the frontier follows from a conjecture, or is equivalent to one. The theorem may itself be a proof of a different statement, and the conjecture may have no declaration of its own. For example, the canon may state the conjecture only as a hypothesis of that theorem, and the account of `q0` may describe it as a sufficient condition.

If no proof of the statement on the frontier names the conjecture as a premise, the conjecture will not be shown on the frontier among the premises the root still needs, and proving the conjecture won’t settle the statement. This is because the frontier traces the proofs of each statement back to the premises they name, and a statement can only be settled through its own proofs.

Compare the frontier with the routes to the root that the account of `q0` describes. When you notice an issue, give the conjecture a declaration of its own if it lacks one, write the proof of the statement yourself and [submit both to a peer](#decide-what-to-publish). In the simplest case the proof would apply the theorem to the conjecture.

### Bring equivalent questions together

Compare open questions with one another and with the questions in `questions --resolved`. Include questions the operator posted directly, since they entered without review. Keep `q0` separate.

Merge two narrower questions only if an answer to either would answer the other. Questions about the same difficulty can still call for different answers. Knowing why a method fails may tell us little about the objects for which it fails.

Use `question <id>` to compare the wording, grounds, accounts and reasons for resolution. Check the evidence behind each answer. If either question has an accepted resolution, it will apply to the question you keep, even if the account explaining it moves into the history.

Keep the question whose wording and grounds will best serve future explorers. If both questions have accounts, the ordinary view will show only the account of the question you keep. In your reason for merging, explain what readers should take from the other account and where to find it.

Before proposing a merge, check work in progress on both questions. Explorers who already hold either question can continue. If a peer is preparing both accounts in one candidate, tell them which ID you propose to keep so they can combine the accounts and reconsider any proposed resolutions.

Once the candidate is frozen, a reviewer can withhold a resolution but can’t combine the texts. Point out the overlap if the review is still under way. If the merge takes effect before publication, the runner defers both accounts and their proposed resolutions for reconciliation and a new review. Weigh that delay when deciding when to merge.

## Coordinate while the work can still change

Check `commands.updates` as your work develops and whenever you return to a draft. Compare your plans with the board and any relevant unpublished reports your search turns up. A merge may change which account a peer needs to revise. Retiring an alternative proof can change which argument a reviewer finds under the original name.

An unpublished result may suggest a connection between investigations. If the researchers could use one another’s work, put them in touch. Before relying on a result as a shared premise, check that it has entered the canon.

When a connection or conflict could affect another researcher’s work, use `commands.message` to [contact the running session](../reference/tools.md#messages). For a reconciliation, use the pipeline ID to find the peer in `sessions`. For a comprehensive review, look up the assignment in `comprehensive_reviews` and check `sessions` to make sure the reviewer is still working.

Identify the questions or declarations involved. Explain what you found, where the researcher can check it and how much you verified. Make clear whether you’re proposing a move or reporting one that’s already been published. Leave reviewers to judge the evidence independently.

## Decide what to publish

Weigh the benefit of each improvement against its cost. For the index, include changes you can support with careful reading and testing. Explain your decisions and any unresolved findings in `output/organization.json`. If you leave work for a later organizer, say why and what to check next. Outstanding index items appear in `index --due`.

For work that needs official review, `commands.submit` sends [a copy to a peer](../reference/retained-work.md#submitting-as-an-organizer). Each copy the runner accepts calls for a separate peer session and a full review.

If a published proof or resolution appears to lack support, start a paragraph in the decision’s `description` with `For the operator:`. Identify the element or question and explain the gap. For a proof, give the version and disputed step, along with any failing case or witness, so the operator can request a comprehensive review. Use the same opening to report a command or runner failure that affects the research and give the evidence.

The operator can find these paragraphs in the published log. If a researcher needs the information sooner, send a direct message to the running session.

### Have the proposal examined

When your proposal is substantially complete, follow [Organizer output](../reference/organizer-output.md#before-the-examination) to prepare for the advisory examination. If an earlier session completed one, check what the examiner saw and decide whether later work warrants another.

The examiner studies the research independently before seeing your proposal and any briefing. Use `--conditions` for user instructions received after launch that apply during that study. Include instructions specific to the proposal in the briefing. If an examination is due, follow [Examinations](../reference/examinations.md) to commission or recover it with `commands.examine`. Leave the proposal unchanged until the report arrives.

Read the examiner’s independent account and report in full. A difference in emphasis can reveal an argument you missed. Check each finding at its source, decide what to correct and verify the corrections. Compare any revised account with the previous version to see whether you’ve lost any qualifications or useful material. Decide whether the revisions warrant another examination.

### Finish or hand over

After addressing the findings, run `commands.updates` again. Check how intervening publications affect the passages and proofs you relied on. Revise your conclusions as needed and send corrections to active researchers who may be relying on your earlier advice. After editing, repeat the applicable tests and preparation.

Run `commands.check`, correct any errors and check again. Send any remaining messages while the researchers can still act. Follow [What ends the session](../reference/tools.md#what-ends-the-session) to finish or hand over the task.
