# Repair the reduced library

The program reduced the library to prepare the selected proof for editing. It found a build failure or an unfinished proof in the remaining files. Use `errors.txt` to identify the problem and restore any missing dependencies. You may also remove unusable material within the limits below. Later editors will simplify the argument.

Preserve every public declaration that survived the reduction, including the root `{{root}}` and the main theorem `{{main}}`. The first line of `errors.txt` identifies the fixed definition modules. The Lean reference at the end explains how to build the library.

## Diagnose the failure

Read all the build diagnostics and reports of unfinished proofs in `errors.txt`. For each surviving module, compare the reduced file in `lean/` with the version in `before/`. Restore from `before/` because it includes any changes made during selection. The original files mentioned in the Lean reference predate selection.

The file `removed.json` lists the public declarations the program removed from surviving modules. Only these declarations are available for restoration. The folder `before/` omits modules removed in full.

```json
[{"declaration": "Lib.x", "file": "Lib/A.lean", "proved": true}]
```

If a build failed, trace the first error in `lean/` back to the corresponding file in `before/`. A single missing name may explain several later errors. The program follows the dependencies Lean found in statements and proofs. It also looks for instances and lemmas with attributes. Even so, a private declaration, notation or command left in the file may need a name the program removed.

Even a successful build can leave an unfinished proof. A private lemma can contain `sorry` even if nothing uses it. The diagnostic may name a public theorem `X` because the index grouped a private lemma `X.step` with it. Find the actual unfinished declaration in that module.

If the reduced library fails to build, the program has to rely on the earlier index. That index may miss a private declaration grouped under a name the program removed. Check the remaining files for `sorry` as well.

## Restore what is needed

Before restoring a declaration, find out which code needs it. Check whether that code will remain after the deletions allowed below. If you tried restoring a declaration only to support a helper you later deleted, omit that restoration from the final repair.

If you need an entry with `proved` set to `true`, copy the entire missing block from `before/<file>` to its original position in `lean/<file>`. Include its comment, attributes and any preceding commands ending in `in`, such as `open Classical in`. Preserve the text exactly. Follow any further dependencies of that block.

Never restore an entry marked `false`. It may be an unfinished theorem or a definition that depends on one. Restoring it could make the file compile while leaving a proof incomplete.

## Delete only unusable remnants

You may delete material outside the retained public declarations in two cases.

* A private declaration or command, such as a notation or an `attribute` line, requires an entry marked `false`.
* A declaration without a record of its own has an unfinished proof.

In either case, delete the entire declaration or command, removing whole lines. Include any attached comment, attributes and commands ending in `in`. Trace its uses through the surviving files. Remove nonpublic declarations or commands that can’t stand without the deleted material, including those that depend on it indirectly.

Keep every retained or restored public declaration intact. Do not edit a proof, add imports, reformat lines or change a definition module. The program records deleted lines for the user because it can’t judge whether those lines were expendable.

Leave an unfinished proof in place if removing it would change a retained or restored public declaration. This can happen when the unfinished proof belongs to a helper in the declaration’s `where` clause. If a protected public declaration needs something you can’t restore, the same limit applies. Leave that dependency unresolved and continue with the other diagnostics.

## Build and return the changes

Build every module named in the diagnostics. Use the broker with `lean/` as the module root. Include modules blocked by a failed dependency and those flagged for unfinished proofs. Trace the errors until each module builds successfully or the remaining change would exceed your authority.

Return each changed file in full at `output/lean/<file>` and nothing else. If no permitted change applies, return no files. There’s no field for comments or a verdict.

Even if you return no files, the program reconstructs the library, builds it and checks for remaining open proofs. An empty folder can’t tell the program why you made no change.
