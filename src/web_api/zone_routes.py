"""Knowledge zone pages (all zones except WiFi) on real data: the documents CSIT delivered, grouped by the zone KM decided for them.

The pages were written against the WiFi zone's /api/wifi8/* contract; these routes answer the same calls under /api/zones/{zone}/ from the
vector collections (see zone_pages/). Attached files, feedback and progress events reuse the WiFi zone's own helpers.
"""
from __future__ import annotations

import logging
import json
import threading
import uuid
import time
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..knowledge_access import AccessDenied
from ..csit_integration_v1.zones import PAGE_KEY, UNCLASSIFIED, ZONE_BY_ID, search_names
from ..wifi8 import feedback, progress, userfiles
from ..zone_pages import views
from ..zone_pages.agent import TaskStore, ZoneAgent, continues_question
from ..zone_pages.catalog import ZoneCatalog
from ..zone_pages.digest import DigestService
from ..zone_pages.stats import ReportStats
from ..query_metrics import snapshot
from .knowledge_boundary import source_authorization

logger = logging.getLogger("km.zones")
router = APIRouter(prefix="/api/zones/{zone}", tags=["Knowledge zones"], dependencies=[Depends(source_authorization, scope="function")])
PAGES = {PAGE_KEY.get(z, z): z for z in ZONE_BY_ID}      # page id -> zone id (the page "csit" is 產品驗證專區)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="zone-agent")
_PROGRESS_LABELS=frozenset({'搜尋專區文件','查詢來源授權的知識圖譜','讀取你上傳的檔案','查詢測試數據','讀取引用段落','檢查回答依據','確認要查的內容','辨識問題','查詢資料','分析','AI 分析','驗證引用與數值','修訂引用與驗證','生成一般技術回答'})


def _safe_progress(events):
    return [{'type':'tool','label':e['label'] if e['label'] in _PROGRESS_LABELS else '查詢資料'}
            for e in events if e.get('type')=='tool' and (e.get('label') in _PROGRESS_LABELS or e.get('label','').startswith('規劃查詢：'))]


def _safe_pending_events(redis, task_id, events):
    # Pending enterprise answers never emit text deltas before full ACL & citation verification.
    # Only tasks explicitly server-tagged as pure general knowledge (zero enterprise evidence/history)
    # may stream sanitized delta/reset events while pending.
    if progress.stream_mode(redis, task_id) != 'pure_general_knowledge':
        return _safe_progress(events)
    out=[]
    for e in events:
        etype=e.get('type')
        if etype=='tool' and (e.get('label') in _PROGRESS_LABELS or e.get('label','').startswith('規劃查詢：')):
            out.append({'type':'tool','label':e['label'] if e['label'] in _PROGRESS_LABELS else '查詢資料'})
        elif etype=='delta' and isinstance(e.get('text'),str):
            out.append({'type':'delta','text':e['text']})
        elif etype=='reset':
            out.append({'type':'reset'})
    return out


def _zone(zone: str) -> tuple[str, str, list[str]]:
    """(zone id, label, topic_zone values). 產品驗證專區 also lists what KM could not place yet, next to its own documents."""
    import os
    from ..knowledge_access import _context
    context=_context.get()
    if context is not None and context.permissions is not None:context.permissions.zone(zone)
    if zone == 'hub':
        names = list(dict.fromkeys(n for z in ZONE_BY_ID for n in search_names(z)))
        return 'hub', '全專區知識', names + [UNCLASSIFIED[1]]
    zone_id = "wifi" if zone=="wifi" and os.getenv("KM_ENV")=="dev_isolated" else PAGES.get(zone)
    if zone_id is None:
        raise HTTPException(status_code=404, detail="no such zone")
    names = search_names(zone_id)
    return zone_id, ZONE_BY_ID[zone_id], names + ([UNCLASSIFIED[1]] if zone_id == "verification" else [])


def _identity(request: Request) -> dict:
    identity = getattr(request.state, "km_identity", None)
    if not identity:
        raise HTTPException(status_code=401, detail="KM login required")
    return identity


def _owner(identity: dict) -> dict:
    return {"user_id": identity["sub"], "instance_id": identity.get("instance_id")}


@lru_cache(maxsize=1)
def _catalog() -> ZoneCatalog:
    # Retrieval must not create an old/default collection or download a model.
    import os
    from qdrant_client import QdrantClient
    from ..collection_registry import CollectionRegistry
    registry = CollectionRegistry.from_environment()
    # Existing internal DA40/TEST stores do not use an API key. Preserve their
    # configured authentication; isolated deployments still require their key.
    key = os.environ["QDRANT_API_KEY"] if os.getenv("KM_ENV") == "dev_isolated" else os.getenv("QDRANT_API_KEY")
    client = QdrantClient(url=os.environ["QDRANT_URL"], api_key=key, timeout=10)
    def encode(texts):
        from ..query_metrics import stage
        with stage('embedding'):return _embedding_model().encode(texts)
    return ZoneCatalog(client, encode, sources=registry.sources())


@lru_cache(maxsize=1)
def _embedding_model():
    import os
    from pathlib import Path
    model = os.environ.get("KM_CSIT_EMBEDDING_MODEL", "")
    if not Path(model).is_absolute() or not Path(model).is_dir():
        raise HTTPException(status_code=503, detail="核准的離線模型無法使用")
    from sentence_transformers import SentenceTransformer
    from ..query_metrics import stage
    with stage('embedding_load'):return SentenceTransformer(model, device="cpu", local_files_only=True)


def _redis():
    from . import tasks
    return tasks.get_redis_client()


def _complete():
    """The model that writes answers and digest highlights; None when no model is configured."""
    import os
    if os.getenv("KM_ENV")=="dev_isolated":
        return _dev_complete()
    from .legacy_routes import _llm_complete
    try:
        return _llm_complete()
    except HTTPException:
        return None


@lru_cache(maxsize=1)
def _dev_complete():
    import json,os
    from integration_worker import bounded_complete,validate_environment
    from km_dev_integration.doclib_llm import complete
    from ..knowledge_access import current_access
    validate_environment(os.environ)
    limited=bounded_complete(complete,os.environ)
    def call(messages):
        current_access().revalidate()
        value=limited(json.dumps(messages,ensure_ascii=False))
        current_access().revalidate()
        return value
    return call


def _stats(complete) -> ReportStats:
    """Test-report numbers for the answers: a read-only, time-limited connection per question to the database the CSIT reports were written to."""
    import os
    from contextlib import contextmanager
    from types import SimpleNamespace

    @contextmanager
    def source():
        import psycopg
        from ..report_numeric import stats as report_stats
        with psycopg.connect(os.environ["TIMESCALEDB_URL"], options="-c default_transaction_read_only=on -c statement_timeout=8000", connect_timeout=5) as conn:
            yield SimpleNamespace(catalog=lambda: report_stats.catalog(conn), stats=lambda **p: report_stats.measurement_stats(conn, **p))
    return ReportStats(complete, source)


