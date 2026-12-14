# Choose the proof and main theorem

Choose the argument that best explains why `{{root}}` holds. Decide which theorem to put at the center of the paper and how to prove the root. You may see a way to derive the root from a theorem the researchers never used for that purpose. If you can supply the derivation, compare that argument with the existing proofs.

Every option must meet the standards of a research paper. It must state the result precisely, give an argument a reader can check and credit earlier work. Among proofs that meet that standard, give priority to insight. Consider what each argument reveals about the objects in the problem and how that helps a reader understand the result. A longer argument can be worth the extra work for what it explains. A stronger conclusion alone tells you little about the insight a proof offers. Weigh elegance and brevity after insight.

Later editors may simplify the proof. They must preserve the statement of the main theorem and still derive the root from it. Your account will guide the paper and README writers. Your description of the result and its origins will also appear in the public files.

## Find the available routes

Read `root.md` and `digest.md` in full. The first gives the problem in words. The digest gives its Lean statement and identifies the candidates for the main theorem.

* The first list includes every declaration whose own proof formally settles the root. Each qualifies as a main theorem, even if it proves the root under another name. Below each proof you’ll find counts for the declaration and its dependencies, followed by descriptions of the elements marked `unit` in their records. A unit plays a distinct role in the argument and can even be a definition. A separate line identifies which of these units qualify as main theorems.
* The last section gives the statements and descriptions of eligible theorems marked `unit` outside those proofs and their dependencies.

Choose the main theorem from the declarations listed as proofs of the root or the eligible units in either list.

A statement may have several proofs. To qualify as the main theorem, the declaration you choose must have its own accepted proof, complete in Lean using only the allowed axioms. Every premise it uses from the canon must be settled.

Ordinarily, one accepted proof settles a statement once its own premises are settled. Even a written proof can settle a premise. If you use that premise in Lean, check which declaration supplies a complete proof. Calling an unfinished version carries its gap into your argument.

### Read the arguments behind the lists

In `index.json`, look up the full declaration name under `entries`. Use `module`, `file` and `span` (start line, start column, end line, end column) to find it in `canon/lean/`. Read the corresponding record in `canon/records/`.

The index gives the declaration’s `kind` and `statement`. Follow `statement_uses` for references in the statement and `uses` for dependencies of the proof or definition. Check `lean_proof` (`complete` or `sorry`) and `axioms` for Lean’s evidence. You cannot tell from the index alone whether the research accepted a proof.

### What if the statement is disputed?

The research established the root with a formal proof. A separate theorem may qualify even when its statement is disputed. This happens when accepted arguments would settle both that statement and its negation. The research then excludes both sides as premises for settling other statements, but the individual proofs can still qualify.

The digest omits these conflicts. A record’s `refutes` field can identify a negation without telling you whether the research accepted both proofs. If the files suggest a conflict, examine the arguments and explain in `reasons` what the evidence shows and what remains uncertain.

## Check how the root follows

The package needs a proof under the original name `{{root}}`, even when another declaration already proves the same proposition. For each option, decide whether to keep the existing proof or supply a new one.

* `present` keeps the proof attached to `{{root}}` itself. Check in the index that it is complete and uses only the allowed axioms ({{allowed_axioms}}). If the main theorem has a different name, this proof must depend on it. In that case the program checks the dependency but does not require separate acceptance of the existing root proof. Apply the same research standards to that argument as to every other option.
* `derivation` replaces the root proof with one you supply. You need this route if the existing proof is incomplete or fails the conditions above. Even when the main theorem states the root under a different name, the replacement must actually use that theorem.

The program follows references in statements, definitions and proofs. A mention in a statement can be enough to connect two declarations in the index. Read the proof itself to establish how it uses the main theorem.

## Compare the arguments

Read the account of the whole problem in `canon/questions/q0.md` if available. Look under `canon/approaches/` for earlier attempts at individual statements.

Consider each proof in the first list, including what a reader might gain if you led with one of the eligible theorems it uses. Examine the eligible theorems outside these routes too. For every route worth serious consideration, work through the main theorem and its definitions in Lean. Read its record and those of the results the proof depends on. Follow the proof itself to see what makes the hard step possible and what the argument explains that the statement of the root leaves unclear.

For a theorem outside the existing routes, check whether it relies on the proof you would replace. If it does, using that theorem to supply the missing proof would make the argument circular. If you can derive the root from it without circularity and the argument offers further insight, include that option.

If you delegate the study of individual routes, give each helper the comparison criteria and the relevant files. Use the canon’s names and formulations to explain which results to look for and how they might bear on the root. Check the facts yourself and make the decision.

