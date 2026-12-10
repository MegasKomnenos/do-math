# The canon: reading it and writing in it

The common introduction explains what the canon is. This guide gives what every session needs in order to work with it.

The formats of the written files, namely the record, the approach entry, the understanding text, the line of a module and the description of a folder, and the criteria for the weight of an element are in [The written texts of the canon](records.md).

## Where the canon is

The canon is the folder `canon/` of the instance folder, whose path is the `instance` value of your `input.json`.

```text
canon/
  lean/                       the module root of the library; every module is under <Library>/
  records/<Name>.md           the record of a declaration
  descriptions/modules/<Module>.md   the line of a module
  descriptions/folders/<Folder>.md   the description of a folder
  approaches/<Name>/<id>.md   the approaches tried on a statement that is not settled
  questions/<question>.md     the understanding so far of a question
  evidence/<Name>/...         files a record refers to, such as code, data and outputs of a computation
  history/<Name>/...          what replacements left behind, and the approaches set aside when the statement was settled
  history/questions/<question>/...   the earlier texts of a question's understanding
  history/descriptions/...    what the replacement or the removal of a description left behind
  bibliography.bib            the sources of the results taken from the literature
  index.json                  the structural index
  records.json                a summary of the record headers
  descriptions.json           a summary of the descriptions
```

`<Name>` is a path that follows the name of the declaration: the declaration `Parking.Columns.dq_col` has the record `records/Parking/Columns/dq_col.md`. A component of a name that Windows cannot hold as a file name is encoded: a reserved device name such as `Aux` gets a trailing `%`, and a forbidden character becomes `%` followed by its two-digit hexadecimal code.

`<Module>` and `<Folder>` follow the name of the module or the folder, one path component for each part of the name. A folder is a directory under `lean/<Library>/` that holds modules, directly or in folders inside it, and its name is the path written as a Lean name: `lean/Parking/Columns/` is the folder `Parking.Columns`, its description is `descriptions/folders/Parking/Columns.md`, and the line of its module `Parking.Columns.Basic` is `descriptions/modules/Parking/Columns/Basic.md`. No Lean file carries a description, so a description can be written or replaced without anything being compiled.

Four derived views are in the folder `knowledge/` of the instance: `frontier.md`, the frontier followed by the concerns not yet cleared and the questions; `folders.md`, the folder level of the index of the canon, which is the text the command `index` prints; `index.md`, the self-description of every record in the order of the Lean structure, each with its current standing, with the line of each module under the module's heading; and `board.md`, the work underway. The runner renders them.

The folder also holds `state.json`, the same state in structured form, and the published judgments: `changes/<id>/` holds one published change with review's assessment and feedback, `reviews/<id>/` a comprehensive review, `organizations/<id>/` an organizer's output, `questions/<id>/` questions the operator placed, and `descriptions/<id>/` the record of descriptions the operator published.

Your starting context carries the frontier, the folder level and the board as they stood at your launch. The `frontier` and `index` commands below return the frontier and the folder level as they are now, the files can be read at any time, and `commands.updates`, which [Tools and working files](tools.md) describes, returns the current board, the questions and the concerns.

You read all of these files and write none of them. The commands below are the way to read the canon, because a view joins what Lean knows of an element with what its record says and a descent or a traversal returns the whole of what its rule selects. A session changes the canon only through a candidate, which a peer or an organizer assembles in its own `output/` and the runner applies at publication. `index.json`, `records.json` and `descriptions.json` are made by machine, each at the publications that change what it is made from. The history is kept apart from the other folders so that a text search of `records/` or `lean/` returns the canon as it is and not the texts that were replaced.

## Elements

In the views an element has one of four kinds. A `theorem` is a statement, and only statements have a standing. A `def`, an `opaque` and an `inductive` are definitions; a `structure` is shown as an `inductive`, and an `abbrev` or an `instance` as a `def`. An instance needs a record like any other definition, so give it a name of your choosing instead of leaving Lean to generate one.

Some declarations of the library are not elements and need no record: a declaration marked `private`, and everything Lean generates for a declaration an author wrote, such as the fields and the constructor of a structure, the constructors of an inductive type, equation lemmas and auxiliary proofs. What they use counts as used by the element they belong to, so a proof that reaches a statement through a private helper is recorded as resting on that statement.

## Lean conventions of the canon's files

Every file of the library follows one form.

```lean
module

public import Tri.Defs

@[expose] public section

namespace Tri

/-- Twice the n-th triangular number is n (n + 1). -/
theorem two_mul_tri (n : Nat) : 2 * tri n = n * (n + 1) := by
  have step := tri_succ n
  sorry

end Tri
```

The file begins with `module`: the library is written in Lean's module system. In a module the statement of a theorem is part of what an importing file reads, and its proof is not. This is what allows a proof to be replaced later while the files that import the module are, in the favourable case, not compiled again. Imports are written `public import`, so that a file importing yours also sees what your statements refer to. The declarations stand under `@[expose] public section`, which makes them visible to importing files and lets those files unfold the bodies of your definitions.

All modules of an instance are under one top-level name, the library, which `instance.json` in the instance folder gives; the file `lean/Tri/Closed.lean` is the module `Tri.Closed`. The operator placed the definitions of the root's objects in one module, or in several, and the statement of the root in a module of its own that imports them. Later modules import the definitions and not the root, so a later proof of the root can import them without a cycle.

