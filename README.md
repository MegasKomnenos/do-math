# do-math

do-math coordinates a team of AI researchers trying to prove or refute a mathematical statement you choose. They develop arguments, review one another’s work and write formal proofs that Lean 4, a proof assistant, can check.

You state the problem in words and check that the definitions and theorem in Lean express what you mean. Once you authorize a run, the researchers can work without your supervision. They share their arguments in writing so others can build on a result while the Lean proof is still in progress.

For do-math to count the problem as solved, one proof of the theorem or its negation must meet all three conditions. It must be complete in Lean, use only the allowed axioms and [settle the question](#what-counts-as-established) under the run’s review criteria.

You can [check a completed proof](#solved-problems) or [see how the researchers work together](#how-the-research-is-organized) without starting a run. If you have a problem in mind, read [what you’ll be authorizing](#running-do-math) first. The [running guide](docs/do-math/running.md) shows how to use the do-math skill in Claude Code or Codex and how to run the commands yourself.

## Solved problems

Each package includes a formal proof and a written account of the investigation. Its README identifies the theorem, the source files you can build and the checks performed on that version. A listing here makes no claim about priority, human refereeing or acceptance by a registry.

The two packages below give different proofs of the same conjecture about parking functions. Suppose $n$ cars arrive one after another at a row of $n$ parking spots. Each car has a preferred spot and takes the first free spot at or beyond it. Several cars can prefer the same spot.

A sequence of preferences, in order of arrival, is a **parking function** if every car parks. A car’s **displacement** is the distance from its preferred spot to the one it takes.

Fix the number of cars $n ≥ 1$. The largest displacement among the cars ranges from $0$ to $n-1$. For each value $k$ in that range, count the parking functions whose maximum displacement is exactly $k$. Write the counts in a row in order of increasing $k$.

Conjecture 6.5 of Celano, Elder, Hadaway, Harris, Martin, Priestley and Udell (arXiv:2507.07243) says that every such row is **unimodal**. The counts never decrease up to a peak and never increase after it.

- [Unimodality of parking functions by maximum displacement](solved/parking-unimodality/README.md). The proof rules out a decrease followed anywhere later in the row by an increase. See [`Parking.root_unimodal`](solved/parking-unimodality/lean/Parking/Unimodal.lean).
- [The staircase of parking functions](solved/parking-staircase/README.md). For $n ≥ 2$, the counts rise strictly and then fall strictly, except for a possible tie between two adjacent maxima. Take the first maximum as the peak. In the row for $n+1$, the peak stays in the same position or moves one place to the right. If it moves, the new row has no tie. [`Parking.staircase` and `Parking.unimodal_via_staircase`](solved/parking-staircase/lean/Staircase/Main.lean) give this stronger result and the original conjecture as a corollary.

## How to check a result

First compare the theorem in Lean with the problem in words. Then build the library and check which axioms the proof uses. You can try both checks with the parking function packages.

### Compare the question with the theorem

Start with the [statement in words](solved/parking-unimodality/records/Parking/root_unimodal.md) in the unimodality package. Open [the theorem](solved/parking-unimodality/lean/Parking/Unimodal.lean) and [the definitions it uses](solved/parking-unimodality/lean/Parking/Defs.lean). In Lean, `Fin n` consists of the numbers from $0$ through $n-1$. A function of type `Fin n → Fin n` assigns a preferred spot to each car. Different cars can choose the same spot.

Numbering the spots from zero shifts the preferred and actual spots by the same amount, so each displacement stays the same. Follow `Parking.positions` to see which sequences count. It tries to park the cars in order. If any car fails to park, `Parking.maxDisp` returns `none` and the sequence contributes to none of the counts.

Check which of two similar counts appears in the theorem. `Parking.b` counts parking functions whose maximum displacement is **exactly** the specified amount. `Parking.A` counts those whose maximum displacement is **at most** that amount. Raising the limit can only increase `Parking.A` or leave it unchanged. The conjecture concerns the rise and fall of `Parking.b`.

The endpoints matter too. With one car, there’s no adjacent pair to compare. On the falling side of the peak, the theorem compares positions $k$ and $k+1$ only if $k+1 ≤ n-1$. In Lean, subtraction on natural numbers stops at zero. Writing $k ≤ n-2$ would therefore admit $k=0$ when $n=1$.

### Follow the proof into the files you can build

The [written proof of unimodality](solved/parking-unimodality/records/Parking/root_unimodal_proof.md) explains how to rule out a strict decrease followed by a strict increase.

For the [staircase proof](solved/parking-staircase/lean/Staircase/Main.lean), start with the [definition of a peak](solved/parking-staircase/lean/Staircase/Peak.lean). It allows equality only between the peak and the entry immediately to its right. The corollary uses this description for $n ≥ 2$ and handles the one-car case separately.

To follow either argument visually, download the [unimodality map](solved/parking-unimodality/dependency-map/dependency_map.html) or the [staircase map](solved/parking-staircase/dependency-map/dependency_map.html) and open the HTML file locally.

In both maps, the **root** is the original proposition. The map gives the statement and its proof separate names. To find the proof, follow the purple arrow back from the root or search the map for the name in the left column below. In the library you build, the theorem in the right column includes the proof.

| Proof on the map | Theorem to check in the build |
|---|---|
| `Parking.root_unimodal_proof` | `Parking.root_unimodal` |
| `Parking.unimodal_via_staircase_proof` | `Parking.unimodal_via_staircase` |

The map groups smaller steps together and can omit declarations. For the exact argument, read the Lean files.

In the package’s `lean/` directory, follow the build instructions for [unimodality](solved/parking-unimodality/lean/README.md) or [the staircase](solved/parking-staircase/lean/README.md). Lake, Lean’s build tool, may download dependencies. After `lake build` succeeds, run `lake env lean Check.lean`. Compare the statements and axioms Lean prints with those in the build guide.

Both guides report Lean 4.36.0 and Mathlib 4.36.0. Both list the same axioms, `propext`, `Classical.choice` and `Quot.sound`. They also describe a separate check in which Lean’s kernel replayed an exported proof. In each case, the replay covered an **earlier version** of the library and relied on the compiler to produce a faithful export.

### Read the paper and the research history

The [unimodality paper](solved/parking-unimodality/paper/paper.pdf) presents the argument in ordinary mathematical language. Its [correspondence file](solved/parking-unimodality/paper/correspondence.json) links numbered statements to Lean declarations. You’ll still need to check the reasoning and citations in the paper. For example, the paper cites several results that the Lean library proves for itself.

The two packages also document what people checked. For unimodality, the [build guide](solved/parking-unimodality/lean/README.md) reports that nobody had compared the statement in `lean/` with the conjecture by hand. The [registry submission guide](solved/parking-unimodality/palomar/README.md) records a later human comparison using [`palomar/Challenge.lean`](solved/parking-unimodality/palomar/Challenge.lean). For the staircase proof, a reader compared both theorem statements and their definitions with the claims in words. Neither package reports human refereeing of the proofs.

The [research history](solved/parking-unimodality/history/timeline.md) includes approaches the final proof didn’t use. The research runs used earlier versions of do-math. The library was simplified afterward. The following sections describe how a new run works today.

## How the research is organized

Each research run, or **instance**, has its own directory and Git repository. A program called the **runner** starts conversations with AI researchers in Claude Code or Codex. Each conversation is a **session**. Several sessions can work in parallel. The runner passes work between them and publishes results in the instance’s repository.

Each session begins with the same proposition, called the **root**. Its statement stays fixed in words and in Lean throughout the run. A different proposition requires a new instance.

Researchers in a new conversation need to know what others have established and where the arguments still need work. They share a Lean library and written records of the mathematics. Together, these form the **canon**.

Each public declaration the canon tracks has a written record. The pair forms an **element**. For a theorem, the declaration specifies the objects, assumptions and conclusion. The record explains what the theorem means and can give a complete argument while the Lean proof is still unfinished. A later researcher can refer to that result by name and look up the evidence for it.

Researchers can also state a conjecture in Lean and show what would follow from it. The **frontier** traces the proposed proofs of the root back to the statements each one still needs. A separate **board** shows who’s working on what.

### Building on earlier work

The frontier shows what the proposed arguments need. A result that nobody has used in those arguments yet may supply a missing step or suggest a different proof. Researchers search the canon before choosing a direction and again before tackling each new piece of mathematics.

They use the canon’s mathematical terms, Lean names and formulations in their questions wherever possible. When they don’t yet know the terminology, they can describe the objects and how they relate, then refine the question using what they find.

A search can miss a connection. Researchers read each answer in full, follow up on the sources and check whether the hypotheses hold in the case they’re studying. They can also look up the methods others have tried, even on a statement that has since been proved. An unsuccessful argument may reveal a difficulty that the eventual proof avoids altogether.

Before developing a missing result or method, researchers check the available literature as well. They can build on an existing theorem, extend an unfinished argument or develop new mathematics where the available methods fall short.

### Finding a way forward

Three of the six roles involve investigating the mathematics and passing the work on for further development and review. Researchers in these roles are called **producers**.

In an **attempt**, a researcher sets out to prove or refute the root. After studying what’s already known, the researcher decides where their work could contribute most to that goal. They can pursue an argument on the frontier or devise a new one.

If several arguments all stall at the same step, resolving that difficulty may be the most valuable contribution a researcher could make, even if nobody yet knows how to do it. Another approach might avoid the difficulty altogether.

Proving or refuting an intermediate claim takes the researcher back to the difficulty that prompted it. They can submit the result and keep working. If the difficulty divides naturally into independent parts, solving one part completely can be enough to finish the assignment, provided the researcher has no advantage over a fresh session on the others.

An attempt can also end unresolved if sustained work on the difficulty and a serious search for alternatives leave no meaningful way forward. The report explains what the work ruled out and what remains untried.

An **explorer** studies a question in depth to understand the mathematics behind it. Suppose two methods fail on the same examples. Finding out what those examples have in common might explain why both methods fail, even if the explorer sees no way around the difficulty. That insight can change how everyone sees the problem. An exploration can be complete while the question remains open.

A **formalizer** works out a Lean proof of a result the researchers have already established. Formalizing the argument can uncover a gap, require a new lemma or suggest an entirely different proof. The formalizer can change the argument but must prove the exact statement assigned. Researchers can also supply complete Lean proofs during an attempt.

### From an investigation to a publication

A producer keeps a report and supporting files with the arguments, computations, sources and unfinished work. If the conversation fills up, a new session in the same role can continue the task from those files. Once the investigation ends, the runner passes the work on. It tracks the contribution from investigation through review and publication in a **pipeline**.

1. A **peer** works through the mathematics independently and develops the ideas further. The peer might complete an unfinished argument or recognize a useful consequence in a passing observation. The peer brings the results and useful unfinished work together in a **candidate**, a proposed change to the canon. An independent examiner challenges the proposal while the peer can still revise it. This examination is advisory.
2. A **reviewer** compares a frozen copy of the candidate with the original work. The reviewer checks the mathematics, including whether each record accurately describes the corresponding Lean declaration, and obtains two independent reports, one from Claude Opus and one from GPT-6.2-Sol. After weighing both reports against the evidence, the reviewer judges the claims and decides whether to publish the candidate. The reviewer can decline a proposed replacement proof while approving the rest.
3. For **publication**, the runner checks the selected work against the current library. It builds the library if the Lean files change or a proof is replaced, then commits the changes and judgments locally.

A publication can preserve useful work even when a proof needs improvement. If the reviewer finds a gap, they explain what’s missing. They may find a way to supply the missing argument themselves. If that argument is essential, they still have to judge the proof as submitted.

Whether to ask a peer for repairs depends on what another round of work and review could accomplish. Once a peer has made a repair, only a serious outstanding defect warrants another round.

A producer can also submit a finished part while the investigation continues. If the runner accepts the submission, that part gets its own peer and review. The runner waits for all such submissions and any follow-up work to finish before launching the peer for the whole investigation. The wait uses no session slot. That peer can then check what entered the canon and develop the remaining work.

### Coordinating concurrent work

A researcher who chooses a direction for an attempt posts the objective and current investigation on the board before beginning research. Peers also describe the contributions they take on. A post reserves nothing. Two researchers can take different approaches to the same difficulty. Conversely, two researchers pursuing different goals may be about to prove the same lemma.

Researchers check the board and recent publications at the outset, as they work and before they submit. Producers who continue after a submission follow its progress. When comparing plans or sharing evidence could prevent duplication or a mistake, researchers can contact one another directly. Reviewers remain responsible for their own judgments.

A message can arrive too late, and another publication can change the library after the last check. The runner can publish the parts of a candidate that stand on their own and send conflicting changes to a peer for reconciliation and fresh review. Reconciling a conflict alone doesn’t count as a repair.

In the meantime, a published account can credit a proof the runner deferred. [Check what entered the library](docs/do-math/running.md#read-the-research) before relying on that account.

### Keeping the library usable

The **organizer** helps researchers work together and build on what the team has learned. By studying the investigation as a whole, the organizer can spot connections between separate lines of work and put the researchers in touch.

The organizer maintains the index and writes an account of the whole problem. Once the runner publishes the first account, each new session receives the latest version. It explains where the main difficulties lie and what the researchers have learned by approaching them in different ways.

The organizer can rearrange modules, merge equivalent questions and make reusable private lemmas public. When two formulations agree, the organizer can prove that agreement and use it to transfer a formal proof from one to the other. Newly public lemmas and proofs of agreement need records and complete Lean proofs using only the allowed axioms.

An independent examiner studies the research before seeing the organizer’s proposals. The runner can publish these organizational changes without official review. A peer and reviewer handle any new research claim or change of argument outside the organizer’s authority.

### Following a question

A question can ask for a definite answer or invite a better understanding of a phenomenon. The question `q0` concerns the whole problem. A peer can propose a narrower question for review, and the operator can add one directly. The question says what to investigate. Its accompanying explanation tells researchers why the subject matters.

Explorers normally take turns on an open question. Once an explorer takes a question or receives it as an assignment, others wait until that investigation releases its hold. If the organizer merges two questions already under investigation, both explorations keep their hold.

An explorer who submits part of the work keeps the question. Even after the exploration ends, the next explorer may have to wait for publication.

The peer responsible for the whole exploration reports the findings in one of two places.

* **The whole problem (`q0`).** The peer describes the discoveries in the proposed change. When the runner publishes all or part of the candidate, it includes the full description in the change log and releases the hold on `q0`. If it defers the whole candidate, the hold continues through reconciliation. Once `q0` is open and free, another explorer can take it without waiting for the organizer to revise the account. Only [formal settlement](#formal-proofs-and-the-root-check) of the root or its negation resolves `q0`.
* **A narrower question.** The peer updates the account of what researchers understand so far. If the runner defers that account, the next explorer waits through reconciliation until the runner publishes it.

In either case, a reviewer can release the hold by excluding the candidate that carries the findings. After a merge, another exploration may still hold the question.

A narrower question counts as resolved once a reviewer judges that the account answers the question as asked and the runner publishes that decision. An account can explain more than its predecessor and still fall short of an answer.

If two questions merge, an accepted resolution of either counts for the surviving question. A later finding can reopen it. Withdrawing confirmation of a proof alone leaves the resolution in force, so check whether the evidence still supports the answer.

## What counts as established

A statement can have several proofs. Each has its own premises and verdict. Follow one argument at a time. Does the conclusion follow from its premises? Have those premises been established? How much of the argument has Lean checked?

### Reading the verdicts

A reviewer can confirm that a deduction is correct even when it depends on an unproved lemma. The reviewer then decides whether to **accept** the proof or **hold** it for improvement. Under the default settings, reviewers withhold acceptance in two cases.

* **The argument could be simpler.** The reviewer must identify where and how to simplify it. The reviewer needn’t carry out the improvement, but a general hope of finding a simpler proof is insufficient.
* **A large computation leaves part of the argument unexplained.** The researchers establish a step in their own proof solely by extensive computation without explaining why the result holds.

For a finite check, look for the range, arithmetic, code and output in the record and supporting files. They may show that a calculation is correct while leaving the mathematical result unexplained. Checking a finite range can complete an argument that already covers all the other cases. The same check on its own establishes only what happens within that range.

When an argument draws on a published theorem, check what the source establishes, how the theorem is stated, why its hypotheses hold and how the argument uses it. Even if the published proof relies on extensive computation, a reviewer can accept the theorem or a faithful Lean formalization of that computation.

A complete Lean proof supplied at initialization or added by an organizer can count as accepted without official review. To see who checked a proof, consult its [publication history](#reading-the-results-of-a-run).

An accepted proof **settles** its statement once all the premises it uses from the canon are settled, subject to the conflict rule below. One such proof suffices. An open premise blocks only the arguments that depend on it. A circle of deductions alone settles nothing.

In [the detailed view of a declaration](docs/do-math/running.md#find-a-statement-and-its-proofs), read `statement` for the status of the claim across all proofs. Read `this proof` for the particular argument you opened.

| What you see | What you can conclude |
|---|---|
| Open | No argument here establishes the statement yet. A proof may be missing, await confirmation, contain a gap or depend on an open premise. The literature may have more. |
| Proved | The argument and the proofs of the premises it relies on all count as correct. A hold for improvement at any step can still prevent settlement through this argument. |
| Disproved | The negation meets the same standard of correctness. Check acceptance along that route too. |
| Contested | Arguments support opposing conclusions. Check the proofs on each side to see whether either side is settled. |

The short label “contested” can appear when a reviewer has held a proof on one side for improvement. The other side may still be settled.

If accepted arguments would settle both a statement and its negation, the runner excludes both sides from settlement and requests a [comprehensive review](#when-an-argument-changes). Until the conflict is resolved, neither side can serve as a premise for settling another statement.

### Formal proofs and the root check

An accepted written argument can settle a statement before anyone completes the Lean proof. The record gives the argument in full. The unfinished Lean proof names the premises from the canon and ends with `sorry`, a placeholder for the missing reasoning.

Lean checks that the named declarations exist and that their applications make sense for the objects involved. It can compile the file with the placeholder still in place. The reviewer has to check the argument in the record, including whether it relies on any premises missing from the Lean proof.

A **formal** proof is complete in Lean and uses only the axioms the instance allows. The restriction extends to every result it relies on, including theorems from imported libraries. The default axioms are `propext`, `Classical.choice` and `Quot.sound`.

A proof that uses `sorry` depends on `sorryAx`, which do-math always disallows. If you cite a lemma by the name of an unfinished declaration, your own proof inherits that axiom even if another declaration proves the lemma completely. A computation using `native_decide` can introduce another axiom. Check what Lean reports for the exact declaration used.

**Formal settlement** requires a single proof that is formal and settles the statement. An accepted written proof and a separate formal proof held for improvement can’t meet those requirements together. To solve the problem, the researchers need formal settlement of the root or its negation. Even a step justified by a citation still needs the relevant mathematics in Lean.

To find settled statements that still need formalization, the runner traces proposed proofs of the root back to their premises. If the negation of the root is settled, the runner also follows proofs of that negation.

A statement is ready for a formalizer as soon as one of the proofs that settles it draws only on formally settled premises from the canon. For each premise, the formalizer may need to use a different declaration from the one the argument cites.

When a candidate offers a complete Lean proof, the reviewer requests a build in the review session and checks the reported axioms. This applies even to a replacement the reviewer intends to decline. Both verification and publication can reuse compiled dependencies. Repeating a check can return an earlier build even after a change to the Lean environment.

Lean normally checks proofs in its kernel. The axiom list in `canon/index.json` can’t tell you whether that check took place. The option `debug.skipKernelTC` can disable it. Code that runs during compilation can also bypass it. The research guides prohibit both practices. See [how to inspect the source](docs/do-math/running.md#check-a-formal-result).

Once a formal proof settles the root or its negation, the runner checks whether the proposition has changed since the start of the run. This **root check** compares the indexed statement of the root and the declarations behind it with the first commit. It also compares the files of the local modules the root module originally imported, directly or indirectly. Even after a refutation, the comparison concerns the original proposition.

The runner makes this comparison without recompiling the proof or changing its verdict. A difference can trigger review and cast doubt on whether the proof answers the original question. Even a perfect match leaves you to judge whether the Lean statement you started with expresses what you meant.

### When an argument changes

A **concern** records a doubt about a proof and leaves the verdict in force. In a **comprehensive review**, a reviewer investigates the challenged argument and traces its uses in later proofs. A **finding** records what the reviewer established. Even if the reviewer confirms a defect, the verdict stands unless the reviewer explicitly changes it.

A reviewer can withdraw or restore confirmation of a proof. After a withdrawal, the runner recalculates which statements are settled. Check whether another proof still settles the statement and what follows for arguments that depend on it.

A new proof can replace an earlier one under the same name. The statement must keep its meaning. A stronger claim needs a new name.

The runner checks proposed replacements together. Suppose each of two lemmas has its own proof. Replacing either proof with a deduction from the other lemma might work, yet making both changes would leave a circular argument. Replacements must preserve settlement and formal settlement. Each declaration with a formal proof must keep that guarantee too.

A replacement gets a new proof version even if only the written proof changes. Before applying a finding, the runner checks which version the reviewer examined. A finding about a superseded argument stays in the history and leaves the replacement’s verdict intact. Check whether the concern still applies to the current proof.

## Reading the results of a run

Open `knowledge/frontier.md` in the instance directory. It shows where the root stands and traces each proposed proof back to the premises it still needs. A branch can close as soon as a statement is settled, even while formalization continues.

Once the organizer’s account appears in `canon/questions/q0.md`, read it alongside the frontier. The account explains how the different approaches fit together. Check the change log for discoveries the organizer hasn’t yet had a chance to include.

| To find | Look under the instance directory |
|---|---|
| Any declaration, including those outside the frontier | `knowledge/folders.md` and `knowledge/index.md` |
| A proof and its explanation | `canon/lean/`, `canon/records/` and `canon/evidence/` |
| Methods already tried, even after settlement | `canon/approaches/` for current entries and `canon/history/` for earlier versions |
| Who proposed, assessed or changed a result | `knowledge/changes/`, `knowledge/reviews/` and `knowledge/organizations/` |
| Work in progress | `knowledge/board.md` and the working files in `sessions/`, which the instance’s Git repository excludes |

Use the [commands for reading a result](docs/do-math/running.md#read-the-research) to follow a declaration to its sources and inspect each proof separately. The [dependency map](docs/do-math/running.md#draw-a-dependency-map) shows how the proofs fit together, including arguments that still await confirmation or acceptance.

On the map, start at the card for the proof and follow the thin incoming arrows back to the statements and definitions it uses or mentions. An arrow starts at a lemma’s statement even if the proof uses an alternative declaration of that lemma. To identify the exact declaration, read the Lean source. Some intermediate steps appear only on the connecting lines. Others disappear from the drawing altogether.

Once a formal proof settles the root or its negation, you can [produce a paper](docs/do-math/running.md#produce-a-paper-or-package). If the proof settles the root itself, you can also package it with a history of the wider investigation.

## Running do-math

Before starting a run, consider what the researchers can access and what their work could cost. Sessions use your authenticated Claude Code and Codex accounts. They can read files and run commands unattended with your account’s permissions, including outside the instance directory. Providers receive prompts and material sent back to the model, including tool output. Web searches and external tools can send data to other services.

**There is no overall limit on time, launches or spending.** A limit on concurrent sessions controls how much work runs at once. Reported usage can omit costs.

For a new problem, clone this repository and follow the [running guide](docs/do-math/running.md). It covers Python, Git, Lean, both command-line clients, the literature server enabled by default and the resources you’ll need for concurrent work.

You can follow the manual example or ask Claude Code or Codex to use the do-math skill. In that conversation, the assistant acts as the **operator**. It prepares the statement with you and launches a detached runner once you confirm the proposition and authorize unattended use. You can also give the operator instructions for future sessions or ask it to submit earlier work for review.

The runner can keep working after the conversation ends. You can [pause new sessions and turns or wind down the run](docs/do-math/running.md#pause-or-end-a-run). Winding down can leave the problem open. A formal solution can also arrive while the runner still has work to process.

Keep an existing instance with the version of do-math that created it. The [archive guide](docs/do-math/archive/README.md) explains how to recover the version preserved on 14 December 2026.

## Repository layout, verification and tests

The [operator entry point](.claude/skills/do-math/SKILL.md) links to the procedures for starting and managing an instance. The [role guides](.claude/skills/do-math/roles/) and [references](.claude/skills/do-math/reference/) tell researchers how to carry out their assignments. The [runtime](.claude/skills/do-math/runtime/) implements those procedures. Codex uses a generated copy under `.agents/skills/do-math/`.

The [runtime tests](.claude/skills/do-math/runtime/tests/) use scripted sessions and a stand-in compiler. They show how the runner responds to a given verdict or build result. They can’t establish how a real model will reason or whether Lean will produce that result. To run one test module, use `python -m unittest tests.test_canon` from the runtime directory.

The [December research agreement](docs/do-math/research-redesign.md) records earlier decisions about research, review and concurrent publication. The [Lean library design](docs/do-math/lean-canon-design.md) and [verification record](docs/do-math/lean-canon-verification.md) describe an earlier stage. The recorded end-to-end run used real Lean and a single Claude model. It covered only some of today’s roles.

The [earlier design](docs/do-math/rebuild-design.md) and [its checks](docs/do-math/rebuild-verification.md) document an older system. Use the running guide and operator instructions for current procedures.

## Standalone tools and supporting skills

These tools also work independently of do-math. The first four guides are in Korean.

- [scholarly-mcp](services/scholarly-mcp/README.md) searches for academic literature and saves sources and bibliographic information. The default do-math setup uses only its public sources.
- [continuous-development](services/continuous-development/README.md) runs software development tasks in phases. A manager reviews the results of each phase.
- [async-development](services/async-development/README.md) gives workers separate copies of the code so the manager can integrate their results as they arrive.
- [jev-cli](services/jev-cli/README.md) sends questions and supporting material to TypeSafe’s Jev model.
- [claude-rotate](services/claude-rotate/README.md) manages Claude Code logins for operators with several accounts.
- [process-janitor](services/process-janitor/README.md) finds and cleans up leftover processes on Windows.

The [supporting skills](.claude/skills/) cover writing, review, interviews, software development and maintenance of the repository’s working memory.

## Language, citation and license

You can speak to the operator in your own language. Researchers and operators write in English inside the instance. The do-math guides, runtime messages and this README are also in English. Most of the supporting skills, standalone tool documentation and working memory are in Korean.

To cite the software, use the repository’s [CITATION.cff](CITATION.cff). GitHub displays it under “Cite this repository”.

This project is licensed under the [GNU Affero General Public License v3.0](LICENSE). Four skill directories are adapted from third-party projects and keep their original licenses. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
