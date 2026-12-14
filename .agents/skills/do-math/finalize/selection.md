# Choose the proof and main theorem

Decide which proof of `{{root}}` the package should present. The proof that first settled the problem is one candidate. A stronger theorem elsewhere in the library may explain the result better, even if nobody has yet used it to prove the root.

The user asked for “a deep, good look at what proof to build, among options, then picking the one that is best”. Your decision determines which mathematics survives the reduction of the library, what the paper proves and how the README describes the result. A separate reader checks the factual basis of your first decision. After selection, the editors can simplify the proof but cannot choose a different result.

## What "best" means

The user said what best means when judging one such case, and the sentence is the standard for yours:

> the staircase is a better one. but the direct proof is also quite okay. insight is good. elegance and conciseness is also good. following mathematical research standards is required

In that case the root said that each row of a certain triangle of numbers is unimodal. The research held a direct proof of that, and a proof through a stronger statement, called the staircase, which also says where each row has its peak and from which unimodality follows as a corollary.

The sentence is read as follows, and the reading was confirmed with the user. The standards of mathematical research are a threshold, for the choice and for everything built from it. An option has to be presentable as mathematics at the level of a research paper, with a precisely stated theorem, a proof that can be told and checked as an argument, and known results attributed to their sources.

Above that threshold insight ranks first. The staircase was preferred although it was larger, because it shows more of why the result holds and says more about the objects. Elegance and conciseness come after insight. More than one option can be acceptable. The direct proof was "also quite okay", so a runner-up need not be faulted in order to justify the choice.

Your research is a different one, and its options may differ from each other in other ways than these two did. Use the case for the order of the criteria it shows, not as a pattern that the options have to fit.

## What you are given

- `root.md`: the root in words, as it was posed. Read it in full.
- `digest.md`: the program's overview of the candidates, described below. Read it in full.
- `index.json`: the index that the research's program extracted from the compiled library. Under `entries` it holds, for each element by its name, `kind`, `module` and `file`, `statement` (the Lean statement as text), `statement_uses` and `uses` (the elements its statement mentions and its proof names), `lean_proof` (`complete` or `sorry`) and `axioms` (what Lean reported for it).
- `canon/lean/`: the library. `canon/records/`: the record of each element. `canon/questions/`: what the research came to understand about each of its questions, `q0.md` being the problem as a whole. `canon/approaches/`: what was tried on the research's statements, including statements that were settled later. `canon/bibliography.bib`: the sources.
- Only when this is the second decision: `reading.json` and `previous/`. The last section says what they are.

## Establish which routes are available

Start with `digest.md`. Its first list names the declarations whose own proofs formally settle the root. For each, it counts the declaration and its dependencies and describes the results marked `unit` in their records. The weight `unit` marks an element worth naming in an account of the argument. It can be a definition and says nothing by itself about acceptance or formal proof. The digest identifies the settled formal theorems among them. The second list gives statements and descriptions for settled formal theorems of weight `unit` outside those routes.

Choose main theorems from the declarations that formally settle the root and the settled formal theorems identified in these lists. Use the digest for that status. A settled proof has been accepted with its premises settled. A formal proof is complete in Lean within the allowed axioms. The index alone does not tell you what review accepted. A different proof of the same statement can settle the statement without qualifying this proof.

Each option pairs a main theorem with a way to prove the root.

* For a `present` route, inspect `{{root}}` itself in the index. It needs a complete proof using only {{allowed_axioms}}. The main theorem can be the root itself if eligible, or an eligible theorem on which its existing proof depends.
* For a `derivation`, supply a replacement proof of the root that uses the chosen theorem. This includes applying a second proof of the same result under another name. If the root's own declaration has no complete proof, you need a derivation for every option.

Consider the routes a mathematician presenting this result would take seriously. Examine every theorem in the second list. Can you derive the root from it with what the library already proves? If so and it says more about the objects, include the option and supply the derivation. A plausible implication without a working proof does not qualify.

## The derivation of an option

For every option whose proof of the root is not the one `{{root}}` carries now, you return the root's module with the root proved on that route, as `output/derivations/<option id>.lean`. The file is the complete text of the root's module, whose path is the `file` of the root's entry in `index.json`. It keeps the statement of `{{root}}` exactly as it is, character for character, with the lines above it that Lean reads the statement by, and it keeps every other declaration of the module. It replaces the proof of the root, and it adds the `public import` lines that the new proof needs. The new proof names the option's main theorem.

A derivation can be one line that applies an existing second proof of the root, or it can be the argument that leads from the stronger theorem to the root. A module that itself imports the root's module cannot be imported, since that is a cycle, and an option that would need it is not available.

Check each derivation in a separate copy of `canon/lean/` outside `output/`. Replace the root module in that copy and build it through the broker. A temporary final line `#print axioms {{root}}` lets you inspect the axioms. Remove that line and build the file exactly as you will return it.

