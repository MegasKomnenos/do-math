# Check the assigned records against Lean

Check the mathematics in each record listed in `todo.json` independently and correct any discrepancies you find. The paper’s writers rely on these records to understand the proofs. They can also take a numbered theorem directly from the statement in a record. Even a true observation added there can change what the paper claims.

The package presents a proof of `{{root}}` with `{{main}}` as its main theorem. These names may refer to the same declaration. Check the argument in Lean even when the record cites a source for the theorem. You have no bibliography, so leave source verification to the source reader. Do not write or compile Lean.

## Identify the version to check

Read “The record” and “Weight: units and steps” in `records-format.md`. Use the format and mathematical criteria there. Follow this assignment for the treatment of sources and the scope of your corrections.

You have the full library and the current set of records, including the work of other writers. Open `todo.json` to see which records you’re assigned to check. Here’s an example of one row.

```json
[{"declaration": "Lib.count_le", "file": "Lib/Count/Basic.lean", "why": "changed", "record": "records/Lib/count_le.md"}]
```

For each row in `todo.json`, open the writer’s submission at the path in `record`. Under `lean/`, open the module named in `file`.

The `why` field refers to the **earlier** record. Use it to locate a possible problem, then check whether the writer has already fixed it.

* `new` means there was no record. For `changed`, the earlier library lacked a declaration with this name and the same source text.
* `names a declaration that is gone` flags an obsolete reference in the earlier text or header.
* `claims what Lean did not confirm` concerns an earlier `proves` or `refutes` key. When an earlier header had one of these keys, `confirmed` tells you whether Lean confirmed that relation in the current library. The flag stays in `todo.json` even if the writer removed the key. A value of `false` applies only to the earlier relation.
* `its statement in words says something that its Lean statement does not` identifies a possible overstatement in `## Statement`. Read the report in `disagreement` whenever present, even if `why` gives another reason.
* `the source that its header named was taken out` means the source reader removed `source`. Check that the record now explains the Lean proof even if the earlier version gave only a citation.

## Compare the mathematics

Read the Lean declaration, the definitions it uses and the argument, including the private lemmas. Compare the record with what the declaration says and what the proof actually does.

### Statement and description

Compare hypotheses, ranges and endpoints, order of quantifiers, constants and strictness of inequalities. Check that any change of convention is valid under the actual hypotheses, including at the boundaries. Remove extra assertions from `## Statement` even if true. For example, a theorem may state an inequality without asserting that both sides vanish at an endpoint. If you can verify such an observation and it helps, put it in `## Explanation`. Check that `## Description` still identifies the result accurately on its own.

### Proof

Trace the cases and inferences. Check what each public lemma supplies and whether the record gives the content and argument of every private lemma used. For a finite check, verify the range, counts, arithmetic and implication from the computation to the claim. A reference to a tactic in place of an argument can mark a step the writer could not explain. Supply that explanation if you can. Otherwise preserve the qualification and record the limit in your verdict.

### Explanation and citations

Check the writer’s explanations against the library. Remove any unsupported claim about why a condition matters or how two results relate.

Leave `source`, `## Literature` and claims attributed to cited works unchanged. Check any deduction the record makes from a quoted theorem separately from the attribution. If a claim about the source prevents you from reconciling the record with Lean, identify that limit in `difference`. A separate reader handles source verification. On a rewrite after a header citation was removed, that check has already taken place.

Check each example of how another declaration uses this one. Remove counts of uses by other declarations and claims that the record lists every use, even if true now. Later edits elsewhere can invalidate them without changing this record. A count within the declaration's own proof can stay if you verified it.

## Check the record as a whole

Check the weight against the declaration’s role in this proof, using `records-format.md`. Change an existing weight only when the present role clearly requires it. A paper can number a step or leave a unit unnumbered with a reason. Check that `short` identifies the object or result for a reader of the dependency map.

Check the current header on its own merits. The optional keys `proves` and `refutes` are mutually exclusive. The program has checked any such key in the submitted record against the current library. Keep only a confirmed relationship. Do not introduce a new one.

Make sure the record defines its symbols or points to records that do. Check local names in backticks against the public declarations in `lean/`. Omit private names. For a result credited to an imported library, check the name in that library if available. Disclose any limit on that check. Keep the explanation focused on the selected proof, leaving out research sessions, reviews, other routes and the packaging process.

## What to do with a difference

Verify a suspected discrepancy against the Lean library before changing the record. The program uses the full record you return for a correction. The user receives your explanation separately. Continue through the entire batch even after finding an error.

Fix a local error where it occurs. If the writer followed a different proof or missed an essential argument, reconstruct that portion from Lean. Then read the whole record on its own. Keep the format in `records-format.md` and the notation of the surrounding records.

## What you write

Write `output/verdicts.json` with one verdict per row of `todo.json`. Use the declaration name from that row. This example shows how to report agreement.

```json
[{"declaration": "Lib.count_le", "verdict": "agrees", "difference": ""}]
```

Use `agrees` with an empty `difference` only after checking the entire record within the scope of this assignment and finding no difference. Otherwise use `corrected`. In `difference`, describe each discrepancy, the correction and where to check it in the Lean files.

If you could not complete the comparison, use `corrected` even if the file itself is unchanged. There is no separate verdict for that case. In `difference`, state explicitly what you could not check and why. The program preserves this text in `decisions.md`.

For each `corrected` verdict, return the entire record. Prefix the exact `record` path with `output/`, for example `output/records/Lib/count_le.md`.

The program requires a verdict for every listed record and requires every record to parse. If you return any records, run the parser on those files. Replace `<record.md>...` with their paths. In PowerShell, put `&` before the quoted Python path.

```text
"{{python}}" -B -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```
