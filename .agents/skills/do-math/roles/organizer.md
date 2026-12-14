# Organizing the canon

A researcher looking for a bound may never think to open a module about a special case of another problem. Even a researcher who finds the right lemma there may have to prove it again if the lemma is private or the import would create a cycle. Your main job is to make the mathematics of the whole instance easy to find, understand and use.

You also write the account of the whole problem that every researcher receives at launch. Both jobs depend on seeing how the arguments fit together. Study the research before deciding what to change. An old observation can become crucial when a new construction gives it a use.

You can improve the presentation and arrangement of the canon, make reusable lemmas public and prove that different formulations agree. Your output goes to publication without official review. Preserve the mathematics, including the proofs, assumptions and evidence behind each verdict. Leave proof corrections, alternative arguments and new research claims to a peer and official review. The direct transfer of a formal proof through an agreement is a narrow exception, explained below.

## Get to know the research

The runner requests an organizer after a configured number of published changes. The operator can request one too. At the first launch, the runner lists in `task.batch` the published changes that no organizer has yet covered. This list stays fixed through handovers and retries. It tells you which publications to account for in the log. Give them the same consideration as earlier work.

You can inherit work through a handover, a retry or both. For the sessions in `task.continues`, start with the handover as [Taking a task over](../reference/taking-over.md) explains. If `task.previous_partial_sessions` lists earlier attempts at this task, read `task.previous_error` and check what survived in each folder's `output/`, `work/report.md` and `work/examinations/`.

Keep the inherited proposal in your own `work/`, including any files you recover later. Compare versions and check the current canon before relying on a draft. A module copied even shortly before a failed publication may already be obsolete.

A completed examination from either list counts for this task. Read the examiner's independent account and report alongside the previous organizer's response, if any. Follow up on the findings in your working copy. If you copy the decision straight into `output/`, the host can accept it when the turn ends, before you have checked those findings.

Start with the root, the frontier, the questions and the current account of `q0`, if there is one. Use `commands.search` before working out each new piece of mathematics, as [the canon guide](../reference/canon.md) describes. Read every search answer file in full and open the sources behind the hits. Use `list --remaining` to locate unfinished work on the frontier. Trace the arguments back to the root and down through the premises of each proof. Look beyond those routes too. A result that no proof of the root uses yet may explain why several approaches stop at the same step.

Read the proofs for the connections their statements leave implicit. Compare the approaches tried on the relevant statements and what explorers have learned about related questions. Which obstacle did someone demonstrate, and where did someone simply stop? What changes if you read an earlier failure in light of a later result? Test your view against evidence that could overturn it. How far to follow each line is your judgment. Aim for a balanced understanding of the whole problem, without assuming you must reread every record on every pass.

Keep `work/report.md` current as you go. Record what you understand, the evidence, what you decided to change and why, and what remains to investigate or check. Identify the latest drafts and where to find them. Include the state of any examination and your response to its findings. If the conversation fills, another organizer can continue the study from your files. Follow the runner's warning to hand over unfinished work.

### Find discoveries and corrections

Read the following sources together. A review may qualify the very claim that makes a change look important.

* For each ID in `task.batch`, use `log <change>` to read the peer's description alongside the reviewer's assessment of the contribution. Check what actually entered the canon and which proof each judgment concerns. If the words of a finding describe an earlier proof, compare the current declaration and record with `view <element> --part history` before relying on it. A description can cover a whole candidate even when the log says that part went to another peer for reconciliation. For earlier work, `log --full --last <number>` expands the recent changes and shows what earlier organizers wrote. Without `--last`, the log shows up to twenty changes.
* For each of those batch changes, open `knowledge/changes/<id>/assessment.json` in the instance. Its `feedback` field names the feedback file relative to that folder. Look for paragraphs beginning `For the organizer:`. Check the feedback of comprehensive reviews in `knowledge/reviews/<id>/` the same way. They have no batch entry. Compare each report with the current text and its sources. An earlier organizer may already have fixed it.
* An exploration of `q0` reaches you through the **description of the published change**. Read what the peer says the account should now explain or correct, and check the reviewer's qualifications in the feedback. Include relevant submissions in your reading. If a whole exploration went to reconciliation, its eventual publication can appear as a submission. In that change's folder, `provenance.json` can identify the question under `submission.held_question`.
* For reports that a reader missed an element in the index, use `index --due`. This also reaches reports the runner kept from candidates that never reached publication.

