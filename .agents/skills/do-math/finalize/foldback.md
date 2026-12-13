# The last changes to one part of the library before it is frozen

The library in your folder holds what the chosen proof rests on, with `{{root}}` as its root and `{{main}}` as its main theorem. It has been simplified, arranged by subject and given records, and it is about to be frozen. After the freeze no Lean file and no record changes, and the paper, the dependency map and the README are made from the frozen library. This step is the one occasion on which the library receives what later work needs from it. The step is done part by part, a part being a folder of the arranged library, by sessions that work at the same time. Your part is `{{part}}`.

## What the step is for

Three kinds of item are collected before the freeze.

The first kind comes from the sessions that wrote the records. To tell a proof in words they followed it step by step in the Lean, and they noticed what the library itself gets wrong. In earlier packagings such findings arrived after the library had been declared finished.

The second kind comes from a draft of the paper. Before any prose is written, the paper's plan and every one of its numbered statements are drafted in the form a paper would give them, together with the displayed formulas that the paper uses as results, and each is compared with the declaration it states. Where the paper wants to say something that no declaration says, there is a gap. A classical bound that the paper states in its usual strict form while the library proves a weaker one is a gap, and so are a numbered bound that is not a declaration, inequalities stated at the paper's parameter values, and a lemma that the paper gives in general form. If the library is extended for such a gap after the paper exists, its records, the dependency map and the README have to be made again.

The third kind comes from the search for sources. The paper cites a result when a source states it in the form the library has, and otherwise proves it. When the search found a source that states a stronger or a more general form, the paper can do neither well, because the source does not state the library's form and the library does not prove the source's. Readers object to a paper that proves at length what a known theorem gives with a better constant. So the library is given the chance to state what the source states. The user's view is that the library should ideally already be stating the stronger thing.

The user's decision that this step carries out reads: "the frozen library should already start with all that the paper would need inside as written, it should be worked on such that the paper will not face a situation where it has to write something within it outside of what frozen library contains". So what the draft wants and the library can prove is proved now, as a declaration that says exactly that. What cannot be proved now is reported as not closed, and the paper will then state what the library has. Nobody opens the library again for it.

## What you are given

- `items.json`: the items of your part, in this form. Read it in full.

```json
[{"id": "g1", "from": "draft", "declaration": "Lib.tail_le", "kind": "statement", "detail": "...", "wanted": "..."}]
```

`from` is `records`, `draft` or `source`. `declaration` is the declaration the item concerns. What the other fields hold depends on `from`.

For an item from the records, `declaration` is the one a record writer's finding is about, `kind` is `hypothesis`, `conclusion`, `comment` or `other`, and `detail` is what the writer saw.

For an item from the draft, `declaration` is the one the gap is nearest to. `kind` is `statement`, `formula` or `assertion`. A `statement` item means that the paper states a numbered statement otherwise than its declaration does. A `formula` item is a displayed formula that the paper uses as a result, one to which text outside the argument in which it stands refers, and that no declaration states. An `assertion` item is something a section needs to assert that no declaration states. `wanted` is what the paper wants to say. `detail` is what the draft recorded about the gap, as a rule what the library has in its place and why the paper wants the other form.

For an item from a source, `declaration` is the one whose stronger form the source states. `kind` is `statement` or `assertion`. `wanted` is the statement of the source in the library's notation, as the session that read the source wrote it down, and `detail` names the source and the place in it.

- `part.json`: your part. `modules` are the modules you may change. `interface` lists, each with its statement, the declarations of your part that keep their names and their statements. These are the declarations that modules of other parts use and, where they lie in your part, the root, the main theorem and every declaration that the statement of either rests on, whether the statement names it or the body of a definition under the statement does.

```json
{"id": "Lib.Count", "modules": ["Lib.Count.Basic"],
 "interface": [{"declaration": "Lib.count_le", "statement": "..."}]}
```

- `lean/`: the whole library. Read the modules that your items concern in full, proofs included.
- `records/`: the records, for what a declaration means and for the notation in which `wanted` is written. You do not change them. The record of every declaration you change or add is written after this step, from the Lean.

## What closing an item means

An item from the draft is closed when a declaration of the library says exactly what `wanted` says. That means the same objects, the same hypotheses, the same ranges and quantifiers, and the same conclusion, strict where it is strict and at the parameter values it names. A session will afterwards compare the drafted text with the declaration you name, and the two have to say the same. A declaration that proves less than was wanted does not close the item. It may still be worth having. Then you add it, report the item as not closed, and say in the note what the declaration states and in what it falls short.

Some items from the draft ask for less than a declaration states. A declaration can state several things together, such as a lemma in four parts, and the paper may use two of them. A numbered statement of the paper says exactly what one declaration says, so the paper can state the two parts alone only when a declaration states them alone. Otherwise it has to state all four, and its readers ask what the other two are for. In such an item `wanted` gives the parts that the paper uses, and `detail` says which parts of the declaration they are. The item is closed by a declaration of its own that states exactly those parts and is proved from the declaration that states them all, as a rule in one line. The declaration that states them all stays as it is.

