# Model papers for mathematical writing

The paper command uses published research articles to study how mathematicians explain their work. Writers read examples from the collection, and independent readers compare the manuscript with other papers from the same collection. The examples supply neither results nor wording for the new paper.

## Get the local copies

The paper command looks here, beside `manifest.json`, for one file named `<key>.tex` per entry. When it loads the collection, it runs `fetch.py` if any file is missing or differs from the manifest. To see which files a new paper would need to fetch, add `--dry-run` to the `paper.py` command for that run. It makes no downloads.

To prepare the collection yourself, run `python fetch.py` in this folder. You need only the Python standard library and network access to arXiv for the papers you need to fetch.

- To retry one paper, use its key from the manifest, for example `python fetch.py --only balogh2015independent`. Repeat `--only` for more keys.
- To build a separate copy, use `python fetch.py --to FOLDER`. The paper command still looks here.

The script skips matching files. For each missing or mismatched file it requests the exact arXiv version in the manifest and joins the source into one LaTeX file. It writes the result only if its SHA-256 matches the recorded digest. A successful rebuild replaces a differing local copy.

If the script exits with a nonzero status, read the messages for the affected keys. Check the version and the reported error before retrying. If the rebuilt file fails the hash check, the script leaves the target untouched. Keep the recorded digest for that version so the next run can detect a different file. The paper command needs the entire collection to match, even if you fetched just one paper by hand.

## Maintain and share the collection

The manifest identifies each article by title, authors, journal reference and year. Use the versioned `arxiv` identifier to find the source. The `pages` field gives the length listed for that arXiv version, which can differ from the journal page range. The collection groups papers by `field` for comparison, so two papers in the same arXiv category may have different fields. The abstract and `why` explain the subject and what to look for in the writing.

Share the manifest, this guide and the script. Keep the downloaded `.tex` files local. This folder's `.gitignore` excludes them. The manifest records each paper's `licence` where known. Inclusion in the collection gives no permission to redistribute the source.
