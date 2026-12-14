# Writing mathematics another researcher can use

A researcher may first meet your work in a single line of the index. A colleague who takes over your task may have your files but none of the conversation that gave a formula its meaning. Write so that each reader can tell what you found, follow the argument and decide how far to rely on it. Your role and output guides specify where that information belongs.

## Start with what the reader needs to know

Decide what the passage should help someone do. A researcher choosing whether to open a lemma needs to recognize the objects, the conclusion and any restriction that matters for its use. A reader checking a proof needs to see how the lemma applies. Give the result its Lean name and say what it supplies at that point in the argument.

Introduce an object before reasoning about its properties. Use ordinary mathematical language, define unfamiliar terms and keep names and notation consistent. When a passage could be read on its own, give it enough context to work there. A reviewer's reason for withholding acceptance, for example, should identify the step and explain the proposed improvement even to someone who has never seen the rest of the review.

Let the structure show what matters. If several methods fail for the same reason, explain that reason where readers can see the methods together. A list of the methods in the order you tried them can hide the connection. Give each paragraph one point and develop it in natural sentences. Say how each step leads to the next. When examples illustrate a broader idea, explain what they show and leave room for other possibilities.

## Explain the step on which the argument depends

You can often state a familiar theorem briefly and cite it. The difficult part may be showing that its hypotheses hold here. Give that step room. Explain what the difficulty is, what suggests the idea that addresses it, and why the idea works. Write out the inference even when it occupies only a small part of a longer argument.

Suppose you want to show that every term of a real sequence is positive. You prove that for each $n$ there is a bound $b_n$ with $0 < b_n \le a_n$. This proves positivity. If the next step needs one positive lower bound for the whole sequence, the words “so the terms are bounded away from zero” conceal a new obligation.

For example, the sequence $a_n = 1/(n+1)$ for natural numbers $n$ has a positive lower bound for each term taken separately. Yet for any proposed common bound $b > 0$, choosing $n+1 > 1/b$ gives $a_n < b$. The distinction is whether the bound may depend on $n$. It matters in the Lean statement, in the proof and in a sentence describing the result to someone looking for a uniform estimate.

If the argument reaches only the first conclusion, state that conclusion precisely. Identify the stronger estimate as a remaining step if the proof needs it. A proof outline is useful when readers can see which steps are missing. For a conjecture, give the observations or reasoning that suggest it and explain what is still uncertain.

## Preserve what the evidence shows

When translating between Lean and ordinary mathematics, compare the domains, boundary conventions, hypotheses and quantifiers. If a recurrence represents an object defined another way, identify the result connecting the two and the range on which it applies. When a proof changes, check that the explanation follows the argument now in use.

When reporting a computation, describe the inputs, range and arithmetic. Preserve the code and actual output where a reader can reproduce the result. Say what the calculation establishes over that range and what the data merely suggest. If the range is the last case of a proof, show how the other cases cover the rest. In a problem about all $n$, extending a table alone leaves the general difficulty open. The same table might reveal where a bound is nearly sharp. A reader can develop that observation if you describe which cases come close, what they share and how far you checked the pattern.

When using a published theorem, locate it precisely, say what you checked in the source and show how its definitions and assumptions correspond to yours. Distinguish a source that poses the problem from one that proves a premise. Limit claims of novelty to what the search supports.

Describe a failure just as precisely as a success. A counterexample to a stronger claim can leave the original one open. Check that the example meets the hypotheses of the claim it refutes. If an approach stopped because nobody tried the next step, say which step. If a check failed to run or its output was lost, say what remains unchecked. A later researcher deciding where to begin needs to know which possibilities are still open.

## Read the finished text from its entry point

Start where the reader will start and use only the information available there. Can you recover the claim, the evidence for it and the limits of the conclusion? Follow the references. Make sure they reach the right version of the argument and that the reader can access the files you name.

When revising or reporting someone else's work, compare in both directions. For each claim you make, find its support and distinguish your additions and judgments from the original findings. Then look back at the source for anything the reader still needs. A lost hypothesis can strengthen a statement. If you omit the reason an approach failed, another session may have to repeat the investigation.

If the text is hard to follow, try changing the order of the explanation before shortening the sentences. Cut repetition and details that serve no purpose for this reader. Keep the conditions, exceptions and reasoning that make the conclusion true.
