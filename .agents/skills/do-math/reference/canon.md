# Finding and using work in the canon

Start with the mathematics you need. Search in your own words before you choose a direction or work out a new idea. A useful result may have a name you have never seen, or an earlier attempt may have met the same difficulty in another problem. Read the whole answer, then use the index and dependency listings to see what surrounds each lead. Open the sources to decide what you can use and what you would still have to prove.

Your pack shows the frontier, the account of the whole problem (`q0`), the top of the index and the board at launch. They can all change. Use `commands.updates` for current work, messages and questions. The commands below let you inspect the published mathematics and trace it back to its evidence.

## Searching the canon by meaning

Each time you turn to a new piece of mathematics, search for it before you begin. This includes a lemma, definition, case, construction, computation or approach that occurs to you midway through a task. An earlier search for the main result may never have raised this new question. Writing up existing work, compiling it or passing it on does not in itself start a new investigation.

On resumption the same rule applies to new work. When taking over a task, start with the [handover](taking-over.md). Read any answer it points to before repeating the question, and search for the next mathematics in light of what the canon holds now. When delegating a piece of work, give the researcher the relevant answers to read in full or have them search for it themselves.

### The request

Write one question per UTF-8 file, up to 20,000 characters each. Tell a colleague who has not followed your work what you want, how you define the objects and which assumptions you have. Add the Lean statement if you have one. Give full Lean names for familiar definitions so the program can point readers to declarations that use them. You can ask entirely in words. If you already know a result and need something else, say so.

For example, `work/need.txt` might contain

```text
For a natural number n, can I bound the sum from 0 through n below by half
the square of n? I use Tri.tri for that sum. A closed form would help too.
My target is 2 * Tri.tri n ≥ n * n.
```

Take the argument array `commands.search` from your pack or `input.json`. Append the options **after the session folder**. In these examples `python` and `<search tool>` stand for the first two entries. Pass each argument separately. Relative request paths start in the shell's current directory. Use forward slashes, since Bash treats a backslash as an escape.

```text
python <search tool> <session folder> --file work/need.txt
python <search tool> <session folder> --file work/need.txt --file work/other.txt
python <search tool> <session folder> --file work/need.txt --folder Tri.Bounds --folder Tri.Sums
```

For several independent questions with the same scope, give all their files in one command, repeating `--file`. Each receives a separate answer. If one question grows out of an answer, read that answer before asking the next question.

### Choose the scope

Search the whole canon when you cannot say where the result would be filed. When you can identify the relevant part of the library, give `--folder` once per folder or module. Each name includes the module of that name and every module beneath it. Choose the folders that could hold the answer, including modules you have yet to open. A familiar definition can have applications far outside its own folder. Narrowing the scope can save time, but cannot tell you what lies outside it.

| Material | What readers receive |
|---|---|
| Elements in scope | Index descriptions, the current standing shown in listings and the Lean statement of each theorem. Readers see the source of definitions, except that for a definition longer than 60,000 characters they get the signature and length. The search includes supporting definitions from elsewhere as context. Its canon hits stay in scope. |
| Approaches | Entries for statements in scope, including settled statements. Review comments can explain why a method failed or what it still offers. |
| Questions | In a search without `--folder`, the available current accounts other than `q0`. Use `question q0` for the latest account of the whole problem. |
| Unpublished work | Available producer and submission reports, even in a narrowed search. At review the search also includes candidate record descriptions with Lean statements or signatures where available. |
| Earlier versions | Add `--history` to search the history of elements in scope. For a question's history, use `question <id> --history` separately. |

Each reader is a model given one part of the material, without tools. The reader looks for the mathematics behind the names, including connections through definitions and implications. For current elements the search leaves out the written proofs and explanations, theorem bodies, private helpers, computation files and the change log. A split across readers can separate an explanation from its context. Readers can also miss relevant mathematics in the material they do see.

