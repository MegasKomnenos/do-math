# Write the proof outline and the history for the README

Write two passages for visitors deciding whether to read the paper or explore the research archive. The outline explains the proof in the package. The history describes how the researchers reached the result, even if the proof changed later. The program supplies the statement, its origins, an account of the checks, build instructions and a guide to the files.

Read all the supplied materials before writing. Return the outline in `output/outline.md` and the history in `output/obtained.md`. Use plain paragraphs without headings.

## Work from the supplied evidence

* For the proof, start with the paper’s introduction in `introduction.tex`. Use `account.md` for the proof the selector chose and `declarations.md` for the public names and Lean statements in the frozen library.
* For the research, use `timeline.md`. It covers published events followed by undated snapshots of approaches and question accounts.
* For counts, dates and other figures, use `facts.json`. Read the whole file to see which values are available.

If you also have `findings.json` and `previous/`, follow “Correcting the two passages” below. A previous draft or a visitor’s finding can point you to a claim to check. Verify it against the supplied evidence.

## The outline of the proof

The README already states the result. Begin `outline.md` with the proof. Give mathematicians enough of the argument to decide whether to open the paper. Help Lean readers find the relevant declarations.

Follow the argument in `introduction.tex`. Explain the main difficulty, the idea that overcomes it and how the main results fit together. When a separate theorem leads the paper, explain how the original proposition follows from it. If the two declarations state the same claim, make that clear.

Look up the names from `account.md` in `declarations.md`. The account may end with a list of names that disappeared. Check each name and statement against the frozen list even if there’s no warning. Where a name would help visitors navigate, put it in backticks. Use a name only when the frozen statement matches the step you describe and the introduction supports that step. A name can survive a change of proof, so the list alone cannot tell you how the argument works. Omit details you cannot reconcile. Use LaTeX between dollar signs for the few formulas you need.

Reserve the history of the discovery and alternative routes for `obtained.md`.

## How the result was obtained

In `obtained.md`, use `timeline.md` to tell visitors how the research reached the result. Focus on the developments that shaped the investigation. Include a discarded approach or a review when the timeline shows how it influenced later work. Attribute judgments to the reviewers who made them. If the timeline omits a step in the discovery, say what the record establishes and what you couldn’t reconstruct.

The proof in the package can differ from the one in the archived research. The selector may have supplied a new derivation of the original proposition. Use the timeline to verify any claim that the researchers used a particular argument or that a reviewer checked it. Two proofs can have the same name and establish the same conclusion by different arguments.

Point readers to the timeline and its archive references for earlier work. The archive captures one revision, so a name may have changed or disappeared. The snapshots alone cannot date a discovery. Leave the mathematics to the outline and paper. The README already explains how do-math coordinated the research and which checks took place during packaging.

## Use the supplied figures

For a count, size, date, duration or version, write a placeholder using the exact key in `facts.json`, for example `{{facts.publications}}`. The general form is `{{facts.<key>}}`. The program substitutes the value after submission and rejects unknown keys. Check that the sentence will read correctly with that value. Omit a figure if there is no key for it. Write mathematical constants and exact identifiers normally, including digits in Lean names.

Use `publications` for published events only. `timeline_entries` also counts the archived approaches and question accounts. The library figures describe the package after editing. The `sessions` and `models` fields cover the recorded work of preparing the package, including the draft and paper. They exclude the original research, the README assignments and the visitor’s reading.

## Check both files

Link only within the package. Paths start at its root, for example `paper/paper.pdf`, `history/timeline.md`, `dependency-map/dependency_map.html`, `lean/` and `records/`. Leave out machine paths and account names. Check every placeholder against `facts.json` and make sure any digits outside placeholders belong to the mathematics or an exact identifier. Read both passages as a visitor who has only the README.

## Correcting the two passages

If you received `findings.json`, a visitor read the assembled README and flagged passages for correction. You have the original Markdown in `previous/`. Match each `quote` to the corresponding passage there. The visitor saw actual figures where the original files use placeholders. Use `facts.json` to match them. Keep placeholders in the files you return.

```json
[{"file": "README.md", "quote": "...", "problem": "..."}]
```

Address each finding in the passage it concerns. Correct errors from the supplied evidence. Where a reader misunderstood an accurate passage, clarify the wording. If a finding asks for information the files don’t establish, limit the passage to what they support. Leave unrelated text alone. Return both files in full even if only one changed. The visitor will not check the replacements.

On a retry, `previous-output/` can contain a failed correction. Use `previous/` for the original passages with placeholders.
