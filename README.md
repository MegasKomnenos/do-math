# do-math

do-math manages autonomous mathematical research. You pose a proposition, and AI researchers work together to prove or refute it. Each starts a fresh conversation in Claude Code or Codex. They build on one another’s work through a shared library of definitions, arguments and proofs in Lean 4, a proof assistant.

You decide what the proposition means. Before the research begins, you check its statement in words against the definitions and theorem in Lean. The system calls this fixed proposition the **root**. To solve the problem, the researchers must establish the root or its negation with a proof that meets the research standards and is complete in Lean using only the allowed axioms. Lean checks the proposition as written. Whether you asked the right question in Lean depends on that initial reading.

You can [inspect a proof](#solved-problems) without running the system. To try a problem of your own, read [what a run authorizes](#running-do-math) and follow the [running guide](docs/do-math/running.md).

## Solved problems

This list covers results that have been formally proved and organized into publishable form. Each link opens a package with the statement, the proof, instructions for checking it and an account of how the research developed. The two parking function packages give different proofs of the same conjecture.

- [Unimodality of parking functions by maximum displacement](solved/parking-unimodality/README.md). For each length $n ≥ 1$, count the parking functions whose largest displacement is exactly $0, 1, …, n-1$, in that order. Write these counts as a row from left to right. They do not decrease up to a peak and do not increase after it. This is Conjecture 6.5 of Celano, Elder, Hadaway, Harris, Martin, Priestley and Udell (arXiv:2507.07243). The Lean theorem is [`Parking.root_unimodal`](solved/parking-unimodality/lean/Parking/Unimodal.lean).
- [The staircase of parking functions](solved/parking-staircase/README.md). For $n ≥ 2$ the rise and fall are strict except for a possible tie between two adjacent maxima. Take the first maximum as the peak. In the next row, for $n+1$, the peak stays put or moves one place to the right. When it moves, the new row has no tie. [`Parking.staircase` and `Parking.unimodal_via_staircase`](solved/parking-staircase/lean/Staircase/Main.lean) give the stronger result and the original conjecture as a corollary.

## How to check a result

Start with the definitions. For example, suppose $n$ cars arrive in order at a row of $n$ spots. Each car takes the first free spot at or beyond its preferred spot. The sequence of preferences is a parking function if every car parks. The [Lean definitions](solved/parking-unimodality/lean/Parking/Defs.lean) number the spots from zero. Shifting both the preference and the actual spot by one preserves their difference, the displacement. The function `Parking.b` counts successful sequences with a given **maximum** displacement. Counting those whose maximum is *at most* that number would give a different sequence.

Read the [statement in words alongside the Lean theorem](solved/parking-unimodality/records/Parking/root_unimodal.md). Even the bounds matter. With one car, there is no adjacent pair to compare. The Lean condition for comparing positions $k$ and $k+1$ is $k+1 ≤ n-1$. Writing $k ≤ n-2$ instead would admit $k=0$ when $n=1$, since subtraction on natural numbers stops at zero.

To follow the argument, open the [proof record](solved/parking-unimodality/records/Parking/root_unimodal_proof.md). The research library gave the proof its own name ending in `_proof`. The [library you build](solved/parking-unimodality/lean/README.md) puts the proof directly in `Parking.root_unimodal`. In the package’s `lean/` directory, `lake build` builds the library and `lake env lean Check.lean` prints the result and its axioms. Both parking packages report checks with Lean and Mathlib 4.36.0 and the axioms `propext`, `Classical.choice` and `Quot.sound`. Each package documents the versions on which its additional checks ran.

The [paper](solved/parking-unimodality/paper/paper.pdf) presents the mathematics in ordinary language. Its [correspondence file](solved/parking-unimodality/paper/correspondence.json) lets you trace numbered statements to declarations. A comparison of statements leaves the reasoning in the paper to be checked separately. For example, the paper cites results that the Lean development proves for itself. The packages describe human readings of the statements. Neither reports human refereeing of the mathematics.

The [research history](solved/parking-unimodality/history/timeline.md) tells a different story from the final proof. Earlier versions of do-math produced the research, and the library was simplified afterwards. The history includes approaches that did not survive into that proof. For a visual guide to the argument, download the package’s `dependency-map/dependency_map.html` and open it in a browser. Select the root and follow the arrows back to the results it uses. The map groups smaller steps and can omit declarations.

## How the research is organized

A run lives in a directory called an **instance**, with its own Git repository. A program called the **runner** launches sessions, collects their work and publishes changes to the **canon**, the shared Lean library and its written records. Publication here means a local commit. Sending work outside the repository for publication is a separate decision.

Each public Lean declaration and its record form an **element**. A record explains the definition or statement, how the notation relates to the Lean version, and any argument or source behind it. Even an unproved conjecture can have a name, so a later researcher can state precisely what would follow from it. The runner builds a view called the **frontier** by following proof routes in the canon down from the root to the obligations they leave open. A route can appear even if its proof has a gap. Work still awaiting publication stays outside this view.

### Finding a way forward

An **attempt** studies that frontier and chooses the route it judges most likely to advance a solution of the root. It might develop a missing idea or avoid a difficult step entirely. If one approach fails, the researcher can submit a useful result along the way and keep working on the original difficulty. If the attempt took on a genuinely independent part of the problem, solving that part can complete its task.

An **explorer** takes a question as a starting point and spends time getting to know the subject. For example, if several methods stall at the same bound, what happens to the objects near that bound? An exploration can reveal a pattern worth sharing while the question remains open and the relevance to the proof is still unclear.

A result can be settled by a written argument before it has a complete Lean proof. A **formalizer** supplies the missing formal proof for a result on a route to the root or to a settled refutation of the root. For the assigned result, the runner chooses an accepted proof whose immediate premises are already settled by formal proofs. The formalizer can change the argument while keeping the precise statement. Attempts and peers can also produce formal proofs.

Sessions can search by meaning and follow the library’s index down to individual declarations. Search can miss a result, especially under different definitions. The **board** gives colleagues a way to spot overlapping work before it reaches the library. Attempts and peers describe their objective and what they are investigating now. That description reserves no proposition. Two researchers working on the same conjecture may have quite different ideas.

### From an investigation to a publication

A session can span many turns. If its conversation fills, a successor in the same role can continue from the files. The researchers preserve arguments, computations, sources, failed approaches and unfinished work so that others can judge what they found. Finishing a conversation, finishing an investigation and publishing a result can happen at different times.

1. A **peer** studies the producer’s work with fresh eyes. It may fill a gap, develop an overlooked consequence or explain exactly where an approach failed. It prepares a proposed change to the canon, called a **candidate**. An independent examiner challenges the proposal while the peer can still revise it. That advice leaves the decision with the peer.
2. An independent **reviewer** examines the frozen candidate and the original work. Claude Opus and GPT-6.2-Sol each provide an independent report. The reviewer checks both against the evidence, resolves disagreements and issues the verdicts. A missing argument belongs in the findings. The reviewer cannot supply it and certify its own repair.
3. The reviewer can exclude a candidate as a whole if it contributes nothing worth keeping. Otherwise the **runner** publishes useful work with the judgments attached, even when a proof still needs improvement. It checks that changes fit the current library and builds it when Lean files change. A statement keeps its meaning. A stronger claim needs a new name. A replacement proof must preserve settlement and existing formal guarantees, including when several replacements enter together.

If another publication intervenes, the runner can publish independently valid parts and send conflicting changes to a peer for reconciliation. The reconciled candidate receives a full review. Separately, a reviewer can commission a repair when the benefit justifies another peer and review. Further repairs require a serious outstanding defect. A conflict alone uses no repair round.

A researcher can submit a finished part early. It gets its own peer and review. The peer for the entire investigation waits for those results and any follow-up work without occupying a session slot.

### Keeping the library usable

Question `q0` asks about the root problem as a whole. The **organizer** studies the entire research, maintains the index and writes the account of `q0` that incoming researchers receive. It can rearrange modules, expose reusable lemmas, prove that formulations agree, merge questions and open a **subinstance**, a group of sessions pursuing a narrower goal in the same library.

Explorers normally take turns on a question. If two active questions merge, both investigations can finish. For questions other than `q0`, the peer updates the written account. The next exploration waits until that account is published or review excludes the candidate carrying it. A conflict over the account can prolong that wait.

For `q0`, the peer puts the findings in the description of the proposed change. Publication or exclusion frees the question for another explorer if it remains open. The organizer draws on published findings the next time it writes about the whole problem. Explorers need not wait for that update.

An independent examiner studies the research before seeing the organizer’s proposals. The runner can publish the organizational changes listed above without an official review. Newly exposed lemmas and proofs of agreement require records and complete Lean proofs from allowed axioms. Changes to existing arguments and new claims beyond that authority go through a peer and review.

## What counts as established

Suppose someone reduces a conjecture to two lemmas. The reviewer verifies that the lemmas together imply the conjecture. One lemma remains open. The argument can be **accepted** as a deduction, and the frontier will still show what the research needs to establish.

Now suppose a different proof avoids that lemma. If the second proof is accepted and every statement it uses in the canon is itself **settled**, it settles the conjecture. The missing lemma in the first proof has no bearing on the second. A circle of deductions cannot provide its own starting point.

### Reading the verdicts

A reviewer first judges whether each proof is correct under its stated premises. For a correct proof the reviewer then decides whether to accept it. Publication alone answers neither question.

On the frontier and map, “proved” describes what follows from arguments judged correct. The runner’s `root_state` tracks which of those arguments also meet the requirements for settlement. For example, if the only proof is correct all the way down but the reviewer asks for a simplification, both views say “proved” and indicate that an improvement is sought. Look for the reviewer’s reason on the frontier or in the individual verdict. With neither side settled, the root state stays `unresolved`.

| What you see | What you can conclude |
|---|---|
| Open | No argument in this library establishes the statement yet. Check whether a proof is absent, awaits confirmation, has a gap or depends on an open premise. The literature may have more. |
| Proved | There is an argument judged correct all the way down. Check whether a proof on this route is held back for improvement. |
| Disproved | The corresponding argument establishes the negation. The same distinction between correctness and acceptance applies. |
| Contested | Arguments support opposing conclusions. Inspect both. If accepted routes would settle both sides, the runner excludes the statement and its negation as premises and requests a comprehensive review. |

A conflict can appear in a view even if one side is held back. In that case the recorded root state can still reflect settlement on the accepted side. Check the individual verdicts before relying on either argument. A reported **concern** also leaves the existing verdict in place. A subsequent **finding** can withdraw the judgment that a proof is correct, in which case the runner recomputes what still follows. Comprehensive reviews investigate challenged results and their actual uses.

By default a reviewer can hold back a correct proof for a clear simplification or because an original argument relies on extensive computation without explaining why the result holds. A finite check establishes only what it covers. Look for the range, arithmetic, code and output in the record and supporting evidence. For a result already established in the literature, reviewers check the source, hypotheses and application. Extensive computation in the published proof alone does not disqualify the result or its faithful formalization.

### Formal proofs and the root check

A written proof can settle a statement. The Lean source names the premises it uses and leaves the proof open with `sorry`. For example, a line like `have h := bound n` invokes a lemma called `bound`. Lean checks that the lemma exists and accepts the argument `n`. It cannot tell whether the written proof drew the right conclusion from `h`. The AI reviewer judges the argument in words and whether the record corresponds to the Lean declaration. A citation can support a written argument, but a proof that relies on it still needs the relevant mathematics in Lean for a formal result.

A **formal** proof is complete in Lean and uses only the instance’s allowed axioms, including through imported results. The default list is the three axioms named above. The axiom `sorryAx` for an unfinished proof is always disallowed. A file can compile with `sorry`, and a proof using `native_decide` can introduce an extra axiom. Check the axioms Lean reports for the actual declaration.

For a formal solution, **the same proof must be formal and settle the root or its negation**. An accepted written proof and a different formal proof held back for improvement do not suffice together. Complete Lean proofs supplied at initialization or added by an organizer can count as accepted without an official review.

Before confirming a complete Lean proof in a candidate, the reviewer checks a fresh build and its axioms. At publication the runner can reuse previously compiled modules. It stores Lean’s reported axioms in `canon/index.json`. This relies on normal kernel checking. An option that disables checking or a program run during compilation can undermine that assumption without appearing in the axiom list. The [running guide](docs/do-math/running.md#check-a-formal-result) explains the source inspection and how to report its limits.

Once the root is formally settled, the runner compares the indexed statement and its dependencies with the first commit. It also compares the files of the original local modules imported by the root module, directly or indirectly. This **root check** neither recompiles the library nor judges the meaning of the statement. Read any differences alongside the result. They can cast doubt on whether the researchers answered the question originally posed.

## Reading the results of a run

For a working instance, begin with `knowledge/frontier.md` and the latest account in `canon/questions/q0.md`, if one has been written. The frontier closes settled branches even while formalization continues. The account explains how the approaches fit together and can lag behind the latest publications.

| To find | Look under the instance directory |
|---|---|
| A declaration, including one outside the frontier | `knowledge/folders.md` and `knowledge/index.md` |
| The proof and its explanation | `canon/lean/`, `canon/records/` and `canon/evidence/` |
| Methods already tried, even after settlement | `canon/approaches/` for current entries and `canon/history/` for superseded material |
| Who proposed, assessed or changed a result | `knowledge/changes/`, `knowledge/reviews/` and `knowledge/organizations/` |
| Work in progress | `knowledge/board.md` and the working files in `sessions/`, which the instance’s Git repository excludes |

The [commands for reading a result](docs/do-math/running.md#read-the-research) show how to follow one declaration to its sources and see each proof separately. The dependency map follows all proof routes it reaches in the canon, even those with unconfirmed or held proofs. Some intermediate steps appear only on links or are left out of the drawing. A paper can present a particular proof. The history also covers work that proof leaves out.

## Running do-math

A run uses your authenticated Claude Code and Codex accounts. Sessions can read files and execute commands unattended with your account’s permissions. Providers receive material the sessions read. Web searches and external tools can send further data. **There is no overall time, session or spending limit.** The runner records reported usage, which can omit costs.

For a new instance, clone this repository and follow the [running guide](docs/do-math/running.md). It covers Python, Git, Lean, both CLIs, the optional literature server enabled by default, and the resources to allow for concurrent work. You can ask Claude Code or Codex in this repository to use the do-math skill, or follow the manual example. Keep older instances with their original runtime.

The conversation helping you run the system is the **operator**. It prepares the statement with you, asks for confirmation and launches a detached runner. The runner can continue after the conversation ends. You can [pause dispatch or wind down the run](docs/do-math/running.md#pause-or-end-a-run). Winding down can leave the problem open. Conversely, a formal solution can arrive while the runner still has work to process.

## Repository layout, verification and tests

The [operator entry point](.claude/skills/do-math/SKILL.md) leads to the procedures for starting and managing an instance. The [role guides](.claude/skills/do-math/roles/) and [references](.claude/skills/do-math/reference/) supply instructions to researchers. [Runtime code and tests](.claude/skills/do-math/runtime/) implement and exercise the system. Codex uses a generated copy under `.agents/skills/do-math/`.

The [December research agreement](docs/do-math/research-redesign.md) explains choices about research, review and concurrent publication. The [Lean library design](docs/do-math/lean-canon-design.md) and [verification record](docs/do-math/lean-canon-verification.md) describe earlier stages. For example, the recorded run on the sum of odd numbers used real Lean and six sessions of one Claude model. It did not exercise today’s mix of models or every role. The [earlier design](docs/do-math/rebuild-design.md) and [its checks](docs/do-math/rebuild-verification.md) concern an older system.

The [runtime tests](.claude/skills/do-math/runtime/tests/) include scripted sessions and a stand-in compiler. They can exercise how the runner responds to a verdict or build result. They cannot establish how a real model will reason or whether Lean will produce that result. From the runtime directory you can run one module with `python -m unittest tests.test_canon`.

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

The do-math operator and role guides, the runtime output and this README are in English, and everything written inside an instance is written in English, whatever language the user speaks to the operator in. The supporting skills, the standalone tools' documentation and the working-memory directory are primarily in Korean.

To cite the software, use the repository's [CITATION.cff](CITATION.cff), which GitHub renders under "Cite this repository".

This project is licensed under the [GNU Affero General Public License v3.0](LICENSE). Four skill directories are adapted from third-party projects and keep their original licenses. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