For unpublished work the search skips your own pipeline, the line of work that connects a producer, its peer and the review of their candidate. A submission has a pipeline of its own. While you are producing, it also skips the separate pipelines for your task's own submissions. If you are the peer or reviewer of a submission, the submitting task's report can still appear. Two accounts of the same calculation need not be independent evidence. A report can come from a predecessor when the current session has yet to write one. Use the path in the answer. The search does not read the producer's notebook or a peer's working report.

### The answer

The command prints a list of answer files, one per question, with counts of the hits. **Read every file in full before acting on its question.** Read long files in consecutive portions. A tool can show the beginning and the end while dropping the very line that changes the argument.

The answer starts with the research revision, reader information and the request path. It abbreviates a long question, so keep the request itself. Within each section the search interleaves the readers' choices, starting with each reader's first choice. Canon hits recognized as names in your request appear last in their section. Position alone tells you little about the importance of a result.

In one investigation of points ordered from left to right, a researcher needed to show that a cap inside a cup has at most two points. In a cup every increasing triple turns up, and in a cap every such triple turns down. A triple cannot do both. The canon had a useful result under a different description. For drawings in general position, a set is a cup exactly when its cap width is at most one. By definition, width at most $a$ bounds each cap by $a+1$ points. Starting with the cup and taking $a=1$ gives the bound. The equivalence requires general position, though the argument from strict turns works without it.

A researcher missed that result by reading only selected parts of a long answer. Even a reader who found it still had to unfold the definition, use the equivalence in the right direction and notice the extra hypothesis. Treat the `why` line as the search reader's explanation of what to open. Check it against the source.

| Hit | Where to follow it |
|---|---|
| Canon element | Open `view <element>` and `index <module>`. Read the exact statement, definitions, argument and verdict before relying on it. |
| Approach | Use `view <statement> --approach <key>`. The answer gives the title, length and a reason to look. Read the entry for what stopped the work. A publication during the search can change the title or text under the same key. Compare the history if the entry no longer matches the explanation. |
| Question | Use `question <id>` for the current account, grounds and review comments. |
| Unpublished work | Read the indicated passage in the report or candidate within the scope of your assignment. Check the live board and coordinate where appropriate. |
| History | Use `view <element> --part history`. Check which version the hit describes against the current declaration and record. |

A hit in a report tells you what had been written by the time the search collected the material. The session may have changed its report since then. A separate section identifies work with a candidate awaiting publication. Review chose to publish the candidate, but the producer's report can claim more than the candidate does. The reviewer can decline a replacement or withhold acceptance of a proof. Publication can defer part of the change. Use these leads for coordination. Check unpublished mathematics for yourself. A proof cannot rely on it as a shared premise until it enters the canon.

At the end, read `Read:` and `Not read:` together. The counts describe the material for which the search obtained answers, within the scope above. A part is the portion of one kind of material assigned to a reader. If even one question lacks a usable response for that part, the search drops the part's results for every question in the command. A module may span several parts, so check the element count and the reported gaps as well as the module count. Missing reports, limits you chose and failures have different consequences. An `Incomplete:` notice identifies a gap in the run. Even a complete run with no hits establishes only that the search returned none. Use the listings below when you need to account for every element a particular rule selects.

### How the answer reaches you

The command waits for the search. In Claude, give Bash the longest timeout the tool allows. If it moves the command to the background, recover the output when it finishes. In Codex, save the printed list to a file in your working folder and wait on the running command without sending input, repeating the wait within the turn until it exits. See [Tools and working files](tools.md) for long commands and messages.

* **Exit 0** gives the list even for an incomplete search. After an incomplete result, repeat the original request to retry missing parts. If a provider limit lists a retry time, wait until then. If a gap persists, identify the missing material in your report and check the relevant sources directly where possible. Check the new list and reread the answers. A retry can rewrite them.
* **Exit 124 with `waiting: true`** means the command stopped waiting and the search continues. If a wait is interrupted, repeat the original request to rejoin the search or obtain its result. A session receiving runner messages may also get the list or error, including for a search started by a sub-agent in its folder. A notice of an incomplete result counts as delivery.
* **Exit 1 with `error`** describes a failed command. Fix an invalid request. If the process ended without an answer, repeat the command to resume from saved work. A search waits while a publication is being installed so that it can read the updated index. If the error says no runner is available to finish the publication, or that the files and index disagree without an intervening publication, report it to the operator. An argument parsing error prints usage information and exits with 2.

