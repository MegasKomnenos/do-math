# How the paper is written

## What you are confirming

The paper presents a proof or refutation of your proposition in English. A mathematician should be able to check the argument using the paper and the works it cites. The article itself makes no reference to Lean. A separate file, `correspondence.json`, links each numbered statement to its Lean declaration and written record.

Before your first paper, review this method with the operator. Confirm the intended audience, the scope of the paper and the conventions for writing it. You decide whose names appear on the paper. The operator checks your permission for unattended work and account use separately. Once authorised, the team can produce the paper without pausing for editorial decisions.

Several sessions work together on the article. A planner studies the argument and decides what each section must establish. For a standalone paper, the writers normally start as soon as the plan is ready.

If you want to see the proposed statements and formulas before deciding whether to proceed, ask for a **draft** first. At this stage you get a plan and mathematical sketches. The writers develop the prose and proofs later.

A publication package always includes this drafting stage. The sketches can reveal a gap between what the writers want to say and what the Lean library proves. Before the library is frozen, the package team can still try to prove a missing result or revise the claim.

One writer prepares the introduction and abstract first. The other writers can then see how the paper presents the result as they write their sections in parallel.

Once the team has assembled the sections, independent readers check the manuscript. One reader works through the argument using only the article and its bibliography to see whether the written proof covers every case. Other readers compare the claims with the underlying mathematics. Even when a theorem matches its Lean statement exactly, the written proof can omit a necessary step.

The sections that follow explain the choices the writers share. The writers decide how best to explain this particular argument within those conventions. The final two sections describe the evidence each session receives and how to interpret the checks on the finished manuscript.

## The reader

The paper is for mathematicians working at doctoral level or above in the field of the main result or a neighbouring field. They know the standard graduate texts and have experience reading proofs. When a concept goes beyond that background, define it or give a reference where you first use it.

Readers may see the abstract on its own and use the introduction to decide whether to read further. The abstract needs to make sense in isolation. Readers who follow a reference straight to a theorem should find all the hypotheses and the conclusion in the statement itself.

Readers can work through a proof over several sittings, turn back to a definition or consult a cited work. They have no access to the research files and can’t ask the authors what they meant. When a proof relies on a published theorem, readers need to see what it establishes and why the objects in this paper satisfy its hypotheses.

## Where the paper comes from

The research starts with a proposition called the **root**. Both the statement in words and the corresponding proposition in Lean stay fixed throughout the research run, or **instance**. A paper requires a formal proof that settles the root or its negation.

The researchers share a Lean library and written records of the mathematics. Together, these form the **canon**. A public Lean declaration and its record form an **element**.

A declaration can define an object or state a theorem. For a theorem, it specifies the objects under consideration, the assumptions and the conclusion. The record explains the mathematics and may include a short name, a proof in words and an account of what the researchers found in the literature.

### Identify the result the paper will present

The paper command collects the **materials** for the article, including the original question and the elements used to answer it. Work from the version supplied for your assignment.

A standalone paper draws on materials from the research instance. It can present a proof of the root or refute the root by proving its negation.

A publication package requires a proof of the root itself. The package team works on a copy of the library so the editors can revise the proof. To check whether the paper is part of a package, look for a notice under “The account of the problem as a whole” in `materials-digest.md` or `root.md`.

Find the declaration whose formal proof settles the root or its negation. This **settling declaration** usually supplies the main theorem.

A different theorem may bring out the main idea more clearly. For example, a general theorem may explain the root as one case of a wider pattern. If the paper leads with another theorem, number it and the settling declaration separately so readers can trace each to its own record. Do this even if the two statements express the same claim or one follows from the other in a single line.

In a publication package, show how the root follows from the chosen main theorem. A standalone paper can present independent arguments for the two results. Check the proofs before explaining the connection.

### Trace the argument

Start with the question in words and the conventions it uses. Trace the proof that settles the question back through the results it depends on. If a different theorem leads the article, trace its proof too. Read the full records wherever the statements leave the reasoning unclear. Before dividing the paper into sections, identify the step that makes the proof work and what readers will need to understand it.

In the materials, each element appears after the declarations it depends on. The command normally follows references in both statements and proofs.

When a record names a work as the direct source of a theorem, the paper cites that work in place of a proof. The command then follows only the references in the statement. An element used in the omitted proof can still appear in the materials through another dependency or a request in the draft.

If the materials include an account of the problem as a whole, use it to understand the strategy. In a standalone run, the account may predate the solution. In a package, it describes the proof as it stood at selection, before any edits to the library. In either case, check the argument against the current elements.

Researchers wrote the records one declaration at a time. A single mathematical idea may run through several of them. Organise the paper around those ideas and show each writer how their section contributes to the argument.

The account and the bibliography may cover more ground than the paper needs. Omit unrelated discoveries, open questions and the history of the investigation. Leave out accounts of alternative approaches, whether they succeeded or were abandoned.

### Check the proof you will use

A statement can have several proofs. Check the proof under the name the argument actually uses. A reviewer may have asked for improvements to that proof and withheld acceptance even though another proof settled the statement. Read the full record to find the status of the proof you’re using and any reason the reviewer gave. The record can name another proof without giving its argument.

