# Tools and working files

Your role guide explains the mathematical work you own. This guide explains the means that serve that work. It covers the commands you run, the files of your session folder, the messages that reach you during a turn, coordination with other sessions, computations and delegation, and the check you run before you finish. The commands that read and search the canon are described in [The canon](canon.md), and the service that compiles Lean is described in [Lean](lean.md).

## The commands

Every command you run is an entry of `commands` in your `input.json`. Your pack shows all of that file, so take the values from the pack. The file itself is data for the programs you call. Each entry is an argument array that holds the actual locations of the interpreter and the script together with your own identifiers, and the forms shown in the guides explain what the commands do. Pass the entries of an array to the process as separate arguments, replace a placeholder such as `<file>` or `<question>` with your value, and append any further arguments after the last entry.

The table says which entry serves which purpose, which roles use it and where it is described. A command given by a role it does not serve is refused with the reason.

| Entry | Who uses it | What it does | Where it is described |
|---|---|---|---|
| `updates` | every session | Returns the current revision, the board, the questions, the concerns and your messages. | "Current research and coordination" below |
| `canon` | every session | Reads the canon. It prints the frontier, the view of an element, the listings and the index, the questions and the log of changes, makes a copy of the library to build against, and runs the blind descent test. | [The canon](canon.md) |
| `search` | every session | Searches by meaning the canon and the work that is not yet published, and writes a separate answer for each question you ask. | [The canon](canon.md), "Searching the canon by meaning" |
| `lean` | every session | Compiles Lean through the broker of the instance. | [Lean](lean.md) |
| `work` | attempt, peer | Writes the description of your task's work that the board shows. | [Describing your work on the board](work.md) |
| `question_lease`, `question_wait`, `question_take`, `question_release` | explorer | Takes the lease of a question, waits for it, takes the question, or gives up the place. | the explorer's role guide |
| `message` | every session | Sends a coordination message to another session. | "Messages" below |
| `submit` | attempt, explorer, formalizer | Gives a finished part of your work to a peer while your task goes on. | [Retained work](retained-work.md) |
| `prepare` | peer, organizer | Applies your candidate to a copy of the current canon, compiles it and writes the receipt. | [The candidate change](change-format.md), and for an organizer [Organizer output](organizer-output.md) |
| `verify` | review of a candidate | Compiles the frozen candidate on the current canon. | the review's role guide |
| `examine` | peer, organizer | Commissions the adversarial examination of your output in a fresh conversation. | [Examinations](examinations.md) |
| `subreview` | review | Runs an official sub-review on a model that your own CLI cannot select. | [Examinations](examinations.md) |
| `check` | every session | Checks the structure of your output before you finish. | "Checking and ending" below |

## Files you work with

**Your session folder.** Use `work/` for scratch mathematics, Lean files under development, computations and intermediate artifacts. Use `output/` for what the next reader of your work receives, which is the retained report of a producing session or the output of your role. Your role's guides give the entry file and the fields of that output. Keep your files, and any caches that your programs generate, inside your own session folder. The runner preserves `pack.md`, which is your starting context, `input.json`, the copies of the guides under `context/`, and your CLI conversation as far as it is available. `inbox/` receives the coordination messages sent to you. The folder also holds files that the runner writes and you leave as they are, such as `GO`, `launch.json` and `process.json`, through which the runner starts and watches your session. Once you have run `examine` or `subreview`, it also holds `external-usage.jsonl`, in which those commands record what the conversations they launched used, and which you do not write either.

**Messages during a turn.** The runner can hand you a message while a turn is running. The message arrives together with the results of your tool calls, where the CLI presents it as additional context from a hook. Its first line says whether it comes from the runner or from the operator of this research. The runner keeps such messages in `messages/`, and you receive each one without opening that folder.

The runner sends two kinds of message of its own. The first comes when your conversation is nearly full. It asks you to decide how your session ends and, where your work is to go on, to hand it over to a new session of your role. The message says what to write, and [Retained work](retained-work.md) describes the hand-over under "Handing a task over to a new session". The second comes when a search of the canon that was started from your session folder has ended after the command that started it was itself ended before it could print the result. That message says where the answers are, or with what error the search ended, and it asks nothing else of you. [The canon](canon.md) describes it under "How the answer reaches you".

A message from the operator can carry something the user said after your launch. It may be a condition that the sessions launched from then on also receive as an input, or an instruction for your session alone. Where the message gives words of the user, marked as the user's, those words are from then on the latest of your user conditions. Follow them in the work you still do, and do not redo finished work for their sake. What the operator wrote around them explains them, as the common introduction says of a user condition under "Using information as the research develops". A message from the operator that holds no words of the user is information for your judgment.

**Reading a file in full.** Read every document that you are asked to read in full. A file-reading tool can return only part of a file while it reports success. A tool that shows a long output can show its beginning and its end with a marker between them that looks like the end, and leave out the middle. Any part of a document can hold the fact that decides your next step, so when a tool shortens what it returns, read the omitted ranges in consecutive portions before you treat the document as read. This holds for the guides, for a report you take over and for every answer of a search.

