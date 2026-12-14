# Working in Lean

When you write or check a theorem in Lean, compare the statement with the claim you want to establish. Even a complete proof can leave part of the claim open if the statement omits a case you meant to cover.

To try out a proof, work in a copy of the library and send your files to the **Lean broker**, the service that schedules compilation for researchers on the same machine. Use the broker for every compile, including scratch work and work you delegate. Don’t run Lean or Lake directly.

A successful build tells you that Lean accepted the files. Lean can accept a theorem ending in `sorry` whether the record gives a complete written argument or the statement is still a conjecture. To tell whether you have a formal proof, check the declaration and the axioms it depends on. A gap in a lemma you used can leave your proof incomplete too.

## Express the intended mathematics

Start from the definitions and results already available. [Search the canon](canon.md) before beginning each new piece of mathematics. If your briefing already supplies answers for this step, read them in full and search again for any part they leave uncovered.

Use the canon’s terms, names and formulations in your question wherever you can. Explain what you need and include the Lean statement and full names of relevant definitions when you know them. If you haven’t found the relevant terms yet, describe the objects, their relationships and your assumptions. Use what you find to refine later questions.

Compare the hypotheses of promising results with the assumptions you have and use those results by name where they apply. A lemma that proves part of your claim can help you see what remains to prove.

Before developing a missing result, method or construction yourself, check both the canon and the available [literature](literature.md) to see whether someone has already done the work. Build on what you find and develop what’s still missing.

### Find the imported library

Canon search leaves out Lean’s own modules and any libraries configured for the instance, such as Mathlib. Look there too for definitions and lemmas you can use directly.

To find the library sources, look under `settings.lean` in your pack or `input.json`. If you’re working from a briefing, use the locations it gives or look under `lean` in the instance’s `settings.json`. The broker command in your briefing gives the instance path.

* For a Lake project, start in the project folder named by `cwd`. Look under `.lake/packages/`, for example in `.lake/packages/mathlib/Mathlib/`.
* If `command` names an executable in a toolchain’s `bin/` folder, look under `src/lean/` in that toolchain. A launcher or a bare command name may give you no path to the toolchain.

Limit searches to known source directories. A machine-wide scan can run long after your shell stops waiting and delay other sessions.

### Check the scope of the claim

Define new objects in Lean and state your target as soon as you can express it precisely. As you work, give Lean statements for discoveries worth keeping. If an argument stalls, state both what you established and the implication you still need. Explain the evidence, interpretation and open questions in words.

Read each statement back against the mathematics. Check which variables each witness may depend on and what range the evidence covers. If a calculation established positivity for `1 ≤ n ≤ 2000`, include both bounds. Positivity for every positive `n` would be a separate claim.

Pay particular attention to how definitions and types affect boundary cases. If your argument needs `n - 1` to be negative at `n = 0`, writing the subtraction in `Nat` changes the claim. In that type, subtracting one from zero gives zero.

Check new definitions against small cases with known answers and keep the results. A discrepancy can reveal a mistake in the definition. Agreement on a few cases alone cannot justify transferring a result between representations. Establish that they agree over the range you need.

If the root in Lean differs from the problem in words, leave the root unchanged and report the discrepancy with a case that distinguishes them.

### Choose the declaration to use in your proof

When several declarations prove the same statement, the name you use determines which proof Lean relies on. In `view <element>`, the `rests on` line names the canon theorems this proof uses. The status beside each name describes the corresponding statement across **all** its proofs.

For example, a premise can be formally settled even though the declaration named on that line ends in `sorry`. Using that name brings the axiom `sorryAx` into your own proof. Follow the pointer below `rests on` to the declaration that supplies the formal proof. Check that proof and use its name in your Lean argument.

If you’re formalizing an assigned proof, its canon premises were all formally settled when the runner selected it. The proof may still name an unfinished declaration, and the verdicts may have changed since then. Check the current proof and verdict for each declaration you intend to use.

## Work in a copy

