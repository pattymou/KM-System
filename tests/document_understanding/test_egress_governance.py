"""Comprehensive unit & security tests for generic zero-egress data governance and generic TestReport compilation."""
from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import unittest
import uuid
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from src.egress_governance import (
    EGRESS_CLOUD_ALLOWED,
    EGRESS_LOCAL_ONLY,
    EgressPolicyViolation,
    assert_egress_allowed,
    classify_source_egress,
    egress_metadata_fields,
    is_conversation_tainted,
    is_local_endpoint,
    load_egress_policy,
    local_only_egress_scope,
    mark_conversation_tainted,
    record_is_local_only,
    requires_pre_retrieval_local_scope,
)

try:
    from src.csit_integration_v1.config import Settings
    from src.csit_integration_v1.errors import IntegrationError
    from src.csit_integration_v1.pipeline import Extraction
    from src.csit_integration_v1.report_publication import ready as publication_ready
    from src.csit_integration_v1.v2_pipeline import V2Pipeline
    HAS_WORKER_PIPELINE = True
except ImportError:
    HAS_WORKER_PIPELINE = False

try:
    from src.csit_access import ResourceRef
    from src.knowledge_access import knowledge_scope
    from src.web_api.llm_failover import FailoverClient
    from src.web_api.openai_compatible_client import OpenAICompatibleClient
    from src.zone_pages.agent import ZoneAgent
    from tests.knowledge_access.test_authority import fixture_context, policy as make_acl_policy, subject as make_subject
    HAS_WEB_STACK = True
except ImportError:
    HAS_WEB_STACK = False


def _write_policy_file(tmp: Path, payload: dict) -> str:
    path = tmp / "egress_policy.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


class EgressPolicyClassificationTests(unittest.TestCase):
    def test_sub2api_gateway_port_is_never_local(self):
        self.assertTrue(is_local_endpoint("http://host.docker.internal:11434"))
        self.assertTrue(is_local_endpoint("http://127.0.0.1:11434"))
        self.assertFalse(is_local_endpoint("http://host.docker.internal:18080/v1"))
        self.assertFalse(is_local_endpoint("https://modaone-llm-api.dginfra.gov.tw/api/v1"))
        self.assertFalse(is_local_endpoint("https://api.openai.com/v1"))

    def test_missing_or_corrupt_policy_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "does-not-exist.json")
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": missing}, clear=False):
                pol = load_egress_policy(force_reload=True)
                self.assertEqual(pol["default_egress"], EGRESS_LOCAL_ONLY)
                self.assertEqual(pol.get("policy_error"), "POLICY_FILE_MISSING")
                dec = classify_source_egress(source_type="DocumentLibraryFile", policy=pol)
                self.assertTrue(dec["local_only"])

            corrupt = Path(tmp) / "bad.json"
            corrupt.write_text("{not valid json", encoding="utf-8")
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": str(corrupt)}, clear=False):
                pol = load_egress_policy(force_reload=True)
                self.assertEqual(pol["default_egress"], EGRESS_LOCAL_ONLY)
                self.assertEqual(pol.get("policy_error"), "POLICY_PARSE_ERROR")

    def test_generic_classification_by_source_type_id_dept_scope_and_sticky_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            pf = _write_policy_file(
                Path(tmp),
                {
                    "default_egress": "cloud_allowed",
                    "local_only_source_types": ["TestReport"],
                    "local_only_document_ids": ["11111111-1111-4111-8111-111111111111"],
                    "local_only_departments": ["dept-rf"],
                    "local_only_access_scopes": ["DepartmentExclusive"],
                    "local_only_filename_patterns": [r"^SECRET_.*"],
                    "detect_confidential_marker": True,
                },
            )
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": pf, "KM_GENERAL_KNOWLEDGE_ENABLED": "1"}, clear=False):
                pol = load_egress_policy(force_reload=True)
                # Primary signal: source_type
                self.assertTrue(classify_source_egress(source_type="TestReport", policy=pol)["local_only"])
                # Primary signal: explicit source ID
                self.assertTrue(
                    classify_source_egress(
                        source_type="DocumentLibraryFile",
                        document_id="11111111-1111-4111-8111-111111111111",
                        policy=pol,
                    )["local_only"]
                )
                # Primary signal: owning department
                self.assertTrue(
                    classify_source_egress(
                        source_type="DocumentLibraryFile",
                        owning_department="DEPT-RF",
                        policy=pol,
                    )["local_only"]
                )
                # Primary signal: access scope
                self.assertTrue(
                    classify_source_egress(
                        source_type="DocumentLibraryFile",
                        access_scope="DepartmentExclusive",
                        policy=pol,
                    )["local_only"]
                )
                # Missing source_type when policy configured -> Fail-Closed
                self.assertTrue(classify_source_egress(source_type=None, policy=pol)["local_only"])
                # Extra defense: CONFIDENTIAL notice inside text
                self.assertTrue(
                    classify_source_egress(
                        source_type="DocumentLibraryFile",
                        content_sample="Company Report - CONFIDENTIAL - Do not distribute",
                        policy=pol,
                    )["local_only"]
                )
                # Sticky existing marker NEVER downgrades even for benign cloud-eligible inputs
                self.assertTrue(
                    classify_source_egress(
                        source_type="DocumentLibraryFile",
                        existing_local_only=True,
                        policy=pol,
                    )["local_only"]
                )
                # Benign synthetic non-protected doc remains cloud_allowed
                benign = classify_source_egress(
                    source_type="DocumentLibraryFile",
                    document_id="22222222-2222-4222-8222-222222222222",
                    owning_department="DEPT-PUB",
                    access_scope="CsitInternal",
                    filename="synthetic_guide.pdf",
                    content_sample="Synthetic Wi-Fi troubleshooting guide",
                    policy=pol,
                )
                self.assertFalse(benign["local_only"])
                self.assertEqual(benign["egress_policy"], EGRESS_CLOUD_ALLOWED)