**Long texts and the shell.** A shell command that carries a long text can fail before any part of it runs. The tool then returns nothing but a single line, either `unexpected EOF while looking for matching` followed by a quotation mark, or `syntax error: unexpected end of file`. Commands that write a long file through a here-document have ended in this way. The message points at the quoting or at the syntax, but when a long command ends with such a line the cause is its length, and changing the quotes does not help. Write a long text, such as a Lean module, a script, the request files of a search or a part of your report, with your file-writing tool, and keep the shell command short. If a command ends with such a line, treat it as not run. The files it was to write are not there, and the search or the build it was to start has not started. When the command ran in the background, the line appears only in the file that holds its output.

**Paths that later readers can use.** Working paths can be absolute when you invoke tools. What a later reader needs has to be in the canon. State the mathematics as elements, publish the files a record relies on as its evidence, or cite a stable published source. A producer's private working file cannot support the work of another session, because such a file is no part of the canon and later work rests on what is published. A path into the `work/` folder of a session does not last either. Once the work of a session that has ended has been processed, the runner packs that folder into `work.tar.xz` in the session folder and removes it. If your own work goes on using something from there, such as a script or its data, keep a copy in your own `work/`.

## Current research and coordination

`commands.updates` returns the research as it stands now, in these fields.

- `revision` is the revision of the canon, and `root_state` the state of the root.
- `board` is the work under way. Each row is a pipeline that has not finished, with its role and stage, its producing session, the current description of its work under `work`, the elements the work bears on, and for an exploration the question it holds. A description gives the `objective`, the `investigation`, the `elements` it names and the `session` that wrote it.
- `questions` gives each question with its state, the sessions that hold it and whether it is free, and `question_leases` the leases of questions.
- `availability_snapshot`, for an attempt, is the token that the attempt's role guide explains.
- `concerns` are the reported challenges to proofs, and `comprehensive_reviews` the comprehensive reviews that wait or are at work.
- `messages` are described under "Messages" below.

Ask for updates at natural pauses in your work, before you write or rewrite the description of your work, and before you finish.

### Messages

To coordinate with another session, write a short message file in your session folder and run `commands.message` with the recipient's session ID and that file. Delivery creates a file in the recipient's inbox. It does not establish that the recipient has read it.

The board, the unpublished work that a search reads, and these messages together let you judge whether the work you are doing, or are about to begin, would reproduce essentially the same mathematics as another investigation. A description on the board reserves nothing, and two sessions can fruitfully pursue the same objective. When you find that two lines of work are heading toward the same mathematics, for instance the same auxiliary theory under different names, tell the other session and agree how to proceed, such as who develops which part. Record the agreement in what you leave, and write your description again where it changes your investigation. An organizer that sees a genuine opportunity for two sessions to help each other can bring them together in the same way.

Use messages for facts about coordination and for pointers to published elements or to work that a search can read. Mathematics that another session has not yet published cannot serve as a premise of your work. A message or a search hit tells you that the work exists and where it stands, which is what coordination needs.

The `messages` that `commands.updates` returns are the files in your own inbox and, for a producing session and a peer, the coordination messages in the inboxes of the sessions that held the same work before them, each marked with that session's ID under `to`. Those sessions are the ones that handed the task over to a successor, the producing session whose work a peer took over, and the earlier peers. A coordination message carries the sender's session ID under `from` and its text under `text`. A notice that the runner places in your inbox at a publication carries the publication's `event`, `kind` and `revision` instead of a sender. It tells you only that the canon changed at that revision, and it stays in the list after you have read the change. Every publication leaves such a notice, except the operator's publication of descriptions, which changes no element.

A reviewer reads only the reviewer’s own inbox. A message addressed to the producer after its candidate reaches review can still reach a later peer if the work returns to a peer in that pipeline. The reviewer does not receive that message. The candidate under review is frozen, so what the message was meant to settle can be settled only in your own work.

## Other computations and literature tools

Use the shell, file and search tools of your CLI for the mathematics. Before you run a computation, do what the common introduction asks under "Weighing a computation before you run it". For a long computation, write its progress and its final output to files in your session folder and note its process or job identifier. When a shell tool stops waiting, recover the actual exit and output through the continuation mechanism of the tool. In a Codex session a command that the shell tool is still running ends when your turn ends, so wait within the turn for a result you need. Starting a second copy of a computation that is still running obscures which input produced which result. While you wait for a computation, do not spend processor time or memory on the wait, as a loop that polls for the result does.

End a computation you started by its process ID, never by its name. A command that selects processes by image name, such as `taskkill /IM python.exe`, `Stop-Process -Name python`, `Get-Process python | Stop-Process` or `wmic process where "name='python.exe'" delete`, ends every process of that name on the machine. The runner, the Lean broker and the host of each session all run as `python.exe`. A session's host is the process that launched that session's CLI and stays alive for the whole session, and when it ends, the system ends that session's CLI and everything the session started. Choosing another name, such as `lean.exe` or `claude.exe`, changes nothing, because other sessions run processes of the same names. Use the process ID that you noted when you started the computation. If you did not note it, find the process whose command line contains your session folder and the name of your script, and end that one.

