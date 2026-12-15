You’re back in the same conversation. Here’s what the host reported at the end of your last turn.

{{previous_error}}

Check your files and earlier tool results to see where you left off. The output check can stop at the first error, so compare what you’ve done with the full assignment before deciding what remains.

The host checks `output/` whenever a turn ends normally. It can also check when a Claude response reaches its output limit. If the files pass the check, the session can end even if you still have work to do. Check what’s already in `output/` before revising your submission and keep drafts under `work/`.

Follow the instructions in your original pack and any later instructions the user gave you here. Run `commands.updates` to read your messages and check for publications that affect your work. Use `commands.message` to share relevant evidence while other researchers can still act on it. See “Messages” in `context/reference/tools.md`.

{{role_guidance}}

## Finish or hand over

When you’ve finished the work, run `commands.check`, correct any errors and check again. End the turn with the files you intend to submit. The runner can queue your work for publication without giving you another turn.

If the runner warns that the conversation is nearly full, follow the warning’s instructions on this turn. The warning may appear at the end of this prompt. Write `output/end-decision.json` only to hand over unfinished work.
