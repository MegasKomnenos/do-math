# Write entries for the research timeline

The timeline helps a visitor trace the investigation and decide which archived records to open. It covers the wider research, including work that played no part in the selected proof.

Each change to the shared library or its records is a **publication**. The timeline lists publications in order, followed by undated accounts of approaches and questions. Those accounts show what the researchers had tried or understood by the time of the archive.

Write one entry for each row of `ledger.json`. Each entry should make sense on its own. Tell readers what happened and attribute judgments to the reviewers or contributors who made them. Leave the mathematical arguments in the archive.

## What you are given

`ledger.json` lists your entries in timeline order. A publication row looks like this.

```json
[{"event": 17, "date": "2026-11-22", "kind": "change", "by": "explore", "title": "...", "description": "...",
  "elements": ["Lib.x"], "review": "...", "contribution": "...", "questions": ["..."],
  "record": "knowledge/changes/<id>/change.json"}]
```

Read the full batch. For each row, open `archive/<record>`. For a publication, read every file in the same folder. Those files can reveal details the ledger leaves out, including parts of a proposal that never entered the library. Your batch may name a declaration without including the mathematical record that explains it.

## Publications

The heading for each publication gives its number (`event`), the `date` when available and the kind of event (`kind`). Use the kind to identify the evidence you need.

| `kind` | What was published |
|---|---|
| `change` | A reviewed change. It may publish records or questions without adding a proof. |
| `review` | Findings from a fresh review of published proofs. |
| `organization` | The organizer can write the account of the whole problem, rearrange the library, make a private lemma public, update descriptions of modules and folders or merge questions. |
| `questions` | Questions the operator added for researchers to investigate. |
| `descriptions` | Descriptions of modules and folders of the library that the operator published. |

Read `title` and `description` as introductions to the evidence. The program supplies titles for reviews and operator actions. A change can retain the title and description of the whole proposal even after part of it was deferred.

### Who contributed the work?

Use `by` to identify the source of the work when known. In an `attempt`, a researcher pursues the problem or an independent part of it. In an `explore` session, a researcher investigates a question and can finish with it open. A `formalizer` works on a Lean proof of an assigned statement. The `operator` is the agent helping the user run the research.

When `by` is `submission`, a peer received work for publication, repair or reconciliation. To find out who submitted it and why, open `provenance.json` and read the fields of the `submission` object together.

- `by: operator` identifies the operator as submitter. The work may have been done by a researcher.
- If `role` is `attempt`, `explore` or `formalizer`, a researcher in that role submitted part of the work while continuing the task.
- `role: review` identifies a request for repairs. If `submission.reconciliation` is present too, the peer also had to resolve a conflict with intervening work.
- `role: reconciliation` means the conflict prompted this submission. In that case `repair: true` means the deferred work was itself a repair.

### What entered the library?

For a `change`, a peer prepared a proposal and a reviewer assessed it. The reviewer may have declined some of the proposed changes. Even a change the reviewer approved may have been deferred. Compare the files in the folder containing `change.json` to see what happened.

* Use `applied.json` to identify additions and replacements. Check `withheld` for material deferred because another publication changed the library. The title, description and review can cover the whole proposal. A peer may try to reconcile the deferred work with the changes that intervened. That proposal needs its own review and publication. Do not assume it succeeded.
* The ledger’s `review` and `contribution` fields give the reviewer’s overall reason and assessment of the contribution. Read `assessment.json` itself for individual proof verdicts, even if those ledger fields are empty. A published proof may lack acceptance or confirmation. A proof accepted for its mathematics can still be absent from the publication.
* For each question or resolution in the published `change.json`, match its `id` to `proposal` in the corresponding list in `assessment.json`. Report a question as admitted only for `verdict: admitted`, and a resolution as accepted only for `resolved: true`. Use the resolution’s `question` field for the question ID. Its `id` identifies the proposal. If the explanation credits a deferred proof, mention the deferral. The recorded resolution alone cannot show that the proof entered the library.

For `descriptions`, check `modules` and `folders` in `descriptions.json` for the descriptions the operator published. Names under `skipped` no longer matched the library. The publication did not update their descriptions.

