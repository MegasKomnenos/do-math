# The written texts of the canon: records, approach entries, understanding texts and descriptions

Beside its Lean library the canon keeps what Lean cannot hold. Each declaration has a record, each statement carries the approaches that were tried on it, each question has its understanding so far, and each module and each folder has a description. The common introduction says what each of these is for. This guide gives the form of each text, the standard it is written to, and how it is written for the session that will read it.

## The record

A record is a Markdown file. It begins with a header between two lines `---`, in which each line has the form `key: value`. It continues with parts, each under a heading of the second level.

```markdown
---
weight: unit
short: closed form of the triangular numbers
---
## Description

Twice the n-th triangular number equals n (n + 1).

## Statement

For every natural number $n$, $2 (0 + 1 + \dots + n) = n (n + 1)$.

## Explanation

The statement is written with the factor 2 on the left so that no division of natural numbers occurs. `Tri.tri n` is the sum up to and including $n$, so `Tri.tri 0 = 0`.

## Proof

By induction on $n$. For $n = 0$ both sides are $0$. For the step, `Tri.tri_succ` gives $T_{n+1} = T_n + (n + 1)$, so $2 T_{n+1} = n (n + 1) + 2 (n + 1) = (n + 1)(n + 2)$.
```

The proof names `Tri.tri_succ` and gives the equation it supplies. That step reads the same way if `Tri.tri_succ` is later proved, corrected or formalized. Describe each premise by what it contributes to the argument and not by how it stands when you write. A sentence saying that a premise is not yet proved stays in the record after the premise has been proved, while the view of the element shows where each premise stands now. When a change of status is itself worth recording as history, identify the revision at which it occurred.

The header has these keys, and a key outside this list is rejected.

| Key | Content |
|---|---|
| `weight` | Required. `unit` or `step`, by the criteria of the next section. |
| `short` | A short name of a few words. The frontier shows it in place of the self-description, and the dependency map of the research, which a script draws from the canon, uses it as the label of the element. |
| `proves` | The name of a statement of which this declaration is another proof. |
| `refutes` | The name of a statement whose negation this declaration states. |
| `source` | For a result taken from the literature, the key of its entry in the bibliography. |

A record has `proves` or `refutes`, never both. [The candidate change](change-format.md) explains when a declaration enters with one of them and what Lean has to confirm about it.

The parts are the following. Each may occur at most once, in any order, and their headings are exactly these. Nothing may stand before the first heading, and any other heading of the second level is rejected, so inside a part use headings of the third level and below.

| Part | Content |
|---|---|
| `## Description` | Required. The **self-description**, which says in one or two lines what this element is. |
| `## Statement` | The statement in natural language, or for a definition, the definition in words. |
| `## Explanation` | What belongs to this object: what the statement says about it, why it can be expected to hold, why a definition was chosen in this form, and how the Lean form corresponds to the mathematical one. |
| `## Proof` | The proof in natural language. |
| `## Literature` | For a result taken from the literature, the source, how much of it was read, and where the statement stands in what was read. For a statement that works of the literature pose or have earlier results on, those works, each cited by its key, with what it has of the statement and how much of it was read. |

The self-description is the only part of the record that views of many elements show, so it has to be understandable without the rest. It is the lowest level of the index of the canon. Together with the element's Lean, it is all that a search reads of the element itself. Of a statement the search also reads the approaches tried on it. Say what the statement asserts or what the definition defines, completely enough that a session looking for that fact recognizes it, also a session that does not yet know the canon's names for the objects involved. The self-description is not the place for the element's history or for its role in some proof. A description such as "a lemma for the main estimate" tells a session that is choosing what to open nothing about the element.

A statement counts as having a proof when its Lean proof is complete or when its record has a nonempty `## Proof`. Whatever stands under that heading is therefore offered as the proof, and review judges it as one. For a statement established by an exact computation, the proof is the account of that computation: what was computed, over which range and in which arithmetic, with the code and its output among the files of evidence. An idea of why the statement should hold belongs under `## Explanation`. An argument that got part of the way belongs among the approaches tried, described below.

The explanation follows a criterion the user gave, that an explanation which is attributed to a mathematical object is kept with that object. The reason a definition counts from zero is kept in the record of that definition. What a lemma shows about a sequence is kept in the record of that lemma, and not in the record of the theorem in whose proof the question first came up. An account of how a session arrived at the statement does not belong to the object. What does belong to it may well have been learned on the way. That a weaker form fails, with the case in which it fails, is something a reader of this element needs.

