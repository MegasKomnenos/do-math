# Write records for the selected proof

For every declaration in `todo.json`, explain the mathematics to someone who has not read the Lean source. These records will sit beside the library in the package. The paper's writers also rely on them. They can see the public statements, but they cannot recover a missing argument from the Lean proof or open a record for a private helper.

Start from the current Lean. Even when the statement is unchanged, the proof may have taken a different route. An earlier record can help explain why a definition has its form or why a lemma matters. Check that explanation against the present argument before carrying it over. Give the reader the idea that makes a difficult step work and enough detail to check it.

If you find a problem in the library, describe the declaration as it stands and report the problem separately in `findings.json`. Do not edit the library. There is one opportunity to act on findings before the freeze. The program records later findings for the user.

## What you are given

- `todo.json`: the declarations whose records you write, in this form.

```json
[{"declaration": "Lib.count_le", "file": "Lib/Count/Basic.lean", "why": "changed", "record": "records/Lib/count_le.md"}]
```

`file` is the declaration's file under `lean/`. `record` is the path of the record as it stands, or `null` when there is none. `why` says why the record is to be written:

  - `new`: the declaration has no record.
  - `changed`: its Lean text differs from the one its record was written for.
  - `names a declaration that is gone`: its record mentions a declaration that the library no longer has, between backticks or in its header under `proves` or `refutes`.
  - `claims what Lean did not confirm`: the header of its record says, under `proves` or `refutes`, that the declaration states what another declaration states, or the negation of it, and Lean did not confirm this for the library as it now stands, for instance because that other declaration was renamed. The new record leaves that key out.

One further value of `why` concerns a record whose declaration did not change: `its statement in words says something that its Lean statement does not`. A session that compared the draft of the paper with the library found this, and the entry carries what it found under `disagreement`. An entry of another kind can carry `disagreement` as well. The usual case is a true remark that stands inside `## Statement`, such as a value at a boundary, the observation that both sides vanish in a degenerate case, or a consequence of the statement. The paper states what `## Statement` states, so such a sentence becomes part of a numbered statement that Lean did not prove in that form. For such an entry, write the record as for any other, from the Lean, and see in particular that `## Statement` says what the Lean statement says and nothing beside it. Where the remark is true, which you check on the Lean, and worth keeping, it goes into `## Explanation`. Otherwise it is dropped.

A special assignment follows the source check. If `why` is `the source that its header named was taken out`, the source reader has removed `source`. The old proof may have been just a reference. Write the mathematical proof from Lean. Preserve the source reader's remaining citations exactly or omit an inapplicable sentence. No further source check is scheduled for this rewrite.

- `lean/`: the whole library. Read in full the modules of your declarations, proofs included, with their private declarations. You write no Lean and compile nothing.
- `records/`: all records as they stand. Some belong to declarations on a list like yours and are being rewritten by another session. For those, trust the Lean statement and not the record.
- `bibliography.bib`: the sources the records may cite, by key.
- `records-format.md` contains “The record” and “Weight: units and steps”. Read both in full. Use them for the format and the mathematical role of each declaration. The instructions below govern this package where research practice differs.

## Writing a record

Write one file for each entry of `todo.json`, whatever its `why`.

**The header.** Choose `weight` for the role the declaration plays in the proof through `{{main}}` to `{{root}}`. Keep the old weight unless that role changed. A `unit` normally receives a number in the paper. A `step` normally appears within another proof. The planner can make exceptions with a reason. Supply a brief mathematical name in `short` for the dependency map.

Both `proves` and `refutes` are optional. Never use both. When the earlier header has one, `confirmed` in `todo.json` tells you whether Lean confirmed the same statement (`proves`) or its negation (`refutes`). Retain that key only for a surviving target with `confirmed` true. Do not introduce a new relation.

In an ordinary assignment, the source check follows your work. Preserve the supplied `source`, `## Literature` and attributions to cited works. Add no source. Write out the proof even if the header names a work, because the source reader may remove that key without another rewrite.

**`## Description`.** Give a short, accurate identification of the result that someone can recognize in a list. Preserve qualifications needed to keep the claim true. The full statement belongs in the next section.

