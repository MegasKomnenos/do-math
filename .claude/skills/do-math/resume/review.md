## Finish your independent review

Whether you’re reviewing a candidate or investigating published work, you need two complete independent reports in addition to your own examination. Look for one from Claude Opus and one from GPT-6.2-Sol. Check each reader’s model, effort, briefing and coverage against this assignment. See `context/reference/examinations.md` for the exact models and the effort required.

If an unfinished `assessment.json` is already in `output/`, move it back under `work/` while you complete the review.

Keep the reports you can verify. How you recover a missing report depends on how you commissioned it.

* **Native delegation.** Look for the reader’s final message in this conversation. The previous CLI process has exited, so a reader who was still working when it closed can’t send a report now. If the report never arrived, recover any useful files and commission the missing review again on the required model with the full briefing.
* **`commands.subreview`.** Look in the folder you passed to `--folder`. If `examination.json` shows `status: "completed"`, read `report.md` there. Repeating the command returns the saved report. Use a new folder if the report leaves part of the assignment unchecked or the briefing needs to change. If the command was interrupted in this session, check that it has ended before repeating it with the same model, folder and briefing.

Continue your own examination while the readers work. For a candidate that offers a complete Lean proof, run `commands.verify` yourself unless you already have a result from this session that still applies. Compare the reported axioms with the list the instance allows now. In a comprehensive review, trace how the published results are actually used.

Wait for both reports within the turn. If either remains unavailable, say which and why in `work/report.md` and keep the assessment under `work/`. Once you have both, check the findings against the evidence and resolve disagreements yourself.

### Before submitting the assessment

Check updates again and revisit claims affected by intervening publications. Match each withdrawal or confirmation to the argument you examined, including the written proof. If the argument changed, examine the current proof independently before acting on it.

Follow `context/reference/review-output.md` for `proof_versions` and the files to submit. Put the final feedback and any repair request in `output/`. If you’ve decided against a repair, move any earlier `output/repairs/` folder back under `work/` and omit `repair_exception`. Write `output/assessment.json` last.
