"""KM Phase 5 本地前置安全 Gate、CSIT Stub 與 Phase 3 Dockerfile 靜態驗證測試。

本測試套件完全離線執行，不連線任何正式資料庫、不啟動任何容器、不接觸共享 Docker Engine。
"""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from tools.km_dev_prep.guard import (
    parse_env_contract,
    validate_dev_compose,
    validate_dockerfile_copy_inputs,
    validate_env_contract,
    validate_synthetic_fixtures,
)
from tools.km_dev_prep.validate import run_all_checks

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_DIR = REPO_ROOT / "deploy" / "dev-isolated"


class DevPrepGuardTests(unittest.TestCase):
    def test_full_local_prep_passes(self) -> None:
        report = run_all_checks(REPO_ROOT)
        self.assertEqual(report["overall_status"], "LOCAL_PREP_PASS", json.dumps(report, ensure_ascii=False))
        self.assertFalse(report["runtime_ready"])
        self.assertFalse(report["runtime_launch_executed"])

    def test_root_dockerfile_has_no_missing_copy_inputs(self) -> None:
        res = validate_dockerfile_copy_inputs(REPO_ROOT / "Dockerfile", REPO_ROOT)
        self.assertTrue(res.passed, res.errors)
        self.assertGreaterEqual(res.summary["checked_inputs"], 5)

    def test_rejects_dockerignored_copy_input(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".dockerignore").write_text("data\n", encoding="utf-8")
            (root / "data").mkdir()
            (root / "data" / "x.txt").write_text("hi", encoding="utf-8")
            df = root / "Dockerfile"
            df.write_text("FROM python:3.12-slim\nCOPY data/ ./data/\n", encoding="utf-8")
            res = validate_dockerfile_copy_inputs(df, root)
            self.assertFalse(res.passed)
            self.assertTrue(any(".dockerignore" in e for e in res.errors))

    def test_env_rejects_formal_db_name(self) -> None:
        env = parse_env_contract(DEV_DIR / "dev.env.example")
        env["KM_DEV_CONTROL_DB"] = "km_control"
        res = validate_env_contract(env, require_real_secrets=False)
        self.assertFalse(res.passed)
        self.assertTrue(any("km_control" in e for e in res.errors))

    def test_env_rejects_formal_csit_url(self) -> None:
        env = parse_env_contract(DEV_DIR / "dev.env.example")
        env["KM_CSIT_BASE_URL"] = "https://csit.example.invalid"
        res = validate_env_contract(env, require_real_secrets=False)
        self.assertFalse(res.passed)
        self.assertTrue(any("KM_CSIT_BASE_URL" in e for e in res.errors))

    def test_env_rejects_formal_dsn_target(self) -> None:
        env = parse_env_contract(DEV_DIR / "dev.env.example")
        env["KM_DEV_DATABASE_URL"] = "postgresql://u:p@km-control-3030-control_db-1:5432/km_control"
        res = validate_env_contract(env, require_real_secrets=False)
        self.assertFalse(res.passed)
        self.assertTrue(any("KM_DEV_DATABASE_URL" in e for e in res.errors))

    def test_env_rejects_worker_consuming_formal_queue(self) -> None:
        env = parse_env_contract(DEV_DIR / "dev.env.example")
        env["KM_WORKER_CONSUME_FORMAL_QUEUE"] = "true"
        res = validate_env_contract(env, require_real_secrets=False)
        self.assertFalse(res.passed)

    def test_env_runtime_mode_rejects_placeholders(self) -> None:
        env = parse_env_contract(DEV_DIR / "dev.env.example")
        res = validate_env_contract(env, require_real_secrets=True)
        self.assertFalse(res.passed)
        self.assertTrue(any("占位符" in e for e in res.errors))

    def test_compose_rejects_port_conflict_and_wildcard_bind(self) -> None:
        doc = yaml.safe_load((DEV_DIR / "docker-compose.dev.yml").read_text(encoding="utf-8"))
        doc_bad = copy.deepcopy(doc)
        doc_bad["services"]["dev_web"]["ports"] = ["0.0.0.0:3030:8000"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "compose.yml"
            p.write_text(yaml.safe_dump(doc_bad), encoding="utf-8")
            res = validate_dev_compose(p)
            self.assertFalse(res.passed)
            self.assertTrue(any("127.0.0.1" in e for e in res.errors))

        doc_conflict = copy.deepcopy(doc)
        doc_conflict["services"]["dev_web"]["ports"] = ["127.0.0.1:8000:8000"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "compose.yml"
            p.write_text(yaml.safe_dump(doc_conflict), encoding="utf-8")
            res = validate_dev_compose(p)
            self.assertFalse(res.passed)
            self.assertTrue(any("衝突" in e for e in res.errors))

    def test_compose_rejects_worker_without_opt_in_profile(self) -> None:
        doc = yaml.safe_load((DEV_DIR / "docker-compose.dev.yml").read_text(encoding="utf-8"))
        doc["services"]["dev_csit_worker"]["profiles"] = ["dev-phase5-pending-approval"]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "compose.yml"
            p.write_text(yaml.safe_dump(doc), encoding="utf-8")
            res = validate_dev_compose(p)
            self.assertFalse(res.passed)
            self.assertTrue(any("dev-workers-opt-in" in e for e in res.errors))

    def test_compose_rejects_external_network_or_gpu(self) -> None:
        doc = yaml.safe_load((DEV_DIR / "docker-compose.dev.yml").read_text(encoding="utf-8"))
        doc["networks"]["km_dev_iso_internal"]["external"] = True
        doc["services"]["dev_web"]["deploy"] = {
            "resources": {"reservations": {"devices": [{"driver": "nvidia", "count": 1}]}}
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "compose.yml"
            p.write_text(yaml.safe_dump(doc), encoding="utf-8")
            res = validate_dev_compose(p)
            self.assertFalse(res.passed)
            self.assertTrue(any("external" in e for e in res.errors))
            self.assertTrue(any("GPU" in e for e in res.errors))

    def test_synthetic_fixtures_valid(self) -> None:
        res = validate_synthetic_fixtures(DEV_DIR / "synthetic_fixtures")
        self.assertTrue(res.passed, res.errors)

    def test_csit_stub_offline_handlers(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("csit_stub", DEV_DIR / "csit_stub.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        state = mod.StubState(expected_token="dev-test-token", fixtures_dir=DEV_DIR / "synthetic_fixtures")

        code, _, body = state.handle_request("GET", "/health", {})
        self.assertEqual(code, 200)
        self.assertFalse(json.loads(body)["external_egress"])

        # 未授權拒絕
        code, _, _ = state.handle_request("POST", "/api/v1/callbacks", {}, b"{}")
        self.assertEqual(code, 401)

        # 合法合成檔案下載
        hdrs = {"Authorization": "Bearer dev-test-token"}
        code, rhdrs, content = state.handle_request(
            "GET", "/api/v1/documents/00000000-0000-4000-8000-000000000101/download", hdrs
        )
        self.assertEqual(code, 200)
        self.assertIn(b"Synthetic RF Analyzer", content)
        self.assertEqual(rhdrs["X-KM-Synthetic-Only"], "true")

        # Callback 僅存記憶體不外送
        code, _, cbody = state.handle_request(
            "POST",
            "/api/v1/callbacks",
            {"Authorization": "Bearer dev-test-token", "Idempotency-Key": "cb-001"},
            json.dumps({"status": "Completed"}).encode("utf-8"),
        )
        self.assertEqual(code, 202)
        self.assertEqual(json.loads(cbody)["total_callbacks"], 1)

    def test_csit_stub_real_loopback_http_roundtrip(self) -> None:
        import importlib.util
        import threading
        import urllib.request

        spec = importlib.util.spec_from_file_location("csit_stub_http", DEV_DIR / "csit_stub.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        state = mod.StubState(expected_token="dev-loopback-token", fixtures_dir=DEV_DIR / "synthetic_fixtures")
        server = mod.make_server("127.0.0.1", 0, state)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertFalse(json.loads(r.read().decode())["external_egress"])
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/v1/documents/00000000-0000-4000-8000-000000000102/download",
                headers={"Authorization": "Bearer dev-loopback-token"},
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertIn(b"Synthetic WiFi Throughput Report", r.read())
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=2)


if __name__ == "__main__":
    unittest.main()

class RuntimeAuthorizationTests(unittest.TestCase):
    def test_owner_authorized_synthetic_compose(self):
        result = validate_dev_compose(DEV_DIR / "docker-compose.dev.yml", runtime_authorized=True, max_mem_gib=10)
        self.assertTrue(result.passed, result.errors)

    def test_launch_without_owner_runtime_authorization_is_rejected(self):
        self.assertFalse(validate_dev_compose(DEV_DIR / "docker-compose.dev.yml").passed)

    def test_unguarded_database_cannot_join_edge(self):
        doc = yaml.safe_load((DEV_DIR / "docker-compose.dev.yml").read_text())
        doc["services"]["dev_control_db"]["networks"].append("km_dev_iso_edge")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "compose.yml"
            p.write_text(yaml.safe_dump(doc))
            self.assertFalse(validate_dev_compose(p, runtime_authorized=True).passed)

    def test_external_network_alias_is_rejected(self):
        doc = yaml.safe_load((DEV_DIR / "docker-compose.dev.yml").read_text())
        doc["networks"]["km_dev_iso_edge"]["external"] = True
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "compose.yml"
            p.write_text(yaml.safe_dump(doc))
            self.assertFalse(validate_dev_compose(p, runtime_authorized=True).passed)
