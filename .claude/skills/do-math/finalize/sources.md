# Check citations before the library is frozen

The paper may cite an established result in place of a proof. Determine exactly what each work supplies and what the writer still needs to prove. A publication registry can identify a work. To verify an attribution, you also need to read the relevant passage and check what it says.

Read both assignment lists. Either can be empty.

* For each work in `cited.json`, check the citations already in the records. Correct the records and bibliography where necessary.
* For each request in `requests.json`, look for a source for the result. A request with a `source` key is a follow-up. An editor has identified a declaration in response to an earlier search. Compare that declaration with the named passage.

Use `bibliography.bib`, the complete set of `records/` and the current library under `lean/`. The package proves `{{root}}` with `{{main}}` as its main theorem. Read the declarations and definitions to establish the exact claims. Do not write or compile Lean.

## What a citation can support

A record can name a work in its `source` header or cite it in brackets in the text. The header tells the paper’s writers to cite the work in place of a proof. Keep or add that key only if you read a passage establishing the same conclusion under the same hypotheses. Translate notation and conventions explicitly. A precise statement in an abstract can suffice if it reports an established result and gives enough context to check the hypotheses. Attribute the result to the passage you saw. Do not claim to have checked an unseen proof.

A work that poses the same question or states the result as a conjecture can help establish the origin of the problem. Cite it as background in `## Literature`. A result that needs a mathematical step to give the library’s statement also belongs outside the header. Even specializing one parameter or passing from a strict bound to a non-strict one requires a deduction.

## Searching

Use the literature tools available in this session. If the session offers the standard scholarly-mcp tools, start with `list_sources` and check each database's query syntax with `describe_source`. Query it with `search`, read retained material with `extract` and retrieve a specific item by identifier with `fetch`. If a different service is configured, use the functions it provides.

If the server is absent or cannot supply the text, use other available literature sources within this assignment. You may look on the web for a preprint or an author’s own copy. Check which version you can read. Treat a reviewer’s summary in zbMATH as abstract-level access. Identify the reviewer’s account as the text you read and distinguish it from the authors’ own words.

An empty result means the database found nothing for that query. Restricted access, a database error or `source_not_enabled` leaves the question open. For `rate_limited`, wait for the indicated interval and try again.

## Check the citations in the records

For each key in `cited.json`, you receive the path and text of every record that cites the work. The `header` flag tells you whether the record names that work as its source. The `citations` array lists each distinct bracketed citation once. Check every occurrence in the text, including repetitions. Other keys may have been checked earlier.

```json
[{"key": "abel1826", "records": [{"declaration": "Lib.abel", "path": "records/Lib/abel.md", "text": "...", "header": true, "citations": ["[abel1826, p. 159]"]}]}]
```

For each key, establish which work the record cites before judging what it supports.

1. **Identify the work.** Start with the title, authors, year and any other details you have. If the first query returns nothing, try other databases and variants of those details. Count the work as found when a registry entry clearly identifies it. Record its identifier, such as a DOI, a versioned arXiv number or a Zbl or MR number.
2. **Correct the bibliography.** Keep the key. Check the authors, title, publication, year, pages and identifier against the registry. Keep notes relevant to the reference, such as the translator of an edition. Remove messages to research sessions. If a change in theorem numbering between editions matters, explain it in the record’s `## Literature`.
3. **Read the work.** Obtain as much of the text as you can. Record whether you opened the full text, parts, only an abstract or none of it.
4. **Check each attribution.** Find the passage the record relies on. Check the location, author, hypotheses, conclusion and correspondence between the source’s conventions and the library’s. Save the supporting passages as described below.

Correct errors in light of what you read. Narrow each attribution to what you could substantiate and describe how much of the work you checked. Remove references to research sessions, internal addresses beginning with `scholarly://` and pointers to missing declarations.

## Decide what the evidence supports

**Exact statement.** For each header citation you keep, check that `## Literature` identifies the passage and explains what the work establishes. Add the section or the missing explanation if necessary. Include the location, the result’s role in the work, the extent of your reading and any translation of conventions. Record the sentence and evidence in `attributions`.

**Different statement.** If the work states a weaker result, a special case or a general theorem requiring a derivation, remove the header key. In `## Literature`, cite the work in brackets and describe the actual statement and the difference. A useful comparison can remain there even when the paper must supply a proof.

### If you identified the work but could not read it

Keep the bibliography entry and report `opened` as `none`. Look for an accessible alternative such as a survey or a thesis. Cite it under its own key only for what you can verify there. Replace the header key only for an exact match. Otherwise remove it. Remove every remaining citation and attribution to the inaccessible work from the records.

### If you cannot identify the work

