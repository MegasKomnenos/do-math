# Write records for the selected proof

Write a record for each declaration in `todo.json`. Explain the statement and argument so a mathematician can follow them without opening the Lean source. The paper’s writers receive the public statements and records, but they don’t see the Lean proofs.

The package presents a proof of `{{root}}` with `{{main}}` as its main theorem. These names may refer to the same declaration. Base your account on the current Lean files. An earlier record may explain why a lemma matters, but the proof may have changed even if the statement reads exactly as before.

If you find a problem in the library, describe the declaration as it stands. Report the problem separately in `findings.json`. Do not write or compile Lean.

## Find the declaration and its earlier record

Read `todo.json` for your assignments. The example below shows a row for a declaration that already has a record.

```json
[{"declaration": "Lib.count_le", "file": "Lib/Count/Basic.lean", "why": "changed", "record": "records/Lib/count_le.md"}]
```

In each row, `file` gives the path to the module under `lean/`. The `record` field gives the path to the previous record or `null` if you’re writing a new one.

Read each assigned module in full, including private helpers and their proofs. Follow dependencies into the rest of `lean/` as needed. Other sessions may be rewriting records at the same time, so check anything you use from `records/` against the current Lean files.

Read both sections of `records-format.md` for the format and the distinction between units and steps. If that guide differs from the package instructions here, follow these instructions. In particular, a separate reader checks cited works and handles changes to citations.

### Why this record needs attention

The `why` field gives one reason for the assignment. Several reasons may apply, so read any `disagreement` in the row even if `why` gives a different reason. Always write the complete record.

- `new` means there’s no existing record. For `changed`, the name is new to the library or the source, elaborated statement, dependencies or proof completeness changed. Even an unchanged tactic can use a different lemma after an import changes. Check the notation and reconstruct the argument from the current library.
- `names a declaration that is gone` points to a reference in backticks or in the header. Check which result, if any, now serves the same purpose.
- `claims what Lean did not confirm` concerns an old `proves` or `refutes` relation. Omit that key.
- `its statement in words says something that its Lean statement does not` flags a possible overstatement in the record. Check the draft reader’s report against the declaration.
- `the source that its header named was taken out` means the source reader has already removed `source`. The earlier proof may have consisted entirely of that reference. Supply the mathematical proof from Lean. Preserve the remaining citations exactly or omit a sentence that no longer applies. No further source check is scheduled for this rewrite.

## Writing a record

Use the notation of the surrounding records, especially those for definitions. Write formulas in LaTeX between dollar signs. Readers may open a record on its own, so define each symbol or name the record that defines it.

### Choose the header fields

Choose `weight` according to the declaration’s role in the selected proof. Keep the old weight unless that role has changed. A `unit` normally receives a number in the paper. A `step` normally appears within another proof. The planner can make exceptions with a reason. Supply a brief mathematical name in `short` for the dependency map.

Both `proves` and `refutes` are optional. Never use both. When the earlier header has one, `confirmed` in `todo.json` tells you whether Lean confirmed the same statement (`proves`) or its negation (`refutes`). Retain that key only for a surviving target with `confirmed` true. Do not introduce a new relation.

### Preserve citations

Preserve any `source` key, `## Literature` section and attributions you received. If the source reader has already removed the header citation, follow the exception above. Add no sources.

Distinguish claims attributed to a work from what the current Lean proof establishes. If they appear to differ, state the declaration exactly as it stands and let the source reader verify the attribution.

A paper writer may be able to cite a work in place of a proof. Your record must still explain the Lean proof in full. The writer may need that account if the source reader removes the citation.

### State the result

In `## Description`, use the library’s terms to identify the objects and explain what the result establishes. Give readers enough information to recognize the result in a list. Keep the qualifications that make the claim true. The full statement belongs in the next section.

In `## Statement`, match the Lean proposition or definition exactly. Give all hypotheses, ranges, endpoints and constants. Preserve the order of the quantifiers and the distinction between strict and non-strict bounds.

Check any change of convention under the stated hypotheses. For instance, if $a<b$, natural-number subtraction gives $a-b=0$ while ordinary subtraction gives a negative number. If the hypotheses allow such inputs, state the convention the library uses.

Even a true observation about a boundary case can change the theorem if you include it in `## Statement`. Put useful observations you can verify in `## Explanation`.

### Explain the formulation

In `## Explanation`, help readers understand the formulation and why the result matters. If you changed the notation or conventions, explain why the two formulations agree. Check each factual remark against the current Lean files, including any claim about why a hypothesis is needed. The separate source reader handles attributions to cited works.

If another proof illustrates why this result matters, name that proof and explain how it uses the result. Leave out counts of uses by other declarations and claims that you’ve listed every use, even if they’re accurate now. An editor can change those proofs without touching this record.

You can still describe exactly how this declaration’s own proof uses a hypothesis or how often it applies a particular lemma.

### Reconstruct the proof

For a theorem, reconstruct the actual Lean argument in `## Proof`. A mathematician should be able to check it using this record and the statements of the public results it names.

Give each public declaration’s Lean name in backticks where you use it and explain what follows from it. When you use a private lemma, give its claim and argument at that point without using its private name.

Explain how the proof overcomes the main difficulty in enough detail for readers to check the step. For a routine calculation, the result and method may suffice. If a finite check establishes the result, describe what it computes, the range and arithmetic it uses and why the outcome implies the claim.

If you can’t follow part of the Lean proof, explain the argument as far as you can. Identify the step you couldn’t explain and the tactic or lemma that establishes it in Lean. Disclose the gap in the record and report the declaration under `other` in `findings.json`.

## Report problems in the library

Before the last round of Lean edits, your findings can reach the editors responsible for the affected modules. The fixed definition modules can’t change. After the last round, the program records new findings in `decisions.md` for the user.

Write one entry per finding in `output/findings.json`. Return `[]` if you found no problems. The example below shows how to report a finding about a hypothesis.

```json
[{"declaration": "Lib.count_le", "kind": "hypothesis", "detail": "..."}]
```

Name a public declaration in `declaration`. For a private helper, name a public declaration that relies on it. If none does, choose one from the same module. Identify the helper in `detail`.

Choose `kind` according to what you found. Use `hypothesis` for an unnecessary or overly strong assumption, `conclusion` for an unused conclusion or result, `comment` for a problem with a comment and `other` for anything else.

In `detail`, identify where the problem occurs and give enough evidence for a reader to assess it. If you think a hypothesis can be weakened, explain which step appears to require it and why the weaker form would suffice. Distinguish what you established from what you couldn’t follow.

To judge whether a result is unused, consider its role in the argument. The root or main theorem can be a result in its own right even if no other proof invokes it. A theorem with many callers may still have a conclusion none of them uses.

Report an apparently unused result or conclusion under `conclusion`. A lack of callers alone is no reason to request removal. Explain where you looked for uses and any role the result still plays in compilation or in understanding the argument.

## Return and check the records

For an existing record, prefix the exact `record` path with `output/`, as in `output/records/Lib/count_le.md`. For a new record, use `'output/records/' + canon.name_path(full_name) + '.md'`. The function converts the declaration name to a path, including any encoding needed for filenames. For example, `Aux` becomes `Aux%` and a literal `%` becomes `%25`.

Run the following command on the record files you wrote. Replace `<record.md>...` with their paths. In PowerShell, put `&` before the quoted Python path. The command also shows how to import `canon` if you need `canon.name_path`.

```text
"{{python}}" -B -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```

Make sure you returned exactly the assigned records and that their source keys exist in `bibliography.bib`. Read each record on its own. Check that readers can tell what the declaration says, how the argument works and which results it uses.
