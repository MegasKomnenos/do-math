# The canon: reading it and writing in it

Every session works from the canon, and every session whose work is published adds to it. This guide gives what you need for both. It says where the canon's files are, how its Lean files are written, which commands read it, what their views say about each element, and how to search it by meaning. The common introduction explains what the canon is and why it is read in these ways. [The written texts of the canon](records.md), which peers, reviewers and organizers receive, gives the formats of the record, the approach entry, the understanding text, the module line and the folder description, and the criteria for the weight of an element.

## Where the canon is

The canon is the folder `canon/` of the instance folder. The path of the instance folder is the `instance` value of your `input.json`.

```text
canon/
  lean/                       the module root of the library; every module is under <Library>/
  records/<Name>.md           the record of a declaration
  descriptions/modules/<Module>.md   the line of a module
  descriptions/folders/<Folder>.md   the description of a folder
  approaches/<Name>/<id>.md   the approaches tried on a statement, kept after the statement is proved
  questions/<question>.md     the understanding so far of a question
  evidence/<Name>/...         files a record refers to, such as code, data and outputs of a computation
  history/<Name>/...          what replacements of an element's texts left behind, and the record of a proof that an organizer retired
  history/questions/<question>/...   the earlier texts of a question's understanding
  history/descriptions/...    what the replacement or the removal of a description left behind
  bibliography.bib            the sources of the results taken from the literature
  index.json                  the structural index
  records.json                a summary of the record headers
  descriptions.json           a summary of the descriptions
```

`<Name>` is a path that follows the name of the declaration. The declaration `Tri.two_mul_tri` has the record `records/Tri/two_mul_tri.md`. A component of a name that Windows cannot hold as a file name is encoded. A reserved device name such as `Aux` gets a trailing `%`, and a forbidden character becomes `%` followed by its two-digit hexadecimal code. `<Module>` and `<Folder>` follow the name of the module or the folder in the same way, one path component for each part of the name.

The folder `knowledge/` of the instance holds the published judgments. `changes/<id>/` holds one published change with review's assessment and feedback, `reviews/<id>/` holds a comprehensive review, and `organizations/<id>/` holds an organizer's output.

Your starting context carries the frontier, the folder level of the index and the board as they stood at your launch. The commands `frontier` and `index` below return the first two as they are now. `commands.updates`, which [Tools and working files](tools.md) describes, returns the current board, the questions and the concerns.

You read all of these files and write none of them. Read the canon with the commands below rather than by opening its files. A view joins what Lean knows of an element with what its record says, and a descent or a traversal returns the whole of what its rule selects, so you can say exactly what you have seen. A session changes the canon only through a candidate, which a peer or an organizer assembles in its own `output/` and which the runner applies at publication. The machine makes `index.json`, `records.json` and `descriptions.json` again at each publication that changes what they are made from. The history is kept apart from the other folders so that a text search of `records/` or `lean/` returns the canon as it is now and none of the texts that were replaced.

## Elements

In the views an element has one of four kinds. A `theorem` is a statement, and only a statement can be proved, disproved or open. A `def`, an `opaque` and an `inductive` are definitions. A `structure` is shown as an `inductive`, and an `abbrev` or an `instance` as a `def`. An instance needs a record like any other definition, so give it a name of your own instead of leaving Lean to generate one.

Two kinds of declaration in the library are not elements and need no record. One is everything Lean generates for a declaration an author wrote, such as the fields and the constructor of a structure, the constructors of an inductive type, equation lemmas and auxiliary proofs. The other is a declaration that its author marked `private`. What either kind uses counts as used by the element it belongs to, so a proof that reaches a statement through a private helper is recorded as resting on that statement.

A private declaration suits a genuinely internal piece of one proof, such as a lemma that exists only so that a long Lean proof can be written in manageable steps. Mathematics that other work could use belongs in a public element with a record. A private declaration stands in no index, no search reads it, and Lean does not let another module use it. In one research, sessions found a lemma they needed that was private to another module, could not import it, and proved it again in files of their own, so the same argument came to stand in several places. When you are unsure whether a helper could serve other work, ask whether a session working on another statement might want what it states. An organizer can later make a useful private lemma public, but a lemma that is public from the start is found and reused from the start.

## Lean conventions of the canon's files

Every file of the library follows one form.

```lean
module

public import Tri.Succ

@[expose] public section

namespace Tri

/-- Twice the n-th triangular number is n (n + 1). -/
theorem two_mul_tri (n : Nat) : 2 * tri n = n * (n + 1) := by
  have step := tri_succ n
  sorry

end Tri
```

The file begins with `module` because the library is written in Lean's module system. In a module, the statement of a theorem is part of what an importing file reads, and its proof is not. This lets a proof be replaced later while the files that import the module are, in the favourable case, not compiled again. Imports are written `public import`, so that a file importing yours also sees what your statements refer to. The declarations stand under `@[expose] public section`, which makes them visible to importing files and lets those files unfold the bodies of your definitions.

All modules of an instance are under one top-level name, the library, which `instance.json` in the instance folder gives. The file `lean/Tri/Closed.lean` is the module `Tri.Closed`. The operator placed the definitions of the root's objects in one module or in several, and the statement of the root in a module of its own that imports them. Later modules import the definitions and not the root, so that a later proof of the root can import them without a cycle.

A new element is added in a new module file. No existing file is edited to add a declaration, and a candidate whose new module has a path that already exists in the canon is refused. One new module may hold several declarations.

