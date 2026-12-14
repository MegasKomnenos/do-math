# Repair the reduced library

The program reduced the library to prepare the selected proof for editing. It found a build failure or an unfinished proof in the remaining files. Use `errors.txt` to identify the problem and restore any missing dependencies. You may also remove unusable material within the limits below. Later editors will simplify the argument.

Preserve every public declaration that survived the reduction, including the root `{{root}}` and the main theorem `{{main}}`. The first line of `errors.txt` identifies the fixed definition modules. The Lean reference at the end explains how to build the library.

## Diagnose the failure

Read all the build diagnostics and reports of unfinished proofs in `errors.txt`. For every surviving module, compare the reduced file in `lean/` with the version in `before/`. Use `before/` for restorations because it includes any changes made during selection. The original files mentioned in the Lean reference predate selection.

The file `removed.json` lists the public declarations the program took out of surviving modules. Only these declarations are available for restoration. The folder `before/` omits modules removed in full.

```json
[{"declaration": "Lib.x", "file": "Lib/A.lean", "proved": true}]
```

For a failed build, trace the first error in `lean/` back to the corresponding file in `before/`. A single missing name can explain several later errors. The program follows the dependencies Lean found in statements and proofs. It also looks for instances and lemmas with attributes. Even so, a private declaration, notation or command left in the file may need a name the program removed.

A successful build can leave a different problem. A private lemma can still contain `sorry` even if nothing uses it. A diagnostic about an unfinished proof may name a public theorem `X` because the index grouped a private lemma `X.step` with it. Find the actual unfinished declaration in that module. When the reduced library fails to build, the program has to rely on the earlier index, which can miss a private declaration grouped under a removed name. Check the remaining files for `sorry` as well.

## Restore what is needed

Before restoring a declaration, check which code needs it and whether that code will remain after the deletions allowed below. Omit a trial restoration from the final repair if it served only a helper you deleted.

For a needed entry with `proved` set to `true`, copy the whole missing block from `before/<file>` to its original position in `lean/<file>`. Include its comment, attributes and any preceding commands ending in `in`, such as `open Classical in`. Preserve the text exactly. Follow any further dependencies of that block.

Never restore an entry marked `false`. It may be an unfinished theorem or a definition that depends on one. Restoring it could make the file compile while leaving a proof incomplete.

## Delete only unusable remnants

You may delete material outside the retained public declarations in two cases.

* A private declaration or command, such as a notation or an `attribute` line, requires an entry marked `false`.
* A declaration without a record of its own has an unfinished proof.

In either case remove the entire declaration or command by whole lines, including any attached comment, attributes and commands ending in `in`. Follow its uses through the surviving files. Remove nonpublic declarations or commands that cannot stand without the deleted material, including indirect dependents. Keep every retained or restored public declaration intact. Do not edit a proof, add imports, reformat lines or change a definition module. The run records deleted lines for the user because the program cannot judge whether those lines were expendable.

Leave an unfinished proof in place if removing it would change a retained or restored public declaration. This can happen when the unfinished proof belongs to a helper in the declaration’s `where` clause. The same limit applies if a protected public declaration needs something you cannot restore. Leave that dependency unresolved and continue with the other diagnostics.

## Build and return the changes

Build every module named in the diagnostics. Use the broker with `lean/` as the module root. Include modules blocked by a failed dependency and those flagged for unfinished proofs. Follow the errors until each builds successfully or the remaining change would exceed your authority.

Return each changed file in full at `output/lean/<file>` and nothing else. Return no files if no permitted change applies. There is no field for comments or a verdict. Even with no files, the program reconstructs the library, builds it and checks for remaining open proofs. It cannot tell from an empty folder why you made no change.
