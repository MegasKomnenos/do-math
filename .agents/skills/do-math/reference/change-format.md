# The candidate change

A candidate change, called a candidate for short, is the change to the canon that a session proposes. A peer writes one at the end of its work, and an organizer writes one of a restricted kind. The common introduction describes under "Turning a session's work into the canon" where a candidate stands on the path from a session's work to publication.

Your candidate is frozen when your session ends. Review then takes the time it needs, and the runner publishes the candidate afterwards on the canon as it stands at that moment. Meanwhile other candidates are published, and they can change texts and proofs that yours also changes. Much of what this guide asks follows from that wait. A candidate leaves every existing statement as it is, is tied to the version of each text and proof it replaces, and is checked again when it is published. The sections below give the form of each part of a candidate, the rules for putting a new proof in the place of an old one, what happens when the canon changes under a candidate before its publication, and the command that applies the candidate to the canon and compiles it before you end.

The formats of a record, of an approach entry and of an understanding text are in [The written texts of the canon](records.md), and the conventions of the Lean files are in [The canon](canon.md). [Organizer output](organizer-output.md) describes the candidate of an organizer.

## What a candidate can do

The common introduction states the rule on which publication rests. The statement of an element is never changed in place. A candidate is therefore made of additions and of replacements that leave every statement as it is.

- It **adds elements**: new modules of the library, a record for every declaration in them, and for each new module its **line**, the description under which the index of the canon shows the module.
- It **replaces the proof** of a statement of the canon, leaving the name and the statement as they are. Giving a first proof to a statement that stands without one is a replacement in this sense, since what is replaced is the body `by sorry`. Review decides whether the new proof takes the place of the old one.
- It **replaces written texts**: the record of an element, an approach entry, the understanding so far of a question. It also adds new approach entries.
- It **proposes** questions, and resolutions of existing questions.
- It adds files of evidence and entries of the bibliography.
- It **reports** a description of the canon that did not lead a session to an element.

A peer's candidate cannot change the statement of an existing declaration, change an existing definition, remove a declaration, or add a declaration to an existing file. A statement that should read differently enters as a new declaration under a new name, as the section "A statement that supersedes another" below describes. A definition that should be different enters as a new definition, together with a statement of how the two are related. An organizer can also move declarations between modules, as its own guide describes.

## The folder

The candidate is the `output/` folder of your session.

```text
output/
  change.json                  the manifest
  lean/<Library>/...           new modules
  replace/<file>.lean          the new text of a declaration whose proof is replaced
  records/<Name>.md            new records, and records that replace existing ones
  descriptions/modules/<Module>.md   the line of each new module
  descriptions/purposes.json   the purposes on which the lines are tested
  descriptions/tests.json      written by the canon command descent-test
  descriptions/reports.json    reports that a description of the canon did not lead a session to an element
  approaches/<Name>/<id>.md    new approach entries, and entries that replace existing ones
  questions/<question>.md      an understanding text that replaces the existing one
  evidence/<Name>/...          files that records refer to
  bibliography.bib             entries to add to the bibliography
  prepared.json                written by commands.prepare
```

The folders mirror the canon, so a file's place in the candidate is its place in the canon after publication. Of the files you write, only `change.json` is always present. A candidate that adds understanding and no Lean, for instance, has no `lean/` folder. The folder may not contain filesystem links. Keep your working notes in `work/`, because `output/` is what gets frozen and judged.

## The manifest

`change.json` names what cannot be read from the layout of the folder.

```json
{
  "title": "A name for the contribution",
  "description": "What the change contributes and within which limits.",
  "replace": [
    {"declaration": "<name of the declaration>", "file": "replace/<file>.lean", "imports": ["<module>"]}
  ],
  "questions": [
    {"id": "<your session ID>-<label>", "statement": "What is to be understood.", "grounds": "Why it is asked."}
  ],
  "resolutions": [
    {"id": "<label>", "question": "<question ID>"}
  ]
}
```

`title` and `description` are required and nonempty. The description says what the change contributes to the research and where its limits are. The log of published changes lists a change by its title, and it prints the description with review's assessment for a session that asks for that change. `replace`, `questions` and `resolutions` are arrays and may be omitted when empty. Any other key is rejected, except `retire`, which only the change of an organizer carries and [Organizer output](organizer-output.md) describes.

## New elements

A new module is a file under `lean/`, at the path its module name gives. `lean/Small/Step.lean` is the module `Small.Step`. The module is written by the Lean conventions of [The canon](canon.md).

For each new element, write `records/<Name>.md` in the format of [The written texts of the canon](records.md). Private helpers and declarations generated by Lean have no separate records. Make independently useful mathematics public so that other modules can use it.

## The line of each new module

