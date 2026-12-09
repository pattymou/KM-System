"""合成身分／資料；驗證實際檢索、API 與送入模型前的內容。"""
import dataclasses
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models
from src.collection_registry import CollectionRegistry
from src.knowledge_access import (AccessContext, AccessDenied, Principal, ResourceGrant,
                                  current_access, knowledge_scope)
from src.zone_pages.catalog import ZoneCatalog
from src.zone_pages.agent import ZoneAgent, TaskStore
from src.web_api.knowledge_boundary import KnowledgeBoundary
from src.csit_integration_v1.job_ids import new_job_id


def principal(department, roles="RdApplicant", **changes):
    profile = dict(account="synthetic", department=department, csit_roles=roles,
                   security_version=1, authorization_version=2, **changes)
    return Principal.from_verified_claims("https://identity.example.test/", str(uuid.uuid4()), profile)


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.client = QdrantClient(":memory:")
        self.addCleanup(self.client.close)
        self.collection = "fixture_documents"
        self.client.create_collection(self.collection, vectors_config=models.VectorParams(size=3, distance=models.Distance.COSINE))
        self.active = True
        self.grants = {}
        self.points = []
        for index, (name, scope, dept, report, state) in enumerate([
            ("shared", "shared", "", False, "Current"),
            ("rd-a", "department", "RD-A", True, "Current"),
            ("rd-b", "department", "RD-B", True, "Current"),
            ("csit-report", "department", "CSIT", True, "Current"),
            ("internal", "csit_internal", "CSIT", False, "Current"),
            ("unknown", "shared", "", False, "Current"),
            ("old", "shared", "", False, "Superseded"),
            ("deleted", "shared", "", False, "Deleted"),
        ]):
            revision = self.revision(name)
            key = f"{self.collection}:{revision}"
            if name != "unknown":
                self.grants[key] = ResourceGrant(key, revision, scope, dept, True, True, True, "fixture-v1", report)
            self.points.append(models.PointStruct(id=str(uuid.uuid4()), vector=[1., 0., 0.], payload={
                "source_entity_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "document_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "document_version": 1,
                "source_type": "TestReport" if report else "VendorFile", "doc_name": name,
                "topic_zone": "Wi-Fi", "index_state": state, "chunk_index": index,
                "content": f"fixture SENTINEL_{name}", "department": "Admin", "accessControl": {"mode": "Public"}}))
        self.client.upsert(self.collection, self.points)
        self.catalog = ZoneCatalog(self.client, lambda _: [[1., 0., 0.]], sources=((self.collection, None, "content", ()),))

    @staticmethod
    def revision(name):
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, name))+":v1"

    def context(self, who):
        return AccessContext(who, lambda _: self.active, lambda _, key, revision: self.grants.get(key))

    def docs(self, who):
        with knowledge_scope(self.context(who)):
            return {d["title"] for d in self.catalog.documents(["Wi-Fi"])}

    def test_department_matrix(self):
        for department, roles, expected in [
            ("CSIT", "CsitStaff", {"shared", "csit-report", "internal"}),
            ("RD-A", "RdApplicant", {"shared", "rd-a"}),
            ("RD-B", "RdApplicant", {"shared", "rd-b"}),
            ("CSIT", "CsitStaff Admin", {"shared", "csit-report", "internal"}),
        ]:
            with self.subTest(department=department, roles=roles):
                self.assertEqual(self.docs(principal(department, roles)), expected)

    def test_admin_cannot_bypass_report_department_even_if_shared(self):
        key = f"{self.collection}:{self.revision("rd-a")}"
        self.grants[key] = dataclasses.replace(self.grants[key], scope="shared")
        self.assertNotIn("rd-a", self.docs(principal("CSIT", "CsitStaff Admin")))

    def test_technology_and_untrusted_payload_do_not_grant_access(self):
        self.assertNotIn("unknown", self.docs(principal("RD-A")))
        self.assertNotIn("internal", self.docs(principal("RD-A")))

    def test_missing_department_and_invalid_roles_fail_closed(self):
        for department, roles in [("", "RdApplicant"), ("RD-A", "Admin"), ("CSIT", "RdApplicant CsitStaff"), ("RD-A", "RdApplicant Admin")]:
            with self.subTest(department=department, roles=roles), self.assertRaises(AccessDenied):
                principal(department, roles)

    def test_absent_context_never_reads_vector_store(self):
        with patch.object(self.client, "scroll") as scroll, self.assertRaises(AccessDenied):
            self.catalog.documents(["Wi-Fi"])
        scroll.assert_not_called()

    def test_search_and_citations_never_expose_other_department(self):
        with knowledge_scope(self.context(principal("RD-A"))):
            hits = self.catalog.search("SENTINEL", ["Wi-Fi"], top_k=30, include_history=True)
            self.assertEqual({h["doc"]["title"] for h in hits}, {"shared", "rd-a"})
            for h in hits:
                chunks, _ = self.catalog.chunks(h["doc"])
                self.assertTrue(all("SENTINEL_rd-b" not in c["content"] for c in chunks))

    def test_llm_context_filters_history_and_denied_sources(self):
        messages = []
        stats = SimpleNamespace(consult=lambda *_: self.fail("未授權數值不可送入模型"))
        def complete(value):
            messages.extend(value)
            return "已核准的資料 [S1]"
        with knowledge_scope(self.context(principal("RD-A"))):
            answer = ZoneAgent(self.catalog, complete, stats=stats).answer(task_id="fixture", zone_label="Wi-Fi", zone_names=["Wi-Fi"],
                question="合成問題", history=[{"role": "assistant", "content": "SENTINEL_rd-b 歷史內容"}],
                owner={}, file_records={}, emit=lambda _: None, with_stats=False)
        serialized = json.dumps(messages)
        self.assertIn("SENTINEL_shared", serialized)
        self.assertIn("SENTINEL_rd-a", serialized)
        for sentinel in ["rd-b", "csit-report", "internal", "unknown", "old", "deleted"]:
            self.assertNotIn("SENTINEL_"+sentinel, serialized)
        self.assertTrue(answer["citations"])

    def test_stats_planner_also_excludes_unverified_client_history(self):
        from contextlib import nullcontext
        from src.zone_pages.stats import ReportStats
        messages, calls = [], []
        def complete(value):
            messages.extend(value)
            calls.append(value)
            return '{"needed":false}' if len(calls) == 1 else '已核准的資料 [S1]'
        cat = {'wifi_throughput': {'products': [], 'metrics': [], 'dims': {}, 'cases': [], 'series': []}}
        stats = ReportStats(complete, lambda: nullcontext(SimpleNamespace(catalog=lambda: cat)))
        with knowledge_scope(self.context(principal('RD-A'))):
            ZoneAgent(self.catalog, complete, stats=stats).answer(task_id='fixture', zone_label='Wi-Fi', zone_names=['Wi-Fi'],
                question='合成問題平均', history=[{'role':'user','content':'SENTINEL_rd-b 舊授權內容'}],
                owner={}, file_records={}, emit=lambda _: None, with_stats=True)
        self.assertEqual(len(calls), 2)  # the actual stats planner and answer paths
        self.assertFalse('SENTINEL_rd-b' in json.dumps(messages), '未授權舊對話不可進入查詢規劃或回答模型')
        self.assertIn('SENTINEL_rd-a', json.dumps(messages))

    def test_vector_query_itself_is_limited_to_authorized_revisions(self):
        with knowledge_scope(self.context(principal("RD-A"))), patch.object(self.client, "query_points", wraps=self.client.query_points) as query:
            self.catalog.search("fixture", ["Wi-Fi"])
            predicate = str(query.call_args.kwargs["query_filter"].model_dump())
            self.assertIn(self.revision("rd-a").split(":")[0], predicate)
            self.assertNotIn(self.revision("rd-b").split(":")[0], predicate)
            self.assertNotIn(self.revision("csit-report").split(":")[0], predicate)

    def test_revoked_between_retrieval_and_model_call_never_reaches_model(self):
        complete = unittest.mock.Mock()
        search = self.catalog.search
        def revoked(*args, **kwargs):
            hits = search(*args, **kwargs)
            self.active = False
            return hits
        with knowledge_scope(self.context(principal("RD-A"))), patch.object(self.catalog, "search", side_effect=revoked):
            with self.assertRaises(AccessDenied):
                ZoneAgent(self.catalog, complete).answer(task_id="fixture", zone_label="fixture", zone_names=["Wi-Fi"], question="合成問題",
                    history=[], owner={}, file_records={}, emit=lambda _: None)
        complete.assert_not_called()

    def test_vector_failure_is_not_reported_as_empty_success(self):
        with knowledge_scope(self.context(principal("RD-A"))), patch.object(self.client, "scroll", side_effect=OSError):
            with self.assertRaisesRegex(RuntimeError, "KM_VECTOR_READ_FAILED"):
                self.catalog.documents(["Wi-Fi"])

    def test_direct_denied_chunk_cannot_use_captured_document(self):
        with knowledge_scope(self.context(principal("RD-B"))):
            document = next(d for d in self.catalog.documents(["Wi-Fi"]) if d["title"] == "rd-b")
        with knowledge_scope(self.context(principal("RD-A"))), self.assertRaises(AccessDenied):
            self.catalog.chunks(document)

    def test_source_acl_change_and_deletion_invalidate_existing_catalog(self):
        who = principal("RD-A")
        self.assertIn("rd-a", self.docs(who))
        key = f"{self.collection}:{self.revision("rd-a")}"
        self.grants[key] = dataclasses.replace(self.grants[key], source_allows=False)
        self.assertNotIn("rd-a", self.docs(who))
        self.grants[key] = dataclasses.replace(self.grants[key], source_allows=True, active=False)
        self.assertNotIn("rd-a", self.docs(who))

    def test_subject_revocation_denies_all_sources(self):
        who = principal("RD-A")
        self.assertIn("shared", self.docs(who))
        self.active = False
        # Global identity revocation fails closed instead of resembling an empty catalogue.
        with self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):self.docs(who)

    def test_cached_answer_rechecks_authority_and_subject_version(self):
        cache = {}
        redis = SimpleNamespace(set=lambda k, v, **_: cache.__setitem__(k, v), get=cache.get)
        store = TaskStore(redis)
        who = principal("RD-A")
        key = f"{self.collection}:{self.revision("rd-a")}"
        with knowledge_scope(self.context(who)):
            store.save("fixture", {"answer_main": "SENTINEL_rd-a", "_authority_sources": [(key, self.revision("rd-a"))]})
            self.assertEqual(store.get("fixture")["answer_main"], "SENTINEL_rd-a")
            self.grants[key] = dataclasses.replace(self.grants[key], source_allows=False)
            with self.assertRaises(AccessDenied): store.get("fixture")
        with knowledge_scope(self.context(dataclasses.replace(who, authorization_version=3))), self.assertRaises(AccessDenied):
            store.get("fixture")

    def test_deleted_or_superseded_never_reenters_historical_context(self):
        with knowledge_scope(self.context(principal("RD-A"))):
            self.assertFalse(any(h["doc"]["title"] in {"old", "deleted"}
                                 for h in self.catalog.search("歷史 舊版", ["Wi-Fi"], include_history=True)))

    def test_unknown_source_and_revision_mismatch_denied(self):
        context = self.context(principal("RD-A"))
        for key, revision in [("unknown", "v1"), (f"{self.collection}:{self.revision("rd-a")}", "v2")]:
            with self.assertRaises(AccessDenied): context.require(key, revision)

    def test_real_api_search_chunks_and_ai_department_matrix(self):
        from fastapi import HTTPException
        app = FastAPI()
        captured = []
        @app.get("/api/zones/fixture/documents/{revision}/chunks")
        def chunks(revision):
            doc = self.catalog.document(["Wi-Fi"], revision)
            if doc is None: raise HTTPException(404)
            return self.catalog.chunks(doc)[0]
        @app.post("/api/zones/fixture/search")
        def search():
            return self.catalog.search("fixture", ["Wi-Fi"], top_k=30)
        @app.post("/api/zones/fixture/agent")
        def answer():
            def complete(messages):
                captured.append(json.dumps(messages))
                return "合成回答 [S1]"
            return ZoneAgent(self.catalog, complete).answer(task_id="synthetic-api", zone_label="Wi-Fi", zone_names=["Wi-Fi"],
                question="合成問題", history=[], owner={}, file_records={}, emit=lambda _: None)
        with patch("src.web_api.knowledge_boundary.verify_entry_session", return_value={"sub": "synthetic", "role": "admin", "epoch": 1}), \
             patch("src.web_api.knowledge_boundary.ControlRegistry.from_environment"):
            for department, roles, expected in [
                ("RD-A", "RdApplicant", {"shared", "rd-a"}),
                ("RD-B", "RdApplicant", {"shared", "rd-b"}),
                ("CSIT", "CsitStaff", {"shared", "csit-report", "internal"}),
                ("CSIT", "CsitStaff Admin", {"shared", "csit-report", "internal"}),
            ]:
                with self.subTest(department=department, roles=roles):
                    who = principal(department, roles)
                    with TestClient(KnowledgeBoundary(app, lambda _: self.context(who))) as client:
                        response = client.post("/api/zones/fixture/search")
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual({h["doc"]["title"] for h in response.json()}, expected)
                        for name in ("shared", "rd-a", "rd-b", "csit-report", "internal", "unknown"):
                            self.assertEqual(client.get(f"/api/zones/fixture/documents/{self.revision(name)}/chunks").status_code,
                                             200 if name in expected else 404)
                        self.assertEqual(client.post("/api/zones/fixture/agent").status_code, 200)
                        for name in {"rd-a", "rd-b", "csit-report", "internal", "unknown"} - expected:
                            self.assertNotIn("SENTINEL_"+name, captured[-1])


