# Write entries for the research timeline

Write a timeline that helps visitors follow the investigation and decide which records to open in the archive. Include work the final proof never used.

Each change to the shared library or its records is a **publication**. The timeline lists publications in order, followed by two undated sections on the approaches researchers tried and what they learned about each question.

Write one entry for each row of `ledger.json`. In each entry, explain what happened, who contributed the work and how reviewers judged it, as far as the record shows. Leave the arguments themselves in the archive.

## What you are given

The rows in `ledger.json` follow the order of the timeline. A publication row looks like this.

```json
[{"event": 17, "date": "2026-11-22", "kind": "change", "by": "explore", "title": "...", "description": "...",
  "elements": ["Lib.x"], "review": "...", "contribution": "...", "questions": ["..."],
  "record": "knowledge/changes/<id>/change.json"}]
```

Read the entire batch. For each row, open `archive/<record>`. For a publication, read every file in the same folder. The ledger can omit details that change how you’d describe an event, such as the deferral of a proof the reviewer accepted. Your batch may name a declaration without including the mathematical record that explains it.

## Publications

A publication’s heading gives its number (`event`), its `date` when available and the kind of event (`kind`). Use the kind to identify the evidence you need.

| `kind` | What was published |
|---|---|
| `change` | Work a peer proposed and a reviewer assessed. A change can publish records or questions without adding a proof. |
| `review` | Findings from a separate review of published proofs. |
| `organization` | An organizer’s account of the whole problem or work on the library, such as rearranging modules, making a private lemma public, revising descriptions or merging questions. |
| `questions` | Questions the operator added for researchers to investigate. |
| `descriptions` | Module and folder descriptions the operator published. |

Start with `title` and `description`. The program supplies titles for reviews and operator actions. A change can keep the title and description of the entire proposal even when the program published only part of it.

### Who contributed the work?

Use `by` to identify where the work came from. The `operator` is the agent helping the user run the research. For a researcher, the field can tell you the aim of the investigation.

* In an `attempt`, a researcher worked toward a proof or refutation of the original proposition, possibly by tackling one part of the problem.
* In an `explore` session, a researcher investigated the mathematics behind a question. The exploration could yield an insight and leave the question open.
* A `formalizer` worked on a Lean proof of an assigned statement.

When `by` is `submission`, a peer received material for publication, repair or reconciliation. To identify the submitter and the reason for the submission, open `provenance.json`. Read the fields of the `submission` object together.

- With `by: operator`, the operator submitted the work. A researcher may have done it.
- If `role` is `attempt`, `explore` or `formalizer`, a researcher in that role submitted part of the work while continuing the investigation.
- With `role: review`, a reviewer requested repairs. If you see `submission.reconciliation` too, the peer also had to resolve a conflict with intervening work.
- With `role: reconciliation`, the conflict itself prompted the submission. In this case, `repair: true` means the deferred work was itself a repair.

### What entered the library?

For a `change`, compare the files in the folder containing `change.json`. The reviewer can decline a proposed replacement. The program can also defer work the reviewer approved if another publication changed the same material.

* **Publication.** Start with `applied.json` to identify additions and replacements. Check `withheld` for deferred material. A peer can reconcile that work with the intervening changes, but the new proposal needs its own review and publication. Report only the outcome you can verify.
* **Review.** The ledger’s `review` and `contribution` fields give the reviewer’s overall reason and assessment of the contribution. Read `assessment.json` for the verdict on each proof, even if both ledger fields are empty. A published proof may lack acceptance or even confirmation. A proof the reviewer accepted may be missing from the publication.
* **Questions.** In the published `change.json`, find each question or resolution and match its `id` to `proposal` in the corresponding list in `assessment.json`. A reviewer admits a question with `verdict: admitted` and accepts a resolution with `resolved: true`. On a resolution, `question` identifies the question and `id` identifies the proposal. If an accepted resolution credits a proof that the program deferred, report both facts.

For `descriptions`, look in `descriptions.json` under `modules` and `folders` for the descriptions the operator published. The names under `skipped` no longer matched the library. The publication supplied no new descriptions for those names.

