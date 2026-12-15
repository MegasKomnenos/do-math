# Writing mathematics another researcher can use

Write for a researcher who knows the problem but hasn’t followed your work. Explain what you learned, how you reached your conclusions and what remains uncertain. Even if the question is still open, the reader should know which results and ideas they can build on.

## What does the reader need first?

Start with what the reader knows and what they’re trying to decide. Someone browsing the index may see only a brief description of a theorem. To recognize a useful result, they need to know which objects it concerns, what it says about them and which assumptions limit its use. Once they open the proof, they may want to see exactly where one of those assumptions enters the argument.

Arrange the explanation in the order the reader needs it. You may have worked through several long calculations before recognizing a pattern. In an account of the result, start with the pattern. Explain what suggested it, then give the calculations that let the reader check it. If the order of discovery matters, preserve that history in your report.

Give the most space to what changes the reader’s understanding. A researcher deciding whether to return to an unfinished argument needs to know where it stopped and why. If several approaches stalled because they all rely on the same unproved claim, a list of attempts can obscure the connection. Show where each argument needs the claim. If you only suspect a connection, explain what suggests it and what you’d still need to check.

## Show how the argument works

Before going into the details of a long proof, explain the main idea and how the parts fit together. As you develop each part, make clear how it advances the argument.

Introduce objects and notation before you use them. Keep names consistent. If a familiar term has a special meaning here, explain it. If your notation differs from the canon’s, give readers the corresponding names and definitions so they can trace the argument back to its sources.

When several results are in play, name the one you mean. If one theorem gives a bound and another shows when equality holds, “this result settles the case” may leave the reader wondering which theorem did the work. Say which one applies and how.

At a difficult step, explain what you’ve established so far and why it falls short of what you need. Show how the idea behind the next step addresses that difficulty. If an earlier approach failed, what you learned from the failure may be the clearest way to explain why the new idea works.

Work through the inference in enough detail for the reader to check it. If you have only an outline, identify the missing steps and explain what it would take to complete them.

A sentence and a citation may be enough to state a familiar theorem. Showing that it applies here can be the hardest part of the proof. Identify the result you use and give its Lean name when available. Explain why its hypotheses hold and what you can conclude at this step.

If the theorem represents the objects differently, show how the two representations correspond and over what range. Even a shift in the starting index can leave the first case unproved.

### When a summary makes a stronger claim

Suppose you’ve proved that every term of a real sequence $(a_n)_{n\ge 0}$ is positive. You can now take the reciprocal of each term, but the next step in your argument requires a single upper bound on all the reciprocals $1/a_n$.

If you describe the terms as “positive and bounded away from zero,” that step looks straightforward. Your description says there’s a single number $b>0$ such that $a_n\ge b$ for every $n$. It follows that $1/a_n\le 1/b$ for every $n$.

Positivity alone doesn’t guarantee a common positive lower bound for all $n$. For example, the terms $a_n=1/(n+1)$ are all positive, yet they approach zero and their reciprocals $n+1$ grow without bound.

What would justify the stronger claim? It would be enough to find a constant $c>0$ and an index $N$ such that $a_n\ge c$ for all $n\ge N$. Only finitely many terms come before $N$, and each is positive. The minimum of $c$ and those earlier terms gives a positive lower bound $b$ for the whole sequence.

Compare both the summary and the Lean statement with the proof. Preserve the order of the quantifiers, the hypotheses, the domain and the conventions at its boundaries. If a later step needs more than you’ve proved, point out the gap where you use the stronger claim.

## What does the evidence establish?

An observation can be worth sharing even when you see no way to use it in a proof. Explain what it helped you understand and what still puzzles you. If it suggests a conjecture, explain why. Make clear which claims you’ve established, what you’ve observed in particular cases and what you suspect may be true more generally.

### Calculations

Explain what you calculated, which inputs you covered and what kind of arithmetic you used. If you ran a program, keep the code, inputs and actual output where readers can find them. Include the commands and any details of the setup they’ll need to reproduce the calculation.

An exact table of values can complete a proof if it establishes the claim in every case left open by another argument. Show how the two parts of the proof cover all the possibilities. If any cases remain, state the range you checked and identify what’s still open.

The same table can suggest an explanation. Suppose only objects with a particular feature came close to attaining a bound. Describe the feature, how close the values came and which cases you compared. A reader can then judge what the pattern suggests about cases beyond the table.

### Results from the literature

Explain what you learned from a source and how you used it. A paper may pose the problem, prove a result you need or suggest an idea for your own argument. Identify the version and passage you read, say what you checked and explain how the definitions and assumptions match yours. Limit any claim of novelty to what your search supports.

### Unfinished work and negative results

For a counterexample, state the claim it refutes. Show how the example meets the hypotheses and violates the conclusion. If the intended application needs the claim only in a narrower range, explain whether the example falls within that range.

For instance, suppose you hoped to prove that every term of a sequence is positive by showing that it starts above zero and never decreases. Two consecutive terms in decreasing order refute the second claim. Both terms may still be positive. Give their values and explain what the decrease rules out for the argument.

If you found a gap in a proof, identify the unsupported inference and explain why the argument falls short. The gap alone doesn’t tell you whether the claim is true. If a calculation missed a required case, for instance, identify that case and say what evidence you have about it. Another argument may already cover it.

If you couldn’t finish a check, explain what prevented you from doing so and what remains unverified. Without the output of a calculation, you may be unable to tell whether it covered every case.

If you stopped before trying the next step, give the argument up to that point and say what you left untried. In a handover, distinguish what the assignment still requires from your suggestions about how to proceed. Explain why a lead seems promising and how far you investigated it. Let the next researcher decide which approach to pursue.

## Read what the next researcher will see

Read the finished text from the point where your intended reader will encounter it. Use only the information they’ll have there. For instance, a reviewer’s reason for a verdict can appear beside a proof without the rest of the assessment. Can the reader identify the step in question and understand the judgment?

For a handover, start with the report and open the files it names. Can your successor recover the argument up to the last step you justified and see what remains to be done?

Someone reading a published record may have no access to your session files. Follow the references in the record and check that the reader can reach the evidence. A declaration can keep its name even when the proof changes, so make sure the references lead to the version you describe.

The runner may publish a question account while deferring a replacement proof described in that account. If a conclusion depends on a proposed change, explain the dependence where you state the conclusion. Say what the change would supply and what would remain open without it. Before crediting a publication with a result, check what actually entered the canon.

When revising or reporting another researcher’s work, trace each claim back to its evidence. Distinguish what the researcher found from what you added or inferred. Then reread the original for anything the next reader still needs. Dropping a hypothesis can turn a true statement into a false one. Omitting the reason for abandoning an approach can lead someone to repeat the same unsuccessful work.

Finally, read the whole account in order. If the proof changed, does the explanation still follow it? If the reader has to guess why one step follows from another, supply the missing reasoning or move it to where the reader needs it.

Keep each paragraph focused on one point and develop it in natural sentences. Where you describe a decision, say who made it, why and what it affects. Cut repetition without losing the conditions, exceptions or reasoning that make the conclusion true.
