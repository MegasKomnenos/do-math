# Check the timeline against the archive

A visitor browsing the timeline should be able to tell what happened and decide whether to open the archived record. Compare each assigned entry with the archive and correct omissions and unsupported claims. Even a factually accurate entry may need editing if it retells the proof and obscures the event.

Preserve the judgments recorded at the time and make clear who made them, even when you disagree. Leave the mathematics as the researchers assessed it. Mention a connection with another event only if the record establishes it.

## Find the evidence for each entry

Read `entries.json` in full. The timeline presents changes to the shared library and its records in the order they were published. Undated snapshots of approaches and questions follow. You receive only your batch and its archive files. Here is a publication entry.

```json
[{"event": 17, "date": "2026-11-22", "by": "explore", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

The writer supplied `text` and `list`. The program supplies the event number, date when available, origin of the work (`by`) and archive path (`record`). When a finding refers to a proof by version number, the program can also supply the version in place when the finding was published (`versions_at_publication`). You do not receive the writer’s ledger. Check the entry against the archived evidence yourself.

Open `archive/<record>`. A path under `knowledge/` identifies a publication. Read its entire folder. Use the filename in `record` to identify the publication. The same folder can contain a proposal and the decision about it.

* `change.json` describes a reviewed proposal. Look for what actually entered the library.
* If `record` points to `assessment.json`, the entry covers a separate review of published proofs.
* `organization.json` describes the organizer’s work, which can include merging questions.
* `questions.json` lists questions the operator placed. In `descriptions.json`, `modules` and `folders` name the descriptions the operator published. Names under `skipped` no longer matched the library. Correct any claim that this publication updated those descriptions.

For an approach under `canon/approaches/` or a question account under `canon/questions/`, read the named file. Its position in the timeline cannot date a discovery. Attribute a closing `## Review` to the reviewer. The archive can preserve an unfinished approach even after a different proof succeeds.

When a reviewer declined a replacement and the peer proposed no approach entry for that statement, the program could create one. Its title identifies the change. Several replacements can concern one statement. Read `## Idea` and `## Where it stops` for the proposals and the reviewer’s reasons. Use a matching `assessment.json` if supplied. If the record leaves the proof unidentified, do not infer its name from the title.

Inside archived files, `<account>` can replace the account name or home folder name in a path. Use the record paths exactly as supplied. Do not compile anything.

## Check attribution and publication

Use `by` to check the source of the work when known. In an `attempt`, a researcher pursued the problem or an independent part of it. In an `explore` session, a researcher investigated a question that could remain open. A `formalizer` worked on a Lean proof of an assigned statement. A peer developed work for publication and a reviewer assessed it. The organizer maintained the library and the account of the whole problem. The operator is the agent helping the user run the research.

When `by` is `submission`, distinguish who submitted the work from who did it. Open `provenance.json` and read the fields in the `submission` object together.

- `by: operator` identifies the operator as submitter. The work may have been done by a researcher.
- If `role` is `attempt`, `explore` or `formalizer`, a researcher in that role submitted part of the work while continuing the task.
- `role: review` identifies a request for repairs. If `submission.reconciliation` is present too, the peer also had to resolve a conflict with intervening work.
- `role: reconciliation` means the conflict prompted this submission. In that case `repair: true` means the deferred work was itself a repair.

For a reviewed change, start with `applied.json` for additions and replacements. Check `withheld` in `applied.json` before using the title, description or assessment. Those texts can include work deferred because of another publication. Reconciliation gives that work another chance at review. Only a later publication can show whether the deferred work eventually entered the library.

In `assessment.json`, match `elements` by name and check `correct` and `accepted` separately. Distinguish confirmation, acceptance and publication. A proof may have been published without acceptance, or accepted and then deferred.

For each question or resolution in the published `change.json`, match its `id` to `proposal` in the corresponding list in `assessment.json`. For a resolution, `id` identifies the proposal and `question` identifies the question it answers. Look for `verdict: admitted` for a question or `resolved: true` for an accepted resolution. Count a resolution only if the reviewer accepted it and the publication included it. An accepted resolution can cite a proof that was deferred. Preserve both facts if that happened. If the files give only the question ID and the action taken, report just those facts.

For an organizer’s publication, compare `organization.json` with `applied.json`. An organizer could add a proof without a separate official review. When retiring a declaration, the organizer could transfer its proof to the original name for that statement. Look under `retired` and check the account of any transfer that matters to the event.

## Check each finding against the proof in place at publication

A proof can change under the same declaration name. Even the Lean source can stay the same if only the written argument changes. Check which version the reviewer examined before describing any change of verdict.

Read `findings` in `assessment.json` for both reviewed changes and separate reviews. In a finding, `"status": "confirmed"` means the reviewer confirmed a defect. In `elements`, `"correct": "confirmed"` means the reviewer confirmed the proof.

Confirming a defect alone leaves the proof verdict unchanged. For each name in `invalidates` (withdraw confirmation) or `validates` (confirm or restore it), look up that name in the finding’s `proof_versions`.

* For a numeric version, compare it with the value for the same name in `versions_at_publication` on the row in `entries.json`. The program traces which publication installed the proof under that name, including any replacement in this event. Zero means the initial proof. A match means the request applied. A different number means another proof was in place. A null value means the name had been retired.
* For `"candidate"`, the request applied to the proposal only if the name appears in `added` or `replaced` in this change’s `applied.json`.

Keep the reviewer’s judgment even when the request did not apply. Correct any suggestion that a finding about an earlier or uninstalled proof changed the verdict on another argument. If the version evidence is missing, limit the entry to the judgment the files support. An absent field does not mean version zero.

