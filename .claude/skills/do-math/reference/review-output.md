# Writing review's assessment

Your review leaves a feedback document, `output/assessment.json` and, when you send work to a repair peer, the folder `output/repairs/`, all in your own session folder. The feedback document explains the examination and its mathematical grounds for later readers. `output/assessment.json` states the judgments the runner applies, and it should point into that explanation, so that each recorded judgment can be understood in its actual scope. `output/repairs/` is the request to the peer that repairs what you found, as "Having what you found repaired" below describes.

## The assessment of a candidate

The assessment has this form. Replace the placeholders with your judgments and omit inapplicable fields. Include `repair_exception` only to authorize a further repair of a candidate that is already a repair.

```json
{
  "publish": true,
  "reason": "...",
  "contribution": "...",
  "feedback": "feedback.md",
  "elements": [
    {"element": "<declaration name>", "correct": "confirmed", "accepted": false,
     "replaces": true, "reason": "..."}
  ],
  "entry_reviews": {
    "approaches/<path of the entry>.md": "...",
    "questions/<question>.md": null
  },
  "questions": [{"proposal": "<proposal ID>", "verdict": "admitted", "reason": "..."}],
  "resolutions": [{"proposal": "<proposal ID>", "resolved": true, "reason": "..."}],
  "concerns": [],
  "findings": [],
  "index_reports": [{"description": "<name of a folder or a module>", "element": "<declaration name>", "purpose": "..."}],
  "formal_check": {"build": "<build ID that commands.verify reported>"}
}
```

| Field | Content |
|---|---|
| `publish` | Boolean. Whether the candidate enters the canon. |
| `reason` | The reason for publication or exclusion. |
| `contribution` | What this work contributed to the research. Required, and described below under "What the work contributed". |
| `feedback` | The path of the full feedback document, relative to your `output/`. |
| `elements` | Exactly one entry for each element the candidate adds or whose proof it replaces. |
| `entry_reviews` | Your commentary on each approach entry and understanding text the candidate carries, described below under "Commentary on each approach entry and understanding text". Required when you publish a candidate that carries such a text. |
| `questions` | Exactly one entry for each question the candidate proposes. Omit the field or use an empty array when it proposes none. |
| `resolutions` | Exactly one entry for each resolution the candidate proposes. Omit the field or use an empty array when it proposes none. |
| `concerns` | New concerns about elements, or an empty array. |
| `findings` | Findings on published elements or existing concerns, or an empty array. |
| `index_reports` | Descriptions of the index that do not lead a session to an element, described below under "Reports about descriptions". Omit the field or use an empty array when you have none. |
| `formal_check` | Required when you confirm a proof that is complete in Lean. |
| `repair_exception` | Only in the review of a candidate that is itself a repair, and only together with `output/repairs/`. Nonempty text that says what the outstanding defect is and why it warrants another peer, described below under "Having what you found repaired". |

The feedback covers the important mathematical assertions of the candidate, including what its records say in prose, and not only the fields above. Explain missing source content, defects, restrictions, checks you did not perform and valuable work. Say whose finding each adopted finding was, as your role guide asks.

At publication the runner adds `change.json`, `applied.json`, `provenance.json` and `verify.json` beside your output files, and `index_reports.json` where the candidate carried reports about descriptions. Do not use those names at the top level of your output. The transport check rejects the first four, and a file of yours with the fifth name is replaced or removed at publication.

## One entry for each element

The candidate's `prepared.json` names the elements you judge in its lists `added` and `replaced`, and `commands.verify` prints the same two lists when you build the candidate yourself. The transport check compares your entries with the lists in `prepared.json` and refuses an assessment that omits a name, repeats one or adds another. Under `entries`, `prepared.json` also says of each of these elements what kind of declaration it is, whether its Lean proof is complete or ends in `sorry`, and whether its record carries a written proof. [The candidate change](change-format.md) describes the candidate and that file.

Each entry has the element's name and four judgments.

**`correct`** is your judgment of the proof.

| Value | Meaning | Standing of the element after publication |
|---|---|---|
| `confirmed` | You examined the proof and found it correct. | accepted, or correct, held back, according to `accepted` |
| `not_confirmed` | You found a gap or an error in the proof. A wrong sentence that stands beside a correct proof is judged as your role guide says under "What you judge of each element". | proof not confirmed |
| `undetermined` | You could not complete the judgment. | proof not confirmed |
| `not_applicable` | The element has no proof to judge, being a definition or a statement without a proof. | none for a definition, no proof for a statement |

