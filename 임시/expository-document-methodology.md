# Writing a long expository document with AI agents: a method that worked

## What this document is for

This records how a long expository document was written, how three rounds of revision made it worse, and how a fourth round fixed it. It is written so that the next document of this kind can be produced with the method that worked, without repeating the method that failed.

The case was a 20-chapter, roughly 300-page guided account of one autonomous do-math research run on the Erdős–Szekeres conjecture (`임시/happy-ending-20261217-document/`). Its reader is a mathematically literate non-specialist who reads in order. The working files of every stage are kept in `.skill-workspace/happy-ending-20261217-doc/`. The files named below as templates are there.

The user judged quality by their own reading together with an AI-text detector, SnapJudge. The detector's verdict is a proxy, not a goal. It agreed closely with what independent blind readers said, which is why it is reported here.

| Version | How it was made | Chapter text | Human-written windows (SnapJudge) |
|---|---|---|---|
| v0 | first draft by the main session | 283k characters | 65% |
| v1 | revised from the notes of two Opus readers and four fact-checkers | 492k | 77% |
| v2 | revised by GPT from the notes of two strict GPT readers | 622k | 75% |
| v3 | revised again in the same way | 757k | 69% |
| v4 | editorial rewrite, blind comparison, fact-check, finishing pass | 739k | 88% |

## The central lesson

**Reader notes are observations, not orders.** Rounds 2 and 3 were run under the rule that every difficulty a reader graded had to be answered by a change, with "every graded difficulty resolved" as the completion criterion. The readers checked every inference the way a referee does. Wherever the text gave the idea of a proof, they asked how the step was justified, and the revisers answered with the proof. Three things followed.

1. **Weight was lost.** Secondary results got complete proofs with all their cases, and boundary cases were verified inside the central arguments. The lines of attack grew from 205k to 373k characters. One section went from three paragraphs to several pages of case analysis. The main ideas became harder to find, and the document broke its own promise to give the ideas of proofs rather than the proofs.
2. **The register changed.** The added text read like a proof written for another mathematician: short imperative sentences ("Choose…", "Suppose…"), chains of "Thus", "Indeed", "Hence", the author's "we", questions as run-in headings, tables of coordinates for rechecking. Mean sentence length fell from 22 to 17.5 words.
3. **The notes never decreased.** There were 297 notes, then 341, then 364. They moved onto the material just added, because a proof given in outline invites the next "why".

The loop did not converge because its stopping rule rewarded growth. More reading rounds of the same kind would have made it worse.

## What the detector flags, and what it does not

The four reports were mapped onto the four versions section by section (scripts in `snapjudge/`: `parse.py`, `persection.py`; table in `snapjudge/persection.txt`). It flagged two kinds of text in every version:

- **Generic exposition.** General explanation of standard material that could stand in any textbook, stock transitions, and opening or closing sentences that announce, evaluate or stage a contrast ("With five points the situation changes", "The obstacle is concrete", "It would be easy to read X as Y, and that would be wrong").
- **Proof-register blocks.** These are the additions of rounds 2 and 3 described above.

It did not flag these:

- worked examples with actual numbers (the four-site example of Section 6.3 was clean in every version);
- exact statements with their names and standings;
- the account of who did what, when and with what result.

In the chapters about the run's history, rounds 2 and 3 had replaced rhetorical summary with specific facts, and there v3 was better than v1. So a later round can improve one kind of chapter while it damages another.

## The method

### 1. Establish facts and weight before writing

- Gather the sources into topic summaries ("dossiers"), one per thread, each citing the canon. Gather a chronicle of events in time order. Use one agent per dossier (`BRIEF_dossier.md`, `BRIEF_chronicle.md`).
- Write an agreement file (`AGREEMENT.md`) that holds:
  - what the user asked;
  - a compression statement of two or three sentences giving what the reader should be able to say at the end;
  - a weight declaration of heavy, light and omitted things;
  - for mathematics, a classification of each unit as standard, mechanical, new or crux.
- Write an audience file (`AUDIENCE.md`).
- Design the chapters top-down (`DESIGN.md`) so that each chapter needs only earlier ones.

### 2. Decide the proof policy and put it in Chapter 0

State in the document itself what gets a complete argument and what gets only its idea, and hold every later round to that promise. The rule that worked has three parts:

- Explain every object and statement exactly, with its standing.
- Give complete arguments only where the argument is itself what the reader must understand, or where later chapters build on it.
- For everything else, give the idea in a paragraph or a few (what is compared with what, what is counted, what would go wrong otherwise), and say once that it is an idea.

An outline may leave steps out. It may not assert a step that is false.

### 3. Draft

