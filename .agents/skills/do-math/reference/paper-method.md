# How the paper is written

## What you are confirming

The paper will give a mathematician enough information to understand the result, check the argument and cite its statements. It will present the mathematics in English, with a proof the reader can follow on the page. A separate file, `correspondence.json`, will let you trace each numbered statement to the research behind it.

Before your first paper, review this method with the operator. Once you confirm it, the command can run without stopping for editorial decisions. You decide who signs the paper. The method fixes the readership, scope and conventions for the sessions that plan, write and check it. The writers decide how best to explain this particular argument within those conventions.

One session plans the whole article. From that plan and the mathematical records, the command prepares a **brief** for each section. A writer produces the introduction and abstract together. Other writers can then work in parallel because they share the same plan for definitions, notation, statements, proofs and references.

A standalone paper can go straight from planning to writing. A publication package also includes a Lean library containing the formal mathematics. The package team drafts the claims first so it can address gaps before it fixes the library in its final form.

## The reader

Write for a mathematician working in the area of the main result or a neighbouring field, at doctoral level or above. Assume familiarity with graduate textbooks in the area and experience reading proofs. Introduce or cite a more specialised notion at its first use, even if it is familiar to everyone who has worked on this problem.

The reader has the paper and the public literature. They cannot consult the research files or ask the authors what they meant. They may decide whether to read on from the introduction alone, or encounter the abstract separately. Someone following a reference straight to a theorem needs to know exactly what it assumes and concludes, there on the page.

A reader checking a proof has time to read in several sittings, turn back and search the text. They will stop at a step they cannot justify from what they know and what the paper has established.

## Where the paper comes from

A research **instance** holds the work on one problem, including the settings that specify its permitted axioms. The **root** is the proposition that started the research, fixed in words and in Lean. The **canon** is the shared mathematical library. Each public Lean declaration and its written record form an **element**. The declaration gives a definition or a theorem. The record explains the mathematics in words and may include a proof, a short name, or an account of the literature and how much of it the researchers read.

Paper production requires a formal proof settling the root or its negation. The settling proof has been accepted and its premises in the canon are settled. Lean checks the proof subject to the permitted axioms, including through the declarations it uses. The materials list the axioms used by that proof and those the instance allows. For a refutation, the result to state is the negation of the root.

Usually the settling declaration supplies the main theorem. A run can instead centre the paper on another settled, formal theorem. For example, the argument may prove a stronger theorem that explains why the root holds. **State both results in this case.** Give the settling declaration its own number even if the proof takes only a line. Check the connection before claiming that one result follows from the other. The standalone command checks the standing of the selected theorem but does not require the settling proof to use it. Explain the relationship the evidence supports.

The **materials** follow the declarations mentioned in the statements and used in the proofs of the main and settling results. A draft can bring in additional declarations, as the section "The draft that comes before the paper" explains. For a theorem credited to a source, the paper cites the source, so the materials omit dependencies needed only for the library's proof of that theorem. The order in the materials puts dependencies first. Group the exposition by mathematical idea.

Use the root's wording to fix conventions. The account of the problem as a whole can help explain the strategy, but it can predate the solution. Check it against the current elements. The bibliography and this account may range beyond the selected argument. Omit unrelated discoveries, open questions and the history of the investigation. Leave out accounts of alternative approaches, whether they succeeded or were abandoned.

A proof can name a declaration whose own argument was held back in review, even though another proof settled the same statement. Read the standing and any review reason in the element's full record. The presence of an element in the materials does not establish that its particular proof was accepted or formal. That record can name another proof even when the materials omit the other proof’s record. When a record lacks a proof in words or its argument was not accepted, reconstruct and check the argument step by step before using it. Neither a verdict on another proof nor an appeal to formal verification fills a gap in a written proof.

## The components of the paper

The **title** names the object and result as precisely as space permits. Leave the method of obtaining the result to the paper.

The **abstract** states the main result in one paragraph, using as little notation as possible. It must make sense on its own, without citations or references to any section, statement or formula. It can present part of the theorem, provided every case it claims is proved. For example, “for every nonnegative integer” includes zero even when the theorem begins at one.

