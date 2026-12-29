"""Core data structures shared between the reader, tree builder, and HTML reporter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DocumentMarks:
    """Editing-session marks extracted from a single .docx file.

    `name`, `path`, and `modified_at` are display metadata only and must never
    be used to decide a document's position in the family tree.
    """

    path: str
    name: str
    modified_at: Optional[str]
    rsid_root: Optional[str]
    rsids: frozenset[str]
    error: Optional[str] = None

    @property
    def has_marks(self) -> bool:
        return bool(self.rsids)


@dataclass(frozen=True)
class TreeNode:
    """A node in a family tree, representing one copy or a group of copies with the same marks."""

    node_id: str
    documents: tuple[DocumentMarks, ...]
    rsids: frozenset[str]
    is_latest: bool = False
    latest_label: str = ""
    note: str = ""
    is_virtual: bool = False
    virtual_label: str = ""


@dataclass(frozen=True)
class TreeEdge:
    """A directed ancestry link from parent to child with a short human-readable reason."""

    parent_id: str
    child_id: str
    reason: str
    uncertain: bool = False


@dataclass(frozen=True)
class FamilyTree:
    """A connected family of related .docx copies."""

    family_id: str
    nodes: tuple[TreeNode, ...]
    edges: tuple[TreeEdge, ...]
    root_ids: tuple[str, ...]
    latest_node_ids: tuple[str, ...]
    overall_latest_status: str
    has_branches: bool


@dataclass(frozen=True)
class UncertainDocument:
    """A document that could not be placed in any family tree."""

    document: DocumentMarks
    status: str
    reason: str


@dataclass(frozen=True)
class ForestResult:
    """Complete output of the tree builder for a folder of .docx files."""

    families: tuple[FamilyTree, ...]
    uncertain_documents: tuple[UncertainDocument, ...]
    total_documents: int