Every module the candidate adds needs its line at `descriptions/modules/<Module>.md`, where the path follows the name of the module. The line of `Small.Step`, whose file is `lean/Small/Step.lean`, is `descriptions/modules/Small/Step.md`. [The written texts of the canon](records.md) gives the form of the text, the standard it is written to and how it is written, under "The module line and the folder description".

A peer's candidate carries the line of each module it adds and no other description. The line of a module that already stands in the canon and the description of a folder are the organizer's to write. This holds also where a module of yours opens a folder that the canon did not have. That folder has no description until an organizer writes one, and the canon command `index --due` lists it for the organizer.

## The blind descent test

Each line is put through the blind descent test before the candidate is prepared. [The written texts of the canon](records.md) says what the test is and what makes a purpose a fair one. You write the purposes, and a command has a reader take the test and writes the receipt.

The purposes are in `descriptions/purposes.json`, a nonempty array of objects with exactly two keys. `target` is the name of the module whose line is tested, and `purpose` says in plain words what a session is looking for. Give each line at least one purpose.

```json
[
  {"target": "Small.Step", "purpose": "how the sum of the first odd numbers changes when one more term is added"}
]
```

The test is the command `descent-test` of `commands.canon`, with your session folder and nothing else. The command waits for the result, as a search does, so give it to your shell as [The canon](canon.md) says of a search under "How the answer reaches you".

```text
python <canon tool> descent-test <session folder>
```

Each target is tested at the level in which its module stands, as the canon has that level now, with the modules your candidate adds standing in it under the lines you wrote. One light session reads each level, with the purposes that belong to it.

The command prints what the reader did and writes the receipt, `descriptions/tests.json`.

```text
Blind descent test · revision 1 · reader claude/<model> at <effort> effort

Passed (1)
- Small.Step at the level Small — purpose: how the sum of the first odd numbers changes when one more term is added — the reader opened: Small.Step and Small.Defs

1 purpose: 1 passed, 0 failed, 0 not tested.
The receipt is <session folder>\output\descriptions\tests.json.
```

A purpose that failed stands under `Failed`, with the items the reader opened instead, or `nothing`. Rewrite the line, or the purpose where the purpose was not a fair one, and run the command again. The command waits until the test has ended. When your shell has returned before that, the same command, given again, waits on the same test and prints its result. The command exits with 0 when no purpose failed and with 1 when one did, or on an error, which it prints as a JSON object with the key `error`.

The reader can be out of reach. The provider can refuse the light session, for instance at a usage limit, or the call can fail. The command then records each purpose of that level as not tested, with the reason, under `Not tested, recorded as unavailable`, and exits with 0. The same command, given again, has the test taken for those purposes, which is worth one more try where the cause may have passed. A record of this kind satisfies the preparation as it stands, so the reader cannot hold up your work. The line is then published as not tested, and `index --due` lists it for the organizer, who has it tested.

Where a level holds a folder and a module of the same name, the reader is shown them as two items, with `(folder)` or `(module)` after the name, and each description is judged by its own item. The line of the module passes when the reader names the module. A `target` can say which of the two it means in the same way, as `Small.Sums (module)`.

You do not write or edit `tests.json`. The preparation counts it only as the receipt of a test that this session had taken, and it counts each result only for the line as it read in that test. After any change to a line, run `descent-test` again and then prepare again. Neither `purposes.json` nor `tests.json` enters the canon.

## Replacing a proof

A replacement puts a new proof where the proof of a statement of the canon stands. The name and the statement stay, and the old proof goes to the element's history. In the candidate a replacement is an entry of `replace` together with a file.

- `declaration` is the full name of the declaration.
- `file` is the path, inside the candidate, of a file that holds the whole declaration as it should stand: the doc comment, any attributes, and `theorem <name> <statement> := <proof>`. It holds this one declaration and not the module around it. The runner puts the text where the declaration stands in its module, so write the name as that module writes it, inside the namespace that is open there.
- `imports` lists modules to add to the header of the declaration's module, for the case where the new proof names statements from modules that module does not yet import. It may be omitted.

Any peer can propose a replacement, also of a statement on which another task is working. Nothing reserves a statement for one investigation, and review judges the new proof on its merits. When two candidates replace the same proof, the one published second meets a proof it was not written against, and the section "When the canon changes under your candidate" below says what happens then.

### What every replacement has to keep

`commands.prepare` checks the following of every replacement and refuses a candidate that fails one of them.

