# do-math

do-math coordinates a team of AI researchers working to prove or refute a mathematical statement you choose. They develop arguments, review one another’s work and write formal proofs that the Lean 4 proof assistant can check.

You state the problem in words and check that the definitions and theorem in Lean express what you mean. Once you authorize the run, the researchers can continue without your supervision. They share their written arguments so that others can build on a result even before its Lean proof is complete.

A solution requires a complete Lean proof of the theorem or its negation. That same proof must use only the allowed axioms and [settle the question](#what-counts-as-established) under the run’s review criteria.

You can [check a completed proof](#solved-problems) or [see how the researchers work together](#how-the-research-is-organized) without starting a run. If you have a problem in mind, read [what you’ll be authorizing](#running-do-math) first. The [running guide](docs/do-math/running.md) shows how to use the do-math skill in Claude Code or Codex and how to run the commands yourself.

## Solved problems

Each package includes a formal proof and a written account of the research. Its README identifies the theorem, the sources you can build and the checks made on that version. Listing a result here makes no claim about priority, human refereeing or acceptance by a registry.

The two parking function packages give different proofs of the same conjecture. Suppose $n$ cars arrive in order at a row of $n$ parking spots. Each car has a preferred spot and takes the first free spot at or beyond it. Several cars can prefer the same spot. A sequence of preferences is a **parking function** if every car parks. A car’s **displacement** is the distance from its preferred spot to the one it takes.

For a fixed number of cars $n ≥ 1$, the maximum displacement ranges from $0$ to $n-1$. For each value $k$ in that range, count the parking functions whose maximum displacement is exactly $k$. Write these counts in a row, in order of increasing $k$.

Conjecture 6.5 of Celano, Elder, Hadaway, Harris, Martin, Priestley and Udell (arXiv:2507.07243) says that each row is **unimodal**. The counts never decrease up to a peak and never increase after it.

- [Unimodality of parking functions by maximum displacement](solved/parking-unimodality/README.md). The proof shows that once a row decreases, it can never increase again. See [`Parking.root_unimodal`](solved/parking-unimodality/lean/Parking/Unimodal.lean).
- [The staircase of parking functions](solved/parking-staircase/README.md). For $n ≥ 2$ the rise and fall are strict except for a possible tie between two adjacent maxima. Take the first maximum as the peak. In the row for $n+1$, the peak stays put or moves one place to the right. When it moves, the new row has no tie. [`Parking.staircase` and `Parking.unimodal_via_staircase`](solved/parking-staircase/lean/Staircase/Main.lean) give the stronger result and the original conjecture as a corollary.

## How to check a result

First compare the theorem in Lean with the problem in words. Then build the library and check which axioms the proof uses. The parking function packages illustrate both checks.

### Compare the question with the theorem

Start with the [statement in words](solved/parking-unimodality/records/Parking/root_unimodal.md) in the unimodality package. Open [the theorem](solved/parking-unimodality/lean/Parking/Unimodal.lean) and [the definitions it uses](solved/parking-unimodality/lean/Parking/Defs.lean). In Lean, `Fin n` consists of the numbers from $0$ through $n-1$. A function of type `Fin n → Fin n` assigns one preferred spot to each car. Several cars can choose the same spot.

Numbering the spots from zero leaves each displacement unchanged because it shifts the preferred and actual spots by the same amount. To see which sequences count, follow `Parking.positions` in the definitions file. It tries to park the cars in order. If any car fails to park, `Parking.maxDisp` returns `none` and the sequence contributes to no entry.

The library defines two counts. `Parking.b` counts successful sequences with maximum displacement **exactly** the specified amount. `Parking.A` counts those with maximum displacement **at most** that amount. As you raise the limit, the count given by `Parking.A` can only increase or stay the same. The conjecture concerns the rise and fall of `Parking.b`.

The endpoints matter too. With one car, there is no adjacent pair to compare. On the falling side of the peak, the theorem compares positions $k$ and $k+1$ only if $k+1 ≤ n-1$. Writing $k ≤ n-2$ instead would admit $k=0$ when $n=1$, since subtraction on natural numbers stops at zero.

### Follow the proof into the files you can build

The [written proof of unimodality](solved/parking-unimodality/records/Parking/root_unimodal_proof.md) explains how to rule out a strict decrease followed by a strict increase. In the [staircase proof](solved/parking-staircase/lean/Staircase/Main.lean), look at the [definition of a peak](solved/parking-staircase/lean/Staircase/Peak.lean). It allows equality only between the peak and the entry immediately to its right. The corollary uses this description of each row for $n ≥ 2$ and handles the one-car case separately.

To trace either argument visually, download the [first map](solved/parking-unimodality/dependency-map/dependency_map.html) or the [staircase map](solved/parking-staircase/dependency-map/dependency_map.html) and open the HTML file locally.

In each map the **root** is the original proposition. The map gives the statement and its proof separate names. To find the proof, follow the purple arrow back from the root or enter the name from the left column below in the map’s search box. When you build the library, look for the theorem in the right column. It includes the proof.

| Proof on the map | Theorem to check in the build |
|---|---|
| `Parking.root_unimodal_proof` | `Parking.root_unimodal` |
| `Parking.unimodal_via_staircase_proof` | `Parking.unimodal_via_staircase` |

The map groups smaller steps and can omit declarations. Use the Lean files to trace the exact argument.

Follow the build instructions for [unimodality](solved/parking-unimodality/lean/README.md) or [the staircase](solved/parking-staircase/lean/README.md) in that package’s `lean/` directory. Lake, Lean’s build tool, may download dependencies. After `lake build` succeeds, run `lake env lean Check.lean`. Compare the printed statements and axioms with the ones reported there.

Both build guides report Lean 4.36.0 and Mathlib 4.36.0. The reported axioms are `propext`, `Classical.choice` and `Quot.sound`. The guides also describe a separate check in which Lean’s kernel replayed an exported proof. In both cases the replay covered an **earlier version** of the library and relied on the compiler to produce a faithful export.

### Read the paper and the research history

The [unimodality paper](solved/parking-unimodality/paper/paper.pdf) presents the argument in ordinary mathematical language. Its [correspondence file](solved/parking-unimodality/paper/correspondence.json) links numbered statements to Lean declarations. You’ll still need to check the reasoning and citations in the paper. For instance, the paper cites several results that the Lean library proves for itself.

The two packages also document what people checked. In the unimodality package, the [build guide](solved/parking-unimodality/lean/README.md) reports no human comparison of the statement in `lean/` with the conjecture. The [registry submission guide](solved/parking-unimodality/palomar/README.md) records a later comparison using [`palomar/Challenge.lean`](solved/parking-unimodality/palomar/Challenge.lean). In the staircase package, a reader compared both theorem statements and their definitions with the claims in words. Neither package reports human refereeing of the proofs.

The [research history](solved/parking-unimodality/history/timeline.md) includes approaches that did not survive into the final proof. Earlier versions of do-math produced this research, and the library was simplified afterwards. The following sections describe how a new run works today.

## How the research is organized

A research run, or **instance**, brings together many **sessions**. Each session is a separate conversation with an AI researcher in Claude Code or Codex. A program called the **runner** starts sessions, passes work between them and publishes results in the instance’s own Git repository.

Every session starts with the same proposition, called the **root**. Researchers build up a shared body of work called the **canon**. It consists of a Lean library and written records explaining the mathematics.

The canon pairs each public declaration it tracks with a written record. Together they form an **element**. For a theorem, the declaration specifies the objects, assumptions and conclusion. Its record can give a complete argument even while the Lean proof is unfinished.

Researchers can also state a conjecture in Lean and show what would follow from it. To see where a proposed solution still needs work, they consult the **frontier**. It traces the proposed proofs of the root back to the statements each one needs. A separate **board** shows investigations under way.

### Building on earlier work

Researchers search the canon before choosing a direction and again before tackling each new mathematical question. When they search, they phrase the question using the canon’s mathematical terms, Lean names and formulations wherever they can. If they don’t know the terminology yet, they can describe the objects and how they relate, then use what they find to refine the question.

A theorem stated in different terms can still supply a missing step if its hypotheses hold. Before developing a missing result or method themselves, researchers also check the available literature to see what work already exists.

### Finding a way forward

Researchers in three of the six roles contribute mathematics for others to develop and review. They’re called **producers**.

In an **attempt**, a researcher sets out to prove or refute the root. Before choosing a direction, the researcher studies the existing mathematics, including the arguments behind the frontier, and searches the canon. Earlier work can suggest a route or explain why one failed.

The researcher weighs each route by how much it could contribute to solving the root. If several arguments stall at the same step, that step may deserve sustained attention even when nobody yet knows how to prove it. A different argument could make it unnecessary. Solving an easier problem helps little if it leaves every promising route blocked at the same point.

The researcher can submit an intermediate result and keep working on the difficulty that prompted it. If the problem divides naturally into independent parts and the researcher took on one of them, solving that part can finish the assignment. If sustained effort and a serious search for alternatives leave no way forward, an attempt can also end with the problem open. The researcher’s report explains what the work ruled out and what remains untried.

An **explorer** starts with a question and takes time to get to know the subject. An idea can be worth following and sharing even if the question stays open and the explorer sees no immediate application to the root.

A **formalizer** works out a Lean proof of a result the research has already established. The argument can change, but the proof must establish the exact statement assigned. Researchers can also supply complete Lean proofs during an attempt.

### From an investigation to a publication

A producer keeps the arguments, computations, sources and unfinished work in files. If the conversation fills up, a new session in the same role can pick up the task from those files. When the investigation ends, other researchers take up the contribution.

1. A **peer** works through the mathematics independently and develops the ideas further. The peer draws the results and useful unfinished work together in a **candidate**, a proposed change to the canon. An independent examiner challenges the proposal while the peer can still revise it. This examination is advisory.
2. A separate **reviewer** compares a frozen copy of the candidate with the original work. The reviewer obtains two independent reports, one from Claude Opus and one from GPT-6.2-Sol. After weighing both against the evidence, the reviewer judges each claim and decides whether to publish the candidate. The reviewer can decline a proposed proof replacement while approving the rest.
3. If the reviewer selects the candidate for **publication**, the runner checks the selected work against the current library, builds the library if Lean files changed and commits the changes and judgments locally.

Publication makes the work available to other researchers. It can include a proof that still needs improvement. A reviewer who finds a gap explains what’s missing. Whether to ask a peer for a repair depends on what another round of work and review could accomplish. Once a peer has made a repair, only a serious outstanding defect warrants another round.

A producer can also submit a finished part while the investigation continues. If the runner accepts the submission, that part gets its own peer and review. Before launching the peer for the whole investigation, the runner waits for all such submissions and any follow-up work to finish. The wait takes no session slot. The peer can then check what entered the canon and develop what remains.

### Coordinating concurrent work

During an attempt, the researcher describes the objective and current investigation on the board. Peers do the same as they develop a candidate. A description reserves no part of the problem. Researchers check the board and recent publications as they begin, while they work and before they submit. Producers who keep working after a submission follow its progress. When comparing plans or sharing evidence could prevent duplication or a mistake, researchers can contact the affected session directly. Reviewers remain responsible for their own judgments.

A message can arrive too late, and another publication can intervene after the last check. The runner can install part of a candidate and send conflicting changes to a peer for reconciliation and fresh review. Reconciling a conflict alone doesn’t count as a repair. In the meantime, a published account can credit a proof the runner withheld. [Check what entered the library](docs/do-math/running.md#read-the-research) before relying on the account.

### Keeping the library usable

The **organizer** studies how the investigations fit together, maintains the index and writes an account of the whole problem. Once the first account is published, new sessions receive the latest published version.

The organizer can rearrange modules, merge equivalent questions and make reusable private lemmas public. When two formulations agree, the organizer can prove that agreement and use it to transfer a formal proof from one to the other. Newly public lemmas and proofs of agreement need records and complete Lean proofs using only allowed axioms.

An independent examiner studies the research before seeing the organizer’s proposals. The runner can publish these organizational changes without official review. New research claims and changes to the argument itself go through a peer and review.

### Following a question

Explorers normally take turns on an open question. Once an explorer takes a question or receives it as an assignment, other explorers must wait until that investigation releases its hold. If the organizer merges two questions already under investigation, both explorations keep their hold.

An explorer who submits part of the work keeps the question while the investigation continues. Even after the exploration ends, another explorer may have to wait for the findings to be published.

The peer for the whole exploration reports the findings in one of two places.

* **The whole problem (`q0`).** The peer records the discoveries in the candidate’s change description. When the runner publishes all or part of the candidate, it includes the full description in the change log and releases the exploration’s hold on `q0`. If the runner defers the entire candidate, the hold continues through reconciliation. Another explorer can take up an open, free `q0` without waiting for the organizer to revise the account. Only [formal settlement](#formal-proofs-and-the-root-check) of the root or its negation resolves `q0`.
* **A narrower question.** The peer updates the question’s account. If the runner defers the account, the next exploration waits through reconciliation until the account is published.

In either case, if review excludes the candidate carrying the findings, that exploration releases its hold. After a merge, another exploration may still hold the question.

A narrower question counts as resolved once a reviewer judges that the account answers the question and the runner publishes that decision. If two questions merge, an accepted resolution of either counts for the surviving question. A later finding can reopen it. Withdrawing confirmation of a proof alone leaves the resolution in force, so check whether the evidence still supports the answer.

## What counts as established

A statement can have several proofs. Each has its own premises and verdict. To assess a claim, follow one argument at a time. Check whether the conclusion follows from its premises, whether those premises have been established and how much of the argument Lean has verified.

### Reading the verdicts

A reviewer can confirm that a deduction is correct even when it depends on an unproved lemma. The reviewer then decides whether to **accept** the proof or **hold** it for improvement. Under the default settings, reviewers withhold acceptance in two cases.

* **The argument could be simpler.** The reviewer must identify where and how to simplify it. There is no need to carry out the improvement, but a general hope of finding a simpler proof is insufficient.
* **A large computation leaves part of the argument unexplained.** In an original proof, the researchers establish a step solely by extensive computation without explaining why the result holds.

For a finite check, look for the range, arithmetic, code and output in the record and supporting evidence. This evidence can show that the calculation is correct while leaving the mathematical result unexplained.

When a theorem comes from the literature, check what the source establishes, how the theorem is stated, why its hypotheses hold and how the argument uses it. If the proof in that source relies on extensive computation, the reviewer can still accept the theorem or a faithful Lean formalization of that computation.

A complete Lean proof supplied at initialization or added by an organizer can count as accepted without official review. To see who checked a proof, look at its [publication history](#reading-the-results-of-a-run).

An accepted proof **settles** its statement once all its premises in the canon are settled, subject to the conflict rule below. One such proof suffices. An open premise blocks only arguments that use it. A circle of deductions cannot provide its own starting point.

In [the detailed view of a declaration](docs/do-math/running.md#find-a-statement-and-its-proofs), `statement` tells you where the claim stands across all proofs. Read `this proof` for the particular argument you opened.

| What you see | What you can conclude |
|---|---|
| Open | No argument here establishes the statement yet. A proof may be missing, await confirmation, contain a gap or depend on an open premise. The literature may have more. |
| Proved | An argument and the proofs of its premises have been judged correct all the way down. A hold for improvement anywhere along that route can still prevent settlement through it. |
| Disproved | The same standard of correctness holds for the negation. Check acceptance along that route too. |
| Contested | Arguments support opposing conclusions. Check the proofs on each side to see whether either side is settled. |

The short label “contested” can appear while a proof on one side is held for improvement. The other side may still be settled. If accepted arguments would settle both a statement and its negation, the runner treats neither side as settled and requests a [comprehensive review](#when-an-argument-changes). Until the conflict is resolved, neither side can serve as a premise for settling another statement.

### Formal proofs and the root check

An accepted written argument can settle a statement before anyone completes the Lean proof. The record gives the argument in full. The unfinished Lean proof names the premises from the canon and ends with `sorry`, a placeholder for the remaining reasoning. Lean can compile this declaration with the placeholder in place. The reviewer is responsible for checking the argument in the record.

A **formal** proof is complete in Lean and depends only on the instance’s allowed axioms, even through the results it uses. The defaults are `propext`, `Classical.choice` and `Quot.sound`. A proof that uses `sorry` depends on `sorryAx`, which do-math always disallows. Calling that proof brings in the same axiom even if another declaration proves the lemma completely. A proof using `native_decide` can introduce another axiom. Check what Lean reports for the exact declaration used.

**Formal settlement** requires one proof that both settles the statement and is formal. An accepted written proof and a different formal proof held for improvement cannot meet those requirements together. To solve the problem, the researchers need formal settlement of the root or its negation. Even a step justified by a citation still needs the relevant mathematics in Lean.

To find settled statements that still need formalization, the runner follows proposed proofs of the root back to their premises. If the negation of the root is settled, the runner also follows proofs of that negation. A statement is ready for a formalizer when at least one settling argument uses only canon premises that are themselves formally settled. For each premise, the formal proof may be under another name.

When a candidate offers a complete Lean proof, the reviewer requests a build in the review session and checks the reported axioms, even for a proposed replacement the reviewer intends to decline. Both verification and publication can reuse compiled dependencies. A repeat check can even return an earlier build after a change to the Lean environment.

Lean normally checks proofs in its kernel. The axiom list in `canon/index.json` cannot tell you whether that check took place. The option `debug.skipKernelTC` can disable it, and code that runs during compilation can also bypass it. See [how to inspect the source](docs/do-math/running.md#check-a-formal-result).

Once the runner sees formal settlement in either direction, it checks for changes to the original proposition. This **root check** compares the indexed statement of the root and the declarations behind it with the first commit. It also compares the files of the original local modules the root module imported directly or indirectly. Even after a refutation, the check concerns the original proposition.

The runner makes this comparison without recompiling the proof or changing its verdict. A difference can trigger review and cast doubt on whether the proof answers the original question. Even a perfect match leaves you to judge whether the original Lean proposition expresses what you meant.

### When an argument changes

A **concern** records a doubt and leaves the verdict in force. In a **comprehensive review**, a reviewer investigates the challenged argument and traces how other proofs use it. A **finding** records what the reviewer established. Confirming a defect leaves the verdict in place unless the reviewer explicitly changes it.

A reviewer can withdraw or restore confirmation of a proof. After a withdrawal, check whether another proof still settles the statement and what follows for results that rely on it.

A new argument can replace an earlier one under the same name. The statement must keep its meaning. A stronger claim needs a new name. The runner checks proposed replacements together because two changes that work separately can create a circle when combined. They must preserve settlement and formal settlement, and each declaration with a formal proof must keep that guarantee.

Even when only the written proof changes, the replacement gets a new proof version. The runner checks which version the reviewer examined before applying a finding. A finding about a superseded argument stays in the history and leaves the replacement’s verdict intact. Check whether the concern still applies to the current proof.

## Reading the results of a run

To follow a run, open `knowledge/frontier.md` in the instance directory. Read it alongside the organizer’s account in `canon/questions/q0.md` once that file is available. The account explains how the approaches fit together and can lag behind recent publications. A branch of the frontier can close as soon as a statement is settled, even while formalization continues.

| To find | Look under the instance directory |
|---|---|
| A declaration, including one outside the frontier | `knowledge/folders.md` and `knowledge/index.md` |
| The proof and its explanation | `canon/lean/`, `canon/records/` and `canon/evidence/` |
| Methods already tried, even after settlement | `canon/approaches/` for current entries and `canon/history/` for superseded material |
| Who proposed, assessed or changed a result | `knowledge/changes/`, `knowledge/reviews/` and `knowledge/organizations/` |
| Work in progress | `knowledge/board.md` and the working files in `sessions/`, which the instance’s Git repository excludes |

Use the [commands for reading a result](docs/do-math/running.md#read-the-research) to follow a declaration to its sources and inspect each proof separately. The [dependency map](docs/do-math/running.md#draw-a-dependency-map) shows how those proofs fit together, including arguments that still await confirmation or acceptance.

To trace a proof on the map, start at its card and follow the thin incoming arrows back to the statements and definitions it uses or mentions. An arrow starts at a lemma’s statement even when the proof calls an alternative declaration of that lemma. Read the Lean source to see which declaration the proof used. Some intermediate steps appear only on links or disappear from the drawing altogether.

Once a formal proof settles the root or its negation, you can [produce a paper](docs/do-math/running.md#produce-a-paper-or-package). If the proof settles the root itself, you can also package it with a history of the wider investigation.

## Running do-math

Before starting a run, consider what the researchers can access and what their work could cost. Sessions use your authenticated Claude Code and Codex accounts. They can read files and execute commands unattended with your account’s permissions. Providers receive prompts and material sent back to the model, including tool output. Web searches and external tools can send further data. **There is no overall limit on time, launches or spending.** Reported usage can omit costs.

For a new problem, clone this repository and follow the [running guide](docs/do-math/running.md). It covers Python, Git, Lean, both CLIs, the literature server enabled by default and the resources to allow for concurrent work.

You can follow the manual example or ask Claude Code or Codex to use the do-math skill. In that conversation the assistant acts as the **operator**. It prepares the statement with you and launches a detached runner once you confirm the proposition and authorize unattended use.

The runner can continue after the conversation ends. You can [pause dispatch or wind down the run](docs/do-math/running.md#pause-or-end-a-run). Winding down can leave the problem open. A formal solution can also arrive while the runner still has work to process.

Keep an existing instance with the version of do-math that created it. The [archive guide](docs/do-math/archive/README.md) explains how to recover the version preserved on 14 December 2026.

## Repository layout, verification and tests

The [operator entry point](.claude/skills/do-math/SKILL.md) leads to the procedures for starting and managing an instance. The [role guides](.claude/skills/do-math/roles/) and [references](.claude/skills/do-math/reference/) supply instructions to researchers. The [runtime](.claude/skills/do-math/runtime/) implements those procedures. Codex uses a generated copy under `.agents/skills/do-math/`.

The [runtime tests](.claude/skills/do-math/runtime/tests/) include scripted sessions and a stand-in compiler. They can show how the runner responds to a particular verdict or build result. They cannot establish how a real model will reason or whether Lean will produce that result. From the runtime directory you can run one module with `python -m unittest tests.test_canon`.

For the history of the system, the [December research agreement](docs/do-math/research-redesign.md) records earlier decisions about research, review and concurrent publication. The [Lean library design](docs/do-math/lean-canon-design.md) and [verification record](docs/do-math/lean-canon-verification.md) describe an earlier stage. The recorded end-to-end run used real Lean and a single Claude model. It covered only some of today’s roles. The [earlier design](docs/do-math/rebuild-design.md) and [its checks](docs/do-math/rebuild-verification.md) concern an older system. For current procedures, use the running guide and operator instructions.

## Standalone tools and supporting skills

The repository also includes these independent tools. The first four guides are in Korean.

- [scholarly-mcp](services/scholarly-mcp/README.md) searches for academic literature and saves sources and bibliographic information. The default do-math setup uses only its public sources.
- [continuous-development](services/continuous-development/README.md) runs software development tasks in phases, with a manager reviewing each phase.
- [async-development](services/async-development/README.md) gives workers separate copies of the code and lets the manager integrate results as they arrive.
- [jev-cli](services/jev-cli/README.md) sends questions and supporting material to TypeSafe’s Jev model.
- [claude-rotate](services/claude-rotate/README.md) manages Claude Code logins for operators with several accounts.
- [process-janitor](services/process-janitor/README.md) finds and cleans up leftover processes on Windows.

The [supporting skills](.claude/skills/) cover writing and review, interviews, software development and maintenance of the repository’s working memory.

## Language, citation and license

You can speak to the operator in your own language. The do-math guides, runtime messages and this README are in English. Researchers and operators write in English inside the instance. The supporting skills, standalone tool documentation and working memory are primarily in Korean.

To cite the software, use the repository's [CITATION.cff](CITATION.cff), which GitHub renders under "Cite this repository".

This project is licensed under the [GNU Affero General Public License v3.0](LICENSE). Four skill directories are adapted from third-party projects and keep their original licenses. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
