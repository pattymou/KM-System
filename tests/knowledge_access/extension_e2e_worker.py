"""Stdio bridge to the real zone API/RAG for controlled browser E2E tests.

By default no socket, real account, persistent store or external service is used.
The explicit private-input integration mode retains the live authority, source
gates and normal model registry, and is labelled as internal, never Owner UI.
Only identity authority, model completion and storage infrastructure are fixtures;
the API, receipts, history selection, retrieval, routing and source gates run.
"""
from dataclasses import replace
import json
import logging
import os
import re
import sys
from types import SimpleNamespace
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models

from src.csit_access import ResourceRef
from src.knowledge_access import AccessContext, AccessDenied, knowledge_scope
from src.knowledge_sources import require_reference
from src.km_permissions import Permissions
from src.zone_pages.catalog import ZoneCatalog
from src.web_api import zone_routes as routes, llm_profiles
from test_authority import fixture_context, subject, policy
from test_conversation_stability import Redis as BaseRedis

logging.disable(logging.INFO)
ORIGINAL_CATALOG=routes._catalog
ORIGINAL_REGISTRY=llm_profiles.get_registry


class MemoryRedis(BaseRedis):
    def rpush(self, key, value):self.data.setdefault(key, []).append(value)
    def expire(self, key, ttl):self.expires[key]=ttl
    def lrange(self, key, start, end):return self.data.get(key, [])[start:end+1]


class ImmediatePool:
    def submit(self, fn, *args, **kwargs):return fn(*args, **kwargs)