## Establish a new derivation

For each `derivation`, work in a separate copy of `canon/lean/` outside `output/`. Find the current root module under `file` in the index entry for `{{root}}`. Replace only the proof of the root and add any necessary `public import` lines. When the main theorem has a different name, use it in the new proof. Preserve the statement character for character, its context and every other declaration. You cannot import a module that itself imports the root module, even indirectly.

Follow the Lean reference at the end of this assignment. Build the replacement module in that copy through the broker. You can inspect the axioms with a temporary final line `#print axioms {{root}}`. Remove the line and build the exact file you will submit. Return that whole module as `output/derivations/<option id>.lean`. A `present` route needs no such file.

The program checks the build, the root statement and its definitions, the allowed axioms and the dependency on the main theorem. A derivation file takes precedence over the route label, so supply one only for a `derivation`.

Leave known failures out of `options` and explain any exclusion that affects the comparison in `reasons`. If no route qualifies, leave `decision.json` absent. There is no separate form for that outcome.

The program rejects an ineligible choice. If your choice qualifies but the program rejects a derivation for another option, that alternative stays in the comparison. Only the first decision goes to an independent reader. The reader receives the full list of options but only the derivation files the program accepted.

## Record your decision

Write `output/decision.json` in this form. If you received `reading.json` and `previous/`, follow “When this is the second decision” below before you submit.

```json
{"options": [{"id": "a", "main": "Lib.thm", "route": "present", "proves": "...", "rests_on": "...",
              "size": "...", "for": "...", "against": "..."}],
 "choice": "a", "runner_up": null, "reasons": "...", "sentence": "...", "account": "...",
 "registry": {"arxiv": ["math.CO"], "msc2020": ["05A15"], "origin": "original",
              "sources": [{"key": "celano2025", "relationship": "background", "note": "..."}],
              "related_formalizations": [{"id": "...", "relationship": "independent", "note": "..."}],
              "divergences": "...", "settles": "...", "novelty": "...", "stated_in": "..."}}
```

### Describe each option

Give each option a unique `id` beginning with a lowercase letter. Use a single letter or a short word containing only lowercase letters, digits and hyphens. Use that same ID for its derivation file.

* In `main`, give the full name of the main theorem. Set `route` to `present` for the existing proof of `{{root}}` or `derivation` for a proof you supply.
* In `proves`, state the main theorem in words, with its hypotheses, conclusion and what it says beyond the root. In `rests_on`, name the results that supply the argument, including any from the literature or established by computation.
* In `for` and `against`, weigh the advantages and disadvantages of presenting the result this way. Distinguish facts from your assessment of their importance.

In `size`, report how many elements, modules and lines of declarations the route uses. Start at `{{root}}`, even when the main theorem differs. Follow both `uses` and `statement_uses` in the index. Count each entry once, count distinct modules and add `span[2] - span[0] + 1` lines per entry. Use the digest’s totals when they describe this route.

For a replacement proof, start with the new root declaration and trace its dependencies from the new file into the index. Include the new declaration’s length in place of the old one and give that length separately too. Label estimates and explain how you obtained them.

### Explain the choice

- Set `choice` to the ID of an eligible option. Give the next best option’s ID in `runner_up`, or `null` for a single option.
- In `reasons`, explain what a reader gains from your choice and why you prefer it to the runner-up and any other options. Several proofs can serve the reader well. A difference in what they explain can justify your choice even when you find no fault with the others. The program copies your reasons into `decisions.md` for the user.
- In `sentence`, state the result you chose to present in one sentence for a reader in the field. Make the scope clear even to someone who sees only this sentence. The program uses it in the package README, the registry description and any new listing it adds to the repository README. Omit Lean names and comparisons with other proofs.
- In `account`, state the result and explain the main difficulty. Show how the key steps establish the main theorem and how it gives the root. Refer to elements by their Lean names between backticks. The paper team and README writer receive this account in place of the research overview. Describe only the selected proof. Give enough of the mathematical connections for a later writer to recognize the argument even if an editor renames a lemma.

## Document the origin of the result

Base `registry` on `root.md`, the records, the files under `canon/questions/` and `canon/bibliography.bib`. Check all four places for prior work, including earlier formal proofs. Some materials may be absent. State what the available evidence establishes and where it falls short. Leave claims of priority, importance and likely readership to the user.

### Identify the result and its history

