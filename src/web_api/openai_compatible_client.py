"""OpenAI-compatible chat client for gateways such as Sub2API."""

from __future__ import annotations

import json
import logging
import os
from types import SimpleNamespace
from typing import Any, Callable

import requests
from ..query_metrics import measured

logger = logging.getLogger(__name__)


# Request-local bounds are opt-in; other callers and shared model settings are unchanged.
from contextvars import ContextVar
from contextlib import contextmanager
import time


class RagBudgetExceeded(RuntimeError):
    pass


class RagBudget:
    def __init__(self, seconds=90, clock=time.monotonic):
        self.clock=clock;self.deadline=clock()+seconds;self.calls=0;self.input_bytes=0;self.output_reserved=0
        self.model_deadline=self.deadline
    def check(self):
        if self.clock()>=self.deadline:raise RagBudgetExceeded('查詢時間預算已用完')
    def reserve(self,messages,tokens,floor):
        self.check()
        if self.clock()>=self.model_deadline:raise RagBudgetExceeded('引用修訂時間預算已用完')
        size=len(json.dumps(messages,ensure_ascii=False).encode())
        tokens=min(int(tokens),4096,8192-self.output_reserved)
        if self.calls>=2 or size>32768 or self.input_bytes+size>65536 or tokens<=0 or floor>tokens:
            raise RagBudgetExceeded('查詢模型呼叫或Token預算已用完，請縮小文件、設備或條件後重試')
        self.calls+=1;self.input_bytes+=size;self.output_reserved+=tokens
        return tokens,max(0.1,self.model_deadline-self.clock())
    @contextmanager
    def completion_window(self, reserve_seconds=5):
        """Leave time for the unchanged source checks and result delivery."""
        previous=self.model_deadline
        self.model_deadline=min(previous,self.deadline-reserve_seconds)
        try:yield
        finally:self.model_deadline=previous
    def public(self):
        return {'model_attempts':self.calls,'max_model_attempts':2,'max_output_tokens':8192,
                'reserved_output_tokens':self.output_reserved,'prompt_bytes':self.input_bytes,
                'max_prompt_bytes':65536,'remaining_seconds':max(0,round(self.deadline-self.clock(),2))}


_rag_budget=ContextVar('km_rag_budget',default=None)
_reasoning_effort=ContextVar('km_reasoning_effort',default=None)
_cancel_check=ContextVar('km_cancel_check',default=None)


@contextmanager
def reasoning_effort(level: str | None):
    """Request-scoped reasoning_effort for primary models without explicit profile overrides."""
    token=_reasoning_effort.set(level)
    try:yield level
    finally:_reasoning_effort.reset(token)


@contextmanager
def cancel_scope(check: Callable[[], bool] | None):
    """Request-scoped cooperative cancellation predicate checked before and during LLM calls."""
    token=_cancel_check.set(check)
    try:yield check
    finally:_cancel_check.reset(token)


@contextmanager
def rag_budget(budget):
    from ..knowledge_access import _execution_check
    token=_rag_budget.set(budget);check_token=_execution_check.set(budget.check)
    try:yield budget
    finally:_execution_check.reset(check_token);_rag_budget.reset(token)


class StreamInterrupted(RuntimeError):
    """A streamed answer broke after text had been delivered: it must not be retried elsewhere."""


class StreamCancelled(StreamInterrupted):
    """Caller cancelled or disconnected: stop immediately without backup failover."""


class _Completions:
    def __init__(self, client: "OpenAICompatibleClient") -> None:
        self._client = client

    def create(self, *, model: str | None = None, messages: list[dict[str, Any]],
               temperature: float = 0.3, on_delta: Callable[[str], None] | None = None, **kwargs: Any) -> Any:
        if on_delta is not None:
            return self._client._complete_streaming(model=model or self._client.model, messages=messages, temperature=temperature, on_delta=on_delta, **kwargs)
        return self._client._complete(
            model=model or self._client.model,
            messages=messages,
            temperature=temperature,
            **kwargs,
        )


class _ChatFacade:
    """Support both the KM ``chat(messages)`` and SDK-style calls."""

    def __init__(self, client: "OpenAICompatibleClient") -> None:
        self._client = client
        self.completions = _Completions(client)

    def __call__(self, messages: list[dict[str, Any]], temperature: float = 0.3) -> str:
        response = self.completions.create(messages=messages, temperature=temperature)
        return response.choices[0].message.content or ""