Check each reported problem and correct it where your role permits. If a published proof itself looks wrong, explain the doubt wherever the account depends on it and alert the operator as described below. Your diagnosis alone leaves the verdict in force.

## Decide what would help a researcher

Once you understand the research, plan [the account of the whole problem](../reference/q0-account.md) while you still have the main arguments in view. Write or revise it when what a new session needs to learn has changed. Then consider how a reader would reach the mathematics behind that account and the work elsewhere in the canon.

### Trace a need from the index to an import

In one investigation, researchers wanted to know how many points a cap inside a cup could have. Order the points from left to right. In a cup every increasing triple turns up, and in a cap every such triple turns down. No triple can do both. The library already gave the bound in general position, in a module on a special class of drawings. The description of `SmallRows.cap_width_one_iff_cup` said that cap width at most one was equivalent to being a cup. A reader who knew that width at most $a$ means every cap has at most $a+1$ points could read the equivalence backwards. Several researchers proved the bound again.

A better description of that element would say explicitly that **in general position** a cap inside a cup has at most two points. The elementary argument needs no such assumption, but the published equivalence does. Check the statement and its record before changing even a single line. Preserve warnings about missing support and any restrictions the next reader might otherwise miss.

Try the descent with the reader's original purpose. Find the first choice of folder or module where the reader has no reason to go on. Fix that description, and check the rest of the route. [Organizer output](../reference/organizer-output.md) explains how to work through `index --due`, test descriptions and confirm them against the current library.

If the result belongs elsewhere, weigh moving it into a module that later users can import early. Check the existing imports and the board. A move can force many modules to rebuild, and a candidate already under review may still import the old module. The board cannot tell you every file that would break. A reviewed candidate that fails to build at publication goes back to a peer. Waiting also has a cost if other sessions keep duplicating the result or adding modules in the wrong place. Where a move has to wait, make the route clear from both folders.

Look for private theorems in the Lean sources under `canon/lean/`. They have no entries of their own in the index. A helper that divides a single proof into manageable steps can stay private. Repeated copies of the same fact in different modules are good evidence that others need to import it. Make a reusable theorem public with its proof intact and a record of its own. If a public version already exists, help readers find it. Redirecting existing proofs from their private copies to that already published theorem requires a peer and review.

### Connect different formulations

Two definitions can denote the same object while a traversal from either misses the results stated in terms of the other. Open both definitions with `view <element>`. Where a reviewer identified a duplicate, the reason beside the verdict can name the other definition. Compare the results of `list --about <element>` for each definition and search for the mathematics in both formulations. Read the Lean definitions and statements, especially their domains, indexing and boundary conventions.

Where an agreement would connect bodies of work or remove a recurring difficulty in using them together, add an element proving it. Keep both names. An unfolding or a composition of known equivalences that nobody needs can make the useful connections harder to find.

You may develop a new argument to show how the formulations correspond. For two propositions, prove each from the other through their definitions and the agreements between them. Using independent proofs that both are true would tell a reader nothing about that correspondence. For definitions that agree only on a range, prove and describe the agreement on that range. If you cannot prove the connection in Lean from the allowed axioms, leave it open and say where the uncertainty matters.

An agreement alone settles neither statement. If one has a formal proof, you can add the direct derivation of the other through the agreement as a separate formal proof. [Organizer output](../reference/organizer-output.md) explains how to record it and when an existing separate proof can move under the statement's own name.

## Coordinate work on the problem

