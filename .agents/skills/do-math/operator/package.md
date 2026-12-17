# Preparing a local publication package

A publication package presents a proof of the root in a Lean library and an accompanying paper. A dependency map shows how the results fit together. A timeline and archive document the wider investigation.

The archive preserves the research at a particular Git commit. Editors can simplify the proof selected for the package or develop a different argument. Check the finished proof separately from the history of the research.

In the repository containing this skill, `runtime/finalize.py` writes the package to `solved/<name>/` and adds a listing to `README.md`. It leaves those changes in the working tree. Committing them, pushing them or submitting the package to a registry requires separate authorization.

## Identify the research to package

Follow [Operations](../reference/operations.md) to identify the instance and [Results](results.md) to check the proof. Packaging requires `formal_proved` at the selected commit. If the result is `formal_refuted`, you can produce a [paper](paper.md) on the refutation.

Normally, wait for the runner to finish. If the user wants a package sooner, explain which version it will cover. A new run takes the research from the instance’s current Git commit (`HEAD`), excluding uncommitted research and later publications. It reads `settings.json` from the working directory. Check both the commit and the settings, including the location of any [local dependencies](#check-what-the-package-will-copy).

If you’re returning to an unfinished package, use the original instance and installation. Before [continuing the run](#continue-a-package-run), check which commit and configuration the command saved.

## Resolve the user's choices before starting

Before the user’s first paper, including one produced here, have them read and confirm [the paper method](../reference/paper-method.md). Agree on the authors, the details to publish about them, the licence and the account of any human review.

Explain what will change in the repository, which accounts and resources the command will use and which files cleanup will remove. The command runs unattended from the start.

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

Use the defaults only where they reflect the user’s decisions. **Authors, licence and human review are fixed for this run.** Only `parallel` and `tex` can change when you continue it.

### Confirm who will be named and what they checked

For each author, supply a nonempty `name`. Include other fields only if the user provides them. The optional `address` and `email` appear on the title page. The optional `orcid` and `github` go into `lean/formalization.yaml`. Use a bare ORCID iD or its orcid.org URL and a GitHub login.

The program also lists every author under `project.responsible_maintainers`. Confirm with the user that the authors will take on that responsibility. The configuration has no separate list of maintainers. If the authors and maintainers differ, explain this limitation before proceeding and flag the mismatch for correction before submission.

The program doesn’t verify identities. If the user chooses an empty author list, tell them that the package will name neither authors nor responsible maintainers. Both are required for registry submission.

When describing human review, distinguish a check of the Lean statement against the problem from a check of the argument. Permission to launch research tells you nothing about either check. Identify the version each person read and ask what the user wants to publish about the review.

* With `status` set to `none`, the public README records no human review and the YAML uses `agent-reviewed` with an explanation of its scope. Both omit any supplied human reviewers and notes.
* For any other nonempty `status`, the program includes that text, `reviewers` and `notes` in the YAML. Supply names and a description of the review that are also suitable for publication in the README.

For `licence`, give the SPDX identifier for the project licence. Check that `finalize/licences/` contains the corresponding text. The skill includes `CC-BY-4.0`. Confirm with the user that the material is suitable for distribution. Bundled libraries can have separate terms.

### Plan for the work and its cost

Set `parallel` to a positive integer to limit concurrent sessions across all stages, including paper sessions. To specify a TeX command, supply it as an array in `tex`. See the [paper guide](paper.md#set-the-title-page-and-typesetting) for engine selection, required output and the characters supported on the title page. If a name needs a different spelling for TeX, confirm it with the user.

Sessions run unattended with the account’s command and file access. The research runner’s `usage` totals omit this work. Source checks use the configured literature tools. Fetching missing exemplars or replacing copies that differ from the manifest may require network access.

A private Lean broker builds the package even if the research instance shares a broker. It keeps the instance’s Lean commands, working directory, environment, cache epoch and allowed axioms. It uses the [default scheduling budgets](../reference/lean-broker.md#settings) for the package, so check what else is running on the machine before committing resources.

On completion, the command normally removes temporary files, including the individual session logs. The work folder retains `report.md`, `decisions.md` and `log.json`.

## Check the environment and launch

Choose a name matching `[a-z0-9][a-z0-9-]*`. In the repository containing this installation, check both `solved/<name>/` and `.skill-workspace/finalize-<name>/`. The first holds the package. The second is the work folder, where the command records its progress.

An existing package normally blocks a new run. If the work folder contains `state.json`, [check the saved run](#continue-a-package-run) before repeating the command. **Without `state.json`, starting a new run can delete the work folder**, including earlier reports. Preserve anything the user needs before reusing the name.

### Check the accounts

For a new run, read the instance’s `settings.json`. For a continuation, read the copy in the work folder. Check the model and effort for each task.

* `models[0]` handles writing, including the review that decides how to divide the library among editors.
* `roles.review[0]` handles independent readings, comparisons and source checks. Omitting `roles` keeps the [default role settings](start.md#choose-capacity-and-models). If you supply a `roles` map without `review`, the checks use `models[0]` too.

The same choices apply to the package’s draft and paper.

Use the provider in each model name to find `cli.codex` or `cli.claude` in the settings. Check which account each client will use in the launch environment.

Make sure the user’s permission covers the additional unattended access and account use for packaging, including the paper. Approval of the research or confirmation of the paper method alone is insufficient. Obtain any missing permission before proceeding.

### Check the build requirements

Check that PyYAML is available to the Python interpreter running the command. Verify the TeX command, [exemplar collection](../exemplars/README.md), Git history back to the initial commit, Lean version command and library dependencies.

* If the library needs only Lean, the package can derive the toolchain from the version output.
* For external dependencies, check that `lean.cwd` points to the Lake project with `lean-toolchain`, `lakefile.toml` and `lake-manifest.json`. Without the manifest, the command assumes there are no project dependencies. Git dependencies must be available at their pinned revisions for the build.

Check every module **in the research library** that the root module imported in the first commit, directly or indirectly. Each file must still match the original. Its theorems must use only the allowed axioms, and even private proofs must be complete. A separate proof elsewhere in the library can’t fill a gap in one of these fixed modules.

### Check what the package will copy

For every `path` dependency in `lake-manifest.json`, including inherited ones, follow `dir` from the Lake project folder. Check that the paths in the TOML files agree with the manifest. The command checks the local libraries at startup and reads them again when it freezes the library for publication. **Uncommitted changes in these folders can enter the package.**

Review the files that will go into `lean/local-packages/<name>/` and confirm permission to redistribute them.

* The command copies `lakefile.toml` and adjusts local dependency paths for the published layout.
* For each `lean_lib`, check the root modules and every `.lean` file below them, even those the proof never imports. Allow for `srcDir` in both the package and the library. Each file must begin with `module` after any opening comments and fit within 10,000 lines.
* The command also copies top-level files named `LICENSE`, `LICENCE`, `COPYING`, `NOTICE`, `NOTICES`, `THIRD-PARTY-NOTICE` or `THIRD-PARTY-NOTICES`. It ignores case, accepts underscores in place of hyphens and allows a suffix beginning with a dot, hyphen or underscore, as in `LICENSE-MIT` or `THIRD_PARTY_NOTICES.md`. Check for unrelated files with matching names and for terms recorded elsewhere.

Check that the files are readable as UTF-8 and that relative links in notices will still work in the package. If a library needs a custom `lakefile.lean`, additional build inputs or files the user wants to keep private, consider a pinned Git dependency that readers can obtain. Follow [the maintenance procedure](recovery.md#prepare-for-cleanup-or-a-change-of-lean) before changing a library used by an instance.

### Start the command

Use `$skill` and `$instance` from [Operations](../reference/operations.md). Set `$name` to the package name and `$config` to the configuration path. Omit `--config` if all defaults apply.

```powershell
python "$skill/runtime/finalize.py" $instance --name $name --config $config
```

Allow time for a long foreground run. If you run the command in the background, capture its output outside the work folder. Record the exit status and final stderr. After an interruption, [check what the command saved](#continue-a-package-run) before repeating it. There’s no `--resume` option.

## Monitor the run and respond to interruptions

Set `$work` to the absolute path of `.skill-workspace/finalize-<name>/` under the repository root. Follow `log.json` for completed steps, checks and calls. Read `decisions.md` for editorial choices and the reasons behind them. Inspect the actual prompts and outputs in `sessions/` while they’re available.

During a quiet period, check the broker with `python "$skill/runtime/lean_broker.py" status $work`. For a delay in a model session, check the log for that stage. The draft and paper have separate logs under `draft/` and `paper/`.

Work on the archive and timeline can proceed alongside edits to the proof. If several steps fail, the report describes one failure. Check `log.json` for others.

For a usage, capacity or credit limit, look for `refused` and `refused_until` in the session log entries. The command can retry the same model up to twelve times, recreating the session folder each time. If the provider gives no reset time, each wait lasts `retry_max_seconds`. The waits can add up to hours. The runner’s `unblock` command has no effect here.

| Outcome | Action |
|---|---|
| Exit 1 | Read the refusal on stderr. Correct the inputs, prerequisites or mismatch with a previous run. A work folder may already exist. |
| Exit 2 with `usage:` | Correct the command line. Any preexisting report describes an earlier run. |
| Exit 2 with a new report path | Read `report.md` for the failed step, the reason and the recommended action. Explain that advice to the user. If the command stopped during final placement, check whether the package has already moved to `solved/`. |
| Interruption with no new report | Check whether the process has ended and inspect the saved state and logs. A report on disk may be out of date. |
| Exit 0 | Verify the package, listing and remaining files. Review the evidence described below before reporting completion. |

### Continue a package run

Before repeating [the command](#start-the-command), compare the saved run with the one the user wants to continue.

* In `state.json`, look under `run` and compare `instance`, `name` and `commit` with the intended research. The pinned commit must still exist.
* Supply the same authors, licence and human review in the package configuration. The command reads `parallel` and `tex` from the current invocation. Omitting either restores its default.
* The copy of `settings.json` in the work folder supplies the models and Lean environment. Editing the live instance’s settings leaves this copy unchanged. If the freeze is unfinished, [recheck the local libraries](#check-what-the-package-will-copy) at the paths the saved settings lead to.

Preserve any evidence you need from failed steps before restarting. The command can clear their outputs and replace the corresponding entries in `decisions.md`.

The command skips completed steps. Before running an unfinished step, it compares the saved inputs listed for that step with their hashes in `state.json`. Even within an unfinished step, a session may already have produced usable work. If the prompt and supplied files still match, the command can reuse the session’s accepted output after checking its hash.

Restarting doesn’t recheck every earlier file. If a required file was lost or changed accidentally, restore the version that passed the check. If you can’t recover it, preserve the work and explain the problem to the user. A persistent failure of the final checks may require a program correction or a fresh run. Obtain the user’s decision before abandoning a run or removing work.

If the paper failed, follow the current report and let `finalize.py` manage the paper on restart. **Preserve any manuscript you need before restarting.**

If the writing run ends with failed machine checks or typesetting, a restart deletes the manuscript and writes it again from the draft. If the closing pass leaves either failure open, the first restart retries the checks, typesetting and repairs. If they fail again, the next restart replaces the manuscript.

## Understand what reached the package

To see how the argument in the package took shape, trace the selected proof from the saved research commit through the editors’ revisions. At the **freeze**, the Lean library, records and paper title become fixed. Compare the final paper and map with that version. Use the stage names in the logs to trace any discrepancies.

### Selection and the original proof

The selector chooses a main theorem and a proof of the root. Among arguments that meet the research standards, the selector gives priority to insight, then considers elegance and brevity. Read `decisions.md` for the choice, any runner-up and the reasons for the ranking.

The selector draws possible main theorems from `digest.md`. Each needs an accepted proof of its own, complete in Lean using only the allowed axioms, with all its premises from the canon settled. A theorem other than the root can meet these conditions even if a conflict excludes its statement from settlement.

The command checks the proposed ways to derive the root from a main theorem. Only the selected option has to pass. A failed option may still appear in the comparison, even as the runner-up. If you can’t verify that an alternative passed, describe it as a proposal.

Check whether an independent reader examined the factual claims in the first decision. A correction can prompt a second decision even if the ranking stays the same, for example when it affects text that will appear in the package. The reader’s findings and option IDs refer only to the first decision. There’s no further independent reading of the selection.

If the main theorem and the root have different Lean names, the selected argument must show how the root follows from the main theorem. The selector may use the root declaration’s existing proof or supply a new derivation.

Read the argument the package actually uses. The command follows references in proofs, definitions and statements, so even a mention of the main theorem in a statement can satisfy the dependency check.

When a separate theorem leads the package, check which proof actually settled the root during the research. The selector may keep a different proof in the root declaration. The command checks that proof for completeness, allowed axioms and a link to the main theorem. It doesn’t require that particular proof of the root to have been accepted.

To explain what the research established, open [the chosen theorem’s view](results.md#read-a-proof-in-context) in the research instance. Use the current view if the research still matches the saved commit and the allowed axioms in force at selection. Otherwise, look for a view saved under those conditions. If neither is available, say which judgments you could verify and what remains uncertain about the theorem’s status at selection.

Compare `this proof` with the full `statement` line. The label `contested` can appear even when one side was settled. If the line says `both sides excluded from settlement`, report that the research settled neither side. Neither could serve as a premise for settling another statement. Judge the proof in the finished package separately.

### Library edits, draft and freeze

The program reduces the library to the declarations it identified for the selected proof. If the reduced library fails to build or contains unfinished proofs, an editor can restore missing declarations and delete unusable material.

Look in `decisions.md` for the names of restored declarations and the lines the editor deleted. The program checks that the public declarations it kept are intact. It compares the remaining lines with the source before reduction, ignoring blank lines and trailing spaces. You still need to judge whether the deletions were justified.

A reviewer divides the reduced library among editors who simplify the proofs in parallel. The program allows up to two attempts per part. If it rejects the first submission, a new editor receives the reasons.

The program builds each part’s changes separately and compares the root, the main theorem and what their statements rest on with the library before the edit. If the combined library fails its checks, the program tries adding one part at a time. It can discard a part that fails or touches a file another part already changed. A later editor can rearrange the library by subject.

Check which simplifications and changes of organization survived. For each changed declaration, compare the written record with the revised Lean statement and proof. Read the independent comparisons, corrections and outstanding requests.

#### What the draft still needs

While the working files are available, open `draft/draft.json`. Look under `gaps` for what the planned argument still needs and under `citations` for requests to search for sources. Only requests naming declarations still in the library go to the source reader. Check what the reader found and how the manuscript uses it.

Before the freeze, editors can extend the library in response to gaps, requests from record writers and findings about sources. A source may establish the exact result or prove a more general theorem. Check whether the paper can cite the result directly, needs a further deduction or must supply a proof of its own.

The draft comparison revisits each gap and the affected statements and formulas, including those linked to reported disagreements in the records. The reader compares them with the revised library and decides what to keep, rewrite or cut. Earlier comparisons of unaffected passages stand.

A rewrite changes the text of a numbered statement or formula in the draft. A gap with `kind` set to `assertion` requests a claim separately, for example a step two proofs need. For such a request, check `closed_by` in the adjusted draft for the supporting declaration. Only the comparison file contains any proposed replacement wording. Cleanup normally removes that file. Check what the manuscript actually says.

### Research history and archive

While the editors work on the library, the command archives `canon/` and `knowledge/` at the saved commit. The timeline in `history/timeline.md` points to records of the wider investigation, including work omitted from the selected proof. Follow those references to distinguish what researchers proposed, what the runner published and what it deferred.

For a change of verdict, [match the finding to the proof](results.md#check-which-proof-a-finding-affects) by following the archived publications in order. Distinguish the judgment at the time of the event from the one at the saved commit. Later research may have changed it again.

For a request to withdraw an answer or reopen a question, use the guide at the start of the timeline to check which answers still stood when the review appeared. Include any answers inherited through a merge.

### Exposition and independent checks

The map follows the frozen library. The paper uses the revised draft and the MSC 2020 subject codes the selector chose for the registry (`registry.msc2020` in the selection decision).

Once the library is frozen, the writers have to bring the paper into agreement with it. In the closing pass, the command can remove unsupported passages and restate claims that differ from their declarations. Check what the editors removed, restated or kept, why they kept it and which mathematical or layout problems remain.

When the visitor check runs, a separate AI session reads the proposed package as a visitor would. It sees neither the research archive itself nor the final checksum list. A writer can then revise the README’s proof outline and account of the investigation without another independent reading. Findings about other files may remain unresolved.

Check which version each reader saw and read the final texts yourself. An inherited record may never have gone to a new reader, and a citation may have changed after comparison.

If a safeguard stopped every attempt at a reading, check the report for the effect on this package. Production can continue despite skipped checks of the selection, records, timeline, proposed package or paper. If a required task produces no usable output, the run can stop.

## Check and report the delivered files

Verify `solved/<name>/`, the listing under **Solved problems** in the repository README and the work folder’s `report.md`, `decisions.md` and `log.json`. Check the title and claim in the listing. The command leaves an existing link to the same package unchanged.

Read any cleanup notice in the report. If a lock prevented removal of `state.json`, resolve the problem and repeat the same command to retry cleanup. Other files left behind may need separate cleanup.

Read the report and decisions alongside the package README, `paper/paper.tex`, the PDF and `paper/correspondence.json`. Tell the user where to find these files, which commit supplied the research, what the selected proof establishes and what the checks actually covered.

### Check the Lean claims

Tell the user whether the Lake build succeeded, whether the statement of the root matches the original and whether the original definition modules stayed intact. Give the axioms `Check.lean` reported for the root and main theorem. The registry file lists their combined axioms under `status.axioms`.

If the report flags a difference from the index made before the freeze, compare the dependencies used in the two builds. For example, the research environment can load a previously compiled library while Lake rebuilds its current sources for the package. Report which versions you could identify and how the difference affects the proof.

The package takes `Challenge.lean` from `canon/Challenge.lean` in the first commit. The original theorem still has an open proof, so a successful build of that file alone says nothing about whether it holds. If a different theorem leads the package, the command may append its statement with an open proof too.

Check which statements the command actually compared with the frozen library. It may have compared only the root even if the file contains both statements. A successful build doesn’t show that anyone independently replayed the proofs, verified the package with the registry or ran the Lean comparator.

Repeat [the source search](results.md#inspect-the-lean-sources) on **all** `.lean` files under the package’s `lean/`. For each consequential match, report the file, line and effect. Say whether it also appeared in the pinned research. For a match in a bundled library, check the original dependency instead. The program’s comparison with the first commit excludes external dependencies.

If kernel checking is in doubt, give the user the evidence and leave the decision about publication or rebuilding to them.

### Report gaps in the records and paper

Disclose skipped checks, record corrections, missing comparisons, unresolved draft gaps, unaddressed library requests, removed sources and any uncorrected reader findings. Apply [the paper handover checks](paper.md#read-and-hand-over-the-paper) to the surviving files. The original paper log and working materials normally disappear. Use the decisions and report to identify retained findings and changes made during automatic completion.

Check each reported removal against the final manuscript. Several findings may quote the same passage. A removal establishes that the quoted text was absent from the running text checked at that step. A displayed formula can remain inside a proof after the outside references disappear. A later repair can also restore a passage.

A bibliography entry marked `verified` means the source reader identified the work in a registry. To see which passages the reader actually checked, look in the literature sections of the records. If access was partial or unclear, identify the affected records and proposed specializations.

Check citations, `instance_of`, `instances` and the prose to see which results the paper actually uses. Check the argument in the final Lean library too. The proposed relationship to a source may predate edits to the proof.

The package process puts retained quotations in the adjusted draft’s `attributions` list. Only a nonempty list enables comparison of attributions. Detailed source checks and earlier skip notices can disappear during cleanup. If the remaining files don’t show that a particular claim was compared, report that limit.

### Verify the files and check what they disclose

Check any libraries in `lean/local-packages/` against the [files you reviewed before launch](#check-what-the-package-will-copy). Report any private material, missing notices or uncertainty about redistribution before sharing the package.

Check `MANIFEST.sha256` and `knowledge/MANIFEST.md`. The final checks cover frozen hashes, the file inventory, text line endings and recognized relative file links in Markdown and HTML. They leave external URLs, fragment targets and line endings inside the archive unchecked.

Compare the archive’s SHA-256 with the value in `knowledge/MANIFEST.md`. Then review the files the manifest lists as changed. The archive process replaces the packaging account’s name in matching home-directory paths. This can change a file’s hash even though the research record still gives the hash of the file at the saved commit.

Review any account names reported as standalone words. The search for home-directory paths can inspect individual gzip, bz2 and xz streams. Other compressed contents, including ZIP files, may go unchecked. These scans can’t establish that every file is safe to distribute.

## Before any external submission

Review the report’s registry section with the user. Check the authors and maintainers, any missing names, the licence, the scope of human review, classification codes and endorsements.

Check earlier public accounts, related formalizations and the relationship to each source. The selector worked from the supplied research. An empty `related_formalizations` list doesn’t establish that no earlier formal proof exists.

If the main theorem differs from the root, trace the publication history of each before interpreting the package’s account of origin. Matching statements alone can’t establish authorship, priority or how a proof was obtained.

For a result based on a source, confirm the evidence for at least one qualifying relationship such as `formalizes`, `adapts` or `independently-proves`. A background citation or an unresolved relationship doesn’t establish one.

Flag issues with the size or imports of the challenge, the allowed axioms and the Lean release even if packaging succeeded. Check the registry’s current requirements before any authorized submission. The intended submission uses a separate repository with the package at its root and `lean` as the project directory. Committing, publishing and submitting are separate user decisions.

If the user decides to replace a completed package, preserve the reports they need. Remove the old package and its exact listing together only with authorization. Otherwise, reusing the name risks a stale listing or a refused start. A manual change invalidates the corresponding manifest entry and can invalidate the proof and document checks.
