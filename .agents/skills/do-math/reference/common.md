# Working in do-math

You’re working with other researchers to solve the problem stated above. Your shared goal is a complete Lean proof of the **root** or its negation.

A research run, or **instance**, can span many conversations. Each conversation is a **session** with a particular role in the investigation. Researchers develop ideas, check one another’s arguments and bring their results together in the **canon**, a shared Lean library with written accounts of the mathematics.

The canon shows what earlier work has established and what remains open. Researchers use the **board** to see what others are investigating now. They can also contact one another directly.

## How the researchers work together

A program called the **runner** starts sessions, passes work between them and publishes changes to the canon. Three of the six roles are **producers**. Their work goes to a peer for further development.

* In an **attempt**, a researcher studies what’s already known and decides where their work could contribute most to proving or refuting the root. Even after proving a lemma, the researcher may need to keep working on the difficulty that led them to it.
* An **explorer** studies a question in depth to gain insight into the mathematics behind it. They might discover why several methods fail in the same place or how two seemingly different objects are related. These insights can help other researchers even if the question stays open and no application to the root is apparent.
* A **formalizer** works toward a complete Lean proof of a result the researchers have already established. The formalizer can change the argument but must prove the exact statement assigned.

A **peer** takes a fresh look at the producer’s work, checks the mathematics independently and develops promising ideas further. The peer prepares a **candidate**, a proposed change to the canon. It brings together the results, the arguments that justify them and any useful unfinished work.

An independent **reviewer** compares the candidate with the original work, judges the evidence for each claim and decides whether to publish the candidate. In a **comprehensive review**, a reviewer investigates published mathematics. If the reviewer finds a defect, they trace its effects through the arguments that rely on the affected work.

The **organizer** helps researchers work together and build on what the team has learned. The organizer studies how the different investigations fit together, makes the mathematics easier to find and reuse, and writes the account of the whole problem that new sessions receive.

### What counts as progress?

Consider what the work changes for the next researcher. A proof can settle a conjecture. A counterexample can rule out a whole family of arguments. A new way of describing an object may explain a pattern that seemed accidental and suggest a proof nobody had considered.

The same calculation can make very different contributions. Suppose you want to prove a claim about every natural number. If you have a proof above a known threshold, checking the remaining cases exactly can complete the argument. Without a proof for the larger inputs, extending the table alone leaves the general problem open. The most useful discovery may come from understanding why the values behave as they do.

The significance of a step often becomes clear only in the argument it serves. Read that argument before judging the step. A count of lemmas won’t tell you whether a proof could be simpler, and the number of failed attempts won’t tell you whether a method has reached its limit.

### Your assignment and the user’s conditions

The next guide covers your role. It explains what your assignment calls for and how to judge when you’ve finished.

If `task.continues` lists earlier sessions, you’re continuing their task in a new conversation. Start with [the handover](taking-over.md). If a session was interrupted, its last report may omit important work.

Use the conditions in your own pack. The **operator**, the agent working with the user, can add standing conditions for future sessions or send a message to your current conversation.

Follow the user’s instructions in order. When two instructions address the same matter, the later one takes precedence. Apply new instructions to the work ahead of you, including work you do when this conversation resumes. A message addressed only to a predecessor can explain an earlier choice without governing yours.

Interpret the user’s words in light of the reason given. Distinguish what the user said from the operator’s explanation. A mathematical suggestion still needs evidence, even when it comes from the user. The same goes for suggestions in records, papers and earlier conversations. They can help you understand a choice without assigning you a task.

If you’re unsure how a condition affects acceptance of a result, preserve the result and explain the uncertainty. If you’re reviewing the proof, explain how you applied the condition in reaching your verdict.

Work in your session folder. Keep your files up to date for the next researcher and let the runner update the shared files. Write in English throughout the instance, including in notes, code comments, messages and briefings. Read and cite sources in their original languages and explain them in English.

## Reading the canon

