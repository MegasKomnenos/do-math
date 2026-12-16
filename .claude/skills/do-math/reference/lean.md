# Working in Lean

When you write or check a theorem in Lean, compare its statement with the claim you want to establish. Even a complete proof can leave part of the claim open if the statement omits a case you meant to cover.

To try out a proof, work in a copy of the library and send your files to the **Lean broker**. This service schedules compilation for researchers on the same machine. Use the broker for every compilation, including scratch work and work you delegate. Don’t run Lean or Lake directly.

A successful build tells you that Lean accepted the files. Lean can accept a theorem ending in `sorry` whether the record gives a complete written argument or the statement is still a conjecture. To tell whether you have a formal proof, check the declaration and the axioms it depends on. A gap in a lemma you used can leave your proof incomplete too.

## Express the intended mathematics

Start with the definitions and results already available. [Search the canon](canon.md) before beginning each new piece of mathematics. If your briefing already supplies answers for this step, read them in full and search again for anything they leave uncovered.

Use the canon’s terms, names and formulations in your question wherever you can. Explain what you need and include the Lean statement and full names of relevant definitions when you know them. If you’re still learning the terminology, describe the objects, their relationships and your assumptions. Refine later questions with the terms you find.

Compare the hypotheses of promising results with your assumptions. Use the results by name where they apply, even if they prove only part of your claim.

Before developing a missing result, method or construction yourself, check both the canon and the available [literature](literature.md) to see whether someone has already done the work. Build on what you find and develop what’s still missing.

### Find the imported library

Canon search omits Lean’s own modules and any libraries configured for the instance, such as Mathlib. Look there too for definitions and lemmas you can use directly.

To find the library sources, look under `settings.lean` in your pack or `input.json`. If you’re working from a briefing, use the locations it gives or look under `lean` in the instance’s `settings.json`. You can find the instance path in the broker command in your briefing.

* For a Lake project, start in the project folder named by `cwd`. Look under `.lake/packages/`, for example in `.lake/packages/mathlib/Mathlib/`.
* If `command` names an executable in a toolchain’s `bin/` folder, look under `src/lean/` in that toolchain. A launcher or a bare command name may give you no path to the toolchain.

Limit searches to known source directories. A machine-wide scan can keep running long after your shell stops waiting and may delay other sessions.

### Check the scope of the claim

Define new objects in Lean and state your target as soon as you can express it precisely. As you work, give Lean statements for discoveries worth keeping. If an argument stalls, state both what you established and the implication you still need. Explain the evidence, interpretation and open questions in words.

Compare each statement with the mathematics it’s meant to express. Check which variables each witness may depend on and what range the evidence covers. If a calculation established positivity for `1 ≤ n ≤ 2000`, include both bounds. Positivity for every positive `n` would be a separate claim.

Pay particular attention to how definitions and types affect boundary cases. If your argument needs `n - 1` to be negative at `n = 0`, writing the subtraction in `Nat` changes the claim. In that type, subtracting one from zero gives zero.

Test new definitions on small cases with known answers and keep the results. A discrepancy may reveal a mistake in a definition. Agreement on a few cases alone can’t justify transferring a result between representations. Establish that the representations agree throughout the range you need.

If the root in Lean differs from the problem in words, leave the root unchanged. Report the discrepancy and give a case that distinguishes the two formulations.

### Choose the declaration to use in your proof

When several declarations prove the same statement, the name you use determines which proof Lean relies on. In `view <element>`, the `rests on` line names the canon theorems this proof uses. The status beside each name takes **all** proofs of the corresponding statement into account.

For example, a premise can be formally settled even if the declaration named on that line ends in `sorry`. Using that name makes your own proof depend on the axiom `sorryAx`. Follow the pointer below `rests on` to the declaration that supplies the formal proof. Check that proof and use its name in your Lean argument.

If you’re formalizing an assigned proof, all the premises it uses from the canon were formally settled when the runner selected it. The proof may still name an unfinished declaration, and verdicts may have changed since then. Check the current proof and verdict for each declaration you intend to use.

## Work in a copy

Leave the live canon and frozen candidates untouched. Use `commands.canon` to copy the Lean sources into your session’s `work/` folder. Use `commands.lean` to compile your files.