Reuse depends on the questions in order, scope, history option, reader configuration and pipeline. Renaming a request file does not force a fresh reading. While a matching search runs, you wait on it. At the same publication revision you can receive a stored answer with the original paths and an older picture of work in progress. Refresh the board separately.

After a publication, an active search or an answer still waiting for delivery can return an earlier revision. Check the revision in the answer against `commands.updates`. Repeat a delivered request for a fresh search when the canon has moved on. Include paths to useful answer files in your handover. Cleanup retains the answers, but they cannot include results published later.

## Reading the canon: the commands

Use the `commands.canon` array. Replace `<command>` with just the command name, leave the session folder in place and append all other arguments after it. For example, the shorthand `view Tri.two_mul_tri --full` means

```text
python <canon tool> view <session folder> Tri.two_mul_tri --full
```

The reading commands use the published index, records and judgments without starting Lean. They print text. A handled error gives a JSON `error` and exit code 1. If an element has been retired, the message points to the statement that now carries its proof. A proposed addition has no published view yet. Read it in the candidate if that is part of your assignment.

### Browse by subject

The top of the index lists every folder directly under the library with counts for its entire subtree, and every module filed directly under the library. Descend one level at a time. A folder's description may lag behind its contents. If the description is missing, the name and counts can still give you reason to open it.

| Command | What you get |
|---|---|
| `index` | The current top level, with the research revision and totals. |
| `index <folder>` | Its description and every immediate folder and module, with descriptions and counts. |
| `index <module>` | The module line and every element in the module, with a final count. If the name also denotes a folder, its listing follows. |
| `list` | One line per public element, followed by a count. |
| `list --module Tri.Bounds` | All elements of `Tri.Bounds` and its descendants, including `Tri.Bounds.Upper`. Matching uses whole name components. |
| `index --due` | Missing or outdated descriptions, untested entries, reports about navigation, marked folder boundaries and unusually long listings for the organizer to investigate. |

### Follow a dependency

Use at most one selector per `list`. With `--uses` or `--used-by`, add `--deep` to continue along the same relation at every depth. A record marks a result that carries the argument as a `unit` and a move within one proof as a `step`. Add `--units` to any `list` command to display just the units. A deep traversal still follows the dependencies through steps.

| Command | What it selects |
|---|---|
| `list --uses <element>` | Canon declarations used by this proof or definition body. |
| `list --used-by <element>` | Proofs and definition bodies that use this particular declaration. |
| `list --about <element>` | Those uses plus mentions in statements and types. |
| `list --remaining` | Frontier entries with a missing, defective, unconfirmed or held proof, or with a refuted premise. Settled statements and settled refutations close their branches. |

These listings return everything their rule selects in the indexed library. Read to the count and record the revision and command when coverage matters. A listing of references to one definition cannot find every theorem about the same object under another definition. Follow statements of agreement and repeat the traversal for the other names.

A traversal follows the declarations the proof actually names. It does not switch to every other proof of the same statement. To assess a challenge, start with the declaration in question and read each use for the part it needs. To find uses of the statement through any proof, open the statement's own declaration, identify the alternatives under `proofs` and traverse each name. A second proof may preserve settlement even if the first loses support.

### Open the evidence

`view <element>` combines the Lean statement and source location with the record's description and the current judgments. For a definition it also shows the Lean text. For a theorem, a statement may be settled even if the proof under this particular name has a gap. Read them as described below.

