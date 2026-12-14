# Tools and working files

Work in your session folder. The last section of your pack gives the commands for this session, including the paths and identifiers you need. Use them to find out what has changed, coordinate with other researchers and check what you leave for the next reader.

## Running a command

Each entry in `commands` is an array of arguments. You can read it directly from `input.json`. Keep the arguments separate and in order, replace placeholders such as `<command>` and `<file>`, and append any extra arguments at the end. Keep paths containing spaces in a single argument. In Bash, use forward slashes or quote paths so the shell preserves the backslashes.

For example, to read an element, replace `<command>` in `commands.canon` with `view`. Keep the session folder immediately after `view` and append the element’s name and any options. In a Python script run from your session folder, you could do this as follows.

```python
import json
import subprocess
from pathlib import Path

commands = json.loads(Path("input.json").read_text(encoding="utf-8"))["commands"]
view = ["view" if arg == "<command>" else arg for arg in commands["canon"]]
subprocess.run([*view, "Tri.two_mul_tri", "--full"], check=True)
```

Use a name from your own canon in place of `Tri.two_mul_tri`. Some arrays appear even for roles that can’t use them. Follow the scope of your assignment.

| To do this | Use | Where to look |
|---|---|---|
| Check what changed or contact another session | `updates`, `message` | “Current research and coordination” below |
| Read the canon, follow dependencies or check out a working copy | `canon` | [The canon](canon.md) |
| Ask about published and unpublished work in your own words | `search` | [Searching the canon by meaning](canon.md) |
| Compile Lean through the broker and recover the result | `lean` | [Lean](lean.md) |
| Describe your work as an attempt or a peer | `work` | [Describing your work on the board](work.md) |
| Choose and take a question as an explorer | `question_lease`, `question_wait`, `question_take`, `question_release` | Your explorer guide |
| Submit a finished part while continuing an attempt, exploration or formalization | `submit` | [Retained work](retained-work.md) |
| Prepare a change as a peer or organizer | If the change includes module or folder descriptions, first run `commands.canon` with `descent-test`. Use `commands.prepare` for the change itself. | [The candidate change](change-format.md) and [Organizer output](organizer-output.md) |
| Commission an advisory examination as a peer or organizer | `examine` | [Examinations](examinations.md) |
| Obtain an official sub-review when you can’t delegate it on the required model | `subreview` | [Examinations](examinations.md) |
| Compile the frozen candidate as its reviewer | `verify` | [Review output](review-output.md) |
| Check your output | `check` | “Checking and ending” below |

## Files you work with

Keep notes, computations, working copies, intermediate files and caches under `work/`. Put what your role hands on in `output/`. A producer (attempt, explorer or formalizer) keeps a report there. A peer leaves a candidate, a reviewer an assessment and an organizer an organization decision with any proposed change. These last three roles keep their working reports in `work/report.md`.

**Reviewers and organizers.** When you recover files from a handover or a failed session, keep the copies under `work/` while you check them. The host can finish your session on the strength of what it finds in `output/` at the end of a turn. Put a review there only when it’s ready to submit. An organizer needs the proposal there earlier, for preparation and examination. Follow [Review output](review-output.md) or [Organizer output](organizer-output.md) for your files and [Examinations](examinations.md) for the reports you need.

Leave the runner’s files alone. They include `pack.md`, `input.json`, the guides under `context/`, launch and process files such as `GO`, `launch.json` and `process.json`, and any `external-usage.jsonl` written by the examination commands. The runner retains what it can of your conversation.

Work from copies of files that belong to another session. For example, a script you run in a frozen candidate can create a file beside it and invalidate the review. After processing, the runner may archive a session’s `work/` as `work.tar.xz`. Copy any working file you still need into your own `work/`. For a published result to remain usable, put the mathematics in the canon, supply the files its record needs as evidence, or cite a stable source. A path into a session folder won’t serve that purpose.

