"""Read-only composition of existing CSIT, WiFi package and outside digest APIs.

No new catalogue/database: classifications, counts and search scopes are built
from the current instance's readable records for this request only.
"""
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from urllib.parse import quote,urlsplit
import ipaddress
import re
import time
import uuid
import logging
from fastapi import APIRouter,HTTPException,Query,Request,Response
from pydantic import BaseModel,Field,ConfigDict
from starlette.concurrency import run_in_threadpool
from ..knowledge_access import AccessDenied,_context,source_context,knowledge_scope,current_access
from ..csit_integration_v1.zones import ZONE_BY_ID,PAGE_KEY,UNCLASSIFIED,search_names
from ..zone_pages.classification import DIMENSIONS,SOURCE_LABELS,project,matches,facets,values
from ..zone_pages import views
from . import zone_routes as csit, wifi8_routes as wifi

router=APIRouter(prefix='/api/knowledge',tags=['Knowledge browsing'])
PAGE_IDS={PAGE_KEY.get(key,key):key for key in ZONE_BY_ID}
PAGE_IDS.update({'all':'all','wifi':'wifi','cpe':'mobile','smallcell':'mobile'})


def _snapshot_owner(identity):
    return {'user_id': identity['sub'], 'instance_id': identity['instance_id']}


def _save_catalog_snapshot(identity, result, key):
    # Reuse the existing owner-bound result store and complete source manifest.
    # Browsers retain only the opaque receipt, never an unchecked local copy.
    if _context.get() is None or len(key) > 2048:
        return
    from ..zone_pages.agent import TaskStore
    try:
        receipt = 'catalog-' + uuid.uuid4().hex
        TaskStore(csit._redis()).save(receipt, {'owner': _snapshot_owner(identity),
            'kind': 'knowledge_catalog', 'created_at': time.time(), 'catalog_key': key, 'payload': dict(result)})
        result['snapshot_id'] = receipt
    except AccessDenied:
        raise
    except Exception:
        logging.getLogger(__name__).info('Catalogue snapshot unavailable; serving freshly authorized data')


@router.get('/catalog/snapshot/{receipt}')
async def catalog_snapshot(receipt: str, request: Request, response: Response, catalog_key: str=Query(max_length=2048)):
    identity = _identity(request)
    if not re.fullmatch(r'catalog-[0-9a-f]{32}', receipt):
        raise HTTPException(404, 'Unknown catalogue snapshot')
    def work():
        from ..zone_pages.agent import TaskStore
        with knowledge_scope(source_context(identity)):
            saved = TaskStore(csit._redis()).get(receipt, owner=_snapshot_owner(identity))
            if not saved or saved.get('kind') != 'knowledge_catalog' or saved.get('catalog_key') != catalog_key:
                raise HTTPException(404, 'Unknown catalogue snapshot')
            age = max(0, time.time()-saved['created_at'])
            if age > 600:
                raise HTTPException(410, 'Catalogue snapshot expired')
            current_access().revalidate()
            return {**saved['payload'], 'snapshot_id': receipt, 'snapshot_age': age}
    try:
        result = await run_in_threadpool(work)
    except HTTPException:
        raise
    except AccessDenied as exc:
        code = 403 if str(exc).startswith('KM_SUBJECT_') else 409
        raise HTTPException(code, 'Catalogue authorization changed') from None
    except RuntimeError:
        raise HTTPException(503, 'Catalogue authorization unavailable') from None
    except Exception:
        logging.getLogger(__name__).info('Catalogue snapshot unavailable')
        raise HTTPException(503, 'Catalogue snapshot unavailable') from None
    response.headers['Cache-Control'] = 'private, no-store'
    return result


class Filters(BaseModel):
    model_config=ConfigDict(extra='forbid')
    domain:str=Field(default='',max_length=200)
    topic:str=Field(default='',max_length=200)
    model:str=Field(default='',max_length=200)
    test_item:str=Field(default='',max_length=200)
    document_type:str=Field(default='',max_length=200)
    knowledge_source:str=Field(default='',max_length=200)
    technology:str=Field(default='',max_length=200)


class SearchBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
    query:str=Field(min_length=1,max_length=500)
    zone:str=Field(default='all',max_length=40)
    source_group:str=Field(default='',max_length=40)
    mode:str=Field(default='hybrid',pattern='^(keyword|semantic|hybrid|graph)$')
    filters:Filters=Field(default_factory=Filters)
    include_history:bool=False
    top_k:int=Field(default=10,ge=1,le=30)


def _identity(request):
    identity=wifi._identity(request)
    if identity.get('anonymous') or identity.get('instance_id') not in {'dev','test','da40','rd2'}:
        raise HTTPException(401,'KM instance authorization required')
    return identity


def _zone(value):
    if value not in PAGE_IDS:raise HTTPException(404,'no such knowledge zone')
    key=PAGE_IDS[value]
    ids=list(ZONE_BY_ID) if key=='all' else [key]
    names=list(dict.fromkeys(n for z in ids for n in search_names(z)))
    if key in {'all','verification'}:names.append(UNCLASSIFIED[1])
    return key,names


def _group(value):
    if value and value not in SOURCE_LABELS:raise HTTPException(422,'unknown source group')
    return value


def _safe_url(value):
    if not isinstance(value,str) or len(value)>2000:return None
    try:
        p=urlsplit(value)
        if p.scheme!='https' or not p.hostname or p.username or p.password:return None
        if p.hostname=='localhost' or p.hostname.endswith(('.local','.internal')):return None
        try:
            if not ipaddress.ip_address(p.hostname).is_global:return None
        except ValueError:pass
        return value
    except ValueError:return None


def _public(doc):
    keys=('original_file_name','revision_id','title','publisher','document_role','document_date','version_label','analysis_eligible','summary',
          'source_group','source_kind','source_label','classification_values','detail_url','chunks_url','download_url','origin_url','source_note')
    return {k:doc[k] for k in keys if k in doc}


def _csit_documents(names):
    docs=csit._catalog().documents(names);unique={}
    for doc in docs:
        ref=current_access().references[doc['_source_key'],doc['revision_id']]
        key=(ref.source_type,ref.document_id,ref.version)
        group='csit_report' if ref.source_type=='TestReport' else 'csit_document'
        zone_id=next((z for z in ZONE_BY_ID if doc.get('topic_zone') in search_names(z)), 'verification')
        page=PAGE_KEY.get(zone_id,zone_id)
        url='/api/zones/'+page+'/documents/'+quote(doc['revision_id'],safe='')
        projected={**doc,'source_group':group,'source_kind':'csit','source_label':SOURCE_LABELS[group],
                   'detail_url':url,'chunks_url':url+'/chunks?count=8','download_url':url+'/download',
                   'source_note':'來源權限由 CSIT 即時判定；分類標籤不代表授權。','_zone_id':zone_id,'_representations':[doc]}
        if key in unique:
            unique[key]['_representations'].append(doc)
            for field,_ in DIMENSIONS:
                old=unique[key].setdefault('classification_values',{})
                old[field]=values(old.get(field),doc.get('classification_values',{}).get(field))
        else:unique[key]=projected
    return list(unique.values())


def _external_zone(metadata):
    # Existing adapters are WiFi sources unless their source metadata explicitly
    # supplies another supported zone. Classification can only narrow an ACL.
    from ..csit_integration_v1.zones import zone_id_for_name
    value=metadata.get('topic_zone')
    return zone_id_for_name(value) if value else 'wifi'


