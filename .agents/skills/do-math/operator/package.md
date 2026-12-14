# Preparing a local publication package

A publication package presents a proof of the root in a Lean library and an accompanying paper. A dependency map shows how the results fit together. A timeline and archive document the wider investigation.

The archive preserves the research at a particular Git commit. When preparing the library, editors can simplify the selected proof or develop a different argument. Check the finished proof separately from the history of the research.

In the repository containing this skill, `runtime/finalize.py` writes the package to `solved/<name>/` and adds a listing to `README.md`. It leaves those changes in the working tree. Committing them, pushing them or submitting the package to a registry requires separate authorization.

## Identify the research to package

Use [Operations](../reference/operations.md) to identify the instance and [Results](results.md) to check the proof. Packaging requires `formal_proved` at the selected commit. If the result is `formal_refuted`, you can produce a [paper](paper.md) on the refutation.

Normally wait for the runner to finish. If the user wants a package sooner, explain which version it will cover. A new package run uses the research at the instance’s current Git commit (`HEAD`). It omits uncommitted research and later publications, but reads `settings.json` from the working directory. Check both the commit and the settings that will apply.

If you’re returning to an unfinished package, use its original instance and installation. To [continue a run](#continue-a-package-run), first check which commit and configuration it saved.

## Resolve the user's choices before starting

Have the user read and confirm [the paper method](../reference/paper-method.md) before their first paper, including one produced here. Agree on the authors, the details to publish about them, the licence and the account of any human review. Explain what will change in the repository, which accounts and resources the command will use and which files cleanup will remove. The command runs unattended from the start.

You can supply these choices in a UTF-8 JSON file. The example shows the defaults. Keep the configuration outside the work folder so you can use it again if the run stops.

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

### Confirm who will be named and what they checked

For each author, supply a nonempty `name` and only the other fields the user provides. The optional `address` and `email` appear on the title page. The optional `orcid` and `github` go into `lean/formalization.yaml`. Use a bare ORCID iD or its orcid.org URL and a GitHub login.

The program lists every author under `project.responsible_maintainers` too. Confirm with the user that the authors will take on that responsibility. The configuration has no separate list of maintainers. If authors and maintainers differ, explain the limitation before proceeding and flag the mismatch for correction before submission.

The program does not verify identities. If the user chooses an empty author list, tell them that the package will name neither authors nor responsible maintainers. Both are required for registry submission.

For human review, distinguish checking the Lean statement against the problem from checking the argument. Identify the version each person read and ask what the user wants to publish about the review. Permission to launch research provides no evidence of human review. A review of the original research covers only the version the reviewer saw.

* With `status` set to `none`, the public README records no human review and the YAML uses `agent-reviewed` with an explanation of its scope. Both omit any supplied human reviewers and notes.
* For any other nonempty `status`, the program carries that text, `reviewers` and `notes` into the YAML. Supply names and a description of the review suitable for publication in the README too.

Set `licence` to an SPDX identifier with a corresponding text in `finalize/licences/`. The skill ships `CC-BY-4.0`. Check the suitability of the material for distribution with the user.

### Plan for the work and its cost

Set `parallel` to a positive integer to limit concurrent sessions across all stages, including paper sessions. To specify a TeX command, supply it as an array in `tex`. See [Paper](paper.md#set-the-title-page-and-typesetting) for engine selection, required output and the characters supported on the title page. If a name needs a different spelling for TeX, confirm it with the user.

Sessions run unattended with the account’s command and file access. The research runner’s `usage` totals omit this work. Source checks use the configured literature tools. Obtaining missing exemplars or replacing copies that differ from the manifest can require network access.

A private Lean broker builds the package even when the instance shares a broker. It keeps the Lean commands, working directory, environment, cache epoch and allowed axioms from the instance. It uses the [default scheduling budgets](../reference/lean-broker.md#settings) for the package, so check what else is running on the machine before committing resources.

On completion, the command normally removes temporary files, including the individual session logs. The work folder retains `report.md`, `decisions.md` and `log.json`.

## Check the environment and launch

Choose a name matching `[a-z0-9][a-z0-9-]*`. In the repository containing this installation, check both `solved/<name>/` and `.skill-workspace/finalize-<name>/`. The first holds the package. The second is the work folder, where the command records its progress.

An existing package normally blocks a new run. If the work folder contains `state.json`, [check the saved run](#continue-a-package-run) before repeating the command. **Without `state.json`, a new start can delete the work folder**, including earlier reports. Preserve anything the user needs before reusing the name.

### Check the accounts

For a new run, read the instance’s `settings.json`. For a continuation, read the copy in the work folder. Check the model and effort for each task.

* `models[0]` handles writing, including the review that decides how to divide the library among editors.
* `roles.review[0]` handles independent readings, comparisons and source checks. Omitting `roles` keeps the [default role settings](start.md#choose-capacity-and-models). If you supply a `roles` map without `review`, checks use `models[0]` too.

The same choices apply to the package’s draft and paper.

Use the provider in each model name to find `cli.codex` or `cli.claude` in the settings. Check which account each client will use in the launch environment. Make sure the user’s permission covers the extra unattended access and account use for packaging, including the paper. Approval of the research or confirmation of the paper method alone is insufficient. Obtain any missing permission before proceeding.

### Check the build requirements

Check that the Python interpreter running the command has PyYAML. Verify the TeX command, [exemplar collection](../exemplars/README.md), Git history back to the initial commit, Lean version command and library dependencies.

* For a library needing only Lean, the package can derive the toolchain from the version output.
* For external dependencies, check that `lean.cwd` points to the Lake project with `lean-toolchain`, `lakefile.toml` and `lake-manifest.json`. Without the manifest the command assumes there are no project dependencies. Git dependencies must be available at their pinned revisions for the build.

Check the definition modules imported by the original root. They must remain as posed and have no unresolved proofs, including private holes. A proof elsewhere cannot remove a hole in one of those fixed modules.

### Start the command

Use `$skill` and `$instance` from [Operations](../reference/operations.md). Set `$name` to the package name and `$config` to the configuration path. Omit `--config` if all defaults apply.

```powershell
python "$skill/runtime/finalize.py" $instance --name $name --config $config
```

Allow time for a long foreground run. If you run it in the background, capture output outside the work folder. Record the exit status and final stderr. After an interruption, [check what the command saved](#continue-a-package-run) before repeating it. There is no `--resume` option.

## Monitor the run and respond to interruptions

Set `$work` to the absolute path of `.skill-workspace/finalize-<name>/` under the repository root. Follow `log.json` for completed steps, checks and calls, and `decisions.md` for editorial choices and their reasons. Inspect the actual prompts and outputs in `sessions/` while they’re available.

The archive and timeline can progress alongside edits to the proof. If a step fails, the report describes one failure. Check `log.json` for others.

During a quiet period, check the broker with `python "$skill/runtime/lean_broker.py" status $work`. For a delay in a model session, check the log for that stage. The draft and paper have separate logs under `draft/` and `paper/`.

For a usage, capacity or credit limit, look for `refused` and `refused_until` in the session log entries. The command can retry the same model up to twelve times, recreating the session folder each time. Without a provider reset time, each wait lasts `retry_max_seconds` and the waits can add up to hours. The runner’s `unblock` command has no effect here.

| Outcome | Action |
|---|---|
| Exit 1 | Read the refusal on stderr. Correct the inputs, prerequisites or mismatch with a prior run. A work folder can already exist. |
| Exit 2 with `usage:` | Correct the invocation. A preexisting report describes an earlier run. |
| Exit 2 with a new report path | Read `report.md` for the failed step, the reason and the recommended action. Explain that advice to the user. If the command stopped during final placement, check whether the package has already moved to `solved/`. |
| Interruption with no new report | Check process completion, saved state and logs. A report on disk can be stale. |
| Exit 0 | Verify the package, listing and remaining files. Read the evidence below before reporting completion. |

### Continue a package run

Repeat [the command](#start-the-command) only after comparing the saved run with what the user wants to continue.

* In `state.json` under `run`, compare `instance`, `name` and `commit` with the intended research. The pinned commit must still exist.
* Supply the same authors, licence and human review in the package configuration. The command reads `parallel` and `tex` from this invocation. Omitting either restores its default.
* The work folder’s `settings.json` supplies the models and Lean environment. The command copied and adjusted those settings at first start. Editing the live instance’s settings leaves the copy unchanged.

Preserve any evidence you need from failed steps before restarting. The command can clear their outputs and replace the corresponding entries in `decisions.md`.

The command skips completed steps. Before running an unfinished step, it checks the saved inputs listed for that step against their hashes in `state.json`. Even within an unfinished step, a session may already have produced usable work. If the prompt and supplied files still match, the command can reuse that session’s accepted output after checking its hash.

Restarting does not recheck every earlier file. If a required file was lost or changed accidentally, restore the version that passed the check. If you can’t recover it, preserve the work and explain the problem to the user. A persistent failure of the final checks can require a program correction or a fresh run. Obtain the user’s decision before abandoning a run or removing work.

If the paper failed, follow the current report and let `finalize.py` manage the paper on restart. **Preserve any manuscript you need before restarting.** If machine checks or typesetting failed before the readings finished, the command can delete the manuscript and write it again from the draft. If a later pass failed on a finished manuscript, the command can first retry typesetting and repairs. A further restart after that failure can replace the manuscript.

## Understand what reached the package

To see how the argument in the package took shape, follow the selected proof from the saved research commit through the editors’ revisions. At the **freeze**, the Lean library, records and paper title become fixed. Compare the final paper and map with that version. Use the stage names in the logs to trace discrepancies.

### Selection and the original proof

The selector compares ways to present the solution and chooses a main theorem and a proof of the root. Look in `decisions.md` for the chosen proof, the reasons for selecting it and any runner-up.

Check whether an independent reader examined the factual claims in the first decision. A correction can prompt a second decision even if the ranking stays the same, for instance when it affects text that will appear in the package. The reader’s findings and option IDs refer to the first decision only. There’s no further independent reading of the selection.

The selector receives a list of possible main theorems in `digest.md`. Each needs its own accepted proof, complete in Lean using only the allowed axioms, with all its canon premises settled. A theorem other than the root can meet those conditions even if a conflict excludes its statement from settlement.

The selector proposes ways to derive the root from a main theorem. The command checks each option and requires the selected one to qualify. An option that failed can still appear in the comparison, even as the runner-up. If you can’t verify that an alternative passed, describe it as a proposal.

If the main theorem has a different Lean name from the root, the selected argument must show how the root follows from it. The selector can use the root declaration’s existing proof or supply a new derivation. Read the argument the package actually uses. The command follows references in proofs, definitions and statements, so a mere mention of the main theorem in a statement can satisfy its dependency check.

When a separate theorem leads the package, check which proof actually settled the root in the research. The selector can retain a different proof in the root declaration. The command checks that proof for completeness, allowed axioms and a link to the main theorem. It doesn’t require that particular proof of the root to have been accepted.

To explain what the research established, open [the chosen theorem’s view](results.md#read-a-proof-in-context) in the research instance. Use the current view if the research still matches the saved commit and the allowed axioms in force at selection. Otherwise look for a view saved under those conditions. If neither is available, say which judgments you could verify and what remains uncertain about the theorem’s standing at selection.

Compare `this proof` with the full `statement` line. The label `contested` can appear even when one side was settled. If the line says `both sides excluded from settlement`, report that the research settled neither side. Neither could serve as a premise for settling another statement. Judge the proof in the finished package separately.

### Library edits, draft and freeze

Editors start with a reduced library for the selected proof. They restore needed material, split the work among parallel editors and bring the revised parts together. A later editor can rearrange the library as a whole. Some proposed improvements can fail without stopping the run.

Review what the editors restored, deleted or decided against. An automated check can limit which lines an editor changes without establishing that each deletion was mathematically sound. Inspect the record comparisons, corrections, source findings and outstanding requests.

While the work files are available, open `draft/draft.json` in the work folder. Look under `gaps` for what the planned argument still needs and under `citations` for requests to search for sources. Only requests naming declarations still in the library go to the source reader. Check what that reader found and how the final manuscript uses the sources. A request alone doesn’t show that anyone found or cited the source.

Before the freeze, editors can extend the library in response to gaps and source findings. The draft comparison revisits each gap and the affected statements and formulas, including those linked to reported disagreements in the records. The reader compares them with the revised library and decides what to keep, rewrite or cut. Earlier comparisons of unaffected passages stand.

### Research history and archive

While the library is being edited, the command archives `canon/` and `knowledge/` at the saved commit. The timeline in `history/timeline.md` points to records of the wider investigation, including work omitted from the selected proof. Follow those references to distinguish what researchers proposed, what the runner published and what it deferred. For a change of verdict, [match the finding to the proof](results.md#check-which-proof-a-finding-affects) using the archived publications in order. If the verdict has since changed, distinguish the judgment at the saved commit from the one now in force.

### Exposition and independent checks

The map follows the frozen library. The paper uses the revised draft and the MSC 2020 subject codes the selector chose for the registry (`registry.msc2020` in the selection decision). In the final pass, the command can remove unsupported passages and restate claims that differ from their declarations. Comparison findings and layout problems can remain. Check what the editors removed, restated or kept, why they kept it and what still lacks support.

When the visitor check runs, a separate AI session reads the proposed package as a visitor would. It sees neither the research archive itself nor the final checksum list. A writer can then revise the README’s proof outline and account of the investigation without another independent reading. Findings about other files can remain unresolved. Read the final texts yourself.

If a safeguard stops every attempt at a reading, check the report for the effect on this package. Production can continue despite skipped checks of the selection, records, timeline, proposed package or paper. If a required task produces no usable output, the run can stop.

Check which version each reader saw and what changed afterward. An inherited record may never have gone to a new reader, and citation edits can postdate a comparison.

## Check and report the delivered files

Verify `solved/<name>/`, the listing under **Solved problems** in the repository README and the work folder’s `report.md`, `decisions.md` and `log.json`. Check the listing’s title and claim. The command leaves an existing link to the same package unchanged.

Read any cleanup notice in the report. If a lock prevented removal of `state.json`, clear the cause and repeat the same command to retry cleanup. Other leftover files may need separate cleanup.

Read the report and decisions together with the package README, `paper/paper.tex`, PDF and `paper/correspondence.json`. Tell the user where these are, which commit supplied the research, what the selected proof establishes and what the checks actually covered.

### Check the Lean claims

Tell the user whether the Lake build succeeded, whether the statement of the root matches the original and whether the original definition modules stayed intact. Give Lean’s reported axioms for the root and main theorem.

`Challenge.lean` combines the original definitions and root module from the instance’s first commit. It deliberately leaves the root proof open. If a different theorem leads the package, the command can append its statement with the proof left open too. Check which statements the command actually compared with the frozen library. It can compare the root alone even when the file contains both statements. A successful build does not show that anyone independently replayed the proofs, verified the package with the registry or ran the Lean comparator.

Repeat [the source search](results.md#inspect-the-lean-sources) on **all** `.lean` files under the package's `lean/`. The selected and rearranged proof can differ from the research. Report each consequential match with file, line, effect and whether it was also in the pinned research. If kernel checking is in doubt, give the user the evidence and leave the decision about publication or rebuilding to them.

### Report gaps in the records and paper

Disclose skipped checks, record corrections, missing comparisons, unresolved draft gaps, unaddressed library requests, removed sources and any uncorrected reader findings. Apply [the paper handover checks](paper.md#read-and-hand-over-the-paper) to the surviving files. Use the decisions and report for retained findings and changes made during automatic completion. The original paper log and working materials normally disappear.

Check each reported removal against the final manuscript. Several findings may quote the same passage. A removal establishes that the quoted text was absent from the running text checked at that step. A displayed formula may remain inside a proof once outside references are gone. A later repair can also restore a passage.

A bibliography entry marked `verified` means the source reader identified the work in a registry. To see which passages the reader actually checked, look in the records’ literature sections. If access was partial or unclear, identify the affected records and proposed specializations.

Check citations, `instance_of`, `instances` and the prose to see which results the paper actually uses. Check the argument in the final Lean library too. The proposed relationship to a source may predate edits to the proof.

The package process puts retained quotations in the adjusted draft’s `attributions` list. Only a nonempty list enables comparison of attributions. Detailed source checks and earlier skip notices can disappear during cleanup. If the remaining files don’t show that a particular claim was compared, report that limit.

### Verify the files and check what they disclose

Check `MANIFEST.sha256` and `knowledge/MANIFEST.md`. The final checks cover frozen hashes, file inventory, text line endings and recognized relative file links in Markdown and HTML. They leave external URLs, fragment targets and line endings inside the archive unchecked.

Check the archive itself against the SHA-256 in `knowledge/MANIFEST.md`. Then review the files the manifest lists as changed. The archive process replaces the packaging account’s name in matching home-directory paths. This can change a file’s hash, while the research record still gives the hash of the file at the saved commit.

Review any account names reported as standalone words. The search for home-directory paths can inspect individual gzip, bz2 and xz streams. Other compressed contents, including ZIP files, can go unchecked. These scans cannot establish that every file is safe to distribute.

## Before any external submission

Review the report’s registry section with the user. Check the authors and maintainers, any missing names, the licence, the scope of human review, classification codes and endorsements.

Check earlier public accounts, related formalizations and the relationship to each source. The selector worked from the supplied research. An empty `related_formalizations` list does not establish that no earlier formal proof exists. If the main theorem differs from the root, trace the publication history of each before interpreting the package’s account of origin. Matching statements alone cannot establish authorship, priority or how a proof was obtained.

For a source-based result, confirm evidence for at least one qualifying relationship such as `formalizes`, `adapts` or `independently-proves`. A background citation or unresolved relationship does not establish one.

Flag issues with the size or imports of the challenge, allowed axioms and Lean release even if packaging succeeded. Check the registry’s current requirements before any authorized submission. The intended submission uses a separate repository with the package at its root and `lean` as the project directory. Committing, publishing and submitting are separate user decisions.

If the user decides to replace a completed package, preserve the reports they need. Remove the old package and its exact listing together only with authorization. Reusing the name otherwise risks a stale listing or a refused start. A manual change invalidates the corresponding manifest entry and can invalidate the proof and document checks.
