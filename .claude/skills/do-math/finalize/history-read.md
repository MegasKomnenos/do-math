# Check the timeline against the archive

Check that readers can follow the investigation from the timeline and decide which archived records to open. Compare each assigned entry with those records. Correct omissions, errors and unsupported claims. Even a factually accurate entry needs editing if it retells the proof and obscures what happened.

Preserve the judgments researchers made at the time and make clear who made them, even when you disagree. Leave out your own assessment of the mathematics. Mention a connection with another event only if the record establishes it.

## Find the evidence for each entry

Read `entries.json` in full. The timeline presents changes to the shared library and its records in publication order, followed by undated accounts of approaches and questions. You receive only your batch and the corresponding archive files. Here’s an example of a publication entry.

```json
[{"event": 17, "date": "2026-11-22", "by": "explore", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

The writer supplied `text` and `list`. The program supplies the event number, the date if known, the origin of the work (`by`) and the archive path (`record`). When a reviewer refers to a proof by version number, the program can also supply the version in place when the finding was published (`versions_at_publication`).

You don’t have the writer’s ledger. Check the entry against the archive yourself.

For each entry, open `archive/<record>`. A path under `knowledge/` identifies a publication. Read every file in that folder. The folder can contain both a proposal and the decision about it. Use the filename in `record` to tell which event the entry covers.

* For `change.json`, check which parts of the reviewed proposal entered the library.
* An entry pointing to `assessment.json` covers a separate review of published proofs.
* In `organization.json`, look for the organizer’s decisions, including any mergers of questions.
* In `questions.json`, check which questions the operator added. In `descriptions.json`, look under `modules` and `folders` for the descriptions the operator published. Names under `skipped` no longer matched the library. Correct any claim that this publication updated their descriptions.

For an approach under `canon/approaches/` or a question account under `canon/questions/`, read the named file. Its position in the timeline tells you nothing about when someone made a discovery. Attribute comments in a closing `## Review` section to the reviewer. The archive can preserve an unfinished approach even after a different proof succeeds.

If a reviewer declined a replacement proof and the peer proposed no approach entry for that statement, the program could create one automatically. Its title identifies the change. Several replacements can concern the same statement. Read `## Idea` and `## Where it stops` for the proposals and the reviewer’s reasons. Consult a matching `assessment.json` if you have one. If the record leaves the proof unidentified, don’t infer its name from the title.

In the archived files, `<account>` may stand for the account name or the name of the home folder in a path. Use the supplied record paths exactly. Do not compile anything.

## Check attribution and publication

Use `by` to check where the work came from, when known. Distinguish the researcher’s aim from what they achieved.

* In an `attempt`, a researcher worked toward a proof or refutation of the original proposition, possibly by tackling one part of the problem.
* In an `explore` session, a researcher investigated the mathematics behind a question. The exploration could yield an insight and leave the question open.
* A `formalizer` worked on a Lean proof of an assigned statement.

A peer developed the work for publication and a reviewer assessed it. The organizer maintained the library and the account of the whole problem. The operator is the agent helping the user run the research.

When `by` is `submission`, check who submitted the work and who did it. The two can differ. Read the fields of the `submission` object together in `provenance.json`.

- With `by: operator`, the operator submitted the work. A researcher may have done it.
- If `role` is `attempt`, `explore` or `formalizer`, a researcher in that role submitted part of the work while continuing the investigation.
- With `role: review`, a reviewer requested repairs. If you see `submission.reconciliation` too, the peer also had to resolve a conflict with intervening work.
- With `role: reconciliation`, the conflict itself prompted the submission. In this case, `repair: true` means the deferred work was itself a repair.

For a reviewed change, start with the additions and replacements in `applied.json`. Check `withheld` in `applied.json` before relying on the title, description or assessment. These texts can cover material the program deferred because of another publication. A peer can reconcile the deferred work with intervening changes and submit it for review again. Only a later publication can show whether that work eventually entered the library.

