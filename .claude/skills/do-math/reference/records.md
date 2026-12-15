# Writing and reviewing records, accounts and index descriptions

A researcher who finds a result in the canon should be able to check the argument and build on it without having to retrieve the producer’s report. Put each part of the work where readers will look for it.

* The **record** for a public Lean declaration explains the mathematics and gives the proof if there is one.
* An **approach entry** describes a method someone tried on a particular statement, what it achieved and where the work stopped.
* A **question account** brings together what researchers have learned about a question, even if it remains open.
* **Folder and module descriptions** help readers find the mathematics by subject.

A peer prepares the records, approach entries and descriptions of new modules. A reviewer checks the proposed texts against the original work and the evidence.

The organizer writes the account of the whole problem (`q0`). For a narrower question, the peer responsible for the whole exploration updates the account.

The organizer is the only researcher who describes folders and maintains descriptions of existing modules. [Organizer output](organizer-output.md) explains which records the organizer can change.

## The record

A record explains one public Lean declaration. Readers may open it without knowing how it fits into a longer argument. Describe the object or state the claim precisely, then show how the Lean declaration expresses it. If there’s a proof, give readers enough detail to check it.

Write one Markdown file per public declaration. Use the declaration name to determine the path, even when the module has a different name. For example, the record for `Tri.two_mul_tri` goes in `records/Tri/two_mul_tri.md`.

Enclose public declaration names in backticks. Write formulas in LaTeX between dollar signs. Introduce the notation in the record or point to the declaration that defines it.

The header tells readers how the declaration fits into the argument. The sections that follow explain the mathematics. Here’s an example for `Tri.two_mul_tri`, an identity for the sum of the integers from $0$ through $n$.

```markdown
---
weight: unit
short: closed form for triangular numbers
---
## Description

For every natural number $n$, twice the sum from $0$ through $n$ is $n(n+1)$.

## Statement

For every natural number $n$, $2\sum_{k=0}^n k = n(n+1)$.

## Explanation

`Tri.tri n` denotes the sum of the integers from $0$ through $n$.
Writing the identity with a factor of two avoids division in the natural numbers.

## Proof

Write $T_n$ for `Tri.tri n`. At $n=0$, both sides vanish by definition.
Suppose $2T_n=n(n+1)$. By `Tri.tri_succ`, $T_{n+1}=T_n+(n+1)$.
Hence $2T_{n+1}=n(n+1)+2(n+1)=(n+1)(n+2)$, as required for the induction.
```

### The header

Enclose the header between two lines containing `---`. Write one `key: value` pair per line. The parser accepts only the keys below, each at most once.

| Key | What to write |
|---|---|
| `weight` | Required. Choose `unit` or `step` as described below. |
| `short` | A few words naming the result or object. The dependency map uses these words as a label when it shows the element. |
| `proves` | For another proof of the same statement, give the full name of the statement’s own declaration. |
| `refutes` | For a declaration stating the negation of another statement, give that statement’s full name. |
| `source` | The bibliography key of a work that establishes this result as stated. An exact translation of notation and conventions is allowed. |

The optional keys `proves` and `refutes` apply only to theorems. Use at most one of them. Lean checks the relationship you declare.

* With `proves`, the declaration must state the same proposition as the named theorem. Proving two statements equivalent doesn’t by itself make them identical.
* With `refutes`, the declaration must state the negation of the **whole** proposition. For a universal claim, a single counterexample can prove that negation.

### The sections

Start the first section immediately after the header. Use only the level-two headings below. They can appear in any order, each at most once. Use level three or deeper for subheadings. The parser requires a nonempty `## Description`. The mathematics and your assignment determine which other sections you need.

**`## Description`** appears in listings without the rest of the record. In one or two lines, describe what the declaration asserts or defines, including the conditions that matter to its use. A reader looking for a formula for a sum can recognize the identity above from its description. “A lemma for the main estimate” would give them no reason to open the record.

**`## Statement`** gives the exact proposition or definition in ordinary mathematical language. Match the hypotheses, order of quantifiers, endpoints and conventions of the Lean declaration. A paper writer may use this section for the numbered statement, so keep additional observations elsewhere. In the example, the fact that both sides vanish at zero belongs in the induction.

**`## Explanation`** connects the mathematical objects to their Lean representation. Explain choices such as indexing and normalization. Help readers see why the result is plausible or why a hypothesis matters. A counterexample showing what goes wrong without that hypothesis can make its purpose clear.

Put the explanation with the object it concerns. You may have discovered why an index starts at zero while working on a particular proof. Readers of other proofs will need that explanation too, so include it in the record for the definition. When explaining a definition, look at how later proofs use it.