For a result the paper proves, work through the argument in the supplied materials. If the record gives no proof in words or the proof is not currently accepted, reconstruct and check each step before using it. Neither a verdict on another proof nor an appeal to formal verification fills a gap in the written argument.

For a result the paper takes directly from the literature, check the record for the exact statement and the passage to cite.

### Interpret the proof labels

Read the labels **formal** and **settled** separately. A **formal** proof is complete in Lean and uses only the permitted axioms, including through its dependencies. The materials list both the axioms the settling proof uses and those the instance allows.

A proof is marked **settled** when it’s accepted and all the premises it draws from the canon are settled. A complete Lean proof supplied at the start of the run counts as accepted in the absence of a verdict. The proof that settles a premise may differ from the one the Lean argument uses.

Normally, one proof marked settled is enough to settle a statement. Other proofs can then rely on that statement for settlement.

If accepted arguments would settle both a statement and its negation, both remain in the canon but neither counts as settled. Neither can support further settlements until the conflict is resolved. An individual proof can keep its settled label as long as its premises remain settled, so the labels alone can’t reveal the conflict.

A conflict at the root prevents paper production. For a separate main theorem chosen with `--main`, the command checks the individual proof. If that proof is marked both settled and formal, the theorem can qualify even when a conflict prevents settlement of its statement.

## The components of the paper

Readers should be able to find the result quickly, see why it matters and then follow the proof in detail.

In the **title**, name the object and the result as precisely as space permits. Leave the explanation of how you obtained the result for the article. The title should make sense in a list of papers. Avoid notation or references that readers can understand only after opening the article.

Write the **abstract** as one paragraph. State the main result in words, using as little notation as possible. Readers may see the abstract on its own, so leave out citations and references to sections, statements and formulas.

The abstract can state just part of the theorem as long as the theorem covers every case you claim. For example, if the theorem starts at one, “for every nonnegative integer” would add the case of zero.

Build the **introduction** in this order.

1. Define the objects of the problem and pose the question in terms a reader from a neighbouring field can follow.
2. State the main theorem with all its hypotheses. If another declaration settles the root, explain the relationship and tell readers where to find that statement.
3. Explain how the result relates to earlier work, as far as the records allow. Omit this discussion if the materials give no basis for it.
4. Outline the strategy, identify the difficulty and explain the idea that overcomes it. Consult the account of the problem and the records for the main result and every result its proof uses directly. A short guide to the sections may help readers follow a long argument.

Use a separate section of **preliminaries** if it helps to collect the notation, definitions and cited results the proofs will need. In a short paper, these may fit naturally where they first occur.

Begin each section of the **body** by saying what it establishes and where you’ll use the result. Develop the results and proofs that lead to the main theorem.

Include only the works you actually cite in the **references**. Leave out acknowledgements. The command supplies the author line when names are provided.

## Which elements receive a number

A reader who remembers a useful lemma should be able to find it again and cite it by number. Numbering every calculation can make the important results harder to find. Leaving a major result inside a long proof can hide it just as effectively.

The plan accounts for every element in the materials. Decide which results readers will need to find again and which they’ll follow most easily as steps in a proof. Each numbered statement represents exactly one element.

Start with the weight in the record. A `unit` is a result or object you would name in an outline of the argument. Give it a number by default. A `step` is a deduction or auxiliary notion within an argument. It usually belongs where the proof uses it.

The **main result** is always a theorem. If a separate declaration settles the root, state it as a corollary when it follows from the main theorem in a few lines. Otherwise, state it as a theorem.

For the remaining results, choose the form that best conveys their role in the argument. A result comparable in importance to the main theorem may itself be a theorem. A proposition is worth citing in its own right. A lemma helps prove another result. A corollary follows readily from a result already stated.

Number a definition when later passages need to refer to it by number. Otherwise, introduce it in the text.

When the plan **absorbs** a step into a proof, the writer gives the argument where the proof uses it. A routine verification may take only a clause. A step that contributes an idea needs its full argument even if it has no number. Consider making it a lemma when several proofs need it or when proving it in place would obscure the larger argument.

The planner can leave a unit unnumbered by incorporating it into the text, citing it there or using another element in its place. Explain in the plan why you left a unit unnumbered or gave a step a number.

The plan fixes the numbered statements and their order for all writers. Only an editor authorised to reorganise the article can change that arrangement, and the plan must change with it.

## Where to state and prove each result

Define the objects the main theorem mentions, then state the theorem in the introduction before any other theorem, proposition, lemma or corollary. State each result before a proof uses it. Group related steps together and keep a lemma close to the argument that needs it. For a result taken directly from the literature, give the citation with the statement and omit the proof.

Save the proof of the main theorem for the end of the argument. Only consequences of that theorem follow its proof. If a separate theorem settles the question independently, present its argument before the main proof.

When a proof appears in the same section as its statement, it must follow the statement immediately. If the proof needs lemmas that appear later in the paper, assign it to a later section where those lemmas will already be available. A short proof of the main theorem may fit in the introduction itself.

## What holds the sections together

Writers working in parallel may never see one another’s drafts. They need to agree on what each object means and which statements and formulas they can refer to elsewhere in the article.

