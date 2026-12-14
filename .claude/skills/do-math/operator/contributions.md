# Bringing the user's instructions and work into a run

A **condition** tells researchers how the user wants the work conducted. A mathematical suggestion remains a suggestion. A proof or a proposed correction needs a peer and review. You can place questions and publish index descriptions directly, so you are responsible for their quality.

Use the paths and request checks in [Operations](../reference/operations.md). Write the files in English, in UTF-8. Keep preparation files outside the instance. A change to the proposition requires [a new instance](start.md).

## Reach the right sessions

For a standing instruction, including a limit on computation or resources, write a separate text file and run

```powershell
python $runner input $instance --file $condition
```

Check the returned `input` path and contents under `control/inputs/`. At each new launch the runner reads the `.txt` files there in filename order. Later conditions override earlier ones on the same matter. Check that order against the intended changes. Before the first start, give all conditions that should apply throughout the run. An input instructs researchers. It cannot enforce a spending or execution limit.

During a run, give the standing input first. Then check `status` for existing sessions, including any starting during the change. In `sessions/<id>/input.json`, `user_inputs` shows what each received at launch. A resumed turn keeps that snapshot. For each running session missing the new condition, send the same text with a short introduction explaining that this standing input came after its launch. Recheck sessions that were still starting. For an instruction confined to one current session, use just the message.

```powershell
python $runner message $instance $sessionId --file $message
```

Keep the returned `message` path. The live host can accept a message even while the session waits for another turn. The hook picks it up after a tool call or batch by the main session. It can wait through a long calculation or an entire turn. A session that ends without another call may never receive it. Subagents and separate paper and package sessions do not receive it.

* Still in `messages/` means waiting. The same file under `messages/delivered/` means the hook picked it up. That does not establish that the session read every word or acted on it.
* Keep each message within 9,900 characters. Claude's 10,000-character allowance includes the sender line. If the result says `shortened`, the session gets the beginning and a path to the full text, even though the delivered file holds everything. Send what was missed in short, clearly ordered messages. Codex is configured for full delivery. Further messages can wait for later calls on either CLI.
* Check the subsequent response or work when the effect matters. Report sessions you could not reach. A new condition governs remaining work. It does not by itself redo completed work or revise published judgments.

### Preserve what the user meant

Read earlier inputs on the same matter. Quote English instructions as the user gave them. For other languages, label the faithful English translation as the user’s words in translation. Keep the non-English original outside the instance with your preparation materials and omit its path from the input. Ask when translation would change the requirement.

Mark your own explanations as yours, including context, the operational consequence you infer and any example you supply. Give only reasons the user gave. Say when none was given. If applying the condition requires a reason you lack, ask. For instance, explaining a request for a simpler proof in terms of dependency count can lead a reviewer to count lemmas instead of reading the argument. Leave the application to the researchers where the user has left it to their judgment.

Name any earlier input you are correcting, including a mistranslation. Say what changes, what stands and which of your own explanations you retract. When referring to evidence, identify the texts you read and those you did not, and ask researchers to check the originals. If an actual decision exposes an ambiguity the user needs to resolve, show them the relevant texts and ask about that case. Record the answer without extending it to other cases on your own.

### Lift a condition

Check published review reasons and later inputs before choosing how to lift it.

1. For a partial change, or where published judgments rely on the condition, keep the history visible. Give a new input naming the earlier file and specifying exactly what the user lifted. Do the same if removing a file would leave a dangling reference in another instruction that must stay.
2. Otherwise move the entire input and any inputs that only correct it to `control/inputs-removed/`. Create that directory if necessary. In its `README.md` record what you moved, when and why. To restore the original position in the sequence, move the file back under its original name and check later overrides.
3. In either case, tell current sessions that still have the old instruction what the user changed, using `message`. Verify future launch snapshots separately. A move changes only what future sessions receive.

## Submit mathematics for review

Use `submit` for material one peer can develop and one review can assess in a single change. Examples include mathematics supplied by the user and a result in an earlier notebook that no pipeline is carrying into the canon. A standing input pointing at a separate collection would leave it outside the searchable library.

Put a nonempty `report.md` at the top of a folder with the Lean files, evidence and other material it needs. Include no symlinks or junctions. Write for a peer who has no conversation with you. State the contribution, its provenance, the relevant declarations or questions and the exact sources to check. Explain what was established, where work stopped and whether anything shows that the approach must stop there. For a correction give the current passage, the contrary evidence and both locations. Make your own reading limits clear.

