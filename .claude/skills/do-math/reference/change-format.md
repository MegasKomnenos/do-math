# The candidate change

A candidate change, called a candidate for short, is the change to the canon that a session proposes. The common introduction describes it under "Turning a session's work into the canon".

This guide gives the form of a candidate. The formats of a record, of an approach entry and of an understanding text are in [The written texts of the canon](records.md), and the conventions of the Lean files are in [The canon](canon.md). An organizer writes a candidate of a restricted kind, which [Organizer output](organizer-output.md) describes.

## What a candidate can do

The common introduction states the rule on which publication rests: the statement of an element is never changed in place. A candidate is accordingly made of additions and of replacements that leave every statement as it is.

- It **adds elements**: new modules of the library, a record for every declaration in them, and for each new module its **line**, the description under which the index of the canon shows the module.
- It **replaces the proof** of a statement of the canon, leaving the name and the statement as they are. Giving a first proof to a statement that stands without one is a replacement in this sense: what is replaced is the body `by sorry`.
- It **replaces written texts**: the record of an element, an approach entry, the understanding so far of a question. It also adds new approach entries.
- It **proposes** questions, and resolutions of existing questions.
- It adds files of evidence and entries of the bibliography.
- It **reports** a description of the canon that did not lead a session to an element.

A candidate cannot change the statement of an existing declaration, change an existing definition, remove a declaration, or add a declaration to an existing file. A statement that should read differently enters as a new declaration under a new name, as the section on superseding statements below describes. A definition that should be different enters as a new definition, together with a statement of how the two are related.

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

The folders mirror the canon, so a file's place in the candidate is its place in the canon after publication. Of the files you write, only `change.json` is always present; a candidate that adds understanding and no Lean has no `lean/` folder. The folder may not contain filesystem links. Keep your working notes in `work/`, since `output/` is what gets frozen and judged.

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

`title` and `description` are required and nonempty. The description says what the change contributes to the research and where its limits are; the log of published changes shows it beside review's assessment. `replace`, `questions` and `resolutions` are arrays and may be omitted when empty. Any other key is rejected, except `retire`, which only the change of an organizer carries and [Organizer output](organizer-output.md) describes.

## New elements

A new module is a file under `lean/`, at the path its module name gives: `lean/Small/Step.lean` is the module `Small.Step`. The module is written by the Lean conventions of [The canon](canon.md).

Every declaration a new module adds needs a record at `records/<Name>.md`, in the record format of [The written texts of the canon](records.md).

## The line of each new module

Every module the candidate adds needs its line at `descriptions/modules/<Module>.md`, where the path follows the name of the module: the line of `Small.Step`, whose file is `lean/Small/Step.lean`, is `descriptions/modules/Small/Step.md`. [The written texts of the canon](records.md) gives the form of the text, the standard it is written to and how it is written, under "The module line and the folder description".

A peer's candidate carries the line of each module it adds and no other description. The line of a module that already stands in the canon and the description of a folder are the organizer's to write, also where a module of yours opens a folder that the canon did not have: that folder has no description until an organizer writes one, and the canon command `index --due` lists it for the organizer.

## The blind descent test

Each line is put through the blind descent test before the candidate is prepared; [The written texts of the canon](records.md) says what the test is and what makes a purpose a fair one. You write the purposes, and a command has a reader take the test and writes the receipt.

The purposes are in `descriptions/purposes.json`: a nonempty array of objects with exactly the keys `target`, the name of the module whose line is tested, and `purpose`, what a session is looking for, in plain words. Give each line at least one purpose.

```json
[
  {"target": "Small.Step", "purpose": "how the sum of the first odd numbers changes when one more term is added"}
]
```

The test is the command `descent-test` of `commands.canon`, with your session folder and nothing else. The command waits for the result, as a search does, so give it to your shell as [The canon](canon.md) says of a search under "How the answer reaches you":

```text
python <canon tool> descent-test <session folder>
```

