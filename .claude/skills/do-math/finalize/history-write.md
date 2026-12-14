# Write entries for the research timeline

Help a newcomer follow the course of the research and decide which archived record to open. The user asked for “a somewhat more digestible version, than just reading them directly, of the research records timeline”.

Write one entry for each row in your batch. Each entry should make sense on its own. Describe what happened, whose work it was and what any reviewer concluded. Include work outside the selected proof. Leave the mathematical argument in the record.

A proposal may describe more than was published. A reviewer may have confirmed the reasoning but withheld acceptance. An observation can be useful even if the approach stopped. Give readers those distinctions without adding your own evaluation or connecting events the record does not connect.

## What you are given

- `ledger.json` contains your batch in timeline order. Here is a sample publication.

```json
[{"event": 17, "date": "2026-11-22", "kind": "change", "by": "explore", "title": "...", "description": "...",
  "elements": ["Lib.x"], "review": "...", "contribution": "...", "questions": ["..."],
  "record": "knowledge/changes/<id>/change.json"}]
```

A program extracted each line from the record that `record` names, and for a publication also from the files beside it. A field that does not apply to a line is empty. The lines are of two sorts.

A line of the first sort is a publication, which is something that entered the research's library or its records at one time. It has a number in the order of the research, `event`, and a date. Its `kind` says what was published.

| `kind` | What was published |
|---|---|
| `change` | A reviewed change. It may publish records or questions without adding a proof. |
| `review` | The result of a reviewing session that examined once more proofs that had already been published. |
| `organization` | The organizer can write the account of the whole problem, rearrange the library, make a private lemma public, update descriptions of modules and folders or start a separate investigation of one open statement (a subinstance). |
| `questions` | Questions that the operator put to the research. |
| `descriptions` | Descriptions of modules and folders of the library that the operator published. |

The other fields of a publication's line say the following.

- `title` and `description` are the publication's own words about itself. The program supplied the `title` of a line that is neither a `change` nor an `organization`.
- For a `change`, `elements` lists additions and replacements. For an `organization` it lists only additions. For a `review` it lists the declarations whose proofs the findings validate or invalidate.
- `questions` identifies questions the publication proposed, placed, resolved, reopened or merged. For a subinstance it pairs the goal with the question ID derived from the goal’s name.
- `by` says where the published work came from, in the research's own word. As a rule it is the kind of session whose work the publication carries. It is empty where the record does not say.

| `by` | Whose work that is |
|---|---|
| `attempt` | A researcher pursuing a solution to the problem or an independent part of it. |
| `explore` | A researcher exploring a topic prompted by a question, which can remain open. |
| `formalizer` | A researcher working on a Lean proof of an assigned statement. |
| `organizer` | A session that studies what was published, writes the account of the problem as a whole, joins what is the same, makes private lemmas that are useful elsewhere into elements of their own, rearranges the library and keeps the descriptions of its modules and folders current. |
| `operator` | The person or agent who runs the research. |
| `review` | A reviewing session that examined published proofs once more. |
| `submission` | Work handed to a peer for publication. Check the circumstances in `provenance.json`. |

When `by` is `submission`, read the `submission` object in `provenance.json`. Its own `by` field identifies an operator submission when the value is `operator`. Otherwise `role` can identify a researcher who submitted part of a continuing task. With `role: review`, a reviewer requested repairs. A `reconciliation` field alongside that request means the peer also had to resolve a conflict with intervening work. With `role: reconciliation`, the conflict alone prompted the submission. In that case `repair: true` means the deferred work was itself a repair.

For a `change`, a peer developed the work for publication and a reviewer judged the candidate. Read the files together under `archive/` in the folder containing `change.json`.

