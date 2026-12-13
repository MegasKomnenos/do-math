# Examinations in a fresh conversation

Use `commands.examine` as a peer or organizer to seek advice while you can still change your work. Use `commands.subreview` as an official reviewer when your CLI cannot select a required model for an independent sub-review. Both commands start a fresh conversation, wait for the report and preserve the exchange in your session folder.

## The adversarial examination of your output

Every organizer and every peer commissions an examination. This includes peers working on submissions, intake, repairs and publication conflicts.

### What it is for

A reader encountering the contribution for the first time can spot an assumption you have come to take for granted. The reader may find a gap in an argument, an inaccurate description, a difference between a Lean statement and its record, an unnecessary hypothesis, a result already in the canon or useful mathematics the output leaves out. The examiner may pursue any issue that bears on the contribution.

The examiner's findings are advisory. You weigh each one, settle it at the source, investigate further where that is needed, and decide what to change and what to leave as it stands. The examiner has no say in acceptance, and the official review keeps its full procedure and authority whatever the examination found.

### When to commission it

Commission the examination once the contribution is substantially complete. A peer should have prepared the candidate. An organizer should have written `organization.json` and prepared any changes to the canon. The command checks for `change.json` from a peer or `organization.json` from an organizer. You judge whether the work is ready to examine.

One examination is mandatory. Until a report arrives, the transport check reports a fault and a peer cannot end by its own decision except by handing the task over. You decide whether to seek a further opinion, for instance when a correction leads to substantial new mathematics.

### What the examiner is given

The command supplies the root in words and Lean, the user’s conditions, the commands for reading and searching the canon and compiling Lean, and the paths of the guides in `context/reference/`. The examiner receives a working folder, instructions for reporting, and access to your output. It may change files only in its own folder and must copy any script there before running it.

**Peers** must supply a briefing with `--brief <file>`. Give the mathematical problem, where the work stands, the intended contribution, relevant definitions and results, and conditions such as a repair request. Name the elements the examiner needs. Leave your own assessment, suspicions and proposed checks out of the briefing. The examiner should encounter the output independently.

**Organizers** may omit the briefing. Your examiner first investigates the research independently using the canon, index, log and board. The examiner records its understanding before the command reveals your output and any briefing in the same conversation. This gives the examiner grounds for noticing a missing subject or misplaced emphasis. It reads the account of `q0` on its own terms, checks its claims against their sources and compares its coverage with the research. It also examines the rest of your proposals, including descriptions, module changes, newly public lemmas, consolidation and question merges. Use the briefing for context the output alone cannot supply.

### Giving the command

`commands.examine` in your `input.json` is an argument array that ends with `--brief <file>`. Replace `<file>` with the path of your briefing, written with forward slashes; an organizer that gives no briefing leaves out the last two entries. The command starts a new examination, numbered 1, 2 and so on, in `work/examinations/<number>/` of your session folder.

The command can take hours. In Claude, give Bash the longest timeout available. A command that runs past it can continue in the background. In Codex, save the printed result to a file and wait on the running command. You may continue other work in the meantime. Keep the material under examination stable until the report arrives. Read and consider the report before you submit. You can then revise your output without automatically commissioning another examination.

The command prints JSON. On success, `ok` is true, `report` gives the path to the report and `examiner` gives the model and effort. For organizers, `understanding` points to the account written before the examiner saw the proposed output. Read both texts in full where both are present. The `tried` list records the outcome of each attempt.

### Which model examines

The command tries `adversarial_models` in order, at the effort specified for each. The default list contains GPT-6.2-Sol at `xhigh`. It moves on if the runner has blocked the model or its provider, the CLI cannot start, the provider or model refuses the conversation, or the call ends without a final message. If no configured choice is available, the command tries your own model and effort in a fresh conversation.

### When the examination does not finish

When no model gives the examination its report, the command prints `"ok": false` with an `error` and exits with 1. `examine --resume <number>`, the same array with `--resume <number>` in place of `--brief <file>`, tries the models of that examination again from the first, with the briefing it was given.

When the command itself is ended before the examination finishes, because your turn ended or your shell's limit stopped it, the examination is left where it stood. `examine --resume <number>` continues it: it ends the examiner's CLI if that still runs, reads a report the examiner may have given in the meantime, and otherwise resumes the examiner's conversation and asks it to finish. An examiner that had not yet announced its conversation is started again on the same model.

### Weighing the findings

Check the grounds for each finding. Correct genuine problems and verify the corrections carefully. Prepare the change again after editing. If you disagree with a suggestion, use your judgment. Explain unresolved issues and their grounds in the description of your change or organization so that later readers can assess them.

If you revised the account of `q0`, check each rewritten claim against its element again. Compare the new text with its predecessor. Look for lost qualifications and for information a researcher needs that would now survive only in the history.

### When you continue a task

An examination that an earlier session of your task completed counts for the task: the sessions that `continues` or `previous_partial_sessions` in your assignment names. Its report is `work/examinations/<number>/report.md` in that session's folder. Read it, together with that session's account of what it did about it. Whether the output has changed enough since then to call for an examination of your own is your judgment, as with any further examination.

## A sub-review on another CLI

This section is for a review. Your role guide says which two sub-reviewers examine your assignment, on which models, and what each briefing holds. Use your CLI's own tool for sub-agents where it can select the requested model in a fresh conversation. Where it cannot, give the sub-review to that model with `commands.subreview`.

Use the argument array `commands.subreview` from `input.json`. Supply the required model in `--model <model>`, a new directory under `work/` in `--folder <folder>`, and the file containing your complete briefing in `--brief <file>`. For example, you can use `codex/gpt-6.2-sol` and `work/sol`. The default effort is your own, recorded as `end_check.effort` in `launch.json`. To change it, append `--effort <effort>`. The command identifies the working directory and asks for an independent report in the final message, keeping the other reviewers’ folders closed. Supply the standards, material, elements, proposals and commands in your briefing.

An official sub-review uses exactly the requested model. The command waits and prints the result as `commands.examine` does. Read `report.md` in the sub-reviewer’s folder. If the call fails, inspect `tried` and respect any reset time. Repeat the command with the same folder to continue an interrupted conversation or retry on that model. Use a new folder if the briefing changes.

## What stays in your session folder

The examination folder contains `examination.json` with the request and attempts, any `brief.md`, the final `report.md` and, for organizers, `understanding.md`. Each numbered attempt has a working folder with the input and output of each CLI call under `turns/`.

What each examiner's conversation used is appended to `external-usage.jsonl` in your session folder, one line when a call of its CLI starts and one when it ends, so that the research's accounting includes it. You do not read or write that file.
