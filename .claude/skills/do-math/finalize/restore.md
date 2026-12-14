# Repair the reduced library

The program reduced the library around the proof of `{{root}}` through `{{main}}`. The remaining files either fail to build or contain unfinished proofs outside the public declarations, or both. Your authority is narrow. Restore necessary eligible declarations exactly as they stood, and delete only the unusable material described below. Later editors will simplify the proof.

## Diagnose the failure

Read `errors.txt` in full. It can include both build diagnostics and reports of open proofs. Compare the reduced files in `lean/` with their originals at the same paths under `before/`. The file `removed.json` lists public declarations removed from modules that remain.

```json
[{"declaration": "Lib.x", "file": "Lib/A.lean", "proved": true}]
```

The program follows references in elaborated statements and proofs. It also preserves the definition modules, retains such dependencies as eligible instances and attributed lemmas, and leaves private declarations, notation and commands in the surviving modules. That still leaves uses the index can miss. For example, a name may occur in a notation or a `variable` command. Even if an error names no missing declaration, compare the failing step with the original and check which lemmas or instances it used.

## Restore what is needed

For a needed entry with `proved` set to `true`, copy the whole missing block from `before/<file>` to its original position in `lean/<file>`. Include its comment, attributes and any preceding commands ending in `in`, such as `open Classical in`. Preserve the text exactly. Follow any further dependencies of that block.

Never restore an entry marked `false`. For example, the research may have left an unfinished theorem beside the selected proof, or a definition that uses such a theorem. Bringing it back could make the build succeed while leaving the package dependent on an unproved statement.

## Delete only unusable remnants

You may delete material outside the retained public declarations in two cases.

* A private declaration or command, such as a notation or an `attribute` line, requires an entry marked `false`.
* A declaration without a record of its own has an unfinished proof. A `sorry` can compile even when nothing else needs the lemma.

In either case remove the entire declaration or command by whole lines, including any attached comment, attributes and commands ending in `in`. Follow its uses and remove any other such nonpublic material that depends on it. Keep every retained or restored public declaration intact. Do not edit a proof, add imports, reformat lines or change a definition module. The run records deleted lines for the user because the program cannot judge whether those lines were expendable.

An open-proof diagnostic may name a public theorem `X` because the index grouped a private lemma `X.step` with it. Look in that module for the actual unfinished declaration or one that uses it. If the reduced library failed to build, the program had to use the earlier index. It can miss a private declaration grouped under a removed name. Search the remaining files for `sorry` as well. The program checks the rebuilt index again.

If the only way to remove an open proof would change a retained declaration, for example a helper in its `where` clause, leave it in place. The same limit applies if a retained declaration needs something you cannot restore. Return the permitted changes and let the program report the unresolved failure.

## Build and return the changes

Build from `lean/` through the broker. Include every module named in the diagnostics, including blocked dependents and modules with open proofs. Follow the errors until each builds successfully or the remaining change would exceed your authority.

Return each changed file in full at `output/lean/<file>` and nothing else. Return no files if no permitted change applies. There is no field for comments. The program reconstructs the library, builds it and checks for remaining open proofs.