class RegistryAndIdTests(unittest.TestCase):
    def test_source_overlay_accepts_only_identical_text_line_endings(self):
        from tools.km_dev_ready.core import overlay_source
        from tools.km_recovery.core import GateError
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/"src/fixture.py"
            target.parent.mkdir()
            target.write_bytes(b"a = 1\r\nb = 2\r\n")
            overlay_source(None, ["src/fixture.py"], lambda _: b"a = 1\nb = 2\n", lambda _: b"a = 3\n", directory)
            self.assertEqual(target.read_bytes(), b"a = 3\n")
            target.write_bytes(b"a = 99\r\nb = 2\r\n")
            with self.assertRaises(GateError):
                overlay_source(None, ["src/fixture.py"], lambda _: b"a = 1\nb = 2\n", lambda _: b"a = 3\n", directory)

    def test_isolated_registry_has_no_formal_fallback(self):
        registry = CollectionRegistry.from_environment({"KM_ENV": "dev_isolated", "KM_COLLECTION_NAMESPACE": "fixture_", "KM_CSIT_QDRANT_COLLECTION": "fixture_documents"})
        self.assertEqual(registry.documents, "fixture_documents")
        self.assertEqual([source[0] for source in registry.sources()], ["fixture_documents"])

    def test_unknown_or_cross_environment_collection_denied(self):
        for extra in [{}, {"KM_CSIT_QDRANT_COLLECTION": "knowledge_base"}, {"KM_CSIT_QDRANT_COLLECTION": "fixture_docs", "KM_REPORT_QDRANT_COLLECTION": "ai_km_knowledge_v1"}]:
            with self.assertRaises(ValueError):
                CollectionRegistry.from_environment({"KM_ENV": "dev_isolated", "KM_COLLECTION_NAMESPACE": "fixture_", **extra})

    def test_same_sequence_is_unique_across_namespaces_and_database_clones(self):
        values = set()
        for namespace in ("dev-iso", "other-env", "dev-iso"):
            with patch.dict(os.environ, {"KM_JOB_NAMESPACE": namespace}):
                for kind in ("ING", "EQAGG", "DOC", "DEL", "CHANGE"):
                    value = new_job_id(kind, 1)
                    self.assertTrue(value.startswith(f"KM-{kind}-{namespace}-000001-"))
                    self.assertLessEqual(len(value), 128)
                    self.assertNotIn(value, values)
                    self.assertNotEqual(value, f"KM-{kind}-000001")
                    values.add(value)

    def test_invalid_namespace_fails_instead_of_silent_fallback(self):
        with patch.dict(os.environ, {"KM_JOB_NAMESPACE": "invalid namespace"}), self.assertRaises(ValueError):
            new_job_id("ING", 1)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.called = []
        @self.app.get("/api/graphrag/search")
        def legacy():
            self.called.append("legacy")
            return {"content": "不得外洩"}
        @self.app.get("/api/zones/fixture/overview")
        def adapted():
            return {"subject": current_access().principal.subject}
        @self.app.get("/health")
        def health(): return {"status": "ok"}
        self.who = principal("RD-A")
        self.scope = AccessContext(self.who, lambda _: True, lambda *_: None)
        self.session = patch("src.web_api.knowledge_boundary.verify_entry_session", return_value={"sub": "local-fixture", "role": "admin", "epoch": 1})
        self.registry = patch("src.web_api.knowledge_boundary.ControlRegistry.from_environment")
        self.session.start(); self.registry.start()
        self.addCleanup(self.session.stop); self.addCleanup(self.registry.stop)

    def test_unadapted_apis_do_not_reach_any_storage_handler(self):
        with TestClient(KnowledgeBoundary(self.app, lambda _: self.scope)) as client:
            for path in ["/api/graphrag/search", "/api/reports/export", "/api/chat/history", "/download/private"]:
                self.assertEqual(client.get(path).status_code, 403)
        self.assertEqual(self.called, [])

    def test_real_missing_source_adapter_remains_closed(self):
        with TestClient(KnowledgeBoundary(self.app)) as client:
            response = client.get("/api/zones/fixture/overview")
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "KM_CENTRAL_SESSION_REQUIRED")
            self.assertEqual(client.get("/health").status_code, 200)

    def test_legacy_websocket_cannot_bypass_http_authorization(self):
        from starlette.websockets import WebSocketDisconnect
        with TestClient(KnowledgeBoundary(self.app)) as client, self.assertRaises(WebSocketDisconnect) as error:
            with client.websocket_connect("/ws"): pass
        self.assertEqual(error.exception.code, 4403)

    def test_verified_context_reaches_adapted_api(self):
        with TestClient(KnowledgeBoundary(self.app, lambda _: self.scope)) as client:
            self.assertEqual(client.get("/api/zones/fixture/overview").json()["subject"], self.who.subject)
        with self.assertRaises(AccessDenied): current_access()


if __name__ == "__main__": unittest.main()
