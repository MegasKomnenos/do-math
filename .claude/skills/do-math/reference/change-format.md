# The candidate change

A peer proposes a change to the canon in `output/`. The runner freezes a copy for independent review. A reviewer reads that copy to decide what should enter the canon, then the runner applies the decision to the canon as it stands at publication. A proposal can reach review intact and be published only in part.

**Organizers** use the same record formats, description tests and preparation command for a more limited purpose. Start with [Organizer output](organizer-output.md) for the permitted changes and layout. Put the title and description in `organization.json`. Add `change.json` only for a change to the canon. It can be `{}`. You can rearrange modules, expose reusable lemmas and establish agreements within the limits of that guide. Newly public theorems need records and complete Lean proofs from allowed axioms. Use `replace` only to redirect permitted references, and `retire` to move an existing alternative proof under the statement's own name. Preserve the argument and its record. A different proof or new research claim needs a peer and official review.

Among research sessions, only the organizer writes the account of `q0` and maintains existing module lines and folder descriptions. A peer can report problems with those descriptions. An organizer can merge questions and launch a subinstance through `organization.json`. Peers propose new questions and resolutions in their candidates. Both roles commission an advisory examination. An organizer's output goes directly to publication after the checks.

## A peer's files

Write only the parts you need. Every peer writes `change.json`, even for a contribution that consists entirely of an explanation in the log. Keep working copies and notes in `work/` and leave filesystem links out of the output.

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

Use the path conventions in [The canon](canon.md). For example, the record for `Small.root` is `records/Small/root.md`. Use forward slashes for relative paths in JSON and stay inside the folder containing the manifest.

### The manifest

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

Give nonempty text for `title` and `description`. These introduce the work in the log. Make the scope of each claim clear even if another part of this candidate cannot be published with it. The other three fields are optional arrays. Omit unused arrays and add no other keys. The file layout identifies everything else.

### New elements

Give new declarations new names in new modules. `lean/Small/Step.lean` declares module `Small.Step`. Include a record for every new public element. A private helper used only to divide one proof needs no separate record. Make reusable mathematics public. Use [the Lean conventions](canon.md) and check [formal acceptance](lean.md), including the restrictions on code that runs during compilation. Avoid names differing only in case, since their records can collide.

Keep existing statements and definitions fixed. A correction to a definition needs a new definition and an account of the relationship. A stronger or corrected statement takes a new name too. If it implies the old one, consider deriving the old statement from it so existing proofs can use the improvement.

## Replacing a proof

First decide what readers should have after publication. A replacement puts the new proof under the same name. The old version survives in history. Another declaration can keep two routes available to researchers, each with its own premises and verdict. No board entry prevents a peer from proposing either.

A first proof normally replaces `by sorry`. A corrected argument can replace a defective one, and a more concise proof can replace a longer one. If the existing proof is worth keeping alongside the new one, or the new one cannot meet the requirements for replacement, use a separate declaration.

### What goes in a replacement

1. Start from `view <element> --part source`. Copy the whole declaration, including the doc comment and attributes, into its own file under `replace/`. Write the name as it appears inside the existing namespace. Leave the statement, including binder names, intact. Change the proof.
2. List the full declaration name once in `change.json` under `replace`, with the path in `file`. If needed, add `imports` with the names of modules to import into the existing module. Consider their effect on every declaration there and in importing modules. An import cycle, a changed elaboration or a tactic that now uses a different canon lemma can rule out this placement.
3. Supply the full revised record if the argument changes. Leave the record in place only if it already describes exactly the proposed proof. Even if only the written proof changes, include the unchanged Lean declaration and list it in `replace`. The same applies to adding, changing or removing `proves` or `refutes`. This puts the element before review.
4. Record the approach on the statement it addresses. If review declines the replacement, a useful entry can still tell later readers what was tried. Use distinct evidence paths for any files they will need.

When the instance was created, the root module imported other canon modules. Leave those files and the canon modules they imported in turn byte for byte unchanged. A new Lean proof for a theorem there goes in a new module. This protection does not freeze the root's own proof.

### What must survive