For each target the command takes the level in which the module stands: the folders and the modules directly inside the folder that holds it, or the top of the library for a module directly under the library. The level is the canon's as it is now, with the modules your candidate adds standing in it under the lines you wrote. The reader is one light session without tools for each level, which is given that level and the purposes that belong to that level. The reader runs under `settings.search` of the instance, as a search does, and [The canon](canon.md) says under "Searching the canon by meaning" what a light session is.

The command prints what the reader did and writes the receipt, `descriptions/tests.json`:

```text
Blind descent test · revision 1 · reader claude/<model> at <effort> effort

Passed (1)
- Small.Step at the level Small — purpose: how the sum of the first odd numbers changes when one more term is added — the reader opened: Small.Step and Small.Defs

1 purpose: 1 passed, 0 failed, 0 not tested.
The receipt is <session folder>\output\descriptions\tests.json.
```

A purpose that failed stands under `Failed`, with the items the reader opened instead, or `nothing`. Rewrite the line, or the purpose where the purpose was not a fair one, and run the command again. The command waits until the test has ended; when your shell has returned before that, the same command, given again, waits on the same test and prints its result. It exits with 0 when no purpose failed and with 1 when one did, or on an error, which it prints as a JSON object with the key `error`.

The reader can be out of reach: the provider can refuse the light session, for instance at a usage limit, or the call can fail. The command then records each purpose of that level as not tested, with the reason, under `Not tested, recorded as unavailable`, and exits with 0. The same command, given again, has the test taken for those purposes, which is worth one more try where the cause may have passed. A record of this kind satisfies the preparation as it stands, so your work is not held up by the reader. The line is then published as not tested, and `index --due` lists it for the organizer, who has it tested.

Where a level holds a folder and a module of the same name, the reader is shown them as two items, with `(folder)` or `(module)` after the name, and each description is judged by its own item: the line of the module passes when the reader names the module. A `target` can say which of the two it means in the same way, as `Small.Sums (module)`.

You do not write or edit `tests.json`. It names, under `work`, the test that produced it, and the preparation counts it only as the receipt of a test that this session had taken, with the results that test gave. It records with each result which text was tested, as a hash of the line and not the line itself, so a result counts only for the line as it then read: after any change to a line, run `descent-test` again and then prepare again. Neither `purposes.json` nor `tests.json` enters the canon.

## Replacing a proof

A replacement is an entry of `replace` and a file.

- `declaration` is the full name of the declaration.
- `file` is the path, inside the candidate, of a file that holds the whole declaration as it should stand: the doc comment, any attributes, and `theorem <name> <statement> := <proof>`. It holds this one declaration and not the module around it. The runner puts the text where the declaration stands in its module, so write the name as that module writes it, inside the namespace that is open there.
- `imports` lists modules to add to the header of the declaration's module, for the case where the new proof names statements from modules that module does not yet import. It may be omitted.

Four conditions hold for a replacement.

- The statement is unchanged, down to the names of its bound variables. The check compares the term that Lean elaborates the statement to, and not the statement as Lean prints it, so start from the text that `view <element> --part source` gives and change the proof only.
- The declaration is a theorem; a definition is never replaced.
- Your pipeline holds a section on the statement, the whole of it or a part, registered by the producing session or by you through the element's lease. A settled statement can no longer be taken, and the section on superseding statements below says when its proof can be replaced without one.
- The added imports create no cycle: a module that imports the declaration's own module, directly or through others, cannot be imported by it.

Where a statement is settled, or formal, through one proof alone, a replacement of that proof has to leave it so, since a settled statement rests only on settled statements. The same holds for each of several such proofs when one candidate replaces all of them, since none of them then keeps the statement settled for the others. The transport check therefore sets three conditions on every such replacement, also when the candidate's pipeline holds a section on the statement, as the pipeline of a formalizer does.

- The new proof is complete in Lean.
- Every statement of the canon it names is settled without counting the proof being replaced, so that the statement does not come to rest on itself.
- Where the old proof made the statement formal, the new proof is formal as well.

`commands.prepare` does not test these conditions, so a replacement that fails one is prepared without an error and refused only by the transport check.

