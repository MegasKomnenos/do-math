# Starting a run

Agree with the user on the problem in words, then check that the Lean definitions and theorem express it. The researchers will try to prove or refute the proposition as stated in Lean. Both versions stay fixed for the life of the instance.

Preparation and launch are separate. Inspect the sources, then use `init` to create the instance and compile the library without starting research. Show the user what compiled and explain the access and resources the researchers will have. **Wait for confirmation of the proposition and permission for unattended operation before launching with `start` or `run`.**

For an instance someone else prepared, [identify it and check its state](../reference/operations.md) first. If research has never started, verify that initialization finished and find out what the user has already confirmed.

## Prepare a place to work

Use Windows or Linux with Python 3.12 or later, Git and the Lean environment the problem requires. The program supplies its own Git identity for local commits.

Check that the account running the commands can launch both native command-line clients, Codex and Claude, and that both are authenticated. Each official review requires reports from both Claude Opus and GPT-6.2-Sol, even if you choose a single provider for all six research roles.

Choose a stable location for the instance. It stores absolute paths and has its own Git repository. Allow gigabytes of space for sessions, builds and history. Use an absolute path that does not yet exist. Keep it outside a development repository or use `git check-ignore` in that repository to verify it ignores the location.

Prepare the input files separately. The examples use PowerShell. Substitute your own paths throughout.

```powershell
$skill = 'C:/repository/.claude/skills/do-math'
$runner = "$skill/runtime/runner.py"
$instance = 'C:/research/odd-sum'
$prep = 'C:/research-input'
```

## State and test the proposition

Work out what the user’s statement means before translating it into Lean. Identify the objects and their domains, the assumptions, the order of the quantifiers and any conventions at the boundaries. If more than one reading is possible and the choice changes the claim, ask the user which they intend. Write the statement and definitions in `root.md`, including all known small cases the user supplied. Use English and UTF-8 throughout the instance.

### Decide what belongs in the initial library

Decide with the user which earlier results to include at the start and which to send for review. Adding work to the initial library bypasses peer development and does not trigger an official review.

At initialization, the runner counts a complete Lean proof as accepted. Check the sources, records, dependencies and axioms of any theorem you include on the strength of its Lean proof.

A proof supplied only in writing remains unconfirmed. Before it can settle its statement, a reviewer must confirm that the argument is correct and accept the proof.

