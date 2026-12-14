# Organizer output

Every organization leaves a decision in `output/organization.json`. If all you do is explain what you found, merge questions or request subinstances, that file is enough. Have it examined and run `commands.check` before you finish.

If you change the canon's files, also write `output/change.json` and prepare the change, even for a single paragraph of text. Write only in your session folder. The runner publishes the decision and any change together.

If you inherit a proposal, keep it under `work/` while you compare versions, check current evidence and address outstanding findings. A completed examination from an earlier session of this task can let the decision alone pass the host's check.

Once the proposal is substantially complete, put only the intended files in `output/`. For a change, put `change.json` and its accompanying files there before writing `organization.json`. Leave earlier receipts in the working copy. Run `descent-test` for any module lines or folder descriptions you supply, then prepare the change in this session. Both `commands.prepare` and `commands.examine` need `organization.json` in place.

## The decision in `organization.json`

Write a JSON object with a nonempty `title` and `description`. The log shows these above the changes in `task.batch`, or on their own if the batch is empty. The runner records the batch. Publications since the first launch remain for the next organizer.

Give a later researcher the reasons for your decisions and what you learned that the individual changes do not say. If you revised the account, say what it now centers on, what important material moved and where to find it. Include unresolved findings and any paragraphs for the operator.

The following arrays are optional. Omit each that has no entries.

| Field | One entry |
|---|---|
| `merge_questions` | `{"from": "qB", "into": "qA", "reason": "…"}` |
| `subinstances` | `{"goal": "Small.bound", "reason": "…"}` |
| `delete` | A module name such as `"Small.Bounds.Old"`. Use only with a prepared rearrangement. |

### What a merge preserves

Give two existing question IDs other than `q0` and explain why they ask the same thing. Use their current IDs. For several duplicates, choose one survivor and merge each of the others directly into it. That way the runner moves each account to its final destination.

After publication, `from` becomes an alias of `into`. The survivor keeps its statement and grounds. If only one question had an account, that account becomes the current text. If both did, the survivor keeps its own and the other current text goes to the survivor's history. Readers can use `question <id> --history` to see it. They also see your merge reason in the ordinary view. Include any distinction or lead they will need from the absorbed question. If there is no current account, check the history for an earlier text under a former ID.

A resolution accepted by review for either question applies to the survivor while that judgment stands. The runner recalculates automatic resolution using all the goals now linked to the survivor. For example, a question resolved only by settlement of its goal can reopen if a merge links it to another goal that is still open.

A merge does not cancel existing explorations. A new explorer must wait until the question is open and free. Each existing holder keeps it through publication or exclusion by review. If publication defers a holder's account, the reconciliation carries that question until the account is published or review excludes the candidate carrying it. A conflict elsewhere in a change need not hold up a question whose account was published.

### What a launch commits

Give the full name of the goal's own theorem declaration. The check rejects the root, a goal already used for a subinstance, a statement with a settlement, a settled negation or conflicting settlements, and a declaration that merely supplies another proof. Read the proof and its premises before deciding what work remains. A view can say a statement is proved even when review has confirmed the argument but held it back for improvement. That proof cannot settle the statement. Likewise, opposing arguments can both be confirmed while one or both lack acceptance. Look for competing settlements in the frontier's conflict list. Judge the statement's actual relation to the root and to existing goals yourself. Use the launch decisions in `knowledge/organizations/<id>/organization.json` to check earlier goals, including those whose questions have since merged.

Researchers assigned the goal receive your `reason` for choosing it. Explain which route to the root the goal would help, where the work stopped and what further understanding might help. A researcher starting there needs to see why the goal matters and have room to choose how to investigate it.

Before requesting the launch, check the question ID. The runner prefixes `goal-` to the part of the record path between `records/` and `.md`, replacing slashes with hyphens. For `Small.bound` the ID is `goal-Small-bound`. Look it up with `question <id>`, which follows aliases.

Checking the ID does not reserve it. If the ID is unused at publication, the runner creates a question about what prevents a proof or refutation of the goal, with your `reason` as its grounds. If another question already has that ID, the runner links the goal to it and keeps its wording and grounds. An alias leads to the surviving question.

Check what the explorers would actually receive. Even a related question may ask for something else or already be resolved. If the question or grounds would misdirect them, defer the launch and explain the collision in a `For the operator:` paragraph. You cannot choose a different ID in the launch request.

Publication establishes the subinstance. It can wait for capacity before running. Running subinstances take priority, and the runner fills remaining places in launch order under the configured limit. A subinstance ends when its goal is settled or refuted, even by a written proof. If later findings remove that support, it can run again unless the operator has stopped it.