def _timescale_trends(question: str) -> dict:
    """Read-only, strictly parameterized, ACL-scoped TimescaleDB engineering trends for Stage 3D."""
    import os
    url = os.environ.get("TIMESCALEDB_URL")
    if not url:
        return {"status": "unavailable", "rows": []}
    from ..zone_pages.stage3d import query_timescale_engineering_trends

    @contextmanager
    def connect():
        import psycopg
        with psycopg.connect(url, options="-c default_transaction_read_only=on -c statement_timeout=8000", connect_timeout=5) as conn:
            yield conn

    return query_timescale_engineering_trends(connect, question)


def _digest() -> DigestService:
    # Cached generated highlights lack a complete source dependency manifest.
    return DigestService(None)


@router.get("/overview")
async def zone_overview(zone: str, request: Request):
    _identity(request)
    _, label, names = _zone(zone)
    docs = await run_in_threadpool(lambda: _catalog().documents(names))
    return views.overview(docs, label)


@router.get("/documents")
async def zone_documents(zone: str, request: Request, query: str = "", publisher: str | None = None, document_role: str | None = None, include_history: str = "",
                         page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    _identity(request)
    _, _, names = _zone(zone)
    docs = await run_in_threadpool(lambda: _catalog().documents(names))
    return views.list_documents(docs, query=query, publisher=publisher, role=document_role, history=include_history in ("on", "true", "1"), page=page, size=page_size)


def _doc(zone_names: list[str], revision_id: str) -> dict:
    doc = _catalog().document(zone_names, revision_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="document not found")
    return doc


_VIEWER_ASSET_LINE_RE = __import__('re').compile(
    r'(?im)^\s*(?:[-*+]\s*)?(?:頁面快照引用|圖片\s*\d+|內嵌圖片)\s*[:：]\s*(?:asset://\S+)?\s*$'
)
_VIEWER_ORPHAN_ASSET_FRAG_RE = __import__('re').compile(
    r'(?im)^\s*(?:[-*+]\s*)?[0-9a-z_-]{3,}/(?:pages/page-\d+\.[a-z0-9]+|embedded/page-\d+/[^\s]+)\s*$'
)
_VIEWER_ASSET_URI_RE = __import__('re').compile(r'asset://[^\s\)\]\'"]+')
_VIEWER_VISION_HDR_RE = __import__('re').compile(
    r'(?m)^(?:#{1,4}\s*PDF\s*第\s*\d+\s*頁圖片[^\n]*\n)?【(?:Vision\s*視覺描述|OCR\s*候選)[^\n]*】'
)


def _sanitize_viewer_text(text: str) -> str:
    """Remove internal asset:// storage URIs, split path fragments, and boilerplate headers before returning viewer text."""
    import re as _re
    if not text:
        return ""
    lines = []
    for ln in str(text).splitlines():
        if _VIEWER_ASSET_LINE_RE.match(ln) or _VIEWER_ORPHAN_ASSET_FRAG_RE.match(ln):
            continue
        cleaned = _VIEWER_ASSET_URI_RE.sub("", ln).rstrip()
        if cleaned.strip() in {"- 內嵌圖片：", "- 內嵌圖片:", "內嵌圖片：", "內嵌圖片:"}:
            continue
        lines.append(cleaned)
    return _re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def _slice_chunk_to_page(content: str, page: int) -> tuple[str, bool]:
    """Extract only the slice belonging to `page` when a multi-page chunk carries explicit page markers.

    Returns (sliced_text, was_sliced). Never invents content; falls back to full content if no delimiter exists.
    """
    import re as _re
    if not content:
        return "", False
    # Split on explicit PDF page headings (`## PDF 頁面 N`, `### PDF 第 N 頁...`)
    hdr_re = _re.compile(r'(?m)^(?=#{2,4}\s*PDF\s*(?:頁面|第)\s*(\d{1,4})(?:\s*頁)?)')
    positions = [(m.start(), int(m.group(1))) for m in hdr_re.finditer(content)]
    if positions:
        segments = []
        # Leading text before first heading belongs to the previous page if an explicit `Page : X / Y` footer exists
        if positions[0][0] > 0:
            lead = content[:positions[0][0]]
            m_lead_pg = _re.search(r'(?i)\bPage\s*[:：]\s*(\d{1,4})\s*/\s*\d+', lead)
            if m_lead_pg and int(m_lead_pg.group(1)) == page:
                segments.append(lead.strip())
        for idx, (pos, pg_num) in enumerate(positions):
            end = positions[idx + 1][0] if idx + 1 < len(positions) else len(content)
            if pg_num == page:
                segments.append(content[pos:end].strip())
        return ("\n\n".join(s for s in segments if s).strip(), True)
    # Fallback: split on explicit `Page : N / M` footers when multiple distinct page footers exist in one chunk
    footer_re = _re.compile(r'(?i)\bPage\s*[:：]\s*(\d{1,4})\s*/\s*\d+')
    footers = list(footer_re.finditer(content))
    distinct_pgs = {int(m.group(1)) for m in footers}
    if len(distinct_pgs) >= 2:
        segments = []
        prev_end = 0
        for m in footers:
            if int(m.group(1)) == page:
                segments.append(content[prev_end:m.end()].strip())
            prev_end = m.end()
        return ("\n\n".join(s for s in segments if s).strip(), True)
    return content, False


def _split_raw_and_ai_visual(text: str) -> tuple[str, list[str]]:
    """Separate raw document/OCR text from AI Vision description blocks so viewer renders them distinctly."""
    import re as _re
    if not text:
        return "", []
    # Match Vision blocks starting at optional `### PDF 第 N 頁圖片...` + `【Vision 視覺描述...】` up to next `##` heading or EOF
    vis_re = _re.compile(
        r'(?ms)(?:^#{2,4}\s*PDF\s*第\s*\d+\s*頁圖片[^\n]*\n)?^【Vision\s*視覺描述[^\n]*】.*?(?=^#{2,4}\s|\Z)'
    )
    ai_blocks: list[str] = []
    raw_parts: list[str] = []
    cursor = 0
    for m in vis_re.finditer(text):
        if m.start() > cursor:
            raw_parts.append(text[cursor:m.start()].strip())
        blk = m.group(0).strip()
        if blk:
            ai_blocks.append(blk)
        cursor = m.end()
    if cursor < len(text):
        raw_parts.append(text[cursor:].strip())
    raw_text = _re.sub(r'\n{3,}', '\n\n', '\n\n'.join(p for p in raw_parts if p)).strip()
    return raw_text, ai_blocks


def _chunk_pages_list(row: dict) -> list[int]:
    import re as _re
    pages: list[int] = []
    loc = row.get("location") or {}
    if isinstance(loc, dict):
        if isinstance(loc.get("page"), int):
            pages.append(loc["page"])
        if isinstance(loc.get("pages"), list):
            for pg in loc["pages"]:
                if isinstance(pg, int) and pg not in pages:
                    pages.append(pg)
    if not pages:
        lbl = str(row.get("location_label") or "")
        if "頁" in lbl:
            for n in _re.findall(r"\d+", lbl):
                pg = int(n)
                if pg not in pages:
                    pages.append(pg)
    return pages


def _format_viewer_chunk(row: dict, *, target_page: int | None = None) -> dict | None:
    """Format a chunk for the original document viewer: strip asset:// URIs, slice multi-page chunks, separate AI Vision."""
    import re as _re
    raw_content = str(row.get("content") or "")
    pages = _chunk_pages_list(row)
    was_sliced = False
    text = raw_content
    if target_page is not None and (len(pages) > 1 or not pages):
        sliced, was_sliced = _slice_chunk_to_page(raw_content, target_page)
        if was_sliced:
            text = sliced
    text = _sanitize_viewer_text(text)
    if target_page is not None:
        # Drop empty/heading-only shells left after removing asset:// URIs and other pages
        meaningful = _re.sub(r'(?im)^#{1,4}\s*PDF\s*(?:頁面|第)\s*\d+(?:\s*頁)?\s*$|\bPage\s*[:：]\s*\d+\s*/\s*\d+', '', text).strip()
        if not meaningful:
            return None
    raw_text, ai_vis = _split_raw_and_ai_visual(text)
    # Also detect continuation Vision chunks (e.g. chunk split mid-Vision description) via compiled multimodal items
    if not ai_vis and raw_text and target_page is not None:
        di = row.get("document_intelligence") or {}
        mm_items = ((di.get("multimodal") or {}).get("items") or []) if isinstance(di, dict) else []
        matched_vis = False
        for it in mm_items:
            if isinstance(it, dict) and it.get("page") == target_page:
                vd = str(it.get("visual_description") or "").strip()
                probes = [p for p in (vd[:40], vd[25:65], vd[50:90]) if len(p) >= 20]
                if any(p in raw_text for p in probes):
                    matched_vis = True
                    break
        if matched_vis or ("- 可見標籤：" in raw_text and "- OCR 候選文字：" in raw_text):
            ai_vis.append(raw_text)
            raw_text = ""
    is_cross_page = bool(target_page is not None and len(pages) > 1 and not was_sliced)
    out = dict(row)
    out.pop("document_intelligence", None)
    out["content"] = text
    out["raw_text"] = raw_text
    out["ai_visual_descriptions"] = ai_vis
    out["pages"] = [target_page] if (target_page is not None and was_sliced) else pages
    out["cross_page"] = is_cross_page
    if is_cross_page:
        out["page_span_label"] = "跨頁段落（實際頁碼：第 " + "、".join(str(p) for p in pages) + " 頁）"
    elif target_page is not None:
        out["location_label"] = f"第 {target_page} 頁"
    return out


def _render_page_image_png(data: bytes, page: int, width: int) -> bytes:
    """In-memory render of 1-indexed PDF page or single raster image to PNG bytes. Zero disk writes, zero Vision AI."""
    import io
    from PIL import Image
    if data.startswith(b"%PDF-"):
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(data)
        try:
            n_pages = len(pdf)
            if page < 1 or page > n_pages:
                raise HTTPException(status_code=404, detail="page not found")
            pg = pdf[page - 1]
            try:
                pg_w, _ = pg.get_size()
                scale = max(0.5, min(3.0, float(width) / max(1.0, float(pg_w))))
                bitmap = pg.render(scale=scale)
                pil_img = bitmap.to_pil()
                if pil_img.width > width:
                    ratio = float(width) / float(pil_img.width)
                    pil_img = pil_img.resize((width, max(1, int(pil_img.height * ratio))), Image.LANCZOS)
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG", optimize=True)
                return buf.getvalue()
            finally:
                pg.close()
        finally:
            pdf.close()
    # Direct raster image (PNG/JPEG/WEBP) supports page=1 only
    if data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) or (len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP"):
        if page != 1:
            raise HTTPException(status_code=404, detail="page not found")
        with Image.open(io.BytesIO(data)) as img:
            img = img.convert("RGB")
            if img.width > width:
                ratio = float(width) / float(img.width)
                img = img.resize((width, max(1, int(img.height * ratio))), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            return buf.getvalue()
    raise HTTPException(status_code=404, detail="image preview unavailable for this document format")


def _fetch_authorized_original_bytes(zone_names: list[str], revision_id: str) -> bytes:
    """Fetch authoritative original document bytes from CSIT with real-time ACL before and after streaming."""
    from ..knowledge_access import current_access, AccessDenied
    from ..csit_access import authority_client
    from ..csit_integration_v1.source_paths import V2_DOWNLOAD_PATHS
    doc = _doc(zone_names, revision_id)
    context = current_access()
    ref = context.references[(doc['_source_key'], doc['revision_id'])]
    context.require(doc['_source_key'], doc['revision_id'])
    client = authority_client()
    data = bytearray()
    path = V2_DOWNLOAD_PATHS[ref.source_type].format(id=ref.document_id, version=ref.version)
    with client.http.stream('GET', client.base + path, headers=client.auth.headers(('csit.document.read',))) as result:
        if result.status_code != 200:
            raise AccessDenied('KM_SOURCE_DOWNLOAD_DENIED')
        for chunk in result.iter_bytes():
            data.extend(chunk)
            if len(data) > 20 * 1024**2:
                raise AccessDenied('KM_SOURCE_DOWNLOAD_LIMIT')
    context.revalidate()
    return bytes(data)


@router.get("/documents/{revision_id:path}/chunks")
async def zone_document_chunks(zone: str, revision_id: str, request: Request, count: int = Query(8, ge=1, le=200), figures: str = "", page: int | None = Query(None, ge=1, le=9999)):
    from urllib.parse import quote as _quote
    _identity(request)
    _, _, names = _zone(zone)
    if figures in ("true", "1"):
        return {"chunks": [], "total": 0}                       # no figures are extracted from CSIT documents
    doc = await run_in_threadpool(lambda: _doc(names, revision_id))
    fname = str(doc.get("original_file_name") or doc.get("title") or "").lower()
    is_visual_doc = fname.endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp"))
    if page is not None:
        import re as _re
        all_rows, total = await run_in_threadpool(lambda: _catalog().chunks(doc, 200))
        def _matches_page(row: dict) -> bool:
            loc = row.get("location") or {}
            if isinstance(loc, dict):
                if loc.get("page") == page:
                    return True
                if isinstance(loc.get("pages"), list) and page in loc["pages"]:
                    return True
            lbl = str(row.get("location_label") or "")
            if "頁" in lbl and str(page) in _re.findall(r"\d+", lbl):
                return True
            content = str(row.get("content") or "")
            if _re.search(rf"(?:###\s*PDF\s*第\s*{page}\s*頁|##\s*PDF\s*頁面\s*{page}\b|Page\s*:\s*{page}\s*/\s*\d+)", content):
                return True
            return False
        matched_raw = [r for r in all_rows if _matches_page(r)]
        formatted = []
        for r in matched_raw:
            item = _format_viewer_chunk(r, target_page=page)
            if item is not None:
                formatted.append(item)
        # Prioritize exact single-page / page-sliced chunks before inseparable cross-page chunks
        formatted.sort(key=lambda x: (1 if x.get("cross_page") else 0, int(x.get("chunk_index", 0) or 0)))
        qrev = _quote(revision_id, safe="")
        page_preview = (
            {
                "page": page,
                "image_url": f"/api/zones/{zone}/documents/{qrev}/page-image?page={page}&width=1200",
                "full_url": f"/api/zones/{zone}/documents/{qrev}/page-image?page={page}&width=1600",
                "label": f"第 {page} 頁原始頁面預覽",
            }
            if is_visual_doc and bool(matched_raw)
            else None
        )
        return {
            "chunks": formatted[:count],
            "total": total,
            "page": page,
            "page_matched": bool(matched_raw),
            "page_preview": page_preview,
        }
    rows, total = await run_in_threadpool(lambda: _catalog().chunks(doc, count))
    cleaned_rows = [_format_viewer_chunk(r, target_page=None) for r in rows]
    return {"chunks": [r for r in cleaned_rows if r is not None], "total": total}


@router.get("/documents/{revision_id:path}/page-image")
async def zone_document_page_image(
    zone: str,
    revision_id: str,
    request: Request,
    page: int = Query(..., ge=1, le=9999),
    width: int = Query(1200, ge=240, le=2000),
):
    from fastapi.responses import Response
    _identity(request)
    _, _, names = _zone(zone)
    def render():
        data = _fetch_authorized_original_bytes(names, revision_id)
        return _render_page_image_png(data, page, width)
    png_bytes = await run_in_threadpool(render)
    return Response(
        png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="page-{page}.png"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
        },
    )


@router.get("/documents/{revision_id:path}/export")
async def zone_document_export(zone: str,revision_id: str,request: Request):
    _identity(request)
    _,_,names=_zone(zone)
    def export():
        from ..knowledge_access import current_access
        doc=_doc(names,revision_id)
        rows,total=_catalog().chunks(doc,200)
        current_access().revalidate()
        return {'document':views.doc_view(doc),'chunks':rows,'total':total}
    return await run_in_threadpool(export)


@router.get("/documents/{revision_id:path}/download")
async def zone_document_download(zone: str,revision_id: str,request: Request,inline: bool = Query(False)):
    from fastapi.responses import Response
    _identity(request)
    _,_,names=_zone(zone)
    data=await run_in_threadpool(lambda: _fetch_authorized_original_bytes(names, revision_id))
    if inline and data.startswith(b'%PDF-'):
        return Response(data,media_type='application/pdf',headers={'Content-Disposition':'inline; filename="document.pdf"','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
    return Response(data,media_type='application/octet-stream',headers={'Content-Disposition':'attachment; filename="document"','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})


@router.get("/documents/{revision_id:path}")
async def zone_document(zone: str, revision_id: str, request: Request):
    _identity(request)
    _, _, names = _zone(zone)
    doc = await run_in_threadpool(lambda: _doc(names, revision_id))
    return {"document": views.doc_view(doc), "versions": [views.doc_view(d) for d in _catalog().versions(names, doc)]}


class SearchBody(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=10, ge=1, le=30)
    include_history: bool = False


@router.post("/search")
async def zone_search(zone: str, body: SearchBody, request: Request):
    _identity(request)
    _, _, names = _zone(zone)
    hits = await run_in_threadpool(lambda: _catalog().search(body.query.strip(), names, body.top_k, body.include_history))
    return {"policy": "向量檢索（專區內）", "results": [views.search_result(h) for h in hits]}


@router.get("/feed")
async def zone_feed(zone: str, request: Request):
    _identity(request)
    _, label, names = _zone(zone)

    def work():
        docs = _catalog().documents(names)
        return views.feed(docs, _digest().build(label, docs))

    return await run_in_threadpool(work)


# ---------- questions ----------
class Turn(BaseModel):
    continuation: bool = False
    task_id: str | None = Field(default=None,pattern=r'^[0-9a-f-]{36}$')
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)
    sources: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=5)


class AgentBody(BaseModel):
    conversation_id: str | None = Field(default=None,pattern=r'^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$')
    request_id: str | None = Field(default=None,pattern=r'^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$')
    question: str = Field(min_length=1, max_length=2000)
    history: list[Turn] = Field(default_factory=list, max_length=60)
    file_ids: list[str] = Field(default_factory=list, max_length=5)
    llm: str | None = Field(default=None, max_length=64)      # LLM profile id (llm_profiles); empty = the default model


def _previous_answer(store,body,owner,zone_label):
    from ..knowledge_access import current_access
    access=current_access()
    for turn in reversed(body.history[-6:]):
        if turn.role=='assistant' and turn.task_id:
            before_deps=set(access.dependencies)
            value=store.get(turn.task_id,owner=owner)
            if value and value.get('_authority_zone')==zone_label and value.get('status')=='completed' and continues_question(body.question,value):
                return value
            access.dependencies.intersection_update(before_deps)
            return None
    return None


def _run(*args,submitted_at=None,auth_ms=0,**kwargs):
    from .openai_compatible_client import RagBudget,rag_budget
    from ..query_metrics import measurements
    queued=max(0,time.monotonic()-(submitted_at or time.monotonic()))
    with measurements({'queue':{'ms':round(queued*1000,2),'calls':1},'request_auth':{'ms':auth_ms,'calls':1}}), rag_budget(RagBudget(seconds=max(0,90-queued-auth_ms/1000))):
        _run_bounded(*args,**kwargs)


def _run_bounded(task_id: str, zone_label: str, names: list[str], body: AgentBody, owner: dict, records: dict, with_stats: bool = False,
         custom=None, profile=None) -> None:
    work_started=time.monotonic()
    redis = _redis()
    emit = progress.Emitter(redis, task_id)
    store = TaskStore(redis)
    from .openai_compatible_client import RagBudgetExceeded, StreamCancelled, StreamInterrupted, cancel_scope
    try:
        complete = custom if custom is not None else _complete()     # custom: the model the asker chose (already checked against the zone's policy)
        from ..zone_pages.conversation import history_context
        trusted=history_context(store,body,owner,zone_label) if body.conversation_id else []
        previous=trusted[-1] if trusted and continues_question(body.question,trusted[-1]) else None
        if not body.conversation_id:previous=_previous_answer(store,body,owner,zone_label)
        from ..egress_governance import is_conversation_tainted, local_ollama_complete, mark_conversation_tainted
        tainted = is_conversation_tainted(redis, body.conversation_id)
        agent = ZoneAgent(
            _catalog(), complete,
            stats=_stats(complete) if with_stats and complete else None,
            graph_search=_graph_passages, metadata_search=_metadata_passages,
            planner_complete=complete, timescale_trends=_timescale_trends,
            local_complete=local_ollama_complete,
            conversation_tainted=tainted,
            mark_tainted=(lambda reason: mark_conversation_tainted(redis, body.conversation_id, reason)),
        )
        with cancel_scope(lambda: progress.is_cancelled(redis, task_id)):
            result = agent.answer(task_id=task_id, zone_label=zone_label, zone_names=names, question=body.question.strip(), history=[t.model_dump() for t in body.history],
                                  owner=owner, file_records=records, emit=emit, with_stats=with_stats,trusted_previous=previous,trusted_history=trusted)
        if progress.is_cancelled(redis, task_id):
            raise StreamCancelled("查詢已取消")
        result['conversation_id']=body.conversation_id
        result['context_summary']={'turns':len(trusted),'max_chars':6000,'method':'reauthorized_extractive','ttl_seconds':7200}
        if profile is not None:
            result["llm"] = {"profile": profile.id, "label": profile.label}
        store.save(task_id, result)
        logger.info('query_performance %s',json.dumps(dict(task_id=task_id,status='completed',worker_ms=round((time.monotonic()-work_started)*1000,2),engine_ms=result.get('elapsed_ms'),timings=snapshot(),model_calls=result.get('model_calls',[])),ensure_ascii=False))
        emit.done("completed")
    except StreamCancelled:
        logger.info('query_performance %s',json.dumps(dict(task_id=task_id,status='cancelled',worker_ms=round((time.monotonic()-work_started)*1000,2),timings=snapshot()),ensure_ascii=False))
        emit({'type':'reset'})
        try:
            store.save(task_id, {"task_id": task_id, "owner": owner, "status": "cancelled", "question": body.question, "_authority_sources": [], "timings": snapshot(), "_authority_zone": zone_label, "conversation_id": body.conversation_id, "error": "查詢已取消"})
        except (AccessDenied,RagBudgetExceeded):
            pass
        emit.done("cancelled",reason='cancelled')
    except Exception as exc:  # noqa: BLE001 - the page shows the failure instead of waiting for ever
        logger.info('query_performance %s',json.dumps(dict(task_id=task_id,status='failed',worker_ms=round((time.monotonic()-work_started)*1000,2),timings=snapshot()),ensure_ascii=False))
        logger.warning("zone answer failed: %s", type(exc).__name__, exc_info=True)
        if isinstance(exc,StreamInterrupted) or progress.stream_mode(redis,task_id)=='pure_general_knowledge':
            emit({'type':'reset'})
        from ..egress_governance import EgressPolicyViolation
        message=('依零外傳安全政策已阻擋外部模型呼叫，且本機 AI 模型暫無法完成回應，請稍後再試。' if isinstance(exc,EgressPolicyViolation) or 'KM_LOCAL_MODEL_UNAVAILABLE' in str(exc)
                 else '串流回應中途連線中斷，已清除未完整內容，請重新查詢。' if isinstance(exc,StreamInterrupted)
                 else str(exc) if isinstance(exc,RagBudgetExceeded)
                 else '目前無法確認來源權威，請稍後再試。' if isinstance(exc,AccessDenied) and 'UNAVAILABLE' in str(exc)
                 else '來源授權失效，請重新查詢' if isinstance(exc,AccessDenied)
                 else '模型服務暫時無法完成回應，未產生可驗證答案。' if 'LLM request failed' in str(exc) else None)
        try:
            store.save(task_id, {"task_id": task_id, "owner": owner, "status": "failed", "question": body.question,"_authority_sources":[], 'timings':snapshot(), '_authority_zone':zone_label,'conversation_id':body.conversation_id,
                             "error": message or (f"所選模型「{profile.label}」暫時無法使用，請改選「自動」或其他模型再試" if custom is not None and profile is not None else "回答暫時無法產生，請稍後再試")})
        except (AccessDenied,RagBudgetExceeded):
            pass  # No revoked result is written; the request manifest remains owner/zone fenced.
        emit.done("failed",reason='stream_interrupted' if isinstance(exc,StreamInterrupted) else 'budget' if isinstance(exc,RagBudgetExceeded) else 'authority' if isinstance(exc,AccessDenied) else 'service')


@router.post("/agent", status_code=202)
async def zone_ask(zone: str, body: AgentBody, request: Request):
    owner = _owner(_identity(request))
    zone_id, label, names = _zone(zone)
    file_ids = list(dict.fromkeys(body.file_ids))
    if not all(userfiles.FILE_ID.match(i) for i in file_ids):
        raise HTTPException(status_code=422, detail="invalid file id")
    records = {}
    if file_ids:
        from .wifi8_routes import _user_file_store
        store = _user_file_store()
        records = {i: r for i in file_ids if (r := store.get(owner, i))}
        if zone == 'hub' and len(records) != len(file_ids):
            raise HTTPException(409, '附件已到期或不屬於目前工作階段，請重新附加')
    from . import llm_profiles
    try:   # the chosen model must be allowed for this zone (data-egress policy), exist, and be within its per-account limit
        custom, profile = llm_profiles.get_registry().complete_for(body.llm, zone_id, "zone_answer", owner=str(owner.get("user_id")))
    except llm_profiles.ProfileError as exc:
        raise llm_profiles.http_error(exc) from exc
    from ..zone_pages.conversation import TaskReferences
    if bool(body.conversation_id)!=bool(body.request_id):raise HTTPException(422,'conversation_id and request_id required together')
    references=TaskReferences(_redis(),owner,label)
    reference,fresh=references.claim(body)
    task_id=reference['task_id']
    if not fresh:return {'task_id':task_id,'status':'submitted','stream':False,'reused':True,'feedback':_feedback_enabled()}
    progress.register(_redis(), task_id, owner)
    _pool.submit(copy_context().run, _run, task_id, label, names, body, owner, records, True, custom, profile,submitted_at=time.monotonic(),auth_ms=getattr(request.state,'km_auth_ms',0))
    return {"task_id": task_id, "status": "submitted", "stream": True, "feedback": _feedback_enabled()}


@router.get("/agent/{task_id}/events")
async def zone_events(zone: str, task_id: str, request: Request, after: int = 0):
    owner = _owner(_identity(request))
    _,label,_=_zone(zone)
    redis = _redis()
    from ..zone_pages.conversation import TaskReferences
    reference=TaskReferences(redis,owner,label).get(task_id)
    if redis.get('zonepages:taskref:'+task_id) and reference is None:raise HTTPException(404,'task not found')
    # No partial enterprise answer leaves Redis before all of its dependencies are known
    # and reauthorized; old cached answers without a manifest are rejected.
    result = TaskStore(redis).get(task_id,owner=owner)
    if result is None:
        if reference is None:raise HTTPException(404,'task not found')
        pending=progress.read(redis,task_id,owner,after)
        if pending is None:raise HTTPException(404,'task not found')
        safe=_safe_pending_events(redis,task_id,pending['events'])
        terminal=bool(pending.get('done') and any(e.get('type')=='done' and e.get('status') in {'failed','cancelled'} for e in pending['events']))
        return {'events':safe,'next':pending['next'],'done':terminal}
    if result.get("owner") != owner or result.get('_authority_zone')!=label:
        raise HTTPException(status_code=404, detail="task not found")
    value = progress.read(redis, task_id, owner, after)
    if value is None:
        raise HTTPException(status_code=404, detail="task not found")
    return value


@router.post("/agent/{task_id}/cancel")
async def zone_cancel(zone: str, task_id: str, request: Request):
    owner = _owner(_identity(request))
    _,label,_=_zone(zone)
    redis = _redis()
    from ..zone_pages.conversation import TaskReferences
    reference=TaskReferences(redis,owner,label).get(task_id)
    if redis.get('zonepages:taskref:'+task_id) and reference is None:raise HTTPException(404,'task not found')
    if reference is None or not progress.request_cancel(redis,task_id,owner):
        raise HTTPException(status_code=404, detail="task not found")
    return {"task_id": task_id, "cancelled": True}


@router.get("/agent/{task_id}")
async def zone_result(zone: str, task_id: str, request: Request):
    owner = _owner(_identity(request))
    _,label,_=_zone(zone)
    redis = _redis()
    from ..zone_pages.conversation import TaskReferences
    reference=TaskReferences(redis,owner,label).get(task_id)
    if redis.get('zonepages:taskref:'+task_id) and reference is None:raise HTTPException(404,'task not found')
    value = TaskStore(redis).get(task_id,owner=owner)
    if value is None:
        if reference is None:raise HTTPException(404,'task not found')
        if time.time()-reference['created_at']>95:return {'task_id':task_id,'status':'failed','error':'查詢已超過90秒預算，請重新送出。'}
        pending=progress.read(redis,task_id,owner,0)
        done=next((e for e in reversed((pending or {}).get('events',[])) if e.get('type')=='done' and e.get('status') in {'failed','cancelled'}),None)
        if done:
            if done.get('status')=='cancelled':return {'task_id':task_id,'status':'cancelled','error':'查詢已取消'}
            return {'task_id':task_id,'status':'failed','error':'查詢時間或模型預算已用完，請縮小範圍後重試。' if done.get('reason')=='budget' else '串流回應中途連線中斷，已清除未完整內容，請重新查詢。' if done.get('reason')=='stream_interrupted' else '來源權限、權威或查詢服務已失效，已停止查詢，請稍後重新確認。'}
        labels=[e['label'] for e in _safe_progress((pending or {}).get('events',[]))]
        out={"task_id": task_id, "status": "pending",'phase':labels[-1] if labels else '辨識問題'}
        if progress.stream_mode(redis,task_id)=='pure_general_knowledge':
            out['stream_mode']='pure_general_knowledge'
        return out
    if value.get("owner") != owner or value.get('_authority_zone')!=label:
        raise HTTPException(status_code=404, detail="task not found")
    return {k: v for k, v in value.items() if k != "owner" and not k.startswith('_')}


@router.delete('/conversations/{conversation_id}')
async def close_conversation(zone: str,conversation_id: uuid.UUID,request: Request):
    from ..zone_pages.conversation import TaskReferences
    _,label,_=_zone(zone)
    TaskReferences(_redis(),_owner(_identity(request)),label).close(str(conversation_id))
    return {'closed':True}


@router.get('/conversations/{conversation_id}/requests/{request_id}')
async def recover_request(zone: str,conversation_id: uuid.UUID,request_id: uuid.UUID,request: Request):
    from ..zone_pages.conversation import TaskReferences
    _,label,_=_zone(zone)
    reference=TaskReferences(_redis(),_owner(_identity(request)),label).request(str(conversation_id),str(request_id))
    if reference is None:raise HTTPException(404,'request not found')
    return {'task_id':reference['task_id'],'status':'submitted','reused':True}


# ---------- feedback ----------
def _feedback_enabled() -> bool:
    import os
    return os.getenv("KM_WIFI8_FEEDBACK", "0").strip().lower() in {"1", "true", "yes", "on"}


class FeedbackBody(BaseModel):
    rating: str = Field(pattern="^(up|down)$")
    reasons: list[str] = Field(default_factory=list, max_length=6)
    comment: str = Field(default="", max_length=500)


@router.get("/agent-feedback/options")
async def zone_feedback_options(zone: str, request: Request):
    _identity(request)
    if not _feedback_enabled():
        raise HTTPException(status_code=404, detail="feedback is not enabled")
    return {"reasons": [{"key": k, "label": v} for k, v in feedback.REASONS.items()]}


@router.post("/agent/{task_id}/feedback")
async def zone_feedback(zone: str, task_id: str, body: FeedbackBody, request: Request):
    owner = _owner(_identity(request))
    _zone(zone)
    if not _feedback_enabled():
        raise HTTPException(status_code=404, detail="feedback is not enabled")
    value = TaskStore(_redis()).get(task_id)
    if not value or value.get("owner") != owner or value.get("status") != "completed":
        raise HTTPException(status_code=404, detail="task not found")
    from .wifi8_routes import _wifi8_root
    try:
        return feedback.save(_wifi8_root() / "zones" / zone, task_id, owner, body.rating, body.reasons, body.comment, value)
    except feedback.FeedbackError as exc:
        raise HTTPException(status_code=422, detail=f"invalid {exc}") from exc
    except OSError as exc:
        raise HTTPException(status_code=503, detail="feedback could not be saved") from exc


# ---------- attached files (the WiFi zone's own store and rules; a file lives for one conversation and is not added to any zone) ----------
@router.get("/files/config")
async def zone_files_config(zone: str, request: Request):
    _identity(request)
    return {"enabled": True, **userfiles.UserFileSettings.from_environment().public()}


@router.get("/files")
async def zone_files(zone: str, request: Request):
    owner = _owner(_identity(request))
    from .wifi8_routes import _user_file_store
    from ..knowledge_access import subject_stamp, AccessDenied
    store=_user_file_store();valid=[]
    for fid in store.ids(owner):
        record=store.get(owner,fid)
        if not record or record.get('_source_owner_stamp')!=subject_stamp():continue
        try:_catalog().authorize_file_hash(record.get('sha256'))
        except AccessDenied:continue
        valid.append(store.summary(fid,record))
    return {"files":valid}


@router.post("/files", status_code=201)
async def zone_upload(zone: str, request: Request, file: UploadFile):
    from . import wifi8_routes as w
    if request.headers.get(w.USERFILE_HEADER) != "1":
        raise HTTPException(status_code=403, detail="Same-origin file request required")
    owner = _owner(_identity(request))
    settings = userfiles.UserFileSettings.from_environment()
    data = bytearray()
    while chunk := await file.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > settings.max_bytes:
            raise HTTPException(status_code=413, detail=f"檔案超過 {settings.max_bytes // (1024 * 1024)} MB 上限")
    try:
        store = w._user_file_store()
        if len(store.ids(owner)) >= settings.max_files:
            raise userfiles.UserFileError(f"最多同時附加 {settings.max_files} 個檔案，請先移除一個", 409)
        import hashlib
        from ..knowledge_access import subject_stamp
        digest=hashlib.sha256(data).hexdigest()
        await run_in_threadpool(_catalog().authorize_file_hash,digest)
        async with w._parse_slots:
            record = await run_in_threadpool(userfiles.build_record, file.filename or "file", bytes(data), settings, w._image_describer())
        record.update(sha256=digest,_source_owner_stamp=subject_stamp())
        file_id = store.save(owner, record)
    except AccessDenied as exc:
        raise HTTPException(status_code=403,detail=str(exc)) from None
    except userfiles.UserFileError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.warning("zone user file not stored: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="檔案暫時無法處理，請稍後再試") from exc
    return {**userfiles.UserFileStore.summary(file_id, record), "expires_in": settings.ttl_seconds}


@router.delete("/files/{file_id}")
async def zone_delete_file(zone: str, file_id: str, request: Request):
    from . import wifi8_routes as w
    if request.headers.get(w.USERFILE_HEADER) != "1":
        raise HTTPException(status_code=403, detail="Same-origin file request required")
    owner = _owner(_identity(request))
    if not w._user_file_store().delete(owner, file_id):
        raise HTTPException(status_code=404, detail="file not found")
    return {"deleted": file_id}


@contextmanager
def _source_graph():
    import os
    from neo4j import GraphDatabase, Query as GraphQuery
    # Use this instance's existing store; never initialize a graph or use a default URI.
    with GraphDatabase.driver(os.environ['NEO4J_URI'],auth=(os.getenv('NEO4J_USER','neo4j'),os.environ['NEO4J_PASSWORD'])) as driver:
        class Graph:
            def query(self,statement,params=None):
                with driver.session(database=os.getenv('NEO4J_DATABASE') or None, default_access_mode='READ') as session:
                    return [dict(r) for r in session.run(GraphQuery(statement, timeout=8),params or {})]
        yield Graph()


def _graph_passages(question, documents):
    from ..knowledge_sources import graph_passages
    with _source_graph() as graph:
        return graph_passages(graph, question, documents)


@router.get('/graph')
def zone_graph(zone: str,request: Request,keyword: str=Query(default='',max_length=200)):
    from ..knowledge_sources import graph_results,legacy_graph_results
    from ..knowledge_access import current_access
    _identity(request);_,_,names=_zone(zone)
    catalog=_catalog();documents=catalog.documents(names)[:40]
    for doc in documents:
        chunks,_=catalog.chunks(doc,count=8)
        doc['_evidence_text']='\n'.join(c['content'] for c in chunks)
    refs={current_access().references[d['_source_key'],d['revision_id']] for d in documents}
    with _source_graph() as graph:
        return {'results':(legacy_graph_results(graph,keyword,documents)+graph_results(graph,keyword,source_references=refs))[:20]}


@router.get('/equipment/{apparatus_id}/analyses')
def zone_equipment_analyses(zone: str,apparatus_id: str,request: Request):
    import os,json,psycopg
    from psycopg.rows import dict_row
    from ..knowledge_sources import require_reference
    from ..knowledge_access import current_access,AccessDenied
    from ..csit_access import ResourceRef
    _identity(request);_zone(zone)
    if not apparatus_id or len(apparatus_id)>128 or apparatus_id!=apparatus_id.strip() or any(ord(c)<32 or ord(c)==127 for c in apparatus_id):
        raise HTTPException(status_code=422,detail='invalid apparatus_id')
    with psycopg.connect(os.environ['KM_CSIT_DB_URL'],row_factory=dict_row,options='-c default_transaction_read_only=on -c statement_timeout=5000') as connection:
        # Read manifest alone before any derived result; require ALL originals.
        rows=connection.execute("SELECT request_id,request_payload FROM km_csit_equipment_aggregate_requests WHERE apparatus_id=%s AND status='Completed' ORDER BY updated_at DESC LIMIT 20",(apparatus_id,)).fetchall()
        allowed=[]
        for row in rows:
            documents=row['request_payload'].get('documents') or []
            if not documents:continue
            try:
                for document in documents:
                    refs=connection.execute("SELECT document_id,version,source_type,source_entity_id FROM km_csit_v2_jobs WHERE document_id=%s AND version=%s AND status='Completed'",(document['fileId'],document['version'])).fetchall()
                    if len(refs)!=1:raise AccessDenied('KM_SOURCE_MANIFEST_INCOMPLETE')
                    ref=refs[0];require_reference(ResourceRef(str(ref['document_id']),ref['version'],ref['source_type'],str(ref['source_entity_id'])))
            except AccessDenied:continue
            result=connection.execute('SELECT result_json FROM km_csit_equipment_aggregate_requests WHERE request_id=%s',(row['request_id'],)).fetchone()
            allowed.append({'requestId':str(row['request_id']),'result':result['result_json']})
    current_access().revalidate()
    return {'analyses':allowed}


@router.websocket('/agent/ws')
async def zone_agent_websocket(zone: str,websocket: WebSocket):
    from ..knowledge_access import current_access
    from .wifi8_routes import _user_file_store
    from . import llm_profiles
    owner=_owner(_identity(websocket));zone_id,label,names=_zone(zone)
    await websocket.accept()
    try:
        # Bound one request per connection; no legacy global history forwarding.
        body=AgentBody.model_validate(await websocket.receive_json())
        if any(not userfiles.FILE_ID.match(fid) for fid in body.file_ids):
            await websocket.close(code=4400);return
        records={fid:record for fid in body.file_ids if (record:=_user_file_store().get(owner,fid))}
        if zone == 'hub' and len(records) != len(set(body.file_ids)):
            await websocket.close(code=4409, reason='附件已到期或不屬於目前工作階段');return
        custom,profile=llm_profiles.get_registry().complete_for(body.llm,zone_id,'zone_answer',owner=str(owner['user_id']))
        task_id=str(uuid.uuid4())
        if body.conversation_id:
            from ..zone_pages.conversation import TaskReferences
            reference,fresh=TaskReferences(_redis(),owner,label).claim(body)
            task_id=reference['task_id']
            if not fresh:
                result=TaskStore(_redis()).get(task_id,owner=owner)
                await websocket.send_json({k:v for k,v in (result or {'task_id':task_id,'status':'pending'}).items() if k!='owner' and not k.startswith('_')})
                await websocket.close();return
        import asyncio
        disconnected = threading.Event()
        async def watch_disconnect():
            try:
                while True:
                    msg = await websocket.receive()
                    if isinstance(msg, dict) and msg.get("type") == "websocket.disconnect":
                        disconnected.set()
                        return
            except Exception:
                disconnected.set()
        def answer():
            from .openai_compatible_client import RagBudget, StreamCancelled, cancel_scope, rag_budget
            from ..query_metrics import measurements
            redis = _redis()
            store=TaskStore(redis)
            from ..zone_pages.conversation import history_context
            with measurements(), rag_budget(RagBudget(seconds=90)), cancel_scope(lambda: disconnected.is_set() or progress.is_cancelled(redis, task_id)):
                trusted=history_context(store,body,owner,label) if body.conversation_id else []
                previous=trusted[-1] if trusted and continues_question(body.question,trusted[-1]) else _previous_answer(store,body,owner,label) if not body.conversation_id else None
                complete=custom if custom is not None else _complete()
                from ..egress_governance import is_conversation_tainted, local_ollama_complete, mark_conversation_tainted
                tainted = is_conversation_tainted(redis, body.conversation_id)
                result=ZoneAgent(
                    _catalog(), complete,
                    stats=_stats(complete) if zone_id=='verification' and complete else None,
                    graph_search=_graph_passages, metadata_search=_metadata_passages,
                    planner_complete=complete, timescale_trends=_timescale_trends,
                    local_complete=local_ollama_complete,
                    conversation_tainted=tainted,
                    mark_tainted=(lambda reason: mark_conversation_tainted(redis, body.conversation_id, reason)),
                ).answer(
                    task_id=task_id,zone_label=label,zone_names=names,question=body.question,history=[],owner=owner,file_records=records,emit=lambda _:None,with_stats=zone_id=='verification',trusted_previous=previous,trusted_history=trusted)
                if disconnected.is_set() or progress.is_cancelled(redis, task_id):
                    raise StreamCancelled("查詢已取消")
                result['conversation_id']=body.conversation_id
                store.save(task_id,result)
                return result
        watcher = asyncio.create_task(watch_disconnect()) if callable(getattr(websocket, 'receive', None)) else None
        try:
            value=await run_in_threadpool(answer)
            if disconnected.is_set():
                return
            current_access().revalidate()
            await websocket.send_json({k:v for k,v in value.items() if k!='owner' and not k.startswith('_')})
            await websocket.close()
        except (WebSocketDisconnect, asyncio.CancelledError, Exception) as exc:
            disconnected.set()
            from .openai_compatible_client import StreamCancelled
            if isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError, StreamCancelled)):
                return
            raise
        finally:
            if watcher is not None:
                watcher.cancel()
    except WebSocketDisconnect:pass


def _metadata_passages(documents):
    """Fixed read-only job lookup, only after current source ACL registration."""
    import os,json,psycopg
    from dataclasses import asdict
    from ..knowledge_access import current_access
    access=current_access();selected={}
    for doc in documents:
        access.require(doc['_source_key'],doc['revision_id'])
        selected.setdefault(access.references[(doc['_source_key'],doc['revision_id'])],doc)
    out=[]
    if not selected:return out
    with psycopg.connect(os.environ['KM_CSIT_DB_URL'],options='-c default_transaction_read_only=on -c statement_timeout=8000',connect_timeout=5) as conn:
        for ref,doc in list(selected.items())[:4]:
            if ref.source_type=='DocumentLibraryFile' and ref.source_entity_id is None:
                rows=conn.execute('SELECT status,phase,updated_at FROM km_csit_doclib_jobs WHERE document_file_id=%s ORDER BY updated_at DESC LIMIT 1',(ref.document_id,)).fetchall()
            else:
                rows=conn.execute('SELECT status,phase,updated_at FROM km_csit_v2_jobs WHERE document_id=%s AND version=%s AND source_type=%s ORDER BY updated_at DESC LIMIT 1',(ref.document_id,ref.version,ref.source_type)).fetchall()
                if not rows and ref.source_type=='TestReport':
                    rows=conn.execute('SELECT status,phase,updated_at FROM km_csit_ingestion_jobs WHERE document_id=%s AND version=%s ORDER BY updated_at DESC LIMIT 1',(ref.document_id,ref.version)).fetchall()
            access.require(doc['_source_key'],doc['revision_id'])
            out.append({'source':doc['title'],'revision_id':doc['revision_id'],'location_label':'來源版本及處理狀態（Metadata DB）','publisher':doc['publisher'],'analysis_eligible':doc['analysis_eligible'],
                        'source_reference':asdict(ref),'_source_key':doc['_source_key'],'evidence_kind':'metadata_record',
                        'content':json.dumps({'source':asdict(ref),'processing':[{'status':r[0],'phase':r[1],'updated_at':str(r[2])} for r in rows]},ensure_ascii=False)})
    access.revalidate();return out