Leave the live canon and frozen candidates untouched. Use `commands.canon` to copy the Lean sources into your session’s `work/` folder and `commands.lean` to compile your files.

Find these two command arrays at the end of your pack or in `input.json`. Each starts with the interpreter and script, followed by `<command>` and a folder. Replace `<command>` with the command name alone. Keep the folder in place and append any other arguments after it. Pass each path as a single argument.

* The canon command takes the **session folder**.
* The broker takes the **instance folder**. For submissions, also pass your session ID from the `session` field of `input.json` with `--session`.

If you delegate a compile, assign a separate folder under `work/`. Supply this guide, both command arrays, your session ID, the source locations and the relevant settings.

**Examiners and other delegates** use the commissioning session’s commands and ID. Keep your copies, logs and other files in the folder your briefing assigns you. Use the broker for your own builds and return your findings as directed. The commissioning session handles `commands.prepare` and `commands.verify`.

### Check out the library

Choose a new or empty folder. A relative checkout path starts in the session folder.

```text
python <canon-tool> checkout <session-folder> work/copy
```

As a delegate, keep the commissioning session’s folder in the array and replace `work/copy` with the absolute path of a new folder inside your assigned area.

Save both fields from the response. `checked_out` gives the path to your copy. `revision` identifies the version of the Lean index that goes with it. The files themselves carry no revision label. If a publication overlapped the checkout and the command discarded the copy, check for changes and repeat the checkout.

The `revision` in `commands.updates` counts publications. Publishing a question account alone can advance that count while the Lean index stays at the same revision. Replacing a written proof can advance the index revision even if the Lean text stays the same.

Before relying on published work, including a result you submitted earlier, check the current declaration, module, proof version, argument and verdict. If you need newer sources, make a fresh checkout, carry your edits across and rebuild.

### Add a declaration

The checkout folder is the **module root**. A file’s path below it determines the module name. For example, in a library named `Tri`, the file `Tri/Sums/Bound.lean` defines the module `Tri.Sums.Bound`.

Use the library name given with the root in your pack or listed under `library` in `<instance>/instance.json`. Each folder name below the module root and the filename before `.lean` must consist of ASCII letters, digits and underscores, with no leading digit.

Put new results in new modules. Follow [the canon’s file conventions](canon.md). Begin a module for publication with `module`, use `public import` and write `@[expose] public section`. Keep definitions complete and never declare an axiom, even privately.

For a statement with no proof, use `by sorry`. For a written proof, name exactly the canon premises the argument uses. Give each application on a plain `have` line, such as `have step := tri_succ n`, then end with `sorry`. Lean checks those applications. The runner uses the dependencies it finds to determine settlement. Omitting a premise can make a conclusion appear settled while the premise remains open.

The producer gives the argument in the report or notebook. The peer puts it in the record’s `## Proof` section.

When a new declaration proves an existing statement, the record’s `proves` field names that statement. Lean checks that the two declarations state the same proposition. For a refutation, use `refutes` instead. Lean then checks that the new declaration states the exact negation of the original. For example, if you found a counterexample to `∀ n, P n`, use it to derive `¬ (∀ n, P n)`.

### Can you replace an existing proof?

First check whether the theorem is in a protected module. Every canon module that the root module imported at initialization must stay byte for byte unchanged. This includes indirect imports but excludes the root module itself.

To identify the protected files, use the instance’s first Git commit. Find the root declaration under `entries` in that commit’s `canon/index.json`. Start at its `module` and trace the imports through the `canon/lean/` sources in the same commit.

For a theorem in a protected file, give the new proof a separate name in a new module. Elsewhere you can try a replacement in your copy by changing the proof while preserving the name and statement.

Check how the change affects declarations that use this theorem. A replacement must preserve settlement and formal settlement, and every declaration that was formal must stay formal. If a replacement would lose any of those guarantees, offer the proof under a separate name.

A peer proposes a different argument for an existing theorem through [the candidate procedure](change-format.md) for official review. An organizer can make a private theorem public in place in an unprotected file under the rules in [Organizer output](organizer-output.md).

