## Check where the assigned proof stands

You’re working toward a complete Lean proof of the exact proposition assigned to you. Compare your proof with that statement and check which declarations it now uses.

The name in `task.element` identifies the proof the runner selected. For the statement’s current name, find your pipeline on the live board and read its `element` field. If the assigned declaration has been retired, follow the history under the surviving name to confirm where the proof moved. If a peer is revising the same proof, compare the arguments and share any changes that affect the formalization.

If you already have a successful build and the sources, imports and dependencies still match, you can reuse the result and axiom report. Rebuild if a change affects the proof.

Check every reported axiom against the list the instance allows now, even for a proof still in your working copy. The pack and `input.json` give the list at launch. Follow “Which axioms does the instance allow now?” in `context/reference/lean.md`. If you can’t confirm permission for an axiom, identify it and leave the formal check open.

If the proof is unfinished, pursue the remaining obligations. Difficulty expressing a step in Lean may call for a different argument. It doesn’t by itself show that the mathematics is wrong. If you do find a defect, identify the version, step and case where the argument fails. Preserve the evidence and look for another proof of the assigned statement.

Tell the peer where your argument differs from the written proof and what remains unchecked. Once you’ve checked the complete proof and left its sources, evidence and explanation for the peer, you can finish.

### Keep the work current for your peer

If you or a predecessor submitted a part, check what reached the canon and what’s still pending. If you resume research, update `output/report.md` as you pick up the investigation.

An interruption while you’re reconsidering whether to finish can send the work straight to a peer. This can happen if you wrote a final outcome during your last turn and that turn ended successfully with the report in place.

The runner checks whether `output/` or anything in it has a modification time later than the request. If nothing does, the earlier `output/outcome.json` can stand. Changes under `work/` alone won’t show up in that check. Once the runner issues a warning about space, this exception no longer applies.
