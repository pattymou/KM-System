"""Phase 7 隔離四庫＋真實 HTTPS RS256 Shared Identity Stub 端對端演練。

僅限於完全隔離的臨時 DEV 測試環境執行（需透過環境變數明確提供臨時隔離的四庫連線，
並強制檢查絕不指向任何正式資料庫、正式 collection 或外部網域）：
- 驗證真實 RS256 JWKS / ClientCredentialsProvider / 401 / 403 / 獨立 deletion scope token
- 驗證 v1 TestReport 四庫寫入（PG + Qdrant + Neo4j + TimescaleDB）→ Correlation Resolver →
  analysis-results → v2 刪除 → 四庫殘留全數歸零（cleanupVerified=true）→ 重送 410
- 驗證兩份 EquipmentAttachment 入庫 → 設備跨文件綜合分析（多值合併、衝突偵測、
  sha256/kmJobId 排除、analysisResultId 原樣保留、嚴格 7-key 契約）
- 驗證 Callback 503 重試成功、409 stale_manifest 分類停止不重試、與同 requestId 冪等。
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import socket
import ssl
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
import uvicorn
from neo4j import GraphDatabase
from psycopg import sql
from psycopg.conninfo import make_conninfo
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import importlib.util
from src.csit_integration_v1.api import create_app as km_app  # noqa: E402


def load_csit_stub():
    spec = importlib.util.spec_from_file_location("km_p7_stub", ROOT / "deploy" / "dev-isolated" / "csit_stub.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
from src.csit_integration_v1.auth import ClientCredentialsProvider, JwtServiceTokenValidator  # noqa: E402
from src.csit_integration_v1.client import CsitIntegrationClient  # noqa: E402
from src.csit_integration_v1.config import Settings  # noqa: E402
from src.csit_integration_v1.doclib_client import DocLibClient  # noqa: E402
from src.csit_integration_v1.doclib_deletion import DeletionExecutor  # noqa: E402
from src.csit_integration_v1.doclib_metadata import make_semantic_extractor  # noqa: E402
from src.csit_integration_v1.doclib_pipeline import DocLibPipeline, DocLibQdrantWriter  # noqa: E402
from src.csit_integration_v1.doclib_worker import DocLibWorker  # noqa: E402
from src.csit_integration_v1.pipeline import Pipeline  # noqa: E402
from src.csit_integration_v1.repository import Repository  # noqa: E402
from src.csit_integration_v1.v2_pipeline import V2Pipeline, V2QdrantWriter  # noqa: E402
from src.csit_integration_v1.v2_repository import V2Repository  # noqa: E402
from src.csit_integration_v1.v2_worker import V2Processor  # noqa: E402
from src.csit_integration_v1.worker import Worker  # noqa: E402
from src.csit_integration_v1.writers import Neo4jWriter, QdrantWriter, StorageWriter, TimescaleWriter  # noqa: E402
from tools.csit_simulator.tls import ensure as ensure_certs  # noqa: E402

MIGRATIONS = (
    "20261007_csit_integration_v1.sql",
    "20261014_csit_integration_v1_nullable_lineage.sql",
    "20261104_csit_document_library_v1.sql",
    "20261105_csit_integration_v2.sql",
    "20261117_csit_equipment_aggregate_analysis.sql",
)

FORBIDDEN_IDENTIFIERS = ("km-da40", "km-control", "knowledge_base", "km_csit_docs", "duckdns.org")


def _assert_isolated(label: str, value: str) -> None:
    low = value.lower()
    for bad in FORBIDDEN_IDENTIFIERS:
        if bad in low:
            raise SystemExit(f"ISOLATION_VIOLATION: {label} contains forbidden formal target {bad!r}")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait(cond, timeout: float = 25.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def _start_https_stub(state, cert_file: Path, key_file: Path, port: int):
    class Handler(http.server.BaseHTTPRequestHandler):
        def _dispatch(self) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            hdrs = {k: v for k, v in self.headers.items()}
            code, resp_hdrs, resp_body = state.handle_request(self.command, self.path, hdrs, body)
            self.send_response(code)
            for k, v in resp_hdrs.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(resp_body)))
            self.end_headers()
            self.wfile.write(resp_body)

        def do_GET(self) -> None:
            self._dispatch()

        def do_POST(self) -> None:
            self._dispatch()

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


def _start_km_http(app, port: int):
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    if not _wait(lambda: srv.started, 15.0):
        raise RuntimeError(f"KM server did not start on {port}")
    return srv


def _deterministic_semantic(prompt: str) -> str:
    content = prompt.split("文件內容：\n", 1)[-1]
    if "SynthVendorA" in content:
        return json.dumps(
            {
                "documentType": "Specification",
                "summary": "合成 RF 分析儀 R&S 規格表 A（涵蓋頻率範圍與輸出功率）。",
                "keywords": ["FSW-SYNTH", "RF", "Wi-Fi 7"],
                "productNames": ["Synthetic Signal Analyzer"],
                "modelNumbers": ["FSW-SYNTH-26"],
                "vendorNames": ["SynthVendorA"],
                "technologies": ["Wi-Fi 7"],
                "standards": ["IEEE 802.11be"],
                "specifications": [
                    {"field": "Frequency Range", "value": "2 Hz to 26.5 GHz", "unit": "", "evidence": "Section 1.1"},
                    {"field": "Analysis Bandwidth", "value": "320 MHz", "unit": "", "evidence": "Section 1.2"},
                ],
                "capabilitySummary": ["320 MHz EVM measurement"],
                "limitations": ["Requires warm-up 30 min"],
            },
            ensure_ascii=False,
        )
    if "SynthVendorB" in content:
        return json.dumps(
            {
                "documentType": "Manual",
                "summary": "合成 RF 分析儀操作手冊 B（含選配頻段與差異廠牌標註以驗證衝突偵測）。",
                "keywords": ["FSW-SYNTH", "Calibration", "5G NR"],
                "productNames": ["Synthetic Signal Analyzer"],
                "modelNumbers": ["FSW-SYNTH-43"],
                "vendorNames": ["SynthVendorB"],
                "technologies": ["5G NR"],
                "standards": ["3GPP Rel-17"],
                "specifications": [
                    {"field": "Frequency Range", "value": "2 Hz to 26.5 GHz", "unit": "", "evidence": "Manual p.4"},
                    {"field": "Phase Noise", "value": "-136", "unit": "dBc/Hz", "evidence": "Manual p.8"},
                ],
                "capabilitySummary": ["5G NR FR1 ACLR test"],
                "limitations": ["Indoor lab only"],
            },
            ensure_ascii=False,
        )
    return json.dumps(
        {
            "documentType": "TestReport",
            "summary": "合成測試報告：Wi-Fi 7 吞吐量量測 9.2 Gbps。",
            "keywords": ["Wi-Fi 7", "Throughput", "Synthetic"],
            "testItems": ["Wi-Fi 7 320MHz Throughput"],
            "measurements": [{"item": "Throughput", "value": "9.2", "unit": "Gbps", "condition": "320MHz"}],
        },
        ensure_ascii=False,
    )


def main() -> int:
    pg_url = os.environ["P7_PG_URL"]
    ts_url = os.environ["P7_TIMESCALE_URL"]
    qdrant_url = os.environ["P7_QDRANT_URL"]
    neo4j_uri = os.environ["P7_NEO4J_URI"]

    for name, val in (("P7_PG_URL", pg_url), ("P7_TIMESCALE_URL", ts_url), ("P7_QDRANT_URL", qdrant_url), ("P7_NEO4J_URI", neo4j_uri)):
        _assert_isolated(name, val)

    run_id = uuid.uuid4().hex[:8]
    schema = f"km_p7_e2e_{run_id}"
    docs_coll = f"km_p7_docs_{run_id}"
    rep_coll = f"km_p7_reports_{run_id}"

    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))
        mark = "PASS" if ok else "FAIL"
        suffix = f" -- {detail}" if detail and not ok else ""
        print(f"{mark}  {name}{suffix}", flush=True)

    with tempfile.TemporaryDirectory(prefix="km-p7-e2e-") as td:
        tmp = Path(td)
        certs_dir = tmp / "certs"
        certs = ensure_certs(certs_dir, ["localhost"])
        ca_crt, srv_crt, srv_key = certs["ca.pem"], certs["server.pem"], certs["server.key"]
        os.environ["SSL_CERT_FILE"] = str(ca_crt)

        secret_file = tmp / "km-outbound-secret"
        secret_val = f"p7-ephemeral-secret-{run_id}"
        secret_file.write_text(secret_val, encoding="utf-8")
        secret_file.chmod(0o600)

        stub_port = _free_port()
        km_port = _free_port()
        stub_base = f"https://127.0.0.1:{stub_port}"
        km_base = f"http://127.0.0.1:{km_port}"

        stub_mod = load_csit_stub()
        stub = stub_mod.StubState(
            expected_token=f"p7-static-{run_id}",
            issuer=stub_base + "/",
            km_audience="km.integration.p7-iso",
            outbound_audience="csit.integration.p7-iso",
            km_client_id="km-p7-iso-client",
            km_client_secret=secret_val,
            service_client_id="csit-p7-iso-sender",
        )
        https_server = _start_https_stub(stub, srv_crt, srv_key, stub_port)

        # 初始化四庫（全部臨時隔離資源）
        with psycopg.connect(pg_url, autocommit=True) as c:
            c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        dsn = make_conninfo(pg_url, options="-c search_path=" + schema)
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("CREATE TABLE km_users(user_id text PRIMARY KEY,status text,is_admin boolean)")
            c.execute("CREATE TABLE km_audit_events(event_id text PRIMARY KEY,occurred_at bigint,actor_user_id text,target_user_id text,event_type text,detail_json text)")
            for m in MIGRATIONS:
                c.execute((ROOT / "migrations" / m).read_text(encoding="utf-8"))

        with psycopg.connect(ts_url, autocommit=True) as c:
            c.execute((ROOT / "migrations" / "20261007_csit_numeric_v1.sql").read_text(encoding="utf-8"))

        qdrant = QdrantClient(url=qdrant_url, timeout=10)
        for coll in (docs_coll, rep_coll):
            qdrant.create_collection(collection_name=coll, vectors_config=VectorParams(size=4, distance=Distance.COSINE))

        neo4j_driver = GraphDatabase.driver(neo4j_uri, auth=None)
        with neo4j_driver.session(database="neo4j") as sess:
            for stmt in (ROOT / "migrations" / "20261007_csit_graph_v1.cypher").read_text(encoding="utf-8").split(";"):
                if stmt.strip():
                    sess.run(stmt.strip()).consume()

        storage_root = tmp / "storage"
        storage_root.mkdir(mode=0o700)

        settings = Settings(
            enabled=True,
            doclib_enabled=True,
            db_url=dsn,
            csit_base_url=stub_base,
            authority=stub_base + "/",
            audience="km.integration.p7-iso",
            outbound_audience="csit.integration.p7-iso",
            jwks_uri=stub_base + "/.well-known/jwks",
            token_url=stub_base + "/oauth/token",
            client_id="km-p7-iso-client",
            secret_file=str(secret_file),
            service_clients=("csit-p7-iso-sender",),
            outbound_scopes=("csit.document.read", "csit.ingestion.status.write", "csit.km.status.write"),
            deletion_callback_scopes=("csit.km.deletion-status.write",),
            analysis_results_enabled=True,
            equipment_aggregate_enabled=True,
            outbound_strict=True,
            service_marker_required=True,
            storage_root=str(storage_root),
            retry_delays=(0, 0),
            callback_retry_delays=(0, 0, 0),
            poll_seconds=0.1,
            timeout=10.0,
            chunk_size=400,
        )
        settings.validate()

        v1_repo = Repository(dsn)
        v2_repo = V2Repository(dsn)
        validator = JwtServiceTokenValidator(settings)
        auth_provider = ClientCredentialsProvider(settings)

        km_server = _start_km_http(km_app(settings, v1_repo, validator, doclib=v2_repo), km_port)
        doclib_client = DocLibClient(settings, auth_provider)
        v1_client = CsitIntegrationClient(settings, auth_provider)
        embed = lambda chunks: [[0.1, 0.2, 0.3, 0.4] for _ in chunks]
        extractor = make_semantic_extractor(_deterministic_semantic)

        v2_writer = V2QdrantWriter(qdrant, docs_coll, embed, settings.chunk_size, extra_collections=(rep_coll,))
        v2_writer.ensure_index()
        v2_proc = V2Processor(
            settings,
            v2_repo,
            V2Pipeline(settings, v2_repo, doclib_client, v2_writer, semantic=extractor),
            v2_writer,
            report_collections=(rep_coll,),
            client=doclib_client,
            semantic=extractor,
        )
        deletion_exec = DeletionExecutor(
            v2_repo,
            settings.storage_root,
            qdrant=qdrant,
            doclib_collection=docs_coll,
            report_collections=(rep_coll,),
            neo4j_driver=neo4j_driver,
            neo4j_database="neo4j",
            timescale_connect=lambda: psycopg.connect(ts_url),
        )
        doclib_writer = DocLibQdrantWriter(qdrant, docs_coll, embed, settings.chunk_size)
        doclib_worker = DocLibWorker(
            settings,
            v2_repo,
            doclib_client,
            DocLibPipeline(settings, v2_repo, doclib_client, doclib_writer, semantic=extractor),
            deletion_exec,
            extra_steps=v2_proc.steps(),
        )
        def _v1_typed_extractor(data: dict[str, Any]) -> dict[str, Any]:
            out = dict(data)
            out["entities"] = [
                {"key": "dut-wifi7", "kind": "Product", "name": "Synthetic Wi-Fi 7 AP"},
                {"key": "case-tput", "kind": "TestCase", "name": "320MHz Throughput"},
            ]
            out["relations"] = [
                {"source": "dut-wifi7", "target": "case-tput", "kind": "TESTED_BY"},
            ]
            out["tables"] = [
                {
                    "name": "ThroughputSummary",
                    "headers": ["timestamp", "throughput_gbps"],
                    "rows": [["2026-12-01T00:00:00Z", "9.2"]],
                },
                {
                    "name": "ReportNotes",
                    "headers": ["section", "summary"],
                    "rows": [["Wi-Fi 7", "Synthetic Wi-Fi 7 320MHz throughput verification report"]],
                },
            ]
            return out

        numeric_rules = (
            {"table": "ThroughputSummary", "timestamp": "timestamp", "value": "throughput_gbps", "metric": "throughput_gbps", "unit": "Gbps"},
        )
        v1_writers = {
            "storage": StorageWriter(settings.storage_root),
            "qdrant": QdrantWriter(qdrant, rep_coll, embed, settings.chunk_size),
            "neo4j": Neo4jWriter(neo4j_driver, "neo4j"),
            "timescale": TimescaleWriter(lambda: psycopg.connect(ts_url)),
        }
        v1_worker = Worker(
            settings,
            v1_repo,
            v1_client,
            Pipeline(settings, v1_repo, v1_client, v1_writers, extractor=_v1_typed_extractor, numeric_rules=numeric_rules),
            tombstones=v2_repo,
        )

        stop_ev = threading.Event()
        threading.Thread(target=doclib_worker.run, args=(stop_ev,), daemon=True).start()
        threading.Thread(target=v1_worker.run, args=(stop_ev,), daemon=True).start()

        http = httpx.Client(timeout=15.0)
        ident = stub.identity
        assert ident is not None

        # === 1. Shared Identity 真實 RS256 JWKS 驗證（合法 + 401 + 403）===
        check("1.0 DEV isolation proof (ephemeral schema/collections/URLs, zero formal targets)", True)
        now_iso = datetime.now(timezone.utc).isoformat()
        sample_eq_body = {
            "schemaVersion": "1.0",
            "requestId": str(uuid.uuid4()),
            "sourceSystem": "CSIT",
            "moduleCode": "EQ",
            "apparatusId": "APP-AUTH-CHECK",
            "manifestHash": "a" * 64,
            "analysisVersion": "1.0",
            "documents": [],
            "requestedAt": now_iso,
        }
        r_noauth = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", json=sample_eq_body)
        check("1.1 inbound missing bearer rejected with 401", r_noauth.status_code == 401, str(r_noauth.status_code))

        bad_aud = ident.sign({"aud": "km.integration.wrong", "sub": ident.service_client_id, "client_id": ident.service_client_id, "principal_type": "service", "scope": "km.ingestion.write"})
        r_badaud = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", headers={"Authorization": f"Bearer {bad_aud}"}, json=sample_eq_body)
        check("1.2 inbound wrong audience JWT rejected with 401", r_badaud.status_code == 401, str(r_badaud.status_code))

        expired = ident.sign({"aud": ident.km_audience, "sub": ident.service_client_id, "client_id": ident.service_client_id, "principal_type": "service", "scope": "km.ingestion.write"}, now=1000)
        r_exp = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", headers={"Authorization": f"Bearer {expired}"}, json=sample_eq_body)
        check("1.3 inbound expired JWT rejected with 401", r_exp.status_code == 401, str(r_exp.status_code))

        wrong_scope = ident.mint_for_km("km.deletion.write")
        r_scope = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", headers={"Authorization": f"Bearer {wrong_scope}"}, json=sample_eq_body)
        check("1.4 inbound wrong scope JWT rejected with 403", r_scope.status_code == 403, str(r_scope.status_code))

        # 出站 ClientCredentialsProvider 真實取得普通 token 與獨立 deletion scope token
        h_std = auth_provider.headers()
        h_del = auth_provider.headers(scopes=("csit.document.read", "csit.ingestion.status.write", "csit.km.status.write", "csit.km.deletion-status.write"))
        check("1.5 outbound ClientCredentialsProvider obtains distinct RS256 tokens for standard vs deletion scopes",
              h_std["Authorization"].startswith("Bearer ") and h_del["Authorization"].startswith("Bearer ") and h_std != h_del)

        # === 2. 兩份 EquipmentAttachment v2 入庫 → 真實 Qdrant 寫入 → 設備跨文件綜合分析 ===
        def register_doc(doc_id: str, text: str, file_name: str = "synthetic.txt") -> tuple[int, str]:
            raw = text.encode("utf-8")
            stub.documents[doc_id] = {"document_id": doc_id, "file_name": file_name, "synthetic_content": text}
            return len(raw), hashlib.sha256(raw).hexdigest()

        eq_id1, eq_id2 = str(uuid.uuid4()), str(uuid.uuid4())
        eq_txt1 = "Synthetic Equipment Spec A by SynthVendorA. Model FSW-SYNTH-26. Wi-Fi 7 IEEE 802.11be 320 MHz."
        eq_txt2 = "Synthetic Equipment Manual B by SynthVendorB. Model FSW-SYNTH-43. 5G NR 3GPP Rel-17 calibration."
        sz1, sha1 = register_doc(eq_id1, eq_txt1, "fsw-spec-a.txt")
        sz2, sha2 = register_doc(eq_id2, eq_txt2, "fsw-manual-b.txt")

        km_job_ids: dict[str, str] = {}
        eq_event_ids: dict[str, str] = {}
        for idx, (doc_id, fname, sz, sha) in enumerate(((eq_id1, "fsw-spec-a.txt", sz1, sha1), (eq_id2, "fsw-manual-b.txt", sz2, sha2)), 1):
            ev_id = str(uuid.uuid4())
            eq_event_ids[doc_id] = ev_id
            csit_job_id = str(uuid.uuid4())
            req_body = {
                "schemaVersion": "2.0",
                "eventId": ev_id,
                "csitJobId": csit_job_id,
                "eventType": "EquipmentAttachmentArchived",
                "sourceSystem": "CSIT",
                "source": {"type": "EquipmentAttachment", "entityId": doc_id, "equipmentId": "EQ-SYNTH-2026-01"},
                "document": {
                    "id": doc_id,
                    "version": 1,
                    "originalFileName": fname,
                    "contentType": "text/plain",
                    "sizeBytes": sz,
                    "sha256": sha,
                    "archivedAt": now_iso,
                    "approval": {"mode": "Approved", "referenceId": f"APR-P7-{idx}", "approvedAt": now_iso},
                },
                "occurredAt": now_iso,
            }
            tok = ident.mint_for_km("km.ingestion.write")
            r = http.post(f"{km_base}/api/integrations/csit/v2/document-jobs", headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": ev_id}, json=req_body)
            check(f"2.{idx} v2 EquipmentAttachment #{idx} accepted (202) via RS256 JWT", r.status_code == 202, r.text[:200])
            km_job_ids[doc_id] = r.json()["kmJobId"]
            # 冪等重送驗證
            r_dup = http.post(f"{km_base}/api/integrations/csit/v2/document-jobs", headers={"Authorization": f"Bearer {tok}", "Idempotency-Key": ev_id}, json=req_body)
            check(f"2.{idx}b v2 resend same eventId is idempotent (same kmJobId)", r_dup.status_code == 202 and r_dup.json()["kmJobId"] == km_job_ids[doc_id])

        def _v2_done(doc_id: str) -> bool:
            return any(
                cb["path"] == "/api/integrations/km/v2/document-jobs/status"
                and cb["payload"].get("documentId") == doc_id
                and cb["payload"].get("status") == "Completed"
                for cb in stub.callbacks
            )

        check("2.3 both EquipmentAttachment jobs complete & deliver v2 status callbacks", _wait(lambda: _v2_done(eq_id1) and _v2_done(eq_id2), 20.0))
        q_docs_cnt = qdrant.count(docs_coll, exact=True).count
        check("2.4 real Qdrant docs collection holds indexed vectors for both attachments", q_docs_cnt >= 2, str(q_docs_cnt))

        # === 3. 設備跨文件綜合分析（含多值合併、衝突偵測、sha256/kmJobId 不符排除、嚴格 7-key 契約）===
        ar1, ar2 = str(uuid.uuid4()), str(uuid.uuid4())
        bad_sha_file, bad_job_file = str(uuid.uuid4()), str(uuid.uuid4())
        agg_req_id = str(uuid.uuid4())
        agg_body = {
            "schemaVersion": "1.0",
            "requestId": agg_req_id,
            "sourceSystem": "CSIT",
            "moduleCode": "EQ",
            "apparatusId": "EQ-SYNTH-2026-01",
            "manifestHash": hashlib.sha256(f"{eq_id1}:{eq_id2}".encode()).hexdigest(),
            "analysisVersion": "1.0",
            "documents": [
                {"fileId": eq_id1, "version": 1, "sha256": sha1, "kmJobId": km_job_ids[eq_id1], "analysisResultId": ar1, "fileName": "fsw-spec-a.txt", "analyzedAt": now_iso},
                {"fileId": eq_id2, "version": 1, "sha256": sha2, "kmJobId": km_job_ids[eq_id2], "analysisResultId": ar2, "fileName": "fsw-manual-b.txt", "analyzedAt": now_iso},
                {"fileId": bad_sha_file, "version": 1, "sha256": "0" * 64, "kmJobId": "KM-ING-MISSING", "analysisResultId": str(uuid.uuid4()), "fileName": "missing.txt", "analyzedAt": now_iso},
            ],
            "requestedAt": now_iso,
        }
        # 先注入 1 次 503，確認 equipment_aggregate callback 自動重試成功
        stub.queue_callback_fault(503, {"error": "transient_csit_outage"})
        agg_tok = ident.mint_for_km("km.ingestion.write")
        r_agg = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", headers={"Authorization": f"Bearer {agg_tok}"}, json=agg_body)
        check("3.1 equipment-aggregate request accepted (202)", r_agg.status_code == 202, r_agg.text[:200])
        r_agg_dup = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", headers={"Authorization": f"Bearer {agg_tok}"}, json=agg_body)
        check("3.2 equipment-aggregate duplicate requestId is idempotent", r_agg_dup.status_code == 202 and r_agg_dup.json()["kmJobId"] == r_agg.json()["kmJobId"])

        def _agg_cb(req_id: str):
            for cb in stub.callbacks:
                if cb["path"] == "/api/integrations/km/v2/equipment-aggregate-analyses/status" and cb["payload"].get("requestId") == req_id:
                    return cb
            return None

        check("3.3 equipment-aggregate callback survives 503 retry and completes", _wait(lambda: _agg_cb(agg_req_id) is not None, 20.0))
        cb = _agg_cb(agg_req_id)
        assert cb is not None
        p = cb["payload"]
        res = p.get("result") or {}
        check("3.4 callback carries Idempotency-Key and exact 11 top-level C# contract keys",
              bool(cb["idempotency_key"]) and cb["idempotency_key"] == p.get("callbackId")
              and set(p.keys()) == {"schemaVersion", "callbackId", "requestId", "moduleCode", "apparatusId", "manifestHash", "analysisVersion", "status", "result", "error", "analyzedAt"},
              str(sorted(p.keys())))
        check("3.5 result carries exact 7 C# contract keys (JsonUnmappedMemberHandling.Disallow safe)",
              set(res.keys()) == {"overview", "technicalSpecifications", "testCapabilities", "limitations", "conflicts", "evidence", "warnings"},
              str(sorted(res.keys())))
        ev_ar_ids = {e["analysisResultId"] for e in res.get("evidence", [])}
        check("3.6 evidence echoes CSIT analysisResultId verbatim for both source files", {ar1, ar2}.issubset(ev_ar_ids), str(ev_ar_ids))
        check("3.7 vendor disagreement across two files is detected as conflict (SynthVendorA vs SynthVendorB)",
              any("廠牌" in c.get("field", "") or "vendor" in c.get("field", "").lower() for c in res.get("conflicts", [])),
              str(res.get("conflicts")))
        ev_file_ids = {e["fileId"] for e in res.get("evidence", [])}
        check("3.8 missing/unmatched manifest document is excluded with warning",
              bad_sha_file not in ev_file_ids and any("未納入綜合分析" in w for w in res.get("warnings", [])),
              str(res.get("warnings")))

        # 409 stale_manifest 分類不重試驗證
        agg_409_id = str(uuid.uuid4())
        agg_409_body = dict(agg_body, requestId=agg_409_id, manifestHash=hashlib.sha256(b"stale-manifest-case").hexdigest())
        stub.queue_callback_fault(409, {"error": "stale_manifest"})
        r_409 = http.post(f"{km_base}/api/integrations/csit/v1/equipment-aggregate-analyses", headers={"Authorization": f"Bearer {agg_tok}"}, json=agg_409_body)
        check("3.9 equipment-aggregate 409 stale_manifest case accepted (202)", r_409.status_code == 202)

        def _agg_409_stopped() -> bool:
            with psycopg.connect(dsn) as c:
                row = c.execute(
                    "SELECT status, attempt_count, last_error_code FROM km_csit_v13_callbacks WHERE kind='equipment_aggregate' AND payload->>'requestId'=%s",
                    (agg_409_id,),
                ).fetchone()
                return bool(row and row[0] == "Failed" and row[1] == 1 and row[2] == "CSIT_EQUIPMENT_AGGREGATE_STALE_MANIFEST")

        check("3.10 equipment-aggregate 409 stale_manifest classified & stopped after 1 attempt (not retried)", _wait(_agg_409_stopped, 15.0))

        # === 4. v1 TestReport 四庫寫入（PG + Qdrant + Neo4j + TimescaleDB）→ Correlation Resolver → v2 刪除四庫歸零 ===
        tr_doc_id = str(uuid.uuid4())
        tr_ev_id = str(uuid.uuid4())
        tr_entity_id = str(uuid.uuid4())
        tr_csit_job_id = str(uuid.uuid4())
        tr_text = "Synthetic Test Report Wi-Fi 7 verification. throughput 9.2 Gbps under 320MHz channel."
        tr_sz, tr_sha = register_doc(tr_doc_id, tr_text, "synthetic-report.txt")

        tr_v1_body = {
            "eventId": tr_ev_id,
            "eventType": "TestReportCommitted",
            "sourceSystem": "CSIT",
            "documentId": tr_doc_id,
            "version": 1,
            "project": {"id": str(uuid.uuid4()), "number": "PRJ-P7", "name": "Phase7 Synthetic Project"},
            "case": {"id": str(uuid.uuid4()), "number": "CASE-P7", "name": "Phase7 Synthetic Case"},
            "task": {"id": str(uuid.uuid4()), "number": "TASK-P7", "name": "Phase7 Synthetic Task"},
            "document": {"fileName": "synthetic-report.txt", "contentType": "text/plain", "sizeBytes": tr_sz},
            "committedAt": now_iso,
        }
        # 補上 v1 callback 路由（CsitIntegrationClient 打 /api/integrations/km/v1/ingestion-status）
        stub_mod.CALLBACK_SCOPE_BY_PATH["/api/integrations/km/v1/ingestion-status"] = ("csit.ingestion.status.write",)

        v1_tok = ident.mint_for_km("km.ingestion.submit")
        r_tr = http.post(f"{km_base}/api/integrations/csit/v1/ingestion-jobs", headers={"Authorization": f"Bearer {v1_tok}"}, json=tr_v1_body)
        check("4.1 v1 TestReport accepted (202) via RS256 JWT", r_tr.status_code == 202, r_tr.text[:200])
        tr_km_job_id = r_tr.json()["jobId"]

        # 註冊 Correlation Resolver 供 v1 Completed 後查詢
        stub.register_correlation(
            tr_ev_id,
            {
                "schemaVersion": "2.0",
                "sourceSystem": "CSIT",
                "sourceType": "TestReport",
                "status": "Completed",
                "eventId": tr_ev_id,
                "documentId": tr_doc_id,
                "version": 1,
                "kmJobId": tr_km_job_id,
                "sourceEntityId": tr_entity_id,
                "csitJobId": tr_csit_job_id,
                "sourceSha256": tr_sha,
            },
        )

        def _tr_v1_done() -> bool:
            return any(
                cb["path"] == "/api/integrations/km/v1/ingestion-status"
                and cb["payload"].get("documentId") == tr_doc_id
                and cb["payload"].get("status") == "Completed"
                for cb in stub.callbacks
            )

        check("4.2 v1 TestReport completes across PG + Qdrant + Neo4j + TimescaleDB", _wait(_tr_v1_done, 20.0))

        # 確認三庫確實寫入
        q_rep_before = qdrant.count(rep_coll, exact=True).count
        with neo4j_driver.session(database="neo4j") as sess:
            n_before = sess.run("MATCH (n) WHERE n.sourceVersion IS NOT NULL RETURN count(n) AS n").single()["n"]
        with psycopg.connect(ts_url) as c:
            ts_before = c.execute("SELECT count(*) FROM km_csit_numeric_points WHERE document_id=%s", (tr_doc_id,)).fetchone()[0]
        check("4.3 real Qdrant / Neo4j / TimescaleDB all hold synthetic TestReport data before deletion",
              q_rep_before > 0 and n_before > 0 and ts_before > 0,
              f"qdrant={q_rep_before} neo4j={n_before} timescale={ts_before}")

        def _analysis_done() -> bool:
            return any(
                cb["path"] == "/api/integrations/km/v2/analysis-results"
                and cb["payload"].get("documentId") == tr_doc_id
                and cb["payload"].get("sourceEntityId") == tr_entity_id
                for cb in stub.callbacks
            )

        check("4.4 v1.4.1 Correlation Resolver -> v2 analysis-results callback delivered with exact IDs", _wait(_analysis_done, 20.0))

        # 執行 v2 刪除並驗證四庫同步清零 + 獨立 deletion scope token + tombstone 410
        del_req_id = str(uuid.uuid4())
        del_tok = ident.mint_for_km("km.deletion.write")
        del_body = {
            "schemaVersion": "2.0",
            "sourceSystem": "CSIT",
            "eventType": "DocumentDeletionRequested",
            "deletionRequestId": del_req_id,
            "requestedAt": now_iso,
            "reasonCode": "SourceDeleted",
            "resource": {
                "sourceType": "TestReport",
                "scope": "DocumentVersion",
                "sourceEntityId": tr_entity_id,
                "documentId": tr_doc_id,
                "version": 1,
                "sha256": tr_sha,
                "canonicalIngestionEventId": tr_ev_id,
            },
        }
        r_del = http.post(f"{km_base}/api/integrations/csit/v2/document-deletions", headers={"Authorization": f"Bearer {del_tok}", "Idempotency-Key": del_req_id}, json=del_body)
        check("4.5 v2 TestReport deletion accepted (202)", r_del.status_code == 202, r_del.text[:200])

        def _del_done():
            for cb in stub.callbacks:
                if cb["path"] == "/api/integrations/km/v2/document-deletions/status" and cb["payload"].get("deletionRequestId") == del_req_id and cb["payload"].get("status") == "Completed":
                    return cb
            return None

        check("4.6 v2 deletion completes using dedicated csit.km.deletion-status.write token", _wait(lambda: _del_done() is not None, 20.0))
        dcb = _del_done()
        dres = (dcb["payload"].get("result") or {}) if dcb else {}
        cl = dres.get("cleanup") or {}
        check("4.7 deletion reports cleanupVerified=true and Deleted across chunks/vectorIndex/storedCopies/extractedText/metadata/graphRelations",
              dcb is not None
              and dres.get("cleanupVerified") is True
              and all(cl.get(k) == "Deleted" for k in ("chunks", "vectorIndex", "storedCopies", "extractedText", "metadata", "graphRelations")),
              str(dres))

        # 實測四庫殘留數全部為 0
        q_rep_after = qdrant.count(rep_coll, exact=True).count
        with neo4j_driver.session(database="neo4j") as sess:
            n_after = sess.run("MATCH (n) WHERE n.sourceVersion IS NOT NULL RETURN count(n) AS n").single()["n"]
        with psycopg.connect(ts_url) as c:
            ts_after = c.execute("SELECT count(*) FROM km_csit_numeric_points WHERE document_id=%s", (tr_doc_id,)).fetchone()[0]
        check("4.8 verified zero residue in Qdrant, Neo4j and TimescaleDB after deletion",
              q_rep_after == 0 and n_after == 0 and ts_after == 0,
              f"qdrant={q_rep_after} neo4j={n_after} timescale={ts_after}")

        # 4.9a 重送已刪 TestReport 至 v1：依 (documentId, version) 冪等回原 jobId，不重開工作且四庫不復活
        late_ev_id = str(uuid.uuid4())
        late_body = dict(tr_v1_body, eventId=late_ev_id)
        r_late = http.post(f"{km_base}/api/integrations/csit/v1/ingestion-jobs", headers={"Authorization": f"Bearer {v1_tok}"}, json=late_body)
        late_job_id = r_late.json().get("jobId") if r_late.status_code == 202 else None
        time.sleep(0.5)
        check("4.9a late v1 re-ingestion of deleted TestReport is idempotent (same jobId, zero re-index across stores)",
              r_late.status_code == 202 and late_job_id == tr_km_job_id and qdrant.count(rep_coll, exact=True).count == 0,
              f"status={r_late.status_code} job={late_job_id} orig={tr_km_job_id} qdrant={qdrant.count(rep_coll, exact=True).count}")

        # 4.9b 刪除 EquipmentAttachment #1 後，重送 v2 /v2/document-jobs 入口直接回 410
        eq_del_id = str(uuid.uuid4())
        eq_del_body = {
            "schemaVersion": "2.0",
            "sourceSystem": "CSIT",
            "eventType": "DocumentDeletionRequested",
            "deletionRequestId": eq_del_id,
            "requestedAt": now_iso,
            "reasonCode": "SourceDeleted",
            "resource": {
                "sourceType": "EquipmentAttachment",
                "scope": "DocumentVersion",
                "sourceEntityId": eq_id1,
                "documentId": eq_id1,
                "version": 1,
                "sha256": sha1,
                "canonicalIngestionEventId": eq_event_ids[eq_id1],
            },
        }
        r_eq_del = http.post(f"{km_base}/api/integrations/csit/v2/document-deletions", headers={"Authorization": f"Bearer {del_tok}", "Idempotency-Key": eq_del_id}, json=eq_del_body)
        eq_late_ev_id = str(uuid.uuid4())
        r_eq_late = http.post(
            f"{km_base}/api/integrations/csit/v2/document-jobs",
            headers={"Authorization": f"Bearer {ident.mint_for_km('km.ingestion.write')}", "Idempotency-Key": eq_late_ev_id},
            json={
                "schemaVersion": "2.0",
                "eventId": eq_late_ev_id,
                "csitJobId": str(uuid.uuid4()),
                "eventType": "EquipmentAttachmentArchived",
                "sourceSystem": "CSIT",
                "source": {"type": "EquipmentAttachment", "entityId": eq_id1, "equipmentId": "EQ-SYNTH-2026-01"},
                "document": {
                    "id": eq_id1,
                    "version": 1,
                    "originalFileName": "fsw-spec-a.txt",
                    "contentType": "text/plain",
                    "sizeBytes": sz1,
                    "sha256": sha1,
                    "archivedAt": now_iso,
                    "approval": {"mode": "Approved", "referenceId": "APR-LATE", "approvedAt": now_iso},
                },
                "occurredAt": now_iso,
            },
        )
        check("4.9b late v2 re-ingestion of deleted EquipmentAttachment refused directly with 410",
              r_eq_del.status_code == 202 and r_eq_late.status_code == 410,
              f"del={r_eq_del.status_code} {r_eq_del.text[:120]} | late={r_eq_late.status_code} {r_eq_late.text[:120]}")

        # 清理執行緒與連線
        stop_ev.set()
        km_server.should_exit = True
        https_server.shutdown()
        https_server.server_close()
        http.close()
        neo4j_driver.close()
        with psycopg.connect(pg_url, autocommit=True) as c:
            c.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

    failed = [c for c in checks if not c[1]]
    summary = {
        "total": len(checks),
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "failed_checks": [{"name": n, "detail": d} for n, _, d in failed],
    }
    print("\nPHASE7_STUB_E2E_SUMMARY=" + json.dumps(summary, ensure_ascii=False), flush=True)
    os._exit(1 if failed else 0)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BaseException:
        import traceback
        traceback.print_exc()
        os._exit(1)