The folder you choose for a module is where the index of the canon files it. A session that descends through the index opens a folder because of what the folder's description says lies there. So choose the folder by the part of the mathematics the module belongs to, where a reader of the library would look for it. `index` prints the folders with their descriptions. When your work opens a part of the mathematics that has objects of its own and will hold several modules, give it a folder of its own. Put that folder inside the folder the part belongs to, or directly under the library when it belongs to none of the folders there. The organizer then writes its description.

Lean rejects a second declaration of a name. Of two candidates that introduce the same name, or a module at the same path, only the first can be published as it is. Two sessions working on the same part of the mathematics can each choose the same word for it. So give a declaration a name that says what it states, as Mathlib does, name the file of a module after what its declarations establish and not after its topic alone, and avoid names such as `aux` or `lemma1` that another session is likely to choose as well.

A statement is a `theorem`, and its body takes one of three forms.

- A statement without a proof has the body `by sorry`.
- An informal proof names in Lean what it rests on and ends in `sorry`, as in the example above. Each statement the argument uses is named in a line of the plain form `have h := name arguments`, with the arguments given where the argument applies the statement to particular objects. Lean rejects a name that does not exist and arguments that do not fit, and the structural index reads these names as what the proof rests on. Use this plain form and no tactic of your own that wraps it. A wrapper written for this purpose once lost the references when Lean simplified the proof term. The argument itself is the `## Proof` part of the record.
- A complete proof is any Lean proof without `sorry`. It may depend only on the axioms the instance allows. [Lean](lean.md) explains which axioms those are and how review checks them.

Whichever form a proof takes, name in it the statements the argument uses, and only those. A statement that the argument uses and the Lean proof does not name is invisible to everyone who later asks what the result rests on. A statement that is named and not used makes the result depend on it for nothing. A statement can have several proofs under several declarations. For whether your result is proved, it does not matter which of those declarations you name, because a statement is proved as soon as one of its proofs is. It does matter for whether your proof is formal. A declaration whose own Lean proof ends in `sorry` brings `sorryAx` into every proof that names it, even where its statement has a formal proof under another declaration.

Three things are refused. An `axiom` declaration is refused, so state what you want to assume as a `theorem` whose proof is left open, and the frontier then shows it as open. A definition whose body contains `sorry` is refused, because every statement that used it would be about an unknown object. A `theorem` whose statement is not a proposition is refused.

Keep prose out of the Lean source apart from a short doc comment. A module is compiled again whenever its source changes in any byte, prose included.

## Reading the canon: the commands

The canon is read with one command, `commands.canon` in your `input.json`. It is an argument array whose third entry is the placeholder `<command>` and whose last entry is your session folder. Replace the placeholder with the name of one of the commands in the table below. The arguments that the table writes after that name go at the end of the array, after the session folder. With `python` for the interpreter and `<canon tool>` for the script, the first two entries of the array, the full view of an element is

```text
python <canon tool> view <session folder> Tri.two_mul_tri --full
```

An element is named by its declaration name as the canon shows it, as `Tri.two_mul_tri` is above. The output is text. An error, for instance that no element has the name given, is reported as a JSON object with the key `error` and exit code 1.

| Command and arguments | What it returns |
|---|---|
| `frontier` | The root and the frontier as they are now, in the form the common introduction shows under "Seeing what remains: the frontier". The first line names the root, says where it stands in the words that "Where a statement stands" below explains, and gives the revision. The contested statements and the concerns not yet cleared follow the frontier, then the number of its elements that are work that remains, and then the questions. Each open question comes with its statement, its state and its source, each resolved question as one line that says what resolved it, and the number of proposals review did not admit closes the list. |
| `view <element>` | One element as one view, described in the next section. |
| `view <element> --full` | The same, followed by every part of the record and by the approach entries in full. |
| `view <element> --approach <key>` | One approach entry of the statement, whole: its header, the idea, what it established, where it stops, and review's commentary on it where review wrote one. `<key>` is the identifier of the entry, which the `approach` lines of the view and the hits of a search give. The option can be given several times, for several entries of that statement. Where review wrote the same commentary on several of them, it is printed once, under the first. |
| `view <element> --part <part>` | One part alone. `statement`, `explanation`, `proof` and `literature` are the parts of the record. `approaches` gives every approach entry of the statement in full, with review's commentary, printed once where several entries share it. `history` gives what replacements left behind: the Lean text of each proof that was replaced, and the earlier texts of the record and of approach entries, each as its difference from the text that took its place. Where an organizer has put another proof of the statement under the statement's own name, `history` also gives the record of the declaration that was removed, with what the history holds of that declaration. `source` gives the Lean text of the declaration. |
| `index` | The folder level of the index as it is now: every folder directly under the library with its description and its counts, and the modules directly under the library, each with its line. |
| `index <folder>` | One folder: its description, the folders directly inside it with their descriptions and counts, and the modules directly inside it, each with its line and its number of elements. |
| `index <module>` | One module: its line, and one line for each of its elements. A name that is both a module and a folder returns the module and then the folder. |
| `list` | Every element of the canon. |
| `list --module <module>` | The elements of the named module and of every module under it. `Tri.Bounds` returns the elements of `Tri.Bounds` and of `Tri.Bounds.Upper`. The name is matched by whole components, so `Tri.Bound` returns the elements of neither. |
| `list --uses <element>` | The elements that the proof of the given statement names, or for a definition, the elements its body uses. |
| `list --used-by <element>` | The elements whose proofs name the given element, and the definitions whose bodies use it. |
| `list --about <element>` | Every element whose statement mentions the given element or whose proof uses it, and every definition whose type mentions it or whose body uses it. For a definition, this is everything the canon states about that object. |
| `list --remaining` | The work that remains for the root, as "Where a statement stands" below defines it. A settled proof of the negation removes the statement from this list. A proof held for improvement does not. |
| `question <question>` | A question: its state, its statement and grounds, what resolved it and what a later review found about it, its understanding so far, and review's commentary on that text where review wrote one. Review's judgment of each resolution that a change proposed for the question follows, accepted or not, with the reason review gave, and the reason an organizer gave for each question it merged into this one. With `--history` it adds the earlier texts of the understanding, each as its difference from the text that replaced it, and, whole, the text of a question that an organizer merged into this one when both had a text. |
| `questions --resolved` | The resolved questions, each with its statement, its source and what resolved it. |
| `questions --proposals` | The proposals of questions that review did not admit, each with its statement, review's verdict (`revise` or `declined`), the reason review gave and the change that proposed it. |
| `log` | The most recent changes published through a review, twenty unless `--last <number>` says otherwise. Each has a line with its ID, its revision, the role of the work it came from (`submission` for a submission) and its title. The changes whose publications called one organizer stand together, under what that organizer wrote of them. |
| `log <change>` | One change whole: that line, the question that was explored where the change came from an exploration, the description of the change, review's assessment of what the change as a whole contributed, the elements it added and the proofs it replaced. Where the publication held part of the candidate back because other publications had changed the canon there, it says what was held back and which pipeline reconciles it. |

