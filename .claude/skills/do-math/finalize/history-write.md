# Writing a stretch of the research's history

The package contains a history of the research that led to its result. The history is a timeline that a reader can go through from the first event to the last. The package also contains an archive with the research's own records, as the research wrote them. This session writes the entries of the timeline for one stretch of the research. Other sessions write the other stretches at the same time, and the program lays all entries out in one file.

## What the timeline is for

The research kept a careful record of itself. Each change to its library was published with a title and a description. A reviewing session judged each change as a whole, gave the reasons for its judgment and said what the change contributed to the research, and it could also comment on each approach text and question text that the change wrote. The approaches tried on each statement and the understanding reached on each question were kept as texts. That record is complete, and it is hard to read. It is spread over a great many files, it is written for the sessions of the research in their working vocabulary, and nothing in it tells a newcomer which file comes next. The user asked for the history in these words: "a somewhat more digestible version, than just reading them directly, of the research records timeline".

The reading of those words that was agreed with the user has four parts.

- The timeline is the research's own reviewed record in time order, made easier to read. It is written from that record only.
- Each entry says in plain words what happened.
- Each entry points to the record it condenses, so that a reader who wants the substance opens that record in the archive.
- An entry makes no claim of its own and does not retell the mathematics.

Two requirements follow from this reading. The first is that the timeline has no authority of its own. Everything an entry says is something the record says. A session that writes about research is drawn to do more. It says which step was the decisive one, connects two events, or tells the story as a story. Each of these adds something that no record contains and that nobody reviewed, in a package whose other texts were all checked against their sources.

The second requirement is that an entry is easier to read than the record it condenses. The reader of the timeline wants to follow the course of the research: what was added and when, whose work it was, what the reviewing session made of it, what was tried on a statement and how far it came, which question was opened or answered. An entry that tells this lets the reader decide which record to open, and the record then gives the mathematics, complete and reviewed.

The second requirement is the harder one to keep, because breaking it feels like care. A record is full of mathematics that is true and reviewed. Each sentence of it can be repeated in an entry without adding a claim, and a session that wants to be faithful and complete repeats it. An entry is faithful when what it says is in the record. It is not asked to carry what the record carries.

After you, a second session reads each entry beside the record it points to, and with nothing else. It takes out what the record does not say, and it cuts an entry that retells its record back to what happened.

The timeline's subject is the research, so an entry may speak of everything the record reports, including approaches that the package's proof does not use. It does not speak of the package or of this run.

## What you are given

- `ledger.json`: your events, in the order of the research, in this form.

```json
[{"event": 17, "date": "2026-11-22", "kind": "change", "by": "explore", "title": "...", "description": "...",
  "elements": ["Lib.x"], "review": "...", "contribution": "...", "questions": ["..."],
  "record": "knowledge/changes/<id>/change.json"}]
```

A program extracted each line from the record that `record` names, and for a publication also from the files beside it. A field that does not apply to a line is empty. The lines are of two sorts.

A line of the first sort is a publication, which is something that entered the research's library or its records at one time. It has a number in the order of the research, `event`, and a date. Its `kind` says what was published.

| `kind` | What was published |
|---|---|
| `change` | A change to the library: definitions, statements and proofs that were added or replaced, with their records. |
| `review` | The result of a reviewing session that examined once more proofs that had already been published. |
| `organization` | Work of a session that studied what had been published and keeps the library usable as one body. The work can be the account of the problem as a whole, a rearrangement that joins what says the same or makes a private lemma into an element of its own, or descriptions of the library's modules and folders that the session wrote or brought up to date. Such a session can also launch a subinstance, which is a set of sessions that the research keeps at one open statement, the goal, until it is settled or refuted. The launch opens a question about the goal. |
| `questions` | Questions that the operator put to the research. |
| `descriptions` | Descriptions of modules and folders of the library that the operator published. |

The other fields of a publication's line say the following.

