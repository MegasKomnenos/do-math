# Running do-math

You can [start through the skill](#start-through-the-skill) or [prepare an instance by hand](#start-by-hand). Both paths fix one proposition in words and in Lean before you authorize the research. The **instance** is the directory for that run. The proposition is its **root**. Use the do-math installation in this checkout for new instances. Keep earlier runs with their original installations.

If you already have an instance, [check its status](#check-the-runner), [pause or end the run](#pause-or-end-a-run), [send instructions](#give-the-researchers-new-information) or [read the research](#read-the-research). A formal result and a finished run are separate events.

## Before you authorize a run

The **runner** starts unattended AI conversations called sessions. They run under your account. Claude Code skips permission prompts and Codex has full access without approval prompts. Instructions tell sessions where to work, but the operating system does not confine them to the instance. They can read files, run commands and use web tools. Their providers receive the material they read. Consider what this account can access before you proceed.

**There is no overall time or spending limit.** By default the runner can use four sessions for the main problem. An organizer can start up to two concurrent subinstances, each with two additional slots for a narrower problem. Each allocation of slots is a separate pool. Advisory examinations and independent sub-reviews draw on the accounts outside those slots. So do searches and tests of index descriptions. [Usage reports](#check-the-runner) are estimates and can be incomplete.

The instance has its own Git repository. Publication commits work locally. Model calls, web searches and configured tool servers can send data over the network. Each session can start its own literature server, so concurrent queries may share a service’s rate limit. [Papers and packages](#produce-a-paper-or-package) involve further model calls and can download example papers.

### Requirements

Use a checkout of this repository. The examples use Windows PowerShell. The recorded runs used Windows. The runtime also has Linux process support, with less evidence from real runs. It does not support macOS.

- Have Python 3.12 or later, Git and Lean 4 available. The creation command compiles the initial library. If your work needs Mathlib, [prepare a Lake project](#choose-settings) first.
- Install and authenticate both Codex CLI and Claude Code. Official review requires independent reports from Claude Opus and GPT-6.2-Sol even if you change the main models. Check access to the [configured models](#choose-settings) before you start.
- Choose a stable directory with room for source files, transcripts, builds and archives. The runner stores absolute paths. On Windows use the same account and privilege level throughout so that process checks work.
- Decide whether to use [scholarly-mcp](../../services/scholarly-mcp/README.md). The default configuration starts it with `--public-only`, which limits it to sources that require no institutional login. For a run without configured servers, put `"mcp_servers": {}` in the settings. The CLIs still have their built-in tools.

If you keep the default server, run these commands from the repository root. Check each command before continuing. Fix any failure and repeat that step.

```powershell
python -m venv services/scholarly-mcp/.venv
& services/scholarly-mcp/.venv/Scripts/python.exe -m pip install -r services/scholarly-mcp/requirements.txt
& services/scholarly-mcp/.venv/Scripts/python.exe -m playwright install firefox
```

The instance setup checks whether the server command exists. To check that it answers, run the following from `services/scholarly-mcp/`. The test checks public mode locally. It cannot establish that a particular online source is accessible.

```powershell
& ./.venv/Scripts/python.exe -m unittest tests.test_mcp.MCPContract.test_public_only_serves_the_login_free_sources_and_refuses_the_rest
```

## Start through the skill

Open Claude Code or Codex in the repository. Ask the assistant to use do-math to research your proposition. This conversation is the **operator**. Give it the definitions, hypotheses, boundary cases, known examples, sources and any limits on how the research may proceed. You can work with the operator in your language. Material inside the instance is written in English.

The operator prepares the files and settings with you and creates the instance. When its CLI can start an independent reader, the operator gives that reader just the Lean files. Compare the reader’s interpretation with the original proposition, including any differences the operator thinks are mistakes. If that reading was unavailable, the operator should say so.

[Check the proposition](#confirm-the-root) and decide whether to authorize the access and usage above. Only then should the operator launch the detached runner. Keep the absolute instance path, the skill path, the process ID and the new log paths. Ask what is running or waiting and where to read the frontier. You can end the conversation while the runner continues. See the [operator’s starting procedure](../../.claude/skills/do-math/operator/start.md) for the full exchange.

## Start by hand

The following example asks about the sum of the first $n$ odd natural numbers. Prepare these UTF-8 files outside the new instance. The **canon** starts with this Lean library and a written record for each public declaration.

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

In `canon/lean/OddSum/Defs.lean`, write the definitions and checks. An `example` must compile, so a wrong value stops creation. Check the proposition on known cases as well. If it has hypotheses, exhibit a case satisfying them. These checks can catch mistakes such as starting a sequence one index too late. They establish only the cases checked.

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

example : oddSum 3 = 3 * 3 := by decide
example : oddSum 4 = 4 * 4 := by decide

end OddSum
```

In `canon/lean/OddSum/Root.lean`, state the root as a theorem. Leave the proof open.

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

For your own problem, use one top-level library name, distinct from `Init`, `Lean`, `Std`, `Lake` and any library you import. Each component of a module path uses ASCII letters, digits and underscores and cannot begin with a digit. Keep the `module`, `public import` and `@[expose] public section` conventions shown here. Import only what the files need. Later modules can inherit the cost of those imports.

**Keep the root in its own module.** Later proofs can then import new modules that use the definitions without creating an import cycle. The runner locks the local modules the root module imports at creation, directly or indirectly. Put any other unfinished theorem in a separate module outside that chain. An open proof in a locked module cannot be completed in place and can prevent packaging even if the research solves the root. If a registry submission is a possibility, check the [starting procedure](../../.claude/skills/do-math/operator/start.md) now for constraints on the combined challenge file.

Do not declare axioms, use `sorry` in a definition, disable kernel checking or include programs that run during compilation, such as `#eval`, `run_cmd` or custom elaborators. The creation command does not enforce all the source conventions. Inspect the files yourself.

### Write both records

The record path follows the declaration name. A declaration named `A.B.c` normally has the file `canon/records/A/B/c.md`. Use the path the creation command reports if a component needs encoding. Private helpers, generated auxiliary declarations and anonymous examples need no records.

In `canon/records/OddSum/oddSum.md`, explain the definition.

```markdown
---
weight: unit
short: sum of the first n odd numbers
---
## Description

The sum of the first n odd numbers, defined by recursion on n.

## Statement

For a natural number $n$, $\operatorname{oddSum}(n) = 1 + 3 + \dots + (2n - 1)$, and $\operatorname{oddSum}(0) = 0$.

## Explanation

The recursion adds the odd number $2n + 1$ at the step from $n$ to $n + 1$, so the argument of the Lean function counts how many odd numbers have been added.
```

In `canon/records/OddSum/sum_eq_square.md`, restate the proposition and explain how to read the theorem. Leave out the `## Proof` section.

```markdown
---
weight: unit
short: sum of odd numbers
---
## Description

The sum of the first n odd numbers is a square.

## Statement

For every natural number n, including zero, the sum of the first n positive odd numbers is n squared.

## Explanation

The argument n counts terms. The first term is 1, and at n = 0 the sum is empty. Multiplication in the theorem is multiplication of natural numbers.
```

The header needs a `weight`, and the record needs a nonempty `## Description`. Use `unit` for the root and results you would name in an outline, and `step` for a move within a proof. The map uses that distinction to decide what to draw separately. The optional `short` label appears on the frontier.

For a problem from the literature, add `canon/bibliography.bib`. Cite the work posing the problem and relevant prior results by key in square brackets under `## Literature`. Say what each source establishes and how much you read. Reserve the header field `source` for a definition or result taken from a work. A paper that merely asks your question does not supply its answer.

### Choose settings

Before compilation, `init` writes the full settings, including defaults, to `settings.json` in the instance. If initialization succeeds, the instance’s first local Git commit includes that file.

When a research session starts, the runner saves a full copy of the current settings in the session’s `input.json` and `pack.md`. These include any environment values you supply for Lean or tool servers. The runner gives the session’s CLI the contents of `pack.md` as the first prompt to send to the model provider. Editing the settings later leaves the original commit and earlier session files intact. Keep credentials out of the settings unless you knowingly authorize this storage and disclosure.

For this example, if `lean` is on your PATH and you want to run without the literature server, use this `settings.json`.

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

For Mathlib, use a Lake project that requires Mathlib in its `lakefile.toml`. Build the dependency there first. Researchers look under the project’s `.lake/packages/` for sources, and packaging reads the project’s requirements. A checkout of Mathlib itself does not provide this layout. The following example keeps the default server.

```json
{
  "lean": {
    "command": ["C:/tools/lake.exe", "env", "lean"],
    "version_command": ["C:/tools/lake.exe", "env", "lean", "--version"],
    "cwd": "C:/lean/my-project"
  }
}
```

An **attempt** chooses how best to solve the root. An **explorer** follows a question to understand a subject. A **formalizer** writes Lean proofs for established results. A **peer** develops the work and prepares a proposed change. An **organizer** keeps the shared library usable.

Peers and organizers commission advisory examinations before submitting. A separate official reviewer judges a peer’s submission with the help of both required independent reports. The [research overview](../../README.md#how-the-research-is-organized) explains how the roles fit together.

Review the defaults before creating the instance.

| Setting | Effect |
|---|---|
| `max_sessions`, `subinstances` | Four main slots and up to two subinstances with two slots each. Set `subinstances.max` to 0 to disable subinstances. |
| `launch_interval`, `explore_every` | By default, fresh attempts and explorations start at least 180 seconds apart, even in different pools. Each fresh attempt requests an exploration. The request can wait for capacity and [a free question](#check-the-runner). |
| `organizer_every_records` | An organizer is due when three published changes remain unstudied by an organizer. One change can include many records. |
| `max_end_resumptions` | Up to 1,000 further turns of a conversation. A lower limit can end a session early. It does not cap the run. |
| `lean.allowed_axioms` | Defaults to `propext`, `Classical.choice` and `Quot.sound`. Adding axioms changes what qualifies as formal. The runtime rejects `sorryAx`. |
| `acceptance` | By default reviewers hold back a correct proof for a clear simplification or for unexplained large computation in an original argument. See [the verdicts](../../README.md#reading-the-verdicts). |
| `search.parallel` | Up to eight readers for search and description tests across the instance. |

The default research roles use Codex `gpt-6.2-astra` for attempts, exploration and organization, Codex `gpt-6.2-sol` for formalization, Claude `claude-opus-5-5` for peers and Claude `claude-fable-5-2` for review. Each uses `xhigh` effort. For advisory examinations, `adversarial_models` defaults to GPT-6.2-Sol at xhigh effort, with the commissioning session’s model in a fresh conversation as fallback. The two official sub-reviews remain required.

**Supplying `roles` replaces the entire default role table.** Each role you omit then uses the ordered `models` list, whose default is Codex `gpt-6.2-astra` at xhigh effort. If you supply only `models`, the default role table still applies to all six roles. See [start settings](../../.claude/skills/do-math/operator/start.md) before overriding models or efforts.

The Lean broker schedules builds under memory and thread budgets. On a machine running several instances, [configure a shared broker or divide the budgets](../../.claude/skills/do-math/reference/lean-broker.md). Each initialization still uses a temporary broker of its own. On Windows, the system’s commit limit can delay compiles even when physical memory is available.

### Create the instance

From the repository root, set these variables for the example. To operate an existing instance in another shell, set them to the installation and instance paths you saved at launch. Use the same skill directory throughout, including `.agents/skills/do-math` if that was the installation used.

```powershell
$skill = (Resolve-Path .claude/skills/do-math).Path
$runner = "$skill/runtime/runner.py"
$canon = "$skill/runtime/canon_tool.py"
$instance = 'C:/research/odd-sum'
```

For a new run, the destination must not exist. Use a path outside other repositories or check that the enclosing repository ignores it. The following command is only for creating a new instance.

```powershell
python $runner init $instance --root C:/research-input/root.md --canon C:/research-input/canon --root-declaration OddSum.sum_eq_square --settings C:/research-input/settings.json
```

Allow the compile to finish. With Mathlib it may take minutes. Success means the command exited with code 0, copied the files, wrote the full settings and structural index, and made the first Git commit. No research session has started. Omitting `--settings` takes all defaults, including the literature server.

**Stop here if initialization failed or was interrupted.** A partial folder can contain `instance.json` but lack its first commit. If your shell timed out or the build was interrupted, follow [Initialize and inspect the result](../../.claude/skills/do-math/operator/start.md#initialize-and-inspect-the-result) to check whether `init` finished and identify any surviving private broker or compile. Leave the shared broker running.

If initialization did not complete, read any error and correct the cause. Set `$instance` to a new path that does not exist. Repeat the `init` command above. Do not use `start` on the partial folder.

### Confirm the root

Have someone who has seen only the Lean files describe the proposition, its objects, assumptions, domains and quantifiers from the declarations. Ask them to flag any misleading names or comments. If this reading is unavailable, make that explicit.

Compare the reading with the following material in the instance.

1. Read `root.md` alongside the theorem in `canon/lean/` and follow every definition it uses.
2. In `canon/index.json`, find `entries` and the full declaration name, here `OddSum.sum_eq_square`. Read its `statement` as Lean prints it after interpreting the source. Check types, bounds, implicit conversions and quantifier order.
3. Compare each checked value and case with the original material. Look for omitted cases and hypotheses that make the claim vacuous.

Resolve differences before launch. A correction to the proposition or its meaning requires a new instance, even if you discover it after launch. The later root check compares versions of this statement. It cannot tell whether you meant something else.

### Launch after confirmation

If any conditions must apply from the first session, [supply them now](#give-the-researchers-new-information). Confirm both the proposition and the permission to run unattended. The command does not ask for confirmation.

```powershell
python $runner start $instance
python $runner status $instance
```

Save the path, PID and new stdout and stderr log paths from `start`. Verify the launch in those logs and in `status`. The detached runner can outlive the terminal. For foreground operation, use `run` in place of `start`. Only one runner can operate an instance at a time.

## Check the runner

From a fresh PowerShell session, [set the path variables](#create-the-instance) for your run first. Every runner command takes the command name followed by the instance. Recheck status after an action.

```powershell
python $runner status $instance
```

| Question | What to inspect |
|---|---|
| Is the process alive? | `runner_alive`. The last frontier and even the PID file survive a crash. |
| Is work still due? | `finished`, `state.sessions`, `state.jobs`, `state.publication` and `state.publish_queue`. Check `intake` for an ordered submission. |
| Is dispatch on hold? | `stopped` and `draining` show your controls. `research_paused` identifies pools where a peer or reviewer awaits dispatch. |
| Why is a task waiting? | `blocks` shows provider and model limits. `lean` shows compile queues and the broker. Inspect `state.last_error`, its time and the current logs before acting on an old failure. |
| Has the problem been solved? | Read `root_state` and [check the evidence](#check-a-formal-result). `finished` can be true after a drain with no solution. |
| What has it cost? | Read `usage.gaps` alongside `usage.cost_usd` and the provider-specific token counts. |

In `status`, the `board` describes ongoing investigations and can include waiting work. While any peer or reviewer awaits dispatch, fresh attempts and explorations in that pool pause, even if the job is waiting for a model.

For example, a researcher can submit a finished part while continuing an investigation. The peer for the whole investigation then waits for that submission and its follow-ups to finish. This peer appears under `deferred_peers` and takes up no slot, but still counts toward the pause shown in `research_paused`.

If a new exploration is waiting, check `questions.free` in `status`. A question is free when it is open, no task occupies it and no live session holds a lease on it or is waiting for one. A temporary lease gives an explorer a turn to take the question. A leased question with no occupant appears in neither `questions.occupied` nor `questions.free`. Once taken, the question normally stays occupied until the runner publishes the contribution or the reviewer excludes the candidate.

Before adding another exploration to the main pool, the runner checks that the free questions outnumber the explorations still choosing one (`questions.choosing`). For a new exploration in a subinstance, the question about its goal must be free. See [the recovery guide](../../.claude/skills/do-math/operator/recovery.md#why-no-new-session-has-started) for other reasons a launch can wait.

If an attempt reports that it sees no worthwhile work that would avoid duplication, `attempt_dispatch` can show a pause until the work changes. Use `reconsider-attempts` to request a fresh assessment. A provider limit can block several models, while a refusal specific to one model can leave configured alternatives available. After usage becomes available again, `unblock` with `--provider codex` or `--provider claude` asks the runner to lift usage-related blocks for that provider. It cannot grant usage. An optional [account rotation service](../../services/claude-rotate/README.md) can issue this request after changing the Claude login.

The runner counts reported sessions, separately launched examinations and sub-reviews, searches and index description tests. The search subtotal is included. Do not add it or a native sub-agent already covered by its parent a second time. Breakdowns by provider, model, role, purpose and work describe the same total. Running, missing, partial, unreadable and unpriced reports can leave gaps. Codex reports tokens without a price and includes cached input in input tokens. Claude counts cache reads separately. Dollar figures are estimates. Paper and package sessions are outside this accounting.

### Settings and recovery

After creation, edit the instance’s `settings.json` for ordinary setting changes. Running sessions retain their launch instructions. A live runner reloads valid changes and keeps its last valid settings after a rejected edit. Check `state.settings_error` and `lean.config_error`. Correct invalid settings before relying on results. The `status` command and canon views read the settings file as it stands. They can fail or use a different axiom list from the one the runner retained.

After a crash or reboot, inspect `status` and the logs. When the runner is down and you want processing to continue, use `start` on the same instance. It recovers surviving sessions and unfinished publication. Existing controls still apply. A session host can survive the runner and continue its conversation. An interrupted investigation with retained work normally continues in a fresh session of the same role. A task already finished can go to a peer. The runner can retry an empty launch or recover a prepared candidate. See [recovery](../../.claude/skills/do-math/operator/recovery.md) before intervening in an interrupted review, a failed publication or a change of installation.

Use `render` to rebuild derived views only with the runner down. For disk pressure, preview `python $runner cleanup $instance --dry-run` and read `conditions` and `removable`. Actual `cleanup` deletes files and can restart the broker. Both cleanup and `restart-broker` require stopped dispatch and idle turns, publication and compiles. Follow [recovery](../../.claude/skills/do-math/operator/recovery.md) before either operation. When Lean or its libraries change, give `lean.cache_epoch` a fresh value before replacing the broker to prevent reuse of earlier builds. Preserve locks and runner state.

## Pause or end a run

Choose the action that matches your intent. The controls persist even if the runner exits. A command can record a request before the runner or a session host observes it.

| Run one command | What happens | How to check |
|---|---|---|
| `python $runner stop $instance` | Pauses new sessions and further turns. Current turns can finish. Collection and queued publication continue. Peers and reviews that still need to launch wait. | Look for `stopped: true`. A session with `end_check.status` equal to `waiting_dispatch` can still show as running. |
| `python $runner drain $instance` | Lifts a stop. Begins no fresh attempt, exploration or formalization. New sessions can take over ongoing tasks. Submissions, reviews, repairs, reconciliation and due organization continue. | Look for `draining: true`. Wait for `finished: true` and check that the runner exits. Read `root_state` separately. |
| `python $runner resume $instance` | Clears **both** stop and drain, allowing normal dispatch. | Check that both flags are false. If the runner has exited, use `start` as well. |

A drain needs a live runner to progress. If it is down, use `start` after requesting the drain. There is no promised end time. If you interrupt a drain with `stop`, use `drain` again to continue winding down. A drain can finish with jobs held for later and the problem open.

### If you must interrupt immediately

Ending only the runner leaves session hosts and the broker alive. Cancellation can change what happens to unfinished mathematics. Follow the [operating procedure](../../.claude/skills/do-math/reference/operations.md) and these checks in order.

1. Issue `stop` and verify `stopped`. Identify active sessions in `state.sessions`. Let turns finish where possible. For each session you intend to cancel, including a host waiting for another turn, set `$id` to its session ID and run `python $runner kill-session $instance $id`. A cancelled producer’s retained work normally goes to a peer. An empty job can retry. A cancelled peer, reviewer or organizer can be replaced.
2. Recheck status until no session is starting, running or publishing and no publication is active or queued. If the runner has already died or the state will not clear, use [recovery](../../.claude/skills/do-math/operator/recovery.md) before proceeding.
3. If `runner_alive` is true, verify the current process identity in `runner/process.json` and end only that runner by its `process.pid`. On Windows use `Stop-Process -Id` with the verified ID. Recheck `runner_alive`. Never target all Python processes or rely on an old PID.
4. Check `lean.broker_alive` and `lean.broker` in fresh status. **Leave a shared broker running** when `lean.broker.shared` is present. For a live private broker, check the queued and running compiles and verify `lean.broker.process.pid` before ending that process. A compile can outlive the broker. Verify the resulting state.

To take up the work again, use `resume` and then `start` if the runner is down. Use `drain` instead of `resume` if you only want to process outstanding work.

## Give the researchers new information

### Standing conditions and live messages

Use a standing input for a condition that should reach every future session, including later peers and reviewers. Put the condition in a nonempty UTF-8 file in English. If you are acting for someone else, mark their words or translation as theirs and your explanation as yours. Preserve qualifications and distinguish suggestions from requirements. Then run the following with your file path.

```powershell
python $runner input $instance --file C:/research-input/conditions.md
```

Check the returned `input` path under `control/inputs/`. A new session receives the files in order in its `pack.md`. Later conditions take precedence on the same matter. A condition cannot change the root.

An existing conversation keeps its original instructions. During a run, give the input first, then send the condition to each running session that needs the update. For an instruction concerning only one session, use just the message. Set `$id` to the session ID from `state.sessions` and include the context in the message file.

```powershell
python $runner message $instance $id --file C:/research-input/message.md
```

A returned path means the message was queued. A tool call gives the session a chance to receive it. Look for the file under `sessions/<id>/messages/delivered/` and check for a `shortened` warning in the command output. A long Claude message can arrive as an excerpt and a path. Delivery alone cannot show how the researcher applied it. Messages concern remaining work and do not reopen completed work.

To amend a condition, name the earlier input in a new one and say what changes. When lifting a condition, preserve the original and record the withdrawal if an existing judgment or another input depends on it. Otherwise the [instructions for contributions](../../.claude/skills/do-math/operator/contributions.md) explain how to move the whole file out of the active set and record the change. Notify affected running sessions too.

### Requests the runner processes

The following commands leave requests for a runner to collect. Use the form `python $runner COMMAND $instance OPTIONS`, replacing the capitalized words. Keep the returned request path. A runner that has exited needs `start` even to handle a request after completion. Check `state.seen_requests` for the filename and `state.last_error` for a refusal. Then verify the actual outcome.

| Command | Options and consequences |
|---|---|
| `review` | Give `--element NAME` or `--concern ID`, repeatable, and optionally `--reason TEXT`. Requests a comprehensive review of the questioned result and how other proofs use it. |
| `organize` | Requests a study of the whole research. For this and `review`, look in `state.jobs` for `operator:` followed by the request filename without `.json`. Follow the resulting record. |
| `subinstance` | Give `--goal NAME` and `--stop`, `--resume` or `--sessions N`. Check `subinstances` for the goal’s status and allocation. Stopping its allocation leaves current sessions to continue. |
| `questions` | `--file FILE` places questions from JSON directly on the frontier. No peer or review screens them. You cannot withdraw a published question. |
| `describe` | `--folder DIR --reason TEXT` publishes index descriptions directly. Use `--revision N` for the revision you described. Check the descriptions after publication. |
| `submit` | `--folder DIR --reason TEXT` copies a report and supporting files for a peer. Follow its submission through review to see what entered the library. |
| `intake` | Give `--folder DIR` once per part in dependency order and `--reason TEXT`. Parts go to peers in sequence. While `intake.held` is true, new sessions for attempts, explorations and formalizers wait, including those taking over earlier work. Existing conversations can continue across turns. |

Before preparing files for the last four commands, read the [contribution procedures](../../.claude/skills/do-math/operator/contributions.md) for formats, checks and tracking. An intake can advance when review excluded the preceding part. Watch `intake` and the published changes. To withdraw parts that have yet to reach a peer, use `python $runner intake $instance --withdraw REQUEST` with the intake request filename and no other options. Check which parts show as withdrawn. Work already assigned continues.

## Read the research

After initialization, use the following commands on the instance directory. Substitute the actual names for a different problem.

```powershell
python $canon frontier $instance
python $canon question $instance q0 --history
python $canon index $instance
python $canon view $instance OddSum.sum_eq_square --full
python $canon view $instance OddSum.sum_eq_square --part source
python $canon list $instance --about OddSum.oddSum
python $canon log $instance --last 10
```

The **frontier** follows proposed proofs down to the statements still needing work. You can also read `knowledge/frontier.md`. A branch closes once the statement is settled, even if its accepted proof is still in words. The `question` command shows the grounds for a question and the current account, if available. For `q0` this is the organizer’s account of the whole problem. Use `--history` for earlier accounts. An exploration can end while its question remains open.

Use `index` with a folder or module name to descend to a complete listing. For a definition, `list --about` finds references to it. To follow proof dependencies recursively, use `python $canon list $instance --uses OddSum.sum_eq_square --deep`. Search by meaning is also available through the [results procedure](../../.claude/skills/do-math/operator/results.md). It uses model calls. Read each answer in full, including coverage limits. Check the original before relying on a hit.

In `view`, compare the lines labelled `statement` and `this proof`. The first considers every proof of the statement. The second describes the selected declaration alone. Follow each proof to its premises and read the verdict, reason and later findings. `--full` adds available records and approaches. `--part source` shows the Lean text. Use `--part history` for replaced material. A change in `log` gives the assessment of the whole contribution. Where concurrent edits forced reconciliation, check which parts actually entered the canon.

### Check a formal result

Read `root_state` in `status` alongside the [proof and review criteria](../../README.md#what-counts-as-established).

| Root state | What the runner has established |
|---|---|
| `unresolved` | Neither side is settled. A view can already say “proved” or “disproved” if a correct proof still awaits improvement. |
| `informal_proved`, `informal_refuted` | An accepted argument settles the root or its negation. No settling proof in that direction meets all formal requirements yet. |
| `formal_proved`, `formal_refuted` | A settling proof of the root or its negation is complete in Lean and depends only on allowed axioms. Name the direction when reporting the result. |
| `contested` | Opposing arguments would both settle their statements. Neither side can support further settlements while the conflict stands. |

A view can flag conflicting arguments before both are accepted. Read the verdicts on both sides even if the root state still records a settlement. For a formal outcome, check three things before reporting it.

1. Identify the settling declaration and inspect its statement, source, premises and reported axioms. An accepted deduction can depend on open premises. A complete Lean proof can rely on a disallowed axiom. Neither alone establishes formal settlement.
2. Read `root_check`. It starts as `null`. Once the runner sees a formal settlement, it compares the indexed statement and the declarations behind it with the first commit, including the source hashes of definitions. It also compares the original local definition modules with their files in that commit. Check the named proof, revision and comparison commit. The runner can retain an earlier check after a settlement lapses. Report `changed` with the differences. The runner requests a comprehensive review of the settling proof for a new set of differences. Use `root_check.review_request` when present to [trace the review](#requests-the-runner-processes). Identical differences need not trigger a second request. The state alone does not resolve a discrepancy.
3. Search the Lean sources under `canon/lean/` for disabled kernel checks and code run during compilation. Follow the [source inspection procedure](../../.claude/skills/do-math/operator/results.md) and report what you found or could not check. A clean search cannot certify that the kernel checked every declaration. The axiom list alone cannot show whether a program bypassed that check.

An `unchanged` comparison recompiles nothing. It can miss edits to source files outside the locked modules, helpers absent from the index and changes in the interpretation of identical source under a different environment. It says nothing about whether the original statement matched your intent.

Formal settlement stops fresh attempts and explorations. Ongoing tasks and processing continue, and eligible formalization can still run. A later review can withdraw support and reopen the problem. Check `finished` separately.

### Draw a dependency map

Choose an output directory outside the instance. The command can replace the three map files there. It requires only Python and can run during research.

```powershell
python "$skill/runtime/depmap.py" $instance --out C:/research-output/odd-sum-map
```

Open `dependency_map.html` locally in a browser. Select the root and follow incoming arrows back to results it uses. The map includes references in statements and definitions and follows every proof route, including unaccepted ones. A heavy purple arrow connects a separate proof declaration to its statement. A heavy red dashed arrow identifies a negation. Check its proof separately.

The default starts at the root and any settled refutations. Add `--all` to include every unit of the library. Smaller steps between cards appear on links, and some declarations have no representation on the map. Use the index for a complete listing. The static drawing is `dependency_map.svg`. To redraw without the instance, supply `dependency_map.json` in place of `$instance`. A redraw keeps the saved scope and cannot take `--all`.

## Produce a paper or package

Both commands run additional unattended sessions, can fetch example papers from arXiv and can take a long time. They run in the foreground. Use a shell that will stay open and save the output. Confirm the access and account use separately. Before the first paper, including a paper inside a package, read and confirm the [paper method](../../.claude/skills/do-math/reference/paper-method.md). The commands do not check for this confirmation.

Usually wait for `finished` and check the result as above. Changes after paper production begins can prevent resumption. Packaging takes the current Git HEAD of the instance at the start of a new run. It keeps that commit on resumption and omits later publications.

### Write a paper

For either formal outcome, preview the work with a new or empty output directory.

```powershell
$paper = "$skill/runtime/paper.py"
$out = 'C:/research-output/odd-sum-paper'
python $paper $instance --out $out --dry-run
```

This preview launches no sessions and downloads no papers. Check the selected result and missing materials. To proceed, run `python $paper $instance --out $out`. For a refutation the paper presents the disproof. See the [paper procedure](../../.claude/skills/do-math/operator/paper.md) for authorship, choosing a main theorem, draft modes, concurrency and retry conditions.

Read `paper.tex` alongside `correspondence.json`. For each numbered statement, check the linked declaration and the comparison verdict. Look for differences and statements marked `not compared`. The comparisons do not verify every line of reasoning or every attribution.

To trace edits, look under `changed` in the `repair` and `resolve` events in `log.json` to see which parts of the manuscript changed. A later `repair undone` event lists the parts restored after a repair to fix wide lines. A `resolve undone` event means the command went back to the plan and manuscript it had before that `resolve` event.

When a reader checks a repair limited to specific passages, the `changes` event identifies each edit by part and line. It records whether the edits were sound and whether they addressed the findings. Match the numbers in `undone` to the `change` numbers in that same event to see which edits the command selected for reversal. Check `paper.tex` to see which edits survived.

For the outcome of the latest pass, check the last event in `log.json`. If it’s an `end` event with status `complete`, `open_findings` or `no_tex`, `open` lists outstanding findings and `kept` explains why the text was retained despite a finding. To see which skipped checks still lack a result, look for `not_done` in that event and in `correspondence.json`. You can also read `not-done.json` if present. A skipped comparison can leave a statement without a verdict even when there are no open findings.

Even if `not_done` is empty or absent, look for `not done` events throughout `log.json`. Compare each event’s `checks` list with the current results. A later check can clear an entry from `not_done`. An earlier verdict can also stand if the statement stayed the same and a repeat comparison was skipped. For a paper written from a draft, check the draft’s own `log.json` too. If a log is unavailable, say which part of the history you couldn’t check. See [the paper handover procedure](../../.claude/skills/do-math/operator/paper.md#read-and-hand-over-the-paper) for details.

| Exit from ordinary paper production | What to do |
|---|---|
| 0 | Inspect the manuscript and PDF together with the checks. Completion can include skipped checks. |
| 1 | Read the error. For an interrupted run with saved materials use the same output and `--resume` after resolving the cause. |
| 2 | If the command printed usage, fix the arguments. Otherwise review open findings. Where supported, list them with `--open-findings --dry-run` before deciding which to address. |
| 3 | The manuscript is ready without a PDF. Make `tectonic`, `latexmk` or `pdflatex` available and use the same output with `--typeset-only`. |

### Package a proof

Packaging requires `formal_proved` at the chosen commit. A formal refutation is eligible for a paper only. Check the [package procedure](../../.claude/skills/do-math/operator/package.md) before the first run. It covers TeX, PyYAML, Lean and Lake requirements, example papers, the locked modules and what the package may disclose.

Confirm the authors and contact details, licence and exact scope of human review. The defaults specify no authors, `CC-BY-4.0` and no human review. In particular, `none` can misdescribe a human reading of the statement against the proposition. Decide what to record before starting. These choices stay fixed on resumption. The optional JSON configuration also sets `parallel` (default 8) and `tex` (a command array, or `null` for automatic selection).

Choose an unused package name consisting of lowercase letters, digits and hyphens, starting with a letter or digit. For example, with the confirmed settings in `C:/research-input/package.json`, the command is

```powershell
python "$skill/runtime/finalize.py" $instance --name odd-sum --config C:/research-input/package.json
```

The package presents one selected proof, possibly with a stronger main theorem. Its map starts at the root in the frozen library. The history and archive cover the wider research. The command writes under the repository containing the skill. It does not commit, push or submit to a registry.

- On exit 0, inspect `solved/odd-sum/` and its entry in the repository README. An existing link for that package is not refreshed.
- On exit 1, read the refusal and correct the cause. On exit 2, distinguish an argument error from a stopped stage. For the latter, follow `.skill-workspace/finalize-odd-sum/report.md` and repeat the same command to continue.

Read the packaged paper alongside `solved/odd-sum/paper/correspondence.json`. If you have access to the work folder `.skill-workspace/finalize-odd-sum/`, also read its `report.md`, `decisions.md` and top-level `log.json`. Check unresolved findings, source access and any corrections made after review. Cleanup normally removes the work folder’s `paper/log.json` and `draft/log.json`. The package alone cannot tell you every round that was skipped. Report the skips you can identify and say where the history is incomplete.

Inspect the frozen Lean sources and the archive for material that should stay private. Verify authorship, source relationships and registry requirements separately. A finished package can still need changes before submission.
