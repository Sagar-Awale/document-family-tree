"""Read-only .docx reader that extracts Word editing-session marks (RSIDs)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET
import zipfile

from .models import DocumentMarks


def _local_name(tag: str) -> str:
    """Return the XML local name without namespace prefix."""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _clean_rsid(value: str) -> Optional[str]:
    """Normalise an RSID, or return None if it says nothing about a session.

    Google Docs writes 00000000 in every file, so it must not link two files.
    """
    cleaned = value.strip().upper()
    return cleaned if cleaned.strip("0") else None


def _rsid_by_local_name(elem: ET.Element, target: str) -> Optional[str]:
    """Return the RSID in the attribute with the local name `target`, if any."""
    for key, value in elem.attrib.items():
        if _local_name(key) == target:
            return _clean_rsid(value)
    return None


def _extract_settings_rsids(xml_bytes: bytes) -> tuple[Optional[str], set[str]]:
    """Extract rsidRoot and rsid values from word/settings.xml."""
    root = ET.fromstring(xml_bytes)
    rsid_root: Optional[str] = None
    rsids: set[str] = set()

    for elem in root.iter():
        name = _local_name(elem.tag)
        if name == "rsidRoot":
            val = _rsid_by_local_name(elem, "val")
            if val:
                rsid_root = val
                rsids.add(val)
        elif name == "rsid":
            val = _rsid_by_local_name(elem, "val")
            if val:
                rsids.add(val)

    return rsid_root, rsids


def _extract_inline_rsids(xml_bytes: bytes) -> set[str]:
    """Extract inline w:rsid* attributes (e.g. rsidR, rsidP, rsidSect) from a Word XML part."""
    root = ET.fromstring(xml_bytes)
    rsids: set[str] = set()

    for elem in root.iter():
        for attr_key, attr_val in elem.attrib.items():
            if _local_name(attr_key).startswith("rsid"):
                cleaned = _clean_rsid(attr_val)
                if cleaned:
                    rsids.add(cleaned)

    return rsids


def _format_mtime(path: Path) -> Optional[str]:
    """Format file modification time for display only."""
    try:
        ts = path.stat().st_mtime
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except OSError:
        return None


def read_docx_marks(path: Path, base_dir: Optional[Path] = None) -> DocumentMarks:
    """Read RSID editing-session marks from a .docx file without modifying it."""
    path = Path(path)
    display_path = str(path.relative_to(base_dir)) if base_dir else str(path)
    modified_at = _format_mtime(path)

    rsid_root: Optional[str] = None
    rsids: set[str] = set()

    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if "word/settings.xml" in names:
                rsid_root, settings_rsids = _extract_settings_rsids(
                    zf.read("word/settings.xml")
                )
                rsids.update(settings_rsids)

            for entry in names:
                if entry.startswith("word/") and entry.endswith(".xml") and entry != "word/settings.xml":
                    rsids.update(_extract_inline_rsids(zf.read(entry)))
    except Exception as exc:  # One damaged file must not stop the whole report.
        return DocumentMarks(
            path=display_path,
            name=path.name,
            modified_at=modified_at,
            rsid_root=None,
            rsids=frozenset(),
            error=str(exc) or type(exc).__name__,
        )

    return DocumentMarks(
        path=display_path,
        name=path.name,
        modified_at=modified_at,
        rsid_root=rsid_root,
        rsids=frozenset(rsids),
        error=None,
    )


def read_folder(folder: Path, recursive: bool = False) -> list[DocumentMarks]:
    """Read all .docx files in a folder without modifying them."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a directory: {folder}")

    docx_files = sorted(
        p
        for p in folder.glob("**/*" if recursive else "*")
        if p.suffix.lower() == ".docx" and p.is_file() and not p.name.startswith("~$")
    )
    return [read_docx_marks(p, base_dir=folder) for p in docx_files]
