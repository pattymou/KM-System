"""Global search/export positive paths and source/owner revocation boundaries."""
import asyncio
import json
import os
import tempfile
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch
from fastapi import FastAPI, HTTPException, Response
from fastapi.testclient import TestClient
from src.csit_access import ResourceRef, policy_hash
from src.knowledge_access import current_access, knowledge_scope, AccessDenied
from src.zone_pages.agent import TaskStore
from test_authority import fixture_context,policy,subject

with patch.dict(os.environ,{'KM_INSTANCE_ID':'da40'}):
    from src.web_api import source_search, SearchRequest
    from src.km_export import service
from src.km_export.spec import ExportSpec
from src.km_export.store import ExportSettings,ExportStore

SPEC={'format':'md','title':'Own report','sections':[{'heading':'Source','paragraphs':['OWN ANSWER'],'sources':['Own']} ]}


class SearchExportTests(unittest.TestCase):
    def setUp(self):
        self.ref=ResourceRef(str(uuid.uuid4()),1,'TestReport')
        self.policies={(self.ref.document_id,1,'TestReport'):policy(self.ref)}
        self.context,client=fixture_context(subject(),self.policies);self.addCleanup(client.close)
        self.context.register('own','v1',self.ref)
        self.memory={};self.redis=SimpleNamespace(get=self.memory.get,set=lambda k,v,ex:self.memory.update({k:v}))
        self.store=TaskStore(self.redis);self.who={'user_id':'local','instance_id':'da40'}
        self.request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'local','instance_id':'da40'}))
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.export=ExportStore(ExportSettings(directory=__import__('pathlib').Path(self.tmp.name)))
        self.enter= self.context
        self.addCleanup(patch.stopall)
        patch.object(source_search.zones,'_redis',return_value=self.redis).start()
        patch.object(service,'_task_store',return_value=self.store).start()
        patch.object(service,'_store',return_value=self.export).start()
        service._limiter.__init__()

    def revoke(self):
        p=self.policies[self.ref.document_id,1,'TestReport'];p['isRevoked']=True;p['policyHash']=policy_hash(p)

    def save_answer(self):
        current_access().require('own','v1')
        self.store.save('answer',{'task_id':'answer','owner':self.who,'status':'completed','answer_main':'OWN ANSWER','question':'Own question','citations':[{'source':'Own'}]})

    def export_client(self, global_routes=False):
        app=FastAPI();app.include_router(service.router)
        if global_routes:
            from src.web_api import app as original
            paths={'/search','/tasks/{task_id}','/category-relevance','/api/source-categories','/analyze-question'}
            from fastapi import APIRouter
            app.include_router(APIRouter(routes=[r for r in original.routes if getattr(r,'path',None) in paths]))
        async def authorized():
            with knowledge_scope(self.context):
                yield
                current_access().revalidate()
        app.dependency_overrides[service.source_authorization]=authorized
        @app.middleware('http')
        async def identity(request,call_next):
            request.state.km_identity=self.request.state.km_identity
            try:return await call_next(request)
            except AccessDenied:return __import__('starlette.responses',fromlist=['JSONResponse']).JSONResponse({'detail':'denied'},403)
        return TestClient(app)

    def test_sources_search_runs_with_real_owner_and_reauthorizes_cache(self):
        def search(*a,**kw):
            current_access().require('own','v1')
            return [{'doc':{'title':'Own','revision_id':'v1'},'chunk':{'location_label':'line1','content':'OWN TEXT'}}]
        patch.object(source_search.zones,'_catalog',return_value=SimpleNamespace(search=search)).start()
        patch.object(source_search.zones,'_pool',SimpleNamespace(submit=lambda f,*a:f(*a))).start()
        with knowledge_scope(self.context):
            body=SearchRequest(query='Widget',sources_only=True,user_id='forged-owner')
            result=asyncio.run(source_search.submit(body,self.request,Response()))
            saved=asyncio.run(source_search.fetch(result['task_id'],self.request,Response()))
            self.assertEqual(saved['sources'][0]['content'],'OWN TEXT')
            self.assertEqual(json.loads(self.redis.get('source-search-owner:'+result['task_id'])),self.who)
            self.assertEqual(asyncio.run(source_search.submit(body,self.request,Response()))['task_id'],result['task_id'])
            self.revoke()
            with self.assertRaises(AccessDenied):asyncio.run(source_search.fetch(result['task_id'],self.request,Response()))

    def test_global_http_routes_share_source_authorization_and_preserve_shapes(self):
        def search(*a,**kw):
            current_access().require('own','v1')
            return [{'doc':{'title':'WiFi Own','revision_id':'v1'},'score':0.9,
                     'chunk':{'location_label':'line1','content':'OWN TEXT'}}]
        patch.object(source_search.zones,'_catalog',return_value=SimpleNamespace(search=search,documents=lambda _:[{'title':'WiFi Own'}])).start()
        patch.object(source_search.zones,'_pool',SimpleNamespace(submit=lambda f,*a:f(*a))).start()
        with self.export_client(global_routes=True) as client:
            response=client.post('/search',json={'query':'Widget','sources_only':True,'user_id':'spoofed'})
            self.assertEqual(response.status_code,200,response.text)
            task=response.json()['task_id']
            self.assertEqual(client.get('/tasks/'+task).json()['sources'][0]['content'],'OWN TEXT')
            self.assertEqual(client.post('/category-relevance',json={'query':'Widget'}).status_code,200)
            self.assertEqual(client.post('/analyze-question',json={'query':'Widget'}).status_code,200)
            categories=client.post('/api/source-categories',json={'sources':['WiFi Own','Hidden Foreign']})
            self.assertEqual(categories.status_code,200,categories.text)
            self.assertEqual(categories.json()['source_categories']['Hidden Foreign'],'Unknown')
            self.assertEqual(client.delete('/tasks/'+task).status_code,200)
            self.assertEqual(client.get('/tasks/'+task).json()['status'],'cancelled')

    def test_search_engine_facade_uses_authorized_passages_and_existing_answer_contract(self):
        from src.search import SearchEngine
        doc={'title':'Own','revision_id':'v1','_source_key':'own','publisher':'fixture','analysis_eligible':True}
        def search(*a,**kw):
            current_access().require('own','v1')
            return [{'doc':doc,'score':1,'chunk':{'location_label':'line1','content':'OWN TEXT'}}]
        patch.object(source_search.zones,'_catalog',return_value=SimpleNamespace(search=search)).start()
        patch.object(source_search.zones,'_complete',return_value=lambda _:'OWN TEXT [S1]').start()
        patch.object(source_search.zones,'_stats',return_value=None).start()
        with knowledge_scope(self.context):
            result=object.__new__(SearchEngine).search('Widget',mode='basic')
        self.assertIn('OWN TEXT',result['answer'])
        self.assertEqual(result['sources'][0]['doc_name'],'Own')

    def test_other_account_cannot_fetch_or_cancel_task(self):
        self.redis.set('source-search-owner:answer',json.dumps(self.who),ex=10)
        self.request.state.km_identity={'sub':'other','instance_id':'da40'}
        with knowledge_scope(self.context):
            for f,args in [(source_search.fetch,('answer',self.request,Response())),(source_search.cancel,('answer',self.request))]:
                with self.assertRaises(HTTPException) as caught:asyncio.run(f(*args))
                self.assertEqual(caught.exception.status_code,404)

    def test_export_uses_server_answer_then_live_checks_plan_build_download(self):
        calls=[]
        def plan(*a,**kw):calls.append(kw);return ExportSpec.model_validate(SPEC)
        with knowledge_scope(self.context):self.save_answer()
        with patch.object(service,'plan',side_effect=plan),patch.object(service,'_llm_complete',return_value=Mock()),self.export_client() as client:
            p=client.post('/api/export/plan',json={'task_id':'answer','answer':'FORGED FOREIGN TEXT'},headers={'x-km-export':'1'})
            self.assertEqual(p.status_code,200,p.text)
            self.assertEqual(calls[0]['answer'],'OWN ANSWER')
            spec=p.json()['spec'];spec['title']='Selected title';spec['sections'][0]['heading']='Edited heading'
            b=client.post('/api/export/build',json={'plan_id':p.json()['plan_id'],'spec':spec},headers={'x-km-export':'1'})
            self.assertEqual(b.status_code,201,b.text)
            url='/api/export/files/'+b.json()['file_id']
            self.assertEqual(client.get(url).status_code,200)
            self.revoke()
            self.assertEqual(client.get(url).status_code,403)
            self.assertEqual(client.post('/api/export/build',json={'plan_id':p.json()['plan_id'],'spec':spec},headers={'x-km-export':'1'}).status_code,403)

    def test_revoke_stops_before_planner_and_missing_task_has_no_model_fallback(self):
        with knowledge_scope(self.context):self.save_answer()
        planner=Mock()
        with patch.object(service,'plan',planner),self.export_client() as client:
            self.assertEqual(client.post('/api/export/plan',json={'answer':'UNTRUSTED'},headers={'x-km-export':'1'}).status_code,403)
            self.revoke()
            self.assertEqual(client.post('/api/export/plan',json={'task_id':'answer'},headers={'x-km-export':'1'}).status_code,403)
        planner.assert_not_called()

    def test_tampered_plan_content_and_other_owner_are_denied(self):
        with knowledge_scope(self.context):
            current_access().require('own','v1')
            self.store.save('plan',{'kind':'export_plan','owner':self.who,'status':'completed','spec':SPEC})
        with self.export_client() as client:
            spec=json.loads(json.dumps(SPEC));spec['sections'][0]['paragraphs']=['FORGED']
            self.assertEqual(client.post('/api/export/build',json={'plan_id':'plan','spec':spec},headers={'x-km-export':'1'}).status_code,403)
            self.request.state.km_identity={'sub':'other','instance_id':'da40'}
            self.assertEqual(client.post('/api/export/build',json={'plan_id':'plan','spec':SPEC},headers={'x-km-export':'1'}).status_code,404)
