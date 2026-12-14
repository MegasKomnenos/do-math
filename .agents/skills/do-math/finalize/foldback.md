# Make the final Lean edits in `{{part}}`

This is the last opportunity to change the Lean library before the program freezes it for the paper. Work through the requests for `{{part}}` from the draft, the source reader and the record writers. Make the changes you can justify and report what remains open.

Keep the statements of the root `{{root}}` and the main theorem `{{main}}` intact. If the names differ, the root proof must still use the main theorem. Other editors may be working in parallel. Your changes must work with the versions of their files you received.

## What you are given

Read all of `items.json` for your assignments and `part.json` for the modules you may change. Each item gives the origin of the request in `from` and identifies the relevant result in `declaration`. This example shows how a draft request appears in `items.json`.

```json
[{"id": "g1", "from": "draft", "declaration": "Lib.tail_le", "kind": "statement", "detail": "...", "wanted": "..."}]
```

* For `draft`, the declaration is the closest result the draft identified in the library. Read `wanted` for the requested claim and `detail` for the difference from the library. The supplied `kind` distinguishes a numbered `statement`, a displayed `formula` referenced outside its argument and a separate `assertion`.
* For `source`, the declaration is the result the library already proves. The source reader gives the stronger statement in the library’s notation in `wanted`. The report in `detail` identifies the cited work by its bibliography key and gives the location of the result. You have the reader’s report without the bibliography or the source text. The `kind` is `statement` or `assertion`.
* For `records`, the writer reports a `hypothesis`, `conclusion`, `comment` or `other` issue in `detail`. For a `conclusion` item, `draft_texts` lists the draft statements and formulas linked directly to that declaration.

In the following example, the editor can change one existing module and must preserve the statement of `Lib.count_le`. Check `modules` and `interface` in your own `part.json` for the scope of your edits.

```json
{"id": "Lib.Count", "modules": ["Lib.Count.Basic"],
 "interface": [{"declaration": "Lib.count_le", "statement": "..."}]}
```

Read the affected modules in `lean/` in full, including proofs. Use `records/` to interpret the notation. Leave the records to the writers who will follow the merge.

## Protect the rest of the proof

Limit your edits to the assigned items and their consequences. The `modules` list in `part.json` names the existing modules you may edit. It already excludes fixed definition modules.

You may add modules even if `modules` is empty. To find the folder for new files, read the `id` in `part.json` as a path under `lean/`, replacing each dot with a slash. In the example above, `Lib.Count` means `lean/Lib/Count/`. Put new files directly in that folder. If a request concerns a fixed definition module, leave it unchanged and supply the new result in an editable module of your part, adding one if needed.

Preserve the names and statements in `interface`. The list covers declarations that other folders use and those in this folder that determine what the root and main theorem mean. Preserve implicit arguments, argument order, attributes affecting other files and the bodies of listed definitions. If you need a variant, give it a separate name. Before changing or removing any other declaration, search all of `lean/` for uses, including in notation and attributes. Update local uses and preserve what other parts need.

No other editor receives your requests. If an argument needs a result that would require changes in another part, look for a proof you can supply in your own part. Leave the request open if it depends on changes elsewhere. A step that serves only this argument can be a `private` helper. Give new public declarations descriptive names and short mathematical doc comments. Leave requests from the paper out of those comments.

## Decide what would close each item

Begin with the actual declarations, their uses and the surrounding argument. Check whether the library already gives the result and whether the request is sound under the definitions in use. A proposed statement can be false. If you cannot justify it, distinguish a counterexample from an unfinished proof and describe what you established.

### Requests from the draft

To close a draft request, identify or supply a public declaration that establishes exactly the claim in `wanted`, including every hypothesis, quantifier, range, endpoint and constant. A weaker result may still help. If you add one, leave the item open and explain the difference in your note.

The draft sometimes needs only part of a theorem. Each numbered statement must match one declaration in full. If the request calls for just some conclusions of a combined result, give those conclusions a declaration of their own and derive it from the original. Keep the combined result.

### Requests from sources

A source reader has reported a stronger result than the one in the library. The paper can cite the work in place of a proof only for the result the work actually establishes. Check the reported formulation against the library’s definitions. Establish it under a separate name and show how the old result follows.

Keep any declaration protected by the interface. Where you can edit its proof, derive it from the new theorem. If the original is in a fixed definition module, show the implication separately in an editable module. You may replace an unprotected declaration with the separately named theorem and adapt its uses within your part. Check that the old statement follows even when it has no callers left. Explain the derivation in `note` if you remove the old declaration.

If you cannot establish both the stronger form and the implication, leave the request open. Keep the existing result and explain where the argument stopped. The paper may still be able to derive the particular result by specializing a cited theorem.

The program asks a source reader to compare the new declaration with the cited passage only if you close the request and the declaration survives the merge.

### Findings from records

Check what the writer reported against the proof. Weaken or drop a needless hypothesis or correct a misleading comment where appropriate. Before removing a conclusion, consider why a reader might need it even if no other declaration uses it.

For a `conclusion` finding, read `draft_texts` in the item. It lists the drafted statements and formulas linked to that declaration, including passages with no open request. Check whether the draft uses the conclusion and whether another request or caller needs it. An empty array means no direct link was found. You have neither the full draft nor other folders’ assignments. Check indirect uses in the supplied argument before removing anything.

If the finding is mistaken or the proposed removal would make the argument harder to follow, mark it open and explain why you kept the result. If a protected declaration prevents a correction, leave the finding open and identify what remains wrong even if you add a helpful variant.

## Build and check your changes

Before editing, save a copy of your modules outside `lean/` and `output/` for comparison at the end. Edit the files in `lean/` and use the broker as described under “Compiling” below.

Build after each item that changes the library so you can isolate any failure. If you cannot get an edit to compile, undo it, report the item as open and continue with the remaining requests.

If the main theorem and root have different names, check that the root proof still uses `{{main}}`. A change to an intermediate result can bypass it. Both statements and the definitions they rely on must survive the merge.

Compare your files with the saved copy. Finally, build the whole library. Name every `.lean` file under `lean/` as a target, in several commands if necessary. Submit a version that builds.

The program checks your changes with the rest of the library as you received it, then checks the merged library. If a conflict or a failed check prevents your changes from entering the merge, the program discards them together and counts all your items as open.

## What you write

Return each changed or added module in full at `output/lean/<file>`, using its path under `lean/`. If you omit a changed file, the program keeps the old version.

Write `output/report.json` using the IDs in your `items.json`. This example shows a response to the sample draft request above.

```json
{"deleted": [], "items": [{"id": "g1", "closed": true, "declarations": ["Lib.tail_lt"], "note": "..."}]}
```

In `deleted`, list only whole module files you removed, using paths relative to `lean/`. Remove a file only within your assignment and only when no remaining import or use requires it. If you removed a declaration but kept the module, return the changed file under `output/lean/` and leave its path out of `deleted`.

Give one answer in `items` for every assigned ID. Explain the outcome in `note`. For an open item, set `closed` to `false`, return `declarations: []` and explain the obstacle and any partial result.

For a closed item, set `closed` to `true`. What goes in `declarations` depends on the request.

* For a draft or source request, put the full public name of the declaration stating the requested result **first**. The program drops names missing from the merged index and sends the first surviving name for comparison. Mention supporting lemmas only in `note` so none can take the place of the requested result.
* For a record finding, list the declarations you changed. If removing a declaration resolved the issue and you changed no others, an empty list is sufficient.

If you changed nothing, return only the report. Give a reason for every open item. If the current library already states and proves exactly what a draft item needs, name that declaration and explain why no edit was necessary.