**Formal proofs.** A theorem proved in Lean from the allowed axioms must keep that guarantee. This applies even if another declaration already proves the same statement formally. A later theorem may name this particular declaration. If its proof now ends in `sorry`, the later theorem inherits `sorryAx` through it. Preparation checks for losses throughout the library, including in theorems you did not edit.

**Settlement.** A proof settles its statement when review accepts it and all the statements it relies on are settled. A written proof can do this. A formal proof held for simplification cannot. If the statement is still unsettled, the formal guarantee above still applies, but replacing the proof does not require the statement to become settled.

For a settled statement, look at all the proofs you propose to replace together. Two questions determine which replacements face additional checks.

1. Are you removing every proof that currently settles the statement? If so, apply the checks below to the replacement for each of those proofs.
2. Does the statement have a formal proof that settles it? If so, are you removing every such proof? Apply the same checks to each replacement for those proofs, even if an accepted written proof still settles the statement.

In each case the new proof must meet these conditions.

- To replace a formal proof, supply another formal proof. Otherwise you can supply a complete Lean proof or a written argument under `## Proof`. For a proof available only in writing, name the actual premises in Lean and end in `sorry`.
- Each existing statement the new proof uses must already be settled without the proof being displaced. Offering a proof of an open premise in the same candidate does not satisfy this check.
- Each theorem the candidate adds and the new proof uses needs a proof too. Follow that requirement through the added theorems they use in turn. Their existing premises must meet the same settlement test.
- Review must confirm and accept the replacement and those added theorems before putting the replacement in place. A hold on a helper can leave the old proof in place even if the new argument is correct. The new helper can still enter with its own verdict.

Test the replacements together. Suppose independent arguments settle `A` and `B`. You propose to derive `A` from `B` and `B` from `A`. Each proposal alone could use the other's old proof. Replacing both removes both starting points. Unless some independent route still settles them, the pair fails the combined check. Keep a supporting proof or add a separate route. The peer's transport check (`commands.check`) considers the new proofs on the assumption of acceptance. The review check considers the proposed verdicts. At publication the runner checks the replacements still going in against the canon then in force.

A settled statement can receive a corrected **written** proof. In one case the argument used two lemmas but the Lean body contained only `sorry`. The peer could supply the same declaration with a `have` for each lemma before `sorry`, keeping the record if its argument was already accurate. Both lemmas were independently settled. If one had still been open, the change might have exposed a defect in the original settlement. Identify such a defect and the evidence in the change description for review, even when you cannot put the proposed correction in place.

### Another proof or a refutation

For an independent route or a proof that cannot stand in place, add a declaration in a new module with the same statement. In its record name the statement's own declaration.

```markdown
---
weight: unit
short: unimodality from the diagonal bound
proves: Parking.unimodal
---
```

Copy the original binders and type. Lean checks identity of the propositions up to binder names. Proved equivalence alone does not make them the same statement. This new element is an addition. The old proof stays, and the new declaration is available under its own verdict once published.

For a refutation, use `refutes` instead of `proves` and state the negation of the entire proposition. For `theorem root (n : Nat) : P n` the negation is `¬ (∀ n : Nat, P n)`. If the natural result is the existence of a counterexample, state that result and derive the exact negation from it.

For a stronger theorem that implies an existing statement, put the stronger theorem under a new name. The short Lean derivation of the old statement from it is a replacement or a separate proof of the old statement. If replacing a settled proof would require relying on the new theorem before it has a proof, leave the old proof in place. A candidate that proves the stronger theorem can also offer the derivation, subject to the same checks. A written proof of the stronger theorem cannot support a formal replacement.

## Written texts

Use [Records](records.md) for headings, header fields, weight and the content of each text. Supply the full text of a replacement. The history keeps the difference from the previous version.

- **Record.** You can correct an explanation, description or weight without listing the declaration in `replace`. Keep the proof and its relationship to other statements unchanged for such an edit.
- **Approach.** Use `approaches/<Name>/<id>.md` under the statement's own name, even when you developed another proof under a separate name. Keep the ID to revise an approach. For a new one choose a distinctive unused ID. Settlement does not remove these entries.
- **Question account.** Use `questions/<id>.md` for an existing question. Check the surviving ID after a merge with `question <id>`. Work from the current text and preserve useful material from the earlier accounts. Give one account per surviving question. For `q0`, a peer writes the findings in the change description instead.