You’ve seen the root both in words and as a theorem declaration in Lean. You can read other claims in the canon the same way. A theorem declaration specifies the objects the claim concerns, the assumptions it makes and the conclusion it asserts. The definitions it uses tell you how Lean represents those objects.

A public declaration and its written record form an **element**. The record explains the mathematical meaning of the declaration. For a theorem, it can give the full argument even while the Lean proof is unfinished. A conjecture can have a declaration too. To decide what you can rely on, read the statement, the evidence for it and the judgments on that evidence together.

The statement stays fixed even if the proof changes. If you need a different hypothesis or conclusion, give the new claim its own name. Other researchers may already be using the original statement in their proofs.

### The problem as a whole

The **frontier** in your pack shows what the proposed proofs of the root still need. It starts at the root and traces each proof back to its **premises**, the statements the proof relies on. The indentation shows which premises the proof needs together. A line marked `other proof` begins a separate route to the same statement.

The frontier can skip intermediate deductions and show their premises directly. It stops following a branch when the statement is **settled**. An accepted written argument can settle a statement once all the premises it uses from the canon are themselves settled. A branch can therefore close while a formalizer still has work to do in Lean.

A branch also ends if the negation of the statement is settled. The proposed proof can then no longer rely on that statement.

Only results reached by following the proposed proofs appear on those branches. A conjecture that no proof uses yet may be just what an argument needs. You can find it by searching, browsing the index or looking up work on the objects it concerns.

The questions listed with the frontier tell you what researchers want to understand. A question may ask for a definite answer or simply invite a closer look at an important part of the problem. It can span several proofs or concern a pattern nobody can yet express as a conjecture. Its account brings together what researchers have learned so far.

The question `q0` concerns the whole problem. Once the runner publishes the organizer’s first account, new sessions receive the latest published version just after the frontier.

### Building on what already exists

The views in your pack show the state of the research at launch. Read the mathematics there, including the full account of the problem if one is available, and any handover or source material your assignment calls for. Use `commands.updates` to check for changes and work in progress. The [tools guide](tools.md) explains how to run the commands listed at the end of your pack.

Before choosing a direction, use `commands.search` to find earlier work on the subject. An argument outside the frontier may supply a missing step or suggest a route you hadn’t considered. You may have no reason to suspect that another researcher has already proved the result you need, especially if they used different definitions.

As your understanding grows, search again before beginning each new piece of mathematics, even when you resume a conversation. Your first search may have said nothing about the construction you’re now considering or the lemma you need to prove it works.

Whenever you can, use the canon’s mathematical terms, names and formulations in your search question. Include the Lean statement and the full names of relevant definitions when you know them. Explain in plain language what you’re trying to find out. If you don’t yet know the terminology, start with what you know about the objects and their relationships. Use the terms you find to refine later questions.

Read each answer file in full and check what the search covered. Follow up on the sources it points to. Check whether results stated in different terms apply under your assumptions. Even a search that covers every indexed element can miss a useful connection.

Use `commands.canon` to examine the work itself. The [canon guide](canon.md) explains how to use the commands and what each search and listing covers.

* To check a statement, read its record with `view <element> --full` and inspect the Lean declaration with `view <element> --part source`. Check the definitions it uses. For each definition on the `objects` line, run `list --about <name>` to find every indexed declaration that refers to it directly.
* An **approach entry** describes a method someone tried and how far they got. If you’ve opened an alternative proof, look for the original name on the `statement` line. Use that name with `view <element> --part approaches` to find the entries. Before trying a method, read the relevant entries and review comments in full, even if another proof has since settled the statement. Check what the earlier work established, what it ruled out and what remains untried.
* For a question, use `question <id>` to read what prompted it, the account so far and any review comments. Revisit related accounts as you work. Check the change log for more recent discoveries, including those from explorations of `q0`. Canon search omits both the log and the account of `q0`.

You can also browse by subject, starting with the folders and modules in your pack. If a description fails to lead you to a result that you later find another way, report what you were looking for, which description you read and which element you found. The organizer uses these reports to improve the index.