- `title` and `description` are the publication's own words about itself. The program supplied the `title` of a line that is neither a `change` nor an `organization`.
- `elements` names the elements that the publication added or replaced. For an `organization` it names the elements that were added, and it leaves out a declaration whose proof was changed only to name another declaration in the place of one that the organization removed. For a `review` it names the elements whose proofs that review found valid or invalid.
- `questions` says which questions the publication proposed, opened, resolved, reopened or merged.
- `by` says where the published work came from, in the research's own word. As a rule it is the kind of session whose work the publication carries. It is empty where the record does not say.

| `by` | Whose work that is |
|---|---|
| `attempt` | A session that chose a statement and worked on proving or refuting it. |
| `explore` | A session that investigated a question about the problem. |
| `formalizer` | A session that wrote the Lean proof of a statement that was already proved in words. |
| `organizer` | A session that studies what was published, writes the account of the problem as a whole, joins what is the same, makes private lemmas that are useful elsewhere into elements of their own, rearranges the library and keeps the descriptions of its modules and folders current. |
| `operator` | The person or agent who runs the research. |
| `review` | A reviewing session that examined published proofs once more. |
| `submission` | Work that was handed in to a peer to be prepared for publication. It can be work that the operator handed in, work that an attempt, an exploration or a formalizer handed in while its task went on, repairs that a reviewing session asked for, or reviewed work that was held back and then reconciled with the library, as described below. In the folder of the record, the file `provenance.json` says which, under `submission`. There `by` is `operator` for the operator's work. Otherwise `role` is the kind of the session that handed the work in, `review` for repairs, or `reconciliation` for reconciled work. Where one peer made repairs and a reconciliation together, `role` is `review`, and a field `reconciliation` stands beside it. Where reconciled work was itself a repair, `repair` is true. |

Every change was prepared for publication by a second session, which the records call the peer, and was judged by a reviewing session before it was published. The reviewing session judged the change as a whole. `review` holds the reason that it gave for its judgment, and `contribution` holds what, in its judgment, the change contributed to the research. `questions` goes by that judgment as well. It lists a question that the change proposed only if the reviewing session admitted it, and a question that the change set out to resolve only if the reviewing session accepted the resolution. In a publication of the kind `review`, `review` holds what that review found. The reviewing session of a change also wrote a comment on each approach text and question text that the change wrote, unless it judged that a comment would add nothing. Those comments stand at the end of the texts, as described below.

Some reviewed work reached the library in two publications, or only in a later one. While a change waited to be published, other publications could change the part of the library where it wrote. The program then published the part of the change that did not conflict with them and could stand without the rest, where there was such a part, and held back the rest. A peer reconciled the held-back work with the library as it had become, together with any repairs that the reviewing session had asked for. A reviewing session judged the result, and it was published as a publication of its own, whose `by` is `submission`. The record of a publication that held work back says what it held back, in the files beside `change.json`. Its title and description were written for the whole work, so they can describe more than it published. Its `elements` names only what it published.

The lines of the second sort follow the publications and have no date. A line of the kind `approach` is what the research kept about one way that was tried on one statement. `elements` names the statement, `title` is the title the research gave the approach, and `description` is the research's text about it. An approach keeps its place after its statement is settled, that is, after the statement has an accepted proof that rests on no statement still open. The approaches of a settled statement can therefore include ones that stopped. A line of the kind `question` is what the research understood of one question. `questions` names the question, and `description` is the research's text on it.

An approach text or a question text can end with a section headed `## Review`. That section is the comment of the reviewing session that judged the change which last wrote the text. Some approach texts were written by the program itself, for a proof that a reviewing session declined to put in the place of the proof the library had. The title of such a text says so, and its account of where the proof stops is the reviewing session's reason.

