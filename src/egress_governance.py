"""Unified zero-egress data governance for local-only confidential enterprise documents.

Principles:
- Policy-driven and generic: NEVER hardcodes specific product names or individual filenames.
- Primary trust signals: authoritative source_type, explicit egress policy, explicit source IDs,
  owning department, access scope, and sticky payload markers. Filename regexes are strictly an
  optional defense-in-depth layer, never the sole security criterion.
- ACL readable permission != external model egress authorization.
- Fail-Closed: unclear/missing policy on a configured policy host defaults to local_only;
  any attempt to call an external LLM/Vision endpoint while local_only scope is active raises
  EgressPolicyViolation BEFORE any outbound network request is issued.
- Zero external failover: if local DGX Ollama is unavailable under local_only scope, fail closed.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

logger = logging.getLogger("km.egress")

EGRESS_POLICY_VERSION = "km-egress-policy-1"
EGRESS_LOCAL_ONLY = "local_only"
EGRESS_CLOUD_ALLOWED = "cloud_allowed"

DEFAULT_LOCAL_OLLAMA_BASE = "http://host.docker.internal:11434"
DEFAULT_LOCAL_TEXT_MODEL = "qwen2.5:32b"
DEFAULT_LOCAL_VISION_MODEL = "gemma4:12b"

_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama", "km-ollama"})
_CONFIDENTIAL_MARKER_RE = re.compile(
    r"\bCONFIDENTIAL\b|PROPRIETARY\s+AND\s+CONFIDENTIAL|機密文件|內部機密|嚴禁外流",
    re.I,
)


class EgressPolicyViolation(RuntimeError):
    """Raised Fail-Closed when a local-only request attempts external network egress."""


_local_only_scope: ContextVar[dict[str, Any] | None] = ContextVar("km_local_only_egress_scope", default=None)
_policy_cache_lock = threading.Lock()
_policy_cache: tuple[str, float, dict[str, Any]] | None = None


def is_local_endpoint(url: str | None) -> bool:
    """Strictly verify that a model endpoint is a host-local / DGX-local Ollama service.

    Note: Sub2API (port 18080 on host.docker.internal) is an external-forwarding gateway
    and is NEVER treated as a local-only model endpoint.
    """
    if not url or not isinstance(url, str):
        return False
    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").strip().lower()
    if host not in _LOCAL_HOSTS:
        return False
    # Explicitly reject external-forwarding local proxy ports (e.g., Sub2API :18080)
    port = parsed.port
    blocked_ports = {int(p) for p in os.getenv("KM_EXTERNAL_GATEWAY_PORTS", "18080").split(",") if p.strip().isdigit()}
    if port in blocked_ports:
        return False
    return True


def assert_local_endpoint(url: str | None) -> str:
    if not is_local_endpoint(url):
        raise EgressPolicyViolation(f"KM_EXTERNAL_EGRESS_BLOCKED: endpoint is not an approved local-only service ({url!r})")
    return str(url).rstrip("/")


def is_local_only_scope() -> bool:
    return _local_only_scope.get() is not None


def current_egress_scope() -> dict[str, Any] | None:
    val = _local_only_scope.get()
    return dict(val) if isinstance(val, dict) else None


@contextmanager
def local_only_egress_scope(reason: str = "policy", *, sources: list[str] | None = None):
    """Hard execution fence: inside this scope NO external LLM/Vision endpoint may be called."""
    prev = _local_only_scope.get()
    merged_reasons = list((prev or {}).get("reasons") or [])
    if reason and reason not in merged_reasons:
        merged_reasons.append(reason)
    merged_sources = list(dict.fromkeys([*((prev or {}).get("sources") or []), *(sources or [])]))
    token = _local_only_scope.set({"egress_policy": EGRESS_LOCAL_ONLY, "reasons": merged_reasons, "sources": merged_sources})
    try:
        yield _local_only_scope.get()
    finally:
        _local_only_scope.reset(token)


def assert_egress_allowed(base_url: str | None, *, provider: str = "", operation: str = "llm") -> None:
    """Called at EVERY outbound LLM/Vision HTTP client boundary before sending any bytes."""
    if is_local_only_scope():
        if not is_local_endpoint(base_url):
            logger.error("egress_blocked operation=%s provider=%s scope=%s", operation, provider, current_egress_scope())
            raise EgressPolicyViolation("KM_EXTERNAL_EGRESS_BLOCKED")
    if operation == "vision":
        allow_ext = os.getenv("KM_STAGE3C_ALLOW_EXTERNAL_VISION", "0").strip().lower() in {"1", "true", "yes", "on"}
        if not allow_ext and not is_local_endpoint(base_url):
            raise EgressPolicyViolation("STAGE3C_EXTERNAL_VISION_NOT_AUTHORIZED")


def _default_policy() -> dict[str, Any]:
    return {
        "configured": False,
        "version": EGRESS_POLICY_VERSION,
        "default_egress": EGRESS_CLOUD_ALLOWED,
        "local_only_source_types": frozenset(),
        "local_only_document_ids": frozenset(),
        "local_only_departments": frozenset(),
        "local_only_access_scopes": frozenset(),
        "local_only_zones": frozenset(),
        "local_only_filename_patterns": (),
        "detect_confidential_marker": True,
        "local_text_base_url": os.getenv("KM_LOCAL_OLLAMA_BASE_URL", DEFAULT_LOCAL_OLLAMA_BASE).rstrip("/"),
        "local_text_model": os.getenv("KM_LOCAL_TEXT_MODEL", DEFAULT_LOCAL_TEXT_MODEL).strip() or DEFAULT_LOCAL_TEXT_MODEL,
        "local_vision_model": os.getenv("KM_LOCAL_VISION_MODEL", DEFAULT_LOCAL_VISION_MODEL).strip() or DEFAULT_LOCAL_VISION_MODEL,
    }


def load_egress_policy(*, force_reload: bool = False) -> dict[str, Any]:
    """Load read-only server-controlled egress policy from KM_LOCAL_ONLY_POLICY_FILE (or env)."""
    global _policy_cache
    path_str = (os.getenv("KM_LOCAL_ONLY_POLICY_FILE") or "").strip()
    if not path_str:
        base = _default_policy()
        env_types = {x.strip() for x in os.getenv("KM_LOCAL_ONLY_SOURCE_TYPES", "").split(",") if x.strip()}
        env_ids = {x.strip().lower() for x in os.getenv("KM_LOCAL_ONLY_DOCUMENT_IDS", "").split(",") if x.strip()}
        if env_types or env_ids:
            base["configured"] = True
            base["local_only_source_types"] = frozenset(env_types)
            base["local_only_document_ids"] = frozenset(env_ids)
        return base

    path = Path(path_str)
    if not path.is_file():
        # Configured policy file missing -> Fail-Closed!
        logger.error("Configured KM_LOCAL_ONLY_POLICY_FILE missing: %s -> Fail-Closed local_only", path_str)
        fail_closed = _default_policy()
        fail_closed["configured"] = True
        fail_closed["default_egress"] = EGRESS_LOCAL_ONLY
        fail_closed["policy_error"] = "POLICY_FILE_MISSING"
        return fail_closed

    mtime = path.stat().st_mtime
    with _policy_cache_lock:
        if not force_reload and _policy_cache and _policy_cache[0] == path_str and _policy_cache[1] == mtime:
            return _policy_cache[2]

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("policy must be JSON object")
        default_egress = str(raw.get("default_egress") or EGRESS_CLOUD_ALLOWED).strip().lower()
        if default_egress not in {EGRESS_LOCAL_ONLY, EGRESS_CLOUD_ALLOWED}:
            default_egress = EGRESS_LOCAL_ONLY  # Fail-Closed on invalid value
        compiled_pats = tuple(
            re.compile(pat, re.I) for pat in (raw.get("local_only_filename_patterns") or []) if isinstance(pat, str) and pat.strip()
        )
        local_base = str(raw.get("local_text_base_url") or os.getenv("KM_LOCAL_OLLAMA_BASE_URL") or DEFAULT_LOCAL_OLLAMA_BASE).rstrip("/")
        assert_local_endpoint(local_base)
        pol = {
            "configured": True,
            "version": str(raw.get("version") or EGRESS_POLICY_VERSION),
            "default_egress": default_egress,
            "local_only_source_types": frozenset(str(x).strip() for x in (raw.get("local_only_source_types") or []) if str(x).strip()),
            "local_only_document_ids": frozenset(str(x).strip().lower() for x in (raw.get("local_only_document_ids") or []) if str(x).strip()),
            "local_only_departments": frozenset(str(x).strip().lower() for x in (raw.get("local_only_departments") or []) if str(x).strip()),
            "local_only_access_scopes": frozenset(str(x).strip() for x in (raw.get("local_only_access_scopes") or []) if str(x).strip()),
            "local_only_zones": frozenset(str(x).strip().lower() for x in (raw.get("local_only_zones") or []) if str(x).strip()),
            "local_only_filename_patterns": compiled_pats,
            "detect_confidential_marker": bool(raw.get("detect_confidential_marker", True)),
            "local_text_base_url": local_base,
            "local_text_model": str(raw.get("local_text_model") or os.getenv("KM_LOCAL_TEXT_MODEL") or DEFAULT_LOCAL_TEXT_MODEL).strip(),
            "local_vision_model": str(raw.get("local_vision_model") or os.getenv("KM_LOCAL_VISION_MODEL") or DEFAULT_LOCAL_VISION_MODEL).strip(),
        }
    except Exception as exc:  # noqa: BLE001 - corrupt policy must fail closed
        logger.error("Failed to parse KM_LOCAL_ONLY_POLICY_FILE (%s) -> Fail-Closed local_only", type(exc).__name__)
        pol = _default_policy()
        pol["configured"] = True
        pol["default_egress"] = EGRESS_LOCAL_ONLY
        pol["policy_error"] = "POLICY_PARSE_ERROR"

    with _policy_cache_lock:
        _policy_cache = (path_str, mtime, pol)
    return pol


def classify_source_egress(
    *,
    source_type: str | None = None,
    document_id: str | None = None,
    access_scope: str | None = None,
    owning_department: str | None = None,
    filename: str | None = None,
    content_sample: str | None = None,
    existing_local_only: bool | None = None,
    existing_egress_policy: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Determine authoritative egress classification; sticky & Fail-Closed."""
    pol = policy or load_egress_policy()
    reasons: list[str] = []

    # 1. Sticky existing marker can NEVER be downgraded across recompilation/revisions/cache
    if existing_local_only is True or str(existing_egress_policy or "").strip().lower() == EGRESS_LOCAL_ONLY:
        reasons.append("sticky_existing_marker")

    # 2. Policy error / fail-closed default
    if pol.get("policy_error"):
        reasons.append("policy_error_fail_closed:" + str(pol["policy_error"]))
    if pol.get("default_egress") == EGRESS_LOCAL_ONLY:
        reasons.append("policy_default_local_only")

    # 3. Missing/unknown source_type when policy is configured -> Fail-Closed
    stype = str(source_type or "").strip()
    if pol.get("configured") and not stype:
        reasons.append("missing_source_type_fail_closed")
    if stype and stype in pol["local_only_source_types"]:
        reasons.append(f"source_type:{stype}")

    # 4. Explicit authoritative source ID
    did = str(document_id or "").strip().lower()
    if did and did in pol["local_only_document_ids"]:
        reasons.append(f"document_id:{did}")

    # 5. Authoritative department / access scope
    dept = str(owning_department or "").strip().lower()
    if dept and dept in pol["local_only_departments"]:
        reasons.append(f"department:{dept}")
    scope = str(access_scope or "").strip()
    if scope and scope in pol["local_only_access_scopes"]:
        reasons.append(f"access_scope:{scope}")

    # 6. Defense-in-depth extra guards (explicit confidentiality notice or optional filename pattern)
    if pol.get("detect_confidential_marker") and content_sample and _CONFIDENTIAL_MARKER_RE.search(content_sample[:8000]):
        reasons.append("confidential_content_marker")
    fname = str(filename or "").strip()
    if fname and any(rx.search(fname) for rx in pol["local_only_filename_patterns"]):
        reasons.append("filename_pattern_extra_guard")

    local_only = bool(reasons)
    return {
        "egress_policy": EGRESS_LOCAL_ONLY if local_only else EGRESS_CLOUD_ALLOWED,
        "local_only": local_only,
        "reasons": reasons,
        "policy_version": pol["version"],
    }