The new proof in such a replacement may also name theorems that the candidate itself adds, as a formalizer's proof names its lemmas. Such a theorem has no verdict when the check runs, and two things stand in for one. The check asks of each added theorem that the new proof names, and of each added theorem which the proof of one of them names in turn, that it has a proof, complete in Lean or written in its record, and that the statements of the canon this proof names are settled, again without counting the proof being replaced. And review lets the new proof take the place of the old one only when the same assessment confirms and accepts it and each of those theorems. When review holds one of them back or does not confirm it, the added elements are published with their verdicts and the proof the canon has stays; the Lean text of the new proof is then in no publication and remains in your `output/replace/`.

Where you judge that review may not accept one of those theorems, the proof can enter as a new declaration with `proves` naming the statement it proves, as the next section describes, in a module that imports the modules of the added theorems. Review judges it together with the added theorems, its Lean text is published whatever their verdicts, and the statement it proves is formal through the new declaration once that proof is settled and formal, while the statement's own declaration keeps the proof it has.

The transport check also takes the new proofs of a candidate together. It computes what would be settled with all of them in place, each proof the candidate brings counted as accepted, and refuses the candidate when a settled statement whose proof it replaces would then not be settled. That happens, for instance, where two new proofs each name the other's statement, or where both proofs of one statement come to name a statement that is settled only through it. A further proof of such a statement that the same candidate adds as a declaration with `proves`, as the next section describes, counts in that computation and can keep the statement settled. `commands.prepare` does not test this condition either.

A new proof of a declaration of the canon always enters through an entry of `replace`, because the elements review judges are those the candidate adds and those it names there. This holds also for an argument that names no statement of the canon: the declaration's text is then the one the canon already has, and the entry is what puts the new proof before review.

A new proof is usually accompanied by two written files. The first is the record of the element, as a replacing record whose `## Proof` part is the new argument; the record in the canon still describes the old proof. The second is an approach entry for the statement that describes the approach this proof takes. Review says, for each proof a candidate would replace, whether the new proof takes the place of the proof the canon has; if it does not, the runner leaves the declaration and its record as they are, together with the files the canon already holds under `evidence/<Name>/` for that declaration, and the approach entry is then where what was tried remains.

Two sessions can hold parts of one statement, and both may bring a new proof of it. A replacement is therefore tied to the text of the proof it was written against; the preparation records that text's identity for you. If another publication replaces the proof before your candidate's turn comes, the runner does not put your proof over the other one. A candidate that would do so is not published, and a replacement peer makes it again on the canon as it then is.

## Another proof of a statement, and a refutation

Sometimes a proof cannot stand where the statement's declaration is. The new proof may rest on modules that import the statement's own module, for instance theory built later on top of the statement by another route, and the imports would then form a cycle. And sometimes a second derivation of a statement is worth keeping beside the first, because the two rest on different pieces and both are routes the research may complete. In both cases the proof enters as a new declaration, in a new module and under a new name, whose statement is the same as that of the existing statement and whose record says so in its header:

```markdown
---
weight: unit
short: unimodality from the diagonal statement
proves: Parking.unimodal
---
```

`proves` names the declaration that carries the statement itself. Lean has to confirm that the two statements are the same proposition, up to the names of bound variables. A statement that is only proved equivalent to another remains a different element. The simplest way to meet this is to copy the binders and the type from the source of the existing declaration. The new declaration has a standing of its own, and the statement is settled as soon as one of its proofs is. A section registered on any declaration of the statement is held under the statement's own declaration, and an organizer can later put the proof under the statement's own name.

Which of the two forms a proof takes follows from the state of the statement and from whether your pipeline holds a section on it. Adding a declaration with `proves` requires no section; only a replacement does.

- A statement whose own declaration has no proof receives its first proof by a replacement.
- A proof that improves on one that is not accepted replaces it.
- A statement that is settled cannot be taken on through its lease, so a further proof of it, whether a simpler one or a different route, enters as a declaration with `proves`.
- A different route to a statement whose own proof is accepted and not yet settled can enter as a declaration with `proves` as well, when both routes should stay in view: the frontier then shows the statement with both proofs.
- A proof of a statement that another pipeline holds, and on which your own pipeline holds no section, enters as a declaration with `proves`, whatever proof the statement's own declaration has.

