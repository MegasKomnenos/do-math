# Finding and using earlier mathematics

A paper can supply a theorem you need, suggest a method or explain where the problem came from. Each use calls for different evidence. Keep track of what you actually read so a colleague can check your use of the source and tell which questions are still open.

## Decide what the search is for

When you take up a problem, need a tool, get stuck or think you have a new result, consider what the literature could tell you. How far to look depends on the question. Follow the requirements of your assignment as well. For example, a peer checks the producer's main tools and results against earlier work. Before developing new mathematics to fill a gap that existing methods have failed to close, search both the canon and the available literature.

* To learn about an unfamiliar object, find out what other researchers call it, which properties they study and which tools they use. A different name may lead to a theory you would otherwise miss.
* To try a method, read its most promising applications closely. Find the step that makes it work and check what that step assumes. Even when an assumption fails here, the difference may tell you what you need to develop.
* To judge whether a result is known, use several suitable databases, try alternative names and formulations, and follow references in both directions, including later work that cites a useful paper. Include zbMATH when available. Its classifications and reviews can help you recognize the same mathematics in another vocabulary. Bound any claim about novelty by the sources, queries and material you actually examined.

## Start with what the instance has

Use the [canon search and listings](canon.md) for the mathematics. Also look for authors and titles in `canon/bibliography.bib` under the instance folder. Search `canon/records/` for the bibliography key. Read the relevant records, including `## Literature` and the proof, to see what earlier sessions confirmed and which version they used. A theorem read in a preprint may have a different number or different hypotheses in the journal article.

Build on a previous check within its stated scope. If you need a part nobody checked, open it yourself. A reviewer checks the source to the depth needed for an independent judgment. If the [imported library](lean.md) already proves what you need, use its Lean declaration directly. You need no new canon element or bibliography entry just to use that declaration.

## Find and open a source

When scholarly-mcp is attached, start there. Its `search` tool queries one external source at a time. The separate `commands.search` in your pack searches the instance.

1. Use `list_sources` to see what this session can reach. Read `describe_source` for the database's query syntax, identifiers and available material. The default public service includes zbMATH, OpenAlex, Semantic Scholar, Crossref and arXiv. It excludes sources requiring an institutional login or a browser, including MathSciNet.
2. Use `search` with the source's own syntax. Check how many results you received and whether more pages remain. Use `fetch` with the identifier of a particular work. Check which parts came back. A bibliographic record, a reviewer's summary and the paper itself offer different evidence.
3. For retained material, pass its artifact reference to `extract` to read the relevant records, fields or pages. Try a reference that an earlier session left before fetching another copy. If a formula is unclear in extracted text, check the page itself where possible.

If the service is absent or cannot supply a paper, use available web search, preprint servers or an author's public copy. Respect access and quotation limits. Identify the version you could open and give your mathematical account in your own words.

An empty result tells you what that source returned for that query. A restriction, `source_not_enabled` or an error leaves the search incomplete. For `rate_limited`, retry after the indicated interval or later. Record what you could not reach and what you used instead. An abstract or a secondary account can point you toward a result. Before relying on it as a premise, confirm the exact statement and hypotheses in the source itself.

## Check the step you need

Read the definitions that fix the meaning of the source's theorem. Identify the domain, quantifiers, conventions and every assumption, including those imposed earlier in the paper. Compare them with the Lean definitions and statement. Show how to supply each hypothesis and how the conclusion gives the result you need. If an assumption remains open, keep it visible in the argument.

Suppose a paper indexes a sequence `a` from 1 and your library indexes `Small.a` from 0. After checking the definitions, you might establish that the paper's $a_{k+1}$ equals `Small.a k` for each natural number $k$. A bound proved for $a_n$ with $n \ge 2$ then covers `Small.a k` for $k \ge 1$. To claim it for every $k$, you still need the case $k=0$. Check the transcription separately from any calculation based on it. Correct arithmetic cannot detect that you copied the wrong initial value.

Distinguish a theorem the authors prove from a remark they leave unproved or a result they credit to someone else. Follow the attribution as far as your use requires. If a check could not be completed, say exactly what remains unverified. A reviewer who cannot reach a necessary source may have to leave the proof judgment undetermined.