For an organizer’s publication, read `organization.json` with `applied.json`. The organizer could add proved statements without a separate official review. When retiring a declaration, the organizer could transfer its proof to the original name for that statement. Look under `retired` and mention any transfer that helps explain the event. Updating a reference alone leaves the proof in place. Count only additions as new elements.

### Which proof did a finding affect?

By the time a reviewer’s finding is published, another proof may have replaced the one the reviewer examined. The name can stay the same, and even the Lean source can be identical if only the written argument changed. To tell which requests took effect, compare the version the reviewer examined with the one in place at publication.

Both a reviewed change and a separate review can carry `findings` in `assessment.json`. In a finding, `"status": "confirmed"` means the reviewer confirmed a defect. In `elements`, `"correct": "confirmed"` means the reviewer confirmed the proof.

Confirming a defect alone leaves the proof verdict unchanged. Read `invalidates` as a request to withdraw confirmation and `validates` as a request to confirm or restore it. For each name in those lists, check the argument identified by `proof_versions` in that finding.

* A positive number identifies the publication that installed the proof under that name. Zero identifies the initial proof. Compare the number with the value for the same name in `versions_at_publication` on the ledger row. The program follows the full publication sequence, including any replacement in this event. A match means the request applied. A different number means another proof was in place. A null value means the name had been retired.
* For `"candidate"`, check whether this change’s `applied.json` lists the name in `added` or `replaced`. Only then did the request apply to the proposed proof.

If a request did not apply, describe the reviewer’s judgment about the earlier or uninstalled proof and make clear that it left any other proof’s verdict intact. If the row lacks the version evidence you need, report only what the reviewer said. A missing field does not mean version zero.

For a confirmation that took effect, `accepted` gives the reviewer’s decision on acceptance. If the field is absent, the previous decision stands and may be unknown from this folder.

### Did a question reopen?

In the ledger’s `questions` field, `reopens` marks a request by the reviewer. Check the finding in `assessment.json` and keep the ID the reviewer used. If the question was already open, the request leaves it open. Report a change from resolved to open only if the supplied records establish it.

For questions other than `q0`, the request clears all resolutions then in force, even if the proof verdict stays unchanged. The program records accepted resolutions before applying findings from the same publication. If a finding clears a resolution just accepted, report both actions.

After a merge, the old ID is an alias for the surviving question. A request under either ID clears all the survivor’s resolutions, including those it inherited.

The question about the whole problem, `q0`, is resolved only while the root is formally proved or refuted. A request to reopen `q0` has no effect on its status. It reopens only if the root loses that formal settlement.

## Approaches and question accounts

After the publications come undated snapshots. Their `event` numbers order the entries for this timeline. They do not date the discoveries. Each `description` contains the text of the corresponding file.

An `approach` records what was tried on the statement in `elements`. Even when another proof settles that statement, the research keeps the approach. A `question` row gives the archived account for the question named in `questions`. In either kind of snapshot, attribute the comments in a closing `## Review` section to the reviewer.

When a replacement was declined, the program could preserve it as an approach if the peer proposed no approach entry for that statement. The title of an automatic entry identifies the change. A single statement can have several proposed replacements. Read `## Idea` and `## Where it stops` for the proposals and the reviewer’s reasons. Use a matching `assessment.json` if supplied. An older entry may leave the exact proof unidentified. Never infer its name from the title.

## Write for someone browsing the timeline

Use two to four sentences for the text of each entry, with at most 120 words. The program adds the heading and the path to the archived record. For an approach the heading gives the statement and approach title. For a question it gives the question name. Avoid repeating the heading.

Describe the roles and mathematics in plain language. Visitors have not read the session instructions. Tell them what the researchers were trying to understand or prove and refer to definitions and statements by what they mean. Terms such as “root” and “element” will be unfamiliar. Name a method such as induction if it helps the visitor recognize the proof. Leave proof details, axiom lists and detailed review comments in the record.

Omit machine paths and session, build and change identifiers. Keep question IDs in full even if they start with a session identifier. Mention a connection with earlier work only where the record makes it. Do not refer to other timeline entries, which may be written in another batch.

