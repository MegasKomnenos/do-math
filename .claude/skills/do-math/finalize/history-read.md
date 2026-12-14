# Check the timeline against the archive

Read every assigned entry against its record. A visitor should be able to tell what happened and decide whether to open that record. Check for omissions as well as unsupported statements. Even an accurate account needs editing if it retells the proof and makes the event hard to find.

You are checking the account of the research. Preserve the judgments that the record attributes to others, even when you disagree. Do not reassess the mathematics, add a judgment of your own or infer connections with other events.

## What you are given

- `entries.json` contains the entries in timeline order. Here is a sample publication.

```json
[{"event": 17, "date": "2026-11-22", "by": "explore", "text": "...", "list": [],
  "record": "knowledge/changes/<id>/change.json"}]
```

The program supplies `event`, `date`, `by` and `record`. The writer supplies `text` and `list`. `list` holds the elements of a publication that has many, one item for each element, in groups. It is an empty array in every other entry.

- `archive/`: the records the entries point to. `record` is a path inside the package's archive, and the same file lies in your folder under `archive/<that path>`. In these files the account name of the machine's user was replaced by `<account>` inside paths of that user's home folder, as intended.

You compile nothing.

For a publication, `record` points to one file under `knowledge/`. Read the whole folder containing that file. The surrounding files can show what was applied, what was deferred and which judgments were made. The path here is an archive reference. A mathematical record attached to a Lean declaration serves a different purpose.

For an approach under `canon/approaches/` or a question under `canon/questions/`, read the named file. These are snapshots. A stopped approach can remain even after a different proof succeeds. Attribute a closing `## Review` to the reviewer. If a reviewer declined a replacement proof and the peer’s proposed change included no approach entry for that statement, the program could create one. Its title identifies the declined proof and `## Where it stops` gives the reviewer’s reason for keeping the original.

The records name the sessions of the research in the research's own words. The timeline's reader has not learned these words, and an entry says in plain words who is meant.

| The record's word | Who that is |
|---|---|
| attempt | A researcher pursuing a solution to the problem or an independent part of it. |
| explore, explorer, exploration | A session that investigated a question about the problem. |
| formalizer | A researcher working on a Lean proof of an assigned statement. |
| peer | A researcher who developed the work and prepared a candidate for publication. |
| review | The reviewing session that judged a change as a whole before it was published, and could comment on each approach text and question text that the change wrote. Also a reviewing session that examined published proofs once more, whose result is a publication of its own. |
| organizer | A session that studies what was published, writes the account of the problem as a whole, joins what is the same, makes private lemmas that are useful elsewhere into elements of their own, rearranges the library and keeps the descriptions of its modules and folders current. |
| subinstance | A separate investigation of one open statement, the goal chosen by the organizer. |
| operator | The person or agent who runs the research. |
| submission | Work handed to a peer. Read `submission` in `provenance.json` for its origin. |

When `by` is `submission`, read the `submission` object in `provenance.json`. Its own `by` field identifies an operator submission when the value is `operator`. Otherwise `role` can identify a researcher who submitted part of a continuing task. With `role: review`, a reviewer requested repairs. A `reconciliation` field alongside that request means the peer also had to resolve a conflict with intervening work. With `role: reconciliation`, the conflict alone prompted the submission. In that case `repair: true` means the deferred work was itself a repair.

For a reviewed change, start with `applied.json` for additions and replacements. Check `withheld` in `applied.json` before using the title, description or assessment. Those texts can include work deferred because of another publication. Reconciliation gives that work another chance at review. Only a later publication can establish what then entered the library.

In `assessment.json`, match `elements` by name and check `correct` and `accepted` separately. Look under `findings` for `reopens`. Distinguish confirmation, acceptance and publication. A proof may have been published without acceptance, or accepted and then deferred. Check admissions and resolutions against the proposals that remain in the published `change.json`. Do not count withheld resolutions. Where the files give a question's ID and action without its subject, keep those facts and leave the subject open.

