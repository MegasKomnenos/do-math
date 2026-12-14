# Reporting what the research establishes

When the user asks about progress, explain what researchers have learned and how that changes the prospects for solving the problem. If you’re reporting a solution, name the proof, state its conclusion precisely and compare that conclusion with the question the user asked. Read the argument and the evidence for any disputed steps. Say which records, proofs and sources you examined and where your checks ended.

Begin with [Operations](../reference/operations.md) to identify the instance, check for notices and see whether the runner is still working. The PowerShell examples below use `$skill` and `$instance` from that guide.

For a question about resources, go to [usage and its gaps](#explain-usage-and-its-gaps). For a visual account of how the arguments fit together, [draw the dependency map](#draw-the-dependency-map).

## Find the evidence

For an overview of the investigation, start with the frontier. It shows how far the proposed proofs have progressed. Open the root declaration for the exact claim and the question `q0` for the organizer’s account of the problem as a whole. Check the change log for more recent work.

If the user asks about a particular result, you can [look it up directly](#look-up-a-result-or-follow-its-dependencies) and [check the proof](#read-a-proof-in-context).

Give the canon commands the instance folder. Set `$rootName` to the value of `root` in `instance.json`.

```powershell
$canon = "$skill/runtime/canon_tool.py"
python $canon frontier $instance
python $canon view $instance $rootName --full
python $canon question $instance q0
python $canon log $instance --full --last 40
```

The `frontier` command reconstructs the current state of the research. The file `knowledge/frontier.md` holds a saved view. Its `Revision` counts publications. If a publication intervenes, check which revision each passage describes. The index in `canon/index.json` tracks the structure of the library and can have an earlier revision when a publication leaves that structure unchanged.

Follow each proposed proof back to the premises it still needs. The indentation shows which premises a proof needs together. The frontier can skip intermediate steps and show their premises directly. A line marked `other proof` starts a separate route to the same statement.

A branch ends when a statement is settled or refuted. Settlement can still leave a Lean proof to write. If a premise has been refuted, explain which step can no longer rely on it. Check the questions and outstanding concerns listed with the frontier.

Read the root’s record, particularly `## Explanation`, alongside `root.md` and the Lean source. Check the change descriptions for any discrepancy researchers found between the two formulations. If they differ, show the user a case that distinguishes them. Explain which version each result addresses and what remains open about the user’s problem. Changing the proposition requires [a new instance](start.md).

The organizer’s account in `canon/questions/q0.md` can lag behind the research. Once the runner publishes the findings of an exploration of `q0`, another explorer can take up the open question before the organizer updates the account. Read the full descriptions of changes since that account, including work submitted separately. Only formal settlement resolves `q0`. If the problem loses that standing, `q0` reopens.

### Explain what changed

Compare the current argument with the one the user last heard about. What difficulty did the researchers set out to resolve, and how much of it remains? A counterexample to a proposed reduction may leave the root open. Explain what it rules out and which cases remain possible.

If an attempt changed direction, compare its stated objective and current investigation on the board with the mathematics in its report. A successor can inherit the previous session’s description. Look for the researcher’s reasons before attributing a change of course to a particular result.

### Check the answer to a question

An exploration can change what researchers understand while leaving a question open. For a narrower question marked resolved, use `python $canon question $instance <id> --history` to read the current account and earlier versions.

Find the review that accepted the resolution. Compare the account with the question as worded and check for later findings that reopened it. Then check the proofs and records the account cites.

After a merge, an old ID opens the surviving question. Read the reasons for the merge. A resolution accepted for either question can count for the survivor. The current account may omit the argument that persuaded the reviewer. If a candidate included accounts under both IDs and the merge took effect before publication, the runner can write both to the same file in succession without requesting reconciliation. Only the last text and its commentary appear in the current view.

If the history doesn’t show all the texts, open `knowledge/changes/<change>/provenance.json` for the change that proposed the resolution. Use `review_session` to find `sessions/<review_session>/input.json` and follow `task.candidate` to the frozen proposal. Compare each original `questions/<id>.md` with the published account. Look up the reviewer’s comments by the original paths in `entry_reviews` in the review session’s `output/assessment.json`. Explain what the evidence supports and what the current account leaves out.

If a conflict delays publication of the account, the proposed resolution waits too. A conflict over a proof has a different effect. The runner can install the account and resolution while deferring the very proof the account credits. Explain what the published evidence establishes and what still awaits reconciliation.

## Read a proof in context

A statement can have several proofs under different Lean names. Each proof has its own premises and verdict. A reviewer can confirm that a deduction is correct and still withhold acceptance, for example when there’s a clear way to simplify it. Even if the reviewer accepts the deduction, you still need to check its premises.

One accepted proof settles the statement once all the premises it uses from the canon are settled, subject to the conflict rule below. A complete argument in writing can suffice even if the Lean proof is unfinished. An argument that depends on its own conclusion cannot supply that support by itself.

Run `python $canon view $instance <name> --full`. Read the record with the verdict, if there is one. At initialization, the runner counts a complete Lean proof as accepted without review. A proof supplied only in writing still needs review.

* `statement` tells you where the claim stands across all its proofs. If `proofs` lists alternatives, follow each one.
* `this proof` and `proof form` describe the particular proof you opened. Check `proof version`, the verdict and its reasons. Read the source in `canon/lean/` and the record in `canon/records/`.

If the command reports an intervening publication, repeat it after installation finishes. Recheck the view after reading a file separately. A later review can change the verdict on the very same proof, advancing the research revision while the proof version stays the same.

### Follow the declarations a proof actually uses

On the `rests on` line, each name identifies a declaration this proof uses. The status beside the name describes the premise across **all** its proofs. An alternative proof may have settled the premise formally while the named declaration still ends in `sorry`. Using that name carries `sorryAx` into the proof you’re examining. Follow the names into the Lean source and check the reported `axioms`.

For formal settlement, the **same proof** must settle the statement and be complete in Lean using only the allowed axioms. If an accepted written proof settles the statement and the only complete Lean proof is on hold, the statement is still only informally settled.

| What the view says | What to report |
|---|---|
| `proved` with a Lean verification status on the `statement` line | The statement is settled. The label `formally verified in Lean` means a formal proof settles it. The label `not yet formally verified in Lean` means no formal proof does. |
| A simpler or more explanatory proof is sought | A reviewer confirmed a deduction but withheld acceptance here or at an earlier step. Researchers can use the deduction. Look for another accepted proof that supplies the missing step or avoids it. Read the reason for the hold. The same qualification can apply to a disproof. |
| `follows from` | State the deduction and name the open premises. Keep the conclusion conditional. |
| `open` or `no proof` | Read the rest of the line. A statement can be open despite a conditional argument. A declaration with no proof can have an alternative under another name. Neither label establishes that the problem is open in the literature. |
| Gap, error, missing confirmation or a disproved premise | Identify the specific failure or limit on checking. Failure of this argument alone does not refute the statement. |
| `disproved` | Inspect the proof of the negation and its acceptance before calling the refutation settled. |
| `contested` | Read the full `statement` line. If some proofs are on hold, one side may still be settled, or neither side may be settled. If accepted proofs would settle both sides, the line says `both sides excluded from settlement`. Neither side can then serve as a premise for settling another statement. |

### Check the outcome for the root

Read `root_state` in `status`. The label `contested` here has a narrower meaning than it can have in a declaration's view.

| `root_state` | Meaning |
|---|---|
| `unresolved` | Neither direction is settled and there is no conflict that excludes both sides. |
| `informal_proved` or `informal_refuted` | The root or its negation is settled, respectively, without a formal settling proof. |
| `formal_proved` or `formal_refuted` | A formal proof settles the root or its negation, respectively. [Check the formal settlement](#report-a-formal-settlement) before reporting it. |
| `contested` | Opposing arguments would settle both sides. The research excludes both from settlement. |

Check the runner’s `finished` flag separately. Work can continue after formal settlement, and a drain can finish with the root open.

### Trace a change and any later correction

Start with what the peer proposed and what the reviewer selected. Then check what the runner installed. A change description can credit a proof that never entered the canon.

In `knowledge/changes/<id>/`, read `change.json` and `assessment.json`. The description and contribution can cover the whole proposal even when only part was published. Check `added`, `replaced` and `records` in `applied.json` against the files at the corresponding `Publish <id>` commit. If `withheld` lists work deferred to reconciliation, follow its `pipeline` to see what happened later.

Use `provenance.json` to identify the producer, peer, review and pipeline, including a submission's source. Follow the session folders and any later repair or reconciliation using [Contributions](contributions.md). Inspect `verify.json` where present for the review build. A successful build alone cannot decide whether a record describes the proof faithfully.

For an approach or question, read the commentary and the earlier texts it discusses. Look under `canon/approaches/`, `canon/questions/` and `canon/history/` for those texts and in `canon/evidence/` and `canon/bibliography.bib` for support. Distinguish evidence that a method cannot work from an account of where someone stopped. The board and retained reports describe work in progress. Use [Recovery](recovery.md) for archived originals.

### Check which proof a finding affects

A **concern** records a doubt and leaves the verdict in force. A **finding** records what a reviewer established. In a finding, `confirmed` means the reviewer confirmed a defect. Withdrawing or restoring confirmation of a proof requires an explicit action in `invalidates` or `validates`. A finding can also change the status of a concern or reopen a question independently of that action.

Read `assessment.json` and follow its `feedback` path under `knowledge/reviews/<id>/` for a comprehensive review or `knowledge/changes/<id>/` for a published candidate.

Identify the argument the reviewer examined. In `proof_versions`, look up each name listed in `invalidates` or `validates`. When applying the finding, the runner considers the proofs in place after any additions and replacements in that publication. It changes the verdict only if the proof under that name matches the version the reviewer identified.

* For a number greater than zero, find the publication with that `sequence` number. It installed the proof under the name you’re checking. Version 0 denotes the declaration at initialization. Compare the number with `proof version` in the declaration’s `view`. Replacing a written argument changes the version even when the unfinished Lean body stays identical. A finding about the earlier argument cannot change the replacement’s verdict.
* `"candidate"` identifies the proof offered in this very change. Check `added` and `replaced` in `applied.json`. If that proof did not enter, the action has no effect on the proof already there. A later reconciliation has its own review.

The current view alone can’t tell you whether a finding took effect before a replacement. Follow the `sequence` numbers in `knowledge/events/<id>.json`. Each event’s `folder` identifies the directory under `knowledge/` where you can check what entered.

An organizer can move an alternative proof under the original declaration’s name. Look for the move in `retired` in `applied.json`. The proof keeps its verdict and gets a new version at the destination. A later finding under the retired name remains in the assessment and leaves the surviving proof’s verdict alone.

Compare the records and Lean sources for the versions in question. When a matching finding restores confirmation without deciding acceptance, the previous acceptance decision stands. A proof held for improvement can therefore remain on hold.

Report the current verdict and trace what it changes for deductions that use the proof. Another proof may still settle the statement. The runner assigns comprehensive reviews for outstanding current concerns and new conflicts. A change of version alone does not trigger another review. If a doubt still applies to the current argument, check [existing reviews](../reference/operations.md#find-the-current-session) before deciding whether to [request one](../reference/operations.md#follow-a-request-to-its-effect).

## Report a formal settlement

Identify the declaration that proves the root or its negation and give the exact statement. Explain why that proof counts as accepted and what axioms it uses through its dependencies. Include the comparison with the original problem and the results of your source inspection. Say where evidence is missing or doubtful.

### Establish why the proof counts

For a formal proof proposed by a peer, match the reviewer’s verdict, independent build and axiom report to the proof that entered the canon. A reviewer can also accept a written proof whose Lean body names the premises and ends in `sorry`. That written proof alone cannot give formal settlement.

Complete Lean proofs supplied at initialization can count as accepted without official review.

An organizer can also publish a complete formal proof directly, for instance by making a private lemma public or proving that two existing formulations agree. Check the [organizer’s authority](../reference/organizer-output.md#changes-to-the-lean-library) and the publication under `knowledge/organizations/<id>/`. Read `organization.json` and `applied.json` to identify what changed. Report which path accounts for acceptance.

Lean can compile a file with unfinished proofs. Check completeness as well as the transitive axiom report in the structural index. That report includes imported dependencies. The proof must use only `lean.allowed_axioms`. `sorryAx` is always disallowed. Axioms generated by computations such as `native_decide` are not automatically allowed. An unfinished auxiliary proof can count against completeness even when the axiom list misses it.

### Check the original proposition

Even for a refutation, the runner compares the **root proposition** with the one fixed in the instance’s first commit. First make sure you have a comparison for a proof that still settles the problem.

1. Read `question q0` for the current formal proofs that settle the root or its negation. For a refutation, follow the proofs of the negation, including alternatives.
2. Match `root_check.proof` in `status` to one of those declarations and `root_check.revision` to the structural revision in `canon/index.json`. The publication sequence can differ. Check `at` and `compared_with_commit` too.
3. If the comparison is missing or stale, report that limitation. If the runner is active, check again after it processes the settlement. The runner can reuse a comparison for the same proof name and library revision. It can also retain an earlier comparison after settlement lapses.

The runner compares the first commit's index with the current index. It follows both versions of the root statement through the declarations it mentions and the bodies of definitions. It compares kinds, elaborated statement hashes and definition source hashes. For a theorem reached this way, the comparison covers the statement alone. Git also compares the original definition modules against the working files, covering helpers and imports subject to Git's line-ending handling.

If `root_check.status` is `changed`, give each difference and explain whether it affects the mathematics. Trace `review_request` if present. Repeated differences may generate no new request.

An `unchanged` result covers only those comparisons. The runner compiles nothing during this check. It does not compare every current source with compiled output or establish that an unchanged definition still elaborates the same way in a different environment.

### Inspect the Lean sources

Before reporting settlement, search every `.lean` file under `canon/lean/` for settings or programs that could bypass kernel checking. Use the same search separately on the package's `lean/` before reporting a [package](package.md). Set `$tree` to the relevant directory. The following search can help you locate code to inspect.

```powershell
rg --hidden --no-ignore -n -g '*.lean' '\b(run_cmd|run_elab|run_meta|run_tac|run_tacq|run_conv|by_elab|by_elabq|initialize|builtin_initialize|elab|elab_rules|macro|macro_rules|syntax|declare_syntax_cat|simproc|dsimproc|simproc_decl|dsimproc_decl|meta)\b|#eval|skipKernelTC|\bLean\.[A-Za-z]|\b(Meta|Qq)\b|\b(open|import)\b.*\bLean\b' $tree
```

Verify which files the search covered and check for errors. Read each match in context. Distinguish comments and ordinary notation from `debug.skipKernelTC` or programs run during compilation, including through imports. A declaration added without kernel checking can have an ordinary axiom report.

For suspicious code, give the file, line and effect and explain what remains unverified. Limit any report of no matches to the files actually searched. This expression can miss custom commands or attributes. A source search cannot establish that these files produced the compiled modules or that the kernel checked every declaration. It provides no independent replay.

## Look up a result or follow its dependencies

Use the listings when you need all the indexed declarations or references to a particular result. If you know the mathematics but don’t know where to look, [search by meaning](#search-by-meaning) can help. Set `$canon` as in [Find the evidence](#find-the-evidence).

Use `python $canon <command> $instance <arguments>`. Read long outputs in consecutive portions. A visible last line does not establish that your tool displayed the middle.

| Command | What to inspect |
|---|---|
| `index` | Start at `knowledge/folders.md` or run `index`. Give a folder name to see its contents or a module name to see its declarations. `knowledge/index.md` lists the whole canon, including unrelated results. `index --due` shows missing, outdated and untested descriptions and reported misses. |
| `view` | Give a full element name and `--full` for its record and any approaches filed under that name. Use `--part source` for the Lean text, `--part history` for earlier versions or `--approach <key>` for a particular approach entry. |
| `list` | Use `--module <prefix>` for a module or subtree. Use `--remaining` for frontier declarations whose own proofs need work. An accepted deduction can be absent even while its premises remain open. `--units` hides intermediate steps. |
| `question` | Give the ID for its grounds and account. Add `--history` for earlier texts. For a chain of merges, check the old IDs under `canon/history/questions/` and the organization records if an account is missing. |
| `questions` | Use `--resolved` for resolved questions or `--proposals` for questions reviewers returned or declined and their reasons. |
| `log` | Give a change ID to read that change. Without an ID the default is 20 recent changes. `--full --last <n>` gives the details together with organizer summaries. |

To follow a proof or definition body to the declarations it uses, run `python $canon list $instance --uses <name>`. Use `--used-by <name>` to find declarations whose proofs or bodies refer to that name, including those omitted from a long `view`. Add `--deep` to follow either relation transitively. For direct references including mentions in statements and types, use `--about <name>`.

These commands follow the names in the Lean declarations. To find uses of a statement across all its proofs, check the alternatives under `proofs` in the original declaration’s view and run `list --used-by` for each name.

Researchers file accounts of methods they’ve tried under the original statement. If you opened an alternative proof, use the name on its `statement` line with `python $canon view $instance <name> --part approaches` to read those accounts.

### Search by meaning

A search can turn up a theorem expressed in different terms or a method tried on a related problem. Each model that helps with the search sees your question and part of the material. It can’t see your conversation with the user.

Phrase your question using the mathematical terms, names and formulations you’ve found in the canon. Explain in plain language what you need and what you can assume. Include the Lean statement and the full names of relevant definitions when you know them. If you don’t yet know the terminology, start by describing the objects and how they relate. Use the terms you discover to refine later questions.

Put one question in each UTF-8 text file, up to 20,000 characters per file. If the user supplies a query to run as written, keep it intact. Ask any follow-up question in a separate file.

A search can start model conversations on the user’s accounts and take minutes. Check that this use is authorized, especially for a stopped or finished run. The runner’s dispatch controls do not pause an operator search.

To change the primary reader for a search or description test, use `--model claude/<model>`. Use `--effort <level>` to change the effort. Search can also use a Codex fallback for material the Claude reader left unread. Description tests use only the configured reader. [Starting a run](start.md) explains both accounts.

If you use `--out <folder>`, choose a dedicated directory for this instance, separate from the files you are testing. The command saves its work and `ledger.jsonl` there. Searches using that folder share a separate limit on concurrent readers. These calls fall outside the instance’s usage totals and can add load beyond its `search.parallel` limit.

Leave out `--folder` to search across the library and include the current accounts of questions other than `q0`. To restrict the search to particular folders or modules, give `--folder <name>` once for each. This omits all question accounts. Search readers still receive available unpublished work from across the instance, even for a search of a single module.

Give `--file` once per question. Here `$first` and `$second` are the paths of two files to search with the same scope.

```powershell
python "$skill/runtime/search.py" $instance --file $first --file $second
```

For current elements, readers see descriptions, theorem statements and definitions. They may see only the signature of a long definition. They don’t receive theorem bodies or full records, so open the source and record yourself to check a step inside a proof. Search also covers accounts of methods tried on statements in scope. Add `--history` for earlier versions of elements. Read `q0` and the change log separately because search omits them.

Operator searches also cover available producer and submission reports in active pipelines and candidate descriptions during review. Check which stage supplied a hit. A producer’s report may differ from the candidate under review, and a peer may be revising a proposal after a failed publication.

Read **each answer file in full**. Follow qualifications to the source before relying on a hit. Check what was left unread and which revision and question the file answers. Exit zero can still give an incomplete search. An empty answer cannot rule out a result. Use the complete listings for questions about all declarations or uses.

If the wait was interrupted or the command returned 124 with `waiting`, repeat the same command with the original question files unchanged. Operators receive no separate notification.

Repeating an incomplete search can fill in unread parts. If a provider refused the request, wait until it’s available again. Read the answers again after a retry because the command can rewrite them. If gaps remain, say what went unread and check the relevant sources directly where you can.

Identical requests can reuse answers even if the question files have different names. If the command reports intervening publications, inspect the log and repeat the search for the latest version. Unpublished work can change without a publication. Check the current reports directly before telling the user what another researcher has done.

## Explain usage and its gaps

Use `usage` in `status` to explain how much work the system recorded and what it cost. The totals include research sessions, external examinations and sub-reviews, searches and tests of index descriptions. `usage.cost_usd` is the clients’ estimate for work they priced. Zero can mean no source supplied a price. The estimate imposes no spending limit.

Give `tokens` by provider. Claude separates cache reads from `inputTokens`. Codex includes cached input in `input_tokens` and supplies no dollar figure. Adding the providers' input counts would combine different measures.

Use the breakdowns `by_provider`, `by_model`, `by_role`, `by_purpose` and `by_work` to explain the same totals from different angles. Each breakdown counts sources reporting usage without a price (`unpriced`) and sources whose usage is missing or incomplete (`unmeasured`). A session using several models can appear in each model’s counts but count only once toward a given gap overall.

Under `by_work`, a peer who tackles a new repair request alongside a conflict counts toward repair. If the peer only reconciles a previous repair with a concurrent change, that work counts toward reconciliation.

`sessions` counts session entries and `external_invocations` counts distinct external conversations. `usage.search` counts searches and tests of index descriptions by key. Its `light_sessions` field counts recorded attempts to run a reader, including failed starts. One reader can answer several search questions in separate turns, even when they come from different searches. The search figures include tokens, reported cost, ledger lines without cost and total session time in seconds. The overall totals already include this work.

### Account for missing information

| Field in `usage.gaps` | What it counts |
|---|---|
| `running` | Sessions awaiting collection |
| `unreported` | Sources without reports |
| `partial` | Incomplete session or external reports |
| `unpriced` | Sources reporting use without a price |
| `unreadable_lines` | External JSON objects with missing or invalid fields. Fragments that cannot be parsed as JSON objects escape this count. |

A source can be both partial and unpriced. For sessions and external conversations, `unmeasured` covers `running`, `unreported` and `partial`. Search readers can also have unreported usage.

The totals count the last cumulative report for each conversation once. Summing turns in `usage.json` or adding Claude’s native subagents again can count work twice. Separate examinations and sub-reviews appear in `external-usage.jsonl` and can contribute to the totals before the session that launched them ends.

Even with zero reported gaps, unrecorded external calls and search readers interrupted before a ledger entry can escape these counts. Paper and package runs and searches or tests using `--out` are outside the totals.

## Draw the dependency map

Use the map to show the user how arguments fit together. It can include unfinished proofs, arguments awaiting acceptance and references in statements. You can draw it while research continues.

Set `$folder` to a directory outside the instance. The command replaces the three map files there.

```powershell
python "$skill/runtime/depmap.py" $instance --out $folder
```

Check the reported scope and paths. In `dependency_map.json` compare `sequence` with the publication number on the frontier and `revision` with the structural index revision.

Open `dependency_map.html` offline or use `dependency_map.svg`. To redraw a saved map, pass `dependency_map.json` in place of the instance and omit `--all`. This preserves the saved scope. On exit 2, check stderr for an invalid input or output failure.

### Read the cards and connections

Start at the root and follow incoming arrows back to the results and definitions it uses. Check the kind of link. A mention in a statement alone tells you nothing about which lemmas the proof uses.

The map also includes a refutation when a proof of the negation is accepted and its premises are settled. That proof can appear even during a conflict that excludes both sides. The root and these refutations get cards regardless of weight.

By default the map traces proposed proofs of the root and these refutations. For other declarations along those routes, the record’s `weight` determines what you see. A `unit` is a result or object worth naming in an outline. It gets a card, and alternative proofs of that statement get separate cards. A `step` is an intermediate move. The map folds it into the lines connecting units, along with its alternative proofs. `--all` expands to all units while still folding steps.

Append `#node=<Lean name>` to the page address to select a unit. Add `&mode=direct` to limit the view to immediate neighbors. To locate a folded step, use `#step=<Lean name>` instead.

When a proof names an alternative declaration, a link can lead to the statement it proves. Open the source or the declaration’s `view` to identify the proof actually used. A step outside the connections drawn can be absent even with `--all`. Use `list` without `--units` for a complete inventory.

In the data for a statement card, `settled` and `formal` can both be true even when no formal proof settles the statement. A written proof may settle it while a separate Lean proof is held for improvement. Check `proof_settled` and `proof_formal` together on the **same declaration** and check whether a conflict excludes the statement.

For an older map without these fields, consult the canon views at the corresponding revision if they survive. If you can’t establish which proof settled the statement then, say so. Redrawing the saved file adds no evidence. Read the sources and verdicts before reporting formal settlement.
