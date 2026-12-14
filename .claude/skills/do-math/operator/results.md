# Reporting what the research establishes

Start with the user's question. A request for progress calls for an explanation of what changed in the mathematics and what still stands in the way. To judge a proof, read its actual argument and the evidence for the steps in dispute. Counts of dependencies, sessions or checked cases cannot supply that judgment. Say which records, proofs and sources you read and where your examination stopped.

Use [Operations](../reference/operations.md) to identify the instance, check for notices addressed to you and distinguish the runner's state from the state of the problem. The examples use its PowerShell variables. Give the instance folder to the reading commands.

## Find the evidence

```powershell
$canon = "$skill/runtime/canon_tool.py"
python $canon frontier $instance
python $canon view $instance $rootName --full
python $canon question $instance q0
python $canon log $instance --full --last 40
```

Set `$rootName` to the full declaration name from `instance.json`. Read `knowledge/frontier.md` or the current `frontier` output. After `State:`, follow each proposed proof to its unmet premises. A branch closes once an accepted proof rests only on settled statements. That proof can be written in the record while its Lean counterpart remains unfinished. The frontier can pass through internal steps. Check alternatives under `other proof` separately. The frontier also lists pending concerns and questions.

Read the root's full record, particularly `## Explanation`, alongside `root.md` and the source. Look for a reported difference between the intended and formal problems in the change descriptions too. Show any discrepancy to the user, including the distinguishing case. A changed proposition needs [a new instance](start.md). Report earlier results only for the statements actually studied.

The organizer's account of `q0` in `canon/questions/q0.md` can lag recent discoveries. Check full change descriptions including submissions since that account. An exploration of `q0` can be published and the question taken up again before another organizer writes. Only formal settlement resolves `q0`, and loss of that settlement reopens it.

### Look up a result or follow its dependencies

Use `python $canon <command> $instance <arguments>`. Read long outputs in consecutive portions. A visible last line does not establish that your tool displayed the middle.

| Command | What to inspect |
|---|---|
| `index` | Start at `knowledge/folders.md` or run `index`. Give a folder, then a module name to descend one complete listing at a time. `knowledge/index.md` lists the whole canon, including unrelated results. `index --due` shows missing, outdated and untested descriptions and reported misses. |
| `view` | Give a full element name and `--full` for its record and approaches. Use `--part source` for the Lean text, `--part history` for earlier versions or `--approach <key>` for one attempt at the problem. |
| `list` | Use `--module <prefix>`, `--about <name>`, `--remaining`, `--uses <name>` or `--used-by <name>`. Add `--deep` to either dependency direction. Use `--used-by` for the complete list when `view` cuts it short. `--units` filters out steps. |
| `question` | Give the ID for its grounds and account. Add `--history` for earlier texts. For a chain of merges, check the old IDs under `canon/history/questions/` and the organization records if an account is missing. |
| `questions` | Use `--resolved` for resolved questions or `--proposals` for proposals review did not admit and the reasons. |
| `log` | Give a change ID to read that change. Without an ID the default is 20 recent changes. `--full --last <n>` gives the details together with organizer summaries. |

### Search by meaning

If the library might express the same idea another way, write one mathematical question per text file in ordinary words. Include the Lean formulation and names of relevant notions where known.

```powershell
python "$skill/runtime/search.py" $instance --file $first --file $second
```

The search uses model conversations and can take minutes. Readers see statements, descriptions and definitions. Repeat `--folder <name>` to restrict the canon to selected folders or modules. `--history` adds earlier texts of elements. Read `q0` and the change log separately because search omits them. The operator search includes available producer and submission reports in active pipelines and candidate descriptions during review. A repeated peer stage may follow an earlier publication failure. A hit in a producer's report can differ from the reviewed candidate even while the pipeline is publishing.

Read **each answer file in full**. Follow qualifications to the source before relying on a hit. Check what was left unread and which revision and question the file answers. An empty answer cannot rule out a result. Use the complete listings for questions about all declarations or uses.

If the wait was interrupted or returned 124 with `waiting`, repeat the same command. No message announces the answer to the operator. Repeating an incomplete search can fill in unread parts. Identical requests can also reuse earlier answers and paths, even when asked from differently named files. The unpublished reports reflect the snapshot searched. Check current work directly. If the command notes intervening publications, inspect the log and repeat after the answer list prints for a current search.

