"""Tests for Document family tree using generated sample .docx families."""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile

from doc_family_tree import (
    DocumentMarks,
    ForestResult,
    build_family_tree,
    read_docx_marks,
    read_folder,
)
from doc_family_tree.cli import run_cli
from doc_family_tree.html_report import render_html_report
from scripts.make_samples import (
    create_docx,
    make_all_samples,
    make_branched_family,
    make_identical_copies,
    make_straight_line_family,
    make_stripped_document,
    make_unrelated_document,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestDocxReader(unittest.TestCase):
    def test_reader_extracts_rsids_without_modifying_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            files = make_straight_line_family(tmp_path)
            before_hashes = {name: _sha256(p) for name, p in files.items()}
            before_mtimes = {name: p.stat().st_mtime for name, p in files.items()}

            docs = read_folder(tmp_path)
            self.assertEqual(len(docs), 3)

            by_name = {d.name: d for d in docs}
            self.assertEqual(by_name["final_FINAL_v3.docx"].rsids, frozenset({"00110001"}))
            self.assertEqual(by_name["final_FINAL_v3.docx"].rsid_root, "00110001")
            self.assertEqual(
                by_name["draft_scratch.docx"].rsids,
                frozenset({"00110001", "00110002", "00110003"}),
            )

            # Files must remain completely untouched
            for name, p in files.items():
                self.assertEqual(_sha256(p), before_hashes[name])
                self.assertEqual(p.stat().st_mtime, before_mtimes[name])

    def test_reader_extracts_inline_rsids_even_without_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = create_docx(
                Path(tmp) / "inline_only.docx",
                rsid_root=None,
                rsids=[],
                include_settings=False,
                inline_rsids=["00AA0001", "00AA0002"],
            )
            marks = read_docx_marks(p)
            self.assertEqual(marks.rsids, frozenset({"00AA0001", "00AA0002"}))
            self.assertIsNone(marks.rsid_root)
            self.assertIsNone(marks.error)

    def test_reader_handles_stripped_marks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = make_stripped_document(Path(tmp))
            marks = read_docx_marks(p)
            self.assertFalse(marks.has_marks)
            self.assertEqual(marks.rsids, frozenset())
            self.assertIsNone(marks.error)


    def test_filler_marks_do_not_link_unrelated_files(self) -> None:
        # Google Docs writes 00000000 instead of real session marks.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for name in ("invoice.docx", "poem.docx"):
                create_docx(
                    tmp_path / name,
                    rsid_root="00000000",
                    rsids=["00000000"],
                    inline_rsids=["00000000"],
                )
            result = build_family_tree(read_folder(tmp_path))
            self.assertEqual(result.families, ())
            self.assertEqual(
                {u.document.name for u in result.uncertain_documents},
                {"invoice.docx", "poem.docx"},
            )

    def test_damaged_file_does_not_stop_the_others(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            make_straight_line_family(tmp_path)
            damaged = create_docx(
                tmp_path / "damaged.docx", rsid_root="00990001", rsids=["00990001"]
            )
            data = bytearray(damaged.read_bytes())
            with zipfile.ZipFile(damaged) as zf:
                info = zf.getinfo("word/settings.xml")
            start = info.header_offset + 30 + len(info.filename)
            data[start : start + info.compress_size] = b"\xff" * info.compress_size
            damaged.write_bytes(bytes(data))

            result = build_family_tree(read_folder(tmp_path))
            self.assertEqual(result.total_documents, 4)
            self.assertEqual(len(result.families), 1)
            self.assertEqual(
                [u.document.name for u in result.uncertain_documents], ["damaged.docx"]
            )
            self.assertTrue(result.uncertain_documents[0].document.error)

    def test_folder_includes_upper_case_extensions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for name in ("report.docx", "REPORT_OLD.DOCX", "~$report.docx"):
                create_docx(
                    tmp_path / name, rsid_root="00770001", rsids=["00770001"]
                )
            names = [d.name for d in read_folder(tmp_path)]
            self.assertEqual(sorted(names), ["REPORT_OLD.DOCX", "report.docx"])


class TestFamilyTreeBuilder(unittest.TestCase):
    def test_straight_line_ignores_misleading_names_and_dates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_straight_line_family(Path(tmp))
            result = build_family_tree(read_folder(Path(tmp)))

            self.assertEqual(len(result.families), 1)
            self.assertEqual(len(result.uncertain_documents), 0)
            fam = result.families[0]
            self.assertFalse(fam.has_branches)

            # Map node_id -> filename
            name_of = {n.node_id: n.documents[0].name for n in fam.nodes}
            edge_pairs = [(name_of[e.parent_id], name_of[e.child_id]) for e in fam.edges]

            self.assertEqual(
                edge_pairs,
                [
                    ("final_FINAL_v3.docx", "memo_backup_old.docx"),
                    ("memo_backup_old.docx", "draft_scratch.docx"),
                ],
            )
            self.assertTrue(all(not e.uncertain and e.reason for e in fam.edges))

            latest_names = [name_of[nid] for nid in fam.latest_node_ids]
            self.assertEqual(latest_names, ["draft_scratch.docx"])
            self.assertEqual(fam.overall_latest_status, "Latest: draft_scratch.docx")

    def test_split_into_two_branches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_branched_family(Path(tmp))
            result = build_family_tree(read_folder(Path(tmp)))

            self.assertEqual(len(result.families), 1)
            fam = result.families[0]
            self.assertTrue(fam.has_branches)

            name_of = {n.node_id: n.documents[0].name for n in fam.nodes}
            edge_pairs = {(name_of[e.parent_id], name_of[e.child_id]) for e in fam.edges}
            self.assertEqual(
                edge_pairs,
                {
                    ("contract_v1.docx", "contract_legal_review.docx"),
                    ("contract_legal_review.docx", "contract_legal_signed.docx"),
                    ("contract_v1.docx", "contract_finance_notes.docx"),
                },
            )

            latest_names = {name_of[nid] for nid in fam.latest_node_ids}
            self.assertEqual(
                latest_names,
                {"contract_legal_signed.docx", "contract_finance_notes.docx"},
            )
            # Overall latest across diverging branches must say "not certain"
            self.assertIn("not certain", fam.overall_latest_status.lower())
            for node in fam.nodes:
                if node.node_id in fam.latest_node_ids:
                    self.assertTrue(node.is_latest)
                    self.assertEqual(node.latest_label, "Latest on branch")

    def test_two_identical_copies_report_not_certain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_identical_copies(Path(tmp))
            result = build_family_tree(read_folder(Path(tmp)))

            self.assertEqual(len(result.families), 1)
            fam = result.families[0]
            self.assertEqual(len(fam.nodes), 1)
            self.assertEqual(len(fam.edges), 0)

            node = fam.nodes[0]
            self.assertEqual(
                {d.name for d in node.documents},
                {"brief_sent.docx", "brief_sent (1).docx"},
            )
            self.assertIn("not certain", node.note.lower())
            self.assertIn("not certain", node.latest_label.lower())
            self.assertIn("not certain", fam.overall_latest_status.lower())

    def test_unrelated_document_forms_separate_family(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            make_straight_line_family(tmp_path)
            make_unrelated_document(tmp_path)

            result = build_family_tree(read_folder(tmp_path))
            self.assertEqual(len(result.families), 2)

            family_doc_names = [
                {d.name for n in fam.nodes for d in n.documents}
                for fam in result.families
            ]
            self.assertIn(
                {"final_FINAL_v3.docx", "memo_backup_old.docx", "draft_scratch.docx"},
                family_doc_names,
            )
            self.assertIn({"team_lunch_ideas.docx"}, family_doc_names)

    def test_file_with_marks_removed_is_not_certain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_stripped_document(Path(tmp))
            result = build_family_tree(read_folder(Path(tmp)))

            self.assertEqual(len(result.families), 0)
            self.assertEqual(len(result.uncertain_documents), 1)
            u = result.uncertain_documents[0]
            self.assertEqual(u.document.name, "exported_marks_removed.docx")
            self.assertIn("not certain", u.status.lower())

    def test_missing_common_ancestor_reports_not_certain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Two branches sharing root 00550001, but the shared base file is missing
            create_docx(
                tmp_path / "branch_x.docx",
                rsid_root="00550001",
                rsids=["00550001", "0055AAAA"],
            )
            create_docx(
                tmp_path / "branch_y.docx",
                rsid_root="00550001",
                rsids=["00550001", "0055BBBB"],
            )
            result = build_family_tree(read_folder(tmp_path))
            self.assertEqual(len(result.families), 1)
            fam = result.families[0]
            self.assertTrue(any(n.is_virtual for n in fam.nodes))
            self.assertTrue(all(e.uncertain for e in fam.edges))
            self.assertIn("not certain", fam.overall_latest_status.lower())

    def test_tree_builder_is_replaceable(self) -> None:
        class DummyBuilder:
            def build(self, documents: list[DocumentMarks]) -> ForestResult:
                return ForestResult(
                    families=(),
                    uncertain_documents=(),
                    total_documents=len(documents),
                )

        with tempfile.TemporaryDirectory() as tmp:
            make_unrelated_document(Path(tmp))
            docs = read_folder(Path(tmp))
            result = build_family_tree(docs, builder=DummyBuilder())
            self.assertEqual(result.total_documents, 1)
            self.assertEqual(result.families, ())


class TestCliAndHtmlReport(unittest.TestCase):
    def test_cli_generates_self_contained_html_for_all_samples(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sample_dir = tmp_path / "samples"
            out_html = tmp_path / "report.html"
            make_all_samples(sample_dir)

            exit_code = run_cli([str(sample_dir), "-o", str(out_html)])
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_html.is_file())

            html_text = out_html.read_text(encoding="utf-8")
            # Self-contained: no external stylesheet, script, or network URLs
            self.assertNotIn("https://", html_text)
            self.assertNotIn("<script src=", html_text)
            self.assertNotIn("<link ", html_text)
            self.assertNotIn("http://", html_text.replace("http://www.w3.org/2000/svg", ""))
            # Highlights the right latest copy despite misleading names
            self.assertIn("Latest: draft_scratch.docx", html_text)
            self.assertIn("final_FINAL_v3.docx", html_text)
            # Shows branches, identical copies, unrelated doc, and stripped-marks doc
            self.assertIn("Latest on branch", html_text)
            self.assertIn("brief_sent.docx", html_text)
            self.assertIn("brief_sent (1).docx", html_text)
            self.assertIn("team_lunch_ideas.docx", html_text)
            self.assertIn("exported_marks_removed.docx", html_text)
            # Explains links and surfaces uncertainty
            self.assertIn("Contains all", html_text)
            self.assertIn("Not certain", html_text)

    def test_render_empty_folder(self) -> None:
        result = build_family_tree([])
        html_text = render_html_report(result, "empty-folder")
        self.assertIn("No <code>.docx</code> files were found", html_text)


if __name__ == "__main__":
    unittest.main()
