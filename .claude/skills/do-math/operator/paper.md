# Producing and checking a paper

A do-math paper presents a proof or refutation of the root in English. The accompanying `correspondence.json` lets readers compare each numbered statement with its written record and Lean declaration. Read the manuscript and the comparisons before reporting what the article establishes and how far the checks went.

For a standalone paper, use `runtime/paper.py`. If the paper is part of a [publication package](package.md), `runtime/finalize.py` manages the draft, manuscript and retries. Follow [the handover checks](#read-and-hand-over-the-paper) for either product.

**Before the user’s first paper**, including one produced during packaging, have them read and confirm [the paper method](../reference/paper-method.md). It sets out who the article is for, what it covers and how the writers will present and check the argument. The program doesn’t ask for confirmation. Check permission for unattended work and account use separately.

## Decide when to begin

Use [Operations](../reference/operations.md) to identify the instance and installation, then [check the mathematical result](results.md). A new paper requires `formal_proved` or `formal_refuted`. For a refutation, the result to present is the negation of the root. For a paper already under way, use the instance and installation that started it.

Normally wait for the runner to report `finished`. If the user wants a paper sooner, explain that new proofs, corrections or verdicts can change the material the paper uses. That can prevent you from resuming an interrupted run or acting on findings later. Let the user decide whether to wait, start now or wind down the research with `drain` first.

Before producing a paper for this instance, explain the access and account use involved. Sessions run unattended with the file and command access described in [Starting a run](start.md). They have no attached MCP servers. Codex web search is enabled. Runner `usage` omits this work. You can inspect individual client logs under `sessions/` in the paper folder.

The command checks the [exemplar collection](../exemplars/README.md) and can run `exemplars/fetch.py` once over the network to obtain missing articles or replace copies that differ from the manifest. Keep those reading copies out of the deliverables.

## Choose the kind of work

For a standalone paper, the default command plans, writes and checks the manuscript. To review the proposed statements and formulas before writing begins, use `--draft`. You can later use `--from-draft` to write a full paper from those sketches.

If you already have a run folder, [check how the last pass ended](#choose-the-next-command-from-the-outcome) before choosing a command.

### Choose the main result and format

The command selects a declaration whose formal proof settles the root or its negation. By default this **settling declaration** supplies the main theorem of the paper.

The default preview omits its name. To see which proof the command would choose, use [`question q0`](results.md#find-the-evidence) for the current list of qualifying proofs. If the original root declaration qualifies, the command chooses it. Otherwise it takes the first name in the sorted list. You can find the saved list under `questions.q0.root_settlement.proofs` in `knowledge/state.json`.

With `--main <declaration>` you can lead with another theorem. Check how it relates to the root. The command allows a theorem the settling proof never uses. Check that the manuscript gives the two declarations separate numbers even if they state the same proposition. If the paper derives one from the other, verify that step.

If you choose a different main theorem, the command keeps that choice when you resume or write from a draft. If the draft used the default, a change to the canon can lead to a different choice of settling proof when you write the paper. Recheck the argument before relying on the sketches.

The command gathers the declarations and records for the paper into a set of files called the **materials**. It follows references in proofs and statements, starting from both results when they differ. When a record names a direct source for a theorem, the paper cites that source in place of a proof. In that case the command follows only the references in the theorem’s statement.

Check the proof actually used at each step. A different proof can settle the statement while the named proof remains on hold. Identify both when explaining the difference.

#### Check the standing of a separate theorem

When you use `--main` or name a theorem to close a draft gap, the command checks the proof under that exact name. That proof must have both flags, `settled` and `formal`. For this check, `settled` means the proof is accepted and its canon premises are settled. `formal` means it is complete in Lean using only the allowed axioms. Another proof of the same statement cannot qualify this declaration.

A conflict over the theorem can leave those flags intact while preventing the statement from settling anything else. The root may still be formally settled through a separate argument. The command can include the disputed theorem without mentioning the conflict in the materials.

Compare `this proof` with the full `statement` line in [the declaration’s view](results.md#read-a-proof-in-context). The short label `contested` can appear even when one side remains settled. If the detailed line says `both sides excluded from settlement`, tell the user the research settles neither side. Neither can serve as a premise for settling another statement.

#### Set the title page and typesetting

Use `--title-page <file>` for author details and optional classification codes. Put the details in a JSON file, using plain text for the values. Include only authors the user supplies. Each needs a nonempty `name` and can have an `address` and `email`.

```json
{"authors":[{"name":"A. Researcher"}],"msc2020":["05A15"]}
```

Without a file or with an empty author list, a new paper has no author line. The command converts supported characters to ASCII TeX. If it refuses a name, agree on a rendering with the user. You can set these fields later with `--typeset-only`.

By default the command looks for `tectonic`, `latexmk` and `pdflatex` in that order. Obtain permission before installing TeX. To specify an engine, put `--tex` last because it takes the rest of the command line.

A recognized engine given alone uses its standard sequence. Any other command, including an engine with extra arguments, runs once with `paper.tex` appended. It must produce `paper.pdf` and `paper.log` and resolve references and the bibliography. Without the log, line-width checks can miss problems.

### Draft or write from a draft

A draft shows what the proposed article would need from the library. The command writes `plan.json`, `study.md` and `draft.json`. Open `draft.json` for the proposed statements, formulas and gaps. Check the comparisons of the sketches with the library and report any `not done` events in the draft’s `log.json`. A skipped comparison leaves that section’s sketch as submitted.

Look in the `citations` array of `plan.json` for requests to search the literature. The command copies each request’s `element`, `result` and `reason` into `citations` in `draft.json`. These identify the declaration, the result to look up and why a source would help.

A standalone draft stops before the search. It neither extends the library nor produces a manuscript. An empty list of requests doesn’t mean the finished paper will have no citations. Check `paper.tex` when you [hand over the paper](#read-and-hand-over-the-paper).

To write from a draft, use `--from-draft <folder>` with a **different** output folder. The command checks the draft’s format. It can accept a draft even if the library changed or some gaps remain open. Compare the draft with the current library. If you need to adapt it, preserve the draft as reviewed and prepare a separate copy for the new run.

* For every statement and formula without `"cut": true`, check that `element` names the supporting declaration in full. Limit the wording to what the declaration supports or mark unsupported material `"cut": true` in the prepared draft.
* For a gap closed by a declaration, give its full Lean name in `closed_by`.

Check each declaration named in `closed_by` against the step the draft needs. The command can silently omit a name that no longer exists or a theorem whose proof fails [the check for `--main`](#check-the-standing-of-a-separate-theorem). An eligible theorem or an existing definition can bring its dependencies into the materials even if the root proof doesn’t use them.

For a theorem, check the standing of the statement as well as the proof before reporting the gap as closed. If a gap undermines the planned argument, revise the draft before proceeding or start a new standalone paper.

The command adapts the plan and can ask a planner to repair it. Keep the draft folder available until the new run has its own plan and study. An ordinary `--from-draft` run can change the title. In a package, the title becomes fixed when the library is frozen.

### Choose resources and accounts

Use `--parallel <n>` to limit how many sessions can run at once. Supply a positive integer. The default is 4.

Check the models and effort levels in the instance’s `settings.json`. Planning, writing and repairs use `models[0]`. Readings and comparisons use `roles.review[0]`. Omitting `roles` keeps the [default role settings](start.md#choose-capacity-and-models). If you supply a `roles` map without `review`, checks use `models[0]` too. The requirement for two independent reports in a research review does not determine which models work on the paper.

For a standalone paper, `--effort` alone changes only the writer’s effort, including planning, resolution and repairs. With `--model <provider/model>`, all paper sessions use that model and the same effort. They take the effort from `--effort` if supplied, otherwise from `models[0]`.

### Preview and start production

Use the PowerShell variables in [Operations](../reference/operations.md). Set `$out` to a new or empty folder outside the instance. Preview the command with your chosen options, keeping `--tex` last. A dry run shows what would happen next, estimates input sizes where available and lists any missing exemplars. It fetches nothing and starts no sessions.

```powershell
$paper = "$skill/runtime/paper.py"
python $paper $instance --out $out --dry-run
```

Inspect the result and check the exit code. A successful preview can still list missing exemplars or identify a plan in need of repair.

Before removing `--dry-run`, use the provider in each model name to find `cli.codex` or `cli.claude` in the settings. Check which account that client will use in the launch environment. Make sure the user’s permission covers the additional unattended access and account use, including any draft. Approval of the research or confirmation of the paper method alone is insufficient. Obtain any missing permission before proceeding.

Save the command outside the output directory. Repeat it without `--dry-run` to begin. Allow time for a long foreground run or capture stdout, stderr and the exit status outside `$out` if you run it in the background. Only one command at a time can write to `$out`. That command can run several section writers in parallel.

## Monitor the work

### Verify what the paper is based on

The canon can change between preview and production. In `log.json`, find the `materials` event. Check `state` for the outcome, `settled_by` for the declaration that proves or refutes the root and `main` for a different theorem leading the paper, if any.

For a standalone paper, `revision` in `materials.json` counts publications, as does the research revision in `view`. The command reads the verdicts before gathering individual records. If a publication intervenes, a saved record can describe a new argument while the verdict still refers to the earlier one.

Compare the saved proof text and standing with the records and verdicts at the paper’s revision. Use a view saved at that revision or follow the [published changes and findings](results.md#trace-a-change-and-any-later-correction). If the materials mix versions, preserve the output and start in a new folder with consistent materials. If you cannot reconstruct what stood then, say so. Report the current standing separately.

### Follow the writing and checks

Follow `log.json`, `state.json` and the files under `sessions/`. The plan gives each writer a separate brief. The introduction and abstract come first. Later sections can proceed in parallel.

After assembly and machine checks, readers assess the manuscript on its own and alongside published papers. Other readers compare the numbered statements with their records and Lean declarations. Editors then address outstanding findings.

The **coverage** check asks whether the library supports the claims in the running text. The **placement** check asks whether elements the plan leaves unnumbered actually appear in the arguments or citations where the writers intended to use them. A reader checks placement when revisions change a section or the plan for using those elements.

A narrow repair targets particular passages. A reader checks the changes in context, and the command can undo an unsound change along with related edits. Check `changes`, `resolve` and `resolve undone` events to find out what happened to a disputed passage. A check of the edits gives no assurance that anyone reread the entire final text.

### Investigate a delay or a missing check

For a usage, capacity or credit limit, look for `refused` and `refused_until` in the `session` events. The command retries the same model up to twelve times. It waits for the provider’s reset time when available. Otherwise it waits `retry_max_seconds` on **each** retry, which can add up to hours. Each retry recreates the session folder, so the log may be your only evidence of earlier attempts. The runner’s `unblock` command has no effect here.

If the command couldn’t use a submission, look for a `check` event describing the problems. Compare `prompt.txt` with `output/` in the session folder named in the log. On a retry, a writer receives the diagnostics and text copies of any files from the rejected submission. An independent reader gets the assignment again without the earlier answer or the diagnostics.

If a safeguard stops every attempt at a required writing task, production stops. For some readings and comparisons, the command records that the check was skipped and continues. Even the changes from a narrow repair can go unread.

## Choose the next command from the outcome

A writing run can finish with findings still open. Check how the last pass ended before deciding whether to resume interrupted work or start a follow-up pass.

Read the exit code and stderr together with the **last event** in `log.json`, if present. A pass is over when the last event is `end` with any status except `failed`. An earlier `end` event can belong to a previous pass.

| Exit | Meaning and next action |
|---|---|
| 0 | A successful preview creates no paper. For production, check whether the status is `draft` or `complete`. A completed paper has no reported open findings. Check for skipped comparisons and findings the editors addressed by keeping the text. |
| 1 | Read the refusal or failure and correct its cause. If the folder has `materials.json` and the last pass never finished, [continue the interrupted work](#continue-interrupted-work). If the pass finished, use its recorded outcome to choose the next command. A fresh run needs a new or empty folder. |
| 2 | A syntax error prints `usage:` and starts nothing. Otherwise inspect `open` in the `open_findings` end event for a failure of `machine checks of the manuscript` or `typesetting`. Other findings can remain with or without a PDF. |
| 3 | The status is `no_tex`. This pass completed the manuscript without attempting typesetting because no TeX command was available. Use `--typeset-only` when TeX becomes available. If other findings remain open, the command returns 2 instead. |

### What a later command keeps

Each command reads the instance settings again. Repeat any overrides for `--model`, `--effort`, `--parallel` and `--tex` that the user wants to keep. A change in the environment can change the default engine or models. Check that these still match the user’s authorization. Even `--typeset-only` can spend account resources on repairs.

For a continuation or typesetting pass, omit `--title-page` to retain the saved authors and classification. Supplying the file replaces both. Leaving out `msc2020` in a replacement clears those codes. A new paper written into another folder from a draft needs its own title page if authors or codes are to appear. `--open-findings` keeps the existing details and rejects `--title-page`.

When acting on open findings or typesetting, omit `--draft`, `--from-draft` and `--main`. Those options belong to production. The later commands use the saved choices.

### Check for changes in the canon

On `--resume` or `--open-findings`, the command compares the saved root, main result, settling proof, additional declarations, axiom lists and ordered element records with the current materials. Changes elsewhere in the canon can leave the run usable.

A new conflict can leave a proof’s recorded details unchanged. Before proceeding, [check the current standing](#check-the-standing-of-a-separate-theorem) of the main theorem and any theorems used to close gaps. Explain any change to the user, including which claims the research no longer supports.

A successful comparison can still leave you working from an outdated source. The command keeps the bibliography, the organizer’s account of `q0` and the root’s literature notes saved in `materials.json`. Check for corrections to those texts and consider how they affect the article. If the comparison fails or the paper needs the corrected materials, preserve the earlier run and start in a new folder.

### Continue interrupted work

First confirm the earlier command has stopped. If `materials.json` is present, preview the continuation with `python $paper $instance --out $out --resume --dry-run`. Include the [resource and model options](#what-a-later-command-keeps) you want to retain. Then omit `--dry-run` to proceed. Use this route for an interrupted draft or an interrupted pass over open findings too. Keep the whole folder, including `parts/`. The command reuses completed work and can repeat unfinished stages.

Omit `--open-findings` and `--typeset-only` when using `--resume`. If the last event shows the pass finished, choose the appropriate follow-up command below.

### Act on findings after a finished run

Check for problems that prevent work on individual findings. A `no_tex` status means the manuscript was ready but no TeX engine was available. Use [the typesetting procedure](#typeset-a-finished-manuscript) when one becomes available.

If the last `end` event lists failed machine checks or typesetting under `open`, find the **first** `end` event with a status other than `failed`. It describes the original writing run. The next step depends on when the problem arose.

* If that first event lists either failure, the original run exhausted its repair attempts before the readings and comparisons finished. No follow-up option can complete that manuscript. Address the cause and start in a new folder.
* If only a later pass lists those failures, the manuscript was already complete enough for follow-up work. Retry `--typeset-only` before acting on remaining findings.

If other findings remain, list them before choosing what to repair.

```powershell
python $paper $instance --out $out --open-findings --dry-run
```

Replace the example numbers below with the user’s selection from the current list. Omit the numbers to address all open findings.

```powershell
python $paper $instance --out $out --open-findings "2,5-7"
```

The command can correct differences, compare statements that still lack a verdict and repair unsupported assertions. It compares changed numbered statements and revisits coverage in changed sections. Typesetting can bring every line that exceeds the width limit back into consideration.

Check the latest event for remaining issues and `open_because`. If findings remain, list them again because their numbers can change. Do not edit the manuscript by hand.

### Typeset a finished manuscript

Run `python $paper $instance --out $out --typeset-only`, optionally with `--title-page` or a final `--tex` command. This mode uses the saved materials and does not accept `--dry-run`.

Typesetting can trigger repairs for machine checks, TeX errors or line width and a subsequent placement check. It does not repeat the full reading or compare the paper with today’s canon. A changed numbered statement can lack a current verdict, and revised running text gets no new coverage check. Disclose that gap even if the log lists no finding for it.

## Read and hand over the paper

Read the manuscript alongside `correspondence.json`. Start with `main_result`. If `settled_by` is present, it names the separate declaration that settles the root or its negation. Otherwise the main result itself serves that purpose.

Open the instance’s `root.md` for the original problem in words. Compare it with the numbered statement for the settling declaration. For a refutation, check that the statement negates the whole proposition. Tell the user the main result, whether the research proved or refuted the root and how the two results relate if they differ.

The paper, the record and the Lean declaration can all agree while answering a different question from the one the user asked. Explain any discrepancy, what the proof establishes and what remains open about the intended problem.

For a standalone paper, give the user the LaTeX, bibliography, current PDF if produced, plan, correspondence and log. Check that the PDF matches the manuscript and that its references resolve. A file left by an earlier pass can predate revisions. Point to `materials.md` for the source material.

For a [package](package.md#check-and-report-the-delivered-files), apply the checks below to the surviving files. Read `paper/correspondence.json` in the package. In the work folder, check `report.md` for skipped checks and remaining problems and `decisions.md` for changes and reasons for keeping text. Cleanup normally leaves the top-level log but removes `paper/log.json` and `draft/log.json` from the work folder. If either log is missing, report the skips you can identify and explain the gap in the history.

### Which checks were skipped

Look for `not done` events throughout the paper's `log.json`. For each event, report every item in its `checks` list, even if the same check ran in another round. A `safeguard` event records one stopped attempt. The command records a skip when every attempt at that check was stopped. If the paper came from a draft, check the draft's own log separately or say if it is unavailable.

Report separately which checks **still** lack a result. Read `not-done.json` if present and check `not_done` in the correspondence and final `end` event. A later comparison with published papers can clear an earlier skip notice. An unchanged numbered statement can keep an earlier verdict even if the next comparison was skipped.

### What the checks established

#### Numbered statements

For each entry in `statements`, compare `paper_statement`, `record_statement` and `lean_statement`. The record can lack a statement in words or draw it from another record named in `record_statement_from`.

Read the verdict under `comparison`. Report differences, missing verdicts and every `record_disagreement`. Even if the manuscript agrees with Lean, the record can still be wrong. Repairing the paper cannot correct the record.

#### Where the other elements appear

Under `others`, distinguish the planned placement from what a reader found in the manuscript. An absorbed element contributes its argument inside another proof or passage. A cited element appears through a reference. Read each `in_text` note and report every `found: false`. A partial match can count as `found: true`.

A reader checks placement after a change to a manuscript section or to the plan for using unnumbered elements. If the writers’ original sections stand unchanged, the command can omit that reading. An element marked `not_stated` falls outside the check. A missing `in_text` means there is no observation to report. To identify a skipped placement check, look for `kind` set to `place` in the `not done` events.

#### Claims in the text and uses of sources

Coverage includes the abstract and the text outside numbered statements and proofs. It also includes a displayed formula inside a proof when text outside that proof refers to it. It does not verify every proof step.

Trace each citation to its use in the argument. The `cited` field names a work the plan cites in place of a proof. For a numbered result the writers planned to prove by specializing a more general theorem, check `instance_of`. The separate `instances` list records proposed applications from the draft, limited to elements and bibliography keys in the materials.

A citation key can appear in the right section because another passage cites the same work. Locate the relevant theorem in the source, compare the hypotheses and verify the specialization before reporting it as justified. If source access was limited, describe what you could check.

The command compares claims about cited works with retained quotations only when the draft’s `attributions` list is nonempty. If this check was absent, disclose that even when the paper came from a draft. Where it ran, investigate unsupported claims and the limits on source access. Read the literature passages in the records before making stronger claims.

#### Findings still relevant to the user

Review the findings under `kept` in the final `end` event with the user, including reasons for retaining text. Report `open` separately, including mathematical and layout issues. For a statement marked `not compared`, look inside `comparison` in `correspondence.json`. A `not_done` entry records a skipped check. Without that entry, the lack of a current verdict is itself an open finding. This can happen when a later repair changes the statement.