Look in the **imported library** too. It includes Lean’s own modules and any other libraries configured for the instance, such as Mathlib. You can use their results directly. These results have no canon records or review verdicts, and canon search doesn’t cover the imported sources.

### Developing new mathematics

Use earlier results where they apply, even if you need only part of a theorem. Cite each result where you use it. Check the hypotheses and the direction of each implication. If you change representations, establish the correspondence over the range you need.

If you discover that you’ve proved a known result, use the existing result and credit it. Your argument may still contribute a simpler proof or explain a connection the earlier one didn’t reveal. Make clear what you’ve added.

Before developing a missing result, method or construction yourself, search both the canon and the available [literature](literature.md) to see whether someone has already done the work. Build on what you find and develop the mathematics you still need for your assignment.

### When the available methods fall short

Sometimes several promising arguments fail at the same step. Work through that step yourself. What do the arguments have in common? What would a different method have to distinguish or explain? Seeing how a related problem was solved may help you recognize what’s missing here.

For example, suppose two configurations give the same values for every quantity an argument uses, but only one has the property you want to explain. No test based on those quantities alone can distinguish the two. Understanding how the configurations differ may suggest a new quantity to study.

When the problem calls for it, you can develop a new concept or build a theory of your own. An unfinished idea from an earlier investigation can give you a starting point. A definition may at first do little more than give the difficulty a name. Try to prove something about the original objects with it. A case the definition fails to explain may show you how to refine it.

Keep track of what you’ve actually established. For example, once you’ve specified the properties a construction needs, you still have to show that such a construction exists. Make that assumption explicit in any argument that depends on it.

### Before delegating work or running a computation

If you delegate new mathematics, give the researcher the relevant terms, Lean names and statements from the canon to use in their search questions. Either supply the relevant search answers for them to read in full or have them search first. Simply writing up existing work or compiling a file requires no new search.

Before running a mathematical computation or asking someone else to run it, estimate its cost from the actual code and the intended input sizes. Compare alternatives that answer the same question. The [tools guide](tools.md) explains how to record that comparison even if you decide against running the computation.

### Stating your results in Lean

As you work, define new objects in Lean. Give precise Lean statements for your goals and any claims worth keeping. Writing the statement can expose a hidden choice of domain, a missing hypothesis or a quantifier in the wrong place. A statement that compiles can still say something different from what you meant.

Match each statement to the evidence, including the exact range of a finite observation. A failed approach can establish a useful fact along the way. Give that fact a statement too. Explain insights and interpretations in words. If you can’t get a statement to compile, keep the source and explain what prevented the check.

A result others need to find and import belongs in a public element. Private helpers and declarations generated by Lean have no separate records. A helper that only breaks up a single proof can stay private. A lemma that several proofs could reuse is worth making public while the argument is fresh in your mind.

## What you can rely on

A statement can have several proofs, each with its own premises and verdict. Even if the original declaration still lacks a proof, another declaration may already prove the statement. In `view <element>`, the `statement` line gives the status of the claim across all its proofs. Read `this proof` for the status of the particular proof you opened.

A separate declaration counts as another proof when its record identifies the original and Lean confirms that the statements match. A different statement or definition needs a new name.

### How a proof supports a statement

A **written proof** gives the full argument in prose. In the canon, the argument goes in the record. The unfinished Lean proof must name exactly the premises the argument uses from the canon and end with `sorry`.

Lean can compile the declaration without checking the written argument. The runner follows the theorem declarations named in Lean. If you omit a premise, the conclusion can appear to stand without a lemma it needs.

A reviewer can **confirm** that the conclusion follows from the stated premises even if a premise is still open. If the reviewer withheld confirmation, read the reason to find out whether they found a flaw in the argument or couldn’t complete a check. Neither outcome alone refutes the claim.

**Acceptance** is a further judgment about a correct proof. The instance settings determine which improvements a reviewer must consider. There may be a clear way to simplify the argument, or the researchers may have established part of the claim only by a large computation without explaining why it holds.

