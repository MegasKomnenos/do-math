# Producing and checking a paper

Use `runtime/paper.py` for a standalone paper after `formal_proved` or `formal_refuted`. A refutation calls for a paper stating the negation. Check the actual result with [Results](results.md). If the user wants a publication package for a proof, follow [Package](package.md). Packaging manages its own draft, paper and retries.

**Before the user's first paper**, have them read and confirm [the paper method](../reference/paper-method.md). This includes a paper produced during packaging. The method sets the audience, scope, notation, order, proofs and checks. The program does not obtain that confirmation. The paper presents the mathematics in English. The relationship to Lean appears alongside it in `correspondence.json`.

## Decide when to begin

Normally wait for `finished` in [Operations](../reference/operations.md). The user may want a paper while the runner still has work. Explain that the runner can still publish changes to the canon. If the paper depends on material that changes, the command can refuse to resume the run or act on open findings. Leave the choice of waiting, starting now or winding down with `drain` to the user.

Before first use on the instance, explain the unattended file and command access and account usage. The sessions have the access described in [Starting a run](start.md), with no attached MCP servers. Codex web search is enabled. Runner `usage` omits this work. Individual CLI streams are under the paper folder's `sessions/`. The command checks the [exemplar collection](../exemplars/README.md) and can run `exemplars/fetch.py` once over the network for missing or mismatched papers. Keep those reading copies out of the deliverables.

Use the PowerShell variables in Operations. Set `$out` to a new or empty folder outside the instance. Preview first. A dry run reports the next work, estimated input sizes where available and missing exemplars for a new run. It fetches nothing and starts no session.

```powershell
$paper = "$skill/runtime/paper.py"
python $paper $instance --out $out --dry-run
python $paper $instance --out $out
```

The second command does the work. Allow a long foreground run or launch it in the background with stdout, stderr and exit status captured outside `$out`. Keep one writer per output folder.

### Choose the main result and format

A settling declaration here is a theorem whose own formal proof settles the root or its negation. Check the proof names in `questions.q0.root_settlement.proofs` in `knowledge/state.json`. The command prefers the original root declaration if it qualifies. Otherwise it takes the first qualifying declaration by name. It follows the declarations used by that proof and the objects mentioned in their statements. It stops following a theorem's proof where the paper will cite its source. The paper does not cover the entire canon. If a dependency's own proof lacks acceptance, check which other proof settled the statement before explaining its standing.

* `--main <declaration>` selects a theorem whose **own proof** is settled and formal, often a stronger result. The materials include the dependencies of both the chosen theorem and the settling declaration. The paper numbers the settling statement even when another theorem takes the lead. Check the mathematical connection yourself. Resumption and production from a draft retain the recorded choice.
* `--title-page <file>` takes plain text in JSON, for example `{"authors":[{"name":"A. Researcher"}],"msc2020":["05A15"]}`. Use only user-supplied authors, optionally with `address` and `email`. Without a file or with an empty list a new paper has no author line. Classification is optional. The command converts supported characters to ASCII TeX. If it refuses a name, obtain an acceptable rendering from the user. You can set these fields later with `--typeset-only`.
* `--parallel <n>` sets positive concurrency, default 4. Writing, planning, resolution and repairs use the first `models` entry. Checks use the first review model, falling back to the common list when no review list is given. `--model <provider/model>` assigns **all** sessions to one model. `--effort` alone changes the writer effort and with `--model` applies to everyone. Preserve these choices on later commands.
* `--tex` must come last because it takes the rest of the command line. The default finds `tectonic`, `latexmk` or `pdflatex` in that order. A recognized engine alone uses its standard sequence. Any other command, including an engine with extra arguments, runs once with `paper.tex` appended. It must produce `paper.pdf` and `paper.log` and resolve references and bibliography. Inspect the PDF for unresolved references. Without the log, line-width checks can miss problems. Obtain permission before installing TeX.

### Draft or write from a draft

