## Finish your independent review

Whether you’re reviewing a candidate or investigating published work, you need two complete independent reports in addition to your own examination. Look for two from Claude Opus, each from its own conversation. Check each reader’s model, effort, briefing and coverage against the requirements of this assignment. See `context/reference/examinations.md` for the exact models and effort required.

If an unfinished `assessment.json` is already in `output/`, move it back under `work/` while you complete the review.

Keep the reports you can verify. How you recover a missing report depends on how you commissioned the review.

* **Native delegation.** Look for the reader’s final message in this conversation. The previous CLI process has exited. A reader who was still working when it closed can no longer send a report. If the report never arrived, recover any useful files, then commission the missing review again with the required model and the full briefing.
* **`commands.subreview`.** Look in the folder you passed to `--folder`. If `examination.json` shows `status: "completed"`, read `report.md` there. Repeating the command returns the saved report. Use a new folder if the reader left part of the assignment unchecked or you need to change the briefing. If the command was interrupted in this session, check that it has ended before repeating it with the same model, folder and briefing.

Continue your own examination while the readers work. If a candidate offers a complete Lean proof, run `commands.verify` yourself unless you already have a result from this session that still applies. Compare the reported axioms with the list the instance currently allows. In a comprehensive review, trace how the published results are actually used.

Wait for both reports during this turn. If either is unavailable, say which one is missing and why in `work/report.md`. Keep the unfinished assessment under `work/`.

Once you have both reports, check the findings at their sources, even where all three of you agree. Resolve disagreements yourself. Distinguish a gap in an argument from a check you couldn’t complete.

### Before submitting the assessment

Check for updates again and revisit claims affected by intervening publications. Match each withdrawal or confirmation to the argument you examined, including the written proof. If the proof has changed, assess the new argument independently before acting on it.

Judge whether each deduction is correct, whether to accept a correct proof and, for a candidate, whether to publish the work. Consider the cost and benefit of a repair separately. An improvement worth pointing out may still be one you can leave for later work.

Follow `context/reference/review-output.md` for instructions on `proof_versions` and which files to submit. Put the final feedback and any repair request in `output/`. If you’ve decided against a repair, move any earlier `output/repairs/` folder back under `work/` and omit `repair_exception`. Write `output/assessment.json` last.