## Weight: units and steps

The weight of an element says how it stands in the structure of the mathematics. A **unit** is a result that someone describing how the proof goes would name. It is obtained in one place and handed to another as an input. A **step** is a result that lives inside one proof and exists because that proof was written in pieces.

Several things are made from the weight. The frontier passes through a step that is not itself work that remains and has one proof only, and shows what that step rests on in its place, so that the view stays at the level of the units. The reading commands can restrict a list to units. The dependency map of the research draws units and folds each step into the connections that pass through it. The paper that presents the result, which is produced once the root is settled through a formal proof, numbers units and absorbs steps into the proofs that use them. In none of these is a step lost. It remains an element, proofs name it, and a traversal that selects it returns it.

The choice matters because the same body of results gives very different pictures. If every lemma is a unit, the picture is the whole dependency graph, and the structure of the proof is buried under hundreds of entries. If only the root and the last derivation of it are units, everything between them is hidden. The level to aim at is the one at which an author describes the structure of a proof, made of the results that are named when someone says what a result rests on and where it is used.

Four signs point toward a unit.

- A proof of the root, or of another unit, names the element as one of the pieces from which that result follows, and an account of how the proof goes mentions it by name. The understanding so far of `q0` and the natural-language proofs of the elements near the root are such accounts.
- The element is where the proof's guarantees come from, because it is taken from the literature or its truth rests on a computation. Which computation and which cited theorem a conclusion stands on is part of the structure of a proof, so such an element is a unit even when a single proof uses it. A lemma of the same size that is not on such a chain may well be a step. The difference is intended, and an element of this kind is not made a step for lacking the other signs.
- The element gathers the results of several units into one result and hands that on. If it were folded, the inputs it gathered would be scattered over separate connections.
- Proofs in two or more parts of the library, in different folders of modules, rest on it. If it were folded, the flow from one part to the other would no longer be visible.

Other features point toward a step.

- A technical lemma that only one proof uses, in the same part of the library.
- A numerical inequality, or a tool, set up to certify a computation.
- A corollary or reformulation that restates the result of one unit in other words.
- The stages into which one proof was divided for writing.

A definition is judged by the same question. The objects the root speaks of, and an object that several results are about, are units. A device introduced for one proof is a step.

Folding a step that nothing else uses means that the picture no longer shows that input. This alone is not a reason to make it a unit. If every basic input were shown, the level would be lost.

An element that no proof uses yet is judged by the role it would have. A conjecture on which a route depends, and a counterexample that closes an approach, are results a session describing the state of the problem would name. An observation recorded only as the grounds of another element is not.

The signs are material for a judgment and not conditions. A result that an account names can still be a short identity used once, and a result that shows none of the signs can be one that several proofs call by name. Read what the element does in the proofs that use it and decide whether it is handled there as a unit of the structure. The author of the record writes the weight, review judges it, and a later record can correct it when the element's role has become clearer.

A step is a public element with a record, and it differs from a private declaration in the Lean source, which is no element at all. [The canon](canon.md) says under "Elements" when a declaration is kept private.

## Approaches tried

A statement carries the approaches that were tried on it, one file for each approach, at `approaches/<Name>/<id>.md`. The entries stay after the statement has been proved, because what an approach found about a method can bear on other work after its own statement is settled. `<Name>` follows the name of the statement the approach was aimed at. `<id>` is a short identifier of letters, digits, `_` and `-`, beginning with a letter or a digit. The first author of the entry chooses it, and it is kept when the entry is replaced. A new entry takes an identifier that no entry of the statement has. Where another publication has put an entry under the same identifier in the meantime, the runner does not put yours over it, as [The candidate change](change-format.md) says under "Written texts".

This is an entry as a peer writes it.

```markdown
---
title: Pairing the terms from both ends
sessions: s36f675cc81e74ef5e8e25d940ed90475, s6b0d549b6f03675a1600a35a099950d8
---
## Idea

Add the sum $0 + 1 + \dots + n$ to the same sum taken in reverse order, term by term. The $k$-th pair is $k + (n - k) = n$, and there are $n + 1$ pairs, so twice the sum is $n (n + 1)$. The argument does not use `Tri.tri_succ`.

## Established

`Tri.tri_reverse`

## Where it stops

The work ended at the term-by-term addition, and nothing was shown to stand in its way. `Tri.tri_reverse` gives the sum in reverse order, and the next step needs $\sum_{k=0}^{n} k + \sum_{k=0}^{n} (n - k) = \sum_{k=0}^{n} n$, which holds in the natural numbers because $k \le n$ in every term. This identity was checked by hand and is not yet stated. Stating and proving it is the step that would come next, and nothing else is open.
```

