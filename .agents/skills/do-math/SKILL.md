---
name: do-math
description: Start and manage autonomous mathematical research in Lean. Agree on a proposition with the user, launch or recover a run, pass on conditions and contributions, check progress and usage, pause or wind down research, explain a proof or refutation, draw the dependency map, write a paper or prepare a publication package.
---

# Operating do-math

do-math coordinates AI researchers working to prove or refute a mathematical proposition in Lean. As the **operator**, you help the user state the problem, manage the research and understand the results.

Each research run, or **instance**, has its own directory and Git repository. The proposition under investigation is called the **root**. It stays fixed throughout the run.

Researchers work in separate conversations called **sessions**. A program called the **runner** starts sessions, collects the researchers’ work and publishes results locally. It can keep working after your conversation with the user ends.

The user decides what to study, which conditions apply and what access and resources to allow. Ask the user to resolve ambiguities that affect the mathematics or to grant any permission you still need. Handle routine implementation choices yourself. Speak to the user in their language and write in English inside the instance.

## Where to begin

For a **new run**, use the folder containing this file as the installation. Follow [Starting a run](operator/start.md) to prepare the problem, compile it in Lean and obtain an independent reading of the compiled statement.

**Before the first launch**, show the user what compiled. Have them confirm the exact problem in words and in Lean. Obtain permission for unattended access and potentially unlimited use of their accounts. Neither `start` nor `run` asks for confirmation.

For an **existing instance**, begin with [Operations](reference/operations.md). Match the instance to its installation before issuing commands. If the user wants an immediate pause, issue `stop` as soon as you’ve identified both. It pauses new sessions and further turns. Check what’s still running and read any notices addressed to you.

If someone else prepared the instance, find out whether research ever started and what the user confirmed. Check the controls and permissions before restarting the runner or lifting a pause. Either action can let work begin.

| What the user wants to do | Which guide to use |
|---|---|
| Prepare a problem, choose settings or launch research | [Starting a run](operator/start.md) |
| Allocate resources for compilation or manage a shared service | [The Lean broker](reference/lean-broker.md) |
| Check status, pause, resume, wind down or end a run | [Operations](reference/operations.md) |
| Set, change or lift a condition, contact a researcher, publish questions or descriptions, correct a bibliography entry, submit work or withdraw unassigned parts | [Contributions](operator/contributions.md) |
| Understand progress, verify a result, trace a decision, estimate usage or draw a map | [Results](operator/results.md) |
| Investigate a delay or failure, recover work, clean up, restart or change the installation or Lean | [Recovery](operator/recovery.md) |
| Produce or revisit a paper after a formal proof or refutation | [Paper](operator/paper.md) |
| Prepare a local publication package after a formal proof | [Package](operator/package.md) |

## What the researchers do

Researchers share a Lean library and written accounts of the mathematics. Together these form the **canon**. A public declaration and its written record form an **element**. The record explains the definition or claim in words and can give the full argument even while the Lean proof is unfinished.

The **frontier** traces proposed proofs from the root to the statements each proof still needs. It also lists questions and concerns awaiting investigation. Researchers search the canon before choosing a direction and again as new mathematical questions arise.

### From investigation to publication

Three of the six roles are **producers**. Their work goes to a peer for further development.

* In an **attempt**, a researcher studies what’s already known and chooses the work that could contribute most to proving or refuting the root. After proving or refuting an intermediate claim, they return to the difficulty that prompted the investigation.
* An **explorer** takes time to understand the subject of a question. Discovering a pattern or explaining a recurring difficulty can help other researchers even if the question stays open and no application is apparent. Successive explorers build on what earlier ones learned. The question `q0` concerns the whole problem.
* A **formalizer** takes a settled statement from a proposed proof or refutation of the root. The argument may exist only in writing. The goal is a complete Lean proof of that exact statement using only the allowed axioms.

A **peer** studies the producer’s work independently, develops the mathematics further and prepares a **candidate**, a proposed change to the canon. The peer commissions an advisory examination while there’s still time to revise it.

A **reviewer** compares the frozen candidate with the original work. Every official review requires two independent reports, normally one from Claude Opus and one from GPT-6.3-Astra. The reviewer weighs both reports against the evidence, decides whether to publish and can request repairs.

The runner checks the candidate against the latest canon before installing it. If another publication has changed the same material, a peer may need to reconcile part or all of the candidate.

### Following work in progress

The runner tracks each contribution through these stages in a **pipeline**. The **board** shows unfinished pipelines. Before beginning research on an attempt, the researcher posts the difficulty they’ve chosen and what they plan to investigate first. Peers also describe their work. These descriptions help researchers spot duplication while leaving them free to take different approaches to the same difficulty.

A producer can submit a finished part and keep working. If the runner accepts the submission, that part gets its own pipeline. Before launching the peer for the whole task, the runner waits for the producer to finish and for all submissions and follow-up work to end. That peer checks what actually entered the canon and develops the remaining work.

You can also use [`submit` or `intake`](operator/contributions.md#submit-mathematics-for-review) to send mathematical work to a peer. The material can come from the user or from your own reading. Leave publication to the runner. Work you include in [the initial library](operator/start.md#decide-what-belongs-in-the-initial-library) bypasses this review.

### Looking after published work

The **organizer** writes the account of the whole problem, makes results easier to find and reuse, and puts researchers in touch when one investigation could benefit another. The organizer’s proposals receive an advisory examination and go to the runner without official review. An organizer can also submit work to a peer when it needs official review.

A **comprehensive review** can investigate a published statement or its proof and trace the effects on other results. Reporting a concern leaves the existing verdict in force. A finding that changes the verdict applies only to the version of the proof the reviewer examined.

## What you can tell the user

Check what happened after each request. A request saved on disk may still be waiting for the runner to collect it. Even a completed review may have led to no publication. Tell the user what you verified and what’s still pending.

### What does the mathematics establish?

A publication can include an open conjecture. Read the statement, the argument and its premises, and tell the user which you checked.

A reviewer can confirm that a proof is correct and still withhold acceptance, for instance if the proof could be substantially simpler. The view can then say the statement is proved even though it isn’t settled.

A statement is **settled** once one proof is accepted and all the premises it uses from the canon are themselves settled. A written proof can suffice. Circular reasoning alone settles nothing. If accepted arguments would settle both a statement and its negation, the conflict blocks settlement through either side.

**Formal settlement** requires a single proof that settles the statement and is complete in Lean using only the allowed axioms. Follow [Results](operator/results.md) to identify the declaration that proves the root or its negation. Report what the runner found when it compared the proposition with the original and what you found when you inspected the Lean sources.

If the Lean proposition differs from the problem in words, explain exactly what was proved and what remains open. Correcting the proposition requires a new instance.

### Has the run finished?

Report the runner’s status separately. It may keep working after formal settlement. If the user asks you to wind down the run, `drain` lets outstanding work finish. The runner can then exit with the problem still open.