Review can approve a resolution based on an account that answers the question while attempts continue on the goal. Independently, the runner counts the linked question as resolved while every goal linked to it is settled or refuted. This automatic resolution applies even if the question asks about something unrelated to the goal.

## What goes in a change

Use the [candidate format](change-format.md) for the files shared with a peer. The organizer's permissions and publication procedure below apply in place of the peer's. The only manifest entries you need in `change.json` are `replace` and `retire` when applicable. Write `{}` if you use neither.

| Path under `output/` | What to put there |
|---|---|
| `lean/<Library>/…` | New modules for new elements. |
| `rewrite/lean/<Library>/…` | Complete modules in their final locations for a rearrangement or a promotion in place. |
| `replace/<file>.lean` | A whole theorem declaration in which you redirect a reference. Name it in `replace`. |
| `records/<Name>.md` | A complete [record](records.md) for every new element and each record you revise. Follow the declaration name, as in `records/Small/bound.md`. |
| `questions/q0.md` | The [whole account](q0-account.md), only when you write or revise it. |
| `descriptions/modules/<Module>.md`, `descriptions/folders/<Folder>.md` | Complete module lines and folder descriptions. |
| `descriptions/purposes.json` | The purposes for the blind descent test. |

Leave `descriptions/tests.json` to `descent-test` and `prepared.json` to `commands.prepare`. Keep notes in `work/`. Leave approach entries, other questions' accounts, question proposals and resolutions to peers. The runner links a subinstance to a question at publication using the goal in `organization.json`. Repair index problems yourself instead of submitting `descriptions/reports.json`. Keep existing sources and evidence intact. Leave new evidence files and bibliography entries to peers.

In an existing record you can correct the self-description, statement in words and explanation, and adjust the short name or weight to reflect the element's role. Keep the written proof, `proves` and `refutes` intact even when you redirect a Lean reference. A retirement transfers the written proof as described below.

## Changes to the Lean library

Use a current checkout and follow [Lean](lean.md) for compiling through the broker. Compare every module you plan to rewrite or delete with the current source before preparing. If it has changed, rebuild your edit from that version. A copy can compile and still restore a proof that someone has replaced. Keep the set of files you carry as small as the change allows.

### Add an agreement or make a lemma public

Every new theorem needs a complete Lean proof from the allowed axioms, including through everything it uses. The runner records the proof as accepted without official review. You must still check that the statement means what you intended and that the record gives its exact scope. A definition has no proof verdict and must be complete.

* **Agreement.** Put the theorem in a new module. Explain in the record which formulations agree, under what conditions and how to pass between them. If you also transfer a formal proof directly across the agreement, give that derivation its own declaration with the exact target statement and a record with `proves` naming the target. Leave the existing proof in place.
* **Promotion in place.** In `rewrite/lean/`, copy the module, remove `private` from the theorem and add its doc comment. Keep its name, statement and proof. This is the exception to putting new elements in new modules.
* **Promotion in a new module.** Copy the theorem with its statement and proof into a new module under `lean/`. You may choose a public name that tells other users what it provides. If the original module is protected, use this option only if you can preserve the proof in its new setting.

### Rearrange modules and redirect references

Keep each declaration's full name, namespace, kind and statement. Preserve the text of definitions exactly. Keep the text of existing theorems, including the qualification of names, apart from layout and the changes described here. The canon modules imported directly or indirectly by the root's module at initialization are protected. Leave those files untouched.

For a move, write the complete resulting modules under `rewrite/lean/`. Update each affected import. List obsolete modules in `delete` in `organization.json`. Supply a line for each new module path and revise the descriptions of the affected folders and modules that remain.

A reference in a proof can change in two cases. A reference to a retired alternative points to the statement's own declaration. A reference to a private theorem can point to the theorem you make public in this change. Remove a redundant private copy only when no use remains. Trace the proof through the public theorem to check that it still uses the same premises and axioms and retains its completeness. The checks compare indexed declarations and, for proofs redirected to new theorems, the axioms outside the allowed list. They cannot establish that two private helpers use the same argument or that the full axiom lists agree. In particular, replacing a private proof that relied on `sorry` with a formal one would change what the calling proof establishes.

For a reference change alone, you can supply a `replace` entry instead of rewriting the module. For example, put the complete declaration in `replace/use.lean` and use this entry in `change.json`.

```json
{"replace": [{"declaration": "Small.use", "file": "replace/use.lean"}]}
```

To add imports with a replacement, put an optional `imports` array of module names in the same object as `declaration` and `file`. If you need to reorganize the imports, a whole module rewrite lets you see them together. Use only one method per module. The runner applies rewrites after replacements, so a rewrite would overwrite a replacement in the same file.

