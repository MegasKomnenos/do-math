# Describing your work on the board

If you’re working on an attempt or developing a candidate, post a description of your work on the board. Explain what you’re trying to accomplish, how you’re going about it and what you’ve learned so far. Other researchers need enough detail to recognize where your work overlaps with theirs and when it would help to compare plans.

Posting a description doesn’t reserve a statement. Two researchers who take different approaches to the same conjecture can make distinct contributions. Researchers working on different conjectures may be about to prove the same lemma. To spot duplication, compare the mathematics the investigations are likely to produce.

## When to post

Before posting, find your pipeline on the live board in `commands.updates`. Read the other entries and your messages. Look under `comprehensive_reviews` for reviews of published work, since these have no board entry. Within the scope of your assignment, check relevant unpublished reports found by [canon search](canon.md).

Once you’ve chosen what to pursue, post your objective and current investigation **before you begin that work**. If you inherited a description that still fits, keep it. Until someone posts, your pipeline appears on the board without a description.

* **For an attempt**, describe the difficulty as soon as you’ve chosen it, even if you don’t yet have a method or a precise Lean formulation. Once you post, you can no longer use `no_research` to end the task without a peer.
* **As a peer**, describe the contribution you’re developing. A submitted part has its own pipeline. If you’re handling one, describe only that part.

Before revising an entry, check the board and your messages again. A colleague may have supplied a missing step or found a problem with a result you’re using.

## What to post

Each post replaces the entire description. Send all three fields together in a UTF-8 JSON file under `work/`.

* **`objective`** tells other researchers what you’re trying to accomplish. For an attempt, name the difficulty you set out to resolve and explain how resolving it would help prove or refute the root. If you’re developing an explorer’s work, your aim may be to understand the subject better, even if you can’t yet see how that would help solve the problem. Include the precise Lean statement when you have one.
* **`investigation`** tells researchers how far you’ve come and what you’re trying now. Describe your approach, your immediate aim and the step you’re working on. If you’re trying to prove a lemma on the way to a larger goal, describe the lemma here. If you’re still looking for a way to begin, say what you’re studying and where the difficulty lies.
* **`elements`** lists the full Lean names of the current canon elements involved. Use `[]` if none apply. Describe proposed statements and definitions in the text until they enter the canon.

In this example, a researcher studying perfect matchings in a family of graphs wants to describe an idea that has no declaration yet. The proposed graph on the boundary vertices belongs in `investigation`. Only the existing declarations go in `elements`.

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

Two investigations can begin to overlap even if neither objective changes. Compare plans as you choose a direction, as the work develops and once your report or candidate is ready. Read recent changes to the proofs and accounts you depend on or propose to revise.

If sharing plans or evidence could help you avoid duplication, resolve a discrepancy or build on another researcher’s work, [send a message](tools.md#messages) while they can still act.

Look under `sessions` in `commands.updates` for a running session. For a producer, peer or candidate reviewer, match the role and pipeline. Organizers and comprehensive reviewers have no pipeline. Find the organizer by role. For a comprehensive reviewer, match the session ID to the assignment in `comprehensive_reviews`.

A reviewer sees only messages sent to their own ID. A session marked `publishing` has finished, even if the board still says `review`.

Identify the claim or passage. Explain what you’ve found or plan to change and why it matters to the other researcher. Give the evidence for a correction and leave each reviewer to judge it independently. Record any agreement or unresolved discrepancy in your files. A delivery receipt can’t tell you whether the other researcher saw the message in time.

Another publication can intervene after your last check. The runner can then defer a proof while publishing an account that relies on it. Before relying on the account, check what actually entered the canon. If the outcome is still pending when you finish, tell the next researcher what to check.
