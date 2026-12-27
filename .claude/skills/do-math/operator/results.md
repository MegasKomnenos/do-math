# Reporting what the research establishes

When the user asks about progress, explain what the researchers have learned and how it changes the prospects for solving the problem. If you’re reporting a solution, name the proof, state its conclusion precisely and compare that conclusion with the user’s question.

Read the argument and the evidence for any disputed steps. Tell the user which records, proofs and sources you examined and where your checks ended.

Begin with [Operations](../reference/operations.md) to identify the instance, check for notices and see whether the runner is still working. The PowerShell examples below use `$skill` and `$instance` from that guide.

For questions about resources, see [usage and its gaps](#explain-usage-and-its-gaps). To show how the arguments fit together, [draw the dependency map](#draw-the-dependency-map).

## Find the evidence

For an overview of the investigation, start with the frontier. It shows how far the proposed proofs have progressed. Open the root declaration for the exact claim and the question `q0` for the organizer’s account of the problem as a whole. Check the change log for more recent work.

If the user asks about a particular result, you can [look it up directly](#look-up-a-result-or-follow-its-dependencies) and [check the proof](#read-a-proof-in-context).

Pass the instance folder to the canon commands. Set `$rootName` to the value of `root` in `instance.json`.

```powershell
$canon = "$skill/runtime/canon_tool.py"
python $canon frontier $instance
python $canon view $instance $rootName --full
python $canon question $instance q0
```

The `frontier` command reconstructs the current state of the research. The file `knowledge/frontier.md` holds a saved view. Its `Revision` counts publications. If a publication intervenes, check which revision each passage describes.

The revision in `canon/index.json` tracks the structure of the Lean library. It can lag behind the publication count. Publishing a question account alone, for instance, leaves the structural index unchanged.

In `status`, `library_counts` gives separate counts of definitions, statements and alternative declarations. Each statement counts once across its linked proofs. The formally settled count is part of the settled count. Run `python $canon index $instance --proofs` to see the counts alongside matching propositions that still count separately.

### Follow the proposed proofs

Trace each proposed proof back to the premises it still needs. The indentation shows which premises a proof needs together. The frontier can skip intermediate steps and show their premises directly. A line marked `other proof` starts a separate route to the same statement. The separate **Proposed refutations** section traces incomplete arguments against the root. These additional lines don’t change `list --remaining`.

A branch ends when a statement is settled or refuted. Even after settlement, there may still be a Lean proof to write. For a blocked proof the frontier shows only its refuted premises. Open the proof with `view <element> --full` to see what else it used. Check the questions and outstanding concerns listed with the frontier.

Read the root’s record, particularly `## Explanation`, alongside `root.md` and the Lean source. Check the change descriptions for discrepancies researchers found between the two formulations. If they differ, show the user a case that distinguishes them. Explain which version each result addresses and what remains open about the user’s problem. Changing the proposition requires [a new instance](start.md).

### Catch up on discoveries since the last account

The organizer’s account in `canon/questions/q0.md` may lag behind the research. Read the full descriptions of all changes since that account, including separate submissions. If you can’t tell which changes it covers, read from the beginning of the log.

Reuse the [detailed log you checked for notices](../reference/operations.md#check-what-researchers-reported-to-you) if it covers that period through the revision you’re reporting. Otherwise, run `python $canon log $instance --full --last 40` for the latest 40 changes or increase the count to cover the period. If the output omits earlier changes, its first line gives the count for the full log.

For an exploration of `q0`, the peer responsible for the whole investigation reports the discoveries in the change description. Publishing even part of that candidate releases the exploration’s hold on `q0`. Once the question is free, another explorer can take it without waiting for the organizer to revise the account.

Only formal settlement of the root or its negation resolves `q0`. If that settlement lapses, `q0` reopens.

### Explain what changed

Compare the current argument with the one the user last heard about. Identify the difficulty the researchers took on, the step they can now justify and what it lets them do next. A counterexample to a proposed reduction may leave the root open. Explain exactly what it rules out and which possibilities remain.

If an attempt changed direction, compare the objective and current investigation on the board with the mathematics in the report. A successor can inherit the previous session’s description. Look for the researcher’s reasons before attributing a change of course to a particular result.

If the user asks whether a proof could be simpler, read the argument and explain what the proposed improvement would save. A proof that cites one more lemma may avoid the hardest step.

### Check the answer to a question

Explain what the explorer learned, how they learned it and why it matters. For example, finding the assumption that causes two different methods to fail can deepen our understanding even while the question stays open.

For a narrower question marked resolved, use `python $canon question $instance <id> --history` to read the current account and earlier versions. Check the review of each answer and any later withdrawals. A withdrawal can leave another answer in force.

Compare the account with the question as worded. Check the proofs and records it cites. If the question asked for a better understanding of a phenomenon, identify what the account explains and how the evidence supports that explanation.

After a merge, an old ID opens the surviving question. Read the reasons for the merge. A resolution accepted for either question can count for the surviving one, even if its current account omits the argument that persuaded the reviewer.

If a merge brings two accounts in one candidate under the same ID before publication, the runner defers both accounts and their proposed resolutions for reconciliation. Check whether a later publication includes a combined account and which resolutions the new review accepted.

If the history doesn’t show all the texts, open `knowledge/changes/<change>/provenance.json` for the change that proposed the resolution. Use `review_session` to find `sessions/<review_session>/input.json` and follow `task.candidate` to the frozen proposal.

Compare each original `questions/<id>.md` with the published account. In the review session’s `output/assessment.json`, use the original paths to look up the reviewer’s comments under `entry_reviews`. Explain what the evidence supports and what the current account leaves out.

If a conflict delays publication of the account, the proposed resolution waits too. A conflict over a proof has a different effect. The runner can publish the account and resolution while deferring the very proof the account credits. Explain what the published evidence establishes and what still awaits reconciliation.

## Read a proof in context

A statement can have several proofs under different Lean names. Each proof has its own premises and verdict. A reviewer can confirm that a deduction is correct and still withhold acceptance, for example when there’s a clear way to simplify it. Even if the reviewer accepts the deduction, you still need to check its premises.

Unless the conflict rule below applies, one accepted proof settles the statement once all the premises it uses from the canon are settled. A complete written argument can suffice even if the Lean proof is unfinished. An argument that depends on its own conclusion can’t supply that support by itself.

Run `python $canon view $instance <name> --full`. Read the record alongside the verdict, if there is one. At initialization, the runner counts a complete Lean proof as accepted without review. A proof supplied only in writing still needs review.

* `statement` tells you where the claim stands across all its proofs. If `proofs` lists alternatives, follow each one.
* `this proof` and `proof form` describe the particular proof you opened. Check `proof version`, the verdict and its reasons. Read the source in `canon/lean/` and the record in `canon/records/`.

If the command reports an intervening publication, repeat it after installation finishes. Recheck the view after reading a file separately. A later review can change the verdict on the same proof. In that case, the research revision advances while the proof version stays the same.

### Follow the declarations a proof actually uses

The `rests on` line names the first canon theorem along each chain of references from the proof body. For a premise listed under `via definitions`, [trace the references](#look-up-a-result-or-follow-its-dependencies) through the definition bodies.

The status beside each name takes **all** proofs of the premise into account. An alternative proof may have settled the premise formally while the named declaration still ends in `sorry`. Using that name makes the proof you’re examining depend on `sorryAx`. Follow the names into the Lean source and check the reported `axioms`.

For formal settlement, the **same proof** must settle the statement and be complete in Lean using only the allowed axioms. If an accepted written proof settles the statement and the only complete Lean proof is on hold, the statement is still only informally settled.

| What the view says | What to report |
|---|---|
| `proved` with a Lean verification status on the `statement` line | The statement is settled. The label `formally verified in Lean` means a formal proof settles it. The label `not yet formally verified in Lean` means no formal proof does. |
| A simpler or more explanatory proof is sought | A reviewer confirmed a deduction but withheld acceptance here or at an earlier step. Researchers can use the deduction. Look for another accepted proof that supplies the missing step or avoids it. Read the reason for the hold. The same qualification can apply to a disproof. |
| `follows from` | State the deduction and name the open premises. Keep the conclusion conditional. |
| `open` or `no proof` | Read the rest of the line. A statement can remain open even if there’s a conditional argument. A declaration with no proof may have an alternative under another name. Neither label establishes that the problem is open in the literature. |
| Gap, error, missing confirmation or a disproved premise | Identify the specific failure or explain what limited the check. Failure of this argument alone doesn’t refute the statement. |
| `disproved` | Inspect the proof of the negation. Check its acceptance and the settlement of its premises before reporting that the negation is settled. |
| `contested` | Read the full `statement` line. If some proofs are on hold, one side may still be settled, or neither side may be settled. If accepted proofs would settle both sides, the line says `both sides excluded from settlement`. Neither side can then serve as a premise for settling another statement. |

### Check the outcome for the root

Read `root_state` in `status`. The label `contested` has a narrower meaning here than it can have in a declaration’s view.

| `root_state` | Meaning |
|---|---|
| `unresolved` | Neither side is settled, and there’s no conflict that excludes both sides. |
| `informal_proved` | The root is settled, but no formal proof settles it. |
| `informal_refuted` | The negation of the root is settled, but no formal proof settles it. |
| `formal_proved` | A formal proof settles the root. |
| `formal_refuted` | A formal proof settles the negation of the root. |
| `contested` | Opposing arguments would settle both sides. Both are excluded from settlement. |

[Check any formal settlement](#report-a-formal-settlement) before reporting it. Check the runner’s `finished` flag separately. Work can continue after formal settlement, and a drain can finish with the root open.

### Trace a change and any later correction

Start with what the peer proposed and what the reviewer selected. Then check what the runner installed. A change description can credit a proof that never entered the canon.

In `knowledge/changes/<id>/`, read `change.json` and `assessment.json`. The description and contribution can cover the whole proposal even when only part was published. Check `added`, `replaced` and `records` in `applied.json` against the files at the corresponding `Publish <id>` commit. If `withheld` lists work deferred for reconciliation, follow its `pipeline` to see what happened later.

Use `provenance.json` to identify the producer, peer, review and pipeline, including the source of any submission. Follow [Contributions](contributions.md) to trace the session folders and any later repair or reconciliation. If `verify.json` is present, inspect it for the review build. A successful build alone can’t tell you whether a record describes the proof faithfully.

For an approach or question, read the commentary and the earlier texts it discusses. Look under `canon/approaches/`, `canon/questions/` and `canon/history/` for those texts. Look in `canon/evidence/` and `canon/bibliography.bib` for the supporting evidence.

A [direct correction to a bibliography entry](contributions.md#correct-a-published-bibliography-entry) has no change ID of its own. The next `Publish <id>` commit includes the bibliography as it stands then. The publication record doesn’t identify who corrected the entry.

Distinguish evidence that a method can’t work from an account of where someone stopped. The board and retained reports describe work in progress. See [Recovery](recovery.md) for archived originals.

### Check which proof a finding affects

A **concern** records a doubt and leaves the verdict in force. A **finding** records what a reviewer established. In a finding, `confirmed` means the reviewer confirmed a defect.

Withdrawing or restoring confirmation of a proof requires an explicit action in `invalidates` or `validates`. A finding can also change the status of a concern or reopen a question independently of that action.

Read `assessment.json` and follow its `feedback` path. For a comprehensive review, start in `knowledge/reviews/<id>/`. For a published candidate, start in `knowledge/changes/<id>/`.

Identify the argument the reviewer examined. In `proof_versions`, look up each name listed in `invalidates` or `validates`. When the runner applies the finding, it considers the proofs in place after any additions and replacements in that publication. It changes a verdict only if the proof under that name matches the version the reviewer identified.

* A positive number is the research revision that installed the proof under that name. Find it in the publication’s `sequence` field. Version 0 denotes the declaration at initialization. Compare the number with `proof version` in the declaration’s `view`. Replacing a written argument changes the version even if the unfinished Lean body stays the same. A finding about the earlier argument can’t change the replacement’s verdict.
* `"candidate"` identifies the proof proposed in this change. Check `added` and `replaced` in `applied.json`. If that proof didn’t enter the canon, the action has no effect on the proof already there. A later reconciliation has its own review.

The current view alone can’t tell you whether a finding took effect before a replacement. Follow the `sequence` numbers in `knowledge/events/<id>.json`. Each event’s `folder` identifies the directory under `knowledge/` where you can check what entered the canon.

An organizer can move an alternative proof under the original declaration’s name. Look for the move in `retired` in `applied.json`. The proof keeps its verdict and gets a new version at the destination. A later finding under the retired name stays in the assessment and leaves the surviving proof’s verdict unchanged.

Compare the records and Lean sources for the versions in question. Reviewers restoring confirmation should state whether they accept the proof. If a saved finding restores confirmation but omits `accepted`, the previous acceptance decision stands. A proof held for improvement can therefore remain on hold.

Report the current verdict and trace its effects on deductions that use the proof. Another proof may still settle the statement.

After a move, `view` can list the same concern ID twice. One line may question the statement’s scope and the other the proof. Clearing the proof for positive integers can still leave a question about whether the statement needs to cover zero.

Replacing a proof leaves unresolved objections visible. Check what the reviewer found about the new argument. The runner normally commissions one comprehensive investigation per concern. If a concern or conflict remains unresolved, check [existing reviews](../reference/operations.md#find-the-current-session) and decide whether the evidence warrants [another review](../reference/operations.md#follow-a-request-to-its-effect).

## Report a formal settlement

Identify the declaration that proves the root or its negation and give the exact statement. Explain why that proof counts as accepted and which axioms it uses through its dependencies. Include the comparison with the original problem and the results of your source inspection. Say where evidence is missing or doubtful.

### Establish why the proof counts

For a formal proof proposed by a peer, match the reviewer’s verdict, independent build and axiom report to the proof that entered the canon. A reviewer can also accept a written proof whose Lean body names the premises and ends in `sorry`. That written proof alone can’t give formal settlement.

Complete Lean proofs supplied at initialization can count as accepted without official review.

An organizer can also publish a complete formal proof directly, for example by making a private lemma public or proving that two existing formulations agree. Check the [organizer’s authority](../reference/organizer-output.md#changes-to-the-lean-library) and the publication under `knowledge/organizations/<id>/`. Read `organization.json` and `applied.json` to identify what changed. Report how the proof came to count as accepted.

Lean can compile a file with unfinished proofs. Check both completeness and the axiom report in the structural index. An unfinished auxiliary proof can count against completeness even if the axiom list is empty.

The axiom report includes dependencies, even those from imported libraries. Replacing the proof of a lemma can change the axiom report for a theorem that uses it without changing a line of the theorem’s source. Compare every axiom with `lean.allowed_axioms`. The axiom `sorryAx` is always disallowed. Axioms generated by computations such as `native_decide` aren’t automatically allowed.

### Check the original proposition

Even for a refutation, the runner compares the **root proposition** with the one fixed in the instance’s first commit. First make sure you have a comparison for a proof that still settles the problem.

1. Read `question q0` to find the current formal proofs that settle the root or its negation. For a refutation, follow the proofs of the negation, including alternatives.
2. Match `root_check.proof` in `status` to one of those declarations. Match `root_check.revision` to the structural revision in `canon/index.json`. The publication sequence can differ. Check `at` and `compared_with_commit` too.
3. If the comparison is missing or out of date, report that limitation. If the runner is active, check again after it processes the settlement. The runner can reuse a comparison for the same proof name and library revision. It can also keep an earlier comparison after settlement lapses.

The runner compares the index from the first commit with the current index. It traces both versions of the root statement through the declarations they mention and the bodies of definitions. It compares declaration kinds, hashes of elaborated statements and hashes of definition sources. For a theorem reached this way, the comparison covers only the statement.

Git also compares the original definition modules with the working files, including helpers and imports. This comparison is subject to Git’s handling of line endings.

If `root_check.status` is `changed`, list each difference and explain whether it affects the mathematics. Trace `review_request` if present. Repeated differences may generate no new request.

An `unchanged` result covers only those comparisons. The runner compiles nothing during this check. It doesn’t compare every current source file with the compiled output or establish that an unchanged definition still elaborates the same way in a different environment.

### Inspect the Lean sources

Before reporting settlement, search every `.lean` file under `canon/lean/` for settings or programs that could bypass kernel checking. Before reporting a [package](package.md), run the same search separately on its `lean/` folder. Set `$tree` to the relevant directory. The following search can help you locate code to inspect.

```powershell
rg --hidden --no-ignore -n -g '*.lean' '\b(run_cmd|run_elab|run_meta|run_tac|run_tacq|run_conv|by_elab|by_elabq|initialize|builtin_initialize|elab|elab_rules|macro|macro_rules|syntax|declare_syntax_cat|simproc|dsimproc|simproc_decl|dsimproc_decl|meta)\b|#eval|skipKernelTC|\bLean\.[A-Za-z]|\b(Meta|Qq)\b|\b(open|import)\b.*\bLean\b' $tree
```

Verify which files the search covered and check for errors. Read each match in context. Distinguish comments and ordinary notation from `debug.skipKernelTC` or programs that run during compilation, including through imports. A declaration added without kernel checking can have an ordinary axiom report.

For suspicious code, give the file and line number. Describe the effect of the code and explain what remains unverified. If you found no matches, limit that report to the files you actually searched.

The expression can miss custom commands or attributes. A source search can’t establish that these files produced the compiled modules or that the kernel checked every declaration. It provides no independent replay.

## Look up a result or follow its dependencies

Use the listings when you need all the indexed declarations or references to a particular result. If you know the mathematics but don’t know where to look, a [search by meaning](#search-by-meaning) can help. Set `$canon` as in [Find the evidence](#find-the-evidence).

Use `python $canon <command> $instance <arguments>`. Read long outputs in consecutive portions. A tool can display the last line and still omit text in the middle.

| Command | What to inspect |
|---|---|
| `index` | Start with `knowledge/folders.md` or run `index`. Give a folder name to see its contents or a module name to see its declarations. The file `knowledge/index.md` lists the entire canon, including unrelated results. Use `index --due` to find missing, outdated and untested descriptions and reports of missed results. |
| `view` | Give an element’s full name and `--full` to read its record and any approaches filed under that name. Use `--part source` for the Lean text, `--part history` for earlier versions or `--approach <key>` for a particular approach entry. |
| `list` | Use `--module <prefix>` for a module or subtree. With `--remaining`, several proofs blocked by refuted premises give one entry for their conclusion. Missing proofs, gaps, incomplete checks and holds are listed by declaration. The `--units` option hides intermediate steps. |
| `question` | Give the ID to read the grounds and account. Add `--history` for earlier texts, including those filed under former IDs. |
| `questions` | Use `--resolved` for resolved questions. Use `--proposals` to see which questions reviewers returned or declined and why. |
| `log` | Give a change ID to read that change. Without an ID, the command shows the latest 20 changes by default. Use `--full --last <n>` for details and organizer summaries. |

To find the declarations a proof or definition body uses directly, run `python $canon list $instance --uses <name>`. Use `--used-by <name>` to find declarations whose proofs or bodies refer to that name, including those omitted from a long `view`. Add `--deep` to follow either relation transitively. To find direct references, including mentions in statements and types, use `--about <name>`.

These commands follow the names in the Lean declarations. To find uses of a statement across all its proofs, check the alternatives under `proofs` in the original declaration’s view and run `list --used-by` for each name.

Researchers file accounts of methods they’ve tried under the original statement. If you opened an alternative proof, take the name from its `statement` line and use it with `python $canon view $instance <name> --part approaches` to read those accounts.

### Search by meaning

A search can find a theorem stated in different terms or a method tried on a related problem. It can start model conversations on the user’s accounts and take minutes. Check that the user authorized this use, especially for a stopped or finished run. The runner’s dispatch controls don’t pause an operator search.

Each reader sees your question and part of the material, without your conversation with the user. Explain in plain language what you need and what you can assume. Use the canon’s mathematical terms, names and formulations in the question itself. Include the Lean statement and the full names of relevant definitions when you know them. The program can point readers to declarations that use those definitions.

If you don’t yet know the terminology, describe the objects and how they relate. Refine later questions with the terms you find.

Write one question per nonempty UTF-8 file, up to 20,000 characters each. If the user supplies a query to run as written, keep it intact. Ask any follow-up question in a separate file.

To change the primary reader for a search or description test, use `--model claude/<model>`. Use `--effort <level>` to change the effort. Search can also use a Codex fallback for material the Claude reader left unread. Description tests use only the configured reader. [Starting a run](start.md) explains both accounts.

If you use `--out <folder>`, choose a dedicated directory for this instance, separate from the files you’re testing. The command saves its work and `ledger.jsonl` there. Searches that use the same folder share a separate limit on concurrent readers. These calls fall outside the instance’s usage totals and can add load beyond its `search.parallel` limit.

Omit `--folder` to search across the library and include the current accounts of questions other than `q0`. To narrow the results, use `--folder <name>` once for each folder or module. Each name selects the module of that name, if present, and all modules below it. The search omits all question accounts.

Check what the user allows you to share before sending the request. The folder selection limits which elements and approaches appear as hits. Readers can still see neighboring modules, supporting definitions and other approach entries in the same parts of the library. They also receive available unpublished work from across the instance.

Use `--file` once per question. Here, `$first` and `$second` are the paths to two question files for a search with the same scope.

```powershell
python "$skill/runtime/search.py" $instance --file $first --file $second
```

For current elements, readers see descriptions, theorem statements and definitions. For a long definition, they may see only the signature. They don’t receive theorem bodies or full records. To check a step inside a proof, open the source and record yourself.

Search also covers accounts of methods tried on statements in scope. Add `--history` for earlier versions of elements. Read `q0` and the change log separately because search omits them.

Operator searches also cover available producer and submission reports in active pipelines and candidate descriptions during review. Check which stage supplied a hit. A producer’s report may differ from the candidate under review, and a peer may be revising a proposal after a failed publication.

Read **each answer file in full**. Check which question and revision it covers and what went unread. Follow each relevant hit back to the source. A hypothesis or counterexample near the end of the file can change how you interpret a result near the beginning.

Even with exit code zero, a search can be incomplete. An empty answer can’t rule out a result. Use the complete listings when you need to find every declaration or every use of a particular name.

If the wait was interrupted or the command returned 124 with `waiting`, repeat the same command with the original question files unchanged. Operators receive no separate notification.

Repeating an incomplete search can fill in unread parts. If a provider refused the request, wait until it’s available again. Read the answers again after a retry because the command can rewrite them. If gaps remain, say what went unread and check the relevant sources directly where you can.

Identical requests can reuse answers even if the question files have different names. If the command reports intervening publications, inspect the log and repeat the search for the latest version.

Unpublished work can change between publications. Check the current reports directly before telling the user what another researcher has done.

## Explain usage and its gaps

In `status`, look under `usage` for token counts and estimated costs. The totals include research sessions, external examinations and sub-reviews, searches and tests of index descriptions.

The field `usage.cost_usd` adds up two kinds of estimate. Claude reports its own cost estimate with its usage, and the total uses that figure. Codex reports only token counts. Codex usage is recorded with a cost only if the settings [held a price](start.md#set-prices-for-estimating-costs) for the model at the time. That cost is calculated from the tokens. Usage recorded without a cost adds its tokens to the totals and nothing to `cost_usd`. The total therefore leaves that usage out, and a total of zero can mean that no usage was recorded with a cost. Either estimate can differ from what the provider charges, and neither sets a spending limit.

If the run used [Fast mode](../reference/operations.md#request-fast-mode-for-codex-research-sessions), `usage.cost_usd` can’t tell you how much extra it cost. The runner looks up the price by model alone, so switching to Fast mode doesn’t change the rates it uses.

A calculated cost applies the same rates to every token in a conversation. Some providers charge more for requests above a certain input size. If the stored price holds the standard rates, a conversation that made such requests gets an estimate below what the provider charges.

Report `tokens` separately for each provider. Claude separates cache reads from `inputTokens`. Codex includes cached input in `input_tokens`. Adding the providers’ input counts would combine different measures.

### Which work accounted for the cost?

The breakdowns `by_provider`, `by_model`, `by_role`, `by_purpose` and `by_work` describe the same totals from different angles. A source is a session, a separate external invocation or an entry in the search ledger. Each breakdown shows how many sources have usage recorded without a cost (`unpriced`) and how many have missing or incomplete usage (`unmeasured`). A session using several models can appear under each model but counts only once toward a given gap overall.

An examination or search counts toward the session that requested it. Several sessions can share a search. In that case the full cost goes to the session that initiated it, even if another session used the answer for a repair. Treat the repair subtotal as a record of charges assigned to repairs. It can include work shared with other tasks and omit work they paid for.

Under `by_work`, a new repair request combined with a conflict counts toward repair. Reconciling a previous repair with a concurrent change counts toward reconciliation.

### How to read the counts

The `sessions` field counts session entries. The `external_invocations` field counts distinct external conversations.

Under `usage.search`, the runner counts each search or description test once by its key in the search log. If the same search takes several runs, the totals include usage from all the recorded runs.

The `light_sessions` field counts attempts to run a reader, including failed starts. One reader can answer several questions in separate turns, even across searches.

Search figures include tokens, cost, ledger lines without cost and total session time in seconds. Parallel readers’ times can add up to more than the elapsed time. The overall totals already include this work.

### Account for missing information

| Field in `usage.gaps` | What it counts |
|---|---|
| `running` | Sessions awaiting collection |
| `unreported` | Sources without reports |
| `partial` | Research sessions, external conversations and search readers with incomplete usage reports |
| `unpriced` | Sources whose usage was recorded without a cost |
| `unreadable_lines` | External JSON objects with missing or invalid fields. The count excludes fragments that can’t be parsed as JSON objects. |

A source can be both partial and unpriced. The `unmeasured` count covers `running`, `unreported` and `partial`. If a search reader stops before reporting a later turn, the totals still include its last cumulative report.

The totals count the last cumulative report for each conversation once. Summing turns in `usage.json` or adding Claude’s native subagents again can count work twice. Separate examinations and sub-reviews appear in `external-usage.jsonl` and may contribute to the totals before the session that launched them ends.

Even if the report shows no gaps, the counts can miss unrecorded external calls and search readers interrupted before a ledger entry was written. The totals exclude paper and package runs and any searches or tests that use `--out`.

## Draw the dependency map

Use the map to show the user how arguments fit together. It can include unfinished proofs, arguments awaiting acceptance and references in statements. You can draw it while research continues.

Set `$folder` to a directory outside the instance. The command replaces the three map files there.

```powershell
python "$skill/runtime/depmap.py" $instance --out $folder
```

Check the reported scope and paths. In `dependency_map.json`, compare `sequence` with the publication number on the frontier and `revision` with the structural index revision.

Changing `lean.allowed_axioms` can change which proofs count as formal without changing either number. Keep a record of the allowed list with the map. If the list has changed or you can’t establish which list applied, generate a new map from the instance before using it to describe the current result.

Open `dependency_map.html` offline or use `dependency_map.svg`. To redraw a saved map, pass `dependency_map.json` in place of the instance and omit `--all`. This preserves the saved scope. On exit 2, check stderr for an invalid input or output failure.

### Read the cards and connections

Start at the root and follow incoming arrows back to the results and definitions it uses. Check the kind of link. A mention in a statement alone tells you nothing about which lemmas the proof uses.

The map also includes a refutation when a proof of the negation is accepted and its premises are settled. That proof can appear even during a conflict that excludes both sides. The root and these refutations get cards regardless of weight.

By default, the map traces proposed proofs of the root and these refutations. For other declarations along those routes, the record’s `weight` determines what you see.

A `unit` is a result or object worth naming in an outline. It gets a card, and alternative proofs of that statement get separate cards. A `step` is an intermediate move. The map folds it and its alternative proofs into the lines connecting units. Use `--all` to show all units while still folding steps.

Append `#node=<Lean name>` to the page address to select a unit. Add `&mode=direct` to limit the view to immediate neighbors. To locate a folded step, use `#step=<Lean name>` instead.

An arrow can lead to the statement even when the author used an alternative proof. In the HTML details, follow **Used in the body** to see the exact declarations, including intermediate steps. **Mentioned in the type** lists references in the statement. For a complete inventory, use `list` without `--units`.

In the data for a statement card, `settled` and `formal` can both be true even if no formal proof settles the statement. A written proof may settle it while a separate Lean proof is held for improvement. Check `proof_settled` and `proof_formal` together on the **same declaration**. Also check whether a conflict excludes the statement.

Check `allowed_axioms` in the saved JSON against the current settings. A change in permitted axioms can change a proof’s formal status without a new publication. Read the sources and verdicts before reporting formal settlement.