- The statement is unchanged, down to the names of its bound variables. The check compares the term that Lean elaborates the statement to, and not the statement as Lean prints it, so start from the text that `view <element> --part source` gives and change the proof only.
- The declaration is a theorem. A definition is never replaced, because everything that uses it would change its meaning.
- The added imports create no cycle. A module that imports the declaration's own module, directly or through others, cannot be imported by it.
- The added imports change no other proof. A module that imports more gives the tactics of its proofs more to find, and so does every module that imports it. If a proof whose text the candidate leaves as it is would then name other declarations, or would come to differ in whether it is complete in Lean, its statement would rest on something no review has judged. Where a replacement needs an import that does this, enter its new proof instead as a separate declaration in a new module, as the next section describes.
- A formal proof gives way only to another formal proof. A formal proof, as the common introduction says under "The standing of a statement", is complete in Lean and depends, through everything it uses, only on the axioms the instance allows. Lean follows this through everything a proof uses, so a theorem whose formal proof uses this declaration, directly or through other declarations, is formal only while this proof is. A written proof, or a proof complete in Lean that names a statement without a formal proof, would take that from every such theorem, also when the statement itself has another formal proof. The preparation names the theorems that would lose it. A proof of another kind enters as a separate declaration whose record says which statement it proves.
- The declaration does not stand in a module that the root's module imported when the instance was created. "Preparing the candidate" below gives this condition and its reason.

Where the statement is not settled, or is settled through another proof that the candidate leaves in place, a replacement needs nothing further. Review judges the new proof like any other, and a statement that had no proof enters with the verdict review gives its first proof, whatever that verdict is.

### When the statement is settled

A settled statement rests only on settled statements, as the common introduction explains under "The standing of a statement". So where a statement is settled through the proof you replace alone, or through several proofs that your candidate replaces together, the new proof has to keep it settled. The transport check asks three things of each such new proof, and it asks them also of the proof a formalizer's peer brings to the statement that formalizer was assigned.

- The new proof is a proof. It is complete in Lean, or it is written under `## Proof` in the record, with a Lean proof that names the statements the argument uses and ends in `sorry`. The record that carries the written proof is your replacing record, or the record the canon has where the written argument stays as it is.
- Every statement of the canon the new proof names is settled without counting the proof being replaced, so that the statement does not come to rest on itself.
- Taken together, the new proofs of the candidate leave every settled statement settled. Two new proofs that each name the other's statement would leave neither settled, and the check refuses them as well.

Review lets such a new proof take the place of the old one only when it confirms and accepts it. Where review does not, the old proof stays.

A written proof can take the place of a written proof in this way, and of a proof complete in Lean that is not formal. This makes possible a correction that review asks for. In one run a theorem had a written proof that used two lemmas, while its Lean proof ended in a bare `sorry` and named neither of them. Review confirmed the two lemmas and asked that the Lean proof name them, because what a proof names in Lean is what its statement is computed to rest on. The correction is a replacement whose Lean proof names the two lemmas and ends in `sorry`, while the record keeps its written argument. Both lemmas were settled, so the statement stays settled.

The same correction can also show that a settled statement was never properly supported. Where the argument rests on a statement that is not settled, its actual premises cannot keep the statement settled, and the transport check refuses the replacement. The defect does not go away with the refused replacement. Say in the description of your change exactly what the argument rests on and where the record left it out, as the common introduction asks of a doubt about a published proof under "Using information as the research develops", so that review can report a concern. Keeping a statement settled is never a reason to leave a defect unreported.

The runner asks these conditions again when it publishes the candidate, because the canon may have changed in the meantime, and review may have declined a proof on which another new proof of the same candidate rests. A new proof that no longer meets them is not put in place, and its work goes to a new peer together with the review.

### A new proof that rests on theorems the candidate adds

A new proof may name theorems that the candidate itself adds, as a formalizer's proof names its lemmas. Such a theorem has no verdict when the transport check runs, so for a settled statement the check asks what can be decided at that time. Of each added theorem that the new proof names, and of each added theorem that the proof of one of them names in turn, it asks that the theorem has a proof, complete in Lean or written in its record, and that the statements of the canon this proof names are settled, again without counting the proof being replaced. Review then lets the new proof take the place of the old one only when the same assessment confirms and accepts it and each of those theorems. When review holds one of them back or does not confirm it, the added elements are published with their verdicts and the proof the canon has stays. The Lean text of the new proof is then in no publication, and it remains in your `output/replace/`.

Where you judge that review may not accept one of those theorems, the proof can enter instead as a new declaration with `proves` naming the statement it proves, in a module that imports the modules of the added theorems, as the next section describes. Review judges it together with the added theorems, and its Lean text is published whatever their verdicts. The statement it proves becomes settled or formal through the new declaration once that proof is, while the statement's own declaration keeps the proof it has.

### The record, the approach entry and the evidence

A new proof of a declaration of the canon always enters through an entry of `replace`, because the elements review judges are those the candidate adds and those it names there. This holds also where only the written argument changes and the Lean text stays as the canon has it, as when the new argument uses exactly the statements that the Lean proof already names. The file of the entry then holds the declaration as the canon already has it, and the entry is what puts the new proof before review.