### Publications

Say what was published, who contributed it and what the reviewer concluded, as far as the record shows. Omit routine preparation by a peer and omit the source role if `by` is empty. For an unfamiliar role, use only what the record establishes.

For submissions, distinguish who submitted the work from who did it. Mention any repair requested by a reviewer. For reconciliation, explain that earlier work had already been reviewed but was deferred because of an intervening change to the same material. Identify what the new publication actually carried.

#### Which questions to name

Name each question the reviewer admitted, the operator placed or the organizer merged. Include questions for which a reviewer accepted a resolution or requested reopening. Give each ID in backticks, say what happened and describe the subject if known. For a merge, show which ID survived.

In the ledger, `proposed` identifies an admitted question, and `resolves` identifies an accepted resolution. Neither tells you the question’s status at the end of the investigation.

#### Which elements to name

Use `elements` to identify the additions and replacements in a change, the additions in an organizer’s publication or the proofs named in `validates` or `invalidates` in a separate review. In a separate review, inclusion in `elements` means only that the reviewer requested an action on that name. Report whether the request took effect as far as the version evidence shows.

Give each exact Lean name between backticks and a short clause describing what the declaration defines or asserts. Use a formula only if words alone would fit a neighboring statement equally well, and then give just enough to distinguish them.

If the publication names a declaration without saying what it means, keep the name. Use the clause to say what happened to it and what the record leaves out. A review can confirm a proof without restating the bound it proves. Never reconstruct the statement from the name.

Mention any deferral briefly. For a reviewed change, count only the additions and replacements listed in `elements` as published. Summarize findings separately where needed to distinguish what the reviewer examined from what entered the library.

#### How to report a review

If the record includes a judgment, summarize it in one sentence and attribute it to the reviewer. Explain what the reviewer concluded about correctness, acceptance and the contribution. Include the number and kind of reservations where recorded. A reviewer can confirm a proof and still withhold acceptance, for example to seek a simpler argument. A statement added without a proof remains unproved by that addition.

For a separate review, summarize the findings in the text. If there’s a list, you can give the effect on each proof alongside its name. Omit the review sentence when the record gives no judgment.

#### Where to put the names

Keep the account of the publication in `text`. For up to three elements, include their names and clauses there. For more than three, give the count and kinds of elements in the summary and put each name and clause in its own item in `list`. You may still refer to a listed element by name in the summary.

Questions don’t count toward the three elements. Include them in the text if they fit comfortably. If the details would make the summary hard to read or take it over 120 words, summarize the actions in `text` and give the details in a separate group of questions in `list`. You can use this group even when the publication contains no Lean declarations. Give each question its own item, keeping both IDs together for a merge.

### Approaches and questions

For an approach, identify the idea. Explain what the researchers tried, what they established and where they stopped. A calculation can finish without resolving the problem. Stopping alone does not refute the approach. Report acceptance only if the record establishes it.

For a question, explain what the researchers wanted to know, how far the record answers the question and what remains unclear or unfinished. Summarize the subject of a long account without reproducing its argument.

## What you write

Write `output/entries.json` with one entry per ledger row in the same order.

```json
[{"event": 17, "date": "2026-11-22", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

- `event`, `date` and `record` are copied from the ledger row exactly.
- `text` is the entry, two to four sentences.
- For a publication, `list` is an array of the groups described above. Use `list: []` if neither the elements nor the questions need a list. Always use `list: []` for undated snapshots.

Each group has the form `{"group": "...", "items": ["..."]}`. Group elements a visitor would look for together. Give each group a short descriptive name. If a single group of elements makes up the entire list, you can leave its name empty. Start each item with the Lean name or question ID in backticks, followed by a colon and one clause.

If you cannot read a required record, omit that entry. The program rejects an incomplete batch. If the record is readable but sparse, write the entry within the evidence it supplies.

Keep each list item within 30 words. The program counts words separated by whitespace for both `text` and list items.

Read each entry beside its record once more. Verify each claim, including who made each judgment. Then read the entry on its own. Can a visitor tell what changed or how far the work got, what remains open and why they might want to open the record?