def _external_documents(key,history):
    context=_context.get()
    external_rd = context is not None and context.permissions is not None and context.permissions.external
    if external_rd:
        import os
        if not os.getenv('KM_EXTERNAL_SHARING_POLICY_FILE'):
            return [], {'status':'denied','label':'外部技術來源尚缺逐筆共享核准與 lineage（KM_EXTERNAL_SHARING_UNCONFIRMED）'}
    if key not in {'all','wifi','mobile','broadband'}:return [],{'status':'not_configured','label':'此專區尚無核准外部來源'}
    documents=[];state={'status':'ok','label':SOURCE_LABELS['external']}
    try:
        importer=wifi._importer()
        for doc in wifi._documents(importer):
            # Never relabel CSIT or explicitly restricted data as outside news.
            if doc.get('source_system')=='CSIT' or doc.get('source_type') in {'TestReport','DocumentLibraryFile','VendorFile','EquipmentAttachment','VerificationApplicationAttachment'}:continue
            if doc.get('visibility') in {'private','department','restricted'}:continue
            if not history and not doc.get('analysis_eligible'):continue
            rid=doc['revision_id'];url='/api/wifi8/documents/'+quote(rid,safe='')
            documents.append({**doc,'source_group':'external','source_kind':'wifi_package','source_label':'外部技術文件（既有匯入）',
                'summary':doc.get('summary') or '', 'classification_values':project(doc,domain=ZONE_BY_ID['wifi'],source_group='external',document_type=doc.get('document_role') or '技術文件'),
                'detail_url':url,'chunks_url':url+'/chunks?count=8','origin_url':_safe_url(doc.get('source_url') or doc.get('url')),
                'source_note':'沿用目前資料區既有技術來源及讀取規則。','_zone_id':_external_zone(doc)})
    except (HTTPException,RuntimeError,OSError,ValueError):
        state={'status':'partial','label':'外部文件尚未匯入或暫時無法讀取'}
    try:
        digest=wifi.digest_feed.read_digest(wifi._wifi8_root()) or {}
        if not isinstance(digest,dict):raise ValueError('invalid outside digest')
        for item in digest.get('items') or []:
            if not isinstance(item,dict):continue
            url=_safe_url(item.get('url'))
            if not url or not isinstance(item.get('title'),str):continue
            documents.append({'revision_id':'external:'+sha256(url.encode()).hexdigest()[:24],'title':item['title'],
                'publisher':item.get('source_name') or '外部來源','document_role':'外部動態','document_date':str(item.get('published') or '')[:10],
                'version_label':'','analysis_eligible':True,'summary':str(item.get('excerpt') or item.get('summary') or '')[:4000],
                'source_group':'external','source_kind':'daily_digest','source_label':'每日擷取外部技術資訊','origin_url':url,
                'classification_values':project(item,domain=ZONE_BY_ID['wifi'],source_group='external',document_type='外部動態'),
                'source_note':wifi.digest_feed.EXTERNAL_NOTE,'_zone_id':_external_zone(item),'_analysis_text':item['title']+'\n'+str(item.get('excerpt') or '')})
        state['last_updated']=digest.get('generated_at')
    except (OSError,ValueError,TypeError):state={'status':'partial','label':'外部動態暫時無法讀取'}
    documents=[d for d in documents if d['_zone_id'] in {'wifi','mobile','broadband'} and (key=='all' or d['_zone_id']==key)]
    if external_rd:
        from ..external_sharing import authorize
        approved=[]
        for doc in documents:
            try: approved.append(authorize(doc))
            except AccessDenied: continue
        documents=approved
        if not approved: state={'status':'denied','label':'外部技術來源尚缺逐筆共享核准與 lineage（KM_EXTERNAL_SHARING_UNCONFIRMED）'}
    # The same feed article may appear through more than one configured source.
    return list({(d['source_kind'],d['revision_id']):d for d in documents}.values()),state


@contextmanager
def _readable(identity,zone,group,history=False,*,scoped_navigation=False):
    key,names=_zone(zone);_group(group);context=None;status={'scope':{'source_group':group}};docs=[]
    try:context=_context.get() or source_context(identity)
    except AccessDenied as exc:raise HTTPException(getattr(exc,'status_code',403),str(exc)) from None
    if context:
        policy=context.permissions
        if policy is not None:
            if scoped_navigation and zone=='all':
                names=list(dict.fromkeys(n for z in policy.data_zones for n in search_names('verification' if z=='csit' else z)))
                if not policy.external:names.append(UNCLASSIFIED[1])
                else:status['certification']={'status':'unavailable','label':'認證案件與報告權威資料尚未介接（KM_CERTIFICATION_AUTHORITY_UNAVAILABLE）'}
            else:policy.zone(zone)
        with knowledge_scope(context):
            context.revalidate()
            if group!='external':
                try:docs=_csit_documents(names);status['csit']={'status':'ok','label':'CSIT 權威來源'}
                except AccessDenied:
                    if group:raise
                    docs=[];status['csit']={'status':'denied','label':'CSIT 來源授權失效'}
                if group:docs=[d for d in docs if d['source_group']==group]
            if group in {'','external'}:
                external,status['external']=_external_documents(key,history);docs+=external
            yield docs,status,names
            context.revalidate()
    else:
        if not group or group=='external':docs,status['external']=_external_documents(key,history)
        yield docs,status,names


