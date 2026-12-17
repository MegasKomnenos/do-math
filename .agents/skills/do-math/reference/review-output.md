# Record the review

Write each judgment for the researcher who will use it. Someone checking a proof in the canon may see only the reason for your verdict. Someone reading the log needs to know what the contribution changed. Bring the evidence together in your feedback for readers who need to examine the full review.

The runner reads your decisions from `output/assessment.json`. Use `task.kind` to choose the format.

| Assignment | What to decide | What the runner does |
|---|---|---|
| [Candidate](#candidate-assessment) (`candidate`) | Whether to publish, how to judge each element and proposal, and what findings to record | The runner applies your judgments to the additions and replacements it installs. A conflict can delay part or all of the proposal. |
| [Comprehensive review](#comprehensive-assessment) (`comprehensive`) | What you found about the published work and which verdicts or resolutions need to change | The runner queues the review for publication. A proof verdict can change only if the name and version still match when the runner acts. |

For either assignment, you can [request a repair](#requesting-repairs). Give the peer a separate account of what needs correcting and why.

Keep drafts under `work/` until you have both complete independent reports and have finished your own review. Put the feedback and any repair request in your own `output/`. Write `output/assessment.json` **last**. The host can end the session as soon as the files pass their checks.

## Feedback for either assignment

Write your feedback in a separate file, normally `output/feedback.md`. In `feedback`, give the path relative to `output/`. Use forward slashes and omit `..`. Do not put filesystem links in the output. Reserve the top-level names `change.json`, `applied.json`, `provenance.json`, `verify.json` and `index_reports.json` for publication.

Identify both sub-reviewers by model. Explain what you checked yourself, whose findings you adopted, how you verified them and how you resolved any disagreements.

Cite the elements, files and passages that support the important claims, including those made in prose. Describe how far any defects extend and what you couldn’t assess.

For a candidate, compare the proposal with the original work. Account for omissions and the peer’s additions. For a comprehensive review, address each part of the assignment and trace the consequences through the arguments that use the results.

### Corrections for the organizer or operator

If the account of `q0`, a peer’s description of discoveries about `q0` or a folder description needs correction, start a feedback paragraph with `For the organizer:`. Quote the affected sentence. Explain the problem and give the evidence. If a description also failed to lead a reader to an element, include an `index_reports` entry.

The label helps an organizer find the correction in published feedback under `knowledge/changes/<id>/` or `knowledge/reviews/<id>/`. It sends no message. If you exclude the candidate or the runner defers the entire publication, the organizer won’t find the feedback there.

If a running organizer needs to know about a problem in a published passage right away, use `commands.message` to send the location and the published evidence. Keep unpublished feedback in the review. The organizer may finish before reading your message. A later organizer sees only their own inbox.

If the problem in words differs from the root in Lean, start a paragraph with `For the operator:` and give the evidence. Use the same opening to report a problem with a command or the runner that affects the research. Put the paragraph in `contribution` for a candidate and in feedback for a comprehensive review.

## Candidate assessment

Include the five fields below in every candidate assessment, even if you exclude the candidate. Add the judgments and evidence this particular candidate requires. Use nonempty strings for reasons and the contribution, JSON booleans for decisions and arrays for lists.

| Field | What to record |
|---|---|
| `publish` | Use `true` to select the candidate for publication or `false` to exclude it. |
| `reason` | Explain your decision, including what remains useful despite any adverse verdicts. |
| `contribution` | Assess the work as a whole for readers of the log. This text stays with the original description even if the runner publishes only part of the candidate. Make clear what depends on a proposed change. |
| `feedback` | Give the path to your feedback file relative to `output/`. |
| `elements` | Give one object for each name in `added` and `replaced` in the frozen `prepared.json`. Use `[]` if both lists are empty. Edits confined to a record receive no element verdict. Discuss them in feedback. |

Judge replacements, corrected bibliography entries, questions and resolutions separately from the decision to publish. If you exclude the candidate, check [what to omit or decline](#exclusion). The examples below show individual fields in `assessment.json`. The [complete example](#example-of-a-complete-candidate-assessment) shows how several decisions fit together.

### One entry for each element

Use the full declaration name in `element`. Include `correct`, `accepted` and `reason` in every entry. [When to write `replaces`](#when-to-write-replaces) explains which entries need that field too.

Readers may see `reason` beside the element in a view or on the frontier. Give them enough evidence to understand the judgment without opening the full feedback.

| `correct` | When to use it | What the reader needs in `reason` |
|---|---|---|
| `confirmed` | You completed the check and the proof establishes the Lean statement from the stated premises. | Explain what supports the proof and how far it applies. Give readers the correction for any minor error outside the argument. |
| `not_confirmed` | You completed the assessment and found the evidence insufficient. | Identify the exact gap, error or case the evidence doesn’t cover. |
| `undetermined` | You couldn’t complete the assessment. | Explain what prevented the check and what you did establish. |
| `not_applicable` | The element is a definition or a statement without a proof. | Say whether the formulation is faithful. Identify any duplicate and, for a statement, explain what would follow from settling it. |

For a theorem, look under `entries` in the frozen `prepared.json`. If you see `lean_proof: "complete"` or `written_proof: true`, there’s an argument to judge. Any text under `## Proof` counts, even if it contains only part of the argument. Reserve `not_applicable` for elements with no proof to judge.

Set `accepted` to true only for a confirmed proof that meets the enabled acceptance criteria. Otherwise, use false. If you hold a proof for improvement, begin your reason with what you confirmed. Identify the simplification or explain which part of the result relies entirely on a large computation and still lacks an explanation.

If the proof divides the problem into parts, explain in `reason` whether those parts pose distinct mathematical difficulties and which look worth pursuing. For a step that relies on a citation, say what you read or reproduced and what you didn’t check.

The runner computes settlement from the accepted proofs and the premises named in Lean. To determine whether a proof is formal, it checks whether the Lean proof is complete and which axioms it depends on, directly or indirectly. Do not add settlement or formality fields to the verdict.

### When to write `replaces`

The `replaced` list in the frozen receipt tells you which declarations the peer proposes to change. It doesn’t tell you which ones already have proofs. Check the current declaration **and its record**. A declaration ending in `sorry` can have a written proof. A proof under another name has its own verdict.

If the canon has changed since preparation, judge the proposal against the evidence now available and explain the change. The runner checks for conflicts before installation.

| What the candidate proposes | What to write |
|---|---|
| An addition, including a separate declaration with `proves` or `refutes` | Omit `replaces`. |
| The first proof under this name, which currently has neither a complete Lean proof nor a written proof | Omit `replaces` or set it to true. The check rejects false. |
| A replacement for a proof already in the canon | Set `replaces` to true or false and explain which proof should remain under this name. |
| A replacement whose target has since been retired | Check the surviving proof and explain the move. Give `replaces` for the name in the frozen proposal. Use false to decline the change or true to select it. If the name is still absent at publication, the runner sends a selected replacement for reconciliation. |

Apply [the replacement requirements](change-format.md#replacing-a-proof) to the set of proofs you would install under your actual verdicts. Two new proofs may each rely on an old proof that the other would displace. Keeping one old proof can break the cycle.

First check which proofs settle the statement. If you would replace them all, each of those replacements needs your confirmation and acceptance. Apply the same check separately to the proofs that settle the statement formally. A written proof left in place can preserve settlement even if the statement loses formal settlement.

For each replacement that must preserve either guarantee, trace its premises through the theorems the candidate adds. Every new theorem in that chain also needs your confirmation and acceptance. If one falls short, give it its own verdict and decline the replacement that depends on it. Explain why in the replacement’s `reason`. The runner checks again at publication.

With `replaces: false`, the runner leaves the proposed proof, its verdict and any revised record for that declaration out of the canon. An explicit finding can still affect the old proof.

If you decline a replacement, explain why in the element’s `reason`. If the candidate includes an approach entry about that proof, explain your decision in the commentary there too. Even an entry about a different method for the same statement prevents the runner from creating a separate entry for the declined proof.

If the candidate supplies no entry for that statement, the runner can create one from the title and description, any written proof in the proposed record and your reason. That entry has no separate review commentary.

### Evidence for a complete Lean proof

If a candidate offers a complete Lean proof, run `commands.verify` yourself, even if you plan to decline the replacement. The command compiles the frozen candidate against a copy of the current canon. Use the same options, timeouts and exit codes as for [preparation](change-format.md#preparing-the-candidate). A new verification build requests a fresh compilation of the changed targets and skips the peer’s description tests.

Read `axioms` in the summary and under each theorem in the `entries` section of `work/verify/outcome.json`. Compare those axioms with the list in force.

If another publication changes something your judgment relied on, verify again and check the returned build ID. Repeating the command can return the same build. If the Lean environment changed, follow the [Lean guide](lean.md) to compare the build’s `environment_key` and `version` with the corresponding fields in the current broker’s `status` report. Report any mismatch and any limits on what you could check.

Include the following field at the top level if you confirm **any** complete Lean proof in the candidate, whether in `elements` or through `validates` with proof version `"candidate"`. This includes a proof you hold for improvement or a replacement you decline.

```json
"formal_check": {"build": "<build ID returned by commands.verify>"}
```

Use the build ID from your latest successful verification. The file check requires a completed build from this review session with successful results for every module and freshly compiled targets. The verification record must show that the build succeeded and that its `tree` matches the one in the frozen candidate’s `prepared.json`.

If you verified different files, run `commands.verify` again on the restored candidate and recheck the proofs and reported axioms before confirming them. Resolve any subsequent failure before relying on a build. A successor must run a new verification. At publication, the runner builds against the latest canon.

Verification covers the entire frozen proposal, including replacements you plan to decline. An intervening publication can prevent a build even if a proof worked in its original setting. Check whether the command could apply the proposal, whether Lean ran and what it reported. If Lean rejected the source, locate the error. A failed build alone doesn’t disprove a proposition.

Without a successful verification in this session, you can’t confirm a complete Lean proof in the candidate. Use `undetermined` if you couldn’t complete the check. Use `not_confirmed` if you established a defect in the submitted argument. In each case, explain what the evidence shows.

### Commentary on each approach entry and question account

If you select a candidate for publication, readers of an approach entry or question account may see your commentary without the rest of the assessment. Include the qualifications they need to use that text. Your commentary replaces the previous one in full, so preserve earlier observations that still matter.

Give one `entry_reviews` object covering every such text in the candidate. Use each file’s exact path relative to the candidate root, with forward slashes, even if a question has since merged. In this example, the reviewer warns readers about the approach and judges that the account needs no comment.

```json
"entry_reviews": {
  "approaches/Small/bound/cases.md": "The estimate fails for negative inputs. The argument here concerns natural numbers.",
  "questions/qbound.md": null
}
```

Use `null` only if neither earlier observations nor a new comment would help the reader. If the text enters the canon, the runner publishes it without a review section, removing any earlier commentary. The check fails if you omit a required path, give a blank string or add an unrelated path. If the candidate has no such texts, omit the field or use `{}`.

The runner appends nonempty commentary under `## Review` with the change ID and revision. When a text is replaced, look for its previous version and comments in the history.

If the runner publishes only part of the candidate, it omits the paths of deferred texts from `entry_reviews` in the published assessment. Your original judgments remain in your session’s `output/assessment.json`. The reviewer of the reconciled candidate decides what commentary the resubmitted texts need.

### Questions and resolutions

Give one judgment per proposal in the corresponding array. If there are no proposals of that kind, omit the array or use `[]`.

**New questions.** In `questions`, set `proposal` to the proposed question’s `id`. Set `verdict` to `admitted`, `declined` or `revise` and explain your choice in `reason`.

* For a duplicate, use `declined` and put the existing question or alias in `duplicate_of`. Use this field only with `declined`. Say where a useful refinement belongs.
* For `revise`, explain what needs clarification.

**Resolutions.** In `resolutions`, set `proposal` to the resolution’s `id`. The manifest’s `question` field identifies the question being answered. Set `resolved` to true if you select the candidate for publication and the account answers the question as worded. Otherwise, use false. If the runner defers the account, it also defers the resolution.

In `reason`, explain what supports the answer or what remains unanswered. For an open-ended question, say what researchers can now explain and whether that supplies the understanding the question asks for. Identify any further work the candidate didn’t preserve.

```json
"questions": [
  {"proposal": "s123-sign", "verdict": "declined", "duplicate_of": "qsign", "reason": "The same sign change is the subject of qsign. The sharper endpoint example belongs in its account."}
],
"resolutions": [
  {"proposal": "upper", "resolved": false, "reason": "The argument leaves the endpoint open."}
]
```

### Corrected bibliography entries

If `change.json` lists keys under `replace_bibliography`, give one judgment per key in `bibliography`. Otherwise, omit the array or use `[]`.

Set `key` to the listed key. Set `replaces` to true if the corrected entry in the candidate’s `bibliography.bib` should take the place of the published one. Use false to keep the published entry. In `reason`, say what you compared and where you confirmed the corrected details.

```json
"bibliography": [
  {"key": "Example2003", "replaces": true, "reason": "Both entries describe the same article. The registry record confirms the added DOI and the page range."}
]
```

With `replaces: false`, the runner leaves the published entry in place and can still install the rest of the candidate. Citations of that key then lead to the published entry, including citations in the candidate’s own texts. If one of those texts relies on the correction, explain the consequence in your feedback.

### Example of a complete candidate assessment

Here the peer proposes to replace a proof with a written argument that divides the problem into cases. The argument works, but the existing proof shows that a single estimate suffices. With `decline_reducible_proofs` enabled, the reviewer confirms the proposed proof, withholds acceptance and keeps the old proof. Publishing the candidate still makes the new approach entry available to readers.

```json
{
  "publish": true,
  "reason": "The new approach entry explains how to avoid the extra case split.",
  "contribution": "The argument recovers the bound on the same range as before. The new entry explains why the uniform estimate suffices at the endpoint too.",
  "feedback": "feedback.md",
  "elements": [
    {
      "element": "Small.bound",
      "correct": "confirmed",
      "accepted": false,
      "replaces": false,
      "reason": "The cases cover the full range. The uniform estimate used for positive inputs already includes zero, as the existing proof shows. Keep that shorter proof."
    }
  ],
  "entry_reviews": {
    "approaches/Small/bound/cases.md": "The case argument works. Its endpoint calculation is unnecessary because the uniform estimate includes zero."
  }
}
```

### Exclusion

If you set `publish: false`, the runner leaves the canon unchanged. You still need to judge every element and proposal and give the contribution, reason, feedback and any required build evidence.

Use `declined` or `revise` for proposed questions. Set `resolved` to false for each resolution. Leave `concerns` and `findings` empty or omit them. You don’t need `entry_reviews` because no text will be published. Explain any problems in feedback. You can still submit an index report and request a repair.

## Comprehensive assessment

In a comprehensive review, report what you found about published work. Include `feedback` and `findings`. You may also include `concerns` and `index_reports`. Omit the candidate’s publication decision, element list, contribution and entry commentary.

In your feedback, explain which uses you traced, what each application still needs and what you found in any checks the operator requested. Identify unresolved conflicts.

For each concern in `task.concern_targets`, check the [current status of each target](tools.md#following-an-objection). Answer each outstanding objection under the full published concern ID. If you can’t resolve a doubt, explain why and use `undetermined`. If there are no findings, use `"findings": []`.

Suppose one concern asks whether the statement of `Small.lastTerm` and the proof under `Small.lastTermByCases` cover the empty sum. At revision 17 an organizer moved the proof to `Small.lastTerm`. The assignment now lists that name once. After verifying the move and the current proof version, the reviewer gives two findings under the same concern ID. The first addresses the statement. The second addresses version 17 of the proof.

```json
{
  "feedback": "feedback.md",
  "findings": [
    {
      "concerns": ["c123/boundary"],
      "proof_versions": {"Small.lastTerm": "statement"},
      "status": "confirmed",
      "reason": "The proposed application includes the empty sum. The lemma requires a last term, so that application needs a separate case at zero."
    },
    {
      "concerns": ["c123/boundary"],
      "proof_versions": {"Small.lastTerm": 17},
      "status": "cleared",
      "reason": "The proof correctly uses the positive length assumed in the lemma."
    }
  ]
}
```

The runner publishes this assessment under `knowledge/reviews/<id>/`. Decide separately whether to request repairs.

## Concerns and later findings

A **concern** raises a doubt for investigation and leaves proof verdicts unchanged. A **finding** records what you established and can direct the runner to change a verdict or reopen a question. You can include either in a comprehensive review or a candidate assessment with `publish: true`.

### Raising a concern

```json
"concerns": [
  {"id": "boundary", "proof_versions": {"Small.bound": 12}, "reason": "The base case may be missing.", "evidence": "Compare the lower limit in the statement with the first case in the record."}
]
```

Give each concern an `id` that’s unique within the assessment. Start it with an ASCII letter or digit and use only ASCII letters, digits, underscores and hyphens. Explain the doubt in `reason` and point to the relevant steps or cases in `evidence`.

Use `proof_versions` to [identify each argument you examined](#identify-the-proof-you-examined). For a question about the claim itself, such as whether the intended domain includes zero, use `"Small.bound": "statement"`. Use the same value when answering that question. A replacement proof can leave the wording in doubt.

At publication, the concern’s full ID becomes `<publication ID>/<id>`. You can name only published concerns in a finding. A concern raised in the same assessment has no published ID yet.

### Record the conclusion and its consequences separately

Give each finding a nonempty `reason`, a `status` and a `concerns` array. List the published IDs of the concerns the finding addresses, or use `[]` if none apply.

In `findings`, `status: "confirmed"` means you confirmed **the defect**. In `elements`, `correct: "confirmed"` means you confirmed **the proof**. Use `cleared` when you rule out the suspected defect and `undetermined` if you couldn’t complete the check.

The status applies separately to each concern and each of its targets you identify in `proof_versions`. Use separate findings when the answers differ. To change a proof verdict or withdraw a resolution, specify the action separately.

For example, a peer investigating a repair request may show that the earlier reviewer was mistaken and propose no edits. Check the objection and response against the proof yourself. If the verdict needs correcting, select the candidate for publication and specify the correction in a finding. Excluding the candidate would leave the verdict in force.

| Field | Effect |
|---|---|
| `invalidates` | An array of element names. Withdraw confirmation of those proofs and explain the defect in the reason. |
| `validates` | An array of element names. Establish or restore confirmation of those proofs. |
| `proof_versions` | Identify the targets you answer for and every proof you invalidate or validate. Omit this field for a finding about resolutions alone. |
| `accepted` | A boolean allowed only with a nonempty `validates`. Give the acceptance judgment for all the proofs you validate here. Use separate findings for different judgments or reasons. |
| `withdraws` | An array of resolution IDs. Withdraw only those answers. |
| `reopens` | A map from a question ID to all the current resolutions you examined. Withdraw all those answers. |

When you validate a proof, always give `accepted` explicitly. Explain why the proof works and why you’re applying any hold. When a withdrawal or an explicit acceptance decision takes effect, your reason appears beside the verdict.

After a withdrawal, you may still see `accepted: true` in the saved verdict. The proof can’t settle its statement while confirmation is withdrawn.

When reading earlier assessments, check whether the reviewer specified `accepted` when restoring confirmation. If the field was omitted, the runner keeps the previous value. With `true`, the proof counts as accepted again. With `false`, it stays on hold. The earlier reason may reappear too.

You may be asked to check a published proof without anyone suggesting a defect. To record the first confirmation of a sound proof in that case, use `status: "cleared"` and `concerns: []`. Name the proof in `validates`, give its version in `proof_versions` and state your acceptance decision in `accepted`.

### Identify the proof you examined

Several different arguments can appear under the same declaration name over time. Use separate findings for different versions under one name. If you’re answering a concern about the statement and also changing a proof verdict, give the proof action its own finding.

* **For a published proof**, read `view <element> --full` and record the integer beside `proof version` as you examine the argument. An initial declaration starts at 0. A later number identifies the revision that installed this proof under this name, even if only the written argument changed. A later verdict leaves the number unchanged. Copy the number from the view of the declaration you examined. A later publication may have changed another proof of the same statement.
* **For a proof proposed in this candidate**, use the string `"candidate"` as the value for the name of the addition or replacement in the frozen files, as in `"proof_versions": {"Small.bound": "candidate"}`. Keep the ordinary judgments on the proposal in `elements`. For a finding about the argument the proposal would displace, use the published proof’s number.

For example, if you examined version 12 of a published proof, you could withdraw confirmation with the following finding.

```json
{
  "concerns": [],
  "status": "confirmed",
  "reason": "The induction starts at one and supplies no argument for the required case at zero.",
  "invalidates": ["Small.bound"],
  "proof_versions": {"Small.bound": 12}
}
```

Check the version again after reading the Lean source or other evidence separately and before submitting the review. If `view` reports a publication in progress, retry after it finishes.

If the version changed, use `view <element> --part history` to distinguish the arguments. Keep the original number with any action on the earlier proof. A finding on that version can’t clear an objection to its replacement. Check the current proof on its own evidence. If a correction removed the defect, explain that outcome without withdrawing confirmation of the new proof.

If an organizer retired an alternative, follow the old name to the surviving declaration. Check the proof there before acting on it and use the version shown under that name. An action that arrives under the old name after retirement stays in the published assessment and leaves the verdict under the surviving name unchanged.

### Which decisions take effect

While a review waits in the queue, another publication can change the proof. For a candidate, the runner first installs the parts that can enter the canon. It then checks each proof named in the findings separately. A comprehensive review acts on the published proofs in place when the runner applies it.

* An action with a numeric proof version applies only if that version is still in place under that name. In the example, a declined or deferred replacement can leave version 12 in place, so the withdrawal can take effect. If the replacement entered the canon, the finding remains evidence about version 12 and leaves the replacement’s verdict unchanged.
* An action marked `"candidate"` applies only if this publication installs that proposed proof. If the runner publishes the account but defers the proof, the finding concerns an uninstalled proposal. It can’t change the old proof’s verdict.

If a finding in a candidate review withdraws confirmation without naming a concern, the runner creates a concern for comprehensive review. If the runner skips the withdrawal, it creates no concern. A finding in a comprehensive review doesn’t automatically trigger another review.

After a verdict changes, the runner recomputes settlement. Another proof can still settle the statement. A deduction that relies on that statement keeps its own verdict unless a finding changes it separately. Trace the actual uses and explain which conclusions still follow.

### Withdraw a resolution

Read the question’s current account and the evidence for each answer listed under `Resolved by`. If one answer fails, use its full ID, as in `"withdraws": ["c17/bound"]`. Another accepted answer can keep the question resolved.

If the objection defeats every answer, list them all, as in `"reopens": {"q3": ["c17/bound", "c21/estimate"]}`. Check again after a merge. An answer added after your review stays in force until someone examines it. Replacing the account alone leaves resolutions unchanged. Only formal settlement of the root or its negation resolves `q0`.

## Reports about the index

In either kind of assessment, use `index_reports` to report a description that failed to lead a reader to an element. Give an array with one object per case, exactly as shown below, or omit the array if it’s empty.

```json
"index_reports": [
  {"description": "Small.Bounds", "element": "Small.lower", "purpose": "How small can a partial sum be?"}
]
```

Name the folder or module and the element the reader missed. In `purpose`, describe what the reader was looking for in the terms they used at the time. Adding a name they learned only after finding the result can hide the problem with the description.

A candidate review can also name the candidate’s modules, their folders and new elements. Comprehensive reviews use canon names only. The runner keeps structured index reports even if you exclude the candidate. A report can guide an organizer only if its target exists.

## Requesting repairs

To request a repair, write one nonempty `output/repairs/report.md` covering every item worth sending. If you decide against a repair, leave no `repairs/` folder. Keep your observations in the relevant reasons, commentary and feedback.

Write the request so a peer can work from a copy of that folder. Give the version and location of each affected claim, explain the defect and provide the evidence. Include supporting files under `repairs/` and give paths relative to that folder.

Distinguish defects in published work from changes proposed in the candidate. Say what the peer should check if the runner defers a proposed correction or you exclude the candidate. Make clear which points are suggestions. Leave the account of `q0` and maintenance of existing module and folder descriptions to the organizer.

In a comprehensive review, you can request an ordinary repair. In a candidate review, check `task.repair_round`. Zero means the ordinary round is available. A positive number means it’s already been used.

To request another repair after the ordinary round, include a nonempty `repair_exception` in `assessment.json`. Explain the outstanding defect and why its consequences justify another peer and a full review. Omit the field for an ordinary request or whenever you leave out the `repairs/` folder.

Keep the feedback and assessment outside `repairs/`. The runner copies the request to one peer after publication or when you exclude the candidate. A published change or comprehensive review also includes your output files, so readers can consult the request and its attachments alongside the review.

If the runner defers work for reconciliation, one peer receives both the details of the conflict and your repair request. A conflict alone can send work to a peer even if you requested no repair. If publication fails and the runner assigns a replacement peer in the original pipeline, that peer receives the earlier review. The next candidate gets a fresh judgment.
