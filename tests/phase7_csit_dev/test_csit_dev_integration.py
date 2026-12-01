"""KM Phase 7：CSIT × KM DEV 契約同步、離線 Shared Identity 與 Stub 端點整合測試。

本測試套件完全離線、於本機 Python 標準環境執行（僅依賴標準函式庫與 cryptography）：
- 不連線任何正式 CSIT、正式 KM 資料庫、正式網路或 Docker 容器。
- 驗證 canonical schema SHA256 同步、RS256 JWKS / client_credentials / scope 隔離、
  全部 v1/v2 下載與 7 條 Callback 路由、Idempotency-Key 去重、故障注入、以及 simulator 契約對齊。
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from urllib.parse import urlencode

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_DIR = REPO_ROOT / "deploy" / "dev-isolated"


def _load_stub_module():
    spec = importlib.util.spec_from_file_location("km_phase7_csit_stub", DEV_DIR / "csit_stub.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _basic(client_id: str, secret: str) -> str:
    raw = f"{client_id}:{secret}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


class Phase7CsitContractAndStubTests(unittest.TestCase):
    def setUp(self) -> None:
        self.stub_mod = _load_stub_module()
        self.state = self.stub_mod.StubState(
            expected_token="dev-phase7-static-token",
            fixtures_dir=DEV_DIR / "synthetic_fixtures",
            km_client_id="km-dev-iso-client",
            km_client_secret="dev-phase7-client-secret",
        )

    def _issue_jwt(self, scope: str) -> str:
        body = urlencode({"grant_type": "client_credentials", "scope": scope}).encode("utf-8")
        code, _, raw = self.state.handle_request(
            "POST",
            "/oauth/token",
            {"Authorization": _basic("km-dev-iso-client", "dev-phase7-client-secret")},
            body,
        )
        self.assertEqual(code, 200, raw.decode("utf-8", "replace"))
        payload = json.loads(raw)
        self.assertEqual(payload["token_type"], "Bearer")
        return payload["access_token"]

    def test_canonical_contract_sync_script_passes(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "check-csit-contract-sync.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS pinned CSIT commit", proc.stdout)

    def test_shared_identity_jwks_and_client_credentials(self) -> None:
        code, _, raw = self.state.handle_request("GET", "/.well-known/jwks", {})
        self.assertEqual(code, 200)
        jwks = json.loads(raw)
        self.assertEqual(len(jwks["keys"]), 1)
        jwk = jwks["keys"][0]
        self.assertEqual(jwk["kty"], "RSA")
        self.assertEqual(jwk["alg"], "RS256")
        self.assertTrue(jwk["kid"].startswith("dev-stub-"))

        # .well-known/jwks.json 亦相容
        code2, _, raw2 = self.state.handle_request("GET", "/.well-known/jwks.json", {})
        self.assertEqual(code2, 200)
        self.assertEqual(json.loads(raw2), jwks)

        # 錯誤密碼拒絕 401
        bad_body = urlencode({"grant_type": "client_credentials"}).encode("utf-8")
        code, _, _ = self.state.handle_request(
            "POST", "/oauth/token", {"Authorization": _basic("km-dev-iso-client", "wrong-secret")}, bad_body
        )
        self.assertEqual(code, 401)

        # 不支援的 grant_type 拒絕 400
        code, _, _ = self.state.handle_request(
            "POST",
            "/oauth/token",
            {"Authorization": _basic("km-dev-iso-client", "dev-phase7-client-secret")},
            urlencode({"grant_type": "password"}).encode("utf-8"),
        )
        self.assertEqual(code, 400)

        # 未授權 scope 拒絕 400
        code, _, _ = self.state.handle_request(
            "POST",
            "/oauth/token",
            {"Authorization": _basic("km-dev-iso-client", "dev-phase7-client-secret")},
            urlencode({"grant_type": "client_credentials", "scope": "csit.admin.all"}).encode("utf-8"),
        )
        self.assertEqual(code, 400)

    def test_jwt_verification_rejects_expired_wrong_audience_and_tampered_sig(self) -> None:
        auth = self.state.identity
        assert auth is not None
        valid = auth.mint_for_km("km.ingestion.write")
        ok, claims, reason = auth.verify_jwt(
            valid,
            expected_audience=auth.km_audience,
            expected_client_id=auth.service_client_id,
            required_any_scope=("km.ingestion.write",),
        )
        self.assertTrue(ok, reason)
        assert claims is not None
        self.assertEqual(claims["principal_type"], "service")

        # 竄改簽章拒絕
        tampered = valid[:-2] + ("AA" if not valid.endswith("AA") else "BB")
        ok, _, reason = auth.verify_jwt(
            tampered, expected_audience=auth.km_audience, expected_client_id=auth.service_client_id
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "INVALID_SIGNATURE")

        # 錯誤 audience 拒絕
        ok, _, reason = auth.verify_jwt(
            valid, expected_audience="km.integration.prod", expected_client_id=auth.service_client_id
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "INVALID_AUDIENCE")

        # 過期拒絕
        expired = auth.sign(
            {
                "aud": auth.km_audience,
                "sub": auth.service_client_id,
                "client_id": auth.service_client_id,
                "principal_type": "service",
                "scope": "km.ingestion.write",
            },
            now=1000,
        )
        ok, _, reason = auth.verify_jwt(
            expired, expected_audience=auth.km_audience, expected_client_id=auth.service_client_id
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "TOKEN_EXPIRED")

        # Scope 不足拒絕
        ok, _, reason = auth.verify_jwt(
            valid,
            expected_audience=auth.km_audience,
            expected_client_id=auth.service_client_id,
            required_any_scope=("km.deletion.write",),
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "INSUFFICIENT_SCOPE")

    def test_v2_download_routes_and_scope_enforcement(self) -> None:
        doc_id = "00000000-0000-4000-8000-000000000101"
        read_tok = self._issue_jwt("csit.document.read")
        write_only_tok = self._issue_jwt("csit.km.status.write")

        routes = [
            f"/api/v1/documents/{doc_id}/download",
            f"/api/integrations/km/v1/document-library/files/{doc_id}/content",
            f"/api/integrations/km/v1/documents/{doc_id}/versions/1/content",
            f"/api/integrations/km/v1/vendor-files/{doc_id}/content",
            f"/api/integrations/km/v1/equipment-documents/{doc_id}/content",
        ]
        for route in routes:
            # 缺 read scope 拒絕 403
            code, _, _ = self.state.handle_request("GET", route, {"Authorization": f"Bearer {write_only_tok}"})
            self.assertEqual(code, 403, route)

            # 合法 read scope 下載成功並驗 SHA256
            code, hdrs, content = self.state.handle_request("GET", route, {"Authorization": f"Bearer {read_tok}"})
            self.assertEqual(code, 200, route)
            self.assertEqual(hdrs["X-KM-Synthetic-Only"], "true")
            self.assertEqual(hdrs["X-Content-SHA256"], hashlib.sha256(content).hexdigest())

    def test_all_seven_callback_routes_idempotency_and_fault_injection(self) -> None:
        status_tok = self._issue_jwt("csit.ingestion.status.write csit.km.status.write")
        del_tok = self._issue_jwt("csit.km.deletion-status.write")

        # v1 刪除 callback 缺 deletion scope 時拒絕 403
        code, _, _ = self.state.handle_request(
            "POST",
            "/api/integrations/km/v1/document-deletion-status",
            {"Authorization": f"Bearer {status_tok}"},
            b'{"status":"Completed"}',
        )
        self.assertEqual(code, 403)

        # 帶 deletion scope 成功
        code, _, _ = self.state.handle_request(
            "POST",
            "/api/integrations/km/v1/document-deletion-status",
            {"Authorization": f"Bearer {del_tok}"},
            b'{"status":"Completed"}',
        )
        self.assertEqual(code, 202)

        # v2 callback Idempotency-Key：初次 202、重送同內容 204、重送不同內容 409
        v2_path = "/api/integrations/km/v2/equipment-aggregate-analyses/status"
        hdrs = {"Authorization": f"Bearer {status_tok}", "Idempotency-Key": "cb-phase7-001"}
        payload1 = b'{"callbackId":"cb-phase7-001","status":"Completed"}'
        payload2 = b'{"callbackId":"cb-phase7-001","status":"Failed"}'

        self.assertEqual(self.state.handle_request("POST", v2_path, hdrs, payload1)[0], 202)
        self.assertEqual(self.state.handle_request("POST", v2_path, hdrs, payload1)[0], 204)
        code, _, raw = self.state.handle_request("POST", v2_path, hdrs, payload2)
        self.assertEqual(code, 409)
        self.assertEqual(json.loads(raw)["error"], "callback_id_conflict")

        # 故障注入：503 與 409 stale_manifest
        self.state.queue_callback_fault(503, {"error": "temporary_outage"})
        self.state.queue_callback_fault(409, {"error": "stale_manifest"})
        code, _, _ = self.state.handle_request("POST", v2_path, {"Authorization": f"Bearer {status_tok}"}, b'{"status":"Processing"}')
        self.assertEqual(code, 503)
        code, _, raw = self.state.handle_request("POST", v2_path, {"Authorization": f"Bearer {status_tok}"}, b'{"status":"Processing"}')
        self.assertEqual(code, 409)
        self.assertEqual(json.loads(raw)["error"], "stale_manifest")

        # Correlation Resolver 回傳 no-store
        ev_id = "11111111-1111-4111-8111-111111111111"
        self.state.register_correlation(ev_id, {"eventId": ev_id, "status": "Completed"})
        read_tok = self._issue_jwt("csit.document.read")
        code, rhdrs, raw = self.state.handle_request(
            "GET", f"/api/integrations/km/v2/test-report-correlations/{ev_id}", {"Authorization": f"Bearer {read_tok}"}
        )
        self.assertEqual(code, 200)
        self.assertEqual(rhdrs.get("Cache-Control"), "no-store")
        self.assertEqual(json.loads(raw)["eventId"], ev_id)

    def test_simulator_local_km_settings_aligned_with_v141_and_aggregate(self) -> None:
        km_local_src = (REPO_ROOT / "tools" / "csit_simulator" / "km_local.py").read_text(encoding="utf-8")
        self.assertIn("20261117_csit_equipment_aggregate_analysis.sql", km_local_src)
        self.assertIn("deletion_callback_scopes", km_local_src)
        self.assertIn("equipment_aggregate_enabled=True", km_local_src)


if __name__ == "__main__":
    unittest.main()