Keep any work the user wants assessed out of the initial library. Prepare it for [submission or ordered intake](contributions.md#submit-mathematics-for-review).

If a proof is already in the library, you can [request a comprehensive review](../reference/operations.md#follow-a-request-to-its-effect) by naming its declaration with `--element`. The runner can also schedule a review in response to a recorded concern or a conflict between accepted arguments. The outcome can change the standing of either kind of proof.

Inspect everything in `canon/lean/` and `canon/records/`, including files Git normally ignores. Initialization copies both directories and includes even ignored files in the first local Git commit. Leave unrelated files and private notes outside them.

### Lay out the files

Separate the definitions from the theorem the researchers will work on. New lemmas can then import the definitions without importing the root. The root module can use those lemmas without creating a cycle.

At initialization the runner locks every local module the root module imports, directly or indirectly. Finish the definitions and declare no axioms. Researchers cannot fill a gap in a locked module later. Even if they prove the same statement elsewhere, the unfinished proof in that module would prevent packaging. For open claims or proofs that exist only in writing, use modules outside those imports or submit the work through [intake](contributions.md#bring-in-a-development-in-order).

The example below asks whether the first $n$ positive odd numbers sum to $n^2$ for every natural number $n$. In `root.md`, specify that the natural numbers include zero and the empty sum is zero. Give the expected sums of 9 for three terms and 16 for four. Arrange the files under `$prep` as follows.

```text
root.md
settings.json
canon/
  lean/OddSum/Defs.lean
  lean/OddSum/Root.lean
  records/OddSum/oddSum.md
  records/OddSum/sum_eq_square.md
  bibliography.bib                     optional
```

Choose one top-level library name. Avoid `Init`, `Lean`, `Std`, `Lake` and the first component of any imported library, including `Mathlib`. Use ASCII letters, digits and underscores for module path components, starting with a letter or underscore. Avoid names differing only in case.

### Check the definitions and theorem on known cases

First check the definitions against values you know independently of the proposed theorem. Write the checks so that a wrong value stops compilation. Then prove the corresponding cases of the proposed theorem directly. Using the open theorem would bring its `sorry` into the check.

Here `oddSum 4 = 16` checks the definition against the expected sum. The corresponding check of the theorem, `oddSum 4 = 4 * 4`, also tests the formula proposed for the right-hand side.

Write `Defs.lean` using Lean’s module system and expose the public declarations. If you need imports, use `public import` after `module`. Keep them narrow because later modules that use these definitions inherit the imports.

```lean
module

@[expose] public section

namespace OddSum

def oddSum : Nat → Nat
  | 0 => 0
  | n + 1 => oddSum n + (2 * n + 1)

example : oddSum 0 = 0 := by decide
example : oddSum 3 = 9 := by decide
example : oddSum 4 = 16 := by decide
example : oddSum 0 = 0 * 0 := by decide
example : oddSum 3 = 3 * 3 := by decide
example : oddSum 4 = 4 * 4 := by decide

end OddSum
```

In `Root.lean`, import the definitions and state the open theorem. Leave the proof as `by sorry`.

```lean
module

public import OddSum.Defs

@[expose] public section

namespace OddSum

theorem sum_eq_square (n : Nat) : oddSum n = n * n := by
  sorry

end OddSum
```

Compare each case with the general statement. Check the endpoints of ranges, coercions and operations such as subtraction on natural numbers, which stops at zero.

Check whether the hypotheses can hold together. A mistranslation can make the theorem vacuously true. Give an example satisfying all the hypotheses when you can. If no example is known, explain what you could check and whether existence is itself part of the problem. A failed search for an example does not establish impossibility.

An `example` lets you check a case without adding an element to the canon. A named public theorem becomes an element and needs its own record.

Keep kernel checking enabled. Exclude `debug.skipKernelTC`, commands such as `#eval` and `run_cmd`, and custom programs such as macros, elaborators, syntax extensions and initializers. Ordinary notation is fine. Inspect the sources with [the source search](results.md#inspect-the-lean-sources). Compilation alone does not enforce these conventions.

### Allow for a possible registry submission

If the user may want to submit the result to a registry, consider what will go into `Challenge.lean`. The package command combines the original definition modules and root module in this file and may add a separate main statement. Put long checks in a module outside the root’s imports.

For `Challenge.lean` the command checks limits of 1,000 lines and 100 KiB. Each external import must begin with `Init`, `Lean`, `Std` or `Mathlib`. Directly importing another package can violate that rule even if Mathlib depends on it. Exceeding these limits can leave a completed package unsuitable for submission.

### Write the records and preserve the sources

Write a record for each public element, including public Lean type class instances. Private helpers and generated auxiliaries such as structure fields need none. The path follows the full declaration name. For `OddSum.sum_eq_square`, the file `records/OddSum/sum_eq_square.md` could read as follows.

```markdown
---
weight: unit
short: square formula for oddSum
---
## Description

The sum of the first $n$ positive odd numbers equals the square of $n$.

## Statement

For every natural number $n$, including zero, the sum of the first $n$ positive odd numbers is $n^2$.

## Explanation

The parameter counts terms. The empty sum is zero. To extend the sum of $n$ terms, the recursion adds $2n + 1$.
```

Give each record a `weight` in the header and a nonempty `## Description` in the body. Use `weight: unit` for the root and other results or objects a reader would name in an outline. Use `step` for a move within a proof. The map folds steps into the connections between results, and the paper can explain them within the argument.

The optional `short` field gives readers a brief name for the element on the frontier. Use the sections shown above to state the claim or definition in words and explain the conventions. Use each heading once. For the open root, omit `proves`, `refutes` and `## Proof`.

If the problem comes from the literature, enter its source and earlier work named by the user in `bibliography.bib`. In the root record’s `## Literature` section, cite keys in square brackets and say what each work establishes and how much you actually read.

Reserve the header field `source` for a work that supplies the result itself. The paper can cite that work in place of a proof. A work that only poses the problem belongs in the literature section. See [Records](../reference/records.md) for further examples.

## Configure the run

Use `settings.json` to choose the Lean environment, capacity, models, review criteria and tools for this run. You can omit the file to use all the defaults.

Before recording any settings, explain who will receive them and where they will be stored. This includes environment values for Lean (`lean.env`) and for servers under `mcp_servers`.

* `init` writes the full settings, including defaults, to the instance before compilation. On success it includes `settings.json` in the first local Git commit.
* At launch, the runner saves the current settings in the session’s `input.json` and `pack.md`. The command-line client sends the contents of `pack.md` to the model provider as the session’s first prompt. Editing the settings later leaves those copies and the initial commit intact.

**Keep credentials out of the settings unless the user knowingly authorizes this storage and disclosure.**

### Set up Lean

Specify the settings you want to override in a JSON object. If the library needs only Lean, the defaults use `["lean"]` and `["lean","--version"]` without a project.

For Mathlib, set `cwd` to a Lake project that declares the pinned dependency in `lakefile.toml`. The project needs `lean-toolchain`, `lake-manifest.json` and a built copy of Mathlib under `.lake/packages/mathlib/`. A checkout of Mathlib itself lacks that layout. The [Lean broker](../reference/lean-broker.md) compiles the instance’s modules and assumes the external library is ready.

```json
{
  "schema": 1,
  "cli": {"codex": "C:/tools/codex.exe", "claude": "C:/tools/claude.exe"},
  "lean": {
    "command": ["C:/tools/lake.exe", "env", "lean"],
    "version_command": ["C:/tools/lake.exe", "env", "lean", "--version"],
    "cwd": "C:/research/lean-project",
    "env": {},
    "cache_epoch": "initial"
  }
}
```

Use absolute paths where needed. Give literal environment values in `lean.env`. JSON does not expand shell variables. Check the Lean version in the intended environment.

If several instances use the same machine, [share the compilation service](../reference/lean-broker.md) or assign each instance an explicit resource budget. Keep incompatible installations in separate pools. Leave any older shared broker running for its users.

Start the shared service before setting `lean.shared_broker` to its absolute directory. Allow for extra load during `init`, which uses a private broker even with that setting.

The default allowed axioms are `propext`, `Classical.choice` and `Quot.sound`. Never allow `sorryAx` or quietly weaken the user's assurance requirements.

### Choose capacity and models

Decide with the user how much work the machine and accounts can support at once. The six roles share the runner’s session slots. A single review can also start several model conversations outside those slots. Reducing the slot count can lower peak load, but total spending remains unbounded.

| Setting | Default and consequence |
|---|---|
| `max_sessions` | 4 slots. Sessions count while `starting`, `running` or `publishing`. Examinations, sub-reviews and search readers use no runner slots. |
| `launch_interval`, `explore_every` | Fresh attempt and exploration launches share a 180-second interval. Each fresh attempt requests exploration by default. An eligible explorer still needs a free question and capacity. |
| `organizer_every_records` | The runner schedules an organizer when three published changes await organization. Count each change ID once, even if it covers several records or only part of a candidate. Comprehensive reviews and organizer decisions do not count. |
| `max_end_resumptions` | Each session can take 1,000 additional turns by default. The limit is fixed at launch. If this limit ends a producer’s session, the runner sends any retained work to a peer, even if the investigation is unfinished. If the producer hands over the task or runs out of room in the conversation, a new session in the same role continues the investigation. |
| `retry_seconds`, `retry_max_seconds` | By default, delays for failed jobs and blocks on unavailable models start at 60 seconds and double on repeated failures up to 1,800 seconds. |

Each role has an ordered list of models to try. A failed launch can block one model for 60 seconds while the job becomes eligible to try another after just one second. The usual scheduling limits still apply. Invalid output can delay the job itself, even when another model is available.

A usage limit can block all models from one provider until the reset time it reports. An existing conversation needs its original model to resume. See [Recovery](recovery.md#check-model-availability) to find out what’s holding up a job.

The shared list, `models`, defaults to `[{"model":"codex/gpt-6.2-astra","effort":"xhigh"}]`.

If you omit `roles`, the runner uses the table below **even if you change `models`**. Supplying `roles` replaces the whole table. Any role missing from your replacement then uses `models`.

| Role in the default `roles` map | Model at `xhigh` effort |
|---|---|
| `attempt`, `explore`, `organizer` | `codex/gpt-6.2-astra` |
| `formalizer` | `codex/gpt-6.2-sol` |
| `peer` | `claude/claude-opus-5-5` |
| `review` | `claude/claude-fable-5-2` |

Peers and organizers request an advisory examination in a fresh conversation. The default `adversarial_models` list specifies GPT-6.2-Sol at `xhigh`. If the list is empty or none of its models produces a report, the examination command can try the requesting session’s own model and effort in a fresh conversation, unless it already tried that combination. Official review still requires both independent reports.

The default `search` settings are `{"model":"claude/sonnet","effort":"medium","parallel":8}`. Searches and tests of index descriptions share eight reader slots per instance. Separately, up to eight searches can load the research into memory at once. `parallel` sets both limits.

If the configured reader leaves some search material unread, search can ask `codex/gpt-6.1-terra` at medium effort to read the remainder. Description tests use only the configured reader.

### Check the criteria for accepting proofs

A reviewer can confirm that a proof is correct and still withhold acceptance to seek an improvement. Researchers can use the deduction, but the proof cannot settle its statement while the hold remains. Both settings under `acceptance` default to true. Change either only at the user’s request.

* With `decline_reducible_proofs` enabled, reviewers withhold acceptance if they can explain where and how to simplify the proof.
* With `decline_uncomprehended_computation` enabled, reviewers withhold acceptance if researchers establish a step in their own argument solely by extensive computation without explaining why it holds.

A theorem established in the literature remains eligible for acceptance even if its proof relies on extensive computation. Reviewers can also accept a faithful Lean formalization of that computation. They check the source, formulation, hypotheses and application. The simplification criterion still applies when enabled.

### Check tool access

By default, `mcp_servers` connects researchers to scholarly-mcp with `--public-only`. Each session can start its own server. Public mode avoids simultaneous institutional logins by limiting access to sources available without them.

Supplying `mcp_servers` replaces the entire map. For a local server set `command`, `args` and any `env`. For an HTTP server use `url` and the supported transport settings. An empty object removes attached servers while leaving shell and network access available.

Check the configured server before launch and after changes. For the default installation, from `services/scholarly-mcp` run the following with its virtual environment's Python.

```text
<python> -m unittest tests.test_mcp.MCPContract.test_public_only_serves_the_login_free_sources_and_refuses_the_rest
```

This checks local startup, source listing and refusal of a subscription source without contacting an external service. It cannot establish availability of a particular paper. If the server is missing, consult its README. If the user agrees to proceed without it, explain what access researchers will have. `init` checks for local server executables but cannot establish that a connection works.

## Initialize and inspect the result

If a previous `init` failed or was interrupted, [check what it left behind](#if-initialization-fails-or-is-interrupted) before retrying.

```powershell
python $runner init $instance --root "$prep/root.md" --canon "$prep/canon" --root-declaration OddSum.sum_eq_square --settings "$prep/settings.json"
```

Omit `--settings` to use defaults. Allow several minutes for calibration and compilation. The command copies the sources and records, writes `settings.json`, compiles the library and creates `canon/index.json`. It generates the views and makes the first Git commit. No research session starts.

After a successful `init`, inspect the copied files and settings. Read the initial frontier in `knowledge/frontier.md` and look up the root under `entries` in `canon/index.json`. The root should be open. If another declaration already settles or refutes it, investigate what the initial library establishes before proposing a launch.

Use [Contributions](contributions.md) to give future sessions standing instructions with `input`. If the user wants earlier mathematics processed first, submit it in dependency order with `intake` and check the copies and their order. The runner can refuse the intake and start research in the same pass. To prevent that, [launch under a stop](#launch-and-hand-over) once you have permission.

### If initialization fails or is interrupted

If the shell timed out, check the system process list for `runner.py init` with this destination. Wait until you can confirm that `init` has ended before intervening or retrying. Read stderr and check the destination. Even a folder with `instance.json` can be incomplete. Verify that it has its own `.git` directory and the first commit before treating it as initialized.

If `init` was interrupted during the build, check for a surviving **private broker** even if you configured a shared one. Leave the shared service running.

1. With `$instance` still pointing to the partial folder, run `python "$skill/runtime/lean_broker.py" status $instance`. Check `builds`, `queued` and `running` for outstanding work. If `state_request_answered` is false, these lists come from saved data alone. Check the broker log and surviving processes before treating the lists as current.
2. Check `broker_alive` in that output. If it is false, recheck after a few seconds. A new broker may still be writing `runner/lean/process.json`. When the PID and creation identity in that file match a live process, status reports `broker_alive` as true and shows the file's contents under `broker`.
3. If `broker_alive` is true, find `broker.process.pid` in the system process list. Check that the command line includes `lean_broker.py serve` followed by the absolute path of this partial folder. If you cannot verify the process, leave it alone. Otherwise, end only that private broker and confirm its exit. A compile can outlive the broker, so let any surviving compile finish.

If initialization did not complete, use stderr to identify the cause. Check for missing paths, empty or invalid files and unknown settings. For a missing record, use the path in the error message to add the file to your preparation folder. This works even when Lean chose the name or parts of the path need encoding.

Once you’ve corrected the problem, set `$instance` to a new path that does not exist and repeat `init`. Do not run `start` on the partial folder.

## Have the user confirm the problem and authorize the run

### Compare the two statements

After `init`, give a fresh subagent only the Lean files that compiled. Identify the root by its full Lean name so the reader knows which theorem to reconstruct. Leave out the conversation, `root.md`, records and your explanation. Ask the reader to reconstruct the problem in words from the Lean declarations, including the objects, domains, assumptions and quantifiers, and to flag misleading names or comments. Compare that account with `root.md`. If the CLI cannot provide an independent reader, tell the user you omitted this check. If the reader could inspect only part of the material, identify what they missed.

Show the user `root.md`, the actual Lean root and all local definitions it uses directly or indirectly. Include the elaborated `statement` from the index, the checks and their limits, and the independent account with every discrepancy, including apparent reader mistakes. Explain the binders, hypotheses, inferred types, coercions and notation in the user's language.

If the proposition needs correction, revise the preparation files, initialize a fresh instance and repeat the comparison.

### Explain what the user is authorizing

Researchers, examiners and sub-reviewers can read and write files and run commands unattended with the account’s permissions. Claude skips permission prompts. Codex runs with full access, no approval prompts and live web search enabled. The clients can access files outside the instance directory. Model providers receive the prompts and any material the clients send back, including tool output. Web searches and attached tools can send data to other services. The launch settings are designed to exclude the operator’s personal instructions, skills and hooks. Remind the user [which settings each research session receives and keeps](#configure-the-run).

There is no overall limit on time, launches or spending. Examinations, sub-reviews, searches and description tests consume account resources outside the runner’s session slots. The `usage` field of `status` gives estimates with gaps, including unpriced Codex tokens. Paper and package work is separate.

Explain how the user can pause new sessions and further turns with `stop`, or let outstanding work finish with `drain` while holding back fresh research. Current turns can continue after either command. A drain can take arbitrarily long and leave the root open.

Before launch, explain any missing tools or permissions and resolve what the run needs. Obtain confirmation of the exact problem and permission for unattended operation.

## Launch and hand over

Once the user has authorized the run, decide whether research can start immediately. If any request must be accepted first, issue `python $runner stop $instance` **before** launching the runner. Verify that `python $runner status $instance` shows `stopped` as true. Otherwise you can launch directly.

Use the following commands in either case.

```powershell
python $runner start $instance
python $runner status $instance
```

Match the returned PID to `runner/process.json`. Read the start record in the new stdout log, check stderr and look at `runner_alive`. The start record precedes the first pass. If the runner has already exited, check `finished`, outstanding work and the logs to distinguish an immediate finish from a failure. Check which jobs started and which are waiting. Follow [Recovery](recovery.md) if startup failed or progress is blocked.

### Release a controlled launch

While dispatch is paused, the runner can collect requests, assign an intake part to a pending peer and publish questions or descriptions. It cannot launch the peer. [Check the request](../reference/operations.md#follow-a-request-to-its-effect) and resolve any refusal before lifting the stop.

For an ordered intake, first verify that the runner accepted the request. The mathematics will go through review only after you lift the stop.

1. Look for the request filename including `.json` in `state.seen_requests`. If it is missing, check that the runner is alive and recheck `status` for collection.
2. Once the filename appears, match it to `intake.intakes[].request`. If there is no matching entry, the runner refused the intake. Check `state.last_error`, correct the cause and verify the new request while dispatch remains paused.
3. Check that the entry lists the intended parts in order, that its `ended_at` is null and that `intake.held` is true.

Choose how to release the stop according to what the user needs.

* If the user requires every part to be **processed** first, run `python $runner resume $instance`. This lifts the stop so peers and reviewers can work. Until processing ends, the intake itself blocks new sessions for attempts, explorers and formalizers, including sessions taking over earlier work. This hold ends even if nothing was published.
* If particular results must be **published** first, use `python $runner drain $instance`. This lifts the stop so peers and reviewers can work, but keeps fresh research on hold even after intake ends. For each part, look up the IDs from `pipelines` in `state.pipelines`. Follow each nonempty `record` to [check what entered the canon](results.md#trace-a-change-and-any-later-correction). Keep the drain in force and tell the user about any missing prerequisite. Use `resume` once the required results are in place and research should begin.

After changing either control, recheck `status` and use `start` if the runner has exited and work should proceed.

### Report the handover

If the run uses MCP servers, check that researchers can reach them. For Codex, look in a launched session’s `cli.stdout.jsonl` for successful `mcp_tool_call` results. Tell the user if calls failed or you have yet to observe a successful call. The server may still be starting during the first turn.

Give the user the absolute paths to the installation, instance, logs and `knowledge/frontier.md`. Include the runner’s PID and say which work is under way and which is waiting. Show the user how to read the root’s status after `State:`, the alternative proofs and their open premises, and why a correct proof awaiting improvement can leave work outstanding. [Results](results.md) describes those distinctions.

Explain how to use [the controls and shutdown procedure](../reference/operations.md). Research sessions already under way and the Lean broker can keep running after the runner exits.

If the runner crashes, the frontier can look unchanged. No service automatically restarts the runner. Check `status`, correct the failure and use `start` on the same instance.

Once you’ve verified the launch, you can end your conversation with the user.
