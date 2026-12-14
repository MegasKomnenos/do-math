# Writing the account of the whole problem

Once you publish an account of `q0`, every new research session receives it until an organizer replaces it. A researcher who has never seen the problem should be able to explain where the argument stands, what still makes the problem hard and why a particular discovery might matter. An attempt will use that understanding to choose a route. An explorer may see a connection worth following without knowing where it leads. Peers, reviewers and formalizers need to see what depends on the work in front of them.

You write this account as organizer. An exploration of `q0` can finish with the question still open. Its peer puts the discoveries in the change description, and another explorer can take up the open question after publication or exclusion without waiting for you. If the entire candidate goes to reconciliation, the question stays occupied until a contribution appears or review excludes the candidate. Publication of the description with even part of the change suffices. Several explorations can therefore have contributed since the last account. Read the publications and review feedback as your role guide describes. For a narrower question the peer writes the account, which you can read with `question <id>`. Check its claims against what was actually published, especially if the account cites a replacement proof that the log says was deferred.

## Decide what the reader needs to understand now

After studying the research, plan the account from your own understanding of the root. What do the major arguments establish? Which steps would suffice to finish them, and what makes those steps difficult? Where do approaches that look quite different run into the same problem? Decide how the pieces fit together before comparing that plan with the previous text.

Give each line of work space in proportion to what it changes for the problem. In an investigation of the Erdős–Szekeres conjecture, more than a quarter of an account retold three recent results on a side conjecture. Proving that side conjecture would have removed a hypothesis from two theorems nobody else used.

What a reader could easily miss was how close the remaining induction problem was to the root itself. The argument needed a convex polygon with $n+3$ vertices among $2^{n+1}+1$ points in general position, assuming the earlier cases. The cases through $n=3$ were known. Proving the step for every $n$ from four onward would have settled the root. A convex heptagon among 33 points was only the first of those obligations.

Explain the links in the argument. Name the elements you rely on in backticks and say what each supplies where you use it. Make clear which premises a proof needs together and which proofs give independent routes. An accepted reduction from an open premise still leaves that premise to prove. Check the current evidence for each route, including whether a later finding withdrew support from one proof while another still settles the statement. If the root has been settled, distinguish what the argument establishes from any formalization or explanatory work still to do.

Where many approaches have been tried on one statement, group them by the ideas they use and explain where each group stopped. Give one or two entries to start from for each group, with the statement and approach key so a reader can run `view <statement> --approach <key>`. Explain what a counterexample or a failed estimate actually rules out. When the work simply ended, identify the untried step. An apparent common obstruction may still be a guess. Say why you suspect it and what remains unproved.

Sessions assigned a subinstance goal receive the same account alongside the text about that goal. Introduce the goal where it enters the argument, explain why it matters to the whole problem and say what sustained effort it has attracted. Distinguish a proposed launch from work already under way. Give your grounds for any judgment about promising directions so readers can form a different view.

## Revise without losing the mathematics

Read the current account against your plan. Keep passages that still belong and say exactly what they should, word for word. Change the structure and emphasis where the mathematics calls for it. If the account already serves its readers, leave `output/questions/q0.md` out of the change. Otherwise supply the entire new text in `output/questions/q0.md`, as Markdown without a record header or a `## Review` section.

Every incoming session reads the full text, so keep it within **40,000 characters**. Count the characters of the finished file yourself. The program does not enforce this limit. Make room by choosing what belongs in the account. For example, suppose an estimate blocks an induction.

> The induction on $n$ needs a bound for the sum over the short intervals. The estimate in `Sum.short_le` loses a factor of $\log n$ because it bounds every term by the largest one. Near the endpoints the terms are smaller than that maximum by a factor of $\sqrt n$. No argument in the canon uses this difference yet.

A reader can see which information the estimate discards and where to look for an improvement. “The induction runs into difficulties with certain sums” loses both. An abbreviation like “SIL” for the short-interval loss also leaves a first-time reader guessing what went wrong. Keep the explanation. A table of ranges already verified can stay in the record that gives the verification.

Before removing a passage, ask where someone who needs it will find it.

* If a record, approach entry or narrower account already gives the detail, check that source where the detail matters. Keep a pointer when the reader needs help finding it. Other texts must explain their own subjects without depending on a passage in this changing account.
* If only this account explains a feature of an element, move that explanation into the element's record in the same change. Preserve its proof and qualifications. If a point belongs in an approach entry or another question's account and is missing there, keep it here with the statement or question identified until a peer has placed it there.
* Discard obsolete material. `question q0 --history` shows differences from earlier texts. History alone is a poor place for a fact that the next researcher needs to notice.

If you cannot explain a passage, work through its sources before deciding what to keep. Open the statements, definitions, proofs and approach entries. Follow the inference yourself. If the evidence establishes two results but leaves their connection unexplained, say precisely that where the connection matters. Do not let a plausible transition turn it into a deduction.

## Check the whole account

Finish the proposed text before commissioning the examination of your output. The examiner first studies the research independently. Then it reads the account on its own terms, checks each claim against its sources and compares your selection and emphasis with its own understanding. This is your opportunity for an independent reading before publication. No official review follows.

Investigate each finding. If the examiner sees the main difficulty elsewhere, go back to the arguments that bear on the difference. Check each corrected claim against its sources once more. Even a small correction can drop a hypothesis, reverse an implication or attribute a result to the wrong element.

Finally compare the finished text with the account it replaces. Look for qualifications lost from claims that remain and useful material that readers would now find only in history. Read the result as a newcomer would. Can you tell which step fails, why it fails and what is still possible without first reconstructing the argument from a list of names?