The program checks the library build, the root's original statement and its definitions, the completeness and allowed axioms of the root proof, and its dependence on the main theorem. Before submitting, leave failed routes out of `options` and explain consequential exclusions in your reasons. The program rejects an ineligible choice. If it rejects another derivation after submission, the reader still sees that option in the comparison but receives no derivation for it.

## Reading the routes

Judge the options by reading them. For each, read the Lean statement of its main theorem and the definitions it uses, the record of the main theorem and of the main results its proof rests on, and the account of the whole problem in `canon/questions/q0.md` if present. Find out what the main theorem says about the objects that the root does not, how the proof goes, which idea carries it, and where its difficulty lies.

Numbers such as how many elements a proof rests on or how many lines it has describe how the library is arranged. Record them under `size`, where they belong, and do not let them stand in for a reading. By the user's standard, a larger proof that shows more is the better one.

You may give the reading of single routes to sub-agents of your own, one route each. Ask each for what you need to compare, namely what the route proves, how its proof goes and where the idea lies, what it rests on, and what speaks for and against presenting it. Give each the paths, the user's sentence, and the question. The decision is yours. Read enough of each route yourself to stand behind every statement of fact in your output, because a second session checks each of them against the canon.

## What you write

`output/decision.json`, in this form:

```json
{"options": [{"id": "a", "main": "Lib.thm", "route": "present", "proves": "...", "rests_on": "...",
              "size": "...", "for": "...", "against": "..."}],
 "choice": "a", "runner_up": null, "reasons": "...", "sentence": "...", "account": "...",
 "registry": {"arxiv": ["math.CO"], "msc2020": ["05A15"], "origin": "original",
              "sources": [{"key": "celano2025", "relationship": "background", "note": "..."}],
              "related_formalizations": [{"id": "...", "relationship": "independent", "note": "..."}],
              "divergences": "...", "settles": "...", "novelty": "...", "stated_in": "..."}}
```

For each option:

- `id`: a lowercase letter, or a short lowercase word of letters, digits and hyphens, beginning with a letter. It names the derivation file.
- `main`: the full name of the main theorem. The `main` of the chosen option becomes the main theorem of the package.
- `route`: `"present"` when the proof of the root is the one `{{root}}` carries now, and `"derivation"` when you return a derivation for it.
- `proves`: what the option proves, in words. Give the main theorem with its hypotheses and conclusion, and what it says beyond the root.
- `rests_on`: what the proof rests on. Give the results it is built from, by name, and any result taken from the literature or established by computation.
- `size` gives counts of elements, modules and declaration lines for the route. Start at the declaration of `{{root}}`, even when the main theorem is different. Follow both `uses` and `statement_uses` in `index.json`. Count each reached entry once and count distinct modules. For each entry add `span[2] - span[0] + 1` lines. Use the digest's totals when they cover this route. For a replacement, count the new root declaration instead of the old one and give its length separately too. Identify its dependencies from the new file and follow their index entries. Label estimates and give their basis.
- `for` and `against`: what speaks for presenting the result this way and what speaks against it, by the user's standard. State facts as facts and judgments as judgments.

Then, for the decision:

- `choice` and `runner_up`: two option ids. With a single option, `runner_up` is `null`. The choice has to be an option that passes the program's check. Apply the eligibility rules for the route you chose.
- `reasons`: why the choice stands above the runner-up and the others, argued from the user's sentence. The program copies this into the file of decisions that the user reads afterwards.
- `sentence`: one sentence that states the result in words, for a reader who knows the field and has not seen the package. It is printed where the package is described in a line, first of all in the list of packages in the repository's README. So it names no Lean declaration and follows the rule of one proof presented by itself.
- `account`: an account of the chosen proof as a whole. Say what is proved, how the proof goes from its main results to the main theorem and from there to the root, and where its difficulty lies. Refer to elements by their Lean names between backticks. The account takes the place of the research's own account of the problem, and the sessions that plan the paper and write the README read it as their description of the whole. It therefore speaks of the chosen proof only, so that no text of the package draws on a route the package does not contain.

For the registry, explain the publication history of the result you present. If the main theorem is stronger than the root, distinguish the two in `settles` and `novelty`. Where their histories differ, say which claim underlies your classification and flag the distinction for the user in `reasons`. Prior publication of a corollary alone does not establish prior publication of the stronger result.