def _overview(docs,status):
    zones=[]
    cutoff=(datetime.now(timezone.utc)-timedelta(days=7)).date().isoformat()
    today=datetime.now(timezone.utc).date().isoformat()
    for key,label in ZONE_BY_ID.items():
        context=_context.get()
        if context is not None and context.permissions is not None and PAGE_KEY.get(key,key) not in context.permissions.data_zones:continue
        mine=[d for d in docs if d['_zone_id']==key]
        zones.append({'id':PAGE_KEY.get(key,key),'label':label,'current':sum(d.get('analysis_eligible',True) for d in mine),
            'history':sum(not d.get('analysis_eligible',True) for d in mine),
            'week':sum(cutoff<=str(d.get('document_date') or '')[:10]<=today for d in mine),
            'ok':status.get('csit',{}).get('status')=='ok' or key=='wifi' and status.get('external',{}).get('status')=='ok',
            'items':[_public(d) for d in sorted(mine,key=lambda d:str(d.get('document_date') or ''),reverse=True)[:8]]})
    return {'zones':zones,'sources':[{'id':g,'label':label,'count':sum(d['source_group']==g for d in docs),
            'status':('not_selected' if status.get('scope',{}).get('source_group') and status['scope']['source_group']!=g else status.get('external' if g=='external' else 'csit',{}).get('status','not_selected'))} for g,label in SOURCE_LABELS.items()]}


def _latest_updates(docs, limit):
    def stamp(doc):
        raw = str(doc.get('document_date') or doc.get('indexed_at') or '')
        try:
            value = datetime.fromisoformat(raw.replace('Z', '+00:00'))
            return value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
        except (ValueError, TypeError, OverflowError):
            return float('-inf')
    current = [d for d in docs if d.get('analysis_eligible', True)]
    return [{**_public(d), 'zone': PAGE_KEY.get(d['_zone_id'], d['_zone_id']),
             'zone_label': ZONE_BY_ID.get(d['_zone_id'], '未分類'),
             'updated_at': (d.get('document_date') or d.get('indexed_at') or None) if stamp(d) != float('-inf') else None}
            for d in sorted(current, key=stamp, reverse=True)[:limit]]


@router.get('/updates')
async def updates(request: Request, response: Response, source_group: str = '', limit: int = Query(10, ge=1, le=50)):
    """Home list only: no overview, facets or per-zone count calculations."""
    identity = _identity(request)
    def work():
        with _readable(identity, 'all', source_group, False, scoped_navigation=True) as (docs, status, _):
            result = {'items': _latest_updates(docs, limit), 'source_status': status,
                      'instance_id': identity['instance_id']}
            _save_catalog_snapshot(identity, result, request.url.path + ('?' + request.url.query if request.url.query else ''))
            return result
    try:
        result = await run_in_threadpool(work)
    except AccessDenied as exc:
        raise HTTPException(403, str(exc)) from None
    except RuntimeError:
        raise HTTPException(503, '來源暫時無法讀取，請稍後重新讀取') from None
    response.headers['Cache-Control'] = 'private, no-store'
    return result