In `assessment.json`, match the entries in `elements` by name. Check `correct` and `accepted` separately. The reviewer can confirm a proof without accepting it. The program can publish a proof the reviewer held for improvement or defer one the reviewer accepted.

In the published `change.json`, find each question or resolution and match its `id` to `proposal` in the corresponding list in `assessment.json`. For a resolution, `id` identifies the proposal and `question` identifies the question it answers.

Look for `verdict: admitted` for a question or `resolved: true` for an accepted resolution. Count a resolution only if the reviewer accepted it and the publication included it. An accepted resolution can cite a proof that was deferred. Preserve both facts if that happened. If the files give only the question ID and the action taken, report just those facts.

For an organizer’s publication, compare `organization.json` with `applied.json`. An organizer could add a proof without a separate official review. When retiring a declaration, the organizer could transfer its proof to the statement’s original name. Check `retired` against the entry’s account of any transfer relevant to the event.

## Check each finding against the proof in place at publication

A declaration can keep its name through several changes of proof. Even the Lean source can stay the same if only the written argument changes. Before reporting a change of verdict, identify the version the reviewer examined and the one in place when the program published the finding.

Check `findings` in `assessment.json` for both reviewed changes and separate reviews. In a finding, `"status": "confirmed"` means the reviewer confirmed a defect. In `elements`, `"correct": "confirmed"` means the reviewer confirmed the proof.

Confirming a defect alone leaves the verdict on the proof unchanged. The reviewer requests withdrawal of confirmation in `invalidates`, and confirmation or restoration in `validates`. For each name in either list, check which version the reviewer identified in the finding’s `proof_versions`.

* **Numbered versions.** Compare the number with the value for the same name in `versions_at_publication` on the row in `entries.json`. The program traces which publication installed the proof under that name, including any replacement in this event. Zero denotes the initial version. A match means the request applied. A different number means another proof was in place. A null value means the name had been retired.
* For `"candidate"`, the request took effect only if this change installed the proposed proof. Look for the name in `added` or `replaced` in this change’s `applied.json`.

Preserve the reviewer’s judgment even if the request didn’t apply. Correct any suggestion that a finding about an earlier proof or an unpublished proposal changed the verdict on another argument. If the version evidence is missing, report only the judgment the files support. A missing field doesn’t mean version zero.

If a confirmation took effect, look for `accepted` in the finding. With `true`, the reviewer also accepted the proof. With `false`, the reviewer confirmed its correctness but withheld acceptance. If the finding omits `accepted`, the previous acceptance decision stands. The files in this folder may leave that decision unknown.

## Check requests to reopen questions

Check the `reopens` list in each finding in `assessment.json`, even if the verdict on the proof stayed the same. Keep the reviewer’s request and the ID used in the finding. The question may already have been open. Report that a question reopened only when the files show that its status changed from resolved to open.

For questions other than `q0`, the request clears all resolutions then in force. This includes a resolution accepted and recorded earlier in the same publication. If that happened, make sure the entry reports both actions.

After a merge, the old ID leads to the surviving question. A request under either ID clears all the surviving question’s resolutions, including any it inherited.

The question about the whole problem, `q0`, stays resolved for as long as a formal proof settles the root or its negation. A request to reopen `q0` has no effect on its status. Report a reopening only if the files show that the root lost its formal settlement.

## Check what the entry tells a visitor

Check whether a reader can tell in two to four sentences what happened. Give enough of the mathematics to identify the work. For example, the entry might report that researchers proved a formula by induction. Leave the inductive calculation in the archive. Describe the objects and claims in terms a visitor can understand without knowing the research roles.

### Publications

Check who contributed the work, what entered the library and what the reviewer concluded. Use only what the evidence supports.