Build the **introduction** in this order.

1. Define the objects of the problem and pose the question in terms a reader from a neighbouring field can follow.
2. State the main theorem with all its hypotheses. If another declaration settles the root, explain the relationship and tell the reader where to find that statement.
3. Place the result in relation to earlier work to the extent the records allow. Omit that discussion if the materials give no basis for it.
4. Outline the strategy, identify the difficulty and explain the idea that overcomes it. Draw on the main result's record, the explanations of the results its proof uses directly and the account of the problem. A short guide to the sections may follow if the argument is long enough to need one.

Use a separate section of **preliminaries** when it helps to collect notation, definitions and cited results that the proofs will need. In a short paper they may fit naturally where they first occur.

Begin each section of the **body** by saying what it establishes and where the argument will use it. Develop the results and proofs that lead to the main theorem. The **references** list only the works actually cited. Leave out acknowledgements. The command supplies the author line when names are provided.

## Which elements receive a number

A number helps readers find a statement they will need again. Start with the weight in the record. A `unit` is a result or object someone explaining the structure of the proof would name. Give it a number by default. A `step` is a move or an auxiliary notion within an argument. Usually the proof can present it where it is used.

Number the main result as a theorem. If the settling result is separate, make it a corollary when it follows in a few lines from the main theorem and a theorem otherwise. For other results, consider what readers will cite. A result of comparable importance may be a theorem. A proposition is worth citing in its own right, a lemma helps prove something else, and a corollary follows readily from a result already stated. Number a definition when later passages need to refer to it by number. Otherwise introduce it in the text.

When the plan **absorbs** a step into a proof, give its argument at the point of use. A routine verification may take a clause. A step that carries an idea needs its full argument even if it has no number. If several proofs need the same step, or proving it in place would obscure the larger argument, consider making it a lemma. A unit can also be introduced in the text, cited there or represented by another element. For every departure from the recorded weight, explain the choice in the plan.

Each numbered statement represents exactly one element. Keep distinct results separate. Only the plan assigns numbers, including when the session authorised to revise the structure changes the plan.

## The order

State the main theorem in the introduction before any other theorem, proposition, lemma or corollary. Define the objects it mentions first. State each result before a proof uses it. Arrange related steps together and keep a lemma close to the argument that needs it.

Usually a proof follows its statement immediately. Give the proof of the main theorem at the end of the argument, once its ingredients are available. Only consequences drawn from it follow that proof. If another proof must also be deferred, the plan names its later section. When the paper fits in one section, the same rule about dependence applies.

## What holds the sections together

The plan sets the notation for **every object shared by sections**. Include auxiliary quantities and conditions that appear only in the explanations or proofs. For example, if two proofs use the same normalised sum, record its symbol, the factor used to normalise it and the range of summation. A symbol alone lets two writers use the same letter for different sums.

Give a shared object one entry, naming all the definitions that describe it. If it has no symbol, give its name in words. The command checks for shared definitions it can identify from the materials. Only the planner can recognise an object that several records introduce in passing. Leave purely local choices to the writer. If the plan assigns a definition to several sections, the first defines it before use. Later sections use the agreed notation and can refer back to that section.

Refer across sections only to a section, a numbered statement or a formula shared through the plan. The first section that needs a shared display writes it once with the agreed label. Later sections use `\eqref`. The plan identifies the element that states the formula. An equation, subsection or remark that happens to appear in a finished part can still change during repair. Its local label gives other writers no assurance that the reference will survive.

## What of the canon the paper leaves out

Several declarations can do the work of one mathematical statement. When one element replaces another, mark the omitted one `not_stated` in the plan and explain which element takes its place and why. An absorbed or cited element still appears in the paper and needs no replacement.

- A superseded statement may survive as a consequence of its replacement. Use the replacement and explain how it yields the case needed here if that is not immediate.
- Follow the proof used by the selected argument. If different declarations of the same statement reach the materials, present the statement once and give one proof. Check the standing of that proof before using the argument in its record.
- Two definitions may describe the same object. Choose the one that fits the problem in words and translate the other statements consistently. An agreement that merely reconciles two representations in Lean need not appear. A recursion and a closed formula can describe the same object in mathematically different ways. Their equivalence is then a result worth stating or proving in the course of the argument.

