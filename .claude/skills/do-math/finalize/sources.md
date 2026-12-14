# Check citations before the library is frozen

Check what the records attribute to the works in `cited.json`, and answer each search request in `requests.json`. These are different questions. Finding a publication establishes its identity. Only a passage you have read can support an attribution. And only a match to the exact result in the library can justify citing that work in place of the proof.

The paper draws on these records. Correct unsupported claims here, where one change can prevent an error from spreading through the manuscript. Keep evidence of what you could read and distinguish a failed search from a work you found but could not open.

## What you are given

- `bibliography.bib`: the bibliography of the research.
- `cited.json`: the keys of the bibliography that a record cites and that are still to be checked, with the records that cite them. A work that an earlier session with this instruction verified is listed again only when a record that cites it has been written since. Otherwise it needs no entry from you. A record cites a work in two ways. Its header can name the key under `source`, which says that the result of the record is taken from that work. And its text can carry a citation, which is the key between square brackets, alone or followed by a comma and the place in the work, as in `[abel1826, p. 159]`. For each record the entry gives the path, the text, whether the header names the key (`header`), and the citations of the key as the text writes them (`citations`).

```json
[{"key": "abel1826", "records": [{"declaration": "Lib.abel", "path": "records/Lib/abel.md", "text": "...", "header": true, "citations": ["[abel1826, p. 159]"]}]}]
```

- `requests.json`: the results for which a source is wanted, each with the declaration that states it, the name under which the result is known, and the reason. An entry can also carry `source`, the key of a bibliography entry, and the section "The requests" says what that means. The array can be empty.

```json
[{"declaration": "Lib.abel", "result": "Abel's binomial identity", "reason": "..."}]
```

- `records/`: all records. `lean/`: the library, for the exact statement of a declaration. You write no Lean and compile nothing. The library's root is `{{root}}` and its main theorem `{{main}}`.

## Searching

Use the literature tools available in this session. If the session offers the standard scholarly-mcp tools, start with `list_sources` and check each database's query syntax with `describe_source`. Query it with `search`, read retained material with `extract` and retrieve a specific item by identifier with `fetch`. If a different service is configured, use the functions it provides.

If the server is absent or cannot supply the text, use other available literature sources within this assignment. You may look on the web for a preprint or an author’s own copy. Check which version you can read. A reviewer’s summary in zbMATH counts as an abstract.

Read the outcome of each search exactly. An empty result says that this source returned nothing for this expression. A result marked restricted, a database error, or the code `source_not_enabled` says nothing about whether the work exists. `rate_limited` says that the source refused for the moment, so try again after the interval it names.

## The cited sources

For each key of `cited.json`, work through these steps.

1. **Find the work.** Start with the bibliographic details you have, such as the title, authors and year. If the first search returns nothing, try other databases and variants of those details. A work is found when a registry entry clearly identifies it. Record its identifier, such as a DOI, a versioned arXiv number or a Zbl or MR number. If you lack enough information or access to distinguish the work, treat the search as inconclusive.
2. **Correct the entry.** Keep the key. Match bibliographic details such as authors, title, publication, year, pages and identifier to the registry. Keep notes relevant to the reference, such as the translator of an edition. Remove messages to research sessions. If a change in theorem numbering between editions matters, explain it in the record's `## Literature`.
3. **Open it as far as it opens**, and note how far it opened, whether to the full text, to parts of it, to the abstract only, or not at all.
4. **Check what the records say of it**, sentence by sentence, as described in “What is checked, sentence by sentence”. Does the work state what the record says it states, at the place the record gives, under the hypotheses the record gives, and is it attributed to the right author? Where the record says how the source's notation corresponds to the library's, does that hold?

One rule governs every correction. Nothing is said of a source beyond what was opened. If you opened the full text and the theorem stands there as described, the passage stays. If the record is wrong about something you can see, such as the number of a theorem, a hypothesis or an attribution, correct it from what you see. If you could open only the abstract, the record can say what the abstract shows, and a statement about a particular theorem or proof inside the work is cut back to that. Where the record gives an account of how much of the source was read, bring it to what was opened in this check.

Write attributions for readers of the package. Remove references to research sessions, internal addresses beginning with `scholarly://` and pointers to missing declarations.

## Decide what the evidence supports

**Exact statement.** Keep a header key `source` only if you read the result in the form the library states it, under the standard in “The requests”. Even an abstract can supply a precise statement. Never infer an unseen proof from it. For every header you keep, check the location and attribution in `## Literature`. If the section or the relevant sentence is missing, supply it from what you read. Give the location, the statement’s role in the work, the extent of your reading and any translation of conventions. Include the sentence and its evidence in `attributions`.

**Different statement.** If the work states a weaker result, a special case or a general theorem requiring a derivation, remove the header key. In `## Literature`, cite the work in brackets and describe the actual statement and the difference. A useful comparison can remain there even when the paper must supply a proof.

**Work identified but inaccessible.** Keep the bibliography entry and report `opened` as `none`. Look for an accessible alternative such as a survey or a thesis. Cite it under its own key only for what you can verify there. Replace the header key only for an exact match. Otherwise remove it. Remove every remaining citation and attribution to the inaccessible work from the records.