Draft chapter by chapter from the dossiers. A first draft written fast is too compressed (v0): terms are used before they are defined and results are summarised in sentences nobody can check. One round of unpacking from a careful reader fixes that, and that round helped (v0 → v1).

### 4. Read once, and fact-check once

- **One reading** by readers in reading order (`BRIEF_reader.md`). It grades each difficulty A (could not determine the meaning), B (had to stop and work it out) or C (small friction), quotes the phrase, and says what would have spared the reader.
- **One fact-check** against the sources (`BRIEF_factcheck.md`). Do this separately from the reading: readers cannot check facts, and fact-checkers are poor judges of prose.

### 5. Revise by judgment, not by note count

The revision brief must tell the reviser to sort every A or B note into one of these kinds, with its own remedy:

| The note shows | Remedy |
|---|---|
| a defect: false or missing a condition, a term before its definition, a word with two readings, a wrong pointer | repair it in the smallest way that keeps the passage whole |
| the reader wanted to verify a step where the text deliberately gives an idea | check that the idea is correct and marked as an idea; do **not** add the proof |
| the reader could not follow a central argument | rebuild the passage from the sources (order of steps, example, what the reader has at each point); do not attach explanation to the old passage |
| the difficulty came from a detail the chapter does not need | remove the detail |
| the reader slipped, or the next sentence answers it | leave the text |

Nobody counts how many notes were answered. Do not use "all notes resolved" as a completion criterion.

### 6. When rounds stop helping, rewrite editorially from all versions

If later rounds make the text longer without making it better, do not run another round of the same kind. Run an editorial rewrite. The brief for it was `EDITORIAL.md` (reuse it as a template). It gives each chapter writer:

- the evidence: the version history, the detector's reading per section, and three example sections printed side by side in their old and new versions (`snapjudge/sec.py <version> <section>`), including one where the later version was better;
- the purpose and the reader, and the weight of the chapter in the whole;
- the instruction to take the clearest version as the starting text for exposition and the later versions for corrections and factual passages, and to write each section as one piece rather than patching an old one;
- the prose standard below;
- what must hold: accuracy, standing tags, section numbers and the shared conventions;
- the deliverable: the chapter, plus a ledger with parts (a)–(e): main things; per-section sources and cuts; changed facts with support; notes judged to be defects; items for other chapters.

Use one writer per chapter, in parallel. Give each a short message with:

- the author's view of what the chapter's two or three main things are, stated so that the writer may disagree in the ledger;
- the sizes of the sections that had ballooned;
- the corrections that must survive;
- the dossiers and the earlier logs that apply.

Writers corrected the author's message several times. Ask for that.

### 7. Judge the result blind

Have the new text compared, section by section, with the earlier versions under shuffled labels (`blind/make.py`, `blind/BRIEF_blind.md`). Use three readers, five sections each, and choose sections across chapters and kinds (central argument, secondary result, history). Each reader:

- ranks the three texts and says why;
- lists every remaining fault of the best text;
- says what the lower-ranked texts do better;
- describes "across the sections" what the kinds of text have in common.

This step gave the only evidence before the user's own test (new version first in 14 of 15 sections), and it named the remaining faults precisely. Keep the label key private (`KEY_private.json`) and do not let readers open other files.

### 8. Fact-check the rewrite

A rewrite can drop corrections that earlier rounds established. That happened several times; one dropped correction even made a sentence false again. Fact-checkers (`BRIEF_verify4.md`) compare each rewritten chapter with:

- the sources;
- the previous version;
- the logs of corrections.

Each discrepancy is graded *wrong*, *unsupported* or *imprecise* and comes with its evidence and the smallest fix. Ask them specifically about statements of absence or extent ("no later attempt", "the largest effort"): these were often unsupported.

### 9. Finishing pass, then assemble

The finishing pass is one per chapter, following `BRIEF_polish.md`. It removes the faults the blind readers named (the list below) and applies the fact-checker's entries. It also makes the chapter agree with the others and restores good sentences of the earlier version that had been dropped. It may not lengthen the chapter, except by exact statements it restores.

Then:

- rebuild the glossary from the final chapters (`BRIEF_glossary4.md`);
- update the "after the snapshot" section from the live run;
- regenerate the appendices;
- run the mechanical checks;
- build the HTML and PDF;
- look at rendered pages.

## The prose standard that worked

These rules come from the user's preferences (`.claude/skills/write-for-reader/references/사용자_작문_선호.md`) and from what the blind readers praised and criticised.