A new proof is usually accompanied by two written files. The first is the record of the element, as a replacing record whose `## Proof` part is the new argument, since the record in the canon still describes the old proof. The record can stay as it is only when the new Lean text carries out exactly the argument the record already gives, as in the correction above. The second is an approach entry for the statement that describes the approach this proof takes. Review says, for each proof a candidate would replace, whether the new proof takes the place of the proof the canon has. If it does not, the runner leaves the declaration and its record as they are, together with the files the canon already holds under `evidence/<Name>/` for that declaration, and the approach entry is then where what was tried remains.

A replacement is tied to the proof it was written against, which is the Lean text of the declaration together with the written proof and the `proves` or `refutes` of its record. The preparation records the identity of these for you.

## Another proof of a statement, and a refutation

Sometimes a proof cannot stand where the statement's declaration is, or should not displace the proof that stands there.

- The new proof rests on modules that import the statement's own module, for instance on theory built later on top of the statement by another route. The imports would then form a cycle.
- The statement stands in a module that the root's module imported when the instance was created, and the candidate leaves those modules as they are.
- The replacement would put a proof that is not formal in the place of a formal one, or the import it needs would change other proofs.
- A second derivation of the statement is worth keeping beside the first, because the two rest on different pieces and both are routes the research may complete.

In all these cases the proof enters as a new declaration, in a new module and under a new name, whose statement is the same as that of the existing statement and whose record says so in its header.

```markdown
---
weight: unit
short: unimodality from the diagonal statement
proves: Parking.unimodal
---
```

`proves` names the declaration that carries the statement itself. Lean has to confirm that the two statements are the same proposition, up to the names of bound variables. A statement that is only proved equivalent to another remains a different element. The simplest way to meet this condition is to copy the binders and the type from the source of the existing declaration. The new declaration has a standing of its own, and the statement is settled as soon as one of its proofs is. An organizer can later put the proof under the statement's own name.

Which of the two forms a new proof takes is your judgment of what the research should hold afterwards. A replacement puts the new proof in the place of the old one, which then leaves the library. A declaration with `proves` keeps both proofs in view. Neither form depends on who else is working on the statement.

- A statement whose own declaration has no proof receives its first proof by a replacement.
- A proof that improves on one that review did not accept, or corrects one that review did not confirm, replaces it.
- A simpler or a corrected proof of a statement whose proof is accepted replaces that proof when the research should have the new proof in its place. Where the statement is settled, the conditions of the previous section apply. If review does not let the new proof take the place of the old one, the old proof stays.
- A different route to a statement whose proof is accepted can enter as a declaration with `proves` when both routes should stay in view. The frontier then shows the statement with both proofs.
- A proof that cannot stand in place, for one of the reasons at the start of this section, enters as a declaration with `proves`.

A proof that a statement is false enters in a similar way, as a declaration whose statement is the negation of that statement and whose record has `refutes` with the name of the statement. Lean has to confirm that the new statement is exactly the negation of the whole of the other. For `theorem root (n : Nat) : P n`, whose statement is `∀ n : Nat, P n`, the negation is `¬ ∀ n : Nat, P n`. An equivalent form, such as the existence of a counterexample, is a different statement. State that form as an element of its own where it is the natural one, and derive the negation from it. When a declaration with `refutes` is settled, the statement it names is refuted, with the consequences the common introduction gives under "Seeing what remains: the frontier".

## A statement that supersedes another

Work on a statement sometimes shows that a different statement is the right one. A hypothesis turns out to be unnecessary, the range can be widened, or the conclusion can be strengthened. The new statement enters as a new declaration under a new name, in a new module, with its record. The old element keeps its name and its statement. Its proof is replaced, by a replacement as described above, with a complete Lean proof of one line that derives it from the new statement. Whatever rested on the old element still compiles and now rests, through it, on the new one.

When the old statement is settled, it has to stay settled under the derivation. A statement that is not yet settled cannot take the place of a settled one in this way, because deriving the settled statement from it would make an established result depend on one that is not established. When the derivation can enter therefore depends on the new statement.

- A candidate that adds the new statement without a proof leaves the proof of the old one as it is.
- Once the new statement is settled, the derivation can replace the old proof, in a later candidate of any peer.
- A candidate that adds the new statement with its proof can carry the derivation as well. The section "Replacing a proof" says what the transport check then asks of the new statement, and review puts the derivation in place only when it confirms and accepts the proof of the new statement together with the derivation.

Where the old statement has a formal proof, settled or not, the derivation is formal only when the proof of the new statement is formal as well. Until then the preparation refuses the derivation, as it refuses every replacement that would take a formal proof away. The old proof goes to the history, as with every replacement.

When the new declaration's module imports the module of the old element, the one-line derivation cannot be put in place, for the reason given in the previous section. It then enters as a new declaration with `proves` naming the old statement.

## Written texts

