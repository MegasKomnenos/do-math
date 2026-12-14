# Operating the Lean broker

The Lean broker schedules the compiles that research sessions and the runner request. A compile runs Lean on one file. A build can need many compiles, each waiting for the modules it imports. When a publication waits for its build, it can hold a session slot and delay every publication behind it.

Start with the instance's [runner status](operations.md). Its `lean` object describes this instance alone. If `lean.broker_alive` is true and `lean.broker.shared` names a folder, this is the **shared broker** for that folder. Check the other instances before diagnosing a wait or changing the service. Ending that process would affect them all.

In the PowerShell examples, set `$skill` to the installed do-math folder, `$instance` to the instance folder and `$folder` to the shared broker's folder, all as absolute paths. To see just the `lean` object use the first command below. For the second, set `$id` to a job or build ID to see its record.

```powershell
python "$skill/runtime/lean_broker.py" status $instance
python "$skill/runtime/lean_broker.py" result $instance $id
```

[Lean](lean.md) explains how sessions submit work, estimate memory and interpret the compiler's answer.

## Choosing a broker

For a single instance, leave `lean.shared_broker` at `null`. The runner takes care of starting a broker for it. For several instances on one machine, a shared broker lets one instance use capacity the others leave idle. A large compile in one instance can then delay work in another. If you keep separate brokers, give each an explicit share of memory with `lean.memory_budget_mb` and plan the thread budgets together. Each broker otherwise budgets independently for the same machine.

Allow for other work on the machine too. During `init` the new library builds under a temporary broker of its own even if the settings name a shared broker. The [package run](../operator/package.md) also has its own broker. Neither draws on the shared budget.

## A shared broker

1. Choose a dedicated folder outside all instances. Run the first command below before putting its path in any instance's settings. It creates the folder and its `settings.json` if needed. On an existing folder it also lifts a deliberate stop.
2. Set `lean.shared_broker` in each instance's `settings.json` to the absolute path of that folder. Use `null` to return to a separate broker. You can switch during a run. Compiles already running continue while service changes hands.
3. Use the second command to check the change. Under `instances`, find each instance that has requested service and check `served`. Confirm the live broker's folder and Lean version in the instance's own status. A setting alone does not show that the handoff succeeded.

```powershell
python "$skill/runtime/lean_broker.py" shared start $folder
python "$skill/runtime/lean_broker.py" shared status $folder
```

The shared broker schedules all members' jobs in one queue. The first five settings below apply to the entire queue. Each instance keeps its own Lean environment, compiler version, cache, measurements and results. Look in the shared folder's `broker.log` for trouble joining or staying connected, and in the instance's `runner/lean/broker.log` for its own settings, launcher and jobs.

If an instance is missing, check its settings, runner and recent activity. The runner requests service while it runs. A client can also request it. The shared broker releases an instance after a minute without a live runner, active sessions or queued or running compiles. It continues serving the others. An instance that requested service but shows `served: false` may still be starting, switching brokers or waiting for a lock, for example during cleanup. Check again and read the shared log if it persists.

### Stopping or updating the shared service

`shared stop` affects **every connected instance**. Running compiles continue under their own hosts, but queued work and publications needing builds can stall. A client can report that the operator stopped the broker. No runner will restart it until you lift the stop. To pause dispatch for one run, use the runner's `stop` for that instance.

To load updated broker code with the same Lean environment, coordinate the interruption across the pool. Check `shared status` and wait for an idle reading with both `queued` and `running` empty for every member. If an active instance is missing or unserved, or status is falling back to an old snapshot, investigate before treating the pool as idle. Then run these commands in order from the updated installation.

```powershell
python "$skill/runtime/lean_broker.py" shared stop $folder
python "$skill/runtime/lean_broker.py" shared start $folder
python "$skill/runtime/lean_broker.py" shared status $folder
```

If the stop times out, check `stopped` and `broker_alive` separately. The stop can be in force while the old process is still exiting. Confirm that it has ended before starting its replacement. After startup, check for a new live process, `stopped: false`, the expected configuration and service for each active instance. Check each instance's version and outstanding builds as well. Work can arrive between the idle reading and the stop. Follow its original ID.

## Settings

In the instance's `settings.json` these keys go inside `lean`. In a shared broker's `settings.json` put only the five keys in the first table, directly in the JSON object. They override those keys in every instance served by the broker. Memory figures are in MiB.