```powershell
python $runner submit $instance --folder $folder --reason "Recover the unreported boundary case in the producer's notebook"
```

Use a nonempty reason that explains your actual submission. The command copies the folder and prints a request path and file count. Later edits to the original do not reach the peer. The peer checks and develops the material and can propose all, some or none of it.

1. After collection, match the request filename to `sessions/<id>/submission.json` and find the `state.pipelines` entry whose `producer` is that ID and whose role is `submission`. The ID names a copy of the material, with no live producer session. A folder alone can survive a failed copy or interrupted save. A seen submission with no matching pipeline was refused. Check `state.last_error` and correct the cause before resubmitting.
2. Follow `<pipeline>:peer` in `state.jobs` and the pipeline's review. If the review excluded its candidate, read `contribution` in the review session's `output/assessment.json`. Check for a requested repair even after exclusion.
3. For each pipeline with a `record`, inspect `knowledge/changes/<record>/`, especially `provenance.json`, `assessment.json` and `applied.json`. Even when a pipeline has no `record`, find every child pipeline whose `submission.task` equals this pipeline’s `id` in `state.pipelines`. Repeat for each child. Concurrent changes can leave some or all of a candidate for a new peer to reconcile. [Results](results.md) explains how to verify what entered and what it establishes.

Divide unrelated work into separate submissions to reduce conflicts over replaced texts. If one part needs what another part establishes, consider ordered intake.

## Bring in a development in order

Use `intake` when new research should wait for a development. For a new instance, submit it after `init` and before `start`. Use one folder for a small development or one per part in dependency order. Each follows the submission layout. A peer receives only its part of this delivery. Give its position, sources and the exact declarations it needs from earlier parts. Write one reason that makes sense to every peer.

```powershell
python $runner intake $instance --folder $part1 --folder $part2 --reason "Bring in the user's construction before research begins"
```

The command checks every folder, copies the parts and returns `request` and a list of file counts under `parts`. The runner checks the copies at collection. Match the request filename to `intake.intakes[].request` in `status`. Until collection, `intake` can be null. A seen intake without a matching entry was refused. Investigate before sending again. Repeated requests can submit the same development twice.

While `intake.held` is true, the runner launches no attempts, explorations or formalizers in any pool, **including new sessions continuing existing tasks**. Current sessions keep working across turns. Peers, reviews, organizers and publications can proceed. A stop still blocks session launches, though the runner can assign a part to a pending peer. A drain permits intake processing. Neither a drain nor formal settlement finishes the run while intake remains open.

Read `parts` in order. A `waiting` part has no pipeline. An `in_progress` part has been assigned, even if its peer has yet to launch. Its `pipelines` include repairs and reconciliation. The submission file identifies the part by the intake request filename followed by `:` and its one-based number.

**A part becomes `done` when all those pipelines finish, even if nothing was published.** The runner can assign the next part immediately, without the declarations it needs. Check the actual changes and any rejection reasons for each part. Tell the user about missing prerequisites promptly. `ended_at` records the end of that intake. Later intakes wait their turn under the same hold. Check `held` before saying that research is free to resume.

### Withdraw unassigned parts

When the user wants to withdraw the remainder, use the original request filename including `.json`. Give neither folders nor a reason with this option.

```powershell
python $runner intake $instance --withdraw $intakeRequest
```

If replacing parts while preserving the hold, send the corrected development as a new intake **before** withdrawing the old one. Otherwise the old hold can lapse first. Avoid duplicate copies of parts already assigned. When timing matters, check the current assignments again. A later part can be assigned while you prepare the replacement.

The withdrawal has its own `request`. Verify its collection and then check **the original intake**. Only parts marked `withdrawn` were removed. Assigned parts continue through their repairs and reconciliation. A wholly withdrawn intake can wait its turn before it ends. If the original request was refused or already finished, the withdrawal has nothing to remove. If eligible parts still show `waiting` after collection, check request order and the original intake's `withdrawn` flag in `state.intakes`. Reissue the withdrawal for that collected intake if still needed. Report any part that went ahead.

## Place a question for explorers

An operator question goes directly to publication. Read existing questions and their grounds first. Choose a substantial area of the problem where understanding more would matter. Several approaches failing in the same place might lead you to ask what happens there. State which objects and regime you mean, using canon names where available. If a related model suggested the question, identify what you want understood about the original objects.

