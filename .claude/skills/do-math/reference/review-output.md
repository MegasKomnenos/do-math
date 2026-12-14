# Record the review

Write the assessment in your own `output/assessment.json`. The runner reads it to act on your judgments. Write the full explanation in a separate file, normally `output/feedback.md`. If you want a peer to carry out repairs, add `output/repairs/report.md` and the supporting files the peer needs.

Choose the format for `task.kind`. A **candidate** assessment decides publication and gives a verdict for each proposed addition and proof replacement. A **comprehensive** assessment reports on existing work through findings. Both require the two independent reports and your own examination. Keep drafts in `work/` until the review is ready. The runner can end your session when the output passes its checks.

## Feedback for either assignment

Set `feedback` to the path of your explanation relative to `output/`, using forward slashes and no `..`. Do not put filesystem links in the output. Reserve the top-level names `change.json`, `applied.json`, `provenance.json`, `verify.json` and `index_reports.json` for publication.

Identify the two sub-reviewers by model. Say what you checked yourself, whose findings you adopted, how you verified them and how the evidence resolved disagreements. Explain the important assertions, the work behind them, the scope of any defects and what you could not assess. Cite specific elements, files and passages. For a candidate, address fidelity to the originals, including omissions and the peer's additions. For a comprehensive review, cover each assignment item and explain the consequences for actual uses.

When the account of `q0`, a peer's description of discoveries about `q0` or a folder description needs correction, begin a feedback paragraph with `For the organizer:`. Quote the affected sentence and explain the problem and its evidence. Organizers can read published feedback in `knowledge/changes/<id>/` and `knowledge/reviews/<id>/`. An exclusion or whole deferral creates no such publication. If the description also fails to lead a reader to an element, include an `index_reports` entry as well.

If a command or the runner behaves differently from the guides in a way that affects the research, give the evidence in a paragraph beginning `For the operator:`. Put it in `contribution` for a candidate and in feedback for a comprehensive review.

## Candidate assessment

For example, suppose the candidate offers a written proof to replace an existing proof and revises an approach entry. The reviewer confirms the proof, sees a clear simplification and decides the existing proof is better. The revised entry still has value.

```json
{
  "publish": true,
  "reason": "The revised approach identifies how to avoid the extra case split.",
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

Supply all five fields `publish`, `reason`, `contribution`, `feedback` and `elements`. The other fields depend on the candidate and your decisions. Use nonempty text for reasons and the contribution, JSON Booleans for decisions and arrays for lists.

- `publish` selects the candidate for publication. Give the reason for that decision in `reason`. A positive decision still leaves proof replacements, questions, resolutions and conflicts to be handled separately.
- `contribution` assesses the whole work for readers of the log. It stays with the original description even in a partial publication. Explain the scope of the result without assuming every proposed change will take effect.
- `elements` has one object per name in `added` and `replaced` in the **frozen** `prepared.json`. Use `[]` if both lists are empty. A record edit alone gets no element verdict. Discuss that edit in feedback.

### One entry for each element

Use the full declaration name in `element`. Give `correct`, `accepted` and `reason` for every entry. Use `replaces` as described below.

| `correct` | When to use it | What the reader needs in `reason` |
|---|---|---|
| `confirmed` | You finished the check and the proof establishes the Lean statement from its stated premises. | What supports it, the scope, and any correction the reader needs to a minor error outside the argument |
| `not_confirmed` | You finished the assessment and found the evidence insufficient. | The exact gap, error or case outside the evidence |
| `undetermined` | You could not complete the assessment. | What prevented the check and what you did establish |
| `not_applicable` | A definition or a statement with no proof | Whether the formulation is faithful, any duplicate and, for a statement, what settling it would give |

A theorem has a proof if its entry under `entries` in the frozen `prepared.json` shows `lean_proof` as `complete` or `written_proof` as true. A nonempty `## Proof` counts as an offered argument. Use `not_applicable` only when there is no proof to judge.

Set `accepted` to true only for a confirmed proof that meets the enabled acceptance criteria. Otherwise use false. For a hold, begin the reason with what you confirmed and say exactly how the proof could be simplified or what part is established by unexplained large computation. For a division into subproblems, include your judgment of the division. For a citation, identify what you read or reproduced and what you did not check.

The reason can appear beside the element in a view or on the frontier. Make it useful without opening the full feedback. The runner computes settlement from the accepted proofs and the premises named in Lean. It determines formality from the completeness of the Lean proof and its transitive axioms. Do not add settlement or formality fields to the verdict.

### When to write `replaces`

| What the candidate proposes | What to write |
|---|---|
| An addition, including a separate declaration with `proves` or `refutes` | Omit `replaces`. |
| A first proof in place of a declaration with no proof | Omit `replaces` or use true. False is refused. |
| A replacement for a proof the canon already has | Give true or false and explain why this proof should or should not take its place. |

