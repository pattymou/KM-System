"""合成 API／WebSocket／LLM 邊界測試；不冒稱真實 CSIT E2E。"""
import copy,json,os,unittest,uuid
from unittest.mock import patch,Mock
from fastapi import FastAPI,WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from src.csit_access import ResourceRef,policy_hash
from src.knowledge_access import AccessDenied,knowledge_scope,current_access
from src.web_api.knowledge_boundary import KnowledgeBoundary
from test_authority import fixture_context,policy,subject


class ScopedPathTests(unittest.TestCase):
    def scope(self):
        ref=ResourceRef(str(uuid.uuid4()),1,'TestReport')
        policies={(ref.document_id,1,'TestReport'):policy(ref)}
        context,client=fixture_context(subject(),policies)
        context.register('fixture','v1',ref);self.addCleanup(client.close)
        return context,policies

    def test_scoped_websocket_validates_origin_and_revalidates_before_send(self):
        app=FastAPI();context,policies=self.scope();sent=[]
        @app.websocket('/api/zones/fixture/agent/ws')
        async def ws(websocket:WebSocket):
            await websocket.accept();await websocket.receive_json()
            current_access().require('fixture','v1')
            for value in policies.values():
                value.update(isRevoked=True,effectiveStatus='Revoked',permissionVersion=2)
                value['policyHash']=policy_hash(value)
            await websocket.send_json({'content':'SENTINEL_REVOKED'})
            sent.append(True)
        with patch.dict(os.environ,{'KM_DEV_PUBLIC_ORIGIN':'https://dev.example.test'}),patch('src.web_api.knowledge_boundary.verify_entry_session',return_value={'sub':'local','role':'reader','epoch':1}),patch('src.web_api.knowledge_boundary.ControlRegistry.from_environment'):
            with TestClient(KnowledgeBoundary(app,lambda _:context)) as client:
                for origin in ['https://evil.example.test','https://dev.example.test']:
                    with self.subTest(origin=origin),self.assertRaises(WebSocketDisconnect) as error:
                        with client.websocket_connect('/api/zones/fixture/agent/ws',headers={'origin':origin}) as ws:
                            ws.send_json({'question':'fixture'});ws.receive_json()
                    self.assertEqual(error.exception.code,4403)
        self.assertEqual(sent,[])

    def test_missing_identity_or_acl_never_opens_numeric_or_graph(self):
        from src.knowledge_sources import numeric_scope,graph_results
        conn=Mock();graph=Mock()
        with patch.dict(os.environ,{'KM_ENV':'dev_isolated'}):
            with self.assertRaises(AccessDenied):numeric_scope(conn,'SELECT * FROM km_test.test_run',{})
            with self.assertRaises(AccessDenied):graph_results(graph,'fixture')
        conn.execute.assert_not_called();graph.query.assert_not_called()

    def test_graph_authorizes_metadata_before_traversal_and_excludes_unprovenanced(self):
        from src.knowledge_sources import graph_results
        context,policies=self.scope();ref=next(iter(context.references.values()))
        calls=[]
        class Graph:
            def query(self,q,params=None):
                calls.append((q,params))
                if params is None:return [{'source':'fixture-source','lineage':json.dumps({'sourceSystem':'CSIT','documentId':ref.document_id,'version':1})},{'source':'unknown','lineage':'{}'}]
                self_result=[{'entity':'SENTINEL_ALLOWED','connections':[]}]
                return self_result
        with knowledge_scope(context):
            result=graph_results(Graph(),'fixture')
        self.assertEqual(calls[-1][1]['sources'],['fixture-source'])
        self.assertNotIn('unknown',json.dumps(calls[-1][1]))
        self.assertEqual(result[0]['entity'],'SENTINEL_ALLOWED')

    def test_acl_only_change_preserves_classification_and_replayed_policy_hash(self):
        from src.csit_integration_v1.v2_pipeline import metadata_payload
        context,policies=self.scope();value=next(iter(policies.values()))
        result=metadata_payload({'accessPolicy':value,'changedFields':['accessPolicy']})
        self.assertNotIn('classification',result)
        self.assertEqual(result['policy_hash'],value['policyHash'])

    def test_derived_report_ignores_cross_department_grants(self):
        for scope in ['SharedTechnical','CsitInternal','DepartmentExclusive']:
            ref=ResourceRef(str(uuid.uuid4()),1,'TestReport')
            value=policy(ref,accessScope=scope,owningDepartment='RD-B',approvedGrants={'sharedTechnicalApproved':True,'accounts':['synthetic'],'departments':['RD-A']})
            context,client=fixture_context(subject(),{(ref.document_id,1,'TestReport'):value})
            try:
                context.register('aggregate-dependency','v1',ref)
                with self.subTest(scope=scope),knowledge_scope(context),self.assertRaises(AccessDenied):context.require('aggregate-dependency','v1')
            finally:client.close()
