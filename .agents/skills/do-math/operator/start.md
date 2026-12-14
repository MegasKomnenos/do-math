# Starting a run

The first decision lasts for the life of the instance. Researchers will work on the Lean proposition you and the user fix now. Even a complete formal proof cannot tell you whether you chose the right quantifiers or defined the intended object. Establish that correspondence before asking the user to authorize research.

Prepare the files, compile them with `init` and show the user what actually compiled. **Wait for confirmation of the proposition and permission for unattended operation before `start`.** Initialization itself runs local tools and Lean on the supplied sources, so inspect them first.

## Prepare a place to work

Use Windows or Linux, Python 3.12 or later, Git with a working identity for local commits, authenticated native Codex and Claude executables and the required Lean environment. Check the paths and authentication available to the account that will run the commands. Each official review requires both Claude Opus and GPT-6.2-Sol, even when all configured role models use a single provider.

Choose a stable absolute path that does not exist, with room for gigabytes of retained sessions, builds and Git history. The instance gets its own repository and stores absolute paths. Keep it outside a development repository or use `git check-ignore` in that repository to verify it ignores the location. Keep the preparation files separate. The examples use PowerShell. Replace all example paths with actual ones.

```powershell
$skill = 'C:/repository/.agents/skills/do-math'
$runner = "$skill/runtime/runner.py"
$instance = 'C:/research/odd-sum'
$prep = 'C:/research-input'
```

## State and test the proposition

Recover the user's assumptions, objects, domains, quantifiers and boundary conventions. Ask about choices that change the claim. Write the proposition and definitions in `root.md`, including all known small cases the user supplied. Use English and UTF-8 throughout the instance. Work out the corresponding Lean definitions and theorem with the user.

Prepare this layout under `$prep`. The example asks whether the sum of the first `n` odd numbers is `n` squared for every natural number `n`, including zero.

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

In `Defs.lean`, put the definitions in Lean's module system. Use `public import` after `module` for any required imports and expose the public declarations. Keep imports narrow because every later module using the definitions inherits them.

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
example : oddSum 3 = 3 * 3 := by decide

end OddSum
```

In `Root.lean` put the open theorem in a module of its own.

```lean
module

public import OddSum.Defs

@[expose] public section

namespace OddSum

theorem sum_eq_square (n : Nat) : oddSum n = n * n := by
  sorry

end OddSum
```

A future proof may need to import new modules that use the definitions. Putting those definitions in the root module would create an import cycle. You can use several definition modules. Every local module imported directly or indirectly by the root module at creation stays fixed. Complete the definitions, declare no axioms and leave no open or merely written proof in those imports. Even if someone later proves the same statement elsewhere, the original hole would remain and prevent packaging. Put such work in separate modules outside the root's imports or give it through [intake](contributions.md).

Keep kernel checking enabled. Exclude `debug.skipKernelTC`, commands such as `#eval` and `run_cmd`, and custom programs such as macros, elaborators, syntax extensions and initializers. Ordinary notation is fine. Inspect the sources with [the source search](results.md#inspect-the-lean-sources). Compilation alone does not enforce these conventions.

### Make a wrong value fail compilation

Prove each supplied value with an `example` or a named theorem. Check the statement itself at each known instance by writing out that specialization. For a theorem with hypotheses, exhibit an object satisfying them together. Compare each hand-written case to the general statement. Check for vacuous hypotheses, off-by-one ranges, coercions and total operations such as natural subtraction truncated at zero. Explain what you could not check. A named theorem remains available as an element and needs a record. An `example` tests compilation without adding an element.

For potential registry submission, allow for the package's `Challenge.lean`. It combines the original definition modules and root module and can include an additional main statement. For this one file the package command checks a maximum of 1,000 lines and 100 KiB. Each external import must begin with `Init`, `Lean`, `Std` or `Mathlib`. A direct import of another package can violate that rule even if Mathlib depends on it. Put long checks in a separate module outside the root's imports. Exceeding these limits can leave a completed package unsuitable for submission.

### Write the records and preserve the sources

For every public element, including instances, write a record at the path of its full declaration name. Private helpers and generated auxiliaries such as structure fields need none. If `init` later reports a missing record, use the path it gives to add the file to your preparation folder before retrying on a fresh instance path. This also covers names Lean chose and components that need encoding. For example, `records/OddSum/sum_eq_square.md` could contain

```markdown
---
weight: unit
short: sum of consecutive odd numbers
---
## Description

The sum of the first $n$ positive odd numbers equals the square of $n$.

## Statement

For every natural number $n$, including zero, the sum of the first $n$ positive odd numbers is $n^2$.

## Explanation

The argument counts terms. The empty sum is zero. To extend the sum of $n$ terms, the recursion adds $2n + 1$.
```

Use `weight: unit` for the root and other results or objects a reader would name in an outline. Use `step` for an internal move. The map folds steps and the paper can absorb them into the argument. The header needs a weight and the body needs a nonempty `## Description`. The optional `short` appears on the frontier. Give the statement or definition in words and explain conventions in the sections shown. Use each heading once. Leave out `proves`, `refutes` and the root's `## Proof`.

