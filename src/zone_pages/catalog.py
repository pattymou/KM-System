"""The documents CSIT delivered to one knowledge zone, read back from the vector collections they were written to.

A zone page shows documents, versions and passages. KM keeps them as points (one per passage) tagged with the zone KM decided for the document
(topic_zone, see csit_integration_v1/zones.py); this module groups the points of a zone into documents and searches their passages.
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from .relevance import tokens, relevance, document_name

_search_diagnostics = ContextVar("km_search_diagnostics", default=None)
import threading
import time
from typing import Any, Callable
from ..collection_registry import CollectionRegistry
from ..knowledge_access import AccessDenied, current_access, compilation_visible
SOURCES = CollectionRegistry.from_environment().sources()  # legacy callers; runtime instances resolve their own registry

# (collection, named vector or None, payload key of the passage text, extra must conditions)
TYPE_ZH = {"Specification": "規格文件", "Manual": "手冊", "TestReport": "測試報告", "SOP": "作業程序", "MeetingMinutes": "會議紀錄", "IssueAnalysis": "問題分析",
           "Presentation": "簡報", "Other": "其他"}
TYPE_DESCRIPTION = {"規格文件": "技術規格與標準", "手冊": "操作與使用手冊", "測試報告": "測試結果與判定", "作業程序": "標準作業流程", "會議紀錄": "會議與討論紀錄",
                    "問題分析": "問題與根因分析", "簡報": "簡報與講義", "其他": "其他文件"}
SOURCE_ZH = {"DocumentLibraryFile": "文件庫", "VerificationApplicationAttachment": "驗證申請附件", "VendorFile": "廠商檔案", "EquipmentAttachment": "設備附件",
             "TestReport": "測試報告（CSIT）"}
UNCLASSIFIED = "待分類"
PAGE = 256
CANDIDATES = 40
MAX_SUBJECTS = 4
PER_SUBJECT = 3
STOPWORDS = {"the", "and", "or", "vs", "of", "in", "to", "is", "are", "what", "which", "how", "for", "with", "on", "a", "an", "pass", "fail", "test", "report"}


def _permitted(key, revision, *, verify_subject=True):
    try:
        access=current_access()
        if verify_subject:access.require(key,revision)
        else:access._require(key,revision,verify_subject=False)
        return True
    except AccessDenied as exc:
        if str(exc) in {'KM_SOURCE_ACCESS_DENIED','KM_DEPARTMENT_ACCESS_DENIED','KM_REPORT_NOT_PUBLISHED','KM_REPORT_VERSION_RETIRED'}:
            return False
        raise  # Authority outages/invalid policies must not look like zero documents.


def _date(value: Any) -> str | None:
    return str(value)[:10] if value else None


def _document_filter(doc):
    from qdrant_client.models import FieldCondition,Filter,MatchValue,IsEmptyCondition,PayloadField
    conditions=[FieldCondition(key=k,match=MatchValue(value=v)) for k,v in doc['_match']]
    selected=doc.get('_compile_revision')
    conditions.append(FieldCondition(key='compilation_revision',match=MatchValue(value=selected)) if selected else IsEmptyCondition(is_empty=PayloadField(key='compilation_revision')))
    return Filter(must=conditions,must_not=[FieldCondition(key='index_state',match=MatchValue(value='Deleted'))]+([] if selected else [FieldCondition(key='index_state',match=MatchValue(value='Superseded'))]))


def identity(collection: str, p: dict[str, Any]) -> dict[str, Any]:
    """Who a point belongs to: the document's revision id, its family (the same document across versions), a version label and the payload fields that select
    exactly this document again."""
    if p.get("source_record_id") or collection == "ai_km_knowledge_v1": # canonical source lineage, independent of collection name
        rid = str(p.get("source_record_id") or f"{p.get('document_id')}:{p.get('document_version')}")
        family = rid.rsplit(":v", 1)[0]
        return {"revision_id": rid, "family": family, "version_label": str(p.get("document_version") or ""), "source_type": "TestReport",
                "title": p.get("title") or p.get("document_id"), "match": [("source_record_id", p.get("source_record_id"))] if p.get("source_record_id") else
                [("document_id", p.get("document_id")), ("document_version", p.get("document_version"))]}
    if p.get("source_type") == "TestReport" and not p.get("source_entity_id") or collection == "knowledge_base":
        doc, ver = p.get("document_id"), p.get("document_version")
        return {"revision_id": f"{doc}:v{ver}", "family": str(doc), "version_label": f"v{ver}", "source_type": "TestReport", "title": p.get("display_name") or p.get("title") or p.get("doc_name") or str(doc),
                "match": [("document_id", doc), ("document_version", ver)]}
    if p.get("source_entity_id"):                               # v1.4 sources
        doc, ver = p.get("document_id"), p.get("document_version")
        return {"revision_id": f"{doc}:v{ver}", "family": str(p["source_entity_id"]), "version_label": f"v{ver}", "source_type": p.get("source_type"),
                "title": p.get("display_name") or p.get("title") or p.get("doc_name") or str(doc), "match": [("source_entity_id", p["source_entity_id"]), ("document_id", doc), ("document_version", ver)]}
    fid = str(p.get("document_file_id"))                         # v1.3 library file
    return {"revision_id": fid, "family": fid, "version_label": "v1", "source_type": p.get("source_type") or "DocumentLibraryFile", "title": p.get("display_name") or p.get("title") or p.get("doc_name") or fid,
            "match": [("document_file_id", fid)]}


def _zone_filter(zone_names: list[str], extra=(), must_not_superseded=False):
    from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue
    must = [FieldCondition(key="topic_zone", match=MatchAny(any=list(zone_names))), *[FieldCondition(key=k, match=MatchValue(value=v)) for k, v in extra]]
    return Filter(must=must, must_not=[FieldCondition(key="index_state", match=MatchValue(value="Superseded"))] if must_not_superseded else None)


class ZoneCatalog:
    def __init__(self, client, encode: Callable, sources=None, ttl: float = 15.0, clock: Callable[[], float] = time.monotonic):
        self.client, self.encode, self.sources, self.ttl, self.clock = client, encode, sources if sources is not None else CollectionRegistry.from_environment().sources(), ttl, clock
        self._cache: dict[tuple, tuple[float, list[dict]]] = {}
        self._lock = threading.Lock()

    # ---------- documents ----------
    def _points(self, collection: str, flt, payload=True):
        offset = None
        while True:
            try:
                points, offset = self.client.scroll(collection, scroll_filter=flt, limit=PAGE, offset=offset, with_payload=payload, with_vectors=False)
            except Exception as error:
                from qdrant_client.http.exceptions import UnexpectedResponse
                if isinstance(error, UnexpectedResponse) and error.status_code == 404:
                    return
                raise RuntimeError("KM_VECTOR_READ_FAILED") from None
            yield from points
            if offset is None:
                return

    def source_zones(self, source_key, reference, compilation=None):
        """Fresh metadata restriction, never a substitute for source authority.

        Resolve by exact source identity even when the caller's key came from
        a graph/cache rather than a collection. Unknown/mixed zones deny.
        """
        from qdrant_client.models import FieldCondition, Filter, MatchValue
        from ..csit_access import ResourceRef
        from ..csit_integration_v1.zones import PAGE_KEY, zone_id_for_name
        if reference is None: return ()
        fields=['source_record_id','document_id','document_version','document_file_id','source_entity_id','source_type','topic_zone','index_state','compilation_revision']
        found=set(); count=0
        query=Filter(should=[FieldCondition(key=k,match=MatchValue(value=v)) for k,v in (
            ('document_id',reference.document_id),('document_file_id',reference.document_id),
            ('source_record_id',f'{reference.document_id}:v{reference.version}'))])
        for collection,_,__,___ in self.sources:
            for point in self._points(collection,query,payload=fields):
                count+=1
                if count>5000: raise AccessDenied('KM_SOURCE_SCOPE_UNAVAILABLE')
                payload=point.payload or {}; ident=identity(collection,payload)
                try:
                    did=payload.get('document_id') or payload.get('document_file_id')
                    version=payload.get('document_version') or 1
                    if payload.get('source_record_id'):did,_,version=payload['source_record_id'].rpartition(':v')
                    actual=ResourceRef(str(did),int(version),ident['source_type'],payload.get('source_entity_id'))
                except (ValueError,TypeError,AccessDenied):continue
                if actual!=reference:continue
                if payload.get('compilation_revision')!=compilation:continue
                zone=zone_id_for_name(payload.get('topic_zone'))
                if not zone or payload.get('index_state')=='Deleted' or (not compilation and payload.get('index_state')=='Superseded'):return ()
                found.add(PAGE_KEY.get(zone,zone))
        return tuple(sorted(found))

    def documents(self, zone_names: list[str], fresh: bool = False) -> list[dict]:
        access = current_access()  # no shared document/ACL cache; recheck authority on every read
        if not access.verify_subject(access.principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        docs: dict[str, dict] = {}
        denied = set()  # Negative decisions only, for duplicate chunks in this read.
        for collection, _using, text_key, extra in self.sources:
            for point in self._points(collection, _zone_filter(zone_names, extra), payload=[
                    'source_record_id','document_id','document_version','document_file_id','source_entity_id','source_type','index_state','compilation_revision']):
                p = point.payload or {}
                ident = identity(collection, p)
                source_key = f"{collection}:{ident['revision_id']}"
                try:
                    access.register_payload(source_key, ident["revision_id"], p, ident["source_type"])
                except (ValueError,TypeError): continue
                except AccessDenied as exc:
                    if str(exc) == "KM_SOURCE_REFERENCE_INVALID": continue
                    raise
                if source_key in denied:
                    continue
                if source_key not in docs and not _permitted(source_key, ident["revision_id"], verify_subject=False):
                    denied.add(source_key)
                    continue
                if not compilation_visible(source_key,ident['revision_id'],p):continue
                d = docs.get(source_key)
                if d is None:
                    details = self.client.retrieve(collection, ids=[point.id], with_payload=True, with_vectors=False)
                    if not details: continue
                    p = details[0].payload or {}
                    if identity(collection,p)['revision_id'] != ident['revision_id'] or not compilation_visible(source_key,ident['revision_id'],p): continue
                    access.register_payload(source_key,ident['revision_id'],p,ident['source_type'])
                    ident = identity(collection,p)
                    d = docs[source_key] = {
                        "revision_id": ident["revision_id"], "family": ident["family"], "version_label": ident["version_label"], "source_type": ident["source_type"],
                        "original_file_name": p.get("source_name") or p.get("doc_name"),
                        "title": ident["title"], "publisher": SOURCE_ZH.get(ident["source_type"], str(ident["source_type"] or "")),
                        "document_type": p.get("document_type") or ("TestReport" if ident["source_type"] == "TestReport" else None), "summary": p.get("summary"),
                        "keywords": list(p.get("keywords") or []), "indexed_at": p.get("indexed_at"), "superseded_at": p.get("superseded_at"),
                        "analysis_eligible": True, "topic_zone": p.get("topic_zone"), "zone_basis": p.get("zone_basis"),
                        "local_only": p.get("local_only"), "egress_policy": p.get("egress_policy"),
                        '_compile_revision':current_access().compilations.get((source_key,ident['revision_id'])),
                        "classification": p.get("classification") or {}, "chunks": 0, "_source_key": source_key, "_collection": collection, "_match": ident["match"]}
                    from .classification import project
                    d['classification_values']=project(p,domain=p.get('topic_zone') or UNCLASSIFIED,
                        source_group='csit_report' if ident['source_type']=='TestReport' else 'csit_document',
                        document_type=TYPE_ZH.get(d['document_type'],'其他') if d['document_type'] else '其他')
                d["chunks"] += 1
                for field in ("summary", "indexed_at", "document_type", "superseded_at"):   # the first point may predate a later one that carries the field
                    if not d.get(field) and p.get(field):
                        d[field] = p[field]
                if not d["keywords"] and p.get("keywords"):
                    d["keywords"] = list(p["keywords"])
        if (docs or denied) and not access.verify_subject(access.principal):
            raise AccessDenied("KM_SUBJECT_REVOKED")
        out = []
        for d in docs.values():
            d["document_role"] = TYPE_ZH.get(d["document_type"], "其他") if d["document_type"] else "其他"
            d["document_date"] = _date(d["indexed_at"])
            if d["topic_zone"] == UNCLASSIFIED:
                d["document_role"] = UNCLASSIFIED + "（待確認）"
            out.append(d)
        out.sort(key=lambda d: (d["document_date"] or "", d["title"] or ""), reverse=True)
        return out

    def document(self, zone_names: list[str], revision_id: str) -> dict | None:
        return next((d for d in self.documents(zone_names) if d["revision_id"] == revision_id), None)

    def authorize_file_hash(self, digest):
        from qdrant_client.models import FieldCondition,Filter,MatchValue
        from ..knowledge_access import AccessDenied
        if not re.fullmatch(r"[0-9a-f]{64}",digest or ""):
            raise AccessDenied("KM_USER_FILE_PROVENANCE_REQUIRED")
        checked=0
        for collection, _, _, extra in self.sources:
            flt=Filter(must=[FieldCondition(key="sha256",match=MatchValue(value=digest)),
                            *[FieldCondition(key=k,match=MatchValue(value=v)) for k,v in extra]])
            for point in self._points(collection,flt):
                checked+=1
                if checked>2000:raise AccessDenied("KM_FILE_SCOPE_LIMIT")
                payload=point.payload or {};ident=identity(collection,payload)
                key=f"{collection}:{ident['revision_id']}"
                current_access().register_payload(key,ident['revision_id'],payload,ident['source_type'])
                current_access().require(key,ident['revision_id'])

    def versions(self, zone_names: list[str], doc: dict) -> list[dict]:
        return sorted((d for d in self.documents(zone_names) if d["family"] == doc["family"]), key=lambda d: d["document_date"] or "", reverse=True)

    def chunks(self, doc: dict, count: int = 8, *, bounded: bool = False) -> tuple[list[dict], int]:
        current_access().require(doc["_source_key"], doc["revision_id"])
        if current_access().compilations.get((doc['_source_key'],doc['revision_id']))!=doc.get('_compile_revision'):raise AccessDenied('KM_SOURCE_GENERATION_CHANGED')
        flt = _document_filter(doc)
        text_key = next(t for c, _u, t, _e in self.sources if c == doc["_collection"])
        rows=[]
        for point in self._points(doc['_collection'],flt):
            payload=point.payload or {}
            current_access().register_payload(doc['_source_key'],doc['revision_id'],payload,doc['source_type'])
            if compilation_visible(doc['_source_key'],doc['revision_id'],payload):
                rows.append({'chunk_index':payload.get('chunk_index') or 0,'location_label':location(doc['_collection'],payload),'content':payload.get(text_key) or '',
                             'location':payload.get('location') or {},'document_intelligence':payload.get('document_intelligence'),
                             'local_only':payload.get('local_only'),'egress_policy':payload.get('egress_policy')})
                if bounded and len(rows)>=count:break
        rows.sort(key=lambda r: r["chunk_index"])
        current_access().require(doc['_source_key'], doc['revision_id'])
        return rows[:count], max(len(rows),doc.get('chunks',0)) if bounded else len(rows)

    def search_diagnostics(self):
        return dict(_search_diagnostics.get() or {})

    # ---------- search ----------
    def search(self, query: str, zone_names: list[str], top_k: int = 10, include_history: bool = False, filters: dict | None = None, *, mode: str = 'semantic', documents: list[dict] | None = None, _revalidated_by_caller: bool = False) -> list[dict]:
        _search_diagnostics.set({'status':'started','candidate_chunks':0,'relevant_chunks':0})
        if mode not in {'keyword','semantic','hybrid'}:raise ValueError('invalid search mode')
        if documents is None:
            docs = {d["_source_key"]: d for d in self.documents(zone_names)}
        else:
            docs = {d["_source_key"]: d for d in documents}
            if docs:
                current_access().require_all([(d['_source_key'],d['revision_id']) for d in docs.values()])
        for d in docs.values():
            if current_access().compilations.get((d['_source_key'],d['revision_id']))!=d.get('_compile_revision'):raise AccessDenied('KM_SOURCE_GENERATION_CHANGED')
        if not docs:
            _search_diagnostics.set({'status':'no_visible_documents','candidate_chunks':0,'relevant_chunks':0})
            return []
        vector = list(map(float, self.encode([query])[0])) if mode != 'keyword' else None
        hits = []
        for collection, using, text_key, extra in self.sources:
            from qdrant_client.models import FieldCondition, Filter, MatchValue
            allowed = [d for d in docs.values() if d["_collection"] == collection]
            if not allowed:
                continue
            flt = _zone_filter(zone_names, extra)
            if filters:
                from qdrant_client.models import MatchAny, DatetimeRange
                for key, value in filters.items():
                    if key in {"date_from", "date_to"} or value is None: continue
                    flt.must.append(FieldCondition(key=key, match=MatchAny(any=value) if isinstance(value, list) else MatchValue(value=value)))
                if filters.get("date_from") or filters.get("date_to"):
                    flt.must.append(FieldCondition(key="started_at", range=DatetimeRange(gte=filters.get("date_from"), lte=filters.get("date_to"))))
            flt.must.append(Filter(should=[_document_filter(d) for d in allowed]))
            rankings=[]
            if mode != 'keyword':
                try:
                    points = self.client.query_points(collection, query=vector, using=using, query_filter=flt,
                                                      limit=CANDIDATES, with_payload=True).points
                except Exception:
                    raise RuntimeError("KM_VECTOR_READ_FAILED") from None
                rankings.append(('vector',points))
            req_pages={int(a or b) for a,b in re.findall(r'(?:第\s*(\d{1,4})\s*頁|\b(?:page|p\.?)\s*(\d{1,4})\b)',query,re.I)}
            if mode != 'semantic':
                latin,han=tokens(query);terms=latin+list(han)
                lexical=[]
                for n,point in enumerate(self._points(collection,flt)):
                    if n>=2000:raise RuntimeError('KM_KEYWORD_SCOPE_LIMIT')
                    payload=point.payload or {}
                    revision=identity(collection,payload)['revision_id'];source_key=f'{collection}:{revision}'
                    doc=docs.get(source_key)
                    if doc is None or not compilation_visible(source_key,revision,payload):continue
                    current_access().register_payload(source_key,revision,payload,doc['source_type'])
                    # Filename/title and location label are searchable even when absent from
                    # the passage. The doc is already inside the authorized,
                    # current-generation candidate set above.
                    loc_label=location(collection,payload)
                    text=(document_name(doc)+' '+loc_label+' '+str(payload.get(text_key) or '')).casefold()
                    score=sum(len(re.findall(r'(?<![a-z0-9])'+re.escape(term)+r'(?![a-z0-9])',text)) if term.isascii() else text.count(term) for term in terms)
                    loc=payload.get('location') or {}
                    chunk_pages=set(loc.get('pages') or ([loc['page']] if type(loc.get('page')) is int else []))
                    page_hits=len(req_pages & chunk_pages) if req_pages else 0
                    if page_hits:
                        score += page_hits * 4
                    if score:lexical.append((score,point))
                lexical.sort(key=lambda v:(-v[0],str(v[1].id)))
                rankings.append(('fulltext',[p for _,p in lexical[:CANDIDATES]]))
            fused={}
            for method,points in rankings:
                for rank,point in enumerate(points,1):
                    p=point.payload or {};revision=identity(collection,p)['revision_id']
                    source_key=f'{collection}:{revision}';doc=docs.get(source_key)
                    if doc is None or not compilation_visible(source_key,revision,p):continue
                    current_access().register_payload(source_key,revision,p,doc['source_type'])
                    key=str(point.id)
                    loc=p.get('location') or {}
                    chunk_pages=set(loc.get('pages') or ([loc['page']] if type(loc.get('page')) is int else []))
                    hit=fused.setdefault(key,{'score':0.0,'doc':doc,'_point_id':key,'matched_by':[],
                        'semantic_score':0.0,'page_matches':len(req_pages & chunk_pages) if req_pages else 0,
                        'chunk':{'chunk_index':p.get('chunk_index') or 0,'location_label':location(collection,p),'content':p.get(text_key) or '', 'document_intelligence':p.get('document_intelligence'), 'local_only':p.get('local_only'), 'egress_policy':p.get('egress_policy')}})
                    if method=='vector':hit['semantic_score']=max(hit['semantic_score'],float(getattr(point,'score',0) or 0))
                    hit['matched_by'].append(method)
                    hit['score']+=1.0/(60+rank) if mode=='hybrid' else (float(getattr(point,'score',0) or 0) if method=='vector' else 1.0/rank)
            hits.extend(fused.values())
        candidate_count=len(hits)
        for hit in hits:
            hit['relevance']=relevance(query,hit['chunk']['content'],document_name(hit['doc']),hit.get('semantic_score'))
        hits=[h for h in hits if h['relevance']['accepted']]
        if req_pages:
            # Boost at most the top 3 highest-scoring chunks per requested page so a single
            # requested page cannot crowd out other high-semantic metadata/result pages;
            # prefer chunks carrying structured pipe tables ahead of raw page-boilerplate chunks.
            page_boosted = [h for h in hits if h.get('page_matches')]
            page_boosted.sort(
                key=lambda h: (
                    h['page_matches'],
                    1 if '|' in (h['chunk'].get('content') or '') else 0,
                    h['relevance']['anchor_matches'],
                    h['score'],
                ),
                reverse=True,
            )
            for h in page_boosted[:max(3, len(req_pages) * 3)]:
                h['relevance']['lexical_matches'] += h['page_matches'] * 2
                h['relevance']['page_matches'] = h['page_matches']
        hits.sort(key=lambda h:(h['relevance']['anchor_matches'],h['relevance']['lexical_matches'],h['score']),reverse=True)
        _search_diagnostics.set({'status':'matched' if hits else 'below_relevance' if candidate_count else 'no_match',
                                 'candidate_chunks':candidate_count,'relevant_chunks':len(hits)})
        # All candidate documents were checked before reading. Recheck every
        # dependency after the bounded read, before any passage can leave it.
        # No policy/grant cache survives this call or a publication boundary.
        if not _revalidated_by_caller:
            current_access().revalidate()
        return spread(hits, query, top_k)


def _hit_searchable_text(hit: dict) -> str:
    doc = hit.get("doc") or {}
    return (document_name(doc) + " " + str((hit.get("chunk") or {}).get("content") or "")).lower()


def _starts_mid_table(hit: dict) -> bool:
    content = str((hit.get("chunk") or {}).get("content") or "")
    for line in content.splitlines():
        clean = line.strip()
        if not clean:
            continue
        if clean.startswith("#") or re.match(r"^page-\d+-table-\d+$", clean, re.I):
            return False
        return "|" in clean and bool(re.search(r"\d", clean))
    return False


def subjects(query: str, hits: list[dict]) -> list[str]:
    """The names (NG, Xn, SCU2050 ...) the question mentions that some candidate passage or its authorized document name also mentions, in the order asked."""
    out = []
    for word in re.findall(r"[A-Za-z][A-Za-z0-9]+", query):
        low = word.lower()
        if low in STOPWORDS or low in out:
            continue
        pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(low) + r"(?![A-Za-z0-9])")
        if any(pattern.search(_hit_searchable_text(h)) for h in hits):
            out.append(low)
    return out[:MAX_SUBJECTS]


def spread(hits: list[dict], query: str, top_k: int) -> list[dict]:
    """The best passages, but at least PER_SUBJECT for each name the question mentions: a question comparing NG with Xn must reach both, even when
    the passages of one are the closer match for every word of the question."""
    chosen = list(hits[:top_k])
    names = subjects(query, hits)
    has = lambda h, n: re.search(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", _hit_searchable_text(h)) is not None
    if len(names) >= 2:
        for n in names:
            missing = PER_SUBJECT - sum(1 for h in chosen if has(h, n))
            if missing <= 0:
                continue
            extra = [h for h in hits[top_k:] if has(h, n)][:missing]
            for add in extra:
                # make room by dropping the lowest-ranked passage that no subject needs
                drop = next((h for h in reversed(chosen) if not any(has(h, m) and sum(1 for c in chosen if has(c, m)) <= PER_SUBJECT for m in names)), None)
                if drop is None:
                    break
                chosen.remove(drop)
                chosen.append(add)
    # If a selected passage starts mid-table across a chunk split, include its
    # already-authorized immediate predecessor chunk (same doc & revision) when present in hits.
    chosen_keys = {(h["doc"].get("_source_key"), h["doc"].get("revision_id"), h["chunk"].get("chunk_index")) for h in chosen}
    by_chunk = {(h["doc"].get("_source_key"), h["doc"].get("revision_id"), h["chunk"].get("chunk_index")): h for h in hits}
    protected = set()
    for h in list(chosen):
        ci = h["chunk"].get("chunk_index")
        if not isinstance(ci, int) or ci <= 0 or not _starts_mid_table(h):
            continue
        pred_key = (h["doc"].get("_source_key"), h["doc"].get("revision_id"), ci - 1)
        if pred_key in chosen_keys or pred_key not in by_chunk:
            continue
        pred = by_chunk[pred_key]
        cur_key = (h["doc"].get("_source_key"), h["doc"].get("revision_id"), ci)
        protected.add(cur_key)
        protected.add(pred_key)
        if len(chosen) < top_k:
            chosen.append(pred)
            chosen_keys.add(pred_key)
        else:
            drop = next(
                (
                    c for c in reversed(chosen)
                    if (c["doc"].get("_source_key"), c["doc"].get("revision_id"), c["chunk"].get("chunk_index")) not in protected
                    and (len(names) < 2 or not any(has(c, m) and not has(pred, m) and sum(1 for x in chosen if has(x, m)) <= PER_SUBJECT for m in names))
                ),
                None,
            )
            if drop is not None:
                chosen.remove(drop)
                chosen_keys.discard((drop["doc"].get("_source_key"), drop["doc"].get("revision_id"), drop["chunk"].get("chunk_index")))
                chosen.append(pred)
                chosen_keys.add(pred_key)
    if len(names) >= 2 or protected:
        chosen.sort(
            key=lambda h: (
                (h.get("relevance") or {}).get("anchor_matches", 0),
                (h.get("relevance") or {}).get("lexical_matches", 0),
                h.get("score", 0.0),
            ),
            reverse=True,
        )
    return chosen


def location(collection: str, p: dict[str, Any]) -> str:
    loc=p.get('location') or {}
    pages=loc.get('pages') or ([loc['page']] if type(loc.get('page')) is int else [])
    if pages and all(type(v) is int and v>0 for v in pages):return '第 '+ '、'.join(map(str,sorted(set(pages))))+' 頁'
    if collection == "ai_km_knowledge_v1" and p.get("source_sheet"):
        return f"{p['source_sheet']}{'・' + str(p['source_cell_range']) if p.get('source_cell_range') else ''}"
    return f"第 {int(p.get('chunk_index') or 0) + 1} 段"