A new element is added in a new module file. No existing file is edited to add a declaration, and a candidate whose new module has a path that already exists in the canon is refused. One new module may hold several declarations.

The folder you choose for a module is where the index of the canon files it. A session that descends through the index opens a folder for what the folder's description says lies there, so choose the folder by the part of the mathematics the module belongs to, where a reader of the library would look for it; `index` prints the folders with their descriptions. Where your work opens a part of the mathematics that has objects of its own and will hold several modules, a folder of its own is the place for them, inside the folder the part belongs to, or directly under the library where it belongs to none of the folders there; the organizer then writes its description.

Lean rejects a second declaration of a name, and of two candidates that introduce the same name, or a module at the same path, only the first can be published as it is. Two sessions at work on the same part of the mathematics can each choose the same word for it, so give a declaration a name that says what it states, as Mathlib does, name the file of a module after what its declarations establish and not after the topic alone, and avoid names such as `aux` or `lemma1` that another session is likely to choose as well.

A statement is a `theorem`, and its body takes one of three forms.

- A statement without a proof has the body `by sorry`.
- An informal proof names in Lean what it rests on and ends in `sorry`, as in the example above. Each statement the argument uses is named in a line of the plain form `have h := name arguments`, with the arguments given where the argument applies the statement to particular objects. Lean rejects a name that does not exist and arguments that do not fit, and the structural index reads these names as what the proof rests on. Use this plain form and no tactic of your own that wraps it: a wrapper written for the purpose lost the references when Lean simplified the proof term. The argument itself is the `## Proof` part of the record.
- A complete proof is any Lean proof without `sorry`. It may depend only on the axioms the instance allows; [Lean](lean.md) explains which those are and how review checks them.

Whichever form a proof takes, name in it the statements the argument uses, and those only. A statement that the argument uses and the Lean proof does not name is invisible to everyone who later asks what the result rests on, and a statement that is named and not used makes the result depend on it for nothing. Where a statement has several proofs under several declarations, it does not matter for whether your result is settled which of them you name, since a statement is settled as soon as one of its proofs is. It does matter for whether your proof is formal: a declaration whose own Lean proof ends in `sorry` brings `sorryAx` into every proof that names it, although its statement may have a formal proof under another declaration.

Three things are refused. An `axiom` declaration is refused: what you want to assume is stated as a `theorem` whose proof is left open, and the frontier then shows it as work that remains. A definition whose body contains `sorry` is refused, because every statement that used it would be about an unknown object. And a `theorem` whose statement is not a proposition is refused.

Keep prose out of the Lean source apart from a short doc comment: a module is compiled again whenever its source changes in any byte, prose included.

## Reading the canon: the commands

The canon is read with one command, `commands.canon` in your `input.json`. It is an argument array whose third entry is the placeholder `<command>` and whose last entry is your session folder. Replace the placeholder with the name of one of the commands of the table below. The command's arguments, which the table writes after that name, go at the end of the array: they follow the session folder and do not stand before it. With `python` for the interpreter and `<canon tool>` for the script, which are the first two entries of the array, the full view of an element is

```text
python <canon tool> view <session folder> Tri.two_mul_tri --full
```

An element is named by its declaration name as the canon shows it, as `Tri.two_mul_tri` is above. The output is text. An error, for instance that no element has the name given, is reported as a JSON object with the key `error` and exit code 1.