If the problem comes from the literature, enter its source and earlier work named by the user in `bibliography.bib`. In the root record's `## Literature` cite keys in square brackets and say what each work establishes and how much you actually read. Use the header `source` only for an element a work supplies. A paper can cite that source in place of proving the result. A work that only poses the problem belongs in the literature section. [Records](../reference/records.md) gives further examples.

## Configure the run

Before entering values in `settings.json`, explain to the user where the full settings will go. They include any environment values you supply for Lean (`lean.env`) and for servers under `mcp_servers`.

* `init` writes the full settings, including defaults, to the instance before compilation. On success it includes `settings.json` in the first local Git commit.
* When the runner launches a research session, it saves the full settings then in force in the session's `input.json` and `pack.md`. The session host gives `pack.md` to the CLI as the first prompt to send to the model provider. Later edits to the settings leave those copies and the initial commit intact.

**Keep credentials out of the settings unless the user knowingly authorizes this storage and disclosure.**

Supply any overrides in a JSON object. Omitted settings take defaults. For example, for Mathlib, use a Lake project requiring the pinned library in `lakefile.toml`, with `lean-toolchain`, `lake-manifest.json` and Mathlib already built under `.lake/packages/mathlib/`. Use that project as `cwd`. A checkout of Mathlib itself lacks the expected dependency layout. The broker compiles the instance's modules and assumes the external library is ready.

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

For a library needing only Lean, the default commands are `["lean"]` and `["lean","--version"]` with no project. Use absolute paths where needed. Give literal environment values in `lean.env`. JSON does not expand shell variables. Check the version in the intended environment.

The [Lean broker](../reference/lean-broker.md) manages compiles. On a machine running multiple instances, use a shared broker or assign each instance explicit resource budgets. Start the shared service before specifying its absolute directory in `lean.shared_broker`. Even then `init` uses its own broker, so allow for the extra load. The default allowed axioms are `propext`, `Classical.choice` and `Quot.sound`. Never allow `sorryAx` or quietly weaken the user's assurance requirements.

### Choose capacity and models

| Setting | Default and consequence |
|---|---|
| `max_sessions` | 4 simultaneous main sessions. Organizers can open subinstances without further approval. `subinstances` defaults to `{"max":2,"sessions":2}`, adding up to four slots. Set `max` to zero to disable those pools. |
| `launch_interval`, `explore_every` | Fresh attempt and exploration launches share a 180-second interval. Every attempt launch requests exploration by default. An eligible explorer still needs a free question and capacity. |
| `organizer_every_records` | 3 published changes due for organization trigger a pass over the research. |
| `max_end_resumptions` | 1,000 additional turns per session, fixed at launch. A low limit can end a session before its own decision. A task can still span many sessions. |
| `retry_seconds`, `retry_max_seconds` | Backoff begins at 60 seconds and doubles up to 1,800 when no provider reset governs the wait. |

The common `models` list defaults to `[{"model":"codex/gpt-6.2-astra","effort":"xhigh"}]`. The default `roles` lists use that choice for attempts, exploration and organization. Formalizers use `codex/gpt-6.2-sol`, peers `claude/claude-opus-5-5` and reviewers `claude/claude-fable-5-2`, all at `xhigh`. Each ordered list supplies alternatives. Supplying `roles` replaces the entire role map. Omitted roles then use `models`. Changing `models` alone leaves default role overrides in place.

Peers and organizers request an advisory examination in a fresh conversation. `adversarial_models` defaults to GPT-6.2-Sol at `xhigh`. If the list is empty or exhausted, the commissioning model can examine in a fresh conversation. Official review still needs both required reports.

`search` defaults to `{"model":"claude/sonnet","effort":"medium","parallel":8}`. That limit applies across searches and description tests in the instance and also limits concurrent searches loading research. For unread parts, search can use `codex/gpt-6.1-terra` at medium effort. Description tests use only the configured reader.

Under `acceptance`, `decline_reducible_proofs` and `decline_uncomprehended_computation` default to true. Change either only at the user's request. Review can withhold acceptance of a correct proof that can clearly be simplified or relies on large computation without understanding why that part holds. A checked published result or faithful formalization of a published computation can still be accepted after checking the source, hypotheses, formulation and application.

### Check tool access

The default `mcp_servers` attaches scholarly-mcp with `--public-only`. Each session can start its own server. Public mode avoids many simultaneous institutional logins and limits what researchers can read. Supplying `mcp_servers` replaces the entire map. For a local server set `command`, `args` and any `env`. For an HTTP server use `url` and the supported transport settings. An empty object removes attached servers while leaving shell and network access available.

Check the configured server before launch and after changes. For the default installation, from `services/scholarly-mcp` run the following with its virtual environment's Python.

```text
<python> -m unittest tests.test_mcp.MCPContract.test_public_only_serves_the_login_free_sources_and_refuses_the_rest
```