Use true only when the replacement should go in under your actual verdicts. For a statement that depends on the displaced proofs for settlement or for a settled formal proof, confirm and accept each necessary replacement and the added theorems it uses, including indirectly. If a required helper falls short, give the helper its own verdict and decline the replacement. Name the obstacle in the replacement reason. Check the choices together against [the candidate requirements](change-format.md). Keeping one old proof can break a cycle. The runner checks again at publication.

With false, the old proof, verdict and record stay in place. If the candidate carries an approach entry for that statement, explain the declined proof in the relevant commentary. Without an entry the runner can create one from the title and description, any offered written proof in the candidate's record and your reason. That generated entry has no separate review commentary. State enough in the reason for readers to understand the decision there.

### Evidence for a complete Lean proof

Use your session's `commands.verify` to compile the frozen candidate against a copy of the current canon. The options, timeouts and exit codes are the same as for `commands.prepare`. Verification targets the changed modules for fresh compilation and skips the peer's tests of descriptions. Read the summary's `axioms` and inspect the result in `work/verify/outcome.json`, which gives `axioms` under each theorem in `entries`.

If you confirm **any** complete Lean proof, including a held proof or a replacement you decline, include this field at the top level.

```json
"formal_check": {"build": "<build ID returned by commands.verify>"}
```

The check looks for a finished build of this reviewing session, successful modules, freshly compiled targets and a matching successful recorded outcome. Use the ID from the latest successful verification and resolve a later failed run before relying on it. A new session needs its own verification. Check the axioms yourself. If publication changes something the judgment relied on, verify again. Publication will build on the canon then in force.

If you cannot complete the compile, use `undetermined` for a proof you could not check and explain why. If Lean rejects the source, locate the failure. A failed invocation, invalid source and false proposition are different findings.

### Commentary on each approach entry and question account

When selecting a candidate for publication, give one `entry_reviews` object covering every approach entry and question account it contains. Use the exact path from the candidate root, with forward slashes, even if a question has since merged. For example,

```json
"entry_reviews": {
  "approaches/Small/bound/cases.md": "The estimate fails for negative inputs. The argument here concerns natural numbers.",
  "questions/qbound.md": null
}
```

Write one coherent current assessment of each text. It replaces the previous commentary in full, so preserve earlier observations that still matter. Use `null` only when you judge that no comment, including any earlier one, would help the reader. Null publishes the text without a review section. Omitting a required path, giving a blank string or adding an unrelated path fails the check. With no such texts omit the field or use `{}`.

The runner appends nonempty commentary under `## Review` with the change ID and revision. A deferred text waits for the review of the reconciled candidate to supply its commentary. The entry itself and the previous commentary remain available in history when replaced.

### Questions and resolutions

Provide one judgment per proposal in the corresponding array. When there are none, omit that array or use `[]`.

```json
"questions": [
  {"proposal": "s123-sign", "verdict": "declined", "duplicate_of": "qsign", "reason": "The same sign change is the subject of qsign. The sharper endpoint example belongs in its account."}
],
"resolutions": [
  {"proposal": "upper", "resolved": false, "reason": "The argument leaves the endpoint open."}
]
```

For `questions` use the proposed question's ID. Use `admitted`, `declined` or `revise`. Explain the decision. For a duplicate, use `declined` with `duplicate_of` naming the existing question or alias. Say where a useful refinement belongs. For `revise` explain what must be made specific.

For `resolutions` use the resolution proposal ID, which differs in purpose from the question ID. Explain why the account answers the question or what remains unanswered. Name any further work the candidate did not preserve. A deferred account defers its resolution too.

### Exclusion

For `publish: false`, judge every element and proposal and still give the contribution, reason, feedback and any required build evidence. Use `declined` or `revise` for questions and `resolved: false` for resolutions. Leave `concerns` and `findings` empty or absent. You need no `entry_reviews` because no text will be published. Explain any problems in feedback. Exclusion does not apply verdicts to the canon. It still permits an index report and a repair request.

## Comprehensive assessment

Give `feedback` and `findings`. You may also give `concerns` and `index_reports`. There is no candidate, publication decision, element list, contribution or entry commentary. For example, a review could clear a concern without changing any proof verdict.

```json
{
  "feedback": "feedback.md",
  "findings": [
    {
      "concerns": ["c123/boundary"],
      "status": "cleared",
      "reason": "The induction starts at one. The separate base case proves the claim at zero."
    }
  ]
}
```

Address every assigned concern in a finding, even when the verdict stays unchanged. A concern left unnamed can remain pending without another automatic assignment. If there are no assigned concerns and no findings, give `[]`. Explain any unresolved conflicts and the results of requested checks in feedback. The runner publishes the assessment directly under `knowledge/reviews/<id>/` and applies the findings. Repairs are a separate decision.