A `list` takes at most one of the selectors `--module`, `--uses`, `--used-by`, `--about` and `--remaining`. With `--uses` or `--used-by`, the option `--deep` follows the use all the way, so `list --uses <element> --deep` returns everything the statement rests on within the canon, at any depth. The option `--units` restricts any list to the units.

The lines of a `list` come in the order of the names or, with `--uses` or `--used-by`, in the order in which the elements are reached from the starting element. These commands start no Lean process. They read the structural index, the records and the summary of the descriptions, which describe the canon as of its latest publication.

The same array has a further command, `checkout <folder>`, which copies the library, `canon/lean`, for your own Lean work. [Lean](lean.md) describes it under "Building against the canon and your own modules".

The commands correspond to the ways of reading that the common introduction names under "Reading the canon". The descent is `index`, then `index <folder>`, `index <module>` and `view <element>`. `list --module` returns the elements of a module and of every module under it in one list, without the descriptions. The traversals are `list --uses` and `list --used-by`, of which the view of an element shows one step each, `list --about` with a definition, and `frontier` and `list --remaining`, which go downward from the root. The search has a command of its own, described under "Searching the canon by meaning" below.

## What the views show

A view that passes over many elements gives one line for each element. This is the line of a statement in an invented canon about triangular numbers, whose sum $0 + 1 + \dots + n$ is the definition `Tri.tri`. The same canon serves for every example of this guide.

```text
Tri.two_mul_tri · theorem · unit · open; follows from open statements — Twice the n-th triangular number equals n (n + 1).
```

The line holds the name, the kind, the weight, where the statement stands, and the self-description from the record. A definition is neither proved nor open, so its line goes from the weight straight to the self-description. A declaration that is another proof of a statement says so after where it stands, with the name of that statement.

### Where a statement stands

The views say where a statement stands in the words of mathematics, as phrases joined by semicolons. The first phrase says whether the statement is proved, disproved or open, and the phrases after it say what its proof does. The words do not replace review's judgments. They are computed from those judgments and from what each proof names, and the runner keeps working from the judgments themselves.

A statement is **proved** when review found correct a proof of it, and every statement that proof names is proved in the same way. A proof that review found correct counts here also where review did not accept it, because a simpler or more explanatory proof is wanted. That wish stays beside the statement as a phrase of its own. A statement is **disproved** when a statement that Lean confirmed to be its negation is proved. If a proof in that argument is held for improvement, the view says so. Only a settled negation removes the original statement from the remaining work and marks other proofs as depending on a refuted premise. A statement that is neither is **open**. Two kinds of element count as proved without a review, because Lean has checked a complete proof of them. They are the elements the instance began with whose Lean proof is complete, and the theorems an organizer proves in Lean, including agreements and private lemmas made public.

