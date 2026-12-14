# Check the factual basis of the selection

Read the selection independently. Check every factual claim, including claims about options the selector passed over. If a correction could change the comparison or affects text used downstream, the selector gets one more decision. The choice and the relative merits of insight, elegance and brevity remain the selector's.

## What you are given

- `decision.json`: the decision. Read it in full.
  - Each option gives `id`, `main` (the main theorem), `route`, `proves`, `rests_on`, `size`, `for` and `against`. A `present` route uses the root's existing proof. A `derivation` proposes a new proof of the root from the main theorem.
  - Then come `choice`, `runner_up`, `reasons`, `sentence` (the result in one sentence), `account` (an account of the chosen proof as a whole) and `registry`.
  - `registry` holds the subject classifications, and under `origin` whether the result is original, with the grounds for that under `novelty`. Under `settles` it says what the result is and whose question it settles. It lists each source and each earlier formalization with its relationship to the result and a note. Under `divergences` it says where the Lean statement departs from the words, and under `stated_in` it gives the evidence for the publication history, notes and earlier formalizations.
- `derivations/<option id>.lean` contains the root module for a replacement proof the program compiled and accepted. Read every supplied file. If an option claims a `derivation` but its file is missing, flag the route as unavailable for comparison. The program did not accept a derivation for it. You cannot tell from the absence whether a file was submitted or compilation was attempted. Continue checking the claims you can verify independently.
- `digest.md`: the program's overview of the candidates. For each declaration whose proof settles the root, it gives the number of elements, modules and lines counted for that declaration together with everything it rests on, with the main results among them. A record marks a result `unit` for its role in the argument, regardless of size. The digest identifies those units whose proofs the research counts as both settled and formal, including a separate list outside those routes. Read it in full.
- `root.md`: the root in words, as posed.
- `index.json`: under `entries`, for each element by name, its `kind`, `module`, `file`, `statement` (the Lean statement as text), `statement_uses` and `uses` (what its statement mentions and its proof names), `lean_proof` and `axioms`.
- `canon/`: the library under `lean/`, the records under `records/`, the research's understanding of its questions under `questions/`, the approaches tried under `approaches/`, and `bibliography.bib`.

You write no Lean and compile nothing.

## What counts as a claim

Go through `decision.json` and list every statement of fact. For each option these are above all the content of `proves`, `rests_on`, `size` and `against`. A field usually makes several statements, and each is a claim of its own, for instance that the main theorem has a certain hypothesis, that the proof uses no computation, that it rests on a certain result of the literature, or that it has so many modules.

Statements of fact also occur in `for`, in `reasons`, in `sentence` and in `account`, for example that one option determines a quantity which the other leaves open, and they are claims as well. So are the value of `origin` and each `relationship` under `registry`, read as statements about the literature as the canon records it. So is every statement of `settles`, of `novelty`, of a source's `note` and of an entry of `related_formalizations`.

A judgment of value is not a claim. Leave those out, and where a sentence mixes the two, take the fact out of it and judge that.

## How each claim is checked

Check a claim on the text it is about.

- What an option proves: read the Lean statement of its `main` in the library, the definitions it uses and its record. For each supplied derivation, check that the replacement proves the root from that theorem and that the decision accounts for everything else the proof uses.
- What it rests on: follow both `uses` and `statement_uses` from the main theorem and the root. Read the records of the named results. For a replacement proof, start with the actual derivation and trace its dependencies in the index. The root entry in `index.json` still describes the original proof.
- Its size: start with the root on this route. Count distinct index entries and their modules. Sum `span[2] - span[0] + 1` over those entries. Do not count private helpers separately. For a derivation, substitute the new root declaration for the old one in the total and also check its own line count separately. Use the digest only for the routes it actually describes.
- What speaks against it, and facts stated elsewhere: read the passages of the library and the records that the statement is about. A claim about how a proof goes is checked by reading that proof, in its record and where needed in the Lean, and not by counting what it uses.

## Check the registry claims and omissions

Use `root.md`, the records, the questions and `canon/bibliography.bib` to check the publication history. Check what the files establish without conducting a new priority search. Leave the choice of subject classifications to the selector.

**Which result was published?** The value of `origin` is `source-based` if the files show that the result was known and published, even if the proof is new. Otherwise it is `original`, which includes cases where the files leave novelty open. If the main theorem is stronger than the root, check that `settles` and `novelty` distinguish their histories. When those histories differ, the decision should say which result underlies the classification and flag the difference in `reasons`. Publication of the corollary alone says nothing about prior publication of the stronger theorem.

