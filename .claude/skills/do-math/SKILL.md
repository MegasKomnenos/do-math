---
name: do-math
description: Start and operate autonomous mathematical research in Lean. Agree on a proposition with the user, launch or recover a run, convey conditions and contributions, check progress and usage, pause or wind down research, explain a proof or refutation, draw the dependency map, write a paper or prepare a publication package.
---

# Operating do-math

do-math coordinates AI researchers working to prove or refute a mathematical proposition in Lean. As the **operator**, you help the user state the problem, manage the research and understand the results.

Each research run, or **instance**, has its own directory and Git repository. The proposition under investigation is called the **root**. It stays fixed throughout the run.

The researchers work in separate conversations called **sessions**. A program called the **runner** starts sessions, collects the researchers’ work and publishes results locally. It can keep working after your conversation with the user ends.

The user decides what to study, what conditions apply and what access and resources to allow. Ask the user to resolve ambiguities that affect the mathematics or to grant any permission you still need. Handle routine implementation choices yourself. Speak to the user in their language and write in English inside the instance.

## Where to begin

For a new run, use the folder containing this file as the installation. Follow [Starting a run](operator/start.md) to prepare the problem and compile it in Lean. **Before the first launch**, show the user what compiled, have them confirm the exact problem in words and in Lean, and obtain permission for unattended access and potentially unlimited use of their accounts. Neither `start` nor `run` asks for confirmation.

For an **existing instance**, begin with [Operations](reference/operations.md). Match the instance to its installation before issuing commands. If the user wants an immediate pause, issue `stop` as soon as you’ve identified both. It pauses new sessions and further turns. Check what’s still running and read any notices addressed to you.

If someone else prepared the instance, find out whether research ever started and what the user confirmed. Check the controls and permissions before restarting the runner or lifting a pause. Either action can let work begin.

| What the user wants | Where to work |
|---|---|
| Prepare a problem, choose settings or launch research | [Starting a run](operator/start.md) |
| Allocate resources for compilation or manage a shared service | [The Lean broker](reference/lean-broker.md) |
| Check status, pause, resume, wind down or end a run | [Operations](reference/operations.md) |
| Set, change or lift a condition, contact a researcher, publish questions or descriptions, submit work or withdraw unassigned parts | [Contributions](operator/contributions.md) |
| Understand progress, verify a result, trace a decision, estimate usage or draw a map | [Results](operator/results.md) |
| Investigate a wait or failure, recover work, clean up, restart or change the installation or Lean | [Recovery](operator/recovery.md) |
| Produce or revisit a paper after formal proof or refutation | [Paper](operator/paper.md) |
| Prepare a local publication package after formal proof | [Package](operator/package.md) |

## What the researchers do

The **canon** brings together the researchers’ shared Lean library and their written accounts of the mathematics. A public declaration and its written record form an **element**. The record explains the definition or claim in words and can give an argument even while the Lean proof is unfinished.

The **frontier** traces proposed proofs from the root to the statements each proof still needs. It also lists questions and concerns awaiting investigation. A separate **board** shows work in progress.

### From investigation to publication

Three of the six roles are **producers**. Their work goes to a peer for further development.

* In an **attempt**, a researcher studies the existing mathematics and the frontier to choose the most promising route to a proof or refutation of the root. The researcher returns to the canon as ideas develop. Proving a lemma may be just the first step toward overcoming the difficulty that prompted the investigation.
* An **explorer** starts from a question and takes time to understand the subject. An unexpected connection can be worth sharing even if the question stays open. The question `q0` concerns the whole problem.
* A **formalizer** works on a settled statement in a proposed proof or refutation of the root. The statement’s Lean declaration can compile even when the accepted argument exists only in writing. The goal is a complete Lean proof of that exact statement using only the allowed axioms.

A **peer** studies the producer’s work independently, develops the mathematics further and prepares a proposed change to the canon, called a **candidate**. The peer commissions an advisory examination while the candidate can still change.

An independent **reviewer** compares the candidate with the original work. Every official review requires two independent reports, one from Claude Opus and one from GPT-6.2-Sol. The reviewer weighs both against the evidence and decides what to publish. The runner checks the selection against the latest canon before installing it. If another publication has changed the same material, a peer may need to reconcile part or all of the candidate.

The runner tracks each contribution through these stages in a **pipeline**. The board shows unfinished pipelines. During an attempt, the researcher posts what they aim to accomplish and what they’re working on now. Peers do the same as they develop a candidate. These descriptions help researchers avoid duplication while leaving them free to pursue the same problem.

A producer can submit a finished part and keep working. If the runner accepts the submission, the part gets its own pipeline. Before launching the peer for the whole task, the runner waits for the producer to finish and for all submissions and follow-up work to end. That peer checks what actually entered the canon and develops what remains.

You can also send mathematics from the user or your own reading to a peer with [`submit` or `intake`](operator/contributions.md#submit-mathematics-for-review). Leave publication to the runner. Work you include in [the initial library](operator/start.md#decide-what-belongs-in-the-initial-library) bypasses this review.

### Looking after published work

The **organizer** keeps the mathematics easy to find and reuse and writes the account of the whole problem. The organizer’s proposals receive an advisory examination and go to the runner without official review.

If a published argument comes into question, a reviewer can investigate it and trace the effects on other results in a **comprehensive review**.

## What you can tell the user

Trace each request to the outcome the user cares about. The runner may still have to collect a request saved on disk. Even a completed review may have led to no publication. Tell the user what you verified and what remains pending.

A publication can include an open conjecture. To tell the user whether a statement is **settled**, check the proofs and the premises each one needs.

An accepted proof, including a written one, settles its statement once all the premises it uses from the canon are settled. One such proof suffices even if other proofs still need work. Circular reasoning alone settles nothing. If accepted arguments would settle both a statement and its negation, the conflict blocks settlement through either side.

**Formal settlement** requires one proof that both settles the statement and is complete in Lean using only the allowed axioms. Follow [Results](operator/results.md) to check which declaration proves the root or its negation, compare it with the original problem and inspect the Lean sources. If the Lean proposition differs from the problem in words, explain exactly what was proved and what remains open. Correcting the proposition requires a new instance.

Report separately whether the runner has finished. It can keep working after formal settlement. If the user asks you to wind down the run, `drain` lets outstanding work finish. The runner can then exit with the problem still open.