An element has a proof when it is a theorem whose Lean proof is complete or whose record has a nonempty `## Proof`. The transport check holds you to this. An element with a proof needs one of the first three values, and an element without one needs `not_applicable`.

**`accepted`** is Boolean and is your second judgment, made only of a proof you confirmed, so it can be true only with `confirmed`. A proof you found correct stays `accepted: false` when the answer to either of the two questions that your role guide asks under "Two considerations about a proof you have found correct" is yes. For a definition and for a statement without a proof, `accepted` is false.

**`replaces`** is required, as a Boolean, for each element in the `replaced` list whose declaration already has a proof in the canon. It says whether the candidate's new proof takes the place of the proof the canon has.

- With `true`, the runner puts the candidate's declaration text and record in place, and your `correct` and `accepted` become the verdict of the element.
- With `false`, the runner leaves the declaration and its record as the canon has them, and the element keeps the verdict of the proof it has. What the candidate tried stays among the approaches tried on that statement. When the candidate carries an approach entry for the statement, that entry is published, and your commentary on it in `entry_reviews` is where a reader learns what you judged of the declined proof. When the candidate carries none, the runner writes one from the candidate's title and description, the written proof that was offered, and your `reason` for this element, which becomes the entry's account of where the approach stops. That entry has no commentary of review. Write the reason so that a session reading it there, without your feedback, learns why the proof did not take the place of the old one.

Your role guide describes this judgment under "Whether a new proof takes the place of the old one". Where a statement is settled, or formal, through the old proof alone, `replaces` can be `true` only together with `correct: "confirmed"` and `accepted: true`, and the transport check rejects any other combination. This holds for a new proof of every kind, a written proof included. Where the new proof rests on theorems the candidate adds, which it names itself or which the proof of such a theorem names, the entries of those theorems need `correct: "confirmed"` and `accepted: true` as well, and the transport check names the first that lacks them. When you hold one of them back or do not confirm it, answer `false`. The added theorems are then published with your verdicts, the proof the canon has stays, and your reason for the element names the theorem that kept the new proof out, so that a later session knows what has to be settled before the proof can be offered again. Both conditions hold as well for each of several old proofs of one statement when you answer `true` for every proof through which the statement is settled, or formal, since none of them then keeps it so for the others.

When the canon's declaration has no proof at all, there is nothing to keep in its place. The candidate's proof is the first, and it enters with your verdict whatever that verdict is. `replaces` is not asked for such an element, so omit it or write `true`. The transport check rejects `false` there, since a first proof that did not enter would leave no trace of the work in the element.

The transport check also takes together the proofs you put in place. It rejects the assessment when a settled statement whose proof is replaced would not stay settled under your verdicts, although it would if every proof of the candidate were accepted, as where two new proofs each name the other's statement. The check names the statement, and `"replaces": false` for a proof of it lets the assessment pass. The runner asks the same again of the canon as it stands when the candidate is published.

A proof that enters as a separate declaration, marked in its record as another proof of an existing statement, is among the added elements. It receives a verdict like any other, and `replaces` is not written for it. The transport check rejects the field on an added element, because nothing in the canon would be replaced. The statement then has both proofs, each with its own standing, and a proof you find correct and no better than the one the canon has is published beside it with that judgment in its reason.

**`reason`** is required and is read by the sessions that come after you. The view of the element shows it beside the verdict, and the frontier shows it on the line of an element whose proof is not confirmed or is held back. Begin it with what a session choosing its work needs.

- For a proof you did not confirm, say where the gap or the error is, meaning the step and the case in which it fails.
- For a proof you confirmed and held back, say what your check found, and then either where the proof can be simplified and how, or which part of the statement is closed by which computation. A reader of the frontier can then tell that the proof was not found defective, and where work on it begins.
- For a proof that divides its statement into pieces that are themselves left open, the reason also carries your judgment of the division, which your role guide describes under "What you think of a division".
- For a proof from the literature, say what was read or reproduced and what remains unchecked.
- For a definition, say whether it denotes the intended object and whether the canon or the imported library already has it. For a statement without a proof, say whether the Lean statement says what its record says, and what settling it would be worth.
- For a replaced proof, say why the new proof does or does not take the place of the old one.

