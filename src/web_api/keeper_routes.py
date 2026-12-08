"""The island keeper's guide endpoint: a question in, the zones (islands) it belongs to out. It points; it never answers what is inside a zone."""
from __future__ import annotations

import os
import re
import time
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..keeper import routing

router = APIRouter(prefix="/api/keeper", tags=["Island keeper"])

RATE_LIMIT, RATE_WINDOW = 20, 60.0          # questions per account per minute (per worker)
_recent: dict[str, deque] = defaultdict(deque)
MODEL_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+|[A-Za-z]{2,}\d[A-Za-z0-9]{2,}")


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
    """One short chat call through the model gateway the other assistants use; None when it is not configured (the keywords then answer)."""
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


def _entity_zones(question: str, documents: list[dict]) -> list[dict]:
    """Count only metadata already authorized by the source adapters."""
    tokens=[t.casefold() for t in MODEL_TOKEN.findall(question) if len(t)>=5][:3]
    counts={}
    for doc in documents:
        text=(str(doc.get('title') or '')+' '+str(doc.get('classification_values') or {})).casefold()
        if tokens and any(token in text for token in tokens):
            zone='csit' if doc['_zone_id']=='verification' else doc['_zone_id']
            counts[zone]=counts.get(zone,0)+1
    return [{'id':zone,'count':n} for zone,n in sorted(counts.items(),key=lambda kv:-kv[1])]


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
        from .knowledge_browse import _readable, _overview
        from ..knowledge_access import _context
        with _readable(identity,'all','',scoped_navigation=True) as (documents,status,_):
            stats={z['id']:{'week':z['week'],'todo':0} for z in _overview(documents,status)['zones']}
            def bounded(messages):
                context=_context.get()
                if context:context.revalidate()
                value=complete(messages)
                if context:context.revalidate()
                return value
            context=_context.get()
            allowed=set(context.permissions.zones) if context and context.permissions else None
            catalogue=[{**z,'simulated':False} for z in _zones() if allowed is None or z['id'] in allowed]
            if context and context.permissions and context.permissions.external:
                catalogue=[{**z,'summary':'僅查詢設備是否使用中及保管人，不提供內部設備文件。'} if z['id']=='equipment' else z for z in catalogue]
            out = routing.route(body.question, bounded if complete else None, catalogue, stats,
                                entity_zones=lambda q:_entity_zones(q,documents))
            # Navigation suggestions are not permission grants. Keep the
            # original classifier, then constrain links to currently readable
            # sources; the destination repeats its normal ACL checks.
            from ..csit_integration_v1.zones import PAGE_KEY
            readable = {PAGE_KEY.get(d['_zone_id'], d['_zone_id']) for d in documents}
            if allowed is not None:readable &= allowed
            if allowed is not None and 'equipment' in allowed:readable.add('equipment')
            permitted = [z for z in catalogue if z['id'] in readable]
            before = out.get('zones') or []
            out['zones'] = [z for z in before if z.get('id') in readable]
            out['all_zones'] = [z for z in out.get('all_zones', []) if z.get('id') in readable]
            out['authorized_zones'] = [z['id'] for z in permitted]
            if len(out['zones']) != len(before):
                out['clarify'] = '建議中有目前無法確認可讀來源的專區，請選擇可讀專區或確認來源權限。'
                out['answer'] = out['clarify']
                if not out['zones']:
                    out['all_zones'] = [{'id':z['id'], 'name':z['name'], 'url':z['url'], 'reason':z['summary']} for z in permitted]
        if isinstance(out, dict):
            out['source_note']='僅依目前可讀來源導覽；專區用途不代表文件存取權。'
            out['answer']=str(out.get('answer') or '')+'\n'+out['source_note']
            out["llm"] = {"profile": profile.id, "label": profile.label}
            if custom is not None and getattr(custom, "state", {}).get("failed"):
                out["llm"]["failed"] = True       # the chosen model did not answer; the page says so and suggests the automatic model
        return out

    from ..knowledge_access import AccessDenied
    try:return await run_in_threadpool(work)
    except AccessDenied as exc:raise HTTPException(403,str(exc)) from None
