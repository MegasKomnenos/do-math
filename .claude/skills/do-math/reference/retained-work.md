# Retaining a session's work

An attempt, an exploration or a formalizer leaves its work for a peer, who takes the same line of work over and writes the change to the canon. What the producing session leaves is material and not a finished product, and the peer reads all of it, including the conversation. Two things make that material usable: a report that says where everything is and what it means, and Lean files in which the session's definitions and statements are written and, as far as possible, compiled.

## The report

Use `output/report.md` as the entry point to your retained work. Start it while researching and keep it current: while you are at work, this file is all that another session's search of the canon reads of your work, as it stands when that search begins, so a session about to build what you are building learns of it only from what the report says by then. And should your session be cut off, the report and your other files are what the session that takes your task up has of your work. The sections below make the important information findable; add mathematical subsections or companion files wherever the argument needs them.

| Section | What the next researcher needs |
|---|---|
| Current work | The statement under work, by its Lean name, the sections you registered or the question you hold, the current approach and what is being investigated now, with the argument in hand as far as it goes and the point at which it is still open. |
| Lean definitions and statements | Where your Lean files are. For each declaration you wrote: what it is meant to say, whether it compiles and against which revision of the canon, and, if it does not compile yet, what stopped it. |
| Mathematics | Arguments and completed intermediate steps, each with the elements of the canon it uses, by name; computations with their interpretation; literature used, with its application. |
| Results and evidence | What was established, its scope and evidence, and what remains observed, conjectural or unchecked. |
| Approaches and where they stopped | For each approach: the idea, what it established, and where it stops: at an obstacle you have shown, with what shows it and what that failure actually excludes, or where your work on it ended, with the step that would come next. |
| Remaining work and artifacts | What you would do next and why, what you saw and did not pursue with what would decide it, remaining obligations, and paths to code, data, logs and notes. |
| Where the index did not lead | Each element of the canon that you needed and that the descriptions you had read did not lead you to: the folder or the module whose description fell short, the element, and what you were looking for when you read that level. The section is left out when there was no such case. |

The last section answers what the common introduction asks under "Reading the canon". Give the purpose as you had it when you read that level, before you knew the element, because the organizer who repairs the description tests the new text on that purpose.

The peer turns this material into a candidate. It enters the cases of that last section as reports with its change. Your Lean definitions and statements become elements, each with a record that the peer writes, and your arguments become the proofs in those records. Your account of each approach becomes an entry among the approaches tried on the statement it was aimed at, and what an exploration came to understand enters the understanding so far of its question. Once your work is published, no search reads your report, as the common introduction says under "Turning a session's work into the canon", so what you leave unfinished reaches later sessions through these texts alone. A thing that you set aside in a sentence is carried on only if the sentence gives the peer enough to enter it: what the thing is, exactly, what you did with it, and whether you showed that it leads nowhere or left it at a step you did not take. You write no records or entries yourself, but you can leave, for each thing you found, what its record will need: what the statement says in words, why it holds, how its Lean form corresponds to the mathematics, and which elements its proof rests on. [The written texts of the canon](records.md), which your peer receives, describes those formats.

State mathematical dependencies where the argument uses them. Identify an element of the canon by its Lean name and explain how you use it. A reference for motivation or history is different from a premise.

Keep scratch work in `work/` and what the peer should treat as your results in `output/`, and link both from the report. Preserve corrected calculations and abandoned arguments when they explain what was learned. For a long computation, keep inputs, code, outputs and the actual execution result. For Lean, name the folder of your working copy and the files you added or changed, and say of each file what its last build returned. Do not label a compilation successful merely because a wait command returned.

## Working Lean files

You write and compile your own Lean in a copy of the canon's library, as [Lean](lean.md) describes under "Building against the canon and your own modules". To try a new proof of a statement that already exists, change the body of its declaration in your copy and leave its statement as it is.

