# Writing and assessing the texts of the canon

A researcher may see just one line about a result before deciding whether to open it. Once they do, they need to know exactly what the declaration says, how the argument works and which assumptions they would inherit. The record serves both needs. Its weight tells readers how the result fits into the argument. The rest of this guide covers the texts that help researchers find the work and continue it.

## The record

A record describes one public Lean declaration. Give it the path of the declaration, such as `records/Tri/two_mul_tri.md` for `Tri.two_mul_tri`. Use backticks for declaration names and LaTeX between dollar signs for formulas. Introduce notation here or point to the declaration that defines it. A reader may arrive without having seen any of the surrounding proof.

Here is a record for a theorem about the sum of the integers from zero through $n$.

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

`Tri.tri n` denotes the sum through $n$, including both endpoints.
Writing the identity with a factor of two avoids division in the natural numbers.

## Proof

Write $T_n$ for `Tri.tri n`. At $n=0$, both sides vanish by definition.
Suppose $2T_n=n(n+1)$. By `Tri.tri_succ`, $T_{n+1}=T_n+(n+1)$.
Hence $2T_{n+1}=n(n+1)+2(n+1)=(n+1)(n+2)$, as required for the induction.
```

The Markdown file starts with a header between two lines containing `---`. Write one `key: value` per line. Use each key at most once. The parser accepts only the following keys.

| Key | What to write |
|---|---|
| `weight` | Required. Choose `unit` or `step` as described below. |
| `short` | A few words naming the result or object. The dependency map uses this as a label. |
| `proves` | For another proof of the same statement, give the full name of the statement's own declaration. |
| `refutes` | For a declaration stating the negation of another statement, give that statement's full name. |
| `source` | For a result taken from a work in the bibliography, give that work's key. |

The keys `proves` and `refutes` apply only to theorems. Most records need neither. Use at most one. Lean must confirm the stated relationship. A proof of equivalence alone does not make two statements identical. For example, the negation of a universally quantified theorem negates the entire proposition. A single counterexample can supply the proof of that negation.

After the header, begin directly with a section. The headings below are the only level-two headings the parser accepts, each at most once and in any order. Use level three or deeper inside a section. The parser requires a nonempty `## Description`. What the reader needs goes well beyond that minimum.

**`## Description`** is the self-description that appears in listings. Say in one or two lines what the element asserts or defines, in terms recognizable before someone knows the library's names. Include the conditions that matter to its use. “A lemma for the main estimate” gives no way to recognize the identity in the example.

**`## Statement`** states the proposition or definition in ordinary mathematical language. Match the Lean exactly, including hypotheses, order of quantifiers and endpoints. A true observation about a special case belongs in the explanation if the statement itself does not make it.

**`## Explanation`** connects the mathematical objects with the Lean representation. Explain choices such as indexing and normalization, why the result might be expected and what a counterexample to a variant tells us about a hypothesis. Keep an explanation with the object it concerns. A reader looking up a definition needs to find the reason for its convention there, even if the reason emerged while proving a later theorem.

**`## Proof`** gives the argument for this declaration. Name each public element at the point where you use it and say what it supplies. In the example, the equation following `Tri.tri_succ` lets the reader check the induction without opening another file. It remains clear if someone later replaces the proof of the recurrence. State the dependence precisely so readers can tell what follows from what.

For a complete Lean proof, tell the same argument, including what private lemmas establish and how. If formalization changes the route, update the written proof. For an exact computation, explain what was computed, over which range and in which arithmetic, and why the result implies the claim.

**`## Literature`** identifies the source, version, exact passage, how much was read and how the source's objects and conventions correspond to this declaration. Use bracketed keys such as `[Example2003, Theorem 4.3]`. Distinguish what the work proves from what it poses, reports or attributes to others. Only a source for the result itself belongs in `source`. A work cited for posing the problem belongs in this section even when the proof uses none of its results.

## Weight: units and steps

Imagine explaining how the proof works to a colleague. Which results would you name as the pieces of the argument, and which moves would you explain inside one of those pieces? Give a result that carries the argument `weight: unit` and a move within a proof `weight: step`. The same calculation can play either role.

For example, the triangular number identity above might connect a counting argument to a bound used throughout the library. A reader needs to see that connection, so the record calls the identity a unit. If the same identity merely simplifies one expression inside a proof, it may be a step. Its difficulty and the length of the Lean proof tell you little about that choice.

A result that combines several major inputs into one conclusion often deserves to appear as a unit, as does a result that carries the argument from one subject to another. Keep the theorem you rely on from the literature or the result established by a decisive computation visible as a unit even if just one proof uses it. A numerical inequality used to certify that computation can be a step. So can a local technical lemma or a reformulation that contributes no separate idea.

Judge definitions the same way. An object central to the root proposition, the statement the research set out to settle, is a unit. So is an object central to several results. A device for one proof is usually a step. Both are public elements. A private helper has no record or weight of its own.

The choice affects what later readers see.