## Every numbered statement says what its element says

Start with the statement in the record. Preserve the objects, hypotheses, order of quantifiers, ranges and conclusion exactly. Check the Lean statement where the record is missing or the two disagree. The Lean declaration determines what the paper may claim. A comparison should report a disagreement in the record even if the manuscript is correct.

Adopt the paper's notation and mathematical conventions wherever they preserve meaning. When changing from zero-based to one-based indices, translate the endpoints as well as the summand. When replacing subtraction of natural numbers in Lean by ordinary subtraction, check the case where the second term exceeds the first. Check normalisations, empty cases and values outside the ordinary domain of a function. If translation would change the claim, retain the original convention and explain it.

Put every hypothesis in the statement itself. A reader arriving through a reference can be expected to look up notation, but can easily miss an assumption stated only at the head of the section. For the settling declaration also check the root in words when supplied, with the correct sign for a proof or a refutation. If another theorem is the main result, apply this extra check to the settling statement alone.

## What the running text asserts

The **running text** includes the abstract and the passages outside numbered statements and proofs, including examples and remarks. It can introduce a lemma, draw a consequence or tell the reader what a bound gives in a special case. Readers can rely on these claims just as they rely on numbered statements.

For each mathematical assertion about the objects of the paper beyond textbook knowledge, find **one element** that states it or a stronger result. A special case or a weaker bound can be covered this way. A consequence requiring two results together has no such support unless a single element also states it. Even an immediate argument joining the two does not qualify. Check endpoints, strict inequalities and claims of optimality with particular care.

Explanations of the paper's organisation, definitions, notation, reasons for choosing a definition and accounts of where a hypothesis enters the proof are welcome. They need no separate result. The reader can also use textbook facts with an ordinary indication of the fact involved. For example, readers can use the triangle inequality without a separate element. If applying it requires a new bound on a quantity defined in the paper, give that argument inside the proof that needs it or find an element supporting the bound in the running text.

A computation used in one proof belongs **inside that proof**. There it can establish an intermediate fact as part of the argument. Before the lemma, the same calculation would present that fact as a result of the paper. Likewise, when another passage refers to a display inside a proof, that display now serves as a result and needs support from one element.

If two proofs need the same derivation, state the shared fact once as a numbered result when an element supplies it. If none does, request it at the draft stage where possible. If it is still missing when writing begins, each proof must carry out the derivation for itself. Leave unsupported consequences out of the running text.

## Results from the literature

A record that names a source for the result calls for a citation in place of a proof, even when the library has its own proof. State the result in the form of its element. Give the attribution and the precise location the record supplies. If the plan cites it in running text, say there what the result is and where to find it. A work posing the problem can give useful background without supplying the answer.

A general theorem can yield a result by **specialisation** without stating that result in the form the library uses. When the brief gives such a theorem, cite it at the given place, specify the data to substitute, verify the hypotheses and carry out the remaining argument. This is the proof of the particular result. Keep the statement in its particular form. Apply the same reasoning to a step absorbed into a longer proof.

Use only the bibliography supplied with the materials. Limit each attribution to what the record supports. Reading an abstract, locating a statement and checking a proof establish different things. A remark about one quantity cannot support a citation to a theorem about another. Describe the reach of earlier work only within the documented reading. Make no claim of novelty.

A prepared draft can also carry quotations from the sources alongside the record sentences they support. When these are supplied for comparison, check each positive attribution against a quotation from that work at the stated location, or anywhere in the work if no location is given. For a claim that a work omits something, look for the same observation in a supplied record sentence for that work. Silence in a quotation cannot establish an omission. A single sentence can require separate checks of the attribution and the mathematics.

## The draft that comes before the paper

A draft tests what the exposition will need while there is still time to change the library. It contains the plan and a sketch of each section. A sketch gives the proposed numbered statements, displays used as results and requests for missing support, called **gaps**. It contains no expository prose or abstract. Work through the argument far enough to see what each proof will have to use.