| Words | What they say |
|---|---|
| `proved; formally verified in Lean` | Review found the proof correct and accepted it, the same holds of everything the proof rests on, and the proof is complete in Lean from the allowed axioms. |
| `proved; not yet formally verified in Lean` | As above, except that the proof, or something it rests on, is not yet complete in Lean. A formalizer supplies that Lean proof where the root rests on the statement. |
| `proved; a simpler or more explanatory proof is sought` | Review found the proof correct and did not accept it. It can still clearly be made simpler, or it shows part of the statement only by a large computation that gives no account of why that part holds. The verdict line of the view gives review's reason. |
| `proved; a simpler or more explanatory proof is sought for part of the argument` | Review accepted this deduction. The premises have correct proofs, but review still seeks an improvement somewhere in their proofs. Inspect the premise in question for the reason. |
| `proved by another proof; a simpler or more explanatory proof is sought for part of the argument` | The statement is proved through a further declaration of the same statement, and not through the proof its own declaration carries. It is not yet settled, because a simpler or more explanatory proof is sought somewhere in the argument that proves it. In the view of the statement, the line goes on to say what its own proof does. |
| `open` | The statement has no proof. On the line of another proof of a statement, the same case reads `no proof`. |
| `open; follows from open statements` | Review found correct a proof that derives the statement from other statements, and some of those are open. Where the view names them, it reads `follows from` followed by their names. Where review also asks for a simpler or more explanatory form of this derivation, the line adds that phrase. |
| `open; the proof has a gap or an error` | Review found a gap or an error in the proof. |
| `open; the proof is not yet confirmed` | No review has found the proof correct, because none has judged it yet or because review could not decide. |
| `open; the proof uses a disproved statement` | The proof names a statement that has been disproved since, so the statement needs another proof. Where the view names the statements, it reads `the proof uses` followed by their names. |
| `disproved` | The negation of the statement, as Lean confirmed it, is proved and settled. Where the view names the elements that carry that proof, it reads `disproved by` followed by their names. |
| `disproved; a simpler or more explanatory proof of its negation is sought` | The negation is proved and not yet settled, because a simpler or more explanatory proof is sought in the argument that proves it. |
| `contested: both it and its negation have been proved` | Review confirmed arguments for both sides. One must be wrong. Raise the conflict for investigation. If accepted proofs would settle both sides, the runner excludes both as premises until the error is resolved. |

A statement whose words are `proved` followed by one of the two phrases about Lean is what the guides call **settled**. Its proof and everything beneath it are accepted, so no research on the statement remains, apart from the formal proof that a formalizer may still supply. The work that remains for the root is every line of the frontier whose own proof is missing, has a gap or an error, is not yet confirmed, uses a statement disproved since, or is correct while a simpler or more explanatory proof of it is sought. A line that follows from open statements, or that asks for a better proof only for part of its argument, leaves the work to the statements beneath it, and the frontier shows those.

These words are about the proofs in this canon. A statement that is open here may be settled in the literature, and one that has no proof here is no evidence that the question is open elsewhere. Where review could not finish judging a proof, the words say that the proof is not yet confirmed, which is no claim that it is wrong.

### The view of one element

The view of one element begins with its line and continues as follows. In this example the proof of `Tri.tri_succ`, on which the closed form rests, was found to contain an error, and an attempt is now proving that statement again.

```text
Tri.two_mul_tri · theorem · unit · open; follows from open statements — Twice the n-th triangular number equals n (n + 1).

Lean          Tri.two_mul_tri (n : Nat) : 2 * Tri.tri n = n * (n + 1)
source        canon/lean/Tri/Closed.lean, lines 9-12
short name    closed form of the triangular numbers
statement     open; follows from Tri.tri_succ
this proof    follows from Tri.tri_succ
proof form    written in the record; its Lean proof ends in sorry
rests on      Tri.tri_succ (open; the proof has a gap or an error)
objects       Tri.tri
used by       Tri.tri_even (open; follows from open statements)
axioms        sorryAx
verdict       for statement 4439448776366754703-10165027665383847897: review found the proof correct and accepted it (c6513270e269e0d37f2a74de452e6b438)
              The induction is correct, and its step uses exactly the recurrence that Tri.tri_succ states.
under way     s9531985d5d9dc9f81818e811892f902b (attempt, producing): A correct proof of Tri.tri_succ, the recurrence T(n+1) = T(n) + (n+1), from the definition of Tri.tri, so that the closed form Tri.two_mul_tri becomes proved.
approach      pairing: Pairing the terms from both ends — stops: The work ended at the term-by-term addition, and nothing was shown to stand in its way. `Tri.tri_reverse` gives the sum in reverse order, and the next step needs $\sum_{k=0}^{n} k + \sum_{k=0}^{n} (n  ...

record parts  statement, explanation, proof, approaches (read one with --part, all with --full; --part source prints the Lean text; --approach <key> prints one approach entry)
```

| Line | What it says | Where it comes from |
|---|---|---|
| `Lean` | The statement as Lean prints it. | The compiled library. |
| `source` | The file and lines of the declaration. | The compiled library. |
| `short name` | Shown when the header of the record has `short`: the short name it gives the element. | The record. |
| `statement` | Where the statement stands, through any of its proofs, in the words of the table above. In the view of another proof of a statement, the line begins with the name of that statement. | Computed. |
| `this proof` | What the proof of this declaration does, apart from the other proofs of its statement: `proved` with its formality, `follows from` the open statements it rests on, `the proof has a gap or an error`, `the proof is not yet confirmed`, `the proof uses` a disproved statement, a simpler or more explanatory proof sought, or `no proof`. | Computed. |
| `proof form` | `complete in Lean`, with whether the proof is formally verified from the allowed axioms together with everything it rests on; `written in the record; its Lean proof ends in sorry`; or `none`. | The compiled library and the record. |
| `rests on` | The statements the proof names, each with where it stands. | The compiled library and the published judgments. |
| `proofs` | Shown when the statement has several proofs: all of them, each with what it does. | The records. |
| `objects` | The definitions of the canon that the statement or the proof uses. | The compiled library. |
| `used by` | The elements whose proofs name this one and the definitions whose bodies use it, each with where it stands or, for a definition, its kind. The first forty are named, then the number of the rest with the command that lists them. | The compiled library. |
| `stated with` | For an element that statements mention: how many do, and the command that lists them. | The compiled library. |
| `library` | The theorems of the imported library that the declaration uses. | The compiled library. |
| `axioms` | The axioms the proof depends on through everything it uses, as Lean reported them for the declaration. It is the list that `#print axioms` prints. `sorryAx` means that this proof, or a proof it rests on, ends in `sorry`. | The compiled library. |
| `verdict` | Review's judgment: the Lean statement it was made of, what review found of the proof, and the change that carried the judgment or, once a later review has judged the proof again, that review followed by the change that brought the proof. The reason follows on the next line. | Review. |
| `contested` | Shown when accepted proofs would settle both sides. Neither may serve as a premise until the conflict is resolved. | Computed. |
| `disproved by` | Shown when the negation of this statement is proved and settled: the elements that carry that proof. No work on a disproved statement remains. | Computed. |
| `questions` | The questions whose statement, grounds or understanding so far name this element between backticks. | The questions. |
| `concern`, `later review` | Each concern about the element with its status, and each finding of a later review. One that is about a proof the element had before its present one has `raised about an earlier proof`, for a concern, or `about an earlier proof`, for a finding, beside its status. | Review. |
| `under way` | One line for each pipeline whose current work names this element or its statement, or whose formalizer was given it: the producing session, the role and the stage of the pipeline, and the objective as the work's description states it. The board shows the rest of that description. | The board. |
| `approach` | One line for each approach tried: its identifier, its title, and the first two hundred characters of where it stops. | The approach entries. |
| `approaches` | Shown in the view of a declaration that is another proof of a statement on which approaches were tried. Their entries stand under the statement's own declaration, so this view has no `approach` line for them. The line gives their number and the view that lists them. | The approach entries. |
| `record parts` | Which parts the record has, and how to read them. | The record. |

