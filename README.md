# Document family tree

**Problem:** Folders fill up with copies like "final_v2" and "final_FINAL (1)", and nobody can tell which is the latest or which came from which. Anyone who passes Word files back and forth has this, such as students, office teams and lawyers.

**Solution:** Word files carry hidden marks from each editing session. The tool reads those marks, draws a family tree of all the copies and shows which one is the latest.

## How to run it

Requires Python 3.9+ (no external packages needed).

Run on a folder of `.docx` files to generate a self-contained HTML report (`<folder>/family-tree.html` by default):

```bash
python3 -m doc_family_tree /path/to/folder
```

To choose a custom output file (or scan subfolders with `-r`):

```bash
python3 -m doc_family_tree /path/to/folder -o report.html
```

Try it on generated sample families (including misleading file names and dates):

```bash
python3 scripts/make_samples.py /tmp/docx-samples
python3 -m doc_family_tree /tmp/docx-samples -o /tmp/docx-samples/family-tree.html
```

Run the test suite:

```bash
python3 -m unittest discover -s tests -v
```

