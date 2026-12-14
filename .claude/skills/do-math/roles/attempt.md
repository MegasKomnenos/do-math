# Attempt to solve the root

Your goal is to prove or refute the root. Start with the mathematics already available and decide where your work could do the most to solve the problem. Reconsider that choice as your understanding grows.

If you’re [taking over an attempt](../reference/taking-over.md), start with the handover. If the earlier sessions were still choosing a direction, pick up where they left off. Otherwise, find out which difficulty they took on, why it matters for the root and how far they got. You can change the approach as you learn more.

## What would it take to solve the root?

Read the root in words and in Lean, including the definitions it uses. If the research is just beginning, those definitions and the statement itself give you a starting point.

Read the current frontier and any account of the whole problem the organizer has published. Check the change descriptions in `log --full` for discoveries that haven’t reached the account. The log can help even before the first account appears. Use `--last N` if the default twenty changes don’t go back far enough.

Follow each proposed argument on the current frontier back from the root to the steps that still need proof. Work out where the argument needs each step and what proving it would let you conclude. Read the questions that bear on the objects and arguments you encounter. Use `question <id>` in `commands.canon` to see why each question arose, what researchers have learned and what reviewers had to say.

Before choosing a direction, [search the canon](../reference/canon.md) for the mathematics you need. Phrase your question using the terms, names and formulations you’ve found there. If you’re looking for a missing step, explain what the earlier argument gives you and what you still need to prove.

Read each answer in full and follow the leads to their sources. A result outside the frontier may supply a step that seemed to be missing. An unfinished argument can suggest an entirely different proof.

To see how much of an earlier argument carries over, compare its definitions, domains, hypotheses and quantifiers with yours. For each definition on the `objects` line of `view <element>`, use `list --about <name>` to find other results that use it.

Read the relevant approaches and review comments in full. You can still use a proof that a reviewer held for improvement. Check the reason for the hold and consider whether improving that proof would help solve the root.

### Compare possible routes to a solution

For each route you’re considering, work out for yourself how much of the problem you could solve that way and what would remain. If several arguments depend on the same difficult step, it may deserve sustained work even before you see how to prove it. A different route might offer a better prospect of solving the root by making that step unnecessary.

Consider what you could learn even if a route fails. Finding out why several arguments break down at the same point may suggest a way past it. An easier result that leaves every promising argument facing the same obstacle gives little reason to change course.

