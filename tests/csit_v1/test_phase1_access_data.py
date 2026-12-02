"""僅合成資料：持久化 Job ID、DEV Collection 及版本／刪除驗證。"""
import dataclasses
import hashlib
import os
import uuid
from unittest.mock import patch
import pytest
from src.csit_integration_v1.v2_models import DocumentJobRequest, MetadataChangeRequest, V2DeletionRequest
from src.csit_integration_v1.doclib_models import DocLibRequest
from test_v2_spec14 import job_body, change_body, del_body, vrepo
from test_doclib_v13 import request_body
from test_equipment_aggregate import _request


def test_all_cross_system_kinds_use_namespace_and_keep_replays(vrepo, monkeypatch):
    monkeypatch.setenv("KM_JOB_NAMESPACE", "fixture-env")
    body = job_body("VendorFile")
    ingestion = DocumentJobRequest.model_validate(body)
    doc = DocLibRequest.model_validate(request_body())
    change = MetadataChangeRequest.model_validate(change_body(body))
    aggregate = _request([])
    rows = [(vrepo.submit_job(ingestion), "km_job_id", "ING", lambda: vrepo.submit_job(ingestion)),
            (vrepo.submit(doc), "km_job_id", "DOC", lambda: vrepo.submit(doc)),
            (vrepo.submit_change(change), "km_change_job_id", "CHANGE", lambda: vrepo.submit_change(change)),
            (vrepo.submit_equipment_aggregate_request(aggregate), "km_job_id", "EQAGG", lambda: vrepo.submit_equipment_aggregate_request(aggregate))]
    identifiers = []
    for row, field, kind, replay in rows:
        value = row[field]
        assert value.startswith(f"KM-{kind}-fixture-env-")
        assert replay()[field] == value
        identifiers.append(value)
    deletion = V2DeletionRequest.model_validate(del_body(body))
    value = vrepo.submit_deletion_v2(deletion)["km_deletion_job_id"]
    assert value.startswith("KM-DEL-fixture-env-")
    assert vrepo.submit_deletion_v2(deletion)["km_deletion_job_id"] == value
    identifiers.append(value)
    assert len(set(identifiers)) == 5


def test_completed_legacy_id_and_new_database_clone_sequence_remain_distinct(vrepo, monkeypatch):
    legacy = DocumentJobRequest.model_validate(job_body("VendorFile"))
    vrepo.submit_job(legacy)
    # 此 fixture 是獨立臨時 schema，模擬既有 Completed 紀錄，不改實際工作表。
    with vrepo.connect() as c:
        c.execute("UPDATE km_csit_v2_jobs SET km_job_id='KM-ING-000001',status='Completed' WHERE event_id=%s", (legacy.eventId,))
    ids = ["KM-ING-000001"]
    for namespace in ("fixture-a", "fixture-b"):
        monkeypatch.setenv("KM_JOB_NAMESPACE", namespace)
        with vrepo.connect() as c:
            c.execute("ALTER SEQUENCE km_csit_v2_job_seq RESTART WITH 1")
        ids.append(vrepo.submit_job(DocumentJobRequest.model_validate(job_body("VendorFile")))["km_job_id"])
        old = vrepo.submit_job(legacy)
        assert old["km_job_id"] == "KM-ING-000001" and old["status"] == "Completed"
    with vrepo.connect() as c:
        c.execute("CREATE TEMP TABLE received_job_ids(km_job_id text UNIQUE)")
        for value in ids: c.execute("INSERT INTO received_job_ids VALUES(%s)", (value,))
        assert c.execute("SELECT count(*) AS n FROM received_job_ids").fetchone()["n"] == 3


