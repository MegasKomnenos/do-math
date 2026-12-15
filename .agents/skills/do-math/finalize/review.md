# Plan the simplification of the whole proof

Study the entire proof of `{{root}}` and decide where a change would make the argument easier to follow. Divide the reduced library into parts that editors can simplify in parallel. Your task is to read and plan. Do not change or compile Lean files.

All editors start with the same library. Each works within one part and must preserve everything the others rely on. When an improvement spans several parts, assign it to one editor and explain the division of work in the instructions for each affected part. After the program merges the edits, a single editor can update uses throughout the library and remove obsolete declarations.

## Study the whole argument

Read `rests-on.md` in full. Its first line identifies the fixed definition modules. These are the local modules imported directly or indirectly by the module that originally stated the root. The rest of the file shows how declarations in the reduced library depend on one another, according to the index made after selection.

Then read all of `lean/`, including the proofs. Check how each result is used. The list can’t tell you how often a proof uses a result and may miss uses in notation or attributes.

Consult `records/` to understand the purpose of a step. These records come from the research. The selector may have replaced the proof of `{{root}}` while the record still describes the earlier argument. Base your plan on the current Lean files.

## What makes this proof easier to follow?

Trace the proof of `{{root}}`. If the main theorem `{{main}}` is a separate result, examine how the proof uses it. Identify the ideas that explain why the argument works and the steps that make those ideas hard to see.

Look across the whole library as you read. A conversion that seems harmless in one proof may recur wherever a lemma is used. Changing the lemma might simplify all those proofs at once.

Look for ways to make the argument simpler and more elegant. Judge each opportunity by what readers would need to understand before and after the change. Several cases may admit the same argument, or a long chain of estimates may serve only to establish a bound that follows directly from monotonicity. Check whether an intermediate result contributes an idea or simply restates a premise.

Giving an important idea its own lemma can help. So can removing unnecessary assumptions, dependencies and computation. A shorter call to automation may leave readers with more to reconstruct.

The editors must preserve the names and statements of the root and main theorem. To identify the definitions they must also preserve verbatim, start at both statements. Follow each referenced declaration through its statement and, for a definition, through its body as well.

## Divide the work

Assign each module outside the fixed definition modules to exactly one part. Include the root module. Leave the definition modules out of all parts.

Group modules by the argument an editor needs to understand. Keep each part small enough for one editor to work through repeatedly. Make it easy to identify the results the part needs from elsewhere.

Splitting a tightly connected argument may prevent either editor from changing the formulations most in need of improvement. Keeping duplicate arguments together lets a single editor resolve them.

In the `inside` field for each part, describe the opportunities you found. Name the modules and declarations, explain what makes the argument harder to follow than necessary and suggest ways to improve it. Make clear which ideas remain untested. Editors will investigate further. If you see no way to improve a part, say so and describe what you examined.

## Improvements that span several parts

Assign each improvement that spans several parts to a single owner. Choose the part where the shared result belongs and check that the other parts can import it without creating a cycle. Only the owner receives the item. Along with the assignment for that part and the reduced Lean library, the program sends the owner just `id` and `what`.

Write `what` so the owner can use it on its own. Name the result, explain the improvement, identify the affected uses and specify what the owner can do without anyone else’s changes. If the new formulation would break another part, tell the owner to introduce it under a separate name and derive the old declaration from it. List the other affected part IDs in `touches` so the editor of the merged library can finish the work there.

In `inside` for each other affected part, explain what the owner will try and which changes must wait for the merge. Otherwise, two editors might independently introduce the same lemma, or one might rely on a change the other never makes.

If no editor could start the improvement independently, consider grouping the affected modules together. If you keep them separate, leave the item out of `cross`. You can suggest it in `inside` as work to defer until after the merge.

## What you write

Write `output/review.json` in the following format.

```json
{"parts": [{"id": "counting", "title": "...", "modules": ["Lib.Count.Basic"], "inside": "..."},
           {"id": "series", "title": "...", "modules": ["Lib.Series"], "inside": "..."}],
 "cross": [{"id": "x1", "owner": "counting", "what": "...", "touches": ["series"]}]}
```

Give each part a short, unique `id` for its folder. Start with a lowercase letter and use only lowercase letters, digits and hyphens. Identify the subject in `title`, list the module names in `modules` and give the editor your assessment in `inside`.

Give each `cross` item a unique `id`. Identify the responsible part by ID in `owner`, describe the work in `what` and list the other affected part IDs in `touches`. Use `cross: []` if no improvement spans parts.

Before submitting, check the division of work against `lean/` and the fixed modules listed in `rests-on.md`. Check that each owner exists and can carry out the proposed work while the other parts stay unchanged.
