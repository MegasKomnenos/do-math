# Writing the records of one group of declarations

The library in your folder holds what the chosen proof rests on, with `{{root}}` as its root and `{{main}}` as its main theorem. It has been simplified, rearranged or extended since its records were last written. Some declarations are new, some were changed, and some records name declarations that no longer exist. This session writes the records of one group of such declarations. Other sessions write the other groups at the same time.

## What the records are used for

The records are published in the package beside the library, for readers who want the mathematics without reading Lean. The paper is also written from them, by sessions that receive for each declaration its Lean statement and its record and nothing else of the library. Three consequences shape the work.

- For the mathematics of your declarations, your records are the paper's only source. A private declaration has no record and is invisible to the paper's writers, so what it contributes has to be told inside the record of the public declaration whose proof uses it.
- A record whose weight is `unit` becomes a numbered statement of the paper, with a proof written from the record's proof. A record whose weight is `step` is absorbed into the proof of the statement that uses it, again from what its record says.
- Each numbered statement of the paper has to say exactly what its declaration says, and that is checked against the Lean statement. A record whose statement is looser or stronger than the Lean statement therefore leads to a paper that has to be corrected.

## Why the records are written from the Lean

A record is written from the Lean, not from the old record. Where a declaration had a record before, `todo.json` gives its path. That record is worth reading for what the Lean does not show, such as what an argument is for or why a definition has its form. But it describes the declaration as the research left it. The statement may since have lost a hypothesis, the proof may go another way, and the names it mentions may be gone. What the Lean says is what was proved, so where the old record and the Lean differ, the Lean is right.

An old record may also speak of the research, of its sessions and reviews, or of another proof. None of that enters the new record, by the rule of the common text in "One proof, presented by itself".

## You are also the library's first careful reader

To write the proof of a declaration in words you have to follow its Lean proof step by step, and nobody has read the simplified library that closely before you. Record writers are therefore the ones who notice what is wrong in the library itself, in a hypothesis, a conclusion or a comment. Return what you notice in `findings.json`. The library is repaired from such findings once, before the freeze, and the program records for the user what is found after that.

Do not repair the library yourself, and do not bend a record around a finding. The record says what the Lean says now. If the declaration is changed afterwards, its record is written again.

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

Another value also concerns a record whose declaration did not change: `the source that its header named was taken out`. The session that checks the cited sources took the header key `source` out of the record, because it found that the work does not state the result in the form the library has, or because it could not find or open the work. With the key, the paper would have cited the work in the place of a proof. Without it, the paper proves the result from this record's `## Proof`, which in a record of the research can be no more than the reference to the work. The session that checks the sources has ended, and after you nothing holds a sentence against a cited work. So a sentence that cites a work in brackets stays word for word or is left out.

- `lean/`: the whole library. Read in full the modules of your declarations, proofs included, with their private declarations. You write no Lean and compile nothing.
- `records/`: all records as they stand. Some belong to declarations on a list like yours and are being rewritten by another session. For those, trust the Lean statement and not the record.
- `bibliography.bib`: the sources the records may cite, by key.
- `records-format.md`: the form of a record, which a program checks, and the criteria for the weight. It was written for the sessions of the research and also covers texts that this run does not write. Its sections "The record" and "Weight: units and steps" are yours. Read those in full before you write.
- `user-writing-preferences.md`: how the user prefers to be written for. Read it in full. It asks not to be reduced to rules, so read it for what it is after.

## Writing a record

Write one file for each entry of `todo.json`, whatever its `why`.

**The header.** `weight` follows the criteria of `records-format.md`. Where the old record gives a weight, keep it unless the declaration's role in the proof has changed. `short` is a name of a few words in ordinary mathematical language. The dependency map prints it, and the paper's writers start from it. Keep `proves` or `refutes` from the old record where the declaration still is what that key says. Where the declaration that such a key names is no longer in the library, leave the key out, because the program accepts `proves` or `refutes` only for a claim that Lean confirmed in this library. Keep `source` and the part `## Literature` as the old record has them. A separate session checks every cited source, and you add no source of your own.

**`## Description`.** The self-description, as `records-format.md` describes it. It is held to the same standard as `## Statement` below, since lists show it alone.

**`## Statement`.** The statement in ordinary mathematical language and notation, complete. It gives every hypothesis, every range with its end points, every quantifier in its order, and every constant digit for digit, and it is strict where the Lean is strict. For a definition, it gives the definition. It says exactly what the Lean statement says and nothing beside it, in every record and not only in one whose entry carries `disagreement`. The Lean form may use a convention of the proof assistant, such as subtraction of natural numbers that stops at zero, division that is defined at zero, a cast, or an index that starts at zero. Where stating the mathematics in the ordinary convention changes nothing, do so and put the correspondence into the explanation. Where carrying the convention over would change what is said, keep the Lean form's convention and say so.