**Work not found after successful searches.** Remove its bibliography entry, the citations and the corresponding attributions. Remove the header key and any literature section that depended entirely on that work. Record where and how you searched in `note`.

**Search inconclusive.** Missing tools, restricted access and failed queries do not count as searches that found nothing. Retry temporary failures and try available alternatives. If you still cannot resolve a key in `cited.json`, leave its entry and attributions unchanged and omit its verdict from `sources.json`. Continue checking the other works, including those in the same record. The program rejects the incomplete output, allowing a retry if available and stopping if the task still cannot be completed. For a search request without a verified exact match, return `found: false` and explain the limits in `note`.

Preserve the mathematical argument. If a removed citation was the entire `## Proof`, remove that reference. Do not write a new proof. Writers assigned a record in this step were asked to include a proof from Lean even for cited results. If an older record loses its header citation and was not already assigned for rewriting in this step, the program requests a rewrite from Lean and a separate comparison of the rewritten record with the Lean argument.

Leave unrelated bibliography entries alone. If you use an existing key for a request or a replacement citation, include evidence for the new attribution even when the key is absent from `cited.json`.

## What is checked, sentence by sentence

A work can contain the result but give it as a remark where the record calls it a theorem. It can use a different name for the object or tabulate a nearby quantity. Check each attribution at its stated location.

Include every sentence with a bracketed citation and any following sentence that continues the attribution. For a header citation, include the sentences in `## Literature` locating the result. Check claims about definitions, terminology, proofs, numerical values and the correspondence between notations as carefully as the theorem itself.

For each of these sentences, open the work at the place the sentence names and read what stands there. Where the sentence names no place, find the place in the work on which it rests. Then enter the sentence under `attributions` in the work's entry of `sources.json`, with the place and with the words of the work at that place. Copy the words exactly, in the language of the work, with a formula in the notation of the work, and take enough of them to show everything that the sentence attributes. The quotation is the one thing you write that is not put into English. For a work of which you opened the abstract only, the place is the abstract, and the words are words of the abstract.

Where the words do not show what the sentence says, the sentence is wrong. Correct it from the words, by the rule above, and enter the sentence as you corrected it. Where the work, opened and searched, does not have what the sentence says at any place, the sentence loses the citation and what it said of the work, as for a work that could not be opened. A sentence that says what a work does not contain cannot be shown by words of the work. Enter it as well, with the place that was read for it and the words there that show what the work has in its stead. Such a sentence stands only as far as that reading reaches, and it says so, for example with "the sections that were read do not treat".

The words are copied, and not summarised, because a summary can carry the same mistake as the sentence that it is meant to check. They are also kept for a later use. The paper is written from the records, and it says of a work only what was read. When the draft carries quotations, the paper’s coverage readers receive them to check attributions. The section writers work from the records, so a quotation in your output cannot repair a misleading record.

## The requests

For each entry of `requests.json`, read the Lean statement of the declaration and its record, and search for a work that states the result. The name under `result` is where the search begins. A classical result often stands in a textbook or a survey as well as in the paper it is named after, and either will do.

Enter the work under the header key `source` only when it states the result in the form the library has. That means the same hypotheses and the same conclusion, up to notation and to conventions that can be stated exactly, such as an index that starts at one. A source that proves a weaker form does not state the result in that form. Neither does one that gives a non-strict inequality where the library has a strict one, a special case, or a general theorem from which the library's statement would still have to be derived. You have to have seen the statement in the source, so a work that you could not open far enough to read the statement is not entered.

When you find such a source, do three things.

- Add its entry to `bibliography.bib` under a new key in the manner of the existing keys, with its identifier.
- Add the header key `source` to the record.
- Write the record's part `## Literature`. It gives the precise place of the result in the source, how much of the source you read, where the statement stands in what you read (a main theorem with its proof, a remark, a result the source attributes to earlier work), and how the source's notation and conventions correspond to the library's.

The new key is listed in `sources.json` like every other.

Where `bibliography.bib` already has an entry for the work, add no second entry, since the paper's references would then print the work twice. `cited.json` need not list such an entry. Cite the work under the key it has, and list that key in `sources.json` with the attribution of each sentence you wrote. The same holds wherever this instruction has you add the entry of a work.

If you cannot verify an exact match, use `found: false`. Explain what you searched, any limits on that search and how close results differ. Check whether either of the following routes applies.

**A stronger form for the library.** If the source gives a stronger result that the library could prove with the mathematics it already has, propose it under `stronger`. For example, the existing argument might work with a better constant, a wider range or a weaker hypothesis. Give the full statement in `states`, with every hypothesis and constant translated into the library's notation and conventions. Give its location in `where`. The editor who tries to prove this version works from your words without opening the source. Add the work to `bibliography.bib` if needed and list its key in `sources.json`.

Keep `source` out of the current statement’s header for this work. The editor can try to prove the stronger form and derive the existing result from it. If the new declaration survives, a later source check must match it to the work before the paper can cite the work for that result.

