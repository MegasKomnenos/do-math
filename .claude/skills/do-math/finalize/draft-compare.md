# Compare affected draft passages with the library

Before the library is frozen, decide what the paper can still say about the selected proof. The editors have finished their changes. If a passage goes beyond the evidence, rewrite or cut it. You cannot reopen the library.

A gap arises when the draft requests a claim the library did not yet state. Any kind of passage below can have a gap. Your assignment is every row of `rows.json`. It covers gaps, statements and formulas linked to changed or removed declarations, and passages affected by reported disagreements between a record and Lean. An earlier comparison may have been skipped. Your verdicts cover only the rows you receive.

## What you are given

- `rows.json`: the drafted texts to compare, in this form. Read it in full.

```json
[{"id": "g1", "kind": "statement", "label": "lem:tail", "section": "tail", "draft": "...",
  "declaration": "Lib.tail_lt", "lean": "...", "record": "..."}]
```

`kind` is `statement`, `formula` or `assertion`. A `statement` is a numbered statement of the paper. A `formula` is a displayed formula that the paper uses as a result, which means that text outside the argument in which it stands refers to it. An `assertion` is something a section needs to assert outside its numbered statements. `label` is the LaTeX label of the statement or formula, and `section` is the section of the paper it stands in. `draft` gives the drafted LaTeX for a statement or formula. For a separate assertion it gives the requested claim, which may be in words and have no label.

`declaration` is the declaration that is now to state the text. Its text in the Lean source is under `lean`, and its record is under `record`. The record's part `## Statement` is the statement in words. `declaration` is `null` when the program has no surviving declaration assigned to the row. This does not establish that the claim is false.

- `lean/`: the library, for the definitions a statement uses and for whatever the row does not show.
- `records/`: the records, for the meaning and the notation of the objects.

You write no Lean and compile nothing.

## The comparison

For each row with a declaration, decide whether the drafted text says exactly what the declaration says. That means the same objects, the same hypotheses, the same quantifiers in the same order, the same ranges with their end points, and the same conclusion, neither stronger nor weaker. The Lean statement is what was proved. The statement in words is there to help you read it. Where the two disagree, the Lean statement decides.

A difference of notation or of convention is no difference as long as the mathematical content is the same. A paper may count from one where the library counts from zero, write an ordinary difference where Lean's subtraction of natural numbers stops at zero, or leave out a cast. Such a restatement is the same statement when it is equivalent under the hypotheses that are there. This equivalence is where slips hide, so check it at the boundary, that is, at the first index, in the empty case, and at the value where the subtraction would stop.

Decide from the row and the mathematical files. You do not have the whole manuscript. For example, a bound on the same quantity with a different endpoint can often be stated accurately by changing that endpoint. A bound for a different quantity cannot replace it merely because the same notation appears. If you cannot establish a sound replacement, cut the passage.

Give one of three verdicts.

- `same`: the drafted text says what the declaration says. The text stands.
- `rewritten`: the declaration states a version of what was drafted, and the drafted text differs from it. Write the text anew so that it says exactly what the declaration says. Keep the form the draft has. The text is LaTeX as the paper will carry it, it keeps the draft's notation and wording wherever they are not what differs, and it contains nothing of the Lean, neither a declaration name nor the word Lean. Change what the difference requires and leave the rest, since the writers of other sections have the same draft and its notation.
- `cut`: the supplied declaration cannot support the passage, so drop it from the draft. This is the verdict for a row whose `declaration` is `null`, and for a row whose declaration says something that cannot be put in the place of what was drafted.

A drafted text that is weaker than its declaration is rewritten to the declaration's strength, just as a text that overstates the declaration is. The paper's numbered statements say exactly what was proved, neither more nor less. Judge a separate assertion by the same standard and supply the supported text for a rewrite. The program uses the verdict to decide whether to retain the link to the declaration. Use LaTeX for every rewrite. The program copies rewritten statements and formulas into the draft for section writers. For a separate assertion, the wording stays in the verdict file and the paper draws on the linked declaration.

Give a verdict to every row, even after you have found a difference in one. Do not rewrite for taste.

## What you write

`output/verdicts.json`, with one entry for each row, in this form:

```json
[{"id": "g1", "verdict": "rewritten", "text": "..."}]
```

`verdict` is `same`, `rewritten` or `cut`. `text` is your text for `rewritten`, and the empty string for the other two. Inside a JSON string a backslash of LaTeX is written twice.

Before you finish, compare every rewrite once more with the Lean statement alone. Check that you gave every row exactly one verdict and cut every row without a declaration.