def egress_metadata_fields(decision: dict[str, Any]) -> dict[str, Any]:
    """Canonical sticky metadata fields stamped across Storage, Qdrant, Neo4j, and TaskStore."""
    return {
        "egress_policy": decision.get("egress_policy", EGRESS_LOCAL_ONLY),
        "local_only": bool(decision.get("local_only", True)),
        "egress_policy_version": decision.get("policy_version", EGRESS_POLICY_VERSION),
    }


def record_is_local_only(record: dict[str, Any] | None, *, policy: dict[str, Any] | None = None) -> bool:
    """Inspect a passage, catalog doc, graph item, or saved result for local-only protection."""
    if not isinstance(record, dict):
        return False
    if record.get("local_only") is True or str(record.get("egress_policy") or "").strip().lower() == EGRESS_LOCAL_ONLY:
        return True
    pol = policy or load_egress_policy()
    if not pol.get("configured"):
        return False
    ref = record.get("source_reference") if isinstance(record.get("source_reference"), dict) else {}
    stype = ref.get("source_type") or record.get("source_type") or record.get("document_type")
    did = ref.get("document_id") or record.get("document_id") or record.get("document_file_id")
    fname = record.get("original_file_name") or record.get("source") or record.get("title")
    dec = classify_source_egress(
        source_type=stype,
        document_id=did,
        filename=fname,
        content_sample=str(record.get("content") or "")[:2000],
        existing_local_only=record.get("local_only"),
        existing_egress_policy=record.get("egress_policy"),
        policy=pol,
    )
    return bool(dec["local_only"])