The header has `title`, which is required, and `sessions`, the IDs of the sessions that contributed to the approach, separated by commas. These are the producing session and its peer and, in an entry that replaces an earlier one, the sessions that entry named. Where the work came as a submission, the folder of the submission is named in the place of the producing session, by its name under `sessions/`, which has the form of a session ID. The file `submission.json` in that folder says who submitted the work, a session by its ID or the operator. Where the operator submitted material taken from the instance, the report in that folder names its originals.

The parts are `## Idea` and `## Where it stops`, both required, and `## Established`, which names the elements the approach produced, separated by commas or one to a line.

At publication the runner can add a further part, `## Review`, with review's commentary on this entry. The commentary is written for a session that reads this entry. It says what review judged of the approach the entry describes, such as how far its evidence goes or what a stop that the entry reports does and does not exclude, and it keeps the observations of earlier reviews of the entry that still hold. The runner writes it with the change and the revision that brought it, in this form.

```markdown
## Review

Change cd23f0824128b2f330c5c7fd0a6a3a450 (revision 9): The reversal lemma is correct, and the identity the entry names is the only step missing. Subtraction of natural numbers is safe there, since $k \le n$ in every term.
```

Review can also judge that commentary would not help the readers of the entry, and the entry then has no `## Review` part. Review's assessment of what the change as a whole contributed stays with the change, where `log <change>` prints it. A session never writes the `## Review` part, and a candidate that contains it is refused. When you carry an existing entry further, write the complete new text without the `## Review` part of the entry you replace. Review reads that commentary in the canon, together with your text, and writes the commentary that the new text carries.

The runner also writes an entry of its own when review declines to put a proof that a candidate offered in the place of the proof the canon has, and the candidate brings no entry of its own on that statement. The entry has the key `declined-` followed by the ID of the change. Its idea gives the description of the change and the proof as it was offered, and where it stops gives review's reason for keeping the canon's proof. It has no `## Review` part.

## The understanding so far of a question

The understanding so far of a question is one file, `questions/<question>.md`, named by the question's identifier. It is free Markdown without a header. At publication the runner can add a `## Review` part at the end of a text that a peer wrote, with review's commentary on that text, as it does for an approach entry. The text a session writes therefore has no heading `## Review` of its own. The understanding of `q0`, which the organizer writes, enters without review and has no such part.

The text is replaced as a whole. The text that was replaced is kept in the question's history, as its difference from the new text, and `question <question> --history` prints it.

## The module line and the folder description

Above the self-description of an element the canon keeps a description of each module and of each folder. The three levels together are the index of the canon, which the common introduction describes under "Reading the canon". A session chooses what to open from the names and the descriptions of one level, so the description of a module or a folder decides whether the mathematics beneath it is found.

### Their form

The **module line** is the description of a module. It is one paragraph, a line or two, in the file `descriptions/modules/<Module>.md`. The **folder description** is the description of a folder. It is one or more paragraphs, with no fixed maximum, in the file `descriptions/folders/<Folder>.md`. The path follows the name, one component for each part of it. The line of the module `Tri.Bounds.Gap` is `descriptions/modules/Tri/Bounds/Gap.md`, and the description of the folder `Tri.Bounds`, which is the directory `lean/Tri/Bounds/` of the library, is `descriptions/folders/Tri/Bounds.md`.

A module line:

```text
The difference of two consecutive triangular numbers, and its comparison with n: the exact value of the difference, and the bounds on it that the estimates of this folder use.
```

A folder description:

```text
Bounds on the triangular numbers and on sums of them: upper and lower estimates, each with the range of n on which it holds. The estimates compare a triangular number with squares, with powers of two and with its neighbours.

A session that needs to compare a triangular number with a square or with a neighbouring one finds the comparison here, and so does one that looks for the range in which such a comparison fails.

Boundary: the two modules on the parity of triangular numbers were filed here with the bounds they were first used for. They are about divisibility and would belong with the folder Tri.Parity.
```