The plan sets the notation for **every object that appears in more than one section**. Include auxiliary quantities and conditions that appear only in explanations or proofs. For example, if two proofs use the same normalised sum, record its symbol, the factor used to normalise it and the range of summation. With only a symbol to go on, two writers could use the same letter for different sums.

Give each shared object one entry in the plan. Name all the definitions that describe it. If it has no symbol, give its name in words. The command can identify some shared definitions from the materials. The planner must also look for objects that several records introduce in passing. Leave purely local choices to the writer.

If several sections need a definition, introduce it before its first use in the earliest of those sections. Later sections use the agreed notation and can refer back to the definition.

Across sections, refer only to a section, a numbered statement or a formula shared through the plan. The first section that needs a shared display gives it once with the agreed label. Later sections use `\eqref`.

The plan names the element meant to support the formula. Check the formula and its conditions against that element both where you display it and where you rely on it. A label can stay the same even if the meaning changes.

An equation, subsection or remark in a finished section may still change during repair. Use local labels only within the section that defines them.

## When one element can replace another

When several declarations serve the same purpose, the paper can often present the mathematics once. If one element replaces another, the planner marks the omitted element `not_stated` and explains which element takes its place and why. An element incorporated into a passage or cited there still appears in the paper and needs no replacement.

- A superseded statement may follow from its replacement. Use the replacement and explain how it yields the case you need if the implication isn’t immediate.
- When several declarations prove the same statement, normally present it once and give one proof. Check the status of the proof the selected argument relies on and use that proof. If the main and settling declarations are different but state the same proposition, give each its own numbered statement. Make clear that the two claims coincide. If the second statement is an immediate corollary of the main theorem, its proof can simply refer back to that theorem.
- Two definitions may describe the same object. Choose the one that fits the problem in words and translate the other statements consistently. If a theorem merely shows that two Lean representations agree, you can omit it. A recursion and a closed formula, however, can describe the same object in mathematically different ways. Their equivalence is then a result worth stating or proving in the course of the argument.

## Matching a numbered statement to its declaration

A numbered statement must express the full claim of one element. A weaker claim may follow immediately from the declaration and still fail this comparison. A reader using the correspondence file should be able to identify the precise result the library proves.

Read the statement in the record alongside the Lean declaration. For a definition, check the defining expression too. Preserve the objects, hypotheses, order of quantifiers, ranges and conclusion exactly.

If the record lacks a statement in words or the wording disagrees with the declaration, the declaration determines the claim. A comparison should report any disagreement in the record even if the manuscript is correct. Agreement with the declaration tells readers what the element states. The status of its proof is a separate question.

Adopt the paper’s notation and mathematical conventions wherever they preserve meaning. When changing from zero-based to one-based indices, translate the endpoints as well as the summand.

In Lean, subtracting a larger natural number from a smaller one gives zero. Check for such cases before using ordinary subtraction in the paper. Pay similar attention to normalisations, empty cases and values outside the ordinary domain of a function. If translation would change the claim, retain the original convention and explain it.

Put every hypothesis in the statement itself. Readers who arrive through a reference can be expected to look up notation, but they can easily miss an assumption stated only at the start of the section. If a proof requires the group to be finite, for instance, the theorem must say so even if the section deals only with finite groups.

The writer who states the settling result must also compare that numbered statement with the original question in words. This applies even if another writer gives the proof or a different theorem leads the paper. For a refutation, check that the statement negates the whole proposition.

If the problem in words differs from the proposition formalised in Lean, state exactly what the proof establishes. Explain the difference in mathematical terms and make clear what remains open about the original question. Sessions comparing statements with elements receive no separate copy of the original question.

## What the running text asserts

The **running text** consists of the abstract and the passages outside numbered statements and proofs, including examples and remarks. It can introduce a lemma, draw a conclusion or explain what a bound gives in a special case. Readers can rely on these claims just as they rely on numbered statements.

For each assertion about the objects of the paper that goes beyond textbook knowledge, find **one element** that states the claim or a stronger result. In running text, you can give just a special case or a weaker bound as long as the element covers every case you claim. Check endpoints, strict inequalities and claims of optimality with particular care.

If a conclusion follows from two results together, look for a single element that also covers the conclusion. Even an immediate deduction from those two results needs that support to appear in the running text.

You can explain how the paper is organised, introduce definitions and notation, motivate a definition or describe where a hypothesis enters the proof. These explanations need no separate result. For a textbook fact, it’s enough to indicate which fact you’re using.

### Where a derivation belongs

The triangle inequality is a textbook fact. A new bound obtained by applying it to a quantity defined in the paper may need an argument of its own. If only one proof needs the bound, derive it inside that proof. Giving the same calculation in the paragraph introducing a lemma presents the bound as a result of the paper. It then needs support from a single element.

The same distinction applies to a display inside a proof. Once a passage outside that proof refers to the display, the formula serves as a result and needs support from one element.

If two proofs need the same derivation and an element supplies the shared fact, state it once as a numbered result. If no element supplies it, request it at the draft stage where possible. If it’s still missing when writing begins, each proof must include the derivation. Leave unsupported consequences out of the running text.

## Results from the literature

A paper can cite a work for background, take a result directly from it or prove a particular case by applying a more general theorem. Use the record to distinguish these uses.