| Scheduling setting | Default | Effect |
|---|---|---|
| `memory_budget_mb` | `10240` | Budget for the combined memory reservations of concurrent compiles. With `null` the broker starts from physical memory, subtracts `min_free_memory_mb` and 512 MiB per possible research session, and uses at least 1024 MiB. |
| `cpu_threads_budget` | `4` | Total threads for concurrent compiles. With `null` the broker uses twice the logical core count. |
| `min_free_memory_mb` | `2048` | Headroom to leave on the machine at each start, even for a lone compile. |
| `confidence` | `1.3` | Multiplier for the margin covering uncertainty in the memory estimates. Raising it can reduce concurrency. Zero removes that margin. |
| `max_passes` | `3` | Maximum number of times a queued job can be passed while waiting for resources. Zero prevents passing. |

The session allowance covers the main run and the capacity for subinstances, including places still free. A running subinstance's own allocation replaces the default for its place. For example, with four main slots and room for two subinstances of two sessions each, the count starts at eight. Giving one running subinstance three sessions raises it to nine. In a pool the count covers the instances the broker has started serving. Check `config.derived.max_sessions` for the count used. A derived budget can change when that capacity changes.

| Per-instance setting | Default | Effect |
|---|---|---|
| `threads` | `2` | Lean threads per ordinary compile. A calibration uses one. |
| `priority` | `below_normal` | Process priority under contention. Other choices are `normal` and `idle`. |
| `calibration_expect_mb` | `2048` | The broker uses this estimate for calibration and the runner uses it for builds. `prepare` and `verify` use it when you omit `--expect-mb`. |
| `default_spread` | `0.5` | Assumed variability of memory use above the import cost until the broker has a usable estimate from that instance's compiles. |

Give budgets, thread counts and compile estimates as positive integers unless the table allows `null`. The headroom and pass count take nonnegative integers. `confidence` and `default_spread` take finite nonnegative numbers.

Check the `config` in effect after an edit. A running broker keeps its last valid settings on rejection. Look for `config_error` in `shared status` for a pool edit, or in the instance's broker status for an instance edit. Check the runner's `state.settings_error` separately. A broker starting without valid settings cannot serve on that configuration. Correct the file and check again. Running compiles keep the threads and priority they started with.

## Why a build is waiting

1. **Locate the work.** In `builds` find the build ID, targets and counts by module status. Run `result` with the build ID and look up each module by name under `modules`. Its `job` gives the compile ID if it has one. If a queued module has no job yet, follow the imports listed in its `local` field to their rows in the same record. Once the build ends, use `reason` on a failed module to trace a dependency failure. A cached module needs no compile. If the build has ended, inspect its result even if it has disappeared from status. First require the build's own `status` to be `finished`. Then check every module under `modules`. Each must be `cached` or have `status` set to `finished` and `exit_code` set to zero.
2. **Check service.** Confirm `broker_alive`, and for a shared broker also `stopped` and `served`. Status asks a live broker to save changes, but can fall back to the saved state if it gets no answer within 20 seconds. `state_written_at` dates the last write. An unchanged state need not be rewritten. A single reading cannot prove a stall.
3. **Look for calibration.** When `waiting_for` holds an ID, the job is waiting for a measurement of its external imports. Look up that calibration job first. If calibration fails, the compile can still proceed on its own estimate. A null `waiting_for` means no calibration wait is recorded. Check the compile's own result.
4. **Check the whole queue.** In a pool use `shared status` as well. Calibrations have priority. A session's module joins the queue behind existing work when its imports become ready. Modules of `runner` and `operator` builds keep the place of the original build, so several may start ahead of a later job. Among jobs ready for resources, the broker starts the first that fits in that order. Each time the broker selects a later job ahead of one that does not fit, `passed` increases for the skipped job. A higher-priority calibration is already ahead of ordinary jobs. Once `passed` reaches `max_passes`, the waiting job can hold up later jobs across the pool. There is no time bound on the wait.
5. **Compare demand with capacity.** When other compiles are running, compare the queued job's `reserve.total_mb` with `config.memory_budget_mb`. `total_mb` is the last combined estimate made with that job included. It can be missing or out of date. Check the threads of running jobs and the waiting job against `cpu_threads_budget`. Use `result` on each job ID in its own instance for `threads`. If no compile is running anywhere under this broker, the broker ignores both budgets for the first job it can start. Queue order, the limit on passing and the machine check still apply.
6. **Check the machine.** Even that lone job must leave enough headroom after its `reserve.certain_mb`. For concurrent starts the broker also allows for memory already reserved as certain that running jobs have yet to take. Check `MemAvailable` on Linux or remaining commit on Windows. If the broker cannot read available memory, it skips new starts on that pass and logs `memory_unreadable` in the shared log for a pool or the instance log for a dedicated broker. Raising a budget cannot create headroom.

