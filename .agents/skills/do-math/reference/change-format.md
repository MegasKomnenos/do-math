# The candidate change

A candidate contains the material proposed for publication in the canon. Its **manifest** (`change.json`) identifies changes the runner can’t infer from the files alone, such as which proofs to replace. Before submission, `commands.prepare` checks the proposal against the current canon and writes a **preparation receipt** (`prepared.json`).

The receipt identifies the versions of the proofs and texts you propose to replace. The runner can then detect changes made after preparation. If you started from an older draft, check for changes that arrived before preparation too.

**As a peer**, assemble the candidate in `output/`. Start by comparing the contribution with the current declarations, records and question accounts. Decide which results to add, which proofs to replace and what to preserve alongside them. Test the descriptions of new modules and prepare the whole candidate. Even a contribution that adds only an explanation to the log needs a manifest and preparation.

**As a reviewer**, use this guide to check what the frozen candidate would change and what it would preserve. Leave preparation to the author. [Review output](review-output.md) explains how to record your judgments and when to run `commands.verify` on a candidate with a complete Lean proof.

**As an organizer**, start with [Organizer output](organizer-output.md). You can submit a decision in `organization.json` alone. If you also propose edits to the canon, use the file formats, description tests and [preparation procedure](#preparing-the-candidate) below. After checks and an advisory examination, your proposal goes to publication without official review.

## Where the organizer’s authority differs

Among research sessions, only the organizer writes the account of `q0`, maintains existing module lines and folder descriptions, and merges questions. Peers can report misleading descriptions, propose new questions and propose resolutions for narrower questions.

An organizer can rearrange modules, make reusable private lemmas public and prove that two formulations agree. If the organizer uses such an agreement to derive a result directly in Lean, the derivation goes under a separate name. Newly public theorems need records and complete Lean proofs using only the allowed axioms.

An organizer can use `replace` only to redirect permitted references. To **retire** an alternative proof, the organizer moves it intact to the statement’s own name, preserving its status and supporting record. New research claims and changes of argument outside these permissions require a peer and official review.

## A peer's files

Put the manifest and the files your contribution needs in `output/`. Omit unused folders and use ordinary files and folders without filesystem links. Keep notes and working copies in `work/`. The commands that test descriptions and prepare the candidate write their own results to `output/`.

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
  bibliography.bib                   new sources and corrected entries
  prepared.json                      written by commands.prepare
```

Follow the [canon’s path conventions](canon.md#files-in-the-instance). The module name determines the path of a Lean file. The declaration name determines the path of its record. For example, the record for `Small.root` is `records/Small/root.md`. Use forward slashes for relative paths in JSON and keep those paths within the folder containing the manifest.

### The manifest

In `change.json`, provide nonempty text for `title` and `description`. These fields introduce the work in the log. Make clear which conclusions depend on a proposed edit, since the runner may publish only part of the candidate.

Use `replace` for proofs you supply under existing names. Use `replace_bibliography` for the keys of published bibliography entries you correct. Put new questions in `questions` and proposed resolutions of existing questions in `resolutions`. Omit unused arrays and add no other keys. The runner identifies the rest of the work by its location in the candidate.

```json
{
  "title": "A short name for the contribution",
  "description": "What the producer established, what you added and what remains open.",
  "replace": [
    {"declaration": "Small.root", "file": "replace/root.lean", "imports": ["Small.Step"]}
  ],
  "replace_bibliography": ["Example2003"],
  "questions": [
    {"id": "<peer session ID>-bounds", "statement": "What needs explaining?", "grounds": "Why look here?"}
  ],
  "resolutions": [
    {"id": "upper", "question": "<existing question ID>"}
  ]
}
```

### New elements

Add declarations in new modules. Choose names the canon has never used. A retired name still identifies the earlier argument in the history and in approach entries. For example, `lean/Small/Step.lean` supplies the module `Small.Step`. Avoid names that differ only in case, since their records can collide.

Include a record for every new public element. A private helper used only to break up one proof needs no separate record. Make reusable mathematics public. Follow the [module conventions](canon.md#adding-mathematics-to-the-library) and the [restrictions on code that runs during compilation](lean.md#keep-kernel-checking-in-force).

As a peer, keep every existing public declaration’s name and statement intact. To correct a definition, add a new one and explain how the two relate. A stronger or corrected statement needs a new name too. If it implies the old one, consider deriving the old statement from it so existing proofs can use the improvement.

## Replacing a proof

A replacement puts a new proof under an existing declaration’s name. Researchers who use that name will get the new proof. The old one stays in the history. If both arguments are worth keeping, add [another proof under its own name](#another-proof-or-a-refutation). Each proof will then have its own premises and verdict. You can propose either change regardless of which statements appear in your board entry.

Before interpreting a Lean body that ends in `sorry`, read the current record. A written proof there may already be the only argument that settles the statement. If the declaration has neither a written proof nor a complete Lean proof, you can use a replacement to supply its first proof, even if another declaration proves the same statement.

A replacement can also correct a defective argument or simplify a sound one. If you can’t preserve [the guarantees below](#what-must-survive), offer the new proof separately.

Check the protected modules in `index --proofs`. Leave those files unchanged. For a theorem there, offer a new Lean proof [under a separate name](#another-proof-or-a-refutation). You can replace the proof of the root itself.

### What goes in a replacement

As a peer, use `replace` to give an existing theorem its first proof or to change its proof. Even an edit confined to the wording under `## Proof` needs a replacement. So does adding, changing or removing `proves` or `refutes`. These changes affect what the reviewer has to judge, even when the Lean declaration stays the same.

1. Start with `view <element> --part source`. Copy the entire declaration, including its doc comment and attributes, into a file of its own under `replace/`. Put the new proof there. Write the name as it appears inside the existing namespace. Preserve the statement, including binder names.
2. List the full declaration name once under `replace` in `change.json`. Give the path in `file` and add `imports` if the existing module needs new imports. Check that module and every module that imports it. If an import would create a cycle, change how Lean interprets a declaration or cause an existing tactic to use a different lemma, consider a separate proof in a new module.
3. Make the Lean proof and written record agree. Supply the full revised record unless the existing record already describes the proposed proof exactly. If the new written argument uses different premises, change the Lean body to name them too.
4. If the work adds a new approach or takes an earlier one further, record it under the statement it addresses. Even if the reviewer declines the replacement, the entry can tell later readers what was tried. Use distinct paths for any evidence files they’ll need.

### Correcting the premises of a written proof

You can correct a **written** proof even if the statement is settled. If the written proof uses premises missing from an unfinished Lean body, list the declaration in `replace`. Supply the complete declaration with a `have` for each premise before `sorry`. Keep the record if it already gives the argument accurately. Apply the settlement checks below to the premises you now name.

Naming an open premise may reveal that the original proof never justified settlement. Identify the defect and give the evidence in the change description for review, even if the replacement can’t enter the canon.

### What must survive

A replacement can affect both the Lean proofs that name the declaration and the status of the statement it proves. Check both. Another proof may still settle the statement without helping a Lean proof that invokes the declaration you’re changing.

**Every formal declaration must stay formal.** If a declaration has a complete Lean proof that uses only the allowed axioms, its replacement must too. This applies even if a reviewer withheld acceptance or another declaration proves the same statement formally.

Replacing the proof with one ending in `sorry` would introduce `sorryAx` into every proof that uses this declaration. Preparation checks for losses of formal guarantees throughout the library, including in theorems you didn’t edit.

**Preserve settlement and formal settlement.** One accepted proof with settled premises can settle a statement. For formal settlement, that same proof must also be formal. An accepted written proof with settled premises and a formal proof held for improvement give settlement alone.

#### Which replacements have to preserve settlement?

For each affected statement, run `view <element>` on the statement’s own declaration to find its proofs. Identify which proofs settle the statement now and which of those settle it formally. As a peer, consider all the replacements you propose. As a reviewer, consider the ones you select for installation.

- If you would replace every proof that settles the statement, apply the requirements below to each of those replacements.
- If the statement is formally settled, check separately whether you would replace every proof that settles it formally. If so, apply the requirements to each of those replacements too. A written proof left in place can preserve settlement even if formal settlement is lost.

#### Check the support for each of those replacements

- To replace a formal proof, supply another formal proof. Otherwise, you can supply a complete Lean proof or a written argument under `## Proof`. For a proof available only in writing, name the actual premises in Lean and end with `sorry`.
- Every existing statement in the canon that the new proof uses must already be settled independently of the proof being replaced. Offering a proof of an open premise in the same candidate doesn’t satisfy this check.
- If the replacement relies on a theorem added in this candidate, supply a proof of that theorem too. Trace the argument through any other new theorems it uses. At each step, existing premises must meet the same independence requirement.
- The reviewer must confirm and accept the replacement and every added theorem it relies on. A hold on a helper can prevent the runner from installing the replacement even if the reviewer accepts the deduction itself. The new helper can still enter the canon with its own verdict.

#### Check all the replacements together

An alternative you leave in place may depend indirectly on a proof you intend to remove. Trace its support through the full set of changes.

If you change or remove `proves`, use `list --used-by <element> --deep` on the declaration whose record you’re changing. Even if another proof still settles the original statement, an argument that cites this declaration by name may lose its support. Check that those statements retain settlement and any formal settlement they had.

Suppose independent arguments settle `A` and `B`. You propose to derive `A` from `B` and `B` from `A`. Either replacement on its own could rely on the old proof of the other statement. Installing both removes both starting points. Unless an independent route still settles the statements, the pair fails the combined check. Keep a supporting proof or add a separate route.

When a peer runs `commands.check`, the command assumes the reviewer will accept every proposed proof and checks the replacements together. When a reviewer runs it, the command uses the actual verdicts and the replacements selected.

At publication, the runner checks the replacements it can still install against the canon as it stands at that point. A later finding can withdraw support independently of these checks.

### Another proof or a refutation

To offer a separate proof, add a declaration with the same statement in a new module. Use `proves` in the new record’s header to name the original declaration. Here’s an example of the header alone.

```markdown
---
weight: unit
short: unimodality from the diagonal bound
proves: Parking.unimodal
---
```

Choose a single name for the statement. Follow existing `proves` links before adding another. A chain that returns to its starting point is invalid. If `A` already refutes the root and `B` supplies another proof of the negation, keep `refutes` on `A` and put `proves: A` on `B`. If you need `B` to represent the negation, transfer the refutation to `B` in the same proposal. Check that the replacements selected for publication still preserve the link.

Copy the original binders and type. Lean checks that the propositions are identical up to binder names. A proof of equivalence alone won’t pass that check. The original proof stays in place, and the reviewer judges the new declaration as an addition.

For a refutation, use `refutes` instead of `proves` and state the negation of the entire proposition. For `theorem root (n : Nat) : P n`, the negation is `¬ (∀ n : Nat, P n)`. If your result is most naturally expressed as the existence of a counterexample, state that result and derive the exact negation from it.

Give a stronger theorem a new name. If it implies an existing statement, you can offer the derivation as a replacement or a separate proof.

If you’re adding the stronger theorem to this candidate and the replacement must preserve settlement, include the theorem’s proof too. A formal replacement requires a formal proof of the stronger theorem. If you can only state the theorem for now, keep the old proof in place. A peer can propose the replacement once the stronger theorem is settled.

## Written texts

When you revise a record, an approach entry or a question account, supply the complete new text. The runner records the differences in the history. Include only the files your proposal needs, since each one can conflict with another researcher’s edits. See [Records](records.md) for the headings, header fields, weight and content.

- **Record.** You can correct an explanation, description or weight without listing the declaration in `replace`. For such an edit, leave the proof and its relationship to other statements unchanged.
- **Approach.** Use `approaches/<Name>/<id>.md` under the statement’s own name, even if you developed another proof under a separate name. Keep the ID when revising an approach. For a new approach, choose an unused ID that differs from existing IDs by more than capitalization. Avoid Windows device names such as `aux`. The entries remain after settlement.
- **Question account.** Use `questions/<id>.md` for an existing question. After a merge, check the surviving ID with `question <id>`. If several proposed accounts now address that question, combine them under the surviving ID before submission. Preserve useful material from earlier accounts. Check each proposed resolution against the surviving question and the combined account. If the questions merge after submission but before publication, the runner defers the competing accounts and their proposed resolutions together. For `q0`, a peer puts the findings in the change description instead.

When revising an approach or account, read any existing `## Review` section, then omit it from the candidate. Even in a code block, a line reading `## Review` can be taken as the start of that section. The reviewer supplies any new commentary, and the runner appends it at publication.

### Evidence and sources

Run calculations in `work/`. Copy the code, inputs and outputs needed to reproduce them into `evidence/<Name>/`. Give the library versions and make sure the scripts work without the session folder. In the record, use paths relative to the canon root, such as `evidence/Small/root/table.csv`.

Choose a fresh, distinctive filename for each new piece of evidence. A published path can be reused only for identical bytes. For a correction, give the new file a distinct name and update every reference to it.

If the reviewer declines a proof replacement or the runner defers the proof or record, the runner protects existing files for that declaration. It can still install new evidence files in a partial publication. Check that the record and any approach entry will point to the right evidence even if the old proof stays.

Before submitting, remove unrelated files from the evidence folder. Preparation removes Python’s `__pycache__` directories, but it can leave other files that no record refers to.

Add BibTeX entries to `bibliography.bib`, starting each entry with `@` at the beginning of a line. Check the keys first. If the work already has a key, cite it directly. For another work, choose a new key. Even differences in capitalization or entry formatting can require you to resolve a conflict. Use the record header’s `source` field only for the work that supplies the result itself. Cite a work that poses the problem by its bracketed key under `## Literature`. Follow the [literature guide](literature.md) for source checks and the argument needed to apply a result.

To correct a published entry, give the complete corrected entry under the same key in `bibliography.bib` and list the key under `replace_bibliography` in `change.json`. Write the key exactly as it appears in `canon/bibliography.bib`. If the reviewer agrees, the corrected entry takes the place of the published one, and every existing citation of that key leads to it. The runner keeps the replaced entry under `canon/history/bibliography/<key>/`. The literature guide explains [when a correction is appropriate](literature.md#the-bibliography).

Preparation refuses an entry that differs from the published one unless you list its key. Two researchers may have chosen the same key for different works, and the listing tells the runner that you mean to change the entry. Preparation also refuses a listed key whose entry is identical to the published one.

### Questions and resolutions

For a new question, add an entry to `questions` with exactly three fields.

- `id` starts with your current peer session ID and a hyphen, followed by a nonempty label of ASCII letters, digits, underscores or hyphens. Check IDs for uniqueness against each other, existing questions and aliases, ignoring capitalization. If you’re continuing another peer’s work, update the prefixes to your session ID.
- `statement` identifies what researchers could explore. A question can ask for a better understanding of a phenomenon without calling for a particular theorem.
- `grounds` explains what prompted the question and why it matters to the problem.

For each resolution, add an entry to `resolutions`. Give the proposal its own distinct `id` and use `question` for the ID of the existing question it answers. Include the account that answers the question in the same candidate. Resolution IDs and approach IDs use the same characters as question labels and start with a letter or digit.

Never propose a resolution for `q0`. Only formal settlement of the root or its negation resolves it.

### Reports about the index

If an existing description failed to lead you or the producer to an element, write `descriptions/reports.json`. Give the reader’s original purpose in the terms they used at the time. A name learned only after finding the result could hide the reason they missed it. Omit this file if there’s nothing to report.

```json
[
  {"description": "Small.Bounds", "element": "Small.lower", "purpose": "A lower bound for sums of odd numbers"}
]
```

Each object must contain exactly these three nonempty strings. When you prepare the candidate, the canon must already contain the element and the folder or module you name. The reviewer can report on a new module in the assessment. The runner also keeps index reports for organizers when a reviewer excludes a candidate.

## The blind descent test

The blind descent test asks an independent reader where they would look for a result. The reader sees names and descriptions at one level of the proposed index and tells you which items they would open. They see neither the contents nor the destination you have in mind.

As a peer, supply and test a module line for each new module. For `Small.Step`, write `descriptions/modules/Small/Step.md`. Leave the other index descriptions to the organizer, even if your module is the first in a new folder. As an organizer, test every module line and folder description you submit, including unchanged texts offered for confirmation.

Follow [Records](records.md) to choose purposes for the test. Write `descriptions/purposes.json` as a nonempty array of objects, each with exactly two fields.

- `target` names the destination. If a module and folder share a name, distinguish them by appending ` (module)` and ` (folder)` to the name.
- `purpose` describes what a researcher needs using terms and names they could already know from the canon. Leave the destination out of the question.

Give each module line at least one purpose and each folder description at least three distinct purposes. In this example, the researcher knows the definition of `Small.oddSum` and wants a recurrence.

```json
[
  {"target": "Small.Step", "purpose": "How does Small.oddSum n, the sum of the first n positive odd numbers, change when I add the next term?"}
]
```

Replace `<command>` in `commands.canon` with `descent-test`. Keep the session path last. Allow time for the reader to respond, just as you would for a [canon search](canon.md). If the shell stops waiting, you can use the same command to retrieve the result.

The command prints the reader’s choices and records them under `opened` in `descriptions/tests.json`. Check the outcome for each purpose.

- **Passed.** The reader included the target among their choices for that purpose. Check for other needs the description might miss.
- **Failed.** The reader didn’t choose the target. An empty list of choices also counts as a failure. Compare the purpose with the target’s description and the descriptions of any items the reader chose instead. Improve the description or correct an unfair purpose, then run the test again. A failed purpose or command error gives exit code 1.
- **Unavailable.** The command received no usable answer for that purpose. If the problem looks temporary, retry once it clears. Preparation accepts a recorded unavailable result. If no purpose failed, the command can exit with code 0 even if some purposes were never tested. At publication, a description with no passing result is marked untested and appears in `index --due`.

Repeat the test whenever you change a description, a purpose or the choices a reader will see. If you take over a candidate with descriptions in a new session, repeat the test there too. Preparation checks the receipt against this session and the current text. Do not edit the receipt.

## Preparing the candidate

Preparation compares your files with the canon as it stands when you run the command. If you drafted an edit from an older copy, the check can pass even if your draft would undo a recent correction.

Before each preparation, run `commands.updates`. Read any intervening publications. Compare the proofs, records, approach entries, accounts and bibliography entries you plan to replace with their current versions. Preserve the qualifications and review observations that still matter.

If comparing plans or sharing evidence could help resolve a conflict, contact the other researcher through `commands.message` as described in the [tools guide](tools.md). Identify the versions, the proposed edits and what each depends on. Check any agreement against what actually appears in the canon. If nobody can act on a message now, base the proposal on the available evidence and explain what the next reader still needs to check.

**As an organizer**, follow [the submission order](organizer-output.md#what-to-submit) before placing files in `output/`. If you propose a change, put `change.json` and its files there before `organization.json`. Check [rewrites and deletions](organizer-output.md#changes-to-the-lean-library) against current sources and [all retirements together](organizer-output.md#retiring-a-separate-proof), comparing both declarations and both records before and after preparation.

### Run preparation and inspect the result

After testing descriptions, run `commands.prepare`. Use the supplied array as it stands, or append `--expect-mb <MiB>` to specify the probable peak private memory use of the largest single compilation. Allow for `DoMathExtract` if the build needs it. The [Lean guide](lean.md) explains how to estimate memory. The default comes from `settings.lean.calibration_expect_mb`.

The command checks the files and descriptions and matches records to declarations. A problem with a module or folder description can stop preparation before a build begins.

For a Lean change, the command applies the proposal to a copy of the library and builds it through the broker. It checks that existing statements stay fixed and that formal proofs stay formal, including in modules that import the changed ones. It also checks any claim that a declaration states the same proposition as another or its negation.

If preparation reports a change to [dependencies a peer must preserve](lean.md#can-you-replace-an-existing-proof), trace the new imports into the affected file. Even `simp` inside a definition can select a different lemma and change the premises of proofs that use the definition. For an organizer’s proposal, check the [permitted changes to references](organizer-output.md#moving-declarations-and-redirecting-references).

Revising an explanation or question account alone requires no build. Changing a written proof triggers a build through `replace` even if the Lean text is identical. You still need to check that the prose is faithful and the Lean body names every premise the argument uses.

| Result | What to do |
|---|---|
| Exit 0 and `ok: true` | Inspect the summary and receipt before relying on them. |
| Exit 1 | Read `errors` or the command’s `error`. If a build ran, check its ID and the compiler diagnostics. Correct the cause and rerun the command. |
| Exit 124 and `waiting: true` | The optional `--timeout <seconds>` elapsed. The build continues. Repeat the command to collect the result. |

Unless you set a timeout, the command waits for the result. Allow for a long wait, as you would for a search. If the inputs haven’t changed, running the command again can reuse a running or completed build, even one the compiler rejected. If compilation never finished, you may need a new build.

After a change to the Lean environment, check the build ID. Repeating the command can return an earlier build. Follow the [Lean guide](lean.md) to compare the build’s `environment_key` and `version` with the corresponding fields in the current broker’s `status` report. Report any mismatch or uncertainty about the environment in which the check ran.

### Compare the result with what you meant to submit

Read the command’s result before relying on `output/prepared.json`. A timeout can leave a receipt from an earlier run in that file.

Compare `added`, `replaced` and `records` with the changes you intended to submit. For a peer’s candidate, the reviewer gives a verdict on every element in `added` and `replaced`. Look for omissions, such as a helper you expected to be public.

If `matching_statements` lists a new theorem alongside another declaration, Lean found the same proposition under separate names. Compare the arguments and their premises. Reuse an existing result where it suffices. As a peer, consider [supplying the missing proof](#replacing-a-proof) under the existing name or recording a distinct route with [`proves`](#another-proof-or-a-refutation). A match alone leaves the statements separate.

A `match_check_failed` value identifies a failed comparison build. Check its diagnostics and search for related work yourself. Even a successful comparison can miss equivalent formulations.

Look up each added or replaced theorem under `entries` in `output/prepared.json`. Check its `axioms` and compare `premises` with the argument. If a premise is missing, trace the references in `uses` and check how the Lean body names it.

On success, look under `replaced_texts` in the printed summary. It lists the approach entries and question accounts that would replace existing texts. It omits records.

If an entry or account you thought was new appears there, read the existing text with `view <statement> --approach <id>` or `question <id>`. Combine the work, or choose another ID for a genuinely different approach. Organizers also check `open_reports` where present, as [Organizer output](organizer-output.md) explains.

If you listed keys under `replace_bibliography`, the summary names them under `replaced_bibliography`. In `output/prepared.json`, `bibliography_bases` gives the published entry for each key as it stood at preparation. Compare it with your corrected entry and check that the two differ only where you meant to correct.

After any edit, addition or removal, repeat the applicable tests and prepare again. Never edit the receipt. The separate `end-decision.json` that answers a runner request doesn’t affect it. Recheck the current versions before each run.

Once the proposal is substantially complete, follow [Examinations](examinations.md). Check the findings, correct the work and repeat preparation after any change.

Before finishing, run `commands.check`. It checks the output requirements, including preparation, the peer’s obligations to preserve settlement and the required examination report. Correct any errors and check again.

## What publication can change

The reviewer judges a frozen copy. Later edits to the peer’s files can’t change it. The reviewer can select the candidate for publication while declining a replacement. In that case, the proposed proof and its revised record stay out of the canon. The existing verdict continues to apply unless a finding changes it or another publication replaces the proof. Readers can still learn from an approach entry.

The reviewer also decides for each key under `replace_bibliography` whether the corrected entry replaces the published one. If the reviewer keeps the published entry, citations of that key in your candidate lead to that entry.

A review or an organizer’s decision may wait in the publication queue after the session ends. A session marked `publishing` has finished its work. A message can’t change the queued files. Another publication can change the canon after your last check and affect what the runner can safely install.

At publication, the runner compares the current canon with the versions recorded during preparation. For a proof, it compares the Lean declaration, the written proof and any `proves` or `refutes` field in the record. Records, approach entries and question accounts can also conflict, including when another publication filled a previously empty location. An organizer may have retired a proof or merged a question.

A conflict over an evidence file or bibliography key sends the entire candidate to reconciliation. So does a corrected bibliography entry if another publication changed the published entry after preparation. Any part of the proposal could refer to that material. Check every use against the evidence or source that will actually be available.

For other conflicts with an intervening publication, the runner tries to install the parts it can still publish.

- If either a replacement or its record conflicts, the runner defers them together. Replacements in the same module stay together, along with approach entries on the affected statements.
- When the runner defers a question account, it also defers the proposed resolution. If only the account conflicts, independent modules may still enter the canon.
- If the remaining replacements fail the combined settlement checks, the runner defers them all. It can defer the entire candidate if module names collide or nothing can be published separately.

A peer reconciles the deferred work with the current canon. The peer receives the previous review and any requested repairs. The reconciliation gets a full new review. Work already published keeps its judgments.

A failed build or another failed publication check can instead send the work back to a replacement peer in the same pipeline. That peer receives the original work, the candidate that failed, its review and the reason for failure. The new candidate gets its own review. If an organizer’s change fails at publication, the whole change goes back to a replacement organizer.

### Checking what entered

When you see a related publication or inherit work that depends on one, check what the runner actually installed. Use `commands.updates` and open the affected proofs, records and questions. For a reviewed change, read `log <change>` and compare the files in `knowledge/changes/<change>/`.

- `change.json` may still list a replacement the reviewer declined. After partial publication, it omits deferred replacements, question proposals and resolutions. If a proposed ID was already taken, the existing question keeps it.
- `assessment.json` can include judgments on deferred work. Both the change description and the reviewer’s `contribution` can describe the entire proposal.
- `applied.json` shows which changes took effect. If the candidate listed keys under `replace_bibliography`, the `bibliography` field names the entries the runner replaced and omits those the reviewer kept. For a partial publication, follow `withheld.pipeline` to the reconciliation. A proposal deferred in full has no published change ID. The peer assigned to reconcile the work can use `conflicts.json` to find the original materials, as described in the peer guide.

Check each claim against what entered the canon. If an account credits a proof with answering a question but the runner deferred that proof, does the published argument still support the answer?

After a merge, compare the surviving question, its current account and the reasons for any resolutions. Use `question <id> --history` to read earlier published versions. For deferred accounts, compare the original texts in the frozen candidate with the comments on each submitted path under `entry_reviews` in the reviewer’s `output/assessment.json`.

Correct your own work and send the evidence to active sessions that need it. Even after you coordinate, another publication can change which parts the runner installs together.

If your assignment calls for the full proposal behind a publication, find `review_session` in `provenance.json`. Open `sessions/<review_session>/input.json` in the instance and follow `task.candidate`. If the runner had to restore a damaged candidate, the reviewer may have used a recovered copy while the damaged files remained in `candidate/`.

When tracing a proof, read both its source and its record. In `view <element> --part history`, lines marked `-` belong to the text installed at that revision. Lines marked `+` belong to the earlier version. A correction to a written proof can leave the Lean source unchanged.

## A small candidate

A single candidate can combine a complete Lean proof with a written proof that uses it. In this example, `Small.oddSum n` is the sum of the first `n` positive odd numbers. The root, `Small.root`, states that this sum is `n²`. It has no proof yet.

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

The manifest, `change.json`, identifies the replacement and the module it needs to import.

```json
{
  "title": "The sum of the first n odd numbers by induction",
  "description": "The attempt proved the identity by induction. I checked the argument and supplied the Lean theorem Small.oddSum_succ for the recurrence it uses. The induction is complete in writing. Its Lean proof remains open.",
  "replace": [{"declaration": "Small.root", "file": "replace/root.lean", "imports": ["Small.Step"]}]
}
```

The definition of `Small.oddSum` starts at zero and adds the next odd number at each step. Unfolding that definition gives the recurrence in `lean/Small/Step.lean`.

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

In `replace/root.lean`, the peer keeps the original statement. The induction needs the recurrence at every step, so `have step := oddSum_succ` names the whole theorem without supplying a particular index. The final `sorry` leaves the Lean proof unfinished.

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

The entry in `approaches/Small/root/induction.md` tells the next researcher where to resume the work.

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

On success, `commands.prepare` writes `prepared.json` and prints a summary like this.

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

The reviewer judges the recurrence and the root’s first proof separately. Suppose the reviewer confirms and accepts both and the runner installs them. The recurrence is then settled. Since it’s the only premise the induction uses from the canon, the written induction settles the root.

Lean reports no axioms for the recurrence but reports `sorryAx` for the root. A formalizer still needs to supply the induction in Lean.