## Keep the evidence with the work

Keep a log under `work/literature/` as you search. Choose a format that lets the next reader recover the following information.

* Give the question, each source and tool, the exact query and its outcome, including empty, partial, restricted and failed searches. Identify gaps in coverage that a reader might otherwise overlook.
* For each work you read, give the identifier, version, location and any retained artifact reference. Name the pages, sections, theorems or equations you checked. Say whether you read the proof, reproduced a calculation or saw only a statement or abstract.
* Identify unavailable or unread material, including any passages an extraction failed to recover.

As a producer, point to the log from your report and leave the exact mathematics, its Lean form, the application and the limits of the evidence. Follow the handover instructions for a task with a notebook. If you submit part of your work separately, include the evidence that part needs in the submission itself. Its peer works from that copy.

## A result from the literature in the canon

As a peer, carry what later researchers will need into the change you propose to the canon. Later sessions work from the canon. A paper written from this research draws on the records and bibliography. A detail left only in a working log can disappear from both the proof and its attribution. Include the scope of any search behind a claim of novelty in the record itself.

**A borrowed result.** Give the theorem a Lean statement in the library's terms and a [record](records.md). Use `source: Key` in the header for the result the work actually states, allowing an exact translation of notation and conventions. This tells a paper writer to cite the work in place of proving that result. If your conclusion takes a further argument, keep the cited theorem and your deduction distinct. Name the theorem in the deduction's Lean proof and show the application in its written proof. A source for the general theorem alone cannot justify attributing your deduction to its authors.

In `## Literature` cite the key, locate the result, explain the correspondence and say what was checked. For example, a record for a hypothetical paper could say

```markdown
## Literature

[Example2003, Theorem 4.3] proves the bound for indices $n \ge 2$.
I read sections 2 and 4 of preprint v2, including the proof in section 4.
I did not check the journal version. In the preprint, indexing starts
at 1. By the definitions in section 2, $a_{k+1}$ is `Small.a k` for $k \ge 0$.
The retained copy is <artifact reference>.
```

In `## Proof` name the theorem you rely on and explain each step needed to translate it into the library's conventions. Give the location of its proof in the source when you can. If you checked only the statement, say so here too and identify any proof location you could not verify. If you worked through the source's proof, also explain that argument in your own words so a colleague can follow it. A source key or a literature note alone supplies no written proof.

**The history of a problem.** A work may pose the root or another question, prove a special case or give a weaker bound. Cite it in `## Literature` of the statement it concerns, including the root's record where appropriate. Say what the work contributes and how much you read. Use a bracketed citation such as `[Example2003]` or `[Example2003, p. 12]`. Leave the header's `source` field for a work supplying the result itself. The same paper can play different roles in different records.

**The bibliography.** Reuse an existing key for the same work. Check that the key denotes the intended work because adding an entry under an existing key leaves the earlier entry in place. For a new work add a BibTeX entry to the candidate's `bibliography.bib`, starting the entry with `@` at the beginning of a line. For bracketed citations to be recognized, start a new key with an ASCII letter or digit and continue with letters, digits or the characters `_.+:-`. Include authors, title, publication details, year and the available identifiers, such as a DOI in `doi`, a versioned arXiv identifier in `eprint` or an MR or Zbl number. Keep the entry suitable for printing. Even `note` can appear in the references. An edition's translator belongs there, while comments on which version you checked or how theorem numbers changed belong in the record.

## What a citation can establish

A large computation in a published proof is no reason by itself to withhold acceptance of either the theorem or a faithful Lean formalization of that computation. In both cases review checks the source, the hypotheses, the formulation and the application. For a formalization, also check that it implements the published argument. Record what you read or reproduced and what remains unchecked. The instance's usual criteria still govern simplification and the research's own use of computation.

A citation can support a written proof. A formal solution of the root or its negation still requires a complete Lean argument from the allowed axioms throughout the chosen proof. When two results serve equally well, consider which one the imported library already proves or which you can reasonably formalize.
