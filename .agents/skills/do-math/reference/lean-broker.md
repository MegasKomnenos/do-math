# Operating the Lean broker

Research sessions send their Lean files to a compilation service called the **Lean broker**. The runner uses the same service to check proposed publications. The broker decides which files can compile at the same time and saves the results for later use.

A dedicated broker serves one instance. Several instances on the same machine can also share a broker. Together they form a **pool** with one queue, one memory budget and one thread budget. Each instance keeps its own Lean environment, cache, measurements and results.

A **compile** runs Lean on one file. A **build** checks the files the caller names and the modules they import from the same source tree. The broker can reuse compiled modules from the cache. Each file that still needs compiling gets its own **job** in the queue.

Look up a build or job in the instance that submitted it. To find out why it’s waiting, check every instance sharing the queue.

For an existing run, follow [Operations](operations.md) to match the instance to its installation **before issuing any command**. Even a status query can ask the broker to write to the instance.

In the PowerShell examples, `$skill` is the absolute path to the installed do-math folder and `$instance` is the absolute path to the instance.

## Choose which instances share resources

For a single instance, leave `lean.shared_broker` at `null`. The runner starts a dedicated broker.

If several instances use the same machine, a shared broker lets one instance use capacity the others leave idle. A large compile in one instance can then delay work in another.

If you run more than one broker on the machine, set explicit budgets for each dedicated broker and each pool. Otherwise several brokers can each count on using the same resources.

Keep incompatible installations in separate pools. An older broker can pick up requests from a newer client and apply different resource limits. Leave the older instances with their matching installation and choose a different folder for the new service.

Allow for other work on the machine too. Even when you choose a shared broker, `init` builds the initial library under a temporary broker of its own. A [package run](../operator/package.md) also has its own broker and uses the default scheduling budgets.

### Connect to a shared broker

Choose a folder for the service outside all instances. Set `$folder` to its absolute path. If the pool already exists, check its status first.

```powershell
python "$skill/runtime/lean_broker.py" shared status $folder
```