The `verdict` line says what review found in one of these forms: `review found the proof correct and accepted it`, `review found the proof correct and did not accept it: a simpler or more explanatory proof is sought`, `review found a gap or an error in the proof`, `review did not decide whether the proof is correct`, or `review had no proof to judge`. The last is the verdict on a definition or on a statement without a proof, and its reason gives what review judged of the definition or of the statement itself.

The view of a definition has no `statement`, `this proof`, `proof form` or `rests on` line. It shows the Lean text of the definition instead, since the body of a definition is what the definition says.

The Lean source of a statement is opened in two situations. One is to read or change the body of a formal proof. `view <element> --part source` prints it, and the `source` line gives the file. The other is a judgment of fidelity that needs more than the printed statement, for example what an implicit argument that the printed form omits is, or what a notation stands for. That judgment belongs above all to review, and it may need a compile.

### The listings of the index

The first line of `index` gives the revision, which is the number of the latest publication. After the name of the library it gives the number of folders directly under the library and the numbers of modules and of elements in the whole canon. The name of the library, given to `index`, prints the folder level. A name that is neither a folder nor a module, the name of an element included, is an error.

## Searching the canon by meaning

The search answers a question about the canon that you put in your own words. It reads the canon, the approaches tried on its statements, the understanding so far of its questions and the work of other sessions that is not yet published, and it writes an answer for each question you ask, in a file of its own, with what bears on that question.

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
| `--file <file>` | Required. A request file, a UTF-8 text file that states one question. It is not empty and holds at most 20,000 characters, since it is read together with a part of the canon. A relative path is taken from the current folder of the shell that gives the command, which need not be the session folder the array names. Give `--file` once for each question. Each question is read in a turn of its own and has an answer of its own. |
| `--folder <name>` | Narrow the canon that is read to a folder, with every module beneath it, or to a module. The option can be given several times. A narrowed search reads those parts of the canon, the approaches tried on their statements and the unpublished work. |
| `--history` | Also read the history of the elements in the scope, the files under `canon/history/`, which hold the texts that later texts replaced. A search does not read them otherwise. |

### The request

Write a request as you would put a question to a colleague who knows the canon and has not followed your work. State one matter, with what you want to know about it, the objects it concerns as you define them, and its statement in Lean where you have one. A request that lists several matters is read as one, and its hits come back without saying which matter each answers. When you have several matters, write each into a file of its own and give them all in one command. The readers then read each part of the canon for all of them, and each question is answered as fully as if it had been asked alone.

Where you know which definitions of the canon your matter involves, write their full Lean names in the request, such as `Tri.tri`, or the names of the definitions your Lean statement uses. The search then points the reader of each part of the index to the elements whose Lean uses the most of those definitions, as the next section describes. A short form of a name is not enough unless it looks like a Lean name, so write the name in full. A question in words alone is still a good question, since you often do not yet know the canon's names for what you need, and the readers follow the mathematics wherever it is filed.

When you already know a result and do not want it back, say so in the request, for example "I already know `Tri.two_mul_tri`". The readers then leave it out. An element that your request names and that a reader still returns stands at the end of the hits in the canon, marked as named in your request.

A question is bounded when you can say where in the canon its answer would be filed, because it asks about an element or an object you can name, or because the descriptions of the folder level tell you which few folders it belongs in. Give such a question its scope with `--folder`. A narrowed search reads less and answers sooner. Name whole folders and not only the modules you have just read, since a search of what you have read returns what you have read. A search makes no claim about the parts of the canon it did not read, so where you cannot say where the answer would be filed, search the whole canon.

### What is read, and by whom

The search divides what it reads into parts and gives each part to one **reader**. A reader is a single conversation with a model that has no tools. It is given its part and the questions and nothing else, and it names what in its part bears on each question. It takes the questions one after another, each in a turn of its own.