A gap can be a sharper estimate needed by a later argument, a fact shared by two proofs or a request for just the two parts of a four-part lemma that the paper uses. State exactly what is wanted, what the library has and why the distinction matters. Reserve requests for results the paper would actually use. A draft can also identify results worth looking up for a citation. Until a source is established, plan to prove them.

An independent session compares each sketched statement and each formula tied to an element with that element’s statement in the record. The Lean declaration decides if the words are missing or disagree. The comparison receives the sketcher’s declared gap alongside the proposed statement. If the texts differ, the request stands. If they agree, the request disappears. For a difference without a declared gap the comparison supplies the corrected text. If the sketch simply selects intact parts of a composite result, keep the selection as a gap. A formula with no matching element already carries a request. A skipped comparison leaves the sketch as submitted.

`--draft` stops at this point. In a package, further sessions check sources, try to prove requested results and compare affected texts with the resulting library. They may retain, rewrite or cut a text before the library is frozen. At the freeze, the package writes the draft title into the project metadata in the Lean library. Later paper sessions must keep that title.

A prepared draft names the declaration that met a request in `closed_by`. A cut alone does not close a gap. The command includes the named declaration and its dependencies if the declaration still exists and is a definition or a theorem with its own settled formal proof.

`--from-draft` adapts the plan to the current materials and calls for a plan repair if the adapted plan fails its checks. The option alone neither resolves gaps nor guarantees a frozen library. Keep the supported drafted statements and formulas in the form supplied, adjusting wording only to fit the sentence. Check them against their current elements. If a draft still asks for more than the materials provide, the current elements govern. Never present a request as an established result.

## The implementation does not show

A reader should be able to check the argument using the paper and the cited literature. Keep the formal verification and the history of the work in the accompanying files. The article makes no mention of Lean, Mathlib, proof assistants, formal verification, sessions or the bookkeeping of the research. This applies to titles, keywords, comments and labels as well as visible prose.

If the proof depends on a computation, explain what you compute, how you obtain the result and why it suffices. Do not name or describe the software used to compute or verify results or say where the software or its output is kept.

Use mathematical names, starting with the short names in the records. Explain how a lemma enters the proof. Omit accounts of which library declarations implement it. A step of an induction is ordinary mathematical language. A record's weight of `step` belongs only in the planning materials.

## The manner of writing

Write for the audience in the section "The reader". A mathematician can verify each inequality in a long calculation and still miss the reason for making the estimate. Before the lemma, say what problem it solves. Where a choice of definition matters, explain what it makes possible. Show where a hypothesis is used. Give readers the information they need to judge the argument for themselves.

Let the structure of the proof determine how much space each step deserves. Identify where the argument could fail, explain what makes that point difficult and why the proposed idea should help, then give the argument in full. If the difficult step is applying a standard theorem, name the theorem briefly and spend the space checking its hypotheses here. A routine verification can be brief and described as routine. Reserve “clearly” or “it is easy to see” for a step that really is immediate for this reader.

Develop one thought in each paragraph and show how it leads to the next. Use natural sentences long enough to explain the connection. Omit flourishes, staged surprises and announcements of importance. Where the materials support a small example that makes the idea easier to grasp, give it near the first use, in the text or in a remark. Make clear what it illustrates. A useful way to divide the argument need not be the only one.

### Opening a proof

Begin the `proof` environment with a mathematical step. Introduce needed notation, make a reduction, state the first claim or begin an induction. For example, “We prove the bound by induction on $n$” starts an argument. A list of the steps to come belongs outside the proof.

A proof shorter than about two pages, roughly 6,000 source characters, has no separate overview. A longer proof with distinct stages may have up to three sentences of overview in the present or future tense. Put them at the end of the paragraph before the statement, or immediately before a deferred proof. Refer to no equation inside the proof from that overview. Keep the argument independent of the overview so it never needs to refer back to “the second step announced above”. The introduction still outlines the argument of the paper as a whole.

### Sentences and formulas

Use “we” and the present tense. Introduce each symbol before or at first use and keep its meaning throughout. Use one name and notation per object. Write quantifiers in words in running text. Integrate formulas into sentences, including punctuation. Begin sentences with words and put words between formulas. Refer to a statement by its kind and number and number a display only when it is referenced.

