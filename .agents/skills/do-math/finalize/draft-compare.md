# Compare affected draft passages with the library

The editors have finished revising the Lean library. Before the program freezes it, decide which passages of the draft the library now supports. You can keep, rewrite or cut each assigned passage. The library itself is fixed for this comparison.

## Identify the passage and its evidence

Read all of `rows.json`. Some passages need another look because a declaration changed or disappeared, or because a reader reported a difference between a record and Lean. Others concern gaps in the draft. A gap records a request for a result. The original draft may have needed a missing step, or a source reader may have proposed a stronger form of a result the library already proved.

Work from the assigned rows and the current files in `lean/` and `records/`. The Lean reference at the end explains where to find definitions. You have only the assigned passages, and some may have missed an earlier comparison. Do not write or compile Lean.

The example below shows a row for a numbered result. For each `id`, use the passage and evidence in `rows.json`, even if the same `id` appears in the example.

```json
[{"id": "g1", "kind": "statement", "label": "lem:tail", "section": "tail", "draft": "...",
  "declaration": "Lib.tail_lt", "lean": "...", "record": "..."}]
```

The `section` and, where present, LaTeX `label` locate the passage. Read `draft` according to its `kind`.

* A `statement` is a numbered result. A `formula` is a display used as a result outside the argument containing it. For both, `draft` gives the proposed LaTeX.
* An `assertion` is a separate claim the section needs. You may receive it in words without a label.

The row gives the assigned public name in `declaration`, the declaration itself in `lean` and its written account in `record`. Open the library for definitions and the records for notation. A numbered statement or formula can still have its original wording even when the assigned declaration now proves more. If a request went unfulfilled, the row may instead point to the original result. Compare the supplied text with the declaration in that row.

If `declaration` is `null`, use `cut`. The row supplies no supporting declaration. This verdict concerns support in the library, regardless of whether the claim is true.

## The comparison

For each row with a declaration, decide whether the drafted text says exactly what the declaration says. Compare the objects, hypotheses, order of quantifiers, ranges and endpoints. Require the same conclusion, with every constant and bound intact. For a definition, check the defining expression itself. Use the record’s `## Statement` when present to interpret the notation. Where the record and Lean disagree, follow Lean.

A change of convention preserves a statement only when the two formulations agree under its actual hypotheses. Check the cases where a difference would show up. For example, natural-number subtraction gives $a-b=0$ when $a<b$. If the draft uses ordinary subtraction, check whether the hypotheses rule out that case.

Choose a verdict for each passage you can check. If you cannot perform the comparison, omit the verdict for that row. The program rejects an incomplete comparison and cannot freeze the library without the required decisions. Reserve `cut` for a row you checked.

- `same` keeps text that already states the declaration exactly.
- `rewritten` replaces the text with the version the declaration establishes. Use this verdict when the declaration answers the same mathematical question but the drafted formulation misstates the answer. Correct an understatement as well as an overstatement. Keep the draft’s notation and unaffected wording. Return LaTeX without Lean names or references to Lean.
- `cut` drops a passage when there is no assigned declaration or you cannot justify a replacement. If using the declaration would change the subject of the passage, cut it. Matching notation alone does not establish that two quantities are the same.

### Where your verdict goes

For a numbered statement or a displayed formula, the program copies your replacement text into the adjusted draft. For a separate assertion it keeps your replacement wording only in the verdict file. A `same` or `rewritten` verdict on that assertion gives the paper team a link to the declaration. The writer must be able to recover the result from that declaration without seeing your wording. A `cut` removes the link.

## What you write

Write your verdicts in `output/verdicts.json`. Use the `id` from the corresponding row in `rows.json`. This example shows how to report a rewrite of the sample passage above.

```json
[{"id": "g1", "verdict": "rewritten", "text": "..."}]
```

`verdict` is `same`, `rewritten` or `cut`. For `rewritten`, give the complete replacement in `text`. Use the empty string for the other two verdicts. Double each LaTeX backslash inside a JSON string.

Before submitting, compare each rewrite once more with the Lean statement alone. A complete submission gives exactly one verdict per row, including `cut` for every row without a declaration.
