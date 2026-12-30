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

    # ── 5. Multimodal closeout: hex asset IDs, orphan headings, over-pruning & page binding ──

    def test_citation_check_accepts_verified_image_id_and_rejects_fabricated_id(self):
        from src.zone_pages.agent import citation_check

        passage = {
            "source": "SYNTH-MM-Report.pdf",
            "revision_id": "mm-doc:v1",
            "location_label": "第 8 頁",
            "publisher": "測試報告（CSIT）",
            "analysis_eligible": True,
            "evidence_kind": "document_fact",
            "source_reference": {"document_id": "mm-doc", "version": 1, "source_type": "TestReport"},
            "content": "### PDF 第 8 頁圖片（p8-7d2aca11f8fbc3e0｜architecture_diagram）\nControl PC 與 DUT 透過無線鏈路連接。",
        }
        good = "第 8 頁測試架構圖（p8-7d2aca11f8fbc3e0）顯示 Control PC 與 DUT 連接。[S1]"
        rep_good = citation_check(good, [passage])
        self.assertEqual(rep_good["status"], "source_referenced", rep_good["flagged"])
        self.assertEqual(rep_good["flagged"], [])

        # Fabricated image ID absent from source must still be flagged as value_not_found
        bad = "第 8 頁測試架構圖（p8-9a99999999999999）顯示 Control PC 與 DUT 連接。[S1]"
        rep_bad = citation_check(bad, [passage])
        self.assertEqual(rep_bad["status"], "insufficient")
        self.assertTrue(any(f["kind"] == "value_not_found" for f in rep_bad["flagged"]), rep_bad["flagged"])

    def test_prune_strips_orphan_headings_and_refuses_destructive_section_gutting(self):
        from src.zone_pages.agent import ZoneAgent
        from src.web_api.openai_compatible_client import RagBudget

        passage = {
            "source": "SYNTH-MM-Report.pdf",
            "revision_id": "mm-doc:v1",
            "location_label": "第 8、9 頁",
            "publisher": "測試報告（CSIT）",
            "analysis_eligible": True,
            "evidence_kind": "document_fact",
            "source_reference": {"document_id": "mm-doc", "version": 1, "source_type": "TestReport"},
            "content": (
                "### PDF 第 8 頁圖片（p8-7d2aca11f8fbc3e0｜architecture_diagram）\n"
                "Figure 1 shows Control PC, Amarisoft, DUT, Client PC connected via Ethernet and LTE links. "
                "Figure 2 uses SA wireless link.\n"
                "### PDF 第 9 頁圖片（p9-c8fe728a6f649b02｜generic_figure）\n"
                "Front and Back photos of white cylindrical camera in blue foam chamber."
            ),
        }
        # Replay the exact failure pattern: 4 of 8 claims missing [S1], including both bullets under 原圖頁碼定位：
        raw_draft = (
            "報告第 8 頁的測試架構圖展示了 LTE 與 NR_SA 測試環境 [S1]。"
            "圖 1 包含 Control PC、Amarisoft 基站、DUT 與 Client PC，透過 Ethernet 與無線鏈路連接。"
            "圖 2 將無線鏈路改為 SA 模式 [S1]。\n\n"
            "報告第 9 頁的 DUT 外觀圖片包含 Front 與 Back 兩張照片 [S1]。"
            "外觀為白色圓柱形裝置並附有多個天線。"
            "背景為藍色泡棉測試室 [S1]。\n\n"
            "原圖頁碼定位：\n"
            "- 第 8 頁的測試架構圖：p8-7d2aca11f8fbc3e0\n"
            "- 第 9 頁的 DUT 外觀圖片：p9-c8fe728a6f649b02"
        )
        repaired_reply = (
            "報告第 8 頁的測試架構圖展示了 LTE 與 NR_SA 測試環境 [S1]。"
            "圖 1 包含 Control PC、Amarisoft 基站、DUT 與 Client PC，透過 Ethernet 與無線鏈路連接 [S1]。"
            "圖 2 將無線鏈路改為 SA 模式 [S1]。\n\n"
            "報告第 9 頁的 DUT 外觀圖片包含 Front 與 Back 兩張照片 [S1]。"
            "外觀為白色圓柱形裝置並附有多個天線 [S1]。"
            "背景為藍色泡棉測試室 [S1]。\n\n"
            "原圖頁碼定位：\n"
            "- 第 8 頁測試架構圖：p8-7d2aca11f8fbc3e0 [S1]\n"
            "- 第 9 頁 DUT 外觀圖片：p9-c8fe728a6f649b02 [S1]"
        )
        from src.knowledge_access import AccessContext, Principal, knowledge_scope
        calls = []
        agent = ZoneAgent(None, lambda msgs: (calls.append(msgs) or repaired_reply))
        budget = RagBudget()
        access = AccessContext(
            principal=Principal(
                issuer="https://identity.example.test/",
                subject="u-mm-test",
                account="u-mm-test",
                department="DEV Test",
                roles=frozenset({"CsitStaff"}),
                security_version=1,
                authorization_version=1,
                km_role="User",
                km_authorization_version=1,
            ),
            verify_subject=lambda _p: True,
            resolve=lambda _p, _k, _r: None,
            references={},
            permissions=None,
        )
        with knowledge_scope(access):
            out, diag = agent._repair_citations(raw_draft, [passage], [], budget)
        # Must NOT silently gut 4 segments and leave an empty "原圖頁碼定位：" heading
        self.assertNotEqual(diag["status"], "filtered_uncited_prose")
        self.assertEqual(len(calls), 1)
        self.assertIn("Control PC", out)
        self.assertIn("白色圓柱形", out)
        self.assertIn("p8-7d2aca11f8fbc3e0", out)
        self.assertIn("p9-c8fe728a6f649b02", out)

        # Single stray uncited bullet under a heading: orphan heading must be stripped cleanly
        minor_draft = "報告第 8 頁顯示 Control PC 與 DUT 連接 [S1]。\n\n額外補充：\n這是一句未附來源的補充。"
        with knowledge_scope(access):
            out2, diag2 = agent._repair_citations(minor_draft, [passage], [], RagBudget())
        self.assertEqual(diag2["status"], "filtered_uncited_prose")
        self.assertNotIn("額外補充：", out2)
        self.assertIn("Control PC", out2)

    def test_multimodal_page_binding_filters_unasked_pages_and_enriches_labels(self):
        from hashlib import sha256
        from src.zone_pages.facts import multimodal_evidence_records
        from src.zone_pages.stage3d import build_stage3d_bundle
        from src.zone_pages.agent import citation_check

        sr = {"document_id": "synth-mm-1", "version": 1, "source_type": "TestReport"}
        p_carrier_text = "Page: 8/18\n### PDF 第 9 頁圖片（p9-aaaa1111bbbb2222｜generic_figure）\nFront Back"
        di = {
            "chunk_start": 0,
            "observations": [{"evidence": {"quote": p_carrier_text.splitlines()[0], "location": {"page": 8}}}],
            "relations": [],
            "compiled": {
                "processing_version": "km-compile-1",
                "generated_at": "2026-12-30T00:00:00Z",
                "chunk_digest": sha256(p_carrier_text.encode()).hexdigest(),
                "multimodal_schema": "km-multimodal-1",
                "source": sr,
                "source_dependencies": [sr],
            },
            "multimodal": {
                "version": "km-multimodal-1",
                "items": [
                    {
                        "image_id": "p8-1111aaaa2222bbbb",
                        "page": 8,
                        "image_category": "architecture_diagram",
                        "evidence_type": "vision_description",
                        "verification_status": "vision_unverified",
                        "formal_measurement_eligible": False,
                        "pass_fail_eligible": False,
                        "visual_description": "Two block diagrams for LTE and NR_SA showing Control PC, Amarsiroft, DUT, Client PC connected via Ethernet and wireless links.",
                        "recognized_labels": ["CONFIDENTIAL", "2.5 Test Environment", "Control PC", "DUT", "Client PC", "Ethernet", "Figure 1. LTE Test"],
                        "ocr_text": "2.5 Test Environment\nControl PC Amarisoft DUT Client PC\nPage: 8/18",
                        "asset_locator": {"kind": "pdf_page_snapshot", "page": 8, "asset_ref": "asset://pdf/x/page-008.png"},
                        "source_version": sr,
                    },
                    {
                        "image_id": "p9-aaaa1111bbbb2222",
                        "page": 9,
                        "image_category": "generic_figure",
                        "evidence_type": "vision_description",
                        "verification_status": "vision_unverified",
                        "formal_measurement_eligible": False,
                        "pass_fail_eligible": False,
                        "visual_description": "Two photos labeled Front and Back of a white cylindrical device with multiple antennas in a blue foam chamber.",
                        "recognized_labels": ["CONFIDENTIAL", "2.6 Picture of DUT", "Front", "Back"],
                        "ocr_text": "2.6 Picture of DUT\nFront Back\nPage: 9/18",
                        "asset_locator": {"kind": "pdf_page_snapshot", "page": 9, "asset_ref": "asset://pdf/x/page-009.png"},
                        "source_version": sr,
                    },
                    {
                        "image_id": "p11-cccc3333dddd4444",
                        "page": 11,
                        "image_category": "scanned_text_table",
                        "evidence_type": "vision_description",
                        "verification_status": "vision_unverified",
                        "formal_measurement_eligible": False,
                        "pass_fail_eligible": False,
                        "visual_description": "Firmware Bug History bar chart.",
                        "recognized_labels": ["3.3 Firmware Bug History"],
                        "ocr_text": "3.3 Firmware Bug History",
                        "asset_locator": {"kind": "pdf_page_snapshot", "page": 11, "asset_ref": "asset://pdf/x/page-011.png"},
                        "source_version": sr,
                    },
                ],
            },
        }
        p1_carrier = {
            "source": "SYNTH-MM.pdf", "revision_id": "synth-mm-1:v1", "location_label": "第 8、9、11 頁",
            "location": {"pages": [8, 9, 11]}, "publisher": "測試報告（CSIT）", "analysis_eligible": True,
            "evidence_kind": "document_fact", "source_reference": sr, "content": p_carrier_text, "document_intelligence": di,
        }
        p2_page9 = {
            "source": "SYNTH-MM.pdf", "revision_id": "synth-mm-1:v1", "location_label": "第 9 頁",
            "location": {"pages": [9]}, "publisher": "測試報告（CSIT）", "analysis_eligible": True,
            "evidence_kind": "document_fact", "source_reference": sr, "content": "## PDF 頁面 9\n2.6 Picture of DUT\nFront Back",
        }
        p3_page8 = {
            "source": "SYNTH-MM.pdf", "revision_id": "synth-mm-1:v1", "location_label": "第 8 頁",
            "location": {"pages": [8]}, "publisher": "測試報告（CSIT）", "analysis_eligible": True,
            "evidence_kind": "document_fact", "source_reference": sr, "content": "Two block diagrams for LTE and NR_SA showing Control PC, Amarisoft, DUT, Client PC.",
        }
        passages = [p1_carrier, p2_page9, p3_page8]
        recs = multimodal_evidence_records(passages, allow_stage3d_trial=True)
        by_page = {r["page"]: r for r in recs}
        self.assertEqual(by_page[8]["passage_index"], 2)  # bound to S3 (第 8 頁)
        self.assertEqual(by_page[9]["passage_index"], 1)  # bound to S2 (第 9 頁)
        self.assertIn("?page=8", by_page[8]["original_viewer_anchor"]["viewer_url"])
        self.assertIn("?page=9", by_page[9]["original_viewer_anchor"]["viewer_url"])

        bundle = build_stage3d_bundle(
            question="請說明報告第 8 頁測試架構圖與第 9 頁 DUT 外觀圖片，並指出原圖頁碼定位。",
            passages=passages,
            activation={"active": True, "use_multimodal": True},
            mode_label="controlled_trial_subject",
        )
        ctx = bundle["context_block"]
        self.assertIn("[S3] 第 8 頁／p8-1111aaaa2222bbbb", ctx)
        self.assertIn("[S2] 第 9 頁／p9-aaaa1111bbbb2222", ctx)
        self.assertNotIn("p11-cccc3333dddd4444", ctx)  # unasked page 11 filtered out
        self.assertNotIn("CONFIDENTIAL", ctx)          # boilerplate stripped
        self.assertIn("Amarisoft", ctx)                # OCR spelling surfaced
        self.assertIn("2.5 Test Environment", ctx)

        # Grounding validates citations against both S3 (page 8) and S2 (page 9)
        ans = (
            "第 8 頁（p8-1111aaaa2222bbbb）顯示 Control PC、Amarisoft、DUT 與 Client PC 透過 Ethernet 與無線鏈路連接 [S3]。\n"
            "第 9 頁（p9-aaaa1111bbbb2222）顯示 Front 與 Back 兩張照片，為白色圓柱形裝置並附有多個天線 [S2]。"
        )
        chk = citation_check(ans, passages)
        self.assertEqual(chk["status"], "source_referenced", chk["flagged"])

    def test_zone_document_chunks_page_filter_positive_and_negative(self):
        import asyncio
        from unittest.mock import patch
        from src.web_api import zone_routes

        fake_rows = [
            {"chunk_index": 0, "location_label": "第 1 頁", "location": {"pages": [1]}, "content": "Cover Page : 1 / 18"},
            {"chunk_index": 11, "location_label": "第 8 頁", "location": {"pages": [8]}, "content": "## PDF 頁面 8\n2.5 Test Environment"},
            {"chunk_index": 12, "location_label": "第 9 頁", "location": {"pages": [9]}, "content": "## PDF 頁面 9\n2.6 Picture of DUT"},
        ]

        class _FakeCat:
            def chunks(self, doc, count=8, bounded=False):
                return fake_rows[:count], len(fake_rows)

        with (
            patch.object(zone_routes, "_identity", return_value={"user_id": "u1"}),
            patch.object(zone_routes, "_zone", return_value=("csit", "產品驗證專區", ["產品驗證專區"])),
            patch.object(zone_routes, "_doc", return_value={"revision_id": "synth:v1"}),
            patch.object(zone_routes, "_catalog", return_value=_FakeCat()),
        ):
            res8 = asyncio.run(zone_routes.zone_document_chunks("csit", "synth:v1", None, count=8, figures="", page=8))
            self.assertTrue(res8["page_matched"])
            self.assertEqual(res8["page"], 8)
            self.assertEqual([c["chunk_index"] for c in res8["chunks"]], [11])

            res99 = asyncio.run(zone_routes.zone_document_chunks("csit", rev_id := "synth:v1", None, count=8, figures="", page=99))
            self.assertFalse(res99["page_matched"])
            self.assertEqual(res99["chunks"], [])

    def test_grounding_page_headings_and_bullet_trailing_citation_strict_values(self):
        from src.zone_pages.agent import citation_check

        passage = {
            "source": "SYNTH-MM-Report.pdf",
            "revision_id": "mm-doc:v1",
            "location_label": "第 8 頁",
            "publisher": "測試報告（CSIT）",
            "analysis_eligible": True,
            "evidence_kind": "document_fact",
            "source_reference": {"document_id": "mm-doc", "version": 1, "source_type": "TestReport"},
            "content": "Page: 8/18\nFigure 1 shows Control PC, Amarisoft, DUT, Client PC connected via Ethernet and LTE links. Figure 2 uses SA link.",
        }
        good = (
            "### 第 8 頁的測試架構圖\n"
            "- **視覺描述**：第 8 頁包含兩個方塊圖。圖 1 顯示 Control PC、Amarisoft、DUT 與 Client PC 透過 Ethernet 與 LTE 連接。圖 2 改用 SA 無線鏈路 [S1]。"
        )
        rep_good = citation_check(good, [passage])
        self.assertEqual(rep_good["status"], "source_referenced", rep_good["flagged"])
        self.assertEqual(rep_good["flagged"], [])

        # Negative 1: fabricated value inside a bullet ending in [S1] MUST still fail value_not_found
        bad_val = (
            "### 第 8 頁的測試架構圖\n"
            "- **視覺描述**：第 8 頁實測達 999 Mbps。圖 1 顯示 Control PC 與 DUT 連接 [S1]。"
        )
        rep_bad_val = citation_check(bad_val, [passage])
        self.assertEqual(rep_bad_val["status"], "insufficient")
        self.assertTrue(any(f["kind"] == "value_not_found" and "999" in str(f.get("value")) for f in rep_bad_val["flagged"]))

        # Negative 2: assertive heading with measurement MUST still be flagged
        bad_hdr = "### 第 8 頁實測達 999 Mbps\n- Control PC 與 DUT 連接 [S1]。"
        rep_bad_hdr = citation_check(bad_hdr, [passage])
        self.assertEqual(rep_bad_hdr["status"], "insufficient")

        # Negative 3: plain non-bullet paragraph with uncited leading sentence MUST still be flagged no_source
        bad_para = "未附來源的前導句。圖 1 顯示 Control PC 與 DUT 連接 [S1]。"
        rep_bad_para = citation_check(bad_para, [passage])
        self.assertEqual(rep_bad_para["status"], "insufficient")
        self.assertTrue(any(f["kind"] == "no_source" for f in rep_bad_para["flagged"]))


if __name__ == "__main__":
    unittest.main()
