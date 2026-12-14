# Simplify part `{{part}}` of the proof

Look for a simpler argument in your part of the Lean library. Judge a change by what a mathematician has to understand before and after it. The argument should make clear what each step contributes and why the difficult steps work.

Other editors may be simplifying different parts in parallel. Your changes must work with the original versions of their files. Once the program merges the edits, one editor will finish the work that spans several parts.

## Understand your part

Start with `part.json`. It lists your modules, the declarations you need to preserve and the improvements proposed for your part.

```json
{"id": "counting", "title": "...", "modules": ["Lib.Count.Basic"], "inside": "...",
 "interface": [{"declaration": "Lib.count_le", "statement": "..."}], "cross": [{"id": "x1", "what": "..."}]}
```

Read the whole assignment in `part.json`, then read every module it assigns to you, including the proofs, before editing. You have the entire library in `lean/` so you can follow dependencies in both directions and build your part. If you cannot read all your modules, make no edits. Identify the unread modules in `notes` and follow the instructions for an unchanged part below.

The editor who planned the work studied the whole library without trying the changes in Lean. Check the suggestions in `inside` against the argument and pursue other improvements you find. Each item in `cross` describes a possible improvement that also affects other parts. You decide whether to start it here. The editor of the merged library can finish it.

## What other editors rely on

The `interface` list identifies declarations in your part that other parts use. It also protects the root (`{{root}}`), the main theorem (`{{main}}`) and any declarations in your part that determine what those statements mean. This includes dependencies reached through the bodies of definitions.

Keep each listed name and statement, including implicit arguments, argument order and any attribute that affects other files, such as `@[simp]`. Preserve the body of every listed definition. Other proofs may unfold it. If a theorem would serve readers better in another form, give that form a separate name and derive the old theorem from it where possible. Explain the connection in your report so the next editor can update callers after the merge.

**Check actual uses.** The index behind `interface` can miss names in notation or attributes. Search all of `lean/` before removing, renaming or restating a declaration. Preserve everything another part needs, including a module file another part imports, even if the file can be much smaller.

You own the items in `cross`. For each one, decide whether the proposed change helps. If it does, finish your share in your modules and leave updates to other parts for the editor of the merged library. If `inside` mentions a shared lemma assigned to another part, leave its introduction to that editor and keep your code working with the library you received.

Report any other improvement that requires changes elsewhere. If you need a new fact locally that another editor might also introduce, keep it `private` and report its location.

## Simplify and build

Check what the library already provides. An existing theorem may save a long calculation, or a better formulation of a lemma may spare every caller the same conversion. Remove needless assumptions, repetition and computation while keeping the generality the proof uses. Explain a difficult step even when automation can check it in one line. Replace comments about the research process with any mathematical explanation a reader needs.

Read the Lean reference below and save a copy of your modules outside `lean/` and `output/` before editing. Work in `lean/`. Within the limits above, you may restate, combine, rename, move or delete declarations outside `interface`. You may also make them private. If you add a module, put it in a folder that already contains a module of your part. Name it for its subject.

Consider what a reader should find among the public results. A helper that breaks up a single proof and has no uses outside the module can often be private. The record for the public theorem must then explain the helper’s argument too. The paper’s writers won’t receive a separate record for it.

Work in passes, building the modules you changed and rereading the argument to see what else has become simpler. Avoid changes that make compilation much slower, such as a large kernel evaluation. If an edit still fails to compile after you’ve investigated the cause and tried the repairs you judge worthwhile, undo it and explain the obstacle in your report.

Finally, build the whole library. Name every `.lean` file under `lean/` as a target, in several commands if necessary. End with a library that builds. Compare your files with the saved copy to identify the changes.

The program checks your files with the original versions of the other parts and checks the combined proof again at the merge. Keep the original meaning of both fixed statements. When their names differ, the root proof must still use the main theorem. A shortcut that bypasses it can invalidate the package’s account. The program can discard all your changes if they conflict with another part or cause a check to fail after the merge.

## What you write

Return each changed or added module in full at `output/lean/<file>`, using its path under `lean/`. Copy the files after the library builds. If you omit a changed file, the program keeps the old version.

Write `output/report.json` in this form.

```json
{"deleted": ["Lib/Count/Old.lean"], "cross": [{"id": "x1", "done": true, "note": "..."}], "notes": "..."}
```

`deleted` lists the modules of your part that you removed, as paths under `lean/`.

For every `cross` item in `part.json`, return one entry in `cross`. Set `done` to `true` if you changed your part and finished your share of that item, even if callers elsewhere still need changes. Otherwise use `false`. In `note`, name the relevant declarations and explain what remains to be done or why you decided against the change.

The editor of the merged library receives this report only if your part enters the merge. In `notes`, explain what changed in each affected module and why the result is simpler. Identify each new variant of a protected statement by name and give the name of the original it could replace. Point out general facts you kept private. For unfinished improvements, explain what prevented you from completing them and what the next editor can do.

If nothing changed, return only `report.json`. Use `deleted: []` and set `done` to `false` for each assigned `cross` item. In `notes`, describe what you read and distinguish finding no improvement from being unable to complete one.
