You’re continuing the same conversation in the same working directory. Your pack is still the first message. Follow its instructions and any later user conditions you received here. Run `commands.updates` and check what has changed since your last turn.

The runner is asking you to decide whether your task is finished. Its request ID is `{{request_id}}`.

**Problem reported after the previous turn**

{{previous_error}}

{{role_guidance}}

## Answering this request

Apply your role guide to the task as a whole. Unless the runner warns that the conversation is filling up, keep working here without a decision file while the task is unfinished. Before starting a new piece of mathematics, use `commands.search` and read each answer it returns in full.

If you resume research on an attempt, exploration or formalization after writing a normal `output/outcome.json`, update `output/report.md` as you resume. If that research is interrupted after changes only in `work/`, the runner may send it straight to a peer on the strength of the earlier outcome.

See “Continuing an attempt, exploration, formalization or peer session” in `context/reference/retained-work.md` for the full procedure. If your role calls for an end decision and you’re ready to finish, complete your role’s output and run `commands.check`. Then write `output/end-decision.json` with exactly these fields, using the current ID from this message or `end-request.json`.

```json
{"request_id": "<current ID>", "decision": "end", "basis": "task_completed", "explanation": "<grounds for ending>"}
```

Use `task_completed` when you’ve done what your role calls for. An unresolved ending on `no_way_forward` requires a sustained effort on the problem and a serious search for other ways forward. Explain what you established, what you ruled out and why you see no meaningful direction left within your assignment. Difficulty or an uncertain outcome alone gives no such grounds.

Only a message from the runner about the conversation filling up opens a third option, `handed_over`. If you receive that message, including at the end of this prompt, follow it to close this conversation with care.

Normally, ending a turn without a decision brings another request here. Use the ID on the request you’re answering. The runner removes the decision file after each turn. At `settings.max_end_resumptions` the session ends even without a decision. The work of an attempt, explorer or formalizer then goes to a peer. A peer’s candidate goes to review if it passes the transport check and to a replacement peer otherwise.