If the pool is running and `stopped` is false, check the [settings](#settings) and skip to the connection steps below. If the pool is down, check the budgets in its `settings.json` before starting it.

**Starting a stopped pool lifts the stop for everyone.** Existing members can resume queued work immediately. If `stopped` is true, wait for `broker_alive` to become false and confirm that service should resume for the whole pool before you start it again.

Use `shared start` to create a pool or bring it back online.

```powershell
python "$skill/runtime/lean_broker.py" shared start $folder
```

For a new pool, the command creates the folder and its `settings.json` if needed. Adjust the [budgets](#settings) before connecting instances.

1. Set `lean.shared_broker` in each instance’s settings to the absolute path of the shared folder. The program checks that the folder already contains the `instances/` directory created by `shared start`.
2. Once the runner or a client requests service, [check which broker answered](#check-which-broker-answered). Confirm the intended pool, configuration and Lean version for each instance.

You can switch brokers during a run. Compiles already running continue while service changes hands. To return to a dedicated broker, set `lean.shared_broker` to `null` and check that the new live broker’s receipt no longer names a shared folder.

## Settings

The scheduling budgets limit which compiles can run **together**. Even a compile larger than a budget can start on its own if the machine has enough memory available. The broker sets no time limit on a running compile and won’t stop it for exceeding its estimate.

For a dedicated broker, put the scheduling settings under `lean` in the instance’s `settings.json`, for example `lean.memory_budget_mb`.

For a pool, put only the five settings below **directly in the shared folder’s `settings.json`**. They apply across the pool. If you omit a key, the pool uses the default below, even if a member instance specifies a different value. All memory figures are in MiB.

| Scheduling setting | Default | Effect |
|---|---|---|
| `memory_budget_mb` | `10240` | Limits the combined memory the broker reserves for concurrent compiles. Use `null` for an automatic budget based on physical memory and session capacity. |
| `cpu_threads_budget` | `4` | Limits the total threads for concurrent compiles. With `null` the broker uses twice the logical core count. |
| `min_free_memory_mb` | `2048` | Specifies how much memory to leave available on the machine at each start, even for a lone compile. |
| `confidence` | `1.3` | Scales the margin for uncertainty in memory estimates. Raising it can reduce concurrency. Zero removes that margin. |
| `max_passes` | `3` | Limits how many times a later job can go ahead of a job waiting for resources. Zero prevents passing. |

With `memory_budget_mb` set to `null`, the broker subtracts `min_free_memory_mb` and 512 MiB per session slot from physical memory. If that leaves less than 1024 MiB, the broker uses 1024 MiB. A dedicated broker counts all slots in the instance’s top-level `max_sessions`, even the idle ones. A shared broker adds up the `max_sessions` limits it has accepted for all the instances it’s serving.

Check `config.derived.max_sessions` for the count in use. A change in membership or an accepted edit to `max_sessions` can change the automatic budget. An explicit budget stays fixed.

### Settings that apply to one instance

Keep the following settings under `lean` in the **instance’s** `settings.json`, even when it shares a broker.

| Per-instance setting | Default | Effect |
|---|---|---|
| `threads` | `2` | Sets the Lean thread count for each ordinary compile. A calibration job measuring import costs uses one thread. |
| `priority` | `below_normal` | Sets process priority when jobs compete for resources. Other choices are `normal` and `idle`. |
| `calibration_expect_mb` | `2048` | Supplies the memory estimate for calibration and runner builds. The candidate commands `prepare` and `verify` also use it when the caller omits `--expect-mb`. |
| `default_spread` | `0.5` | Estimates how much memory use above the cost of imports varies from one compile to the next when the broker lacks usable measurements for this instance. |

Use positive integers for budgets, thread counts and compile estimates unless the table allows `null`. The settings `min_free_memory_mb` and `max_passes` take nonnegative integers. Use finite nonnegative numbers for `confidence` and `default_spread`.

### Check that an edit took effect

A running broker keeps its last valid settings if it rejects an edit. Look for `config_error` in `shared status` for a pool edit or in the instance’s broker status for an instance edit. Check the runner’s `state.settings_error` separately.

Check the settings in `config` against the values you intended. For a pool, check the settings of an active member too. The pool’s status shows its last saved configuration, and an instance may still be joining. For `null` budgets, compare the calculated values using the machine and session counts in `config.derived`.

If a broker has no valid settings at startup, it cannot begin serving. Correct the file and check again. Compiles already running keep the threads and priority they started with.

## Check which broker answered

Start with runner status. Its `lean` object gives the broker’s report for this instance. To get just that report, use the broker’s `status` command.

```powershell
python "$skill/runtime/lean_broker.py" status $instance
```

Check which service the instance is using and how recent the information is. A live broker can still be starting up or too busy to answer.

* **Identify the process.** If `broker_alive` is true, the process named in the broker’s receipt was alive when the client checked. If `broker.shared` gives a path, set `$folder` to that path. If the broker is down, look up `lean.shared_broker` in the instance’s `settings.json` to see which service the instance requested.
* **Check for a response.** The client asks the broker to save pending changes. A value of `true` in `state_request_answered` means the broker acknowledged that request. The timestamp in `state_written_at` can still be old because an unchanged queue needs no new write.

If `state_request_answered` is false, the client has only the last saved data. It may have waited 20 seconds without an answer or been unable to send the request. An empty queue in that report can miss work already under way. Even when the broker answers, more work can arrive after the check.

During a restart, `version` and `version_error` can briefly describe the previous broker. Both fields can then be null while the new broker checks Lean. Wait for the new broker to answer a status request before relying on the version. If `version_error` reports a failure, the Lean version is unknown even if some cached work is available.

If Lean starts slowly or fails to find a library, check `launcher`. For a command such as `lake env lean`, `direct: true` means the broker obtained the environment from Lake and runs Lean in it. If that step failed, `reason` explains why the broker fell back to the configured command. A slow environment refresh after a settings edit can delay responses across a pool.

### Check the pool and its members

Run `python "$skill/runtime/lean_broker.py" shared status $folder`. Check `broker_alive` and `stopped` for the whole service. The top-level `config` comes from its saved state.

Each entry under `instances` represents a request for service. The client reads members in turn, so their queues can describe different moments. Check again during a transition.

| What you see | What to check |
|---|---|
| `served: true` | A live broker’s receipt for this instance names the shared folder. The member could still be starting. Check its own `state_request_answered` before relying on its queues. |
| `served: false` | The instance may be switching brokers or waiting for a lock, for example during cleanup. Check the shared log if this persists. |
| An `error` with `served`, `queued` and `running` all null | The client couldn’t verify the instance format, so it skipped the queue check. The instance’s status is unknown. Read the error, preserve the files and the request for service, and use the installation that created the instance. |
| An expected instance is missing | Check its settings, runner and recent activity. Listing the pool in settings alone doesn’t request service. The runner or a client must ask for it. After a minute with no live runner, active sessions or queued or running compiles, the broker can release the instance. |

For trouble joining or staying connected, read `broker.log` in the shared folder. For one instance’s settings, launcher and jobs, read `runner/lean/broker.log` under that instance.

## Trace a waiting publication or compile

The runner publishes changes to the canon one at a time. A publication waiting for a build can occupy a session slot and delay every publication behind it. Before changing a budget or restarting a service, find out which module the build needs. It may be waiting for another file, a measurement or room to start.

### Find the build and the module it needs

**For a publication**, follow `state.publish_queue` and `state.publication` in runner status. Look at the publication stage.

* At `apply`, the runner can be waiting for service before it has a build ID. Check for a deliberate shared stop and read `state.last_error` with its time.
* At `build`, use `state.publication.build`. The runner can retry an interrupted build under another ID, so check which build it’s waiting for now.

**For a session’s build**, start with the submission receipt. If you don’t have it, look for the session and targets under `builds` in that instance’s broker status. For a candidate check, look for `build` in the session’s `work/prepare/state.json` or `work/verify/state.json`. Make sure the record belongs to the check you’re investigating.

Set `$id` to the build ID, or to the job ID for a single compile. A record can still be available after it leaves the status listing.

```powershell
python "$skill/runtime/lean_broker.py" result $instance $id
```

Exit 0 means you retrieved the record. For a duplicate, repeat the lookup with the ID in `duplicate_of`. A `submitted` request may have no saved module data yet. If the ID is unknown, check the instance, the ID and whether cleanup could have removed the result.

While a build is in progress, `status` shows how many modules are at each stage. Use `result` to see the individual rows under `modules`. If the broker doesn’t answer a request for an update, `result` can still show an older record. To check whether the broker is responding, use `status` and look at `state_request_answered`.

Start with the target module and follow its imports.

* A `cached` module needs no new compile.
* A queued module with no `job` can be waiting for its imports. Follow the names under `local` to their rows until you find the pending jobs.
* For each job ID, check the instance’s `queued` and `running` lists. If you started with a single compile, look up its ID here too.

### If the build has ended

A successful build has `status: finished` and a successful result for every module. A `cached` row passes. Every other row needs `status: finished` and `exit_code: 0`.

If Lean rejected an import, the target may never have run. Follow `reason` through the failed dependencies to the original failure. If the module has a job ID, use it with `result` to check `reason` and `exit_code`. Look for `stdout.log` and `stderr.log` under `runner/lean/jobs/<job>/` in the instance. A job can fail before Lean starts and leave no compiler logs. [Working in Lean](lean.md) explains the summary from `wait` and how to interpret exit codes.

A failed build can prevent the change from entering the canon. Even after a successful build, the runner has further publication checks to make. Follow [Recovery](../operator/recovery.md) to find out what happened to the candidate.

### If a job is queued

A job may have to wait for a measurement before it can compete for resources. Check `waiting_for` in the instance’s `queued` list. If it names a **calibration** job, follow that ID first. Calibration measures how much memory Lean needs to load the libraries the file imports directly from outside the source tree. If calibration fails, the compile can proceed on its own estimate. A null `waiting_for` tells you only that there’s no recorded wait for calibration.

If the job is ready but still waiting, check what’s ahead of it. For a pool, use `shared status` even if the waiting job’s instance shows nothing running. The lists group jobs by instance. To compare places in the queue, use `result` for each job and look at `kind` and `submitted_at`.

Among jobs ready to run, calibration jobs come before ordinary compiles. Within each group, earlier jobs take precedence. A module in a session’s build joins the queue once its imports are ready. In a build submitted as `runner` or `operator`, each module keeps the place of the original build. Several can therefore start ahead of a job submitted while that build was under way.

The broker starts the first job that fits, subject to `max_passes`. Each time a later job starts, `passed` increases for every ready job it passed. Once a job reaches `max_passes`, no job behind it can start while it waits. If your job appears to fit, look for an earlier job at that limit and check what’s keeping it from starting. There’s no time bound on the wait.

### Compare the queue with both budgets

If **other compiles are running**, the waiting job must fit alongside them within both budgets in `config`.

* **Threads.** Use `result` on the waiting job and each running job in its own instance. Compare the sum of their `threads` with `cpu_threads_budget`. Work in another instance can occupy all available threads even when plenty of memory remains.
* **Memory.** Compare the waiting job’s `reserve.total_mb` with `memory_budget_mb`. This is the broker’s last estimate of the memory it would reserve for that job and all running jobs together. It can be missing or out of date. Adding up the individual `reserve.expected_mb` figures is unreliable because the broker allows a shared margin for uncertainty.

If **no compile is running**, neither budget blocks a start. Queue order still matters, and even a lone job can wait indefinitely for enough memory on the machine.

### Check available memory on the machine

Before each start, the broker checks that the machine has room for the new job while leaving `min_free_memory_mb` available. Raising a scheduling budget cannot create that space.

You can estimate how much space the broker needs from the job records. The figures can change between readings.

1. Start with the waiting job’s `reserve.certain_mb`. This is the amount the broker counts in full, usually the baseline cost of loading direct external imports. Without a baseline, it counts the entire submitted estimate (`expect_mb`).
2. Allow for running compiles still loading their imports. For each one whose `measured.current_mb` is below its `reserve.certain_mb`, add the difference. The broker reserves that much space for the running job even before it uses the memory. If usage exceeds the original reservation, `reserve.certain_mb` can rise with it.
3. Add `min_free_memory_mb`. Compare the total with `MemAvailable` on Linux or the remaining commit on Windows. If the broker cannot read available memory, it skips starts on that pass. Look for `memory_unreadable` in the shared log for a pool or the instance log for a dedicated broker.

Windows can have free physical RAM and little commit left. In Task Manager subtract the current **Committed** value from its limit. If the limit is delaying compiles, see [Recovery](../operator/recovery.md) for the page file recommendation. The user decides whether and how much to enlarge it. Increasing the commit limit leaves a budget derived from physical memory unchanged.

### Interpret measurements

The broker samples private memory for each compile and its child processes. For a running job, compare `measured.current_mb` with `measured.peak_mb`, the highest sample so far. A final peak of zero means there was no usable sample. Short peaks or a gap in service can leave the recorded peak low.

Compare the peak with `expect_mb` to judge the caller’s estimate. The broker uses the higher of that estimate and the baseline for `reserve.expected_mb`. Several jobs can peak at the same time and exceed their estimates.

In `status`, the `finished` list shows up to 20 recent jobs. Use `result` for a job’s reason, measurements and exit code. The `calibration` and `cache` fields in status give paths for this instance. [Working in Lean](lean.md) explains how to compare similar compiles.

## Recover service or change the installation

If there’s no broker, check the appropriate log and look for a deliberate shared stop. You can use `status` and `result` without starting a broker. Submitting work, waiting for unfinished work or asking for the Lean version can start one.

A live runner checks for a missing broker even while dispatch is stopped. On Windows, if the session’s process restrictions prevent the client from starting a broker, the client waits for the runner to start one. [Recovery](../operator/recovery.md) covers session hosts, Windows containment and runner replacement.

A compile can outlive the broker that started it. A separate process, the job host, records how it ended. A replacement broker can follow surviving compiles and pick up queued requests. If the host disappears without recording an exit, the job can fail without a compiler verdict.

Ending a research session can cancel its outstanding compiles. Ending the runner alone leaves sessions and the broker running. A dedicated broker normally exits once the runner has marked the instance finished and sessions and compiles are idle.

After service returns, use the original ID to collect a job or build you submitted directly.

```powershell
python "$skill/runtime/lean_broker.py" wait $instance $id
```

If the request never went through or you need a new compile, submit again. For a candidate check, the session repeats `prepare` or `verify` to obtain the receipt. Leave publication retries to the runner.

### Stop or restart a shared service

**A shared stop affects every connected instance.** To pause dispatch in one run, use the runner’s `stop` for that instance. Current turns can still submit compiles under a dispatch stop.

If you need pending work to finish first, keep the broker available. Check for queued and running compiles, active builds and publications still at `apply`.

After `shared stop`, running compiles continue under their own hosts. Collection of their results waits for service to return. Queued work and publications needing builds can stall. Clients can report that the operator stopped the broker. No runner will restart it until you lift the stop.

```powershell
python "$skill/runtime/lean_broker.py" shared stop $folder
python "$skill/runtime/lean_broker.py" shared status $folder
```

Check both `stopped: true` and `broker_alive: false` before restarting. If the stop times out, the stop can be in force while the old process is still exiting.

To restore service, run `shared start` followed by `shared status` as in the connection procedure. Check for a new live process, `stopped: false` and the expected configuration. Confirm that the broker serves each active instance and check each instance’s Lean version and outstanding builds.

### Replace broker code with Lean unchanged

Use this procedure only for an update compatible with every affected instance. Coordinate a shared interruption across all members. Follow [Recovery](../operator/recovery.md) to install the updated code before ending any process and restart the runner first if necessary.

* **Dedicated broker.** Confirm the runner is alive. Wait until the broker answers a status request with both `queued` and `running` empty and no active builds. Follow Recovery to replace just that broker and verify the new receipt and Lean version.
* **Shared broker.** Check `shared status` and the individual instance reports. Wait for empty `queued` and `running` lists and no active builds for every member. If an active instance is missing, a member is unserved or a broker hasn’t answered, investigate first. Use the shared stop and restart procedure above from the updated installation. Never end a shared PID to service one instance.

Work can arrive after the idle reading. The replacement can pick it up. Follow the original ID and allow for gaps in measurements if a compile spanned the restart.

### Change Lean or an imported library

Identify every instance using the installation or project, including instances outside the pool. Follow [Recovery](../operator/recovery.md) for the full procedure.

1. Stop dispatch and wait for `cleanup --dry-run` to show empty `conditions` for every affected instance before changing the environment. The preview checks saved jobs and builds. Check for uncollected requests as well. If the broker didn’t answer or a request still shows `submitted`, trace outstanding requests before relying on empty lists.
2. Give each affected instance a new `lean.cache_epoch` and run `restart-broker` for each one. This renews service only for that instance, so a shared process can keep its PID. Confirm that the broker answered the status request and reported the new `environment_key` and expected `version`. The key reflects `command`, `cwd`, `env` and `cache_epoch`. Library files can change in place without changing that key.
3. Before restoring the previous dispatch mode, build the canon as described in Recovery. This checks compatibility but leaves the structural index in `canon/index.json` untouched. Lean can interpret unchanged source differently, so the recorded statements and dependencies may describe the earlier environment.

#### What the compatibility build leaves open

A session waiting for its next turn may already have checked a candidate. Changing `lean.cache_epoch` prevents reuse of modules cached under the old key. But repeating `prepare` or `verify` in that session can return the earlier build if the candidate files and structural revision are unchanged.

To identify the structural revision, look at `revision` in `canon/index.json`. It starts at zero. When a publication rebuilds the Lean library, the runner records that publication’s sequence number there. Even a proof replacement with identical Lean text triggers a build. A publication that updates only a question account advances the sequence shown by `canon_tool.py index` while leaving the structural revision unchanged.

Use `result` with the candidate’s build ID and follow any `duplicate_of`. Compare the build’s `environment_key` with the current key. The build record omits the Lean version. Compare any version evidence saved at the time of the check with the version the broker now reports. If the keys or versions differ or evidence is missing, identify what remains unverified in the new environment.

### Reclaim disk space

Preserve needed evidence before following [Recovery](../operator/recovery.md) for the runner’s `cleanup` procedure. Cleanup can interrupt service for that instance while others continue. Job logs and build results may then be unavailable.

During normal operation the broker can also remove a completed build’s temporary `lib` folder. Files there can share storage with the cache, so adding their sizes can overstate what cleanup would recover.