The readers of the canon read its index in full for the scope. Each part gives the description of each folder, the line of each module, and for each element its one-line form from the views together with its Lean. For a statement, the Lean is the statement as Lean prints it, with the full names of the definitions it uses. For a definition, it is the Lean text of the definition as it stands in its module, followed by the full names of the definitions of the canon that it uses. A definition whose Lean text is longer than 60,000 characters, such as a table of data, is given by its signature and the length of its text. At the head of each part stand the definitions that the elements of the part use, directly or through other definitions, and that are filed elsewhere in the canon, each in the same form with the module it is filed in. A reader can therefore follow a notion through its definition even where that definition is filed in a part of the canon that the reader does not read, or outside the scope of a narrowed search. A reader's instructions ask it to work out which notions of the canon your request involves, follow them through their definitions in both directions, and judge each element by what its Lean states, also where seeing the match takes a step of reasoning.

When your request names definitions of the canon, the reader of each part of the index is also told which elements of its part use the most of those definitions in their Lean. The list only says where to begin reading. It judges no mathematics, and the reader still reads the whole part, because what a request needs can stand in an element that shares no name with it.

Both kinds of help come from searches in one research on convex polygons among points in the plane. A set of points ordered from left to right is a cup when every increasing triple in it turns up, and a cap when every increasing triple turns down. No triple can do both, so a cap inside a cup has at most two points. Six searches asked, in various words, for this bound. The canon already held `SmallRows.cap_width_one_iff_cup`, which says that for a drawing in general position a set has cap width at most one exactly when it is a cup. Its line was the following.

```text
SmallRows.cap_width_one_iff_cup · theorem · step · proved; formally verified in Lean — For every subset of labels in a general-position drawing, cap width at most one is equivalent to all increasing triples turning up.
```

The definition of width says that every cap in the set has at most a + 1 points, so the equivalence read backwards with a = 1 gives the bound at once. In that research the readers saw only the description, without the Lean statement `Ranks.Width (Lens.down p) D 1 ↔ Cups.Mono (Lens.up p) D` and without the body of `Ranks.Width`, and they returned the lemma in two of the six searches. In each of the six, the lemma was among the elements whose Lean used the most of the definitions the request named. A good answer gives the lemma together with its difference in scope. The lemma assumes general position, and the elementary argument with strict signs does not need it.

Further readers read the approaches tried on the statements of the scope, every entry whole, each block of entries under the Lean statement they were tried on. This includes the approaches tried on statements that have been proved since, because what an approach found about a method can bear on other work after its own statement is settled. In a search of the whole canon, readers also read the understanding so far of every question but `q0`, which you received when you started.

Others read the unpublished work of other sessions, in a narrowed search as well. For every producing session that is still at work, they read its report as that session last wrote it. For every pipeline whose work is with a peer, under review, or accepted by its review and waiting for its turn to be published, they read the report of its producing session and, once the work has reached review, the self-descriptions of the records of the frozen candidate, each with its Lean statement.

Search leaves out your own pipeline. While you are producing research, it also skips the parts your task submitted, since you have them in front of you. Each submission has a pipeline of its own. If you are its peer or reviewer, search can return the submitting task’s report. The same result in both places has a single source.

The peer for the whole task starts after the submissions and their follow-ups have finished. Check the outcomes listed in the assignment and consult the published changes. Work that has reached publication no longer appears among the unpublished reports.

### The answer

When the search has ended, the command prints a short list. Its first line gives the revision the search read, the model that read it and the time. A line that begins with `Incomplete:` follows where a part could not be read. Then comes one entry for each question, with the path of its answer file and the number of hits in each section.

```text
Search of the canon · revision 14 · read by claude/sonnet at medium effort · 2026-12-13 19:40

Each question has an answer file of its own. Read every answer whole before you act on its matter: within a section the hits that their readers judged closest come first, and what changes your course can stand anywhere, as another session's refutation, a hypothesis that a theorem needs, or an approach that stopped where you are about to begin.

- Question in <session folder>\work\need.txt: <instance>\runner\search\s-0f21ddb66cad4a26-r14\answers\1.txt
  hits: 1 in the canon, 1 among the approaches tried, 0 in the understanding so far of questions, 1 in unpublished work
```

The answer file stands by itself. It gives the revision and the readers again, the question it answers, its hits, and at its end what was read and what was not. The hits stand in sections, in this order: the canon, the approaches tried, the understanding so far of questions where the search read any, the unpublished work not reviewed, the work accepted by its review and waiting to be published where there is such a hit, and the history where it was asked for. Within a section, the hits that their readers judged closest come first. This is the answer to the request of the list above.