For an organizer’s publication, read `organization.json` alongside `applied.json`. An organizer could add a proved theorem without a separate official review. When retiring a declaration, the organizer could also transfer its proof to the statement’s original name. Check `retired` and mention any transfer that helps explain the event. An edit that only updates a reference leaves the proof in place. Count only additions as new elements.

### Which proof did a finding affect?

Someone may have replaced a proof after the reviewer examined it but before the finding was published. A new written argument can leave both the declaration’s name and its Lean source unchanged. To report a change of verdict, match the proof the reviewer examined to the one in place at publication.

Check `findings` in `assessment.json` for both reviewed changes and separate reviews. In a finding, `"status": "confirmed"` means the reviewer confirmed a defect. In `elements`, `"correct": "confirmed"` means the reviewer confirmed the proof.

Confirming a defect alone leaves the proof’s verdict unchanged. For each request to withdraw confirmation (`invalidates`) or to confirm or restore it (`validates`), look up the name in the finding’s `proof_versions`.

* **A number** identifies the publication that installed the proof under that name. Zero denotes the initial version. Compare the number with the value for the same name in `versions_at_publication` on the ledger row. The program follows the full publication sequence, including any replacement in this event. A match means the request applied. A different number means another proof was in place. A null value means the name had been retired.
* **`"candidate"`** identifies the proposed proof. The request took effect only if this change installed that proof. Look for the name in `added` or `replaced` in this change’s `applied.json`.

If the request didn’t apply, describe the reviewer’s judgment about the earlier proof or the proposal that never entered the library. Make clear that the verdict on the other proof stood. If the row lacks the version evidence you need, report only what the reviewer said. A missing field doesn’t mean version zero.

If a confirmation took effect, check `accepted` for the reviewer’s decision on acceptance. If the finding omits this field, the earlier decision stands. The files you have may leave that decision unknown.

### Did a question reopen?

In the ledger’s `questions` field, `reopens` records a reviewer’s request. Read the finding in `assessment.json` and keep the ID the reviewer used. The question may already have been open. Report a change from resolved to open only when the supplied records show that it happened.

For questions other than `q0`, the request clears all resolutions then in force, even if the verdict on a proof stays the same. The program records any accepted resolutions before applying the findings from the same publication. If a finding clears a resolution just accepted, report both actions.

After a merge, the old ID leads to the surviving question. A request under either ID clears all the surviving question’s resolutions, including any it inherited.

The question about the whole problem, `q0`, stays resolved for as long as a formal proof settles the root or its negation. It reopens only if the root loses that formal settlement. A request to reopen `q0` has no effect on its status.

## Approaches and question accounts

In the undated sections, `event` numbers order the entries on the timeline. They don’t date the discoveries. Each `description` gives the full text of the archived file.

An `approach` row describes a method someone tried on the statement in `elements`. The archive keeps the entry even if a different proof settles that statement. A `question` row gives the archived account of the question named in `questions`. For either kind of entry, attribute any comments in a closing `## Review` section to the reviewer.

If a reviewer declined a replacement proof and the peer proposed no approach entry for that statement, the program could create an entry automatically. Its title identifies the change. Several proposed replacements may concern the same statement. Read `## Idea` and `## Where it stops` for the proposals and the reviewer’s reasons. Consult a matching `assessment.json` if you have one. If an older entry leaves the exact proof unidentified, don’t infer its name from the title.

## Write for someone browsing the timeline

Write two to four sentences per entry, with at most 120 words. The program adds a heading and the path to the archived record. For an approach, the heading gives the statement and approach title. For a question, it gives the question name. Avoid repeating the heading.

Visitors may know the mathematics without knowing how the research was organized. Describe the roles and the problem in plain language. Explain what the researchers were trying to prove or understand, using mathematical descriptions in place of terms such as “root” and “element”.

Name a method when it helps readers recognize an argument. For a proof by induction, for instance, mention the induction and leave the calculations, axiom list and detailed review comments in the record.

Omit local machine paths and identifiers for sessions, builds and changes. Keep question IDs in full even if they start with a session identifier. Mention a connection with earlier work only if the record makes it. Other writers may be working on earlier or later entries, so make each entry stand on its own. Leave out references to other entries and to the packaging process.

### Publications