For a result taken directly from the literature, look for the bibliography key the record designates as its source. Cite that work in place of a proof, even if the library has its own proof. State the result in the form given by its element. Give the attribution and precise location supplied by the record. If the plan cites the result in running text, explain there what it says and where to find it.

A record may mention a work simply because it poses the problem. That gives the paper a reason to cite it for background even if the answer comes from elsewhere. Before attributing a result to a work, check what the record says was actually found there.

A general theorem can yield a result by **specialisation** without stating it in the form the library uses. For example, a general formula for the coefficients of a series may give the required expansion after you choose a particular function. When the brief proposes such an application, check it against the record. Cite the theorem at the specified location, give the data to substitute, verify the hypotheses and carry out the remaining argument.

This argument proves the particular result. Keep the statement in its particular form. Apply the same reasoning to a step absorbed into a longer proof.

Cite only works in the paper’s bibliography. Limit each attribution to what the record supports. Reading an abstract, locating a theorem and checking its proof establish different things. A remark in the source must still be a remark when you describe it. A search can establish what the researchers found in the sources they read. It can’t establish priority across the literature. Make no claim of novelty.

A prepared draft may include quotations from the sources alongside the record sentences they support. If you receive these pairs for comparison, check each positive attribution against a quotation from the stated location. If no location is given, the quotation can come from anywhere in that work.

For a claim that a work omits something, look for the same observation in a supplied record sentence for that work. Silence in a quotation can’t establish an omission. A single sentence may require separate checks of the attribution and the mathematics.

## Requests for sources in a draft

The draft planner uses the `citations` array in `plan.json` to request searches for sources. Identify the result in the canon’s terms so the source reader knows which statement to check. If you know the name used in the literature, include it too. A standalone draft records these requests. In a package, a separate session investigates them before the library is frozen.

When writing the article, check the current record for a direct source. Unless it names one, show how the result follows. A request can remain in the plan after the search, and an empty or absent array tells you nothing about which works to cite.

## Drafting the statements and formulas

Drafting lets the team see what the exposition will require before writing the article. In a publication package, the team can still change the library at this point.

Each section has a **sketch** based on the common plan. To prepare one, work through the argument far enough to see what the section will need to assert. Include the proposed numbered statements and any displays that other passages will use as results. Identify the claims the library can’t yet support. Leave the abstract and expository prose for the writers.

### What to request

A **gap** records a request for a result the paper needs but the available materials don’t supply in the required form. A later argument may need a sharper estimate, or the paper may need just two conclusions of a four-part lemma.

Check the records first, including those assigned to other sections. A result stated differently may suffice. If you still need a new statement, use the library’s terminology to say exactly what you need. Explain what the closest result already gives you and why the difference matters to the argument. It’s worth recording the gap now, while the package team can still try to close it.

### How the draft is checked

An independent session compares each sketched statement and each formula tied to an element with what that element states. The Lean declaration determines the claim if the record’s wording is missing or disagrees with it. A formula without a matching element already has a request and goes directly into the list of gaps.

If the proposed statement or formula agrees exactly with its declaration, the command drops any request attached to it. If the two differ, the reader reports every discrepancy. What happens next depends on whether the sketch already identifies a gap for that entry.

- **With a declared gap**, the draft keeps the proposed text and the request unchanged. The reader supplies no replacement text, even if some of the reported differences fall outside the request.
- **Without a declared gap**, the reader checks whether the sketch simply selects some conclusions of a composite result and preserves them exactly. If so, the draft keeps the text and requests a separate declaration of just those conclusions. Otherwise, the reader supplies a complete correction that replaces the proposed text in the draft.

A skipped comparison leaves the sketch as submitted. A standalone `--draft` run stops after this stage. In a package, further sessions check sources, try to prove requested results and compare affected passages with the resulting library. They can keep, rewrite or cut a passage. If a passage missed its first comparison and stays unchanged, it may never come up for another check.

## Writing from a draft

With `--from-draft`, the command adapts the plan to the current materials. If the plan fails its checks, a session repairs it before writing begins. The draft can still have open gaps, and the library needn’t be frozen.

When the package team freezes the library, it records the draft title in the project metadata. Later paper sessions must keep that title. A standalone run from a draft has no such restriction.

When a declaration fills a gap, the prepared draft can name it in the gap’s `closed_by` field. Cutting the passage alone doesn’t close the gap. If the named declaration still exists, the command can add it and its dependencies to the materials.

For a theorem, the command checks the proof under that exact name, just as it does for a separate main theorem chosen with `--main`. The proof must be marked both settled and formal. Another proof can’t qualify it. The command can still include the theorem if a conflict prevents settlement of the statement. Check that the theorem actually supplies what the draft requested.

Check the surviving draft statements and formulas against the current elements. Keep supported text in the form supplied, adjusting the wording only to fit the sentence. If the draft asks for more than the materials provide, follow the current elements. A request by itself establishes nothing.

Check the current records and the section brief for the outcome of a source search. Cite a result in place of a proof when its record designates a direct source. If the brief proposes applying a more general theorem, check that the record supports the application, cite the theorem and show how the particular result follows.

## Presenting the mathematics without the software

Readers should be able to check the argument using the paper and the cited literature. Keep the formal verification and the history of the work in the accompanying files. The article makes no mention of Lean, Mathlib, proof assistants, formal verification, sessions or how the research was tracked. This applies to titles, keywords, comments and labels as well as visible prose.

