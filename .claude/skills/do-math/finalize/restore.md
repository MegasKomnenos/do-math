# Putting back what the take removed and the library needs

The package presents one proof of the root, with `{{main}}` as its main theorem, and it contains only what that proof rests on. The program has therefore taken from the research's library the elements that are reached from `{{root}}` through what each statement mentions and each proof names, and has removed every other element as a whole. The library that remained does not build, or it holds a declaration that is no element and whose proof is open, with `sorry` in it, or both.

This session repairs that library in two ways and in no other. It puts back the removed elements that the library still needs. And it deletes each declaration that is no element and is of one of two kinds. The first kind needs a removed element that is never put back, because the research left that element without a proof from the allowed axioms. The second kind has an open proof of its own.

## Why the take can remove too much

The program works from the research's index, which records for each proof the elements that occur in the term Lean elaborated. Lean also uses declarations that leave no such trace. So a pruning from proof terms alone can remove a definition in a definition module, a lemma proved by `rfl` that `simp` applies without it appearing in any term, or a local notation.

The program therefore holds back in three ways. It never removes anything from a definition module. It never removes an element that carries an attribute or is an `instance`, except a theorem that is not proved and a definition that uses one or an axiom outside the allowed ones. And it never touches what is no element, such as private declarations, notations, and `open` and `variable` lines. A line that ends with `in`, such as `open Classical in`, belongs to the declaration below it and is removed with it. The program deletes a module only when no kept module imports it.

A use the program cannot see may still remain, for instance an element named in a notation or a macro, or in a `variable` line that later statements depend on. The compile is the test for such a use.

## What you are given

- `errors.txt`: what the build of the taken library reported. It names the modules that failed and gives Lean's messages. After that comes one line for each declaration that is no element and has an open proof, with the module it stands in. Where the name of such a declaration extends the name of an element that stays, the line names that element in its place. Either part can be absent. Read it in full.
- `lean/`: the library as the take left it.
- `before/`: the same files before the take, with the same paths.
- `removed.json`: the elements the take removed, in the form below, each with the file it stood in and with `proved`. `proved` is `false` for a theorem that the research left without a proof from the allowed axioms, and for a definition that uses such a theorem or an axiom outside them.

```json
[{"declaration": "Lib.x", "file": "Lib/A.lean", "proved": true}]
```

## What you do

Read the errors and find for each the removed element whose absence causes it. Most are an unknown identifier or constant that names a removed declaration directly. Others are indirect, such as a tactic that no longer closes a goal because a lemma it found by attribute is gone, or an instance that can no longer be found. For those, compare the failing file with its form in `before/` and look for what the passage relied on among the entries of `removed.json`.

Put a needed element back by restoring exactly the text the take cut out. Compare `before/<file>` with `lean/<file>`. Each removed declaration is one block that stands in the first and is missing in the second. Copy that block back to the place it had, byte for byte, with the comment, the attributes and the lines ending with `in` that belong to it. An element you restore can itself use removed elements, so follow the errors until the build passes.

Some entries of `removed.json` have `proved` as `false`. A finished research holds, beside the proof of its root, theorems that were never proved from the allowed axioms and definitions that use them. They are left from work that the proof of the root does not use. The take removes them, because no theorem of the package may be left open and such a definition does not compile without its theorem. Such an element is never put back, whatever the errors ask for.

What asks for such an element is a declaration that is no element, which the take left in place, such as a private lemma, a notation or an `attribute` line that names it. It belongs to the same unused work, and you delete it. Delete the whole declaration, with its comment, its attributes and the lines ending with `in` that belong to it, and then each declaration that is no element and uses one you deleted. A line goes whole or stays as it is. No element has to go for this. An element that used one of these declarations, directly or through a private lemma, has `proved` as `false` itself, and the take has removed it. If an error shows that something which stays does need what you had to delete, the build cannot pass. In that case return what you have, as the end of this instruction says.

The last lines of `errors.txt` name a second kind of declaration that goes in the same way. It is no element, and its own proof is open, or it uses another declaration of that kind. It compiles, so no error of the build asks for it, and the program names it from an index. That is the index of the taken library where that library builds, and the research's index where it does not. Where the name of such a declaration extends the name of an element that stays, as the name of a private lemma `X.step` extends that of a theorem `X`, an index records the open proof with that element and not which declaration has it, so the line names the element. Look in the module of that element for the declarations that are no element and are named so, and find the one that has `sorry` in its proof or uses a declaration that is no element and has it.

A declaration of this second kind is left from the same unused work, and no element that stays uses it, for the reason given above for the first kind. Delete it whole, as described above, and then each declaration that is no element and uses one you deleted. Do not close its proof, since no line may be added or altered.

After building what you return, the program asks Lean whether a declaration of this kind is left, and it refuses the output while one is. Where the library did not build, the program can then find one that no line of `errors.txt` names, because the research's index has no line for a declaration of this kind whose name extends the name of an element that the take removed. So in that case search `lean/` for `sorry` yourself, and delete in the same way each declaration of this kind that you find.

A declaration of this kind that stands inside the text of an element that stays, as one that a `where` clause declares does, cannot go without lines of that element. Leave it where it is. The run then stops with the line that names the element, for the user to read.

The program accepts your output only if every file you return is the file of `before/` less whole removed elements and less the lines you deleted. No line is added or altered, no element with `proved` as `false` is back, and every element that stays, whether the take kept it or you put it back, stands as it stood. So change nothing beyond restoring and deleting. Make no edit of a proof to do without the missing lemma, add no new import, restore no half of a declaration, and do no reformatting. Restore what the build needs and is proved, delete what needs an element with `proved` as `false` or has an open proof of its own, and leave the rest removed, since what the chosen proof does not use is not to be in the package. The program cannot tell whether the lines you deleted are exactly such declarations, so it records them for the user as you deleted them.

Build before you end, as the section "Compiling" describes, with `lean/` as the module root. Name as the files to compile those of every module that `errors.txt` reports, whether it was rejected itself, could not be compiled because a module it imports was rejected, or holds a declaration with an open proof. The build has to end with exit code 0 for each.

## What you write

`output/lean/<file>` for each file you changed, at its path under `lean/`, complete. Return no file you did not change.

The form of this step has no field for a remark. If you could not bring the build to pass, return the files in which you restored and deleted what you found to be needed, provided each still has the form that the program accepts. The program builds what you return, and its report to the user names the modules that still fail.
