# Compare affected draft passages with the library

The editors have finished revising the Lean library. Before the program freezes it, decide which passages of the draft the library now supports. You can keep, rewrite or cut each assigned passage. The library itself stays fixed during this comparison.

## Identify the passage and its evidence

Read `rows.json` in full. Some passages need another look because a declaration changed or disappeared, or because a reader reported a difference between a record and Lean.

Other passages concern gaps in the draft. Each gap records a request for a result. The original draft may have needed a missing step, or a source reader may have proposed a stronger form of a result the library already proved.

Work from the assigned rows and the current files in `lean/` and `records/`. The Lean reference at the end explains where to find definitions. You have only the assigned passages, and some may have missed an earlier comparison. Do not write or compile Lean.

The example below shows a row for a numbered result. For each `id`, use the passage and file locations in your own `rows.json`.

```json
[{"id": "g1", "kind": "statement", "label": "lem:tail", "section": "tail", "draft": "...",
  "declaration": "Lib.tail_lt", "lean": "lean/Lib/Tail.lean", "span": [12, 0, 18, 7], "record": "records/Lib/tail_lt.md"}]
```

Use `section` and the LaTeX `label`, if present, to locate the passage. Read `draft` according to its `kind`.

* A `statement` is a numbered result. A `formula` is a display used as a result outside the argument containing it. For both, `draft` gives the proposed LaTeX.
* An `assertion` is a separate claim the section needs. You may receive it in words without a label.

If `declaration` is `null`, use `cut`. The row supplies no supporting declaration. This verdict concerns support in the library, regardless of whether the claim is true.

Otherwise, open the file at `lean` and locate the public name in `declaration`. The four numbers in `span` give the first line and column and the last line and end column. Lines start at 1 and columns at 0. Stop just before the end column. Open the file at `record` for the written account unless that field is `null`. Consult the library for definitions and the records for notation.

A numbered statement or formula may retain its original wording even when the assigned declaration now proves more. If a request went unfulfilled, the row may point to the original result. Check each passage against its assigned declaration, even when several rows refer to the same files.

## The comparison

For each row with a declaration, decide whether the draft says exactly what the declaration says. Compare the objects, hypotheses, order of quantifiers, ranges and endpoints. Require the same conclusion, with every constant and bound intact. For a definition, check the defining expression itself.

Use the record’s `## Statement` to interpret the notation when that section is present. If the record and Lean disagree, follow Lean.

A change of convention preserves a statement only if the two formulations agree under its actual hypotheses. Check the cases where a difference would show up. For example, natural-number subtraction gives $a-b=0$ when $a<b$. If the draft uses ordinary subtraction, check whether the hypotheses rule out that case.

Choose a verdict for each passage you can check. If you can’t perform the comparison, omit the verdict for that row. The program rejects an incomplete comparison and can’t freeze the library without the required decisions. Reserve `cut` for a row you checked.

- `same` keeps text that already states the declaration exactly.
- `rewritten` replaces the text with the version the declaration establishes. Use this verdict when the declaration answers the same mathematical question but the draft misstates the answer. Correct understatements as well as overstatements. Keep the draft’s notation and unaffected wording. Return LaTeX without Lean names or references to Lean.
- `cut` drops a passage when there’s no assigned declaration or you can’t justify a replacement. If using the declaration would change the subject of the passage, cut it. Matching notation alone doesn’t establish that two quantities are the same.

### Where your verdict goes

For a numbered statement or a displayed formula, the program copies your replacement text into the adjusted draft. For a separate assertion, it keeps your replacement wording only in the verdict file.

A `same` or `rewritten` verdict on that assertion gives the paper team a link to the declaration. The writer must be able to recover the result from that declaration without seeing your wording. A `cut` removes the link.

## What you write

Write your verdicts in `output/verdicts.json`. Use the `id` from the corresponding row in `rows.json`. This example shows how to report a rewrite of the sample passage above.

```json
[{"id": "g1", "verdict": "rewritten", "text": "..."}]
```

Set `verdict` to `same`, `rewritten` or `cut`. For `rewritten`, give the complete replacement in `text`. Use the empty string for the other two verdicts. Double each LaTeX backslash inside a JSON string.

Before submitting, compare each rewrite once more with the Lean statement alone. A complete submission gives exactly one verdict per row, including `cut` for every row without a declaration.