**`## Proof`** gives the argument for this declaration. Name each public declaration where you use it and explain what it contributes. In the example, the recurrence from `Tri.tri_succ` and the induction hypothesis together give the identity at $n+1$. Readers can check the algebra here and look up the named theorem to check the recurrence itself.

For a complete Lean proof, explain the argument Lean actually checks. If formalization changes the argument, update the written proof. Private helpers have no separate records. Give each private lemma’s statement and proof where you use it. Explain any private definitions readers need to follow the argument.

Give readers enough detail to check the difficult steps. Explain what could go wrong and how the argument addresses it. For an exact computation, describe what you computed, the range you covered and the arithmetic you used. Show why the result implies the claim.

Write each proof so a reader can follow it without opening all the records it cites. When several lemmas combine to give a major result, readers may rely on this proof to see how those lemmas fit together.

**`## Literature`** identifies the work, version and passage cited. Use bracketed citations such as `[Example2003, Theorem 4.3]`. Explain which passages were checked and how the author’s objects and conventions correspond to those in this declaration. Distinguish what the work proves from what it poses, reports or attributes to others.

If a work poses the problem, cite it here even if your proof uses none of its results. If a work proves a more general theorem and you need a further deduction, credit the work here and give the deduction in `## Proof`. Reserve the header’s `source` key for a work that establishes the result as stated.

## Weight: units and steps

Choose the weight according to the declaration’s role in the mathematics. Think about how you would explain the proof to a colleague. Use `weight: unit` for a result you would single out as a main part of the argument. Use `weight: step` for a result you would explain along the way while proving a unit.

If you treat every intermediate calculation as a unit, readers may struggle to see the structure of the proof. If you treat every result leading up to the final theorem as a step, readers can miss the ideas that make the proof work.

The example treats the triangular number identity as a unit. That choice makes sense if the identity connects a counting argument to a bound used throughout the library. If the same identity merely simplifies one expression within a proof, it may be a step. Neither the difficulty of the result nor the length of the Lean proof tells you much about that choice.

A result that combines several major theorems or connects two areas of mathematics often deserves to appear as a unit. Use a unit for a theorem from the literature that your argument relies on, even if only one proof uses it. The result of a decisive computation is also a unit.

An inequality used to certify that computation can be a step. So can a local technical lemma or a reformulation that contributes no separate idea.

Judge definitions the same way. Use a unit for an object central to the root proposition or to several results. A definition used only to simplify one proof is usually a step. Both weights apply to public declarations. A private helper has no record or weight of its own.

Both units and steps need justification. Neither weight tells you whether a proof is correct or complete.

### What appears on the dependency map

By default, the map starts at the root, the proposition the research set out to settle. It follows every proof of each statement it reaches, tracing references in proof and definition bodies as well as in statements and types.

A recorded negation of the root gives the map another starting point if it has an accepted proof whose premises from the canon are all settled. If the root also has such a proof, the map shows both arguments even though the conflict leaves neither statement settled.

The map shows the starting points regardless of weight. Elsewhere it shows units. If a statement has several proofs, the weight on the statement’s own declaration determines whether the statement appears. If it does, every alternative proof gets its own card, whatever its weight.

A line between two visible items can represent a chain of dependencies through several steps. Those steps have no separate boxes. A step that connects no visible items may disappear entirely.

### What gets a number in the paper

A paper follows a selected proof and uses the weights of the declarations on that route. Units normally get numbers. Steps usually appear within the arguments that use them, so the writer still needs the justification for each step. The planner explains any decision to number a step or leave a unit unnumbered.

## Preparing records for research

To see what a reader can learn about an element during a search, read its description alongside the Lean statement or definition. For a very long definition, the reader sees only the signature and source length alongside the description. The reader won’t see the explanation, proof or literature sections of the record.

Use the canon’s terms for the objects involved. Explain what the result says so someone approaching it from another direction can recognize it. Choose a `short` name that distinguishes it from nearby results on the frontier.

When citing a premise, explain what it contributes. In the example above, the induction step uses the recurrence to express each sum in terms of the previous one. Readers will still need that explanation if someone replaces the proof of the recurrence. A remark that the recurrence is currently unproved could go out of date with the next publication. Leave current verdicts to the view. If a change in status matters to the history, give the revision at which it occurred.

### Make the premises visible

The runner treats a theorem as having a proof if its Lean proof is complete or its record contains any text under `## Proof`. Even “proof to come” counts. For a conjecture, omit that section. Put the motivation in `## Explanation` and any partial argument in an approach entry.

