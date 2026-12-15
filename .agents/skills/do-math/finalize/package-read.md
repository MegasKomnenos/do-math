# Read the package as a visitor

Start with `package/README.md`. Imagine you’ve just unpacked the files and have nobody to ask for help. Can you tell what the result is, what the checks establish and how to inspect and build the library? If you can follow a passage only because you’ve read the instructions for preparing the package, identify the explanation a visitor would need. Report specific obstacles and discrepancies. Leave the files unchanged.

## Scope of the reading

Use `package/` as your only source of evidence. Stay out of the run’s work folder and external Lean libraries. Do not browse the web, run Lean or build the project. Follow the instructions as far as you can by reading alone. On a retry, assess the whole package independently.

Resolve the paths below from `package/` and give paths relative to that folder in your findings. Put your report in your session’s own `output/` folder. Here’s the layout to expect.

```text
README.md                 what the package is, the result, what was checked and what was not, how to build
LICENSE
lean/                     the Lean project: lean-toolchain, lakefile.toml, lake-manifest.json, the library,
                          Check.lean, Challenge.lean, Solution.lean, comparator.json, formalization.yaml
records/                  one record for each public declaration of the library, and bibliography.bib
dependency-map/           dependency_map.html, .svg, .json
paper/                    paper.pdf, paper.tex, references.bib, correspondence.json
history/timeline.md
knowledge/MANIFEST.md
```

Two files are missing from your copy by design. The program omits the research archive, so you can’t check its contents or checksum. You should still find the archive manifest, `knowledge/MANIFEST.md`. The program writes `MANIFEST.sha256` only after your reading.

## Check the README against the files

Read `knowledge/MANIFEST.md`, `history/timeline.md`, `lean/formalization.yaml` and the paper in `paper/paper.tex`. Compare these accounts and the README with the library, records and other files. You needn’t review the mathematics or inspect every record.

- **Files and links.** Open every package file and folder the README names and follow every local link, apart from the two omissions above and anything inside the missing archive. Flag missing local targets and links that depend on the original machine. Distinguish files the package should contain from bibliographic identifiers, public references and external dependencies. Don’t visit external sites.
- **The result.** Find the original proposition (the root) and the main theorem in the library. They may be the same declaration. Compare their Lean statements with the ones printed in the README. Compare the result with the paper. If the names differ, check that readers can see how the root follows from the main theorem, even if the statements coincide. A path on the dependency map can reflect a mention in a statement. Look for the argument in the paper and the relevant proofs.
- **Figures.** Check every count, version and date in the README that the files let you verify. For the module count, include the library’s own `.lean` files under its namespace folder and the top-level `.lean` file of the same name if present. Exclude `Check.lean`, `Challenge.lean` and `Solution.lean`. Count the records and timeline entries too. The publication count excludes undated approaches and question accounts, while the timeline total includes them. Check the versions in `lean/lean-toolchain` and `lean/lake-manifest.json`.
- **Build instructions.** Check that a reader can tell what to install, where to run each command and what output to expect. Make sure the commands refer to the supplied files. Look for assumptions about the original machine, such as a library installed at a particular path.
- **Review.** Distinguish program checks, AI judgments and any reported human review. Check that readers can tell which version each review concerns. A review of an earlier proof doesn’t cover later edits. If the package gives no account of human review, you can’t tell what a person checked. Compare the README with `lean/formalization.yaml` and `paper/correspondence.json` for the scope of review, skipped checks and remaining differences.
- **The original problem.** Compare the theorems listed in `lean/comparator.json` with the statements in `lean/Challenge.lean`. The comparison may cover only the root even when `lean/Check.lean` prints both statements. A list of theorems to compare can’t establish that anyone ran the external comparator.
- **Proof outline and history.** Compare the outline with the paper’s introduction and check that the library contains every declaration it names. Compare the history of the discovery with `history/timeline.md`.

## Compare the accounts

Check whether the files support the account of prior work. A source can pose a question or supply an argument. If `paper/correspondence.json` identifies a citation or a proposed specialization of a theorem, read the corresponding passage in the paper. Check `cited` and `instance_of` on numbered statements and the separate `instances` list. A proposal can remain on that list even if the paper never uses it. These files alone can’t verify an external publication or establish priority.

Check that a visitor can understand `knowledge/MANIFEST.md` and `lean/formalization.yaml` and that both agree with the other files. Compare the paper and timeline with the other documents wherever they describe the same result, title, name or figure. The timeline covers the wider investigation. It can mention an approach or a name that no longer appears in the finished library.

Look for details that tie the package to the machine that produced it, such as drive or home-directory paths, local account names or references to tools available only on that machine. Discussion of the packaging process belongs only where it explains the checks or the preparation of the library and archive.

## What you write

Write one entry per problem in `output/findings.json`. Include problems in any file you consult. You needn’t inspect every supporting file separately.

```json
[{"file": "README.md", "quote": "...", "problem": "..."}]
```

In `file`, give the path of the affected document or supporting file. In `problem`, explain what you found, where you found the evidence and what a reader couldn’t do or establish.

* For a problem with a passage, copy enough of it into `quote` to identify it uniquely. For a missing explanation, quote nearby text or the first sentence if the omission is at the start.
* For a broken link, name the file containing it and quote the reference. In the same finding, explain any checks the missing target prevented.
* If you can’t read a required document or supporting file for another reason, give its name, leave `quote` empty and explain why you couldn’t read it and which checks this prevented.

The writer can revise only “Outline of the proof” and “How the result was obtained” in `README.md`. For a problem in either section, quote text from that passage alone. The program forwards a finding to the writer only when `file` is `README.md` and the nonempty quotation matches text within one of those passages. It records other findings for the user. Give enough evidence for the user to locate and assess each issue.

If you suspected a problem but the files support the claim, omit the concern. Write `[]` only if you completed the reading and found no problems.