* **Dependency map.** By default the map starts at the root proposition. If the research has settled a refutation of the root, the map also starts at that refutation. It follows dependencies from each starting point and shows the units it reaches. The starting points appear as units whatever their recorded weight. The map groups proofs by statement and can show connections through intermediate steps without giving those steps their own boxes. A step with no further inputs can disappear from the picture entirely.
* **Paper.** Within the material selected for the paper, units normally get numbers and steps usually appear inside the arguments that use them. The planner gives a reason for numbering a step or leaving a unit unnumbered. Either way, a writer still needs to understand the mathematics of the step.

## Preparing records for research

The reader who searches the index on a researcher’s behalf sees each description with the corresponding Lean material. The search reader gets no explanation or written proof from the record. Write the description to stand alone. The frontier uses `short` when present.

A theorem counts as having a proof if its own Lean proof is complete or its record has a nonempty `## Proof`. Even “proof to come” under that heading offers text for review as a proof. If the statement is a conjecture, omit that section. Put the motivation in `## Explanation` and a partial argument in an approach entry.

For a written proof with unfinished Lean, use plain `have h := name arguments` lines in the theorem body to name the premises, then end with `sorry`, as [the canon guide](canon.md) illustrates. For a computation include code, inputs and outputs as evidence. Give paths from the canon folder, such as `evidence/Tri/two_mul_tri/check.txt`. For a result from a paper, follow [the literature guide](literature.md) for the proof and citation.

For work nobody has used yet, consider what a researcher describing the problem would need to name. A conjecture on which a route depends or a counterexample that rules it out can be a unit. Reconsider the choice as the role of the result becomes clearer.

The frontier can follow an accepted step with just one proof directly to its premises. It shows the step itself when the step needs work, has several proofs, has been refuted or uses a refuted premise. As elsewhere on the frontier, a settled premise closes its branch. Ordinary listings and traversals retain steps. `list --units` filters the result to units.

## Approaches tried

An approach entry helps someone considering the same method decide what they can try next. The method may matter to another problem even after a different proof settles this one. Keep the entry with the statement it targeted, under the statement's own declaration even when the work produced a separate proof.

A peer writes `approaches/<Name>/<id>.md` in the candidate. Use the same declaration path as for the record. Choose an unused key for a new idea, beginning with an ASCII letter or digit and using only those characters, `_` and `-`. For further work on the same idea, replace the whole entry under its existing key. Repeating the same work to the same point needs no new entry.

For example, the peer could file this alternative to induction at `approaches/Tri/two_mul_tri/pairing.md`.

```markdown
---
title: Pairing terms from opposite ends
sessions: s36f675cc81e74ef5e8e25d940ed90475, s6b0d549b6f03675a1600a35a099950d8
---
## Idea

Add the sum to its reversal. Each pair $k$ and $n-k$ contributes $n$,
and there are $n+1$ pairs. This avoids the recurrence.

## Established

`Tri.tri_reverse`

## Where it stops

The work ended before formalizing the addition of the two sums.
No obstacle to that step was found. `Tri.tri_reverse` gives the reversed
sum. It remains to combine the sums term by term and use $k+(n-k)=n$.
The subtraction is safe in the natural numbers because $0\le k\le n$.
```

Use the same header and section syntax as for a record, with the keys and headings shown here. Give a nonempty `title`. In `sessions` list the contributors' IDs separated by commas, retaining earlier contributors when you replace an entry. Include the session that produced the work and the peer session that developed it, shown in that order in the example. For a submission, use its folder name under `sessions/` in the producer's place. Its `submission.json` identifies the submitter.

Write a nonempty `## Idea` and `## Where it stops`. When there are results to name, use `## Established` to identify the elements the approach established, one per line or separated by commas. Keep their proofs in the records.

The ordinary view shows just the first 200 characters of `Where it stops` after joining its lines. Lead with the exact stopping point and whether the work demonstrated a barrier or simply ended there. If an estimate falls short by a logarithmic factor, say what causes that loss and what the calculation excludes. Ruling out that estimate may leave the method open. An example that satisfies every condition the method checks yet violates the desired conclusion can show a limitation of the method itself. Give the example and explain why those conditions cannot distinguish it from a solution.

Say how far an unfinished step got and what would come next. Keep useful ideas that nobody tried, identifying them as such. If the argument ran to completion but yielded only an identity that imposes no restriction, say what it gave. A later reader should be able to tell the difference between that outcome and a step still worth attempting.

## The understanding so far of a question

Write the current account in `questions/<question>.md` as Markdown without a header. Start from what the question asks. Explain what has become clearer and why, where different methods reached the same difficulty and what remains uncertain. A completed exploration can leave the question open. Name exact results and the premises they depend on, and distinguish conjectures, interpretations and untried directions. Keep the account focused on the question. Point to elements, entries and other accounts where readers can follow the details.

The peer for a completed exploration of a narrower question updates the whole text. A submission of a finished part while the exploration continues leaves that job to the peer for the whole task. For `q0` the peer puts the findings in the change description. The organizer writes the [account of the whole problem](q0-account.md). Read the current account with `question <question>` and earlier material with `question <question> --history`.

