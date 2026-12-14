# Write records for the selected proof

Write a record for each declaration in `todo.json`. Explain the statement and argument so a mathematician can follow them without opening the Lean source. The paper’s writers receive the public statements and records, but they don’t see the Lean proofs.

The package presents a proof of `{{root}}` with `{{main}}` as its main theorem. These names may refer to the same declaration. Base your account on the current Lean files. An earlier record may explain why a lemma matters, but the proof may have changed even if the statement reads exactly as before.

If you find a problem in the library, describe the declaration as it stands and report the problem separately in `findings.json`. Do not write or compile Lean.

## Find the declaration and its earlier record

Read `todo.json` for your assignments. The example below shows a row for a declaration that already has a record.

```json
[{"declaration": "Lib.count_le", "file": "Lib/Count/Basic.lean", "why": "changed", "record": "records/Lib/count_le.md"}]
```

In each row, `file` gives the path to the module under `lean/`. The `record` field gives the path to the earlier record or `null` if you’re writing a new one.

Read each assigned module in full, including private helpers and their proofs. Follow dependencies into the rest of `lean/` as needed. Other sessions may be rewriting records at the same time, so check anything you take from `records/` against the current Lean.

Read both sections of `records-format.md` for the format and the distinction between units and steps. If the shared guide and these instructions differ, follow the package instructions here. In particular, a separate reader checks the cited works and handles changes to citations.

### Why this record needs attention

The `why` field gives one reason for the assignment. More than one can apply, so read any `disagreement` in the row even if `why` gives a different reason. In every case write the whole record.

- `new` means there is no existing record. For `changed`, the earlier library lacks a matching declaration under this name with the same source text.
- `names a declaration that is gone` points to a reference between backticks or in the header. Check which result, if any, now does that work.
- `claims what Lean did not confirm` concerns an old `proves` or `refutes` relation. Leave that key out.
- `its statement in words says something that its Lean statement does not` flags a possible overstatement in the record. Check the draft reader’s report against the declaration.
- `the source that its header named was taken out` means the source reader has already removed `source`. The earlier proof may have consisted entirely of that reference. Supply the mathematical proof from Lean. Preserve remaining citations exactly or omit an inapplicable sentence. No further source check is scheduled for this rewrite.

## Writing a record

Use the notation of the surrounding records, especially the definitions. Write formulas in LaTeX between dollar signs. Readers may open a record on its own, so define each symbol or name the record that defines it.

### Choose the header fields

Choose `weight` for the declaration’s role in the selected proof. Keep the old weight unless that role changed. A `unit` normally receives a number in the paper. A `step` normally appears within another proof. The planner can make exceptions with a reason. Supply a brief mathematical name in `short` for the dependency map.

Both `proves` and `refutes` are optional. Never use both. When the earlier header has one, `confirmed` in `todo.json` tells you whether Lean confirmed the same statement (`proves`) or its negation (`refutes`). Retain that key only for a surviving target with `confirmed` true. Do not introduce a new relation.

### Preserve citations

Preserve any `source` key, `## Literature` section and attributions you received. If the source reader has already removed the header citation, follow the exception above. Add no sources.

Separate claims attributed to a work from what the current Lean proof establishes. If the two appear to differ, state the declaration exactly as it stands and leave verification of the attribution to the source reader.

A paper writer may be able to cite a work in place of a proof. Your record must still explain the Lean proof in full. The writer may need that account if the source reader removes the citation.

### State the result

In `## Description`, use the library’s terms to identify the objects and say what the result establishes. Give readers enough information to recognize it in a list. Preserve qualifications needed to keep the claim true. The full statement belongs in the next section.

In `## Statement`, match the Lean proposition or definition exactly. Give all hypotheses, ranges, endpoints and constants. Preserve the order of quantifiers and the distinction between strict and non-strict bounds. Check any change of convention under the stated hypotheses. For instance, if $a<b$, natural-number subtraction gives $a-b=0$ where ordinary subtraction gives a negative number. If such inputs are possible, state the convention the library uses.

Even a true claim about a boundary case can change the theorem if you include it in `## Statement`. Put useful observations you can verify in `## Explanation`.

### Explain the formulation

In `## Explanation`, help the reader understand the formulation and why the result matters. If you changed the notation or conventions, explain why the two formulations agree. Check each factual remark against the current Lean, including any claim about why a hypothesis is needed. The separate source reader handles attributions to cited works.

When another proof illustrates why the result matters, explain how that proof uses it. Avoid counts of uses and claims that you have listed them all. Other proofs may change without triggering a rewrite of this record. You can still describe exactly where this proof itself uses a hypothesis or how many times it applies a lemma.

### Reconstruct the proof

For a theorem, use `## Proof` to reconstruct the argument that the Lean proof actually uses. A mathematician should be able to check it from this record and the statements of the public results it names. Give each public declaration’s Lean name in backticks where you use it and say what follows from it. Where a private lemma does some of the work, include its claim and argument at that point without using its private name.

Explain how the proof overcomes the main difficulty in enough detail for a reader to check the step. For a routine calculation, the result and method may suffice. When a finite check establishes the result, describe what is computed, the range and arithmetic, and why the outcome implies the claim.

If you cannot follow part of the Lean proof, explain the argument as far as you can. Identify the step you could not explain and the tactic or lemma that establishes it in Lean. Disclose the gap in the record and report the declaration under `other` in `findings.json`.

## Report problems in the library

Before the last round of Lean edits, your findings can reach the editors responsible for the affected modules. The fixed definition modules cannot change. After the last round, the program records new findings in `decisions.md` for the user.

Write one entry per finding in `output/findings.json`. Return `[]` if you found no problems. The example below shows the format for a finding about a hypothesis.

```json
[{"declaration": "Lib.count_le", "kind": "hypothesis", "detail": "..."}]
```

Name a public declaration in `declaration`. For a private helper, use a public declaration that relies on it or, if none does, one from the same module. Identify the helper in `detail`.

Choose `kind` according to what you found. Use `hypothesis` for an unnecessary or overly strong assumption, `conclusion` for an unused conclusion or result, `comment` for a problem with a comment and `other` for anything else.

In `detail`, identify where the problem occurs and give enough evidence for a reader to assess it. If you think a hypothesis can be weakened, explain which step appears to require it and why the weaker form would suffice. Distinguish what you established from what you could not follow.

When assessing whether a result is unused, consider its role in the argument. The root or main theorem can be a result in its own right even if no other proof calls it. A theorem with many callers may still have a conclusion none of them uses. Report an apparently unused result or conclusion under `conclusion`. A lack of callers alone is no reason to request removal. Explain where you looked for uses and any role the result still plays in compilation or in understanding the argument.

## Return and check the records

For an existing record, prefix the exact `record` path with `output/`, as in `output/records/Lib/count_le.md`. For a new record, use `'output/records/' + canon.name_path(full_name) + '.md'`. The function converts the declaration name to a path, including any encoding needed for file names. For example, `Aux` becomes `Aux%` and a literal `%` becomes `%25`.

Run the following command on the record files you wrote. Replace `<record.md>...` with their paths. In PowerShell, put `&` before the quoted Python path. The command also shows how to import `canon` if you need `canon.name_path`.

```text
"{{python}}" -B -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```

Check that you returned exactly the assigned records and that their source keys exist in `bibliography.bib`. Read each record on its own. Check that the reader can tell what the declaration says, how the argument works and which results it uses.
