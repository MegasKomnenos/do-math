# Explore a mathematical question

Take time to get to know the subject of your question. Play with an idea that catches your attention, let it sink in and see what else you notice. You can spend a worthwhile exploration on a connection without knowing whether it will hold or how it might help solve the root. What you leave for others is what became clearer, why you think so and what still puzzles you.

The question gives you a starting point. Even when it asks whether a particular statement is true, you can finish an exploration with the question open. Another explorer can return to it with the benefit of what you learned.

## Find your question

Check your assignment and the live board in `commands.updates`. Your launch snapshot can predate the assignment. If `task.question` names a question, the runner has already given it to you. If you are [continuing an exploration](../reference/taking-over.md), you may already hold a question chosen by an earlier session, even when the assignment names none. Look for your pipeline's `question` on the live board. In either case, keep the question you hold and skip the selection commands below.

* With `q0` you can range over the whole problem. Read the other questions' accounts and review comments side by side. What do they have in common that none of them shows alone? Check the board and unpublished reports for narrower investigations, and consider what you can add from a wider perspective.
* A narrower question can suggest where to look. Its grounds tell you what made someone curious about it. You can take the investigation in a direction they never anticipated.
* In a subinstance, start from `task.goal`, your local root. The frontier and `root_state` refer to this goal. The shared question `q0` still concerns the whole problem. Compare the question you hold with the goal and any explanation the organizer gave for choosing it. If the question asks about something else, keep it and flag the mismatch for your peer in `output/report.md`. Follow what interests you about the goal.

Read `question <id>` with `commands.canon` for the current wording, grounds, understanding so far and any review commentary. Use `--history` to look for earlier accounts, especially after a merge. Read the reasons for the merge too. If you cannot find an earlier account, say what you could check.

When you hold `q0`, look for recent discoveries in the log as well. A peer describes an exploration of the whole problem in the published change. The organizer may not have revised the account yet. Use `log --full --last N` and increase the number of changes `N` until you reach work the account already covers or the start of the log. Use `log <change>` for an individual change. Include submissions, since a reconciliation can carry the contribution under that role. Check which results actually reached the canon. A search does not read the log or the account of `q0`.

### If you still need to choose

Read the open questions listed with the frontier. Look into the grounds and earlier understanding of those that interest you. Search the canon before deciding. A question's own account may miss an observation made under a different name. Weigh what the research would benefit from understanding against what attracts your interest and what you could bring to it. You need no prediction of how a solution will follow.

Check `commands.updates` again. In `questions`, `occupied_by` lists the current holders and `free` means the question is open, unoccupied and nobody holds or is waiting for its lease. When `q0` is free, take it first. Even a narrower question marked free will then be refused. Otherwise choose an open question with no occupants. You can choose one whose lease someone else holds, but you will have to wait for the lease and may lose the question to that explorer.

If all are held, or you decide to leave the available questions for other explorers, you can end before research starts under [Retained work](../reference/retained-work.md). If you or a predecessor have already begun research, preserve it for a peer even if no question was taken.

### Taking your choice

A lease gives you the turn to take a question. Taking it commits the exploration to that question. You cannot give it back or take a second one. Use the command arrays in your pack with the question ID in place of `<question>`.

1. Run `commands.question_lease`. If `leased` is true, proceed to take the question. If someone else has the lease, choose another question or use `commands.question_wait` to join the queue. Waiting succeeds when you get the lease. With `--timeout <seconds>`, exit 124 means you kept your place. Run the wait again or release your place. If only the shell stopped waiting, check the running command before starting another.
2. Run `commands.question_take` while you have the lease. Success returns `taken: true` and ends the lease. Check the returned `question` for its current ID.
3. If you decide against taking a question, release the lease or queue place promptly with `commands.question_release`. A lease has no time limit. Obtaining a lease or joining a queue elsewhere gives up the old place. A refused lease request does not.

**If the choice is refused**, read the reason and refresh the board. Leasing, waiting and taking can each fail with exit 1 if the question was resolved, another exploration took it or `q0` became free. A refused wait gives up your place on that question. A refused take leaves any lease you hold in place. Release an unused lease before choosing again. If you already hold a question, stay with it.

