"""Stage 3D Deep Engineering Analysis integration tests (flag OFF/ON, trial allowlist, adaptive RAG, 4-store, negative security)."""
from __future__ import annotations

import hashlib
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.csit_access import ResourceRef
from src.document_intelligence import compiled_multimodal_evidence, compiled_structured_evidence
from src.document_tables import STRUCTURED_RAG_VERSION
from src.knowledge_access import AccessContext, AccessDenied, Principal, ResourceGrant, knowledge_scope
from src.multimodal_evidence import STAGE3C_MULTIMODAL_VERSION
from src.zone_pages.agent import ZoneAgent
from src.zone_pages.facts import compare_passage_evidence, multimodal_evidence_records, structured_evidence_records
from src.zone_pages.stage3d import (
    STAGE3D_VERSION,
    build_stage3d_bundle,
    query_timescale_engineering_trends,
    rerank_engineering_passages,
    should_activate_stage3d,
    stage3d_enabled_for_access,
    stage3d_global_enabled,
    stage3d_trial_subjects,
)


def _principal(subject: str = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", dept: str = "DEV Test", role: str = "Admin") -> Principal:
    return Principal(
        issuer="https://identity.example.test/",
        subject=subject,
        account="admin",
        department=dept,
        roles=frozenset({"Admin", "CsitStaff"}),
        security_version=2,
        authorization_version=2,
        km_role=role,
        km_authorization_version=1,
    )


def _make_access(subject: str = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", allowed_keys: set[str] | None = None, references: dict | None = None) -> AccessContext:
    p = _principal(subject=subject)

    def resolve(principal: Principal, source_key: str, revision: str) -> ResourceGrant:
        if allowed_keys is not None and source_key not in allowed_keys:
            raise AccessDenied("KM_SOURCE_ACCESS_DENIED")
        return ResourceGrant(
            source_key=source_key,
            revision=revision,
            scope="csit_internal",
            department="DEV Test",
            source_allows=True,
            active=True,
            current=True,
            policy_version="policy-v1",
        )

    return AccessContext(
        principal=p,
        verify_subject=lambda _p: True,
        resolve=resolve,
        references=dict(references or {}),
        permissions=None,
    )


def _compiled_annotation(content: str, source: dict, *, structured_items: list[dict] | None = None, multimodal_items: list[dict] | None = None) -> dict:
    digest = hashlib.sha256(content.encode()).hexdigest()
    ann: dict = {
        "chunk_start": 0,
        "observations": [{"evidence": {"quote": content.splitlines()[0], "location": {"page": 1}}}],
        "compiled": {
            "processing_version": "km-compile-1",
            "generated_at": "2026-12-29T00:00:00Z",
            "source": source,
            "source_dependencies": [source],
            "chunk_digest": digest,
        },
    }
    if structured_items is not None:
        ann["compiled"]["structured_schema"] = STRUCTURED_RAG_VERSION
        ann["engineering_tables"] = {"structured_evidence": structured_items}
    if multimodal_items is not None:
        ann["compiled"]["multimodal_schema"] = STAGE3C_MULTIMODAL_VERSION
        ann["multimodal"] = {"version": STAGE3C_MULTIMODAL_VERSION, "items": multimodal_items}
    return ann


class _FakeCatalog:
    def __init__(self, hits: list[dict]):
        self._hits = hits

    def search(self, query, zone_names, top_k=6, include_history=False, mode="hybrid", documents=None, **kw):
        return list(self._hits[:top_k])

    def search_diagnostics(self):
        return {"status": "matched", "candidate_chunks": len(self._hits)}


class Stage3DEngineeringAnalysisTests(unittest.TestCase):
    def test_stage3d_flag_default_off_and_server_side_trial_allowlist(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("KM_STAGE3D_ENGINEERING_ANALYSIS", None)
            os.environ.pop("KM_STAGE3D_TRIAL_SUBJECTS", None)
            self.assertFalse(stage3d_global_enabled())
            self.assertEqual(stage3d_trial_subjects(), frozenset())

            owner_ctx = _make_access("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")
            other_ctx = _make_access("11111111-2222-4333-8444-555555555555")
            self.assertEqual(stage3d_enabled_for_access(owner_ctx), (False, "disabled"))

            os.environ["KM_STAGE3D_TRIAL_SUBJECTS"] = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
            self.assertEqual(stage3d_enabled_for_access(owner_ctx), (True, "controlled_trial_subject"))
            self.assertEqual(stage3d_enabled_for_access(other_ctx), (False, "disabled"))
            self.assertEqual(stage3d_enabled_for_access(None), (False, "disabled"))

            os.environ["KM_STAGE3D_ENGINEERING_ANALYSIS"] = "1"
            self.assertEqual(stage3d_enabled_for_access(other_ctx), (True, "global"))

    def test_adaptive_trigger_never_activates_on_general_knowledge_or_simple_lookup(self):
        general_plan = {"general_only": True, "strategy": "public_technical", "numeric": False, "graph": False}
        act = should_activate_stage3d(
            general_plan,
            {"mode": "explanation"},
            "請說明 EN-DC 與 5G SA 的差異，不需查企業文件",
            [],
            has_graph=True,
            has_timescale=True,
        )
        self.assertFalse(act["active"])

        simple_plan = {"general_only": False, "strategy": "enterprise_knowledge", "numeric": False, "graph": False}
        act2 = should_activate_stage3d(
            simple_plan,
            {"mode": "explanation"},
            "請問專區裡有哪些操作說明？",
            [{"content": "操作說明摘要"}],
            has_graph=True,
            has_timescale=True,
        )
        self.assertFalse(act2["active"])

        eng_plan = {"general_only": False, "strategy": "enterprise_knowledge", "numeric": True, "graph": False}
        act3 = should_activate_stage3d(
            eng_plan,
            {"mode": "analysis"},
            "請比較 DEV-A100 與 DEV-B200 吞吐量差異、跨產品趨勢與關聯根因，並確認 RvR 曲線圖",
            [{"content": "DEV-A100 Throughput 850 Mbps"}],
            has_graph=True,
            has_timescale=True,
        )
        self.assertTrue(act3["active"])
        self.assertTrue(act3["use_structured"])
        self.assertTrue(act3["use_multimodal"])
        self.assertTrue(act3["use_graph"])
        self.assertTrue(act3["use_timescale"])

    def test_deterministic_rerank_preserves_db_and_boosts_matching_structured_evidence(self):
        passages = [
            {"evidence_kind": "database_calculation", "source": "db", "content": "db stats"},
            {"evidence_kind": "document_fact", "source": "misc.pdf", "content": "general introduction"},
            {"evidence_kind": "document_fact", "source": "other.pdf", "content": "unrelated overview"},
            {
                "evidence_kind": "document_fact",
                "source": "DEV-B200_report.pdf",
                "content": "DEV-B200 5GHz Throughput 920 Mbps",
                "_document_intelligence": {"engineering_tables": {"structured_evidence": [{"status": "resolved"}]}},
            },
        ]
        ordered, changed = rerank_engineering_passages("比較 DEV-B200 5GHz Throughput", passages)
        self.assertEqual(ordered[0]["evidence_kind"], "database_calculation")
        self.assertEqual(ordered[1]["source"], "DEV-B200_report.pdf")
        self.assertTrue(changed)

    def test_stage3d_trial_reads_validated_3b_3c_with_global_flags_off_and_rejects_tampered(self):
        with patch.dict(os.environ, {"KM_STAGE3B_STRUCTURED_RAG": "0", "KM_STAGE3C_MULTIMODAL_RAG": "0"}):
            doc_a = "11111111-1111-4111-8111-111111111111"
            doc_b = "22222222-2222-4222-8222-222222222222"
            src_a = {"document_id": doc_a, "version": 1, "source_type": "DocumentLibraryFile", "source_entity_id": None}
            src_b = {"document_id": doc_b, "version": 1, "source_type": "DocumentLibraryFile", "source_entity_id": None}
            refs = {
                (f"{doc_a}:v1", "rev-a"): ResourceRef(doc_a, 1, "DocumentLibraryFile"),
                (f"{doc_b}:v1", "rev-b"): ResourceRef(doc_b, 1, "DocumentLibraryFile"),
            }
            text_a = "DEV-A100 Throughput: 850 Mbps (5GHz, 80MHz, 25C)"
            text_b = "DEV-B200 Throughput: 920 Mbps (5GHz, 80MHz, 25C)"

            se_a = [{
                "status": "resolved",
                "metric": "Throughput",
                "value": "850",
                "raw_value": "850",
                "unit": "Mbps",
                "conditions": {"band": "5GHz", "bandwidth": "80MHz", "temperature": "25C"},
                "source_cell": {"quote": text_a, "start": 0, "end": len(text_a)},
                "source_version": src_a,
            }]
            se_b = [{
                "status": "resolved",
                "metric": "Throughput",
                "value": "920",
                "raw_value": "920",
                "unit": "Mbps",
                "conditions": {"band": "5GHz", "bandwidth": "80MHz", "temperature": "25C"},
                "source_cell": {"quote": text_b, "start": 0, "end": len(text_b)},
                "source_version": src_b,
            }]
            mm_valid = [{
                "image_id": "img-rvr-p2",
                "page": 2,
                "evidence_type": "vision_description",
                "verification_status": "vision_unverified",
                "formal_measurement_eligible": False,
                "pass_fail_eligible": False,
                "visual_description": "RvR throughput vs attenuation curve showing monotonic drop above 50 dB",
                "recognized_units": ["Mbps", "dB"],
                "asset_locator": {"kind": "pdf_page_image", "page": 2},
                "source_version": src_a,
            }]
            mm_tampered = [{**mm_valid[0], "formal_measurement_eligible": True}]

            ann_a = _compiled_annotation(text_a, src_a, structured_items=se_a, multimodal_items=mm_valid)
            ann_b = _compiled_annotation(text_b, src_b, structured_items=se_b)
            ann_tampered = _compiled_annotation(text_a, src_a, multimodal_items=mm_tampered)

            # With global 3B/3C OFF and allow_stage3d_trial=False, must stay OFF
            self.assertIsNone(compiled_structured_evidence(ann_a, text_a, src_a))
            self.assertIsNone(compiled_multimodal_evidence(ann_a, text_a, src_a))

            # With allow_stage3d_trial=True, valid records pass and tampered records fail-closed
            self.assertEqual(len(compiled_structured_evidence(ann_a, text_a, src_a, allow_stage3d_trial=True) or []), 1)
            self.assertEqual(len(compiled_multimodal_evidence(ann_a, text_a, src_a, allow_stage3d_trial=True) or []), 1)
            self.assertIsNone(compiled_multimodal_evidence(ann_tampered, text_a, src_a, allow_stage3d_trial=True))

            passages = [
                {"evidence_kind": "document_fact", "revision_id": "doc-a100:v1", "location_label": "第 1 頁", "content": text_a, "source_reference": src_a, "_document_intelligence": ann_a},
                {"evidence_kind": "document_fact", "revision_id": "doc-b200:v1", "location_label": "第 1 頁", "content": text_b, "source_reference": src_b, "_document_intelligence": ann_b},
            ]
            comps = compare_passage_evidence(passages, allow_stage3d_trial=True)
            self.assertEqual(len(comps), 1)
            self.assertEqual(comps[0]["comparability"], "direct_comparable")
            self.assertEqual(comps[0]["numeric_delta"]["difference"], "70")
            self.assertEqual(comps[0]["numeric_delta"]["unit"], "Mbps")

            mm_out = multimodal_evidence_records(passages, allow_stage3d_trial=True)
            self.assertEqual(len(mm_out), 1)
            self.assertFalse(mm_out[0]["formal_measurement_eligible"])
            self.assertEqual(mm_out[0]["original_viewer_anchor"]["page"], 2)

    def test_stage3d_bundle_marks_non_comparable_conditions_without_fake_delta(self):
        src_a = {"document_id": "doc-a", "version": 1, "source_type": "DocumentLibraryFile"}
        src_b = {"document_id": "doc-b", "version": 1, "source_type": "DocumentLibraryFile"}
        text_a = "DEV-A100 Throughput: 850 Mbps (5GHz, 80MHz, 25C)"
        text_b = "DEV-B200 Throughput: 620 Mbps (2.4GHz, 40MHz, 55C)"
        se_a = [{"status": "resolved", "metric": "Throughput", "value": "850", "raw_value": "850", "unit": "Mbps", "conditions": {"band": "5GHz", "bandwidth": "80MHz", "temperature": "25C"}, "source_cell": {"quote": text_a, "start": 0, "end": len(text_a)}, "source_version": src_a}]
        se_b = [{"status": "resolved", "metric": "Throughput", "value": "620", "raw_value": "620", "unit": "Mbps", "conditions": {"band": "2.4GHz", "bandwidth": "40MHz", "temperature": "55C"}, "source_cell": {"quote": text_b, "start": 0, "end": len(text_b)}, "source_version": src_b}]
        passages = [
            {"evidence_kind": "document_fact", "revision_id": "a:1", "content": text_a, "source_reference": src_a, "_document_intelligence": _compiled_annotation(text_a, src_a, structured_items=se_a)},
            {"evidence_kind": "document_fact", "revision_id": "b:1", "content": text_b, "source_reference": src_b, "_document_intelligence": _compiled_annotation(text_b, src_b, structured_items=se_b)},
        ]
        bundle = build_stage3d_bundle(
            question="比較 Throughput",
            passages=passages,
            activation={"active": True, "use_structured": True, "use_multimodal": False, "use_timescale": False},
            mode_label="controlled_trial_subject",
        )
        comp = bundle["public_summary"]["components"]["structured_comparisons"][0]
        self.assertEqual(comp["comparability"], "not_comparable_or_insufficient")
        self.assertIsNone(comp["numeric_delta"])
        self.assertIn("條件不足或不可直接比較", bundle["context_block"])

    def test_zone_agent_e2e_stage3d_off_vs_trial_on_and_general_untouched(self):
        env = {
            "KM_GENERAL_KNOWLEDGE_ENABLED": "1",
            "KM_STAGE3B_STRUCTURED_RAG": "0",
            "KM_STAGE3C_MULTIMODAL_RAG": "0",
            "KM_STAGE3D_ENGINEERING_ANALYSIS": "0",
            "KM_STAGE3D_TRIAL_SUBJECTS": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
        }
        with patch.dict(os.environ, env):
            doc_a = "11111111-1111-4111-8111-111111111111"
            doc_b = "22222222-2222-4222-8222-222222222222"
            src_a = {"document_id": doc_a, "version": 1, "source_type": "DocumentLibraryFile", "source_entity_id": None}
            src_b = {"document_id": doc_b, "version": 1, "source_type": "DocumentLibraryFile", "source_entity_id": None}
            refs = {
                (f"{doc_a}:v1", "rev-a"): ResourceRef(doc_a, 1, "DocumentLibraryFile"),
                (f"{doc_b}:v1", "rev-b"): ResourceRef(doc_b, 1, "DocumentLibraryFile"),
            }
            text_a = "DEV-A100 Throughput: 850 Mbps (5GHz, 80MHz, 25C)"
            text_b = "DEV-B200 Throughput: 920 Mbps (5GHz, 80MHz, 25C)"
            se_a = [{"status": "resolved", "metric": "Throughput", "value": "850", "raw_value": "850", "unit": "Mbps", "conditions": {"band": "5GHz", "bandwidth": "80MHz", "temperature": "25C"}, "source_cell": {"quote": text_a, "start": 0, "end": len(text_a)}, "source_version": src_a}]
            se_b = [{"status": "resolved", "metric": "Throughput", "value": "920", "raw_value": "920", "unit": "Mbps", "conditions": {"band": "5GHz", "bandwidth": "80MHz", "temperature": "25C"}, "source_cell": {"quote": text_b, "start": 0, "end": len(text_b)}, "source_version": src_b}]
            hits = [
                {"doc": {"title": "DEV-A100 Report", "revision_id": "rev-a", "publisher": "CSIT", "analysis_eligible": True, "_source_key": f"{doc_a}:v1"}, "chunk": {"location_label": "第 1 頁", "content": text_a, "document_intelligence": _compiled_annotation(text_a, src_a, structured_items=se_a)}},
                {"doc": {"title": "DEV-B200 Report", "revision_id": "rev-b", "publisher": "CSIT", "analysis_eligible": True, "_source_key": f"{doc_b}:v1"}, "chunk": {"location_label": "第 1 頁", "content": text_b, "document_intelligence": _compiled_annotation(text_b, src_b, structured_items=se_b)}},
            ]

            captured_messages: list[list[dict]] = []

            def fake_complete(messages):
                captured_messages.append(messages)
                if "RSRP" in messages[-1]["content"] or "EN-DC" in messages[-1]["content"]:
                    return "RSRP、RSRQ 與 SINR 是 5G NR/LTE 的關鍵無線訊號指標。\n追問：EN-DC 與 5G SA 的核心網架構差異？｜RSRP 與吞吐量的關係？"
                return "DEV-A100 吞吐量為 850 Mbps [S3]，DEV-B200 吞吐量為 920 Mbps [S4]，同條件下差值為 70 Mbps（920 - 850） [S3][S4]。\n追問：DEV-A100 在高溫條件下的效能表現？"

            ts_calls = []

            def fake_trends(q):
                ts_calls.append(q)
                return {
                    "status": "ok",
                    "rows": [
                        {"dut_model": "NCM1150D2-D347", "report_type": "wifi_throughput", "document_id": "NCM1150D2-D347", "document_version": "V10", "test_date": "2026-01-20", "metric_name": "throughput", "unit": "Mbps", "band": "5GHz", "bandwidth_mhz": 80, "direction": "DL", "sample_count": 20, "avg_value": 812.5, "min_value": 780.0, "max_value": 845.0},
                    ],
                    "distinct_models": ["NCM1150D2-D347"],
                    "distinct_model_versions": ["NCM1150D2-D347:V10"],
                    "total_authorized_rows": 1,
                }

            graph_calls = []

            def fake_graph(q, docs):
                graph_calls.append(q)
                return [{"source": "Graph Entity", "revision_id": "rev-a", "location_label": "Neo4j", "publisher": "Neo4j", "analysis_eligible": True, "_source_key": f"{doc_a}:v1", "content": "DEV-A100 關聯韌體 V1.0 與 5GHz 測試案例"}]

            agent = ZoneAgent(_FakeCatalog(hits), fake_complete, graph_search=fake_graph, timescale_trends=fake_trends)

            # 1) Non-trial user: Stage 3D completely OFF
            non_trial = _make_access("22222222-3333-4444-5555-666666666666", references=refs)
            with knowledge_scope(non_trial):
                r_off = agent.answer(
                    task_id="t-off", zone_label="產品驗證專區", zone_names=["產品驗證專區"],
                    question="請比較 DEV-A100 與 DEV-B200 的吞吐量差異與趨勢", history=[], owner={"user_id": "u2"}, file_records={}, emit=lambda _: None,
                )
            self.assertNotIn("stage3d", r_off)
            self.assertEqual(ts_calls, [])
            self.assertEqual(graph_calls, [])

            # 2) Trial user asking pure general knowledge: Stage 3D stays OFF (Phase 2 streaming fast path untouched)
            trial = _make_access("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", references=refs)
            with knowledge_scope(trial):
                r_gen = agent.answer(
                    task_id="t-gen", zone_label="行動通訊知識專區", zone_names=["行動通訊知識專區"],
                    question="請以一般技術知識說明 RSRP、RSRQ、SINR 的差異，不需要查詢企業內部文件", history=[], owner={"user_id": "u1"}, file_records={}, emit=lambda _: None,
                )
            self.assertNotIn("stage3d", r_gen)
            self.assertTrue(r_gen["evidence_summary"]["general_knowledge"])
            self.assertEqual(ts_calls, [])
            self.assertEqual(graph_calls, [])

            # 3) Trial user asking engineering comparison + graph + trend: Stage 3D activates on demand!
            with knowledge_scope(trial):
                r_on = agent.answer(
                    task_id="t-on", zone_label="產品驗證專區", zone_names=["產品驗證專區"],
                    question="請比較 DEV-A100 與 DEV-B200 的吞吐量差異、關聯根因與歷史趨勢", history=[], owner={"user_id": "u1"}, file_records={}, emit=lambda _: None,
                )
            self.assertTrue(r_on["stage3d"]["active"])
            self.assertEqual(r_on["stage3d"]["version"], STAGE3D_VERSION)
            self.assertEqual(r_on["stage3d"]["activation_mode"], "controlled_trial_subject")
            self.assertEqual(r_on["stage3d"]["components"]["structured_resolved"], 2)
            self.assertEqual(r_on["stage3d"]["components"]["structured_comparisons"][0]["comparability"], "direct_comparable")
            self.assertEqual(r_on["stage3d"]["components"]["graph_associations"], 1)
            self.assertEqual(r_on["stage3d"]["components"]["timescale_trend_status"], "ok")
            self.assertEqual(r_on["stage3d"]["components"]["query_time_vision_calls"], 0)
            self.assertFalse(r_on["stage3d"]["components"]["external_vision_allowed"])
            self.assertIn("Stage 3D 結構化工程證據與條件可比性", captured_messages[-1][1]["content"])
            self.assertIn("Stage 3D 工程分析依據規範", captured_messages[-1][0]["content"])
            self.assertNotIn("_document_intelligence", r_on["_authority_passages"][0])

    def test_timescale_trends_insufficient_evidence_returns_cleanly(self):
        class _FakeCur:
            description = [SimpleNamespace(name="dut_model")]
            def fetchall(self):
                return []

        class _FakeConn:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def execute(self, sql, params):
                return _FakeCur()

        with patch("src.knowledge_sources.numeric_scope", side_effect=lambda conn, sql, params: (sql, params)):
            res = query_timescale_engineering_trends(lambda: _FakeConn(), "查詢吞吐量趨勢")
        self.assertEqual(res["status"], "insufficient_evidence")
        self.assertEqual(res["rows"], [])

    def test_5g_generation_identifier_not_flagged_as_5_g_measurement(self):
        from src.zone_pages.agent import citation_check
        passages = [
            {"source": "WiFi 排查指南", "original_file_name": "wifi.pdf", "content": "本指南提供一般 WiFi 吞吐量排查順序，非實測結果，兩種無線介面不得混用判定。"},
            {"source": "5G NR 指南", "original_file_name": "nr.pdf", "content": "頻段 n78，頻寬 100 MHz，DL 850 Mbps，5 GHz 測試不適用。"},
        ]
        # 5G NR in a sentence citing [S1] (which lacks '5G') must NOT trigger false value_not_found '5'/'5 G'
        ans_ok = "此 WiFi 指南不適用於 5G NR 介面直接判定。[S1]"
        rep_ok = citation_check(ans_ok, passages)
        self.assertEqual(rep_ok["status"], "source_referenced", rep_ok["flagged"])

        # Real frequency/measurement like '5 GHz' or '500 Mbps' MUST still be strictly validated!
        ans_bad = "該裝置在 5 GHz 頻段測得 500 Mbps。[S1]"
        rep_bad = citation_check(ans_bad, passages)
        self.assertEqual(rep_bad["status"], "insufficient")
        self.assertTrue(any(f.get("value") in {"5 GHz", "500 Mbps", "500"} for f in rep_bad["flagged"]))

    def test_substantive_flags_allows_epistemic_and_conditional_hypotheses_but_blocks_false_facts(self):
        from src.zone_pages.agent import _substantive_flags
        report = {
            "status": "insufficient",
            "summary": {"claims": 10, "claims_cited": 6},
            "flagged": [
                {"kind": "no_source", "text": "這些屬待驗證工程判斷。", "reasons": ["no_source"]},
                {"kind": "no_source", "text": "此因果仍需實測支持。", "reasons": ["no_source"]},
                {"kind": "no_source", "text": "   - 若 B200 的鏈路品質或 MCS 明顯較差，這可支持進一步檢查射頻、干擾或鏈路適配。", "reasons": ["no_source"]},
                {"kind": "no_source", "text": "   - 若有線基準或伺服器資源已成瓶頸，不能將差異歸因於產品射頻性能。", "reasons": ["no_source"]},
            ],
        }
        self.assertEqual(_substantive_flags(report, "這些屬待驗證工程判斷。"), [])

        # Substantive unverified measurement / causal assertion MUST remain blocked
        bad_report = {
            "status": "insufficient",
            "summary": {"claims": 10, "claims_cited": 8},
            "flagged": [
                {"kind": "no_source", "text": "實測結果已證實 B200 射頻模組故障導致吞吐量下降 230 Mbps。", "reasons": ["no_source"]},
            ],
        }
        self.assertEqual(len(_substantive_flags(bad_report, "")), 1)

    def test_split_followups_multiline_and_repair_partial_preserve_followups(self):
        from src.zone_pages.agent import split_followups
        multiline = "主要回答內容。\n\n**延伸追問：**\n- EN-DC 與 5G SA 的核心網架構差異？\n- EN-DC 常見的雙連線切換失敗原因？"
        body, asks = split_followups(multiline)
        self.assertEqual(body, "主要回答內容。")
        self.assertEqual(asks, ["EN-DC 與 5G SA 的核心網架構差異？", "EN-DC 常見的雙連線切換失敗原因？"])

        # Verify partial answer fallback preserves valid follow-ups from Call 1
        doc_a = "11111111-1111-4111-8111-111111111111"
        src_a = {"document_id": doc_a, "version": 1, "source_type": "DocumentLibraryFile", "source_entity_id": None}
        refs = {(f"{doc_a}:v1", "rev-a"): ResourceRef(doc_a, 1, "DocumentLibraryFile")}
        passages = [{"source": "5G NR 指南", "revision_id": "rev-a", "location_label": "第 1 頁", "publisher": "CSIT", "analysis_eligible": True, "_source_key": f"{doc_a}:v1", "evidence_kind": "document_fact", "source_reference": src_a, "content": "DEV-A100 DL 850 Mbps"}]

        def fake_complete(_messages):
            # Simulate Call 2 failing validation (wrong number 999 Mbps) so incomplete() triggers
            return "DEV-A100 實測 999 Mbps。[S1]"

        agent = ZoneAgent(_FakeCatalog([]), fake_complete)
        from src.web_api.openai_compatible_client import RagBudget
        draft = "DEV-A100 的 DL 為 850 Mbps。[S1]\n\n未驗證段落數值 777 Mbps。[S1]\n追問：補測 SINR 與 RSRP 的建議條件？｜如何比較不同頻寬下的吞吐量？"
        with knowledge_scope(_make_access(references=refs)):
            repaired, diag = agent._repair_citations(draft, passages, [{"role": "user", "content": "q"}], RagBudget(seconds=60))
        self.assertEqual(diag["status"], "verified_partial")
        _, kept_asks = split_followups(repaired)
        self.assertEqual(kept_asks, ["補測 SINR 與 RSRP 的建議條件？", "如何比較不同頻寬下的吞吐量？"])

    def test_cross_domain_tagging_isolates_wifi_guide_for_5g_nr_context(self):
        from src.zone_pages.stage3d import tag_cross_domain_passages
        passages = [
            {"source": "5G NR 訊號品質技術指南", "original_file_name": "5G_NR.pdf", "content": "頻段：n78｜頻寬：100 MHz，DEV-A100 DL 850 Mbps"},
            {"source": "WiFi Throughput 異常排查指南", "original_file_name": "WiFi_SOP.pdf", "content": "本指南提供一般 WiFi 吞吐量排查順序。DEV-A100 屬 n78 模擬資料，並非 WiFi 實測結果，兩種無線介面不得混用判定。"},
        ]
        tagged, flagged = tag_cross_domain_passages("請比較 DEV-A100 與 DEV-B200 模擬效能報告差異與改善建議", passages)
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["ref"], "S2")
        self.assertIn("Wi-Fi 專屬文件", tagged[1]["cross_domain_warning"])
        self.assertNotIn("cross_domain_warning", tagged[0])

    def test_priority_subheadings_not_pruned_while_factual_headings_still_checked(self):
        from src.zone_pages.agent import citation_check
        passages = [{"source": "5G NR 指南", "original_file_name": "nr.pdf", "content": "DEV-A100 DL 850 Mbps"}]
        ok_md = "### P1：固定測試條件與工具驗證\n- DEV-A100 的 DL 為 850 Mbps。[S1]"
        rep_ok = citation_check(ok_md, passages)
        self.assertEqual(rep_ok["status"], "source_referenced", rep_ok["flagged"])

        bad_md = "### DEV-A100 實測為 999 Mbps\n- DEV-A100 的 DL 為 850 Mbps。[S1]"
        rep_bad = citation_check(bad_md, passages)
        self.assertEqual(rep_bad["status"], "insufficient")

    def test_citation_check_validates_stage3b_structured_pairs_strictly(self):
        from src.zone_pages.agent import citation_check
        doc_id = "33333333-3333-4333-8333-333333333333"
        src = {"document_id": doc_id, "version": 1, "source_type": "VerificationApplicationAttachment", "source_entity_id": None}
        text = "US test#sub1\nUnit：Mbps\nBW | CH | TX | RX\n4M | 8 | 4.71 | 5.55"
        i1 = text.index("4.71")
        i2 = text.index("5.55")
        se = [
            {"status": "resolved", "metric": "TX", "value": "4.71", "raw_value": "4.71", "unit": "Mbps", "conditions": {"bandwidth": "4M"}, "source_cell": {"quote": "4.71", "start": i1, "end": i1 + 4}, "source_version": src},
            {"status": "resolved", "metric": "RX", "value": "5.55", "raw_value": "5.55", "unit": "Mbps", "conditions": {"bandwidth": "4M"}, "source_cell": {"quote": "5.55", "start": i2, "end": i2 + 4}, "source_version": src},
        ]
        passages = [{
            "source": "SUBGHZ-X1.xlsx", "original_file_name": "SUBGHZ-X1.xlsx", "revision_id": "rev-x1",
            "location_label": "第 1 段", "evidence_kind": "document_fact", "analysis_eligible": True,
            "source_reference": src, "content": text,
            "_document_intelligence": _compiled_annotation(text, src, structured_items=se),
        }]
        ok = citation_check("Channel 8 的 TX 為 4.71 Mbps，RX 為 5.55 Mbps。[S1]", passages)
        self.assertEqual(ok["status"], "source_referenced", ok["flagged"])

        # Wrong number or wrong unit MUST still be blocked!
        bad_val = citation_check("Channel 8 的 TX 為 4.99 Mbps。[S1]", passages)
        self.assertEqual(bad_val["status"], "insufficient")
        bad_unit = citation_check("Channel 8 的 TX 為 4.71 dBm。[S1]", passages)
        self.assertEqual(bad_unit["status"], "insufficient")

        # Tampered chunk_digest MUST NOT register structured pairs
        tampered = [{**passages[0], "content": text + " tampered"}]
        rep_tampered = citation_check("Channel 8 的 TX 為 4.71 Mbps。[S1]", tampered)
        self.assertEqual(rep_tampered["status"], "insufficient")

    def test_citation_check_validates_stage3c_multimodal_evidence_strictly(self):
        from src.zone_pages.agent import citation_check
        doc_id = "44444444-4444-4444-8444-444444444444"
        src = {"document_id": doc_id, "version": 1, "source_type": "TestReport", "source_entity_id": None}
        text = "Page: 8/18\n### PDF 第 9 頁圖片\nDUT Front and Back"
        mm = [{
            "evidence_type": "vision_description",
            "verification_status": "vision_unverified",
            "formal_measurement_eligible": False,
            "pass_fail_eligible": False,
            "page": 8,
            "image_id": "p8-fig",
            "asset_locator": {"kind": "pdf_page_snapshot", "page": 8, "uri": "asset://pdf/doc/pages/page-008.png"},
            "visual_description": "Figure 1 shows LTE setup and Figure 2 shows NR SA setup with Control PC and DUT.",
            "recognized_labels": ["Figure 1. LTE", "Figure 2. NR SA"],
            "recognized_units": [],
            "source_version": src,
        }]
        passages = [{
            "source": "NR-Report.pdf", "original_file_name": "NR-Report.pdf", "revision_id": "rev-nr",
            "location_label": "第 8、9 頁", "evidence_kind": "document_fact", "analysis_eligible": True,
            "source_reference": src, "content": text,
            "_document_intelligence": _compiled_annotation(text, src, multimodal_items=mm),
        }]
        ok = citation_check("第 8 頁包含 Figure 1（LTE）與 Figure 2（NR SA）測試架構圖。[S1]", passages)
        self.assertEqual(ok["status"], "source_referenced", ok["flagged"])

        # Unverified fabricated figure or measurement MUST still fail
        bad = citation_check("第 8 頁 Figure 9 顯示吞吐量為 500 Mbps。[S1]", passages)
        self.assertEqual(bad["status"], "insufficient")

    def test_table_header_with_percentage_and_mid_row_split_grounding(self):
        from src.zone_pages.agent import citation_check
        p1 = {
            "source": "NR.pdf", "original_file_name": "NR.pdf", "content": (
                "Band (MHz) | MAC (Mbps) | Measured (Mbps) | Baseline (Mbps) : 90% of Theoretical MAC | IP Throughput (Mbps) | Result\n"
                "n38A 20MHz | 160 | 155 | 144.0 | 145 | Pass\n"
                "n40A 20MHz | 164 | 155 |"
            ),
        }
        p2 = {
            "source": "NR.pdf", "original_file_name": "NR.pdf", "content": (
                "147.6 | 145 | Fail\n"
                "n41A 20MHz | 167 | 155 | 150.3 | 145 | Fail"
            ),
        }
        ok = citation_check("n40A Baseline 為 147.6 Mbps、實測為 145 Mbps；n41A Baseline 為 150.3 Mbps、實測為 145 Mbps。[S1][S2]", [p1, p2])
        self.assertEqual(ok["status"], "source_referenced", ok["flagged"])
        bad = citation_check("n41A Baseline 為 199.9 Mbps。[S1][S2]", [p1, p2])
        self.assertEqual(bad["status"], "insufficient")

    def test_catalog_spread_matches_filename_subjects_and_promotes_mid_table_predecessor(self):
        from src.zone_pages.catalog import subjects, spread
        hits = []
        for idx in range(5):
            hits.append({
                "score": 0.03 - idx * 0.001,
                "doc": {"title": "REPORT-ALPHA99.pdf", "original_file_name": "REPORT-ALPHA99.pdf", "_source_key": "k:a", "revision_id": "ra"},
                "chunk": {"chunk_index": idx, "content": f"ALPHA99 throughput row {idx}"},
                "relevance": {"anchor_matches": 1, "lexical_matches": 1},
            })
        # Second product appears ONLY in document filename, not in chunk text
        for idx in range(3):
            hits.append({
                "score": 0.02 - idx * 0.001,
                "doc": {"title": "REPORT-BETA88.xlsx", "original_file_name": "REPORT-BETA88.xlsx", "_source_key": "k:b", "revision_id": "rb"},
                "chunk": {"chunk_index": idx, "content": f"US test 60dB 4M 4.7{idx} 5.5{idx}"},
                "relevance": {"anchor_matches": 1, "lexical_matches": 1},
            })
        found_subjects = subjects("請比較 ALPHA99 與 BETA88 的吞吐量", hits)
        self.assertEqual(found_subjects, ["alpha99", "beta88"])
        chosen = spread(hits, "請比較 ALPHA99 與 BETA88 的吞吐量", top_k=6)
        self.assertGreaterEqual(sum(1 for h in chosen if "BETA88" in h["doc"]["title"]), 3)

        # Mid-table predecessor promotion: chunk 11 starts mid-table, chunk 10 sits outside top_k
        tbl_hits = [
            {"score": 0.030, "doc": {"title": "DOC-Z1.pdf", "original_file_name": "DOC-Z1.pdf", "_source_key": "k:z", "revision_id": "rz"}, "chunk": {"chunk_index": 11, "content": "147.6 | 145 | Fail\nn41A | 167 | 155 | 150.3 | 145 | Fail"}, "relevance": {"anchor_matches": 3, "lexical_matches": 3}},
            {"score": 0.029, "doc": {"title": "DOC-Z1.pdf", "original_file_name": "DOC-Z1.pdf", "_source_key": "k:z", "revision_id": "rz"}, "chunk": {"chunk_index": 2, "content": "General intro text"}, "relevance": {"anchor_matches": 2, "lexical_matches": 2}},
            {"score": 0.028, "doc": {"title": "DOC-Z1.pdf", "original_file_name": "DOC-Z1.pdf", "_source_key": "k:z", "revision_id": "rz"}, "chunk": {"chunk_index": 10, "content": "Band (MHz) | Baseline (Mbps) | Result\nn40A | 164 | 155 |"}, "relevance": {"anchor_matches": 2, "lexical_matches": 2}},
        ]
        chosen_tbl = spread(tbl_hits, "DOC-Z1 Fail Baseline", top_k=2)
        self.assertEqual({h["chunk"]["chunk_index"] for h in chosen_tbl}, {10, 11})


if __name__ == "__main__":
    unittest.main()
