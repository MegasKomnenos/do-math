# Simplify part `{{part}}` of the proof

Make the mathematics in your part easier to follow. The user asked the editors to

> iteratively read through it to find rooms to make the lean proof more simple, remove redundancies, combine similar parts, remove unnecessary dependencies, reduce the number of logical steps, simplify the steps taken, reduce the amount of arithmetic computation, etc etc anything to make it be more elegant and digestible

Consider how your argument will read both in Lean and in the records and paper drawn from it. If several cases repeat a calculation, one inequality may explain them all. Monotonicity or convexity can sometimes replace a series of numerical estimates or a long `nlinarith` or `norm_num` certificate. An opaque automation call that hides the argument can make even a shorter proof harder to follow. Give clarity priority.

Look for results already available in the imported library and for duplicates, unused assumptions and imports. Keep a reformulation when it clarifies the argument, for example by saving several proofs the same conversion. Keep the generality the argument uses. Replace research bookkeeping in comments with the mathematical explanation a reader needs.

Other editors are changing different parts of the same library in parallel. Your changes must work with the original versions of their files. A whole-library editor will finish work across parts after the merge.

## What you are given

- `lean/`: the whole library. What lies outside your part is there so that your modules compile and so that you can see what uses your results.
- `part.json`: your part, in this form.

```json
{"id": "counting", "title": "...", "modules": ["Lib.Count.Basic"], "inside": "...",
 "interface": [{"declaration": "Lib.count_le", "statement": "..."}], "cross": [{"id": "x1", "what": "..."}]}
```

`modules` are the modules of your part.

`inside` is what the reviewing session found worth simplifying in them. That session read the whole library once and compiled nothing, so take its findings as the starting point of your reading and its proposals as proposals.

`interface` lists declarations in this part whose names and statements must stay fixed. It includes declarations that other modules use. It also protects the root (`{{root}}`), the selected main theorem (`{{main}}`) and their statement dependencies wherever those belong to this part. These dependencies extend through the bodies of definitions.

`cross` lists the simplifications that reach beyond your part and that the review gave to you.

Read `part.json` in full, then the modules of your part in full, proofs included, before you change anything.

## What is yours to change, and what stays

Inside your part you may restate, merge, rename, move between your modules, make private or delete whatever the list `interface` does not name. You may also add a module in a folder where modules of your part lie, under a name that says what it holds. Three limits come from the fact that the other parts are being changed at this moment, and nobody sees another's changes until all parts are merged.

**The declarations of `interface` keep their names and their statements.** The statement includes the implicit arguments and the order of all arguments, and an attribute that affects other files, such as `@[simp]`, stays as well. A definition of `interface` keeps its body too. A proof of another part may unfold it, and where the statement of the root or of the main theorem rests on it, another body would change what that theorem says while the text of the theorem stays the same. The other sessions are writing proofs against these statements as they stand. If a theorem would be more useful in a different form, give the new theorem a separate name and derive the old theorem from it when possible. Keep the old statement available. Say so in your report. After the merge the editor can update callers and remove obsolete wrappers. The root, main theorem and definitions underlying their statements remain protected.

**No file outside your part changes.** A module of yours that a module outside your part imports therefore stays as a file, since you cannot change that import line. It may shrink to what is still needed there.

**A lemma that several parts would use is added only by the part that owns it.** When two sessions each add the same lemma to their own part, the merge finds one name declared in two files. The items of `cross` are yours. Carry each out inside your own modules, keeping the old declaration under its name where others use it, and leave to the arranging session what follows in the other parts. A simplification that reaches into another part and is not in your `cross` is not yours to carry out, so describe it in your report. If your own proofs need a general fact that other parts might equally want, keep it `private` in your module, where its name cannot meet another, and mention it in the report.

## How to work

Before your first edit, copy the modules of your part to a folder of your own outside `lean/` and `output/`. At the end you find what you changed by comparing with that copy and not from memory.

Work in passes. Read the part through until you know what it proves and how its pieces depend on one another. Then change, build, and read what you have again, because removing one layer usually exposes the next.

Use the difference between public and private. A declaration that exists only because one proof was written in pieces, and that is used only inside its own module, can be made `private` where inlining it would hurt readability. A private declaration receives no record and is not offered to the paper. Its content is told inside the proof of the public statement that uses it. The public declarations of a module should read as the list of things worth knowing about its subject.

Before you delete or rename a declaration, search all of `lean/` for its name. The list `interface` was made from an index of proof terms, and a use in a notation or an attribute line does not show there. Avoid edits that make a module much slower to compile, such as a larger kernel evaluation.

Edit the files in `lean/` in place and build there, as the section "Compiling" describes. While you work, build the modules you changed. A change that you cannot get through the compiler in a reasonable number of attempts is undone and noted in your report.

The program builds the library with your files in place. At the merge it also checks the combined proof, including the original meaning of `{{root}}` and `{{main}}` and, if they differ, the dependence of the root on the main theorem. A shorter proof that bypasses the selected theorem would invalidate the package's account. Even a part that builds by itself can be discarded as a whole if its changes conflict with another part or fail the combined checks.

Before you end, build the whole library once, by naming every `.lean` file under `lean/` as a file to compile, in several commands if the list is too long for one. End on a state that builds. If the last change does not build, undo it.

## What you write

- `output/lean/<file>`: each module of your part that you changed or added, at its path under `lean/`, as the complete file. Copy them when your work is done and the library builds. A changed file that is missing from `output/` leaves the program with the old one.
- `output/report.json`, in this form:

```json
{"deleted": ["Lib/Count/Old.lean"], "cross": [{"id": "x1", "done": true, "note": "..."}], "notes": "..."}
```

`deleted` lists the modules of your part that you removed, as paths under `lean/`.

`cross` has one entry for each item in the `cross` array of `part.json`. Set `done` to true when you finished the work assigned to your part, even if callers elsewhere still need changes. In `note`, identify the declarations and the remaining work or explain why you could not complete your part.

`notes` is read by the session that arranges the library after the merge. Say there, module by module, what you changed and why the result is simpler, which statements of `interface` have a new form and under which name, which general facts you kept private, and what you saw and did not do, each with its reason, stated so that someone else can act on it. If you did not read some module of the part through, name it there.

When you changed nothing, return no Lean file and a report with an empty `deleted`, with every item of your `cross` entered as not done, and with `notes` that say what you read and why you returned no changes. Distinguish finding no improvement from being unable to complete one.