**Read complete files when the task calls for them.** A tool can report success and show both ends of a file while omitting the middle. Check the ranges you received and read missing portions in order. This matters particularly for search answers, where a single qualification can rule out a result you meant to use.

**Write long texts with a file tool.** Passing a long script, Lean module or report through a shell command can truncate the command itself. A here-document may fail with `unexpected EOF while looking for matching` or `syntax error: unexpected end of file`. Check the actual file and any job receipt before trying again. For a background command, read its output file for the error. Put the content in a file and keep the command short.

## Current research and coordination

Run `commands.updates` at natural pauses, before you write or revise a board description and before finishing. The board in your pack can predate even your own assignment. Use the live information to decide what new work bears on yours.

* `revision` identifies the current publication state. `root_state` reports settlement of the root, or of your local goal if your assignment has `goal`. Use `commands.canon` with `frontier` to see which premises still need work. Use `log` for recent published changes and read the affected elements.
* `board` lists unfinished pipelines by `pipeline`, producing `role` and `stage`. Before launch, `session` can be null. Otherwise it gives the ID of the producing session or the name of a submission folder under `sessions/`. The latest description under `work`, when present, gives the objective, current investigation and relevant elements. The row’s `elements` also includes any statement assigned to a formalizer.
* `questions` shows each current question’s `state`, who holds it under `occupied_by` and whether it is `free`. If another publication changed the same question’s account of what is understood, a peer may need to reconcile the two versions. The board shows which pipeline still holds the question while that work goes through review and publication. `question_leases` shows who holds or is waiting for a lease. A lease gives an explorer a turn to take that question. Taking the question is a separate action.
* For an attempt, `availability_snapshot` identifies the state you assessed. Use that token if you report that every worthwhile direction would duplicate work under way. Your role guide gives the procedure.
* `concerns` lists challenges to published work. Check `earlier` for challenges to superseded proofs. `comprehensive_reviews` lists pending and running investigations.
* `messages` returns inbox entries, including ones you’ve already seen.

On the board, `work.session` tells you which session folder supplied the description. When an attempt changes hands, the runner copies the description unchanged. Both `session` and `work.session` can then name the successor before it has even read the plan. If a peer updates the description, `work.session` names that peer while `session` still identifies the producer or submission.

### Messages

When two investigations may produce essentially the same mathematics, or when you see a way for them to help each other, compare the board descriptions and the unpublished reports that search finds. Researchers pursuing the same objective may be taking quite different routes. Two apparently different investigations may be developing the same theory.

To coordinate, write a short UTF-8 message in your folder. In `commands.message` replace `<recipient>` with the session ID and `<file>` with the path of your message. While a submission is with a peer or in review you can address its folder by the name in `session`. Its peer can read the inbox through `commands.updates`. Record any agreement in what you leave, and update your board description if your work changes. Use messages for coordination and pointers. An unpublished result can help you avoid repeating work, but your proof cannot rely on it as an established premise.

A successful send places a file in the recipient’s `inbox/`. The recipient may have finished or may never read it. Look in `commands.updates` for the sender’s ID under `from` and the message under `text`. Publication notices give `event`, `kind` and `revision` instead. A notice tells you to look at the change. The operator can publish new module or folder descriptions in the canon’s index without a notice.

Producers and peers also receive coordination messages addressed to earlier sessions of their pipeline, including the producers who handed the task on. A peer also sees messages sent to the producer whose work it received and to earlier peers on the same pipeline. Those entries name the original recipient under `to`. Earlier publication notices stay in their original inboxes. Reviewers and organizers see only their own inboxes. A message sent to a producer during review can reach a later peer in the same pipeline, but it won’t reach the reviewer or change the frozen candidate.

### Messages delivered with tool results

The runner and operator can also send messages that appear in your conversation after tool calls. The first line names the sender. These messages are separate from the inbox returned by `commands.updates`. They can wait in `messages/` until a tool call returns. You don’t need to poll that folder. If the CLI shows only the start of a message and a file path, open the file and read the rest before acting. The full message is also retained under `messages/delivered/`.