class Bridge:
    def __init__(self):
        self.redis=MemoryRedis();self.policies={};self.docs=[];self.calls=[];self.searches=[]
        self.who=replace(subject('RD-A','CsitStaff'),km_role='Admin');self.permissions=Permissions.verified(self.who,{'role':'admin'})
        self.owner={'user_id':'synthetic-e2e','instance_id':'da40'}
        self.qdrant=QdrantClient(':memory:');self.collection='controlled_extension_e2e'
        self.qdrant.create_collection(self.collection,vectors_config=models.VectorParams(size=3,distance=models.Distance.COSINE))
        points=[]
        for name,value,department in [('ORION-47',12,'RD-A'),('VEGA-82',18,'RD-A'),('PRIVATE-X99',99,'RD-B')]:
            did=str(uuid.uuid5(uuid.NAMESPACE_DNS,'extension-e2e:'+name));ref=ResourceRef(did,1,'EquipmentAttachment',did)
            self.policies[did,1,ref.source_type]=policy(ref,owningDepartment=department)
            text=f'{name} 用途為參考驗證。模擬量測結果：{value} dBm。限制：僅供模擬，沒有正式測試判定。'
            if department=='RD-B':text+=' FOREIGN_SOURCE_SENTINEL'
            payload={'document_id':did,'source_entity_id':did,'document_version':1,'source_type':ref.source_type,
                     'doc_name':name+' 設備文件','source_name':name+'.pdf','topic_zone':'設備儀器專區',
                     'index_state':'Active','content':text,'chunk_index':0}
            self.docs.append({'name':name,'ref':ref,'text':text,'title':payload['doc_name']})
            points.append(models.PointStruct(id=did,vector=[1.,0.,0.],payload=payload))
        self.qdrant.upsert(self.collection,points)
        self.template,self.authority=fixture_context(self.who,self.policies)
        self.catalog=ZoneCatalog(self.qdrant,lambda _: [[1.,0.,0.]],sources=((self.collection,None,'content',()),),ttl=0)
        search=self.catalog.search
        def observed_search(*args,**kwargs):
            hits=search(*args,**kwargs);self.searches.append({'query':args[0],'zones':args[1],'hits':[h['doc']['title'] for h in hits]});return hits
        self.catalog.search=observed_search
        self.question=''
        routes._redis=lambda:self.redis;routes._catalog=lambda:self.catalog;routes._pool=ImmediatePool()
        routes._feedback_enabled=lambda:False
        routes._stats=lambda complete:SimpleNamespace(consult=lambda *a:(_ for _ in ()).throw(AssertionError('Document request entered report statistics')))
        llm_profiles.get_registry=lambda:SimpleNamespace(complete_for=lambda *a,**kw:(self.complete,None))
        self.app=FastAPI();self.app.include_router(routes.router)

        @self.app.middleware('http')
        async def verified_test_context(request, call_next):
            context=self.context();request.state.km_identity={'sub':self.owner['user_id'],'instance_id':'da40','role':self.permissions.km_role}
            with knowledge_scope(context):return await call_next(request)

        @self.app.exception_handler(AccessDenied)
        async def denied(request, exc):return JSONResponse({'detail':str(exc)},status_code=403)

        @self.app.get('/api/auth/me')
        def me():return {'user_id':self.owner['user_id'],'instance_id':'da40','role':self.permissions.km_role,'permissions':self.permissions.public()}

        @self.app.get('/api/knowledge/sources/{kind}/{did}/{version}')
        def source(kind:str,did:str,version:int):
            doc=next((d for d in self.docs if d['ref'].document_id==did and d['ref'].version==version and d['ref'].source_type==kind),None)
            ref=doc['ref'] if doc else ResourceRef(did,version,kind,did);require_reference(ref)
            if doc is None:raise AccessDenied('KM_SOURCE_ACCESS_DENIED')
            return {'document':{'title':doc['title'],'source_label':'受測來源','publisher':'受測來源','revision_id':did+':v'+str(version),
                                'detail_url':'/api/e2e/docs/'+did+'/detail','chunks_url':'/api/e2e/docs/'+did+'/chunks'}}

        @self.app.get('/api/e2e/docs/{did}/{part}')
        def source_part(did:str,part:str):
            doc=next(d for d in self.docs if d['ref'].document_id==did);require_reference(doc['ref'])
            return {'versions':[{'version_label':'v1','analysis_eligible':True}]} if part=='detail' else {'chunks':self.source_chunks(doc)}

        self.client=TestClient(self.app,raise_server_exceptions=False)

    def context(self):
        context=None
        def resolve(who,key,revision):return self.authority.grant(who,context.references[key,revision],key,revision)
        context=AccessContext(self.who,self.authority.verify,resolve,permissions=self.permissions)
        return context

    def complete(self,messages):
        text=messages[-1]['content'];question=text.rsplit('本輪問題：',1)[-1]
        self.calls.append({'question':question,'provided_context':text,'kind':'answer' if text.startswith('資料：') else 'planning'})
        if not text.startswith('資料：'):return json.dumps({'category':'enterprise_knowledge','operation':'unknown','query_rewrites':[]})
        match=re.search(r'模擬量測結果：(\d+) dBm',text)
        if not match:raise AssertionError('No retrieved evidence reached model')
        if re.search(r'該文件|同一份文件',question):return '模擬量測結果為 '+match[1]+' dBm，僅供模擬。[S1]'
        suggestion='請整理該文件的模擬量測結果並說明其限制' if 'ORION-47' in question else '請列出同一份文件的模擬數據與限制'
        return '用途為參考驗證。[S1]\n追問：'+suggestion

    def source_chunks(self,doc):return [{'location_label':'索引段落','content':doc['text']}]

    def rpc(self,message):
        if message.get('command')=='init':
            return {'mode':'CONTROLLED_API_RAG_E2E_NOT_OWNER','documents':[{'title':d['title'],'name':d['name']} for d in self.docs[:2]],
                    'foreign_reference':{'source_type':'EquipmentAttachment','document_id':self.docs[2]['ref'].document_id,'version':1}}
        if message.get('command')=='metrics':return {'model_calls':self.calls,'searches':self.searches}
        method=message.get('method','GET');path=message['path'];body=message.get('body')
        if method=='POST' and path.endswith('/agent'):self.question=(body or {}).get('question','')
        response=self.client.request(method,path,json=body if method!='GET' else None)
        try:data=response.json()
        except ValueError:data={'error':response.text[:1000]}
        return {'status':response.status_code,'body':data}