### Keep kernel checking in force

Lean’s kernel checks proofs, but a program that runs during compilation can add unchecked declarations without leaving a trace in the axiom list. Inspect the source too.

In any code intended for the canon, keep `debug.skipKernelTC` off and don’t introduce programs of your own that run during compilation. Reviewers must exclude candidates that violate this rule.

* Keep experiments that execute code with commands such as `#eval`, `run_cmd`, `run_elab`, `run_meta`, `run_tac` or `by_elab` in separate scratch files or computation evidence.
* Don’t define custom macros, elaborators, tactics or other compile-time code in a canon module. This restriction covers `simproc`, `initialize`, attributes that register such code and `syntax` for your extensions.

You can use imported tactics, attributes, `deriving` and notation. You can also define notation that simply stands for a term.

## Plan the build

A **compile** runs Lean on one file. In a **build**, you name the files you want to check, called the **targets**. The broker also checks the modules they import from your copy of the library, directly or indirectly. It can reuse compiled modules from the instance’s cache.

### Choose the targets

To check how a change affects other modules, include those modules as targets. For example, suppose `Tri.Sums.Bound` imports `Tri.Defs`. Building `Tri/Defs.lean` alone leaves the bound unchecked. Build `Tri/Sums/Bound.lean` to see whether it still compiles with the new definitions.

The broker treats an import as **local** if it finds the corresponding source file under the module root. Put scratch files that need local imports under that root as well. All other imports are **external**. The broker expects the toolchain or a configured library such as Mathlib to supply them.

The broker refuses import cycles and local modules under `Init`, `Lean`, `Std` or `Lake`. It also refuses a build if a local module and an external import share a top-level name.

If the broker says a local module would shadow the library, check for a typo or a missing file. For example, if `Tri/Defs.lean` is missing, the broker treats `Tri.Defs` as external. It then sees a conflict with your local module `Tri.Sums.Bound` because both names begin with `Tri`.

### Keep repeated compiles affordable

Each edit can require Lean to compile the entire file again. You can check related statements together before investing in their proofs. Stable lemmas in separate modules can often be reused from the cache.

Imports can account for much of the cost. If you imported all of `Mathlib` or `Mathlib.Tactic` to find a result, check whether narrower imports suffice. Include the modules that supply tactics and notation. A final `#min_imports` in Mathlib can miss these. See `Mathlib/Tactic/MinImports.lean` for the declaration-level command `#min_imports in`. Rebuild to check the imports you choose.

To find expensive proof steps, use `set_option profiler true` in a working copy. A local `set_option maxHeartbeats 50000 in` can help diagnose a slow tactic but guarantees no particular time or memory use. If a tactic search succeeds, consider keeping the explicit proof term or the `simp only [...]` suggested by `simp?`. Narrowing the hypotheses, for example with `linarith only`, can also reduce the work.

If Lean will compute a mathematical result, weigh and record the computation and its alternatives as [Tools](tools.md) describes before running or delegating it. For example, `decide` can enumerate cases inside a proof and consume substantial memory. For an ordinary compilation check you can go straight to the memory estimate.

### Estimate peak memory

The broker uses your estimate to decide which jobs can run together. An overestimate can delay other work. An underestimate can leave the machine short of memory. The broker imposes no time or memory limit on a running compile.

Estimate the peak private memory of **one compile**, including all its processes. On Windows the measure is private commit charge and on Linux it’s anonymous memory. Choose a figure you’re about 90% confident the compile won’t exceed.

Give `--expect-mb` a positive integer in MiB. For a build, use the largest individual estimate among the modules likely to compile. The broker accounts for concurrency separately.

Start with a recent successful compile of a comparable file. Run `python <broker> status <instance>` and look under `finished` for a job with `kind: compile`, `status: finished` and `exit_code: 0`. A calibration job measures imports alone, and a failed compile may never have reached the expensive step.

