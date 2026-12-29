"""Universal positive & negative tests for Stage 3 final convergence:
1. Document & product intent-first routing (no false redirect to lab; preserves genuine cross-zone & ACL).
2. Deterministic structured table exact-query fast path (cell-exact, preserves '-', safe LLM fallback).
3. Cross-chunk split pipe-table stitching & report summary-vs-detail contradiction audit.
"""
from __future__ import annotations

import hashlib
import unittest
from types import SimpleNamespace

from src.csit_access import ResourceRef
from src.document_tables import STRUCTURED_RAG_VERSION
from src.keeper import routing
from src.knowledge_access import AccessContext, Principal, ResourceGrant, knowledge_scope
from src.zone_pages.agent import ZoneAgent, citation_check
from src.zone_pages.structured_fastpath import (
    detect_table_summary_discrepancies,
    stitch_adjacent_pipe_tables,
    try_structured_fastpath,
)


def _compiled_se_annotation(content: str, source: dict, items: list[dict]) -> dict:
    return {
        "chunk_start": 0,
        "observations": [{"evidence": {"quote": content.splitlines()[0], "location": {"page": 1}}}],
        "compiled": {
            "processing_version": "km-compile-1",
            "generated_at": "2026-12-29T00:00:00Z",
            "source": source,
            "source_dependencies": [source],
            "chunk_digest": hashlib.sha256(content.encode()).hexdigest(),
            "structured_schema": STRUCTURED_RAG_VERSION,
        },
        "engineering_tables": {"structured_evidence": items},
    }


def _access_with_perms(references=None, zones=("csit", "lab", "equipment", "wifi", "mobile", "broadband")):
    p = Principal(
        issuer="https://identity.example.test/",
        subject="aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
        account="admin",
        department="DEV Test",
        roles=frozenset({"Admin", "CsitStaff"}),
        security_version=1,
        authorization_version=1,
        km_role="Admin",
        km_authorization_version=1,
    )
    perms = SimpleNamespace(zones=set(zones), external=False, zone=lambda z, data=True: True, source=lambda *a, **kw: True)
    return AccessContext(
        principal=p,
        verify_subject=lambda _p: True,
        resolve=lambda _p, k, r: ResourceGrant(k, r, "csit_internal", "DEV Test", True, True, True, "v1"),
        references=dict(references or {}),
        permissions=perms,
    )


class _StubCatalog:
    def __init__(self, docs, hits):
        self._docs = docs
        self._hits = hits

    def documents(self, zone_names):
        return list(self._docs)

    def search(self, query, zone_names, top_k=8, include_history=False, mode="hybrid", filters=None, documents=None, **kw):
        return list(self._hits)[:top_k]

    def search_diagnostics(self):
        return {"status": "matched" if self._hits else "no_match", "candidate_chunks": len(self._hits), "relevant_chunks": len(self._hits)}