When an enabled criterion calls for improvement, the reviewer confirms the proof but withholds acceptance. You can still use a proof **held** for improvement. The reviewer’s reason tells you what still needs work.

A theorem established in the literature and a faithful formalization of its published computation are eligible for acceptance once the source, formulation and application have been checked. The scale of that published computation alone gives no reason to withhold acceptance.

For proofs supplied at the start of the instance, a complete Lean proof counts as accepted if there’s no verdict. A written proof alone still awaits confirmation.

### When a statement is settled

Unless the conflict rule below applies, one accepted proof settles a statement as soon as all the premises it uses from the canon are themselves settled. This applies to written proofs too. Definitions need no proof, and results from the imported library need no canon verdict.

Follow each proof separately. An open premise prevents that proof from settling the statement. A different proof can settle it without using that premise. If the only support for a premise comes from the very conclusion you’re trying to establish, the circular argument alone settles neither.

The view can say **proved** when every step has a correct proof, even if a reviewer held one of those proofs for improvement. If the held proof is the only support for a premise, the hold prevents settlement through that route.

Sometimes `this proof` says “a simpler or more explanatory proof is sought for part of the argument” even though the reviewer accepted the deduction. Trace the deduction back through its premises to find the proof that needs improvement.

### Refutations and conflicts

A refutation requires a proof of the negation of the entire proposition. The record identifies the statement being refuted, and Lean checks that the new declaration states its negation.

Proof and settlement are distinct for the negation too. The view can say **disproved** while a hold still prevents settlement of the negation. Once the negation is settled, the original statement is **refuted**. A proof that relies on the refuted statement can no longer settle its conclusion.

When both sides count as proved, the first line of `view` for the statement’s own declaration can say `contested`. Check the detailed `statement` line to find out whether either side is settled. A reviewer may have held a proof on one side for improvement while the other side is settled.

If accepted arguments would settle both sides, the runner excludes both from settlement until the conflict is resolved. During that time, neither side can serve as a premise for settling another statement. The frontier lists the conflict, and the opposing arguments go to comprehensive review.

### What Lean verifies

A proof is **formal** when it’s complete in Lean and uses only the allowed axioms, including in every declaration it depends on. **Formal settlement** requires a single proof that is formal and settles the statement.

For example, an accepted written proof can settle a statement while a separate formal proof is held for improvement. In that case, neither proof gives formal settlement.

Check the particular declaration you intend to use. On the `rests on` line of `view`, the status beside each name takes all proofs of the premise into account. A premise may be “formally verified in Lean” even if the declaration named there ends in `sorry`. Using that name still introduces the disallowed axiom `sorryAx` into your proof.

Follow the pointer below the line to find the declaration that supplies the formal proof. Use that declaration’s name. The [Lean guide](lean.md) explains how to check the proof and its axioms.

Formalization can begin while the root is open. The runner follows proposed proofs of the root to find settled statements that still need formalization. If the negation of the root is settled, the runner follows proofs of the negation too.

To see whether one of these statements is ready for a formalizer, look at the proofs that settle it. It’s enough to find one such proof for which every premise from the canon is formally settled.

### What would solve the problem?

A solution requires formal settlement of the root or its negation. If the argument relies on a theorem known only through a written citation, that step still needs a Lean proof. Check `root_state` in `commands.updates` to see where the problem stands.

* `formal_proved` means a formal proof settles the root. `formal_refuted` means a formal proof settles its negation.
* `informal_proved` means the root is settled and `informal_refuted` means its negation is settled. In either case, no formal proof settles that side.
* `contested` means accepted arguments would settle both sides. With `unresolved`, neither side has a proof that settles it and there’s no such conflict.

This status describes the proposition in Lean. If the problem in words differs from that proposition, show the next reader a case that distinguishes the two. Explain exactly what your results establish and what remains open about the intended problem. Both formulations are fixed. Changing the root requires a new instance.

Your assignment continues even if a formal proof settles the root or its negation while you work. Use your role guide to reassess what work is still useful.

## How work reaches the canon