The program lays the entries out in one file, in three parts: the publications, what was tried on each statement, and what was understood of each question. Over each entry it puts a heading, which gives the number, the date and the kind of a publication, the statement and the title of an approach, or the name of a question, and under the entry a line with the path of its record. The `text` field should therefore omit the number, date and archive path, and the entry of an approach or of a question does not repeat what its heading names. A reader who has looked up one heading reads the entry under it by itself.

## What an entry has to be

An entry is two to four sentences.

**A publication** describes what was published. It identifies the contributors and reports the reviewer's judgment as far as the supplied evidence allows. For each admitted proposal, accepted resolution, opening, reopening or merger, give the question name in backticks and the subject if known.

For a subinstance, check the goal under `subinstances` in `organization.json`. The program derives a question ID from the goal’s name. It starts with `goal-` and joins the components of the name, as encoded for file names, with hyphens. For example, `Lib.bound` gives `goal-Lib-bound`.

The program creates a question about the goal only if the ID is unused. An existing question keeps its wording and grounds, even if it concerns something else. The organizer’s `reason` explains the choice of goal.

Give the goal and the derived ID in backticks. If the assignment is your only evidence, reporting it with those two names is enough. In that case, remove claims about the creation or subject of the question.

- *Whose work it was.* Describe the role in plain words. For a submission, distinguish who handed in the work from who did it, as far as the files allow. The operator can submit work left by researchers. For repairs, say that a reviewer requested them. For reconciliation, explain that the work had already been reviewed, was deferred because of an intervening change to the same material and was then reconciled with the library. Mention any repair involved. Omit routine preparation by the peer.
- *Which names to check.* For a reviewed change, include the additions and replacements actually published. Mention any deferral without listing withheld elements as published. For an organizer's work, count only additions. A proof edited solely to update a reference after a removal does not count. For a review of published proofs, include each name in `validates` or `invalidates`.
- *What to say about each element.* Give the exact Lean name between backticks and a brief clause describing what it defines or asserts, such as “the triangular numbers”. Use a formula only if words alone would fit a neighboring statement equally well. If the folder does not say what the declaration means, keep its name and use the clause to report the action and the limit of the evidence. For example, a review might confirm a proof without stating the bound it proves. A name alone cannot supply that bound.
- *Review.* If the record gives a judgment, attribute it to the reviewer in one sentence. Include the recorded conclusions on correctness, acceptance and contribution, with the number and kind of reservations where given. For a review of published proofs, report the findings themselves. `validates` confirms a proof and `invalidates` withdraws confirmation. Without `accepted`, a validation leaves the previous acceptance decision unchanged. If the record does not tell you what it was, leave it open. Omit the sentence when there is no judgment.
- *Few elements, or many.* A publication with up to three elements names them in its sentences, and its list is empty. A publication with more names them in the list, and its sentences say what was published as a whole. They may refer to an element of the list by its name. Each item of the list is the element's Lean name between backticks, a colon, and the one clause. Items that a reader would look for together stand in one group, whose name says in a few words what they have in common. A list that is not divided is one group without a name.

**An approach** names the idea, says what was tried and reports what the record says it established. Check how far the work got. A calculation may have finished and yielded only an identity that imposes no restriction. If the work stopped, say where. Claim acceptance only if the record establishes it. Leave `list` empty.

**The entry of a question** says what the question asks, whether the record gives an answer and which, and what the record names as not understood or not done. Where the record is a long account of the mathematics, the entry says in a few words what the account is about. Its list is empty.

**Keep the focus on the event.** Leave the argument, its motivation, proof steps, axioms and detailed review comments in the archive. If the record describes an induction and gives the identity used in the induction step, for example, the entry can say that a proof by induction was added.

Use ordinary words for the roles and the mathematics. Visitors have not read the session instructions. Write about the proposition the research set out to settle, for example, instead of calling it the root. Describe elements as definitions or statements.