You’ll find both command arrays at the end of your pack or in `input.json`. Each starts with the interpreter and script, followed by `<command>` and a folder. Replace `<command>` with the command name alone. Keep the folder in place and append any other arguments after it. Pass each path as a single argument.

* The canon command takes the **session folder**.
* The broker takes the **instance folder**. When you submit a job or build, add `--session` followed by the ID in the `session` field of `input.json`.

If you delegate a compilation, assign a separate folder under `work/`. Supply this guide, both command arrays, your session ID, the source locations and the relevant settings.

**Examiners and other delegates** use the commands and ID of the session that requested their help. Keep your copies, logs and other files in the folder your briefing assigns you. Use the broker for your own builds and return your findings as directed. The session that requested your help handles `commands.prepare` and `commands.verify`.

### Check out the library

Choose a new or empty folder. A relative checkout path starts in the session folder.

```text
python <canon-tool> checkout <session-folder> work/copy
```

As a delegate, keep the requesting session’s folder in the array. Replace `work/copy` with the absolute path to a new folder inside your assigned area.

If a publication overlapped the checkout and the command discarded the copy, check for changes and repeat the checkout. On success, save both fields from the response. The files themselves carry no revision label.

* `checked_out` gives the path to your copy.
* `revision` identifies the Lean index used for that copy. The field of the same name in `commands.updates` counts all publications.

Publishing a question account alone advances the research revision without changing the Lean index. Replacing a written proof can advance the index revision even if the Lean text stays the same.

Before relying on published work, including a result you submitted earlier, check the current declaration, module, proof version, argument and verdict. If you need newer sources, make a fresh checkout, transfer your edits and rebuild.

### Add a declaration

The checkout folder is the **module root**. A file’s path relative to that folder determines its module name. For example, in a library named `Tri`, the file `Tri/Sums/Bound.lean` defines the module `Tri.Sums.Bound`.

Use the library name given with the root in your pack or listed under `library` in `<instance>/instance.json`. Each folder name below the module root and the part of the filename before `.lean` must consist of ASCII letters, digits and underscores. None may start with a digit.

Put new results in new modules. Follow [the canon’s file conventions](canon.md). Begin a module for publication with `module`, use `public import` and write `@[expose] public section`. Keep definitions complete and never declare an axiom, even privately.

For a statement with no proof, use `by sorry`. For a written proof, name exactly the premises the argument uses from the canon. Put each application on a plain `have` line, such as `have step := tri_succ n`, and end with `sorry`.

Lean checks those applications. The runner uses the dependencies it finds to determine settlement. Omitting a premise can make a conclusion appear settled while that premise remains open.

The producer gives the argument in the report or notebook. The peer puts it in the record’s `## Proof` section.

When a new declaration proves an existing statement, the record’s `proves` field names that statement. Lean checks that the two declarations state the same proposition.

For a refutation, use `refutes` instead. Lean then checks that the new declaration states the exact negation of the original. For example, if you found a counterexample to `∀ n, P n`, use it to derive `¬ (∀ n, P n)`.

### Can you replace an existing proof?

First check whether the theorem is in a protected module. Every canon module the root module imported at initialization must remain byte for byte unchanged. This includes indirect imports but excludes the root module itself.

To identify the protected files, open the instance’s first Git commit. Find the root declaration under `entries` in that commit’s `canon/index.json`. Start at its `module` and trace the imports through the `canon/lean/` sources in the same commit.

For a theorem in a protected file, give the new proof a separate name in a new module. Elsewhere, you can try a replacement in your copy by changing the proof while preserving the name and statement.

Check how the change affects declarations that use this theorem. A replacement must preserve settlement and formal settlement. Every declaration that was formal must stay formal. If a replacement would lose any of those guarantees, offer the proof under a separate name.

To propose a different argument for an existing theorem, a peer follows [the candidate procedure](change-format.md) for official review. In an unprotected file, an organizer can make a private theorem public in place under the rules in [Organizer output](organizer-output.md).

### Keep kernel checking in force

Lean’s kernel checks proofs, but a program that runs during compilation can add unchecked declarations without leaving a trace in the axiom list. Inspect the source too.

In any code intended for the canon, keep `debug.skipKernelTC` off and don’t introduce programs of your own that run during compilation. Reviewers must exclude candidates that violate this rule.