**Records.** A record in the candidate either belongs to a declaration the candidate adds or replaces the record of a declaration of the canon. A replacing record is the complete new text, not a list of edits, and the canon keeps the difference in the element's history. A record can be replaced without an entry of `replace`, for example to correct an explanation or a weight. A record that gives a statement a proof or changes its proof, or that adds, changes or removes `proves` or `refutes` in its header, comes together with an entry of `replace`, as the section on replacing a proof says. These parts decide the element's standing, and review judges only the elements a candidate adds and those it names in `replace`. The preparation therefore refuses such a record for a declaration the candidate does not list there.

**Approach entries.** An entry is at `approaches/<Name>/<id>.md`, and [The written texts of the canon](records.md) gives its format under "Approaches tried". The statement the approach was aimed at is an element of the canon or one the candidate adds, settled or not. An entry stays with its statement after the statement is settled, where the view of the statement and a search of the canon still find it. Where the work was a further proof of a statement, under a name of its own, the entry still goes under the statement's own name, which is where the view of the statement reads it. The transport check refuses an entry under a declaration that is another proof of a statement. An approach that the work carried further replaces its existing entry with the complete new text, under the identifier the entry has. A new entry takes an identifier that no entry of the statement has, and the section "When the canon changes under your candidate" says what happens when another publication takes the same identifier first.

At publication the runner writes beneath each approach entry of the candidate review's commentary on that entry, under the heading `## Review`, unless review judged that no commentary would help its readers. Leave that part out of the text you write, also when you replace an entry that has one. Review reads the earlier commentary with your text and gives the entry its commentary as a whole.

**The understanding so far.** `questions/<question>.md` replaces the understanding text of an existing question, named by its identifier. The role guide of a peer says when a change carries such a text and how it stands to the text it replaces. `commands.canon` with `question <question>` prints the current text. Write the complete text that should stand afterwards, as the present state of understanding, and leave out a part `## Review`, which the runner writes here as it does beneath an approach entry. The text of `q0` is the organizer's, and the transport check refuses it in a peer's candidate.

**Evidence.** Files that a record refers to, such as the code, the input and the output of a computation, go under `evidence/<Name>/`, where `<Name>` follows the name of the element whose record uses them. Refer to such a file in the record by its path from the root of the canon, for example `evidence/Small/root/table.csv`. Every file under `evidence/` enters the canon as it stands, whether or not a record refers to it, so the folder holds those files and nothing that a tool left beside them. Run a computation under `work/`, and before you prepare, copy the files the record refers to or remove what the run left. You need not remove the `__pycache__` folders that Python writes beside the modules it imports, because `commands.prepare` removes them from `output/`. A script among these files is run again long after its session's `work/` is gone, by a later review that examines the element and by sessions that build on its computation. So it names no path into a session folder. Publish the data it reads beside it, and have the record name each library it imports, with its version.

A file of evidence in your candidate takes the place of a file the canon already holds at the same path, and the history keeps nothing of the file it replaced. Two exceptions protect a record that stays as the canon has it. A file in the folder of a declaration whose replacement review declines does not take the place of a file the canon holds there, and neither does a file in the folder of a declaration whose record or proof the publication holds back. Where your candidate leaves the record of an element as it is, as when it brings an approach entry to a statement that has a proof, give a file under that element's folder a name that `canon/evidence/<Name>/` does not hold, so that the record goes on referring to its own files.

**Bibliography.** `bibliography.bib` holds BibTeX entries to add to the canon's bibliography. An entry whose key the bibliography already has is not added again, and the existing entry stays. To cite a source the canon already lists, use its key in the record's `source`. [Literature](literature.md) says what an entry and the record of a cited result should carry.

## Questions and resolutions

A proposed question is an entry of `questions` with exactly three fields. `id` is your peer session ID, a hyphen and a short label of letters, digits, `_` and `-`. The prefix keeps the proposals of concurrent peers apart, and the identifier may not be one that a question already has. `statement` says what is to be understood, and `grounds` says what raises the question and why it matters. Your role guide explains when work has brought a question into view and how exactly it has to be stated. Review decides whether to admit it.

A resolution is an entry of `resolutions`. It asserts that the understanding so far of an existing question now settles what the question asks. It has an `id`, a label of your choosing that consists of letters, digits, `_` and `-`, begins with a letter or a digit and is unique within the candidate, and `question`, the identifier of the question. A candidate with a resolution carries the text that settles the question, as `questions/<question>.md`. When the answer leaves something to be done, the same candidate carries that as well, as statements or as a proposed question, and your role guide explains this. Question `q0`, the root problem as a whole, cannot be resolved this way. The common introduction explains how it is resolved.

## Reports about the descriptions of the canon

A report says that a description of the canon did not lead a session to an element it needed. The reports of a candidate are the file `descriptions/reports.json`, an array with one object for each report. The file is left out when there is nothing to report.

```json
[
  {"description": "<name of a folder or a module>", "element": "<name of an element>", "purpose": "What the session was looking for."}
]
```

