# Check the assigned records against Lean

Independently check the mathematics in each record listed in `todo.json` and correct any discrepancies. The paper’s writers rely on these records to understand the proofs. They may also take a numbered theorem directly from the statement in a record. Even a true observation added there can change what the paper claims.

The package presents a proof of `{{root}}` with `{{main}}` as its main theorem. These names may refer to the same declaration. Check the argument in Lean even if the record cites a source for the theorem. You have no bibliography, so leave source verification to the source reader. Do not write or compile Lean.

## Identify the version to check

Read “The record” and “Weight: units and steps” in `records-format.md`. Use the format and mathematical criteria given there. Follow this assignment for the treatment of sources and the scope of your corrections.

You have the full library and the current set of records, including the work of other writers. Open `todo.json` to see which records you’re assigned to check. Here’s an example of one row.

```json
[{"declaration": "Lib.count_le", "file": "Lib/Count/Basic.lean", "why": "changed", "record": "records/Lib/count_le.md"}]
```

For each row in `todo.json`, open the writer’s submission at the path in `record`. Under `lean/`, open the module named in `file`.

The `why` field refers to the **earlier** record. Use it to locate a possible problem, then check whether the writer has already fixed it.

* `new` means there was no record. For `changed`, the name is new to the library or the source, elaborated statement, dependencies or proof completeness changed. Even if the declaration looks unchanged, check the notation and which lemmas the proof now uses.
* `names a declaration that is gone` flags an obsolete reference in the earlier text or header.
* `claims what Lean did not confirm` concerns an earlier `proves` or `refutes` key. If the earlier header had one of these keys, `confirmed` tells you whether Lean confirmed that relation in the current library. The flag stays in `todo.json` even if the writer removed the key. A value of `false` applies only to the earlier relation.
* `its statement in words says something that its Lean statement does not` flags a possible overstatement in `## Statement`. Read the report in `disagreement` whenever it’s present, even if `why` gives another reason.
* `the source that its header named was taken out` means the source reader removed `source`. Check that the record now explains the Lean proof even if the earlier version gave only a citation.

## Compare the mathematics

Read the Lean declaration, the definitions it uses and the argument, including the private lemmas. Compare the record with what the declaration says and what the proof actually does.

### Statement and description

Compare the hypotheses, ranges, endpoints, order of quantifiers, constants and strictness of inequalities. Check that any change of convention is valid under the actual hypotheses, including at the boundaries.

Remove extra assertions from `## Statement` even if they’re true. For example, a theorem may state an inequality without asserting that both sides vanish at an endpoint. If you can verify that observation and it helps, put it in `## Explanation`. Check that `## Description` still identifies the result accurately on its own.

### Proof

Trace the cases and inferences. Check what each public lemma contributes and whether the record gives the statement and argument of every private lemma used. For a finite check, verify the range, counts, arithmetic and how the result of the computation implies the claim.

If the record names a tactic in place of an argument, the writer may have been unable to explain that step. Supply the explanation if you can. Otherwise, preserve the qualification and describe the limitation in your verdict.

### Explanation and citations

Check the writer’s explanations against the library. Remove any unsupported claim about why a condition matters or how two results relate.

Leave `source`, `## Literature` and claims attributed to cited works unchanged. A separate reader verifies sources. For a rewrite after removal of a header citation, that check has already taken place.

Check any deduction the record makes from a quoted theorem. If a claim about the source prevents you from reconciling the record with Lean, explain the limitation in `difference`.

Check each example of how another declaration uses this one. Keep the explanation of what the result contributes. Remove counts of uses by other declarations and claims that the record lists every use. Edits elsewhere can invalidate those details without triggering another review of this record. You can keep a count within the declaration’s own proof if you verified it.

## Check the record as a whole

Use `records-format.md` to check the weight against the declaration’s role in this proof. Change an existing weight only if the current role clearly requires it. A paper can number a step or leave a unit unnumbered with a reason. Make sure `short` identifies the object or result for a reader of the dependency map.

Judge the current header on its own merits. The optional keys `proves` and `refutes` are mutually exclusive. The program has checked any such key in the submitted record against the current library. Keep only a confirmed relationship. Do not introduce a new one.

Make sure the record defines its symbols or points to records that do. Check local names in backticks against public declarations in `lean/`. Omit private names. For a result credited to an imported library, check the name in that library if available. Disclose any limits on that check.

Keep the explanation focused on the selected proof. Leave out research sessions, reviews, other approaches and the packaging process.

## What to do with a difference

Verify a suspected discrepancy against the Lean library before changing the record. For a correction, the program uses the full record you return. The user receives your explanation separately. Check the entire batch even after finding an error.

Fix a local error where it occurs. If the writer followed a different proof or missed an essential argument, reconstruct that part from Lean. Then read the whole record on its own. Keep the format in `records-format.md` and the notation of the surrounding records.

## What you write

Write `output/verdicts.json` with one verdict per row of `todo.json`. Use the declaration name from that row. This example shows how to report agreement.

```json
[{"declaration": "Lib.count_le", "verdict": "agrees", "difference": ""}]
```

Use `agrees` with an empty `difference` only after checking the entire record within the scope of this assignment and finding no difference. Use `corrected` in both of the following cases.

* If you found discrepancies, describe each one in `difference` and explain how you corrected it and where to check the correction in the Lean files.
* If you couldn’t finish the comparison, say in `difference` exactly what you couldn’t check and why. Use `corrected` even if the record is unchanged. There’s no separate verdict for an incomplete check.

The program preserves your explanation in `decisions.md`.

For each `corrected` verdict, return the entire record. Prefix the exact `record` path with `output/`, for example `output/records/Lib/count_le.md`.

The program requires a verdict for every listed record, and every record must parse. If you return any records, run the parser on those files. Replace `<record.md>...` with their paths. In PowerShell, put `&` before the quoted Python path.

```text
"{{python}}" -B -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```