Use `--draft` instead of a full run when the user wants to see what a paper would need from the library. It produces `plan.json`, `study.md` and `draft.json` with sketched statements, formulas, gaps and proposed citations. Check the sketch comparisons and report any `not done` events in the draft's `log.json`. A skipped comparison leaves that section's sketch as submitted. A standalone draft does not extend the library or produce a manuscript.

Use `--from-draft <folder>` with a **different** output folder only after checking the draft against the current library. The command accepts a correctly shaped draft without establishing that the library was frozen or that its gaps were resolved. For every statement and formula without `"cut": true`, check that `element` gives the full Lean name of a declaration supporting the text. Give the full Lean name under `closed_by` for a gap closed by a declaration. Restate unsupported wording within what the element warrants or mark material with no support `"cut": true` in the prepared draft. If the draft is unsuitable, return to preparation or use a new standalone run.

The command adapts the plan, asking for a planning repair if necessary. Eligible declarations closing gaps and their dependencies can enter the materials even when the root proof does not use them. Keep the original draft folder available until this run has its own plan and study. Only the package pipeline fixes the title at the freeze. An ordinary `--from-draft` run can change it.

## Monitor the work

Use `log.json`, `state.json` and the files under `sessions/`. The plan coordinates writers working from separate briefs. The introduction comes first. Later sections can proceed in parallel.

After assembly and machine checks, readers assess the manuscript on its own and beside published papers. Other sessions compare numbered statements with their records and Lean statements. The command then addresses any remaining findings from the readings. The **coverage** check compares assertions in the running text with the elements. After revisions, a separate **placement** check looks for the content of elements without numbered statements.

Repairs have limits. A narrow repair targets named passages. A reader checks the changes in context and an unsound change can be undone with related edits. This does not imply a fresh reading of the whole final text. Check `changes`, `resolve` and `resolve undone` events for the disposition of a disputed passage.

A `session` event with `refused` and `refused_until` can explain hours of waiting. The command retries the same model after the provider's reset or a configured wait, up to twelve waits. Runner `unblock` has no effect here. If every attempt at a required writing task is stopped by a safeguard, the run stops. For some readings and comparisons the run instead records the check as not done and continues. This can even leave changes from a narrow repair unread.

## Choose the next command from the outcome

Check the exit code, stderr and **last event** in `log.json` together. A prior `end` event can predate an interrupted pass.

| Exit | Meaning and next action |
|---|---|
| 0 | For an actual run, check whether the status is `draft` or `complete`. A completed paper has no reported open findings. Inspect skipped checks and retained findings before delivery. |
| 1 | Refusal or failure. Fix the stated cause. A new run needs a fresh or empty folder. For an interrupted run with `materials.json` and no final successful end event, check `--resume` below. |
| 2 | A syntax error prints `usage:` and starts nothing. Otherwise inspect `open` in the `open_findings` end event for a failure of `machine checks of the manuscript` or `typesetting`. Other findings can remain with or without a PDF. |
| 3 | The status is `no_tex`. No TeX command was available, so this pass did not attempt typesetting. When TeX is available, use `--typeset-only`. If other findings remain open, the command returns 2 instead. |

### Continue interrupted work

Use `python $paper $instance --out $out --resume --dry-run` and then omit `--dry-run` to continue. Do this also for an interrupted draft or open-findings pass. Do not combine `--resume` with `--open-findings` or `--typeset-only`. Preserve the whole folder, including `parts/`. The program reuses completed work and can repeat unfinished stages. A final `end` with status other than `failed` means the run ended and cannot be resumed.

Resumption and action on findings compare the stored root, main result, settling proof, further declarations, axiom lists and ordered element records with current materials. Changes elsewhere in the canon can leave the run usable. The resumed run keeps the bibliography and the organizer’s account of `q0` saved in `materials.json`. If comparison fails, preserve the earlier run and start in a new folder for the changed materials.

### Act on findings after a finished run

