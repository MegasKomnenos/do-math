# Choose the proof and main theorem

Choose the argument that best explains why `{{root}}` holds. Decide which theorem to put at the center of the paper and how to prove the root. You may see how to derive the root from a theorem the researchers never used for that purpose. If you can supply the derivation, compare that argument with the existing proofs.

Every option must meet the standards of a research paper. It must state the result precisely, give an argument a reader can check and credit earlier work.

Among proofs that meet these standards, give priority to insight. Weigh elegance and brevity after insight. A longer proof may reveal more about the objects and explain why the result holds.

For example, one proof might show that the entries in each row of a table rise to a peak and then fall. Another might also explain where the peak occurs and how its position changes from one row to the next. Consider what this extra information helps a reader understand. A stronger conclusion alone tells you little about the insight a proof offers.

Later editors may simplify the proof. They must preserve the statement of the main theorem and still derive the root from it. Your account will guide the writers of the paper and README. Your description of the result and its origins will also appear in the public files.

## Find the available routes

Read `root.md` and `digest.md` in full. The first gives the problem in words. The digest gives its Lean statement and identifies candidates for the main theorem.

* The first list includes every declaration whose own proof formally settles the root. Each qualifies as a main theorem, even if it proves the root under another name. Below each proof you’ll find counts for the declaration and its dependencies, followed by descriptions of the elements marked `unit` in their records. A unit plays a distinct role in the argument and can even be a definition. A separate line identifies the units that qualify as main theorems.
* The last section gives the statements and descriptions of eligible theorems marked `unit` that lie outside those proofs and their dependencies.

Choose the main theorem from the declarations listed as proofs of the root or from the eligible units in either list.

A statement may have several proofs. To qualify as the main theorem, the declaration you choose must have its own accepted proof, complete in Lean using only the allowed axioms. Every premise it uses from the canon must be settled.

Ordinarily, one accepted proof settles a statement once its premises are settled. Even a written proof can settle a premise. If you use that premise in Lean, check which declaration supplies a complete proof. Using an unfinished declaration carries its gap into your Lean proof.

### Read the arguments behind the lists

In `index.json`, look up the full declaration name under `entries`. Use `module`, `file` and `span` (start line, start column, end line, end column) to locate the declaration in `canon/lean/`. Read the corresponding record in `canon/records/`.

The index gives the declaration’s `kind` and `statement`. Follow `statement_uses` for references in the statement and `uses` for dependencies of the proof or definition. Check `lean_proof` (`complete` or `sorry`) and `axioms` to see what Lean established. The index alone can’t tell you whether the research accepted a proof.

### What if the statement is disputed?

The research established the root with a formal proof. A separate theorem may qualify even if its statement is disputed. When accepted arguments would settle both that statement and its negation, the research excludes both sides as premises for settling other statements. The individual proofs can still qualify.

The digest omits these conflicts. A record’s `refutes` field can identify a negation without telling you whether the research accepted both proofs. If the files suggest a conflict, examine the arguments. In `reasons`, explain what the evidence shows and what remains uncertain.

## Check how the root follows

The package needs a proof under the original name `{{root}}`, even if another declaration already proves the same proposition. For each option, decide whether to keep the existing proof or supply a new one.

* `present` keeps the proof attached to `{{root}}` itself. Check in the index that it’s complete and uses only the allowed axioms ({{allowed_axioms}}). If the main theorem has a different name, this proof must depend on it. In that case, the program checks the dependency but doesn’t require separate acceptance of the existing root proof. Apply the same research standards to that argument as to every other option.
* `derivation` replaces the root proof with one you supply. You need this option if the existing proof is incomplete or fails the conditions above. Even if the main theorem states the root under a different name, the replacement must actually use that theorem.

The program follows references in statements, definitions and proofs. A mention in a statement may be enough to connect two declarations in the index. Read the proof itself to establish how it uses the main theorem.

## Compare the arguments

Read the account of the whole problem in `canon/questions/q0.md` if it’s available. Look under `canon/approaches/` for earlier attempts at individual statements.

Consider each proof in the first list. What might a reader gain if you led with one of the eligible theorems that proof uses? For each eligible theorem outside those routes, check whether it yields the root, either on its own or with other results in the library. A theorem the research never used to settle the root may still offer the clearest way to explain it.

For every route worth serious consideration, work through the main theorem and its definitions in Lean. Read its record and the records of the results the proof depends on. Trace the proof to see what makes the hard step possible and what the argument explains that the root statement leaves unclear.