- `arxiv`: one or two arXiv categories, the primary one first.
- `msc2020`: one to eight MSC2020 codes of five characters, such as `05A15`, the primary one first. The program checks the form of the codes and not that they exist, so give only codes you are sure of.
- `origin`: `"source-based"` when `root.md`, the records, the questions or the bibliography show that the result was known and published. A new proof of a known published result is source-based. Otherwise the value is `"original"`. That covers a theorem first proved here, as when it was an open conjecture, and also the case where those files do not settle whether it was known, which `novelty` then says.
- `sources`: each entry of `canon/bibliography.bib` that bears on the result itself, with its `key` and its relationship to the result in the registry's words. These are `formalizes` (the library formalizes the proof that source gives), `adapts` (it follows the source and changes or extends its result), `independently-proves` (the source proves the same result and this proof does not come from it), `background` (the source states the problem or gives context) and `other`.
  - With `"original"`, every relationship is `background` or `other`.
  - With `"source-based"` the registry asks that at least one relationship be `formalizes`, `adapts` or `independently-proves`. Such a relationship belongs to a source that published the result, and a new proof of a published result has `independently-proves` for that source. If the bibliography lacks such a source, keep the classification supported by the evidence. Flag the missing attribution in `reasons` for the user to address before submission. Never assign the relationship to an unrelated entry.
  - Technical sources of single lemmas are not listed. If the bibliography has no entry that bears on the result, the list is empty.
  - Each entry has a `note`. It says what that source has of the result and where in it, such as the number of the conjecture or theorem there, and whether the source proves it, states it without proof, or has something weaker or more special. The note is printed beside the source in the registry's file and in the README.
- `related_formalizations`: each earlier formal proof of the result, or of a part of it, in any proof assistant, that `root.md`, a record, a file under `canon/questions/` or the bibliography names. `id` is its address or identifier as it is written there. `relationship` is the registry's word for how this library stands to it, one of `builds-on` (the library uses it), `adapts` (the library changes or extends it), `independent` (it proves the same and the library does not come from it), `supersedes` and `other`. `note` says in a sentence what it proves and how the two relate. The libraries that the proof imports are dependencies and are not listed. When the files name none, the list is empty, and the report of the run tells the user that none was looked for.
- `divergences`: where the Lean statement of `{{root}}` departs from the proposition as `root.md` poses it in words, and nothing else. The registry shows this text to a reader who wants to know whether the formal statement says what the proposition says. Compare the two yourself, with the definitions the statement uses, which `{{work}}/first/lean/` has as they were posed, and with the record of the root. Name each departure and say what the Lean form has and what the words have. Examples of departures are these.
  - An index that starts at another value.
  - A domain that is wider or narrower.
  - A boundary case or an empty case that one of the two includes and the other does not.
  - A function that Lean makes total where the mathematics leaves it undefined, such as subtraction of natural numbers that stops at zero, or division by zero.
  - Anything the Lean statement assumes and the words do not.

  Do not say why the theorem holds or how it is proved, since neither is a departure. When there is none, write one plain sentence that says so.
- `settles`: what the result is in the mathematics it belongs to, for a mathematician who has not seen the package. Give the statement in a sentence or two, whose conjecture, problem or question it settles, and where that was posed, with the number it carries there. For a theorem that was known, say whose theorem it is and where it stands. The README prints this text below the result.
- `novelty`: what the research recorded about whether the result was known before, which is what the value of `origin` rests on. Say what `root.md`, the records' parts on literature, the bibliography and the questions say about earlier proofs and partial results, which searches of the literature they report, and what the research did not look into. Where they do not establish that the result is new, say that it is not known whether it is new. The README prints this text after `settles`, and for an original result the registry's file carries it as well.
- `stated_in`: for each statement of `settles` and `novelty`, of the notes and of `related_formalizations`, the place where it stands. A place is `root.md`, the record of a declaration by its name, a file under `canon/questions/`, or a key of the bibliography. This field is not printed. The session that reads your decision opens each place and looks for the statement there.

`settles`, `novelty` and the notes are written for the registry's reviewer. That reviewer has to see from the package what the result is, where it comes from and what about it is new, and marks a package down for a statement about the literature that rests on nothing. So these texts follow one rule. A statement is written only when you can name the place in `root.md`, the records, the questions or the bibliography where it stands, and `stated_in` names that place. For a gap in the evidence, say which files you checked and what they leave unresolved.

Do not argue that the result is interesting or important, do not name who would want to read it, and do not call it new on your own judgment. Such statements go beyond what the research recorded. The user adds them where they hold, and the report of the run says that this is left to the user. Where those files leave something open, such as who first posed or proved the statement, write that the files do not say.

Before you end, check your output against what the program checks.

- Every derivation you return builds as you return it.
- The choice is eligible. Give a different runner-up if there is one, and `null` for a single option.
- No text is empty, and every source has its note.
- The categories and codes have the form of their taxonomies.

## When this is the second decision

After a first decision, a session that did not write it reads every statement of fact in it against the canon. A correction can change a ground of the comparison, or it can concern `sentence`, `account` or a text under `registry`, which later steps take as you wrote them. If one of the corrections does either, the decision is made once more, and that is this session. Your folder then holds `reading.json`, the reader's verdict on each claim, and `previous/`, the first decision and its accepted derivations.

Take each entry of `reading.json` whose `holds` is false and verify the correction against the canon yourself. Then compare the options again with the corrected facts and write the whole output anew, as described above. The choice may stay or change. What matters is that the reasons hold with the facts as they now stand. A derivation of `previous/derivations/` that is still right can be returned unchanged. No further reading follows this decision.