class EgressGateAndNoFailoverTests(unittest.TestCase):
    @unittest.skipUnless(HAS_WEB_STACK, "requires Web stack")
    def test_openai_client_and_failover_block_external_calls_in_local_scope(self):
        with patch.dict(os.environ, {"TEST_SUB2_KEY": "dummy", "TEST_BACKUP_KEY": "dummy"}, clear=False):
            primary = OpenAICompatibleClient("gpt-5.6-luna", "http://host.docker.internal:18080/v1", api_key_env="TEST_SUB2_KEY")
            backup = OpenAICompatibleClient("backup-m", "https://modaone-llm-api.dginfra.gov.tw/api/v1", api_key_env="TEST_BACKUP_KEY")
            chain = FailoverClient(primary, backup)
            with patch("src.web_api.openai_compatible_client.requests.post") as post_mock:
                with local_only_egress_scope("test_confidential"):
                    with self.assertRaises(EgressPolicyViolation):
                        chain.chat([{"role": "user", "content": "confidential text"}])
                # ZERO outbound HTTP calls to primary OR backup!
                post_mock.assert_not_called()
                self.assertEqual(chain.stats["backup_calls"], 0)
                self.assertEqual(chain.stats["primary_failures"], 0)

    @unittest.skipUnless(HAS_WORKER_PIPELINE, "requires Worker doclib_llm stack")
    def test_doclib_llm_routes_to_local_ollama_in_local_scope_and_blocks_external_vision(self):
        from src.csit_integration_v1 import doclib_llm

        with patch.dict(
            os.environ,
            {
                "KM_CSIT_LLM_BASE_URL": "http://host.docker.internal:18080/v1",
                "KM_CSIT_LLM_MODEL": "gpt-5.6-luna",
                "KM_CSIT_LLM_BACKUP_BASE_URL": "https://modaone-llm-api.dginfra.gov.tw/api/v1",
                "KM_STAGE3C_ALLOW_EXTERNAL_VISION": "0",
            },
            clear=False,
        ):
            with patch("src.egress_governance.local_ollama_complete", return_value='{"title":"Local"}') as local_llm, \
                 patch("httpx.post") as ext_post:
                with local_only_egress_scope("worker_local"):
                    out = doclib_llm.complete("summarize confidential doc")
                self.assertEqual(out, '{"title":"Local"}')
                local_llm.assert_called_once()
                ext_post.assert_not_called()

            # Local model failure under local_only must NOT fall back to external primary/backup!
            with patch("src.egress_governance.local_ollama_complete", side_effect=RuntimeError("KM_LOCAL_MODEL_UNAVAILABLE")), \
                 patch("httpx.post") as ext_post:
                with local_only_egress_scope("worker_local"):
                    with self.assertRaises(doclib_llm.LlmCallError) as ctx:
                        doclib_llm.complete("summarize confidential doc")
                self.assertEqual(ctx.exception.code, "LOCAL_LLM_UNAVAILABLE")
                ext_post.assert_not_called()

            # Legacy describe_image must route to local gemma4:12b when external vision is not allowed
            with patch("src.egress_governance.local_ollama_vision", return_value="local vision desc") as local_vis, \
                 patch("httpx.post") as ext_post:
                desc = doclib_llm.describe_image(b"\x89PNG\r\n\x1a\nfake")
                self.assertEqual(desc, "local vision desc")
                local_vis.assert_called_once()
                ext_post.assert_not_called()

            # Even if external vision flag were flipped on, local_only_egress_scope STILL forces local Ollama!
            with patch.dict(os.environ, {"KM_STAGE3C_ALLOW_EXTERNAL_VISION": "1"}, clear=False):
                with patch("src.egress_governance.local_ollama_vision", return_value="forced local vision") as local_vis, \
                     patch("httpx.post") as ext_post:
                    with local_only_egress_scope("worker_local"):
                        desc = doclib_llm.describe_image(b"\x89PNG\r\n\x1a\nfake")
                    self.assertEqual(desc, "forced local vision")
                    local_vis.assert_called_once()
                    ext_post.assert_not_called()

    def test_stage3c_external_vision_blocked_inside_local_scope(self):
        from src.multimodal_evidence import make_vision_adapter

        with local_only_egress_scope("local_vision_test"):
            with self.assertRaises(EgressPolicyViolation):
                make_vision_adapter(provider="openai_approved", allow_external=True)

    def test_vector_store_honors_offline_local_only_embedding(self):
        from src.vector_store import VectorStore

        fake_st = MagicMock()
        fake_st.get_sentence_embedding_dimension.return_value = 768
        with patch.dict(
            os.environ,
            {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "KM_CSIT_EMBEDDING_MODEL": "BAAI/bge-base-zh-v1.5"},
            clear=False,
        ):
            with patch("sentence_transformers.SentenceTransformer", return_value=fake_st) as st_cls, \
                 patch.object(VectorStore, "_init_qdrant", return_value=None):
                vs = VectorStore()
                self.assertEqual(vs.vector_dim, 768)
                st_cls.assert_called_once_with("BAAI/bge-base-zh-v1.5", device="cpu", local_files_only=True)