Remove the work only if you had enough information to recognize it and the databases answered queries that could reasonably have found it. In that case, remove the bibliography entry, the citations and the corresponding attributions. Remove the header key and any literature section that depended entirely on that work. Record where and how you searched in `note`.

If you cannot run an adequate search or distinguish plausible matches, retry temporary failures and try available alternatives. If the search remains inconclusive, handle the two lists separately. A request about a work that also appears in `cited.json` still needs an answer in `requests.json`.

* For an unresolved key in `cited.json`, leave its entry and attributions unchanged and omit its verdict from `sources.json`. Continue checking other works, even in the same record. If a sentence cites both an unresolved work and one you can check, separate the attributions as needed to correct the latter. The program rejects the incomplete output and retries if another attempt is available. If the task still cannot be completed, the run stops.
* For a search request in `requests.json` without a verified exact match, return `found: false` and explain the limits in `note`.

### What to preserve when correcting a record

Preserve the record’s account of the Lean proof. If `## Proof` contained only the citation you removed, remove the empty section too. Do not write a replacement proof. Record writers explain the Lean proof of every theorem assigned to them in this round, even when the header cites a work. If you remove `source` from a record outside those assignments, the program sends it for rewriting from Lean and a separate comparison.

Leave unrelated bibliography entries alone. If you use an existing key for a request or a replacement citation, include evidence for the new attribution even when the key is absent from `cited.json`.

## Keep evidence for each attribution

Check the precise claim made about each passage. A record might call a remark a theorem or attribute a numerical value to a table that measures a different quantity.

Include every sentence with a bracketed citation and any following sentence that continues the attribution. For a header citation, include the sentences in `## Literature` locating the result. Check claims about definitions, terminology, proofs, numerical values and the correspondence between notations as carefully as the theorem itself.

Find the passage the sentence relies on, using the stated location where given. In `sources.json`, pair the final sentence with that location and a verbatim quotation under the work’s `attributions`. Quote enough to support the whole attribution, respecting the source’s quotation limits. Keep the original language and formula notation in quotations. Write the rest of your output in English. If you read only the abstract, name the abstract as the location and quote only from it.

If a passage contradicts the record, correct the record. If the text you could read leaves the attribution unsupported, narrow it to what you verified or remove it. A claim about what a work omits needs particular care. Identify the portion you checked, quote what it says instead and limit any negative claim to that portion. A quotation alone cannot show that something is absent from the rest of a work.

Record the corrected sentence exactly. The paper’s writers rely on the records. A quotation in your output cannot repair a misleading sentence there. When the draft includes quotations, readers checking the manuscript’s attributions compare them with those passages.

## Search requests for the draft

For each row in `requests.json`, start with `declaration`. Read the Lean statement, its definitions and the record to see exactly what the paper needs. If the row has a `source` key, follow “Final check” below.

```json
[{"declaration": "Lib.abel", "result": "Abel's binomial identity", "reason": "..."}]
```

For an initial request, read `result` and `reason` together. Use the library’s mathematical terms and formulation in your queries wherever you can. Follow names and equivalent formulations you find in the request or in the literature too. A textbook or survey can supply the result even when the original publication is unavailable.

For a verified exact match, report `found: true` and supply the bibliography entry with its identifier. Reuse the existing key if the work is already listed. Otherwise give it a new key. Name that key in the record’s `source` header and write the evidence in `## Literature` as described above. Include the key and attributions in `sources.json` even if `cited.json` did not list it. Follow the same rule about reusing keys whenever you add a citation.

If you cannot verify an exact match, use `found: false`. Explain what you searched, any limits on that search and how the closest results differ from the requested claim. If the closest result is weaker, describe it in `note` only. A weaker result cannot justify either alternative below.

### A stronger form for the library

If the source gives a stronger result that the library could prove with the mathematics it already has, propose it under `stronger`. Give the full statement in `states`, with every hypothesis and constant translated into the library's notation and conventions. Give its location in `where`. The editor who tries to prove this version works from your words without opening the source. Add the work to `bibliography.bib` if needed and list its key in `sources.json`.

Do not put this work in the `source` header of the current record. The editor can try to prove the stronger form and derive the existing result from it. If the new declaration survives, a later source check must match it to the work before the paper can cite the work for that result.

### Applying a general theorem in the paper

When you can derive the library’s result from a published general theorem, the paper can cite that theorem and show the derivation. This can help even if proving the general theorem in Lean would require theory outside the library. The application itself requires no new Lean declaration.

Give the paper writer a derivation you have checked yourself. Even a complete Lean proof of the particular result may use a different argument. It cannot by itself justify this application.

Report the general theorem under `instance`.

