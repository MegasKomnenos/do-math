# Running do-math

In a do-math run, AI researchers work together to prove or refute a mathematical proposition you choose. They share written arguments and use the Lean proof assistant to check formal proofs. Before research begins, you check that the proposition in Lean expresses your question and decide whether to authorize the run.

Each run, or **instance**, has its own directory. A program called the **runner** starts conversations with researchers, collects their work and publishes results there. Each conversation is a **session**.

The researchers share a Lean library and written records of the mathematics. Together, these form the **canon**. As the canon grows, the original proposition, called the **root**, stays fixed in both words and Lean.

**Starting a run?** Read [what you’ll be authorizing](#before-you-authorize-a-run) before sharing files or settings. You can [use the skill](#start-through-the-skill) or [work through a complete example by hand](#start-by-hand). Either way, you can prepare the instance and inspect the compiled statement before launching any research.

**Returning to a run?** [Identify the installation](#return-to-an-existing-run) before issuing commands. Then you can [check progress](#check-the-runner), [pause or end the run](#pause-or-end-a-run), [send instructions or mathematics](#give-the-researchers-new-information) or [inspect a result](#read-the-research).

You can also [check a proof published in this repository](../../README.md#how-to-check-a-result) without running do-math.

## Return to an existing run

Use the installation that created the instance. Do this even for a `status` check, which can contact the **Lean broker**, the service that manages builds.

Look for the installation path you saved at launch. If you’ve already run sessions, you can also find it under `commands` in a recent `sessions/<id>/input.json`. Check your setup records and installation history to see whether the code at that path has changed.

This guide covers instances with `schema` 4 in both `instance.json` and `runner/state.json`. The settings file uses schema 1. The schema number alone can’t identify the exact version.

For an older run, keep the files and settings intact and follow the original instructions. The [archive guide](archive/README.md) explains how to restore the version preserved on 14 December 2026. If you can’t establish a match, inspect the files offline only.

Once you’ve matched the instance to this installation, [set the command paths](#set-the-command-paths) for the run.

* For an immediate pause, issue `python $runner stop $instance` before waiting for a status report. Then [verify the pause](#pause-or-end-a-run). A launch already under way can still finish.
* If the runner has started before, [check for active sessions and outstanding work](#check-the-runner).
* If someone prepared the instance but never started the runner, [check that initialization finished](../../.claude/skills/do-math/operator/start.md#if-initialization-fails-or-is-interrupted). Before the first launch, [confirm the root](#confirm-the-root) and check [what you’ll be authorizing](#before-you-authorize-a-run).

## Before you authorize a run

A runner you start in the background can keep working after you close the terminal or end your conversation with the assistant. Consider what the researchers can access, where your data will go and how long you’re willing to let the run continue.

**Sessions run unattended.** Claude Code skips permission prompts. Codex runs with full access and no approval prompts. Sessions can read files and run commands anywhere your account allows, including outside the instance directory. Model providers receive the prompts and material sent back to the model, including tool output. Web searches and configured tools can send data to other services.

**Inspect your files and settings before setup.** The command that creates the instance copies the initial library and writes the full settings before running Lean on your sources. The settings include defaults and any environment values you supply for Lean or tool servers. On success, the command commits these files to the instance’s own Git repository.

At each launch, the runner saves the current settings in the session’s `input.json` and `pack.md`. The command-line client sends `pack.md` to the model provider as the first prompt. Editing the settings later leaves these copies intact. Keep credentials out of the settings unless you knowingly authorize this storage and disclosure.

**There is no overall limit on time, launches or spending.** By default, the six research roles share four concurrent slots. Other conversations can draw on your accounts outside those slots to examine proposals, review proofs, search the library and test index descriptions. [Usage reports](#interpret-usage) can be incomplete. Producing [a paper or package](#produce-a-paper-or-package) involves further model calls and can download example papers.

You can [pause new work or wind down the run](#pause-or-end-a-run). In either case, researchers can finish their current turns. Winding down has no time limit and can leave the problem open.

### Requirements

Start from a checkout of this repository. The examples use PowerShell on Windows, where the recorded runs took place. The runtime also supports Linux, though there’s less evidence from real runs there. It doesn’t support macOS.

Run the commands one at a time. Check `$LASTEXITCODE` and read any errors after each Python command. Before retrying a failed command, find out how far it got.

- Make sure Python 3.12 or later, Git and Lean 4 are available. If you need Mathlib, [prepare a Lake project](#choose-settings) before creating the instance.
- Install and authenticate both the Codex CLI and Claude Code. Official review normally requires independent reports from Claude Opus and GPT-6.3-Astra even if you change the models assigned to the research roles. Check access to the [configured models](#models-and-effort) before you start.
- Choose a stable directory with room for source files, transcripts, builds and archives. The runner stores absolute paths. On Windows, use the same account and privilege level throughout so that the runner can check which processes are still alive.
- Decide whether to use [scholarly-mcp](../../services/scholarly-mcp/README.md). By default, do-math starts this literature server with `--public-only`, which restricts it to sources that require no institutional login. To run without attached servers, put `"mcp_servers": {}` in the settings. The command-line clients still have their built-in tools.

#### If you keep the default literature server

Each session can start its own server. When several researchers query the same service at once, their queries may count toward a single rate limit. To install the server, run these commands from the repository root. If a step fails, fix the cause and repeat that step before continuing.

```powershell
python -m venv services/scholarly-mcp/.venv
& ./services/scholarly-mcp/.venv/Scripts/python.exe -m pip install -r services/scholarly-mcp/requirements.txt
& ./services/scholarly-mcp/.venv/Scripts/python.exe -m playwright install firefox
```

Instance setup checks only that the local server command exists. To verify that the server starts and answers in public mode, run the following test from `services/scholarly-mcp/`. It runs locally, so it can’t tell you whether a particular online source is accessible. Return to the repository root afterward.

```powershell
& ./.venv/Scripts/python.exe -m unittest tests.test_mcp.MCPContract.test_public_only_serves_the_login_free_sources_and_refuses_the_rest
```

## Start through the skill

Open Claude Code or Codex in the repository and ask the assistant to use do-math to research your proposition. The assistant acts as the **operator**. You can work together in your language. The operator writes in English inside the instance.

Give the operator the problem and any definitions, hypotheses, boundary cases, examples or sources that help explain it. Specify any conditions on the research.

Decide together which results to include in the initial library. A complete Lean proof there can count as accepted without review. Set aside any work you want researchers to assess.

If you want that work reviewed before new investigations begin, tell the operator what has to happen first. Is it enough for the reviewers to finish, or must particular results enter the canon? The operator can submit the work in order with `intake` and [pause new sessions at launch](../../.claude/skills/do-math/operator/start.md#launch-and-hand-over). That gives them time to check whether the runner accepted the request.

The operator prepares the proposition with you, creates the instance and compiles the initial library. If the command-line client supports an independent reader, the operator gives that reader only the Lean files that compiled and the full name of the root theorem.

The reader describes the problem in words without seeing your original question. Compare the two accounts. Resolve any discrepancies, including apparent mistakes by the reader. The operator should tell you if the reader missed any material or if an independent reading was unavailable.

[Check the proposition](#confirm-the-root) and decide whether to authorize unattended use. The operator should launch the detached runner only after you’ve confirmed the proposition and granted permission.

Keep the absolute paths to the instance, skill and new logs, along with the runner’s process ID. Ask the operator what’s running, what’s waiting and where to read the **frontier**, which shows what the proposed proofs still need. You can end the conversation while the runner continues. The [operator’s starting procedure](../../.claude/skills/do-math/operator/start.md) describes the full exchange.

## Start by hand

Start with a statement of the problem in words. Write the corresponding definitions and theorem in Lean, then explain each public declaration in a written record.

Choose the settings for the tools and accounts the researchers will use. The `init` command copies the files into a new instance and compiles the library. Before launching research, you can compare the theorem Lean compiled with the question you meant to ask.

The example asks whether the sum of the first $n$ positive odd numbers equals $n^2$. Prepare the files outside the new instance, using the layout below. Write in English and save the files as UTF-8.

```text
C:/research-input/
  root.md
  settings.json
  canon/
    Challenge.lean
    records/OddSum/oddSum.md
    records/OddSum/sum_eq_square.md
```

### State the problem and check the definitions

In `root.md`, state the claim and specify the objects, domains, assumptions and quantifiers. Include any known values you can use to check the definitions.

```text
For every natural number n, including zero, the sum of the first n positive
odd numbers is n squared. The empty sum is zero. For n = 3 and n = 4
the sums are 9 and 16.
```

In `canon/Challenge.lean`, define the sum and check it in two ways. First compare the function with known values, as in `oddSum 4 = 16`. Then check the proposed formula in the same cases, as in `oddSum 4 = 4 * 4`.

Prove each `example` directly. Using the unfinished theorem would make the check depend on the very claim you’re testing. A wrong value can stop compilation and alert you to an indexing mistake. Passing these checks establishes only the cases you tried.

```lean
module

@[expose] public section

namespace OddSum

/-- The sum of the first `n` odd numbers. -/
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
/-- The sum of the first `n` odd numbers is the square of `n`. -/
public theorem OddSum.sum_eq_square (n : Nat) : OddSum.oddSum n = n * n := by
  sorry
```

Leave the root proof open with `by sorry`. Lean can compile the statement before anyone proves it. For a theorem with hypotheses, check that they describe the cases you intend. If you know an example that satisfies all of them, check it in Lean. A mistake in the hypotheses could rule out every case you meant to include.

Use a qualified theorem name. The first component, here `OddSum`, names the library. Start it with a letter and use only ASCII letters, digits and underscores. Avoid `Challenge`, `Solution`, `Init`, `Lean`, `Std`, `Lake` and the top-level names of imported libraries.

If you need imports, put `public import` lines just after `module`. Specify any choice of operation or instance that affects the intended meaning. For example, if a set admits two orders and the theorem concerns a particular one, make that order explicit.

Close the sections and namespaces before `-- do-math: root`. Put only the public root theorem below it. The runner turns the part above that line into `OddSum/Defs.lean` and the part below into `OddSum/Root.lean` with an import of the definitions. Researchers can use those definitions to prove lemmas and then import the lemmas to prove the root.

The definitions stay fixed. Complete all proofs above the marker, including private ones. The runner checks public theorems there against the allowed axioms. Put other work the researchers will need to edit in separate modules under `canon/lean/`.

If you may submit the result to a registry, check the [limits on the challenge file](../../.claude/skills/do-math/operator/start.md#allow-for-a-possible-registry-submission).

Keep kernel checking enabled. Don’t declare axioms, use `sorry` in a definition or include your own code that runs during compilation. This rules out `#eval`, `run_cmd` and custom elaborators in these files. The creation command enforces only some of the source conventions. Inspect the files yourself.

### Write both records

This example has two public declarations, a definition and a theorem. Each declaration and its written record form an **element** of the canon. Private helpers, generated auxiliary declarations and anonymous examples need no records.

Use the declaration name to determine the file path. For `A.B.c`, the usual path is `canon/records/A/B/c.md`. If part of a name needs encoding, use the path `init` reports when you [correct the preparation files](#create-the-instance).

In `canon/records/OddSum/oddSum.md`, explain the definition.

```markdown
---
weight: unit
short: sum of the first n odd numbers
---
## Description

The sum of the first n positive odd numbers, defined by recursion on n.

## Statement

For a positive integer $n$, $\operatorname{oddSum}(n) = 1 + 3 + \dots + (2n - 1)$, and $\operatorname{oddSum}(0) = 0$.

## Explanation

The parameter $n$ counts the terms in the sum. Starting from the empty sum, the function adds the next odd number $2n + 1$ to extend a sum of $n$ terms to one of $n + 1$ terms.
```

In `canon/records/OddSum/sum_eq_square.md`, restate the proposition and explain how to read the theorem. Omit `## Proof` entirely. Even a note under that heading saying the proof is still open would count as a written proof.

```markdown
---
weight: unit
short: square formula for oddSum
---
## Description

The sum of the first n positive odd numbers equals the square of n.

## Statement

For every natural number n, including zero, the sum of the first n positive odd numbers is n squared.

## Explanation

The parameter $n$ counts terms, so at $n = 0$ the sum is empty. The Lean expression `n * n` squares $n$ using multiplication of natural numbers.
```

Each record needs a `weight` in its header and a nonempty `## Description`. Use `unit` for the root and for results or objects you’d name in an outline. Use `step` for a move within a proof. The [dependency map](#draw-a-dependency-map) uses this distinction to decide what to draw separately.

The optional `short` label helps readers distinguish declarations on the frontier and the map. See [Records](../../.claude/skills/do-math/reference/records.md) for the full format.

For a problem from the literature, add `canon/bibliography.bib`. In the root record’s `## Literature` section, use bibliography keys in square brackets to cite the work that poses the problem and any relevant earlier results. Say what each source establishes and how much you read.

Reserve the header field `source` for a definition or result taken from a work. The paper can cite that work in place of a proof. If the work only poses the problem, cite it in `## Literature`.

#### Check what you will include

Inspect everything under `canon/lean/` and `canon/records/`, including files Git normally ignores. The command copies both directories and includes the copies in local history. Keep private notes and unrelated files outside these directories.

A complete Lean proof supplied at initialization can count as accepted without review. If you want researchers to assess earlier work before beginning new investigations, keep it separate for [ordered intake](#launch-after-confirmation).

### Choose settings

Save your choices as a single JSON object in `C:/research-input/settings.json`. The command supplies defaults for omitted settings and rejects unknown keys. Before entering environment values, check [where the settings will be stored and sent](#before-you-authorize-a-run).

Choose one of the following examples as a starting point. If `lean` is on your PATH and you want to run without the literature server, the odd-sum example needs only this setting.

```json
{"mcp_servers": {}}
```

To keep the default server and specify a Lean installation, use the following settings with your own paths.

```json
{
  "lean": {
    "command": ["C:/tools/lean.exe"],
    "version_command": ["C:/tools/lean.exe", "--version"]
  }
}
```

If your problem needs Mathlib, start with a Lake project that declares the dependency in `lakefile.toml`. A checkout of Mathlib itself lacks this layout. Check that the project has `lean-toolchain`, `lake-manifest.json` and a built copy of Mathlib. For a Git dependency, look under `packagesDir` in the manifest, usually `.lake/packages/`, for the `mathlib/` folder. For a `path` dependency, follow its `dir` from the project folder.

The settings below run Lean through Lake in that project and keep the default literature server.

```json
{
  "lean": {
    "command": ["C:/tools/lake.exe", "env", "lean"],
    "version_command": ["C:/tools/lake.exe", "env", "lean", "--version"],
    "cwd": "C:/lean/my-project"
  }
}
```

### Decide how much work to allow

Choose how many sessions may run at once and which models to use for each role. A limit on concurrent sessions still allows an unlimited number of launches over the course of a run.

Six roles share the session slots. Three of them are **producers**.

* In an **attempt**, a researcher studies earlier work and decides where they could contribute most to proving or refuting the root.
* An **explorer** studies a question in depth to understand the mathematics behind it. A useful insight can come long before anyone sees how to answer the question.
* A **formalizer** writes a Lean proof of a result the researchers have already established.

A **peer** works through the producer’s mathematics independently, develops the ideas further and proposes a change to the canon. A **reviewer** assesses that proposal, called a **candidate**, with the help of two independent reports.

An **organizer** helps researchers work together and makes earlier results easier to find, understand and reuse. Peers and organizers commission advisory examinations while they can still revise their proposals. See [how the roles work together](../../README.md#how-the-research-is-organized).

#### Session limits and proof requirements

| Setting | Effect |
|---|---|
| `max_sessions` | Four slots by default. Sessions count while `starting`, `running` or `publishing`. Lowering the limit leaves current sessions in place and can delay new launches. |
| `launch_interval`, `explore_every` | By default, at least 180 seconds separate fresh launches of attempts and explorations, in any combination. With `explore_every` set to 1, each fresh attempt requests an exploration. Further requests while one is pending count as a single request. An explorer still needs a slot and [a free question](#understand-a-wait). |
| `organizer_every_records` | By default, the runner schedules an organizer when three published changes await organization. Each publication from a candidate counts once, even if it includes many records or only part of the proposal. Comprehensive reviews and organizer decisions don’t count. |
| `max_end_resumptions` | By default, a session can resume the same conversation up to 1,000 times after the first turn. If that limit ends the session, [what happens next depends on the role](../../.claude/skills/do-math/operator/recovery.md#check-how-the-conversation-ended). |
| `lean.allowed_axioms` | Defaults to `propext`, `Classical.choice` and `Quot.sound`. Adding axioms changes what qualifies as formal. The runtime rejects `sorryAx`. |
| `acceptance` | By default, reviewers withhold acceptance of a correct proof if they can explain where and how to simplify it. They also withhold acceptance if a step in the researchers’ own argument relies solely on extensive computation that leaves the result unexplained. See [how these criteria apply to theorems from the literature](../../README.md#reading-the-verdicts). |
| `search.parallel` | By default, searches and tests of index descriptions share eight reader slots outside the research slots. The same setting separately limits how many searches can load the research into memory at once. A separate `--out` folder has its own limits. |

#### Models and effort

All six roles use `xhigh` effort by default.

| Role | Model |
|---|---|
| Attempt, explorer and organizer | `codex/gpt-6.2-astra` |
| Formalizer | `codex/gpt-6.2-sol` |
| Peer | `claude/claude-opus-5-5` |
| Reviewer | `claude/claude-fable-5-2` |

**Changing `models` alone leaves all six role defaults in place.** If you supply `roles`, you replace the entire role table. Any role you omit from your replacement uses the ordered `models` list.

By default, that list contains only Codex `gpt-6.2-astra` at `xhigh` effort. The first entry in `models` also determines which model writes papers and packages by default.

Searches and tests of index descriptions use `claude/claude-sonnet-5-6` at `medium` effort by default. If that reader leaves material unread, a search can also use a Codex reader. Allow for usage on both accounts.

For advisory examinations, `adversarial_models` defaults to GPT-6.2-Sol at `xhigh` effort. If the list is empty or none of the listed models produces a report, the command can try the peer’s or organizer’s own model in a fresh conversation. It skips that fallback if it already tried the same model at the same effort.

Official review still requires both independent reports. Check the [operator’s settings guide](../../.claude/skills/do-math/operator/start.md#choose-capacity-and-models) before changing the models or their reasoning effort.

#### Compilation resources

The **Lean broker** schedules builds within memory and thread budgets. On a machine running several instances, [share a broker or divide the budgets](../../.claude/skills/do-math/reference/lean-broker.md). If an older installation uses a shared broker, choose a separate broker directory for new runs.

Allow for the extra load during initialization, which uses a temporary broker of its own. On Windows, the system’s commit limit can delay compilation even when physical memory is available.

### Set the command paths

Set these variables in every PowerShell session you use for the run. For the manual example, run the commands below from the repository root.

**If you’re returning to an instance**, substitute its absolute path and the path to the [matching installation](../../.claude/skills/do-math/operator/recovery.md#recover-an-earlier-installation) before running these commands. A run started through Codex may use `.agents/skills/do-math`. Check `root.md` and `instance.json` to make sure you have the right instance.

```powershell
$skill = (Resolve-Path .claude/skills/do-math).Path
$runner = "$skill/runtime/runner.py"
$canon = "$skill/runtime/canon_tool.py"
$instance = 'C:/research/odd-sum'
```

For an existing run, you can now [pause dispatch](#pause-or-end-a-run) or [check the runner](#check-the-runner). If research has never started, [verify initialization](../../.claude/skills/do-math/operator/start.md#if-initialization-fails-or-is-interrupted) before [confirming the root](#confirm-the-root).

### Create the instance

For a new run, choose a destination that doesn’t exist yet. Use a path outside other repositories or check that the enclosing repository ignores it. If you omit `--settings`, the program uses all the defaults, including the literature server.

```powershell
python $runner init $instance --root C:/research-input/root.md --canon C:/research-input/canon --root-declaration OddSum.sum_eq_square --settings C:/research-input/settings.json --check-challenge
```

The flag `--check-challenge` requires `Challenge.lean`. The result `challenge_checked: true` means the runner compiled the file on its own and compared the root statement with the one in the research library. The [package command](../../.claude/skills/do-math/operator/package.md) checks size and imports later, using the challenge from the first commit.

Allow time for compilation. With Mathlib, this can take several minutes. By the time `init` exits with code 0, it has copied the files, written the full settings, extracted a structural index from the compiled library and made the first Git commit. Research hasn’t started yet.

Check the fixed modules and their public declarations under `protected_modules` in the response. Inspect the copied files and settings. Open `knowledge/frontier.md` to see the **frontier**, which shows what the proposed proofs of the root still need. The root should be open. If another declaration already proves or refutes it, check what the initial library establishes before launching research.

**If initialization failed or was interrupted, don’t launch the runner.** Even a partial directory can contain `instance.json`. After a timeout or interruption, follow [the operator’s initialization procedure](../../.claude/skills/do-math/operator/start.md#initialize-and-inspect-the-result) to find out whether `init` finished and whether a private broker or compilation process is still running. Leave the shared broker running.

If initialization didn’t finish, read the error and correct the cause. Set `$instance` to a new path that doesn’t exist and repeat the `init` command there.

### Confirm the root

Before launching research, compare the problem in words with the theorem Lean compiled. A reader who hasn’t seen the problem in words may spot a missing assumption that you took for granted.

Give the reader only the Lean files you compiled and the full name of the root theorem. Ask them to describe the problem in words, including the objects, domains, assumptions and quantifiers, and to flag misleading names or comments. If the reading is incomplete or unavailable, note what went unchecked.

Check the statement yourself and compare what you find with any independent reading.

1. Read `root.md` alongside the theorem in `canon/lean/`. Follow every definition the theorem uses.
2. In `canon/index.json`, look under `entries` for the theorem’s full name, here `OddSum.sum_eq_square`. Its `statement` shows how Lean interpreted the source. Check the types, bounds, implicit conversions and order of quantifiers.
3. Compare each value and case you checked with the original material. Look for missing cases or hypotheses that rule out everything you meant to study.

Resolve discrepancies before launch, including apparent mistakes by the reader. If you need to correct the proposition or change what it means, revise the preparation files and create a fresh instance. This applies even if you discover the mistake after launch. The later root check compares versions of the statement. It can’t tell whether you meant something else.

### Launch after confirmation

Confirm the exact proposition and decide whether to authorize [unattended access and account use](#before-you-authorize-a-run). Neither `start` nor `run` asks for confirmation.

Before starting the runner, decide what the first researchers must receive.

* For a condition that must apply from the first session, [supply a standing input](#standing-conditions-and-live-messages) and check the saved text.
* To have researchers review existing work before starting new investigations, [submit an ordered intake](../../.claude/skills/do-math/operator/contributions.md#bring-in-a-development-in-order). An **intake** sends the parts of a submission to peers in the order you choose. Save the request path the command returns.

**If the runner must accept a request before research begins, pause launches now.** The `intake` command checks and copies your files. The runner checks the copies again when it collects the request. Without a pause, it could refuse the files and start research in the same pass. Before using `start` or `run`, issue the commands below and check that the second shows `stopped: true`.

```powershell
python $runner stop $instance
python $runner status $instance
```

With the stop in place, the runner can collect requests without launching sessions. After startup, [check whether it accepted the requests](#if-you-started-under-a-stop) before lifting the stop.

To launch the runner in the background and check its status, use the following commands.

```powershell
python $runner start $instance
python $runner status $instance
```

Keep the value of `$skill` for future visits. Save the instance path, process ID (PID) and log paths returned by `start`. Match the PID to `runner/process.json` and look for the start record in the stdout log. Check the stderr log for errors. In `status`, check `runner_alive` and see which sessions are running and which are waiting.

The detached runner can keep working after you close the terminal. If your shell times out, check the records above before repeating `start`. Only one runner can operate an instance at a time.

To watch the runner in the foreground, use `run` in place of `start`. Leave that shell open and use [another shell](#set-the-command-paths) for status and controls.

If the research needs a configured server, [check for successful calls](../../.claude/skills/do-math/operator/start.md#launch-and-hand-over) once a session has started. The runner can start successfully even if sessions can’t use the server.

#### If you started under a stop

The start record can appear before the runner has [collected your requests](#requests-the-runner-processes). While launches are paused, the runner can publish questions or descriptions and assign work to a researcher. The researcher’s session has to wait until you lift the stop.

Check each prerequisite before lifting the stop. For an intake, [verify acceptance and the hold](../../.claude/skills/do-math/operator/contributions.md#check-the-hold-and-the-results). A filename in `state.seen_requests` can also mean refusal. Find the matching intake, check the parts in order and confirm that `ended_at` is null and `intake.held` is true. Keep the stop in place while resolving any refusal.

Once the runner has accepted the intake and you’ve verified any other prerequisites, [lift the stop](#pause-or-end-a-run) to let peers and reviewers start. The intake itself blocks new attempts, explorations and formalizations until processing ends.

* **If it’s enough to process every part**, use `python $runner resume $instance`. Fresh research can begin as soon as the intake ends, even if the reviewers excluded every part.
* **If specific results must enter the canon first**, use `python $runner drain $instance`. This keeps fresh research on hold after the intake ends so you can check what the runner published.

Recheck `status` after changing either control. If the runner has exited and work should continue, use `start` on the same instance.

#### Did the required results enter the canon?

The runner tracks a contribution through peer work, review and possible publication in a **pipeline**. Repairs and reconciliation of conflicts can create further pipelines. A part is `done` once all its pipelines finish, even if they published nothing.

In `status`, find the part’s `pipelines` object. Each key is a pipeline ID and the value gives its current stage. Look up each ID in `state.pipelines`. The `record` field gives the published change ID or is null if the pipeline published nothing.

For each change, [check what entered the canon](../../.claude/skills/do-math/operator/results.md#trace-a-change-and-any-later-correction) in `knowledge/changes/<change-ID>/applied.json`.

If you chose to drain, keep the drain in force until all the required results are in place. Then use `resume` to allow fresh research. Recheck `status` and use `start` if the runner has exited.

## Check the runner

Use `status` to see what the runner is doing and check the effect of each action. If you’ve just opened PowerShell, [set the path variables](#set-the-command-paths) for your run first.

```powershell
python $runner status $instance
```

A successful query can describe a runner that has already exited. Check the process, outstanding work and mathematical result separately. The runner can finish winding down with the problem still open or keep working after a formal solution.

If you’re taking over a run, [see how the six roles work together](../../README.md#how-the-research-is-organized). The runner assigns work in **jobs**. One job can span several conversations if new sessions take over the same task.

The fields can reflect different moments. If they disagree during a transition, check again. For long output, save the JSON privately outside the instance and open it in a JSON viewer. It can contain local paths and user material.

| Question | What to inspect |
|---|---|
| Is the process alive? | Check `runner_alive`. The last saved frontier and the PID file can both survive a crash. |
| Is there work left to process? | `finished` records the runner’s last decision. Check for later requests, active sessions in `state.sessions`, pending jobs in `state.jobs`, publications in `state.publication` and `state.publish_queue`, and any ordered submission under `intake`. |
| Is dispatch on hold? | Check `stopped` and `draining` for the [controls you set](#pause-or-end-a-run). |
| Why is a task waiting? | Look under `blocks` for provider and model limits and under `lean` for the broker and compilation queues. Compare `state.last_error` and its timestamp with the current logs before acting on an old failure. |
| Has the problem been solved? | Read `root_state` and [check the evidence](#check-a-formal-result). `finished` can be true after a drain with no solution. |
| What has it cost? | Read `usage.gaps` alongside `usage.cost_usd` and the provider-specific token counts. |

Check for [notices from researchers](../../.claude/skills/do-math/reference/operations.md#check-what-researchers-reported-to-you) too. Researchers may have spotted a difference between the problem you posed and the statement in Lean. A warning in a review that excluded a candidate may never appear in the published change log.

### Understand a wait

Check the [controls](#pause-or-end-a-run) and how many session slots are in use. The `board` in `status` shows investigations under way, including those waiting for a new session or for publication. Look in `state.sessions` to see which sessions are running.

A slot can look free while a job waits to retry. Check `not_before` and `last_error` for pending jobs in `state.jobs`. If the delay is the only thing holding a job back, the runner can reserve a slot for it ahead of lower-priority work.

If a slot is free, check which controls and pending jobs could be delaying the launch.

* A stop blocks new sessions and the next turn of each existing conversation.
* A drain alone blocks fresh attempts, explorations and formalizations. New sessions can take over existing tasks.
* An open intake blocks new sessions for all three producer roles, even to take over an existing task. Current conversations can continue.
* A fresh attempt, exploration or formalization starts only if more slots remain than peers and reviewers are waiting. Count the jobs in `state.jobs` with role `peer` or `review` and status `pending`, whatever they’re waiting for. Continuing tasks and other roles aren’t subject to this rule.

#### Is a peer waiting for earlier submissions?

A producer can submit a finished part while continuing the investigation. Each submission the runner accepts gets its own **pipeline** of peer work, review and possible publication. Before the peer for the whole investigation can start, the runner waits for those pipelines and any repairs or reconciliation to finish. The peer can then check what actually entered the canon.

To see whether a peer is waiting for submissions, find the entry in `deferred_peers` whose `job` is the peer’s job ID and follow the pipeline IDs in its `awaits` list to `state.pipelines`. The waiting peer uses no session slot, but it keeps one free slot from fresh attempts, explorations and formalizations.

#### Is a question available?

An open question is **free** if nobody occupies it and no live session holds or is waiting for a **lease** on it. A lease gives an explorer a turn to take the question.

In `status`, compare the number of free questions in `questions.free` with the number of explorers still choosing one in `questions.choosing`. The runner creates a fresh exploration job only if free questions outnumber those explorers. Both this check and `status` use the full board.

A question can be missing from both `questions.occupied` and `questions.free` while someone holds a lease but hasn’t taken it yet. Once taken, it normally stays occupied until the runner publishes the contribution or the reviewer excludes the candidate. See [what releases a question](../../README.md#following-a-question) when the runner publishes only part of a proposal.

When the runner queues a failed exploration to start from scratch, it releases the question. A task waiting for a successor keeps its question.

If the runner stops between saving an assignment and registering the session, the board can still show a provisional hold. When deciding whether to launch a pending exploration from scratch, the runner leaves all such pending jobs out of both counts. A question only those jobs hold can therefore be free for the launch. See [the recovery guide](../../.claude/skills/do-math/operator/recovery.md#why-no-new-session-has-started) for other reasons an exploration might have to wait.

#### Are attempts or models on hold?

An attempt that ends before beginning research can report that every worthwhile route would duplicate ongoing work. Check `attempt_dispatch` to see whether the runner has paused fresh attempts. A new or reopened entry, the end of a task covered by the report or a change in that task’s objective can prompt a fresh assessment. The runner can also reassess when refuted premises now block every proposed proof of a statement already on the list.

For a model or account limit, check `blocks`. A provider limit can affect all its models. A refusal specific to one model can leave alternatives available for a new session. An existing conversation still needs its original model to resume.

Use [`reconsider-attempts`](#requests-the-runner-processes) to request a fresh assessment of the available work. Use [`unblock`](#requests-the-runner-processes) once an account can run sessions again. An optional [account rotation service](../../services/claude-rotate/README.md) can request an unblock after changing the Claude login.

### Interpret usage

The total in `usage.cost_usd` is an estimate and may differ from your bill. Claude reports a cost with its usage. Codex reports only tokens, so Codex usage is recorded with a cost only if a [price was stored for the model](../../.claude/skills/do-math/operator/start.md#set-prices-for-estimating-costs) at the time. Usage recorded without a cost is left out of the total, so a total of zero can mean that nothing was recorded with a cost. Look under [`usage.gaps`](../../.claude/skills/do-math/operator/results.md#account-for-missing-information) for sessions awaiting collection, missing or partial reports, unreadable entries and usage without a cost. Even if every count is zero, some calls may have left no record.

Compare token counts separately for each provider. Codex includes cached input in its input count. Claude counts cache reads separately.

The total covers reported sessions, separately launched examinations and sub-reviews, searches and tests of the library’s index descriptions. The breakdowns by provider, model, role, purpose and kind of work all describe that same usage. Don’t add the search subtotal or count native subagents again if their parent already reported them. A shared search counts in full under the session that started it, even when other sessions used the results. A repair subtotal therefore won’t tell you what the repair alone cost.

Paper and package sessions fall outside these totals. So do searches and description tests that use a separate `--out` folder.

### Settings and recovery

#### Change settings

For routine changes, such as adjusting the number of concurrent sessions, edit the instance’s `settings.json`. Running sessions keep the instructions they received at launch. A live runner adopts valid changes. If it rejects an edit, it keeps its last valid settings. Check `state.settings_error` and `lean.config_error` in `status`.

Even a researcher already at work can use a new search model, reader limit or CLI path on the next search or test of index descriptions. Both commands reread the file and can use those changes even if the runner rejected an unrelated setting.

The `status` command and the canon views read the file as it stands. An invalid edit can make these commands fail or leave them using a different list of allowed axioms from the runner. If `status` fails, look for `settings_error` in `runner/state.json`. Correct the settings and repeat `status` to check both the runner and the broker before relying on results.

Changing the allowed axioms can change which proofs qualify as formal. Changing the acceptance criteria leaves earlier verdicts in place.

#### Restart after an interruption

After a crash or reboot, check `runner_alive` in `status` and read the latest logs. If the runner exited, find out whether it finished normally or failed. Fix any persistent problem before restarting. No service restarts the runner automatically.

Each session has a **host**, a process that can keep the conversation going after the runner exits. Check which sessions survived and which publications were still in progress. A restart can launch pending work immediately, so confirm that you still have permission to run it unattended. If new sessions and turns should wait, issue `stop` and verify `stopped` first.

Use `start` on the same instance and [verify the new PID, logs and status](../../.claude/skills/do-math/operator/recovery.md#restart-the-runner). Check what happened to each surviving session and unfinished publication.

If the investigation itself was interrupted, a new session in the same role normally continues from any retained work. A finished investigation can go directly to a peer. The runner can also retry a launch that left no work or recover a prepared candidate.

Follow [Recovery](../../.claude/skills/do-math/operator/recovery.md) before intervening in an interrupted review, a failed publication or an installation change.

To regenerate the research views, run `python $runner render $instance` only while the runner is down.

#### Prepare for maintenance

If you’re running low on disk space, preview cleanup with `python $runner cleanup $instance --dry-run`. Read `conditions` and `removable`. The `cleanup` command itself deletes files and can restart the broker. Preserve the locks and runner state.

Before cleaning up, running `restart-broker` or changing Lean or its libraries, [follow the maintenance procedure](../../.claude/skills/do-math/operator/recovery.md#prepare-for-cleanup-or-a-change-of-lean) for every affected instance. Keep dispatch stopped throughout. Wait for current turns, publications and builds to finish. Check recent requests as well as the broker’s response before trusting an empty queue. Proceed only when the preview lists no unmet conditions. Save any build results and logs you need outside the instance before cleanup.

#### Which builds still apply after Lean or a library changes?

Give `lean.cache_epoch` a fresh value before running `restart-broker`. This prevents reuse of modules cached under the old value. [Build the canon](../../.claude/skills/do-math/operator/recovery.md#changing-lean) to check compatibility before restoring dispatch.

That build leaves the structural index unchanged. Repeating `prepare` or `verify` can still return a candidate build saved before maintenance. [Check the original build’s environment and Lean version](../../.claude/skills/do-math/operator/recovery.md#what-a-compatibility-build-leaves-unchecked) before relying on it. Even a match can miss a library update at the same path.

## Pause or end a run

Use `stop` to pause new sessions and turns, `drain` to finish outstanding work or `resume` to allow fresh research again. If you need to shut down the processes before the work finishes, follow [the shutdown procedure](#if-you-must-interrupt-immediately).

The flags in `status` show which controls you set. They persist across restarts. The runner checks them before dispatch, so a launch already under way can finish.

**Before lifting a stop, check which sessions are waiting for another turn.** Each session has its own host process. A surviving host can resume the conversation as soon as you issue `drain` or `resume`, even if the runner is down. Neither command starts a runner.

| Run one command | What happens | How to check |
|---|---|---|
| `python $runner stop $instance` | Current turns can finish. The runner can still collect requests and publish queued changes. All new sessions wait, including peers and reviewers. | Look for `stopped: true`. A session waiting for its next turn can still appear to be running, with `end_check.status` set to `waiting_dispatch`. Its output still awaits collection. |
| `python $runner drain $instance` | The command lifts any stop and holds back fresh attempts, explorations and formalizations. New sessions can take over ongoing tasks. Submissions, reviews, repairs, reconciliation and any organization already due can proceed. | Check for `draining: true` and `stopped: false`. Wait for `finished: true` and check that the runner exits. Read `root_state` separately. |
| `python $runner resume $instance` | The command clears **both** stop and drain, allowing normal dispatch. | Check that both flags are false. If the runner has exited, also use `start` to restart it. |

The runner must be alive to collect and publish the work. If it’s down and you want to finish outstanding work without starting fresh research, set `drain` before using `start`.

A drain has no time limit. It can finish with the root open and jobs for fresh research still pending in `state.jobs`. A job with earlier sessions listed in `task.continues` carries on existing work, so the runner waits for it. An open intake can delay even those continuations.

If you interrupt a drain with `stop`, **both flags stay true**. Issue `drain` again to continue winding down.

After a completed drain, clearing the flags leaves the last `finished` value in place. If you’ve sent a request since then, [follow it through collection and processing](#requests-the-runner-processes). An earlier `finished: true` tells you nothing about the new request.

### If you must interrupt immediately

**Pause launches first.** Issue `stop` and verify `stopped`. Check `state.sessions` and let current turns finish where possible. If the runner has exited with work outstanding, [restore collection](../../.claude/skills/do-math/operator/recovery.md#restart-the-runner) while dispatch stays paused.

**To preserve conversations waiting for another turn, stop here.** Leave dispatch paused with the runner and hosts alive.

A full shutdown requires canceling the remaining sessions. Canceling a producer normally sends its retained work to a peer, even if the investigation was unfinished. The runner can retry a job that produced nothing or replace a canceled peer, reviewer or organizer.

Follow [the shutdown procedure](../../.claude/skills/do-math/reference/operations.md#end-the-processes-of-this-run) to verify the pause, cancel sessions and check collection before ending the runner. Ending the runner alone can leave hosts and the Lean broker running. Match each process by ID and creation time, leave a shared broker running and check for surviving work.

When you’re ready to continue, use `resume` to allow fresh research or `drain` to process outstanding work only. Then use `start` if the runner is down.

## Give the researchers new information

Use a standing input to reach future sessions and a message to reach one current conversation. To have the runner assign work or publish material, [send a request and follow it to its outcome](#requests-the-runner-processes).

### Standing conditions and live messages

A standing input carries a condition to every future research session, including peers and reviewers. Write it in English in a nonempty UTF-8 file. Make clear which work it covers and which suggestions are optional.

If you’re acting for someone else, preserve their wording and qualifications or supply a faithful English translation. Distinguish their instructions and reasons from any explanation or example you add. A reviewer might otherwise take your example as a rule for deciding which proofs to accept.

Substitute your file path in the command below.

```powershell
python $runner input $instance --file C:/research-input/conditions.md
```

Open the file at the `input` path the command returns under `control/inputs/` and check the text. Each new research session receives the files in filename order in `pack.md`. Later conditions take precedence on the same matter, so check the order if one file corrects another. A condition can’t change the root or enforce a spending limit.

#### Reach researchers already working

An existing conversation keeps the inputs it received at launch. If a condition applies to both current and future researchers, save the standing input first. Then check `state.sessions` for affected sessions, including any still starting.

Compare `user_inputs` in each session’s `input.json` with the text in its `pack.md`. Send the condition to running sessions that missed it. Check again for launches in progress. The runner can assemble a session’s pack before the session appears in `status`.

For an instruction meant for just one current session, send only a message.

[Find the current recipient](../../.claude/skills/do-math/reference/operations.md#find-the-current-session) in `state.jobs` by role and task. The board may still name a producer whose work has passed to a peer or reviewer. Check the job’s `session` ID in `state.sessions`. Once the session says `publishing`, the conversation has ended even if the job still says `running`.

For a running session, set `$id` to the session ID. Include the context and relevant evidence in the message file.

```powershell
python $runner message $instance $id --file C:/research-input/message.md
```

The returned `message` path confirms that the message is queued. A session can pick it up after a tool call or batch of calls. If the conversation ends before the next call, the researcher may never see it. Check `sessions/<id>/messages/delivered/` to find out whether the session picked up the file.

The file there contains the full text even if the notification was shorter. If the command reported `shortened`, Claude may have received only the beginning and a path to the file. Send any missing instructions in shorter messages and make the order clear. Check the subsequent work to see how the researcher applied them.

Messages affect the remaining work in that conversation. They don’t automatically reach a successor or reopen completed work.

If an examiner or sub-reviewer also needs the change, tell the researcher who requested the examination or review. Check [what reached each reader](../../.claude/skills/do-math/operator/contributions.md#check-how-far-the-condition-reached). Sending a message to the researcher alone won’t update a separate briefing.

#### Change or lift a condition

To amend a condition or lift only part of an input, keep the original file. Identify it in a new input and explain what changes and what still applies.

If you’re withdrawing an entire input, check whether an existing judgment or another input depends on it. If so, preserve the original and record the withdrawal in a new input. This lets later readers see which condition applied at the time.

Otherwise, you can [move the whole file out of the active set](../../.claude/skills/do-math/operator/contributions.md#lift-a-condition) and record the change while the runner is down. If it’s running, use a new input to record the withdrawal now and defer the move until the runner has exited. Moving files during a launch can interrupt the runner.

In either case, notify affected running sessions too.

### Requests the runner processes

The commands below ask the runner to assign work, publish material or change how it schedules sessions. Use `python $runner COMMAND $instance OPTIONS`, replacing the capitalized words. A successful command saves a request under `control/requests/`. Check whether the runner accepted it and what happened next.

If you need an intake to come before the first investigations, [pause launches before starting the runner](#launch-after-confirmation). Saving a request alone won’t delay research.

1. Save the `request` path the command returns. If your shell times out, check the directory and status before trying again. Repeating a command can create a second request.
2. A live runner collects requests even during a stop. If it has exited, decide what else should be allowed to launch before using `start` on the same instance. For example, to process a review without starting fresh research if the problem reopens, set `drain` before restarting.
3. Look for the filename, including `.json`, in `state.seen_requests`. This list includes refusals. Check `state.last_error` promptly because a newer error can replace it. Use the table below to follow the request through to its outcome. A publication may still be waiting in the queue.

Before preparing files for `questions`, `describe`, `submit` or `intake`, read [Contributions](../../.claude/skills/do-math/operator/contributions.md). It explains the formats and how to check and track the material.

| Command | Options and consequences |
|---|---|
| `reconsider-attempts` | No options. The runner can launch one fresh attempt at a time to reassess the available work. Check `attempt_dispatch` and the board. A new report that all worthwhile work would duplicate existing efforts can pause fresh attempts again. |
| `unblock` | Once the account can run sessions again, give `--provider codex` or `--provider claude`. Check `blocks` to see which usage and credit blocks disappeared. The command leaves other waits in force and can’t increase your account allowance. |
| `review` | Give at least one `--element NAME` or `--concern ID`. You can repeat either option. Use the optional `--reason TEXT` to tell the reviewer what to investigate. A comprehensive review checks the specified work and traces how other proofs use it. You can request a first review of a proof in the initial library even if no one has raised a concern. |
| `organize` | Ask the organizer to study the investigation as a whole and update the account of the problem. |
| `questions` | Use `--file FILE` to publish questions from JSON directly, without peer work or review. Identify an important part of the problem and explain what you’d like to understand about it and why. A question can invite exploration without specifying a result to prove. Check the wording on the frontier. You can’t withdraw a published question or count on an explorer taking it up. |
| `describe` | Test the descriptions first. Use `--folder DIR --reason TEXT --revision N` with the publication number `index` showed when you read them. The command can verify test results saved in this instance. Check which texts were published. |
| `submit` | Use `--folder DIR --reason TEXT` to copy a report and supporting files for a peer. Later edits to your originals won’t reach the peer. Follow the submission through review and check what entered the library. |
| `intake` | Give `--folder DIR` once per part, in dependency order, and `--reason TEXT` once for the submission. The parts go to peers in sequence. While `intake.held` is true, no new producer session can start, even to take over an earlier task. Existing conversations can continue across turns. |

For `review` and `organize`, look in `state.jobs` for a key beginning with `operator:` followed by the request filename **without** `.json`. After publication, use the job’s `record` to find the assessment in `knowledge/reviews/` or the organizer’s decision in `knowledge/organizations/`.

#### Check or withdraw an intake

Even if a reviewer excludes one part, the runner can send the next part to a peer. Check the status of each part under `intake` and verify what the runner published.

If you’re replacing parts and research must wait throughout, set and verify `stop` before withdrawing anything. This pauses all new sessions and further turns. The runner can still assign a part to a peer whose session will start later.

If other sessions must keep starting or resuming, [check the options for replacing parts](../../.claude/skills/do-math/operator/contributions.md#withdraw-unassigned-parts) before you act. Submitting a replacement first risks duplicate assignments. Even if you see `intake.held` later, research may have started between intakes.

To withdraw parts still marked `waiting`, use `python $runner intake $instance --withdraw REQUEST`. Replace `REQUEST` with the original intake request filename, including `.json`. Supply no other options.

Trace the withdrawal’s own request. Then check the original intake for parts marked `withdrawn`. A part marked `in_progress` continues even if its peer’s session hasn’t started yet.

If you withdrew first, replace only the parts marked `withdrawn`. If you submitted a replacement first, compare both sets of assignments and address any overlap. When replacing parts under a stop, verify that the runner accepted the replacement before deciding whether to lift the stop.

Leave the stop in place if you still want a pause. To continue winding down or to check publication before fresh research begins, issue `drain`. Use `resume` only if you want to clear both controls and allow fresh research once the intake ends. [Check the controls](#pause-or-end-a-run) afterward.

## Read the research

To see how far the research has come, start with the proposed proofs, the latest account of the problem and recent publications. Then follow individual arguments back to their premises and reviews. The commands below use [the path variables](#set-the-command-paths) from the manual example. Substitute your own declaration names.

```powershell
python $canon frontier $instance
python $canon question $instance q0 --history
python $canon log $instance --last 10 --full
```

The **frontier** traces proposed proofs from the root to the statements that still need work. You can also read it in `knowledge/frontier.md`. An accepted written argument can close a branch if all its premises are settled, leaving the Lean proof for a formalizer. See [how to read verdicts and conflicts](../../README.md#reading-the-verdicts).

If the negation of a premise is settled, the frontier shows the refutation and stops following the other premises of that proof. Other arguments can still use them. Run `python $canon list $instance --remaining` to see which conclusions need a different proof. The list names each such conclusion once, even if several proofs are blocked. It also identifies individual declarations with missing proofs, gaps, incomplete checks or holds.

The question `q0` concerns the whole problem. The `question` command shows what prompted it and gives the organizer’s current account, if there is one. Add `--history` to read earlier accounts. Read the latest account alongside newer changes in the log, including work published through separate submissions.

Only a formal proof that settles the root or its negation resolves `q0`. If the problem reopens, so does `q0`.

An explorer can finish with a clearer understanding of the subject while the question remains open. For a narrower question, [check the accepted answers](../../.claude/skills/do-math/operator/results.md#check-the-answer-to-a-question), including any inherited through a merge. The question reopens when a review withdraws the last answer. Changing a proof’s verdict alone leaves the answer in force, so check whether the evidence still supports it.

### Find a statement and its proofs

The same statement can have proofs under several Lean names. Start with the original declaration to find the alternatives. For the odd-sum example, the commands below show the library index, the declarations that refer to the sum, the theorem’s full record and its Lean source.

```powershell
python $canon index $instance
python $canon list $instance --about OddSum.oddSum
python $canon view $instance OddSum.sum_eq_square --full
python $canon view $instance OddSum.sum_eq_square --part source
```

Use `index` with a folder or module name to browse the library. Run `python $canon index $instance --proofs` to see how many statements the library contains and where Lean has found matching propositions that researchers still treat separately. A match alone changes no proof verdict or settlement.

For a definition, `list --about` finds indexed declarations that refer to it directly in either the statement or the body.

In `view`, compare the `statement` line, which gives the status of the claim across all proofs, with `this proof`, which describes the argument you opened. Look under `proofs` for alternatives. Run `view` for each relevant name and read the verdict, the reviewer’s reasons and any later findings.

Use `--full` for the record and approaches filed under that name, `--part source` for the Lean text and `--part history` for earlier material. If you opened an alternative proof, use the original name on the `statement` line to find approaches filed there.

The `rests on` line names the first theorem in the research library reached along each chain of references from the proof body. The status beside each name describes the premise **across all its proofs**. A formal proof may have a different name. Follow the name on the line to check whether that particular declaration contains a complete proof.

To see direct references from a proof or definition body, give `--uses` the name of the declaration you want to follow. If the view lists a premise under `via definitions`, follow the definitions in turn to find where it enters the argument. Add `--deep` to list indirect dependencies too, including those of the premises themselves.

Try `python $canon list $instance --uses OddSum.sum_eq_square --deep` on the initial library. You may see the definition `OddSum.oddSum` in the list even though the theorem still ends in `sorry`. If a researcher later proves the statement under a separate name, use that name to trace the new proof.

#### Search by meaning

If you haven’t located the mathematics you need, you can [search the canon by meaning](../../.claude/skills/do-math/operator/results.md#search-by-meaning). This sends your question and parts of the research to AI readers. A search can use your model accounts even while research is paused.

Use the canon’s terms, names and mathematical formulations in the question itself wherever you can. Include the Lean statement and full names of relevant definitions when you know them. Explain in plain language what you need and what you can assume. If you don’t know the terminology yet, start with the objects and how they relate. Use the terms you find to refine later questions.

Write each question in its own UTF-8 text file. Set `$question` to the path of a file and run `python "$skill/runtime/search.py" $instance --file $question`. For several independent questions, repeat `--file` with a different path for each. The command lists a separate answer file for each question.

Read each answer in full and check what the search covered. Even a successful command can report gaps in coverage. Follow each lead back to its source, including results expressed in different terms. Read the account of `q0` and the change log separately. The search omits both.

### Match the argument to its review

Read the argument alongside the `proof version` in the full view. Version 0 refers to the declaration at initialization. A positive number identifies the publication that installed the proof under that name. A replacement gets a new version even if only the written argument changed.

After opening the source separately, check the full view again. If the version changed, compare the two arguments before attributing a verdict to either. Even if the proof stayed the same, a new publication may have changed the verdict. If `view` reports a publication in progress, repeat the command after it finishes.

A reviewer can withdraw or restore confirmation of a proof. The runner applies that decision only to the version the reviewer identified. For a proposed proof, the decision takes effect only if the runner installs that proof in the same publication.

A finding marked `about an earlier proof` or `about an uninstalled proposal` can still identify a defect worth investigating. [Trace the finding](../../.claude/skills/do-math/operator/results.md#check-which-proof-a-finding-affects) and check the current verdict.

A log entry can describe the entire proposal even if the runner installed only part of it. Another researcher’s work may have entered the canon while the proposal was in the queue.

Check `knowledge/changes/<change-ID>/applied.json` to see what entered the canon and what the runner deferred. For example, a published account may credit a replacement proof with resolving a question even though the proof itself was deferred. [Trace the change](../../.claude/skills/do-math/operator/results.md#trace-a-change-and-any-later-correction) through any later reconciliation and check what evidence now supports the answer.

### Check a formal result

Read `root_state` in `status` alongside the [proof and review criteria](../../README.md#what-counts-as-established). A formal result concerns the proposition in Lean. Before reporting a solution, identify the proof, check the comparison with the original proposition and inspect the sources.

| Root state | What it tells you |
|---|---|
| `unresolved` | Neither side is settled. A view can already say “proved” or “disproved” if a correct proof still awaits improvement. |
| `informal_proved` | An accepted argument settles the root, but no formal proof settles it yet. |
| `informal_refuted` | An accepted argument settles the negation of the root, but no formal proof settles it yet. |
| `formal_proved` | A proof that settles the root is complete in Lean and uses only allowed axioms. |
| `formal_refuted` | A proof that settles the negation of the root is complete in Lean and uses only allowed axioms. |
| `contested` | Opposing arguments would settle both sides. The runner excludes both from settlement. Neither side can support further settlements while the conflict stands. |

When you report a result, say whether the research proved or refuted the root. A declaration’s view can flag conflicting arguments before both proofs are accepted. Read the verdicts on both sides even if `root_state` still records a settlement.

#### Identify the proof

Run `python $canon question $instance q0` for the current list of declarations that formally settle the problem. For a refutation, look for a proof of the negation. Open the named declaration with `view` and compare the statement, source, premises and reported axioms.

The last saved list is under `questions.q0.root_settlement.proofs` in `knowledge/state.json` when the saved state shows formal settlement. Changing the allowed axioms while the runner is down can leave that list out of date even at the same publication number. Use the current command output to identify qualifying proofs.

One proof must both settle the claim and meet the Lean requirements. An accepted written proof and a separate complete Lean proof held for improvement can’t meet that test together. A proof that uses an unfinished declaration can inherit `sorryAx` even if another declaration supplies a formal proof of the lemma.

#### Compare the root with the first commit

The `root_check` field in `status` starts as `null`. Once the runner sees formal settlement, it compares the root with the proposition in the first commit. Even for a refutation, it checks the original proposition.

The runner compares the indexed statement and the declarations behind it, including the source hashes of definitions. It also compares every module in the research library that the root module imported at the start, directly or indirectly, with its version in that commit. This file comparison excludes external libraries, even those on the same machine.

Match `proof` to a declaration that still settles the problem formally. Match `revision` to the structural revision in `canon/index.json`. Check `compared_with_commit` and `at` too. The runner can reuse a check for the same proof name and structural revision. It can also retain an earlier check after the problem reopens. If the comparison is missing or out of date, say so and check again after the runner’s next pass.

* For `changed`, report the differences. The runner requests a comprehensive review of the proof when it finds a new set of differences. Use `root_check.review_request` when present to [trace the review](#requests-the-runner-processes). The same differences may produce no further request. The reported state alone can’t resolve the discrepancy.
* For `unchanged`, explain what the comparison covered. The runner recompiles nothing during this check. It can miss edits outside the locked modules, helpers absent from the index and changes in how a different environment interprets the same source. It can’t tell you whether the original statement matched your intent.

#### Inspect the Lean sources and build evidence

Search the Lean sources under `canon/lean/` for disabled kernel checks and code that runs during compilation. Follow the [source inspection procedure](../../.claude/skills/do-math/operator/results.md#inspect-the-lean-sources) and report what you found or couldn’t check. A search that finds nothing can’t certify that the kernel checked every declaration. The axiom list alone can’t reveal whether a program bypassed that check.

If the Lean environment changed, use the change’s `verify.json`, when available, to [trace the reviewer’s build](../../.claude/skills/do-math/operator/recovery.md#what-a-compatibility-build-leaves-unchecked). Say which environment you could verify and whether cleanup removed any evidence.

#### Check whether the run has ended

Formal settlement stops fresh attempts and explorations. Existing tasks and publications can continue, and formalizers can still start work on eligible statements. A later review can withdraw support for a proof and reopen the problem. [Check the runner](#check-the-runner) for outstanding work and the latest value of `finished`.

### Draw a dependency map

The map shows how proposed proofs fit together and which definitions they use. You can draw it during a run with Python alone. Choose an output folder outside the instance. The command writes or replaces `dependency_map.html`, `dependency_map.svg` and `dependency_map.json` there.

```powershell
python "$skill/runtime/depmap.py" $instance --out C:/research-output/odd-sum-map
```

Open the HTML file locally to explore the map. The SVG gives you a static drawing. Keep the JSON file if you want to redraw the map later.

Each card represents a statement, a definition or a separate proof. The search box covers only what’s on this map. Try part of a Lean name or label. If there’s no match, the viewer also checks descriptions and module names.

Select the root to highlight all paths leading into or out of it. Select the card again to highlight only the links that touch it. To follow a proposed argument, trace the incoming arrows back one card at a time. Check what each arrow means. Both views can include unfinished work and proofs still awaiting acceptance.

* A thin arrow points to the card that uses or mentions a result or definition. Even if a proof uses an alternative declaration of a lemma, the arrow starts at the lemma’s statement card. Check `rests on` and the source in `view` for the exact name.
* A heavy purple arrow leads from a separate proof to its statement. Check that proof’s own verdict.
* A heavy red dashed arrow leads from a negation to the root. Check the proof and the recorded root state separately.

#### Which results appear?

By default, the map traces every proposed proof of the root. For each statement it reaches, it follows all the proofs of that statement too. It also follows references in statements and definitions, so a link can lead to work outside the argument you’re checking.

If a recorded negation of the root has an accepted proof whose premises are all settled, the map traces the negation in the same way. That proof can appear even when a conflict prevents settlement on either side. A disproof still awaiting acceptance may be absent.

The root and any such negation always have cards. Other statements and definitions normally get cards when their records say `weight: unit`. Each alternative proof of a displayed statement gets a separate card.

The map groups intermediate steps on the links between cards. If the map folds a statement into a link, its alternative proofs stay with it even if their own records say `unit`. A link can include steps from different routes. Steps outside these links can disappear from the drawing. To follow a particular argument, open the HTML details and expand **Used in the body**. This lists the declarations the author used, including the specific proof of a statement with alternatives.

Use `--all` to include statements and definitions marked as units even if they’re unrelated to the root. For a complete list of indexed declarations, including steps missing from the map, use `python $canon list $instance`.

#### Which version are you reading?

To see whether the map is current, compare the publication sequence the map command reported with the revision shown by `python $canon index $instance`. A higher number in the index listing means the runner has published changes since then.

On a saved map, `sequence` in `dependency_map.json` and “revision” in `dependency_map.svg` give the publication number. In both `dependency_map.json` and `canon/index.json`, the field `revision` identifies the last update to the structural index. A review can change a verdict without changing that index.

Compare `allowed_axioms` in the saved JSON with `lean.allowed_axioms` in the settings. A change can affect the formal status of a proof while both revision numbers stay the same. Draw the map from the instance again to see the current result.

A statement card can summarize several proofs. In the JSON, `settled` and `formal` can both be true because one proof settles the claim and a different proof meets the Lean requirements. Check `proof_settled` and `proof_formal` on the same declaration. Check whether a conflict excludes the statement. Older maps can lack these details.

The map omits individual proof versions. Open the full declaration view before attributing a finding to a proof. If the runner published a change while you were drawing the map, check the current records and draw it again.

To redraw a saved map without the instance, give the path to `dependency_map.json` in place of `$instance` and omit `--all`. Redrawing preserves the scope and evidence in the original file. It can’t recover proof details missing from an older map.

## Produce a paper or package

After [checking the formal result](#check-a-formal-result), choose what you want readers to receive.

* A **paper** presents a proof of the root or its negation. It can also lead with a different theorem.
* A **package** includes a paper, a Lean library readers can build to check the selected proof, and a history of the wider investigation. Packaging requires a formal proof that settles the root itself. You can go straight to [packaging](#package-a-proof) without producing a standalone paper first.

It’s usually best to wait until the runner finishes. Later changes to the canon can prevent you from resuming work on a standalone paper.

Packaging takes the research from the instance’s current Git commit, excluding uncommitted research and later publications. It reads the instance settings separately. A resumed run uses the saved commit and settings. Local Lake dependencies are copied from their working folders when the command freezes the library, so uncommitted changes there can enter the package.

Both commands run additional unattended sessions and can download example papers from arXiv. Check that your authorization covers this extra access and account use. Before the first paper, including one produced as part of a package, read and confirm the [paper method](../../.claude/skills/do-math/reference/paper-method.md). Neither command checks for this confirmation.

Production runs in the foreground and can take a long time. Use a shell that will stay open and save the output.

### Write a paper

Whether the researchers proved or refuted the root, start with a preview. Choose a new or empty output directory.

```powershell
$paper = "$skill/runtime/paper.py"
$out = 'C:/research-output/odd-sum-paper'
python $paper $instance --out $out --dry-run
```

The preview launches no sessions and downloads no papers. Check the element count, the next task, the input sizes and any missing or mismatched example papers.

#### Which proof would the paper use?

The default preview omits the declaration’s name and whether the proof establishes the root or its negation. Use the `question q0` output from [checking the formal result](#identify-the-proof). Refresh it if the research or the allowed axioms may have changed.

The output lists the declarations that formally settle the problem, sorted by name. The paper uses the original root declaration if it qualifies. Otherwise, it uses the first entry. For a refutation, this is a proof of the negation. Check the chosen declaration with `view`.

To lead with a different theorem, use `--main <declaration>`. A standalone paper can do this even if the proof that settles the problem doesn’t use that theorem. The command still requires a formal proof that settles the root or its negation.

Check the separate theorem in `view`. The paper command checks that the proof under the name you give is formal, counts as accepted and rests on settled premises. Compare `this proof` with `statement`. A conflict can leave that proof eligible even while the runner excludes its statement from settlement. See [how to assess a separate theorem](../../.claude/skills/do-math/operator/paper.md#check-the-standing-of-a-separate-theorem).

#### Start production

By default, the paper has no author line and up to four sessions can run at once. Planning, writing and repairs use `models[0]`. Readings and comparisons use `roles.review[0]` or, if the review list is absent, `models[0]`. Check that you’ve authorized the use of both models for the paper.

Decide on the [title page, main theorem and resources](../../.claude/skills/do-math/operator/paper.md#choose-the-main-result-and-format). The [paper procedure](../../.claude/skills/do-math/operator/paper.md) also covers drafts and retries. To proceed with the defaults, run `python $paper $instance --out $out`.

The canon can change between preview and production. If the command stops because the runner is installing a publication or because the research changed while it was reading the materials, wait for any publication to finish. Check that the result still qualifies and retry the same command.

Once the command has saved the materials, find the `materials` event in the output folder’s `log.json`. Check `state` to see whether the researchers proved or refuted the root and `settled_by` to identify the proof. If you chose a different theorem to lead the paper, check `main` too.

If the current result differs, [check what the paper used](../../.claude/skills/do-math/operator/paper.md#verify-what-the-paper-is-based-on). In `materials.json`, `revision` counts publications. A change to `allowed_axioms` can change which proofs qualify as formal even at the same revision.

#### Check the outcome

Check the exit code and stderr against the **last** event in `log.json`, if present. An older `end` event can describe a previous pass. On exit 0 from ordinary production, read the manuscript and PDF alongside the reports below. Some checks may still have been skipped.

For any interruption or nonzero exit, preserve the output and [choose the next command from the outcome](../../.claude/skills/do-math/operator/paper.md#choose-the-next-command-from-the-outcome). Even typesetting alone can launch sessions to make repairs.

#### Read the manuscript and check reports

Read `paper.tex` alongside `correspondence.json`. Start with `main_result`. If `settled_by` names a separate declaration, check that both results have their own numbers in the paper and that the text explains how they relate.

For each numbered statement, check the linked declaration, the comparison verdict and any disagreement with the written record. Look for differences and statements marked `not compared`. A change to a definition can affect a theorem whose wording stayed the same. Check that the argument proves the full claim. Follow each citation into the text to see how the paper uses the source.

For a completed pass (`complete`, `open_findings` or `no_tex`), read the `end` event. The `open` list identifies outstanding findings. The `kept` list gives reasons for retaining disputed text.

To trace edits, compare the `changed` lists in `repair` and `resolve` events with any [reversals recorded in `repair undone` or `resolve undone`](../../.claude/skills/do-math/operator/paper.md#follow-the-writing-and-checks).

For a repair limited to specific passages, look for a `changes` event. It identifies edits by part and line. Read the judgments on whether each edit was sound and whether the edits together addressed the finding.

Match the numbers in `undone` to the `change` numbers in that event to see which edits the command selected for reversal. Check `paper.tex` to see which edits survived.

#### Identify skipped checks

Even if the report lists no open findings, a skipped comparison can leave a statement without a verdict. Check `not_done` in the final event and in `correspondence.json`. Read `not-done.json` if present.

Look for `not done` events throughout `log.json` even if `not_done` is empty or absent. Compare each event’s `checks` list with the current results. A later check can clear a notice. If the manuscript, plan and mathematical records stayed the same and the command skipped a repeat comparison, an earlier verdict can still stand.

For a paper written from a draft, check the draft’s own `log.json` too. If you can’t recover a log, say which part of the history you couldn’t check. See [the paper handover procedure](../../.claude/skills/do-math/operator/paper.md#read-and-hand-over-the-paper) for details.

### Package a proof

Verify that the root has status `formal_proved` at the chosen commit. Before the first run, check the [package procedure](../../.claude/skills/do-math/operator/package.md). It covers TeX, PyYAML, Lean and Lake requirements, example papers, the locked modules and what the package may disclose.

If `lake-manifest.json` lists any `path` dependencies, [review the files that will be copied](../../.claude/skills/do-math/operator/package.md#check-what-the-package-will-copy) before starting. Include inherited dependencies and modules the proof never imports. Confirm you can distribute those files under the terms that apply to them.

#### Choose the package settings

Confirm the authors, their contact details, the license and the exact scope of human review. These choices stay fixed if you resume the work. The defaults specify no authors, `CC-BY-4.0` and no human review.

* The program lists every author as a responsible maintainer in `lean/formalization.yaml`. Check that the authors agree to take on that role.
* If someone compared the Lean statement with the original problem, recording `none` for human review can omit that work. Specify which version they read and distinguish checking the statement from reviewing the proof.

Use `parallel` in the optional JSON configuration to limit how many sessions run at once. The default is 8. For `tex`, supply the typesetting command as an array or use `null` for automatic selection.

Check that the writing and review models use accounts you’ve authorized for packaging. Follow the [launch procedure](../../.claude/skills/do-math/operator/package.md#check-the-environment-and-launch) for the settings that apply to a new or continuing run.

#### Start or continue packaging

Choose an unused package name. Start with a lowercase letter or digit and use only lowercase letters, digits and hyphens. In the repository containing the skill, check both the destination `solved/<name>/` and the work folder `.skill-workspace/finalize-<name>/`.

**Preserve any work you need before starting.** If the work folder contains `state.json`, the command can resume a previous run. Without that file, a fresh run can delete the work folder, including earlier reports.

For the odd-sum example, save your confirmed [package configuration](../../.claude/skills/do-math/operator/package.md#resolve-the-users-choices-before-starting) in `C:/research-input/package.json`. If you confirmed all the defaults, omit `--config` and its path.

```powershell
python "$skill/runtime/finalize.py" $instance --name odd-sum --config C:/research-input/package.json
```

The command writes the package to the repository containing the skill and updates the repository README. It leaves the changes uncommitted. It doesn’t push them or submit the package to a registry.

* On exit 0, inspect `solved/odd-sum/` and its entry in the repository README. The command leaves any existing link for that package unchanged.
* On exit 1, read the refusal and correct the cause.
* On exit 2, fix the arguments if the command printed usage information. If a stage stopped, verify that `.skill-workspace/finalize-odd-sum/report.md` belongs to this attempt and read its instructions.

Before [continuing a package run](../../.claude/skills/do-math/operator/package.md#continue-a-package-run), check the instance, name and commit under `run` in `state.json`. Preserve any manuscript you need. A retry can replace a failed manuscript.

Repeat the same packaging command to continue. Only `parallel` and `tex` may change in the configuration. Omitting them restores their defaults.

#### Check what the package contains

The package presents one selected proof. A stronger theorem may lead the paper, with the root as a corollary. For a separate main theorem, [check the proof and the statement at selection](../../.claude/skills/do-math/operator/package.md#understand-what-reached-the-package). A proof can qualify for selection even when a conflict excludes its statement from settlement. If no matching view of the research survives, say which judgments you could verify.

If the main theorem is separate, the proof of the root must use it. Check the derivation in the library. A link on the dependency map can reflect a mention alone.

The map shows the library frozen for the package. That copy starts at publication sequence zero, without the research review history. A complete Lean proof there can count as accepted without review.

The history and archive cover the wider investigation at the commit identified in the packaging report. To find out which arguments the researchers reviewed, follow the timeline to the archived versions.

Repeat the [source inspection](../../.claude/skills/do-math/operator/results.md#inspect-the-lean-sources) on the package’s own `lean/` tree. The proof may have changed during packaging. Check which statements the program compared with `Challenge.lean` and what the final paper actually cites.

Read the packaged paper alongside `solved/odd-sum/paper/correspondence.json`. Even a successful closing pass can leave differences between theorems and their Lean declarations. If you have access to `.skill-workspace/finalize-odd-sum/`, read its `report.md`, `decisions.md` and top-level `log.json` too. Check unresolved findings, limits on access to sources and any corrections made after review.

If an independent AI reader inspected the proposed package, read the findings. That reader saw neither the research archive itself nor the final checksum list. The writer may also have revised the README since that reading.

Cleanup normally removes the work folder’s `paper/log.json` and `draft/log.json`. You can’t tell from the package alone which rounds of checking the command skipped. Report the skips you can identify and explain where the history is incomplete.

Inspect the finished files and the archive for material that should stay private. Compare any libraries in `lean/local-packages/` with their originals and check for missing notices or separate license terms. Verify authorship, relationships to sources and registry requirements separately. A finished package can still need changes before submission.
