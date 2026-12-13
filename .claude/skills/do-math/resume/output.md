{{role_guidance}}

Your previous turn ended, and the transport check of your session does not yet accept your output.

Problem in the previous turn: {{previous_error}}

The CLI process of your previous turn has exited. A sub-agent that was still at work ended with it. What it had already written under `work/` is still there, and the rest of its work is lost. An examination that you started with `commands.examine`, or a sub-review that you started with `commands.subreview`, and that had not finished is left where it stood. `commands.examine` with `--resume <number>`, or `commands.subreview` given again with the same folder, continues it, as `context/reference/examinations.md` describes. This conversation, your files and the results of your earlier tool calls are as you left them. Your assignment, your instructions and your working directory remain in force, and your pack is the first message of this conversation. Obtain the current research updates with `commands.updates`.

Complete the output that your role guide and its output reference describe, and run the transport check. The session is finished when that check passes. A result you still need from a sub-agent, an examination or a sub-review has to arrive before you end this turn, so wait for it within the turn.