Say what the publication added or changed, who contributed the work and what the reviewer concluded, as far as the record shows. Omit routine preparation by a peer. If `by` is empty, omit the source role. If you encounter an unfamiliar role, describe only what the record establishes.

For a submission, identify who did the work and who submitted it. Mention any repairs a reviewer requested. For a reconciliation, explain that an intervening change to the same material delayed publication after the first review. Identify what the new publication actually included.

#### Which questions to name

Name each question a reviewer admitted, the operator added or the organizer merged. Include any question for which a reviewer accepted a resolution or requested reopening. Put each ID in backticks, say what happened and describe the subject if known. For a merge, give both IDs and show which one survived.

In the ledger, `proposed` identifies an admitted question and `resolves` an accepted resolution. You can’t infer the question’s status at the end of the investigation from either label.

#### Which elements to name

Use `elements` to identify which names to include. For a reviewed change, this field lists the additions and replacements the program published. For an organizer’s publication, it lists just the additions.

For a separate review, `elements` lists the names in `validates` or `invalidates`. The reviewer requested an action on each proof. Say whether the request took effect wherever the version evidence lets you tell.

Give each exact Lean name in backticks, followed by a short clause identifying what the declaration defines or asserts. For example, “the triangular numbers” may identify a definition, while “two sequences with the same initial value and increments agree” identifies a theorem. If words alone would also fit a neighboring statement, use just enough of a formula to distinguish the two.

If the publication names a declaration without explaining what it means, keep the name. Use the clause to report the action and the limit of the evidence. A review may confirm a proof without restating the bound it proves. The name alone can’t tell you what that bound was.

Mention any deferral briefly. In a reviewed change, count only the additions and replacements listed in `elements` as published. Summarize findings separately when readers need to distinguish what the reviewer examined from what entered the library.

#### How to report a review

If the record gives a judgment, summarize it in one sentence and attribute it to the reviewer. Include the reviewer’s conclusions about correctness, acceptance and the contribution, along with the number and kind of reservations recorded. A reviewer can confirm that a proof is correct and still withhold acceptance to seek a simpler argument. If the publication introduced a conjecture, make clear that the claim still needed a proof.

For a separate review, summarize the findings in the text. If you use a list, you can give the effect on each proof beside its name. Omit the review sentence when the record gives no judgment.

#### Where to put the names

Keep the account of the publication in `text`. For up to three elements, include the names and clauses there. For more than three, give the count and kinds of elements in the summary. Put each name and clause in its own item in `list` so readers can find individual results quickly. You can still refer to a listed element by name in the summary.

Count questions separately. Include them in the text if they fit comfortably. If the details would make the summary hard to read or take it over 120 words, summarize the actions in `text` and put the details in a separate group of questions in `list`. You can use this group even if the publication contains no Lean declarations. Give each question its own item, keeping both IDs together for a merge.

### Approaches and questions

For an approach, identify the idea and explain what the researchers tried. Say what they established and where they stopped. Finishing a calculation may leave the problem open, and stopping work on a method doesn’t show that it can’t work. Report acceptance only if the record establishes it.

For a question, explain what the researchers wanted to know, what answer or insight they reached and what remains unclear or unfinished. Sum up the subject of a long account without retelling the argument.

## What you write

Write one entry per ledger row in `output/entries.json`. Keep the order of the rows.

```json
[{"event": 17, "date": "2026-11-22", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

- Copy `event`, `date` and `record` exactly from the ledger row.
- Put the two to four sentences of the entry in `text`.
- For a publication, use `list` for the groups of elements or questions described above. Use `list: []` if neither needs a list. For undated accounts, always use `list: []`.

Each group has the form `{"group": "...", "items": ["..."]}`. Put elements a reader would look for together in the same group. Give each group a short descriptive name. If the entire list consists of one group of elements, you can leave the name empty. Begin each item with the Lean name or question ID in backticks, followed by a colon and one clause.

If you can’t read a required record, omit that entry. The program rejects an incomplete batch. If you can read the record but it gives few details, write the entry using only what you can verify.

Keep each list item within 30 words. The program counts words separated by whitespace in both `text` and list items.

Read each entry alongside its record. Verify each claim, including who made each judgment. Leave out your own assessment of which steps mattered most. Then read the entry on its own. Can visitors tell what changed, what remains open and why they might want to read the record?
