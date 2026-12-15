# Write the proof outline and the history for the README

Write the two sections of the README that explain the proof and how the researchers reached the result. The outline helps readers decide whether to open the paper or where to look for a lemma in the Lean library. The history describes the investigation. Keep those accounts distinct, since the proof in the package can differ from the one the researchers found.

The program supplies the result, its origins, an account of the checks, build instructions and a guide to the files.

Read all the supplied materials in full before writing. Return the outline in `output/outline.md` and the history in `output/obtained.md`. Write both as plain Markdown paragraphs. The program adds the headings.

## Work from the supplied evidence

* For the proof, start with the paper’s introduction in `introduction.tex`. Read `account.md` for the proof the selector chose. Use `declarations.md` to check the public names and Lean statements that survived in the frozen library.
* For the history, read `timeline.md`. The publications appear in order, followed by undated accounts of the approaches researchers tried and what they learned about each question.
* For counts, dates and other figures, read `facts.json` to see which values you can use.

If you also received `findings.json` and `previous/`, follow “Correcting the two passages” below. A previous draft or a reader’s finding can tell you what to check. Use the supplied evidence to decide what you can say.

## The outline of the proof

The README already states the result. Begin `outline.md` with the proof.

Follow the argument in `introduction.tex`. Identify the main difficulty and the idea that overcomes it. Show how the key results combine to prove the main theorem. If a different theorem states the original proposition, explain how it follows from the main theorem. If the two declarations state the same claim, say so.

Check the names in `account.md` against `declarations.md`. The account may end with a list of names that disappeared. Even if there’s no warning, check every name and statement you plan to use against the frozen list. A theorem can keep its name through several changes of proof. The list alone can’t tell you how the proof works.

Where a declaration name would help readers find a step in the library, put it in backticks. Use the name only if the frozen statement matches that step and the introduction supports your account of it. Omit details you can’t reconcile. Use LaTeX between dollar signs for the few formulas you need.

Leave the history of the discovery and alternative approaches for `obtained.md`.

## How the result was obtained

In `obtained.md`, use `timeline.md` to explain how the investigation developed. Tell readers where the research began, what changed its direction and how the researchers reached a proof, as far as the timeline shows. A method they set aside or an objection a reviewer raised may help explain a later discovery. Make that connection only if the timeline does.

Attribute judgments to the reviewers who made them. Leave out your own assessment. If the timeline skips a step in the discovery, say what you can establish and what you couldn’t reconstruct.

The selector may have supplied a new derivation of the original proposition. Two proofs can have the same name and establish the same conclusion by different arguments. Check the timeline before attributing a particular argument to the researchers or saying that a reviewer checked it.

Point readers to the timeline and its archive references for earlier work. If the research used a name absent from the final library, help readers find the historical reference. The archive captures a single revision, and the undated accounts alone can’t tell you when someone made a discovery.

Leave the mathematics to the outline and paper. The README already explains how do-math coordinated the research and which checks took place during packaging.

## Use the supplied figures

For each count, size, date, duration or version, write a placeholder such as `{{facts.publications}}`. In the general form `{{facts.<key>}}`, replace `<key>` with the exact key from `facts.json`. Leave the braces in place. The program fills in the value after you submit and rejects unknown keys.

Check that the sentence will read correctly with that value. If the file has no key for a figure, omit the figure. Write mathematical constants and exact identifiers normally, including digits in Lean names.

Use `publications` to count published events. The figure in `timeline_entries` also includes the archived approaches and question accounts. Library figures describe the package after editing. The `sessions` and `models` fields cover the recorded work of preparing the package, including the draft and paper. They exclude the original research, the README assignments and the independent reading of the package.

## Check both files

Link only to files and folders in the package. Use paths relative to the package root, such as `paper/paper.pdf`, `history/timeline.md`, `dependency-map/dependency_map.html`, `lean/` and `records/`. Leave out local machine paths and account names.

Check every placeholder against `facts.json`. Make sure any digits outside placeholders belong to the mathematics or an exact identifier. Read both passages as a visitor who has only the README.

## Correcting the two passages

If you received `findings.json`, an independent reader flagged passages in the assembled README. Open the original Markdown in `previous/`. Match each `quote` to the corresponding passage. The reader saw actual figures where the original files use placeholders. Use `facts.json` to match those figures and keep the placeholders in the files you return.

```json
[{"file": "README.md", "quote": "...", "problem": "..."}]
```

Address each finding in the passage it concerns. Correct errors using the supplied evidence. If the reader misunderstood an accurate passage, clarify the wording. If a finding calls for information you can’t verify, say only what the files support. Leave unrelated text alone.

Return both files in full, even if you changed only one. The independent reader won’t see the revised passages.

On a retry, `previous-output/` may contain a failed correction. Use `previous/` for the original passages with placeholders.