| Command and arguments | What it returns |
|---|---|
| `frontier` | The state of the root and the frontier as it is now, in the form the common introduction shows under "Seeing what remains: the frontier". The contested statements and the concerns not yet cleared follow, then the number of the frontier's elements that are work that remains, and then the questions: each open question with its statement, its state and its source, each resolved question as one line that says what resolved it, and the number of proposals review did not admit. |
| `view <element>` | One element as one view, described in the next section. |
| `view <element> --full` | The same, followed by every part of the record and by the approach entries in full. |
| `view <element> --approach <key>` | One approach entry of the statement, whole: its header, the idea, what it established, where it stops, and review's assessment. `<key>` is the identifier of the entry, which the `approach` lines of the view give and which a search gives with each approach it names. The option can be given several times, for several entries of that statement; an assessment of review that several of them share is printed once, under the first. |
| `view <element> --part <part>` | One part alone. `statement`, `explanation`, `proof` and `literature` are the parts of the record. `approaches` gives every approach entry of the statement in full, with review's assessment, which is printed once where several entries share it. `history` gives what replacements left behind: the Lean text of each proof that was replaced, the earlier texts of the record and of approach entries, each as its difference from the text that took its place, and the approach entries that were set aside when the statement was settled. Where an organizer has put another proof of the statement under the statement's own name, `history` also gives the record of the declaration that was removed, with what the history holds of that declaration. `source` gives the Lean text of the declaration. |
| `index` | The folder level of the index as it is now: every folder directly under the library with its description and its counts, and the modules directly under the library, each with its line. |
| `index <folder>` | One folder: its description, the folders directly inside it with their descriptions and counts, and the modules directly inside it, each with its line and its number of elements. |
| `index <module>` | One module: its line, and one line for each of its elements. A name that is both a module and a folder returns the module and then the folder. |
| `index --due` | What the index lacks and what has been reported about it: the modules without a line, the folders without a description, the folders whose description has fallen behind, the descriptions published without a blind descent test, the reports that a description did not lead a session to an element, the folders that do not follow a natural boundary, and those whose listing is very long. It is written for the organizer and open to every session. |
| `list` | Every element of the canon. |
| `list --module <module>` | The elements of the named module and of every module under it: `Tri.Bounds` returns the elements of `Tri.Bounds` and of `Tri.Bounds.Upper`. The name is matched by whole components, so `Tri.Bound` returns the elements of neither. |
| `list --uses <element>` | The elements that the proof of the given statement names; for a definition, the elements its body uses. |
| `list --used-by <element>` | The elements whose proofs name the given element, and the definitions whose bodies use it. |
| `list --about <element>` | Every element whose statement mentions the given element or whose proof uses it, and every definition whose type mentions it or whose body uses it. Where the given element is a definition, this is what the canon states about that object. |
| `list --remaining` | The work that remains for the root: the elements of the frontier whose standing is not "accepted", and those whose proof names a statement that has since been refuted. A refuted statement is not among them. |
| `question <question>` | A question: its state, its statement and grounds, its understanding so far, and review's assessment of the work that wrote it. After these come review's judgment of each resolution that a change proposed for the question, accepted or not, with the reason review gave, and the reason an organizer gave for each question it merged into this one. With `--history` it adds the earlier texts of the understanding, each as its difference from the text that replaced it, and, whole, the text of a question that an organizer merged into this one when both had a text. |
| `questions --resolved` | The resolved questions, each with its statement, its source and what resolved it. |
| `questions --proposals` | The proposals of questions that review did not admit: for each its statement, review's verdict, which is `revise` or `declined`, the reason review gave and the change that proposed it. |
| `log` | The most recent changes published through a review, twenty unless `--last <number>` says otherwise: for each a line with its ID, its revision, the role of its producing session (`submission` for a submission) and its title. The changes that one organizer studied stand together, under what it says they meant for the research. |
| `log <change>` | One change whole: that line, and then the description of the change, review's assessment of what it contributed, the elements it added and the proofs it replaced. |

A `list` takes at most one of the selectors `--module`, `--uses`, `--used-by`, `--about` and `--remaining`. With `--uses` or `--used-by`, the option `--deep` follows the use all the way, so `list --uses <element> --deep` returns everything the statement rests on within the canon, at any depth. The option `--units` restricts any list to the units.

A list returns one line for each element it selects and ends with the count, and so does each listing of `index`, for the folders, the modules or the elements of its level. The lines come in a fixed order, by name, or in the order in which the elements are reached from the starting element, so the same command on the same canon returns the same lines. These commands start no Lean process. They read the structural index, the records and the summary of the descriptions, which describe the canon as of its latest publication.

The same array has two further commands. `checkout <folder>` copies the library, `canon/lean`, for your own Lean work; [Lean](lean.md) describes it under "Building against the canon and your own modules". `descent-test` takes the blind descent test on the descriptions that a peer or an organizer has written in its output; [The candidate change](change-format.md) describes it under "The blind descent test".

The commands correspond to the ways of reading that the common introduction names under "Reading the canon". The descent is `index`, then `index <folder>`, `index <module>` and `view <element>`; it follows containment, and `list --module` returns the elements of a module and of every module under it in one list, without the descriptions. Use is `list --uses` and `list --used-by`, and the view of an element shows one step of each. Object is `list --about` with a definition. Standing is `frontier` and `list --remaining`. The search has a command of its own, which the section "Searching the canon by meaning" below describes.

## What the views show

A view that passes over many elements gives one line for each:

```text
Tri.two_mul_tri · theorem · unit · correct, held back — Twice the n-th triangular number equals n (n + 1).
```

The line holds the name, the kind, the weight, the standing and the self-description. An accepted proof is not settled exactly when it names a statement that is not settled, and its standing then reads `accepted, not settled`, on this line and on the one line a search prints for a related hit: the proof itself is finished and rests on something that is not settled yet, which the `rests on` line of its view gives. On those lines `accepted` alone is the standing of a settled proof. A definition has no standing, and its line goes from the weight to the self-description. A declaration that is another proof of a statement says so after its standing, with the name of that statement.

The view of one element begins with that line and continues as follows. The values here are invented.

```text
Lean          Tri.two_mul_tri (n : Nat) : 2 * Tri.tri n = n * (n + 1)
source        canon/lean/Tri/Closed.lean, lines 9-12
short name    closed form of the triangular numbers
proof         written in the record; its Lean proof ends in sorry
rests on      Tri.tri_succ (accepted, settled, formal)
settled       no
objects       Tri.tri
used by       Tri.tri_even (no proof)
library       Nat.mul_add, Nat.add_comm
axioms        sorryAx
verdict       for statement 7350…-9914…: confirmed, not accepted (c41d…)
              The induction is correct. The polynomial identity is derived twice, in the base case and again in the step.
held by       s4e6ac5ea8ad04389a3d9d44ec7877dc5 (attempt, producing): the whole element
approach      induction: Induction on the number of terms — stops: The work ended at the inductive step, and nothing was shown to stand in its way. ...

record parts  statement, explanation, proof, approaches (read one with --part, all with --full; --part source prints the Lean text; --approach <key> prints one approach entry)
```