For a search or description test, operators can choose a different Claude reader with `--model claude/<model>` and set `--effort <level>`. Only Claude is accepted here. The separate Codex fallback applies to unread search material. With `--out <folder>`, work, slots and `ledger.jsonl` are separate from the instance. This can add load beyond the instance's `search.parallel` limit. [Starting a run](start.md) explains the reader and fallback accounts.

## Read a proof in context

In `view`, `statement` describes the claim across all its proofs. `this proof`, `proof form`, `rests on` and `axioms` concern this declaration. Inspect the declaration's source and record under `canon/lean/` and `canon/records/`. Read each alternative named under `proofs` and the verdict and reasons on the relevant version.

A reviewer can confirm that a deduction is correct given its premises and still withhold acceptance, for example because a specific simplification remains. Acceptance of the deduction alone does not settle any open premise. One accepted proof with all its premises settled suffices. An unsupported cycle supplies no starting point.

Suppose the original declaration still ends in `sorry`, and a second declaration proves the same statement from settled lemmas. If the second proof is accepted and formal, it can settle the statement formally even though the first still lists `sorryAx`. A later Lean theorem that directly uses the first declaration can itself depend on `sorryAx`. Check the declaration the theorem actually used.

| What the view says | What to report |
|---|---|
| `proved` with a Lean verification status | The statement has a settling proof. Specify whether there is a formal one. |
| A simpler or more explanatory proof is sought | A correct proof or part of its argument was held back. It can be used, but this route cannot settle the statement yet. Read the reason. The same qualification can apply to a disproof. |
| `follows from` | State the deduction and name the open premises. Keep the conclusion conditional. |
| `open` or `no proof` | No proof here, unless a further qualification explains the obstacle. This says nothing about the literature. |
| Gap, error, missing confirmation or a disproved premise | Identify the specific failure or limit on checking. Failure of this argument alone does not refute the statement. |
| `disproved` | Inspect the proof of the negation and its acceptance before calling the refutation settled. |
| `contested` | Investigate both sides. The view can flag opposing correct arguments even when one or both are held. Check whether just the statement, just its negation or neither has settled. When opposing proofs would both settle, the runner excludes both sides as premises for settlement. |

For the run as a whole use `status` and its `root_state`. `unresolved` leaves both directions unsettled. `informal_proved` and `informal_refuted` give settlement without a formal settling proof. `formal_proved` proves the proposition and `formal_refuted` proves its negation. `contested` leaves the conflict unresolved. Never infer the runner's `finished` flag from any of these states.

### Trace a change and any later correction

Read `knowledge/changes/<id>/change.json` and `assessment.json` for the proposal as published and the reviewer's judgment. Check `applied.json` for what actually entered and `withheld` for work deferred to reconciliation. `provenance.json` identifies the producer, peer, review and pipeline, including a submission's source. Follow the session folders and any later repair or reconciliation using [Contributions](contributions.md). Inspect `verify.json` where present for the review build. A successful build alone cannot decide whether a record describes the proof faithfully.

For a specific approach or question, read the attached commentary, earlier texts and evidence under `canon/approaches/`, `canon/questions/`, `canon/history/`, `canon/evidence/` and `canon/bibliography.bib`. Distinguish a demonstrated obstruction from the point where someone stopped. The board and retained reports describe work in progress. Use [Recovery](recovery.md) for archived originals.

A pending concern leaves the verdict in force. A subsequent review finding can withdraw confirmation or restore it. A restoration without an acceptance judgment leaves the previous acceptance value in place. Check the proof version, since a concern or finding can concern a replaced proof. Read `knowledge/reviews/<id>/` and the current view. The runner assigns comprehensive reviews for outstanding current concerns and new conflicts. It need not repeat one for the same unresolved evidence. Use [Operations](../reference/operations.md) to request further review.

## Report a formal settlement

Give the exact statement and direction, the settling declaration, the grounds for acceptance, the transitive axioms, the root comparison and your source inspection together. Explain which evidence is missing or raises doubt.

A written proof is judged by review. Its Lean body can name the premises and end in `sorry`. For a peer's proposed formal proof, review independently builds the relevant material and checks the axioms. Complete Lean proofs supplied at initialization and permitted organizer additions, such as proven agreements or exposed lemmas, can stand as accepted without official candidate review. Identify which path applies.

A successful compile can include unfinished proofs. The structural index records Lean's transitive axiom report, including imported dependencies. A proof must be complete and use only `lean.allowed_axioms`. `sorryAx` is always disallowed. An auxiliary hole under the declaration can count against completeness even if the axiom list alone misses it. Generated axioms for computations such as `native_decide` are not automatically allowed.

