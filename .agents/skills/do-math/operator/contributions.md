# Giving researchers instructions and material

The user can set conditions on the research and contribute mathematics of their own, sometimes in the same message. Pass each condition on to the sessions it governs. If the user wants an argument developed and reviewed, send it to a peer with the supporting evidence.

| What the user wants | How to reach the researchers |
|---|---|
| Set or change a condition | [Save it for future sessions](#reach-the-right-sessions) and message affected sessions already under way. |
| Lift a condition | [Decide whether later readers need its history](#lift-a-condition) and notify affected sessions. |
| Reach one current researcher | [Send a message](#message-a-current-session) to that session. |
| Check a published argument | [Request a comprehensive review](../reference/operations.md#follow-a-request-to-its-effect) of the affected declarations. Submit any proposed correction separately with its evidence. |
| Have mathematics developed and reviewed | [Submit it to a peer](#submit-mathematics-for-review). Use [ordered intake](#bring-in-a-development-in-order) when research should wait. |
| Invite exploration or make existing work easier to find | Publish [questions](#place-a-question-for-explorers) or [index descriptions](#publish-index-descriptions) directly. Neither action gives a verdict on a claim. |

Follow [Operations](../reference/operations.md) to set the paths and check what happened to each request. Prepare files outside the instance. Write in English and use UTF-8. Changing the root requires [a new instance](start.md).

## Reach the right sessions

Each new research session receives an initial prompt called its **pack**. Use `input` for a standing instruction. The runner includes it in every pack it assembles while the instruction is in force, so specify which work it governs.

An existing conversation keeps its original pack even when it resumes. If a condition applies to both current and future sessions, save it with `input` first. Then check which current sessions need a message. If the user meant it for just one conversation, [message that session](#message-a-current-session) directly.

Pass on any limits the user sets on computations or resource use. The guides require researchers to weigh costs and benefits but set no time limit on a calculation. An instruction alone can’t enforce a limit on execution or spending.

### Preserve what the user meant

Read earlier instructions on the same subject. Quote the user’s English exactly. For another language, translate faithfully into English and label the translation. Keep the original with your preparation materials outside the instance and omit its path from the input. Ask the user to clarify if the choice of translation would change the requirement.

Include the user’s reasons and say when they gave none. Ask for a reason if researchers need it to apply the condition. Explain what prompted the instruction and what you’ve already changed at the user’s request.

Preserve the scope of the instruction and make clear which decisions the user left to the researchers. Label any context, examples or interpretation you add yourself.

Suppose the user asks for simpler proofs. If you add a remark about the work it takes to formalize each lemma, a reviewer may start counting lemmas. Yet citing one more lemma could eliminate a long calculation.

When correcting an input, including a mistranslation, identify the earlier input. Explain what changes, what still applies and which of your own explanations you retract. Withdrawing your explanation leaves the user’s instruction in force unless the user has changed it.

When referring to evidence, tell researchers which texts you read and which you haven’t read. Point them to the originals and ask them to check the evidence themselves.

If a decision turns on an ambiguity only the user can resolve, show the user the relevant texts and ask about that case. Record the answer without extending it to other cases on your own.

### Set a standing instruction

Before the first launch, supply all conditions that should apply throughout the run. Save the text in a nonempty file and set `$condition` to its path.

```powershell
python $runner input $instance --file $condition
```

Open the file at the `input` path the command returns under `control/inputs/` and check the text. At each launch, the runner reads the `.txt` files there in filename order. Later instructions take precedence on the same matter, so make sure the order reflects the intended changes.

During a run, use `status` to find sessions already under way. For each session, check `user_inputs` in `sessions/<id>/input.json` and compare the ID and text with `pack.md`. The runner can assemble a pack before the session appears in `status`. Check again for launches in progress, including sessions that were still starting.

### Message a current session

[Find the current session](../reference/operations.md#find-the-current-session) by job and role. Send a new condition to each affected session that missed it at launch. Specify which work it governs and when it took effect. For a standing instruction, include the exact text you saved with `input` and explain that future sessions will receive it at launch. Identify earlier inputs by their filenames in the pack.

Set `$sessionId` to the session ID and `$message` to the path of a nonempty file. For Claude, keep each message within 9,900 characters. That leaves room for the sender line under the 10,000-character limit. If you split a longer instruction, number the parts and say how many to expect.

```powershell
python $runner message $instance $sessionId --file $message
```

The command returns a `message` path. Keep it so you can track delivery. A live host can accept a message even between turns. If the command reports that the session is no longer running, check whether it’s still starting or has already ended. Check the launch snapshot and the job’s current session before trying again.

After a tool call or a batch of calls, a hook picks up waiting messages for the main conversation. A long calculation can delay delivery. A session that ends without another call may miss the message entirely.

Subagents and separate paper and package sessions don’t receive these messages. The publication notices and coordination messages in `commands.updates` use a different inbox.

Check delivery in the session folder.

* A file directly under `messages/` is waiting for delivery. When the hook picks it up, the file moves to `messages/delivered/`. Both locations preserve the full text.
* If the command reported `shortened`, Claude sees an excerpt followed by the path to the full text. Send any missing instructions in short messages with a clear order. Codex is configured for full delivery. On either client, additional messages may wait for later tool calls.
* Check the response or subsequent work for evidence that the researcher read and acted on the instruction. Report any sessions you couldn’t reach. A new condition governs the work ahead. It doesn’t automatically cause researchers to redo completed work or revise published judgments.

### Check how far the condition reached

A new session taking over the task receives the standing instructions in force at that point. Check its own pack. If you sent a message only to its predecessor, determine whether the instruction also applies to the successor before forwarding it.

If an examination or sub-review is under way, tell the session that requested it which instruction changed and when. Check when the independent reader received it.

* For an advisory examination, `commands.examine` supplies the conditions in force when the peer or organizer launched. A peer includes later changes in the briefing. An organizer uses `--conditions` for changes that apply during the examiner’s independent study. The examiner receives the proposal and any briefing only in the second stage. [Resuming an examination](../reference/examinations.md) reuses the original conditions and briefing.
* For each of the two official sub-reviews, the reviewer must include all applicable conditions in the briefing.

For an advisory examination, open `work/examinations/<number>/` in the requesting session. For an external sub-review, open the folder the reviewer chose. Check `brief.md` if present and, for an organizer, `conditions` in `examination.json`. For each recorded turn of each attempt, follow its `folder` path from the requesting session to read `prompt.txt`.

For a native sub-review, look for the briefing in the retained conversation. See [Recovery](recovery.md#recover-the-underlying-evidence) for archived files.

Check the resulting assessment before attributing any effect to the instruction. If you can verify only the message or briefing, say so.

### Lift a condition

When the user lifts a condition, decide whether future sessions still need to understand why it once applied. Read the reasons for published judgments and the later inputs that refer to the condition.

* **Keep the original visible** if only part of it changes, if published judgments rely on it or if removing it would break a reference in an instruction that must stay. Use `input` to name the earlier file and specify exactly what the user lifted.
* **Otherwise**, you can remove the whole input from future packs. The runner lists the files before it reads them. Moving one during a launch can interrupt the runner or leave a session with only part of the instructions.

  If the runner is live, use `input` to record the withdrawal now. A stop can leave a launch in progress. Wait until the runner has exited before moving files.

  Before the next start, check again which instructions and judgments still need the original. If none do, move the file and any inputs that only correct or withdraw it to `control/inputs-removed/`. Create that directory if necessary. In its `README.md`, record what you moved, when and why.

  If the user later restores the condition, check how subsequent instructions affect it before returning the files under their original names. If the new decision supersedes those instructions, record it in a new `input` so researchers see it in the right order.

In either case, [message current sessions](#message-a-current-session) that still have the old instruction. Verify future launch snapshots separately.

## Coordinate work on a publication

Before preparing a submission, question or index description, examine the relevant mathematics in the canon and find out who is working on related changes. Revisit the board, jobs and recent publications as you work and once more before submitting.

If another researcher could help resolve a conflict or use evidence you have, [message that session](#message-a-current-session) while they can still act. Identify the affected passage or declaration, the version you read and where to check the evidence. Leave the reviewer and sub-reviewers free to judge independently.

After submission, check the request and any intervening changes. A message can’t amend a submitted copy, reopen a frozen candidate or change a queued publication. If the recipient has finished, look for a successor or the peer reconciling the work.

A conflict can still arise after the last exchange. Before reporting the result, [trace a reviewed change](results.md#trace-a-change-and-any-later-correction) or [confirm a direct publication](#confirm-a-direct-publication).

## Submit mathematics for review

Use `submit` for work one peer can develop and one reviewer can assess as a single change. You can send the user’s mathematics or recover a result from a researcher’s notebook. Even a proof in a passing remark or a promising test nobody ran can be worth submitting. A standing instruction can draw attention to that material, but it won’t add it to the searchable library.

Group material that needs to be assessed together. Separate submissions can proceed in parallel. Combining unrelated changes makes it more likely that another publication will affect one of the texts you want to replace. Resolving a conflict can take another peer and another review. If one part relies on an earlier result, consider [ordered intake](#bring-in-a-development-in-order).

### Prepare the material for a peer

Set `$folder` to a folder with a nonempty `report.md` at the top level. Include any Lean files, evidence and other material the peer needs. Leave out symlinks and junctions.

The peer won’t have your conversation. In `report.md`, explain what the contribution adds, where it came from, which declarations or questions it concerns and where the peer can check it.

Describe what the work established, where it stopped and why. Distinguish a step someone showed was impossible from one they simply didn’t try. For a correction, give the current passage and the contrary evidence, with the location of each. Explain any limits on your own reading.

```powershell
python $runner submit $instance --folder $folder --reason "Recover the unreported boundary case in the producer's notebook"
```

Supply a nonempty reason that describes the actual submission. The command copies the folder and prints the request path and file count. Later edits to the original won’t reach the peer. The peer can develop and propose all, some or none of the material.

### Track the submission through review

The request identifies the copy you submitted. Once the runner assigns it to a peer, use the pipeline ID to follow the work through review and publication.

1. Check [whether the runner collected the request](../reference/operations.md#follow-a-request-to-its-effect). Look for the request filename in `state.seen_requests`, then match it to `request` in `sessions/<id>/submission.json`. For your submission, `by` is `operator` and `role` is null. The folder contains the peer’s copy under `output/`. No session ran there.
2. In `state.pipelines`, find the entry whose `producer` is that folder’s `<id>` and whose `role` is `submission`. An interrupted save can leave a folder with no pipeline, so check all copies matching the request. If the runner collected the request but no pipeline matches, it refused the submission. Check `state.last_error` and fix the cause before resubmitting.

#### Follow a pipeline through review and publication

Start with the pipeline ID in `state.pipelines`.

1. Find the peer’s job in `state.jobs`. The initial job’s key is the pipeline’s `id` followed by `:peer`. If publication fails, the runner can assign a replacement peer a different job on the same pipeline. Follow the latest peer work and review. If the reviewer excluded the candidate, read `contribution` in the review session’s `output/assessment.json`. Check for repair requests even after exclusion.
2. If the pipeline has a `record`, inspect `knowledge/changes/<record>/`, especially `provenance.json`, `assessment.json` and `applied.json`. [Results](results.md#trace-a-change-and-any-later-correction) explains how to verify what entered the canon and what it establishes.

For an intake part, repeat these checks for each other ID in its `pipelines` field. That field already includes repairs and reconciliation. For other submissions, whether or not anything was published, find every child in `state.pipelines` whose `submission.task` equals the current pipeline’s `id`. Follow each child in turn until you’ve accounted for all the follow-up work.

## Bring in a development in order

Use `intake` to have peers work through a submission in order while new attempts, explorations and formalizations wait. The runner assigns one part at a time. Once review and any follow-up work on that part are complete, the next part can proceed even if nothing was published.

Establish what the user needs before new research begins. Is it enough for the parts to go through review, or must specific results enter the canon first? That choice determines how to lift the initial pause.

For a new instance, submit the intake after `init`. Obtain [confirmation of the proposition and permission for unattended operation](start.md#have-the-user-confirm-the-problem-and-authorize-the-run) before launching the runner. If processing or publication must come first, issue `stop` **before** launching with `start` or `run`. Otherwise, the runner can refuse the intake and start research in the same pass.

For a live run, the hold begins only when the runner accepts the intake. If the user wants to pause launches while you prepare the submission, [set and verify a stop](../reference/operations.md#verify-a-pause-or-a-drain) first. A stop also pauses conversations between turns. A turn already under way can continue.

If one peer and one reviewer can handle the whole development, prepare a single folder. Otherwise, put the parts in dependency order and prepare a folder for each. Follow the [submission layout](#prepare-the-material-for-a-peer).

Each peer receives only their own part. Identify its place in the sequence, the total number of parts, its sources and the exact declarations it needs from earlier parts. The same reason goes to every peer, so explain why you’re submitting the development as a whole.

```powershell
python $runner intake $instance --folder $part1 --folder $part2 --reason "Bring in the user's construction before research begins"
```

The command checks and copies each folder. It returns `request` and the file count for each part under `parts`. The runner checks the copies again when it collects the request. For a new instance, follow [Starting a run](start.md#launch-and-hand-over) to launch the runner under the agreed controls.

### Check the hold and the results

Use `status` to distinguish collection from acceptance. The hold can cover several intakes, so check the one you submitted.

1. Look for the request filename, including `.json`, in `state.seen_requests`. Until it appears, check `runner_alive` and allow time for collection. If the runner has exited, [check why and restart it when authorized](recovery.md#restart-the-runner), keeping any stop in force. Check again before resubmitting to avoid a duplicate.
2. Once the filename appears, match it to `request` in `intake.intakes`. If `intake` is null or no entry matches, the runner refused the request. Check `state.last_error`, fix the cause and repeat these checks on the corrected request.
3. Check the order and contents of the parts. For a controlled first launch, keep dispatch stopped until you’ve verified that this intake is open (`ended_at` is null) and `intake.held` is true. The runner can already assign the first part, but its peer can’t start until you lift the stop.

For a [first launch](start.md#launch-and-hand-over), use `resume` if processing is enough or `drain` if you need to verify publication before fresh research begins.

For an existing run, keep the user’s dispatch controls in force. If the user wants the run to stay paused, leave the stop in place. If you paused a drain just for the intake, issue `drain` again when processing should continue. Use `resume` only when the user wants fresh research to be eligible as soon as the hold ends. It clears both controls.

While an intake is open, the runner starts no new producer sessions, **even to take over existing tasks**. Once you lift the stop, current sessions can continue across turns. Peers, reviewers and organizers can start, and publication can proceed. The runner can’t finish while any intake remains open, even during a drain or after formal settlement.

Read `parts` in order. A `waiting` part has no pipeline. An `in_progress` part already has one, even if its peer hasn’t launched yet. The `pipelines` field maps each pipeline ID to its current stage. It includes the original pipeline and any created for repairs or reconciliation.

In `submission.json`, the `request` field identifies the part by the intake request filename followed by `:` and the part number, counting from one.

A part becomes `done` when all its pipelines have finished, even if none published anything. Use the IDs in `pipelines` to [check each review, publication and reason for rejection](#follow-a-pipeline-through-review-and-publication).

The runner can assign the next part immediately, even if the declarations it needs are missing. Tell the user promptly about missing prerequisites and [alert the peer](#message-a-current-session) working on any affected part.

The field `ended_at` records when that intake ended. Later intakes wait their turn under the same hold. Check `held` and any other dispatch controls before saying research is free to resume.

### Withdraw unassigned parts

A withdrawal affects only the parts still unassigned when the runner processes the request. Even under `stop`, the runner can assign another part to a peer. The stop prevents that peer from launching.

If you’re replacing parts, first decide whether research must wait between intakes. An intake blocks new producer sessions. A stop also pauses other launches and further turns, but a turn already under way can continue.

* If research can proceed, withdraw first and replace only the parts you confirm were withdrawn.
* If research must wait and you can pause all new sessions and further turns, note the current controls and [set and verify a stop](../reference/operations.md#verify-a-pause-or-a-drain) before withdrawing. Once you know which parts were withdrawn, submit their replacements. Verify that the runner accepted the new intake before [deciding whether to lift the stop](#check-the-hold-and-the-results).
* If the user wants to minimize the gap without pausing other work, submit the replacement first. Leave out parts already assigned. Before withdrawing the original, verify that the runner accepted the new intake and that `intake.held` is true.

  The runner can assign another part of the original intake or even finish it before accepting the replacement. Seeing `held: true` later doesn’t establish that the hold was continuous. Check both intakes for duplicate assignments.

If the user requires an uninterrupted hold and won’t allow a pause, explain the risk and resolve that choice before changing the intakes.

To withdraw the remaining parts, set `$intakeRequest` to the original intake request filename, including `.json`. Supply neither folders nor a reason with this option.

```powershell
python $runner intake $instance --withdraw $intakeRequest
```

The withdrawal and the original intake have different filenames. Use each one to check the corresponding request.

1. Find the withdrawal’s own `request` filename in `state.seen_requests` to verify collection.
2. Find the **original intake filename** in the `request` field of an entry in `state.intakes`. Its `withdrawn` flag records the instruction. If the runner refused the original intake, there’s no entry. If the intake had already ended, the withdrawal affects none of its parts.
3. Find the original intake in `intake.intakes` and check the status of each part. Only `withdrawn` parts were removed. Assigned parts continue through repairs and reconciliation. Even if every part was withdrawn, the intake may have to wait its turn before it ends.

If unassigned parts still show `waiting` after collection, check the flag and any refusals before trying again. Tell the user which parts went ahead.

For a replacement, compare both sets of assignments and address any overlap before lifting a stop. [Contact the peers involved](#message-a-current-session) if they need to know which version is current.

## Place a question for explorers

A question gives successive explorers a common starting point. You can ask for a definite answer or invite them to study an important feature of the problem, such as a pattern in the examples or a step where several proofs fail. Leave room for unexpected connections. An exploration can yield a useful insight while the question stays open.

You can publish a question directly, without a peer or reviewer. Doing so neither assigns an explorer nor directs an attempt to follow that route. Check the wording carefully because there’s no command to withdraw a published question.

Start with the open questions on the frontier. The question `q0` already covers the whole problem. Use [the canon commands](results.md#look-up-a-result-or-follow-its-dependencies) to check earlier accounts, merged questions, `questions --resolved` and `questions --proposals`. Read the grounds and the reviewers’ reasons. If a similar question already exists, check what it covers before adding another.

The frontier shows the `statement` on its own. Use the canon’s names to identify the objects, the setting and what you or the user would like to understand. If an analogy with a simpler model prompted the question, make clear which objects you want explored.

Researchers open the question to read the `grounds`. Explain what prompted it and why it matters to the problem. A conjectural connection can be worth investigating. Make clear what the evidence establishes and what you still suspect. Use the top-level `reason` to explain why you’re publishing this set of questions.

Set `$file` to the path of a UTF-8 JSON file with exactly these keys and nonempty values. Replace the example text with your own.

```json
{
  "reason": "One question about the whole family lets explorers compare counts across graphs.",
  "questions": [
    {
      "id": "op-cycles",
      "statement": "For finite connected simple graphs with exactly one cycle, how does the shape of the graph affect the number of spanning trees?",
      "grounds": "Graphs with the same cycle can have very different trees attached to it. Do those differences affect the count?"
    }
  ]
}
```

Use a nonempty array. Each ID must match `[A-Za-z0-9][A-Za-z0-9_-]*` and be unique within the file. When checking for duplicates, ignore capitalization. This also applies to `q0`, existing questions and aliases, because their accounts use the IDs as filenames. Avoid Windows device names such as `aux`, `con` and `nul`.

```powershell
python $runner questions $instance --file $file
```

A competing publication can take an ID and cause the runner to refuse the entire request. [Check what appeared](#confirm-a-direct-publication). Even after publication, an explorer may have to wait for a session slot, an intake to finish or a drain to end. Formal settlement stops fresh explorations.

## Publish index descriptions

Researchers browsing the index need to decide which folder or module to open. Describe the mathematics in each one, then test whether a reader looking for a particular result chooses the right place. Keep the evidence from those tests. The runner can publish descriptions without checking the test results.

Use [the canon commands](results.md#look-up-a-result-or-follow-its-dependencies) to read `index` and `index --due`. Record the revision shown by `index`. If a publication intervenes, refresh both listings and check what changed before using a later revision.

In `index --due`, look for reports from readers who missed an element because of a description you plan to replace or confirm. Check what each reader was looking for and where they could find it now. Using a later revision without checking for new reports can clear reports you never considered.

### Write and test the descriptions

For each module, tell readers what they can find there and which hypotheses apply. For a folder, describe the mathematics its modules cover. Include material a reader might miss and explain how the folder differs from its neighbors. Read [the guidance on descriptions and tests](../reference/records.md) and, for folders, [the organizer’s guidance on boundaries and growth](../reference/organizer-output.md).

Prepare the files outside the instance. In [the odd-sum example](start.md), the definition is in the module `OddSum.Defs`. The layout below also shows where to put a folder description if the library later acquires a folder called `OddSum.Bounds`.

```text
descriptions/modules/OddSum/Defs.md
descriptions/folders/OddSum/Bounds.md
descriptions/purposes.json
```

Write plain paragraphs without headings or code fences. Use one paragraph for a module description. A folder description can have several. If a folder contains material that belongs elsewhere, describe what readers will actually find there. Add a final paragraph beginning `Boundary:` to explain what’s out of place and where it belongs.

The **blind descent test** shows a reader one level of the proposed index. For each search question you supply, the reader chooses which folders or modules to open. The test keeps the intended destination hidden.

In `descriptions/purposes.json`, put the search question in `purpose` and the expected folder or module in `target`. For a new question, use the canon’s terms, names and formulations for the mathematics the researcher already knows. Explain what they need to find without naming the destination or copying its description.

For each reported miss, preserve what the reader was looking for and the terms they used at the time. Adding a name they learned only after finding the result can make the description seem more useful than it is. If the result has moved, test the description that should lead to it now.

Include every applicable purpose from the reports and cover less obvious uses too. Supply at least one purpose per module and three distinct purposes per folder. Put the entries in a single array. Here’s a complete example for the module alone.

```json
[{"target":"OddSum.Defs","purpose":"How does OddSum.oddSum handle the empty sum?"}]
```

When a name denotes both a folder and a module, specify which one the reader should open. For example, use `OddSum.Bounds (folder)` or `OddSum.Bounds (module)`.

Set `$folder` to the directory containing `descriptions/`. The test uses model calls. Check the [account and output options](results.md#search-by-meaning) before starting. The operator’s `--model`, `--effort` and `--out` options work as they do for search.

```powershell
python "$skill/runtime/search.py" $instance --descent-test $folder
```

The test passes for a purpose if the reader chooses to open the target. A reader who chooses a module inside a folder might still miss that folder in the listing one level up. Test the folder separately to check that earlier choice.

The test can take minutes. If it’s interrupted, repeat the command to retrieve the result. Exit code 1 can mean that a reader missed the target or that the command failed. Check the output for a new receipt before relying on `descriptions/tests.json`. Even on exit 0, look for **untested** levels. Retry them when the reader is available.

Read the choices for each purpose. A vague description can attract readers looking for unrelated results and still pass every test aimed at that item. To see whether it draws readers away from a neighboring item, give the neighbor a purpose of its own and check the choices for that purpose too.

For each miss, compare the description with the ones the reader chose. If the purpose misstated the need or asked for something absent, correct it. Otherwise, revise the description. Test again before publishing. Success applies only to the purposes tested.

### Submit the descriptions

Set `$revision` to the publication number `index` showed when you read the descriptions and reports. If someone else changed the same text, compare the two edits, combine what still applies and submit against the revision you just checked.

```powershell
python $runner describe $instance --folder $folder --reason "Point readers to the definition of oddSum" --revision $revision
```

The command copies the texts and checks `descriptions/tests.json` against the test run saved in the instance. It publishes verified results in `knowledge/descriptions/<id>/tests.json`. Only a passing result on the exact text counts. If you ran the test with `--out`, keep its results separately. You can still publish the descriptions, but the command can’t verify results stored outside the instance.

## Confirm a direct publication

For both questions and descriptions, verify what the runner installed and whether it’s still current.

A request listed in `state.seen_requests` may still be waiting or in progress. While it’s queued, look for the request filename in `state.publish_queue`. During publication, look under `state.publication` for a null `session`. Match the question set and reason or the path in `descriptions.folder`. Record the event ID if you see it.

After processing, find the event in `knowledge/events/<event-ID>.json` and its `Publish <event-ID>` commit in the instance repository. Check the contents of that commit if another publication has since changed the files.

* For questions, compare the reason and all proposed entries with `knowledge/questions/<event-ID>/questions.json`. Read the frontier and open the question by ID to verify the wording and grounds.
* For descriptions, `knowledge/descriptions/<event-ID>/descriptions.json` gives the reason, revision, names and any targets `skipped` because they disappeared. The lists contain names only. Compare the actual text under `canon/descriptions/` at that commit with the request copy. Then check the current index and `index --due`. Publishing descriptions requires no Lean build and sends no change notice. Running sessions can see the new text the next time they open a listing.

If the runner has seen the request and it’s no longer pending but you can’t find a matching publication, check for refusal. A matching question ID alone could belong to a competing request. If you can’t distinguish between two identical requests, report the content you verified and leave the attribution uncertain.