Use the job’s `id` with `python <broker> result <instance> <job-ID>` to check the source path, imports and thread count. Use `measured.peak_mb` as a starting point and allow for differences in imports, proof work and threads. Even on a successful run, brief peaks can fall between samples. A peak of zero means there was no usable measurement.

If you have no comparable compile, start by estimating the memory Lean needs just to load the **direct external imports** in the file. The broker calls this the **baseline**. It leaves out local modules and any libraries loaded only through them. A file importing only `Tri.Defs` could still load much of Mathlib through it.

1. In the `status` report, `calibration` gives the path to the broker’s import measurements. If `state_request_answered` is false or the version is unknown, the saved data may describe a different environment.
2. In the calibration file, look under `entries` for a matching set of `imports`. Match `version` and `environment_key` to the status report and `direct` to `launcher.direct`. If your Lean file begins with `module` and has no `import all`, look for `reads` set to `public`. Otherwise use `full`.
3. Use the matching `baseline_mb`. If `estimated` is true, the broker inferred this figure from other measurements. If there’s no usable baseline, use a measurement for similar imports. If neither is available, start with `config.calibration_expect_mb` from broker status or `settings.lean.calibration_expect_mb` from your pack. Say which source you used when reporting the estimate.

Add an allowance for local imports and the work of elaborating the file itself. Depending on `config.threads`, Lean can work on several declarations in parallel. Recent `excess_mb` values in the same entry show how far sampled peaks rose above the baseline, counting zero for peaks below it. These figures can include failed compiles. To see whether recent jobs with those imports finished successfully and did similar work, use `status` and `result` as above. A short rewrite and a large reduction can have identical imports and very different peaks.

For example, a baseline of 1100 MiB plus 350 MiB for local imports and proof work gives 1450 MiB. If another module needs 2100 MiB and that’s the largest estimate, use `--expect-mb 2100` for the build.

## Submit the files and collect the result

Use `build` for files that import local modules. Give the absolute path of your copy as `<module-root>` and name one or more targets relative to it. For a single file with only external imports, you can use `run` with the file’s absolute path.

```text
python <broker> build <instance> <module-root> Tri/Sums/Bound.lean --session <id> --expect-mb <MiB>
python <broker> run <instance> <file.lean> --session <id> --expect-mb <MiB>
```

By default `build` can reuse an earlier compile from this instance, even one made in a different checkout. A cached module can supply compiler output but has no new job or measurement. Add `--fresh-targets` to compile the named targets afresh. The broker can still reuse their dependencies.

Keep the sources unchanged until you have the result. The broker discovers the files when it registers a build, which can be after submission. An edit before launch can cause a job to fail. An edit during compilation may leave you with a successful result for earlier text. Rebuild after an edit before reporting on the revised source.

Lean runs in `settings.lean.cwd` if configured, otherwise normally in the session folder. The broker supplies the thread count.

### Keep the receipt

By default `build` and `run` print a receipt on standard error and wait. Keep both output streams in your working folder. Read long output in portions.

* For a **build**, save the `build` ID. Each module the broker compiles also gets a separate job ID. Use the build ID to follow the whole request.
* For a **single file** submitted with `run`, save the `job` ID.

To get the receipt as JSON on standard output and return immediately, add `--no-wait` to `build` or use `submit` in place of `run`. Exit 0 then confirms submission alone.

### Resume a wait or look up a result

Use `wait` with the same instance and ID to collect compiler output and the final summary. Use `result` to inspect the available record at any stage.

```text
python <broker> wait <instance> <job-or-build-ID>
python <broker> result <instance> <job-or-build-ID>
```

Like `run` and `build`, `wait` accepts `--timeout <seconds>`. Exit 124 with `"timeout": true` ends only the wait. If the shell stops waiting, resume the shell command if possible or use `wait` with the ID. For a timeout from `prepare` or `verify`, repeat that candidate command instead, as explained below.

### Did Lean accept the files?

**If you waited for the compiler**, look for the final `lean-broker:` summary on standard error after `run`, `build` or `wait`. The initial receipt confirms only submission.