Read any existing `## Review` section when revising an approach or account, then omit that section from the candidate. Even a line reading `## Review` in a code block can be read as the boundary. Review supplies the new commentary, if any, and the runner appends it at publication.

### Evidence and sources

Run calculations in `work/`. Copy the code, inputs and outputs needed for reproduction into `evidence/<Name>/`. Refer to them from the record by paths from the canon root, such as `evidence/Small/root/table.csv`. Give library versions and make the scripts usable without the session folder. Keep unrelated files out. Preparation removes Python's `__pycache__` directories.

Choose a fresh, distinctive file name for new evidence. A file at the same path can overwrite existing evidence without leaving a copy in the element's history. If review declines a proof replacement or publication defers the proof or record, the runner protects existing files for that declaration. New files can still enter with a partial publication. Check that the record and any approach entry will point to the right evidence even if the old proof stays.

Add BibTeX entries to `bibliography.bib`, starting each entry with `@` at the beginning of a line. Check keys first. An existing key keeps its original entry. Use the record header’s `source` only for the work that supplies the result itself. Cite a work that poses the problem by its bracketed key under `## Literature`. Follow [Literature](literature.md) for source checks and the argument needed to apply a result.

### Questions and resolutions

For a new question, supply exactly `id`, `statement` and `grounds` in `questions`. Start its ID with your current peer session ID and a hyphen, then add a nonempty label of ASCII letters, digits, underscores or hyphens. Use distinct IDs that do not name existing questions or aliases. When continuing another peer's work, update proposal prefixes to your session ID.

Never propose a resolution for `q0`. The runner resolves it automatically when the instance root or its negation is formally settled. For each other resolution give a distinct `id` in `resolutions` and name an existing question in `question`. Supply the account that answers it in the same candidate. Resolution IDs and approach IDs use the same characters as question labels and start with a letter or digit. A resolution ID identifies the proposal, independently of the question ID.

### Reports about the index

If an existing description failed to lead you or the producer to an element, write `descriptions/reports.json`. Use the purpose that prompted the search, before you knew where the element stood. Omit this file if there is nothing to report.

```json
[
  {"description": "Small.Bounds", "element": "Small.lower", "purpose": "A lower bound for sums of odd numbers"}
]
```

Each object has exactly these three nonempty strings. Both the folder or module and the element must already exist in the canon when you prepare. Review can report on a new module in its assessment. The runner also keeps index reports for organizers when review excludes a candidate.

## The blind descent test

A peer supplies a line for every new module and no other index descriptions. For `Small.Step` write `descriptions/modules/Small/Step.md`. An organizer also tests each existing line or folder description it submits. Use [Records](records.md) to design fair tests. Give a reason someone would look for the mathematics before knowing what it is called.

Write `descriptions/purposes.json` as a nonempty array of objects with exactly `target` and `purpose`. Give each module line at least one purpose and each folder description at least three distinct purposes. If a module and folder share a name, distinguish them with ` (module)` and ` (folder)` after the name.

```json
[
  {"target": "Small.Step", "purpose": "How does the sum of consecutive odd numbers grow when I include one more term?"}
]
```

Replace `<command>` in `commands.canon` with `descent-test`. Leave the session path last. The command asks an independent reader which items to open at each level, prints the choices and writes `descriptions/tests.json`. Wait as for a [canon search](canon.md). If the shell stops waiting, the same command can retrieve the result.

- **Passed.** The reader opened the target for that purpose. Check for other needs the description might miss.
- **Failed.** Inspect what the reader opened instead. Improve the description or correct an unfair purpose and run the test again. A failed purpose or command error gives exit code 1.
- **Unavailable.** The reader could not test that purpose. Retry when the cause may have passed. Preparation accepts a recorded unavailable result. If no purpose failed, the command can exit with 0 even when some were never tested. A description with no passing result is marked untested at publication and appears in `index --due`.

