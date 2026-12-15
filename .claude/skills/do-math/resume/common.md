You’re back in the same conversation and working folder. The runner is asking whether you’ve finished your assignment or need to keep working. Check for a warning that the conversation is nearly full. It may appear at the end of this message. If you see it, finish or hand over the task on this turn.

The current request ID is `{{request_id}}`.

**Problems reported after the last turn**

{{previous_error}}

Follow the instructions in your original pack and any later instructions the user gave you in this conversation. Check your files and earlier tool results to see where you left off. Run `commands.updates` to read your messages and catch up on changes that affect your work. If it would help to compare plans or share a correction, use `commands.message`. See “Messages” in `context/reference/tools.md` to find the right session.

{{role_guidance}}

## How to respond

**If you keep working**, leave the request unanswered until you’re ready to finish or hand over the task. Before tackling each new piece of mathematics, use `commands.search` to see what others have already done. Use the canon’s terms, names and formulations wherever you can. Read the answers in full and check the sources. Before developing a missing result or method, look in the available literature too. Build on what applies.

If earlier approaches stalled, distinguish a step that someone ruled out from one they simply didn’t take. You may be able to pick up where they left off. If the known methods leave a gap, developing the ideas you need to fill it is part of the investigation. An unfamiliar idea can deserve sustained effort even if the first version fails.

Before running or delegating a mathematical computation, estimate the work from the code and the inputs you plan to use. Compare other ways to answer the question. Record the comparison even if you decide against the run. See “Weighing a computation before you run it” in `context/reference/tools.md`.

**To finish the task**, follow your role guide and `context/reference/retained-work.md`. Producers leave a report and an outcome for their peer. Peers leave a candidate for review. Check for updates once more while you can still make corrections. Run `commands.check`, correct any errors and check again.

Once your output is ready, write `output/end-decision.json` as your last edit and end the turn. Use exactly the four fields shown below. Supply your own explanation and the request ID above. You can also find that ID under `id` in `end-request.json`.

```json
{"request_id": "<current ID>", "decision": "end", "basis": "task_completed", "explanation": "<what completes the task>"}
```

Use `task_completed` when you’ve finished the work your role calls for.

If the work is still incomplete, use `no_way_forward` only when your role guide allows it. First work at length on the difficulty itself and search seriously for alternatives. If you still see no meaningful way to proceed within your assignment, explain what you learned from that effort and why you’re stopping.

**If the runner warns that the conversation is nearly full**, the warning takes precedence over the ordinary request. Finish on this turn or follow the warning’s instructions to hand over unfinished work. Only that warning allows `handed_over`. Use the same request ID.

The host collects the decision file after each turn. If you leave an ordinary request unanswered or the host rejects your answer, you’ll normally get another turn with a new ID. If the host repeats a warning, it keeps the same ID.

The host can resume the conversation up to `settings.max_end_resumptions` times. If the last allowed turn ends without a valid answer, the next step depends on your role. A producer’s retained work goes to a peer. A peer’s candidate goes to review if it passes the output check. If the candidate fails that check, another peer takes over.