class AuthorizedContextBridge(Bridge):
    """Optional read-only integration with an existing admitted Owner context.

    This is not an HTTP login or a borrowed session. Private approved subject
    input, live central eligibility, DEV admission and every source gate apply.
    Redis receipts stay in test memory; the normal model registry is retained.
    """
    def __init__(self, filename):
        super().__init__()
        from src.csit_access import authority_client
        from src.knowledge_access import Principal
        from src.central_identity import instance_policy, user_id
        self.authority.close();self.qdrant.close()
        with open(filename) as stream:self.config=json.load(stream)
        stamp=self.config['expected_subject_stamp'];self.authority=authority_client()
        value=self.authority.km_access(stamp[2])
        self.who=Principal(stamp[1],stamp[2],value['account'],value['department'],frozenset([value['identityCategory']]),
            value['securityVersion'],value['csitAuthorizationVersion'] if value['csitAccessActive'] else value['kmAuthorizationVersion'],
            value['kmRole'],value['kmAuthorizationVersion'])
        assert self.authority.verify(self.who) and user_id(self.who)==self.config['expected_owner']['user_id']
        self.instances,self.receipt=instance_policy(self.who);self.owner=self.config['expected_owner']
        assert self.owner['instance_id'] in self.instances
        self.permissions=Permissions.verified(self.who,{'role':self.who.km_role.lower()})
        self.catalog=ORIGINAL_CATALOG();routes._catalog=lambda:self.catalog
        llm_profiles.get_registry=ORIGINAL_REGISTRY
        search=self.catalog.search
        def observed_search(*args,**kwargs):
            hits=search(*args,**kwargs);self.searches.append({'query':args[0],'zones':args[1],'hits':[h['doc']['title'] for h in hits]});return hits
        self.catalog.search=observed_search
        self.docs=[];self.completed={}
        from src.csit_integration_v1.zones import search_names
        from src.knowledge_access import current_access
        with knowledge_scope(self.context()):
            docs=self.catalog.documents(search_names('equipment'))
            for spec in self.config['documents']:
                doc=next(d for d in docs if d['title']==spec['title'])
                ref=current_access().references[doc['_source_key'],doc['revision_id']]
                self.docs.append({'title':doc['title'],'name':spec['name'],'ref':ref,'question':spec['question']})

    def context(self):
        from src.central_identity import instance_policy
        context=None
        def verify(who):return who==self.who and self.authority.verify(who) and instance_policy(who)==(self.instances,self.receipt)
        def resolve(who,key,revision):return self.authority.grant(who,context.references[key,revision],key,revision)
        def zones(key,revision,ref):return self.catalog.source_zones(key,ref,self.authority.publication.compilation(ref))
        context=AccessContext(self.who,verify,resolve,permissions=self.permissions,resolve_zones=zones,deployment_receipt=self.receipt)
        assert verify(self.who)
        return context

    def source_chunks(self,doc):
        from src.csit_integration_v1.zones import search_names
        current=next(d for d in self.catalog.documents(search_names('equipment')) if d['revision_id'].split(':v')[0]==doc['ref'].document_id)
        chunks,_=self.catalog.chunks(current,count=1,bounded=True)
        return chunks

    def rpc(self,message):
        if message.get('command')=='init':
            return {'mode':'INTERNAL_AUTHORIZED_CONTEXT_API_RAG_E2E_NOT_OWNER','documents':[{k:d[k] for k in ('title','name','question')} for d in self.docs],'foreign_reference':None}
        result=super().rpc(message)
        if result.get('body',{}).get('status')=='completed' and result['body'].get('task_id'):
            self.completed[result['body']['task_id']]=result['body']
            self.calls=[{'question':v['question'],'kind':'actual_model','call':call} for v in self.completed.values() for call in v.get('model_calls',[])]
        return result


if __name__=='__main__':
    bridge=AuthorizedContextBridge(os.environ['KM_E2E_AUTHORIZED_INPUT']) if os.getenv('KM_E2E_AUTHORIZED_INPUT') else Bridge()
    for line in sys.stdin:
        try:
            message=json.loads(line);value=bridge.rpc(message)
            print('RPC_RESULT='+json.dumps({'id':message['id'],'result':value},ensure_ascii=False),flush=True)
        except Exception as exc:
            import traceback;traceback.print_exc(file=sys.stderr)
            print('RPC_RESULT='+json.dumps({'id':message.get('id'),'error':str(exc)}),flush=True)
