# Check the factual basis of the selection

Independently check the factual claims behind the selector’s choice of proof. Include claims about options the selector passed over, since a mistake about any of them could affect the choice. Check the account of the result and its history too. Later writers will rely on it.

The selector decides which proof offers the most insight and how much weight to give elegance and brevity. Your findings determine whether the selector must revisit the comparison or correct material passed to later readers.

## Reconstruct the comparison

Read `decision.json` and `digest.md` in full. The decision pairs each proposed main theorem (`main`) with a proof of `{{root}}`. A `present` route keeps the proof attached to the root declaration itself. A `derivation` replaces that proof. If the main theorem has a different name, both routes must use it.

For each option, read the proposed result (`proves`), its dependencies (`rests_on`), the reported `size` and the arguments `for` and `against` it. Then read `choice`, `runner_up` and `reasons` in light of those options.

Read `root.md` for the problem in words. Under `canon/`, you’ll find the Lean library in `lean/` and its records in `records/`. Look there too for `questions/`, `approaches/` and `bibliography.bib`.

In `index.json`, look up each element by name under `entries`. Check its `kind`, `module`, `file`, `span` (start line, start column, end line, end column), `statement`, `lean_proof` and `axioms`. The index describes the original development.

You receive the selector’s first decision with all its options, even alternatives that failed the program’s checks. For every option, look for `derivations/<option id>.lean`, even if the route says `present`. The program compiled and accepted each replacement module you receive. Read each one. Do not write or compile Lean.

If a `derivation` option has no file, flag that route as unavailable for comparison. You know the program accepted no replacement for it. You can’t tell whether the selector submitted one or the program tried to compile it. Continue with every claim you can check independently.

## Check the options

A sentence can combine a judgment with several factual claims. Suppose the selector prefers a proof because it uses a weaker hypothesis and avoids a computation. Check both claims against the arguments. Leave the preference to the selector.

### Eligibility

The digest first lists the declarations whose proofs formally settle the root. For each declaration and its dependencies, it counts the elements, modules and lines of declarations. The counts include the declaration itself.

A record marks an element `unit` because of its role in the argument, regardless of size. The digest describes these units and identifies which qualify as main theorems. The second list gives candidates of weight `unit` outside those routes.

For each option, including the runner-up, look for the proposed main theorem among the proofs of the root or the eligible units in either list.

Eligibility depends on the theorem’s own proof. It must count as accepted, and every premise it uses from the canon must be settled. It must also be complete in Lean and use only the allowed axioms. Neither an index entry nor the acceptance of another proof of the same statement establishes that this proof was accepted.

### Standing of the statement

Check any claim about the statement’s status separately. The root is formally proved, but a different statement can still be in dispute. If accepted proofs would settle both a statement and its negation, the research excludes both as premises for settling further statements. A proof on either side can still qualify for selection. The digest doesn’t report these conflicts.

A record’s `refutes` field identifies a negation without establishing that both proofs were accepted. The selector may have inferred from the candidate listing alone that the statement is free of conflict, or from `refutes` alone that there’s a conflict. Flag either unsupported inference and explain what the files establish.

### The proof of the root

For a `present` route without a replacement file, check that `{{root}}` itself has a complete proof using only the allowed axioms ({{allowed_axioms}}). If the root is also the main theorem, the eligibility check above applies to that proof.

If a different theorem leads the package, the program can keep the existing proof of the root without requiring separate acceptance of that proof. Trace the argument to check that it actually uses the main theorem. A reference in a statement can connect two declarations in the index without showing how the result follows.

If a replacement file accompanies a route labeled `present`, flag the inconsistency. The program used that file, so check the argument and counts against it.

### What each proof establishes

For each main theorem, read its Lean statement, definitions and record. If the proof is a replacement, check that the decision accounts for everything it uses. If the main theorem and root have different names, verify how the new proof derives the root from the main theorem.

Trace dependencies from both the root and the main theorem. Follow `uses` for dependencies of proofs and definitions and `statement_uses` for references in statements. Read the records of the named results.

For a replacement, start with the actual derivation. The root entry in `index.json` still describes the original proof.

### Size of the development

Start at the root declaration for this option and follow both kinds of dependency. Count distinct index entries and modules, then sum `span[2] - span[0] + 1` over the entries. Private helpers have no separate count.

For a derivation, count the lines of the root declaration directly in the replacement file. Check the separate count and use it in place of the old length in the new total. Check the basis of any estimate. Use the digest only for the routes it actually describes.

### The choice and the account of the proof

Check the comparison with the runner-up and the reasons for the decision. Verify the result in `sentence` and follow the entire proof described in `account`. Read the record and relevant Lean passages to see how the proof works. Counting dependencies can’t tell you how the argument uses them. Look for omissions as well as errors.

## Check the registry claims and omissions

