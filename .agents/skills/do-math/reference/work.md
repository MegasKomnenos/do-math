# Describing your work on the board

If you’re working on an attempt or developing a candidate, describe your work on the board. Other researchers use your entry to see where your investigations might overlap and when it would help to compare plans.

Posting an entry doesn’t reserve a statement. Explain your approach in enough detail for a colleague working on the same problem to tell what each of you is likely to contribute.

## When to post

Before posting, find your pipeline on the live board in `commands.updates`. Read the other entries and your messages. Look under `comprehensive_reviews` for reviews of published work, since these have no board entry. Within the scope of your assignment, check relevant unpublished reports found by [canon search](canon.md).

Once you’ve chosen what to pursue, post your objective and current investigation **before you begin that work**. If the description you inherited still fits, keep it. Until someone posts, your pipeline appears on the board without a description.

* **For an attempt**, describe the difficulty even if you don’t yet have a method or a precise Lean formulation. Once you post, you can no longer use `no_research` to end the task without a peer.
* **For a peer assignment**, describe the contribution you’re developing. If you’re handling a submitted part, describe only that part on its own pipeline.

Before revising an entry, check the board and your messages again. A colleague may have supplied a missing step or found a problem with a result you’re using.

## What to post

Each post replaces the entire description. Send all three fields together in a UTF-8 JSON file under `work/`.

* **`objective`** describes what you’re trying to accomplish. For an attempt, name the difficulty and explain how resolving it would help prove or refute the root. If you’re developing an explorer’s work, your aim may be to understand the subject better even if its relevance to a solution is unclear. Include the precise Lean statement when you have one.
* **`investigation`** describes your approach, what you’ve learned so far and what you’re trying now. Put intermediate goals here, such as a lemma you need for the next step. If you’re still looking for a way to begin, say what you’re studying and where the difficulty lies.
* **`elements`** lists the full Lean names of the current canon elements involved. Use `[]` if none apply. Describe proposed statements and definitions in the text until they enter the canon.

Here the researcher wants to prove that every graph in a family has a perfect matching. The proposed graph on the boundary vertices belongs in `investigation` until there’s a declaration for it in the canon. Only existing declarations go in `elements`.

```json
{
  "objective": "Prove that every graph in the family has a perfect matching. The target is Graphs.root, ∀ G : Graphs.Family, G.hasPerfectMatching.",
  "investigation": "I’ve found a matching that covers all the interior vertices. Which pairs of boundary vertices can I match to each other while still covering the interior? I’m studying the graph on the boundary vertices with those pairs as edges.",
  "elements": ["Graphs.root", "Graphs.Family", "Graphs.Family.hasPerfectMatching"]
}
```

Replace `<file>` in `commands.work` with the file path. Relative paths start in the directory where you run the command. On success, the command returns `described: true` and the saved description under `work`.

If a field is missing or unexpected, a text field is empty, the list has the wrong format or a name is unknown, the command reports the problem and exits with code 1. The previous entry stays in place. Correct the error and post again.

Keep the entry up to date. If you change methods or move on to the next step of the same problem, revise `investigation` and keep `objective`. If your underlying aim changes, revise both fields. Update `elements` as the declarations involved change.

## What colleagues see

The live board shows the latest description for your pipeline throughout peer work, review and the wait for publication. The row disappears when the pipeline ends. A peer reconciling a conflict works on a separate pipeline.

Two fields tell you where the work and its latest description came from. Either can name a folder belonging to a session that has already finished.

* `session` names the producer’s folder or the submission folder. It’s `null` if the producer hasn’t launched yet. When an attempt changes hands, the runner copies the description to the new producer’s folder. The new session can therefore appear in both `session` and `work.session` before it has written a word.
* `work.session` identifies the folder that supplied the latest description. When a peer posts, `work.session` changes to the peer’s ID and `session` stays the same. If another peer takes over without posting, the earlier peer’s ID remains in `work.session`.

The list `work.elements` omits retired names. For a formalization, `element` gives the statement’s own current name. The `elements` list in that row combines that name with any current names in the description.

## When to contact another session

Compare plans when choosing a direction, as the work develops and when your report or candidate is ready. Different objectives can lead to the same lemma. Check recent changes to the proofs and accounts you rely on or plan to revise.

If you see a chance to build on another researcher’s work, resolve a discrepancy or avoid duplication, [contact the running session](tools.md#messages). Describe the step you plan to change and why it matters to them. Record any agreement or unresolved discrepancy, and [check the outcome](tools.md#check-what-happened) before relying on it.