### Replacing an entry or account

Read the old text and any review comments against the evidence. Retain the hypotheses and limits that make each claim true. When removing an explanation, check that a later reader who needs it can still find it. A current account can leave out a superseded idea, but a useful untried step left only in history may never reach the next investigator.

Reserve `## Review` for the runner. Omit that line even inside an example or code block. A peer submits the complete new entry or account without the previous review section. For a candidate selected for publication, the reviewer supplies [an assessment for each such text](review-output.md) in `entry_reviews`. Compare the original, the revision and the evidence. Carry forward relevant observations and correct superseded ones. Use `null` if no commentary would help, including anything in the earlier review. Omitting the entry leaves the reviewer’s intention unclear and fails the check.

When it publishes the text, the runner appends any commentary with the change ID and revision. The organizer's account of `q0` has no such section. The whole change has a separate assessment in `log <change>`. When review declines a proposed proof replacement and the candidate has no approach entry for that statement, the runner can create `declined-<change ID>`. It gives the reason under `Where it stops` and has no separate review section.

## The module line and the folder description

### The standard

A researcher chooses a folder from its description, a module from its line and an element from its self-description. At each level the reader may be looking for something quite different from what motivated the author. A proof of a bound can contain a reusable construction, a choice of normalization or an example that rules out another method. Describe the mathematics in terms that let those readers recognize it.

The user gave this test for a folder.

> it should be sufficient at providing the sessions with knowledge of what it can find from that folder. rule of thumb, a session who, for any purpose, would want to and benefit from knowing what lies below must be able to be aware of that existence by the description above

Apply it to a module as well. Give the objects, the results or questions about them and the range or assumptions that distinguish this module from its neighbors. Use ordinary mathematical language, adding local names where they help. The current verdicts belong in the views. A description of conjectures, reductions and counterexamples can remain accurate as individual cases are settled.

The user also explained how a description can stay useful as its folder grows.

> the folder must follow a natural boundary, and the description must be able to be grown. but, it must also be written such that the folder size does not necessarily increase its description size. e.g. a topic that contains a lot of info can still be described sufficiently with simple statements, on what it is, what it is needed for, what it can do, what it is doing. etc etc

Characterize the subject so a reader can anticipate a new result of the same kind without another sentence for each new module. Check what a general description would miss, especially material unlike its neighbors. A particular name or hypothesis may be exactly what lets someone recognize it.

### Their form

A peer supplies a module line for every new module. The organizer also writes lines for existing modules and describes folders. Use plain paragraphs without a header. Start no line with `#` or three backticks. The canon strips surrounding whitespace from each line and keeps one empty line between paragraphs. Listings can join the lines within a paragraph.

A **module line** is one paragraph, usually a line or two. For example, `descriptions/modules/Tri/Bounds/Gap.md` describes `Tri.Bounds.Gap`.

```text
The exact difference between consecutive triangular numbers and bounds on that difference in terms of the index.
```

A **folder description** can have several paragraphs. For example, `descriptions/folders/Tri/Bounds.md` describes the folder `Tri.Bounds`.

```text
Upper and lower estimates for triangular numbers and their sums, with the ranges of indices on which they hold. The estimates compare triangular numbers with squares, powers of two and neighboring triangular numbers.

If you need to know when one of these comparisons first fails, look here for the boundary cases.

Boundary: Two modules on parity are filed here with the estimates they first served. They concern divisibility and belong in Tri.Parity.
```

If the folder departs from a natural mathematical boundary, describe what it actually holds and end with a separate `Boundary:` paragraph explaining the exception and where that material belongs. Use that label only at the start of the last paragraph, after the main description. [Organizer output](organizer-output.md) explains how to handle misplaced material.

### The blind descent test

Before preparing the candidate, test each description you supply. A reader sees one level of the proposed index, with the names and descriptions of neighboring folders and modules. It sees no counts, contents or target. For each purpose it names every item it would open on that evidence. The description passes for that purpose if the reader includes the intended item.

Give a module at least one purpose and a folder at least three distinct purposes. Start from something a researcher could actually find there. Ask in the words they might use before they knew the declaration or module name, without copying the description. For a folder, draw from different parts, including the least typical material. For the gap module, a researcher might ask how many more dots they need to extend a triangle with rows of lengths 1 through $n$ by one row of length $n+1$.

Read the choices alongside the neighboring descriptions. If the reader chose another module instead, work out what made that one look more promising. Correct a purpose that asks for something absent. Otherwise revise the description to make that kind of material recognizable, then test again. A pass shows where this reader would look for this purpose. Check for other needs and for descriptions so broad that they also attract readers looking for a different subject.

Follow [the candidate instructions](change-format.md) for the purposes file, `descent-test` and its receipt. An unavailable reader leaves the purpose untested. Check the individual outcomes even when the command succeeds. Preparation allows recorded unavailability, and `index --due` lists descriptions published without a successful test through this process.