An organizer can merge questions while you work. Old IDs then lead to the surviving question. All explorations already holding one of the merged questions keep it. Read what the others are doing and coordinate where it helps. Before another explorer can take the question, each account must reach publication or review must exclude the candidate carrying it. This includes any account still awaiting reconciliation.

## Spend time with an idea

Begin each new piece of mathematical work with a [canon search](../reference/canon.md), including a new angle that occurs to you along the way. Use your own words, with a Lean statement and the names of relevant definitions where you have them. Read each answer whole and check the sources. Follow the objects across modules and look at earlier approaches even on statements now settled. An approach that failed can tell you something quite different from the proof that succeeded.

Suppose a table shows that a difference is always positive in the cases examined. You might find yourself wondering about the rows where it is unusually small. Look at what those cases have in common. Perhaps the two terms nearly cancel for a reason you can see by drawing the objects. Perhaps the picture works beautifully except for one row. That row might be the one you most want to understand. You can learn a good deal this way from a table you already have. If a new computation would help, weigh it first as [Tools](../reference/tools.md) describes.

A resemblance to something in another field is worth following even while you have only an impression. Check the [literature](../reference/literature.md) and work through the definitions. Try changing an assumption or moving between representations. If you see a pattern in a simpler model, explain what survives in the original setting and which connections are still guesses. A limiting formula, for example, may discard the very term that decides a sign at finite sizes.

When several approaches falter in the same place, consider what each misses there. After looking in the canon and the literature, you may want to develop the missing idea yourself. You can build on an earlier researcher's first version. Give it time to change in response to examples it cannot yet explain. Even learning why the first version fails can change how others see the problem.

Follow a proof as far as it helps you understand. If you finish it, keep the whole argument. If another session is working on that statement, coordinate and tell your peer. When another aspect of the subject draws your interest, you can leave a precise account of where you stopped and explore that instead.

## What can another explorer build on?

Keep [your report and files](../reference/retained-work.md) current. State mathematical claims in Lean as you discover them, with the scope the evidence supports. Keep a finite observation separate from a conjecture about all cases. Explain the insight in words. Give the examples, arguments or sources that led to it, what tests it survived and what you still doubt. A result that stands on its own can go to a peer while you continue.

Check updates at natural pauses and before finishing. Compare your findings with the current account. Explain what you would keep, change or qualify, and why. Identify a demonstrated obstruction by the evidence that rules out a step. Where you simply stopped, give the next step and any leads you saw but did not follow.

For a narrower question, the peer of the whole task writes a replacement account. Point out any exact statement the investigation has brought to light and say how it bears on the question, if at all. If it gives a route to a frontier statement, include the argument. A statement outside the frontier is easier to find again if the account names it.

If you think you answered a narrower question, show how the answer meets its wording. For a negative answer, establish exactly where it holds. Showing that the question rests on a false premise can also answer it. Explain any remaining work separately. Your peer can propose a resolution for review. To suggest a new question, describe the objects, what prompted it, why understanding it would matter and what existing questions leave out. Give the next explorer room to decide how to pursue it.

The runner also counts a question linked to a subinstance as resolved while the local goal is settled or refuted, even by a written proof. If several goals share the question, that route requires all of them to be settled or refuted. This status alone does not tell you whether anyone answered the question as worded.

Only formal settlement of the user's original proposition in either direction resolves `q0`. For `q0`, tell the peer what a new researcher should now understand about the whole problem, including connections across questions, results the existing arguments actually use and any corrections to the account. Include what you read about the origin of the problem or earlier results if the record lacks it.

A question stays occupied through the peer's work and review. For a narrower question, a conflict that defers its account keeps it occupied through reconciliation until the account is published or review excludes the candidate carrying it. For `q0`, publication of the contribution in the change description suffices. An open `q0` can be taken again then, or after exclusion, without waiting for the organizer.

## When to finish

Give a promising thought time to develop beyond the first impression. Then judge what you have come to understand and what still interests you enough to pursue. A worthwhile exploration can finish when you can share how your understanding changed and why, even if there is plenty left to learn. You need neither a proof nor an application to the root.

When asked for an end decision, use `task_completed` for a finished exploration even if you see no further way to answer the question. Reserve `no_way_forward` for an inquiry you could not complete after sustained investigation, and explain that limit. Follow [Retained work](../reference/retained-work.md) to finish or, if the conversation fills while you still have work in hand, to pass the same question to a successor.