**A specialisation for the paper.** Suppose the result follows by applying a general theorem whose proof would require a theory outside the library. For example, a series expansion might follow from the Lagrange inversion formula for one choice of function, or an estimate might give the bound at one value of a parameter. The application can supply a proof of the particular result in the paper without a new Lean declaration.

Report such a theorem under `instance` with these fields.

- `key`: the key of the work.
- `states`: what the theorem states, in full, in the notation and the conventions of the library.
- `where`: where the theorem stands in the work.
- `specialisation`: the choice of the data of the theorem, and the steps by which the library's statement follows from the theorem.

A paper writer assigned this application receives your statement and specialisation. The writer must cite the theorem, check each hypothesis and carry out the remaining steps in the proof. Give the writer a complete derivation that you have checked yourself. Show the substitutions, why each hypothesis holds and how the conclusion gives the library's exact result. The library’s own proof may use a different argument and cannot by itself justify this application.

Enter the theorem into the record as well, in its part `## Literature`. Say there that the result is an instance of the theorem, with the citation in brackets, and give the specialisation. The record receives no header key `source`, because the work does not state the form the library has. Add the entry of the work to `bibliography.bib` and list its key in `sources.json`, with the attribution of the sentence that you wrote, as for every sentence that cites a work.

For an initial search, consider both possibilities. You may propose a stronger statement for the library and also give a specialisation for the paper, drawing on the same work or on different works. In that case write `## Literature` for the instance as above. The draft keeps the proposed specialisation only if the declaration remains in the library, the source key remains verified and the draft has not adopted the stronger form in its place.

Reporting an application does not guarantee that it appears in the final paper or that it receives an independent proof check.

Describe weaker near matches in `note` only. They justify neither an exact match nor a `stronger` or `instance` entry.

A request that carries `source` is a final check after a report under `stronger`. No further library changes follow. Leave both `stronger` and `instance` null on this request. Its declaration was added to the library so that the library states what that source states. Open the source again and compare it with the declaration as it now stands in `lean/`. Where the source states exactly this form, enter it as described above and list its key in `sources.json`. Where the declaration says something else after all, the answer is that none was found, and the note says in what the two differ.

## What you write

- `output/sources.json` needs one entry for each key in `cited.json`, each key you added and each existing key you newly cited. Omit only verdicts you cannot give because the search was inconclusive. This makes the incomplete check visible to the program.

```json
[{"key": "abel1826", "status": "verified", "identifier": "...", "opened": "full", "note": "...",
  "attributions": [{"declaration": "Lib.abel", "sentence": "...", "place": "p. 159", "quote": "..."}]}]
```

`status` is `verified` when the work was found in a registry and `removed` only after successful searches failed to find it. For an inconclusive search on a cited key, omit the verdict as described above. `identifier` is the identifier that you took from the registry's entry, empty for a removed work. `opened` is `full`, `parts`, `abstract` or `none`. `note` says what was read and what was corrected in the entry and in the records, or, for a removal, where you searched.

For each key in `cited.json`, check every record listed for that key. Your evidence replaces the earlier check for the whole key, even if only one record changed. Include every attribution that remains in those records. For a key outside `cited.json`, the program carries forward earlier evidence for unchanged citations. Supply evidence for each new or changed attribution to that work.

For each sentence covered by “What is checked, sentence by sentence”, add one entry to `attributions` under each work it cites. Give the declaration name in `declaration` and copy the complete sentence from the final record into `sentence`, including any formulas. The program looks for those words in the record, ignoring differences in whitespace. Give the location in the work under `place` and its exact words under `quote`.

The program requires, for every citation in brackets of the work, an entry whose sentence contains that citation, and at least one entry for every record whose header names the work. The array is empty in three cases. These are a work that is removed, a work that is opened as `none`, and a work that no record cites, which is the case of a work reported under `stronger` alone.

- `output/bibliography.bib`: the complete bibliography as it now stands.
- For each record you change, return the complete file at `output/records/<path>.md`, using its path under `records/`. Keep the header between two `---` lines with one `key: value` per line, followed by sections under level-two headings. The only header key you may add is `source`. The only level-two section you may add is `## Literature`. Preserve unrelated keys and sections.
- `output/requests.json`, with one entry for each entry of the `requests.json` you were given, or an empty array if that was empty:

```json
[{"declaration": "Lib.abel", "found": true, "key": "abel1826", "note": "...", "stronger": null, "instance": null}]
```

`key` is the key of the source you entered, `null` when `found` is false. `stronger` is `null`, or, for a source that states a stronger or a more general form than the library, `{"key": "...", "states": "...", "where": "..."}`, and `found` is then false. `instance` is `null`, or, for a general theorem of which the library's statement is an instance, `{"key": "...", "states": "...", "where": "...", "specialisation": "..."}`, and `found` is then false as well.

Check that every final citation has a bibliography entry. The program recognizes bracketed citations by known keys, so a misspelling can escape it. Search all the records for the keys of works you removed or identified but could not open. Make sure no record still cites them.
