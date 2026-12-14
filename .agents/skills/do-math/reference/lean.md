# Working in Lean

A Lean declaration gives later researchers a precise statement they can use by name. A successful build tells you that Lean accepted the files it checked. To know what that establishes, read the declaration against the mathematics, then check the proof and the axioms it depends on.

Use the Lean broker for every compile, including scratch work and checks by a sub-agent. It schedules work across sessions and sometimes across instances on the same machine. Use its `version` command even for the Lean version. Do not run Lean or Lake yourself.

## Stating mathematics in Lean as you work

When you take up an existing statement, read its Lean form and the definitions it uses. Start each new piece of mathematical work with the search described in [The canon](canon.md). Use definitions and results already in the library by name. The imported library consists of the toolchain's modules and any libraries the operator configured, such as Mathlib. You can read their sources to check a lemma's name and statement.

* For a Lake project, `settings.lean.cwd` gives its folder. Look under `.lake/packages/` there, for example in `.lake/packages/mathlib/Mathlib/`.
* If `settings.lean.command` names a toolchain executable in its `bin/` folder, look under `src/lean/` in that toolchain. A launcher or a bare command name may give you no such path. Keep searches to known source directories. A machine-wide scan can run long after your shell stops waiting and delay other sessions.

When you decide what to show, write the target in Lean. Define any new objects it needs. As you discover results worth keeping, state them before moving on. A conjecture can stand without a proof. If an approach stalls, state what it established, the exact gap where you can identify it and the implication that would finish the argument. An observation that a quantity is positive for `1 ≤ n ≤ 2000` has those bounds in its statement. Positivity for all positive `n` is a separate claim. Keep the evidence, interpretation and open questions in words alongside the mathematics.

Read the Lean back. Does each witness depend on exactly the variables it should? Does the domain include the right endpoints? For example, `n - 1` at `n = 0` gives zero in `Nat`. A comparison meant to involve a negative number can still compile as natural-number arithmetic. Check definitions on small cases with known answers and keep the checks. A mismatch can reveal a mistake, but agreement on those cases alone cannot establish that the definition is faithful. If you introduce a new representation, establish where it agrees with the original before transferring a result. If the fixed root itself differs from the problem in words, report the exact discrepancy with an example. Leave the root unchanged.

Writing a statement and completing a Lean proof serve different purposes. An explorer can leave an insight without having set out to prove a theorem. An attempt or peer can give a written argument. A formalizer works toward a complete Lean proof of the assigned statement. Follow your role's scope. What remains to be done depends on your assignment and the evidence.

## Building against the canon and your own modules

Use `commands.canon` and `commands.lean` at the end of your pack, also in `input.json`. The examples show where the arguments go. Keep the interpreter and script from each array, replace `<command>` and append the other arguments after the folder already in the array. Pass each path as one argument. **The canon command takes your session folder. The broker takes the instance folder.** For `--session` use your session ID, the `session` value in `input.json`.

If you delegate a compile, give the agent these arrays, your session ID, the source locations, this guide and a separate working folder.

### Make a working copy

```text
python <canon-tool> checkout <session-folder> work/copy
```

Choose an empty or new folder. The destination must lie inside `<session-folder>`, and relative paths start there. If you are an examiner, your assigned working folder is inside the commissioning session's `work/`. Keep that session's folder as `<session-folder>`. Replace `work/copy` with the absolute path of a new subfolder of your assigned folder. Keep all your files within the assigned folder and use the commissioning session's ID and settings from its `input.json`.

Save the returned `revision` with `checked_out`, the path of the copy. The copy contains the Lean sources and has no record of the revision. If checkout reports a concurrent publication and says it discarded the copy, run checkout again. Later publications can move modules or replace proofs without changing your copy. If you need newer work, check out another copy, carry your changes across and rebuild. Check the published names of anything you submitted earlier.

The copy is the **module root**. In a library named `Tri`, the file `Tri/Sums/Bound.lean` under that root defines module `Tri.Sums.Bound`. Use the library name in the pack's statement of the root proposition or the `library` field of `<instance>/instance.json`. Below the module root each folder name and file stem must consist of ASCII letters, digits and underscores, with no leading digit. Keep scratch files under the module root if they need local imports.