* `--full` adds the available record sections and the approach entries filed under this declaration. To inspect the raw header, open the record itself.
* `--part statement`, `--part explanation`, `--part proof` and `--part literature` each print one written section. `--part source` prints the Lean declaration. Use it when the signature leaves implicit arguments or notation unclear, and inspect the enclosing module or compile a copy if needed.
* `--part approaches` prints all entries under this name. `--approach <key>` prints one entry. Repeat that option for several keys instead of combining it with `--part` or `--full`. Identical review comments appear once, with pointers from the other entries. For an alternative proof, follow the pointer to the statement's own declaration.
* `--part history` prints earlier material, including replaced Lean proofs, differences for written texts and the records of proofs retired into this statement. Within a difference, `+` marks lines of the older text and `-` marks lines of the replacement at that revision. The replacement may itself have changed since.

In the summary, `objects` names the canon definitions used in the statement or body. `used by` shows up to forty uses, with the command for the rest. `stated with` counts mentions in statements or types. `library` names imported theorems. `questions` points to questions that name the element in backticks, and `under way` shows objectives associated with this statement on the board. Absence from either line can just mean nobody named the element there.

### Where a statement stands

Suppose the search for a lower bound found this listing.

```text
Tri.two_mul_tri · theorem · unit · open; follows from open statements — Twice the sum through n is n(n + 1).
```

The identity would give the bound because $n(n+1)=n^2+n\ge n^2$. The line says the identity itself still needs support. In the view, suppose `this proof` says `follows from Tri.tri_succ` and `verdict` says review accepted the induction. That verdict confirms the deduction from the recurrence. Open `Tri.tri_succ` to find out what is missing. If another declaration supplies an accepted proof of the same identity from settled premises, the identity can be settled while the induction still depends on an open recurrence.

Read the lines together.

* **`statement`** gives the result across all proofs. **`this proof`** describes the route under this declaration alone. **`rests on`** names the theorem declarations that route uses, each with the status of its statement. In a listing, a line marked `another proof of` describes that particular proof.
* **`verdict`** gives the judgment and reason, when available. Read it even for a correct proof. A reviewer can call attention to an error in the explanation or an opportunity to simplify. The identifier after `for statement` can stay the same across different proofs of the statement. A definition or unproved statement can have a review comment without a proof judgment. Initial complete Lean proofs and the organizer's checked additions can count as accepted without official review.
* **`proof form`** distinguishes a complete Lean body, a written proof with unfinished Lean and no proof. **`axioms`**, when present, reports what Lean found through the declaration's dependencies. Check the form and axioms of the exact declaration you plan to use. A complete body that calls an unfinished proof can still depend on `sorryAx`, even if a different declaration proves the same statement formally.

| Words in the view | What follows |
|---|---|
| `open` alone, or `no proof` for a particular route | No proof is recorded there. This says nothing about the literature. |
| `follows from` | The deduction is correct under premises that still need support. Check whether the deduction itself is also held for improvement. |
| `the proof has a gap or an error` | A defect was found in the proof. The proposition may still be true. |
| `the proof is not yet confirmed` | A check is missing or inconclusive. Read the reason where available. |
| `the proof uses a disproved statement` | A premise has a settled refutation. The route needs revision. |
| `proved` with a simpler or more explanatory proof sought | A correct argument exists. A hold here or further down that argument prevents settlement through it. `proved by another proof` directs you to a different declaration. |
| `proved` with a statement about formal verification | An accepted route settles the statement. The view distinguishes a formal proof from a route that still needs formalization. |
| `disproved` | A proof of the negation exists. If the view still seeks an improvement to that argument, the negation is not settled. A settled refutation closes the branch. |
| `contested` | The research has conflicting arguments. Check the detailed statement line and the frontier's conflict list before drawing conclusions about settlement. |

Opposing arguments can both have been judged correct even if one is held. The detailed view then says which side, if either, is settled. When accepted routes would settle both sides, the runner excludes both as premises for settlement and flags the conflict for comprehensive review. Raise any conflict you find with the arguments on both sides.