A report has exactly these three fields, each nonempty text. `description` is the name of the folder or the module whose description fell short. A folder is named as a Lean name is, as the common introduction says under "Reading the canon". `element` is the name of the element that the session came to by another way. `purpose` says in plain words what the session was looking for when it read that level of the index. Both names have to exist in the canon as it is when you prepare. The report is about a description that sessions are reading now, so it does not name a module or an element that your own candidate adds.

The reports reach the organizers whatever becomes of the candidate.

## When the canon changes under your candidate

Between the preparation of your candidate and its publication, other candidates are published. Nothing they publish takes away a statement your candidate rests on, since no statement is changed in place. But they can replace a text or a proof that your candidate replaces too, or put a text into a place where your candidate puts one. Your version was written without the other one. Put over it, yours would discard work you never read and leave it only in the history, where no session that takes up the statement or the question looks for it.

The preparation therefore records what the canon held at each place your candidate writes. For each record, approach entry and understanding text that a file of your candidate would replace, it records the identity of the text the canon holds. For an approach entry or an understanding text whose place is empty, it records that the place is empty. For each proof your candidate replaces, it records the Lean text of the declaration together with the written proof and the `proves` or `refutes` of its record.

### What the publication does with a conflict

When your candidate's turn comes, the runner compares those places with the canon as it then is. A part of your candidate conflicts where the canon now holds another text or another proof than the one your part was written against, where it holds a text at a place that was empty, or where the declaration whose proof you replace is no longer in the canon. The runner holds that part back, together with what cannot be published without it, and publishes the rest of the candidate with the verdicts of its review. Some parts of a candidate are held back together.

- A new proof and the record of its declaration agree with each other, so the two are held back together, whichever of them conflicts.
- The replacements that your candidate makes in one module file were prepared as one edit of that file, with the imports of all of them, so they are held back together.
- An approach entry on the statement of a held-back proof, or under the declaration of that proof, can describe that proof, so it is held back with it.
- A resolution is held back with the understanding text that settles its question.

Nothing else ties the parts of a candidate together at its publication. The elements your candidate adds stand in modules of their own, whose compile does not read the proofs of the declarations they use. A conflicting record of a declaration whose proof you do not replace is held back by itself, since it changes only the words of that record. What is published needs no second review, because review judged it and nothing changed under it.

Sometimes nothing of the candidate can be published by itself. This happens when another publication has added a module at a path that one of your modules takes, or has declared in another module a name that your candidate declares, so that your modules and everything that rests on them would lose their place. It also happens when nothing would remain once the conflicting parts are held back. The whole candidate is then held back.

What is held back goes to one peer in a pipeline of its own, which receives it as a submission. That peer is given the original candidate, the review that judged it, and for each part held back the candidate's version, the version it was written against and the version the canon holds now, with the reasons. The submission's report and its `reconciliation/conflicts.json` give all of this. Where review also asked for repairs, the same peer receives both, and its work counts as that repair. A reconciliation on its own counts as no repair. In the log of changes, a change that was published in part names what it held back and the pipeline that reconciles it.

If your own work is such a reconciliation, read the three versions that meet at each place held back, which are what the candidate wrote, what it was written against and what the canon holds now. Read as well the publication that brought the current version, which the log and the history of the element name. Then make a candidate on the canon as it now stands that carries what the held-back work established together with what the other publications brought, losing neither. Where the canon now holds the same or more, say so in the description of the change and leave the part out. Where the review found something wrong in a held-back part, correct it as well. Use the elements that were published from the candidate by their names, and do not enter them again. Your candidate is prepared and tied to the versions now in place like any other, and a review of its own judges it, because a verdict on the earlier text does not carry over to a different one.

A conflict is a different matter from a candidate that the canon no longer accepts. Where the candidate does not compile on the canon as it then stands, or a check of the publication refuses it for another reason than a conflict, nothing of it is published. A replacement peer of the same pipeline receives the original work, the earlier peer's work, the reason and the review, and makes the candidate again on the canon as it then is.

### Keeping conflicts few

You cannot see which candidates will be published before yours, but how you write your candidate decides how much of it a conflict can hold back.

- Replace a text only when your contribution needs a change in it. Every text you replace is a place where another publication can meet yours, and a conflict there holds back the parts tied to it.
- Write a replacing text from the version the canon holds when you prepare. Before you prepare for the last time, look in the log of changes for publications made since you read the texts you replace, and read again any of those texts that they changed. Then write yours as the text that carries the present one further.
- Give a new approach entry an identifier that names its approach specifically. Two peers that each call a new entry on the same statement `induction` write to one place. `replaced_texts` in the summary of the preparation, described below, shows when another publication has put an entry there since you read the entries of the statement.

## Preparing the candidate