A proof that a statement is false enters in a similar way, as a declaration whose statement is the negation of that statement and whose record has `refutes` with the name of the statement. Lean has to confirm that the new statement is exactly the negation of the whole of the other: for `theorem root (n : Nat) : P n`, whose statement is `∀ n : Nat, P n`, it is `¬ ∀ n : Nat, P n`. An equivalent form, such as the existence of a counterexample, is a different statement. State that form as an element of its own where it is the natural one, and derive the negation from it. When a declaration with `refutes` is settled, the statement it names is refuted, with the consequences the common introduction gives under "Seeing what remains: the frontier".

## A statement that supersedes another

Work on a statement sometimes shows that a different statement is the right one: a hypothesis turns out to be unnecessary, the range can be widened, the conclusion can be strengthened. The new statement enters as a new declaration under a new name, in a new module, with its record. The old element keeps its name and its statement. Its proof is replaced, by a replacement as described above, with a complete Lean proof of one line that derives it from the new statement. Whatever rested on the old element still compiles and now rests, through it, on the new one.

When the old statement is settled, it has to stay settled under the derivation. A statement that is not yet settled is not a better statement than a settled one: deriving the settled statement from it would make an established result depend on one that is not established. When the derivation can enter therefore depends on the new statement:

- A candidate that adds the new statement without a proof leaves the proof of the old one as it is.
- Once the new statement is settled, the derivation can replace the old proof, in a later candidate of any peer.
- A candidate that adds the new statement with its proof can carry the derivation as well: the section on replacing a proof says what the transport check then asks of the new statement, and review puts the derivation in place only when it confirms and accepts the proof of the new statement together with the derivation.

No section is needed for the replacement in either of the last two cases, since a settled statement can no longer be taken. The transport check accepts it when the old statement stays settled under the new proof, by the conditions that the section on replacing a proof gives. Review then confirms and accepts the derivation, or leaves the old proof in place. The old proof goes to the history, as with every replacement.

When the new declaration's module imports the module of the old element, the one-line derivation cannot be put in place for the reason given in the previous section. It then enters as a new declaration with `proves` naming the old statement.

## Written texts

**Records.** A record in the candidate either belongs to a declaration the candidate adds or replaces the record of a declaration of the canon. A replacing record is the complete new text, not a list of edits; the canon keeps the difference in the element's history. A record can be replaced without an entry of `replace`, for example to correct an explanation or a weight, and this requires no section. A record that gives a statement a proof or changes its proof, or that adds, changes or removes `proves` or `refutes` in its header, comes together with an entry of `replace`, as the section on replacing a proof says. These parts decide the element's standing, and review judges only the elements a candidate adds and those it names in `replace`, so the preparation refuses such a record for a declaration the candidate does not list there.

**Approach entries.** An entry is at `approaches/<Name>/<id>.md`; [The written texts of the canon](records.md) gives its format under "Approaches tried". The statement the approach was aimed at is an element of the canon or one the candidate adds. Where the work was a further proof of a statement, under a name of its own, the entry still goes under the statement's own name, which is where the view of the statement reads it; the transport check refuses an entry under a declaration of the canon that is another proof of a statement. An approach that the work carried further replaces its existing entry with the complete new text. Leave out the `## Review` part of the entry you are replacing, since the runner writes that part at publication.

**The understanding so far.** `questions/<question>.md` replaces the understanding text of an existing question, named by its identifier. The peer of an exploration writes it for the question the exploration held, which the assignment names, and a peer to which a review submitted the text corrects it. `commands.canon` with `question <question>` prints the current text. Write the complete text that should stand afterwards, as the present state of understanding; your role guide says how it stands to the text it replaces, and [The account of the problem as a whole](q0-account.md) gives the fixed room that the text of `q0` has.

