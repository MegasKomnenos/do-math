# Writing the account of the whole problem

Write for a researcher who knows the problem statement but is new to the investigation. By the end of the account, they should understand what the research has established about the root, how the main arguments fit together and what a solution still requires.

Once the runner publishes the first account of `q0`, every new session receives the latest published version just after the frontier. The frontier can show that several proposed proofs need the same lemma. Use the account to explain why those arguments all depend on it, what makes it hard to prove and how far the researchers have progressed toward a proof.

## Decide what deserves space

Start with the root. Given the mathematics available today, how would you explain the problem? Decide what a new researcher needs to understand, in what order and in how much detail. Then compare your plan with the previous account.

Even an accurate summary of every result can give readers the wrong impression of where the main difficulty lies. A recent result on a side question can be easier to explain than the obstacle that has held up several proofs for a long time. Readers deciding what to tackle next need to know which arguments depend on overcoming that obstacle and why.

Show the full extent of the work that remains. If an argument reduces the root to a family of cases, explain which cases it needs, how they depend on one another and what’s known across that range. A reader who sees only the first open case can’t tell whether solving it would settle all the others or just that one case.

Give the most space to what changes a reader’s understanding of the root, even if the results are old. If researchers have devoted considerable effort to a side question, consider what the results tell us together. An answer might supply a missing step in a proof of the root. Even without an answer, the investigation may have revealed a connection worth pursuing in its own right.

A researcher starting an attempt needs to weigh possible routes to a solution. A connection may interest an explorer long before its uses are clear. Distinguish the connections the research has established from those you think look promising. Give your reasons and the evidence so readers can judge for themselves.

Every new session reads the account in full, so keep it within **40,000 characters**. Use that space to explain how the results fit together. A short reference may suffice for a lemma that supplies a routine step. If a construction explains why an approach fails, readers may need to see the construction itself.

When space is tight, look for details that readers can find in individual records, approach entries or accounts of narrower questions. Keep the reasoning that explains where the difficulty lies. If an estimate is too weak, readers need to know how much it misses by and why. A list of theorem names or a general remark about the difficulty of obtaining a bound would leave them to reconstruct the crucial step.

## Bring the evidence up to date

Use `question q0` to read the current account, if there is one. Follow up on the results and approaches it names. Look for older work whose significance has become clearer as well as discoveries the account doesn’t yet cover.

### What have the explorations taught us?

Several explorations of `q0` may contribute discoveries between revisions. The peer who takes up a finished exploration puts the discoveries in the **change description**. Even if the runner publishes only part of the proposal, it includes the full description in the log and releases the hold on `q0`. Another explorer can take up an open, free `q0` without waiting for you to revise the account.

Use `log --full --last <number>` to read the change descriptions, including those for submissions. Compare the discoveries with the account itself. Even if the runner published the account after a change appeared, the organizer may have finished writing it earlier.

Go back far enough to cover everything the last account may have missed. If there’s no account or you can’t tell which changes it covers, read the log from the beginning. Read the published feedback on explorations that bear on the account. Canon search omits both the log and the account of `q0`.

For a narrower question, use `question <id>` to read the account, any review comments and the reasons for decisions on proposed resolutions. After a merge, the visible account may omit the argument behind an accepted answer. Read the reason for the merge and check `question <id> --history` for earlier versions.

