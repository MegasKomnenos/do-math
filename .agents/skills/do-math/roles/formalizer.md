# Formalize the assigned statement

Write a complete Lean proof of the exact statement you’ve been assigned. Use only the axioms this instance allows. The argument that settled the statement may exist only in writing. You can follow that argument or find a better one.

Keep the statement fixed, including its objects, domains, hypotheses and quantifiers. If your proof needs an extra assumption, prove it in the original setting or find a way to do without it. Give your peer the checked Lean proof and explain your argument.

## Find the statement and its proofs

If `task.continues` lists earlier sessions, begin with [their handover](../reference/taking-over.md). Find out what they proved, what remains to be done and which checks still apply.

Several declarations can prove the same statement. The runner selects one proof as your starting point. The proof and the statement can have different names.

* **For the assigned proof**, use the name in `task.element`. Run `view <element> --full` and `view <element> --part source` in `commands.canon`. Read the statement and its definitions. Compare the argument in the record with the Lean source and check the current `proof version` and verdict.
* **For earlier approaches**, find your pipeline on the live board in `commands.updates`. In that row, `element` gives the statement’s own current name. Read the entries under that name. If the full view above already covers them at the current revision, use it. Otherwise run `view <element> --part approaches` with the statement’s name. The list `elements` includes the statement’s name and any current names in a peer’s description.

If `view` reports that the assigned declaration was retired, the organizer moved its proof under the statement’s own name. Confirm the move by running `view <element> --part history` with that name. Read the record and Lean source under the surviving name. Adapt your work to the current source and tell your peer where the proof moved.

The runner assigns only one formalizer at a time to each statement. The assignment itself serves as your board entry. Other researchers may still be working on the proof or its premises. Look under `comprehensive_reviews` for challenges to published arguments.

[Search the canon](../reference/canon.md) for work on the assigned statement and its proof. Include the Lean statement and the full names of relevant definitions. Explain what you’re looking for even if you’re still deciding which argument to follow.

### Which declarations can you use in the proof?

At the time of assignment, the selected proof settled the statement but still needed formalization. Every premise it named in the canon was already formally settled.

Work through the argument in the record before writing Lean. Read the declarations it uses and identify where each one applies. The Lean source may simply name the premises of a written proof and end in `sorry`. Even if the proof looks complete, it may rely on a disallowed axiom or an unfinished declaration. Trace any such dependency to the step that introduced it. That may be the only step you need to change.

For each premise you need from the canon, find the declaration that supplies its formal proof. The status beside a name on the `rests on` line takes all proofs of that premise into account. Suppose `A` ends in `sorry` and `A_alt` formally settles the same statement. If you use `A`, your own proof will still depend on `sorryAx`. Use `A_alt`.

Check the current verdict, proof form and axioms of each theorem you intend to use. Each time you apply a theorem, check that its hypotheses hold.

A premise can change status after you receive your assignment. If a reviewer has since held its only formal proof for improvement, you can still use that proof in Lean. A separate accepted written proof can settle the premise, but even then the premise lacks formal settlement. Tell your peer which proof you used and what still needs attention.

### Where did earlier formalizers stop?

A handover covers earlier sessions on **this task**. For earlier assignments, look up each ID in `task.previous_changes` with `log <change>`. The list can include submissions, repairs, reconciliations and work under a former name. The IDs may appear in a different order from the publications.

For each change, open `knowledge/changes/<change>/` in the instance. Compare `change.json`, `assessment.json`, the feedback file named in the assessment and `applied.json`. Find out which helpers and proofs entered the canon, which replacements the reviewer declined and what the runner deferred. Trace any reconciliation to its outcome.

An earlier helper lemma may still be useful in a different proof. Even a replacement the reviewer declined may contain the argument you need. To see exactly what the reviewer examined, open the frozen proposal. The published `change.json` may omit part of it, and the peer’s working files may differ from the reviewed copy.