As the peer submitting a written proof, name its premises in the unfinished Lean body. Use plain `have h := name arguments` lines and end with `sorry`, as [the canon guide](canon.md) illustrates. The runner uses these dependencies to determine settlement. Omitting a premise can make a conclusion appear settled while a necessary lemma remains open.

For a proposed proof, check the dependencies in the preparation receipt. If you’re preparing the candidate, open `output/prepared.json`. If you’re reviewing it, open `prepared.json` in the frozen copy.

Find the added or replaced declaration under `entries`. Its `uses` list can include definitions as well as theorems. Compare the theorems there with the premises of the written argument. A name that appears only in `statement_uses` occurs in the type and doesn’t count as a proof dependency.

For a published proof, read the current record and Lean source. Run `list --uses <element>` with that proof’s name and compare the listed theorems with the premises in the record. Use this procedure both in a comprehensive review and when checking an existing proof alongside a proposed replacement.

As a peer, follow the [proof replacement procedure](change-format.md) whenever you add, remove or edit text under `## Proof` in an existing record, even if the Lean source stays the same. The same applies to changes in `proves` or `refutes`.

As an organizer, preserve the written proof and any `proves` or `refutes` field. When you [retire an alternative](organizer-output.md), transfer its argument intact and preserve the relationships in the destination’s header.

For a computation, include the code, inputs and outputs as evidence. Give paths relative to the canon folder, such as `evidence/Tri/two_mul_tri/check.txt`. Choose fresh filenames so that publishing new evidence won’t overwrite files an earlier argument still needs.

For a result from a paper, follow [the literature guide](literature.md) for the proof and citation. A header key alone doesn’t explain why the theorem applies.

### Choose a weight while work is still open

For a new result, consider what role it could play even if nobody has used it yet. A conjecture that would supply a missing step in a proposed proof can be a unit. So can a counterexample that rules out that approach. Reconsider the weight as the result’s role becomes clearer.

The frontier stops at settled premises. On an open branch, it can skip an accepted step with just one proof and show that step’s premises directly. It keeps a step visible if the proof needs work, if there are several proofs, if the statement has been refuted or if the proof uses a refuted premise.

Ordinary listings and dependency searches include steps. Use `list --units` to display only units.

## Approaches tried

An approach entry helps the next researcher decide whether to pursue a method. Explain the idea in terms someone considering the same method on a different problem would recognize. Describe what it achieved, where the work stopped and why. File the entry under the statement’s own declaration, even if the work produced a separate proof. The entry remains searchable after another method settles the statement.

A peer adds an entry for a new idea. If the work takes an existing idea further, replace the entire entry under its current key. Preserve the earlier contribution and its limits. If repeating the work taught you nothing new, leave the entry as it stands.

Write `approaches/<Name>/<id>.md` in the candidate. Use the same declaration path as for the record. For a new entry, choose an unused key for `<id>`. Start with an ASCII letter or digit and use only ASCII letters, digits, `_` and `-`.

For example, a peer could file this alternative to induction at `approaches/Tri/two_mul_tri/pairing.md`.

```markdown
---
title: Pairing terms from opposite ends
sessions: s36f675cc81e74ef5e8e25d940ed90475, s6b0d549b6f03675a1600a35a099950d8
---
## Idea

Write the sum twice, once in each order, and add the two sums term by term.
For each $k$ from $0$ through $n$, the terms $k$ and $n-k$ add up to $n$.
This gives $n+1$ copies of $n$ without using the recurrence.

## Established

`Tri.tri_reverse`

## Where it stops

The work ended before formalizing the addition of the two sums.
No obstacle to that step was found. `Tri.tri_reverse` gives the reversed
sum. It remains to combine the sums term by term and use $k+(n-k)=n$.
The subtraction is safe in the natural numbers because $0\le k\le n$.
```

Follow the example’s header and section syntax. Give a nonempty `title`. In `sessions`, list the contributors’ IDs separated by commas. Include the session that produced the work and the peer session that developed it. The example lists them in that order. When you replace an entry, keep the earlier contributors.

For a submission, use the name of the submission folder under `sessions/` in place of the producer’s ID. The folder’s `submission.json` identifies the submitter.

Include text under both `## Idea` and `## Where it stops`. Under `## Established`, list any elements the work established, one per line or separated by commas. Keep the proofs in the records.

### Explain where the work stopped

Begin `Where it stops` by saying how far the researchers got. If the method succeeded, say what it proved. Otherwise, make clear whether they ruled out a step, tried it without success or left it untried. The summary in `view <element>` joins the lines of this section and shows only the first 200 characters.

