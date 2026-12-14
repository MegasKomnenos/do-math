# Write the proof outline and the history for the README

Visitors opening the package need answers to two questions. How does the proof work? How did the research reach the result? Write a separate passage for each. The program supplies the result, provenance, checks, build instructions and guide to the files.

Return the bodies of both sections in `output/outline.md` and `output/obtained.md`, without headings. Read all the supplied materials before writing. Use plain paragraphs that help a visitor decide where to look next.

## Use the supplied figures

Use only the figures supplied in `facts.json`. Wherever a count, a size, a duration, a date or a version number would stand, you write a placeholder of this form:

```text
{{facts.<key>}}
```

Here `<key>` is replaced by a key of `facts.json`. The two opening braces, the word `facts`, the full stop, the key and the two closing braces are all literal text that you write. These placeholders are yours to write. They are not something in this instruction that was supposed to be filled in for you. The program replaces each placeholder by the value of its key after you have ended, and it refuses a placeholder whose key `facts.json` does not have.

If the figure you would like to give has no key in `facts.json`, write the sentence without the figure. Write mathematical constants and exact identifiers normally. In particular, keep digits in Lean names. The `sessions` and `models` fields cover package work before the README and visitor tasks, including draft and paper sessions. They do not measure the original research.

## What you are given

- `facts.json`: the figures that the program computed from the finished package, by key. Read it in full, so that you know which figures you can use.
- `introduction.tex`: the introduction of the paper, in LaTeX. It states the result, places it, and outlines the proof for a mathematical reader. The paper does not mention Lean.
- `account.md`: an account of the chosen proof as a whole. It says what is proved, how the proof goes from its main results to the main theorem and to the root, and where its difficulty lies. It names declarations of the library. A later step may have removed one of them, or given it another name that the program could not follow. Where that happened, the last paragraph of the file lists the names that the library no longer has.
- `declarations.md` lists the public declarations in the frozen library, with their Lean statements. Use it to check the names and content of results.
- `timeline.md` first follows the changes, reviews and other events published during research. It then collects accounts of approaches tried and questions investigated. These last two groups are snapshots. The timeline cannot establish that every event or claim received an independent review.
- Only when this is the correcting session: `findings.json` and `previous/`. The last section says what they are.

Read all the files in full. Use only these materials for the two passages. A previous draft or a visitor’s finding can point you to a claim to check. Verify it against the underlying files.

## The outline of the proof

`outline.md` tells a visitor how the proof goes. The visitor may be a mathematician who wants to know whether the paper is worth opening, or someone who works with Lean and wants to find their way into the library. The section that precedes yours in the README has already given the result, so the outline begins with the proof.

Say which results the proof is built from, how the main theorem follows from them and the root from the main theorem, which idea carries the argument, and where its difficulty lies. `introduction.tex` and `account.md` say this for two different readers. Take the mathematics from them, and write for a reader between the two. Where it helps the visitor find a result in the library or on the dependency map, name its declaration between backticks. Use only names in the account that you can confirm in `declarations.md`. The account predates simplification. Prefer the final introduction for the course of the proof and the frozen declarations for exact statements. Omit details you cannot reconcile. Write formulas in LaTeX between dollar signs, and keep them few.

The outline presents the chosen proof by itself, as the common text requires of every text that presents mathematics. It mentions no other route and says nothing about how the proof was found.

## How the result was obtained

Use `timeline.md` to tell visitors how the research reached the result. Follow the main turns it records, including approaches the researchers set aside and the reviews that shaped the work. Attribute judgments to the reviewers who made them. If the timeline leaves a gap in how the problem was settled, say what it does establish and leave the gap open.

The proof in the package can differ from the one in the archived research. The selector can supply a new derivation of the original proposition. Attribute a particular argument to the research or say that a reviewer checked it only when the timeline supports that connection. A shared theorem name or conclusion alone cannot establish it.

Point readers to the timeline and its archive references for earlier work. The archive captures one revision, so a name may have changed or disappeared. Leave the mathematics to the outline and paper. The program’s checks section explains how do-math coordinated AI researchers and reviewers and which checks took place during packaging.

## Check both files

Link only within the package. Paths start at its root, for example `paper/paper.pdf`, `history/timeline.md`, `dependency-map/dependency_map.html`, `lean/` and `records/`. Leave out machine paths and account names. Check every placeholder against `facts.json` and every other digit against the mathematics or an exact identifier. Read both passages as a visitor who has only the README.

## When this is the correcting session

A visitor checked the assembled documents against a copy of the package. Quoted figures reflect the values inserted by the program. Keep placeholders in your returned files. If your folder holds `findings.json` and `previous/`, you are correcting. `previous/` holds the original two Markdown passages. Each finding identifies the assembled README as `file` and gives a `quote` from that document and the `problem`. Match the quote to one of the two passages. If a correction attempt failed validation, `previous-output/` can also contain that attempt’s files.

```json
[{"file": "README.md", "quote": "...", "problem": "..."}]
```

Answer every finding in the text. Where the reader is right, correct the passage from your sources. Where the reader stumbled over a passage that is correct, a visitor may stumble there as well, so make the passage plainer. Change what the findings concern and leave the rest. Return both files complete, also when one of them did not change, and hold them to everything above.