class Stage3FinalConvergenceTests(unittest.TestCase):
    # --- 1. Routing ---
    def test_in_report_diagram_and_photo_routes_to_csit_not_lab(self):
        q = "請說明 XYZ9000 報告第 8 頁的測試架構圖與第 9 頁的 DUT 外觀圖片，並指出原圖頁碼定位。"
        intent = routing.product_evidence_intent(q, product_context=True)
        self.assertEqual(intent, "data")
        decision = routing.route(q, None, allowed_zone_ids={"csit", "lab", "equipment", "mobile"}, product_context=True)
        self.assertEqual([z["id"] for z in decision["zones"]], ["csit"])

    def test_genuine_lab_facility_and_live_equipment_still_redirect(self):
        q_lab = "請問 8F 5G 實驗室的環境建置與架構海報在哪裡？"
        d_lab = routing.route(q_lab, None, allowed_zone_ids={"csit", "lab", "equipment"}, product_context=False)
        self.assertEqual([z["id"] for z in d_lab["zones"]], ["lab"])

        q_eq = "目前 Anritsu 儀器誰在使用？"
        d_eq = routing.route(q_eq, None, allowed_zone_ids={"csit", "lab", "equipment"}, product_context=False)
        self.assertEqual([z["id"] for z in d_eq["zones"]], ["equipment"])

    def test_agent_with_real_permissions_stays_in_current_zone_for_authorized_report_and_blocks_unauthorized(self):
        doc_id = "11111111-2222-4333-8444-555555555555"
        src = {"document_id": doc_id, "version": 1, "source_type": "TestReport", "source_entity_id": None}
        refs = {(f"km_csit_docs:{doc_id}:1", f"{doc_id}:1"): ResourceRef(doc_id, 1, "TestReport")}
        docs = [{"title": "SIT-TR-XYZ9000-V1.pdf", "original_file_name": "SIT-TR-XYZ9000-V1.pdf", "revision_id": f"{doc_id}:1", "_source_key": f"km_csit_docs:{doc_id}:1", "publisher": "CSIT", "analysis_eligible": True}]
        hits = [{
            "score": 0.9,
            "doc": docs[0],
            "chunk": {"chunk_index": 8, "location_label": "第 8、9 頁", "content": "第 8 頁測試架構圖：Control PC 連接 DUT。第 9 頁 DUT 外觀圖片 Front 與 Back。"},
        }]
        llm_calls = []

        def fake_complete(messages):
            llm_calls.append(messages)
            return "第 8 頁為測試架構圖（Control PC 連接 DUT），第 9 頁為 DUT 外觀圖片 Front 與 Back。[S1]"

        agent = ZoneAgent(_StubCatalog(docs, hits), fake_complete)
        with knowledge_scope(_access_with_perms(references=refs)):
            res = agent.answer(
                task_id="t-route-ok",
                zone_label="產品驗證專區",
                zone_names=["產品驗證專區"],
                question="請說明 XYZ9000 報告第 8 頁的測試架構圖與第 9 頁的 DUT 外觀圖片，並指出原圖頁碼定位。",
                history=[],
                owner={"user_id": "u1"},
                file_records={},
                emit=lambda _: None,
            )
        self.assertNotEqual(res["stop_reason"], "zone_guidance")
        self.assertEqual(len(llm_calls), 1)
        self.assertIn("第 8 頁", res["answer_main"])

        # Negative: genuine lab setup question with NO matching authorized doc in csit still redirects to lab
        with knowledge_scope(_access_with_perms(references=refs)):
            res_lab = agent.answer(
                task_id="t-route-lab",
                zone_label="產品驗證專區",
                zone_names=["產品驗證專區"],
                question="8F 5G 實驗室建置架構海報在哪裡？",
                history=[],
                owner={"user_id": "u1"},
                file_records={},
                emit=lambda _: None,
            )
        self.assertEqual(res_lab["stop_reason"], "zone_guidance")
        self.assertEqual(res_lab["navigation"]["zone_ids"], ["lab"])

    # --- 2. Structured exact-query fast path ---
    def test_structured_table_fastpath_exact_values_and_missing_marker_zero_llm(self):
        doc_id = "22222222-2222-4222-8222-222222222222"
        src = {"document_id": doc_id, "version": 1, "source_type": "VerificationApplicationAttachment", "source_entity_id": None}
        content = "US test#sub1\nUnit：Mbps\nBW | Channel | TX | RX\n4M | 8 | 4.71 | 5.55\n4M | 116 | - | -"
        se = [
            {"status": "resolved", "metric": "TCP / TX", "value": "4.71", "raw_value": "4.71", "unit": "Mbps",
             "conditions": {"bandwidth": ["4M"], "channel": ["8"], "test_configuration": ["TX", "attenuation:60dB"], "evidence_quotes": [{"origin": "subtable_meta", "quote": "衰減: 60dB"}]},
             "source_cell": {"sheet": "US test", "row": 6, "header_path": ["TCP", "TX"], "cell": {"cell": "C6"}, "quote": "4.71", "start": content.index("4.71"), "end": content.index("4.71") + 4},
             "source_version": src},
            {"status": "resolved", "metric": "TCP / RX", "value": "5.55", "raw_value": "5.55", "unit": "Mbps",
             "conditions": {"bandwidth": ["4M"], "channel": ["8"], "test_configuration": ["RX", "attenuation:60dB"], "evidence_quotes": [{"origin": "subtable_meta", "quote": "衰減: 60dB"}]},
             "source_cell": {"sheet": "US test", "row": 6, "header_path": ["TCP", "RX"], "cell": {"cell": "D6"}, "quote": "5.55", "start": content.index("5.55"), "end": content.index("5.55") + 4},
             "source_version": src},
            {"status": "unresolved", "unresolved_reason": "missing_or_unmeasured_marker", "metric": "TCP / TX", "value": None, "raw_value": "-", "unit": None,
             "conditions": {"bandwidth": ["4M"], "channel": ["116"], "test_configuration": ["TX", "attenuation:60dB"], "evidence_quotes": [{"origin": "subtable_meta", "quote": "衰減: 60dB"}]},
             "source_cell": {"sheet": "US test", "row": 11, "header_path": ["TCP", "TX"], "cell": {"cell": "C11"}, "quote": "-", "start": content.index("-"), "end": content.index("-") + 1},
             "source_version": src},
            {"status": "unresolved", "unresolved_reason": "missing_or_unmeasured_marker", "metric": "TCP / RX", "value": None, "raw_value": "-", "unit": None,
             "conditions": {"bandwidth": ["4M"], "channel": ["116"], "test_configuration": ["RX", "attenuation:60dB"], "evidence_quotes": [{"origin": "subtable_meta", "quote": "衰減: 60dB"}]},
             "source_cell": {"sheet": "US test", "row": 11, "header_path": ["TCP", "RX"], "cell": {"cell": "D11"}, "quote": "-", "start": content.rindex("-"), "end": content.rindex("-") + 1},
             "source_version": src},
        ]
        passages = [{
            "source": "SUBGHZ-DEV1.xlsx", "original_file_name": "SUBGHZ-DEV1.xlsx", "revision_id": f"{doc_id}:1",
            "location_label": "第 1 段", "evidence_kind": "document_fact", "analysis_eligible": True,
            "source_reference": src, "content": content,
            "_document_intelligence": _compiled_se_annotation(content, src, se),
        }]
        plan = {"strategy": "enterprise_knowledge", "general_only": False, "denied": False, "direct": False, "requires_product_report": False}
        fp = try_structured_fastpath("SUBGHZ-DEV1 在 US test 60dB 4M 條件下，各 Channel 的 TX 與 RX Throughput 是多少？哪些 Channel 未量測？", passages, plan, allow_stage3d_trial=True)
        self.assertIsNotNone(fp)
        self.assertEqual(fp["method"], "stage3b_structured_fastpath")
        self.assertIn("4.71 Mbps", fp["answer_main"])
        self.assertIn("5.55 Mbps", fp["answer_main"])
        self.assertIn("Channel 116", fp["answer_main"])
        self.assertIn("未量測", fp["answer_main"])
        self.assertNotIn("= 0 Mbps", fp["answer_main"])
        # Must pass strict unchanged citation_check!
        checked = citation_check(fp["answer_main"], passages)
        self.assertEqual(checked["status"], "source_referenced", checked["flagged"])

        # Negative: open comparison question MUST NOT use fast path
        fp_cmp = try_structured_fastpath("請比較 US test 與 JP test 哪一個表現較佳並提出改善建議？", passages, plan, allow_stage3d_trial=True)
        self.assertIsNone(fp_cmp)

        # Negative: tampered chunk_digest MUST fall back safely (returns None)
        tampered = [{**passages[0], "content": content + " tampered"}]
        self.assertIsNone(try_structured_fastpath("US test 60dB 4M TX RX", tampered, plan, allow_stage3d_trial=True))

    # --- 3. Split pipe-table stitching (Q2) & summary contradiction audit (Q1) ---
    def test_split_pipe_table_stitching_and_fail_filter_no_band_misread(self):
        doc_id = "33333333-3333-4333-8333-333333333333"
        src = {"document_id": doc_id, "version": 1, "source_type": "TestReport", "source_entity_id": None}
        p1 = {
            "source": "NR-DEV.pdf", "original_file_name": "NR-DEV.pdf", "revision_id": f"{doc_id}:1", "_source_key": f"k:{doc_id}",
            "chunk_index": 40, "location_label": "第 17 頁", "evidence_kind": "document_fact", "analysis_eligible": True, "source_reference": src,
            "compiled_summary": "NR Total MAC 摘要要點",
            "content": (
                "page-17-table-1\n"
                "Band and Bandwidth (MHz) | NR Total MAC (Mbps) | NR Total MAC (Mbps) | Baseline (Mbps) : 90% of Theoretical MAC | IP Throughput Measurement (Mbps) | Result\n"
                "Band and Bandwidth (MHz) | Theoretical* | Measured | Baseline (Mbps) : 90% of Theoretical MAC | IP Throughput Measurement (Mbps) | Result\n"
                "n38A 20MHz | 160 | 155 | 144.0 | 145 | Pass\n"
                "n40A 20MHz | 164 | 155 |"
            ),
        }
        p2 = {
            "source": "NR-DEV.pdf", "original_file_name": "NR-DEV.pdf", "revision_id": f"{doc_id}:1", "_source_key": f"k:{doc_id}",
            "chunk_index": 41, "location_label": "第 17、18 頁", "evidence_kind": "document_fact", "analysis_eligible": True, "source_reference": src,
            "content": (
                "147.6 | 145 | Fail\n"
                "n41A 20MHz | 167 | 155 | 150.3 | 145 | Fail\n"
                "n48A 20MHz | 160 | 155 | 144.0 | 145 | Pass\n"
                "n77A 20MHz | 167 | 154 | 150.3 | 145 | Fail"
            ),
        }
        # Deliberately pass p2 before p1 to prove chunk_index ordering stitches reliably!
        passages = [p2, p1]
        tables = stitch_adjacent_pipe_tables(passages)
        self.assertEqual(len(tables), 1)
        bands = [r["cells"][0] for r in tables[0]["data_rows"]]
        self.assertEqual(bands, ["n38A 20MHz", "n40A 20MHz", "n41A 20MHz", "n48A 20MHz", "n77A 20MHz"])

        plan = {"strategy": "enterprise_knowledge", "general_only": False, "denied": False, "direct": False, "requires_product_report": False}
        fp = try_structured_fastpath("NR SA Downstream 哪些頻段 Fail？請列出 Baseline 與實測 IP Throughput 及單位。", passages, plan)
        self.assertIsNotNone(fp)
        self.assertEqual(fp["method"], "stage3b_split_table_filter_fastpath")
        self.assertIn("n40A 20MHz", fp["answer_main"])
        self.assertIn("147.6 Mbps", fp["answer_main"])
        self.assertIn("n41A 20MHz", fp["answer_main"])
        self.assertIn("n77A 20MHz", fp["answer_main"])
        self.assertNotIn("n38A 20MHz", fp["answer_main"])
        checked = citation_check(fp["answer_main"], passages)
        self.assertEqual(checked["status"], "source_referenced", checked["flagged"])

    def test_report_summary_contradiction_detector_positive_and_negative(self):
        doc_id = "44444444-4444-4444-8444-444444444444"
        src = {"document_id": doc_id, "version": 1, "source_type": "TestReport", "source_entity_id": None}
        p_meta = {
            "source": "REP-V12.pdf", "original_file_name": "REP-V12.pdf", "revision_id": f"{doc_id}:1", "_source_key": f"k:{doc_id}",
            "chunk_index": 4, "location_label": "第 4 頁", "evidence_kind": "document_fact", "analysis_eligible": True, "source_reference": src,
            "content": "1.2 Result\n\n Report Version  Date  Author  Subject  Judgement\n\n  1.2  2024/7/30  Sandra  Change FW Version  Fail\n",
        }
        p_sum = {
            "source": "REP-V12.pdf", "original_file_name": "REP-V12.pdf", "revision_id": f"{doc_id}:1", "_source_key": f"k:{doc_id}",
            "chunk_index": 36, "location_label": "第 10 頁", "evidence_kind": "document_fact", "analysis_eligible": True, "source_reference": src,
            "content": (
                "page-10-table-2\n"
                "Category | Estimated Executed Test Cases | Actual Executed Test Cases | Executed Test Cases Passed | Executed Test Cases Failed | Labor Hour | Completion % | Cases Passed/Executed Rate\n"
                "TS#1 | 1 | 1 | 0 | 1 | 40 | 100% | 0%\n"
                "TS#2 | 1 | 1 | 0 | 1 | 40 | 100% | 0%\n"
                "TS Total | 2 | 2 | 0 | 0 | 40 | 100% | 0%\n"
            ),
        }
        disc = detect_table_summary_discrepancies([p_meta, p_sum])
        cols = {d["column"] for d in disc}
        self.assertIn("Executed Test Cases Failed", cols)
        self.assertIn("Labor Hour", cols)
        self.assertNotIn("Completion %", cols)
        self.assertNotIn("Actual Executed Test Cases", cols)

        plan = {"strategy": "enterprise_knowledge", "general_only": False, "denied": False, "direct": False, "requires_product_report": False}
        fp = try_structured_fastpath("這份報告的最新版本、日期、整體測試結果是什麼？第 10 頁彙總與細項是否有任何不一致之處？", [p_meta, p_sum], plan)
        self.assertIsNotNone(fp)
        self.assertIn("1.2", fp["answer_main"])
        self.assertIn("2024/7/30", fp["answer_main"])
        self.assertIn("Executed Test Cases Failed", fp["answer_main"])
        self.assertIn("TS Total", fp["answer_main"])
        checked = citation_check(fp["answer_main"], [p_meta, p_sum])
        self.assertEqual(checked["status"], "source_referenced", checked["flagged"])

        # Negative: consistent summary table yields ZERO discrepancies
        p_ok = {
            **p_sum,
            "content": (
                "page-10-table-2\n"
                "Category | Executed Test Cases Failed | Labor Hour | Completion %\n"
                "TS#1 | 1 | 40 | 100%\n"
                "TS#2 | 1 | 40 | 100%\n"
                "TS Total | 2 | 80 | 100%\n"
            ),
        }
        self.assertEqual(detect_table_summary_discrepancies([p_ok]), [])


if __name__ == "__main__":
    unittest.main()