You do not write whether an element is settled or formal. The runner computes both from your verdicts, from what each proof names in Lean and from the axioms it depends on.

## What the work contributed

Your role guide describes, under "What the work contributed to the research", the judgment that `contribution` records.

The runner writes this text, with the change's ID and revision, into the log of changes, which `log` and `log <change>` print. The organizer that studies the change reads it there, and the operator searches it for a paragraph that begins `For the operator:`. It does not stand beneath the approach entries and understanding texts of the change. What a reader of one of those texts needs goes into `entry_reviews`.

## Commentary on each approach entry and understanding text

`entry_reviews` is an object with one member for each approach entry and each understanding text that the candidate carries. Each member is named by the path of the text in the candidate, `approaches/` followed by the path of the entry under the candidate's `approaches/`, or `questions/` followed by the file under its `questions/`. Its value is your commentary on that text as nonempty text, or `null` where you judged that commentary would add nothing useful for the text's readers. Your role guide says under "The approach entries and understanding texts the change writes" what the commentary holds and how it carries forward the commentary that stood there before.

The transport check refuses the assessment of a published candidate when `entry_reviews` lacks a member for one of the candidate's texts, names a path that is no such text, or gives an empty or blank text. A candidate that carries none of these texts takes `{}` or no field. An excluded candidate needs none, since nothing of it is published.

At publication the runner writes your commentary at the end of the text, under the heading `## Review` and after the change's ID and revision. It takes the place of whatever review section the text carried before, so your commentary is the only one the text carries from then on, and the earlier one stays in the history with the earlier text. With `null` the text carries no review section. Where the runner holds back a text because of a conflict, as your role guide describes under "Publication", your commentary on that text is not published, and the review of the reconciled text writes its own.

## Questions and resolutions

An entry of `questions` has `proposal`, the ID of the proposed question, `verdict` and `reason`. The verdict is `admitted`, `declined` or `revise`. A declined duplicate also names the existing question in `duplicate_of`, which is allowed only with `declined`. The role guide explains under "Questions the candidate proposes or resolves" when `declined` and `revise` each apply and what the reason of each says.

An entry of `resolutions` has `proposal`, the ID of the proposed resolution, `resolved` as a Boolean, and `reason`. An accepted resolution says in its reason why the text that the candidate carries as the question's understanding so far answers what the question's statement asks, and it names what remains to be done when the candidate does not carry it. The assertions the text relies on are elements, so their verdicts, in this assessment or already in the canon, are part of what you weigh. Question `q0` is not resolved in this way.

## Reports about descriptions

An entry of `index_reports` says that a description in the index of the canon does not lead a session to an element. It has exactly three fields, each nonempty text. `description` is the name of the folder or the module whose description falls short, `element` is the name of the element that a session would not be led to, and `purpose` is what such a session is looking for, in plain words. Your role guide names the two occasions under "What you judge of each element". One is the line of a module that the candidate adds, which you have judged against the module, and `description` is then that module and `element` one of its elements. The other is a description the canon already holds, where your own reading of the canon came to an element that the description had not led you to. `description` is then a folder or a module of the canon, and `element` an element of the canon or one the candidate adds. The transport check refuses a name that is none of these.

The reports reach the organizers whether you publish the candidate or exclude it.

## Evidence for a proof that is complete in Lean

`commands.verify` applies the frozen candidate to a copy of the canon as it is now, compiles the modules the candidate changes afresh in your own session, and reports whether the build succeeded, the build's ID, and for each added or replaced statement the axioms its proof depends on through everything of the canon it uses. The command is for the review of a candidate and refuses every other role. It makes the same checks as the peer's `commands.prepare` except the checks of the descriptions, writes its result to `work/verify/outcome.json` and prints the same summary, with the same exit codes and the same two options, all of which [The candidate change](change-format.md) describes under "Preparing the candidate". The file holds more than the summary and is keyed otherwise. The summary prints the axioms under `axioms`, and the file has them under `entries`, in the `axioms` of each statement's entry. For a candidate that touches Lean, this is how you see that it builds on the current canon, that every element a proof names exists and fits, and what each proof depends on.

