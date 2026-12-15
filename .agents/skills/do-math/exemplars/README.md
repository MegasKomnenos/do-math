# Model papers for mathematical writing

The team writing the paper studies these articles to see how mathematicians introduce results, explain proofs and organise an argument. The writers draw the mathematics and citations for their own paper from the research records.

The planner reads six articles and assigns two of them to each section writer. Independent readers then compare the manuscript with four articles in each round. All four come from outside the original six.

To plan a new paper, the command needs a local LaTeX copy of every article in `manifest.json`. Each entry gives the arXiv version and the key used to name the copy, `<key>.tex`. You can let the command fetch the collection or prepare it in advance.

## Let the paper command fetch the collection

**Save any local edits elsewhere before starting production.** Before the planner chooses any articles, the paper command checks the entire collection against the manifest. It runs `fetch.py` to rebuild missing or changed copies. Each successful rebuild replaces the local file, even if the planner never uses that article.

To see which copies a new run would fetch, run the preview from this folder. For `INSTANCE`, use the path to a research run that [meets the requirements for a paper](../operator/paper.md#decide-when-to-begin). For `FOLDER`, use a new or empty output folder outside the instance. The preview downloads nothing.

```
python ../runtime/paper.py INSTANCE --out FOLDER --dry-run
```

## Prepare or repair the collection yourself

Run `python fetch.py` from this folder to check the entire collection and rebuild any missing or changed copies. The script uses only the Python standard library. It skips matching files without contacting arXiv for them.

- To retry one article, use its manifest key, as in `python fetch.py --only balogh2015independent`. Repeat `--only` for more keys. This checks only the entries you name.
- To prepare copies elsewhere, use `python fetch.py --to FOLDER`. The paper command still looks for the collection beside `manifest.json`.

For each copy that needs rebuilding, the script requests the recorded version from arXiv and combines the source files into one LaTeX file. It compares the SHA-256 digest of that file with the digest in the manifest. Even the line endings must match. The source archive and PDF have different digests.

If the rebuilt file’s digest differs from the one in the manifest, the script leaves the destination file untouched. It can still update other articles in the same run. Before retrying, check the reported error and the recorded version for each failed key. Keep the recorded digest so the next run can check the rebuilt file against the original reading copy.

## Maintain and share the collection

The manifest gives each article’s title, authors, journal reference and year. Use the versioned `arxiv` identifier to locate the source. The `pages` field gives the length listed for that arXiv version, which may differ from the length of the journal article.

The planner uses the abstract and the `why` entry to identify the subject and useful features of the writing. For the independent comparisons, the command gives priority to other articles whose `field` matches that of a chosen model. This field can distinguish subjects within the same arXiv category.

Share the manifest, this guide and the script. Keep the rebuilt `.tex` files local. This folder’s `.gitignore` excludes them. The manifest records each paper’s `licence` where known. Including an article in the collection gives no permission to redistribute its source.
