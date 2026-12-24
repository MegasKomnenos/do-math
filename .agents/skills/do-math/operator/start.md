# Starting a run

Agree with the user on a statement of the problem in words. Check that the Lean definitions and theorem express the same problem. The researchers will try to prove or refute the proposition in Lean, and both versions stay fixed for the life of the instance.

Use `init` to create the instance and compile the library without starting research. Show the user what compiled and explain what access and resources the researchers will have.

**Before launching with `start` or `run`, wait for the user to confirm the proposition and authorize unattended operation.**

If someone else prepared the instance, first [identify it and check its state](../reference/operations.md). If research has never started, verify that initialization finished and find out what the user has already confirmed.

## Prepare a place to work

Use Windows or Linux with Python 3.12 or later, Git and the Lean environment the problem requires. The program supplies its own Git identity for local commits.

Check that the account running the commands can launch both native command-line clients, Codex and Claude. Make sure both are authenticated. Each official review normally requires reports from both Claude Opus and GPT-6.3-Astra, even if you choose a single provider for all six research roles.

Choose a stable location for the instance. It stores absolute paths and has its own Git repository. Allow gigabytes of space for sessions, builds and history. Use an absolute path that doesn’t exist yet. Keep it outside a development repository or use `git check-ignore` in that repository to verify that Git ignores the location.

Prepare the input files separately. The examples use PowerShell. Substitute your own paths throughout.

```powershell
$skill = 'C:/repository/.agents/skills/do-math'
$runner = "$skill/runtime/runner.py"
$instance = 'C:/research/odd-sum'
$prep = 'C:/research-input'
```

## State and test the proposition

Identify the objects and their domains, the assumptions, the order of the quantifiers and any conventions at the boundaries. If different readings of the user’s words would lead to different claims, ask which they intend before translating the statement into Lean.

Write the statement and definitions in `root.md`. Include all known small cases the user supplied. Use English and UTF-8 throughout the instance.

### Decide what belongs in the initial library

Decide with the user which earlier results to include at the start and which to send for review. Work added to the initial library bypasses peer development and doesn’t trigger an official review.

At initialization, the runner counts a complete Lean proof as accepted. Check the sources, records, dependencies and axioms of any theorem you include on the strength of its Lean proof.

A proof supplied only in writing remains unconfirmed. Before it can settle its statement, a reviewer must confirm that the argument is correct and accept the proof.