- **Weight by structure.** Decide the two or three main things first. Develop them fully: what the object is, with an example; why the statement is not obvious; what makes it true; where it stops. Tell everything else briefly, and remove what supports nothing. Never say that something is important.
- **Sentence length follows content.** A reason, a condition and its consequence stay in one sentence, joined by words that state the relation. Do not cut an argument into a row of assertions, and do not open sentence after sentence with "Thus" or "Indeed". But a sentence that carries two conclusions, or three or four facts, is split. One statement to a sentence, one topic to a paragraph, and the first sentence of a paragraph says what it is about. The second half of this rule was the most frequent fault of the rewrite, and the finishing pass fixed it.
- **Actors and verbs.** The subject is the actor: the run, the attempt at revision 34, the proof, the reviewer. Prefer verbs to nouns made from verbs. Avoid the bare imperative of proofs, except in a worked example the reader follows step by step. Do not use "we".
- **Particulars over generalities.** Name the revision, the role, the numbers and the document's own running examples (continue them before inventing new ones), and recompute every number. Do not add data whose only use is rechecking.
- **Exact statements are never withheld.** If a definition or a statement matters for what follows, state it exactly, even if that costs a sentence. Never send the reader to sources they will not open ("the formula is in the records"). In the one section where the rewrite lost the blind comparison, this was the reason. What may be left out is a proof, and that is said once.
- **No framing sentences.** Remove sentences that announce ("The situation changes"), evaluate ("The gains are real and limited"), set up a reading in order to knock it down, or close with a maxim. Keep a transition when it states the actual relation between what was shown and what comes next.
- **Terms.** Define a term where it is first used and keep the same word for the same thing. Flag a second meaning where it starts and name the earlier section. Do not coin terms. Do not use one letter for two things in a section.
- **No closed lists by accident.** Do not present a list of cases as complete unless it is.

## How to run it without the problems met this time

- **Brief the author's own claims as claims.** Several of my per-chapter messages contained errors (which repairs belonged to which exploration, how many premises a chapter supplied, which statements a result rests on, a "proof by labels" that the source did not have). The writers caught most of them because the brief asked them to follow their own reading of the sources and to say so in the ledger. When an error is found, message every running agent that received it.
- **Keep a cross-chapter notes file** (`v4/CROSS.md`) and append to it from every ledger and log:
  - terms dropped, renamed or moved;
  - facts that other chapters must agree with;
  - pointers that must stay true;
  - the author's decisions that apply to all chapters (one word for one thing, such as "full" cups and caps, "box bound", "copy").

  Each later agent reads it, and the final consistency check is run against it.
- **Snapshot before every pass that edits in place.** Writers' output went to a separate folder (`v4/`), but the finishing pass edited in place. When a usage limit stopped 18 agents mid-pass, the pre-pass state survived only because a staging copy existed. Copy the files before launching (`v4_prepolish/`), and tell resumed agents to diff against that copy (`BRIEF_polish_resume.md`).
- **Usage limits.** About 60 heavy agents in a few hours exhausted the Fable limit. Expect it. Make each agent's work resumable from files, not from its conversation, and be ready to re-dispatch on another model (Opus did the finishing pass, the fact-checks and the blind comparison).
- **Launch per-chapter steps as their inputs arrive.** Start each chapter's finishing pass as soon as its fact-check report exists; there is no need to wait for all of them.
- **Mechanical checks after every assembly.** Each check is a script in `v4/` or `calc/`:
  - cross-references: every "Section x.y" points to an existing section (`v4/xref.py`);
  - glossary section column;
  - every library name exists and every tag agrees with the standing (`calc/check_tags.py <dir>`). Its cache goes stale as the run moves on, so verify flagged names with a live `view`;
  - formula rendering in the build;
  - sentence statistics (`v4/stats.py`), as a sanity check only.
- **Live sources move.** The run published 18 more revisions while the document was being written. Pin the snapshot and keep every standing at the snapshot. Report later changes in one section with its own time of currency, and refresh that section at the final build.
- **Clean up.** Agents leave scratch files and copies, sometimes in shared folders. Check the delivery folder before the build.

## Measuring

- Use the user's detector, if they use one, only as a coarse signal; I cannot run an external service on the user's document myself. Map its reports onto the versions by section: that tells where the prose turned generic, which matters more than the overall share.
- The blind comparison is the measurement the method can run itself. Rankings plus "remaining faults of the best text" gave both a verdict and the next pass's work list.
- Sentence statistics (mean length, share of sentences of 30 and of 40 words or more, Thus-openers, "we") help to spot a register shift. They do not judge quality. v1 and v4 have similar numbers; v3 did not.

## What I would do differently from the start

- Write the proof policy into the agreement and into Chapter 0 before drafting, and hold every round to it.
- Run one careful reading after the draft, then one fact-check. Then do the editorial rewrite directly, with blind comparison and a finishing pass, instead of further note-answering rounds.
- Give revisers the five-way triage of notes from the first round on.
- Snapshot before every in-place pass, and keep the cross-chapter notes file from the first round on.
