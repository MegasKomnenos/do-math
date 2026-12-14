# Plan the simplification of the whole proof

Read the entire reduced library and divide it among editors who will work in parallel. You have the opportunity to see where two parts of the proof duplicate each other or could share a better argument. Assign each improvement that crosses a boundary to one owner. You do not edit files in the library or compile them.

The editors work from the same starting point and cannot see one another's changes. Each can modify only its own modules and must preserve declarations that other parts use. The editor who receives the merged library can then update the other parts and retire the old forms.

## What simpler means

The user asked the editors to

> iteratively read through it to find rooms to make the lean proof more simple, remove redundancies, combine similar parts, remove unnecessary dependencies, reduce the number of logical steps, simplify the steps taken, reduce the amount of arithmetic computation, etc etc anything to make it be more elegant and digestible

Think about what a mathematician must understand to follow the proof. An intermediate bound may obscure a direct application of monotonicity. Two definitions and a lemma connecting them may express a single idea. If every use of a statement begins with the same conversion, a better formulation could remove that work throughout the argument.

Look both for pieces that add little and for ideas worth making explicit. A one-use lemma may fit naturally inside a proof, or the imported library may already supply it. Repeated arguments may deserve a common lemma. A shorter automation call helps little if it hides the reason a difficult step works. Consider unused assumptions, redundant cases, excessive generality and comments about the research that a reader of this proof cannot use.

## What you are given

- `lean/`: the whole library. Read it in full, proofs included. The finding that matters most to this step, the same fact proved in two places, is found only by a reader who has seen both places.
- `records/`: records retained from the research. If selection changed the proof of `{{root}}`, its old record can describe a different argument. Trust the current Lean. Open a record where the Lean shows how a step is verified and not what the argument is for.
- `rests-on.md`: for each element of the library, the elements that its statement names and the elements that its proof names, from the index after selection, restricted to retained elements. Read it in full. Use it to locate callers and dependencies across modules. Check the actual Lean to see how often a caller uses a result and to find uses outside proof terms.

## The parts

A part is a set of modules that one session will simplify. Every module of the library outside the definition modules lies in exactly one part. The definition modules, which the first line of `rests-on.md` names, lie in none, because nobody changes them. The module of the root lies in a part like any other. The root `{{root}}` and the main theorem `{{main}}` keep their names and their statements, whichever part holds them, and definitions underlying either statement keep their exact text. Follow references through the bodies of those definitions too.

Cut the library where the mathematics cuts. A part should be one portion of the argument, such that the session that takes it can read all of it, proofs included, more than once, and can understand what it proves without the rest. As a sense of scale and not a rule, that is a few thousand lines of Lean.

Count what crosses a cut. Every declaration that another part uses is frozen in name and statement for the session that owns it. So a cut through the middle of one argument freezes much of what most needs improving, while a cut between two arguments that meet in a few stated results freezes only those. Where two modules hold duplicates of each other, putting them into one part lets one session resolve the duplication without assigning a cross-part improvement.

For each part, write what is worth simplifying inside it. The session of that part reads your text as the starting point of its work, and it knows nothing of your reading. Name declarations and modules, say what you saw and what would be simpler, and say where a proposal is something you read and did not try, since you compile nothing. That session will read its part for itself and find more. You need not be exhaustive, and you should not withhold a finding because it is small. If you read a part and found nothing worth changing, say that in those words, so that silence is not taken for a part that was not read.

## What crosses parts

Some improvements require changes in more than one part. For example, look for the following opportunities.

- A lemma that two parts each prove.
- A lemma that several parts would use and that does not exist yet.
- A statement in one part that the proofs of another convert each time they apply it.
- Two definitions in different parts that denote one object.

Each item has one owner, which is a part. The owner is the part in whose modules the form that is to remain stands or will stand. Choose it so that the parts that will use the result can import the owner's module without an import cycle.

Write under `what` the task of the owner, in a form the owner can carry out alone. Say which declaration it adds or restates, under which name the new form enters where a statement used by others would have to change, and that the old declaration stays under its name, derived from the new one. Under `touches`, name the other parts whose modules use what the item changes. The session that arranges the library after the merge reads this to finish the item there.

If an item cannot be given to one part in a way that part can carry out alone, change the cut so that the modules concerned lie in one part, or leave the item out.

## What you write

`output/review.json`, in this form:

```json
{"parts": [{"id": "counting", "title": "...", "modules": ["Lib.Count.Basic"], "inside": "..."},
           {"id": "series", "title": "...", "modules": ["Lib.Series"], "inside": "..."}],
 "cross": [{"id": "x1", "owner": "counting", "what": "...", "touches": ["series"]}]}
```

- `parts`: for each part an `id` (a short lowercase word, of letters, digits and hyphens, beginning with a letter, which names folders), a `title` that says which portion of the mathematics the part is, its `modules` by module name, and `inside`, the text described above.
- `cross`: for each item an `id`, the `owner` (the id of a part), `what`, and `touches` (ids of parts). An empty array when you found none.

The program accepts the review when the partition is exact and when every cross-part item has one owner that is a part. The partition is exact when every module outside the definition modules is in exactly one part and no other module appears in a part. Check both before you end, with a short script if the library is large.