* If an experiment executes code with commands such as `#eval`, `run_cmd`, `run_elab`, `run_meta`, `run_tac` or `by_elab`, keep it in a separate scratch file or with the computation evidence.
* Don’t define custom macros, elaborators, tactics or other compile-time code in a canon module. This restriction covers `simproc`, `initialize`, attributes that register such code and `syntax` for your extensions.

You can use imported tactics, attributes, `deriving` and notation. You can also define notation that simply stands for a term.

## Plan the build

A **compile** runs Lean on one file. In a **build**, you name the files you want to check, called the **targets**. The broker also checks any modules the targets import from your copy of the library, directly or indirectly. It can reuse compiled modules from the instance’s cache.

### Choose the targets

To check how a change affects other modules, include those modules as targets. Suppose, for example, that `Tri.Sums.Bound` imports `Tri.Defs`. Building `Tri/Defs.lean` alone leaves the bound unchecked. Build `Tri/Sums/Bound.lean` to see whether it still compiles with the new definitions.

The broker treats an import as **local** if it finds the corresponding source file under the module root. Put scratch files that need local imports under that root too. All other imports are **external**. The broker expects the toolchain or a configured library such as Mathlib to supply them.

The broker refuses import cycles and local modules under `Init`, `Lean`, `Std` or `Lake`. It also refuses a build if a local module and an external import share a top-level name.

If the broker says a local module would shadow the library, check for a typo or a missing file. For example, if `Tri/Defs.lean` is missing, the broker treats `Tri.Defs` as external. It then sees a conflict with your local module `Tri.Sums.Bound` because both names begin with `Tri`.

### Keep repeated compiles affordable

Lean may have to recompile an entire file after an edit, even a change to a comment. Keep stable lemmas in separate modules so you can reuse them. Check related statements together before investing time in their proofs. To try different proofs of a single lemma, you can use a small file that imports just what it needs.

**Check the imports.** Lean loads indirect imports too. A broad import in a file of definitions can make every proof that uses those definitions more expensive to check.

If you imported all of `Mathlib` or `Mathlib.Tactic` while looking for a result, try importing just the modules that supply the definitions, lemmas, tactics and notation you used. A final `#min_imports` in Mathlib can miss tactics and notation. See `Mathlib/Tactic/MinImports.lean` for the command `#min_imports in`, which checks one declaration at a time. Rebuild to check the imports you choose.

**Locate expensive proof steps.** Use `set_option profiler true` in a working copy. You can isolate a slow step by proving it as a separate lemma. A local `set_option maxHeartbeats 50000 in` can help diagnose a slow tactic, but it guarantees no particular time or memory use.

If a search found the proof, consider using the explicit term it returned or the `simp only [...]` suggested by `simp?`. Readers can see which lemmas worked and Lean can skip the search next time. If a tactic considers many hypotheses, try giving it just the ones it needs, for example with `linarith only`.

If Lean will compute a mathematical result, follow the [tools guide](tools.md) to weigh and record the computation and its alternatives before you run or delegate it. For example, `decide` can enumerate cases inside a proof and consume substantial memory. For an ordinary compilation check, you can go straight to the memory estimate.

### Estimate peak memory

The broker uses your estimate to decide which jobs can run together. An overestimate can delay other work. An underestimate can leave the machine short of memory. The broker imposes no time or memory limit on a running compile.

Estimate the peak private memory use of **one compile**, including all its processes. On Windows, the measure is private commit charge. On Linux, it’s anonymous memory. Choose a figure you’re about 90% confident the compile won’t exceed.

Give `--expect-mb` a positive integer in MiB. For a build, use the largest individual estimate among the modules likely to compile. The broker accounts for concurrency separately.

Start with a recent successful compile of a comparable file. Run `python <broker> status <instance>` and look under `finished` for a job with `kind: compile`, `status: finished` and `exit_code: 0`. A calibration job measures imports alone. A failed compile may never have reached the expensive step.

Use the job’s `id` with `python <broker> result <instance> <job-ID>` to check the source path, imports and thread count. Start with `measured.peak_mb` and allow for differences in imports, proof work and threads. Even on a successful run, brief peaks can fall between samples. A peak of zero means there was no usable measurement.

If you have no comparable compile, start by estimating the memory Lean needs just to load the file’s **direct external imports**. The broker calls this the **baseline**. It leaves out local modules and any libraries loaded only through them. For example, a file importing only `Tri.Defs` could still load much of Mathlib through it.