@pytest.mark.skipif(os.getenv("KM_PHASE1_LIVE_SYNTHETIC") != "true", reason="需要明確的隔離 DEV 合成資料測試授權")
def test_real_dev_vector_write_search_citation_supersede_and_delete():
    from urllib.parse import urlsplit
    from qdrant_client import QdrantClient, models
    from src.collection_registry import CollectionRegistry
    from src.knowledge_access import AccessContext, Principal, ResourceGrant, knowledge_scope
    from src.zone_pages.catalog import ZoneCatalog
    from src.csit_integration_v1.v2_pipeline import V2QdrantWriter
    assert os.environ["KM_ENV"] == "dev_isolated"
    assert urlsplit(os.environ["QDRANT_URL"]).hostname == "dev_qdrant"
    collection = "dev_iso_phase1_"+uuid.uuid4().hex
    client = QdrantClient(url=os.environ["QDRANT_URL"], api_key=os.environ["QDRANT_API_KEY"], timeout=10)
    client.create_collection(collection, vectors_config=models.VectorParams(size=3, distance=models.Distance.COSINE))
    try:
        with patch.dict(os.environ, {"KM_COLLECTION_NAMESPACE": "dev_iso_", "KM_CSIT_QDRANT_COLLECTION": collection,
                                     "KM_CSIT_DOCLIB_QDRANT_COLLECTION": collection, "KM_REPORT_QDRANT_COLLECTION": ""}):
            registry = CollectionRegistry.from_environment()
            writer = V2QdrantWriter(client, registry.documents, lambda texts: [[1., 0., 0.]]*len(texts), 400)
            catalog = ZoneCatalog(client, lambda _: [[1., 0., 0.]])
            job = dict(source_type="VendorFile", source_entity_id=str(uuid.uuid4()), document_id=str(uuid.uuid4()), version=1,
                       csit_job_id=str(uuid.uuid4()), event_id=str(uuid.uuid4()), original_file_name="synthetic-phase1.txt",
                       expected_sha256=hashlib.sha256(b"synthetic-v1").hexdigest(), request_payload={})
            grants = {}
            def grant_for(value, active=True):
                revision = f"{value['document_id']}:v{value['version']}"
                key = f"{collection}:{revision}"
                grants[key] = ResourceGrant(key, revision, "department", "RD-A", True, active, True, "synthetic-v1", True)
                return key
            old_key = grant_for(job)
            who = Principal.from_verified_claims("https://identity.example.test/", str(uuid.uuid4()),
                dict(account="synthetic", department="RD-A", csit_roles="RdApplicant", security_version=1, authorization_version=1))
            context = AccessContext(who, lambda _: True, lambda _, key, revision: grants.get(key))
            writer.write("synthetic-v1", job, overrides={"topic_zone": "fixture"})
            with knowledge_scope(context):
                hits = catalog.search("合成問題", ["fixture"])
                assert len(hits) == 1 and hits[0]["chunk"]["content"] == "synthetic-v1"
                assert catalog.chunks(hits[0]["doc"])[0][0]["content"] == "synthetic-v1"
                new = {**job, "version": 2, "event_id": str(uuid.uuid4()), "expected_sha256": hashlib.sha256(b"synthetic-v2").hexdigest()}
                writer.write("synthetic-v2", new, overrides={"topic_zone": "fixture"})
                new_key = grant_for(new)
                writer.set_state(job["document_id"], 1, job["expected_sha256"], "Superseded")
                grants[old_key] = dataclasses.replace(grants[old_key], current=False)
                hits = catalog.search("舊版", ["fixture"], include_history=True)
                assert [h["chunk"]["content"] for h in hits] == ["synthetic-v2"]
                writer.delete(new)
                assert client.count(collection, count_filter=writer.flt(new["source_entity_id"], new["document_id"], 2), exact=True).count == 0
                grants[new_key] = dataclasses.replace(grants[new_key], active=False)
                assert catalog.search("合成問題", ["fixture"]) == []
                # 即使讀到延遲／殘留索引，也不能繞過來源端的刪除或權限撤銷。
                writer.write("synthetic-v2", new, overrides={"topic_zone": "fixture"})
                assert catalog.search("合成問題", ["fixture"]) == []
    finally:
        client.delete_collection(collection)
        client.close()