| Line | What it says | Where it comes from |
|---|---|---|
| `Lean` | The statement as Lean prints it. | The compiled library. |
| `source` | The file and lines of the declaration. | The compiled library. |
| `short name` | Shown when the header of the record has `short`: the short name it gives the element. | The record. |
| `proof` | For a statement: `complete in Lean`, `written in the record; its Lean proof ends in sorry`, or `none`. | The compiled library and the record. |
| `rests on` | The statements the proof names, with the current standing, settlement and formality of each named declaration. | The compiled library and the published judgments. |
| `settled` | Whether this proof is settled. Where the proof is formal, the line adds that it is proved in Lean from the allowed axioms. | Computed. |
| `proofs` | Shown when the statement has several proofs: all of them, each with its standing. | The records. |
| `objects` | The definitions of the canon that the statement or the proof uses. | The compiled library. |
| `used by` | The elements whose proofs name this one and the definitions whose bodies use it, each with its standing or, for a definition, its kind: the first forty, and then the number of the rest with the command that lists them. | The compiled library. |
| `stated with` | For an element that statements mention: how many do, and the command that lists them. | The compiled library. |
| `library` | The theorems of the imported library that the declaration uses. | The compiled library. |
| `axioms` | The axioms the proof depends on through everything it uses, as Lean reported them for the declaration; it is the list that `#print axioms` prints. `sorryAx` means that this proof, or a proof it rests on, ends in `sorry`. | The compiled library. |
| `verdict` | Review's judgment: of which Lean statement it was made, whether the proof was confirmed, whether it was accepted, the change that carried the judgment or, once a later review has judged the proof again, that review followed by the change that brought the proof, and the reason. | Review. |
| `contested` | Shown when this statement and its negation both carry settled proofs. Nothing rests on either of the two until a comprehensive review has located the failure. | Computed. |
| `refuted by` | Shown when a settled proof establishes the negation of this statement: the elements that carry that proof. No work on a refuted statement remains. | Computed. |
| `names refuted` | Shown when the proof of this element names a statement that has since been refuted. The proof cannot become settled as it stands, and the statement needs another one. | Computed. |
| `questions` | The questions whose statement, grounds or understanding so far name this element between backticks. | The questions. |
| `concern`, `later review` | Each concern about the element with its status, and each finding of a later review. One that is about a proof the element had before its present one has `raised about an earlier proof`, for a concern, or `about an earlier proof`, for a finding, beside its status. | Review. |
| `held by` | One line for each section a session holds on the statement: the session, the role of the producing session of its pipeline and the stage of that pipeline, and whether the section is the whole element, an exact part, or a new statement aimed at it. | The board. |
| `approach` | One line for each approach tried: its identifier, its title, and the beginning of where it stops. | The approach entries. |
| `approaches` | Shown in the view of a declaration that is another proof of a statement on which approaches were tried. Their entries stand under the statement's own declaration, so this view has no `approach` line for them: the line gives their number and the view that lists them. | The approach entries. |
| `record parts` | Which parts the record has, and how to read them. | The record. |

In the `verdict` line the first word after the colon is review's judgment of correctness: `confirmed`, `not_confirmed`, `undetermined` when review could not complete the judgment, or `not_applicable` for a definition or a statement without a proof, where the reason carries what review judged of the definition or of the statement itself.

The view of a definition has no `proof`, `rests on` or `settled` line. It shows the Lean text of the definition instead, since the body of a definition is what the definition says.

The Lean source of a statement is opened in two situations. One is to read or change the body of a formal proof; `view <element> --part source` prints it, and the `source` line gives the file. The other is a judgment of fidelity that needs more than the printed statement, for example what an implicit argument that the printed form omits is, or what a notation stands for. That judgment belongs above all to review, and it may need a compile.

### The listings of the index

`index` prints the folder level. The values in the examples of this section are invented.

```text
Index of the canon · revision 41 · library Tri: 2 folders, 9 modules, 31 elements.

Folders (2)

- Tri.Bounds · 5 modules · 19 elements
  Bounds on the triangular numbers and on sums of them: upper and lower estimates, each with the range of n on which it holds.
  A session that needs to compare a triangular number with a square or with a neighbouring one finds the comparison here.
- Tri.Parity · 2 modules · 6 elements
  (no description yet; open the folder to see what it holds)

Modules directly under Tri (2)

- Tri.Closed · 4 elements — The closed form of the triangular numbers and the identities that follow from it by algebra alone.
- Tri.Defs · 2 elements — The definition of the triangular numbers by recursion, and the step from n to n + 1.

2 folders and 2 modules at this level.
```

The first line gives the revision, which is the number of the latest publication. After the name of the library it gives the number of folders at this level and the numbers of modules and of elements in the whole canon. The line of a folder gives its name and its counts, the modules and the elements beneath it at any depth, and its description stands under that line, each paragraph on one line. A module shows its number of elements and its line. A folder without a description and a module without a line say so in the place of the text.

`index <folder>` prints one folder: its name with its counts, the description as it was written, and then the folders and the modules directly inside it in the same form. `index <module>` prints one module: its name with its number of elements, its line, and each of its elements in the one-line form shown at the head of "What the views show".

