"""Command-line interface for Document family tree."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

from .html_report import write_html_report
from .reader import read_folder
from .tree import TreeBuilder, build_family_tree


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doc-family-tree",
        description=(
            "Read Word editing-session marks (RSIDs) across a folder of .docx files "
            "and write a self-contained HTML family tree report."
        ),
    )
    parser.add_argument(
        "folder",
        type=Path,
        help="Folder containing .docx files to inspect (files are never modified).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Path for the HTML report (default: <folder>/family-tree.html).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Also scan subfolders for .docx files.",
    )
    return parser


def run_cli(
    argv: Optional[Sequence[str]] = None,
    builder: Optional[TreeBuilder] = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    folder: Path = args.folder
    if not folder.is_dir():
        print(f"Error: folder not found: {folder}", file=sys.stderr)
        return 2

    output_path: Path = (
        args.output if args.output is not None else folder / "family-tree.html"
    )

    documents = read_folder(folder, recursive=args.recursive)
    result = build_family_tree(documents, builder=builder)
    written = write_html_report(result, folder_label=str(folder), output_path=output_path)

    print(
        f"Scanned {result.total_documents} .docx file(s) -> "
        f"{len(result.families)} family tree(s), "
        f"{len(result.uncertain_documents)} not certain."
    )
    print(f"Wrote report: {written}")
    return 0


def main() -> None:
    raise SystemExit(run_cli())