* Use `applied.json` to identify additions and replacements. Check `withheld` for material deferred because another publication changed the library. The title, description and review can cover the whole proposal. A later reconciliation requires its own review and publication. Do not assume it succeeded.
* The ledger's `review` and `contribution` fields for a change come from the overall reason and assessment of the contribution. Read `assessment.json` itself for individual proof verdicts, even if those ledger fields are empty. A published proof may lack acceptance or confirmation. A proof accepted for its mathematics can still be absent from the publication.
* Match proposals and resolutions in the published `change.json` to their verdicts. Report a question as added only if admitted, and a resolution as effective only if present in that change and accepted. For reopenings, look under `findings` in `assessment.json` for the `reopens` lists. A `review` event can also reopen a question.

The lines of the second sort follow the publications and have an empty `date` and an `event` number assigned after the publications. A line of the kind `approach` is what the research kept about one way that was tried on one statement. `elements` names the statement, `title` is the title the research gave the approach, and `description` is the research's text about it. An approach keeps its place after its statement is settled, that is, after the statement has an accepted proof that rests on no statement still open. The approaches of a settled statement can therefore include ones that stopped. A line of the kind `question` is what the research understood of one question. `questions` names the question, and `description` is the research's text on it.

Attribute a closing `## Review` to the reviewer. If a reviewer declined a replacement proof and the peer’s proposed change included no approach entry for that statement, the program could create one. Its title identifies the declined proof and `## Where it stops` gives the reviewer’s reason for keeping the original.

- `archive/` contains the materials for your batch. For each ledger path in `record`, open `archive/<that path>`. For a publication, read the whole folder containing the file, including any assessment and details of what was held back. The folder can name a declaration without including its mathematical record.

Read the ledger in full. For each publication, read its record in `archive/` before you write, because the ledger line is an extract and the entry answers to the record. The line of an approach or of a question carries its record whole, under `description`, and its file in `archive/` adds nothing.

In the archive, the account name of the machine's user was replaced by `<account>` inside paths of that user's home folder. Leave such places alone, and put no path of a machine into an entry.

## How an entry stands in the timeline

The program lays the entries out in one file, in three parts: the publications, what was tried on each statement, and what was understood of each question. You supply the text of each entry and, for a publication with many elements, the list under it. Over each entry the program puts a heading, which gives the number, the date and the kind of a publication, the statement and the title of an approach, or the name of a question, and under the entry a line with the path of its record. An entry repeats nothing that these give.

A reader who has looked up one heading reads the entry under it by itself. Each entry therefore says what happened in terms that need no other entry.

## What an entry says

Write two to four sentences about what happened. Leave the argument, its motivation, the proof steps, the axioms and detailed review comments in the archive. If the record describes an induction and gives the identity used in the induction step, for example, you can say that the publication added a proof by induction.

### The entry of a publication

Describe what was published and give the origin and review judgment as far as the files establish them. If the publication proposed, placed, resolved, reopened or merged a question, give its name from the ledger in backticks. Say what the question asks if the files tell you. Otherwise keep the name and action without guessing the subject.

For a subinstance, give the goal from `organization.json` and the question ID from the ledger in backticks. If the ID was unused, the program created a question about the goal. If it was taken, the existing question kept its wording and grounds, even if it concerned something else. The assignment alone tells you neither which happened nor what the question asks. The organizer’s `reason` explains the choice of goal.

**Whose work it was.** Describe the role in plain words. For a submission, distinguish who handed in the work from who did it, as far as the files allow. The operator can submit work left by researchers. For repairs, say that a reviewer requested them. For reconciliation, explain that the work had already been reviewed, was deferred because of an intervening change to the same material and was then reconciled with the library. Mention any repair involved. Omit routine preparation by the peer. If `by` is empty, omit the attribution. For an unfamiliar role, use only what the record itself tells you.

**Which elements to name.** Give the exact Lean name of every item in `elements` between backticks. Add a short clause describing the definition or claim in ordinary words, such as “the triangular numbers” or “that two sequences with the same first value and the same increments are equal”. Use a formula only if words alone would fit a neighboring statement equally well, and then give just enough to distinguish them.

