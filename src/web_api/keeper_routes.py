"""The island keeper's guide endpoint: a question in, the zones (islands) it belongs to out. It points; it never answers what is inside a zone."""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..keeper import routing

router = APIRouter(prefix="/api/keeper", tags=["Island keeper"])

RATE_LIMIT, RATE_WINDOW = 20, 60.0          # questions per account per minute (per worker)
_recent: dict[str, deque] = defaultdict(deque)



class RouteBody(BaseModel):
    question: str = Field(min_length=1, max_length=routing.MAX_QUESTION * 2)
    llm: str | None = Field(default=None, max_length=64)      # LLM profile id (llm_profiles); empty = the default model
    stats: dict | None = None               # {zone id: {week, todo}} as the home page shows them; only used to order the "what is new" pointers


def _identity(request: Request) -> dict:
    identity = getattr(request.state, "km_identity", None)
    if not identity:
        raise HTTPException(status_code=401, detail="KM login required")
    return identity


def _allow(account: str) -> bool:
    now, queue = time.monotonic(), _recent[account]
    while queue and now - queue[0] > RATE_WINDOW:
        queue.popleft()
    if len(queue) >= RATE_LIMIT:
        return False
    queue.append(now)
    return True


@lru_cache(maxsize=1)
def _zones() -> list[dict]:
    return routing.load_catalogue()


def _llm_complete():
    """One short chat call through the model gateway the other assistants use; None when it is not configured (operation-aware fallback)."""
    from .openai_compatible_client import OpenAICompatibleClient
    env = os.environ.get
    model, base_url = env("KM_LLM_PRIMARY_MODEL"), env("KM_LLM_PRIMARY_BASE_URL")
    if not model or not base_url:
        return None
    client = OpenAICompatibleClient(model=model, base_url=base_url, timeout=float(env("KM_KEEPER_LLM_TIMEOUT") or 25), max_tokens=500,
                                    api_key_env=env("KM_LLM_PRIMARY_API_KEY_ENV") or "SUB2API_API_KEY")
    from .llm_failover import with_backup
    client = with_backup(client)
    return lambda messages: client.chat(messages, temperature=0.1)


@router.post("/route")
async def keeper_route(body: RouteBody, request: Request):
    identity = _identity(request)
    if not _allow(str(identity.get("sub") or "anonymous")):
        raise HTTPException(status_code=429, detail="問得太快了，請稍等一下再問")
    from . import llm_profiles
    try:
        custom, profile = llm_profiles.get_registry().complete_for(body.llm, "hub", "keeper", owner=str(identity.get("sub") or "anonymous"))
    except llm_profiles.ProfileError as exc:
        raise llm_profiles.http_error(exc) from exc

    def work():
        if custom is not None:
            complete = custom
        else:
            try:
                complete = _llm_complete()
            except Exception:  # noqa: BLE001 - not configured: keywords only
                complete = None
        from ..knowledge_access import _context, source_context, knowledge_scope, AccessDenied
        context = _context.get() or source_context(identity)
        if context.permissions is None:
            raise AccessDenied('KM_ZONE_POLICY_REQUIRED')
        with knowledge_scope(context):
            context.revalidate()
            def bounded(messages):
                context.revalidate()
                value = complete(messages)
                context.revalidate()
                return value
            out = routing.route(body.question, bounded if complete else None, _zones(),
                                allowed_zone_ids=context.permissions.zones,
                                external=context.permissions.external)
            context.revalidate()
            # Only enums and zone IDs are audited, never questions, identities or model text.
            import logging
            from uuid import uuid4
            out['decision_id'] = uuid4().hex
            logging.getLogger(__name__).info('keeper_decision %s %s', out['decision_id'], out['decision_trace'])
        if isinstance(out, dict):
            out['source_note']='依專區使用權限導覽；目的專區仍會驗證文件與業務資料 ACL。'
            out['answer']=str(out.get('answer') or '')+'\n'+out['source_note']
            out["llm"] = {"profile": profile.id, "label": profile.label}
            if custom is not None and getattr(custom, "state", {}).get("failed"):
                out["llm"]["failed"] = True       # the chosen model did not answer; the page says so and suggests the automatic model
        return out

    from ..knowledge_access import AccessDenied
    try:return await run_in_threadpool(work)
    except AccessDenied as exc:raise HTTPException(403,str(exc)) from None