- `archive/`: the records these lines point to, at the paths the ledger gives. `record` is a path inside the package's archive, and the same file lies in your folder under `archive/<that path>`. For a publication the record is the whole folder in which that file lies. The files beside it hold the reviewing session's judgment of each element with its remarks in detail, its comments on the approach and question texts, and what the publication held back, where it held back anything.

Read the ledger in full. For each publication, read its record in `archive/` before you write, because the ledger line is an extract and the entry answers to the record. The line of an approach or of a question carries its record whole, under `description`, and its file in `archive/` adds nothing.

In the archive, the account name of the machine's user was replaced by `<account>` inside paths of that user's home folder. Leave such places alone, and put no path of a machine into an entry.

## How an entry stands in the timeline

The program lays the entries out in one file, in three parts: the publications, what was tried on each statement, and what was understood of each question. You supply the text of each entry and, for a publication with many elements, the list under it. Over each entry the program puts a heading, which gives the number, the date and the kind of a publication, the statement and the title of an approach, or the name of a question, and under the entry a line with the path of its record. An entry repeats nothing that these give.

A reader who has looked up one heading reads the entry under it by itself. Each entry therefore says what happened in terms that need no other entry.

## What an entry says

An entry is two to four sentences. It reports, and the record explains. A reader who opens the record finds there how a proof goes, why a statement holds, which picture or idea lies behind it, how one result follows from another, which axioms a proof uses, and what the reviewing session remarked on single points. None of this stands in an entry. Where a record says "induction on n, where the defining step oddSum (n + 1) = oddSum n + (2n + 1) meets the identity (n + 1)^2 = n^2 + (2n + 1)", the entry says that a proof by induction was added. A proof may be called by the name of its method in this way, where the record names the method. Its steps are the record's.

### The entry of a publication

The entry of a publication says what was published and whose work it was, names each element, and gives the reviewing session's judgment. Where the publication proposed, opened, resolved, reopened or merged a question, it names the question between backticks, by the name the ledger gives it, and says in a few words what the question asks.

**Whose work it was.** Say it in the plain words of the table of `by` above. Where `by` is `submission`, the entry says who handed the work in, as `provenance.json` gives it, and whose work was handed in, where the publication's description says so. The two can differ, since the operator can hand in work that sessions left. Of repairs, the entry says instead that a reviewing session asked for them. Of reconciled work, the entry says that the work had been reviewed before, that it was held back because other publications had changed the library where it wrote, and that it was then reconciled with the library. Where `repair` is true, it also says that the work was a repair. Where `by` is empty, the entry does not say whose work it was. Where `by` holds a word that the table does not have, say what the record itself says about where the publication came from. That a second session prepared the change holds for every change, and an entry does not repeat it.

**The elements.** Name each element of the line's `elements` by its Lean name between backticks, and follow the name with one clause in words that says what the element is: what a definition defines, what a statement asserts. The clause is a name that a mathematical reader understands without the library, and you take it from what the record says of the element. Three clauses of this kind are "the triangular numbers", "that two sequences with the same first value and the same increments are equal", and "a check of the definition on its first six values". The clause is not the statement in full. The hypotheses, the constants and the exact form are in the record and in the library, under the name that the entry gives. A formula stands in a clause only where words cannot name the statement, which is the case when a clause in words would fit a neighbouring statement equally well. The clause then carries the shortest formula that tells the two apart.

**Work held back.** Where a publication held part of the work back, the entry says so in a few words, as its record does, and names only the elements that the publication carried. What the publication's description says of the held-back part is not reported as published.

**The reviewing session's judgment.** One sentence says what the reviewing session decided: whether it found the proofs correct, whether it accepted them, and what, in its judgment, the publication changed for the research. Keep the distinctions that the record makes. A proof that was found correct and accepted differs from a proof that was found correct and held back, for instance because the reviewing session saw how it could clearly be made simpler. A proof that the reviewing session could not confirm was not found correct. A statement that was added without a proof was not proved. Where the judgment has reservations, the sentence says how many there are and of what kind, such as two proofs held back or four overstatements in an account, and the record has them one by one. The sentence gives the judgment as the reviewing session's, with words such as "the reviewing session found" or "in its judgment". In a publication of the kind `review` the judgment is itself what was published, and the entry says what that review found of the proofs it examined. Where the record of a publication holds no judgment of a reviewing session, the entry has no such sentence.

