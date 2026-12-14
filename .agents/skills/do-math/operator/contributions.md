# Giving researchers instructions and material

The user can set conditions on the research and contribute mathematics of their own. A single message can contain both. Pass each condition on to the sessions it governs. If the user wants an argument developed and reviewed, send it to a peer with the supporting evidence.

| What the user wants | How it reaches researchers |
|---|---|
| Set or change a condition | [Save it for future sessions](#reach-the-right-sessions) and message affected sessions already under way. |
| Lift a condition | [Decide whether later readers need its history](#lift-a-condition) and notify affected sessions. |
| Reach one current researcher | [Send a message](#message-a-current-session) to that session. |
| Check a published argument | [Request a comprehensive review](../reference/operations.md#follow-a-request-to-its-effect) of the affected declarations. Submit any proposed correction separately with its evidence. |
| Have mathematics developed and reviewed | [Submit it to a peer](#submit-mathematics-for-review). Use [ordered intake](#bring-in-a-development-in-order) when research should wait. |
| Invite exploration or make existing work easier to find | Publish [questions](#place-a-question-for-explorers) or [index descriptions](#publish-index-descriptions) directly. Neither route gives a verdict on a claim. |

Use [Operations](../reference/operations.md) to set the paths and check what happened to each request. Prepare files outside the instance in English and UTF-8. Changing the root requires [a new instance](start.md).

## Reach the right sessions

The runner gives each new research session a first prompt called its **pack**. Use `input` for a standing instruction. The runner adds it to every research pack it assembles while the instruction is in force, so say which work it governs. If the user meant it for just one conversation, [message that session](#message-a-current-session) instead.

An existing conversation keeps its original pack even when it resumes. When a new condition applies to both current and future sessions, save it with `input` first. Then check which current sessions need a message.

You can ask researchers to limit computation or resource use this way. The instruction itself imposes no technical limit on execution or spending.

### Preserve what the user meant

Read earlier instructions on the same subject. Quote the user’s English exactly. For another language, translate faithfully into English and identify the passage as a translation of the user’s words. Keep the original with your preparation materials outside the instance and omit its path from the input. If choosing a translation would change the requirement, ask the user to clarify.

Include the user’s reasons and say when they gave none. If the missing reason affects how to apply the condition, ask the user. Clearly label any context, examples or interpretations you add yourself.

Leave room for the judgment the user entrusted to researchers. For example, interpreting a request for a simpler proof as a request for fewer dependencies could lead reviewers to count lemmas instead of reading the argument.

When correcting an input, including a mistranslation, name the earlier input. Explain what changes, what still applies and which of your own explanations you retract.

When referring to evidence, tell researchers which texts you read and which you haven’t read. Point them to the originals and ask them to check the evidence themselves. If a decision turns on an ambiguity only the user can resolve, show the user the relevant texts and ask about that case. Record the answer without extending it to other cases on your own.

### Set a standing instruction

Before the first launch, supply all conditions that should apply throughout the run. Save the text in a nonempty file and set `$condition` to its path.

```powershell
python $runner input $instance --file $condition
```

Open the `input` path the command returns under `control/inputs/` and check the text. The runner reads the `.txt` files there in filename order at each launch. Later instructions take precedence on the same matter, so check that the order matches the intended changes.

During a run, use `status` to find sessions already under way. For each session, check `user_inputs` in `sessions/<id>/input.json` and compare the ID and text with `pack.md`. The runner can assemble a pack before the session appears in `status`. Check again for launches in progress, including sessions that were still starting.

### Message a current session

[Find the current session](../reference/operations.md#find-the-current-session) by job and role. If you’re passing on a new condition, message each affected session that missed it at launch. Say which work the condition governs and when it took effect. For a standing instruction, include the same text you saved with `input`. Identify earlier inputs by their filenames in the pack.

Set `$sessionId` to the session ID and `$message` to the path of a nonempty file. For Claude, keep each message within 9,900 characters to leave room for the sender line under the 10,000-character limit. If you split a longer instruction, number the parts and say how many to expect.

```powershell
python $runner message $instance $sessionId --file $message
```

The command returns a `message` path. Keep it so you can track delivery. A live host can accept a message even between turns. If the command reports that the session is no longer running, check whether it’s still starting or has already ended. Check the launch snapshot and the job’s current session before trying again.

After a tool call or batch of calls, a hook picks up waiting messages for the main conversation. A long calculation can delay delivery, and a session that ends without another call can miss the message entirely.

Subagents and separate paper and package sessions do not receive these messages. The publication notices and coordination messages in `commands.updates` use a different inbox.

Check delivery in the session folder.

* A file directly under `messages/` is waiting. When the hook picks it up, the file moves to `messages/delivered/`. Both locations preserve the full text.
* If the command reported `shortened`, the message Claude sees starts with an excerpt and gives the path to the full text. Send any missing instructions in short messages with a clear order. Codex is configured for full delivery. On either client, additional messages may wait for later tool calls.
* Check the response or subsequent work for evidence that the researcher read and acted on the instruction. Report any sessions you couldn’t reach. A new condition governs the work ahead. It doesn’t automatically redo completed work or revise published judgments.

### Check how far the condition reached

A new session taking over the task receives the standing instructions then in force. Check its own pack. If you sent a message only to its predecessor, determine whether the instruction also applies to the successor before forwarding it.

If an examination or sub-review is under way, tell the commissioning session which instruction changed and when. Check the briefing that the independent reader actually received.

* For a peer or organizer, `commands.examine` gives the examiner the user’s conditions as they appeared at the commissioning session’s launch. The peer or organizer must include any relevant later changes in the briefing. The organizer’s examiner studies the research independently first. Only in the second stage does it receive the proposal and briefing.
* For each of the two official sub-reviews, the reviewer must include the conditions in the briefing.

For an examination in a separate CLI, look under `work/examinations/<number>/` in the commissioning session. For an external sub-review, use the folder the reviewer chose. Compare the condition with `brief.md` where supplied and with each attempt’s `turns/<turn>/prompt.txt`. A resumed advisory examination reuses its original briefing. For a native sub-review, look for the briefing in the retained conversation. See [Recovery](recovery.md#recover-the-underlying-evidence) for archived files.

Check the resulting assessment before attributing any effect to the instruction. If all you can verify is the message or briefing, say so.

### Lift a condition

When the user lifts a condition, decide whether future sessions will still need to understand why it once applied. Read the reasons for published judgments and the later inputs that refer to it.

* **Keep the original visible** if only part of it changes, published judgments rely on it or removing it would leave a dangling reference in an instruction that must stay. Use `input` to name the earlier file and specify exactly what the user lifted.
* **Otherwise**, move the whole file and any inputs that only correct it to `control/inputs-removed/`. Create that directory if necessary. Record what you moved, when and why in its `README.md`. If the user later restores the condition, check how later instructions affect it before returning the files under their original names. If the new decision supersedes those instructions, record it in a new `input` so researchers see it in the right order.

In either case, [message current sessions](#message-a-current-session) that still have the old instruction. Verify future launch snapshots separately.

## Coordinate work on a publication

Before preparing a submission, question or index description, look at the relevant mathematics in the canon and find out who is working on related changes. Revisit the board, jobs and recent publications as you work and once more before submitting.

When another researcher could help resolve a conflict or use evidence you have, [message that session](#message-a-current-session) while it can still act. Identify the affected passage or declaration, the version you read and where to check the evidence. Leave the reviewer and sub-reviewers free to judge independently.

After submission, check the request and any intervening changes. A message cannot amend a submitted copy, reopen a frozen candidate or change a queued publication. If the recipient has finished, look for a successor or the peer reconciling the work. A conflict can still arise after the last exchange. Before reporting the result, [trace a reviewed change](results.md#trace-a-change-and-any-later-correction) or [confirm a direct publication](#confirm-a-direct-publication).

## Submit mathematics for review

Use `submit` for work that one peer can develop and one reviewer can assess as a single change. This can include the user’s own mathematics or a result in a notebook that no pipeline is carrying into the canon. A standing instruction can point researchers to such material, but it won’t add the result to the searchable library.

Separate submissions can proceed in parallel. Group material that needs to be assessed together. If one part relies on a result from another, consider [ordered intake](#bring-in-a-development-in-order).

### Prepare the material for a peer

Set `$folder` to a folder with a nonempty `report.md` at the top level. Include any Lean files, evidence and other material the peer needs. Leave out symlinks and junctions.

The peer won’t have your conversation. In `report.md`, explain what the contribution adds, where it came from, which declarations or questions it concerns and where the peer can check it. Distinguish what was established, where work stopped and any evidence that the approach cannot go further. For a correction, give the current passage and the contrary evidence with the location of each. Explain any limits on your own reading.

```powershell
python $runner submit $instance --folder $folder --reason "Recover the unreported boundary case in the producer's notebook"
```

Supply a nonempty reason that describes the actual submission. The command copies the folder and prints the request path and file count. Later edits to the original won’t reach the peer. The peer can develop and propose all, some or none of the material.

### Track the submission through review

The request identifies the copy you submitted. Once the runner assigns that copy to a peer, the pipeline ID lets you follow it through review and publication.

1. Check [whether the runner collected the request](../reference/operations.md#follow-a-request-to-its-effect). Look for the request filename in `state.seen_requests`, then match it to `request` in `sessions/<id>/submission.json`. For your submission, `by` is `operator` and `role` is null. The folder holds the peer’s copy under `output/`. No session ran there.
2. In `state.pipelines`, find the entry whose `producer` is that folder’s `<id>` and whose `role` is `submission`. An interrupted save can leave a folder with no pipeline, so check all copies matching the request. If the runner collected the request but no pipeline matches, it refused the submission. Check `state.last_error` and correct the cause before resubmitting.
3. Find the peer’s job in `state.jobs`. The initial job’s key is the pipeline’s `id` followed by `:peer`. If a publication fails, the runner can give a replacement peer a different job on the same pipeline. Follow the pipeline through the latest peer work and review. If the reviewer excluded the candidate, read `contribution` in the review session’s `output/assessment.json`. Check for requested repairs even after exclusion.
4. If the pipeline has a `record`, inspect `knowledge/changes/<record>/`, especially `provenance.json`, `assessment.json` and `applied.json`.
5. Whether or not anything was published, look in `state.pipelines` for every child whose `submission.task` equals this pipeline’s `id`. Follow each child through review and publication in turn. A peer may still be reconciling conflicts or making repairs. [Results](results.md#trace-a-change-and-any-later-correction) explains how to verify what entered and what it establishes.

## Bring in a development in order

Use `intake` to have peers work through a submission in order while new attempts, explorations and formalizations wait. The runner assigns one part at a time. Once review and any follow-up work on that part are complete, the next part can go ahead even if nothing was published.

Establish what the user needs before new research begins. Is it enough for the parts to go through review, or must specific results enter the canon first? That choice determines how to release the initial pause.

For a new instance, submit the intake after `init`. Obtain [confirmation of the proposition and permission for unattended operation](start.md#have-the-user-confirm-the-problem-and-authorize-the-run) before launching the runner. If processing or publication must come first, issue `stop` **before** launching with `start` or `run`. Otherwise the runner can refuse the intake and start research in the same pass.

For a live run, the hold begins only when the runner accepts the intake. If the user wants to pause launches while you prepare the submission, [set and verify a stop](../reference/operations.md#verify-a-pause-or-a-drain) first. A stop also pauses conversations between turns. A turn already under way can continue.

Prepare one folder for a small development or one per part in dependency order. Use the [submission layout](#prepare-the-material-for-a-peer) for each folder. A peer receives only its own part. Explain where the part fits, give its sources and name the exact declarations it needs from earlier parts. Write one reason that makes sense to every peer.

```powershell
python $runner intake $instance --folder $part1 --folder $part2 --reason "Bring in the user's construction before research begins"
```

The command checks and copies each folder. It returns `request` and the file count for each part under `parts`. The runner checks the copies again when it collects the request. For a new instance, follow [Starting a run](start.md#launch-and-hand-over) to launch the runner under the agreed controls.

Look for the filename including `.json` in `state.seen_requests` and match it to `intake.intakes[].request` in `status`. Before collection, `intake` can be null. If the filename is in `state.seen_requests` but no intake matches it, the runner refused the request. Investigate before sending it again to avoid submitting the development twice.

### Check the hold and the results

For a controlled launch, confirm that the runner accepted this intake and that `intake.held` is true while the stop is in force. The runner can already assign the first part, but the peer cannot start until you lift the stop. Follow [Launch and hand over](start.md#launch-and-hand-over) to choose `resume` if processing suffices or `drain` if you need time to verify publication before fresh research begins.

While an intake is open, the runner starts no new producer sessions, **even to take over existing tasks**. Once you lift the stop, current sessions can continue across turns. Peers, reviewers and organizers can start, and publication can proceed. As long as any intake remains open, the runner cannot finish even during a drain or after formal settlement.

Read `parts` in order. A `waiting` part has no pipeline. An `in_progress` part already has one, even if its peer has yet to launch. The `pipelines` field maps each pipeline ID to its current stage. It includes the original pipeline and any created for repairs or reconciliation. In `submission.json`, `request` identifies the part by the intake request filename followed by `:` and its one-based number.

A part becomes `done` once all of its pipelines have finished, even if none published anything. Look up each ID in `state.pipelines` and [check the published changes and any rejection reasons](#track-the-submission-through-review). The runner can assign the next part immediately, even without the declarations it needs. Tell the user promptly about missing prerequisites and [alert the peer](#message-a-current-session) working on any affected part.

`ended_at` records the end of that intake. Later intakes wait their turn under the same hold. Check `held` and any other dispatch controls before saying research is free to resume.

### Withdraw unassigned parts

Withdrawal affects only parts the runner hasn’t assigned when it processes the request. Even under `stop`, the runner can assign another part to a peer. The stop keeps that peer from launching.

If you’re replacing parts, first decide whether research must wait between intakes. An intake blocks new producer sessions. A stop also pauses other launches and further turns, but a turn already under way can continue.

* If research can proceed, withdraw first and replace only the parts you confirm were withdrawn.
* If research must wait and you can pause all new sessions and further turns, [set and verify a stop](../reference/operations.md#verify-a-pause-or-a-drain) before withdrawing. Once you know which parts were withdrawn, submit their replacements. Verify that the runner accepted the new intake before [releasing the stop](start.md#release-a-controlled-launch) in line with the user’s instructions.
* If the user wants to minimize the gap without pausing other work, submit the replacement first. Leave out parts already assigned. Verify that the runner accepted the new intake and that `intake.held` is true before withdrawing the original. The runner can assign another part of the original intake or even finish it before accepting the replacement. A later `held: true` cannot show that the hold was continuous. Check both intakes for duplicate assignments.

If the user requires an uninterrupted hold and won’t allow a pause, explain the risk and resolve that choice before changing the intakes.

To withdraw the remainder, set `$intakeRequest` to the original intake request filename including `.json`. Give neither folders nor a reason with this option.

```powershell
python $runner intake $instance --withdraw $intakeRequest
```

Use the two filenames for different checks.

1. Find the withdrawal’s own `request` filename in `state.seen_requests` to verify collection.
2. Find the **original intake filename** in the `request` field of an entry in `state.intakes`. Its `withdrawn` flag records the instruction. If the original intake was refused, no entry exists. If it had ended already, the withdrawal changes no part.
3. Find the original intake in `intake.intakes` and check the part statuses. Only `withdrawn` parts were removed. Assigned parts continue through repairs and reconciliation. Even if all its parts were withdrawn, the intake can wait its turn before it ends.

If unassigned parts still show `waiting` after collection, check the flag and any refusals before trying again. Tell the user which parts went ahead.

For a replacement, compare both sets of assignments and address any overlap before lifting a stop. [Contact the peers involved](#message-a-current-session) if they need to know which version is current.

## Place a question for explorers

A question gives explorers a starting point. Leave room for them to follow an unexpected connection even when the question asks for a definite answer. An exploration can yield a useful insight and leave the question open.

Publishing a question neither assigns an explorer nor directs an attempt to follow that route. Check the wording carefully. There is no command to withdraw a published question.

Start with the open questions on the frontier. `q0` already covers the whole problem. Use [the canon commands](results.md#look-up-a-result-or-follow-its-dependencies) to check earlier accounts, merged questions, `questions --resolved` and `questions --proposals`. Read the grounds and review reasons. If a similar question already exists, check what it covers before adding another.

The frontier lists the `statement`. Researchers open the question to see the `grounds`. Make the statement understandable on its own. Identify the objects, the setting and what the user would like to understand. In `grounds`, explain what prompted the question and why it matters. Distinguish an analogy or suggested direction from a result already established. The top-level `reason` explains why you’re publishing this set.

Set `$file` to the path of a UTF-8 JSON file with exactly these keys and nonempty values. Replace the illustrative text with your own.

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

Use a nonempty array. Each ID must match `[A-Za-z0-9][A-Za-z0-9_-]*`, be distinct in the file and avoid `q0`, existing questions and aliases.

```powershell
python $runner questions $instance --file $file
```

A competing publication can take an ID and cause the runner to refuse the whole request. [Check what appeared](#confirm-a-direct-publication). Whether anyone takes up a published question depends on scheduling and availability. Formal settlement stops fresh explorations.

## Publish index descriptions

A researcher browsing the index needs to decide which folder or module to open. Describe the mathematics inside each one, then test whether a reader looking for a particular result chooses the right place. Keep the evidence of those tests. The runner can publish descriptions without checking the test results.

Read `index` and `index --due` with [the canon commands](results.md#look-up-a-result-or-follow-its-dependencies). Record the revision shown by `index`. If a publication intervenes, refresh both listings and check what changed before using a later revision.

In `index --due`, look for reports from readers who missed an element because of a description you plan to replace or confirm. Check what each reader was looking for and where they could find it now. Using a later revision without checking for new reports can clear reports you never considered.

### Write and test the descriptions

For each module, tell readers what they can find there and under which hypotheses. For a folder, characterize the mathematics across its modules, including material a reader might miss and distinctions from neighboring folders. Read [the guidance on descriptions and tests](../reference/records.md) and, for folders, [the organizer's guidance on boundaries and growth](../reference/organizer-output.md).

Prepare the files outside the instance. In [the odd-sum example](start.md), the definition is in the module `OddSum.Defs`. The layout below also shows where to put a folder description if the library later acquires a folder called `OddSum.Bounds`.

```text
descriptions/modules/OddSum/Defs.md
descriptions/folders/OddSum/Bounds.md
descriptions/purposes.json
```

Use plain paragraphs without headings or code fences. A module description takes one paragraph. A folder description can take several. If a folder contains material that belongs elsewhere, describe what readers will actually find there. Add a final paragraph beginning `Boundary:` to explain what’s out of place and where it belongs.

The **blind descent test** shows a reader one level of the proposed index. For each search question you supply, the reader chooses which folders or modules to open. The test keeps the intended destination hidden.

In `descriptions/purposes.json`, put the search question in `purpose` and the expected folder or module in `target`. When writing a new search question, use the canon’s terms, names and formulations for the mathematics the researcher already knows. Explain what they need to find without naming the destination or copying its description.

For each reported miss, preserve what the reader sought and the terms they used at the time. Adding a name they learned only after finding the result can make the description seem more useful than it is. If the result has moved, test the description that should lead to it now.

Include every applicable purpose from the reports and cover less obvious uses too. Supply at least one purpose per module and three distinct purposes per folder. Put the entries in a single array. Here’s a complete example for the module alone.

```json
[{"target":"OddSum.Defs","purpose":"How does OddSum.oddSum handle the empty sum?"}]
```

When a name denotes both a folder and a module, specify which one the reader should open, for instance `OddSum.Bounds (folder)` or `OddSum.Bounds (module)`.

Set `$folder` to the directory containing `descriptions/`. The test uses model calls. Check the [account and output options](results.md#search-by-meaning) before starting. The operator's `--model`, `--effort` and `--out` options work as for search.

```powershell
python "$skill/runtime/search.py" $instance --descent-test $folder
```

The test passes for a purpose if the reader chooses to open the target. A reader who chooses a module inside a folder might still miss that folder in the listing one level up. Test the folder separately to check the earlier choice.

The test can take minutes. If interrupted, repeat the command to retrieve the result. Exit 1 can indicate that a reader missed the target or that the command failed. Check the output for a new receipt before relying on `descriptions/tests.json`. Even on exit 0, look for **untested** levels. Retry them when the reader is available.

Read the choices for each purpose. A vague description can attract readers looking for unrelated results and still pass every test aimed at that item. To check whether it draws readers away from a neighboring item, give the neighbor a purpose of its own and check the choices for that purpose too.

For each miss, compare the description with the ones the reader chose. If the purpose misstated the need or asked for something absent, correct it. Otherwise revise the description. Test again before publishing. Success applies only to the purposes tested.

### Submit the descriptions

Set `$revision` to the publication number you read in `index`. Omitting it uses the current revision.

```powershell
python $runner describe $instance --folder $folder --reason "Point readers to the definition of oddSum" --revision $revision
```

The command checks names and format and copies the texts. It leaves `descriptions/tests.json` out of the publication. The canon marks operator descriptions as tested even without a receipt, so later readers cannot tell which purposes passed. Keep the purposes, descriptions and `tests.json` together outside the instance, even when you used `--out` for working files.

## Confirm a direct publication

For both questions and descriptions, verify what the runner installed and whether it is still current.

A request in `state.seen_requests` can still be waiting or in progress. While it’s queued, look for the request filename in `state.publish_queue`. During publication, look under `state.publication` for a null `session`. Match the question set and reason or the path in `descriptions.folder`. Record the event ID if you see it.

After processing, find the event in `knowledge/events/<event-ID>.json` and its `Publish <event-ID>` commit in the instance repository. Check the contents of that commit if another publication has since changed the files.

* For questions, compare the reason and all proposed entries with `knowledge/questions/<event-ID>/questions.json`. Read the frontier and open the question by ID to verify the wording and grounds.
* For descriptions, `knowledge/descriptions/<event-ID>/descriptions.json` gives the reason, revision, names and any targets `skipped` because they disappeared. The lists contain names only. Compare the actual text under `canon/descriptions/` at that commit with the request copy, then check the current index and `index --due`. Publishing descriptions requires no Lean build and sends no change notice. Running sessions can see the new text the next time they open a listing.

If the request is seen and no longer pending but there is no matching publication, check for refusal. A matching question ID alone could belong to a competing request. If two identical requests cannot be distinguished, report the content you verified and leave the attribution uncertain.
