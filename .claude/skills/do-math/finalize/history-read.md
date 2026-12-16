# Check the timeline against the archive

Check that readers can follow the investigation from the timeline and decide which archived records to open. Compare each assigned entry with those records. Correct omissions, errors and unsupported claims. Even a factually accurate entry needs editing if it retells the proof and obscures what happened.

Preserve the judgments researchers made at the time and make clear who made them, even when you disagree. Leave out your own assessment of the mathematics. Mention a connection with another event only if the record establishes it.

## Find the evidence for each entry

Read `entries.json` in full. The timeline presents changes to the shared library and its records in publication order, followed by undated accounts of approaches and questions. You receive only your batch and the corresponding archive files. Here’s an example of a publication entry.

```json
[{"event": 17, "date": "2026-11-22", "by": "explore", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

The writer supplied `text` and `list`. The program supplies the event number, date if known, origin of the work (`by`) and archive path (`record`). For a finding about a numbered proof version, the program can also supply the version in place at publication (`versions_at_publication`).

Check each entry against `archive/<record>`. You don’t have the writer’s ledger. For a publication, the path starts with `knowledge/`. Read every file in that folder. It can contain both a proposal and the decision about it, so use the filename in `record` to tell which event the entry covers.

* For `change.json`, check which parts of the reviewed proposal entered the library.
* An entry pointing to `assessment.json` covers a separate review of published proofs.
* In `organization.json`, look for the organizer’s decisions, including any mergers of questions.
* In `questions.json`, check which questions the operator added. In `descriptions.json`, look under `modules` and `folders` for the descriptions the operator published. Names under `skipped` no longer matched the library. Correct any claim that this publication updated their descriptions.

For an approach under `canon/approaches/` or a question account under `canon/questions/`, read the named file. Its position in the timeline tells you nothing about when someone made a discovery. Attribute comments in a closing `## Review` section to the reviewer. The archive can preserve an unfinished approach even after a different proof succeeds.

If a reviewer declined a replacement proof and the peer proposed no approach entry for that statement, the program could create one automatically. Its title identifies the change. Several replacements can concern the same statement. Read `## Idea` and `## Where it stops` for the proposals and the reviewer’s reasons. Consult a matching `assessment.json` if you have one. If the record leaves the proof unidentified, don’t infer its name from the title.

In the archived files, `<account>` may stand for the account name or the name of the home folder in a path. Use the supplied record paths exactly. Do not compile anything.

## Check the account of each publication

Apply the publication guide above to each row in `entries.json` and the accompanying archive files. Correct any mismatch in attribution, publication or review. In particular, check each verdict change against the proof in place at publication and distinguish a request to reopen a question from an actual change of status.

## Check what the entry tells a visitor

Each entry should explain what happened in two to four sentences. Can a visitor follow it without knowing the research roles? Give enough of the mathematics to identify the work. For example, the entry might report that researchers proved a formula by induction. Leave the inductive calculation in the archive.

### Publications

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

The program supplies the heading and the path to the record. A publication heading gives the sequence number, date when available and kind of event. An approach heading gives the statement name and approach title. A question heading gives the question name. Avoid repeating the heading.

Check each sentence and list item against the evidence, then read the entry as a whole. Could a visitor mistake a delay in publication for a negative verdict or an abandoned approach for a refuted one? Correct any such impression.

Remove local machine paths and identifiers for sessions, changes and builds. Keep each required question ID in full, even if it starts with a session identifier. Omit references to other timeline entries and commentary about this package.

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