The name of the library, given to `index`, prints the folder level. A name that is neither a folder nor a module, the name of an element included, is an error.

## Searching the canon by meaning

The search answers a question about the canon that you put in your own words. It reads the index of the canon, the approaches tried on its statements, the understanding so far of its questions and the work of other sessions that is not yet published, and it returns what bears on your question. The common introduction says under "Reading the canon" why your reading of the canon usually begins with it, why you come back to it as your work raises new questions, and what its answer does and does not assure.

### The command

`commands.search` in your `input.json` is an argument array whose last entry is your session folder. Append the options after it. With `python` for the interpreter and `<search tool>` for the script, the first two entries of the array:

```text
python <search tool> <session folder> --file work/need.txt
python <search tool> <session folder> --file work/need1.txt --file work/need2.txt --file work/need3.txt
python <search tool> <session folder> --file work/need.txt --folder Tri.Bounds --folder Tri.Closed
```

Give the paths with forward slashes, as here. The shell of a Claude session is Git Bash, which takes a backslash as an escape and turns `work\need.txt` into `workneed.txt`.

| Option | Meaning |
|---|---|
| `--file <file>` | Required. A request file: a UTF-8 text file that states one question, in your own words, with a Lean statement where you have one. It is not empty and holds at most 20,000 characters, since it is read together with a part of the canon. A relative path is taken from the current folder of the shell that gives the command, which need not be the session folder the array names. Give `--file` once for each question; each question is answered in a turn of its own. |
| `--folder <name>` | Narrow the canon that is read to a folder, with every module beneath it, or to a module. The option can be given several times. A narrowed search reads those parts of the canon, the approaches tried on their statements and the unpublished work. |
| `--history` | Also read the history of the elements in the scope, the files under `canon/history/`: the texts that later texts replaced, and the approaches that were set aside when their statement was settled, which a search does not read otherwise. |

The common introduction says under "Reading the canon" how to put a question so that its answer serves you. The readers are told that your words and the canon's may differ, and they judge by the mathematics, so you do not have to guess the canon's names.

### What is read, and by whom

The search reads the index itself, in full for its scope: for each folder its description, for each module its line, and for each element the one-line form that every listing prints. It cuts this text into parts and gives each part to one **light session**: a single call of a Claude model that has no tools, is given the part and the questions and nothing else, and names every element of its part that bears on a question.

Further light sessions read the approaches tried on the statements of the scope: every entry under `canon/approaches/`, whole; an assessment of review that several entries of one statement share is given to the reader once, for all of them.

In a search of the whole canon, further light sessions read the understanding so far of every question but `q0`, which you received when you started.

Further light sessions read the unpublished work of other sessions, in a narrowed search as well: for every producing session that is still at work, its report as that session last wrote it; and for every pipeline whose work is with a peer, under review, or accepted by its review and waiting for its turn to be published, the report of its producing session and, once the work has reached review, the self-descriptions of the records of the frozen candidate.

The work of your own pipeline is not read, since you have it before you. What that work is depends on your role:

- when you are a producing session, your own report, the reports of the sessions that worked on your task before you, and the parts that your task has submitted and that are with a peer or a review;
- when you are a peer, the work of your producer;
- when you are a review, the candidate and the report of its producer.

A submission has a pipeline of its own. When you are the peer or the review of a submission that a task made, the report of that task is therefore read as unpublished work, and a hit there on what the submission holds is the task's own account of it and no second finding of the result. When you are the peer or the review of a task, a part that the task submitted and that is still with a peer or a review is read in the same way.

With `--history`, further light sessions read the history of the elements in the scope.

The model and the effort of the light sessions are those of `settings.search` of the instance, which your pack shows among the settings, and the first line of the answer names them. A question about a part that this reader could not read, as when its provider refuses it at a usage limit, is asked of a second reader, a model of the other CLI; the first line of such an answer names both readers. At most `settings.search.parallel` light sessions run at one time in the instance, over all searches and blind descent tests of all sessions.

### The answer

The command prints the answer in a short form, and the file that a line at its head names holds the whole answer. The values in this example are invented.