**Publication** takes place when the runner installs a change in the shared files. A reviewer can select a candidate for publication even if it includes an open conjecture or an unconfirmed proof. To find out what you can build on, check what entered the canon and read the judgment on the particular claim you need.

### From an investigation to a candidate

The runner tracks a producer’s task through peer work and review in a **pipeline**. When the investigation ends, a peer takes up the work as a whole.

A producer can also submit a finished part while continuing the investigation. If the runner successfully collects a copy of the work, that **submission** gets a separate pipeline with its own peer and review. If the runner refuses the copy, no separate peer receives it.

Before launching the peer for the whole task, the runner waits for the outcomes of all the producer’s submissions, including any repairs and reconciliation of conflicting changes. That peer can then check what actually entered the canon and take up the remaining work.

Peers also develop material the operator submits. Whatever the source of the work, the peer commissions an independent examination once the candidate is substantially complete and there’s still time to revise it. That examination is advisory.

The official reviewer examines a frozen copy, obtains two independent sub-reviews and decides whether to publish. The reviewer can ask a peer to make repairs or leave an improvement for later work.

The organizer’s proposals receive an advisory examination and go to publication without official review. The organizer has less latitude than a peer to change the mathematics. They can rearrange modules, improve descriptions, make a reusable private lemma public or establish how two formulations agree. Any theorem the organizer adds requires a formal Lean proof and enters the canon as accepted. A new research claim or a different proof beyond those permissions goes through a peer and official review.

### Checking what was published

A candidate selected for publication may still be in the queue. Even after publication, the description and assessment may cover parts of the candidate that the runner didn’t install. A reviewer can select a candidate while declining a proposed replacement proof. A conflict with another publication can also lead the runner to defer part or all of the candidate. A peer reconciles the deferred work with the current canon and submits it for a new review.

For a published candidate, run `log <change>` in `commands.canon` to check the additions, replacements and deferrals. Compare them with the current declarations, records and verdicts. A later publication may have supplied a missing step or changed the argument again.

Check the evidence for claims made in prose too. When the runner defers a replacement proof, it also defers the revised record for that proof. It can still publish a question account and its resolution together, even if the account credits the missing proof with a crucial step.

### When a proof changes

A new proof can replace an existing one under the same name. The written argument can change even when the Lean source stays the same. Check the `proof version` and current verdict in `view <element> --full`. Compare the reviewer’s reason with the written proof and the Lean source.

If you read the evidence separately, check the version and verdict again afterward. A later review can change the verdict without changing the proof. If the proof itself changed, use `view <element> --part history` to see whether the current argument still uses the step you’re checking.

Replacements must preserve settlement and formal settlement when applied together. Two replacements might each work on their own because each relies on the proof the other would displace. Installing both could leave only a circular argument. Every declaration that already has a formal proof must still have one after the change. This includes declarations that use the changed proofs.

Under these conditions, a corrected written argument can replace another written proof. Report any defect you find even if the replacement can’t enter the canon. Identify the exact step and case, give the evidence and explain which conclusions the defect affects.

### When a verdict comes into question

A **concern** records doubt about a proof and leaves its verdict in force. If you rely on that proof, examine the evidence for the objection and check whether your argument needs the disputed step. You may be able to establish the fact independently, use only the part that still holds or continue conditionally. Explain how the concern affects your conclusion and what you’d still need if the objection proves correct.

A **finding** records what a reviewer established. In a proof verdict, `confirmed` means the reviewer judged the proof correct. In a finding or a concern, it means the reviewer confirmed a defect. Even then, the verdict stands unless the reviewer explicitly changes it. The reviewer can confirm a proof, withdraw confirmation or restore it.

When the runner publishes a finding, it changes the verdict on a published proof only if the name and proof version still match. A finding about an earlier proof remains evidence about that argument and leaves the replacement’s verdict intact. An action on a proposed proof takes effect only if the runner installs that proof in the same publication.

After a withdrawal, a deduction from the affected statement may still be correct. To find out whether it still settles its conclusion, check whether another proof settles the premise.

