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

Use the publication guide above with each row of `ledger.json`. Check the verdict on every proof in `assessment.json` even if the ledger’s `review` and `contribution` fields give no overall reason or assessment of the contribution. For numbered proofs, look for `versions_at_publication` on the ledger row. In `questions`, `reopens` records the reviewer’s request.

For `descriptions`, look in `descriptions.json` under `modules` and `folders` for the descriptions the operator published. The names under `skipped` no longer matched the library. The publication supplied no new descriptions for those names.

## Approaches and question accounts

In the undated sections, `event` numbers order the entries on the timeline. They don’t date the discoveries. Read the full account at `archive/<record>` for each entry.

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
