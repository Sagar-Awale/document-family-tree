"""Self-contained HTML report renderer for document family trees."""

from __future__ import annotations

from collections import defaultdict
import html
import json
from pathlib import Path
from typing import Iterable

from .models import FamilyTree, ForestResult, TreeEdge, TreeNode


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _node_display_name(node: TreeNode) -> str:
    if node.is_virtual:
        return node.virtual_label or "Shared earlier copy (not in folder)"
    if len(node.documents) == 1:
        return node.documents[0].name
    return " = ".join(doc.name for doc in node.documents)


def _compute_levels(family: FamilyTree) -> list[list[TreeNode]]:
    """Assign each node to a topological depth level (0 = roots) for top-down tree layout."""
    depth: dict[str, int] = {}
    for root_id in family.root_ids:
        depth[root_id] = 0

    # Longest-path depth in DAG so children always sit below all their parents
    changed = True
    while changed:
        changed = False
        for edge in family.edges:
            p_depth = depth.get(edge.parent_id, 0)
            c_depth = depth.get(edge.child_id, -1)
            if p_depth + 1 > c_depth:
                depth[edge.child_id] = p_depth + 1
                changed = True

    for n in family.nodes:
        depth.setdefault(n.node_id, 0)

    levels_map: dict[int, list[TreeNode]] = defaultdict(list)
    for n in family.nodes:
        levels_map[depth[n.node_id]].append(n)

    return [levels_map[d] for d in sorted(levels_map.keys())]


def _render_node_card(
    node: TreeNode,
    incoming_edges: Iterable[TreeEdge],
    node_by_id: dict[str, TreeNode],
) -> str:
    incoming = list(incoming_edges)
    classes = ["node-card"]
    if node.is_virtual:
        classes.append("node-virtual")
    elif node.is_latest:
        if "not certain" in node.latest_label.lower():
            classes.append("node-latest-uncertain")
        else:
            classes.append("node-latest")

    parts: list[str] = [
        f'<div class="{" ".join(classes)}" data-node-id="{_esc(node.node_id)}">'
    ]

    # Provenance / link reasons from parent(s)
    if incoming:
        parts.append('<div class="edge-reasons">')
        for edge in incoming:
            parent_node = node_by_id.get(edge.parent_id)
            parent_name = _node_display_name(parent_node) if parent_node else edge.parent_id
            reason_cls = "edge-reason uncertain" if edge.uncertain else "edge-reason"
            parts.append(
                f'<div class="{reason_cls}">'
                f'<span class="edge-arrow">&#8627;</span> '
                f'<strong>From {_esc(parent_name)}:</strong> {_esc(edge.reason)}'
                f"</div>"
            )
        parts.append("</div>")

    # Header badge
    if node.latest_label:
        badge_cls = (
            "badge badge-uncertain"
            if "not certain" in node.latest_label.lower()
            else "badge badge-latest"
        )
        parts.append(f'<div class="node-badges"><span class="{badge_cls}">{_esc(node.latest_label)}</span></div>')
    elif node.is_virtual:
        parts.append('<div class="node-badges"><span class="badge badge-uncertain">Not certain &middot; Missing ancestor</span></div>')

    # Body: file list or virtual label
    if node.is_virtual:
        parts.append(f'<div class="node-title">{_esc(node.virtual_label)}</div>')
    else:
        parts.append('<ul class="doc-list">')
        for doc in node.documents:
            meta_bits: list[str] = []
            if doc.modified_at:
                meta_bits.append(f"modified {_esc(doc.modified_at)}")
            if doc.path != doc.name:
                meta_bits.append(_esc(doc.path))
            meta_html = (
                f'<div class="doc-meta">{" &middot; ".join(meta_bits)}</div>'
                if meta_bits
                else ""
            )
            parts.append(
                f'<li class="doc-item">'
                f'<div class="doc-name">{_esc(doc.name)}</div>'
                f"{meta_html}"
                f"</li>"
            )
        parts.append("</ul>")

    # Marks summary
    marks_count = len(node.rsids)
    mark_word = "mark" if marks_count == 1 else "marks"
    sample_marks = ", ".join(sorted(node.rsids)[:4])
    if marks_count > 4:
        sample_marks += f", +{marks_count - 4} more"
    parts.append(
        f'<div class="marks-line">'
        f'<span class="marks-count">{marks_count} editing {mark_word}</span>'
        + (f' <code class="marks-codes">{_esc(sample_marks)}</code>' if sample_marks else "")
        + "</div>"
    )

    if node.note:
        parts.append(f'<div class="node-note">{_esc(node.note)}</div>')

    parts.append("</div>")
    return "".join(parts)


