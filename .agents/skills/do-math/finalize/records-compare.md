# Check the assigned records against Lean

Independently compare every record in `todo.json` with the current library and correct the differences yourself. Readers will rely on these records to understand the selected proof through `{{main}}` to `{{root}}`. Paper writers may have only the record to explain a step in the proof. A true observation in the wrong section can even become an extra assertion in a numbered theorem.

Work through the whole assignment after finding an error. If you cannot finish a comparison, return the record with any corrections you could make and identify the unchecked portion in your verdict.

## What you are given

- `todo.json`: the declarations whose records you compare, each with its `file` under `lean/` and the path of its `record`. The field `why` says why the record was written:
  - `new`: the declaration had no record.
  - `changed`: the declaration had changed since its earlier record was written.
  - `names a declaration that is gone`: its earlier record named a declaration that the library no longer has.
  - `claims what Lean did not confirm`: its earlier record claimed under `proves` or `refutes` what Lean did not confirm for the library as it now stands.
  - `its statement in words says something that its Lean statement does not`: a comparison of the paper's draft with the library found this, and the entry gives what it found under `disagreement`.
  - `the source that its header named was taken out`: the source reader removed `source`. The paper now needs the proof in words, even if the earlier record gave only a citation.

```json
[{"declaration": "Lib.count_le", "file": "Lib/Count/Basic.lean", "why": "changed", "record": "records/Lib/count_le.md"}]
```

When the earlier record had a `proves` or `refutes` key, `confirmed` tells you whether Lean confirmed that relation in the current library. The flag stays in `todo.json` even if the writer removed the key. A value of `false` applies only to the earlier relation. Check the current header and proof on their own merits and leave source verification to the source reader.

- `records/`: all records, those of your list in the form their writer left them.
- `lean/`: the whole library.
- `records-format.md` contains “The record” and “Weight: units and steps”. Read both sections first. Apply the package instructions below to the records in this assignment.

Do not write or compile Lean.

## What to compare, for every record of the list

Read the declaration in its Lean file, statement and proof, with the private declarations the proof uses. Then read the record against it.

- **The statement.** Does `## Statement` say exactly what the Lean statement says? Check every hypothesis, every range and its end points, every quantifier and its order, every constant digit for digit, and strict against non-strict. Where the record restates a convention of the proof assistant in ordinary terms, such as subtraction of natural numbers, a cast, or an index that starts at zero, is the restatement equivalent under the hypotheses that are there? Check the boundary cases one by one. A true assertion that the Lean statement does not make does not belong in `## Statement` either. A sentence such as "for $R = 0$ both sides are $0$", or the value of a quantity at a boundary row, is true, and comparers passed such sentences for that reason. The paper then copied one into a numbered statement that Lean had not proved in that form. Move such a sentence to `## Explanation`, or take it out. `## Description` can be shorter, but it must still identify the result accurately when read on its own.
- **The proof.** Does `## Proof` follow the Lean proof, with the same case distinction, the same lemmas at the same places and the same route? Is every public declaration it names one that the Lean proof uses, with the contribution it is said to make? Is the content of every private lemma the proof uses told, with its argument, and told correctly? Is there a step in the record that the Lean does not have, or a step of the Lean that the record passes over where the argument could fail? For a statement established by evaluating a finite check, do the ranges, the counts, the arithmetic and the statement that turns the result into the mathematical fact agree with the Lean definitions of the check? A sentence that says which tactic or lemma establishes a step in the Lean, without an account in words, marks a step that the writer could not follow. Where you can follow the step, put the account in its place. Where you cannot, the sentence stays.
- **The explanation.** Is every factual remark true? Such remarks say what the declaration is used for and by which declaration, where a hypothesis is needed, how much room a constant leaves, what would fail without a condition, or how the statement relates to another. Check each remark on the Lean. A remark that you cannot check, because nothing in the library settles it, does not stay in the record as a fact.
- **Citations.** Leave `source`, `## Literature` and claims attributed to cited works unchanged. A separate reader checks the sources. Check the mathematical reasoning in the library, including the proof of a result whose record names a source.
- **Uses elsewhere.** Check each example of how another declaration uses this one. Remove counts and claims of exclusivity, even if true now. Later edits elsewhere can invalidate them without changing this record. A count within the declaration's own proof can stay if you verified it.

- **The header and the form.** Check these points.
  - The weight agrees with the criteria of `records-format.md` for the role the declaration has in the proof now. For an existing record, change the weight only when the present role clearly requires it. A paper can number a step or leave a unit unnumbered with a reason.
  - The optional keys `proves` and `refutes` are mutually exclusive. Keep only a relation confirmed in this library. The writer’s submission already passed the program’s check of those keys.
  - The `short` name says what the thing is.
  - Every symbol is defined, or referred to a record that defines it.
  - Every declaration named between backticks is one that the library has.
  - No Lean name of a private declaration appears.
- **One proof, presented by itself.** No sentence about the research, its sessions or reviews, another proof, or this run, as the common text requires.

Compare every record of your list, even after you have found something in one of them. If you set out to raise a point and find on checking that the record was right, drop the point.

## What to do with a difference

You correct it. No session comes after you to act on a report, so a difference that you describe and leave is published.

Where the Lean settles a matter of fact, such as a wrong constant, range or index, a strict sign written as non-strict, or a declaration named that is not the one used, change the words or the formula. Where the difference is larger, such as a proof told by another route than the Lean's, the argument of a private lemma missing, or an explanation that rests on a wrong idea of what the statement is for, write that part again from the Lean. Where a remark of the explanation cannot be borne out, take it out. A corrected record is held to everything a written record is held to. It keeps the form of `records-format.md`, its notation agrees with the records around it, and it reads well for someone who has that record alone.

## What you write

- `output/verdicts.json`, with one entry for each entry of `todo.json`, in this form:

```json
[{"declaration": "Lib.count_le", "verdict": "agrees", "difference": ""}]
```

Use `agrees` with an empty `difference` only after checking the entire record within your remit and finding no difference. Otherwise use `corrected`. In `difference`, describe each discrepancy, the correction and where the Lean establishes it.

There is no separate verdict for an incomplete comparison. Use `corrected` even if the file itself is unchanged. In `difference`, state explicitly what you could not check and why. The program preserves this text in `decisions.md`.

For each `corrected` verdict, return the entire record. Prefix the exact `record` path with `output/`, for example `output/records/Lib/count_le.md`.

The program requires a verdict for every listed record and requires every record to parse. Check the corrected records with the parser:

```text
"{{python}}" -B -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```