## What to check, for every entry

Open the record at the entry's path and read it. Then read the entry sentence by sentence and its list item by item, first against the record and then against what an entry has to be.

Against the record:

- **Does the evidence support each statement?** Check the actions, names, descriptions and judgments against the record. Use the supplied `by` field for the source role. Remove unsupported details even if they seem likely.
- **Does the entry say what happened, and not something near it?** A reviewer can find a proof correct while withholding acceptance. A delay in publication does not itself imply such a verdict. A proof that the reviewing session could not confirm was not found correct. A statement that was added without a proof was not proved. An approach that stopped was not refuted. Work that a publication held back was not published by it. The record's own distinctions are kept.
- **Are judgments given as the judgments of their source?** An assessment stands in the entry as what the reviewing session found or what the publication says of itself, and not as a fact stated by the timeline. This holds as well for what an approach text or a question text says under `## Review`.
- **Is the attribution supported?** Use `by` for the source role. Where it says `submission`, check `provenance.json` for operator contributions, work handed in during a continuing task, requested repairs or reconciliation. Distinguish the submitter from the author. Do not supply a role from guesswork if the record is silent.

Against what an entry has to be:

- **Can a visitor find the event quickly?** Remove proof details, full statements and unnecessary formulas. Keep the reasons a visitor needs to understand a decision or deferral.
- **Is every required name present?** Check that each clause describes the element or, when the record gives too little detail, reports the action and what the record leaves unspecified.
- **If the record gives a review judgment, does the entry summarize it in one sentence?**
- **Has the entry its form?** It has two to four sentences. More than three elements stand in the list, grouped where they belong together, and are not strung together in the sentences. Each item is a name, a colon and one clause.
- **Is it in plain words?** Where the entry leaves a working term unexplained, put it in plain words.
- **Does it carry anything it should not?** Look for a path of a machine, an identifier of a session, of a build or of a change, a mention of the package or of how the timeline was made, and a reference to another entry of the timeline. The name of a question stays whole, also where it begins with the identifier of a session, because the timeline's heading for the question and the question's file in the archive carry that name.

Check every entry, also after you have found something in one.

## What to do with what you find

Where an entry passes, it stands, also where you would have chosen other words. If you set out to raise a point and find on reading the record again that the entry was right, the entry stands.

Where an entry does not pass, correct it, and keep what the writer wrote wherever it serves.

- Preserve supported facts, including the source role supplied in `by`. Correct errors and remove unsupported claims.
- Cut proof details. Keep the reasons needed to understand decisions or deferral. Group the names and clauses in `list` if there are more than three elements. If little of the text survives, rewrite the entry from the evidence.
- Restore missing names and any recorded judgment. If a necessary detail is absent from the record itself, explain that limit where the detail would go.
- Reword what a reader could not follow.

A corrected entry is held to the same standard as a written one.

## What you write

`output/verdicts.json`, with one verdict for each entry of `entries.json`, in the same order, in this form:

```json
[{"event": 17, "verdict": "stands"},
 {"event": 18, "verdict": "corrected", "text": "...", "list": [{"group": "", "items": ["..."]}]}]
```

`verdict` is `stands` or `corrected`. A corrected entry has `text` and `list` as the timeline is to carry them, both complete, also where only one of them changed. In `list`, `group` holds the name of a group. A list that is not divided has one group with an empty `group`, and `list` is an empty array where the sentences name the elements themselves.

Apply the same limits to original and corrected entries. The program counts words separated by whitespace. It refuses a corrected `text` of more than 120 words and a corrected item of more than 30 words. Both numbers are ceilings, and neither is a length to reach.

Return a verdict for every readable record, even if it omits a statement or judgment. Use `stands` if the entry passes all the checks above. Otherwise return `corrected` with the complete replacement. Only if you cannot read the record itself should you omit the verdict. The program will reject the incomplete check.
