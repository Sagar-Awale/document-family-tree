"""Document family tree: infer .docx copy lineage from Word editing-session marks (RSIDs)."""

from .models import (
    DocumentMarks,
    FamilyTree,
    ForestResult,
    TreeEdge,
    TreeNode,
    UncertainDocument,
)
from .reader import read_docx_marks, read_folder
from .tree import RsidTreeBuilder, TreeBuilder, build_family_tree

__all__ = [
    "DocumentMarks",
    "FamilyTree",
    "ForestResult",
    "RsidTreeBuilder",
    "TreeBuilder",
    "TreeEdge",
    "TreeNode",
    "UncertainDocument",
    "build_family_tree",
    "read_docx_marks",
    "read_folder",
]
