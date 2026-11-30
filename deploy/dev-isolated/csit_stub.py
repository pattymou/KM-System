"""KM Phase 5 獨立 DEV 離線 CSIT Mock／Stub 服務。

用途：
- 在不連線任何正式 CSIT 或外部系統的前提下，模擬文件下載、Token 簽發與 Callback 接收。
- 僅使用 Python 標準函式庫，所有狀態存於記憶體（不寫入正式資料庫、不外送任何網路請求）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any


class StubState:
    def __init__(self, expected_token: str, fixtures_dir: Path | None = None) -> None:
        self.expected_token = expected_token
        self.callbacks: list[dict[str, Any]] = []
        self.documents: dict[str, dict[str, Any]] = {}
        if fixtures_dir is not None:
            docs_file = fixtures_dir / "synthetic_documents.json"
            if docs_file.is_file():
                payload = json.loads(docs_file.read_text(encoding="utf-8"))
                for item in payload.get("items", []):
                    doc_id = str(item.get("document_id") or "")
                    if doc_id:
                        self.documents[doc_id] = item

    def handle_request(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        if method == "GET" and path == "/health":
            return self._json(
                200,
                {
                    "status": "ok",
                    "mode": "dev_isolated_stub",
                    "external_egress": False,
                    "received_callbacks": len(self.callbacks),
                },
            )

        if method == "POST" and path == "/oauth/token":
            return self._json(
                200,
                {
                    "access_token": self.expected_token,
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": "km.dev.stub",
                },
            )

        auth = headers.get("Authorization", "")
        if auth != f"Bearer {self.expected_token}":
            return self._json(401, {"error": "UNAUTHORIZED", "detail": "DEV Stub Bearer Token 無效"})

        if method == "POST" and path == "/api/v1/callbacks":
            try:
                parsed = json.loads(body.decode("utf-8")) if body else {}
            except Exception:
                return self._json(400, {"error": "INVALID_JSON"})
            record = {
                "received_at": datetime.now(timezone.utc).isoformat(),
                "idempotency_key": headers.get("Idempotency-Key", ""),
                "payload": parsed,
            }
            self.callbacks.append(record)
            return self._json(202, {"status": "accepted_by_stub", "total_callbacks": len(self.callbacks)})

        if method == "GET" and path == "/api/v1/callbacks":
            return self._json(200, {"items": self.callbacks})

        if method == "GET" and path.startswith("/api/v1/documents/") and path.endswith("/download"):
            parts = path.strip("/").split("/")
            if len(parts) == 5:
                doc_id = parts[3]
                doc = self.documents.get(doc_id)
                if not doc:
                    return self._json(404, {"error": "SYNTHETIC_DOCUMENT_NOT_FOUND"})
                content = str(doc.get("synthetic_content", "")).encode("utf-8")
                sha = hashlib.sha256(content).hexdigest()
                return (
                    200,
                    {
                        "Content-Type": "text/plain; charset=utf-8",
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