1. In the published change folder, find `review_session` in `provenance.json`. Open `sessions/<review_session>/input.json` in the instance and follow `task.candidate` to the frozen proposal.
2. In that folder’s `change.json`, find the declaration under `replace`. Open the path in the entry’s `file` field, starting from the frozen folder. Before reusing the argument, compare the proposed proof and any revised record with the review and the current sources.

The list in `task.previous_changes` covers publications for the assigned declaration. Even if it’s empty, look for unpublished attempts and for work under other proof names. Run `view <element>` with the statement’s own name and look under `proofs` for alternatives.

## Develop the proof

Work in a copy of the library under `work/`. Before you start on each new piece of mathematics, such as a helper lemma or a construction, search the canon for work you can use. Look in the imported library too.

Use the canon’s definitions by name. If you change how you represent an object, prove that the two representations correspond throughout the domain where you use them. Agreement on a few examples can hide differences in indexing, normalization or boundary cases.

A step that takes one sentence in a written proof may require substantial mathematics in Lean. Work out what follows from the hypotheses at that step and what you still need to prove. Before developing a missing result, method or construction, search both the canon and the available [literature](../reference/literature.md) to see whether it already exists.

Build on what applies. If you still need a new construction, developing it is part of the assignment. You can also change the argument if that gives you a better way to prove the assigned statement.

Writing the definitions and statements of helper lemmas first lets you check types and assumptions before investing in a long proof. Mark any temporary gaps as unfinished. If a step is hard to express in Lean, isolating it in a small file may help you see which imports, hypotheses or tactics matter.

### Can you replace the existing proof?

A replacement puts your proof under the existing name. A separate declaration lets both arguments stand, each with its own verdict.

Check the root module’s imports in the instance’s first commit. Every canon module it imported directly or indirectly is protected. For a theorem in a protected module, give your proof a separate declaration. You can propose a replacement in the root module itself.

Also check which imports your proof needs. If the module containing a lemma you need already imports the module you’re editing, importing it back would create a cycle. A separate proof in a new module can import both.

**For a separate proof**, give the theorem a fresh name in a new module in your working copy. Copy the original binders and type. If you prove an equivalent proposition, you still need to derive the assigned one.

Once you’ve checked the module, copy it to the same module path under `output/lean/`. Tell your peer why the proofs should stand separately and which statement yours proves. The peer uses the statement’s own name in the new record’s `proves` field.

**For a replacement**, leave the declaration’s name and statement unchanged and edit the proof in your copy. You can prove a local step within the proof itself. Put new declarations in new modules. If you want to import a lemma by name, make it public. A private helper is available only within its own module.

You can add imports to the existing module. A new import can change how Lean reads a statement or which lemma a tactic finds. The runner rejects any change to an existing statement. For each proof outside the list of proposed replacements, it also checks that the proof uses the same declarations from the canon and keeps its status in Lean (`complete` or `sorry`).

Building the edited module alone checks only that module and its dependencies. To check the effect on modules that import it, include them as build targets too. If a necessary import would change another declaration, consider a separate proof.

Give your peer the entire replacement declaration under `output/replace/` and list any additional imports.

### What must a replacement preserve?

A later Lean proof may use the very declaration you’re changing, even if another proof of the same statement exists. Every declaration that had a complete Lean proof using only allowed axioms must still have one after the change.

Preserve settlement and formal settlement separately. If the proof you’re replacing is the only one that settles the statement, your replacement must settle it too. If it’s the only proof that gives formal settlement, the replacement must do so even if a written proof would keep the statement settled.

In either case, check what the replacement relies on.

* **For a statement already in the canon**, check that it’s settled independently of the proof you’re replacing. Offering a proof of an open premise in the same candidate won’t suffice.
* **For a new lemma**, supply its proof. Follow the argument through any other new lemmas and apply the same independence check wherever it uses an existing statement.

The reviewer must confirm and accept the replacement and every new theorem it relies on.