Success requires both `status: finished` and `exit_code: 0`. Lean can finish with errors. Conversely, a build that failed before any compile began can show code zero in the summary because no compiler returned a nonzero code.

**If you used `result`**, exit 0 means the lookup succeeded. The record can describe a failed build or work still in progress. For a duplicate, repeat the lookup with the original ID in `duplicate_of`. The waiting client follows that ID automatically.

* For one job, require `status: finished` and `exit_code: 0`.
* For a build, require `status: finished` for the build itself. The record has no overall compiler exit code. Check every row in `modules`. A `cached` row passes. Every other row needs `status: finished` and `exit_code: 0`.

If you resubmit the same work from the same session while it’s running or queued, the broker can identify the request as a duplicate even if you changed the estimate. The original job’s `expect_mb` is the figure to compare with the measured peak.

### Locate a failure

The build summary lists the codes for individual compiles and names `cached` modules separately. The client relays compiler output only for targets. If an import failed, the target may never have run.

Run `result` with the build ID and find the target by module name in `modules`. If its `reason` names a failed dependency, follow that module’s row and continue to the original failure.

* If the row has a `job` ID, look up that ID with `result`. Read `reason` and check `stdout.log` and `stderr.log` under `<instance>/runner/lean/jobs/<job>/` if present. A job can fail before Lean starts and leave no compiler logs.
* If there’s no job ID, check the module’s `reason`. If the broker refused the whole build, check the build’s own `reason`.

For a single file submitted with `run` or `submit`, look in the folder named by `dir` in the final summary. If you have only the receipt, look up its ID with `result`. If the record says `duplicate`, use the original job ID in `duplicate_of` to find the logs under `<instance>/runner/lean/jobs/<job>/`. Otherwise use `dir` from the receipt.

For a finished job the waiting client returns the compiler’s code. For a finished build it returns a nonzero code if any module had one. Read the message and status alongside the code.

| Outcome | What to check |
|---|---|
| `finished` with a nonzero code | Read the diagnostics. Lean may have rejected the source. A negative POSIX signal code or a Windows crash code such as 3221225477 indicates an execution failure. |
| `failed` (waiting client exits with 3) | Read `reason`. The broker may have refused the build, lost the process supervising a compile or failed to obtain usable output. If the source or environment changed while queued, submit the current files again once stable. |
| `cancelled` (waiting client exits with 4) | The check did not complete. A cancellation or execution failure says nothing about the truth of the proposition. |
| Usage message (exit 2) or a client JSON `error` (exit 1) | Check the arguments and paths or recover the submitted ID. Lean itself can return 1, so read the message before treating it as a source error. |

### Check the service or cancel a request

```text
python <broker> status <instance>
python <broker> version <instance>
python <broker> cancel <instance> <job-or-build-ID>
```

**Check the queue.** A record marked `submitted`, `queued` or `running` gives no final result yet. Use `status` to find this instance’s jobs and builds. A queued job’s `waiting_for` can name a job measuring the cost of its external imports. Other instances can be using capacity too. If `state_request_answered` is false, the client could read only saved data. Your request may be missing from that list.

**If there’s no broker**, leave startup to the runner and client. If the operator stopped a shared service, wait for the operator to restore it. Once service resumes, choose how to continue from the evidence you have.

* For a direct submission with a job or build ID, use `wait` with that ID. If `run`, `submit` or `build` failed to reach a broker before issuing a receipt, submit again.
* If you may have missed the receipt, check `status` first. Delegates share your session ID, so use `result` to match the source path or the module root and targets. If the broker didn’t answer, check again before concluding your submission is missing.
* For a candidate check, repeat `prepare` or `verify` to obtain the receipt.

**To check the Lean version**, use the broker’s `version` command. Read both fields even on exit 0. The `version` field gives the result of the startup check. If the check failed, `version` is `null` and `error` gives the reason. During a restart, you can briefly see the previous broker’s result. To confirm the new version, check `version` and `version_error` in a `status` report the new broker answered.