If the publication names a declaration without saying what it means, keep the name. Use the clause to say what happened to it and what the record leaves out. For example, a list item could read “`Lib.bound`: the review confirms the proof without restating the claim”. Never reconstruct a statement from a name.

**Work held back.** Where a publication held part of the work back, the entry says so in a few words, as its record does, and names only the elements that the publication carried. What the publication's description says of the held-back part is not reported as published.

**Review.** If the record includes a judgment, summarize it in one sentence and attribute it to the reviewer. Report the answers the reviewer gave about correctness, acceptance and the contribution. Include the number and kind of reservations where recorded. A reviewer can confirm a proof and still withhold acceptance, for example to seek a simpler argument. A statement added without a proof remains unproved by that addition.

For a review of published proofs, report the findings themselves. `validates` confirms a proof and `invalidates` withdraws confirmation. If a finding validates a proof without giving `accepted`, it leaves the previous acceptance decision unchanged. The folder may not tell you what that decision was. Say so if it matters. Omit the review sentence when the record gives no judgment.

**Where to put the names.** With up to three elements, include the names and clauses in the text and leave `list` empty. With more than three, give each its own item in `list`. Summarize the publication in the text, including how many elements it covered and what kinds the record identifies. You may refer to a listed element by name, for example to identify a proof awaiting improvement. Group items a reader would look for together and give each group a short descriptive name. If no division helps, use one unnamed group.

### The entry of an approach

Name the idea and describe what the record says was tried, what it established and how far it got. A calculation might have run to completion and yielded only an identity that imposes no restriction. If work stopped, say where. Stopping alone does not refute the approach. Claim acceptance only when the record establishes it.

### The entry of a question

The entry says what the question asks, whether the record gives an answer and which, and what the record names as not understood or not done. A record of this kind is often a long account of the mathematics. The entry says in a few words what that account is about, and the account itself stays in the record.

### What holds for every entry

Use ordinary words for the roles and the mathematics. Visitors have not read the session instructions. Write about the proposition the research set out to settle, for example, instead of calling it the root. Describe elements as definitions or statements.

An entry carries no identifier of a session, of a build or of a change, since the line under the entry gives the path of the record. The name of a question is not such an identifier, also where it begins with the identifier of the session that proposed it. The timeline's heading for the question and the question's file in the archive carry that name, and a reader finds them by it.

Attribute judgments to their source. That a proof is correct, that a step was the important one, or that an approach failed for a certain reason is a statement of the reviewing session or of the publication itself, and the entry says whose it is. This holds as well for what an approach text or a question text says under `## Review`. Add no assessment of your own, however evident it seems from where you stand, and no connection between events that no record draws.

Where a record refers to an earlier publication, the entry may say so as the record does. It does not refer to other entries of the timeline, since you see only your own and cannot know what the other sessions write.

## What you write

`output/entries.json`, with one entry for each line of the ledger, in the same order, in this form:

```json
[{"event": 17, "date": "2026-11-22", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

- `event`, `date` and `record` are copied from the ledger line exactly.
- `text` is the entry, two to four sentences.
- `list` holds the elements of a publication that has more than three. Each item is the element's Lean name between backticks, a colon, and its one clause, as in `{"group": "", "items": ["..."]}`. `group` holds what the items of a group have in common, and it is empty in a list that is not divided, which has one group. `list` is an empty array when the text names the elements itself, and for every approach and every question.

The program counts words separated by whitespace. It refuses a `text` of more than 120 words and an item of more than 30 words. Both numbers are ceilings, and neither is a length to reach. A text that would pass 120 words is carrying something that belongs to the record.

Before you end, read each entry beside its record once more, and ask three things of it. Where does the record say this sentence? Does any sentence or clause prove, derive or explain something, so that it can go and the reader still knows what happened? Would a visitor reading this entry alone know which record to open and why? For a publication, check the attribution and any judgment. For an approach or question, check what the record says about progress and what remains open.
