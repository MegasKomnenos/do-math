# Preparing a local publication package

The package presents one selected proof and keeps a separate history of the broader research. It goes into `solved/<name>/` in the repository containing this skill. The command also adds a listing to that repository's `README.md`. It makes no commit, push or external submission.

Use [Operations](../reference/operations.md) and [Results](results.md) to check the instance and proof. Packaging requires `formal_proved`. For `formal_refuted` the available product is a [paper](paper.md). Normally wait for the runner to finish. If the user wants the package sooner, explain that the command takes the instance's Git HEAD at startup. Uncommitted research and later publications are outside that copy. It reads the instance settings separately.

## Resolve the user's choices before starting

Have the user read and confirm [the paper method](../reference/paper-method.md) before their first paper, including one produced here. Ask for the actual authors, author details to publish and the human review to record. Confirm the licence and explain the local changes, access, resource use and cleanup. The run does not pause for these decisions.

The optional UTF-8 JSON file has these defaults.

```json
{
  "authors": [],
  "licence": "CC-BY-4.0",
  "human_review": {"status": "none", "reviewers": [], "notes": ""},
  "parallel": 8,
  "tex": null
}
```

Use the defaults only where they reflect the user's decisions. **Authors, licence and human review are fixed for this run.** Only `parallel` and `tex` can change on continuation.

* Each author needs a nonempty `name`. Include only supplied fields. Optional `address` and `email` appear on the title page. Optional `orcid` and `github` go into `lean/formalization.yaml`. Use a bare ORCID iD or its orcid.org URL and a GitHub login. The program does not verify identities. An empty author list is possible if the user wants one. Report what that leaves unfinished for submission.
* Record what people actually checked. Ask whether and how to describe any human comparison of the Lean statement with the problem. Do not infer a review status from permission to start research. `none` omits reviewers and notes from the public review information. Other statuses include `self-assessed`, `peer-reviewed`, `author-verified` or a nonempty description. Give reviewer names in `reviewers` and scope in `notes`.
* `licence` is an SPDX identifier with a corresponding text in `finalize/licences/`. The skill ships `CC-BY-4.0`. Check the suitability of the material for distribution with the user.
* `parallel` is a positive session limit across the stages, including paper sessions. `tex` can be a command array. Follow [Paper](paper.md) for engine selection, output requirements and the title page's character restrictions. Check the spelling of any replacement rendering with the user.

Sessions run unattended with the account's command and file access. Writing and checking use the first common and first review model choices respectively. Source work uses the configured literature tools. Obtaining missing or mismatched exemplar papers can require network access. A private broker builds the copy, even when the instance shares a broker. These sessions draw separately on accounts and do not appear in runner `usage`. Temporary files including CLI logs are normally deleted at completion.

## Check the environment and launch

Choose a package name matching `[a-z0-9][a-z0-9-]*`. Check the intended repository, `solved/<name>/` and `.skill-workspace/finalize-<name>/` before starting. An existing package normally blocks a new run. A work folder with `state.json` can resume a previous run. **A new start can remove an existing work folder without state**, including earlier reports. Preserve any material the user needs before reusing the name.

Check for PyYAML in the invoking Python, a working TeX command, the exemplar collection, Git history back to the initial commit, the Lean version command and the required Lake project. For a project the package uses `lean-toolchain`, `lakefile.toml` and `lake-manifest.json`. Git dependencies must be available at their pinned revisions for the build. Check the definition modules imported by the original root. They must remain as posed and have no unresolved proofs, including private holes. A proof elsewhere cannot remove a hole in one of those fixed modules.

Using the installation and instance variables from Operations, set `$name` and `$config` to the chosen name and configuration path. Omit `--config` if all defaults apply.

```powershell
python "$skill/runtime/finalize.py" $instance --name $name --config $config
```

This is a long foreground command. Run it with enough time or in the background with output captured outside the work folder. Record the exit status and final stderr. The same command continues a stopped run. There is no `--resume` option here.

## Follow the run and recover a stop

Set `$work` to the absolute work folder. Follow `log.json` there for steps, checks and completed calls, and `decisions.md` for choices and their reasons. While available, inspect `sessions/` for the actual prompts and outputs. For quiet periods check the broker with `python "$skill/runtime/lean_broker.py" status $work`. Draft and paper sessions have their own logs under `draft/` and `paper/`. See `refused` and `refused_until` in each relevant log. Provider waits can last hours and use up to twelve retries on the same model. Runner `unblock` does not release them.

| Outcome | Action |
|---|---|
| Exit 1 | Read the refusal on stderr. Correct the inputs, prerequisites or mismatch with a prior run. A work folder can already exist. |
| Exit 2 with `usage:` | Correct the invocation. A preexisting report describes an earlier run. |
| Exit 2 with a new report path | Read `report.md`, including the failed step, what the check found and **What to do**. Give the user that advice. Check for an already moved package if final placement was interrupted. |
| Interruption with no new report | Check process completion, saved state and logs. A report on disk can be stale. |
| Exit 0 | Verify the package, listing and remaining files. Read the evidence below before reporting completion. |

On continuation use the same instance, name and fixed configuration. The pinned commit must still exist. Later edits to the live instance's settings do not update the saved configuration. The command checks recorded products and proceeds from unfinished work, reusing accepted output where applicable. Restore an accidentally modified product to its recorded version. Do not patch a failed product in place. A persistent final check failure can require a program correction or a fresh run. Obtain the user's decision before abandoning a run or removing work.