Before you end, have the candidate applied to the canon and compiled. `commands.prepare` in your `input.json` is the complete argument array for this, and two options can be appended. `--expect-mb <MiB>` gives your estimate of the peak memory of one module compile, as [Lean](lean.md) explains it. `--timeout <seconds>` gives a time after which the command returns while the build goes on. Without `--timeout` the command waits until the build has ended, however long the build stands in the queue behind other compiles, so give it to your shell as [The canon](canon.md) says of a search under "How the answer reaches you". The command is for a peer and for an organizer that writes a change, and it refuses every other role.

The command reads the manifest and the files. It first checks what the sections above ask of the descriptions, which are the line of each new module, the results of its blind descent test and the reports. When something is wrong there, nothing is compiled. The summary then has `"ok": false` and `"build": null`, and its `errors` say which file to write or which command to run. Correct the candidate, run `descent-test` again where a line changed, and prepare again.

The command then applies the candidate to a copy of the current library in your `work/` folder, compiles the result through the Lean broker, extracts the structural index of the modules that changed and of every module that imports one of them, and checks what a machine can decide.

- The library compiles with the candidate applied.
- No statement of an existing declaration changed, and no existing declaration changed other than the ones the manifest replaces. A statement can change although its text did not, as when an import that your change adds has Lean read the same text as another term. The error then says in which ways this happens and what to do.
- No proof that the candidate leaves as it is came to name other declarations, or came to differ in whether it is complete in Lean, through an import that the candidate adds.
- No formal proof is replaced by a proof that is not formal, and no theorem that Lean proves from the allowed axioms before the candidate stops being so proved with it.
- No declaration disappeared.
- Every new element has a record, and every record belongs to an element.
- Each element a peer adds stands in a new module, and no name it adds differs from another name of the canon only in the case of its letters, since the records of two such names would be one file where the file system ignores case.
- No declaration is an `axiom`, whether it is an element or a private declaration beside one, no definition contains `sorry`, and no replacement touches a definition.
- The candidate leaves the file of every module that the root's module imported when the instance was created, directly or through another, as the canon has it. Those modules hold the definitions the root was posed with. A replacement that changes the Lean text of a declaration in one of them, or adds an import to it, is refused before anything is compiled. A new Lean proof of a statement that stands there enters as a separate declaration in a new module, as the section "Another proof of a statement, and a refutation" describes.
- For every record with `proves` or `refutes`, Lean confirmed that the statement is the same as, or the negation of, the statement named.
- For an organizer's change, every declaration that the change rewrites or moves stands as the canon has it now, apart from the references a rearrangement turns. [Organizer output](organizer-output.md) describes this check.

It then writes `output/prepared.json`, which also names under `descriptions` the lines the candidate carries, and prints a summary. The summary gives `ok`, the build's ID, the elements `added` and the proofs `replaced`, the records, the `errors`, for each statement the axioms it depends on, and, when the candidate is in order, under `replaced_texts` the written texts of the candidate that take the place of a text the canon holds.

The exit code says how the command ended.

- 0: the candidate is in order.
- 1: the candidate is not in order. Read `errors`, correct the candidate and run the command again. A compiler error is reported with Lean's own output.
- 124, with `"waiting": true`: the build has not finished within the timeout. The build continues, and running the same command again returns its result.

The command starts a build afresh only when the candidate or the canon has changed in the meantime, or when the build it started before ended without compiling. A compile can end for a reason that is not in your files, such as a Lean process that the system ended or a cancellation.

`added` and `replaced` are exactly the elements review will judge, one verdict each, so read the two lists as a check on your own intention. A declaration you meant to add and do not find there was not picked up as an element, for example because it is private.

Read `replaced_texts` against your intention as well. It names, by their paths in the candidate, the approach entries and the understanding texts that would be put over a text the canon holds as you prepare. A record is not named, since the name of its declaration fixes its place. An approach entry that you wrote under an identifier no entry of the statement had when you read them, or a text that you wrote as the first of its question, stands in that list when another publication has put a text in its place since, and yours would be put over a text you have not read. Read that text, with `view <statement> --approach <key>` or `question <question>`. Then write yours as the text that carries it further, or give an approach entry that describes another approach another identifier, and prepare again.

`prepared.json` is a receipt for the files the command saw. You do not write or edit it, and it is valid only for those files. After any change to the candidate, including a file added or removed, prepare again. The transport check, `commands.check`, refuses a candidate that was not prepared, that changed after it was prepared, or whose preparation reported errors. For a peer it also confirms that the manifest and the written files are well formed, that every new proof of a settled statement keeps the statement settled as the section "Replacing a proof" describes, that approach folders follow the names of elements and understanding files the identifiers of questions, and that the identifiers of proposals carry your session prefix. Neither command judges mathematics.

The transport check also reports a fault until an adversarial examination of your task has ended with a report. [Examinations in a fresh conversation](examinations.md) describes the examination. Commission it once the candidate is substantially complete and prepared, weigh what it finds, and prepare again after every correction you make.

### The compile that extracts the index