For a theorem outside the existing routes, check whether it relies on the proof you would replace. If it does, using that theorem to supply the missing proof would make the argument circular. If you can derive the root from it without circularity and the argument offers further insight, include that option.

If you delegate the study of individual routes, give each helper the comparison criteria and relevant files. Use the canon’s names and formulations to explain which results to look for and how they might bear on the root. Ask what each proof reveals, which steps it relies on and what a reader would gain or lose by following it. Check the facts yourself and make the decision.

## Establish a new derivation

For each `derivation`, work in a separate copy of `canon/lean/` outside `output/`. To locate the current root module, look under `file` in the index entry for `{{root}}`.

Replace only the proof of the root and add any necessary `public import` lines. If the main theorem has a different name, use it in the new proof. Preserve the statement character for character. Keep its context and every other declaration intact. You can’t import a module that itself imports the root module, even indirectly.

Follow the Lean reference at the end of this assignment. Use the broker to build the replacement module in your copy. To inspect the axioms, you can temporarily add `#print axioms {{root}}` as the last line. Remove that line and build the exact file you’ll submit. Return the entire module as `output/derivations/<option id>.lean`. A `present` route needs no such file.

The program checks the build, the root statement and its definitions, the allowed axioms and the dependency on the main theorem. A derivation file takes precedence over the route label, so supply one only for a `derivation`.

Leave known failures out of `options`. In `reasons`, explain any exclusion that affects the comparison. If no route qualifies, omit `decision.json`. There’s no separate form for that outcome.

The program rejects an ineligible choice. If your choice qualifies but the program rejects a derivation for another option, that alternative stays in the comparison.

Only the first decision goes to an independent reader. The reader receives the full list of options but only the derivation files the program accepted.

## Record your decision

Write `output/decision.json` in the format below. If you received `reading.json` and `previous/`, follow “When this is the second decision” below before submitting.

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

Give each option a unique `id` beginning with a lowercase letter. Use a single letter or a short word containing only lowercase letters, digits and hyphens. Use the same ID for its derivation file.

* In `main`, give the full name of the main theorem. Set `route` to `present` for the existing proof of `{{root}}` or `derivation` for a proof you supply.
* In `proves`, state the main theorem in words. Include its hypotheses and conclusion and explain what it says beyond the root. In `rests_on`, name the results the argument relies on, including any from the literature or established by computation.
* In `for` and `against`, weigh the advantages and disadvantages of presenting the result this way. Distinguish the facts from your assessment of their importance.

In `size`, report how many elements, modules and lines of declarations the route uses. Start at `{{root}}` even if the main theorem differs. Follow both `uses` and `statement_uses` in the index. Count each entry once, count distinct modules and add `span[2] - span[0] + 1` lines per entry. Use the totals in the digest when they describe this route.

For a replacement proof, start with the new root declaration and trace its dependencies from the new file into the index. In the total, use the length of the new declaration in place of the old one. Give the new length separately too. Label any estimates and explain how you obtained them.

### Explain the choice

- Set `choice` to the ID of an eligible option. Give the ID of the next best option in `runner_up`, or use `null` if there’s only one option.
- In `reasons`, explain what readers gain from your choice and why you prefer it to the runner-up and any other options. Several proofs can serve readers well. A difference in what the proofs explain can justify your choice even if you find no fault with the others. The program copies your reasons into `decisions.md` for the user.
- In `sentence`, state the result you chose to present in one sentence for a reader in the field. Make the scope clear even to someone who sees only this sentence. The program uses it in the package README, the registry description and any new listing it adds to the repository README. Omit Lean names and comparisons with other proofs.
- In `account`, state the result and explain the main difficulty. Show how the key steps establish the main theorem and how the root follows from it. Refer to elements by their Lean names in backticks. The paper team and README writer receive this account in place of the research overview. Describe only the selected proof. Explain the mathematical connections in enough detail for a later writer to recognize the argument even if an editor renames a lemma.

## Document the origin of the result

Base `registry` on `root.md`, the records, the files under `canon/questions/` and `canon/bibliography.bib`. Check all four places for prior work, including earlier formal proofs. Some materials may be missing. State what the available evidence establishes and where it falls short. Leave claims of priority, importance and likely readership to the user.

### Identify the result and its history

In `settles`, tell a mathematician in a sentence or two what the result establishes. As far as the files show, identify whose conjecture, problem or question it settles, where it appeared and its number there. For a known theorem, give the attribution and location. If the problem in words differs from the Lean proposition, limit the claim to what the proof establishes and explain what remains open about the intended problem.