## Learning from published papers

The collection contains research articles from refereed journals, in different fields and at different lengths. Use them to study the choices mathematicians make on the page. The materials supply the mathematics and the starting point for the wording of statements. Do not copy or paraphrase sentences from the examples or borrow their mathematics. Where an example differs from this method, follow the method.

The planner chooses six papers, weighing subject and length. A related subject gives useful models of vocabulary and argument. A paper of a similar length shows how much structure the exposition needs. Read each chosen paper in full, from title to references, before planning. Choose two of the six for each section according to what that section has to accomplish.

Compare corresponding passages closely. How does a title identify the result? How much does the abstract leave to the introduction? Where does the reader first encounter the main theorem, earlier work and the proof strategy? Look at the sentences around a definition or a theorem, how a proof starts and ends, the words between displays and the transitions between sections. Follow other questions suggested by the articles themselves. Distinguish a practice shared by most of the papers from a habit peculiar to one author.

In `study.md` describe the common practices component by component. Include a passage exactly as written when it shows more than a description can. Explain differences between kinds of sections, for instance between a long calculation and the final proof. Writers see only two of the papers in full, so they rely on this account for the other four.

Section writers read the study and both assigned papers in full before writing. When repairing prose, read the study and the papers for each section being rewritten if supplied. A purely typographical correction may need just a look at how a similar formula is set. A repair in a typesetting-only run works from the manuscript and records without the collection.

## The LaTeX of a part

A **part** is the body of a section after its heading, or the text inside the abstract environment. The command joins these parts into one `amsart` manuscript. It supplies the preamble, `amssymb` and `url`, the environments, the front matter, section headings and bibliography commands. The class provides `amsmath` and `proof`. Leave these arrangements to the command. Use no new macros, packages or environments. Write ASCII source with TeX commands for accents.

The title comes from the plan. The command uses the short title for the running head if given, otherwise the full title. A head that would crowd the page number is omitted. Authors, addresses, email addresses and MSC 2020 codes appear when supplied. The plan provides the keywords. The command encloses the abstract and adds `\maketitle`. When the paper cites a work, BibTeX draws the list of cited works from `references.bib`.

### Statements and references

- Use `theorem`, `proposition`, `lemma`, `corollary` and `definition` in the order, sections and kinds assigned in the plan. They share a counter within each section. Put the plan's `\label` immediately after the opening, including any optional argument. Use `enumerate` for a statement with several parts. A `remark` is unnumbered and belongs to the running text.
- For a local proof, put `\begin{proof}` immediately after the statement ends, with no intervening text. Put commentary before the statement or after the proof. Open a deferred proof with a heading such as `\begin{proof}[Proof of Theorem~\ref{thm:main}]`. If a proof ends in a display, place the end mark with `\qedhere`.
- A numbered result taken directly from the literature opens, for example, with `\begin{theorem}[{\cite[Theorem 2.1]{key}}]\label{thm:bound}` and has no proof. For other citations likewise give the location in `\cite[Theorem 2.1]{key}` when supplied.
- Use `Theorem~\ref{thm:main}` for a statement, `Section~\ref{sec:tilt}` for a section and `\eqref{eq:tilt-bound}` for a formula. The command owns `sec:<id>`. Start local equation and subsection labels with `eq:<id>-` and `subsec:<id>-`. Use the section id from the plan and name the mathematics in the rest of the label.

### Setting formulas

For an unreferenced display use `\[ ... \]` or a starred environment such as `align*`. For a referenced display use `equation` or `align` with a label. Use `\notag` for lines of an alignment that need no reference. Equation numbers run by section.

Allow room for the number at the left. Of a line about 360 points wide, roughly 300 remain for a numbered formula. Break a long display yourself with `multline` or `align`, starred as appropriate. To keep one number and label over several lines, use `multline` on its own or put `split` inside `equation`.

Write simple inline fractions with a slash, as in `$1/(k+1)$`. Display built-up fractions, binomial coefficients, sums and products with limits, and formulas longer than about a third of a line. They can disrupt line spacing or break awkwardly in a paragraph.

