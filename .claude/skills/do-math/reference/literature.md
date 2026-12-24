# Using the mathematical literature

Earlier work can supply a missing theorem, suggest a method or help you understand the objects you’re studying. How closely you need to read a source depends on how you plan to use it. An abstract may point you to a useful paper. To rely on a theorem, you need its exact statement, the assumptions in force and an argument that it applies here.

Before developing new mathematics to fill a gap, search both the [canon](canon.md) and the available literature to see whether someone has already done the work. Use what applies, credit the source and develop what’s still missing within the scope of your assignment.

## What to look for

**To understand an unfamiliar object**, look for the names other researchers use, the properties they study and the tools they bring to the problem. A change of vocabulary can lead you to a body of work you would otherwise miss. In an exploration, the connection itself may be worth pursuing.

**To adapt a method**, study how it works in the applications closest to your problem. Identify the step that makes the argument possible and check what it assumes. Even if that assumption fails here, the comparison may help you see what you need to develop.

**To use a theorem in a proof**, identify the step it justifies. If you’re formalizing a written argument, you may have to reconstruct the proof of the cited theorem in Lean.

**To judge whether a result is known**, try alternative names and formulations in several suitable databases. Follow the references in a promising paper and look for later work that cites it. Include zbMATH when available. Its classifications and reviews can help you recognize the same mathematics under a different name. Limit any claim of novelty to what your search supports.

## Finding and reading a source

### Start with what earlier sessions found