def _render_family(family: FamilyTree, index: int) -> str:
    node_by_id = {n.node_id: n for n in family.nodes}
    incoming_by_child: dict[str, list[TreeEdge]] = defaultdict(list)
    for edge in family.edges:
        incoming_by_child[edge.child_id].append(edge)

    levels = _compute_levels(family)
    doc_count = sum(len(n.documents) for n in family.nodes)
    copy_word = "copy" if doc_count == 1 else "copies"

    status_cls = (
        "family-status status-uncertain"
        if "not certain" in family.overall_latest_status.lower()
        else "family-status status-latest"
    )

    edges_json = json.dumps(
        [
            {
                "from": e.parent_id,
                "to": e.child_id,
                "uncertain": e.uncertain,
            }
            for e in family.edges
        ]
    )

    level_rows: list[str] = []
    for level_nodes in levels:
        cards = "".join(
            _render_node_card(n, incoming_by_child.get(n.node_id, ()), node_by_id)
            for n in level_nodes
        )
        level_rows.append(f'<div class="tree-level">{cards}</div>')

    return (
        f'<section class="family-section" data-family-id="{_esc(family.family_id)}">'
        f'<div class="family-header">'
        f'<h2>Family {index} <span class="family-count">({doc_count} {copy_word})</span></h2>'
        f'<div class="{status_cls}">{_esc(family.overall_latest_status)}</div>'
        f"</div>"
        f'<div class="tree-canvas" data-edges=\'{_esc(edges_json)}\'>'
        f'<svg class="tree-svg" aria-hidden="true"></svg>'
        f'<div class="tree-levels">{"".join(level_rows)}</div>'
        f"</div>"
        f"</section>"
    )


