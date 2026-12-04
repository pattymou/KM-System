"""Global search through the existing source-authorized catalog and answer engine."""
import hashlib
import json
import uuid
from contextvars import copy_context
from types import SimpleNamespace
from fastapi import HTTPException
from ..knowledge_access import current_access, subject_stamp
from ..zone_pages.agent import TaskStore, ZoneAgent
from ..csit_integration_v1.zones import ZONE_BY_ID, UNCLASSIFIED, search_names
from . import zone_routes as zones


def hits(query, top_k=10, filters=None):
    names=list(dict.fromkeys(n for zone in ZONE_BY_ID for n in search_names(zone)))+[UNCLASSIFIED[1]]
    return zones._catalog().search(query,names,top_k=top_k,filters=filters)


def documents():
    names=list(dict.fromkeys(n for zone in ZONE_BY_ID for n in search_names(zone)))+[UNCLASSIFIED[1]]
    return zones._catalog().documents(names)


def answer_sync(query, mode='auto', top_k=None, filters=None):
    """The existing SearchEngine facade also uses the authorized retrieval path."""
    context=current_access()
    if mode not in {'auto','basic','deep','vector','hybrid'}:raise ValueError('invalid search mode')
    names=list(dict.fromkeys(n for zone in ZONE_BY_ID for n in search_names(zone)))+[UNCLASSIFIED[1]]
    catalog=zones._catalog()
    filtered=SimpleNamespace(search=lambda q,names,**kw:catalog.search(q,names,filters=filters,
                              **{**kw,'top_k':top_k or kw.get('top_k',10)}))
    complete=zones._complete()
    result=ZoneAgent(filtered,complete,stats=zones._stats(complete) if complete else None,graph_search=zones._graph_passages).answer(
        task_id=str(uuid.uuid4()),zone_label='知識庫',zone_names=names,question=query,history=[],
        owner={'user_id':context.principal.subject},file_records={},emit=lambda _:None,
        with_stats=True,with_graph=mode in {'deep','hybrid'})
    context.revalidate()
    return {**result,'answer':result.get('answer_main',''),'mode':mode,
            'sources':[{**c,'doc_name':c.get('source','')} for c in result.get('citations',[])]}


def owner(request):
    identity=request.state.km_identity
    return {'user_id':identity['sub'],'instance_id':identity['instance_id']}


def _run(task_id, body, who):
    store=TaskStore(zones._redis())
    try:
        if zones._redis().get('source-search-cancel:'+task_id):return
        names=list(dict.fromkeys(n for zone in ZONE_BY_ID for n in search_names(zone)))+[UNCLASSIFIED[1]]
        catalog=zones._catalog()
        filters=body.filters.model_dump(exclude_none=True) if body.filters else {}
        filtered=SimpleNamespace(search=lambda q,names,**kw:catalog.search(q,names,filters=filters,
                                  **{**kw,'top_k':body.top_k or kw.get('top_k',10)}))
        if body.sources_only:
            hits=filtered.search(body.query,names,top_k=body.top_k or 10)
            value={'status':'completed','answer_main':'','citations':[{'source':h['doc']['title'],'revision_id':h['doc']['revision_id'],
                  'location_label':h['chunk']['location_label'],'content':h['chunk']['content']} for h in hits]}
        else:
            complete=zones._complete()
            agent=ZoneAgent(filtered,complete,stats=zones._stats(complete) if complete else None,graph_search=zones._graph_passages)
            value=agent.answer(task_id=task_id,zone_label='知識庫',zone_names=names,question=body.query,history=[],
                owner=who,file_records={},emit=lambda _:None,with_stats=True,with_graph=body.mode in {'deep','hybrid'})
        current_access().revalidate()
        if zones._redis().get('source-search-cancel:'+task_id): return
        store.save(task_id,{**value,'task_id':task_id,'owner':who,'mode':body.mode,'query':body.query,'kind':'global_search'})
    except Exception:
        if not zones._redis().get('source-search-cancel:'+task_id):
            store.save(task_id,{'task_id':task_id,'owner':who,'status':'failed','kind':'global_search','error':'來源授權失效或搜尋暫時無法完成'})


async def submit(body, request, response):
    if not body.query.strip() or len(body.query)>2000 or body.mode not in {'auto','basic','vector','deep','hybrid'}:
        raise HTTPException(422,'invalid search query or mode')
    if body.top_k is not None and not 1<=body.top_k<=100:raise HTTPException(422,'top_k must be 1..100')
    who=owner(request);redis=zones._redis()
    # The client user_id is never an identity or cache namespace.
    cache_key='source-search:'+hashlib.sha256(json.dumps([who,subject_stamp(),body.model_dump(exclude={'user_id'})],sort_keys=True).encode()).hexdigest()
    cached=redis.get(cache_key)
    if cached:
        task_id=cached.decode() if isinstance(cached,bytes) else cached
        value=TaskStore(redis).get(task_id)
        if value and value.get('owner')==who and value.get('status')=='completed' and not redis.get('source-search-cancel:'+task_id):
            response.headers['Cache-Control']='no-store'
            return {'task_id':task_id,'status':'completed','message':'從已重新授權的快取回傳'}
    task_id=str(uuid.uuid4());redis.set(cache_key,task_id,ex=3600)
    redis.set('source-search-owner:'+task_id,json.dumps(who),ex=7200)
    zones._pool.submit(copy_context().run,_run,task_id,body,who)
    response.headers['Cache-Control']='no-store'
    return {'task_id':task_id,'status':'submitted','message':'任務已提交'}


async def fetch(task_id, request, response):
    who=owner(request);redis=zones._redis()
    raw=redis.get('source-search-owner:'+task_id)
    if raw is None or json.loads(raw)!=who:raise HTTPException(404,'task not found')
    if redis.get('source-search-cancel:'+task_id):return {'task_id':task_id,'status':'cancelled'}
    value=TaskStore(redis).get(task_id)
    response.headers['Cache-Control']='no-store'
    if value is None:return {'task_id':task_id,'status':'pending'}
    if value.get('owner')!=who or value.get('kind')!='global_search':raise HTTPException(404,'task not found')
    return {'task_id':task_id,'status':value['status'],'answer':value.get('answer_main'),
            'sources':value.get('citations',[]),'mode':value.get('mode'),'error':value.get('error')}


async def cancel(task_id, request):
    who=owner(request);redis=zones._redis();raw=redis.get('source-search-owner:'+task_id)
    if raw is None or json.loads(raw)!=who:raise HTTPException(404,'task not found')
    redis.set('source-search-cancel:'+task_id,'1',ex=7200)
    TaskStore(redis).save(task_id,{'task_id':task_id,'owner':who,'kind':'global_search','status':'cancelled'})
    return {'message':'任務已取消'}
