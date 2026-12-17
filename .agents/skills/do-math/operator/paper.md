# Producing and checking a paper

A do-math paper presents a proof or refutation of the root in English. The accompanying file, `correspondence.json`, lets readers compare each numbered statement with its written record and Lean declaration. Read the manuscript and the comparisons before reporting what the article establishes and how far the checks went.

For a standalone paper, use `runtime/paper.py`. For a paper in a [publication package](package.md), `runtime/finalize.py` manages the draft, manuscript and retries. Follow [the handover checks](#read-and-hand-over-the-paper) in either case.

**Before the user’s first paper**, have them read and confirm [the paper method](../reference/paper-method.md). This applies even when the paper is part of a package. The method sets out who the article is for, what it covers and how the writers will present and check the argument. The program doesn’t ask for confirmation. Check permission for unattended work and account use separately.

## Decide when to begin

Use [Operations](../reference/operations.md) to identify the instance and installation, then [check the mathematical result](results.md). A new paper requires `formal_proved` or `formal_refuted`. For a refutation, present the negation of the root. If work on the paper is already under way, use the instance and installation that started it.

Normally, wait for the runner to report `finished`. If the user wants a paper sooner, explain how new proofs, corrections or verdicts can change the material the paper uses. Such changes can prevent you from resuming an interrupted run or acting on findings later. Let the user decide whether to wait, start now or wind down the research with `drain` first.

Before producing a paper for this instance, explain the access and account use involved. Sessions run unattended with the file and command access described in [Starting a run](start.md). They have no attached MCP servers. Codex web search is enabled. The runner’s `usage` figure omits this work. You can inspect individual client logs under `sessions/` in the paper folder.

The command checks the [exemplar collection](../exemplars/README.md). It can run `exemplars/fetch.py` once over the network to obtain missing articles or replace copies that differ from the manifest. Keep those reading copies out of the deliverables.

## Choose the kind of work

For a standalone paper, the default command plans, writes and checks the manuscript. To review the proposed statements and formulas before writing begins, use `--draft`. You can later use `--from-draft` to write a full paper from those sketches.

If you already have a run folder, [check how the last pass ended](#choose-the-next-command-from-the-outcome) before choosing a command.

### Choose the main result and format

The command selects a declaration whose formal proof settles the root or its negation. By default, this **settling declaration** supplies the paper’s main theorem.

The default preview omits the declaration’s name. Use [`question q0`](results.md#find-the-evidence) for the proofs that qualify under the current allowed axioms. The saved list under `questions.q0.root_settlement.proofs` in `knowledge/state.json` can predate a settings change. The command prefers the original root declaration if it qualifies. Otherwise, it takes the first name in the sorted list.

Use `--main <declaration>` to lead with another theorem. A stronger theorem, for example, may explain the result better than a direct proof of the root. The command allows a theorem the settling proof never uses, so check how the two statements are related. The manuscript must give the two declarations separate numbers even if they state the same proposition. If the paper derives one from the other, verify that step.

When you create a draft, naming the default settling declaration with `--main` has the same effect as omitting the option. Only a separate main theorem is recorded as `main` in `draft.json`. When writing from a draft, the command keeps that separate choice. If the field is absent, it uses the current settling declaration, which may have changed since the draft. Recheck the argument before relying on the sketches.

When you resume a run in the same folder, the command keeps the separate main theorem if you chose one and [checks for a match with the saved materials](#check-for-changes-in-the-canon).

The **materials** are the declarations and records the command gathers for the paper. It follows references in proofs and statements, starting from both results if they differ. When a record names a direct source for a theorem, the paper cites that source in place of a proof. The command then follows only the references in the theorem’s statement.

Check the proof used at each step. If that proof is on hold and a different proof settles the statement, identify both when explaining the difference.

#### Check the standing of a separate theorem

When you use `--main` or name a theorem to close a gap in a draft, the command checks the proof under that exact name. That proof must have both flags, `settled` and `formal`.

For this check, `settled` means the proof is accepted and its premises from the canon are settled. The flag `formal` means the proof is complete in Lean and uses only the allowed axioms. Another proof of the same statement can’t qualify this declaration.

A conflict over the theorem can leave those flags intact while preventing the statement from supporting any further settlement. The root may still be formally settled through a separate argument. The command can include the disputed theorem without mentioning the conflict in the materials.

Compare `this proof` with the full `statement` line in [the declaration’s view](results.md#read-a-proof-in-context). The short label `contested` can appear even if one side remains settled. If the detailed line says `both sides excluded from settlement`, tell the user that the research settles neither side. Neither can serve as a premise for settling another statement.

#### Set the title page and typesetting

Use `--title-page <file>` for author details and optional classification codes. Put the details in a JSON file with plain text values. Include only authors the user supplies. Each author needs a nonempty `name` and may have an `address` and `email`.

```json
{"authors":[{"name":"A. Researcher"}],"msc2020":["05A15"]}
```

A new paper has no author line if you omit the file or supply an empty author list. The command converts supported characters to ASCII TeX. If it refuses a name, agree with the user on how to render it. You can set these fields later with `--typeset-only`.

By default, the command looks for `tectonic`, `latexmk` and `pdflatex` in that order. Obtain permission before installing TeX. To specify an engine, put `--tex` last because it takes the rest of the command line.

A recognized engine specified on its own runs the standard sequence. The program runs any other command just once with `paper.tex` appended, even if the command is a recognized engine with extra arguments. Choose a command that resolves the references and bibliography and produces both `paper.pdf` and `paper.log`. The program checks for a PDF. Verify the references yourself and check for the log, since the line-width checks can miss problems without it.

### Draft or write from a draft

A draft shows what the proposed article needs from the library. The command writes `plan.json`, `study.md` and `draft.json`. Open `draft.json` for the proposed statements, formulas and gaps. A gap identifies something the paper needs to say that no declaration supplies as written.

Check how the section sketches compare with the library. A comparison can correct an inadvertent misstatement. But suppose a theorem has several conclusions and the writer wants to give just one a number of its own. The draft can keep that wording and record a gap, since the paper needs a declaration for that conclusion alone.

Report any `not done` events in the draft’s `log.json`. A skipped comparison leaves the sketch as submitted.

Look in the `citations` array of `plan.json` for requests to search the literature. The command copies each request’s `element`, `result` and `reason` into `citations` in `draft.json`. These fields identify the declaration, the result to look up and why a source would help.

A standalone draft stops before the search. It neither extends the library nor produces a manuscript. An empty list of requests doesn’t mean the finished paper will have no citations. Check `paper.tex` when you [hand over the paper](#read-and-hand-over-the-paper).

To write from a draft, use `--from-draft <folder>` with a **different** output folder. The command checks the draft’s format. It can accept a draft even if the library has changed or some gaps remain open.

Compare the draft with the current library. If you need to adapt it, preserve the draft as reviewed and prepare a separate copy for the new run.

* For every statement and formula without `"cut": true`, check that `element` gives the full name of the supporting declaration. Limit the wording to what the declaration supports or mark unsupported material `"cut": true` in the prepared draft.
* For a gap closed by a declaration, give its full Lean name in `closed_by`.

Check each declaration named in `closed_by` against the step the draft needs. The command can silently omit a name that no longer exists or a theorem whose proof fails [the check for `--main`](#check-the-standing-of-a-separate-theorem). An eligible theorem or an existing definition can bring its dependencies into the materials even if the root proof doesn’t use them.

For a theorem, check the status of the statement as well as the proof before reporting the gap as closed. If a gap undermines the planned argument, revise the draft before proceeding or start a new standalone paper.

The command adapts the plan and can ask a planner to repair it. Keep the draft folder available until the new run has its own plan and study. An ordinary `--from-draft` run can change the title. In a package, the title becomes fixed when the library is frozen.

### Choose resources and accounts

Use `--parallel <n>` to limit how many sessions can run at once. Supply a positive integer. The default is 4.

Check the models and effort levels in the instance’s `settings.json`. Planning, writing and repairs use `models[0]`. Readings and comparisons use `roles.review[0]`.

Omitting `roles` keeps the [default role settings](start.md#choose-capacity-and-models). If you supply a `roles` map without `review`, the checks use `models[0]` too. The requirement for two independent reports in a research review doesn’t determine which models work on the paper.

For a standalone paper, `--effort` alone changes only the writer’s effort, including planning, resolution and repairs. With `--model <provider/model>`, all paper sessions use that model and the same effort. They take the effort from `--effort` if supplied and from `models[0]` otherwise.

### Preview and start production

Use the PowerShell variables in [Operations](../reference/operations.md). Set `$out` to a new or empty folder outside the instance. Preview the command with your chosen options, keeping `--tex` last. A dry run shows what would happen next, estimates input sizes where possible and lists any missing exemplars. It fetches nothing and starts no sessions.

```powershell
$paper = "$skill/runtime/paper.py"
python $paper $instance --out $out --dry-run
```

Inspect the result and check the exit code. A successful preview can still list missing exemplars or identify a plan that needs repair.

Before removing `--dry-run`, use the provider in each model name to find `cli.codex` or `cli.claude` in the settings. Check which account that client will use in the launch environment.

Make sure the user’s permission covers the additional unattended access and account use, including any draft. Approval of the research or confirmation of the paper method alone is insufficient. Obtain any missing permission before proceeding.

Save the command outside the output directory. To begin, repeat it without `--dry-run`. Allow time for a long foreground run. If you run it in the background, capture stdout, stderr and the exit status outside `$out`. Only one command at a time can write to `$out`. That command can run several section writers in parallel.

## Monitor the work

### Verify what the paper is based on

The canon may change between preview and production. If the command reports a publication in progress or a change while gathering materials, it stopped before accepting those materials. Wait for publication to finish, check that the result still qualifies and retry. On a continuation, the existing `materials.json` belongs to the earlier run.

In the `materials` event in `log.json`, check `state` for the outcome, `settled_by` for the declaration that proves or refutes the root and `main` for a different theorem leading the paper, if any.

If a later `view` differs, check both `revision` and `allowed_axioms` in `materials.json`. The research revision counts publications. Changing the allowed axioms alone can change which proofs qualify as formal. To resolve a discrepancy, compare the saved proof and verdict with a view from the same revision under the same axioms or trace the [published changes and findings](results.md#trace-a-change-and-any-later-correction). Report the current result separately and say what you couldn’t verify about the earlier one.

If the saved materials themselves mix versions, preserve the output and start in a new folder with consistent materials.

### Follow the writing and checks

Follow `log.json`, `state.json` and the files under `sessions/`. The plan gives each writer a separate brief. The introduction and abstract come first. The writers can then work on the remaining sections in parallel.

After assembly and machine checks, readers assess the manuscript on its own and alongside published papers. Other readers compare the numbered statements with their records and Lean declarations. Editors then address outstanding findings.

The **coverage** check asks whether the library supports the claims in the running text. The **placement** check asks whether unnumbered elements appear in the arguments or citations where the writers meant to use them.

For a repair confined to particular passages, a reader checks the edits in context. Look for a `changes` event. It records which edits the reader judged sound and whether the edits together addressed each finding.

The `undone` list identifies the edits the command selected for reversal, including any linked to an unsound edit through the same findings. If the remaining edits fail the checks, the command can undo those too. Check `paper.tex` to see which changes survived. The reader assessed only the edited passages.

In a `repair` event, `changed` lists revised parts, counting the abstract separately. See `response` for answers and `note` for reasons the editors kept the text. For machine checks, typesetting and wide lines, an editor responds only if they left all their parts unchanged. For wide lines, `finding` numbers only the problems sent to editors.

A `repair undone` event lists the parts the command restored, the check that failed and the problems it found.

A `resolve` event records how an editor addressed findings from the readings. If the revised manuscript still fails the machine checks or typesetting after repairs, the command restores the previous plan and parts. Look for `resolve undone` and check why the changes were reversed.

### Investigate a delay or a missing check

For a usage, capacity or credit limit, look for `refused` and `refused_until` in the `session` events. The command retries the same model up to twelve times. If the provider gives a reset time, the command waits until then. Otherwise, it waits `retry_max_seconds` on **each** retry. Those waits can add up to hours.

Each retry recreates the session folder, so the log may be your only evidence of earlier attempts. The runner’s `unblock` command has no effect here.

If the command couldn’t use a submission, find the `check` event for that session’s output. Follow its `folder` path from the run directory and compare `prompt.txt` with `output/`. The preceding `session` event can belong to another section running in parallel.

On a retry, a writer receives the diagnostics and text copies of any files from the rejected submission. An independent reader receives the assignment again without the previous answer or the diagnostics.

If a safeguard stops every attempt at a required writing task, production stops. For some readings and comparisons, the command records that the check was skipped and continues. Even the changes from a narrow repair can go unread.

## Choose the next command from the outcome

A writing run can finish with findings still open. Check how the last pass ended before deciding whether to resume interrupted work or start a follow-up pass.

Read the exit code and stderr alongside the **last event** in `log.json`, if present. A pass is over when the last event is `end` with any status except `failed`. An earlier `end` event may belong to a previous pass.

| Exit | Meaning and next action |
|---|---|
| 0 | A successful preview creates no paper. For production, check whether the status is `draft` or `complete`. A completed paper has no reported open findings. Check for skipped comparisons and findings the editors addressed by keeping the text. |
| 1 | Read the refusal or failure message and correct the cause. If the folder contains `materials.json` and the last pass never finished, [continue the interrupted work](#continue-interrupted-work). If the pass finished, use its recorded outcome to choose the next command. A fresh run needs a new or empty folder. |
| 2 | A syntax error prints `usage:` and starts nothing. Otherwise, the status is `open_findings`. [Check for failures](#act-on-findings-after-a-finished-run) under `open`, listed as `machine checks of the manuscript` or `typesetting`. |
| 3 | With `no_tex`, the manuscript is ready but no TeX command was available. Use [`--typeset-only`](#typeset-a-finished-manuscript) when TeX becomes available. If other findings remain open, the command returns 2 instead. |

### What a later command keeps

Each command reads the instance settings again. Repeat any overrides for `--model`, `--effort`, `--parallel` and `--tex` that the user wants to keep. A change in the environment can change the default engine or models. Check that they still match the user’s authorization. Even `--typeset-only` can spend account resources on repairs.

For a continuation or typesetting pass, omit `--title-page` to keep the saved authors and classification. Supplying the file replaces both. Omitting `msc2020` from a replacement clears those codes.

If you write a new paper from a draft in another folder, supply a title page for the new paper if authors or codes should appear. The `--open-findings` option keeps the existing details and rejects `--title-page`.

When addressing open findings or typesetting, omit `--draft`, `--from-draft` and `--main`. Those options belong to production. The later commands use the saved choices.

### Check for changes in the canon

With `--resume` or `--open-findings`, the command compares the saved root, main result, settling proof, additional declarations, axiom lists and ordered element records with the current materials. Changes elsewhere in the canon may still leave the run usable.

A new conflict can leave the recorded details of a proof unchanged. Before proceeding, [check the current status](#check-the-standing-of-a-separate-theorem) of the main theorem and any theorems used to close gaps. Explain any change to the user, including which claims the research no longer supports.

Even when the comparison succeeds, the command keeps the bibliography, the account of `q0` and the root’s literature notes saved in `materials.json`. Check for later edits to these texts, including [corrections to bibliography entries](contributions.md#correct-a-published-bibliography-entry). If the comparison fails or the paper needs updated materials, preserve the run and start in a new folder.

### Continue interrupted work

First confirm that the earlier command has stopped. Keep the entire folder, including `parts/`. If it contains `materials.json`, preview the continuation with `python $paper $instance --out $out --resume --dry-run`. Include the [resource and model options](#what-a-later-command-keeps) you want to retain. Repeat without `--dry-run` to proceed.

Use the same procedure for an interrupted draft or pass over open findings. The command reuses completed work and can repeat unfinished stages. Omit `--open-findings` and `--typeset-only` with `--resume`.

### Act on findings after a finished run

If `open` in the last `end` event lists failed machine checks or typesetting, read the problems and any reasons the editors gave. A retry uses the saved materials and plan. If the fix requires changing either, [start in a new folder](#check-for-changes-in-the-canon) and keep this run intact.

To retry the failed checks with the same inputs, look in `log.json` for an `open findings` or `typeset only` event.

* **Neither event appears.** [Continue the writing run with `--resume`](#continue-interrupted-work). The command repeats the checks and typesetting with a fresh allowance of repairs. If they succeed, it runs any remaining stages.
* **Either event appears.** A later pass failed on a finished manuscript. [Retry with `--typeset-only`](#typeset-a-finished-manuscript).

You can list the other findings by number only when `open` contains neither failure.

```powershell
python $paper $instance --out $out --open-findings --dry-run
```

Replace the example numbers below with the user’s selection from the current list. Omit the numbers to address all open findings.

```powershell
python $paper $instance --out $out --open-findings "2,5-7"
```

For a selected numbered statement that differs from its declaration, the command requests a correction. An editor can remove or reword an unsupported assertion or move its derivation into the proof that uses it.

A new convention in one paragraph can affect theorems several sections later. If this pass leaves any part changed, the command requests fresh comparisons for all numbered statements and checks coverage again in the changed sections. Otherwise, it requests only the missing comparisons you selected.

If you select a wide line or the pass changes a part, the command can typeset the manuscript again and try to fix wide lines in the parts. Lines in the title, headings, author details and bibliography may reappear in the report without an editor’s note.

Read any `open_because` notes in the latest `end` event. List remaining findings again because their numbers can change.

### Typeset a finished manuscript

Run `python $paper $instance --out $out --typeset-only`, optionally with `--title-page` or a final `--tex` command. This mode uses the saved materials and doesn’t accept `--dry-run`.

Typesetting can trigger repairs for failed machine checks, TeX errors or line width, followed by a placement check. It doesn’t repeat the full reading or compare the paper with the current canon. A change to any part leaves every numbered statement without a current comparison. You can request fresh comparisons with `--open-findings`. Revised running text gets no new coverage check. Disclose that gap even if the log lists no finding for it.

The command rebuilds `paper.tex` from the files in `parts/`, overwriting any edits to `paper.tex` itself. Manual edits to the parts survive assembly but leave no log entry. Tell the user what you changed.

## Read and hand over the paper

Read the manuscript alongside `correspondence.json`. Start with `main_result`. If `settled_by` is present, it names the separate declaration that settles the root or its negation. Otherwise, the main result itself serves that purpose.

Open the instance’s `root.md` for the original problem in words. Compare it with the numbered statement for the settling declaration. For a refutation, check that the statement negates the whole proposition. Tell the user the main result and whether the research proved or refuted the root. If the two results differ, explain how they relate.

The paper, the record and the Lean declaration may all agree yet answer a different question from the one the user asked. Explain any discrepancy, what the proof establishes and what remains open about the intended problem.

For a standalone paper, give the user the LaTeX, bibliography, current PDF if produced, plan, correspondence and log. Check that the PDF matches the manuscript and that its references resolve. A file left by an earlier pass may predate revisions. Point to `materials.md` for the source material.

For a [package](package.md#check-and-report-the-delivered-files), apply the checks below to the surviving files. Read `paper/correspondence.json` in the package. In the work folder, check `report.md` for skipped checks and remaining problems. Read `decisions.md` for changes and reasons for keeping text.

Cleanup normally leaves the top-level log but removes `paper/log.json` and `draft/log.json` from the work folder. If either log is missing, report the skips you can identify and explain the gap in the history.

### Which checks were skipped

Look for `not done` events throughout the paper’s `log.json`. For each event, report every item in its `checks` list, even if the same check ran in another round. A `safeguard` event records one stopped attempt. The command records a skip when every attempt at that check was stopped. If the paper came from a draft, check the draft’s own log separately or say if it’s unavailable.

Report separately which checks **still** lack a result. Read `not-done.json` if present and check `not_done` in the correspondence and the final `end` event. A later comparison with published papers can clear an earlier skip notice. A skipped comparison can leave an earlier verdict in force if the manuscript, plan and mathematical records are unchanged.

### What the checks established

#### Numbered statements

For each entry in `statements`, compare `paper_statement`, `record_statement` and `lean_statement`. Use the definitions in the final manuscript, even for a theorem whose wording never changed. The record may lack a statement in words or draw it from another record named in `record_statement_from`.

Read the verdict under `comparison`. Report differences, missing verdicts and every `record_disagreement`. Even if the manuscript agrees with Lean, the record can still be wrong. Repairing the paper can’t correct the record.

Check that the proof establishes the full claim under the stated hypotheses. The statement comparison gives no verdict on that argument. For a package, [trace the closing edits](../reference/paper-method.md#review-any-changes-made-to-finish-a-package) and report any remaining discrepancies even if production succeeded.

#### Where the other elements appear

Under `others`, distinguish the planned placement from what a reader found in the manuscript. An absorbed element contributes its argument inside another proof or passage. A cited element appears through a reference. Read each `in_text` note and report every `found: false`. A partial match can count as `found: true`.

The command checks placement when a manuscript part or the plan for using unnumbered elements changes. Elements marked `not_stated` fall outside this check.

If `in_text` is missing, there’s no observation to report. To identify a skipped placement check, look for `kind` set to `place` in the `not done` events.

#### Claims in the text and uses of sources

Coverage includes the abstract and the text outside numbered statements and proofs. It also includes a displayed formula inside a proof when a passage outside that proof refers to it. It doesn’t verify every step of every proof.

The command checks the final TeX log for unresolved citations and references. A key that resolves can still identify the wrong work. Trace each citation to its use in the argument.

For a numbered statement, look under `cited` for a direct source. For [proposed specializations](../reference/paper-method.md#follow-a-statement-back-to-the-research), check `instance_of.key_cited` in the statement’s entry and the separate `instances` list, which also covers unnumbered steps.

Locate the theorem in the source, compare the hypotheses and verify the deduction before reporting that the application is justified. If access was limited, describe what you could check.

The command compares claims about cited works with retained quotations only when the draft’s `attributions` list is nonempty. If this check didn’t run, disclose that even if the paper came from a draft. Where it ran, investigate unsupported claims and the limits on source access. Read the literature passages in the records before making stronger claims.

#### Findings still relevant to the user

Discuss the findings under `kept` in the final `end` event with the user. Explain why each passage stayed as written. An editor may have defended it, or the command may have had to undo a revision. Report the mathematical and layout issues under `open` separately.

For a statement marked `not compared`, look inside `comparison` in `correspondence.json`. A `not_done` entry records a skipped check. Without that entry, the lack of a current verdict is itself an open finding. This can happen when a repair during `--typeset-only` changes the manuscript, even if it leaves the statement’s own wording intact.