**From the operator.** Apply words identified as the user’s to the work you still have to do. A later user condition supersedes an earlier one on the same matter. Leave work already finished as it stands. The operator’s explanation helps you interpret the condition. A message without words from the user gives you information to weigh. A message can be for your session alone. It stays with this conversation on resumption. A new session gets the standing inputs in force at its own launch.

**From the runner.** A notice that a search finished after its command stopped tells you where to read the answers or what failed. A warning that the conversation is filling up asks you to decide how this session ends. It can arrive even in the first turn. Follow the warning’s instructions for completing the task or handing it over.

## Weighing a computation before you run it

Before you ask a machine to work something out, decide what each possible outcome would tell you. What would you learn from a witness, an exhaustive search finding none, or a run that never finished? Suppose a quantity has been positive in every case you checked. A larger table may settle the last finite obligation of a proof. If you want to know why the quantity stays positive, look at the cases where it comes closest to zero. What do those cases have in common? The existing table may already suggest an explanation worth testing. What matters is the question the computation answers.

Do this for every mathematical computation, however small, including a solver run or a calculation performed in Lean. Compiling a proof and searching the canon are ordinary checks and lookups. If the proof itself decides a family of cases by computation, weigh that computation too. Follow [Lean](lean.md) for what belongs in a canon module and what goes in a scratch file.

**Estimate the work from the actual code.** Search the canon first for any new piece of mathematics. Then read the code that will run. Count what drives its cost, how that count grows with the parameters and what each step costs. Substitute the sizes you intend to use. For example, a loop over six-point subsets of `n` points visits $\binom{n}{6}$ subsets if it runs to completion. At 20 points that’s 38,760 visits, before allowing for the work inside the loop.

For a solver, examine the encoding and the search it induces. Variables and clauses alone say little about the work. What follows by propagation? When do contradictions appear? How many equivalent cases will the search revisit? If six labels are interchangeable, a single assignment using all six has 720 relabelings. Check whether your encoding eliminates those copies. Finding one witness may be cheap even when ruling out all witnesses is expensive.

Use a bound or an order of growth with its grounds when that suffices. Draw on measurements from earlier runs. Run an extra trial to estimate the cost only if the trial is sufficiently cheap or necessary. Revisit the estimate before each run, especially when you change the program, input structure or size.

**Compare real alternatives.** Look at what makes the run expensive. Could you fix a label by symmetry, choose variables in an order that exposes contradictions sooner, or derive the answer from an earlier case? Work out what a plausible alternative would give and what it would cost. When the count is small, a line may settle the comparison. For expensive work, finding a better formulation may itself be substantial mathematics. Use the cheaper way when it answers the same need. If the result matters and you find no better way, run the computation even if it will take a long time. Respect any user limits. There is no default time budget for mathematical computations.

**Leave the comparison where the next reader can use it.** Before starting, record the count, its basis in the code and input, the estimated cost at the intended sizes, the alternatives you assessed with their costs and benefits, and your choice. Do this even when you decide against running anything. A symmetry or shortcut you established deserves its argument. Keep the account in `output/report.md` as a producer, or in `work/report.md` otherwise. A producer who took over from an earlier session keeps the full account in its own file under `output/notebook/` and points there from the report, as [Taking a task over](taking-over.md) describes. This lets others check and reuse the work. Review judges a proof by what the calculation establishes. Neither the presence of this comparison nor the choice of method by itself determines a verdict.

If you delegate a computation, do this before assigning it. For further calculations an agent may decide to run, give it the same instructions. Have it work out the costs and alternatives before running and return the comparison and results in its final message so you can include them.

### Running and recovering a job

For a long run, direct progress and output to files under `work/`. Keep the command, code, inputs, range and process or job ID. Specify the arithmetic used, for example exact integer operations or floating point at a stated precision. You can wait or pursue other work. Use a blocking wait or the tool’s continuation facility so waiting consumes little CPU or memory. A shell that stops waiting may have left the job running. Recover its actual exit status and output before deciding to start another copy. Record what finished, what the result establishes and what remains unchecked.