**Cancel only your own work and only if you no longer need it.** Cancelling a duplicate affects the original request. Use the build ID to cancel a build. Cancelling one module’s job can also prevent other modules from compiling. If the reply says `"cancelled": "requested"`, use `wait` to see whether the cancellation took effect. The broker can cancel outstanding jobs when your session ends, so collect results you need before handing over.

## Check a proposed change

A build in your working copy covers only the files it reached. A **candidate check** applies the proposed changes to a copy of the current canon and checks the result. The command depends on your role.

* **Peers and organizers proposing a change** run `commands.prepare` as [the candidate guide](change-format.md) describes. For a Lean change this builds the library with the proposal applied. Read the full result in `output/prepared.json`.
* **Lead reviewers** run `commands.verify` themselves when a frozen candidate offers a complete Lean proof, even if they expect to decline it. A new verification build requests fresh compiles of the changed targets and can reuse dependencies. Read the full result in `work/verify/outcome.json`.

Use the supplied arrays. Both commands accept `--expect-mb` and `--timeout`. The default estimate comes from `calibration_expect_mb`. Allow for `DoMathExtract`, a target that loads proofs to build the structural index and can require more memory than any other file.

### Collect the candidate receipt

Read the command’s response before relying on the receipt on disk.

* On exit 124 with `"waiting": true`, **repeat the same candidate command**. A broker `wait` alone cannot finish the checks or write the receipt. An older receipt may still be on disk.
* On failure, read `errors` or the client’s `error`. If you see only the end of a diagnostic, open the logs it names.
* On success, confirm `ok: true` and inspect `build`. An edit to a question account alone needs no build. A proof replacement triggers a build even when only the written argument changed.

If the candidate files and Lean index revision are unchanged, a repeat can reuse this session’s running build, successful build or compiler rejection. Changing the estimate alone does not force another compile.

If the Lean environment changed, use `result` with the build ID and follow any `duplicate_of`. Compare the build’s `environment_key` with the key in a status report the broker answered. The build record doesn’t include the Lean version, so check it separately against the evidence you saved. Report any uncertainty about which environment the result covers.

### Inspect the declarations

For each theorem in `added` or `replaced`, look up its name under `entries` in the receipt. Compare the theorems in `uses` with the premises the argument actually needs. The list can include definitions and dependencies from auxiliary declarations. `statement_uses` covers references in the type. A successful check cannot tell you whether the Lean body names every premise of a written argument.