Even unchanged text can elaborate differently after an import or a move. Lean can give an unnamed binder such as `[Field K]` a different internal name when its file or position changes. If preparation cannot confirm an unchanged statement, leave the declaration where it was, with its preceding text and imports intact, and reconsider the move.

### Retire a separate proof

A proof in a later module may have needed its own declaration because importing that module into the statement's original file would have created a cycle. If a rearrangement now lets the proof stand under the statement's own name, consider whether it should displace the proof there. Keep distinct routes that researchers still need.

In the example below, `Small.bound_alt` supplies the proof and `Small.bound` is the destination. For each name, use `view <element> --part source` to read the Lean declaration and `view <element> --full` to read the record sections and verdict. Check the headers in the record files too. Proceed only if both names are current and the alternative proves the same statement.

The alternative must rank at least as high as the proof it displaces. The order from lowest to highest is no proof, proof not confirmed, correct but held back, accepted. At equal standing, a complete Lean proof cannot give way to an incomplete one.

Then check what would still settle the statement. The transport check refuses retirement if the proof you would displace is the only one that settles the statement or the only one that settles it formally.

* **Settlement.** The alternative itself can preserve settlement if it is accepted and all its premises are settled independently of the proof you would displace. Even an accepted alternative can depend on an open premise. In that case, look for a different proof that preserves settlement.
* **Formal settlement.** An accepted written proof may keep the statement settled. To retain formal settlement, the alternative or another surviving proof must both settle the statement and be complete in Lean from the allowed axioms.

Also check what the proofs will depend on after all your changes together. Preserve every existing formal guarantee, including those of theorems that use the declaration you change.

1. In `change.json`, give each retirement exactly these fields.

   ```json
   {"retire": [{"alternative": "Small.bound_alt", "into": "Small.bound", "reason": "The bound can now use the proof from the later module without a cycle."}]}
   ```
2. In the rewritten module, keep the declaration named by `into` up to its proof's `:=`. From `:=` onward use the alternative's proof as it stands. The check compares tokens. A proof by equations without that split cannot be retired this way.
3. Remove the alternative declaration, update the Lean references and imports, and list a module in `delete` if it disappears. Leave every other public element in place or move it intact.
4. Carry the target's record. Transfer the alternative's written proof and the explanation it needs. Preserve the references to its sources and evidence. If the alternative is complete in Lean and has no written proof, remove the displaced argument. Preserve the target's statement and relationships.

#### Check both proofs before and after preparation

The alternative's verdict and previously published concerns and findings about that proof follow it. Those about the displaced proof concern an earlier version. A peer can replace the written argument for `Small.bound_alt` without changing its Lean text. Copying the old argument would put it under the new verdict. A peer can also finish the Lean proof of `Small.bound` without touching a record that already describes it. You might then want to keep both proofs.

Before each preparation, compare both current Lean declarations and both records with the versions you worked from. Check your proposed declaration and record against them. Do they carry the alternative's current argument intact and retain what still belongs to the destination? Repeat the comparison after preparation. If either declaration or record has changed, reconsider which proofs to keep and prepare any revised change again.

Each successful preparation records the versions it finds in the canon. Preparing the same files again can give you a fresh receipt even if you based your decision on an older proof. The receipt cannot tell you whether you copied the written argument faithfully.

Preparation and publication both check the proposed Lean declaration against the current canon. Its tokens must match the statement of `Small.bound` followed by the proof of `Small.bound_alt`, allowing the reference changes described above. That comparison leaves out the proof you are displacing.

Before applying the change, the runner also compares the current canon with the versions recorded at preparation.

* For `Small.bound`, it checks the entire Lean declaration, including the proof being displaced, even when the change lists no `replace` entry for it. A separate check covers the whole record you are replacing.
* For `Small.bound_alt`, it checks the `proves` and `refutes` fields and the contents of `## Proof`, treating an absent proof as empty and ignoring surrounding whitespace. Changes confined to the alternative's explanation or literature section can go unnoticed.

If a comparison fails at publication, the runner returns the whole task to a replacement organizer with the reason. The same happens if the receipt lacks the information needed to check the destination's Lean declaration or the alternative's written proof.

After publication a reader using the old name gets a pointer to the survivor, and `view Small.bound --part history` includes the retired record in this example. Make the change of name clear in your description for readers following older references.

## Descriptions

Use [the record and description formats](records.md). Each description should help someone choose what to open among its neighbors. A folder identifies a part of the mathematics. A module line tells the reader which results or constructions are there, and each element's self-description states what it gives.

### Work through `index --due`

