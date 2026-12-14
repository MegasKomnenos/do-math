# The candidate change

A candidate contains the material proposed for publication in the canon. Its **manifest** (`change.json`) identifies changes the runner can’t infer from the files alone, such as which proofs to replace. Before submission, `commands.prepare` checks the proposal against the current canon and writes a **preparation receipt** (`prepared.json`).

**Peers** assemble the candidate in `output/`. Start by comparing the contribution with the current declarations, records and question accounts. Decide which results to add, which proofs to replace and what to preserve alongside them. Test the descriptions of new modules and prepare the whole candidate. Even a contribution that adds only an explanation to the log needs a manifest and preparation.

**Reviewers** use this guide to check what the frozen candidate would change and what it would preserve. Leave preparation to the author. [Review output](review-output.md) explains how to record your judgments and when to run `commands.verify` on a candidate with a complete Lean proof.

**Organizers** start with [Organizer output](organizer-output.md). You can submit a decision in `organization.json` alone. If you also propose edits to the canon, use the file formats, description tests and [preparation procedure](#preparing-the-candidate) below. After checks and an advisory examination, your proposal goes to publication without official review.

## Where the organizer’s authority differs

Among research sessions, only the organizer writes the account of `q0`, maintains existing module lines and folder descriptions, and merges questions. Peers can report misleading descriptions, propose new questions and propose resolutions of narrower questions.

An organizer can rearrange modules, make reusable private lemmas public and prove that two formulations agree. A direct formal derivation through such an agreement goes under a separate name. Newly public theorems need records and complete Lean proofs using only allowed axioms.

An organizer can use `replace` only to redirect permitted references. To **retire** an alternative proof, the organizer transfers it intact to the statement’s own name, preserving its standing and supporting record. New research claims and changes of argument outside these permissions require a peer and official review.

## A peer's files

Put the manifest and the files your contribution needs in `output/`. Use ordinary files and folders without filesystem links. Keep notes and working copies in `work/`. The commands that test descriptions and prepare the candidate write their own results into `output/`.

```text
output/
  change.json
  lean/<Library>/...                 new Lean modules
  replace/<file>.lean                one complete declaration per replacement
  records/<Name>.md                  new and revised records
  descriptions/modules/<Module>.md   line for each new module
  descriptions/purposes.json         what readers will look for
  descriptions/tests.json            written by descent-test
  descriptions/reports.json          problems found in existing descriptions
  approaches/<Name>/<id>.md          new and revised approach entries
  questions/<question>.md            account of an existing question
  evidence/<Name>/...                code, inputs, results and other evidence
  bibliography.bib                   new sources
  prepared.json                      written by commands.prepare
```

Follow the [canon’s path conventions](canon.md#files-in-the-instance). A Lean file’s path follows its module name. A record’s path follows the declaration name. For example, the record for `Small.root` is `records/Small/root.md`. Use forward slashes for relative paths in JSON and stay inside the folder containing the manifest.

### The manifest

In `change.json` give nonempty text for `title` and `description`. These introduce the work in the log. Make clear which conclusions depend on a proposed edit, since the runner may publish only part of the candidate.

Use `replace` for proofs you supply under existing names. Put new questions in `questions` and proposed resolutions of existing questions in `resolutions`. Omit unused arrays and add no other keys. The runner finds the rest of the work by its location in the candidate.

```json
{
  "title": "A short name for the contribution",
  "description": "What the producer established, what you added and what remains open.",
  "replace": [
    {"declaration": "Small.root", "file": "replace/root.lean", "imports": ["Small.Step"]}
  ],
  "questions": [
    {"id": "<peer session ID>-bounds", "statement": "What needs explaining?", "grounds": "Why look here?"}
  ],
  "resolutions": [
    {"id": "upper", "question": "<existing question ID>"}
  ]
}
```

### New elements

Add declarations in new modules under names the canon doesn’t already use. For example, `lean/Small/Step.lean` supplies the module `Small.Step`. Include a record for every new public element. A private helper used only to divide one proof needs no separate record. Make reusable mathematics public. Follow the [module conventions](canon.md#adding-mathematics-to-the-library) and the [restrictions on code that runs during compilation](lean.md#keep-kernel-checking-in-force). Avoid names differing only in case, since their records can collide.

Keep existing statements and definitions fixed. A correction to a definition needs a new definition and an account of the relationship. A stronger or corrected statement takes a new name too. If it implies the old one, consider deriving the old statement from it so existing proofs can use the improvement.

## Replacing a proof

A replacement puts a new proof under an existing declaration’s name. Researchers who use that name will get the new proof, and the old one will remain in history. If both arguments are worth keeping, add [another proof under its own name](#another-proof-or-a-refutation). Each proof will then have its own premises and verdict. You can propose either change regardless of which statements appear in your board entry.

Read the current record before interpreting a Lean body that ends in `sorry`. A written proof in the record may already be the only argument settling the statement. If this declaration has neither a written proof nor a complete Lean proof, you can use a replacement to supply its first proof, even when another declaration proves the same statement.

A replacement can also correct a defective argument or simplify a sound one. If you can’t preserve [the guarantees below](#what-must-survive), offer the new proof separately.

Check which files the root module imported when the instance began. Every canon module it imported, directly or indirectly, must remain byte for byte unchanged. Trace those imports in the instance’s first commit if you’re unsure which modules are protected. If you have a new Lean proof of a theorem in a protected module, put it under a separate name in a new module. You can still replace the proof of the root itself.

### What goes in a replacement

As a peer, use `replace` to give an existing theorem its first proof or to change its proof. Even an edit confined to the wording under `## Proof` needs a replacement. So does adding, changing or removing `proves` or `refutes`. These changes affect what a reviewer has to judge, even when the Lean declaration stays identical.

1. Start from `view <element> --part source`. Copy the whole declaration, including the doc comment and attributes, into its own file under `replace/` and put the new proof there. Write the name as it appears inside the existing namespace. Preserve the statement, including binder names.
2. List the full declaration name once in `change.json` under `replace`, with the path in `file`. Add `imports` if the existing module needs new imports. Check the effect on that module and every module that imports it. A cycle, a change in how Lean interprets a declaration or a tactic that now uses a different lemma can rule out this placement.
3. Make the Lean proof and written record agree. Supply the full revised record unless the existing one already describes the proposed proof exactly. If the new written argument uses different premises, change the Lean body to name them too.
4. If the work adds a new approach or takes an earlier one further, record it under the statement it addresses. If review declines the replacement, the entry can still tell later readers what was tried. Use distinct evidence paths for any files they will need.

### Correcting the premises of a written proof

A settled statement can receive a corrected **written** proof. If the written proof uses premises missing from an unfinished Lean body, list the declaration in `replace` and supply the complete declaration with a `have` for each premise before `sorry`. Keep the record if it already gives the argument accurately. Apply the settlement checks below to the premises you now name.

Naming an open premise can reveal that the original proof never justified settlement. Identify the defect and its evidence in the change description for review, even if the replacement cannot go in.

### What must survive

A replacement can affect both the Lean proofs that name this declaration and the standing of the statement it proves. Check both. Another proof may still settle the statement without helping a Lean proof that calls the declaration you’re changing.

**Every formal declaration must stay formal.** If a declaration has a complete Lean proof that uses only the allowed axioms, its replacement must too. This applies even if the reviewer withheld acceptance or another declaration proves the same statement formally. Replacing the proof with one ending in `sorry` would introduce `sorryAx` into every proof that uses this declaration. Preparation checks for losses throughout the library, including in theorems you didn’t edit.

**Preserve settlement and formal settlement.** One accepted proof with settled premises can settle a statement. For formal settlement that same proof must also be formal. An accepted written proof with settled premises and a formal proof held for improvement give settlement alone.

#### Which replacements have to preserve settlement?

For each affected statement, use `view <element>` on the statement’s own declaration to find its proofs. Identify which proofs settle it now and which of those settle it formally. As a peer, consider all the replacements you propose. As a reviewer, consider the ones you select for installation.

- If you would replace every proof that settles the statement, apply the requirements below to each of those replacements.
- If the statement is formally settled, check separately whether you would replace every proof that settles it formally. If so, apply the requirements to each of those replacements too. A written proof left in place can preserve settlement while formal settlement is lost.

#### Check the support for each of those replacements

- To replace a formal proof, supply another formal proof. Otherwise you can supply a complete Lean proof or a written argument under `## Proof`. For a proof available only in writing, name the actual premises in Lean and end in `sorry`.
- Each existing canon statement the new proof uses must already be settled independently of the proof being replaced. Offering a proof of an open premise in the same candidate doesn’t satisfy this check.
- If the replacement relies on a theorem added in this candidate, supply a proof of that theorem too. Follow the argument through any other new theorems it uses. At each step, existing premises must meet the same independence requirement.
- The reviewer must confirm and accept the replacement and every added theorem it relies on. A hold on a helper can prevent installation of the replacement even if the reviewer accepts the deduction itself. The new helper can still enter the canon with its own verdict.

#### Check all the replacements together

An alternative left in place may rely indirectly on a proof you intend to remove. Trace its support through the full set of changes.

Suppose independent arguments settle `A` and `B`. You propose to derive `A` from `B` and `B` from `A`. Either replacement alone could rely on the other statement’s old proof. Installing both removes both starting points. Unless some independent route still settles the statements, the pair fails the combined check. Keep a supporting proof or add a separate route.

When a peer runs `commands.check`, the command assumes the reviewer will accept every proposed proof and checks the replacements together. When a reviewer runs it, the command uses the actual verdicts and the replacements selected. At publication, the runner checks the replacements it can still install against the canon as it stands then. A later finding can withdraw support independently of these checks.

### Another proof or a refutation

To offer a separate proof, add a declaration with the same statement in a new module. Use `proves` in the new record to name the original declaration.

```markdown
---
weight: unit
short: unimodality from the diagonal bound
proves: Parking.unimodal
---
```

Copy the original binders and type. Lean checks that the propositions are identical up to binder names. A proof of equivalence alone won’t pass that check. The original proof stays in place, and review judges the new declaration as an addition.

For a refutation, use `refutes` instead of `proves` and state the negation of the entire proposition. For `theorem root (n : Nat) : P n` the negation is `¬ (∀ n : Nat, P n)`. If the natural result is the existence of a counterexample, state that result and derive the exact negation from it.

For a stronger theorem that implies an existing statement, put the stronger theorem under a new name. You can derive the old statement from it and offer the derivation as a replacement or a separate proof. To replace a proof needed for settlement, prove the stronger theorem in the same candidate if you’re adding it there. A written proof of the stronger theorem cannot support a formal replacement.

## Written texts

Use [Records](records.md) for headings, header fields, weight and the content of each text. To revise a text, supply the complete new version. The runner records differences from earlier versions in the history.

- **Record.** You can correct an explanation, description or weight without listing the declaration in `replace`. Keep the proof and its relationship to other statements unchanged for such an edit.
- **Approach.** Use `approaches/<Name>/<id>.md` under the statement's own name, even when you developed another proof under a separate name. Keep the ID to revise an approach. For a new one choose a distinctive unused ID. Settlement does not remove these entries.
- **Question account.** Use `questions/<id>.md` for an existing question. Check the surviving ID after a merge with `question <id>`. Preserve useful material from earlier accounts. If two proposed accounts now address the same question, combine them under the surviving ID before submission. Check any resolution against that question and the combined account. Separate files can overwrite each other at publication. For `q0`, a peer puts the findings in the change description instead.

Read any existing `## Review` section when revising an approach or account, then omit that section from the candidate. Even a line reading `## Review` in a code block can be read as the boundary. Review supplies the new commentary, if any, and the runner appends it at publication.

### Evidence and sources

Run calculations in `work/`. Copy the code, inputs and outputs needed for reproduction into `evidence/<Name>/`. Refer to them from the record by paths from the canon root, such as `evidence/Small/root/table.csv`. Give library versions and make the scripts usable without the session folder. Keep unrelated files out. Preparation removes Python's `__pycache__` directories.

Choose a fresh, distinctive file name for new evidence. A file at the same path can overwrite existing evidence without leaving a copy in the element's history. If review declines a proof replacement or publication defers the proof or record, the runner protects existing files for that declaration. The runner can still install new evidence files when it publishes only part of a candidate. Check that the record and any approach entry will point to the right evidence even if the old proof stays.

Add BibTeX entries to `bibliography.bib`, starting each entry with `@` at the beginning of a line. Check keys first. An existing key keeps its original entry. Use the record header’s `source` only for the work that supplies the result itself. Cite a work that poses the problem by its bracketed key under `## Literature`. Follow [Literature](literature.md) for source checks and the argument needed to apply a result.

### Questions and resolutions

For a new question, supply exactly `id`, `statement` and `grounds` in `questions`. Start its ID with your current peer session ID and a hyphen, then add a nonempty label of ASCII letters, digits, underscores or hyphens. Use distinct IDs that do not name existing questions or aliases. When continuing another peer's work, update proposal prefixes to your session ID.

For each resolution, add an entry to `resolutions`. Give the proposal its own distinct `id` and use `question` for the ID of the existing question it answers. Supply the account that answers that question in the same candidate. Resolution IDs and approach IDs use the same characters as question labels and start with a letter or digit.

Never propose a resolution for `q0`. Only formal settlement of the root or its negation resolves it.

### Reports about the index

If an existing description failed to lead you or the producer to an element, write `descriptions/reports.json`. Give the reader’s original purpose in the terms they used at the time. A name learned only after finding the result could hide the reason they missed it. Omit this file if there is nothing to report.

```json
[
  {"description": "Small.Bounds", "element": "Small.lower", "purpose": "A lower bound for sums of odd numbers"}
]
```

Each object has exactly these three nonempty strings. When you prepare the candidate, the canon must already contain the element and the folder or module you name. The reviewer can report on a new module in the assessment. The runner also keeps index reports for organizers when review excludes a candidate.

## The blind descent test

The blind descent test asks an independent reader where they would look for a result. You describe what they need to find. They see the names and descriptions at one level of the proposed index and tell you which items they would open. They don’t see the contents or know which item you expect them to choose.

As a peer, supply a module line for each new module. For `Small.Step` write `descriptions/modules/Small/Step.md`. Leave all other index descriptions to the organizer. An organizer tests every module line and folder description submitted, including unchanged texts offered for confirmation. Follow [Records](records.md) to choose purposes for the test.

Describe the need using the terms and names a researcher could already know from the canon. Give the destination in `target` and leave it out of the question. In this example the researcher knows the definition of `Small.oddSum` and wants a recurrence.

Write `descriptions/purposes.json` as a nonempty array of objects with exactly `target` and `purpose`. Give each module line at least one purpose and each folder description at least three distinct purposes. If a module and folder share a name, distinguish them with ` (module)` and ` (folder)` after the name.

```json
[
  {"target": "Small.Step", "purpose": "How does Small.oddSum n, the sum of the first n positive odd numbers, change when I add the next term?"}
]
```

Replace `<command>` in `commands.canon` with `descent-test`. Leave the session path last. Allow time for the reader to respond, just as you would for a [canon search](canon.md). If the shell stops waiting, the same command can retrieve the result.

The command prints the reader’s choices and records them under `opened` in `descriptions/tests.json`. Check the outcome for each purpose.

- **Passed.** The reader included the target among its choices for that purpose. Check for other needs the description might miss.
- **Failed.** The reader did not choose the target. An empty list of choices also counts as a failure. Compare the purpose with the target's description and those of any items the reader chose instead. Improve the description or correct an unfair purpose and run the test again. A failed purpose or command error gives exit code 1.
- **Unavailable.** The command received no usable answer for that purpose. If the problem looks temporary, retry once it clears. Preparation accepts a recorded unavailable result. If no purpose failed, the command can exit with 0 even when some were never tested. A description with no passing result is marked untested at publication and appears in `index --due`.

Repeat the test whenever you change a description, a purpose or the choices a reader will see. If you take over a candidate with descriptions in a new session, repeat the test there too. Preparation checks the receipt against this session and the current text. Do not edit the receipt.

## Preparing the candidate

Preparation compares your files with the canon as it stands when you run the command. If you drafted an edit from an older copy, the check can pass even though your draft would undo a recent correction. Before each preparation, run `commands.updates`. Read any intervening publications and compare the proofs, records, approach entries and accounts you plan to replace with their current versions. Preserve the qualifications and review observations that still matter.

If comparing plans or sharing evidence could help resolve a conflict, contact the other researcher through `commands.message` as [Tools](tools.md) describes. Identify the versions, the proposed edits and what each depends on. Check any agreement against what actually appears in the canon. If nobody can act on a message now, make the proposal accurate on the evidence available and explain what the next reader still needs to check.

**For organizers**, check the current sources for every module you are rewriting or deleting. For each retirement compare both declarations and both records before and after preparation. Check all retirements together. An alternative that currently settles its statement can itself rely on a proof you plan to displace. Both `commands.check` and the runner at publication test whether the remaining proofs still settle the statements. [Organizer output](organizer-output.md) explains which changes the runner can detect and what you have to check yourself.

For any organizer change, put `change.json` and its files in `output/` **before** you write `organization.json`. If an earlier session completed the examination, the host can accept the decision alone and end your session before you add the change. Prepare once both files are in place. Skip preparation if you intend to submit only a decision.

### Run preparation and inspect the result

Run `commands.prepare` after testing descriptions. Use the supplied array as it stands, or append `--expect-mb <MiB>` for the probable peak private memory of the largest single compile. Allow for `DoMathExtract` when the build needs it. [Lean](lean.md) explains how to estimate memory. The default comes from `settings.lean.calibration_expect_mb`.

The command checks the files and descriptions and matches records to declarations. For a Lean change, it applies the proposal to a copy of the library and builds through the broker. It checks for changes to existing statements and loss of formal guarantees, including in modules that import the changed ones. It also checks claims that one declaration states the same proposition as another or its negation.

A revised explanation or question account alone needs no build. Changing a written proof triggers a build through `replace` even when the Lean text is identical. You still need to check whether the prose is faithful and the Lean body names every premise the argument uses.

| Result | What to do |
|---|---|
| Exit 0 and `ok: true` | Inspect the summary and receipt before relying on them. |
| Exit 1 | Read `errors` or the command's `error`. Check the build ID and compiler diagnostics if a build ran. Correct the cause and run again. |
| Exit 124 and `waiting: true` | The optional `--timeout <seconds>` elapsed. The build continues. Repeat the command to collect the result. |

Unless you set a timeout, the command waits for the result. Allow for a long wait, as you would for a search. A repeat can reuse a running or completed build for unchanged inputs, including a compiler rejection. If a compile never finished, a new build may be necessary.

After a change to the Lean environment, check the build ID and compare the build’s `environment_key` with the broker’s current `status` as [Lean](lean.md) describes. Repeating the command can return an earlier build. Report any mismatch or uncertainty about the environment in which the check ran.

### Compare the result with what you meant to submit

Read the command’s result before relying on `output/prepared.json`. A timeout can leave a receipt from an earlier run in that file.

Compare `added`, `replaced` and `records` with the changes you intended. For a peer’s candidate, the reviewer gives a verdict on every element in `added` and `replaced`. A helper you expected to be public may be missing.

Look up each added or replaced theorem under `entries` in `output/prepared.json`. Check its `axioms`. The `uses` list can include definitions as well as theorems. Compare the theorems there with the premises of the argument. If a written proof relies on a premise missing from `uses`, check how the Lean body refers to it.

On success, look under `replaced_texts` in the printed summary. It lists the approach entries and question accounts that would replace existing texts. It omits records. If an entry or account you thought was new appears there, read the existing text with `view <statement> --approach <id>` or `question <id>`. Combine the work, or choose another ID for a genuinely different approach. Organizers also check `open_reports` where present, as [Organizer output](organizer-output.md) explains.

After any edit, addition or removal, repeat the applicable tests and prepare again. Never edit the receipt. The separate `end-decision.json` that answers a runner request does not affect it. Recheck the current versions before each run.

Once the proposal is substantially complete, follow [Examinations](examinations.md). Check the findings, correct the work and repeat preparation after any change. Before finishing, run `commands.check`. It checks the output contract, including preparation, the peer's settlement obligations and the required examination report. Correct any errors and check again.

## What publication can change

A reviewer judges the frozen copy. Later edits to the peer’s files cannot change it. The reviewer can select the candidate for publication while declining a replacement. In that case the proposed proof and its revised record stay out. The existing verdict continues to apply unless a finding changes it or another publication replaces the proof. Readers can still learn from an approach entry.

A review or an organizer's decision can wait in the publication queue after the session ends. A session marked `publishing` has finished its work. A message cannot amend the queued files. Even after the last check by a researcher, an earlier publication can change what the runner can safely install.

At publication the runner compares the current canon with the versions recorded during preparation. For a proof, this comparison covers the Lean declaration, the written proof and any `proves` or `refutes` field in the record. Records, approach entries and question accounts can also conflict, including when another publication filled a previously empty location. An organizer may have retired a proof or merged a question.

When a peer’s candidate conflicts with an intervening publication, the runner tries to install the parts that can still go ahead.

- The runner defers a replacement and its record together if either conflicts. Replacements in the same module stay together, along with approach entries on the affected statements.
- Deferring a question account also defers its proposed resolution. If the account alone conflicts, independent modules may still enter.
- If the remaining replacements fail the combined settlement checks, the runner defers them all. It can defer the entire candidate if module names collide or nothing can be published separately.

A peer reconciles the deferred work with the current canon. That peer receives the prior review and any requested repairs. The reconciliation gets a full new review. Work already published keeps its judgments.

A build failure or another failed publication check can instead send the work back to a replacement peer in the same pipeline. That peer receives the source work, the candidate that failed, its review and the reason for failure. The new candidate gets its own review. An organizer’s change that fails at publication goes back as a whole to a replacement organizer.

### Checking what entered

When you see a related publication or inherit work that depends on one, check what the runner actually installed. Use `commands.updates` and open the affected proofs, records and questions. For a reviewed change, read `log <change>` and compare the files in `knowledge/changes/<change>/`.

- `change.json` can still list a replacement the reviewer declined. After partial publication the manifest omits deferred replacements and resolutions.
- `assessment.json` can include judgments on deferred work. Both the change description and the reviewer’s `contribution` can describe the entire proposal.
- `applied.json` shows which changes took effect. For a partial publication, follow `withheld.pipeline` to the reconciliation. A proposal deferred in full has no published change ID. The peer assigned the reconciliation can find the original materials through `conflicts.json` as the peer guide describes.

Check each claim against what entered the canon. If the runner deferred a proof that an account credits with answering a question, does the published argument still support the answer?

After a merge, compare the surviving question, its current account and the reasons for any resolutions. Use `question <id> --history` for earlier texts. If the runner wrote several accounts to the same file in one publication, only the last remains visible in the current view. The history can omit an earlier version too. Check the frozen candidate for the original texts and the assessment for the comments on each submitted path.

Correct your own work and send the evidence to active sessions that need it. Even after you coordinate, another publication can change which parts the runner installs together.

If your assignment calls for the full proposal behind a publication, find `review_session` in `provenance.json`. Open `sessions/<review_session>/input.json` in the instance and follow `task.candidate`. If the runner had to restore a damaged candidate, the reviewer may have used a recovered copy while the damaged files remained in `candidate/`.

When tracing a proof, read both its source and its record. In `view <element> --part history`, lines marked `-` belong to the text installed at that revision and lines marked `+` to the earlier version. A correction to a written proof can leave no difference in Lean at all.

## A small candidate

A single candidate can combine a complete Lean proof with a written proof that uses it. In this example `Small.oddSum n` is the sum of the first `n` positive odd numbers. The root `Small.root` states that this sum is `n²` and has no proof yet.

Adding one term increases the sum by `2n + 1`. The peer proves this recurrence in Lean and uses it in the induction step. The root’s record gives the full induction in writing. Follow the recurrence from the new module into the replacement declaration, then compare the axioms reported for the two proofs.

```text
output/
  change.json
  lean/Small/Step.lean
  replace/root.lean
  records/Small/oddSum_succ.md
  records/Small/root.md
  descriptions/modules/Small/Step.md
  descriptions/purposes.json
  descriptions/tests.json
  prepared.json
  approaches/Small/root/induction.md
```

The manifest `change.json` identifies the replacement and the module it needs to import.

```json
{
  "title": "The sum of the first n odd numbers by induction",
  "description": "The attempt proved the identity by induction. I checked the argument and supplied the Lean theorem Small.oddSum_succ for the recurrence it uses. The induction is complete in writing. Its Lean proof remains open.",
  "replace": [{"declaration": "Small.root", "file": "replace/root.lean", "imports": ["Small.Step"]}]
}
```

The definition of `Small.oddSum` starts at zero and adds the next odd number at each step. Unfolding it gives the recurrence in `lean/Small/Step.lean`.

```lean
module

public import Small.Defs

@[expose] public section

namespace Small

/-- Adding the next odd number. -/
theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by
  rfl

end Small
```

In `replace/root.lean`, the peer keeps the original statement and names the recurrence in the proof body. This tells the runner that the induction depends on `Small.oddSum_succ`. The final `sorry` leaves the Lean proof unfinished.

```lean
/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  have step := oddSum_succ
  sorry
```

The helper has its own record in `records/Small/oddSum_succ.md`.

```markdown
---
weight: step
short: next odd number
---
## Description

The sum of the first $n+1$ positive odd numbers exceeds the sum of the first $n$ by $2n+1$.

## Statement

For every natural number $n$, the sum of the first $n+1$ positive odd numbers equals the sum of the first $n$ positive odd numbers plus $2n+1$.

## Proof

By the recursive definition of `Small.oddSum`, its value at $n+1$ is
its value at $n$ plus $2n+1$. Unfolding that definition gives the
stated equality directly.
```

The replacement record in `records/Small/root.md` gives the induction.

```markdown
---
weight: unit
short: odd numbers sum to a square
---
## Description

The first $n$ positive odd numbers sum to $n^2$.

## Statement

For every natural number $n$, $1 + 3 + \dots + (2n - 1) = n^2$, with the empty sum understood to be zero.

## Proof

By induction on $n$. For $n = 0$ the sum is empty and both sides are $0$. Suppose the sum of the first $k$ odd numbers is $k^2$. By `Small.oddSum_succ` the sum of the first $k + 1$ is $k^2 + (2k + 1) = (k + 1)^2$.
```

The module line goes in `descriptions/modules/Small/Step.md`.

```text
The sum of the first n positive odd numbers increases by 2n + 1 when the next term is added.
```

The peer writes `descriptions/purposes.json` and runs `descent-test` to generate `descriptions/tests.json`.

```json
[
  {"target": "Small.Step", "purpose": "How does Small.oddSum n, the sum of the first n positive odd numbers, change when I add the next term?"}
]
```

The entry in `approaches/Small/root/induction.md` preserves the next step.

```markdown
---
title: Induction on the number of terms
sessions: <ID of the producing session>, <your session ID>
---
## Idea

Compare the sum for n + 1 with the sum for n.

## Established

`Small.oddSum_succ`
`Small.root`

## Where it stops

The written induction proves the identity for every natural number, including zero. We formalized the recurrence but haven’t tried to formalize the induction. The Lean proof still needs the base case and the induction step, including the calculation $k^2 + (2k + 1) = (k + 1)^2$.
```

A successful `commands.prepare` writes `prepared.json` and prints a summary like this.

```json
{
  "ok": true,
  "build": "b3f0…",
  "added": ["Small.oddSum_succ"],
  "replaced": ["Small.root"],
  "records": ["Small.oddSum_succ", "Small.root"],
  "errors": [],
  "axioms": {"Small.oddSum_succ": [], "Small.root": ["sorryAx"]},
  "replaced_texts": []
}
```

The reviewer judges the recurrence and the root’s first proof separately. If the reviewer confirms and accepts both and the runner installs them, the written induction settles the root because its only canon premise, the recurrence, is settled. Lean reports no axioms for the recurrence but reports `sorryAx` for the root. A formalizer still needs to supply the induction in Lean.