Both are plain text without a header. No line begins with `#` or with three backticks, because the text is shown inside views that have headings of their own. A module line has no empty line inside. A paragraph that begins with `Boundary:` has a meaning of its own in a folder description. It is the last paragraph, and it says in what the folder departs from a natural boundary and where the material would belong, as in the example above. [Organizer output](organizer-output.md) says under "A folder that does not follow a natural boundary" when an organizer writes one. In a module line the word has no such meaning. The canon stores each text with the blanks at the ends of its lines removed and one empty line between paragraphs, and a listing prints each paragraph on one line.

### The standard

The user who runs this research set the standard in two statements. The first says what a description has to achieve: "it should be sufficient at providing the sessions with knowledge of what it can find from that folder. rule of thumb, a session who, for any purpose, would want to and benefit from knowing what lies below must be able to be aware of that existence by the description above". The second says how a description is written: "the folder must follow a natural boundary, and the description must be able to be grown. but, it must also be written such that the folder size does not necessarily increase its description size. e.g. a topic that contains a lot of info can still be described sufficiently with simple statements, on what it is, what it is needed for, what it can do, what it is doing. etc etc". The user spoke of folders. The first statement is applied in the same way one level down. The line of a module is sufficient when a session that would want what one of the module's elements holds can tell from the line that it is there.

The first statement speaks of any purpose, and the purposes of the sessions that come later are not the purpose of the session that wrote the mathematics. A module may have been written as a step toward one proof. A later session comes to it for a base case, for a tool, for a definition it was about to introduce, for a counterexample that closes the approach it had in mind, or to see where an earlier line of work stopped. A description that says only what the material was made for serves the first of these readers and none of the others. So a description says what lies beneath as mathematics, and not as a step of the work it came from. A folder description says which objects the folder is about, which questions about them it answers or poses, and in what generality its material is stated, for which objects and under which standing assumptions. The line of a module says which objects the module is about, what is established or stated about them, and in which range or under which hypotheses.

The second statement says how this is done without the description growing with every module. A description characterises its topic, and it does not list the contents. A list of the modules of a folder has to be extended with each new module, and it tells a reader nothing about a thing that is not yet on it. The same holds for a list of the results. A description that says in turn what each module establishes is a list of the contents written as prose. Statements of the kind the user names, what the topic is, what it is needed for, what can be done with it, what is being done in it, let a reader infer whether a given thing must lie beneath, including a thing that was added after the description was written. The user's list is open, and other statements serve in the same way, such as which objects the part is about, which questions about them it answers, which kinds of result it holds, which methods it develops, and how it stands to the root. Which of them a given folder needs is a judgment about that folder.

The words of a description matter as much as its content, because the reader comes without the canon's vocabulary. A session that is looking for a fact has its own words for it, and it meets the names that earlier sessions coined only when it opens the element. A description that says what a folder holds by the Lean names of its definitions tells such a reader nothing. Say what each thing is in the ordinary language of the mathematics, and add the canon's name where a reader who does know it would look for it.

The reader of a module line is choosing among the modules of one folder, so the line also has to tell its module apart from the modules beside it. It says what this module holds that they do not.

Where a statement stands is not among the things a description says. Whether a conjecture has been proved, whether a case is still open, which result a sharper one has superseded, all change with the next publication, and the listing of the module shows them for every element as they are. A description that says them has to be corrected each time, by an organizer whom nothing sends there. That a part holds conjectures, with the derivations between them and the examples against them, is a statement about the part, and it stays true while the conjectures are settled one by one.

### The blind descent test

Whether a description leads a reader to what lies beneath is tested before the description is published. In the **blind descent test** a reader is given one level of the index, the level in which the item under test stands. It sees the names and the descriptions of the folders and the modules of that level, without counts and without anything of what lies inside them. It is also given a purpose in plain words. It names the items it would open for that purpose, those whose name and description give it a reason to expect the purpose met there and no others. The description passes for the purpose when its item is among them. The reader is a model without tools that has been given the level and the purposes and nothing else, so it cannot know more than the descriptions say. The writer of the description supplies the purposes and has the test taken. A module line is tested on at least one purpose and a folder description on at least three different ones. [The candidate change](change-format.md) gives the file of the purposes, the command and its receipt under "The blind descent test".

The test is taken at the level, among the neighbours. A description can be accurate and still fail, because the description of the folder or module beside it reads as the better place for the purpose. That failure is a true finding about the level, since a session with that purpose would have opened the neighbour.