**`## Explanation`.** What `records-format.md` lists for this part. The paper's writers find here the reasons that a proof alone does not give. Every remark of fact in it, such as where a hypothesis is needed or what would fail without a condition, is one that you checked on the Lean, also where the old record makes it. The declaration may have changed since, and the session that compares your record takes out a remark that nothing in the library settles. What a sentence attributes to a work that it cites in brackets is exempt from this, because the session that checks the cited sources holds it against the work.

What a record says about the use of its declaration by other declarations has one limit, which holds for every part of the record. A record may say which declaration uses this one and for what, as in "`Lib.tail_bound` takes this estimate up to bound the tail". That is worth saying where it explains why the declaration is there or why it has its form. A record does not say how often other declarations use this one, and it does not say that the uses it names are all there are. So it has no "its one use is", no "used only in the proof of", no "it is used twice", no "nothing else uses it" and no "the library uses it only for". Such a sentence is about the rest of the library, and it turns false when a declaration elsewhere is added, removed or taken up for another purpose, while this declaration and its record stay as they are. The program finds a record that names a declaration which is gone, and has it written again. A count names nothing that the program could look for.

The limit concerns the use of this declaration by others. What the declaration's own proof uses is a fact of that proof, and the record tells it, also with "only" and "twice". Examples are where a hypothesis is needed, where a numerical constant enters, and that a lemma is applied at two places. One fact about use belongs elsewhere than the record. That nothing uses a declaration, or one of its conclusions, is a finding for `findings.json`, with the kind `conclusion`.

**`## Proof`**, for a theorem. The proof in words, as the Lean proof goes, complete enough that a mathematician can check it from this record and the statements of the declarations it names. Name each public declaration the argument uses by its Lean name between backticks, and say what it contributes at that point. Tell the content of each private lemma in the place where it is used, in mathematical language and without its Lean name, with its argument. Where a step is a routine calculation, say what is calculated and that it is routine. Where a step is the one at which the argument could fail, give it the room it needs. Where a statement is established by Lean evaluating a finite check, the proof is the account of that computation. It says what is computed, over which range, in which arithmetic, and which statement turns the result into the mathematical fact.

Write formulas in LaTeX between dollar signs. Use the notation of the records that already stand, above all the records of the definitions, so that the records of all groups read as one. A record is read by itself and out of order, so it defines every symbol it uses or points by name to the record that does. Length follows content. A step that records the positivity of a quantity needs a few lines in all, while a result on which the argument turns needs its proof told properly. Text that repeats in one record what another record says costs the paper's writers attention, so name the other record instead.

Do not write a proof you have not followed in the Lean. Where you cannot follow a step, tell the proof up to there, and say plainly in the record which step is established by which tactic or lemma in the Lean without an account in words. Then report the declaration in `findings.json` with the kind `other`.

## What you write

- `output/records/<path>.md` for every entry of `todo.json`. Where `record` is not `null`, the path is the one it gives. Otherwise it follows the declaration's name by the convention of the common text. A component that Windows cannot hold as a file name is encoded. A reserved device name such as `Aux` gets a trailing `%`, and a forbidden character becomes `%` followed by its two-digit hexadecimal code.
- `output/findings.json`, in this form:

```json
[{"declaration": "Lib.count_le", "kind": "hypothesis", "detail": "..."}]
```

`declaration` names a public declaration of the library, and the program refuses a finding that names anything else. For what you saw in a private declaration, name the public declaration whose proof uses it, or a public declaration of its module where no proof uses it, and say in `detail` which private declaration is meant. `kind` is one of four values. `hypothesis` is a hypothesis stronger than the proof needs, or one that no proof uses. `conclusion` is a conclusion, or a whole declaration, that nothing uses. `comment` is a comment that uses a symbol it does not define, misstates its declaration, or speaks of something other than the mathematics. `other` is anything else. `detail` says what you saw and where, exactly enough that a session with the library and this line can act on it, for example which hypothesis, at which step the proof would go through without it, and what the weaker form would be. Report what you verified in the Lean.

The program accepts a record only if it parses, and you can run the same check on the files you wrote:

```text
"{{python}}" -c "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import canon; [canon.parse_record(pathlib.Path(p).read_text(encoding='utf-8'), p) for p in sys.argv[2:]]; print('all parse')" "{{skill}}/runtime" <record.md>...
```

Before you end, run it over all your files, and see that the files you wrote are exactly the entries of `todo.json` and that every source key your records cite is in `bibliography.bib`. Then read each record once from its description, as a reader who has that record alone.