**A text that replaces one of the canon.** A record, an approach entry and an understanding text are each tied to what the canon held in their place when you prepared, as a new proof is tied to the proof it was written against: the preparation records the identity of each text of the canon that a file of your candidate would replace, and of an approach entry and an understanding text that find their place empty it records that. If another publication replaces such a text before your candidate's turn comes, or puts a text into a place that was empty, the runner does not put your text over the other one: the candidate takes the path of one that cannot be applied, and a replacement peer makes it again on the canon as it then is. Where the place was empty, that peer reads the text that came to stand there and carries it further in its own or, for an approach entry that describes another approach, enters its entry under another identifier.

**Evidence.** Files that a record refers to, such as the code, the input and the output of a computation, go under `evidence/<Name>/`, where `<Name>` follows the name of the element whose record uses them. Refer to such a file in the record by its path from the root of the canon, for example `evidence/Small/root/table.csv`. Every file under `evidence/` enters the canon as it stands, whether or not a record refers to it, so the folder holds those files and nothing that a tool left beside them. Run a computation under `work/` and copy the files the record refers to, or remove what the run left, before you prepare. You need not remove the `__pycache__` folders that Python writes beside the modules it imports: `commands.prepare` removes them from `output/`.

A file of evidence in your candidate takes the place of a file the canon already holds at the same path, unless it stands in the folder of a declaration whose replacement review declines, and the history keeps nothing of the file it replaced. So where your candidate leaves the record of an element as it is, as when it brings an approach entry to a statement that has a proof, give a file under that element's folder a name that `canon/evidence/<Name>/` does not hold, and the record goes on referring to its own files.

**Bibliography.** `bibliography.bib` holds BibTeX entries to add to the canon's bibliography. An entry whose key the bibliography already has is not added again, and the existing entry stays; to cite a source the canon already lists, use its key in the record's `source`. [Literature](literature.md) says what an entry and the record of a cited result should carry.

## Questions and resolutions

A proposed question is an entry of `questions` with exactly three fields. `id` is your peer session ID, a hyphen and a short label of letters, digits, `_` and `-`; the prefix keeps the proposals of concurrent peers apart, and the identifier may not be one that a question already has. `statement` says what is to be understood, and `grounds` says what raises the question and why it matters. Your role guide explains when work has brought a question into view and how exactly it has to be stated; review decides whether to admit it.

A resolution is an entry of `resolutions`. It asserts that the understanding so far of an existing question now settles what the question asks. It has an `id`, a label of your choosing that consists of letters, digits, `_` and `-`, begins with a letter or a digit and is unique within the candidate, and `question`, the identifier of the question. A candidate with a resolution carries the text that settles the question, as `questions/<question>.md`. When the answer leaves something to be done, the same candidate carries that as well, as statements or as a proposed question; your role guide explains this. Question `q0`, the root problem as a whole, cannot be resolved this way; the common introduction explains how it is resolved.

## Reports about the descriptions of the canon

A report says that a description of the canon did not lead a session to an element it needed. The reports of a candidate are the file `descriptions/reports.json`, an array with one object for each report. The file is left out when there is nothing to report.

```json
[
  {"description": "<name of a folder or a module>", "element": "<name of an element>", "purpose": "What the session was looking for."}
]
```

A report has exactly these three fields, each nonempty text. `description` is the name of the folder or the module whose description fell short; a folder is named like a Lean name, as [The canon](canon.md) says under "Where the canon is". `element` is the name of the element that the session came to by another way. `purpose` says in plain words what the session was looking for when it read that level of the index. Both names have to exist in the canon as it is when you prepare: the report is about a description that sessions are reading now, so it does not name a module or an element that your own candidate adds.

The runner carries the reports to the organizers when the change is published, when review excludes the candidate, and when review accepts it and the runner then cannot publish it on the canon as the canon has become, so that the work goes to a new peer. A report therefore does not depend on what review decides about the rest of the candidate. From then on `index --due` lists each report for the organizer, who reads it as a finding about the level at which the session was not led on and rewrites the description there.

## Preparing the candidate

Before you end, have the candidate applied to the canon and compiled. `commands.prepare` in your `input.json` is the complete argument array for this; two options can be appended, `--expect-mb <MiB>`, your estimate of the peak memory of one module compile as [Lean](lean.md) explains it, and `--timeout <seconds>`, after which the command returns while the build goes on. Without `--timeout` the command waits until the build has ended, however long the build stands in the queue behind other compiles, so give it to your shell as [The canon](canon.md) says of a search under "How the answer reaches you". The command is for a peer and for an organizer that writes a change, and it refuses every other role.

