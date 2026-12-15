## Return to your exploration

Find your pipeline on the live board in `commands.updates`. If neither your assignment nor the live board names a question, go to “If you’re still choosing a question” below.

Stay with the question your task already holds, whether the runner assigned it, you chose it or you inherited it. The board’s `question` field shows the current ID even after a merge.

Read the question and any account of it. Check what’s changed since your last turn. If the organizer merged questions, read the earlier accounts too, even if your ID stayed the same. Coordinate with the other explorers where that would help.

For `q0`, read the accounts of the narrower questions together. Look for connections you might miss by following any one of them. Check the change log for discoveries since the latest account of the whole problem. If there’s no account or you can’t tell which changes it covers, start at the beginning of the log. Include discoveries published through a submission after a conflict.

Return to the idea that caught your interest. What have you learned about it, and what still puzzles you? An unexpected example may be worth following even if you can’t yet see how it might help solve the root. If several methods failed in much the same way, understanding why may suggest an entirely different approach.

Finding a pattern or proving a lemma can give you more to explore. Give a promising idea time to develop. Consider what you might learn by pursuing it further and what you might learn by looking at the question from a different angle.

Once you can explain how your understanding has changed and why, you can finish if further work is no longer deepening that understanding. Use `task_completed` for a finished exploration even if the question remains open. Give the evidence for what you learned, explain its limits and describe any leads you didn’t pursue.

### If research has begun

If you or a predecessor submitted part of the work, check what entered the canon and what’s still pending. If you resume the investigation, update `output/report.md` as you go.

Suppose you wrote a final outcome on your last turn and the turn ended successfully with your report in place. If you’re interrupted while reconsidering whether to finish, the work can go straight to a peer.

The runner checks whether the modification time of `output/` or anything in it is later than the request. If nothing has a later timestamp, the earlier `output/outcome.json` can stand. Changes made only under `work/` won’t show up in that check. Once the runner issues a warning about space, this exception no longer applies.

### If you’re still choosing a question

Follow “Choosing a question” in your role guide. When you have a choice, consider which subjects the researchers most need to understand, what interests you and what you could contribute. Once you take a question, return to “Find your starting point” in that guide. If you decide against taking one, release any unused lease or place in the queue.

If you take no question, you can use `no_research` only if you and your predecessors have done no more than assess what work is available and no predecessor left a report. If research began, preserve the work for a peer even if you never took a question.

If you choose `no_research`, follow “Ending before research starts” in `context/reference/retained-work.md` and skip the decision procedure below. End without a decision file, even if you’ve received a warning about space.

If you decide to continue or hand the task over, first remove any `output/outcome.json` declaring `no_research`. When a turn ends normally, the host can use that outcome to close the task before it reads your decision.