`commands.prepare`, and `commands.verify`, with which review compiles a candidate, add one further compile to the build. That compile extracts the entries of the structural index from the compiled modules and appears in the build's summary as the module `DoMathExtract`. It is often the largest compile of the build, and the estimate given with `--expect-mb` is for it. It imports the Lean metaprogramming library, which on Windows is a commit charge of about 2 GB before anything else. Without `--expect-mb` the commands use the instance's `calibration_expect_mb` setting. [Lean](lean.md) explains under "Estimating what a compile will need" how to arrive at an estimate.

## A small candidate

This example shows the form of a candidate on mathematics small enough to read at a glance. The instance's library is `Small`. The canon holds the definition `Small.oddSum`, the sum of the first n odd numbers, and the root `Small.root`, which states that this sum equals n times n and has no proof. An attempt took the root as its objective and found a proof by induction. Its peer writes this candidate:

```text
output/
  change.json
  lean/Small/Step.lean
  replace/root.lean
  records/Small/oddSum_succ.md
  records/Small/root.md
  descriptions/modules/Small/Step.md
  descriptions/purposes.json
  descriptions/tests.json
  approaches/Small/root/induction.md
```

`change.json`:

```json
{
  "title": "The sum of the first n odd numbers by induction",
  "description": "States the passage from n to n + 1 as an element with a complete Lean proof, and gives the root a proof by induction that rests on it. The arithmetic of the inductive step is written in the record and is not yet carried out in Lean.",
  "replace": [{"declaration": "Small.root", "file": "replace/root.lean", "imports": ["Small.Step"]}]
}
```

`lean/Small/Step.lean`, a new module with one new statement and its complete proof:

```lean
module

public import Small.Defs

@[expose] public section

namespace Small

/-- Adding the next odd number. -/
theorem oddSum_succ (n : Nat) : oddSum (n + 1) = oddSum n + (2 * n + 1) := by
  rfl

end Small
```

`replace/root.lean`, the root's declaration with an informal proof that names what it rests on. The statement is the one the canon has:

```lean
/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem root (n : Nat) : oddSum n = n * n := by
  have step := oddSum_succ
  sorry
```

`records/Small/oddSum_succ.md`:

```markdown
---
weight: step
short: next odd number
---
## Description

Passing from n to n + 1 adds the odd number 2n + 1 to the sum of the first n odd numbers.

## Statement

For every natural number $n$, the sum of the first $n + 1$ odd numbers is the sum of the first $n$ plus $2n + 1$.
```

`records/Small/root.md`, which replaces the root's record and now carries the proof:

```markdown
---
weight: unit
short: odd numbers sum to a square
---
## Description

The sum of the first n odd numbers equals n times n.

## Statement

For every natural number $n$, $1 + 3 + \dots + (2n - 1) = n^2$.

## Proof

By induction on $n$. For $n = 0$ the sum is empty and both sides are $0$. Suppose the sum of the first $k$ odd numbers is $k^2$. By `Small.oddSum_succ` the sum of the first $k + 1$ is $k^2 + (2k + 1) = (k + 1)^2$.
```

`descriptions/modules/Small/Step.md`, the line of the new module:

```text
The step from n to n + 1 for the sum of the first n odd numbers: which odd number the next term adds.
```

`descriptions/purposes.json`, the purpose on which that line is tested. `descriptions/tests.json` is written by the `descent-test` command, which is run before the preparation:

```json
[
  {"target": "Small.Step", "purpose": "how the sum of the first odd numbers changes when one more term is added"}
]
```

`approaches/Small/root/induction.md`:

```markdown
---
title: Induction on the number of terms
sessions: <ID of the producing session>, <your session ID>
---
## Idea

Compare the sum for n + 1 with the sum for n.

## Established

`Small.oddSum_succ`

## Where it stops

The work ended at the Lean check of the inductive step, and nothing was shown to stand in its way. The argument is complete on paper. The identity $k^2 + (2k + 1) = (k + 1)^2$ of that step has not been checked in Lean, and checking it is the step that would come next.
```

`commands.prepare` then prints a summary of this kind:

```json
{
  "ok": true,
  "build": "b3f0…",
  "added": ["Small.oddSum_succ"],
  "replaced": ["Small.root"],
  "records": ["Small.oddSum_succ", "Small.root"],
  "errors": [],
  "axioms": {"Small.oddSum_succ": [], "Small.root": ["sorryAx"]},
  "replaced_texts": []
}
```

Review will judge two elements. For `Small.oddSum_succ` it judges the statement and its Lean proof. For `Small.root` it judges the proof in the record, which is the root's first proof and enters with that verdict whatever it is. If both proofs are confirmed and accepted, the root is settled, and the approach entry stays with it. The root is not yet formal, because its Lean proof ends in `sorry`. The only premise, `Small.oddSum_succ`, already has a formal proof. The runner therefore assigns a formalizer to `Small.root`.