### Check the original proposition

Match `root_check.proof` to a current formal settling proof and `root_check.revision` to the structural index revision in `canon/index.json`. This can differ from the publication sequence. Check `at` and `compared_with_commit`. The runner can reuse a result for the same proof and library revision. A previous record can remain after settlement is lost. If missing or stale, report that limitation and recheck after a runner pass.

The runner compares the first commit's index with the current index. It follows both versions of the root statement through the declarations it mentions and the bodies of definitions. It compares kinds, elaborated statement hashes and definition source hashes. A theorem reached this way counts by its statement. Git also compares the original definition modules against the working files, covering helpers and imports subject to Git's line-ending handling.

Report `changed` and each difference beside the result. The proved statement may differ from the one posed. Trace `review_request` if present. Identical differences need not generate another request. `unchanged` covers those comparisons only. They compile nothing, do not check every current source against compiled output and cannot establish that an unchanged definition still elaborates the same way in a different environment.

### Inspect the Lean sources

Before reporting settlement, search every `.lean` file under `canon/lean/` for settings or programs that could bypass kernel checking. Use the same search separately on the package's `lean/` before reporting a [package](package.md). For example, set `$tree` to the relevant directory and run

```powershell
rg --hidden --no-ignore -n -g '*.lean' '\b(run_cmd|run_elab|run_meta|run_tac|run_tacq|run_conv|by_elab|by_elabq|initialize|builtin_initialize|elab|elab_rules|macro|macro_rules|syntax|declare_syntax_cat|simproc|dsimproc|simproc_decl|dsimproc_decl|meta)\b|#eval|skipKernelTC|\bLean\.[A-Za-z]|\b(Meta|Qq)\b|\b(open|import)\b.*\bLean\b' $tree
```

Verify scope and errors. Read every match in context. Distinguish comments and ordinary notation from `debug.skipKernelTC` or programs run during compilation, including through imports. A declaration added without checking can have an ordinary axiom report. Give the file, line and effect of any suspicious code and qualify what remains unverified. Report no matches only for files actually searched. This expression can miss custom commands or attributes. It cannot prove that the sources produced the compiled modules or that the kernel checked every declaration. No independent replay follows.

## Explain usage and its gaps

Report `usage.cost_usd` as the CLIs' estimate for priced use. Give `tokens` by provider. Claude separates cache reads from `inputTokens`. Codex includes cached input in `input_tokens` and supplies no dollar figure. Do not add the providers' input counts as though they measured the same thing.

`by_provider`, `by_model`, `by_role`, `by_purpose` and `by_work` break down the same totals. The last distinguishes repair, reconciliation and other work. Each includes counts of unpriced and unmeasured sources. `sessions` counts session entries. `external_invocations` counts distinct external conversations. `usage.search` counts searches and blind descent tests of descriptions by key. Its `light_sessions` counts the model calls recorded for those tasks. It also gives tokens, reported cost, ledger lines without cost and summed session seconds. These amounts are already in the totals.

Use `gaps` to qualify the figures. `running` covers sessions awaiting collection, `unreported` sources without reports, `partial` incomplete session or external reports, `unpriced` reported use without cost and `unreadable_lines` unusable external entries. A source can be both partial and unpriced. The last cumulative report counts once. Do not sum turns in `usage.json` or add Claude's native subagents again. Separately launched examinations and sub-reviews are recorded in `external-usage.jsonl` and can count before the parent ends.

Unrecorded external calls and light sessions interrupted before their ledger entry can escape these counts. Paper and package runs and searches or tests using `--out` are outside them. The estimate imposes no cap.

## Draw the dependency map

```powershell
python "$skill/runtime/depmap.py" $instance --out $folder
```

Use an output folder outside the instance. You can draw during a run. Check the reported scope, revision and files. The map follows all proof routes and mentions, including unaccepted arguments and definition dependencies. It begins with the root and any settled refuting statement, even one marked as a step. It shows units with separate cards for alternative proofs and folds intermediate steps into edges. `--all` expands to all units while still folding steps.

Open `dependency_map.html` offline or use `dependency_map.svg`. In the page address, `#node=<Lean name>` selects a unit, `&mode=direct` limits its neighborhood and `#step=<Lean name>` locates a folded step. Give `dependency_map.json` instead of the instance to redraw the saved scope without `--all`. Exit 2 and stderr can indicate an invalid input or output failure. The map helps locate an argument. Read the sources and verdicts before drawing conclusions from it.