@router.get('/catalog')
async def catalog(request:Request,response:Response,zone:str='all',source_group:str='',query:str=Query(default='',max_length=200),
                  domain:str=Query(default='',max_length=200),topic:str=Query(default='',max_length=200),model:str=Query(default='',max_length=200),
                  test_item:str=Query(default='',max_length=200),document_type:str=Query(default='',max_length=200),
                  knowledge_source:str=Query(default='',max_length=200),technology:str=Query(default='',max_length=200),
                  include_history:bool=False,page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100)):
    identity=_identity(request)
    selected=Filters(domain=domain,topic=topic,model=model,test_item=test_item,document_type=document_type,knowledge_source=knowledge_source,technology=technology).model_dump()
    def work():
        with _readable(identity,zone,source_group,include_history) as (docs,status,_):
            pool=[d for d in docs if (include_history or d.get('analysis_eligible',True))]
            definitions=facets(pool)
            pool=[d for d in pool if matches(d,selected) and all(t in ' '.join([str(d.get('title') or ''),str(d.get('summary') or ''),str(d.get('publisher') or ''),str(d.get('classification_values') or {})]).casefold() for t in query.casefold().split())]
            result = {'zone':{'id':PAGE_IDS[zone],'label':ZONE_BY_ID.get(PAGE_IDS[zone],'全部文件與知識分類')},'total':len(pool),'page':page,'page_size':page_size,'documents':[_public(d) for d in pool[(page-1)*page_size:page*page_size]],
                    'facets':definitions,'source_status':status,'overview':_overview(docs,status),'instance_id':identity['instance_id']}
            _save_catalog_snapshot(identity, result, request.url.path + ('?' + request.url.query if request.url.query else ''))
            return result
    try:result=await run_in_threadpool(work)
    except AccessDenied as exc:raise HTTPException(403,str(exc)) from None
    except RuntimeError:raise HTTPException(503,'來源或檢索服務暫時無法使用') from None
    response.headers['Cache-Control']='private, no-store'
    return result


def _external_search_engine(mode):
    if mode=='keyword':
        # The existing sparse index can be queried without an embedding model.
        importer=wifi._importer()
        return wifi.Wifi8Search.for_current(importer,qdrant=wifi._qdrant(),reranker=None)
    return wifi._search_engine()


@router.post('/search')
async def search(body:SearchBody,request:Request,response:Response):
    identity=_identity(request)
    if not body.query.strip():raise HTTPException(422,'搜尋關鍵字不可空白')
    def work():
        with _readable(identity,body.zone,body.source_group,body.include_history) as (docs,status,names):
            docs=[d for d in docs if matches(d,body.filters.model_dump())]
            hits=[];csit_docs=[d for d in docs if d['source_kind']=='csit']
            if csit_docs:
                mode='hybrid' if body.mode=='graph' else body.mode
                representations=[representation for d in csit_docs for representation in d.get('_representations',[d])]
                by_source={r['_source_key']:d for d in csit_docs for r in d.get('_representations',[d])}
                rows=csit._catalog().search(body.query,names,body.top_k,body.include_history,mode=mode,documents=representations)
                for hit in rows:
                    hit['doc']=by_source[hit['doc']['_source_key']]
                    hits.append({**_public(hit['doc']),'content':hit['chunk']['content'],'location_label':hit['chunk']['location_label'],
                                 'matched_by':hit.get('matched_by') or ['vector'],'score':hit['score']})
                if body.mode=='graph':
                    from ..knowledge_sources import graph_passages
                    graph_docs={d['_source_key']:{**d,'_evidence_text':'\n'.join(h['chunk']['content'] for h in rows if h['doc']['_source_key']==d['_source_key'])} for d in csit_docs if any(h['doc']['_source_key']==d['_source_key'] for h in rows)}
                    with csit._source_graph() as graph:
                        for row in graph_passages(graph,body.query,list(graph_docs.values()),limit=4):
                            d=graph_docs[row['_source_key']]
                            hits.insert(0,{**_public(d),'content':row['content'],'location_label':row['location_label'],'matched_by':['graph'],'score':1.0})
            package_docs=[d for d in docs if d['source_kind']=='wifi_package']
            if package_docs and body.mode!='graph':
                engine=_external_search_engine(body.mode)
                options=wifi.SearchOptions(top_k=body.top_k,include_history=body.include_history,revision_ids=tuple(d['revision_id'] for d in package_docs),mode=body.mode)
                mapping={d['revision_id']:d for d in package_docs}
                for row in engine.search(body.query,options).get('results',[]):
                    d=mapping.get(row.get('revision_id'))
                    if d:hits.append({**row,**_public(d)})
            if body.mode!='graph':
                for doc in (d for d in docs if d['source_kind']=='daily_digest'):
                    text=doc['title']+' '+doc['summary'];terms=body.query.casefold().split()
                    score=sum(text.casefold().count(t) for t in terms)
                    if score:hits.append({**_public(doc),'content':doc['summary'],'matched_by':['fulltext'],'score':0.001*score,'location_label':'來源標題與摘錄（未查向量或生成模型）'})
            # Fuse independent source rankings, rather than compare incompatible
            # vector/BM25 scales or let one adapter fill the whole result window.
            ranks={}
            for hit in hits:
                kind=hit['source_kind'];ranks[kind]=ranks.get(kind,0)+1
                hit['retrieval_score']=hit.get('score');hit['score']=1.0/(60+ranks[kind])
            hits.sort(key=lambda h:-h['score'])
            unique_hits={}
            for hit in hits:unique_hits.setdefault((hit['source_kind'],hit['revision_id'],hit.get('content')),hit)
            hits=list(unique_hits.values())
            return {'query':body.query,'mode':body.mode,'results':hits[:body.top_k],'source_status':status,
                    'note':'外部動態僅檢索已擷取標題與摘錄；GraphRAG 使用有授權來源的圖譜證據，不額外呼叫生成模型。'}
    try:result=await run_in_threadpool(work)
    except AccessDenied as exc:raise HTTPException(403,str(exc)) from None
    except RuntimeError:raise HTTPException(503,'來源或檢索服務暫時無法使用') from None
    response.headers['Cache-Control']='private, no-store'
    return result


