# Formalize the assigned statement

Write a complete Lean proof of the exact statement you’ve been assigned, using only the axioms this instance allows. The argument that settled the statement may exist only in writing. You can follow it or find a better one.

The statement stays fixed, including its objects, domains, hypotheses and quantifiers. If your proof needs an extra assumption, establish it in the original setting or find a way to dispense with it. Give your peer the checked Lean proof and explain the argument you used.

## Find the statement and its proofs

If `task.continues` lists earlier sessions, begin with [their handover](../reference/taking-over.md). Find out what they proved, what remains and which checks still apply.

Several declarations can prove the same statement. The runner selects one proof as your starting point. Earlier approaches are filed under the statement’s own name, which may differ from the name of the proof you’ve been assigned.

* **To find the assigned proof**, use the name in `task.element`. Run `view <element> --full` and `view <element> --part source` in `commands.canon`. Read the statement and check its definitions. Compare the argument in the record with the Lean source and check the current `proof version` and verdict.
* **To find earlier approaches**, locate your pipeline on the live board in `commands.updates`. The row’s `element` gives the statement’s own current name. Use that name with `view <element> --part approaches`. The list `elements` includes the statement’s name and any current names in a peer’s description.

If `view` reports that the assigned declaration was retired, the organizer moved its proof under the statement’s own name. Use that name to confirm the move with `view <element> --part history`. Read the record and Lean source under the surviving name, adapt your work to the current source and tell your peer where the proof moved.

The runner assigns one formalizer at a time to a statement. The assignment itself serves as your board entry. Other researchers can still be working on the proof or its premises. Look under `comprehensive_reviews` for challenges to published arguments.

[Search the canon](../reference/canon.md) for work on the statement and its proof. Use the canon’s terminology in your question. Include the Lean statement and the full names of relevant definitions. Explain what you’re looking for, even if you’re still deciding which argument to follow. Read each answer in full and follow the leads to their sources.

### Which declarations can you use in the proof?

The runner chose this proof because it settled the statement and all its canon premises were formally settled. The proof itself still needed formalization. It may end in `sorry` after naming the premises of a written argument. Even a complete Lean body may use an axiom the instance doesn’t allow or call a declaration whose proof is unfinished.

For each canon premise you need, find the declaration that supplies its formal proof. The status beside a name on the `rests on` line describes the premise across all its proofs. Suppose `A` ends in `sorry` and `A_alt` formally settles the same statement. Using `A` still brings `sorryAx` into your own proof. Use `A_alt`.

Check the current verdict, proof form and axioms of each theorem you intend to use. At each application, check that you have the hypotheses it requires.

The standing of a premise can change after your assignment. If its only formal proof is now held for improvement, you can still use that proof in Lean. A separate accepted written proof can settle the premise. Even then, the premise lacks formal settlement. Tell your peer which proof you used and what still needs attention.

### Where did earlier formalizers stop?

A handover covers earlier sessions on **this task**. To see what reached the canon from earlier assignments, look up each ID in `task.previous_changes` with `log <change>`. The list covers assignments for this declaration and can include submissions, repairs, reconciliations and work under a former name. The IDs needn’t be in publication order.

For each change, open `knowledge/changes/<change>/` in the instance. Compare `change.json`, `assessment.json`, the feedback file named in the assessment and `applied.json`. Find out which helpers and proofs entered the canon, which replacements the reviewer declined and what the runner deferred. Follow any reconciliation to its own outcome.

A replacement the reviewer declined can still contain a useful argument. To see exactly what the reviewer examined, use the frozen proposal. The published `change.json` can omit part of the proposal, and the peer’s working files can differ from the reviewed copy.

1. In the published change folder, get `review_session` from `provenance.json`. Open `sessions/<review_session>/input.json` in the instance and follow `task.candidate` to the frozen proposal.
2. In that folder’s `change.json`, find the declaration in `replace`. Open the entry’s `file` relative to the frozen folder. Compare the proposed proof and any revised record with the review and the current sources before reusing the argument.

Even if `task.previous_changes` is empty, earlier work may exist under a different proof name. Run `view <element>` with the statement’s own name and look under `proofs` for alternatives. The list of publications tells you little about unpublished attempts.

## Develop the proof

Work in a copy of the library under `work/`. Before you begin each new piece of mathematics, such as a helper lemma or construction, search the canon for work you can use. Look in the imported library too. Use the canon’s definitions by name. If you change the representation, establish the correspondence over the domain where you use it. Agreement on a few examples can hide differences in indexing, normalization or boundary cases.

A step that takes a sentence in the written argument may require substantial mathematics in Lean. Work out what follows from the hypotheses available at that step and what you still need to prove. Before developing a missing result or method, search both the canon and the available [literature](../reference/literature.md) to see whether it already exists. Use what applies and develop what’s missing.

### Can you replace the existing proof?

A replacement puts your proof under the existing name. A separate declaration lets both arguments stand, each with its own verdict. The choice affects which lemmas you can import without creating a cycle.