Run the test again after changing a description or purpose and when taking over a candidate with descriptions in a new session. Preparation checks the receipt against this session and the current text. Do not edit the receipt.

## Preparing the candidate

Before preparing, compare each replacement with the live version you intend to change. Check recent publications and read the texts, including their qualifications and review commentary. If another publication has intervened since you read them, incorporate what still belongs before going further. Preparation records the versions it finds now. It cannot tell whether you wrote against an older copy.

**Organizers retiring a proof.** A peer can complete a Lean proof without changing its record, or revise a written proof without changing the Lean declaration. Before each preparation, compare your proposal with both current Lean declarations and both records. Decide whether the alternative should still displace the proof under the statement's own name. Follow [Organizer output](organizer-output.md) to transfer the argument intact and check it again after preparation.

Preparation and publication both check that the rewritten declaration keeps the target statement and uses the alternative's current Lean proof. At publication the runner also compares the target's full Lean declaration and the entire record you are replacing with the versions captured at preparation. For the alternative's record it compares the written proof and the `proves` and `refutes` fields. Check the alternative's supporting explanation and sources yourself, since changes to those alone can go unnoticed.

A conflict sends the whole proposal back to a replacement organizer. This also happens if the receipt fails to identify the target's Lean declaration or the alternative's written proof.

For a retirement or any other organizer change, put `change.json` and the files it needs in `output/` before writing `organization.json` there. A decision alone can pass the host's check if an earlier session completed the examination. Have both files in place before you prepare. If you intend to submit only a decision, skip preparation.

Run `commands.prepare` after testing descriptions. Use the supplied array as it stands, or append `--expect-mb <MiB>` for the probable peak private memory of the largest single compile. Allow for `DoMathExtract` when the build needs it. [Lean](lean.md) explains how to estimate memory. The default comes from `settings.lean.calibration_expect_mb`.

The command checks the files and descriptions. For changes involving Lean, it applies the proposal to a copy of the library, builds through the broker and checks the declarations, including the effects on importing modules. It checks the correspondence of records and declarations, changes in existing statements, formal guarantees and claims of identity or negation. A change confined to text such as a revised explanation or question account needs no build. When a peer changes a written proof, the required `replace` entry triggers a build even if the declaration text is identical. The checks cannot establish that the prose is faithful or that the proof names every premise it actually uses.

| Result | What to do |
|---|---|
| Exit 0 and `ok: true` | Inspect the summary and receipt before relying on them. |
| Exit 1 | Read `errors` or the command's `error`. Check the build ID and compiler diagnostics if a build ran. Correct the cause and run again. |
| Exit 124 and `waiting: true` | The optional `--timeout <seconds>` elapsed. The build continues. Repeat the command to collect the result. |

Unless you set a timeout, wait as for a search. A repeat can reuse a running or completed build for unchanged inputs, including a compiler rejection. If a compile never finished, a new build may be necessary. A timeout supplies no new receipt.

Check `added` and `replaced` against your intentions. For a peer these are exactly the elements that will get verdicts. Check `records`, the reported `axioms` and the actual dependencies under `entries` in `output/prepared.json`. A helper you expected to be public may be missing. A written proof may have lost a premise.

On success `replaced_texts` lists approach entries and question accounts that will overwrite existing texts. It omits records. If you expected to add a new entry, read what is already there with `view <statement> --approach <id>` or `question <id>`. Combine the work, or choose another ID for a genuinely different approach. Organizers also check `open_reports` where present, as [Organizer output](organizer-output.md) explains.

The command writes `prepared.json` for the files it saw. After any edit, addition or removal, repeat the applicable tests and prepare again. Never edit the receipt. The separate `end-decision.json` that answers a runner request does not affect the receipt.

Once the proposal is substantially complete, follow [Examinations](examinations.md). Check the findings, correct the work and repeat preparation after any change. Before finishing, run `commands.check`. It checks the output contract, including preparation, the peer's settlement obligations and the required examination report. Correct any errors and check again.

## What publication can change

