You’re back in the same conversation and working folder. The runner is asking whether you’ve finished your assignment or need to keep working. If you see a warning that the conversation is nearly full, finish or hand over in this turn. The warning may appear at the end of this message.

The current request ID is `{{request_id}}`.

**Problems reported after the last turn**

{{previous_error}}

Follow your original pack and any later user instructions you received in this conversation. Check your files and earlier tool results to see where you left off. Run `commands.updates` to read your messages and catch up on changes that affect your work. When it would help to compare plans or share a correction, use `commands.message`. See “Messages” in `context/reference/tools.md` to find the right session.

{{role_guidance}}

## How to respond

**If you keep working**, leave the request unanswered until you’re ready to finish or hand over. Before starting each new piece of mathematics, use `commands.search` to see what others have already done. Phrase your question using the canon’s terms, names and formulations wherever you can. Read the answers in full and check the sources. Before developing a missing result or method, look in the available literature too. Build on what applies and work out what you still need.

**To finish the task**, follow your role guide and `context/reference/retained-work.md`. Producers leave a report and outcome for their peer. Peers leave a candidate for review. Check updates once more while you can still make corrections. Run `commands.check`, correct any errors and check again.

Once your output is ready, write `output/end-decision.json` as your last edit and end the turn. Use exactly these four fields, with your own explanation and the request ID above. You can also find that ID under `id` in `end-request.json`.

```json
{"request_id": "<current ID>", "decision": "end", "basis": "task_completed", "explanation": "<what completes the task>"}
```

Use `task_completed` when you’ve finished the work your role calls for. If you’re ending with the work unresolved, use `no_way_forward` only when your role guide allows it. In that case, explain what you learned from sustained work and a serious search for alternatives, and why you see no meaningful way forward within your assignment.

**If the runner warns that the conversation is nearly full**, the warning takes precedence over the ordinary request. Finish in this turn or follow the warning to hand over unfinished work. Only that warning allows `handed_over`. Use the same request ID.

The host collects the decision file after each turn. If you leave an ordinary request unanswered or the host rejects your answer, you’ll normally get another turn with a new ID. A repeated warning keeps its ID.

The host can resume the conversation up to `settings.max_end_resumptions` times. If the last allowed turn ends without a valid answer, a producer’s retained work goes to a peer. A peer’s candidate goes to review if it passes the output check. If it fails, another peer takes over.