The README prints `settles`, followed by a single classification of the result’s origin and your account of earlier work in `novelty`.

In `novelty`, describe earlier proofs and partial results, the literature searches recorded during the research and what remains unknown. Missing search records don’t establish that nobody searched. Say explicitly when you can’t tell whether the result is new.

Set `origin` to `source-based` if the evidence shows that the result was known and published, even if this proof is new. Otherwise, use `original`. This includes a first proof of an open conjecture and cases where the publication history is uncertain. For `original`, the registry file also includes `novelty`.

When a separate theorem leads the package, distinguish its history from that of the root in both `settles` and `novelty`. Prior publication of a corollary alone doesn’t establish prior publication of a stronger theorem. Make clear in `novelty` which result the classification covers, even if you know little about earlier work.

If the histories differ, also use `reasons` to tell the user which result determined `origin` and why you chose it. Flag that choice for review before submission.

### Describe the sources

In `sources`, list every bibliography entry that bears on the result itself, including works that pose the problem. Omit works used only for technical lemmas. Use `[]` if no entry qualifies.

For each entry, give its `key` and a `note` that locates the relevant passage and describes what it proves or states without proof. Identify weaker or more specialized results precisely. The registry file and README print this note if the entry remains in the bibliography.

Choose `relationship` from the following values.

- `formalizes` means the library formalizes the source’s proof.
- `adapts` means the proof follows the source and changes or extends its result.
- `independently-proves` means the source proves the same result and the library’s proof does not come from that source.
- `background` covers the problem statement or context.
- Use `other` for another relationship or one the evidence leaves open. Explain any uncertainty in the note.

For `original`, use only `background` or `other`. For `source-based`, the registry asks for at least one of the first three relationships. A record’s `source` key alone can’t show how the proof relates to the work. If no entry supports a qualifying relationship, keep the classification the evidence warrants and flag the gap in `reasons`.

### Identify earlier formal proofs

Check the four sources of evidence for earlier formal proofs of all or part of the result. List every proof they name in `related_formalizations`, regardless of the proof assistant. An import alone doesn’t establish that the library already contains a proof of the result.

Return `[]` if the files name none. In that case, the report will also tell the user that the program conducted no separate search for earlier formal proofs.

In each entry’s `id`, copy the address or identifier exactly as recorded. In `note`, explain in one sentence what the earlier proof establishes and how the two proofs relate.

The registry uses a separate set of values for `relationship` here. The library may use the earlier work (`builds-on`), change or extend it (`adapts`), prove the same result independently (`independent`), supersede it (`supersedes`) or have another relationship (`other`).

### Show where to check the account

In `stated_in`, locate the evidence for each claim in `settles`, `novelty`, the source notes and `related_formalizations`. Give `root.md`, a declaration name for its record, a question file or a bibliography key. The reader checking the first decision uses these locations. The user receives them in `decisions.md`. The public package omits this field.

### Compare the original formulations

In `divergences`, describe only differences between the proposition in `root.md` and the Lean statement of `{{root}}`. Compare them yourself using the root record and the original files in `{{work}}/first/lean/`. The root module may have moved since then. Locate the original declaration there by name and check the definitions it used.

Check assumptions, domains, indexing, endpoints and empty cases. A total operation in Lean may assign a value where the written problem leaves one undefined. Wherever the formulations differ, explain what each says. If they agree, say so in one plain sentence. Omit proof details from this field.

### Classify the result

Give one or two arXiv categories in `arxiv` and one to eight five-character MSC2020 codes in `msc2020`, such as `05A15`. Put the primary classification first in each list. The program checks only the format, so use codes you know to be valid.

## When this is the second decision

If you received `reading.json` and `previous/`, an independent reader found a problem that affects the comparison or the material passed to later readers. Reconstruct the first comparison from `previous/decision.json` and any accepted derivations in `previous/derivations/`. On a retry, `previous-output/` contains work on the second decision, if any.

Check every claim marked `holds: false` in `reading.json` against the original evidence. Reconsider the options in light of the corrected facts. You can keep the same choice if the evidence still supports it. Submit the entire decision and all its derivations again, including any you can reuse unchanged. There’s no further independent reading of the selection.

## Before submitting

Check that your choice qualifies and build each derivation exactly as submitted. If you have more than one option, give a distinct runner-up. Verify the codes and categories. Check that every text field is nonempty and that every source and earlier formal proof has a note.