Use the [canon search and listings](canon.md) to find related mathematics. Check the definitions you find and use their terminology to refine later [search requests](canon.md#writing-a-request).

If you know the author or title of a work, look it up in `canon/bibliography.bib` under the instance folder. If it’s listed, search the files in `canon/records/` for its bibliography key to see how other researchers used it. The index supplied to readers by `commands.search` omits the literature sections of the records.

Read the relevant records, including `## Literature` and the proof. Find out which version earlier sessions used and what they verified. Even the hypotheses of a theorem can differ between a preprint and a journal article. If an earlier session checked only the statement and you need a step in the proof, open that passage yourself.

As a peer, check the producer’s main tools and results against earlier work. As a reviewer, open the cited source and judge its use independently. Even if you find a way to complete the proof, assess the argument as submitted.

If the [imported library](lean.md) already proves what you need, use its Lean declaration directly. You don’t need to add a canon element or bibliography entry just to use that declaration.

### Search beyond the instance

Start with the mathematical terms you’ve found in the canon. A declaration’s Lean name may never appear in print, and authors may use different names for the same objects. Try the terminology you find in related papers too.

Keep a log under `work/literature/` as you go. Record the mathematical question, the sources and tools you used, the exact queries and what each returned. Include empty results, partial searches, access restrictions and failures. Make clear what remains unchecked.

When you have access to scholarly-mcp, start there. Its `search` tool queries one external source at a time. Use `commands.search` for work within the instance.

1. **Choose a database.** Use `list_sources` to see what’s available. The default public service includes zbMATH, OpenAlex, Semantic Scholar, Crossref and arXiv. It excludes sources that require an institutional login or a browser, including MathSciNet. Use `describe_source` to find the database’s query syntax, identifiers and available material.
2. **Identify the work.** Run `search` using the database’s query syntax. Check how many results you received and whether there are more pages. If the service stored the results as an artifact, pass the artifact reference to `extract` to read the records. Match the title, authors and version before choosing an identifier.
3. **Open the relevant passage.** If an earlier session left an artifact reference for the work, try it with `extract` first. If there’s no reference or you need more of the work, use `fetch` with the identifier. Check which parts came back and read the relevant text or pages. If extraction obscures a formula, check the page itself where possible.

An empty result tells you only what that database returned for that query. If the service reports `partial`, check which records or pages you received. An access restriction, `source_not_enabled` or an error leaves the search incomplete. If the service reports `rate_limited`, wait at least as long as it specifies before trying again.

If you can’t use the service or it can’t supply a paper, try a web search, a preprint server or an author’s public copy where available. If the paper remains inaccessible, say what you relied on in its place and identify any limits on what you could check. Respect access and quotation limits.

### Record what you could verify

For each work you read, add its identifier, version, location and any retained artifact reference to the log. Name the pages, sections, theorems or equations you checked. Summarize what you found in your own words.

Say whether you read the proof, reproduced a calculation or saw only a statement or abstract. Identify unavailable or unread passages, including anything the extraction failed to recover.

## Checking whether a result applies

Before using a result as a premise, find the passage that states it and check what the authors claim. They may prove it, state it as an unproved remark or credit it to someone else.

A survey may give an exact statement and credit the original authors. Cite the passage you actually checked. If the survey omits a construction from the original proof that your argument needs, open that proof and check the construction. Attribution in a survey alone can’t establish who proved the result first.

### Compare the two statements

Read the definitions and check for assumptions the authors made earlier in the work. Compare the theorem’s domain, quantifiers and conventions with the Lean definitions and statement. Show why each hypothesis holds and how the conclusion gives the result you need.

Suppose a paper indexes a sequence $a$ starting at 1 and the library indexes `Small.a` starting at 0. You check the definitions and establish that $a_{k+1}$ equals `Small.a k` for every natural number $k$.

The paper proves $a_n\le n^2$ for $n\ge 2$. Substituting $n=k+1$ shows that `Small.a k` is at most $(k+1)^2$ for $k\ge 1$. The theorem says nothing about $k=0$. To claim the bound for every natural number, you still need to prove that `Small.a 0` is at most 1.

When you copy data or formulas, check the transcription separately from any calculation that uses it. Correct arithmetic can’t tell you that you copied the wrong initial value.

### Identify what remains open

If you can’t open a passage, say which step you couldn’t check. Look for a different source or an independent argument. Credit a source only with what you verified.

If a necessary premise remains open, you can still explain what follows from it. Use the theorem declaration for that premise or supply one if it’s missing. Name it in the [unfinished Lean proof](canon.md#representing-a-proof-in-lean) of the conclusion and show which step of the written argument depends on it.

As a reviewer, distinguish a check you couldn’t finish from a gap you found. If you can’t judge the argument because a necessary passage is inaccessible, use `undetermined` and explain what you couldn’t check. If you verified the theorem’s range and the argument leaves cases outside that range unjustified, identify the gap. Report any other checks you couldn’t finish separately.

### What a citation can establish

A citation can support a written proof. Formal settlement of the root or its negation still requires a complete Lean proof using only the allowed axioms throughout. When two theorems serve equally well, check whether the imported library already proves one of them and consider how much work each would take to formalize. A theorem that saves a difficult argument may be worth using even if the formalization takes substantial work.

A published proof may rely on a large computation. Check the source, formulation, hypotheses and application. If a Lean proof claims to reproduce the computation, compare what it calculates and which cases it covers with the published argument. Record what you read or reproduced and what remains unchecked.

The scale of the published computation alone gives a reviewer no reason to withhold acceptance of the theorem or a faithful Lean formalization of that computation. Apply the instance’s usual criteria when assessing possible simplifications or a computation the researchers devised themselves.

## Making the evidence available to others

Once you take on work as a producer, point to the relevant log entries from `output/report.md`. State the result, explain how you used it and describe the limits of your evidence. Include its Lean formulation and the details of the argument, or identify the files and passages that contain them.

When [taking over a task](taking-over.md), put the full argument in your own notebook entry. Keep the conclusion, qualifications and location in the report.

If you [submit part of the work separately](retained-work.md), include the relevant log entries, derivation and supporting files in that copy. The peer handling the submission must be able to check the result without consulting the rest of your task.

As the peer for a separate submission, use the evidence in the submitted copy. For a whole investigation, follow the report’s references to the sessions that checked the sources. In each session folder, look under `work/literature/`. If the runner has archived the files, [restore working copies](tools.md#restoring-archived-work) into your own folder.

As a peer, include the mathematics, attribution and limits of the evidence in the [records](records.md) you propose for the canon. Later researchers and paper writers may never see the working log. For any claim of novelty, explain the scope of the search in the record itself.

## Citing a work in the canon

The same paper can pose a problem, prove a theorem and supply a step in another argument. In `## Literature`, explain what the paper contributes to the declaration you’re documenting. Use the record’s `source` field only when the work establishes that very result.

The `source` key affects how a later paper presents the theorem. It tells the writers to cite the work in place of giving the proof. When the program gathers material for the paper, it follows references in the theorem’s statement but skips the dependencies of its proof. If you put `source` on a result that requires a further deduction, the writers may never see the argument they need to explain.

### When the paper establishes the result itself

Give the borrowed theorem its own record and a Lean statement in the library’s terms. Put `source: Key` in the header, using the bibliography key for the work. You can translate notation and conventions as long as the translation preserves the exact claim.

In `## Literature`, cite the key, locate the result, explain the correspondence and say what you checked. For the sequence example, the note might read as follows.

```markdown
## Literature

[Example2003, Theorem 4.3] proves $a_n \le n^2$ for $n \ge 2$.
I read sections 2 and 4 of preprint v2, including the proof in section 4.
I did not check the journal version. In the preprint, indexing starts
at 1. By the definitions in section 2, $a_{k+1}$ is `Small.a k` for $k \ge 0$.
The retained copy is <artifact reference>.
```

In `## Proof`, name the theorem you rely on and explain how it yields the claim under the library’s conventions. A source key or a literature note alone leaves out that reasoning. Locate the proof in the source when you can. If you checked only the statement, say so and identify any proof location you couldn’t verify.

If you worked through the published proof, explain it in your own words so a colleague can follow it. When you complete a proof in Lean, explain the argument Lean actually checks, even if it differs from the published one.

### When a deduction is still needed

If the cited theorem requires a further deduction to give your result, record the two separately. In the sequence example, the bound for $k\ge 1$ can carry the source key. The bound for all natural numbers needs its own record and proof. Omit `source` from that record.

Name the theorem you used for $k\ge 1$ in the Lean proof. In the record, explain how it applies and give the argument for $k=0$, crediting whoever supplied it.

### When the paper provides background

A work may pose the root or another question, prove a special case or give a weaker bound. Cite it in the `## Literature` section of the relevant record, including the root’s record where appropriate. Say what the work contributes and how much you read. Use a bracketed citation such as `[Example2003]` or `[Example2003, p. 12]`. Reserve the header’s `source` field for a work that supplies the result itself.

A later author looking up theorems used in the proof may never encounter the paper that posed the problem. Citing it here lets the author credit the originator and put the result in context.

### The bibliography

When you follow a citation, check that the key leads to the work and version the argument uses. Reuse the key for that version. A different work or version needs a separate key.

As a peer or organizer, put new entries in `output/bibliography.bib`. Start each entry at the beginning of a line with its type and key, as in `@article{Example2003,`.

For the program to recognize bracketed citations, begin each new key with an ASCII letter or digit. In the rest of the key, use only ASCII letters, digits and the characters `_.+:-`.

Include the authors, title, publication details, year and available identifiers. Examples include a DOI in `doi`, a versioned arXiv identifier in `eprint` or an MR or Zbl number. Confirm each detail in a registry or in the work itself. Write the entry as it should appear in print. Even `note` can appear in the references, so use it for bibliographic details such as the translator of an edition. Comments on which version you checked or how theorem numbers changed belong in the record.

Check new keys against `canon/bibliography.bib` before submission. Preparation finds repeated keys regardless of case, even in one proposal. Case or spacing changes in an entry can cause conflicts.

If two proposals use the same key for different works or versions, [coordinate](tools.md#messages) while both can still change. Choose distinct keys and update all affected references to avoid a [conflict at publication](change-format.md#what-publication-can-change).

A peer’s citations and bibliography entries come under both advisory examination and official review.

#### Correcting a published entry

A published entry may lack an identifier, give the wrong year or leave the version unclear. A correction takes effect at once for every citation of the key, including a record’s `source` field. No review follows.

Look for the key in records, approach entries and question accounts. Which work and version do they rely on? The corrected entry must still identify that work and version. Confirm the corrected details in a registry or in the work itself.

The researcher who finds and verifies the error corrects the entry directly. Examiners and delegates report problems to the researcher who asked for the work.

Use the exact published key throughout. Run `bibliography <key>` with `commands.canon` to get the entry and its hash. Write the complete corrected entry to a file under `work/`, changing only what the error requires. Supply the hash and file as follows.

```text
python <canon tool> bibliography <session folder> Example2003 --sha256 <hash> --replacement work/Example2003.bib
```

The command checks that the key exists, the current entry has the hash you supplied and the file contains a single entry under that key. It changes only the published bibliography and records neither the author of the correction nor the evidence for it.

* `replaced: true` gives the key and the new `sha256`.
* `replaced: false` leaves the bibliography unchanged. Check `failed` and `reason` before retrying. The response includes the current hash if the command read the entry. If the hash differs, another session may have corrected the entry. Read it again to see what still needs changing.
