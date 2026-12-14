# Running do-math

In a do-math run, AI researchers work together to prove or refute a mathematical proposition you choose. They share written arguments and use the Lean proof assistant to check formal proofs. Before research begins, you check that the proposition in Lean expresses your question and decide whether to authorize the run.

Each run, or **instance**, has its own directory. A program called the **runner** starts research sessions, collects their work and publishes results there. The researchers share a Lean library and written records of the mathematics, together called the **canon**. As the canon grows, the original proposition, called the **root**, stays fixed in both words and Lean.

**Starting a run?** Read [what you authorize](#before-you-authorize-a-run) before sharing files or settings. You can [use the skill](#start-through-the-skill) or [follow a complete example by hand](#start-by-hand). Either way, you can prepare the instance and inspect the compiled statement before launching any research.

**Returning to a run?** [Identify the installation](#return-to-an-existing-run) before issuing commands. Then you can [check progress](#check-the-runner), [pause or end the run](#pause-or-end-a-run), [send instructions or mathematics](#give-the-researchers-new-information) or [inspect a result](#read-the-research).

You can also [check a proof published in this repository](../../README.md#how-to-check-a-result) without running do-math.

## Return to an existing run

Use the installation that created the instance. Check the path saved at launch or under `commands` in a recent `sessions/<id>/input.json`. Compare it with your setup records and installation history, since the code at that path may have changed. Do this before running even `status`. That command can contact the **Lean broker**, the service that manages builds.

This guide covers runs with `schema` 3 in both `instance.json` and `runner/state.json`. The settings file uses schema 1. A schema number alone cannot identify the exact version.

For an older run, leave its files and settings intact and use its original instructions. The [archive guide](archive/README.md) explains how to reconstruct the version preserved on 14 December 2026. If you cannot establish a match, inspect the files offline only.

Once you’ve identified a run that matches this installation, [set the command paths](#set-the-command-paths) for that run.

* If you need to pause dispatch immediately, issue `python $runner stop $instance` before waiting for a status report. Then [verify the pause](#pause-or-end-a-run). A launch already under way can still finish.
* If you or someone else has already launched the runner, [check for active sessions and outstanding work](#check-the-runner).
* If someone prepared the instance but never launched the runner, [check that initialization finished](../../.claude/skills/do-math/operator/start.md#if-initialization-fails-or-is-interrupted). Before the first launch, [confirm the root](#confirm-the-root) and check [what you’ll be authorizing](#before-you-authorize-a-run).

## Before you authorize a run

A runner launched in the background can keep working after you close the terminal or end your conversation with the assistant. Before you begin, consider what the researchers can access, where your data will go and how long you’re willing to let the run continue.

**Access.** The runner starts unattended AI conversations called **sessions**. Claude Code skips permission prompts. Codex runs with full access and no approval prompts. Sessions can read files and execute commands anywhere your account allows. Model providers receive the prompts and material sent back to the model, including tool output. Web searches and configured tools can send further data over the network.

**Files and settings.** Inspect what you supply before setup. The creation command copies the initial library and writes the full settings before it runs Lean on your sources. Those settings include defaults and any environment values you supply for Lean or tool servers. On success, the command commits the files in the instance’s own Git repository.

Each time a session starts, the runner saves the current settings in that session’s `input.json` and `pack.md`. The CLI sends `pack.md` to the model provider as the first prompt. Editing the settings later leaves those copies intact. Keep credentials out unless you knowingly authorize this storage and disclosure.

**There is no overall limit on time, launches or spending.** By default, the six research roles share four concurrent slots. Other conversations can use your accounts outside those slots to examine proposals, review proofs, search the library and check index descriptions. [Usage reports](#interpret-usage) can be incomplete. Producing [a paper or package](#produce-a-paper-or-package) involves further model calls and can download example papers.

You can [pause new work or wind down the run](#pause-or-end-a-run). In both cases current turns can continue. Winding down has no time limit and can leave the problem open.

### Requirements

Use a checkout of this repository. The examples use PowerShell on Windows, where the recorded runs took place. The runtime also supports Linux, with less evidence from real runs. It doesn’t support macOS.

Run commands one at a time. Check `$LASTEXITCODE` and read any errors after each Python command. If a command fails, check the error and what the command already did before retrying.

- Make sure Python 3.12 or later, Git and Lean 4 are available. If your work needs Mathlib, [prepare a Lake project](#choose-settings) before creating the instance.
- Install and authenticate both Codex CLI and Claude Code. Official review requires independent reports from Claude Opus and GPT-6.2-Sol even if you change the main models. Check access to the [configured models](#models-and-effort) before you start.
- Choose a stable directory with room for source files, transcripts, builds and archives. The runner stores absolute paths. On Windows use the same account and privilege level throughout so that process checks work.
- Decide whether to use [scholarly-mcp](../../services/scholarly-mcp/README.md). The default configuration starts it with `--public-only`, which limits it to sources that require no institutional login. For a run without configured servers, put `"mcp_servers": {}` in the settings. The CLIs still have their built-in tools.

#### If you keep the default literature server

Each session can start its own server. Simultaneous queries can count toward the same service’s rate limit. To install the server, run these commands from the repository root. If a step fails, fix the cause and repeat that step before continuing.

```powershell
python -m venv services/scholarly-mcp/.venv
& ./services/scholarly-mcp/.venv/Scripts/python.exe -m pip install -r services/scholarly-mcp/requirements.txt
& ./services/scholarly-mcp/.venv/Scripts/python.exe -m playwright install firefox
```

Instance setup checks only that the local server command exists. To check that the server starts and answers in public mode, run the following from `services/scholarly-mcp/`. This local check cannot establish that a particular online source is accessible. Return to the repository root afterwards.

```powershell
& ./.venv/Scripts/python.exe -m unittest tests.test_mcp.MCPContract.test_public_only_serves_the_login_free_sources_and_refuses_the_rest
```

## Start through the skill

Open Claude Code or Codex in the repository and ask the assistant to use do-math to research your proposition. The assistant acts as the **operator**. You can work together in your language. The operator writes in English inside the instance.

Give the operator the problem and any definitions, hypotheses, boundary cases, examples or sources that help explain it. Specify any conditions on the research. Decide together which results to include at the start. A complete Lean proof in the initial library can count as accepted without review. Set aside any work you want researchers to assess so the operator can submit it for review.

If that work must come first, explain what needs to happen before new investigations begin. Is it enough to finish the review, or must specific results enter the shared library? The operator can submit the work in order with `intake` and [start the runner with new sessions paused](../../.claude/skills/do-math/operator/start.md#launch-and-hand-over). This gives the operator time to check that the runner accepted the request.

The operator creates the instance and compiles the initial library. If the CLI supports an independent reader, the operator gives that reader only the Lean files that compiled and the full name of the root theorem. The reader describes the problem in words. Compare the answer with your original question. Consider every discrepancy, even if the operator thinks the reader made a mistake. The operator should tell you if the reader missed part of the material or if the reading was unavailable.

[Check the proposition](#confirm-the-root) and decide whether to authorize unattended use. The operator should wait for both your confirmation of the proposition and your permission to launch the detached runner.

Keep the absolute instance path, the skill path, the process ID and the new log paths. Ask the operator what’s running or waiting and where to read the **frontier**, which shows what the proposed proofs still need. You can end the conversation while the runner continues. The [operator’s starting procedure](../../.claude/skills/do-math/operator/start.md) describes the full exchange.

## Start by hand

First write the problem in words and in Lean. Give each public declaration a written record explaining how the Lean text expresses the mathematics.

Next, choose the settings for the tools and accounts the run will use. You’ll run `init` to copy the files into a new instance and compile the library. You can then compare the theorem Lean actually read with the question you intended to ask.

The example asks whether the sum of the first $n$ positive odd numbers equals $n^2$. Use the layout below for the preparation files, outside the new instance. Write the files in English and save them as UTF-8.

```text
C:/research-input/
  root.md
  settings.json
  canon/
    lean/OddSum/Defs.lean
    lean/OddSum/Root.lean
    records/OddSum/oddSum.md
    records/OddSum/sum_eq_square.md
```

### State the problem and check the definitions

In `root.md`, define the objects, domains, assumptions and quantifiers. Include known values for checking the definitions.

```text
For every natural number n, including zero, the sum of the first n positive
odd numbers is n squared. The empty sum is zero. For n = 3 and n = 4
the sums are 9 and 16.
```

In `canon/lean/OddSum/Defs.lean`, write the definition and two sets of checks. The first checks the function against known sums, as in `oddSum 4 = 16`. The second checks the proposed formula for the same cases, as in `oddSum 4 = 4 * 4`.

Prove each `example` directly. Using the unfinished theorem would make the checks depend on the very claim you’re testing. A wrong value can stop compilation and alert you to an indexing mistake. Passing these checks establishes only the cases you tried.

For a theorem with hypotheses, check that they describe the cases you intend. If you know an example that satisfies them all at once, check it in Lean. This can reveal a formulation that accidentally rules out every intended case. If you don’t know whether such an example exists, say so. Its existence may itself be part of the problem.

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
```

In `canon/lean/OddSum/Root.lean`, state the root as a theorem. Leave the proof open with `by sorry`. Lean can compile that declaration before anyone has supplied a proof.

```lean
module

public import OddSum.Defs

@[expose] public section

namespace OddSum

/-- The sum of the first `n` odd numbers is the square of `n`. -/
theorem sum_eq_square (n : Nat) : oddSum n = n * n := by
  sorry

end OddSum
```

For your own problem, choose one top-level library name. Avoid `Init`, `Lean`, `Std`, `Lake` and the names of any libraries you import. Use ASCII letters, digits and underscores for each component of a module path, starting with a letter or underscore. Avoid names that differ only in capitalization. Follow the `module`, `public import` and `@[expose] public section` conventions above. Import only what the files need, since later modules can inherit the cost of those imports.

**Keep the root in its own module.** A proof of the root may need new lemmas that use the definitions. Putting the definitions in a separate module lets the lemmas import them without also importing the theorem they’ll help prove.

At creation, the runner locks every local module the root module imports, directly or indirectly. An unfinished proof in one of those modules cannot be completed in place and can prevent packaging even if the research solves the root. Put any other unfinished theorem outside that chain of imports. If you may submit the result to a registry, check the [starting procedure](../../.claude/skills/do-math/operator/start.md) now for constraints on the combined challenge file.

Do not declare axioms, use `sorry` in a definition, disable kernel checking or include programs that run during compilation, such as `#eval`, `run_cmd` or custom elaborators. The creation command does not enforce all the source conventions. Inspect the files yourself.

### Write both records

The example has two public declarations, one definition and one theorem. Each declaration and its written record form an **element** of the canon. Private helpers, generated auxiliary declarations and anonymous examples need no records.

The file path follows the declaration name. For `A.B.c`, the usual path is `canon/records/A/B/c.md`. If a component needs encoding, use the path `init` reports when you [correct the preparation files](#create-the-instance).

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

In `canon/records/OddSum/sum_eq_square.md`, restate the proposition and explain how to read the theorem. Omit `## Proof` entirely. Even a note saying the proof is still open would count as a written proof.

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

Each record needs a `weight` in its header and a nonempty `## Description`. Use `unit` for the root and for results or objects you would name in an outline. Use `step` for a move within a proof. The [dependency map](#draw-a-dependency-map) uses this distinction to decide what to draw separately. The optional `short` label helps readers distinguish declarations on the frontier and the map. See [Records](../../.claude/skills/do-math/reference/records.md) for the full format.

For a problem from the literature, add `canon/bibliography.bib`. In the root record’s `## Literature` section, cite the work posing the problem and relevant prior results by key in square brackets. Say what each source establishes and how much you read. Reserve the header field `source` for a definition or result taken from a work. A paper that only poses the problem belongs in `## Literature`.

#### Check what you will include

Inspect all files under `canon/lean/` and `canon/records/`, including files Git would normally ignore. The command copies both directories and includes the copies in local history. Keep unrelated files and private notes outside them.

A complete Lean proof supplied at initialization can count as accepted without review. If you want researchers to assess earlier work first, keep it separate for [ordered intake](#launch-after-confirmation).

### Choose settings

Save your choices in `C:/research-input/settings.json` as a single JSON object. The command fills in defaults for omitted settings and rejects unknown keys. Review [where settings are stored and sent](#before-you-authorize-a-run) before entering environment values.

Choose one of the following examples as a starting point. If `lean` is on your PATH and you want to run without the literature server, the odd-sum example needs only this setting.

```json
{"mcp_servers": {}}
```

To keep the default server and specify a Lean installation, use the following instead. Replace the paths with yours.

```json
{
  "lean": {
    "command": ["C:/tools/lean.exe"],
    "version_command": ["C:/tools/lean.exe", "--version"]
  }
}
```

If your problem needs Mathlib, use a Lake project that declares the dependency in `lakefile.toml`. Check that the project has `lean-toolchain`, `lake-manifest.json` and a built copy of Mathlib under `.lake/packages/mathlib/`. Researchers look there for sources, and packaging reads the project’s requirements. A checkout of Mathlib itself lacks this layout.

The following settings run Lean through Lake in that project and keep the default literature server.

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

Three of the six roles are **producers**. In an **attempt**, a researcher studies earlier work and chooses how best to solve the root. An **explorer** takes time to understand a subject and can share an insight even if the question that prompted the work stays open. A **formalizer** writes a Lean proof of a result already established.

A **peer** studies a producer’s work independently, develops it further and proposes a change to the canon, called a **candidate**. A **reviewer** assesses the final proposal with the help of two independent reports. An **organizer** studies the whole investigation and keeps the library usable. Peers and organizers also commission advisory examinations while they can still revise their proposals. See [how the roles work together](../../README.md#how-the-research-is-organized).

When choosing settings, consider both the resources available and the standard a proof must meet to count toward a solution.

| Setting | Effect |
|---|---|
| `max_sessions` | Four slots by default. Sessions count while `starting`, `running` or `publishing`. Lowering the limit leaves current sessions in place and can delay new launches. |
| `launch_interval`, `explore_every` | By default, at least 180 seconds separate fresh launches of attempts and explorations, in any combination. With `explore_every` set to 1, each fresh attempt requests an exploration. Requests made while one is pending count as one. An explorer still needs a slot and [a free question](#understand-a-wait). |
| `organizer_every_records` | By default, the runner schedules an organizer when three published changes are waiting. Each publication from a candidate counts once, even if it includes many records or only part of the proposal. Comprehensive reviews and organizer decisions don’t count. |
| `max_end_resumptions` | By default, a session can resume the same conversation up to 1,000 times after the first turn. If this limit ends a producer’s session, the runner sends any retained work to a peer, even if the investigation is unfinished. If the producer hands over the task or runs out of room in the conversation, a new session in the same role continues the investigation. |
| `lean.allowed_axioms` | Defaults to `propext`, `Classical.choice` and `Quot.sound`. Adding axioms changes what qualifies as formal. The runtime rejects `sorryAx`. |
| `acceptance` | By default, reviewers withhold acceptance of a correct proof if they can explain where and how to simplify it or if a step in the researchers’ own argument rests solely on extensive computation that leaves the result unexplained. See [how these criteria apply to theorems from the literature](../../README.md#reading-the-verdicts). |
| `search.parallel` | By default, searches and tests of index descriptions share eight reader slots outside the research slots. A separate `--out` folder has its own limit. |

#### Models and effort

By default all six roles use `xhigh` effort.

| Role | Model |
|---|---|
| Attempt, explorer and organizer | `codex/gpt-6.2-astra` |
| Formalizer | `codex/gpt-6.2-sol` |
| Peer | `claude/claude-opus-5-5` |
| Reviewer | `claude/claude-fable-5-2` |

**Changing `models` alone leaves all six role defaults in place.** Supplying `roles` replaces the entire role table. Each role you leave out of that table uses the ordered `models` list. By default, that list contains only Codex `gpt-6.2-astra` at `xhigh` effort. The first choice in `models` also supplies the default writer for papers and packages.

Searches and tests of index descriptions use `claude/sonnet` at `medium` effort by default. If that reader leaves material unread, a search can also use a Codex reader. Check both accounts when planning for this work.

For advisory examinations, `adversarial_models` defaults to GPT-6.2-Sol at `xhigh` effort. If the list is empty or none of the listed models produces a report, the command can try the peer’s or organizer’s own model in a fresh conversation, unless it already tried that model at the same effort. Official review still requires both independent reports. Check the [operator’s settings guide](../../.claude/skills/do-math/operator/start.md#choose-capacity-and-models) before changing the models or their reasoning effort.

#### Compilation resources

The **Lean broker** schedules builds within memory and thread budgets. On a machine running several instances, [share a broker or divide the budgets](../../.claude/skills/do-math/reference/lean-broker.md). If an older installation uses a shared broker, choose a separate broker directory for new runs. Allow for the extra load during initialization, which uses a temporary broker of its own. On Windows, the system’s commit limit can delay compilation even when physical memory is available.

### Set the command paths

Set these variables in every PowerShell session you use for the run. For the manual example, run this block from the repository root.

**For an existing instance**, substitute its absolute path and the [matching installation](../../.claude/skills/do-math/operator/recovery.md#recover-an-earlier-installation) before running the block. A run started through Codex may use `.agents/skills/do-math`. Check `root.md` and `instance.json` to make sure you have the right instance.

```powershell
$skill = (Resolve-Path .claude/skills/do-math).Path
$runner = "$skill/runtime/runner.py"
$canon = "$skill/runtime/canon_tool.py"
$instance = 'C:/research/odd-sum'
```

If you’re returning to a run, you can now [pause dispatch](#pause-or-end-a-run) or [check the runner](#check-the-runner). If the instance has never run, [verify initialization](../../.claude/skills/do-math/operator/start.md#if-initialization-fails-or-is-interrupted) before [confirming the root](#confirm-the-root).

### Create the instance

For a new run, the destination must not exist. Use a path outside other repositories or check that the enclosing repository ignores it. Omitting `--settings` takes all defaults, including the literature server.

```powershell
python $runner init $instance --root C:/research-input/root.md --canon C:/research-input/canon --root-declaration OddSum.sum_eq_square --settings C:/research-input/settings.json
```

Allow compilation to finish. With Mathlib it may take minutes. On success, `init` exits with code 0. It has copied the files, written the full settings and structural index, and made the first Git commit. No research session has started.

Inspect the copied files and settings. Open `knowledge/frontier.md` to see the **frontier**, which shows what the proposed proofs of the root still need. The root should be open. If another declaration already proves or refutes it, check what the initial library establishes before launching.

**If initialization failed or was interrupted, don’t launch the runner.** Even a partial folder can contain `instance.json`. After a timeout or interruption, follow [the operator’s initialization procedure](../../.claude/skills/do-math/operator/start.md#initialize-and-inspect-the-result) to check whether `init` finished and whether a private broker or compilation process is still running. Leave the shared broker running.

If initialization did not complete, read the error and correct the cause. Set `$instance` to a new path that does not exist and repeat the `init` command there.

### Confirm the root

Before launching research, compare the problem in words with the theorem Lean actually compiled. A reader who hasn’t seen the problem in words can help you spot assumptions missing from the Lean statement. Give the reader only the Lean files you compiled and the full name of the root theorem. Ask them to state the problem in words, including the objects, domains, assumptions and quantifiers, and to flag misleading names or comments. If the reading is incomplete or unavailable, note what went unchecked.

Check the statement yourself as well. Compare any independent reading with what you find.

1. Read `root.md` alongside the theorem in `canon/lean/` and follow every definition it uses.
2. In `canon/index.json`, find `entries` and the full declaration name, here `OddSum.sum_eq_square`. Read its `statement` as Lean prints it after interpreting the source. Check types, bounds, implicit conversions and quantifier order.
3. Compare each checked value and case with the original material. Look for omitted cases and hypotheses that make the claim vacuous.

Resolve discrepancies before launch, including apparent mistakes by the reader. If the proposition or its meaning needs correction, revise the preparation files and create a fresh instance. This applies even if you discover the mistake after launch. The later root check compares versions of the statement. It cannot tell whether you meant something else.

### Launch after confirmation

Confirm the exact proposition and decide whether you authorize [unattended access and account use](#before-you-authorize-a-run). Neither `start` nor `run` will ask. Before starting the runner, decide what the first researchers must receive.

* For a condition that must apply from the first session, [supply a standing input](#standing-conditions-and-live-messages) and check the saved text.
* To have existing work reviewed before new investigations begin, [submit an ordered intake](../../.claude/skills/do-math/operator/contributions.md#bring-in-a-development-in-order). An **intake** sends the parts of a submission to peers in the order you choose. Save the request path the command returns.

**If the runner must accept a request before research begins, pause launches now.** For example, the runner checks the files for an intake when it collects the request. It can refuse them and start research in the same pass. Before using either `start` or `run`, run these commands and check that the second shows `stopped: true`.

```powershell
python $runner stop $instance
python $runner status $instance
```

With the stop in place, the runner can collect requests without launching sessions. After startup, [check the outcome of each prerequisite request](#if-you-started-under-a-stop) before lifting the stop.

To launch the runner in the background and check its status, run the following commands.

```powershell
python $runner start $instance
python $runner status $instance
```

Keep the value of `$skill` for future visits. Save the instance path, process ID (PID) and log paths returned by `start`. Match the PID to `runner/process.json` and look for the start record in the stdout log. Check the stderr log for errors and read `runner_alive`, the current sessions and any waits in `status`.

The detached runner can outlive the terminal. If your shell times out, check those records before repeating `start`. Only one runner can operate an instance at a time.

For foreground operation, use `run` in place of `start`. Leave that shell open and use [another shell](#set-the-command-paths) for status and controls.

If a configured server matters to the work, [check for successful calls](../../.claude/skills/do-math/operator/start.md#launch-and-hand-over) once a session has started. A successful runner launch does not establish that sessions can use the server.

#### If you started under a stop

The start record can appear before the runner has [collected a request](#requests-the-runner-processes). Check each prerequisite while launches are paused. The runner can publish questions or descriptions under a stop. If the request needs a researcher to act, the runner can assign the job, but the session can’t start until you lift the stop.

For an intake, first check whether the runner accepted the **request**.

1. In `status`, look for the request filename including `.json` in `state.seen_requests`. If it is absent, check `runner_alive`. If the runner has exited, [restart it under the stop](#restart-after-an-interruption). Recheck status for the filename before considering another submission.
2. Once the filename appears, look for the same filename under `request` in `intake.intakes`. If `intake` is null or no entry matches, the runner refused the request. Check `state.last_error`, correct the cause and submit the corrected intake. Repeat these checks under the stop.
3. Check that the matching entry lists the right parts in order, that its `ended_at` is null and that `intake.held` is true.

Once the runner has accepted the intake and you’ve verified any other prerequisites, lift the stop with the [control](#pause-or-end-a-run) that fits your goal.

* **Processing every part is enough.** Use `python $runner resume $instance`. Peers and reviewers can start. The intake itself holds back attempts, explorations and formalizers until processing ends. Research can then begin even if review excluded every part.
* **Specific results must enter the canon first.** Use `python $runner drain $instance`. Peers and reviewers can start, and fresh research stays on hold even after the intake ends. This gives you time to verify publication. A part can be marked `done` without publishing anything.

To verify publication, follow each part through its **pipelines**. A pipeline tracks a contribution through peer work, review and possible publication. Repairs and reconciliation can create further pipelines.

In `status`, the keys of each part’s `pipelines` object are pipeline IDs. The values give their current stages. Look up each ID in `state.pipelines`. The pipeline’s `record` field gives the published change ID or is null if nothing was published. For each change, [check what entered the canon](../../.claude/skills/do-math/operator/results.md#trace-a-change-and-any-later-correction) in `knowledge/changes/<change-ID>/applied.json`.

If you chose to drain, keep the drain in force while any prerequisite is missing. Once the required results are in place, use `resume` to allow fresh research.

Recheck `status` after each control. If the runner has exited and work should continue, use `start` on the same instance.

## Check the runner

Use `status` to see what the runner is doing and to check the effect of each action. In a fresh PowerShell session, [set the path variables](#set-the-command-paths) for your run first.

```powershell
python $runner status $instance
```

A successful query can describe a runner that has already exited. Check the process, outstanding work and mathematical result separately. The runner can finish winding down with the problem still open, or keep working after a formal solution.

If you’re taking over a run, [see how the six roles work together](../../README.md#how-the-research-is-organized). The runner assigns work as jobs. A single job can span several conversations if a new session takes over an unfinished task.

The fields can reflect different moments. If the answers disagree during a transition, check again. For long output, save the JSON privately outside the instance and open it in a JSON viewer. It can contain local paths and user material.

| Question | What to inspect |
|---|---|
| Is the process alive? | Check `runner_alive`. The last frontier and even the PID file survive a crash. |
| Is work still due? | `finished` records the runner’s last decision. Check for later requests, active `state.sessions`, pending `state.jobs`, `state.publication`, `state.publish_queue` and any ordered submission under `intake`. |
| Is dispatch on hold? | Check `stopped` and `draining` for the [controls you set](#pause-or-end-a-run). The `research_paused` list identifies pending peer and review jobs that delay fresh attempts and explorations. |
| Why is a task waiting? | `blocks` shows provider and model limits. `lean` shows compile queues and the broker. Inspect `state.last_error`, its time and the current logs before acting on an old failure. |
| Has the problem been solved? | Read `root_state` and [check the evidence](#check-a-formal-result). `finished` can be true after a drain with no solution. |
| What has it cost? | Read `usage.gaps` alongside `usage.cost_usd` and the provider-specific token counts. |

Check for [notices from researchers](../../.claude/skills/do-math/reference/operations.md#check-what-researchers-reported-to-you) too. A notice can flag a discrepancy with the intended problem. The published change log can omit a warning attached to an excluded candidate.

### Understand a wait

First check the [controls](#pause-or-end-a-run) and the available capacity. The `board` in `status` shows investigations under way, including those waiting for another session or for publication. Look in `state.sessions` to see which sessions are actually running.

A slot can look free while a job waits to retry. Check `not_before` and `last_error` for pending jobs in `state.jobs`. If the job is ready apart from the delay, the runner can reserve its slot ahead of lower-priority work.

* A stop blocks new sessions and the next turn of an existing conversation. A drain alone allows new sessions to continue existing tasks.
* An open intake blocks new producer sessions, even to take over an existing task. Current conversations can continue.
* A peer or reviewer waiting to start can delay fresh attempts and explorations even if only that job is waiting for a model. Look up each ID in `research_paused` under `state.jobs`. This pause alone allows other work, including continuations, to proceed.

A producer can submit a finished part while continuing the investigation. Each accepted submission goes through its own **pipeline** of peer work, review and possible publication. The peer for the whole investigation waits for those submissions and any follow-up work, including repairs and reconciliation of conflicting changes.

To check whether a peer is waiting for submissions, look in `deferred_peers` for an entry whose `job` field matches the peer’s job ID in `research_paused`. If you find one, follow the pipeline IDs in its `awaits` list to `state.pipelines`. While waiting for those pipelines to finish, the peer uses no slot but still delays fresh attempts and explorations.

#### Is a question available?

Check `questions.free` for open questions available to an explorer. A question must be unoccupied, and no live session may hold a temporary **lease** on it or be waiting for one. A lease gives an explorer a turn to take the question. In `status`, a leased question with no occupant appears in neither `questions.occupied` nor `questions.free`.

Once taken, the question normally stays occupied until the runner publishes the contribution or review excludes the candidate. See [what releases a question](../../README.md#following-a-question) when only part of a proposal is published.

Before creating a new exploration job, the runner checks that the free questions outnumber the explorers still choosing one (`questions.choosing`). This check and the `status` display both use the full board. After a failed launch, a question can still appear in `questions.occupied` if the board retains the earlier assignment.

When deciding whether to retry an exploration from scratch, the runner recalculates availability. It excludes the job being retried and all other pending explorations that would also start from scratch. Those jobs count neither as holders nor as explorers still choosing a question. A question held only by those jobs may therefore be available for the retry. A task waiting for a successor keeps its question. See [the recovery guide](../../.claude/skills/do-math/operator/recovery.md#why-no-new-session-has-started) for other reasons a launch can wait.

#### Are attempts or models on hold?

If a researcher reports at the end of an attempt that every worthwhile route would duplicate work already under way, check `attempt_dispatch` for a pause. A change in the work can prompt a fresh assessment.

For a model or account limit, check `blocks`. A provider limit can block several models, while a refusal specific to one model can leave alternatives available.

Use [`reconsider-attempts`](#requests-the-runner-processes) to request a fresh assessment of the available work. Use [`unblock`](#requests-the-runner-processes) once an account can run sessions again. An optional [account rotation service](../../services/claude-rotate/README.md) can request an unblock after changing the Claude login.

### Interpret usage

`usage.cost_usd` adds up the cost estimates the clients supplied. A zero can mean that no price was reported. Check the counts in [`usage.gaps`](../../.claude/skills/do-math/operator/results.md#account-for-missing-information) for sessions awaiting collection, missing or partial reports, unreadable entries and work without a price. Even if every count is zero, some calls may have left no record.

Compare token counts by provider. Codex includes cached input in input tokens and reports no price. Claude counts cache reads separately.

The total includes reported sessions, separately launched examinations and sub-reviews, searches and tests of the library’s index descriptions. The breakdowns by provider, model, role, purpose and work give different views of the same total. Don’t add the search subtotal or count native subagents again when their parent already reported them.

The total excludes paper and package sessions as well as searches and description tests that use a separate `--out` folder.

### Settings and recovery

#### Change settings

For ordinary changes after creation, edit the instance’s `settings.json`. Running sessions retain their launch instructions. A live runner reloads valid changes and keeps its last valid settings if it rejects an edit. Check `state.settings_error` and `lean.config_error`.

Correct invalid settings before relying on results. The `status` command and canon views read the file as it stands. They can fail or use a different list of allowed axioms from the one the runner retained. If `status` fails, look for `settings_error` in `runner/state.json`, correct the settings and repeat `status` to check both runner and broker.

Changing the allowed axioms can change which proofs qualify as formal. Changing acceptance settings leaves earlier verdicts in place.

#### Restart after an interruption

After a crash or reboot, check `runner_alive` in `status` and read the latest logs. If the runner exited, check whether it finished normally or failed. Correct persistent problems before restarting. No service restarts the runner automatically.

A restart can release pending work. Check that you still have permission to run it unattended. If new sessions and turns should wait, issue `stop` and verify `stopped` first. To restart, use `start` on the same instance and [verify the new PID, logs and status](../../.claude/skills/do-math/operator/recovery.md#restart-the-runner). Check what happened to surviving sessions and unfinished publications.

The process managing a conversation, called its **host**, can survive the runner and continue that conversation. An interrupted investigation with retained work normally continues in a fresh session of the same role. A finished investigation can go to a peer. The runner can also retry an empty launch or recover a prepared candidate.

Follow [Recovery](../../.claude/skills/do-math/operator/recovery.md) before intervening in an interrupted review, a failed publication or a change of installation.

If you need to rebuild the generated research views, run `python $runner render $instance` only while the runner is down.

#### Prepare for maintenance

If disk space is running low, preview cleanup with `python $runner cleanup $instance --dry-run`. Read `conditions` and `removable`. Actual `cleanup` deletes files and can restart the broker. Preserve locks and runner state.

Before cleanup, `restart-broker` or a change to Lean or its libraries, follow the [maintenance procedure](../../.claude/skills/do-math/operator/recovery.md#prepare-for-cleanup-or-a-change-of-lean) for each affected instance.

1. Stop dispatch and let current turns finish. A session waiting for its next turn can stay paused. Keep dispatch stopped throughout maintenance.
2. Wait for queued and active publications, builds and compiles to finish. Check recent Lean build requests by ID and watch for uncollected requests that could start a publication.
3. Run the cleanup preview again and check that `conditions` is empty. If the broker is running, verify `lean.state_request_answered` in `status` before relying on an empty queue. Save any build results and logs you still need outside the instance before cleanup.

#### Which builds still apply after Lean or a library changes?

After changing Lean or a library, give `lean.cache_epoch` a fresh value before `restart-broker`. This prevents the broker from reusing modules cached under the previous epoch. [Build the canon](../../.claude/skills/do-math/operator/recovery.md#changing-lean) to check compatibility before restoring dispatch. That build leaves the structural index in `canon/index.json` unchanged.

A session can still reuse a build saved before maintenance. A peer or organizer checks a proposed change with `prepare`, and a reviewer checks the peer’s candidate with `verify`. Repeating either check on the same candidate can return the saved build without asking the broker to compile again.

To identify the environment used, [look up the saved build ID](../../.claude/skills/do-math/operator/recovery.md#changing-lean) and follow any `duplicate_of` to the original build. Once `lean.state_request_answered` is true in `status`, compare the build’s `environment_key` with `lean.environment_key`. Check the Lean version separately. Even matching keys can miss a change to a library in place. Report what you could verify in the new environment and where evidence is missing.

## Pause or end a run

Use `stop` to pause new sessions and turns, `drain` to finish outstanding work or `resume` to allow fresh research again. To shut down the processes before the work finishes, follow [the shutdown procedure](#if-you-must-interrupt-immediately).

The flags in `status` show which controls you set. They persist across restarts. The runner checks them before dispatch, so a launch already under way can finish.

**Before lifting a stop, check which sessions are waiting for another turn.** Each session has its own host process. A surviving host can resume the conversation as soon as you issue `drain` or `resume`, even if the runner is down. Neither command starts a runner.

| Run one command | What happens | How to check |
|---|---|---|
| `python $runner stop $instance` | Current turns can finish. The runner can still collect requests and publish queued changes. New sessions, including peers and reviewers, wait. | Look for `stopped: true`. A session waiting for its next turn can still show as running with `end_check.status` set to `waiting_dispatch`. |
| `python $runner drain $instance` | The command lifts any stop and holds back fresh attempts, explorations and formalizations. New sessions can take over ongoing tasks. Submissions, reviews, repairs, reconciliation and any organization already due can proceed. | Check for `draining: true` and `stopped: false`. Wait for `finished: true` and check that the runner exits. Read `root_state` separately. |
| `python $runner resume $instance` | Clears **both** stop and drain, allowing normal dispatch. | Check that both flags are false. If the runner has exited, also use `start` to restart it. |

The runner must be alive to collect and publish the work. If it’s down and you want to finish outstanding work without starting fresh research, set `drain` before using `start`. A drain has no time limit. It can finish with the root open and fresh research jobs still pending in `state.jobs`. A job with `task.continues` would carry on existing work and still counts toward completion. An open intake can delay even those continuations.

If you interrupt a drain with `stop`, **both flags stay true**. Issue `drain` again to continue winding down.

After a completed drain, clearing the flags leaves the last `finished` value in place. If you’ve since sent a request, [follow it through collection and processing](#requests-the-runner-processes). An earlier `finished: true` tells you nothing about that request.

### If you must interrupt immediately

Ending the runner alone can leave session hosts and the Lean broker running. First decide whether you want to preserve waiting conversations. Cancelling a session can send unfinished work to a peer. Follow the [operating procedure](../../.claude/skills/do-math/reference/operations.md#end-the-processes-of-this-run) and verify each stage before proceeding.

1. **Pause launches.** Issue `stop` and verify `stopped`. Identify active sessions in `state.sessions`. If the runner has died with work outstanding, follow [Recovery](../../.claude/skills/do-math/operator/recovery.md) to restore collection under the stop. Let current turns finish where possible. To preserve waiting conversations, leave dispatch paused with the runner and hosts alive and end the procedure here.
2. **For a full shutdown, cancel the remaining sessions**, including those waiting for another turn. Check the role and task, set `$id` to the session ID and run `python $runner kill-session $instance $id`. Verify the target in the `terminated` response and check that the host exits. Repeat for each session. The runner normally sends a producer’s retained work to a peer. It can retry an empty job or replace a cancelled peer, reviewer or organizer.
3. **Wait for the runner to collect the results.** Verify that no session is starting, running or publishing and no publication is active or queued. Check for surviving computations, active `lean.builds` and queued or running compiles. If work remains and you can’t tell why, follow [Recovery](../../.claude/skills/do-math/operator/recovery.md) before proceeding.
4. **End the runner if it’s still alive.** If `runner_alive` is true, match both `process.pid` and `process.birth` in `runner/process.json` to the live process. End only that runner. On Windows use `Stop-Process -Id` with the verified ID. Recheck `runner_alive`. Never target all Python processes or rely on an old PID.
5. **Check the broker.** Read `lean.broker_alive` and `lean.broker` in a fresh status report. Leave a shared broker running when `lean.broker.shared` is present. For a live private broker, verify `lean.state_request_answered` before relying on the lists of work. If it’s false, [investigate the broker](../../.claude/skills/do-math/reference/lean-broker.md). Once builds have ended and `lean.queued` and `lean.running` are empty, verify the identity of `lean.broker.process.pid` before ending that process. Confirm exit and check for surviving compiles.

When you’re ready to continue, use `resume` to allow fresh research or `drain` to process outstanding work only. Then use `start` if the runner is down.

## Give the researchers new information

Use a standing input to reach future sessions and a message to reach one current conversation. To have the runner assign work or publish material, [send a request and follow it to its outcome](#requests-the-runner-processes).

### Standing conditions and live messages

Use a standing input for a condition that should reach every future research session, including peers and reviewers. Write it in English in a nonempty UTF-8 file. If you’re acting for someone else, distinguish their words or a translation from your own explanation. Preserve qualifications and make clear which suggestions are optional. Substitute your file path in this command.

```powershell
python $runner input $instance --file C:/research-input/conditions.md
```

Check the returned `input` path and contents under `control/inputs/`. A new research session receives the files in filename order in its `pack.md`. Check the order if one file corrects another. Later conditions take precedence on the same matter. A condition cannot change the root or enforce a spending limit.

#### Reach researchers already working

An existing conversation keeps the inputs it received at launch. If a condition should reach both current and future researchers, save the standing input first. Then check `state.sessions` for affected sessions, including any still starting. Compare `user_inputs` in each session’s `input.json` with the text in its `pack.md`. Send the condition to running sessions that missed it. Check again for launches in progress, since a session can receive its pack before it appears in `status`.

For an instruction meant for just one current session, send only a message.

[Find the current recipient](../../.claude/skills/do-math/reference/operations.md#find-the-current-session) in `state.jobs` by role and task. The board can name a producer whose work has since passed to a peer or reviewer. Check the job’s `session` ID in `state.sessions`. Once the session says `publishing`, the conversation has ended even if the job still says `running`. For a running session, set `$id` to its ID and include the context and relevant evidence in the message file.

```powershell
python $runner message $instance $id --file C:/research-input/message.md
```

The returned `message` path confirms that the message is queued. A session can pick it up after a tool call or batch, or end without another call. Look under `sessions/<id>/messages/delivered/` to see whether the session picked up the file.

Even a complete file there can correspond to a shortened notification. If the command reported `shortened`, Claude may have received only the beginning and a path to the file. Send any missing instructions in shorter messages, making the order clear. Check the subsequent work to see how the researcher applied them. Messages affect the remaining work in that conversation. They don’t automatically reach a successor or reopen completed work.

If an examiner or sub-reviewer also needs the change, tell the researcher who requested the examination or review. Check [what reached each reader](../../.claude/skills/do-math/operator/contributions.md#check-how-far-the-condition-reached). Sending a message to the researcher alone won’t update a separate briefing.

#### Change or lift a condition

To amend a condition, name the earlier input in a new one and say what changes. When lifting a condition, preserve the original and record the withdrawal if an existing judgment or another input depends on it. Otherwise the [instructions for contributions](../../.claude/skills/do-math/operator/contributions.md) explain how to move the whole file out of the active set and record the change. Notify affected running sessions too.

### Requests the runner processes

The commands below ask the runner to assign work, publish material or change how it schedules sessions. Use `python $runner COMMAND $instance OPTIONS`, replacing the capitalized words. A successful command writes a request under `control/requests/`. You still need to check whether the runner accepted it and what happened next.

If the first investigations must wait for an intake, [set the stop before starting the runner](#launch-after-confirmation). The request alone cannot hold back research.

1. Save the returned `request` path. If your shell times out, check the directory and status before trying again. Repeating a command can create a second request.
2. A live runner collects requests even during a stop. If it has exited, use `start` on the same instance. Decide first what else should be allowed to launch. For example, to process a review without starting fresh research if the problem reopens, set `drain` before restarting.
3. Look for the filename including `.json` in `state.seen_requests`. This list includes refusals. Check `state.last_error` promptly because a newer error can replace it. Follow the request to the outcome below. A publication can still be waiting in the queue.

For `questions`, `describe`, `submit` and `intake`, read [Contributions](../../.claude/skills/do-math/operator/contributions.md) before preparing the files. It explains their formats and how to check and track them.

| Command | Options and consequences |
|---|---|
| `reconsider-attempts` | No options. The runner can try one fresh attempt at a time to reassess the available work. Check `attempt_dispatch` and the board. Another report that all worthwhile work would duplicate existing efforts can pause attempts again. |
| `unblock` | Once the account can run sessions again, give `--provider codex` or `--provider claude`. Check `blocks` to see which usage and credit blocks disappeared. The command leaves other waits in force and cannot increase your account allowance. |
| `review` | Give at least one `--element NAME` or `--concern ID`. You can repeat either option. The optional `--reason TEXT` tells the reviewer what to investigate. A comprehensive review checks the specified work and traces how other proofs use it. You can request a first review of a proof in the initial library even if no one has raised a concern. |
| `organize` | Ask the organizer to study the investigation as a whole and update the account of the problem. |
| `questions` | Use `--file FILE` to publish questions from JSON directly, without peer work or review. Give explorers a subject to understand and explain why it matters. Check the wording on the frontier. You can’t withdraw a published question or count on an explorer taking it up. |
| `describe` | Use `--folder DIR --reason TEXT` to publish index descriptions directly. Test them first. The command doesn’t check your test results. For `--revision N`, use the publication number shown by `index` when you read the material. Check the published descriptions for omissions. |
| `submit` | Use `--folder DIR --reason TEXT` to copy a report and supporting files for a peer. Later edits to your originals won’t reach the peer. Follow the submission through review to see what entered the library. |
| `intake` | Give `--folder DIR` once per part in dependency order and `--reason TEXT` once for the submission. Parts go to peers in sequence. While `intake.held` is true, no new producer session can start, even to take over an earlier task. Existing conversations can continue across turns. |

For `review` and `organize`, find the job in `state.jobs` under `operator:` followed by the request filename **without** `.json`. After publication, use its `record` to find the assessment in `knowledge/reviews/` or the organizer’s decision in `knowledge/organizations/`.

#### Check or withdraw an intake

The runner can send the next part to a peer even if review excluded the preceding part. Check the status of each part under `intake` and what the runner published.

If you’re replacing parts and research must wait throughout, set and verify `stop` before withdrawing anything. This pauses all new sessions and further turns. The runner can still assign a part to a peer who will start later.

If other sessions must keep starting or resuming, [check the options for replacing parts](../../.claude/skills/do-math/operator/contributions.md#withdraw-unassigned-parts) before you act. Submitting a replacement first risks duplicate assignments. Even if you see `intake.held` later, research may have started between intakes.

To withdraw parts still marked `waiting`, use `python $runner intake $instance --withdraw REQUEST`. Replace `REQUEST` with the original intake request filename including `.json`. Supply no other options. Trace the withdrawal’s own request, then check the original intake for parts marked `withdrawn`. A part marked `in_progress` continues even if its peer has yet to launch.

If you withdrew first, replace only the parts marked `withdrawn`. If you submitted a replacement first, compare both sets of assignments and address any overlap. When replacing parts under a stop, verify that the runner accepted the replacement before [lifting the stop](#if-you-started-under-a-stop).

## Read the research

To see how far the research has come, start with the proposed proofs, the latest account of the problem and recent publications. Then follow individual arguments back to their premises and reviews. The commands below use [the path variables](#set-the-command-paths) from the manual example. Substitute your own declaration names.

```powershell
python $canon frontier $instance
python $canon question $instance q0 --history
python $canon log $instance --last 10 --full
```

The **frontier** traces proposed proofs from the root to the statements that still need work. You can also read `knowledge/frontier.md`. A branch closes when the statement or its negation is settled. An accepted written argument on settled premises can do this while the Lean proof is still unfinished. See [how to read verdicts and conflicts](../../README.md#reading-the-verdicts).

The question `q0` concerns the whole problem. The `question` command shows what prompted a question and the current account, if available. Use `--history` for earlier accounts. For `q0`, read the organizer’s account alongside newer changes in the log. The runner counts `q0` as resolved while the root or its negation is formally settled.

An exploration can end while its question remains open. For a narrower question marked resolved, read the answer the reviewer accepted. A later finding can reopen the question. A change to a proof’s verdict alone leaves the resolution in place, so check whether the evidence still supports the answer.

### Find a statement and its proofs

The same statement can have proofs under several Lean names. Start with the original declaration to find the alternatives. For the odd-sum example, the commands below show the library index, the declarations that refer to the sum, the theorem’s full record and its Lean source.

```powershell
python $canon index $instance
python $canon list $instance --about OddSum.oddSum
python $canon view $instance OddSum.sum_eq_square --full
python $canon view $instance OddSum.sum_eq_square --part source
```

Use `index` with a folder or module name to browse the library. For a definition, `list --about` finds indexed declarations that refer to it directly, whether in the statement or the body.

In `view`, compare `statement`, which summarizes all the proofs, with `this proof`, which describes the selected declaration. Look under `proofs` for alternatives. Run `view` for each relevant name and read the verdict, reason and later findings. Use `--full` to read the record and approaches under that name, `--part source` for the Lean text and `--part history` for earlier material. If you opened a separate proof, check the original declaration on the `statement` line for approaches filed there.

On the `rests on` line, each name identifies the declaration the proof actually uses. The status beside it summarizes the premise **across all its proofs**. A formal proof may be under a different name. Follow the name on the line to see whether that particular declaration contains a complete proof.

To trace proof dependencies recursively, give `--uses` the name of the declaration containing the proof. For example, `python $canon list $instance --uses OddSum.sum_eq_square --deep` can return nothing while the original declaration ends in `sorry`. If a separate proof settles the statement, repeat the command with that proof’s name.

#### Search by meaning

If you haven’t located the mathematics you need, you can [search the canon by meaning](../../.claude/skills/do-math/operator/results.md#search-by-meaning). This sends your question and parts of the research to AI readers. A search can use your model accounts even while research is paused.

Phrase your question using the canon’s mathematical terms, names and formulations wherever you can. Explain in plain language what you need and what you can assume. Include the Lean statement and full names of relevant definitions when you know them. If the terms are unfamiliar, start by describing the objects and how they relate. Use the terms you find to refine later questions.

Read each answer in full and check what the search covered. Even a successful command can report unread material. Follow the leads to their sources, including results expressed in different terms. Read the account of `q0` and the change log separately. The search omits both.

### Match the argument to its review

Read the `proof version` in the full view alongside the argument. Version 0 refers to the declaration at initialization. A higher number identifies the publication that installed the proof under that name. A replacement gets a new version even if only the written argument changed.

After reading the source separately, check the full view again. If the version changed, compare the arguments before attributing a verdict to either. Even if the proof version stayed the same, a new publication could have changed the verdict. If `view` reports a publication in progress, repeat the command after it finishes.

A reviewer can withdraw or restore confirmation of a proof. The runner applies that decision only to the version the reviewer identified. For a proposed proof, the decision takes effect only if the runner installs the proof in the same publication. A finding marked `about an earlier proof` or `about an uninstalled proposal` can still identify a defect worth checking. [Trace the finding](../../.claude/skills/do-math/operator/results.md#check-which-proof-a-finding-affects) and check the current verdict.

A full log entry can describe more than the runner installed. Researchers can contact one another about overlapping work, but another change can arrive after their last check or while publication is queued.

In `knowledge/changes/<change-ID>/applied.json`, check what entered the canon and what the runner withheld. Even a published account of a resolved question can credit a replacement that never entered the library. [Trace the change](../../.claude/skills/do-math/operator/results.md#trace-a-change-and-any-later-correction) through any subsequent reconciliation and check what evidence now supports the answer.

### Check a formal result

Read `root_state` in `status` alongside the [proof and review criteria](../../README.md#what-counts-as-established). A formal result concerns the proposition in Lean. Before reporting a solution, identify the proof, check the comparison with the original proposition and inspect the sources.

| Root state | What the runner has established |
|---|---|
| `unresolved` | Neither side is settled. A view can already say “proved” or “disproved” if a correct proof still awaits improvement. |
| `informal_proved`, `informal_refuted` | An accepted argument settles the root or its negation. No settling proof in that direction meets all formal requirements yet. |
| `formal_proved`, `formal_refuted` | A settling proof of the root or its negation is complete in Lean and depends only on allowed axioms. Name the direction when reporting the result. |
| `contested` | Opposing arguments would both settle their statements. Neither side can support further settlements while the conflict stands. |

A declaration’s view can flag conflicting arguments before both are accepted. Read the verdicts on both sides even if `root_state` still records a settlement.

#### Identify the proof

Run `python $canon question $instance q0`. The saved list of formal settling declarations is under `questions.q0.root_settlement.proofs` in `knowledge/state.json`. For a refutation, look for the proof of the negation. Check the named declaration with `view` and compare the statement, source, premises and reported axioms.

One proof must both settle the claim and meet the Lean requirements. An accepted written proof and a separate complete Lean proof held for improvement do not meet that test together. A proof that calls an unfinished declaration can inherit `sorryAx` even when the lemma has a formal proof elsewhere.

#### Compare the root with the first commit

The `root_check` field in `status` starts as `null`. Once the runner sees formal settlement, it compares the root’s indexed statement and the declarations behind it with the first commit, including the source hashes of definitions. It also compares the original local modules the root imported, directly or indirectly, with their files in that commit. Even for a refutation, the comparison concerns the original proposition.

Match `proof` to a current settling declaration and `revision` to the structural revision in `canon/index.json`. Check `compared_with_commit` and `at`. The runner can reuse a check for that proof and structural revision and can retain an earlier check after settlement lapses. If the comparison is missing or stale, say so and recheck after a runner pass.

* For `changed`, report the differences. The runner requests a comprehensive review of the settling proof for a new set of differences. Use `root_check.review_request` when present to [trace the review](#requests-the-runner-processes). Identical differences need not trigger a second request. The state alone does not resolve a discrepancy.
* For `unchanged`, report the scope of the comparison. It recompiles nothing and can miss edits outside the locked modules, helpers absent from the index and changes in the interpretation of identical source under a different environment. It cannot tell you whether the original statement matched your intent.

#### Inspect the Lean sources and build evidence

Search the Lean sources under `canon/lean/` for disabled kernel checks and code run during compilation. Follow the [source inspection procedure](../../.claude/skills/do-math/operator/results.md#inspect-the-lean-sources) and report what you found or could not check. A clean search cannot certify that the kernel checked every declaration. The axiom list alone cannot show whether a program bypassed that check.

If the Lean environment changed, [trace the build the reviewer used](#which-builds-still-apply-after-lean-or-a-library-changes). Look for the build ID in the change’s `verify.json` and follow any `duplicate_of` in the [broker result](../../.claude/skills/do-math/reference/lean-broker.md#find-the-build-and-the-module-it-needs). Even a matching environment key cannot rule out a change to libraries in place. Say which environment you could verify and whether cleanup has removed evidence.

#### Check whether the run has ended

Formal settlement stops fresh attempts and explorations. Ongoing tasks and publication continue, and eligible formalizations can still start. A later review can withdraw support and reopen the problem. [Check the runner](#check-the-runner) for outstanding work and the latest `finished` value.

### Draw a dependency map

The map shows how proposed proofs fit together and which definitions they use. You can draw it during a run with Python alone. Choose an output folder outside the instance. The command writes or replaces `dependency_map.html`, `dependency_map.svg` and `dependency_map.json` there.

```powershell
python "$skill/runtime/depmap.py" $instance --out C:/research-output/odd-sum-map
```

Open the HTML file locally to explore the map. The SVG is a static drawing. Keep the JSON file to redraw the map later.

Each card represents a statement, a definition or a separate proof. The viewer’s search box matches text on this map only. Try part of a Lean name or label. If those don’t match, the viewer also checks descriptions and module names.

Select the root to highlight all paths leading into or out of it. Select the card again to highlight only the links touching it. To follow a proposed argument, trace the incoming arrows back one card at a time. Check what each arrow means. Both views can include unfinished work and proofs still awaiting acceptance.

* Thin arrows point to the card that uses or mentions a result or definition. Even when a proof calls an alternative declaration of a lemma, the arrow starts at the lemma’s statement card. Check `rests on` and the source in `view` for the exact name.
* A heavy purple arrow leads from a separate proof to its statement. Check that proof’s own verdict.
* A heavy red dashed arrow leads from a negation to the root. Check the proof and the recorded root state separately.

#### Which results appear?

By default the map traces every proposed proof of the root. For each statement it reaches, it follows all the proofs of that statement too. It also follows references in statements and definitions. A link can therefore lead to work outside the argument you’re checking.

If a recorded negation of the root has an accepted proof on settled premises, the map traces the negation in the same way. That proof can appear even when a conflict prevents settlement on either side. A disproof still awaiting acceptance may be absent.

The root and any such negation always have cards. Other statements and definitions normally get cards when their records say `weight: unit`. Alternative proofs of a displayed statement get separate cards.

The map groups intermediate steps on links between cards. If a statement is folded into a link, its alternative proofs stay with it even if their own records say `unit`. A link can include steps from different routes. Steps outside these links can disappear from the drawing.

Use `--all` to include statements and definitions marked as units even when they’re unrelated to the root. For a complete list of indexed declarations, including steps absent from the map, use `python $canon list $instance`.

#### Which version are you reading?

To check whether the map is current, compare the publication sequence reported by the map command with the revision shown by `python $canon index $instance`. A higher number in the index listing means newer publications are available.

In saved maps, `sequence` in `dependency_map.json` and “revision” in `dependency_map.svg` give the publication number. In both `dependency_map.json` and `canon/index.json`, the field `revision` identifies the last update to the structural index. A review can change a verdict without changing that index.

A statement card can summarize several proofs. In the JSON, `settled` and `formal` can both be true because one proof settles the claim and a different proof is complete in Lean. Check `proof_settled` and `proof_formal` on the same declaration and check whether a conflict excludes the statement. Older maps can lack these details.

The map omits individual proof versions. Check the full declaration view before attributing a finding to a proof. If a publication overlapped the drawing, check the current records and draw again.

To redraw a saved map without the instance, give the path to `dependency_map.json` in place of `$instance` and omit `--all`. Redrawing keeps the original scope and evidence. It cannot recover proof details missing from older files.

## Produce a paper or package

After [checking the formal result](#check-a-formal-result), decide what you want readers to receive. A **paper** presents an argument for the root or its negation. A **package** includes a paper, a buildable Lean library for one selected proof and a history of the wider investigation. Packaging requires a formal proof that settles the root. You can go straight to [packaging](#package-a-proof) without producing a standalone paper first.

It’s usually best to wait until the runner finishes. Later changes to the canon can prevent you from resuming a paper. Packaging takes the research from the instance’s current Git commit and reads its settings separately. When you continue a package run, the command uses the saved commit and settings. Uncommitted work and later publications stay outside the package.

Both commands run additional unattended sessions and can fetch example papers from arXiv. Check that your authorization covers this additional access and account use. Before the first paper, including one inside a package, read and confirm the [paper method](../../.claude/skills/do-math/reference/paper-method.md). Neither command checks for this confirmation.

Production runs in the foreground and can take a long time. Use a shell that will stay open and save the output.

### Write a paper

For either formal outcome, preview the work with a new or empty output directory.

```powershell
$paper = "$skill/runtime/paper.py"
$out = 'C:/research-output/odd-sum-paper'
python $paper $instance --out $out --dry-run
```

This preview launches no sessions and downloads no papers. Check the element count, the next task, the input sizes and any missing or mismatched example papers.

#### Which proof would the paper use?

The default preview leaves out the proof’s name and whether it establishes or refutes the root. To see which proof the command would choose, [check the formal result](#check-a-formal-result) and run `python $canon question $instance q0`.

In the output for `q0`, look for the declarations that formally settle the root or its negation. The command lists them in order by name. The paper uses the original root declaration if it appears in that list. Otherwise it uses the first entry. For a refutation this is a proof of the negation. Check the chosen declaration with `view`.

To lead with another theorem, use `--main <declaration>`. A standalone paper can do this even if the proof settling the root doesn’t use that theorem. The paper still needs a formal proof settling the root or its negation.

For the separate theorem, compare `this proof` with `statement` in `view`. The command checks whether the named proof is accepted, rests on settled premises and is formal. A conflict can leave that proof eligible while excluding the statement from settlement. See [how to assess a separate theorem](../../.claude/skills/do-math/operator/paper.md#choose-the-main-result-and-format).

#### Start production

By default the paper has no author line, and up to four sessions can run at once. Planning, writing and repairs use `models[0]`. Readings and comparisons use `roles.review[0]` or, if the review list is absent, `models[0]`. Check both choices against the account use you authorized for the paper.

Decide on the [title page, main theorem and resources](../../.claude/skills/do-math/operator/paper.md#choose-the-main-result-and-format) before proceeding. The [paper procedure](../../.claude/skills/do-math/operator/paper.md) also covers drafts and retries. To proceed with the defaults, run `python $paper $instance --out $out`.

The canon can change between preview and production. Once the command records the `materials` event in the output folder’s `log.json`, check `state` for the direction and `settled_by` for the declaration it actually used.

If the command gathered materials during publication, it could have paired an earlier verdict with a later written proof. Compare the saved proof and verdict with the records at the research revision given in `materials.json`. If they don’t match that revision, preserve the output and start again in a new folder with consistent materials. If you can’t reconstruct the evidence, say what remains uncertain.

#### Check the outcome

Check the exit code and stderr against the **last** event in `log.json`, if present. An older `end` event can describe a previous pass. Before retrying, check the [paper procedure](../../.claude/skills/do-math/operator/paper.md). Even a request to typeset a manuscript can launch sessions to make repairs.

| Exit from ordinary paper production | What to do |
|---|---|
| 0 | Inspect the manuscript and PDF together with the checks. Completion can include skipped checks. |
| 1 | Read the error and fix the cause. For an interrupted run with `materials.json`, preview the continuation with `--resume --dry-run` on the same output before using `--resume`. A finished pass cannot be resumed that way. |
| 2 | If the command printed usage, fix the arguments. Otherwise inspect `open` in the `open_findings` end event. If machine checks or typesetting failed and remained unresolved in the original writing run, preserve the folder and start again elsewhere. For later passes or other findings, follow the paper procedure before retrying. |
| 3 | The manuscript is ready, but no TeX command was available to produce a PDF. Make `tectonic`, `latexmk` or `pdflatex` available and use the same output with `--typeset-only`. |

#### Read the manuscript and check reports

Read `paper.tex` alongside `correspondence.json`. Start with `main_result`. If `settled_by` names a separate declaration, check that both results have their own numbers in the paper and that the text explains how they relate.

For each numbered statement, check the linked declaration, the comparison verdict and any disagreement with the written record. Look for differences and statements marked `not compared`. Read the reasoning and check citations separately. A citation in the plan or bibliography alone can’t tell you how the paper uses a source.

For a completed pass (`complete`, `open_findings` or `no_tex`), read the `end` event. The `open` list identifies outstanding findings. The `kept` list explains why the writer retained disputed text.

To trace edits, read the `changed` lists in `repair` and `resolve` events. If the command reversed a repair to fix wide lines, `repair undone` lists the restored parts. A `resolve undone` event records a return to the earlier plan and manuscript.

For a repair limited to specific passages, a reader can check the individual edits in context. Look for a `changes` event. It identifies edits by part and line and records the reader’s judgment on each one. Was the edit sound? Did it address the finding? Match the numbers in `undone` to the `change` numbers in that event to see which edits the command selected for reversal. Check `paper.tex` to see which edits survived.

#### Identify skipped checks

Even when there are no open findings, a skipped comparison can leave a statement without a verdict. Look for `not_done` in the final event and in `correspondence.json`. Read `not-done.json` if present.

Check for `not done` events throughout `log.json` even if `not_done` is empty or absent. Compare each event’s `checks` list with the current results. A later check can clear a notice. If a statement stayed the same and a repeat comparison was skipped, an earlier verdict can still stand.

For a paper written from a draft, check the draft’s own `log.json` too. If a log is unavailable, say which part of the history you couldn’t check. See [the paper handover procedure](../../.claude/skills/do-math/operator/paper.md#read-and-hand-over-the-paper) for details.

### Package a proof

Verify `formal_proved` at the chosen commit. Check the [package procedure](../../.claude/skills/do-math/operator/package.md) before the first run. It covers TeX, PyYAML, Lean and Lake requirements, example papers, the locked modules and what the package may disclose.

Confirm the authors, contact details, license and exact scope of human review. These choices stay fixed if you resume the work. The defaults specify no authors, `CC-BY-4.0` and no human review.

The program lists every author as a responsible maintainer in `lean/formalization.yaml`. Check that the authors agree to take on that role. If someone compared the Lean statement with the original problem, recording `none` for human review can omit that work. Say which version they read and distinguish checking the statement from reviewing the proof.

The optional JSON configuration also sets `parallel`, the maximum number of concurrent sessions (default 8), and `tex`, the command to typeset the paper (a command array, or `null` for automatic selection).

Check both the writing and review models against the accounts authorized for packaging. Follow the [launch procedure](../../.claude/skills/do-math/operator/package.md#check-the-environment-and-launch) for the settings that apply to a new or continuing run.

Choose an unused package name consisting of lowercase letters, digits and hyphens, starting with a letter or digit. In the repository containing the skill, check both `solved/<name>/` and `.skill-workspace/finalize-<name>/`.

**Preserve any work you need before starting.** If the work folder contains `state.json`, the command can resume a previous run. A fresh run can delete a work folder without that file, including earlier reports.

For the odd-sum example, save the [package configuration](../../.claude/skills/do-math/operator/package.md#resolve-the-users-choices-before-starting) you confirmed in `C:/research-input/package.json`. If you confirmed all the defaults, omit `--config` and its path.

```powershell
python "$skill/runtime/finalize.py" $instance --name odd-sum --config C:/research-input/package.json
```

The command writes under the repository containing the skill. It does not commit, push or submit to a registry.

* On exit 0, inspect `solved/odd-sum/` and its entry in the repository README. An existing link for that package is not refreshed.
* On exit 1, read the refusal and correct the cause.
* On exit 2, fix the arguments if the command printed usage. If a stage stopped, verify that `.skill-workspace/finalize-odd-sum/report.md` belongs to this attempt and read its instructions.

Before [continuing a package run](../../.claude/skills/do-math/operator/package.md#continue-a-package-run), check the instance, name and commit under `run` in `state.json`. Preserve any manuscript you need. A retry can replace a failed manuscript. Repeat the same packaging command to continue. Only `parallel` and `tex` may change in the configuration. Omitting them restores their defaults.

#### Check what the package contains

The package presents one selected proof, possibly with a stronger main theorem. For a separate main theorem, [check the proof and the statement at selection](../../.claude/skills/do-math/operator/package.md#understand-what-reached-the-package). The theorem must contribute to the proof of the root. Check the derivation, since a dependency link can reflect a mention alone. An individual proof can qualify even when a conflict excluded its statement from settlement. If no matching view survives, say which judgments you could verify.

The history and archive cover the wider investigation at the commit identified in the packaging report. The dependency map traces the root in the library as frozen for the package. That copy starts at publication sequence zero, without the research review history. A complete Lean proof there can count as accepted without review. To find out what researchers actually reviewed, follow the timeline to the archived version of the argument.

Repeat the [source inspection](../../.claude/skills/do-math/operator/results.md#inspect-the-lean-sources) on the package’s own `lean/` tree. The proof may have changed during packaging. Check which statements were compared with `Challenge.lean` and what the final paper actually cites.

Read the packaged paper alongside `solved/odd-sum/paper/correspondence.json`. If you have access to `.skill-workspace/finalize-odd-sum/`, also read its `report.md`, `decisions.md` and top-level `log.json`. Check unresolved findings, source access and any corrections made after review.

If an independent AI reader inspected the proposed package, check the findings. That reader saw neither the research archive itself nor the final checksum list. The writer may also have revised the README since that reading.

Cleanup normally removes the work folder’s `paper/log.json` and `draft/log.json`. The package alone cannot tell you which rounds of checking were skipped. Report the skips you can identify and say where the history is incomplete.

Inspect the finished files and the archive for material that should stay private. Verify authorship, source relationships and registry requirements separately. A finished package can still need changes before submission.