def conversation_taint_key(conversation_id: str | None) -> str | None:
    cid = str(conversation_id or "").strip()
    return f"zonepages:egress:local_only:{cid}" if cid else None


def is_conversation_tainted(redis_client, conversation_id: str | None) -> bool:
    key = conversation_taint_key(conversation_id)
    if not key or redis_client is None:
        return False
    try:
        return bool(redis_client.get(key))
    except Exception:  # noqa: BLE001 - fail closed if policy is active and taint store unavailable
        return bool(load_egress_policy().get("configured"))


def mark_conversation_tainted(redis_client, conversation_id: str | None, reason: str = "local_only_source", *, ttl: int = 86400) -> None:
    key = conversation_taint_key(conversation_id)
    if not key or redis_client is None:
        return
    try:
        redis_client.setex(key, ttl, json.dumps({"egress_policy": EGRESS_LOCAL_ONLY, "reason": reason, "marked_at": time.time()}))
    except Exception:  # noqa: BLE001
        logger.warning("failed to persist local-only conversation taint key=%s", key)


def requires_pre_retrieval_local_scope(
    *,
    question: str,
    zone_names: list[str],
    zone_id: str | None = None,
    catalog=None,
    history: list[dict[str, Any]] | None = None,
    previous: dict[str, Any] | None = None,
    conversation_tainted: bool = False,
    file_records: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
) -> tuple[bool, list[str]]:
    """Server-controlled pre-retrieval decision BEFORE any planner/ReportStats/LLM call.

    Guarantees:
    - Sticky conversation inheritance across zones and keyword deletions.
    - If policy fails or is default_local_only -> local_only.
    - If zone/attachments/history/protected catalog docs could be touched -> local_only BEFORE any model call.
    - Untainted pure general-knowledge or cloud-only synthetic turns keep existing cloud path untouched.
    """
    pol = policy or load_egress_policy()
    reasons: list[str] = []

    if pol.get("policy_error"):
        reasons.append("policy_error_fail_closed")
    if pol.get("default_egress") == EGRESS_LOCAL_ONLY:
        reasons.append("policy_default_local_only")
    if conversation_tainted:
        reasons.append("sticky_conversation_tainted")
    if previous and record_is_local_only(previous, policy=pol):
        reasons.append("previous_turn_local_only")
    if any(record_is_local_only(h, policy=pol) for h in (history or ())):
        reasons.append("history_turn_local_only")
    if zone_id and zone_id.lower() in pol["local_only_zones"]:
        reasons.append(f"zone_local_only:{zone_id}")
    if pol.get("configured") and file_records:
        reasons.append("user_file_local_only")

    if reasons:
        return True, reasons

    if not pol.get("configured"):
        return False, []

    # Check if the question explicitly mentions a confidential filename pattern or an authorized local-only document in scope
    q = (question or "").strip()
    if q and any(rx.search(q) for rx in pol["local_only_filename_patterns"]):
        return True, ["question_matches_protected_pattern"]

    # Pure untainted general-knowledge queries never touch catalog documents; check BEFORE
    # catalog.documents() so access.dependencies remains empty for pure general-knowledge Streaming.
    if q:
        from .zone_pages.planning import query_plan
        pre_plan = query_plan(q, numeric_available=False, complete=None, current_zone=zone_id)
        if pre_plan.get("general_only"):
            return False, []

    # Check authorized catalog metadata in this zone (zero LLM calls, zero content egress)
    if catalog is not None and callable(getattr(catalog, "documents", None)):
        try:
            docs = catalog.documents(zone_names)
        except Exception:  # noqa: BLE001
            # Cannot verify safe scope -> Fail-Closed to local-only when policy is configured
            return True, ["catalog_scope_unverifiable_fail_closed"]
        local_docs = [d for d in (docs or ()) if record_is_local_only(d, policy=pol)]
        if local_docs:
            return True, [f"zone_contains_local_only_docs:{len(local_docs)}"]

    return False, []