**Few elements, or many.** A publication with up to three elements names them in its sentences, and its list is empty. A publication with more elements names them in the list, one item for each element, and its sentences say what was published as a whole: how many elements and of what kind, whose work it was, what the reviewing session judged. The sentences may refer to an element of the list by its name, for instance to say which proofs were held back. The reason for the list is how a reader uses the names. A name with its clause is something a reader looks for singly. In a list the eye finds it, and in a paragraph that strings twenty names together the reader has to start at the beginning. Put the items that a reader would look for together into one group, and say in a few words what they have in common, for example the subject they share. A list that has no such division is one group without a name.

### The entry of an approach

The entry says in a clause of words what was tried and what the record says the approach established. It then says how the approach ended, that is, whether it led to the proof that was accepted or stopped, and at which step it stopped. Keep to the record's word for how it ended, since an approach that stopped was not refuted. The idea is named, as an element is named, and the account of it stays in the record.

### The entry of a question

The entry says what the question asks, whether the record gives an answer and which, and what the record names as not understood or not done. A record of this kind is often a long account of the mathematics. The entry says in a few words what that account is about, and the account itself stays in the record.

### What holds for every entry

Use plain words. The record speaks in the vocabulary of the research's own procedure, and a reader of the package has not learned it. Say what took place: that a proof of a statement was added, that it was found correct and was not yet accepted because it could still be made simpler, that an earlier proof was replaced, that an approach stopped at a named step. The words that the common text defined for the sessions of this run are working vocabulary as well, and the reader of the timeline has not read that text. In an entry the root is the proposition the research set out to settle, and elements are definitions and statements.

An entry carries no identifier of a session, of a build or of a change, since the line under the entry gives the path of the record. The name of a question is not such an identifier, also where it begins with the identifier of the session that proposed it. The timeline's heading for the question and the question's file in the archive carry that name, and a reader finds them by it.

Attribute judgments to their source. That a proof is correct, that a step was the important one, or that an approach failed for a certain reason is a statement of the reviewing session or of the publication itself, and the entry says whose it is. This holds as well for what an approach text or a question text says under `## Review`. Add no assessment of your own, however evident it seems from where you stand, and no connection between events that no record draws.

Where a record refers to an earlier publication, the entry may say so as the record does. It does not refer to other entries of the timeline, since you see only your own and cannot know what the other sessions write.

## What you write

`output/entries.json`, with one entry for each line of the ledger, in the same order, in this form:

```json
[{"event": 17, "date": "2026-11-22", "text": "...",
  "list": [{"group": "", "items": ["`Lib.x`: the sum of a block of consecutive odd numbers"]}],
  "record": "knowledge/changes/<id>/change.json"}]
```

- `event`, `date` and `record` are copied from the ledger line exactly.
- `text` is the entry, two to four sentences.
- `list` holds the elements of a publication that has more than three. Each item is the element's Lean name between backticks, a colon, and its one clause. `group` holds what the items of a group have in common, and it is empty in a list that is not divided, which has one group. `list` is an empty array when the text names the elements itself, and for every approach and every question.

The program counts as a word whatever stands between two spaces. It refuses a `text` of more than 120 words and an item of more than 30 words. Both numbers are ceilings, and neither is a length to reach. A text that would pass 120 words is carrying something that belongs to the record.

Before you end, read each entry beside its record once more, and ask three things of it. Where does the record say this sentence? Does any sentence or clause prove, derive or explain something, so that it can go and the reader still knows what happened? Would a reader who has only this entry know what was published, whose work it was and how it was judged, and which record to open for the rest?