If the proof depends on a computation, explain what you compute, how you obtain the result and why it suffices. Do not name or describe the software used to compute or verify results or say where the software or its output is kept.

Use mathematical names, starting with the short names in the records. Explain how a lemma enters the proof. Omit the names of the declarations that implement it and the weights assigned to them in the records.

## Explaining the argument

A mathematician can verify every inequality in a long calculation and still wonder why the proof needs the estimate. Before the calculation, explain what you need to bound and how you’ll use the bound. If a later step depends on a particular feature of the estimate, point it out when readers first see the estimate. Offer the same guidance when the purpose of a lemma or definition would otherwise be obscure.

Give the most attention to the steps where the argument could fail. Explain what makes each step difficult and why the proposed idea should help. Then give the argument in full.

If the difficulty lies in applying a standard theorem, a reference may suffice for the theorem itself. Show in detail why its hypotheses hold here. A routine verification can be brief. Reserve “clearly” or “it is easy to see” for a step that really is immediate for this reader.

Develop one thought in each paragraph and show how it leads to the next. Give the reader enough explanation to follow the connection. Omit flourishes, staged surprises and announcements of importance.

If a small example helps, place it where you introduce the idea and explain what it illustrates. Check each mathematical claim in the example as you would any other claim in the running text, even if the example appears in a remark.

### Opening a proof

Begin the `proof` environment with a mathematical step. You might introduce a quantity, reduce the claim to a simpler one or say which parameter you’ll use for induction. A list of the steps to come belongs outside the proof.

Omit a separate overview for a proof shorter than about two pages (roughly 6,000 source characters). A longer proof with distinct stages may need one. If you include an overview, use at most three sentences in the present or future tense. Place it at the end of the paragraph before the statement or immediately before a deferred proof.

Do not refer to an equation inside the proof from the overview. The argument should stand on its own, without referring back to “the second step announced above”. The introduction still outlines the argument of the paper as a whole.

### Sentences and formulas

Use “we” and the present tense. Introduce each symbol before or at its first use and keep its meaning consistent throughout. Use a single name and notation for each object.

Write quantifiers in words in running text. Make formulas part of the sentences they appear in and punctuate them accordingly. Begin sentences with words and put words between formulas. Refer to a statement by its kind and number. Number a display only when you refer to it.

## Learning from published papers

The collection contains research articles of different lengths and on different subjects, all from refereed journals. Read the local LaTeX copies to see how mathematicians present their arguments. An author may devote less space to a proof because the intended readers already know the difficult part. Consider what your own readers know before adopting the same approach.

Use the research materials for the mathematics, citations and initial wording of statements. Write the article in your own words. Do not copy or paraphrase sentences from the model articles or borrow their mathematics. Where an article differs from this method, follow the method.

Before drawing up a new plan, the planner chooses six papers and reads each in full, from title to references. Papers on related subjects offer useful models of vocabulary and argument. Papers of similar length show how authors divide the exposition into sections.

To prepare the study for the writers, compare corresponding passages closely. Trace how the articles introduce the result from the title through the abstract and introduction. Notice when readers learn about earlier work and the proof strategy.

Pause at a sentence and ask what it does for the reader at that point in the argument. How do the other authors handle the same moment? Compare the sentences around a definition or theorem, the first and last lines of a proof, the words between displays and the transitions between sections. Pursue other questions the articles suggest. Distinguish a practice most of the authors share from a habit peculiar to one of them.

In `study.md`, describe the practices the articles have in common, from the title through the references. If a point depends on the exact wording, reproduce the passage in the study so the writers can see it. Explain how the writing varies with the purpose of the section, for example between a long calculation and the final proof.

Identify each article by its key in the study and explain what makes it a useful model. An editor adapting the draft plan may have only the study to guide the choice of models for a new section.

The planner assigns two of the six articles to each section according to what that section needs to accomplish. Each writer receives those two articles in full and relies on the study for the other four.

Before writing a section, read the study and both assigned papers in full. When revising prose, do the same for each section you rewrite if the articles are supplied. For a purely typographical correction, it may be enough to see how a similar formula is set. In a typesetting-only run, editors work from the manuscript and records without the collection.

## Writing a section or abstract in LaTeX

The command assembles the paper from **parts**. Each section writer supplies everything after the section heading. The introduction writer also supplies a separate part containing just the text of the abstract.

The command supplies the `amsart` preamble, `amssymb` and `url`, the environments, front matter, section headings and bibliography commands. The class provides `amsmath` and `proof`. Use only the available macros, packages and environments. Write the source in ASCII, using TeX commands for accents.

The title comes from the plan. For the running head, the command uses the short title if supplied and the full title otherwise. It omits a running head that would crowd the page number. Authors, addresses, email addresses and MSC 2020 codes appear when supplied. The plan provides the keywords.

The command encloses the abstract and adds `\maketitle`. When the paper cites a work, BibTeX draws the list of cited works from `references.bib`.

### Statements and references