When a publication adds something you need, check the canon out again and carry your own files over; say in the report which revision your files were last built against.

Hand on each new module as its file, copied into `output/lean/` at the path its module name gives. Hand on each new proof of an existing statement as a file in `output/replace/`, one file for each declaration and named after it, as `output/replace/col_sign.lean` is for a declaration `Parking.col_sign`. The file holds the whole declaration as it is to stand in its module and nothing of the module around it: the doc comment, any attributes, and `theorem <name> <statement> := <proof>`. Write the name as that module writes it, inside the namespace that is open there, because the text is put where the declaration stands in that module. Say in the report which imports the declaration's module gains with it. List all of these files in the report; the working copy stays in `work/`. The peer assembles the candidate from these and has it compiled as a whole on the current canon. Producing sessions do not prepare candidates, and the command for it refuses them. A declaration that does not compile yet is still worth handing on, with what stopped it.

## Submitting a part of your work while the task goes on

A task can last longer than its results should wait. While it lasts, what you have established stands in your report, where another session's search can read of it and where no proof can rest on it, since a proof names elements of the canon.

So a task does not have to end for a part of its work to be published. You can submit that part and go on. A **submission** is a folder that you prepare under `work/` and lay out as your `output/` is laid out: `report.md` at its top, the Lean files of the part under `lean/` at the paths their module names give, as "Working Lean files" above describes, and the files of evidence that a record will rely on. Where the arguments of the part stand in your notebook, the folder can hold a copy of those notebook files as well, under `notebook/`. Keep the folder to what the part needs, since it is copied whole. `commands.submit`, given that folder, hands a copy of it to the runner, and the runner launches a peer on the copy. That peer makes a candidate from it, a review judges the candidate, and what the review finds worth keeping is published, all as for the work of a session that has ended. Your own task is not touched by any of this: your sections or your question stay held, your report and your files stay as they are, your session goes on, and what you change in the folder afterwards changes nothing in the copy.

What you submit is what stands without the rest of your work: results that are proved, with their proofs; a definition that later work will use; a counterexample or a refutation; an approach that has run to a stop you have shown, or that you have left and will not take up again. What is still moving under your hands stays with you until it has come to rest. The time to submit a part is when it has come to rest, in the session that brought it there and knows it best. A session that takes a task over and finds results at rest that were never submitted submits them. Where it makes the check of the hand-over that [Taking a task over](taking-over.md) describes, it submits them after that check, which can bring a hypothesis of such a result, or a correction of it, that the hand-over lacks. A submission is one part that hangs together, of a size that one peer can check and state in one piece of work, and what else is at rest follows in the next one.

The report of a submission is written for a peer that is given nothing else of yours. It has no conversation of yours to read, and your own report and the other files of your task are not its source, so the folder holds in full what the table above asks for each thing in it, in the report itself or in a notebook file of the folder that the report names for it with the place: the statement in words and in Lean, the argument, the elements of the canon it uses by name, how far it is checked, and for an approach where it stops and of which kind that stop is. Say in it as well what the part belongs to, the statement or the question of your task, so that the peer can tell what the results are for.

Your own report then says what you submitted and when, with the names of its declarations. The session that takes your task on after you learns from that line what has already gone to a peer, and so does the peer of the task at its end, which builds on what the canon then holds of the submission, its elements and the approaches entered from it, and enters the rest with the work of the task. Until the submission is published, your own files stay as they are. Once the submission is published, its results are elements of the canon, under the names and in the modules that its peer gave them, which need not be yours. From then on you use them as you use any element: check the canon out again as "Working Lean files" says, name the published declarations in your own files, and take the declarations you submitted out of what you hand on at the end, since a candidate that adds a declaration the canon already holds is refused. Where review did not confirm a proof of the submission, or held it back, the element stands in the canon with that verdict and its reason, and the statement is work that remains like any other.