What the test shows depends on whether the purposes are fair. A fair purpose is drawn from what lies beneath. Take an element of the module, or a module of the folder, and write what a session would be looking for, or about to work out, when that element is what it needs. Write it in the words such a session has before it has found the element, which is its own description of the mathematics, without the name of the declaration, the name of the module, or the phrases of the description under test. A reader that is handed the description's own words finds the item whatever the description fails to say, and the test then shows nothing. Draw the purposes for a folder from different parts of what it holds, and include the part that is least like the rest. The standard speaks of any purpose, and the material that a description most easily fails is the material that does not fit its first sentence. A purpose also has to ask for something the item holds. When the reader does not open the item because the purpose asks for something that is not there, the purpose is what needs correcting.

When a purpose fails, the answer names the items the reader opened instead. Read them as what the level told the reader. Usually the description lacks a statement from which the need could be inferred, or it says the thing in terms that a session without the canon's names does not connect with its need. Rewrite the description so that it says what the folder or the module holds for purposes of that kind. Copying the phrase of the failed purpose into the description makes that one purpose pass and leaves the next purpose of the same kind where it was.

## Writing the texts of the canon

The texts of the canon differ from an account written from beginning to end. No reader goes through them in order. A session opens the element its work concerns and reads that element by itself, having seen of the others only a line each. Each text therefore has to do its work alone, and each kind of text has a different job.

The **statement in words** says what the Lean statement says, in the ordinary conventions of mathematics. Where the Lean form differs from it, for instance by counting from zero or by a normalization, say so in the explanation, so that a reader can pass between the two.

The **proof** is written so that it can be read for this element by itself. Refer to every other element the argument uses by its Lean name, and say what that element gives at the point where it is used, so that the reader does not have to open it in order to follow the step. Use notation the record itself introduces. Where the element has a Lean proof, the proof in the record is the same argument. When a formal proof takes a different route from the informal one it replaces, the proof in the record is rewritten to follow it. Inside the canon there is no continuous exposition of the whole proof. The proofs of the elements near the root are where a reader learns how the pieces beneath them combine, so write those proofs with that reader in mind. The understanding so far of `q0` carries the account of the whole.

An **approach entry** is read by a session about to choose how to work on a statement, and also by sessions working on other statements that meet the same method. Tell the idea plainly enough that such a session recognizes an approach it was about to take. State where the approach stops as exactly as the mathematics allows, which step fails or is missing and what would be needed to pass it. Say which of two kinds the stop is. Either it is shown, and then give what shows it, such as a counterexample, an argument, or an object that is no solution and meets everything the approach uses. Or the work ended at that step. Open the part with these two things, where the approach stops and which kind of stop it is, in a sentence or two that can be read without the rest. The view of the statement lists every approach with the first two hundred characters of this part, and a session that chooses among many approaches reads no more than that of most of them. Of a stop that is shown, say what it excludes and what it leaves open. That one estimate falls short by a logarithmic factor excludes that estimate and not the method. Where the obstacle concerns a whole method, and not only this statement, say so in terms that stay meaningful after the statement is proved another way. After that, for a stop of either kind, say what was begun and not finished, with how far it came, as the entry shown under "Approaches tried" says of its identity that it was checked by hand and is not yet stated. Then name what was seen and not tried, such as the next step or a test that would decide the matter. Whatever the approach established exactly is named in the entry as elements and is not retold there.

The **understanding so far** of a question is one text that successive sessions maintain, written as the present state of understanding. It is not an archive of everything that was ever written under the question, since the question's history is that archive. What the canon holds in an element, in an approach entry or in the text of another question is named where the argument turns on it and is not told again. The text is kept to what its question is about, for the sake of the sessions that read it.

An approach entry and an understanding text name the elements they speak of. Neither writes beside a name the words with which a view says where that element stands, such as "open; follows from open statements" or "proved; a simpler or more explanatory proof is sought". The view of the element shows these words as they are now, and words copied from it stay in the text after a later publication has changed them. The mathematics itself is another matter, and these texts are there to give it: what is proved, what is a conjecture, which case is open. Where a claim holds only if another statement does, say what it rests on, by name. "This exclusion follows from `X`, and the proof of `X` rests on `Y`" is still true after `Y` has been proved.

Write formulas in LaTeX notation between dollar signs and the names of elements in backticks. The paper that presents the result at the end is produced from these texts. A statement, an explanation or a proof that reads as mathematics in the canon is one a reader of a paper can follow as well, and a written proof that argued otherwise than the Lean proof would put into the paper an argument that Lean did not check.
