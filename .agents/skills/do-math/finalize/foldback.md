# Make the final Lean edits in `{{part}}`

This is the last opportunity to change the Lean library before the program freezes it for the paper. Work through the requests for `{{part}}` from the draft, the source reader and the record writers. Make the changes you can justify and report what remains open.

Keep the statements of the root `{{root}}` and the main theorem `{{main}}` intact. If the names differ, the root proof must still use the main theorem. Other editors may be working in parallel. Your changes must work with the versions of their files you received.

## What you are given

Read `items.json` in full to find your assignments and `part.json` to find the modules you may change. Each item gives the origin of the request in `from` and identifies the relevant result in `declaration`. Here’s how a draft request appears in `items.json`.

```json
[{"id": "g1", "from": "draft", "declaration": "Lib.tail_le", "kind": "statement", "detail": "...", "wanted": "..."}]
```

* For `draft`, the declaration is the closest result the draft identified in the library. Read `wanted` for the requested claim and `detail` for how it differs from what the library supplies. The `kind` field distinguishes a numbered `statement`, a displayed `formula` referenced outside its argument and a separate `assertion`.
* For `source`, the declaration is the result the library already proves. In `wanted`, the source reader gives the stronger statement in the library’s notation. The report in `detail` identifies the cited work by its bibliography key and locates the result. You have the reader’s report but no bibliography or source text. The `kind` is `statement` or `assertion`.
* For `records`, the writer reports a `hypothesis`, `conclusion`, `comment` or `other` issue in `detail`. For a `conclusion` item, `draft_texts` lists the draft statements and formulas linked directly to that declaration.

In the following example, the editor can change one existing module and must preserve the statement of `Lib.count_le`. Check `modules` and `interface` in your own `part.json` to see what you can change.

```json
{"id": "Lib.Count", "modules": ["Lib.Count.Basic"],
 "interface": [{"declaration": "Lib.count_le", "statement": "..."}]}
```

Read the affected modules in `lean/` in full, including the proofs. Use `records/` to interpret the notation. Leave the records unchanged. After the merge, the record writers will describe the revised declarations.

## Protect the rest of the proof

Limit your edits to the assigned items and their consequences. The `modules` list in `part.json` names the existing modules you may edit. It already excludes the fixed definition modules.

You may add modules even if `modules` is empty. To find the folder for new files, read the `id` in `part.json` as a path under `lean/`, replacing each dot with a slash. In the example above, `Lib.Count` means `lean/Lib/Count/`. Put new files directly in that folder.

If a request concerns a fixed definition module, leave it unchanged. Supply the new result in an editable module in your part, adding one if needed.

Preserve the names and statements in `interface`. This list covers declarations that other folders use and those in this folder that determine what the root and main theorem mean. Preserve implicit arguments, argument order, attributes that affect other files and the bodies of listed definitions. If you need a variant, give it a separate name.

Before changing or removing any other declaration, search all of `lean/` for uses, including in notation and attributes. Update local uses and preserve what other parts need.

No other editor receives your requests. If an argument needs a result that would require changes in another part, look for a proof you can supply in your own part. Leave the request open if it depends on changes elsewhere.

A step that serves only this argument can be a `private` helper. Give new public declarations descriptive names and short mathematical doc comments. Leave requests from the paper out of those comments.

## Decide what would close each item

Start with the actual declarations, their uses and the surrounding argument. Check whether the library already supplies the result and whether the request is sound under the definitions in use. A proposed statement can be false. If you can’t justify it, distinguish a counterexample from an unfinished proof and explain what you established.

### Requests from the draft

To close a draft request, identify or supply a public declaration that establishes exactly the claim in `wanted`, including every hypothesis, quantifier, range, endpoint and constant. A weaker result may still help. If you add one, leave the item open and explain the difference in your note.

