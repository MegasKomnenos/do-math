# Explore a mathematical question

Your task is to understand the mathematics behind a question. The question gives you a starting point. You decide which ideas to follow and how far to take them. With `q0`, you can explore the problem as a whole. A narrower question might invite you to study one object in depth or find out why several attempts at a proof ran into the same difficulty.

Give yourself time to get to know the subject. You may have to work with an object for a while before you notice what’s unusual about it or see which questions are worth asking. Follow what catches your interest, even if you can’t yet see how it might help solve the root.

Share what you learned, what led you to it and what still puzzles you. Even when the question asks for a proof, you can complete a worthwhile exploration while the question remains open.

## Find your starting point

If `task.continues` lists earlier sessions, start with [their handover](../reference/taking-over.md). Find out which question you’ve inherited and what ideas your predecessors were pursuing.

Check `task.question` and find your pipeline on the live board in `commands.updates`. The board in your pack may predate the assignment. The live board shows the current ID, even after a merge.

If the runner assigned you a question, keep it. The same applies to a question you or a predecessor took after launch. If neither your assignment nor the live board names a question, follow [Choosing a question](#choosing-a-question), then return here.

Read the root and the definitions of the objects it concerns. The frontier shows how the proposed solutions use these objects and which steps still need proof. Use `question <id>` in `commands.canon` to read your question, the account so far and any review comments. Find out what prompted the question and what earlier explorations left unexplained.

If you’re exploring [the whole problem](#exploring-the-whole-problem-q0), look beyond the account of `q0` for recent discoveries. If [questions have merged](#when-narrower-questions-merge), check the earlier accounts too.

## What have others learned about the subject?

Before choosing a direction, [search the canon](../reference/canon.md) for work on your question and the ideas you’re considering. Use the canon’s terms, names and formulations wherever you know them. Include the Lean statement when you have one.

You can ask about a connection long before you can state a conjecture. Describe the objects and how they seem to be related, then refine your search as you learn the terminology.

Read each answer in full and follow the leads back to their sources. Look up the objects in the index and browse beyond the folders where you’d expect to find them. Researchers working on another question may have studied the same objects under different definitions.

Read the relevant approach entries and review comments in full, even for statements that have since been settled. A failed approach can reveal something the successful proof never explains.

Search the canon again before starting each new piece of mathematics. Before developing a missing idea or result yourself, check the available [literature](../reference/literature.md) too. An object may be known by another name, or researchers in a neighboring field may have understood a difficulty you’re just beginning to recognize. Build on what you find.

## Follow what interests you

You can follow an idea beyond the wording of your question as long as it helps you understand the subject. With `q0`, that includes anything that helps you see why the root is difficult to prove or refute.

Perhaps two objects remind you of each other and you’re not quite sure why. Working through their definitions may show that they’re the same object described in different ways, or that an argument about one works for the other. If the resemblance breaks down, the first case where it fails may be the most interesting one. What distinguishes the objects in that case?

### What can the examples tell you?

Suppose a table shows that one quantity exceeds another in every case examined. In which cases does the difference come closest to zero? What do those cases have in common? An explanation of why the two quantities nearly cancel there might also tell you why the difference stays positive.

If several explanations fit the table, look for inputs where their predictions differ. Other cases might show how the pattern changes as the inputs grow. Before running any computation, [weigh its cost](../reference/tools.md) against what you could learn. If all you’d gain is a longer table, you may learn more by studying the values you have.

### What carries over from a simpler problem?

A special case, a related family or a limiting model may be easier to understand. A result about the simpler problem might imply something about the original one. Even when the result doesn’t carry over, the method might. Search the canon for results that would let you make the comparison.

Consider the difference between the two quantities in the table. Knowing that it tends to zero tells you little about its sign at a particular input. An error bound can help. If the error is smaller than the distance from your estimate to zero, the estimate and the true difference have the same sign. If the leading terms cancel, the first term you neglected may decide the sign.

### Why do different approaches stall at the same step?

Read the arguments side by side. Perhaps they all give estimates for sufficiently large inputs, but none tells you how large the inputs have to be. Or they may all ignore a distinction that matters in the cases still open.

Changing a hypothesis can reveal what it contributes to a proof. If the conclusion still holds after you remove it, you may have found a more general principle. If it fails, the counterexample may show exactly what the hypothesis prevented.

If you need a new idea, an earlier researcher may have made a start and left a promising step untried. You can pick up there. If you develop a definition of your own, try it on the cases that defeated the earlier methods. What can you now distinguish, explain or prove about the original objects? A case it fails to explain may suggest how to improve it.

### How far to pursue a proof

Trying to prove a conjecture can reveal an invariant or explain why a hypothesis matters. Stay with the proof while it helps you understand the subject, even if another researcher could take it up later. If you complete it, keep the full argument.

If pursuing a different idea would teach you more, leave the next researcher the argument up to the point you reached and explain how they might continue. Then follow the new idea.

## How your exploration relates to other investigations

Use `commands.updates` to see who else is working on these ideas. A connection you’ve noticed may help another researcher even before you know how far it goes. If it could change their work, [share the observation](../reference/tools.md#messages) and explain what you’re still unsure about.

If you prove a statement another researcher is working on, send them the proof. Include the argument in your report and tell your peer who else is pursuing it. Your peer can propose the proof as a replacement or as a separate declaration. The reviewer decides whether to publish it.

### Exploring the whole problem (`q0`)

Read the accounts and review comments for the other questions side by side. Several questions may have led to the same unproved assertion, or a construction developed for one may explain a pattern in another. Check the board and unpublished reports so you can build on narrower investigations without repeating them.

The latest account of `q0` may omit discoveries from earlier explorations. A peer describes those discoveries in a proposed change. Once the runner publishes that description, another explorer can take up the open question, even if the organizer hasn’t yet revised the account.

Canon search omits both the change log and the account of `q0`. Use `log --full` to read the changes since the latest account. If there’s no account or you can’t tell which changes it covers, read the log from the beginning. If the command omits older changes, the first line tells you which number to use with `log --full --last N` to see them all.

Include changes marked `submission` as well as those marked `explore`. If a conflict delayed an entire contribution, a peer may have reconciled it with intervening work and published the discoveries in a separate submission. Use `log <change>` to check what actually entered the canon.

### When narrower questions merge

When the organizer merges two questions, both IDs lead to the surviving question. Use the current ID on the live board. If the assignment and the board still point to different questions after you follow the aliases, tell your peer about the discrepancy. Don’t take a second question.

Watch for merges as you work, even if your question’s ID stays the same. Read the surviving question and the organizer’s reason for merging the two. Use `question <id> --history` to find earlier accounts, even if there’s no current text. If an account is missing, say what you checked and what you couldn’t recover.

After a merge, each exploration already under way keeps its hold on the surviving question. You can keep exploring even if the question inherits a resolution. Check how well the earlier answer fits the surviving question. Compare notes with other explorers when it would help you understand the subject, reconcile different accounts or decide how to divide the work.

## What can another researcher build on?

Keep [your report and files](../reference/retained-work.md) up to date. Other researchers can find your report through search while you work. Organize it around what you’ve learned about the question. Describe the observations, arguments or sources behind each insight, how you checked it and what still puzzles you.

Test your own explanation as carefully as the alternatives. If a computation reveals a pattern, state what you verified and over which range. If you expect the pattern to continue, explain why. When two constructions seem to describe the same object, show how the definitions correspond or say which cases support the conjecture and which you can’t yet explain.

As you work, give precise Lean statements for mathematical claims worth keeping. If you can isolate a missing step, state it in Lean too. Explain how it bears on the question. If a statement on the frontier would follow from that step, give the argument. If you can’t yet state the difficulty precisely, describe it in words and give the evidence.

When you’ve shown why a method can’t work, explain exactly what rules it out. When you simply stopped, identify the next step someone could try. Preserve the leads you didn’t follow, what suggested them and how someone might test them.

You can submit a result that stands on its own to a peer while you continue exploring. The peer responsible for the whole exploration takes up the question itself.

### Help your peer bring the account up to date

Check `commands.updates` at natural pauses and before you finish. Compare your discoveries with the current account. Tell your peer which parts you checked and found sound, what you’d correct or qualify and why. If there’s no account yet, give your peer the evidence and explanation a first account would need.

Check the evidence for any answer you rely on, even if the question appears resolved. An account may credit a replacement proof that the runner deferred. Show your peer any passage that depends on a missing proof and explain what the current argument establishes. Alert researchers whose work depends on it.

**For `q0`**, your peer reports your discoveries in the change description. The organizer draws on it when updating the account. Only formal settlement of the root or its negation resolves `q0`.

Tell your peer what a new researcher most needs to understand about the whole problem. Explain how the questions connect, which results the proposed proofs use and where an earlier exploration supplied a step. If you’ve read about the origins of the problem or earlier results, supply any missing information along with the sources and say how much you read.

Point out connections the evidence doesn’t support and passages that have become less central. Identify details readers can now find in records, approach entries or narrower accounts.

**For a narrower question**, your peer writes a complete, updated account. Identify the statements you found, including those outside the frontier, and explain how they bear on the question. Include arguments that could help prove a statement on the frontier, even if they’re incomplete.

If you think you’ve answered the question, show how the evidence answers it as worded. Specify what a negative answer rules out. Showing that a premise of the question is false can also answer it. Your peer can propose a resolution for review. Explain separately what remains worth exploring.

If you suggest a new question, identify the objects involved and what you’d like to understand about them. Explain what sparked your interest, why it matters to the problem and what existing questions leave out. A question can invite someone to study a phenomenon without specifying what they should discover.

## When to finish

Finding a pattern or proving a lemma can be the beginning of the most interesting part of an exploration. Give a promising idea time to develop. A short calculation might explain the whole phenomenon, while an unfamiliar concept might take sustained study before you can see how it fits.

Once you can explain how your understanding changed and why, consider what you’d still like to explore. Would it help to pursue the idea further or look at the question from a different angle? If you’re no longer learning from the investigation, you can finish even if there’s plenty left to discover. You don’t need a proof or an application to the root.

When asked for an end decision, use `task_completed` for a finished exploration even if the question remains open. Reserve `no_way_forward` for an exploration you couldn’t complete despite sustained work and a serious search for alternatives. Explain what prevented you from going further.

Follow the [instructions for retaining your work](../reference/retained-work.md) when you finish. If the runner warns that the conversation is nearly full and you want to keep exploring, hand the task over as described there. Your successor keeps the same question.

When you finish exploring, your task still holds the question through peer work and review. If the reviewer excludes the candidate containing your contribution, the hold ends. Otherwise it ends when the runner publishes your contribution to the question.

* For `q0`, even if the runner publishes only part of your peer’s candidate, it includes the full change description. That publication ends your exploration’s hold on `q0`. If the runner defers the entire candidate, the hold continues through reconciliation.
* For a narrower question, the hold lasts until the runner publishes the account, even if a peer first has to reconcile a conflict. After a merge, a new explorer waits for all the holds to end.

## Choosing a question

Use this procedure only if your exploration has no question. If you decide against taking any of the available questions, see [Ending without a question](#ending-without-a-question).

### Which questions can you take?

Under `questions` in `commands.updates`, look for open questions with an empty `occupied_by` list. Several explorers may be considering the same question. A **lease** gives you a turn to take it. You can give up your turn, but once you take the question it stays with your exploration.

Check `question_leases` to see who holds each lease and who’s waiting for it. An open, unoccupied question appears as `free` if nobody holds its lease or is waiting for it.

Check `q0` first. If it’s open and unoccupied and **no other session** holds or awaits its lease, it takes priority. You can’t take a narrower question then, even one marked `free`.

If you hold the lease on `q0` or are waiting for it, you’ll see `free: false`. Your own lease or place in the queue doesn’t affect the priority check. If you hold that lease and nobody is waiting, `q0` is still the only question you can take.

If `q0` is occupied or resolved, or another session holds or awaits its lease, you can choose a narrower open, unoccupied question. If you hold the lease on `q0` and others are waiting, you can also take `q0` yourself.

### How to choose among the available questions

Read the questions you’re considering on the current frontier. Use `question <id>` to see what prompted each one and what others have learned. Add `--history` for earlier accounts. Before choosing, search the canon using terms from those questions and the definitions you’ve identified. Read each answer in full. Relevant work may appear under a different name or in an unpublished report.

When you have a choice, weigh what the researchers most need to understand alongside your own interests and what you can contribute. A difficulty that several arguments share can be worth exploring long before you see how to overcome it.

### Take the question or release your place

Use the command arrays in your pack. Replace `<question>` with the ID. You can take only one question.

1. Request a lease with `commands.question_lease`. If `leased` is true, you have the lease. If another session holds it, choose again or wait for the lease. The other explorer may take the question first.
2. To wait, join the queue with `commands.question_wait`. A successful wait gives you the lease. If you set `--timeout <seconds>` and the command exits with code 124, you’ve kept your place. Wait again or release it. If only the shell stopped waiting, check the running command first.
3. Once you have the lease, run `commands.question_take`. On success, the command returns `taken: true` and the lease ends. Use the current ID under `question` and return to [Find your starting point](#find-your-starting-point).

If you decide against taking a question, promptly release your lease or place in the queue with `commands.question_release`. Even after a timeout, you can reach the front of the queue and acquire the lease. A lease has no time limit during your session. While you hold it, other explorers may have to wait, and the runner leaves that question out of the count of free questions when deciding whether to launch another explorer.

Obtaining a lease or joining a queue elsewhere gives up your old place. Any lease you still hold expires when your session ends.

### If you couldn’t take the question

If a command refuses your request, read the reason and refresh the board. Someone may have resolved or taken the question, or `q0` may have become free. A merge can leave several sessions with leases on the same question. Once one session takes it, the others can’t take it for as long as that exploration holds it.

What happens to your place depends on which command refused the request.

| Command | After a refusal |
|---|---|
| `commands.question_lease` | You keep your previous lease or place in the queue. |
| `commands.question_wait` | You lose your place on this question. |
| `commands.question_take` | You keep any lease you hold. Release an unused lease before choosing again. |

Both a refusal and an `error` can produce exit code 1. If you received an `error`, check the cause and your current place before trying again.

### Ending without a question

If no question is available or you decide against taking one, check whether you can [end before research starts](../reference/retained-work.md#ending-before-research-starts). If you or a predecessor already began investigating, preserve the work for a peer even if nobody took a question.

If you end with `no_research`, the runner may wait for a publication or a change in which questions are free before starting another exploration. Explorers already choosing a question can still take one that’s free.
