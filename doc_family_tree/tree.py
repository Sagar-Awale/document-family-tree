"""Separate, replaceable module that infers document family trees from RSID marks.

Placement, branching, and latest-copy decisions are made strictly from each
document's RSID set. File names and modification dates are never used to decide
ancestry or recency.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Protocol, Sequence

from .models import (
    DocumentMarks,
    FamilyTree,
    ForestResult,
    TreeEdge,
    TreeNode,
    UncertainDocument,
)


class TreeBuilder(Protocol):
    """Interface for replaceable family-tree inference strategies."""

    def build(self, documents: Sequence[DocumentMarks]) -> ForestResult:
        ...


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


class RsidTreeBuilder:
    """Infer family trees using subset inclusion of Word RSID editing-session marks."""

    def build(self, documents: Sequence[DocumentMarks]) -> ForestResult:
        uncertain: list[UncertainDocument] = []
        marked_docs: list[DocumentMarks] = []

        for doc in documents:
            if doc.error:
                uncertain.append(
                    UncertainDocument(
                        document=doc,
                        status="Not certain",
                        reason=f"Could not read .docx file ({doc.error}).",
                    )
                )
            elif not doc.has_marks:
                uncertain.append(
                    UncertainDocument(
                        document=doc,
                        status="Not certain",
                        reason="No editing-session marks (RSIDs) found in this file.",
                    )
                )
            else:
                marked_docs.append(doc)

        # Group copies that have the exact same RSID set into one state.
        # Ordering within a group is purely deterministic for display, never for ancestry.
        grouped: dict[frozenset[str], list[DocumentMarks]] = defaultdict(list)
        for doc in marked_docs:
            grouped[doc.rsids].append(doc)

        states: list[tuple[frozenset[str], tuple[DocumentMarks, ...]]] = []
        for rsid_set, docs in grouped.items():
            ordered_docs = tuple(sorted(docs, key=lambda d: d.path))
            states.append((rsid_set, ordered_docs))

        # Deterministic ordering of states (by RSID count, then sorted RSIDs)
        states.sort(key=lambda item: (len(item[0]), sorted(item[0])))

        # Partition states into connected components (families) where RSID sets overlap.
        components = self._connected_components(states)

        families: list[FamilyTree] = []
        for idx, comp_indices in enumerate(components, start=1):
            families.append(self._build_family(f"family-{idx}", states, comp_indices))

        return ForestResult(
            families=tuple(families),
            uncertain_documents=tuple(sorted(uncertain, key=lambda u: u.document.path)),
            total_documents=len(documents),
        )

    def _connected_components(
        self, states: list[tuple[frozenset[str], tuple[DocumentMarks, ...]]]
    ) -> list[list[int]]:
        n = len(states)
        adj: list[list[int]] = [[] for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                if states[i][0] & states[j][0]:
                    adj[i].append(j)
                    adj[j].append(i)

        visited = [False] * n
        components: list[list[int]] = []
        for start in range(n):
            if visited[start]:
                continue
            comp: list[int] = []
            queue: deque[int] = deque([start])
            visited[start] = True
            while queue:
                cur = queue.popleft()
                comp.append(cur)
                for nxt in adj[cur]:
                    if not visited[nxt]:
                        visited[nxt] = True
                        queue.append(nxt)
            comp.sort(key=lambda i: (len(states[i][0]), sorted(states[i][0])))
            components.append(comp)

        # Show multi-file families first, then singletons, deterministically.
        components.sort(
            key=lambda comp: (
                -sum(len(states[i][1]) for i in comp),
                states[comp[0]][1][0].path,
            )
        )
        return components

    def _build_family(
        self,
        family_id: str,
        states: list[tuple[frozenset[str], tuple[DocumentMarks, ...]]],
        comp_indices: list[int],
    ) -> FamilyTree:
        id_map = {
            state_idx: f"{family_id}-n{pos}"
            for pos, state_idx in enumerate(comp_indices, start=1)
        }

        # Strict subset partial order: a < b iff a.rsids < b.rsids
        ancestors: dict[int, set[int]] = {i: set() for i in comp_indices}
        descendants: dict[int, set[int]] = {i: set() for i in comp_indices}
        for i in comp_indices:
            for j in comp_indices:
                if i != j and states[i][0] < states[j][0]:
                    ancestors[j].add(i)
                    descendants[i].add(j)

        # Hasse diagram (transitive reduction): direct parents of j
        direct_parents: dict[int, list[int]] = {i: [] for i in comp_indices}
        direct_children: dict[int, list[int]] = {i: [] for i in comp_indices}
        for child in comp_indices:
            for cand in sorted(ancestors[child]):
                is_direct = not any(
                    cand in ancestors[mid] and mid in ancestors[child]
                    for mid in ancestors[child]
                    if mid != cand
                )
                if is_direct:
                    direct_parents[child].append(cand)
                    direct_children[cand].append(child)

        edges: list[TreeEdge] = []
        for child in comp_indices:
            parents = direct_parents[child]
            child_rsids = states[child][0]
            if len(parents) == 1:
                parent = parents[0]
                parent_rsids = states[parent][0]
                added = len(child_rsids - parent_rsids)
                reason = (
                    f"Contains all {_plural(len(parent_rsids), 'mark', 'marks')} "
                    f"from parent + {_plural(added, 'new session', 'new sessions')}"
                )
                edges.append(
                    TreeEdge(
                        parent_id=id_map[parent],
                        child_id=id_map[child],
                        reason=reason,
                        uncertain=False,
                    )
                )
            elif len(parents) > 1:
                for parent in parents:
                    parent_rsids = states[parent][0]
                    added = len(child_rsids - parent_rsids)
                    reason = (
                        f"Not certain: matches {len(parents)} possible parents "
                        f"(contains all {len(parent_rsids)} marks + {added} new)"
                    )
                    edges.append(
                        TreeEdge(
                            parent_id=id_map[parent],
                            child_id=id_map[child],
                            reason=reason,
                            uncertain=True,
                        )
                    )

        real_roots = [i for i in comp_indices if not direct_parents[i]]
        leaves = [i for i in comp_indices if not direct_children[i]]
        has_branches = len(leaves) > 1 or any(
            len(direct_children[i]) > 1 for i in comp_indices
        )

        nodes: list[TreeNode] = []
        root_ids: list[str] = []

        # If multiple roots exist in the same connected component, they share marks
        # from an earlier common ancestor that is not present in this folder.
        if len(real_roots) > 1:
            virtual_id = f"{family_id}-shared-ancestor"
            shared_across_all = set.intersection(
                *(set(states[r][0]) for r in real_roots)
            )
            nodes.append(
                TreeNode(
                    node_id=virtual_id,
                    documents=(),
                    rsids=frozenset(shared_across_all),
                    is_latest=False,
                    latest_label="",
                    note="Not certain which branch came first: these copies share editing marks from an earlier copy not in this folder.",
                    is_virtual=True,
                    virtual_label="Shared earlier copy (not in folder)",
                )
            )
            root_ids.append(virtual_id)
            for r in real_roots:
                # Count marks shared with at least one other root in this family
                other_union = set().union(
                    *(states[o][0] for o in real_roots if o != r)
                )
                shared_count = len(states[r][0] & other_union)
                unique_count = len(states[r][0] - other_union)
                edges.append(
                    TreeEdge(
                        parent_id=virtual_id,
                        child_id=id_map[r],
                        reason=(
                            f"Not certain: shares {_plural(shared_count, 'mark', 'marks')} "
                            f"with sibling branch + {_plural(unique_count, 'unique session', 'unique sessions')}"
                        ),
                        uncertain=True,
                    )
                )
        else:
            root_ids = [id_map[r] for r in real_roots]

        for state_idx in comp_indices:
            rsid_set, docs = states[state_idx]
            is_leaf = state_idx in leaves
            latest_label = ""
            if is_leaf:
                if len(leaves) == 1:
                    if len(docs) == 1:
                        latest_label = "Latest"
                    else:
                        latest_label = "Not certain (these copies have the same marks)"
                else:
                    if len(docs) == 1:
                        latest_label = "Latest on branch"
                    else:
                        latest_label = (
                            "Latest on branch (not certain between these copies)"
                        )

            note = ""
            if len(docs) > 1:
                note = (
                    f"Not certain which came first: {len(docs)} copies have the exact "
                    f"same {_plural(len(rsid_set), 'editing mark', 'editing marks')}."
                )

            nodes.append(
                TreeNode(
                    node_id=id_map[state_idx],
                    documents=docs,
                    rsids=rsid_set,
                    is_latest=is_leaf,
                    latest_label=latest_label,
                    note=note,
                )
            )

        if len(leaves) == 1:
            leaf_docs = states[leaves[0]][1]
            if len(leaf_docs) == 1:
                overall_latest_status = f"Latest: {leaf_docs[0].name}"
            else:
                overall_latest_status = (
                    f"Not certain: {len(leaf_docs)} copies share the latest marks"
                )
        else:
            overall_latest_status = (
                f"Not certain: edits split into {len(leaves)} branches "
                "(each branch's latest copy is highlighted)"
            )

        return FamilyTree(
            family_id=family_id,
            nodes=tuple(nodes),
            edges=tuple(edges),
            root_ids=tuple(root_ids),
            latest_node_ids=tuple(id_map[i] for i in leaves),
            overall_latest_status=overall_latest_status,
            has_branches=has_branches,
        )


def build_family_tree(
    documents: Sequence[DocumentMarks],
    builder: TreeBuilder | None = None,
) -> ForestResult:
    """Build family trees from extracted DocumentMarks using the given or default builder."""
    active_builder = builder if builder is not None else RsidTreeBuilder()
    return active_builder.build(documents)
