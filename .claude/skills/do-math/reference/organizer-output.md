# Organizer output

Every organizer submits a **decision** explaining what the investigation revealed and why the canon should change or stay as it is. If you propose edits to files in the canon, submit a **change** as well. The runner publishes your decision in the log and installs any accompanying change at the same time.

## What to submit

Write the decision in `output/organization.json`. You can merge equivalent questions in the decision alone. Revising even one paragraph of the account of `q0` requires a change.

Work in your session folder. Keep notes, drafts and earlier receipts under `work/`. Once your proposal is substantially complete, put the files in `output/`.

| Proposal | Files to put in `output/`, in order | Before the advisory examination |
|---|---|---|
| Decision alone, with or without question merges | `organization.json` | Skip preparation. |
| Decision with a change | `change.json` and its accompanying files, **then** `organization.json` | Test any module lines and folder descriptions you supply, then run `commands.prepare` in this session. |

The order matters because a decision can stand on its own. If an earlier session completed the examination, the host can accept `organization.json` at the end of a turn and end your session before you add the change.

Both `commands.prepare` and `commands.examine` need the decision in place. Every organizer task needs an advisory examination. If an earlier session completed one, [check what it covered](examinations.md#when-you-continue-a-task) and decide whether the proposal needs another reading.

Run `commands.check` on the final files. See [how to prepare and check the proposal](#prepare-and-check-against-the-current-canon) for what to repeat after an edit.

## The decision in `organization.json`

Write a JSON object with nonempty strings for `title` and `description`. In the log, the runner groups the changes in `task.batch` under your decision. If the batch is empty, your title and description appear on their own. Discuss later publications wherever they affect your conclusions, even though they fall outside that group.

Use `description` to explain how the work fits together. Give your reasons for making changes or leaving the canon as it stands. Explain what remains unresolved and what readers should check next. Put any `For the operator:` paragraphs here.

If you revised the [account of the whole problem](q0-account.md), explain what now deserves attention and tell readers where to find any important material you moved. Keep essential qualifications in the account or record itself. Readers who go straight to the text or open a single change with `log <change>` won’t see your decision there.

You can include either or both of the following arrays. Omit an array if you have no entries for it.

| Field | One entry |
|---|---|
| `merge_questions` | `{"from": "qB", "into": "qA", "reason": "…"}` |
| `delete` | A module name such as `"Small.Bounds.Old"`. Use only with a prepared rearrangement. |

### What a merge preserves

Use `question <id>` to follow aliases and compare the wording, grounds, accounts and resolutions. Give two distinct current IDs other than `q0`. Use `into` for the ID you’re keeping and `from` for the ID that will become its alias. In `reason`, explain why an answer to either question would answer both.

If you merge several equivalent questions, give the final surviving ID in every `into` field. A chain of merges in one decision can leave the only account under an intermediate ID, accessible only through the history.

The runner processes merges in the order you list them. The surviving question keeps its own account if it has one. Otherwise, it takes the first available account among the questions it absorbs. The other accounts go into the history.

An accepted resolution of either question counts for the surviving question, even if the account explaining it moves into the history. Check that the published work supports the answer. Neither a merge nor an edit to an account clears a resolution. A reviewer can reopen the question through a finding.

Readers see your reason for the merge in `question <id>`. Mention any leads or qualifications they would otherwise miss and direct them to `question <id> --history`. Leave combining the accounts to a peer.

#### Accounts awaiting publication

Check whether one candidate includes accounts for both questions. If the peer is still preparing it, explain which question you propose to keep. A merge before submission lets the peer combine the accounts under the surviving ID and reconsider any proposed resolutions.

Once the candidate is frozen, the reviewer can withhold a resolution but can’t combine the accounts. If you merge the questions before publication, the runner defers both accounts and their proposed resolutions for reconciliation and a new review. Weigh that delay when deciding when to merge.

#### Explorations already under way

Existing explorations continue after a merge, so several pipelines may hold the same question. In `commands.updates`, look up the surviving ID under `questions` and check `occupied_by`. A `null` entry can represent a queued assignment. Check the live board for every pipeline holding the question.

For each exploration, the peer responsible for the whole task supplies an account. The exploration’s hold ends when the runner publishes that account or the reviewer excludes the candidate containing it. If the runner defers the account because of a conflict, the hold continues through reconciliation. A conflict elsewhere needn’t prolong the hold if the account entered the canon. All holds must end before another explorer can take the merged question.

## What goes in a change

Follow [The candidate change](change-format.md) for the shared file formats and commands. An organizer’s proposal goes to publication without official review, so you have less latitude than a peer to change the mathematics.

Put the title and description in `organization.json`. In `change.json`, use `retire` to identify each separate proof you move under the statement’s own name. Use `replace` only to redirect permitted references in individual declarations supplied in `replace/`. Omit unused arrays.

The files you supply and the `delete` list in `organization.json` identify the other edits.

If you’re revising only the account of `q0`, put the entire text in `output/questions/q0.md` and write `{}` in `output/change.json`. Then write `output/organization.json`. Prepare the change even though the manifest is empty.

| Path under `output/` | Contents |
|---|---|
| `questions/q0.md` | The complete account, only when you write or revise it |
| `records/<Name>.md` | A complete [record](records.md) for each new element and the full text of each record you revise. Use the declaration name to form the path, as in `records/Small/bound.md`. |
| `descriptions/modules/<Module>.md`, `descriptions/folders/<Folder>.md` | Complete module lines and folder descriptions |
| `descriptions/purposes.json` | What readers will look for in the blind descent test |
| `lean/<Library>/…` | New modules for new elements |
| `rewrite/lean/<Library>/…` | Complete modules in their final locations after you rearrange them or make a private theorem public in place |
| `replace/<file>.lean` | A complete theorem declaration with a redirected reference. List it in `replace`. |

Let `descent-test` write `descriptions/tests.json` and `commands.prepare` write `prepared.json`. Address index problems yourself. Peers use `descriptions/reports.json` to bring problems to your attention.

Leave approach entries, accounts of narrower questions, question proposals and resolutions to peers. Peers also supply new evidence files and bibliography entries.

### Editing an existing record

You may correct the description, the statement in words and the explanation. You may also adjust the short name or weight to reflect the element’s role in the mathematics. Preserve the sources and evidence.

Keep the `proves` and `refutes` fields intact. Redirecting a reference in Lean leaves the written proof unchanged. If the proof names a retired declaration, identify the surviving name in `## Explanation`.

Change the written proof only when you [retire a separate proof](#retiring-a-separate-proof). The statement’s own record must then describe the proof it gains. Copy the alternative’s written argument intact in place of the old one. If the alternative has only a complete Lean proof, remove the old written argument.

## Changes to the Lean library

You can rearrange modules, make a private theorem public, prove that existing formulations agree or move a separate proof under its statement’s own name. In each case, preserve the mathematics behind the existing judgments. If you need to change an argument or introduce a research claim beyond these permissions, the work requires a peer and official review.

Start with a current checkout and follow the [Lean guide](lean.md) to compile through the broker. In the instance’s first commit, trace the imports of the module that states the root. Keep every canon module it imported, directly or indirectly, byte for byte unchanged. This protection excludes the root module itself.

Keep the sources you worked from. Before preparing a change, compare every module you plan to rewrite or delete with the current file. Include private helpers and imports in the comparison. If the file has changed, start again from the current version. An old copy can compile and still put an earlier argument back under a later verdict.

### Adding a theorem

Each theorem you add enters the canon as accepted. Check that the statement means what you intended and give the theorem its own record explaining the exact scope of the result. The proof must be complete in Lean and use only allowed axioms throughout its dependencies. A definition must be complete and receives no proof verdict.

**To establish an agreement**, put the theorem in a new module. In the record, explain which formulations agree, under what conditions and how to pass from one to the other.

If you use the agreement to derive one proposition directly from a formal proof of the other, first check that the agreement covers the entire target. Give the derivation a separate declaration with the exact target statement. In its record, set `proves` to the target’s declaration name. Leave the existing proof in place.

**To make a private theorem public**, preserve its statement and proof. Where to put it depends on who needs to import it and whether the original module is protected.

* In an unprotected module, you can make the theorem public in place. Copy the module under `rewrite/lean/`, remove `private` from the theorem and add its doc comment. Keep the name. This is the exception to the rule that new elements go in new modules.
* To make the theorem available elsewhere, copy it into a new module under `lean/`. You can give it a public name that tells readers what it provides. If the original module is protected, leave that file intact. Use the new module only if you can preserve the proof in its new setting.

### Moving declarations and redirecting references

When moving declarations, put the complete resulting modules under `rewrite/lean/` and update all affected imports. List obsolete modules in the `delete` array of `organization.json`. Supply a module line for each new path. Update the descriptions of affected folders and modules that remain.

Preserve the full name, namespace, kind and statement of every public declaration you keep. Preserve the text of definitions exactly. Keep the text of existing theorems too, including how names are qualified, except for layout and the changes described here.

You can redirect a reference in a Lean proof in two cases.

* When you retire an alternative proof, redirect references to the alternative so they name the statement’s own declaration.
* When you make a private theorem public, you can redirect uses of the private theorem to its new public declaration. Leave protected modules intact. Remove a redundant private copy only when no uses remain. Switching to a theorem that was already public requires a peer and official review.

Trace each affected proof through the new reference. Check that it still uses the same premises and axioms and retains its completeness. As part of a rearrangement, you can’t replace a private proof that relied on `sorry` with a formal one.

The program compares indexed declarations. For proofs redirected to newly public theorems, it also compares the axioms outside the allowed list. Check the private arguments and compare the full axiom lists yourself.

If you need to change only a reference, you can use `replace` without rewriting the module. That way you avoid submitting copies of unrelated declarations that another researcher might be revising. For example, put the complete declaration in `replace/use.lean` and include the following entry in `change.json`.

```json
{"replace": [{"declaration": "Small.use", "file": "replace/use.lean"}]}
```

To add imports with a replacement, include an `imports` array of module names alongside `declaration` and `file`. If the imports need reorganizing, you can rewrite the entire module instead. Choose one method per module. The runner applies rewrites after replacements, so rewriting a file would undo any replacement in that file.

Lean can elaborate the same text differently after an import or a move. For example, an unnamed binder such as `[Field K]` can get a different internal name when its file or position changes. If preparation can’t confirm that the statement stayed the same, leave the declaration in its original location with the preceding text and imports intact. Reconsider the move.

### Retiring a separate proof

A proof may have needed a separate declaration because the original module couldn’t import one of its lemmas without creating a cycle. If rearranging the modules has removed that obstacle, consider whether researchers still need both proofs.

To **retire** an alternative, move its proof under the statement’s own name and remove the alternative declaration. For example, if you retire `Small.bound_alt` into `Small.bound`, you keep the statement of `Small.bound` and give it the argument and verdict of `Small.bound_alt`. The original proof of `Small.bound` disappears from the current library.

Before making that choice, check what each proof contributes. One proof may suggest a method worth keeping even if the other settles the statement. Check which arguments use each declaration. If the transfer could affect a review in progress, send the reviewer both names, the versions you checked and the evidence for the move.

#### Compare the two proofs

For each name, use `view <element> --part source` for the declaration and `view <element> --full` for the record sections and verdict. Read the record headers too. Check that both names are current and that the canon lists the alternative as another proof of the statement you intend to keep.

Keep the root declaration named in `instance.json` even if its record lists it as another proof. The runner checks that declaration against the original statement at startup. You can still move another proof into the root declaration.

Choose at most one alternative per destination. If the alternative’s Lean proof is unfinished, you can move it only if its record supplies the written argument to transfer.

The proof you move must rank at least as high as the one it displaces. The following list starts with the lowest rank.

1. No proof.
2. A proof without confirmation. A demonstrated error and an incomplete check have the same rank here. Read the reasons to tell them apart.
3. A correct proof held for improvement.
4. An accepted proof.

When the ranks are the same, you can’t displace a complete Lean proof with an incomplete one.

If the destination already has a **formal** proof, the proof you move there must also be complete in Lean and use only the allowed axioms. This applies even when the alternative ranks higher.

Check settlement separately. Even an accepted proof can depend on an open premise.

#### Check all the transfers together

Suppose independent proofs settle $A$ and $B$. An alternative proof of $A$ uses $B$, and an alternative proof of $B$ uses $A$. Either transfer alone could preserve settlement because the other original proof would remain. Transferring both could leave a circular argument with no independent proof to start from.

Set aside **all the proofs your proposal would displace**. Trace each surviving proof back to its premises. Include the proofs you plan to move. Use `list --uses <element>` to find a declaration’s dependencies and `view <element>` to identify the statement it proves. Different names for one statement can hide a circular dependence.

* Every settled statement must still have an accepted proof whose premises are settled independently of all the displaced proofs. A written proof can suffice. If the remaining routes would depend on one another, keep an independent proof in place.
* For every formally settled statement, a surviving proof must both settle the statement and be complete in Lean using only the allowed axioms. The proof you move or another surviving proof can supply that guarantee.

Check the individual declarations as well. Run `list --used-by <element> --deep` for both names in each transfer and inspect the proofs that use them. Use `list --about <element>` to catch direct references in statements and types too.

Check the headers in `canon/records/` for `proves` or `refutes` links to the name you plan to retire. A record can refer to that name even if the Lean code never mentions it. If a record that will remain in the canon still uses the name, keep the declaration in place. A peer can propose a revised link for official review before you reconsider the transfer.

Every declaration that had a formal proof must keep that guarantee. A proof that invokes an unfinished declaration still inherits `sorryAx` even if another declaration formally settles the statement.

Preparation checks the Lean changes and records. The command `commands.check` tests whether the statements remain settled when you apply all the retirements together. The runner repeats that check at publication. Reassess the transfers if a new finding or replacement changes the available support.

#### Move the argument and its record

1. List each retirement in `change.json` with exactly these fields.

   ```json
   {"retire": [{"alternative": "Small.bound_alt", "into": "Small.bound", "reason": "After the move, the module containing Small.bound can import everything the alternative proof needs without creating a cycle."}]}
   ```

2. In the rewritten module, keep the statement of the declaration named by `into` exactly as written, up to the `:=` that begins the proof. From `:=` onward, use the alternative’s proof as it stands, allowing the reference changes described above. The check compares tokens. If a proof by equations has no such split between statement and proof, you can’t transfer it this way.
3. Remove the alternative declaration and update Lean references and imports. If a module disappears, list it in `delete`. Keep all other public elements intact, whether they stay in place or move.
4. Supply the complete record for the destination. Preserve its statement and its relationships to other statements. In this example, copying `proves: Small.bound` from the alternative’s header would make `Small.bound` refer to itself.
5. If the alternative has a written proof, copy it intact into `## Proof` in place of the old argument. If the alternative has a complete Lean proof and no written proof, remove the old argument. Include the explanation and sources readers need.

#### Compare both declarations and records again

Before and after each preparation, compare both current declarations and both current records with the versions you worked from. If either declaration or record has changed, reconsider which proofs to keep and prepare any revised change again.

In `output/prepared.json`, check `retired` for the pair of names. When you transfer a proof by rewriting a module, the destination may be absent from `replaced` and `entries`. Compare the proposed module and record directly with the current sources.

A peer can replace the written argument for `Small.bound_alt` without changing its Lean text. If you copy the earlier argument, it could end up under the new verdict. A peer could also finish the Lean proof of `Small.bound` without changing a record that already describes it. You might then want to keep both proofs.

Preparation records the versions it finds in the canon, even if your drafts are older. Both preparation and publication check that the proposed Lean declaration combines the current statement of `Small.bound` with the current proof of `Small.bound_alt`. That comparison leaves out the proof you’re displacing.

Preparation and publication compare the destination’s resulting `## Proof` with the alternative’s current written argument, ignoring surrounding whitespace. They also check that the destination keeps its own `proves` and `refutes` fields. Read the complete record to make sure the explanation and sources still support the argument.

At publication, the runner also checks what has changed since preparation.

* For `Small.bound`, it compares the entire Lean declaration, including the proof being displaced, even without a `replace` entry. A separate check covers the whole record you supply for that name.
* For `Small.bound_alt`, it compares `proves`, `refutes` and the text of `## Proof`. It treats an absent proof as empty and ignores surrounding whitespace. Changes confined to the explanation or literature section can go unnoticed.

Preserve the alternative’s sources and qualifications along with its argument. Keep any explanation of the original statement that still applies.

If a comparison fails at publication, the runner returns the whole task to a replacement organizer and explains why. It does the same if the receipt lacks the information it needs to check the destination’s Lean declaration or the alternative’s written proof.

#### What follows the proof

At publication, the transferred proof gets a new `proof version` under the destination name. It keeps its verdict and the published concerns and findings about that argument. Concerns and findings about the displaced proof refer to an earlier version. Redirecting a reference alone leaves the version unchanged.

A reviewer may have requested a withdrawal or restoration under the retired name. If the runner publishes the finding after the transfer, the request stays in `assessment.json` and the verdict under the surviving name stays unchanged. When you encounter such a finding, check whether it applies to the argument now in use.

After publication, looking up the retired name gives readers a pointer to the surviving name. In this example, `view Small.bound --part history` includes the retired record. Explain the name change in your decision for readers following earlier references.

## Index descriptions

At each level of the index, help readers decide what to open next. A folder description identifies a subject. A module line tells readers which results or constructions they can find in the module. An element’s description tells them what that element provides. Follow the [record and description formats](records.md).

Use `index --due` to find gaps in the index and reports from researchers who missed a result. Compare what the descriptions suggest with what the modules actually contain. A report may show where a reader first went astray even if the explanation they needed belongs at another level.

If a description still serves its purpose, you can **confirm** it by including the unchanged text in your change and testing it. The runner uses the revision you checked it against to decide which reports to keep listing.

### Investigate the items in `index --due`

| What the listing flags | What to check |
|---|---|
| Missing module lines | Read `index <module>` and open the records behind any unclear descriptions. |
| Missing folder descriptions | Read `index <folder>` and follow the subfolders. Readers one level up see only the outer description. |
| Folders with newer modules | Check each listed module, even those deep in the folder. Include a purpose drawn from new material in the test. |
| Untested descriptions | Compare the current text with the contents. Revise it if needed, then test the version you submit. |
| Reports of a missed element | Retrace the reader’s search and test the route where it failed. Check the named description even if the correction belongs at another level. |
| Folders marked `Boundary:` | Reconsider where the material belongs and check what readers can find in the meantime. |
| Folder listings over 50,000 characters | Check whether the mathematics falls into distinct parts. Length alone doesn’t justify a split. |

### Decide how much a folder should say

Every new session receives the top level of the index. Keep the details that help readers choose which folder to open and leave the rest for the next level. If two folders cover different aspects of the same objects, make clear where to look for each.

When the folder gains a module, consider whether someone who needs its results would know to open the folder. For example, “Upper and lower bounds for triangular numbers in terms of squares, with the ranges where they hold” can cover a new upper bound without another sentence. You can confirm that description unchanged and give the constant and hypotheses in the module line and the element’s record.

If the new module introduces a different kind of result, explain what it adds to the subject. Often you can broaden the existing description. If it has grown into a catalogue, read the module lines and organize the description around the subjects they share. A folder can benefit from this work even if it’s absent from `index --due`.

Keep names readers will recognize, such as the name of a classical theorem. Mention any material outside the general description. Before cutting a detail, check that the module lines still lead readers to it. Restore missing information there in the same change.

If the subject has several substantial parts, consider whether readers would benefit from choosing among them before seeing every module. If so, move a part into a subfolder, describe it there and revise the outer description to help readers decide whether to open it. A large folder on one topic can stay together.

When material belongs elsewhere, first describe what the folder actually contains. Add a separate final paragraph beginning `Boundary:` to explain what’s out of place and where it belongs. Only the last paragraph may begin with that label. Keep the paragraph until the material moves. If readers would look in another existing folder, put a pointer to the current location in that folder.

### Test the reader’s choice

The blind descent test shows a reader the names and descriptions at one level of the proposed index. For each purpose you supply, the reader chooses which items to open without knowing the intended target.

Write `descriptions/purposes.json` using the `target` and `purpose` format in [the candidate guide](change-format.md). Each target must exist after your change and have a description. If a folder and a module share a name, distinguish them as in `Small.Bounds (folder)` and `Small.Bounds (module)`.

When writing a new purpose, use the canon’s terms and names for the mathematics the researcher already knows. Explain what they need to find without giving away the destination.

Supply at least one purpose for each module line you submit and at least three distinct purposes for each folder description. Draw on different parts of the contents, including results you no longer mention by name.

Include every applicable purpose from reports of missed elements. Keep the terms the reader actually used. A name they learned only after finding the result could give away the answer. If a result moved or never entered the canon, check whether another item supplies what the reader needs. Test that destination if it exists.

A description can help readers find one result yet lead them away from a neighboring item when they need something else. To check for that effect, make the neighbor a `target` in its own right and give it a purpose drawn from its contents. The test uses the neighbor’s published description unless you supply one. To confirm the published text, include it in the change.

### Read the results

Run `descent-test` with `commands.canon` in your own session, even after a handover. Read the result for each purpose. The command can exit with code 0 even when some purposes went untested.

* If the reader chose the target, check what else they would open for that purpose. A description so broad that it attracts every reader can pass. The test covers only the choices at this level. A reader who opens the right folder may still miss the module they need.
* If the reader missed the target, compare its description with the other choices and revise any descriptions that misled the reader. Correct the purpose only if it misstates the need or asks for something absent. Test again.
* If the result says the reader was unavailable, retry when service is likely to have resumed. Preparation accepts a recorded unavailable result. If every result for a description was unavailable, `index --due` lists it as untested after publication. The operator can publish a description directly, which marks it as tested without consulting a receipt.

Repeat the test after changing a description, a purpose or the choices readers see alongside the target. Preparation checks the receipt against your session and the text under test. Check for yourself whether another publication changed any neighboring choices.

## Prepare and check against the current canon

### Before the examination

Check `commands.updates` before putting the proposal in `output/`. Read new messages and check publications and work in progress that could affect it. Contact the researchers involved if a change on either side could invalidate your work or theirs.

For a merge, reread both questions. Another publication may have supplied an account or resolution since you chose which question to keep.

**For a decision alone**, put `organization.json` in `output/` and proceed to the examination.

**For a change**, compare the files you intend to replace with the current canon. If you supply index descriptions, reread `index --due` and compare the current descriptions with your drafts. The operator can publish descriptions without a notice. If an item has disappeared by publication time, the runner skips its description. If the item remains, your draft can overwrite a newer description.

1. Put `change.json` and the files it needs in `output/`, then add `organization.json`.
2. Test any module lines and folder descriptions.
3. Run `commands.prepare`. Changes confined to text, such as records or the account of `q0`, need no Lean build. If the command reports a pending build, repeat it to get the outcome.
4. Check any `open_reports` as described below, even if preparation failed. Read any errors, correct the proposal and prepare again.
5. On success, compare the summary and `output/prepared.json` with what you intended to submit. For each retirement, compare both declarations and both records again.

### Which reports would your descriptions clear?

A report can arrive while you’re revising a description or while your proposal waits for publication. A later publication date alone doesn’t show that you had a chance to read the report. The runner uses the research revision at preparation to decide whether to clear it.

When you submit descriptions, compare `descriptions.revision` in `output/prepared.json` with the research revision at the top of `index --due`. The receipt’s top-level `revision` tracks the Lean library and can lag behind other publications.

* If the listing is older, run `index --due` again. Check every affected folder against the modules added since the earlier listing. Preparation doesn’t list those modules for you.
* If the listing is newer, find out what changed and repeat the tests and preparation those changes require.

Whenever `commands.prepare` returns `open_reports`, read every entry. Each report names a place in the current index that you’re describing. A report about a folder still matters if your change turns it into a module, and vice versa. Check the description, the element, the reader’s purpose and the origin given in `from`. If the text or test missed an applicable purpose, correct it, repeat the test and prepare again.

The field `answered_at_this_revision` predicts whether publishing your proposal would clear the report. Even if you’ve helped readers find the result by making a correction elsewhere, the report may stay on the list. Check which description the report names and what revision it requires.

* For a report in a published change or comprehensive review, confirm the named description against the revision of that publication or a later one.
* When the runner keeps a report from an unpublished candidate, the research revision stays the same. Someone may have confirmed the description at that revision before the report arrived, so only a later revision counts.
* If a folder and a module share the name, both descriptions must reach the required revision.

If the prediction is false, check whether a second description still needs attention. Once you’ve addressed the reader’s purpose, a report that must wait for a later revision can stay listed for another organizer. To judge whether researchers can now find the result, use the descent test and your own reading.

### Examine the proposal and check the final files

Follow [Examinations](examinations.md) to obtain or recover the examiner’s independent account and report. Leave the files unchanged during the examination. Check the findings at their sources and decide what to correct.

Run `commands.updates` again to see which questions, proofs or verdicts changed during the examination. Check how those changes affect the proposal.

If the proposal includes `change.json`, repeat the applicable tests and prepare again after **any** edit to the proposal, even if you edited only `organization.json`. If the canon advanced while you worked on Lean, compare the current sources and prepare again. Review the new results as described above.

If you drop the entire change, move `change.json`, its accompanying folders and the receipts back under `work/`. Remove any `delete` instructions from the decision. Check that the decision describes what you still intend to publish.

If you’re submitting only `organization.json`, skip preparation even after corrections. In either case, run `commands.check` on the final output. Correct any errors and check again before finishing.

### What happens after your session ends

Other work can enter the canon after your last check, including while your proposal waits in the queue. At publication, the runner rechecks retirements, builds changed Lean sources and compares declarations with the current canon. If the runner detects a conflict, a publication check fails or the compiler rejects the code, the runner sends the entire task to a replacement organizer and gives the reason. Your working report helps that organizer decide what still belongs in the proposal.

The checks can’t tell whether a new result changes the meaning of a passage in `q0` or whether readers can still find the answer to a merged question. Before relying on an earlier decision, compare `organization.json` and `applied.json` in `knowledge/organizations/<id>/` with the resulting accounts, records and declarations. Check for later changes. If a conclusion no longer holds, correct it within your authority and alert researchers who may be relying on it.