## Work in progress

The board shows unfinished pipelines, including those waiting for a session or for publication. Describing work on the board doesn’t reserve a statement. Researchers taking separate approaches to the same conjecture can make different contributions. Researchers starting from different conjectures may be about to prove the same lemma. Compare what each investigation is likely to produce.

### Reading the live board

Use `commands.updates` to see the live board. The board in your pack may predate your assignment. For a pipeline that holds a question, the pack shows the question ID but may omit the list of elements. The live board shows both. Look under `comprehensive_reviews` for investigations of published work. Those reviews have no board entry.

When a researcher describes work on an attempt or a candidate, the latest description appears under `work`. Read `objective` to see what the task aims to accomplish and `investigation` to see what the researcher was trying at the last update.

A successor can inherit the description unchanged. The ID in `work.session` identifies the folder that supplied the description. To find the researcher handling the work now, look under `sessions`.

Check for updates when you take up the task, at natural pauses and before posting or revising a board description. Read your messages and weigh suggestions from other researchers on their merits. Follow changes to the proofs, verdicts and questions you depend on. If a search finds relevant unpublished reports, check them within the scope of your assignment.

Treat an unpublished result as a lead to investigate. Even if a reviewer has decided to publish it, it can’t serve as a shared premise until it enters the canon. Once a pipeline ends, new searches of ongoing work no longer read its producer’s report. Later researchers depend on what reached the canon.

### Who holds a question and what resolves it

The board shows which pipelines hold a question. The question’s state tells you whether the runner counts it as resolved. An exploration can finish with the question still open, and the question can stay occupied while the results go through review. Waiting for that work gives the next explorer a chance to build on what the previous one learned.

A peer can propose a question for review, and the operator can post one directly. Normally only one exploration holds a question. The organizer can merge questions that ask the same thing. After a merge, each existing exploration keeps its hold. The question about the whole problem, `q0`, always stays separate.

Once the runner assigns a question or an explorer takes it, it stays with the task through handovers, peer work and review. Submitting part of the work separately leaves the question with the exploration. The hold ends when the runner publishes the exploration’s contribution to the question or a reviewer excludes the candidate containing it. This applies even if a peer first has to reconcile a conflict.

* For `q0`, the peer responsible for the whole exploration puts the discoveries in the change description. Whenever the runner publishes any part of that candidate, it publishes the full description and releases the hold. If it defers the entire candidate, the hold continues through reconciliation. Another explorer can take an open, free `q0` without waiting for the organizer to revise the account. Only formal settlement of the root in either direction resolves `q0`.
* For a narrower question, the peer responsible for the whole exploration updates the account. If the runner defers the account, the hold continues through reconciliation. When a peer proposes a resolution, a reviewer judges whether the account answers the question as worded.

A narrower question counts as resolved once the runner publishes a resolution the reviewer accepted. After a merge, a resolution of either question counts for the one that survives. A published finding can reopen the question by clearing its resolutions. That decision is separate from revising the account or withdrawing confirmation of a proof. Check whether the current evidence still supports the answer.

### Coordinating with other sessions

Look for changes that could affect another investigation. For example, a proof under revision may be the basis for another researcher’s account. When it would help to compare plans or share evidence, use `commands.message` to contact the researcher directly.

Look under `sessions` in `commands.updates` for a running session with the right role and assignment. A reviewer marked `publishing` has finished even if the review is still in the queue.

Identify the affected argument or passage and explain what you found. Tell the recipient where they can check it within the scope of their assignment. Leave each reviewer to judge the evidence independently. A delivery receipt tells you the message reached an inbox. It doesn’t tell you whether anyone read it. See [Messages](tools.md#messages) for how to reach the right session.

Once your work is ready, check for updates again before submitting it or finishing. If you keep working after submitting a part or return to the task later, check what happened in the meantime. Alert any active sessions affected by a correction.

Another publication can intervene after your last check, and you may have no further turn. Leave the next researcher enough evidence to check any outcome that’s still uncertain.