- Follow the order in the plan and use the assigned environment for each numbered statement. The environments `theorem`, `proposition`, `lemma`, `corollary` and `definition` share a counter within each section. Place the planned `\label` immediately after the opening command and any optional argument. Use `enumerate` for a statement with several parts. A `remark` is unnumbered and belongs to the running text.
- For a local proof, put `\begin{proof}` immediately after the statement ends, with no intervening text. Put commentary before the statement or after the proof. Open a deferred proof with a heading such as `\begin{proof}[Proof of Theorem~\ref{thm:main}]`. If a proof ends in a display, place the end mark with `\qedhere`.
- For a numbered result taken directly from the literature, give the citation and omit the proof. For example, the statement might open with `\begin{theorem}[{\cite[Theorem 2.1]{key}}]\label{thm:bound}`. For other citations, also give the location when supplied, as in `\cite[Theorem 2.1]{key}`.
- Use `Theorem~\ref{thm:main}` for a statement, `Section~\ref{sec:tilt}` for a section and `\eqref{eq:tilt-bound}` for a formula. The command supplies `sec:<id>` for each section. Start local equation labels with `eq:<id>-` and subsection labels with `subsec:<id>-`. Use the section ID from the plan. Choose the rest of the label to describe the mathematics.

### Setting formulas

For an unreferenced display, use `\[ ... \]` or a starred environment such as `align*`. For a referenced display, use `equation` or `align` with a label. Use `\notag` for lines of an alignment that need no reference. Equation numbering restarts in each section.

Allow room for the number on the left. On a line about 360 points wide, a numbered formula has roughly 300 points available. Break a long display yourself with `multline` or `align`, using the starred form where appropriate. To give several lines a single number and label, use `multline` on its own or put `split` inside `equation`.

Write simple inline fractions with a slash, as in `$1/(k+1)$`. Display built-up fractions, binomial coefficients, sums and products with limits, and formulas longer than about a third of a line. In a paragraph, these can disrupt the line spacing or break awkwardly.

Use `\emph` for a term where you define it and `\text` for words inside formulas. A named operator takes an argument, as in `\operatorname{wt}(p)`. For a quantity with a multi-letter name that stands alone, use `\mathrm{Sur}` so TeX spaces adjacent signs correctly. Leave fonts and spacing to the class.

## Comparing the manuscript with published articles

Judge how closely the manuscript follows the conventions of published mathematical writing. The planner chose six articles as models for the writers. This comparison uses four different articles.

Read each article from title to references, then read the whole manuscript. Compare corresponding passages, from the titles and abstracts through the final proofs and references. When comparing reference lists, consider only works the manuscript cites. Its bibliography file may include other works.

Look at how each author opens a section, introduces a theorem, explains a sequence of displays and moves to the next idea. Consider the papers as a whole too. How much space does each part take? How long are the paragraphs? How much do the authors leave to the reader?

Report departures in structure, wording or flow that a mathematician would notice. The manuscript might omit something readers expect, add something unusual or give a much more laboured explanation of a familiar step. Allow for differences in subject and length. If the manuscript follows a practice you saw in even one of the four articles, that choice falls within the range you observed.

For each departure, give the location in the manuscript and quote it exactly. For an omission, identify where the missing material would go. Give exact passages from at least two different articles showing how they handle the corresponding point. They can illustrate different solutions if the manuscript follows neither.

Explain the difference and what a reader would expect there. Also describe the similarities you found, even if you report no departures.

Allow for the conventions fixed in advance for this manuscript. The author line and subject classification appear only when supplied. The manuscript deliberately omits acknowledgements, open problems, accounts of alternative approaches and claims of novelty. It also omits descriptions of software used to compute or verify results and the locations of the software and its output. Exclude these choices from your findings.

## What each session works from

Writers can consult the research behind the paper. A reader assessing the article on its own must be able to follow it without that help.

### Planning and drafting

The planner receives the full collection of model articles and a catalogue when drawing up the original plan. For the mathematics, the planner starts with a digest of the materials. The digest includes the root, the account of the problem, full records for the main and settling results and a summary of every element. Each summary points to the full record.

The digest flags any theorem whose own proof lacks one or both of the labels **settled** and **formal**. Its full record can name other proofs marked settled. Some of those proofs may lie outside the materials, leaving the planner with a name but no argument to check.

For a draft, the command uses the plan and materials to prepare a **brief** for each section. The session sketching the section receives the brief, plan, records, study and two assigned articles.

The first comparison covers the proposed numbered statements and any displayed formulas tied to an element. Requests for other missing claims and for formulas without a matching element go straight into the list of gaps.

### Writing and revising

Each writer receives a section brief whether or not there was a draft. The brief shows how the section fits into the argument, gives the shared notation and numbered statements and identifies what the writer must state, prove or cite.

The brief includes full records for that work and summaries of dependencies elsewhere. It gives extra detail when a writer must reproduce a step locally or explain how one result replaces another.

For the introduction, the brief also gives the full records of results the main proof uses directly, unless the paper cites a source in place of that proof. All writers can open the record of any element in the materials.

Once the introduction and abstract are ready, the remaining writers receive both and can consult any other parts already finished. The plan tells them which results and labels they can rely on even as other sections change. When writing from a draft, they also see the surviving passages and any proposed specialisations for their section.

Editors work from the current manuscript and the findings assigned to them. A section editor also receives the brief for that section. The introduction and abstract stay together during repairs. An editor working across sections sees the manuscript after any section repairs. Both kinds of editor can consult the full plan and all the records.