One submission of a task is in process at a time. The board lists it, under the role `submission`, from the moment the runner has collected it until its change is published or its review has decided that nothing of it is published, and `commands.updates` returns the board as it stands, with the runner's notice of each publication among its `messages`.

The board can list several submissions at once, and an entry does not say who submitted it. Yours is the entry whose `session` names a folder under `sessions/` of the instance in which the file `submission.json` gives, under `by`, the session of your task that submitted it and, under `request`, the name of the request file that `commands.submit` printed. The runner makes that folder when it collects the request, and the folder stays when the board no longer lists the entry. Where the runner could not take a submission up, it makes no such folder, and you submit the part again. Where the folder is there and the board does not list the entry, the submission has been dealt with: its change is published, or its review has decided that nothing of it is published.

The command refuses a second submission while the first is in process. It also refuses a session whose role is not attempt, explore or formalizer, a folder outside your session folder, a folder without a `report.md` that holds text, and a folder that holds a filesystem link.

A submission carries no section and no question. Its peer can therefore add new declarations and their records, enter approaches on the statements they were aimed at and repair texts, and it enters a new proof of a statement that your task holds as a separate declaration, as [The candidate change](change-format.md) gives for a statement that another pipeline holds. The understanding so far of the question an exploration holds is written from its work at its end, and a submission leaves it as it is.

## Handing a task over to a new session

Hours of work fill the context that your conversation can hold, and a conversation that is full cannot go on. Your work then goes on from your files alone, so the mathematics of your session has to stand in them: its definitions and statements in Lean, and its arguments, proofs and results written out in your report.

The runner tells a session when its conversation is nearly full, by a message of the kind [Tools and working files](tools.md) describes, and the conversation is not shortened on the way. The message is a request to decide your ending, like the request of a resumed turn under "Continuing an attempt, exploration, formalization or peer session" below, with the request ID that it states, and you answer it in the turn in which it arrives, as the last thing you write in that turn. Two of the answers are the endings that section describes, judged as it describes. The third is for work that is to go on: the basis `handed_over`.

On that answer the runner launches a new session of your role on the same task. That session has a folder of its own and receives the pack of your role as it then stands, with the same assignment; the sections you registered or the question you hold stay held for it, and nothing goes to a peer or to review in between. Its assignment lists under `continues` the folders of the sessions that worked on the task before it, yours last. It has your files and not your conversation, so it starts from your report. Of the files of the task it reads your report and your `output/`, but not the reports and notes of the sessions before you, also where your `output/` holds copies of them.

Before you answer with `handed_over`, the report therefore has to hold everything from which the work can go on without you and without the files of the sessions before you, in the sections of the table above, and your Lean files are handed on as "Working Lean files" describes. Where you are yourself a session that continues a task, the report holds this together with the file in which you wrote out what you worked out, as [Taking a task over](taking-over.md) describes. The session that takes the task on has a whole conversation of its own ahead of it and is not pressed for time. What you would do next is therefore written for a session in that position: how far it pursues a direction and when it ends are for it to judge under the role guide, as they were for you, and your report leaves both to it.

## The outcome

When finishing normally, write `output/outcome.json`:

```json
{"summary": "Explain what this session established and where its work stopped.",
 "report": "report.md", "remaining": ["State a concrete remaining obligation, if any."]}
```

For a session that undertook research, this small manifest makes the endpoint easy to find. It is not a success certificate or a publication gate.

## Continuing an attempt, exploration, formalization or peer session

For an attempt or explorer that undertook research, a formalizer or a peer, ending a CLI turn does not by itself close the session. After every turn that you end without a decision to end the session, the runner resumes the same conversation, up to the limit given below, and asks you to apply the criteria your role guide already gives for completing or ending your work.