When a confirmation took effect, look for `accepted` in the finding. A value of `true` means the reviewer also accepted the proof. A value of `false` means the reviewer confirmed its correctness but withheld acceptance. If the finding omits `accepted`, the previous acceptance decision stands. The files in this folder may not tell you what that decision was.

## Check requests to reopen questions

Check each finding’s `reopens` list in `assessment.json` even if the proof verdict did not change. Keep the reviewer’s request and the ID used in the finding. If the question was already open, the request leaves it open. If the files do not establish a change from resolved to open, correct any claim that the question reopened.

For questions other than `q0`, the request clears all resolutions then in force. These include any resolution the same publication just recorded for that question. Check that the entry reports both actions in that case.

After a merge, the old ID is an alias for the surviving question. A request under either ID clears all the survivor’s resolutions, including those it inherited.

The question about the whole problem, `q0`, is resolved only while the root is formally proved or refuted. A request to reopen `q0` has no effect on its status. Attribute a reopening of `q0` only to a documented loss of that formal settlement.

## Check what the entry tells a visitor

Use two to four sentences to explain what happened. Give enough of the mathematics to identify the work without retelling the proof. Naming the method can help a visitor recognize an argument. Describe the objects and claims in terms a visitor can understand without knowing the research roles.

### Publications

Check who contributed the work, what was published and what the reviewer concluded, as far as the evidence shows.

- *Attribution.* Distinguish the submitter from the researcher. Mention any repairs the reviewer requested. For reconciliation, explain as far as the record shows that earlier work had already been reviewed but was deferred because of an intervening change to the same material. Identify what the new publication actually carried. Omit routine preparation by a peer.
- *Which names to check.* For a reviewed change, include the additions and replacements actually published. Mention any deferral without listing withheld elements as published. For an organizer's work, count only additions. A proof edited solely to update a reference after a removal does not count. For a separate review of published proofs, include each distinct name in `validates` or `invalidates`, even if the request had no effect.
- *What to say about each element.* Give the exact Lean name between backticks and a brief clause describing what it defines or asserts. Use a formula only if words alone would fit a neighboring statement equally well. If the folder does not say what the declaration means, keep its name and use the clause to report the action and the limit of the evidence. For example, a review might confirm a proof without stating the bound it proves. A name alone cannot supply that bound.
- *Review.* If the record gives a judgment, attribute it to the reviewer in one sentence. Include the recorded conclusions on correctness, acceptance and contribution, with the number and kind of reservations where given. For a separate review, summarize the findings and describe their documented effects in the text or list. Leave detailed reasons in the archive. Omit the sentence when there is no judgment.
- *Questions.* Check each question admitted, placed by the operator or merged by the organizer. Include questions for which a reviewer accepted a resolution or requested reopening. Look for the ID in backticks, the action and the subject if known. For a merge, check both IDs and which one survived.

### Where to put the names

For up to three elements, include the names and clauses in `text`. With more than three, give the count and kinds of elements in the summary and put each name and clause in its own item in `list`. The summary may still refer to a listed name.

Questions don’t count toward the three elements. Keep them in the text if they fit comfortably. If the details would make the summary hard to read or take it over 120 words, summarize the actions in `text` and put the details in a separate group of questions in `list`. This applies even when the publication contains no Lean declarations. Check for an item for each question, with both IDs together for a merge.

### Approaches and questions

An approach entry names the idea, describes what the researchers tried and states what they established and where they stopped. A completed calculation need not resolve the problem. Claim acceptance only if the record establishes it.

A question entry explains what the researchers wanted to know, how far the record answers the question and what remains unclear or unfinished. Summarize the subject of a long account without retelling its argument. Leave `list` empty for both kinds of snapshot.

## Read the entry on its own

The timeline supplies a heading and a path to the record. For publications the heading gives the sequence number, date when available and kind. For approaches it gives the statement name and approach title. For questions it gives the question name. Avoid repeating those details. Preserve a question’s full name where required, even if it starts with a session identifier.

Check every sentence and list item against the evidence, then check what the visitor would learn from the whole entry. A reader can mistake a delayed publication for a negative verdict or an abandoned approach for a refuted one. Preserve distinctions that change which record the reader would open and why.

Remove local machine paths and identifiers for sessions, changes and builds. Keep question IDs intact. Omit references to other entries and commentary about this package. Preserve the writer’s wording wherever it serves. If much of an entry is unsupported, reconstruct it from the record. Apply the same standard to your replacement. Finish the entire batch even after finding an error.

## What you write

Write one verdict per entry in `output/verdicts.json`, following the order in `entries.json`.

```json
[{"event": 17, "verdict": "stands"},
 {"event": 18, "verdict": "corrected", "text": "...", "list": [{"group": "", "items": ["..."]}]}]
```

Use `stands` if the entry passes all the checks above. Otherwise use `corrected` and return both `text` and `list` in full, even if only one changed. Return `[]` for an empty list.

Use `group` for a short descriptive name and `items` for the group’s array of strings. Group elements a visitor would look for together. If a single group of elements makes up the entire list, you can leave its name empty. Start each item with the Lean name or question ID in backticks, followed by a colon and one clause.

Apply the same limits to original and corrected entries. Allow at most 120 words in `text` and 30 words per list item. The program counts words separated by whitespace.

Return a verdict for every readable record, even if it omits a statement or judgment. If you cannot read the record or another file needed for the comparison, omit that verdict. The program will reject the incomplete check.