### Independent readings

Readers assessing the manuscript on its own receive the LaTeX source, the bibliography and the audience description from the section "The reader". They have no plan, brief, research records or model articles. A separate reader compares the manuscript with four published articles outside the chosen six.

Readers checking numbered statements and running text receive the relevant criteria and mathematical records. They can judge agreement with the supplied elements without a separate copy of the original question in words. The writer of the settling statement and the operator each check that statement against the original question, taking account of whether the research proved or refuted the proposition.

## What is checked after writing

The command checks whether the sections fit together and can be typeset. Readers then assess the exposition and compare the mathematical claims with the research. A repair can change a passage after a reader has checked it. When reviewing the result, identify which checks covered the current text and which were skipped or interrupted.

### Assembly and repair

The command compares the order, kinds and labels of numbered statements with the plan. It looks for proofs, required citations and shared formula labels in the assigned places. It checks references against labels and citation keys against the bibliography.

The command also flags non-ASCII source, disallowed commands, recognisable library names and references or citations in the abstract. These checks recognise particular LaTeX forms. They can’t establish that a label identifies the intended formula or that a proof works.

When TeX is available, the command typesets the paper and looks for lines extending more than five points into the margin. It typesets the paper a second time to measure whether displays have room for their usual spacing and equation numbers. If that measurement fails, it contributes no findings.

Wide lines can remain in a finished PDF, especially in a heading or bibliography that the section editors can’t change.

Each time the command runs the ordinary checks and typesets the manuscript, it allows up to three rounds of repairs. Editors can repair sections in parallel. The introduction editor also handles the abstract. An editor working on the manuscript as a whole handles problems that span sections and TeX errors whose cause may lie elsewhere.

Repairs for these checks leave the plan fixed and count towards the same three-round limit. If editors later revise the manuscript in response to a reading or comparison, the command can repeat the checks with a fresh allowance of up to three rounds.

If the command has to undo changes, it can check the restored manuscript without allowing further repairs. A persistent failure can end production before the remaining checks run.

### Readings and comparisons

Readers first judge whether they can follow the argument and how the writing compares with published articles. Separate comparisons with the research check the support for specific claims. What readers examine after a repair depends on how much the editors were allowed to change.

In an ordinary repair, the editor can reconstruct a passage from the records. A **narrow repair** limits the editor to the passages named in the findings and the changes necessary to correct them. If a remedy would require a broader rewrite, the editor keeps the text and explains what would need to change.

Even a change meant only to shorten a proof can remove a necessary step. An argument that once established a bound for every parameter value may now justify it for just one. After a narrow repair, the command asks a reader to examine each change in context and decide whether it’s sound. The reader also decides whether the edits taken together answer each finding.

The command undoes an unsound change and any changes linked to it through the findings. A sound change can stay even if the finding remains unanswered. If this reading is skipped, the edits stay without that judgment.

#### Can a reader follow the paper on its own?

A fresh reader describes the result and the argument and reports where the exposition fails. Each series allows up to three readings. It ends early if a reading is skipped or reports no findings.

If the first or second reading raises problems, section editors handle those confined to individual sections. An editor then checks the manuscript as a whole and compares the reader’s understanding with the research. This comparison takes place even if every reported problem went to a section editor. Findings from the third reading go to narrow repair.

#### How does the writing compare with published articles?

Each reader compares the manuscript with four articles. The series ends when two successive completed readings report no departures or after eight rounds. A skipped round counts towards the limit of eight but leaves the number of favourable readings unchanged. Any departure resets that count, even if an earlier reader reported the same problem.

Departures in rounds one through seven go to ordinary repair. Departures in round eight go to narrow repair. If an ordinary repair changed a part, the command waits until the comparisons with published articles end before requesting another series of readings of the manuscript on its own.

Even if the eighth round is skipped or reports no departures, an earlier finding may still need attention. The last report of departures goes to the editor at the resolution stage if only one reading has confirmed the repair or if every round since that report was skipped.

#### Do the numbered statements agree with their elements?

Independent sessions compare the numbered statements in each section with their elements. They also check the citation details for results taken directly from the literature. If they report differences, the command requests repairs and a second comparison. If a part changes, readers first read the paper on its own again. Any remaining differences stay open.

#### Which reading problems still need attention?

Some problems call for changes that a section editor can’t make. A reader may need a definition two sections earlier, or two short sections may make more sense together. At **resolution**, an editor can reorganise the paper to address problems with the exposition or departures from published practice.

Changes to the structure, labels, notation or titles must appear in the plan as well as the manuscript. Any fixed title stays in place. The user receives the reasons for keeping text.

If the revised manuscript still fails the machine checks or typesetting after repairs, the command restores the previous plan and parts and records why. Otherwise, a change to the parts triggers another series of readings of the manuscript on its own. The user receives any remaining findings from those readings along with the reasons for them.

#### What supports the claims outside the numbered statements?

The command first requests a comparison for numbered statements that have no current verdict. A change to the plan’s notation invalidates all previous statement verdicts.

The **coverage** check examines the running text, including the abstract. It also covers a display inside a proof when the command detects a reference to that display from outside the proof.