Before you prove a wanted statement, see that it is true. A draft is written by a session that states things as a paper would, and it can ask for more than holds. If the wanted form is false or you cannot prove it, report that, with what you tried and where it stops. Never close an item with a proof that is left open.

An item from a source is closed when a declaration states the source's form, as `wanted` gives it, and is proved, and the declaration under `declaration` then follows from it. State the source's form under a name of its own and prove it. Then derive the old declaration from the new one, which as a rule takes a few lines. Where `interface` does not list the old declaration, you may instead let it give way to the new one and bring its uses inside your part along. `wanted` was written by a session that read the source and not the library, so check it against the definitions before you prove it. Where it does not make sense in the library's terms, or is false as written, the item is not closed. If you cannot prove the source's form, the item is not closed either, and the library keeps the form it has. The paper then proves the result, and a reader who knows the source will ask why it is not cited. Your note is kept as the answer, so say in it what you tried and where it stops.

For an item from the records, read the finding against the Lean first. A hypothesis that the proof does not need is dropped or weakened. A conclusion that nothing uses is removed, unless an item of the draft wants it. A comment is brought to say what its declaration states, in terms it defines. Where the finding turns out to be mistaken, the item is not closed, and the note says why the library is right as it stands.

## What is yours to change, and what stays

The limits below have one reason. The other parts are being changed at this moment by sessions that cannot see your work.

- You change only the modules of your part, and a module that you add lies directly in the folder of your part.
- The declarations of `interface` keep their names and their statements, with their implicit arguments, the order of their arguments and any attribute that affects other files. A definition among them keeps its body as well, since another body changes what every statement that rests on it says. Where an item asks for another form of such a statement, the new form enters as a declaration of its own under a new name, and the old one stays and is derived from it.
- A declaration of your part that `interface` does not list can be restated in place, and then every use of it inside your part is brought along.
- An item was given to the part that holds the declaration it concerns, so whatever the item requires is added by you and by no other part. Where that declaration stands in a definition module, it stays as it is, and what closes the item stands in another module of your part or in one that you add. If closing the item needs a fact that belongs to another part, prove what you need inside your own modules, as a `private` declaration where it is only a means, or report the item as not closed.

A new public declaration needs a name that says what it states and a short doc comment that speaks of the mathematics only. The comment does not say that a paper wanted the declaration.

This step is not a second simplification. Change what your items ask for and what follows from those changes, and leave the rest of the part as it is.

## Building, and by what your part is judged

Before your first edit, copy the modules of your part to a folder of your own outside `lean/` and `output/`, so that at the end you can find what you changed by comparing. Then edit the files in `lean/` in place and build there, as the section "Compiling" describes.

The program accepts your part when no file outside it differs and the whole library builds with your modules in place. A part that fails is discarded whole, and all its items then count as not closed. So take the items one at a time and build after each. Undo a change that you cannot get through the compiler, and report that item as not closed.

A part is also discarded when, as the parts are put together, `{{main}}` no longer states what it states in the library you were given. The program compares the statement of `{{main}}`, the statement of every declaration that this statement rests on, and the whole source text of each definition among them, with its comment and its attributes. Where `{{main}}` is another theorem than `{{root}}`, a part is discarded as well when, with it, the proof of `{{root}}` no longer rests on `{{main}}`. The package presents the root as proved from its main theorem, so the program follows what each proof names, from `{{root}}` downward, and has to arrive at `{{main}}`. A declaration between the two that you restate, or let give way to a new one, must therefore still be proved from what leads to `{{main}}`.

Before you end, build the whole library once by naming every `.lean` file under `lean/` as a file to compile, in several commands if the list is too long for one. End on a state that builds.

## What you write

- `output/lean/<file>`: each module of your part that you changed or added, at its path under `lean/`, as the complete file. A changed file that is missing from `output/` leaves the program with the old one.
- `output/report.json`, in this form:

```json
{"deleted": [], "items": [{"id": "g1", "closed": true, "declarations": ["Lib.tail_lt"], "note": "..."}]}
```

`deleted` lists modules of your part that you removed, as paths under `lean/`. It is usually empty. `items` has one entry for each item of `items.json`. `closed` is `true` when the item is done as described above. `declarations` names the declarations that now carry the item. For an item from the draft that is the one that says what was wanted, and for an item from a source the one that states the source's form. For an item from the records it is the ones you changed, and none where the item was done by taking a declaration out. For an item from the draft or from a source the program reads the first name alone, so that declaration stands first if you name others. `note` says what you did, or why the item is not closed. The notes of items that are not closed are kept for the user, and the session that brings the paper's draft to the library reads which declaration closed which gap.

When you changed nothing, return no Lean file and a report in which every item is listed as not closed, with its reason.
