You’re back in the same conversation. Here’s what the host reported at the end of your last turn.

{{previous_error}}

Use your files and earlier tool results to see how far you got. The output check can stop at the first error. Compare the work you’ve done with the full assignment before deciding what remains.

The host checks `output/` whenever a turn ends normally and can also check when a Claude response reaches its output limit. A pass can end the session even if you still have work to do. Check what’s already in `output/` before revising the submission and keep drafts under `work/`.

Follow your original pack and any later user instructions you received here. Run `commands.updates` to read your messages and check for publications that affect the work. Use `commands.message` to share relevant evidence while other researchers can still act on it. See “Messages” in `context/reference/tools.md`.

{{role_guidance}}

## Finish or hand over

When the work is complete, run `commands.check`, correct any errors and check again. End the turn with the files you intend to submit. The runner can queue your work for publication without another turn.

If the runner warns that the conversation is nearly full, follow the warning in this turn. It may appear at the end of this prompt. Write `output/end-decision.json` only to hand over unfinished work.