If the draft supplies a nonempty list of source passages, readers also compare attributions in the running text with that evidence. If the list is empty or missing, this check doesn’t run. A single sentence can have separate findings about its mathematics and its attribution.

A narrow repair can remove or reword an unsupported claim. It can also move a derivation unchanged into the only proof that needs it. Moving a derivation can’t justify an unsupported attribution. The command requests another check of the running text in each section that changed.

#### Where did the unnumbered material end up?

The plan tells writers where to incorporate unnumbered steps and definitions or cite results. If the parts or the plan’s treatment of unnumbered elements change, a **placement** check asks a reader to locate every element the current plan absorbs or cites. The reader searches the entire revised manuscript.

The command records these observations without requesting repairs. It skips the placement check for the original, unrevised parts and repeats it only after further changes to the parts or to the treatment of unnumbered elements.

### Reading the result

The operator checks the manuscript and explains what the findings mean. To follow the evidence yourself, read the article alongside `correspondence.json`. Start with `main_result`. If `settled_by` is present, it identifies a separate declaration that proves the root or its negation in Lean. Otherwise, the main result itself serves that purpose.

Compare the numbered statement for the settling declaration with the original question. Check whether the paper proves the proposition you asked about or refutes it by proving its negation.

If the problem in words differs from the proposition in Lean, check how the paper explains the difference before drawing a conclusion about the original problem. If another theorem leads the paper, check how the article connects the two.

#### Follow a statement back to the research

Find the label of each numbered statement under `statements`. Use the definitions in the manuscript to compare `paper_statement`, `record_statement` and `lean_statement`. The record may lack a statement in words or borrow one from the record named by `record_statement_from`.

Under `comparison`, `same` means the reader judged that the statement agrees with the declaration and includes any required direct citation. For `differs`, the reader explains where the claims or citation details diverge. With `not compared`, the command has no verdict for this text under this label. An earlier comparison may have concerned a different version.

A `record_disagreement` concerns the record and can coexist with `same`. A statement can keep its verdict after a move or a change to the surrounding explanation. Check that the definitions still give the statement the same meaning and that the proof establishes it in full.

The `cited` field names the source the plan uses in place of a proof. For a numbered result the writers plan to prove by specialisation, look for `instance_of`.

The `instances` list includes proposed applications from the draft, even for unnumbered elements. An application appears here only if both the element and the bibliography key remain in the materials. Check the actual citation and derivation in the manuscript. The paper may cite the right work in the right section for an entirely different reason.

Under `others`, distinguish the placement specified in the plan from the reader’s observations in `in_text`. Read the note even if `found` is true, since a partial match counts. If `in_text` is missing, there’s no observation. The placement check covers absorbed and cited elements. For a `not_stated` entry, follow `by` to the element used instead.

#### Check what ran and what remains open

For a standalone run, consult `plan.json` and trace the events in `log.json`. Start with the last event. A pass has finished if that event is `end` and its status is anything other than `failed`. An earlier successful ending may predate an interruption.

In that final event, `kept` gives the reasons for retaining text and `open` lists outstanding problems. Check `not_done` even after success. If a provider’s safeguard stops every attempt at a reading or comparison, the command records the missed check and continues. Other repeated failures to return usable output can stop the run.

If a statement has no verdict, look for `not_done` inside its `comparison`. Without a skip notice there, the missing verdict itself counts as an open finding. An unchanged statement can keep an earlier verdict even if a repeat comparison was skipped.

A later check of the same item can clear a notice in `not_done`. To find earlier skips, look for `not done` events throughout `log.json`. Check the draft log separately for skipped sketch comparisons.

A standalone run may leave open findings for a further pass. A typesetting-only pass can trigger a new placement check. It doesn’t repeat the readings of the article or the mathematical comparisons, even if a repair changes the prose. A changed numbered statement may therefore be marked `not compared`, while a change to running text gets no such notice.

#### Review any changes made to finish a package

If a package run passes machine checks and typesetting but still has open findings, the package procedure can make a closing pass automatically. Read `decisions.md` and `report.md` in the package work folder.

Cleanup normally removes the paper and draft logs. Once they’re gone, you may have no way to reconstruct earlier skips that no longer appear in the current notices.

During the closing pass, an editor restates numbered claims that still differ from their declarations. Check the verdict on each revised statement. A further comparison can still find a difference, and it doesn’t cover any changes to the proof. For unsupported claims in the running text, the command requests deletions. Check what actually disappeared before relying on the result.

For a removal, the command looks for the quoted words throughout the abstract, the text outside statements and proofs, and displays referred to from outside their proofs. It ignores differences in whitespace.

If the paper log survives, look under `closed` in its final `end` event. Each `removed` entry means the quotation was absent from those passages at the removal step. Several findings can quote the same sentence. A formula can remain inside a proof after its last outside reference disappears.

Check the final manuscript for the claim itself and any argument that still needs it. A later edit can restore a passage. Deleting a claim alone triggers no further check of the surrounding prose.

If a LaTeX repair changes a section during this pass, the command requests another check of its running text. Any new finding appears under `closed` as `uncovered` without another repair. Even a successful run can leave such concerns for the user.

See [the operator’s paper guide](../operator/paper.md) for instructions on running the command and following up on the result.