If machine checks or typesetting still failed after repairs in the **original writing run**, the readings and comparisons did not finish. No follow-up option completes that manuscript. Start in a new folder. If the failure came in a **later pass** over a finished manuscript, first retry `--typeset-only`. Read the first nonfailed `end` and the latest one to tell these cases apart.

Otherwise list open findings before choosing what to repair.

```powershell
python $paper $instance --out $out --open-findings --dry-run
python $paper $instance --out $out --open-findings "2,5-7"
```

Use the user's selection from the current list or omit the numbers to act on all. Relist after every pass because numbering changes. The pass can correct differences, check previously uncompared statements and repair unsupported assertions. It compares changed numbered statements and revisits coverage in changed sections. Typesetting can bring all wide lines back into consideration together. Check the new event for remaining issues and `open_because`. Do not edit the manuscript by hand.

### Typeset a finished manuscript

Use `python $paper $instance --out $out --typeset-only`, optionally with `--title-page` or a final `--tex` command. This takes the stored materials. It does not repeat the full reading or compare the paper against today's canon. It does not accept `--dry-run`. It can launch repairs for machine, typesetting or width problems and check placement afterward. Changed numbered statements can lack a current verdict. Changed running text does not get another coverage check in this mode. Disclose that gap even if the log lists no finding for it.

## Read and hand over the paper

Read the manuscript and `correspondence.json` yourself. Report the exact main result and direction. For a standalone paper, give the user the LaTeX, bibliography, PDF if produced, plan, correspondence and log. Point to `materials.md` for the source material.

For a [package](package.md#check-and-report-the-delivered-files), apply the checks below to the surviving files. Read `paper/correspondence.json` in the package. In the work folder, check `report.md` for skipped checks and remaining problems and `decisions.md` for changes and reasons for keeping text. Cleanup normally leaves the top-level log but removes `paper/log.json` and `draft/log.json` from the work folder. If either log is missing, report the skips you can identify and explain the gap in the history.

### Which checks were skipped

Look for `not done` events throughout the paper's `log.json`. For each event, report every item in its `checks` list, even if the same check ran in another round. A `safeguard` event records one stopped attempt. The command records a skip when every attempt at that check was stopped. If the paper came from a draft, check the draft's own log separately or say if it is unavailable.

Tell the user which checks still lack a result. Read `not-done.json` if present and check `not_done` in both the correspondence and the final `end` event. A skip can disappear from these summaries. For example, a later reading beside published papers can clear the notice for a skipped round. If a numbered statement is unchanged, its earlier verdict can stand even when the next comparison is skipped.

### What the checks established

* In `correspondence.json`, read each entry in `statements`. Compare `paper_statement`, `record_statement` and `lean_statement` with the verdict under `comparison`. Report differences, missing verdicts and every `record_disagreement`. A paper repair cannot resolve a disagreement in the underlying record. Check `cited`, `instance_of` and `instances` for results cited in place of a proof and specializations of more general theorems.
* Under `others` in the same file, distinguish the planned placement from what a reader found in the manuscript. Read each `in_text` note and report every `found: false`. A partial match can count as `found: true`. A missing `in_text` gives no observation. The command checks absorbed and cited elements only after changes to the parts or the plan's treatment of unnumbered elements. Look for `kind` set to `place` in the `not done` events to identify a skipped placement check.
* Review the findings under `kept` in the final `end` event with the user, including reasons for retaining text. Report `open` separately, including mathematical and layout issues. A skipped comparison can leave a statement marked `not compared` without an open finding.
* Coverage includes the abstract and the text outside numbered statements and proofs. It also includes a displayed formula inside a proof when text outside that proof refers to it. It does not verify every proof step. Only a nonempty draft `attributions` list enables comparison of claims about cited works with retained quotations. Without it, even for a paper from a draft, disclose the absence of that check. With it, investigate unsupported claims and the extent of source access. Check the literature passages in the records yourself before making stronger claims.