Set a defined term in `\emph` at its definition and use `\text` for words inside formulas. A named operator takes an argument, as in `\operatorname{wt}(p)`. For a quantity with a multi-letter name that stands alone use `\mathrm{Sur}` so that TeX spaces adjacent signs correctly. Leave fonts and spacing to the class.

## Reading the manuscript beside real papers

The command assigns a separate session to compare the manuscript with four published articles outside the set chosen for writing. The following instructions go to that reader.

Read each article from title to references, then read the whole manuscript. Compare corresponding passages from the titles and abstracts through the final proofs and references. Consider how a section opens, how a theorem is introduced, how much explanation comes between displays and how the author moves to the next idea. Compare the papers as wholes too, including the proportions of their parts, paragraph lengths and how much they leave to the reader.

Report a difference that a mathematician would notice in the structure, wording or flow. The manuscript might omit something its readers expect, add something unusual or explain a familiar step much more laboriously. Allow for differences of subject and length. When the papers differ among themselves, a manuscript that follows any one of their practices falls within that range.

For each departure, locate and quote the manuscript exactly. For an omission, identify where the missing material would go. Give exact passages from at least two different articles showing how they handle the corresponding point. They can illustrate different solutions if the manuscript follows neither. Explain the difference and what a reader would expect there. Also describe the similarities you found, even if you report no departures.

Leave some decisions out of the comparison. The command supplies the author line and subject classification only when given. The manuscript deliberately omits acknowledgements, open problems, accounts of alternative approaches, claims of novelty and information about software used to compute or verify results or where such software and its output are kept.

## What each session works from

The planning session reads a digest of the materials and the collection catalogue. The digest includes the root, the account of the problem, the full records of the main and settling results and a summary of every element. For questions that turn on how a result was proved or explained, the planner can open the individual record.

Each section's brief includes the outline, section order, shared notation, numbered statements and assignments for that section. It includes full records for the section's work and summaries for dependencies elsewhere. The brief supplies extra detail where a step must be reproduced locally or another element stands in for one that the paper omits. The introduction also draws on full records of direct dependencies of the main proof. Writers can open any element's record.

Writers after the introduction receive the introduction and abstract and can consult other finished parts. The plan governs what they can count on from other sections. The writer of a section based on a draft also sees the relevant surviving texts and any supplied specialisations.

Readers who assess the manuscript on its own get the LaTeX source, bibliography and description of the intended reader. They have no plan, brief, research records or model articles. A separate comparison with published papers uses four articles outside the chosen six. Sessions checking statements and running text receive the relevant criteria and mathematical records. These assignments ask different questions.

## What is checked after writing

The following describes a normal run. Checks can be interrupted or skipped. Read the results for the actual manuscript before relying on them.

### Assembly and repair

The command checks the planned statements, their order and labels, signs of a proof in the assigned place, required citations and shared labels. It checks references against labels and citation keys against the bibliography. It also checks for non-ASCII source, disallowed commands, recognisable library names and references or citations in the abstract. These checks recognise particular LaTeX forms. They cannot establish that a label identifies the intended formula or that a proof works.

When TeX is available the command typesets the paper and looks for lines over five points too wide. A second typesetting looks for displays that have too little room even when the ordinary log is quiet. If that measurement fails it contributes no findings. A wide line can survive in a finished PDF, especially in a heading or bibliography that a repair of the parts cannot change.

Each time the command sends a manuscript through the ordinary machine checks and typesetting, it allows up to three repair rounds for that submission. After an editorial change a new submission gets its own allowance. A check after undoing changes can run without further repairs. Sessions repair individual sections in parallel, with the abstract assigned to the introduction. A session working on the resulting manuscript handles problems that span sections and TeX errors whose cause can lie elsewhere. Ordinary repairs keep the plan. A failure that persists can end production before the remaining checks run.

### Readings and comparisons