For example, suppose a job needs two threads. Its instance shows nothing running, and `reserve.total_mb` is about 5,037 MiB against a 22,016 MiB budget. Check `shared status`. If another member's compile already uses all four threads in the pool, the job must wait. Raising the memory budget would leave that wait unchanged.

Windows can have free physical RAM and little commit left. Compare **Committed** with its limit in Task Manager. If the commit limit is holding up compiles, see [recovery](../operator/recovery.md) for the page file recommendation. The user decides whether and how much to enlarge it. This does not raise a budget derived from physical memory.

### What the measurements tell you

A reservation estimates private memory for a compile and its child processes. Read `reserve.total_mb` directly when available. It includes the amounts reserved in full (`certain_mb`), expected additional use (`mean_mb`) and a shared margin for uncertainty. The broker uses the estimated spread of each job's memory use (`sd_mb`) and the broker's `confidence` setting for that margin.

`certain_mb` describes how much the broker sets aside. It starts at the baseline cost of external imports, or the entire estimate if no baseline is available, and rises to cover higher current use. Actual peaks can fall below the allowance or exceed it. `expected_mb` gives the higher of the submitted estimate and the baseline. The sum of these individual estimates leaves out how the broker accounts for uncertainty. Peaks can coincide. These budgets govern starts and cannot guarantee that memory will suffice. The broker sets no running time limit and does not kill a compile for exceeding its estimate.

For a running job, compare `measured.current_mb` with `measured.peak_mb`, the highest sample so far. A final peak of zero means no usable sample. Short peaks or a gap in service can leave the recorded peak low. The `finished` list shows up to 20 recent jobs. Use `result` for the reason, measurements and exit code. The `calibration` and `cache` fields give paths for this instance. [Lean](lean.md) explains how to compare a job with similar compiles and find the logs of a failed dependency.

## How the broker lives and recovers

For the details of session hosts and Windows containment, see [recovery](../operator/recovery.md). A live runner checks for a missing broker even while dispatch is stopped. An uncontained client can also start one. A client confined by a Windows session job waits for the runner's broker. If a request reports no broker, check the appropriate log and any deliberate shared stop. After service returns, use `wait` on an existing ID. Submit again only if the request never went through or you need a new compile.

A separate host records each compile's exit. A replacement broker can pick up queued requests and follow surviving compiles. If the host disappears without an exit record, the job can fail without a compiler verdict. Ending a research session can also cancel its outstanding compiles. Ending the runner alone leaves sessions and the broker running. A dedicated broker normally exits once the runner has marked the instance finished and sessions and compiles are idle.

Check `version` and `version_error` together. Both can be null during startup. A version error leaves the environment unidentified by version, even if some cached work is available. Check `launcher` separately. For `lake env lean`, `direct: true` means the broker obtained the environment from Lake and invokes Lean in it. If that failed, `reason` explains why it uses the configured command. A slow environment refresh during a settings edit can delay polling for the whole pool.

Use [recovery](../operator/recovery.md) for these instance procedures.

* **Updated broker code only.** For a dedicated broker, check for a live runner and idle broker before replacing just the broker process. For a shared broker use the pool procedure above. Never end a shared PID to service one instance.
* **A change to Lean or its libraries.** Identify every instance using the changed installation or project, including those outside the pool. Stop dispatch and wait for `cleanup --dry-run` to show empty `conditions` for each before changing the environment. Use a new `lean.cache_epoch` for each affected instance and run `restart-broker` for each. This renews service for that instance alone. A shared process can keep the same PID. Check the new `environment_key` and expected `version` in each instance before restoring its previous dispatch mode. The key reflects `command`, `cwd`, `env` and `cache_epoch`. Changes to library files in place can leave it unchanged without a new epoch. Rebuilding the library checks that the files compile. It leaves the structural index of declarations as it was. Lean can now interpret unchanged source differently, so the statements recorded in that index may describe the earlier environment.
* **Reclaiming disk space.** Use the runner's `cleanup` procedure. It can interrupt service for that instance while the others continue. Job logs and build results may then be unavailable. Preserve evidence you need first. The broker can also remove a completed build's temporary `lib` folder during normal operation. Files there can share storage with the cache, so adding their sizes can overstate what cleanup would recover.