If a single publication supplied several accounts for the same surviving question, even the history may omit a version. [Trace the publication](canon.md#what-actually-entered-the-canon) to the frozen candidate. Look under `entry_reviews` in the published `assessment.json` for comments on each submitted path. Compare those comments with the original accounts. Check which answer, if any, the reviewer accepted. If you can’t recover a version, explain what the surviving evidence supports and what you couldn’t verify.

### Which argument supports the answer?

Check the sources even for a question marked resolved. The runner may publish an account and its resolution while deferring the very proof the account cites as the basis for the answer. Use `log <change>` to see what entered the canon in that publication. Check whether a later change supplied the missing proof. If the earlier proof is still in place, determine what it establishes.

Explain any remaining gap where it affects the larger argument. If a peer is reconciling the deferred work and could use the correction, send them the passage and the evidence.

## Explain how the arguments fit together

Open with the state of the problem and the ideas that best explain it. Explain the aim of each main approach before working through its steps. Introduce unfamiliar objects and notation where readers first need them. Show how one step leads to the next, all the way to the conclusion or the point where the argument stops.

When an argument relies on an element, give its full name in backticks and explain what it contributes. Show which premises the argument needs together and where another proof offers an independent route.

Check the current verdict for each proof and trace the proof back to its premises. A reviewer may have accepted a deduction from a premise that’s still open. Show which conclusions depend on proving that premise. If a reviewer withdrew confirmation of one proof, check whether another proof still settles the statement.

If the root or its negation is settled, explain how the proof works. A written proof can settle the proposition even while the Lean proof is unfinished. Before describing what remains to be done in Lean, check whether another argument already settles the proposition formally. Say which parts of the mathematics still need explanation.

If accepted arguments would settle both sides, explain the conflict and why neither counts as a solution. Point readers to the evidence on each side and identify any steps still in doubt.

If the proposition in Lean differs from the problem in words, give a case that distinguishes them. Explain what the result leaves open about the intended problem.

### Show exactly where progress stopped

If researchers have tried many approaches to a statement, group them by the ideas they share. Explain how far each got and where they differ. For each group, point readers to the entries that best explain the work. Give the statement name and entry key to use with `view <statement> --approach <key>`.

If a counterexample ruled out a step, state the precise claim it refutes. If the researchers stopped before trying the next step, say what they left untried.

To explain a gap, compare what the argument establishes with what the next step requires. Suppose we want to show that a sum of $n$ terms is at most $n^2/2$, where $n$ is a positive integer. We’ve proved that each term is at most $n$. Those bounds allow all $n$ terms to equal $n$ at once. They give us an upper bound of $n^2$, twice what we need.

The sum might still satisfy the sharper bound. To see what’s missing, write the $i$th term as $n-d_i$, where $d_i$ measures how far that term falls short of $n$. The sum is $n^2-\sum_i d_i$, so the desired bound is equivalent to $\sum_i d_i\ge n^2/2$.

Knowing that some terms are smaller than $n$ tells us that some differences are positive. It tells us too little about their size or number to establish the lower bound on their sum.

### What might still work?

If several methods seem to encounter the same obstacle, show where it arises in each one. Explain what remains uncertain about the connection. Give the source and range of any observations you rely on. A table of individual values can stay with the evidence.

When suggesting a direction, explain why it looks promising, what success would mean for the investigation and which connections remain conjectural.

## Revise without losing the mathematics

Keep passages that still belong in the account and explain the mathematics well. Leaving their wording intact makes it easier to see what changed when comparing versions. When a new result changes your understanding of the problem, reconsider what the earlier work tells us. A failed argument may still reveal why the successful one needs a particular hypothesis.

If you can’t explain a passage, work through the statements, definitions, proofs and approach entries yourself before deciding what to do with it. You may find that the evidence establishes two results but leaves the connection between them unexplained. If that connection matters to the problem, state exactly what’s known on each side and what the evidence leaves open.

Before cutting useful detail, find out where a researcher could recover it. The command `question q0 --history` shows differences from earlier versions, but a new reader may have no reason to look there.

* If a record, approach entry or narrower account already gives the explanation, verify it and point readers to it where needed. Check references in the other direction too. A record that sends readers straight back to the passage you’re cutting would leave them without an explanation.
* If the passage you’re cutting is the only explanation of a feature of an element, move it to `## Explanation` in that element’s record as part of the same change. Preserve the proof and its qualifications.
* If the detail belongs in an approach entry or a narrower account, keep it here and identify the statement or question until a peer puts the explanation there.

## Prepare the account for examination

If the published account still serves its readers, omit `output/questions/q0.md`. If there’s no account yet or the account needs revision, put the **entire new account** there in Markdown, without a record header.

Preparation rejects a line containing `## Review` on its own, even inside a code block. Follow [Organizer output](organizer-output.md) for the accompanying files and preparation.

Read the account with only the background a new session has. Can the reader explain what’s known, why the remaining steps are difficult and what’s still possible? Your decision in the log can explain what moved, but the account should make sense on its own.

### Check the account against an independent reading

The [advisory examination](examinations.md) begins with an independent study of the research. On the next turn of the same conversation, the examiner reads your proposed account before opening your decision. The examiner can then compare what you emphasized with what stood out in the independent study.

If you kept the published account, the examiner considers whether it still serves readers. In either case, the examiner checks the claims against their sources. No official review follows.

Investigate each finding at its source. If the examiner places the main difficulty elsewhere, revisit the arguments that bear on that difference of judgment. Verify each corrected claim again. Even a small edit can drop a hypothesis, reverse an implication or credit the wrong element.

Check `commands.updates` after the examination and revisions. Trace any changes to the proofs and questions behind the account, including discoveries published since the task began. Revise the affected passages while you can still act.

Another publication can follow your last check. Make clear which argument supports each conclusion so a later reader can tell what to reconsider if the argument changes.

If you revised an existing account, compare the finished text with the version it replaces. Check for missing qualifications and useful material that readers can now find only in the history.

After your final edits, read the account once more from a new researcher’s perspective and count the characters. The program doesn’t enforce the limit.