For a paper failure, follow the current report. A manuscript that failed machine checks or typesetting before its readings finished can be deleted and written again from the draft on restart. After a later failure on a finished manuscript the command can first retry typesetting and repairs, then rewrite on a subsequent restart. Preserve the failed manuscript separately if needed before proceeding. Leave the nested commands to the package process.

## Understand what reached the package

The work leading to the freeze can change the proof. After the freeze, all exposition must fit the fixed library. Use the stage names in the logs to trace a discrepancy.

1. **Selection.** The selector compares routes, chooses a main theorem and a proof of the root and can supply a derivation from a stronger result. A separate reading checks factual claims when completed. Check the selected proof, runner-up and reasons in `decisions.md`.
2. **Library and records.** The command reduces the library, restores needed material, then divides, simplifies, merges and arranges it. Some failed improvements can be discarded while the run continues. Review restored elements, deleted lines and discarded changes. A check restricting edits cannot decide whether each deletion was mathematically appropriate. Inspect record comparisons, corrections, sources and remaining requests.
3. **Draft and freeze.** The draft exposes gaps and possible citations. The library can still be extended in response. The later draft comparison covers gaps and affected statements and formulas, including those linked to reported record disagreements. For every row sent to that comparison, a session must decide whether to keep the text as written, rewrite it or cut it. The run cannot skip that decision. It does not repeat every earlier comparison. The freeze fixes the Lean files, records and paper title.
4. **History and archive.** Alongside library work, the command archives `canon/` and `knowledge/` at the pinned commit. `history/timeline.md` points to records of the wider investigation, including work omitted from the selected proof. Follow those references for what was proposed, published or deferred.
5. **Map and paper.** The map follows the frozen library. The paper uses the adjusted draft and the classification from selection. To finish automatically, the command can remove unsupported passages and restate differing claims. Later comparison findings and layout defects can remain. Read what was removed, restated, retained with reasons or left unsupported.
6. **Documents and checks.** A separate AI session reads the supplied files from a visitor’s perspective when this check runs. The research archive itself and the final checksum list are outside that reading. The README proof outline and the account of how the research reached it can be revised afterward without another independent reading. Findings elsewhere can remain. Check the final texts yourself.

A safeguard that stops every attempt at certain checks can leave them unperformed while production continues. This includes the reading of selection claims, groups of record comparisons, groups of timeline entries, the visitor reading and some paper checks. Missing required production output can stop the run. Use the actual disclosures and verdicts for this package.

## Check and report the delivered files

Verify `solved/<name>/`, the entry under **Solved problems** and the work folder's `report.md`, `decisions.md` and `log.json`. An existing README link to the same package is not refreshed automatically. Check its title and claim. Follow any cleanup notice in the report. A retained state file can call for the same command again after a file lock clears. Other leftover files may need separate cleanup.

Read the report and decisions together with the package README, `paper/paper.tex`, PDF and `paper/correspondence.json`. Tell the user where these are, which commit supplied the research, what the selected proof establishes and what the checks actually covered.

* Report the Lake build, root statement comparison and definition-module check. Give Lean's reported axioms for the root and main theorem. Identify exactly which statements were compared with `Challenge.lean`. That comparison can cover the root alone even when the main theorem differs. The challenge intentionally contains open statements. No independent replay, registry verification or Lean comparator run follows from the build.
* Repeat [the source search](results.md#inspect-the-lean-sources) on **all** `.lean` files under the package's `lean/`. The selected and rearranged proof can differ from the research. Report each consequential match with file, line, effect and whether it was also in the pinned research. If kernel checking is in doubt, give the user the evidence and leave the decision about publication or rebuilding to them.
* Disclose skipped checks, record corrections, missing comparisons, unresolved draft gaps, unaddressed library requests, removed sources and any uncorrected reader findings. Apply [the paper handover checks](paper.md#read-and-hand-over-the-paper) to the surviving files. Use the decisions and report for retained findings and changes made during automatic completion. The original paper log and working materials normally disappear.
* For each source listed as only partly opened or with access unrecorded, identify affected records or proposed specializations. Verify which the final paper actually uses. Check citations, `instance_of`, `instances` and prose. The package process puts retained quotations in the adjusted draft’s `attributions` list. Only a nonempty list enables attribution comparison. If the remaining files do not show that a particular claim was compared, report that limit.
* Check `MANIFEST.sha256` and `knowledge/MANIFEST.md`. The final checks cover frozen hashes, file inventory, text line endings and recognized relative file links in Markdown and HTML. They skip external URLs and fragment targets. Archive member line endings are outside the check. The home-path scan can inspect single gzip, bz2 and xz streams, leaving other compressed contents such as ZIP unchecked. Review changed archive members, whose original hashes can differ, and any account names found as standalone words. These scans cannot establish that every file is safe to distribute.

## Before any external submission

Read the report's registry section with the user. Check missing authors and maintainers, the licence, recorded human review, classification codes, earlier public accounts, related formalizations, source relationships and any endorsements. Agreement of statements cannot establish authorship, priority or how a proof was obtained. For a source-based result, confirm evidence for at least one qualifying relationship such as `formalizes`, `adapts` or `independently-proves`. A background citation or an unresolved relationship does not establish one.

Flag challenge size, imports, allowed axioms and Lean release issues even if packaging succeeded. Review the current registry requirements before any authorized submission. The intended submission is a separate repository with this package at its root and `lean` as its project directory. Committing, publishing and submitting are separate user decisions.

If the user decides to replace a completed package, preserve the reports they need. Remove the old package and its exact listing together only with authorization. Reusing the name otherwise risks a stale listing or a refused start. A manual change invalidates the corresponding manifest entry and can invalidate the proof and document checks.