```text
Search of the canon · revision 14 · read by claude/sonnet at medium effort · 2026-12-13 19:40
Question in <session folder>\work\need.txt: Is a lower bound of the n-th triangular number by n^2/2 known, or a closed form from which it follows at once? I work with `Tri.tri`, the sum 0 + 1 + ... + n.

Hits in the canon (1)

- Tri.two_mul_tri · theorem · unit · open; follows from open statements — Twice the n-th triangular number equals n (n + 1).
  filed in Tri.Closed
  why: It states 2 T(n) = n (n + 1), which gives T(n) >= n^2/2 at once. It is open, because its proof derives it from Tri.tri_succ, whose proof review found wrong, so a bound taken from it rests on Tri.tri_succ as well.

Hits in approaches tried on statements of the canon (1)

- approach pairing on Tri.two_mul_tri: Pairing the terms from both ends
  the entry, 1087 characters: view Tri.two_mul_tri --approach pairing
  why: It tried to prove the closed form without Tri.tri_succ, by adding the sum to its reverse, and stopped at an identity of finite sums that nobody has stated yet, with nothing shown to stand in its way.

Hits in the understanding so far of questions (0)

Hits in unpublished work (1), not reviewed

This work is not in the canon and no review has judged it. A hit says that the work exists; check it yourself before you rest anything on it.

- session s9531985d5d9dc9f81818e811892f902b · attempt · still being produced · not reviewed
  report <instance>\sessions\s9531985d5d9dc9f81818e811892f902b\output\report.md
  where: the section "A corrected proof of the recurrence"
  why: The session is proving Tri.tri_succ again. If that proof holds, Tri.two_mul_tri is proved and the bound follows.

Read:
- 212 of 212 elements in 31 of 31 modules: the whole canon
- the approaches tried on 9 elements of that scope
- the understanding so far of 3 questions
- the unpublished work of 2 sessions
Not read:
- the canon's history, which holds the replaced texts: not asked for; --history adds it

A search can miss: that it found nothing is no evidence that the canon holds nothing on the matter. The descent returns the whole of a scope: `index`, then `index <folder>` and `index <module>`.
```

The answer abbreviates commands in the same way as this guide. Use the command array in `input.json`, which includes the session folder after `view`, and append `Tri.two_mul_tri --approach pairing` to that command.

A hit in the canon gives the element's line, the module it is filed in and its reader's sentence. A hit among the approaches gives the key and the title of the entry, the statement it was tried on, the length of the entry with the command that prints it, and the reader's sentence. It holds no text of the entry, because what bears on your question can stand in any part of an entry, and one part of one entry can be thousands of characters. A hit in the understanding so far of a question names the question and the command that prints its text.

The reader's sentence is its own account of what the hit states and how it bears on your request. Readers are asked to say where a hit differs from what you need, such as a hypothesis your request does not have, a narrower case or a weaker conclusion. A sentence can still leave out such a difference, so read the thing itself before you rely on it. Open an element with `view <element>`, see what stands beside it with `index <module>`, and print an approach entry with the command the hit gives. Of an approach, the sentence tells you which entries concern what you are about to do. What the approach established, where exactly it stops and whether that stop was shown you read in the entry itself.

A hit in unpublished work names the producing session, its role, the stage of its work, and where in that work the reader found the match. The report of a session is as a rule `sessions/<session ID>/output/report.md` under the instance folder. A report that is still being produced was read as it stood when the search began, and its session may have changed it since. A part that a task submitted while it goes on, or that a review or the operator submitted, is named by the folder of the submission with the role `submission`, and its report is `output/report.md` in that folder. Work that its review has accepted and that waits for its turn to be published has a section of its own. Such a hit tells you that another session has been at this point, so that you can coordinate with it or build on its published result later. It is not in the canon, your proofs cannot name it, and you check it yourself before you rest anything on it.

`Read:` and `Not read:`, at the end of each answer, say what was read and what no reader examined, with the reason. An element under `Not read:` was not judged at all, which differs from an element that a reader saw and did not name. Where a part of the search could not be read, a line that begins with `Incomplete:` stands under the first line of the list and of each answer, and says how to have the part read.

### Reading the answers

Read every answer file whole, from its first line to its last, before you go on with its matter. A hit that changes what you should do can stand anywhere in it. It can be another session's refutation of the conjecture you are about to use, the hypothesis that makes a theorem unusable for your case, or an approach that stopped exactly where you are about to begin. In the six searches described above, the lemma that answered the question came back twice. In one of the two, its line stood more than nine hundred lines into a combined answer to many questions, and the session that asked read the beginning and some headings and never saw it. Each question has a file of its own so that its answer can be read whole. Nothing checks that you read it, and the reading is your responsibility.

Read a long file in consecutive portions when your tool shows only part of what it prints, and go on until you have reached the end. A command that prints the beginning and the end of a file can show its closing lines while it leaves out the middle, so seeing the last line of an answer is no sign that you have read the hits before it.

The answers stay in the search's folder after the search has ended, also after the instance's cleanup. When another session will go on from your work, your report can name the answer files that the work to come needs, and a session that finds one named can read it before it asks the same question again. What such an answer cannot hold is what has been published since, which `log` shows.

### How the answer reaches you

The command starts the search in a process of its own and waits until the answers are there, however long that takes. Then it prints the list and exits with 0. A search of the whole canon takes a few minutes, and longer when many searches are asked at once. Its own wait has no limit, so what can end it before the answers are written is the time limit of the shell that runs it. Give the command in a way that keeps the shell waiting as well.

- In a Claude session, give the Bash tool the longest `timeout` its description allows. The description of the tool states it as two hours (7200000). A command that runs past its timeout is not ended. The tool moves it to the background, where it goes on waiting, and tells you when it has ended, with the file that holds what it printed. Read the list there when you are told, or give the same command again, which waits on the same search and prints the list.
- In a Codex session, send what the command prints to a file, with the command itself, because the shell tool shows only the beginning and the end of a long output and keeps nothing of what stood between them. The tool returns from a command after a short wait while the command goes on, and gives you the session of the running command. Wait on that session, without input, until the command has exited, and then read the file. Each wait can be as long as the tool allows, and when one returns while the command is still running, wait again.

Until you have read the answers, do not begin on the matter you asked about. The answers are what tell you whether that work, or part of it, is already done.