This checks local startup, source listing and refusal of a subscription source without contacting an external service. It cannot establish availability of a particular paper. If the server is missing, consult its README. Explain any agreed run without it. `init` checks for local server executables, not a working connection.

## Initialize and inspect the result

If a previous `init` failed or was interrupted, [check what it left behind](#if-initialization-fails-or-is-interrupted) before retrying.

```powershell
python $runner init $instance --root "$prep/root.md" --canon "$prep/canon" --root-declaration OddSum.sum_eq_square --settings "$prep/settings.json"
```

Omit `--settings` to use defaults. Allow enough time for calibration and compilation, which can take minutes. The command copies the sources and records, writes `settings.json`, compiles the library and extracts `canon/index.json`. It renders the views and makes the first Git commit. No research session starts.

On success inspect the copied files, settings, root entry under `entries` in `canon/index.json` and the initial frontier. The root should be open. Follow [Contributions](contributions.md) to send instructions for every future session with `input`. If the user wants existing mathematics processed before new research starts, submit it in dependency order with `intake`. Verify the files. An intake still awaits the runner.

### If initialization fails or is interrupted

If the shell timed out, check the system process list for `runner.py init` with this destination. Wait until you can confirm that `init` has ended before intervening or retrying. Read stderr and check the destination. Even a folder with `instance.json` can be incomplete. Verify that it has its own `.git` directory and the first commit before treating it as initialized.

If `init` was interrupted during the build, check for a surviving **private broker** even if you configured a shared one. Leave the shared service running.

1. With `$instance` still pointing to the partial folder, run `python "$skill/runtime/lean_broker.py" status $instance`. Check `queued` and `running` for outstanding compiles. The report can fall back to an old snapshot.
2. Check `broker_alive` in that output. If it is false, recheck after a few seconds. A new broker may still be writing `runner/lean/process.json`. When the PID and creation identity in that file match a live process, status reports `broker_alive` as true and shows the file's contents under `broker`.
3. If `broker_alive` is true, find `broker.process.pid` in the system process list. Check that the command line includes `lean_broker.py serve` followed by the absolute path of this partial folder. If you cannot verify the process, leave it alone. Otherwise, end only that private broker and confirm its exit. A compile can outlive the broker, so let any surviving compile finish.

If initialization did not complete, correct the preparation files or other cause reported on stderr. Check for missing paths, empty or invalid files and unknown settings. Set `$instance` to a new path that does not exist and repeat your `init` command with the corrected inputs. Do not run `start` on the partial folder.

## Have the user confirm the problem and authorize the run

1. Arrange an independent reading after `init`. Give a fresh subagent only the Lean files, without the conversation, root prose, records or your explanation. Ask it to reconstruct the root in words from the declarations, including the objects, domains, assumptions and quantifiers, and to flag any misleading names or comments. Compare its account with `root.md`. If the CLI cannot provide that independent reader, tell the user the reading was omitted.
2. Show the user `root.md`, the actual Lean root and all local definitions it uses directly or indirectly, the elaborated `statement` from the index, the checks and their limits, and the independent account with every discrepancy, including apparent reader mistakes. Explain the binders, hypotheses, inferred types, coercions and notation in the user's language. If the proposition needs correction, revise the preparation files, initialize a fresh instance and repeat the comparison.
3. Explain the access and costs below. Obtain confirmation of the exact problem and permission to run. If required tools or permissions are missing, explain the limitation before proceeding.

Workers, examiners and sub-reviewers run unattended with the account's file and command access. Claude skips permission prompts. Codex runs with full access, no approval prompts and live web search enabled. Personal instructions, skills and hooks are excluded from the intended worker setup. The instance directory is no security boundary. Remind the user [which settings each research session receives and keeps](#configure-the-run).

There is no overall limit on time, launches or spending. Examinations, sub-reviews, searches and description tests consume account resources outside the runner's session slots. The `usage` field of `status` gives estimates with gaps, including unpriced Codex tokens. Paper and package work is separate. Explain the choice between `stop` to pause dispatch and `drain` to finish outstanding work without new independent research. Current turns can continue after either. A drain can take arbitrarily long and leave the root open.

## Launch and hand over

```powershell
python $runner start $instance
python $runner status $instance
```

Check the new stdout start record, stderr and `runner_alive`. The returned PID and log paths identify this launch. Read the actual jobs and waits. Follow [Recovery](recovery.md) if startup failed or progress is blocked. For Codex check one launched session's `cli.stdout.jsonl` for successful `mcp_tool_call` results. Tell the user if none succeeded or none has yet been observed. Startup of a server can lag the first turn.

Give the user the absolute instance path, PID, log paths, running or waiting state and `knowledge/frontier.md`. Explain how to read the root after `State:`, the alternative proofs and their open premises, and why a correct proof awaiting improvement can leave work outstanding. [Results](results.md) describes those distinctions.

The frontier can remain unchanged after a crash. No automatic service restarts the runner. Check `status` and use `start` on the same instance after correcting a failure. Ending a runner alone leaves hosts and the broker alive. Give the user the [control and shutdown procedure](../reference/operations.md). Once launch is verified the conversation can end.