**`## Statement`.** The statement in ordinary mathematical language and notation, complete. It gives every hypothesis, every range with its end points, every quantifier in its order, and every constant digit for digit, and it is strict where the Lean is strict. For a definition, it gives the definition. It says exactly what the Lean statement says and nothing beside it, in every record and not only in one whose entry carries `disagreement`. The Lean form may use a convention of the proof assistant, such as subtraction of natural numbers that stops at zero, division that is defined at zero, a cast, or an index that starts at zero. Where stating the mathematics in the ordinary convention changes nothing, do so and put the correspondence into the explanation. Where carrying the convention over would change what is said, keep the Lean form's convention and say so.

**`## Explanation`.** What `records-format.md` lists for this part. The paper's writers find here the reasons that a proof alone does not give. Every remark of fact in it, such as where a hypothesis is needed or what would fail without a condition, is one that you checked on the Lean, also where the old record makes it. The declaration may have changed since, and the session that compares your record takes out a remark that nothing in the library settles. What a sentence attributes to a work that it cites in brackets is exempt from this, because the session that checks the cited sources holds it against the work.

You can explain a particular use elsewhere, such as how `Lib.tail_bound` applies an estimate to the tail. Avoid counting or claiming to exhaust those uses. Other proofs may change without triggering a rewrite of this record. You can still describe exactly where this proof itself uses a hypothesis or how many times it applies a lemma. If a result or conclusion appears unused, report it under `conclusion` in `findings.json`.

**`## Proof`**, for a theorem. The proof in words, as the Lean proof goes, complete enough that a mathematician can check it from this record and the statements of the declarations it names. Name each public declaration the argument uses by its Lean name between backticks, and say what it contributes at that point. Tell the content of each private lemma in the place where it is used, in mathematical language and without its Lean name, with its argument. Where a step is a routine calculation, say what is calculated and that it is routine. Where a step is the one at which the argument could fail, give it the room it needs. Where a statement is established by Lean evaluating a finite check, the proof is the account of that computation. It says what is computed, over which range, in which arithmetic, and which statement turns the result into the mathematical fact.

Write formulas in LaTeX between dollar signs. Use the notation of the records that already stand, above all the records of the definitions, so that the records of all groups read as one. A record is read by itself and out of order, so it defines every symbol it uses or points by name to the record that does. Length follows content. A step that records the positivity of a quantity needs a few lines in all, while a result on which the argument turns needs its proof told properly. Text that repeats in one record what another record says costs the paper's writers attention, so name the other record instead.

Do not write a proof you have not followed in the Lean. Where you cannot follow a step, tell the proof up to there, and say plainly in the record which step is established by which tactic or lemma in the Lean without an account in words. Then report the declaration in `findings.json` with the kind `other`.

## What you write

- `output/records/<path>.md` for every entry of `todo.json`. When `record` gives a path, put `output/` before that exact path, for example `output/records/Lib/count_le.md`. Otherwise it follows the declaration's name by the convention of the common text. A component that Windows cannot hold as a file name is encoded. Use the parser's `canon.name_path` for unusual Lean names. For example, a reserved component such as `Aux` gets a trailing `%`, and a literal `%` becomes `%25`.
- `output/findings.json`, in this form:

```json
[{"declaration": "Lib.count_le", "kind": "hypothesis", "detail": "..."}]
```

`declaration` names a public declaration of the library, and the program refuses a finding that names anything else. For what you saw in a private declaration, name the public declaration whose proof uses it, or a public declaration of its module where no proof uses it, and say in `detail` which private declaration is meant. `kind` is one of four values. `hypothesis` is a hypothesis stronger than the proof needs, or one that no proof uses. `conclusion` is a conclusion, or a whole declaration, that nothing uses. `comment` is a comment that uses a symbol it does not define, misstates its declaration, or speaks of something other than the mathematics. `other` is anything else. `detail` says what you saw and where, exactly enough that a session with the library and this line can act on it, for example which hypothesis, at which step the proof would go through without it, and what the weaker form would be. Report what you verified in the Lean.

Run this parser check on the record files you wrote.

```text
"{{python}}" -B -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```

Check that you returned exactly the records listed in `todo.json`, that their source keys exist in `bibliography.bib` and that you supplied `findings.json`. Use `[]` if you found no problems. Then read each record once from its description, as a reader who has that record alone.