```text
Search of the canon · revision 41 · read by claude/<model> at <effort> effort · 2026-03-02 14:07

The whole answer, with the line of every element and the reason for every hit: <instance>/runner/search/s-5c1e0a9b2f7d4e61-r41/answer.txt

A hit among the approaches gives the key, the statement and the length of an entry and none of its text: `view <statement> --approach <key>` prints the entry whole, with its idea, what it established, where it stops and review's assessment.

Hits in the canon (4): 1 direct, 3 related

Direct: these state or decide what the request asks for, in this or another formulation, more generally, as a special case, or by showing that it fails.

- Tri.tri_le_sq · theorem · unit · accepted — The n-th triangular number is at most the square of n.
  filed in Tri.Bounds.Squares
  why: [Tri.tri_le_sq] It bounds a triangular number by a square, which is the comparison the request asks for.

Hits in approaches tried on statements of the canon (2): 1 direct, 1 related

Direct: these tried what the request describes or asks for: the same idea, method or construction, on the statement the request asks about or on another, or a proof or a refutation of that statement.

- approach pairing on Tri.tri_le_half_sq: Pairing the first and the last term
  the entry, 2140 characters: view Tri.tri_le_half_sq --approach pairing
  why: [approach pairing on Tri.tri_le_half_sq] It tried the comparison the request describes, by pairing terms, and stopped at odd n, where the middle term has no partner.

Hits in unpublished work (1), not reviewed: 0 direct, 1 related

This work is not in the canon and no review has judged it. A hit says that the work exists; check it yourself before you rest anything on it.

Related hits in the canon (3): definitions, lemmas, steps and neighbouring statements that the request would use or that do part of its work.

- Tri.two_mul_tri · correct, held back · in Tri.Closed — the closed form, from which the bound follows by algebra
- Tri.tri_succ · accepted · in Tri.Defs — the step an induction on n would use

Named in your request, and so not repeated here: `Tri.tri` (related).

Related hits in approaches tried on statements of the canon (1): neighbouring ideas, stops at a step that is also part of the work the request describes, and what an approach established that the request would use.

- approach telescoping on Tri.two_mul_tri · 1830 characters — the closed form as a telescoping sum, ended at the definition of the squares

Related hits in unpublished work (1), not reviewed: definitions, lemmas, steps and neighbouring statements that the request would use or that do part of its work.

- session s4e6ac5ea8ad04389a3d9d44ec7877dc5 · attempt · still being produced · at Part 2 of the report — a sharper bound of the same kind for even n

Read:
- 31 of 31 elements in 9 of 9 modules: the whole canon
- the approaches tried on 3 elements of that scope
- the unpublished work of 2 sessions: s4e6ac5ea8ad04389a3d9d44ec7877dc5 and s77a2b0c41d5e4f6a8b9c0d1e2f3a4b5c
Not read:
- the work of session s9d0b6c2e14a54f7e8a3b1c9d2e4f6a8b, which belongs to the pipeline of the session that asked: it is left out, since that session has it before it
- the canon's history, which holds the replaced texts and the approaches that were set aside when their statement was settled: not asked for; --history adds it

A search can miss: that it found nothing is no evidence that the canon holds nothing on the matter. The descent returns the whole of a scope: `index`, then `index <folder>` and `index <module>`.
```

The answer has a section for the canon, one for the approaches tried, one for the understanding so far of questions where it was read, one for the unpublished work, and with `--history` one for the history of the canon. An answer to several request files has these sections once for each question, in the order of the files, each group under a line `Question 2 of 3: <file>`; what was read and what was not stand once, at the end. For each question the sections come first with their **direct** hits alone, each group under the sentence that says what it holds, so that what states or decides your question stands together at the head, wherever it was found. The **related** hits follow, section after section, each group under a line that names its section and says what it holds. Within a group the hits stand by how close their readers judged them: the hit that each reader put first, part after part, then the second of each, and so on. A group without hits is not printed, and a section without any hit keeps its heading with `(0)`.

The printed form and the whole answer hold the same hits and differ in how they lay out a related hit. Both give every direct hit in full. The printed form gives every related hit on one line, with what its reader said of it; the whole answer gives it in full, with the element's line, the module after `filed in` and the reader's sentence after `why:`, as the direct hit of the example shows. A `why:` line names its hit in square brackets before the sentence, so that the sentence can be followed to its hit also where it is read apart from the lines above it. Neither leaves a hit out. An element of the canon that your request names, such as the statement you are proving or a neighbour you already know, the printed form names on one line after the canon's related hits, or after its direct hits where it has no related hit to print, and the whole answer marks it `named in your request`.

Of a hit in the canon the program takes only the name from the light session, and only when it names an element that stood in the part that session read. A search narrowed with `--folder` therefore prints no hit from outside the named scope. The line of the element, with its kind, weight, standing and self-description, and its module come from the canon. The reader's sentence is its own account of how the element bears on your request, and whether a hit is direct or related is the reader's judgment as well; read the element before you rely on either. `view <element>` shows it, and `index <module>` with the module it is filed in shows what stands beside it.

A hit among the approaches names an entry and holds no text of it. A direct hit gives the key and the title of the entry, the statement the approach was tried on, the number of characters of the entry with the command that prints it, and the reader's sentence; a related hit gives the key, the statement, that number and a clause of the reader on one line.

Of a direct hit the readers are asked to say in that sentence what the approach tried, where it stopped and how that bears on your question, and, where the entry says it, whether the stop was shown or is the place where the work ended; of a related hit they give one clause, in the terms of your question, on how it bears on it. What bears on your question can stand in any part of the entry, review's assessment at its end included, so the sentence is what tells you which entries concern what you are about to do. It is its reader's account, as the sentence with an element is: what the approach established, where exactly it stops and whether that stop was shown you read in the entry. `view <statement> --approach <key>` prints the entry, and with the option given once for each key it prints several entries of one statement; the numbers of characters tell you beforehand how long that output will be.

The program keeps a hit among the approaches only where the part that its reader read held the entry it names. Where a publication has settled the statement since the search read the entry, the entry is in the statement's history: the hit then says so in the place of the title and the number of characters, and gives `view <statement> --part history`, which prints it.

A hit in unpublished work names the producing session, its role and the stage of its work, and where in that work the reader found the match. A part that a task submitted while it goes on, or that a review or the operator submitted, is named by the folder of the submission with the role `submission`, and its report is `output/report.md` in that folder. A report that is still being produced was read as it stood when the search began, and its session may have changed it since.