The draft sometimes needs only part of a theorem. Each numbered statement must match one declaration in full. If the argument needs two conclusions of a four-part lemma, a new declaration for just those two lets readers see at once which facts matter. Give the requested conclusions a declaration of their own and derive it from the original. Keep the combined result.

### Requests from sources

A source reader has reported a stronger result than the one in the library. The paper can cite the work in place of a proof only for the result the work actually establishes. Check the reported formulation against the library’s definitions. Establish it under a separate name and show how the old result follows.

Keep any declaration protected by the interface. Where you can edit its proof, derive it from the new theorem. If the original declaration is in a fixed definition module, show the implication separately in an editable module.

You may replace an unprotected declaration with the separately named theorem and adapt its uses within your part. Check that the old statement follows even if no callers remain. If you remove the old declaration, explain the derivation in `note`.

If you can’t establish both the stronger form and the implication, leave the request open. Keep the existing result and explain where the argument stopped. The paper may still be able to derive the particular result by specializing a cited theorem.

The program asks a source reader to compare the new declaration with the cited passage only if you close the request and the declaration survives the merge.

### Findings from records

Check the writer’s finding against the proof. Where appropriate, weaken or drop an unnecessary hypothesis or correct a misleading comment. Before removing a conclusion, consider why a reader might need it even if no other declaration uses it.

For a `conclusion` finding, read `draft_texts` in the item. It lists the drafted statements and formulas linked to that declaration, including passages with no open request. Check whether the draft uses the conclusion and whether another request or caller needs it.

An empty array means the program found no direct link. You have neither the full draft nor the assignments for other folders. Check the supplied argument for indirect uses before removing anything.

If the finding is mistaken or the proposed removal would make the argument harder to follow, mark the finding open and explain why you kept the result. If a protected declaration prevents a correction, leave the finding open and identify what remains wrong even if you add a helpful variant.

## Build and check your changes

Before editing, save a copy of your modules outside `lean/` and `output/` for comparison at the end. Edit the files in `lean/` and use the broker as described under “Compiling” below.

Build after each item that changes the library so you can isolate any failure. If you can’t get an edit to compile, undo it, report the item as open and continue with the remaining requests.

If the main theorem and the root have different names, check that the proof of the root still uses `{{main}}`. A change to an intermediate result can bypass the main theorem. Both statements and the definitions they rely on must survive the merge.

Compare your files with the saved copy. Finally, build the whole library. Name every `.lean` file under `lean/` as a target, using several commands if necessary. Submit a version that builds.

The program checks your changes against the rest of the library as you received it, then checks the merged library. If a conflict or failed check prevents your changes from entering the merge, the program discards all your changes together and counts all your items as open.

## What you write

Return each changed or added module in full at `output/lean/<file>`, using its path under `lean/`. If you omit a changed file, the program keeps the old version.

Write `output/report.json` using the IDs from your `items.json`. This example shows a response to the sample draft request above.

```json
{"deleted": [], "items": [{"id": "g1", "closed": true, "declarations": ["Lib.tail_lt"], "note": "..."}]}
```

In `deleted`, list only whole module files you removed. Use paths relative to `lean/`. Remove a file only if it’s within your assignment and no remaining import or use requires it. If you removed a declaration but kept the module, return the changed file under `output/lean/` and leave its path out of `deleted`.

Give one answer in `items` for every assigned ID. Explain the outcome in `note`. For an open item, set `closed` to `false`, return `declarations: []` and explain the obstacle and any partial result.

For a closed item, set `closed` to `true`. What goes in `declarations` depends on the request.

* For a draft or source request, put the full public name of the declaration stating the requested result **first**. The program drops names missing from the merged index and sends the first surviving name for comparison. Mention supporting lemmas only in `note` so none can take the place of the requested result.
* For a record finding, list the declarations you changed. If removing a declaration resolved the issue and you changed no others, an empty list is enough.

If you made no changes, return only the report. Give a reason for every open item. If the current library already states and proves exactly what a draft item needs, name that declaration and explain why no edit was necessary.