A `concern` records doubt and leaves the verdict in force. A finding under `later review` can withdraw or restore confirmation. Read the verdict again and trace the affected uses. An annotation marked as referring to an earlier proof predates a replacement. The absence of that mark does not prove the reviewer saw the current proof. A finding can arrive under the same declaration name after a replacement. Compare the argument the reason describes with the actual source, record and history. If they disagree, report the discrepancy with the versions and the step in question.

### Frontier, questions and publications

`frontier` follows each route from the root down to its unmet premises. If your assignment supplies a local goal, the frontier and `list --remaining` start there. The library, board and questions remain shared. Read `other proof` as an alternative route. A settled premise closes its branch. When an intermediate step has just one accepted proof, the frontier can show the premises of that proof in the step's place. It keeps the step visible if it is refuted or uses a refuted premise. Use `list --uses` to recover the direct dependencies. A line marked `shown above` refers to an earlier occurrence. Work can remain outside the frontier, and an accepted deduction can still leave work on the statements below it. Check `root_state` in `commands.updates` for settlement. The whole research problem requires formal settlement in one direction. A local goal can be settled or refuted by an accepted written proof with settled premises.

The frontier also lists questions. Open `question <id>` for the grounds, current account, any commentary, proposed resolutions and reasons for merges. An alias leads to the surviving question. Add `--history` for earlier accounts and differences, including material under former names. After a chain of merges this can be the only place to find an account, even when the survivor has no current text. Use `questions --resolved` for resolved questions with their statements and `questions --proposals` for proposals returned for revision or declined.

Check what resolved a question. For questions other than `q0`, review can accept a resolution when the account answers what the question asks. A question about a subinstance goal can also be resolved when that goal is settled or refuted, or when all associated goals have reached one of those outcomes after a merge. Only formal settlement of the whole problem resolves `q0`. A question can stay open after a useful exploration. Check the board in `commands.updates` to see which pipeline holds the question. If publication defers the account, the runner creates a reconciliation submission for a new peer. Look for the question on the board entry for that new submission.

`log` lists the latest twenty published changes from review, grouped with organizer accounts where available. Use `--last N` for a different positive count and `--full` for details of each selected change. Use `log <change>` for one. For recent work on `q0`, read change descriptions, including submissions. The next exploration can begin before the organizer updates the account.

A description and the reviewer's assessment can cover the entire proposal even when only part entered the canon. Compare the additions, replacements and deferrals with the current views. Under `knowledge/changes/<id>/`, `applied.json` records what took effect, `assessment.json` gives the judgments and names the feedback file, and `provenance.json` identifies the sessions and any submission. Check the actual proof a question account relies on, especially if a replacement was deferred. A published resolution can cite a proposed replacement that did not enter with it. A proposal held back in full has no published change of its own.

## Occasions for reading

**When you take something on.** For a statement, read `view <element> --full`. If it has many approaches, start with the ordinary view, which gives each key and the beginning of the stopping point. Read the record sections separately and open the relevant entries in full. Run `list --about` for each definition on the `objects` line and read the listings to choose what to open. For a question, read its account and follow the objects and arguments it names.

**Before trying an approach.** Search for the idea, even if you expect it to have been tried on a different statement. Read matching entries in full and check the relevant question accounts. A demonstrated obstacle excludes only what the argument rules out. A step nobody took may be where you can resume. If you get stuck, ask about the obstacle itself. Check the approaches on nearby statements, including those found with `list --used-by`, and revisit `question q0` and the recent changes. When several methods stop at the same point, compare what they overlook. The answer may suggest a new way to understand the object itself.

**Before introducing an object or claiming a result is new.** Look for equivalent definitions, stronger results and tools you can use directly. Check the [imported library](lean.md) too. Use earlier results by name even if you need only one consequence. If you discover that you have rederived a result, cite it and identify what your work adds. Look for premises you can remove, conditions you can weaken and simpler arguments made possible by existing results. Check agreement across domains, conventions and boundary cases before transferring an argument. State a needed correspondence as a theorem. For computation, inspect the inputs, arithmetic, range and outputs behind the claim.