In the pairing example, the addition of the sums still needs to be formalized. The entry identifies the lemma already available and explains why subtraction works over the whole range. Calling the method a failure could discourage a formalizer from trying it.

If a step failed, explain exactly what the failure rules out. For instance, a bound may be too weak to justify the next step. A sharper bound might still work.

If you found a counterexample to the sharper bound, show how it satisfies the hypotheses and violates the bound. Check the example against the original problem too. If the problem imposes an extra condition that the example violates, the sharper bound may still hold in every case you need.

Explain any limitation that applies to the method more generally. An argument that rules out the method can still save others work after a different proof settles this statement. For unfinished work, say how far the argument goes. Preserve promising ideas nobody tried and explain what would test them.

## Writing a question account

A question account explains what researchers have learned so far and what remains uncertain. An exploration can change that understanding without resolving the question.

If you’re the peer for an exploration, check which question the explorer held. If the explorer held none, there’s no account to update for that exploration. If you’re handling a part submitted during the exploration, leave the account to the peer responsible for the whole task.

Use `question <id>` to find the current wording and the ID that survived any merge. Read the reasons for the merge and use `question <id> --history` to find earlier accounts.

* For a **narrower question**, the peer handling the whole exploration writes the updated account in `questions/<id>.md` even if the question stays open. If two questions you’re writing about have merged, combine the accounts in one file under the surviving ID. Check any proposed resolution against that question and the combined account.
* For **`q0`**, that peer puts the findings in the change description so the next explorer can find them in the log. Only the organizer writes the [account of the whole problem](q0-account.md).

Other assignments can also call for an account. Whenever you [propose a resolution](change-format.md) of a narrower question, include the account. If you’re repairing an account or reconciling a deferred revision, check which parts of the earlier proposal your assignment covers.

Write the account in Markdown without a header. Start with what the question asks. Draw the discoveries from successive explorations together into an explanation of what researchers now understand and why. If different methods ran into the same difficulty, show where and how.

State the results precisely and give their premises. Make clear which claims remain conjectures, which are interpretations and which ideas nobody tried. Point to elements, entries and other accounts where readers can follow the details. Explain the connection to the question here, even when the proof itself belongs elsewhere.

## Revising and reviewing entries and accounts

Compare the old text and any review comments with the evidence. Keep the hypotheses and qualifications that make each claim true. You can omit ideas that later work has superseded, but check where future readers will find any explanation you remove. A promising step nobody tried may go unnoticed if it survives only in the history.

Check the current proofs before drafting and revisit them as the text develops. If another session is revising a proof or account you rely on, [coordinate](tools.md) when doing so could change either contribution. Identify the passage and explain which step depends on the revision. Compare the written proofs even if the Lean declarations match.

Before submitting, consider what readers could conclude if the existing proof stayed in place. A reviewer can decline a replacement, and a conflict at publication can separate an account from the proof it cites. Explain the reasoning in the account or make clear exactly what depends on the proposed argument. Even after your last check, another publication can change which parts enter the canon together.

**As a peer**, submit the complete new approach entry or question account without the previous review section. Reserve the line `## Review` for the runner. Omit it even inside examples and code blocks.

**As a reviewer**, if you select a candidate for publication, supply [a judgment for each submitted approach entry and question account](review-output.md) in `entry_reviews`. Use the paths in the frozen candidate, even after a merge. Compare each revision with the original and check it against the evidence.

Your comments will replace the previous review in full. Keep earlier observations that still matter and correct those the work has superseded.

If neither an earlier observation nor a new comment would help, use `null` to publish the text without commentary. You still need to include the entry in `entry_reviews`. Omitting it causes the check to fail.

If a merge leaves two accounts in a frozen candidate under the same ID, the runner can write both to the same file. Only the last account and its commentary remain visible there. Check what that account would establish on its own. Withhold any resolution it wouldn’t support and explain what needs to be reconciled. Withholding a resolution leaves the submitted texts unchanged.

When the runner publishes the text, it appends any commentary with the change ID and revision. The organizer’s account of `q0` has no such section.

Read `log <change>` for the reviewer’s account of the overall contribution. In `knowledge/changes/<change>/assessment.json`, `entry_reviews` covers only the texts that reached publication. If the runner deferred a text, the absence of its path there tells you nothing about the reviewer’s judgment.

If your assignment includes the original review, use `review_session` in the change’s `provenance.json` to find `sessions/<review_session>/output/assessment.json`.

