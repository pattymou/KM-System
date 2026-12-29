"""Unit tests for Stage 3A geometry canonicalization, Stage 3B Excel side-by-side sub-tables,
Stage 3C repeating header/footer logo filter & Markdown JSON fence handling,
v1 egress metadata persistence, local JSON retry bounding, and multi-block localized repair.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.document_tables import (
    canonicalize_geometry,
    split_horizontal_subtables,
    structured_table_evidence,
    render_tables,
)
from src.csit_integration_v1.incremental_compile import _digest
from src.multimodal_evidence import _parse_vision_json, _validate_vision_output


class Stage3RealFixesTests(unittest.TestCase):
    # ------------------------------------------------------------------
    # 1. Stage 3A: Geometry-only canonicalization (positive & negative)
    # ------------------------------------------------------------------
    def test_canonicalize_geometry_accepts_float_roundtrip_only(self):
        expected = {
            "engineering_tables": {
                "cells": [
                    {
                        "raw_value": "4.712345",
                        "value": 4.712345,
                        "evidence": {
                            "location": {
                                "bbox": [85.88769129807692, 66.44999721875001, 508.8933409166667, 252.559994],
                                "page_height": 841.92004,
                                "cell": {"bbox": [85.88769129807692, 225.320003, 190.13778166666668, 252.559994], "page": 14},
                            }
                        },
                    }
                ]
            }
        }
        qdrant_roundtrip = json.loads(json.dumps(expected))
        qdrant_roundtrip["engineering_tables"]["cells"][0]["evidence"]["location"]["bbox"][3] = 252.559993
        qdrant_roundtrip["engineering_tables"]["cells"][0]["evidence"]["location"]["cell"]["bbox"][1] = 225.320004
        qdrant_roundtrip["engineering_tables"]["cells"][0]["evidence"]["location"]["page_height"] = 841.92003

        self.assertEqual(
            _digest(canonicalize_geometry(qdrant_roundtrip)),
            _digest(canonicalize_geometry(expected)),
        )

    def test_canonicalize_geometry_rejects_real_coordinate_shift_and_value_tampering(self):
        base = {
            "value": 4.712345,
            "raw_value": "4.712345",
            "bbox": [72.60, 142.56, 485.76, 329.16],
            "local_only": True,
        }
        shifted = {**base, "bbox": [72.60, 143.06, 485.76, 329.16]}
        self.assertNotEqual(_digest(canonicalize_geometry(shifted)), _digest(canonicalize_geometry(base)))

        tampered_value = {**base, "value": 4.712346}
        self.assertEqual(canonicalize_geometry(tampered_value)["value"], 4.712346)
        self.assertNotEqual(_digest(canonicalize_geometry(tampered_value)), _digest(canonicalize_geometry(base)))

        tampered_egress = {**base, "local_only": False}
        self.assertNotEqual(_digest(canonicalize_geometry(tampered_egress)), _digest(canonicalize_geometry(base)))

    # ------------------------------------------------------------------
    # 2. Stage 3B: Excel side-by-side sub-tables, independent units, '-'
    # ------------------------------------------------------------------
    def test_stage3b_horizontal_subtables_independent_units_and_missing_markers(self):
        matrix = [
            ["Region A", "Region A", "Region A", "Region A", "", "", "", "", ""],
            ["衰減", "60dB", "", "", "", "", "", "", ""],
            ["", "", "", "Unit：Mbps", "", "", "", "", "Unit：kbps"],
            ["BW", "Channel", "TCP (SAW)", "TCP (SAW)", "", "BW", "Channel", "120dB", "120dB"],
            ["BW", "Channel", "TX", "RX", "", "BW", "Channel", "TX", "RX"],
            ["4M", "8", "4.71", "5.55", "", "4M", "8", "80.0", "69.5"],
            ["4M", "162", "5.25", "5.29", "", "4M", "164", "77.7", "48.5"],
            ["4M", "116", "-", "-", "", "2M", "6", "-", "-"],
        ]
        sources = [
            [
                {
                    "sheet": "Sheet1",
                    "cell": f"{chr(65 + ci)}{ri + 1}",
                    **({"merge": "C4:D4", "anchor": "C4"} if ri == 3 and ci in (2, 3) else {}),
                    **({"merge": "H4:I4", "anchor": "H4"} if ri == 3 and ci in (7, 8) else {}),
                }
                for ci in range(9)
            ]
            for ri in range(len(matrix))
        ]
        table = {
            "name": "Sheet1",
            "headers": matrix[0],
            "rows": matrix[1:],
            "cell_sources": sources,
            "location": {"sheet": "Sheet1"},
        }
        with patch.dict(os.environ, {"KM_STAGE3B_STRUCTURED_RAG": "1"}):
            subs = split_horizontal_subtables(table)
            self.assertEqual(len(subs), 2)
            self.assertEqual(subs[0]["name"], "Sheet1#sub1")
            self.assertEqual(subs[1]["name"], "Sheet1#sub2")

            text, _ = render_tables(subs)
            evidence = structured_table_evidence(text, subs, source_version={"document_id": "doc-x", "version": 1})

        sub1_res = [e for e in evidence if e["source_cell"]["table"] == "Sheet1#sub1" and e["status"] == "resolved"]
        sub1_mis = [e for e in evidence if e["source_cell"]["table"] == "Sheet1#sub1" and e.get("unresolved_reason") == "missing_or_unmeasured_marker"]
        sub2_res = [e for e in evidence if e["source_cell"]["table"] == "Sheet1#sub2" and e["status"] == "resolved"]
        sub2_mis = [e for e in evidence if e["source_cell"]["table"] == "Sheet1#sub2" and e.get("unresolved_reason") == "missing_or_unmeasured_marker"]

        self.assertEqual(len(sub1_res), 4)
        self.assertEqual({e["unit"] for e in sub1_res}, {"Mbps"})
        self.assertTrue(all("attenuation:60dB" in e["conditions"]["test_configuration"] for e in sub1_res))
        self.assertEqual(len(sub1_mis), 2)
        self.assertTrue(all(e["raw_value"] == "-" and e["value"] is None for e in sub1_mis))
        self.assertTrue(any(e["source_cell"]["cell"]["cell"] == "C8" and e["conditions"]["channel"] == ["116"] for e in sub1_mis))

        self.assertEqual(len(sub2_res), 4)
        self.assertEqual({e["unit"] for e in sub2_res}, {"kbps"})
        self.assertTrue(all("attenuation:120dB" in e["conditions"]["test_configuration"] for e in sub2_res))
        self.assertTrue(all("attenuation:60dB" not in e["conditions"]["test_configuration"] for e in sub2_res))
        self.assertEqual(len(sub2_mis), 2)

    def test_split_horizontal_subtables_does_not_split_inside_horizontal_merge(self):
        matrix = [
            ["Group", "Merged", "", "Merged", "Val"],
            ["M1", "1", "", "2", "3"],
            ["M2", "4", "", "5", "6"],
        ]
        sources = [
            [
                {"cell": f"{chr(65 + ci)}{ri + 1}", **({"merge": "B1:D1", "anchor": "B1"} if ri == 0 and ci in (1, 2, 3) else {})}
                for ci in range(5)
            ]
            for ri in range(3)
        ]
        table = {"name": "MergedSheet", "headers": matrix[0], "rows": matrix[1:], "cell_sources": sources}
        subs = split_horizontal_subtables(table)
        self.assertEqual(len(subs), 1)
        self.assertEqual(subs[0]["name"], "MergedSheet")

    # ------------------------------------------------------------------
    # 3. Stage 3C: Markdown JSON fence unwrap & truncated JSON fail-closed
    # ------------------------------------------------------------------
    def test_stage3c_vision_json_fence_unwrap_and_truncated_unresolved(self):
        fenced = (
            '```json\n'
            '{"image_category": "architecture_diagram", "visual_description": "Block diagram of DUT and PC", '
            '"recognized_labels": ["DUT", "Control PC"], "recognized_units": [], "unreadable_or_uncertain": false}\n'
            '```'
        )
        parsed = _parse_vision_json(fenced)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["image_category"], "architecture_diagram")

        cat, desc, labels, units, flags, unreadable = _validate_vision_output(fenced, "DUT Control PC", True)
        self.assertEqual(cat, "architecture_diagram")
        self.assertFalse(unreadable)
        self.assertNotIn("vision_non_json_fallback", flags)
        self.assertIn("DUT", labels)

        truncated = '```json\n{"image_category": "scanned_text_table", "visual_description": "Cut off mid-stream...'
        cat2, desc2, _, _, flags2, unreadable2 = _validate_vision_output(truncated, "", False)
        self.assertEqual(cat2, "unresolved")
        self.assertEqual(desc2, "")
        self.assertTrue(unreadable2)
        self.assertIn("vision_truncated_or_invalid_json", flags2)

    # ------------------------------------------------------------------
    # 4. v1 Egress Persistence & Local Semantic Retry Bound
    # ------------------------------------------------------------------
    def test_v1_writers_persist_egress_metadata(self):
        from src.csit_integration_v1.pipeline import Extraction
        from src.csit_integration_v1.writers import StorageWriter, QdrantWriter

        lineage = {
            "sourceSystem": "CSIT",
            "project": {"id": "p1", "number": "P-1", "name": "Proj"},
            "case": {"id": "c1", "number": "C-1", "name": "Case"},
            "task": {"id": "t1", "number": "T-1", "name": "Task"},
            "documentId": "doc-v1",
            "version": 1,
        }
        job = {
            "job_id": "job-v1",
            "file_name": "report.pdf",
            "_egress_metadata": {"egress_policy": "local_only", "local_only": True, "egress_policy_version": "v1"},
        }
        with tempfile.TemporaryDirectory() as td:
            sw = StorageWriter(Path(td))
            res = sw.write(Extraction(text="sample"), lineage, job)
            stored = json.loads(Path(res["artifact"]).read_text(encoding="utf-8"))
            self.assertEqual(stored["egress_policy"], "local_only")
            self.assertTrue(stored["local_only"])

        mock_client = MagicMock()
        qw = QdrantWriter(mock_client, "knowledge_base", lambda texts: [[0.1] * 4 for _ in texts], chunk_size=500)
        qw.write("sample content", lineage, job)
        points = mock_client.upsert.call_args.kwargs["points"]
        self.assertEqual(points[0].payload["egress_policy"], "local_only")
        self.assertTrue(points[0].payload["local_only"])

    def test_local_semantic_extractor_stops_on_identical_failed_reply(self):
        from src.egress_governance import local_only_egress_scope
        from src.csit_integration_v1.doclib_metadata import make_semantic_extractor, PARSE_FAILED_MARKER_KEY

        calls = []
        def bad_complete(prompt):
            calls.append(prompt)
            return "not json"

        extractor = make_semantic_extractor(bad_complete)
        with local_only_egress_scope("test_semantic", sources=["doc-1"]):
            out = extractor("Sample technical text for extraction")
        self.assertEqual(out, {PARSE_FAILED_MARKER_KEY: True})
        self.assertLessEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