1. **Reading the paper on its own.** A fresh reader describes the result and argument and reports where the exposition fails. In a series of up to three readings, a report with no findings ends the series. When the first or second reading finds problems, a whole-paper repair session also compares the reader's understanding with the research after the section repairs. Findings from the third reading go to a narrow repair.
2. **Reading beside published papers.** Each session compares the manuscript with four articles. The command cycles through the available articles for at most eight rounds, stopping after two successive completed readings without a departure. A skipped round uses one of the eight chances but neither counts towards nor breaks that pair. Departures in rounds one through seven go to ordinary repair. If round eight reports departures, a narrow repair addresses those findings. Otherwise, the findings that prompted the last ordinary repair remain for resolution unless two completed readings have confirmed that repair. An ordinary rewrite triggers another series of readings of the manuscript on its own.
3. **Comparing numbered statements.** Independent sessions compare the statements in each section with the corresponding elements, including citation details for results taken directly from the literature. A difference can go to repair, followed by another reading if a part changed, then a second comparison. Remaining differences stay open.
4. **Resolving findings from the readings.** A session can now change the structure, labels, notation or titles to address remaining reading problems. It must update the plan to match and respect any fixed title. A reason for keeping the text goes to the user. If the revised manuscript still fails the machine checks or typesetting after repairs, the command restores the previous plan and parts and records why. Otherwise a change to the parts triggers another series of readings of the manuscript on its own. Remaining reading findings go to the user with their reasons.
5. **Checking the running text.** First the command seeks a comparison for numbered statements without a current verdict. A change to the plan's notation invalidates all prior statement verdicts. Then sessions check the running text, including the abstract and displays used outside their proofs. They also compare attributions when the draft supplies a nonempty list of source passages. Without it no such comparison takes place. A narrow repair may remove or reword an unsupported claim or move a derivation unchanged into the proof that alone needs it. The command checks the running text of changed sections once more. An attribution and a mathematical claim in the same sentence can still have different findings and reasons for remaining open.
6. **Locating unnumbered material.** The plan gives the original locations of absorbed and cited elements. There is no separate placement check at first writing. If the parts or the plan’s treatment of unnumbered elements change, a reader looks for those elements in the revised text. The command records the results without repairing the paper for them. A later pass repeats the check only if the parts or that treatment change again.

A **narrow repair** addresses only the named passages and changes needed to answer the findings. Instead of commissioning a full reading for that repair, the command asks a reader to compare the old and new passages in context. The reader judges soundness separately from whether the changes answer the finding. An unsound change is undone together with changes linked through the same findings. A sound change can stay even if the finding remains unanswered. If the changed passages go unread because the check was skipped, the changes stay without that judgment.

### Reading the result

Read the manuscript with `plan.json`, `correspondence.json` and the final `end` event in `log.json`. For an independent check, choose a numbered statement, look it up by label and compare `paper_statement`, `record_statement` and `lean_statement` under the manuscript's definitions. The record can lack a statement in words. The comparison reports `same`, `differs` or `not compared` for the current statement text. A `record_disagreement` concerns the record and can coexist with `same`. A verdict on wording does not certify the written proof.

The `cited` field identifies a source used in place of a proof. For a numbered result proved by specialisation, look for `instance_of`. Check the actual application in the proof. Under `others` distinguish the plan's placement from a reader's observations in `in_text`. Read the note even when `found` is true, since a partial match counts. A missing `in_text` supplies no observation.

In the final `end` event, read `kept` for findings answered with reasons and `open` for problems still outstanding. Check `not_done` even after success. If a provider’s safeguard stops every attempt at a reading or comparison, the command records the missed check there and continues. A statement can then be marked `not compared` without an open finding. Other repeated failures to return usable output can stop the run.

A later check of the same item can replace a notice in `not_done`. To find earlier skips, look for `not done` events throughout `log.json`. Check the draft log separately for skipped sketch comparisons.

A standalone run can leave open findings for a further pass. A typesetting-only pass does not repeat the readings or mathematical comparisons, even if a repair changes prose. A changed numbered statement can therefore be marked `not compared`, while a change to running text gets no such notice. In a package the command can restate differing statements and delete unsupported passages. If the paper run’s log is still available, inspect `closed` in its final `end` event. Read the package’s `decisions.md` and `report.md` for what was removed, what still differs and which checks were missed. Completion alone cannot establish that every claim was checked or that every concern was resolved. See [the operator’s paper guide](../operator/paper.md) for running the command and following up on the result.