A hit that is given in full also gives the path of the report and, where there is one, of the frozen candidate. Its stage reads `still being produced · not reviewed` while the session is still at work, and `with a peer · not reviewed` or `with a review · not reviewed` once its work has gone on. A one-line entry leaves the paths out: the whole answer has them, and the report of a session is as a rule `sessions/<session ID>/output/report.md` under the instance folder. It gives the stage in the same words and leaves out `not reviewed`, which the heading of its section says of every hit beneath it.

Work whose review has ended with the decision to publish, and which waits for its turn in the publication queue, has a section of its own, `Hits in work accepted by its review and waiting to be published (n)`, printed when there is such a hit, under the sentence `This work is not in the canon yet. Its review has accepted it, and it waits for its turn to be published; it enters the canon when its publication has built it on the canon as the canon stands then.` A one-line entry of that section gives the stage as `accepted by its review`.

A hit in the history names the element and adds the command that prints what the history holds of it, `view <element> --part history`.

`Read:` says how many elements of how many modules were read and in which scope, of how many elements the approaches were read, of how many questions the understanding so far, the sessions whose unpublished work was read, and, with `--history`, of how many elements the history was read. `Not read:` lists everything in the scope of the canon, the approaches, the questions, the unpublished work or the history that no reader examined, each with the reason. An element under `Not read:` was not judged at all, which is a different thing from an element that a reader saw and did not name. The list holds:

- each part that neither reader could read, named by the folders, modules, elements or questions it held, with what kept each from it: its provider refused the light session, for instance at a usage limit, or two light sessions in a row failed on the part, each because it died, did not end within the time a light session is given, which is about nine minutes, or answered in another form;
- the unpublished work of a session for which neither a report nor candidate records were found;
- the work of your own pipeline, which was left out;
- the parts that your own task has submitted and that are with a peer or a review, each named by the folder of its submission, which were left out as well;
- for a narrowed search, the canon outside the named scope;
- the history, which holds the replaced texts and the approaches that were set aside when their statement was settled, when `--history` was not given.

When a part could not be read, the line `Incomplete: 1 of the 4 parts of this search was not read; "Not read" below says which, each with the reason. Run the same command again to have them read; a part that the provider refused is read only once the provider takes sessions again.` stands directly under the first line.

### How the answer reaches you

The command starts the search in a process of its own and waits until the answer is there, however long that takes; then it prints the answer and exits with 0. A search of the whole canon takes a few minutes, and longer when many searches are asked at once. Its own wait has no limit, so what can end it before the answer is the time limit of the shell that runs it, and you give the command in a way that keeps the shell waiting as well:

- In a Claude session, give the Bash tool the longest `timeout` its description allows; the description of the tool states it, as two hours (7200000). A command that runs past its timeout is not ended: the tool moves it to the background, where it goes on waiting, and tells you when it has ended, with the file that holds what it printed. Read the answer there when you are told, or give the same command again, which waits on the same search and prints the answer.
- In a Codex session, the shell tool returns from a command after a short wait while the command goes on, and gives you the session of the running command. Wait on that session, without input, until the command has exited and printed the answer; each wait can be as long as the tool allows, and a wait that returns with nothing printed means that the search goes on, so you wait again.

Until you have the answer, do not begin on the matter you asked about: the answer is what tells you whether that work, or part of it, is already done.

A command that the shell or an interruption ends before the answer leaves the search running. The runner then hands you a message when the search has ended. It arrives with the results of your tool calls, as [Tools and working files](tools.md) describes runner messages, and it comes into your own conversation, also for a search that a sub-agent of yours gave from your session folder. It names the request files, counts the hits of each section, names every direct hit in the canon and in unpublished work, and says where the whole answer is. A search that ended with an error has no answer, and the message then names the request files and gives the error. It asks nothing else of you in either case.

No message comes while a command given from your session folder waits for the answer, since that command prints it, or after it has printed it. One kind of command is the exception. Where you give the command through a program that the search knows neither as a shell nor as a wrapper such as `timeout`, the command cannot tell whether anyone still reads what it prints, and the message then comes although the command prints the answer.

The same command, given again, prints the answer whether or not that message has come.

The same request files, holding the same questions, with the same `--folder` names and the same `--history`, asked again from your session, are the same search. While that search is at work, the command waits on it. Once it has ended, and as long as nothing has been published since it began, the command prints its answer again and reads nothing. An incomplete answer is printed once, and the command given after that reads only the parts that were not read and prints the answer with them.

After a publication the same request is a new search of the canon as it then stands, which reads from the provider's cache the parts that the publication left as they were. There is one exception: an answer that no command has printed yet, as when your command was ended before the answer came, is printed by the next command, and it then says under its first line when it was made and how many publications came since its search began. A request in other words is a new search at any time.

The command exits with 0 when it has printed an answer, a complete one or an incomplete one, and with 1 on an error, which it prints as a JSON object with the key `error`. Two of these errors are no fault of your request.

The first says that a publication is being put in place and that no runner of the instance is at work to end it. The search has then read nothing, and the same command ends in the same error until a runner of the instance is at work again; starting one is the operator's part. While a runner is at work the search waits instead: a search that begins while a publication is being put in place waits until it is in place, which takes seconds, and a search with `--history` waits until the publication has ended altogether, which can take minutes, because the approaches tried on the statements that a publication settles go into the history last.