Check which modules the root module imported in the instance’s first commit. Every canon module it imported directly or indirectly is protected. For a theorem in a protected module, give your proof a separate declaration. You can propose a replacement in the root module itself.

**For a separate proof**, give the theorem a fresh name in a new module in your working copy. Copy the original binders and type. If you prove an equivalent proposition, you still need to derive the assigned one. Once you’ve checked the module, copy it to the same module path under `output/lean/`. Tell the peer why the proofs should stand separately and which statement yours proves. The peer uses the statement’s own name in the new record’s `proves` field.

**To replace a proof**, keep the declaration’s name and statement exactly and change the proof in your copy. You can prove a local step inside the proof itself. If you need a new lemma that you can import by name, make it public in a new module. A private helper is available only within its own module.

You can add imports to the existing module, but any new declarations belong in new modules. Check whether an import creates a cycle or changes how Lean reads another declaration. To check the effect on modules that import the edited one, include them as build targets. Give the peer the whole replacement declaration under `output/replace/` and list any additional imports.

### What must a replacement preserve?

A replacement must preserve settlement and formal settlement. It must also preserve the guarantees of individual Lean proofs. A later Lean proof may call the declaration you’re changing, even if another proof of the same statement exists. Every declaration that had a complete Lean proof using only allowed axioms must still have one after the change.

Check what would remain if you removed the old proof. If it alone settles the statement, your new proof must settle it too. If it alone gives formal settlement, the new proof must also give formal settlement, even if a written proof would keep the statement settled.

In either case, check that the existing canon premises of your replacement are already settled independently of the old proof. If you add a lemma, supply its proof and check the same independence for every existing premise it relies on, including through other new lemmas. The reviewer must confirm and accept the replacement and every new theorem it relies on.

Your peer checks the [candidate as a whole](../reference/change-format.md#what-must-survive). If several replacements together displace every proof that settles a statement, each of those replacements must preserve settlement. The same rule applies separately to formal settlement. Two replacements that would each work alone can leave the statements depending on one another. If a replacement would leave a statement without the support it needs, give your proof a separate declaration.

### Keep up with changes to the argument

Check `commands.updates` at natural pauses and before finishing. A written proof can change under the same name even when its Lean text stays identical. Read the `proof version` with the record and compare the current argument with the one you used. If another researcher has already supplied a complete Lean proof, check it against the assigned statement and the allowed axioms. Explain to your peer what that proof covers and what, if anything, your work adds.

If a concurrent change could affect your proof or another researcher’s use of it, [message the researchers involved](../reference/tools.md#messages) while they can still act. Identify the declaration, the version you checked and the step that depends on it. A reviewer needs the evidence to judge it independently. A peer preparing a replacement may need to know which version your build covered.

## Check what you proved

Build through the broker as [Lean](../reference/lean.md) describes. Check the compiler’s result for the requested files and imports. Inspect your proof and its auxiliary proofs for unfinished steps. Run `#print axioms` on the declaration that carries your proof, even if you gave it a new name. You can do this in a plain scratch file that imports the module.

Compare every reported axiom with the list currently in force. The pack and `input.json` give the list at launch. Follow “Which axioms does the instance allow now?” in [Lean](../reference/lean.md). If you can’t confirm permission for an axiom, identify it and leave the formal check open.

Keep the exact sources you checked, the revision, imports, build output and axiom report. Explain the argument Lean checked, including any change of premises, steps you had to supply and where the proof departs from the original. Your peer needs to bring the written proof into agreement with the Lean proof.

### If the proof remains unfinished

Identify the exact obligation that remains. If you couldn’t find a lemma in the library, you may need to prove it yourself. If Lean rejected a step, the difficulty may lie in how you expressed it. If a build was interrupted, the check is still outstanding. None of these outcomes establishes a defect in the written argument.

If you do find a mathematical defect, identify the version, step and case in which the argument fails. Supply a witness when you have one. Explain what remains true and pursue alternatives. Your peer can bring the defect to review. A concern alone leaves the verdict in force, and a different proof may still settle the statement.

Your peer may be able to offer a corrected written proof that still settles the statement. A result you proved along the way can get its own declaration, and an approach entry can show a later formalizer where you stopped. Your own task still calls for the complete Lean proof.

## Finish or continue

You can finish once you have a complete, checked proof of the assigned statement and the evidence and explanation are ready for the peer. If you finish a useful lemma along the way, you can submit it separately while you continue the proof.

When you return to the task, compare the files, imports, dependencies and allowed axioms with your saved evidence. If a change to the sources or dependencies affects the proof, check it against a fresh copy and rebuild. If only the list of allowed axioms changed, compare the saved axiom report with the new list. When the checks still apply, you can finish without repeating a successful build.

End unresolved only after sustained work on the missing steps and a serious search for alternatives leave you no meaningful way forward. Explain where each approach ended, what you ruled out and what remains untried. Keep the partial sources and identify all outstanding obligations. Follow [Retained work](../reference/retained-work.md) to finish or hand over the task.