When you give `confirmed` to an element whose proof is complete in Lean, add

```json
"formal_check": {"build": "<the build ID of your last successful commands.verify>"}
```

The transport check confirms that this is a finished build of your own session, that every module compiled, that the modules the candidate changes were compiled by you and not taken from the cache, and that it is the build your last `commands.verify` recorded as successful. Run the command again after a failure before you rely on it, since only the last run counts. A publication made while you review does not by itself call for another run. The check does not ask on which revision of the canon your build was made, and before it publishes, the runner applies the candidate to the canon as it then is, compiles it and takes the axioms of each proof from that compile. Run the command again where such a publication changed something that your reading of the compile rests on, such as the proof of an element that a proof of the candidate names. The runner keeps the outcome of your last run with the published assessment.

The check does not read the axioms. That is your judgment, and your role guide describes it under "Compile a proof that is complete in Lean yourself".

If the compile cannot be completed, do not confirm a proof on the strength of its Lean text. Use `undetermined` and say what prevented the check. If the source fails to compile, say what the specific defect is, and do not treat every kind of failed check as a false mathematical statement.

## Excluding a candidate

`publish: false` is for a candidate with nothing worth keeping, and for one whose Lean text the canon's modules do not take in whatever the candidate's value, as your role guide explains under "Publication". If `publish` is false, nothing of the candidate enters the canon, and an excluded candidate cannot change shared state. Give each proposed question the verdict `declined` or `revise` and each proposed resolution `resolved: false`, and report no concern and no finding. The transport check rejects an exclusion that does otherwise.

In every other respect an exclusion is checked like any assessment, so it is as complete as one. It has an entry for each element, although these entries then change nothing, and `formal_check` where one of them confirms a proof that is complete in Lean. Preserve your grounds in the feedback.

## Having what you found repaired

Your role guide says under "Deciding what goes to a repair peer" when work goes to a peer. When it does, write `output/repairs/report.md` for that peer, with any file it needs beside it. The report is the one request for this work, so list in it everything from this review that you want repaired, such as a proof you held back or did not confirm, a defect in an element or a text, or the understanding so far of a question that is no longer right. For each item, name the place, say what is wrong or what can be done, and give your grounds, since the peer works from this report and checks each item at its source. Where an item is a suggested correction, say what supports it, so that the peer can confirm it independently. What you decided not to send stays in your reasons, your commentary and your feedback.

Leave out of the report what is the organizer's to write. That is the account of `q0`, the descriptions of folders, and the lines of the modules that the canon holds, which include this candidate's once you publish it. What you found wrong with the account or with the description of a folder goes into the feedback, as your role guide says under "Doubts about what the canon already holds", and a module's line that falls short goes into `index_reports`.

The runner gives the folder to one peer once your review is published, or at once when you exclude the candidate. Where the publication holds back parts of the candidate because of a conflict, the same peer receives your report together with the material of the reconciliation, and the runner adds a paragraph at the end of your report that points to it. That peer's candidate is reviewed like any other. When you leave no folder, no peer is sent.

`task.repair_round` in your assignment says whether the candidate is itself a repair. It is 0 for work that is no repair, and from 1 on it counts the repairs that lead to this candidate. A comprehensive review judges no repair. Where the candidate is a repair, the folder goes to a further peer only together with `repair_exception` in `assessment.json`, nonempty text that says what the outstanding defect is and why it warrants another peer. The runner gives that text to the peer with your report, and the review of that peer's candidate reads it in the submission. The transport check refuses `output/repairs/` in the review of a repair without `repair_exception`. It also refuses `repair_exception` without the folder, in the review of work that is no repair and in a comprehensive assessment. Where you decide against an exception, remove the folder and keep what remains to be done in your feedback and your reasons for the elements, where later sessions read it.

When you review a repair and conclude that the earlier review was mistaken, correct its judgment with a finding, as the next section describes. Publish the candidate for this even where it changes nothing, since an excluded candidate carries no finding.

## Concerns and later findings

A new **concern** has `id`, `targets`, `reason` and `evidence`. `id` consists of letters, digits, `_` and `-`, beginning with a letter or a digit, and is unique within your assessment. `targets` is a nonempty list of element names, each an element of the canon or an element this candidate adds. The reason identifies what is questioned, and the evidence tells another researcher how to inspect it. Publication gives the concern the stable ID `<publication ID>/<your id>` and creates comprehensive review work.