The second says that the process doing the search ended without an answer. The same command starts the search again, and that search keeps what had been read.

### What a search costs

A search costs little in money, as the common introduction says under "Reading the canon". What it adds to your conversation is its printed answer, which goes there as your shell gives it to you. The answer holds every hit with its reader's sentence, so its length follows from how much bears on your questions: an answer to one question often runs to tens of thousands of characters, and a command of several questions prints as much for each.

A shell shows a long output only in part. The shell tool of a Claude session keeps the whole in a file and shows you its beginning with the path of that file. The shell tool of a Codex session shows the beginning and the end and keeps nothing of what stood between them, so there you send the answer to a file with the command that asks for it. `answer.txt` in the search's folder holds the whole answer as well, at the path that a line at the head of the printed answer names.

Where you read a long answer through a filter of your own, such as the direct hits alone or the first line of each hit, the filter can hide what matters most to you: a related hit in unpublished work can be another session's refutation of a conjecture you are working on. The common introduction says under "Reading the canon" in which order an answer is worth reading.

## Occasions for reading

The common introduction says under "Building on what already exists" when a search of the canon is asked of you, and under "Reading the canon" how the search, the descent and the traversals serve together. At each of the occasions below you ask the search about the matter in your own words and read its answer before you work the matter out, and the descent and the traversals show you the whole of the part of the canon where its hits stand and what the canon states about the elements you already know. These are the occasions that come up most often; the same holds at the start of every piece of work you begin, and wherever else your work raises a question that the canon may answer.

**When you take something on.** Read the element in full with `view <element> --full`: its Lean statement, what its record says of it, review's verdict and reason, and the approaches tried. A statement that many approaches were tried on is the exception, since `--full` prints every one of their entries whole: read the plain `view <element>`, which lists each approach with its key and the beginning of where it stops, read the parts of the record with `--part`, and print with `view <element> --approach <key>` the entries that bear on what you intend. Read in each entry whether its stop was shown or is the step at which a session's work ended, since the second is work that is open to you.

Then, for each definition on the `objects` line of the view, run `list --about` with that definition. This is the reading the common introduction asks for: it shows you whether a piece you were about to build is already there, and under which name. `list --uses <element> --deep` shows what the statement already rests on, and `list --used-by <element>` what depends on it. The `source` line of the view gives the file of the module the element stands in, `canon/lean/Tri/Closed.lean` for the module `Tri.Closed`, and `index` with that module, and with the folder above it, shows what the canon files beside it.

Give the search the statement as you understand it and the ways into it that you have in mind, before you work any of them out: it can find what bears on them under other names, about other objects, among the approaches tried on other statements and in work that other sessions are producing or have with a peer or a review.

For a question, `question <question>` gives the grounds on which it was asked and the understanding so far, and the search, given what the question asks and the angles you have in mind, finds what bears on them across the canon.

**Before you work something out.** Before you prove a lemma, build a construction, introduce a definition or follow an idea of your own, give the search what you are about to work out, in your own words and with a Lean statement where you have one. This is where the search is needed most, because you do not yet have the name or the wording under which the canon would hold what you are after. A lemma about an object is also found from the object: `list --about` with its definition. `index <module>` with the module in which a hit is filed shows what stands beside it, the folder level in your starting context names the folders with what each holds, and `index <folder>` gives the lines of the modules in a folder. These commands cover the instance's own library. The imported library is searched by its own means and is used directly, without an element; [Lean](lean.md) opens with where its sources lie.

**Before you present something as new.** Give the search the result in your own words and in Lean: a search of the whole canon reads every self-description by meaning, and it is the one reading that also covers the work other sessions have not yet published. What a search finds is worth having. That it found nothing shows only that its readers named nothing, so an empty answer is no ground on which a result is new.

Look as well at what the canon states about each definition your statement uses; the result, a stronger one or an equivalent one may be there. Descend into the folders where such a result would be filed and read the lines of their modules. Because a descent and a traversal return the whole of what their rule selects, you can say exactly what you examined, for example that `list --about Tri.tri` returned fourteen elements and that `index Tri.Bounds.Lower` returned five, and that none of them bounds the sequence from below, and a reviewer can run the same commands.

Before you define an object, look for a definition the library already has, in the canon and in the imported library. A declaration that a module marks `private` stands in no index, and no search reads it; a text search of the Lean sources under `canon/lean/` finds it.

**When you are stuck.** The difficulty you are stuck at may have been met in another part of the canon, under other names, by an approach tried on another statement, or by a session whose work is still being produced or is with a peer or a review: ask the search about the obstacle in your own words, and it reads the whole index, the approaches and that work for it. Read the approaches tried on your statement and on the statements near it: those beside it on the frontier, and those `list --used-by` returns. Read the understanding so far of `q0` again, which says where the difficulty of the problem as a whole is thought to lie. `log` shows what has been published since you started, and review's assessment of a change, which `log <change>` prints, says what kind of work has moved the research and what has not.

**When you come upon something the descriptions did not lead you to.** Note the description, the element and the purpose you had, as the common introduction asks under "Reading the canon", while you still know which level you had read and what you were looking for. `index <folder>` or `index` prints the description again as it now stands.
