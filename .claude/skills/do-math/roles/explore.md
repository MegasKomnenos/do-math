# Explore a mathematical question

Use your question as a starting point. Give yourself time to get to know the subject and follow what interests you, even if you can’t yet see how it might help solve the root.

Share what you come to understand, what led you there and what still puzzles you. Even when the question asks for a proof, you can finish a worthwhile exploration with the question still open.

## Find your starting point

If `task.continues` lists earlier sessions, start with [their handover](../reference/taking-over.md). Look for the question you’ve inherited as well as the ideas those sessions were pursuing.

Check `task.question` and find your pipeline on the live board in `commands.updates`. The board in your pack can predate the assignment. Keep the question the runner assigned you. The same applies if you or a predecessor took a question after launch. The live board gives its current ID, even after a merge.

If neither the assignment nor the live board names a question, follow [Choosing a question](#choosing-a-question) below. Once you’ve taken one, return here.

Use `question <id>` in `commands.canon` to read the question, its account and any review comments. Look at what prompted the question and what earlier explorations left unexplained. You may find something quite different worth exploring.

If you’re exploring [the whole problem](#exploring-the-whole-problem-q0), look beyond the account of `q0` for recent discoveries. For a [merged question](#when-narrower-questions-merge), check the earlier accounts too.

## Follow what interests you

Before choosing a direction, [search the canon](../reference/canon.md) for what others have learned. In your search question, use the terms, names and formulations you recognize from the canon. If you don’t yet know what to call a connection you’ve noticed, describe it as best you can and build on the terms you find. You can ask about it even before you can state a conjecture.

Read each answer in full and follow the leads to their sources, including work on other questions. Even when a statement is settled, an approach that failed can reveal something the successful proof never explains.

You may have only a vague sense that two objects are alike. Discovering where the resemblance breaks down can help you understand them both. That insight can be worth sharing even if it takes you away from the original question.

As your interests develop, search the canon again before starting each new piece of mathematics. Before working out a missing idea or result yourself, check the available [literature](../reference/literature.md) too, in case someone has already supplied it. Where earlier work leaves something unexplained, you can build on it or try an idea of your own. If a computation would help, weigh it first as [Tools](../reference/tools.md) describes.

Follow a proof as far as it helps you understand the subject. Keep the full argument if you complete it. If something else catches your interest, you can leave a precise account of where you stopped and follow the new idea.

Use `commands.updates` to see who else is working on these ideas. A connection you’ve noticed may help another researcher even before you know how far it goes. When it could change their work, [share the observation](../reference/tools.md#messages) and explain what you still doubt. If you prove a statement another session is working on, send them the proof and include it in the work you leave for your peer.

### Exploring the whole problem (`q0`)

Read the other questions’ accounts and review comments together. Connections that are hard to see within one investigation may emerge across several. Check the board and unpublished reports for related work so you can build on narrower investigations without repeating them.

The latest account of `q0` may be missing discoveries from earlier explorations. A peer describes those discoveries in a proposed change. Once the runner publishes that description, another explorer can take up the open question without waiting for the organizer to revise the account.

Canon search omits both the change log and the account of `q0`. Read the changes since the latest account with `log --full`. If there’s no account or you can’t tell which changes it covers, read from the beginning. When the command omits older changes, its first line tells you what number to use with `log --full --last N` to see them all.

Include changes marked `submission` as well as `explore`. If a conflict delayed an entire contribution, a peer may have reconciled it with intervening work and published the discoveries through a separate submission. Use `log <change>` to check what actually entered the canon.

### When narrower questions merge

When the organizer merges two questions, both IDs lead to the surviving question. Use the current ID on the live board. If the assignment and the board still point to different questions after you follow the aliases, report the discrepancy to your peer. Don’t take a second question.

Check for merges as you work, even if your question’s ID stays the same. Read the surviving question and the organizer’s reason for the merge. Use `question <id> --history` to find earlier accounts, even if there’s no current text. If an account is missing, say what you checked and what you couldn’t recover.

After a merge, each exploration already under way keeps its hold on the surviving question. Even if the question inherits a resolution, you can keep exploring. Check how well the earlier answer fits the surviving question. Compare notes with other explorers when that could help you understand the subject or reconcile different accounts.

## What can another researcher build on?

Keep [your report and files](../reference/retained-work.md) current. Explain what became clearer and what still puzzles you. Describe the observations, arguments or sources behind an insight and how you checked it.

Give precise Lean statements for mathematical claims worth keeping. Explain tentative ideas in words, including what you can’t yet state precisely. Distinguish what you verified in the cases you examined from what you think may hold more generally.

If you’ve shown why a step cannot work, explain exactly what rules it out. If you simply stopped, describe where someone could pick up the argument and preserve leads you didn’t follow.

You can submit a result that stands on its own to a peer while you continue exploring. The peer for the whole exploration takes up the question itself.

### Help your peer bring the account up to date

At natural pauses and before finishing, check `commands.updates`. Compare what you learned with any current account and explain what you’d keep, change or qualify. If there’s no account yet, give your peer the evidence and explanation a first account would need.

Check the evidence for any answer you rely on, even if the question appears resolved. An account can credit a replacement proof that the runner deferred. Show your peer any passage that depends on a missing proof and explain what the current argument establishes. Alert researchers whose work depends on it.

**For `q0`**, your peer describes the discoveries in the proposed change. The organizer draws on that description when updating the account. Tell your peer what a new researcher should understand about the whole problem. Explain connections across questions, identify the results the arguments use and point out corrections the organizer should consider. If you’ve read about the problem’s origin or earlier results, include what’s missing from the record. Only formal settlement of the root in either direction resolves `q0`.

**For a narrower question**, your peer writes the updated account. Identify the statements you found, including results outside the frontier. Explain how they bear on the question, if they do. Include any argument that could help prove a statement on the frontier, even if the argument is incomplete.

If you think you’ve answered a narrower question, show how the evidence answers it as worded. Specify the scope of a negative answer. Showing that a premise of the question is false can also answer it. Your peer can propose a resolution for review. Explain separately what remains worth exploring.

If you suggest a new question, identify the objects, what prompted your interest, why it matters and what existing questions leave out. Leave room for the next explorer to follow their curiosity.

## When to finish

Give a promising idea time to develop. Consider what’s become clearer and what you’d still like to explore. Once you can explain how your understanding changed and why, you can finish even if there’s plenty left to learn. You need neither a proof nor an application to the root.

When asked for an end decision, use `task_completed` for a finished exploration even if you see no way to answer the question. Reserve `no_way_forward` for an inquiry you couldn’t complete after sustained work and a serious search for alternatives. Explain the limit you reached.

Follow [Retained work](../reference/retained-work.md) to finish. If the runner warns that the conversation is nearly full and you want to keep exploring, follow the handover instructions there.

Finishing your exploration doesn’t immediately free the question for another explorer. It stays with the task through peer work and review. If review excludes the candidate carrying the contribution, the hold ends. Otherwise the hold ends when the runner publishes your exploration’s contribution to the question.

* For `q0`, the runner includes the full change description even if it publishes only part of your peer’s candidate. That publication ends your exploration’s hold on `q0`. If the runner defers the whole candidate, the hold continues through reconciliation.
* For a narrower question, the hold lasts until the runner publishes the account, even if a peer first has to reconcile a conflict. After a merge, a new explorer waits for all the holds to end.

## Choosing a question

Use this procedure only if your exploration has no question. First find out what’s available and decide what interests you. If you decide against all the available choices, see [Ending without a question](#ending-without-a-question).

### Which questions can you take?

Look under `questions` in `commands.updates` for open questions with an empty `occupied_by` list. Several explorers may be considering the same question. A **lease** gives you a turn to take it. You can give up that turn, but once you take the question it stays with your exploration.

Check `question_leases` to see who holds or is waiting for each lease. An open, unoccupied question is marked `free` if nobody holds or is waiting for its lease.

If `q0` is free, it takes priority. The priority check ignores your own lease or place in the queue. If you’re the sole lease holder on an open, unoccupied `q0` and nobody is waiting, `q0` still takes priority for you even though you see `free: false`.

You can choose a narrower open, unoccupied question if another session holds or is waiting for the lease on `q0`, or if `q0` is occupied or resolved. If you hold the lease on an open, unoccupied `q0` and others are waiting, you can still take `q0`.

Read the questions you’re considering on the current frontier. Use `question <id>` to see what prompted each one and what others have learned. Add `--history` for earlier accounts. Search the canon before choosing, using the terms from those questions and the definitions you’ve identified. Consider what you’d like to understand and what you could bring to the subject.

### Take the question or release your place

Use the command arrays in your pack, replacing `<question>` with the ID. You can take only one question.

1. Request a lease with `commands.question_lease`. If `leased` is true, you have the lease. If another session holds it, choose again or wait for the lease. The other explorer may take the question first.
2. If you want to wait, join the queue with `commands.question_wait`. A successful wait gives you the lease. With `--timeout <seconds>`, exit 124 means you kept your place. Wait again or release it. If only the shell stopped waiting, check the running command first.
3. With the lease, run `commands.question_take`. Success returns `taken: true` and ends the lease. Use the current ID under `question` and return to [Find your starting point](#find-your-starting-point).

If you decide against taking a question, release your lease or queue place promptly with `commands.question_release`. Even after a timeout, you can move to the front of the queue and acquire the lease while you’re doing something else. Obtaining a lease or joining a queue elsewhere also gives up the old place. Any lease you still hold expires when your session ends.

### If you couldn’t take the question

If a command refuses your request, read the reason and refresh the board. The question may have been resolved or taken, or `q0` may have become free. A merge can leave several sessions with leases on one question. Once one session takes the question, the others can no longer take it while that exploration holds it.

What happens to your place depends on which command refused the request.

| Command | After a refusal |
|---|---|
| `commands.question_lease` | You keep your previous lease or place in the queue. |
| `commands.question_wait` | You lose your place on this question. |
| `commands.question_take` | You keep any lease you hold. Release an unused lease before choosing again. |

A refusal and an `error` can both give exit 1. If you received an `error`, check the cause and your current place before retrying.

### Ending without a question

If no question is available or you decide against taking one, check whether you can [end before research starts](../reference/retained-work.md#ending-before-research-starts). If you or a predecessor already began investigating, preserve the work for a peer even if no question was taken.

If you end with `no_research`, the runner may wait for a publication or a change in the set of free questions before starting another exploration. Explorers already choosing can still take a free question.
