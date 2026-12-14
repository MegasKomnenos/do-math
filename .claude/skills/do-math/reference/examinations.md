# Examinations in a fresh conversation

Who is asking determines what the report can do.

| Your role | What you need | How to obtain it |
|---|---|---|
| Peer | An independent examination while you can still change the candidate | `commands.examine` with a mathematical briefing |
| Organizer | An independent study of the research followed by an examination of the entire proposal | `commands.examine` with an optional briefing for the second stage |
| Lead reviewer | Two independent reports on the full assignment before your own verdict | Use a fresh native conversation where it can run the required model and effort. Use `commands.subreview` for each other report. |

## Before submitting a peer or organizer proposal

Commission one adversarial examination of your substantially complete work. This applies to every peer, including intake, a repair or reconciliation, and to every organizer, even one proposing no edits. An examiner with no part in the work can spot an assumption you have stopped noticing or a whole subject that is missing.

A peer must have developed the mathematics, assembled the texts and successfully prepared the candidate. An organizer must have written `organization.json` and prepared any change to the canon. The command checks for `change.json` from a peer or `organization.json` from an organizer. Only you can judge whether the examiner will see the substance of the work. A reading of an early draft cannot do that job.

### What to put in the briefing

The command supplies the instance root in words and Lean, any local goal by name, the user inputs from launch, commands for the canon, search and Lean, and paths to guides. Include relevant later instructions in the briefing. Give paths the examiner can open from its own working folder.

**Peer.** Explain the problem, where the investigation stands and what the candidate proposes. Identify the definitions, elements and sources needed to judge it. Supply the relevant conditions, such as a repair request, conflicting versions or operator material. Leave your own assessment, suspicions and proposed checks out. The examiner may pursue any issue it finds in your contribution. You and the official reviewer are responsible for checking the entire candidate against the original work.

**Organizer.** The examiner first studies the research independently and reports its understanding. Only then does the command present your output and any briefing in the same conversation. Use that briefing for context the proposal needs. Keep it separate from the first study. The examiner considers the whole proposal, including what a reader can learn from the account of `q0`, what the sources establish and what the account overlooks or overemphasizes.

### Run the examination

Write the briefing outside `output/`. Replace `<file>` at the end of `commands.examine` with its path. An organizer without a briefing removes both `--brief` and `<file>`. Use forward slashes in shell paths. Each new call without `--resume` creates a numbered folder under `work/examinations/` in this session.

The command tries `settings.adversarial_models` in order, each at its configured effort. The default is GPT-6.2-Sol at `xhigh`. If necessary it tries your own model and effort in a fresh conversation, unless that combination was already tried. A block, launch failure, refusal or missing final message can take it to the next choice. If no choice produces a report, the examination remains outstanding.

### Use the report

Keep the material stable while the examiner works. Follow the waiting and recovery instructions below. Read the full report and, for an organizer, the examiner's initial understanding as well.

Check each finding at the source. Correct genuine defects, test the corrections and keep work you can defend against an objection. Explain any unresolved issue and its grounds in the change or organization description. An organizer who rewrites the account should check each revised claim against its sources again and compare with the previous account for lost qualifications or information.

Repeat the blind descent test for changed descriptions and prepare any revised change again. Decide whether substantial new work or a difficult remaining issue warrants another examination. The report is advice. It confers no verdict or veto. The peer's candidate still receives full official review. The organizer's output goes to publication without that further review.

### When you continue a task

A completed advisory examination in a session listed in `task.continues` or `task.previous_partial_sessions` counts for this task. Recover `work/examinations/<number>/report.md` and the earlier session's account of what it did with the findings. Follow [Taking a task over](taking-over.md) for retrieval from earlier sessions. Judge what has changed since the examination. The transport check can recognize a completed report without knowing whether the examiner saw the substance of the current proposal.

An unfinished examination in another session is no report. The number used by `--resume` belongs to the current session. If the task still needs an examination, commission it here.

## Official sub-reviews

For every candidate and comprehensive assignment obtain both reports, one from `claude/claude-opus-5-5` and one from `codex/gpt-6.2-sol`, each at `end_check.effort` in your `launch.json`. A required report has no substitute. This holds even if you run on one of those models yourself.

Use the same full briefing for both. Your role guide specifies the material and judgments. Include absolute paths and complete commands. The external command supplies a working folder, independence and reporting instructions. The briefing supplies the research context. Keep the two conversations independent and give each its own folder under your `work/`.

When a native tool can launch a fresh conversation with the required model and effort, give it the briefing and its folder. Obtain the complete report in its final message. When the native route is unavailable, use `commands.subreview` from `input.json` for that model. Replace the three placeholders.

| Argument | Value |
|---|---|
| `--model <model>` | The full identifier above |
| `--folder <folder>` | A new or empty folder under `work/`, such as `work/sol` when running from your session folder |
| `--brief <file>` | The file containing the briefing, outside both sub-reviewers' folders |

The command uses your `launch.json` value of `end_check.effort` by default. Keep that setting. It runs only the specified model. Its conversation works in a numbered folder inside the folder you supplied. The command saves the final message as `report.md` at the top of the supplied folder. Check that each report covers the entire assignment. A successful invocation can still leave part of the review undone.

## Waiting, interruptions and retries

`commands.examine` and `commands.subreview` both wait for the result and can take hours. Allow the longest suitable shell timeout. In Claude follow a background command to its output. In Codex save the output and wait on the running command within the turn. You can work independently in the meantime. Check whether the command itself is still running before you retry.

On success both commands print JSON with `ok: true`, the `examination` folder, `report` and `examiner`. For an organizer, `understanding` points to the first stage. The folder keeps `examination.json`, the briefing if supplied and the attempts. The `tried` list gives their outcomes. A failed call can exit with 1 and an `error`. Read the reasons and observe any provider reset time.

**Advisory examination.** Replace the final `--brief <file>` entries of the original array with `--resume <number>`. For an organizer that omitted the briefing, append those two resume entries. This retains the original briefing. If every choice failed, it retries from the first. After an interruption it tries to recover a report or continue the conversation. It can stop a lingering examiner process, so use it only after the original command has ended. If the CLI never announced a conversation, the command starts again on that model. A completed examination returns its existing result.

**Official sub-review.** Repeat the command with the same folder, model and briefing to continue after an interruption or retry a failed attempt. A completed call returns the saved report. If the briefing changes or a completed return lacks the required examination, use a new folder for the new call. Recover or repeat a missing native review on the assigned model. Keep the other completed report. If either report remains unavailable, record what is missing and why in `work/report.md` and leave the assessment unfinished. A passing file check cannot supply the missing judgment.