In `settles`, tell a mathematician what the result establishes in a sentence or two. Identify whose conjecture, problem or question it settles, where it appeared and its number there, as far as the files show. For a known theorem, give the attribution and location. If the problem in words differs from the Lean proposition, limit the claim to what the proof establishes and explain what remains open about the intended problem.

The README prints `settles`, followed by a single classification of the result’s origin and your account of earlier work in `novelty`.

In `novelty`, describe earlier proofs and partial results, the literature searches the research recorded and what remains unknown. Missing search records cannot establish that nobody searched. Say explicitly when you cannot tell whether the result is new.

Set `origin` to `source-based` if the evidence shows that the result was known and published, even if this proof is new. Otherwise use `original`. This includes a first proof of an open conjecture and cases where publication history remains uncertain. For `original`, the registry file also carries `novelty`.

When a separate theorem leads the package, distinguish its history from the history of the root in both `settles` and `novelty`. Prior publication of a corollary alone does not establish prior publication of a stronger theorem. Make clear in `novelty` which result the classification covers, even if you know little about earlier work.

If the histories differ, also tell the user in `reasons` which result determined `origin`, explain why you chose it and flag the choice for review before submission.

### Describe the sources

List in `sources` every bibliography entry bearing on the result itself, including works that pose the problem. Omit works used only for technical lemmas. Use `[]` if no entry qualifies. For each entry give its `key` and a `note` identifying the relevant passage by location and describing what it proves or states without proof. Identify weaker or more specialized results precisely. The registry file and README print this note if the entry remains in the bibliography.

Choose `relationship` from the following values.

- `formalizes` means the library formalizes the source’s proof.
- `adapts` means the proof follows the source and changes or extends its result.
- `independently-proves` means the source proves the same result and the library’s proof does not come from it.
- `background` covers the problem statement or context.
- Use `other` for another relationship or one the evidence leaves open. Explain any uncertainty in the note.

For `original`, use only `background` or `other`. For `source-based`, the registry asks for at least one of the first three relationships. A record’s `source` key alone cannot show how the proof relates to the work. If no entry supports a qualifying relationship, keep the classification the evidence warrants and flag the gap in `reasons`.

### Identify earlier formal proofs

In `related_formalizations`, list each earlier formal proof of all or part of the result named in any of the four sources of evidence, whatever the proof assistant. An import alone does not establish that the library already contains a proof of the result. Return `[]` if the files name none. In that case the report will also tell the user that the program conducted no separate search for earlier formal proofs.

In each entry’s `id`, copy the address or identifier exactly as recorded. In `note`, say in one sentence what the earlier proof establishes and how the two proofs relate. Use the registry’s separate vocabulary for `relationship` here. The library may use the earlier work (`builds-on`), change or extend it (`adapts`), prove the same result independently (`independent`), supersede it (`supersedes`) or have another relationship (`other`).

### Show where to check the account

In `stated_in`, locate the evidence for each claim in `settles`, `novelty`, the source notes and `related_formalizations`. Give `root.md`, a declaration name for its record, a question file or a bibliography key. The reader checking the first decision uses these locations. The user receives them in `decisions.md`. The public package omits this field.

### Compare the original formulations

In `divergences`, describe only differences between the proposition in `root.md` and the Lean statement of `{{root}}`. Compare them yourself using the root record and the original files in `{{work}}/first/lean/`. The root module may have moved since then. Locate the original declaration there by name and check the definitions it used. Check assumptions, domains, indexing, endpoints and empty cases. A total operation in Lean can assign a value where the written problem leaves one undefined. Explain what each formulation says wherever they differ. If they agree, say so in one plain sentence. Leave proof details out of this field.

### Classify the result

Give one or two arXiv categories in `arxiv` and one to eight five-character MSC2020 codes in `msc2020`, such as `05A15`. In each list put the primary classification first. The program checks only the format, so use codes you know to be valid.

## When this is the second decision

If you received `reading.json` and `previous/`, an independent reader found a problem that affects the comparison or the material passed to later readers. Reconstruct the first comparison from `previous/decision.json` and any accepted derivations in `previous/derivations/`. On a retry, `previous-output/` contains work on the second decision, if any.

Check every claim marked `holds: false` in `reading.json` against the original evidence. Reconsider the options in light of the corrected facts. You can keep the same choice if the evidence still supports it. Submit the whole decision and all its derivations again, including any you can reuse unchanged. There is no further independent reading of the selection.

## Before submitting

Check the eligibility of your choice and build each derivation exactly as submitted. If you have more than one option, give a distinct runner-up. Verify the codes and categories. Check that every text field is nonempty and that every source and earlier formal proof has a note.
