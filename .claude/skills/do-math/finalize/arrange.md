# Finish the merged proof and organize the library by subject

Earlier editors had to keep old statements available while other parts still used them. You can now update the callers and remove obsolete declarations. Read the actual merge, finish the improvements that need changes across parts and return a complete library that a reader can navigate by subject.

The folders you choose also group results on the dependency map and determine who can edit them after the draft is written. Aim for a coherent portion of the mathematics in each folder, small enough for one editor to understand in full, with few dependencies crossing the boundaries.

## What you are given

- `lean/`: the merged library, every file of it. Read it in full, proofs included.
- `review.json` lists each part's modules and proposed improvements under `parts`. For each change in `cross`, read `owner` for the responsible part, `what` for the assignment and `touches` for the other parts affected.
- `reports/<part>.json` lists removed files under `deleted`. In `cross`, each item's `done` and `note` describe the owner's progress. The separate `notes` field explains changes throughout the part, including new names, private helpers and further opportunities. A missing report means the proposed changes from that part did not enter the merge.
- `declarations.md`: the public declarations of the merged library, as the program's index has them. These are the names your output is held to.

Read `review.json` and all reports first. Check `declarations.md` against the merged files as you read. Treat the reports as guides to changes you can verify there.

## What you do

**Finish the cross-part items.** For each item that its owner reports as done, find the new form and move every use of the old form to it. For unfinished items and items without an owner’s report, check the merged files to see what remains and what you can now do on both sides. The review's `what` and the owner's note are your material. Also consider improvements suggested but left unfinished in `notes`. Make a change if it simplifies the mathematics and you can build the result. A proof made shorter by an opaque automation call does not leave a reader less to take in, and neither does a lemma stated more generally than anything needs.

**Remove what was left behind.** Remove a superseded declaration once nothing uses it. Remove a declaration that nothing in the library uses and that states nothing a reader of this proof would look for. Unite duplicates under one name. Where a declaration is used only inside its own module and exists only because one proof was written in pieces, it can become `private`. Search all of `lean/` for a name before you remove or rename it, since a use in a notation or an attribute line appears in no list, and let the compile decide.

**Arrange by subject.** Decide the folders from the mathematics, that is, from what the proof's main portions are, which results belong to each, and in which order a reader would meet them. Move declarations to the module of their subject, join modules that hold one topic in pieces, divide a module that holds two, and give modules and folders names that say what they hold. Every module stays under `{{library}}`. Rename a declaration where its name misleads or still carries the bookkeeping of the research, such as a namespace named after a session. A rename has a cost, because the record of a renamed declaration is written again in the next step, so rename for the reader and not for taste.

**Bring the comments to the mathematics.** A comment that describes how the research went, or that mentions another proof, is rewritten to say what the declaration states, or it goes.

Some things keep their form through all of this. The definition modules, which the first line of `declarations.md` names, keep their paths and their bytes, and `{{root}}` and `{{main}}` keep their names and their statements. A definition that either statement rests on, whether the statement names it or the body of a definition under the statement does, keeps its name and its text as well. The reason is that the selection described the result in words from the main theorem as it stood, and the package prints that description as it was written.

Keep a copy of the original merged library as your first buildable state. Do this work in the order in which it is described above, in `lean/` itself, and build after each kind of change. Build with `lean/` as the module root and every `.lean` file under it named as a file to compile, in several commands if the list is too long for one. When a build has passed, keep a copy of that state in a folder of your own before you go on, so that you can return to it. Changing the name of a module changes the import line of every module that imports it. Make such changes by script, and build afterwards.

## By what your output is judged

The program takes the library you return and requires five things.

1. The whole library builds.
2. The files satisfy the module and line limits. The original definition modules and root statement are intact, public names do not collide even ignoring case, and the extracted index shows complete proofs within the allowed axioms, including no unfinished private lemmas.
3. `{{main}}` states what it states in the library you received. The program compares its statement, the statement of every declaration that the statement rests on, and the whole source text of each definition among them, with its comment and its attributes.
4. Where `{{main}}` is another theorem than `{{root}}`, the proof of `{{root}}` still rests on it. The package presents the root as proved from its main theorem, so the program follows what each proof names, from `{{root}}` downward, and has to arrive at `{{main}}`. A proof that lies between the two keeps using what leads to `{{main}}`, also where a proof without it would be shorter.
5. Every public declaration that `declarations.md` lists is accounted for. It is in the new library under its name, or under the new name that `renames.json` gives for it, or it is listed in `removed.json`. A declaration that you made private is no longer public and is listed in `removed.json` with that reason. A declaration that you united with another is listed there with the name of the one that remains.

Your arrangement is taken whole or not at all. If the attempts to supply a usable arrangement fail these checks, the program can proceed with the unchanged merge. If you cannot bring a rearrangement to build, return the last state that did, even where that means a smaller rearrangement than you intended.

## What you write

- `output/lean/`: the library, with every file of it, at the paths of your arrangement. This is the whole library from here on, so a file you leave out is a file removed. Copy the tree when your work is done and the build has passed, and see that no trial file lies in it.
- `output/renames.json`: an object that maps the full old name of each public declaration in `declarations.md` that you renamed to its full new name. A declaration that only moved to another module and kept its name has no entry. An empty object when you renamed nothing.

```json
{"Lib.old_name": "Lib.new_name"}
```

- `output/removed.json`: an array with one entry for each public declaration from `declarations.md` that you removed or made private, with the reason. Report a rename only in `renames.json`. When merging duplicates, record the eliminated name here and identify the survivor in the reason. An empty array when there is none.

```json
[{"declaration": "Lib.unused", "reason": "..."}]
```

Write each reason for someone who has this file and not the library. Say what the declaration was, and why the library is better without it or what stands in its place.
