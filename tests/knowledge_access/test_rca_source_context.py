"""既有RCA執行器在原資料區保留來源授權；全部為無外連fixtures。"""
import os
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.knowledge_access import AccessDenied, AccessContext, current_access, knowledge_scope
from src.web_api.knowledge_boundary import source_authorization
from src.web_api import rca_routes, zone_routes
from test_authority import subject


class RcaSourceTests(unittest.TestCase):
    def test_normal_instance_worker_keeps_source_context_and_uses_existing_result_store(self):
        context=AccessContext(subject(),lambda _:True,lambda *_:None)
        @contextmanager
        def connect(): yield Mock()
        async def authority(request: __import__('starlette.requests',fromlist=['HTTPConnection']).HTTPConnection):
            request.state.km_identity={'sub':'fixture-user','instance_id':'da40'}
            with knowledge_scope(context): yield
        memory={};redis=SimpleNamespace(set=lambda k,v,ex,**opts: memory.update({k:v}) or True,get=memory.get,delete=lambda k:memory.pop(k,None))
        pool=SimpleNamespace(submit=lambda run,work:run(work))
        seen=[]
        def analyze(*args,**kwargs):
            seen.append(current_access().principal)
            return {'pack':{},'rca':{'status':'completed'}}
        with patch.dict(os.environ,{'KM_ENV':'dev','KM_INSTANCE_ID':'da40'}), patch.object(zone_routes,'_pool',pool), patch.object(zone_routes,'_redis',return_value=redis), patch.object(rca_routes,'default_llm',return_value=Mock()), patch.object(rca_routes.rca_service,'analyze',side_effect=analyze), patch.object(rca_routes.compare,'build_pack',return_value={}):
            app=FastAPI();app.dependency_overrides[source_authorization]=authority
            app.include_router(rca_routes.create_router(connect=connect,analyze_enabled=lambda:True))
            client=TestClient(app);self.addCleanup(client.close)
            started=client.post('/api/rca/v1/analyze',json={'run_ids':['a','b'],'question':'比較'})
            self.assertEqual(started.status_code,202)
            result=client.get('/api/rca/v1/analyze/'+started.json()['task_id'])
            with TestClient(app) as other_session:
                repeated=other_session.post('/api/rca/v1/analyze',json={'run_ids':['a','b'],'question':'比較'})
            self.assertEqual(repeated.json()['task_id'],started.json()['task_id'])
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()['status'],'done')
        self.assertEqual(seen,[context.principal])
        self.assertNotIn('_authority_',str(result.json()))

    def test_model_is_not_called_after_source_revocation(self):
        context=AccessContext(subject(),lambda _:False,lambda *_:None)
        primary=Mock()
        with patch.dict(os.environ,{'KM_ENV':'dev'}),patch('src.web_api.ollama_client._build_primary_client',return_value=(primary,'approved')),patch('src.main.load_config',return_value={}):
            complete=rca_routes.default_llm()
            with knowledge_scope(context),self.assertRaises(AccessDenied):complete([{'role':'user','content':'protected'}])
        primary.chat.completions.create.assert_not_called()

    def test_two_sessions_reuse_one_pending_model_task(self):
        context=AccessContext(subject(),lambda _:True,lambda *_:None)
        @contextmanager
        def connect():yield Mock()
        async def authority(request: __import__('starlette.requests',fromlist=['HTTPConnection']).HTTPConnection):
            request.state.km_identity={'sub':'fixture-user','instance_id':'da40'}
            with knowledge_scope(context):yield
        memory={};queued=[]
        def put(key,value,ex,**opts):
            if opts.get('nx') and key in memory:return False
            memory[key]=value;return True
        redis=SimpleNamespace(set=put,get=memory.get,delete=lambda key:memory.pop(key,None))
        with patch.dict(os.environ,{'KM_ENV':'dev','KM_INSTANCE_ID':'da40'}),patch.object(zone_routes,'_pool',SimpleNamespace(submit=lambda *args:queued.append(args))),patch.object(zone_routes,'_redis',return_value=redis),patch.object(rca_routes.compare,'build_pack',return_value={}):
            app=FastAPI();app.dependency_overrides[source_authorization]=authority
            app.include_router(rca_routes.create_router(connect=connect,analyze_enabled=lambda:True))
            with TestClient(app) as first,TestClient(app) as second:
                a=first.post('/api/rca/v1/analyze',json={'run_ids':['a','b']})
                b=second.post('/api/rca/v1/analyze',json={'run_ids':['a','b']})
        self.assertEqual(a.status_code,202);self.assertEqual(a.json()['task_id'],b.json()['task_id']);self.assertEqual(len(queued),1)
