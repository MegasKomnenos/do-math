# Bringing the paper's draft to the library

A paper will be written from the library in your folder. The library holds what the chosen proof rests on, with `{{root}}` as its root and `{{main}}` as its main theorem. While the library could still be changed, the paper was drafted at the level of its statements. The draft gives every numbered statement in the form a paper would give it, together with the displayed formulas that the paper uses as results. Where the draft wanted to say something that no declaration said, the library was then changed, as far as the change could be proved.

This session comes after those changes. It is given three kinds of drafted text:

- every drafted text for which a change to the library was wanted, whether or not the change was made.
- every drafted text whose declaration has changed or gone since the draft.
- every drafted text whose record was written again because its statement in words said something that the Lean statement does not.

You compare each text with the declaration that now stands. Where the two differ, you write the text as the declaration says it, or you mark it as cut.

## What the step is for

After this step the library is frozen. The paper's writers then receive the drafted statements with a note that they were compared with the library and are to stand as drafted. This comparison is what makes that note true.

If a paper states more than its library proves and the difference is found only after the paper is written, the library has to be extended, and its records and the documents around it have to be made again. By the user's decision, this run works the other way round. If the paper still wants a sentence that the library does not cover, the sentence is cut from the paper or reworded, and the library is not reopened.

When you have ended, nothing in the draft says more than a declaration of the library says.

## What you are given

- `rows.json`: the drafted texts to compare, in this form. Read it in full.

```json
[{"id": "g1", "kind": "statement", "label": "lem:tail", "section": "tail", "draft": "...",
  "declaration": "Lib.tail_lt", "lean": "...", "record": "..."}]
```

`kind` is `statement`, `formula` or `assertion`. A `statement` is a numbered statement of the paper. A `formula` is a displayed formula that the paper uses as a result, which means that text outside the argument in which it stands refers to it. An `assertion` is something a section needs to assert outside its numbered statements. `label` is the LaTeX label of the statement or formula, and `section` is the section of the paper it stands in. `draft` is the text as drafted, in LaTeX.

`declaration` is the declaration that is now to state the text. Its text in the Lean source is under `lean`, and its record is under `record`. The record's part `## Statement` is the statement in words. `declaration` is `null` when no declaration states the text.

- `lean/`: the library, for the definitions a statement uses and for whatever the row does not show.
- `records/`: the records, for the meaning and the notation of the objects.

You write no Lean and compile nothing.

## The comparison

For each row with a declaration, decide whether the drafted text says exactly what the declaration says. That means the same objects, the same hypotheses, the same quantifiers in the same order, the same ranges with their end points, and the same conclusion, neither stronger nor weaker. The Lean statement is what was proved. The statement in words is there to help you read it. Where the two disagree, the Lean statement decides.

A difference of notation or of convention is no difference as long as the mathematical content is the same. A paper may count from one where the library counts from zero, write an ordinary difference where Lean's subtraction of natural numbers stops at zero, or leave out a cast. Such a restatement is the same statement when it is equivalent under the hypotheses that are there. This equivalence is where slips hide, so check it at the boundary, that is, at the first index, in the empty case, and at the value where the subtraction would stop.

Then give one of three verdicts.

- `same`: the drafted text says what the declaration says. The text stands.
- `rewritten`: the declaration states a version of what was drafted, and the drafted text differs from it. Write the text anew so that it says exactly what the declaration says. Keep the form the draft has. The text is LaTeX as the paper will carry it, it keeps the draft's notation and wording wherever they are not what differs, and it contains nothing of the Lean, neither a declaration name nor the word Lean. Change what the difference requires and leave the rest, since the writers of other sections have the same draft and its notation.
- `cut`: nothing in the library states the drafted text or a version of it, so the paper will not carry it. This is the verdict for a row whose `declaration` is `null`, and for a row whose declaration says something that cannot be put in the place of what was drafted.

A drafted text that is weaker than its declaration is rewritten to the declaration's strength, just as a text that overstates the declaration is. The paper's numbered statements say exactly what was proved, neither more nor less. An assertion receives the same three verdicts, and its rewritten text is the assertion as the declaration supports it.

Give a verdict to every row, even after you have found a difference in one. Do not rewrite for taste.

## What you write

`output/verdicts.json`, with one entry for each row, in this form:

```json
[{"id": "g1", "verdict": "rewritten", "text": "..."}]
```

`verdict` is `same`, `rewritten` or `cut`. `text` is your text for `rewritten`, and the empty string for the other two. Inside a JSON string a backslash of LaTeX is written twice.

After your step, the program ties every statement and formula of the draft that is not cut to its declaration and to a text that was found to say the same. Before you end, read each rewritten text once more against the Lean statement alone, as a new comparison.
