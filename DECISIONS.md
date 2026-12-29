# Decisions

This file records the framework choices made while building the first working version of Document family tree.

## 1. Python standard library only (zero third-party dependencies)
- **Choice:** Implemented the framework in Python 3 using only the standard library (`zipfile`, `xml.etree.ElementTree`, `argparse`, `html`, `json`, `unittest`).
- **Why:** `.docx` files are ZIP archives containing XML. Using the standard library keeps the codebase small, portable, and runnable with no installation step.

## 2. Read-only RSID extraction across `word/settings.xml` and `word/*.xml`
- **Choice:** `doc_family_tree/reader.py` opens each `.docx` in read-only mode (`zipfile.ZipFile(path, "r")`) and collects `<w:rsidRoot>` and `<w:rsid>` entries from `word/settings.xml`, unioned with inline `w:rsid*` attributes from other XML parts under `word/`. Word lock files (`~$*.docx`) are skipped. The value `00000000` is ignored, because Google Docs writes it into every file and it would link files that have nothing in common.
- **Why:** `word/settings.xml` holds the canonical session list, while inline `w:rsid*` attributes serve as a fallback if `settings.xml` was partially stripped.

## 3. Ancestry decided strictly by RSID set inclusion
- **Choice:** Word RSIDs are random 32-bit hex values rather than timestamps, so `doc_family_tree/tree.py` infers ancestry strictly from subset inclusion ($A$ is an ancestor of $B$ when $S(A) \subsetneq S(B)$) and reduces the partial order to direct parent-child links (Hasse diagram). File names and modified dates are never read by the tree logic.
- **Handling uncertainty without guessing:**
  - **Identical RSID sets:** Grouped together in one node and marked `"Not certain"` (marks cannot distinguish which copy came first or which is latest). The report says "same marks", not "identical", because the text can still differ.
  - **Diverging branches:** Each branch tip is marked `"Latest on branch"`, while the family's overall latest status reports `"Not certain"`.
  - **Missing common ancestor:** Copies that share RSIDs with no common subset copy in the folder are grouped under a virtual `"Shared earlier copy (not in folder)"` node with `"Not certain"` links.
  - **Multiple direct parents:** All candidate parent links are kept and flagged `"Not certain"` rather than picking one.
  - **Unrelated documents:** Disjoint RSID sets form separate families.
  - **Removed marks or unreadable files:** Placed in a dedicated `"Not certain"` list.

## 4. Replaceable tree-builder boundary
- **Choice:** `doc_family_tree/models.py` defines frozen dataclasses (`DocumentMarks` -> `ForestResult`), and `doc_family_tree/tree.py` defines a `TreeBuilder` protocol with `RsidTreeBuilder` as the default implementation.
- **Why:** Allows swapping or extending the tree-inference algorithm independently of the `.docx` reader, CLI, and HTML renderer.

## 5. One self-contained HTML report
- **Choice:** `doc_family_tree/html_report.py` writes a single offline HTML file with inline CSS and a small inline SVG edge-drawing script (no external CDNs or assets).
- **Why:** Users can open or share one file in any browser and immediately see the drawn tree, highlighted latest copy, and link reasons.