class AnalysisDocument(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision_id:str=Field(min_length=1,max_length=256)
    source_kind:str=Field(pattern='^(csit|wifi_package|daily_digest)$')


class AnalysisBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
    zone:str=Field(default='all',max_length=40)
    source_group:str=Field(default='',max_length=40)
    documents:list[AnalysisDocument]=Field(min_length=1,max_length=6)


def _analysis_chunks(doc):
    if doc['source_kind']=='csit':
        return csit._catalog().chunks(doc,80,bounded=True)
    if doc['source_kind']=='wifi_package':
        total,rows=wifi._package_store(wifi._importer()).chunk_page(doc['revision_id'],1,80)
        return [{'content':p.get('content') or '', 'chunk_index':p.get('chunk_index'),
                 'location':p.get('location') or {},'location_label':p.get('location_label')} for _,p in rows],total
    return [{'content':doc.get('_analysis_text') or doc['title'],'location':{'kind':'headline_excerpt'},'chunk_index':0}],1


def _understanding(doc):
    from ..document_intelligence import understand
    rows,total=_analysis_chunks(doc);parts=[];locations=[];relations=[];offset=0;previous_end=None;read_count=0
    for row in rows:
        content=str(row.get('content') or '')
        annotations=row.get('document_intelligence') or {}
        start=annotations.get('chunk_start')
        separator='' if parts and isinstance(start,int) and start==previous_end else ('\n' if parts else '')
        offset+=len(separator);parts.append(separator+content)
        location={k:v for k,v in (row.get('location') or {}).items() if k in {'page','part','sheet','range','kind'}}
        locations.append({'start':offset,'end':offset+len(content),'kind':'indexed_chunk','chunk_index':row.get('chunk_index'),**location})
        relations.extend({**r,'quote':(r.get('evidence') or {}).get('quote')} for r in (annotations.get('relations') or []) if isinstance(r,dict))
        previous_end=start+len(content) if isinstance(start,int) else None
        offset+=len(content);read_count+=1
        if offset>=120000:break
    text=''.join(parts)
    # Parser-issued page anchors are reused only if the exact quotation still
    # occurs in the readable source. Never infer pages from a model or heading.
    precise=[]
    for row in rows:
        for fact in (row.get('document_intelligence') or {}).get('observations',[]):
            ev=fact.get('evidence') or {};quote=ev.get('quote');loc=ev.get('location') or {}
            if isinstance(quote,str) and quote and text.count(quote)==1 and loc:
                start=text.index(quote);precise.append({'start':start,'end':start+len(quote),**{k:v for k,v in loc.items() if k in {'page','part','sheet','range','kind'}}})
    cv=doc.get('classification_values') or {}
    semantic={'modelNumbers':cv.get('model') or [],'technologies':cv.get('technology') or [],'keywords':cv.get('topic') or [],
              'testItems':cv.get('test_item') or [],'relations':relations}
    if doc['source_kind']=='csit' and doc.get('summary'):semantic['summary']=doc['summary']
    result=understand(text,semantic,precise+locations)
    if total>read_count:result['coverage']['truncated']=True
    result['coverage'].update(chunks_read=read_count,total_chunks=total,input_scope='headline_excerpt' if doc['source_kind']=='daily_digest' else 'authorized_indexed_text')
    return result


@router.post('/analysis')
async def document_analysis(body:AnalysisBody,request:Request,response:Response):
    identity=_identity(request)
    def work():
        from ..document_intelligence import comparison
        with _readable(identity,body.zone,body.source_group,False) as (docs,status,_):
            selected=[]
            # Resolve every requested source before reading any text or computing
            # counts/comparisons; an inaccessible selection is never partially used.
            for choice in body.documents:
                matches=[d for d in docs if d['revision_id']==choice.revision_id and d['source_kind']==choice.source_kind and d.get('analysis_eligible',True)]
                if len(matches)!=1:raise HTTPException(404,'文件不存在、不是目前版本或無讀取權限')
                if matches[0] not in selected:selected.append(matches[0])
            output=[]
            for doc in selected:
                public=_public(doc);public['key']=doc['source_kind']+':'+doc['revision_id']
                output.append({'document':public,'analysis':_understanding(doc)})
            return {'documents':output,'comparison':comparison(output) if len(output)>1 else None,
                    'source_status':status,'generation_used':False}
    try:result=await run_in_threadpool(work)
    except AccessDenied as exc:raise HTTPException(403,str(exc)) from None
    except RuntimeError:raise HTTPException(503,'來源或文件理解服務暫時無法使用') from None
    response.headers['Cache-Control']='private, no-store'
    return result


@router.get('/sources/{source_type}/{document_id}/{version}')
async def source_document(source_type:str,document_id:str,version:int,request:Request,response:Response,page:int|None=Query(None,ge=1,le=9999)):
    """Resolve a versioned citation through the existing readable catalogue."""
    from ..csit_access import ResourceRef
    try:ref=ResourceRef(document_id,version,source_type)
    except AccessDenied:raise HTTPException(404,'來源不存在或無讀取權限') from None
    identity=_identity(request)
    def work():
        with _readable(identity,'all','',False,scoped_navigation=True) as (docs,_,__):
            for doc in docs:
                if doc['source_kind']!='csit':continue
                actual=current_access().references.get((doc['_source_key'],doc['revision_id']))
                if actual and (actual.document_id,actual.version,actual.source_type)==(ref.document_id,ref.version,ref.source_type):
                    current_access().require(doc['_source_key'],doc['revision_id'])
                    pub=_public(doc)
                    if pub.get('chunks_url'):
                        base_chunks=pub['chunks_url'].split('?',1)[0]
                        pub['full_chunks_url']=f'{base_chunks}?count=60'
                        base_doc = base_chunks[:-len('/chunks')] if base_chunks.endswith('/chunks') else ''
                        if base_doc:
                            pub['page_image_template'] = f'{base_doc}/page-image'
                        if page is not None:
                            pub['chunks_url']=f'{base_chunks}?count=12&page={page}'
                            pub['viewer_page']=page
                            if base_doc:
                                pub['page_image_url'] = f'{base_doc}/page-image?page={page}&width=1200'
                        else:
                            pub['chunks_url']=f'{base_chunks}?count=60'
                    return {'document':pub}
            raise HTTPException(404,'來源不存在或無讀取權限')
    try:result=await run_in_threadpool(work)
    except AccessDenied:raise HTTPException(403,'來源授權失效') from None
    except RuntimeError:raise HTTPException(503,'來源服務暫時無法使用') from None
    response.headers['Cache-Control']='private, no-store'
    return result


def engineering_knowledge(runs, question=''):
    """Reuse authorized catalogue, literal understanding and source GraphRAG.

    Exact model metadata is a documented association, not physical-device
    identity. Keyword related cases are labelled candidates, never merged.
    """
    from ..knowledge_access import current_access
    context=current_access();context.revalidate()
    _,names=_zone('all')
    documents=_csit_documents(names)
    external,state=_external_documents('all',False)
    models={str(r.get('dut_model') or '').strip().casefold() for r in runs}-{''}
    terms=[t.casefold() for t in re.findall(r'[A-Za-z][A-Za-z0-9_-]{2,}|[一-鿿]{2,8}',str(question)[:500])][:12]
    candidates=[]
    for doc in documents+external:
        known={str(x).strip().casefold() for x in (doc.get('classification_values') or {}).get('model',[])}
        exact=bool(models & known)
        text=(str(doc.get('title') or '')+' '+str(doc.get('summary') or '')).casefold()
        score=sum(t in text for t in terms)
        if exact or score:candidates.append((int(exact),score,doc))
    candidates.sort(key=lambda x:(-x[0],-x[1],x[2]['revision_id']))
    cases=[];representations=[];texts={};text_bytes=0;text_truncated=False
    for exact,_,doc in candidates[:6]:
        a=_understanding(doc)
        observations=[o for o in a['observations'] if o['kind'] in {'issue','solution','condition','test_result','limitation','measurement'}][:12]
        # Keep original issue/solution quotations separate: adjacency is not a
        # causal link or proof that a historical remedy succeeded.
        item={'document':_public(doc),'association':'來源型號欄明確關聯（不等於同一實體設備）' if exact else '主題相似候選（未確認設備關聯）',
            'observations':observations,'coverage':a['coverage'],'relations':a['relations'][:8],
            'cause_status':'原文記錄；因果及適用性仍待驗證'}
        cases.append(item)
        if doc.get('_representations'):representations.extend(doc['_representations'][:1])
        priority={'issue':0,'solution':1,'test_result':2,'limitation':3,'condition':4,'measurement':5}
        for o in sorted(observations,key=lambda o:priority[o['kind']])[:4]:
            quote=o['evidence']['quote'][:600]
            if text_bytes+len(quote.encode())>12000:text_truncated=True;continue
            text_bytes+=len(quote.encode())
            eid='T'+str(len(texts)+1)
            texts[eid]={'id':eid,'kind':'document_quote','source':doc['revision_id'],'source_group':doc['source_group'],
                'document':_public(doc),'association':item['association'],'observation_kind':o['kind'],'text':quote,'partial_quote':quote!=o['evidence']['quote'],
                'location':o['evidence'].get('location'),'section':o['evidence'].get('section'),
                'origin_url':doc.get('origin_url')}
    graph=[];graph_status='not_requested'
    if representations:
        try:
            graph=csit._graph_passages(' '.join(sorted(models))+' 原因 解法 多跳',representations[:6]);graph_status='ok'
        except AccessDenied:raise
        except Exception:graph_status='unavailable'
    for g in graph[:4]:
        content=str(g.get('content',''))
        if text_bytes+len(content.encode())>16000:text_truncated=True;continue
        text_bytes+=len(content.encode())
        eid='T'+str(len(texts)+1)
        texts[eid]={'id':eid,'kind':g.get('evidence_kind','graph_association'),'text':g.get('content',''),'source':g.get('revision_id'),
                    'document':next((c['document'] for c in cases if c['document']['revision_id']==g.get('revision_id')),None),
                    'source_reference':g.get('source_reference'),
                    'note':'關聯不代表已確認因果，不可據此確認根因'}
    context.revalidate()
    suggestions=[]
    for case in cases:
        for o in case['observations']:
            action={'issue':'確認原異常的測項與條件後安排重現','limitation':'優先驗證原文明列的限制條件',
                    'solution':'先確認原文處理方法的適用性，再安排對照驗證'}.get(o['kind'])
            if action:
                suggestions.append({'priority':'參考','recommendation':action,'basis':o['evidence']['quote'],
                    'run_ids':[],'source_document':case['document'],
                    'applicability':case['association']+'；原文經驗不代表已確認適用此設備或已證明因果。'})
    context.revalidate()
    return {'validation_strategy':suggestions[:6],'cases':cases,'graph_evidence':graph,'graph_status':graph_status,'external_status':state,
            'texts':texts,'text_evidence_truncated':text_truncated,'note':'只讀目前授權來源；最多六份文件與四筆圖譜證據，不重新入庫或呼叫生成模型。'}
