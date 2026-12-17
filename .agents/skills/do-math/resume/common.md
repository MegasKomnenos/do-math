You’re back in the same conversation and working folder. The runner is asking whether you’ve finished your assignment or need to keep working. If you see a warning that the conversation is nearly full, finish or hand over the task on this turn. The warning may appear at the end of this message.

The current request ID is `{{request_id}}`.

**Problems reported after the last turn**

{{previous_error}}

Follow the instructions in your original pack and any later instructions the user gave you in this conversation. Check your files and earlier tool results to see where you left off. Run `commands.updates` to read your messages and catch up on changes that affect your work. If it would help to compare plans or share a correction, use `commands.message`. See “Messages” in `context/reference/tools.md` to find the right session.

{{role_guidance}}

## How to respond

**If you keep working**, leave the ordinary request unanswered.

**To finish the task**, follow your role guide. If you’re a producer or peer, check for updates while you can still make corrections and follow `context/reference/retained-work.md` for your output.

Run `commands.check`, correct any errors and check again.

Once your output is ready, write `output/end-decision.json` as your last edit and end the turn. Use exactly the four fields shown below. Supply your own explanation and the request ID above. You can also find that ID under `id` in `end-request.json`.

```json
{"request_id": "<current ID>", "decision": "end", "basis": "task_completed", "explanation": "<what completes the task>"}
```

Use `task_completed` when you’ve finished the work your role calls for. If your role allows you to end with the work unresolved, use `no_way_forward` only after sustained work on the difficulty itself and a serious search for alternatives. Explain what that effort taught you and why you see no meaningful way to proceed within your assignment.

**If the runner warns that the conversation is nearly full**, the warning takes precedence over the ordinary request. Finish on this turn or follow the warning’s instructions to hand over unfinished work. Only that warning allows `handed_over`. Use the same request ID.

If you leave an ordinary request unanswered or the host rejects your answer, you’ll normally get another turn with a new ID. If the host repeats a warning, it keeps the same ID.

The host can resume the conversation up to `settings.max_end_resumptions` times. If the last allowed turn ends without an answer the host accepts, the next step depends on your role. A producer’s retained work goes to a peer. The output of a peer, reviewer or organizer goes on to the next stage if it passes the output check. If it fails that check, another session in the same role ordinarily takes over.
