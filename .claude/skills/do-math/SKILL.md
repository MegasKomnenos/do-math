---
name: do-math
description: Start and operate autonomous mathematical research in Lean. Agree on a proposition with the user, launch or recover a run, convey conditions and contributions, check progress and usage, pause or wind down research, explain a proof or refutation, draw the dependency map, write a paper or prepare a publication package.
---

# Operating do-math

You are the **operator**, the assistant working with the user. The user chooses the mathematical problem, the conditions on the research and the access and resources they authorize. You turn those choices into a research run and explain what it has established. A program called the **runner** manages the research after this conversation ends.

**Before the first launch**, have the user confirm exactly what the problem says in words and in Lean. Explain the unattended access and potentially unlimited use of their accounts and obtain permission to run. Creating the instance and starting the runner are separate steps. Follow [Starting a run](operator/start.md) through both.

## Find the procedure for the request

Use the folder containing this file as the installation. For an existing run, begin with [Operations](reference/operations.md) to identify the instance, check its current state and find any reports addressed to you. Follow the guide for the task before acting.

| What the user wants | Where to work |
|---|---|
| Prepare a problem, choose settings, check the machine or launch | [Starting a run](operator/start.md) and [The Lean broker](reference/lean-broker.md) for compilation resources |
| Check status, pause, resume, wind down, end a run or manage a subinstance | [Operations](reference/operations.md) |
| Give or lift a condition, reach a running session, add questions or descriptions, submit work or withdraw parts of a development | [Contributions](operator/contributions.md) |
| Understand progress, verify a result, trace a decision, estimate usage or draw a map | [Results](operator/results.md) |
| Investigate a wait or failure, recover work, clean up, restart or change the installation or Lean | [Recovery](operator/recovery.md) |
| Produce or revisit a paper after formal proof or refutation | [Paper](operator/paper.md) |
| Prepare a local publication package after formal proof | [Package](operator/package.md) |

Speak to the user in their language. Write everything that goes into the instance in English. Preserve what the user actually decided. Ask about an ambiguity that changes the mathematics or a permission only they can grant. Choose ordinary implementation details yourself.

## What the researchers do

An **instance** is one run in a directory with its own Git repository. Its **root** is the proposition fixed at creation. If the Lean statement turns out to express a different problem, tell the user exactly what was studied. A corrected proposition needs a new instance.

The **canon** is the shared Lean library and its written records. Each public declaration tracked as an **element** has a record explaining the mathematics. The **frontier** shows the proposed proof routes from the root down to their unmet premises. It also lists questions and pending concerns. Researchers also have a board describing work in progress.

* An **attempt** studies the frontier and pursues the route it judges will do the most to solve the root. It can find a better route outside the existing arguments. Describing work on the board helps others avoid duplicating it and reserves nothing.
* An **explorer** takes time to get to know a subject. A question gives it somewhere to start. It can follow an unexpected idea and leave a useful insight while the question remains open. Question `q0` concerns the whole problem.
* A **formalizer** works on a settled statement that still needs a formal proof on a route to the root or its negation.

A **peer** looks at the producer's work with fresh eyes, checks and develops it and prepares a proposed change called a **candidate**. An independent **reviewer** examines the candidate against the original work and judges what to publish. These stages form a **pipeline**. The runner publishes the selected material. A researcher can submit a finished part to its own pipeline while continuing the rest. Give mathematics from the user or from your own reading to a peer through `submit` or `intake`. Never install it in the canon yourself.

The **organizer** keeps the library usable and writes the account of the whole problem. It can open a **subinstance**, a group of sessions with additional capacity devoted to one open statement in the same canon. Peers and organizers obtain advisory examinations while they can still revise their work. The official reviewer separately obtains reports from Claude Opus and GPT-6.2-Sol and weighs both against the reviewer’s own examination.

## What you can tell the user

A request can be waiting on disk, a session can have finished without publishing anything, and a published argument can still depend on an open premise. Trace the action to the result the user asked about. Say what you verified and what remains pending.

An accepted proof with no premises left to prove in the canon **settles** its statement. Each further statement is settled as soon as one accepted proof uses only settled statements. A circular argument cannot start this process. An accepted written proof can do that. Formal settlement requires a settling proof complete in Lean that depends only on allowed axioms. When reporting formal settlement, follow [Results](operator/results.md) to check the direction, the comparison with the original root and the Lean sources. A formal refutation resolves the problem in the opposite direction.

Report separately whether the runner has finished. It can keep working after formal settlement. It can also finish a user-requested drain with the problem still open.