1. In the `status` report, `calibration` gives the path to the broker’s import measurements. If `state_request_answered` is false or the version is unknown, the saved data may describe a different environment.
2. In the calibration file, look under `entries` for the same set of `imports`. If your Lean file begins with `module` and has no `import all`, look for `reads` set to `public`. Otherwise, use `full`.
3. Compare the entry with the broker’s `status` report. The `version` and `environment_key` must match those in the report. The entry’s `direct` flag must match `launcher.direct` in the report. A true value means the broker runs Lean directly in an environment it obtained from Lake.
4. Use the matching entry’s `baseline_mb`. If `estimated` is true, the broker inferred this figure from other measurements.

If there’s no usable baseline, use a measurement for similar imports. If neither is available, start with `config.calibration_expect_mb` from broker status or `settings.lean.calibration_expect_mb` from your pack. When reporting the estimate, say which source you used.

Add an allowance for local imports and for elaborating the file itself. Recent `excess_mb` values in the same entry show how far the sampled peaks rose above the baseline. Peaks below it count as zero. Check `status` and `result` to see which measurements came from successful compiles of similar files. The figures can include failed compiles.

A short rewrite and a large reduction can have identical imports and very different peaks. Depending on `config.threads`, Lean can work on several declarations in parallel. Splitting a long proof into lemmas may make it easier to diagnose without lowering peak memory use.

For example, a baseline of 1100 MiB plus 350 MiB for local imports and proof work gives 1450 MiB. If another module needs 2100 MiB and that’s the largest estimate, use `--expect-mb 2100` for the build.

## Submit the files and collect the result

Use `build` for files that import local modules. Give the absolute path to your copy as `<module-root>` and specify one or more targets relative to it. For a single file with only external imports, you can use `run` with the file’s absolute path.

```text
python <broker> build <instance> <module-root> Tri/Sums/Bound.lean --session <id> --expect-mb <MiB>
python <broker> run <instance> <file.lean> --session <id> --expect-mb <MiB>
```

By default, `build` can reuse a successful compilation from this instance, even one from a different checkout. If a target comes from the cache, you may see the original compiler output. There’s no new job or measurement. Add `--fresh-targets` to recompile the named targets. The broker can still reuse their dependencies.

Leave the sources unchanged until you have the result. The broker locates the files when it registers a build, which may happen after submission. An edit before launch can cause a job to fail. An edit during compilation may leave you with a successful result for an earlier version. If you edit a file, rebuild before reporting on the revised source.

If `settings.lean.cwd` is configured, Lean runs there. Otherwise, Lean normally runs in the session folder. The broker supplies the thread count.

### Keep the receipt

By default, `build` and `run` print a receipt on standard error and wait. Keep both output streams in your working folder. Read long output in portions.

* For a **build**, save the `build` ID. Each module the broker compiles also gets a separate job ID. Use the build ID to follow the whole request.
* For a **single file** submitted with `run`, save the `job` ID.

If you want the command to print a JSON receipt on standard output and return immediately, add `--no-wait` to `build` or use `submit` in place of `run`. Exit code 0 then confirms submission alone.

### Resume a wait or look up a result

Use `wait` with the same instance and ID to collect compiler output and the final summary. Use `result` to inspect the available record at any stage.

```text
python <broker> wait <instance> <job-or-build-ID>
python <broker> result <instance> <job-or-build-ID>
```

Like `run` and `build`, `wait` accepts `--timeout <seconds>`. Exit code 124 with `"timeout": true` ends only the wait. Use `wait` again with the same ID.