| What the listing flags | How to investigate |
|---|---|
| Missing module lines | Read `index <module>` and open the records behind unclear self-descriptions. |
| Missing folder descriptions | Read `index <folder>`, including the subfolders. A reader one level up sees only the outer description. |
| Folders with newer modules | Check the description against each listed module, even deep in the folder. Include a purpose drawn from new material in the test. |
| Untested descriptions | Test the current text and include it with the result. |
| Reports of a missed element | Retrace the reader's purpose and test it where the route failed. Check the named description too, even if the repair belongs at another level. |
| Folders marked `Boundary:` | Reconsider the filing and check what readers can find while it remains as it is. |
| Folder listings over 50,000 characters | See whether the mathematics falls into distinct parts. Length alone does not justify a split. |

If a description still serves, confirm it by including the unchanged text and testing it. If it misses a new kind of result, explain that kind in terms a researcher would recognize. For instance, “Comparisons of triangular numbers with squares in both directions, with the ranges where each holds” can cover a new upper bound without another sentence. Put the constant and its hypotheses in the module line and record where readers need them.

When a folder description has grown into a list of results, reconsider the subjects they have in common. Keep names that readers will recognize, such as a classical theorem, and make room for material unlike the rest. Before dropping detail, check that the module lines still lead to it. Restore missing information there in the same change. No due list detects this problem for you.

### A folder that does not follow a natural boundary

Describe what is actually there. When material belongs elsewhere, finish with a separate paragraph beginning `Boundary:`. Say what is out of place and where it belongs. Give a pointer back from the place readers are likely to look. Keep the paragraph until the filing is fixed. Only the last paragraph can begin with that label, and it must follow the description and contain an explanation.

A coherent subject may itself have several substantial parts. If readers would benefit from choosing among them before seeing every module, move a part into a subfolder and describe it there. Revise the outer description to help readers decide whether to enter. A large folder on one topic can remain a single folder.

### Test the reader's choice

Before preparing, give each module line at least one purpose and each folder description at least three different purposes. Use the `target` and `purpose` format in [the candidate guide](change-format.md). Where a module and folder share a name, specify the intended item, for example `Small.Bounds (folder)` or `Small.Bounds (module)`.

Draw purposes from across the contents, including what you no longer mention by name. Include every reported purpose that applies. If the result moved or a report names something that never entered the canon, check what the reader actually needs and test the appropriate destination. Do not ask a reader to find a result where it does not exist.

Run `descent-test` with `commands.canon`. The reader sees one level with your proposed texts and module layout. Check which neighbors the reader opened too. Try purposes aimed at a neighboring item to see whether your description draws readers away from it. Passing shows only that the reader chose the target for that purpose.

If a fair purpose fails, repair the route and test again. Correct a purpose only when it misstates the need or the target. An unavailable reader leaves a record that preparation accepts. Retry if availability may have changed. A description with no passing result and only unavailable results is published as untested. In a new session, run the test yourself even if a predecessor left a receipt. Preparation checks that the results belong to this session and the current text.

## Prepare and check against the current canon

1. Read `index --due` again before confirming descriptions. Compare your work with any intervening publications, including changes to descriptions. Run `commands.prepare` after testing. A text-only change needs preparation but no Lean build. If the command reports a pending build, repeat it to get the outcome. Correct errors and prepare again.
2. Check the summary and `output/prepared.json` against your intentions. For descriptions, compare `descriptions.revision` in the receipt with the revision on `index --due`. The top-level `revision` tracks the Lean library and can lag behind. If the listing you used is older, read it again and check every affected folder against the modules that arrived. Preparation does not list those modules for you.
3. Whenever the result includes `open_reports`, read every entry. It gives the description, element, purpose, origin in `from` and whether the proposed confirmation would clear the report at this revision. Address each purpose even if `answered_at_this_revision` is false. If a report reveals a gap in the text or the tests, fix it, run the test again and prepare again. Once you have addressed it, a report that must wait for a later revision can stay listed.

A report clears by the revision of the description, so publication alone does not show that the reader's problem was solved. A published report needs confirmation against its revision or later. A report kept from an unpublished candidate needs a **later** revision because keeping it does not advance the revision. If a name denotes both a folder and a module, both descriptions must reach the required revision. A later organizer may need to confirm the text again.

After the examination, if you changed a description, a purpose or the neighboring items a reader would see together, run `descent-test` again on the updated proposal. If your output includes `change.json`, prepare again after any edit, even to `organization.json` alone. If the canon has advanced while you worked on Lean, check the current sources and prepare again before finishing. Review the new results as above. If your only file is `organization.json`, skip preparation even after corrections. In either case run `commands.check`.

At publication the runner checks retirements again, builds changed Lean sources and compares declarations with the current canon. If your change conflicts with a newer proof or record, fails the checks or cannot build, a replacement organizer gets the whole task and the reason.

Descriptions have a separate rule. A description for a folder or module that has disappeared is skipped. For an item that remains, a newer description can be overwritten, so check its actual text before submitting.
