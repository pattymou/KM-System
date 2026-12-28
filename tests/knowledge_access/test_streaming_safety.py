"""Verify streaming RagBudget, metrics, cancellation, revocation, disconnect, and enterprise progress safety."""
import asyncio
import json
import threading
import time
import unittest
import uuid
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import requests
from fastapi import HTTPException

from src.km_permissions import Permissions
from src.knowledge_access import AccessContext, AccessDenied, ResourceGrant, knowledge_scope
from src.query_metrics import measurements, model_calls
from src.web_api import llm_failover, zone_routes as routes
from src.web_api.openai_compatible_client import (
    OpenAICompatibleClient,
    RagBudget,
    RagBudgetExceeded,
    StreamCancelled,
    StreamInterrupted,
    cancel_scope,
    rag_budget,
    reasoning_effort,
)
from src.wifi8 import progress
from src.zone_pages.agent import TaskStore, ZoneAgent
from src.zone_pages.conversation import TaskReferences
from tests.knowledge_access.test_authority import fixture_context, subject


class FakeRedis:
    def __init__(self):
        self.data = {}
        self.lists = {}
        self.ttl = {}
        self.lock = threading.Lock()

    def set(self, key, value, ex=None, **kw):
        with self.lock:
            self.data[key] = value.encode("utf-8") if isinstance(value, str) else value
            self.ttl[key] = ex
            return True

    def get(self, key):
        with self.lock:
            return self.data.get(key)

    def rpush(self, key, value):
        with self.lock:
            self.lists.setdefault(key, []).append(value.encode("utf-8") if isinstance(value, str) else value)

    def expire(self, key, seconds):
        with self.lock:
            self.ttl[key] = seconds

    def lrange(self, key, start, stop):
        with self.lock:
            return self.lists.get(key, [])[start:stop + 1]

    def eval(self, script, n, key, task, raw, ttl):
        with self.lock:
            if key in self.data:
                return [self.data[key], 0]
            self.data[key] = raw.encode("utf-8") if isinstance(raw, str) else raw
            self.data[task] = raw.encode("utf-8") if isinstance(raw, str) else raw
            self.ttl[key] = ttl
            self.ttl[task] = ttl
            return [raw, 1]


class FakeStreamResponse:
    def __init__(self, lines, status_code=200, fail_on_iter=None):
        self._lines = lines
        self.status_code = status_code
        self._fail_on_iter = fail_on_iter

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)

    def iter_lines(self):
        for idx, line in enumerate(self._lines):
            if self._fail_on_iter is not None and idx == self._fail_on_iter:
                raise requests.ConnectionError("stream dropped")
            yield line.encode("utf-8")


class FakeJsonResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)

    def json(self):
        return self._payload


def _sse_chunk(text=None, *, model="gpt-5.6-luna", usage=None, finish=None):
    payload = {"id": "cmpl-1", "model": model, "choices": []}
    if text is not None or finish is not None:
        delta = {"content": text} if text is not None else {}
        payload["choices"] = [{"delta": delta, "finish_reason": finish}]
    if usage is not None:
        payload["usage"] = usage
    return "data: " + json.dumps(payload, ensure_ascii=False)


class StreamingClientSafetyTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict("os.environ", {"TEST_STREAM_KEY": "test-key"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def _client(self, provider="sub2api"):
        return OpenAICompatibleClient(
            model="gpt-5.6-luna",
            base_url="http://gateway.test/v1",
            timeout=60,
            max_tokens=2000,
            api_key_env="TEST_STREAM_KEY",
            provider=provider,
        )

    def test_streaming_enforces_budget_single_reservation_usage_metrics_and_reasoning_effort(self):
        sent = []
        lines = [
            _sse_chunk("RSRP "),
            _sse_chunk("為參考訊號接收功率。", finish="stop"),
            _sse_chunk(usage={"prompt_tokens": 120, "completion_tokens": 35, "total_tokens": 155}),
            "data: [DONE]",
        ]

        def fake_post(url, headers, json, timeout, stream=False):
            sent.append((json, timeout, stream))
            return FakeStreamResponse(lines)

        auth_checks = []
        ctx = AccessContext(subject(), lambda p: auth_checks.append(1) or True, lambda *a: None)
        budget = RagBudget(seconds=45)
        deltas = []
        with patch("src.web_api.openai_compatible_client.requests.post", side_effect=fake_post), \
                knowledge_scope(ctx), measurements(), rag_budget(budget), reasoning_effort("none"):
            resp = self._client().chat.completions.create(
                messages=[{"role": "user", "content": "什麼是 RSRP"}],
                temperature=0.1,
                on_delta=deltas.append,
            )
            recorded = model_calls()

        self.assertEqual("".join(deltas), "RSRP 為參考訊號接收功率。")
        self.assertEqual(resp.choices[0].message.content, "RSRP 為參考訊號接收功率。")
        self.assertEqual(resp.usage, {"prompt_tokens": 120, "completion_tokens": 35, "total_tokens": 155})
        self.assertEqual(budget.calls, 1)
        self.assertEqual(len(auth_checks), 1)
        self.assertTrue(sent[0][2])
        self.assertEqual(sent[0][0]["stream_options"], {"include_usage": True})
        self.assertEqual(sent[0][0]["reasoning_effort"], "none")
        self.assertLessEqual(sent[0][1], 45)
        self.assertEqual(len(recorded), 1)
        self.assertTrue(recorded[0]["streaming"])
        self.assertIsNotNone(recorded[0]["first_token_ms"])
        self.assertEqual(recorded[0]["usage"]["total_tokens"], 155)

        # ModaOne backup provider must not have reasoning_effort injected from primary ContextVar.
        sent.clear()
        with patch("src.web_api.openai_compatible_client.requests.post", side_effect=fake_post), \
                knowledge_scope(ctx), measurements(), rag_budget(RagBudget(seconds=45)), reasoning_effort("none"):
            self._client(provider="modaone").chat.completions.create(
                messages=[{"role": "user", "content": "hi"}],
                on_delta=lambda _: None,
            )
        self.assertNotIn("reasoning_effort", sent[0][0])

    def test_streaming_pre_delivery_failure_falls_back_without_double_budget_deduction(self):
        calls = []

        def fake_post(url, headers, json, timeout, stream=False):
            calls.append((stream, json))
            if stream:
                raise requests.Timeout("stream handshake timeout")
            return FakeJsonResponse({
                "id": "cmpl-fallback",
                "model": "gpt-5.6-luna",
                "choices": [{"message": {"content": "非串流備援回答"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
            })

        ctx = AccessContext(subject(), lambda p: True, lambda *a: None)
        budget = RagBudget(seconds=60)
        deltas = []
        with patch("src.web_api.openai_compatible_client.requests.post", side_effect=fake_post), \
                knowledge_scope(ctx), measurements(), rag_budget(budget):
            resp = self._client().chat.completions.create(
                messages=[{"role": "user", "content": "test"}],
                on_delta=deltas.append,
            )

        self.assertEqual(deltas, [])
        self.assertEqual(resp.choices[0].message.content, "非串流備援回答")
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0][0])
        self.assertFalse(calls[1][0])
        self.assertNotIn("stream_options", calls[1][1])
        # Critical: fallback must reuse the single budget reservation, never double-deduct.
        self.assertEqual(budget.calls, 1)
        self.assertEqual(budget.output_reserved, 2000)

    def test_streaming_post_delivery_failure_raises_interrupted_and_never_retries_backup(self):
        lines = [_sse_chunk("部分回答"), _sse_chunk("不應到達")]
        backup = Mock()

        def fake_post(url, headers, json, timeout, stream=False):
            return FakeStreamResponse(lines, fail_on_iter=1)

        client = llm_failover.FailoverClient(self._client(), backup)
        deltas = []
        with patch("src.web_api.openai_compatible_client.requests.post", side_effect=fake_post), \
                rag_budget(RagBudget(seconds=60)):
            with self.assertRaises(StreamInterrupted):
                client.chat.completions.create(messages=[{"role": "user", "content": "x"}], on_delta=deltas.append)

        self.assertEqual(deltas, ["部分回答"])
        backup.chat.completions.create.assert_not_called()
        self.assertEqual(client.stats["backup_calls"], 0)

    def test_streaming_cancel_timeout_and_acl_revocation_never_failover_to_backup(self):
        lines = [_sse_chunk("第一段"), _sse_chunk("第二段"), "data: [DONE]"]
        backup = Mock()
        client = llm_failover.FailoverClient(self._client(), backup)

        # 1. Mid-stream cancel
        cancelled = [False]
        deltas = []

        def on_delta(piece):
            deltas.append(piece)
            cancelled[0] = True

        with patch("src.web_api.openai_compatible_client.requests.post", return_value=FakeStreamResponse(lines)), \
                rag_budget(RagBudget(seconds=60)), cancel_scope(lambda: cancelled[0]):
            with self.assertRaises(StreamCancelled):
                client.chat.completions.create(messages=[{"role": "user", "content": "x"}], on_delta=on_delta)
        self.assertEqual(deltas, ["第一段"])
        backup.chat.completions.create.assert_not_called()

        # 2. Mid-stream budget expiry
        now = [0.0]
        budget = RagBudget(seconds=5, clock=lambda: now[0])

        def expire_on_first(_):
            now[0] = 6.0

        with patch("src.web_api.openai_compatible_client.requests.post", return_value=FakeStreamResponse(lines)), \
                rag_budget(budget):
            with self.assertRaises(RagBudgetExceeded):
                client.chat.completions.create(messages=[{"role": "user", "content": "x"}], on_delta=expire_on_first)
        backup.chat.completions.create.assert_not_called()

        # 3. Egress ACL revocation
        ctx = AccessContext(subject(), lambda p: False, lambda *a: None)
        with knowledge_scope(ctx), rag_budget(RagBudget(seconds=60)):
            with self.assertRaises(AccessDenied):
                client.chat.completions.create(messages=[{"role": "user", "content": "x"}], on_delta=lambda _: None)
        backup.chat.completions.create.assert_not_called()


class GeneralStreamingAndEnterpriseProgressTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict("os.environ", {"KM_GENERAL_KNOWLEDGE_ENABLED": "1"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        c, qdrant = fixture_context(subject(), {})
        self.addCleanup(qdrant.close)
        self.context = replace(c, permissions=Permissions(False, "user"))
        cm = knowledge_scope(self.context)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.owner = {"user_id": "owner-a", "instance_id": "da40"}
        self.redis = FakeRedis()

    def _streaming_complete(self, chunks, *, fail_after=None, on_call=None):
        def complete(messages):
            if on_call:
                on_call("complete", messages)
            return "".join(chunks)

        def stream(messages, on_delta, cancel_check=None):
            if on_call:
                on_call("stream", messages)
            from src.query_metrics import record_model
            for idx, piece in enumerate(chunks):
                if cancel_check and cancel_check():
                    raise StreamCancelled("查詢已取消")
                if fail_after is not None and idx == fail_after:
                    raise StreamInterrupted("mid-stream disconnect")
                on_delta(piece)
            record_model("sub2api", "gpt-5.6-luna", "gpt-5.6-luna", {"prompt_tokens": 80, "completion_tokens": 30, "total_tokens": 110}, 420.0, first_token_ms=95.0, streaming=True)
            return "".join(chunks)

        complete.stream = stream
        complete._km_supports_stream = True
        return complete

    def test_pure_general_knowledge_streams_safely_and_sanitizes_markers(self):
        calls = []
        chunks = [
            "MODE:GENERAL\nRSRP 是參考訊號接收功率",
            "[S1]，詳細可看 [3GPP](https://example.test/3gpp) 規範。",
            "\n追問：RSRQ 和 SINR 有何不同？",
        ]
        complete = self._streaming_complete(chunks, on_call=lambda kind, _: calls.append(kind))
        catalog = Mock()
        catalog.search.return_value = []
        catalog.search_diagnostics.return_value = {"status": "no_visible_match"}
        progress.register(self.redis, "t-gen", self.owner)
        emit = progress.Emitter(self.redis, "t-gen", clock=lambda: 10.0)

        with measurements():
            result = ZoneAgent(catalog, complete).answer(
                task_id="t-gen",
                zone_label="行動通訊專區",
                zone_names=["行動通訊專區"],
                question="請說明 5G NR 中 RSRP、RSRQ 與 SINR 的定義、差異與工程判讀方式。",
                history=[],
                owner=self.owner,
                file_records={},
                emit=emit,
            )
        emit.flush()

        self.assertEqual(calls, ["stream"])
        self.assertTrue(result["evidence_summary"].get("streamed_general_knowledge"))
        self.assertEqual(result["llm_first_token_ms"], 95.0)
        self.assertEqual(progress.stream_mode(self.redis, "t-gen"), "pure_general_knowledge")
        # Pending zone_events MUST expose sanitized delta events without MODE:GENERAL, [S1], URL, or 追問：
        pending = progress.read(self.redis, "t-gen", self.owner, 0)
        safe = routes._safe_pending_events(self.redis, "t-gen", pending["events"])
        streamed_text = "".join(e["text"] for e in safe if e["type"] == "delta")
        self.assertNotIn("模型一般知識，未經KM文件驗證", streamed_text)
        self.assertNotIn("模型一般知識，未經KM文件驗證", result["answer_main"])
        self.assertEqual(result["grounding"]["status"], "model_general_knowledge")
        self.assertEqual(result["evidence_summary"]["answer_kind"], "general_knowledge")
        self.assertIn("RSRP 是參考訊號接收功率", streamed_text)
        self.assertIn("3GPP", streamed_text)
        self.assertNotIn("MODE:GENERAL", streamed_text)
        self.assertNotIn("[S1]", streamed_text)
        self.assertNotIn("https://example.test", streamed_text)
        self.assertNotIn("追問：", streamed_text)
        self.assertEqual(result["extension"]["followups"], ["RSRQ 和 SINR 有何不同？"])

        # Kill-switch KM_GENERAL_STREAMING_ENABLED=0 disables streaming cleanly.
        calls.clear()
        with patch.dict("os.environ", {"KM_GENERAL_STREAMING_ENABLED": "0"}), measurements():
            result_off = ZoneAgent(catalog, complete).answer(
                task_id="t-gen-off",
                zone_label="行動通訊專區",
                zone_names=["行動通訊專區"],
                question="請說明 5G NR 中 RSRP、RSRQ 與 SINR 的定義、差異與工程判讀方式。",
                history=[],
                owner=self.owner,
                file_records={},
                emit=lambda _: None,
            )
        self.assertEqual(calls, ["complete"])
        self.assertNotIn("streamed_general_knowledge", result_off["evidence_summary"])

    def test_general_streaming_blocked_when_mixed_or_history_or_files_present(self):
        calls = []
        complete = self._streaming_complete(["RSRP 是一般技術定義。"], on_call=lambda kind, _: calls.append(kind))
        catalog = Mock()
        catalog.search.return_value = []
        catalog.search_diagnostics.return_value = {"status": "no_visible_match"}
        # 1. Mixed denied-enterprise + general question must never stream
        progress.register(self.redis, "t-mixed", self.owner)
        emit = progress.Emitter(self.redis, "t-mixed")
        ZoneAgent(catalog, complete).answer(
            task_id="t-mixed",
            zone_label="行動通訊專區",
            zone_names=["行動通訊專區"],
            question="其他部門的測試報告怎麼寫？另外請說明 5G NR 中 RSRP 與 RSRQ 的定義與差異。",
            history=[],
            owner=self.owner,
            file_records={},
            emit=emit,
        )
        self.assertEqual(calls, ["complete"])
        self.assertIsNone(progress.stream_mode(self.redis, "t-mixed"))

        # 2. Discarded enterprise passages must stay non-streaming so leak stripping runs on full text
        calls.clear()
        agent = ZoneAgent(catalog, complete)
        plan = {
            "public_question": "什麼是 RSRP",
            "tools": ["general_knowledge"],
            "mixed": False,
            "denied": False,
            "time_context": {},
            "response_strategy": {"mode": "explanation", "formula_detail": False},
        }
        from src.zone_pages.tools import ToolExecutor
        agent._general(
            "t-disc",
            self.owner,
            "什麼是 RSRP",
            plan,
            ToolExecutor(plan, RagBudget()),
            time.monotonic(),
            lambda _: None,
            discarded_passages=[{"source": "DEV-A100", "content": "DEV-A100 缺值"}],
            allow_stream=True,
        )
        self.assertEqual(calls, ["complete"])

    def test_enterprise_qa_never_exposes_pending_deltas_and_emits_real_progress_phases(self):
        # Set up one authorized enterprise passage; first draft fails citation check, second draft fixes it.
        doc_id = str(uuid.uuid4())
        rev = f"{doc_id}:v1"
        key = f"col:{rev}"
        grant = ResourceGrant(key, rev, "shared", "", True, True, True, "pv1")
        ctx = AccessContext(subject(), lambda p: True, lambda p, k, r: grant if k == key else None, permissions=Permissions(False, "user"))
        from src.csit_access import ResourceRef
        ctx.references[(key, rev)] = ResourceRef(doc_id, 1, "DocumentLibraryFile", doc_id)

        hit = {
            "doc": {
                "title": "WiFi 測試指南",
                "original_file_name": "wifi_guide.pdf",
                "revision_id": rev,
                "publisher": "CSIT",
                "analysis_eligible": True,
                "_source_key": key,
                "document_type": "TechnicalGuide",
            },
            "chunk": {"content": "Chariot 測試使用 TCP 協定，持續 60 秒，設定 10 條串流。", "location_label": "第 1 頁"},
        }
        catalog = Mock()
        catalog.search.return_value = [hit]
        catalog.search_diagnostics.return_value = {"status": "matched"}

        drafts = [
            "MODE:SOURCES\nChariot 測試使用 TCP 協定，持續 99 秒。[S1]",  # wrong value -> triggers repair
            "MODE:SOURCES\nChariot 測試使用 TCP 協定，持續 60 秒。[S1]",  # verified repair
        ]
        events_seen = []

        def emit_capture(ev):
            events_seen.append(ev)
            emitter(ev)

        progress.register(self.redis, "t-ent", self.owner)
        emitter = progress.Emitter(self.redis, "t-ent")
        with knowledge_scope(ctx), measurements():
            result = ZoneAgent(catalog, lambda _: drafts.pop(0)).answer(
                task_id="t-ent",
                zone_label="Wi-Fi專區",
                zone_names=["Wi-Fi專區"],
                question="請依文件說明 Chariot 測試參數與持續時間",
                history=[],
                owner=self.owner,
                file_records={},
                emit=emit_capture,
            )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["grounding"]["status"], "source_referenced")
        self.assertIsNone(progress.stream_mode(self.redis, "t-ent"))
        tool_labels = [e["label"] for e in events_seen if e.get("type") == "tool"]
        self.assertIn("搜尋專區文件", tool_labels)
        self.assertIn("AI 分析", tool_labels)
        self.assertIn("驗證引用與數值", tool_labels)
        self.assertIn("修訂引用與驗證", tool_labels)
        self.assertIn("檢查回答依據", tool_labels)
        # Ensure zero fake percentage or ETA text in any progress label.
        for label in tool_labels:
            self.assertNotIn("%", label)
            self.assertNotIn("預計", label)
            self.assertNotIn("剩餘", label)
        # Even while pending (before TaskStore.save), enterprise events NEVER expose delta!
        pending = progress.read(self.redis, "t-ent", self.owner, 0)
        safe = routes._safe_pending_events(self.redis, "t-ent", pending["events"])
        self.assertTrue(all(e["type"] == "tool" for e in safe))
        self.assertFalse(any(e["type"] == "delta" for e in safe))

    def test_mid_stream_revocation_emits_reset_and_blocks_taskstore_save(self):
        active = [True]
        ctx = AccessContext(subject(), lambda p: active[0], lambda *a: None, permissions=Permissions(False, "user"))
        chunks = ["RSRP 是參考訊號接收功率，", "用來評估無線訊號強度。"]

        def complete(messages):
            return "".join(chunks)

        def stream(messages, on_delta, cancel_check=None):
            on_delta(chunks[0])
            active[0] = False  # Revoke user mid-stream!
            on_delta(chunks[1])
            return "".join(chunks)

        complete.stream = stream
        complete._km_supports_stream = True
        catalog = Mock()
        catalog.search.return_value = []
        catalog.search_diagnostics.return_value = {"status": "no_visible_match"}
        progress.register(self.redis, "t-rev", self.owner)
        body = routes.AgentBody(question="請說明 5G NR 中 RSRP、RSRQ 與 SINR 的定義與差異。")

        with knowledge_scope(ctx), \
                patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_catalog", return_value=catalog), \
                patch.object(routes, "_complete", return_value=complete):
            routes._run("t-rev", "行動通訊專區", ["行動通訊專區"], body, self.owner, {})

        # Revoked task must emit reset + done(failed, authority) and NOT save a completed answer!
        pending = progress.read(self.redis, "t-rev", self.owner, 0)
        types_seen = [e["type"] for e in pending["events"]]
        self.assertIn("reset", types_seen)
        self.assertEqual(pending["events"][-1]["type"], "done")
        self.assertEqual(pending["events"][-1]["status"], "failed")
        self.assertEqual(pending["events"][-1]["reason"], "authority")
        self.assertIsNone(self.redis.get("zonepages:agent:result:t-rev"))

    def test_cancel_endpoint_is_owner_and_zone_isolated_and_aborts_inflight_task(self):
        cid = str(uuid.uuid4())
        body = routes.AgentBody(question="請說明 5G NR 中 RSRP、RSRQ 與 SINR 的定義與差異。", conversation_id=cid, request_id=str(uuid.uuid4()))
        ref, _ = TaskReferences(self.redis, self.owner, "行動通訊專區").claim(body)
        tid = ref["task_id"]
        progress.register(self.redis, tid, self.owner)

        # Other user cannot cancel or read events
        with patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_identity", return_value={"sub": "other-user", "instance_id": "da40"}), \
                patch.object(routes, "_zone", return_value=("mobile", "行動通訊專區", ["行動通訊專區"])):
            with self.assertRaises(HTTPException) as exc1:
                asyncio.run(routes.zone_cancel("mobile", tid, SimpleNamespace()))
            self.assertEqual(exc1.exception.status_code, 404)
            with self.assertRaises(HTTPException) as exc2:
                asyncio.run(routes.zone_events("mobile", tid, SimpleNamespace(), 0))
            self.assertEqual(exc2.exception.status_code, 404)
        self.assertFalse(progress.is_cancelled(self.redis, tid))

        # Wrong zone cannot cancel
        with patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_identity", return_value={"sub": "owner-a", "instance_id": "da40"}), \
                patch.object(routes, "_zone", return_value=("wifi", "Wi-Fi專區", ["Wi-Fi專區"])):
            with self.assertRaises(HTTPException) as exc3:
                asyncio.run(routes.zone_cancel("wifi", tid, SimpleNamespace()))
            self.assertEqual(exc3.exception.status_code, 404)
        self.assertFalse(progress.is_cancelled(self.redis, tid))

        # Owner in matching zone cancels cleanly
        with patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_identity", return_value={"sub": "owner-a", "instance_id": "da40"}), \
                patch.object(routes, "_zone", return_value=("mobile", "行動通訊專區", ["行動通訊專區"])):
            resp = asyncio.run(routes.zone_cancel("mobile", tid, SimpleNamespace()))
            self.assertEqual(resp, {"task_id": tid, "cancelled": True})
        self.assertTrue(progress.is_cancelled(self.redis, tid))

        # In-flight worker observes cancellation, emits reset + done('cancelled'), never saves completed answer
        def complete_that_checks_cancel(messages):
            raise AssertionError("should have cancelled via stream")

        def stream_that_checks_cancel(messages, on_delta, cancel_check=None):
            from src.web_api.openai_compatible_client import _cancel_check
            check = cancel_check or _cancel_check.get()
            if check and check():
                raise StreamCancelled("查詢已取消")
            return "should not complete"

        complete_that_checks_cancel.stream = stream_that_checks_cancel
        complete_that_checks_cancel._km_supports_stream = True
        cancel_catalog = Mock()
        cancel_catalog.search.return_value = []
        cancel_catalog.search_diagnostics.return_value = {"status": "no_visible_match"}
        with patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_catalog", return_value=cancel_catalog), \
                patch.object(routes, "_complete", return_value=complete_that_checks_cancel):
            routes._run(tid, "行動通訊專區", ["行動通訊專區"], body, self.owner, {})

        saved = TaskStore(self.redis).get(tid, owner=self.owner)
        self.assertEqual(saved["status"], "cancelled")
        self.assertNotIn("answer_main", saved)
        ev = progress.read(self.redis, tid, self.owner, 0)
        self.assertEqual(ev["events"][-1]["status"], "cancelled")

    def test_websocket_disconnect_cancels_inflight_generation_without_saving_partial(self):
        from src.web_api import llm_profiles
        from src.web_api.openai_compatible_client import _cancel_check

        started = threading.Event()
        observed_cancel = threading.Event()

        def slow_answer(**kwargs):
            started.set()
            check = _cancel_check.get()
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                if check and check():
                    observed_cancel.set()
                    raise StreamCancelled("查詢已取消")
                time.sleep(0.01)
            return {"task_id": kwargs["task_id"], "owner": self.owner, "status": "completed", "answer_main": "不應保存", "_authority_zone": "行動通訊專區"}

        async def fake_receive():
            while not started.is_set():
                await asyncio.sleep(0.01)
            return {"type": "websocket.disconnect", "code": 1001}

        socket = SimpleNamespace(
            accept=AsyncMock(),
            receive_json=AsyncMock(return_value={"question": "什麼是 RSRP"}),
            receive=fake_receive,
            send_json=AsyncMock(),
            close=AsyncMock(),
        )
        registry = Mock()
        registry.complete_for.return_value = (None, SimpleNamespace(id="auto", label="自動"))
        agent = Mock()
        agent.answer.side_effect = slow_answer

        with patch.object(routes, "_identity", return_value={"sub": "owner-a", "instance_id": "da40"}), \
                patch.object(routes, "_zone", return_value=("mobile", "行動通訊專區", ["行動通訊專區"])), \
                patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_catalog"), \
                patch.object(routes, "_complete", return_value=None), \
                patch.object(routes, "ZoneAgent", return_value=agent), \
                patch.object(llm_profiles, "get_registry", return_value=registry):
            asyncio.run(routes.zone_agent_websocket("mobile", socket))

        self.assertTrue(observed_cancel.is_set())
        socket.send_json.assert_not_called()
        self.assertFalse(any(k.startswith("zonepages:agent:result:") for k in self.redis.data))

    def test_general_exclusion_verbs_and_stacked_modifiers_route_to_pure_general_streaming(self):
        from src.zone_pages.planning import query_plan
        # Owner UAT phrasing + general Chinese/English exclusion variants with verbs & stacked scope words
        pure_cases = [
            "請以一般技術知識說明 RSRP、RSRQ、SINR 的差異及其與吞吐量的關係，不需要查詢企業內部文件。",
            "請說明 Wi-Fi 7 MLO 與吞吐量的關係，無需檢索公司內部報告。",
            "Explain the differences between RSRP, RSRQ, and SINR and how they affect throughput without searching internal enterprise documents.",
        ]
        for q in pure_cases:
            plan = query_plan(q, numeric_available=True, current_zone="mobile")
            self.assertTrue(plan["general_allowed"], q)
            self.assertTrue(plan["general_only"], q)
            self.assertEqual(plan["tools"], ["general_knowledge"], q)
            self.assertFalse(plan["numeric"], q)
            self.assertFalse(plan["graph"], q)
            self.assertEqual(plan["strategy"], "public_technical", q)

        # Real enterprise queries and mixed/model-specific queries must NEVER bypass enterprise retrieval
        enterprise_cases = [
            "請查詢企業內部文件，說明 DEV-A100 與 DEV-B200 的 RSRP 與吞吐量。",
            "不查企業內部文件，但請幫我比較 DEV-A100 與 DEV-B200 的實測數據。",
            "請比較 A100 與 B200 的模擬報告數值。",
        ]
        for q in enterprise_cases:
            plan = query_plan(q, numeric_available=True, current_zone="mobile")
            self.assertFalse(plan["general_only"], q)
            self.assertIn("qdrant", plan["tools"], q)

    def test_zone_result_exposes_stream_mode_only_for_pure_general_and_signals_done_on_revoked_failure(self):
        cid = str(uuid.uuid4())
        body = routes.AgentBody(question="請說明 RSRP，不需查詢企業內部文件。", conversation_id=cid, request_id=str(uuid.uuid4()))
        ref, _ = TaskReferences(self.redis, self.owner, "行動通訊專區").claim(body)
        tid = ref["task_id"]
        progress.register(self.redis, tid, self.owner)
        emit = progress.Emitter(self.redis, tid)
        emit({"type": "tool", "label": "生成一般技術回答"})

        with patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_identity", return_value={"sub": "owner-a", "instance_id": "da40"}), \
                patch.object(routes, "_zone", return_value=("mobile", "行動通訊專區", ["行動通訊專區"])):
            # Before stream_mode is tagged, enterprise/default pending result has NO stream_mode key
            before = asyncio.run(routes.zone_result("mobile", tid, SimpleNamespace()))
            self.assertEqual(before["status"], "pending")
            self.assertNotIn("stream_mode", before)

            # Once server tags pure_general_knowledge, pending result exposes stream_mode
            emit({"type": "stream_mode", "mode": "pure_general_knowledge"})
            after = asyncio.run(routes.zone_result("mobile", tid, SimpleNamespace()))
            self.assertEqual(after.get("stream_mode"), "pure_general_knowledge")

            # If task fails without TaskStore save (e.g. revocation), zone_events returns done=True so UI stops polling
            emit({"type": "reset"})
            emit.done("failed", reason="authority")
            ev = asyncio.run(routes.zone_events("mobile", tid, SimpleNamespace(), 0))
            self.assertTrue(ev["done"])
            self.assertTrue(any(e.get("type") == "reset" for e in ev["events"]))

    def test_discarded_prior_enterprise_history_does_not_block_pure_general_streaming(self):
        # Reproduce exact Owner UAT scenario: prior turn in same conversation had enterprise sources,
        # next turn is an independent pure general knowledge question (continues_question == False).
        doc_id = str(uuid.uuid4())
        rev = f"{doc_id}:v1"
        key = f"col:{rev}"
        grant = ResourceGrant(key, rev, "shared", "", True, True, True, "pv1")
        ctx = AccessContext(subject(), lambda p: True, lambda p, k, r: grant if k == key else None, permissions=Permissions(False, "user"))
        cid = str(uuid.uuid4())
        prior_tid = str(uuid.uuid4())
        new_tid = str(uuid.uuid4())
        with knowledge_scope(ctx):
            ctx.require(key, rev)
            TaskStore(self.redis).save(prior_tid, {
                "task_id": prior_tid,
                "owner": self.owner,
                "status": "completed",
                "question": "請以一般技術知識說明 RSRP、RSRQ、SINR 的差異及其與吞吐量的關係，不需要查詢企業內部文件。",
                "answer_main": "舊版企業回答",
                "_authority_zone": "行動通訊知識專區",
                "_authority_sources": [[key, rev]],
                "conversation_id": cid,
            })

        fresh_ctx = AccessContext(subject(), lambda p: True, lambda p, k, r: grant if k == key else None, permissions=Permissions(False, "user"))
        calls = []
        chunks = ["RSRP 是參考訊號接收功率，", "SINR 代表訊號干擾雜訊比。\n追問：請比較不同頻寬對 5G 吞吐量的影響"]
        complete = self._streaming_complete(chunks, on_call=lambda kind, _: calls.append(kind))
        body = routes.AgentBody(
            question="請以一般技術知識說明 RSRP、RSRQ、SINR 的差異及其與吞吐量的關係，不需要查詢企業內部文件。",
            conversation_id=cid,
            request_id=str(uuid.uuid4()),
            history=[routes.Turn(role="assistant", task_id=prior_tid, content="")],
        )
        progress.register(self.redis, new_tid, self.owner)
        with knowledge_scope(fresh_ctx), \
                patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_catalog", return_value=Mock()), \
                patch.object(routes, "_complete", return_value=complete):
            routes._run(new_tid, "行動通訊知識專區", ["行動通訊知識專區"], body, self.owner, {})

        self.assertEqual(calls, ["stream"])
        self.assertEqual(progress.stream_mode(self.redis, new_tid), "pure_general_knowledge")
        with knowledge_scope(fresh_ctx):
            saved = TaskStore(self.redis).get(new_tid, owner=self.owner)
        self.assertEqual(saved["status"], "completed")
        self.assertEqual(saved["extension"]["followups"], ["請比較不同頻寬對 5G 吞吐量的影響"])
        self.assertNotIn("模型一般知識，未經KM文件驗證", saved["answer_main"])
        self.assertEqual(fresh_ctx.dependencies, set())

    def test_hyphenated_public_acronyms_and_same_tab_discourse_switch_to_general_stream(self):
        from src.zone_pages.planning import query_plan
        from src.zone_pages.agent import resets_context, continues_question, split_followups
        from src.zone_pages.agent import _GeneralStreamEmitter

        # 1. Pure-letter hyphenated standard telecom acronyms (EN-DC, MU-MIMO, CSMA-CA) must remain public technical
        for q in (
            "不查企業內部文件，請依一般技術知識說明 5G NR 載波聚合（CA）與雙連線（EN-DC）的運作差異與應用情境。",
            "請以一般技術知識說明 Wi-Fi MU-MIMO 與 CSMA-CA 的運作原理，不需要查詢企業內部文件。",
        ):
            plan = query_plan(q, numeric_available=True, current_zone="mobile")
            self.assertTrue(plan["general_allowed"], q)
            self.assertTrue(plan["general_only"], q)
            self.assertEqual(plan["strategy"], "public_technical", q)
            self.assertEqual(plan["tools"], ["general_knowledge"], q)

        # Product / internal identifiers with digits or underscores stay blocked from general_only
        for q in (
            "不查企業內部文件，請說明 DEV-A100 與 DEV-B200 的差異。",
            "不查企業內部文件，請說明 AP-100 與 DEV_TEST 的原理。",
        ):
            plan = query_plan(q, numeric_available=True, current_zone="mobile")
            self.assertFalse(plan["general_only"], q)
            self.assertIn("qdrant", plan["tools"], q)

        # 2. Discourse-marked switch from prior enterprise document turn to explicit general knowledge resets context
        prior_enterprise = {
            "question": "依企業內部文件說明 5G NR 訊號品質指標（RSRP、RSRQ、SINR）",
            "answer_main": "依目前提供的企業內部文件...",
            "_authority_passages": [{"source": "S1", "content": "RSRP"}],
        }
        switch_q = "那請以一般技術知識說明 RSRP 與 SINR 的原理，不需要查詢企業內部文件。"
        self.assertTrue(resets_context(switch_q, prior_enterprise))
        self.assertFalse(continues_question(switch_q, prior_enterprise))
        # Normal enterprise follow-ups and document references still continue context
        self.assertFalse(resets_context("那請把上述 5G NR 指標整理成表格。", prior_enterprise))
        self.assertTrue(continues_question("那請把上述 5G NR 指標整理成表格。", prior_enterprise))
        self.assertFalse(resets_context("這份文件不要查其他企業報告，只列出裡面的門檻。", prior_enterprise))

        # 3. Bolded follow-up marker is parsed and stripped from live stream deltas
        body, asks = split_followups("一般技術說明內容。\n**追問：**比較 CA 與 EN-DC 延遲｜說明 NSA 切換流程")
        self.assertEqual(body, "一般技術說明內容。")
        self.assertEqual(asks, ["比較 CA 與 EN-DC 延遲", "說明 NSA 切換流程"])
        emitted = []
        em = _GeneralStreamEmitter(emitted.append)
        em.feed("一般技術說明內容，重點整理如下。")
        em.feed("\n**追問：**比較 CA 與 EN-DC 延遲｜說明 NSA 切換流程")
        em.finish()
        joined = "".join(e["text"] for e in emitted if e.get("type") == "delta")
        self.assertNotIn("追問", joined)

        # 4. End-to-end _run: enterprise turn in same tab followed by discourse-marked EN-DC general turn streams safely
        doc_id = str(uuid.uuid4())
        rev = f"{doc_id}:v1"
        key = f"col:{rev}"
        grant = ResourceGrant(key, rev, "shared", "", True, True, True, "pv1")
        ctx = AccessContext(subject(), lambda p: True, lambda p, k, r: grant if k == key else None, permissions=Permissions(False, "user"))
        cid = str(uuid.uuid4())
        prior_tid = str(uuid.uuid4())
        new_tid = str(uuid.uuid4())
        with knowledge_scope(ctx):
            ctx.require(key, rev)
            TaskStore(self.redis).save(prior_tid, {
                "task_id": prior_tid,
                "owner": self.owner,
                "status": "completed",
                "question": "依企業內部文件說明 5G NR 訊號品質指標",
                "answer_main": "依企業內部文件說明 RSRP...",
                "_authority_zone": "行動通訊知識專區",
                "_authority_sources": [[key, rev]],
                "_authority_passages": [{"source": "S1", "content": "5G NR"}],
                "conversation_id": cid,
            })
        fresh_ctx = AccessContext(subject(), lambda p: True, lambda p, k, r: grant if k == key else None, permissions=Permissions(False, "user"))
        calls = []
        complete = self._streaming_complete(
            ["CA 是同制式載波聚合，", "EN-DC 則是 LTE 與 5G NR 雙連線。\n追問：比較 SA 與 NSA 的核心網架構差異"],
            on_call=lambda kind, _: calls.append(kind),
        )
        body = routes.AgentBody(
            question="那不查企業內部文件，請依一般技術知識說明 5G NR 載波聚合（CA）與雙連線（EN-DC）的運作差異。",
            conversation_id=cid,
            request_id=str(uuid.uuid4()),
            history=[routes.Turn(role="assistant", task_id=prior_tid, content="")],
        )
        progress.register(self.redis, new_tid, self.owner)
        with knowledge_scope(fresh_ctx), \
                patch.object(routes, "_redis", return_value=self.redis), \
                patch.object(routes, "_catalog", return_value=Mock()), \
                patch.object(routes, "_complete", return_value=complete):
            routes._run(new_tid, "行動通訊知識專區", ["行動通訊知識專區"], body, self.owner, {})

        self.assertEqual(calls, ["stream"])
        self.assertEqual(progress.stream_mode(self.redis, new_tid), "pure_general_knowledge")
        with knowledge_scope(fresh_ctx):
            saved = TaskStore(self.redis).get(new_tid, owner=self.owner)
        self.assertEqual(saved["status"], "completed")
        self.assertEqual(saved["extension"]["followups"], ["比較 SA 與 NSA 的核心網架構差異"])
        self.assertEqual(fresh_ctx.dependencies, set())


if __name__ == "__main__":
    unittest.main()