If the shell stopped waiting, resume the running command if possible. Otherwise, use the ID from the receipt. If you missed the receipt, [check the queue](#check-the-service-or-cancel-a-request) before submitting again.

For a timeout from `prepare` or `verify`, repeat that candidate command instead, as explained below.

### Did Lean accept the files?

**If you waited for the compiler**, look for the final `lean-broker:` summary on standard error after `run`, `build` or `wait`. The initial receipt confirms only submission.

Success requires both `status: finished` and `exit_code: 0`. Lean can finish with errors. A build that failed before compilation began can also show code zero in the summary because no compiler returned a nonzero code.

**If you used `result`**, exit code 0 means the lookup succeeded. The record may describe a failed build or work still in progress. For a duplicate, repeat the lookup with the original ID in `duplicate_of`. The waiting client follows that ID automatically.

* For one job, require `status: finished` and `exit_code: 0`.
* For a build, require `status: finished` for the build itself. The record has no overall compiler exit code, so check every row in `modules`. A `cached` row passes. Every other row needs `status: finished` and `exit_code: 0`.

If you resubmit the same work from the same session while it’s running or queued, the broker can identify the request as a duplicate even if you changed the estimate. Compare the measured peak with the original job’s `expect_mb`.

### Locate a failure

The client relays compiler output only for targets. If an import failed, the target may never have run, so the error can be missing from that output.

In the build summary, `modules` lists individual compilations and `cached` lists reused modules. Run `result` with the build ID to see both kinds under `modules`, indexed by name. Start with the target. If its `reason` names a failed dependency, follow that module’s row back to the original failure.

* If the row has a `job` ID, look it up with `result`. Read `reason` and check `stdout.log` and `stderr.log` under `<instance>/runner/lean/jobs/<job>/` if present. A job may fail before Lean starts and leave no compiler logs.
* If there’s no job ID, check the module’s `reason`. If the broker refused the whole build, check the build’s own `reason`.

For a single file submitted with `run` or `submit`, look in the folder named by `dir` in the final summary. If you have only the receipt, look up its ID with `result`. If the record says `duplicate`, use the original job ID in `duplicate_of` to find the logs under `<instance>/runner/lean/jobs/<job>/`. Otherwise, use `dir` from the receipt.

For a finished job, the waiting client returns the compiler’s exit code. For a finished build, it returns a nonzero code if any module had one. Read the message and status alongside the code.

| Outcome | What to check |
|---|---|
| `finished` with a nonzero code | Read the diagnostics. Lean may have rejected the source. A negative POSIX signal code or a Windows crash code such as 3221225477 indicates an execution failure. |
| `failed` (waiting client exits with 3) | Read `reason`. The broker may have refused the build, lost the process supervising a compile or failed to obtain usable output. If the source or environment changed while the job was queued, resubmit the current files once conditions are stable. |
| `cancelled` (waiting client exits with 4) | The check didn’t finish. A cancellation or execution failure says nothing about the truth of the proposition. |
| Usage message (exit 2) or a client JSON `error` (exit 1) | Check the arguments and paths or recover the submitted ID. Lean itself can return 1, so read the message before treating the code as a source error. |

### Check the service or cancel a request

```text
python <broker> status <instance>
python <broker> version <instance>
python <broker> cancel <instance> <job-or-build-ID>
```

**Check the queue.** A record marked `submitted`, `queued` or `running` has no final result yet. Use `status` to find this instance’s jobs and builds. A queued job’s `waiting_for` field may name a job measuring the cost of its external imports. Other instances may be using capacity too.

If `state_request_answered` is false, the client could read only saved data. Your request may be missing from that list.

**If there’s no broker**, leave startup to the runner and client. If the operator stopped a shared service, wait for the operator to restore it. Once service resumes, use the evidence you have to decide how to continue.

* For a direct submission with a job or build ID, use `wait` with that ID. If `run`, `submit` or `build` failed to reach a broker before issuing a receipt, submit again.
* If you may have missed the receipt, check `status` first. Delegates share your session ID, so use `result` to match the source path or the module root and targets. If the broker didn’t answer, check again before concluding your submission is missing.
* For a candidate check, repeat `prepare` or `verify` to obtain the receipt.

**To check the Lean version**, use the broker’s `version` command. Read both fields even if the command exits with code 0. The `version` field gives the result of the startup check. If the check failed, `version` is `null` and `error` gives the reason.

During a restart, you may briefly see the previous broker’s result. To confirm the new version, check `version` and `version_error` in a `status` report returned by the new broker.

**Cancel only your own work and only if you no longer need it.** Canceling a duplicate affects the original request. Use the build ID to cancel a build. Canceling one module’s job can also prevent other modules from compiling. If the reply says `"cancelled": "requested"`, use `wait` to see whether the cancellation took effect. The broker can cancel outstanding jobs when your session ends, so collect the results you need before handing over.

## Check a proposed change

A build in your working copy covers only the files it reached. A **candidate check** applies the proposed changes to a copy of the current canon and checks the result. Which command you use depends on your role.

* **Peers and organizers proposing a change** run `commands.prepare` as described in [the candidate guide](change-format.md). For a Lean change, the command builds the library with the proposal applied. Read the full result in `output/prepared.json`.
* **Lead reviewers** run `commands.verify` themselves when a frozen candidate offers a complete Lean proof, even if they expect to decline it. A new verification build requests fresh compilations of the changed targets and can reuse dependencies. Read the full result in `work/verify/outcome.json`.

Use the supplied arrays. Both commands accept `--expect-mb` and `--timeout`. The default estimate comes from `calibration_expect_mb`. Allow for `DoMathExtract`, a target that loads proofs to build the structural index. It can require more memory than any other file.

### Collect the candidate receipt

Read the command’s response before relying on the receipt on disk.

* On exit 124 with `"waiting": true`, **repeat the same candidate command**. A broker `wait` alone can’t finish the checks or write the receipt. An older receipt may still be on disk.
* On failure, read `errors` or the client’s `error`. If you see only the end of a diagnostic, open the logs it names.
* On success, confirm `ok: true` and inspect `build`. An edit to a question account alone needs no build. A proof replacement triggers a build even when only the written argument changed.

If the candidate files and the Lean index revision haven’t changed, repeating the command can reuse this session’s running build, successful build or compiler rejection. Changing the estimate alone won’t force another compile.

If the Lean environment changed, run `result` with the build ID and follow any `duplicate_of` reference to the original build. Compare its `environment_key` and `version` with the corresponding fields in a current broker `status` report with `state_request_answered: true`.

Each version comes from a broker startup check. Treat missing, null or empty values as unknown. Check any evidence you saved at build time too. Even matching keys and versions can miss a library update at the same path. Report any differences and any uncertainty about which environment the result covers.

### Inspect the declarations

For each theorem in `added` or `replaced`, look up its name under `entries` in the receipt. Compare the theorems in `uses` with the premises the argument actually needs. The list may include definitions and dependencies from auxiliary declarations. The `statement_uses` field covers references in the type. A successful check can’t tell you whether the Lean body names every premise of a written argument.

An organizer can transfer a proof by rewriting a module. The destination can appear in `retired` without an entry in `replaced`. Follow [Organizer output](organizer-output.md#compare-both-declarations-and-records-again) to check the two declarations and their records.

### Evidence for the lead reviewer

When you confirm a complete Lean proof in a candidate, give the build ID from your latest successful verification as required by [Review output](review-output.md). Neither a scratch build nor a predecessor’s verification can supply that receipt.

A comprehensive review has no candidate to verify. In either a comprehensive review or a candidate review, you may be the first reviewer to confirm a complete Lean proof already in the canon. If no reviewer has verified that published version, take these steps before confirming it.

1. Check out the canon and make sure the copy contains the proof version you’ll name in your finding.
2. Under the module root, create a scratch file that imports the published module and runs `#print axioms` on the exact declaration, as shown [below](#which-axioms-does-this-proof-use). Omit the `module` header.
3. Give the broker both the published module and the scratch file as targets of one build with `--fresh-targets`. Check that the build succeeded and compare every axiom Lean reports for that declaration with the list currently in force. The axioms in `view` come from the last index extraction and may predate this build.
4. Identify the build in the reason for your finding and explain any discrepancy. If you can’t verify the version, the build or the axiom dependencies, leave the formal check open and say what remains uncertain.

## Decide what the proof establishes

Check the proof for gaps and inspect the axioms Lean reports. A proof with no gaps of its own can still inherit a forbidden axiom through a lemma it uses.

### Is the proof complete in Lean?

The canon treats certain auxiliary proofs as part of the declaration itself. Inspect those proofs for gaps too. If the main proof never uses an unfinished auxiliary proof, Lean may report no axioms even though the canon counts the declaration as incomplete.

For a published declaration, look under `aux` in the instance’s `canon/index.json`. Each auxiliary name maps to its owner or to `null` if it has none. If `Tri.bound.aux` maps to `Tri.bound`, a hole in that auxiliary makes `Tri.bound` incomplete. A similar name alone doesn’t establish ownership.

For new work, inspect the helpers in your source. Once a candidate receipt is available, check `lean_proof` in the theorem’s entry. The value must be `complete` for the proof to count as formal. A value of `sorry` leaves it incomplete even if Lean reports no axioms.

### Which axioms does this proof use?

Lean follows the declarations the proof actually uses, including private helpers and imported results. Ask for the axioms of the exact declaration you want to check.

For a working proof, create a scratch file under your module root and make it a target of `build`. Import the module and use `#print axioms` with the declaration name. For example, if `Tri.Sums.Closed` contains `Tri.two_mul_tri`, put these two lines in the file.

```lean
import Tri.Sums.Closed
#print axioms Tri.two_mul_tri
```

Omit `module` so the check reads the imported proofs. The `build` command finds the module in your copy. For a theorem with an unfinished body such as `by sorry`, expect to see `sorryAx`. If you put `#print axioms` in the theorem’s file instead, remove the line before passing the file on and rebuild the final version.

For added or replaced theorems, `prepare` and `verify` print `axioms` by name. For a published declaration, use `view <element>` in `commands.canon`. Read `proof form`, the verdict and the axioms when listed.

### Which axioms does the instance allow now?

The operator can change which axioms the instance allows. The same proof may then gain or lose formal status. Your pack and `input.json` give the list as it stood at launch in `settings.lean.allowed_axioms`. To find out which list applies now, compare the settings on disk with the ones the runner accepted.

1. **Read the current settings.** Find the instance folder in `input.json` under `instance` or in the broker command. Read `lean.allowed_axioms` in that folder’s `settings.json`. An explicit list replaces the defaults, even if it’s empty. If the key or the entire `lean` section is absent, the defaults are `propext`, `Classical.choice` and `Quot.sound`. The axiom Lean generates for `native_decide` falls outside the default list. `sorryAx` is never allowed.
2. **Check whether the runner rejected an edit.** Look for `settings_error` in `runner/state.json`. After a rejection, the runner keeps its last valid settings. A canon view, `prepare` or `verify` can still use the edited file or fail to read it. It’s also possible that the runner hasn’t read a recent edit yet.
3. **If the list changed**, compare it with `allowed_axioms` in `knowledge/state.json`. This field records the list used in the last saved research view and can lag behind.

Before relying on a proof as formal, compare every reported axiom with the list in force. Repeat the comparison when you return to a proof. If only the allowed list changed, you can reuse the axiom report. If an examination supplied a specific list, distinguish your conclusion under that list from what the instance allows now.

Alongside the proof and its axiom output, flag any settings error, unreadable settings or disagreement between lists. Report any conflict between the output and the declaration’s status in the current view too. Leave settings changes to the operator. If you can’t confirm permission for an axiom the proof uses, identify it and leave the formal check open.

### Does the proof settle the statement?

Check whether the proof was accepted and whether its premises from the canon are settled. A proof held for improvement can’t settle its statement, even if it’s formal. One accepted argument, even a written one, settles the statement once its premises from the canon are settled. If accepted arguments would settle both the statement and its negation, the runner excludes both sides from settlement until the conflict is resolved.

Solving the problem requires a formal proof that itself settles the root or its negation. You still need to judge whether the Lean statement expresses the intended claim.

## What to hand on

The next researcher needs to know exactly which files you checked and what remains open. Save the sources and the output you rely on before cleanup can remove the broker logs.

Identify each file and its declarations. Give the checkout revision where applicable. Include the final build or job ID, the outcome and the relevant compiler and axiom output. Mark unfinished files and edits made since the check. Explain which checks remain open and why.

For the last compile of each file, record the estimate, `measured.peak_mb` and `measured.seconds` where available. For a build, look in the module rows for measurements. When a job reports `measured.estimate_ratio`, that value is the sampled peak divided by the estimate. Explain notable differences and mark cached or unmeasured results as such.

If you’re examining work or compiling on another researcher’s behalf, return your findings and the locations of your evidence as your briefing directs. Keep your files in your assigned folder.

Producers leave this evidence with [their report and files](retained-work.md). If you submit part of the work separately, include a copy of the evidence for that part. Peers, reviewers and organizers keep working notes in `work/report.md`.

When a task changes hands, follow [Taking a task over](taking-over.md) for the report and any notebook. A successor checks which sources the earlier results cover and uses the new session’s ID for new submissions.
