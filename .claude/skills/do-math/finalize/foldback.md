# Make the last changes to folder `{{part}}` before the freeze

Decide which requests the library can support and prove those results now. The paper must stay within the frozen mathematics. If it needs a strict bound where Lean proves a non-strict one, either supply a proof of the strict bound or report exactly what remains open. After this pass the paper must adapt to what the library contains.

Record writers may have noticed unnecessary assumptions or misleading comments while explaining a proof. The paper draft can also expose a missing statement. A source reader may have found a stronger published result that is within reach of the same argument. Handle the items assigned to your folder while preserving the proof of `{{root}}` through `{{main}}`. Editors of other folders work in parallel.

## What you are given

- `items.json`: the items of your part, in this form. Read it in full.

```json
[{"id": "g1", "from": "draft", "declaration": "Lib.tail_le", "kind": "statement", "detail": "...", "wanted": "..."}]
```

`from` is `records`, `draft` or `source`. `declaration` is the declaration the item concerns. What the other fields hold depends on `from`.

For an item from the records, `declaration` is the one a record writer's finding is about, `kind` is `hypothesis`, `conclusion`, `comment` or `other`, and `detail` is what the writer saw.

For a draft item, `declaration` names the nearest result. The paper needs a numbered `statement`, a displayed `formula` or another `assertion`. A display counts as a result here when the paper refers to it outside the argument containing it. Read `wanted` for the requested content and `detail` for the difference from the library.

For an item from a source, `declaration` is the one whose stronger form the source states. `kind` is `statement` or `assertion`. `wanted` is the statement of the source in the library's notation, as the session that read the source wrote it down, and `detail` names the source and the place in it.

- `part.json` lists the modules you may change. Its `interface` protects names and statements that other folders rely on. It also protects the root, the main theorem and their dependencies in this folder. Follow references in the two statements and through the bodies of definitions.

```json
{"id": "Lib.Count", "modules": ["Lib.Count.Basic"],
 "interface": [{"declaration": "Lib.count_le", "statement": "..."}]}
```

- `lean/`: the whole library. Read the modules that your items concern in full, proofs included.
- `records/`: the records, for what a declaration means and for the notation in which `wanted` is written. You do not change them. The program identifies new and changed declarations for record writers after the merge.

## What closing an item means

An item from the draft is closed when a declaration of the library says exactly what `wanted` says. That means the same objects, the same hypotheses, the same ranges and quantifiers, and the same conclusion, strict where it is strict and at the parameter values it names. A session will afterwards compare the drafted text with the declaration you name, and the two have to say the same. A declaration that proves less than was wanted does not close the item. It may still be worth having. Then you add it, report the item as not closed, and say in the note what the declaration states and in what it falls short.

Some items from the draft ask for less than a declaration states. A declaration can state several things together, such as a lemma in four parts, and the paper may use two of them. A numbered statement of the paper says exactly what one declaration says, so the paper can state the two parts alone only when a declaration states them alone. Otherwise it has to state all four, and its readers ask what the other two are for. In such an item `wanted` gives the parts that the paper uses, and `detail` says which parts of the declaration they are. The item is closed by a declaration of its own that states exactly those parts and is proved from the declaration that states them all, as a rule in one line. The declaration that states them all stays as it is.

Before you prove a wanted statement, see that it is true. A draft is written by a session that states things as a paper would, and it can ask for more than holds. If the wanted form is false or you cannot prove it, report that, with what you tried and where it stops. Never close an item with a proof that is left open.

An item from a source is closed when a declaration states the source's form, as `wanted` gives it, and is proved, and the declaration under `declaration` then follows from it. State the source's form under a name of its own and prove it. Derive the old result from the new one. If the original file is a protected definition module, leave it untouched and show the implication separately in an editable module. Without the stronger theorem and the implication, leave the item open. Where `interface` does not list the old declaration, you may instead let it give way to the new one and bring its uses inside your part along. Check the source reader’s formulation against the definitions before trying to prove it. Where it does not make sense in the library's terms, or is false as written, the item is not closed. If you cannot prove the source's form, the item is not closed either, and the library keeps the form it has. The paper may still obtain the result by specialising a cited general theorem. Your note explains why the stronger form is absent, so say what you tried and where it stopped.

For an item from the records, read the finding against the Lean first. Apply the following changes only within the limits below. If a requested change would break the interface, report the item as open and explain why. A hypothesis that the proof does not need is dropped or weakened. A conclusion that nothing uses is removed, unless an item of the draft wants it. Correct a misleading comment and explain any unfamiliar terms it uses. Where the finding turns out to be mistaken, the item is not closed, and the note says why the library is right as it stands.

## What is yours to change, and what stays

The limits below have one reason. The other parts are being changed at this moment by sessions that cannot see your work.

- You change only the modules of your part, and a module that you add lies directly in the folder of your part.
- The declarations of `interface` keep their names and their statements, with their implicit arguments, the order of their arguments and any attribute that affects other files. A definition among them keeps its body as well, since another body changes what every statement that rests on it says. Give a requested variant a separate name. For a projection, derive the variant from the original. For a stronger theorem, establish the reverse implication as described above. If a finding concerns a fault in a protected declaration itself and you cannot remove the fault, report it as open even if you supplied a useful variant.
- Before restating or removing a declaration outside `interface`, search the entire library for uses, including in notation and attributes the index can miss. Update local uses and preserve anything another part needs.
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

`deleted` lists modules of your part that you removed, as paths under `lean/`. It is usually empty. `items` has one entry for each item of `items.json`. `closed` is `true` when the item is done as described above. `declarations` names the declarations that now carry the item. For an item from the draft that is the one that says what was wanted, and for an item from a source the one that states the source's form. For an item from the records it is the ones you changed, and none where the item was done by taking a declaration out. For an item from the draft or from a source the program reads the first name alone, so that declaration stands first if you name others. `note` says what you did, or why the item is not closed. For an open item use `declarations: []`. Name any partial result in the note and explain what it lacks. The program passes only surviving closures to the draft comparison and records unresolved issues for the user.

If you changed nothing, return only the report. Give a reason for every open item. If the current library already states and proves exactly what a draft item needs, name that declaration and explain why no edit was necessary.