Check the live board, messages and current reviews in `commands.updates` and read relevant reports of unpublished work. Compare what you and the other researchers are likely to produce. You can take on the same difficulty as another session even before you’ve found a distinct approach. [Contact the researcher](../reference/tools.md#messages) when comparing plans could help you build on each other’s work or avoid duplicating it.

Once you’ve chosen, make sure the [board](../reference/work.md) describes your objective and current investigation **before you begin research**. Post an entry if there’s none yet or the one you inherited no longer fits. Explain which difficulty you’re taking on and how it bears on the root, even if you’re still looking for a method.

## Develop the argument

Before starting each new piece of mathematics, search the canon using the names and formulations you’ve found. Revisit the relevant questions, records and approaches as your understanding grows. You may now recognize a result expressed in different terms or see how to extend an argument that stopped short. Refer to earlier results by name and explain how you build on them.

As you work, give precise Lean statements for your claims, including conditional results and counterexamples. If a proof is incomplete, state the missing implication too. For a written proof, name its canon premises in the Lean body and give the full argument in [your report or supporting files](../reference/retained-work.md). Complete the proof in Lean when that serves the investigation. Follow [Lean](../reference/lean.md) to check the proof and its axioms and [Tools](../reference/tools.md) to weigh computations before running them.

### When an argument breaks down

Identify the last step you can justify and what you would need to establish next. A gap in an argument doesn’t refute the claim. If you find a counterexample to a proposed lemma, check which cases the argument for the root actually needs. A counterexample outside those cases refutes the general claim but leaves open whether it holds in every case you need.

If the next step seems to need a new idea, search both the canon and the available [literature](../reference/literature.md) to see whether someone has already supplied it. Use what applies and develop the mathematics you still need.

A promising idea may take time to develop. One way to judge its potential is to see what it explains at the point where earlier arguments failed. Even if it doesn’t yet give you a proof, you may see how to refine it or where to try a different approach.

If you reformulate the problem, show how a solution in the new terms would resolve the original difficulty. If you reduce it to another statement, you still need to prove that statement or find another route.

### When other work changes what you can prove

Keep your report and board entry current. Check `commands.updates` at natural pauses and before finishing. Read any new work that affects your argument. If another researcher has proved a missing premise or refuted one you rely on, reconsider what your route can accomplish.

If you find a useful result in another researcher’s report, check whether it has since entered the canon and which assumptions its proof needs. If you use it while it’s still unpublished, give the argument yourself and credit the source.

Your results can also change what another researcher can claim. Send the evidence while they can still use it. Identify the affected step and show them where to check it. This can matter even after you’ve sent part of your work to a peer.

## Have you solved the problem you took on?

Return to the difficulty that prompted the investigation. Even the first statement you put on the board may have been an intermediate step. Proving it may finally let you tackle the hardest part of the argument. Refuting it may rule out one method while leaving the difficulty itself untouched.

If substantial work on that difficulty remains, completing the step alone doesn’t finish your task. Use what you learned to decide whether to pursue the same route or try another. You can [submit a finished part to a peer](../reference/retained-work.md#submitting-a-part-of-your-work-while-the-task-goes-on) while you keep working.

You can finish when you’ve solved the problem you undertook. If the mathematics divides naturally into independent parts and you took on one of them, solving that part completely is enough. The objects may behave so differently from one case to another that each calls for its own argument. Choosing a convenient cutoff in a calculation doesn’t establish that the cases are independent. Check whether your solution still depends on an unresolved step they share.

New work can also remove the reason for the investigation. Check what it actually establishes for the root. If the difficulty no longer needs solving, preserve what you learned, explain what changed and decide whether to take up another route or finish.

If the difficulty still stands and you see a meaningful way forward, keep working. The task can continue beyond this conversation. End the investigation unresolved only when sustained work on the difficulty itself and a serious search for alternatives leave you no meaningful way to proceed. That effort includes developing missing ideas where existing ones fail. Explain what you ruled out, where you stopped and what a later researcher might still try.

Follow [Retained work](../reference/retained-work.md) to finish or hand over.

## If you find no work to take on

Before deciding there’s nothing worth pursuing, consider possibilities beyond the frontier. Another session working on the same target may be pursuing quite different mathematics. A difficulty you don’t yet know how to tackle can still be worth taking on.

If you and your predecessors have only assessed what’s available, you may be able to end without a peer. See “Ending before research starts” in [Retained work](../reference/retained-work.md). Once anyone on the task posts a description, begins investigating or leaves a report for a successor, the work goes to a peer when the task ends.

### When every worthwhile route would duplicate work under way

When you end with `no_research` for this reason, you can also ask the runner to pause new attempts. Include an `availability` report in `output/outcome.json`. Use the `availability_snapshot` token from the `commands.updates` result you assessed in this session.

```json
{
  "disposition": "no_research",
  "availability": {
    "status": "no_nonduplicative_work",
    "snapshot": "<availability_snapshot>"
  }
}
```

The runner considers the pause separately from your decision to end. If `commands.check` rejects the optional report, correct or omit it and check again. If you use a new snapshot, reassess the work it shows before reporting that every worthwhile route would duplicate other work. A stale or invalid report can’t impose a pause. A valid `no_research` outcome can still close your task without a peer.

If the runner accepts the report, it pauses new attempts. It can ask for reassessment when a name appears or reappears in `list --remaining`, when a task tracked in the snapshot ends or changes its objective, or when the operator requests it. Another attempt posting its first description can end the pause.