The external tools available to you are the servers explicitly configured in this instance. The literature server scholarly-mcp is normally one of them. [Literature](literature.md) explains how to use it and which sources it offers. The server keeps what it retrieves in one store that every session on the machine shares, so an item that an earlier session retrieved can be read with `extract` from the reference that session recorded. If a tool or a source is unavailable, record the limitation and use another available source where appropriate. A tool in the operator's personal configuration is not part of your session.

## Delegating to sub-agents

A Claude session has the CLI's own tool for launching sub-agents. Its general-purpose agent is available, and the agent's model and effort can be chosen at launch. A Codex session delegates with the tool for launching agents that its CLI provides. A sub-agent runs as part of your session. It works in your session folder, its files belong to your retained work, and a Lean compile it submits carries your session ID, so the broker treats it as a submission of your session. Where one of your guides asks for a delegation, make it as that guide says. Otherwise you may delegate whenever it serves your work. In every case you remain responsible for everything a sub-agent produces.

A sub-agent's final message comes back to you as the result of the delegation, and that message is its report. The CLI refuses a sub-agent that tries to write a report or its findings to a file and tells it to put the content in its final message, so ask for the report there. In a Claude session the report is kept in the CLI stream of your turn, and once your session has ended the agent's whole conversation is kept with your session's transcript. In a Codex session the report is kept in the record of your own conversation, and nothing else of the agent's conversation is kept. Ask an agent there to say in its final message which files it read and how far, and the file and the lines of each thing it found. Files that a sub-agent makes as part of the work itself, such as a script and the output of a computation, go under `work/`. The CLI has also refused a file that is itself a report, such as the `report.md` of a submission folder. Where an agent prepares such a text, have it return the text in its final message and write the file yourself.

A sub-agent is launched in the background. The launching tool returns at once, and the agent goes on working while your turn continues. It belongs to the CLI process of that turn and ends when that process exits, whether or not it has finished. The Claude CLI does not exit the moment your turn ends. While an agent is still at work, it waits for a limited time, an agent that finishes during the wait starts your next turn, and at the limit the CLI stops the agents still at work and exits. The Codex CLI exits when your turn ends. A result you need from an agent therefore has to arrive before you end the turn, so wait for it within the turn. A CLI can also limit how many agents are at work at one time. Where a guide asks you to launch more agents together than your CLI allows, launch as many as it allows, and launch each of the others when one of those has answered, so that every agent still receives the single piece of work the guide gives it.

A sub-agent begins with nothing but what you hand it. It has not read the guides in your context or the user conditions of this instance, so your briefing has to carry whatever in them bears on the work you delegate:

- The conditions that govern the judgment you are asking for.
- That everything is written in English.
- That its own files go under `work/`.
- If the agent will write Lean, the conventions of the canon.
- If the agent will read the imported library, the folders in which its sources lie, which [Lean](lean.md) gives.
- What the canon holds on the mathematics the agent is to work out, as the answers of your own search or as a search the agent is to make itself, which the common introduction asks of sub-work under "Building on what already exists".
- If the agent may run computations, the paragraph above on ending processes, and what the common introduction asks before a computation is run, under "Weighing a computation before you run it".

### A fresh conversation on another model

Two commands launch a model in a fresh conversation of its own CLI and keep the record of that conversation in your session folder. With `commands.examine` a peer or an organizer commissions the adversarial examination of its output. With `commands.subreview` a review runs an official sub-review on a model that its own CLI cannot select. [Examinations](examinations.md) describes both, including how long they take and how to continue one whose command was ended. Such an examiner shares nothing of your conversation, and that independence is what it is for. The transport check counts an adversarial examination only when `commands.examine` made it.

What the conversations of these commands use is recorded in your `external-usage.jsonl` and counted in the usage of the research. What a sub-agent of your own CLI uses is counted with your session. A CLI that you start yourself by other means is counted nowhere.

## Checking and ending

Run the transport check, `commands.check`, against your own session folder before you finish. It prints `{"ok": true, "errors": []}` and exits with code 0 when your output passes. What it examines depends on your role:

- For an attempt, an exploration and a formalizer, it checks that `output/` contains no filesystem links and, for an outcome that reports no research, the conditions of that outcome. It does not read the report, so a passing check says nothing about whether the report is complete.
- For a peer and an organizer, it checks the candidate or the organization as their guides describe, and it reports a fault until an adversarial examination of the output has ended with a report.
- For a review, it checks the assessment and the folders that its guides describe.

A failure names what to fix, such as a field, a missing file, or a candidate that was not prepared or was edited after it was prepared. The check stops at the first fault it meets, so run it again after each correction until it passes. It proves no mathematical statement and does not judge the quality of the exposition.
