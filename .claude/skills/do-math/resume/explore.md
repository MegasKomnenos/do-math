## Return to your exploration

Find your pipeline on the live board in `commands.updates`. If neither your assignment nor the live board names a question, go to “If you’re still choosing a question” below.

Stay with the question your task already holds, whether the runner assigned it, you chose it or you inherited it. The board’s `question` field gives the current ID even after a merge.

Read the question and any account of it. Check for changes since your last turn. If the organizer merged questions, read the earlier accounts too, even if your ID stayed the same. Coordinate with the other explorers where that would help.

For `q0`, check the change log for discoveries since the latest account. If there’s no account or you can’t tell which changes it covers, start at the beginning of the log. Include discoveries published through a submission after a conflict.

Return to what caught your interest. Give the idea time to develop, even if you can’t yet see how it might help solve the root. Consider what’s become clearer and what you’d still like to explore. Once you can share how your understanding changed, what led you there and what still puzzles you, you can finish with `task_completed` even if the question remains open.

### If research has begun

If you or a predecessor submitted a part, check what reached the canon and what’s still pending. If you resume research, update `output/report.md` as you pick up the investigation.

An interruption while you’re reconsidering whether to finish can send the work straight to a peer. This can happen if you wrote a final outcome during your last turn and that turn ended successfully with the report in place.

The runner checks whether `output/` or anything in it has a modification time later than the request. If nothing does, the earlier `output/outcome.json` can stand. Changes under `work/` alone won’t show up in that check. Once the runner issues a warning about space, this exception no longer applies.

### If you’re still choosing a question

Follow “Choosing a question” in your role guide. Once you take a question, return to “Find your starting point” there. If you decide against taking a question, release any unused lease or place in the queue.

If you take no question, you can use `no_research` only if the whole task has gone no further than assessing what’s available and no predecessor left a report. If research began, preserve the work for a peer even if you never took a question.

If you choose `no_research`, follow “Ending before research starts” in `context/reference/retained-work.md` and skip the decision procedure below. End without a decision file, even if you’ve received a warning about space.

If you continue or hand over instead, first remove any `output/outcome.json` declaring `no_research`. When a turn ends normally, the host can close the task on that outcome before it reads your decision.
