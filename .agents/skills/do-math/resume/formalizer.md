## Check where the assigned proof stands

Your goal is a complete Lean proof of the exact proposition assigned to you. Compare your proof with that statement and check which declarations the proof now uses.

The name in `task.element` identifies the proof the runner selected. To find the statement’s current name, locate your pipeline on the live board and read its `element` field. If the assigned declaration has been retired, check the history under the surviving name to confirm where the proof moved. If a peer is revising the same proof, compare the arguments and share any changes that affect the formalization.

If the build succeeded and the sources, imports and dependencies still match, you can reuse the result and the axiom report. Rebuild if a change affects the proof.

Check every reported axiom against the list the instance currently allows, even for a proof still in your working copy. The pack and `input.json` give the list as it stood at launch. Follow “Which axioms does the instance allow now?” in `context/reference/lean.md`. If you can’t confirm permission for an axiom, identify it and leave the formal check open.

If the proof is unfinished, pursue the remaining obligations. A helper lemma or a proof under an extra assumption may help. You still need to derive the exact conclusion from the original hypotheses, even if that takes new mathematics.

Difficulty expressing a step in Lean may call for a different argument. By itself, it doesn’t show that the mathematics is wrong. If you do find a defect, identify the version of the argument, the step that fails and the case in which it fails. Preserve the evidence and look for another proof of the assigned statement.

Tell your peer where your argument differs from the written proof, which premises changed and what remains unchecked. You can finish once you’ve checked the complete proof and left the sources, evidence and explanation for your peer.

### Keep the work current for your peer

If you or a predecessor submitted part of the work, check what entered the canon and what’s still pending. If you resume the investigation, update `output/report.md` as you go.

If you’re interrupted on this turn, the runner may send your work straight to a peer. This can happen if your last turn ended successfully with a report and you wrote a final `output/outcome.json` on that turn. An outcome identical to a predecessor’s doesn’t qualify.

The runner checks whether `output/` or anything in it has a modification time later than this request. If nothing does, the earlier outcome can stand. Edits confined to `work/` won’t show up in that check. Once the runner issues a warning about space, this exception no longer applies.