A command that the shell or an interruption ends before the answers are written leaves the search running. When the search has ended, the runner hands you a message that gives the list of the answer files, or the error with which the search ended, as [Tools and working files](tools.md) describes such messages. The message comes into your own conversation also for a search that a sub-agent of yours gave from your session folder. The same command, given again, prints the list whether or not that message has come.

The same request files, holding the same questions, with the same `--folder` names and the same `--history`, asked again from your session, are the same search. While that search is at work, the command waits on it. Once it has ended, and as long as nothing has been published since it began, the command prints its list again and reads nothing. An incomplete search is printed once. The command given after that reads only the parts that were not read and writes the answers again with them.

After a publication, the same request is a new search of the canon as it then stands. There is one exception. A search whose list no command has printed yet, as when your command was ended before the answers came, is printed by the next command, and the list then says under its first line when the answers were made and how many publications have come since the search began. A request in other words is a new search at any time.

The command exits with 0 when it has printed a list, for a complete search or an incomplete one, and with 1 on an error, which it prints as a JSON object with the key `error`. Two of these errors are no fault of your request. One says that a publication is being put in place and that no runner of the instance is at work to end it. The same command ends in this error until a runner is at work again, and starting one is the operator's part. The other says that the process doing the search ended without an answer. The same command starts the search again, and that search keeps what had been read. An error that says the canon's files differ from its index is likewise no fault of your request, and it is for the operator to resolve.

### What a search costs

A search costs little in money, as the common introduction says under "Reading the canon". What it adds to your conversation is what you read of it. The printed list is short, and each answer file you read whole enters your conversation in full. An answer is kept economical. Each hit takes a few lines, with the element's line, where it is filed and its reader's sentence, and no Lean text or approach entry is reprinted in it. Its length therefore follows from how much bears on the question, and an answer with many hits is long because each of them may matter to you.

## Occasions for reading

At each of the occasions below, ask the search about the matter in your own words and read its answers before you work the matter out. Then use the descent and the traversals to see the whole of the part of the canon where the hits stand, and what the canon states about the elements you already know. These are the occasions that come up most often. The same holds at the start of every piece of work you begin, including a new piece of work within the same session, and wherever else your work raises a question that the canon may answer.

**When you take something on.** Read the element in full with `view <element> --full`, which gives its Lean statement, what its record says of it, review's verdict and reason, and the approaches tried. A statement on which many approaches were tried is the exception, since `--full` prints every one of their entries whole. For such a statement, read the plain `view <element>`, which lists each approach with its key and the beginning of where it stops, read the parts of the record with `--part`, and print with `view <element> --approach <key>` the entries that bear on what you intend.

Then, for each definition on the `objects` line of the view, run `list --about` with that definition. This is the reading the common introduction asks for, and it shows you whether a piece you were about to build is already there, and under which name. `list --uses <element> --deep` shows what the statement already rests on, and `list --used-by <element>` shows what depends on it. The `source` line of the view gives the file of the module the element stands in, `canon/lean/Tri/Closed.lean` for the module `Tri.Closed`, and `index` with that module, and with the folder above it, shows what the canon files beside it.

For a question, `question <question>` gives the grounds on which it was asked and the understanding so far. A search with what the question asks and the angles you have in mind finds what bears on them across the canon.

**Before you work something out.** Before you prove a lemma, build a construction, introduce a definition or follow an idea of your own, give the search what you are about to work out, in your own words, with a Lean statement and the names of the canon's definitions where you have them. This is where the search is needed most, because you do not yet know the name or the wording under which the canon would hold what you are after. A lemma about an object is also found from the object, with `list --about` and its definition. `index <module>` with the module in which a hit is filed shows what stands beside it. The folder level in your starting context names the folders with what each holds, and `index <folder>` gives the lines of the modules in a folder. These commands cover the instance's own library. The imported library is searched by its own means and is used directly, without an element. [Lean](lean.md) opens with where its sources lie.

**Before you present something as new.** Give the search the result in your own words and in Lean. A search of the whole canon reads every element by its description and its Lean, and it is the one reading that also covers the work other sessions have not yet published. What a search finds is worth having. That it found nothing shows only that its readers named nothing, so an empty answer is no ground for saying that a result is new.

Look as well at what the canon states about each definition your statement uses. The result, a stronger one or an equivalent one may be there. Descend into the folders where such a result would be filed and read the lines of their modules. Because a descent and a traversal return the whole of what their rule selects, you can say exactly what you examined, for example that `list --about Tri.tri` returned fourteen elements, that `index Tri.Bounds.Lower` returned five, and that none of them bounds the sequence from below. A reviewer can run the same commands.

Before you define an object, look for a definition the library already has, in the canon and in the imported library. A declaration that a module marks `private` stands in no index, and no search reads it. A text search of the Lean sources under `canon/lean/` finds it.

**When you are stuck.** The difficulty you are stuck at may have been met elsewhere: in another part of the canon under other names, in an approach tried on another statement, including a statement that has been proved since, or in the work of a session that is still being produced or is with a peer or a review. Ask the search about the obstacle in your own words. It reads the whole index, the approaches, the understanding so far of the questions and that unpublished work for it. Read the approaches tried on your statement and on the statements near it, which are those beside it on the frontier and those that `list --used-by` returns. Read the understanding so far of `q0` again, which says where the difficulty of the problem as a whole is thought to lie. `log` shows what has been published since you started, and review's assessment of a change, which `log <change>` prints, says what kind of work has moved the research and what has not.
