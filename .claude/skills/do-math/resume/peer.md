## Return to the contribution

Compare the candidate with the source material for your assignment. If an examiner is still reading the candidate, leave it unchanged and keep any proposed revisions under `work/` until the examination ends.

Work through the mathematics yourself. Consider what another researcher would need to understand the contribution and build on it. Use that judgment to decide which ideas deserve more attention. Make clear what the source established, what you added and how far each result goes.

* If you’re responsible for the whole investigation, check which results from earlier submissions, repairs and reconciliations reached the canon. Take up what remains.
* For a submitted part or material from the operator, work from the assigned copy.
* For a repair, address the entire request and the work directly related to it.
* For a publication conflict, reconcile the deferred work with the current canon. Your assignment can include both a repair and a reconciliation.

Update your board description if it no longer reflects what you’re developing. Keep the candidate accurate as you revise it. If this turn is interrupted, a candidate that passes the output check can go straight to review.

### Is the candidate ready for review?

Look for a completed advisory examination in this session or an earlier peer session on the same task. Check for `status: "completed"` in `work/examinations/<number>/examination.json` and read `report.md` in the same folder.

If you have a completed report, compare the version the examiner saw with the current candidate. Check the findings at their sources and judge whether subsequent changes warrant another examination.

If you’re waiting for a report, check whether `commands.examine` is still running. Once the command has ended, follow `context/reference/examinations.md` to recover the report or resume an interrupted examination. Only the session that started it can use `--resume <number>`.

If you need a new examination, commission it with `commands.examine` once the candidate is substantially complete and preparation has succeeded.

Compare the finished candidate with the current declarations, records and question accounts. If someone is revising a proof you rely on, check which argument is in place and whether your account would still be accurate if the runner deferred the revision at publication. Resolve what you can before the runner freezes the candidate and explain any remaining uncertainty. After edits, repeat the applicable description tests and prepare the candidate again.

You can finish when you’ve developed the contribution as far as your assignment calls for, addressed the examiner’s findings and left a candidate ready for independent review. If the advisory report is still outstanding, keep working here or, if the runner warns that space is running out, hand over the task.