Use `root.md`, the records, the questions and `canon/bibliography.bib` to check the publication history. Determine what the files establish without conducting a new priority search. Leave the choice of subject classifications to the selector.

### Which result was published?

The value of `origin` is `source-based` if the files show the result was known and published, even if the proof is new. Otherwise, the value is `original`. This includes cases where the files leave the question of novelty open.

If a separate theorem leads the package, check that `settles` and `novelty` distinguish its history from that of the root. Prior publication of a corollary alone doesn’t establish prior publication of a stronger theorem.

The README prints `settles`, the classification and `novelty`. Check that a visitor can tell from `novelty` which result the label covers and what the records establish about its publication. Flag any ambiguity even if the selector explained the choice in `reasons`. Visitors won’t see that explanation in the README.

When the histories differ, check that `reasons` tells the user which result determined `origin`, explains why and flags the choice for review before submission.

### Which works belong in `sources`?

Check that the list includes every bibliography entry that bears on the result itself, including works that pose the problem. Exclude works used only for technical lemmas. An empty list is appropriate only if no entry qualifies.

A record’s `source` header attributes the statement to a work. It doesn’t establish that the work proves the statement or that the library follows its proof. If the relationship between the proof and the work remains unknown, the selector can use `other` and explain the gap.

For each `key` and `note`, check the evidence for what the work states or proves, where it does so and how it relates to the result. Interpret `relationship` as follows.

- `formalizes` means the library formalizes the source’s proof.
- `adapts` means the library follows the source and changes or extends its result.
- `independently-proves` means the source proves the same result and the library’s proof does not come from that source.
- `background` covers the problem statement or context.
- `other` covers another relationship or one the evidence leaves open.

An `original` result allows only `background` and `other`. For `source-based`, the registry asks for at least one of the first three relationships to a work that published the result.

If no entry supports a qualifying relationship, check that `reasons` flags the missing attribution for the user. Keep an otherwise supported classification and flag any unsupported relationship.

### Which formal proofs came earlier?

Check `related_formalizations` for earlier formal proofs of the result or any part of it. Include every such proof named in the files, regardless of the proof assistant. A library import alone doesn’t identify an earlier formal proof.

Check the identifier as written and the note about what was proved. The library may use the earlier work (`builds-on`), change or extend it (`adapts`), prove the same result independently (`independent`), supersede it (`supersedes`) or have another relationship (`other`). Check for omissions even if the list already contains entries.

### What supports the wording?

For each positive assertion in `settles`, `novelty`, the source notes and `related_formalizations`, open the location given in `stated_in`. Flag missing references and any claims the named passages don’t support.

Check the attribution of claims about novelty, interest, importance or audience without judging their merits. Distinguish literature searches reported in the files from the selector’s inspection of those files. A statement about what the files leave open can stand without a positive citation if your inspection bears it out.

For `divergences`, compare the proposition in `root.md` with the original Lean statement and definitions in `{{work}}/first/lean/`. Find the original declaration by name even if the module has since moved. Flag missing or invented differences and any explanation of the proof in this field. If the formulations differ, check that `sentence`, `account` and `settles` claim only what the proof establishes.

## Report each claim and its consequences

Use `holds: true` only when the available evidence supports the claim. Otherwise, set `holds` to `false` and explain why in `correction`.

If the evidence contradicts the claim, give the correction and its source. If you checked and the evidence falls short, identify what you examined and what it leaves open. If you couldn’t perform the check, say so and give the reason.

For a supported claim, set both flags below to `false`. For every other claim or omission, decide each flag independently.

* Set `changes_comparison` to `true` if the selector can no longer compare the same options on the same grounds. A route may prove less than claimed or a reason may lose its basis, even if you expect the same choice. A small correction to a count may leave every reason intact. If a claim went unchecked, judge the comparison without relying on that claim.
* `printed` identifies material passed on to other readers. Set it to `true` for a correction anywhere in `sentence`, `account` or `registry`, even in supporting fields that never appear verbatim. For an omission, use the field where the missing information belongs. Identify each occurrence of a repeated claim so that a correction to one of these fields reaches the selector.

If either flag is true for any failed claim, the selector makes one fresh decision. The program records all corrections in `decisions.md`.

## What you write

Write one entry per factual claim or omission in `output/reading.json`.

```json
{"claims": [{"option": "a", "claim": "...", "holds": false, "correction": "...", "changes_comparison": true,
             "printed": false}]}
```

In `option`, give the relevant option’s ID. For a claim about the decision as a whole, use the chosen option’s ID. In `claim`, quote enough of the decision to locate the passage. For an omission, identify the field and state what’s missing.

Give Boolean values for `holds`, `changes_comparison` and `printed`. Leave `correction` empty for a supported claim.

The program sees only the claims you list. Check every field of every option, even after finding an error. A judgment of taste on its own needs no verdict.