**Which works belong in `sources`?** Check for every bibliography entry that bears on the result itself, including a work that poses the problem. Exclude works used only for technical lemmas. An empty list is appropriate only when no entry qualifies. A record’s `source` header attributes the statement to a work. It does not establish that the work proves the statement or that the library follows its proof.

Check each `key` and `note` against the evidence for what the work states or proves, where it does so and how it relates to the result. Use these meanings for `relationship`.

- `formalizes` means the library formalizes the source’s proof.
- `adapts` means the library follows the source and changes or extends its result.
- `independently-proves` means the source proves the same result and the library’s proof does not come from it.
- `background` covers the problem statement or context. Use `other` for a relationship outside these categories.

An `original` result allows only `background` and `other`. For `source-based`, the registry asks for at least one of the first three relationships to a work that published the result. If the bibliography lacks such a source, check that `reasons` flags the missing attribution for the user. Keep an otherwise supported classification and flag any unsupported relationship.

**Which formal proofs came earlier?** Check `related_formalizations` for earlier formal proofs of the result or any part of it. Include every such proof named in the files, whatever the proof assistant. Exclude imported libraries. Check the identifier as written and the note about what was proved. The library may use the earlier work (`builds-on`), change or extend it (`adapts`), prove the same result independently (`independent`), supersede it (`supersedes`) or have another relationship (`other`). Check for omissions even in a nonempty list.

**What supports the wording?** For each positive assertion in `settles`, `novelty`, the source notes and `related_formalizations`, open the place named in `stated_in`. Flag any missing reference or claim the named passage does not support. Check the attribution of claims about novelty, interest, importance or audience without judging the merits. Distinguish literature searches reported in the files from the selector's inspection of those files. A statement about what the files leave open can hold without a positive citation if your inspection bears it out.

For `divergences`, compare the root’s Lean statement and its definitions with the proposition in `root.md` yourself. Flag missing or invented differences and any proof explanation in this field.

## Report each claim and its consequences

A claim holds when the relevant supplied evidence supports it. If the evidence contradicts it, give the correction. When you could not check a claim, because it concerns something the canon does not contain or you did not reach it, it does not hold either. Say in the correction that it was not checked, and why.

For each failed claim, reassess the comparison with the corrected fact or, for an unchecked claim, without relying on it. Decide whether a ground of the comparison changes. It does when a reason the decision gives for ranking one option above another no longer stands with the corrected fact, or stands the other way round, or when the correction means that an option is not what the decision took it to be. It does not when the corrected fact leaves every such reason as it was, as with a count that is off by a little, a name misspelt, or a detail of a proof that no reason mentions. This judgment matters, because one `true` sends the decision back to be made once more with your corrections, with no second independent fact check. Mark as `true` what a careful decider would want to reconsider, and not every slip.

Set `printed` independently of `changes_comparison`. For a failed claim, set it to `true` anywhere in `sentence`, `account` or `registry`, including supporting fields. The program uses this flag even for text that guides another writer or supports a registry entry without appearing verbatim. One true flag of either kind triggers a fresh decision. Other corrections go to the run's decisions file.

## What you write

`output/reading.json`, in this form:

```json
{"claims": [{"option": "a", "claim": "...", "holds": false, "correction": "...", "changes_comparison": true,
             "printed": false}]}
```

- `option`: the id of the option the claim is about. For a claim of `reasons`, `sentence`, `account` or `registry`, the id of the chosen option.
- `claim`: quote enough of the decision to locate the claim. For an omission, identify the field and state what is missing.
- `holds`: `true` or `false`.
- `correction`: empty when the claim holds. Otherwise what the canon shows in its place, with the element or file where you saw it, or that the claim was not checked and why.
- `changes_comparison`: `false` when the claim holds, and otherwise as decided above.
- `printed`: `false` when the claim holds. Otherwise `true` when the claim stands in `sentence`, in `account` or under `registry`, and `false` when it stands in another field.

The program accepts the reading when every claim it lists has a verdict. That check cannot see a claim you did not list, so the completeness of the list rests on you. Every option contributes at least what its `proves`, `rests_on`, `size` and `against` state. Go through all options and all claims, also after you have found one that fails.
