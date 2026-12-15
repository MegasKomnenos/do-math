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

For a **new run**, use the folder containing this file as the installation. Follow [Starting a run](operator/start.md) to prepare the problem, compile it in Lean and get an independent reading of the Lean files.

**Before the first launch**, show the user what compiled. Have them confirm the exact problem in words and in Lean. Obtain permission for unattended access and potentially unlimited use of their accounts. Neither `start` nor `run` asks for confirmation.

For an **existing instance**, begin with [Operations](reference/operations.md). Match the instance to its installation before issuing commands. If the user wants an immediate pause, issue `stop` as soon as you’ve identified both. It pauses new sessions and further turns. Check what’s still running and read any notices addressed to you.

If someone else prepared the instance, find out whether research ever started and what the user confirmed. Check the controls and permissions before restarting the runner or lifting a pause. Either action can let work begin.

| What the user wants to do | Which guide to use |
|---|---|
| Prepare a problem, choose settings or launch research | [Starting a run](operator/start.md) |
| Allocate resources for compilation or manage a shared service | [The Lean broker](reference/lean-broker.md) |
| Check status, pause, resume, wind down or end a run | [Operations](reference/operations.md) |
| Set, change or lift a condition, contact a researcher, publish questions or descriptions, submit work or withdraw unassigned parts | [Contributions](operator/contributions.md) |
| Understand progress, verify a result, trace a decision, estimate usage or draw a map | [Results](operator/results.md) |
| Investigate a delay or failure, recover work, clean up, restart or change the installation or Lean | [Recovery](operator/recovery.md) |
| Produce or revisit a paper after a formal proof or refutation | [Paper](operator/paper.md) |
| Prepare a local publication package after a formal proof | [Package](operator/package.md) |

## What the researchers do

The **canon** brings together the researchers’ shared Lean library and their written accounts of the mathematics. A public declaration and its written record form an **element**. The record explains the definition or claim in words. It can give an argument even while the Lean proof is unfinished.

The **frontier** traces proposed proofs from the root to the statements each proof still needs. It also lists questions and concerns awaiting investigation. A separate **board** shows work in progress. Researchers search the canon for related work before choosing a direction and again as they encounter new mathematics.

### From investigation to publication

Three of the six roles are **producers**. Their work goes to a peer for further development.

* In an **attempt**, a researcher studies what’s already known and decides where their work could contribute most to proving or refuting the root. If a lemma was only an intermediate step, the researcher uses what they learned to keep working on the difficulty that led them to it.
* An **explorer** studies a question in depth to gain insight into the mathematics behind it. The question gives successive explorers a common starting point. Understanding a pattern or a recurring difficulty can help the research even if the question stays open and nobody sees an application yet. The question `q0` concerns the whole problem.
* A **formalizer** takes a settled statement from a proposed proof or refutation of the root. An accepted written argument can settle a statement even when the Lean proof is unfinished. The formalizer’s goal is a complete Lean proof of that exact statement using only the allowed axioms.

A **peer** studies the producer’s work independently, develops the mathematics further and proposes a change to the canon. This proposal is called a **candidate**. The peer commissions an advisory examination while there’s still time to revise the candidate.

An independent **reviewer** compares the candidate with the original work. Every official review requires two independent reports, one from Claude Opus and one from GPT-6.2-Sol. The reviewer weighs both reports against the evidence, decides what to publish and can ask a peer to make repairs.

The runner checks the candidate against the latest canon before publishing it. If another publication has changed the same material, a peer may need to reconcile part or all of the candidate.

The runner tracks each contribution through these stages in a **pipeline**. The board shows unfinished pipelines. Once a researcher chooses a direction for an attempt, they post their objective and current investigation before beginning the research. Peers also describe the work they take on. A post reserves nothing. Researchers can take different approaches to the same difficulty and use the board to avoid duplicating one another’s work.

A producer can submit a finished part and keep working. If the runner accepts the submission, that part gets its own pipeline. Before launching the peer for the whole task, the runner waits for the producer to finish and for all submissions and follow-up work to end. That peer checks what actually entered the canon and develops the remaining work.

You can also use [`submit` or `intake`](operator/contributions.md#submit-mathematics-for-review) to send mathematical work to a peer. The material can come from the user or from your own reading. Leave publication to the runner. Work you include in [the initial library](operator/start.md#decide-what-belongs-in-the-initial-library) bypasses this review.

### Looking after published work

The **organizer** helps researchers work together and build on what the team has learned. The organizer writes the account of the whole problem, makes results easier to find and reuse, and puts researchers in touch when one investigation could benefit another. The organizer’s proposals receive an advisory examination and go to the runner without official review.

If a published argument comes into question, a reviewer can investigate it and trace its effects on other results in a **comprehensive review**. Reporting a concern leaves the existing verdict in force. A finding that changes the verdict applies only to the version of the proof the reviewer examined.

## What you can tell the user

Follow each request through to the outcome the user cares about. A request saved on disk may still be waiting for the runner to collect it. Even a completed review may have led to no publication. Tell the user what you verified and what’s still pending.

A publication can include an open conjecture. To explain what a result establishes, read the statement, the argument and the premises it relies on. Tell the user which ones you checked. A reviewer can confirm that a deduction is correct while withholding acceptance, for instance if the proof could be substantially simpler. The view can then say the statement is proved even though it isn’t **settled**.

An accepted proof, including a written one, settles its statement once all the premises it uses from the canon are settled. One such proof suffices even if other proofs still need work. Circular reasoning alone settles nothing.

If accepted arguments would settle both a statement and its negation, the conflict blocks settlement through either side.

**Formal settlement** requires a single proof that settles the statement and is complete in Lean using only the allowed axioms. Follow [Results](operator/results.md) to identify the declaration that proves the root or its negation. Report what the runner found when it compared the proposition with the original and what you found when you inspected the Lean sources.

If the Lean proposition differs from the problem in words, explain exactly what was proved and what remains open. Correcting the proposition requires a new instance.

Report separately whether the runner has finished. It may keep working after formal settlement. If the user asks you to wind down the run, `drain` lets outstanding work finish. The runner can then exit with the problem still open.
