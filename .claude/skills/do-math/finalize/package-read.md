# Read the package as a visitor

Start with `package/README.md`. Can someone who has only the downloaded files identify the result, understand what the checks establish and follow the instructions for inspecting and building the library? Read the documents against one another and against the supplied files. Report specific obstacles and discrepancies. Do not change any package file.

Use only `package/` as evidence. If you receive a validation message about an earlier attempt, make your own assessment of the entire package.

## What you are given

`package/`, with this layout:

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

Two files of the published package are not in your copy, and their absence is not a finding. The archive of the research's records, which `knowledge/MANIFEST.md` describes, is left out for its size. `MANIFEST.sha256`, the list of checksums at the package's root, is written after your reading.

You have nothing else, and you look nowhere else. Do not look in the work folder of the run, in external Lean libraries or on the web. You run no Lean and no build.

## What to read, and against what

The documents are `README.md`, `knowledge/MANIFEST.md`, `history/timeline.md`, `lean/formalization.yaml` and the paper, in `paper/paper.tex`. The library, the records and the other files are what the documents are held against. You are not asked to review the mathematics, the proofs or every record.

Begin with the README, from its first line, and follow it as a visitor would.

- **What it says exists.** Open every file and folder the README names, and follow every local link, subject to the two omissions above. Flag missing local targets and links that depend on the original machine. Distinguish required package files from bibliographic identifiers, public references and external dependencies. Do not visit external sites.
- **What it says the result is.** Find in the library the declarations for the original proposition (the root) and the main theorem, which can be the same declaration, and compare their Lean statements with what the README prints. Compare the result with the paper. If the main theorem is stronger, check that readers can distinguish it from the original proposition and see how the latter follows.
- **Its figures.** Where the README gives a count, a version or a date that the package lets you check, check it. Count the library modules separately from the build and registry files. Count the records and timeline entries, and read `lean/lean-toolchain` and `lean/lake-manifest.json` for the versions.
- **Its build instructions.** Follow them as far as reading allows. Does each command refer to a file that is there? Does each step say what a person needs who has only the unpacked folder, such as what to install, in which folder to run the command, and what the output should be? Is anything assumed that only the machine of origin had, such as a library in a particular place?
- **What it says was checked and what was not.** Does the README make clear which checks a program made, which judgments AI sessions made, and what no person reviewed? Check `lean/formalization.yaml` and `paper/correspondence.json` for the scope of review, skipped checks and remaining differences. The registry challenge may cover only the root even when the library also proves a stronger theorem.
- **Its two prose sections.** Does the outline of the proof agree with the paper's introduction, and does it name only declarations that the library has? Does the account of how the result was obtained agree with `history/timeline.md`?

Read `knowledge/MANIFEST.md` and `lean/formalization.yaml` for the same clarity and consistency. You cannot check the archive's contents or checksum from this copy. Compare the paper and timeline with the other documents wherever they describe the same result, title, name or figure. The timeline covers the wider research, so an earlier route or historical name missing from the final library is not by itself a discrepancy.

As you read, report problems in any file you consult, using that file’s package-relative path. You need not scan every supporting file separately. Watch for details that would tie the package to the machine that produced it. Examples include drive or home-directory paths, local account names and references to tools available only on that machine. Discussion of the packaging process belongs only where it explains the checks or the preparation of the library and archive.

## What you write

`output/findings.json`, in this form:

```json
[{"file": "README.md", "quote": "...", "problem": "..."}]
```

`file` is the path of the document inside the package. `quote` is the passage, copied exactly, short enough to be found and long enough to be unique. Where the finding is that something is missing, quote the sentence after which it would stand. `problem` says what is wrong and what the package shows in its place, with the file where you saw it, so that the session or the person who acts on the finding does not have to search.

A quote wholly within “Outline of the proof” or “How the result was obtained” in `README.md` can go back to the writer. Keep the quote within the affected passage. The user receives other findings directly. Omit a concern if the files bear out the claim. Write `[]` only if you completed the reading and found no problems.

If you could not read one of the required documents, that is itself a finding. Name the file, leave `quote` empty, and say under `problem` that it was not read and why.