Keep any work the user wants assessed out of the initial library. Prepare it for [submission or ordered intake](contributions.md#submit-mathematics-for-review).

If a proof is already in the library, you can [request a comprehensive review](../reference/operations.md#follow-a-request-to-its-effect) by naming its declaration with `--element`. The runner can also schedule a review in response to a recorded concern or a conflict between accepted arguments. A review can change the status of either a written proof or a Lean proof.

Inspect `canon/Challenge.lean`, `canon/records/` and any additional sources under `canon/lean/`. Initialization includes even files Git normally ignores in the first local commit. Keep unrelated files and private notes elsewhere.

### Lay out the files

Write the definitions and the open theorem in `canon/Challenge.lean`. The package will use this file from the first commit. Put `-- do-math: root` on a line by itself before the theorem. Close the sections and namespaces above the marker so the theorem can stand on its own after an import.

For research, `init` copies everything above the marker into `Defs.lean`. It creates `Root.lean` with an import of those definitions and the theorem below the marker. Researchers can import the definitions to prove lemmas and then use the lemmas in the root proof without creating a cycle.

The definitions stay fixed. Declare no axioms. Complete every proof above the marker, including private ones. The runner checks each public theorem there against the allowed axioms. Put additional work that researchers may need to edit under `canon/lean/` or send it through [intake](contributions.md#bring-in-a-development-in-order).

The example below asks whether the first $n$ positive odd numbers sum to $n^2$ for every natural number $n$. In `root.md`, specify that the natural numbers include zero and that the empty sum is zero. Give the expected sums, 9 for three terms and 16 for four. Arrange the files under `$prep` as follows.

```text
root.md
settings.json
canon/
  Challenge.lean
  records/OddSum/oddSum.md
  records/OddSum/sum_eq_square.md
  bibliography.bib                     optional
```

Use the first component of the root theorem’s name as the library name. Start it with a letter. Avoid `Challenge`, `Solution`, `Init`, `Lean`, `Std`, `Lake` and the first component of any imported library, including `Mathlib`. Use only ASCII letters, digits and underscores in module path components. Start each component with a letter or underscore. Avoid names that differ only in case.

### Check the definitions and theorem on known cases

First check the definitions against values you know independently of the proposed theorem. Write the checks so that a wrong value stops compilation. Then prove the corresponding cases of the proposed theorem directly. If you used the open theorem, the check would depend on its `sorry`.

Here, `oddSum 4 = 16` checks the definition against the expected sum. The corresponding check of the theorem, `oddSum 4 = 4 * 4`, also tests the proposed formula on the right-hand side.

Write `Challenge.lean` using Lean’s module system and expose the public declarations. If you need imports, use `public import` after `module`. Keep imports narrow because later modules that use these definitions inherit them.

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
end

-- do-math: root
public theorem OddSum.sum_eq_square (n : Nat) : OddSum.oddSum n = n * n := by
  sorry
```

Compare each case with the general statement. Check the endpoints of every range. For example, `Finset.range n` includes zero when `n` is positive and excludes `n` itself.

Check the types Lean inferred and where it inserted coercions. Subtraction on natural numbers stops at zero. At `n = 0`, subtracting one and then converting to an integer gives zero. Converting first and then subtracting gives minus one.

If the value of a definition depends on which instance, operation or default Lean selects, specify the intended choice explicitly. Leave it implicit when the result is independent of that choice or the statement deliberately ranges over all such choices.

Check whether all the hypotheses can hold at once. A mistranslation can make the theorem vacuously true. Give an example satisfying all the hypotheses when you can. If no example is known, explain what you could check and whether existence is itself part of the problem. A failed search for an example doesn’t establish impossibility.

An `example` lets you check a case without adding an element to the canon. A named public theorem becomes an element and needs its own record.

Keep kernel checking enabled. Exclude `debug.skipKernelTC`, commands such as `#eval` and `run_cmd`, and custom programs such as macros, elaborators, syntax extensions and initializers. Ordinary notation is fine. Use [the source search](results.md#inspect-the-lean-sources) to inspect the files. Compilation alone doesn’t enforce these conventions.

### Allow for a possible registry submission

If the user plans to submit the result, check `Challenge.lean` before initialization. The [package command](package.md) checks size and imports later, when the file is already fixed in the first commit.

* Keep the file within 1,000 lines and 100 KiB. Leave room for a separate main statement if a stronger result might lead the package. Put lengthy checks in a module outside the root’s imports.
* Check the first component of each imported module’s name. It must be `Init`, `Lean`, `Std` or `Mathlib`. This restriction applies even to direct imports of packages Mathlib depends on.

### Write the records and preserve the sources

Write a record for every public element, including public Lean type class instances. Private helpers and generated auxiliaries such as structure fields need no record. Use the full declaration name to determine the path. For `OddSum.sum_eq_square`, the file `records/OddSum/sum_eq_square.md` might read as follows.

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

Use the optional `short` field to give the element a brief name on the frontier. In the body, state the claim or definition in words and explain any conventions. For example, if your recursion starts at zero and a paper numbers terms from one, show how the indices correspond. Use each heading once. For the open root, omit `proves`, `refutes` and `## Proof`.

If the problem comes from the literature, add its source and any earlier work the user named to `bibliography.bib`. In the root record’s `## Literature` section, cite the keys in square brackets. Say what each work establishes and how much you read. This may be the only account of the problem’s origins available to the authors of a later paper or package.

Reserve the header field `source` for a work that supplies the result itself. The paper can cite that work in place of a proof. A work that only poses the problem belongs in the literature section. See [Records](../reference/records.md) for further examples.

## Configure the run

Use `settings.json` to choose the Lean environment, capacity, models, review criteria and tools for this run, and to store prices for cost estimates. You can omit the file to use all the defaults. The program rejects unknown settings. Even if it accepts the file, you still need to check that the chosen accounts and tools work.

Before recording any settings, explain who will receive them and where they’ll be stored. This includes environment values for Lean (`lean.env`) and for servers under `mcp_servers`.

* Before compilation, `init` writes the full settings, including defaults, to the instance. On success, it includes `settings.json` in the first local Git commit.
* At launch, the runner saves the current settings in the session’s `input.json` and `pack.md`. The command-line client sends the contents of `pack.md` to the model provider as the session’s first prompt. Editing the settings later leaves both copies and the initial commit intact.

**Keep credentials out of the settings unless the user knowingly authorizes this storage and disclosure.**

### Set up Lean

Specify the settings you want to override in a JSON object. If the library needs only Lean, the defaults use `["lean"]` and `["lean","--version"]` without a project.

For Mathlib, set `cwd` to a Lake project that declares the pinned dependency in `lakefile.toml`. A checkout of Mathlib itself lacks that layout. Check `lean-toolchain` and locate the built library using `lake-manifest.json`. A Git checkout normally sits under `.lake/packages/mathlib/`. The [Lean broker](../reference/lean-broker.md) compiles the instance’s modules and assumes the external library is ready.

If the user plans to package the proof, [check what the package will copy](package.md#check-what-the-package-will-copy) before choosing local dependencies. The package includes sources from every `path` dependency, even modules the proof never imports.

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

Use absolute paths where needed. Give literal environment values in `lean.env`. JSON doesn’t expand shell variables. Check the Lean version in the intended environment.

If several instances use the same machine, [share the compilation service](../reference/lean-broker.md) or assign each instance an explicit resource budget. Keep incompatible installations in separate pools. Leave any older shared broker running for its users.

Start the shared service before setting `lean.shared_broker` to the absolute path of its directory. Allow for extra load during `init`, which uses a private broker even with that setting.

The default allowed axioms are `propext`, `Classical.choice` and `Quot.sound`. Never allow `sorryAx` or quietly weaken the user’s assurance requirements.

### Choose capacity and models

Decide with the user how much work the machine and accounts can support at once. The six roles share the runner’s session slots. A single review can also start several model conversations outside those slots. Reducing the slot count can lower peak load, but total spending remains unbounded.

| Setting | Default and consequence |
|---|---|
| `max_sessions` | 4 slots. Sessions count while `starting`, `running` or `publishing`. Examinations, sub-reviews and search readers use no runner slots. |
| `launch_interval`, `explore_every` | Fresh attempts and explorations share a 180-second launch interval. By default, each fresh attempt requests an exploration. An eligible explorer still needs a free question and capacity. |
| `organizer_every_records` | The runner schedules an organizer when three published changes await organization. Count each change ID once, even if it covers several records or only part of a candidate. Comprehensive reviews and organizer decisions don’t count. |
| `max_end_resumptions` | By default, a session can take 1,000 additional turns. The limit is fixed at launch. If this limit ends the session, [what happens to the work](recovery.md#check-how-the-conversation-ended) depends on the role. |
| `retry_seconds`, `retry_max_seconds` | By default, the delay for a failed job and the block on an unavailable model each start at 60 seconds. Repeated failures double the interval up to 1,800 seconds. |

Each role has an ordered list of models to try. A failed launch can block one model for 60 seconds even though the job may become eligible to try another after just one second. The usual scheduling limits still apply. Invalid output can delay the job itself, even if another model is available.

A usage limit can block every model from one provider until the reset time that provider reports. An existing conversation needs its original model to resume. See [Recovery](recovery.md#check-model-availability) to find out what’s holding up a job.

The shared list, `models`, defaults to `[{"model":"codex/gpt-6.2-astra","effort":"xhigh"}]`.

If you omit `roles`, the runner uses the table below **even if you change `models`**. Supplying `roles` replaces the entire table. Any role missing from your replacement then uses `models`.

| Role in the default `roles` map | Model at `xhigh` effort |
|---|---|
| `attempt`, `explore`, `organizer` | `codex/gpt-6.2-astra` |
| `formalizer` | `codex/gpt-6.2-sol` |
| `peer` | `claude/claude-opus-5-5` |
| `review` | `claude/claude-fable-5-2` |

Peers and organizers request an advisory examination in a fresh conversation. The default `adversarial_models` list specifies GPT-6.2-Sol at `xhigh`. If the list is empty or none of its models produces a report, the examination command can try the requesting session’s own model and effort in a fresh conversation, unless it already tried that combination. Official review still requires both independent reports.

The default `search` settings are `{"model":"claude/claude-sonnet-5-6","effort":"medium","parallel":8}`. You can override individual fields. Choose a Claude model and an effort it supports.

Use a positive integer for `parallel`. It controls two separate limits. By default, searches and tests of index descriptions share eight reader slots per instance, and up to eight searches can load the research into memory at once. An [operator search](results.md#search-by-meaning) with its own output directory can add to this load.

If the configured reader leaves some search material unread, the search can ask `codex/gpt-6.3-astra` at low effort to read the rest. Allow for this use of the Codex account when planning a search. Description tests use only the configured reader.

### Set prices for estimating costs

Claude reports an estimated cost along with its token counts. Codex reports only the token counts. `prices` is empty by default, so Codex usage appears in `status` as tokens with no cost. To get cost estimates for Codex work, store a price for each Codex model under `prices`.

A price consists of four rates, each in US dollars per million tokens. Get the rates from the provider’s current price list or from the user. If the provider charges more for large requests, use its standard rates. [Results](results.md#explain-usage-and-its-gaps) explains how this affects the estimate. The numbers in this example are placeholders.

```json
{"prices": {"codex/<model>": {"input": 8, "cached_input": 0.4, "cache_write": 10, "output": 40}}}
```

| Rate | Tokens it covers |
|---|---|
| `input` | Input that the provider neither read from its cache nor wrote to it |
| `cached_input` | Input read from the cache |
| `cache_write` | Input written to the cache |
| `output` | Output, including reasoning |

All four rates are required, and none can be negative.

A price applies to usage recorded after you store it. The runner records a research session’s usage when it collects the finished session. Examinations and sub-reviews record their usage at every turn, and search readers record theirs when they finish. Work that is still under way when you store the price is therefore priced in full. Usage recorded before then keeps the cost it was recorded with. If it was recorded without a cost, it stays without one.

### Check the criteria for accepting proofs

A reviewer can confirm that a proof is correct and still withhold acceptance to seek an improvement. Researchers can use the deduction, but the proof can’t settle its statement while the hold remains. Both settings under `acceptance` default to true. Change either only at the user’s request.

* With `decline_reducible_proofs` enabled, reviewers withhold acceptance if they can explain where and how to simplify the proof.
* With `decline_uncomprehended_computation` enabled, reviewers withhold acceptance if researchers establish a step in their own argument solely by extensive computation without explaining why it holds.

A theorem established in the literature remains eligible for acceptance even if its proof relies on extensive computation. Reviewers can also accept a faithful Lean formalization of that computation. They check the source, formulation, hypotheses and application. The simplification criterion still applies when enabled.

### Check tool access

By default, `mcp_servers` connects researchers to scholarly-mcp with `--public-only`. Each session can start its own server. Public mode avoids simultaneous institutional logins by limiting access to sources that don’t require them.

Supplying `mcp_servers` replaces the entire map. For a local server, set `command`, `args` and any `env`. For an HTTP server, use `url` and the supported transport settings. An empty object removes attached servers while leaving shell and network access available.

Check the configured server before launch and after changes. For the default installation, run the following command from `services/scholarly-mcp` using the Python interpreter in its virtual environment.

```text
<python> -m unittest tests.test_mcp.MCPContract.test_public_only_serves_the_login_free_sources_and_refuses_the_rest
```

The test starts the server locally, lists the sources and checks that the server refuses access to a subscription source. It contacts no external service, so it can’t establish whether a particular paper is available.

If the default server is missing, consult its README. If the user agrees to proceed without it, explain what access researchers will have. The `init` command checks whether it can find local server executables. It can’t tell you whether a server will respond, and a session can start without it.

## Initialize and inspect the result

If a previous `init` failed or was interrupted, [check what it left behind](#if-initialization-fails-or-is-interrupted) before retrying.

```powershell
python $runner init $instance --root "$prep/root.md" --canon "$prep/canon" --root-declaration OddSum.sum_eq_square --settings "$prep/settings.json" --check-challenge
```

Look for `challenge_checked: true`. Whenever you supply `Challenge.lean`, the runner compiles it independently and compares the elaborated root statement with the one in the research library. Check the definitions and the statement against `root.md` yourself. Neither compilation proves a theorem left open with `sorry`.

The flag requires the challenge file. For research alone, you can omit the flag and supply the library entirely under `canon/lean/`. Packaging requires `canon/Challenge.lean` in the first commit.

Omit `--settings` to use the defaults. Allow several minutes for calibration and compilation. The command copies the sources and records, writes `settings.json`, compiles the library and creates `canon/index.json`. It then generates the views and makes the first Git commit. No research session starts.

After a successful `init`, inspect the copied files and settings. Check `protected_modules` in the response. It lists each fixed module and its public declarations. If it includes work researchers will need to edit, change the layout and initialize at a new path.

Read the initial frontier in `knowledge/frontier.md` and look up the root under `entries` in `canon/index.json`. The root should be open. If another declaration already settles or refutes it, investigate what the initial library establishes before proposing a launch.

Follow [Contributions](contributions.md) to give future sessions standing instructions with `input`. If the user wants earlier mathematics processed first, submit it in dependency order with `intake`. Check the copies and their order. The runner can refuse the intake and start research in the same pass. To prevent that, [launch under a stop](#launch-and-hand-over) once you have permission.

### If initialization fails or is interrupted

If the shell timed out, check the system process list for `runner.py init` with this destination. Wait until you can confirm that `init` has ended before intervening or trying again.

Read stderr and check the destination. Even a folder containing `instance.json` may be incomplete. Verify that the folder has its own `.git` directory and the first commit before treating it as initialized.

If `init` was interrupted during the build, check for a surviving **private broker** even if you configured a shared one. Leave the shared service running.

1. With `$instance` still pointing to the partial folder, run `python "$skill/runtime/lean_broker.py" status $instance`. Check `builds`, `queued` and `running` for outstanding work. If `state_request_answered` is false, these lists come from saved data alone. Check the broker log and surviving processes before treating the lists as current.
2. Check `broker_alive` in that output. If it’s false, check again after a few seconds. A new broker may still be writing `runner/lean/process.json`. When the PID and creation identity in that file match a live process, the status report shows `broker_alive` as true and gives the file’s contents under `broker`.
3. If `broker_alive` is true, find `broker.process.pid` in the system process list. Check that the command line includes `lean_broker.py serve` followed by the absolute path to this partial folder. If you can’t verify the process, leave it alone. Otherwise, end only that private broker and confirm its exit. A compile can outlive the broker, so let any surviving compile finish.

If initialization didn’t finish, use stderr to identify the cause. Check for missing paths, empty or invalid files and unknown settings. If a record is missing, use the path in the error message to add the file to your preparation folder. This works even when Lean chose the name or parts of the path need encoding.

Once you’ve corrected the problem, set `$instance` to a new path that doesn’t exist and repeat `init`. Do not run `start` on the partial folder.

## Have the user confirm the problem and authorize the run

### Compare the two statements

After `init`, ask a fresh subagent to reconstruct the problem in words from the Lean declarations. Give the reader only the source files that compiled and the full Lean name of the root. Leave out the conversation, `root.md`, the records and your explanation. A reader who sees your paraphrase first may repeat a mistake you made in reading a quantifier.

Ask the reader to describe the objects, domains, assumptions and quantifiers and to flag misleading names or comments. Compare their account with `root.md`. If the CLI can’t provide an independent reader, tell the user you omitted this check. If the reader saw only part of the material, identify what they missed.

Show the user `root.md`, the source of the root theorem and all local definitions it uses directly or indirectly. Include the elaborated `statement` from the index. Explain the binders, hypotheses, inferred types, coercions and notation in the user’s language.

Present the independent reading alongside the original statement. Point out every discrepancy, even if you think the reader made a mistake. Show the cases you checked and explain the limits of those checks. Agreement on those cases alone can’t establish that the two statements mean the same thing.

If the proposition needs correction, revise the preparation files, initialize a fresh instance and repeat the comparison. If researchers discover a discrepancy later, explain what the existing results actually establish. They can still introduce a more convenient representation in the same instance if they show how it agrees with the original.

### Explain what the user is authorizing

Researchers, examiners and sub-reviewers can read and write files and run commands unattended with the account’s permissions. Claude skips permission prompts. Codex runs with full access, no approval prompts and live web search enabled. The clients can access files outside the instance directory.

Model providers receive the prompts and any material the clients send back, including tool output. Web searches and attached tools can send data to other services. The launch settings are designed to exclude the operator’s personal instructions, skills and hooks. Remind the user [which settings each research session receives and keeps](#configure-the-run).

There’s no overall limit on time, launches or spending. Examinations, sub-reviews, searches and description tests consume account resources outside the runner’s session slots. The `usage` field in `status` gives estimates with gaps. For example, Codex tokens are counted without a cost unless you’ve [stored a price](#set-prices-for-estimating-costs) for the model. Paper and package work is separate.

Explain how the user can pause new sessions and further turns with `stop` or let outstanding work finish with `drain` while holding back fresh research. Current turns can continue after either command. There’s no fixed limit on how long a drain can take, and the root may still be open when it finishes.

Explain any gaps in tool access or permissions and resolve those that would prevent the run. Launch only after the user has confirmed the exact problem and authorized unattended operation.

## Launch and hand over

Once the user has authorized the run, check whether research can start immediately. If the runner must accept a request first, issue `python $runner stop $instance` **before** launching it. Verify that `python $runner status $instance` shows `stopped` as true.

In either case, start the runner and check its status.

```powershell
python $runner start $instance
python $runner status $instance
```

Match the returned PID to `runner/process.json`. Read the start record in the new stdout log, check stderr and look at `runner_alive`. The start record precedes the first pass.

If the runner has already exited, check `finished`, outstanding work and the logs to distinguish an immediate finish from a failure. Check which jobs started and which are waiting. Follow [Recovery](recovery.md) if startup failed or progress is blocked.

### Release a controlled launch

While dispatch is paused, the runner can collect requests, assign an intake part to a pending peer and publish questions or descriptions. It can’t launch the peer. [Check the request](../reference/operations.md#follow-a-request-to-its-effect) and resolve any refusal before lifting the stop.

For an ordered intake, [verify acceptance and the hold](contributions.md#check-the-hold-and-the-results) while dispatch remains paused. Confirm that the matching intake lists the intended parts in order, that its `ended_at` is null and that `intake.held` is true. Review starts only after you lift the stop.

How you lift the stop depends on what the user needs.

* If the user requires every part to be **processed** first, run `python $runner resume $instance`. This lifts the stop so peers and reviewers can work. Until processing ends, the intake itself blocks new sessions for attempts, explorers and formalizers, including sessions taking over earlier work. This hold ends even if nothing was published.
* If particular results must be **published** first, use `python $runner drain $instance`. This lifts the stop so peers and reviewers can work but keeps fresh research on hold even after intake ends. For each part, look up the IDs from `pipelines` in `state.pipelines`. Follow each nonempty `record` to [check what entered the canon](results.md#trace-a-change-and-any-later-correction). Keep the drain in force and tell the user about any missing prerequisite. Use `resume` once the required results are in place and research should begin.

After changing either control, check `status` again. Use `start` if the runner has exited and work should proceed.

### Report the handover

If the run uses MCP servers, check that researchers can reach them. For Codex, look in a launched session’s `cli.stdout.jsonl` for successful `mcp_tool_call` results. Tell the user if calls failed or you haven’t yet seen a successful call. The server may still be starting during the first turn.

Give the user the absolute paths to the installation, instance, logs and `knowledge/frontier.md`. Include the runner’s PID and say which work is under way and which is waiting.

Show the user how to read the root’s status after `State:`, the alternative proofs and their open premises. Explain why a correct proof awaiting improvement can leave work outstanding. [Results](results.md) describes those distinctions.

Explain how to use [the controls and shutdown procedure](../reference/operations.md). Research sessions already under way and the Lean broker can keep running after the runner exits.

If the runner crashes, the frontier may look unchanged. No service automatically restarts the runner. Check `status`, fix the underlying problem and use `start` on the same instance.

Once you’ve verified the launch, you can end your conversation with the user.