If your judgment is that the session should continue, continue the mathematical work in that turn. No decision file is needed before doing so. If your judgment is that the session should end, write `output/end-decision.json` using the request ID in the resumption message or in `end-request.json`, which is in your session folder beside `input.json`. A decision counts only as the answer to such a request. One written before any request, in your first turn, is set aside unread, and the session is resumed once to ask; so after your work is done, run the transport check and end, and write the decision when you are asked:

```json
{
  "request_id": "<the current request ID>",
  "decision": "end",
  "basis": "no_way_forward",
  "explanation": "The grounds for ending, from the work actually undertaken."
}
```

Use exactly these fields. `basis` is `task_completed` when the work you took on is complete, or `no_way_forward` when your investigation justifies an unresolved ending under the role guide. A third basis, `handed_over`, answers only the runner's message that your conversation is nearly full, and says that the work is to go on in a new session, as "Handing a task over to a new session" above describes. The explanation gives the grounds for that judgment, or, with `handed_over`, what is done and what remains. Write the decision only when you have made that judgment for the current ending.

The number of these resumptions is limited by the instance's configuration, `settings.max_end_resumptions` in your `input.json`. At the limit the session ends and its work is handed on without a decision of yours. Neither that ending nor one by your decision changes the standing of any statement; the peer and independent review still assess the retained work. A submitted `output/end-decision.json` is not role output: it is taken out of `output/` when the turn ends. A later turn in which you continue the work therefore starts without it, and a peer's candidate does not contain it. The receipt of `commands.prepare` leaves the decision file out of what it records as the candidate, so writing the decision after you have prepared a candidate calls for no new preparation.

Processes the session starts belong to it. In a Claude session a command that you leave running in the background of your shell tool goes on after your turn ends, and your next turn begins only when that command has ended or has been stopped at its time limit, because the process of the CLI stays until then; in a Codex session a command that the shell tool is still running when a turn ends is ended with that turn. On Windows every process of the session ends when the session ends, so results a computation has not written to your files by then are lost. A peer's candidate is frozen only after its logical session ends; resumed turns can still develop its output before independent review.

A turn that is cut off is not resumed: one in which the provider or the model refused a request, a safeguard of the AI system stopped you, the execution failed or the operator cancelled the session. A decision that you had written for the current request before a refusal or a failure stands as your answer. Without one, the work goes on from what the session retained.

## Ending before research starts

An attempt may read the research context and check the frontier and the board, yet find nothing it can take on. An explorer launched without an assigned question may find, after reading the questions and the board, that every open question is already held, or that it leaves every free one because, of each, its answer is not yes to the question the common introduction asks under "Working directly on the central difficulty". That assessment does not itself begin research. To end a session in which you have made only that assessment, have registered no section and occupy no question, write this to `output/outcome.json`:

```json
{"disposition": "no_research"}
```

No report is required. Run `commands.check`, correct any errors it reports, and exit. After a successful exit, the runner retains your files and conversation and closes the pipeline without a peer or a review. That decision is final for this session: later changes in available work do not reopen it.

Use this outcome only for a session that never began mathematical investigation. Reading the canon to understand the statements and questions, what is established about them and whether they are available can be part of choosing work. Developing or testing your own mathematical approach is research, including before a section is registered: this includes developing an argument, investigating a counterexample, running a mathematical computation, or writing definitions and statements of your own in Lean, even without a successful result. Preserve that work for a peer. A session that registered a section or occupies a question cannot end through this outcome: `commands.check` refuses it, and a session whose turn ends with it is resumed and told why.

A session whose assignment carries `continues` does not use the `no_research` outcome either once a session before it on the task began research, also when it holds no section and no question: that research reaches a peer only when this session ends as one that undertook research, with its report of the task as a whole. Where a folder under `continues` holds a report, `output/report.md`, the runner does not accept the outcome, and `commands.check` says so. Where a session before it began research and left no report, the runner would accept the outcome, and the session does not use it all the same. A session that was cut off can have ended before it began any. Where no folder under `continues` holds research in this sense, the outcome is open to you as it is to a session that starts a task.