def render_html_report(result: ForestResult, folder_label: str) -> str:
    """Render a ForestResult into one self-contained HTML page."""
    families_html = "".join(
        _render_family(fam, idx) for idx, fam in enumerate(result.families, start=1)
    )

    if not families_html and not result.uncertain_documents:
        families_html = (
            '<section class="empty-state">'
            "No <code>.docx</code> files were found in this folder."
            "</section>"
        )

    uncertain_html = ""
    if result.uncertain_documents:
        items: list[str] = []
        for u in result.uncertain_documents:
            meta = f"modified {_esc(u.document.modified_at)}" if u.document.modified_at else ""
            items.append(
                '<li class="uncertain-item">'
                f'<div class="uncertain-top">'
                f'<span class="doc-name">{_esc(u.document.name)}</span>'
                f'<span class="badge badge-uncertain">{_esc(u.status)}</span>'
                f"</div>"
                + (f'<div class="doc-meta">{meta}</div>' if meta else "")
                + f'<div class="uncertain-reason">{_esc(u.reason)}</div>'
                "</li>"
            )
        uncertain_html = (
            '<section class="uncertain-section">'
            "<h2>Not certain &mdash; could not be placed in a tree</h2>"
            f'<ul class="uncertain-list">{"".join(items)}</ul>'
            "</section>"
        )

    summary_families = f"{len(result.families)} {'family' if len(result.families) == 1 else 'families'}"
    summary_docs = f"{result.total_documents} .docx {'file' if result.total_documents == 1 else 'files'}"
    summary_uncertain = (
        f" &middot; {len(result.uncertain_documents)} not certain"
        if result.uncertain_documents
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Document family tree &mdash; {_esc(folder_label)}</title>
<style>
  :root {{
    --bg: #f6f7f9;
    --surface: #ffffff;
    --border: #d8dee6;
    --text: #1c2430;
    --muted: #5a6778;
    --latest-bg: #eefaf2;
    --latest-border: #2a8a4b;
    --latest-text: #185c31;
    --uncertain-bg: #fff8ea;
    --uncertain-border: #c98216;
    --uncertain-text: #7c4d04;
    --edge-solid: #6b7b8f;
    --edge-uncertain: #c98216;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 28px 24px 48px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }}
  .page {{
    max-width: 1120px;
    margin: 0 auto;
  }}
  header {{
    margin-bottom: 24px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border);
  }}
  h1 {{
    margin: 0 0 6px;
    font-size: 1.65rem;
    font-weight: 700;
  }}
  .subtitle {{
    color: var(--muted);
    font-size: 0.95rem;
    margin: 0 0 8px;
  }}
  .disclaimer {{
    font-size: 0.85rem;
    color: var(--muted);
    margin: 0;
  }}
  .family-section, .uncertain-section, .empty-state {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 20px;
    margin-bottom: 22px;
  }}
  .family-header {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 18px;
  }}
  .family-header h2, .uncertain-section h2 {{
    margin: 0;
    font-size: 1.15rem;
  }}
  .family-count {{
    color: var(--muted);
    font-weight: 400;
    font-size: 0.95rem;
  }}
  .family-status {{
    font-size: 0.88rem;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: 999px;
  }}
  .status-latest {{
    background: var(--latest-bg);
    color: var(--latest-text);
    border: 1px solid var(--latest-border);
  }}
  .status-uncertain {{
    background: var(--uncertain-bg);
    color: var(--uncertain-text);
    border: 1px solid var(--uncertain-border);
  }}
  .tree-canvas {{
    position: relative;
    padding: 8px 4px;
    overflow-x: auto;
  }}
  .tree-svg {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    overflow: visible;
  }}
  .tree-levels {{
    position: relative;
    z-index: 1;
    display: flex;
    flex-direction: column;
    gap: 44px;
    align-items: center;
  }}
  .tree-level {{
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 24px;
    width: 100%;
  }}
  .node-card {{
    background: var(--surface);
    border: 1.5px solid var(--border);
    border-radius: 8px;
    padding: 12px 14px;
    min-width: 240px;
    max-width: 340px;
    box-shadow: 0 1px 2px rgba(20, 30, 45, 0.05);
  }}
  .node-latest {{
    background: var(--latest-bg);
    border: 2px solid var(--latest-border);
  }}
  .node-latest-uncertain {{
    background: var(--uncertain-bg);
    border: 2px solid var(--uncertain-border);
  }}
  .node-virtual {{
    background: #f9fafb;
    border: 1.5px dashed var(--uncertain-border);
  }}
  .node-badges {{
    margin-bottom: 6px;
  }}
  .badge {{
    display: inline-block;
    font-size: 0.75rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    letter-spacing: 0.01em;
  }}
  .badge-latest {{
    background: var(--latest-border);
    color: #ffffff;
  }}
  .badge-uncertain {{
    background: var(--uncertain-bg);
    color: var(--uncertain-text);
    border: 1px solid var(--uncertain-border);
  }}
  .edge-reasons {{
    margin-bottom: 8px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .edge-reason {{
    font-size: 0.78rem;
    color: #364457;
    background: #f0f4f8;
    border-radius: 5px;
    padding: 4px 7px;
  }}
  .edge-reason.uncertain {{
    background: var(--uncertain-bg);
    color: var(--uncertain-text);
  }}
  .edge-arrow {{
    font-weight: 700;
  }}
  .doc-list {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}
  .doc-item + .doc-item {{
    padding-top: 6px;
    border-top: 1px dashed var(--border);
  }}
  .doc-name, .node-title {{
    font-weight: 650;
    font-size: 0.96rem;
    word-break: break-word;
  }}
  .doc-meta {{
    font-size: 0.8rem;
    color: var(--muted);
  }}
  .marks-line {{
    margin-top: 8px;
    padding-top: 6px;
    border-top: 1px solid rgba(0, 0, 0, 0.07);
    font-size: 0.78rem;
    color: var(--muted);
  }}
  .marks-codes {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 0.74rem;
    background: rgba(0, 0, 0, 0.04);
    padding: 1px 4px;
    border-radius: 3px;
  }}
  .node-note {{
    margin-top: 6px;
    font-size: 0.8rem;
    color: var(--uncertain-text);
    background: var(--uncertain-bg);
    padding: 5px 7px;
    border-radius: 5px;
  }}
  .uncertain-list {{
    list-style: none;
    margin: 12px 0 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 12px;
  }}
  .uncertain-item {{
    background: var(--uncertain-bg);
    border: 1px solid var(--uncertain-border);
    border-radius: 8px;
    padding: 12px 14px;
  }}
  .uncertain-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
  }}
  .uncertain-reason {{
    font-size: 0.84rem;
    color: var(--uncertain-text);
    margin-top: 4px;
  }}