* Identify the work by its bibliography `key` and locate the theorem in `where`.
* In `states`, give the full theorem in the library’s notation and conventions.
* In `specialisation`, give the substitutions, show why each hypothesis holds and derive the exact conclusion the library needs.

A writer assigned this application receives your statement and derivation. The writer must cite the theorem, check each hypothesis and carry out the deduction in the paper. The final paper may omit the application. Even if the writer uses it, the proof may receive no independent check.

In the record’s `## Literature`, cite the general theorem in brackets and state exactly what the source supplies. Then give your derivation separately. Distinguish the steps you checked yourself from any you attribute to the source. Give quotations for the theorem and each attributed step. Include the work in `bibliography.bib` and the corresponding evidence in `sources.json`. This application does not justify a `source` header.

### When both alternatives apply

For an initial search, consider both possibilities. You may propose a stronger statement for the library and also give a specialization for the paper, drawing on the same work or on different works. In that case, document the proposed specialization in `## Literature` as above. The draft keeps the proposed specialization only if the declaration remains in the library, the bibliography key in `instance` remains verified and the draft has not adopted the stronger form in its place.

### Final check

A request with `source` names the work that prompted the stronger form. The `result` field still describes the original search. Use the location in `reason` to reopen the passage and compare it with the **current** declaration, which may state a stronger result than the one originally sought.

If they match, enter the source and supporting evidence as for an exact match. Otherwise report `found: false`, explain the difference or the limits of your reading in `note` and keep the unsupported attribution out of the header. Leave `stronger` and `instance` null in either case. No further library changes follow.

## What you write

### Evidence by work

Write `output/sources.json`. Include each key in `cited.json`, each key you added and each existing key for which you added or changed an attribution. Omit a required verdict only for an inconclusive search, as described above.

```json
[{"key": "abel1826", "status": "verified", "identifier": "...", "opened": "full", "note": "...",
  "attributions": [{"declaration": "Lib.abel", "sentence": "...", "place": "p. 159", "quote": "..."}]}]
```

* Use `status: verified` for a work identified in a registry. Give its `identifier` from that entry. Use `removed` with an empty identifier only when an adequate search found no matching work.
* Record access separately in `opened` as `full`, `parts`, `abstract` or `none`. In `note`, describe what you read and corrected in the bibliography and records. For a removal, give the searches you made.

For each key in `cited.json`, check every record listed for that key. Your evidence replaces the earlier check for the whole key, even if only one record changed. Include every attribution that remains in those records. For a key outside `cited.json`, the program carries forward earlier evidence for unchanged citations. Supply evidence for each new or changed attribution to that work.

For each sentence covered by “Keep evidence for each attribution” above, add one entry to `attributions` under each work it cites. Give the declaration name in `declaration` and copy the complete sentence from the final record into `sentence`, including any formulas. The program looks for those words in the record, ignoring differences in whitespace. Give the location in the work under `place` and its exact words under `quote`.

For each bracketed citation, the program looks for an entry whose sentence contains that citation. It also requires at least one entry for each record whose header names the work. Use an empty array for a removed or inaccessible work. Proposing a stronger form under `stronger` does not by itself require an attribution row. Still include the evidence for any citations you must check in records, even when you reuse a key for a different purpose.

### Revised files

Return the complete bibliography in `output/bibliography.bib`.

For each record you change, return the complete file at `output/records/<path>.md`, using its path under `records/`. Keep the header between two `---` lines with one `key: value` per line, followed by sections under level-two headings. The only header key you may add is `source`. The only level-two section you may add is `## Literature`. Preserve unrelated keys and sections.

### Answers by declaration

Write `output/requests.json` with one answer per request. Use `[]` if the input list was empty.

```json
[{"declaration": "Lib.abel", "found": true, "key": "abel1826", "note": "...", "stronger": null, "instance": null}]
```

For an exact match, set `found` to `true`, give the bibliography `key` and leave both alternatives `null`. Otherwise set `found` to `false` and `key` to `null`. Explain the outcome in `note`. For an initial search, supply each justified alternative below, leaving any unused field `null`.

- `stronger` takes `{"key": "...", "states": "...", "where": "..."}`.
- `instance` takes `{"key": "...", "states": "...", "where": "...", "specialisation": "..."}`.

### Check the revised records

Check that every citation has a bibliography entry. The program recognizes bracketed citations by known keys, so a misspelling can escape it.

For each key in `cited.json` that you marked `removed` or reported as `verified` with `opened: none`, search all the records for that key. Make sure no record still cites it. If the search for a work was inconclusive and you omitted its verdict, preserve its bibliography entry, citations and attributions for the next attempt.

If you couldn’t verify a new use of a work outside `cited.json`, omit the new attribution. Leave previously checked citations alone unless you have evidence of an error.