def local_ollama_complete(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    base_url: str | None = None,
    temperature: float = 0.1,
    timeout: float | None = None,
    keep_alive: str | int | None = None,
    json_mode: bool = False,
    max_tokens: int | None = None,
    policy: dict[str, Any] | None = None,
) -> str:
    """Strict host-local Ollama chat completion. ZERO external calls, ZERO external failover."""
    import urllib.request
    from contextlib import nullcontext
    try:
        from .knowledge_access import current_access, _context
    except ImportError:
        current_access = None  # type: ignore[assignment]
        _context = None  # type: ignore[assignment]
    try:
        from .query_metrics import record_model, stage
    except ImportError:
        record_model = None  # type: ignore[assignment]
        stage = lambda _name: nullcontext()  # type: ignore[assignment]
    try:
        from .web_api.openai_compatible_client import _rag_budget, _cancel_check, StreamCancelled
    except ImportError:
        _rag_budget = None  # type: ignore[assignment]
        _cancel_check = None  # type: ignore[assignment]
        class StreamCancelled(RuntimeError):  # type: ignore[no-redef]
            pass

    pol = policy or load_egress_policy()
    endpoint = assert_local_endpoint(base_url or pol["local_text_base_url"])
    chosen_model = (model or pol["local_text_model"] or DEFAULT_LOCAL_TEXT_MODEL).strip()

    cancel = _cancel_check.get() if _cancel_check is not None else None
    if cancel and cancel():
        raise StreamCancelled("查詢已取消")

    budget = _rag_budget.get() if _rag_budget is not None else None
    env_max = int(os.getenv("KM_LOCAL_TEXT_MAX_TOKENS", "960"))
    chosen_max = min(int(max_tokens), env_max) if max_tokens is not None else env_max
    req_timeout = float(timeout or os.getenv("KM_LOCAL_TEXT_TIMEOUT", "180"))
    if budget is not None:
        chosen_max, remaining = budget.reserve(messages, chosen_max, 256)
        chosen_max = min(chosen_max, max(384, int(remaining * 10)))
        req_timeout = min(req_timeout, max(1.0, remaining))

    ctx = _context.get() if _context is not None else None
    if ctx is not None and current_access is not None:
        current_access().revalidate()

    chosen_keep_alive = os.getenv("KM_LOCAL_TEXT_KEEP_ALIVE", "10m") if keep_alive is None else keep_alive
    payload: dict[str, Any] = {
        "model": chosen_model,
        "messages": messages,
        "stream": False,
        "keep_alive": chosen_keep_alive,
        "options": {
            "temperature": float(temperature),
            "num_predict": int(chosen_max),
            "num_ctx": int(os.getenv("KM_LOCAL_TEXT_NUM_CTX", "8192")),
        },
    }
    if json_mode:
        payload["format"] = "json"
    if chosen_model.lower().startswith("gemma4"):
        payload["think"] = False

    started = time.monotonic()
    req = urllib.request.Request(
        f"{endpoint}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with stage("llm_complete"):
            with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - NEVER failover to external!
        raise RuntimeError(f"KM_LOCAL_MODEL_UNAVAILABLE: {type(exc).__name__}") from exc

    elapsed_ms = round((time.monotonic() - started) * 1000, 2)
    text = str((data.get("message") or {}).get("content") or "")
    usage = {
        "prompt_tokens": int(data.get("prompt_eval_count") or 0),
        "completion_tokens": int(data.get("eval_count") or 0),
        "total_tokens": int(data.get("prompt_eval_count") or 0) + int(data.get("eval_count") or 0),
    }
    if record_model is not None:
        record_model("ollama_local", chosen_model, chosen_model, usage, elapsed_ms)
    if ctx is not None and current_access is not None:
        current_access().revalidate()
    return text


def local_ollama_vision(
    png_bytes: bytes,
    prompt: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float = 90.0,
    keep_alive: int = 0,
    policy: dict[str, Any] | None = None,
) -> str:
    """Strict host-local Ollama Vision (default gemma4:12b, think=false, keep_alive=0). Zero egress."""
    import urllib.request

    pol = policy or load_egress_policy()
    endpoint = assert_local_endpoint(base_url or pol["local_text_base_url"])
    chosen_model = (model or pol["local_vision_model"] or DEFAULT_LOCAL_VISION_MODEL).strip()
    payload: dict[str, Any] = {
        "model": chosen_model,
        "stream": False,
        "keep_alive": keep_alive,
        "options": {"temperature": 0, "num_predict": 512, "num_ctx": int(os.getenv("KM_LOCAL_VISION_NUM_CTX", "4096"))},
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [base64.b64encode(png_bytes).decode("ascii")],
            }
        ],
    }
    if chosen_model.lower().startswith("gemma4"):
        payload["think"] = False

    req = urllib.request.Request(
        f"{endpoint}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str((data.get("message") or {}).get("content") or "")