An organizer can transfer a proof by rewriting a module. The destination can appear in `retired` without an entry in `replaced`. Follow [Organizer output](organizer-output.md#compare-both-declarations-and-records-again) to check the two declarations and their records.

### Evidence for the lead reviewer

When you confirm a complete Lean proof in a candidate, give the build ID from your latest successful verification as [Review output](review-output.md) requires. A scratch build or a predecessor’s verification cannot supply that receipt.

In a comprehensive review of published work there is no candidate to verify. To confirm a complete Lean proof that no reviewer has verified, check out the canon, build the published module as a target with `--fresh-targets` and identify the build in your finding.

## Decide what the proof establishes

A declaration can have an empty axiom list and still have an unfinished auxiliary proof. Conversely, a proof with no gaps of its own can inherit a forbidden axiom through a lemma it uses. Check both the proof and its dependencies.

### Is the proof complete in Lean?

Inspect the declaration and its auxiliary proofs for unfinished steps. Even an unused helper can count if the index treats it as part of this declaration.

For a published declaration, look under `aux` in the instance’s `canon/index.json`. Each auxiliary name maps to its owner, or to `null` if it has none. If `Tri.bound.aux` maps to `Tri.bound`, a hole in that auxiliary makes `Tri.bound` incomplete. A similar name alone cannot show ownership.

For new work, inspect the helpers in your source. Once a candidate receipt is available, check `lean_proof` in the theorem’s entry. It must be `complete` for the proof to count as formal. A value of `sorry` leaves it incomplete even if Lean reports no axioms.

### Which axioms does this proof use?

Lean follows the declarations the proof actually uses, including private helpers and imported results. Ask for the axioms of the exact declaration you want to check.

For a working proof, create a scratch file under your module root and name it as a target of `build`. Import the module and use `#print axioms` with the declaration name. For example, if `Tri.Sums.Closed` contains `Tri.two_mul_tri`, put these two lines in the file.

```lean
import Tri.Sums.Closed
#print axioms Tri.two_mul_tri
```

Leave off `module` so the check reads the imported proofs. The `build` command finds the module in your copy. For a theorem with an unfinished body such as `by sorry`, expect to see `sorryAx`. If you put `#print axioms` in the theorem’s file instead, remove the line before handing it on and rebuild the final file.

For added or replaced theorems, `prepare` and `verify` print `axioms` by name. For a published declaration, use `view <element>` in `commands.canon`. Read `proof form`, the verdict and the axioms when listed.

### Which axioms does the instance allow now?

The operator can change which axioms the instance allows. The same proof can then gain or lose formal status. Your pack and `input.json` give the list at launch in `settings.lean.allowed_axioms`. To check which list applies now, compare the settings on disk with what the runner has accepted.

1. **Read the current settings.** Find the instance folder in `input.json` under `instance` or in the broker command. Read `lean.allowed_axioms` in its `settings.json`. An explicit list replaces the defaults, even if empty. If the key or the entire `lean` section is absent, the defaults are `propext`, `Classical.choice` and `Quot.sound`. The axiom Lean generates for `native_decide` falls outside the default list. `sorryAx` is never allowed.
2. **Check whether the runner rejected an edit.** Look for `settings_error` in `runner/state.json`. The runner keeps its last valid settings after a rejection. A canon view, `prepare` or `verify` can still use the edited file or fail to read it. A recent edit may also be waiting for the runner to read it.
3. **If the list changed**, compare it with `allowed_axioms` in `knowledge/state.json`. This records what the last saved research view used and can lag behind.

Compare every reported axiom with the list in force before relying on the proof as formal. Repeat the comparison when returning to a proof. If only the allowed list changed, you can reuse the axiom report. If an examination supplied a specific list, distinguish your conclusion under that list from what the instance allows now.

Flag any settings error, unreadable settings or disagreement between lists alongside the proof and its axiom output. Report any conflict between the output and the declaration’s standing in the current view too. Leave settings changes to the operator. If you cannot confirm permission for an axiom the proof uses, identify it and leave the formal check open.

### Does the proof settle the statement?

Check acceptance and the standing of the proof’s canon premises. A proof held for improvement cannot settle its statement, even if formal. One accepted argument, even a written one, settles the statement once its canon premises are settled. If accepted arguments would settle both the statement and its negation, the runner excludes both sides from settlement until the conflict is resolved.

Solving the problem requires a formal proof that itself settles the root or its negation. You still need to judge whether the Lean statement expresses the intended claim.

## What to hand on

The next researcher needs to know exactly which files you checked and what remains open. Save the sources and the output you rely on before cleanup can remove broker logs.

Identify each file and its declarations, giving the checkout revision where applicable. Include the final build or job ID, the outcome and the relevant compiler and axiom output. Mark unfinished files and edits made since the check. Explain which checks remain open and why.

For the last compile of each file, record the estimate, `measured.peak_mb` and `measured.seconds` where available. For a build, look in the module rows for measurements. When a job reports `measured.estimate_ratio`, it gives the sampled peak divided by the estimate. Explain notable differences and mark cached or unmeasured results as such.

If you’re examining work or compiling on another researcher’s behalf, return your findings and the locations of your evidence as your briefing directs. Keep your files in your assigned folder.

Producers leave this evidence with [their report and files](retained-work.md). A submission of part of the work needs its own copy of the evidence for that part. Peers, reviewers and organizers keep working notes in `work/report.md`. When a task changes hands, follow [Taking a task over](taking-over.md) for the report and any notebook. A successor checks which sources the earlier results cover and uses the new session’s ID for new submissions.