The command reads the manifest and the files. It first checks the descriptions, from the files of the candidate and the canon alone:

- every module the candidate adds has its line, and a peer's candidate carries no line of another module and no description of a folder;
- every line has, in `descriptions/tests.json`, the result of a blind descent test on at least one purpose, taken on the text the line has now by the `descent-test` command of this session, and every such result either passed or records that the reader was out of reach;
- every report in `descriptions/reports.json` names a folder or a module of the canon and an element of the canon.

When one of these fails, nothing is compiled: the summary has `"ok": false` and `"build": null`, and its `errors` say which file to write or which command to run. Correct the candidate, run `descent-test` again where a line changed, and prepare again.

The command then applies the candidate to a copy of the current library in your `work/` folder, compiles the result through the Lean broker, extracts the structural index of the modules that changed and of every module that imports one of them, and checks what a machine can decide:

- the library compiles with the candidate applied;
- no statement of an existing declaration changed, and no existing declaration changed other than the ones the manifest replaces. A statement can change although its text did not: "A statement that changes although its text did not" below says how that happens and what to do then;
- no declaration disappeared;
- every declaration the candidate adds has a record, and every record belongs to a declaration;
- every declaration the candidate adds stands in a new module, and no name it adds differs from another name of the canon only in the case of its letters, since the records of two such names would be one file where the file system ignores case;
- no declaration is an `axiom`, whether it is an element or a private declaration beside one, no definition contains `sorry`, and no replacement touches a definition;
- the candidate leaves the file of every module that the root's module imported when the instance was created, directly or through another, as the canon has it. Those modules hold the definitions the root was posed with. A replacement that changes the Lean text of a declaration in one of them, or adds an import to it, is refused before anything is compiled; a new Lean proof of a statement that stands there enters as a separate declaration in a new module, as the section "Another proof of a statement, and a refutation" describes;
- for every record with `proves` or `refutes`, Lean confirmed that the statement is the same as, or the negation of, the statement named.

It then writes `output/prepared.json`, which also names under `descriptions` the lines the candidate carries, and prints a summary: `ok`, the build's ID, the elements `added` and the proofs `replaced`, the records, the `errors`, for each statement the axioms it depends on, and, when the candidate is in order, under `replaced_texts` the written texts of the candidate that take the place of a text the canon holds.

The exit code says how the command ended:

- 0: the candidate is in order.
- 1: the candidate is not in order. Read `errors`, correct the candidate and run the command again. A compiler error is reported with Lean's own output.
- 124, with `"waiting": true`: the build has not finished within the timeout. The build continues, and running the same command again returns its result.

The command starts a build afresh only when the candidate or the canon has changed in the meantime, or when the build it started before ended without compiling: a compile can end for a reason that is not in your files, such as a Lean process that the system ended or a cancellation.

`added` and `replaced` are exactly the elements review will judge, one verdict each, so read the two lists as a check on your own intention. A declaration you meant to add and do not find there was not picked up as an element, for example because it is private.

Read `replaced_texts` against your intention as well. It names, by their paths in the candidate, the approach entries and the understanding texts that would be put over a text the canon holds as you prepare; a record is not named, since the name of its declaration fixes its place. An approach entry that you wrote under an identifier no entry of the statement had when you read them, or a text that you wrote as the first of its question, stands in that list when another publication has put a text in its place since, and yours would be put over a text you have not read. Read that text, with `view <statement> --approach <key>` or `question <question>`, and write yours as the text that carries it further, or give an approach entry that describes another approach another identifier; then prepare again.

`prepared.json` is a receipt for the files the command saw. You do not write or edit it, and it is valid only for those files: after any change to the candidate, including a file added or removed, prepare again. The transport check, `commands.check`, refuses a candidate that was not prepared, that changed after it was prepared, or whose preparation reported errors. For a peer it also confirms that the manifest and the written files are well formed, that every replaced declaration whose statement is not settled is one your pipeline holds a section on, that approach folders follow the names of elements and understanding files the identifiers of questions, and that the identifiers of proposals carry your session prefix. Neither command judges mathematics.