If a reviewer declines a proof replacement and the candidate has no approach entry for that statement, the runner can create an entry called `declined-<change ID>`. It gives the reason under `Where it stops` and has no separate review section.

## Describing folders and modules

Researchers browsing by subject use the descriptions to decide which folders and modules to open. Describe the mathematics in terms readers can recognize even if they need it for a different purpose. If a folder description mentions only the bound its author set out to prove, readers may overlook a reusable construction or a counterexample to another method.

Use the canon’s names for the objects and describe the results or questions about them in ordinary mathematical language. Include the assumptions and ranges that distinguish this material from nearby work. A reader who hasn’t learned the local names yet should still recognize what they need.

Leave current verdicts to the views. A description of conjectures, reductions and counterexamples can remain accurate as individual cases are settled.

For a folder, start with the subject its modules have in common. Describe which objects and questions the folder covers, how general the results are and what readers can do with them. A new result on the same subject should often fit the description without a further edit. Then check what the general description misses. A particular name or hypothesis may be the only way to recognize material that differs from the rest.

### Writing the descriptions

A peer supplies a short description, called a **module line**, for every new module. The organizer writes descriptions for folders and for both new and existing modules.

Write plain paragraphs without a header. No line may begin with `#` or three backticks. The canon strips surrounding whitespace from each line and keeps one empty line between paragraphs. Listings can join the lines within a paragraph.

A module line consists of one paragraph, usually a line or two. For example, `descriptions/modules/Tri/Bounds/Gap.md` describes `Tri.Bounds.Gap`.

```text
The difference between consecutive triangular numbers, with an exact formula and bounds in terms of the index.
```

A **folder description** can have several paragraphs. For example, `descriptions/folders/Tri/Bounds.md` describes the folder `Tri.Bounds`.

```text
Upper and lower estimates for triangular numbers and their sums, with the ranges of indices on which they hold. The estimates compare triangular numbers with squares, powers of two and neighboring triangular numbers.

For comparisons that hold over a limited range, the boundary cases show where they first fail.

Boundary: Two modules on parity are filed here with the estimates they first served. They concern divisibility and belong in Tri.Parity.
```

If a folder contains material that belongs under a different subject, describe what the folder actually contains. End with a separate `Boundary:` paragraph explaining the exception and where that material belongs. Use the label only at the start of the last paragraph, after the main description. [Organizer output](organizer-output.md) explains how to handle misplaced material.

### The blind descent test

Before preparing a candidate, test every module line and folder description you supply. The test asks an independent reader where to look for particular mathematics. The reader sees only the names and descriptions at one level of the proposed index. They see no counts, contents or indication of which item you intended.

Each **purpose** describes something a researcher could actually find there. Use terms from the canon that the researcher would already know. Leave the intended destination out of the question and avoid copying the description. For `Tri.Bounds.Gap`, a researcher who knows the definition of `Tri.tri` might ask, “How much does the triangular number `Tri.tri n` increase when I replace $n$ by $n+1$?”

When you use a report of a missed element, preserve what the reader was looking for and the terms they used at the time. Including a name they learned only after finding the element could make the revised description seem more helpful than it is.

Supply at least one purpose for each module line you submit and at least three distinct purposes for each folder description. For a folder, draw on different parts of its contents, including the least typical material.

If a folder and a module share a name, specify which one the reader should open. For example, use `Tri.Bounds (folder)` or `Tri.Bounds (module)` in `target`. If you submit both descriptions and omit the suffix, the test expects the reader to open both items for that purpose. Choosing just one counts as a failure for the other.

Follow [the candidate instructions](change-format.md) to write the purposes file, run `descent-test` and check its receipt. One reader considers all the purposes at a given level. For each purpose, the reader names every item they would open.

* **Passed** means the reader included the intended item. Look at the other choices too. If the reader also picked several unrelated items, the descriptions may still make it hard to tell where the result belongs.
* **Failed** means the reader omitted the item, even if they chose nothing. Compare the description with any alternatives the reader chose. If the purpose misstates the need or asks for something absent, correct it. Otherwise, revise the description so that a reader with a similar need could find the material too. Copying the words of the test question may help only with that one test. Test again after either correction.
* **Unavailable** means the program received no usable response for that level. The purposes for the level remain untested. Check the individual outcomes even when the command succeeds. A recorded unavailable result lets preparation proceed. Retry when the reader is available again.

At publication, the runner marks a researcher’s description as tested if even one purpose passed on the current text. If every result was unavailable, `index --due` lists the description as untested. When the operator publishes a description directly, the runner marks it as tested without consulting a receipt. To tell whether a reader actually found the item, check the recorded choices.