A **finding** has `concerns`, the list of existing concern IDs it addresses, which may be empty, `status`, one of `cleared`, `confirmed` and `undetermined`, and `reason`. The status is your judgment of the doubt that was examined, and it is shown beside the concerns the finding names. It is `cleared` when you found the doubt unfounded, `confirmed` when you found the defect it points at, and `undetermined` when you could not complete the examination. `confirmed` is thus said of the doubt and not of a proof. It is the status of a finding that found a defect, and not of one that found a proof correct. A finding that names no concern takes its status in the same way, from what you found of the elements it names. A status alone leaves every verdict as it was, and verdicts change only through the fields below. A concern you raise in the same assessment has no published ID yet and cannot be named in a finding.

| Field | Effect |
|---|---|
| `invalidates` | Element names. The confirmation of each element's current proof is withdrawn, and its standing becomes "proof not confirmed", with your reason. |
| `validates` | Element names. The confirmation of each element's current proof is established or restored. |
| `accepted` | Boolean, written only in a finding that names elements in `validates`. The transport check rejects it in any other finding. It is your second judgment of the proofs named there, made as "One entry for each element" describes for `accepted`. With `true` each of those proofs is accepted, and with `false` each is correct and held back. A finding has one reason, so proofs you judge differently go into separate findings. Without the field, whether a proof is accepted does not change. A proof that was accepted before its confirmation was withdrawn is accepted again, and one that never was is correct and held back. |
| `reopens` | Question IDs. The resolution of each question is withdrawn and the question is open again. |

The reason shown beside an element's verdict is replaced by your reason when you invalidate, and when you validate with `accepted`. Write that reason as "One entry for each element" describes for the `reason` of a proof you confirmed, since it is what a session reads on the frontier beside a proof you hold back. When you validate without `accepted`, a proof whose confirmation a finding had withdrawn takes back the reason it was confirmed with, so that a held proof shows again where it can be improved. A proof that was not confirmed before takes your reason, and a proof that stands confirmed keeps its own. In every case the view of the element also shows your finding, with its reason, as a later review.

Write only consequences supported by your examination of the evidence. Withdrawing the confirmation of one proof leaves the verdicts of the elements that use it as they are. What changes for them is computed. No statement is settled through the withdrawn proof any more, although a statement with another settled proof remains settled through that one. If a proof that uses the withdrawn one is itself wrong for that reason, name it in `invalidates` as well. The feedback explains the actual uses and what remains unresolved.

When a review that publishes its candidate finds a defect in an element the canon already holds, it can report a concern, or a finding with the consequences it has established. When such a finding withdraws a confirmation without naming an existing concern, the runner opens a concern on those elements, so that a comprehensive review examines the broader consequences. Do not claim that those consequences have all been assessed merely because the original defect was found.

## Comprehensive assessment

For a comprehensive assignment, whose fields your role guide gives under "Investigate a concern through actual uses", `assessment.json` contains `feedback`, `findings`, optional `concerns` and optional `index_reports`, in the forms above. The assessment has no publication decision, no entries for elements, no `contribution` and no `entry_reviews`, because no candidate is assessed. A concern's targets are then elements of the canon. A report in `index_reports` then names a folder or a module and an element of the canon, the second of the two occasions under "Reports about descriptions" above. It is published with the assessment, and `index --due` lists it as it lists a report that went with a published change.

`findings` is required. The status of a concern changes only through a finding that names it, and the runner does not by itself assign a concern to a second comprehensive review. An assigned concern that none of your findings names therefore stays on the frontier as `pending` for every later session, for as long as an element it names keeps the proof it was raised about. Give each assigned concern a finding with the status you reached, also where your examination leaves every verdict as it was. `findings` can be an empty array when no concern was assigned and your examination changes nothing.

Address the assigned concerns, conflicts and requested elements in the feedback, following the actual uses as "Investigate a concern through actual uses" describes. The runner publishes this assessment directly under `knowledge/reviews/` and applies its findings. The view of each element they touch shows them as a later review, and the frontier shows the changed standings and the status of each concern. No peer or further review is needed for your judgment to take effect. What you send to a repair peer goes in `output/repairs/` as for a candidate, and it is the ordinary repair of the work you judged.
