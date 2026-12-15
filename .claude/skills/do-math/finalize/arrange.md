# Finish the merged proof and organize the library by subject

Read the merged proof as a whole. The editors working in parallel had to preserve the names and statements that other parts relied on. You can now update all the proofs that use a revised lemma, remove obsolete declarations and arrange results where readers will expect to find them.

The dependency map groups results by folder. If the draft paper reveals a need for changes, the program assigns those edits by folder too. Group results by subject so that one editor can understand the argument in each folder. Avoid unnecessary dependencies between folders.

## Reconstruct the merged proof

Start with `review.json`. Under `parts` you’ll find the modules and proposed improvements for each part. For work spanning several parts, each entry in `cross` identifies the responsible part in `owner`, describes the work in `what` and lists the other affected parts in `touches`.

Read all available reports in `reports/<part>.json`. A missing report means that part’s changes didn’t enter the merge. The field `deleted` lists removed files.

In `cross`, read `done` alongside `note` to see how far the editor got. An editor who left the part unchanged had to mark every item `done: false`, even after deciding a change was unnecessary. The separate `notes` field describes the overall result, new names, private helpers and further opportunities.

Now read the entire library in `lean/`, including the proofs. Check the reported changes against the files. The list in `declarations.md` gives the public names you’ll need to account for when you return the library.

## What must survive

The first line of `declarations.md` names the fixed definition modules. Preserve their paths and bytes. Keep the names and statements of the root `{{root}}` and the main theorem `{{main}}` fixed, along with the definitions underlying both statements. See the Lean reference below for the full preservation rules and build commands.

If the names differ, check that the proof still derives the root from the main theorem. A shorter intermediate proof can bypass it. The program traces references through statements and proofs. Read the argument to see how the proof actually uses the theorem.

## Finish the argument before moving it

Keep a copy of the original merge as your first working version. Work in `lean/`. Finish changes to the argument before reorganizing modules so you can check the reasoning independently of any moves.

After each stage that changes the library, build every `.lean` file under `lean/`, using several commands if necessary. Save each successful version outside `lean/` and `output/` so you can return to it.

1. **Finish work across parts.** For each item in `cross`, check the owner’s files and the callers in the merged library, including those in the parts listed under `touches`. Even when `done` is true, the owner could change only its own part. Update callers where the new form serves them.

   When `done` is false, read the item’s `note` to see whether the editor found the change unnecessary or left work unfinished. Decide for yourself what would improve the argument, even if a report is missing. Follow up on opportunities in `notes` too.
2. **Remove obsolete declarations.** Retire superseded declarations once nothing needs them. Remove unused results that a reader of this proof would have no reason to seek out. Combine duplicates under one name. A helper that serves only to break up a proof within one module can become `private`. Before removing or renaming a declaration, search all of `lean/` for uses, including in notation or attributes.
3. **Arrange by subject.** Identify the major parts of the argument and the order in which readers would encounter them. Group each declaration with the results on its subject. Join or split modules where that will help readers. Keep every module under `{{library}}`.

   Choose names that describe the mathematics. Rename a declaration if the new name would help readers understand its role, especially if the old name misleads them or still reflects how the research was tracked. The program moves a renamed declaration’s record and updates references it recognizes. Check for other uses of the old name in the Lean files, including in comments. If you rename a module, update every file that imports it.
4. **Revise the comments.** Replace comments about the research process or discarded arguments with any mathematical explanation the reader needs. Remove comments that no longer serve a purpose.

Check the file limits and compare the final names with `declarations.md`. The program extracts an index to check completeness, allowed axioms, name collisions and preservation of the statements and definitions. If a change won’t build, return to the last working version and continue with any independent improvements.

Base both name lists below on the library you actually return. The program accepts or discards the arrangement as a whole. If your submission fails the checks, the run can continue with the original merge.

## What you write

Return the complete library under `output/lean/` at its final paths. Include unchanged modules. Every omitted file disappears. Copy the tree after a successful build and exclude trial files.

Use two files to account for changes to the public names listed in `declarations.md`. Return both files even if no names changed.

In `output/renames.json`, map each renamed declaration’s full old name to its full new name. Omit declarations that moved to another module without changing names. Use `{}` if there were no renames.

```json
{"Lib.old_name": "Lib.new_name"}
```

In `output/removed.json`, give one entry and a reason for each public declaration you removed or made private. Report a rename only in `renames.json`. When merging duplicates, record the eliminated name here and identify the surviving name in the reason. Use `[]` if nothing was removed.

```json
[{"declaration": "Lib.unused", "reason": "..."}]
```

If the program accepts your arrangement, the user will read your reasons in `decisions.md`. They may have no copy of the removed declaration. Describe what it stated or defined, why the library is better without it and what, if anything, took its place.