</style>
</head>
<body>
<div class="page">
  <header>
    <h1>Document family tree</h1>
    <p class="subtitle">Folder: <code>{_esc(folder_label)}</code> &middot; {summary_docs} &middot; {summary_families}{summary_uncertain}</p>
    <p class="disclaimer">Placement and latest-copy highlights are decided solely by Word editing-session marks (RSIDs). File names and modified dates are shown beside each copy for reference only.</p>
  </header>
  {families_html}
  {uncertain_html}
</div>
<script>
(function () {{
  function drawEdges() {{
    document.querySelectorAll('.tree-canvas').forEach(function (canvas, canvasIdx) {{
      var svg = canvas.querySelector('.tree-svg');
      if (!svg) return;
      var edges = [];
      try {{
        edges = JSON.parse(canvas.getAttribute('data-edges') || '[]');
      }} catch (e) {{
        return;
      }}
      var solidId = 'arrow-solid-' + canvasIdx;
      var uncertainId = 'arrow-uncertain-' + canvasIdx;
      var canvasRect = canvas.getBoundingClientRect();
      svg.setAttribute('width', canvas.scrollWidth);
      svg.setAttribute('height', canvas.scrollHeight);
      svg.innerHTML =
        '<defs>' +
        '<marker id="' + solidId + '" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">' +
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#6b7b8f" />' +
        '</marker>' +
        '<marker id="' + uncertainId + '" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">' +
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#c98216" />' +
        '</marker>' +
        '</defs>';

      edges.forEach(function (edge) {{
        var fromEl = canvas.querySelector('[data-node-id="' + edge.from + '"]');
        var toEl = canvas.querySelector('[data-node-id="' + edge.to + '"]');
        if (!fromEl || !toEl) return;
        var a = fromEl.getBoundingClientRect();
        var b = toEl.getBoundingClientRect();
        var x1 = a.left - canvasRect.left + canvas.scrollLeft + a.width / 2;
        var y1 = a.bottom - canvasRect.top + canvas.scrollTop;
        var x2 = b.left - canvasRect.left + canvas.scrollLeft + b.width / 2;
        var y2 = b.top - canvasRect.top + canvas.scrollTop - 2;
        var midY = (y1 + y2) / 2;
        var path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', 'M ' + x1 + ' ' + y1 + ' C ' + x1 + ' ' + midY + ', ' + x2 + ' ' + midY + ', ' + x2 + ' ' + y2);
        path.setAttribute('fill', 'none');
        path.setAttribute('stroke', edge.uncertain ? '#c98216' : '#6b7b8f');
        path.setAttribute('stroke-width', '2');
        if (edge.uncertain) {{
          path.setAttribute('stroke-dasharray', '6 4');
        }}
        path.setAttribute('marker-end', edge.uncertain ? 'url(#' + uncertainId + ')' : 'url(#' + solidId + ')');
        svg.appendChild(path);
      }});
    }});
  }}
  window.addEventListener('load', drawEdges);
  window.addEventListener('resize', drawEdges);
  drawEdges();
}})();
</script>
</body>
</html>
"""


def write_html_report(result: ForestResult, folder_label: str, output_path: Path) -> Path:
    """Write the self-contained HTML report to `output_path`."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_html_report(result, folder_label), encoding="utf-8")
    return output_path