Follow [the canon's file conventions](canon.md) for modules meant for publication. Begin with `module`, write imports as `public import` and use `@[expose] public section`. Add new results in new modules. To try replacing a proof, edit the body in your copy, preserving the declaration's name and statement. Leave the live canon and any frozen candidate untouched.

For a statement with no proof use `by sorry`. For a written proof name exactly the canon statements the argument uses, with plain lines such as `have step := tri_succ n` before the final `sorry`. This lets Lean check the applications and lets the runner follow the premises. The argument itself belongs in the written proof. Keep definitions complete and never declare an axiom, even privately.

### Choose the targets

```text
python <broker> build <instance> <module-root> Tri/Sums/Bound.lean --session <id> --expect-mb <MiB>
```

Use the absolute path of your copy for `<module-root>`. Give one or more target files relative to it. The build includes their local imports, directly and through other modules. It does not check files that import your targets unless you include them or another target needs them. For example, to check a change to `Tri.Defs` in the proof of `Tri.Sums.Bound`, build `Tri/Sums/Bound.lean` if it imports `Tri.Defs`.

An import is local if its source file exists under this root. The broker treats any other import as external, supplied by the toolchain or a configured library such as Mathlib. The broker refuses cycles and local modules under `Init`, `Lean`, `Std` or `Lake`. It also refuses to treat the same top-level name as both local and external in one build. For example, if `Tri.Sums.Bound` imports `Tri.Defs` but `Tri/Defs.lean` is missing, that import looks external. An error saying the local module would shadow the library can therefore point to a missing file or a typo.

A single file with only external imports needs no module root. Give its absolute path to `run`.

```text
python <broker> run <instance> <file.lean> --session <id> --expect-mb <MiB>
```

Lean runs in the configured `lean.cwd`, or normally in your session folder when that setting is null. The broker supplies the thread count. Keep the sources stable until you have the result. A build discovers its files when the broker registers it, which can be after submission. An edit before launch can fail a job, and an edit during compilation may leave a successful result for earlier text. Rebuild after an edit before reporting on the revised source.

## Estimating what a compile will need

For `--expect-mb` give a positive integer in MiB. Estimate a peak that one compile is about 90% likely to stay under. Count private memory across the compile's processes, measured as commit charge on Windows and anonymous memory on Linux. For a build, use the largest such estimate among the modules likely to compile. A high estimate can leave other work waiting. A low one can contribute to memory pressure across the machine. The broker uses estimates to decide when to start work and imposes no memory or time limit on a running compile.

Start with a recent measured peak for a comparable file, including similar imports and proof work. Otherwise estimate the cost of loading the external imports written in this file, then add an allowance for loading local modules, everything they bring in, and elaborating the file.

1. Run `python <broker> status <instance>`. Open the file named by `calibration` and look through the values under `entries`. Match `imports` to the file's direct external imports, `version` and `environment_key` to status, and `direct` to `launcher.direct`. Choose `reads: public` if the file begins with `module` and has no `import all`. Otherwise choose `reads: full`.
2. Use `baseline_mb` for the import cost if available. `estimated: true` marks an estimate. If the entry is missing or lacks a usable baseline, as after a failed calibration, use a comparable import measurement or, provisionally, `settings.lean.calibration_expect_mb`. Say when you had to use an unmeasured allowance.
3. For the rest, look for recent `excess_mb` samples in the same calibration entry. These show how far measured peaks exceeded the baseline. They can come from different files with the same external imports, so their proof costs may differ from yours. Simple rewrites may need only tens of MiB more. Several arithmetic or simplification proofs can need hundreds. Broad searches or large reductions can take gigabytes. Allow for declarations elaborating in parallel with `threads` in the broker configuration. For example, a baseline of 1100 MiB and an allowance of 350 MiB for imports through local modules and proof work give `--expect-mb 1450`.

Ordinary compilation checks the statements and proofs you wrote. If you also ask Lean to compute a mathematical result, follow [Tools and working files](tools.md) on analyzing and recording that computation and its alternatives before running or delegating it. This applies even inside a proof, for example if `decide` enumerates cases. A memory estimate alone cannot tell you how much work the computation entails.

## Getting the result

By default, `run` and `build` print a receipt on standard error and wait for the result. Save the `job` or `build` ID. To return immediately with the receipt on standard output, use `submit` in place of `run`, or add `--no-wait` to `build`. Use the same instance throughout.

```text
python <broker> wait <instance> <job-or-build-ID>
python <broker> result <instance> <job-or-build-ID>
python <broker> status <instance>
python <broker> version <instance>
python <broker> cancel <instance> <job-or-build-ID>
```

* **Wait for output.** `wait` returns the same compiler output and summary as a waiting `run` or `build`. All three take `--timeout <seconds>`. Exit 124 with `"timeout": true` ends that wait only. If your shell returns early, continue the shell command if possible or use `wait` again with the ID. Save long output to files under `work/` and read it in portions.
* **Check progress.** `result` prints the current record. `submitted`, `queued` and `running` are unfinished. For `duplicate`, follow `duplicate_of`. The broker can recognize the same work from the same session while it is active. `wait` follows the original automatically. `status` shows this instance's jobs and builds. A nonempty `waiting_for` on a queued job names a calibration job. Other instances sharing the broker can also be using capacity. `version` returns the version the broker obtained at startup or an `error`.
* **Recover a missing broker.** Leave startup to the client and runner. If the command reports no broker, retry later. With an ID, wait on that submission. Without a receipt, check status for your work before submitting again. A shared broker deliberately stopped by the operator must return to service first.
* **Cancel only your own unneeded work.** Cancelling a duplicate also cancels the original. A build cancellation applies to the whole build. `requested` acknowledges a request. Use `wait` to check how it ended. The broker can cancel outstanding jobs when your session ends, so collect results you need before handing over.

### Read the summary and trace a failure

After the compiler output, look for the final `lean-broker:` summary on standard error. **Success requires both `status: finished` and `exit_code: 0`.** A target can finish with errors. A build that failed before any compiler returned a nonzero code can show zero in the summary.

| Outcome | What to check |
|---|---|
| `finished` with a nonzero code | Read the diagnostics. Lean can reject the source. A negative POSIX signal code or a Windows crash code such as 3221225477 indicates an execution failure. |
| `failed` (client exit 3) | Read `reason`. The broker may have refused the build, lost a host or failed to obtain usable output. If the source or environment changed while queued, submit the current files again once stable. |
| `cancelled` (client exit 4) | The check did not complete. A cancellation or process failure says nothing about the truth of the proposition. |
| Usage message (exit 2) or a JSON `error` from the client (exit 1) | Check arguments and paths, or recover the submitted ID as above. Lean itself can return 1, so read the message before treating it as a source error. |

For a `finished` job the client returns the compiler code. For a `finished` build it returns a nonzero compiler code if any module had one, or zero otherwise. In a failed or cancelled build the summary code can differ from the client exit code. Read the individual outcomes.

For a build, the summary lists uncached modules with their individual codes and names `cached` modules separately. The client relays only target output. Suppose `Tri.Sums.Bound` failed because `Tri.Defs` ended with code 1. The target never ran. Use `result` with the build ID. Here `modules` is an object keyed by module name, including cached modules. Follow the dependency named in `reason` to `Tri.Defs` and take its `job` ID. Read `stdout.log` and `stderr.log` in `<instance>/runner/lean/jobs/<job>/`. For a single file, the summary's `dir` points straight to those logs.

A cached module passed an earlier compile in this instance. Its target output can be replayed, even in a new checkout. It has no new job or measurement. Add `--fresh-targets` to `build` when you need your own compile of the named targets. Unchanged dependencies can still come from the cache.

### Candidate checks

A peer or organizer uses `commands.prepare` for a candidate. A reviewer of a frozen candidate uses `commands.verify` for an independent check. Use these arrays as supplied. Both accept `--expect-mb` and `--timeout`. Allow for `DoMathExtract` when present. It loads proofs for the structural index and can be the largest compile. If you omit the estimate, these commands use `calibration_expect_mb`.

On exit 124 with `"waiting": true` repeat the same candidate command. Read its `ok`, `errors` and `build`. A successful check of a text-only change can have no build. For a Lean change, verification compiles the changed targets afresh and may reuse dependencies. To confirm a complete Lean proof in a candidate, use the build from your own successful verification as [Review output](review-output.md) requires. A separate scratch build cannot supply that receipt. For a comprehensive review of a published proof needing your own compile, use `build --fresh-targets` on its module in a copy.

## Formal acceptance

A successful compile can include `sorry`. To tell whether a proof is formal, check both the declaration's own proof and what it depends on.

* **Is the proof complete in Lean?** Check that the declaration and its own auxiliary proofs have no unfinished steps. For example, if the canon treats `Tri.bound.aux` as an auxiliary of `Tri.bound` in the same module, it counts the helper's proof as part of `Tri.bound`. A `sorry` there can leave the proof incomplete even when the theorem's term never uses that auxiliary.
* **Are all its axioms allowed?** Lean follows the declarations the theorem actually uses, including their dependencies. A proof can be complete in its own file but rely on a lemma proved with `sorry`. This brings `sorryAx` into the theorem's axiom list. Even if the lemma's statement has a formal proof under another name, you need to use the declaration carrying that proof to remove this dependency.

### Keep the kernel check in force

In every module of the canon and any text meant to enter one, leave `debug.skipKernelTC` off and introduce no program of your own that runs during compilation. Such code can add unchecked declarations. An axiom list cannot expose that bypass. Read the source as well. Review must exclude a candidate that violates this rule.

This covers executing code with commands such as `#eval`, `run_cmd`, `run_elab`, `run_meta`, `run_tac` or `by_elab`, and defining compile-time code with macros, elaborators, tactics, `simproc`, `initialize` or registration attributes. Do not declare `syntax` for your own compile-time extensions. Ordinary use of imported tactics, attributes, `deriving` and notation is fine, as is your own notation that simply stands for a term. This restriction on canon modules leaves room for experiments in separate scratch files and computation evidence.

### Inspect the exact declaration

For a working proof, build a plain scratch file under your module root as a target. For example, if `Tri.Closed` contains `Tri.two_mul_tri`, the entire file can be

```lean
import Tri.Closed
#print axioms Tri.two_mul_tri
```

Leave off `module` so the check reads the imported proofs. You can also put `#print axioms` with the name at the end of the theorem's own file while working. Remove that line before handing on the module.

For a published declaration use `commands.canon` with `view` and the element's name. Read `proof form` and the axioms when listed. For added or replaced theorems, `prepare` and `verify` print `axioms` by name. Check the corresponding `entries` in `output/prepared.json` or `work/verify/outcome.json` for `lean_proof` as well. For a theorem, `lean_proof` must be `complete`. A value of `sorry` leaves it incomplete even with an empty axiom list.

Compare every axiom, including those reached through private helpers and imported results, with `settings.lean.allowed_axioms`. The defaults are `propext`, `Classical.choice` and `Quot.sound`. `sorryAx` is never allowed. The axiom Lean generates for `native_decide` falls outside the default list. The pack shows the allowed list at launch. If a current view marks a proof formal despite listing an axiom outside that list, check whether the settings changed and report the discrepancy.

Formality alone cannot show that a statement expresses the intended mathematics or that review accepted the proof. An accepted written argument can settle a statement once all its premises in the canon are settled. A proof held back from acceptance cannot do so, even if it is formal. To finish the research problem, a formal proof must settle the fixed root or its negation. In the header of the new theorem's written record, `proves` names the original declaration for a separate proof and `refutes` names it for a refutation. Lean checks for the same statement or its exact negation, respectively. For `∀ n, P n` the latter is `¬ (∀ n, P n)`. If you found a counterexample, derive that negation from it.

## Writing Lean that compiles cheaply

Import the modules you actually use, including the ones supplying tactics and notation. Importing all of `Mathlib` or `Mathlib.Tactic` for discovery can make every later compile that reaches your file expensive. Check narrower imports by rebuilding. In Mathlib, a final `#min_imports` can miss tactics and notation. Consult `Mathlib/Tactic/MinImports.lean` for the declaration-level `#min_imports in`.

Check related statements together before spending time on proofs. Keep stable lemmas apart from the file you are revising frequently. Every source edit can cost a fresh compile of that file. Importers can often reuse earlier results if the compiled material they need is unchanged.

After a successful search, consider keeping its explicit proof term or the `simp only [...]` suggested by `simp?`. Narrow the hypotheses passed to automation, for example with `linarith only`. A large `decide` can consume substantial memory. A local `set_option maxHeartbeats 50000 in` can help diagnose a slow tactic, but gives no wall-clock or memory guarantee. Use `set_option profiler true` in a working copy to find expensive steps.

## What to hand on

For each file another session will compile, give the working copy's revision, file and declaration names, final build or job ID, outcome and relevant compiler and axiom output. Preserve evidence you rely on before cleanup can remove the broker logs. For the file's last compile, record the estimate, `measured.peak_mb` and `measured.seconds` and explain notable differences. For a build, find these measurements in the module rows. A job's `measured.estimate_ratio`, when present, is its sampled peak divided by the estimate. A zero peak means no usable sample. Mark cached or unmeasured results as such. Record what remains unchecked and why, including any source that still fails to compile.

Producers leave this in `output/report.md` with the files described in [Retained work](retained-work.md). A peer keeps compile notes for the reviewer in `work/report.md`. When a task changes hands, follow [Taking a task over](taking-over.md) for the report and any notebook. A successor checks what earlier builds covered and uses the new session's own ID for new submissions.