class OpenAICompatibleClient:
    """Non-streaming client for OpenAI-compatible ``/chat/completions`` APIs."""

    def __init__(
        self,
        model: str,
        base_url: str,
        timeout: float = 300,
        max_tokens: int = 4096,
        api_key_env: str = "SUB2API_API_KEY",
        max_tokens_floor: int = 0,
        extra_payload: dict[str, Any] | None = None,
        provider: str = 'openai_compatible',
    ) -> None:
        self.model = model
        self.provider = provider
        if provider=='openai_compatible':
            for tier in ('PRIMARY','BACKUP'):
                if model==os.getenv('KM_LLM_'+tier+'_MODEL') and base_url.rstrip('/')==os.getenv('KM_LLM_'+tier+'_BASE_URL','').rstrip('/'):
                    self.provider=os.getenv('KM_LLM_'+tier+'_PROVIDER') or provider
                    break
        self.max_tokens_floor = int(max_tokens_floor)   # reasoning models spend max_tokens on thinking; a caller's small limit is raised to this
        self.extra_payload = dict(extra_payload or {})  # fixed request fields (e.g. reasoning_effort); a caller's own kwargs win
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)
        self.max_tokens = int(max_tokens)
        self.api_key = os.getenv(api_key_env, "")
        if not self.api_key:
            raise RuntimeError(f"Missing OpenAI-compatible API credential: {api_key_env}")
        self.chat = _ChatFacade(self)

    @measured('llm_complete')
    def _complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float = 0.3,
        _reserved_budget: tuple[int, float] | None = None,
        cancel_check: Callable[[], bool] | None = None,
        **kwargs: Any,
    ) -> Any:
        from ..egress_governance import assert_egress_allowed
        assert_egress_allowed(self.base_url, provider=self.provider, operation="llm")
        check_cancel = cancel_check or _cancel_check.get()
        if check_cancel is not None and check_cancel():
            raise StreamCancelled("查詢已取消")
        payload: dict[str, Any] = {
            **self.extra_payload,
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": kwargs.pop("max_tokens", self.max_tokens),
        }
        effort=_reasoning_effort.get()
        if effort and "reasoning_effort" not in payload and "reasoning_effort" not in kwargs and self.provider != "modaone":
            payload["reasoning_effort"] = effort
        payload.update(kwargs)
        payload["max_tokens"] = max(int(payload["max_tokens"]), self.max_tokens_floor)
        budget=_rag_budget.get()
        timeout=self.timeout
        if budget is not None:
            budget.check()
            if _reserved_budget is not None:
                payload['max_tokens'], remaining = _reserved_budget
                remaining = max(0.1, min(remaining, budget.model_deadline - budget.clock()))
            else:
                from ..knowledge_access import _context, consume_egress_verified
                ctx=_context.get()
                if ctx is not None and not consume_egress_verified(ctx):ctx.revalidate()
                payload['max_tokens'],remaining=budget.reserve(messages,payload['max_tokens'],self.max_tokens_floor)
            timeout=min(timeout,remaining)
        try:
            http_started=time.monotonic()
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data,dict):raise ValueError('invalid completion envelope')
            from ..query_metrics import record_model
            record_model(self.provider,model,data.get('model',model),data.get('usage'),(time.monotonic()-http_started)*1000)
            if check_cancel is not None and check_cancel():
                raise StreamCancelled("查詢已取消")
            if budget is not None:budget.check()
        except requests.RequestException as exc:
            logger.error(
                "OpenAI-compatible request failed: endpoint=%s status=%s error=%s",
                f"{self.base_url}/chat/completions",
                getattr(getattr(exc, "response", None), "status_code", None),
                type(exc).__name__,
            )
            raise RuntimeError("OpenAI-compatible LLM request failed") from exc
        except (TypeError, ValueError) as exc:
            logger.error("OpenAI-compatible response was invalid: %s", type(exc).__name__)
            raise RuntimeError("OpenAI-compatible LLM response was invalid") from exc

        try:
            message = data["choices"][0]["message"]
            content = message.get("content", "")
        except (KeyError, IndexError, TypeError) as exc:
            logger.error("OpenAI-compatible response schema was invalid")
            raise RuntimeError("OpenAI-compatible LLM response schema was invalid") from exc

        return SimpleNamespace(
            id=data.get("id"),
            model=data.get("model", model),
            choices=[SimpleNamespace(
                message=SimpleNamespace(content=content, tool_calls=message.get("tool_calls") or []),
                finish_reason=data["choices"][0].get("finish_reason"),
            )],
            usage=data.get("usage"),
        )

    @measured('llm_complete')
    def _complete_streaming(self, *, model: str, messages: list[dict[str, Any]], temperature: float = 0.3,
                            on_delta: Callable[[str], None], cancel_check: Callable[[], bool] | None = None, **kwargs: Any) -> Any:
        """Same result object as ``_complete`` (the whole message), but ``on_delta`` gets each piece of text as it arrives.

        Enforces the same RagBudget, ACL egress check, reasoning_effort, cancellation, and token usage accounting as ``_complete``.
        A stream that fails before the first chunk falls back to one ordinary request reusing the same budget reservation;
        a failure after text was delivered (or cancellation / ACL / budget failure) is raised without retry.
        """
        from ..egress_governance import assert_egress_allowed
        assert_egress_allowed(self.base_url, provider=self.provider, operation="llm")
        from ..knowledge_access import AccessDenied, _context, consume_egress_verified
        check_cancel = cancel_check or _cancel_check.get()
        if check_cancel is not None and check_cancel():
            raise StreamCancelled("查詢已取消")
        payload: dict[str, Any] = {**self.extra_payload, "model": model, "messages": messages, "temperature": temperature,
                                   "max_tokens": kwargs.pop("max_tokens", self.max_tokens), "stream": True}
        effort = _reasoning_effort.get()
        if effort and "reasoning_effort" not in payload and "reasoning_effort" not in kwargs and self.provider != "modaone":
            payload["reasoning_effort"] = effort
        payload.update(kwargs)
        payload.setdefault("stream_options", {"include_usage": True})
        payload["max_tokens"] = max(int(payload["max_tokens"]), self.max_tokens_floor)
        budget = _rag_budget.get()
        timeout = self.timeout
        reserved_budget: tuple[int, float] | None = None
        if budget is not None:
            budget.check()
            ctx = _context.get()
            if ctx is not None and not consume_egress_verified(ctx):
                ctx.revalidate()
            reserved_tokens, remaining = budget.reserve(messages, payload["max_tokens"], self.max_tokens_floor)
            payload["max_tokens"] = reserved_tokens
            reserved_budget = (reserved_tokens, remaining)
            timeout = min(timeout, remaining)
        content: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        finish, response_id, actual_model, usage, delivered = None, None, model, None, False
        first_token_ms: float | None = None
        http_started = time.monotonic()
        try:
            with requests.post(f"{self.base_url}/chat/completions", headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                               json=payload, timeout=timeout, stream=True) as response:
                response.raise_for_status()
                for raw in response.iter_lines():
                    if check_cancel is not None and check_cancel():
                        raise StreamCancelled("查詢已取消")
                    if budget is not None:
                        budget.check()
                    line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
                    if not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        break
                    chunk = json.loads(body)
                    response_id = response_id or chunk.get("id")
                    actual_model = chunk.get("model") or actual_model
                    if isinstance(chunk.get("usage"), dict):
                        usage = chunk["usage"]
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            if first_token_ms is None:
                                first_token_ms = (time.monotonic() - http_started) * 1000
                            content.append(delta["content"])
                            delivered = True
                            on_delta(delta["content"])
                        for part in delta.get("tool_calls") or []:
                            slot = calls.setdefault(int(part.get("index", 0)), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                            slot["id"] = part.get("id") or slot["id"]
                            fn = part.get("function") or {}
                            slot["function"]["name"] += fn.get("name") or ""
                            slot["function"]["arguments"] += fn.get("arguments") or ""
                        finish = choice.get("finish_reason") or finish
            from ..query_metrics import record_model
            record_model(self.provider, model, actual_model, usage, (time.monotonic() - http_started) * 1000,
                         first_token_ms=first_token_ms, streaming=True)
            if check_cancel is not None and check_cancel():
                raise StreamCancelled("查詢已取消")
            if budget is not None:
                budget.check()
        except (StreamCancelled, RagBudgetExceeded, AccessDenied):
            raise
        except (requests.RequestException, ValueError) as exc:
            if delivered:
                logger.error("OpenAI-compatible stream broke after text was delivered: %s", type(exc).__name__)
                raise StreamInterrupted("OpenAI-compatible LLM stream was interrupted") from exc
            logger.warning("OpenAI-compatible stream failed before any text (%s); retrying without streaming", type(exc).__name__)
            fallback_kwargs = {k: v for k, v in payload.items() if k not in ("model", "messages", "temperature", "stream", "stream_options")}
            return self._complete(model=model, messages=messages, temperature=temperature,
                                  _reserved_budget=reserved_budget, cancel_check=check_cancel, **fallback_kwargs)
        return SimpleNamespace(id=response_id, model=actual_model, choices=[SimpleNamespace(
            message=SimpleNamespace(content="".join(content), tool_calls=[calls[i] for i in sorted(calls)]), finish_reason=finish)], usage=usage)

    def generate(self, prompt: str, temperature: float = 0.3) -> str:
        return self.chat([{"role": "user", "content": prompt}], temperature=temperature)