## Concerns and later findings

Both a comprehensive review and a candidate assessment with `publish: true` can include these arrays. A **concern** reports a doubt for investigation. A **finding** records what an examination established. Raising a concern alone leaves proof verdicts unchanged.

```json
"concerns": [
  {"id": "boundary", "targets": ["Small.bound"], "reason": "The base case may be missing.", "evidence": "Compare the lower limit in the statement with the first case in the record."}
]
```

Give each concern a unique ID within the assessment, beginning with an ASCII letter or digit and using only those characters, underscores and hyphens. Give at least one target by declaration name. The targets must exist in the canon or be additions in this candidate. Supply nonempty `reason` and `evidence`. At publication the concern becomes `<publication ID>/<id>`. Use only published IDs in a finding. A new concern in this same assessment has no such ID yet.

A finding needs `concerns`, an array of published concern IDs or `[]`, a nonempty `reason` and a `status`. Here `confirmed` means **the defect was confirmed**. Use `cleared` if the doubt was unfounded and `undetermined` if the check could not be completed. The status updates the named concerns. To change a proof verdict or question resolution you must also state the consequence.

| Optional field | Effect |
|---|---|
| `invalidates` | Array of element names. Withdraw confirmation of those proofs. Give the defect in the reason. |
| `validates` | Array of element names. Establish or restore confirmation. |
| `accepted` | Boolean allowed only with a nonempty `validates`. Give the acceptance judgment for all the proofs you validate here. Use separate findings for different judgments or reasons. |
| `reopens` | Array of question IDs. Withdraw recorded resolutions of those questions. |

When writing a finding that validates a proof, always give `accepted` explicitly and explain the proof and any hold. When reading earlier findings, remember that the file check permits an omission. If the field is absent, the previous acceptance value survives. A previously accepted proof can therefore regain acceptance. A previously unaccepted one can remain held. With explicit acceptance or withdrawal, your reason becomes the reason beside the verdict. Restoring confirmation without an acceptance decision can restore the earlier reason too.

**Check the proof version.** Explicit names in `invalidates` and `validates` act on the proof under that name when the finding takes effect. The runner applies a candidate's replacements before its findings. If you approve a correction, describe the displaced proof's defect in feedback and the replacement reason. Do not invalidate the replacement by naming it for a defect only the earlier proof had. Identify the version and evidence in your explanation, refresh the view before submission and flag any risk of a concurrent change. A version named in prose does not bind the action to that version.

A concern already on record can refer to an earlier proof. You can report what you found about that concern without changing the new proof's verdict. If the current proof also has a defect, establish it independently. A withdrawal in a candidate assessment without a named concern creates a concern for comprehensive follow-up. A comprehensive finding itself does not automatically repeat that process.

The runner recomputes settlement. Other proofs can still settle the same statement, and a downstream proof keeps its verdict unless its own argument is defective. Review the actual uses and explain what remains supportable. If a question relied on a result that failed, decide explicitly whether its resolution still holds. Clearing recorded resolutions cannot force `q0` open while the root is formally settled, or a goal question open while all associated goals are settled or refuted.

## Reports about the index

Use `index_reports` in either assessment for a description that failed to lead a reader to an element. Give an array with one object per case, exactly as below, or omit it if empty.

```json
"index_reports": [
  {"description": "Small.Bounds", "element": "Small.lower", "purpose": "How small can a partial sum be?"}
]
```

Name a folder or module, an element and the purpose in the reader's original words. A candidate review can also name the candidate's modules, their folders and new elements. Comprehensive reviews use canon names only. The runner keeps structured index reports even on exclusion. A report can guide an organizer only where its target exists.

## Requesting repairs

Write one `output/repairs/report.md` with every item worth sending, the exact location, what needs correcting and the evidence. Include enough context for a peer who receives a copy of this folder and can check each point at its source. Identify suggestions as such. Leave the organizer's account and index descriptions to the organizer. If you decide against repair, leave no `repairs/` folder and keep your observations in the relevant reasons, commentary and feedback.

If `task.repair_round` is positive, include nonempty `repair_exception` in `assessment.json` only together with the folder. State the outstanding defect and why its consequences justify another peer and full review. For an original candidate or comprehensive assessment, omit `repair_exception` even when requesting repairs.

The runner sends the request to one peer after publication or on exclusion. Where publication defers work for reconciliation, that same peer receives the reconciliation and your request together. A conflict alone can send work to a peer even when you asked for no repair. A failed publication that returns the work to a replacement peer in the original pipeline carries the earlier review to that peer. None of these earlier verdicts decides the next candidate.