Give explorers room to follow an idea. An exact question can be useful without a list of results to deliver. Explain in `grounds` why the subject matters and what prompted the question. The frontier shows the statement to incoming sessions. Readers open the question for its grounds. Avoid duplicating `q0`, which already covers the problem as a whole. You cannot withdraw a published question. A later change can resolve one whose premise no longer holds.

Write UTF-8 JSON with exactly these keys and nonempty values. Replace the illustrative text with your own.

```json
{
  "reason": "Two estimates for the number of edges become equal at density one half.",
  "questions": [
    {"id": "op-boundary", "statement": "What do graphs of edge density close to one half that nearly attain both bounds have in common?", "grounds": "The degree bound and the cut bound both leave room for equality near one half. Understanding when they can be sharp together could explain why neither estimate has resolved that case."}
  ]
}
```

Use a nonempty array. Each ID must match `[A-Za-z0-9][A-Za-z0-9_-]*`, be distinct in the file and avoid `q0`, existing questions and aliases. Use a prefix such as `op-`. Avoid `goal-`, which the runner uses for subinstance questions.

```powershell
python $runner questions $instance --file $file
```

A competing publication can take an ID and cause refusal of the whole request. Check the publication as described below. Publication makes the question available under the ordinary scheduling rules. It promises no exploration, particularly after formal settlement.

## Publish index descriptions

For each module, tell readers what they can find there and under which hypotheses. For a folder, characterize the mathematics across its modules, including material a reader might miss and distinctions from neighboring folders. A useful description lets someone recognize where to look before knowing the library's names. Read [the guidance on descriptions and tests](../reference/records.md) and, for folders, [the organizer's guidance on boundaries and growth](../reference/organizer-output.md).

Read `index` and `index --due` with [the canon commands](results.md). Record the revision shown by `index` when you read the material. If the two listings span a publication, refresh them and check what changed before using a later revision. In `index --due` find the reports from readers who missed an element because of a description you plan to replace or confirm. Check each reported purpose against the proposed text. Using a later revision could clear reports you never considered.

Prepare a folder outside the instance with paths like these.

```text
descriptions/modules/Lib/A/B.md
descriptions/folders/Lib/A.md
descriptions/purposes.json
```

Write plain paragraphs without headings or code fences. Write the entire description of a module as one paragraph. A folder may have several. Reserve a final paragraph beginning `Boundary:` for an actual departure from a natural division, explaining where the misplaced material belongs.

Put an array of objects such as `{"target":"Lib.A.B","purpose":"Find the sharp bound for a column of height two."}` in `purposes.json`. Use at least one purpose per module and three distinct purposes per folder. Draw them from the contents, including reported misses and less obvious uses. Ask as a reader would before knowing the answer. Avoid giving away the name or mimicking the description.

```powershell
python "$skill/runtime/search.py" $instance --descent-test $folder
```

A model sees the neighboring names and descriptions at one level. A purpose passes if the reader chooses to open the target for that purpose. It can take minutes. The operator's `--model`, `--effort` and `--out` options work as for [search](results.md). If interrupted, repeat the command to check for its result. Inspect the output and `descriptions/tests.json`. Exit 1 can indicate a failed purpose or an error. Exit 0 can include **untested** levels. Retry untested levels and address misses before publishing. Look at what the reader chose instead and test the revised descriptions again. Success speaks only to the purposes tested.

```powershell
python $runner describe $instance --folder $folder --reason "Clarify where to find column bounds" --revision $revision
```

Give the revision you read. Omitting it uses the current revision. The command checks names and form and copies the texts. It does not check the test receipt `descriptions/tests.json`. The canon treats operator descriptions as tested, so check them yourself before submitting.

### Confirm a direct publication

Follow the request filename in `state.publish_queue`. In `state.publication`, a direct publication has a null `session`. Match the question set and reason or the copied `descriptions.folder`. Record the event ID when visible. A seen request can still be waiting or publishing.

After processing, match the actual content and reason under `knowledge/questions/<event-ID>/questions.json` or `knowledge/descriptions/<event-ID>/descriptions.json` to the request. Check the event and corresponding `Publish <id>` commit. For questions verify the frontier. For descriptions inspect `skipped` for names that disappeared, then check the current index. Description publication builds no Lean and sends no change notice. Already running sessions can see the new text on their next listing.

If the request is seen and no longer pending but there is no matching publication, check for refusal. A matching question ID alone could belong to a competing request. If two identical requests cannot be distinguished, report the content you verified and leave the attribution uncertain.
