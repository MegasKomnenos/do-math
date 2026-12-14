# Read the package as a visitor

Start with `package/README.md` and read it from the perspective of someone who has just unpacked the files. Can you identify the result, understand what the checks establish and find what you need to inspect and build the library? Report specific obstacles and discrepancies. Leave all package files unchanged.

## Scope of the reading

Use only `package/` as evidence. Stay out of the run’s work folder and external Lean libraries. Do not browse the web, run Lean or build the project. Check the instructions as far as reading permits. On a retry, assess the whole package independently.

Resolve the paths below from `package/` and use that same base for file names in your findings. Write your report in the session’s own `output/` folder. Here is the expected package layout.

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

This copy omits the research archive described in `knowledge/MANIFEST.md`. You should find the manifest itself. The program writes `MANIFEST.sha256` only after your reading. You cannot check the archive’s contents or checksum here.

## Check the README against the files

Read `knowledge/MANIFEST.md`, `history/timeline.md`, `lean/formalization.yaml` and the paper in `paper/paper.tex`. Use the library, records and other files to check these accounts and the README. You need not review the mathematics or inspect every record.

- **Files and links.** Open every package file and folder the README names and follow every local link in it, apart from the two omissions above and anything inside the missing archive. Flag missing local targets and links that depend on the original machine. Distinguish required package files from bibliographic identifiers, public references and external dependencies. Do not visit external sites.
- **The result.** Find the original proposition (the root) and the main theorem in the library. They may be the same declaration. Compare their Lean statements with those printed in the README. Compare the result with the paper. If the names differ, check that readers can see how the original proposition follows from the main theorem, even if the statements coincide. A path on the dependency map can reflect a mention in a statement. Look for the actual argument in the paper and the relevant proofs.
- **Figures.** Verify the README’s counts, versions and dates wherever the package supplies the evidence. Count the library’s own `.lean` files under its namespace folder, plus the top-level `.lean` file of the same name if present. Exclude `Check.lean`, `Challenge.lean` and `Solution.lean`. Count the records and timeline entries, and read `lean/lean-toolchain` and `lean/lake-manifest.json` for the versions. Publication counts exclude the undated approaches and question accounts. The timeline total includes them.
- **Building from the unpacked folder.** Check that the instructions say what to install, where to run each command and what output to expect. Check that the commands refer to the supplied files. Look for assumptions about the original machine, such as a library installed at a particular path.
- **Review.** Distinguish program checks, AI judgments and any reported human review. A review of an earlier proof does not cover later edits. Check whether readers can tell which version each review concerns. If the package gives no account of a human review, you cannot tell what a person checked. Compare the README with `lean/formalization.yaml` and `paper/correspondence.json` for the scope of review, skipped checks and remaining differences.
- **Comparison with the original problem.** Compare the list of theorems in `lean/comparator.json` with the statements in `lean/Challenge.lean`. The comparison may cover only the root even when `lean/Check.lean` prints both statements. A list of theorems to compare cannot show that the external comparator ran.
- **Proof outline and history.** Does the outline of the proof agree with the paper's introduction, and does it name only declarations that the library has? Does the account of how the result was obtained agree with `history/timeline.md`?

## Compare the accounts

Check whether the files support the account of prior work. A source may pose a question or supply an argument. Where `paper/correspondence.json` identifies a citation or a proposed specialization of a theorem, look at what the paper actually says. Check `cited` and `instance_of` on numbered statements and the separate `instances` list. A proposal can remain on that list even if the paper never uses it. These files alone cannot verify an external publication or establish priority.

Check that `knowledge/MANIFEST.md` and `lean/formalization.yaml` are clear and consistent with the other files. Compare the paper and timeline with the other documents wherever they describe the same result, title, name or figure. The timeline covers the wider research, so an earlier route or historical name missing from the final library is not by itself a discrepancy.

Watch for details that would tie the package to the machine that produced it. Examples include drive or home-directory paths, local account names and references to tools available only on that machine. Discussion of the packaging process belongs only where it explains the checks or the preparation of the library and archive.

## What you write

Write one entry per problem in `output/findings.json`. Include problems in any file you consult. You need not scan every supporting file separately.

```json
[{"file": "README.md", "quote": "...", "problem": "..."}]
```

For each problem, give the path of the affected file in `file`, including for a supporting file. In `problem`, explain what you found, the evidence and what a reader could not do or establish.

* For a problematic passage, copy enough of it into `quote` to identify it uniquely. For a missing explanation, quote nearby text or the first sentence if the omission is at the start.
* For a broken link, name the file containing it and quote the reference. Include any check that the missing target prevented in the same finding.
* If you otherwise cannot read a required document or a supporting file needed for a check, name that file, leave `quote` empty and explain why you could not read it and which checks this prevented.

The writer can revise only “Outline of the proof” and “How the result was obtained” in `README.md`. For a problem in either section, quote text from that passage alone. The program sends the writer a finding only when `file` is `README.md` and the nonempty quotation matches text within one of those passages. It records other findings for the user.

Omit a concern if the files bear out the claim. Write `[]` only if you completed the reading and found no problems.