State what you actually searched. If a description failed to lead you to a useful element, report the folder or module, the element and the purpose you had before you knew its name. Use the place your role provides for that report. Before developing new theory to fill a gap, also search the [literature](literature.md) with the means available to you.

## Elements

An element pairs a public declaration with its [record](records.md). A `theorem` states a proposition. The other kinds are definitions, including `def`, `opaque` and `inductive`. A structure appears as an inductive type, and an abbreviation or instance as a definition. Name your instances so their records have stable names.

Private helpers and declarations generated by Lean have no separate elements. Their dependencies can still appear in the index under the public declarations that use them. Reserve `private` for work internal to a proof. If another module could use the result, give it a public declaration and a record. Search the Lean source files for private helpers when needed. A helper you find there cannot be imported by name from another module. An organizer can expose a reusable lemma.

### Where the canon is

The `instance` field of `input.json` locates the instance folder. Under `canon/`, the declaration `Tri.two_mul_tri` has its record at `records/Tri/two_mul_tri.md`. Its evidence is under `evidence/Tri/two_mul_tri/` and its approaches under `approaches/Tri/two_mul_tri/`. Declaration paths escape characters Windows forbids and literal percent signs as `%` followed by two hexadecimal digits. A reserved name such as `Aux` gets a trailing `%`.

The module name follows the file path independently of the declaration's namespace. For example, `Tri.Sums.Closed` lives at `lean/Tri/Sums/Closed.lean`. Its line is `descriptions/modules/Tri/Sums/Closed.md` and its folder description is `descriptions/folders/Tri/Sums.md`. Look under `questions/` for accounts, `history/` for earlier material and `bibliography.bib` for sources. The program maintains `index.json`, `records.json` and `descriptions.json`. Published changes, comprehensive reviews and organizer decisions live separately under `knowledge/changes/`, `knowledge/reviews/` and `knowledge/organizations/`.

Treat these shared files as read-only. Work on a copy with `checkout <folder>` as [Lean](lean.md) describes. Peers and organizers propose changes from their own output folders. The runner installs them at publication.

## Lean conventions of the canon's files

Put a new element in a new module under the instance's library name. A module can hold several related declarations. Choose a folder by subject, creating one for a distinct body of work when appropriate. Use descriptive declaration and module names unlikely to collide with concurrent additions. A peer cannot add a declaration to an existing module. The [organizer](organizer-output.md) has a separate procedure for exposing a private theorem in place.

For example, this module records the dependence of a written induction on the recurrence for triangular numbers.

```lean
module

public import Tri.Succ

@[expose] public section

namespace Tri

/-- Twice the sum through n is n times its successor. -/
theorem two_mul_tri (n : Nat) : 2 * tri n = n * (n + 1) := by
  have step := tri_succ n
  sorry

end Tri
```

Begin with `module`. Use `public import` for dependencies and `@[expose] public section` so importers can refer to the declarations and unfold definitions. The instance's original root has its own module. This convention does not require moving a subinstance goal. If a later proof of the original root may need your module, import the definitions it uses without importing the root. Otherwise those imports would form a cycle. Keep prose to short doc comments.

* For a statement with no proof, use `by sorry`.
* For a written proof, use plain `have h := name arguments` lines to name exactly the statements the argument relies on, then end with `sorry`. Give arguments where you specialize a theorem. A tactic that wraps these references can lose them from the compiled term. Put the argument itself in `## Proof` of the record.
* For a complete proof, finish the Lean body without `sorry`. To count as formal, the declaration must also depend only on allowed axioms throughout. If several declarations prove the same statement, choose the one whose proof supplies the formal guarantee you need.

State an open premise as a theorem. The canon rejects axiom declarations, definitions with `sorry` and theorem statements outside `Prop`. Follow [Lean](lean.md) for the restrictions on code in modules, compilation through the broker and checks on the resulting proof. Follow [the candidate guide](change-format.md) for replacing a proof or adding a different route.
