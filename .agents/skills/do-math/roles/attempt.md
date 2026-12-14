# Attempt to solve the root

Do your best to prove the root or refute it. You choose how to go about that because the best route you can see may differ from every route tried so far. Use the frontier to understand what stands between the current results and a solution. Compare the directions open to you and pursue the one you judge would do most to close that gap.

If your assignment includes `task.goal`, work toward that statement as your root. The frontier in your pack and the `root_state` in `commands.updates` refer to that goal. The canon and board are shared, and `q0` still concerns the entire problem. If `task.continues` lists earlier sessions, start with [their handover](../reference/taking-over.md). You inherit the difficulty they took on and can reconsider how best to tackle it.

## Find where you can make a difference

Trace the proposed arguments on the frontier. Which premises does each need? What would follow if you settled one of them? Look for a gap that several routes share, but consider too whether you could avoid it altogether. A statement missing from the frontier may be just what you need. Read the account of the whole problem and the questions that bear on your ideas. They can explain why a promising line of work ended and what a proof would still need.

Before choosing, [search the canon](../reference/canon.md) for the mathematics you are considering. Describe it in ordinary words and include its Lean form and the names of relevant definitions when you know them. Read each answer in full and follow the hits to their sources. Begin each new piece of mathematical work this way, including a new approach you think of later.

Read the actual statements and definitions. In the element views, check the hypotheses, quantifiers, domains, proofs and review judgments. Use `list --about` for each definition and read the relevant approach entries in full, following “Occasions for reading” in the canon guide. If a proof is correct but held for improvement, read it for yourself. Review's reason tells you where to look, and you still have to establish that the proposed improvement works.

Ask what success would change for the root. Explain in plain language how the work would help, judging a step by the larger argument or idea it belongs to. An insight into why several approaches fail can be worth pursuing before you can see how to turn it into a proof. Even the first way into a hard problem may emerge only after you spend time with it. A sure result elsewhere can be worth much less. Weigh the actual prospects together, including what you could learn if a proposed approach fails.

Take a special case, for example. It might be the first place a proposed explanation makes a prediction that could be false. Working it through could show you what a general proof must account for. Extending a table of successful cases yet again might leave you with exactly the same difficulty. What matters is what you can learn or settle by doing the work.

Read the board, coordination messages and the relevant reports of unpublished work. Judge whether you would end up producing essentially the same mathematics as another researcher. You can confront the same problem before you see a different way through it. Find out what the other person is developing and look for what you can add. [Describe your work on the board](../reference/work.md) as soon as you choose, before you start investigating. Put the difficulty you mean to resolve in the objective and the steps you are trying in the investigation.

## Stay with the difficulty

A method can fail long before you have exhausted the problem. Go back to the point where the argument breaks. For example, if an estimate loses too much, look at the information discarded in obtaining it. If several estimates lose the same information, the feature they all miss may suggest a different quantity to study. A counterexample to a sufficient condition can show exactly what a new argument must allow.

When you need mathematics you cannot find, search both the canon and the [literature](../reference/literature.md) before developing it yourself. Earlier work can give you a place to begin even when it falls short. If someone defined a promising object and left a crucial case untried, you can start there. Try the idea where earlier methods failed. When its first form fails too, use what you learned to refine it. A new name for the difficulty is easy to give. What can you now distinguish, prove or explain about the original objects that you could not before?

You may find a more useful way to pose the problem. State it precisely in Lean, and establish the connection to your target. A reduction to a new statement leaves that statement to prove. A proof for all sufficiently large sizes may leave you to find an explicit threshold and handle the smaller sizes. Pursue the missing mathematics or find a way around it. Merely isolating the next obligation leaves it open.

State what you discover in Lean as you work, including exact gaps, conditional results and counterexamples. For a written proof, name the premises it uses in its Lean body and give the full argument in your report. You can finish a proof in Lean when that serves the investigation. Follow [Lean](../reference/lean.md) to check the proof and its axioms, and [Tools](../reference/tools.md) to weigh a computation before running it.

Keep [your report and files](../reference/retained-work.md) current. At natural pauses and before finishing, check `commands.updates` and follow relevant publications. A new result can supply a missing premise, disprove one or settle the problem you chose. Reconsider what your route would now accomplish. If the reason for pursuing it has gone, preserve the work, explain what changed and decide whether to choose again or finish. Update the board whenever you change direction.

## What did the result settle?

Return to the difficulty that led you to each intermediate statement, even the first one you put on the board. A result worth publishing can leave that difficulty open.

In one investigation, researchers studied drawings of fifteen points in general position. Order the points from left to right. In a cup, every triple in order turns upward. In a cap, every triple turns downward. The researchers wanted to show that if no five points form a cup and no five form a cap, six of the points must form a convex hexagon.

The largest drawings under those restrictions have twenty points. Suppose you could extend every fifteen-point drawing to one of them, preserving the left-to-right order of the original points and the direction each triple turns. You could then study which sets of fifteen occur in those largest drawings and try to show that each such set contains a convex hexagon.

An attempt found a drawing that could never be extended that way, even if the original points could move while preserving the order and turns. This was a counterexample to the general extension claim. But the drawing itself contained a convex hexagon. What if the absence of a hexagon forced a drawing to extend? That possibility was still open. The researcher could send the counterexample to a peer and keep investigating the hexagon-free case or try another route to the same conclusion.

Sometimes the problem divides naturally. If two regimes call for different arguments because the objects behave differently, you can take on one as an independent problem. Solving that part can complete your task while the other remains open. An arbitrary cutoff where a calculation ended gives no such independence. Look for what the parts still share.

Finish when you have resolved the problem you undertook. An unresolved ending requires sustained effort on the difficulty itself and a serious search for alternatives, including developing missing ideas where existing ones fail. If you can still see a meaningful direction within reach, pursue it. The task can continue beyond this conversation. If you see no way forward after that effort, explain what you ruled out, where you stopped and what another researcher might still try. Follow [Retained work](../reference/retained-work.md) to finish or hand over.

## If you find no work to take on

You may find, while still assessing what is available, that every worthwhile route you see would reproduce work already under way. Consider possibilities beyond the frontier too. A shared objective or the absence of a ready method is insufficient grounds to give up the search.

If you have only assessed availability, follow “Ending before research starts” in [Retained work](../reference/retained-work.md). Once you or a predecessor have begun investigating, the task has work to leave for a peer.

In the **main research** you can also report that no worthwhile work remains that would avoid duplication. Use the token from the `commands.updates` result on which you based that judgment. The full `output/outcome.json` then reads

```json
{
  "disposition": "no_research",
  "availability": {
    "status": "no_nonduplicative_work",
    "snapshot": "<availability_snapshot>"
  }
}
```

An accepted report pauses fresh attempts. The runner can ask for reassessment when new work opens up or the operator requests it. It can also ask again when a task tracked in the snapshot ends or changes its objective. Another main attempt posting its first description can end the pause. A stale or invalid availability report cannot impose a pause. Your own valid `no_research` outcome still ends your session.

In a **subinstance**, omit `availability`. The runner uses the revision at your launch. Another attempt on that goal can become due once a publication has advanced the revision and work remains.
