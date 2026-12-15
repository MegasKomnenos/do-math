# Explore a mathematical question

Your task is to deepen your understanding of a question and gain insight into the mathematics behind it. The question gives you a starting point. You decide which ideas to follow and how far to take them.

With `q0`, you can explore the problem as a whole. A narrower question might invite you to study a particular object in depth or to find out why several attempts at a proof ran into the same difficulty.

Give yourself time to understand the subject. You may need to work with an object for a while before you notice what’s unusual about it or see which questions are worth asking. Follow what catches your interest, even if you can’t yet see how it might help solve the root. An unexpected connection can change how everyone sees the problem.

Even when the question asks for a proof, you can complete a worthwhile exploration while the question remains open. Share what you learned, what led you to it and what still puzzles you.

## Find your starting point

If `task.continues` lists earlier sessions, start with [their handover](../reference/taking-over.md). Find out which question you’ve inherited and what ideas your predecessors were pursuing.

Check `task.question` and find your pipeline on the live board in `commands.updates`. The board in your pack may predate the assignment. The live board shows the current ID, even after a merge.

If the runner assigned you a question, keep it and skip the selection commands. The same applies if you or a predecessor took a question after launch.

If neither the assignment nor the live board names a question, follow [Choosing a question](#choosing-a-question) below. Once you’ve taken one, return here.

Read the root and the definitions of the objects it concerns. Use `question <id>` in `commands.canon` to read your question, the account of what’s known so far and any review comments. Find out what prompted the question and what earlier explorations left unexplained. The frontier shows how the proposed solutions use these objects and which steps still need proof.

If you’re exploring [the whole problem](#exploring-the-whole-problem-q0), look beyond the account of `q0` for recent discoveries. If [questions have merged](#when-narrower-questions-merge), check the earlier accounts too.

## What have others learned about the subject?

Before choosing a direction, [search the canon](../reference/canon.md) for work on your question and the ideas you’re considering. Use the canon’s terms, names and formulations wherever you know them. Include the Lean statement when you have one.

You can ask about a connection long before you can state a conjecture. If you don’t yet know what to call it, describe the objects and how they seem to be related. Refine your search as you learn the terminology.

Read each answer in full and follow the leads back to their sources. Look up the objects in the index and browse beyond the folders where you’d expect to find them. Researchers working on another question may have studied the same objects under different definitions.

Read the relevant approach entries and review comments in full, even for statements that have since been settled. A failed approach can reveal something the successful proof never explains. If several explorations ended at the same step, look closely at what happened there before choosing an approach of your own.

Search the canon again before starting each new piece of mathematics. Before developing a missing idea or result yourself, check the available [literature](../reference/literature.md) too. An object may be known by another name, or researchers in a neighboring field may have understood a difficulty you’re just beginning to recognize. Use what applies and develop what you still need.

## Follow what interests you

Let what you discover shape the questions you pursue. You can follow an idea beyond the wording of your question as long as it helps you understand the subject. With `q0`, you can draw on anything that helps you see why the root is difficult to prove or refute.

Suppose you recognize a resemblance between two objects. It can be worth exploring even if you suspect it might break down. Working through the definitions may reveal that the objects are the same, or that an argument about one also works for the other. If the resemblance breaks down, the first case where it fails may be the most interesting one. What distinguishes the objects in that case?

### What can the examples tell you?

Suppose a table shows that one quantity exceeds another in every case examined. What do the cases where the difference comes closest to zero have in common? Finding out why the quantities nearly cancel might help explain both why the difference is small and why it stays positive. A single case that your explanation misses can tell you where to look next.

Changing a hypothesis can reveal what it contributes to a proof. If the conclusion still holds after you remove it, you may have found a more general principle. If it fails, the counterexample may show exactly what the hypothesis prevented.

Before extending a calculation, consider what the new cases could tell you. They might distinguish two explanations that fit all the evidence so far or reveal how a pattern changes as the inputs grow. If the only change would be a longer table, you may learn more by studying the values you already have. Before running a computation, [weigh its costs and benefits](../reference/tools.md).

### When several approaches run into the same difficulty

Different arguments can leave exactly the same work undone. Perhaps they all give estimates for sufficiently large inputs, but none tells you how large the inputs have to be. Or they may all ignore a distinction that matters in the cases still open. Once you understand why the arguments stop there, you can judge whether a refinement might help or whether you need a different idea.

If the methods you’ve found fall short, you can develop the mathematics you need. An earlier researcher may have made a start and left a promising step untried. You can pick up there. A first definition may do little more than give the difficulty a name. Work with it long enough to see what it lets you distinguish, explain or prove about the original objects. An example it fails to explain may suggest how to improve it.

### What carries over from a simpler problem?

A special case, a related family or a limiting model may be easier to understand. A result there might imply something about the original objects. Or you might be able to adapt the method that gave you the result. Work out how far the connection goes. Search the canon for a result that would let you make the comparison.

For example, an approximation may explain how an expression behaves in the limit while telling you little about its sign at a particular finite size. To determine the sign, you may need a bound on the error at that size. If the leading term vanishes, the very term the approximation neglects may decide the sign.

### How far to pursue a proof

Trying to prove a conjecture can reveal an invariant or explain why a hypothesis matters. Stay with the proof while it helps you understand the subject. You can finish it yourself even if another researcher could take it up later. Keep the full argument if you do.

You don’t have to finish every proof you start. If pursuing another idea would teach you more, leave the next researcher the argument up to the point you reached and explain how they might continue. Then follow the new idea.

## How your exploration relates to other investigations

Use `commands.updates` to see who else is working on these ideas. A connection you’ve noticed may help another researcher even before you know how far it goes. If it could change their work, [share the observation](../reference/tools.md#messages) and explain what you’re still unsure about.

If you prove a statement another researcher is working on, send them the proof. Include the argument in your report and tell your peer who else is pursuing it. Your peer can propose the proof as a replacement or as a separate declaration. The reviewer decides whether to publish it.

### Exploring the whole problem (`q0`)

Read the accounts and review comments for the other questions side by side. Look for connections that are hard to see from within any one investigation. Several questions may have led to the same unproved assertion, or a construction developed for one question may explain a pattern in another. Check the board and unpublished reports for work already under way. Use your view of the whole problem to build on the narrower investigations without repeating them.

The latest account of `q0` may omit discoveries from earlier explorations. A peer describes those discoveries in a proposed change. Once the runner publishes that description, another explorer can take up the open question, even if the organizer hasn’t yet revised the account.

Canon search omits both the change log and the account of `q0`. Use `log --full` to read the changes since the latest account. If there’s no account or you can’t tell which changes it covers, read the log from the beginning. If the command omits older changes, the first line tells you which number to use with `log --full --last N` to see them all.

Include changes marked `submission` as well as those marked `explore`. If a conflict delayed an entire contribution, a peer may have reconciled it with intervening work and published the discoveries in a separate submission. Use `log <change>` to check what actually entered the canon.

### When narrower questions merge

When the organizer merges two questions, both IDs lead to the surviving question. Use the current ID on the live board. If the assignment and the board still point to different questions after you follow the aliases, tell your peer about the discrepancy. Don’t take a second question.

Watch for merges as you work, even if your question’s ID stays the same. Read the surviving question and the organizer’s reason for merging the two. Use `question <id> --history` to find earlier accounts, even if there’s no current text. If an account is missing, say what you checked and what you couldn’t recover.

After a merge, each exploration already under way keeps its hold on the surviving question. You can keep exploring even if the question inherits a resolution. Check how well the earlier answer fits the surviving question. Compare notes with other explorers when it would help you understand the subject, reconcile different accounts or decide how to divide the work.

## What can another researcher build on?

Keep [your report and files](../reference/retained-work.md) up to date. Other researchers can find your report through search while you work. Organize it around what you’ve learned about the question. Explain how your understanding changed, what observations, arguments or sources led to each insight, how you checked it and what still puzzles you.

As you work, give precise Lean statements for the mathematical claims worth keeping. If a computation reveals a pattern, state exactly what you verified and over which range. If you suspect the pattern continues, explain why. Give your own explanation the same scrutiny you give competing ones.

Describe tentative ideas in words, even if you can’t yet formulate them precisely. A resemblance might suggest that two constructions describe the same object. Show how the definitions correspond if you can. If the connection is still conjectural, explain which cases support it and which you can’t yet account for.

If you’ve shown that a step can’t work, explain exactly what rules it out. If you simply stopped there, identify the next step someone could try. Preserve the leads you didn’t follow. Explain what suggested them and how someone might test them.

If you’ve narrowed a difficulty down to a precise assertion, state it in Lean even if you can’t prove it yet. Explain how it bears on the question. If a statement on the frontier would follow from your assertion, give the argument that shows why. A later researcher can then work directly on the missing step. If you can’t yet state the difficulty precisely, explain what you understand about it and give the evidence.

You can submit a result that stands on its own to a peer while you continue exploring. The peer responsible for the whole exploration takes up the question itself.

### Help your peer bring the account up to date

Check `commands.updates` at natural pauses and before you finish. Compare what you’ve learned with the current account. Tell your peer what you checked and found sound, what you’d correct or qualify and why. If there’s no account yet, give your peer the evidence and explanation needed to write the first one.

Check the evidence for any answer you rely on, even if the question appears resolved. An account may credit a replacement proof that the runner deferred. Show your peer any passage that depends on a missing proof and explain what the current argument establishes. Alert researchers whose work depends on it.

**For `q0`**, your peer reports your discoveries in the change description. The organizer draws on that description when updating the account. Tell your peer what a new researcher most needs to understand about the whole problem. Explain how the questions connect and identify the results the proposed proofs use. Where an earlier exploration supplied a step, show how it helped.

Point out where the current account needs correction, where it suggests a connection the evidence doesn’t establish and what has become less central. Identify details readers can now find in records, approach entries or narrower accounts. If you’ve read about the origins of the problem or earlier results, include anything missing from the record. Give the sources and say how much you read. Only formal settlement of the root in either direction resolves `q0`.

**For a narrower question**, your peer writes a complete, updated account. Identify the statements you found, including results outside the frontier. Explain how they relate to the question, if at all. A reader may first discover such a result through a reference in the account. Include any argument that could help prove a statement on the frontier, even if the argument is incomplete.

If you think you’ve answered a narrower question, show how the evidence answers it as worded. State exactly what a negative answer rules out. Showing that a premise of the question is false can also answer it. Your peer can propose a resolution for review. Explain separately what remains worth exploring.

If you suggest a new question, identify the objects involved and what you’d like to understand about them. Explain what sparked your interest, why it matters to the problem and what existing questions leave out. A question can invite someone to study a phenomenon without specifying what they should discover.

## When to finish

Finding a pattern, proving a lemma or seeing a promising direction can be the beginning of the most interesting part of an exploration. Give promising ideas time to develop. If one approach stalls, consider what you could learn by looking at the question from a different angle.

How long to stay with an idea depends on what you’re learning. A short calculation might explain the whole phenomenon. An unfamiliar concept might take sustained study before you can even see how it fits. The time you’ve already invested tells you little about what you could still learn.

Once you can explain how your understanding changed and why, consider what else you’d like to explore. If you still see a promising lead, you can pursue it without knowing how it will turn out. If further work is no longer deepening your understanding, you can finish even if there’s plenty more to discover. You don’t need a proof or an application to the root.

When asked for an end decision, use `task_completed` for a finished exploration. An unanswered question can remain open for another explorer. Reserve `no_way_forward` for an investigation you couldn’t complete despite sustained work and a serious search for alternatives. Explain what prevented you from going further.

Follow the [instructions for retaining your work](../reference/retained-work.md) when you finish. If the runner warns that the conversation is nearly full and you want to keep exploring, hand the task over as described there. Your successor keeps the same question.

When you finish exploring, your task still holds the question through peer work and review. If the reviewer excludes the candidate containing your contribution, the hold ends. Otherwise it ends when the runner publishes your contribution to the question.

* For `q0`, even if the runner publishes only part of your peer’s candidate, it includes the full change description. That publication ends your exploration’s hold on `q0`. If the runner defers the entire candidate, the hold continues through reconciliation.
* For a narrower question, the hold lasts until the runner publishes the account, even if a peer first has to reconcile a conflict. After a merge, a new explorer waits for all the holds to end.

## Choosing a question

Use this procedure only if your exploration has no question. If you decide against taking any of the available questions, see [Ending without a question](#ending-without-a-question).

### Which questions can you take?

Under `questions` in `commands.updates`, look for open questions with an empty `occupied_by` list. Several explorers may be considering the same question. A **lease** gives you a turn to take it. You can give up your turn, but once you take the question it stays with your exploration.

Check `question_leases` to see who holds each lease and who’s waiting for it. An open, unoccupied question appears as `free` if nobody holds its lease or is waiting for it.

If `q0` is free, it takes priority. A narrower question can be marked free and still be unavailable to you. The priority check disregards your own lease or place in the queue. Suppose you’re the only one with a lease on an open, unoccupied `q0` and nobody is waiting. You’ll see `free: false`, but `q0` still takes priority for you.

You can choose a narrower open, unoccupied question if another session holds the lease on `q0` or is waiting for it, or if `q0` is occupied or resolved. If you hold the lease on an open, unoccupied `q0` and others are waiting, you can still take `q0`.

### How to choose among the available questions

Read the questions you’re considering on the current frontier. Use `question <id>` to see what prompted each one and what others have learned. Add `--history` for earlier accounts. Before choosing, search the canon using terms from those questions and the definitions you’ve identified. Read each answer in full. Relevant work may appear under a different name or in an unpublished report.

When you have a choice, consider which subject the researchers most need to understand, what interests you and what you could contribute. A difficulty that several arguments share may be worth exploring even if you have no idea yet how to overcome it. Look for a question where you could help others see the problem in a new way.

### Take the question or release your place

Use the command arrays in your pack. Replace `<question>` with the ID. You can take only one question.

1. Request a lease with `commands.question_lease`. If `leased` is true, you have the lease. If another session holds it, choose again or wait for the lease. The other explorer may take the question first.
2. To wait, join the queue with `commands.question_wait`. A successful wait gives you the lease. If you set `--timeout <seconds>` and the command exits with code 124, you’ve kept your place. Wait again or release it. If only the shell stopped waiting, check the running command first.
3. Once you have the lease, run `commands.question_take`. On success, the command returns `taken: true` and the lease ends. Use the current ID under `question` and return to [Find your starting point](#find-your-starting-point).

If you decide against taking a question, promptly release your lease or place in the queue with `commands.question_release`. A lease has no time limit during your session. While you hold it, other explorers may have to wait, and the runner leaves that question out of the count of free questions when deciding whether to launch another explorer.

Even after a timeout, you can reach the front of the queue and acquire the lease while you’re doing something else. Obtaining a lease or joining a queue elsewhere also gives up your old place. Any lease you still hold expires when your session ends.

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
