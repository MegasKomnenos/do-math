# Exemplar papers

This folder holds published research papers in mathematics, each as one LaTeX file `<key>.tex`. The sessions of the paper command read them as models of how a paper is built and worded. Their mathematics is not used.

`manifest.json` lists the papers. For each paper it gives the key that names the paper's file, the arXiv identifier with version, title, authors, journal reference, year, arXiv category, field, pages, licence, abstract, the SHA-256 of the `.tex` file, and under `why` one sentence on what in the writing makes the paper a good model. `pages` is the number of pages that arXiv's listing gives for that version, which is the text kept here. The page range in the journal reference is that of the published version and can differ from it. `field` is the collection's own grouping by subject, and papers of one arXiv category can stand in different fields.

Each `.tex` file is the authors' LaTeX source as fetched from arXiv and joined into one file. What the authors commented out is left out, which means the lines that begin with `%` and the `comment` environments.

The `.tex` files stay on this machine and are not committed, because most of them may not be passed on. `.gitignore` excludes them, and `licence` in the manifest gives the licence of each paper. The paper command fetches every paper that is missing or differs from the manifest. To fetch them by hand, run this in this folder:

```
python fetch.py
```

The script joins the source of each such paper into a single file and writes it only when its SHA-256 is that of the manifest. It needs only the Python standard library, and the description at its head gives its options.
