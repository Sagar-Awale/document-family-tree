#!/usr/bin/env python3
"""Generate sample .docx families with realistic Word RSID editing-session marks."""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
from typing import Iterable, Optional
from xml.sax.saxutils import escape
import zipfile

CONTENT_TYPES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
</Types>
"""

RELS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>
"""

DOC_RELS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
</Relationships>
"""


def _build_settings_xml(
    rsid_root: Optional[str], rsids: Iterable[str]
) -> str:
    rsid_list = list(rsids)
    if not rsid_root and not rsid_list:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>\n'
        )

    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "  <w:rsids>",
    ]
    if rsid_root:
        lines.append(f'    <w:rsidRoot w:val="{escape(rsid_root)}"/>')
    for val in rsid_list:
        lines.append(f'    <w:rsid w:val="{escape(val)}"/>')
    lines.extend(["  </w:rsids>", "</w:settings>", ""])
    return "\n".join(lines)


def _build_document_xml(body_text: str, inline_rsids: Iterable[str] = ()) -> str:
    rsid_list = list(inline_rsids)
    paragraphs: list[str] = []
    if rsid_list:
        for idx, rsid in enumerate(rsid_list, start=1):
            paragraphs.append(
                f'    <w:p w:rsidR="{escape(rsid)}" w:rsidRDefault="{escape(rsid)}">'
                f"<w:r><w:t>{escape(body_text)} (edit {idx})</w:t></w:r>"
                "</w:p>"
            )
    else:
        paragraphs.append(
            f"    <w:p><w:r><w:t>{escape(body_text)}</w:t></w:r></w:p>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">\n'
        "  <w:body>\n"
        + "\n".join(paragraphs)
        + "\n  </w:body>\n"
        "</w:document>\n"
    )


def create_docx(
    path: Path,
    *,
    rsid_root: Optional[str],
    rsids: Iterable[str],
    body_text: str = "Sample document",
    include_settings: bool = True,
    inline_rsids: Optional[Iterable[str]] = None,
    mtime: Optional[datetime] = None,
) -> Path:
    """Write a minimal valid .docx file with specified RSID marks."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rsid_tuple = tuple(rsids)
    inline = tuple(inline_rsids) if inline_rsids is not None else rsid_tuple

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", RELS_XML)
        zf.writestr("word/_rels/document.xml.rels", DOC_RELS_XML)
        zf.writestr("word/document.xml", _build_document_xml(body_text, inline))
        if include_settings:
            zf.writestr("word/settings.xml", _build_settings_xml(rsid_root, rsid_tuple))

    if mtime is not None:
        ts = mtime.timestamp()
        os.utime(path, (ts, ts))

    return path


def make_straight_line_family(folder: Path) -> dict[str, Path]:
    """Create a 3-step straight line of edits with deliberately misleading names and dates."""
    folder = Path(folder)
    # Oldest copy has the most "final" name and newest file date!
    v1 = create_docx(
        folder / "final_FINAL_v3.docx",
        rsid_root="00110001",
        rsids=["00110001"],
        body_text="Quarterly memo v1",
        mtime=datetime(2026, 6, 15, 16, 0),
    )
    v2 = create_docx(
        folder / "memo_backup_old.docx",
        rsid_root="00110001",
        rsids=["00110001", "00110002"],
        body_text="Quarterly memo v2",
        mtime=datetime(2026, 6, 10, 12, 0),
    )
    # Actual latest copy has a "draft" name and oldest file date!
    v3 = create_docx(
        folder / "draft_scratch.docx",
        rsid_root="00110001",
        rsids=["00110001", "00110002", "00110003"],
        body_text="Quarterly memo v3 (latest)",
        mtime=datetime(2026, 6, 1, 9, 0),
    )
    return {"v1": v1, "v2": v2, "v3": v3}


def make_branched_family(folder: Path) -> dict[str, Path]:
    """Create a document that splits into two independent editing branches."""
    folder = Path(folder)
    base = create_docx(
        folder / "contract_v1.docx",
        rsid_root="00220001",
        rsids=["00220001", "00220002"],
        body_text="Contract base",
        mtime=datetime(2026, 5, 1, 10, 0),
    )
    branch_a1 = create_docx(
        folder / "contract_legal_review.docx",
        rsid_root="00220001",
        rsids=["00220001", "00220002", "0022A001"],
        body_text="Contract branch A step 1",
        mtime=datetime(2026, 5, 2, 11, 0),
    )
    branch_a2 = create_docx(
        folder / "contract_legal_signed.docx",
        rsid_root="00220001",
        rsids=["00220001", "00220002", "0022A001", "0022A002"],
        body_text="Contract branch A step 2",
        mtime=datetime(2026, 5, 3, 14, 0),
    )
    branch_b1 = create_docx(
        folder / "contract_finance_notes.docx",
        rsid_root="00220001",
        rsids=["00220001", "00220002", "0022B001"],
        body_text="Contract branch B step 1",
        mtime=datetime(2026, 5, 4, 9, 30),
    )
    return {
        "base": base,
        "branch_a1": branch_a1,
        "branch_a2": branch_a2,
        "branch_b1": branch_b1,
    }


def make_identical_copies(folder: Path) -> dict[str, Path]:
    """Create two copies with the exact same editing-session marks."""
    folder = Path(folder)
    copy_a = create_docx(
        folder / "brief_sent.docx",
        rsid_root="00330001",
        rsids=["00330001", "00330002"],
        body_text="Client brief",
        mtime=datetime(2026, 4, 1, 10, 0),
    )
    copy_b = create_docx(
        folder / "brief_sent (1).docx",
        rsid_root="00330001",
        rsids=["00330001", "00330002"],
        body_text="Client brief",
        mtime=datetime(2026, 4, 5, 18, 0),
    )
    return {"copy_a": copy_a, "copy_b": copy_b}


def make_unrelated_document(folder: Path) -> Path:
    """Create an unrelated document with disjoint RSID marks."""
    return create_docx(
        Path(folder) / "team_lunch_ideas.docx",
        rsid_root="00990001",
        rsids=["00990001", "00990002"],
        body_text="Unrelated lunch list",
        mtime=datetime(2026, 6, 20, 12, 0),
    )


def make_stripped_document(folder: Path) -> Path:
    """Create a valid .docx whose editing-session marks were stripped."""
    return create_docx(
        Path(folder) / "exported_marks_removed.docx",
        rsid_root=None,
        rsids=[],
        inline_rsids=[],
        body_text="Document exported with RSIDs stripped",
        mtime=datetime(2026, 6, 21, 8, 0),
    )


def make_all_samples(folder: Path) -> Path:
    """Generate all sample families into one folder."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    make_straight_line_family(folder)
    make_branched_family(folder)
    make_identical_copies(folder)
    make_unrelated_document(folder)
    make_stripped_document(folder)
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate sample .docx families for Document family tree."
    )
    parser.add_argument(
        "output_dir",
        type=Path,
        help="Directory where sample .docx files will be written.",
    )
    args = parser.parse_args()
    make_all_samples(args.output_dir)
    print(f"Generated sample .docx families in: {args.output_dir}")


if __name__ == "__main__":
    main()