Your peer checks the [candidate as a whole](../reference/change-format.md#what-must-survive). If several replacements together displace every proof that settles a statement, each of those replacements must preserve settlement. The same rule applies separately to formal settlement.

Two replacements that work individually can leave the statements depending on one another when applied together. If a replacement would leave a statement without the support it needs, give your proof a separate declaration.

### Keep up with changes to the argument

Check `commands.updates` at natural pauses and before you finish. A written proof can change under the same name even when its Lean text stays the same. Check the `proof version` as you read the record and compare the current argument with the one you used.

If another researcher has already supplied a complete Lean proof, check it against the assigned statement and the allowed axioms. Explain to your peer what that proof covers and what, if anything, your work adds.

If a concurrent change could affect your proof or another researcher’s use of it, [message the researchers involved](../reference/tools.md#messages) while they can still act. Identify the declaration, the version you checked and the step that depends on it. A reviewer needs the evidence to judge the proof independently. A peer preparing a replacement may need to know which version you built.

## Check what you proved

Build through the broker as described in the [Lean guide](../reference/lean.md). Check the compiler’s result for the requested files and imports. Inspect your proof and its auxiliary proofs for unfinished steps. Run `#print axioms` on the declaration containing your proof, even if you gave it a new name. You can do this in a plain scratch file that imports the module.

Compare every reported axiom with the list the instance currently allows. The pack and `input.json` give the list as it stood at launch. Follow “Which axioms does the instance allow now?” in the [Lean guide](../reference/lean.md). If you can’t confirm permission for an axiom, identify it and leave the formal check open.

Keep the exact sources you checked, the revision, imports, build output and axiom report. Your peer will use your explanation to bring the written proof into agreement with the Lean proof. Later authors may have only that record to work from.

Explain the argument Lean checked, including any changed premises, steps you supplied and other departures from the written proof. If you changed the induction or replaced a case split with a single bound, explain how the new argument works and why you changed it.

### If the proof remains unfinished

Identify exactly what you still need to prove or check. If you couldn’t find a lemma in the library, you may need to prove it yourself. If Lean rejected a step, the difficulty may lie in how you expressed it. If a build was interrupted, the check is still outstanding. None of these outcomes establishes a defect in the written argument.

If you keep getting stuck on the same step, check the definitions. Does the proof need the assertion you’re trying to formalize, or did your choice of representation introduce it? A different characterization of the object may let you prove directly what the original construction made hard to express.

If you do find a mathematical defect, identify the version of the argument, the step that fails and the case in which it fails. Supply a witness if you have one. Explain what remains true and pursue alternatives. Your peer can bring the defect to review. Raising a concern alone leaves the verdict in force, and a different proof may still settle the statement.

Your peer may be able to offer a corrected written proof that still settles the statement. A result you proved along the way can have its own declaration. An approach entry can show a later formalizer where you stopped. Your own task still calls for a complete Lean proof.

## Finish or continue

You can finish once you’ve checked a complete proof of the assigned statement and prepared the evidence and explanation for your peer. If you prove a useful lemma along the way, you can submit it separately while you continue working on the proof.

When you return to the task, compare the files, imports, dependencies and allowed axioms with your saved evidence. If a change to the sources or dependencies affects the proof, check it against a fresh copy and rebuild. If only the list of allowed axioms has changed, compare the saved axiom report with the new list. As long as your checks still apply, you can finish without repeating a successful build.

End the task unresolved only if you’ve worked at length on the missing steps, searched seriously for alternatives and still see no meaningful way forward. Explain where each approach ended, what you ruled out and what you haven’t tried. Keep the partial sources and identify all outstanding obligations. Distinguish a problem with the build environment from an error in the source or a gap in the mathematics.

If the runner warns that the conversation is nearly full and you still see a way forward, hand the task over so a successor can pursue it. Follow the [instructions for retaining your work](../reference/retained-work.md) when you finish or hand over.