@unittest.skipUnless(HAS_WORKER_PIPELINE, "requires Worker V2Pipeline stack")
class GenericTestReportIngestionTests(unittest.TestCase):
    def test_generic_non_registered_pdf_test_report_compiles_without_fabricating_timescale(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pf = _write_policy_file(
                tmp_path,
                {
                    "default_egress": "cloud_allowed",
                    "local_only_source_types": ["TestReport"],
                    "detect_confidential_marker": True,
                },
            )
            doc_id = str(uuid.uuid4())
            entity_id = str(uuid.uuid4())
            event_id = str(uuid.uuid4())
            pdf_bytes = b"%PDF-1.4\n% synthetic non-registered engineering test report\n"
            sha = hashlib.sha256(pdf_bytes).hexdigest()
            acl_policy = {
                "documentId": doc_id,
                "version": 1,
                "sourceType": "TestReport",
                "owningDepartment": "RF-Validation",
                "accessScope": "DepartmentExclusive",
                "permissionVersion": 3,
                "policyHash": "h" * 64,
            }
            job = {
                "document_id": doc_id,
                "version": 1,
                "source_type": "TestReport",
                "source_entity_id": entity_id,
                "event_id": event_id,
                "csit_job_id": str(uuid.uuid4()),
                "lease_token": str(uuid.uuid4()),
                "expected_sha256": sha,
                "content_sha256": sha,
                "original_file_name": "SYN-TR-OTA-V1.pdf",
                "file_size_bytes": len(pdf_bytes),
                "request_payload": {
                    "occurredAt": "2026-12-29T00:00:00Z",
                    "accessPolicy": acl_policy,
                    "classification": {},
                    "source": {},
                },
            }

            class FakeRepo:
                def __init__(self):
                    self.finished = None
                    self.checkpoints = {}
                def connect(self):
                    class C:
                        def __enter__(self): return self
                        def __exit__(self, *a): return False
                        def execute(self, *a, **k): return self
                    return C()
                def phase_job(self, j, p): pass
                def set_hash_job(self, j, d): pass
                def overrides_job(self, j): return {}
                def checkpoint_job(self, j, p, v): self.checkpoints[p] = v
                def finish_job(self, j, res, refs): self.finished = (res, refs)
                def file_deleted_job(self, j): return False

            class FakeClient:
                def download_v2(self, j, dest):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(pdf_bytes)
                    return sha

            captured_qdrant = {}
            class FakeQdrant:
                def write(self, text, j, overrides, sem):
                    captured_qdrant["overrides"] = dict(overrides or {})
                    captured_qdrant["job_egress"] = j.get("_egress_metadata")
                    return {"collection": "km_docs", "pointCount": 2, "indexId": "km_docs/" + event_id}

            captured_neo4j = {}
            class FakeGraph:
                def write(self, items, lineage, j):
                    captured_neo4j["lineage"] = lineage
                    captured_neo4j["egress"] = j.get("_egress_metadata")
                    captured_neo4j["entities"] = len(items[0])
                    return {"entityIds": ["e1"], "relationCount": len(items[1])}

            numeric_mock = Mock(side_effect=AssertionError("Timescale numeric must NOT be called for generic report!"))
            reports = SimpleNamespace(numeric=numeric_mock, graph=FakeGraph(), discard=Mock())
            repo = FakeRepo()

            seen_scopes = []
            def fake_semantic(text):
                from src.egress_governance import is_local_only_scope
                seen_scopes.append(is_local_only_scope())
                return {"title": "Synthetic OTA Report", "documentType": "TestReport", "summary": "Local summary", "keywords": ["OTA"]}

            fake_extraction = Extraction(
                text="CONFIDENTIAL\nLTE Band 71 / NR SA n78 OTA Throughput Test\nDL Throughput: 92.5 Mbps (Baseline 85.0 Mbps)",
                tables=[{"name": "Page1", "headers": ["Band", "DL (Mbps)"], "rows": [["n78", "92.5"]]}],
            )
            settings = replace(Settings(), storage_root=str(tmp_path))
            pipeline = V2Pipeline(
                settings,
                repo,
                FakeClient(),
                FakeQdrant(),
                parser=SimpleNamespace(parse=lambda *a: fake_extraction),
                semantic=fake_semantic,
                reports=reports,
            )

            with patch.dict(
                os.environ,
                {
                    "KM_LOCAL_ONLY_POLICY_FILE": pf,
                    "KM_STAGE3_GENERIC_REPORT_INGEST": "1",
                    "KM_STAGE3C_MULTIMODAL_RAG": "0",
                },
                clear=False,
            ):
                load_egress_policy(force_reload=True)
                with patch("src.csit_integration_v1.v2_pipeline.validate_v2_file"), \
                     patch("src.csit_integration_v1.pdf_ocr.apply", side_effect=lambda p, *a: (p, None, False)), \
                     patch("src.csit_integration_v1.access_policy.require_processing_policy", return_value=acl_policy):
                    pipeline.run(job)

            # 1. Semantic extraction ran strictly inside local_only_egress_scope!
            self.assertEqual(seen_scopes, [True])
            # 2. Timescale numeric writer was NEVER called (zero fabricated rows!)
            numeric_mock.assert_not_called()
            # 3. Finished with valid publication_ready references & preserved source_type='TestReport'
            self.assertIsNotNone(repo.finished)
            res, refs = repo.finished
            self.assertTrue(publication_ready(refs))
            self.assertEqual(refs["Timescale"], {"status": "generic_non_registered_template", "rows": 0, "table": "none"})
            self.assertEqual(res["sourceSpecific"]["testItems"], [])
            self.assertEqual(res["sourceSpecific"]["measurements"], [])
            self.assertIsNone(res["sourceSpecific"]["passFail"])
            self.assertIn("REPORT_TEMPLATE_GENERIC_COMPILED", res["warnings"])
            # 4. Sticky local_only markers stamped on Storage, Qdrant, AND Neo4j!
            self.assertTrue(captured_qdrant["overrides"]["local_only"])
            self.assertEqual(captured_qdrant["overrides"]["egress_policy"], EGRESS_LOCAL_ONLY)
            self.assertEqual(captured_qdrant["overrides"]["document_type"], "TestReport")
            self.assertTrue(captured_neo4j["egress"]["local_only"])
            stored = json.loads(Path(refs["Storage"]["artifact"]).read_text(encoding="utf-8"))
            self.assertTrue(stored["local_only"])
            self.assertEqual(stored["egress_policy"], EGRESS_LOCAL_ONLY)
            self.assertEqual(stored["reportMode"], "generic_non_registered_template")

    def test_generic_non_registered_excel_test_report_preserves_sheets_and_missing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pf = _write_policy_file(
                tmp_path,
                {"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            )
            doc_id = str(uuid.uuid4())
            entity_id = str(uuid.uuid4())
            event_id = str(uuid.uuid4())
            xlsx_bytes = b"PK\x03\x04synthetic-xlsx-payload"
            sha = hashlib.sha256(xlsx_bytes).hexdigest()
            acl_policy = {
                "documentId": doc_id, "version": 1, "sourceType": "TestReport",
                "owningDepartment": "RF-Validation", "accessScope": "DepartmentExclusive",
                "permissionVersion": 2, "policyHash": "x" * 64,
            }
            job = {
                "document_id": doc_id, "version": 1, "source_type": "TestReport",
                "source_entity_id": entity_id, "event_id": event_id,
                "csit_job_id": str(uuid.uuid4()), "lease_token": str(uuid.uuid4()),
                "expected_sha256": sha, "content_sha256": sha,
                "original_file_name": "SYN-HALOW-DATA.xlsx", "file_size_bytes": len(xlsx_bytes),
                "request_payload": {"occurredAt": "2026-12-29T00:00:00Z", "accessPolicy": acl_policy, "classification": {}, "source": {}},
            }

            class FakeRepo:
                def __init__(self): self.finished = None
                def connect(self):
                    class C:
                        def __enter__(self): return self
                        def __exit__(self, *a): return False
                        def execute(self, *a, **k): return self
                    return C()
                def phase_job(self, j, p): pass
                def set_hash_job(self, j, d): pass
                def overrides_job(self, j): return {}
                def checkpoint_job(self, j, p, v): pass
                def finish_job(self, j, res, refs): self.finished = (res, refs)
                def file_deleted_job(self, j): return False

            class FakeClient:
                def download_v2(self, j, dest):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(xlsx_bytes)
                    return sha

            qdrant_calls = []
            class FakeQdrant:
                def write(self, text, j, overrides, sem):
                    qdrant_calls.append({"text": text, "overrides": dict(overrides or {})})
                    return {"collection": "km_docs", "pointCount": 2, "indexId": "km_docs/" + event_id}

            class FakeGraph:
                def write(self, items, lineage, j):
                    return {"entityIds": ["e1"], "relationCount": len(items[1])}

            numeric_mock = Mock(side_effect=AssertionError("Timescale must NOT be called for unregistered Excel!"))
            repo = FakeRepo()
            fake_extraction = Extraction(
                text="[US test]\nBW 8MHz CH14 TX 24.1 Mbps | CH16 -\n\n[JP test]\nBW 4MHz CH8 TX 12.2 Mbps",
                tables=[
                    {"name": "US test", "headers": ["BW", "CH", "TX (Mbps)"], "rows": [["8MHz", "14", "24.1"], ["8MHz", "16", "-"]]},
                    {"name": "JP test", "headers": ["BW", "CH", "TX (Mbps)"], "rows": [["4MHz", "8", "12.2"]]},
                ],
            )
            pipeline = V2Pipeline(
                replace(Settings(), storage_root=str(tmp_path)),
                repo, FakeClient(), FakeQdrant(),
                parser=SimpleNamespace(parse=lambda *a: fake_extraction),
                reports=SimpleNamespace(numeric=numeric_mock, graph=FakeGraph(), discard=Mock()),
            )
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": pf, "KM_STAGE3_GENERIC_REPORT_INGEST": "1"}, clear=False):
                load_egress_policy(force_reload=True)
                with patch("src.csit_integration_v1.v2_pipeline.validate_v2_file"), \
                     patch("src.csit_integration_v1.access_policy.require_processing_policy", return_value=acl_policy):
                    pipeline.run(job)

            numeric_mock.assert_not_called()
            res, refs = repo.finished
            self.assertTrue(publication_ready(refs))
            self.assertEqual(res["extraction"]["sheetNames"], ["US test", "JP test"])
            self.assertEqual(res["sourceSpecific"]["measurements"], [])
            self.assertTrue(qdrant_calls[0]["overrides"]["local_only"])
            self.assertEqual(qdrant_calls[0]["overrides"]["document_type"], "TestReport")

    def test_incremental_compile_preserves_sticky_local_only_marker_across_revisions(self):
        from src.csit_integration_v1.incremental_compile import prepare_revision
        from src.csit_integration_v1.pipeline import enrich_extraction

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pf = _write_policy_file(tmp_path, {"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]})
            doc_id = str(uuid.uuid4())
            sha = "c" * 64
            job = {
                "document_id": doc_id,
                "version": 1,
                "source_type": "DocumentLibraryFile",
                "source_entity_id": None,
                "expected_sha256": sha,
                "original_file_name": "benign.txt",
                "request_payload": {},
            }
            base = enrich_extraction(Extraction(text="Benign updated technical text."), job=job)
            art = tmp_path / "normalized.json"
            art.write_text(
                json.dumps({
                    "documentFileId": doc_id,
                    "local_only": True,
                    "egress_policy": EGRESS_LOCAL_ONLY,
                    "extraction": base.model_dump(mode="json"),
                }),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": pf, "KM_STAGE3C_MULTIMODAL_RAG": "0"}, clear=False):
                load_egress_policy(force_reload=True)
                out = prepare_revision(art, tmp_path / "rev", job, authorize=lambda j: {"policyHash": "p" * 64})
            compiled = json.loads(Path(out["artifact"]).read_text(encoding="utf-8"))
            self.assertTrue(compiled["local_only"])
            self.assertEqual(compiled["egress_policy"], EGRESS_LOCAL_ONLY)


@unittest.skipUnless(HAS_WEB_STACK, "requires Web ZoneAgent stack")
class ZoneAgentZeroEgressTests(unittest.TestCase):
    def _make_catalog(self, docs, passages):
        class FakeCatalog:
            def documents(self, zone_names):
                return list(docs)
            def search(self, query, zone_names, top_k=10, include_history=False, mode="semantic", **kw):
                return list(passages)
            def search_diagnostics(self):
                return {"status": "matched", "candidate_chunks": len(passages), "relevant_chunks": len(passages)}
        return FakeCatalog()

    def _run_agent(self, *, docs, hits, question, policy_dict, cloud_complete, local_complete, planner_complete=None, stats=None, tainted=False, previous=None, history=None, zone_label="產品驗證專區", zone_names=None):
        zone_names = zone_names or ["產品驗證專區"]
        with tempfile.TemporaryDirectory() as tmp:
            pf = _write_policy_file(Path(tmp), policy_dict)
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": pf, "KM_GENERAL_KNOWLEDGE_ENABLED": "1"}, clear=False):
                load_egress_policy(force_reload=True)
                policies = {}
                for h in hits:
                    d = h["doc"]
                    ref = ResourceRef(d["revision_id"].split(":")[0], 1, d["source_type"], d.get("source_entity_id"))
                    policies[(ref.document_id, 1, ref.source_type)] = make_acl_policy(ref)
                context, client = fixture_context(make_subject(), policies)
                self.addCleanup(client.close)
                for h in hits:
                    d = h["doc"]
                    ref = ResourceRef(d["revision_id"].split(":")[0], 1, d["source_type"], d.get("source_entity_id"))
                    context.register(d["_source_key"], d["revision_id"], ref)
                taint_calls = []
                agent = ZoneAgent(
                    self._make_catalog(docs, hits),
                    cloud_complete,
                    stats=stats,
                    planner_complete=planner_complete,
                    local_complete=local_complete,
                    conversation_tainted=tainted,
                    mark_tainted=lambda r: taint_calls.append(r),
                )
                with knowledge_scope(context):
                    result = agent.answer(
                        task_id="t-" + uuid.uuid4().hex[:8],
                        zone_label=zone_label,
                        zone_names=zone_names,
                        question=question,
                        history=[],
                        owner={"user_id": "u1"},
                        file_records={},
                        emit=lambda e: None,
                        with_stats=stats is not None,
                        trusted_previous=previous,
                        trusted_history=history,
                    )
                return result, taint_calls

    def test_pre_retrieval_blocks_external_planner_and_report_stats_before_any_call(self):
        doc_id = str(uuid.uuid4())
        ent_id = str(uuid.uuid4())
        doc = {
            "revision_id": f"{doc_id}:v1",
            "title": "Synthetic Confidential Report",
            "original_file_name": "SYN-TR-01.pdf",
            "publisher": "測試報告（CSIT）",
            "source_type": "TestReport",
            "source_entity_id": ent_id,
            "document_type": "TestReport",
            "analysis_eligible": True,
            "local_only": True,
            "egress_policy": EGRESS_LOCAL_ONLY,
            "_source_key": f"km_docs:{doc_id}:v1",
        }
        hits = [{"score": 0.95, "doc": doc, "chunk": {"chunk_index": 0, "location_label": "第 1 頁", "content": "DUT-Z9 NR SA n78 DL throughput is 95.2 Mbps (Baseline 80.0 Mbps).", "local_only": True, "egress_policy": EGRESS_LOCAL_ONLY}}]
        cloud_mock = Mock(side_effect=AssertionError("Cloud LLM must NEVER be called!"))
        planner_mock = Mock(side_effect=AssertionError("External planner must NEVER be called!"))
        stats_mock = SimpleNamespace(consult=Mock(side_effect=AssertionError("External ReportStats must NEVER be called!")))
        local_calls = []
        def local_llm(messages):
            from src.egress_governance import is_local_only_scope
            self.assertTrue(is_local_only_scope())
            local_calls.append(messages)
            return "DUT-Z9 NR SA n78 下行吞吐量為 95.2 Mbps，基準為 80.0 Mbps [S1]。\n追問：n78 上行吞吐量數值為何？"

        res, taints = self._run_agent(
            docs=[doc],
            hits=hits,
            question="請問 DUT-Z9 在 NR SA n78 的下行吞吐量是多少？",
            policy_dict={"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            cloud_complete=cloud_mock,
            local_complete=local_llm,
            planner_complete=planner_mock,
            stats=stats_mock,
        )
        cloud_mock.assert_not_called()
        planner_mock.assert_not_called()
        stats_mock.consult.assert_not_called()
        self.assertEqual(len(local_calls), 1)
        self.assertTrue(res["local_only"])
        self.assertEqual(res["egress_policy"], EGRESS_LOCAL_ONLY)
        self.assertIn("95.2 Mbps", res["answer_main"])
        self.assertTrue(taints)

    def test_mixed_query_cloud_and_local_doc_escalates_and_never_calls_cloud(self):
        cloud_id, local_id = str(uuid.uuid4()), str(uuid.uuid4())
        cloud_doc = {
            "revision_id": f"{cloud_id}:v1", "title": "Public Guide", "original_file_name": "guide.pdf",
            "publisher": "文件庫", "source_type": "DocumentLibraryFile", "source_entity_id": str(uuid.uuid4()),
            "document_type": "Manual", "analysis_eligible": True, "local_only": False, "egress_policy": EGRESS_CLOUD_ALLOWED,
            "_source_key": f"km_docs:{cloud_id}:v1",
        }
        local_doc = {
            "revision_id": f"{local_id}:v1", "title": "Private Data", "original_file_name": "priv.xlsx",
            "publisher": "文件庫", "source_type": "DocumentLibraryFile", "source_entity_id": str(uuid.uuid4()),
            "document_type": "Other", "analysis_eligible": True, "local_only": True, "egress_policy": EGRESS_LOCAL_ONLY,
            "_source_key": f"km_docs:{local_id}:v1",
        }
        hits = [
            {"score": 0.9, "doc": cloud_doc, "chunk": {"chunk_index": 0, "location_label": "第 1 頁", "content": "Public guide baseline is 50 Mbps.", "local_only": False}},
            {"score": 0.9, "doc": local_doc, "chunk": {"chunk_index": 0, "location_label": "US test", "content": "Private device US test TX is 21.4 Mbps.", "local_only": True}},
        ]
        cloud_mock = Mock(side_effect=AssertionError("Cloud LLM must NEVER be called for mixed query!"))
        local_mock = Mock(return_value="公開指南基準為 50 Mbps [S1]，內部測試 US test TX 為 21.4 Mbps [S2]。")

        # Even if catalog.documents() only listed cloud_doc (e.g., cross-zone hit), post-retrieval taint STILL escalates!
        res, taints = self._run_agent(
            docs=[cloud_doc],
            hits=hits,
            question="比較公開指南與內部測試的 TX 吞吐量",
            policy_dict={"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            cloud_complete=cloud_mock,
            local_complete=local_mock,
        )
        cloud_mock.assert_not_called()
        local_mock.assert_called_once()
        self.assertTrue(res["local_only"])
        self.assertIn("retrieved_local_only_source", taints)

    def test_sticky_conversation_taint_persists_across_zone_switch_and_keyword_deletion(self):
        cloud_mock = Mock(side_effect=AssertionError("Tainted conversation must NEVER downgrade back to cloud!"))
        local_mock = Mock(return_value="EN-DC 是 4G LTE 與 5G NR 雙連線技術。\n追問：EN-DC 與 5G SA 有何差異？")
        res, _ = self._run_agent(
            docs=[],
            hits=[],
            question="請以一般技術知識說明 EN-DC 的運作原理，不需要查詢企業內部文件。",
            policy_dict={"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            cloud_complete=cloud_mock,
            local_complete=local_mock,
            tainted=True,
            zone_label="行動通訊知識專區",
            zone_names=["行動通訊知識專區"],
        )
        cloud_mock.assert_not_called()
        local_mock.assert_called_once()
        self.assertTrue(res["local_only"])
        self.assertEqual(res["egress_policy"], EGRESS_LOCAL_ONLY)

    def test_local_model_unavailable_fails_closed_without_external_fallback(self):
        doc_id = str(uuid.uuid4())
        doc = {
            "revision_id": f"{doc_id}:v1", "title": "Secret Report", "original_file_name": "sec.pdf",
            "publisher": "測試報告（CSIT）", "source_type": "TestReport", "source_entity_id": str(uuid.uuid4()),
            "document_type": "TestReport", "analysis_eligible": True, "local_only": True, "egress_policy": EGRESS_LOCAL_ONLY,
            "_source_key": f"km_docs:{doc_id}:v1",
        }
        hits = [{"score": 0.9, "doc": doc, "chunk": {"chunk_index": 0, "location_label": "第 1 頁", "content": "DUT-Q1 throughput 77.7 Mbps.", "local_only": True}}]
        cloud_mock = Mock(side_effect=AssertionError("Cloud LLM must NEVER be called on local failure!"))
        res, _ = self._run_agent(
            docs=[doc],
            hits=hits,
            question="請摘要 DUT-Q1 報告的吞吐量數值",
            policy_dict={"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            cloud_complete=cloud_mock,
            local_complete=None,
        )
        cloud_mock.assert_not_called()
        self.assertTrue(res["local_only"])
        self.assertEqual(res["stop_reason"], "local_only_model_unavailable")
        self.assertIn("零外傳", res["answer_main"])

    def test_citation_repair_stays_local_under_local_only_scope(self):
        doc_id = str(uuid.uuid4())
        doc = {
            "revision_id": f"{doc_id}:v1", "title": "Confidential RF Report", "original_file_name": "rf.pdf",
            "publisher": "測試報告（CSIT）", "source_type": "TestReport", "source_entity_id": str(uuid.uuid4()),
            "document_type": "TestReport", "analysis_eligible": True, "local_only": True, "egress_policy": EGRESS_LOCAL_ONLY,
            "_source_key": f"km_docs:{doc_id}:v1",
        }
        hits = [{"score": 0.95, "doc": doc, "chunk": {"chunk_index": 0, "location_label": "第 2 頁", "content": "DUT-R2 TX throughput is 44.5 Mbps at 0 dB attenuation.", "local_only": True}}]
        cloud_mock = Mock(side_effect=AssertionError("Cloud LLM must NEVER be called for citation repair!"))
        calls = []
        def local_llm(messages):
            from src.egress_governance import is_local_only_scope
            self.assertTrue(is_local_only_scope())
            calls.append(len(messages))
            if len(calls) == 1:
                return "DUT-R2 在 0 dB 衰減下 TX 吞吐量為 99.9 Mbps [S1]。"  # deliberate bad value to trigger repair
            return "DUT-R2 在 0 dB 衰減下 TX 吞吐量為 44.5 Mbps [S1]。"

        res, _ = self._run_agent(
            docs=[doc],
            hits=hits,
            question="比較 DUT-R2 的 TX 吞吐量並給工程分析",
            policy_dict={"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            cloud_complete=cloud_mock,
            local_complete=local_llm,
        )
        cloud_mock.assert_not_called()
        self.assertEqual(len(calls), 2)
        self.assertIn("44.5 Mbps", res["answer_main"])
        self.assertTrue(res["local_only"])

    def test_untainted_general_knowledge_preserves_existing_cloud_path(self):
        cloud_calls = []
        def cloud_llm(messages):
            cloud_calls.append(messages)
            return "EN-DC 結合 4G LTE 主站與 5G NR 輔站以提升吞吐量。\n追問：EN-DC 與 5G SA 的差異為何？"
        local_mock = Mock(side_effect=AssertionError("Untainted pure general knowledge should preserve cloud path!"))

        # Verify catalog.documents() is NOT even called on untainted general_only (preserving empty access.dependencies for Streaming)
        with tempfile.TemporaryDirectory() as tmp:
            pf = _write_policy_file(Path(tmp), {"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]})
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": pf}, clear=False):
                pol = load_egress_policy(force_reload=True)
                bad_cat = SimpleNamespace(documents=Mock(side_effect=AssertionError("catalog.documents must not run for untainted general_only!")))
                pre_local, pre_reasons = requires_pre_retrieval_local_scope(
                    question="請以一般技術知識說明 EN-DC 的運作原理，不需要查詢企業內部文件。",
                    zone_names=["行動通訊知識專區"],
                    zone_id="mobile",
                    catalog=bad_cat,
                    conversation_tainted=False,
                    policy=pol,
                )
                self.assertFalse(pre_local)
                self.assertEqual(pre_reasons, [])
                bad_cat.documents.assert_not_called()

        res, taints = self._run_agent(
            docs=[],
            hits=[],
            question="請以一般技術知識說明 EN-DC 的運作原理，不需要查詢企業內部文件。",
            policy_dict={"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]},
            cloud_complete=cloud_llm,
            local_complete=local_mock,
            tainted=False,
            zone_label="行動通訊知識專區",
            zone_names=["行動通訊知識專區"],
        )
        self.assertEqual(len(cloud_calls), 1)
        local_mock.assert_not_called()
        self.assertFalse(res["local_only"])
        self.assertEqual(res["egress_policy"], EGRESS_CLOUD_ALLOWED)
        self.assertEqual(taints, [])

    def test_conversation_taint_redis_and_fail_closed_on_store_outage(self):
        store = {}
        class FakeRedis:
            def get(self, k): return store.get(k)
            def setex(self, k, ttl, v): store[k] = v
        r = FakeRedis()
        self.assertFalse(is_conversation_tainted(r, "conv-1"))
        mark_conversation_tainted(r, "conv-1", "test_source")
        self.assertTrue(is_conversation_tainted(r, "conv-1"))

        class BrokenRedis:
            def get(self, k): raise ConnectionError("redis down")
        with tempfile.TemporaryDirectory() as tmp:
            pf = _write_policy_file(Path(tmp), {"default_egress": "cloud_allowed", "local_only_source_types": ["TestReport"]})
            with patch.dict(os.environ, {"KM_LOCAL_ONLY_POLICY_FILE": pf}, clear=False):
                load_egress_policy(force_reload=True)
                # When egress policy is configured and taint store is unreachable -> Fail-Closed True!
                self.assertTrue(is_conversation_tainted(BrokenRedis(), "conv-1"))


if __name__ == "__main__":
    unittest.main()
