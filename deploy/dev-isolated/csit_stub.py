"""KM 獨立 DEV 離線 CSIT Mock／Stub 服務（支援 v1 / v1.3 / v1.4 / v1.4.1 / Equipment Aggregate）。

用途：
- 在不連線任何正式 CSIT 或外部系統的前提下，模擬 Shared Identity（RS256 JWKS / client_credentials）、
  v1/v2 文件下載、Correlation Resolver 與全部 7 條 Callback 端點。
- 僅使用 Python 標準函式庫與可選的 cryptography（主機與容器皆可用），所有狀態與臨時 RSA 金鑰皆存於記憶體
  （不寫入正式資料庫、不落盤私鑰、不外送任何網路請求）。
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

try:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    _CRYPTO_AVAILABLE = True
except Exception:  # pragma: no cover
    _CRYPTO_AVAILABLE = False

ALLOWED_OUTBOUND_SCOPES = (
    "csit.document.read",
    "csit.ingestion.status.write",
    "csit.km.status.write",
    "csit.km.deletion-status.write",
)

CALLBACK_SCOPE_BY_PATH: dict[str, tuple[str, ...]] = {
    "/api/v1/callbacks": ("csit.ingestion.status.write", "csit.km.status.write"),
    "/api/integrations/km/v1/ingestion-status": ("csit.ingestion.status.write",),
    "/api/integrations/km/v1/document-library/ingestion-status": ("csit.ingestion.status.write",),
    "/api/integrations/km/v1/document-deletion-status": ("csit.km.deletion-status.write",),
    "/api/integrations/km/v2/document-jobs/status": ("csit.km.status.write",),
    "/api/integrations/km/v2/document-deletions/status": ("csit.km.deletion-status.write",),
    "/api/integrations/km/v2/document-metadata-changes/status": ("csit.km.status.write",),
    "/api/integrations/km/v2/analysis-results": ("csit.km.status.write",),
    "/api/integrations/km/v2/equipment-aggregate-analyses/status": ("csit.km.status.write",),
}

V2_CALLBACK_PATHS = {
    "/api/integrations/km/v2/document-jobs/status",
    "/api/integrations/km/v2/document-deletions/status",
    "/api/integrations/km/v2/document-metadata-changes/status",
    "/api/integrations/km/v2/analysis-results",
    "/api/integrations/km/v2/equipment-aggregate-analyses/status",
}

_DOWNLOAD_PATTERNS = (
    re.compile(r"^/api/v1/documents/([^/]+)/download$"),
    re.compile(r"^/api/integrations/km/v1/document-library/files/([^/]+)/content$"),
    re.compile(r"^/api/integrations/km/v1/documents/([^/]+)/versions/(\d+)/content$"),
    re.compile(r"^/api/integrations/km/v1/vendor-files/([^/]+)/content$"),
    re.compile(r"^/api/integrations/km/v1/equipment-documents/([^/]+)/content$"),
)

_CORRELATION_RE = re.compile(r"^/api/integrations/km/v2/test-report-correlations/([^/]+)$")


def _b64u_bytes(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def _b64u_int(value: int) -> str:
    length = max(1, (value.bit_length() + 7) // 8)
    return _b64u_bytes(value.to_bytes(length, "big"))


class EphemeralRs256Authority:
    """記憶體內臨時 RS256 Shared Identity 模擬簽發器（不讀寫磁碟金鑰）。"""

    def __init__(
        self,
        *,
        issuer: str = "https://dev-csit-stub.local/",
        km_audience: str = "km.integration.dev-iso",
        outbound_audience: str = "csit.integration.dev-iso",
        km_client_id: str = "km-dev-iso-client",
        km_client_secret: str = "dev-stub-local-secret",
        service_client_id: str = "csit-dev-iso-sender",
        ttl: int = 600,
    ) -> None:
        if not _CRYPTO_AVAILABLE:
            raise RuntimeError("cryptography is required for EphemeralRs256Authority")
        self.issuer = issuer
        self.km_audience = km_audience
        self.outbound_audience = outbound_audience
        self.km_client_id = km_client_id
        self._km_client_secret = km_client_secret
        self.service_client_id = service_client_id
        self.ttl = ttl
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._public_key = self._private_key.public_key()
        nums = self._public_key.public_numbers()
        self.kid = "dev-stub-" + _b64u_int(nums.n)[:16]
        self._jwk = {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "kid": self.kid,
            "n": _b64u_int(nums.n),
            "e": _b64u_int(nums.e),
        }

    def jwks(self) -> dict[str, Any]:
        return {"keys": [dict(self._jwk)]}

    def sign(self, claims: dict[str, Any], *, now: int | None = None) -> str:
        ts = int(time.time()) if now is None else int(now)
        header = {"alg": "RS256", "typ": "JWT", "kid": self.kid}
        body = {
            "iss": self.issuer,
            "iat": ts,
            "nbf": ts - 5,
            "exp": ts + self.ttl,
            "jti": uuid.uuid4().hex,
            **claims,
        }
        h_seg = _b64u_bytes(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        b_seg = _b64u_bytes(json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        signing_input = f"{h_seg}.{b_seg}".encode("ascii")
        sig = self._private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        return f"{h_seg}.{b_seg}.{_b64u_bytes(sig)}"

    def mint_for_km(self, scope: str = "km.ingestion.submit") -> str:
        return self.sign(
            {
                "aud": self.km_audience,
                "sub": self.service_client_id,
                "client_id": self.service_client_id,
                "principal_type": "service",
                "scope": scope,
            }
        )

    def verify_jwt(
        self,
        token: str,
        *,
        expected_audience: str,
        expected_client_id: str,
        required_any_scope: tuple[str, ...] = (),
        now: int | None = None,
    ) -> tuple[bool, dict[str, Any] | None, str]:
        parts = token.split(".")
        if len(parts) != 3:
            return False, None, "INVALID_JWT_FORMAT"
        try:
            header = json.loads(_b64u_decode(parts[0]).decode("utf-8"))
            claims = json.loads(_b64u_decode(parts[1]).decode("utf-8"))
            sig = _b64u_decode(parts[2])
        except Exception:
            return False, None, "MALFORMED_JWT"
        if header.get("alg") != "RS256" or header.get("kid") != self.kid:
            return False, None, "INVALID_JWT_HEADER"
        try:
            self._public_key.verify(sig, f"{parts[0]}.{parts[1]}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
        except Exception:
            return False, None, "INVALID_SIGNATURE"
        ts = int(time.time()) if now is None else int(now)
        if claims.get("iss") != self.issuer:
            return False, None, "INVALID_ISSUER"
        aud = claims.get("aud")
        aud_ok = (aud == expected_audience) if isinstance(aud, str) else (isinstance(aud, list) and expected_audience in aud)
        if not aud_ok:
            return False, None, "INVALID_AUDIENCE"
        if not isinstance(claims.get("exp"), int) or claims["exp"] <= ts:
            return False, None, "TOKEN_EXPIRED"
        if isinstance(claims.get("nbf"), int) and claims["nbf"] > ts + 5:
            return False, None, "TOKEN_NOT_YET_VALID"
        if claims.get("principal_type") != "service" or claims.get("client_id") != expected_client_id:
            return False, None, "INVALID_SERVICE_PRINCIPAL"
        raw_scope = claims.get("scope", "")
        scopes = set(raw_scope) if isinstance(raw_scope, list) else set(str(raw_scope).split())
        if required_any_scope and not any(s in scopes for s in required_any_scope):
            return False, claims, "INSUFFICIENT_SCOPE"
        return True, claims, "OK"

    def handle_token_request(self, authorization: str, body: bytes) -> tuple[int, dict[str, Any]]:
        form = {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}
        if form.get("grant_type") != "client_credentials":
            return 400, {"error": "unsupported_grant_type"}
        scheme, _, encoded = (authorization or "").partition(" ")
        if scheme.lower() != "basic" or not encoded:
            return 401, {"error": "invalid_client"}
        try:
            client_id, sep, secret = base64.b64decode(encoded).decode("utf-8").partition(":")
        except Exception:
            return 401, {"error": "invalid_client"}
        if not sep or client_id != self.km_client_id or not hmac.compare_digest(secret.encode("utf-8"), self._km_client_secret.encode("utf-8")):
            return 401, {"error": "invalid_client"}
        wanted = set(form.get("scope", "").split()) or {"csit.document.read", "csit.ingestion.status.write"}
        if not wanted.issubset(set(ALLOWED_OUTBOUND_SCOPES)):
            return 400, {"error": "invalid_scope"}
        granted = " ".join(s for s in ALLOWED_OUTBOUND_SCOPES if s in wanted)
        token = self.sign(
            {
                "aud": self.outbound_audience,
                "sub": client_id,
                "client_id": client_id,
                "principal_type": "service",
                "scope": granted,
            }
        )
        return 200, {"access_token": token, "token_type": "Bearer", "expires_in": self.ttl, "scope": granted}


class StubState:
    def __init__(
        self,
        expected_token: str,
        fixtures_dir: Path | None = None,
        *,
        issuer: str = "https://dev-csit-stub.local/",
        km_audience: str = "km.integration.dev-iso",
        outbound_audience: str = "csit.integration.dev-iso",
        km_client_id: str = "km-dev-iso-client",
        km_client_secret: str | None = None,
        service_client_id: str = "csit-dev-iso-sender",
    ) -> None:
        self.expected_token = expected_token
        self.callbacks: list[dict[str, Any]] = []
        self.documents: dict[str, dict[str, Any]] = {}
        self.correlations: dict[str, dict[str, Any]] = {}
        self._idempotency_cache: dict[tuple[str, str], str] = {}
        self._callback_faults: list[tuple[int, dict[str, Any]]] = []
        self.identity = (
            EphemeralRs256Authority(
                issuer=issuer,
                km_audience=km_audience,
                outbound_audience=outbound_audience,
                km_client_id=km_client_id,
                km_client_secret=km_client_secret or expected_token,
                service_client_id=service_client_id,
            )
            if _CRYPTO_AVAILABLE
            else None
        )
        if fixtures_dir is not None:
            docs_file = fixtures_dir / "synthetic_documents.json"
            if docs_file.is_file():
                payload = json.loads(docs_file.read_text(encoding="utf-8"))
                for item in payload.get("items", []):
                    doc_id = str(item.get("document_id") or "")
                    if doc_id:
                        self.documents[doc_id] = item

    def queue_callback_fault(self, status_code: int, payload: dict[str, Any] | None = None) -> None:
        self._callback_faults.append((int(status_code), payload or {"error": "injected_fault"}))

    def register_correlation(self, event_id: str, record: dict[str, Any]) -> None:
        self.correlations[str(event_id).lower()] = dict(record)

    def _header(self, headers: dict[str, str], name: str) -> str:
        target = name.lower()
        for k, v in headers.items():
            if k.lower() == target:
                return v
        return ""

    def _authorize(self, headers: dict[str, str], required_scopes: tuple[str, ...] = ()) -> tuple[int, str]:
        auth = self._header(headers, "Authorization")
        if not auth.startswith("Bearer "):
            return 401, "UNAUTHORIZED"
        token = auth[7:].strip()
        if not token:
            return 401, "UNAUTHORIZED"
        if hmac.compare_digest(token.encode("utf-8"), self.expected_token.encode("utf-8")):
            return 200, "STATIC_OK"
        if self.identity is not None and token.count(".") == 2:
            ok, _, reason = self.identity.verify_jwt(
                token,
                expected_audience=self.identity.outbound_audience,
                expected_client_id=self.identity.km_client_id,
                required_any_scope=required_scopes,
            )
            if ok:
                return 200, "JWT_OK"
            return (403 if reason == "INSUFFICIENT_SCOPE" else 401), reason
        return 401, "UNAUTHORIZED"

    def handle_request(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        parsed = urlsplit(path)
        route = parsed.path

        if method == "GET" and route == "/health":
            return self._json(
                200,
                {
                    "status": "ok",
                    "mode": "dev_isolated_stub",
                    "external_egress": False,
                    "received_callbacks": len(self.callbacks),
                    "jwks_enabled": self.identity is not None,
                    "supported_contracts": ["v1", "v1.3", "v1.4", "v1.4.1", "equipment-aggregate"],
                },
            )

        if method == "GET" and route in ("/.well-known/jwks", "/.well-known/jwks.json"):
            if self.identity is None:
                return self._json(503, {"error": "JWKS_UNAVAILABLE"})
            return self._json(200, self.identity.jwks())

        if method == "POST" and route == "/oauth/token":
            auth_hdr = self._header(headers, "Authorization")
            if self.identity is not None and (auth_hdr or body):
                code, payload = self.identity.handle_token_request(auth_hdr, body)
                return self._json(code, payload)
            return self._json(
                200,
                {
                    "access_token": self.expected_token,
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": "km.dev.stub",
                },
            )

        if method == "GET" and route == "/api/v1/callbacks":
            status, reason = self._authorize(headers)
            if status != 200:
                return self._json(status, {"error": reason, "detail": "DEV Stub Bearer Token 無效"})
            return self._json(200, {"items": self.callbacks})

        if method == "POST" and route in CALLBACK_SCOPE_BY_PATH:
            status, reason = self._authorize(headers, CALLBACK_SCOPE_BY_PATH[route])
            if status != 200:
                return self._json(status, {"error": reason, "detail": "DEV Stub 驗證或 Scope 不符"})
            if self._callback_faults:
                f_code, f_body = self._callback_faults.pop(0)
                return self._json(f_code, f_body)
            try:
                parsed_body = json.loads(body.decode("utf-8")) if body else {}
            except Exception:
                return self._json(400, {"error": "INVALID_JSON"})
            idem = self._header(headers, "Idempotency-Key")
            digest = hashlib.sha256(json.dumps(parsed_body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            if route in V2_CALLBACK_PATHS and idem:
                cache_key = (route, idem)
                prev = self._idempotency_cache.get(cache_key)
                if prev is not None:
                    if prev == digest:
                        return 204, {}, b""
                    return self._json(409, {"error": "callback_id_conflict"})
                self._idempotency_cache[cache_key] = digest
            record = {
                "received_at": datetime.now(timezone.utc).isoformat(),
                "path": route,
                "idempotency_key": idem,
                "payload": parsed_body,
            }
            self.callbacks.append(record)
            return self._json(202, {"status": "accepted_by_stub", "total_callbacks": len(self.callbacks)})

        if method == "GET":
            corr_match = _CORRELATION_RE.match(route)
            if corr_match:
                status, reason = self._authorize(headers, ("csit.document.read",))
                if status != 200:
                    return self._json(status, {"error": reason})
                rec = self.correlations.get(corr_match.group(1).lower())
                if rec is None:
                    return self._json(404, {"error": "correlation_not_found"})
                code, hdrs, raw = self._json(200, rec)
                hdrs["Cache-Control"] = "no-store"
                return code, hdrs, raw

            for pattern in _DOWNLOAD_PATTERNS:
                m = pattern.match(route)
                if m:
                    status, reason = self._authorize(headers, ("csit.document.read",))
                    if status != 200:
                        return self._json(status, {"error": reason, "detail": "DEV Stub 下載授權無效"})
                    doc_id = m.group(1)
                    doc = self.documents.get(doc_id)
                    if not doc:
                        return self._json(404, {"error": "SYNTHETIC_DOCUMENT_NOT_FOUND"})
                    content = str(doc.get("synthetic_content", "")).encode("utf-8")
                    sha = hashlib.sha256(content).hexdigest()
                    fname = str(doc.get("file_name") or f"{doc_id}.txt")
                    return (
                        200,
                        {
                            "Content-Type": "text/plain; charset=utf-8",
                            "Content-Disposition": f'attachment; filename="{fname}"',
                            "X-Content-SHA256": sha,
                            "X-KM-Synthetic-Only": "true",
                        },
                        content,
                    )

        return self._json(404, {"error": "NOT_FOUND"})

    @staticmethod
    def _json(code: int, payload: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return code, {"Content-Type": "application/json; charset=utf-8"}, raw


def make_server(host: str, port: int, state: StubState) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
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

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch()

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return HTTPServer((host, port), Handler)


def main() -> int:
    parser = argparse.ArgumentParser(description="KM DEV 離線 CSIT Stub")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=28765)
    parser.add_argument("--fixtures", default=str(Path(__file__).resolve().parent / "synthetic_fixtures"))
    args = parser.parse_args()
    token = os.environ.get("KM_CSIT_STUB_TOKEN", "dev-stub-local-token")
    state = StubState(expected_token=token, fixtures_dir=Path(args.fixtures))
    server = make_server(args.host, args.port, state)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
