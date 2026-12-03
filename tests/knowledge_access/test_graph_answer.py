"""圖譜→模型→引用／快取來源依賴；合成圖譜與模型，不宣稱真實模型E2E。"""
import json
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import Mock
from src.csit_access import ResourceRef, policy_hash
from src.knowledge_access import AccessDenied, knowledge_scope
from src.knowledge_sources import graph_passages, graph_results
from src.zone_pages.agent import ZoneAgent, TaskStore
from test_authority import fixture_context, policy, subject


class GraphAnswerTests(unittest.TestCase):
    def setUp(self):
        self.own=ResourceRef(str(uuid.uuid4()),1,'TestReport')
        self.foreign=ResourceRef(str(uuid.uuid4()),1,'TestReport')
        self.policies={(r.document_id,1,'TestReport'):policy(r,owningDepartment=dept) for r,dept in [(self.own,'RD-A'),(self.foreign,'RD-B')]}
        self.context,client=fixture_context(subject('RD-A'),self.policies);self.addCleanup(client.close)
        self.doc={'_source_key':'own-source','revision_id':self.own.document_id+':v1','title':'Own report','publisher':'測試報告（CSIT）','analysis_eligible':True}
        self.context.register('own-source',self.doc['revision_id'],self.own)
        self.calls=[]
        owner=self
        class Graph:
            def query(self, statement, params=None):
                owner.calls.append((statement,params))
                if params is None:
                    return [{'source':name,'lineage':json.dumps({'sourceSystem':'CSIT','documentId':ref.document_id,'version':1})} for name,ref in [('own',owner.own),('foreign',owner.foreign)]]
                return [{'source_version':'own','entity':'Widget','type':'DUT','connections':[{'neighbor':'OWN_GRAPH_EVIDENCE','relation':'TESTED_IN'}]}]
        self.graph=Graph()
        self.hit={'doc':self.doc,'chunk':{'location_label':'第1段','content':'OWN_RAW_EVIDENCE'}}
        self.catalog=SimpleNamespace(search=lambda *a,**k:[self.hit])

    def answer(self, complete, graph_search=None, question='Widget 的圖譜關係'):
        return ZoneAgent(self.catalog,complete,graph_search=graph_search).answer(task_id='fixture-task',zone_label='產品驗證',zone_names=['產品驗證'],question=question,history=[{'role':'user','content':'FOREIGN_OLD_CONTEXT'}],owner={'user_id':'fixture'},file_records={},emit=lambda _:None)

    def test_authorized_graph_enters_model_and_citations_keep_document_identity(self):
        captured=[]
        def complete(messages):captured.extend(messages);return 'Widget 有授權的圖譜關係 [S1]'
        with knowledge_scope(self.context):
            result=self.answer(complete,lambda q,docs:graph_passages(self.graph,q,docs))
        text=json.dumps(captured)
        self.assertIn('OWN_GRAPH_EVIDENCE',text)
        self.assertNotIn('FOREIGN_OLD_CONTEXT',text)
        self.assertNotIn(self.foreign.document_id,text)
        self.assertIn({'tool':'query_graph','sources':1},result['trace'])
        self.assertEqual(result['citations'][0]['revision_id'],self.doc['revision_id'])
        self.assertIn('圖譜',result['citations'][0]['location_label'])
        query,params=self.calls[-1]
        self.assertEqual(params['sources'],['own'])
        self.assertIn('a.sourceVersion=r.sourceVersion',query)
        self.assertIn('b.sourceVersion=r.sourceVersion',query)

    def test_graph_cache_rechecks_the_actual_source_policy_after_revocation(self):
        memory={}
        redis=SimpleNamespace(set=lambda k,v,ex:memory.update({k:v}),get=memory.get)
        with knowledge_scope(self.context):
            result=self.answer(lambda _:'關係 [S1]',lambda q,docs:graph_passages(self.graph,q,docs))
            store=TaskStore(redis);store.save('fixture-task',result)
            self.assertEqual(store.get('fixture-task')['status'],'completed')
            value=self.policies[self.own.document_id,1,'TestReport'];value.update(isRevoked=True,effectiveStatus='Revoked',permissionVersion=2);value['policyHash']=policy_hash(value)
            with self.assertRaises(AccessDenied):store.get('fixture-task')

    def test_denied_source_is_excluded_before_traversal_or_model(self):
        self.policies[self.own.document_id,1,'TestReport']['owningDepartment']='RD-B'
        self.policies[self.own.document_id,1,'TestReport']['policyHash']=policy_hash(self.policies[self.own.document_id,1,'TestReport'])
        complete=Mock()
        with knowledge_scope(self.context),self.assertRaises(AccessDenied):
            self.answer(complete,lambda q,docs:graph_passages(self.graph,q,docs))
        self.assertEqual(self.calls,[]);complete.assert_not_called()

    def test_ordinary_question_does_not_open_neo4j_or_add_model_calls(self):
        graph=Mock();complete=Mock(return_value='原文 [S1]')
        with knowledge_scope(self.context):self.answer(complete,graph,question='請摘要本文件')
        graph.assert_not_called();complete.assert_called_once()

    def test_missing_context_never_opens_graph(self):
        with self.assertRaises(AccessDenied):graph_passages(self.graph,'Widget',[self.doc])
        self.assertEqual(self.calls,[])

    def test_graph_cannot_return_a_relation_without_an_authorized_source(self):
        class BrokenGraph:
            def query(inner,statement,params=None):
                if params is None:return self.graph.query(statement)
                return [{'source_version':'foreign','entity':'FOREIGN_SENTINEL','connections':[]}]
        with knowledge_scope(self.context),self.assertRaises(AccessDenied):
            graph_passages(BrokenGraph(),'Widget',[self.doc])

    def test_empty_graph_keeps_raw_text_answer_and_never_invents_graph_evidence(self):
        complete=Mock(return_value='僅有原文 [S1]')
        with knowledge_scope(self.context):result=self.answer(complete,lambda *_:[])
        self.assertEqual(result['citations'][0]['location_label'],'第1段')
        self.assertIn({'tool':'query_graph','sources':0},result['trace'])
        self.assertNotIn('OWN_GRAPH_EVIDENCE',json.dumps(complete.call_args.args))