- **Attribution.** Distinguish the submitter from the researcher. Mention any repairs the reviewer requested. For a reconciliation, check that readers can tell why earlier work needed a new review. An intervening change to the same material delayed publication after the first review. Identify what the new publication actually included. Omit routine preparation by a peer.
- **Names.** For a reviewed change, include the additions and replacements the program actually published. Mention any deferral without listing deferred elements as published. For an organizer’s work, count only additions. A proof edited solely to update a reference after a removal doesn’t count. For a separate review, include each distinct name in `validates` or `invalidates`, even if the request had no effect.
- **Descriptions.** Give the exact Lean name in backticks and a short clause describing what the declaration defines or asserts. Use a formula only if words alone would also fit a neighboring statement. If the files don’t say what a declaration means, keep its name and use the clause to report the action and the limit of the evidence. A reviewer might confirm a proof without restating the bound it proves. The name alone can’t tell you what the bound was.
- **Review.** If the record gives a judgment, attribute it to the reviewer in one sentence. Include the conclusions about correctness, acceptance and the contribution, along with the number and kind of reservations recorded. For a separate review, summarize the findings and describe their documented effects in the text or list. Leave detailed reasons in the archive. Omit the review sentence when there’s no judgment.
- **Questions.** Check each question a reviewer admitted, the operator added or the organizer merged. Include any question for which a reviewer accepted a resolution or requested reopening. Look for the ID in backticks, the action and the subject if known. For a merge, check both IDs and which one survived.

### Where to put the names

For up to three elements, keep the names and clauses in `text`. For more than three, give the count and kinds of elements in the summary. Put each name and clause in its own item in `list`. The summary may still refer to a listed element by name.

Count questions separately. Include them in the text if they fit comfortably. If the details would make the summary hard to read or take it over 120 words, summarize the actions in `text` and put the details in a separate group of questions in `list`. This applies even when the publication contains no Lean declarations. Check that each question has its own item, with both IDs together for a merge.

### Approaches and questions

For an approach, check that the entry identifies the idea and describes what researchers tried, what they established and where they stopped. Finishing a calculation may leave the problem open. Stopping work on a method doesn’t show that it can’t work. Report acceptance only if the record establishes it.

For a question, check that the entry explains what the researchers wanted to know, what answer or insight they reached and what remains unclear or unfinished. Sum up the subject of a long account without retelling the argument. Leave `list` empty for both kinds of entry.

## Read the entry on its own

The program supplies the heading and the path to the record. A publication heading gives the sequence number, date when available and kind of event. An approach heading gives the statement name and approach title. A question heading gives the question name. Avoid repeating the heading. Preserve the full question ID wherever required, even if it starts with a session identifier.

Check each sentence and list item against the evidence. Then read the whole entry. Could a visitor mistake a delay in publication for a negative verdict or an abandoned approach for a refuted one? Preserve the distinctions that help a reader decide which record to open and why.

Remove local machine paths and identifiers for sessions, changes and builds. Keep question IDs intact. Omit references to other timeline entries and commentary about this package.

Keep the writer’s wording wherever it serves. If little of the entry survives your checks, reconstruct it from the record. Check your replacement as carefully as you checked the original. Finish the entire batch even after you find an error.

## What you write

Write one verdict per entry in `output/verdicts.json`. Follow the order in `entries.json`.

```json
[{"event": 17, "verdict": "stands"},
 {"event": 18, "verdict": "corrected", "text": "...", "list": [{"group": "", "items": ["..."]}]}]
```

Use `stands` if the entry passes all the checks above. Otherwise, use `corrected` and return both `text` and `list` in full, even if you changed only one of them. Return `[]` for an empty list.

In each group, put a short descriptive name in `group` and an array of strings in `items`. Keep elements a reader would look for together in the same group. If the entire list consists of one group of elements, you can leave the name empty. Begin each item with the Lean name or question ID in backticks, followed by a colon and one clause.

Apply the same limits to original and corrected entries. Allow at most 120 words in `text` and 30 words per list item. The program counts words separated by whitespace.

Give a verdict even if the record omits a statement or judgment. If you can’t read the record or another file you need for the comparison, omit that verdict. The program rejects an incomplete check.