In Codex, a command still running in the shell ends with the turn. Claude can keep the process alive for background work after you return, delaying the next turn until the work finishes or times out. Collect results you need within this turn. For a search or broker job, follow the recovery instructions in [The canon](canon.md) or [Lean](lean.md). The broker cancels outstanding compiles when your session ends.

To stop your own computation, use its process ID. If you lost the ID, identify the process by your session path and script name in its command line. Never stop processes by program name. A command like `Stop-Process -Name python` could stop the runner, broker and other sessions. For a Lean job or build, use the broker’s `cancel` command with its ID and then `wait` for the outcome.

## Delegating to sub-agents

When your CLI provides a native delegation tool, use it as your guides direct or when it helps your work. Claude offers a general-purpose agent. The runner disables native multi-agent work in its Codex launch command. If delegation is unavailable, follow the direct comparison procedure in [Taking a task over](taking-over.md) when continuing a task. An independent examination or sub-review still requires its own reader.

Give an agent the exact question, the material it should read, the scope of its work and the applicable user conditions, including later ones. Don’t assume it received your pack or messages. Specify English for its writing and a place under your `work/` for its files. You remain responsible for the work.

* For new mathematics, give the agent your search answers or ask it to search the canon first and read the answers in full.
* For Lean, supply the canon conventions, the broker array, your session ID, the relevant source paths and the estimation guidance in [Lean](lean.md). A compile belongs to your session even when the agent submits it.
* For computations, include the weighing and process instructions above.

Ask for findings in the final message, including the files and ranges examined and the locations of supporting evidence. An agent can save working artifacts such as scripts and data, but the CLI may refuse a report written to a file. If you need a report file, have the agent return the text and write it yourself.

When a guide asks for simultaneous delegations, start as many as your CLI allows. Give each remaining assignment to a new agent as a place opens. Wait for the answers within your turn. A native agent still working when the CLI process exits stops with it. Keep whatever results later readers need in your own files.

### Independent examinations

Peers and organizers use `commands.examine` for the mandatory advisory examination. Reviewers need two independent sub-reviews and use `commands.subreview` for each required model they can’t select in a fresh native conversation. [Examinations](examinations.md) explains the briefings, reports and recovery commands. These commands preserve the exchanges and record usage. A CLI you start separately bypasses that accounting.

## Literature tools

Use the servers configured for this instance. When scholarly-mcp is available, use it first. Its shared store lets you open a source an earlier session obtained by giving the recorded reference to `extract`. Follow [Literature](literature.md) for finding and verifying sources. If a source or tool is unavailable, record the limitation and try another appropriate source.

## Checking and ending

Before you finish, run `commands.check`. A pass prints `{"ok": true, "errors": []}` and exits with code 0. Read any error, correct the problem and check again. The check can stop at the first fault.

* For a producer, the check looks for filesystem links in `output/` and validates a `no_research` outcome and any availability report. It doesn’t assess the contents of the research report.
* For a peer or organizer, it checks the candidate or organization and requires a completed advisory examination report for the task.
* For a reviewer, it checks the assessment and supporting files. You are responsible for obtaining both independent reports and judging the evidence.

A pass tells you the output meets the checks for your role. It cannot decide mathematical correctness, the quality of the explanation or whether your task is complete.

For a producer or peer, follow [Retained work](retained-work.md) when the runner asks for an end decision.

For a reviewer or organizer, the host checks `output/` automatically when a turn ends normally, even if you haven’t run `commands.check` yourself. It can also do this when Claude cuts a response short at its output limit. If the files pass, the session can end before you get another turn.

If the runner warns that the conversation is filling up and you need another session to finish, follow the warning to hand over the task. A valid handover takes priority over the output check. If the conversation itself runs out of room before you can hand over, a new session continues from the files that survived.