### A statement that changes although its text did not

The preparation checks that no statement of an existing declaration changed. A statement can change although its text did not, in two ways. Lean reads a declaration in the environment its module imports, so when your change enlarges what an existing module imports, directly or through a module it imports, Lean can turn the same text into another term. An added Mathlib import has made `C ^ k` on natural numbers elaborate through `Monoid.npow`, with the text and the printed form of the statement unchanged.

The second way needs no import. Where the text of a statement leaves a binder without a name, as in `[Field K]` or in the `_` of `fun _ => 1`, Lean gives the binder a name made from the module and from the place of the declaration in its file, and the check takes the names of the binders as part of the statement. Such a statement differs once its declaration stands in another module, and the same text at another place of one file differs as well, so a change of the text before the declaration, such as a proof you replace there, can change it.

The check compares the terms and cannot say whether the meaning differs; in the case of the import it did not, and the name of a binder never changes it. It reports such a statement by name, in the module that changed and in every module that imports it.

The remedy is to leave the existing module as it is, its imports and the text before the declaration: put what the new proof needs into a new module and enter the proof there as a separate declaration, as the section "Another proof of a statement, and a refutation" describes, or declare an instance or a notation of your own `local` or `scoped`. An organizer leaves a declaration that has such a binder in the module where it stands.

### The builds that `commands.prepare` and `commands.verify` make

Review compiles a candidate with `commands.verify`, which [Review output](review-output.md) describes, and the two commands build in the same way apart from which modules they compile. Each applies the candidate to a fresh copy of the canon as it is at that moment and, when the candidate changes any Lean source, queues one build through the broker. The build waits in the same queue and counts against the same budgets as your other compiles. `commands.prepare` builds every module of the canon with the candidate applied. `commands.verify` builds the modules the candidate changed, with fresh targets, so the reviewing session compiles them itself and takes from the cache only what they import. Both add one further compile to the build, which extracts the entries of the structural index from the compiled modules and appears in the build's summary as the module `DoMathExtract`.

That compile is often the largest compile of the build, which is the one the estimate given with `--expect-mb` is for. It imports the Lean metaprogramming library, which on Windows is a commit charge of about 2 GB before anything else. Without `--expect-mb` the commands use the instance's `calibration_expect_mb` setting. [Lean](lean.md) explains under "Estimating what a compile will need" how to arrive at an estimate.

## A small candidate

This example shows the form of a candidate on mathematics small enough to read at a glance. The instance's library is `Small`. The canon holds the definition `Small.oddSum`, the sum of the first n odd numbers, and the root `Small.root`, which states that this sum equals n times n and has no proof. An attempt registered the whole root and found a proof by induction. Its peer writes this candidate:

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

The work ended at the Lean check of the inductive step, and nothing was shown to stand in its way. The argument is complete on paper; the identity $k^2 + (2k + 1) = (k + 1)^2$ of that step has not been checked in Lean, and checking it is the step that would come next.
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

Review will judge two elements. For `Small.oddSum_succ` it judges the statement and its Lean proof. For `Small.root` it judges the proof in the record, which is the root's first proof and enters with that verdict whatever it is. If both proofs are confirmed and accepted, the root is settled. It is not yet formal, because its Lean proof ends in `sorry`, and since the one statement its proof names has a formal proof, a formalizer is launched for it.

## After your session

When your session has ended the candidate is frozen: nothing in it changes during review, which writes its assessment in its own folder. At publication the runner runs the same checks as the preparation, on the canon as it then is and without the replacements that review declined. It asks nothing of the descriptions then. It writes the line of each module that exists after the change into `canon/descriptions/modules/`, and the summary of the descriptions records with the line the revision of the canon against which the candidate was prepared and whether a blind descent test of the line passed. What happens when the candidate cannot be applied or does not build is described in the common introduction under "Turning a session's work into the canon".