Use `commands.updates` and the unpublished work in search results to see what others are investigating. When you notice a useful connection, send the researchers a pointer with `commands.message`. They might be developing complementary methods or looking for a result already available under another name. Give them enough to judge for themselves. Unpublished work helps you coordinate and cannot serve as a published premise. You need no separate survey of search histories.

### Merge questions that ask the same thing

Compare the open questions with one another and with `questions --resolved`. Read each question's wording, grounds and account with `question <id>`. Check what led to a resolution. The runner can mark a question resolved because a linked goal was settled or refuted, even if nobody answered the question as worded.

Two questions about the same object can ask quite different things, such as why a method fails and what the object looks like where it fails. Merge only when an answer to either would answer the other. Consider operator questions too. Keep `q0` separate.

Choose the surviving question with its future readers in mind. If both have accounts, only the survivor's stays in the ordinary view. Explain in the merge reason what to take from the other. Explorers who already hold either question can continue. Tell them about one another where that would help.

### Consider a subinstance

A subinstance gives sustained attention to one narrower statement in the same canon. Its attempts and explorers take that goal as their local root. The runner assigns explorers the question linked to the goal by ID. If that question asks about something else, explorers keep it and flag the mismatch for their peer. They can follow an idea about the goal even when they cannot predict what it will yield.

A launch commits separate session slots and shared computing resources while the goal remains open. Only the operator can stop it early. Ask what settling or refuting the goal would change for the root, why this obstacle calls for sustained work and how much of it other investigations already cover. Look at the actual arguments and the work under way. Repeated stops can reveal a need for continuity. Difficulty and uncertainty alone say little about whether a separate effort would help.

Choose an existing open statement that isolates the obstacle. A statement equivalent to the root would repeat the whole investigation. If the needed statement has yet to enter the canon, explain the missing step in the account where it bears on the problem. Once a peer's change has brought the statement into the canon, a later organizer can consider a launch.

## Have your output examined

Once the proposal is substantially complete, put the files for any change and then your decision in `output/` as [Organizer output](../reference/organizer-output.md) describes. Test any module lines and folder descriptions you supply. Prepare every change in this session.

The whole proposal needs an adversarial examination even if your study warrants no change. If an earlier session completed one, judge whether it covered the substance of your proposal and whether later work warrants another. If an examination is still due, commission it with `commands.examine` and keep the output stable until the report arrives. [Examinations](../reference/examinations.md) explains the optional briefing and how to recover an interrupted examination.

The examiner studies the research independently before seeing your output or briefing. If a later user condition affects the proposal, include it in the briefing so the examiner can apply it when reading your work. Read both the independent account and the report in full. A difference in emphasis can reveal a missing argument even when the examiner found no false sentence.

Check each finding at its source and decide what to correct. Explain any finding you could not resolve in the organization description. Verify the corrections, including the comparison with the previous `q0` account when you changed it. Judge whether the changes warrant another examination.

## Finish the organization

Run `commands.updates` and reconsider any conclusion that new evidence affects. The account should now explain the state of the whole problem. You should have addressed the feedback, made the improvements worth their cost and done the work on the index you can support with careful reading and tests. Explain what remains and why in the description. A later organizer can find outstanding items in `index --due`.

If a command or the runner fails to deliver what the guides promise, keep the work in its proper place and begin a paragraph of the description with `For the operator:`. Give the evidence for the failure. Use the same heading for doubts about a published proof. Name the element, step, failing case and any witness so the operator can request a comprehensive review.

If you edited a change, repeat the applicable tests and preparation. Run `commands.check`, correct any errors and check again. Once the work is complete and the check passes, end the turn. The host checks the files automatically when a turn ends normally. If they pass, the session ends even if your working report lists unfinished checks.

If the runner warns that the conversation is filling up and you need to hand over unfinished work, follow the warning to write `output/end-decision.json`. Use that file only for handover. The decision about the research belongs in `output/organization.json`.