Review can decline a replacement while selecting the rest of the candidate for publication. The old declaration, record and verdict stay in place. Readers can still learn from an approach entry. This differs from a conflict, where a proposal selected for publication cannot safely take the place of work published in the meantime.

The runner checks the versions recorded at preparation against the canon at publication. A proof includes the Lean declaration, written proof and the record's `proves` or `refutes` relationship. Records, approach entries and question accounts can also conflict, including when another publication filled a previously empty location. An organizer may have retired a proof or merged a question.

For a peer's candidate the runner tries to publish the separable work.

- A deferred replacement takes its record with it. A conflicting record also holds back the replacement. Replacements in the same module stay together, along with approach entries on the affected statements.
- A deferred question account takes its proposed resolution with it. If the account alone conflicts, independent modules may still enter.
- If the remaining replacements fail the combined settlement checks, the runner holds back all those replacements. A module name collision or no separable remainder can defer the whole candidate.

One peer receives the deferred work, the prior review and any requested repairs. The reconciliation gets a full new review. Work already published keeps its judgments. A build failure or another failed publication check can instead send the work back to a replacement peer in the pipeline that failed. That peer receives the pipeline’s source work, the candidate that failed, its review and the reason for failure. The replacement candidate receives a full new review. An organizer's change that fails at publication goes back as a whole to a replacement organizer.

Read `log <change>` and `knowledge/changes/<change>/applied.json` for what actually entered and what was deferred. The description and review's `contribution` still discuss the original candidate as a whole. Check the current view of each result before using it, including the premises of a claim in prose. The runner can group files by declaration and question, but it cannot tell whether an explanation in one part silently depends on a deferred correction elsewhere.

## A small candidate

The instance's library is `Small`. The canon holds the definition `Small.oddSum`, the sum of the first n odd numbers, and the root `Small.root`, which states that this sum equals n times n and has no proof. An attempt took the root as its objective and found a proof by induction. The peer proposes the following change.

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

The manifest is `change.json`.

```json
{
  "title": "The sum of the first n odd numbers by induction",
  "description": "States the passage from n to n + 1 as an element with a complete Lean proof, and gives the root a proof by induction that rests on it. The arithmetic of the inductive step is written in the record and is not yet carried out in Lean.",
  "replace": [{"declaration": "Small.root", "file": "replace/root.lean", "imports": ["Small.Step"]}]
}
```

The new module `lean/Small/Step.lean` gives the recurrence. Here `Small.oddSum` is defined by this recurrence, starting at zero.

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

In `replace/root.lean` the body names the recurrence. The statement remains fixed.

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

Passing from n to n + 1 adds the odd number 2n + 1 to the sum of the first n odd numbers.

## Statement

For every natural number $n$, the sum of the first $n + 1$ odd numbers is the sum of the first $n$ plus $2n + 1$.
```

The replacement record in `records/Small/root.md` gives the induction.

```markdown
---
weight: unit
short: odd numbers sum to a square
---
## Description

The sum of the first n odd numbers equals n times n.

## Statement

For every natural number $n$, $1 + 3 + \dots + (2n - 1) = n^2$.

## Proof

By induction on $n$. For $n = 0$ the sum is empty and both sides are $0$. Suppose the sum of the first $k$ odd numbers is $k^2$. By `Small.oddSum_succ` the sum of the first $k + 1$ is $k^2 + (2k + 1) = (k + 1)^2$.
```

The module line goes in `descriptions/modules/Small/Step.md`.

```text
The recurrence for sums of consecutive odd numbers gives the increment when the next term is added.
```

The peer writes `descriptions/purposes.json` and runs `descent-test` to generate `descriptions/tests.json`.

```json
[
  {"target": "Small.Step", "purpose": "how the sum of the first odd numbers changes when one more term is added"}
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

## Where it stops

The induction is complete on paper. The next step is to prove $k^2 + (2k + 1) = (k + 1)^2$ in Lean. We have not tried this step.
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

Review judges the new helper and the root's first proof. If both are confirmed and accepted, the recurrence settles the only premise of the induction. The written proof settles the root, but `sorryAx` shows that the root still needs a formal proof. A formalizer can now take it up.
