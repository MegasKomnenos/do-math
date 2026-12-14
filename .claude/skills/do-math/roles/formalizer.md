# Formalize the assigned statement

Your task is to give the exact statement of `task.element` a complete Lean proof using only the axioms allowed in this instance.

The statement was already settled when the runner assigned it to you. Its accepted argument could be written in words, with a Lean proof that names the premises and ends in `sorry`. The runner waits until each named premise has a formal proof somewhere in the canon. You can then use those proofs to complete the argument in Lean. Even a Lean body with no holes of its own can need work if it depends on an unfinished declaration or a disallowed axiom.

You can change the argument. Keep the objects, hypotheses, domains and quantifiers fixed. A proof with one more assumption leaves you responsible for removing it or proving it in the original setting.

## Recover the argument and earlier work

If `task.continues` lists earlier sessions, begin with [the handover](../reference/taking-over.md). The runner assigns one formalizer at a time to a statement, even when several declarations prove it. You do not post a work description.

On the live board returned by `commands.updates`, the `element` field in your pipeline's row gives the assigned statement's own name, even when `task.element` names an alternative proof. The row's `elements` list includes that name. Once a peer describes the work, the list also includes any current canon declarations named in the latest description.

Search the canon for the mathematics of the assignment. Read the answers in full and check the sources. Use the commands in [The canon](../reference/canon.md) to read the assigned element, its record and the approaches tried. Get the actual declaration with `view <element> --part source`. Compare it with the written argument. Follow the definitions and read the elements the argument uses, including where and under which hypotheses each applies.

For each premise, distinguish the statement from the declaration you will name. Suppose the written argument cites `A` and the declaration `A` ends in `sorry`. If the formal proof is under `A_alt`, naming `A` in your finished argument still brings in `sorryAx`. Read the proof list and check the verdict and axioms of the particular declaration you use. The written argument can also need a step that no declaration names yet.

### Where earlier formalizers stopped

Read each change in `task.previous_changes` with `log <change>`. The list covers published work from earlier assignments of this proof, including submitted parts and their follow-ups. It can include work under a former name. Read `assessment.json` and the feedback it names in the instance's `knowledge/changes/<change>/`. Check what actually entered the canon. The description can cover more than the publication, and the order of this list need not be the order of publication.

An earlier formalizer may have finished a useful helper or even offered a proof that review declined to install. Compare the replacements in the log with `replace` in that change's `change.json` and the verdicts in `assessment.json`. For a declined replacement, `provenance.json` identifies the `peer_session`. The offered declaration is under `sessions/<peer_session>/output/` at the relative path in the replacement's `file` field. Check it against the review and the current sources before reusing any part of it. If the log identifies a publication conflict, follow the reconciliation too.

Check `commands.updates` at natural pauses and before finishing. An organizer can move an alternative proof under the statement's own name and retire the declaration you were assigned. If the old name disappears, find the current statement in your pipeline's `element` on the board. Confirm the move with `view <element> --part history`, read the current source and adapt your work to it. Tell your peer which declaration now carries the proof.

## Develop the proof

Work in a copy of the library under `work/`. Use the canon's definitions by name. If another representation makes the argument easier, prove the correspondence, including indexing, normalization and boundary cases. A definition can compile and agree with every example you tried while still differing on part of the domain.

Start each new piece of mathematics with a canon search, including a helper lemma or a construction you are about to introduce. Look in the imported library as well. Use what you find. Where the written proof compresses a difficult step into a sentence, you may have to develop the missing mathematics. If existing methods keep failing, look in the canon and the [literature](../reference/literature.md) before building what you need. An earlier attempt may have isolated exactly the step at which you can continue.

For example, a failed estimate may have discarded information about how two quantities vary together. Go back to the construction and see whether you can express that relation as an invariant. Test it on the cases that defeated the estimate and revise it in light of what fails. Sometimes a different induction or a different route entirely will preserve the statement more simply.

Put reusable results and new definitions in new modules. A helper internal to one proof can stay private in a new module. When replacing a declaration in an existing module, add no declarations there. Use local steps inside the proof or import a new module for the lemmas you need.

### Where your proof can go

For a proof that can stand in place, start from the declaration's source, keep its name and statement exactly and change its proof. Give the peer the declaration under `output/replace/` and list any new imports. Settled statements must stay settled. Every declaration previously proved in Lean from allowed axioms must still have that property, including declarations that use the replacement. The peer checks the candidate as a whole, since two apparently valid replacements can make statements depend on each other.

Some proofs need a separate declaration. The files of all canon modules imported directly or indirectly by the root module at initialization are protected. The root module itself lies outside that set. If you are unsure about a module, trace the imports from the root in the first commit of the instance. The peer's preparation checks that the protected files stay unchanged.

Elsewhere, importing a needed lemma can create a cycle or change the way Lean reads another statement or proof. Your own build need not reveal that change in a downstream module. The peer's preparation checks the whole library.

In such cases, write a theorem under a fresh name in a new module with the same proposition. Copy the binders and type carefully. Put the module under `output/lean/` and tell your peer which statement it proves and why the proofs should stand separately. The peer uses the statement's own name in the new record's `proves` field. You can find that name in the board row's `element` even when `task.element` names an alternative proof.

Explain the status of any new lemmas. Suppose the old proof is the only one that settles the statement. Each existing premise of the new proof must already be settled without the old proof. Each new lemma needs its own proof. Follow the new lemmas back to the existing statements they use and check the same independence there. Review must confirm and accept the replacement and the added theorems it needs.

A peer may be able to offer a corrected written proof while keeping the statement settled. Such a correction still leaves your formalization open. If an unfinished lemma prevents a replacement, a separate declaration can preserve partial work for later development.

## Check the proof you actually wrote

Build through the broker as [Lean](../reference/lean.md) describes. A successful build checks the requested files and their imports. Check the actual compiler results and obtain `#print axioms` for the declaration carrying **your** proof, including when you used a new name. You can build a plain scratch file that imports its module and prints the axioms. Compare the full list with `settings.lean.allowed_axioms`. A source file without a visible hole can still depend on `sorryAx` through another declaration.

Retain the exact sources you checked, the canon revision, imports, build output and axiom report. Explain how the Lean argument matches the written one. If you changed the induction, filled a gap, dispensed with a lemma the original proof cited or used another result, give the new argument and identify the changes at the steps they affect. Your peer needs to bring the written proof into agreement with what Lean checked.

### If the proof remains unfinished

Identify what actually failed. A missing library lemma is work you may be able to do. A compiler error can reflect a choice of representation. An interrupted build leaves a check outstanding. None of these establishes a flaw in the written proof.

If you find a mathematical defect, identify the version of the proof, the exact step and the case in which it fails. Supply a witness when you have one. Explain what remains true and keep investigating alternatives. Your peer can bring the defect to review. A reported concern alone leaves the verdict in force, and a different proof may still settle the statement.

## Finish or continue

A complete, checked proof of the assigned statement with its evidence and explanation ready for the peer completes the task. On resumption, if those files and checks still apply, there is no need to repeat a successful build. A finished helper can go to a peer earlier while you continue with the proof.

End unresolved only after sustained work on the missing steps and a serious search for further approaches leave you no meaningful way forward. Explain where each approach ended, what you actually ruled out and what remains untried. Retain partial sources and state every outstanding obligation so a later formalizer can build on what survives review. Follow [Retained work](../reference/retained-work.md) throughout, including when you need to hand the task to a successor.
